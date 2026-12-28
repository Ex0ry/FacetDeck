"""Synthetic packing checks with non-uniform sizes and one hidden part."""

import numpy as np
import trimesh

from facetdeck.assembly import compose
from facetdeck.models import prepare
from facetdeck.packing import INVALID, NO_FIT, combine, pack


def main():
    sizes = [[12, 20, 7], [18, 12, 4], [300, 180, 95]]
    models = [prepare(trimesh.creation.box(extents=size).triangles, "stl") for size in sizes]
    source, groups = combine(models, ["A", "B", "hidden"])
    initial = source[0].copy()
    visible = [True, True, False]
    bed = [44, 16, 8]
    packed, spans = pack(source, groups, visible, bed, 2)
    assert spans == groups
    np.testing.assert_array_equal(initial, source[0])
    points = packed[0][:, :, :3].astype(float) * packed[1].max()
    boxes = []
    for (_, start, stop), expected in zip(spans, sizes, strict=True):
        mesh = trimesh.Trimesh(
            vertices=points[start:stop].reshape(-1, 3),
            faces=np.arange((stop - start) * 3).reshape(-1, 3),
        )
        np.testing.assert_allclose(mesh.volume, np.prod(expected), rtol=1e-5)
        boxes.append(mesh.bounds)
    a, b, _ = boxes
    np.testing.assert_allclose(a[1] - a[0], [20, 12, 7], atol=1e-5)
    np.testing.assert_allclose([a[0, 2], b[0, 2]], [0, 0], atol=1e-5)
    assert max(b[0, 0] - a[1, 0], a[0, 0] - b[1, 0]) >= 2 - 1e-5
    np.testing.assert_allclose(points[24:], initial[24:, :, :3] * source[1].max(), atol=1e-5)
    view, _ = compose(packed, spans, visible, [(0, 0, 0)] * 3, [(1, 1, 1)] * 3)
    np.testing.assert_allclose(view[1], [40, 12, 7], atol=1e-5)
    for dims, spacing, shown, message in [
        ([43, 16, 8], 2, visible, NO_FIT),
        ([44, 16, 6], 2, visible, NO_FIT),
        (bed, 2, [True] * 3, NO_FIT),
        (bed, -1, visible, INVALID),
        (bed, 2, [False] * 3, INVALID),
        (bed, 2, [True], INVALID),
    ]:
        try:
            pack(source, groups, shown, dims, spacing)
        except ValueError as exc:
            assert str(exc) == message
        else:
            raise AssertionError("Invalid layout accepted")
    np.testing.assert_array_equal(initial, source[0])
    print("Print bed checks passed.")


if __name__ == "__main__":
    main()
