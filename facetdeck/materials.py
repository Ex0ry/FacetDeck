"""Print finish preview and per-tab part controls."""

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from facetdeck.i18n import number, retranslate, tr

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
            QWidget#paper QWidget#section, QWidget#paper QStackedWidget,
            QWidget#paper QStackedWidget > QWidget {background:transparent;}
            QWidget#paper QDoubleSpinBox {min-width:0;padding:5px 3px;}
            QComboBox QAbstractItemView {background:#292a30;color:#eef0f4;selection-background-color:#523929;}
            QCheckBox {background:transparent;color:#eef0f4;}
            QWidget#paper QPushButton {padding:5px 4px;}
            QWidget#paper QPushButton#pickPart {color:#ffc296;}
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

        def selector(parent, reference=False):
            row = QHBoxLayout()
            parent.addLayout(row)
            box = QComboBox()
            box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            box.view().setTextElideMode(Qt.ElideMiddle)
            row.addWidget(box, 1)
            pick = button(row, "Anklicken", partial(self.pick_part, reference))
            pick.setObjectName("pickPart")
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
        self.visible = QCheckBox("Sichtbar")
        self.visible.clicked.connect(self.visibility)
        actions = QHBoxLayout()
        actions.setSpacing(4)
        parts.addLayout(actions)
        actions.addWidget(self.visible)
        button(actions, "Nur dieses", lambda: self.visibility(solo=True))
        button(actions, "Alle zeigen", lambda: self.visibility(all_parts=True))
        self.alignment = QWidget()
        self.alignment.setObjectName("section")
        layout.addWidget(self.alignment)
        controls = QVBoxLayout(self.alignment)
        controls.setContentsMargins(0, 0, 0, 6)
        controls.setSpacing(7)
        self.ref_title = label(controls, "Referenzteil", "subhead")
        self.reference = selector(controls, True)
        self.reference.currentIndexChanged.connect(self.choose_ref)
        self.identify = QCheckBox("Auswahl farbig markieren")
        self.identify.toggled.connect(self.highlight)
        controls.addWidget(self.identify)
        self.hidden_note = label(controls, "")
        self.hidden_note.setProperty("tone", "alert")
        modes = QHBoxLayout()
        controls.addLayout(modes)
        self.tools = QStackedWidget()
        controls.addWidget(self.tools)
        self.modes = []
        for caption in ("Ausrichten", "Anordnen", "Versatz"):
            tab = button(modes, caption, partial(self.show_tool, len(self.modes)))
            tab.setObjectName("mode")
            tab.setCheckable(True)
            self.modes.append(tab)
            self.tools.addWidget(QWidget())
        grid = QGridLayout(self.tools.widget(0))
        grid.setContentsMargins(0, 0, 0, 0)
        for axis, name in enumerate("XYZ"):
            grid.addWidget(QLabel(name), axis, 0)
            for column, (caption, mode) in enumerate(
                [("Min", "min"), ("Mitte", "center"), ("Max", "max")], 1
            ):
                action = QPushButton(caption)
                action.setAccessibleName(f"{name} {caption}")
                action.clicked.connect(partial(self.move_part, mode, axis))
                grid.addWidget(action, axis, column)
                grid.setColumnStretch(column, 1)
        center = QPushButton("Zentrieren")
        center.clicked.connect(partial(self.move_part, "center"))
        grid.addWidget(center, 3, 0, 1, 4)

        def field(parent, name, minimum):
            box = QDoubleSpinBox()
            box.setDecimals(4)
            box.setRange(minimum, 1e9)
            box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            box.setAccessibleName(name)
            parent.addWidget(box, 1)
            return box

        place = QVBoxLayout(self.tools.widget(1))
        place.setContentsMargins(0, 0, 0, 0)
        distance = QHBoxLayout()
        place.addLayout(distance)
        label(distance, "Abstand")
        self.gap = field(distance, "Abstand", 0)
        button(place, "Oben aufsetzen", partial(self.move_part, "stack"))
        button(place, "Danebenstellen", partial(self.move_part, "beside"))
        place.addStretch()

        manual = QVBoxLayout(self.tools.widget(2))
        manual.setContentsMargins(0, 0, 0, 0)
        label(manual, "Relativ zur Ausgangsposition")
        self.inputs = []
        for axis in "XYZ":
            row = QHBoxLayout()
            manual.addLayout(row)
            label(row, axis)
            self.inputs.append(field(row, axis, -1e9))
        button(manual, "Übernehmen", self.manual_move).setObjectName("primary")
        self.show_tool(0)
        button(controls, "Auf Druckbett legen", partial(self.move_part, "bed"))
        self.position = label(controls, "")
        actions = QHBoxLayout()
        controls.addLayout(actions)
        self.reset = button(actions, "Position zurücksetzen", partial(self.move_part, "reset"))
        self.undo = button(actions, "Rückgängig", lambda: owner.panel.restore())
        self.undo.setObjectName("quiet")
        label(layout, "Material", "subhead")
        self.finish = QComboBox()
        layout.addWidget(self.finish)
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
        layout.addStretch()

    def item(self):
        return self.owner.items[self.owner.active]

    def highlight(self):
        view = self.owner.view
        view.part_ranges = None
        item = self.owner.items.get(self.owner.active, {})
        groups = item.get("groups", [])
        state = item.get("assembly")
        show = (
            self.identify.isChecked()
            and state
            and len(groups) > 1
            and hasattr(self.owner, "panel")
            and self.owner.panel.pages.currentIndex() == 1
            and not self.owner.panel.isHidden()
        )
        self.title.setStyleSheet("color:#ffc18f" if show else "")
        self.ref_title.setStyleSheet("color:#7edcff" if show else "")
        if show:
            ranges = {}
            cursor = 0
            for i, (_, start, stop) in enumerate(groups):
                if state["visible"][i]:
                    ranges[i] = (cursor, cursor + stop - start)
                    cursor += stop - start
            view.part_ranges = (
                *ranges.get(state["index"], (0, 0)),
                *ranges.get(state["ref"], (0, 0)),
            )
        view.update()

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
            self.title.setText(tr("Bewegliches Teil"))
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
            self.hidden_note.setVisible(
                not (state["visible"][idx] and state["visible"][state["ref"]])
            )
            self.hidden_note.setText(
                tr("Bewegliches Teil ausgeblendet")
                if not state["visible"][idx]
                else tr("Referenzteil ausgeblendet")
            )
            offsets = state["offsets"][idx]
            for field, value in zip(self.inputs, offsets, strict=True):
                field.setValue(value)
            unit = (
                "mm"
                if item["model"][2] in ("step", "stp", "igs", "iges")
                else tr("Modelleinheiten")
            )
            self.position.setText(
                "   ".join(
                    f"{axis} {number(value, '.6g')}"
                    for axis, value in zip("XYZ", offsets, strict=True)
                )
                + "   ·   "
                + unit
            )
            self.reset.setEnabled(any(offsets))
            self.undo.setEnabled(bool(item.get("history")))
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
        self.highlight()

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
        self.refresh()

    def show_tool(self, index):
        self.tools.setCurrentIndex(index)
        for i, tab in enumerate(self.modes):
            tab.setChecked(i == index)

    def pick_part(self, reference):
        from facetdeck.assembly import picked_part

        self.identify.setChecked(True)

        item = self.item()
        model = item["model"]

        def picked(triangle):
            if self.item() is not item or item["model"] is not model:
                return
            state = state_for(item)
            index = picked_part(item["groups"], state["visible"], triangle)
            if not reference:
                self.select(index)
            elif index == state["index"]:
                self.select(state["ref"])
            else:
                self.reference.setCurrentIndex(self.reference.findData(index))

        prompt = (
            tr("Referenzteil anklicken") if reference else tr("Zu bewegendes Teil anklicken")
        )
        self.owner.begin_pick(prompt, picked)

    def visibility(self, checked=False, *, solo=False, all_parts=False):
        state = state_for(self.item())
        visible = state["visible"].copy()
        idx = state["index"]
        if solo or all_parts:
            visible = [all_parts or i == idx for i in range(len(visible))]
        else:
            visible[idx] = checked
        if any(visible) and visible != state["visible"]:
            if hasattr(self.owner, "panel"):
                self.owner.panel.snapshot(self.item())
            state["visible"] = visible
            self.owner.apply_parts()
        self.refresh()

    def set_finish(self, name):
        self.identify.setChecked(False)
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
        self.identify.setChecked(False)
        item = self.item()
        state = state_for(item)
        rgb = value.getRgbF()[:3]
        if len(state["colors"]) > 1 and hasattr(self.owner, "panel"):
            self.owner.panel.snapshot(item)
            item["modified"] = True
        state["colors"][state["index"]] = rgb
        if len(state["colors"]) == 1:
            item["tint"] = rgb
        else:
            self.owner.apply_parts()
        self.refresh()

    def move_part(self, mode, axis=None):
        from facetdeck.assembly import align

        item = self.item()
        state = state_for(item)
        idx = state["index"]
        offset = align(
            item["source_model"],
            item["groups"],
            state["offsets"],
            idx,
            state["ref"],
            mode,
            axis=axis,
            gap=self.gap.value(),
        )
        self.place(offset)

    def manual_move(self):
        state = state_for(self.item())
        current = state["offsets"][state["index"]]
        # Preserve full precision on axes the user left alone.
        self.place(
            tuple(
                value if round(value, field.decimals()) == field.value() else field.value()
                for value, field in zip(current, self.inputs, strict=True)
            )
        )

    def place(self, offset):
        item = self.item()
        state = state_for(item)
        idx = state["index"]
        if state["offsets"][idx] == offset:
            return
        if hasattr(self.owner, "panel"):
            self.owner.panel.snapshot(item)
        state["offsets"][idx] = offset
        self.owner.apply_parts()
        self.refresh()
