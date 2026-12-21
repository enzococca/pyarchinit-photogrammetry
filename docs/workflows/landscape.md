# Landscape prospection in one project

A site and its surroundings read with several instruments in one project: the ground model from the drone
survey, the crop marks of Sentinel-2, the grids of the geophysical survey, the analyses of the relief, the
boreholes of the geoarchaeologist, and a simulation of how the surface may change over the years. Each
plugin works on the same chunk, in the same reference system, over the same orthophoto and DEM; they meet on
the 2D and 3D views, in the versions of the DEM and in the QGIS project of the program.

**Video** - *A landscape: clouds, terrain, change* (1:01)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-06-landscape.jpg" src="https://ppg-video.pyarchinit.com/cross-06-landscape.mp4" width="100%"></video>

## What you get

* a ground model (DTM) of the site;
* crop-mark maps and composites of a season, from Sentinel-2;
* the geophysical grids placed on the survey, filtered, with the anomalies you drew; ERT sections under their
  lines;
* topographic position, landforms, hollows and mounds, stream network;
* contact surfaces, sections and a 3D model of the units from the boreholes;
* scenarios of erosion and deposition over the years, kept as versions of the DEM;
* an anomaly map where the sources agree, checked against the boreholes;
* all of it in one QGIS project, and in GeoTIFF and GeoPackage files.

## What you need

* A chunk in a **projected reference system in metres** (a UTM zone, a national grid), with its DEM and
  orthophoto: Sentinel-2 needs a system on the Earth, the georeference of the grids needs a reference system,
  the boreholes must be measured in the same system.
* The plugins **Sentinel-2**, **Geophysics**, **Terrain**, **Geoarchaeology**, **Landscape through time** and **Anomaly map**;
  **terrio** if you classify the ground with it ([Installing a plugin](../plugins/guides.md#install)).
* The grids exported as numbers (Surfer GRD, XYZ or GeoTIFF), the pegs of the grid visible in the orthophoto or
  measured; the borehole logs as CSV tables.

## Steps

### 1. The ground model

Build the dense cloud and classify it - *Tools > Cloud and model > Classification of the cloud*, or *Plugins > terrio >
Classify the ground (SMRF, CSF, PMF)...* ([Classify the ground](../plugins/terrio.md#ground)) - then *Workflow > Build
DEM...* from the *Ground* class only. Make it the active version (right click in the *Workspace*, *Make active
(the other tools use it)*): Terrain and Landscape work on the active DEM
([Surface or ground](../plugins/terrain.md#dsm-dtm)).

### 2. Crop marks from Sentinel-2

In the *Sentinel-2* pane: the area *From the DEM or orthomosaic* with a margin, *Search* between two dates,
*Read and compute*, then an index and a date or period and *Crop-mark map* or *Composite of the period*
([Step by step](../plugins/sentinel2.md#program), [Composites and crop-mark maps](../plugins/sentinel2.md#products)).
The products lie over the orthophoto with *Overlay*.

### 3. The geophysical grids

In the *Geophysics* pane: *Import grid...* with the kind and the units ([Import a grid](../plugins/geophysics.md#import)),
*Georeference...* with *Grid corners = markers* - markers placed on the corner pegs in the orthophoto - or with
the origin and azimuth, or with typed pairs of coordinates ([Georeference](../plugins/geophysics.md#georef)).
*Filters...* into copies, *Overlay on the view*, then *Draw anomaly* for what you read, with a label and a note
([Anomalies](../plugins/geophysics.md#anomalies)). An ERT profile goes through the ERT tab
([ERT](../plugins/geophysics.md#ert)).

### 4. The relief

*Plugins > Terrain > Terrain analysis...*: *Geomorphometry...* for the topographic position and the landforms,
*Depressions and mounds...* for the nested hollows and mounds with their volume, *Hydrology...* for the water
([Terrain](../plugins/terrain.md#program)). The program adds *Tools > DEM and terrain > Relief visualisations...*
([Relief visualisations](../gui/archaeology.md#relief-visualisations)).

### 5. The boreholes

In the *Geoarchaeology* pane: *Import boreholes...* ([Import the boreholes](../plugins/geoarchaeology.md#import));
leave the `quota` column empty and the plugin reads the elevation of each collar from the DEM
([Elevations](../plugins/geoarchaeology.md#elevations)). Check the *Order of the units...*, then *Surfaces...*,
sections, columns and *3D model...* ([3D model of the units](../plugins/geoarchaeology.md#model)).

With a 3D model of the units in the chunk, the ERT sections of the Geophysics plugin are drawn *In the 3D view*
with those units and the cores at their place ([The section](../plugins/geophysics.md#ert-section)).

### 6. The landscape over the years

*Plugins > Landscape through time (Landlab) > Landscape through time...*: the *Starting DEM* (the ground model),
a *Scenario*, the *Years*, then *Run the simulation* ([The scenario](../plugins/landscape.md#scenario)).
*Add as a version of the DEM* keeps the final surface among the versions of the DEM
([A version of the DEM](../plugins/landscape.md#version)): make it active and the Terrain analyses, contours and
sections run on the simulated surface; make the ground model active again to go back. *Compare with another
chunk...* sets the result against the DEM of a later survey ([Comparison](../plugins/landscape.md#compare)).

### 7. The anomaly map

With the program 2.2.0 every plugin above publishes its layers in the register of the layers. In the *Geoarchaeology*
pane, *Archaeological units...* marks which units are archaeological, and each borehole becomes positive, negative or
unknown ([Archaeological units](../plugins/geoarchaeology.md#archaeological)). Then *Plugins > Anomaly map* lists the
crop marks, the grids and the relief, all ticked: choose the target (a buried wall or a ditch), the area and the masks,
and run it ([Step by step](../plugins/anomalies.md#program)). The cells where at least two independent sources agree
become anomaly polygons, each with its sources and, where there are boreholes, whether they confirm it
([The check with the boreholes](../plugins/anomalies.md#boreholes)). The map stays off the public web site unless you
tick it ([On the web site](../plugins/anomalies.md#site)).

### 8. Everything together

The *QGIS* or *Open in QGIS* button of Sentinel-2, Geophysics, Geoarchaeology and Terrain opens the QGIS project
of the program with their products, hidden at first; the runs of Landscape are in it too, for a georeferenced
chunk ([Sentinel-2 in QGIS](../plugins/sentinel2.md#export), [Geophysics in QGIS](../plugins/geophysics.md#export),
[Geoarchaeology in QGIS](../plugins/geoarchaeology.md#export), [The layers of a run](../plugins/landscape.md#layers)).
Compare there a crop mark, an anomaly and a hollow on the same ground.

## At the end

* the ground model and its versions (simulated surfaces among them);
* the Sentinel-2 products, the georeferenced grids and the anomalies, the Terrain products, the borehole
  surfaces and the 3D units, the Landscape runs - in the project, in the Workspace and in the QGIS project;
* GeoTIFF and GeoPackage exports of each, from their *Export...* buttons and from *File > Export > From the plugins*.

## Pitfalls and time

* **The plugins meet through the register of the layers** (program 2.2.0), the DEM (its active version) and the
  3D view of the ERT sections. The anomaly map points to where the sources agree; it does not replace reading each
  of them, on the view or in QGIS.
* **The same reference system** for everything: the boreholes and the pegs of the grids measured in another one
  land in the wrong place. A median of the collar elevations far from the DEM means different height systems
  ([Elevations](../plugins/geoarchaeology.md#elevations)).
* **Sentinel-2 has cells of 10 m**: it shows fields and large features, not walls.
* **Landscape gives scenarios, not predictions.** The pane estimates the time before a run (above 2 hours *Run*
  is disabled); a coarser cell makes it much faster ([How long it takes](../plugins/landscape.md#time)). Landlab is
  installed the first time (about 500 MB).
* **Downloads**: WhiteboxTools (about 40 MB) for Terrain; pyGIMLi for the ERT inversion
  ([Installing pyGIMLi](../plugins/geophysics.md#ert-install)).
