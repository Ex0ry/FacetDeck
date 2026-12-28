"""Regression checks for print preparation using only synthetic geometry."""

import tempfile
from pathlib import Path

import numpy as np
import trimesh

from models import load, prepare
from printing import export_stl, process


def check_repair(shape, missing_edges):
    # Remove the entire top, including the center of the cylinder's triangle fan.
    shape.update_faces(shape.face_normals[:, 2] < 0.99)
    broken = prepare(shape.triangles, "stl")
    original = broken[0].copy()
    _, before = process(broken, "check")
    assert before["open"] == missing_edges and not before["sealed"]
    assert before["volume"] is None
    fixed, after = process(broken, "repair")
    assert after["sealed"] and after["consistent"]
    assert after["open"] == after["bad"] == 0
    np.testing.assert_array_equal(broken[0], original)
    return fixed, after


def main():
    cube, stats = check_repair(trimesh.creation.box(extents=[10, 10, 10]), 4)
    np.testing.assert_allclose(stats["volume"], 1.0)
    assert stats["overhang"] == 0
    sections = 32
    cylinder = trimesh.creation.cylinder(radius=5, height=8, sections=sections)
    expected = cylinder.volume / 1000
    _, stats = check_repair(cylinder, sections)
    np.testing.assert_allclose(stats["volume"], expected, rtol=1e-5)

    # The upper cube contributes one downward face out of twelve equal faces.
    raised = trimesh.creation.box(extents=[10, 10, 10])
    raised.apply_translation([20, 0, 15])
    pair = prepare(
        np.concatenate(
            [trimesh.creation.box(extents=[10] * 3).triangles, raised.triangles]
        ),
        "stl",
    )
    _, stats = process(pair, "check")
    np.testing.assert_allclose(stats["overhang"], 100 / 12, rtol=1e-5)

    block = prepare(trimesh.creation.box(extents=[10, 20, 30]).triangles, "obj")
    for axis, dims in [("X", [10, 30, 20]), ("Y", [30, 20, 10]), ("Z", [20, 10, 30])]:
        rotated, stats = process(block, axis)
        np.testing.assert_allclose(rotated[1], dims, rtol=1e-5)
        np.testing.assert_allclose(stats["volume"], 6, rtol=1e-5)
    scaled, stats = process(cube, 1.5)
    np.testing.assert_allclose(stats["volume"], 1.5**3)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "Kopie ä.stl"
        export_stl(scaled, path)
        assert trimesh.load_mesh(path).bounds[0, 2] == 0
        restored, report = process(load(path), "check")
        assert report["sealed"]
        np.testing.assert_allclose(restored[1], [15] * 3)
        np.testing.assert_allclose(report["volume"], 1.5**3)
    print("Print checks passed.")


if __name__ == "__main__":
    main()
