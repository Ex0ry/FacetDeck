"""Local Windows slicer discovery. No registry commands, shell or PATH lookups."""

import os
import re
import subprocess
from pathlib import Path

_INSTALLS = {
    "PrusaSlicer": ("Prusa3D/PrusaSlicer/prusa-slicer.exe", "PrusaSlicer/prusa-slicer.exe"),
    "Bambu Studio": ("Bambu Studio/bambu-studio.exe", "Bambu Studio/bambu_studio.exe"),
    "UltiMaker Cura": (
        "UltiMaker Cura*/UltiMaker-Cura.exe",
        "Ultimaker Cura*/Ultimaker-Cura.exe",
        "Ultimaker Cura*/Cura.exe",
    ),
    "OrcaSlicer": ("OrcaSlicer/orca-slicer.exe", "OrcaSlicer/orca_slicer.exe"),
    "SuperSlicer": ("SuperSlicer/superslicer.exe",),
}


def _local(path: Path) -> bool:
    return path.is_absolute() and not path.drive.startswith("\\\\")


def discover() -> dict[str, Path]:
    """Prefer a system install, then a per-user install; compare Cura versions numerically."""
    roots = [
        Path(os.getenv(key, ""))
        for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")
    ]
    local = Path(os.getenv("LOCALAPPDATA", ""))
    if _local(local):
        roots.extend((local / "Programs", local))
    found = {}
    for root in dict.fromkeys(roots):
        if not _local(root) or not root.is_dir():
            continue
        for name, patterns in _INSTALLS.items():
            if name in found:
                continue
            candidates = []
            for pattern in patterns:
                folder, executable = pattern.rsplit("/", 1)
                for directory in root.glob(folder):
                    if "*" in folder and not re.fullmatch(
                        r"ultimaker cura(?: \d+(?:\.\d+)*)?", directory.name, re.IGNORECASE
                    ):
                        continue
                    target = directory / executable
                    if (
                        not directory.is_symlink()
                        and not directory.is_junction()
                        and not target.is_symlink()
                        and target.is_file()
                    ):
                        candidates.append(target)
            if candidates:
                found[name] = max(
                    candidates, key=lambda p: tuple(map(int, re.findall(r"\d+", p.parent.name)))
                )
    return found


def launch(exe: Path, stl: Path) -> None:
    """Pass one absolute STL filename to the chosen local Windows GUI application."""
    for path, suffix in ((exe, ".exe"), (stl, ".stl")):
        if not _local(path) or path.suffix.casefold() != suffix:
            raise ValueError(f"Expected a local {suffix} file")
        if not path.is_file():
            raise FileNotFoundError(path)
    subprocess.Popen(
        [str(exe), str(stl)],
        cwd=exe.parent,
        shell=False,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
