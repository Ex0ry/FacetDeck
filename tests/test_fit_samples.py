"""Fit-test geometry, closed cuts, tolerances in mm and a binary STL round trip."""

import tempfile
from pathlib import Path

import numpy as np
import trimesh

from facetdeck import fit_samples as fit
from facetdeck.models import load, prepare
from facetdeck.printing import export_stl, mesh_of

BED = [220, 220, 250]
BOUNDS = (-12, -10, 12, 10, 1, 5)


def build(model, values, bounds=BOUNDS, plane="Oben", labels=False):
    return fit.build_samples(model, plane, bounds, values, labels, BED)


def fails(reason, fn):
    try:
        fn()
    except ValueError as exc:
        assert str(exc) == reason, exc
    else:
        raise AssertionError(reason)


def main():
    ring = trimesh.creation.annulus(r_min=4, r_max=20, height=8, sections=128)
    model = prepare(ring.triangles, "step")
    original = model[0].copy()
    values = [0, 0.1, 0.2, 0.3]
    plate, groups = build(model, values)
    assert plate[2] == "stl" and plate[0].flags.c_contiguous and plate[0].dtype == np.float32
    assert mesh_of(plate).is_volume and len(groups) == 4
    assert [g[0] for g in groups] == ["+0.00 mm", "+0.10 mm", "+0.20 mm", "+0.30 mm"]
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / "plate.stl"
        export_stl(plate, output)
        printed = trimesh.load_mesh(output)
        assert printed.is_volume and abs(printed.bounds[0, 2]) < 1e-5
        parts = sorted(printed.split(), key=lambda p: -p.volume)
        assert len(parts) == 4
        for value, piece in zip(values, parts, strict=True):
            assert piece.is_volume and piece.euler_number == 0
            assert np.allclose(
                sorted(piece.extents), [4, 20 - 2 * value, 24 - 2 * value], atol=1e-4
            )
            # The bore expands equally on both sides, irrespective of bed rotation.
            xy = piece.vertices[:, :2] - piece.bounds.mean(axis=0)[:2]
            diameter = 2 * np.linalg.norm(xy, axis=1).min()
            assert abs(diameter - (8 + 2 * value)) < 0.004, (value, diameter)
        tagged, groups = build(model, values[1:], labels=True)
        midpoints = [tagged[0][start:stop, :, 0].mean() for _, start, stop in groups]
        assert np.all(np.diff(midpoints) > 0) and tagged[1][0] > tagged[1][1]
        narrow, _ = fit.build_samples(model, "Oben", BOUNDS, values[1:], True, [36, 120, 10])
        assert narrow[1][0] <= 30.001 and narrow[1][1] > narrow[1][0]
        export_stl(tagged, output)
        reread = mesh_of(load(output))
        assert reread.is_volume
        assert len(reread.split()) == 3
        for piece in reread.split():
            # Each mark has an actual recessed floor at 0.9 mm, below the 1.4 mm tab.
            levels = piece.vertices[:, 2] - piece.bounds[0, 2]
            assert np.isclose(levels, 0.9, atol=1e-4).sum() >= 20
            assert np.isclose(levels, 1.4, atol=1e-4).any()
    assert np.array_equal(model[0], original)
    box = trimesh.creation.box(extents=[30, 20, 10])
    block = prepare(box.triangles, "stl")
    for plane, dims in [("Oben", [20, 30]), ("Vorne", [10, 30]), ("Rechts", [10, 20])]:
        sample, _ = build(block, [-0.15], (-30, -30, 30, 30, 2, 5), plane)
        assert np.allclose(sorted(sample[1]), [3, dims[0] + 0.3, dims[1] + 0.3])
    # A non-prismatic surface stays intact at zero and prints as joined bands otherwise.
    taper = trimesh.creation.cone(radius=6, height=5, sections=32)
    cone = prepare(taper.triangles, "stl")
    for value in (0, 0.1):
        sample, _ = build(cone, [value])
        assert mesh_of(sample).is_volume
        assert abs(sample[1][2] - 4) < 1e-4
    fails(fit.EMPTY, lambda: build(model, [0], (-1, -1, 1, 1, 0, 5)))
    fails(fit.OPEN, lambda: build(prepare(box.triangles[:-1], "stl"), [0]))
    fails(fit.THIN, lambda: build(block, [0.3], (-0.2, -2, 0.2, 2, 0, 4)))
    # Each layer remains connected, but a large offset splits the steps vertically.
    step = fit.Manifold.cube((10, 10, 2))
    stairs = (step + step.translate((9.6, 0, 2))).to_mesh64()
    steps = prepare(stairs.vert_properties[stairs.tri_verts, :3], "stl")
    bounds = (-15, -15, 15, 15, 0, 4)
    assert len(mesh_of(build(steps, [0], bounds)[0]).split()) == 1
    fails(fit.THIN, lambda: build(steps, [0.3], bounds, labels=True))
    for bad in ([], [0.1, 0.1], [float("nan")], [0.004], [-1.1]):
        fails(fit.INVALID, lambda values=bad: build(block, values))
    print(
        "Capped crops, three planes, offsets, engraved bridges, STL dimensions and errors passed."
    )


if __name__ == "__main__":
    main()
