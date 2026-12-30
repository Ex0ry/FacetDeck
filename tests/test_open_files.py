"""Exercise multi-file choices with generated meshes and isolated settings."""

import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
import trimesh
from PySide6.QtCore import QMimeData, QPointF, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDropEvent, QSurfaceFormat
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from facetdeck import viewer


def main():
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        viewer.SETTINGS = QSettings(str(folder / "test.ini"), QSettings.IniFormat)
        viewer.SETTINGS.setValue("language", "de")
        win = viewer.Window()
        win.show()
        base, left, right = [
            str(folder / name) for name in ("Other.stl", "Teil Ä.stl", "Teil B.stl")
        ]
        trimesh.creation.box(extents=[10, 10, 10]).export(base)
        trimesh.creation.box(extents=[20, 12, 8]).export(left)
        trimesh.creation.cylinder(radius=8, height=20, sections=64).export(right)
        originals = [Path(p).read_bytes() for p in (left, right)]

        def wait():
            end = time.monotonic() + 20
            while win.reader or win.external_timer.isActive():
                QTest.qWait(10)
                assert time.monotonic() < end
            app.processEvents()

        def capture(widget, name):
            if dest := os.environ.get("FACETDECK_TEST_IMAGES"):
                assert widget.grab().save(str(Path(dest) / (name + ".png")))

        def drop(*paths):
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
            event = QDropEvent(
                QPointF(90, 90), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier
            )
            win.dropEvent(event)
            assert event.isAccepted()

        # Use the actual modal dialog. Capture failures outside Qt's event loop.
        clicked = []

        def choose(text):
            def select():
                dialog = app.activeModalWidget()
                if dialog is None:
                    return
                capture(dialog, "open-" + win.language)
                if "2" in dialog.findChild(QLabel).text():
                    for button in dialog.findChildren(QPushButton):
                        if button.text() == text:
                            clicked.append(text)
                            button.click()
                            return
                dialog.reject()

            QTimer.singleShot(60, select)

        with patch("facetdeck.tabs.choose_layout", side_effect=AssertionError):
            drop(base, base, str(folder / "notes.txt"))
            wait()
        assert win.active == base
        original_model = win.items[base]["model"]
        choose("Abbrechen")
        drop(left, right)
        assert clicked.pop() == "Abbrechen" and win.active == base and len(win.items) == 1
        choose("Alle auf einer neuen Platte")
        drop(left, right, left, str(folder / "notes.txt"))
        wait()
        assert clicked.pop() == "Alle auf einer neuen Platte"
        plate = win.active
        item = win.items[plate]
        assert item["sources"] == [left, right] and win.tabs.count() == 2
        assert win.items[base]["model"] is original_model
        assert [g[0] for g in item["groups"]] == ["Teil Ä", "Teil B"]
        np.testing.assert_allclose(item["model"][1], [39, 16, 20], atol=1e-5)
        assert viewer.SETTINGS.value("recent", type=list) == [left, right, base]
        assert not win.view.grabFramebuffer().isNull()
        capture(win, "plate")
        with (
            patch.object(viewer.QFileDialog, "getSaveFileName", return_value=(left, "")),
            patch.object(viewer.QMessageBox, "warning") as warn,
        ):
            win.panel.save()
            warn.assert_called_once()
            assert win.panel.task is None
        win.reload()
        wait()
        assert win.items[plate]["sources"] == [left, right] and "model" in win.items[plate]
        win.change_language("en")
        choose("One tab per file")
        with patch.object(
            viewer.QFileDialog, "getOpenFileNames", return_value=([left, right], "")
        ):
            win.choose()
        wait()
        assert clicked.pop() == "One tab per file"
        assert win.tabs.count() == 4 and win.active == right
        assert all("model" in win.items[p] for p in (left, right, plate, base))
        capture(win, "tabs")
        win.close_tab(3)
        win.close_tab(2)
        win.close_tab(1)
        assert win.active == base

        # A shell burst loads the first file immediately. Cancelling restores the old tab.
        with patch("facetdeck.tabs.choose_layout", return_value=None) as prompt:
            win.queue_external([left])
            assert win.reader and win.active == left
            win.queue_external([right])
            wait()
            prompt.assert_called_once_with(win, 2)
            assert win.active == base and win.tabs.count() == 1
        with patch("facetdeck.tabs.choose_layout", return_value="plate") as prompt:
            win.queue_external([left])
            win.queue_external([right])
            wait()
            prompt.assert_called_once_with(win, 2)
            assert win.tabs.count() == 2 and win.items[win.active]["sources"] == [left, right]
            assert win.items[win.active]["model"][0].shape[0] > 12
        with patch("facetdeck.tabs.choose_layout", return_value="plate"):
            missing = str(folder / "missing.stl")
            win.open_paths([left, missing])
            wait()
            assert "missing.stl" in win.message.text() and "model" not in win.items[win.active]
            Path(missing).write_bytes(originals[1])
            win.reload()
            wait()
            assert len(win.items[win.active]["groups"]) == 2
        assert [Path(p).read_bytes() for p in (left, right)] == originals
        win.close()
        app.processEvents()
    print("File picker, drop, shared plate, tabs, cancellation, reload and shell burst passed.")


if __name__ == "__main__":
    main()
