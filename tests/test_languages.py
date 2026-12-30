"""Check the live language switch without changing real user settings or opening Settings."""

import os
import re
import tempfile
from pathlib import Path
from string import Formatter
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QSettings
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from facetdeck import __version__, i18n, viewer


def fields(text):
    return sorted(key for _, key, _, _ in Formatter().parse(text) if key is not None)


def main():
    root = Path(__file__).resolve().parents[1]
    for document in [*root.glob("*.md"), *root.glob("docs/*.md")]:
        content = document.read_text(encoding="utf-8")
        assert not re.search(r"[\xc2\xc3\ufffd]|\xe2\u20ac", content), document.name

    for source, values in i18n.CATALOG.items():
        assert values.keys() == i18n.LANGUAGES.keys() - {"de"}, source
        for translation in values.values():
            assert translation.strip() and fields(source) == fields(translation), source
    import ast

    for module in (Path(__file__).parents[1] / "facetdeck").glob("*.py"):
        for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", "") == "tr"
                and isinstance(node.args[0], ast.Constant)
            ):
                assert node.args[0].value in i18n.CATALOG, (
                    module.name,
                    node.lineno,
                    node.args[0].value,
                )
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        viewer.SETTINGS = QSettings(str(Path(tmp) / "preferences.ini"), QSettings.IniFormat)
        window = viewer.Window()
        for code, text in [("en", "Open"), ("fr", "Ouvrir"), ("es", "Abrir"), ("de", "Öffnen")]:
            window.change_language(code)
            app.processEvents()
            assert window.findChild(QPushButton, "open").text() == text
            assert window.findChild(QLabel, "version").text() == f"v{__version__}"
            assert window.info.text() == i18n.tr("Bereit")
            assert window.panel.check.text() == i18n.tr("Netz prüfen")
            assert viewer.SETTINGS.value("language") == code
            assert i18n.number(1.5, ".1f") == ("1.5" if code == "en" else "1,5")
        window.change_language("fr")
        other = viewer.Window()
        assert other.language == "fr"
        assert other.findChild(QPushButton, "open").text() == "Ouvrir"
        with patch.object(QDesktopServices, "openUrl", return_value=True) as launch:
            other.defaults()
            assert launch.call_args.args[0].toString() in (
                "ms-settings:defaultapps?registeredAppUser=FacetDeck",
                "ms-settings:defaultapps",
            )
        other.change_language("invalid")
        assert other.language == "auto"
        other.close()
        window.close()
        app.processEvents()
    print("Language catalog, live switching, persistence and Windows Settings link passed.")


if __name__ == "__main__":
    main()
