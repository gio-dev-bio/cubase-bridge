import compact
import json, os, re, socket, sys, time
from typing import Literal
from pathlib import Path
from tempfile import NamedTemporaryFile

import engine
from engine import folder, last_seen
from registry import server


actions = {"play": 20, "stop": 21, "loop": 22, "mute": 23, "solo": 24}
Action = Literal["play", "stop", "loop", "mute", "solo"]


@server.tool()
def meters(seconds: float = 1.0, full: bool = False) -> dict[str, object]:
    """Live levels, LUFS, held true peak, median bands and warnings. full=true for raw telemetry. -120 is floor/unavailable."""
    data = engine.summary(engine.capture(seconds))
    return data if full else compact.audio(data)


@server.tool()
def spectrum(
    instance_id: str, low_hz: float = 20, high_hz: float = 20000, full: bool = False
) -> dict[str, object]:
    """Peak Hz and dBFS per octave in the latest FFT. full=true for bins and phase. Use meters first."""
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
    if not full:
        peaks = {}
        for i in offsets:
            hz = i * step
            octave = math.floor(math.log2(hz / 20)) if hz else None
            if octave not in peaks or p["fft"][i] > p["fft"][peaks[octave]]:
                peaks[octave] = i
        return dict(start=p["start"], bin_hz=step, peaks=[
            dict(hz=round(i*step, 2), dbfs=p["fft"][i]/2-116)
            for i in peaks.values()])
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
    full: bool = False,
) -> dict[str, object]:
    """Compare 2–12 tracks from one project. Reports strongest shared bin per pair and coincident mono phase if available. Energy overlap alone does not establish masking."""
    rows = engine.capture(seconds)
    data = engine.summary({k: q for k, q in rows.items() if k in instance_ids})
    return {
        **(data if full else compact.audio(data)),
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


