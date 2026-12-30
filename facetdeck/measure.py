"""Orthographic picking in normalized model space. Loaded on the first measurement."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from weakref import ref

import numpy as np

_BATCH = 32768
_GROUP = 256
# Only one build can hold large sorting buffers at a time. Queued work holds
# a weak reference to the mesh so tab changes cannot keep evicted models alive.
_builder = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pick")


def _build_index(source, cancelled):
    data = source()
    if data is None or cancelled.is_set():
        return None

    # Morton order puts nearby centroids together even for shuffled STL records.
    # Input XYZ is normalized to [-0.5, 0.5]. Quantization affects locality only.
    spread = np.zeros(256, dtype=np.uint32)
    values = np.arange(256, dtype=np.uint32)
    for bit in range(8):
        spread |= ((values >> bit) & 1) << (3 * bit)
    keys = np.empty(len(data), dtype=np.uint32)
    for start in range(0, len(data), _BATCH):
        if cancelled.is_set():
            return None
        centers = data[start : start + _BATCH, :, :3].mean(axis=1)
        x, y, z = np.clip((centers + 0.5) * 255, 0, 255).astype(np.uint8).T
        keys[start : start + _BATCH] = spread[x] | (spread[y] << 1) | (spread[z] << 2)
    order = np.argsort(keys, kind="stable").astype(np.int32)
    del keys
    groups = (len(order) + _GROUP - 1) // _GROUP
    bounds = np.empty((groups, 2, 3), dtype=np.float64)
    for start in range(0, len(order), _BATCH):
        if cancelled.is_set():
            return None
        xyz = data[order[start : start + _BATCH], :, :3].reshape(-1, 3)
        starts = np.arange(0, len(xyz), 3 * _GROUP)
        boxes = bounds[start // _GROUP : start // _GROUP + len(starts)]
        boxes[:, 0] = np.minimum.reduceat(xyz, starts)
        boxes[:, 1] = np.maximum.reduceat(xyz, starts)
    low, high = bounds.transpose(1, 0, 2)
    return order, (low + high) / 2, (high - low) / 2


def clear_pick(view):
    job = getattr(view, "_pick_job", None)
    if job is not None:
        _, cancelled, future = job
        cancelled.set()
        future.cancel()
        view._pick_job = None


def prepare_pick(view):
    """Start indexing immutable geometry without calling Qt in the worker."""
    data = view.data
    job = getattr(view, "_pick_job", None)
    if job is not None and job[0]() is data and data is not None:
        return
    clear_pick(view)
    if data is not None and len(data) >= _BATCH:
        source = ref(data)
        cancelled = Event()
        view._pick_job = source, cancelled, _builder.submit(_build_index, source, cancelled)


def _candidates(view, rotation, xy):
    prepare_pick(view)
    job = getattr(view, "_pick_job", None)
    if job is None or not job[2].done():
        return None
    future = job[2]
    if future.exception() is not None:
        return None
    order, centers, radii = future.result()
    axes = rotation[:, :2]
    # Project the half-extents conservatively. Include boundary hits and keep
    # original draw order for coincident faces and shared edges.
    overlap = np.abs(centers @ axes - xy) <= radii @ np.abs(axes) + 1e-12
    groups = np.flatnonzero(overlap.all(axis=1))
    if len(groups) * _GROUP >= len(order) // 2:
        return None
    offsets = (groups[:, None] * _GROUP + np.arange(_GROUP)).ravel()
    return np.sort(order[offsets[offsets < len(order)]])


def _intersect(data, rotation, xy, section_z, candidates=None):
    """Return original triangle index and exact intersection before snapping."""
    best = -2.0
    result = None
    count = len(data) if candidates is None else len(candidates)
    for start in range(0, count, _BATCH):
        batch = slice(start, start + _BATCH)
        indices = batch if candidates is None else candidates[batch]
        xyz = data[indices, :, :3]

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
            offset = np.flatnonzero(inside)[index]
            face = start + offset if candidates is None else indices[offset]
            result = int(face), hits[index]
    return result


def pick(data, rotation, xy, scale, section_z, *, candidates=None, cap=True):
    """Intersect the visible mesh, then snap within a logical pixel radius."""
    result = _intersect(data, rotation, xy, section_z, candidates)
    if result is None:
        return None
    face, hit = result
    triangle = data[face, :, :3]
    # Looking down through a cut, an exit face is behind the stencil-filled
    # section plane. Measure on the visible cap rather than snapping to the floor.
    direction = rotation[:, 2]
    if cap and section_z < 1 and direction[2] > 1e-7 and data[face, 0, 3:] @ direction < -1e-7:
        on_plane = hit + direction * ((section_z - hit[2]) / direction[2])
        if np.max(np.abs(on_plane)) <= 0.500001:
            return on_plane, "Fläche"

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


def _query(view, position):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QMatrix4x4

    offset = position - view.pan - QPointF(view.width() / 2, view.height() / 2)
    scale = view.zoom * min(view.width(), view.height())
    rotation = QMatrix4x4()
    rotation.rotate(view.rot)
    rotation = np.array(rotation.data()).reshape(4, 4)[:3, :3]
    xy = np.array([offset.x(), -offset.y()]) / scale
    section_z = view.floor * (1 - 2 * view.section) if view.section < 1 else 2.0
    return rotation, xy, scale, section_z, _candidates(view, rotation, xy)


def pick_face(view, position):
    """Return the original index of the nearest visible triangle at a logical pixel."""
    if view.data is None:
        return None
    rotation, xy, _, section_z, candidates = _query(view, position)
    result = _intersect(view.data, rotation, xy, section_z, candidates)
    return result[0] if result is not None else None


def measure_at(view, position):
    if view.data is None:
        return
    rotation, xy, scale, section_z, candidates = _query(view, position)
    result = pick(
        view.data,
        rotation,
        xy,
        scale,
        section_z,
        candidates=candidates,
        cap=not getattr(view, "wire", False),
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
