# BIM: what the IFC export contains

Since 2.2 every IFC the program writes is **IFC 4.3** (`IFC4X3_ADD2`, `ifcopenshell`), in metres,
georeferenced with `IfcMapConversion` and `IfcProjectedCRS` (EPSG of the chunk), and checked with
`ifcopenshell.validate` (schema and WHERE rules) before it is reported as written. It can be opened in
Bonsai/BlenderBIM, Revit, Archicad, Solibri, BIMcollab Zoom, usBIM or any IFC viewer. There are three
exports, written by one writer (`bim/project.py`):

* *File > Esporta > Esporta IFC (BIM)* (`ppg ifc`): the model of one chunk, with its units;
* the unit proxies (*Proxy solidi delle US* in the same dialog);
* **the IFC of the project**, *File > Esporta > IFC del progetto (IFC 4.3)* (`ppg ifc-project`): every
  chunk in one file, with what the plugins add (see [The IFC of the project](#the-ifc-of-the-project)).

## The IFC of the project

One `IfcProject`, one `IfcSite` (named after the site of the project) and **one origin** for the whole
file - the floor of the minimum of what the chosen chunks hold (models, DEM, proxies, spot heights) -
with one `IfcMapConversion`. The dialog chooses:

* the **chunks**: by default every enabled chunk with a model or products. All must be in the same
  system (there is no reprojection inside the file): the file takes the system most of the georeferenced
  chunks share (the first of them on a tie) and the others are left out, with the reason in the report; a
  chunk in a geographic system (degrees, EPSG:4326) is always left out - IFC wants a projected one. LOCAL
  chunks go in only when no chunk is georeferenced: one, or several when *Chunk locali nello stesso
  sistema* is ticked (chunks joined with ties). A LOCAL file has no map conversion: the origin is the
  placement of the site, so every file of the same frame (a plugin's own, the project's) overlays;
* the **survey models** (one `IfcGeographicElement` TERRAIN per chunk) and their triangle budget,
  500 000 per chunk by default (0: the full model - several full meshes make files of gigabytes);
* the **stratigraphic units**: the solid proxies when the chunk has them, else the model cut by the
  units of the plan (or one of them, or none);
* the **spot heights** (`IfcAnnotation`, PredefinedType `SURVEY`, ObjectType `SpotHeight`);
* the **plugins** that contribute, one tick each.

What the file holds besides the elements:

| IFC entity | Content |
| --- | --- |
| `IfcBuilding` *Strutture* (no storeys) | the standing structures written by plugins (walls, towers), aggregated in the site; made only when a plugin asks for it |
| `IfcSpatialZone` *Area N* (ObjectType *Area di scavo*) | one per excavation area that has units: the units are *referenced* in it (a viewer can filter by area), always contained in the site |
| `PyArchInit_Source` | on every element: the chunk, its key and the writer (`program` or the plugin with its version) |
| `PyArchInit_StandIn` | on an element a plugin wrote because the surveyed one was missing (a whole-face wall for a decay map): the reason and the writer |

Placements are relative to that of their container (site, building, the wall an opening voids). The
**GlobalIds are stable**: a unit keeps the `node_uuid` of its form, the other elements get a UUID 5 of
their chunk and their kind (survey, unit, spot height), relationships and property sets ids derived
from their owners. Export again and the new file replaces the elements of the previous one in a BIM
tool; the IFC of one chunk and the project IFC give the same element the same id. The plugins of the
suite (Masonry, Conservation, Architecture from 0.3.0, Shipwreck) use the same namespace: Masonry's and
Conservation's ids did not change, and Architecture's, random before, are now stable.

The **report** is shown at the end and written beside the file (`<name>.ifc.json`): elements per writer,
stand-ins, chunks left out, plugins that failed (an error of a plugin undoes everything it wrote in that
chunk; the error text goes to the log) and installed plugins that write IFC on their own but add nothing
to the project file (*update the plugin*). Command line:

```bash
ppg ifc-project scavo.ppg --out scavo.ifc [--chunk "Saggio 1"]... [--no-survey] [--survey-faces 0] \
    [--units auto|proxies|surfaces|none] [--no-spot-heights] [--same-local-frame] [--no-plugin NAME]... \
    [--sito SITE] [--no-pyarchinit]
```

The US forms (`node_uuid`, relations, periods) are read the same way from the window, the command line
and the assistant - the site of the project in the PyArchInit database of `config.cfg` (the connected one
in the window; `--sito` names another, `--no-pyarchinit` reads none) - so a unit gets the same GlobalId
from all three. A form is found by area, number and type: two areas with the same US number never share
a form, and a form of another area is not used even when it is the only one with that number. Where the form or the
unit has no area, the number is enough.

### Property sets renamed in 2.2

`Pset_` and `Qto_` are reserved for buildingSMART's own sets (the bSI validation service flags any
other set with those prefixes), so the program's sets are named `PyArchInit_*` since 2.2. A schedule
or a filter built on a 2.1 file must use the new names:

| Up to 2.1 | Since 2.2 |
| --- | --- |
| `Pset_PyArchInit_US` | `PyArchInit_US` |
| `Qto_PyArchInit_US` | `PyArchInit_US_Quantities` |
| `Pset_Photogrammetry` | `PyArchInit_Photogrammetry` |
| `Pset_PyArchInit_Quota` | `PyArchInit_Quota` |
| `Pset_PyArchInit_Element`, `Qto_PyArchInit_Element` (Architecture) | `PyArchInit_Element`, `PyArchInit_Element_Quantities` |
| `Pset_PyArchInit_Masonry` (Masonry) | `PyArchInit_Masonry` |
| `Pset_PyArchInit_Conservation` (Conservation) | `PyArchInit_Conservation` |

The standard sets (`Pset_Condition`, `Qto_SurfaceFeatureBaseQuantities`) keep their names. Files of
2.1 and older (IFC4) stay readable.

### For plugin authors: adding to the project IFC

A plugin adds its elements with `context.add_ifc_contributions(provider, stage=...)` (since 2.2.0,
`getattr(context, "ifc_hook", 0) >= 1`); `provider(chunk, ifc)` is called for every chunk in the file
at its stage - `elements` (walls others are hosted on), `surfaces` (features on their faces),
`openings` (voids and fillings) - between the program's survey and its units. `ifc` gives the file, the
containers, relative placements, the suite's stable ids, `create(...)` (which refuses a GlobalId already
in the file), `element(gid)` and `wall_for(point, normal)` to find a host before writing a stand-in,
`register_unit(...)` to take a unit's place. See [Plugins](plugins.md#in-the-ifc-of-the-project).

**Who writes what.** Masonry 0.3.0 writes the walls (stage `elements`: registered as walls, the USM parts
as units, so the program writes no proxy of them); Conservation 0.4.0 the surface features adhering to
them (stage `surfaces`: a stand-in only for a face without a wall, one `IfcGroup` per campaign);
Architecture 0.3.0 the elements and the openings voiding those walls (stage `openings`: a stand-in only
for an opening no wall holds). Older versions of these plugins add nothing and are listed in the report
with "update the plugin".

## Two kinds of elements

* **Survey surfaces** — the photogrammetric model, and units as draped surfaces: an
  `IfcGeographicElement` (`TERRAIN`) with an `IfcTriangulatedFaceSet`. Good for context and
  for checking geometry, not for quantities (a surface has no volume).
* **US proxies** (*Proxy solidi delle US*) — one closed solid per stratigraphic unit, built
  between the unit's top surface (DEM) and its base (see *Strumenti > Archeologia > Proxy 3D delle US*).
  These make the file usable for quantity take-off.

## What a proxy element carries

| IFC entity | Content |
| --- | --- |
| `IfcGeographicElement` (`USERDEFINED`, ObjectType `US` / `USM`...), name `US12` / `USM3` | watertight `IfcTriangulatedFaceSet`, colour per unit |
| `PyArchInit_US` | site, area, US, type and the fields of the PyArchInit US form (description, interpretation, period, phase, formation, ...) |
| `IfcElementQuantity` `PyArchInit_US_Quantities` | `NetVolume` (m³), `GrossArea` (plan area, m²), `Height`, `TopElevationMax`, `TopElevationMin`, `BottomElevationMin` |
| a reconstructive hypothesis | since 2.4.0, a proxy marked `"virtual": true` or a unit of type `USVs`, `USVn`, `VSF` (and their series): `Virtual` = True in `PyArchInit_US`, the method of measurement of its quantities "ipotesi ricostruttiva (non misurata)", a translucent style in the blue of the virtual units (see [US proxies](gui/archaeology.md#us-proxies)) |
| an approximate volume | a proxy marked `"approximate": true` (modelled in Blender, its parts overlap): `ApproximateVolume` = True in `PyArchInit_US`, beside a `NetVolume` that is an estimate |
| `IfcMaterial` | the formation (`formazione`) or the stratigraphic definition of the unit |
| `IfcGroup` | `Periodo X - Fase Y`, one per chronological phase |
| `IfcRelConnectsElements` | one per stratigraphic relationship, named after it (*Copre*, *Taglia*, *Si appoggia a*...) and described by its edge of the Extended Matrix (see below) |
| `GlobalId` | the `node_uuid` of the US form, when it has one (see below) |

So a BIM tool can build schedules (volume per US, per material, per phase), filter by
period, and colour or isolate units; the same volumes are written to PyArchInit's
`computo_metrico_table` by *Volume scavo / riporto*.

## Identifiers: the same unit in PyArchInit, the Extended Matrix and the IFC

PyArchInit gives every US form a `node_uuid`: it is the id of the unit's node in the Extended
Matrix (the graph that PyArchInit and EMStudio build with s3dgraphy, and that StratiGraph shares),
and `entity_uuid` is the persistent identifier of the form. An element of a unit whose form has a
`node_uuid` takes that UUID as its `GlobalId` (the 22 characters IFC uses for a UUID:
`ifcopenshell.guid.expand(GlobalId)` gives it back), and both UUIDs are also in
`PyArchInit_US` (`node_uuid`, `entity_uuid`). A unit therefore has one identifier in the
database, in the matrix and in the BIM model. Units without a form, or forms without `node_uuid`,
get a stable `GlobalId` of their chunk, type, area and number; if two elements carry the same unit (two
chunks), the first keeps the `node_uuid` and the next gets its stable one.

## Stratigraphic relationships

A relationship is written once, from the unit the edge starts from, whichever form declares it
(*Copre 2* in the form of US 1 and *Coperto da 1* in that of US 2 are one connection, US 1 to US 2).
One that names the area of the other unit reaches the unit of that area only, and is left out when the
file does not have it. Its `Description` is the edge of the Extended Matrix:

| US form (it / en / de) | Written as | Extended Matrix edge |
| --- | --- | --- |
| Copre, Coperto da / Covers, Covered by / Liegt über, Liegt unter | Copre | `overlies` |
| Taglia, Tagliato da / Cuts, Cut by / Schneidet, Wird geschnitten | Taglia | `cuts` |
| Riempie, Riempito da / Fills, Filled by / Verfüllt, Wird verfüllt durch | Riempie | `fills` |
| Si appoggia a, Gli si appoggia / Abuts, Supports / Stützt sich auf, Wird gestützt von | Si appoggia a | `abuts` |
| `>`, `<` (any kind of unit) | `>` | `is_after` |
| Continuità successiva a, Continuità precedente a / Subsequent continuity of, Prior continuity of / Nachfolgende Kontinuität von, Vorherige Kontinuität von | Continuità successiva a | `is_after` |
| Posteriore a, Anteriore a (written by earlier versions of this program) | Posteriore a | `is_after` |
| Uguale a / Same as / Entspricht | Uguale a (once per pair) | `equals` |
| Si lega a / Connected to / Bindet an | Si lega a (once per pair) | `bonded_to` |

A temporal relation stays temporal and a physical one stays physical: `>` / `<` say only that a unit
is later or earlier, never that it covers; `Si appoggia a` (abuts) is a physical contact whose unit is
the more recent one, not two units of the same time. `>>` / `<<` link a unit to its paradata
(documents, extractors, properties): they are not stratigraphic relations and are not written. The old
spelling *Wird gestüzt von* is still read.

The survey export with units (*Esporta IFC*, units drawn or from a PyArchInit site) carries the
same identifiers and relationships; the polygons of one unit make one element.

## Limits

* Solids are 2.5D: one top and one bottom height per DEM cell. Overhangs, niches and
  tunnels are not represented; walls get vertical faces along their plan.
* No parametric objects from the program (no `IfcWall` with layers): archaeological units are not
  building components, and an editable parametric wall would be a re-interpretation. Walls, openings
  and surface features come from plugins (Masonry, Architecture, Conservation) in the project IFC.
* Units stay `IfcGeographicElement` (read by every viewer) rather than IFC 4.3's
  `IfcGeotechnicalStratum`, which few tools show.
* Relationships use `IfcRelConnectsElements` with the relationship name and the Extended Matrix
  edge; there is no standard IFC vocabulary for stratigraphy, so other tools show them as
  generic connections.
