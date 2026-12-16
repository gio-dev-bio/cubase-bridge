import json, os, re, socket, sys, time
from typing import Literal
from mcp.server.fastmcp import FastMCP

server = FastMCP("Cubase Bridge")
actions = {"play": 20, "stop": 21, "loop": 22, "mute": 23, "solo": 24}
Action = Literal["play", "stop", "loop", "mute", "solo"]
buses = ("Kick","Bass","Mix","Drums","Music","Voice","FX")

def valid(p):
    if not isinstance(p,dict) or set(p) != set("id bus seq rate peak rms corr bands".split()):
        return False
    if not re.fullmatch("[0-9a-f]{32}",str(p["id"])) or p["bus"] not in buses:
        return False
    if not isinstance(p["bands"],list) or len(p["bands"])!=5:
        return False
    nums = [p["peak"],p["rms"],p["corr"],p["rate"],*p["bands"]]
    return (all(type(v) in (float,int) and -200<=v<=768000 for v in nums)
            and type(p["seq"]) is int and isinstance(p["id"],str)
            and abs(p["corr"])<=1.001 and p["rate"]>=8000)

@server.tool()
def meters(seconds: float=1.0) -> dict[str,object]:
    """Capture live meters for 0.3 to 5 seconds. Sample peak max, last window RMS, correlation and band RMS in dBFS."""
    if not 0.3<=seconds<=5:
        raise ValueError("Durata 0.3–5 s")
    results={}
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1",48761))
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            sock.settimeout(max(.001,end-time.monotonic()))
            try:
                p=json.loads(sock.recv(2048))
                if not valid(p): continue
            except socket.timeout: break
            except (ValueError,RecursionError): continue
            key=p["id"]
            if key not in results and len(results)>=64: continue
            old=results.get(key,{})
            p["peak_max"]=max(old.get("peak_max",-120),p["peak"])
            p["windows"]=old.get("windows",0)+1
            results[key]=p
    return {"status":"ok" if results else "no_signal_packets",
            "bands_Hz":[20,60,120,300,4000,20000],"instances":list(results.values())}

def output():
    import rtmidi
    return rtmidi.MidiOut()

@server.tool()
def control(action: Action) -> str:
    """Send a mapped control pulse. Loop, mute and solo toggle. No state feedback."""
    name=os.getenv("CUBASE_BRIDGE_PORT","")
    if not name or action not in actions:
        raise ValueError("Controllo disattivato o comando non valido")
    midi=output()
    ports=midi.get_ports()
    if ports.count(name)!=1:
        raise ValueError("Porta assente o ambigua")
    midi.open_port(ports.index(name))
    try:
        for v in (127,0):
            midi.send_message([0xbf,actions[action],v])
            time.sleep(.045)
    finally:
        midi.close_port()
    return "Impulso MIDI inviato, esito in Cubase non verificato"

if __name__=="__main__":
    cmd=sys.argv[1] if len(sys.argv)>1 else "watch"
    if cmd=="mcp": server.run(transport="stdio")
    elif cmd=="ports": print(*output().get_ports(),sep="\n")
    elif cmd=="watch":
        try:
            while True:
                data=meters(.6)
                if not data["instances"]: print("In attesa di Cubase Monitor…")
                for p in data["instances"]:
                    print("%-6s %s  MAX %6.1f  RMS %6.1f  LR %+.2f  | "%(
                        p["bus"],p["id"][:6],p["peak_max"],p["rms"],p["corr"]),
                        " ".join("%6.1f"%x for x in p["bands"]),flush=True)
        except KeyboardInterrupt: pass
    elif cmd=="meters": print(json.dumps(meters(),indent=2))
    else: print(control(cmd))
