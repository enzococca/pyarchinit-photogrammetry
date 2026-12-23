# terrio

The *terrio* plugin brings into the project what other instruments and other programs make, and
sends the project's products out in their formats. It is built on [terrio](https://github.com/opengeos/terrio),
a library of geospatial input and output written in Rust: nothing else - GDAL, PROJ, PDAL - has to be
installed. It imports point clouds of any common format, from a file or from the web; it separates the
ground from the rest of the dense cloud with the filters used for airborne lidar; it cleans the cloud of
isolated points and detached groups; it gives the points the colours of an orthophoto, or a value of a
raster - a temperature, an index, a height; it moves a DEM or a cloud between ellipsoidal (GNSS) heights
and heights above a geoid; it fetches a reference raster - a regional DEM, an older orthophoto, the
Copernicus DEM of Microsoft's Planetary Computer - over the survey; it draws elevation bands and contour
lines of a DEM of any size; it burns breaklines, spot heights and excavated areas into a copy of the DEM; it
opens many lidar tiles, or the surveys of several years, as one cloud; it reads a vector layer of the web over
the survey only; it exports the cloud for laser-scanning software and the orthophoto as tiles for web maps.

**Video** - *Point clouds of any format* (0:55)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-terrio.jpg" src="https://ppg-video.pyarchinit.com/pl-terrio.mp4" width="100%"></video>

This page describes version 0.4.2 of the plugin, which needs pyarchinit-photogrammetry 1.1.0 or later
(1.3.4 or later to see the points found and the values in the 3D view and to have the *terrio* pane) and
terrio 0.5 up to the 0.14 releases (0.14.2 is the one the program downloads). An older terrio
(0.3.2 and the 0.4 releases) still runs the import, the ground classification, the reference rasters
from a URL and the exports; the other steps say that they need terrio 0.5 and offer to download it. The
steps added in 0.4.0 need a newer terrio - the vectors into the DEM 0.10, the web layers 0.11, the
contours and bands 0.12, the virtual point clouds 0.14 - and say so in the same way. Its README and source code are in the
[plugin repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/terrio).

<figure markdown="span">
  ![The surface of all the points and of the ground points only](../img/plugins/terrio/dsm-dtm.jpg)
  <figcaption>The ground of a dense cloud of 3.1 million points from 57 drone photos, classified with
  SMRF (cell 0.5 m, slope 0.2, threshold 0.3 m, low noise first). (a) The surface of all the points,
  with the 74,536 points left out of the ground in red; (b) the surface of the ground points only: the
  houses and most of the scrub on the slopes are gone. Hillshades of the points gridded at 30 cm, in a local
  frame; Tell Sultan, the site of the tutorial.</figcaption>
</figure>

## In short

1. Install the plugin; the first time a step needs terrio, the program offers to download it (about
   30 MB), or *Plugins > terrio > Install terrio...*.
2. *Import point cloud...*: a LAS, LAZ, COPC, EPT, PLY or E57 file, or a web address, into a new chunk
   or in place of the dense cloud of the active one.
3. *Classify the ground (SMRF, CSF, PMF)...*: the points without another class become ground (class 2) or
   the rest (class 1); then build a DEM
   of the *Ground* class: a terrain model.
4. *Clean the cloud (LOF, DBSCAN)...*: isolated points to class 7, detached groups (birds, people,
   floating fragments) removed or classed - counted and shown before anything changes.
5. *Colours and values from a raster...*: the colours of the orthophoto for the points, or a value
   (temperature, index, height) as a dimension of them; *Values of the points in the 3D view...* shows it.
6. *Ellipsoidal and geoid heights...*: the DEM or the cloud from GNSS heights to heights above EGM2008,
   EGM96 or a national geoid, or back, as a new version.
7. *Reference raster from the web...*: a regional DEM or an orthophoto over the survey - from a URL or
   from the Planetary Computer - kept as a version of the DEM or of the orthophoto, its heights moved
   into those of the survey when asked, to compare with yours.
8. *File > Export > From the plugins*: the dense cloud as E57 or EPT, the orthophoto as PMTiles or MBTiles.
9. *Contours and elevation bands...*: bands between two levels and contour lines of the DEM, in a GeoPackage
   of the chunk.
10. *Vectors into the DEM...*: breaklines, spot heights or an excavated area of a vector layer burned into a
    copy of the DEM, a new version.
11. *Virtual point cloud (several tiles or years)...*: a folder of LAS or LAZ tiles, or several surveys, as
    one cloud of a new chunk, each point with the number of its tile.
12. *Vector layer from the web...*: a GeoPackage, FlatGeobuf, GeoParquet or shapefile read over the survey
    only, kept in the chunk.
13. The **terrio pane** (*View > Panes*) gathers steps 9 to 12, says what each has made, and lists their
    products: on the 2D view, in QGIS, removed.

## What it does

| Step | What it gives | Useful for |
|---|---|---|
| Import point cloud | a cloud of LAS, LAZ, COPC, EPT, PLY or E57 - also zipped, also on the web - as the dense cloud of a new chunk or of the active one, with its colours (or its intensity as greys) and its classes | a laser scan, the lidar of a regional survey, the cloud of another program, beside the photogrammetry |
| Classify the ground | ground (class 2) and other points (class 1), low noise (7), vegetation by height (3, 4, 5); the points of other classes stay as they are | a DTM under trees and buildings, the ground for the [Terrain](terrain.md) and [Powerlines](powerlines.md) plugins |
| Clean the cloud | isolated points in class 7, detached groups removed or in a class (18 by default); the cloud of before kept as a version | DEMs and meshes without spikes, birds and floating fragments of wrong depths |
| Colours and values | the colours of an orthophoto (or of any raster) for the points; or a band as a dimension of the points, exported with them | a lidar without colours; the temperature or an index on the 3D cloud, in other programs too |
| Heights | a DEM or a cloud between ellipsoidal heights and heights above a geoid, as a new version | putting a drone survey and a national DEM, or two surveys, on the same heights |
| Reference raster | a raster on the web, on disk or in the Planetary Computer, read over the survey only, reprojected into the system of the chunk, its heights moved when asked, kept as a version | comparing the survey with a regional DEM or an older orthophoto, the landscape around the site |
| Contours and elevation bands | polygons between two levels (`quota_min`, `quota_max`) and contour lines (`quota`) of the DEM or of a kept version, in a GeoPackage | a plan of the relief coloured by height; contours of a DEM too large for the program's own *Contour lines* |
| Vectors into the DEM | a new version of the DEM with the values of a vector layer burned in: in place of the heights, or added to them | breaklines and spot heights of a total station; a trench dug into the DEM to model an excavation; a level platform |
| Virtual point cloud | many LAS, LAZ or COPC tiles - one folder, several folders or a `.vpc` - as one dense cloud of a new chunk, only those over the survey when asked; each point keeps the number of its tile | the tiles of a regional lidar around a site; the surveys of several campaigns in one cloud, told apart by colour |
| Vector layer from the web | a GeoPackage, FlatGeobuf, GeoParquet or shapefile read over the survey only - by range requests - in the chunk's system, kept as a GeoPackage | cadastral parcels, protected areas, a national map of sites or of geology, without downloading a whole country |
| Exports | E57 and EPT of the cloud (LAS, LAZ, COPC and PLY from the command line), PMTiles and MBTiles of the orthophoto | laser-scanning software, web viewers of point clouds, web maps, maps on a tablet in the field |

## What you need first { #before }

* **The plugin**, installed from the program: see [Plugin guides](guides.md#install).
* **terrio itself.** Installed with pip, the plugin brings it along. The desktop application has no pip:
  the first time a step needs terrio, the program asks whether to download it from PyPI (about 30 MB,
  its SHA-256 checked) into the plugin's own folder; after the download, start the step again.
  *Plugins > terrio > Install terrio...* does the same at any time, `ppg plugin terrio install` from the
  command line, and also offers to update an older terrio. terrio exists for macOS (Apple Silicon and
  Intel), Windows (x64 and ARM64) and Linux (x86-64 and ARM64). When the terrio there is older than 0.5,
  the steps that need 0.5 say so and offer the download. A terrio the program has already loaded is never
  replaced while it runs: the new one waits beside it and takes its place when the program is opened
  again (the window says so).
* **A project.** An import into a new chunk needs nothing else; the classification and the export of
  the cloud need a chunk with a dense cloud; the tiles need an orthophoto; the reference raster needs a
  chunk with a reference system (*the chunk needs a reference system (align it with GPS or markers
  first)* otherwise).
* **Memory.** The ground filters work on the whole cloud at once: tens of millions of points need a few
  gigabytes.
* **Internet**, for the sources on the web, the Planetary Computer and the geoid grids that are not on
  the computer yet.

## The data { #data }

### Vector layers { #vector-data }

* **On the web** (`https://`, `s3://`, `gs://`, `az://`): a **FlatGeobuf** with its spatial index, a
  **GeoPackage**, a **GeoParquet** or a **shapefile** with its `.qix` index is read by range requests:
  only the index and the features over the survey travel on the network, a few kilobytes of a layer of
  hundreds of megabytes. Other files on a web server (a GeoJSON, a FlatGeobuf or a shapefile without an index)
  are downloaded whole, once, into a temporary folder that goes after the step: their size is asked first, and
  above 50 MB - or when the server does not say - the window asks whether to download (`--allow-download` on the
  command line). On `s3://`, `gs://` and `az://` they are left to terrio.
* **On disk**: the same formats, also GeoJSON.
* **Reference system.** The layer's own one: the plugin moves its coordinates into the chunk's with the best
  transformation only, as for the rasters; a layer without a reference system is taken to be in the
  chunk's. PROJ's network stays as the program set it.
* **Attributes.** For the vectors into the DEM, an attribute with numbers: a height (breaklines, spot
  heights), a depth or a thickness (an excavation, a fill); or no attribute and a constant.

### Tiles of point clouds { #tiles-data }

* LAS, LAZ and COPC tiles - a folder of them, several folders, or a list of files - or a **virtual point
  cloud** (`.vpc`) made by QGIS, PDAL or terrio: a small file that lists the tiles with their extents.
* The tiles must have one reference system: tiles of two systems are refused (reproject them first).
* The surveys of several years go together as long as they share the reference system: each point keeps
  the number of its tile, so the years can be coloured apart.

### Point cloud files { #clouds }

| Format | Files | Notes |
|---|---|---|
| LAS, LAZ | `.las`, `.laz` | the formats of airborne lidar and of most programs; compressed in LAZ |
| COPC | `.copc.laz` | a LAZ arranged for reading parts of it: on the web only the parts needed are read |
| EPT | the `ept.json` of an EPT folder | the format of Entwine and of many open lidar archives; read in place on the web |
| PLY | `.ply` | the clouds of photogrammetry and of many programs |
| E57 | `.e57` | laser scanners: every scan placed with its pose, all of them in one cloud |
| ZIP | `.zip` | one of these inside |

* **On the web**: an address beginning with `https://`, `s3://`, `gs://` (Google Cloud) or `az://`
  (Azure) in place of a file.
* **What comes in**: the coordinates, the colours (16-bit colours are brought to 8 bits), or the
  intensity as greys when the file has no colours, and the classification codes. Other attributes
  (returns, GPS time) are not kept.
* **Reference system**: LAS, LAZ, COPC and EPT usually carry theirs; E57 and PLY often do not. Give
  it in the import window (for example `EPSG:32633`) when the file has none; without one the new chunk
  is local.
* **Points at most**: a cloud larger than the survey needs - a regional lidar tile, a dense scan - can be
  thinned at the import: from COPC and EPT fewer levels are read, then the points are chosen at random.
* **Only these classes**: the ASPRS codes of the classes to keep, for example `2` for the ground of a
  classified lidar, `2,6` ground and buildings.

### New chunk or in place { #destination }

* **A new chunk**, called after the file (or the name given), in the reference system of the file or
  the one given. In the window it becomes the active chunk; from the command line the active chunk of
  the project stays as it was (`--activate` makes the new one active). Its points are kept from a round
  origin, the floor of their smallest coordinates, as the program does for laser scans.
* **In place of the dense cloud of the active chunk**: the cloud there is kept as a version (in the
  *Workspace*, under the dense cloud; right click, *Make active (the other tools use it)*, to go back).
  When the file has another reference system the points are reprojected into the chunk's; a chunk
  without a reference system refuses a file with one (*... has no reference system and the file has one
  (EPSG:...): import it into a new chunk*).

### Before classifying { #before-ground }

* The classification changes only the points of classes **0** (never classified), **1** (unclassified)
  and **2** (ground) - and **3, 4, 5** when the vegetation classes are asked for: the ground takes 2, the
  rest 1 (7 the low noise, 3, 4 and 5 the vegetation when asked). Every other class stays as it is:
  buildings (6), water (9), the walls and the other archaeological classes of the program (64 and up),
  the noise found before (7 and 18, which are also left out of the filters: a wrong point far below the
  ground cannot pull the ground down), the classes of an imported lidar; and so do the points labelled by
  hand. A cloud that came in classified keeps what it has: to classify it all again, give its points
  class 1 first.
* With the vegetation classes, every point above the ground that has no other class is classed by its
  height above the nearest ground point - under 0.5 m low vegetation (3), under 2 m medium (4), higher
  high (5): standing walls, sections, spoil heaps and buildings that are not classified otherwise become
  "vegetation" too (the tooltip of the option says so). Classify them first - the walls in class 64,
  the buildings in 6: those classes stay - or correct by hand afterwards. Use it for the plants of a
  field, and look at the result.
* The cloud must be in metres with z upwards: a chunk with a reference system, or levelled.

### Reference rasters { #reference-data }

* **A Cloud Optimized GeoTIFF on the web**, by its `https://` address: only the part over the survey is
  read. Many national DEMs and global ones (Copernicus, for example) are published as COGs.
* **A STAC search**, written `STACIT:...` as terrio expects it (see the terrio documentation).
* **A file** on disk: a GeoTIFF, a JPEG 2000, an ERDAS Imagine (`.img`) file, or a PNG or JPEG with its
  world file (`.pgw`, `.jgw`) or its own georeferencing; the window has a field to browse for it.
* **A classified raster** - land cover, a geological map, a raster of categories - is recognised by its
  colour table, its category names or its attribute table: it is resampled by the nearest cell (never
  averaged into classes that do not exist) and keeps its colours, its category names and its attribute
  table in an `.aux.xml` beside the GeoTIFF, which QGIS reads.
  A classified collection of the Planetary Computer (`esa-worldcover` with the asset `map`, `esa-cci-lc`)
  takes its classes, names and colours from the collection's own description (plugin 0.4.2).
* The area read is the extent of the survey - of the DEM, else of the orthophoto, of the dense cloud or
  of the aligned photos - plus the margin; the raster is reprojected into the system of the chunk.
* **Microsoft Planetary Computer**: a collection by name - *Copernicus DEM GLO-30* and *GLO-90*
  (EGM2008 heights), *ALOS World 3D* and *NASADEM* (EGM96), *USGS 3DEP* (United States only, NAVD88),
  *Sentinel-2 L2A* in natural colours (the newest image under 10 % of clouds in the dates given) and
  *NAIP* (United States only) - or any other collection and asset of its catalogue. The catalogue is
  searched over the survey and its files read by window, their addresses signed by terrio. No account
  is needed; the anonymous access is rate limited (a subscription key in the environment variable
  `PC_SDK_SUBSCRIPTION_KEY` is sent when set). A Sentinel-2 image is slow: terrio fetches about 200 MB
  of each for a window, so only one is read.
* **Heights.** A national or global DEM may give heights above the geoid (sea level) while a drone
  survey with GNSS gives heights above the ellipsoid, or the other way round: the difference is the
  undulation of the geoid, tens of metres in many places (in a test a 30 m global DEM lay 37.6 m below
  the drone DEM). The window moves a DEM's heights into those of the survey on the way: the catalogue
  knows the heights of its DEMs, for a URL say them (see [Heights](#heights-data)).

### Heights { #heights-data }

A height system is one of:

* **the ellipsoid** (GNSS heights): of the datum of the chunk's system - WGS 84 for UTM, ETRS89 for
  ETRS89 systems - or WGS 84 when the system is on an older datum (Monte Mario, OSGB36), on which GNSS
  heights never are;
* **a geoid**: EGM2008 (`EPSG:3855`), EGM96 (`EPSG:5773`), or any vertical system of the EPSG dataset
  (`EPSG:5701` ODN, `EPSG:5703` NAVD88...): terrio uses the geoid model and the transformations that
  PROJ would use;
* **a geoid grid file** (`.gtx`, or a PROJ GeoTIFF grid `.tif`): a national geoid that the PROJ CDN does
  not carry (the Italian ITALGEO, for instance, is distributed by the IGM): heights above it.

The grids come from the PROJ CDN (`https://cdn.proj.org`) the first time they are needed - EGM2008 is
80 MB, EGM96 3 MB - and are kept in `plugins/_data/terrio/grids/` inside the plugin folder of the program
(`ppg plugin terrio version` prints it), where they serve again without the network; grids already on
the computer (a folder given in the window, PROJ's own folders) are used first. A height that no grid
moved - the grid missing and no network, or a survey outside the model - is an error (*No model moved
the heights from ... to ...*, with terrio's own reason), never a copy of the heights as they were. With
terrio 0.9 a cloud that crosses the edge of the grid is converted for the points the grid covers: the
others are left out of the new version and counted (in the summary, the log and the parameters of the
version); a DEM is converted whole or refused.

## Step by step in the program { #program }

The *Plugins > terrio* menu has *Import point cloud...*, *Classify the ground (SMRF, CSF, PMF)...*,
*Clean the cloud (LOF, DBSCAN)...*, *Colours and values from a raster...*, *Values of the points in the 3D
view...*, *Ellipsoidal and geoid heights...*, *Reference raster from the web...*, *Contours and elevation
bands...*, *Vectors into the DEM...*, *Virtual point cloud (several tiles or years)...*, *Vector layer from
the web...*, *terrio pane*, *terrio settings...* and *Install terrio...*; *File > Export > From the plugins* has *Point
cloud E57 (terrio)...*, *Point cloud EPT (terrio)...*, *Orthomosaic PMTiles (terrio)...* and *Orthomosaic MBTiles
(terrio)...*. The steps that change the project run in the background with the progress bar, then the
project is saved and the views refreshed. Most fields keep the value used the last time. The progress
bar follows terrio's work too, reprojections included, and *Cancel* stops it: nothing half-written is kept.

### 1. Import a point cloud { #import }

*Import point cloud...*

| Field | What it does |
|---|---|
| *File* | LAS, LAZ, COPC, PLY, E57, a zip of them or the `ept.json` of an EPT |
| *Or URL (https, s3, gs, az)* | a cloud on the web, in place of the file |
| *Destination* | *a new chunk*, or *the dense cloud of the active chunk (the current one is kept as a version)* |
| *Name of the new chunk (empty: file name)* | |
| *Points at most (0: all)* | |
| *Only these classes (e.g. 2,6; empty: all)* | the ASPRS codes of the classes to keep |
| *Reference system when the file has none (e.g. EPSG:32633)* | |

At the end a window gives the points imported and the chunk (*7,400 points in laser.*); a new chunk
becomes the active one. To see the cloud: the *Model* view, *Dense cloud*.

### 2. Classify the ground { #ground }

*Classify the ground (SMRF, CSF, PMF)...* works on the dense cloud of the active chunk.

| Field | Default | What it does |
|---|---|---|
| *Filter* | SMRF | *SMRF (Simple Morphological Filter)*, *CSF (Cloth Simulation Filter)* or *PMF (Progressive Morphological Filter)* |
| *Cell (m) - SMRF and PMF* | 1.0 | the grid on which the lowest surface is built |
| *Slope - SMRF* | 0.15 | the steepest ground expected, as rise over run (0.15 = 15 %) |
| *Height threshold (m) - SMRF and CSF* | 0.5 | how far above the estimated ground a point may be and still be ground (SMRF), its distance from the cloth (CSF) |
| *Slope - PMF* | 1.0 | the slope of PMF, which sets how fast its height threshold grows with the windows |
| *Initial distance (m) - PMF* | 0.15 | the first height step of PMF |
| *Largest window (m; empty: the filter's)* | empty | SMRF and PMF: the size of the largest object to take away, such as the largest building |
| *Cloth resolution (m) - CSF* | 1.0 | the size of the cells of the cloth |
| *Cloth rigidness (1-3) - CSF* | 3 | 3 for flat ground, 2 for relief, 1 for steep slopes |
| *Low noise first (class 7, ELM)* | off | the isolated points below the ground (wrong depths, reflections) found first and left out of the ground |
| *Other points as classes 3/4/5 by height above the ground (0.5 and 2 m)* | off | the vegetation classes, [with care](#before-ground): walls, sections and spoil heaps without another class become vegetation too |

The three filters are those of airborne lidar processing (PDAL), run by terrio:

* **SMRF** builds the lowest surface on a grid and grows its windows step by step, keeping as ground
  the points within the threshold of it. A good start for a photogrammetric cloud: a cell of half a
  metre to a metre, the slope of the steepest real ground (0.2-0.3 for the slopes of a tell), a
  threshold of a few decimetres.
* **CSF** turns the cloud upside down and drops a cloth on it: the points close to the cloth are ground.
  Little to set: the resolution of the cloth and its rigidness.
* **PMF** opens the surface with growing windows and a height threshold growing with them; it has its
  own fields, with its own defaults - slope 1.0, initial distance 0.15 m - apart from those of SMRF.

At the end a window counts the classes, named as the program names them, in its language:

```text
Filter SMRF: 7,400 points, 7,350 changed
  50 points of other classes or labelled by hand left as they were
  2 Terrain: 6,105
  3 Low vegetation: 140
  4 Medium vegetation: 553
  5 High vegetation: 550
  7 Noise (low): 2
  64 Masonry structure: 50
```

### 3. Clean the cloud { #clean }

*Clean the cloud (LOF, DBSCAN)...* works on the dense cloud of the active chunk, in two steps: first the
points are found and counted, then you decide.

| Field | Default | What it does |
|---|---|---|
| *Isolated points to class 7 (LOF)* | on | the local outlier factor of every point: the density of its neighbours over its own, about 1 on a surface |
| *Neighbours for LOF* | 20 | |
| *LOF threshold* | 3 | above it a point is isolated; lower: more points |
| *Detached groups (DBSCAN)* | on | |
| *DBSCAN radius (m; empty: 4 times the spacing of the points)* | empty | two points closer than this are in the same group; the spacing is the median distance of each point from the nearest one |
| *Fewest points of a DBSCAN core* | 6 | |
| *Detached when under (% of the cloud)* | 1 | the largest group is never detached |
| *The detached groups* | in a class | *in a class (below)* or *removed from the cloud* |
| *Class of the detached groups* | 18 | 18 high noise, 7 low noise: the program leaves both out of DEMs and meshes |

A group is detached when DBSCAN finds it small and it is also more than 4 radii from any other point (a
second grouping, by distance, says so): the sparse margins of a drone survey, which DBSCAN breaks into
small groups at the radius of the dense centre, stay attached to the rest. The analysis runs in the
background; then, with the program 1.3.4 or later, the 3D view shows the cloud with the isolated points
red and the detached groups orange, and a window gives the counts:

```text
7,352,132 points, spacing between the points 0.00799 m
  Isolated points (LOF > 3, 20 neighbours): 910
  Detached groups (DBSCAN, radius 0.032 m, under 1 % of the cloud, over 0.128 m from the rest): 824 with 10,301 points
    the largest: 586, 426, 186, 167, 156
```

*Apply* changes the cloud: the cloud of before goes among the versions (*Workspace*, under the dense
cloud: *Make active* to undo), the new one is named *Cloud cleaned with terrio, <date>*. The points
labelled by hand never change and are never removed; the points already in classes 7 and 18 are left out
of the analysis. The values the plugin gave the points (below) go with them.

### 4. Colours and values from a raster { #colours }

*Colours and values from a raster...* works on the dense cloud of the active chunk.

| Field | What it does |
|---|---|
| *Raster* | the rasters of the chunk: the active orthophoto and its versions, the DEM and its versions, the temperature of the thermal orthophoto, the indices and the bands of the reflectance (multispectral); or *another raster (file or URL, below)* |
| *File*, *Or URL (COG, STACIT:...)* | another raster, in any reference system |
| *What to take* | *by the raster* (colours from an orthophoto, a value from the others), *the colours (bands 1, 2, 3)*, *a value, as a dimension of the points* |
| *Band of the value (file)* | for another raster |
| *Name of the dimension (empty: from the raster)* | lower case letters, digits and `_`: `temperature`, `ndvi`, `height` |
| *Then show the value in the 3D view with* | a palette, or not |

The results of the program's raster calculator (*Tools > DEM and terrain > Raster calculator*) are offered in *Raster*
too, by their names: a value computed from several rasters goes onto the points like the others.

* **Colours.** The points the raster covers take its colours (bands of 16 bits or of floats stretched
  between their 2nd and 98th percentiles; transparent and nodata pixels give none); the others keep
  theirs, grey when they had none - a lidar imported without colours. The cloud of before is kept as a
  version.
* **A value.** A band becomes a dimension of the points: a property of the vertices of the dense cloud's
  PLY (a `float`, NaN where the raster has no value), as the program keeps its confidence; CloudCompare
  shows it as a scalar field. The colours do not change. The plugin's exports (E57, EPT, and LAS, LAZ,
  COPC, PLY from the command line) carry it as an extra dimension, and its own steps keep it.
* The raster is read tile by tile over the points - a large orthophoto is never read whole - and, when it
  is in another system, warped into the chunk's (bilinear).

*Values of the points in the 3D view...* picks one of these dimensions and shows the cloud coloured by
it (*turbo*, *viridis*, *inferno*, *grey*, *rdylgn*, *coolwarm*, *terrain*; between the 2nd and 98th
percentiles, or the limits given) beside the list *Show* of the 3D view; it can also take the dimension
away.

### 5. Ellipsoidal and geoid heights { #heights }

*Ellipsoidal and geoid heights...*

| Field | Default | What it does |
|---|---|---|
| *What* | DEM | *DEM* or *Dense cloud (active)* |
| *Which DEM* | the active DEM | or a kept version (a reference raster, for instance) |
| *Heights now* | Ellipsoid (GNSS heights) | *EGM2008 geoid (EPSG:3855)*, *EGM96 geoid (EPSG:5773)* or *other (written below)* |
| *Other system now* | | a vertical CRS (`EPSG:5703`) or a geoid file (`.gtx`, `.tif`) |
| *Heights wanted* | EGM2008 geoid | as above |
| *Make it the active version* | off | |
| *Download missing grids from the PROJ CDN* | on | |
| *Keep the grids downloaded in the plugin folder (then also offline)* | on | off: the grids are read over the network, in place, each time |
| *Folder with other grids (optional)* | | grids of your own, searched first |

The result is a new version of the DEM or of the cloud, named after the one converted (*DEM of 24/10
17:27 (EGM2008 heights)*); the one converted does not change. A window gives the shift:

```text
"DEM of 24/10 17:27 (EGM2008 heights)" (among the versions)
Heights from Ellipsoid (GNSS heights) to EGM2008 geoid (EPSG:3855): moved by -47.896 m (-47.903 to -47.890)
Grids downloaded into: .../plugins/_data/terrio/grids
```

### 6. Reference raster { #reference }

*Reference raster from the web...*

| Field | Default | What it does |
|---|---|---|
| *URL of the COG, STAC search (STACIT:...) or file* | | the source |
| *Or a file (GeoTIFF, JPEG 2000, ERDAS .img, PNG, JPEG)* | | a file on disk, chosen with the browser |
| *Or Microsoft Planetary Computer* | none | a collection of the catalogue (see [Reference rasters](#reference-data)) or *another collection (below)* |
| *Other collection and asset* | | e.g. `esa-worldcover map` |
| *Dates (imagery)* | | `2024-06-01/2024-09-30`: Sentinel-2 and NAIP |
| *Keep it as a version of* | DEM | *DEM* or *Orthomosaic*; for the collections of the catalogue the catalogue decides |
| *Margin around the survey (m)* | 20 | how far beyond the survey the raster is read |
| *Resolution (m; empty: the source's)* | empty | the cell of the result |
| *Heights of the raster (DEM)* | as the catalogue says | the heights of the source |
| *Convert the heights to* | no conversion | the heights of the survey: the ellipsoid for a drone with GNSS |
| *Name of the version (empty: from the file)* | empty | `Reference: <file name>` when empty (`Riferimento: ...` when the program speaks Italian) |

The raster is read over the survey and the margin, reprojected into the system of the chunk (bilinear
for a DEM, cubic for an orthophoto) and kept as a version: the active DEM or orthophoto does not change.
A window gives the size (*Version "Reference: dem_regionale.tif": 60 x 60 pixels at 1 m.*). The
version is in the *Workspace* under the DEM (or the orthophoto): right click, *Show*; for a DEM also
*Difference with the active DEM*. With the heights converted, the name says so (*Reference:
cop-dem-glo-30 (ellipsoidal heights)*) and the window gives the shift. A classified raster keeps its
classes (see [Reference rasters](#reference-data)): the parameters of the version say so, and a land cover
kept as the orthophoto's version shows its own colours.

### 7. Exports { #exports }

* *File > Export > From the plugins > Point cloud E57 (terrio)...*: the dense cloud in the coordinates of the survey,
  with colours and classes, as one scan.
* *File > Export > From the plugins > Point cloud EPT (terrio)...*: an EPT dataset - a folder with `ept.json`,
  `ept-data/` and `ept-hierarchy/` - for web viewers and for QGIS.
* *File > Export > From the plugins > Orthomosaic PMTiles (terrio)...* and *... MBTiles (terrio)...*: the active
  orthophoto as tiles of web maps, in Web Mercator. PMTiles is one file for web maps; MBTiles is read by QGIS,
  QField and many mapping applications.
* LAS, LAZ, COPC and PLY: from the command line (`export`).

### 8. The terrio pane { #pane }

*View > Panes > terrio* (or *Plugins > terrio > terrio pane*) is a pane beside the views - movable,
floatable, closed and opened again like the program's own. At the top, the steps that make products:
*Contours and bands...*, *Vectors into the DEM...*, *Virtual point cloud...*, *Layer from the web...*, then
*Reference raster...* and *Settings...*. Below, the state of each step in the active chunk (*not yet*, *1
product*, *3 products*) and a table of the products, with their kind; the tooltip of a row gives the
details (levels, features, cells changed, source) and when it was made.

* **Show** (or a double click): a GeoPackage on the 2D view - the bands filled in colours from low (blue)
  to high (red) and labelled with their height, the contour lines in brown, the points in blue; a version of
  the DEM as the raster of the view. The drawings stay when the view loads another raster.
* **QGIS**: the program's QGIS project (*QGIS* menu), where every GeoPackage of the plugin is a layer and
  every version of the DEM it made a raster, hidden at first.
* **Remove**: after a question, the product and its file - for a DEM made by burning vectors, its version.
* The products are listed in the *Workspace* too, under *terrio* in the chunk: double click to show one,
  right click for *Show on the 2D view*, *Open in QGIS*, *Remove...*.
* A step can be run again with other values: each run is a new product.

### 9. Contours and elevation bands { #contours }

*Contours and elevation bands...*

| Field | Default | What it does |
|---|---|---|
| *DEM* | the active one | the active DEM or a kept version |
| *Interval (m)* | the program's suggestion for about 20 levels | the height between two levels |
| *Base height (m)* | 0 | the levels are base + k x interval |
| *Elevation bands* | on | polygons between two levels, with `quota_min` and `quota_max` |
| *The contour lines too* | on | lines with `quota` |
| *Name* | from the interval | the name of the product |

terrio reads the DEM in strips: a DEM larger than memory works, which the program's own *Contour lines*
(lines only, in memory, also as DXF) cannot do. An interval that would give more than 5000 levels is
refused with the number it would make. The GeoPackage has the tables `fasce_altimetriche` (bands) and
`curve_di_livello` (lines) and is shown on the 2D view at once; the bands close along the edge of the DEM.

### 10. Vectors into the DEM { #burn }

*Vectors into the DEM...* writes the features of a vector layer into a **copy** of the DEM: a new version
(*Versions*), the active DEM unchanged unless *Make it the active DEM* is ticked.

| Field | Default | What it does |
|---|---|---|
| *DEM to copy* | the active one | the active DEM or a kept version |
| *Vector layer*, *Or URL* | | the layer (see [Vector layers](#vector-data)) |
| *Only the layers* | all | names separated by `;` |
| *What to burn* | the values of an attribute | or a constant value |
| *Attribute* | `quota` | the field with the numbers |
| *Value (m)* | 0 | the constant |
| *Add to the heights of the DEM* | off | off: the value takes the place of the height (breaklines, spot heights, a level platform); on: it is added (a depth, negative, digs a trench; a thickness raises a fill) |
| *Only the features with* | | an SQL condition, e.g. `tipo = 'scavo'` |
| *Every cell touched* | off | off: the cells whose centre is inside a polygon or on a line's path; on: every cell the geometry touches (thin breaklines) |
| *Name of the version* | from the layer | e.g. *scavo.gpkg in Active DEM* |
| *Make it the active DEM* | off | |

The window says how many cells changed (*Version "scavo.gpkg in Active DEM": 400 cells changed.*); none
means that the layer missed the DEM or the filter left nothing. Cells without data stay without data, also
under a polygon. The version is listed in the pane and in *Versions*, where *Difference with the active DEM*
shows what changed.

### 11. Virtual point cloud { #vpc }

*Virtual point cloud (several tiles or years)...*

| Field | Default | What it does |
|---|---|---|
| *Folder of the tiles (LAS, LAZ)* | | one folder |
| *Or files or folders* | | several, separated by `;` - the surveys of different years - or a `.vpc` |
| *Name of the new chunk* | from the folder | |
| *Area* | all the tiles | or *only over the survey of the active chunk (plus 20 m)*: the tiles outside are not read |
| *Points at most* | all | thinned evenly |
| *Only these classes* | all | e.g. `2,6` |

terrio builds the index (a `.vpc`, as QGIS and PDAL do: tiles, extents, points, reference system) and the
plugin reads the tiles as one dense cloud of a new chunk, which becomes the active one. Each point keeps the
number of its tile as a value, `tile`: *Values of the points in the 3D view...* colours the tiles - with the
surveys of two years, the two years. The chunk keeps a copy of the index; its tiles are read where they
are, so do not move them while you work on it. Tiles of different reference systems are refused.

### 12. Vector layer from the web { #web-layer }

*Vector layer from the web...*

| Field | Default | What it does |
|---|---|---|
| *URL (https, s3, gs, az)* | | the layer on the web |
| *Or a file* | | a layer on disk |
| *Only the layers* | all | names separated by `;` |
| *Margin around the survey (m)* | 20 | how far beyond the survey the layer is read |
| *Name* | from the file | |

The survey's extent - DEM, orthophoto, dense cloud or aligned photos - plus the margin is moved into the
layer's reference system and only the features there are read (see [Vector layers](#vector-data)), moved
into the chunk's system and written to a GeoPackage of the chunk, one table per layer. The window gives the
number of features; the layer is drawn on the 2D view at once and is in QGIS with the others.

### 13. Settings: threads and cancelling { #settings }

*terrio settings...* has one field, *terrio threads (0: the cores less one)*: by default terrio uses
all the cores but one, so the window stays responsive during a long step; a number limits it further (on a
laptop on battery, with another program at work). `--threads N` does the same on the command line, for that
command only. *Cancel* in the progress bar now reaches terrio inside its work - an import, a ground filter, a
cleaning, the colours, a reprojection, the tiles - and nothing half-written is kept.

## From the command line { #cli }

`ppg plugin terrio WHAT PROJECT ...`. The commands work on the active chunk (`--chunk NAME` for
another one); those that change the project save it.

```bash
ppg plugin terrio version
ppg plugin terrio install
ppg plugin terrio import scavo.ppg scansione.e57 --label laser --crs EPSG:32633
ppg plugin terrio import scavo.ppg https://host/lidar.copc.laz --chunk rilievo --max-points 5000000 --classes 2
ppg plugin terrio ground scavo.ppg --method smrf --cell 0.5 --slope 0.2 --threshold 0.3 --noise
ppg plugin terrio ground scavo.ppg --method pmf
ppg plugin terrio ground scavo.ppg --method csf --resolution 0.5 --rigidness 2
ppg plugin terrio reference scavo.ppg https://host/dem_regionale.tif --product dem --margin 50 --resolution 1
ppg plugin terrio reference scavo.ppg ortofoto_2010.tif --product orthomosaic --name "Ortofoto 2010"
ppg plugin terrio reference scavo.ppg --collection cop-dem-glo-30 --margin 100 --heights-to ellipsoid
ppg plugin terrio reference scavo.ppg --collection sentinel-2-l2a --datetime 2024-06-01/2024-09-30
ppg plugin terrio catalogue
ppg plugin terrio clean scavo.ppg --dry-run
ppg plugin terrio clean scavo.ppg --remove
ppg plugin terrio colour scavo.ppg --list
ppg plugin terrio colour scavo.ppg orthomosaic
ppg plugin terrio colour scavo.ppg thermal
ppg plugin terrio colour scavo.ppg index:NDVI
ppg plugin terrio values scavo.ppg
ppg plugin terrio heights scavo.ppg --from ellipsoid --to EPSG:3855
ppg plugin terrio heights scavo.ppg --product point_cloud --from ellipsoid --to italgeo.gtx --activate
ppg plugin terrio export scavo.ppg nuvola.e57
ppg plugin terrio export scavo.ppg nuvola.ept
ppg plugin terrio export scavo.ppg nuvola.copc.laz
ppg plugin terrio export scavo.ppg ortofoto.pmtiles
ppg plugin terrio contours scavo.ppg --interval 0.25
ppg plugin terrio contours scavo.ppg --interval 1 --no-lines --version ID
ppg plugin terrio burn scavo.ppg scavo.gpkg --attribute prof --add --where "tipo = 'scavo'"
ppg plugin terrio burn scavo.ppg linee.gpkg --attribute quota --all-touched --activate
ppg plugin terrio vector scavo.ppg https://host/particelle.fgb --margin 50
ppg plugin terrio vpc lidar_2023 lidar_2024 --output anni.vpc
ppg plugin terrio vpc scavo.ppg lidar_2023 lidar_2024 --label anni --survey rilievo
ppg plugin terrio --threads 4 ground scavo.ppg
```

`--threads N`, before the command, limits the threads of terrio for that command (all the cores but one
by default).

| Command | Options |
|---|---|
| `version` | the terrio in use (exit code 1 when there is none) and the folder of the grids |
| `install` | downloads terrio into the plugin's folder |
| `import PROJECT SOURCE` | a file or a web address; without `--chunk` a new chunk (`--label` its name) - the active chunk of the project stays, `--activate` makes the new one active; `--chunk NAME`: in place of the dense cloud of that chunk; `--max-points`; `--classes 2,6`; `--crs EPSG:...` |
| `ground PROJECT` | `--method` smrf, csf or pmf; `--cell` (1.0); `--slope` (the filter's: SMRF 0.15, PMF 1.0); `--threshold` (the filter's: SMRF and CSF 0.5, PMF 0.15 - its initial distance); `--window`; `--resolution` (1.0, CSF); `--rigidness` (3, CSF); `--noise`; `--vegetation` |
| `clean PROJECT` | `--no-lof`; `--lof-neighbours` (20); `--lof-threshold` (3); `--no-dbscan`; `--eps` (4 times the spacing); `--min-points` (6); `--max-share` (1 %); `--remove`, else `--detached-class` (18); `--dry-run`: only the counts |
| `colour PROJECT SOURCE` | `orthomosaic`, `dem`, `thermal`, `index:NDVI`, `reflectance:N`, `version:dem:ID`... (`--list` prints them) or a file or URL; `--rgb` or `--value`; `--band`; `--name` |
| `values PROJECT` | the dimensions of the points; `--remove NAME` |
| `heights PROJECT` | `--from`, `--to`: `ellipsoid`, `EPSG:3855`, `EPSG:5773`, any vertical CRS or a geoid file; `--product` dem or point_cloud; `--version ID`; `--activate`; `--name`; `--no-network`; `--no-keep-grids`; `--grids FOLDER` |
| `reference PROJECT [URL]` | `--collection` (Planetary Computer), `--asset`, `--datetime`, `--max-items`, `--cloud`; `--product` dem or orthomosaic; `--margin` (20); `--resolution`; `--name`; `--heights-from`, `--heights-to`; `--no-network` |
| `catalogue` | the collections of the Planetary Computer offered by name |
| `contours PROJECT` | `--interval` (required); `--base` (0); `--version ID`; `--no-bands`; `--no-lines`; `--name` |
| `burn PROJECT VECTOR` | a file or URL; `--attribute NAME` or `--value N`; `--add`; `--where SQL`; `--layer NAME` (more than once); `--all-touched`; `--version ID` (the DEM to copy); `--name`; `--activate` |
| `vector PROJECT SOURCE` | a URL or file; `--layer NAME` (more than once); `--margin` (20); `--name`; `--allow-download`: a layer without a spatial index downloaded whole above 50 MB |
| `vpc [PROJECT] SOURCES...` | files, folders or a `.vpc`; `--output FILE`: write the index only (no project); else a new chunk: `--label`, `--survey CHUNK` (only the tiles over its survey plus 20 m), `--max-points`, `--classes 2,6` |
| `export PROJECT OUT` | `.e57`, `.ept` (a folder), `.las`, `.laz`, `.copc.laz`, `.ply`: the dense cloud; `.pmtiles`, `.mbtiles`: the orthophoto |

## Reading the results { #reading }

### The classes { #reading-classes }

* The window - or the command - counts the points of every class, how many changed and how many of
  other classes (or labelled by hand) were left as they were.
* Look at them: the *Model* view, *Dense cloud*, colours *Classes*.
* Then the terrain model: *Workflow > Build DEM...* with the *Ground* class only; make it the active
  version for the tools that need the bare ground.
* Read the DTM as a hillshade or with the *Terrain* plugin. Bumps where buildings or trees stood mean
  that some of their points stayed ground: lower the threshold, give a larger window (SMRF, PMF) or a
  finer cloth (CSF). Holes and steps on steep real ground - the slopes of a tell, the walls of a trench -
  mean that ground was taken away: raise the slope or the threshold, or use CSF with rigidness 1 or 2.
* Thin structures on bare ground - a low wall, a bank - are often classed as ground: for the ground
  model that may be right, for a plan of the walls it is not.

### Cleaning { #reading-clean }

* LOF is a ratio of densities: on a photogrammetric cloud whose density changes a lot - photos taken
  from two heights, a dense centre and sparse margins - it also marks points along the edge between a
  dense part and a sparse one. A threshold of 3 leaves most of them out (2 marked them all along such an
  edge in a test on a real cloud); look at the red points before applying.
* Tree canopies whose trunks the photos did not see are detached groups too, as are birds and people:
  that is why the default is a class, not removal. A class can be changed again; removed points come
  back only with the version.
* On a full-resolution crop of 7.4 million points of a drone survey (40 x 40 m) the analysis took about
  a minute: 910 isolated points and 824 detached groups with 10,301 points.

### Values and heights { #reading-values }

* The program does not know the dimensions of the plugin: when it writes the cloud again - its own
  cleaning and classification, a crop - they go, and *Values of the points...* no longer lists them:
  take them again from the raster.
* A conversion of heights adds the same shift to every height of a place: the shape of the DEM does not
  change. Over a site the shift is almost constant (a few millimetres over a few hundred metres); compare
  it with the difference you see between two DEMs: what is left is the error of one of them or a real
  change.
* On a survey in southern Italy the shift from the ellipsoid to EGM2008 was -47.896 m, PROJ's own value
  to the millimetre; the Copernicus DEM of the Planetary Computer, moved into ellipsoidal heights, came
  15 m from that survey's DEM instead of 63 m - the rest being the drone's own heights, not GNSS ones.

### Reference rasters { #reading-reference }

The version shows the source over the survey on the grid you asked for. *Difference with the active
DEM* shows where the two DEMs differ: a uniform difference is a different height system or an offset of
the survey; a pattern is a real change (excavation, erosion, a building) or the error of one of the two.
A regional DEM of tens of metres smooths a site into a few cells: it describes the landscape around it,
not the site.

### Contours, bands and burned vectors { #reading-surfaces }

* A band holds the cells between `quota_min` and `quota_max`; the areas of the bands add up to the area of
  the DEM with data. A band that is a thin strip along the edge is the DEM's own edge, not a terrace.
* Contours of a photogrammetric DEM follow every stone: for a plan, take an interval of a few times the
  noise of the DEM, or a DEM of a coarser resolution (a version).
* A burned version changes only the cells under the features: the difference with the DEM it was copied
  from is zero elsewhere. A breakline is one cell wide; tick *Every cell touched* for diagonal lines.

### Virtual point clouds { #reading-vpc }

* The `tile` value numbers the tiles in the order of the index (from 0); the project lists the tile files in
  that order with the parameters of the import.
* Two surveys of the same ground told apart by `tile` show where they differ; for a measured difference,
  build a DEM of each and use *Difference with the active DEM*.

### Limits { #limits }

* **All in memory.** Import and classification hold the whole cloud.
* **One classification for the whole cloud.** Different parts of a site may want different parameters:
  classify chunks separately, or correct by hand (the program keeps the hand labels).
* **E57 in one piece.** The scans of an E57 are merged into one cloud at the import and written as one
  scan at the export; the program's own E57 import keeps them apart.
* **Values are not program data.** See [Values and heights](#reading-values).
* **A virtual cloud in memory.** The tiles read become one dense cloud: for a large lidar choose the area of
  the survey, a limit of points or classes.
* **Web layers without an index** are downloaded whole before the features over the survey are kept.
* **Run to their end.** The contours and the index of a virtual cloud cannot be stopped inside terrio: *Cancel*
  is heard right before and after them, and nothing is kept.
* **Burning holds the DEM in memory**, as the program's own DEM tools do: a DEM of hundreds of millions of cells
  needs gigabytes.
* **Not in the plugin.** A viewshed is in the [Terrain](terrain.md) plugin; a raster calculator is in the
  program (*Tools > DEM and terrain > Raster calculator*), whose results this plugin takes as values of the points.
* **terrio is young.** Its functions may still change before its version 1.0; the plugin accepts the
  versions it was tested with.

## Files written { #files }

* An imported cloud is the dense cloud of its chunk, in the folder of the chunk
  (`<project>.ppg.files/chunk_<n>/point_cloud.ply`); a cloud replaced is kept in `versions/point_cloud/`.
* A reference raster: `versions/dem/<id>/dem.tif` or `versions/orthomosaic/<id>/orthomosaic.tif` in the
  folder of the chunk, a tiled and compressed GeoTIFF with overviews.
* The classes are written into the dense cloud; a cleaned or recoloured cloud keeps the one of before in
  `versions/point_cloud/`, a converted DEM or cloud is a new folder of `versions/dem/` or
  `versions/point_cloud/`.
* The values of the points are properties of the vertices of `point_cloud.ply`.
* The contours and bands: `terrio/contours/<id>.gpkg`; the web layers: `terrio/vectors/<id>.gpkg`; the
  index of a virtual cloud: `terrio/vpc/<id>.vpc`, all in the folder of the chunk; a DEM with burned
  vectors: `versions/dem/<id>/dem.tif`. The project lists them with their parameters (the pane's products).
* A classified reference raster: its `.aux.xml` beside the GeoTIFF (categories and attribute table).
* The geoid and datum grids downloaded: `plugins/_data/terrio/grids/`; the clouds shown in the 3D view
  (the points found, the values in colours): `plugins/_data/terrio/preview/`.
* The project records the source of an import, the parameters and counts of the last classification
  and cleaning, the sources of the values of the points, and the source and heights of every version made
  by the plugin.
* terrio, when the plugin downloads it, goes into `plugins/_data/terrio/lib/` inside the plugin folder of
  the program (see [Plugins](../plugins.md)).
* The exports go where you choose; an EPT export is a folder.
