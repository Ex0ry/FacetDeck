"""Exercise tab actions on generated models with disposable preferences."""

import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import trimesh
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from facetdeck import viewer


def main():
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.CoreProfile)
    fmt.setDepthBufferSize(24)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        viewer.SETTINGS = QSettings(str(Path(tmp) / "settings.ini"), QSettings.IniFormat)
        viewer.SETTINGS.setValue("language", "de")
        files = [
            str(Path(tmp) / name) for name in ("Rad & Achse.stl", "Rad 2.stl", "Rad 3.stl")
        ]
        for i, path in enumerate(files):
            trimesh.creation.box(extents=(10 + i, 20, 30)).export(path)
        win = viewer.Window()
        actions = win.tab_actions
        win.show()
        win.activateWindow()
        assert QTest.qWaitForWindowActive(win)

        def settle():
            timeout = time.monotonic() + 15
            while win.reader or win.jobs or win.folder.scanning:
                QTest.qWait(10)
                assert time.monotonic() < timeout
            app.processEvents()
            assert all("model" in item for item in win.items.values())

        first, second, third = files
        for path in (first, third):
            win.open(path)
        settle()
        with patch.object(actions, "menu") as popup:
            actions.context_menu(win.tabs.tabRect(win.tab_index(first)).center())
            popup.assert_called_once_with(first)
            popup.return_value.exec.assert_called_once()
        assert win.active == third
        menu = actions.menu(first)
        compare = menu.actions()[1].menu()
        with (
            patch.object(win, "compare_tabs") as pair,
            patch.object(win, "compare_file") as choose,
        ):
            compare.actions()[0].trigger()
            choose.assert_called_once_with(first)
            compare.actions()[2].trigger()
            pair.assert_called_once_with(first, third)
        with patch(
            "facetdeck.tabactions.QProcess.startDetached", return_value=(True, 1)
        ) as launch:
            QTest.keyClick(win, Qt.Key_E, Qt.ControlModifier)
            launch.assert_called_once_with("explorer.exe", ["/select,", third])
        with patch("facetdeck.tabactions.QApplication.clipboard") as clipboard:
            QTest.keyClick(win, Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
            clipboard.return_value.setText.assert_called_once_with(third)

        menu.actions()[0].trigger()
        assert actions.pinned(first)
        win.tabs.setCurrentIndex(win.tab_index(first))
        QTest.keyClick(win, Qt.Key_W, Qt.ControlModifier)
        assert first in win.items
        win.browse_to(second)
        settle()
        assert first in win.items and win.active == second
        win.items[third]["modified"] = True
        with patch.object(win, "discard", return_value=False) as discard:
            actions.close_others(second)
            discard.assert_called_once_with(third)
            assert third in win.items
        win.items[third]["modified"] = False
        actions.close_others(second)
        assert list(win.items) == [first, second]
        actions.toggle_pin(first)
        win.view.zoom = 1.75
        win.close_tab(win.tab_index(second))
        QTest.keyClick(win, Qt.Key_T, Qt.ControlModifier | Qt.ShiftModifier)
        settle()
        assert win.active == second and win.view.zoom == 1.75
        win.close_tab(win.tab_index(second))
        win.open(second)
        actions.reopen()
        settle()
        assert len(win.items) == 2 and win.active == second
        before = len(actions.history)
        win.open(third)
        settle()
        win.items[third]["pending_recent"] = True
        with patch("facetdeck.tabs.choose_layout", return_value="plate"):
            win.open_paths([third, second], preview=(second, third, win.items[third]))
        settle()
        assert len(actions.history) == before and third not in win.items
        plate = win.active
        assert not actions.is_file(plate)
        win.close_tab(win.tab_index(plate))
        actions.reopen()
        settle()
        assert win.items[win.active]["sources"] == [third, second]
        assert "model" not in actions.history[-1][1]
        win.close()
        app.processEvents()
    print("Tab actions, pinning, file and plate history passed.")


if __name__ == "__main__":
    main()
