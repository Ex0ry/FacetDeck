# FacetDeck Â· STEP and STL viewer for Windows

[![Windows checks](https://github.com/Ex0ry/FacetDeck/actions/workflows/tests.yml/badge.svg)](https://github.com/Ex0ry/FacetDeck/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/Ex0ry/FacetDeck)](https://github.com/Ex0ry/FacetDeck/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

FacetDeck is a local 3D viewer for Windows x64. Open CAD parts and triangle meshes in separate tabs, check whether a model fits your print bed, and send an STL copy to your slicer. Models stay on your PC. Viewing and print preparation require no account or cloud service.

[Download the Windows x64 ZIP from the latest release](https://github.com/Ex0ry/FacetDeck/releases/latest)

![FacetDeck model viewport, file tabs and 3D print inspector](docs/images/preview.png)

## What to try first

1. Open a part, choose **3D print → Print** and run the mesh check. Each edge count and measurement has its own row. Pick an overhang threshold or move the Z section through the interior.
2. Select **Layers** for a filament preview, starting at **0.20 mm**. In **Material**, pick a color and finish. The layer pattern is generated on the GPU and fades below pixel size. Solid view stays smooth. This is a surface approximation, not a G-code simulation.
3. With multiple parts in one view, use **Material** to isolate, hide, color or align individual parts. **Tools** combines loaded tabs on a new plate, compares print orientations and arranges parts with clearance. Review the result before slicing.
4. Choose **Open in slicer** to send the visible geometry as an STL copy. Pick an installed slicer or browse to its local executable. Colors and source assembly metadata are absent from STL.

## Install on Windows

1. Download the **FacetDeck Windows x64 ZIP** under **Assets**. Extract the entire archive to a short, permanent folder you can write to, such as `D:\Apps\FacetDeck`.
2. Run **Setup.cmd** from the extracted folder. The online setup downloads uv, installs managed Python 3.12.13 locally, creates a project environment and builds the Windows launcher.
3. Open **FacetDeck.exe**. In Windows **Settings â†’ Apps â†’ Default apps â†’ FacetDeck**, choose the extensions you want to open by double-click. You can reopen this page from **â€¢â€¢â€¢ â†’ Default apps**.

The launcher is unsigned. If your organization restricts scripts or unsigned apps, ask your administrator before installing. The viewer requires an OpenGL 3.3 capable driver.

## Supported file formats

| Geometry | Extensions |
| --- | --- |
| CAD surfaces tessellated for viewing | STEP, STP, IGES, IGS, BREP |
| Triangle meshes and scene geometry | STL, OBJ, PLY, OFF, 3MF, GLB, glTF |

Keep companion files next to the model. The viewer focuses on surfaces. It omits original textures, animation, standalone curves and point clouds.

## Inspect a model

Drop files into the window or press **Ctrl+O**. Left-drag to orbit, right-drag to pan and scroll to zoom. Double-click to fit the model. Use **Ctrl+Tab** to switch tabs and **Ctrl+W** to close one. Choose **â€¢â€¢â€¢ â†’ Language** to follow the system or select English, Deutsch, EspaÃ±ol or FranÃ§ais. On a German installation, look for **Sprache / Language**.

- **See inside.** Toggle wireframe with **W**, inspect a section, or preview a filament finish with 0.20 mm layer lines. Save the viewport as a PNG with **Ctrl+S**.
- **Check printability.** Open the 3D print panel to compare dimensions with your bed, count open and overused edges, inspect volume and highlight overhangs at an adjustable angle.
- **Prepare parts.** Rotate, scale or repair a mesh. Auto-orientation evaluates six axis-aligned positions and candidates from planar faces. Work with multiple parts, split disconnected STL components on demand and pack parts on a rectangular bed.
- **Export a copy.** Save a separate STL or pass an STL copy to a local slicer. Review supports, toolpaths and machine settings in the slicer before printing.

Print checks assume Z up and one millimetre per display unit. Verify the scale of unitless files. Overhangs, orientation and packing are estimates. Repair can fill intentional openings. Section and filament previews affect appearance only. STL loses colors, assembly structure and units.

## Run from source

Use [uv](https://docs.astral.sh/uv/) on Windows x64 with Python 3.12. Run these commands in PowerShell from the checkout root.

```powershell
uv sync --locked
uv run --locked -m facetdeck.viewer
```

See the [development guide](https://github.com/Ex0ry/FacetDeck/blob/main/docs/DEVELOPMENT.md) for architecture, checks and Windows integration. [Contributions](https://github.com/Ex0ry/FacetDeck/blob/main/CONTRIBUTING.md) are welcome. [Report vulnerabilities privately](https://github.com/Ex0ry/FacetDeck/security/advisories/new).

## License

FacetDeck is available under the [MIT license](LICENSE). Dependencies have their own [licenses and notices](THIRD_PARTY.md).

## Releases and checks

[Changelog](CHANGELOG.md) · [Contributing](https://github.com/Ex0ry/FacetDeck/blob/main/CONTRIBUTING.md) · [Code of conduct](https://github.com/Ex0ry/FacetDeck/blob/main/CODE_OF_CONDUCT.md) · [Security](https://github.com/Ex0ry/FacetDeck/blob/main/SECURITY.md)

Open an issue with a minimal, synthetic reproduction if a file fails to load. For proposed changes, include a screenshot or measured difference where possible. If you use FacetDeck regularly, a star helps other makers find the project.
