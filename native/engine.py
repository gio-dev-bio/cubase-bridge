"""Local measurement cache. No model or remote service runs here."""

import base64, itertools, math, statistics, threading, time, socket, json, re
from collections import deque
from pathlib import Path
from statistics import median

folder = Path.home() / "Library/Application Support/CubaseBridge"
edges = [20, 40, 80, 160, 320, 640, 1250, 2500, 5000, 10000, 20000]
buses = ("Kick", "Bass", "Mix", "Drums", "Music", "Voice", "FX", "Master")
lock = threading.Lock()
cache = {}
last_seen = {}
listener = None
marks = {}
keys = set("id bus seq rate peak rms corr bands".split())
stereo_fields = {"side_pct", "mono_loss_db", "right_minus_left_db", "imbalance_s", "mono_loss_s"}
metrics = stereo_fields | set(
    "lufs_m lufs_s lufs_i true_peak crest rise dominant_hz gaps sub_corr tolerance".split()
)


def number(x):
    return type(x) in (float, int) and -200 <= x <= 768000


def valid(p):
    if (
        not isinstance(p, dict)
        or not keys <= p.keys()
        or p.keys() - keys - metrics - {"mid_db","side_db","channels","mix_word", "fft", "tone", "target", "start", "outside_s", "limits"}
    ):
        return False
    if (
        not isinstance(p["id"], str)
        or not re.fullmatch("[0-9a-f]{32}", p["id"])
        or p["bus"] not in buses
    ):
        return False
    for name, n in (("mid_db",10),("side_db",10),("bands", 5), ("tone", 10), ("target", 10), ("outside_s", 10), ("limits", 10)):
        if name in p and (
            not isinstance(p[name], list)
            or len(p[name]) != n
            or not all(map(number, p[name]))
        ):
            return False
    if any(not 1 <= v <= 9 for v in p.get("limits", [])):
        return False
    if any(v < 0 for v in p.get("outside_s", [])):
        return False
    if not all(
        number(p[k]) for k in (metrics | {"rate", "peak", "rms", "corr"}) & p.keys()
    ):
        return False
    if stereo_fields & p.keys() and not (
        stereo_fields <= p.keys() and 0 <= p["side_pct"] <= 100
        and 0 <= p["mono_loss_db"] <= 120 and abs(p["right_minus_left_db"]) <= 120
        and min(p["imbalance_s"], p["mono_loss_s"]) >= 0
    ):
        return False
    if "channels" in p and p["channels"] not in (1,2):return False
    if "mix_word" in p and (type(p["mix_word"]) is not int or not 0 <= p["mix_word"] <= 562949953421311):return False
    if "start" in p and (
        not isinstance(p["start"], str) or not re.fullmatch(r"-?\d{1,19}", p["start"])
    ):
        return False
    if "fft" in p:
        try:
            if (
                not isinstance(p["fft"], str)
                or len(base64.b64decode(p["fft"], validate=True)) != 4352
            ):
                return False
        except ValueError:
            return False
    return type(p["seq"]) is int and abs(p["corr"]) <= 1.001 and p["rate"] >= 8000


def receive(sock):
    stamps = {}
    while True:
        try:
            p = json.loads(sock.recv(16384))
            if not valid(p):
                continue
            key = p["id"]
            now = time.monotonic()
            if "fft" in p:
                p["fft"] = base64.b64decode(p["fft"])
            with lock:
                for k in list(cache):
                    if now - cache[k][-1][0] > 15:
                        del cache[k]
                        stamps.pop(k, None)
                if key not in cache and len(cache) >= 128:
                    continue
                q = cache.setdefault(key, deque(maxlen=256))
                if q and (q[-1][1]["bus"] != p["bus"] or q[-1][1]["rate"] != p["rate"]):
                    q.clear()
                q.append((now, p))
            if now - stamps.get(key, -10) > 3:
                stamps[key] = now
                (folder / (key + ".seen")).touch()
        except (ValueError, TypeError, RecursionError, OSError):
            continue


def start():
    global listener
    with lock:
        if listener is not None:
            return
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
        try:
            sock.bind(("127.0.0.1", 48761))
        except PermissionError:
            sock.close()
            raise RuntimeError("Telemetria UDP 48761 negata dal sistema. Rack indipendenti.")
        except OSError:
            sock.close()
            raise RuntimeError("Port busy. Stop the previous Manager server or other listener on UDP 48761.")
        listener = threading.Thread(target=receive, args=(sock,), daemon=True)
        listener.start()


def capture(seconds):
    if not 0.3 <= seconds <= 5:
        raise ValueError("Choose 0.3 to 5 seconds")
    start()
    t = time.monotonic()
    time.sleep(seconds)
    with lock:
        rows = {
            k: [(ts, p) for ts, p in v if ts >= t]
            for k, v in cache.items()
            if v[-1][0] >= t
        }
    now = time.monotonic()
    last_seen.update(dict.fromkeys(rows, now))
    for k in list(last_seen):
        if now - last_seen[k] > 300:
            del last_seen[k]
    return rows


def note(hz):
    if hz <= 0:
        return None
    n = round(69 + 12 * math.log2(hz / 440))
    return "C C# D D# E F F# G G# A A# B".split()[n % 12] + str(n // 12 - 1)


def summary(rows):
    results = []
    for key, q in rows.items():
        p = {k: v for k, v in q[-1][1].items() if k != "fft"}
        p.update(
            windows=len(q),
            peak_max=max(x["peak"] for _, x in q),
            median_rms=median(x["rms"] for _, x in q),
            max_rise=max(x.get("rise", 0) for _, x in q),
            median_bands=[median(x["bands"][i] for _, x in q) for i in range(5)],
        )
        p["dominant_note"] = note(p.get("dominant_hz", 0))
        flags = []
        if p.get("true_peak", -120) >= 0:
            flags.append("Peak >= 0 dBTP since reset")
        if p.get("sub_corr", 1) < 0:
            flags.append("Check 20–120 Hz in mono")
        if p["corr"] < 0:
            flags.append("Negative L/R correlation")
        if p.get("mono_loss_s", 0) >= 3:
            flags.append("Persistent mono loss above 6 dB")
        if p.get("imbalance_s", 0) >= 3:
            flags.append("Persistent channel imbalance above 3 dB")
        if p.get("gaps"):
            flags.append("Dropped windows; repeat capture")
        if "target" in p and "tone" in p and p["rms"] > -60:
            for j, (lo, hi, x, y) in enumerate(zip(edges, edges[1:], p["tone"], p["target"])):
                if y > -60 and abs(x - y) > p.get("limits", [p.get("tolerance", 3)] * 10)[j]:
                    flags.append(f"{lo}-{hi} Hz: {x-y:+.1f} dB vs reference")
        p["checks"] = flags
        results.append(p)
    return {
        "status": "ok" if results else "no_signal_packets",
        "bands_Hz": [20, 60, 120, 300, 4000, 20000],
        "tone_Hz": edges,
        "instances": results,
    }


def compare(rows, ids, lo, hi):
    if not 20 <= lo < hi <= 20000:
        raise ValueError("Use 20–20000 Hz")
    if len(set(ids)) != len(ids) or not 2 <= len(ids) <= 12:
        raise ValueError("Choose 2–12 distinct IDs")
    pairs = []
    for a, b in itertools.combinations(ids, 2):
        pairs.append(
            {"bus": a, "reference": b, **pair(rows.get(a, []), rows.get(b, []), lo, hi)}
        )
    return {"pairs": pairs}


def pair(left, right, lo, hi):
    def keyed(q):
        return {
            (p["rate"], p["start"]): (t, p)
            for t, p in q
            if "fft" in p and int(p.get("start", "-1")) >= 0
        }

    x, y = keyed(left), keyed(right)
    common = [k for k in x.keys() & y.keys() if abs(x[k][0] - y[k][0]) < 0.5]
    if not common:
        return {"status": "unaligned"}
    rate = max(common, key=lambda k: x[k][0])[0]
    common = [k for k in common if k[0] == rate]
    step = rate / 8192
    bins = range(math.ceil(lo / step), min(4096, 1 + int(hi / step)))
    if not bins:
        return {"status": "no_bins"}
    best = -1
    peak = None
    levels = []
    for k in common:
        u = x[k][1]["fft"]
        v = y[k][1]["fft"]
        i = max(bins, key=lambda j: min(u[j], v[j]))
        shared = min(u[i], v[i])
        levels.append(shared / 2 - 116)
        if shared > best:
            best = shared
            delta = None
            peak = {
                "hz": round(i * step, 2),
                "phase_deg": delta,
                "start": k[1],
                "shared_db": shared / 2 - 116,
            }
    if peak and best>112:
        idx=round(peak["hz"]/step)
        angles=[]
        if idx<256:
            for k in common:
                u,v=x[k][1]["fft"],y[k][1]["fft"]
                if min(u[idx],v[idx])<=112 or 255 in (u[4096+idx],v[4096+idx]):
                    continue
                angles.append((u[4096+idx]-v[4096+idx])*math.pi/127)
        peak["phase_windows"]=len(angles)
        if len(angles)>=5:
            z=sum(complex(math.cos(d),math.sin(d)) for d in angles)/len(angles)
            peak["phase_concentration"]=round(abs(z),3)
            if abs(z)>=.85:
                peak["phase_deg"]=round(math.degrees(math.atan2(z.imag,z.real)),1)
    return {
        "status": "aligned",
        "windows": len(common),
        "median_shared_peak_db": median(levels),
        "strongest": peak if best > 112 else None,
    }


def save(slot, rows):
    marks[slot] = {p["id"]: p for p in summary(rows)["instances"]}
    return marks[slot]


def differences(before, after):
    out = {}
    for key, x in before.items():
        y = after.get(key)
        if not y or x["bus"] != y["bus"]:
            continue
        out[key] = {
            "bus": x["bus"],
            "rms_change_db": y["median_rms"] - x["median_rms"],
            "peak_change_db": y["peak_max"] - x["peak_max"],
            "bands_change_db": [
                b - a for a, b in zip(x["median_bands"], y["median_bands"])
            ],
        }
    return out


def estimate_key(q):
    """Rank major/minor candidates by peak chroma. No genre assumption."""
    chroma = [0.0] * 12
    used = 0
    for _, p in q:
        if "fft" not in p or p["rms"] < -55:
            continue
        bins = p["fft"]
        step = p["rate"] / 8192
        peaks = []
        for i in range(max(1, math.ceil(70 / step)), min(4095, int(2500 / step))):
            a, c, b = bins[i - 1 : i + 2]
            if c <= a or c < b or c < 100:
                continue
            f = (i + 0.5 * (a - b) / (a + b - 2 * c)) * step
            peaks.append((c, round(69 + 12 * math.log2(f / 440)) % 12))
        if not peaks:
            continue
        top = sorted(peaks, reverse=True)[:8]
        for c, n in top:
            chroma[n] += 10 ** ((c - top[0][0]) / 40)
        used += 1
    if used < 4 or sum(v > max(chroma) * 0.12 for v in chroma) < 3:
        return []
    results = []
    for root, name in enumerate("C C# D D# E F F# G G# A A# B".split()):
        for scale, third, other in (
            ("major", 4, [2, 5, 9, 11]),
            ("minor", 3, [2, 5, 8, 10]),
        ):
            w = [
                (
                    1
                    if k == 0
                    else 0.85 if k in (third, 7) else 0.25 if k in other else -0.4
                )
                for k in range(12)
            ]
            score = sum(chroma[(root + k) % 12] * w[k] for k in range(12)) / sum(chroma)
            results.append({"key": name + " " + scale, "score": round(score, 3)})
    return sorted(results, key=lambda x: x["score"], reverse=True)[:3]


def master_report(rows, instance_id):
    """Report observed flags across a capture; do not infer causes."""
    frames = [p for _, p in rows.get(instance_id, []) if p["bus"] == "Master"]
    if not frames:
        return {"status": "no_master_data"}
    last = frames[-1]
    result = {
        "status": "ok",
        "frames": len(frames),
        "profile": "target" in last,
        "max_held_dbtp": max(p.get("true_peak", -120) for p in frames),
        "negative_sub_frames": sum(p.get("sub_corr", 1) < 0 for p in frames),
        "negative_stereo_frames": sum(p["corr"] < 0 for p in frames if p["rms"] > -60),
        "gaps": max(p.get("gaps", 0) for p in frames),
        "bands": [],
    }
    stereo = [p for p in frames if p["rms"] > -60 and stereo_fields <= p.keys()]
    if stereo:
        result["stereo"] = {
            "active_frames": len(stereo),
            "median_side_pct": median(p["side_pct"] for p in stereo),
            "median_right_minus_left_db": median(p["right_minus_left_db"] for p in stereo),
            "max_mono_loss_db": max(p["mono_loss_db"] for p in stereo),
            "persistent_imbalance": any(p["imbalance_s"] >= 3 for p in stereo),
            "persistent_mono_loss": any(p["mono_loss_s"] >= 3 for p in stereo),
        }
    if not result["profile"]:
        return result
    tol = last.get("tolerance", 3)
    usable = [
        p
        for p in frames
        if p.get("target") == last["target"]
        and p.get("tolerance", 3) == tol and p.get("limits") == last.get("limits")
        and "tone" in p
        and p["rms"] > -60
    ]
    for j, (lo, hi) in enumerate(zip(edges, edges[1:])):
        if last["target"][j] <= -60 or not usable:
            continue
        deltas = [p["tone"][j] - p["target"][j] for p in usable]
        longest = max((p.get("outside_s", [0] * 10)[j] for p in usable), default=0)
        if max(map(abs, deltas)) <= last.get("limits", [tol]*10)[j]:
            continue
        result["bands"].append(
            {
                "range_hz": [lo, hi],
                "median_delta_db": round(median(deltas), 2),
                "largest_delta_db": round(max(deltas, key=abs), 2),
                "longest_observed_s": round(longest, 2),
                "persistent": longest >= 3,
            }
        )
    result["bands"].sort(
        key=lambda row: (
            row["persistent"],
            row["longest_observed_s"],
            abs(row["largest_delta_db"]),
        ),
        reverse=True,
    )
    return result


