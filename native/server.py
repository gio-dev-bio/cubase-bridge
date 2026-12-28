import sys,os,json,inspect,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import engine,automix,bridge,rack_tools,studio,time
from registry import server,spec,check
os.environ['CB_MANAGED']='1'
automix.mode={'--control':'Control','--assistant':'Assistant'}.get(sys.argv[1] if len(sys.argv)==2 else '', 'Monitor')
rack_tools.register(server)
import identity
identity.register(server,rack_tools)
automix.register(server)
import transport
transport.register(server)
def transport_write(k):
    return k.startswith('transport_') and k!='transport_status'


@server.tool()
def cubase_live_racks():
    """Read fresh Rack slots and bypass. Labels must be verified before targeting."""
    return dict(racks=rack_tools.discover())

@server.tool()
def bridge_status():
    """Report transport, permissions, rack count and optional audio receiver state."""
    d=rack_tools.directory
    return dict(version='1.3.0-rc10',transport='stdio',mode=automix.mode,racks=len(rack_tools.discover()),
                mailbox_exists=d.is_dir(),mailbox_writable=os.access(d,os.W_OK),listener=bool(engine.listener and engine.listener.is_alive()),
                monitor_frames=len(automix.current()),midi=transport.link is not None,midi_error=transport.error)

specs={k:spec(v) for k,v in server.tools.items()}
specs['rack_edit']['inputSchema']['properties']['changes']=dict(type='array',minItems=1,maxItems=16,items=dict(type='object',additionalProperties=False,required=['id','expected','value'],properties={'id':dict(type='string'),**{k:dict(type='number',minimum=0,maximum=1) for k in ['expected','value']}}))
for key,entry in specs.items():
    edit=transport_write(key) or key in ('project_memory','compare_pass','rack_set_label','rack_edit','rack_bypass','rack_undo','apply_preview','set_mid_side','auto_mix','send_advice','snapshot')
    entry['annotations']=dict(readOnlyHint=not edit,openWorldHint=False,destructiveHint=edit)

def call(name,args):
    f=server.tools[name]
    if not isinstance(args,dict): raise ValueError('arguments')
    inspect.signature(f).bind(**args)
    for k,v in args.items(): check(v,specs[name]['inputSchema']['properties'][k])
    if name=='transport_status' and automix.mode!='Control':
        raise ValueError('Usa il profilo cubase_control per il trasporto')
    if transport_write(name) or name in ('rack_set_label','rack_edit','rack_bypass','rack_undo','apply_preview','set_mid_side') or (name=='auto_mix' and args.get('action','preview')!='preview'):
        if automix.mode!='Control': raise ValueError('Control richiesto all’avvio del server')
    if name=='apply_preview' or (name=='auto_mix' and args.get('action')=='undo'):
        if name=='apply_preview' and not transport.ready()['playing']:
            raise ValueError('Avvia la riproduzione')
        if name=='auto_mix': transport.ready()
    if name=='rack_edit':
        rows=args['changes']
        if any(set(r)!={'id','expected','value'} for r in rows) or len({r['id'] for r in rows})!=len(rows): raise ValueError('Cambi duplicati o incompleti')
    if name.startswith('rack_') and name not in ('rack_list','rack_identify') and not os.access(rack_tools.directory,os.W_OK):
        raise PermissionError('Accesso richiesto alla cartella Racks anche per interrogare i parametri')
    if name in ('trend','spectrum','key_candidates','mix_state','set_mid_side'): engine.start()
    return f(**args)

def respond(m):
    if not isinstance(m,dict): return dict(jsonrpc='2.0',id=None,error=dict(code=-32600,message='Invalid request'))
    if 'id' not in m:return
    base=dict(jsonrpc='2.0',id=m['id'])
    method=m.get('method')
    p=m.get('params',{})
    if not isinstance(p,dict):return dict(base,error=dict(code=-32602,message='Invalid params'))
    if method=='initialize':
        v=p.get('protocolVersion')
        result=dict(protocolVersion=v if v in ['2024-11-05','2025-03-26','2025-06-18','2025-11-25'] else '2025-06-18',capabilities={'tools':{}},serverInfo=dict(name='cubase-native',version='1.3.0-rc10'))
    elif method=='ping':result={}
    elif method=='tools/list':result={'tools':list(specs.values())}
    elif method in ('resources/list','prompts/list','resources/templates/list'):result={method.split('/')[0] if 'templates' not in method else 'resourceTemplates':[]}
    elif method=='tools/call':
        start=time.perf_counter()
        try:
            value=call(p['name'],p.get('arguments',{}))
            msg=json.dumps(value,allow_nan=False,separators=(",",":"),ensure_ascii=False)
            error=False
        except Exception as e:
            msg=type(e).__name__+': '+str(e)[:320]
            error=True
        studio.record(p.get("name") if isinstance(p.get("name"),str) and p.get("name") in specs else "unknown",start,msg)
        result=dict(isError=error,content=[dict(type='text',text=msg)])
    else:return dict(base,error=dict(code=-32601,message='Method not found'))
    return dict(base,result=result)

if __name__=='__main__':
    if automix.mode=='Control':
        try:transport.connect()
        except Exception:pass
    for line in sys.stdin.buffer:
        try:
            if len(line)>1048576:raise ValueError()
            reply=respond(json.loads(line,parse_constant=lambda x:None))
            if reply: print(json.dumps(reply,allow_nan=False),flush=True)
        except Exception:
            print('{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Invalid JSON"}}',flush=True)

