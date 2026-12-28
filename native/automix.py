"""Role-based first pass on synchronized Cubase Monitor inserts."""

import json, math, os, threading, time, tempfile
from statistics import median
from pathlib import Path
import engine, copy, secrets
pending = {}

home = Path.home() / ".cubase-manager"
mode = "Monitor"
guard = threading.Lock()
last = {}
history = []
roles = {"Kick": 0, "Bass": -1.5, "Voice": -2, "Drums": -3, "Music": -4, "FX": -9}
project = "Session"
routes = ["Stereo", "Mid", "Side"]


def ms(q):
    usable = [p for p in q if "mid_db" in p and "side_db" in p and p["rms"] > -60]
    if not usable:
        return []
    metrics = []
    for i, (lo, hi) in enumerate(zip(engine.edges, engine.edges[1:])):
        mid = sum(10 ** (p["mid_db"][i] / 10) for p in usable) / len(usable)
        side = sum(10 ** (p["side_db"][i] / 10) for p in usable) / len(usable)
        pct = 100 * side / (mid + side) if mid + side > 1e-7 else None
        metrics.append(
            dict(
                hz=[lo, hi],
                mid_db=round(10 * math.log10(mid), 2),
                side_db=round(10 * math.log10(side), 2),
                side_pct=None if pct is None else round(pct, 2),
            )
        )
    return metrics


def encode(trim, hz=1000, cut=0, threshold=0, route="Stereo", low=0, mid=0, side=0):
    if not (
        -6 <= trim <= 3
        and 30 <= hz <= 12000
        and 0 <= cut <= 3
        and -30 <= threshold <= 0
    ):
        raise ValueError("Fuori limite")
    if not (0 <= low <= 6 and -1.5 <= mid <= 1.5 and -1.5 <= side <= 1.5):
        raise ValueError("Limiti M/S")
    if not (trim or cut or threshold or low or mid or side):
        return 0
    code = lambda x: round(x * 10) + 16 if x else 0
    return (
        (60 + round(trim * 10))
        | round(cut * 10) << 7
        | round(hz) << 12
        | round(-threshold) << 26
        | routes.index(route) << 31
        | round(low * 10) << 33
        | code(mid) << 39
        | code(side) << 44
    )


def decode(v):
    if not v:
        v = (1000 << 12) + 60
    gain = lambda x: ((x & 31) - 16) / 10 if x & 31 else 0
    return dict(
        trim_db=((v & 127) - 60) / 10,
        hz=(v >> 12) & 16383,
        cut_db=((v >> 7) & 31) / 10,
        threshold_db=-((v >> 26) & 31),
        eq_path=routes[(v >> 31) & 3],
        low_side_cut_db=((v >> 33) & 63) / 10,
        mid_gain_db=gain(v >> 39),
        side_gain_db=gain(v >> 44),
    )


def current():
    with engine.lock:
        return {
            k: q[-1][1]
            for k, q in engine.cache.items()
            if q and time.monotonic() - q[-1][0] < 1.5
        }


def record(data):
    history.append(data)
    del history[:-50]
    folder = home / "Sessions" / project
    try:
        folder.mkdir(exist_ok=True, parents=True, mode=0o700)
    except OSError:
        data["log_error"] = True
        return data
    path = folder / (
        time.strftime("%Y%m%d-%H%M%S") + "-" + str(time.time_ns() % 1000000) + ".json"
    )
    try:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    except OSError:
        data["log_error"] = True
    return data


def plan(rows):
    buses = {}
    for k, q in rows.items():
        p = q[-1][1]
        if p["bus"] == "Mix":
            continue
        if p["bus"] in buses:
            raise ValueError(
                "Due istanze " + p["bus"] + ". Usa un solo gruppo per ruolo."
            )
        if any(f["bus"] != p["bus"] or f["rate"] != p["rate"] for _, f in q):
            raise ValueError("Bus cambiato durante la misura")
        if p["bus"] != "Master" and "mix_word" not in p:
            raise ValueError("Aggiorna Cubase Monitor alla RC9")
        buses[p["bus"]] = k
    if not {"Kick", "Master"} <= buses.keys() or len(buses) < 3:
        raise ValueError(
            "Servono Kick, almeno un altro gruppo e Balance su Stereo Out."
        )
    indexed = {}
    for role, k in buses.items():
        indexed[role] = {
            (f["rate"], f["start"]): (t, f)
            for t, f in rows[k]
            if int(f.get("start", -1)) >= 0
        }
    shared = set.intersection(*(set(q) for q in indexed.values()))
    shared = [
        key
        for key in shared
        if max(q[key][0] for q in indexed.values())
        - min(q[key][0] for q in indexed.values())
        < 0.65
    ]
    if len(shared) < 6:
        raise ValueError("Riproduci un tratto continuo con i bus allineati.")
    readings = {role: [q[key][1] for key in shared] for role, q in indexed.items()}
    active = {
        role: [p for p in frames if p["rms"] > -55] for role, frames in readings.items()
    }
    if min(len(x) for x in active.values()) < 3:
        raise ValueError("Bus silenzioso. Scegli un drop con tutti i gruppi attivi.")
    if any(
        max(p.get("gaps", 0) for p in q) != min(p.get("gaps", 0) for p in q)
        for q in readings.values()
    ):
        raise ValueError("Finestre perse. Ripeti la misura.")
    master = active["Master"]
    peak = max(p["peak"] for p in master)
    attenuation = max(-4, min(0, -4 - peak))
    levels = {role: median(p["rms"] for p in q) for role, q in active.items()}
    report = engine.master_report(rows, buses["Master"])
    profile = {k: ms(q) for k, q in active.items()}
    changes = {}
    cues = []
    pairs = {}
    for a, b, lo, hi in [("Kick", "Bass", 35, 125), ("Voice", "Music", 900, 4200)]:
        if a not in buses or b not in buses:
            continue
        pair = engine.pair(rows[buses[a]], rows[buses[b]], lo, hi)
        pairs[b] = pair
        if pair.get("strongest") and abs(pair["strongest"]["phase_deg"] or 0) > 135:
            cues.append(a + " / " + b + ": verifica in mono, fase lasciata invariata")
    for role, k in buses.items():
        if role == "Master":
            continue
        q = active[role]
        if any(p["mix_word"] for p in readings[role]):
            raise ValueError(
                "Mix già attivo. Annulla o azzera i Monitor prima di ripetere."
            )
        delta = roles[role] - (levels[role] - levels["Kick"])
        trim = round(
            max(
                -6,
                min(
                    1.5 if peak < -6 else 0,
                    0.5 * delta,
                    min(-2 - max(p["peak"] for p in q), 2),
                )
                + attenuation,
            ),
            1,
        )
        hz, cut, threshold = 1000, 0, 0
        pair = pairs.get(role, {})
        if (
            pair.get("strongest")
            and pair["median_shared_peak_db"] > -45
            and pair["windows"] >= 5
        ):
            hz = round(pair["strongest"]["hz"])
            cut = 1.5 if role == "Bass" else 1
        if not cut and role in ("Music", "Drums", "Voice", "FX"):
            for b in report["bands"]:
                lo, hi = b["range_hz"]
                if (
                    not b["persistent"]
                    or b["median_delta_db"] < 3
                    or lo < 160
                    or hi > 10000
                ):
                    continue
                idx = engine.edges.index(lo)
                if median(p.get("tone", [-120] * 10)[idx] for p in q) > -13:
                    hz, cut = round(math.sqrt(lo * hi)), min(
                        2, round(b["median_delta_db"] * 0.3, 1)
                    )
                    break
        if (
            role in ("Voice", "Music", "Drums")
            and median(p["peak"] - p["rms"] for p in q) > 12
        ):
            threshold = max(-30, min(-4, round(median(p["peak"] for p in q) - 4)))
        route = "Stereo"
        low = mid = side = 0
        if profile[role] and q[-1].get("channels") == 2:
            bands = profile[role]
            sub = [
                b for b in bands[:2] if b["side_pct"] is not None and b["side_db"] > -50
            ]
            share = max([b["side_pct"] for b in sub] or [0])
            if (
                share > 18
                and len(q) >= 5
                and role in ("Kick", "Bass", "Drums", "Music")
            ):
                low = min(4, round((share - 12) * 0.10, 1))
            if share > 65:
                cues.append(
                    role
                    + " / sub Side dominante: controlla la polarità. Ridurre Side non ricrea il Mid."
                )
            if cut:
                target = next(b for b in bands if b["hz"][0] <= hz < b["hz"][1])
                fraction = target["side_pct"]
                if fraction is not None:
                    if role in pairs and fraction < 65:
                        route = "Mid"
                    elif fraction > 60:
                        route = "Side"
                    elif fraction < 25:
                        route = "Mid"
                    elif role in pairs:
                        cut = 0
            stereo = [
                b["side_pct"]
                for b in bands[3:9]
                if b["side_pct"] != None and b["side_db"] > -48
            ]
            if stereo and median(stereo) > 60 and median(p["corr"] for p in q) < 0:
                side = -1
            if (
                role == "Music"
                and "Voice" in active
                and route == "Mid"
                and levels[role] > levels["Voice"] + 2
            ):
                mid = -0.6
        word = encode(trim, hz, cut, threshold, route, low, mid, side)
        changes[k] = dict(bus=role, before=0, after=word, **decode(word))
    return dict(
        ms_before=profile,
        changes=changes,
        master_id=buses["Master"],
        windows=len(shared),
        before_peak=peak,
        levels_dbfs=levels,
        reference=report["profile"],
        master_checks=report,
        overlap=pairs,
        notes=cues,
    )


def send(changes, reverse=False):
    first, second = ("after", "before") if reverse else ("before", "after")
    live = current()
    for k, row in changes.items():
        p = live.get(k, {})
        if p.get("bus") != row["bus"] or p.get("mix_word") != row[first]:
            raise ValueError("Stato o ID cambiato. Controlla Monitor e Reset mix.")
    files = []
    try:
        until = int(time.time() * 1000) + 1800
        for k, r in changes.items():
            dest = engine.folder / (k + ".mix")
            with tempfile.NamedTemporaryFile(
                dir=engine.folder, mode="w", delete=False
            ) as out:
                out.write(f"{r['bus']} {until} {r[first]} {r[second]}")
            os.replace(out.name, dest)
            files.append(dest)
        limit = time.monotonic() + 3
        while time.monotonic() < limit:
            time.sleep(0.09)
            live = current()
            if all(
                live.get(k, {}).get("mix_word") == r[second] for k, r in changes.items()
            ):
                return True
        return False
    finally:
        for path in files:
            path.unlink(missing_ok=True)


def undo():
    if not last:
        raise ValueError(
            "Nessuna modifica in memoria. Usa Reset mix nel singolo Monitor."
        )
    live = current()
    todo = {
        k: r for k, r in last.items() if live.get(k, {}).get("mix_word") != r["before"]
    }
    if todo and not send(todo, True):
        raise ValueError("Ripristino parziale. Controlla i Monitor e premi Reset mix.")
    last.clear()
    return {"status": "restored"}


def run(action="preview", seconds=4.0, preview_id=None):
    if action=="apply" and not preview_id:
        raise ValueError("Usa apply_preview con il preview_id approvato")
    if action not in ("preview", "apply", "undo"):
        raise ValueError("Azione sconosciuta")
    if action != "preview" and mode != "Control":
        raise ValueError("Seleziona Control sul server stdio")
    with guard:
        if action == "undo":
            return record(undo())
        if preview_id is not None:
            if action != "apply" or preview_id != pending.get("id") or time.monotonic() > pending["end"]:
                raise ValueError("Anteprima scaduta o sostituita")
            result = copy.deepcopy(pending["data"])
            seconds = pending["seconds"]
            live = current()
            if any(int(p.get("start",-1))<0 for p in live.values() if p["bus"]!="Mix"):
                raise ValueError("Riproduzione interrotta")
            if live.get(result["master_id"], {}).get("bus") != "Master":
                raise ValueError("Master cambiato o assente")
            if {k:(v.get("bus"),v.get("rate")) for k,v in live.items()} != pending["identity"]:
                raise ValueError("Sessione cambiata")
        else:
            result = plan(engine.capture(seconds))
            result["status"] = "preview"
            if action == "preview":
                pending.clear()
                result["preview_id"] = secrets.token_hex(16)
                pending.update(id=result["preview_id"], end=time.monotonic()+120, seconds=seconds,
                               identity={k:(v.get("bus"),v.get("rate")) for k,v in current().items()},
                               data=copy.deepcopy(result))
                return record(result)
        pending.clear()
        if mode != "Control":
            raise ValueError("Control disattivato")
        if last:
            raise ValueError("Annulla prima il mix precedente")
        last.update(result["changes"])
        try:
            if not send(last):
                raise ValueError("Conferma incompleta dai Monitor")
            time.sleep(0.45)
            after = engine.capture(seconds)
            key = result["master_id"]
            frames = [
                p
                for _, p in after.get(key, [])
                if p["rms"] > -55 and int(p.get("start", -1)) >= 0
            ]
            if len(frames) < 3:
                raise ValueError("Master assente dopo la modifica")
            result["ms_after"] = {
                q[-1][1]["bus"]: ms([p for _, p in q]) for q in after.values() if q
            }
            result["after_peak"] = max(p["peak"] for p in frames)
            result["after_checks"] = engine.master_report(after, key)
            result["status"] = "applied"
            if any(
                not after.get(k) or after[k][-1][1].get("mix_word") != r["after"]
                for k, r in last.items()
            ):
                raise ValueError("Conferma finale dei bus mancante")
            if (
                result["after_peak"] >= -0.3
                or any(p.get("mono_loss_db", 0) > 9 for p in frames)
                or mode != "Control"
            ):
                raise ValueError("Controlla picco, somma mono e modalità")
        except Exception as e:
            result["reason"] = str(e)
            try:
                undo()
                result["status"] = "rolled_back"
            except Exception:
                result["status"] = "check_reset_mix"
        return record(result)


def register(server):
    @server.tool()
    def apply_preview(preview_id: str) -> dict:
        """Apply exactly the most recent approved auto_mix preview in this process within 120 s. No replanning. Keep playback running. Control only."""
        if not preview_id: raise ValueError("ID mancante")
        return run("apply",preview_id=preview_id)

    @server.tool()
    def auto_mix(action: str = "preview", seconds: float = 4.0) -> dict:
        """Preview or undo a mix on synchronized independent Monitor groups. Use apply_preview with the approved ID to apply. Keep playback running."""
        return run(action, seconds)

    @server.tool()
    def mix_state() -> dict:
        """List confirmed Monitor controls, mode and available undo."""
        return dict(
            mode=mode,
            undo_available=bool(last),
            instances={
                k: dict(bus=p["bus"], **decode(p["mix_word"]))
                for k, p in current().items()
                if "mix_word" in p
            },
        )

    @server.tool()
    def mid_side(seconds: float = 3) -> dict:
        """Read M=(L+R)/2 and S=(L-R)/2 energy in ten bands for all recent inserts. Null percentages represent insufficient energy. Use 0.3 to 5 s."""
        rows = engine.capture(seconds)
        return {
            k: dict(bus=q[-1][1]["bus"], bands=ms([p for _, p in q]))
            for k, q in rows.items()
        }

    @server.tool()
    def set_mid_side(
        instance_id: str,
        mid_db: float = 0,
        side_db: float = 0,
        low_side_cut_db: float = 0,
        eq_path: str = "Mid",
        hz: int = 1000,
        cut_db: float = 0,
        apply: bool = False,
    ) -> dict:
        """Preview or replace M/S and EQ on a stereo Monitor. Keeps trim and compression. Specify all intended values. Mid/Side gains -1.5 to +1.5 dB, low Side shelf 120 Hz 0..6 dB cut, bell Stereo/Mid/Side Q 1.35 0..3 dB cut. Requires Control and explicit apply. Undo via auto_mix undo."""
        with guard:
            p = current().get(instance_id, {})
            if "mix_word" not in p or p.get("channels") != 2:
                raise ValueError("Serve un Monitor stereo attivo")
            v = p["mix_word"]
            old = decode(v)
            word = encode(
                old["trim_db"],
                hz,
                cut_db,
                old["threshold_db"],
                eq_path,
                low_side_cut_db,
                mid_db,
                side_db,
            )
            row = dict(bus=p["bus"], before=v, after=word, **decode(word))
            if not apply:
                return dict(status="preview", change=row)
            if mode != "Control":
                raise ValueError("Attiva Control")
            if instance_id in last and last[instance_id]["after"] != v:
                raise ValueError("Stato variato")
            first = last.get(instance_id, row)["before"]
            ok = send({instance_id: row})
            last[instance_id] = dict(row, before=first)
            return record(
                dict(
                    status="applied" if ok else "check_reset_mix",
                    id=instance_id,
                    change=row,
                )
            )


