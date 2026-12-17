import os,subprocess,sys,json,time,asyncio,tempfile
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
tmp=tempfile.TemporaryDirectory()
os.environ["HOME"]=tmp.name
import manager as m
async def run():
    async with stdio_client(StdioServerParameters(command=sys.executable,args=["manager.py","--client"],env=dict(os.environ))) as io,ClientSession(*io) as client:
        await client.initialize()
        async def call(tool,fail=False,**args):
            res=await client.call_tool(tool,args)
            assert bool(res.isError)==fail,res
            if fail:return
            return res.structuredContent or json.loads(res.content[0].text)
        async def audio(want):
            for i in range(60):
                if Path("probe-value.txt").exists() and Path("probe-value.txt").read_text().strip()==want:
                    print("Confirmed output",want,flush=True)
                    return
                await asyncio.sleep(.05)
            raise RuntimeError("expected "+want)
        for i in range(25):
            r=await call("rack_list")
            if r["racks"]:break
            await asyncio.sleep(.1)
        print(r,flush=True)
        a=r["racks"][0]
        dest=dict(rack=a["rack"],slot=1,token=a["slots"][0]["token"])
        got=await call("rack_parameters",**dest,search="Gain")
        p=got["parameters"][0]
        print(p,flush=True)
        await audio("0.500000")
        changes=[dict(id=p["id"],expected=.5,value=.25)]
        await call("rack_edit",True,**dest,changes=changes,apply=True)
        with m.connect() as c:c.post("/configure",json={"mode":"Control"}).raise_for_status()
        await call("rack_edit",**dest,changes=changes)
        await audio("0.500000")
        await call("rack_edit",**dest,changes=changes,apply=True)
        await audio("0.250000")
        await call("rack_edit",True,**dest,changes=changes,apply=True)
        await call("rack_undo",**dest)
        await audio("0.500000")
        await call("rack_bypass",**dest,bypass=True,apply=True)
        await audio("1.000000")
        await call("rack_undo",**dest)
        await audio("0.500000")
        print("Full round trip OK")
p=m.launch()
try:
    for _ in range(80):
        try:m.health();break
        except Exception:time.sleep(.1)
    proc=subprocess.Popen(sys.argv[1:])
    try:asyncio.run(run())
    finally:proc.terminate();proc.wait()
finally:m.stop(p)
