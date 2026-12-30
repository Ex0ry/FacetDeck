"""Common-scale revision overlays and worker-side solid differences in model units."""

from dataclasses import dataclass

import numpy as np

MAX_TRIANGLES = 500_000
TOO_COMPLEX = "Die Modelle sind für die Volumenberechnung zu komplex."
INVALID = "Für die Differenz sind zwei geschlossene Volumenkörper erforderlich."
FAILED = "Die Volumendifferenz konnte nicht berechnet werden."


@dataclass
class Comparison:
    a: np.ndarray
    b: np.ndarray
    added: np.ndarray
    removed: np.ndarray
    scale: float
    size_a: tuple
    size_b: tuple
    volume_a: float | None = None
    volume_b: float | None = None
    added_volume: float | None = None
    removed_volume: float | None = None
    error: str = ""


def _frame(model_a, model_b, original):
    size_a, size_b = model_a[1], model_b[1]
    delta = np.zeros(3)
    if original:
        a = getattr(size_a, "origin", None)
        b = getattr(size_b, "origin", None)
        if a is None or b is None:
            raise ValueError("Die ursprüngliche Position fehlt.")
        delta = np.asarray(b, dtype=float) - a
    # Subtract large world coordinates before adding small local displacements.
    low = np.minimum(-size_a / 2, delta - size_b / 2)
    high = np.maximum(size_a / 2, delta + size_b / 2)
    center = (low + high) / 2
    return -center, delta - center, float((high - low).max())


def _display(model, offset, scale):
    data, size, _ = model
    if size.max() == scale and not np.any(offset):
        return data
    result = data.copy()
    result[:, :, :3] *= size.max() / scale
    result[:, :, :3] += offset / scale
    return result


def overlay(model_a, model_b, *, original=False):
    """Build the shared display frame without requiring a valid solid."""
    offset_a, offset_b, scale = _frame(model_a, model_b, original)
    empty = np.empty((0, 3, 6), dtype="f4")
    return Comparison(
        _display(model_a, offset_a, scale),
        _display(model_b, offset_b, scale),
        empty,
        empty,
        scale,
        tuple(model_a[1]),
        tuple(model_b[1]),
    )


def _solid(model, offset):
    from manifold3d import Error, Manifold, ManifoldError, Mesh64

    data, size, _ = model
    # Weld repeated STL corners exactly. A tolerance weld can seal real cracks.
    vertices, indices = np.unique(data[:, :, :3].reshape(-1, 3), axis=0, return_inverse=True)
    points = vertices.astype(float)
    # Restore the original extents to avoid float32 slivers on coincident outer faces.
    span = np.ptp(points, axis=0)
    if np.any(span <= 0):
        return None
    points *= size / span
    points += offset
    faces = np.ascontiguousarray(indices.reshape(-1, 3), dtype="u8")
    try:
        solid = Manifold(Mesh64(points, faces))
    except ManifoldError:
        return None
    if solid.status() != Error.NoError or solid.is_empty() or not solid.volume() > 0:
        return None
    return solid


def _surface(solid, scale):
    from manifold3d import Error

    if solid.status() != Error.NoError:
        raise ValueError(FAILED)
    if solid.num_tri() > MAX_TRIANGLES:
        raise ValueError(TOO_COMPLEX)
    if solid.is_empty():
        return np.empty((0, 3, 6), dtype="f4"), 0.0
    mesh = solid.to_mesh64()
    xyz = mesh.vert_properties[:, :3][mesh.tri_verts] / scale
    normals = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-30)
    data = np.empty((len(xyz), 3, 6), dtype="f4")
    data[:, :, :3] = xyz
    data[:, :, 3:] = normals[:, None, :]
    return data, solid.volume()


def compare(model_a, model_b, *, original=False):
    """Run on a worker. Keep the overlay and available metrics on boolean failure."""
    from manifold3d import ManifoldError

    result = overlay(model_a, model_b, original=original)
    if len(result.a) + len(result.b) > MAX_TRIANGLES:
        result.error = TOO_COMPLEX
        return result

    offset_a, offset_b, scale = _frame(model_a, model_b, original)
    try:
        a = _solid(model_a, offset_a)
        b = _solid(model_b, offset_b)
        result.volume_a = a.volume() if a is not None else None
        result.volume_b = b.volume() if b is not None else None
        if a is None or b is None:
            result.error = INVALID
            return result
        added, added_volume = _surface(b - a, scale)
        removed, removed_volume = _surface(a - b, scale)
        result.added, result.added_volume = added, added_volume
        result.removed, result.removed_volume = removed, removed_volume
    except (ManifoldError, RuntimeError, ValueError, MemoryError) as exc:
        result.error = TOO_COMPLEX if str(exc) == TOO_COMPLEX else FAILED
    return result
