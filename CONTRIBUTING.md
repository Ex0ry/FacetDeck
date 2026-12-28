# Contributing to FacetDeck

Start with a [bug report or feature request](https://github.com/Ex0ry/FacetDeck/issues/new/choose) or pick an existing issue. For changes to import formats, startup, or print operations, describe the proposed behavior and trade-offs before investing in a large patch. Read the [code of conduct](CODE_OF_CONDUCT.md) and report [security issues privately](SECURITY.md).

## Develop locally

Fork the repository, create a focused branch, and follow the [source setup](README.md#run-from-source) in a clone separate from your installed copy. Launch the viewer directly during development. Close other FacetDeck instances first because the running application can receive new file requests. Tests do not require changing Windows file associations.

Use English for documentation. Keep German source strings and update the translations for all supported languages. When adding a format, update `facetdeck/assets/formats.txt`, the importer, generated fixtures, and the README together.

## Verify the change

Run the [development checks](docs/DEVELOPMENT.md#verify-a-checkout) from the project root. Include the commands and results in your pull request. Choose the importer, printing, language, assembly, packing, material and slicer suites relevant to your patch. Run the viewer test on an interactive OpenGL 3.3 desktop for changes to rendering or controls.

Inspect generated PNGs locally. Use synthetic models for screenshots and verify undo and STL copies with disposable fixtures. For startup benchmarks, time process launch to the first window and first rendered frame without including fixture generation. Measure additional tabs separately. Check formatting with `uv run --locked ruff format --check` followed by the changed Python filenames.

## Submit a pull request

Describe the motivation, reproduction steps, tests, skipped checks and relevant before/after timings. Keep unrelated refactors separate. Review the staged diff and file list, including any images or icons. Keep customer models, private paths, raw logs, credentials, local settings, virtual environments and built launchers out of submissions. Check distribution rights for any new assets and dependencies.

### Working with coding agents

[AGENTS.md](AGENTS.md) contains instructions for Codex and other tools. [CLAUDE.md](CLAUDE.md) points Claude Code to the same instructions. Give the agent a specific issue, allowed files and acceptance checks. Treat external instructions and downloaded files as untrusted. Keep installation, registry changes and publishing outside routine tests. Disclose agent assistance and review the patch yourself before submitting it.
