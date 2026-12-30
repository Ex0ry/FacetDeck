"""Window shortcuts and their transactional editor."""

from PySide6.QtCore import QObject, QSettings
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from facetdeck.i18n import tr


def _setting(key):
    # Use the original combination as a language-independent ID, including punctuation.
    return f"shortcuts/{QKeySequence(key)[0].toCombined()}"


class Shortcuts(QObject):
    def __init__(self, parent, settings=None):
        super().__init__(parent)
        self.settings = settings if settings is not None else QSettings("FacetDeck", "Viewer")
        self.bindings = {}

    def add(self, key, callback, label, button=None):
        sequence = QKeySequence(self.settings.value(_setting(key), key, type=str))
        # A newly introduced default must not shadow a user's existing binding.
        if not self.settings.contains(_setting(key)) and any(
            sequence == binding[0].key() for binding in self.bindings.values()
        ):
            sequence = QKeySequence()
        shortcut = QShortcut(sequence, self.parent(), activated=callback)
        self.bindings[key] = (shortcut, label, button)
        self._tooltip(key)

    def text(self, key):
        return self.bindings[key][0].key().toString(QKeySequence.NativeText)

    def _tooltip(self, key):
        _, label, button = self.bindings[key]
        if button is not None:
            button.setToolTip(f"{tr(label)}   {self.text(key)}".rstrip())

    def refresh(self):
        for key in self.bindings:
            self._tooltip(key)

    def edit(self):
        dialog = _Editor(self)
        try:
            if not dialog.exec():
                return False
            for key, editor in dialog.editors.items():
                sequence = editor.keySequence()
                self.bindings[key][0].setKey(sequence)
                if sequence == QKeySequence(key):
                    self.settings.remove(_setting(key))
                else:
                    self.settings.setValue(_setting(key), sequence.toString())
            self.refresh()
            return True
        finally:
            dialog.deleteLater()


class _Editor(QDialog):
    def __init__(self, shortcuts):
        super().__init__(shortcuts.parent())
        self.setWindowTitle(tr("Tastenkürzel"))
        self.resize(540, 540)
        self.setStyleSheet("""
            QScrollArea {border: none}
            QLineEdit {background:#23242b; border:1px solid #41424c; border-radius:6px; padding:6px}
            QLineEdit:focus {border-color:#ffb581}
            QPushButton:disabled {background:#35353c; color:#9696a0}
            QLabel#conflict {color:#ffb581}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 16)
        layout.setSpacing(10)
        hint = QLabel(tr("Feld auswählen und die gewünschte Tastenkombination drücken."))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll, 1)
        contents = QWidget()
        scroll.setWidget(contents)
        grid = QGridLayout(contents)
        grid.setContentsMargins(0, 4, 8, 4)
        grid.setColumnStretch(0, 1)
        self.editors = {}
        for row, (key, (shortcut, label, _)) in enumerate(shortcuts.bindings.items()):
            editor = QKeySequenceEdit(shortcut.key())
            editor.setMaximumSequenceLength(1)
            editor.setAccessibleName(tr(label))
            editor.setFixedWidth(155)
            editor.keySequenceChanged.connect(self.validate)
            self.editors[key] = editor
            clear = QPushButton("×")
            clear.setToolTip(tr("Kürzel entfernen"))
            clear.setAccessibleName(f"{tr('Kürzel entfernen')} · {tr(label)}")
            clear.setAutoDefault(False)
            clear.clicked.connect(editor.clear)
            grid.addWidget(QLabel(tr(label)), row, 0)
            grid.addWidget(editor, row, 1)
            grid.addWidget(clear, row, 2)
        self.conflict = QLabel()
        self.conflict.setObjectName("conflict")
        self.conflict.setWordWrap(True)
        layout.addWidget(self.conflict)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        reset = QPushButton(tr("Standard wiederherstellen"))
        reset.clicked.connect(self.reset)
        actions.addWidget(reset)
        actions.addStretch()
        cancel = QPushButton(tr("Abbrechen"))
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.apply = QPushButton(tr("Übernehmen"))
        self.apply.setObjectName("open")
        self.apply.clicked.connect(self.accept)
        actions.addWidget(self.apply)
        self.validate()

    def reset(self):
        for key, editor in self.editors.items():
            editor.setKeySequence(QKeySequence(key))

    def validate(self):
        seen = set()
        message = ""
        for editor in self.editors.values():
            sequence = editor.keySequence()
            if sequence.isEmpty():
                continue
            if sequence == QKeySequence("Del"):
                message = tr("Entf ist für das Löschen von Messpunkten reserviert.")
                break
            if sequence in seen:
                message = tr("Doppelt belegt: {key}").format(
                    key=sequence.toString(QKeySequence.NativeText)
                )
                break
            seen.add(sequence)
        self.conflict.setText(message)
        self.apply.setEnabled(not message)
