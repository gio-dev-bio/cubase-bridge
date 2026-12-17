import os,json,time,tempfile,threading
from pathlib import Path
import rack_tools as rt
from unittest.mock import Mock

with tempfile.TemporaryDirectory() as d:
    rt.directory=Path(d)
    rack='1'*32
    token='2'*32
    state={'rack':rack,'armed':True,'slots':[{'token':token},{},{}]}
    (rt.directory/(rack+'.live')).write_text(json.dumps(state))
    assert rt.discover()==[state]
    def denied(**kw):
        try:rt.talk(**kw)
        except ValueError:return
        raise AssertionError
    denied(rack='../oops',slot=1,token=token,action='list')
    denied(rack=rack,slot=1,token=token,action='edit')
    denied(rack=rack,slot=1,token='3'*32,action='list')
    rt.automix.mode='Control'
    received=[]
    def respond():
        path=rt.directory/(rack+'.cmd')
        for _ in range(240):
            time.sleep(.015)
            if path.exists():
                msg=json.loads(path.read_bytes())
                received.append(msg['action'])
                path.unlink()
                (rt.directory/(rack+'.reply')).write_text(json.dumps({'nonce':msg['nonce'],'ok':True}))
                return
    t=threading.Thread(target=respond)
    t.start()
    assert rt.talk(rack,1,token,'edit',changes=[{'id':'1','expected':0,'value':1}],apply=True)=={'ok':True}
    t.join()
    assert received==['edit']
    print('Mailbox gates, identity and reply OK')
