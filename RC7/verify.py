import sys,pathlib,tempfile,json
sys.path.insert(0,str(pathlib.Path(__file__).parent/'scripts'))
import install,rack_tools as rt,identity
with tempfile.TemporaryDirectory() as d:
    home=pathlib.Path(d)
    rt.directory=home/'Racks'
    rt.directory.mkdir()
    def emit(i,label='',track_name='',audio_role=''):
        rack=str(i)*32
        (rt.directory/(rack+'.live')).write_text(json.dumps(dict(rack=rack,label=label,track_name=track_name,audio_role=audio_role,slots=[{'slot':i} for i in [1,2,3]])))
    emit(1,'Manual','Track','Bass')
    emit(2,'','KICK DRY','Bass')
    emit(3,'','','Bass')
    emit(4)
    assert {r['label_source'] for r in rt.discover()}=={'vst3','cubase','audio','none'}
    emit(4,'','','Bass')
    assert sum(r.get('ambiguous',False) for r in rt.discover())==2
    p=identity.path(rt,'4'*32)
    p.parent.mkdir();p.write_text('Sub')
    assert {r['label'] for r in rt.discover()}=={'Manual','Sub','KICK DRY','Bass'}
    cfg=home/'.codex/config.toml'
    cfg.parent.mkdir()
    cfg.write_text('[mcp_servers.cubase_control]\ncommand = "/bin/sh"\nargs = ["/example/CubaseNative-RC6-Cycle/launch.sh", "--control"]\n')
    install.install(home)
    assert 'RC7-Cycle' in cfg.read_text()
    first=cfg.read_bytes()
    install.install(home)
    assert cfg.read_bytes()==first
print('OK')
