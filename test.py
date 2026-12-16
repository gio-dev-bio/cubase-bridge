import asyncio, json, os, socket, sys
from unittest.mock import patch,Mock
import bridge, tempfile
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

with patch.dict(os.environ,{},clear=True):
    try: bridge.control("play")
    except ValueError: pass
    else: raise AssertionError
fake=Mock()
fake.get_ports.return_value=["IAC cubase-bridge"]
with patch.dict(os.environ,CUBASE_BRIDGE_PORT="IAC cubase-bridge"),patch.object(bridge,"output",return_value=fake):
    bridge.control("stop")
    assert [c.args[0] for c in fake.send_message.call_args_list]==[[191,21,127],[191,21,0]]
async def test():
    params=StdioServerParameters(env={"HOME":temp},command=sys.executable,args=["bridge.py","mcp"])
    async with stdio_client(params) as io,ClientSession(*io) as client:
        await client.initialize()
        assert {t.name for t in (await client.list_tools()).tools}=={"meters","control","send_advice"}
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            task=asyncio.create_task(client.call_tool("meters",{"seconds":.6}))
            for i in range(10):
                await asyncio.sleep(.05)
                for ident,bus in [("a","Kick"),("b","Bass")]:
                    msg=dict(bus=bus,id=ident*32,seq=i,rate=44100,peak=-3,rms=-12,corr=.9,bands=[-11]*5)
                    for packet in [b"{}",json.dumps(msg).encode()]:
                        sock.sendto(packet,("127.0.0.1",48761))
            result=await task
            assert not result.isError and len(result.structuredContent["instances"])==2,result
        assert (await client.call_tool("control",{"action":"record"})).isError
        path=Path(temp)/"Library/Application Support/CubaseBridge"
        for key in ["../bad","c"*32,"a"*32]:
            response=await client.call_tool("send_advice",{"instance_id":key,"message":"Kick test"})
            assert response.isError==(key!="a"*32)
        assert (path/("a"*32+".txt")).read_text()=="Kick test"
        assert not (path/("b"*32+".txt")).exists()
    print("MCP UDP MIDI mock OK")
with tempfile.TemporaryDirectory() as temp: asyncio.run(test())
