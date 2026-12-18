import sys,tempfile,json,time,threading,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import server as s,automix as a,rack_tools as rt,engine
from unittest.mock import patch
def test():
    msgs=[dict(jsonrpc='2.0',method=m,id=i,params=p) for i,(m,p) in enumerate([('initialize',{}),('tools/list',{}),('tools/call',{'name':'bridge_status'}),('tools/call',{'name':'rack_undo'})])]
    rows=subprocess.check_output(['/bin/sh',str(Path(__file__).with_name('launch.sh'))],input=''.join(json.dumps(m)+'\n' for m in msgs).encode()).splitlines()
    init,ls,status,blocked=[json.loads(line)['result'] for line in rows]
    assert init['serverInfo']['name']=='cubase-native' and not status['isError'] and blocked['isError']
    print('stdio OK',len(ls['tools']))
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        rt.directory=d
        engine.folder=d
        a.home=d
        k='a'*32
        t='b'*32
        args=dict(rack=k,slot=1,token=t)
        live=d/(k+'.live')
        live.write_text(json.dumps(dict(rack=k,armed=True,slots=[dict(slot=1,token=t,ready=True),dict(slot=2),dict(slot=3)])))
        assert len(rt.discover())==1
        def deny(name,kwargs):
            try:s.call(name,kwargs)
            except ValueError:return
            raise AssertionError(name)
        deny('rack_bypass',dict(args,bypass=False,apply=True))
        a.mode='Control'
        deny('rack_parameters',dict(args,token='c'*32))
        deny('rack_bypass',dict(args,bypass=False,apply='false'))
        deny('rack_edit',dict(args,changes=[dict(id='x',expected=0,value=2)]))
        def fake():
            req=d/(k+'.cmd')
            for action in ['list','edit','edit','bypass','undo']:
                for i in range(400):
                    if req.exists():break
                    time.sleep(.01)
                q=json.loads(req.read_text())
                req.unlink()
                assert q['action']==action and q['expiry']>time.time()*1000
                (d/(k+'.reply')).write_text(json.dumps(dict(nonce=q['nonce'],submitted=q.get('apply',False))))
        th=threading.Thread(target=fake,daemon=True)
        th.start()
        s.call('rack_parameters',dict(args,full=True))
        for flag in [False,True]:
            assert s.call('rack_edit',dict(args,changes=[dict(id='1',value=.4,expected=.2)],apply=flag))['submitted']==flag
        s.call('rack_bypass',dict(args,bypass=False,apply=True))
        s.call('rack_undo',args)
        th.join()
        print('Rack simulation OK')
        master='d'*32
        words={k:a.encode(-3.2),t:a.encode(-3.2,88,1.5,route='Mid')}
        live={i:dict(bus=b,rate=44100,mix_word=0) for i,b in [(k,'Kick'),(t,'Bass'),(master,'Master')]}
        changes={i:dict(bus=live[i]['bus'],before=0,after=w,**a.decode(w)) for i,w in words.items()}
        def send(rows,reverse=False):
            for i,r in rows.items():
                assert r['after']==words[i]
                live[i]['mix_word']=r['before' if reverse else 'after']
            return True
        def capture(sec):
            return {i:[(0,dict(v,rms=-20,start=0,peak=-7))]*4 for i,v in live.items()}
        with patch.object(a,'current',lambda:live),patch.object(a,'plan',return_value=dict(master_id=master,changes=changes)) as planner,patch.object(a,'send',send),patch.object(engine,'capture',capture),patch.object(engine,'master_report',lambda *args:{}),patch.object(a,'ms',lambda q:[]):
            preview=a.run()
            pid=preview['preview_id']
            planner.side_effect=AssertionError('replan')
            deny('apply_preview',dict(preview_id='bad'))
            assert s.call('apply_preview',dict(preview_id=pid))['status']=='applied'
            assert planner.call_count==1 and live[t]['mix_word']==words[t]
            deny('apply_preview',dict(preview_id=pid))
            assert a.run('undo')['status']=='restored'
            print('Preview regression OK',a.decode(words[t]))
if __name__=='__main__': test()
