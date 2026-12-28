from pathlib import Path
import numpy as np

FORMATS = Path(__file__).with_name("formats.txt").read_text().split()
CAD = {"step", "stp", "iges", "igs", "brep"}


def cad_triangles(path, ext):
    from OCP.BRep import BRep_Tool, BRep_Builder
    from OCP.BRepTools import BRepTools
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS, TopoDS_Shape
    from OCP.IFSelect import IFSelect_RetDone

    if ext == "brep":
        shape = TopoDS_Shape()
        if not BRepTools.Read_s(shape, str(path), BRep_Builder()):
            raise ValueError("BREP-Datei ist ungültig.")
    else:
        if ext in ("step", "stp"):
            from OCP.STEPControl import STEPControl_Reader

            reader = STEPControl_Reader()
        else:
            from OCP.IGESControl import IGESControl_Reader

            reader = IGESControl_Reader()
        if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.TransferRoots():
            raise ValueError("CAD-Datei enthält keine lesbare Geometrie.")
        shape = reader.OneShape()
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    mesh = BRepMesh_IncrementalMesh(
        shape, max(1e-6, box.SquareExtent() ** 0.5 / 1800), False, 0.22, True
    )
    if not mesh.IsDone():
        raise ValueError("Vernetzung fehlgeschlagen.")
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    parts = []
    while faces.More():
        face = TopoDS.Face_s(faces.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri and tri.NbTriangles():
            transform = loc.Transformation()
            vertices = np.array(
                [
                    tri.Node(i).Transformed(transform).Coord()
                    for i in range(1, tri.NbNodes() + 1)
                ]
            )
            indices = (
                np.array(
                    [tri.Triangle(i).Get() for i in range(1, tri.NbTriangles() + 1)]
                )
                - 1
            )
            if face.Orientation() == TopAbs_REVERSED:
                indices = indices[:, ::-1]
            parts.append(vertices[indices])
        faces.Next()
    if not parts:
        raise ValueError("Keine darstellbaren Flächen gefunden.")
    return np.concatenate(parts)


def binary_stl(path):
    # A binary STL contains a fixed-size header and packed 50-byte records.
    with path.open("rb") as stream:
        header = stream.read(84)
        count = int.from_bytes(header[80:84], "little")
        if len(header) != 84 or path.stat().st_size != 84 + count * 50:
            return None
        records = np.fromfile(
            stream,
            dtype=[("normal", "<3f4"), ("points", "<f4", (3, 3)), ("flags", "<u2")],
            count=count,
        )
        return records["points"]


def load(path):
    ext = path.suffix.lower()[1:]
    if ext not in FORMATS:
        raise ValueError("Unbekanntes Dateiformat.")
    triangles = None
    if ext in CAD:
        triangles = cad_triangles(path, ext)
    elif ext == "stl":
        triangles = binary_stl(path)
    if triangles is None:
        import trimesh

        scene = trimesh.load_scene(
            path, process=False, allow_remote=False, skip_materials=True
        )
        triangles = scene.to_mesh().triangles
    return prepare(triangles, ext)


def prepare(triangles, ext):
    if not len(triangles) or not np.isfinite(triangles).all():
        raise ValueError("Keine gültigen Dreiecksflächen gefunden.")
    points = triangles.reshape(-1, 3)
    low, high = points.min(axis=0), points.max(axis=0)
    size = high - low
    if not size.max() > 0:
        raise ValueError("Das Modell hat keine Ausdehnung.")
    # Center before converting to single precision, especially for world coordinates.
    vertices = ((triangles - (low + size / 2)) / size.max()).astype("f4")
    normals = np.cross(vertices[:, 1] - vertices[:, 0], vertices[:, 2] - vertices[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-30)
    data = np.empty((len(vertices), 3, 6), dtype="f4")
    data[:, :, :3] = vertices
    data[:, :, 3:] = normals[:, None, :]
    return data, size, ext
