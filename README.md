# FacetDeck

A local, tabbed 3D viewer for Windows. Open CAD parts and triangle meshes side by side in separate tabs. The current interface is in German.

![FacetDeck showing a generated annular part in one of two tabs](preview.png)

## Run from source

Use Windows x64, Python 3.12 and an OpenGL 3.3 capable driver. From the project folder in PowerShell with uv installed, run

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.\.venv\Scripts\python.exe viewer.py
```

For the per-user Windows launcher, Desktop and Start menu shortcuts and Open With entries, run `pwsh -File install.ps1 -Defaults` in the permanent checkout. This uses the Windows .NET Framework compiler and opens Default Apps. Select FacetDeck for the extensions you want. Run `pwsh -File associations.ps1` to check effective handlers. The optional `-Apply` switch sets per-user class defaults for every listed extension. Windows user choices take precedence. Choose replacement defaults before running `pwsh -File install.ps1 -Uninstall` to remove registration and shortcuts. Delete the checkout separately if desired.

## Viewing

Drop files, select multiple files with Ctrl+O or open another file from Explorer. Ctrl+Tab switches models, Ctrl+W closes a tab and F5 reloads the file. The recent menu remembers up to ten local paths in the current user's Qt settings.

| Control | Action |
| --- | --- |
| Left drag / right drag | Orbit / pan |
| Wheel / + / − | Zoom at pointer / zoom at center |
| F or double-click | Fit model |
| 1 / 2 / 3 / 4 | Isometric / front / right / top |
| W | Toggle triangle wireframe |
| Ctrl+S | Save viewport as PNG |
| F11 / Esc | Toggle full screen / return to window |

**CAD** · STEP, STP, IGES, IGS and Open CASCADE BREP. CAD surfaces are tessellated for display. Dimensions are approximate axis-aligned extents of the displayed mesh. STEP and IGES use millimetres after conversion.

**Mesh** · STL, OBJ, PLY, OFF, 3MF, GLB and glTF. Use face meshes and keep local companion files beside the model. The viewer shows geometry in a single finish. Textures, animation, standalone curves and point clouds are outside the current scope. Native model units can vary by format.

## Performance

A single OpenGL view draws a static vertex buffer on demand. A background queue imports one file at a time. Binary STL uses packed NumPy records. Open CASCADE and trimesh load on demand. Each tab keeps its own camera. Inactive mesh data may be reloaded above a 512 MiB cache budget. Native importers and the active model can require additional memory.

See [contributing](CONTRIBUTING.md) for tests and [agent guidance](AGENTS.md) for repository conventions. This is a source preview. Store packaging, dependency notices for redistribution and signing are pending.


## Print preparation

Click **3D-Druck** to toggle the inspector. Compare XYZ dimensions with the configured build volume. The initial setting is 220 × 220 × 250 mm. A fit check assumes the current orientation, a rectangular build area and one millimetre per display unit. Check scale before exporting unitless models.

**Netz prüfen** counts open and overused edges and reports solid volume when available. The orange overlay highlights downward-facing slopes beyond 45° with Z up, excluding the build plane. It uses face winding, so inspect normal consistency first. This heuristic does not simulate bridging, infill, support or slicing. Edge closure alone cannot detect every self-intersection or nested shell.

Rotate the actual mesh in quarter turns, scale uniformly by percentage or try **Netz reparieren**. Repair removes repeated and degenerate triangles, reorients faces and triangulates simple planar boundary loops up to 4096 vertices. It can cover intended openings. Inspect the result, undo if needed and check any remaining defects in a slicer. Keep a separate source copy. Up to four edits can be undone per tab, subject to memory limits. STL export centers the part in XY and places its lowest point at Z=0. Assembly structure, original placement, units and materials are lost on STL export.
