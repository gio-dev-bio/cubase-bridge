"""Local project measurements. Never writes to audio or transport."""
import hashlib
import itertools
import json
import math
import os
import re
import tempfile
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from typing import Literal

import compact
import engine
import rack_tools as rt
from registry import server

metrics = deque(maxlen=256)
profiles = ('pro-q 4', 'pro-c 2', 'pro-c 3')
aliases = {'Kick': ('kick','cassa','bd'), 'Bass': ('bass','basso','sub','bassline'),
           'Drums': ('drums','drum','percussion','batteria','perc'),
           'Music': ('music','musica','synth','keys'), 'Voice': ('vocal','vox','voice','voce','vocals'),
           'Master': ('master','stereo out'), 'FX': ('fx','effects')}


def roles(label):
    words = ' ' + re.sub(r'[^a-z]+',' ',label.lower()).strip() + ' '
    return [k for k, names in aliases.items() if any(' '+n+' ' in words for n in names)]


def path(project, tag):
    if not project.strip() or len(project)>96:
        raise ValueError('Specify a unique project key')
    root = engine.folder / 'NativeStudio'
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if root.is_symlink():
        raise ValueError('Unexpected storage location')
    return root / (hashlib.sha256(project.encode()).hexdigest()+'.'+tag+'.json')


def save(file, value):
    with tempfile.NamedTemporaryFile(dir=file.parent,delete=False,mode='w') as f:
        try:
            json.dump(value,f,allow_nan=False,separators=(',',':'))
            f.flush()
            os.replace(f.name,file)
        finally:
            if os.path.exists(f.name):
                os.unlink(f.name)


def load(file):
    if file.is_symlink() or not file.is_file():
        raise ValueError('No saved measurement for this project')
    return json.loads(file.read_text())


@server.tool()
def fabfilter_map(rack:str, slot:int, token:str, query:str='', offset:int=0, refresh:bool=False):
    """Explicit local inventory for Pro-Q 4, Pro-C 2/3, even bypassed. Filter by name/ID or * for 24-row pages. Use rack_parameters for live values."""
    live = next((r for r in rt.discover() if r['rack']==rack),None)
    if not live or slot not in (1,2,3) or offset<0:
        raise ValueError('Refresh rack_list')
    s=live['slots'][slot-1]
    if not s.get('ready') or s.get('token')!=token or not rt.identifier.fullmatch(token):
        raise ValueError('Slot changed')
    name=s['name']
    if name.casefold().removeprefix('fabfilter ') not in profiles:
        raise ValueError('Unsupported profile')
    key=(rack,slot,token,name)
    if refresh or key not in maps:
        rows=[]
        total=None
        while total is None or len(rows)<total:
            data=server.tools['rack_parameters'](rack,slot,token,offset=len(rows),full=True)
            if total is None:
                total=data['matches']
            if total!=data['matches'] or not 1<=total<=4096 or not data['parameters']:
                raise ValueError('Unstable parameter count')
            rows.extend({k:p[k] for k in ('id','name','unit','steps','automatable') if k in p}
                        for p in data['parameters'])
        if len(rows)!=total or len({p['id'] for p in rows})!=total:
            raise ValueError('Inconsistent parameter IDs')
        if len(maps)>=32:
            maps.pop(next(iter(maps)))
        maps[key]=rows
    rows=maps[key]
    result=dict(plugin=name,count=len(rows),signature=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()[:16])
    if query:
        found=[p for p in rows if query=='*' or query==p['id'] or query.casefold() in p['name'].casefold()]
        result.update(matches=len(found),parameters=found[offset:offset+24])
    return result


maps={}


@server.tool()
def rack_batch(racks:list[str]):
    """Read up to eight distinct Rack IDs concurrently. No writes. Verify labels first."""
    if not 1<=len(racks)<=8 or len(set(racks))!=len(racks):
        raise ValueError('Use 1–8 distinct racks')
    def one(r):
        try:
            return server.tools['rack_list'](active_rack=r)
        except (ValueError,OSError,KeyError) as e:
            return dict(rack=r,error=str(e)[:160])
    if not all(rt.identifier.fullmatch(r) for r in racks):
        raise ValueError('Invalid ID')
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(one,racks))


def overlap(rows, limit):
    # Compare coincident windows only. Missing timestamps never imply simultaneity.
    tracks={}
    for k,q in rows.items():
        if q[-1][1]['bus'] in ('Master','Mix'):
            continue
        tracks[k]={(p['rate'],p['start']):(t,p) for t,p in q
                   if 'start' in p and int(p['start'])>=0 and not p.get('gaps')}
    candidates=[]
    skipped=0
    for a,b in itertools.combinations(tracks,2):
        x,y=tracks[a],tracks[b]
        common=[k for k in x.keys()&y.keys() if abs(x[k][0]-y[k][0])<.5]
        if len(common)<2:
            skipped+=1
            continue
        for i,(lo,hi) in enumerate(zip(engine.edges,engine.edges[1:])):
            values=[]
            for k in common:
                u,v=x[k][1],y[k][1]
                if 'tone' not in u or 'tone' not in v:
                    continue
                l,r=u['tone'][i],v['tone'][i]
                if min(l,r)>-55 and abs(l-r)<=9 and min(u['rms'],v['rms'])>-70:
                    values.append(min(l,r))
            if len(values)>=max(2,len(common)*.5):
                candidates.append((median(values),a,b,lo,hi,len(values),len(common)))
    out=[]
    for level,a,b,lo,hi,hits,total in sorted(candidates,reverse=True)[:limit]:
        detail=engine.pair(rows[a],rows[b],lo,hi)
        out.append(dict(ids=[a,b],hz=[lo,hi],shared_db=round(level,2),hits=hits,
                        windows=total,fft=detail.get('strongest')))
    return dict(possible_masking=out, unaligned_pairs=skipped, candidates=len(candidates),
                missing_tone=[k for k in tracks if 'tone' not in rows[k][-1][1]])


@server.tool()
def project_review(seconds:float=3,offset:int=0,limit:int=12,top:int=6):
    """One capture of all sending monitors. Page levels, suggest roles from labels and rank possible masking, not proof. Only one project open."""
    if offset<0 or not 1<=limit<=100 or not 1<=top<=20:
        raise ValueError('Invalid range')
    rows=engine.capture(seconds)
    data=compact.audio(engine.summary(rows))
    data['instances'].sort(key=lambda p:p['id'])
    data.update(total=len(rows),instances=data['instances'][offset:offset+limit],
                racks=[dict(rack=r['rack'],label=r.get('label',''),suggestions=roles(r.get('label','')))
                       for r in rt.discover()],**overlap(rows,top))
    return data


def measurement(q):
    valid=[p for _,p in q if p['rms']>-70 and 'tone' in p and not p.get('gaps')]
    if len(valid)<2 or len({(p['rate'],p['bus']) for p in valid})!=1:
        raise ValueError('Need clean, audible windows with 10 bands')
    def mean_db(values):
        return 10*math.log10(sum(10**(v/10) for v in values)/len(values))
    return dict(rate=valid[0]['rate'],bus=valid[0]['bus'],rms=mean_db([p['rms'] for p in valid]),
                peak=max(p['peak'] for p in valid),corr=median(p['corr'] for p in valid),
                bands=[mean_db([p['tone'][i] for p in valid]) for i in range(10)],
                windows=len(valid))


@server.tool()
def compare_pass(project:str, instance_id:str, action:Literal['pre','post','reference','compare'], seconds:float=4):
    """Save pre or reference; post compares same ID and positions. compare uses stored reference. Offline RMS compensation only, never changes gain."""
    is_ab=action in ('pre','post')
    file=path(project,'pre' if is_ab else 'ref')
    q=engine.capture(seconds).get(instance_id,[])
    if not q:
        raise ValueError('Monitor unavailable')
    if is_ab:
        frames={p['start']:p for _,p in q if 'start' in p and int(p['start'])>=0 and not p.get('gaps')
                and 'tone' in p and p['rms']>-70}
        if len(frames)<2:
            raise ValueError('Need two valid timeline positions')
        if action=='pre':
            save(file,dict(id=instance_id,frames={k:{field:p[field] for field in
                ('tone','peak','rms','rate','bus','corr')} for k,p in frames.items()}))
            return dict(saved='pre',windows=len(frames))
        before=load(file)
        keys=frames.keys()&before['frames'].keys()
        if before['id']!=instance_id or len(keys)<max(2,.5*max(len(frames),len(before['frames']))):
            raise ValueError('Repeat same passage on same monitor')
        base=measurement([(0,before['frames'][k]) for k in keys])
        now=measurement([(0,frames[k]) for k in keys])
        if (base['rate'],base['bus'])!=(now['rate'],now['bus']):
            raise ValueError('Rate or bus changed')
    else:
        now=measurement(q)
        if action=='reference':
            save(file,now)
            return dict(saved='reference',windows=now['windows'])
        base=load(file)
    gain=base['rms']-now['rms']
    return dict(windows=now['windows'],match_gain_db=round(gain,2),edges_hz=engine.edges,
                matched_band_delta_db=[round(x+gain-y,2) if min(x,y)>-100 else None
                                       for x,y in zip(now['bands'],base['bands'])],
                matched_peak_delta_db=round(now['peak']+gain-base['peak'],2),
                correlation_delta=round(now['corr']-base['corr'],4))


@server.tool()
def project_memory(project:str,action:Literal['save','recall','diff'],racks:list[str],offset:int=0):
    """Save or compare compact active settings of selected racks. Manual project key. No audio, no automatic restore. Page by rack."""
    file=path(project,'settings')
    if offset<0 or not racks or len(set(racks))!=len(racks) or not all(rt.identifier.fullmatch(r) for r in racks):
        raise ValueError('Choose distinct Rack IDs')
    if action=='recall':
        saved=load(file)
        return [saved.get(r,dict(rack=r,status='not_saved')) for r in racks[offset:offset+1]]
    state={}
    for i in range(0,len(racks),8):
        for r in rack_batch(racks[i:i+8]):
            if 'error' in r or any('error' in s for s in r['slots']):
                raise ValueError('Incomplete capture, settings not saved')
            for slot in r['slots']:
                slot.pop('cursor',None)
                slot.pop('token',None)
            state[r['rack']]=r
    if action=='save':
        save(file,state)
        return dict(saved=len(state))
    old=load(file)
    return dict(changed=[r for r in racks if old.get(r)!=state[r]],not_compared=sorted(old.keys()-state.keys()))


@server.tool()
def session_cost():
    """Last 256 tool calls, output text bytes and handler latency. Tokens only when an offline tokenizer is available."""
    result={}
    for name,ms,n,t in metrics:
        d=result.setdefault(name,dict(calls=0,bytes=0,ms=0,tokens=0))
        d['calls']+=1
        d['bytes']+=n
        d['ms']=round(d['ms']+ms,2)
        d['tokens']=None if t is None or d['tokens'] is None else d['tokens']+t
    return dict(encoding='o200k_base' if tokenizer else None,outputs=result)


def offline_tokenizer():
    # Only use a locally cached vocabulary. Never trigger a download.
    try:
        import tiktoken
        cache=os.environ.get('TIKTOKEN_CACHE_DIR',os.environ.get('DATA_GYM_CACHE_DIR',os.path.join(tempfile.gettempdir(),'data-gym-cache')))
        url='https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken'
        if not cache or not os.path.isfile(os.path.join(cache,hashlib.sha1(url.encode()).hexdigest())):
            return None
        from unittest.mock import patch
        with patch('tiktoken.load.read_file',side_effect=RuntimeError('offline')):
            return tiktoken.get_encoding('o200k_base')
    except Exception:
        return None


tokenizer=offline_tokenizer()


def record(name,start,msg):
    ms=(time.perf_counter()-start)*1000
    count=None
    if tokenizer:
        try:
            count=len(tokenizer.encode_ordinary(msg))
        except Exception:
            pass
    metrics.append((name,ms,len(msg.encode()),count))
