"""Watch the active local source and offer stable revisions on the GUI thread."""

from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QCheckBox, QHBoxLayout, QLabel, QPushButton, QWidget

from facetdeck.browse import _local, file_stamp
from facetdeck.i18n import tr


class LiveReload(QObject):
    def __init__(self, owner, settings):
        super().__init__(owner)
        self.owner = owner
        self.settings = settings
        self.path = None
        self.item = None
        self.pending = None
        self.request = None
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self._event)
        self.watcher.directoryChanged.connect(self._event)
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self._ready)

        self.banner = QWidget(owner)
        self.banner.setObjectName("liveNotice")
        self.banner.setAttribute(Qt.WA_StyledBackground)
        self.banner.setStyleSheet("""
            QWidget#liveNotice {background:#203031;border-bottom:1px solid #375455;}
            QWidget#liveNotice QLabel {background:transparent;color:#a6eee0;font-weight:600;}
            QWidget#liveNotice QCheckBox {background:transparent;color:#d4dfdf;}
            QWidget#liveNotice QPushButton {padding:6px 10px;}
            QWidget#liveNotice QPushButton:disabled {color:#849295;}
        """)
        row = QHBoxLayout(self.banner)
        row.setContentsMargins(18, 6, 14, 6)
        row.setSpacing(8)
        self.label = QLabel()
        self.label.setWordWrap(True)
        row.addWidget(self.label, 1)
        self.checkbox = QCheckBox()
        self.checkbox.setChecked(settings.value("live/automatic", False, type=bool))
        self.checkbox.toggled.connect(self._save)
        row.addWidget(self.checkbox)
        self.reload = QPushButton()
        self.reload.setObjectName("open")
        self.reload.clicked.connect(self._start)
        self.compare = QPushButton()
        self.compare.clicked.connect(lambda: self._start(True))
        self.ignore = QPushButton()
        self.ignore.clicked.connect(self._ignore)
        for button in (self.reload, self.compare, self.ignore):
            button.setCursor(Qt.PointingHandCursor)
            row.addWidget(button)
        self.retranslate()
        self.banner.hide()
        owner.layout().insertWidget(1, self.banner)

    def retranslate(self):
        self.label.setText(tr("Datei wurde geändert"))
        self.checkbox.setText(tr("Automatisch neu laden"))
        self.reload.setText(tr("Neu laden"))
        self.compare.setText(tr("Vergleichen"))
        self.ignore.setText(tr("Ignorieren"))

    @property
    def automatic(self):
        return self.checkbox.isChecked()

    @automatic.setter
    def automatic(self, enabled):
        self.checkbox.setChecked(enabled)

    def _save(self, enabled):
        self.settings.setValue("live/automatic", enabled)
        if enabled and self.pending and not self.settle.isActive():
            self._ready()

    def sync(self):
        path = self.owner.active
        item = self.owner.items.get(path)
        if (
            not item
            or not item.get("stamp")
            or "model" not in item
            or item.get("virtual")
            or item.get("sources")
        ):
            path = item = None
        if path != self.path or item is not self.item:
            self._clear()
            old = self.watcher.files() + self.watcher.directories()
            if old:
                self.watcher.removePaths(old)
            self.path, self.item = path, item
            if path and _local(path):
                # The directory survives a rename, deletion or atomic replacement.
                self.watcher.addPath(str(Path(path).parent))
                self._event()
        elif self.pending and not self.settle.isActive():
            self._ready()

    def _clear(self):
        self.settle.stop()
        self.pending = None
        self.banner.hide()

    def _stamp(self):
        if self.path:
            try:
                return file_stamp(self.path)
            except OSError:
                pass
        return None

    def _event(self):
        stamp = self._stamp()
        if stamp and self.path not in self.watcher.files():
            self.watcher.addPath(self.path)
        if (
            not stamp
            or not stamp[0]
            or stamp in (self.item["stamp"], self.item.get("live_ignored"))
        ):
            self._clear()
        elif stamp != self.pending:
            self._clear()
            self.pending = stamp
            self.settle.start(300)

    def _busy(self):
        owner = self.owner
        return (
            owner.reader
            or owner.jobs
            or owner.revision
            or owner.panel.task
            or owner.view.picking_surface
            or QApplication.activeModalWidget()
            or QApplication.activePopupWidget()
            or QWidget.mouseGrabber()
        )

    def _ready(self):
        if self.pending is None or self.pending != self._stamp():
            self._event()
            return
        owner = self.owner
        if (
            self.request
            or getattr(owner, "focus_mode", False)
            or owner.active != self.path
            or owner.items.get(self.path) is not self.item
        ):
            self.banner.hide()
            return
        if self._busy():
            self.banner.hide()
            self.settle.start(350)
            return
        if (
            self.automatic
            and not self.item.get("modified")
            and not self.item.get("history")
            and not self.item.get("older")
            and self.item.get("live_manual") != self.pending
        ):
            self._start()
        else:
            self.banner.show()

    def _start(self, compare=False):
        if not self.pending or self.request:
            return
        if self.owner.items.get(self.owner.active) is not self.item or self._busy():
            self.sync()
            return
        if self._stamp() != self.pending:
            self._event()
            return
        self.request = self.item, self.pending, compare
        self.banner.hide()
        if self.owner.reload_revision(compare=compare) is False:
            self.finished(False)

    def _ignore(self):
        self.item["live_ignored"] = self.pending
        self._clear()

    def finished(self, success):
        if self.request:
            item, stamp, compare = self.request
            self.request = None
            if not success or compare:
                item["live_manual"] = stamp
            self._clear()
            self.sync()
            if self.path and self.watcher.directories():
                self._event()
