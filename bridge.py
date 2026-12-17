import json, os, re, socket, sys, time
from typing import Literal
from pathlib import Path
from tempfile import NamedTemporaryFile

import engine
from engine import folder, last_seen
from mcp.server.fastmcp import FastMCP

server = FastMCP("Cubase Bridge")
actions = {"play": 20, "stop": 21, "loop": 22, "mute": 23, "solo": 24}
Action = Literal["play", "stop", "loop", "mute", "solo"]


@server.tool()
def meters(seconds: float = 1.0) -> dict[str, object]:
    """Collect live levels, LUFS, held true peak, attack rise, dominant note estimate, reference and mono checks. -120 is floor/unavailable."""
    return engine.summary(engine.capture(seconds))


@server.tool()
def spectrum(
    instance_id: str, low_hz: float = 20, high_hz: float = 20000
) -> dict[str, object]:
    """Read the latest FFT, 0.5 dB per step, and available mono phase angles. Use meters first."""
    if not 0 <= low_hz < high_hz <= 20000:
        raise ValueError("Invalid frequency range")
    with engine.lock:
        q = engine.cache.get(instance_id)
        if not q or time.monotonic() - q[-1][0] > 2:
            raise ValueError("No current data")
        p = q[-1][1]
    if "fft" not in p:
        raise ValueError("Requires 0.3 plugin")
    step = p["rate"] / 8192
    import math

    offsets = range(math.ceil(low_hz / step), min(4096, int(high_hz / step) + 1))
    return {
        "first_bin": offsets.start,
        "bin_hz": step,
        "start": p["start"],
        "dbfs": [p["fft"][i] / 2 - 116 for i in offsets],
        "mono_phase_deg": [
            round((v - 127) * 180 / 127, 1) if v < 255 else None
            for v in p["fft"][4096:]
        ],
    }


@server.tool()
def mix_review(
    instance_ids: list[str],
    seconds: float = 2,
    low_hz: float = 20,
    high_hz: float = 300,
) -> dict[str, object]:
    """Compare 2–12 tracks from one project. Reports strongest shared bin per pair and coincident mono phase if available. Energy overlap alone does not establish masking."""
    rows = engine.capture(seconds)
    return {
        **engine.summary({k: q for k, q in rows.items() if k in instance_ids}),
        **engine.compare(rows, instance_ids, low_hz, high_hz),
    }


@server.tool()
def snapshot(slot: Literal["A", "B"], seconds: float = 3) -> dict[str, object]:
    """Capture A before a change and B after, on the same musical passage. Values are B minus A. Stored in this process only."""
    saved = engine.save(slot, engine.capture(seconds))
    if slot == "A":
        engine.marks.pop("B", None)
    return {
        "captured": list(saved),
        "change": engine.differences(
            engine.marks.get("A", {}), engine.marks.get("B", {})
        ),
    }


@server.tool()
def send_advice(instance_id: str, message: str) -> str:
    """Display a short client-authored mix suggestion for a recent meters ID. Empty text clears it. No audio changes."""
    if os.getenv("CB_MANAGED"):import automix
    if os.getenv("CB_MANAGED") and automix.mode=="Monitor":raise ValueError("Seleziona Assistant o Control")
    if (
        not re.fullmatch("[0-9a-f]{32}", instance_id)
        or instance_id not in last_seen
        or time.monotonic() - last_seen[instance_id] > 300
    ):
        raise ValueError("Run meters first and use a recent instance ID")
    if len(message) > 400 or len(message.splitlines()) > 6 or "\x00" in message:
        raise ValueError("Maximum 400 characters and six lines")
    with NamedTemporaryFile(
        dir=folder, mode="w", encoding="utf-8", delete=False
    ) as out:
        out.write(message.strip())
    os.replace(out.name, folder / (instance_id + ".txt"))
    return "Note saved locally for this instance"


def output():
    import rtmidi

    return rtmidi.MidiOut()


@server.tool()
def control(action: Action) -> str:
    """Send a mapped control pulse. Loop, mute and solo toggle. No state feedback."""
    name = os.getenv("CUBASE_BRIDGE_PORT", "")
    if not name or action not in actions:
        raise ValueError("Controllo disattivato o comando non valido")
    midi = output()
    ports = midi.get_ports()
    if ports.count(name) != 1:
        raise ValueError("Porta assente o ambigua")
    midi.open_port(ports.index(name))
    try:
        for v in (127, 0):
            midi.send_message([0xBF, actions[action], v])
            time.sleep(0.045)
    finally:
        midi.close_port()
    return "Impulso MIDI inviato, esito in Cubase non verificato"


channels = {
    "fader": 25,
    "pan": 26,
    **{f"quick{i}": 26 + i for i in range(1, 9)},
    **{f"send{i}": 34 + i for i in range(1, 9)},
    **{f"route{i}": 42 + i for i in range(1, 5)},
}


def mapped(name, value):
    if os.getenv("CUBASE_BRIDGE_WRITE") != "1" or name not in channels:
        raise ValueError("Check mapping and explicitly enable CUBASE_BRIDGE_WRITE")
    if type(value) != int or not 0 <= value <= 127:
        raise ValueError("Use MIDI 0–127")
    name_port = os.getenv("CUBASE_BRIDGE_PORT", "")
    midi = output()
    ports = midi.get_ports()
    if not name_port or ports.count(name_port) != 1:
        raise ValueError("Select exactly one output")
    midi.open_port(ports.index(name_port))
    try:
        for v in ([127, 0] if name.startswith("route") else [value]):
            midi.send_message([191, channels[name], v])
            time.sleep(0.045)
    finally:
        midi.close_port()


@server.tool()
def mapped_control(
    parameter: str, value: int, apply: bool = False
) -> dict[str, object]:
    """Preview or send an absolute MIDI value to a manually mapped fader, pan, quick1–8 or send1–8. route1–4 pulse a user-mapped routing preset. Check the selected track first. No state readback."""
    if parameter not in channels or not 0 <= value <= 127:
        raise ValueError("Invalid CC mapping or value")
    if apply:
        mapped(parameter, value)
    return {
        "cc": channels[parameter],
        "value": "pulse" if parameter.startswith("route") else value,
        "sent": apply,
        "state_verified": False,
    }


@server.tool()
def measure_change(
    instance_id: str, parameter: str, value: int, seconds: float = 2
) -> dict[str, object]:
    """Send ONE enabled fader, pan, send or quick control and measure subsequent audio. Use a repeating loop, verify target and save the original value first. No auto-restore."""
    if (
        parameter not in channels
        or parameter.startswith("route")
        or not 0 <= value <= 127
    ):
        raise ValueError("Invalid continuous control")
    if os.getenv("CUBASE_BRIDGE_WRITE") != "1":
        raise ValueError("Write mode disabled")
    before = engine.capture(seconds)
    if instance_id not in before:
        raise ValueError("No current data for target")
    a = engine.save("A", before)
    mapped(parameter, value)
    time.sleep(0.3)
    b = engine.save("B", engine.capture(seconds))
    return {
        "sent": True,
        "mixer_state_verified": False,
        "observed_changes": engine.differences(a, b),
        "target_seen_after": instance_id in b,
    }


@server.tool()
def trend(instance_id: str, seconds: float = 8) -> dict[str, object]:
    """Read recent meter history collected since first acquisition, up to 15 seconds or 256 frames."""
    if not 0 < seconds <= 15:
        raise ValueError("Use 0–15 seconds")
    begin = time.monotonic() - seconds
    with engine.lock:
        records = [
            (ts, p) for ts, p in engine.cache.get(instance_id, []) if ts >= begin
        ]
    return {
        "columns": ["seconds", "peak", "rms", "lufs_m", "rise", "corr"],
        "rows": [
            [
                round(ts - begin, 3),
                p["peak"],
                p["rms"],
                p.get("lufs_m"),
                p.get("rise"),
                p["corr"],
            ]
            for ts, p in records
        ],
    }


@server.tool()
def key_candidates(instance_id: str) -> dict[str, object]:
    """Rank possible keys using recent peak chroma. Heuristic scores, not probabilities. Prefer sustained harmonic material."""
    with engine.lock:
        q = [
            (t, p)
            for t, p in engine.cache.get(instance_id, [])
            if time.monotonic() - t < 15
        ]
    return {"candidates": engine.estimate_key(q), "frames": len(q)}


@server.tool()
def master_check(instance_id: str, seconds: float = 5) -> dict[str, object]:
    """Capture a Master insert for 0.3–5 s. Return held peak, stereo balance, mono loss, Side energy, negative correlation counts and ranked tonal deviations. Duration includes time before this capture. No audio changes."""
    return engine.master_report(engine.capture(seconds), instance_id)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "watch"
    if cmd == "mcp":
        server.run(transport="stdio")
    elif cmd == "ports":
        print(*output().get_ports(), sep="\n")
    elif cmd == "watch":
        try:
            while True:
                data = meters(0.6)
                if not data["instances"]:
                    print("In attesa di Cubase Monitor…")
                for p in data["instances"]:
                    print(
                        "%-6s %s  MAX %6.1f  RMS %6.1f  LR %+.2f  | "
                        % (p["bus"], p["id"][:6], p["peak_max"], p["rms"], p["corr"]),
                        " ".join("%6.1f" % x for x in p["bands"]),
                        flush=True,
                    )
        except KeyboardInterrupt:
            pass
    elif cmd == "meters":
        print(json.dumps(meters(), indent=2))
    else:
        print(control(cmd))
