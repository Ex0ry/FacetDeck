"""Regression checks for print preparation using only synthetic geometry."""

import tempfile
from pathlib import Path

import numpy as np
import trimesh

from facetdeck.models import load, prepare
from facetdeck.printing import export_stl, process


def check_repair(shape, missing_edges):
    # Remove the entire top, including the center of the cylinder's triangle fan.
    shape.update_faces(shape.face_normals[:, 2] < 0.99)
    broken = prepare(shape.triangles, "stl")
    original = broken[0].copy()
    _, before = process(broken, "check")
    assert before["open"] == missing_edges and not before["sealed"]
    assert before["volume"] is None
    assert before["defects"].sum() == missing_edges
    fixed, after = process(broken, "repair")
    assert after["sealed"] and after["consistent"]
    assert after["defects"] is None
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
        np.concatenate([trimesh.creation.box(extents=[10] * 3).triangles, raised.triangles]),
        "stl",
    )
    _, stats = process(pair, "check")
    np.testing.assert_allclose(stats["overhang"], 100 / 12, rtol=1e-5)
    assert stats["shells"] == 2 and stats["floating"] == 1
    assert np.flatnonzero(stats["raised_faces"]).tolist() == list(range(12, 24))
    np.testing.assert_allclose(stats["contact"], 100, rtol=1e-5)

    plate = trimesh.creation.box(extents=[10, 10, 0.3])
    sheet = prepare(plate.triangles, "stl")
    marked, count = process(sheet, ("walls", 0.4))
    assert count == 12
    np.testing.assert_array_equal(marked, abs(plate.face_normals[:, 2]) > 0.99)
    assert not process(sheet, ("walls", 0.3))[0].any()
    assert not process(sheet, ("walls", 0.2))[0].any()
    first = plate.triangles.copy()
    plate.apply_translation([15, 0, 0])
    twins = prepare(np.concatenate([first, plate.triangles]), "stl")
    _, twin_stats = process(twins, "check")
    assert twin_stats["shells"] == 2 and twin_stats["floating"] == 0
    np.testing.assert_allclose(twin_stats["contact"], 200, rtol=1e-5)
    np.testing.assert_allclose(twin_stats["contact_ratio"], 80, rtol=1e-5)
    try:
        process(prepare(plate.triangles[:-1], "stl"), ("walls", 0.4))
    except ValueError as exc:
        assert "geschlossen" in str(exc)
    else:
        raise AssertionError("Open shells must not receive a thickness estimate")

    block = prepare(trimesh.creation.box(extents=[10, 20, 30]).triangles, "obj")
    # Standing on the largest face breaks a zero-overhang tie. A second run is stable.
    flat, stats = process(block, "orient")
    assert stats["orientation"] in ("-X", "+X")
    np.testing.assert_allclose(flat[1], [30, 20, 10], rtol=1e-5)
    np.testing.assert_allclose(stats["volume"], 6, rtol=1e-5)
    _, stats = process(flat, "orient")
    assert stats["orientation"] == "-Z"

    # A tilted box has one downward face 60 degrees from horizontal and one at 30.
    # A narrow bed prevents the widest face from lying flat. One XY turn fits.
    upright, stats = process(block, "orient", bed=[20, 10, 30])
    np.testing.assert_allclose(upright[1], [20, 10, 30], atol=1e-5)
    np.testing.assert_allclose(stats["volume"], 6, rtol=1e-5)

    # A compound rotation leaves no axis-aligned base. Recover the largest flat face.
    skewed = trimesh.creation.box(extents=[10, 20, 30])
    skewed.apply_transform(trimesh.transformations.euler_matrix(0.39, 0.64, 0.22))
    source = prepare(skewed.triangles, "stl")
    level, stats = process(source, "orient", 35)
    assert stats["orientation"] == "face" and stats["angle"] == 35
    np.testing.assert_allclose(level[1][2], 10, atol=1e-4)
    np.testing.assert_allclose(stats["volume"], 6, rtol=1e-5)
    assert stats["overhang"] == 0

    tilted = trimesh.creation.box()
    tilted.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 6, [1, 0, 0]))
    slope = prepare(tilted.triangles, "stl")
    for angle, faces in [(20, 2), (45, 1), (70, 0)]:
        _, stats = process(slope, "check", angle)
        assert stats["angle"] == angle
        np.testing.assert_allclose(stats["overhang"], 100 * faces / 6, rtol=1e-5)

    # Both pieces can touch the bottom plane after a quarter turn.
    placed, stats = process(pair, "orient", 35)
    assert stats["overhang"] == 0 and stats["angle"] == 35
    np.testing.assert_allclose(stats["volume"], 2, rtol=1e-5)
    np.testing.assert_allclose(placed[1][2], 10, rtol=1e-5)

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
        # Cross a batch boundary and inspect the actual STL records.
        large = prepare(trimesh.creation.icosphere(subdivisions=6).triangles, "stl")
        original = large[0].copy()
        progress = []
        export_stl(large, path, progress.append)
        assert progress == [80, 100]
        np.testing.assert_array_equal(large[0], original)
        result = trimesh.load_mesh(path, process=False)
        expected = original[:, :, :3].astype(float) * large[1].max()
        expected[:, :, 2] -= expected[:, :, 2].min()
        np.testing.assert_allclose(result.triangles, expected, atol=1e-6)
        np.testing.assert_allclose(result.face_normals, original[:, 0, 3:], atol=2e-5)
    print("Print checks passed.")


if __name__ == "__main__":
    main()
