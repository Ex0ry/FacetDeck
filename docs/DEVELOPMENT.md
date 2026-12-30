# Developing FacetDeck on Windows

Follow the [source setup](../README.md#run-from-source) in a separate clone. Use Windows x64, Python 3.12 and an interactive desktop with OpenGL 3.3 for rendering checks. Close other instances before manually opening files. FacetDeck forwards file requests to the running window.

## Project map

| Path | Responsibility |
| --- | --- |
| `facetdeck/viewer.py`, `facetdeck/tabs.py` | Qt window, local single-instance socket, tab cameras, import queue and mesh cache |
| `facetdeck/browse.py` | Folder indexing, natural filename order and bounded neighbor prefetch |
| `facetdeck/live.py`, `facetdeck/revisions.py`, `facetdeck/tabactions.py` | Active source watcher, safe reload and tab operations |
| `facetdeck/compare.py`, `facetdeck/difference.py` | A/B, common coordinate frame, overlays and on-demand solid differences |
| `facetdeck/section.py`, `facetdeck/rendercache.py`, `facetdeck/budgets.py` | Layer shader, stencil caps, GPU buffers, fit bounds and memory budgets |
| `facetdeck/measure.py`, `facetdeck/place.py` | Indexed face picking and placement of a selected part on a support face |
| `facetdeck/models.py`, `facetdeck/assets/formats.txt` | CAD tessellation, scene transforms, mesh loading and registered extensions |
| `facetdeck/viewport.py` | OpenGL buffers, shading, overlays and camera input |
| `facetdeck/inspector.py`, `facetdeck/printing.py` | Inspection controls, background mesh operations, orientation and STL copies |
| `facetdeck/fit_dialog.py`, `facetdeck/fit_samples.py` | Orthographic region selection, solid cuts, planar clearance offsets and engraved tabs |
| `facetdeck/updates.py` | Asynchronous stable release checks, notification and dismissal settings |
| `facetdeck/assembly.py`, `facetdeck/packing.py`, `facetdeck/materials.py` | Part transforms, print-bed layout and filament appearance |
| `facetdeck/slicers.py` | Local slicer discovery and process arguments |
| `facetdeck/i18n.py`, `facetdeck/assets/translations.json` | German source text, English, Spanish and French translations and locale formatting |
| `windows/`, `tools/` | Online setup, launcher, file associations, icon generation and release packaging |
| `tests/`, `docs/images/` | Generated-fixture tests and reviewed public images |

## Verify a checkout

Run from the root after `uv sync --locked`. The rendering test opens a window and writes PNGs. Use a disposable checkout for visual tests and inspect generated images before staging.

```powershell
uv run --locked ruff check facetdeck tests tools
uv run --locked ruff format --check facetdeck tests tools
uv run --locked -m tests.test_languages
uv run --locked -m tests.test_models
uv run --locked -m tests.test_printing
uv run --locked -m tests.test_fit_samples
uv run --locked -m tests.test_updates
uv run --locked -m tests.test_slicers
uv run --locked -m tests.test_materials
uv run --locked -m tests.test_assembly
uv run --locked -m tests.test_packing
uv run --locked -m tests.test_view
uv run --locked -m tests.test_open_files
uv run --locked -m tests.test_browse
uv run --locked -m tests.test_revisions
uv run --locked -m tests.test_live
uv run --locked -m tests.test_difference
uv run --locked -m tests.test_compare
uv run --locked -m tests.test_section
uv run --locked -m tests.test_rendercache
uv run --locked -m tests.test_tabactions
uv run --locked -m tests.test_shortcuts
uv run --locked -m tests.test_measure
uv run --locked -m tests.test_workbench
uv run --locked -m tests.test_explorer
uv run --locked -m tests.test_fit_ui
```

Use a synthetic file with a known size. Check its dimensions before and after import, then rotate it, switch tabs and return. Confirm the camera and edited geometry survive the switch. Try changing language with the inspector open. Verify the language persists after restart and that localized labels leave model paths untouched.

For print work, inspect the overhang overlay with consistent normals. The fit estimate uses a rectangular bed and current model extents. Packing uses bounding rectangles, so a failed placement can still have a valid arrangement. Orientation searches a finite set of directions. Neither check simulates support, infill, adhesion or toolpaths. Repair attempts to triangulate simple planar boundary loops of up to 4096 vertices. Review intentional openings after repair. STL export shifts the lowest point to Z=0. Reimport a disposable copy to verify dimensions and placement. Keep source geometry separate.

The fit-test suite checks per-side clearances, connected solids, closed caps, engraving and an STL round trip. The OpenGL interaction test stages a local copy with a mocked slicer in a temporary directory. Set `FACETDECK_TEST_IMAGES` to an existing scratch folder to inspect the selection, plate and synthetic notification. The update suite uses temporary settings and simulated replies. Keep the GitHub request out of window construction so unrelated UI tests stay offline.

## Startup and rendering

Explorer can launch one process per selected file. Both Windows launchers use `windows/OpenRequest.cs` to forward paths to the viewer's local pipe during startup and while it runs. The viewer starts loading the first file immediately and groups requests arriving within 250 ms of one another. Test a cold start with twelve files and verify one window, one layout prompt and all twelve models.

The viewer queues imports in the background. Binary STL uses packed NumPy records. CAD bindings and heavier mesh libraries load on demand. Keep OpenGL calls on the GUI thread. Rotation should reuse the current vertex buffer and the viewport should remain idle between interactions. The CPU cache targets one eighth of available physical memory, bounded to 96–1024 MiB. Inactive, unmodified meshes over 512 MiB can be evicted individually. The GPU cache uses available driver memory when reported, with a conservative fallback. It keeps at most 32 entries per context. Each tab retains up to four undo steps, subject to the 256 MiB history target. The recent menu stores up to ten local paths in per-user Qt settings. The active mesh, undo history and importer allocations also consume memory.

The running import is separate from the waiting queue. Each time it finishes, the active tab has priority. Folder navigation uses a single background worker and a directory watcher on local drives. After 300 ms of idle time it prepares neighboring binary STL files up to 32 MiB each or reads up to 8 MiB of other local files into the OS cache. The prepared mesh cache uses at most 96 MiB of the CPU mesh budget. The import worker checks the file size and timestamps before reusing a mesh. Keep speculative reads away from network drives and offline cloud placeholders.

Measure launch to first window, launch to first rendered model and opening an additional tab separately. For batch imports also measure from the layout choice to the first frame of the selected model, then to the end of the queue. Record driver, file type and triangle count. Exclude fixture generation from startup measurements.

## Windows integration

Run these commands from a permanent checkout only when you intend to change the current user's installation. A normal development launch requires no registration.

- `pwsh -File windows/install.ps1 -Defaults` builds the launcher, registers the viewer and opens Windows Default Apps.
- `pwsh -File windows/associations.ps1` checks effective file handlers. Its optional `-Apply` switch sets per-user class defaults for all registered formats. An explicit Windows user choice takes precedence.
- Choose replacement defaults before running `pwsh -File windows/install.ps1 -Uninstall` to remove registration and shortcuts. Remove the installation folder separately after verifying that it contains no files you want to keep.

Use `pwsh -File tools/package.ps1` for an intermediate source ZIP. Check the allowlist when adding modules and assets. Validate the extracted package in a clean Windows environment, including opening files from Explorer, before shipping. Follow the [contribution guide](../CONTRIBUTING.md) for review and privacy checks.

## Windows wizard

Install Inno Setup 6 and run `./tools/wizard.ps1 -Archive ./dist/FacetDeck-<version>-windows-x64.zip` after packaging. The wizard uses the ZIP allowlist. Check a fresh install, an upgrade in place, the default app page and removal under Installed apps. Use a disposable account for uninstall tests. The installer stores its online dependency log locally. Keep it private.

## Release system test

On a disposable Windows x64 runner, run `./tools/system-test.ps1 -Installer <setup.exe> -Portable <portable.zip>`. This installs the wizard into a temporary directory, imports a generated triangle in the actual app, opens two file paths through the launcher, checks the same window handles the second request, and uninstalls. The test then moves the extracted portable folder and repeats the viewer checks. Use an interactive machine for framebuffer verification with `tests.test_view`. Never run the installation test on a contributor's regular account.
