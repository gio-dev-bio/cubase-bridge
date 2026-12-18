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
                found.append(r)
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return sorted(found, key=lambda a: str(a.get('label')))


def talk(rack, slot, token, action, **args):
    if not identifier.fullmatch(rack) or not identifier.fullmatch(token) or slot not in (1, 2, 3):
        raise ValueError('Identificatore di rack o slot non valido')
    with guard:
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
    def rack_list()->dict:
        """Discover Cubase Rack instances, names, live slot tokens, bypass states, sidechain and latency. Values may be up to four seconds old. No automatic association with Monitor IDs."""
        return {'racks':discover()}

    @server.tool()
    def rack_parameters(rack:str, slot:int, token:str, search:str='', offset:int=0)->dict:
        """Read up to 32 parameters, stable IDs and normalized values by name substring or parameter ID. Offset counts results. Use the slot token from rack_list."""
        return talk(rack,slot,token,'list',search=search[:96],offset=offset)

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

