# Processing

From the aligned photos to the dense cloud, the model, the DEM and the orthophoto: the commands of the
*Workflow* menu in their order, then what can be done with the products afterwards. A complete example with
real photos is the [tutorial](../tutorials/tell.md).

**Video** - *From photos to orthophoto and DEM* (1:52)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/core-photos-to-ortho.jpg" src="https://ppg-video.pyarchinit.com/core-photos-to-ortho.mp4" width="100%"></video>

!!! note "Saving and photos that cannot be read"
    The project is saved after each step once it has a file, with everything the step wrote in it. The steps that read the photos (depth maps,
    texture, orthophoto, *Process everything*) first list the photos that cannot be read - empty files kept
    online only by Dropbox, iCloud or OneDrive - and offer *Relink to another folder...*, *Go on without these
    photos* or *Cancel*.

## Aligning the photos

![The Align photos window](../img/gui/dialog-align.png)

*Workflow > Align photos...* is the window of Metashape's *Align Photos*:

| Choice | What it means |
| --- | --- |
| **Precision** | the size at which the photos are read: higher is slower and finds more points |
| **Generic preselection** | the pairs that overlap are found first on reduced photos (up to 40 photos every pair is tried anyway) |
| **Reference preselection** | the pairs chosen by the GPS of the photos, a previous alignment or the capture order |
| **Points** | *SIFT*, or learned points matched by LightGlue (*DISK* or *ALIKED*) for thermal photos and surfaces with little detail; the program offers to install PyTorch and kornia when they are missing |
| **Reset the current alignment** | or keep it: the photos added since join it |

Under *Advanced*:

* the limits of key points and tie points;
* the masks applied to the key points or to the tie points; *Exclude stationary tie points* (a turntable with a
  fixed camera);
* guided matching, adaptive camera model fitting;
* the GPS of the photos holding the block while it grows one photo at a time;
* the **method**: *Automatic* aligns all the cameras at once (global) from 40 photos of a drone survey (GPS
  spread over the site), one photo at a time below that and for objects and close-range scenes;
* the **GPU** for the matching: the best one together with the CPU, off, or a chosen adapter. The choice is
  remembered and serves the PatchMatch depth maps too.

Then *Import references...* and *Update georeference* place the survey on the control points, and *Optimise
cameras* adjusts the block again with them and with the [scale bars](photos-markers.md#scale-bars).

The file of the references has one line per point: its name (or the number of the coded target), X, Y, Z,
separated by commas, semicolons, tabs or spaces. A line with the system of the coordinates above the points
(`EPSG:32632`, or a PROJ string such as `+proj=utm +zone=32 +datum=WGS84`) is read as their system when none is
given (in the window: when its field is left as proposed). A name finds the target detected in the
photos whatever its spaces, case, `_` and `-`: `target1` and `TARGET_1` are `target 1`; a marker with the very
same name comes first. Names that no photo shows are listed in the log, to be placed by hand.

### Optimising the cameras

*Workflow > Optimise cameras* adjusts poses, calibration and tie points together. What holds the block:

* **3 or more control points**, or 2 or more control scale bars: fixed at their coordinates, the block bends to
  pass through them; check points and check bars measure the result;
* otherwise **the GNSS positions of the photos**, when they are accurate - an RTK or PPK fix or float, 0.5 m or
  better (*GNSS positions of the photos*: *automatic*): every photo weighs by its accuracy, and the focal length
  found by the alignment is kept, because from a single height, looking down, the positions cannot tell the focal
  length from the distance to the ground. The window says how many photos hold the block and with which RTK state
  (*GNSS positions used as a constraint: 82 photos, fix*).

Held by neither, a nadir block over flat ground can bend into a dome while the reprojection error stays the same:
the radial distortion makes up for it in the photos (82 RTK-fix captures of a P4 Multispectral ended metres from
their positions). **A safety net** watches every optimisation: when the cameras end farther from their accurate
GNSS positions than three times the offset they had, and 30 cm more than it, the optimisation is undone and the
alignment before it put back (also when it stops with an error or is cancelled). Either it bent the block, or the
positions of part of the block disagree with the control points - one flight off by its own amount, a mix of MRK
and EXIF heights (a shift common to every position, as a base on a wrong point or another height system, is
taken up by the georeference and undoes nothing): to keep such an optimisation, untick the cameras in *Reference*
(right click: *Do not use the references of all the cameras*) and run it again. *not used* leaves the positions out (the optimisation of earlier versions, still watched by the
net). The engine *Own* on *automatic* holds the block the same way, focal length included; *used with their
accuracy* and *used, with a bias per flight* leave the focal length to the adjustment, which refines it where the
block determines it (with a bias per flight the net judges each position less the bias of its flight). From the
command line: `ppg optimize project.ppg --gnss auto|off` (`plain` and `bias` with `--engine ppg`); the output says
how many photos held the block and whether the focal length was kept.

**Each part of the calibration is refined only where the block determines it.** Before adjusting, the program
measures how well the block knows each part of the calibration of each sensor (its standard deviation, from the
covariance of the adjustment). The focal length first: above 0.5 % - photos looking straight down over flat
ground, where the focal length cannot be told from the flying height, even with control points on that ground -
the focal length is not refined. It is not kept where the alignment left it either - an alignment that refined
the focal length of such a block left it anywhere - but between that estimate and the value the photos state
(their EXIF), each weighed by how well it is known: the estimate by what the block knows of it, the value of the
photos to 2 % (the focal lengths of the EXIF are rounded). A block that hardly knows its focal length ends at
the value of the photos; one that nearly determines it stays near its own estimate, also when the photos state a
value a few per cent off. The program first brings the focal length there, in small steps, with the block
following (*focal length put at 1010 px, between the estimate of the alignment (2430 px) and the value the
photos state (1000 px), and held: the block does not determine it*; the log has the figures), and a later
optimisation leaves it there. Photos that state no focal length keep the one of the alignment (*focal length of
the alignment held: the block does not determine it*). Refined there, the focal length slides with the height of
the cameras: on a ring flown once over flat ground it ended ten times too long, the cameras 131 m too high. Then
the distortion and a principal point that was asked for, each by what it moves at the corner of the photo: a
part the block determines to worse than half a pixel is held as well, the others are refined. The parts are
measured in a fixed order, each without those already held: after the focal length, from what a lens needs least
to what it needs most - the tangential distortion, the principal point, the radial distortion last - so that of
two parts the block cannot tell apart the less needed is the one given up, also when on its own it had passed
(the focal length only for the radial distortion). The same ring, once its focal length is held, determines its
radial distortion, which is refined (its check targets end at 9 mm); a grid of nadir photos over flat ground
does not - refined there, the distortion bends the block into a dome between the control points - and keeps the
one of the alignment. The result names what was held (*parts of the calibration held because the block does not
determine them: radial distortion*). A focal length or a radial term that runs away during the optimisation is
held and the optimisation run again. Oblique photos, relief or flights at two heights determine the calibration,
and it is refined as before. Clear *Keep the parts of the calibration that the block does not determine* to
refine everything anyway (`ppg optimize --free-undetermined`; in a batch, the same tick in the step). The check
runs on the native core; without it the calibration is refined as before and the log says so. When the block
gives no covariance to measure a part by, that part is kept without having been measured, and the log has a
warning; a focal length kept so stays where the alignment put it, not moved towards the value of the photos. A
block that nothing places and that cannot be measured with only its focal length free (singular there), or measures it
there worse than 0.5 %, does not know its focal length at all: that one goes to the value of the photos.

**Control points only at the corners of a flat block.** A block of nadir photos over flat ground can bend into a
dome - its middle higher or lower than its edges - while the radial distortion makes up for it in the photos.
The reprojection error does not show it, and control points at the corners of the block do not either: a dome
passes through them all. The check above keeps the optimisation from bending such a block (on a synthetic grid
of 40 photos with four control points at its corners, a point in the middle ends 3 mm off with the distortion
held and 4 to 6 cm with it refined), but it cannot flatten a block that its alignment already bent. What shows
a dome is a point in the middle: put one control point there, or at least a check point, and look at its error
after the optimisation. Photos pitched forward on strips flown both ways, or a second flight at another height,
remove the ambiguity itself.

*Engine*: *Automatic* (the default, as for the other steps: the program's choice, COLMAP for now), *COLMAP* or *Own*
(`ppg optimize --engine auto|colmap|ppg`). Held by nothing (the GPS of a drone, no control points) the adjustment may
scale and move the whole block in its internal frame; the georeference follows it, so the photos stay where they were
in the coordinate system (before, they were out of place until *Update georeference*).

### Diagnostics of the alignment

*Workflow > Alignment checks* tells why an alignment fails:

| Tool | What it shows |
| --- | --- |
| **Matching graph** | the photos where they were taken (the others in a ring); lines between matched photos, thicker and greener with more matches, red under 30; separate groups and isolated photos listed; a double click on a line opens the pair |
| **Matches between two photos** | the two selected in *Photos* (or right click on them): verified matches green, rejected candidates red, tie points blue |
| **Tie point residuals** | in the photo view, where every tie point was measured and where the model puts it: green under 1 px, orange under 3, red more; arrows 20 times longer (also from the right click on an aligned photo) |
| **Camera calibration** | the parameters of every sensor, editable as starting values, the model, *Fixed calibration* (alignment and optimisation do not change it) and a plot of the distortion (arrows over the frame and the radial shift towards the corner) |

### Check before leaving the site

*Workflow > Alignment checks > Check before leaving the site*, right after the alignment, while the trench is still
open:

* the **map of how many photos frame every point**: dark red none, red one, orange two, yellow three or four,
  green more; the photo count under the cursor; *Coverage of the photos* in the workspace;
* a **summary**: share and area seen by fewer than three photos, photos not aligned or blurred, markers in no
  photo, in one or two only.

### Precision

*Precision* in *Reference*, or *Workflow > Alignment checks > Estimate the precision*: the standard deviation of every
camera position, marker and tie point from the covariance of the bundle adjustment, relative to the control points and
their accuracy (or to the GPS of the photos).

* A column *Precision X/Y/Z (mm)* for markers and cameras, the median of the tie points under the tables, the
  precision of the camera in the tooltip of a photo.
* With a DEM, the map of its vertical precision opens in the raster view (green small, red large, sigma Z
  under the cursor; *Precision of the DEM* in the workspace).
* A spot height taken afterwards keeps its precision (also in `rilievo_originale` for PyArchInit and in the
  IFC). A new alignment or georeference drops the old precision.

## The products

### Dense cloud

![The Build dense cloud window](../img/gui/dialog-dense.png)

*Workflow > Build dense cloud...*: quality, depth filter and engine; *Depth maps only* makes the maps alone
(for the fused model, without a dense cloud). With the two-view engine the depth filter keeps, for every pixel:
*None* every estimate; *Mild* and *Moderate* what two partner photos agree on (within 2 % and 1 %) and what only one
sees; *Aggressive* only what two partners agree on within 0.5 %, comparing each photo with eight partners instead of
four. *Crop dense cloud...* keeps a height range and/or a cylinder
around the turntable axis: it takes away the mat and the targets before meshing an object.

### Model

![The Build model window](../img/gui/dialog-model.png)

*Workflow > Build model...*:

* **Source data**: the *depth maps* (the surface from their volumetric fusion, TSDF, as Metashape does: more
  faithful and with the colours of the photos, without the dense cloud) or the *dense cloud*, of which only the
  ticked classes can be meshed;
* **Surface type**: *arbitrary* (3D) or *height field* (2.5D, for terrain);
* **Number of faces**, and the voxel of the fusion of the depth maps (0 = automatic);
* **Close holes up to** (metres, 0 = none): for the height field, closes the holes whose gap between measured
  points is at most this size. The part that is closed is interpolated, not measured: the log says how many holes
  were closed and how many square metres in plan they are. What is outside the outline of the survey is never
  closed.

The height field follows the density of the points place by place: where the cloud is sparser the faces are
larger, without holes, and only the areas without points stay open ([Height field](../api.md#height-field)).

Poisson reconstruction runs in a child process: if the native code crashes, the step retries at a shallower depth
and finally builds a 2.5D height field.

### Texture

![The Build texture window](../img/gui/dialog-texture.png)

*Workflow > Build texture...*:

* **Colour correction**: exposure of the photos and vignetting, measured the first time;
* **Mapping**: *adaptive orthophoto* (terrain from the air: the texture is the orthophoto of the model, made by the
  tiled orthophoto engine; steep walls and sections get their own cells in a band below, as in Metashape);
  *generic* (each face its own cell: objects and small models); *automatic* chooses the orthophoto for large
  models facing up;
* **Texture size** 16384 or 32768 splits the texture into 4 or 16 pages of 8192 pixels (tiles of the plan, or
  groups of nearby faces), as Metashape does: every page stays readable by graphics cards and viewers.

The texture is an image (or a page each) beside `model.ply`, which carries the texture coordinates of each
face; the view *Textured model* shows the whole model.

??? example "Command line and API"
    `chunk.build_texture(size, mapping="auto")`; `integrations.metashape.reimport_model(chunk)`;
    `io.mesh_ply.read_mesh`, `write_mesh`

### DEM

![The Build DEM window](../img/gui/dialog-dem.png)

*Workflow > Build DEM...*: the source data, the resolution (automatic by default), *Fill the cells without points
between nearby points* and *Interpolate the voids* up to a width and an area ([voids of the DEM](#voids-of-the-dem)).
When the dense cloud is classified the window lists its classes with their points: ticking only *Ground* gives a
terrain model (DTM), with the gaps under what is left out interpolated; contours and volumes then use it. Noise
(classes 7 and 18) never makes a DEM or a mesh.

### Orthophoto

![The Build orthophoto window](../img/gui/dialog-ortho.png)

*Workflow > Build orthophoto...*:

| Choice | What it does |
| --- | --- |
| **Surface** | the DEM, the model or the dense cloud the photos are projected on |
| **Blending** | *Seamless mosaic* (default: the details of each cell from its best photo, the differences of light faded along the seams), *None (one photo per cell)* or *Average of the photos* |
| **Level the tone of the photos over a few metres** | with the seamless mosaic: photos left brighter or darker than their neighbours are joined over 128 pixels instead of along the seam alone, so the orthophoto seen from afar shows no straight edge (on by default) |
| **Colour correction** | exposure of each photo and vignetting of each lens, measured the first time on points seen by several photos, or before with *Tools > Photos and masks > Calibrate the colours of the photos* |
| **Remove people and vehicles seen by few photos** | where three or more photos see a cell, the best one that agrees with the others |
| **Fill small holes** | up to 100 pixels no photo sees, from their edges; larger holes stay transparent |
| **Hidden classes** | with a classified cloud, chosen classes made transparent where they are the visible surface (tools, people, vegetation) |

Every cell picks among all the photos that frame it, so no seam follows the tiles. On the synthetic trench with
half of the photos 30 % darker and every photo vignetted, the corrected mosaic differs from the one of the
untouched photos by 0.3 levels in the low frequencies (25 without correction).

**Memory.** The photos the orthophoto reads again are kept in a cache sized on the memory of the computer (a share
of it, beyond a floor of a few photos per worker). `PPG_PHOTO_CACHE_MB` in the environment, a whole number of
megabytes, sets that size by hand: smaller on a computer short of memory, larger when the photos are read again too
often; `PPG_PHOTO_CACHE_MB=0` keeps the floor alone, which is the cache of version 1.10. Any other value is ignored,
with a line in the log.

A chunk **without aligned photos** (an imported or merged model) gets its orthophoto from the texture of the model:
see [Orthophoto of a chunk without photos](multi-survey.md#orthophoto-of-a-chunk-without-photos).

### Process everything

*Workflow > Process everything...* (++ctrl+r++) runs every step in a row with the default choices; with a
project file it also writes the HTML report. With the *height field* surface, **Close holes up to** (metres,
0 = none) closes the holes of the model as in [*Build model*](#model): the closed part is interpolated, not
measured, and the log says how much.

## Versions

The windows of *Dense cloud*, *Model*, *DEM* and *Orthophoto* ask, when the product exists, whether to **keep
the current version** (to compare it) or overwrite it, and the name of the new one; a failed build puts the kept
one back.

* The workspace shows the name of the active version next to each product and lists the kept ones under it.
* A double click shows a kept version without making it active (rasters in the orthophoto view, clouds and
  models in the 3D view with a *Version: ... (not active)* label; choosing a view in the list goes back to the
  active products).
* Right click on a kept version: *Make active* (the one every tool uses; the active one takes its place among the
  kept ones), *Difference with the active DEM* (active minus kept, red where the active one is higher, blue where
  lower, dZ under the cursor; a warning when the two DEMs have different resolutions), *Export*, *Rename*,
  *Delete*.
* Right click on a product: *Keep a copy as a version* (for instance before classifying the cloud again),
  *Rename*.

Kept versions live in `versions/` inside the chunk folder.

??? example "Command line and API"
    `core.versions.keep_active`, `activate`, `versions`, `version_file`, `dem_difference`, `rename`, `delete`

## Confidence and cleaning

![The Clean the dense cloud window](../img/gui/dialog-clean-cloud.png)

**Confidence** (*Workflow > Cleaning and cropping > Compute the confidence*): for the dense cloud and/or the
vertices of the model, the number of depth maps that confirm each point (within 1 % of its distance from the
camera, the tolerance of the fusion; half an edge for a vertex); the fused cloud already has it. The 3D view
(*Colours > Confidence*, also for the model) colours the ranges 0 (grey: no map, such as a hole the mesh closed),
1 (red), 2, 3-4, 5-9, 10-19, 20 or more (blue); unticking a row of the legend hides those points or faces, a
preview of a cleaning. It needs the depth maps of the chunk.

| Cleaning | What it removes |
| --- | --- |
| **Clean the dense cloud** | points below a confidence, isolated points (statistical filter: neighbours, standard deviations), points without neighbours within a radius, detached groups smaller than a number of points, classes, a colour (with a tolerance); the points found are counted and shown in red in the 3D view, then removed when confirmed |
| **Clean the model** | detached pieces below a share of the largest one, faces with a low vertex confidence, stretched triangles, topology, holes closed up to a radius, Taubin smoothing (borders fixed), decimation; colours and confidence kept, the texture to build again |
| **Clean the tie points (gradual selection)** | thresholds on reprojection error, number of photos, reconstruction uncertainty and projection accuracy with live counts, then the camera optimisation (for models written from imported poses only the uncertainty matters) |
| **Lasso** | deletes or keeps the points and faces chosen on the screen |

Every cleaning can keep the current version first.

??? example "Command line and API"
    `ppg confidence scavo.ppg --model`, `ppg clean-cloud`, `ppg clean-model`, `ppg clean-tie-points`;
    `chunk.compute_confidence("point_cloud" or "model")`, `engine.confidence.depth_map_support`;
    `chunk.clean_point_cloud(...)`, `clean_model(...)`, `clean_tie_points(...)`, `engine.cleaning.point_filters`,
    `face_filters`, `delete_points`, `delete_faces`

## Crop

*Crop* in *Tools > Drawing* (or *File > Export > Cropped...*, *Cleaning and cropping > Crop*): drag a box or
click a polygon (double click to close) on the orthophoto or the DEM; or select a polygon (a unit) and *Crop or
export with the selected polygon*. Then choose the products:

* **exported** cut to a folder: DEM and orthophoto with no data or transparent outside the polygon, model PLY
  with colours, confidence and double-precision coordinates or OBJ with the texture, cloud LAS with classes and
  confidence, the polygon as GeoJSON;
* or **cut in the project**, with the originals kept as versions.

Model and cloud can also be limited in height.

??? example "Command line and API"
    `ppg crop scavo.ppg --polygon "x1,y1 x2,y2 x3,y3" --out ritagli` (or `--bbox`, `--wkt`, `--geojson`, `--in-project`);
    `chunk.export_dem(path, region=)`, `export_orthomosaic`, `export_model`, `export_point_cloud`, `crop_dem`,
    `crop_orthomosaic`, `crop_model`, `crop_point_cloud(region=)`

## Cutting the model

![The Cut the model window](../img/gui/dialog-cut-model.png)

*Cut* in the 3D view, or *Workflow > Cleaning and cropping > Cut the model with a plane*. The plane:

* **horizontal** (a click at the height), **vertical** (two clicks: the plane through their line in plan),
  **through three clicked points**, **dipping** (dip direction and dip);
* along a section of the *Sections* pane, or through the selected markers.

Keep the part above or below (above = left of the line from point 1 to point 2 for a vertical plane), or a slice
of a thickness, as the model of the chunk (the previous one among the versions) or as a file; or save both
parts, or a series of parallel slices every given step, as PLY (or OBJ with the texture) in world coordinates.

Faces crossed by the plane are cut on it, with colours, confidence and texture coordinates interpolated. *Close
the cut solids* fills the cut face of every closed solid in its own colour (the units of the geoarchaeology
plugin, US proxies, a vessel: its hollow stays hollow); open surfaces stay open. Solids imported side by side (a
model of stratigraphic units) stay separate solids.

??? example "Command line and API"
    `ppg cut-model scavo.ppg --horizontal 101.5 --keep below` (or `--vertical X1,Y1,X2,Y2`, `--points ...`,
    `--plane X,Y,Z,NX,NY,NZ`, `--dip X,Y,Z,DIPDIR,DIP`; `--keep above/below/slab/both/series`, `--thickness`, `--step`,
    `--out`); `chunk.cut_model(point, normal, keep=...)`, `engine.mesh_cut.clip`, `slab`, `series`, `horizontal`,
    `vertical`, `through_points`, `dipping`

## Reconstruction region

*Workflow > Reconstruction region*: a box (yellow in the 3D view; *Region* shows or hides it) around the tie
points, turned to face the 3D view, over the selected polygon of the plan, or with typed centre, size and
rotation. Depth maps, dense cloud and model built afterwards stay inside it - the trench and not the field
around it, the pot and not the table - and so do DEM and orthophoto. *Clear the region* goes back to everything
the photos see.

## Orienting a local system

A survey without coordinates - no control points, no GPS worth using - comes out of the alignment in a frame of
its own: the trench leaning by some degrees, an object lying on its side, the origin somewhere in the middle.
*Workflow > Markers and references > Orient the local system...* puts that frame where it belongs: an origin, an x axis
and a horizontal plane chosen on the survey itself. The chunk stays LOCAL; nothing is re-computed from the photos.

![The Orient the local system window](../img/orient-dialog.png)

**Three points.** **A** is the origin, **B** gives the direction of the x axis (*x along A→B*; unticked, x keeps
its present direction), **C** is a third point of the horizontal plane (without C the plane stays as it is and only
the turn about the vertical and the origin change). Each point comes from:

* **In 3D**: a click on the model or the cloud of the 3D view;
* **On the orthophoto**: a click on the raster shown, its height read from the DEM ("No DEM at that point" when
  there is none);
* the **list of markers**: a marker already placed, at its position.

**Fitted plane.** The horizontal plane fitted to an area: *Select the area in 3D (lasso)* or *Draw the area on the
orthophoto*. The window says how many points it took and how far they lie from the plane (NMAD); A and B, when both
are given, still set the origin and the x axis. A floor, a mosaic, the top of a wall.

![The axes previewed in the 3D view](../img/orient-preview.png)

While the points are chosen, the 3D view shows the new axes (x red, y green, z blue, the horizontal plane as a blue
square) and the window writes the tilt, its direction, the turn and the translation. *Flip* turns z upside down -
the window suggests it when z would point away from the photos -; *Height of A* and *X, Y of A* give the origin its
coordinates. **True distance A-B** scales the survey so that A-B measures what was taped on site: it becomes a
control scale bar "Orientamento A-B" on the orientation markers (off when control scale bars already give the scale).

**What follows the chunk.** *Apply* moves everything kept in the coordinates of the chunk: drawings of the plan and
spot heights, break lines, free drawings, stones, sections and elevations (their drawings with them), orthophoto
patches, the reconstruction region, US proxies, the references of the markers and, with *Move the aligned chunks
too*, the chunks aligned to this one. Cameras, tie points, dense cloud and model are not touched: they follow by
themselves.

**What stays where it was.** Geometries already sent out - units and spot heights written to PyArchInit, a QField
project, files exported - keep the old coordinates: the result window lists them, to send them again.

**The orientation markers.** Three markers, *Orientamento A*, *B* and *C*, appear in the *Reference* pane with
their new coordinates. Leave them there: a new alignment, *Update georeference* or *Process everything* (which
aligns again, and that is safe) put the frame back through them. Deleting them gives the alignment's own frame back
at the next alignment. A marker seen in fewer than two photos is listed as weak: it cannot be found again after a
new alignment.

**Field coordinates replace the hand orientation.** When the site grid arrives later - three or more control markers
with coordinates from the total station or the GNSS, or, in a system chosen for the chunk, three or more photo
positions - those place the survey and the orientation markers step aside: they take no part in *Update
georeference*, the *Reference* pane shows them in grey as "orientation, not used" with no error (their coordinates
are in the hand frame), and a new hand orientation is refused while the control points are there. A system chosen
with nothing else to place the survey (A set on known X, Y and height) keeps the orientation markers placing it.

**A block of photos with GPS.** Even when the photos have GPS positions (in a real system, as those of the EXIF),
after a hand orientation the next alignment keeps the hand orientation: the orientation markers place the chunk, which
stays LOCAL, and the photos' GPS is not used to place it while they are there. The GPS places the survey again when you
remove the orientation markers (the next alignment puts the chunk in the GPS system), when you choose a real system for
the chunk, or when three or more other control points are measured.

**Products to rebuild.** DEM, orthophoto and the rasters made from them (precision, coverage, reliefs, slope,
aspect, TIN) are grids in the old plan: they read *to rebuild*. The raster view says so in a yellow band over the
picture, and the drawing tools refuse to draw on it. *Workflow > Rebuild the stale products* (also offered by the
result window) makes them again in order with the parameters they had, keeping the drawings; what it cannot remake
(raster calculator, multispectral, thermal and satellite rasters, kept versions) is listed to be done by hand.
Elevations without a scale stay valid: they move with the chunk. The rebuild is one step of *Edit > Undo* (all the
products come back together as they were). The DEM and orthophoto of before stay among the versions only when
*When rebuilding, keep the active DEM and orthomosaic as versions* is ticked in the *Workflow* menu (off by default:
they are in the old frame, they cannot be compared pixel by pixel with the rebuilt ones, and on a large survey they
take GBs).

**Refused.** The window does not open, and says why, when something else gives the orientation: a chunk in a
coordinate system (the control points do it), three control markers with coordinates (change those), a chunk
aligned to another (orient the reference chunk: the others follow). A true distance is refused when control scale
bars give the scale. Photos with GPS positions are replaced by the orientation markers (the result says how many).

**Undo.** The whole orientation is one step of *Edit > Undo*.

??? example "Command line and API"
    `ppg orient scavo.ppg --points "0.12,0.40,1.95;1.80,0.52,2.21;0.30,1.75,1.88" --dry-run` prints tilt, turn,
    translation and what would move, without saving; `--markers "1,2,3"`, `--plane-from area.wkt`, `--quota`,
    `--origin X,Y`, `--distance L`, `--flip`, `--x-kept`, `--no-aligned`, `--chunk`. A plugin calls
    `context.orient(points=[a, b, c], distance=2.0)`.

## Elevations

*Workflow > Elevations and developments > Elevation or cylindrical development...*, *Elevation* in the *Sections* pane,
or the **Elevation** button
of the 3D view. The orthophoto and the relief of the model are built on a plane, or on a cylinder, that comes from:

* the **vertical plane of a section trace**, seen from where the photos are or from the side chosen;
* the **plane of three or more selected markers**, with the axes chosen as in Metashape: the horizontal axis runs
  from one marker towards another (u = 0 on the first), the vertical one is perpendicular to it and upwards, or
  runs between two more markers. Walls, and also sloping or horizontal surfaces: a mosaic floor, a vault, a
  leaning wall. The plane always faces the photos: when the first marker is on the right as the viewer sees it,
  u grows the other way;
* the **3D view as it looks now** (*Elevation > Orthophoto from this view*): the plane perpendicular to the line
  of sight, the top of the screen up, the right to the right; what the view shows, or the whole model;
* **three points clicked** in the 3D view (*Elevation > Plane through three points*): the horizontal axis from
  the first to the second;
* the **cylinder of a selected polygon**: the development of a well or a tower, seen from inside or from outside;
* a **wall traced on the plan**: a line clicked on the orthophoto or the DEM, bent or curved, along which the face of
  the wall is unrolled round its corners (*Workflow > Elevations and developments > Wall traced on the plan...*, see
  [A wall traced on the plan](#a-wall-traced-on-the-plan)).

**The axis of a cylindrical development.** The dialog of a cylinder asks for its *Axis*:

* **Vertical** (the default): v is the height, as on a section. A tower that leans, or whose courses are not level,
  comes out with its crest and its courses as waves: the height is right, the picture is not straight.
* **The region's** (offered only when the chunk has a region): the Z axis of the region, as Metashape develops a
  cylinder along its region.
* **From the tower's crest**: the normal of the plane through the top of the wall all round (the highest point of
  the model every 5 degrees, a plane fitted twice leaving out the points far from it). A crest that is not a plane
  - a side collapsed - is refused with its residual: use the region's axis or two points then. A single fallen
  stretch is left out and does not tilt the axis.
* **Two points in the 3D view**: after the dialog, click two points of one straight line of the structure that
  runs along its axis and is not battered (a column, a shaft, an upright edge), the bottom one first. A click lands
  on the face of the wall: two clicks on a battered tower give the batter, not the axis - for a battered tower the
  crest or the region is the way. The window warns when the line of the two points is not parallel to the tower:
  the wall seen along the line, its centre at the foot and at the top more than 30 cm apart, or more than 1 degree
  off.

Whatever the method, the axis passes through the centre of the tower: once its direction is known, the wall is seen
along it and a circle is fitted there, so a polygon drawn at the foot of a leaning tower does not put the axis off
centre higher up.

With a tilted axis **v is the distance along the axis**, not the height, and the courses and the crest come out
straight. **v = 0** is where the axis crosses the crest's mean height (*From the tower's crest*), the midpoint of the
two points (*Two points*) or the model's mid height (*The region's*). Before building, the window says the tilt and its direction ("axis tilted 6.6° towards NE", the direction
the top leans to); cancel there if it is not the tower's axis. The tilt stays with the elevation (its tooltip in the
workspace).

**Scale on the wall.** By default u is the arc on the reference cylinder (the circle fitted to the polygon): where
the wall stands outside the circle the development is shorter than the wall, where it stands inside it is longer.
With *Scale on the wall* u is the length measured along the wall (an oval tower, an irregular well): a first pass
measures where the wall is all round (the median of each degree, so a drainpipe or a tree in front of it does not
count), then the development is built on that length.

<figure markdown="span">
  ![The 3D view with the Elevation button](../img/gui/elevation-3d-view.png)
  <figcaption>The 3D view looking at a tell from the south: <em>Elevation > Orthophoto from this view</em> takes this plane.</figcaption>
</figure>

<figure markdown="span">
  ![The dialog of the orthophoto from this view](../img/gui/elevation-view-dialog.png)
  <figcaption>The dialog: elevation or section, what the view shows or the whole model.</figcaption>
</figure>

<figure markdown="span">
  ![The orthophoto from the view in the raster view](../img/gui/elevation-from-view.png)
  <figcaption>The result: an orthophoto of the model as the view looked at it, in metres of its plane (Tell Sultan, local reference system).</figcaption>
</figure>

**Elevation or section.** An elevation shows the surface seen from the plane; *Depth in front / behind* keep only
the surface near the plane, so scaffolding or a section in front of the wall does not hide it. A **section** takes
away everything in front of the plane and shows what lies behind it; the line where the plane cuts the model - the
**profile** - is drawn in red on the orthophoto and exported with it as a DXF.

<figure markdown="span">
  ![A section across a tell with its profile](../img/gui/elevation-section.png)
  <figcaption>A section west-east across the tell, seen from the south: the profile of the cut in red, what lies behind the plane coloured; v is the height.</figcaption>
</figure>

**Coordinates.** The orthophoto is in metres of the plane: u along it, v upwards. When v is vertical (within a
degree: a section trace, a wall with level markers, a level view) **v is the height**, so the elevation is read
with its true heights. The markers that lie on the plane are drawn on it with their labels.

The elevations are listed in the workspace (*Elevations*): a double click shows the orthophoto in the raster view
with the relief as Z under the cursor (distance from the plane towards the viewer: bulges and leans of a wall);
the right click exports orthophoto, relief, plane and profile, or deletes them. Measures on an elevation are in
its metres. From the command line:

```bash
ppg elevation scavo.ppg --markers M1,M2,M3 [--vertical M4,M5] [--section]
ppg elevation scavo.ppg --trace X1,Y1,X2,Y2 [--side X,Y] --section --back 2
ppg elevation scavo.ppg --facing NX,NY,NZ --centre X,Y,Z [--up 0,0,1]
ppg elevation scavo.ppg --circle X1,Y1,X2,Y2,X3,Y3 --outside [--axis vertical|region|crest|points]
    [--axis-points X,Y,Z,X,Y,Z] [--scale cylinder|wall]
ppg elevation scavo.ppg --like ID [--like-chunk CHUNK] [--same-frame] [--chunk CHUNK] [--name NAME]
```

`--like` builds on the frame and grid of an elevation already made (its id or name; of `--like-chunk`, by default of
the same chunk): the same plane or cylinder - a development scaled on the wall keeps its length along the wall, not
one measured again -, resolution, bounds, depth (`--front`/`--back` come from it), kind and mosaic settings (colour
correction on or off as there); not its patches nor its drawings. No other option of the surface goes with it.
Another campaign on the same wall, in another chunk of the same reference system, then lies on the same pixels and
the two compare cell by cell. Two chunks in a LOCAL frame have worlds of their own: `--same-frame` says they are
in the same frame (aligned, merged, oriented on the same markers), without it the command refuses. Without
`--name` the new elevation takes the source's name made distinct ("Torre (2)").

**Backlit photos.** Every elevation dialog has *Leave out the backlit photos (over 2 % of the pixels blown)*: a
photo taken against the light, the sky burnt white behind the wall, does not paint the elevation. A photo is backlit
when more than 2 % of its pixels have all three channels at 250 or over. The entry says how many were left out (its
tooltip in the workspace); the colour correction of that build is measured on the photos kept, and the chunk's own
correction is not changed. When every photo is backlit the build stops with an error. On the command line:
`--skip-backlit`.

### A wall traced on the plan

A wall that turns corners, bends or curves - an enclosure, the rooms of a building, a terrace wall that follows the
slope of a hill - does not lie on one plane. *Workflow > Elevations and developments > Wall traced on the plan...* (or
*Wall traced on the plan* as
the surface in the elevation dialog) opens the pane **Wall traced on the plan** on the right: the line of the wall is
traced on the plan, and its face is unrolled along that line into one elevation, round its corners, without the
panels of several planes glued together.

**The steps of the pane.** Each step has a mark (to do, running, done) and a line that says what it found.

1. **Line of the wall on the plan.** *Trace on the plan*: click the vertices of the wall's line in the 2D view (the
   orthophoto or the DEM; the plan is shown first if an elevation is open), **Backspace** removes the last one,
   **Enter** or a double click ends, **Esc** gives up. A curved wall is clicked with many points: the line through
   them is one smooth line, not facets. Clicks closer than 1 mm are one point; a last click within 5 cm of the first,
   on a line of four points or more, closes the line on it (a room traced all round). The line is checked at once: a
   line that **crosses or touches itself**, one that **turns back** on itself (a turn over 170 degrees: trace the two
   faces as two walls) or one without two different points is refused, said in the pane. The two other ways to get
   the line - following the wall between two clicks and the walls proposed on the plan - are in
   [Automatic tracing](#automatic-tracing) below.
2. **Snap onto the face of the wall.** The elevation is built on the line **as clicked** unless you tick *Snap to
   the face* (off by default; the tick is kept while the program is open). The snap is a proposal: once the line is
   traced the program moves a copy of it onto the face of the model and draws it on the plan (dashed, "snapped
   (proposal)") with how far it moved, and you tick the box only when it lies on the face you meant. It works one
   straight stretch at a time: a line clicked on the crest, in the middle of the wall or on the
   floor in front of it lands on the face. *Search band* (2.5 m) is how far in front of the clicked line and behind it
   the face is looked for. What the click stands on decides the direction: on the wall or on the ground beside a
   trench the face is the first surface in front, met from inside; on the floor in front of the wall or in the air of a
   trench it is the first surface behind. The other side of a narrow room or of a trench is not taken for it; in a
   trench or a corridor narrower than the band, make the band smaller than their width. The face is always the one
   seen from your side: on a wall against high ground (sand on your side, a deep trench on the other) the low face over
   the ground is taken, even 20 cm high, never the tall face of the trench; when your side shows no face the clicked
   line is kept. *Smooth the line* (0 m, none)
   smooths a curved wall clicked with many shaky points over that length, before the snap. The state line says how
   far the proposal moved the vertices (the median and the most, in cm) and how many stretches it kept as clicked, the
   shift of every vertex is listed, and the line of the plan carries the same figures. The line the elevation is built
   on is drawn whole, the other dashed; *Snap again* repeats the proposal after a change of band or smoothing.
   **Leave the box unticked** when the proposal moved a vertex where you did not mean it (a rubble heap, a buttress, a
   wall in front, the far face of a trench), when the face is so broken that no straight stretch fits it, or when the
   line was already drawn on the face with care. When the face is not found along the line there is no proposal and
   the pane says so.
3. **Side, heights and depths.** *Side to look from*: *Where the photos are* (the default: the side most of the aligned
   photos stand on, each weighted by its distance and how it looks at the wall, so a nadir flight does not outvote the
   close-ups of the face), *To the left of the trace* or *To the right of the trace* (as walked from the first click).
   When the weaker side weighs 60 % of the stronger or more the window asks, with both weights; they are also shown
   in the pane. A change of side makes the proposal again (another face is looked for). *Lowest height* and *Highest
   height* are read on the model along the line used - the heights of the wall, not of the ground around it -
   rounded outward to 5 cm; change them freely. *Depth in front* and *Depth behind* (0.5 m each) keep only the
   surface near the face: scaffolding or a wall in front is passed through. *Extend before* and *Extend after*
   prolong the elevation past the first and the last point along the line's end directions (the line stays as
   traced): a stretch of the wall that the plan does not show clearly, or the ground at its ends.
4. **Elevation.** *Resolution* (automatic: the GSD), *Blending*, *Colour correction*, *Without the backlit photos*,
   *Name* (default "Prospetto del muro"), then **Build the elevation**. It is listed in the workspace like any other
   elevation and shown in the raster view; *Export for publication...* is described
   [below](#finishing-for-a-publication).
5. **Other campaigns.** The same wall in the other chunks: see [below](#the-same-wall-in-several-campaigns).

The line is kept with its chunk and its project: another chunk made active, or another project, empties the pane.

**`u` runs along the face.** On an elevation of a traced wall `u` is the **length measured on the face of the wall**,
from the first point (or from the start of the extension) left to right as the viewer sees it, and `v` is the
**height**. A wall that bows, or whose line was clicked a little off, is as long on the elevation as on the ground:
the face is measured in columns of 1 cm, a column counts as face where the model is met at 10 % of its heights at
least, and a roughness under 5 cm adds no length. With `--scale trace` (command line) `u` is the length along the line
instead. The tooltip of the elevation in the workspace says which. A wall where no column of face is found along the
line is refused with that rule, in the pane, and nothing is built.

**What a corner looks like.** At each vertex the line turns along a small arc, so the direction of view turns
without a jump. At a **convex corner** (the outside of a building) the view fans round the corner: the stones of the
corner are seen in a continuous band, without a gap. At a **re-entrant corner** (the inside of a room) nothing folds:
no stone is shown twice. The arc is as large as the depth in front plus 2 cm, so a re-entrant corner keeps the whole
depth in front; at a sharp turn it is smaller. The depth band ends where two parts of the line are equally near - the
middle of a narrow room, the centre of an arc - 2 cm short of that place: what lies beyond belongs to the other part
of the wall and is not taken twice. The corners are counted in the result ("corners: 2") and marked on the comparison
sheet.

**Drawings across a corner.** Units, spot heights and the other drawings are drawn on the elevation as on any other,
in its metres (u, v), and may run across a corner. When they are exported in 3D (the `_disegni_mondo.gpkg`, the 3D DXF,
the live link with QGIS or RustGIS) every vertex is put on the surface of the wall at its place, the outline
densified every 2 cm (or twice the resolution): a unit across a corner bends round it, and in plan it falls on the
wall where it was drawn. A hole of the relief up to 0.25 m along the wall is bridged by the depths on either side.
*Drawings from another elevation...* onto a traced wall moves a drawing only where it lands within 5 cm (or three
pixels, when that is more) of that wall's surface; the others stay where they are, said in the log.

**The layer *Tracce dei prospetti*.** The plan shows the trace of every elevation of the chunk - traced walls, planes
and cylinders; sections have their own layer - as a line with the elevation's name, on the plan only, never on an
elevation. A double click on a trace opens its elevation. The layer goes to QGIS through the live link, one way,
with the fields `etichetta`, `prospetto` (the name), `prospetto_id`, `tipo` (`plane`, `cylinder`, `path`) and
`lunghezza_m`; the trace keeps the sharp corners of the line, not its arcs. The 3D GeoPackage of an elevation also
holds its trace as the table `traccia`, at the middle height.

#### The same wall in several campaigns

A wall surveyed in several years, each year a chunk of the same project already placed together (ties between
chunks, the same markers, the same reference system), is built on **one grid**: *Same elevation on other chunks...*
(right click on the elevation in the workspace, or *Other campaigns* in the pane) lists the other chunks with a model,
those in the same reference system ticked, with a **date** for each (*YYYY-MM-DD*: the date of the chunk, else the
middle date of its photos; the dates of the campaigns already in the group can be changed there too). Each chunk
ticked gets the elevation on the same frame, grid, bounds, resolution, depth and mosaic settings (as `--like`), so the
orthophotos lie on the same pixels. The elevations made are kept together as the **group** of that wall; the tooltip
of each says the group, how many campaigns it holds and its date.

A chunk is refused, with its reason, when it is already in the group, has no model, or is in another reference
system (both are named). Two chunks in a **LOCAL** system have worlds of their own: the window asks whether they are in
the same frame (aligned, merged, oriented on the same markers); no, and nothing is built. A chunk where the wall is
not found is said as empty. What was built before an error is kept.

#### The comparison sheet

*Comparison sheet...* (on an elevation in a group, or in the pane) writes one image (PNG, or JPEG) and a PDF beside
it: the campaigns **stacked on one u axis**, the oldest on top, each with its label and date; the heights every
0.5 m on the left of every band, the distances along the wall, the **corners** of the trace as red dashed
lines through all the bands with a triangle on top; the title is the group's name or the one given. The grid is the
group's reference elevation; a campaign on another grid (rebuilt at another resolution, or shifted by part of a pixel)
is left out with its reason. A wide wall is reduced by a whole factor to 6,000 pixels at most. An existing image or
PDF is replaced only after a question (on the command line, `--overwrite`).

#### The composite of the campaigns

*Composite of the campaigns...* makes one elevation of the wall **as it was when it was most exposed**: for each cell
the most recent campaign, replaced by an older one where that one is **deeper by more than 0.15 m** (the threshold
can be changed) or where the recent one has nothing - a stretch since covered by sand, collapse or a backfill. The
colours of the older campaigns are matched to the most recent one on the cells they share near where they take over
(*Match the colours...*, on by default; the change is held to a gain between 0.5 and 2). The composite is an
elevation of the chunk the wall was traced on (kind `composite`, named "<wall> <first year>-<last year>"): it can be
drawn on, exported, finished and compared; a raster `sources.tif` says for each cell which campaign it came from, and
the elevation records its threshold and its sources. Every campaign needs a date (the window asks for the missing
one first).

It is **stale** when a campaign is built again, patched, or its date changes the order: the tooltip and the status
bar say "Composite to make again"; *Make the composite again* (right click on the composite, or in the pane) makes it
again in place with the same threshold and colours. A composite has no photos: patches and the texture painting are
refused on it.

#### Finishing for a publication

*Export for publication...* (right click on any elevation, or in the pane) writes a copy for a book or a poster -
**the elevation itself stays as measured**: the orthophoto and the relief in the project are not touched. In order:

* **Fill the holes**: a hole up to *Largest hole to fill* (0.5 m) across is filled with colour and texture from its
  edges; a larger one only where the relief has surface in it (colour missing on a measured wall); a larger one
  without surface is an **opening** - a door, a window - and stays open. The message says how many openings were
  left open.
* **Outside the wall white**: what lies outside the span of the wall (the sky over the crest, specks of ground)
  white in a JPEG, transparent in a TIFF.
* **Level the colour**: the slow changes of light along the wall are taken away (Lab, over about 250 pixels). It also
  evens out the real shading between parts of the wall that face the light differently: untick it when that matters.
* **Paint over the targets**: the markers lying on the elevation, 18 cm around each.

*One pixel in* N reduces the image. The file is a JPEG (`.jpg`, white outside) or a GeoTIFF (`.tif`, transparent
outside, in the elevation's metres) and must be written outside the project's data folder.

#### Automatic tracing

Besides the clicks, the step *Line of the wall on the plan* has two ways to find the line on the **DEM**:

* **Follow the wall between two clicks**: click the two ends of the wall (and, if needed, points it passes through, in
  order), double click to end. The line follows the middle of the crest of the wall on the DEM (and the edges of the
  orthophoto): a crest is what stands higher than the ground on both sides within 2 m, the ground looked for only up to
  the first thing higher, so that rubble against a face, the edge of a trench beside the wall or a parallel wall 0.5 m
  away are not taken for it; the top of a wall against a tower counts at half strength. On a wide, rough top the line
  is evened out along the wall, so that it does not zig-zag across the top between the stones. It is shown as a proposal: "Proposed line: N vertices, L m, P % on the crest". Under half on the
  crest it is weak, and the pane says so: **Add via points** (one click where the wall passes; the line is looked for
  again through it), or tick **Use SAM where the wall is low** (SAM 2.1 cuts the wall out of the orthophoto from the
  clicks, when it is installed). **Keep** makes the proposal the line of the wall, with its snap proposed and its heights
  (the side is asked when the photos stand on both sides).
* **Propose the walls**: the crests of the walls of the whole plan (over 0.3 m above the ground on both sides, at least
  3 m long), as
  dashed lines in the layer *Muri proposti*; a click on one makes it the line of the wall, checked and with its snap
  proposed as if it were clicked.

Where a wall is barely distinct from what leans on it (rubble up to a few centimetres from its top, a ledge of ground
narrower than about 0.25 m between it and a trench) the line can run off the middle of the top by some centimetres; a
small block taller than the wall and built against it (a tower 3 m across), or a curved tower the wall runs along, can
draw the line over its own top or edge: add a via point on the wall there. A wall still buried on one side up to about
its top (bared on one face only, the baulk at its top or up to 0.5 m higher) is no crest: click via points or use SAM.
Bushes taller than the wall beside it hide the ground: use a DEM without vegetation. On a large plan (over about
400 m a side) the walls are proposed on a coarser grid (up to 4 million cells, about 0.3 m for 600 m), so their lines
are less precise there; follow a wall between two clicks for its exact line. The followed line runs on the top of the wall and cuts an inner corner across its top: the snap proposed puts the line
on the face and the corner back in place. Check it on the plan and tick *Snap to the face* before building.

#### Limits

* The line is a line **on the plan**: no traces in 3D, no inclined traces. `v` is always the height; a battered wall is
  a change of depth, a sloping crest is fine.
* A **closed line** (a room traced all round) is unrolled as a strip from the first point round to it again: the two
  ends meet at a sharp corner, without an arc, and the strip is not joined into a ring. A round tower or a well is a
  cylinder.
* An orientation of the chunk that **tilts** it (a new vertical) is refused while it has elevations of traced walls,
  with their names: remove them and trace the walls again after it. A turn about the vertical, a shift and a scale move
  them with the chunk.
* A section is not made on a traced wall: the elevation is built (the window says it).
* The snap (and its proposal) needs a model along the line; the followed line and the proposals need a DEM.

#### On the command line

```bash
ppg elevation scavo.ppg --path "X1,Y1 X2,Y2 X3,Y3" [--side auto|left|right|X,Y] [--extend 5,5]
    [--heights V0,V1] [--snap] [--snap-band 2.5] [--smooth 0] [--scale wall|trace]
    [--front 0.5] [--back 0.5] [--resolution R] [--skip-backlit] [--name NAME] [--chunk CHUNK]
ppg elevation scavo.ppg --like ID --chunks "2019,2024" [--dates "2019=2019-06-10,2024=2024-07-02"] [--same-frame]
ppg elevation scavo.ppg --like ID --compare confronto.png [--title T] [--overwrite]
ppg elevation scavo.ppg --like ID --composite [--deeper 0.15]
ppg elevation scavo.ppg --like ID --finish prospetto.jpg [--no-fill] [--no-mask] [--no-level] [--no-targets]
    [--reduce N] [--max-hole 0.5]
```

* `--path`: the line, two points at least, in the chunk's reference system, separated by spaces. It prints
  `NAME: W x H px at R m/px; v = height; L m along the wall; corners: N` and, when snapped, how far the vertices
  moved. `--side` takes a word or a point on the viewer's side (also with `--trace`); `--extend A,B` metres before the
  first point and after the last; `--heights` the heights (default: those of the wall on the model); the line is used as given;
  `--snap` (off by default) builds on the line snapped onto the face, `--snap-band` (with `--snap`) and `--smooth` as
  in the pane; `--scale wall` (default) or `trace`. `--section`
  is refused with `--path`, and the path options without it.
* `--chunks` (with `--like`, not with `--chunk`): one line per chunk - built, refused with its reason, or empty - and
  one for the group; exit code 1 when nothing was built. `--dates` dates the campaigns.
* `--compare` builds nothing and prints the image and the PDF, and the campaigns left out; `--title` the title;
  without `--overwrite` existing files are kept and the command fails.
* `--composite` makes (or makes again) the composite of the group of `--like`; `--deeper` the threshold in metres.
* `--finish` exports the elevation `--like` finished: `--no-fill`, `--no-mask`, `--no-level`, `--no-targets` leave
  out a step, `--reduce N` one pixel in N, `--max-hole` the largest hole filled everywhere.
* `--skip-backlit` goes with a build, not with `--like` (that elevation's own setting is used).
* An elevation that is in no group gives an error with `--compare` and `--composite`. These options take `--like`;
  `--chunks`, `--compare`, `--composite` and `--finish` do not go together.

### Drawings on elevations and sections

What is drawn while an elevation or a section is shown - units (US, USM), spot heights, measuring points, stones, lines -
belongs to it, in its own metres (u, v), and never appears on the plan; what is drawn on the orthomosaic never
appears on an elevation. Opening the plan or another elevation keeps the drawings of the one left with it, and they
come back with it, also when the project is opened again. *Modifica > Annulla* takes back an edit on the elevation
where it was made.

The drawing tools are the plan's own - draw, *Modifica i vertici*, reshape, delete, layers, attributes, snapping,
undo and redo - working on the drawings of the elevation shown. In the **workspace** each elevation lists its
drawings under it (*Unità stratigrafiche (n)*, *Quote (n)*, *Punti di misura (n)*, *Linee (n)*, *Pietre (n)*); a
double click shows the elevation.

* A **spot height** clicked on an elevation takes the height of the surface there (the world Z of the point of the
  model, read through the relief), and its position in plan; on the elevation it shows that height. A **measuring
  point** reads the products of the chunk at that same point of the surface, and a **marker** is placed there.
* The tools that work on the plan - section trace, crop, area measure, DEM editing, photos of an area, the
  region, the colour chart - are refused while an elevation is shown, with a message in the status bar: open the
  orthophoto or the DEM.
* The **stones** found with SAM on an elevation are its own (each elevation has its layer *Pietre*).
* **Projects made before 1.7.0** kept what was drawn on an elevation among the plan's drawings, in the elevation's
  metres, and the stones of every elevation under one name. When such a project is opened, each of those drawings
  that lies outside the plan (its photos, markers, orthophoto and DEM) and inside the extent of exactly one
  elevation moves to that elevation (a spot height gets its point on the surface); one that fits several elevations,
  and everything in a local survey whose plan and elevations share the same numbers, stays where it was. Nothing is
  deleted, and the file changes only when the project is saved.
* **Vista > Disegni dei prospetti nella vista 3D** (on by default) shows the drawings of every elevation on its plane
  in the 3D view, in light blue (to look at: they are edited on the elevation). They are never drawn on the plan.
* **Disegni da un altro prospetto...** (right click on an elevation) copies, or moves, the drawings of another
  elevation of the chunk onto this one through their points on the survey: an elevation made again on another
  plane takes the drawings of the old one. One step of *Modifica > Annulla*.
* **Removing** an elevation (*Rimuovi*) removes its drawings with it; *Modifica > Annulla* brings both back. An
  elevation built again (*Ricostruisci*) keeps its drawings; scaling, orienting or changing the reference of the
  chunk moves the elevation and its drawings together.
* **Export** (right click on the elevation) writes, beside orthophoto, relief, plane and profile, its drawings:
  `<name>_disegni.dxf` in the metres of the elevation (layers US, USM, QUOTE, PIETRE, PUNTI and PROFILO for a
  section), `<name>_disegni.svg` at scale over the orthophoto, `<name>_disegni.png`, and two GeoPackages:
  `<name>_disegni.gpkg`, the elevation **unfolded** - the drawings in (u, v), no reference system, with the table
  `frame` (the plane) and a column `geom_world` -, which QGIS and RustGIS load over `<name>_ortofoto.tif` like a plan
  of the façade; and `<name>_disegni_mondo.gpkg`, the drawings **in 3D on the survey** (PolygonZ, PointZ,
  LineStringZ in the reference system of the chunk), which QGIS 3D and RustGIS place where they are; and
  `<name>_disegni_3d.dxf`, the same drawings as 3D polylines and points in the coordinates of the survey.
* **QGIS > Apri il prospetto in QGIS** (with an elevation shown) opens a QGIS project of the elevation unfolded:
  its orthophoto and its drawings, in its metres, one layer per kind, no reference system. What is drawn, moved,
  changed or deleted there in those layers comes back with **QGIS > Rileggi il prospetto da QGIS** (save the layers
  in QGIS first), as one step of *Modifica > Annulla*; what was changed here meanwhile and not in QGIS stays. Opening
  the elevation in QGIS again reads those edits first, so they are never overwritten. This is a read on request, not
  a live link.
* **Salva in PyArchInit** with an elevation shown writes the US forms of its units (created or updated, the fields
  only: a drawing on an elevation has no geometry in plan, and the message says so), the spot heights in
  `pyarchinit_quote` at their position in plan, and registers its drawings (DXF and SVG) as media of the site,
  "Prospetto" or "Sezione" in `documentazione_table`, linked to those US: always the same media, their files and
  thumbnails written again at every save and the US added since linked to them.
* The **live link** with QGIS or RustGIS carries, beside the drawings of the plan, those of every elevation with
  drawings in 3D on the survey (tables `prospetto_<id>_unita`, `_quote`, `_punti`, `_pietre`, `_profilo`; in RustGIS
  in the group "<chunk> - prospetti"), one-way: what is edited there in those layers does not come back. An elevation
  made after the QGIS project was built is not in it until the project is built again (*QGIS > Open in QGIS*). The
  **QField** package carries the plan only.
* The drawings of the plan stay loaded whatever is shown: the features that work on the plan (proxies, volumes,
  classes, IFC, US proposal, PyArchInit, timeline, report) always use the plan's drawings.

### Patches on elevations

The *Patch* tool works on an elevation or a section too, as on the orthophoto (see
[Orthophoto patches](#orthophoto-patches)): the area is drawn on the elevation, in its metres (u, v), and the
window offers the photos that frame it there, best first. What differs: the surface is the relief of the elevation,
so there is no *On the ground around the area* and no texture of the model; a patch belongs to its elevation
(kept on its entry, listed in the layer *Orthophoto patches* while it is shown) and never touches the plan or
another elevation. *Apply* redraws only the cells of the patch; *Delete* on the patch feature takes it away and the
cells come back; *Edit > Undo* covers both. Typical cases: a photo with the wall washed out by the sun, excluded on a band;
one good photo assigned where the mesh is off and the best photo of the cells is the wrong one.
The patches stay with that elevation: a new elevation built on the same wall starts without them (unlike the
orthomosaic, whose later builds apply its patches again).
From the command line: `ppg patch scavo.ppg --elevation "South wall" --suggest --bbox ...`.

## Editing the DEM

*Edit DEM* in *Tools > Drawing* (drag a box or click a polygon), or *Edit the DEM in this area*
in the menu of a selected polygon: the heights inside the area come again from the ground just outside it - the plane that fits
it, a linear interpolation, IDW or a constant height - and the selected lines can be breaklines (the edge of a
wall or of a step keeps its heights). Trees, tents, vehicles, spoil heaps or holes of the reconstruction leave
contour lines and volumes; the DEM as it was stays among the versions (compare it, make it active again).

## Voids of the DEM

*Tools > DEM and terrain > Interpolate the voids of the DEM...* (or the two *Interpolate the voids* fields of *Build
DEM*): the holes
without heights enclosed by heights - a puddle, a shadow, a gap of the reconstruction - get heights from their
edges, the smooth surface that joins the edge (harmonic interpolation: a plane stays a plane, no height goes above
or below those of the edge). Only holes up to the chosen **width** (m, the widest part) and **area** (m2) are
filled; larger voids, the empty ground around the survey and the bays open to it stay empty: nothing is
extrapolated outside the data. The DEM is read and written window by window, so a large DEM stays within memory.

The interpolated cells stay marked in a mask kept with the DEM (`dem_interpolated_<id>.tif` in the chunk folder,
1 = filled between points when the DEM was built, 2 = void filled): the height under the cursor and of a measuring
point says *(interpolated)* (measuring points get the field `z_interp`), a spot height read there says so in the
status bar, *Export DEM* writes `<name>_interpolata.tif` beside the DEM and the report gives the share of
interpolated heights. *Edit > Undo* and the versions bring back the DEM as it was, with its own mask. This is not
the hole filling of the model (*Height field* with holes closed, `ppg process --fill-holes`) nor the small holes of
the orthophoto. Command line: `ppg dem-fill-voids scavo.ppg --max-width 1`, `ppg dem scavo.ppg --fill-voids 1`.

## DEM coregistration

*Tools > DEM and terrain > Coregister DEM...*: the DEM of the active chunk is moved onto a reference - the DEM of
another chunk or a
kept version of any DEM - where the ground did not change: horizontal shift (Nuth and Kääb), vertical shift and,
if ticked, tilt.

* The cells that changed (the excavation, spoil heaps) are found and left out by themselves; with polygons
  selected the window can also leave them out (*Leave them out*: the areas dug) or use only the ground inside them
  (*Only inside*).
* The two DEMs may be metres apart, like two surveys georeferenced with different GPS: the slopes of the two are
  first compared at every shift to find roughly where the second one lies, then the fit refines it; the shift
  found this way is kept only if much more of the sloped ground agrees there.
* It runs in the background; the log gives dx, dy, dz in cm, the tilt and the NMAD on the stable ground before
  and after. The moved DEM becomes the active one, and the DEM as it was stays among the versions (*Difference
  with the active DEM* shows what moved).

!!! warning "When it cannot work"
    On ground that repeats itself (ploughing, rows of vines) or is the same along one direction (a long ditch,
    furrows) many shifts match and the search above is not used. Where the vegetation changed between the
    surveys, coregister DTMs (the DEM window with only *Ground* ticked). On flat ground, or where the slopes all
    face one way, the horizontal shift cannot be measured: the log says so and the vertical shift takes it in.
    When the DEMs are not the same ground, the log says that the shift did not settle and the closest state is
    kept - usually the DEM as it is.

The [excavation phases](archaeology.md#excavation-phases) coregister their DEMs this way before computing the
volumes.

## Orthophoto patches

The orthophoto takes every cell from the best photo; a patch chooses the photo by hand in an area (a tree crown
over a wall, a person in the trench, a shadow).

1. *Patch* in the tool rail (group *SAM and patches*) (or *Tools > Orthophoto > Orthophoto patch*): drag a box or click the
   vertices of a polygon and
   double click; or select a polygon (a unit) and choose *Assign images to this area* from its menu.
2. The window shows the area now and, for the photo chosen in the list, the area as it would come out. The list
   has the photos that frame the area, best first (framed share x closeness, verticality and centrality), with
   the share framed, the angle from the vertical, the ground pixel, the share of the area the orthophoto takes
   from it now, and in the tooltip how much of it the model hides (tree crowns, walls).
3. Choose one or more photos (++shift++ / ++ctrl++), *Use only* or *Exclude*, *On the DEM* (a true orthophoto)
   or *On the ground around the area* (heights along the polygon interpolated inside: trees, vehicles and people
   come out as in the photo, and holes of the DEM are filled), and optionally the texture of the model in the
   area.
4. *Apply* saves the patch and redraws only its cells, then the overviews of that window; the view stays where it
   was.

The patches are a layer, *Orthophoto patches*: select one and press ++delete++ (or *Delete selected*) and the
orthophoto is redrawn there without it. A later build of the orthophoto applies every patch again; *Update with the
patches* applies the ones not applied yet (after an interrupted update). An orthophoto of
another program (exported by Metashape) is copied into the chunk folder at the first patch, and its pixels come
back where a patch is removed.

**Texture patches**: in the 3D view, the lasso on the model offers *Correct the texture of these faces (assign the
images)*: the photos that see those faces, each with the part of the photo where they are; every face takes the
best of the chosen photos that sees it.

## Batch processing

![The Batch processing window](../img/gui/dialog-batch.png)

*Workflow > Batch processing...*: a list of steps - alignment, products, exports, the precision and the field
check - each on all chunks or on the chosen ones, with its parameters (*Add* by group, *Edit* or double click,
*Up* / *Down*, *Load* / *Save* as JSON), the attempts for a step that fails and what to do then.

The *3D model* step has the same **Close holes up to** (metres, 0 = none) as [*Build model*](#model): it closes the
holes of the *height field* only, and the log says how many holes were closed and how many square metres in plan
are interpolated, not measured. A batch file saved before this field existed is read with 0: nothing is closed.

The project is saved after every step; if the batch stops (power cut, crash, *Cancel*) the next time it offers to
go on from where it stopped. Failed steps are listed in the log.

## Network nodes

![The Network nodes window](../img/gui/dialog-nodes.png)

*Tools > Automation > Network nodes...*: other computers working on this project from the shared project folder.

* The window gives the folder to pass to `ppg node` on each of them, and lists the nodes present with their cores
  and GPUs.
* The switch hands them the key points, the PatchMatch depth maps, the tiles of the orthophoto and the cells of the
  texture; the alignment stays on this computer. It is remembered and applied to the running program as
  `PPG_NODES`.
* `ppg remote` works with a machine over SSH. Details in the [API](../api.md#other-computers), *Other computers*.
