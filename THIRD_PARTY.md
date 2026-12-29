# Third-party software

The MIT license in LICENSE covers FacetDeck's own code and artwork. The online setup downloads its tools and dependencies separately. The portable ZIP contains the Python runtime, locked libraries and license notices. Retain the package notices if you redistribute an installed environment.

| Component | Origin and license information |
| --- | --- |
| Python | [CPython](https://docs.python.org/3/license.html) via [python-build-standalone](https://github.com/astral-sh/python-build-standalone). See the runtime's bundled notices. |
| uv | [Astral uv](https://github.com/astral-sh/uv), MIT or Apache-2.0. Used during setup. |
| PySide6 Essentials and Shiboken6 | [Qt for Python](https://www.qt.io/licensing/open-source-lgpl-obligations), LGPL-3.0 or GPL alternatives. These modules load dynamically. |
| cadquery-ocp-novtk and cadquery-ocp-proxy | [OCP](https://github.com/CadQuery/OCP), Apache-2.0 bindings for [Open CASCADE Technology](https://dev.opencascade.org/resources/licensing). OCCT uses LGPL-2.1 with an exception. |
| NumPy, SciPy | [NumPy](https://github.com/numpy/numpy) and [SciPy](https://github.com/scipy/scipy), BSD-style licenses and additional notices for bundled native libraries. |
| trimesh, mapbox-earcut | [trimesh](https://github.com/mikedh/trimesh) and [earcut bindings](https://github.com/skogler/mapbox_earcut_python), see their MIT and ISC notices. |
| manifold3d | [Manifold](https://github.com/elalish/manifold), Apache-2.0. Used for closed solid intersections, section offsets and engraving. |
| PyOpenGL, NetworkX, lxml | [PyOpenGL](https://github.com/mcfletch/pyopengl), [NetworkX](https://networkx.org/) and [lxml](https://lxml.de/), BSD-style licenses and component notices. |
| Pillow, defusedxml | [Pillow](https://github.com/python-pillow/Pillow) and [defusedxml](https://github.com/tiran/defusedxml), HPND-style and Python Software Foundation licenses respectively. |

See [pyproject.toml](pyproject.toml) for direct requirements and [uv.lock](uv.lock) for the resolved versions. The development group includes [Ruff](https://github.com/astral-sh/ruff) (MIT). The online viewer setup excludes the development group. The portable build retains the installed distributions' license files. See the upstream projects for corresponding sources and build instructions.
