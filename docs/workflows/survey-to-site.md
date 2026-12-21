# From the flight plan to the web site

A drone survey of a site from the plan of the flight to a web site anyone can open: the flight designed
before going to the field, the photos placed by their GNSS positions, the DEM and the orthophoto, the
relief read with the Terrain plugin, stones and walls proposed by Samgeo, the drawings archived in
PyArchInit or in a GIS database, and the site published on the web.

**Video** - *From a survey to its web site* (0:59)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-02-survey-to-site.jpg" src="https://ppg-video.pyarchinit.com/cross-02-survey-to-site.mp4" width="100%"></video>

## What you get

* a flight plan in the format of your drone, with the GNSS targets as descents, and after the flight the
  comparison between the shots planned and the photos taken;
* the dense cloud, the DEM and the orthophoto of the site, placed by the GNSS of the photos and by the
  targets;
* relief visualisations, the water courses and basins, the hollows and the mounds of the ground;
* stones or walls proposed on the orthophoto, checked by you and turned into units;
* the orthophoto, the DEM and the units in PyArchInit, or in a GeoPackage, PostGIS or SpatiaLite database;
* a static web site of the survey, previewed on your computer and, if you want, published on Cloudflare.

## What you need

* The plugins **Flight plans**, **Terrain** and **Samgeo**, and **GIS archive** if you archive outside
  PyArchInit ([Installing a plugin](../plugins/guides.md#install)).
* A project with a chunk in a projected reference system (a UTM zone, a national grid): the flight plan
  draws on it and computes the coverage only in such a system
  ([What it needs](../plugins/flightplan.md#what-it-needs)).
* Better, a DEM or an orthophoto of an earlier survey or of a quick reconnaissance flight, for the terrain
  following and as the background of the plan. Without them the plan is made on flat ground.
* For the web site, a Cloudflare account with Node.js and wrangler, or any other static hosting
  ([The first time, step by step](../gui/web-publish.md#the-first-time-step-by-step)).

## Steps

### 1. Design the flight

*Plugins > Flight plans > Flight plans pane*. Go through its steps in order: the
[area](../plugins/flightplan.md#1-area) (drawn on the view, from a layer or a file), the
[camera](../plugins/flightplan.md#2-camera), the [parameters](../plugins/flightplan.md#3-parameters)
with the goal (*Orthophoto*, *Terrain model (DEM)*, *Full 3D model*...) and **Design**. With a DEM of
the project tick **Follow the terrain** ([Terrain](../plugins/flightplan.md#terrain)) and read the
[predicted coverage](../plugins/flightplan.md#coverage). Add the GNSS targets *From a CSV...* or *From the
chunk's markers* ([Targets](../plugins/flightplan.md#7-targets)): the drone goes down over each of them.

Then **Export...** in the format of your drone, or **Copy into DJI Fly...**
([Export](../plugins/flightplan.md#8-export)). Checking the airspace, the permits and the obstacles stays
the pilot's job.

### 2. The photos and their positions

After the flight, *Workflow > Photos and chunks > Add folder...* (or *Add photos...*) brings the photos into the chunk.
Their positions come from the GPS of the EXIF; for a drone with RTK or a base, give them better ones in the
*GNSS* pane (*Tools > GNSS > GNSS pane*): *DJI MRK file...*, *PPK corrections...* or *Positions file...*
([GNSS positions of the photos](../gui/photos-markers.md#gnss-positions-of-the-photos)).

Back in the *Flight plans* pane, **Compare** sets the photos against the plan: the shots matched, those
missing (the red layer *Piano di volo: scatti mancanti*), the offsets
([After the flight](../plugins/flightplan.md#9-after-the-flight)). Do it while you can still fly again.

### 3. Align, check, georeference

*Workflow > Align photos...* ([Aligning the photos](../gui/processing.md#aligning-the-photos)). The
targets: *Workflow > Markers and references > Detect coded markers...* for printed coded targets, or the markers placed
in the photos ([Markers](../gui/photos-markers.md#markers)); then *Import references...* with their
coordinates and *Optimise cameras*. *Workflow > Alignment checks > Check before leaving the site* lists the areas seen
by few photos, the blurred photos and the markers in few photos
([Check before leaving the site](../gui/processing.md#check-before-leaving-the-site)).

### 4. Dense cloud, DEM, orthophoto

*Workflow > Build dense cloud...*, *Build DEM...*, *Build orthophoto...*
([The products](../gui/processing.md#the-products)). For water, hollows and mounds of the bare ground,
classify the cloud (*Tools > Cloud and model > Classification of the cloud*) and build a second DEM from the *Ground*
class only; make it the active version (right click in the *Workspace*, *Make active (the other tools use it)*)
before the Terrain analyses ([Surface or ground](../plugins/terrain.md#dsm-dtm)).

### 5. Read the relief

* *Tools > DEM and terrain > Relief visualisations...*: sky-view factor, openness, local and multi-scale relief and the
  *Multi-directional hillshade* ([Relief visualisations](../gui/archaeology.md#relief-visualisations)).
* *Plugins > Terrain > Terrain analysis...* opens the *Terrain* pane: *Hydrology...* for the stream network
  and the basins ([Hydrology](../plugins/terrain.md#hydrology)), *Geomorphometry...* for the topographic
  position and the landforms, *Depressions and mounds...* for pits and heaps with their volume
  ([Depressions and mounds](../plugins/terrain.md#depressions)). *Vectors into the layers* puts the streams,
  the basins and the hollows among the layers of the view.

### 6. Stones and walls proposed by Samgeo

*Plugins > Samgeo > Samgeo pane* ([The pane](../plugins/samgeo.md#program)): *Look for* *stones* or
*walls*, the *Raster* (the orthophoto, or a relief visualisation of the DEM), *Where*, then *Find*. For
walls, **Above the ground (DEM)** keeps only what stands above the local ground. Delete the wrong proposals
with *Select* and Del ([Checking the proposals](../plugins/samgeo.md#check)), then *Units...* turns the
rest into stratigraphic units of the chunk ([Units](../plugins/samgeo.md#units)).

### 7. Into the archive

* **PyArchInit**: *PyArchInit > Connect...*, choose the site of the project, then *PyArchInit > Publish
  orthophoto / DEM / model...* and *Publish the drawn units and spot heights*
  ([Publishing](../gui/archaeology.md#publishing)).
* **A GIS database of its own**: *Plugins > GIS archive > Save into a GIS database...* writes spot heights,
  contour lines, units, sections, stones, markers, DEM and orthophoto into a GeoPackage, PostGIS or
  SpatiaLite database ([Save into a GIS database](../plugins/gis-archive.md#dialog)). It does not write into
  the tables of PyArchInit.

### 8. The web site

*File > Export > Web site (Publish on the web)...* opens the pane **Publish on the web**, in four steps:
**Choose the contents** (chunks, products, languages, *Local frame* or *Real coordinates*; with PyArchInit
connected, **Unit records from PyArchInit**), **Build**, **Preview** in your browser, **Publish** on
Cloudflare after **Check** ([Web site](../gui/exports.md#web-site-publish-on-the-web),
[Publishing the web site](../gui/web-publish.md)).

Optional: tick *Other rasters* in step 1 (relief products, DEM versions, rasters of plugins such as the Terrain
analyses); each becomes a layer of the plan with its legend, off when the page opens (CLI: `ppg web rasters` /
`--raster NAME`).

## At the end

* the flight plan and its comparison with the flight, in the chunk;
* the dense cloud, the DEM (surface and ground), the orthophoto, georeferenced;
* the relief visualisations and the products of the Terrain pane, with GeoTIFF and GeoPackage exports;
* the units from the Samgeo proposals, in the project and in PyArchInit or the GIS database;
* the folder of the web site beside the project and, once published, its address.

## Pitfalls and time

* **The comparison after the flight** has been tested on synthetic data only, and with a plain GPS (± 5 m)
  its offsets are mostly the error of the GPS ([After the flight](../plugins/flightplan.md#9-after-the-flight)).
* **A surface DEM is not the ground**: a tree becomes a mound, a parked car a dam across a gully. Use the
  DEM of the *Ground* class for water, hollows and mounds.
* **Downloads the first time**: WhiteboxTools for Terrain (about 40 MB), PyTorch and the models for
  Samgeo (about 2 GB, then about 1 GB of weights at the first search).
* **Samgeo on the processor** takes tens of seconds a tile of 1024 pixels: search the part shown in the
  view or a drawn polygon first.
* **What reaches the web site** is what step 1 of its pane lists: orthophoto, DEM, units, drawings, model,
  sections and elevations, the cloud when ticked. The rasters of the Terrain pane stay in the project, in
  QGIS and in their exports.
* **Real coordinates** on the web site tell everyone where the site is: the pane flags them in red, and
  *Local frame* is the default.
