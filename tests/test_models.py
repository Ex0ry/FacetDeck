import tempfile
from pathlib import Path

import numpy as np
import trimesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.BRepTools import BRepTools
from OCP.IGESControl import IGESControl_Writer
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

from facetdeck.models import FORMATS, MAX_PARTS, load, load_parts, prepare, split_parts


def samples(folder):
    shape = BRepPrimAPI_MakeCylinder(20.0, 12.0).Shape()
    step = STEPControl_Writer()
    step.Transfer(shape, STEPControl_AsIs)
    step.Write(str(folder / "Teil ä.step"))
    (folder / "Teil.stp").write_bytes((folder / "Teil ä.step").read_bytes())
    iges = IGESControl_Writer()
    iges.AddShape(shape)
    iges.Write(str(folder / "Teil.iges"))
    (folder / "Teil.igs").write_bytes((folder / "Teil.iges").read_bytes())
    BRepTools.Write_s(shape, str(folder / "Teil.brep"))
    for ext in ["obj", "ply", "stl", "off", "3mf", "glb", "gltf"]:
        trimesh.creation.box(extents=[40, 40, 12]).export(folder / ("Block." + ext))
    # Exercise the ASCII fallback as well as the binary STL fast path.
    trimesh.creation.box(extents=[40, 40, 12]).export(
        folder / "Teil ä.stl", file_type="stl_ascii"
    )


def check_parts(folder):
    from OCP.BRep import BRep_Builder
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from OCP.TopoDS import TopoDS_Compound

    base = trimesh.creation.box(extents=[10, 4, 6])
    scene = trimesh.Scene()
    scene.add_geometry(base, node_name="left", geom_name="base")
    scene.graph.update(
        frame_to="right",
        geometry="base",
        matrix=trimesh.transformations.translation_matrix([40, 0, 0]),
    )
    for ext in ("glb", "gltf", "obj", "3mf"):
        path = folder / ("pair." + ext)
        if ext == "obj":
            # OBJ has no instancing. Give each object independent vertex indices.
            lines = []
            for i, part in enumerate(scene.dump()):
                lines.append(f"o part_{i}")
                lines.extend(f"v {x} {y} {z}" for x, y, z in part.vertices)
                for face in part.faces + 1 + i * len(part.vertices):
                    lines.append("f " + " ".join(map(str, face)))
            path.write_text("\n".join(lines))
        else:
            scene.export(path)
        check_pair(path)

    shape = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(shape)
    for x in (0, 40):
        builder.Add(shape, BRepPrimAPI_MakeBox(gp_Pnt(x, 0, 0), 10, 4, 6).Shape())
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    path = folder / "pair.step"
    writer.Write(str(path))
    check_pair(path)

    # STL has no instance names. Interleave triangles to verify the split ordering.
    pieces = np.stack((base.triangles, base.triangles + [40, 0, 0]), axis=1)
    assembly = prepare(pieces.reshape(-1, 3, 3), "stl")
    model, groups = split_parts(assembly)
    check_position(model, groups)
    assert split_parts(prepare(base.triangles, "stl"))[1] == []
    cloud = np.repeat(base.triangles[:1], MAX_PARTS + 1, axis=0)
    cloud[:, :, 0] += np.arange(len(cloud))[:, None] * 30
    fragmented = prepare(cloud, "stl")
    single, groups = split_parts(fragmented)
    assert single is fragmented and groups == []


def check_pair(path):
    model, groups = load_parts(path)
    check_position(model, groups)
    np.testing.assert_array_equal(load(path)[0], model[0])


def check_position(model, groups):
    data, size, _ = model
    assert len(groups) == 2 and groups[0][1] == 0
    assert groups[0][2] == groups[1][1] and groups[1][2] == len(data)
    np.testing.assert_allclose(size, [50, 4, 6], atol=1e-4)
    centers = []
    for name, start, stop in groups:
        assert name
        points = data[start:stop, :, :3].reshape(-1, 3) * size.max()
        np.testing.assert_allclose(np.ptp(points, axis=0), [10, 4, 6], atol=1e-4)
        centers.append((points.min(axis=0) + points.max(axis=0)) / 2)
    np.testing.assert_allclose(sorted(c[0] for c in centers), [-20, 20], atol=1e-4)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        samples(folder)
        seen = set()
        for path in folder.iterdir():
            if path.suffix[1:] in FORMATS:
                data, size, ext = load(path)
                seen.add(ext)
                print(ext, len(data), size, flush=True)
                assert np.allclose(size, [40, 40, 12], atol=0.2)
        assert seen == set(FORMATS)
        check_parts(folder)
        invalid = folder / "bad.stl"
        invalid.write_bytes(bytes(84))
        try:
            load(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("Empty STL accepted")
