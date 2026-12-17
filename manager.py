import os, sys, time, subprocess, json, secrets, signal
from pathlib import Path
import fcntl, shutil, tempfile
from collections import deque
import httpx

root = Path(__file__).resolve().parent
home = Path.home() / ".cubase-manager"
home.mkdir(mode=0o700, exist_ok=True)
CONFIG = home / "client.json"
endpoint = home / "endpoint"


def connect():
    port, secret = endpoint.read_text().split()
    return httpx.Client(
        base_url="http://127.0.0.1:" + port,
        headers={"X-Bridge": secret},
        timeout=30,
        trust_env=False,
    )


def worker():
    import uvicorn, engine, bridge, threading
    import uvicorn.loops.asyncio, uvicorn.protocols.http.h11_impl, uvicorn.lifespan.on
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    import socket

    for k in ("CUBASE_BRIDGE_WRITE", "CUBASE_BRIDGE_PORT"):
        os.environ.pop(k, None)
    import automix, asyncio

    os.environ["CB_MANAGED"] = "1"
    import rack_tools
    rack_tools.register(bridge.server)
    automix.register(bridge.server)
    engine.start()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    secret = secrets.token_urlsafe(32)
    tmp = endpoint.with_suffix(".tmp")
    tmp.write_text(str(sock.getsockname()[1]) + " " + secret)
    tmp.replace(endpoint)
    bridge.server.settings.stateless_http = True
    bridge.server.settings.json_response = True
    app = bridge.server.streamable_http_app()
    calls = deque(maxlen=8)
    clients = deque(maxlen=1)

    async def configure(request):
        data = await request.json()
        mode = data["mode"]
        port = data.get("port", "") if mode == "Control" else ""
        if mode not in ("Monitor", "Assistant", "Control"):
            return JSONResponse({}, 400)
        if port and bridge.output().get_ports().count(port) != 1:
            return JSONResponse({}, 400)
        os.environ["CUBASE_BRIDGE_WRITE"] = "1" if port else "0"
        os.environ["CUBASE_BRIDGE_PORT"] = port
        automix.mode = mode
        return JSONResponse({"mode": mode})

    async def spatial(request):
        with engine.lock:
            data = {
                k: [p for t, p in q if time.monotonic() - t < 3]
                for k, q in engine.cache.items()
            }
        return JSONResponse(
            {
                q[-1]["bus"] + "  /  " + k[:6]: automix.ms(q)
                for k, q in data.items()
                if q
            }
        )

    app.routes.insert(0, Route("/spatial", spatial))

    async def tag(request):
        import re

        automix.project = (
            re.sub(r"[^a-zA-Z0-9 _-]", "_", (await request.json())["name"][:56]).strip()
            or "Session"
        )
        return JSONResponse({})

    app.routes.insert(0, Route("/project", tag, methods=["POST"]))

    async def mix(request):
        try:
            return JSONResponse(
                await asyncio.to_thread(automix.run, (await request.json())["action"])
            )
        except Exception as e:
            return JSONResponse({"error": str(e)})

    app.routes.insert(0, Route("/configure", configure, methods=["POST"]))
    app.routes.insert(0, Route("/mix", mix, methods=["POST"]))

    async def status(request):
        return JSONResponse(
            dict(
                racks=rack_tools.discover(),
                calls=list(calls),
                client=clients[0] if clients else "",
                count=len(automix.current()),
                mode=automix.mode,
                undo=bool(automix.last),
            )
        )

    app.routes.insert(0, Route("/status", status))

    async def observe(scope, receive, send):
        if (
            scope["type"] == "http"
            and dict(scope["headers"]).get(b"x-bridge") != secret.encode()
        ):
            return await JSONResponse({}, 403)(scope, receive, send)
        if (
            scope.get("path") == "/mcp"
            and scope.get("method") == "POST"
            and b"x-self-test" not in dict(scope["headers"])
        ):
            data = bytearray()

            async def track():
                msg = await receive()
                data.extend(msg.get("body", b""))
                if not msg.get("more_body"):
                    try:
                        obj = json.loads(data)
                        name = obj.get("method", "")
                        if name == "initialize":
                            name = str(
                                obj.get("params", {})
                                .get("clientInfo", {})
                                .get("name", "client")
                            )
                        if obj.get("method") == "initialize":
                            clients.append(name[:40])
                        if name == "tools/call":
                            name = obj["params"]["name"]
                        calls.appendleft([time.strftime("%H:%M:%S"), str(name)[:50]])
                    except Exception:
                        pass
                return msg

            return await app(scope, track, send)
        await app(scope, receive, send)

    parent = os.getppid()

    def supervise():
        while os.getppid() == parent:
            time.sleep(1)
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=supervise, daemon=True).start()
    uvicorn.Server(
        uvicorn.Config(
            observe,
            log_level="error",
            access_log=False,
            ws="none",
            loop="asyncio",
            http="h11",
            lifespan="on",
        )
    ).run(sockets=[sock])


def client():
    for line in sys.stdin:
        if not line.strip():
            continue
        with connect() as c:
            if "--probe" in sys.argv:
                c.headers["X-Self-Test"] = "1"
            obj = json.loads(line)
            r = c.post(
                "/mcp",
                json=obj,
                headers={"Accept": "application/json, text/event-stream"},
            )
            r.raise_for_status()
            if r.content.strip():
                print(json.dumps(r.json()), flush=True)


exe = (
    [sys.executable]
    if getattr(sys, "frozen", False)
    else [sys.executable, str(Path(__file__).resolve())]
)
cfg = {
    "mcpServers": {"cubase-bridge": {"command": exe[0], "args": exe[1:] + ["--client"]}}
}


def test_server():
    messages = [
        dict(
            id=1,
            method="initialize",
            params=dict(
                protocolVersion="2025-03-26",
                capabilities={},
                clientInfo=dict(name="Manager", version="1"),
            ),
        ),
        dict(method="notifications/initialized"),
        dict(id=2, method="tools/list"),
        dict(
            id=3,
            method="tools/call",
            params=dict(name="meters", arguments=dict(seconds=0.35)),
        ),
    ]
    data = "".join(json.dumps(dict(jsonrpc="2.0", **m)) + "\n" for m in messages)
    r = subprocess.run(
        exe + ["--client", "--probe"],
        input=data,
        text=True,
        capture_output=True,
        timeout=18,
        check=True,
    )
    results = {
        item["id"]: item["result"] for item in map(json.loads, r.stdout.splitlines())
    }
    assert results[1]["serverInfo"]["name"] == "Cubase Bridge"
    assert not results[3].get("isError")
    tools = results[2]["tools"]
    assert any(t["name"] == "meters" for t in tools)
    return len(tools)


def launch():
    endpoint.unlink(missing_ok=True)
    with (home / "server.log").open("w") as stream:
        return subprocess.Popen(
            exe + ["--server"], stdout=stream, stderr=stream, stdin=subprocess.DEVNULL
        )


def health():
    with connect() as c:
        return c.get("/status", timeout=0.45).raise_for_status().json()


def stop(p):
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(6)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    endpoint.unlink(missing_ok=True)


def smoke():
    p = launch()
    try:
        for i in range(120):
            try:
                health()
                break
            except Exception:
                time.sleep(0.2)
        assert test_server() == 20
    finally:
        stop(p)


if __name__ == "__main__":
    if "--server" in sys.argv:
        worker()
        sys.exit()
    if "--client" in sys.argv:
        client()
        sys.exit()
    if "--smoke" in sys.argv:
        smoke()
        sys.exit()

from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QFrame,
    QLineEdit,
    QComboBox,
    QCheckBox,
    QMessageBox,
    QSystemTrayIcon,
    QMenu,
    QFileDialog,
)
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QDesktopServices
from PySide6.QtCore import Qt, QTimer, QSettings, QUrl
from concurrent.futures import ThreadPoolExecutor


def icon():
    pm = QPixmap(128, 128)
    pm.fill(Qt.transparent)
    paint = QPainter(pm)
    paint.setRenderHint(QPainter.Antialiasing)
    paint.setBrush(QColor("#65e3c2"))
    paint.setPen(Qt.NoPen)
    paint.drawRoundedRect(4, 4, 120, 120, 29, 29)
    paint.setPen(QPen(QColor("#11242a"), 10, Qt.SolidLine, Qt.RoundCap))
    for i, h in enumerate([8, 24, 39, 19, 7]):
        paint.drawLine(24 + i * 20, 64 - h, 24 + i * 20, 64 + h)
    paint.end()
    return QIcon(pm)


def install(path):
    if path.is_symlink():
        raise ValueError("Scegli un file locale")
    raw = path.read_bytes()
    obj = json.loads(raw)
    if not isinstance(obj, dict) or not isinstance(obj.get("mcpServers", {}), dict):
        raise ValueError("Formato MCP non riconosciuto")
    if "mcpServers" not in obj and obj and path.name != "claude_desktop_config.json":
        raise ValueError("Il file deve contenere mcpServers")
    obj.setdefault("mcpServers", {}).update(cfg["mcpServers"])
    backup = path.with_name(path.name + ".backup-" + str(time.time_ns()))
    with backup.open("xb") as out:
        out.write(raw)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(json.dumps(obj, ensure_ascii=False, indent=2).encode())
    if path.read_bytes() != raw:
        raise ValueError("File modificato durante il salvataggio")
    os.replace(out.name, path)
    return backup


class Manager(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Cubase Bridge 0.5")
        self.setMaximumWidth(760)
        self.setWindowIcon(icon())
        self.setMinimumWidth(685)
        self.settings = QSettings("CubaseBridge", "Manager")
        self.pool = ThreadPoolExecutor(1)
        self.p = None
        self.job = None
        self.ready = False
        self.fail = False
        self.setStyleSheet("""
            QWidget {background:#10141b;color:#f0f3f8;font-size:14px}
            QFrame#card {background:#191f29;border:1px solid #2e3745;border-radius:16px}
            QLabel,QCheckBox {background:transparent}
            QPushButton {border:1px solid #3b4656;background:#252e3b;min-height:19px;padding:7px 12px;border-radius:8px;font-weight:600}
            QPushButton:hover {background:#354359}
            QPushButton:disabled {color:#8490a2;background:#202733}
            QPushButton#main {background:#64e3c2;color:#12242b;border:none}
            QPushButton#main:hover {background:#95f8dc}
            QCheckBox {spacing:9px}
        """)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(21, 16, 21, 16)
        outer.setSpacing(11)

        def row(parent):
            box = QHBoxLayout()
            box.setSpacing(10)
            parent.addLayout(box)
            return box

        def label(parent, text, size=14, color="#aebbcf", bold=False):
            l = QLabel(text)
            l.setStyleSheet(
                "color:"
                + color
                + ";font-size:"
                + str(size)
                + "px;font-weight:"
                + ("600" if bold else "400")
            )
            parent.addWidget(l)
            return l

        def button(parent, text, action):
            b = QPushButton(text)
            b.clicked.connect(action)
            parent.addWidget(b)
            return b

        def card():
            pane = QFrame()
            pane.setObjectName("card")
            outer.addWidget(pane)
            lay = QVBoxLayout(pane)
            lay.setContentsMargins(17, 13, 17, 13)
            lay.setSpacing(9)
            return lay

        top = row(outer)
        label(top, "").setPixmap(self.windowIcon().pixmap(34, 34))
        label(top, "Cubase Bridge", 21, "white", True)
        top.addStretch()
        label(top, "MCP MANAGER", 12, "#66e5c1", True)
        server = card()
        head = row(server)
        self.dot = label(head, "●", 20, "#64e3c2")
        self.title = label(head, "Server fermo", 24, "white", True)
        head.addStretch()
        self.timer = label(head, "", 13)
        self.note = label(server, "Avvia il server per collegare il client.")
        self.note.setWordWrap(True)
        actions = row(server)
        self.power = button(actions, "Avvia server", self.toggle)
        self.power.setObjectName("main")
        self.restart = button(actions, "Riavvia", lambda: self.shutdown(True))
        self.test = button(actions, "Verifica connessione", self.verify)
        self.racks=[]
        self.rackButton=button(actions,'Rack VST3',self.show_racks)
        actions.addStretch()
        self.diag = label(server, "Controllo VST3…", 13)
        self.diag.setWordWrap(True)
        self.diag.setMinimumHeight(32)
        self.retries = 0
        self.sequence = 0
        mixbox = card()
        modes = row(mixbox)
        label(modes, "Auto Mix", 17, "white", True)
        self.project = QLineEdit()
        self.project.setPlaceholderText("Nome progetto")
        self.project.setMaxLength(56)
        self.project.setMaximumWidth(195)
        modes.addWidget(self.project)
        self.project.editingFinished.connect(self.tag)
        modes.addStretch()
        self.mode = QComboBox()
        self.mode.setMinimumWidth(115)
        self.mode.addItems(["Monitor", "Assistant", "Control"])
        modes.addWidget(self.mode)
        self.port = QComboBox()
        self.port.setMaximumWidth(185)
        self.port.addItem("MIDI disattivato", "")
        try:
            import rtmidi

            for name in rtmidi.MidiOut().get_ports():
                self.port.addItem(name, name)
        except Exception:
            pass
        modes.addWidget(self.port)
        self.mode.activated.connect(self.options)
        self.port.activated.connect(self.options)
        self.explain = label(
            mixbox,
            "Monitor legge i dati. Assistant aggiunge note. Control abilita il mix.",
            13,
        )
        self.explain.setWordWrap(True)
        self.explain.setMinimumHeight(36)
        group = row(mixbox)
        self.preview = button(group, "Analizza", lambda: self.do_mix("preview"))
        self.apply = button(group, "Mix automatico", lambda: self.do_mix("apply"))
        self.undo = button(group, "Annulla mix", lambda: self.do_mix("undo"))
        self.spatial = button(group, "Mid / Side", self.show_ms)
        button(group, "Storico", self.sessions)
        group.addStretch()
        connection = card()
        label(connection, "Collega il tuo client", 17, "white", True)
        label(
            connection,
            "Desktop usa lo ZIP. Per altri client scegli il JSON compatibile.",
            13,
        )
        links = row(connection)
        button(links, "Mostra ZIP", self.plugin)
        button(links, "Configura client…", self.configure)
        button(links, "Copia configurazione", self.copy)
        links.addStretch()
        self.client = label(connection, "In attesa della prima richiesta MCP", 13)
        self.client.setWordWrap(True)
        self.client.setTextFormat(Qt.PlainText)
        self.auto = QCheckBox("Avvia il server quando apro l’app")
        self.auto.setChecked(self.settings.value("auto", True, type=bool))
        self.auto.toggled.connect(lambda v: self.settings.setValue("auto", v))
        switches = row(outer)
        switches.addWidget(self.auto)
        self.login = QCheckBox("Apri al login")
        self.agent = (
            Path.home() / "Library/LaunchAgents/it.bayaka.cubasebridge.manager.plist"
        )
        self.login.setChecked(self.agent.is_file())
        self.login.clicked.connect(self.on_login)
        switches.addWidget(self.login)
        footer = row(outer)
        button(footer, "Apri registro", self.logs)
        button(footer, "Diagnostica", self.export)
        button(
            footer,
            "Aggiornamenti",
            lambda: QDesktopServices.openUrl(
                QUrl(
                    "https://github.com/gio-dev-bio/cubase-bridge/actions/workflows/suite.yml"
                )
            ),
        )
        footer.addStretch()
        button(footer, "Esci", self.quit)
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.menu = QMenu()
        self.menu.addAction("Apri Cubase Bridge", self.restore)
        self.quick = self.menu.addAction("Avvia server", self.toggle)
        self.menu.addAction("Esci", self.quit)
        self.tray.setContextMenu(self.menu)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.poll)
        self.tick.start(700)
        self.setstate("Server fermo", "#99a6ba")
        if self.auto.isChecked():
            self.start()

    def show_racks(self):
        from PySide6.QtWidgets import QDialog, QTextEdit
        d=QDialog(self)
        d.setWindowTitle("Rack VST3")
        d.resize(630,400)
        box=QVBoxLayout(d)
        heading=QLabel("Cubase Rack   /   Catene attive")
        heading.setStyleSheet("font-weight:600;font-size:19px")
        box.addWidget(heading)
        area=QTextEdit()
        area.setReadOnly(True)
        box.addWidget(area)
        def update():
            lines=[]
            for rack in self.racks:
                title=(rack.get('label') or 'Senza nome')+'   ·   '+rack['rack'][:6]
                edit=rack.get('armed') and self.mode.currentText()=='Control'
                lines.append(title+'   /   '+('Scrittura abilitata' if edit else 'Sola lettura'))
                for slot in rack['slots']:
                    state=slot.get('error') or ('Bypass' if slot.get('bypass') else ('Attivo' if slot.get('ready') else 'In attesa'))
                    lines.append('  '+str(slot.get('slot'))+'    '+(slot.get('name') or 'Vuoto')+'    ·    '+state+'    ·    '+str(slot.get('latency',0))+' campioni')
                lines.append('')
            content='\n'.join(lines) or 'Inserisci Cubase Rack su una traccia in Cubase.\nScegli Carica catena oppure aggiungi un VST3 per slot.'
            if area.toPlainText()!=content:area.setPlainText(content)
        foot=QLabel('Le modifiche richiedono Control e il pulsante Controllo AI nel rack.')
        box.addWidget(foot)
        timer=QTimer(d);timer.timeout.connect(update);timer.start(1000)
        update();d.exec();timer.stop();d.deleteLater()

    def show_ms(self):
        from PySide6.QtWidgets import QDialog, QGridLayout, QProgressBar

        d = QDialog(self)
        d.setWindowTitle("Mid / Side")
        d.setMinimumWidth(595)
        layout = QVBoxLayout(d)
        layout.setContentsMargins(21, 19, 21, 19)
        layout.setSpacing(12)
        top = QHBoxLayout()
        layout.addLayout(top)
        title = QLabel("Mid / Side")
        title.setStyleSheet("font-size:21px;font-weight:600")
        top.addWidget(title)
        top.addStretch()
        combo = QComboBox()
        combo.setMinimumWidth(180)
        top.addWidget(combo)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)
        layout.addLayout(grid)
        for col, name in enumerate(
            ["Banda · Hz", "Mid · dBFS", "Side · dBFS", "Quota Side", "%"]
        ):
            lab = QLabel(name)
            lab.setStyleSheet("color:#a7bacb;font-size:12px")
            grid.addWidget(lab, 0, col)
        cells = []
        for i in range(10):
            row = []
            for j in range(5):
                if j == 3:
                    item = QProgressBar()
                    item.setTextVisible(False)
                    item.setRange(0, 1000)
                    item.setFixedHeight(9)
                    item.setMinimumWidth(140)
                    item.setStyleSheet(
                        "QProgressBar{border:0;background:#26313f;border-radius:4px}QProgressBar::chunk{background:#65e3c2;border-radius:4px}"
                    )
                else:
                    item = QLabel("—")
                    if j:
                        item.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                grid.addWidget(item, i + 1, j)
                row.append(item)
            cells.append(row)
        foot = QLabel()
        foot.setStyleSheet("color:#aebbcf;font-size:13px")
        layout.addWidget(foot)

        def refresh():
            try:
                with connect() as c:
                    data = c.get("/spatial", timeout=0.4).raise_for_status().json()
            except Exception:
                data = {}
            keys = sorted(data)
            prev = combo.currentText()
            if keys != [combo.itemText(i) for i in range(combo.count())]:
                combo.clear()
                combo.addItems(keys)
                if prev in keys:
                    combo.setCurrentText(prev)
            rows = data.get(combo.currentText(), [])
            foot.setText(
                "Energia media negli ultimi 3 s. Una quota Side elevata richiede ascolto in mono."
                if rows
                else "Avvia il playback con Monitor o Balance 0.4."
            )
            for i, items in enumerate(cells):
                b = rows[i] if rows else None
                pc = b["side_pct"] if b else None
                vals = (
                    [
                        "–".join(map(str, b["hz"])),
                        format(b["mid_db"], ".1f"),
                        format(b["side_db"], ".1f"),
                        0,
                        "—" if pc is None else format(pc, ".1f"),
                    ]
                    if b
                    else ["—"] * 5
                )
                for j, item in enumerate(items):
                    if j == 3:
                        item.setValue(round((pc or 0) * 10))
                    else:
                        item.setText(vals[j])

        timer = QTimer(d)
        timer.timeout.connect(refresh)
        refresh()
        timer.start(900)
        d.exec()
        timer.stop()
        d.deleteLater()

    def tag(self):
        if self.ready:
            try:
                with connect() as c:
                    c.post(
                        "/project", json={"name": self.project.text()}, timeout=1
                    ).raise_for_status()
            except Exception:
                self.explain.setText("Nome progetto non salvato")

    def plugin(self):
        z = Path("/Library/Application Support/CubaseBridge/Cubase-Bridge-Desktop.zip")
        if z.exists():
            subprocess.Popen(["/usr/bin/open", "-R", str(z)])
        else:
            QMessageBox.information(
                self, "Estensione", "Installa il pacchetto completo per trovare lo ZIP."
            )

    def export(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Salva diagnostica", "Bridge.json", "JSON (*.json)"
        )
        if path:
            Path(path).write_text(
                json.dumps(
                    dict(
                        server=self.title.text(),
                        diagnostics=self.diag.text(),
                        mode=self.mode.currentText(),
                        last=self.client.text(),
                    ),
                    indent=2,
                )
            )

    def sessions(self):
        d = home / "Sessions"
        d.mkdir(exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def on_login(self, enabled):
        import plistlib

        try:
            if enabled:
                self.agent.parent.mkdir(parents=True, exist_ok=True)
                self.agent.write_bytes(
                    plistlib.dumps(
                        dict(
                            Label=self.agent.stem, ProgramArguments=exe, RunAtLoad=True
                        )
                    )
                )
            else:
                self.agent.unlink(missing_ok=True)
        except OSError as e:
            self.login.setChecked(not enabled)
            QMessageBox.warning(self, "Login", str(e))

    def options(self, *args):
        mode = self.mode.currentText()
        if mode != "Control":
            self.port.setCurrentIndex(0)
        if (
            mode == "Control"
            and QMessageBox.question(
                self,
                "Abilita modifiche",
                "Il client può modificare i Monitor e gli effetti nei rack con Controllo AI attivo. Usa una copia del progetto e un solo bus per ruolo. Se selezioni una porta MIDI, il client potrà anche inviare comandi senza conferma del canale. Continuare?",
            )
            != QMessageBox.Yes
        ):
            self.mode.setCurrentIndex(0)
            self.port.setCurrentIndex(0)
            mode = "Monitor"
        try:
            with connect() as c:
                c.post(
                    "/configure",
                    json=dict(mode=mode, port=self.port.currentData()),
                    timeout=2,
                ).raise_for_status()
        except Exception:
            self.power.setEnabled(False)
            self.shutdown(False)
            QMessageBox.warning(
                self,
                "Impostazioni",
                "Impossibile confermare le autorizzazioni. Server in arresto.",
            )
        self.port.setEnabled(mode == "Control")

    def do_mix(self, action):
        if self.job or not self.ready:
            return

        def ask():
            with connect() as c:
                return (
                    c.post("/mix", json=dict(action=action)).raise_for_status().json()
                )

        self.job = ("mix", self.pool.submit(ask))
        self.setstate("Misurazione…", "#fac979")
        self.explain.setText("Mantieni il loop in riproduzione fino al termine.")

    def describe(self, result):
        if "error" in result:
            return result["error"]
        title = {
            "preview": "Anteprima",
            "applied": "Applicato",
            "rolled_back": "Ripristinato",
            "restored": "Mix annullato",
            "check_reset_mix": "Ripristino incompleto. Usa Reset mix nei Monitor.",
        }[result["status"]]
        details = [
            r["bus"]
            + " "
            + format(r["trim_db"], "+.1f")
            + " dB"
            + (
                " / EQ "
                + r["eq_path"]
                + " −"
                + str(r["cut_db"])
                + " dB a "
                + str(r["hz"])
                + " Hz"
                if r["cut_db"]
                else ""
            )
            + (" / Comp " + str(r["threshold_db"]) + " dB" if r["threshold_db"] else "")
            + (
                (" / Side bassi −" + str(r["low_side_cut_db"]) + " dB")
                if r["low_side_cut_db"]
                else ""
            )
            for r in result.get("changes", {}).values()
        ]
        return " · ".join([title] + details + [result.get("reason", "Vedi Storico")])

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def setstate(self, title, color):
        self.title.setText(title)
        self.tray.setToolTip("Cubase Bridge · " + title)
        self.dot.setStyleSheet("font-size:20px;color:" + color)
        txt = "Arresta server" if self.p else "Avvia server"
        self.power.setText(txt)
        self.quick.setText(txt)
        enabled = self.ready and not self.job
        self.mode.setEnabled(enabled)
        self.port.setEnabled(enabled and self.mode.currentText() == "Control")
        self.preview.setEnabled(enabled)
        self.spatial.setEnabled(enabled)
        self.apply.setEnabled(enabled and self.mode.currentText() == "Control")
        self.undo.setEnabled(self.apply.isEnabled())
        self.rackButton.setEnabled(enabled)
        if not self.ready:self.racks=[]
        self.test.setEnabled(self.ready and not self.job)
        self.restart.setEnabled(bool(self.p) and not self.job)
        self.power.setEnabled(not self.job)
        self.quick.setEnabled(not self.job)

    def start(self):
        if self.p or self.job:
            return
        self.mode.setCurrentIndex(0)
        self.port.setCurrentIndex(0)
        self.client.clear()
        self.starttime = time.monotonic()
        self.ready = False
        self.client.setText("In attesa della prima richiesta MCP")
        self.note.setText("Controllo della porta e del servizio locale…")
        try:
            self.p = launch()
        except OSError as e:
            self.note.setText(str(e))
            self.setstate("Avvio non riuscito", "#ff947e")
            return
        self.setstate("Avvio in corso", "#fac979")

    def toggle(self):
        if self.p:
            self.shutdown(False)
        else:
            self.start()

    def shutdown(self, restart):
        if self.job:
            return
        self.ready = False
        self.job = ("restart" if restart else "stop", self.pool.submit(stop, self.p))
        self.setstate("Riavvio…" if restart else "Arresto…", "#fac979")
        self.note.setText("Chiusura della sessione in corso…")

    def verify(self):
        if not self.ready or self.job:
            return
        self.job = ("test", self.pool.submit(test_server))
        self.note.setText("Verifica del collegamento MCP e degli strumenti…")
        self.setstate("Verifica in corso", "#fac979")

    def poll(self):
        if self.job:
            op, f = self.job
            if not f.done():
                return
            self.job = None
            if op == "mix":
                try:
                    self.explain.setText(self.describe(f.result()))
                except Exception:
                    self.explain.setText(
                        "Verifica i Monitor. Risposta non disponibile."
                    )
            elif op == "test":
                try:
                    self.note.setText(
                        "Test superato  ·  "
                        + str(f.result())
                        + " strumenti MCP disponibili"
                    )
                except Exception:
                    self.note.setText("Test non riuscito. Riavvia il server e riprova.")
            else:
                self.p = None
                self.timer.clear()
                self.diag.setText("Misurazioni interrotte")
                self.note.setText("Puoi riavviarlo in qualsiasi momento.")
                self.client.setText("Server disattivato")
                self.setstate("Server fermo", "#99a6ba")
                if op == "restart":
                    self.start()
                return
        if not self.p:
            return
        if self.p.poll() is not None:
            retry = self.ready and self.retries < 2
            self.p = None
            self.ready = False
            self.timer.clear()
            if retry:
                self.retries += 1
                self.start()
                return
            self.setstate("Server non disponibile", "#ff947e")
            log = (home / "server.log").read_text(errors="replace")
            self.note.setText(
                "Chiudi il vecchio Bridge o Monitor.command e riprova."
                if "Port busy" in log
                else "Apri il registro per controllare il problema."
            )
            return
        t = int(time.monotonic() - self.starttime)
        try:
            data = health()
        except Exception:
            if t > 12 or self.ready:
                self.ready = False
                self.setstate("Nessuna risposta", "#ff947e")
                self.note.setText("Prova a riavviare il server.")
            return
        if not self.ready:
            self.ready = True
            self.tag()
            self.note.setText("Pronto per le richieste MCP su questo Mac.")
        self.ready = True
        self.setstate("Server attivo", "#64e3c2")
        self.timer.setText("%02d:%02d:%02d" % (t // 3600, t // 60 % 60, t % 60))
        self.sequence += 1
        if self.sequence % 5 == 1:
            vst = [
                Path("/Library/Audio/Plug-Ins/VST3"),
                Path.home() / "Library/Audio/Plug-Ins/VST3",
            ]
            found = [
                name
                for name in ("Monitor", "Balance", "Rack")
                if any((d / ("Cubase " + name + ".vst3")).exists() for d in vst)
            ]
            daw = "Cubase non rilevato"
            cpu = ""
            try:
                lines = subprocess.check_output(
                    ["/bin/ps", "-axo", "pid=,pcpu=,rss=,comm="], text=True, timeout=1
                ).splitlines()
                for line in lines:
                    pid, pct, rss, cmd = line.split(None, 3)
                    if (
                        "/Cubase" in cmd
                        and ".app/Contents/MacOS/Cubase" in cmd
                        and "Cubase Bridge" not in cmd
                    ):
                        daw = "Cubase aperto"
                    if pid == str(self.p.pid):
                        cpu = (
                            "  ·  Server "
                            + pct
                            + "% CPU / "
                            + str(int(rss) // 1024)
                            + " MB"
                        )
            except Exception:
                pass
            self.machine = daw + "  ·  VST3 " + (", ".join(found) or "assenti") + cpu
        self.racks=data.get("racks",[])
        self.rackButton.setText("Rack VST3  ·  "+str(len(self.racks)))
        self.diag.setText(self.machine + "  ·  Istanze recenti " + str(data["count"]))
        if data["calls"]:
            self.client.setText(
                (data["client"] or "Client esterno")
                + "  ·  Ultima richiesta  ·  "
                + data["calls"][0][0]
                + "  ·  "
                + data["calls"][0][1]
            )

    def copy(self):
        QApplication.clipboard().setText(json.dumps(cfg, indent=2))
        QMessageBox.information(
            self,
            "Configurazione copiata",
            "Incolla la voce cubase-bridge nelle impostazioni MCP del client e riavvia il client.",
        )

    def configure(self):
        dest, _ = QFileDialog.getOpenFileName(
            self,
            "Seleziona la configurazione MCP del client",
            str(Path.home() / "Library/Application Support"),
            "JSON (*.json)",
        )
        if not dest:
            return
        if (
            QMessageBox.question(
                self,
                "Collega il client",
                "Salvare la voce cubase-bridge in "
                + dest
                + "? Verrà creata una copia di sicurezza e le altre voci resteranno invariate.",
            )
            != QMessageBox.Yes
        ):
            return
        try:
            backup = install(Path(dest))
            QMessageBox.information(
                self,
                "Client configurato",
                "Riavvia il client. Copia di sicurezza nella stessa cartella con nome "
                + backup.name,
            )
        except Exception as e:
            QMessageBox.warning(self, "Configurazione non riuscita", str(e))

    def logs(self):
        if (home / "server.log").exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(home / "server.log")))
        else:
            QMessageBox.information(self, "Registro", "Avvia prima il server.")

    def closeEvent(self, event):
        event.ignore()
        if self.tray.isVisible():
            self.hide()
        else:
            self.showMinimized()

    def quit(self):
        QApplication.quit()

    def finish(self):
        self.tick.stop()
        self.pool.shutdown(wait=True)
        stop(self.p)
        self.tray.hide()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Cubase Bridge")
    app.setQuitOnLastWindowClosed(False)
    lock = (home / "manager.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        QMessageBox.information(
            None,
            "Cubase Bridge",
            "Il gestore è già aperto. Usa l’icona nella barra dei menu.",
        )
        sys.exit()
    window = Manager()
    app.aboutToQuit.connect(window.finish)
    window.show()
    if "--ui-test" in sys.argv:

        def check():
            if window.ready and not window.job:
                if "superato" in window.note.text():
                    window.grab().save("Preview.png")
                    app.exit(0)
                elif "non riuscito" in window.note.text():
                    app.exit(1)
                else:
                    window.verify()

        timer = QTimer()
        timer.timeout.connect(check)
        timer.start(500)
        QTimer.singleShot(45000, lambda: app.exit(2))
    sys.exit(app.exec())
