# Contributing to FacetDeck

Fork the repository, create a focused branch and use the source setup in README.md. Work in a separate clone from your installed copy. Launch the viewer directly during development. A running instance of the same application can receive new file requests.

## Checks

```powershell
.\.venv\Scripts\python.exe test_models.py
.\.venv\Scripts\python.exe test_view.py
```

The first test generates temporary CAD and mesh fixtures for every registered extension and checks extents and malformed input. The second needs an interactive desktop and OpenGL 3.3. It checks framebuffer content, view changes, wireframe, tab switching and closing. Inspect the generated PNGs locally. Use generated models for screenshots. For startup benchmarks, time process launch to first window and first rendered frame without including fixture generation.

Submit a pull request with the motivation, reproduction steps, tests and relevant before/after timings. Disclose agent assistance and review the patch yourself. Run format checks with `uvx ruff format --check *.py` or pass individual filenames. Keep machine-specific paths, logs, credentials, local settings, virtual environments, compiled launchers and customer files private. Report security issues privately to the maintainer. Check distribution rights before submitting any assets or dependencies.

Run .\.venv\Scripts\python.exe test_printing.py for geometry checks. Verify print edits, undo and STL copies with synthetic fixtures only.
