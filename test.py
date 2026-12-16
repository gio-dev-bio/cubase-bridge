import asyncio, json, os, socket, sys
from unittest.mock import patch, Mock
import bridge, tempfile, base64, engine
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

with patch.dict(os.environ, {}, clear=True):
    try:
        bridge.control("play")
    except ValueError:
        pass
    else:
        raise AssertionError
fake = Mock()
fake.get_ports.return_value = ["IAC cubase-bridge"]
with patch.dict(os.environ, CUBASE_BRIDGE_PORT="IAC cubase-bridge"), patch.object(
    bridge, "output", return_value=fake
):
    bridge.control("stop")
    assert [c.args[0] for c in fake.send_message.call_args_list] == [
        [191, 21, 127],
        [191, 21, 0],
    ]
    assert not bridge.mapped_control("fader", 42)["sent"]
    with patch.dict(os.environ, CUBASE_BRIDGE_WRITE="1"):
        bridge.mapped_control("quick8", 71, True)
        fake.send_message.assert_called_with([191, 34, 71])


def signal(id, role, phase):
    raw = bytearray(4352)
    raw[10] = 192
    raw[4096 + 10] = phase
    return dict(
        id=id * 32,
        bus=role,
        seq=1,
        rate=44100,
        start="8192",
        peak=-4,
        rms=-12,
        corr=0.7,
        bands=[-20] * 5,
        fft=base64.b64encode(raw).decode(),
        dominant_hz=55,
        true_peak=0.3,
        tone=[-8] * 10,
        target=[-12] * 10,
        tolerance=3,
        sub_corr=-0.3,
    )


a, b = signal("a", "Master", 127), signal("b", "Kick", 63)
assert engine.valid(a)
assert not engine.valid(dict(a, outside_s=[1]))
assert not engine.valid(dict(a, outside_s=[-1] * 10))
master = dict(a, outside_s=[0.5, 4] + [0] * 8)
assert engine.valid(master)
wide = dict(master, mono_loss_db=10, side_pct=90, right_minus_left_db=-3.2,
            imbalance_s=2.9, mono_loss_s=3)
del wide["target"]
assert engine.valid(wide) and not engine.valid(dict(wide, side_pct=101))
assert not engine.valid(dict(wide, mono_loss_s=-1))
capture = {a["id"]: [(1, wide)]}
check = engine.master_report(capture, a["id"])["stereo"]
assert check["persistent_mono_loss"] and not check["persistent_imbalance"]
assert check["median_right_minus_left_db"] == -3.2
assert "Persistent mono loss above 6 dB" in engine.summary(capture)["instances"][0]["checks"]
report = engine.master_report({a["id"]: [(1, master)]}, a["id"])
assert report["bands"][0]["range_hz"] == [40, 80]
assert report["bands"][0]["persistent"] and not report["bands"][1]["persistent"]
assert engine.master_report({}, a["id"])["status"] == "no_master_data"
assert (
    engine.master_report({a["id"]: [(1, dict(master, rms=-85))]}, a["id"])["bands"]
    == []
)
for p in (a, b):
    p["fft"] = base64.b64decode(p["fft"])
left, right = [(1, a)], [(1, b)]
pair = engine.pair(left, right, 20, 300)
assert (
    pair["strongest"]["shared_db"] == -20 and 90 < pair["strongest"]["phase_deg"] < 91
)
assert engine.pair(left, [(1.7, b)], 20, 300)["status"] == "unaligned"
assert engine.pair(left, [(1, dict(b, start="0"))], 20, 300)["status"] == "unaligned"
x = engine.save("A", {a["id"]: left})
y = engine.save("B", {a["id"]: [(2, dict(a, rms=-14))]})
assert engine.differences(x, y)[a["id"]]["rms_change_db"] == -2
assert x[a["id"]]["dominant_note"] == "A1" and len(x[a["id"]]["checks"]) == 12
tones = bytearray(4352)
for k in (49, 61, 73):
    tones[k] = 190
assert engine.estimate_key([(1, dict(a, fft=tones))] * 8)[0]["key"] == "C major"
assert engine.estimate_key(left * 8) == []


async def test():
    params = StdioServerParameters(
        env={"HOME": temp}, command=sys.executable, args=["bridge.py", "mcp"]
    )
    async with stdio_client(params) as io, ClientSession(*io) as client:
        await client.initialize()
        assert {t.name for t in (await client.list_tools()).tools} == {
            "meters",
            "control",
            "send_advice",
            "spectrum",
            "trend",
            "snapshot",
            "mix_review",
            "measure_change",
            "mapped_control",
            "key_candidates",
            "master_check",
        }
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            task = asyncio.create_task(client.call_tool("meters", {"seconds": 0.6}))
            for i in range(10):
                await asyncio.sleep(0.05)
                for ident, bus in [("a", "Kick"), ("b", "Bass")]:
                    msg = dict(
                        bus=bus,
                        id=ident * 32,
                        seq=i,
                        rate=44100,
                        peak=-3,
                        rms=-12,
                        corr=0.9,
                        bands=[-11] * 5,
                    )
                    if i >= 4:
                        msg = signal(ident, bus, 127)
                    for packet in [b"{}", json.dumps(msg).encode()]:
                        sock.sendto(packet, ("127.0.0.1", 48761))
            result = await task
            assert (
                not result.isError and len(result.structuredContent["instances"]) == 2
            ), result
        spectrum = await client.call_tool(
            "spectrum", {"instance_id": "a" * 32, "low_hz": 0, "high_hz": 300}
        )
        assert spectrum.structuredContent["dbfs"][10] == -20
        assert (await client.call_tool("control", {"action": "record"})).isError
        path = Path(temp) / "Library/Application Support/CubaseBridge"
        for key in ["../bad", "c" * 32, "a" * 32]:
            response = await client.call_tool(
                "send_advice", {"instance_id": key, "message": "Kick test"}
            )
            assert response.isError == (key != "a" * 32)
        assert (path / ("a" * 32 + ".txt")).read_text() == "Kick test"
        assert not (path / ("b" * 32 + ".txt")).exists()
    print("MCP UDP MIDI mock OK")


with tempfile.TemporaryDirectory() as temp:
    asyncio.run(test())
