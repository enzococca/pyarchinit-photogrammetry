# Laser scans, lidar and photogrammetry together

Point clouds from other instruments brought next to the photogrammetry: terrestrial laser scans, the lidar of a
regional survey, the cloud of another program. The program and the *terrio* plugin import them, the program
aligns them with the photos and colours them, terrio classifies their ground and puts the heights on the same
reference; the *Powerlines* plugin finds the overhead lines in the cloud, so that the DEM and the model can be
built without them.

## What you get

* a laser scan or a lidar cloud as the dense cloud of a chunk, aligned with the photogrammetric chunk, coloured
  from its photos, or merged with it;
* the ground of the cloud classified, a ground model (DTM) built from it;
* DEMs and clouds on the same heights (ellipsoidal or above a geoid), a regional DEM or an older orthophoto over
  the survey to compare;
* the conductors and poles of the overhead lines with their sag and clearance, and a DEM without them;
* exports for laser-scanning software (E57, EPT), for web maps (PMTiles, MBTiles), and the lines as 3D
  GeoPackage, DXF and CSV.

## What you need

* The plugins **terrio** and **Powerlines** ([Installing a plugin](../plugins/guides.md#install)); terrio
  downloads its tool the first time (about 30 MB).
* The scans (E57, PTX) or clouds (LAS, LAZ, COPC, EPT, PLY, E57, also zipped or on the web).
* A photogrammetric chunk of the same place.

## Steps

### 1. Bring the cloud in

* Laser scans: *File > Import > Laser scans (E57, PTX)*: one or more scans become the dense cloud of a new chunk
  ([Laser scans](../gui/exports.md#laser-scans)).
* Any other cloud: *Plugins > terrio > Import point cloud...*, with the *Destination* *a new chunk*, and the
  reference system when the file has none ([Import a point cloud](../plugins/terrio.md#import)).

### 2. Onto the photogrammetry

* *Workflow > Combine several chunks > Align chunks...* brings the new chunk into the frame of the photogrammetric one
  when it is not
  already in its reference system; tick the chunks in the *Workspace* to see them together in the 3D view before
  and after ([Several chunks together](../gui/view3d.md#several-chunks-together)).
* *Tools > Cloud and model > Colours from the photos (scans)...* colours the scan with the aligned photos of the other
  chunk.
* *Workflow > Combine several chunks > Merge chunks...* makes a new chunk with the clouds of both, when you want one
  ([Menus: Workflow](../gui/menus.md#workflow)).

### 3. The ground and the heights

On the chunk of the cloud (or of the merged one):

* *Plugins > terrio > Classify the ground (SMRF, CSF, PMF)...*, then *Workflow > Build DEM...* from the *Ground*
  class: a terrain model ([Classify the ground](../plugins/terrio.md#ground));
* *Clean the cloud (LOF, DBSCAN)...* for isolated points and floating groups ([Clean the cloud](../plugins/terrio.md#clean));
* *Ellipsoidal and geoid heights...* to put a drone survey with GNSS heights and a lidar on geoid heights on the
  same heights ([Ellipsoidal and geoid heights](../plugins/terrio.md#heights));
* *Reference raster from the web...*: a regional DEM or orthophoto over the survey, kept as a version, to compare
  ([Reference raster](../plugins/terrio.md#reference)).

The ground model feeds the Terrain and Landscape plugins (see [Landscape prospection](landscape.md)).

### 4. The overhead lines

*Plugins > Powerlines > Detect powerlines...* on the dense cloud, best with its ground classified
([Detect](../plugins/powerlines.md#detect)). The conductors and poles show on the orthophoto and the DEM; *List of
the powerlines...* gives every conductor. Their points take the classes 14 and 15: untick those classes in
*Workflow > Build DEM...* or *Build model...* to build them without the wires
([DEM and model without the wires](../plugins/powerlines.md#dem)).

### 5. Exports

* *File > Export > From the plugins > Point cloud E57 (terrio)...*, *Point cloud EPT (terrio)...*, *Orthomosaic PMTiles
  (terrio)...*, *Orthomosaic MBTiles (terrio)...* ([Exports](../plugins/terrio.md#exports));
* *File > Export > From the plugins > Powerlines (GeoPackage)...*, *(DXF)...*, *(CSV)...*
  ([Exports](../plugins/powerlines.md#export)).

## At the end

* a chunk with the scan or the lidar, aligned and coloured, or merged with the photogrammetry;
* the classes of the cloud (ground, noise, wires, poles), a DTM, versions of the DEM on other heights or from the
  web;
* the overhead lines in the project and in their exports.

## Pitfalls and time

* **Thin cables** are often missing from a photogrammetric cloud seen from afar: fly close to the lines, or use a
  lidar cloud imported with terrio ([The flight](../plugins/powerlines.md#flight)).
* **A tilted cloud** in a local frame gives nothing sensible to Powerlines: the cloud must be in metres with z
  upwards ([What you need first](../plugins/powerlines.md#before)).
* **Heights**: a drone with GNSS gives ellipsoidal heights, a national DEM usually heights above the geoid;
  bring them together before comparing.
* **A chunk without a reference system** refuses a file that has one in place of its dense cloud: import it into
  a new chunk ([New chunk or in place](../plugins/terrio.md#destination)).
