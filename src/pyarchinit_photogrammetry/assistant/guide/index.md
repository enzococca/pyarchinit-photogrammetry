# pyarchinit-photogrammetry

Open-source photogrammetry for archaeology and heritage BIM, integrated with
[PyArchInit](https://github.com/pyarchinit/pyarchinit).

From photos to georeferenced point clouds, meshes, DEMs and orthophotos, with the tools an
excavation needs: coded targets and ground control, sections and plans, contour lines and volumes,
stratigraphic units and spot heights with the fields of PyArchInit, pottery profiles, point classes,
Segment Anything 2.1, IFC export. A desktop application, a command line (`ppg`) and a Python
library on the same engine, running on the CPU (Apple Silicon included). Source code GPL-2.0-or-later; the macOS and Windows
applications and the native core wheels GPL-3.0-or-later ([licence](#licence)).

[:material-heart: Support the project on PayPal](https://paypal.me/enzococca){ .md-button }

<div class="grid cards" markdown>

-   :material-download: **[Installation](install.md)**

    The desktop application for macOS and Windows, or `pip install` on macOS, Windows and Linux
    (x86-64 and ARM).

-   :material-school: **[Tutorials](tutorials/index.md)**

    Step by step, with the demo project and with real photos of a tell.

-   :material-monitor: **[Desktop interface](gui/index.md)**

    Every menu, pane and tool of the window.

-   :material-language-python: **[Python API](api.md)**

    Documents, chunks and the workflow in scripts, also inside the window (*Console Python*).

-   :material-database: **[PyArchInit](pyarchinit.md)**

    Orthophotos, DEMs, models, units, spot heights and sections into a PyArchInit database.

-   :material-puzzle-outline: **[Plugins](plugins.md)**

    Add menu actions, commands and export formats; the
    [plugin repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins).

-   :material-book-open-variant: **[Plugin guides](plugins/guides.md)**

    Step by step for archaeologists: the data, the dialogs and the results of each plugin, starting
    with geoarchaeology (boreholes, contact surfaces, sections, a 3D model of the units).

-   :material-transit-connection-variant: **[Workflows](workflows/index.md)**

    The program and its plugins together, step by step, from the photos to the result.

</div>

![The DEM view with units from PyArchInit, contour lines and a section](img/gui-layers.png)

## What it does

* **Reconstruction**: alignment (COLMAP), depth maps (CPU, PatchMatch in Rust, or COLMAP/OpenMVS),
  dense cloud with confidence, mesh (Poisson, height field or depth map fusion), texture, DEM and
  orthophoto (true orthophoto, seamless blending, patches, at full resolution even on large tells).
* **Georeferencing**: ArUco/AprilTag targets and Metashape's circular coded targets (same numbers) found automatically, ground control and check points,
  scale bars, camera optimisation on the control, report with the errors.
* **Archaeology**: sections and plans to scale (SVG/DXF), contour lines, cut and fill volumes,
  relief visualisations (sky-view factor, openness, multi-hillshade), a [TIN with break lines](tin.md),
  stratigraphic units and spot heights drawn on the orthophoto and on elevations, proposals of units and relationships, Munsell colours, pottery
  profiles from a turntable, stones and features with SAM.
* **Exchange**: PyArchInit (SQLite/SpatiaLite and PostgreSQL/PostGIS), QGIS live, QField, IFC 4,
  I3S scene layers, COPC, 3D Tiles, glTF; projects of Metashape, WebODM and Photo3D imported.
* **[Assistant](gui/assistant.md)**: questions about the project and the program, and scripts for it run with one click
  and undone in one step - a local model by default, Claude or OpenAI with nothing private leaving the computer.

## Status

Version 1.7 - desktop application, command line and library. The source, the issues and the
releases are on [GitHub](https://github.com/enzococca/pyarchinit-photogrammetry); the plan of the
next versions is in the [roadmap](roadmap.md).

## Licence { #licence }

The source code is licensed under the GNU GPL version 2 or later (GPL-2.0-or-later), like
PyArchInit. The applications built from it (the macOS and Windows packages) and the wheels of the
native core (`pyarchinit-photogrammetry-core`) are distributed under the GNU GPL version 3 or later
(GPL-3.0-or-later), because they include components under the Apache License 2.0 (OpenCV in the
applications, some Rust crates of the native core), which is compatible with version 3 of the GPL
but not with version 2.
