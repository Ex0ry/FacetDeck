"""Orthographic region selection for a new fit-test plate."""

from math import ceil

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QRegion
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from facetdeck.i18n import number, tr
from facetdeck.viewport import View


class SelectionOverlay(QWidget):
    """Keep the marquee independent of the OpenGL framebuffer and its depth buffer."""

    def __init__(self, view):
        super().__init__(view)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setStyleSheet("background:transparent")

    def paintEvent(self, event):
        view = self.parentWidget()
        r = view.crop
        if r is None or r.isEmpty():
            return
        scale = view.scale_mm()
        rect = QRectF(r.x(), -r.bottom(), r.width(), r.height())
        rect = QRectF(rect.topLeft() * scale, rect.bottomRight() * scale).translated(
            view.origin()
        )
        with QPainter(self) as painter:
            painter.setClipRegion(QRegion(self.rect()) - QRegion(rect.toAlignedRect()))
            painter.fillRect(self.rect(), QColor(10, 12, 16, 143))
            painter.setClipping(False)
            painter.fillRect(rect, QColor(255, 171, 106, 23))
            painter.setPen(QPen(QColor("#ffac72"), 2))
            painter.drawRect(rect)
            for corner in (
                rect.topLeft(),
                rect.topRight(),
                rect.bottomLeft(),
                rect.bottomRight(),
            ):
                painter.fillRect(
                    QRectF(corner.x() - 3, corner.y() - 3, 6, 6), QColor("#ffe0c9")
                )


class RegionView(View):
    changed = Signal()

    def __init__(self, model):
        super().__init__()
        self.data, self.size_mm, _ = model
        self.model_span = float(max(self.size_mm))
        self.floor = -float(self.size_mm[2]) / self.model_span / 2
        self.anchor = None
        self.crop = None
        self.overlay = SelectionOverlay(self)
        self.setCursor(Qt.CrossCursor)
        self.setMinimumSize(360, 330)

    def select_plane(self, plane):
        from facetdeck.fit_samples import PLANES

        self.plane = plane
        x, y, z = (float(self.size_mm[i]) for i in PLANES[plane])
        self.depth = z
        self.full = QRectF(-x / 2, -y / 2, x, y)
        self.crop = QRectF(self.full)
        self.home(plane)
        self.changed.emit()

    def scale_mm(self):
        return self.zoom * min(self.width(), self.height()) / self.model_span

    def fit(self):
        # Axis-aligned views already have exact projected bounds, including on large meshes.
        if self.data is None:
            super().fit()
            return
        self.pan = QPointF()
        pixels_per_mm = 0.8 * min(
            self.width() / max(self.full.width(), 1e-6),
            self.height() / max(self.full.height(), 1e-6),
        )
        self.zoom = pixels_per_mm * self.model_span / max(1, min(self.width(), self.height()))
        self.update()

    def origin(self):
        return QPointF(self.width() / 2, self.height() / 2) + self.pan

    def model_point(self, pos):
        xy = (pos - self.origin()) / self.scale_mm()
        return QPointF(xy.x(), -xy.y())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.overlay.setGeometry(self.rect())

    def update(self):
        super().update()
        if hasattr(self, "overlay"):
            self.overlay.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.anchor = self.model_point(event.position())
        else:
            super().mousePressEvent(event)

    def _drag(self, pos):
        rect = QRectF(self.anchor, self.model_point(pos)).normalized()
        self.crop = rect.intersected(self.full)
        self.changed.emit()
        self.overlay.update()

    def mouseMoveEvent(self, event):
        if self.anchor is not None:
            self._drag(event.position())
        elif event.buttons() & (Qt.RightButton | Qt.MiddleButton):
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.anchor is not None and event.button() == Qt.LeftButton:
            self._drag(event.position())
            self.anchor = None


class FitDialog(QDialog):
    def __init__(self, parent, model):
        super().__init__(parent)
        self.setWindowTitle(tr("Passprobe"))
        self.resize(990, 650)
        self.setObjectName("paper")
        self.setStyleSheet("""
            QDialog#paper, QDialog#paper QCheckBox {background:#1d1e23}
            QWidget#paper QLabel#dimension {font:600 11pt 'Segoe UI'; color:#ffbf91}
            QWidget#paper QPushButton#export:disabled {background:#393940; color:#a0a0a8}
        """)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        left = QVBoxLayout()
        outer.addLayout(left, 1)
        bar = QHBoxLayout()
        bar.setContentsMargins(16, 12, 16, 6)
        left.addLayout(bar)
        self.view = RegionView(model)
        self.planes = QButtonGroup(self)
        for plane in ("Oben", "Vorne", "Rechts"):
            button = QPushButton(tr(plane))
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setObjectName("mode")
            button.setMinimumWidth(76)
            button.clicked.connect(lambda checked=False, p=plane: self.orient(p))
            self.planes.addButton(button)
            bar.addWidget(button)
        self.planes.buttons()[0].setChecked(True)
        bar.addStretch()
        reset = QPushButton(tr("Zurücksetzen"))
        reset.setAutoDefault(False)
        reset.clicked.connect(lambda: self.orient(self.view.plane))
        bar.addWidget(reset)
        left.addWidget(self.view, 1)
        info = QLabel(tr("Links aufziehen  ·  Rechts verschieben  ·  Rad zoomen"))
        info.setObjectName("caption")
        info.setWordWrap(True)
        info.setAlignment(Qt.AlignCenter)
        info.setContentsMargins(8, 6, 8, 14)
        left.addWidget(info)
        sidebar = QWidget()
        sidebar.setObjectName("paper")
        sidebar.setFixedWidth(330)
        outer.addWidget(sidebar)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(scroll, 1)
        side = QWidget()
        side.setObjectName("paper")
        scroll.setWidget(side)
        rows = QVBoxLayout(side)
        rows.setContentsMargins(20, 18, 20, 0)
        rows.setSpacing(8)

        def label(text, style="muted"):
            widget = QLabel(text)
            widget.setObjectName(style)
            widget.setWordWrap(True)
            rows.addWidget(widget)
            return widget

        def field(minimum, maximum, value, step):
            widget = QDoubleSpinBox()
            widget.setRange(minimum, maximum)
            widget.setSingleStep(step)
            widget.setSuffix(" mm")
            widget.setValue(value)
            widget.valueChanged.connect(self.validate)
            return widget

        label(tr("Passprobe"), "heading")
        label(
            tr("Rechteck auf dem Modell aufziehen. Die gewählte Ansicht liegt beim Druck oben.")
        )
        self.dimensions = label("", "dimension")
        label(tr("Tiefe ab Vorderseite"), "subhead")
        depth = QHBoxLayout()
        rows.addLayout(depth)
        self.near = field(0, 1, 0, 0.5)
        self.far = field(0, 1, 1, 0.5)
        self.near.setAccessibleName(tr("Starttiefe"))
        self.far.setAccessibleName(tr("Endtiefe"))
        depth.addWidget(self.near)
        depth.addWidget(QLabel("–"))
        depth.addWidget(self.far)
        rows.addSpacing(5)
        label(tr("Spiel pro Seite"), "subhead")
        label(tr("Positive Werte erweitern Öffnungen und verkleinern Außenmaße."))
        grid = QGridLayout()
        rows.addLayout(grid)
        self.values = []
        for index, value in enumerate((0.1, 0.2, 0.3)):
            choice = QCheckBox(tr("Variante {n}").format(n=index + 1))
            choice.setChecked(True)
            amount = field(-1, 1, value, 0.05)
            amount.setAccessibleName(choice.text())
            choice.toggled.connect(amount.setEnabled)
            choice.toggled.connect(self.validate)
            grid.addWidget(choice, index, 0)
            grid.addWidget(amount, index, 1)
            self.values.append((choice, amount))
        self.reference = QCheckBox(tr("Originalmaß hinzufügen"))
        self.reference.toggled.connect(self.validate)
        rows.addWidget(self.reference)
        self.labels = QCheckBox(tr("Gravur auf Abreißlasche"))
        self.labels.setChecked(True)
        rows.addWidget(self.labels)
        label(tr("Bei Spiel werden Schrägen in Schritten bis 0,1 mm nachgebildet."))
        rows.addStretch()
        rows = QVBoxLayout()
        rows.setContentsMargins(20, 0, 20, 18)
        rows.setSpacing(8)
        layout.addLayout(rows)
        self.warning = label("", "warning")
        self.create = QPushButton(tr("Passprobe erstellen"))
        self.create.setObjectName("export")
        self.create.clicked.connect(self.accept)
        rows.addWidget(self.create)
        cancel = QPushButton(tr("Abbrechen"))
        cancel.clicked.connect(self.reject)
        rows.addWidget(cancel)
        self.view.changed.connect(self.validate)
        self.orient("Oben")
        QTimer.singleShot(0, self.view.fit)

    def orient(self, plane):
        self.view.select_plane(plane)
        for field in (self.near, self.far):
            field.setMaximum(ceil(round(self.view.depth, 5) * 100) / 100)
        self.near.setValue(0)
        self.far.setValue(self.far.maximum())
        self.validate()

    def parameters(self):
        r = self.view.crop
        bounds = (r.left(), r.top(), r.right(), r.bottom(), self.near.value(), self.far.value())
        values = [0.0] if self.reference.isChecked() else []
        values.extend(amount.value() for check, amount in self.values if check.isChecked())
        return self.view.plane, bounds, values, self.labels.isChecked()

    def validate(self):
        if self.view.crop is None:
            return
        _, bounds, values, _ = self.parameters()
        size = [bounds[2] - bounds[0], bounds[3] - bounds[1], bounds[5] - bounds[4]]
        self.dimensions.setText(" × ".join(number(max(n, 0), ".2f") for n in size) + " mm")
        message = ""
        if min(size) <= 0:
            message = tr("Bereich und Tiefe prüfen.")
        elif not values or len(set(values)) != len(values):
            message = tr(
                "Mindestens eine Variante wählen. Werte dürfen sich nicht wiederholen."
            )
        self.warning.setText(message)
        self.warning.setVisible(bool(message))
        self.create.setEnabled(not message)
