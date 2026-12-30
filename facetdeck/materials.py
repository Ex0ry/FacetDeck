"""Print finish preview and per-tab part controls."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from facetdeck.i18n import retranslate, tr

FINISHES = {
    "PLA": 0.35,
    "PLA Matte": 0.09,
    "PETG": 0.62,
    "TPU": 0.15,
    "ABS": 0.24,
    "ASA": 0.19,
    "Silk PLA": 0.94,
    "PETG Translucent": 0.75,
    "PA-CF": 0.07,
    "Aluminum": 0.68,
    "Steel": 0.82,
    "Brass": 0.79,
    "Glass": 1.0,
    "Resin": 0.53,
}
DEFAULT = (0.82, 0.83, 0.86)
SWATCHES = ("#d1d4db", "#474951", "#eb8852", "#fed15b", "#58c3ac", "#5a9ae4", "#bc8dce")


def state_for(item):
    count = max(1, len(item.get("groups", [])))
    state = item.get("assembly")
    if not state or len(state["visible"]) != count:
        state = {
            "visible": [True] * count,
            "offsets": [(0.0, 0.0, 0.0)] * count,
            "colors": [item.get("tint", DEFAULT)] * count,
        }
        item["assembly"] = state
    state.setdefault("index", 0)
    state.setdefault("ref", 1 if count > 1 else 0)
    return state


class Materials(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setObjectName("paper")
        self.setAttribute(Qt.WA_StyledBackground)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 16, 15, 14)
        layout.setSpacing(9)
        self.setStyleSheet("""
            QWidget#paper QWidget#section {background:transparent;}
            QWidget#paper QComboBox {background:#292a30;color:#eef0f4;border:1px solid #44454b;border-radius:6px;padding:7px;}
            QComboBox QAbstractItemView {background:#292a30;color:#eef0f4;selection-background-color:#523929;}
            QCheckBox {background:transparent;color:#eef0f4;}
            QPushButton {padding:7px 5px;}
        """)

        def label(parent, text, name="muted"):
            widget = QLabel(text)
            widget.setObjectName(name)
            widget.setTextFormat(Qt.PlainText)
            widget.setWordWrap(True)
            parent.addWidget(widget)
            return widget

        def button(parent, text, callback):
            widget = QPushButton(text)
            widget.setCursor(Qt.PointingHandCursor)
            widget.clicked.connect(callback)
            parent.addWidget(widget)
            return widget

        def selector(parent):
            box = QComboBox()
            box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            box.view().setTextElideMode(Qt.ElideMiddle)
            parent.addWidget(box)
            return box

        self.parts = QWidget()
        self.parts.setObjectName("section")
        layout.addWidget(self.parts)
        parts = QVBoxLayout(self.parts)
        parts.setContentsMargins(0, 0, 0, 6)
        parts.setSpacing(8)
        self.title = label(parts, "", "subhead")
        self.part = selector(parts)
        self.part.currentIndexChanged.connect(self.select)
        self.visible = QCheckBox("Teil sichtbar")
        self.visible.clicked.connect(self.visibility)
        parts.addWidget(self.visible)
        actions = QHBoxLayout()
        parts.addLayout(actions)
        button(actions, "Nur dieses", lambda: self.visibility(solo=True))
        button(actions, "Alle zeigen", lambda: self.visibility(all_parts=True))
        label(layout, "Material", "subhead")
        self.finish = selector(layout)
        self.finish.addItems(list(FINISHES))
        self.finish.currentTextChanged.connect(self.set_finish)
        colors = QHBoxLayout()
        colors.setSpacing(5)
        layout.addLayout(colors)
        self.swatches = []
        for hexcode in SWATCHES:
            swatch = button(colors, "", lambda checked=False, c=hexcode: self.color(QColor(c)))
            swatch.setAccessibleName(hexcode)
            swatch.setToolTip(hexcode)
            swatch.setFixedSize(28, 28)
            self.swatches.append(swatch)
        self.custom = button(layout, "", self.pick)
        label(layout, "Nur Vorschau · STL enthält keine Farben.")
        self.split = button(layout, "Einzelteile erkennen", owner.split_parts)
        self.alignment = QWidget()
        self.alignment.setObjectName("section")
        layout.addWidget(self.alignment)
        controls = QVBoxLayout(self.alignment)
        controls.setContentsMargins(0, 8, 0, 0)
        controls.setSpacing(8)
        label(controls, "Ausrichten", "subhead")
        label(controls, "Referenzteil")
        self.reference = selector(controls)
        self.reference.currentIndexChanged.connect(self.choose_ref)
        for text, mode in [
            ("Zentrieren", "center"),
            ("Oben aufsetzen", "stack"),
            ("Danebenstellen", "beside"),
            ("Auf Druckbett legen", "bed"),
            ("Position zurücksetzen", "reset"),
        ]:
            button(controls, text, lambda checked=False, m=mode: self.move_part(m))
        layout.addStretch()

    def item(self):
        return self.owner.items[self.owner.active]

    def refresh(self):
        item = self.owner.items.get(self.owner.active, {})
        if "model" not in item:
            self.setEnabled(False)
            return
        self.setEnabled(True)
        groups = item.get("groups") or []
        state = state_for(item)
        multi = len(groups) > 1
        self.parts.setVisible(multi)
        self.alignment.setVisible(multi)
        self.split.setVisible(not multi)
        retranslate(self)
        idx = state["index"]
        if multi:
            self.title.setText(tr("Bauteile") + "   ·   " + str(len(groups)))
            names = [
                f"{i + 1}   ·   {name}"
                if name and str(name) != str(i + 1)
                else f"{tr('Teil')} {i + 1}"
                for i, (name, _, _) in enumerate(groups)
            ]
            self._populate(self.part, names, idx, None)
            self._populate(self.reference, names, state["ref"], idx)
            self.visible.setChecked(state["visible"][idx])
            self.visible.setEnabled(not state["visible"][idx] or sum(state["visible"]) > 1)
        self.finish.blockSignals(True)
        self.finish.setCurrentText(item.get("filament", "PLA"))
        self.finish.blockSignals(False)
        selected = QColor.fromRgbF(*state["colors"][idx]).name()
        for b, c in zip(self.swatches, SWATCHES, strict=True):
            edge = "2px solid #fff3e7" if c == selected else "1px solid #45464d"
            b.setStyleSheet(
                f"QPushButton {{background:{c};border:{edge};border-radius:14px;padding:0}} QPushButton:hover {{border:2px solid #ffb581}}"
            )
        self.custom.setText(tr("Eigene Farbe …") + "   " + selected.upper())
        self.owner.view.tint = (
            None if multi and "face_colors" in item else item.get("tint", DEFAULT)
        )
        self.owner.view.filament = self.finish.currentText()
        self.owner.view.gloss = item.get("gloss", FINISHES["PLA"])
        self.owner.view.update()

    @staticmethod
    def _populate(box, names, current, exclude):
        box.blockSignals(True)
        box.clear()
        for i, name in enumerate(names):
            if i != exclude:
                box.addItem(name, i)
                box.setItemData(box.count() - 1, name, Qt.ToolTipRole)
        box.setCurrentIndex(box.findData(current))
        box.setToolTip(box.currentText())
        box.blockSignals(False)

    def select(self, index):
        state = state_for(self.item())
        if state["ref"] == index:
            state["ref"] = state["index"]
        state["index"] = index
        self.refresh()

    def choose_ref(self, index):
        state_for(self.item())["ref"] = self.reference.itemData(index)
        self.reference.setToolTip(self.reference.currentText())

    def visibility(self, checked=False, *, solo=False, all_parts=False):
        state = state_for(self.item())
        visible = state["visible"].copy()
        idx = state["index"]
        if solo or all_parts:
            visible = [all_parts or i == idx for i in range(len(visible))]
        else:
            visible[idx] = checked
        if any(visible) and visible != state["visible"]:
            state["visible"] = visible
            self.owner.apply_parts()
        self.refresh()

    def set_finish(self, name):
        item = self.item()
        item["filament"] = name
        item["gloss"] = FINISHES[name]
        self.owner.view.filament = name
        self.owner.view.gloss = item["gloss"]
        self.owner.view.update()

    def pick(self):
        state = state_for(self.item())
        value = QColorDialog.getColor(
            QColor.fromRgbF(*state["colors"][state["index"]]), self, tr("Eigene Farbe …")
        )
        if value.isValid():
            self.color(value)

    def color(self, value):
        item = self.item()
        state = state_for(item)
        rgb = value.getRgbF()[:3]
        state["colors"][state["index"]] = rgb
        if len(state["colors"]) == 1:
            item["tint"] = rgb
        else:
            self.owner.apply_parts()
        self.refresh()

    def move_part(self, mode):
        from facetdeck.assembly import align

        item = self.item()
        state = state_for(item)
        idx = state["index"]
        state["offsets"][idx] = align(
            item["source_model"], item["groups"], state["offsets"], idx, state["ref"], mode
        )
        state["visible"][idx] = True
        self.owner.apply_parts()
        self.refresh()
