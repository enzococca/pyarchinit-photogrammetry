# A standing wall, from the photos to the drawings

A wall photographed face by face becomes an elevation of the program; the *Masonry* plugin measures its
shape and its stones and proposes the relationships of its USM; the *Conservation* plugin maps its state
on the same elevation; *PhotoCAD* can vectorise it; the results go to PyArchInit, to DXF and to IFC.

**Video** - *A wall: elevations, stones, conservation* (1:04)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-03-wall.jpg" src="https://ppg-video.pyarchinit.com/cross-03-wall.mp4" width="100%"></video>

## What you get

* an orthophoto and a relief of the face, in metres of the wall (`u` along it, `v` upwards);
* lean, bulge and horizontal sections of the face; the stones, the courses and the mortar share;
* the USM of the face with their relationships, checked by you and written into PyArchInit;
* a conservation campaign: decay areas, cracks with their opening, interventions, the EN 16096 classes;
* plates at scale (SVG, PDF), DXF drawings, tables, a QGIS project, an IFC wall carrying the
  conservation features.

## What you need

* The plugins **Masonry** and **Conservation**; **PhotoCAD** only if you want its vectorisation, which is
  an external paid service ([Installing a plugin](../plugins/guides.md#install)).
* A chunk with a **model in metres** - a projected reference system, or a local frame with a scale - and an
  orthophoto or a DEM to trace the face on in plan
  ([What each step needs](../plugins/masonry.md#what-each-step-needs)).
* SAM 2.1, installed by the program (*Tools > Drawing > Segment Anything (SAM) > Install / update SAM 2.1...*), for the
  stone tool and for the SAM proposals of Conservation.
* PyArchInit connected (*PyArchInit > Connect...*) with the site of the project chosen, to write the units
  and the relationships.

## Steps

### 1. The model of the wall

Photograph the face all along, from a distance that gives the detail of the smallest stones. *Workflow >
Align photos...*, *Build dense cloud...*, *Build model...*, *Build orthophoto...*
([Processing](../gui/processing.md)). Scale bars or control points give the metres
([Scale bars](../gui/photos-markers.md#scale-bars)).

### 2. A face on the wall

In the *Masonry* pane: **New wall...** (a name and a kind), then **Face on a plane...**, two points traced
on the plan; for a round tower, a well or an apse **Face on a cylinder...**; for a polygonal tower
**Polygonal tower...**; for a wall that turns corners **Face along a traced wall...**
([Faces](../plugins/masonry.md#faces)). Each face is an elevation of the program. An elevation made before
with the program's *Elevation* button - on a plane, on a cylinder or along a traced wall - can be taken as a
face as it is (*Existing elevation*).

!!! note "A wall that turns corners"
    The program unrolls a wall that bends round its corners into one elevation (*Workflow > Elevations and
    developments > Wall traced
    on the plan...*, [A wall traced on the plan](../gui/processing.md#a-wall-traced-on-the-plan)). Masonry
    0.2.0 and Conservation 0.3.0 take that elevation as a face, with the program 2.0.0: Masonry measures it
    stretch by stretch (a plane, a lean and a bulge for each stretch, the angle at each corner) and writes one
    IFC wall per stretch; Conservation maps it like any face and fixes its features to the wall of each
    stretch.

### 3. Shape and stones

* **Shape**: lean and bulge, the bulge laid over the elevation; then **Sections...**, and **Compare
  surveys...** when another chunk, already aligned, holds a later survey of the same wall
  ([Shape](../plugins/masonry.md#shape)).
* **Find the stones...** starts the program's stone tool (SAM 2.1) on the face; correct the stones by hand
  where it missed, then **Measure the stones**: sizes, courses, mortar share, and the type the measures
  suggest ([Stones and courses](../plugins/masonry.md#stones-and-courses)).

### 4. The USM, drawn or vectorised

Draw the USM on the face with the program's *Draw stratigraphic unit* while the elevation is shown
([Stratigraphic units](../gui/drawing.md#stratigraphic-units)).

Or let **PhotoCAD** draw them: *Plugins > PhotoCAD...* opens its pane; with the elevation shown in the 2D
view, **Elevation shown...**, the area, and the confirmation with the credits it takes
([The pane](../plugins/photocad.md#the-pane)). The drawing comes back in place on the elevation as the layer
`PhotoCAD: <name>`. Select the closed outlines of the units and **Turn into US / USM...** with the kind
USM: they become units in the drawings of the elevation shown, the same drawings Masonry reads
([Turn into US / USM](../plugins/photocad.md#turn-into-us-usm)). The stones PhotoCAD polygonises go to a
layer of their own (`PhotoCAD: <name> (pietre)`) and, with PhotoCAD 0.2.0, also among the stones of the
elevation (layer «Pietre»), where **Measure the stones** in Masonry reads them with those of the stone tool
and those drawn by hand. A new result of the conversion replaces only its own stones; a PhotoCAD stone that
covers one already there by more than half is skipped
([Stones of an elevation for Masonry](../plugins/photocad.md#stones-of-an-elevation-for-masonry)).

### 5. Relationships into PyArchInit

**Propose relationships...** reads the geometry of the USM on the face and proposes *si appoggia a*,
*taglia*, *copre*, *riempie*, each with its evidence; tick only those you checked. **Save in PyArchInit**
creates the missing US forms, writes the relationships both ways and registers the drawings of the face
as media ([USM and their relationships](../plugins/masonry.md#usm-and-their-relationships)).

### 6. The state of the face

In the *Conservation* pane choose the same elevation - when it is a face of a Masonry wall it is named
after the wall - and **New campaign...**
([Elevation and campaign](../plugins/conservation.md#1-elevation-and-campaign)). Then:

* **Map**: a term from the glossary, then **Area**, **Line** or **Point** on the elevation
  ([Mapping](../plugins/conservation.md#2-mapping));
* **Proposals...**: cracks and losses from the relief, colour classes and SAM areas from the orthophoto,
  to **Accept** or **Discard** ([Proposals](../plugins/conservation.md#3-proposals-the-detectors));
* **Treatment (area)**, **Treatment (line)** or **To treat**
  ([Interventions](../plugins/conservation.md#4-interventions)), then **Classes CC and UC...**.

A feature is linked to the USM drawn on the face that cover at least a tenth of its area.

### 7. Outputs

| Where | Button | What it writes |
|---|---|---|
| Masonry | **Plate...**, **Export all...** | the plate in SVG and PDF; `_muratura.dxf` with the layers PIETRE, CORSI, USM, SEZIONI, BORDO, QUOTE; tables; the drawings of the face |
| Masonry | **Wall IFC...** | an `IfcWall` (one per stretch on a traced wall) with the USM as its parts and the relationships accepted |
| Conservation | **Plate...**, **Tables...**, **Drawings...** | the plate with the legend; Excel and CSV; a DXF with a layer per family and GeoPackages |
| Conservation | **Save in PyArchInit** | the plate and the DXF as media linked to the US forms; `stato_di_conservazione` from the CC class |
| Conservation | **IFC 4.3...** | the features as surface features on the Masonry wall, with the same GlobalId as the Masonry file |
| PhotoCAD | **Export...** | the drawing as DXF, GeoPackage or SVG |

See [Outputs](../plugins/masonry.md#outputs), [Conservation outputs](../plugins/conservation.md#6-outputs),
[Conservation IFC 4.3](../plugins/conservation.md#ifc-43) and
[Export and remove](../plugins/photocad.md#export-and-remove).

## At the end

* in the project: the wall with its faces, the stones, the USM and their relationships, one campaign per
  survey of the face;
* in PyArchInit: the US forms of the USM with their relationships, the drawings of the face and of the
  campaign as media;
* on disk: plates, DXF, tables, GeoPackages, the IFC of the wall and of its features.

## Pitfalls and time

* **Resolution**: a face whose elevation is coarser than a quarter of its smallest stone is refused for the
  stones, with the numbers.
* **PhotoCAD** sends the image to photocad.ai, one credit a tile of at most 2400 pixels: a long face takes
  several. Send the visible part or a drawn area, and do not send what may not be shared.
* **The proposals are proposals**: nothing is written to PyArchInit and nothing enters a campaign without
  your tick or your *Accept*.
* **IFC thickness**: a wall surveyed on one side only needs its thickness for *Wall IFC...*.
* **A later survey** of the face needs a second chunk already aligned with the first; then **Compare...** in
  Conservation and **Compare surveys...** in Masonry set the two against each other
  ([Conservation](../plugins/conservation.md#comparing-two-campaigns)).
