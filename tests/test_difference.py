"""Synthetic regression checks for solid revision comparison."""

import numpy as np
import trimesh

from facetdeck import difference
from facetdeck.models import prepare


def model(shape):
    return prepare(shape.triangles, "stl")


def bounds(data, scale):
    points = data[:, :, :3].reshape(-1, 3) * scale
    return np.array([points.min(axis=0), points.max(axis=0)])


def main():
    box = trimesh.creation.box(extents=[10, 8, 6])
    a = model(box)
    original_data = a[0].copy()
    same = difference.compare(a, a)
    assert not same.error
    assert same.added_volume == same.removed_volume == 0
    assert not len(same.added) and not len(same.removed)

    b = model(trimesh.creation.box(extents=[12, 8, 6]))
    larger = difference.compare(a, b)
    assert not larger.error
    assert larger.size_b == (12, 8, 6)
    np.testing.assert_allclose([larger.volume_a, larger.volume_b], [480, 576])
    np.testing.assert_allclose([larger.added_volume, larger.removed_volume], [96, 0])
    assert not len(larger.removed)
    np.testing.assert_allclose(bounds(larger.a, larger.scale), [[-5, -4, -3], [5, 4, 3]])
    np.testing.assert_allclose(bounds(larger.added, larger.scale), [[-6, -4, -3], [6, 4, 3]])
    assert larger.added.flags.c_contiguous and larger.added.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(larger.added[:, :, 3:], axis=2), 1)
    np.testing.assert_array_equal(a[0], original_data)

    # A through-hole changes the volume without affecting any outer dimension.
    tool = trimesh.creation.box(extents=[2, 4, 10])
    drilled = model(box.difference(tool, engine="manifold"))
    hole = difference.compare(a, drilled)
    assert not hole.error and hole.size_a == hole.size_b
    np.testing.assert_allclose([hole.added_volume, hole.removed_volume], [0, 48])
    np.testing.assert_allclose(bounds(hole.removed, hole.scale), [[-1, -2, -3], [1, 2, 3]])

    for shift in (3, 25):
        translated = model(box.copy().apply_translation([shift, 0, 0]))
        centered = difference.compare(a, translated)
        assert centered.added_volume == centered.removed_volume == 0
        moved = difference.compare(a, translated, original=True)
        assert not moved.error
        expected = min(shift, 10) * 8 * 6
        np.testing.assert_allclose([moved.added_volume, moved.removed_volume], [expected] * 2)
        assert moved.scale == 10 + shift
        np.testing.assert_allclose(bounds(moved.added, moved.scale)[1, 0], moved.scale / 2)
        np.testing.assert_allclose(bounds(moved.removed, moved.scale)[0, 0], -moved.scale / 2)

    for broken in (box.triangles[:-1], box.triangles[:, ::-1]):
        opened = prepare(broken, "stl")
        result = difference.compare(a, opened)
        assert result.error == difference.INVALID
        np.testing.assert_allclose(result.volume_a, 480)
        assert result.volume_b is None
        assert result.added_volume is None and result.removed_volume is None
        assert len(result.b) == len(broken) and not len(result.removed)

    limited = difference.overlay(a, b)
    assert limited.volume_a is None and not limited.error
    with np.testing.assert_raises_regex(ValueError, "Position"):
        difference.overlay(a, (b[0], np.asarray(b[1]), b[2]), original=True)
    print("Solid comparison checks passed.")


if __name__ == "__main__":
    main()
