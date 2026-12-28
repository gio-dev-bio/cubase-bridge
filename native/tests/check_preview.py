import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import automix as a,engine,control_config,server
from unittest.mock import patch
assert {'auto_mix','apply_preview','mix_state'}<=set(control_config.TOOLS)<=set(server.specs)
a.mode='Control'
data={'k':{'bus':'Kick','rate':44100,'start':'8192','mix_word':0},'m':{'bus':'Master','start':'8192','rate':44100,'peak':-6,'rms':-16,'corr':1}}
rows={k:[(0,p)]*6 for k,p in data.items()}
word=a.encode(-2)
def send(changes,reverse=False):
    assert changes['k']['after']==word
    data['k']['mix_word']=0 if reverse else word
    return True
with patch.object(a,'current',return_value=data),patch.object(a,'record',side_effect=lambda x:x),patch.object(engine,'capture',return_value=rows),patch.object(a,'send',side_effect=send),patch.object(a,'plan',return_value=dict(master_id='m',changes={'k':dict(before=0,after=word,bus='Kick')})) as plan:
    preview=a.run()
    assert data['k']['mix_word']==0
    for bad in ['bad',None]:
        try:a.run('apply',preview_id=bad)
        except ValueError:pass
        else:raise AssertionError()
    r=a.run('apply',preview_id=preview['preview_id'])
    assert r['status']=='applied' and plan.call_count==1,r
    assert a.run('undo')['status']=='restored' and data['k']['mix_word']==0
print('Preview, exact apply, invalid token and undo passed')
