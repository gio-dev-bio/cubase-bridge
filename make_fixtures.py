import math, wave, struct
from pathlib import Path
Path('fixtures').mkdir(exist_ok=True)
for name in ['Flat','Sub6','Kick43']:
    fs=[43] if name=='Kick43' else [30,55,110,220,450,900,1800,3600,7200,14400]
    with wave.open('fixtures/'+name+'.wav','wb') as w:
        w.setparams((1,2,44100,0,'NONE',''))
        samples=[round(32767*.015*sum((10**.3 if j==0 and name=='Sub6' else 1)*math.sin(2*math.pi*h*i/44100+.4*j) for j,h in enumerate(fs))) for i in range(44100)]
        w.writeframes(struct.pack('<44100h',*samples)*4)
