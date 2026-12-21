# A building for HBIM: elements, walls and their state

A standing building surveyed by photogrammetry, made into IFC for a BIM program: the *Architectural elements*
plugin fits columns, mouldings, arches, vaults, doors and windows as parametric solids; the *Masonry* plugin
makes the walls from their faces, with their USM; the *Conservation* plugin puts the state of a face on its
wall; the program exports the stratigraphic units. Each writes its own IFC file: the files are put side by
side in the BIM program.

**Video** - *From the model to IFC* (0:42)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-07-architecture-bim.jpg" src="https://ppg-video.pyarchinit.com/cross-07-architecture-bim.mp4" width="100%"></video>

## What you get

* parametric solids (STEP and IFC) of the architectural elements, each with its fit to the model;
* the walls as `IfcWall`, their thickness measured between two faces, their USM as parts with their
  relationships;
* the decay, the cracks and the interventions of a face as IFC 4.3 surface features on its wall;
* the units of the excavation, or their proxies, in the IFC of the program;
* DXF profiles and sections of the elements, plates of the faces.

## What you need

* A chunk with a **model in metres** (a projected system, or a local frame with a scale), an orthophoto or a
  DEM to draw on in plan, and elevations or sections where the elements are read on them
  ([What you need](../plugins/architecture.md#what-you-need)).
* The plugins **Architectural elements** (with CadQuery, about 900 MB, which it installs), **Masonry** and
  **Conservation** ([Installing a plugin](../plugins/guides.md#install)). CadQuery has no build for Windows
  on ARM.
* A BIM program that opens IFC files, to put them together.

## Steps

### 1. The model, the elevations and the sections

*Workflow > Align photos...*, *Build dense cloud...*, *Build model...*, *Build orthophoto...*; the elevations of
the faces and the sections across the openings and the vaults with *Workflow > Elevations and developments > Elevation
or cylindrical development...* or the *Elevation* button ([Elevations](../gui/processing.md#elevations)).

### 2. The architectural elements

In the *Architectural elements* pane, after *Install CadQuery* ([In short](../plugins/architecture.md#in-short)):

* **Column...**: the region of the column in plan, two heights ([The column](../plugins/architecture.md#the-column));
* **Moulding...**: a path on the plan, on an elevation or a section, or two markers
  ([The moulding](../plugins/architecture.md#the-moulding));
* **Arch / vault...**: a section of the project and a click inside the opening
  ([The arch and the vault](../plugins/architecture.md#the-arch-and-the-vault));
* **Door / window...**: a click inside the opening on the plan; the wall thickness when only one face was
  photographed ([Doors and windows](../plugins/architecture.md#doors-and-windows)).

Read the **fit** of each one: the median, the 90th percentile and the maximum distance of the model from the solid
([Reading the fit](../plugins/architecture.md#reading-the-fit)). Then *Export IFC...* (or *File > Export >
From the plugins > Architectural elements (IFC)*), *Export STEP...* or *DXF...* ([Files and
formats](../plugins/architecture.md#files-and-formats)).

### 3. The walls

In the *Masonry* pane, a **New wall...** with its faces on planes (two faces of the same wall, looking opposite
ways, give its measured thickness), **Shape**, **Find the stones...** and **Measure the stones**, the USM and
**Propose relationships...**, then **Wall IFC...** ([Faces](../plugins/masonry.md#faces),
[Outputs](../plugins/masonry.md#outputs)). The steps are those of [A standing wall](wall.md).

### 4. The state of the faces

In the *Conservation* pane, a campaign on the elevation of a face of the Masonry wall, then **IFC 4.3...**: the
features become `IfcSurfaceFeature` on that wall, with the same GlobalId as in the Masonry file, when the
Masonry plugin is installed ([IFC 4.3](../plugins/conservation.md#ifc-43)).

### 5. The units

*File > Export > Export IFC (BIM)...*: the units drawn, those of a PyArchInit site, or their proxy solids, with or
without the whole survey ([BIM and IFC](../gui/archaeology.md#bim-and-ifc), [What the IFC export contains](../bim.md)).

### 6. Put them together

Open the IFC files together in the BIM program: this is a manual step, since the program and the plugins do
not merge them into one file. Each file is in metres and carries its georeferencing as an `IfcMapConversion`,
each on a round origin of its own: whether they line up depends on how the BIM program reads it, so check them
on an element they share, such as a wall and the features on it.

## At the end

* `<chunk data>/architecture/<id>/` for each element: STEP, STL, the mesh shown and `element.json`; the IFC and
  DXF files you exported;
* the IFC of each wall, the IFC 4.3 of the conservation campaigns, the IFC of the units;
* the plates and the drawings of the faces.

## Pitfalls and time

* **The opening needs a wall in IFC**: the Architectural elements plugin writes a **stand-in wall** around each
  opening - the stretch measured around it - marked as such in its property set. It is not the wall of the
  Masonry plugin: in the BIM program they are two separate elements over the same stretch.
* **Two IFC schemas**: Architectural elements, Masonry and the program write IFC4; Conservation writes IFC 4.3
  (`IFC4X3_ADD2`). Viewers support surface features poorly: most show them as ordinary elements, some not at all.
* **The fit compares the solid with the model**, not with the monument: the model is itself a few millimetres from
  the real surface ([Reading the fit](../plugins/architecture.md#reading-the-fit)).
* **A system that changes later** (references added, another system) leaves the elements in the old frame: the
  plugin refuses them until **Rebuild** ([When the chunk's system changes](../plugins/architecture.md#when-the-chunks-system-changes)).
* **CadQuery's first run** after its installation takes about a minute.
