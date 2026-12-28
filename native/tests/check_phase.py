import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).parent.parent))
import engine
def test(a,b):
    def series(v):
        for i,angle in enumerate(v):
            data=bytearray(4352)
            data[8]=192
            data[4104]=angle
            yield i*.18,dict(rate=44100,start=str(8192*i),fft=data)
    return engine.pair(list(series(a)),list(series(b)),20,300)['strongest']
assert test([127]*8,[127]*8)['phase_deg']==0
assert abs(test([1,253]*4,[127]*8)['phase_deg'])==180
assert test([0,40,80,120,160,200,240],[127]*7)['phase_deg'] is None
assert test([0]*3,[127]*3)['phase_deg'] is None
assert test([255]*8,[127]*8)['phase_deg'] is None
print('MCP phase tests passed')
