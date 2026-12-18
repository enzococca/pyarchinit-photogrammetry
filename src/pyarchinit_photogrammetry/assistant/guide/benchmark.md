# Benchmark

pyarchinit-photogrammetry (ppg in the tables), Agisoft Metashape Pro and ODM (the engine of WebODM) on
the same photos of a tell, on the same computer, with the same resolutions: the time of every step and
the quality of the results.

## How

* **Computer**: Apple M4 Pro (8 performance and 4 efficiency cores), 24 GB, macOS 27.
  **pyarchinit-photogrammetry uses the GPU (through wgpu, on Metal here) as well as the CPU, like
  Metashape (Metal); ODM uses the CPU only**, in Docker (a Linux virtual machine with 11 cores and
  16 GB; 8 GB in its first run).
* **Versions**: pyarchinit-photogrammetry 2.3.5, run in December 2026. Version 1.1, of October 2026, used
  the CPU only: it stays in the tables as the earlier column, to show the progress. The Metashape runs
  are those of October 2026, with version 2.1.3. ODM 3.6.2 was run in October and again in December.
  Two changes made after 2.3.5 (*since 2.4.0*) were measured in December 2026 and have sections of their
  own: the ground covered on Tell Sultan and the control points on Tell Tuqan. The tables of the times
  are still those of 2.3.5.
* **Data**: Tell Sultan (Syria), a DJI drone with an FC8482 camera (4032 × 2268 pixels):
  the 57 photos of the [tutorial](tutorials/tell.md) (about 110 m above the ground, 3.6 cm per pixel)
  and the whole survey of 425 photos (nadir flights at about 40, 65 and 110 m, and oblique photos).
* **Settings**: features found on the photos at half size (Metashape *Medium* accuracy, ppg *High*,
  ODM `--feature-quality high`), depth maps at a quarter (Metashape *Medium*, ppg *Medium*, ODM
  `--pc-quality medium`), moderate filtering, DEM from the dense cloud, orthophoto on the DEM, mosaic
  blending; ODM's DEM and orthophoto at the resolutions Metashape chose. Georeferencing by the GPS of
  the drone: no ground control on Tell Sultan.
* **Quality**: the products of each program are brought onto those of Metashape - a shift found by
  phase correlation of the hillshades, then refined together with an offset, a tilt and a height scale
  by least squares surface matching: each program places a survey known only from the drone GPS a
  little differently - and compared: NMAD and 95th percentile of the height differences, the ground
  covered, the sharpness of the orthophotos where all of them cover it. The reprojection error is the
  RMS over all the observations of the tie points, in pixels of the photos.

The scripts are in the repository (`benchmark/`): run them on your data and computer.

!!! note "GPU and CPU"
    On this Mac, pyarchinit-photogrammetry and Metashape run their heaviest steps - the matching of the
    photos and the depth maps - on the GPU, besides the CPU; ODM runs everything on the CPU, in a virtual
    machine. The times compare the programs as they run on this computer, not the algorithms on the same
    hardware. The first GPU parts of pyarchinit-photogrammetry came with version 1.2: see *With the GPU*
    below.

## 57 photos (the tutorial)

Times in seconds:

| Step | ppg 2.3.5 (GPU + CPU) | ppg 1.1 (CPU) | Metashape Pro 2.1.3 (GPU + CPU) | ODM 3.6.2 (CPU) |
|---|---:|---:|---:|---:|
| Alignment | 36 | 190 | 18 | 119 |
| Depth maps and dense cloud | 44 | 158 | 79 | 170 |
| Mesh | 48 | 32 | 32 | 51 ¹ |
| Texture | 7 ² | 8 ² | 19 | 54 |
| DEM | 5 | 8 | 4 | 3 |
| Orthophoto | 21 | 20 | 26 | 7 |
| **Total** | **161** | **416** | **179** | **418** ³ |

Results:

| | ppg 2.3.5 | ppg 1.1 | Metashape | ODM ⁴ |
|---|---:|---:|---:|---:|
| Photos aligned | 57 / 57 | 57 / 57 | 57 / 57 | 57 / 57 |
| Tie points | 243,000 | 316,000 | 65,000 | 55,000 |
| Reprojection error (RMS) | 0.88 px | 0.97 px | 1.05 px | - |
| Dense cloud | 3.7 M points | 3.1 M | 4.2 M | 6.1 M |
| DEM | 17 cm | 19 cm | 15 cm | 15 cm |
| DEM against Metashape's: NMAD / 95th percentile | 12.8 / 48 cm | 14.4 / 52 cm | - | 14.2 / 75 cm, then 21.4 / 116 cm |
| Ground covered by the DEM ⁵ | 94 % | 95 % | 100 % | 93 % |
| Orthophoto | 3.6 cm | 3.6 cm | 3.8 cm | 3.8 cm |
| Orthophoto sharpness ⁶ | 60.1 | 58.3 | 51.7 | 32.4 |
| Ground covered by the orthophoto ⁷ | 73 % | 64 % | 93 % | 83 % |

¹ the 2.5D mesh ran out of memory once and was made again with fewer processes.
² without the colour correction of the photos, as Metashape without its colour calibration.
³ first run, in October, with the georeferencing and the report; the second run, in December with the
same settings, took 443 s.
⁴ two runs with the same settings: the height differences are given for both, first and second; the
ground covered and the sharpness are those of the second run.
⁵ cells of the common grid with a height, Metashape's DEM = 100 %.
⁶ variance of the Laplacian of the grey image at 2 cm, median of the tiles covered by all of them.
⁷ share of tiles of the common footprint; ODM fills to the edges of the flight.

The shares covered and the sharpness are measured on the ground common to the products compared, so
Metashape's own values change a little from one comparison to another. The columns of Metashape and ODM
come from the comparison with ppg 2.3.5. In the one with ppg 1.1 Metashape's orthophoto had a sharpness
of 52.8 and covered 79 % of the ground, and the first run of ODM had 99 % of the ground in the DEM,
a sharpness of 35.0 and 90 % of the ground in the orthophoto. In the same way Metashape's sharpness was 347
on the 425 photos and 780 on Tell Tuqan when it was compared with ppg 1.1.

![Hillshades of the three DEMs, 57 photos: Metashape, ppg 2.3.5, second run of ODM](img/benchmark/sultan57-hillshades.png)

Notes:

* The whole chain takes 161 s with ppg and 179 s with Metashape. Metashape is faster in the alignment
  (18 s against 36 s) and in the mesh, ppg in the depth maps with the dense cloud, in the texture and in the orthophoto.
* ppg built its mesh from the whole dense cloud, 3.7 M points. The first attempt of the Poisson surface failed
  and the program repeated it: the 48 s include both. The same happened on the 425 photos and on Tell Tuqan.
* With 2.3.5 Metashape covers more of the ground: 93 % against 73 % in the orthophoto, 100 % against 94 % in
  the DEM. Since 2.4.0 ppg covers as much (*Since 2.4.0: the ground of two photos*, below).
* ODM's second run gave a worse DEM than the first with the same settings: 21.4 cm (NMAD) and 1.16 m
  (95th percentile) against 14.2 cm and 75 cm. Its result changes from run to run, so one run is not
  enough to judge it.
* ppg computes the depth maps of a survey from the air with PatchMatch in its native core: no
  contour-like terraces and stripes, which two-view stereo drew on this tell.
* ODM's orthophoto is the softest: it is draped on a 2.5D mesh simplified to 400,000 faces; its DSM
  fills the gaps with straight-sided patches (visible in the north).
* The line across the north-west of ppg's hillshade is the edge of the ground seen by three or more
  photos; beyond it two photos see the ground. The dense cloud of ppg keeps the points seen by at least
  three photos. In version 1.1 the surface beyond the line was about 20 cm higher; this was not measured
  again. The hillshades also show a rough patch west of the tell in ppg's DEM, and one north of it in
  Metashape's. Since 2.4.0 the ground beyond the line enters the cloud of a survey from the air (below).
* A block flown at one height and placed by the GPS of the drone alone does not fix the scale of its own
  heights. This was measured with version 1.1: against Metashape's DEM of the whole survey (425 photos,
  three heights), the heights of the 57-photo surveys of *both* programs were stretched by about 3 %
  (a height scale of 0.97 brought them back, with a residual dome of 23 cm NMAD for Metashape and 34 cm
  for ppg). The comparison above, between the products of the same 57 photos, does not see it.
* ppg's orthophoto is the sharpest: for every spot it takes the photo that sees it at the highest
  resolution.

### Since 2.4.0: the ground of two photos

Two changes for a survey from the air, one most of whose photos look down (the median of the camera axes
within 30 degrees of the vertical). The ground that only two photos see enters the dense cloud: on the GPU
fusion, pair maps add their points where the cloud of three photos leaves the ground empty, and nowhere
else. The orthophoto paints the ground that photos see up to 75 degrees from the vertical, instead of 70.
An orbit around a structure, photos from the ground and close range keep the depth maps and the 70 degrees
of 2.3.5. On the 57 photos, compared with Metashape as above:

| | ppg 2.3.5 | ppg since 2.4.0 | Metashape |
|---|---:|---:|---:|
| Ground covered by the DEM ⁵ | 94 % | 100 % | 100 % |
| Ground covered by the orthophoto ⁷ | 73 % | 94.0 % | 92.8 % |
| DEM against Metashape's: NMAD / 95th percentile | 12.8 / 48 cm | 12.4 / 51 cm | - |
| Orthophoto sharpness ⁶ | 60.1 | 60.3 | 51.7 |

* The DEM covers as much ground as Metashape's, the orthophoto a little more. The new ground is seen by
  two photos only: its heights are less sure, and the 95th percentile of the differences grows by 3 cm;
  the NMAD does not change.
* Seven oblique photos from the southern edge of the flight see the fields north of the tell 70-75 degrees
  from the vertical: that ground had heights in the DEM but stayed transparent in the orthophoto at the
  limit of 70 degrees, where Metashape paints it.
* The times were not measured again on an idle computer: the tables above are those of 2.3.5.

## 425 photos (the whole survey)

Times in seconds:

| Step | ppg 2.3.5 (GPU + CPU) | ppg 1.1 (CPU) | Metashape Pro 2.1.3 (GPU + CPU) | ODM 3.6.2 (CPU) |
|---|---:|---:|---:|---:|
| Alignment | 362 | 1,775 | 205 | 903 |
| Depth maps and dense cloud | 327 | 1,111 | 872 | ⁸ |
| Mesh | 56 | 216 | 278 | |
| Texture | 30 | 122 | 131 | |
| DEM | 55 | 71 | 16 | |
| Orthophoto | 111 | 112 | 146 | |
| **Total** | **941** (16 min) | **3,407** (57 min) | **1,648** (27 min) | did not finish ⁸ |

⁸ ODM was stopped for lack of memory in both runs, while fusing the depth maps of the 425 photos: in
October with 8 GB, by tiles too; in December with 16 GB, after 45 minutes and at 71 % of the fusion. It
left no dense cloud. The time of the alignment is that of October. ODM was not tried on a computer with
more memory.

Results:

| | ppg 2.3.5 | ppg 1.1 | Metashape |
|---|---:|---:|---:|
| Photos aligned | 425 / 425 | 425 / 425 | 425 / 425 |
| Pairs of photos matched | 6,056 | 6,060 | - |
| Tie points | 1,468,000 | 1,985,000 | 556,000 |
| Reprojection error (RMS) | 1.04 px | 1.22 px | 1.34 px |
| Dense cloud | 28.1 M points | 22.2 M | 15.5 M |
| Mesh | 1.87 M faces | 1.48 M | 1.24 M |
| DEM | 6.2 cm | 7.1 cm | 8.2 cm |
| DEM against Metashape's: NMAD / 95th percentile | 9.3 / 38 cm | 12.0 / 39 cm | - |
| Ground covered by the DEM ⁵ | 95 % | 98 % | 100 % |
| Orthophoto | 2.0 cm | 2.0 cm | 2.0 cm |
| Orthophoto sharpness ⁶ | 616 | 636 | 343 |

![Hillshades of the DEMs, 425 photos: Metashape and ppg 2.3.5](img/benchmark/sultan425-hillshades.png)

Notes:

* ppg takes 16 minutes, Metashape 27. Metashape is still faster in the alignment (205 s against 362 s)
  and in the DEM (16 s against 55 s); after the alignment ppg needs 579 s, Metashape 1,443 s.
* The mesh times are not for the same amount of work: ppg first reduced its dense cloud from 28.1 to 5.2 M
  points, to stay within the memory of the computer, and built the mesh from those. Its 56 s include a first
  Poisson attempt that failed and was repeated.
* ppg's dense cloud keeps the points seen by at least three photos: at the margins of the flights it is
  sparse and the DEM is interpolated there (smoother than Metashape's), while it is far denser where
  dozens of photos overlap (the low flights over the centre). Its DEM covers a little less ground than
  Metashape's, and than that of version 1.1. Since 2.4.0 it covers 99 % (below).
* Once each survey is placed on the other, the two DEMs agree within 9.3 cm (NMAD). A broad difference
  remains: a ring around the centre of the tell up to about 10 cm lower than Metashape, the borders higher. With
  version 1.1 the ring was 15-25 cm lower, and it was traced to a difference of self-calibration: ppg
  refined two radial coefficients with the principal point fixed, Metashape three radial and two
  tangential coefficients and the principal point. Version 2.3.5 refines the principal point and two
  tangential coefficients too, and still two radial ones. The depth maps were not the cause: computed from
  Metashape's alignment, those of version 1.1 agreed with Metashape's tie points within 2 cm per photo.
  Placed by the GPS of the drone alone, neither survey can be called right. The benchmark on Tell Tuqan
  below, with ground control points, measures the absolute accuracy of both programs.

### Since 2.4.0

The same two changes on the 425 photos (75 degrees in the orthophoto), compared
with Metashape as above:

| | ppg 2.3.5 | ppg since 2.4.0 | Metashape |
|---|---:|---:|---:|
| Ground covered by the DEM ⁵ | 95 % | 99 % | 100 % |
| Ground covered by the orthophoto ⁷ | 52 % | 76 % | 49 % |
| DEM against Metashape's: NMAD / 95th percentile | 9.3 / 38 cm | 9.6 / 38 cm | - |

The two comparisons were made on slightly different common footprints, so Metashape's share of the
orthophoto is 49.0 % in the first and 49.4 % in the second. The times were not measured again.

## 997 photos with ground control (Tell Tuqan)

Tell Tuqan (Syria), the flight of the targets: 997 photos of 8064 × 4536 pixels (48 Mpx, DJI FC8482)
and 11 coded targets measured on the ground - 7 control points, 4 check points, 2 cm horizontal and 3 cm
vertical accuracy - with the same marker projections (measured in Metashape by the surveyor) given to
both programs. Settings as above scaled to the 48 Mpx photos: features on the photos at a quarter
(2016 px: Metashape *Low*, ppg *Medium*), depth maps at an eighth (1008 px), moderate filtering, mesh
with a medium face count, texture 4096, DEM from the dense cloud, orthophoto on the DEM. ODM was not
run: this is far more data than the 425 photos, which it could not finish with the memory of this
computer.

Times in seconds:

| Step | ppg 2.3.5 (GPU + CPU) | ppg 1.1 (CPU) | Metashape Pro 2.1.3 (GPU + CPU) |
|---|---:|---:|---:|
| Matching | 603 | 3,391 | 972 |
| Alignment | 555 | 23,110 ⁹ | 455 |
| Optimization on the control points | 1,646 | 2,231 | 25 |
| Depth maps and dense cloud | 600 | 2,884 | 4,218 |
| Mesh | 45 | 244 | 2,579 |
| Texture | 209 | 3,076 | 2,621 |
| DEM | 98 | 166 | 85 |
| Orthophoto | 908 | 10,903 ¹⁰ | 2,401 |
| **Total** | **4,665** (1 h 18 min) | **46,007** (12 h 47 min) | **13,355** (3 h 43 min) |

⁹ with the incremental alignment; version 2.3.5 used the global one, as on the 425 photos.
¹⁰ the disk with the photos was shared with other work during this step.

Results:

| | ppg 2.3.5 | ppg 1.1 | Metashape |
|---|---:|---:|---:|
| Photos aligned | 993 / 997 | 988 / 997 | 995 / 997 |
| Tie points | 3,838,000 | 4,681,000 | 1,244,000 |
| Control points: RMSE (horizontal / vertical) | 4.5 cm (0.4 / 4.5) | 2.7 cm (0.3 / 2.7) | 2.7 cm (2.3 / 1.6) |
| Check points: RMSE (horizontal / vertical) | 30.6 cm (11.6 / 28.4) | 66.3 cm (51.4 / 42.0) | 28.6 cm (13.4 / 25.2) |
| Dense cloud | 41.6 M points | 37.6 M | 78.7 M |
| Mesh | 2.28 M faces | 2.51 M | 4.61 M |
| DEM | 7.3 cm | 5.5 cm | 4.1 cm |
| DEM against Metashape's: NMAD / 95th percentile ¹¹ | 42 cm / 1.13 m | 50 cm / 1.36 m | - |
| Ground covered by the DEM ⁵ | 91 % | 91 % | 100 % |
| Orthophoto | 7.8 mm | 8.0 mm | 5.1 mm |
| Orthophoto sharpness ⁶ | 930 | 915 | 699 |

¹¹ compared as they are, without the registration used on Tell Sultan: both surveys stand on the same
control points. The two figures below are made in the same way.

![Hillshades of the DEMs, 997 photos: Metashape and ppg 2.3.5](img/benchmark/tuqan-hillshades.png)

![Height differences, ppg 2.3.5 minus Metashape, in metres](img/benchmark/tuqan-dem-differences.png)

Notes:

* The flight of the targets is a closed ring around the tell, some 650 m across, flown once with the
  camera on the targets and without RTK (the GPS of the photos is accurate to 5 m horizontally and 10 m
  vertically). What both programs reconstruct is the strip of ground under the ring: the tell in the
  middle is not covered, as the hillshades show.
* On the check points, which the programs do not use, ppg is close to Metashape: 30.6 cm against 28.6 cm.
  Target by target, the errors of ppg are 5, 25, 18 and 53 cm, those of Metashape 5, 44, 22 and 29 cm.
* On the control points ppg is worse: 4.5 cm against 2.7 cm, nearly all vertical. The two largest errors
  are 9.2 and 6.8 cm, against 4.8 and 4.2 cm for Metashape on the same targets. Version 1.1 had 2.7 cm
  here, but 66.3 cm on the check points.
* The two DEMs, compared as they are, still differ by 42 cm (NMAD). The difference is not noise: along most
  of the ring ppg is higher than Metashape on the outer side of the strip and lower on the inner side, and
  in the east it is higher across almost the whole strip. The colours of the map stop at ±30 cm; a
  twentieth of the cells differs by more than 1.13 m. With errors of about 30 cm on the check points of
  both programs, neither DEM can be taken as the true one.
* The ten RTK points measured on the ground fall outside the strip: ppg's DEM has no cell at any of them,
  Metashape's reaches three, two within 0.6 m and one 2 m off in a patch it interpolated across a gap (the
  spikes in its hillshade).
* The mesh times, 45 s for ppg and 2,579 s for Metashape, are not for the same amount of work: ppg first
  reduced its dense cloud from 41.6 to 5.2 M points, to stay within the memory of the computer, and built
  the mesh from those. Its time includes a first Poisson attempt that failed and was repeated.
* ppg takes 1 h 18 min, Metashape 3 h 43 min. With 2.3.5 the optimization on the control points is the longest
  step of ppg, 27 minutes against 25 seconds for Metashape (since 2.4.0, with the engine *Own*, 261 s: below),
  and the alignment too is faster in Metashape. The
  products are not equally fine: with the same settings Metashape made a dense cloud and a mesh with about
  twice the points and faces, and a DEM and an orthophoto with smaller pixels.

### Since 2.4.0: the control points with the engine *Own*

With 2.3.5 the check points were 30.6 cm off and the optimization took 27 minutes. The cause, measured on
that run: the 20.7 million observations of the tie points, each weighed as an independent measurement of
one pixel, outvote the 21 coordinates of the seven control points, and the block bends between them.
COLMAP's path - ten passes with a rising weight of the markers, each stopped at its cap of iterations -
hid this and took the time.

Since 2.4.0 our own adjustment first adjusts the block by the stated weights; if its control points are
then farther from it than correct ones would be (their misfit against the 95 % chi-square bound), it
raises the sigma of the tie points by one factor until they are not. It is hedged: a control point the
others place elsewhere is named (*suspect* or *doubtful*), nothing is loosened with fewer than five
control points, the photos may not move more than three times the residual of the control points, and
when the path ends outside its limits the block of the stated weights is kept (see
[Camera optimisation](api.md#camera-optimisation)). On Tell Tuqan, from the same alignment with the same
marker projections:

| | ppg 2.3.5 | ppg since 2.4.0, engine *Own* | Metashape |
|---|---:|---:|---:|
| Optimization on the control points | 1,646 s | 261 s | 25 s |
| Control points: RMSE (horizontal / vertical) | 4.5 cm (0.4 / 4.5) | 3.1 cm (1.4 / 2.8) | 2.7 cm (2.3 / 1.6) |
| Check points: RMSE (horizontal / vertical) | 30.6 cm (11.6 / 28.4) | 17.9 cm (11.0 / 14.1) | 28.6 cm (13.4 / 25.2) |
| Check points 3 / 8 / 16 / 18 | 5.0 / 52.8 / 24.9 / 18.1 cm | 5.4 / 15.1 / 27.0 / 17.1 cm | 5.5 / 28.7 / 43.8 / 22.2 cm |
| Control points 1 / 2 (the largest errors of 2.3.5) | 9.2 / 6.8 cm | 3.7 / 4.7 cm | 4.8 / 4.2 cm |

* On the check points ppg is now better than Metashape: 17.9 cm against 28.6 cm, above all in height
  (14.1 against 25.2 cm); target 8 goes from 52.8 to 15.1 cm.
* Metashape is still better on the control points, 2.7 cm against 3.1 cm, and still about ten times faster
  in the optimization: 25 s against 261 s.
* The sigma of the tie points was raised twice (×16.9, then ×25.8) and the misfit ended within the bound;
  no control point was suspect or doubtful, and the photos moved 1.01 m of the 1.93 m allowed.
* Only the optimization was run again: the dense cloud, the DEM and the orthophoto of the table above are
  those of 2.3.5.
* `engine="auto"`, the default, is still COLMAP's formulation. The new behaviour is asked for with
  `chunk.optimize_cameras(engine="ppg")`, `ppg optimize project.ppg --engine ppg` or *Engine: Own* in the
  dialog ([Optimising the cameras](gui/processing.md#optimising-the-cameras)). It does not run with the GNSS
  positions of the photos or the rolling shutter in the adjustment, nor with fewer than three control
  points. If a control point is named suspect and is known to be right, `keep_controls=True`
  (`--keep-controls`, *Tieni tutti i punti di controllo*) keeps all of them.
* With only five control points a real deformation at the edge of a block can look like a wrong control
  point: it is then named doubtful and the block of the stated weights is kept, safe but without the gain,
  which `keep_controls` lets the adjustment seek.

## With the GPU (version 1.2)

The measurements of this section are those of version 1.2 and of the work that followed it, kept as
history: the times of version 2.3.5 are in the tables above.

Since version 1.2 pyarchinit-photogrammetry runs two of its heaviest steps on any GPU through wgpu
(Metal on the Mac, Vulkan and DirectX 12 elsewhere) together with the CPU: the matching of the SIFT
descriptors and the PatchMatch depth maps. Measured on the same computer and photos as above (the GPU
of the M4 Pro is the integrated one), the whole matching step - the features, the preselection of the
pairs and the matching itself - in seconds:

| Photos | CPU only (1.1) | GPU + CPU (1.2) |
|---|---:|---:|
| 57 (689 pairs, about 50,000 descriptors per photo) | 104 | 98 |
| 425 (6,065 pairs) | 1,103 | 957 |

On this Mac the integrated GPU takes a quarter of the pairs: its kernel matches a pair of 50,000 × 50,000
descriptors in 318 ms (2 TFLOP/s), COLMAP's matcher on the 12 cores in 131 ms including the geometric
verification, so the two together can be at best 29 % faster than the CPU alone (the matching itself
went from 75 to 67 s on the 57 photos); on a computer with a discrete GPU the ratio turns around. The
depth maps gain more: on the synthetic test scene 26 PatchMatch depth maps take 1.9 s on the GPU
against 12.2 s on the CPU, with the same heights within a tenth of a millimetre.

After 1.2.2 two more steps moved to the GPU, with the same results as COLMAP's
code: the SIFT key points - the photos read and reduced exactly as COLMAP reads them, so the GPU
finds 99 % of the points of COLMAP's extractor with the same descriptors - and the fusion of the
depth maps into the dense cloud, one thread per pixel checked against the maps covisible with it,
with the confidence of every point counted in the same pass. On the 57 photos the key points take
11 s against 19 s on the 12 cores (0.19 s per photo on the GPU, 3.2 s on one core), the fusion
1.8 s against 4.5 s of COLMAP's fusion and the confidence; the fused cloud no longer absorbs the
pixels around a point, so it is as dense as the depth maps (on the synthetic scene 2.7 times the
points, the 90th percentile of the height errors 2.4 mm against 3.0, the DEM 3.5 mm against 5.7).
The runs of version 2.3.5 above, Tell Tuqan included, use all these GPU parts.

## Satellite stereo against lidar (WorldView-3)

The surface models from satellite scenes (*Strumenti > Immagini satellitari*, `ppg satellite ... dsm`)
were checked on public data: the JHU/APL *Multi-View Stereo Benchmark for Satellite Imagery*
(WorldView-3 panchromatic chips of about 0.3 m with their RPCs, airborne lidar of each site; Bosch et
al., AIPR 2016; imagery courtesy of DigitalGlobe), two sites near San Fernando, Argentina: *Explorer*
and *MasterProvisional3*. Five scenes per site, taken within 18 days in June 2015 from directions
11-29 degrees apart (12, 18, 19, 24 and 30 June); the program chose four pairs among them. Grid of
0.3 m (the lidar's), heights on the WGS84 ellipsoid like the lidar's; measured inside the polygon of
each site. Each surface is compared as it comes out and after an alignment made only for the
measure: the horizontal shift (whole lidar cells, within 3 m) and the vertical offset that minimise
the median absolute error, as the benchmark's own tool does. *Completeness* is the share of the
lidar cells with a height within 1 m. Script: `benchmark/satellite_wv3.py`.

| Site | Surface | Median abs. error (m) | NMAD (m) | RMSE (m) | Completeness | Time |
|---|---|---:|---:|---:|---:|---:|
| Explorer | 5 scenes, 4 pairs, RPCs corrected | 0.59 | 0.88 | 3.1 | 60.6 % | 21 s |
| Explorer | best single pair (19 degrees), corrected | 0.59 | 0.88 | 5.8 | 55.2 % | 8 s |
| Explorer | 5 scenes, RPCs as delivered | 2.22 | 3.29 | 5.4 | 12.0 % | 10 s |
| Explorer | best single pair, RPCs as delivered | 2.38 | 3.53 | 12.8 | 18.5 % | 8 s |
| MasterProvisional3 | 5 scenes, 4 pairs, RPCs corrected | 1.03 | 1.53 | 6.3 | 38.3 % | 17 s |
| MasterProvisional3 | best single pair (19 degrees), corrected | 1.05 | 1.56 | 11.1 | 35.1 % | 8 s |
| MasterProvisional3 | 5 scenes, RPCs as delivered | 3.70 | 5.49 | 8.6 | 3.4 % | 8 s |
| MasterProvisional3 | best single pair, RPCs as delivered | 3.15 | 4.67 | 12.8 | 13.5 % | 6 s |

(after the alignment; times on the M4 Pro, with the tie points)

* **The relative correction is what makes it work.** The RPCs of the different acquisitions disagree
  by 1.7-4.8 pixels (the shifts found); without the correction the rows of the two rectified scenes
  do not meet, the matching fails on most of the ground and the pairs give heights metres apart, so
  their fusion keeps half the cells or fewer. With the correction the tie points (5,388 on Explorer,
  4,223 on MasterProvisional3) go from 2.95 / 2.78 to 0.33 / 0.37 pixels RMS.
* **Before the alignment** the corrected surfaces sit 2.1 m (Explorer) and 1.6 m (MasterProvisional3)
  above the lidar and about 1 m aside, the same for both sites: that is the absolute error of the RPCs
  of these five scenes together, which no correction without ground control can see (the lidar heights
  are ellipsoidal: with orthometric heights the offset would be more than ten metres, the geoid undulation there).
* **Several pairs against the best one**: the fusion gains 5 points of completeness on Explorer and 3 on
  MasterProvisional3, and above all the RMSE halves (the outliers of single pairs vanish); the fusion
  also does not need to know which pair is the best one.
* **MasterProvisional3** is mostly trees: the errors are on the foliage, which changes between the
  images and the lidar (the error map shows the open ground close to the lidar, the canopies off). Seven scenes (with 14
  and 19 July) and up to ten pairs raise its completeness to 44.2 % (median 1.13 m).
* **Published numbers** for comparison, from Zhang et al., *Leveraging Vision Reconstruction Pipelines for
  Satellite Imagery* (ICCVW 2019), on three sites of the same data (their site 1, 0.46 km², is about
  the size of Explorer), grid of 0.5 m with the highest point per cell, their own alignment: S2P, the
  winner of the original challenge, 65.6 % completeness and 0.43 m median error on site 1 (average of
  10 pairs chosen because S2P does well on them), 53.9-62.8 % and 0.42-0.44 m on the other two;
  COLMAP's multi-view stereo on all the views 72.5 % / 0.32 m on site 1. Our numbers are of the same
  order, a little behind on Explorer (SGBM instead of MGM, a finer 0.3 m grid, five scenes instead of
  forty); they are not measured on exactly the same grid and polygon, so take the comparison as an
  order of magnitude.

## Measuring on large models and clouds (version 1.10)

How picking and measuring on the 3D view behave on big data, measured with `tools/bench_model_pick.py` (a procedural
terrain, two sines over a 100 x 100 m square, as a triangle grid or as random points with 2 mm of noise, in a chunk
whose transform scales, turns and moves it to UTM coordinates, EPSG:32633). Mac mini M4 Pro, 24 GB, macOS 27, with
other jobs running. Error of a pick: the distance between the target and the point picked at the target's own pixel
(the line of sight through it meets the terrain at the target), 40 random targets.

| Data | Shown | Ready for measuring¹ | Peak memory | Pick | Pick error, median / max | Shown alone² |
| --- | --- | --- | --- | --- | --- | --- |
| model 5 M faces, 4 texture pages | whole, textured (VTK size) | 2.4 s | 2.9 GB | 0.3 ms | 0.04 / 0.17 mm | 27 / 44 mm |
| model 20 M faces | preview 600 000 faces | 9.3 s | 3.4 GB | 0.8 ms | 0.013 / 0.07 mm | 88 / 124 mm |
| model 50 M faces | preview 600 000 faces | 24 s | 5.2 GB | 1.8 ms | 0.010 / 0.06 mm | 78 / 143 mm |
| cloud 20 M points | 3 M points (VTK size) | 8.2 s | 2.9 GB | 39 ms | 1.1 / 3.3 mm | 25 / 74 mm |
| cloud 50 M points | 3 M points | 23 s | 4.9 GB | 42 ms | 0.31 / 0.86 mm | 34 / 60 mm |

¹ the ray caster of the model or the index of the cloud, built in a worker thread when a measure starts; the longest
pause of the interface meanwhile was 0.12-0.21 s (the caster is built in pieces of 500 000 faces: Open3D builds the
search tree of a mesh holding the interpreter lock, about 1 s per 5 million faces in one piece). ² the nearest point
or vertex shown within 8 pixels: what the pick gave on a big model before, while its caster was not ready.

Along the surface, the 84.29 m section from (15, 20) to (80, 70): 84.2902 m on 5 M faces (-0.4 mm), 84.2906 m on
20 M (0.0 mm), 84.2908 m on 50 M (+0.1 mm); before, draped every 20 pixels, -124 mm on a model of 1 M faces. Surface
of the model inside a quadrilateral of 888.47 m²: within 2 parts per million at every size, reading only the faces
around the polygon (3.6 s at 5 M, 15 s at 20 M, 41 s at 50 M, in the background). A click outside the model gives
nothing in 0.1-1.7 ms instead of projecting every vertex shown (0.2-0.6 s for a textured model of 5 M faces).

Through VTK itself (pyvista off screen; the Qt window of the program cannot be driven without a display): the scene
the view shows drawn by VTK, the projection and line of sight of the VTK canvas read from that VTK camera, our pick at
the centre of a pixel against VTK's `vtkCellPicker` on the geometry drawn: 0.001 mm apart on the textured model shown
whole, 0.5-0.6 mm (max 2.3 mm) on the 600 000-face preview, where VTK picks the coarse copy and we the full model. The
depth buffer read back agrees with our pick within 0.02 mm on a cloud (median); on a mesh it is offset by about 1 cm,
the polygon offset VTK applies to surfaces. VTK's hardware pickers (`vtkWorldPointPicker`, `vtkPropPicker`) crash off
screen on this Mac; the program does not use them, its picks are computed from the camera matrices. Shown time of a
cloud of 50 M points: 9.7 s, the whole cloud read in the interface thread to sample it (not changed here).

## What changed in pyarchinit-photogrammetry 1.1

The first tests, in October 2026, changed the program. This list describes version 1.1, and its numbers
are those of that time, not of version 2.3.5:

* alignment of many photos: the pairs that overlap found first on photos reduced to 1024 pixels, the
  20 strongest of each photo matched in full, all the cameras placed at once (global SfM): 57 photos
  472 → 177 s, 425 photos 42 → 27 min, the same cameras within 1 cm (RMS);
* depth maps of surveys from the air with PatchMatch, every plane confirmed by two photos, and a fusion
  that keeps the density of the depth maps: 57 photos 1.1 → 3.1 M points, no contour-like terraces;
* DEM: resolution from the ground the cloud covers; spikes, stray points and the pits of a few wrong
  points removed; the sparse margins interpolated as one surface instead of scattered dots: 425
  photos, 45 → 64 % of the common ground, 95th percentile of the differences 87 → 39 cm;
* optimization on control points that lie metres from the block: the targets are reached in steps
  (continuation) on the strongest tracks, then the whole block is re-triangulated and adjusted; a single
  adjustment from that far diverged (Tell Tuqan: control targets from 2.6 m to 2.7 cm).
