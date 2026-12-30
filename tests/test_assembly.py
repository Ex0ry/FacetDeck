"""Exercise assembly placement with non-identical parts and a moved reference."""

import tempfile
from pathlib import Path

import numpy as np
import trimesh

from facetdeck.assembly import align, compose, picked_part
from facetdeck.models import prepare
from facetdeck.printing import export_stl


def main():
    first = trimesh.creation.box(extents=[10, 20, 6])
    second = trimesh.creation.box(extents=[4, 8, 12])
    second.apply_translation([25, 30, 11])
    model = prepare(np.concatenate([first.triangles, second.triangles]), "step")
    original = model[0].copy()
    groups = [("base", 0, 12), ("top", 12, 24)]
    dense = (np.repeat(model[0], 16, axis=0), model[1], model[2])
    dense_groups = [(name, start * 16, stop * 16) for name, start, stop in groups]
    colors = [(1, 0, 0), (0, 0, 1)]
    offsets = [(1, 2, 3), (4, 5, 6)]
    for axis, center, half_difference in [(0, -24, 3), (1, -28, 6), (2, -8, -3)]:
        for mode, factor in [("min", -1), ("center", 0), ("max", 1)]:
            expected = list(offsets[1])
            expected[axis] = center + factor * half_difference
            actual = align(model, groups, offsets, 1, 0, mode, axis=axis)
            np.testing.assert_allclose(actual, expected, atol=1e-5)
            assert align(dense, dense_groups, offsets, 1, 0, mode, axis=axis) == actual
    for mode, axis, separation in [("stack", 2, 9), ("beside", 0, 7)]:
        touching = align(model, groups, offsets, 1, 0, mode, gap=0)
        spaced = align(model, groups, offsets, 1, 0, mode, gap=1.25)
        np.testing.assert_allclose(spaced[axis] - touching[axis], 1.25)
        np.testing.assert_allclose(touching[axis], [-24, -28, -8][axis] + separation, atol=1e-5)
    ranges = [("a", 0, 2), ("hidden", 2, 8), ("c", 8, 11)]
    assert [picked_part(ranges, [True, False, True], i) for i in range(5)] == [0, 0, 2, 2, 2]
    with np.testing.assert_raises(ValueError):
        picked_part(ranges, [True, False, True], 5)
    for mode, extent in [
        ("center", [10, 20, 12]),
        ("stack", [10, 20, 18]),
        ("beside", [16, 20, 12]),
    ]:
        shift = align(model, groups, offsets, 1, 0, mode)
        placed, rgb = compose(model, groups, [True, True], [offsets[0], shift], colors)
        np.testing.assert_allclose(placed[1], extent, atol=1e-5)
        assert placed[2] == "step"
        assert rgb.shape == (24, 3) and rgb.dtype == np.float32
        assert placed[0].flags.c_contiguous and placed[0].dtype == np.float32
        np.testing.assert_array_equal(placed[0][:, :, 3:], original[:, :, 3:])
        np.testing.assert_array_equal(rgb, np.repeat(colors, 12, axis=0))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "assembly.stl"
        export_stl(placed, path)
        parts = sorted(trimesh.load_mesh(path).split(), key=lambda p: p.bounds[0, 0])
        assert len(parts) == 2
        np.testing.assert_allclose(parts[1].bounds[0, 0] - parts[0].bounds[1, 0], 2, atol=1e-5)
        for part in parts:
            np.testing.assert_allclose(part.bounds[0, 2], 0, atol=1e-5)
            np.testing.assert_allclose(part.centroid[1], 0, atol=1e-5)
            assert part.is_volume
    dropped = align(model, groups, offsets, 1, None, "bed")
    np.testing.assert_allclose(dropped, [4, 5, -8], atol=1e-5)
    assert align(model, groups, offsets, 1, None, "reset") == (0, 0, 0)
    only, rgb = compose(model, groups, [False, True], offsets, colors)
    np.testing.assert_allclose(only[1], [4, 8, 12], atol=1e-5)
    np.testing.assert_array_equal(rgb, np.repeat(colors[1:], 12, axis=0))
    np.testing.assert_array_equal(model[0], original)
    with np.testing.assert_raises(ValueError):
        compose(model, groups, [False, False], offsets, colors)
    print("Assembly checks passed.")


if __name__ == "__main__":
    main()
