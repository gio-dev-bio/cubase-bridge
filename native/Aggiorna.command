#!/bin/sh
set -eu
cd "$(dirname "$0")"
/usr/bin/python3 -IB test_driver.py
/usr/bin/python3 -IB test_transport.py
/usr/bin/python3 -IB test_identity.py
/usr/bin/python3 -IB test_native.py
/usr/bin/python3 -IB test_compact.py
/usr/bin/python3 -IB test_studio.py
/usr/bin/python3 -IB - <<'PY'
import os
import re
import shutil
import tempfile
from pathlib import Path

home = Path.home()
cfg = home / '.codex/config.toml'
new = home / 'Library/Application Support/CubaseNative-RC6'
old = new.with_name('CubaseNative-RC2')
if cfg.is_symlink() or not cfg.is_file():
    raise SystemExit('Configurazione assente o collegamento simbolico. Usa control_config.py.')
original = cfg.read_bytes()
section = re.findall(rb'(?ms)^\[mcp_servers\.cubase_control\][^\n]*\n.*?(?=^\[|\Z)', original)
if len(section) != 1:
    raise SystemExit('Profilo cubase_control non identificabile. Usa control_config.py.')
block = section[0]
if b'CubaseNative-RC3/launch.sh' in block:
    old = new.with_name('CubaseNative-RC3')
cached=home/'.codex/plugins/cache/created-by-me-remote/cubase-native/1.3.0-rc4'
if str(cached/'launch.sh').encode() in block: old=cached
elif b'CubaseNative-RC4/launch.sh' in block: old=new.with_name('CubaseNative-RC4')
elif b'CubaseNative-RC5/launch.sh' in block: old=new.with_name('CubaseNative-RC5')
source, target = [str(d / 'launch.sh').encode() for d in (old, new)]
if target in block:
    raise SystemExit('Profilo RC6 già configurato.')
if block.count(source) != 1 or original.count(block) != 1:
    raise SystemExit('Percorso RC2/RC3 personalizzato. Usa control_config.py.')
updated=block.replace(source,target)
import json
allowed = re.findall(rb'(?m)^enabled_tools[ \t]*=[ \t]*(\[[^\n]*?\])',block)
if len(allowed)!=1:
    raise SystemExit('Profilo personalizzato. Usa control_config.py per la configurazione manuale.')
names=json.loads(allowed[0])
if not isinstance(names,list) or not all(isinstance(n,str) for n in names):
    raise SystemExit('Profilo personalizzato.')
for name in ['transport_status', 'transport_play', 'transport_stop', 'transport_pause', 'transport_loop', 'transport_locate', 'transport_analyze','rack_set_label','rack_identify','project_review','rack_batch','fabfilter_map','session_cost','compare_pass','project_memory']:
    if name not in names:
        names.append(name)
updated=updated.replace(allowed[0],json.dumps(names).encode(),1)
files = ['transport.py','midi_link.py','CN_Transport.js','test_transport.py','test_identity.py','identity.py','studio.py','test_studio.py','launch.sh','bridge.py','server.py','engine.py','automix.py','compact.py',
         'registry.py','rack_tools.py','control_config.py','test_native.py','test_compact.py']
driver=home/'Documents/Steinberg/Cubase/MIDI Remote/Driver Scripts/Local/CN/Transport/CN_Transport.js'
if not (driver.parents[3]/'.api/v1/midiremote_api_v1.d.ts').is_file():
    raise SystemExit('Apri prima Cubase 16. Cartella MIDI Remote non trovata.')
if driver.is_symlink() or (driver.exists() and driver.read_bytes()!=Path('CN_Transport.js').read_bytes()):
    raise SystemExit('Driver CN esistente diverso. Nessuna sovrascrittura.')
if new.exists():
    if new.is_symlink() or any((new/f).is_symlink() or (new/f).read_bytes()!=Path(f).read_bytes() for f in files):
        raise SystemExit('Destinazione RC6 già esistente e diversa. Nessun aggiornamento.')
else:
    new.mkdir(mode=0o700,parents=True)
    try:
        for f in files:
            shutil.copyfile(f,new/f)
    except Exception:
        shutil.rmtree(new)
        raise
driver.parent.mkdir(parents=True,exist_ok=True)
if not driver.exists():
    with driver.open('xb') as js: js.write(Path('CN_Transport.js').read_bytes())
with tempfile.NamedTemporaryFile(dir=cfg.parent, prefix='config.pre-rc6-',delete=False) as backup:
    backup.write(original)
with tempfile.NamedTemporaryFile(dir=cfg.parent,delete=False) as tmp:
    tmp.write(original.replace(block,updated))
try:
    if cfg.read_bytes()!=original:
        raise SystemExit('Configurazione cambiata durante il test. Riprova.')
    os.replace(tmp.name,cfg)
finally:
    Path(tmp.name).unlink(missing_ok=True)
print('RC6 pronta. Riavvia il client MCP. Backup:', backup.name)
PY
