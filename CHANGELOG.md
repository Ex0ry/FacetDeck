# Changelog

## 0.6.0

### Inspect, compare and align parts

Click **Tools → Lay face on bed** and choose the face that should sit on the bed. On a shared plate, choose **Align parts** and pick the moving part and its reference directly in the view. Align one axis at a time, stack parts with a gap or enter offsets. Use **Ctrl+Z** to undo.

**Layers** now shows the whole plate at a common height. Step through individual layers or enter a Z height. Orange faces mark the cut through a closed solid. Through holes stay open.

Re-export a local file to see a reload prompt. Compare the new revision first, or enable automatic reload for unchanged previews. Right-click a tab to compare two files at the same scale. Hold **Space** for A and release for B, overlay them, or calculate the material added and removed between closed solids.

The viewer caches GPU geometry and camera bounds, builds a spatial index for measurement and reduces render resolution while moving large meshes. Pin important tabs, reopen recently closed files, copy dimensions, or press **Tab** to focus on the model.

## 0.5.0

### Browse and compare model revisions

Use the left and right arrow keys or the folder controls to move between supported files. FacetDeck prepares nearby local files in the background. Turn on **Keep view** to compare revisions from the same angle, zoom and pan. Edited previews stay open in their own tabs.

When opening multiple tabs, FacetDeck prioritizes the visible model. Selecting another waiting tab moves it to the front of the queue. Each tab shows whether its file is waiting, loading or failed to open.

## 0.4.0

### Open several files in one window

Select multiple files in Explorer, drop them into FacetDeck or use **Ctrl+O**. Choose **All on one new plate** to arrange the files together with 3 mm spacing, or **One tab per file** to inspect them separately. Existing tabs stay open.

The Windows launchers now forward simultaneous open requests to one viewer, including during startup. Single files start loading immediately. You can see the running version next to the FacetDeck logo and in the three-dot menu.

## 0.3.0

### Check wall thickness and bed contact

Open **3D print → Print → Check mesh** to see how much of the model touches the bed and how many separate shells it contains. Highlight shells that sit entirely above the bed, or show faces next to open edges and edges shared by more than two triangles.

For a closed solid, select **Check wall thickness** and enter your slicer's extrusion width. FacetDeck marks thin spots in red. Use the Z section to look inside the model.

The wall check samples up to 16,000 triangle centers and can miss small features. Check the layer preview in your slicer before printing.

## 0.2.1

### Faster STL export and slicer handoff

**Open in slicer** and **Save STL copy** now write triangles in batches, skipping the vertex merge that slowed down large models. Both actions show the percentage of triangles written. Once the STL is ready, FacetDeck shows when it starts the slicer.

## 0.2.0

### Print a fit test

Select **3D print → Tools → Fit test** and draw a rectangle around a hole, slot or connector. Choose the cutting depth and compare up to three clearances alongside an optional original-size reference. Each sample can carry an engraved breakaway tab. Save the new plate as an STL or open it in your slicer.

The defaults are +0.10, +0.20 and +0.30 mm per side. Positive values enlarge openings and reduce outer dimensions. Use a closed mesh. With nonzero clearance, sloped walls are approximated in layers up to 0.1 mm high.

### Get notified about new releases

FacetDeck checks GitHub for stable releases shortly after startup and hourly while open. Use the three-dot menu to check manually or disable automatic checks. Your models stay local. You choose when to download and install an update.

**Upgrading from 0.1.x?** Download the Windows setup below and run it in your existing installation folder, or extract the portable ZIP into a new folder. Update notifications start with this version.

## 0.1.2

- Choose **Keyboard shortcuts** in the three-dot menu to remap 19 commands. Conflicts are flagged before saving. Clear a shortcut or restore the defaults in one click.
- Button hints and menu labels follow the saved keys and the selected interface language.

## 0.1.1

- Install with the Windows setup wizard in English or German. Choose a destination and optional desktop shortcut. Remove the app from Windows Settings.
- Unzip the portable build and open FacetDeck.exe offline.
- Test the Windows installer and the relocated portable app before publishing.
- Measure distances and axis offsets directly on a model with M.
- Fixed broken characters in the GitHub guide.

## 0.1.0

First public Windows x64 preview. Setup is online, per user and unsigned.

**Install**: download the Windows x64 ZIP below, extract the entire folder in a permanent location and run **Setup.cmd**. The first setup needs internet access. Check the SHA-256 digest against **SHA256SUMS.txt**. The launcher is unsigned.

- Keep one native window from loading to the rendered model. Explorer sends subsequent files to the same window and waits for acknowledgement.
- Compare solid, wireframe and layer views. The default 0.20 mm layer preview is a visual approximation. No toolpaths are generated.
- Preview filament, metal, glass and resin finishes with custom colors. Inspect assemblies, isolate parts and align them using bounding boxes.
- Compare print orientations and pack visible parts with a configurable gap. Check the proposed layout in your slicer.
- Send an STL copy of visible geometry to a local slicer, including Cura, PrusaSlicer, OrcaSlicer and Bambu Studio.

- Open STEP, STL and ten more extensions in tabs. Switch cameras, zoom, use wireframe and save PNG views.
- Check print volume, mesh edges and overhangs. Rotate, scale, repair planar holes and export an STL copy with undo history.
- Switch between English, German, French and Spanish from the toolbar menu. Use Windows Settings to select default file handlers.
- Includes an online setup for the current Windows user. The launcher is unsigned.

See README.md for requirements and geometry limitations.
