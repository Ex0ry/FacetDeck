"""UI language is independent of model paths, file formats and camera IDs."""

import json
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel

LANGUAGES = {"de": "Deutsch", "en": "English", "es": "Español", "fr": "Français"}
CATALOG = json.loads(
    (Path(__file__).parent / "assets" / "translations.json").read_text(encoding="utf-8-sig")
)
language = "de"
_qt = None


def tr(source):
    return CATALOG.get(source, {}).get(language, source)


def number(value, spec):
    text = format(value, spec)
    return text.replace(".", QLocale().decimalPoint())


def configure(code):
    global language, _qt
    app = QApplication.instance()
    if _qt:
        app.removeTranslator(_qt)
        _qt = None
    language = code if code in LANGUAGES else "de"
    QLocale.setDefault(QLocale(language))
    if language != "en":
        translator = QTranslator()
        if translator.load(
            "qtbase_" + language, QLibraryInfo.path(QLibraryInfo.TranslationsPath)
        ):
            app.installTranslator(translator)
            _qt = translator


def retranslate(root):
    # Remember static source labels once. Dynamic values are rendered from model state.
    for widget in root.findChildren(QLabel) + root.findChildren(QAbstractButton):
        for prop in ("text", "toolTip", "accessibleName"):
            key = "source_" + prop
            source = widget.property(key)
            if source is None:
                source = widget.property(prop)
                if source not in CATALOG:
                    continue
                widget.setProperty(key, source)
            widget.setProperty(prop, tr(source))
