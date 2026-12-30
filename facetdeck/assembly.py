"""Build a display mesh from independent translations in the source model's units."""

import numpy as np


def _bounds(model, group, offset):
    data, size, _ = model
    _, start, stop = group
    if not 0 <= start < stop <= len(data):
        raise ValueError("Invalid part range")
    points = data[start:stop, :, :3]
    scale = float(size.max())
    # Per-axis reductions avoid the slower three-column strided reduction on large meshes.
    if len(points) >= 128:
        low = np.array([points[:, :, i].min() for i in range(3)], dtype=float)
        high = np.array([points[:, :, i].max() for i in range(3)], dtype=float)
    else:
        low = points.min(axis=(0, 1)).astype(float)
        high = points.max(axis=(0, 1)).astype(float)
    low *= scale
    high *= scale
    return low + offset, high + offset


def compose(model, groups, visible, offsets, colors):
    """Keep triangle order and normals while fitting the visible parts into one viewport."""
    data, size, ext = model
    parts = [
        (group, shift, color)
        for group, show, shift, color in zip(groups, visible, offsets, colors, strict=True)
        if show
    ]
    if not parts:
        raise ValueError("No visible parts")
    bounds = [_bounds(model, group, offset) for group, offset, _ in parts]
    low = np.min([b[0] for b in bounds], axis=0)
    high = np.max([b[1] for b in bounds], axis=0)
    span = high - low
    if not np.isfinite(span).all() or span.max() <= 0:
        raise ValueError("Invalid assembly dimensions")
    center = low + span / 2
    count = sum(stop - start for (_, start, stop), _, _ in parts)
    output = np.empty((count, 3, 6), dtype="f4")
    tint = np.empty((count, 3), dtype="f4")
    cursor = 0
    for (_, start, stop), offset, color in parts:
        dest = slice(cursor, cursor + stop - start)
        # Work in double precision before normalizing, including after a large translation.
        points = data[start:stop, :, :3].astype(float)
        points *= size.max()
        points += offset - center
        output[dest, :, :3] = points / span.max()
        output[dest, :, 3:] = data[start:stop, :, 3:]
        tint[dest] = color
        cursor += stop - start
    return (output, span, ext), tint


def picked_part(groups, visible, triangle):
    """Map a face in compose's packed order, skipping hidden source ranges."""
    for index, ((_, start, stop), show) in enumerate(zip(groups, visible, strict=True)):
        if show:
            if 0 <= triangle < stop - start:
                return index
            triangle -= stop - start
    raise ValueError("Invalid visible face")


def align(model, groups, offsets, index, ref, mode, *, axis=None, gap=None):
    """Return an absolute offset from the original part, independent of camera or visibility."""
    if mode == "reset":
        return (0.0, 0.0, 0.0)
    low, high = _bounds(model, groups[index], (0, 0, 0))
    if mode == "bed":
        return (*offsets[index][:2], float(-model[1][2] / 2 - low[2]))
    if gap is None:
        gap = 2 if mode == "beside" else 0
    if ref == index or ref is None or gap < 0 or not np.isfinite(gap):
        raise ValueError("Invalid alignment")
    other_low, other_high = _bounds(model, groups[ref], offsets[ref])
    delta = (other_low + other_high - low - high) / 2
    if axis is not None:
        if axis not in (0, 1, 2):
            raise ValueError("Invalid axis")
        if mode == "min":
            delta[axis] = other_low[axis] - low[axis]
        elif mode == "max":
            delta[axis] = other_high[axis] - high[axis]
        elif mode != "center":
            raise ValueError("Invalid alignment")
        result = list(offsets[index])
        result[axis] = float(delta[axis])
        return tuple(result)
    if mode == "stack":
        delta[2] = other_high[2] - low[2] + gap
    elif mode == "beside":
        delta[0] = other_high[0] + gap - low[0]
        delta[2] = other_low[2] - low[2]
    elif mode != "center":
        raise ValueError("Invalid alignment")
    return tuple(map(float, delta))
