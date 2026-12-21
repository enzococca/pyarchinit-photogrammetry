# Excavation stratigraphy in 3D

The units of an excavation drawn on the orthophoto, numbered with their relationships in PyArchInit; a
GeoAI model trained on the drawings you reviewed and applied to the survey of another day or another
trench; the units turned into 3D proxies with their volume; the proxies in Blender with the Extended
Matrix of the site, in an IFC model and on the web site.

**Video** - *Stratigraphy in 3D* (0:41)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-04-stratigraphy-3d.jpg" src="https://ppg-video.pyarchinit.com/cross-04-stratigraphy-3d.mp4" width="100%"></video>

## What you get

* the units drawn, numbered, with their US forms and relationships in PyArchInit;
* a GeoAI model of your own (`.ppgseg`) and its proposals on another survey, checked and turned into units;
* a closed solid per unit with its volume, area and elevations;
* an EM project for Blender and EMtools, kept up to date, with the virtual units modelled in Blender back in
  the program with their volume;
* an IFC4 file with the units as elements carrying their quantities and relationships;
* on the web site, the records of the units and their volumes, grouped by epoch.

## What you need

* A PyArchInit database connected (*PyArchInit > Connect...*) and the site of the project chosen
  ([PyArchInit](../gui/archaeology.md#pyarchinit)).
* An orthophoto and a DEM of the excavation; for proxies dug away, the DEM recorded after the unit was removed
  (another chunk in the same frame).
* The plugins **GeoAI** (with PyTorch, which it installs; a graphics card is recommended) and **Blender and
  EMtools** ([Installing a plugin](../plugins/guides.md#install)); Blender 4.2 or later, EMtools 1.6 in Blender
  for the live sync.
* PyArchInit in QGIS, to export the em.json of the site - or not even that: Blender and EMtools 0.3.0 builds it from
  the PyArchInit database connected.

## Steps

### 1. Draw and review the units

*Tools > Drawing > Draw stratigraphic unit* (or *Freehand*), with the fields of
`pyunitastratigrafiche` in its form ([Stratigraphic units](../gui/drawing.md#stratigraphic-units)). The SAM
tools of the program (*Tools > Drawing > Segment Anything (SAM)*) draw a unit with a click or a box
([Segment Anything](../gui/drawing.md#segment-anything)). Check every outline: GeoAI learns from them.

### 2. Teach GeoAI from the reviewed drawings

*Plugins > GeoAI > GeoAI pane* ([Desktop](../plugins/geoai.md#desktop)):

1. pick the field of the units (for example `tipo`) and give each value a class name and a unit type;
2. **Draw reviewed area**: only the area where every unit has been drawn; ground without units inside it is
   background;
3. **Prepare dataset...** into a new folder (RGB by default; a DEM, multispectral or thermal bands can be
   added, [Optional inputs](../plugins/geoai.md#optional-dem-multispectral-and-thermal-inputs));
4. **Train model...** into a new folder: validation gives the IoU per class.

### 3. Apply it to another survey

Make the chunk of another day or trench the active one (or open its project) and **Apply model...** in the
GeoAI pane: the orthophoto must have the resolution of the training. The proposals come in cyan; delete the wrong ones with *Select* and Del, then
**US** turns the rest into units. GeoAI proposes classes of material and appearance, not relationships.

### 4. Numbers and relationships

*Tools > Archaeology > Propose US and relationships (Extended Matrix)...*: the units without a number get one, after
the last US of the site; relationships come from the contacts in plan and the step of the DEM across them. *Apply and
write into PyArchInit* creates the US forms and writes the relationships both ways
([US proposal](../gui/archaeology.md#us-proposal)). With one survey per phase, *Tools > Archaeology > Excavation phases
(volumes and relationships)...* adds the volumes between phases and the *covers* proposed from the order of
the surveys ([Excavation phases](../gui/archaeology.md#excavation-phases)).

### 5. The 3D proxies

*Tools > Archaeology > 3D proxies of the units...*: each unit becomes a closed solid between the DEM and a base - a
plane, the
DEM recorded after the unit was removed, a thickness, the lowest point ([US proxies](../gui/archaeology.md#us-proxies)).
In the *US proxies* pane, *Heights in the US form* writes the elevations into the forms and *Publish in
PyArchInit* registers each proxy as a 3D media of its US.

### 6. The matrix of the site, from PyArchInit

The plugin builds the matrix from the US forms without leaving the program: *Build em.json from PyArchInit...*
(in its menu or its pane) writes `<site>.ppg.em.json` - a unit per form, an epoch per period and phase, the relations of the
forms as edges (*Copre* → `overlies`, *Taglia* → `cuts`, *Riempie* → `fills`, *Si appoggia a* → `abuts`, `>` →
`is_after`, *Uguale a* → `equals`, *Si lega a* → `bonded_to`) - and links it to the chunk. What cannot become an edge
is listed, never guessed, and a file already there is never written over without asking; build it again when the
forms change ([Build em.json from PyArchInit](../plugins/blender-em.md#build)). On the command line:
`ppg plugin blender-em emjson PROJECT [--site SITE] [--area AREA]`.

Or export it from PyArchInit in QGIS: *Extended Matrix → Esporta progetto EM per EMStudio…* writes
`<site>.em.json` into the `EM` folder of an EM project, *Extended Matrix → Esporta sito in em.json…* the file
alone; repeat it when the forms change ([In short](../plugins/blender-em.md#in-short)).

### 7. Blender and EMtools

*Plugins > Blender and EMtools > Blender and EMtools pane*:

1. *Link em.json...* (already done when the plugin built it): the units of the matrix, each with its proxy ([Link the em.json](../plugins/blender-em.md#link));
2. *Open in Blender (kept up to date)*: proxies in `EM/proxies`, the survey in `RB`, Blender opened on them
   ([Open in Blender](../plugins/blender-em.md#blender));
3. *Sync with EMtools*, after *Sync* in EMtools: a proxy picked in Blender selects its unit in the pane, and
   the other way round ([Sync with EMtools](../plugins/blender-em.md#sync));
4. model in Blender what the DEMs cannot give - a virtual unit, a reconstruction - and send it back with
   **Invia al programma** in the *PPG* panel: it comes into the chunk as the proxy of its unit, with its volume
   ([From Blender back into the program](../plugins/blender-em.md#take)).

### 8. The IFC model

*File > Export > Export IFC (BIM)...* with the proxy solids: one element per unit with `Pset_PyArchInit_US`, its volume,
area and elevations, groups by period and phase, and the relationships as connections; the `GlobalId` of a unit
is the `node_uuid` of its US form, so the unit has one identifier in PyArchInit, in the matrix and in the IFC
([BIM and IFC](../bim.md)).

### 9. On the web site

In the pane **Publish on the web**, tick **Unit records from PyArchInit**: a click on a unit opens its record, and
the volumes of the units go to the 3D view. With the em.json linked, the volumes are grouped by epoch
([Unit records and volumes](../gui/web-publish.md#unit-records-and-volumes),
[On the web site of a survey](../plugins/blender-em.md#web-site)).

## At the end

* in PyArchInit: the US forms with relationships, the polygons in `pyunitastratigrafiche`, the proxies as 3D
  media, the elevations in the forms;
* in the project: the units, the GeoAI runs, the proxies with their volumes (also those modelled in Blender);
* on disk: the GeoAI model folder, the EM project with its `.glb` files, the IFC file, the web site.

## Pitfalls and time

* **The reviewed area** must hold only ground you checked: an undrawn unit inside it is learnt as background.
* **GeoAI needs data**: at least four tile columns across the reviewed area, each class present in training and
  validation; spatial validation does not prove that the model works on another site
  ([Scope and validation](../plugins/geoai.md#scope-and-validation)).
* **Proxies are 2.5D**: one top and one bottom per cell; overhangs and niches are not represented
  ([Limits](../bim.md#limits)).
* **PyArchInit's em.json is read, never written**: the plugin writes only its own `<site>.ppg.em.json`. After the
  forms change, build it again or export it again from PyArchInit; the plugin reads it again by itself.
* **A proxy already published in PyArchInit** that comes back changed from Blender is named in the report, to
  publish again.
