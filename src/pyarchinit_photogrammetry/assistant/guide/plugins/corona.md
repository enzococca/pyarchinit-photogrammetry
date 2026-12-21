# CORONA

The *CORONA* plugin makes historical orthophotos and DEMs from the declassified CORONA stereo photographs (KH-4,
KH-4A and KH-4B, 1962-1972), site by site. It shows the ground as it was before modern ploughing, building, dams and
looting. The work is done by [NASA Ames Stereo Pipeline](https://github.com/NeoGeographyToolkit/StereoPipeline)
(ASP), a separate open-source program that the plugin downloads once.

The historical DEM is aligned to a modern one, and its accuracy is measured against it. Every product carries the
figure measured for it, never a better one.

This page describes version 0.1.0 of the plugin, which needs pyarchinit-photogrammetry 2.2.0 or later (the register
of the layers). Its README and source code are in the
[plugin repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/corona).

## In short

1. Download a forward and an aft scan of the same pass from [USGS Earth Explorer](https://earthexplorer.usgs.gov)
   (*Declassified Data > Declass 1*), as NITF files.
2. Open a project with a chunk in a projected system (a UTM zone). An empty chunk is enough.
3. Open the *CORONA* pane (*Plugin > CORONA: historical orthophotos and DEMs*). Install Ames Stereo Pipeline if
   the pane offers it.
4. Add the two scans. The plugin finds the pair.
5. Give the box of the site: its centre in longitude and latitude and its sides (8 km by default), or draw it on the
   map.
6. Keep Copernicus GLO-30 as the reference, or choose the chunk's DEM or a file.
7. Click *Process*. About 50 minutes for an 8 km box; the products open on the view and go into the register of the
   layers.

## The steps of the pane { #steps }

Each step of the pane shows its state: a dot while it is to do, a tick when done, an exclamation mark for a problem.

### 1. Ames Stereo Pipeline { #asp }

ASP is licensed Apache-2.0 and is never bundled with the plugin. *Download and install* fetches the official
release for the computer (macOS arm64 and x86_64, Linux x86_64 and aarch64, about 370-700 MB) and checks its
SHA-256. ASP does not work in a path with spaces or symbols. When the plugin's folder has them in its path (as on macOS,
under *Application Support*), ASP goes into `~/.ppg-corona/asp` and the plugin says so.

To use a copy of your own, set the environment variable `PPG_ASP` to its folder, or put `parallel_stereo` on the
PATH. The status line names the version; its tooltip names the folder.

ASP has no Windows build. On Windows, run the program under WSL or on Linux.

### 2. Scans and pair { #scans }

Earth Explorer delivers each frame as a NITF file named after its entity, for example `DS1117-9999DF501` (made up): mission
1117, pass 9999, forward camera (`DF`; `DA` is the aft camera), frame 501. The mission gives the system: KH-4
(missions 9031-9062), KH-4A (1001-1052) or KH-4B (1101-1117).

The corners of the frame come, in this order, from the NITF header (IGEOLO), from the GCP of a GeoTIFF, or from the
metadata file of Earth Explorer saved beside the scan with the same name and `.txt`. That file also gives the date
of the photographs. Without it, give the date in the pane (step 5). A scan cut in pieces (`_a`, `_b` ...) is refused:
the camera model needs the whole frame.

The plugin pairs a forward frame with the aft frame of the same pass that overlaps it most on the ground. The list
shows the overlap. A pair needs an overlap of at least half of the smaller frame.

### 3. Box of the site { #area }

The plugin processes a box of a few km around the site, not the whole strip: a CORONA frame covers about 17 x 230 km
and the camera model holds well only locally. Give the centre in longitude and latitude and the two sides in km (1
to 30 km), or click *Draw on the map* on a chunk in a projected system.

The products are made in the chunk's system when it is projected in metres, otherwise in the UTM zone of the site. A vertical system of the chunk is left out: the heights are always EGM2008.
The box is snapped to a 10 m grid. The pane warns when the box goes outside the common part of the frames, when it is
within 2 km of their edges, or when it is larger than 12 km.

### 4. Reference DEM { #reference }

The reference aligns the historical DEM and measures it.

* **Copernicus GLO-30**: the 30 m DEM of the European Space Agency, downloaded tile by tile from its public bucket
  on AWS and kept in the plugin's cache. Its heights are on the EGM2008 geoid.
* **The chunk's DEM**, when it has one.
* **A file**: a GeoTIFF in any reference system, with heights in metres or feet on EGM2008, EGM96 or the ellipsoid.

The plugin converts the reference to ellipsoidal heights for the processing and the products back to EGM2008.

### 5. Processing { #process }

The processing runs in the background, with its progress bar, and can be stopped. A run stopped or failed stays in
the list of the products as not finished: select it and click *Resume* to go on from the step it had reached
(`ppg plugin corona run PROJECT.ppg --resume RUN`).

1. The scans are copied, the aft one turned by 180 degrees, and reduced to 1/16 for the first steps.
2. The panoramic cameras (ASP's *optical bar* model) are made from the corners. The defaults are the CORONA ones:
   focal length 609.6 mm, scan pitch 7 microns.
3. Bundle adjustment of the pair at 1/16, then a DEM of the whole strip aligned to the reference.
4. The focal length and the motion of the film are solved, the heights held to the reference.
5. The box at full resolution, in two passes: at 4 m with a margin of 2 km, then the cameras aligned on it, and the
   final pass at 2 m.
6. The correction of the film distortion (below), the hold-out check and the products.

The option *Correct the film distortion* adds CSM linescan cameras and ASP's `jitter_solve` with control points made
from the reference DEM. It is on by default; with its check it takes about 35 minutes more on an 8 km box. The
corrected DEMs and orthophoto are delivered only when they improve the halves of the box left out of the control
([Accuracy](#accuracy)); otherwise the panoramic model is delivered and both figures go into the note. On the trial
pair it did not improve them, and the panoramic model was delivered. Without the option (`--no-distortion`) an 8 km
box takes about 15 minutes.

Each tool writes a log in the run's `logs` folder, beginning with its command. The work files take about 11 GB for an
8 km box.

### 6. Products { #products }

The products go into `<chunk folder>/corona/<run>/products/`, with heights in metres above the EGM2008 geoid:

| File | What it is |
|---|---|
| `corona_ortho.tif` | the orthophoto, 2 m |
| `corona_dem5.tif` | the DEM, 5 m |
| `corona_dem10.tif` | the DEM, 10 m |
| `corona_diff.tif` | CORONA minus the reference, with a diverging legend from -10 to +10 m |
| `README.txt` | the note, the figures and the credits |

Each product goes into the register of the layers (`corona:<run>_<kind>`) with its legend, its date and its note. The
run is an item of the project's tree, with its products. *Remove the work files* frees the space once the products are
made; the products and the logs stay.

## Accuracy { #accuracy }

Two figures are measured for every run, on stable ground (slope under 5 degrees):

* the **NMAD in the box**: the spread of the difference from the reference, after the alignment on the box itself;
* the **check on the halves**, for the model delivered: the reference of one half of the box is taken out, the box is
  aligned (and the film distortion corrected) with the other half, and the DEM is measured on the half taken out.
  This is done four ways (west to east, east to west, south to north, north to south); the worst NMAD and the worst
  bias are given.

The check does the alignment of the box, the control points and `jitter_solve` again without the measured half. It
does not do again the orientation of the whole strip at 1/16 (its alignment, the focal length and the film motion):
that used the reference of the whole strip, both halves included. On ground really never seen the figures can be
somewhat worse.

On the trial pair (KH-4B, a box of 8.5 x 9 km on gently rolling ground):

| | Bias | NMAD |
|---|---|---|
| before the alignment | about 50 m | about 11 m |
| panoramic model (delivered), in the box | 0.2 m | 2.6 m |
| panoramic model, on the halves left out | up to 5.3 m | 3.1-3.5 m |
| film distortion corrected, on the halves left out | up to 4.7 m | 2.9-5.7 m |
| film distortion corrected, in the box it was fitted to | 0.1 m | 2.2 m |
| far from the box (beyond a few km) | | 15 m and more |

The figures hold only near the box. The differences from a modern DEM include the errors of the reference
(Copernicus GLO-30 is a surface model, with buildings and trees) and real change since the 1960s: they are what an
archaeologist reads for levelled mounds and filled ditches, but they must be read with these errors in mind. On rough
ground, in deep shadow or with few features, expect worse figures.

The CORONA panoramic camera has no public calibration. ASP's optical bar model was developed for KH-9 and is
documented for KH-4B too; here the film motion and the focal length are solved from the photographs. For KH-4B the
method is experimental. KH-4 and KH-4A have the same optics and coarser ground resolution (about 7.6 m and 2.7 m
against 1.8 m), so their DEMs are coarser too.

## From the command line { #cli }

```
ppg plugin corona status
ppg plugin corona install
ppg plugin corona scans FOLDER
ppg plugin corona run PROJECT.ppg --forward FWD.ntf --aft AFT.ntf --centre LON LAT --size 8
ppg plugin corona run PROJECT.ppg --forward FWD.ntf --aft AFT.ntf --box XMIN YMIN XMAX YMAX --crs EPSG:32633
ppg plugin corona list PROJECT.ppg
ppg plugin corona clean PROJECT.ppg RUN
ppg plugin corona remove PROJECT.ppg RUN
```

`run` also takes `--reference DEM.tif --datum egm2008|egm96|ellipsoid`, `--no-distortion`, `--date YYYY-MM-DD`, `--work
FOLDER` (the work files on another disk), `--chunk LABEL` and `--resume RUN`. It prints the products and the figures
as JSON.

## Credits { #credits }

* Ames Stereo Pipeline: Beyer, R. A., Alexandrov, O., and McMichael, S. (2018). The Ames Stereo Pipeline: NASA's
  open source software for deriving and processing terrain data. *Earth and Space Science*, 5, 537-548,
  doi:10.1029/2018EA000409. Apache-2.0.
* Copernicus DEM GLO-30: produced using Copernicus WorldDEM-30 (c) DLR e.V. 2010-2014 and (c) Airbus Defence and Space
  GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
* CORONA imagery: courtesy of the U.S. Geological Survey.
