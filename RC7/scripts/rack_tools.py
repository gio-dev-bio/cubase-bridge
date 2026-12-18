import identity,sys
import compact
"""Private per-instance mailboxes. Discovery never loads plug-ins."""
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time

import automix
import engine

directory = engine.folder / 'Racks'
from weakref import WeakValueDictionary
locks = WeakValueDictionary()
guard = threading.Lock()
identifier = re.compile(r'[a-f0-9]{32}')


def discover():
    found = []
    for path in directory.glob('*.live'):
        try:
            if directory.is_symlink() or not identifier.fullmatch(path.stem) or path.is_symlink():
                continue
            stat = path.stat()
            if stat.st_size > 32768 or not -1 <= time.time()-stat.st_mtime <= 4:
                continue
            r = json.loads(path.read_bytes())
            if r.get('rack') == path.stem and isinstance(r.get('slots'),list) and len(r['slots']) == 3 and all(isinstance(s,dict) and s.get('slot')==i for i,s in enumerate(r['slots'],1)):
                found.append(identity.decorate(sys.modules[__name__],r))
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    for row in found:
        if row.get('label_source')=='audio' and any(
                other is not row and identity.key(other.get('label',''))==identity.key(row['label'])
                for other in found):
            row['ambiguous']=True
    for row in found:
        if row.get('ambiguous'):
            row.update(label='',label_source='none')
    return sorted(found, key=lambda a: str(a.get('label')))


def talk(rack, slot, token, action, **args):
    if not identifier.fullmatch(rack) or not identifier.fullmatch(token) or slot not in (1, 2, 3):
        raise ValueError('Identificatore di rack o slot non valido')
    with guard:
        lock = locks.setdefault(rack, threading.Lock())
    with lock:
        current = next((r for r in discover() if r['rack']==rack), None)
        if current is None or current['slots'][slot-1].get('token') != token:
            raise ValueError('Rack o slot cambiato. Aggiorna con rack_list.')
        if not current['slots'][slot-1].get('ready'): raise ValueError('Slot non pronto')
        if action != 'list' and (not current.get('armed') or automix.mode != 'Control'):
            raise ValueError('Avvia il server in Control e Controllo AI sul rack interessato.')
        nonce = secrets.token_hex(16)
        msg = dict(rack=rack, slot=slot, token=token, nonce=nonce, action=action,
                   expiry=int(time.time()*1000)+2400, **args)
        payload = json.dumps(msg,allow_nan=False).encode()
        if len(payload)>15000:
            raise ValueError('Richiesta troppo grande')
        req = directory / (rack+'.cmd')
        reply = directory / (rack+'.reply')
        if req.exists() or req.is_symlink():
            raise ValueError('Rack occupato')
        with tempfile.NamedTemporaryFile(dir=directory,delete=False) as out:
            out.write(payload)
        try:
            os.link(out.name,req)
        finally:
            os.unlink(out.name)
        try:
            until = time.monotonic()+3.6
            while time.monotonic()<until:
                time.sleep(.045)
                try:
                    if reply.is_symlink() or reply.stat().st_size>512000:
                        continue
                    data=json.loads(reply.read_bytes())
                except (OSError,ValueError):
                    continue
                if isinstance(data,dict) and data.get('nonce')==nonce:
                    reply.unlink(missing_ok=True)
                    data.pop('nonce')
                    if 'error' in data:
                        raise ValueError(data['error'])
                    return data
        finally:
            try:
                if not req.is_symlink() and req.read_bytes()==payload: req.unlink()
            except FileNotFoundError: pass
        raise TimeoutError('Risposta assente. Rileggi lo stato prima di riprovare.')


def register(server):
    @server.tool()
    def rack_list(active_rack:str='')->dict:
        """Discover rack labels and slot tokens. Pass active_rack ID to read its ready slots in one call. Never target by order."""
        racks = discover()
        if not active_rack:
            return dict(racks=racks)
        rack = next((r for r in racks if r['rack']==active_rack), None)
        if not rack:
            raise ValueError('Rack unavailable')
        results = []
        for s in rack['slots']:
            if not s.get('ready'):
                continue
            row = dict(slot=s['slot'], token=s['token'], name=s['name'])
            try:
                row.update(rack_parameters(active_rack, s['slot'], s['token']))
            except (ValueError, OSError, KeyError) as exc:
                row.update(status='error', error=str(exc)[:160])
            results.append(row)
        return dict(rack=active_rack, label=rack.get('label',''), slots=results)

    @server.tool()
    def rack_parameters(rack:str, slot:int, token:str, search:str='', offset:int=0,
                        full:bool=False, since:str='')->dict:
        """Active EQ bands or compressor core. Bypassed slots skipped. search includes inactive controls. since=cursor returns changes and removed IDs. full=true restores raw pages of 32."""
        def live():
            r = next((r for r in discover() if r['rack']==rack), None)
            if r is None or slot not in (1,2,3) or not token or not identifier.fullmatch(token):
                raise ValueError('Invalid Rack or slot')
            current = r['slots'][slot-1]
            if token != current.get('token') or not current.get('ready'):
                raise ValueError('Refresh rack_list')
            return current
        def fetch(term, start):
            return talk(rack,slot,token,'list',search=term,offset=start)
        initial = live()
        result = compact.read((rack,slot,token), initial, fetch, search, offset, full, since)
        final = live()
        if any(initial.get(k) != final.get(k) for k in ('name','bypass')):
            raise ValueError('Slot changed during read. Refresh rack_list')
        return result

    @server.tool()
    def rack_edit(rack:str, slot:int, token:str, changes:list[dict], apply:bool=False)->dict:
        """Preview a batch of 1–16 parameter changes on a hosted VST3. Each item must contain id (string), expected (latest normalized value), value (target normalized 0–1). Inspect requested_text before applying. Do not infer units. Use apply=true only for authorized edits. Reread parameters and measure audio after the change. Does not enable the slot."""
        if not 1<=len(changes)<=16:
            raise ValueError('Da 1 a 16 modifiche')
        for row in changes:
            if not isinstance(row.get('id'),str) or any(type(row.get(k)) not in (float,int) or not 0<=row[k]<=1 for k in ('expected','value')):
                raise ValueError('Usa id, expected e value normalizzati')
        return talk(rack,slot,token,'edit',changes=changes,apply=apply)

    @server.tool()
    def rack_bypass(rack:str, slot:int, token:str, bypass:bool, apply:bool=False)->dict:
        """Set a hosted effect bypass. True passes dry with latency compensation. Changes only with apply=true. This replaces the slot undo point."""
        return talk(rack,slot,token,'bypass',off=bypass,apply=apply)

    @server.tool()
    def rack_undo(rack:str, slot:int, token:str)->dict:
        """Restore one slot's state and bypass from before the last applied rack edit. Can replace later manual changes. No effect on other slots."""
        return talk(rack,slot,token,'undo')

