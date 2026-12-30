# FacetDeck · STEP and STL viewer for Windows

[![Windows checks](https://github.com/Ex0ry/FacetDeck/actions/workflows/tests.yml/badge.svg)](https://github.com/Ex0ry/FacetDeck/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/Ex0ry/FacetDeck)](https://github.com/Ex0ry/FacetDeck/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

FacetDeck is a local 3D viewer for Windows x64. Open CAD parts and triangle meshes in separate tabs, check whether a model fits your print bed, and send an STL copy to your slicer. Models stay on your PC. Viewing and print preparation require no account or cloud service.

[Download FacetDeck Setup for Windows x64](https://github.com/Ex0ry/FacetDeck/releases/latest/download/FacetDeck-Setup-x64.exe)

## Product demo

Watch the 80-second walkthrough in English. See how to measure an 8 mm bore, check overhangs and prepare three printable samples. The [fit test](#print-a-fit-test) starts at **0:53**.

https://github.com/user-attachments/assets/52f043a4-5fb1-44a3-8a7d-31a2f75c5c67

<details>
<summary>View a screenshot of the 3D viewer and print inspector</summary>

![FacetDeck model viewport, file tabs and 3D print inspector](docs/images/preview.png)

</details>

## What to try first

1. Open a part, choose **3D print → Print** and run the mesh check. Each edge count and measurement has its own row. Pick an overhang threshold or move the Z section through the interior.
2. Select **Layers** for a filament preview, starting at **0.20 mm**. Use **−** and **+** beside the layer number or enter a Z height in millimetres. All parts share a build plane. Lines are grouped when zoomed out and resolve into individual layers up close. The preview illustrates the surface. Check the actual toolpaths in your slicer.
3. With multiple parts in one view, use **Material** to isolate, hide, color or align individual parts. **Tools** combines loaded tabs on a new plate, compares print orientations and arranges parts with clearance. Review the result before slicing.
4. Choose **Open in slicer** to send the visible geometry as an STL copy. Pick an installed slicer or browse to its local executable. Colors and source assembly metadata are absent from STL.

## Check wall thickness and bed contact

Run **3D print → Print → Check mesh**. Highlight faces next to open edges or edges shared by more than two triangles. FacetDeck counts shells connected by shared edges and can highlight entire shells above the bed. The contact percentage compares the area of triangles on the build plane with the model's XY bounding rectangle. Rotate the model using the print tools to compare poses.

For a closed solid, select **Check wall thickness** and enter your slicer's extrusion width. FacetDeck probes inward from up to 16,000 triangle centers and marks sampled faces in red when a roughly opposing surface is closer than that width. Toggle the highlight or move the Z section to see inside. Small features between samples, islands within a connected shell and curved first layers can escape these checks. Confirm the result in your slicer's layer preview.

## Print a fit test

https://github.com/user-attachments/assets/dd9ee94b-083f-41aa-b004-9ae8faaab8c4

1. Open a closed mesh and choose **3D print → Tools → Fit test**. Select the top, front or right view. The selected face of the cutout will point up on the bed.
2. Drag a rectangle around the feature. Set the start and end depths in millimetres from the front of the model in this view. The cut extends through the entire model by default. Leave enough material around an opening for the largest clearance.
3. Choose up to three distinct clearances from −1.00 to +1.00 mm and optionally include the original size. The default samples use +0.10, +0.20 and +0.30 mm **per side**. On a vertical 8 mm bore, +0.10 mm produces an approximately 8.20 mm bore. Outer walls move inward by the same amount per side. Negative values reverse the effect.
4. Choose **Create fit test**. FacetDeck closes the cut faces and arranges the samples on a new plate, leaving the source tab intact. The optional breakaway tabs carry the engraved values in millimetres. Remove the tab before checking an adjacent mating surface.
5. Inspect the new tab, then choose **Open in slicer** or **Save STL copy**. To export a single variant, isolate it under **Material**.

Zero clearance preserves the cropped surfaces. For nonzero clearance, FacetDeck offsets all contours in the selected plane, including the cut edges. Slopes are approximated with steps up to 0.1 mm high. Reduce the depth or choose another view for complex slopes. Review thin walls, separate pieces, support needs and label placement in your slicer.

## Check for updates

FacetDeck checks the public [GitHub releases](https://github.com/Ex0ry/FacetDeck/releases) shortly after launch and hourly while open. A banner links to the newer stable release. Closing it dismisses that version. Choose **••• → Check for updates** to check again or turn off **Automatically check for updates** to keep checks manual.

The check requests public release metadata from `api.github.com`. It sends no models, local paths or recent files. Automatic failures are silent, and the viewer works offline. You choose whether to download and install an update.

## Install on Windows

### Setup wizard

1. Download **FacetDeck-Setup-x64.exe** and close any running copy of FacetDeck.
2. Choose a folder and optional desktop shortcut. Setup downloads the locked runtime and dependencies for your Windows account. Allow a few minutes on the first install.
3. Open **FacetDeck** from Start. Choose **Default apps** in the menu to select your file types in Windows.

Run the wizard again in the same folder to upgrade. To uninstall, open **Settings → Apps → Installed apps → FacetDeck**. If you previously used the ZIP, close the old viewer before installing and keep any personal files when retiring its folder.

Setup and the launcher are unsigned. You need internet access during setup and an OpenGL 3.3 capable driver.

### Portable ZIP

Download the **portable-x64.zip** asset from the [latest release](https://github.com/Ex0ry/FacetDeck/releases/latest). Extract the entire folder, then double-click **FacetDeck.exe**. Keep the runtime folder beside the launcher when moving it. The portable copy works offline and leaves file associations alone. Windows may retain user settings and recent file paths.

### Microsoft Store

The [MSIX build guide](docs/STORE.md) covers packaging for Partner Center. The Store edition will be linked here after certification.

## Supported file formats

| Geometry | Extensions |
| --- | --- |
| CAD surfaces tessellated for viewing | STEP, STP, IGES, IGS, BREP |
| Triangle meshes and scene geometry | STL, OBJ, PLY, OFF, 3MF, GLB, glTF |

Keep companion files next to the model. The viewer focuses on surfaces. It omits original textures, animation, standalone curves and point clouds.

## Inspect a model

Open **More → Keyboard shortcuts** to customize 26 commands. Click a field, press the new keys and select **Apply**. Use **×** to clear a binding. The shortcuts below are the defaults.

Drop files into the window or press **Ctrl+O**. When you select several files, choose **All on one new plate** or **One tab per file**. On a shared plate, FacetDeck keeps each file together as one selectable part and leaves 3 mm between parts. If the layout exceeds the configured bed, you can still inspect the whole selection. Existing tabs stay open.

With separate tabs, the visible file loads first. Click a waiting tab to load it as soon as the current import finishes. Three dots indicate a queued file, an orange ring marks the current import and a red exclamation mark indicates an error. Press **F5** to retry.

Left-drag to orbit, right-drag to pan and scroll to zoom. Double-click to fit the model. Use **Ctrl+Tab** to switch tabs and **Ctrl+W** to close one. Choose **••• → Language** to follow the system or select English, Deutsch, Español or Français. On a German installation, look for **Sprache / Language**.

- **Browse a folder.** Press **←** or **→** or use the arrows in the footer. FacetDeck steps through supported files in numeric filename order, so part 2 comes before part 10. It reuses the current tab, keeps edited or busy tabs open and selects an existing tab if the file is already open. Shared plates and generated fit tests stay separate.
- **Keep the camera.** Turn on **Keep view** in the footer to carry rotation, zoom and pan between file tabs. Each model is still centered and scaled to its own largest dimension. Use the comparison window for a common scale.
- **Manage tabs.** Right-click a tab to pin it or close other unpinned tabs. **Ctrl+Shift+T** reopens a recently closed file or shared plate from its sources. Discarded edits and generated plates cannot be restored. **Ctrl+E** reveals a file in Explorer and **Ctrl+Shift+C** copies its path.
- **Focus on the model.** Press **Tab** to hide the controls and **Esc** to bring them back. Hold **Shift** and double-click to zoom at the pointer. Click a dimension to copy it, or click the status bar values to copy all three dimensions.
- **See inside.** Toggle wireframe with **W**, inspect a section, or preview a filament finish with 0.20 mm layer lines. Save the viewport as a PNG with **Ctrl+S**.
- **Measure a fit.** Press **M** and pick two points on the model. Read the distance and X, Y and Z offsets. Press **Esc** to leave measurement mode.
- **Check printability.** Open the 3D print panel to compare dimensions with your bed, count open and overused edges, inspect volume and highlight overhangs at an adjustable angle.
- **Prepare parts.** Rotate, scale or repair a mesh. Auto-orientation evaluates six axis-aligned positions and candidates from planar faces. Work with multiple parts, split disconnected STL components on demand and pack parts on a rectangular bed.
- **Export a copy.** Save a separate STL or pass an STL copy to a local slicer. Review supports, toolpaths and machine settings in the slicer before printing.

Print checks assume Z up and one millimetre per display unit. Verify the scale of unitless files. Overhangs, orientation and packing are estimates. Repair can fill intentional openings. Section and filament previews affect appearance only. STL loses colors, assembly structure and units.

### Compare model revisions

When the active local file changes, choose **Reload**, **Compare** or **Ignore**. **Reload automatically** is optional. The old view stays available if the new export fails to load. Edited previews require an explicit choice.

Right-click a tab and choose **Compare with…** to select another tab or file. Hold **Space** to see A and release to see B. Both use the same camera and physical scale. Choose **Original position** when both files have a shared coordinate frame, or **Align centers** to ignore placement. **Overlay** blends both versions. **Difference** shows added material in green and removed material in red, with volumes in mm³. This calculation requires closed solids and accepts up to 500,000 input triangles combined and 500,000 per result. Check that the source units match.

### Position parts on a print bed

Select **Tools → Lay face on bed** and click an outer face. On a shared plate only that part turns. Use **Tools → Align parts** to pick the moving part (orange) and its reference (blue) in the view. Align a minimum, center or maximum on X, Y or Z. Use **Place** to stack parts or put them side by side with a gap, or **Offset** to enter precise translations. **Ctrl+Z** undoes the last edit.

The Z section fills cuts in consistently oriented, closed solids in orange and preserves openings. Inspect broken meshes with **Check mesh** first. Moving the section does not alter the exported geometry.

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
