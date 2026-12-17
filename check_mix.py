import os, tempfile, threading, time
from pathlib import Path
from unittest.mock import patch, Mock
import automix as a, engine, bridge

with tempfile.TemporaryDirectory() as d:
    engine.folder = a.home = Path(d)
    ids = ["%032x" % i for i in range(3)]

    def frames(i, p):
        return [(time.monotonic(), dict(p, start=str(n * 8192))) for n in range(10)]

    for i, bus in enumerate(("Kick", "Bass", "Master")):
        p = dict(
            id=ids[i],
            bus=bus,
            rate=44100,
            start="0",
            peak=-7,
            rms=-14 + i * 2,
            corr=0.9,
            seq=1,
            bands=[-20] * 5,
        )
        p.update(channels=2, mid_db=[-19] * 10, side_db=[-21] * 10)
        if i != 2:
            p["mix_word"] = 0
        assert engine.valid(p)
        fft = bytearray(4352)
        fft[11] = 185
        p["fft"] = bytes(fft)
        engine.cache[ids[i]] = frames(i, p)
    a.mode = "Monitor"
    try:
        a.run("apply")
        assert False
    except ValueError:
        pass
    a.mode = "Control"

    def feed():
        while not end.is_set():
            for i, k in enumerate(ids):
                p = engine.cache[k][-1][1]
                file = engine.folder / (k + ".mix")
                if file.exists():
                    try:
                        role, expiry, old, new = file.read_text().split()
                        if int(old) == p["mix_word"] and role == p["bus"]:
                            p["mix_word"] = int(new)
                        file.unlink(missing_ok=True)
                    except FileNotFoundError:
                        pass
                with engine.lock:
                    engine.cache[k] = frames(i, p)
            time.sleep(0.02)

    end = threading.Event()
    threading.Thread(target=feed, daemon=True).start()
    try:
        with patch.object(engine, "capture", lambda _: engine.cache.copy()):
            x = a.run("preview")
            assert x["changes"][ids[1]]["cut_db"] == 1.5
            assert x["changes"][ids[1]]["eq_path"] == "Mid"
            assert x["changes"][ids[1]]["low_side_cut_db"] > 0
            assert a.run("apply")["status"] == "applied"
            assert a.run("undo")["status"] == "restored"
            assert not a.last
            for _, p in engine.cache[ids[2]]:
                p["peak"] = 0
            assert a.run("apply")["status"] == "rolled_back"
            assert not a.last
            assert engine.cache[ids[1]][-1][1]["mix_word"] == 0
    finally:
        end.set()
    m = Mock()
    m.get_ports.return_value = ["Test"]
    with patch.object(bridge, "output", return_value=m), patch.dict(
        os.environ, CUBASE_BRIDGE_WRITE="1", CUBASE_BRIDGE_PORT="Test"
    ):
        assert (
            bridge.mapped_control("quick1", 64)["sent"] == False
            and not m.send_message.called
        )
        bridge.mapped_control("quick1", 64, True)
        m.send_message.assert_called_once_with([191, 27, 64])
    print("Preview, apply, undo, rollback, MIDI OK")
for path in ("Mid", "Side", "Stereo"):
    w = a.encode(-3.2, 2550, 2.4, -20, path, 3.8, -1.5, 1.4)
    d = a.decode(w)
    assert d == dict(
        trim_db=-3.2,
        hz=2550,
        cut_db=2.4,
        threshold_db=-20,
        eq_path=path,
        low_side_cut_db=3.8,
        mid_gain_db=-1.5,
        side_gain_db=1.4,
    )
print("M/S packing verified")
