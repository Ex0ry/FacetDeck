import os
from pathlib import Path

import numpy as np

FORMATS = (Path(__file__).parent / "assets" / "formats.txt").read_text().split()
CAD = {"step", "stp", "iges", "igs", "brep"}


def cad_triangles(path, ext, groups=None):
    from OCP.Bnd import Bnd_Box
    from OCP.BRep import BRep_Builder, BRep_Tool
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRepTools import BRepTools
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.TopAbs import TopAbs_COMPOUND, TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS, TopoDS_Iterator, TopoDS_Shape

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
    # IGES often supplies a compound of loose faces rather than assembly parts.
    # Preserve it as one model instead of assigning a control to every surface.
    children = []
    if shape.ShapeType() == TopAbs_COMPOUND:
        it = TopoDS_Iterator(shape, True, True)
        while it.More():
            child = it.Value()
            if child.ShapeType() == TopAbs_FACE or len(children) >= MAX_PARTS:
                children.clear()
                break
            children.append(child)
            it.Next()
    parts = []
    count = 0
    for child in children or [shape]:
        start = count
        faces = TopExp_Explorer(child, TopAbs_FACE)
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
                    np.array([tri.Triangle(i).Get() for i in range(1, tri.NbTriangles() + 1)])
                    - 1
                )
                if face.Orientation() == TopAbs_REVERSED:
                    indices = indices[:, ::-1]
                parts.append(vertices[indices])
                count += len(indices)
            faces.Next()
        if groups is not None and count > start:
            groups.append((f"{path.stem} - {len(groups) + 1}", start, count))
    if not parts:
        raise ValueError("Keine darstellbaren Flächen gefunden.")
    return np.concatenate(parts)


STL_RECORD = np.dtype([("normal", "<3f4"), ("points", "<f4", (3, 3)), ("flags", "<u2")])


def shared_read(path):
    """Allow a concurrent CAD export to rename the old file during a read."""
    # Keep the original filename on the stream for trimesh's ASCII STL resolver.
    return open(path, "rb", opener=_open_shared if os.name == "nt" else None)


def _open_shared(path, flags):
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    create.restype = wintypes.HANDLE
    # GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, OPEN_EXISTING.
    handle = create(path, 0x80000000, 7, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return msvcrt.open_osfhandle(handle, flags | os.O_BINARY)
    except OSError:
        kernel.CloseHandle(wintypes.HANDLE(handle))
        raise


def binary_stl(path):
    # A binary STL contains a fixed-size header and packed 50-byte records.
    with shared_read(path) as stream:
        header = stream.read(84)
        count = int.from_bytes(header[80:84], "little")
        if len(header) != 84 or os.fstat(stream.fileno()).st_size != 84 + count * 50:
            return None
        records = np.fromfile(
            stream,
            dtype=STL_RECORD,
            count=count,
        )
        return records["points"]


MAX_PARTS = 512


def load(path):
    return load_parts(path)[0]


def load_parts(path):
    """Preserve native instances, applying one global fit after their transforms."""
    groups = []
    ext = path.suffix.lower()[1:]
    if ext not in FORMATS:
        raise ValueError("Unbekanntes Dateiformat.")
    triangles = None
    if ext in CAD:
        triangles = cad_triangles(path, ext, groups)
    elif ext == "stl":
        triangles = binary_stl(path)
    if triangles is None:
        import trimesh

        options = {"group_material": False, "split_objects": True} if ext == "obj" else {}
        if ext == "stl":
            with shared_read(path) as stream:
                scene = trimesh.load_scene(
                    stream, file_type=ext, process=False, allow_remote=False
                )
        else:
            scene = trimesh.load_scene(
                path, process=False, allow_remote=False, skip_materials=True, **options
            )
        pieces = []
        start = 0
        # dump applies each graph node's full world transform, including repeated instances.
        for part in scene.dump():
            if isinstance(part, trimesh.Trimesh) and len(part.faces):
                pieces.append(part.triangles)
                stop = start + len(part.faces)
                name = str(part.metadata.get("node") or path.stem)
                groups.append((name, start, stop))
                start = stop
        triangles = np.concatenate(pieces) if len(pieces) > 1 else next(iter(pieces), [])
    model = prepare(triangles, ext)
    if not groups or len(groups) > MAX_PARTS:
        groups = [(path.stem, 0, len(triangles))]
    return model, groups


def split_parts(model):
    """Separate connected triangle islands on request, preserving the original global frame."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    data, size, ext = model
    points = np.ascontiguousarray(data[:, :, :3]).reshape(-1, 3)
    # Binary STL repeats its vertices. Weld identical coordinates without merging small gaps.
    _, ids = np.unique(points, axis=0, return_inverse=True)
    faces = ids.reshape(-1, 3)
    edges = coo_matrix(
        (np.ones(len(ids), dtype=bool), (ids.ravel(), faces[:, [1, 2, 0]].ravel())),
        shape=(int(ids.max()) + 1,) * 2,
    )
    count, labels = connected_components(edges, directed=False)
    if not 1 < count <= MAX_PARTS:
        return model, []
    part_ids = labels[faces[:, 0]]
    order = np.argsort(part_ids, kind="stable")
    stops = np.cumsum(np.bincount(part_ids))
    groups = []
    start = 0
    for i, stop in enumerate(stops, 1):
        groups.append((str(i), start, int(stop)))
        start = int(stop)
    return (data[order], size, ext), groups


class Extents(np.ndarray):
    """Keep the original file center for revision comparisons, outside GPU data."""

    origin: tuple[float, float, float]


def prepare(triangles, ext):
    if not len(triangles) or not np.isfinite(triangles).all():
        raise ValueError("Keine gültigen Dreiecksflächen gefunden.")
    points = triangles.reshape(-1, 3)
    low, high = points.min(axis=0), points.max(axis=0)
    size = high - low
    if not size.max() > 0:
        raise ValueError("Das Modell hat keine Ausdehnung.")
    # Center before converting to single precision, especially for world coordinates.
    center = low + size / 2
    vertices = ((triangles - center) / size.max()).astype("f4")
    normals = np.cross(vertices[:, 1] - vertices[:, 0], vertices[:, 2] - vertices[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-30)
    data = np.empty((len(vertices), 3, 6), dtype="f4")
    data[:, :, :3] = vertices
    data[:, :, 3:] = normals[:, None, :]
    size = size.view(Extents)
    size.origin = tuple(map(float, center))
    return data, size, ext
