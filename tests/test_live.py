"""Exercise real file-system notifications with disposable local sources and settings."""

import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QElapsedTimer, QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

from facetdeck.browse import file_stamp
from facetdeck.live import LiveReload


def wait(condition):
    timer = QElapsedTimer()
    timer.start()
    while not condition():
        assert timer.elapsed() < 3500, "Watch notification timed out"
        QTest.qWait(20)


class Host(QWidget):
    def __init__(self, path, settings):
        super().__init__()
        layout = QVBoxLayout(self)
        self.edit = QLineEdit()
        layout.addWidget(self.edit)
        self.resize(850, 150)
        self.active = str(path)
        self.items = {self.active: {"model": object(), "stamp": file_stamp(path)}}
        self.panel = SimpleNamespace(task=None)
        self.view = SimpleNamespace(picking_surface=False)
        self.jobs = []
        self.reader = self.revision = None
        self.calls = []
        self.live = LiveReload(self, settings)
        self.live.sync()

    def reload_revision(self, compare):
        self.calls.append((self.active, compare))


def main():
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sample.stl"
        path.write_bytes(b"first")
        settings = QSettings(str(path.with_suffix(".ini")), QSettings.IniFormat)
        window = Host(path, settings)
        window.show()
        window.edit.setFocus()
        app.processEvents()
        live = window.live
        assert not live.automatic and live.banner.isHidden()
        path.write_bytes(b"part")
        QTest.qWait(130)
        path.write_bytes(b"completed write")
        QTest.qWait(210)
        assert live.banner.isHidden()
        wait(live.banner.isVisible)
        assert window.edit.hasFocus()
        live.ignore.click()
        live.sync()
        assert live.banner.isHidden()
        replacement = path.with_suffix(".tmp")
        replacement.write_bytes(b"new")
        replacement.replace(path)
        wait(live.banner.isVisible)
        live.compare.click()
        assert window.calls == [(str(path), True)]
        live.finished(True)
        wait(live.banner.isVisible)
        live.automatic = True
        assert len(window.calls) == 1 and live.banner.isVisible()
        live.automatic = False
        window.focus_mode = True
        live.sync()
        assert live.banner.isHidden() and not live.settle.isActive()
        window.focus_mode = False
        live.sync()
        assert live.banner.isVisible()
        live.ignore.click()
        path.unlink()
        QTest.qWait(400)
        assert live.banner.isHidden()
        path.write_bytes(b"recreated file")
        wait(live.banner.isVisible)
        live.reload.click()
        assert window.calls.pop() == (str(path), False)
        live.finished(False)
        wait(live.banner.isVisible)
        live.automatic = True
        item = window.items[str(path)]
        item["history"] = [object()]
        path.write_bytes(b"preview protected")
        wait(lambda: live.pending == file_stamp(path) and live.banner.isVisible())
        assert len(window.calls) == 1
        item["history"].clear()
        item["modified"] = True
        live.sync()
        assert live.banner.isVisible()
        item["modified"] = False
        window.view.picking_surface = True
        live.sync()
        QTest.qWait(470)
        assert len(window.calls) == 1
        window.view.picking_surface = False
        window.reader = object()
        QTest.qWait(450)
        assert len(window.calls) == 1
        window.reader = None
        wait(lambda: len(window.calls) == 2)
        assert window.calls[-1] == (str(path), False)
        live.finished(False)
        wait(live.banner.isVisible)
        assert len(window.calls) == 2
        path.write_bytes(b"final")
        wait(lambda: len(window.calls) == 3)
        other = path.with_name("other.stl")
        other.write_bytes(b"second tab")
        window.active = str(other)
        window.items[window.active] = {"model": object(), "stamp": file_stamp(other)}
        live.sync()
        other.write_bytes(b"changed while reading")
        wait(lambda: live.pending == file_stamp(other))
        item["stamp"] = file_stamp(path)
        live.finished(True)
        wait(lambda: len(window.calls) == 4)
        assert window.calls[-1] == (str(other), False)
        window.items[window.active]["stamp"] = file_stamp(other)
        live.finished(True)
        window.active = None
        live.sync()
        assert not live.watcher.files() and not live.watcher.directories()
        assert not live.settle.isActive() and live.banner.isHidden()
        assert Host(path, settings).live.automatic
        window.close()
    print("Live reload, replacement, focus, history, idle and failure checks passed.")


if __name__ == "__main__":
    main()
