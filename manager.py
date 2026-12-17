import os, sys, time, subprocess, json, secrets, signal
from pathlib import Path
import fcntl, shutil, tempfile
from collections import deque
import httpx

root = Path(__file__).resolve().parent
home = Path.home()/'.cubase-manager'
home.mkdir(mode=0o700, exist_ok=True)
CONFIG=home/"client.json"
endpoint=home/'endpoint'
def connect():
    port,secret=endpoint.read_text().split()
    return httpx.Client(base_url='http://127.0.0.1:'+port,headers={'X-Bridge':secret},timeout=30,trust_env=False)

def worker():
    import uvicorn, engine, bridge, threading
    import uvicorn.loops.asyncio, uvicorn.protocols.http.h11_impl, uvicorn.lifespan.on
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    import socket
    for k in ('CUBASE_BRIDGE_WRITE','CUBASE_BRIDGE_PORT'):
        os.environ.pop(k,None)
    engine.start()
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    secret=secrets.token_urlsafe(32)
    tmp=endpoint.with_suffix('.tmp')
    tmp.write_text(str(sock.getsockname()[1])+' '+secret)
    tmp.replace(endpoint)
    bridge.server.settings.stateless_http=True
    bridge.server.settings.json_response=True
    app=bridge.server.streamable_http_app()
    calls=deque(maxlen=8)
    async def status(request):
        return JSONResponse(dict(calls=list(calls)))
    app.routes.insert(0,Route('/status',status))
    async def observe(scope,receive,send):
        if scope['type']=='http' and dict(scope['headers']).get(b'x-bridge')!=secret.encode():
            return await JSONResponse({},403)(scope,receive,send)
        if scope.get('method')=='POST':
            data=bytearray()
            async def track():
                msg=await receive()
                data.extend(msg.get('body',b''))
                if not msg.get('more_body'):
                    try:
                        obj=json.loads(data)
                        name=obj.get('method','')
                        if name=='tools/call': name=obj['params']['name']
                        calls.appendleft([time.strftime('%H:%M:%S'),str(name)[:50]])
                    except Exception: pass
                return msg
            return await app(scope,track,send)
        await app(scope,receive,send)
    parent=os.getppid()
    def supervise():
        while os.getppid()==parent: time.sleep(1)
        os.kill(os.getpid(),signal.SIGTERM)
    threading.Thread(target=supervise,daemon=True).start()
    uvicorn.Server(uvicorn.Config(observe,log_level='error',access_log=False,ws='none',loop='asyncio',http='h11',lifespan='on')).run(sockets=[sock])

def client():
    for line in sys.stdin:
        if not line.strip(): continue
        with connect() as c:
            obj=json.loads(line)
            r=c.post('/mcp',json=obj,headers={'Accept':'application/json, text/event-stream'})
            r.raise_for_status()
            if r.content.strip(): print(json.dumps(r.json()),flush=True)


exe=[sys.executable] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).resolve())]
cfg={'mcpServers':{'cubase-bridge':{'command':exe[0],'args':exe[1:]+['--client']}}}

def test_server():
    messages=[
        dict(id=1,method='initialize',params=dict(protocolVersion='2025-03-26',capabilities={},clientInfo=dict(name='Manager',version='1'))),
        dict(method='notifications/initialized'),
        dict(id=2,method='tools/list'),
        dict(id=3,method='tools/call',params=dict(name='meters',arguments=dict(seconds=.35)))]
    data=''.join(json.dumps(dict(jsonrpc='2.0',**m))+'\n' for m in messages)
    r=subprocess.run(exe+['--client'],input=data,text=True,capture_output=True,timeout=18,check=True)
    results={item['id']:item['result'] for item in map(json.loads,r.stdout.splitlines())}
    assert results[1]['serverInfo']['name']=='Cubase Bridge'
    assert not results[3].get('isError')
    tools=results[2]['tools']
    assert any(t['name']=='meters' for t in tools)
    return len(tools)

def launch():
    endpoint.unlink(missing_ok=True)
    with (home/'server.log').open('w') as stream:
        return subprocess.Popen(exe+['--server'],stdout=stream,stderr=stream,stdin=subprocess.DEVNULL)

def health():
    with connect() as c:
        return c.get('/status',timeout=.45).raise_for_status().json()

def stop(p):
    if p and p.poll() is None:
        p.terminate()
        try: p.wait(6)
        except subprocess.TimeoutExpired: p.kill();p.wait()
    endpoint.unlink(missing_ok=True)

def smoke():
    p=launch()
    try:
        for i in range(120):
            try: health();break
            except Exception: time.sleep(.2)
        assert test_server()==11
    finally: stop(p)

if __name__=='__main__':
    if '--server' in sys.argv: worker();sys.exit()
    if '--client' in sys.argv: client();sys.exit()
    if '--smoke' in sys.argv: smoke();sys.exit()

from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QFrame,
    QCheckBox,QMessageBox,QSystemTrayIcon,QMenu,QFileDialog)
from PySide6.QtGui import QIcon,QPixmap,QPainter,QColor,QPen,QDesktopServices
from PySide6.QtCore import Qt,QTimer,QSettings,QUrl
from concurrent.futures import ThreadPoolExecutor

def icon():
    pm=QPixmap(128,128)
    pm.fill(Qt.transparent)
    paint=QPainter(pm)
    paint.setRenderHint(QPainter.Antialiasing)
    paint.setBrush(QColor('#65e3c2'))
    paint.setPen(Qt.NoPen)
    paint.drawRoundedRect(4,4,120,120,29,29)
    paint.setPen(QPen(QColor('#11242a'),10,Qt.SolidLine,Qt.RoundCap))
    for i,h in enumerate([8,24,39,19,7]):
        paint.drawLine(24+i*20,64-h,24+i*20,64+h)
    paint.end()
    return QIcon(pm)

def install(path):
    if path.is_symlink(): raise ValueError('Scegli un file locale')
    raw=path.read_bytes()
    obj=json.loads(raw)
    if not isinstance(obj,dict) or not isinstance(obj.get('mcpServers',{}),dict):
        raise ValueError('Formato MCP non riconosciuto')
    if 'mcpServers' not in obj and obj and path.name!='claude_desktop_config.json':
        raise ValueError('Il file deve contenere mcpServers')
    obj.setdefault('mcpServers',{}).update(cfg['mcpServers'])
    backup=path.with_name(path.name+'.backup-'+str(time.time_ns()))
    with backup.open('xb') as out: out.write(raw)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
        out.write(json.dumps(obj,ensure_ascii=False,indent=2).encode())
    if path.read_bytes()!=raw: raise ValueError('File modificato durante il salvataggio')
    os.replace(out.name,path)
    return backup

class Manager(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Cubase Bridge')
        self.setWindowIcon(icon())
        self.setMinimumWidth(580)
        self.settings=QSettings('CubaseBridge','Manager')
        self.pool=ThreadPoolExecutor(1)
        self.p=None
        self.job=None
        self.ready=False
        self.fail=False
        self.setStyleSheet("""
            QWidget {background:#10141b;color:#f0f3f8;font-size:14px}
            QFrame#card {background:#191f29;border:1px solid #2e3745;border-radius:16px}
            QLabel,QCheckBox {background:transparent}
            QPushButton {border:1px solid #3b4656;background:#252e3b;padding:11px 15px;border-radius:8px;font-weight:600}
            QPushButton:hover {background:#354359}
            QPushButton:disabled {color:#8490a2;background:#202733}
            QPushButton#main {background:#64e3c2;color:#12242b;border:none}
            QPushButton#main:hover {background:#95f8dc}
            QCheckBox {spacing:9px}
        """)
        outer=QVBoxLayout(self)
        outer.setContentsMargins(26,24,26,22)
        outer.setSpacing(17)
        def row(parent):
            box=QHBoxLayout();box.setSpacing(10);parent.addLayout(box);return box
        def label(parent,text,size=14,color='#aebbcf',bold=False):
            l=QLabel(text)
            l.setStyleSheet('color:'+color+';font-size:'+str(size)+'px;font-weight:'+('600' if bold else '400'))
            parent.addWidget(l)
            return l
        def button(parent,text,action):
            b=QPushButton(text);b.clicked.connect(action);parent.addWidget(b);return b
        def card():
            pane=QFrame();pane.setObjectName('card');outer.addWidget(pane)
            lay=QVBoxLayout(pane);lay.setContentsMargins(21,19,21,19);lay.setSpacing(12);return lay
        top=row(outer)
        label(top,'').setPixmap(self.windowIcon().pixmap(34,34))
        label(top,'Cubase Bridge',21,'white',True)
        top.addStretch()
        label(top,'MCP MANAGER',12,'#66e5c1',True)
        server=card()
        head=row(server)
        self.dot=label(head,'●',20,'#64e3c2')
        self.title=label(head,'Server fermo',24,'white',True)
        head.addStretch()
        self.timer=label(head,'',13)
        self.note=label(server,'Avvia il server per collegare il client.')
        self.note.setWordWrap(True)
        actions=row(server)
        self.power=button(actions,'Avvia server',self.toggle)
        self.power.setObjectName('main')
        self.restart=button(actions,'Riavvia',lambda:self.shutdown(True))
        self.test=button(actions,'Verifica connessione',self.verify)
        actions.addStretch()
        connection=card()
        label(connection,'Collega il tuo client',17,'white',True)
        label(connection,'Seleziona il file JSON del client o copia la configurazione.',14)
        links=row(connection)
        button(links,'Configura client…',self.configure)
        button(links,'Copia configurazione',self.copy)
        links.addStretch()
        self.client=label(connection,'In attesa della prima richiesta MCP',13)
        self.client.setWordWrap(True)
        self.auto=QCheckBox('Avvia il server quando apro l’app')
        self.auto.setChecked(self.settings.value('auto',True,type=bool))
        self.auto.toggled.connect(lambda v:self.settings.setValue('auto',v))
        outer.addWidget(self.auto)
        footer=row(outer)
        button(footer,'Apri registro',self.logs)
        footer.addStretch()
        button(footer,'Esci',self.quit)
        self.tray=QSystemTrayIcon(self.windowIcon(),self)
        self.menu=QMenu()
        self.menu.addAction('Apri Cubase Bridge',self.restore)
        self.quick=self.menu.addAction('Avvia server',self.toggle)
        self.menu.addAction('Esci',self.quit)
        self.tray.setContextMenu(self.menu)
        if QSystemTrayIcon.isSystemTrayAvailable(): self.tray.show()
        self.tick=QTimer(self);self.tick.timeout.connect(self.poll);self.tick.start(700)
        self.setstate('Server fermo','#99a6ba')
        if self.auto.isChecked(): self.start()
    def restore(self):
        self.showNormal();self.raise_();self.activateWindow()
    def setstate(self,title,color):
        self.title.setText(title)
        self.tray.setToolTip('Cubase Bridge · '+title)
        self.dot.setStyleSheet('font-size:20px;color:'+color)
        txt='Arresta server' if self.p else 'Avvia server'
        self.power.setText(txt);self.quick.setText(txt)
        self.test.setEnabled(self.ready and not self.job)
        self.restart.setEnabled(bool(self.p) and not self.job)
        self.power.setEnabled(not self.job);self.quick.setEnabled(not self.job)
    def start(self):
        if self.p or self.job:return
        self.starttime=time.monotonic()
        self.ready=False
        self.client.setText('In attesa della prima richiesta MCP')
        self.note.setText('Controllo della porta e del servizio locale…')
        try: self.p=launch()
        except OSError as e:
            self.note.setText(str(e));self.setstate('Avvio non riuscito','#ff947e');return
        self.setstate('Avvio in corso','#fac979')
    def toggle(self):
        if self.p:self.shutdown(False)
        else:self.start()
    def shutdown(self,restart):
        if self.job:return
        self.ready=False
        self.job=('restart' if restart else 'stop',self.pool.submit(stop,self.p))
        self.setstate('Riavvio…' if restart else 'Arresto…','#fac979')
        self.note.setText('Chiusura della sessione in corso…')
    def verify(self):
        if not self.ready or self.job:return
        self.job=('test',self.pool.submit(test_server))
        self.note.setText('Verifica del collegamento MCP e degli strumenti…')
        self.setstate('Verifica in corso','#fac979')
    def poll(self):
        if self.job:
            op,f=self.job
            if not f.done():return
            self.job=None
            if op=='test':
                try:self.note.setText('Test superato  ·  '+str(f.result())+' strumenti MCP disponibili')
                except Exception:self.note.setText('Test non riuscito. Riavvia il server e riprova.')
            else:
                self.p=None
                self.timer.clear()
                self.note.setText('Puoi riavviarlo in qualsiasi momento.')
                self.client.setText('Server disattivato')
                self.setstate('Server fermo','#99a6ba')
                if op=='restart':self.start()
                return
        if not self.p:return
        if self.p.poll() is not None:
            self.p=None;self.ready=False;self.timer.clear()
            self.setstate('Server non disponibile','#ff947e')
            log=(home/'server.log').read_text(errors='replace')
            self.note.setText('Chiudi il vecchio Bridge o Monitor.command e riprova.' if 'Port busy' in log else 'Apri il registro per controllare il problema.')
            return
        t=int(time.monotonic()-self.starttime)
        try:data=health()
        except Exception:
            if t>12 or self.ready:
                self.ready=False;self.setstate('Nessuna risposta','#ff947e')
                self.note.setText('Prova a riavviare il server.')
            return
        if not self.ready:self.note.setText('Pronto per le richieste MCP su questo Mac.')
        self.ready=True
        self.setstate('Server attivo','#64e3c2')
        self.timer.setText('%02d:%02d:%02d'%(t//3600,t//60%60,t%60))
        if data['calls']: self.client.setText('Ultima richiesta, inclusi i test  ·  '+data['calls'][0][0])
    def copy(self):
        QApplication.clipboard().setText(json.dumps(cfg,indent=2))
        QMessageBox.information(self,'Configurazione copiata','Incolla la voce cubase-bridge nelle impostazioni MCP del client e riavvia il client.')
    def configure(self):
        dest,_=QFileDialog.getOpenFileName(self,'Seleziona la configurazione MCP del client',str(Path.home()/'Library/Application Support'),'JSON (*.json)')
        if not dest:return
        if QMessageBox.question(self,'Collega il client','Salvare la voce cubase-bridge in '+dest+'? Verrà creata una copia di sicurezza e le altre voci resteranno invariate.')!=QMessageBox.Yes:return
        try:
            backup=install(Path(dest))
            QMessageBox.information(self,'Client configurato','Riavvia il client. Copia di sicurezza nella stessa cartella con nome '+backup.name)
        except Exception as e: QMessageBox.warning(self,'Configurazione non riuscita',str(e))
    def logs(self):
        if (home/'server.log').exists(): QDesktopServices.openUrl(QUrl.fromLocalFile(str(home/'server.log')))
        else: QMessageBox.information(self,'Registro','Avvia prima il server.')
    def closeEvent(self,event):
        event.ignore()
        if self.tray.isVisible(): self.hide()
        else:self.showMinimized()
    def quit(self):
        QApplication.quit()
    def finish(self):
        self.tick.stop()
        self.pool.shutdown(wait=True)
        stop(self.p)
        self.tray.hide()

if __name__=='__main__':
    app=QApplication(sys.argv)
    app.setApplicationName('Cubase Bridge')
    app.setQuitOnLastWindowClosed(False)
    lock=(home/'manager.lock').open('w')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        QMessageBox.information(None,'Cubase Bridge','Il gestore è già aperto. Usa l’icona nella barra dei menu.')
        sys.exit()
    window=Manager()
    app.aboutToQuit.connect(window.finish)
    window.show()
    if '--ui-test' in sys.argv:
        def check():
            if window.ready and not window.job:
                if 'superato' in window.note.text():
                    window.grab().save('Preview.png')
                    app.exit(0)
                elif 'non riuscito' in window.note.text():app.exit(1)
                else:window.verify()
        timer=QTimer();timer.timeout.connect(check);timer.start(500)
        QTimer.singleShot(45000,lambda:app.exit(2))
    sys.exit(app.exec())
