from pathlib import Path
import tempfile
from models import load, FORMATS
import numpy as np
import trimesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.IGESControl import IGESControl_Writer
from OCP.BRepTools import BRepTools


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
        invalid = folder / "bad.stl"
        invalid.write_bytes(bytes(84))
        try:
            load(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("Empty STL accepted")
