# Excavation stratigraphy in 3D

The units of an excavation drawn on the orthophoto, numbered with their relationships in PyArchInit; a
GeoAI model trained on the drawings you reviewed and applied to the survey of another day or another
trench; the units turned into 3D proxies with their volume; the proxies in Blender with the Extended
Matrix of the site, in an IFC model and on the web site.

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
* PyArchInit in QGIS, to export the em.json of the site.

## Steps

### 1. Draw and review the units

*Tools > Drawing on the orthophoto > Draw stratigraphic unit* (or *Freehand*), with the fields of
`pyunitastratigrafiche` in its form ([Stratigraphic units](../gui/drawing.md#stratigraphic-units)). The SAM
tools of the program (*Tools > Segment Anything 2.1*) draw a unit with a click or a box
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

*Tools > Propose US and relationships (Extended Matrix)...*: the units without a number get one, after the last
US of the site; relationships come from the contacts in plan and the step of the DEM across them. *Apply and
write into PyArchInit* creates the US forms and writes the relationships both ways
([US proposal](../gui/archaeology.md#us-proposal)). With one survey per phase, *Tools > Excavation phases
(volumes and relationships)...* adds the volumes between phases and the *covers* proposed from the order of
the surveys ([Excavation phases](../gui/archaeology.md#excavation-phases)).

### 5. The 3D proxies

*Tools > 3D proxies of the units...*: each unit becomes a closed solid between the DEM and a base - a plane, the
DEM recorded after the unit was removed, a thickness, the lowest point ([US proxies](../gui/archaeology.md#us-proxies)).
In the *US proxies* pane, *Heights in the US form* writes the elevations into the forms and *Publish in
PyArchInit* registers each proxy as a 3D media of its US.

### 6. The matrix of the site, from PyArchInit

In QGIS, PyArchInit exports the Extended Matrix of the site: *Extended Matrix → Esporta progetto EM per
EMStudio…* writes `<site>.em.json` into the `EM` folder of an EM project, *Extended Matrix → Esporta sito in
em.json…* the file alone. This step happens in PyArchInit, outside the program; repeat it when the forms change
([In short](../plugins/blender-em.md#in-short)).

### 7. Blender and EMtools

*Plugins > Blender and EMtools > Blender and EMtools pane*:

1. *Link em.json...*: the units of the matrix, each with its proxy ([Link the em.json](../plugins/blender-em.md#link));
2. *Open in Blender (kept up to date)*: proxies in `EM/proxies`, the survey in `RB`, Blender opened on them
   ([Open in Blender](../plugins/blender-em.md#blender));
3. *Sync with EMtools*, after *Sync* in EMtools: a proxy picked in Blender selects its unit in the pane, and
   the other way round ([Sync with EMtools](../plugins/blender-em.md#sync));
4. model in Blender what the DEMs cannot give - a virtual unit, a reconstruction - and send it back with
   **Invia al programma** in the *PPG* panel: it comes into the chunk as the proxy of its unit, with its volume
   ([From Blender back into the program](../plugins/blender-em.md#take)).

### 8. The IFC model

*Tools > Export IFC (BIM)...* with the proxy solids: one element per unit with `Pset_PyArchInit_US`, its volume,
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
* **The em.json is read, never written**: export it again from PyArchInit after the forms change, and the plugin
  reads it again by itself.
* **A proxy already published in PyArchInit** that comes back changed from Blender is named in the report, to
  publish again.
