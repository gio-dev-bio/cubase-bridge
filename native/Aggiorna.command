#!/bin/sh
set -eu
cd "$(dirname "$0")"
/usr/bin/python3 -IB test_native.py
/usr/bin/python3 -IB test_compact.py
/usr/bin/python3 -IB - <<'PY'
import os
import re
import shutil
import tempfile
from pathlib import Path

home = Path.home()
cfg = home / '.codex/config.toml'
new = home / 'Library/Application Support/CubaseNative-RC3'
old = new.with_name('CubaseNative-RC2')
if cfg.is_symlink() or not cfg.is_file():
    raise SystemExit('Configurazione assente o collegamento simbolico. Usa control_config.py.')
original = cfg.read_bytes()
section = re.findall(rb'(?ms)^\[mcp_servers\.cubase_control\][^\n]*\n.*?(?=^\[|\Z)', original)
if len(section) != 1:
    raise SystemExit('Profilo cubase_control non identificabile. Usa control_config.py.')
block = section[0]
source, target = [str(d / 'launch.sh').encode() for d in (old, new)]
if target in block:
    raise SystemExit('Profilo RC3 già configurato.')
if block.count(source) != 1 or original.count(block) != 1:
    raise SystemExit('Percorso RC2 personalizzato. Usa control_config.py.')
files = ['launch.sh','bridge.py','server.py','engine.py','automix.py','compact.py',
         'registry.py','rack_tools.py','control_config.py','test_native.py','test_compact.py']
if new.exists():
    if new.is_symlink() or any((new/f).is_symlink() or (new/f).read_bytes()!=Path(f).read_bytes() for f in files):
        raise SystemExit('Destinazione RC3 già esistente e diversa. Nessun aggiornamento.')
else:
    new.mkdir(mode=0o700)
    try:
        for f in files:
            shutil.copyfile(f,new/f)
    except Exception:
        shutil.rmtree(new)
        raise
with tempfile.NamedTemporaryFile(dir=cfg.parent, prefix='config.pre-rc3-',delete=False) as backup:
    backup.write(original)
with tempfile.NamedTemporaryFile(dir=cfg.parent,delete=False) as tmp:
    tmp.write(original.replace(block,block.replace(source,target)))
try:
    if cfg.read_bytes()!=original:
        raise SystemExit('Configurazione cambiata durante il test. Riprova.')
    os.replace(tmp.name,cfg)
finally:
    Path(tmp.name).unlink(missing_ok=True)
print('RC3 pronta. Riavvia il client MCP. Backup:', backup.name)
PY
