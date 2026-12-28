from pathlib import Path
import tempfile,hashlib,os,sys,shutil,re,json
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
import control_config
def write(p,b):
    if p.is_symlink():raise SystemExit('Collegamento simbolico: '+str(p))
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as t:t.write(b)
    try:os.replace(t.name,p)
    finally:Path(t.name).unlink(missing_ok=True)
def install(home):
    cfg=home/'.codex/config.toml'
    root=home/'Library/Application Support/CubaseNative-RC10-Cycle'
    folder=home/'Documents/Steinberg/Cubase/MIDI Remote/Driver Scripts'
    driver=folder/'Local/CN/Transport/CN_Transport.js'
    if any(p.is_symlink() for p in (cfg,root,driver)):raise SystemExit('Percorso personalizzato. Nessun aggiornamento.')
    old=cfg.read_bytes() if cfg.exists() else b''
    orig=driver.read_bytes() if driver.exists() else None
    js=(base/driver.name).read_bytes()
    if orig not in (None,js) and hashlib.sha256(orig).hexdigest()!='bfd53bf121ca3841caf25188460f08ae08e15aa713cccb8429d8d181a9961179':raise SystemExit('Versione del driver non riconosciuta. Nessuna modifica.')
    block=control_config.configuration().replace(json.dumps(str(base/'launch.sh')),json.dumps(str(root/'launch.sh')))
    s=old.decode()
    matches=list(re.finditer(r'(?ms)^\[mcp_servers\.cubase_control\][ \t]*\r?\n.*?(?=^\[|\Z)',s))
    if len(matches)==1:
        m=matches[0]
        if not re.search(r'CubaseNative-RC(?:[2-9]|10)(-Cycle)?/launch.sh|/cubase-native/1.3.0-rc(?:[2-9]|10)/launch.sh',m.group()) or '--control' not in m.group() or re.search(r'enabled\s*=\s*false',m.group()):raise SystemExit('Profilo personalizzato o disattivato. Nessuna modifica.')
        if any(l.strip() and l.split('=')[0].strip() not in ['command','args','enabled','startup_timeout_sec','tool_timeout_sec','enabled_tools'] for l in m.group().splitlines()[1:]):raise SystemExit('Profilo personalizzato. Nessuna modifica.')
        s=s[:m.start()]+block+'\n\n'+s[m.end():]
    elif 'cubase_control' in s:raise SystemExit('Profilo non standard. Nessuna modifica.')
    else:s+='\n'+block+'\n\n'
    files=[f for f in base.glob('*.py') if not f.name.startswith('test_') and f.name!='install.py']+[base/'launch.sh',base/driver.name]
    if root.exists() and any((root/f.name).is_symlink() or not (root/f.name).is_file() or (root/f.name).read_bytes()!=f.read_bytes() for f in files):raise SystemExit('Cartella di destinazione diversa. Nessuna modifica.')
    if root.exists() and orig==js and old==s.encode():print('RC10 e Cycle già aggiornati.');return
    cfg.parent.mkdir(parents=True,exist_ok=True)
    driver.parent.mkdir(parents=True,exist_ok=True)
    root.parent.mkdir(parents=True,exist_ok=True)
    backup=Path(tempfile.mkdtemp(dir=cfg.parent,prefix='backup-CN6-'))
    if cfg.exists():(backup/'config.toml').write_bytes(old)
    if orig is not None:(backup/driver.name).write_bytes(orig)
    print('Backup:',backup)
    if not root.exists():
        with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
            stage=Path(tmp)/'server'
            stage.mkdir()
            for f in files:shutil.copyfile(f,stage/f.name)
            stage.rename(root)
    if (cfg.read_bytes() if cfg.exists() else b'')!=old or (driver.read_bytes() if driver.exists() else None)!=orig:raise SystemExit('Configurazione cambiata. Riprova.')
    if orig!=js:write(driver,js)
    try:write(cfg,s.encode())
    except Exception:
        if orig is None:driver.unlink()
        elif orig!=js:write(driver,orig)
        raise
    print('RC10 + Cycle installati. Riavvia il client MCP e ricarica MIDI Remote Scripts in Cubase.')
if __name__=='__main__':install(Path.home())

