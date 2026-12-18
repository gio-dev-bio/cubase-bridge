import os, time, tempfile
import automix, engine

def key(s):
    return ' '.join(s.split()).casefold()

def path(rt,rack):
    if not rt.identifier.fullmatch(rack):
        raise ValueError('ID non valido')
    return rt.directory.parent/'NativeLabels'/(rack+'.txt')

def decorate(rt,row):
    if row.get('label','').strip():
        row['label_source']='vst3'
    elif str(row.get('track_name') or '').strip():
        row.update(label=row['track_name'].strip(),label_source='cubase')
    else:
        p=path(rt,row['rack'])
        if not p.is_symlink() and p.is_file() and p.stat().st_size<=256:
            row['label']=p.read_text().strip()
        row['label_source']='local' if row.get('label') else 'none'
    if row['label_source']=='none' and row.get('audio_role') in ('Kick','Bass'):
        row.update(label=row['audio_role'],label_source='audio')
    return row

def match(rows,monitors):
    out=[]
    for r in rows:
        k=key(r.get('label',''))
        ids=[i for i,m in monitors.items() if k and key(m.get('bus',''))==k]
        count=sum(key(x.get('label',''))==k for x in rows)
        state=('unlabeled' if not k else 'ambiguous' if count!=1 or len(ids)>1
               else 'no_monitor' if not ids else 'name_match')
        out.append(dict(rack=r['rack'],label=r.get('label',''),source=r.get('label_source'),
                        status=state,monitor=ids[0] if state=='name_match' else None))
    return out

def register(server,rt):
    @server.tool()
    def rack_identify():
        """Match unique labels to fresh Monitor buses. Name match only, never proof of routing."""
        engine.start()
        time.sleep(.45)
        return dict(matches=match(rt.discover(),automix.current()))

    @server.tool()
    def rack_set_label(rack:str,expected:str,label:str,apply:bool=False):
        """Preview or save a local alias for an unnamed VST3 rack. Empty clears alias. Never renames Cubase tracks or native labels."""
        if automix.mode!='Control': raise ValueError('Control richiesto')
        p=path(rt,rack)
        label=label.strip()
        if len(label)>48 or not label.isprintable() and label: raise ValueError('Nome non valido')
        with rt.guard:
            rows=rt.discover()
            r=next((x for x in rows if x['rack']==rack),None)
            if not r or r.get('label','')!=expected: raise ValueError('Aggiorna rack_list')
            if r.get('label_source') in ('vst3','cubase'): raise ValueError('Nome VST3 prioritario')
            if label and any(x['rack']!=rack and key(x.get('label',''))==key(label) for x in rows):
                raise ValueError('Nome duplicato')
            if apply:
                if not r.get('armed'): raise ValueError('Rack disarmato')
                if p.parent.is_symlink() or p.is_symlink(): raise ValueError('Link non ammesso')
                p.parent.mkdir(mode=0o700,exist_ok=True)
                if label:
                    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
                        f.write(label.encode())
                    try: os.replace(f.name,p)
                    finally:
                        if os.path.exists(f.name): os.unlink(f.name)
                else: p.unlink(missing_ok=True)
                if not any(x['rack']==rack and x.get('label','')==label for x in rt.discover()):
                    raise RuntimeError('Alias scritto, verifica rack_list')
            return dict(rack=rack,expected=expected,label=label,scope='local',applied=apply)
