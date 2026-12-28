import math, wave, struct, random
from pathlib import Path
from array import array
import sys
root=Path("fixtures")
root.mkdir(exist_ok=True)
for sr in [44100,48000,88200,96000]:
    for name in ['Flat','Sub6','Kick43','Pink','Sweep','Hits']:
        rng=random.Random(4000)
        pink=[0.0]*16
        stereo=name in ('Pink','Hits','Sweep')
        data=array('h')
        fs=[43] if name=='Kick43' else [30,55,110,220,450,900,1800,3600,7200,14400]
        for i in range(4*sr):
            t=i/sr
            if name=='Pink':
                j=min(15,((i+1)&-(i+1)).bit_length()-1)
                pink[j]=rng.uniform(-1,1)
                x=.025*(sum(pink)+rng.uniform(-1,1))
            elif name=='Sweep':
                k=math.log(18000/25)/4
                x=.15*math.sin(2*math.pi*25*math.expm1(k*t)/k)
            elif name=='Hits':
                q=t%.5
                x=.04*math.sin(2*math.pi*55*t)+.18*math.exp(-q*140)*math.sin(2*math.pi*1800*t)
            else:
                x=.015*sum((10**.3 if j==0 and name=='Sub6' else 1)*math.sin(2*math.pi*h*t+.4*j) for j,h in enumerate(fs))
            data.append(round(x*32767))
            if stereo:data.append(round(-.6*x*32767))
        if sys.byteorder!='little':data.byteswap()
        with wave.open(str(root/f"{sr}-{name}.wav"),"wb") as w:
            w.setparams((2 if stereo else 1,2,sr,0,'NONE',''))
            w.writeframes(data.tobytes())
