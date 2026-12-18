import os,sys,queue,json,time
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from unittest.mock import patch
import server,transport as t,midi_link as ml
from registry import server as registry
assert len([n for n in registry.tools if n.startswith('transport_')])==7
assert server.specs['transport_status']['annotations']['readOnlyHint']
assert not server.specs['transport_stop']['annotations']['readOnlyHint']
def reject(f):
    try:f()
    except (ValueError,RuntimeError,PermissionError):return
    raise AssertionError('unsafe operation')
reject(lambda:server.call('transport_play',{}))
reject(lambda:t.position('00:01:00:12'))
x=ml.Link.__new__(ml.Link)
x.responses=queue.Queue(64)
x.partial=bytearray()
x.feed(ml.PREFIX+b'{"id":')
x.feed(b'"abc"}\xf7')
assert x.responses.get_nowait()['id']=='abc'
state=dict(playing=False,cycle=True,position='7.1.1.0',recording=False,bpm=120,id='test')
def reply(op='status',**kw):
    if op=='play':state.update(playing=True)
    if op=='stop':state.update(playing=False,position='1.1.1.0')
    if op=='cycle':state.update(cycle=kw['enabled'])
    if op=='locate':state.update(position=kw['time'])
    if op=='pass':state.update(playing=True,result='running',polls=0)
    if state.get('result')=='running' and op=='status':
        state['polls']+=1
        if state['polls']>=2:state.update(playing=False,result='boundary')
    return state.copy()
server.automix.mode='Control'
with patch.object(t,'ask',reply),patch.object(t.engine,'start'):
    call=lambda n,**kw:server.call('transport_'+n,kw)
    assert call('play')['playing']
    assert call('pause')['position']=='7.1.1.0'
    assert call('locate',bar=12)['position']=='12.1.1.0'
    assert call('loop',enabled=False)['cycle']==False
    call('loop',enabled=True)
    reject(lambda:call('analyze',bars=9))
    for bars in (8,16):
        r=call('analyze',bars=bars)
        assert r['end_bar']==12+bars
        for i in range(50):
            if t.result['status']!='running':break
            time.sleep(.025)
        assert t.result['status']=='complete' and state['cycle'] and not t.result['signal']
    state['recording']=True
    for op in ('stop','play','pause','analyze'):reject(lambda:call(op))
print('Transport simulation OK')
