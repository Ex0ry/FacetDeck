"""Synthetic packing checks with non-uniform sizes and one hidden part."""

import numpy as np
import trimesh

from facetdeck.assembly import compose
from facetdeck.models import prepare
from facetdeck.packing import INVALID, NO_FIT, combine, file_plate, pack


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
    # A new plate can turn a part to fit. Its normals and winding must follow.
    for limits, expected in [([47, 18, 8], [41, 12, 7]), ([8, 8, 8], [33, 20, 7])]:
        (data, size, ext), files = file_plate(models[:2], ["A", "B"], limits)
        assert ext == "stl" and data.flags.c_contiguous and data.dtype == np.float32
        assert files == [("A", 0, 12), ("B", 12, 24)]
        np.testing.assert_allclose(size, expected, atol=1e-5)
        points = data[:, :, :3].astype(float) * size.max()
        np.testing.assert_allclose(points[:12, :, 2].min(), -3.5, atol=1e-5)
        np.testing.assert_allclose(points[12:, :, 2].min(), -3.5, atol=1e-5)
        assert points[12:, :, 0].min() - points[:12, :, 0].max() >= 3 - 1e-5
        np.testing.assert_allclose(prepare(points, ext)[0], data, atol=1e-5)
    print("Print bed checks passed.")


if __name__ == "__main__":
    main()
