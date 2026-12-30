import os
import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import (
    QLocale,
    QLockFile,
    QPointF,
    QSettings,
    QStandardPaths,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import QIcon, QQuaternion, QSurfaceFormat
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSlider,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from facetdeck import __version__, i18n
from facetdeck.browse import Folder, file_stamp
from facetdeck.i18n import number, tr
from facetdeck.revisions import RevisionActions
from facetdeck.shortcuts import Shortcuts

ROOT = Path(__file__).resolve().parent / "assets"
TYPES = (ROOT / "formats.txt").read_text().split()
PATTERNS = " ".join("*." + ext for ext in TYPES) + ")"
SETTINGS = QSettings("FacetDeck", "Viewer")
NAME = "FacetDeck-" + os.environ["USERNAME"]


def error(*args):
    try:
        folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "FacetDeck"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "error.log").open("a", encoding="utf8") as file:
            traceback.print_exception(*args, file=file)
    except OSError:
        pass
    QMessageBox.critical(None, "FacetDeck", str(args[1]))


class Reader(QThread):
    done = Signal(str, object, str)

    def __init__(self, path, item, bedsize, cached=None):
        super().__init__()
        self.path = path
        self.item = item
        self.sources = item.get("sources")
        self.bedsize = bedsize
        self.first = item.pop("first", None)
        self.cached = cached
        self.stamp = None
        self.cancelled = False
        self.transfer_to = None

    def run(self):
        source = None
        try:
            from facetdeck.models import MAX_PARTS, load, load_parts

            if not self.sources:
                self.stamp = file_stamp(self.path)
                if self.cached and self.cached[0] == self.stamp:
                    result = self.cached[1]
                else:
                    result = load_parts(Path(self.path))
            else:
                from facetdeck.packing import file_plate

                if len(self.sources) > MAX_PARTS:
                    raise ValueError(
                        tr("Maximal {count} Dateien pro Platte.").format(count=MAX_PARTS)
                    )
                models = [self.first] if self.first is not None else []
                for source in self.sources[len(models) :]:
                    if self.isInterruptionRequested():
                        self.cancelled = True
                        return
                    models.append(load(Path(source)))
                source = None
                if self.isInterruptionRequested():
                    self.cancelled = True
                    return
                result = file_plate(models, [Path(p).stem for p in self.sources], self.bedsize)
            from facetdeck.rendercache import prepare_fit

            prepare_fit(result[0][0], self.item.get("initial_view", "Iso"))
            self.done.emit(self.path, result, "")
        except Exception as exc:  # noqa: BLE001 - importer errors cross the Qt thread boundary
            message = str(exc) or "Fehler beim Einlesen."
            if source:
                message = Path(source).name + "\n" + tr(message)
            self.done.emit(self.path, None, message)


class Window(QWidget, RevisionActions):
    def __init__(self):
        super().__init__()
        self.resize(1340, 900)
        self.setMinimumSize(850, 500)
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
        self.header = bar.parentWidget()
        self.focus_mode = False
        self.revision = None
        self.pick_action = None
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(32, 32))
        bar.addWidget(mark)
        brand = QLabel("FacetDeck")
        brand.setObjectName("brand")
        bar.addWidget(brand)
        version = QLabel(f"v{__version__}")
        version.setObjectName("version")
        version.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bar.addWidget(version)
        bar.addSpacing(10)

        self.shortcuts = Shortcuts(self, SETTINGS)

        def button(name, fn, key=None, style="", label=None):
            b = QPushButton(name)
            b.setObjectName(style)
            b.setCursor(Qt.PointingHandCursor)
            bar.addWidget(b)
            b.clicked.connect(fn)
            if key:
                self.shortcuts.add(key, b.click, label or name, b)
            return b

        button("Öffnen", self.choose, "Ctrl+O", "open")
        self.recent = button("Zuletzt", self.history)
        bar.addStretch()
        self.shaded = button("Flächen", self.shade)
        self.shaded.setCheckable(True)
        self.shaded.setChecked(True)
        self.wire = button("Drahtgitter", self.toggle)
        self.wire.setCheckable(True)
        self.layers = button("Schichten", lambda: self.select_mode("layers"))
        self.layers.setCheckable(True)
        self.shortcuts.add("L", self.layers.click, "Schichten", self.layers)
        self.shortcuts.add("W", self.wire.click, "Drahtgitter", self.wire)
        self.shortcuts.add("S", self.shaded.click, "Flächen", self.shaded)
        bar.addSpacing(12)
        button("\ue740", self.fullscreen, "F11", "icon", "Vollbild")
        self.print_mode = button("3D-Druck", self.print_toggle, None, "print")
        self.shortcuts.add("P", self.print_mode.click, "3D-Druck", self.print_mode)
        self.print_mode.setCheckable(True)
        self.print_mode.setChecked(True)
        self.more = button("•••", self.menu, None, "more")
        self.more.setToolTip("Weitere Optionen")
        from facetdeck.tabs import ModelTabs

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
        from facetdeck.inspector import Inspector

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
        button("−", lambda: self.zoom(1 / 1.2), "-", label="Verkleinern")
        button("Einpassen", self.fit, "F")
        button("+", lambda: self.zoom(1.2), "+", label="Vergrößern")
        bar.addSpacing(8)
        self.measure = button("Messen", lambda checked: self.view.set_measuring(checked))
        self.measure.setCheckable(True)
        row.addWidget(group)
        row.addStretch()
        canvas.addWidget(self.controls)
        self.prompt = QWidget()
        self.prompt.setObjectName("pickBar")
        prompts = QHBoxLayout(self.prompt)
        prompts.setContentsMargins(15, 8, 15, 10)
        self.prompt_label = QLabel()
        self.prompt_label.setTextFormat(Qt.PlainText)
        self.prompt_label.setWordWrap(True)
        prompts.addWidget(self.prompt_label, 1)
        cancel = QPushButton("Abbrechen")
        cancel.clicked.connect(self.cancel_pick)
        prompts.addWidget(cancel)
        self.prompt.hide()
        canvas.addWidget(self.prompt)
        footer = panel("footer")
        self.footer = footer.parentWidget()
        footer.setContentsMargins(18, 8, 18, 8)
        from facetdeck.inspector import CopyLabel

        self.info = CopyLabel(lambda: self.panel.copy_dimensions())
        self.info.setObjectName("status")
        self.info.setTextFormat(Qt.PlainText)
        footer.addWidget(self.info, 1)
        self.hint = QLabel("Links drehen     ·     Rechts verschieben     ·     Rad zoomen")
        self.hint.setObjectName("caption")
        footer.addWidget(self.hint)
        self.folder = Folder(self, TYPES)
        self.folder.changed.connect(self.update_folder)
        self.folder.navigate.connect(self.browse_to)
        self.previous_file = QPushButton("←")
        self.next_file = QPushButton("→")
        self.folder_count = QLabel()
        self.folder_count.setObjectName("caption")
        self.folder_count.setAlignment(Qt.AlignCenter)
        self.keep_view = QPushButton("Ansicht halten")
        self.keep_view.setObjectName("holdView")
        self.keep_view.setToolTip(
            "Blickwinkel, Zoom und Verschiebung beim Dateiwechsel beibehalten"
        )
        self.keep_view.setCheckable(True)
        self.keep_view.setChecked(SETTINGS.value("keep_view", False, type=bool))
        self.keep_view.toggled.connect(self.toggle_keep_view)
        self.shared_camera = None
        for control in (self.previous_file, self.folder_count, self.next_file, self.keep_view):
            footer.addWidget(control)
            if control is not self.folder_count:
                control.setCursor(Qt.PointingHandCursor)
        # Create the GL child before show(): adding the first GL widget later
        # makes Qt recreate the native window underneath the loading screen.
        from facetdeck.viewport import View

        self.view = View()
        self.view.measuringChanged.connect(self.measure.setChecked)
        self.view.surfacePicked.connect(self.pick_surface)
        self.shortcuts.add("M", self.measure.click, "Messen", self.measure)
        self.stack.addWidget(self.view)
        self.active = None
        self.items = {}
        self.jobs = []
        self.reader = None
        self.external_paths = []
        self.preview = None
        self.external_timer = QTimer(self)
        self.external_timer.setSingleShot(True)
        self.external_timer.timeout.connect(self.flush_external)
        from facetdeck.live import LiveReload
        from facetdeck.updates import Updates

        self.updates = Updates(self, SETTINGS)
        self.live = LiveReload(self, SETTINGS)
        for key, fn, label in [
            ("Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex()), "Tab schließen"),
            ("Ctrl+Tab", self.next_tab, "Nächster Tab"),
            ("F5", self.reload, "Neu laden"),
            ("Ctrl+S", self.save, "Ansicht als PNG speichern"),
            ("Esc", self.escape, "Abbrechen / Vollbild verlassen"),
        ]:
            self.shortcuts.add(key, fn, label)
        for key, arrow, step, label in [
            ("Left", self.previous_file, -1, "Vorherige Datei im Ordner"),
            ("Right", self.next_file, 1, "Nächste Datei im Ordner"),
        ]:
            arrow.setAccessibleName(label)
            arrow.setObjectName("folderArrow")
            arrow.clicked.connect(lambda checked=False, s=step: self.folder.move(s))
            self.shortcuts.add(key, lambda s=step: self.folder.move(s), label, arrow)
        from facetdeck.tabactions import TabActions

        self.tab_actions = TabActions(self)
        self.shortcuts.add("Tab", self.toggle_focus, "Nur Modell anzeigen")
        self.shortcuts.add("Ctrl+Z", self.undo_change, "Rückgängig")
        QApplication.instance().focusChanged.connect(self.update_browse_keys)
        self.change_language(SETTINGS.value("language", "auto"), initial=True)

    def toggle_keep_view(self, checked):
        SETTINGS.setValue("keep_view", checked)
        self.shared_camera = None

    def notify(self, message, detail=""):
        import html

        text = html.escape(message)
        if detail:
            text += "<br>" + html.escape(detail[:180])
        QToolTip.showText(self.mapToGlobal(self.rect().center()), text, self)

    def toggle_focus(self):
        if not self.focus_mode and (not self.active or self.view.data is None):
            return
        self.cancel_pick()
        self.focus_mode = not self.focus_mode
        self.header.setVisible(not self.focus_mode)
        self.footer.setVisible(not self.focus_mode)
        self.tabs.setVisible(not self.focus_mode and bool(self.active))
        self.controls.setVisible(not self.focus_mode and self.view.data is not None)
        self.print_toggle()
        self.live.sync()
        self.view.setFocus()
        if self.focus_mode:
            self.notify(tr("Mit Esc die Bedienelemente einblenden"))

    def undo_change(self):
        if not self.panel.task and self.items.get(self.active, {}).get("history"):
            self.cancel_pick()
            self.panel.restore()

    def begin_pick(self, prompt, callback):
        if self.view.data is None or self.panel.task:
            return
        from facetdeck.measure import prepare_pick

        self.view.set_measuring(False)
        if self.view.section < 1:
            # A generated cut face is not a selectable source triangle.
            self.panel.cut(100)
        self.pick_action = (self.view.data, callback)
        self.view.picking_surface = True
        self.view.setCursor(Qt.CrossCursor)
        self.view.setFocus()
        self.prompt_label.setText(tr(prompt))
        self.prompt.show()
        self.controls.hide()
        self.measure.setEnabled(False)
        prepare_pick(self.view)

    def cancel_pick(self):
        if self.pick_action:
            self.pick_action = None
            self.view.picking_surface = False
            self.view.unsetCursor()
            self.prompt.hide()
            self.measure.setEnabled(True)
            self.controls.setVisible(not self.focus_mode and self.view.data is not None)

    def pick_surface(self, position):
        if not self.pick_action or self.pick_action[0] is not self.view.data:
            self.cancel_pick()
            return
        from facetdeck.measure import pick_face

        index = pick_face(self.view, position)
        if index is None:
            self.notify(tr("Bitte eine sichtbare Modellfläche anklicken."))
            return
        callback = self.pick_action[1]
        self.cancel_pick()
        callback(index)

    def update_browse_keys(self, *_):
        focus = QApplication.focusWidget()
        editing = isinstance(
            focus, (QAbstractItemView, QAbstractSlider, QAbstractSpinBox, QComboBox, QLineEdit)
        )
        for key in ("Left", "Right"):
            self.shortcuts.bindings[key][0].setEnabled(bool(self.folder.path) and not editing)
        for key in ("Tab", "Ctrl+Z"):
            self.shortcuts.bindings[key][0].setEnabled(bool(self.active) and not editing)

    def update_folder(self):
        folder = self.folder
        active = bool(folder.path)
        self.hint.setVisible(not active)
        self.keep_view.setVisible(active)
        for widget in (self.previous_file, self.next_file, self.folder_count):
            widget.setVisible(active and folder.position >= 0 and len(folder.files) > 1)
        self.folder_count.setText(
            f"{tr('Ordner')}   {folder.position + 1} / {len(folder.files)}"
        )
        self.folder_count.setToolTip(folder.directory or "")
        self.previous_file.setEnabled(folder.position > 0)
        self.next_file.setEnabled(0 <= folder.position < len(folder.files) - 1)
        self.update_browse_keys()

    def update_shortcuts(self):
        from facetdeck.tabs import Close

        self.shortcuts.refresh()
        for close in self.tabs.findChildren(Close):
            close.localize()

    def edit_shortcuts(self):
        if self.shortcuts.edit():
            self.update_shortcuts()

    def escape(self):
        if self.pick_action:
            self.cancel_pick()
        elif self.focus_mode:
            self.toggle_focus()
        elif self.measure.isChecked():
            self.view.set_measuring(False)
        elif self.isFullScreen():
            self.showNormal()

    def change_language(self, code, initial=False):
        if code not in i18n.LANGUAGES:
            code = "auto"
        self.language = code
        i18n.configure(QLocale.system().name().split("_")[0] if code == "auto" else code)
        if not initial:
            SETTINGS.setValue("language", code)
        i18n.retranslate(self)
        self.updates.retranslate()
        self.live.retranslate()
        self.update_shortcuts()
        self.update_folder()
        if not self.active:
            self.idle()
        elif "model" in self.items[self.active]:
            self.update_info()
            self.print_toggle()
        else:
            self.switch(self.tabs.currentIndex())

    def idle(self):
        if self.focus_mode:
            self.toggle_focus()
        self.live.sync()
        self.folder.set_path(None)
        self.shared_camera = None
        self.update_folder()
        self.stack.setCurrentWidget(self.welcome)
        self.controls.hide()
        self.info.setText(tr("Bereit"))
        self.info.setToolTip("")
        self.info.unsetCursor()
        self.tabs.hide()
        self.setWindowTitle("FacetDeck")

    def choose(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("Modelle öffnen"),
            SETTINGS.value("folder", ""),
            tr("3D-Modelle (") + PATTERNS,
        )
        self.open_paths(paths)

    def queue_external(self, paths):
        # Explorer can launch one process per selected file. Load the first one
        # immediately. Only the decision to group a burst needs a timer.
        if not paths:
            self.open("")
            return
        if not self.external_paths and not QApplication.activeModalWidget():
            if len(paths) > 1:
                self.open_paths(paths)
                return
            previous = self.active
            count = self.tabs.count()
            self.open(paths[0])
            self.preview = (previous, self.active, self.items[self.active])
            if self.tabs.count() > count:
                self.items[self.active]["pending_recent"] = True
        self.external_paths.extend(paths)
        self.external_timer.start(250)

    def flush_external(self):
        if QApplication.activeModalWidget():
            self.external_timer.start(250)
            return
        paths, self.external_paths = self.external_paths, []
        preview, self.preview = self.preview, None
        self.open_paths(paths, preview)

    def open_paths(self, paths, preview=None):
        paths = [str(p) for p in dict.fromkeys(Path(p).absolute() for p in paths if p)]
        if not paths:
            return
        mode = "tabs"
        if len(paths) > 1:
            from facetdeck.tabs import choose_layout

            self.open("")
            mode = choose_layout(self, len(paths))
        first = None
        pending = None
        if preview:
            previous, key, item = preview
            if self.items.get(key) is item:
                temporary = item.pop("pending_recent", False)
                busy = self.panel.task and self.panel.task.item is item
                if temporary and mode != "tabs" and not item.get("modified") and not busy:
                    first = item.get("model")
                    if self.reader and self.reader.path == key and first is None:
                        pending = self.reader
                    self.close_tab(self.tab_index(key), remember=False)
                elif temporary and "model" in item:
                    self.remember([key])
                if mode is None and previous in self.items:
                    self.tabs.setCurrentIndex(self.tab_index(previous))
        if mode == "tabs":
            # The preview tab can be closed or reused before the shell burst ends.
            if preview and len(paths) == 1:
                return
            remaining = paths[1:] if preview and self.items.get(key) is item else paths
            if len(remaining) == 1:
                self.open(remaining[0])
            elif remaining:
                # Create the tabs in selection order without rendering every intermediate tab.
                existing = {key.casefold(): key for key in self.items}
                for path in remaining:
                    if path.casefold() not in existing:
                        self.add_file_tab(path, {}, activate=False)
                        existing[path.casefold()] = path
                index = self.tab_index(existing[remaining[-1].casefold()])
                self.tabs.setCurrentIndex(index)
                if self.active != self.tabs.tabData(index):
                    self.switch(index)
                self.start_next()
        elif mode == "plate":
            from uuid import uuid4

            token = str(Path(paths[0]).with_name("FacetDeck-" + uuid4().hex + ".stl"))
            item = {
                "sources": paths,
                "title": tr("Druckbett") + ".stl",
                "initial_view": "samples",
            }
            if first is not None:
                item["first"] = first
            elif pending:
                # The worker may still be tessellating the first CAD file.
                pending.transfer_to = token
            self.add_file_tab(token, item)

    def tab_index(self, key):
        return next(i for i in range(self.tabs.count()) if self.tabs.tabData(i) == key)

    def remember(self, sources):
        recent = SETTINGS.value("recent", [], type=list)
        SETTINGS.setValue("recent", list(dict.fromkeys([*sources, *recent]))[:10])
        SETTINGS.setValue("folder", str(Path(sources[0]).parent))

    def history(self):
        m = QMenu(self)
        for path in SETTINGS.value("recent", [], type=list):
            m.addAction(path.replace("&", "&&"), lambda p=path: self.open(p))
        if m.isEmpty():
            m.addAction(tr("Keine Dateien")).setEnabled(False)
        m.exec(self.recent.mapToGlobal(self.recent.rect().bottomLeft()))
        m.deleteLater()

    def menu(self):
        m = QMenu(self)
        languages = m.addMenu(tr("Sprache") + (" / Language" if i18n.language != "en" else ""))
        for code, name in {"auto": tr("Systemsprache"), **i18n.LANGUAGES}.items():
            action = languages.addAction(name)
            action.setCheckable(True)
            action.setChecked(self.language == code)
            action.triggered.connect(lambda checked=False, c=code: self.change_language(c))
        m.addAction(tr("Tastenkürzel"), self.edit_shortcuts)
        auto = m.addAction(tr("Automatisch neu laden"))
        auto.setCheckable(True)
        auto.setChecked(self.live.automatic)
        auto.toggled.connect(lambda checked: setattr(self.live, "automatic", checked))
        if self.active and "model" in self.items[self.active]:
            m.addAction(
                tr("Modelle vergleichen") + " …", lambda: self.compare_file(self.active)
            )
            m.addAction(
                tr("Nur Modell anzeigen") + "\t" + self.shortcuts.text("Tab"), self.toggle_focus
            )
        m.addAction(tr("Standard-Apps …"), self.defaults)
        m.addSeparator()
        m.addAction(f"FacetDeck v{__version__}").setEnabled(False)
        self.updates.add_menu(m)
        m.addSeparator()
        for key, label, callback in [
            ("F5", "Neu laden", self.reload),
            ("Ctrl+S", "Ansicht als PNG speichern", self.save),
            ("F11", "Vollbild", self.fullscreen),
            ("Ctrl+W", "Tab schließen", lambda: self.close_tab(self.tabs.currentIndex())),
        ]:
            m.addAction((tr(label) + "\t" + self.shortcuts.text(key)).rstrip(), callback)
        m.exec(self.more.mapToGlobal(self.more.rect().bottomRight()))
        m.deleteLater()

    def defaults(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        url = "ms-settings:defaultapps"
        if sys.platform == "win32":
            import winreg

            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER, r"Software\RegisteredApplications"
                ) as apps:
                    if winreg.QueryValueEx(apps, "FacetDeck")[0]:
                        url += "?registeredAppUser=FacetDeck"
            except OSError:
                pass
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.warning(
                self, "FacetDeck", tr("Windows-Einstellungen konnten nicht geöffnet werden.")
            )

    def fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def dragEnterEvent(self, e):
        if any(
            u.isLocalFile() and Path(u.toLocalFile()).suffix.lower()[1:] in TYPES
            for u in e.mimeData().urls()
        ):
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [
            u.toLocalFile()
            for u in e.mimeData().urls()
            if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower()[1:] in TYPES
        ]
        if paths:
            e.setDropAction(Qt.CopyAction)
            e.accept()
            self.open_paths(paths)

    def open(self, path):
        # Closing during a read hides the window until the worker stops.
        # An Explorer request during that interval must cancel the deferred close.
        if self.isMinimized() or not self.isVisible():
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
        self.add_file_tab(path, {})

    def add_file_tab(self, path, item, activate=True):
        item["used"] = time.monotonic()
        self.items[path] = item
        self.tabs.setVisible(not self.focus_mode)
        self.tabs.blockSignals(True)
        i = self.tabs.addTab(item.get("title", Path(path).name).replace("&", "&&"))
        self.tabs.setTabData(i, path)
        self.tabs.setTabToolTip(i, "\n".join(item.get("sources", [path])))
        if activate:
            self.tabs.setCurrentIndex(i)
        self.tabs.blockSignals(False)
        if activate:
            self.switch(i)
        else:
            self.jobs.append(path)
            self.tabs.set_load_state(path, "waiting")

    def forget_tab(self, path):
        self.tabs.set_load_state(path, None)
        if path in self.jobs:
            self.jobs.remove(path)
        del self.items[path]

    def browse_to(self, target):
        if not self.folder.path:
            return
        path = self.active
        item = self.items[path]
        if (
            item.get("modified")
            or self.tab_actions.pinned(path)
            or item.get("history")
            or (self.panel.task and self.panel.task.item is item)
            or any(p.casefold() == target.casefold() for p in self.items)
        ):
            self.open(target)
            return
        if item.get("stamp") and "model" in item and path.lower().endswith(".stl"):
            self.folder.store(path, (item["stamp"], (item["model"], item["groups"])))
        i = self.tabs.currentIndex()
        self.forget_tab(path)
        self.items[target] = {}
        self.tabs.setTabData(i, target)
        self.tabs.setTabText(i, Path(target).name.replace("&", "&&"))
        self.tabs.setTabToolTip(i, target)
        self.switch(i)

    def close_tab(self, i, remember=True):
        if i >= 0:
            path = self.tabs.tabData(i)
            if self.tab_actions.pinned(path):
                return
            if self.panel.task and self.panel.task.item is self.items[path]:
                return
            if not self.discard(path):
                return
            if self.reader and self.reader.path == path and self.reader.sources:
                self.reader.requestInterruption()
            if remember:
                self.tab_actions.closed(path, self.items[path])
            self.forget_tab(path)
            self.tabs.removeTab(i)

    def next_tab(self):
        if self.tabs.count():
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + 1) % self.tabs.count())

    def print_toggle(self):
        self.view.part_ranges = None
        if self.focus_mode:
            self.panel.hide()
            self.view.update()
            return
        if self.print_mode.isChecked() and self.view and self.view.data is not None:
            self.panel.refresh()
        else:
            self.panel.hide()
            if self.view:
                self.view.issues = None
                self.view.heat = False
                self.view.section = 1.0
                self.view.update()

    def discard(self, path):
        return (
            not self.items[path].get("modified")
            or QMessageBox.question(
                self,
                tr("Vorschau verwerfen"),
                self.items[path].get("title", Path(path).name)
                + tr(" enthält Änderungen. Vorschau verwerfen?"),
            )
            == QMessageBox.Yes
        )

    def reload(self):
        if self.active and "model" in self.items[self.active]:
            self.reload_revision()
            return
        if (
            self.active
            and not self.items[self.active].get("virtual")
            and not (self.panel.task and self.panel.task.item is self.items[self.active])
            and self.active not in self.jobs
            and not (self.reader and self.reader.item is self.items[self.active])
            and self.discard(self.active)
        ):
            item = self.items[self.active]
            self.items[self.active] = {
                k: item[k] for k in ("sources", "title", "initial_view") if k in item
            }
            if self.folder.path:
                self.folder.cache.pop(self.active, None)
                self.folder.rescan()
            self.switch(self.tabs.currentIndex())

    def switch(self, i):
        self.cancel_pick()
        self.view.set_measuring(False)
        if self.view.data is not None:
            pose = (QQuaternion(self.view.rot), self.view.zoom, QPointF(self.view.pan))
            if self.active in self.items:
                self.items[self.active]["camera"] = (*pose, self.view.wire)
            if self.keep_view.isChecked() and self.folder.path:
                self.shared_camera = pose
        self.active = self.tabs.tabData(i) if i >= 0 else None
        self.controls.hide()
        self.panel.hide()
        self.stack.setCurrentIndex(0)
        if self.view:
            self.view.data = None
            self.view.issues = None
            self.view.face_colors = None
        if not self.active:
            self.idle()
            return
        path = self.active
        item = self.items[path]
        self.folder.set_path(None if item.get("virtual") or item.get("sources") else path)
        self.live.sync()
        if self.folder.path and self.shared_camera:
            item["camera"] = (*self.shared_camera, item.get("mode") == "wire")
        self.setWindowTitle(item.get("title", Path(path).name) + "  ·  FacetDeck")
        item["used"] = time.monotonic()
        if "model" in item:
            self.display()
        elif "error" in item:
            self.message.setText(
                tr("Modell konnte nicht geöffnet werden\n\n")
                + tr(item["error"])[:350]
                + "\n\n"
                + (tr("Neu laden") + "    " + self.shortcuts.text("F5")).rstrip()
            )
            self.info.setText(tr("Ladefehler"))
        else:
            self.message.setText(
                item.get("title", Path(path).name) + tr("\n\nModell wird geladen …")
            )
            self.info.setText(tr("Lädt …"))
            if path not in self.jobs and not (self.reader and self.reader.item is item):
                self.jobs.append(path)
                self.tabs.set_load_state(path, "waiting")
            self.start_next()

    def start_next(self):
        if self.reader:
            return
        if self.revision:
            self.start_revision()
            return
        if not self.jobs:
            return
        # Never run multiple CAD importers. Reconsider priority after every read.
        index = self.jobs.index(self.active) if self.active in self.jobs else 0
        path = self.jobs.pop(index)
        item = self.items[path]
        self.tabs.set_load_state(path, "loading")
        self.reader = Reader(
            path, item, self.panel.bedsize.copy(), self.folder.cache.pop(path, None)
        )
        self.reader.done.connect(self.loaded)
        self.reader.finished.connect(self.finished)
        self.reader.start()

    def finished(self):
        reader = self.reader
        reader.deleteLater()
        self.reader = None
        if self.revision and self.revision.reader is reader:
            self.finish_revision(reader)
        if not self.isVisible():
            # A hidden window cannot emit lastWindowClosed a second time.
            QApplication.instance().quit()
            return
        if reader.cancelled and self.items.get(reader.path) is reader.item:
            # Explorer reopened the window during a cancelled plate import.
            self.jobs.append(reader.path)
            self.tabs.set_load_state(reader.path, "waiting")
        self.start_next()
        if not self.reader:
            self.folder.schedule()

    def loaded(self, path, model, err):
        if self.revision and self.reader is self.revision.reader and self.reader:
            self.revision.result = model
            self.revision.error = err
            return
        if self.reader and self.reader.transfer_to in self.items and not err:
            self.items[self.reader.transfer_to]["first"] = model[0]
        if path not in self.items or (self.reader and self.reader.item is not self.items[path]):
            return
        self.tabs.set_load_state(path, "error" if err else None)
        if err:
            self.items[path]["error"] = err
        else:
            mesh, groups = model
            self.items[path].update(model=mesh, groups=groups)
            if self.reader:
                self.items[path]["stamp"] = self.reader.stamp
            if len(groups) > 1:
                self.items[path]["source_model"] = mesh
            if not self.items[path].get("pending_recent"):
                sources = self.items[path].get("sources", [path])
                if path != self.active and self.active in self.items:
                    current = self.items[self.active]
                    if (
                        "model" in current
                        and not current.get("virtual")
                        and not current.get("pending_recent")
                    ):
                        sources = [*current.get("sources", [self.active]), *sources]
                self.remember(sources)
            # Only the active tab needs GPU storage. Evict old CPU meshes over budget.
            from facetdeck.budgets import cpu_budget

            budget = cpu_budget()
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
                        (total > budget or cost > 512 * 1024**2)
                        and key != self.active
                        and not item.get("modified")
                        and (not self.panel.task or self.panel.task.item is not item)
                    ):
                        for field in (
                            "model",
                            "stats",
                            "source_model",
                            "groups",
                            "face_colors",
                            "assembly",
                        ):
                            item.pop(field, None)
                        total -= cost
            self.folder.trim(budget - total)
            self.panel.merge.setVisible(sum("model" in v for v in self.items.values()) > 1)
        if path == self.active:
            self.switch(self.tabs.currentIndex())

    def display(self):
        item = self.items[self.active]
        data, _size, _ext = item["model"]
        if self.view.data is not data:
            self.cancel_pick()
            self.view.set_measuring(False)
        self.view.data = data
        # A new plate has one uniform material. Only upload per-face colors
        # after parts have been individually edited.
        self.view.face_colors = item.get("face_colors")
        self.view.layer_height = item.get("height", 0.2) if item.get("mode") == "layers" else 0
        self.view.tint = item.get("tint", (0.82, 0.83, 0.86))
        self.view.gloss = item.get("gloss", 0.35)
        self.view.filament = item.get("filament", "PLA")
        self.view.model_span = float(_size.max())
        self.view.section = item.get("section", 100) / 100
        self.view.angle = item.get("angle", 45)
        self.view.floor = -float(_size[2] / _size.max()) / 2
        self.view.pending = True
        self.controls.setVisible(not self.focus_mode and not self.pick_action)
        self.print_toggle()
        self.stack.setCurrentWidget(self.view)
        if "camera" in item:
            self.view.rot, self.view.zoom, pan, self.view.wire = item["camera"]
            self.view.pan = QPointF(pan)
        else:
            self.view.wire = False
            self.view.home(item.get("initial_view", "Iso"))
        self.select_mode(item.get("mode", "solid"))
        self.view.update()
        self.update_info()
        self.live.sync()

    def update_info(self):
        data, size, ext = self.items[self.active]["model"]
        unit = "mm" if ext in ("step", "stp", "igs", "iges") else tr("Modelleinheiten")
        dims = " × ".join(number(n, ".5g") for n in size)
        self.info.setToolTip(tr("Abmessungen kopieren"))
        self.info.setCursor(Qt.PointingHandCursor)
        self.info.setText(
            f"{ext.upper()}    ·    {len(data):_} {tr('Dreiecke')}    ·    {dims} {unit}".replace(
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
        self.select_mode("solid")

    def toggle(self):
        self.select_mode("wire" if self.wire.isChecked() else "solid")

    def select_mode(self, mode):
        self.shaded.setChecked(mode == "solid")
        self.wire.setChecked(mode == "wire")
        self.layers.setChecked(mode == "layers")
        if self.active and self.view and self.view.data is not None:
            self.items[self.active]["mode"] = mode
            self.view.wire = mode == "wire"
            if mode == "layers" and not self.panel.height_input.isVisible():
                self.print_mode.setChecked(True)
                self.print_toggle()
                self.panel.page(0)
            self.panel.layer_controls()
            self.view.update()

    def split_parts(self):
        self.panel.launch("split")

    def apply_parts(self, item=None):
        self.cancel_pick()
        from facetdeck.assembly import compose

        if item is None:
            item = self.items[self.active]
        state = item["assembly"]
        model, tints = compose(
            item["source_model"],
            item["groups"],
            state["visible"],
            state["offsets"],
            state["colors"],
        )
        item["model"] = model
        item["face_colors"] = tints
        item.pop("stats", None)
        if any(any(offset) for offset in state["offsets"]) or not all(state["visible"]):
            item["modified"] = True
        if self.items.get(self.active) is item:
            self.view.face_colors = tints
            self.view.data = model[0]
            self.view.model_span = float(model[1].max())
            self.view.floor = -float(model[1][2] / model[1].max()) / 2
            self.view.pending = True
            self.view.fit()
            self.print_toggle()
            self.update_info()
            self.view.update()

    def combine_tabs(self):
        from facetdeck.packing import combine

        loaded = [
            (name, entry["model"]) for name, entry in self.items.items() if "model" in entry
        ]
        if len(loaded) < 2:
            return
        try:
            model, groups = combine(
                [m for _, m in loaded], [Path(name).stem for name, _ in loaded]
            )
        except ValueError as exc:
            QMessageBox.warning(self, "FacetDeck", tr(str(exc)))
            return
        self.add_plate(model, groups, tr("Druckbett"), self.active, 1)

    def add_plate(self, model, groups, title, source, page, initial_view="Iso"):
        from uuid import uuid4

        token = str(Path(source).parent / ("FacetDeck-" + uuid4().hex + ".stl"))
        self.items[token] = {
            "model": model,
            "source_model": model,
            "groups": groups,
            "virtual": True,
            "title": title + ".stl",
            "initial_view": initial_view,
            "used": time.monotonic(),
            "modified": True,
        }
        self.tabs.blockSignals(True)
        i = self.tabs.addTab((title + ".stl").replace("&", "&&"))
        self.tabs.setTabData(i, token)
        if source != self.active:
            self.tabs.blockSignals(False)
            return
        self.tabs.setCurrentIndex(i)
        self.tabs.blockSignals(False)
        self.switch(i)
        self.print_mode.setChecked(True)
        self.print_toggle()
        self.panel.page(page)

    def zoom(self, factor):
        if self.view:
            self.view.magnify(factor)

    def is_open_source(self, dest):
        target = Path(dest).resolve()
        exists = target.is_file()
        for key, item in self.items.items():
            for path in item.get("sources", [key]):
                source = Path(path).resolve()
                if target == source or (
                    exists and source.is_file() and target.samefile(source)
                ):
                    return True
        return False

    def save(self):
        if self.view and self.view.data is not None:
            dest, _ = QFileDialog.getSaveFileName(
                self,
                tr("Ansicht speichern"),
                str(Path(self.active).with_suffix(".png")),
                "PNG (*.png)",
            )
            if dest and self.is_open_source(dest):
                QMessageBox.warning(self, "Export", tr("Bitte einen neuen Dateinamen wählen."))
                return
            if dest and not self.view.grabFramebuffer().save(dest, "PNG"):
                QMessageBox.warning(
                    self, "FacetDeck", tr("PNG konnte nicht gespeichert werden.")
                )

    def closeEvent(self, event):
        if self.panel.task:
            event.ignore()
            return
        if self.isVisible() and any(not self.discard(p) for p in self.items):
            event.ignore()
            return
        if self.reader:
            if self.reader.sources:
                self.reader.requestInterruption()
            self.hide()
            event.ignore()


def forward_paths(paths):
    # Retain the single-path line protocol. Windows filenames cannot contain NUL.
    client = QLocalSocket()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        client.connectToServer(NAME)
        if client.waitForConnected(150):
            client.write(("\0".join(paths) + "\n").encode())
            client.flush()
            return bool(
                (client.bytesAvailable() or client.waitForReadyRead(10000))
                and bytes(client.readAll()).startswith(b"OK")
            )
        # A concurrent launch can hold the lock before the server starts listening.
        client.abort()
        time.sleep(0.03)
    return False


def main():
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setStencilBufferSize(8)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication(sys.argv[:1])
    app.setApplicationVersion(__version__)
    sys.excepthook = error
    paths = [str(Path(p).absolute()) for p in sys.argv[1:] if p]
    lock = QLockFile(
        QStandardPaths.writableLocation(QStandardPaths.TempLocation) + "/" + NAME + ".lock"
    )
    primary = lock.tryLock(0)
    if not primary:
        if forward_paths(paths):
            return
        # The owner may have closed while we were connecting. Never create an
        # independent window just because another instance is still starting.
        if not lock.tryLock(500):
            QMessageBox.warning(
                None, "FacetDeck", tr("FacetDeck antwortet nicht. Bitte versuche es erneut.")
            )
            return
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)
    if not server.listen(NAME):
        raise RuntimeError(server.errorString())
    win = Window()

    def accept():
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()

            def receive(peer=socket):
                if peer.canReadLine():
                    line = bytes(peer.readLine()).decode().rstrip("\r\n")
                    peer.write(b"OK")
                    peer.disconnectFromServer()
                    win.queue_external(line.split("\0") if line else [])

            socket.disconnected.connect(socket.deleteLater)
            socket.readyRead.connect(receive)
            receive()

    server.newConnection.connect(accept)
    win.show()
    QTimer.singleShot(0, lambda: win.queue_external(paths))
    QTimer.singleShot(3000, win.updates.start)
    app.exec()
    # A worker may still be emitting its last result. Keep its signal owner alive.
    win.folder.pool.clear()
    win.folder.pool.waitForDone()


if __name__ == "__main__":
    main()
