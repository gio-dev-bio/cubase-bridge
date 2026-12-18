import sys,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import server, identity, rack_tools as rt, tempfile, json
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
    rt.directory=Path(d)/'Racks'
    rt.directory.mkdir()
    a='a'*32
    b='b'*32
    def write(i,label):
        (rt.directory/(i+'.live')).write_text(json.dumps(dict(rack=i,label=label,armed=True,slots=[dict(slot=j) for j in (1,2,3)])))
    write(a,'')
    write(b,'Bass')
    server.automix.mode='Control'
    def setname(i,e,l,apply=True):
        return server.call('rack_set_label',dict(rack=i,expected=e,label=l,apply=apply))
    assert not setname(a,'','Kick',False)['applied']
    assert setname(a,'','Kick')['applied']
    for args in [(a,'','X'),(a,'Kick','BASS'),(b,'Bass','X')]:
        try: setname(*args)
        except ValueError: pass
        else: raise AssertionError(args)
    ms={'1':dict(bus='kick'),'2':dict(bus='Bass')}
    assert {x['label']:x['monitor'] for x in identity.match(rt.discover(),ms)}=={'Kick':'1','Bass':'2'}
    ms['3']=dict(bus='KICK')
    assert any(x['status']=='ambiguous' for x in identity.match(rt.discover(),ms))
    setname(a,'Kick','')
    assert any(x['status']=='unlabeled' for x in identity.match(rt.discover(),ms))
    write(a,'Bass')
    assert all(x['status']=='ambiguous' for x in identity.match(rt.discover(),ms))
    print('Identity OK')
