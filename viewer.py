import sys
import os
import traceback
import time
from pathlib import Path
from PySide6.QtCore import (
    Qt,
    QSettings,
    QThread,
    Signal,
    QTimer,
    QLockFile,
    QStandardPaths,
)
from PySide6.QtGui import QIcon, QSurfaceFormat, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QFileDialog,
    QMenu,
    QStackedWidget,
    QMessageBox,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket

ROOT = Path(__file__).resolve().parent
TYPES = (ROOT / "formats.txt").read_text().split()
FILTER = "3D-Modelle (" + " ".join("*." + ext for ext in TYPES) + ")"
SETTINGS = QSettings("FacetDeck", "Viewer")
NAME = "FacetDeck-" + os.environ["USERNAME"]


def error(*args):
    with open(ROOT / "error.log", "a", encoding="utf8") as file:
        traceback.print_exception(*args, file=file)
    QMessageBox.critical(None, "FacetDeck", str(args[1]))


class Reader(QThread):
    done = Signal(str, object, str)

    def __init__(self, path):
        super().__init__()
        self.path = path

    def run(self):
        try:
            from models import load

            self.done.emit(self.path, load(Path(self.path)), "")
        except Exception as exc:
            self.done.emit(self.path, None, str(exc) or "Fehler beim Einlesen.")


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.resize(1280, 840)
        self.setMinimumSize(790, 480)
        self.setAcceptDrops(True)
        self.setWindowTitle("FacetDeck")
        self.setWindowIcon(QIcon(str(ROOT / "FacetDeck.ico")))
        self.setStyleSheet((ROOT / "theme.qss").read_text(encoding="utf-8-sig"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        def panel(name):
            widget = QWidget()
            widget.setObjectName(name)
            widget.setAttribute(Qt.WA_StyledBackground)
            row = QHBoxLayout(widget)
            row.setContentsMargins(20, 12, 20, 12)
            row.setSpacing(5)
            layout.addWidget(widget)
            return row

        bar = panel("header")
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(32, 32))
        bar.addWidget(mark)
        brand = QLabel("FacetDeck")
        brand.setObjectName("brand")
        bar.addWidget(brand)
        bar.addSpacing(24)

        def button(name, fn, key=None, style=""):
            b = QPushButton(name)
            b.setObjectName(style)
            b.setCursor(Qt.PointingHandCursor)
            bar.addWidget(b)
            b.clicked.connect(fn)
            if key:
                b.setToolTip(key)
                QShortcut(QKeySequence(key), self, activated=fn)
            return b

        button("Öffnen", self.choose, "Ctrl+O", "open")
        self.recent = button("Zuletzt", self.history)
        bar.addStretch()
        self.shaded = button("Flächen", self.shade)
        self.shaded.setCheckable(True)
        self.shaded.setChecked(True)
        self.wire = button("Drahtgitter", self.toggle)
        self.wire.setCheckable(True)
        QShortcut(QKeySequence("W"), self, activated=self.wire.click)
        bar.addSpacing(12)
        button("\ue740", self.fullscreen, "F11", "icon").setToolTip("Vollbild   F11")
        self.print_mode = button("3D-Druck", self.print_toggle, None, "print")
        self.print_mode.setCheckable(True)
        self.print_mode.setChecked(True)
        self.more = button("•••", self.menu, None, "more")
        self.more.setToolTip("Weitere Optionen")
        from tabs import ModelTabs

        self.tabs = ModelTabs()
        self.tabs.setExpanding(False)
        self.tabs.setElideMode(Qt.ElideMiddle)
        self.tabs.setAutoHide(False)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.switch)
        layout.addWidget(self.tabs)
        self.stack = QStackedWidget()
        self.message = QLabel()
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        self.message.setAlignment(Qt.AlignCenter)
        self.message.setStyleSheet("font: 14pt 'Segoe UI';color:#b4cadb")
        self.stack.addWidget(self.message)
        from inspector import Inspector

        self.panel = Inspector(self)
        self.panel.hide()
        body = QHBoxLayout()
        body.setSpacing(0)
        layout.addLayout(body, 1)
        canvas = QVBoxLayout()
        canvas.setSpacing(0)
        body.addLayout(canvas, 1)
        canvas.addWidget(self.stack, 1)
        body.addWidget(self.panel)
        self.welcome = QWidget()
        intro = QVBoxLayout(self.welcome)
        intro.setAlignment(Qt.AlignCenter)
        intro.setSpacing(13)
        logo = QLabel()
        logo.setPixmap(self.windowIcon().pixmap(88, 88))
        intro.addWidget(logo, 0, Qt.AlignCenter)
        for text, style in [
            ("3D-Modell öffnen", "title"),
            ("Dateien hier ablegen oder auf dem PC auswählen", "hint"),
        ]:
            label = QLabel(text)
            label.setObjectName(style)
            intro.addWidget(label, 0, Qt.AlignCenter)
        intro.addSpacing(8)
        browse = QPushButton("Dateien auswählen")
        browse.setObjectName("open")
        browse.setCursor(Qt.PointingHandCursor)
        browse.clicked.connect(self.choose)
        intro.addWidget(browse, 0, Qt.AlignCenter)
        intro.addSpacing(14)
        formats = QLabel(
            "STEP   ·   STL   ·   IGES   ·   BREP   ·   OBJ   ·   PLY   ·   OFF   ·   3MF   ·   GLB   ·   glTF"
        )
        formats.setObjectName("formats")
        intro.addWidget(formats, 0, Qt.AlignCenter)
        self.stack.addWidget(self.welcome)
        self.controls = QWidget()
        row = QHBoxLayout(self.controls)
        row.setContentsMargins(0, 0, 0, 14)
        row.addStretch()
        group = QWidget()
        group.setObjectName("views")
        group.setAttribute(Qt.WA_StyledBackground)
        bar = QHBoxLayout(group)
        bar.setContentsMargins(5, 5, 5, 5)
        bar.setSpacing(2)
        for i, name in enumerate(["Iso", "Vorne", "Rechts", "Oben"]):
            button(name, lambda checked=False, n=name: self.orient(n), str(i + 1))
        bar.addSpacing(10)
        button("−", lambda: self.zoom(1 / 1.2)).setToolTip("Verkleinern")
        button("Einpassen", self.fit, "F")
        button("+", lambda: self.zoom(1.2)).setToolTip("Vergrößern")
        row.addWidget(group)
        row.addStretch()
        canvas.addWidget(self.controls)
        footer = panel("footer")
        footer.setContentsMargins(18, 8, 18, 8)
        self.info = QLabel()
        self.info.setObjectName("status")
        self.info.setTextFormat(Qt.PlainText)
        footer.addWidget(self.info, 1)
        hint = QLabel("Links drehen     ·     Rechts verschieben     ·     Rad zoomen")
        hint.setObjectName("caption")
        footer.addWidget(hint)
        self.view = None
        self.active = None
        self.items = {}
        self.jobs = []
        self.reader = None
        self.idle()
        for key, fn in [
            ("Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex())),
            ("Ctrl+Tab", self.next_tab),
            ("F5", self.reload),
            ("Ctrl+S", self.save),
            ("F11", self.fullscreen),
            ("Esc", self.showNormal),
            ("+", lambda: self.zoom(1.2)),
            ("-", lambda: self.zoom(1 / 1.2)),
        ]:
            QShortcut(QKeySequence(key), self, activated=fn)

    def idle(self):
        self.stack.setCurrentWidget(self.welcome)
        self.controls.hide()
        self.info.setText("Bereit")
        self.tabs.hide()
        self.setWindowTitle("FacetDeck")

    def choose(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Modelle öffnen", SETTINGS.value("folder", ""), FILTER
        )
        for path in paths:
            self.open(path)

    def history(self):
        m = QMenu(self)
        for path in SETTINGS.value("recent", [], type=list):
            m.addAction(path.replace("&", "&&"), lambda p=path: self.open(p))
        if m.isEmpty():
            m.addAction("Keine Dateien").setEnabled(False)
        m.exec(self.recent.mapToGlobal(self.recent.rect().bottomLeft()))
        m.deleteLater()

    def menu(self):
        m = QMenu(self)
        m.addAction("Neu laden     F5", self.reload)
        m.addAction("Ansicht als PNG speichern     Strg+S", self.save)
        m.addAction("Vollbild     F11", self.fullscreen)
        m.addAction(
            "Tab schließen     Strg+W", lambda: self.close_tab(self.tabs.currentIndex())
        )
        m.exec(self.more.mapToGlobal(self.more.rect().bottomRight()))
        m.deleteLater()

    def fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def dragEnterEvent(self, e):
        if any(
            u.isLocalFile() and Path(u.toLocalFile()).suffix.lower()[1:] in TYPES
            for u in e.mimeData().urls()
        ):
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower()[1:] in TYPES:
                self.open(u.toLocalFile())
        e.acceptProposedAction()

    def open(self, path):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        if not path:
            return
        path = str(Path(path).absolute())
        for i in range(self.tabs.count()):
            if self.tabs.tabData(i).casefold() == path.casefold():
                self.tabs.setCurrentIndex(i)
                return
        self.items[path] = {}
        self.tabs.show()
        self.tabs.blockSignals(True)
        i = self.tabs.addTab(Path(path).name.replace("&", "&&"))
        self.tabs.setTabData(i, path)
        self.tabs.setTabToolTip(i, path)
        self.tabs.setCurrentIndex(i)
        self.tabs.blockSignals(False)
        self.switch(i)

    def close_tab(self, i):
        if i >= 0:
            path = self.tabs.tabData(i)
            if not self.discard(path):
                return
            del self.items[path]
            self.tabs.removeTab(i)

    def next_tab(self):
        if self.tabs.count():
            self.tabs.setCurrentIndex(
                (self.tabs.currentIndex() + 1) % self.tabs.count()
            )

    def print_toggle(self):
        if self.print_mode.isChecked() and self.view and self.view.data is not None:
            self.panel.refresh()
        else:
            self.panel.hide()
            if self.view:
                self.view.heat = False
                self.view.update()

    def discard(self, path):
        return (
            not self.items[path].get("modified")
            or QMessageBox.question(
                self,
                "Vorschau verwerfen",
                Path(path).name + " enthält Änderungen. Vorschau verwerfen?",
            )
            == QMessageBox.Yes
        )

    def reload(self):
        if self.active and self.active not in self.jobs and self.discard(self.active):
            self.items[self.active] = {}
            self.switch(self.tabs.currentIndex())

    def switch(self, i):
        if self.view and self.active in self.items and self.view.data is not None:
            self.items[self.active]["camera"] = (
                self.view.rot,
                self.view.zoom,
                self.view.pan,
                self.view.wire,
            )
        self.active = self.tabs.tabData(i) if i >= 0 else None
        self.controls.hide()
        self.panel.hide()
        self.stack.setCurrentIndex(0)
        if self.view:
            self.view.data = None
        if not self.active:
            self.idle()
            return
        path = self.active
        self.setWindowTitle(Path(path).name + "  ·  FacetDeck")
        item = self.items[path]
        item["used"] = time.monotonic()
        if "model" in item:
            self.display()
        elif "error" in item:
            self.message.setText(
                "Modell konnte nicht geöffnet werden\n\n"
                + item["error"][:350]
                + "\n\nF5 zum erneuten Laden"
            )
            self.info.setText("Ladefehler")
        else:
            self.message.setText(Path(path).name + "\n\nModell wird geladen …")
            self.info.setText("Lädt …")
            if path not in self.jobs:
                self.jobs.append(path)
            self.start_next()

    def start_next(self):
        if self.reader or not self.jobs:
            return
        path = self.jobs[0]
        self.reader = Reader(path)
        self.reader.done.connect(self.loaded)
        self.reader.finished.connect(self.finished)
        self.reader.start()

    def finished(self):
        self.reader.deleteLater()
        self.reader = None
        self.jobs.pop(0)
        self.jobs = [p for p in self.jobs if p in self.items]
        self.start_next()
        if not self.isVisible():
            self.close()

    def loaded(self, path, model, err):
        if path not in self.items:
            return
        if err:
            self.items[path]["error"] = err
        else:
            self.items[path]["model"] = model
            recent = SETTINGS.value("recent", [], type=list)
            SETTINGS.setValue(
                "recent", ([path] + [p for p in recent if p != path])[:10]
            )
            SETTINGS.setValue("folder", str(Path(path).parent))
            # Only the active tab needs GPU storage. Evict old CPU meshes over budget.
            total = 0
            for key in sorted(
                self.items,
                key=lambda p: (p == self.active, self.items[p]["used"]),
                reverse=True,
            ):
                item = self.items[key]
                if "model" in item:
                    cost = item["model"][0].nbytes
                    total += cost
                    if (
                        total > 512 * 1024**2
                        and key != self.active
                        and not item.get("modified")
                        and (not self.panel.task or self.panel.task.item is not item)
                    ):
                        del item["model"]
                        total -= cost
        if path == self.active:
            self.switch(self.tabs.currentIndex())

    def display(self):
        if self.view is None:
            from viewport import View

            self.view = View()
            self.stack.addWidget(self.view)
        item = self.items[self.active]
        data, size, ext = item["model"]
        self.view.data = data
        self.view.pending = True
        self.controls.show()
        self.print_toggle()
        self.stack.setCurrentWidget(self.view)
        if "camera" in item:
            self.view.rot, self.view.zoom, self.view.pan, self.view.wire = item[
                "camera"
            ]
        else:
            self.view.wire = False
            self.view.home()
        self.wire.setChecked(self.view.wire)
        self.shaded.setChecked(not self.view.wire)
        self.view.update()
        unit = "mm" if ext in ("step", "stp", "igs", "iges") else "Modelleinheiten"
        dims = " × ".join(f"{n:.5g}".replace(".", ",") for n in size)
        self.info.setText(
            f"{ext.upper()}    ·    {len(data):_} Dreiecke    ·    {dims} {unit}".replace(
                "_", " "
            )
        )

    def orient(self, name):
        if self.view and self.view.data is not None:
            self.view.home(name)

    def fit(self):
        if self.view:
            self.view.fit()

    def shade(self):
        self.wire.setChecked(False)
        self.toggle()

    def toggle(self):
        self.shaded.setChecked(not self.wire.isChecked())
        if self.view:
            self.view.wire = self.wire.isChecked()
            self.view.update()

    def zoom(self, factor):
        if self.view:
            self.view.magnify(factor)

    def save(self):
        if self.view and self.view.data is not None:
            dest, _ = QFileDialog.getSaveFileName(
                self,
                "Ansicht speichern",
                str(Path(self.active).with_suffix(".png")),
                "PNG (*.png)",
            )
            if dest and not self.view.grabFramebuffer().save(dest, "PNG"):
                QMessageBox.warning(
                    self, "FacetDeck", "PNG konnte nicht gespeichert werden."
                )

    def closeEvent(self, event):
        if self.panel.task:
            event.ignore()
            return
        if self.isVisible() and any(not self.discard(p) for p in self.items):
            event.ignore()
            return
        if self.reader:
            self.jobs = self.jobs[:1]
            self.hide()
            event.ignore()


def main():
    app = QApplication(sys.argv[:1])
    sys.excepthook = error
    path = sys.argv[1] if len(sys.argv) > 1 else ""
    lock = QLockFile(
        QStandardPaths.writableLocation(QStandardPaths.TempLocation)
        + "/"
        + NAME
        + ".lock"
    )
    if not lock.tryLock(0):
        client = QLocalSocket()
        client.connectToServer(NAME)
        if client.waitForConnected(1500):
            client.write((path + "\n").encode())
            client.waitForBytesWritten(1000)
            return
        if not lock.tryLock(1000):
            raise RuntimeError("Das laufende Fenster reagiert nicht.")
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    win = Window()
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)

    def accept():
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()
            if socket.bytesAvailable() or socket.waitForReadyRead(1000):
                win.open(bytes(socket.readAll()).decode().strip())
            socket.deleteLater()

    server.newConnection.connect(accept)
    if not server.listen(NAME):
        raise RuntimeError(server.errorString())
    win.show()
    QTimer.singleShot(0, lambda: win.open(path))
    app.exec()


if __name__ == "__main__":
    main()
