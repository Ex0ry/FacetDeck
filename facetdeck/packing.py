"""Deterministic rectangular print-bed packing, without loading external files."""

import numpy as np

from facetdeck.models import MAX_PARTS, prepare

INVALID = "Ungültige Druckbett- oder Teiledaten."
NO_FIT = "Keine passende Anordnung auf diesem Druckbett gefunden."


def _points(model):
    data, size, _ = model
    if (
        data.ndim != 3
        or data.shape[1:] != (3, 6)
        or not len(data)
        or np.shape(size) != (3,)
        or not np.isfinite(size).all()
        or np.min(size) < 0
        or np.max(size) <= 0
    ):
        raise ValueError(INVALID)
    return data[:, :, :3].astype(float) * np.max(size)


def combine(models, names):
    """Treat each loaded tab as a separate part, centered in a shared mm frame."""
    if not 1 <= len(models) <= MAX_PARTS or len(names) != len(models):
        raise ValueError(INVALID)
    parts = []
    groups = []
    start = 0
    for model, name in zip(models, names, strict=True):
        points = _points(model)
        parts.append(points)
        end = start + len(points)
        groups.append((str(name), start, end))
        start = end
    return prepare(np.concatenate(parts), "stl"), groups


def file_plate(models, names, bedsize):
    """Place whole files in one centered mesh without rebuilding their normals."""
    if not 1 <= len(models) <= MAX_PARTS or len(names) != len(models):
        raise ValueError(INVALID)
    gap = 3.0
    sizes = {i: tuple(model[1][:2]) for i, model in enumerate(models)}
    width, depth = (n - 2 * gap for n in bedsize[:2])
    layout = _layout(sizes, width, depth, gap, prefer_row=True)
    if layout is None:
        # Show all parts even on a small bed. The inspector flags oversized plates.
        layout = _row(sizes, gap)
    origins = []
    span = np.zeros(3)
    for i, (_, size, _) in enumerate(models):
        turn, x, y = layout[i]
        extent = size[[1, 0, 2]] if turn else size
        corner = np.array([x, y, 0.0])
        origins.append(corner + extent / 2)
        span = np.maximum(span, corner + extent)

    # Each input is centered and normalized. Write into a single output buffer.
    output = np.empty((sum(len(m[0]) for m in models), 3, 6), dtype="f4")
    groups = []
    start = 0
    for i, (data, size, _) in enumerate(models):
        stop = start + len(data)
        dest = output[start:stop]
        if layout[i][0]:
            # Rotate both positions and normals by +90° about Z.
            for axis in (0, 3):
                np.negative(data[:, :, axis + 1], out=dest[:, :, axis])
                dest[:, :, axis + 1] = data[:, :, axis]
                dest[:, :, axis + 2] = data[:, :, axis + 2]
        else:
            dest[:] = data
        dest[:, :, :3] *= size.max() / span.max()
        dest[:, :, :3] += (origins[i] - span / 2) / span.max()
        groups.append((str(names[i]), start, stop))
        start = stop
    return (output, span, "stl"), groups


def _split(free, x, y, w, h):
    # MaxRects: each remaining rectangle is empty, but rectangles may overlap.
    kept, fragments = [], []
    for left, bottom, right, top in free:
        if right <= x or top <= y or left >= x + w or bottom >= y + h:
            kept.append((left, bottom, right, top))
            continue
        if left < x:
            fragments.append((left, bottom, x, top))
        if bottom < y:
            fragments.append((left, bottom, right, y))
        if x + w < right:
            fragments.append((x + w, bottom, right, top))
        if y + h < top:
            fragments.append((left, y + h, right, top))
    for a, b, c, d in sorted(set(fragments), key=lambda r: (r[0], r[1], -r[2], -r[3])):
        if not any(l <= a and m <= b and r >= c and t >= d for l, m, r, t in kept):
            kept.append((a, b, c, d))
    return kept


def _arrange(parts, width, depth, gap, by_area, bottom_first):
    def priority(i):
        w, h = parts[i]
        return (w * h, max(w, h)) if by_area else (max(w, h), w * h)

    free = [(0.0, 0.0, width + gap, depth + gap)]
    result = {}
    for i in sorted(parts, key=priority, reverse=True):
        w, h = parts[i]
        best = None
        for x, y, right, top in free:
            for a, b, turn in ((w, h, False), (h, w, True)):
                dx, dy = right - x - a - gap, top - y - b - gap
                if min(dx, dy) < -1e-5:
                    continue
                rank = (y + b, x) if bottom_first else (min(dx, dy), max(dx, dy))
                candidate = (rank, turn, x, y, a, b)
                if best is None or candidate < best:
                    best = candidate
        if best is None:
            return None
        _, turn, x, y, a, b = best
        result[i] = (turn, x, y)
        free = _split(free, x, y, a + gap, b + gap)
    return result


def _row(parts, gap):
    result = {}
    x = 0.0
    for i, (w, _) in parts.items():
        result[i] = (False, x, 0.0)
        x += w + gap
    return result


def _layout(parts, width, depth, gap, prefer_row):
    if (
        prefer_row
        and sum(w + gap for w, _ in parts.values()) <= width + gap + 1e-5
        and max(h for _, h in parts.values()) <= depth + 1e-5
    ):
        # Keep labeled samples and short selections in their original order.
        return _row(parts, gap)
    for by_area, bottom_first in ((True, False), (False, False), (True, True), (False, True)):
        result = _arrange(parts, width, depth, gap, by_area, bottom_first)
        if result is not None:
            return result
    return None


def _place(block, turn, x, y):
    if turn:
        block[:, :, :2] = block[:, :, [1, 0]]
        block[:, :, 0] *= -1
    block += np.array([x, y, 0]) - block.min(axis=(0, 1))


def pack(model, groups, visible, bedsize, gap, *, prefer_row=False):
    """Align visible parts on Z=0 using XY envelopes and gap on all four borders.

    The output is recentered as a whole; hidden geometry retains its source pose in
    the shared frame. Use assembly.compose for the visible-only preview/export.
    """
    if (
        not 1 <= len(groups) <= MAX_PARTS
        or len(groups) != len(visible)
        or not any(visible)
        or np.shape(bedsize) != (3,)
        or not np.isfinite(bedsize).all()
        or min(bedsize) <= 0
        or not np.isfinite(gap)
        or gap < 0
    ):
        raise ValueError(INVALID)
    points = _points(model)
    width, depth, height = map(float, bedsize)
    parts = {}
    cursor = 0
    for i, (_, start, stop) in enumerate(groups):
        if (
            not isinstance(start, (int, np.integer))
            or not isinstance(stop, (int, np.integer))
            or start != cursor
            or not start < stop <= len(points)
        ):
            raise ValueError(INVALID)
        cursor = stop
        if visible[i]:
            w, h, z = np.ptp(points[start:stop], axis=(0, 1))
            if z > height + 1e-5 or min(w, h) <= 0:
                raise ValueError(NO_FIT)
            parts[i] = (float(w), float(h))
    if cursor != len(points):
        raise ValueError(INVALID)
    width -= 2 * gap
    depth -= 2 * gap
    if width <= 0 or depth <= 0:
        raise ValueError(NO_FIT)
    result = _layout(parts, width, depth, gap, prefer_row)
    if result is None:
        raise ValueError(NO_FIT)
    for i, (turn, x, y) in result.items():
        _, start, stop = groups[i]
        _place(points[start:stop], turn, x - width / 2, y - depth / 2)
    return prepare(points, model[2]), list(groups)
