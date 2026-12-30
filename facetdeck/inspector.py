import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from facetdeck.i18n import number, tr
from facetdeck.materials import Materials, state_for


class Task(QThread):
    result = Signal(object, str)
    progress = Signal(int)

    def __init__(self, item, action):
        super().__init__()
        self.item = item
        self.model = item["model"]
        self.action = action
        self.percent = 0
        self.angle = item.get("angle", 45)

    def run(self):
        try:
            from facetdeck.printing import export_stl, process

            if self.action == "split":
                from facetdeck.models import split_parts

                self.result.emit(split_parts(self.model), "")
            elif isinstance(self.action, tuple) and self.action[0] == "samples":
                from facetdeck.fit_samples import build_samples

                self.result.emit(build_samples(self.model, *self.action[1:], self.bed), "")
            elif isinstance(self.action, tuple) and self.action[0] == "slicer":
                from facetdeck.slicers import launch

                exe = self.action[1]
                cache = (
                    Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation))
                    / "FacetDeck"
                    / "slicer"
                )
                cache.mkdir(parents=True, exist_ok=True)
                for old in cache.glob("FacetDeck-*.stl"):
                    try:
                        if old.stat().st_mtime < time.time() - 7 * 86400:
                            old.unlink()
                    except OSError:
                        continue
                with tempfile.NamedTemporaryFile(
                    dir=cache, prefix="FacetDeck-", suffix=".stl", delete=False
                ) as copy:
                    dest = Path(copy.name)
                try:
                    export_stl(self.model, dest, self.progress.emit)
                    launch(exe, dest)
                except (ValueError, OSError):
                    dest.unlink(missing_ok=True)
                    raise
                self.result.emit(None, "")
            elif self.action == "pack":
                from facetdeck.packing import pack

                self.result.emit(
                    pack(
                        self.item["source_model"],
                        self.item["groups"],
                        self.item["assembly"]["visible"],
                        self.bed,
                        self.gap,
                    ),
                    "",
                )
            elif isinstance(self.action, Path):
                export_stl(self.model, self.action, self.progress.emit)
                self.result.emit(None, "")
            else:
                self.result.emit(process(self.model, self.action, self.angle, self.bed), "")
        except Exception as exc:  # noqa: BLE001 - importer errors cross the Qt thread boundary
            self.result.emit(None, str(exc) or "Fehler bei der Verarbeitung")


class Inspector(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.task = None
        self.setObjectName("paper")
        self.setAttribute(Qt.WA_StyledBackground)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.scroll)
        self.material = Materials(owner)
        self.material_scroll = QScrollArea()
        self.material_scroll.setWidgetResizable(True)
        self.material_scroll.setWidget(self.material)
        self.material_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pages.addWidget(self.material_scroll)
        layout.addWidget(self.pages, 1)
        self.setFixedWidth(332)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        surface = QWidget()
        surface.setObjectName("paper")
        self.scroll.setWidget(surface)
        rows = QVBoxLayout(surface)
        rows.setContentsMargins(20, 17, 20, 14)
        rows.setSpacing(7)

        def label(text, style, group=None):
            l = QLabel(text)
            l.setObjectName(style)
            l.setWordWrap(True)
            l.setTextFormat(Qt.PlainText)
            (group or rows).addWidget(l)
            return l

        def button(text, fn, group=None, style="tool"):
            b = QPushButton(text)
            b.setObjectName(style)
            b.clicked.connect(fn)
            b.setCursor(Qt.PointingHandCursor)
            (group or rows).addWidget(b)
            return b

        def line():
            rows.addSpacing(5)
            divider = QWidget()
            divider.setFixedHeight(1)
            divider.setObjectName("rule")
            divider.setAttribute(Qt.WA_StyledBackground)
            rows.addWidget(divider)
            rows.addSpacing(3)

        def horizontal():
            row = QHBoxLayout()
            row.setSpacing(7)
            rows.addLayout(row)
            return row

        def reading(title):
            row = horizontal()
            label(title, "valueLabel", row)
            row.setStretch(0, 1)
            value = label("", "value", row)
            value.setWordWrap(False)
            return value

        selectors = QHBoxLayout()
        selectors.setSpacing(4)
        selectors.setContentsMargins(15, 10, 15, 0)
        layout.insertLayout(0, selectors)
        self.print_tab = button("Druck", lambda: self.page(0), selectors, style="mode")
        self.edit_tab = button("Werkzeuge", lambda: self.page(2), selectors, style="mode")
        self.material_tab = button("Material", lambda: self.page(1), selectors, style="mode")
        for tab in (self.print_tab, self.material_tab, self.edit_tab):
            tab.setCheckable(True)
        self.print_tab.setChecked(True)

        def spin(group, low, high, suffix, fn, decimals=0):
            widget = QDoubleSpinBox() if decimals else QSpinBox()
            if decimals:
                widget.setDecimals(decimals)
            widget.setRange(low, high)
            widget.setSuffix(suffix)
            widget.setKeyboardTracking(False)
            widget.valueChanged.connect(fn)
            group.addWidget(widget)
            return widget

        top = horizontal()
        label("Druckprüfung", "heading", top).setWordWrap(False)
        top.addStretch()
        self.report = label("", "badge", top)
        self.report.setWordWrap(False)
        self.report.setAlignment(Qt.AlignCenter)
        rows.addSpacing(3)
        dims = horizontal()
        self.axes = []
        for axis in "XYZ":
            cell = QVBoxLayout()
            cell.setSpacing(2)
            dims.addLayout(cell, 1)
            label(axis + "   mm", "axis", cell)
            value = label("", "dimension", cell)
            value.setWordWrap(False)
            self.axes.append(value)
        from facetdeck.viewer import SETTINGS

        self.bedsize = SETTINGS.value("print_bed", [220, 220, 250], type=list)
        try:
            self.bedsize = [int(i) for i in self.bedsize]
            if len(self.bedsize) != 3 or min(self.bedsize) <= 0:
                raise ValueError()
        except (ValueError, TypeError):
            self.bedsize = [220, 220, 250]
        self.fit = label("", "fit")
        self.bed = button("Druckbett ändern", self.change_bed, style="quiet")
        line()
        label("Netzanalyse", "subhead")
        self.check = button("Netz prüfen", lambda: self.launch("check"), style="primary")
        self.results = QWidget()
        self.results.setObjectName("results")
        rows.addWidget(self.results)
        main = rows
        rows = QVBoxLayout(self.results)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(6)
        self.open_edges = reading("Offene Kanten")
        self.bad_edges = reading("Mehrfach belegte Kanten")
        self.show_errors = button("Netzfehler markieren", lambda: self.highlight("defects"))
        self.show_errors.setCheckable(True)
        self.volume = reading("Volumen")
        self.overhang = reading("Überhang")
        self.shells = reading("Getrennte Netze")
        self.contact = reading("Auflagefläche")
        self.floating = reading("Ohne Bettkontakt")
        self.show_raised = button(
            "Schwebende Netze markieren", lambda: self.highlight("raised_faces")
        )
        self.show_raised.setCheckable(True)
        self.walls = button("Wandstärke prüfen …", self.check_walls)
        self.wall_result = label("", "valueLabel")
        self.show_thin = button("Dünne Stellen markieren", lambda: self.highlight("thin"))
        self.show_thin.setCheckable(True)
        self.legend = label(
            "Rot markiert die betroffenen Flächen. Im Slicer prüfen.", "warning"
        )
        self.normals = label("Normalen prüfen", "warning")
        rows = main
        self.heat = button("Überhänge anzeigen", self.heatmap)
        self.heat.setCheckable(True)
        self.heat.setToolTip(
            "Orange zeigt nach unten gerichtete Flächen über dem Winkel zur Horizontalen. Z ist oben."
        )
        angle = horizontal()
        label("Winkel", "valueLabel", angle)
        angle.addStretch()
        self.angle = spin(angle, 0, 90, "°", self.set_angle)
        self.layer_line = horizontal()
        self.layer_label = label("Schichthöhe", "valueLabel", self.layer_line)
        self.layer_line.addStretch()
        self.height_input = spin(self.layer_line, 0.02, 2.0, " mm", self.set_layer, 2)
        self.height_input.setSingleStep(0.02)
        cut = horizontal()
        label("Z-Schnitt", "valueLabel", cut)
        self.section = QSlider(Qt.Horizontal)
        self.section.setRange(1, 100)
        self.section.valueChanged.connect(self.cut)
        cut.addWidget(self.section, 1)
        self.z_value = label("", "value", cut)
        self.z_value.setWordWrap(False)
        self.z_value.setMinimumWidth(60)
        self.z_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        rows.addStretch()
        edit_scroll = QScrollArea()
        edit_scroll.setWidgetResizable(True)
        edit_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        edit = QWidget()
        edit.setObjectName("paper")
        edit_scroll.setWidget(edit)
        self.pages.addWidget(edit_scroll)
        rows = QVBoxLayout(edit)
        rows.setContentsMargins(20, 18, 20, 16)
        rows.setSpacing(9)
        title = horizontal()
        label("Korrekturen", "subhead", title)
        title.addStretch()
        self.undo = button("Rückgängig", self.restore, title, style="quiet")
        label("Um Achse drehen", "muted")
        row = horizontal()
        for axis in "XYZ":
            button(axis + "   +90°", lambda checked=False, a=axis: self.launch(a), row)
        button("Größe ändern", self.scale)
        button("Netz reparieren", self.repair)
        line()
        label("Druckvorbereitung", "subhead")
        self.samples = button("Passprobe …", self.fit_samples, style="primary")
        self.samples.setToolTip("Bereich ausschneiden und verschiedene Toleranzen testen.")
        self.auto = button("Drucklage optimieren", lambda: self.launch("orient"))
        self.auto.setToolTip("Ausrichtung nach Überhang, Auflage und Bauraum vergleichen.")
        self.merge = button("Tabs kombinieren", owner.combine_tabs)
        self.pack = button("Auf Druckbett anordnen", self.arrange, style="primary")
        rows.addStretch()
        footer = QWidget()
        footer.setObjectName("saveBar")
        footer.setAttribute(Qt.WA_StyledBackground)
        layout.addWidget(footer)
        actions = QVBoxLayout(footer)
        actions.setContentsMargins(20, 10, 20, 16)
        self.status = label("", "muted", actions)
        self.send = button("Im Slicer öffnen", self.slicer_menu, actions, style="export")
        self.send.setToolTip("Vorschau der sichtbaren Teile als STL an den Slicer übergeben.")
        button("STL-Kopie speichern", self.save, actions, style="quiet")

    def refresh(self):
        item = self.owner.items.get(self.owner.active, {})
        if "model" not in item:
            self.hide()
            return
        self.show()
        _data, size, _ext = item["model"]
        for axis, n, limit in zip(self.axes, size, self.bedsize):
            axis.setText(number(n, ".6g"))
            axis.setToolTip(number(n, ".9g") + " mm")
            self.tone(axis, "alert" if n > limit + 1e-5 else "normal")
        bed = " × ".join(map(str, self.bedsize))
        ok = all(a <= b + 1e-5 for a, b in zip(size, self.bedsize))
        self.fit.setText((tr("Passt auf ") if ok else tr("Zu groß für ")) + bed + " mm")
        self.fit.setToolTip(tr("1 Modelleinheit = 1 mm"))
        self.tone(self.fit, "ok" if ok else "alert")
        stats = item.get("stats")
        self.results.setVisible(bool(stats))
        stale = bool(stats and stats.get("angle") != item.get("angle", 45))
        self.check.setVisible(not stats or stale)
        self.overhang.setToolTip(
            tr("Anteil der Gesamtfläche mit Überhang außerhalb der Bodenfläche")
        )

        self.report.setVisible(bool(stats))
        if stats:
            self.report.setText(tr("Wasserdicht") if stats["sealed"] else tr("Netzfehler"))
            self.tone(self.report, "ok" if stats["sealed"] else "alert")
            self.normals.setVisible(not stats["consistent"])
            self.shells.setText(str(stats["shells"]))
            self.show_errors.setVisible(stats["defects"] is not None)
            self.contact.setText(
                number(stats["contact"], ".4g")
                + " mm² · "
                + number(stats["contact_ratio"], ".1f")
                + " %"
            )
            self.contact.setToolTip(tr("Anteil am umschließenden Rechteck in der XY-Ebene"))
            self.floating.setText(str(stats["floating"]))
            self.tone(self.floating, "alert" if stats["floating"] else "ok")
            self.tone(self.contact, "ok" if stats["contact"] else "alert")
            self.show_raised.setVisible(bool(stats["floating"]))
            self.walls.setEnabled(stats["volume"] is not None)
            self.walls.setToolTip(
                ""
                if self.walls.isEnabled()
                else tr("Nur geschlossene Volumen können geprüft werden.")
            )
            self.wall_result.setVisible("thin" in stats)
            self.show_thin.setVisible(bool(stats.get("hits")))
            if "thin" in stats:
                self.wall_result.setText(
                    tr("{hits} von {total} Stichproben unter {width} mm").format(
                        hits=stats["hits"],
                        total=stats["probes"],
                        width=number(stats["width"], ".2f"),
                    )
                )
                self.tone(self.wall_result, "alert" if stats["hits"] else "normal")
            self.open_edges.setText(str(stats["open"]))
            self.bad_edges.setText(str(stats["bad"]))
            for widget in (self.open_edges, self.bad_edges):
                self.tone(widget, "ok" if widget.text() == "0" else "alert")
            self.volume.setText(
                "–" if stats["volume"] is None else number(stats["volume"], ".4g") + " cm³"
            )
            self.overhang.setText(number(stats["overhang"], ".1f") + "\u00a0%")
        self.material.refresh()
        self.pack.setVisible(len(item.get("groups", [])) > 1)
        self.merge.setVisible(sum("model" in v for v in self.owner.items.values()) > 1)
        self.sync(self.angle, item.get("angle", 45))
        self.sync(self.height_input, item.get("height", 0.2))
        self.sync(self.section, item.get("section", 100))
        self.layer_controls()
        self.z_value.setText(number(size[2] * self.section.value() / 100, ".4g") + " mm")
        view = self.owner.view
        view.angle = self.angle.value()
        view.section = self.section.value() / 100
        view.model_span = float(size.max())
        if stats and stats.get("angle") != item.get("angle", 45):
            self.overhang.setText("–")
        active = stats.get("highlight") if stats and self.pages.currentIndex() == 0 else None
        view.issues = stats.get(active) if active else None
        self.legend.setVisible(view.issues is not None)
        self.show_raised.setChecked(active == "raised_faces")
        self.show_thin.setChecked(active == "thin")
        self.show_errors.setChecked(active == "defects")
        self.heat.setChecked(item.get("heat", False))
        self.owner.view.heat = self.heat.isChecked()
        self.owner.view.floor = -float(size[2] / size.max()) / 2
        self.owner.view.update()
        self.undo.setEnabled(bool(item.get("history")))
        self.status.setText(
            self.task_status()
            if self.task
            else tr(item.get("notice", "")) + item.get("saved_name", "")
        )
        self.status.setVisible(bool(self.status.text()))
        self.setEnabled(not self.task)

    @staticmethod
    def tone(widget, tone):
        if widget.property("tone") != tone:
            widget.setProperty("tone", tone)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    mesh_keys = (
        "model",
        "stats",
        "source_model",
        "groups",
        "assembly",
        "face_colors",
        "modified",
    )

    def snapshot(self, item):
        from copy import deepcopy

        history = item.setdefault("history", [])
        old = {key: item[key] for key in self.mesh_keys if key in item}
        if "assembly" in old:
            old["assembly"] = deepcopy(old["assembly"])
        history.append(old)
        while len(history) > 1 and (
            len(history) > 4 or sum(h["model"][0].nbytes for h in history) > 256 * 1024**2
        ):
            history.pop(0)
            item["older"] = True

    @staticmethod
    def sync(control, value):
        control.blockSignals(True)
        control.setValue(value)
        control.blockSignals(False)

    def page(self, index):
        self.pages.setCurrentIndex(index)
        self.print_tab.setChecked(index == 0)
        self.material_tab.setChecked(index == 1)
        self.edit_tab.setChecked(index == 2)
        self.refresh()

    def layer_controls(self):
        item = self.owner.items.get(self.owner.active, {})
        enabled = item.get("mode") == "layers"
        self.layer_label.setVisible(enabled)
        self.height_input.setVisible(enabled)
        if self.owner.view:
            self.owner.view.layer_height = item.get("height", 0.2) if enabled else 0.0
            self.owner.view.update()

    def set_layer(self, value):
        self.owner.items[self.owner.active]["height"] = value
        self.layer_controls()

    def cut(self, value):
        item = self.owner.items[self.owner.active]
        item["section"] = value
        self.z_value.setText(number(item["model"][1][2] * value / 100, ".4g") + " mm")
        self.owner.view.section = value / 100
        self.owner.view.update()

    def set_angle(self, angle):
        item = self.owner.items[self.owner.active]
        item["angle"] = angle
        self.owner.view.angle = angle
        self.owner.view.update()
        if item.get("stats") and item["stats"].get("angle") != angle:
            self.launch("check")

    def arrange(self):
        gap, ok = QInputDialog.getDouble(
            self, tr("Auf Druckbett anordnen"), tr("Abstand in mm"), 3, 0, 1000, 1
        )
        if ok:
            self.gap = gap
            self.launch("pack")

    def fit_samples(self):
        from facetdeck.fit_dialog import FitDialog

        item = self.owner.items[self.owner.active]
        dialog = FitDialog(self.owner, item["model"])
        if (
            dialog.exec() == QDialog.Accepted
            and self.owner.items.get(self.owner.active) is item
        ):
            self.launch(("samples", *dialog.parameters()))
        dialog.deleteLater()

    def slicer_menu(self):
        from facetdeck.slicers import discover
        from facetdeck.viewer import SETTINGS

        choices = discover()
        custom = SETTINGS.value("slicer", "")
        if custom and Path(custom).is_file() and Path(custom) not in choices.values():
            choices[Path(custom).stem] = Path(custom)
        menu = QMenu(self)
        for name, path in choices.items():
            menu.addAction(name, lambda checked=False, p=path: self.launch(("slicer", p)))
        if choices:
            menu.addSeparator()
        menu.addAction(tr("Slicer auswählen …"), self.choose_slicer)
        menu.exec(self.send.mapToGlobal(self.send.rect().topLeft()))
        menu.deleteLater()

    def choose_slicer(self):
        from facetdeck.viewer import SETTINGS

        name, _ = QFileDialog.getOpenFileName(
            self, tr("Slicer auswählen …"), "", "Windows (*.exe)"
        )
        if name:
            SETTINGS.setValue("slicer", name)
            self.launch(("slicer", Path(name)))

    def check_walls(self):
        stats = self.owner.items[self.owner.active]["stats"]
        width, ok = QInputDialog.getDouble(
            self,
            tr("Wandstärke prüfen …"),
            tr("Extrusionsbreite in mm"),
            stats.get("width", 0.4),
            0.05,
            5,
            2,
        )
        if ok:
            self.launch(("walls", width))

    def highlight(self, key):
        item = self.owner.items[self.owner.active]
        stats = item["stats"]
        stats["highlight"] = None if stats.get("highlight") == key else key
        item["heat"] = False
        self.refresh()

    def heatmap(self):
        item = self.owner.items[self.owner.active]
        if item.get("stats"):
            item["stats"].pop("highlight", None)
        item["heat"] = self.heat.isChecked()
        self.refresh()

    def change_bed(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Druckbett"))
        rows = QVBoxLayout(dialog)
        rows.addWidget(QLabel(tr("Breite × Tiefe × Höhe in mm")))
        inputs = []
        for axis, current in zip("XYZ", self.bedsize):
            row = QHBoxLayout()
            row.addWidget(QLabel(axis))
            field = QSpinBox()
            field.setRange(1, 100000)
            field.setSuffix(" mm")
            field.setValue(current)
            row.addWidget(field, 1)
            rows.addLayout(row)
            inputs.append(field)
        confirm = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        confirm.accepted.connect(dialog.accept)
        confirm.rejected.connect(dialog.reject)
        rows.addWidget(confirm)
        if dialog.exec() == QDialog.Accepted:
            self.bedsize = [field.value() for field in inputs]
            from facetdeck.viewer import SETTINGS

            SETTINGS.setValue("print_bed", self.bedsize)
            self.refresh()
        dialog.deleteLater()

    def scale(self):
        value, ok = QInputDialog.getDouble(
            self, tr("Größe ändern"), tr("Gleichmäßig skalieren (%)"), 100, 0.01, 100000, 2
        )
        if ok and value != 100:
            self.launch(value / 100)

    def repair(self):
        if (
            QMessageBox.question(
                self,
                tr("Netz reparieren"),
                tr(
                    "Doppelte und entartete Dreiecke entfernen, Normalen ausrichten und ebene Löcher schließen? Auch beabsichtigte Öffnungen können geschlossen werden. Prüfe danach die Vorschau."
                ),
            )
            == QMessageBox.Yes
        ):
            self.launch("repair")

    def save(self):
        src = Path(self.owner.active)
        suggested = self.owner.items[self.owner.active].get("title", src.stem + "-print.stl")
        dest, _ = QFileDialog.getSaveFileName(
            self,
            tr("STL-Kopie speichern"),
            str(src.with_name(suggested)),
            "STL (*.stl)",
        )
        if dest:
            path = Path(dest)
            target = path.resolve()
            if any(
                target == Path(source).resolve()
                for key, item in self.owner.items.items()
                for source in item.get("sources", [key])
            ):
                QMessageBox.warning(self, "Export", tr("Bitte einen neuen Dateinamen wählen."))
                return
            self.launch(path)

    def task_status(self):
        action = self.task.action
        slicer = isinstance(action, tuple) and action[0] == "slicer"
        if slicer and self.task.percent == 100:
            return tr("Slicer wird gestartet …")
        if slicer or isinstance(action, Path):
            return tr("STL wird erstellt …") + f" {self.task.percent} %"
        return tr("In Bearbeitung …")

    def export_progress(self, percent):
        if self.task and self.task.percent != percent:
            self.task.percent = percent
            self.status.setText(self.task_status())

    def launch(self, action):
        if self.task or self.owner.active not in self.owner.items:
            return
        self.task = Task(self.owner.items[self.owner.active], action)
        self.task.source = self.owner.active
        self.task.bed = self.bedsize.copy()
        self.task.gap = self.gap if action == "pack" else 0
        self.task.progress.connect(self.export_progress)
        self.task.result.connect(self.receive)
        self.task.finished.connect(self.finished)
        self.refresh()
        self.task.start()

    def receive(self, result, error):
        item = self.task.item
        item.pop("saved_name", None)
        walls = isinstance(self.task.action, tuple) and self.task.action[0] == "walls"
        if walls and (self.task.model[0] is not item["model"][0] or not item.get("stats")):
            return
        if self.task.action == "check" and not error and result[0][0] is not item["model"][0]:
            return
        if error:
            item["notice"] = error[:150]
        elif walls:
            mask, count = result
            hits = int(mask.sum())
            item["stats"].update(
                thin=mask if hits else None,
                probes=count,
                hits=hits,
                width=self.task.action[1],
                highlight="thin" if hits else None,
            )
            item["heat"] = False
            item["notice"] = ""
        elif self.task.action == "split":
            model, groups = result
            if len(groups) > 1:
                item.update(model=model, groups=groups, source_model=model)
                item.pop("assembly", None)
                item["notice"] = ""
            else:
                item["notice"] = "Nur ein Teil gefunden."
        elif self.task.action == "pack":
            model, groups = result
            self.snapshot(item)
            state = state_for(item)
            state["offsets"] = [(0.0, 0.0, 0.0)] * len(groups)
            item.update(source_model=model, groups=groups, modified=True)
            self.owner.apply_parts(item)
        elif isinstance(self.task.action, tuple) and self.task.action[0] == "samples":
            source = self.task.source
            stem = Path(item.get("title", source)).stem
            self.owner.add_plate(*result, stem + "-" + tr("Passprobe"), source, 0, "samples")
            item["notice"] = ""
        elif isinstance(self.task.action, tuple):
            item["notice"] = "Slicer gestartet"
        elif result is None:
            item["notice"] = "STL gespeichert · "
            item["saved_name"] = self.task.action.name
        else:
            model, stats = result
            if self.task.action != "check":
                self.snapshot(item)
                for key in ("source_model", "groups", "assembly", "face_colors"):
                    item.pop(key, None)
                item["model"] = model
                item["modified"] = True
            elif item.get("stats") and "thin" in item["stats"]:
                # Changing the overhang angle does not change wall thickness.
                for key in ("thin", "probes", "width", "hits", "highlight"):
                    stats[key] = item["stats"].get(key)
            item["stats"] = stats
            item["notice"] = (
                "Vorschau geändert · Als Kopie speichern" if item.get("modified") else ""
            )

            if self.task.action == "orient":
                item["notice"] = "Drucklage optimiert"
                item["saved_name"] = "  ·  " + tr(stats["orientation"])

    def finished(self):
        item = self.task.item
        self.task.deleteLater()
        self.task = None
        if (
            self.owner.items.get(self.owner.active) is item
            and self.owner.view.data is not item["model"][0]
        ):
            item.pop("camera", None)
            self.owner.display()
        self.owner.print_toggle()
        if not self.owner.isVisible() and not self.owner.reader:
            self.owner.close()

    def restore(self):
        item = self.owner.items[self.owner.active]
        previous = item["history"].pop()
        for key in self.mesh_keys:
            item.pop(key, None)
        item.update(previous)
        item["modified"] = (
            bool(item.get("modified")) or bool(item["history"]) or item.get("older", False)
        )
        item.pop("saved_name", None)
        item["notice"] = "Änderung zurückgenommen"
        self.owner.display()
