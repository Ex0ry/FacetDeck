"""Exercise assembly placement with non-identical parts and a moved reference."""

import tempfile
from pathlib import Path

import numpy as np
import trimesh

from facetdeck.assembly import align, compose
from facetdeck.models import prepare
from facetdeck.printing import export_stl


def main():
    first = trimesh.creation.box(extents=[10, 20, 6])
    second = trimesh.creation.box(extents=[4, 8, 12])
    second.apply_translation([25, 30, 11])
    model = prepare(np.concatenate([first.triangles, second.triangles]), "step")
    original = model[0].copy()
    groups = [("base", 0, 12), ("top", 12, 24)]
    colors = [(1, 0, 0), (0, 0, 1)]
    offsets = [(1, 2, 3), (4, 5, 6)]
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
