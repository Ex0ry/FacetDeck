"""Exercise Windows discovery and argument handling without launching external software."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from facetdeck.slicers import discover, launch


def main():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        local = root / "Local"
        expected = {
            "PrusaSlicer": root / "Prusa3D/PrusaSlicer/prusa-slicer.exe",
            "Bambu Studio": local / "Programs/Bambu Studio/bambu-studio.exe",
            "UltiMaker Cura": root / "UltiMaker Cura 5.14.1/UltiMaker-Cura.exe",
            "OrcaSlicer": root / "OrcaSlicer/orca-slicer.exe",
        }
        for file in [
            *expected.values(),
            root / "UltiMaker Cura 5.9/UltiMaker-Cura.exe",
            root / "UltiMaker Cura 7/CuraEngine.exe",
            root / "UltiMaker Cura helper 99/UltiMaker-Cura.exe",
        ]:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        with patch.dict(
            os.environ, {"ProgramFiles": str(root), "LOCALAPPDATA": str(local)}, clear=True
        ):
            assert discover() == expected
        custom = root / "Custom tools/My slicer.EXE"
        custom.parent.mkdir()
        custom.touch()
        model = root / "Bauteil ä & (1).stl"
        model.touch()
        with patch("facetdeck.slicers.subprocess.Popen") as run:
            launch(custom, model)
            run.assert_called_once_with(
                [str(custom), str(model)],
                cwd=custom.parent,
                shell=False,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            run.reset_mock()
            for exe, file in [
                (Path("relative.exe"), model),
                (model, model),
                (custom, custom),
                (root / "missing.exe", model),
                (custom, root / "missing.stl"),
            ]:
                try:
                    launch(exe, file)
                except (ValueError, FileNotFoundError):
                    continue
                raise AssertionError("Invalid input accepted")
            run.assert_not_called()
            run.side_effect = PermissionError("blocked")
            try:
                launch(custom, model)
            except PermissionError:
                pass
            else:
                raise AssertionError("Launch error silently swallowed")
    print("Slicer detection and launch checks passed.")


if __name__ == "__main__":
    main()
