"""Exercise shortcut edits against a disposable settings file."""

import tempfile
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from facetdeck.shortcuts import Shortcuts, _Editor


def main():
    app = QApplication(["test", "-platform", "offscreen"])
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "shortcuts.ini")
        settings = QSettings(path, QSettings.IniFormat)
        window = QWidget()
        button = QPushButton("Test", window)
        calls = []
        shortcuts = Shortcuts(window, settings)
        shortcuts.add("F", lambda: calls.append("fit"), "Einpassen", button)
        shortcuts.add("+", lambda: calls.append("zoom"), "Vergrößern")

        def assign(dialog):
            fit, zoom = dialog.editors.values()
            fit.setKeySequence(QKeySequence("+"))
            assert not dialog.apply.isEnabled() and dialog.conflict.text()
            fit.setKeySequence(QKeySequence("Del"))
            assert not dialog.apply.isEnabled()
            fit.setKeySequence(QKeySequence("Ctrl+J"))
            zoom.clear()
            assert dialog.apply.isEnabled()
            return dialog.DialogCode.Accepted

        with patch.object(_Editor, "exec", assign):
            assert shortcuts.edit()
        window.show()
        app.processEvents()
        QTest.keyClick(window, Qt.Key_F)
        QTest.keyClick(window, Qt.Key_J, Qt.ControlModifier)
        assert calls == ["fit"]
        assert button.toolTip().endswith(shortcuts.text("F"))
        settings.sync()
        second = QWidget()
        other = Shortcuts(second, QSettings(path, QSettings.IniFormat))
        other.add("F", button.click, "Einpassen")
        other.add("+", button.click, "Vergrößern")
        assert other.text("F") == shortcuts.text("F")
        assert other.text("+") == ""

        def reset(dialog):
            dialog.reset()
            return dialog.DialogCode.Rejected

        with patch.object(_Editor, "exec", reset):
            assert not shortcuts.edit()
        assert shortcuts.text("+") == "" and settings.allKeys()
        with patch.object(
            _Editor, "exec", lambda dialog: reset(dialog) or dialog.DialogCode.Accepted
        ):
            assert shortcuts.edit()
        assert shortcuts.text("+") == "+" and shortcuts.text("F") == "F"
        assert not settings.allKeys()
        window.close()


if __name__ == "__main__":
    main()
