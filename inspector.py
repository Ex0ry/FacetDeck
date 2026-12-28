from pathlib import Path
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QFileDialog,
    QMessageBox,
    QInputDialog,
)


class Task(QThread):
    result = Signal(object, str)

    def __init__(self, item, action):
        super().__init__()
        self.item = item
        self.model = item["model"]
        self.action = action

    def run(self):
        try:
            from printing import process, export_stl

            if isinstance(self.action, Path):
                export_stl(self.model, self.action)
                self.result.emit(None, "")
            else:
                self.result.emit(process(self.model, self.action), "")
        except Exception as exc:
            self.result.emit(None, str(exc) or "Fehler bei der Verarbeitung")


class Inspector(QScrollArea):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.task = None
        self.setWidgetResizable(True)
        self.setFixedWidth(298)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        surface = QWidget()
        surface.setObjectName("paper")
        self.setWidget(surface)
        rows = QVBoxLayout(surface)
        rows.setContentsMargins(21, 21, 21, 20)
        rows.setSpacing(9)

        def label(text, style):
            l = QLabel(text)
            l.setObjectName(style)
            l.setWordWrap(True)
            l.setTextFormat(Qt.PlainText)
            rows.addWidget(l)
            return l

        def button(text, fn, group=None, style="tool"):
            b = QPushButton(text)
            b.setObjectName(style)
            b.clicked.connect(fn)
            b.setCursor(Qt.PointingHandCursor)
            (group or rows).addWidget(b)
            return b

        label("Druckprüfung", "heading")
        self.size = label("", "metrics")
        self.fit = label("", "muted")
        self.bed = button("Druckbett ändern", self.change_bed, style="quiet")
        self.bedsize = [220, 220, 250]
        self.report = label("", "report")
        self.check = button(
            "Netz prüfen", lambda: self.launch("check"), style="primary"
        )
        self.heat = button("Überhänge anzeigen", self.heatmap)
        self.heat.setCheckable(True)
        self.heat.setToolTip(
            "Orange markiert nach unten gerichtete Flächen über 45° abseits der Grundfläche. Z ist oben."
        )
        rows.addSpacing(8)
        label("Schnelle Korrekturen", "subhead")
        row = QHBoxLayout()
        rows.addLayout(row)
        for axis in "XYZ":
            button(axis + "  90°", lambda checked=False, a=axis: self.launch(a), row)
        button("Größe ändern", self.scale)
        button("Netz reparieren", self.repair)
        self.undo = button("Rückgängig", self.restore, style="quiet")
        rows.addStretch()
        self.status = label("", "muted")
        button("STL-Kopie speichern", self.save, style="export")

    def refresh(self):
        item = self.owner.items.get(self.owner.active, {})
        if "model" not in item:
            self.hide()
            return
        self.show()
        data, size, ext = item["model"]
        self.size.setText(" × ".join(f"{n:.5g}" for n in size) + " mm")
        bed = " × ".join(map(str, self.bedsize))
        ok = all(a <= b + 1e-5 for a, b in zip(size, self.bedsize))
        self.fit.setText(
            ("Passt auf " if ok else "Zu groß für ")
            + bed
            + " mm\nXYZ · 1 Modelleinheit = 1 mm"
        )
        stats = item.get("stats")
        if stats:
            state = "Wasserdicht" if stats["sealed"] else "Netzfehler"
            if not stats["consistent"]:
                state += " · Normalen prüfen"
            volume = "–" if stats["volume"] is None else f"{stats['volume']:.3g} cm³"
            self.report.setText(
                f"{state}\n{stats['open']} offene Kanten  ·  {stats['bad']} mehrfach belegt\nVolumen   {volume}     ·     Überhang   {stats['overhang']:.1f} %"
            )
            self.check.hide()
        else:
            self.report.setText("Offene Kanten, Volumen und Überhänge prüfen")
            self.check.show()
        self.heat.setChecked(item.get("heat", False))
        self.owner.view.heat = self.heat.isChecked()
        self.owner.view.floor = -float(size[2] / size.max()) / 2
        self.owner.view.update()
        self.undo.setEnabled(bool(item.get("history")))
        self.status.setText("In Bearbeitung …" if self.task else item.get("notice", ""))
        self.widget().setEnabled(not self.task)

    def heatmap(self):
        self.owner.items[self.owner.active]["heat"] = self.heat.isChecked()
        self.refresh()

    def change_bed(self):
        value, ok = QInputDialog.getText(
            self,
            "Druckbett",
            "Breite × Tiefe × Höhe in mm",
            text=" x ".join(map(str, self.bedsize)),
        )
        if ok:
            try:
                dims = [int(n) for n in value.lower().replace("×", "x").split("x")]
                if len(dims) != 3 or not all(0 < n <= 100000 for n in dims):
                    raise ValueError()
                self.bedsize = dims
                self.refresh()
            except ValueError:
                QMessageBox.warning(
                    self,
                    "Druckbett",
                    "Drei positive ganze Zahlen eingeben, z. B. 220 x 220 x 250.",
                )

    def scale(self):
        value, ok = QInputDialog.getDouble(
            self, "Größe ändern", "Gleichmäßig skalieren (%)", 100, 0.01, 100000, 2
        )
        if ok and value != 100:
            self.launch(value / 100)

    def repair(self):
        if (
            QMessageBox.question(
                self,
                "Netz reparieren",
                "Doppelte und entartete Dreiecke entfernen, Normalen ausrichten und ebene Löcher schließen? Auch beabsichtigte Öffnungen können geschlossen werden. Prüfe danach die Vorschau.",
            )
            == QMessageBox.Yes
        ):
            self.launch("repair")

    def save(self):
        src = Path(self.owner.active)
        dest, _ = QFileDialog.getSaveFileName(
            self,
            "STL-Kopie speichern",
            str(src.with_name(src.stem + "-print.stl")),
            "STL (*.stl)",
        )
        if dest:
            path = Path(dest)
            if path.resolve() in [Path(p).resolve() for p in self.owner.items]:
                QMessageBox.warning(
                    self, "Export", "Bitte einen neuen Dateinamen wählen."
                )
                return
            self.launch(path)

    def launch(self, action):
        if self.task:
            return
        self.task = Task(self.owner.items[self.owner.active], action)
        self.task.result.connect(self.receive)
        self.task.finished.connect(self.finished)
        self.refresh()
        self.task.start()

    def receive(self, result, error):
        item = self.task.item
        if error:
            item["notice"] = error[:150]
        elif result is None:
            item["notice"] = "STL gespeichert · " + self.task.action.name
        else:
            model, stats = result
            if self.task.action != "check":
                history = item.setdefault("history", [])
                history.append((item["model"], item.get("stats")))
                while (
                    len(history) > 4
                    or sum(entry[0][0].nbytes for entry in history) > 256 * 1024**2
                    and len(history) > 1
                ):
                    history.pop(0)
                    item["older"] = True
                item["model"] = model
                item["modified"] = True
            item["stats"] = stats
            item["notice"] = (
                "Vorschau geändert · Als Kopie speichern"
                if item.get("modified")
                else ""
            )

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
        item["model"], item["stats"] = item["history"].pop()
        item["modified"] = bool(item["history"]) or item.get("older", False)
        item["notice"] = "Änderung zurückgenommen"
        self.owner.display()
