"""Orthographic picking in normalized model space. Loaded on the first measurement."""

import numpy as np


def pick(data, rotation, xy, scale, section_z):
    """Intersect the visible mesh, then snap within a logical pixel radius."""
    best = -2.0
    triangle = None
    # Bound temporary projection memory even on large STL files.
    for start in range(0, len(data), 32768):
        xyz = data[start : start + 32768, :, :3]
        projected = xyz @ rotation
        x, y = (projected[:, :, :2] - xy).transpose(2, 0, 1)
        weights = x * np.roll(y, -1, axis=1) - y * np.roll(x, -1, axis=1)
        total = weights.sum(axis=1)
        inside = (total != 0) & ((weights.min(axis=1) >= 0) | (weights.max(axis=1) <= 0))
        if not inside.any():
            continue
        barycentric = np.roll(weights[inside], -1, axis=1) / total[inside, None]
        hits = (xyz[inside] * barycentric[:, :, None]).sum(axis=1)
        depth = hits @ rotation[:, 2]
        depth[(hits[:, 2] > section_z) | (depth > 2)] = -np.inf
        index = depth.argmax()
        if depth[index] > best:
            best = depth[index]
            triangle = xyz[inside][index]
            hit = hits[index]
    if triangle is None:
        return None

    def nearest(points, radius):
        distances = np.linalg.norm((points - hit) @ rotation[:, :2], axis=1) * scale
        distances[points[:, 2] > section_z] = np.inf
        index = distances.argmin()
        if distances[index] <= radius:
            return points[index].copy()

    vertex = nearest(triangle, 9)
    if vertex is not None:
        return vertex, "Punkt"
    edges = np.roll(triangle, -1, axis=0) - triangle
    vectors = edges @ rotation[:, :2]
    lengths = (vectors * vectors).sum(axis=1)
    along = (((hit - triangle) @ rotation[:, :2]) * vectors).sum(axis=1)
    fraction = np.clip(along / np.maximum(lengths, 1e-30), 0, 1)
    edge = nearest(triangle + fraction[:, None] * edges, 6)
    if edge is not None:
        return edge, "Kante"
    return hit, "Fläche"


def distance(first, second, span):
    delta = (second - first) * span
    return np.linalg.norm(delta), delta


def measure_at(view, position):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QMatrix4x4

    offset = position - view.pan - QPointF(view.width() / 2, view.height() / 2)
    scale = view.zoom * min(view.width(), view.height())
    rotation = QMatrix4x4()
    rotation.rotate(view.rot)
    result = pick(
        view.data,
        np.array(rotation.data()).reshape(4, 4)[:3, :3],
        np.array([offset.x(), -offset.y()]) / scale,
        scale,
        view.floor * (1 - 2 * view.section) if view.section < 1 else 2.0,
    )
    if result is not None:
        if len(view.points) == 2:
            view.points.clear()
        view.points.append(result)
        view.update()


def draw_measurement(view):
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QPainter, QPen, QVector3D

    from .i18n import number, tr

    painter = QPainter(view)
    painter.setRenderHint(QPainter.Antialiasing)
    dark = QColor("#111926")
    cyan = QColor("#5ae6ec")
    center = view.pan + QPointF(view.width() / 2, view.height() / 2)
    scale = view.zoom * min(view.width(), view.height())
    markers = []
    for point, kind in view.points:
        rotated = view.rot.rotatedVector(QVector3D(*point))
        markers.append(center + QPointF(rotated.x(), -rotated.y()) * scale)
    if len(markers) == 2:
        for color, width in [(dark, 5), (cyan, 2)]:
            painter.setPen(QPen(color, width))
            painter.drawLine(*markers)
    painter.setPen(QPen(dark, 2))
    painter.setBrush(cyan)
    for marker in markers:
        painter.drawEllipse(marker, 5, 5)

    lines = [tr("Ersten Punkt wählen")]
    if len(markers) == 1:
        lines = [tr(view.points[0][1]) + "  ·  " + tr("Zweiten Punkt wählen")]
    elif len(markers) == 2:
        (a, first), (b, second) = view.points
        length, delta = distance(a, b, view.model_span)
        lines = [
            f"{tr('Abstand')}  {number(length, '.3f')} mm   ·   {tr(first)} → {tr(second)}",
            "    ".join(f"Δ{axis} {number(value, '.3f')}" for axis, value in zip("XYZ", delta))
            + " mm",
        ]
    lines.append(tr("Messung löschen") + "  [Del]   ·   Esc" if markers else "Esc")
    metrics = painter.fontMetrics()
    height = metrics.height() + 4
    width = max(map(metrics.horizontalAdvance, lines)) + 28
    box = QRectF(14, view.height() - len(lines) * height - 30, width, len(lines) * height + 16)
    painter.setPen(Qt.NoPen)
    painter.setBrush(dark)
    painter.drawRoundedRect(box, 8, 8)
    for i, line in enumerate(lines):
        painter.setPen(cyan if i == 0 else QColor("#e6edf6"))
        painter.drawText(
            box.adjusted(14, 8 + height * i, 0, 0), Qt.AlignLeft | Qt.AlignTop, line
        )
    painter.end()
