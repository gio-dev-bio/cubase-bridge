import re,threading,time,statistics
import automix,engine,midi_link
link=None
error=''
lock=threading.RLock()
result={'status':'idle'}
cancel=threading.Event()
def connect():
    global link,error
    if link is None:
        try:link=midi_link.Link()
        except Exception as e:
            error=str(e)
            raise
        error=''
    return link

def ask(op='status',**kw):
    return connect().request(op,**kw)

def position(s):
    if not isinstance(s,str) or not re.fullmatch(r'\s*\d+(?:\s*\.\s*\d+){3}\s*',s):
        raise ValueError('Imposta il display primario su Misure e movimenti')
    return tuple(map(int,s.split('.')))

def verify(pred,**kw):
    for _ in range(12):
        time.sleep(.075)
        s=ask(**kw)
        if pred(s):return s
    raise RuntimeError('Stato non confermato da Cubase: '+str(s))

def ready():
    s=ask()
    if s.get('recording') is not False or type(s.get('playing')) is not bool:
        raise RuntimeError('Registrazione attiva o stato non disponibile')
    return s

def locate(t):
    if not (1<=t[0]<=999999 and 1<=t[1]<=999 and 1<=t[2]<=999 and 0<=t[3]<=9999):
        raise ValueError('Posizione fuori intervallo')
    ask('locate',time='.'.join(map(str,t)))
    return verify(lambda s:position(s.get('position'))==t)

def loop(enabled):
    s=ready()
    if type(s.get('cycle')) is not bool:raise ValueError('Stato Cycle non disponibile')
    if s['cycle']!=enabled:ask('cycle',enabled=enabled)
    return verify(lambda r:r.get('cycle')==enabled)

def stop_now():
    s=ready()
    if s['playing']:ask('stop')
    return verify(lambda x:x.get('playing') is False)

def idle():
    if result['status']=='running':raise RuntimeError('Analisi attiva. Usa transport_stop per interrompere.')

def collect(data,after):
    with engine.lock:
        for i,q in engine.cache.items():
            dest=data.setdefault(i,[])
            cutoff=dest[-1][0] if dest else after
            dest.extend((t,p['bus'],p['peak'],p['rms'],p.get('true_peak')) for t,p in q if t>cutoff)

def summarize(data):
    out=[]
    for i,rows in data.items():
        if not rows:continue
        tp=[r[4] for r in rows if r[4] is not None]
        out.append(dict(id=i,bus=rows[-1][1],frames=len(rows),peak_db=max(r[2] for r in rows),
            median_rms_db=round(statistics.median(r[3] for r in rows),3),true_peak_dbtp=max(tp) if tp else None))
    return out

def capture(begin,bars,restore,after,ticket):
    global result
    data={}
    status='timeout'
    notes=[]
    last={}
    try:
        while time.monotonic()-after<120:
            time.sleep(.12)
            last=ask(ticket=ticket)
            collect(data,after)
            if cancel.is_set():status='cancelled';break
            if last.get('recording') is not False:status='recording';break
            if last.get('result')=='boundary':
                status='complete';break
            if last.get('result')!='running':status='interrupted';break
    except Exception as e:notes.append(str(e));status='error'
    finally:
        with lock:
            try:
                if status=='complete':
                    verify(lambda x:x.get('playing') is False)
                elif status not in ('recording','interrupted','cancelled'):stop_now()
            except Exception as e:
                notes.append('Stop non confermato: '+str(e));status='error'
            if restore:
                try:
                    if ready()['playing']:raise RuntimeError('Riproduzione attiva')
                    loop(True)
                except Exception as e:notes.append('Ripristino Cycle: '+str(e))
            rows=summarize(data)
            result=dict(status=status,start_bar=begin,end_bar=begin+bars,bars=bars,seconds=round(time.monotonic()-after,2),
                meters=rows,signal=any(r['peak_db']>-119 for r in rows),warnings=notes)

def register(server):
    @server.tool()
    def transport_status():
        """Read confirmed Cubase playback, record, BPM, cycle, locators, primary and secondary time, and latest analysis."""
        return dict(transport=ask(),analysis=result)
    @server.tool()
    def transport_play():
        """Start playback unless already running. Never start recording."""
        with lock:
            idle()
            if not ready()['playing']:ask('play')
            return verify(lambda s:s.get('playing') is True)
    @server.tool()
    def transport_stop():
        """Stop playback, cancelling an active analysis. Recording is protected."""
        with lock:
            cancel.set()
            return stop_now()
    @server.tool()
    def transport_pause():
        """Stop and retain sampled musical cursor position even with return-on-stop. Requires Bars+Beats."""
        with lock:
            idle()
            s=ready()
            if not s['playing']:return s
            t=position(s.get('position'))
            stopped=stop_now()
            return stopped if position(stopped.get('position'))==t else locate(t)
    @server.tool()
    def transport_locate(bar:int,beat:int=1,sixteenth:int=1,tick:int=0):
        """Move stopped cursor in Bars+Beats. Bar, beat and sixteenth start at one, ticks at zero."""
        with lock:
            idle()
            s=ready()
            if s['playing']:raise ValueError('Ferma prima la riproduzione')
            position(s.get('position'))
            return locate((bar,beat,sixteenth,tick))
    @server.tool()
    def transport_loop(enabled:bool):
        """Enable or disable Cycle using existing Cubase locators, leaving their positions intact."""
        with lock:
            idle()
            return loop(enabled)
    @server.tool()
    def transport_analyze(bars:int=8,start_bar:int=0):
        """From stopped transport play 8 or 16 bars asynchronously. Zero starts at current bar. Poll transport_status. Temporarily disables Cycle."""
        global result
        with lock:
            idle()
            if bars not in (8,16):raise ValueError('Usa 8 o 16 battute')
            s=ready()
            if s['playing'] or type(s.get('cycle')) is not bool:raise ValueError('Ferma Cubase e verifica Cycle')
            begin=start_bar or position(s.get('position'))[0]
            if not 1<=begin<=999999-bars:raise ValueError('Battuta non valida')
            engine.start()
            cancel.clear()
            sent=False
            try:
                if s['cycle']:loop(False)
                locate((begin,1,1,0))
                after=time.monotonic()
                sent=True
                ticket=ask('pass',begin=begin,bars=bars)['id']
                verify(lambda x:x.get('playing') and x.get('result')=='running',ticket=ticket)
                result=dict(status='running',start_bar=begin,end_bar=begin+bars,bars=bars)
                threading.Thread(target=capture,args=(begin,bars,s['cycle'],after,ticket),daemon=True).start()
                return result
            except Exception:
                result=dict(status='failed')
                try:
                    if sent:stop_now()
                finally:
                    if s['cycle'] and not ready()['playing']:loop(True)
                raise
