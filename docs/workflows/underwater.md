# A wreck under water, from the photos to the drawings

Photos or video of a wreck on the sea bed: the *Underwater* plugin picks the usable photos, restores their
colours and levels and scales the survey with the depth log; the program aligns it and builds the model; the
*Shipwreck* plugin makes the technical drawing of the hull and the catalogue of its timbers; the *Mesh
(MeshLab)* plugin lightens the model for a viewer or a presentation.

**Video** - *From the dive to the hull drawing* (1:00)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-05-underwater.jpg" src="https://ppg-video.pyarchinit.com/cross-05-underwater.mp4" width="100%"></video>

<small>Photos: Sea-thru D3 data set by D. Akkaynak and T. Treibitz, licence [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).</small>

## What you get

* the photos scored, the blurred and hazy ones left out, sharp frames taken from videos or ROV sequences;
* colours restored by the range of every pixel, a survey levelled in metres with heights below the surface;
* dense cloud, DEM, orthophoto and textured model of the wreck;
* body plan, half-breadth plan, profile and plan of the hull in SVG, PDF, PNG and DXF; the timber catalogue with
  its measures, in CSV, Excel, GeoPackage, and 3D timbers in OBJ, GLB or IFC;
* a lighter version of the model, with its texture.

## What you need

* The plugins **Underwater**, **Shipwreck** and **Mesh (MeshLab)** ([Installing a plugin](../plugins/guides.md#install)).
* The photos, or the videos and image sequences of a diver or an ROV; the depth log of the ROV or of a dive
  computer, for levelling and scale; scale bars on the site when the depth changes little.
* For the drawings: a **model in metres** - the depth log, scale bars, or references give them
  ([What you need](../plugins/shipwreck.md#what-you-need)).

## Steps

### 1. Photos and frames

*Plugins > Underwater > Underwater pane*. Bring in the photos with *Workflow > Photos and chunks > Add photos...*, or
the frames
with *Frames from a video...* and *Frames from an image sequence...* ([Photos and frames](../plugins/underwater.md#photos)).
*Score the photos*, look at those flagged, *Exclude the flagged* ([Score the photos](../plugins/underwater.md#1-score-the-photos)).

### 2. Colours good enough to align

When the photos are too blue or too dark to align: *Method* *Quick correction* with *CLAHE*, *Correct the
photos* and *Use the corrected photos*, before the alignment
([A first look at the colours](../plugins/underwater.md#2-a-first-look-at-the-colours)).

### 3. Align

*Workflow > Align photos...*. For a sequence, turning off the *Generic preselection* (all the pairs) helps on sand
and on surfaces with little texture ([Align the photos](../plugins/underwater.md#3-align-the-photos)).

### 4. Depth, levelling and scale

In the box *3. Depth instead of GPS*: the *Water*, *Import the log...*, *Estimate the offset* when the clocks
differ, then *Level and scale*: the chunk becomes level, in metres, with Z = -depth
([The depth log, the time offset, the levelling](../plugins/underwater.md#4-the-depth-log-the-time-offset-the-levelling)).

### 5. Restore the colours

*Workflow > Build dense cloud...* with **Engine: PatchMatch multi-view** and **Depth maps only** ticked
([Depth maps for the restoration](../plugins/underwater.md#5-depth-maps-for-the-restoration)). Then *Method*
*Physics-based restoration*, *Correct the photos* and *Use the corrected photos*
([Restore the colours](../plugins/underwater.md#6-restore-the-colours)).

### 6. The products

*Build dense cloud...*, *Build model...*, *Build texture...*, *Build DEM...*, *Build orthophoto...* as for any
survey: they use the restored photos, in metres ([The products](../plugins/underwater.md#7-the-products)).

### 7. The drawing of the hull

In the *Shipwreck* pane ([In short](../plugins/shipwreck.md#in-short)):

1. **Ship frame**: *Trace the keel...* from one end to the other, then say which end is the bow
   ([The ship frame](../plugins/shipwreck.md#the-ship-frame));
2. **Stations**, regular or from a table, and **Sections** at them
   ([Stations and sections](../plugins/shipwreck.md#stations-and-sections));
3. **Water** only when part of the hull was photographed through the surface of the water; leave it off for a
   wreck photographed under water, and never correct the refraction twice
   ([Water](../plugins/shipwreck.md#water));
4. **Drawings**: *Make...* writes body plan, half-breadth plan, profile and plan
   ([The drawings](../plugins/shipwreck.md#the-drawings));
5. **Timbers**: drawn on the raster view or imported from a table, measured on the model; *Export...* to CSV,
   XLSX or GeoPackage ([The timbers](../plugins/shipwreck.md#the-timbers)); the 3D timbers to OBJ, GLB or IFC4
   ([Export 3D](../plugins/shipwreck.md#export-3d)).

### 8. A lighter model

When the drawings are done, *Plugins > Mesh (MeshLab) > Mesh (MeshLab) pane*, *Measure*, then *Decimate...* to
a number of faces: the texture is kept and the result is a new version of the model
([Decimate](../plugins/mesh-tools.md#decimate)). Export it with *File > Export > Model (OBJ/PLY/GLB)...*, and
make the full model active again for further measures ([Versions](../plugins/mesh-tools.md#versions)).

## At the end

* the *Underwater* node under the chunk: corrected photos in use, flagged photos, depths, levelling;
* the products of the chunk, from the restored photos;
* `<chunk data>/shipwreck/drawings` with the sheets, the timber catalogue and its exports;
* the decimated model among the versions of the model.

## Pitfalls and time

* **Little change of depth says little about the scale**: with a flat site, a scale bar and *Scale: from the
  scale bars* do better ([Level and scale](../plugins/underwater.md#level-and-scale)).
* **The restoration needs the depth maps**: where they do not reach, colours are only plausible; the plugin warns
  when they cover less than 40 % of the photos.
* **Make the drawings on the full model**: heights of the timbers are good to about one edge of the mesh, so a
  decimated model gives coarser ones.
* **A long hull** at fine resolution needs several GB of memory for the 3D timbers; build the relief at 1 cm for
  the 3D exports ([Export 3D](../plugins/shipwreck.md#export-3d)).
* **Shipwreck measures, it does not reconstruct**: what is missing stays missing, and the reconstruction tools
  are stated as hypotheses ([What it does not do](../plugins/shipwreck.md#what-it-does-not-do)).
