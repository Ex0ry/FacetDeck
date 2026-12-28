"""Build a display mesh from independent translations in the source model's units."""

import numpy as np


def _bounds(model, group, offset):
    data, size, _ = model
    _, start, stop = group
    if not 0 <= start < stop <= len(data):
        raise ValueError("Invalid part range")
    points = data[start:stop, :, :3]
    scale = float(size.max())
    low = points.min(axis=(0, 1)).astype(float) * scale
    high = points.max(axis=(0, 1)).astype(float) * scale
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


def align(model, groups, offsets, index, ref, mode):
    """Return an absolute offset from the original part, independent of camera or visibility."""
    if mode == "reset":
        return (0.0, 0.0, 0.0)
    low, high = _bounds(model, groups[index], (0, 0, 0))
    if mode == "bed":
        return (*offsets[index][:2], float(-model[1][2] / 2 - low[2]))
    if mode not in ("center", "stack", "beside") or ref == index:
        raise ValueError("Invalid alignment")
    other_low, other_high = _bounds(model, groups[ref], offsets[ref])
    delta = (other_low + other_high - low - high) / 2
    if mode == "stack":
        delta[2] = other_high[2] - low[2]
    elif mode == "beside":
        delta[0] = other_high[0] + 2 - low[0]
        delta[2] = other_low[2] - low[2]
    return tuple(map(float, delta))
