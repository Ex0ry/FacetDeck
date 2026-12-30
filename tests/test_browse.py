"""Render generated revisions and exercise scheduling with isolated settings."""

import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import trimesh
from PySide6.QtCore import QPointF, QSettings, Qt
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QSlider

from facetdeck import models, viewer


def wait_for(predicate):
    timeout = time.monotonic() + 15
    while not predicate():
        QTest.qWait(10)
        assert time.monotonic() < timeout, "Timed out waiting for the viewer"
    QApplication.processEvents()


def main():
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "Models"
        folder.mkdir()
        (folder / "Skip.stl").mkdir()
        (folder / "notes.txt").touch()
        paths = [str(folder / f"Teil {i}.stl") for i in (1, 2, 10, 11, 12)]
        for i, path in enumerate(paths):
            trimesh.creation.annulus(r_min=8, r_max=16 + i, height=10, sections=64).export(path)
        viewer.SETTINGS = QSettings(str(Path(tmp) / "viewer.ini"), QSettings.IniFormat)
        viewer.SETTINGS.setValue("language", "de")
        win = viewer.Window()
        win.show()
        win.activateWindow()
        assert QTest.qWaitForWindowActive(win)

        def settle():
            wait_for(lambda: not win.reader and not win.jobs and not win.folder.scanning)

        def capture(name):
            if dest := os.environ.get("FACETDECK_TEST_IMAGES"):
                assert win.grab().save(str(Path(dest) / (name + ".png")))

        def pose():
            return win.view.rot, win.view.zoom, QPointF(win.view.pan)

        # The main thread has not processed any completions when we change tabs.
        with (
            patch("facetdeck.tabs.choose_layout", return_value="tabs"),
            patch.object(models, "load_parts", wraps=models.load_parts) as read,
        ):
            win.open_paths(paths[:4])
            assert win.reader.path == paths[3] and win.active == paths[3]
            assert win.tabs._load_states[paths[3]] == "loading"
            assert win.tabs._load_states[paths[1]] == "waiting"
            win.tabs.setCurrentIndex(2)
            win.close_tab(1)
            settle()
            assert [str(call.args[0]) for call in read.call_args_list] == [
                paths[i] for i in (3, 2, 0)
            ]
            assert win.active == paths[2] and not win.tabs._load_states
            assert not win.panel.merge.isHidden()
            assert viewer.SETTINGS.value("recent", type=list)[0] == win.active
        assert win.folder.files == paths
        assert win.folder_count.text() == "Ordner   3 / 5"
        win.orient("Rechts")
        win.zoom(1.13)
        win.view.pan += QPointF(20, -12)
        original = pose()
        win.keep_view.click()
        win.wire.click()
        win.tabs.setCurrentIndex(0)
        assert pose() == original and not win.view.wire
        win.shaded.click()
        assert not win.previous_file.isEnabled()
        win.folder.move(-1)
        assert win.active == paths[0]
        wait_for(lambda: paths[1] in win.folder.cache)
        assert viewer.SETTINGS.value("recent", type=list)[0] != paths[1]
        with patch.object(models, "load_parts", side_effect=AssertionError):
            win.activateWindow()
            assert QTest.qWaitForWindowActive(win)
            win.view.setFocus()
            QTest.keyClick(win.view, Qt.Key_Right)
            settle()
            assert win.active == paths[1] and "model" in win.items[paths[1]], (
                win.active,
                win.items[win.active].get("error"),
                win.isActiveWindow(),
                win.shortcuts.bindings["Right"][0].isEnabled(),
            )
            assert win.tabs.count() == 3 and win.tabs.tabData(0) == paths[1]
            assert pose() == original and not win.view.grabFramebuffer().isNull()
            capture("browse")
            # Switch to an already open neighbor, keeping the previous tab.
            win.next_file.click()
            assert win.active == paths[2] and win.tabs.count() == 3
            assert win.view.wire and pose() == original
            win.previous_file.click()
            assert win.active == paths[1] and pose() == original
        # The cache must not mask a CAD export that replaced the file.
        wait_for(lambda: paths[0] in win.folder.cache)
        stale = win.folder.cache[paths[0]]
        trimesh.creation.box(extents=[14, 12, 8]).export(paths[0])
        assert stale[0] != viewer.file_stamp(paths[0])
        win.previous_file.click()
        settle()
        assert win.items[paths[0]]["model"][1].tolist() == [14, 12, 8]
        assert pose() == original
        win.keep_view.click()
        win.orient("Vorne")
        independent = pose()
        win.tabs.setCurrentIndex(1)
        assert pose() == original
        win.tabs.setCurrentIndex(0)
        assert pose() == independent
        # The arrow keys still belong to focused editing controls.
        slider = QSlider(Qt.Horizontal, win)
        slider.setValue(20)
        slider.show()
        slider.setFocus()
        app.processEvents()
        QTest.keyClick(slider, Qt.Key_Right)
        assert slider.value() == 21 and win.active == paths[0]
        slider.hide()
        win.view.setFocus()
        win.items[paths[0]]["modified"] = True
        win.next_file.click()
        settle()
        assert win.active == paths[1] and win.tabs.count() == 4
        assert win.items[paths[0]].pop("modified")
        win.keep_view.click()
        win.change_language("en")
        assert win.keep_view.text() == "Keep view"
        assert win.next_file.toolTip().startswith("Next file in folder")
        win.resize(850, 500)
        QTest.qWait(100)
        capture("browse-small")
        win.resize(1200, 780)
        for i in reversed(range(win.tabs.count())):
            win.close_tab(i)
        assert not win.folder.path and not win.folder.cache and win.keep_view.isHidden()

        # Skipped files and stale results must never take over the replacement tab.
        win.open(paths[0])
        win.browse_to(paths[1])
        win.browse_to(paths[2])
        win.browse_to(paths[0])
        settle()
        assert list(win.items) == [paths[0]] and win.active == paths[0]
        assert "model" in win.items[paths[0]] and not win.tabs._load_states
        win.folder.trim(0)
        assert not win.folder.cache
        with patch("facetdeck.tabs.choose_layout", return_value="plate"):
            win.open_paths(paths[1:3])
        win.close()
        assert not win.isVisible() and win.reader
        win.open("")
        settle()
        assert "model" in win.items[win.active] and not win.tabs._load_states
        assert not win.folder.path and win.keep_view.isHidden()
        assert not win.shortcuts.bindings["Left"][0].isEnabled()
        win.close_tab(1)
        # A failed import stays navigable. F5 must bypass any old geometry.
        bad = str(folder / "Fehler.stl")
        win.open(bad)
        settle()
        assert win.tabs._load_states[bad] == "error"
        trimesh.creation.box(extents=(8, 8, 6)).export(bad)
        win.reload()
        settle()
        assert win.items[bad]["model"][1].tolist() == [8, 8, 6]
        assert bad not in win.tabs._load_states and win.folder.position == 0
        win.close_tab(1)
        # A new Explorer request can arrive while a reader is delaying shutdown.
        with patch("facetdeck.tabs.choose_layout", return_value="tabs"):
            win.open_paths(paths[1:4])
        win.close()
        assert not win.isVisible() and win.reader
        win.open(paths[4])
        settle()
        assert win.active == paths[4] and not win.tabs._load_states
        assert all("model" in win.items[p] for p in paths)
        win.close()
        restored = viewer.Window()
        assert restored.keep_view.isChecked()
        restored.close()
        app.processEvents()
    print("Active tab priority, folder browsing, prefetch, edits and camera checks passed.")


if __name__ == "__main__":
    main()
