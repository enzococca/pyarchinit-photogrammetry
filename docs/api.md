# Python API

```python
import pyarchinit_photogrammetry as ppg
```

## Document and chunks

| Call | Description |
| --- | --- |
| `ppg.Document(path=None)`, `Document.open(path)`, `doc.save(path=None)` | project file `.ppg` + folder `.ppg.files/` |
| `doc.add_chunk(label)`, `doc.chunks`, `doc.chunk` | chunks; `doc.chunk` is the active one (assign to change it) |
| `ppg.app.document` | the project shared by scripts, CLI (`ppg run`) and GUI |

## Chunk workflow

One row per method of `Chunk`, in the order of the workflow; the parameters that matter most. The
longer explanations follow the table.

| Method | What it does |
| --- | --- |
| `add_photos(paths, recursive=False, raw=None, prefer="jpeg")` | files or folders; sensors grouped by body, lens and resolution; the EXIF GPS becomes the camera reference; camera raw files are developed into the project (*Camera raw files*, below) |
| `develop_raw_photos(raw=None, cameras=None, force=False)` | the raw files of the photos developed again: missing copies, raws that changed, other settings; returns `{"developed", "missing"}` |
| `detect_markers(target_type="aruco_4x4_50", min_photos=None)` | markers `target <code>` with their projections; ArUco/AprilTag dictionaries or the circular coded targets `circular_12bit`, `circular_14bit`, `circular_16bit`, `circular_20bit` numbered as in Metashape (from 1); `min_photos` (default 2 for circular targets, 1 otherwise): a number seen in fewer photos does not become a new marker |
| `match_photos(quality, keypoint_limit, tiepoint_limit, generic=None, reference=None, apply_masks="keypoints", guided_matching=False, exclude_stationary=False, reset=True, gpu=None, matcher="sift", engine=None)` | keypoints and matches, with the choices of Metashape's *Align Photos* (*Pairs*, below); SIFT or learned points (*Learned points*, below); the classic or the native engine (*The native matching*, below) |
| `align_cameras(mapper="auto", use_gps=None, adaptive_fitting=False, reset=True, tiepoint_limit=None, ba_global_ratio=None, ba_global_refinements=None, gps_height_by_flight=None, engine=None)` | the photos placed, by the global, the incremental or the hierarchical mapper (*Mappers*, below) or by the global mapper of the native engine (*The native alignment*, below), held to the GPS of the photos; the transform is reset and the georeference made again when references exist (`gps_height_by_flight`: as in `update_transform`) |
| `optimize_cameras(fit_principal_point=False, use_markers=True, marker_weight=4, gnss="auto", engine="auto", hold_undetermined=True, keep_controls=False)` | bundle adjustment of poses, calibration and tie points, on the control points and scale bars when there are any, else held by the accurate GNSS positions of the photos (*Camera optimisation*, below); `engine="auto"` (the default, as for the other steps) is COLMAP's formulation for now (`engine.sfm.OPTIMIZE_AUTO_ENGINE`), `"ppg"` our own; each group of the intrinsics of a camera is refined only where the block determines it (`hold_undetermined`); returns the reprojection error (px) |
| `import_reference(csv, crs, columns="nxyz")` | references of markers and cameras from a text file: `n` label, `x y z`, `a` accuracy, `-` skip |
| `export_reference(csv)` | the references to a text file |
| `add_marker(...)`, `add_marker_projection(...)` | markers by hand (how they are placed: *Scale bars*) |
| `add_scalebar(marker_a, marker_b, distance)` | a scale bar between two markers (*Scale bars*) |
| `triangulate_markers()` | the markers placed from their projections (two photos or more), or on the surface from one |
| `update_transform(use_cameras=None, gps_height_by_flight=None)` | the similarity onto the references (weighted, 7 parameters); returns the control and check RMSE, the error of every marker and bar and the GPS error per flight (*GPS height by flight*, below) |
| `build_depth_maps(quality, filter_mode, backend)` | depth maps; backends `auto`, `cpu`, `patchmatch`, `colmap`, `openmvs` |
| `build_point_cloud()` | the dense cloud from the depth maps |
| `build_model(source, surface, face_count, voxel_size, vertex_colors, classes, fill_holes)` | the mesh from `point_cloud`, `tie_points` or `depth_maps` (*Mesh from depth maps* and *Height field*, below) |
| `build_texture(texture_size, page_size=8192)` | the texture of the model, in pages above `page_size` (*Texture pages*, below) |
| `build_dem(resolution, source)` | the DEM, a GeoTIFF in the chunk CRS; by default a cell per point. A large model (`source="model"`, 2 million faces or more) is sampled block by block; a grid that would take more than half the memory (about 150 bytes per cell while it is cleaned) gets a coarser resolution (`meta["dem"]["memory_limited"]` keeps the one of the points; the interface says it in a message box after the step), a `resolution` asked that does not fit is refused with a MemoryError. A few points far from the others (stray points kilometres off) do not set the extent: without a region on the chunk, when the box of all the points is more than twice as large as that of their 0.5-99.5 percentiles with a 10 % margin, the DEM covers the latter grown on each side as far as the points go without a gap (a quarter of the size of the bulk; the plan of the aligned cameras always kept, without a camera beyond a gap), so a sparse but continuous surround stays, the points left out said in the log and kept in `meta["dem"]["extent_clipped"]` (`box`, `points_left_out`); a region set on the chunk decides by itself |
| `build_orthomosaic(resolution, surface, blending, colour_correction, ghosting, fill_holes)` | the orthomosaic on the DEM or on the model (*Seamless orthomosaic and colour correction*) |
| `calibrate_colours()` | exposure and vignetting of the photos (*Seamless orthomosaic and colour correction*) |
| `export_point_cloud(path)`, `export_model(path)`, `export_dem(path)`, `export_orthomosaic(path)` | the products in world coordinates (formats and options: *Exports for the web*, *Confidence, cleaning and cropping*) |
| `export_cameras(fmt="csv")` | the cameras, `csv`, `xlsx` or `colmap` |
| `generate_report(path, language="en")` | the HTML report of the chunk (*Reports and tables*, below) |
| `generate_pdf_report(path, language=None, title=, description=)` | the printable PDF report of the chunk (*Reports and tables*) |
| `export_tables(path, language=None)` | every table of the chunk in an Excel workbook (*Reports and tables*) |

Every processing method accepts `progress=callback(fraction, message)`.

### GPS height by flight

A drone without RTK flown on several batteries can carry a different height error on each flight: a DJI drone
starts its relative altitude again with every battery, so a whole flight sits metres above or below the others
while its horizontal positions agree. The alignment places the photos by what they see; the georeference on the
GPS of the photos then meets flights that disagree in height, and the camera error grows by metres.

The photos are grouped into flights by the time they were taken (`markers.flights.flight_groups`): in time order,
a new flight after a pause of more than 90 s between two photos, whatever the camera; the photos without a time are
one group (number 0, "no time"). This is not the grouping of the GNSS quality table and of the bias per flight of
our own adjustment (`gnss="bias"`), which start a new GNSS session after 20 minutes, per sensor: with battery swaps
a few minutes apart the Reference pane shows three flights where the GNSS table shows one.

After every georeference on the photo positions `update_transform` returns, and keeps in
`chunk.meta["gps_flights"]`, the error per flight: `flights` with `flight`, `photos`, `start`, `mean` (dX, dY, dZ,
estimated minus reference), `sd`, `rmse` and `offset`. With two flights or more the offsets are always estimated
on the joint model below, also with the option off (its transform is then thrown away and the fit is the plain one,
bit for bit), and `suggest` lists the flights whose offset differs from the level of most flights (the median of
the offsets, one vote per flight, not the datum: the biggest flight may be the one off) by more than both 3 times
the scatter of the heights within a flight and 1 m; an error of that diagnosis never fails the georeference. The
report, the Reference pane and the log say it and suggest the option. The note never
comes from the residuals of the plain fit, which tilts the block to take up a flight flown on its own strip.

`gps_height_by_flight=True` (also `ppg align --gps-height-by-flight` and `ppg reference --gps-height-by-flight`;
kept in `chunk.meta["gps_height_by_flight"]` once the fit succeeds, `False` switches it off) applies the offsets:

* GPS only: one vertical offset per flight solved together with the similarity (Gauss-Newton on scale, rotation,
  translation and offsets at once, `markers.flights.joint_fit`). The biggest flight is the datum (offset 0): the
  heights are those of the main flight, its own GPS bias included (absolute heights need control points anyway);
  the photos without a time are never shifted. `method` says `cameras+flights`.
* 1-2 control points with the GPS: no datum, every flight free, the control points give the heights
  (`markers+cameras+flights`).
* 3 or more control points: they place the chunk as before; the offset of every flight is only measured on the
  cameras (`meta["gps_flights"]["measured"]`), reported and used for the camera errors.

The offsets must be determined: some group of photos sharing one height (a flight, the datum, the photos never
shifted) has to span an area in plan, and the condition number of the joint normal matrix scaled to unit diagonal
must stay under 1000 (flights over the whole site give about 10, one strip per battery about 90; one line per
battery with the lines parallel is a tilt about the lines that looks exactly like the offsets). Otherwise the plain
fit is kept, `method` stays `cameras` and `meta["gps_flights"]["by_flight_failed"]` says why ("not determined:
..."); the report, the pane and the log say "offsets not determined". One flight: no offsets.

The offset is how far the GPS heights of a flight sit above where the fit puts its photos; the camera errors
(`markers.gcp.camera_reference_errors`, with `"offset"`, also a column of the Reference pane and of the camera
table of the workbook) are measured against the reference less the offset. The record carries the transform it
was fitted in: a transform set elsewhere (ties, alignment of chunks, a hand orientation) drops it, and its offsets
are no longer applied; an optimisation whose georeference follows its internal frame (the cameras did not move in
the CRS) re-stamps it, and a georeference that fails leaves it as it was. The offsets reach the georeference only: with `use_gps` the incremental alignment is still
held, with a robust loss, to the raw GPS heights (a flight 13 m off can bend it a little), and the GNSS positions
that hold an optimisation are only the accurate ones (RTK, PPK).

```python
report = chunk.update_transform(gps_height_by_flight=True)
for f in report["gps_flights"]["flights"]:
    print(f["flight"], f["photos"], f["mean"][2], f["offset"])
```

### Camera raw files

The photos can be the raw files of the camera: DNG (Apple ProRAW and Adobe DNG among them), CR2 and
CR3, NEF, ARW, RAF, ORF, RW2, PEF, SRW, 3FR, IIQ and the others LibRaw reads. They need the optional
module `rawpy` (`pip install "pyarchinit-photogrammetry[raw]"`, already in `[all]` and in the desktop
application); without it a raw is refused with a message, and *Diagnostics* says so.

A raw is no image the libraries of the pipeline can read (they would open its small preview), so
`add_photos` **develops** it once into an ordinary image in the project folder
(`<project>.ppg.files/chunk_N/raw/`) and the camera points to that copy: alignment, depth maps,
texture, orthomosaic, thumbnails and the photo view then work as with any photo. The raw file is only
read and stays where it is; `camera.meta["raw"]` keeps its path, size, time and the settings of the
development, and the EXIF of the raw (body, lens, focal length, time, GPS, RTK state) is the camera's
and is written into the copy.

The frames of a camera are developed in the same way, as photogrammetry wants: the white balance of the camera,
no automatic brightness, sRGB, 8 bit, the full resolution of the sensor and the pixels as the sensor
read them (a frame shot upright is not turned, so that all frames share one sensor; the orientation is
kept in `camera.meta["orientation"]`). `raw` changes it:

| Key | Default | What it does |
| --- | --- | --- |
| `format` | `"jpg"` | the copy: `"jpg"` or `"tif"` (8 bit, lossless, much larger) |
| `quality` | `95` | JPEG quality |
| `exposure` | `1.0` | exposure in EV, the same for all the frames: a linear development is about a stop darker than the JPEG of the camera; `0` leaves the values of the sensor |
| `tone` | `"auto"` | the contrast of the copy (below): `"camera"`, `"local"`, `"linear"`, `"file"`, or `"auto"` |
| `detail` | `"auto"` | detail brought out as a phone does in its JPEG (a band between blurs of 0.6 and 3 px added back this many times, 0 to 4); `"auto"`: 2.3 with the tone `"file"`, 0 with the others |
| `half_size` | `False` | half resolution, quick trials (a mosaic: one pixel per 2x2 cell, no demosaicking; a linear DNG such as ProRAW: developed whole, then each 2x2 cell averaged) |

A linear development is much flatter than the JPEG a camera writes, and the alignment finds its key
points by their contrast: on raws of four cameras the linear copies gave from a third to a sixth of the
key points of the camera JPEGs. Hence the **tone**, the same for all the frames of a camera, which
changes values and moves no pixel:

- `"camera"`: a fixed contrast curve, as a camera JPEG has;
- `"local"`: the curve and the contrast evened out over the frame (CLAHE on the lightness, the
  colours as they are). It is for the raws of phones that are no sensor mosaic (linear DNG, Apple
  ProRAW): the phone completes them with a local tone map kept in the file, which LibRaw does not
  apply. A set of ProRAW frames that aligns from its JPEGs did not align with the curve alone and
  does with `"local"`. On the raws of the other cameras it is too much (harsh textures);
- `"file"`: the look the DNG carries. Apple ProRAW keeps the phone's look as tags - BaselineExposure, a
  local tone map (ProfileGainTableMap: a gain for each place of the frame and each brightness) and a
  ProfileToneCurve - which LibRaw does not apply; they are applied as the DNG specification says, and
  `exposure` shifts from the phone's brightness (the default `1.0` is the phone's own). On real ProRAW
  frames the tones are those of the phone's JPEG within three grey levels. The phone also sharpens its
  JPEG (`detail`): 30 frames of a vase gave, from the camera JPEGs, 30 aligned, about 4,100 tie points
  and 26,000-28,000 dense points at medium; from the raws with `"local"` 28 aligned, 3,200 tie points
  and 16,000-19,000 dense points; with `"file"` and its detail 30 aligned, about 4,150 tie points and
  21,000-25,000 dense points. A raw without these tags is developed as with `"auto"`;
- `"linear"`: neither: the values of the development, for measurements on the colours;
- `"auto"`: `"file"` for a raw that is no mosaic and carries its look, `"local"` for one that is no
  mosaic and carries none, `"camera"` for the others.

```python
chunk.add_photos(["raw/"], raw={"format": "tif", "exposure": 0.5})
chunk.develop_raw_photos({"tone": "local"})   # few tie points on flat frames: more local contrast
chunk.develop_raw_photos({"exposure": 0.0})   # all the copies again, darker
chunk.develop_raw_photos()                    # only what is missing or changed
```

A camera set to raw + JPEG writes two files per shot: they are **one** photo. `prefer="jpeg"` (the
default) takes the JPEG, `prefer="raw"` the raw, and a shot that is already in the chunk is not added
again. Copies are made once: adding the same raws again, or opening the project elsewhere, develops
nothing; a copy that was lost is made again by `develop_raw_photos` (or by *relink photos* when the
raws were moved). From the command line: `ppg add-photos project.ppg raw/ --prefer-raw --raw-format
tif --raw-exposure 0.5 --raw-tone camera` (`--raw-half-size` for copies at half size, `--raw-detail` for
the detail) and
`ppg develop-raw project.ppg --raw-tone local` (without options: only what is missing or changed).

### Pairs

The choices are those of Metashape's *Align Photos*. `quality` is the accuracy: `ultra`, `high`,
`medium`, `low` or `lowest`, the photos at full size or reduced to 1/2, 1/4, 1/8, 1/16 of their
side. `generic` is the generic preselection: the pairs that overlap are found first on the photos
reduced to 1024 pixels and the 20 strongest pairs of each photo are matched in full (`None`: from 40
photos up; below, every pair is cheap enough). `reference` is the reference preselection:
`source` (every photo with its `neighbours` nearest by the reference positions, the GPS of the
drone), `estimated` (by the positions a previous alignment estimated; photos not aligned yet with
every other), `sequential` (the photos before and after it in the order of the capture times: a
video, a walk around an object). With both preselections on, the pairs of both are matched; with
neither, every pair. The older `pair_selection` word (`auto`, `exhaustive`, `generic`,
`sequential`, `reference`) stands in when `generic` and `reference` are not given.

`apply_masks` applies the masks of the photos to the `keypoints` (no point is detected in the masked
parts), to the `tiepoints` (a point masked in one photo is dropped everywhere after the alignment:
masking a few photos is enough) or to `none`. `guided_matching` searches the matches again with the
geometry of each pair (more tie points, slower); `exclude_stationary` drops the matches that do not
move between two photos (the still background of a turntable). `reset=False` keeps the matches and
the alignment there are and only matches the photos added since; `align_cameras(reset=False)` then
registers them into the block, one photo after the other (when nothing can be kept, everything is
done again). On a chunk aligned with the GPS of its photos the pose priors already in the database are
updated in place (the same axes), the photos added get theirs. `meta["sfm"]` records what ran: `pair_selection` (`exhaustive`, `generic`,
`generic+source`, ...), `pairs`, `apply_masks`, `masked_tie_points`, `added`, `matcher`.

### The native matching

`match_photos(engine="native")` (or `PPG_ENGINE=native`; `engine` is `auto`, `classic` or `native`, and
`auto`, the default, is the native engine for this step since it passed its gate, as for the alignment - the classic
one for the depth maps) does the step with the native engine of the core (`engine.native_match`,
`ppg_core` API 15): its own SIFT (following VLFeat's, as COLMAP's does) on the GPUs and the CPU together, the generic preselection on the small images, and
a matching of the pairs in two stages - the points of the largest scales first, then along the
epipolar lines of the model they give; brute force where the first stage is unsure, and a pair the
preselection did not choose dropped when it has too little. The result is written to COLMAP's
`database.db` as the classic step writes it, so `align_cameras` runs either engine's mapper on it. The
arguments are those of the classic step; `guided_matching` is ignored (the native matching always
follows the epipolar lines). `PPG_RANSAC_SEED` (the seed of COLMAP's geometric verification and of its mappers, `ppg bench run
--seed`) applies to the classic matching and to the classic alignment only: the native steps do not read it. A seeded classic alignment gives the same
result every time only on one thread of COLMAP's mappers: `PPG_MAPPER_THREADS=1` (unset: every core).

When the native engine cannot do the step - the core missing, switched off (`PPG_NATIVE=0`) or older
than API 15, a learned `matcher`, rigs of 360-degree photos, processing nodes, a camera model it does
not know - or fails half way, the classic step runs with the same arguments, a line in the log says
why, and `meta["engine"]["match_photos"]` keeps `requested`, `used` and the `fallback` reason. With
`auto` a request the native engine does not take (the list above, not a failure) is the program's
choice of the classic step: no reason kept, and no line in the log but one INFO line when the core is
missing, switched off or too old (`switch.decline`). A cancel and a
full disk stop the step instead: a full disk is an `OSError` of ENOSPC whichever layer says it (the
system, sqlite, pycolmap; `native_match.disk_full`), and the project is left as it was. So does a
request the step refuses - an `apply_masks`, a preselection or a number of neighbours it does not take, a
reference preselection that finds no pairs, a chunk without enabled photos or not in a project: the
caller gets the error the classic step gives, whichever engine runs, before any point is detected.

`meta["sfm"]` has the keys of the classic record plus `engine` (`native`), `features` (`gpu`, `cpu` or
`gpu+cpu`: who detected the points), `routes` (the pairs by route: `guided`, `brute_force`,
`dropped`), `preselection_size` and the settings read from the environment (`native_dct`,
`native_guided`, `native_guided_ratio`, `native_guided_band`, `native_guided_check`, below; a benchmark record
keeps them); `gpu`
and the keys of `gpu_shares` name the adapters as the classic record does, `gpu_shares`, `gpu_pairs` and `cpu_pairs` count the pairs whose first stage each did (with a GPU the CPU threads take their first stage from it, so `cpu_pairs` counts the pairs of a GPU lost or of none). `meta["timings"]["match_photos"]` has the stages `features`,
`preselection`, `pairs` and `export`.

Environment variables: `PPG_NATIVE_DCT=1` decodes a JPEG at the DCT scale its reduction allows,
chosen for the larger of its two reductions - the matching's and the preselection's - so that one
decoding gives both (by default every JPEG is decoded whole and reduced as COLMAP reduces it: the DCT
scale is a little faster but gives another raster and fewer tie points); `PPG_NATIVE_CPU_SHARE=0` leaves the photos
and the pairs to the GPUs when there is one (by default the CPU threads work beside them: on the pairs they do the second stage and the verification, with the first stage from the GPU). Four tune the second stage of a pair, the matching along
the epipolar lines of the model of the first: `PPG_NATIVE_GUIDED=0` matches the trusted pairs point
against point instead (the first stage still decides which pairs are trusted, kept or dropped),
`PPG_NATIVE_GUIDED_RATIO` (a number above 0, at most 1; by default 0.6: a point there is
compared with fewer points than in the first stage) is the ratio test of the second, where a point is compared only with the points of its band, and
`PPG_NATIVE_GUIDED_BAND` (above 0; by default 1.0) is the half-width of the band as a multiple of the
verification's threshold, and `PPG_NATIVE_GUIDED_CHECK=0` (for trials; on by default) leaves out the
check of the second stage: a match must also pass the first stage's ratio test (0.8) against the rival
each of its points had in the first stage, over the whole photo (every point of a photo with at most
8,000; its largest scales otherwise), so that a candidate alone in its band whose descriptor has a twin
elsewhere - a repetitive texture, which the verification cannot refuse along the line and which becomes a
tie point at the wrong depth - is not matched. Stores made without the check are not continued
(`reset=False` matches every photo again). A value that is not one stops the step with an error naming the variable. A GPU lost in the middle of the step gives its work back
to the others; when it was the last one, the CPU takes what is left, also with `PPG_NATIVE_CPU_SHARE=0`.
A photo or a pair that fails on a device and then on the CPU too is given up (the photo without points, the pair dropped)
with a line in the log. A photo whose reduction - or whose preselection image - is under 8 x 8 pixels
has no points, and the log says it is too small for the kernels.

The stores live in `<sfm>/native/`: `features/` (the feature store: every photo, its key points in the
pixels of the full photo with COLMAP's centre and its descriptors), `small/` (the store of the
preselection, removed at the end of the step) and `matches/` (the match store). A matching works in
`native.tmp/` and `database.native.tmp.db` and moves them into place only when it has finished: the
stores first, the database last, the stores carrying a record of the database they go with
(`commit.json`: the size and time of change of the database) until both are in place; whatever a
crash leaves is swept at the start of the next step. The sweep keeps the stores that go with the
database in place, or removes them when it cannot tell (every photo is then matched again); a
database whose size or time changed between the crash and the sweep (a copy that does not keep the
times) can leave the old stores beside the new database until the next matching, which rewrites the
database from the stores.

`reset=False` continues from the stores when the record of the chunk says `native` with the same
quality, point limit, masks and photo folder; from a classic database, which is imported into fresh
stores first; otherwise everything is done again - also when the database is the export of a native
matching with other settings, which holds key points but no descriptors. The classic step continuing
a native chunk writes the descriptors of the stores into the database first. Both directions are
functions of their own: `native_match.export_database(chunk, db_path, descriptors=False)` writes the
stores to a COLMAP database (keeping the ids of the database it continues), and
`native_match.import_database(db_path, features_dir, matches_dir)` reads a classic database into the
stores (the pairs of photos without descriptors left out); both take `progress`, count the pairs and
can be cancelled.

`ppg bench run PHOTOS OUT --name NAME --engine native` measures the native matching against a run
with `--engine classic`, and `ppg bench pairs A B` sets the pairs two kept runs verified side by side
(`benchmark/README.md`, *Measuring the native matching*).

### Learned points

`matcher` picks the points: `sift` (COLMAP's SIFT, on the GPU when there is one) or key points found
by a small neural network and matched by LightGlue, `disk` or `aliked` (`engine.learned`, kornia on
PyTorch: the `[learned]` extra, or the separate environment of SAM 2.1 that the application installs
on request). They find matches where SIFT finds few - thermal frames, smooth plaster, sand - and are
slower. The networks are not invariant to rotation, SIFT is: every photo is first turned by quarter
turns to the heading the photos share (`quarter_turns`: the yaw the drone writes into the photo,
DJI's gimbal or aircraft yaw in the XMP or the EXIF `GPSImgDirection`; the course of the strips
modulo 90 degrees, so that strips flown one way and back, and cross strips, all end up the same way
up), and its points are brought back to the photo as it is. Without that, the frames of a thermal
flight matched across strips flown in opposite directions failed nearly always. The networks always
run in a process of their own (`learned_worker.py`): PyTorch and pycolmap each bring an OpenMP
runtime, and the second to start aborts the process (`OMP: Error #15`); SAM 2.1 does the same.
Photos are reduced to 1600 pixels at most for the networks; the descriptors stay in
`sfm/learned/<kind>/` beside COLMAP's database, the matches go into it and COLMAP's geometric
verification decides the inliers. Not for the rigs of 360-degree photos, nor with the guided
matching (both COLMAP's). `ppg align PROJECT --matcher disk`.

On the 407 thermal frames of a Mavic 2 Enterprise Advanced flight at 20 m (photos at 320 pixels,
`quality="high"`), SIFT aligned 405 one photo at a time (its global solution missed the GPS by 78
m) after 108 s of matching and 229 s of alignment; DISK aligned all 407 at once (513 s and 22 s),
ALIKED 404 of them (1229 s and 29 s); the temperature orthomosaics came out equally sharp and the cameras as
close to the GPS (1.7-1.9 m median). Without turning the photos DISK aligned 267. SIFT stays the
default: the learned points are for the photos SIFT cannot hold together.

### The GPU

`gpu` (default: the `PPG_GPU` environment variable, else `auto`) puts the matching on the GPU as
well: `auto` takes the best GPU of the computer, `all` every GPU it has (each with its own stream
of pairs), `off` leaves everything to the CPU, an adapter index or part of its name picks one
(`ppg doctor` lists them). The kernels are written once in
WGSL and run through wgpu - Metal on macOS, Vulkan on Linux and Windows (ARM too), DirectX 12 on
Windows - in the native core (`pyarchinit-photogrammetry-core` 0.3, `ppg_core.gpu_match`): one
pass over a pair of photos gives the best and second-best dot products in both directions, so
COLMAP's ratio test, distance test and cross check come out of it exactly (the descriptors are
COLMAP's uint8 ones, the dot products exact integers; an Apple M4 Pro does a pair of 40,000
descriptors in 0.2 s). The pairs form one queue: the GPU takes them one by one from the front, the
CPU (COLMAP's matcher) in chunks from the back, each as fast as it goes, so the split follows the
speed of the two; the matches of the GPU go into the database and through COLMAP's geometric
verification, and the alignment sees no difference. The guided matching and the rigs of 360-degree
photos stay on the CPU. `meta["sfm"]["gpu"]`, `gpu_pairs` and `cpu_pairs` say what did what.

The lists of pairs handed to COLMAP (the chunks of the CPU, the verification of the pairs of the
GPU and of the learned matches) are lines of `name1 name2` that COLMAP splits at the blanks, with
no quoting, dropping in silence every pair it then cannot find: a photo whose folder or file name
holds a blank goes into the list under an alias for the time of the call, its name put back right
after (a survey with its photos under "2024 camera/..." had lost 7,901 of its 10,553 pairs that
way, and aligned 34 photos of 1,356). While the aliases are in place `pairs_names.json` beside the
database records the names: if the process dies in COLMAP meanwhile, the next matching or alignment
puts them back from it and says so. `pairs_unmatched` counts the pairs asked for that COLMAP left
without a two-view geometry; when there are any, the log says so.

The key points too: with the native core 0.4 COLMAP's SIFT (VLFeat's) is a set of WGSL kernels
as well (`ppg_core.gpu_sift`) - the Gaussian pyramid, its differences, the extrema with their
refinement, the orientations and the descriptors of a photo, an octave per submission. The photos
are read and reduced on the CPU, in threads, exactly as COLMAP reads them (its Rec. 709 grey, the
raster of the file, OpenImageIO's triangle filter in single precision, the longer side at the size
of the quality), so the GPU finds the points COLMAP's extractor finds, with the same descriptors
(99 % of them on the synthetic trench). An Apple M4 Pro does a 2016-pixel photo in 0.19 s where
one core of COLMAP's extractor takes 3.2 s; against all its cores the gain is smaller (57 photos of
Tell Sultan: 11 s against 19 s), and larger on a discrete GPU. The masks apply as before; the faces
of 360-degree photos stay with COLMAP's extractor, and so does a photo the GPU cannot do.
`meta["sfm"]["features"]` says `gpu` or `cpu`.

The fusion of the depth maps too (`build_point_cloud(gpu=...)`, `ppg_core.gpu_fuse`): one thread
per pixel of every depth map instead of COLMAP's traversal, the maps covisible with it (up to 64,
kept on the GPU in a cache) checked with COLMAP's own tests - the pixel of the other map
back-projected within 2 px, the depth within 1 %, the normals within 20 degrees - the consistent
pixels averaged into the point, which the earliest map that holds it emits (no map repeats a
point another one made), kept with `min_num_pixels` pixels of the filter mode. No pixel is
absorbed by a neighbouring point, so the cloud is as dense as the depth maps (on the synthetic
trench 2.7 times COLMAP's, with the 90th percentile of the height errors 2.4 mm against 3.0),
and the confidence of every point - the maps that agree on its depth within 1 % - comes out of
the same pass, so `depth_map_support` is not run again (57 photos of Tell Sultan, maps of 1008
pixels: 1.8 s against 4.5 s of COLMAP's fusion and the confidence; the larger the survey, the
larger the gain, as COLMAP's traversal slows down with the number of maps). `meta["dense"]["fusion"]`
says `gpu` or `colmap`; a GPU that fails leaves the work to COLMAP's fusion.

**The ground two photos see.** The depth maps of a survey from the air keep only the planes two
partner photos see, and a point of the cloud needs three pixels that agree: the ground that only two
photos frame - the ends of the strips, the borders of the block - would be lost. For a flight that
looks down (`engine.dense.looks_down`: the positions of the photos span the site and the median
angle of their axes from the vertical is within 30 degrees, `PAIR_MAX_TILT`; an orbit around a
tower and photos taken from the ground with a GNSS pole are not) and with a GPU for the fusion,
the pixels of a photo whose window a single partner sees are set apart in maps of their own
(`<data>/dense/stereo/pair_maps`) when the two rays meet at 3.5 degrees or more
(`PAIR_MIN_PARALLAX`; below, the height is not reliable) and the ray of the pixel is within 75
degrees of the vertical (`PAIR_MAX_RAY`, the limit of the orthophoto: the far background of oblique
photos stays out); the others are dropped. They are fused
by themselves - a point where the maps of both photos agree - and their points are added only
where the cloud of the depth maps has none, in plan cells of 16 point spacings: where three photos
gave points nothing changes, and nothing is extrapolated. `meta["dense"]["pairs"]` says whether the
step made those maps (decided once from `build_depth_maps(gpu=...)` and sent to the nodes of the
network with the units; never with the filter `aggressive`, nor with COLMAP's fusion on the CPU,
which does not read them), `meta["dense"]["pair_points"]` how many points they gave. These points
come from pair maps only: the mesh made from the depth maps (TSDF) does not have that ground, and
a confidence computed again (`depth_map_support`) counts the depth maps alone, so a filter on the
confidence removes them. On the 57 photos of Tell Sultan, with the orthophoto limit of such a flight (75 degrees):
DEM from 94 % to 100 % of the ground Metashape covers, orthophoto from 73 % to 94 % of the common
tiles (Metashape 93 %), the differences from Metashape's DEM unchanged on the ground of before.

The PatchMatch depth maps take the same choice (`build_depth_maps(gpu=...)`): the kernel of the
native core runs on the GPU, one thread per pixel, with the same cost (the normalised cross
correlation of the window through the plane of the pixel in up to six photos, the best three
counting), the same propagation and the same start, the whole run of a photo in one submission.
The photos form a queue served by a worker per GPU and one for the CPU kernel (which uses every
core), so GPUs and CPU share them by their speed; a photo a GPU cannot do goes to the CPU kernel.
`meta["dense"]["gpu"]` names the GPUs used.

### Multispectral cameras

`engine.multispectral`: a multispectral camera (MicaSense RedEdge / Altum, DJI Mavic 3
Multispectral, Parrot Sequoia, DJI P4 Multispectral) writes one file per band of every capture, side
by side; the bands are found by their suffixes (`_1`..`_6`, `_MS_G` ..., `_GRE` ...) or by the
`BandName` of their XMP, the captures of a P4 Multispectral (six files of their own numbers) by
their `CaptureUUID`, a numbering that starts again in a second folder by the folder's name
(`detect_bands(paths, recursive=False)`; `looks_multispectral(paths)` says from the first files
whether a folder holds captures at all, what the window asks on). `add_captures(chunk, paths,
reference=None, recursive=False)` makes the reference band (the red one by default) the photo of
each capture - an 8-bit stretched copy with the tags of the original, aligned and reconstructed as
any photo - and keeps the other bands in `camera.meta["bands"]`; called again with another folder
of the flight it adds to the captures there (names that repeat take their folder, the reference
band stays, files already in the chunk are left out). The radiometry (`radiance_image`, `reflectance_image`) follows the tags:
MicaSense's model (black level, gain - the ISO / 100 - and exposure from the EXIF directory, the
`RadiometricCalibration` coefficients, the radial vignetting polynomial or the 2D one of the
RedEdge-P and the Altum-PT, digital numbers divided by 2^N with N the bits of the file: 16, or 12
for the RedEdge-P and the Altum-PT), else digital numbers normalised by exposure and gain;
reflectance comes from a calibration panel in the flight (`calibrate_panel(chunk, camera,
region=None, reflectance=None)`: the known reflectance per band over the panel's radiance; without a
region, the panel a MicaSense camera found by itself - `ReflectArea` and the `Albedo` read from the
QR code, `panel_in_tags`, `panel_captures(chunk)` - a band without them taking the corners of
another band through the registration) or from the irradiance of the sun sensor in the tags
(`irradiance_of`, `dls_irradiance(tags)` with how it was had: the DLS 2's horizontal irradiance,
written in hundredths of W/m2/nm, which the camera already corrected for the sensor's tilt; direct x
sin(sun's elevation) + scattered with the firmware that computed it wrong; a DLS 1's reading
corrected for the tilt with MicaSense's published model - `dls1_horizontal`: the angle between the
sun and the sensor's normal from the DLS's `Yaw`, `Pitch`, `Roll`, the Fresnel transmission of the
diffuser, scattered light a sixth of the direct one - with the sun's position from the tags or from
GPS and time, `sun_position(lat, lon, when)`, NOAA's equations). With a panel and a sun sensor both
(the default when the panel's capture and the flight have the DLS, `calibrate_panel(...,
follow_dls=None)`), the panel gives the level of every band and the DLS follows the light: every
capture's factor is the panel's times the DLS's irradiance at the panel over its irradiance in that
capture, as MicaSense's and DJI's guides recommend. The method is kept in
`meta["multispectral"]["radiometry"]` (`radiometry_method(chunk)`: `panel+dls`, `panel`, `dls`,
`normalised`) and shown in the pane and by `ppg multispectral ... panel` (`--no-dls` for the panel
alone). A MicaSense thermal band (Altum, Altum-PT) is centikelvin: degrees Celsius. The bands of a capture are brought onto the
reference band with a homography found on the images (`register_bands`: the shift by phase
correlation on the gradient magnitudes, an affine at a reduced size, the homography at full size;
with `cameras=band_cameras(tags)` - MicaSense's focal length, principal point, `RigRelatives` and
lens distortion `PerspectiveDistortion` per band, `lens_of(tags)` - every band is first undistorted
with its own lens and turned by its rotation in the rig into the reference's undistorted frame, and
the registration kept is the band's lens, the matrix between the two bands' rays and the reference's
lens: from the reference's pixels, distorted as shot, to the band's, `map_points(h, pts)`,
`warp_band(img, h, shape)`; the thermal band, whose edges are those of the others but not their
contrast, is not matched by ECC but refined from the cameras' geometry by the agreement of its
gradient orientations - angles doubled, so a warm bright road and a cool tree bright in the NIR
agree - with the registered bands, coarse to fine, an affine within 3 thermal pixels and 3 % of scale,
kept only when the agreement grows; captures at arm's length, where the rig's parallax is no small
correction, keep the cameras' geometry), in a chain by
wavelength: each band is matched
against the registered bands nearest to it in wavelength (a leaf is bright and textured in the NIR,
dark and smooth in the red: NIR on red seldom converges, NIR on red-edge always does; on a P4
Multispectral over scrub the correlations go from 0.1-0.3 to 0.9). DJI's radiometric model (the
vignetting polynomial, the black level of the EXIF, gain, exposure, the gain adjustment, the
irradiance of the sun sensor) is followed as in their guide.

Verified on the sample captures of MicaSense's own repository (github.com/micasense/imageprocessing,
`data/`: RedEdge-MX, RedEdge-MX Dual, RedEdge-P, Altum, Altum-PT, a panel capture and a flight
capture each) against the numbers of MicaSense's library: radiance identical pixel by pixel (median
relative difference below 0.001 %), thermal band identical, DLS irradiance identical, the panel's
mean radiance over the area the camera found within 0.01 % (we take it on the image as shot, they on
the undistorted one), so the panel factors and the reflectance match. All five cameras are
recognised: the bands are named by their `BandName` (a suffix `_6` is the thermal band of an Altum,
the panchromatic one of a RedEdge-P or an Altum-PT, a blue of the second camera of a Dual; the Dual's
second camera gives `Blue444`, `Green531`, `Red650`, `RedEdge705`, `RedEdge740`, names a formula can
use). For the 12-bit cameras MicaSense's library reads the files with OpenCV, which scales them to 16
bits while the black level stays in 12: its radiance comes out about 16 times too high (the panel's
irradiance at 17 W/m2/nm, the DLS says 1.2); read with their real digital numbers its radiance
equals ours. Registration on the flight captures: correlation 0.8-0.99 between neighbouring bands,
residual shifts in 3 x 3 tiles of the frame 0.05-0.45 px (RedEdge-MX, Dual, Altum), 0.1-0.25 px for
the Altum-PT and about 0.5 px for the RedEdge-P (0.5-1.1 px without the lens model, 4-8 px before
starting from the cameras' geometry). The thermal band, against the red one in 4 x 4 tiles by the
agreement of the edges: median 1.8 thermal pixels on the Altum and 1.7 on the Altum-PT with the
rig's homography alone, 0.7 and 1.3 undistorted (as MicaSense's library places it: 0.7 and 1.2), 0.24
and 0.26 refined by the edges (against green 0.24 and 0.29, NIR 0.29 and 0.46). The sun sensor: the
panel's reflectance from the DLS alone is 0.64-2.2 times its albedo on these samples (0.31-1.16 for
0.49-0.53), and MicaSense's library gives the same numbers: the camera's horizontal irradiance is
already corrected for the tilt, and its error changes from band to band within one capture (Altum-PT:
0.64 times in the blue, 1.17 in the panchromatic band), which no correction of the angle can explain;
MicaSense's DLS 1 model on the same readings gives 0.65-1.6 times. Between the panel's capture and the
flight the DLS's change of light is the same in every band within 2 % (1.04 to 1.27 times): it
follows the light well, its level is not to be trusted - hence the panel with the DLS. The sun's
position agrees with the DLS 2's within 0.04 degrees. Not verified: the reflectance against ground
truth, a DLS 1 on its own files, a whole flight through the orthomosaic. `build_reflectance(chunk, bands=None,
resolution=None, balance=True)` runs the orthophoto engine on the reference band's geometry with
the registered bands as float values: `<data>/multispectral/reflectance.tif`, a float32 band per
spectral band, NaN where nothing. `balance` first brings the photos to the same reflectance where
they overlap (`balance_gains`: surface points, 80 per photo, projected into every capture and read
in its bands; the log values split into a value of the point and, per photo, a gain and a plane
across the frame, plus a radial term per band; least squares by alternation with the gains of mean
zero, every reading weighed by Tukey's biweight of what is left once its photo is corrected, so
that the shadow of a tree that moved between two flights does not tilt the plane of a photo; the
plane of a photo holds on the part of its frame its points cover): the strips between flight lines
go away, and so does the light changing inside a frame - a cloud's shadow, vegetation seen from one
side, edges brighter than the middle - while the mean level stays. On a DJI P4 Multispectral survey of 547 captures under passing clouds, the readings of a
point disagreed by 27 % between the photos, 18 % with a gain per photo and 14 % with the planes.
Gains, planes, radial terms, their spread and what is left per band are kept in
`meta["multispectral"]["balance"]`. `index_raster(chunk, "NDVI")` (also NDRE, GNDVI, SAVI, NDWI, OSAVI, CIRE,
Thermal, or any formula over the band names) makes the index on the same grid; `export_zoning(chunk,
"NDVI", "zone.gpkg", classes=3, method="quantiles" | "equal" | "jenks" | "kmeans")` cuts it into classes
(small patches given to their surroundings) and writes the polygons with class, range, mean and
area into a GeoPackage - the prescription map of agriculture; in archaeology the crop marks over
buried walls and ditches. `jenks` are Fisher's natural breaks (`natural_breaks(values, classes)`):
the breaks with the least sum of squared deviations from the means of the classes, the optimum
k-means looks for by successive approximations with no guarantee of reaching it. On an index with
bare soil on 60 % of a field, grass on 30 % and a crop mark on 10 %, the quantiles cut through the
soil and the grass, k-means splits the soil and merges grass and crop mark, the natural breaks
keep the three apart. They are exact on 3000 values at evenly spaced ranks of the index (of
200 000 cells drawn with a fixed seed when there are more: the same breaks every time), found by
dynamic programming in a tenth of a second; a break lies halfway between the last value of a
class and the first of the next. `ppg multispectral PROJECT add|panel|reflectance|index|zoning|bands`
(`--method jenks`).

### Thermal cameras

A drone thermal camera shoots a visible photo and a thermal frame at the same moment (DJI Mavic 2
Enterprise Advanced, M30T, Mavic 3 Thermal, H20T: `DJI_0517_W.JPG` and `DJI_0518_T.JPG`; MicaSense
Altum: the sixth band, LWIR). `add_captures` recognises them: the pairs are found by their number
when it is the same, else by the time and the place of the shot (these cameras number every file,
and the two kinds may sit in different folders), the visible photo is the photo of the capture as
it is, the thermal frame its `LWIR` band. Thermal frames without visible photos are captures of
their own: an 8-bit copy of each, all with one stretch of the raw counts, is aligned as the photo.

`engine.thermal` turns the frames into degrees Celsius (`temperature(chunk, cam)`, `decode_file`):
DJI R-JPEGs through DJI's Thermal SDK (`dji_irp -a measure --measurefmt float32`, all the frames in
one run; Windows and Linux natively, on macOS in Docker with an image the program prepares the first
time: Docker Desktop must be running), FLIR radiometric JPEGs (`decode_flir`), MicaSense LWIR TIFFs in
centikelvin, TIFFs already in degrees or kelvin, and TIFFs of integers of other cameras (WIRIS...),
which become degrees with `scale` and `offset` of the parameters (degrees = value x scale + offset;
`RAW_PRESETS`: centikelvin 0.01 and -273.15, hundredths of a degree from -100 0.01 and -100), frame by
frame before the mosaic where Metashape transforms the finished orthomosaic. FLIR JPEGs and TIFFs of
temperatures are thermal frames by themselves; `add_captures(chunk, paths, thermal=True)` (`ppg
multispectral PROJECT add FOLDER --thermal`) takes every radiometric image without a band, the
TIFFs of integers too. The SDK goes in the folder `dji_tsdk` of the program's data (or `PPG_DJI_TSDK`); it is
free from dji.com and not shipped with the program: `install_sdk(progress=None)` (`ppg thermal-sdk --install
--accept-license`) downloads it from DJI for whoever accepted its licence (MIT for the samples and utilities
such as dji_irp, DJI's SDK EULA for the rest), checks its SHA-256 against the archive DJI published, unpacks
it without letting any file out of its folder and puts it in place in one move. The raw counts of an R-JPEG (`raw_counts`, its APP3 segments) grow with the
temperature but are not degrees: they serve the geometry only. The parameters of the measure
(`params_of`, `set_params`) hold for every frame: emissivity 0.95, reflected and ambient
temperature 22 °C (the factory values of the DJI cameras), humidity 70 %, the distance the flight
height clipped to the SDK's 1-25 m; changing them decodes the frames again.

`build_thermal(chunk, resolution=None, balance=True)` makes `<data>/multispectral/thermal.tif`, one
float32 band in degrees Celsius with the parameters in its tags, NaN where nothing, at the ground
size of a thermal pixel unless asked otherwise. With visible photos the thermal frame of every
capture is put on its photo by a homography (`registrations`): the first guess from the focal
lengths, or a search of the part of the photo the frame covers, refined by ECC on the gradient
magnitudes; one homography for the flight (the median of the captures that agree best: the camera
is rigid), refined capture by capture only where that agrees clearly better. The engine samples
the temperatures on a reduced grid of the visible photo (`thermal_stack`), and a cell takes the best
photo whose frame reaches it, however many better photos frame it only at their edge (on a flight at
two heights the low visible photos win on resolution where their thermal frames do not reach).
`balance_offsets` takes away an offset
per frame found where the frames overlap (uncooled cameras drift between their flat-field
corrections, and the ground warms during a flight: on a Mavic 2 Enterprise Advanced flight of 28
minutes the offsets spread by about a degree), the mean level kept. `anomalies(chunk, radius_m)` is
the temperature minus its surroundings (`thermal_anomaly.tif`, degrees around zero); `difference`
subtracts another temperature orthomosaic of the same ground (night against day).
`export(chunk, path, "tif" | "tif16" | "csv" | "flir")` keeps the temperatures: float32 GeoTIFF in
degrees, 16-bit GeoTIFF in centikelvin (degrees = value / 100 - 273.15, with scale and offset set),
CSV of x, y and temperature, the parameters in the tags or the header, or FLIR radiometric JPEGs
(`export_flir`, `write_flir_jpeg`): one file `<name>.jpg` at full resolution when the orthomosaic
fits in a FLIR file (256 APP1 segments: `FLIR_MAX_CELLS`, 8,386,048 cells, whatever the shape, and
65,500 cells a side at most: `flir_fits`), with its world file (`.jgw`) and reference system
(`.aux.xml`). When it does not fit, `single=True` writes one file with larger cells - the
temperatures averaged over blocks of k x k cells, NaN-aware and read in strips, k the smallest whole
number that makes it fit (`flir_factor`) - with the world file of the coarser cells; otherwise tiles
named `<name>_r<row>_c<column>.jpg` (the row and the column of the tile), each with its own world
file and reference system, the fewest that fit in a file, in equal parts and as square as possible
(without `tile`: 9000 x 1000 cells are 2 tiles of 4500 x 1000 and 3000 x 3000 cells 2 of 3000 x
1500; a `tile` given makes exact tiles of that side, at most 2895, even for an orthomosaic that
would fit in one file) and an index `<name>_tiles.csv`. All the pictures share the colour ramp of
the whole orthomosaic. `flir_plan(source)` says which of these an orthomosaic needs (its cells,
`fits`, `factor`, the tiles). The picture is the palette rendering; the raw counts are made with the
inverse of FLIR's model (Thermimage's raw2temp) for the parameters of the measure as ExifTool prints
them, so ExifTool, FLIR's tools and the programs built on them (Thermal-Image-Analysis,
flirimageextractor, flyr) read the same degrees back, within 0.01 °C. The format has no empty value:
cells without a temperature get the coldest of the image (black in the picture). FLIR radiometric
JPEGs are read too (`read_flir`, `decode_flir`: the raw data as 16-bit counts or as a PNG, the
camera's Planck constants, the measure's parameters of the chunk). `ppg thermal PROJECT
status|params|build|anomalies|export [--format flir --tile N --single]`.

`engine.probe` reads what the products hold at a point, at full resolution: `Probe(chunk)` keeps
the DEM, the thermal orthomosaic and its anomalies, the reflectance and the indices open;
`probe.at(x, y, fields=None)` gives `{"z", "temp_c", "anomaly_c", "refl_<band>", "<index>"}` (only
the values the products have there), `probe.record(x, y, label=...)` a measuring point rounded to
what the values mean, `write_points(points, path, crs)` a GeoPackage (table `punti_misura`), a CSV
or a GeoJSON. The window keeps its measuring points in `chunk.meta["drawings"]["points"]`.

### Satellite imagery

`engine.satellite`: a satellite scene comes with its *rational polynomial coefficients* (RPC),
two rational cubics giving the column and row of any ground point (longitude, latitude,
ellipsoidal height). `read_rpc(scene, rpc=None)` takes them from the GeoTIFF, from a `_RPC.TXT`
/ `.RPB` / `.rpc` sidecar or from the `RPC_*.XML` of a DIMAP product (Pleiades, SPOT: their
1-based pixel numbering is brought to 0-based); `project` and `ground` are the model and its
inverse (centre of the first pixel at (0, 0)). `scene_info` gives size, bands, ground sampling
distance and footprint in the CRS of the chunk. `ortho_scene(chunk, scene, name=None, rpc=None,
resolution=None, height_offset=0, rgb=None)` orthorectifies the scene on the DEM of the chunk
(`orthorectify`: every cell lifted to the DEM height, projected into the scene, the scene
resampled there, tile by tile in threads): the full result, all the bands in the type of the
scene, in `<data>/satellite/<name>_ortho.tif`, and an 8-bit RGBA rendition kept as a version of
the orthomosaic, so the drone orthomosaic and the satellite image of the same ground are compared
cell by cell. RPC heights are ellipsoidal: with a DEM in orthometric heights give the geoid
undulation as `height_offset`. `dsm_from_pair(chunk, scene_a, scene_b, name=None, resolution=None,
height_range=None, use_dem=True)` builds a surface model from a stereo pair (`stereo_dsm`): tile
by tile both scenes are resampled on the ground plane at a reference height (the median of the
DEM there, else the RPC's) along the direction of their baseline; a point above or below the
plane is displaced along the line of sight of each scene, so the disparity found by semi-global
matching (OpenCV SGBM) gives its height and its true position is recovered by taking the
displacement back; the result, a float32 GeoTIFF with the holes filled, is kept as a version of the
DEM and in `<data>/satellite/`. On the synthetic trench seen by two parallel-projection
"satellites" 25 degrees off nadir (base to height 0.93) the DSM is within 0.6 mm (median) of the
DEM. `ppg satellite PROJECT info|ortho|dsm SCENE [SCENE_B] [--rpc] [--resolution] [--height-offset]
[--height-range zmin,zmax] [--rgb 3,2,1]`.

**Three scenes or more.** The RPCs of different acquisitions are not adjusted together: each has
a pointing error of a few pixels, so two pairs of the same ground give surfaces metres apart and a
fusion of them is worse than either. `multi_view_dsm(scenes, out, crs=None, dem=None, rpcs=None,
pairs=None, max_pairs=6, min_angle=5, max_angle=30, correct_bias=True, min_count=None, agree=None)`
first corrects them against each other (`relative_bias`): SIFT tie points in the part of every
scene that sees the area, matches of every pair checked by their epipolar geometry and joined in
tracks (`tie_points`), then one adjustment finds the ground point of every track and one image
shift per scene (Gauss-Newton with the points eliminated, Huber weights, a weak prior that keeps
the mean shift near zero: the correction is relative, the surface stays where the RPCs together
put it; `corrected_rpc` applies a shift). The pairs are those given or those `choose_pairs` finds:
intersection angle between the lines of sight in the range, the closest acquisition dates first
(`acquisition_date`: NITF/TIFF metadata, the DigitalGlobe catalogue name `15SEP01135603`, an ISO
date in the name), every scene used once before any twice. Tile by tile every pair gives its
heights on a common grid (as `stereo_dsm`, without filling) and `fuse_heights` keeps the median of
those within `agree` metres of the median of all (default 2.5 cells over the median base to
height) where at least `min_count` agree (2 with three pairs or more); small holes are then
filled. The result reports the pairs (angle, days, base to height, matched share, median offset
from the fused surface), the correction (shifts, tie points, residuals before and after) and the
share of cells with a height. `read_rpc` also reads the comma-separated `rpc_<chip>.txt` of the
chips of the JHU/APL multi-view stereo benchmark (`parse_rpc_list`: the chip's place in the full
image is moved back into the offsets). In the project: `dsm_from_scenes(chunk, scenes, ...)`, a
version of the DEM with the pairs and the correction noted; `ppg satellite PROJECT dsm A B C ...
[--correct/--no-correct] [--max-pairs] [--min-angle] [--max-angle]` (with two scenes and
`--correct` the pair is corrected too). On the synthetic trench seen from three directions with
RPCs off by 1-5 pixels the residuals of the tie points go from pixels to under 0.3 and the fused
surface is as close to the DEM as the exact pair; on WorldView-3 scenes against lidar see the
*Benchmark* page.

### Other computers

The work that splits by photo goes to the other computers of the network through the project
folder (`engine.nodes`): on each of them, with the project folder mounted, `ppg node
<project>.ppg.files` takes units of work from `nodes/todo` (a few photos each, taken by an atomic
rename, given back when a node dies) and leaves the results in `nodes/done`. Key points: the node
runs COLMAP's extractor into a database of its own and sends keypoints and descriptors back, the
main program writes them into its database, so the alignment sees no difference. PatchMatch depth
maps: the node opens the project read-only on the shared folder and computes its units in the
workspace there, with its GPUs and CPU. Orthomosaic (`build_orthomosaic`, RGB) and texture
(`build_texture`): the main program shares the chunk as it has it in memory, saved or not - made
level, with the colour correction just measured - in `nodes/state`; a node rebuilds the step from
it once, keeps it for the next units of the step and sends back the pixels: tiles of 512 x 512
cells (`nodes.ORTHO_UNIT_TILES` a unit; also the orthophoto of a terrain texture) and whole rows of
cells of the texture (`nodes.TEXTURE_UNIT_TEXELS` texels a unit: every face takes its photo on its
own, so a row does not depend on the others), which the main program writes into its file as they
come. The pixels are the same as when this computer makes them alone: a tile looks at its photos,
its surface and its grid, never at the tiles around it. A node needs the same version of the
program and the photos, the DEM and the model on the shared folder; a unit it cannot do (a photo it
cannot read, another version) is done again by the main program, and a step cancelled or failed
takes its units back. The main program is a node too (it takes what nobody
took), so with no node present nothing changes; `PPG_NODES=0` keeps everything here. A node maps
the main program's paths to its own (the project folder by itself, `--map SRC=DST` for the
photos). Over SSH, `ppg remote user@host:/folder project.ppg [--photos ...]` copies the project
folder (and the photos) there with rsync, starts the node and copies units and results back and
forth while a step runs here. `meta["sfm"]["nodes"]` and `meta["dense"]["nodes"]` name the
computers that took part. The alignment itself stays on one machine.

### Mappers

`mapper` is `incremental` (one photo after the other, COLMAP), `global` (all the cameras at once,
GLOMAP: rotations, positions, then the adjustment on `tiepoint_limit / 4` tracks per photo,
retriangulated; on the 57 photos of the Tell Sultan tutorial 58 s against 293 s, the same cameras
within 2 cm) or `auto`: global from 40 photos of a survey from the air (their GPS spread over the site),
incremental for fewer, for objects and close-range scenes, for 360-degree rigs and
calibrations held fixed, when the global one places less than 90 % of the photos, and when its
cameras do not fit the GPS of the photos. `meta["sfm"]["mapper"]` says which ran. The global block is
judged against the GPS of the photos right after global positioning, before its adjustment:
`meta["sfm"]["global_check"]` keeps that verdict (`after`, `fits`, `residual_m`, the 90th percentile of
the horizontal residuals of the cameras on their GPS), and the key is absent when positioning was never
reached. Photos are aligned
with one focal length (square pixels): fitting fx and fy separately can drift into a degenerate
solution. The result stays in the sensor model (`OPENCV` with fx = fy, no tangential distortion); a
sensor calibrated with fx != fy or tangential distortion is aligned as it is, and `optimize_cameras()`
refines every parameter.

`use_gps` (`None`: when the photos have them) gives the incremental mapper the reference positions
of the photos, with their accuracy, as pose priors: the block is held to them while it grows, as
Metashape's alignment holds it to the camera references, and a long chain or a ring of photos no
longer drifts (a wrong GPS fix is damped by a robust loss); the reconstruction then lives on the
metric axes of the references less a round offset, `meta["sfm"]["gps_priors"]`. `adaptive_fitting`
is Metashape's adaptive camera model fitting, done our way: the parameters only a sound block can
bear - the principal point, the tangential distortion, two focal lengths - are refined on a copy of
the reconstruction and kept only when the mean reprojection error drops by 1 % at least and every
camera stays within physical bounds (`meta["sfm"]["adaptive_fitting"]`).

`tiepoint_limit` (default: the limit given to `match_photos`) is Metashape's tie point limit the
mapper's way: the incremental and hierarchical mappers read a copy of the database that keeps, for
every photo, its most matched key points only (`meta["sfm"]["tie_point_limit"]` counts what was
kept; 0 keeps everything). `ba_global_ratio` and `ba_global_refinements` space out the global
adjustments of the incremental mapper, which by default adjusts the whole block every time it
grows by 10 % with up to 5 refinements each (`meta["sfm"]["ba_schedule"]`): on a block of a thousand
photos that is most of the alignment time. `mapper="hierarchical"` is COLMAP's hierarchical
pipeline: clusters of photos aligned on the cores, then merged.

### The native alignment

`align_cameras(engine="native")` (or `PPG_ENGINE=native`) aligns the photos with the global mapper of the
native engine (`engine.native_map`, `ppg_core` API 19) in place of COLMAP's: it reads the cameras, the key
points and the verified pairs of `database.db` (whichever engine matched them), builds the view graph,
averages the rotations, establishes the tracks (`tiepoint_limit / 4` per photo, 500 at least, as the classic
global mapper), positions the cameras - on the GPS of the photos when three of them or more have one, on the
same metric axes less a round offset as the pose priors of the classic engine, the positioning starting from
those positions (the rays alone only as the fallback of a start that fails its check); frame `gnss` when the
positions orient the block, `similarity` when they spread too little for their accuracy and only place it,
`free` without them - and adjusts the block in rounds (focal length and radial distortion freed from the second,
only where the block determines them: a camera whose focal length has a marginal posterior sd (every term the
last round frees free with it: fx and fy, the principal point and the decentring terms too where that round
widens the camera to OPENCV) above 0.5 % after the first round - a flat nadir block, which cannot tell its focal
length from its height - keeps its focal length held, with its principal point and decentring terms, and its
radial terms are judged with the focal length held: free where the sd of the displacement they cause at the
corner of the photo is 0.5 px at most, held above; a freed round that moves the focal length by more than 20 %,
or the corner by more than a quarter of the half diagonal through the radial terms, is run again with them
held; `report["focal_sd"]`, `report["intrinsics_held"]` (the focal length held), `report["radial_sd"]`,
`report["radial_held"]` and the notes say so; radial terms freed with the focal length held are provisional,
`meta["sfm"]["native_mapper"]["radial_provisional"]`, judged again by the camera optimisation). After the rounds
every track of three photos or more is
triangulated again and the block adjusted once more with all of them, filtered before and after in pixels as
COLMAP's retriangulation filters (an observation more than 4 px off, a point whose rays meet at less than
1.5 degrees: the options `final_max_reprojection_px` and `final_min_triangulation_deg` of the mapper, the C++
defaults of COLMAP's incremental mapper); a camera whose radial terms stayed held is tested after a radial
correction fitted to its errors (nothing written back), at 4 px or four robust sigmas of the corrected errors,
whichever is larger. The model is
written in COLMAP's format and the alignment goes on as with the classic mappers. `auto`, the default, is the
native alignment since it passed its gate (nine real blocks, 2026-11-25) when the mapper `auto` picks for the
chunk is the global one, with the classic chain behind it as below; `engine="classic"` keeps the classic
alignment.

What the native mapper does not do stays classic, with the reason in the log and in
`meta["engine"]["align_cameras"]["fallback"]` (under `auto` the classic alignment is then the program's choice,
with no fallback recorded): the native core missing or older than API 19 (an older core carries the mapper that
failed the gate of the alignment) (`the native core with the mapper (API 19) is not installed`), `PPG_NATIVE=0`, the `incremental` or
`hierarchical` mapper asked, photos added to an alignment (`reset=False`), 360-degree rigs, calibrations held
fixed, a camera model it does not know (a fisheye one).

The block is judged as the classic global one is: right after the rotations (it must place 90 % of the photos),
right after the positioning (its cameras must sit on the GPS of the photos, `meta["sfm"]["global_check"]`), and
on the model written (a median reprojection error of 2 px at most, half of the observations kept at least). A
block that fails, or a failure of the mapper, hands the alignment to the classic chain, which aligns with its
own rules (the mapper asked, `auto` included: the global one with its own check, the incremental one when it is
refused); `meta["sfm"]["native_fallback"]` and the record of the engine keep the reason (`placed 24 of 48
photos`, `built a block whose cameras miss the GPS of the photos by 99 m`, `native mapper failed: ...`). A cancel
and a full disk stop the step and leave the model and the database as they were.

`meta["sfm"]["native_mapper"]` reports each stage in numbers and words (never a name of a photo or a path):
`input`, `view_graph`, `rotations`, `tracks`, `position` (with `frame`, `placed`, `positions`, `crs`,
`offset`), `refine` (the rounds), `report` (the whole report of the mapper: `median_reprojection_px`,
`tracks_kept_share`, `sigma_h`, `sigma_v`, the biases of the flights...). `meta["timings"]["align_cameras"]`
has the stages `view_graph` (the database read included), `rotation_averaging`, `track_establishment`,
`global_positioning`, `bundle_adjustment` and `write`. For trials: `PPG_NATIVE_TRACKS_PER_PHOTO` (the tracks
kept per photo) and `PPG_NATIVE_FINAL_ALL_TRACKS=0` (no last round with every track).

### Camera optimisation

With 3 or more control points (markers with an enabled reference, not check points) a free
adjustment is followed by one where the markers are fixed points at their reference coordinates,
observed in the photos (each measurement weighs `marker_weight` tie point observations): the block
bends to fit them, which a similarity alone cannot do. The fixed points are reached by continuation:
moved in steps from where the block sees them to their references, with an adjustment at each step,
so that no step starts far from its solution (a single adjustment with the points fixed metres away
diverges, the calibration running away; on the 997 photos of Tell Tuqan the targets start 1.8 m off
and are reached in 20 steps). On big blocks (more than 2.5 million observations) the steps run on a
copy with the strongest tracks, every photo keeping its share; then the poses go back to the whole
block, every tie point is triangulated again, the points that no longer fit are dropped and one
adjustment of everything closes. Control scale bars (2 or more, or with control points) enter the
same way: their markers are fixed at `engine.sfm.bar_anchors` (see *Scale bars*).
`meta["sfm"]["optimize"]` reports `control_points`, `scale_bars`, `steps` and the control/check point
and bar RMSE before and after (`ppg optimize`).

Without fixed points `gnss="auto"` (the default) holds the block to the accurate GNSS positions of
the photos (mean horizontal accuracy within `engine.sfm.GNSS_PRIOR_MAX_M`, 0.5 m: fix, float, PPK),
spread across the block: COLMAP's pose-prior adjuster, each position with its covariance carried into
the internal frame, the focal length of the alignment held (photos looking down from one height cannot
tell it from the distance to the ground). Fixed points are `engine.sfm.fixed_points_hold(chunk,
use_markers)`, the one rule of both engines and of the dialog; `engine.sfm.gnss_hold(chunk)` says what
the positions will do. `report["gnss"]` says how many photos held the block, with the `termination` of
the solve and whether it is `usable` (a solve that is not holds nothing), `report["focal_held"]`
why the focal length of the alignment was kept (`"the camera positions hold the block"`; with our own
adjustment also `"no references: the focal length cannot be told from the depth"`, below), None when
it was refined; `gnss="off"` leaves the positions out. A safety
net for every engine: when the cameras end farther from their accurate positions than 3 times the
offset before and 0.3 m more than it (root mean square; once the best similarity places the block when
the optimisation fits a new georeference; each position less the bias of its flight after our
adjustment with `gnss="bias"`), the optimisation is undone: it bent the block, or the positions
disagree with the control points (switch off the camera references to keep it). The alignment before
it is put back, the model on disk included, and the report then describes it (`reprojection_error`,
`reverted`, `camera_offsets`; the run undone under `undone`). The alignment is put back as well when
the optimisation stops with an error or is cancelled, with the report of the optimisation before it (none when
there was none).

Each group of the intrinsics of a camera is refined only where the block determines it
(`hold_undetermined=True`, the default, with both engines: the rule of the rounds of the native alignment, above,
taken group by group and on one scale). Before the first adjustment the marginal posterior sds are taken from the
covariance of the adjustment at the alignment - every intrinsic the options free free together (the distortion,
the principal point with `fit_principal_point`), the control points, the bars and the positions that take part in
the adjustment at their accuracy, scaled by the variance factor of the tie points (`engine.bundle.judge_intrinsics`,
on the native core, `ppg_core` API 18). The focal length is judged first: one whose relative sd is above 0.5 %
(`bundle.FOCAL_SD_HOLD`) is held. Nadir photos over flat ground cannot tell the focal length from the flying
height, whatever control points on that ground say, and an adjustment that refines it there slides along that
trade (a ring flown once over flat ground, optimised on six targets: the focal length ten times longer, the
cameras 131 m higher, the check targets 0.6 m off).

It is not held where the alignment left it either. An alignment that refines the focal length of such a block
leaves it anywhere along the same trade (COLMAP's mapper on that ring: 750 to 3900 px for a lens of 1000, another
place every time; held there, the check targets were 20 to 230 mm off). It is held between that estimate and the
lens prior - the focal length its photos state (their EXIF, kept with the sensor apart from the parameters an
alignment overwrites: `Sensor.focal_prior`, `sfm.lens_prior`) -, each weighed by the inverse of its variance
(`sfm.lens_target`): the estimate has the marginal sd the check has just taken, the prior 2 % of its value
(`sfm.LENS_PRIOR_SD`: the focal lengths of the EXIF are rounded, and crop factors vary). A block that hardly
knows its focal length ends at the prior: that ring, whose estimates have an sd of 6 to 22 % of themselves, ends
within 2 % of it (996 to 1018 px). One that nearly determines it stays near its estimate: a grid pitched a
little, which knows its focal length to 0.6 %, moves a tenth of the way to a value of the photos that is 3 % too
long (2.5 px of 30). The optimisation first walks the focal length to that target in steps of a tenth of it at
most, the block adjusted again at each with the calibration held and carried along (the radial terms go with the
square of the focal length, the cameras with their distance from what they see); the walked block replaces the
alignment, the calibration is judged again from there, and `report["intrinsics"]["lens_prior"]` says what was
weighed, per sensor: `estimate` and its `sd` (relative), `prior` and `prior_sd`, `target`, `steps`. The sensor
keeps where its focal length was put (`Sensor.focal_target`), and an optimisation that finds it there leaves it:
it is no estimate of the block any more, and weighed against the prior again it would come nearer the prior at
every run. Every run of the classic chain on that ring then ends within 2 mm on the control targets and 5 mm on
the check targets; its cameras end as far from their true height as the target is from the true focal length
(0.1 to 1.8 %: 1 to 27 cm on that ring), which is what listening to the estimate of such a block costs. A block
whose reprojection error would end half as large again does not follow and is left as it was, with a note. A
focal length that was guessed, or given by hand, has no prior: it is held where the alignment left it.

Then the tangential terms, the principal point (when it was asked for) and the radial terms, each by what it
moves in the photo: a group is held when the marginal sd of the displacement it causes at the corner of the photo
is above half a pixel (`bundle.GROUP_SD_HOLD_PX`). Each group is judged in the adjustment as the holds before it
leave it: the covariance is taken again without what was held. The order is fixed - the focal length first, with
every other group free, as the native alignment judges it; then from what a real lens needs least to what it
needs most: the tangential terms, near zero in most lenses, the principal point, near the centre of the photo,
the radial terms last. Of two groups that trade with each other the earlier is given up, and the later, judged
without it, may stay - also where the earlier one had passed on its own: a later group that fails is judged
again without the earlier groups that are still free (the tangential terms first), and where it then passes they
are held in its place. The focal length goes this way for the radial terms alone, when nothing else is enough:
it stands first for what a flat block cannot tell, not because a lens can do without it (a grid pitched a
little: the focal length passes at 0.4 %, the tangential terms fail at 0.57 px with it free; they are held, and
the focal length is refined).

The radial terms that pass are walked along their valley before they are freed (the radial walk; not the
focal-length valley of the native alignment, nor the walk of a focal length to its lens prior above). On a flat
block they trade with a bend of the block, and only to second order, so the covariance taken at radial terms that
are off the true lens - with the block bent to suit them - finds them determined because of that bend (the weak
ring: 0.4 to 0.5 px at the corner, for estimates 1.6 to 2.2 px off the true lens on five renderings; a numeric
ring of white noise: 5.9 px at the true lens, 0.35 px at 2 px from it). The block is adjusted with them free, then
the first radial term is moved so that the corner of the photo shifts by half a pixel at a time
(`bundle.RADIAL_WALK_STEP_PX`, up to 3 px each way; the other radial terms stay where that adjustment put them),
the block adjusted with the radial terms held there and their covariance taken again, as far as the observations
allow (the chi-square at most 9 above the optimum, `bundle.RADIAL_WALK_CHI2`). Where the largest sd met is more
than half as large again as the sd at the estimate (`bundle.RADIAL_WALK_FACTOR`) the radial terms are judged by
it: a detector of a weak direction rather than a marginal sd, which errs towards holding. The note gives both
figures (`radial held: undetermined along its valley, sd 1.33 px at the image corner (0.49 px at the estimate)`)
and the record keeps them (`radial_sd`, `radial_sd_plain`) with the steps of each walk and why it stopped
(`radial_walk`; a walk whose adjustment does not converge says so there and in the log). Only radial terms
between 0.1 px (`bundle.RADIAL_WALK_FLOOR_PX`: below it the first step is rejected by the chi-square anyway) and
the line are walked: a well determined block pays nothing, and a block near the line pays one adjustment and up
to 12 short ones per camera, said in the progress and stopped by a cancel. A convergent ring near the line (0.37
px) keeps its figure over the walk (0.39 px at most). The weak ring then holds its radial terms where the native
alignment put them (1.3 px along the valley with COLMAP's formulation, 2.4 px with ours; the true error of k1 over
the five renderings spreads 1.8 px at the corner), k1 within 0.006 of the true one, the control targets at 1 mm
and the check targets at 5 mm. The native alignment still frees them on such a block (0.26 px, its own judgement,
taken after its first round with the radial terms at their starting values, without a walk), and the record of the
alignment keeps that freeing as provisional (`meta["sfm"]["native_mapper"]["radial_provisional"]`, `[camera, sd]`,
only when there is one; the log says so): this optimisation is what judges them. Freeing them there is still
right: held at zero they leave the check targets at 17 mm, and the free estimate is the one the tie points prefer
(the true lens lies about 10 above it in chi-square on the two renderings walked). Holding the weak ring's k1 at the true lens instead of the estimate
changes neither error beyond the spread of the renderings (check 4.6 against 4.9 mm, control 1.8 against 1.6 mm,
mean of five), a centre of the valley moves k1 by 0.1 to 0.5 px at the corner for no measurable gain, and a prior
towards zero pulls it the wrong way. An order by how far each group is beyond its limit, tried before the walk,
gave up the radial terms in place of the tangential ones of our formulation (3.1 px while those are free) and left
the check targets at 17 mm. Oblique photos
around relief determine every group (the synthetic trench: 0.02 % and 0.05 px), and the whole calibration is
refined as before. A group that has no covariance at all (a normal matrix that cannot be inverted) is held
without having been judged: its note says so in its own words (`not judged, the block gave no covariance`) and
the log has a warning. A focal length held so stays at the alignment's estimate: no sd is no verdict that the
block does not know it, and nothing is weighed against the lens prior (`kept at the alignment's estimate, not
moved towards the lens prior`). One case is a verdict all the same: on a block nothing places, whose focal
length is asked apart with it free, a normal matrix that inverts with the focal length held (every group the
check judged has its sd) and fails once it is free is asked again with only that focal length free - every other
intrinsic of every camera held, the poses and tie points with it (`sfm._confirmed_focals`). A pivot that is not
positive there says the focal length is unbounded - singular to the last bits, which one platform factors with an
sd hundreds of times the focal length and another does not (the nadir grid of the tests: macOS and GitHub's
Windows runner): it goes to the lens prior itself, its `sd` None in `lens_prior` and its note naming the pivot
(`the block holding nothing of its estimate ... singular with only its focal length free`). Where that question
inverts, its sd decides: above 0.5 % - a conditional sd, never above the marginal one, already over the line of a
focal length the block does not determine (GitHub's Windows runner on that grid: 6.65 %, the radial terms held)
- the focal length is unbounded as well and goes to the lens prior itself (`the block does not determine it: sd
... with only its focal length free`), the end macOS reaches with its sd of 570 times; below it the failure came
from the other groups and the focal length is kept at the alignment's estimate with the warning.
Two focal lengths singular only together - two sensors on one flat grid whose ratio the block determines and
whose common scale it does not - each invert alone with a small sd, and both are kept at the estimate.

On a nadir grid over flat ground the radial terms trade with a dome of the block - the middle higher or lower
than the edges -, which control points at its corners do not see: a dome passes through them all (a synthetic
grid of 40 photos: 3.2 px). The radial terms are held there as well, and a point in the middle of that grid ends
3 mm off - 4 to 6 cm with the radial terms refined, 11 to 28 cm with everything refined. The rule keeps the
optimisation from bending such a block; it cannot flatten one that its alignment bent: a control point in the
middle of the block, or at least a check point there, is what shows a dome.

A guard watches what was refined (`bundle.runaways`): a focal length moved by more than 20 % of its start
(`bundle.FOCAL_MOVE_HOLD`), or a first radial term changed by more than 0.5 (`bundle.K1_MOVE_HOLD`), has the
optimisation run again from the start with the focal length, or the radial terms, held. COLMAP's adjustment
refines a group for every camera or for none, and the distortion whole or not at all: with several sensors, what
is held for one is held for all, and either kind of distortion term takes the other with it (our own adjustment
holds each group sensor by sensor). `report["intrinsics"]` says what was judged, in numbers and by the key of
each sensor: `checked`, `variance_factor`, `focal_sd` (relative), `tangential_sd`, `principal_point_sd` and
`radial_sd` (pixels at the corner of the photo; each a list of `[sensor, sd]`), `held` (the sensors held, by
group: `focal`, `tangential`, `principal_point`, `radial`), `notes` (`sensor 0: focal held: undetermined, sd
11.42 %`, `sensor 0: radial held: undetermined, sd 3.16 px at the image corner`), and `reason` when nothing was
asked - no intrinsic to refine (a fixed calibration), 360-degree rigs, or a core that cannot give the covariance
(missing, older than API 18, `PPG_NATIVE=0`, a camera model it does not know): the calibration is then refined
as before and the log says so once. Where the rule holds a focal length, `report["focal_held"]` is `"the block
does not determine the focal length"`. `hold_undetermined=False` (`ppg optimize --free-undetermined`, the last
tick of the dialog) refines every calibration as the other options say, whatever the block determines, and
guards nothing.

An optimisation that nothing holds in its frame (no fixed points, positions not accurate enough to hold
the block: the GPS of a drone) lets the adjustment fix the gauge of the block its own way, and it may
scale, turn and move the whole block in its internal frame (seven times larger on a real block, with
scipy and the native solver). The georeference follows: the chunk transform is composed with the
similarity that puts the adjusted camera centres back on those of before, so the cameras stay where they
were in the CRS whatever placed the chunk (references, ties, a transform set by hand), the free drawings
with them; `report["internal_frame"]` says by how much the frame moved (`scale`, `rotation_deg`, `shift`,
`residual_m`: what the adjustment changed in the shape of the block, `followed`: beyond 1e-6 of scale, rotation or shift relative to the block). The rasters in the coordinate system (DEM, orthophoto, ...) did not move: those current before are stamped with the new transform and stay current; the dense cloud and the model, written in the internal frame, are marked in `chunk.meta["frame_moved"]` and said in the log until built again from the alignment of now (edits in place keep the mark; a model built from a dense cloud still marked stays marked). An optimisation undone by the safety net puts all of this back. Nothing is done when the
adjustment fitted the georeference itself, when the GNSS positions held the block, or on a chunk without a
georeference.

`engine="auto"` is the default: the formulation the program chooses, `engine.sfm.OPTIMIZE_AUTO_ENGINE` -
COLMAP's until measurements on large blocks decide otherwise (the native engine design, 7.4); the
native solver is already the default under `"ppg"` - with the restrictions of the one it is;
`report["engine_choice"]` records the engine asked for and the one that ran (`ppg optimize --engine
auto|colmap|ppg`, the *Motore* of the dialog).

`engine="ppg"` uses our own adjustment instead (below), with `gnss="plain"` or `"bias"` (both leave
the focal length to the adjustment, which refines it where the block determines it; `"auto"` is `"plain"`
with the focal length held when the positions can hold the
block and no fixed points do, else `"off"`), `rolling_shutter=True` and `solver="auto"`, `"native"` or
`"scipy"` (below; an option of our own adjustment: with `engine="colmap"` any word but `"auto"` is
refused before any work). On a block nothing places - fewer than three control points and fewer than
three camera positions in the adjustment: no references at all, or scale bars alone - the focal length
is held whatever was asked, and `report["focal_held"]` says why: photos of flat ground taken from one
height cannot tell the focal length from the depth, the two scale together at the same cost, and the
native solver, a Newton method, walks that valley (the first photo and the farthest from it hold the
place and the size of such a block; `bundle.Problem.absolute` says whether the references place it).
`report["solver"]` says which solver ran: `requested`, `used`, `fallback`
(why the native one did not run though it was wanted), the `seconds` of the solve, `linear_solver`;
the processing report prints a *Solver* row when the native one ran or when scipy stood in for it,
with the reason (`ppg optimize --engine ppg --solver native`).

With three control points or more (and neither GNSS positions nor the rolling shutter in the adjustment) our
own adjustment honours them where the data allow it (`bundle.adjust_to_references`). Tie points are weighed
as independent measurements of a pixel each, and a block has millions of them against a handful of
coordinates: on a long strip that bends between its control points they outvote them. The block is adjusted
by the stated weights first; if its control points are then farther from it than correct ones would be - the
misfit, their residuals over their accuracy and over what their clicks leave uncertain, against the
chi-square of 3n - 7 degrees of freedom -, the sigma of the tie points is raised by one factor until they are
not. It is hedged: a control point that disagrees with the block and with the others alike is a *suspect*,
named and left out of the adjustment. A suspect has two readings: its coordinates or its measurements in the
photos are wrong (correct it or switch it off, then optimise again), or it is right and the block is really
deformed where it alone can tell (optimise again with `keep_controls=True`, `--keep-controls`, *Keep every
control point*: none is then set aside); the georeferencing still uses it. Control points check each other
only with redundancy: no suspect is sought among fewer than five, and the tie points are never loosened for
fewer than five; where the data do not say which of several control points is off (a corner too high is the
opposite corner too low), or setting a suspect aside would leave fewer than five, the control points in
question are *doubtful*: named, all stay in the adjustment, nothing is loosened and the block is not judged.
The photos may not move more than three times what
the control points were off (coordinates worse than their stated accuracy - the default is 5 mm - would
otherwise bend the block); the factor never passes 100, and a path that ends with the control points still not honoured - at that cap, at the limit on the shift, or
where loosening no longer brings the block nearer - leaves the block as the stated weights give it, unless the
last loosened block within the limits is within 1.25 times the bound (far from it no weighting explains such
control points: their coordinates are worse than stated). `keep_controls` changes none of these limits, and
COLMAP's adjustment refuses it. `report["references"]` says what was done: `factor`,
`honoured` (None: not judged), `reason` (`shift`, `cap`, `stalled`, `unchecked` - fewer than five - when the
control points are not honoured; `doubt`, `gnss`, `rolling_shutter`, `few_controls` when they
were not judged), `judged` (on how many control points), `misfit_before`, `misfit_after`, `expected`, `bound`,
`suspects`, `suspect_labels`, `doubtful`, `doubtful_labels`, `keep_controls`, `controls` (per point `key`,
`label`, `clicks`, `error_m`, `ratio`, `suspect`, `doubtful`), `shift_m`, `shift_allowed_m`,
`focal_change`, `click_sigma`, `stages`. With a factor above 1 the errors of the control points are what the
adjustment aimed at, not a measure of its accuracy: the check points are. The summary of the optimisation and
the *Control points in the adjustment* row of the processing report say the same. `bundle.adjust(...,
function_tolerance=)` sets the relative decrease of the cost that ends an adjustment.

### Our own bundle adjustment

`engine.bundle.problem_from_chunk(chunk, rec, use_markers, gnss, rolling_shutter)`,
`bundle.adjust(problem, solver="auto")` and `bundle.write_back(...)`: the problem (`bundle.Problem`)
solved by one of two solvers. scipy's sparse trust-region least squares is the reference
(`solver="scipy"`; the Jacobian by finite differences grouped by the structure: a residual depends on
one photo, one point, one camera; projection with the COLMAP camera models). The native solver of the
core (`solver="native"`, `ppg_core` API 12) is the same problem in Rust: Levenberg-Marquardt over the
camera system reduced by the Schur complement, analytic Jacobians, a robust loss (`loss="huber"` or
`"cauchy"` with `loss_scale`) on the tie points; it takes the six camera models of the native engine
(SIMPLE_PINHOLE, PINHOLE, SIMPLE_RADIAL, RADIAL, OPENCV, FULL_OPENCV) and no rigs. `solver="auto"` is
the native solver since it passed its gate (`bundle.NATIVE_BY_DEFAULT`; it was scipy before, and
`PPG_ENGINE=native` still asks for it by name). Where the native solver cannot run - the core missing
or older than API 12, switched off
by `PPG_NATIVE=0`, another camera model - scipy adjusts the block, `Result.fallback` says why and the
log has a line: never an error (a robust loss is then dropped on a block with references, the reason
saying so). `bundle.Result` carries the adjusted block and what the solve was: `cost`,
`gradient_max`, `solver`, `fallback`, `seconds`, `linear_solver` (`dense`, `sparse`, `pcg`),
`termination`; `bundle.evaluate(problem)` gives the residuals, gradient and Jacobian of a problem by
the native engine, `bundle.problem_at(problem, result)` a problem started where a result ended,
`bundle.intrinsics_covariance(problem)` the covariance of the free intrinsics of the cameras at the parameters
of the problem (the block of the inverse of the normal matrix at their columns, from the reduced system;
`ppg_core` API 18) and `bundle.judge_intrinsics(problem)` the marginal sd of each group of the intrinsics of each
camera - the focal length (relative), the tangential terms, the principal point and the radial terms (what each
moves at the corner of the photo, in pixels) - with the groups to hold, scaled by the variance factor of the tie
points (`bundle.tie_variance_factor`): what the camera optimisation judges a block by. On the
synthetic problems of `testing.bundle_problems` (one per kind of residual and per camera model) the
native solver reaches scipy's optimum - a cost not above scipy's, the parameters within a tenth of
their standard deviation - in a few iterations where scipy takes a hundred evaluations.

Control points pulled to their reference by
their accuracy (not fixed), control scale bars as distances between their markers, GNSS positions of
the photos with a bias per flight (`bundle.flights`: per sensor, a new flight after 20 minutes
without photos), rolling shutter (a linear and an angular velocity per photo, the time of an
observation from its row; a weak prior towards a still camera, as large as 2 pixels of shift at the
depth of the photo: on photos with a global shutter the velocities stay close to zero). Report:
`gnss_bias` (per flight, in the CRS), `rolling_shutter_m`. Rigs (faces of 360-degree photos) are
refused: COLMAP's adjustment keeps them.

### Texture pages

A texture larger than `page_size` is split into pages as in Metashape (`model_texture.jpg`,
`model_texture_1.jpg`...; `TextureFile` comments and the `texnumber` of every face in `model.ply`,
as MeshLab reads them): the generic mapping puts groups of nearby faces on each page, the orthophoto
mapping a tile of the plan (the steep faces on pages of their own). `engine.texturing.texture_pages(chunk)`
lists the pages; exports write a material per page (OBJ), the pages and `texnumber` (PLY), a mesh
per page (GLB); the 3D view shows them side by side in one reduced image (`display_texture`);
versions, undo, texture patches and the Metashape import (pages and `texnumber` of `mesh.ply`) carry
every page.

### Mesh from depth maps

`chunk.build_model(source="depth_maps", surface="arbitrary", face_count="medium", voxel_size=None,
vertex_colors=True)` builds the mesh straight from the depth maps of `build_depth_maps()`, without the
dense cloud (like *source data: depth maps*). The depth maps are fused into a truncated signed distance
field (TSDF in an Open3D `VoxelBlockGrid`: only the blocks near the surface are stored) and the surface
is extracted with marching cubes, with vertex colours averaged from the photos. A voxel counts once as
many depth maps see it as the dense-cloud fusion wants for the filtering mode (3 for `moderate`, 2 for
`mild`/`none`); pieces smaller than 1 % of the largest one are dropped. The mesh is decimated to
`face_count` (`high`/`medium`/`low` = 1/5, 1/15, 1/45 of the points the depth maps give at their own
resolution, or a number) and saved as `model.ply` like the Poisson mesh, so texture, DEM, orthomosaic
and sections work as before; `surface="height_field"` re-triangulates the fused surface in 2.5D.
`voxel_size` is in chunk units (metres once georeferenced): by default twice the size of a depth-map
pixel on the surface, raised (with a warning) when the surface would need more than a quarter of the
memory. The fusion runs in a child process (a crash does not close the program; progress and
cancellation work as usual) and needs depth maps of the `cpu`, `patchmatch` or `colmap` backend (OpenMVS keeps its
own format). `engine.tsdf.fuse_depth_maps(chunk, voxel_size=, min_views=, colors=, memory_gb=)` returns
the fused surface (`FusedMesh`, internal frame) without saving it. On the synthetic trench of the tests
(depth maps at quality `high`) it takes about 4 s and is closer to the true surface than the Poisson
mesh of the dense cloud: median distance 0.9 mm, 90th percentile 2.2 mm (Poisson 1.0 and 2.8 mm).
CLI: `ppg mesh project.ppg --source depth_maps [--voxel-size 0.005]`.

### Height field

`chunk.build_model(surface="height_field", fill_holes=None)` triangulates the points in plan (Delaunay, one
height per place: terrain, floors, the bottom of a trench) and drops the faces that span more than the points
around them allow. The limit is local: an edge is kept when it is shorter than 4 times the spacing of the points
at its two ends (the mean of the two; the spacing of a point is the distance to its 8th neighbour in plan). A
cloud of uneven density - dense where many photos overlap, sparser at the margins or on dark, uniform ground -
therefore gives a surface without holes where it is sparser, while the areas without points and the long faces
across the outside margin are still cut. (Up to 1.7.7 one limit held for the whole cloud, 4 times the median
edge: the dense part set it, and the sparser parts came out riddled with holes.)

`fill_holes` is the largest gap, in metres, to close: a hole that is left is closed with the faces of the
triangulation over it when none of them has an edge longer than this, that is when no two measured points
further apart get joined. What reaches the outline of the cloud is the outside of the survey and is never
closed. The default is `None`, nothing is closed: the surface stays where something was measured, and a hole
says that nothing was. The faces that close a hole are interpolated between the points of its rim, not
measured, and `chunk.meta["model"]` says how much: `fill_holes`, `holes_filled`, `holes_left` (holes wider than
the gap) and `interpolated_area` (square metres in plan). The option counts for the height field only (also
from the depth maps and when Poisson falls back to it); the arbitrary surface is closed by Poisson already.
With `mapping="auto"` the texture of a height field uses the orthophoto mapping when the surface mostly faces
the sky, whatever the number of faces. CLI: `ppg mesh project.ppg --surface height_field [--fill-holes 0.5]`;
the same two options in `ppg process`.

## Align and merge chunks

Chunks are aligned separately (each in its own arbitrary frame), brought into one frame,
then merged, as with *Workflow > Align Chunks* and *Merge Chunks*. Chunks with no markers, photos or surfaces in
common are tied with points chosen by hand: [ties between chunks](gui/ties.md) (`ppg ties` below).

| Call | Description |
| --- | --- |
| `doc.align_chunks(reference, chunks=None, method="markers", fix_scale=False, initial="auto", max_points=200_000, progress=None, check=False)` | moves `chunks` (Chunk objects, keys or labels; default: the other enabled chunks) into the world frame and CRS of `reference`; returns a report; `check=True`: each chunk measured against the reference once aligned (`distances` in its entry) |
| `engine.chunks.cloud_distances(reference, chunk, max_points=200_000, threshold=None, surface=None, doc=None)` | how far the points of `chunk` are from the surface of `reference` (1.7.5): `median`, `nmad`, `p95` of the signed distance on the points with the reference over or under them, `overlap` (share of all points within `threshold`, default three spacings of the reference's points), `covered`, `points`, `what`, `placed` |
| `engine.chunks.DistanceSurface(reference, max_points=200_000)` | the surface to measure against, kept for several chunks: `.distances(world_xyz)` -> signed distances (along the normal of the nearest point, turned upwards; the distance to the nearest point beyond the edge) and `covered` |
| `engine.chunks.preview_points(chunk, max_points=200_000, kind="auto")` | at most `max_points` points of the dense cloud, tie points or model vertices, a stride through the memory-mapped file: internal xyz, colours, what |
| `engine.chunks.shown_in(chunk, internal_xyz, crs)` | internal points of a chunk in the world of `crs` (PROJ between two systems of the world); `placed` False for a local frame with a system of the world |
| `doc.merge_chunks(chunks, label=None, merge_markers=True, merge_tie_points=True, merge_point_clouds=True, merge_models=False, progress=None)` | new chunk (default label `Merged chunk`) in the frame of the first chunk; the inputs are kept; the ties between chunks are not carried over: they still point to the inputs - make them again on the merged chunk ([ties between chunks](gui/ties.md)) |
| `doc.duplicate_chunk(chunk, cameras=None, label=None, keep_products=False)` | new chunk (default label `<label> (copia)`, then `(copia 2)`... when taken: `engine.chunks.duplicate_label`) with the photos `cameras` of `chunk` (all when None) and their poses and enabled flags, the markers with the projections on those photos, the scale bars, transform, CRS and settings; the sparse model of the source copied whole - tie points and observations, so that an optimisation of the copy adjusts what the original would; with some of the photos the observations of the others, the points left with fewer than two views and their poses dropped - (a COLMAP model written from the poses only for a chunk without a model of its own, imported poses), so depth maps run without aligning; the masks of the photos kept and the photos living in the chunk folder (reference copies of multispectral and thermal captures) copied, the cameras pointed at the copies; the settings of the captures kept, their products dropped; the tie points copied when every photo is kept (some of the photos need them: ValueError without); products never copied (`keep_products` is reserved); `chunk` is not changed; CLI `ppg duplicate-chunk` |
| `chunk.set_cameras_enabled(cameras, enabled)` | enables or disables photos (objects of the chunk, keys or labels; KeyError for a name that is not there, ValueError for a Camera of another chunk, e.g. of a duplicate, which shares the keys): a disabled photo keeps its pose, alignment, depth maps, orthomosaic and texture leave it out; returns how many changed; CLI `ppg photos enable\|disable` |
| `engine.chunks.cameras_in_area(chunk, polygon)` | the photos whose image frames the surface inside `polygon` (chunk coordinates) |
| `ppg duplicate-chunk project.ppg [--chunk C] [--photos names.txt \| --area WKT] [--label L]` | command line: all the photos, those named in a text file (one a line), or those framing a polygon (WKT, GeoJSON or a GeoJSON file) |
| `ppg photos enable\|disable project.ppg NAMES... [--chunk C]` | command line: photos by label (or key) |
| `ppg align-chunks project.ppg [CHUNKS...] -r REF --method markers\|points\|cameras [--fix-scale] [--initial ...] [--check] [--json]` | command line (default reference: the active chunk); `--check` prints the overlap and the distances of each chunk |
| `ppg chunk-distances project.ppg [CHUNKS...] -r REF [--max-points N] [--threshold T] [--json]` | command line: the distances of chunks to the surface of a reference, aligned or not (default: the other enabled chunks to the active one) |
| `ppg ties add project.ppg CHUNK_A X,Y[,Z] CHUNK_B X,Y[,Z] [--precision P] [--name N]` | command line: a tie, the same point in two chunks, each in the world coordinates of its chunk (no Z: read from its DEM; negative values as they are); a marker in each chunk |
| `ppg ties known project.ppg CHUNK X,Y[,Z] E,N,H [--precision P] [--name N]` | command line: a point of a chunk with its known coordinates (a marker with them as its reference) |
| `ppg ties from-markers project.ppg A B` / `ppg ties import project.ppg FILE.csv` | command line: a tie for every marker label in both chunks; ties from a table (`chunk_a,x_a,y_a,z_a,chunk_b,x_b,y_b,z_b[,precision][,name]`, `chunk_b` empty = known coordinates) |
| `ppg ties list project.ppg [--json]` / `ppg ties remove project.ppg ID [--keep-markers]` | command line: the ties (id, ends, precision, active or why not); a tie removed by id or name, with the markers it made unless `--keep-markers` |
| `ppg ties check project.ppg --unknowns A=fixed,B=plan,C=similarity [--robust] [--no-references] [--json]` | command line: the joint solve and its checks (residuals, redundancy, distances between ties, leave one out, plausibility), nothing changed; unknowns `similarity`, `rigid`, `plan`, `shift`, `height`, `fixed` |
| `ppg ties solve project.ppg --unknowns ... [--robust] [--no-references] [--yes [--accept-no-check]]` | command line: the same report, then the new transforms applied and the project saved, with `--yes` or once confirmed; with redundancy 0 (no check at all) a confirmation of its own, and `--yes` needs `--accept-no-check` too |
| `engine.auto_ties.find_pairs(doc, chunks=None, margin=5.0, min_overlap=0.05, same_group=False, progress=None)` / `engine.auto_ties.match(doc, a, b, source="ortho", margin=5.0, cell=None, progress=None)` / `engine.auto_ties.accept(doc, result, max_ties=12, precision=None, replace=True)` | automatic ties: the candidate pairs (overlap of the DEM footprints where the chunks are now); a pair matched (SIFT on the orthophotos or the shaded DEMs, RANSAC of a 3D similarity, refinement by correlation) as a `PairResult` (`status` "ok"/"rejected", `messages`, `transform`, `rotation_deg`, `scale_ppm`, `shift`, `rms`, `nmad`, `points_a`/`points_b`), nothing stored; `accept` makes up to `max_ties` spread ties (markers "auto N") and records the pair in `doc.meta["auto_ties"]`; `auto_ties.run(doc, pairs, ...)`, `auto_ties.report_text(result)` |
| `ppg ties auto project.ppg [--chunks A,B] [--pairs A:B] [--source ortho\|relief] [--margin M] [--whole] [--cell C] [--same-group] [--area AREA] [--min-matches N] [--accept] [--max-ties N] [--json FILE]` | command line: the pairs, the matching and the residual report; with `--accept` the ties made and the project saved. `--area`: only the ground inside it is matched (the stable ground of a site whose excavations changed) - `xmin,ymin,xmax,ymax` in the system of the reference, a polygon layer of the free drawings or a .gpkg/.geojson/.dxf file (`auto_ties.match(..., area=...)`, every point kept lies in it); `--min-matches`: the matches that must agree for a pair (12; `min_matches=`) |
| `core.groups.add_group(doc, name=None, chunks=())` / `groups.assign(doc, chunks, group=None, before=None)` / `groups.rename_group`, `groups.remove_group`, `groups.groups_of(doc)`, `groups.members(doc, group)`, `groups.group_of(doc, chunk)` | groups of chunks kept in `doc.meta["chunk_groups"]` (a chunk in one group at most); in `ties.solve` a chunk with the unknowns `ties.GROUP` ("group") moves with its group as one block |
| `engine.stable_height.measure(doc, chunk, reference, area=None, exclude=None, plane=False, name=None, progress=None)` | how much higher `chunk` (B) is than `reference` (A) on stable ground, their DEMs as placed now: a `HeightTie` (`dz`, `nmad`, `cells`, one anchor or three with `plane`), not stored; `area`/`exclude` a free-drawing layer name, a file or `{"layer"}`/`{"file"}`, None = found by itself; `stable_height.add(doc, tie)` keeps it (z-only in the solve), `heights_of`, `remove`, `remeasure` |
| `ppg ties height project.ppg CHUNK REFERENCE [--layer L \| --area FILE] [--exclude L] [--plane] [--name N]` / `ppg ties heights project.ppg [--json]` / `ppg ties remeasure project.ppg ID` | command line: a stable height measured and kept (`--plane`: offset and tilt, the tilt of a GPS block corrected in the joint solve); the stable heights listed; one measured again where the chunks are now |
| `engine.plan_height.measure(doc, chunk, reference, area=None, exclude=None, reject=3.0)` / `plan_height.apply(doc, result)` | a chunk placed on another by a tie in plan and a height plane: the plan from the point ties between the two (a 2D similarity, each point with its residual and leave-one-out, the worst left out while over `reject` medians of the others), the heights from a plane fitted with Huber weights on the difference of their DEMs over stable ground (an area as for `ties height`, else the stable-ground rules), one affine 4x4 (`transform`, world -> world) put before the chunk's transform by `apply` (method `"plan_plane"` in `chunk_alignment`; `ties.restore` undoes it); nothing changes in `measure`, the chunk included (it runs in a worker). A chunk in another projected system is carried into the reference's as the joint solve carries it (`ties.world_in`, the fit in `system_fit_rms`); a geographic reference is refused. Window: *Aggancia chunk con legami > Pianta e piano...* |
| `ppg ties plan-height project.ppg CHUNK REFERENCE [--layer L \| --area FILE] [--exclude L] [--reject K] [--apply] [--json FILE]` | command line: the report of `plan_height.measure`; `--apply` applies it and saves (then build the DEM and the orthophoto of CHUNK again) |
| `engine.stakes.known_points(source, crs=None, doc=None)` / `engine.stakes.find(doc, chunk, points, radius=3, head=(0.03, 0.12), min_contrast=25, min_photos=3, max_candidates=5, progress=None)` | stakes and benchmarks: known points from a CSV (`name,x,y[,z][,precision]`), a chunk (its markers with coordinates) or `"ties"`; one `Proposal` per point (`best`, `others`, `displacement`, `flags`), nothing stored; `stakes.check(proposals)` (distances, suspects, median displacement, outliers), `stakes.preview(chunk, proposal)` (orthophoto and photo, RGB), `stakes.next_candidate(proposal)`, `stakes.accept(doc, chunk, proposals, names=None)` (known ties with the agreeing photo measurements) |
| `ppg stakes find project.ppg CHUNK POINTS [--crs C] [--radius R] [--head LO,HI] [--min-contrast N] [--min-photos N] [--out FILE.json]` / `ppg stakes accept project.ppg CHUNK FILE.json (--ids N1,N2 \| --agreeing) [--yes]` | command line: the proposals written to a JSON file with a picture each, the project unchanged; then those accepted as known ties (without `--yes` only what would be done) |
| `ppg merge-chunks project.ppg [CHUNKS...] [--label L] [--no-markers] [--no-tie-points] [--no-point-clouds] [--models] [--activate]` | command line (default: all enabled chunks) |
| `core.append.append_projects(doc, sources, chunks=None, webodm=False, progress=None)` | other projects (`.ppg`, `.psx`, WebODM `all.zip` or task folder) as new chunks of `doc`, as *File > Append projects...*: the sources only read, the active chunk unchanged, `doc` not saved; one `Appended` (`path`, `kind`, `chunks`, `error`, `warnings`, `ties` copied, `ties_dropped`) per source; the ties between chunks appended together come with them; a source that fails leaves nothing and the others go on |
| `ppg append project.ppg SOURCES... [--chunks NAMES] [--webodm]` | command line (`--chunks`: names separated by commas; exit code 1 when a source failed) |

Methods of `align_chunks`:

* `markers`: markers with the same label in both chunks (at least 3, with a position),
  least squares (Umeyama).
* `cameras`: photos present in both chunks (the same file, or the same label when it is
  unique in each chunk). Least squares on the camera centres; with 1-2 common photos, or
  photos along a line, the rotation comes from the camera orientations. With 4 common photos or
  more the fit is robust to a few absurd ones (an exported orthophoto among the photos, placed
  kilometres away): the least median of squares over triples of photos, then the photos within 5
  median residuals (never less than 0.2 % of their spread, `engine.chunks.robust_inliers`) fitted
  again; the photos left out are flagged `rejected` in `residuals`, listed in `rejected` (also in
  `chunk.meta["chunk_alignment"]`, the log, `ppg align-chunks` and the dialog), and the RMSE and the
  correspondences count the photos used; `rmse_all` is the RMSE over every photo in common and
  `robust_check` says whether the check could run (photos nearly on a line: all used, said in the log); both are kept in `chunk_alignment` and the message of *Align chunks* says them.
* `points`: registration of the dense clouds (tie points for a chunk without one). Initial
  position from the common markers, else the georeference (both chunks in a projected CRS,
  or referenced in the same local grid), else the common photos, else a global registration
  (FPFH descriptors from Open3D, matched with a seeded RANSAC: needs the `[mesh]` extra);
  `initial="markers"|"reference"|"cameras"|"global"` forces one. A scaled point-to-plane
  ICP refines it; the result is accepted when most overlapping points fit and, with colours,
  the brightness of matched points agrees (else `ValueError`). From markers, georeference or
  photos, colours of another day (another light, the grain of single pebbles against a coarser
  survey) may agree little point by point: the fit is then accepted when the texture lines up
  where the chunk lands, the brightness averaged in cells of half the fit distance agreeing
  there at least 0.15 and by 0.1 more than with the chunk moved five fit distances aside along
  its own plane, in at least three of four directions (`color_located` in the report; where
  this cannot be told, the fit is refused as before).
  From markers, georeference or photos, the ICP uses the part of a large reference around the
  chunk placed by that position (its plan box grown by the ICP start distance and a tenth of its
  size, at any height), thinned there and not over the whole survey: a small detail on a drone
  survey of a whole site keeps the density of the reference where it lies (`cropped` in the report).
  The distance within which a point counts as fitting follows that density (three times the spacing of
  the cut), so parts that changed between the two surveys count against the fit more than on the whole
  survey. From the georeference or the photos, a height error the points agree on (the GPS height of
  a drone, often tens of metres off and different for every flight) is taken out before the ICP:
  the median height difference with the reference points nearest in plan, when their interquartile
  range is below a quarter of it, at least 30 % of the points have a reference point near them in plan,
  and the error is more than ten times the distance of a fit (smaller ones are left to the ICP).
  `height_shift` in the report is the correction added to the heights of the chunk (minus the
  error), 0 when none. A ground lowered evenly between the two surveys (an excavation) looks the
  same as a GPS error: align such chunks by markers.
* `fix_scale=True`: rigid alignment that keeps the scale of each chunk; only for chunks already
  in metres (CRS, references or scale bars), else `ValueError`.

Only `chunk.transform` and `chunk.crs` change; photos, tie points, dense cloud and mesh stay
in the chunk's internal frame. Estimates use local frames (world coordinates minus a rounded
offset), so national grid/UTM coordinates lose no precision. An unlevelled local reference is
levelled first (as `build_dem` would do later). If one chunk cannot be aligned, nothing changes.
Marker references of a chunk in another projected CRS are converted to the new one. The
DEM and orthomosaic of an aligned chunk are in its old frame: build them again
(`stale_products` in the report).

The report: `{"reference": {"key", "label"}, "method", "fix_scale", "crs", "levelled_reference",
"chunks": [...]}`, one entry per chunk with `key`, `label`, `method`, `correspondences`, `rmse`
(reference world units, metres once georeferenced or scaled), `scale` (scale applied),
`transform` (the new `chunk.transform`), `delta` (old world -> reference world), `stale_products`;
`residuals` (per marker or photo: `error`, `dx`, `dy`, `dz`; `angle_deg` for photos) and
`max_error` for markers/cameras; `initial`, `source`/`target` (`point_cloud` or `tie_points`),
`fitness`, `overlap`, `inlier_ratio`, `color_corr`, `color_located`, `attempts` and `check` (residuals of the
common markers; when the ICP started from them they also anchor it - point-to-point terms
weighing together as much as the cloud - so a flat or noisy cloud cannot slide away from them,
`anchored`) for points; with `check=True`, `distances` (`cloud_distances` of the chunk once aligned, `None` when it
has nothing to measure). `chunk.meta["chunk_alignment"]` keeps a summary.

`merge_chunks` needs chunks in one frame (aligned, or georeferenced in projected CRSs; another
CRS is converted through a fitted similarity, with a warning above 5 mm). The merged chunk has
the CRS, transform and internal frame of the first chunk, and contains:

* sensors and cameras with new keys; a photo present in several chunks is kept once (the
  first aligned copy). Identical calibrations stay separate sensors.
* markers merged by label (projections combined, positions triangulated again), or all
  kept with `merge_markers=False`; scale bars remapped.
* tie points, dense clouds (colours, normals, classes) and, with `merge_models=True`,
  meshes (vertex colours) concatenated in the common frame.
* a COLMAP model of the merged cameras (`engine.sfm.write_reconstruction_from_chunk`,
  with the merged tie points as 3D points), so depth maps, dense cloud, mesh, DEM and
  orthomosaic can be built again on the merged chunk.

DEMs, orthomosaics and textures are not merged. `merged.meta["merge"]` lists the source
chunks, the photos found in more than one chunk and warnings.

## Several surveys: masks, water, merged products

The engine of [several surveys](gui/multi-survey.md) (application 1.7.7): masks from a colour of the orthophoto, the
water level with the refraction correction, the merged orthophoto and DEM of several chunks. Errors are `ValueError`s
with the message in English (`str()`) and in Italian (`.italian`): `MaskError`, `WaterError`, `MosaicError`.

| Call | Description |
| --- | --- |
| `engine.colour_mask.HsvRange(hue=(lo, hi), sat=(lo, hi), val=(lo, hi))` | a range of colours: hue in degrees 0-360 (low above high goes through 0, the reds), saturation and value in % |
| `engine.colour_mask.sample(chunk, x, y, radius=0.1, tolerance=(15, 20, 20))` | the range around the colour of the orthophoto in a disc at `(x, y)` (world) |
| `engine.colour_mask.mask(chunk, rng, opening=0.05, fill_holes=True, keep="largest", min_area=0.05, margin=0.0, bounds=None, progress=None)` | the cells of the orthophoto within `rng` (read at most `MASK_SIDE` = 4000 pixels a side), cleaned: a `MaskResult` (`polygons`, `area`, `share`, `cell`, `holes`), nothing written |
| `engine.colour_mask.to_layer(chunk, result, layer=None, replace=True)` | the mask as polygons of a layer of free drawings (default `Maschera colore N`), heights from the DEM; an earlier mask of the layer replaced, drawings by hand kept; the ids |
| `engine.colour_mask.union(chunk, layer)` | the union of the polygons of a layer in the current world of the chunk (shapely) |
| `engine.water.level_from_edge(chunk, water, progress=None)` | the water level from its edge: `water` a polygon, a list of them, an `HsvRange` or a layer name; the DEM read on the land side 2 and 4 cells from the outline, the median of `2 z2 - z4`: `level`, `spread` (NMAD), `p10`, `p90`, `edge_cells`, `slope_bias`; nothing written |
| `engine.water.set_level(chunk, level, source="hand", n=1.34, **info)` / `water.level_of(chunk)` | the level kept in `chunk.meta["water"]` (stamped with the transform); the level in the current world of the chunk (`level`, `n`, `source`, `spread`) or None |
| `engine.water.correct_cloud(chunk, n=None, rebuild_dem=False, progress=None)` | the dense cloud below the level corrected (`z' = L - n (L - z)`, paraxial) as a new version, the cloud before kept; `rebuild_dem` a new version of the DEM too |
| `engine.mosaic.build(doc, chunks, product="orthomosaic", areas=None, resolution=None, background="faded", name=None, progress=None)` | the orthophotos (or `product="dem"`) of `chunks` (in their order of priority) merged in the system of the first: `areas` `[(chunk, polygon)]` win over the list inside them, `background` `"faded"` or `"none"` outside them; each source placed through the transform it was built in; files in `<project>.ppg.files/mosaics/<id>/` (`mosaic.tif`, `sources.tif`, `areas.gpkg`, `mosaic.json`), the record appended to `doc.meta["mosaics"]` and returned (the document not saved) |
| `engine.mosaic.mosaics_of(doc)` / `record_of(doc, id)` / `remove(doc, id, delete_files=True)` | the merged products; one; one taken out (its folder deleted, or kept with `delete_files=False`) |
| `engine.mosaic.is_stale(doc, record)` / `source_at(doc, id, x, y)` / `read_areas(doc, path, system)` | the chunks to merge again (moved, source rebuilt, gone); the chunk a cell comes from; the areas of a GeoPackage (attribute `chunk`, optional `priority`) |
| `core.removal.MosaicRemoval(doc, ids)` | merged products taken out with their folders put aside, as the window does (`apply`, `undo`, `redo`; `MosaicRemoval.added(doc, ids)` undoes a build) |
| `ppg mask colour project.ppg CHUNK (--hue A,B [--sat A,B] [--val A,B] \| --sample X,Y [--radius R]) [--opening M] [--holes] [--all] [--min-area A] [--margin M] [--layer NAME]` | command line: the mask as a layer of free drawings |
| `ppg water level project.ppg CHUNK (--set Z \| --layer NAME \| --hue A,B [--sat A,B] [--val A,B] \| --sample X,Y) [--n N \| --sea \| --fresh]` / `ppg water correct project.ppg CHUNK [--n N] [--dem]` / `ppg water show project.ppg CHUNK` | command line: the level by hand or from the edge of the water; the dense cloud corrected (a new version); the level now |
| `ppg mosaic build project.ppg --chunks A,B[,C] [--dem] [--areas FILE.gpkg] [--resolution R] [--background faded\|none] [--name N]` / `ppg mosaic list project.ppg [--json]` / `ppg mosaic remove project.ppg ID` | command line: a merged product built (the chunks placed through their stamp and the tilted ones noted); listed with the chunks to merge again; removed with its files |
| `engine.water.basin(name, level=None, n=1.34, polygon=None, shore=None)` / `water.set_basins(chunk, basins)` / `water.basins_of(chunk)` | basins of water with their own level (or a plane fitted to shoreline points, `shore`), factor and polygon (shapely, WKT, a ring; None: everywhere else), stamped and moved with the chunk; `set_basins(chunk, [])` back to the single level |
| `engine.water.plane_from_shore(points)` / `water.surface_at(chunk, xy, owner=False)` | the plane of the water through shoreline points (`level`, `a`, `b`, `x0`, `y0`, residuals, `rmse`, `tilt_deg`); the level and the factor at world points (NaN where no basin) |
| `engine.water.control_points(chunk, markers=None, points=None, source="dem")` / `water.estimate_factor(chunk, controls, fit_level=False, basin_name=None)` / `water.apply_factor(chunk, fit)` | control points of known true height (markers triangulated through the water, or rows read on the DEM or the cloud); the effective factor by least squares (and the level with `fit_level`) with the residual of every point; the factor stored on the chunk or its basin |
| `engine.water.read_table(path)` / `water.apply_table(doc, rows)` | levels and factors per chunk or per survey date (CSV `chunk`/`date`, `level`, `n`) |
| `engine.model_merge.merge_models(doc, chunks, label=None, reference=None, colour="none", match_distance=None, remove_overlaps=False, priority=None, overlap_distance=None, pages="keep", page_size=8192, max_page=None, progress=None)` / `Document.merge_models(chunks, ...)` | the models of `chunks` as one textured model of a new chunk (frame of the first; pages kept or repacked; colours matched by `gain` or `lab` on the overlaps; overlapped faces removed by priority; openings left open; the source chunk of every face as its group): `(chunk, report)` |
| `engine.texture_ortho.build_orthomosaic(chunk, resolution=None, supersample=None, bounds=None, out_path=None)` / `Chunk.build_orthomosaic(..., texture=None, supersample=None)` | the orthophoto from the texture of the model, tile by tile (any size); `texture=None` chooses it when the chunk has no aligned photo; `engine.elevation.build_elevation(..., texture=None)` the same for elevations |
| `Chunk.export_model(path, groups="none", labels=None, max_texture=None)` / `io.exports.face_groups(mesh, groups)` / `io.exports.components(faces)` | OBJ with groups `source` (kept with the model), `component` (connected pieces) or a label per face, `usemtl` per page; texture pages reduced to `max_texture`; `MeshData.groups`, `group_names`, `set_groups` keep the groups in the PLY |
| `ppg water basin project.ppg CHUNK --name N (--level Z \| --shore X,Y,Z;...) [--polygon WKT \| --layer NAME] [--n N]` / `--clear` / `ppg water factor project.ppg CHUNK (--points CSV \| --markers A,B) [--source dem\|cloud] [--basin N] [--fit-level] [--apply]` / `ppg water table project.ppg CSV` | command line: basins, the factor from control points, levels per chunk or date |
| `ppg merge-models project.ppg A B [C] [--colour none\|gain\|lab] [--reference C] [--remove-overlaps] [--priority A,B] [--overlap-distance M] [--pages keep\|repack] [--page-size PX] [--max-page PX] [--label L]` / `ppg ortho project.ppg [--texture\|--photos] [--supersample K]` / `ppg export project.ppg --model m.obj [--groups source\|component\|none] [--labels FILE] [--max-texture PX]` | command line: merged model, orthophoto from the texture, OBJ with groups |

## Orienting a local chunk

A chunk in a local system (no coordinates of the world: an object, a survey without GNSS or
targets) can be levelled and oriented by hand: three points or a plane become the horizontal,
A->B (or the current x) the x axis, A the origin at a chosen height, and a typed distance A-B
the scale. Everything kept in the coordinates of the chunk follows the motion (drawings, spot
heights, sections, elevations with their drawings, proxies, the region, patches, the typed
references of markers and photos); the DEM, the orthomosaic and the rasters on a grid are
stamped stale (to build again). Three orientation markers (*Orientamento A/B/C*, with
references in the new system) keep the frame through a new alignment.

| Call | Description |
| --- | --- |
| `engine.orient.orient(chunk, points=None, markers=None, plane_xyz=None, toward=None, x_along_ab=True, quota=0.0, origin_xy=(0, 0), distance=None, flip=False, M=None, move_aligned=True, dry_run=False)` | orients `chunk`; returns `M`, `describe` (`tilt_deg`, `tilt_direction_deg`, `heading_deg`, `translation`, `scale`), `moved` (counts per store), `stale`, `aligned` / `aligned_left`, `kept`, `sent_out`, `weak_markers`, `cameras_replaced`, `bar_dropped`, `plugins_unaware`, and `state` to undo it |
| `chunk.orient(M=None, **kw)` | the same on the chunk; with `M` (a 4x4 similarity, e.g. computed by a plugin) the motion is applied as it is and the orientation markers are placed on points of the model (`engine.orient.third_point`) |
| `engine.orient.undo(chunk, result)` | everything put back as before the orientation, the earlier orientation markers included |
| `engine.orient.points_in_plan(chunk, polygon)` | the points (dense cloud, else model vertices, else tie points; chunk coordinates) inside a plan polygon: the `plane_xyz` of a plane |
| `engine.orient.toward_cameras(chunk, xyz)` | the median of the aligned photos' centres: the side the plane is seen from (`toward`) |
| `engine.orient.on_transform_changed(callback, keys=())` | `callback(chunk, M)` after each motion of a chunk (and its undo); returns the function that stops it |
| `ppg orient project.ppg --points "xA,yA,zA;xB,yB,zB[;xC,yC,zC]" \| --markers "A,B[,C]" \| --plane-from POLYGON [--points "xA,yA,zA;xB,yB,zB"] [--x-kept] [--quota Z] [--origin X,Y] [--distance L] [--flip] [--no-aligned] [--chunk C] [--dry-run]` | command line: prints tilt, its direction, heading, translation, scale, what moved, the stale products, the aligned chunks, what stays as it was and what left the program; saves unless `--dry-run`; a refusal exits with code 1 and its reason |

Refusals (`engine.orient.OrientRefused`, `reason`, `names`): `crs` (the chunk is in a system
of the world: use markers with coordinates), `markers` (three or more control markers with
typed coordinates give the orientation), `aligned_to` (orient the reference chunk: the
chunks aligned to it follow), `scalebars` (control scale bars give the scale), `points`,
`collinear`, `plane_points`, `plane_rough`, `nan`. Photo positions typed in the local system
are carried by the motion and the orientation markers take their place in the fit of the
transform (`cameras_replaced`). Data of plugins in `chunk.meta` is moved only by the plugins
that listen (`on_transform_changed` with their `keys`); the others are listed in
`plugins_unaware`.

## Free drawings

Lines, polygons and points drawn on the model (in the 3D view, or on the plan and the elevations of
the 2D view with the height of the DEM or of the relief) as general features in user layers: not
units of PyArchInit. They are kept in `chunk.meta["drawings"]` in the coordinates of the chunk
and follow every change of its transform made inside the program; lengths and areas are computed,
not stored.

| Call | Description |
| --- | --- |
| `core.free_drawings.features(chunk, layer=None)` | the drawings (copies): `id`, `layer`, `kind` (line, polygon, point), `name`, `xyz`, `attributes`, `created`, `modified`, `colour` when it has one |
| `core.free_drawings.layers(chunk)` | the layers (`name`, `colour`, `visible`), "Disegni 3D" first |
| `core.free_drawings.add(chunk, kind, xyz, layer="Disegni 3D", name="", attributes=None, colour=None, id=None)` | a new drawing; returns its record |
| `core.free_drawings.update(chunk, fid, **fields)` | `layer`, `name`, `xyz`, `attributes`, `colour` (None: the layer's) changed |
| `core.free_drawings.remove(chunk, fids)` | drawings taken away; returns how many |
| `core.free_drawings.set_layer(chunk, name, colour=None, visible=None, rename=None)` | a layer added, coloured, shown or hidden, renamed |
| `archaeo.measures.feature_measures(rec, model=None, toward=None)` | line: `length_3d`, `length_plan`, `dz`; polygon: `perimeter_3d`, `area_3d`, `area_plan`, `slope`, `aspect`, `model_surface` with a model; point: `z` |
| `io.free_drawings.export(chunk, path, fmt=None, layer=None)` | DXF 3D, GeoPackage with Z, GeoJSON or CSV of the vertices (by the suffix) |
| `io.free_drawings.read(path)` | the drawings of a GeoPackage, GeoJSON or DXF |
| `io.free_drawings.import_features(chunk, path, layer=None)` | added to the chunk; returns `added`, `dem_z`, `skipped`, `holes_dropped` |
| `ppg drawings3d project.ppg list [--layer L] [--chunk C]` | command line: one row per drawing (id, layer, kind, name, vertices, 3D length, 3D area) |
| `ppg drawings3d project.ppg export --out FILE [--format dxf\|gpkg\|geojson\|csv] [--layer L] [--chunk C]` | the drawings written to a file; the project is not saved |
| `ppg drawings3d project.ppg import FILE [--layer L] [--chunk C]` | a GeoPackage, GeoJSON or DXF imported; the project is saved |

A file without heights takes them from the DEM (a vertex outside it the height interpolated
along the drawing; a drawing with no vertex on the DEM is skipped); the layer comes from
`--layer`, else from the file's `layer` column, else from the name of the file; an identity
already in the chunk gets a new one. A polygon keeps its outline only: its holes are counted.

## A drawing classified by orientation

The engine of [*Classifica un disegno*](gui/drawing.md#a-drawing-classified-by-orientation) (application 1.7.7,
`engine/orient_lines.py`): 2-D polylines in one plane sorted by their direction to an axis. The program never names
the elements; the Shipwreck and Masonry plugins give them their meaning. Errors are `OrientLinesError` (a
`ValueError`) with the message in English (`str()`) and in Italian (`.italian`).

| Call | Description |
| --- | --- |
| `engine.orient_lines.DEFAULTS` | the parameters: `simplify` 0.01 m, `min_length` 0.05 m, `along_deg` 15, `across_deg` 15, `join_deg` 5, `join_offset` 0.02 m, `join_gap` 0.10 m, `across_bin` 0.10 m, `pair_deg` 5, `pair_min` 0.02 m, `pair_max` 0.50 m, `pair_overlap` 0.5 (the twelve of the plan); `EXTRA_DEFAULTS`: `pair_isolation` 1.5 (1: the nearest line is enough, 0: nearest first) |
| `engine.orient_lines.lines_from_layer(chunk, layer)` | the lines and polygons of a layer of free drawings, `(n, 2)` arrays of world x, y in the current world of the chunk; a polygon as its ring closed |
| `engine.orient_lines.lines_from_elevation(chunk, eid, units=True)` | the drawings of an elevation in its `(u, v)`: its lines and, with `units`, the rings of its units (the stones left out) |
| `engine.orient_lines.lines_from_file(path, chunk=None)` | the lines and polygons of a GeoPackage, GeoJSON or DXF; with `chunk` put in its system as the import of free drawings does (refused when they cannot be), without as the file has them (an elevation's `(u, v)`) |
| `engine.orient_lines.elevation_axis(chunk, eid)` | the horizontal of a flat elevation on the plan, `((x1, y1), (x2, y2))` one metre apart |
| `engine.orient_lines.classify(lines, axis, params=None, frame=None)` | a `Classification`: `axis`, `params`, `segments`, `elements`, `frame` (None for a plan, the elevation's id); refused for an axis shorter than 1e-6, no line, a parameter out of range |
| `Classification.counts()` / `.to_dict()` / `.plate(path, size=(2000, 1400), language="it", names=None)` | elements per group (`along`, `across`, `pair_along`, `pair_across`, `other`); JSON-ready; the check plate as PNG or SVG (`names`: text written instead of an element's id) |
| `engine.orient_lines.to_layers(chunk, result, prefix="Classificato")` | the elements of a plan drawing as free drawings, one layer per group, with the heights of the DEM and the attributes `gruppo`, `elemento`, `angolo`, `larghezza`; `{layer: count}` |
| `ppg classify-lines project.ppg CHUNK (--layer NAME \| --file F \| --elevation ID) (--axis X1,Y1,X2,Y2 \| --axis-from ID) [--param name=value ...] [--plate out.png] [--json out.json] [--layers]` | command line: the counts per group; the plate, the JSON, the layers (the project saved only with `--layers`) |

A `Segment` is one straight piece: `id`, `source` (the index of its line), `p0`, `p1`, `length`, `angle` (degrees
from the axis, -90 to 90), `s0`, `s1` (positions along the axis), `t` (signed offset across it, positive on the
left), `group`. An `Element` is what a plugin reads: `id`, `group`, `segments`, `geometry` (a shapely LineString, or a
Polygon for a pair, in the plane of the input), `position` (along the axis), `side` (-1, 0, 1), `width` (of a pair),
`angle`, `offset` (across the axis), `length`.

The pieces of one drawn line stay one line. Separate pieces are joined when their angle, sideways offset and gap are
within `join_deg`, `join_offset` and `join_gap`; a line drawn out and back over itself is two. Pairs: first the two
sides of one closed polygon (its other edges inside the pair are part of it, never paired with a loose line); then a line closer than `pair_min` and `join_offset` to another (drawn twice, a shared
edge) counts once with it; then loose lines, nearest first, when each is the nearest of the other and the next line of
the same group beside each is at least `pair_isolation` (1.5) times farther, so that evenly spaced lines are not
paired. The across lines left are joined when they are on the same side, within `across_bin` of each other along the
axis and end to end.

## Products from chosen point classes

The classes of the dense cloud (rules, lasso, trained classifier or stratigraphic units)
choose what goes into the products. Noise (`NOISE_CLASSES` = 7, 18) never makes a DEM or a mesh.

| Call | Description |
| --- | --- |
| `chunk.point_classes()` | points per class of the dense cloud, reading only its class column (`PointCloud.read_class_counts(path)`) |
| `chunk.build_dem(..., classes=[2])` | DEM from these classes only: `[2]` gives a terrain model (DTM) without vegetation, people or tools; `meta["dem"]["classes"]` |
| `chunk.build_orthomosaic(..., hide_classes=[3, 71])` | transparent where the visible surface is of these classes; `meta["orthomosaic"]["hidden_classes"]` |
| `chunk.build_model(source="point_cloud", ..., classes=[2, 64])` | mesh from these classes (the surface closes over what is left out); only with the dense cloud as source; `meta["model"]["classes"]` |
| `sections.section(chunk, p1, p2, source=, classes=)` | a section through the dense cloud or the model, limited to these classes |
| `sections.sections_along(..., classes=)` | cross sections perpendicular to a baseline, with the same class filter |
| `sections.plan_slice(chunk, z, classes=)` | a horizontal slice of the model at height `z`, with the same class filter |
| `sections.export_plan_slices(chunk, folder, start, end, step, classes=, overwrite=False)` | horizontal slices in series, one DXF per height; returns `files` (height, path), `empty`, the heights with nothing to cut, and `removed`, their old files; `FileExistsError` when the folder holds its files of these heights and `overwrite` is false, and always when a file of such a name is not of this chunk |
| `chunk.export_point_cloud(path, classes=[64])` | only these classes (LAS keeps the class codes) |
| `PointCloud.class_mask(classes=None, exclude=())` | boolean mask of the points to use |
| `classify.classify_by_units(chunk, units, base_code=100, keep_manual=True)` | one class per stratigraphic unit (`unit_class_name`: `US 12 (area 1)`), points on the edge included; returns a row per unit |
| `classify.units_table_csv(rows, path)` | writes the rows of `classify_by_units` to a CSV (semicolons) |

**`chunk.build_dem(..., classes=[2])`** interpolates the gaps under what is left out.

**`chunk.build_orthomosaic(..., hide_classes=[3, 71])`** takes as visible surface the highest dense
point, gridded at the point spacing and widened by one cell;
`engine.ortho.hidden_cells(chunk, origin, shape, resolution, classes)` gives those cells.

**`sections.section(...)`**, `sections_along` and `plan_slice` with `classes=` take, from the dense
cloud, only the points of these classes; from the model, only the stretches of the cut whose middle
is nearest to a point of these classes and whose ends lie on such points (not the parts the mesh
interpolates over what is left out).

**`classify.classify_by_units(...)`** takes free codes from 100 and gives the same code when run
again (the old extent goes back to 1); it returns per unit `name`, `code`, `sito`, `area_s`, `us`,
`points`, `area_m2` (plan, of the polygons), `z_min`, `z_mean`, `z_max`.

Command line: `ppg dem scavo.ppg --classes 2`, `ppg ortho scavo.ppg --hide-classes 3,71`,
`ppg mesh scavo.ppg --classes 2,64`, `ppg section scavo.ppg x1 y1 x2 y2 --classes 2`,
`ppg export scavo.ppg --cloud muri.las --classes 64`,
`ppg classify-units scavo.ppg [--pyarchinit-site SITO] [--csv us.csv] [--no-keep-manual]`
(the units drawn in the project, or the US polygons of a PyArchInit site).

## Versions of the products

`core.versions` keeps earlier results of the dense cloud, the model, the DEM and the
orthomosaic to compare them. The *active* version is the product every tool uses (the usual
files of the chunk); kept versions are in `versions/<product>/<id>/` inside the chunk folder,
listed in `chunk.meta["versions"]` with name, date and the parameters they were built with.

| Call | Description |
| --- | --- |
| `versions.keep_active(chunk, product, move=False)` | puts the active version among the kept ones; returns the entry |
| `versions.restore(chunk, product, entry)` | undoes a `keep_active(move=True)` (a build that failed) |
| `versions.keep_during(chunk)` | context: the products written again inside are kept first (a script, for *Edit > Undo*) |
| `versions.set_active_name(chunk, product, name)` | names the active version (by default `DEM del 16/10 11:20 (classi 2)`) |
| `versions.active_info(chunk, product)` | name and date of the active version |
| `versions.versions(chunk, product)` | the kept versions |
| `versions.version_file(chunk, product, id)` | the main file of a kept version |
| `versions.activate(chunk, product, id)` | makes a kept version active; the active one is kept in its place |
| `versions.rename(chunk, product, id_or_None, name)` | renames a kept version (`None`: the active one) |
| `versions.delete(chunk, product, id)` | deletes a kept version and its files |
| `versions.dem_difference(chunk, id, out=None)` | active DEM minus a kept one, on the grid of the active one (GeoTIFF float32) |

**`versions.keep_active(...)`** copies the active version, or moves it with `move` when its files
are inside the chunk folder: a file of another program is always copied.

**`versions.dem_difference(...)`**: surface minus terrain = height of walls and vegetation, after
minus before = excavated depth.

`chunk.build_depth_maps(..., skip_unreadable=True)` leaves out photos that cannot be read
(`chunk.unreadable_photos()`: missing, empty placeholders of files kept online only, not
images); without it they raise `engine.visibility.UnreadablePhotos` (also importable from
`engine.dense`). `build_texture` and `build_orthomosaic` take the same option;
`chunk.relink_photos(folder, only_unreadable=False, cameras=None)` points the photos (all, or `cameras`) to the
files with the same names in another folder (COLMAP then reads them from their common folder, or from a folder of
links when they are split, `engine.sfm.photo_folder`); `chunk.set_photo_path(camera, path)` reads one photo from
another file of any name (FileNotFoundError when missing or empty, ValueError when its size is not its sensor's; for
a developed raw, `path` is the raw file). `chunk.missing_photos(cameras=None)`: the enabled cameras whose file is
missing or empty, looked at without reading the photos (what a project just opened reports). `camera.path` is
absolute in memory; the project file stores it relative to the project file when the photo is on the same volume
(`./foto/...`, `./../foto/...`, POSIX separators, with the absolute path beside it in `path_abs`, `raw_path_abs`
and the chunk's `image_root_abs`, read when the relative one leads nowhere) and absolute otherwise (`core.paths.portable`,
`core.paths.resolve`; `core.paths.same_volume` decides, `windows_same_volume` for drives and shares). The COLMAP model written
from imported poses refers only to points with two observations; `engine.sfm.repair_reconstruction(chunk)`
fixes models written by earlier versions (done before the depth maps and the camera optimisation).

## Confidence, cleaning and cropping

| Call | Description |
| --- | --- |
| `chunk.compute_confidence("point_cloud" or "model", tol=0.01)` | depth maps agreeing on each point or vertex, stored as the `confidence` property of the PLY; returns the statistics |
| `engine.confidence.depth_map_support(chunk, points, tol, abs_tol=None)` | the same count for any points of the internal frame |
| `chunk.clean_point_cloud(min_confidence=, remove_classes=, statistical=(k, std), sparse=(radius, n), groups=(distance, n), color=((r, g, b), tol))` | removes what `engine.cleaning.point_filters` selects (distances 0 = automatic from the point spacing); returns the counts per filter |
| `chunk.clean_model(min_confidence=, min_component=, max_edge=, repair=True, fill_holes=, smooth=, target_faces=)` | model cleaning (`engine.cleaning.face_filters` for the counts) |
| `chunk.clean_tie_points(max_reprojection_error=, min_image_count=, max_reconstruction_uncertainty=, max_projection_accuracy=, optimize=False)` | gradual selection (`engine.tiepoints.tie_point_metrics`, `select_tie_points`, `remove_tie_points`) |
| `engine.cleaning.delete_points(chunk, mask, keep_selected=False)` | Metashape's delete / crop selection on the dense cloud |
| `engine.cleaning.delete_faces(...)` | the same on the faces of the model |
| `chunk.export_dem(path, region=)` | the DEM cut by a polygon in the chunk CRS |
| `chunk.export_orthomosaic(path, region=)` | the orthomosaic cut by a polygon |
| `chunk.export_model(path, region=, zmin=, zmax=)` | the model cut by a polygon and between two heights |
| `chunk.export_point_cloud(path, region=, zmin=, zmax=)` | the dense cloud cut by a polygon and between two heights |
| `chunk.crop_dem(region)` | the same cut, written in the project |
| `chunk.crop_orthomosaic(region)` | the same for the orthomosaic |
| `chunk.crop_model(region, zmin, zmax)` | the same for the model |
| `chunk.crop_point_cloud(region=)` | the same for the dense cloud |
| `chunk.build_orthomosaic(..., workers=None, max_angle=None)` | the orthomosaic tile by tile, the tiles in parallel |

**`chunk.compute_confidence(...)`** counts the depth maps that agree within `tol` of the distance
(half an edge for a vertex); the count is also an extra bytes dimension of LAS exports.

**`chunk.export_dem(path, region=)`** and the other exports take the region as an `(N, 2)` ring, a
box, WKT, GeoJSON or a shapely geometry (`engine.crop.as_polygon`).

**`chunk.crop_dem(region)`** and the other crops never overwrite a product that is a file of another
program (`chunk.own_product_path`).

**`chunk.build_orthomosaic(..., workers=None, max_angle=None)`** builds the orthomosaic tile by tile
(the surface read one window at a time, every tile written at once, overviews at the end): any
size, the tiles in parallel; every cell takes the best of the photos that frame it (the four best
are tried in turn against occlusions), so the choice never depends on the tile around it; cells
that every photo sees from further than `max_angle` degrees from the vertical stay transparent.
Without `max_angle` the limit is the one of the survey (`engine.ortho.default_max_angle(chunk)`): 75
degrees for a flight that looks down (`engine.dense.looks_down`: the positions of the photos span the
site and the median of the camera axes is within 30 degrees of the vertical), whose few oblique photos
see the ground beyond the nadir block at 70-75 degrees over the heights of their own depth maps; 70
degrees for everything else (an orbit around a tower, photos from the ground, a trench), where a more
grazing view only stretches the photo over the surface. The dialog shows the limit of the chunk; an
angle that is given (API, `ppg ortho --max-angle`, the dialog) is always the one used.

## Seamless orthomosaic and colour correction

| Call | Description |
| --- | --- |
| `chunk.build_orthomosaic(..., blending="mosaic", blend_sigma=8.0)` | how the photos are blended: `mosaic`, `disabled` (one photo per cell) or `average` |
| `chunk.calibrate_colours(vignetting=True, samples=20000)` | exposure gain of every photo (per channel) and vignetting of every lens, stored in `chunk.meta["colour"]` |
| `engine.colour.estimate(chunk)` | the same measurement as a module function |
| `build_orthomosaic(colour_correction=None)` | None: the calibration of the chunk if there is one; True: measured first when missing; False: none |
| `build_texture(colour_correction=None)` | the same option for the texture |
| `build_orthomosaic(tone_sigma=128.0)` | `mosaic`: the tone of the photos levelled over this many cells (Gaussian sigma) under the seams; 0 = off |
| `build_orthomosaic(ghosting=False)` | with `True`, people and vehicles seen by a few photos are left out |
| `build_orthomosaic(fill_holes=False)` | holes of at most 100 cells that no photo sees filled from their edges (`cv2.inpaint`, the cells of the same group only); larger holes stay transparent |

**`chunk.build_orthomosaic(..., blending="mosaic", blend_sigma=8.0)`**: `mosaic` takes the details
of every cell from its best photo, the low frequencies blended across the seams over a few
`blend_sigma` cells (Gaussian), so different exposures leave no edge and nothing is blurred;
`disabled`: one photo per cell; `average`: every photo weighted by how well it sees the cell. A
patch never changes the pixels around it: outside the patches the weights come from the photos the
cells would take without any patch, inside a patch from its own cells (`engine.ortho._blend`).

**`build_orthomosaic(..., tone_sigma=128.0)`**: under the seams the mosaic levels the tone of the
photos over `tone_sigma` cells (1.4 m at 1.09 cm/px, 13 cm at 1 mm/px). After the colour
calibration photos can still differ by 5-8 % in places (the sun moving during the flight, photos
with few observations); blended over `blend_sigma` alone such a step is a sharp straight edge on the
orthophoto seen from afar. On a coarse grid aligned to the whole orthomosaic (a point every 16 cells)
every photo is compared with the photo the mosaic takes at each point, the log ratio smoothed where
it sees the surface (samples black or blown in the photo as taken, or more than 35 % off the
mosaic - a shadow that moved, a vehicle - left out); the photos are brought to the tone of the
photos taken around them, weighted as the fine band weights them, and the gain is interpolated at
the cells, fading where a photo sees little. Away from the seams nothing changes, the details stay
those of the photo of the cell, and two tiles give the same gain at the same cell (the photos of the
coarse points are looked for over all their heights). Only the seamless mosaic of colours is
levelled: never `disabled`, `average` or the values of a float source (reflectance, temperatures).
The cells of a patch take the gain of their photo as the others do, and the gains do not depend on
the patches: a patch drawn with the photo the mosaic takes there leaves no outline.
`chunk.meta["orthomosaic"]["tone_sigma"]` keeps the width (an orthomosaic made before it has none:
not levelled, and its patches are redrawn so). Command line: `ppg ortho scavo.ppg
--tone-width 1.5` (metres; `0` = off). On the synthetic trench with the gains left 5-8 % wrong the
steps of the seams halve and the low frequencies come five times closer to the scene; a tile takes
18 % more time there, about 10 % more on a real survey of 1043 photos at 1.09 cm/px.

**`chunk.calibrate_colours(...)`** fits the vignetting as `v(r) = b1 r^2 + b2 r^4 + b3 r^6` on the
radius over the half diagonal, from surface points seen by several photos, least squares on all
the observations at once (`scipy.sparse.linalg.lsqr`, outliers left out between rounds);
`chunk.meta["colour"]` keeps the result with the colour scatter before/after (`rms_before`,
`rms_after`: the scatter of the log colours of a point among the photos that see it, on the same
observations). The points are those of the cloud plus as many spread evenly over the DEM (the mesh
without a DEM), so that the photos at the edges of the block are measured too. Only the differences
between the photos are measured: the common exposure is set so that the mosaic keeps the tone of
the photos (the middle half of the corrections of the photo each point of the surface takes its
colour from is zero on average). A photo with fewer than 50 observations takes the exposure of its
four nearest measured photos (`from_neighbours` lists them); the falloff of a lens is fitted only
when its observations span enough of the radius, and is held constant beyond the radius it was
measured to (`vignetting_radius`). A calibration that does not lower the scatter by at least 2 % is
not applied: `applied` is `False`, the gains are empty and the orthomosaic and the texture use the
photos as they are.

**`build_orthomosaic(colour_correction=None)`** and `build_texture` apply the correction
(`engine.colour.Correction.correct(cam, image)`) as the photos are read.

**`build_orthomosaic(ghosting=False)`**: where three or more of the candidate photos see a cell, the
best one that agrees with their median colour (within 30 levels) is taken.

## Image quality and video

| Call | Description |
| --- | --- |
| `engine.quality.estimate_quality(chunk, cams=None)` | sharpness of every photo relative to the sharpest of the chunk (0-1, `camera.meta["quality"]`) |
| `engine.quality.low_quality(chunk, threshold=0.5)` | the blurred photos |
| `engine.quality.sharpness(image)` | the measure alone |
| `engine.video.add_video(chunk, video, folder=None, srt=None, overlap=0.7, every=None, max_frames=None)` | frames of a video added as photos, a new one as the view moves or one every `every` seconds |
| `engine.video.extract_frames(video, folder, ...)` | the frames alone, written as files |
| `engine.video.read_srt(path)` | the positions of a DJI `.SRT` track |
| `engine.video.position_at(track, t)` | the position of the track at a time, interpolated |

**`engine.quality.estimate_quality(...)`** measures, per cell of a 6 x 6 grid with texture, the
finest detail over the detail a few pixels wide, along x and y, the lower of the two (motion blur
in one direction counts), 80th percentile of the cells; independent of how much texture the scene
has.

**`engine.video.add_video(...)`** adds a new frame when the view has moved by `1 - overlap` of its
width (median shift of ORB matches, a frame with too few matches only counts when sharp), the
sharpest in the next 0.4 s; or one every `every` seconds. The DJI `.SRT` beside the video
(`[latitude] [longitude] [abs_alt]`, `GPS(lon,lat,alt)` or `GPS (lon, lat, alt)`) gives every frame
its position (EPSG:4326, interpolated in time).

## Fisheye lenses and 360-degree photos

| Call | Description |
| --- | --- |
| `chunk.add_photos(...)` | a fisheye lens gets an `OPENCV_FISHEYE` sensor (Kannala-Brandt: `fx, fy, cx, cy, k1-k4`) |
| `chunk.set_sensor_model(sensor_key, model)` | another camera model for a sensor (`OPENCV`, `OPENCV_FISHEYE`, `FULL_OPENCV`, `PINHOLE`, any COLMAP model): focal length and principal point kept, distortion reset; align again after it |
| `engine.panorama.add_panoramas(chunk, paths, size=None, fov=100, faces=None)` | equirectangular photos become the faces of a cube: pinhole photos with one fixed `PINHOLE` sensor |
| alignment | the faces of every panorama are one frame of a COLMAP rig (`engine.panorama.rig_configs`) |
| `engine.panorama.split_panorama(path, folder=None, size=None, fov=100, faces=None)` | the faces of one panorama alone, written as files |
| `engine.panorama.face_maps(...)` | the `cv2.remap` maps of a face |
| `engine.panorama.face_rotation(yaw, pitch)` | the rotation from a face camera to the panorama frame |

**`chunk.add_photos(...)`** recognises a lens whose EXIF name says fisheye (`LensModel`, or the
camera model), or a 35 mm equivalent focal length up to 15 mm; the sensor is aligned with one focal
length (`RADIAL_FISHEYE`) unless a calibration says otherwise. Projections far from the axis are no
longer cut at the pinhole frame.

**Focal length of the photos** (`Sensor.focal_source`): from the 35 mm equivalent of the EXIF (`exif`),
else from the focal length in mm over the pixel size of the sensor (`FocalPlaneXResolution`, `exif_mm`;
`io.exif.focal_px(info)`); photos that say neither start from a guess, `core.camera.FOCAL_GUESS` (0.85
times the longer side, a 31 mm lens on a 35 mm camera: phones and drones are wider, COLMAP's 1.2 was
too long for them), `focal_source = "guess"` (`Sensor.focal_guessed`), a warning in the log and a line
in the report. When the alignment from the guess places less than 90% of the photos it is run again
from 0.75 and 1.4 times it (`engine.sfm.GUESSED_FOCAL_STARTS`) and the one that places the most is kept
(`chunk.meta["sfm"]["focal_guess"]`); after the alignment the focal length is `aligned`.

**`engine.panorama.add_panoramas(...)`** takes equirectangular photos (width twice the height; others
left out) and writes the faces of a cube (`front`, `right`, `back`, `left`, `up`, `down`, or the ones
in `faces`): pinhole photos of `fov` degrees (more than 90: neighbouring faces overlap), `size` px a
side (default: the resolution of the panorama in their centre), in `facce_360/<face>/<panorama>.jpg`
beside the panoramas, one fixed `PINHOLE` sensor; `camera.meta["panorama"]`, `meta["face"]`; the GPS
of the panorama is the reference of its faces.

**alignment**: a rig per `facce_360` folder, faces at their known rotation, no translation: they
keep one centre and their relative rotation, their calibration is not refined (also in
`optimize_cameras`), pairs of faces of the same panorama are not matched. Depth maps pair a face
with faces of other panoramas looking up to 50 degrees away (the panoramas are turned anyhow).

## PyArchInit media

`PyArchInit.us_media(sito, area, us, unita_tipo=None)` and `site_media(sito)`: the media linked to a
stratigraphic unit or a site (`media_to_entity_table`), each with `id_media`, `filename`, `filetype`,
`mediatype`, `descrizione` and the full paths of the original (`path`), the thumbnail (`thumb`) and the
resized copy (`resize`) - None where the file is not on this computer or on a remote store.

## Meshes of other programs and cutting the model

| Call | Description |
| --- | --- |
| `chunk.import_model(path, frame="world", offset=None, scale=1.0, up="auto", crs=None, keep=True, name=None)` | a mesh (OBJ, PLY, GLB/glTF, STL, OFF...) as the model of the chunk, with its colours and texture; the current model kept as a version |
| `io.mesh_import.import_model_chunk(doc, path, label=None, **kw)` | the same in a new chunk, removed again if the import fails; returns `(chunk, report)` |
| `io.mesh_import.read_mesh_file(path)` | the mesh of a file in its own coordinates: positions, faces, colours, texture coordinates per face corner, pages |
| `chunk.cut_model(point, normal, keep="above", thickness=None, step=None, count=None, out=None, as_version=True)` | cut the model with a world plane: one side or a slice as the model or a file, both sides or a series of slices as files |
| `engine.mesh_cut.horizontal(z)`, `vertical(a, b)`, `through_points(p1, p2, p3)`, `dipping(point, dip_direction, dip)` | planes as `(point, normal)` in world coordinates |
| `engine.mesh_cut.clip(mesh, point, normal, keep, cap=False)`, `slab(...)`, `series(...)` | the cuts on a `MeshData` in the frame of the plane; `cap`: closed solids closed on the plane |
| `engine.mesh_cut.close_cut(mesh, point, inward)` | fills the loops a cut opened: outlines less the hollows inside them, each solid on its own vertices |

**`chunk.import_model(...)`**: `frame="world"` reads the file in the coordinate system of the chunk
(scaled by `scale`, then shifted by `offset`); `frame="internal"` in the internal frame of the chunk
(its `model.ply` edited elsewhere). `up="auto"` turns glTF files from Y-up to Z-up; the GLB written by
this program gets its origin from the JSON file beside it. A chunk without photos, products or
reference takes the coordinates of the mesh: its internal frame starts at a round origin under it,
and `crs` names its coordinate system. Every object of the file joins one mesh, every texture image
becomes a page (`model_texture.jpg`, `model_texture_1.jpg`, ...), vertices at the same position are
joined, the vertex colours of a textured mesh are read from the texture. The report gives vertices,
faces, pages, `distance` from the data of the chunk in metres (0 when they overlap) and `kept` (the
version kept). CLI: `ppg import-model`.

**`chunk.cut_model(...)`**: `keep` "above" is the side the normal points to (for `vertical(a, b)` the
left of the walker from a to b), "below" the other, "slab" the slice of `thickness` around the plane;
without `out` the part becomes the model (the previous one kept as a version), with `out` (.ply or
.obj) it is written there in world coordinates. "both" writes `<out>_sopra` and `<out>_sotto`,
"series" slices of `thickness` every `step` in the folder `out` (`fetta_+0.500.ply`, the offset along
the normal). Faces crossed by the plane are cut on it: new vertices on the crossed edges, shared by
the two faces of the edge, with every vertex property and the texture coordinates interpolated.
`cap=True` (the default of `cut_model`, `--cap/--no-cap`) closes every closed solid on the plane: the
loops of edges on the plane, walked as the faces orient them, are outlines (counter-clockwise seen from
the part kept) or hollows (clockwise); each outline less the hollows inside it is triangulated on its
own vertices, so units side by side keep their colours. CLI: `ppg cut-model`.

## Laser scans

| Call | Description |
| --- | --- |
| `io.scans.read_ptx(path)` | the scans of a PTX file: the grid of each scan with its 4 x 4 registration (empty returns left out) |
| `io.scans.read_e57(path)` | the `data3D` scans of an E57 file with their poses, cartesian or spherical (extra `scans`: pye57) |
| `io.scans.read_scans(path)` | either reader, by the extension of the file |
| `io.scans.import_scans(doc, paths, label=None, crs=None, max_points=None)` | a new chunk whose dense cloud is all the scans in their registered frame; `meta["scans"]`, `meta["metric"]` |
| `doc.align_chunks(photo_chunk, [scan_chunk], method="points", fix_scale=True)` | the scan on the photogrammetric chunk (global registration, then ICP); not needed when both are in the same CRS |
| `io.scans.colour_from_photos(target, photos)` | the points of `target` take the colour of the aligned photo of `photos` that sees them closest |

**`io.scans.read_ptx(path)`**, `read_e57` and `read_scans` return the scans of a file as `Scan`
objects: registered `xyz`, `rgb`, `intensity` 0-1, scanner `position`.

**`io.scans.import_scans(...)`** keeps the colours, else the intensity in grey; `meta["metric"]`
means metres even in local coordinates (*Allinea chunk* without scale accepts it).

**`doc.align_chunks(photo_chunk, [scan_chunk], method="points", fix_scale=True)`**: on the synthetic
trench the heights agree to 0.2 mm; in plan the walls of the dense cloud move the fit by a few
millimetres.

**`io.scans.colour_from_photos(...)`** chooses among the photos where the model does not hide the
point (2 % tolerance).

## Exports for the web

| Call | Description |
| --- | --- |
| `chunk.export_orthomosaic(path, region=None, cog=None, quality=85)` | the orthomosaic as a Cloud Optimized GeoTIFF with the compression `cog` |
| `chunk.export_dem(path, region=None, cog=None)` | the DEM as a Cloud Optimized GeoTIFF |
| `io.web.export_cog(src, dst, compression="auto")` | any GeoTIFF as a Cloud Optimized GeoTIFF |
| `chunk.export_point_cloud("x.copc.laz")` | the dense cloud as a Cloud Optimized Point Cloud 1.0 |
| `io.copc.write_copc(path, xyz, rgb, classification, confidence, crs_wkt)` | the COPC writer for any points |
| `chunk.export_model("x.glb")` | binary glTF with the texture (or the vertex colours) |
| `io.web.export_glb(chunk, path)` | the same as a module function |
| `engine.normalmap.light_model(chunk, target_faces=50000, texture_size=4096, folder=None)` | a light model for the web and game engines: `light.glb`, `light.obj` + `.mtl`, `light_color.jpg`, `light_normal.png` |
| `engine.normalmap.bake_maps(full_verts, full_faces, light_verts, light_faces, ...)` | the baking alone |
| `io.flythrough.orbit_video(chunk, path, kind=None, seconds=12, fps=25, size=(1280, 720), pitch=35, zoom=1, turns=1, backend="auto")` | an MP4 of a camera orbiting the model or the cloud |
| `chunk.export_3dtiles(folder, max_faces=150000, origin=None, texture_size=None, texel=None)` | Cesium 3D Tiles 1.1: `tileset.json` and GLB tiles in a quadtree in plan |
| `io.web.export_3dtiles` | the same as a module function |
| `chunk.export_i3s(path, mode="global", max_faces=20000, texture_size=2048)` | I3S 1.7 Integrated Mesh scene layer package (`.slpk`: ArcGIS Pro, ArcGIS Online and Earth, CesiumJS, loaders.gl) |
| `io.i3s.export_slpk(chunk, path, ...)` | the same as a module function |
| `io.i3s.read_slpk(path)` | reads a package back (layer, nodes, geometries) |

**`chunk.export_orthomosaic(..., cog=)`**, `export_dem` and `export_cog` write a Cloud Optimized
GeoTIFF (tiled, overviews, read by parts over the network): `jpeg` (the alpha of the orthomosaic
becomes a mask), `webp` (keeps the alpha), `zstd`/`deflate`/`lzw` lossless with the predictor
(floating point for DEMs).

**`chunk.export_point_cloud("x.copc.laz")`** writes LAZ 1.4 (point format 7, confidence as an extra
byte) arranged in an octree (each node one point per cell of a 128^3 grid, the rest to its
children, down to 100 000 points), one LAZ chunk per node, the `copc info` VLR and the hierarchy
EVLR; QGIS, Potree and laspy's `CopcReader` read only what they show.

**`chunk.export_model("x.glb")`** keeps the coordinates around the centre of the model (single
precision keeps millimetres), the centre and the CRS in the scene `extras` and in `x.json`.

**`engine.normalmap.light_model(...)`**: quadric decimation (Open3D), faces in cells of an atlas,
and for every texel the light surface moved along its normal onto the full model - its colour
(texture or vertex colours) into `light_color.jpg`, its normal in the tangent space of the light
face (x along U, y along V, OpenGL green up as glTF wants) into `light_normal.png`; `light.glb` (PBR
material with both, local coordinates), `light.obj` + `.mtl` (`map_Kd`, `norm`).

**`engine.normalmap.bake_maps(...)`**: on a rippled surface baked onto two triangles the decoded
normals are within 3 degrees (median).

**`io.flythrough.orbit_video(...)`** renders with VTK off screen (with the texture) or the software
renderer of the 3D view (points sampled on the surface, z-buffered), OpenCV writer (H.264 or
MPEG-4).

**`chunk.export_3dtiles(...)`**: each level the model with fewer faces (vertex colours, clustering),
the leaves at full detail; the root transform from east-north-up at the centre of the model to
earth-centred coordinates (pyproj; heights as they are). `origin` (x, y, z in the coordinates of the
chunk): the tiles in a frame of their own instead, the coordinates less `origin`, with no transform to the
globe and no reference system or origin written (the model of a web site). `texture_size`: every tile
of a model with a texture, the coarse ones too, has a texture of its own in its GLB, of at most that many pixels a side
made from the whole texture of the project for the faces of that tile, at the sharpness
of the project; `texel` the average size of a pixel instead, in units of the model. Where the texture of the project is denser or
coarser than its average so are the tiles, by the same factor all over. The size it came to is in the `extras` of
the tileset: `texel` on average over the surface, `texel_max` that of the coarsest tile, `enlarged` how many times larger
than wanted the pixels of some tile are (1: nothing lost). A face longer than a fifth of a texture (a
simplified model, a box) is cut along the edges it shares, so that nothing opens between two faces; `extras.faces` is
then how many there were. A tile meets its neighbours at every level, a face no photo saw has the colour of its
vertices, and such tiles have no lights (`KHR_materials_unlit`). A page of the texture that is missing or cannot be
read leaves the model with the colours of its vertices, with a warning in the log.

**`chunk.export_i3s(...)`** builds a quadtree in plan with levels of detail (leaves with at most
`max_faces` faces, the other nodes clustered to that many, a root without mesh), every node with a
texture of its own, a power of two sized by what it shows up to `texture_size` (a leaf whose faces
lie together in the model's texture, as with an orthophoto mapping, takes that part as it is and
bakes only its few other faces beside it; other leaves bake the texture pages or vertex colours
face by face; other nodes cast onto the model), node pages, gzip geometry buffers, the MD5 hash
table of the paths last; `mode="global"` WGS84 with boxes oriented east-north-up and earth-centred
normals, `mode="local"` the projected CRS of the chunk (it needs an EPSG code in metres).

## A survey as a web site

A folder any static server can publish (GitHub Pages, Cloudflare Pages, a folder of a web server): the
products of the chunks and a page that shows them on a plan and, for the 3D models, in a 3D view. Nothing has to be installed on the server
and the page asks nothing outside its own folder (no CDN).

| Call | Description |
| --- | --- |
| `document.export_site(folder, chunks=None, products=None, frame="local", title=None, description=None, language=("it", "en"), quality=85, model_texture=1024, model_faces=150000, progress=None, budget_mb=500, cloud_points=3000000, cloud_copc=True, labels=None, dates=None, timeline=None, people=False, unit_records=None, usm_heights="none", paradata=None, page=None)` | the site of the chunks (objects, keys or labels, or chunk objects of other projects; default every chunk with something to publish); returns the path of `site.json`. Since 1.10.0 the cloud, the sections, the dates, the budget (below); since 2.1.0 the names of people (`people`), the records of the units (`unit_records`, `usm_heights`) and the product `proxies` (below); since 2.4.0 the paradata, the attachments and the licence (`paradata`) and the product `looks` (below); since 2.5.0 the page that presents the site (`page`, below) |
| `io.site.build_notes(manifest)` | since 1.10.0: what the build reduced or left out (`build.notes` of `site.json`, published with the site; since 2.0.0 they give the kind alone of the error of a plugin, whose text is in the log of the program) |
| `io.site.chunk_date(chunk)` | since 1.10.0: the date of a survey, `YYYY-MM-DD`: the one set on the chunk (`archaeo.timeline.set_phase_date`), else the earliest of its photos |
| `io.site.export_site(document, folder, ...)` | the same as a module function |
| `io.site.server(folder, host="127.0.0.1", port=0, ranges=True)` | a static server with HTTP range requests for a site folder, not started (`serve_forever()`, `shutdown()`, `server_close()`); `port=0` a free port, in `server_address`; `ranges=False` answers with whole files, as a host without range requests |
| `io.site.Preview(folder, host="127.0.0.1", port=0, ranges=True)` | the same server in a thread of its own: `.start()`, `.url`, `.port`, `.stop()` (the thread joined, the port freed); the window's preview |
| `io.site.record_site(document, manifest, options, sources)`, `site_record(document)`, `site_stale(document, record)` | the site built last kept in `document.meta["web_site"]` (folder relative to the project when it lies there, options, time, size, the state of its products from `site_sources(document, chunks, products)` taken before the build); `site_stale` lists the products built again or changed since |
| `ppg web build project.ppg FOLDER [--chunk C]... [--frame local\|crs] [--title T] [--description D] [--language it\|en]... [--product orthomosaic\|dem\|units\|drawings\|model\|cloud\|sections\|proxies\|looks]... [--quality Q] [--model-texture 1024] [--budget 500] [--cloud-points 3000000] [--no-copc] [--date CHUNK=YYYY-MM-DD]... [--label CHUNK=TEXT]... [--timeline] [--pyarchinit [--url URL] [--paradata]] [--people] [--usm-heights none\|relative\|absolute] [--page\|--no-page]` | command line: the site written, and what the build reduced; `--chunk OTHER.ppg:LABEL` takes a chunk of another project; since 2.1.0 `--pyarchinit` the records of the units from the database of PyArchInit's `config.cfg` (or `--url`: a SQLite path or an SQLAlchemy URL), with `records: N of M units` and the units without one printed - exit code 1, nothing built, when the database cannot be read; `--people` the names of people; `--usm-heights` the heights of the masonry units (default `none`); since 2.4.0 `--paradata` (off by default) the paradata, the attachments and the licence, with what was published, left out and held back printed; since 2.5.0 the page the project holds goes with the site, when it is on, `--no-page` leaves it out |
| `io.site_page.normalise(data)`, `add_image(document, src)`, `image_folder(document)`, `names_public(page)` | since 2.5.0: the content of the page that presents the site with every key present (below); an image copied into the project without its metadata, its name returned (`ValueError` for an SVG, an unreadable or too large file, a project never saved); where those images are; the names, the number of photos of people and whether there are contacts |
| `io.site.preview_page(document, folder, page, images, options, built=None, keep=None)`, `page_clash(folder, languages)` | since 2.5.0: the page alone written in `folder`, to look at it before a build (returns the notes of what was left out; `keep`: a folder where the pictures made for the cards stay for the next time); the files of the user's in a site folder where the page would go |
| `io.site_records.published_columns(people=False)` | since 2.1.0: the columns of `us_table` a site publishes (101, then `schedatore`, `direttore_us`, `responsabile_us` with `people`); `RECORD_FIELDS` (the groups), `PEOPLE_COLUMNS`, `NEVER_COLUMNS` (27), `USM_HEIGHTS` (`"none"`, `"relative"`, `"absolute"`) |
| `io.site_records.match_unit(rows, sito, area, tipo, us)` | since 2.1.0: the row of `us_table` a unit stands for, as a `Found` (`row`, `step`: 0 none, 1 area and type, 2 area only, 3 every area; `reason`: `"no number"`, `"no site"`, `"no row"`, `"several rows"`; `ignored`) |
| `io.site_records.unit_sites(document, chunks=None)` | since 2.1.0: the sites whose rows the units of the chunks may stand for (that of each polygon and outline, else `document.meta["sito"]`; the project's too when a chunk has volumes); never an empty one |
| `io.site_records.match_report(document, chunks, rows, *, read=True, products=None)`, `summary(report)` | since 2.1.0: how the units match the rows, without writing anything (one dict a unit: `chunk`, `what`, `label`, `step`, `reason`, `ignored`; `read=False` the volumes not read, as the pane counts); `summary` gives `(matched, total)` |
| `io.site_volumes.thin_volume(mesh, target_faces)` | since 2.1.0: a unit volume thinned for the site, closed and with its thickness: `(mesh, how)`, `how` among `"kept"`, `"quadric"`, `"regrid"`, `"dropped"` (mesh None); `VOLUME_FACES` (20,000), `CHUNK_VOLUME_FACES` (600,000) |
| `PyArchInit.us_rows(sites)` | since 2.1.0: the rows of `us_table` of the `sites` (each read once, trimmed; an empty one left out; a single text is one site), never a query without a site |
| `io.site_paradata.chunk_paradata(records, rows, *, frame, dz, fixed, usm_heights, people, scrub, held_sites=frozenset())` | since 2.4.0: the paradata of `rows` (`us_table`) connected to the units of a chunk with a record (`records`, an `io.site_records.ChunkRecords`), or None: a `ChunkParadata` (`nodes`, `edges`, `rests_on`, `records`, `media_of`, `generic`, `report`, `kept_rows`); the rows of a site in `held_sites` are never reached |
| `io.site_paradata.edge_type(source_tipo, target_tipo)`, `node_kind(tipo)`, `canonical_type(tipo)`, `is_paradata(row)`, `edges(rows)` | since 2.4.0: the Extended Matrix edge between two types of `unita_tipo` (the first of `EDGE_RULES` that matches in this direction, else `GENERIC`, `"generic_connection"`), the kind of a node (`document`, `extractor`, `combiner`, `property`, `hypothesis`, `unit`), a type spelt as PyArchInit spells it (`PARADATA_TYPES`: `DOC`, `Extractor`, `Combinar`, `property`), the links written in the relations; `DATA_MODEL` `"1.6.72"` |
| `io.site_paradata.SiteParadata`, `ParadataSource`, `embargo_in_force(site, today)`, `licence_of(sites)` | since 2.4.0: the licence, the embargoes and the authors of a site (`held`, `problem`, `embargo`: the latest until date); what PyArchInit gives a site beyond the records (`media`, `sites`, `today`, `problems`); whether the paradata of a site are held back; the one licence of the sites, `(dict, "")` or `(None, "several licences")` |
| `io.site_media.Attachments(folder, rel, scrub)` | since 2.4.0: the attachments of a chunk in `folder/media/`: `add(item)` (an item of `PyArchInit.media_rows`; its key `k`, or None when left out), `write()` (`media.json`), `items`, `report`, `uncleaned`, `refused` |
| `io.site_media.clean_image(src, dst_stem, side=2048)`, `clean_pdf(src, dst)`, `kind_of(path, mediatype=None)`, `looks_active(path)`, `pdf_active(path)` | since 2.4.0: an image re-encoded without its metadata (`.jpg`, or `.png` with transparency; `ValueError` when it cannot be read); a PDF rewritten without its metadata (`False` when it cannot be: pypdf missing, encrypted, broken, JPEG 2000 images); `"active"`, `"pdf"`, `"image"` or `"file"` by the name; a file that starts as HTML, SVG or XML; a PDF with scripts, actions, embedded files, rich media or XFA; `ACTIVE_TYPES`, `IMAGE_SIDE` (2048), `THUMB_SIDE` (256) |
| `io.site_reconstructions.look_of(chunk, entry)`, `present(chunk)`, `check(chunk, kept, notes, scrub=None)`, `write(...)`, `repack_glb(data, translation, name)` | since 2.4.0: the look of a volume entry when it is valid (below), the entries with one, which go on the site (under the caps), the files written (`looks/<k>.glb`, `looks/<k>.png`, `looks.json`), a GLB cleaned (no `extras`, names, generator or copyright, extensions kept only from `EXTENSIONS`, its images re-encoded); `LOOK_SIDE` (1024), `CHUNK_LOOK_BYTES` (60 MiB), `MAX_POSITION` (100 km) |
| `PyArchInit.media_rows(id_us, problems=None)` | since 2.4.0: the attachments of the units `id_us` as PyArchInit links them (`media_to_entity_table`, `entity_type` `US`): `id_us` -> `[{"id_media", "filepath", "filetype", "mediatype", "descrizione", "original", "resize", "thumb", "remote"}]` in the order of `id_media`, the files on this computer or None; an attachment whose files the system refuses to look at is left out alone, `"attachment not readable: <reason>"` (never the path) appended to `problems`; read only |
| `PyArchInit.paradata_source(rows, sites, today=None)` | since 2.4.0: an `io.site_paradata.ParadataSource` for `export_site(paradata=)`: the attachments of the rows' units and the paradata store of each site (`pyarchinit.paradata_store.store_path`, `read_site_paradata`); a database without the media tables gives no attachments and a problem, not an error |
| `pyarchinit.paradata_store.store_path(db, sito)`, `read_site_paradata(path, *, postgres=False)`, `workspace_root()`, `store_name(sito)` | since 2.4.0: where PyArchInit keeps the paradata store of a site (beside a SQLite database; `<root>/<host>_<port>_<database>/<sito>/` for PostgreSQL, the root from `PYARCHINIT_WORKSPACE_DIR`, the QGIS setting `pyarchinit/paradata_workspace`, else `~/pyarchinit/pyarchinit_DB_folder`), read with the standard library: None when there is none, a held `SiteParadata` when it cannot be placed or read |
| `ppg web serve FOLDER [--port 8765] [--host 127.0.0.1] [--open] [--no-ranges]` | command line: the site served to look at it, on this computer alone unless `--host` says otherwise; `--no-ranges` to see the page as on a host without range requests |

**The folder**: `index.html`, `site.json` (the manifest: format `ppg-site` version 1, title, languages,
frame, the chunks each with its extent and its layers), `app/` (the page: plain ES modules, OpenLayers in
`app/vendor/` with its licence and `app/THIRD_PARTY.txt`), `data/` (`data/1/`, `data/2/`... with several
chunks): `ortho.tif` (Cloud Optimized GeoTIFF, WebP with its alpha), `dem.tif` (COG float32, deflate),
`dem_hillshade.tif` (the shaded relief, COG 8 bit, transparent where the DEM is empty), `units.geojson`
(the stratigraphic units of the plan with their attributes, a `label` and `area_m2`), `drawings.geojson`
(spot heights, break lines, measuring points and the free drawings, each feature with its `layer`),
`model/` (the 3D model as 3D Tiles 1.1: `tileset.json`, `tiles/*.glb`, each with its own texture), since 1.10.0
`cloud/` and `cloud.copc.laz` (the point cloud), `sections/` and `sections.geojson` (the sections and elevations)
and `plugins/<plugin>/` (what plugins add), since 2.1.0 `records.json` (the records of the units) and `proxies.glb`
with `proxies.json` (the volumes of the units).
`products` chooses among `"orthomosaic"`, `"dem"` (with its relief), `"units"`, `"drawings"`, `"model"`, `"cloud"`,
`"sections"`, `"proxies"` (since 2.1.0); by default all the chunk has but the cloud, which goes only when asked for.
`model_texture` is the largest side of the texture of a tile of the model (default 1024, at most 2048: about 6 and
22 MB on a graphics card; under 256 it is refused; the sharpness is that of the project either way, a smaller tile only shows less; `None` or `--model-texture 0` for vertex colours
alone); `model_faces` the faces of a tile. A chunk without a model has no 3D view. The folder of the tiles is
named after their content (`data/model-<tag>`): a model that changed, even a little, is published again whole, all its tiles.

**`frame="local"`** (default) takes an origin at the centre of the survey (whole metres) off every
coordinate and the whole metre under the lowest cell of the DEMs off every height (the DEMs are read
whole, so no cell is under zero; without a DEM the lowest vertex of the models counts, without either
the lowest height drawn), and writes no
reference system: the rasters have none, the GeoJSON files have no `crs`, `site.json` has `"crs": null`,
the tiles of the model are in the same local metres with no transform to the globe, and the origin is
written nowhere. A point measured on the model and on the plan has the same coordinates and height. Distances, areas and differences of height stay true; where the site
is does not leave the computer. **`frame="crs"`** keeps the coordinates and the reference system of the
chunks: a choice to make knowingly (the tileset of the model is then the one of `export_3dtiles`, on the
globe, with the centre of the model in the `origin` of its layer). In both frames the photos are never copied, no tag of the source
rasters reaches the site, and every text typed by the user (attributes and their names, the names of chunks, layers and drawings,
title and description) that holds the path of a computer is cut to its last name.
A value that is neither a text, a number, a list nor a dictionary (a `Path`, a date) is published as its text, cleaned
in the same way.
Since 2.0.0 the names of people are not published: an attribute of `assistant.privacy.PEOPLE_FIELDS` (`schedatore`,
`direttore_us`, `responsabile_us`, `disegnatore`, `responsabile`, `responsabile_scheda`, `compilatore`,
`nome_compilatore`, `team_members`, `draa`) or of `ACCOUNT_FIELDS` (the account of whoever wrote the record:
`last_modified_by`, `created_by`, `updated_by`, `editing_by`) is left out of every feature - units, spot heights,
lines, points, free drawings and the layers imported among them, the drawings of the elevations - and of what the
plugins give, also inside a value that is a dict or a list. `assistant.privacy.is_people_field(name)` and
`is_account_field(name)` tell such an attribute by its name: its letters and digits, in any case and whatever stands
between them (`Direttore US`, `nomeCompilatore`), or what a shapefile keeps of it (`responsabi`, `nomeCompil`,
`responsa_1`); a name that says more (`disegnatore2`) is another attribute. A name written elsewhere (a title, a description, a label,
a note, another attribute) is published as it is written. Versions 1.9.0 to 1.10.2 published those attributes with
the others ([Names of people](gui/web-publish.md#names-of-people)). Since 2.1.0 `people=True` (`--people`, the box
*Names of people*) publishes them, in the records of the units too; `site.json` says which (`"people"`). The
accounts are never published.
The chunks of one site must share one reference system, in metres (a system in degrees is refused).

**The folder is never someone else's**: a folder that holds anything but a site built by this program
is refused (`FileExistsError`) and left as it is; building again replaces `index.html`, `site.json`,
`app/` and `data/` and keeps any other file (a `CNAME`, a `_headers`).

**The page**: orthophoto, shaded relief, units and drawings with a list of layers; a click gives the
coordinates, the height of the DEM there and the attributes of what is under it; distance and area
measured on the plan; Italian and English. With a model, a **3D** tab (three.js and 3DTilesRendererJS,
loaded only when the tab is opened): the models of the chunks, without a globe, Z up; drag to rotate,
right button or two fingers to pan, wheel or pinch to zoom, *Home view* to come back. A click on the
model gives the X, Y and height of the point; *Distance* measures a polyline picked on the model (3D
length, plan length, height difference from the first point to the last), *Area* a polygon (3D area -
the area of the polygon on its mean plane -, plan area, perimeter); a double click or *Done* ends the
measure, Esc drops it, *Clear* removes it. Points are picked on the tiles shown, the finest loaded where
one has zoomed in: zoom in on the points to measure to the millimetre. It reads the rasters by parts (range requests), which nearly every
static host serves; a file opened from the disk (`file://`) does not work, hence `ppg web serve`.
On a host that answers with the whole file instead, the page says so and downloads each raster whole
if it is under 50 MB; a larger one is not downloaded, and its layer is named in the notice and left out.
The page reads the GeoTIFFs this program writes, not any GeoTIFF.

**The point cloud** (since 1.10.0, `products` with `"cloud"`, `--product cloud`): the dense cloud as 3D Tiles of
points in `data/cloud/` - the octree of the COPC export (a node keeps one point for every cell of a 128-cell grid over
it, its children the others), every node a tile refined by adding its children - read by the same renderer as the
model: the 3D tab lists *Model* and *Point cloud*, each with its tick (the cloud is hidden at first when there is a
model), the finer points load as one comes near, and a click or a measure picks a point of the cloud as on the
model. The same points go as `cloud.copc.laz` to download (QGIS, CloudCompare, Potree; `cloud_copc=False`,
`--no-copc` leaves it out), in the frame of the site. At most `cloud_points` points (3 million: what a browser
draws smoothly), fewer to keep to the budget: a random choice over the whole cloud. Why not COPC read in the page:
it would need WebAssembly allowed by the policy of the page, range requests from the host, another library and its
decoder, and a second way to load and pick points; the tiles are small files read whole and share everything with
the model.

**Sections and elevations** (since 1.10.0, `"sections"`): every section and elevation of the chunk (*Prospetti e
sezioni*) in `data/sections/<n>/`: its orthophoto (COG, WebP) and its drawing (`drawing.geojson`: the profile where
the plane cuts the model, the units, stones, lines, points and spot heights drawn on it) in the `(u, v)` metres of
the elevation, and the same drawing as `drawing.svg` at a drawing scale with a grid of the heights. Its trace on the
plan (the line where the plane meets the ground, the arc of a cylinder) is in `sections.geojson`. The page has a
**Sections** tab: the list of the sections, each on its own plane with pan and zoom, a click giving `u` and `v` (the
height when the elevation keeps the heights) and the attributes, distances and areas measured on the plane;
*Show on the plan* draws its trace there, and a click on a trace on the plan opens its section. In the local frame
`v` and every height of a drawing are taken down by the base of the heights of the site, as the DEM.

**Several dates** (since 1.10.0): chunks of the same place surveyed on different days - of one project, or chunks of
other projects passed as objects (`chunks=[a, other_doc.chunks[1]]`, `--chunk other.ppg:Rilievo 2`), all in one
frame (a common georeference or aligned chunks) - go as entries of one site with their date. `dates`
(`{"Rilievo 1": "2025-06-02"}` by label or key, or `[(chunk, "2025-06-02"), ...]`; `--date CHUNK=YYYY-MM-DD`) gives
the dates and turns on `timeline`; `timeline=True` (`--timeline`) takes the date set on each chunk, else the earliest
of its photos, and refuses a chunk without one. `labels` (`--label CHUNK=TEXT`) names the chunks on the page.
`site.json` gets a `timeline` (`[{"date", "label", "chunks"}]`, chunks of one date together); the page shows one
date at a time, the latest first, with a slider and a button per date that switch the plan, the 3D view and the
sections, the view kept where it is (one local origin for all the dates).

**The size budget** (since 1.10.0): `budget_mb` (500 MB, `--budget`; `None` or 0 no limit) is the size of the whole
site. The rasters, the sections, the drawings and the page go as they are; the model and the cloud share what is
left in proportion to what they would take: the pixels of the texture of the model get larger and its faces fewer
(vertex clustering, the texture made again for them: `export_3dtiles(..., texel=T, max_total_faces=N)`), the note says
how many millimetres a pixel has on average (and the largest, where some part is much coarser) and whether the budget or
the size of the tiles is the reason, and the cloud gets fewer points. Whatever the budget, a model is
never above 4 million faces at full detail, 2048 pixels the texture of a tile or 500 000 faces a tile, nor a cloud above
`cloud_points`. What was reduced is in `site.json` (`build`: `budget`, `size`, `reduced` - chunk, product, what,
from, to, why - and `notes`), printed by `ppg web build` and written in the Log pane.

**Unit records** (since 2.1.0, `unit_records`): the rows of PyArchInit's `us_table` - read by the caller, the
site never connects to a database: `PyArchInit.us_rows(io.site_records.unit_sites(doc))` - and each unit of the
plan, each unit outline of a section or elevation and each volume that matches exactly one of them gets its record
in `data/[<n>/]records.json` (`{key: {"title", "groups": [{"name", "fields": [[column, value], ...]}], "relations":
[[kind, us, area, key or null]]}}`), and `record` (its key) on its feature; `site.json` gives each chunk with
records `records` (`url`, `count`) and the titles of the groups (`record_groups`). The site of a unit is its own,
else `document.meta["sito"]`; the matching (`io.site_records.match_unit`) never guesses: several rows, no record. The
columns are those of `published_columns(people)`; a column the program does not know is never published. The
relations come from `rapporti`; a relation toward a unit of the site carries its key. Heights: in the local frame the
absolute ones lowered by the base of the heights of the site, as the DEM, and left out when nothing fixes it; the
relative ones as written; `quota_min_usm` and `quota_max_usm` by `usm_heights` - `"none"` (default, left out),
`"relative"` (as written) or `"absolute"` (as the absolute ones); in the `crs` frame all as written. The records are
a snapshot of the build: build again to update them. `None` (the default): no record, and a site built again without
them has no `records.json`, no `record` and no `records` in `site.json`. What the pane shows and asks:
[Unit records and volumes](gui/web-publish.md#unit-records-and-volumes).

**Unit volumes** (since 2.1.0, `"proxies"`, on by default for a chunk that has them): the volumes of
`chunk.meta["proxies"]` thinned to about 20,000 faces each and 600,000 a chunk (each solid kept closed, a thin layer
kept thick), in `proxies.glb` (one node a unit, named by its key, in the frame and axes of the model tiles, under
25 MiB) and `proxies.json` (label, unit, volume, area, top and bottom in the frame of the site, colour, group, `name`, `family`, `parts` - the pieces of a unit, each its own node,
`record`, `approximate` when the volume is an estimate); no file path, no id, not the `sito` of an entry. A volume takes the record of the polygon of its chunk
with the same type and number. A volume whose file is missing or unreadable, or that cannot be thinned, is left out
with a note. In the local frame the volumes fix the base of the heights after the DEMs, the models and the clouds.
The 3D tab has the layer *Unit volumes* with its legend; a plugin can group the units (`unit_groups`, site hook 3)
and name them (`unit_names`, site hook 4; [Plugins](plugins.md#on-the-web-site-of-a-survey)). Since 2.1.0 a volume made from drawn units records the site of
its unit, else the project's (no longer the first site of the database).

```python
from pyarchinit_photogrammetry.io import site_records
from pyarchinit_photogrammetry.pyarchinit import PyArchInit

rows = PyArchInit.connect().us_rows(site_records.unit_sites(doc))
print(site_records.summary(site_records.match_report(doc, None, rows)))   # (matched, total)
doc.export_site("site_records", unit_records=rows, usm_heights="relative")
```

**Paradata, attachments and licence** (since 2.4.0, `paradata`, with `unit_records` only - without them a note, and
nothing of it published): `paradata` is what `PyArchInit.paradata_source(rows, io.site_records.unit_sites(doc))`
returns. Each chunk gets the paradata connected to its units with a record (`io.site_paradata.chunk_paradata`: from
those units forward along the links of `rapporti`, typed by the Extended Matrix rules of the data model 1.6.72 as
PyArchInit reads them; a unit or a hypothesis reached is an end) in `data/[<n>/]paradata.json` (`nodes`: key ->
`{"kind", "label", "record", "media"}`, the paradata nodes keyed `p1`, `p2`..., the units reached that the site does
not publish `x1`, `x2`... with no record; `edges`: `[from, to, type]`; `rests_on`: document key -> the hypotheses
resting on it), their records after those of the units in `records.json` (`records.count` still counts the units),
and the attachments of every unit with a record and of every paradata node cleaned (`io.site_media.Attachments`) in
`data/[<n>/]media/<k>.<ext>` (with their thumbnails `<k>-t.jpg` or `.png`) and `media.json` (`{"media": {k: {"type", "file",
"thumb", "caption", "bytes"}}}`; `type` is `image`, `video`, `pdf` or `file`, the thumbnail of a video 640 pixels wide); a record or a node lists its attachments in `media`, and the chunk in `site.json`
gains `paradata` and `media` (`url`, `count`, and the `bytes` of the attachments). Active content and images that
cannot be read are left out, files without a cleaner published as they are. The paradata of a site under an embargo
in force, or whose store could not be placed or read, are left out; the attachments of its units are not.
`site.json` gains `licence` (`{"spdx", "url"}`, the url only when `https://`) and, with `people`, `authors` (of the
sites not held). What was kept, left out, held back or published with its metadata goes to the hidden
`.ppg-site-report.json` (`io.site.REPORT`), written last and never published: `site_publish.plan` reads it for what
becomes public. None (the default): none of this, the site as without it. What the pane shows and asks:
[Reconstructions, paradata and attachments](gui/web-publish.md#reconstructions-paradata-and-attachments).

```python
from pyarchinit_photogrammetry.io import site_records
from pyarchinit_photogrammetry.pyarchinit import PyArchInit

pa = PyArchInit.connect()
sites = site_records.unit_sites(doc)
rows = pa.us_rows(sites)
doc.export_site("site_paradata", unit_records=rows, paradata=pa.paradata_source(rows, sites))
```

**The looks of the hypotheses** (since 2.4.0, `"looks"`, on by default for a chunk that has them, with
`"proxies"`): a reconstructive hypothesis among `chunk.meta["proxies"]` may have a look, written by a plugin
(blender-em) in its entry:

```python
entry["look"] = {
    "version": 1,
    "model": "looks/a.glb",            # the glTF binary, relative to the chunk's proxies/ folder, inside it
    "plan": "looks/a.png",             # the picture seen from above, for the plan
    "plan_bounds": [xmin, ymin, xmax, ymax],   # where the picture lies, in the coordinates of the chunk
    "origin": [x, y, z],               # the point the positions of the GLB are relative to (zeros when absent)
    "epoch": "...",                    # optional
}
```

The GLB is Y up (as glTF), its positions relative to `origin` (float32 cannot hold true coordinates: a position
farther than 100 km from it refuses the look), self-contained (no `uri`), its textures JPEG or PNG inside it, no
extension the page cannot read without a decoder (no Draco, meshopt, Basis or WebP). A look goes when it has at most
20,000 faces and textures and plan picture of at most 4096 pixels a side, meets the box of its volume grown by 10 %,
each file is under 25 MiB and the looks of the chunk stay under 60 MiB (the largest textures are halved, with a note, while the looks of a chunk
have more than its share of the 32 million pixels all the chunks have together; what a chunk does not need goes to the
next ones); any other is left out with a note and its
volume stays translucent. Each look is cleaned (`repack_glb`) and written as `data/[<n>/]looks/<k>.glb` and
`looks/<k>.png` with `looks.json` (`key`, `model`, `plan`, `bounds`, `footprint`, `group`, `record`); its volume in
`proxies.json` gets `"look": true`.

**The first page** (since 2.5.0, `page`): the content of a page that presents the site, kept by the window in
`document.meta["site_page"]` and passed as it is. When its `enabled` is true, `index.html` is that page in the first
language (`en.html` or `it.html` the other, its images and colours in `page/`) and the viewer is `map.html`, which
takes the view and the language from its address: `map.html?view=3d&lang=en` (`view`: `plan`, `3d`, `sections`, `looks`;
an unknown value is ignored). The page is HTML without scripts. Its keys: `title`, `subtitle`, `description`, `licence`,
`citation`, `contacts` (each `{"it", "en"}`), `hero`, `hero_is_reconstruction`, `logo`, `theme` (`"light"`, `"warm"`),
`accent` (`"#rrggbb"`), `cards` (`plan`, `3d`, `sections`, `looks`: a picture), `people` (`name`, `role`,
`institution`, `photo`, `link`), `logos` (`image`, `name`, `link`) and `surveys` (chunk key -> `{"it", "en", "date"}`;
without `date` that of the chunk, an empty one for none); an image is a name returned by `add_image`. `site.json` gets
`page` (how many people and photos, whether there are contacts, never which). An image or a link that cannot go out is
left out and said in `build.notes`. A file of the user's where the page must go stops the build (`FileExistsError`).
None (the default), or not enabled: the site as without it. What the window asks and what becomes public:
[The first page of the site](gui/web-publish.md#the-first-page-of-the-site).

```python
from pyarchinit_photogrammetry.io import site_page

doc.meta[site_page.KEY] = site_page.normalise({
    "enabled": True,
    "title": {"it": "Saggio 1", "en": "Trench 1"},
    "hero": site_page.add_image(doc, "trench.jpg"),
    "people": [{"name": "Nome Cognome", "role": {"en": "Excavation director"}}],
})
doc.save()
doc.export_site("site", page=doc.meta[site_page.KEY])
```

**What plugins add** (since 1.10.0): a plugin registers `context.add_site_contributions(provider)` (see
[Plugins](plugins.md#on-the-web-site-of-a-survey)); its layers are drawn on the plan with a legend and their
attributes on a click, its tables and pages are tabs of the page. Their files are in `data/plugins/<plugin>/`,
listed in `plugins` of the chunk in `site.json`. Registered `with_site=True`, the provider is also told the frame of
the site (`io.site_plugins.Site`: `frame`, `crs`, `shift`, `elevations`, `xy`/`height`/`position`/`uv`), can put a
layer on an elevation in its `(u, v)` (in `layers` of that section in `site.json`) and give values and pages in both
languages.

```python
path = doc.export_site("site", title="Saggio 1")           # local frame
doc.export_site("site_crs", chunks=["Saggio 1"], frame="crs", language="en")
doc.export_site("site_full", products=["orthomosaic", "dem", "model", "cloud", "sections"], budget_mb=300)
doc.export_site("site_dates", dates={"Rilievo 1": "2025-06-02", "Rilievo 2": "2025-06-09"})  # one date at a time
```

```bash
ppg web build scavo.ppg site --title "Saggio 1"
ppg web build scavo.ppg site_full --product orthomosaic --product dem --product model --product cloud --budget 300
ppg web build scavo.ppg site_dates --chunk "Rilievo 1" --chunk "altro.ppg:Rilievo 2" \
    --date "Rilievo 1=2025-06-02" --date "Rilievo 2=2025-06-09"
ppg web serve site --open
```

From the window: *File > Export > Web site (Publish on the web)...*, the pane with the same choices, the build in the
background, the preview and the site kept with the project (see [Exports](gui/exports.md#web-site-publish-on-the-web)).

**Publishing on Cloudflare** (`pyarchinit_photogrammetry.io.site_publish`, with the user's own `wrangler`; the
program never handles a token - see [Publishing the web site](gui/web-publish.md)):

| Call | What it does |
|---|---|
| `site_publish.plan(folder, project, bucket=None, data="auto", data_url=None)` | what would go where (Pages, R2), files and bytes, the free limits met or exceeded (`limits`), what becomes public (`public`), `problems` and `warnings`; nothing run or sent (`lines()` as text) |
| `site_publish.publish(plan, public=False, coordinates=False, origins=None, progress=None)` | runs wrangler; refuses (`ConsentError`) without `public=True`, and without `coordinates=True` for a site built with `frame="crs"`; returns a `Result` with `address` and `data_address` |
| `site_publish.Wrangler().status()` | `missing`, `logged_out` or `ready` (`wrangler --version`, `wrangler whoami --json`) |
| `site_publish.record_published(document, result)` | the address, the project, the bucket and the date in `document.meta["web_site"]["published"]` |
| `site_publish.removal_plan(folder, delete_bucket=False)` | since 1.10.2: what would be removed from Cloudflare, read from the folder's `.ppg-publish.json` alone (`project`, `bucket`, the `objects` the program sent, `dev_url`, `bucket_rule`, `delete_bucket`, `bucket_missing` when an earlier run did not find the bucket; `problems` when no publication is recorded); nothing run |
| `site_publish.unpublish(folder, delete_bucket=False, progress=None)` | since 1.10.2: deletes the Pages project first (the address stops answering), turns off the r2.dev address when the program turned it on, deletes the objects sent, last the bucket when asked and created by the program; goes on where it stopped; returns a `Removed` (`complete`, `failures`, `notes` with their `codes`; `not_found` names `"project"` or `"bucket"` when wrangler did not find it in the account it is logged in to, which counts as removed: `address` and `data_address` say where to check); `NotPublished` when nothing is recorded |
| `site_publish.forget_published(document)` | forgets `document.meta["web_site"]["published"]` after the removal |

```bash
ppg web publish cloudflare site --project scavo-2026 --dry-run
ppg web publish cloudflare site --project scavo-2026 --yes-public --record scavo.ppg
ppg web unpublish cloudflare site --delete-bucket --record scavo.ppg   # since 1.10.2: asks for the project name
```

## Measures

| Call | Description |
| --- | --- |
| `archaeo.measures.surface_area(dem_path, polygon, model=None)` | inside a plan polygon: `plan` and `surface` areas from the DEM, `mean_slope`, `z_min`, `z_max`; with a mesh also `model_surface`, `model_plan`, `model_faces` |
| `measures.slope_aspect_at(dem_path, x, y)` | slope and aspect (degrees; aspect clockwise from north, where the ground faces downhill, -1 flat) from the 3 x 3 cells (Horn) |
| `measures.aspect_raster(dem_path, out)` | raster of aspect |
| `archaeo.terrain.slope_degrees(dem_path, out)` | raster of slope |
| `measures.ground_surface(xyz, classes, cell=None)` | the ground on a grid from the points of class 2 (median of each cell, holes interpolated) |
| `measures.height_above_ground(xyz, classes)` | the height of every point above that ground |
| `archaeo.timeline.phases(doc)` | the chunks with a DEM as phases of the excavation in date order |
| `timeline.phase_date(chunk)` | the date of a phase (`meta["date"]`, else the earliest EXIF date of the photos) |
| `timeline.set_phase_date(chunk, date)` | the date of a phase set by hand |
| `timeline.removed(doc, polygon=None, coregister=False, reference="first", tilt=True)` | volume removed and added from each phase to the next, and inside each unit drawn on the earlier phase; with `coregister` the DEMs of the phases are coregistered first |
| `timeline.coregister_phases(doc, folder, reference="first", tilt=True)` | every phase coregistered onto the first one (or onto the one before), the DEMs written in `folder`; the project is not touched |
| `timeline.suggested_relations(doc)` | units exposed earlier that overlap in plan units exposed later, as `Copre` / `Coperto da` |
| `timeline.timeline(doc, coregister=False, reference="first")` | the whole report |
| `timeline.timeline_csv(report)` | the report as CSV |
| `timeline.write_relations(pa, relations)` | the suggested relations added to the `rapporti` of the US forms (both ways; those already there left out) |
| `pa.add_relationships(sito, area, us, rels)` | relations added to the `rapporti` of one US form |
| `archaeo.us_proposal.propose_for_chunk(chunk, units, first_us, area=None, sito=None, step=0.02, cuts=True, lang="it")` | US proposed for units without a number: measures, contacts, numbers and relations, each relation with `why` |
| `us_proposal.write_proposal(pa, proposal, sito)` | the chosen units as US forms (`create_us`: `node_uuid`, `entity_uuid`; existing forms left) and their relations in both directions |
| `pa.next_us(sito)` | the number after the highest US of a site |
| `chunk.provenance(product, path=None, operator=None)` | W3C PROV-O in JSON-LD: the product, the activity that made it, what it derives from, the agents |
| `core.paradata.provenance(...)` | the same as a module function |
| `paradata.write_provenance(chunk, product, path)` | `<file>.prov.jsonld` beside an export or a published copy |
| `paradata.summary(chunk, product)` | a one-line summary (PyArchInit's note) |
| `io.qfield.export_package(chunk, folder, resolution=0.02, project=True)` | QField package: `ortofoto.tif`, `dem.tif`, `rilievo.gpkg`, `<chunk>.qgs` and `ppg_qfield.json` |
| `qfield.read_edits(folder)` | the units and spot heights added, changed and deleted on the tablet |
| `qfield.import_edits(chunk, folder)` | those edits applied to `chunk.meta["drawings"]` |
| `io.gpkg.read_table(path, table)` | features of a GeoPackage table read with `sqlite3` |
| `gpkg.geometry(blob)` | a geometry from the GeoPackage binary format |
| `archaeo.munsell.calibrate_chart(rgb)` | a ColorChecker Classic found in an image (OpenCV `mcc`): the 3 x 3 correction matrix in linear light (OpenCV `ccm`, loss as CIEDE2000) |
| `munsell.correct(rgb, ccm)` | the matrix applied to colours |
| `munsell.munsell(rgb)` | Munsell notation (illuminant C, colour-science) and nearest soil chart chip |
| `munsell.area_colour(raster, polygon, ccm=None)` | the median colour of a raster inside a polygon, shadows and glare left out |
| `archaeo.stones.find_stones(raster, segmenter, bounds=None, min_size=0.05, max_size=1.0, min_solidity=0.75, thoroughness='alta', resolution=None, progress=None, *, method='auto', tile=None, points_per_side=None, iou_threshold=None, stability_threshold=None, area=None, max_green=None)` | stone-by-stone drawing: SAM's automatic masks over any RGB raster by tiles, a partition, then `keep_stones` |
| `stones.stones_by_tiles(raster, segmenter, bounds=None, resolution=None, tile=384, ...)` | the candidate outlines of the tiled scan: each mask kept by the tile whose core holds its centre, masks cut by an inner tile border left to the neighbour |
| `stones.tile_cores(tiles, bounds, margin)`, `stones.cut_by_inner_border(mask, tile, bounds)`, `stones.resolve_overlaps(polygons, min_area)` | the pieces of the tiled scan: the cores (each tile less half the overlap on its inner sides), the border test, the overlaps resolved smallest first |
| `stones.excess_green(raster, polygons, resolution=None)` | the mean excess green `2g - r - b` of each polygon (chromatic coordinates), read in windows |
| `stones.read_area(path, layer=None)` | the polygon of an area from a GeoJSON or a GeoPackage, in its coordinates |
| `stones.export_stones(stones, path, scale=20)` | the outlines as DXF (layer `PIETRE`), SVG at 1:`scale` (millimetres on paper) or GeoJSON |
| `ai.sam.auto_units(..., path=raster)` | segments any raster |
| `ai.sam_env.ExternalSam2Segmenter(model='small', max_requests=50, memory_limit_mb=6144)` | SAM 2.1 in its worker process (what `make_segmenter()` returns): the worker gives back its GPU cache after each request and is replaced by a fresh one, transparently, after `max_requests` automatic segmentations (`segment_auto`), when it died or failed to start, or when its memory before a request (on macOS the physical footprint, Apple GPU included) is above `memory_limit_mb`; 0 turns either off, defaults from `PPG_SAM_MAX_REQUESTS` and `PPG_SAM_MEMORY_LIMIT_MB`; `memory`, `restarts` |
| `chunk.build_relief(method="svf", radius=None, directions=16, min_size=None, max_size=None, scaling=2.0)` | relief visualisation of the DEM, product `method` in `<data>/terrain/`: `svf`, `openness_pos`, `openness_neg`, `slrm`, `msrm`, `multi_hillshade` |
| `archaeo.relief.build_relief(dem_path, out, method, ...)` | the same on any DEM file (tiles with the margin each method needs, several threads; the result is that of the whole DEM) |
| `relief.compute(z, resolution, method, ...)` | the same on an array |
| `measures.ground_dem(chunk)` | a DTM kept as a version of the DEM (built from class 2 only) |
| `measures.ground_dem_at(path, x, y)` | its height at a point |

**`archaeo.measures.surface_area(...)`** counts each cell `sqrt(1 + gx^2 + gy^2)` times, border
cells by the share inside; the mesh must be in the same coordinates and `model_faces` are the faces
whose centre is inside.

**`timeline.removed(..., coregister=True)`**: surveys of different days are never perfectly
registered, and a shift of a few centimetres between two DEMs is false excavation and fill on every
slope. `coregister_phases` moves every phase onto the first (`reference="first"`) or onto the phase
before it, itself already moved (`"previous"`), with `archaeo.coreg.coregister` (see *Coregistering
DEMs*): the stable ground leaves out the units drawn on the phases from the reference to the phase
(unless that leaves too little ground), the cells that changed are found anyway. The coregistered
DEMs live in a temporary folder of the project while the volumes are measured. Each step gets
`"coregistration"` (the measures of its later phase: `dx`, `dy`, `dz`, `tilt_x`, `tilt_y`,
`nmad_before`, `nmad_after`, `cells`, `reference`, `units_excluded`, or `error` when the phase could
not be coregistered and kept its DEM); `timeline(...)` gives them to each phase and adds
`"coregistration": {"reference", "tilt"}`; `timeline_csv` appends a table of the shifts and
`coregistration_text(measures)` writes one line.

**`archaeo.us_proposal.propose_for_chunk(...)`** runs `measure_units` (area, perimeter, DEM
elevations, Munsell colour, majority class of the classified cloud), `contacts` (pairs that touch:
length, share of each outline, enclosure, DEM step across the contact from a strip on each side)
and `propose` (numbers from the highest unit, USM from the masonry class, fills of cuts with their
cut, *Copre* from the step, *Si appoggia a* against masonry; each relation with `why`).

**`chunk.provenance(...)`** describes the product (file, SHA-256, size, CRS, resolution, active
version) as `prov:Entity`, the `prov:Activity` that made it with its settings, the entities it
derives from back to the photos and the georeference (control/check RMSE), the program and the
operator as agents.

**`paradata.write_provenance(...)`** and `summary`: `pa.publish_orthomosaic/dem/model` write both.

**`io.qfield.export_package(...)`**: `ortofoto.tif` is a COG JPEG at `resolution`, `rilievo.gpkg`
has the layers `unita` and `quote` with `ppg_id` and the PyArchInit columns, `<chunk>.qgs` is
written by QGIS's Python (relative paths, value maps) and `ppg_qfield.json` says what was exported.

**`munsell.munsell(rgb)`** retries and, if it does not converge, takes the nearest chip in CIELAB.

**`archaeo.stones.find_stones(...)`** reads the orthomosaic or the orthophoto of an elevation;
`keep_stones` keeps an equivalent diameter between the sizes and a solidity >= `min_solidity`.

`method="tiles"` scans square tiles of `tile` pixels (384) overlapping by a third (more when `max_size` is wider,
never more than half a tile) with `TILE_SAM` (`points_per_side` 48, `crop_n_layers` 0, `pred_iou_thresh` 0.7,
`stability_score_thresh` 0.85): the memory of SAM is that of one tile. `method="merge"` is the scan of `auto_units`
(1024 pixels, `thoroughness`). `method="auto"` takes `merge` when the area fits in one image of 1024 pixels,
`tiles` otherwise. `points_per_side`, `iou_threshold` and `stability_threshold` override the defaults of both;
`area` keeps the stones whose centre is in the polygon and narrows the search to it; `max_green` (None: off) drops
the outlines greener than it. From the command line: `ppg stones PROJECT|ORTHO.tif --out stones.dxf|.svg|.geojson`
with `--method`, `--resolution`, `--tile`, `--points-per-side`, `--iou`, `--stability`, `--min-solidity`,
`--area FILE [--area-layer TABLE]`, `--max-green`; the parameters are explained in
[Stone-by-stone drawing](gui/drawing.md#stone-by-stone-drawing).

**`chunk.build_relief(...)`** keeps the parameters and the 2nd/98th percentiles in `meta["relief"]`:
`svf` sky-view factor (1 - mean sin of the horizon angle), `openness_pos` / `openness_neg` (mean
zenith angle of the horizon, degrees), `slrm` (DEM minus its mean over the radius, metres), `msrm`
(multi-scale relief: mean difference of low-pass levels of radius `k ** scaling` from `min_size` to
`max_size`), `multi_hillshade` (four lights weighed by the aspect, 0-1, level ground 0.5;
`directions` does not apply); radius default about 20 cells.

## Diagnostics of the alignment, calibration, markers

| Call | Description |
| --- | --- |
| `engine.diagnostics.match_graph(chunk, verified=True)` | `{(camera key a, b): matches}` of every matched pair, from the COLMAP database; also for photos that did not align |
| `diagnostics.components(keys, graph, min_matches=1)` | groups of photos linked by pairs with enough matches, largest first (separate groups, isolated photos) |
| `diagnostics.pair_matches(chunk, a, b)` | keypoints of the two photos and the candidate and verified matches (index pairs) |
| `diagnostics.shared_tie_points(chunk, a, b)` | the tie points seen by both photos |
| `diagnostics.residuals(chunk, key)` | measured and reprojected pixels of the tie points of a photo |
| `Sensor.converted(model)` | the parameters in another camera model (focal length and principal point kept); `Chunk.set_sensor_model` uses it |
| `Sensor.fixed` | the calibration is held: alignment (`constant_cameras`) and camera optimisation do not refine it, as for the faces of 360-degree photos |
| `chunk.merge_markers(markers, label=None)` | markers that are the same point made one: the first keeps its key |
| `chunk.remove_markers(markers)` | markers (objects, keys or labels) removed with the scale bars that end at them |

**`engine.diagnostics.match_graph(...)`** counts the matches that fit the geometry of the pair,
else (`verified=False`) all candidates.

**`Sensor.fixed`**: imports no longer set it (their calibration is where the alignment starts).

**`chunk.merge_markers(...)`**: the first marker takes the measurements of all (in a photo measured
in several, the one placed by hand), the first reference, the excluded photos; scale bars that
ended at the others end at it.

## Undo and redo (interface)

`gui.undo.UndoHistory(get_state, set_state, get_chunk, limit=50, file_limit=10)`: `record(text=None)`
after a change keeps the parts of `get_state()` (JSON-able) that differ from the last snapshot;
`backup(products)` before an edit copies the files of those products of the chunk (`gui.undo.clone`:
`clonefile` on macOS, else a copy) into `<chunk data>/undo/`, and the next `record` keeps them;
`undo()`/`redo()` hand the parts back to `set_state(parts, names, products)` and swap the files;
`rebase()` after processing (not an edit); `reset()` for another project or chunk (copies deleted).
The window records on every change of the project, `run_task(..., undo=True)` for edits made in
the background.

A step that undoes itself goes in with `push(text, action, document=True)`: `action.undo()`, `action.redo()` and,
when it has one, `action.drop()` when the entry leaves the history. A script is one such step:

| Call | Description |
| --- | --- |
| `MainWindow.run_script_source(source, label="Script", on_done=None)` | runs `source` in the worker (`assistant.scripts.run_script`), the namespace built in the interface thread; when it ends - also with an error - one entry `label` of *Edit > Undo*; `on_done(result)`; `False` when another step is running |
| `assistant.scripts.run_script(source, namespace, progress, name="script")` | runs it with `progress` and `cancel` in the namespace; returns `ScriptResult(output, error, traceback, external, elapsed)`; only `Cancelled` propagates, `SystemExit` ends the script |
| `assistant.scripts.ExternalCalls()` | context manager: the calls of `EXTERNAL` (PyArchInit writes, `LiveLink.write`, `io.exports.export_*`) made as usual and listed in `calls` |
| `gui.undo.snapshot_document(doc)` | `{chunk key: chunk.to_dict()}` with `"meta"` and `"order"` |
| `gui.undo.files_under(folder)` | the files under a folder, without versions, undo copies and removals |
| `gui.undo.ScriptAction(window, before, after, versions, new_files, new_chunks, removed_chunks, kept_folders=None)` | the entry of a script: chunks and project meta from the snapshots, the products kept as versions swapped with the script's, new files and chunks moved aside and back, the chunks it removed (`core.removal.ChunkRemoval`, by key) undone and redone; raises `ScriptChanged` (the entry leaves the history) when the project is not as the script left it |
| `gui.gui_thread.call(fn, *args)` / `GuiProxy(obj)` | from another thread: a call made in the interface thread, waiting for its result; an object whose attributes and methods go there (`window` in a script) |
| `versions.keep_during(chunk)` | while inside (`chunk.keep_versions`), every product the builders write again is kept first, once (`Chunk._before_product_write(name)`) |
| `versions.set_aside(chunk, product, id)` / `versions.bring_back(chunk, product, entry)` | the active product moved out of the project (not listed) and back |

## Batch processing

| Call | Description |
| --- | --- |
| `batch.step(op, chunks="all", **params)` | a step: one of `batch.OPERATIONS` with its parameters (the defaults completed, unknown names refused); `chunks`: `"all"`, `"enabled"` or labels/keys |
| `batch.run_batch(doc, steps, resume=True, retries=1, on_error="continue")` | every step on all its chunks, then the next; returns `done`, `failed` (`"chunk:step"` -> error), `skipped`, `seconds` |
| `batch.load_steps(path)` | the steps of a batch file (JSON) |
| `batch.save_steps(steps, path)` | writes a batch file |
| `batch.pending(doc, steps=None)` | the state of an unfinished batch |
| `batch.targets(doc, chunks)` | the chunks a step runs on |
| `batch.run_step(doc, chunk, op, params)` | one operation on one chunk |

**`batch.step(...)`**: `batch.OPERATIONS` are `detect_markers`, `import_reference`, `align_photos`,
`match_photos`, `align_cameras`, `update_transform`, `optimize_cameras`, `field_check`,
`build_depth_maps`, `build_point_cloud`, `build_model`, `build_texture`, `build_dem`,
`build_orthomosaic`, `calibrate_colours`, `estimate_precision`, `export_point_cloud`,
`export_model`, `export_dem`, `export_orthomosaic`, `generate_report`. Paths may use `{project}`,
`{name}`, `{chunk}`. `build_model` takes `fill_holes` (metres, 0 = none: the largest gap of the
[height field](#height-field) to close; the closed part is interpolated, and the log says how much).

**`batch.run_batch(...)`** saves the project after each step of each chunk with the state in
`<project>.ppg.files/batch.json`; `resume`: an unfinished batch with the same steps (one stopped before a
parameter was added counts as the same) goes on (done
steps are not run again, failed ones are tried again); a failing step is retried `retries` times,
then the next steps of its chunk are skipped (or `BatchError` with `on_error="stop"`).

## Field check before leaving the site

| Call | Description |
| --- | --- |
| `engine.fieldcheck.field_check(chunk, min_photos=3, resolution=None, quality=True)` | right after the alignment: the photos not aligned or blurred, the markers measured in too few photos, the coverage of every cell; report in `chunk.meta["field_check"]` |
| `engine.fieldcheck.coverage(chunk, resolution=None)` | the counts alone: `(counts, transform, heights)` |

**`engine.fieldcheck.field_check(...)`** lists the photos not aligned, the blurred ones (image
quality estimated where missing), the markers measured in no photo (with a reference), one photo or
two only, and the coverage: on a grid over the middle 98 % of the tie points (400 cells along the
longer side by default), at the height of the DEM or of the tie points of the cell (the empty cells
interpolated), how many aligned photos frame each cell (no occlusion: fast); a GeoTIFF of counts
(product `coverage`, -1 outside the area). The report in `chunk.meta["field_check"]` has
`weak_fraction`, `weak_area` m2, `median_photos`, `unaligned`, `blurred`, `markers`,
`tie_points_weak`.

## Precision of the alignment

| Call | Description |
| --- | --- |
| `chunk.estimate_precision(marker_px=0.5)` | standard deviations in metres along X, Y, Z of the CRS of cameras, tie points and markers, from COLMAP's covariance of the adjustment |
| `engine.precision.estimate_precision(chunk, ...)` | the same as a module function |
| `engine.precision.dem_precision(chunk, max_side=1024)` | sigma Z of the tie points interpolated over the DEM, GeoTIFF product `dem_precision` |
| `engine.precision.precision_at(chunk, x, y)` | sigma Z of the DEM at a point |
| `engine.precision.tie_point_precision(chunk)` | the tie points with theirs |
| spot heights | the precision of the DEM where a spot height is taken is kept with it (`precisione_q`) |
| `bim.ifc.export_chunk_ifc(..., quote=...)` | the spot heights in the IFC as `IfcAnnotation` (`SpotHeight`) (PredefinedType `SURVEY`) with `PyArchInit_Quota` (Quota, Precisione, US, ...) |
| `bim.ifc.spot_heights(quote)` | the spot heights of the project as points for the IFC export |

**`chunk.estimate_precision(...)`** sets the adjustment up as the camera optimisation does it
(control points held at their reference, else three tie points; calibration held) and takes
COLMAP's covariance of the camera poses (`pycolmap.estimate_ba_covariance`; tangent space of
cam_from_world, rotation perturbed as `Exp(2d) R`, translation added). Cameras: covariance of the
centre. Tie points and markers (two photos or more): the full covariance of the triangulated point,
`s^2 H^-1 + H^-1 H_pc S_cc H_cp H^-1` - its measurements (`s` = the reprojection error of the
adjustment, `marker_px` for markers) and the uncertainty of the cameras that see it. Datum: the
accuracy of the control points (or of the camera positions that place the chunk),
`a^2 (1 + d^2 / r^2)` per axis. Standard deviations in metres along X, Y, Z of the CRS:
`camera.meta["precision"]`, `chunk.meta["precision"]` (`datum`, `sigma0_px`, medians, `markers`),
tie points in `<data>/precision/tie_points.npz`. With a DEM, also the raster below. A new
alignment, optimisation or georeference drops it (`chunk.forget_precision()`). Synthetic trench:
tie point height errors / estimated sigma = 1.07 (RMS), cameras 0.5-0.7.

**`engine.precision.dem_precision(...)`** interpolates linearly (the nearest outside), in the CRS
of the DEM at most 1024 cells a side (as the precision maps of James et al., 2017, from the
covariance).

**spot heights**: the precision is written in `rilievo_originale` ("Fotogrammetria (±1,2 mm)",
PyArchInit has no column for it).

## Reconstruction region

| Call | Description |
| --- | --- |
| `chunk.region = engine.region.Region(center, size, rotation)` | an oriented box in world coordinates (`chunk.meta["region"]`) that bounds every product |
| `chunk.region = None` | no region |
| `chunk.reset_region(source="tie_points", margin=0.05, angle_deg=0)` | around the middle 98 % of the tie points (or the dense cloud), turned about the vertical |
| `engine.region.region_from_box(chunk, (xmin, ymin, xmax, ymax), zmin=None, zmax=None)` | over a plan rectangle, the heights from the points inside |
| `chunk.region_from_markers(a, b, c, thickness, extent="region")` | a thin box on the plane of three markers (label, key or target code): the axes of the plane and its normal towards the photos, `thickness` along the normal centred on the plane; the size in the plane from the region there was (`"region"`) or from the tie points (`"tie_points"`); CLI `ppg region-markers` |
| `engine.region.region_from_markers(chunk, a, b, c, thickness, extent="region", margin=0.05)` | the same as a module function; `margin` widens the extent taken from the tie points |
| `Region.contains(world)` | which world points lie inside the box |
| `Region.corners()` | the 8 corners of the box |
| `Region.footprint()` | the extent of the box in plan |
| `engine.region.inside_internal(chunk, pts)` | which points of the internal frame lie inside the region |
| `engine.region.depth_mask(...)` | the pixels of a depth map whose surface lies inside the region |
| `engine.region.crop_mesh(...)` | a mesh without the faces whose centre lies outside the region |

**`chunk.region = engine.region.Region(...)`**: depth maps (CPU and, afterwards, COLMAP's) have no
depth outside it, the dense cloud and the mesh are cut to it (a Poisson surface no longer balloons
beyond the object), so DEM and orthomosaic cover it only.

**`chunk.region_from_markers(a, b, c, thickness)`**: the plane is the one of
`engine.elevation.plane_from_markers` (`u` from `a` towards `b`, `v` perpendicular in the plane,
the normal facing the mean of the aligned cameras). With `extent="region"` and a region, the corners
of that region are projected on the plane and the new box takes their extent (a box projected on a
sloping plane grows by up to its height); without a region, or with `extent="tie_points"`, the
percentiles 1-99 of the tie points in the plane, widened by `margin`. The markers must have a
position (aligned photos, or placed by hand); three markers on a line, or a `thickness` that is
not greater than 0, raise `ValueError`. A marker given as a number is looked up as a target code
first, then as a key (`markers.gcp.resolve_marker`): with targets, give keys as labels or codes.

## Normal map

| Call | Description |
| --- | --- |
| `chunk.build_normal_map(source="auto")` | the normal map on the grid of the orthomosaic (same width, height, transform and CRS): an RGBA uint8 GeoTIFF, R east, G north, B up (`(n + 1) / 2 * 255`), A 255 where there is a surface under an opaque pixel; the product `normal_map` (`normal_map.tif`); CLI `ppg normal-map` |
| `engine.normalmap.normal_map_on_grid(chunk, source="auto", path=None)` | the same as a module function, to `path` (then not a product of the chunk) |

**`chunk.build_normal_map(source)`**: `"dem"` resamples the DEM on the grid (bilinear) and takes the
slopes with Horn's kernel; `"model"` casts a ray straight down on every cell centre (Open3D
`RaycastingScene`, tiles of 1024 x 1024 rays) and takes the normal of the face it meets, every
normal turned upwards; `"auto"` is `"model"` when the chunk has a model that Open3D can load and
read and that covers some cell of the grid, else `"dem"`. A model asked for by name that covers no cell
gives a map transparent everywhere (with a warning in the log); a DEM that covers none is an error. `chunk.meta["normal_map"]["source"]` says which one was used. A is 255 where the
orthomosaic is opaque (its alpha band, or its mask: nodata, an internal mask) and there is a normal;
R, G and B are 0 where A is 0. The grid is made and written in blocks of rows
(`engine.normalmap.NORMAL_BLOCK_ROWS`), so a large orthomosaic needs the memory of a block only. A
local chunk (no CRS) gives a normal map without a CRS, like its orthomosaic; an orthomosaic in
degrees is refused. It is the normal map
of the surface in plan (as Metashape's), to light a drawing from another side or to put the relief
under a drawing in QGIS; the normal map in tangent space of a light model is
`engine.normalmap.light_model`.

## Editing the DEM

| Call | Description |
| --- | --- |
| `chunk.edit_dem(polygon, method="plane", value=None, breaklines=None, keep_version=True, version_name=None)` | new heights for the cells inside `polygon` (chunk CRS) from those in a ring of three cells around it; returns `cells`, `dz_mean`, `dz_max`, `version` |
| `engine.dem_edit.fill_area(...)` | the same as a module function |
| `chunk.fill_dem_voids(max_width=1.0, max_area=None, keep_version=True, version_name=None)` | the voids (holes enclosed by heights) up to `max_width` m and `max_area` m2 (None: no limit) filled by harmonic interpolation from their edges, window by window; the ground outside the data and larger voids stay empty; returns `holes`, `cells`, `area`, `skipped`, `skipped_cells`, `skipped_area`, `version`; also `chunk.build_dem(..., fill_voids=width, fill_voids_area=area)` |
| `engine.dem_voids.mask_path(chunk)` / `mask_stats(chunk)` / `interpolated_at(chunk, x, y)` | the mask of the interpolated cells of the DEM in use (uint8, 1 between points at the build, 2 voids filled, 0 measured; tied to its DEM by the GeoTIFF tag `PPG_INTERPOLATED`), its counts, the value at a point |
| `engine.dem_voids.fill_voids_array(dem, resolution, max_width, max_area)` | the same on an array (NaN = empty): `(dem, filled mask, info)` |
| `engine.dem_edit.new_heights(known, target, method, value=None)` | the interpolation alone |

**`chunk.edit_dem(...)`**: `plane` (the best-fit plane), `linear` (triangulation of the ring, IDW
outside it), `idw`, `constant` (`value`, default the median of the ring); `breaklines` (lines
(N, 2) or (N, 3); without z the DEM at their vertices) keep their heights. The DEM as it was is
kept as a version first; a DEM of another program is edited as a copy in the chunk folder;
overviews refreshed in the window; `chunk.meta["dem_edits"]` lists the edits.

## TIN and break lines

The TIN of a chunk ([TIN and break lines](tin.md)) is the product `tin`: `tin/tin.npz` + `tin.json` in the chunk
folder, in local coordinates (world = local + `origin`, a round number of kilometres), `chunk.meta["tin"]`.

| Call | Description |
| --- | --- |
| `engine.tin.build_tin(chunk, source="dem", max_error=None, breaklines=None, boundary=None, spots=True, classes=None)` | builds and keeps the TIN; returns a `Tin`; CLI `ppg tin build` |
| `engine.tin.chunk_tin(chunk)` | the TIN kept by the chunk, or None |
| `engine.tin.tin_to_dem(chunk, resolution=None, name=None)` | the TIN rasterised as the active DEM (the DEM before kept as a version, "DEM dal TIN"); CLI `ppg tin dem` |
| `engine.tin.contours(tin, interval, base=0.0, index_every=5)` | contour lines, exact on the triangles: `[{"elevation", "index", "coords"}]` |
| `engine.tin.tin_contours(chunk, interval=None)` | the same on the chunk's TIN (default interval: about 50 levels); CLI `ppg tin contours` |
| `engine.tin.volume(tin, reference=None)` | exact cut and fill against a height or a plane `(a, b, c)`; CLI `ppg tin volume` |
| `engine.tin.tin_volume(chunk, reference=None)` | the same on the chunk's TIN |
| `engine.tin.export(tin, path, crs=None)` | `.dxf`, `.ply`, `.obj`, `.gpkg`, `.xml`/`.landxml`; CLI `ppg tin export` |
| `engine.tin.report(tin)` | the TIN in a few lines |
| `engine.tin.read_landxml(path)` | vertices and triangles of a LandXML surface |
| `engine.tin.triangulate(xy, constraints=None)` | the constrained Delaunay triangulation alone (`Triangulation`) |
| `archaeo.breaklines.records(chunk, frame=None)` | the lines drawn on the plan, or on the elevation `frame` |
| `archaeo.breaklines.new_record(kind, coords, attributes=None)` | a line record (`breakline`, `soft`, `boundary`) |
| `archaeo.breaklines.for_tin(recs)` | records as the `breaklines` of `build_tin` |
| `archaeo.breaklines.as_arrays(recs)` | records as (n, 3) arrays for `chunk.edit_dem(breaklines=...)` |
| `archaeo.breaklines.write_lines(recs, path, crs=None)` | `.dxf`, `.gpkg` or `.geojson` |

**`build_tin(...)`**: `source` `"dem"` refines the DEM until every cell is within `max_error` (default twice the
DEM's noise, the NMAD around a 3 x 3 median, and at least `FLOOR_CELLS` = a fifth of a cell; at most `MAX_VERTICES`
= 2 M); `"cloud"` takes the ground of the dense cloud (class 2, or `classes`) thinned to its spacing; `"spots"` the
spot heights and the break lines only. `breaklines` are dicts `{id, kind, coords}`: `breakline` constraint edges
(their heights from the line, or from the DEM at the vertices without one), `soft` vertices only, `boundary` a closed
constraint outside which no triangle is kept; `boundary` (a shapely polygon, world) does the same; `spots` puts the
chunk's spot heights in as vertices with their height. Crossing constraints are split at a new vertex.

**`Tin`**: `origin`, `xy`, `z`, `triangles` (counter-clockwise), `constrained` (vertex pairs), `spots`, `source`,
`info` (tolerance, rounds, `error_max`, `error_p95`, `warnings`); `world_xy`, `world_xyz`, `n_vertices`,
`n_triangles`, `save(folder)`, `Tin.load(path)`.

**`volume(tin, reference)`**: the keys of `archaeo.terrain.volume` (`area_m2`, `cut_m3`, `fill_m3`, `net_m3`,
`above_m3`, `below_m3`, `quota_min`, `quota_max`); with a reference, cut is the TIN below it, fill above it; with
None the lowest vertex is the floor and `cut_m3` the deposit above it.

**Without the native core** (`pyarchinit-photogrammetry-core` >= 0.7, API 10, the crate spade) `triangulate` uses
SciPy's Delaunay triangulation: constraints are ignored (`Triangulation.native` False) and `info["warnings"]` holds
`engine.tin.NOT_CONSTRAINED`; rasterisation, contours and volumes run the same formulas in NumPy.

`chunk.edit_dem(..., lines="drawn")` also keeps the heights of the break lines drawn on the plan that reach the area.

## Raster calculator

| Call | Description |
| --- | --- |
| `engine.rastercalc.rasters(chunk)` | every raster of the chunk the calculator reads, each a `Raster` with its `name` in the formulas, `label`, `path`, `source` (`product`, `version`, `multispectral`, `thermal`, `calculator`, `plugin`, `file`), the names of its `bands`, its size and cell |
| `engine.rastercalc.calculate(chunk, formula, name, grid=None, resolution=None, progress=None)` | the result of `formula` as `<chunk data>/calculator/<name>.tif`, on the grid of the raster `grid` (default: the first one of the formula) at `resolution` (default: its own); returns its entry of `chunk.meta["calculator"]` (`file`, `formula`, `inputs`, `grid`, `resolution`, `size`, `stats`) |
| `engine.rastercalc.parse(formula, catalog)` | the formula read against the rasters by name (`Formula`: its `inputs`, `evaluate(values)`); `FormulaError` (a `ValueError` with a `code`) says what is wrong |
| `engine.rastercalc.register(provider, owner=None)` / `unregister(entry)` | `provider(chunk)` names rasters for the calculator: dicts `name`, `label`, `path` (what a plugin's `context.add_rasters` does) |
| `ppg calc PROJECT FORMULA --name NAME [--grid RASTER] [--resolution M]`, `ppg calc PROJECT --list` | the same from the command line; `--list` prints the names |

**Names.** A product by its key (`dem`, `orthomosaic`, `slope`, `aspect`, `svf`...), a kept version by its
product and name (`dem_prima_dello_scavo`), the reflectance as `reflectance` with its bands by name, an
index by its name (`ndvi`) and its zones (`ndvi_zone`), the thermal orthomosaic (`thermal`,
`thermal_anomaly`), a result by its name, and every other GeoTIFF of the chunk folder by its folder and
file (`terrain_twi`, `satellite_<scene>_ortho`; its `ppg_name` tag is its label), unless a plugin names
it. The elevations are left out (a frame of their own), and so are images with no place.

**Formulas.** As in the raster calculator of QGIS: a band as `dem@1`, `"orthomosaic@2"` or
`reflectance@NIR`, a raster of one band also by its name alone; `+ - * /`, `^` or `**` (power), `%`,
`//`; `< <= > >= = == != <>` give 1 where true and 0 where false; `AND OR NOT` (or `and or not`);
`if(condition, a, b)`; the functions `abs sqrt exp ln log log10 log2 sin cos tan asin acos atan atan2
degrees radians hypot floor ceil round min max mean clip where isnan coalesce` and the constants `pi e
nan`. A cell where an input has no data (its nodata, NaN, the transparent part of an orthomosaic) has
no data in the result, unless `isnan` or `coalesce` fill it; a division by zero or an overflow gives no
data, also for what follows in the formula (`coalesce(a / b, 0)` fills it). `&`, `|`
and `~` are refused (they bind tighter than the comparisons in Python's grammar: `AND`, `OR`, `NOT`
instead). The formula is read with `ast` and only what is listed here is computed: no attribute, no
call of anything else, never run as Python.

**The result.** 32-bit floats, NaN where no data, on the grid of `grid` (or at another `resolution` over
the same bounds); the inputs on another grid, also in another reference system or in none (a local
chunk), are resampled onto it (bilinear, nearest for integer rasters: zones, classes); computed in
blocks of 1024 x 1024 cells (the size is limited by the disk), with overviews; the formula is in the
GeoTIFF too (tag `ppg_formula`). The window shows it on a ramp between its 2nd and 98th percentiles
and puts it into the QGIS project.

## Coregistering DEMs

| Call | Description |
| --- | --- |
| `archaeo.coreg.coregister(reference_path, dem_path, out_path=None, stable=None, exclude=None, tilt=True, max_iter=10, method="auto", search=None)` | a DEM moved onto a reference over the ground that did not change, also from metres away; returns a `Coregistration`, writes the DEM moved with `out_path` |
| `chunk.coregister_dem(reference, stable=None, exclude=None, tilt=True, max_iter=10, method="auto", name=None)` | the DEM of the chunk moved onto another chunk, `(chunk, version id)` or a file; kept as the active version |
| `coreg.coregister_chunk(chunk, reference, ..., search=None)` | the same as a module function |
| `coreg.reference_dem(reference)` | path, label and keys of a reference |
| `coreg.summary(result)` | one line: shift, bias, tilt, NMAD before and after |
| `coreg.bilinear(z, transform, x, y, strict=True)` | heights of a grid at points (NaN outside) |
| `coreg.xdem_available()` | whether `method="xdem"` can be used |

**`archaeo.coreg.coregister(...)`** works on the *stable ground*: the cells present in both DEMs,
not steeper than `max_slope` (60 degrees: walls and the sides of a trench), inside `stable` and
outside `exclude` (shapely geometries in the coordinates of the DEMs, or for `stable` a boolean grid
of the reference), without the cells that changed - further than `k` (3) NMAD from the median
difference, looked for again at every iteration. The model is the one of Nuth & Kääb (2011): a DEM
that shows the ground shifted by `a` towards the azimuth `b` differs on a slope `α` facing `ψ` by
`dh = a cos(b - ψ) tan α` (that is `-∇z · (dx, dy)`, with the slope of the reference, Horn). The two
components of the shift are fitted by least squares with Huber weights *together with* the vertical
bias and, with `tilt`, a plane: fitted one after the other, a tilt is taken for a shift on a hill
whose sides face its directions (a tell, a mound). The DEM is shifted by what was found (bilinear) and
the fit done again until the shift changes by less than `tolerance` (0.01 cell) or after `max_iter`
iterations; the first one leaves no cell out and fits no tilt, the shift being still in the
differences. Then the vertical bias (median) and the tilt (robust plane) are measured again on the
DEM shifted. On flat ground, or where the slopes all face one way (a plane, a straight valley along
it), a horizontal shift cannot be told from a vertical one - and changes no volume: the part that
cannot be measured stays 0 and `horizontal` is False. DEMs of more than 2 million cells are measured
on a regular sample of the reference (`max_samples`, `step`), with slopes from the full-resolution
neighbours. The two DEMs may have different grids; different coordinate systems or rotated rasters
raise `ValueError`, and so do DEMs that do not overlap or differ almost everywhere.

**Shifts of metres.** The fit is a local one: it finds a shift only when it is shorter than the
scale of the relief (about 1.5 m on ground with waves of 0.4-3 m), and two surveys georeferenced
with different GPS are metres apart. So the slopes of the two DEMs are first correlated at every
shift at once: both are averaged on a lattice of at most 512 cells a side (at least 2 cells of the
reference each), smoothed alike, and the normalised cross-correlation of their slope vectors (east,
north) is computed by FFT with the masks of both - only the cells present in both at a shift count,
so irregular outlines and partial overlaps do not matter - at the shifts where the two overlap by at
least 30 % of the most they can. Slopes rather than heights or hillshades: they do not see the
vertical bias (metres between two GPS), a tilt only adds a constant to them that the normalisation
takes away, and they do not depend on the direction of a light. A correlation rather than a
coarse-to-fine pyramid of the fit: it tries every shift, so how long the shift is does not matter,
only that the ground shows something - the slopes of a tell, the walls of a trench, the few ditches
of a level field - whereas a pyramid of fits reaches further only where the ground has relief at
larger scales (a tell, not a level field with a few features). The best four shifts are correlated
again without the cells that changed there (the steep walls of a pit dug in between, vegetation
that grew), and the best of them is taken when it correlates at least 0.2, no shift elsewhere comes
within 10 % of it (else `ambiguous`: ground that repeats itself - ploughing, rows of vines, a grid of
pits) and the shifts nearly as good do not spread along a line (one long ditch, furrows: `ambiguous`
too); flat ground and DEMs of different ground give `none`. `search` (metres) limits the shifts
looked at (`0`: no search); when a clearly better match lies further, the best one within reach
only looks like the ground and is not used (`beyond`).

The fit is always run from the DEM as it is: when it ends within 1.5 cells of the search of the
shift found (`confirmed`), nothing else is done - the few centimetres between the phases of an
excavation give the same result as before. Otherwise it is run again from the shift found and kept
(`used`) only if it leaves at most half as much of the sloped ground (at least 3 degrees: the ground
that tells a horizontal shift) in disagreement - beyond `k` times the smaller NMAD of the two fits -
and agrees on at least 5 % of it more; else the fit from the DEM as it is stays (`rejected`). The
NMAD does not decide: on level ground with a few features, the features a wrong shift leaves out of
place are taken for ground that changed and the NMAD of the rest is as small, and reading a DEM
between its cells averages its noise, so the NMAD also depends on where the shift falls between the
cells. DEMs that do not overlap as they are (a GPS error larger than the surveys) are coregistered
from the shift found when the fit settles there (`nmad_before` is then None); without the search
they raise `ValueError`. A direction the slopes cannot measure is not moved by the fit: it stays 0,
or where the search put it. Coregistering DSMs of ground whose vegetation changed between the
surveys (crops, bushes), the search may find nothing: coregister the DTMs
(`chunk.build_dem(..., classes=[2])`).

The `Coregistration` gives `dx`, `dy` (the DEM showed the ground that far east and north of the
reference), `dz` (that much higher at `centre`, the centre of the DEM), `tilt_x`, `tilt_y` (metres
per metre), `nmad_before`, `nmad_after`, `rmse_before`, `rmse_after`, `median_before`, `median_after`
(on the stable cells), `cells` (stable at the end), `compared`, `step`, `iterations`, `converged`,
`horizontal`, `initial` (what the search did: `off`, `none`, `ambiguous`, `beyond`, `confirmed`,
`used`, `rejected`), `initial_shift` (the shift it found, metres east and north), `initial_score`
(the correlation of the slopes there), `search_cell` (its cells, metres), `method_used`
(`"search+nuth_kaab"` when the fit started from the search), `stable_index` (rows and columns of the
stable cells on the grid of the reference), `to_dict()` and `correction(x, y)`; `summary()` says
what the search did. The DEM written is `z(x + dx, y + dy) - (dz + tilt_x (x - x0) + tilt_y (y -
y0))` on the grid of the input DEM, float32 with NaN where empty (BigTIFF when needed, overviews).
On a synthetic survey of 1 cm cells shifted by 7 and -4 cm, raised by 1.5 cm and tilted by 1.8 mm/m,
with a pit dug in between, the shift comes back within a thousandth of a cell, `dz` within 0.2 mm,
the NMAD on the stable ground goes from 15 to 1 mm (the noise) and the volume of the pit is right
within 0.2 % (11.5 % off before). Two surveys 4.3 m east and 2.7 m south of each other, 3 m higher
and tilted by 2.2 mm/m, overlapping on 80 % of their area, with a pit dug in between, on rough ground
whose relief is all shorter than the shift: the search finds the shift within a tenth of its cells,
the fit within a thousandth of a cell, the NMAD goes from 21 cm to 3 mm and the volume of the pit is
right within 0.2 % (without the search the DEM stays where it is: three quarters of the pit missing
and 0.56 m³ of fill that is not there). 4 million cells take 3 s and 36 million 15 s, about a second
of which for the search.

**`chunk.coregister_dem(...)`**: the DEM as it was is kept among the versions (`versions`), the
moved one becomes the active DEM in the chunk folder, named `name` or "DEM coregistrato su
<reference>"; `chunk.meta["dem"]["coregistration"]` keeps the measures with `reference`,
`reference_chunk`, `reference_version`, `version` (the DEM kept) and `when`. A reference that is the
DEM itself raises `ValueError`.

**`method="xdem"`** uses the library xdem (`pip install pyarchinit-photogrammetry[coreg]`; not in
`all` nor in the packaged application): `NuthKaab` and, with `tilt`, `Deramp` of the first order,
fitted on the stable ground of this module (the cells that changed found on the differences before
coregistration), without the initial search: DEMs metres apart need `"auto"`. What xdem applied is
measured on its result, so the shift, bias and tilt read as above; when the grids differ the result
covers the part of the DEM on the grid of the reference. `"auto"` and `"nuth_kaab"` are the
implementation of the program.

## Elevations: orthophoto and relief on a plane or a cylinder

A frame maps a raster cell `(u, v)` (u along the surface, left to right as the viewer sees it, v up,
metres) and a depth `d` (towards the viewer) to the world: `engine.elevation.Plane(origin, u_axis,
v_axis)` (`normal = u x v`) or `Cylinder(centre, axis, radius, inside, start)` (inside: seen from the
axis, a well or an apse; outside: a tower or a column). The surface of a cell is the first hit of a
ray from the viewer side on the model, kept within `depth=(dmin, dmax)` (what stands in front of
`dmax` - scaffolding, a section left in front of the wall - is passed through).

| Call | Description |
| --- | --- |
| `engine.elevation.plane_from_line(chunk, p1, p2, side=None)` | the vertical plane through a wall trace (plan points), seen from `side` (default: where the photos are) |
| `plane_from_points(points, toward=None)` | the plane of three or more world points (markers on a wall) |
| `plane_from_markers(points, a, b, c=None, d=None, toward=None, heights=True)` | the plane of markers with the axes chosen, as Metashape's planar projection: u from `a` towards `b` (0 at `a`), v along `c` -> `d` or perpendicular and upwards; facing `toward` (the cameras) |
| `plane_from_view(centre, toward, up, heights=True)` | the plane of a view: through `centre`, facing `toward`, v along the `up` of the screen |
| `with_heights(plane)`, `heights_measured(frame)` | v made the world height when the v axis is vertical within a degree; whether it is |
| `cylinder_from_circle(chunk, points, inside=True, axis="vertical", axis_points=None, depth=None)` | the cylinder through a circle fitted to plan points; its axis by `cylinder_axis`, kept in `Cylinder.tilt` |
| `cylinder_axis(chunk, circle, method="vertical", points=None, tolerance=0.3, depth=None)` | the axis of a cylinder and `info` (`method`, `tilt_deg`, `azimuth_deg`, `residual_m`, `centre_z`) |
| `build_elevation(chunk, frame, resolution=None, name=None, depth=None, blending="mosaic", colour_correction=None, ghosting=False, fill_holes=True, progress=None, workers=None, max_angle=80, bounds=None, kind="elevation", scale=None, u_map=None, texture=None, extend=None, heights=None, skip_backlit=False)` | orthophoto and relief (`d`, float32) of the frame as GeoTIFF in frame metres, listed in `chunk.meta["elevations"]`; `kind="section"` keeps only what lies behind the plane and saves the profile; `scale` by default `cylinder` on a cylinder, `wall` on a wall path; `extend` and `heights` for a wall path; `skip_backlit` leaves out the backlit photos |
| `build_like(chunk, entry, name=None, progress=None, workers=None, source=None, same_frame=False)` | an elevation of `chunk` on the frame and grid of `entry` (this chunk's or `source`'s, in the same reference system): the same pixels, to compare campaigns |
| `same_crs(a, b)` | two reference systems of chunks compared by meaning, not by text |
| `wall_map(surface)`, `wall_length(entry)` | the `u_map` that makes u the length along the wall; the length of the wall all round |
| `cut_profile(chunk, frame, bounds=None, simplify=0)` | the line where a plane cuts the model, polylines of `(u, v)` |
| `read_profile(chunk, entry)`, `write_profile_dxf(chunk, entry, path)` | the profile of a section; as a DXF in the coordinates of the elevation (layers PROFILO, MARKER) |
| `markers_on(chunk, entry)` | `(label, u, v, d)` of the markers lying on an elevation |
| `elevations(chunk)` | the elevations of a chunk |
| `elevation_paths(chunk, entry)` | the orthophoto and relief files of one |
| `remove_elevation(chunk, id)` | removes one |

**`build_elevation(...)`** runs the orthomosaic engine on the frame (same photo choice, blending,
colour correction) and writes the files in `<chunk data>/elevations/<id>/` (frame in the tags and
in `frame.json`). `bounds=(u0, v0, u1, v1)` builds only that part (what a view shows); without it the
part of the model inside the depth band. The entry says `kind`, `bounds`, `v_is_height` and, for a
section, the `profile` file. CLI: `ppg elevation`.

**The axis of a cylinder.** `cylinder_axis` methods: `vertical` ([0, 0, 1], centre at height 0, v = the
height); `region` (the local Z of `chunk.meta["region"]`, ValueError without a region); `crest` (the upward
normal of the plane of the crest: the highest model vertex every 5 degrees within the radial band `depth`,
default (-3, 3) m, a plane fitted twice without the points over 3 MAD; ValueError when the 90th percentile
of the residuals is over `tolerance`); `points` (two world points, bottom and top, at least 1 m apart). The
azimuth is where the top of the axis leans (0 = north, clockwise). A tilted axis passes through the tower's
centre: the wall (the vertices within `depth` of the plan circle) seen along the axis, a circle fitted there
(`info["fitted_radius"]`), the axis' point at `centre_z` in `info["centre"]` - v = 0 there (the crest's mean
height, the points' midpoint, the model's mid height); `points` also gives `info["points_drift_m"]` and
`info["points_angle_deg"]`: the wall (the band's vertices on the robust circle, not the ground) seen along the points' line, circles fitted to its lowest and highest fifth,
the drift of their centres and the angle it makes - how far the line is from parallel to the tower. With a tilted axis v is the distance along it. The tilt is written in the
frame (`"tilt"`) and in the entry (`entry["tilt"]`).

**The scale on the wall.** `Cylinder(..., u_map=[[theta_deg, u], ...])`: theta from `start` in the direction
u grows, a full turn, both columns increasing; `point` and `coords` interpolate it both ways. Without it
u = theta x radius. `build_elevation(scale="wall")` measures the median depth of the wall in columns of 1
degree, builds the map with the length of the wall's trace (from -180 degrees, u = 0 at `start`: the seam
stays where it is without a map) and builds the development on it; `entry["scale"] = "wall"`. With
`scale="cylinder"` a frame's map is left out (the development is on the cylinder, as asked). Entries
without `tilt` and `u_map` are vertical and on the cylinder, as before 1.7.1.

**The same grid in another chunk.** `scale="wall"` measures the map again on the relief of the chunk it builds
in, so another campaign on the same wall would get another grid. To keep it: `build_elevation(..., u_map=map)`
(the development on that map, `scale` then "wall"), `scale="keep"` (the frame as it is: a frame read with
`frame_from_dict(entry["frame"])` keeps its map, a cylinder without one stays on the cylinder), or
`build_like(chunk, entry, source=None)` - the frame with its map, the resolution, `bounds`, depth band, kind,
blending, colour correction (on or off, measured again on this chunk's photos), ghosting filter, hole filling and
maximum angle of `entry`, so both orthophotos and reliefs lie on the same pixels. Not copied: the patches and the
drawings of the source elevation. The chunks must be in the same reference system, compared by meaning
(`same_crs`; ValueError otherwise). Two LOCAL chunks have worlds of their own: an elevation of another chunk with a
local frame is refused unless `same_frame=True` says the two are in the same frame (aligned, merged, oriented on
the same markers) - otherwise the grid could be empty or misplaced in silence. Without `name` the new one takes the
source's name made distinct ("Torre (2)"). The new entry says `grid_of` (the id of `entry`), and `grid_of_stale`
when the source was built in a transform of another scale (also in the log). CLI: `ppg elevation --like ID
[--like-chunk CHUNK] [--same-frame]`.

**Backlit photos.** `elevation.blown_share(cam)` is the share of the pixels of a photo (read reduced by 4) with all
three channels at `BLOWN_LEVEL` (250) or over; `build_elevation(..., skip_backlit=True)` leaves out the photos over
`BACKLIT_SHARE` (0.02), the entry says `skip_backlit` and `backlit_skipped`, the colour correction is measured on the
photos kept for that build only; `RuntimeError` when every photo is backlit. `build_like` builds as the source was
built. CLI: `ppg elevation ... --skip-backlit`. Only the photos that see the part built are opened and looked at
(`elevation.photos_seeing(chunk, surface)`: a grid of points of the frame projected in each photo, poses and sensors
only), and their shares are kept in `chunk.meta["blown_shares"]` (camera key -> size, time, share; no path, so a moved project
keeps them): a later build, a rebuild or a campaign of the same chunk decodes only the photos whose file changed
(`elevation.blown_shares`).

### Walls traced on the plan

A wall traced on the plan is the frame `engine.wall_path.WallPath` (also `elevation.WallPath`, `kind` "path"): a
line of the plan (x, y in the chunk's system) with an arc at each vertex, so that its normal turns without a jump -
in front of a convex corner the strip fans out, in a re-entrant corner it does not fold. `u` is the length along the
line (through `u_map`, `[s, u]` pairs: the length on the face), left to right as the viewer on the right of the
direction of travel sees it; `v` is the height (world Z); `d` the offset along the normal, towards the viewer. Where
two parts of the line are equally near (the centre of an arc, half way across a room) the frame ends a `CLEARANCE`
(0.02 m) short of that place: no world point is seen twice. `frame_from_dict` reads `"path"`, `"cylinder"`,
`"plane"` (or no kind); another kind is a `ValueError`.

| Call | Description |
| --- | --- |
| `WallPath(vertices, radius=DEFAULT_RADIUS, radii=None, u_map=None, clicked=None)` | the frame; `point(u, v, d)`, `view(u, v)`, `coords(p)` (NaN outside its limits), `max_depth_at(u)`, `min_depth_at(u)`, `length()`, `min_radius()`, `corners()` (`s`, `u`, `angle_deg` - positive when convex -, `radius`, `xy` of each corner), `u_of(s)`, `s_of(u)`, `trace_line(u0=None, u1=None)` (the plan line with its sharp corners), `to_dict()` |
| `wall_path.TraceRefused(reason, message="")` | a `ValueError`; `reason` in `REASONS`: `points` (fewer than two different points), `crosses` (the line crosses or touches itself), `turns_back` (a turn over `MAX_TURN_DEG`, 170), `side` |
| `wall_path.corner_radii(vertices, front=0.5, back=0.5)` | the arc of each vertex: `front + CLEARANCE`, less at a sharp turn, so a re-entrant corner keeps the depth in front |
| `wall_path.ordered(points, side)`, `smooth_trace(points, sigma)` | the line in the viewer's order; a line clicked with many points smoothed over `sigma` m |
| `engine.wall_trace.side_votes(chunk, points)` | `{"left": weight, "right": weight}`: the aligned photos on either side, each weighted by how it sees the face (a nadir photo weighs nothing) |
| `wall_trace.side_of(chunk, points, side="auto")` | `"left"` or `"right"`: a word as it is, a plan point `(x, y)` on the viewer's side, or `auto` (the photos) |
| `wall_trace.snap_trace(chunk, points, side="auto", band=2.5, heights=None, step=0.05, samples=40, progress=None)` | the clicked line moved onto the face of the model, one straight stretch at a time: `points`, `snapped`, `shift` (per vertex), `median_shift`, `max_shift` (the band at most, but at a corner), `segments` (each with `kept`: the line found was not taken - beyond the band, or another face than its neighbours'), `kept` |
| `wall_trace.path_from_trace(chunk, points, side="auto", front=0.5, back=0.5, snap=True, band=2.5, heights=None, smooth=0.0, clicked=None)` | `(WallPath, report)`; the report says `side`, `snapped`, `median_shift`, `max_shift`, `kept`, `length`, `corners` |
| `elevation.face_map(surface, samples=200)` | the `u_map` that makes `u` the length on the face (columns of `FACE_COLUMN`, 0.01 m; a column is face where the model is met at `FACE_ROWS`, 10 %, of its heights; `NoSurface` when none is) |
| `elevation.height_range(chunk, frame, depth, span=None)` | the heights `(v0, v1)` of the wall along the line (0.5 and 99.5 percentiles of the model in the band), rounded outward to `HEIGHT_STEP` (0.05 m) |
| `elevation.NoSurface` | a `ValueError`: no face along the line |
| `elevation.traces(chunk)`, `trace_layer(chunk)`, `TRACES_LAYER` | the traces of the elevations of a chunk (not sections): `id`, `name`, `kind`, `geometry` (GeoJSON LineString), `length_m`; as the line layer "Tracce dei prospetti" (`etichetta`, `prospetto`, `prospetto_id`, `tipo`, `lunghezza_m`) |

**`build_elevation` on a wall path.** `depth` is by default 0.5 m in front of the line and 0.5 m behind it, limited
per `u` by the frame; without `bounds` the part built is the trace from end to end, prolonged by `extend=(before,
after)` metres along the end tangents, between `heights=(v0, v1)` (default `height_range`). `scale="wall"` (the
default) measures `face_map` and keeps it in the frame (`entry["scale"]` "wall"); `scale="trace"`: `u` along the line;
`scale="keep"`: the frame as it is; `u_map`: that map. `bounds` are in metres of that `u` and are given instead of
`extend` and `heights`. No section is made on it. The default name is "Prospetto del muro". `wall_length(entry)` is
the length of the wall from one end of its trace to the other on the face. A tilting orientation of a chunk with path
elevations is refused (`orient.OrientRefused`, `"path_elevations"`, with their names) before anything changes; a turn
about Z, a shift and a scale move the vertices, the arcs and `u_map` with the chunk.

**Drawings.** The 3D placement of the drawings of a path elevation (`world_tables`, the world GeoPackage, the 3D
DXF, `elevation_drawings.drawings(world=True)`) densifies each geometry to `max(2 x resolution, PLACE_STEP)` (0.02 m)
and puts every vertex at `frame.point(u, v, d)`, `d` read on the relief; a gap of the relief up to `PLACE_GAP`
(0.25 m) along `u` is bridged. `elevation_drawings.transfer` onto a path elevation moves a record only when every
vertex lands on the frame, inside its depth band and within `max(3 x resolution, 0.05)` m of its relief.

**Campaigns: `engine.elevation_groups`.** The elevations of one wall in several chunks, built on one grid, are kept as
a group in `chunk.meta["elevation_groups"]` (`KEY`) of the reference chunk: `id` (`g` + 8 hex), `name`, `reference`,
`members` (`chunk`, `id`, `date`), `composite`.

| Call | Description |
| --- | --- |
| `build_on_chunks(doc, chunk, entry, chunks, same_frame=False, dates=None, progress=None, workers=None)` | `entry` built again on each of `chunks` (`build_like`), each a member of its group: `{"group", "built": [(chunk, entry)], "refused": [{"chunk", "code", "reason"}], "empty": [labels]}`; `code` in `CODES`: `already`, `no_model`, `crs` (with `theirs` and `mine`), `local`; a failure keeps what was built (`exc.campaigns`) |
| `campaign_date(chunk)`, `parse_date(text)` | the date of a campaign: `chunk.meta["date"]`, else the median EXIF date of its photos; `YYYY-MM-DD` |
| `groups(chunk)`, `group_of(doc, chunk, eid)` | the groups kept in a chunk; `(reference chunk, group)` of an elevation, or None |
| `new_group(chunk, entry)`, `add_member(group, chunk, entry, date=None)`, `set_date(group, chunk_key, eid, date)` | a group and its members, by hand |
| `members(doc, chunk, group)` | the members resolved: `chunk`, `entry`, `date`, `label`, `record`, by date (undated last) |
| `engine.elevation_sheet.comparison_sheet(doc, chunk, group, out_path, title=None, max_width=6000, dpi=200, progress=None, overwrite=True)` | the comparison sheet (PNG or JPEG, a PDF beside it): bands on one `u` axis, heights every `HEIGHT_TICK` (0.5 m), corners dashed; returns `image`, `pdf`, `factor`, `px_per_m`, `bands`, `v_ticks`, `u_ticks`, `corners`, `skipped`, `reasons`, `codes` (`gone`, `grid`, `shift`); `FileExistsError` with `overwrite=False` when a file is there |
| `engine.elevation_composite.composite(doc, chunk, group, threshold=0.15, name=None, match=True, progress=None)` | the composite in the reference chunk: per cell the most recent campaign, an older one deeper by more than `threshold` (`DEEPER`) or where the cell is empty; `match` the colours (gain held to `GAIN_LIMITS`, 0.5-2; the mean only under `MATCH_MIN_CELLS` shared cells); made again in place; `sources.tif` per cell; `Undated` (a `ValueError`) while a campaign has no date |
| `elevation_composite.is_stale(doc, chunk, entry)`, `composites(chunk)`, `undated(doc, chunk, group)`, `match_colours(rgb, reference, where, info=None)` | whether a composite is to be made again (a source built again, patched, gone, or the campaigns or their dates changed); the composites of a chunk; the campaigns without a date |
| `elevation.entry_from_rasters(chunk, like, rgba, relief, name=None, kind="composite", extra=None, replace=None)` | an elevation made from rasters on the grid of `like`; `source` "rasters"; patches refused on it (`patches.CompositePatched`) |
| `elevation.source_stamp(entry)`, `grid_of(entry)`, `new_build()` | the stamp of a build and its patches; `(origin, shape)` of the grid; the mark of one build |

**Finishing: `engine.elevation_finish`.** An export: the elevation is not changed.

| Call | Description |
| --- | --- |
| `finish(chunk, entry, out_path, fill=True, mask=True, level=True, targets=True, reduce=1, quality=92, max_hole=0.5, progress=None)` | the elevation finished and written as a JPEG or an RGBA GeoTIFF (with the elevation's transform and tags, `ppg_finish`): targets (`TARGET_HALF_SIDE`, 0.18 m) made holes, holes filled (`fillable`: up to `max_hole` always, larger where the relief has surface, else an opening counted in `openings`), colour levelled (Lab, `LEVEL_SIGMA_PX` 250), outside the span masked; refused inside the project's data, over `MAX_PIXELS` (it names the `reduce` that fits) |
| `span(valid)`, `fillable(holes, measured, cell, max_hole=0.5)`, `fill_holes(rgb, valid, holes)`, `level_colours(rgb, valid, sigma=250.0)`, `inside_folder(path, folder)` | the steps, one by one |

**Automatic tracing: `engine.wall_auto`.** On the DEM of the chunk.

| Call | Description |
| --- | --- |
| `follow(chunk, points, mask=None, radius=2.0, progress=None)` | the line between the clicked ends (and via points, in order) along the crest: `{"points", "on_ridge", "cell"}`; `on_ridge` under 0.5 is weak; `FollowRefused` (`points`, `outside`, `no_path`); `RuntimeError` without a DEM |
| `proposals(chunk, min_height=0.3, min_length=3.0, radius=2.0, progress=None)` | the walls of the plan as candidate lines, longest first |
| `sam_mask(chunk, segmenter, points, margin=10.0, max_side=1536)` | `(mask, transform)` of the wall on the orthophoto cut by SAM 2.1 (a worker process) from the clicks, for `follow(mask=...)` |
| `crest_map(dem, resolution, reach=2.0)` | `(height, centred, walled)` of each cell: how much it stands above the ground on both sides within `reach` m (the ground looked for only up to the first cell `BLOCK` = 0.10 m higher), how near the middle of the top it is (0-1), and whether one side is a taller structure (`STEP_RISE` 0.5 m; strength times `STEP_WEIGHT` 0.5); the DEM opened and closed by a disc of `SMOOTH` 0.1 m first |
| `strength_map(dem, resolution, ortho=None, mask=None, radius=2.0)`, `least_cost(strength, start, goal, resolution)`, `simplify_line(points, tolerance=0.1)` | the pieces |

**Command line.** `ppg elevation P --path "X1,Y1 X2,Y2 ..." [--side auto|left|right|X,Y] [--extend A,B]
[--heights V0,V1] [--snap] [--snap-band 2.5] [--smooth 0] [--scale wall|trace] [--skip-backlit]` (the line as
given unless `--snap`; `path_from_trace` itself snaps by default, the program's callers pass `snap` explicitly);
`--like ID --chunks "A,B" [--dates "A=YYYY-MM-DD,..."] [--same-frame]`; `--like ID --compare OUT [--title T]
[--overwrite]`; `--like ID --composite [--deeper 0.15]`; `--like ID --finish OUT [--no-fill] [--no-mask] [--no-level]
[--no-targets] [--reduce N] [--max-hole 0.5]`. See [the guide](gui/processing.md#a-wall-traced-on-the-plan).

### Drawings on elevations and sections

The window keeps what is drawn on an elevation or a section in its own frame:
`chunk.meta["drawings"]["frames"][<elevation id>] = {"units", "quote", "points", "stones"}`, in `(u, v)` metres;
the plan drawings stay at the top of `chunk.meta["drawings"]` (projects without `frames` read as before).
`MainWindow.drawings_frame` is None on the plan, the elevation id while one is shown. A spot height on an
elevation keeps `u`, `v` and has `x`, `y`, `quota_q` = its world point on the surface.

| Call | Description |
| --- | --- |
| `engine.elevation.world_of(entry, u, v, d=None, chunk=None)` | the world point (chunk CRS) of `(u, v)` at the depth `d`; `d` None: on the surface, from the relief (needs `chunk`; None where the relief has no value) |
| `relief_at(chunk, entry, u, v)` | the depth of the surface at `(u, v)` |
| `frame_drawings(chunk, id)` | the drawings kept with the elevation `id` |
| `export_drawings(chunk, entry, folder, scale=None, stem=None, raster=False, dxf_3d=True)` | `{"dxf", "svg", "png", "gpkg", "gpkg_world"}` (+ `"dxf_3d"`, `<stem>_disegni_3d.dxf` in the coordinates of the survey, with `dxf_3d`; + `"ortho"` with `raster`): DXF in `(u, v)` (layers US, USM, QUOTE, PIETRE, PUNTI, PROFILO), SVG at 1:`scale` over the orthophoto, PNG, the GeoPackage unfolded (table `frame` with the plane; `unita`, `quote`, `punti`, `pietre` in `(u, v)`, no CRS, with a `geom_world` WKT column) and the GeoPackage in 3D on the survey |
| `world_tables(chunk, entry, data=None, trace=False)`, `write_world_tables(con, tables, srs_id, prefix="")` | the drawings placed on the survey in 3D (`unita`, `quote`, `punti`, `pietre`, `profilo` of a section; with `trace`, `traccia`: the plan trace at the middle height with `nome`, `prospetto`, `prospetto_id`, `tipo`), in the CRS of the elevation (`entry["crs"]`); on a wall path every vertex is put on the surface of the wall; written with Z into an open GeoPackage |
| `io.qgis_link.LiveLink.write_elevations({id: (crs, tables)})`, `elevation_tables()` | those tables in the live GeoPackage as `prospetto_<id>_<name>` (one-way), also read by the RustGIS link (`RustGisLink.refresh_elevations()`) |
| `io.qgis_link.PLAN_TABLES`, `two_way_tables()`, `plan_identities(layers)` | the tables of the other drawings of the plan (`poligoni`, `curve`, `linee`, `punti`), read back by `LiveLink.read_changes()` like the two-way ones; every table read back; `{ppg_id: (table, layer, attributes)}` of the features of the layers of the 2D view as `LiveLink.write` identifies their rows. A layer given to `LiveLink.write` with `"sent": False` (hidden in the *Layer* pane) is held: identified with the others, its rows leave the file and its record (nothing read back as deleted) until it is sent again; the free drawings of a layer not visible (`free_drawings.set_layer(..., visible=False)`) likewise; `RasterView.layer_shown(name, shown)` is emitted when a layer is shown or hidden. The window keeps the edits of the layers it does not draw itself in `chunk.meta["plan_edits"]` (`{layer: {"rev", "changed", "deleted", "added"}}`) |
| `io.qgis_link.live_vectors(path)`, `layer_subset(layer)`, `project_layers(qgs)`, `layers_not_in_project(have, vectors)`, `feature_kind(attrs, default)`, `legacy_identities(layers)` | the layers `build_project` gives QGIS for the drawings of the plan: one for each layer with rows in the live GeoPackage, filtered on the column `layer` (`"subset"`) with its name as the default of that column (`LiveLink.free_vectors()` does the same for the free drawings, `elevation_tables(filled=True)` leaves the empty tables out); the `(table, layer)` a written `.qgs` shows and the layers it does not show yet; the kind of a feature from its own geometry (its table); `{identity up to 1.7.8: identity now}` of the features of a layer of lines and polygons |
| `io.qgis_link.build_project(..., restyle=False)`, `io.qgis_styles.harvest(qgs)`, `qml_for(qgs, key)`, `kept_styles(qgs)`, `reset(qgs)`, `ensure_default_styles(con, tables)`, `user_default_tables(gpkg)` | the project of the user kept: left alone when it shows every layer, updated in place by QGIS's Python otherwise (`report["kept"]`, `"added"`, `"removed"`, `"restyled"`); the styles changed by hand in QGIS kept as `.qml` in `<project>_stili/` and given to the layers written again; `restyle` gives the program's layers its style again; the program's default style of each live table in `layer_styles`, written once, a default saved in QGIS respected |
| `PyArchInit.register_elevation_media(chunk, entry, paths, sito=None, link_us=None)` | the DXF and SVG registered as media "Prospetto"/"Sezione" of the site (thumbnail: `paths["png"]`), ids kept in `entry["media"]`: a later call writes the files and previews again under the same ids and links the US added since |

The window keeps the plan's drawings in `units`, `quote`, `probe_points` and `stones` whatever is shown, and those of
the elevation shown in `frame_units`, `frame_quote`, `frame_points` and `frame_stones`; the drawing tools, the layer
redraw and Modifica > Annulla work on the sets shown (`shown_units`...). The QField package carries the plan drawings
only; the QGIS live link adds the elevations' drawings in 3D.

`engine.elevation_drawings` (since 1.10.0) reads and changes the drawings of an elevation outside the window - for
plugins, scripts and the command line. The stored format is the one above (`frames[<id>]`: `units`, `quote`,
`points`, `lines`, `stones` `{<id>: [WKT]}`); units, lines and stones lie on the plane (`d` = 0), spot
heights and measuring points on the surface (their `x`, `y` and height). The frames are in the system the elevation
was made in, `entry["crs"]`.

| Call | Description |
| --- | --- |
| `entries(chunk)`, `entry_of(chunk, id)`, `frame_of(entry)` | the elevations of the chunk, one by id, its plane or cylinder |
| `world_of_uv(entry, uv, d=0.0)`, `uv_of(entry, xyz)` | `(u, v)` (+ depth) to world points `(N, 3)`, and back to `(u, v, d)` |
| `surface_depths(chunk, entry, uv)` | the depth of the surface (the relief) at each `(u, v)`; NaN where it has none |
| `drawings(chunk, id, world=False)` | the drawings as records with shapely geometries in `(u, v)` (`units`: `id`, `us`, `area`, `tipo`, `sito`, `layer`, `attributes`, `geometry`; `quote`, `points`: `id`, `u`, `v`, `geometry`, `record`; `lines`: `id`, `kind`, `attributes`, `geometry`; `stones`: `n`, `geometry`), with `world` (Z, the system of the elevation) when asked; copies |
| `counts(chunk, id)`, `has_drawings(chunk, id)` | how many of each kind |
| `add_units(chunk, id, units)` | `UnitPolygon`s in `(u, v)` into the drawings of the elevation (not the one the window shows: `Context.add_units(..., elevation=)` handles both) |
| `take_frame(chunk, id)`, `give_frame(chunk, id, data)` | the drawings out of the chunk and back (a removal of the elevation: `core.removal` and `engine.elevation.remove_elevation` do it) |
| `transfer(chunk, source, target, copy_=True, surface=True)` | the drawings of one elevation given to another through their world points (on the surface of the source where it has a relief); spot heights keep their world point |
| `migrate_legacy(chunk)` | the drawings of the projects before 1.7.0 moved from the plan to their elevation (called by `Document` on open, in memory); returns how many moved and how many fit several elevations (those stay) |
| `write_dxf_3d(chunk, entry, path)` | the drawings in 3D as a DXF (3D polylines and points) in the system of the elevation |
| `world_features(chunk, eids=None, data=None)` | the drawings as 3D features (`id`, `kind`, `xyz`, `elevation`) for the 3D view (`ModelView.set_guests`) |
| `write_snapshot(gpkg)`, `read_unfolded(gpkg)`, `apply_unfolded(chunk, id, gpkg)` | the unfolded GeoPackage of *Apri il prospetto in QGIS*: what was written, what QGIS changed since (`changed`, `added`, `deleted` per kind), those changes into the drawings |

The window shows them in the 3D view (*Vista > Disegni dei prospetti nella vista 3D*, `ModelView.set_guests`, read
only), lists them under their elevation in the workspace (rows of kind `"elevation_drawings"`), reads the QGIS project
of the elevation back (*QGIS > Rileggi il prospetto da QGIS*) and gives the drawings of one elevation to another
(*Disegni da un altro prospetto...*). Plugins: `Context.shown_elevation()`, `Context.show_elevation(id)`, `Context.elevations(chunk=None)`,
`Context.elevation_drawings(elevation=None, chunk=None, world=False)` and `Context.add_units(..., elevation=id)`
([Plugins](plugins.md)).

## Masks of the photos

A mask is a single-channel PNG as large as its photo, white where the photo counts and black where it
is masked (Metashape's and COLMAP's convention), kept in `<chunk data>/masks/<camera key>.png`. Masked
areas are left out when matching (COLMAP ignores their keypoints; the photos without a mask get a
white one, since COLMAP skips a photo whose mask is missing), in the depth maps (no depth there, also
after COLMAP's PatchMatch: `engine.dense.mask_depth_maps`), in the orthomosaic and in the texture (a
photo does not see a masked cell or face).

| Call | Description |
| --- | --- |
| `engine.masks.import_masks(chunk, folder, template=None, invert=False)` | from image files named after the photos (`{stem}_mask.png`, `{stem}.png`, `{name}.png`... or `template` with `{name}`, `{stem}`, `{label}`); `folder=None`: the alpha channel of the photos |
| `export_masks(chunk, folder, template="{stem}_mask.png")` | the masks written as files named after the photos |
| `read_mask(chunk, cam)` | the mask of a photo as an array (`keep`: True where the photo counts) |
| `write_mask(chunk, cam, keep)` | stores an array as the mask of a photo |
| `remove_masks(chunk, cams=None)` | removes the masks (all by default) |
| `masked_cameras(chunk)` | the photos that have a mask |
| `masks_from_background(chunk, folder, tolerance=12)` | the object is what differs from photos of the background taken from the same positions |
| `masks_from_colour(chunk, colour, tolerance=40)` | a backdrop of one colour (RGB) masked |
| `masks_from_model(chunk, cams=None)` | only what the model covers is kept (after a first reconstruction) |
| `masks_with_sam(chunk, segmenter, cams=None)` | SAM 2.1: the object at the centre of each photo |
| `paint_polygon(chunk, cam, polygon, masked=True)` | mask (or give back) a polygon of pixels by hand |
| `chunk.match_photos(..., exclude_stationary=True)` | verified matches that do not move between two photos dropped: the background of a turntable photographed from a fixed camera |
| `engine.sfm.remove_stationary_matches(db)` | the same on a COLMAP database |

**`masks_from_background(...)`** takes one background photo per photo (same names), or a single one
for a fixed camera.

**`chunk.match_photos(..., exclude_stationary=True)`** drops the matches that move less than 2 px
or 0.15 % of the photo.

## Patches of the orthomosaic and of the texture

A patch takes the colours of an area of the orthomosaic from photos chosen by hand: a dict in
`chunk.meta["orthomosaic"]["patches"]`, `{"id", "polygon" [[x, y], ...] (chunk CRS), "photos"
[labels], "mode" "assign"|"exclude", "surface" "dem"|"ground"}` (a later patch covers an earlier one).

| Call | Description |
| --- | --- |
| `chunk.add_ortho_patch(polygon, photos, mode="assign", frame=None)` | a new patch; `frame` an elevation id: the patch is kept on that elevation (polygon in its `(u, v)` metres) |
| `engine.patches.add_patch(chunk, polygon, photos, mode, surface="dem", frame=None)` | the same; `surface="ground"` projects the area on the ground around it instead of the DEM (`ValueError` on an elevation) |
| `chunk.update_orthomosaic(progress=None, skip_unreadable=False)` | redraws only the cells of the patches added, changed or removed since the file was written, then the overviews of those windows |
| `chunk.ortho_patches` | the patches of the plan |
| `chunk.elevation_patches(frame)`, `engine.patches.patches(chunk, frame=None)`, `engine.patches.entry_of(chunk, frame)` | the patches of an elevation (or of the plan); the entry of the elevation |
| `chunk.update_elevation(frame, progress=None, workers=None, skip_unreadable=False)` | the same as `update_orthomosaic` for the orthophoto of an elevation: redraws only the cells of its changed patches, with the settings it was built with (`engine.elevation.entry_settings(entry)`) |
| `chunk.remove_ortho_patch(id, frame=None)` | removes one |
| `engine.patches.remove_patch(chunk, id, frame=None)`, `clear_patches(chunk, frame=None)` | remove one, or all |
| `engine.patches.changed_patches(chunk, frame=None)` | the patches added, changed or removed since the orthomosaic file (or the elevation's) was written |
| `engine.patches.photos_for_area(chunk, polygon, limit=12, frame=None)` | the photos that frame the area, best first: `label`, `coverage`, `visible`, `angle`, `gsd`, `score`, `used` |
| `engine.patches.previews(chunk, polygon, photos, max_side=320, frame=None)` | `({(label, surface): RGBA}, now, bounds)`: the area from each photo on each surface, the rest as it is |
| `chunk.patch_texture(photos, polygon=None, faces=None, mode="assign")` | colours again the faces of the textured model inside a polygon (seen from above) or chosen by index, from the chosen photos |
| `engine.patches.photos_for_faces(chunk, faces)` | the photos that see those faces, best first |
| `engine.patches.preview_faces(chunk, faces, photo)` | the part of a photo where the faces are seen |

**`engine.patches.add_patch(..., surface="ground")`** takes the heights along the polygon,
inverse-distance weighted inside: trees and vehicles as the photo shows them, holes of the DEM
filled.

**`chunk.update_orthomosaic(...)`** refreshes the overviews with `engine.overviews.refresh` (through
rasterio's GDAL; every overview again when it cannot); an orthomosaic of another program is copied
into the chunk first and its pixels come back where a patch is removed.

**`engine.patches.photos_for_area(...)`**: `visible` is the share not hidden by the model, `used`
the share the orthomosaic takes from it now.

**`chunk.patch_texture(...)`**: texels no chosen photo sees keep their colour.

`chunk.build_orthomosaic(..., patches=None)` applies the patches of the chunk (pass `[]` to leave
them out). The photos of every tile are ranked on all its cells, so an update gives the same
pixels as a build.

## Scale bars

A scale bar is the known distance between two markers (`core.marker.ScaleBar`: `label`, `marker_a`,
`marker_b` (marker keys), `distance` in metres, `accuracy`, `enabled`, `checkpoint`).

| Call | Description |
| --- | --- |
| `chunk.add_scalebar(marker_a, marker_b, distance, accuracy=0.001, checkpoint=False, label=None)` | markers as objects, labels, keys or target codes; the same pair again changes the bar |
| `chunk.scalebar(label_or_key)` | one bar |
| `chunk.remove_scalebar(label_or_key)` | removes one |
| `chunk.scalebars` | all the bars |
| `chunk.import_scalebars(path, accuracy=0.001, delimiter=None)` | `marker_a, marker_b, distance[, accuracy[, check]]` per line; returns `{"bars": [labels], "missing": ["A-B"]}` |
| `markers.gcp.scalebar_errors(chunk)` | every bar: `label`, `marker_a`, `marker_b`, `distance`, `accuracy`, `type` (control/check), `enabled`, `estimated`, `error` (metres) |
| `markers.targets.generate_scale_bar(path, target_type="aruco_4x4_50", codes=None, distance_mm=200, marker_size_mm=40, page="A4", count=1)` | printable bars and their CSV, `(pages, csv)` |

`chunk.update_transform()` uses the control bars (enabled, not check) as follows:

* no control point and no camera reference (or camera references that cover less than ten times
  their accuracy, `cameras_span_their_accuracy`): the scale is the least-squares solution of
  `scale * |a - b| = distance` weighted by `1 / accuracy²` (of two bars measured equally well, the
  longer one counts more); the orientation stays, the origin is the internal one and the CRS
  becomes `LOCAL` (`method == "scalebars"`);
* the same on a chunk georeferenced elsewhere (an imported project, CRS not `LOCAL`) with no
  enabled reference: the bars scale it about their centre, keeping its position, orientation
  and CRS;
* three or more control points, or camera references: the similarity is the joint weighted
  least-squares fit of the points (`1 / accuracy²` on their 3D residuals) and of the bars
  (`1 / accuracy²` on `scale * length - distance`), `markers.gcp.similarity_with_bars`: the
  rotation and the position come from the points, the scale from points and bars together
  (`"markers+scalebars"`, `"cameras+scalebars"`, `"markers+cameras+scalebars"`);
  `use_cameras=True` or `False` forces the use of the camera references.

The report adds `scale` (world units per internal unit), `scalebars` (as `scalebar_errors`),
`scalebar_control_rmse` and `scalebar_check_rmse` (metres, None without bars of that type).

Markers are placed by `chunk.triangulate_markers()` (`markers.gcp.triangulate_markers`): from two
photos or more they are triangulated; measured in one photo only they lie where its ray meets the
surface, `gcp.surface_point(chunk, camera, x, y)` (the dense cloud, else the tie points, through
`core.geometry.point_on_ray`: a plane fitted to the points around the ray, first in a wide cylinder,
then in one of about 20 pixels at the depth found; kept per measurement); a marker with no
projection keeps its position. `gcp.views_of(chunk, marker)` counts the aligned photos that measure
it, `gcp.camera_ray(chunk, camera, x, y)` is the ray of a pixel. A marker placed in 3D (internal
frame) is projected on the photos that see it with `gcp.project_marker(chunk, marker, point,
max_photos=60)`: inside the frame, in front of the camera, not hidden by the surface near the
marker, as estimated projections.

A projection (`core.marker.Projection`) is `pinned` True when placed or confirmed by hand, False
when detected (coded targets), None when only estimated from the model (Metashape's blue flags;
older versions read None as a detection). `Projection.measured` is True for the first two: a
marker with measured projections is placed from them only, estimates are used only for a marker
placed in 3D, and they never enter the camera optimisation. `gcp.photos_seeing(chunk, point,
occlusion=True)` lists `(camera, x, y, depth)` of the photos that see a point, nearest the centre
first (*Filter Photos by Point*); `gcp.project_marker(chunk, marker, point=None, max_photos=60)`
replaces the estimated projections of a marker from its position; `gcp.views_of(chunk, marker,
estimated=False)` counts the photos that measure it (or, with `estimated`, that only estimate it).

`markers.refine.refine_markers(chunk, markers=None, min_score=0.8)` looks for every blue flag in its
photo by image correlation: a patch of the photo where the marker is measured (placed by hand
first, else the sharpest view) and the photo of the flag are both sampled on the same grid of
points on the surface at the marker (the plane of the dense cloud, else of the tie points, around
it; one sample per pixel of the coarser photo, smoothed against aliasing), so perspective,
rotation, scale and lens distortion do not matter; a clear peak of the normalised correlation
(at least `min_score`, 0.1 above any other peak, inside +-10 samples) moves the flag there to a
fraction of a pixel and makes it an automatic measurement (`pinned` False); the marker is
triangulated again and the flags left are estimated from its new place. Returns `{marker key:
{"refined": {camera key: (dx, dy, score)}, "failed": [camera keys], "reference": key}}`;
`refine_marker(chunk, marker, ...)` does one marker. On the synthetic trench, flags 2-6 px off
the target come back within 0.3 px of the detected centre.

In the camera optimisation (`chunk.optimize_cameras`) the control bars are fixed points as the
control points are: `engine.sfm.bar_anchors(chunk, bars, fixed=None)` moves the markers at their
ends so that the bars get their lengths, least squares of `scale * length - distance` (weighted
by `1 / accuracy²`) and of the shifts, weighted by `engine.sfm.marker_precision(chunk, marker)`
(the pixel accuracy of its measurements, 0.5 px, carried to its distance from each camera and
combined over the photos); the adjustment then holds those positions, observed in the photos.
It needs three fixed points or more, not on a line: two bars, or bars and control points. On
the synthetic trench, markers measured to 0.5 mm, a bar 6 mm too long with an accuracy of
0.1 mm bends the block by 0.2 mm: the photos hold it, as in a joint adjustment.

Imports: `integrations.metashape.import_psx` brings the scale bars of the project
(`MsScaleBar`: two `endpoint marker_id`, `reference d`, accuracy `sd` or the chunk's
`accuracy_scalebars`, unticked = check bar); `integrations.webodm.import_task` brings the camera
poses (`read_cameras`: `cameras.json`, `odm_report/shots.geojson`) and the GCPs as markers
(`read_gcps`), triangulated at once.

## Reports and tables

| Call | What it does |
| --- | --- |
| `io.pdf_report.generate_pdf_report(doc_or_chunk, path, language=None, chunks=None, title=None, description="", index_palette="rdylgn", thermal_palette="iron", plates=None, left_out=None, progress=None)` | the processing report as an A4 PDF |
| `io.report.generate_report(doc_or_chunk, path, language="en", plates=None, left_out=None)` | the same report as one HTML page (figures embedded) |
| `io.report_content.collect(doc_or_chunk, language=None, chunks=None, ...)` | the content both are drawn from: a `Report` of `Section`s holding `KeyValues`, `Table`, `Figure`, `Paragraph` |
| `io.tables.write_xlsx(path, {sheet: (headers, rows)})` | tables into an Excel workbook, a sheet each |
| `io.tables.project_tables(chunk, language=None)`, `io.tables.export_tables(chunk, path, language=None)` | every table of a chunk, as `Sheet`s or written to a workbook |
| `io.tables.read_xlsx(path)` | the values of every sheet, row by row |

`generate_pdf_report` takes a `Document` (its enabled chunks, or the `chunks` given as objects,
keys or labels) or a `Chunk`. `language` is `it` or `en`; without it the report speaks the language
of the interface (*Vista > Lingua*, `PPG_LANG`), else of the system. The report has a first page
(title, description, project, date, version, the chunks and the contents with their pages) and,
for every chunk, the parts it has: survey data (with the camera and marker positions over the
orthomosaic), camera calibration, references and their errors (control and check points with the
RMSE in X, Y, Z, XY and in all, scale bars, the error of the GPS of the photos), the processing
parameters kept in `chunk.meta`, dense cloud and point classes, model, DEM (hypsometric tints over
the hillshade, colour bar in metres), orthomosaic, the multispectral products (bands, radiometric
model and calibration, registration, balance, reflectance in false colour and the statistics of
every band, every index on `index_palette` with its colour bar and statistics, the zones with
their legend and areas), the thermal products (decoder, frames, parameters of the measure, offsets
between the frames, the temperature orthomosaic on `thermal_palette` with its colour bar in degrees
Celsius and statistics, the anomalies) and the measuring points. A part that cannot be read becomes
a note; the report goes on. The figures are at most 1600 pixels a side (JPEG, PNG for the zones),
with their scale bar and north arrow; the text is DejaVu Sans (`report_content.font_files`: the
fonts of matplotlib, else of the system, else the core fonts). The legacy `chunk.generate_report`
stays in English unless `language` is given.

The plates of the project ([Printing a view to scale](gui/print-view.md)) follow the last page of the PDF, each on its own
paper; in the HTML page they are images of at most 2000 pixels a side. `plates=None` takes them for a `Document` and not
for a `Chunk`, `True` and `False` decide. A plate that is missing or cannot be read is left out, the report says so, and
the list given as `left_out` gets it (`number`, `name`, `missing`). On the command line they are there unless
`--no-plates` is given.

`project_tables` gives the project, cameras (estimated and reference positions, omega/phi/kappa,
errors, tie points per photo, precision), sensors and their parameters, markers, scale bars,
processing parameters, products, point classes, versions, multispectral bands, indices and zones,
thermal measure and offsets of the frames, measuring points, spot heights, units drawn, stones, US
proxies and the sections of the project, the headers in `language`. `write_xlsx` keeps numbers as
numbers (numpy's too; NaN and None empty) with a number format per column (`Sheet.decimals`, else
from the values), writes a text starting with `=` as text, makes the sheet names valid and unique
(`sheet_names`), freezes the header row and puts a filter on it.

`markers.gcp.export_reference(chunk, "x.xlsx")`, `chunk.export_cameras(path, fmt="xlsx")` and
`engine.probe.write_points(points, "x.xlsx", crs)` write a workbook instead of a CSV.

From the command line:

```bash
ppg report scavo.ppg                                  # scavo_report.pdf, every enabled chunk
ppg report scavo.ppg --pdf rapporto.pdf --html rapporto.html --lang it --chunk "Saggio 1" \
    --title "Saggio 1, campagna 2026" --description "Rilievo fotogrammetrico"
ppg report scavo.ppg --no-plates                      # without the plates of the project
ppg tables scavo.ppg tabelle.xlsx --chunk "Saggio 1" --lang en
```

## The assistant from the command line

```bash
ppg assistant models --kind local                      # every local server that answers, with its models
ppg assistant models --kind local --base-url http://127.0.0.1:8080/v1
ppg assistant ask scavo.ppg "Qual è la risoluzione del DEM?" --kind local --show-sent
ppg assistant eval scavo.ppg --kind local --base-url http://127.0.0.1:8080/v1 --out local.json --record
ppg assistant eval scavo.ppg --kind reference          # the reference answers of the set: every check can be met
```

`ask` asks one question about a project (`--kind local|claude|openai`, `--model`, `--base-url`, `--lang it|en`) and
prints the answer; `--show-sent` also prints what was sent (with a local model nothing leaves: every entry is marked
so), and `ppg assistant sent` prints the same for the last `ask` of the process. `models` lists the models of a local
server, of Claude or of the OpenAI account. A local address is only ever one of this computer.

`eval` asks the evaluation set (`assistant/evaluation/cases.json` in the package, written for the demo project of
`ppg demo FOLDER --process`): 8 questions, each in a fresh conversation, passed when the answer holds every pattern
of the case; 6 script tasks, each script run on a copy of the project (never on the project) and then checked, the
error sent back once for a second attempt. `--only questions|scripts`, `--out` writes the results as JSON and
`--record` keeps the score (the script tasks done) as the last evaluation of the kind, shown in the settings of the
assistant ("limited for scripts" under 2).

| Call | Description |
| --- | --- |
| `assistant.evaluate.run_eval(provider, project, cases=CASES, kinds="all", attempts=2, progress=None, language="it")` | the set asked to `provider`: `{"provider", "kind", "model", "language", "date", "elapsed", "questions": {"passed", "of", "results"}, "scripts": {"passed", "of", "first_try", "results"}, "score_scripts", "limited_for_scripts"}`; a result per case is a `CaseResult(id, kind, passed, attempts, detail, elapsed, sent_chars)` as a dict |
| `assistant.evaluate.write_results(result, out)` | the result as JSON |
| `assistant.evaluate.record_score(settings, kind, result)` | `score_scripts` under `assistant/score_<kind>` (only `local`, `claude`, `openai`) |
| `assistant.evaluate.CasesProvider(cases, language="it")` | a provider answering with the reference answers of the set (no model) |
| `assistant.evaluate.load_cases(path)` / `table(result)` | the set; the result as lines of text |

## Modules

| Module | Main functions |
| --- | --- |
| `markers.targets` | `generate_sheet` (PNG, vector PDF or SVG; `single=True` one target per page), `generate_turntable_mat`, `turntable_layout`, `generate_scale_bar`, `scale_bar_codes`, `detect`, `target_type_names`, `parse_codes` |
| `markers.circular` | circular coded targets with Metashape's numbering: `detect(image, target_type)`, `code_of`, `number_of`, `count`, `black_sectors`, `target_image` |
| `markers.flights` | `flight_groups`, `joint_fit`, `flight_errors`, `off_flights`, `current`, `summary_lines`, `GAP_S`, `OPTION`, `RECORD` |
| `markers.gcp` | `import_reference`, `export_reference`, `triangulate_markers`, `update_transform`, `similarity_with_bars`, `marker_errors`, `scalebar_errors`, `import_scalebars`, `resolve_marker`, `cameras_span_their_accuracy`, `orientation_set_aside` |
| `engine.chunks` | `align_chunks`, `cloud_distances`, `DistanceSurface`, `preview_points`, `shown_in`, `merge_chunks`, `duplicate_chunk`, `cameras_in_area`, `common_markers`, `common_cameras`, `pose_similarity`, `icp`, `global_guesses`, `ransac_rigid`, `registration_quality` |
| `archaeo.sections` | `section`, `sections_along`, `plan_slice`, `slice_heights`, `export_plan_slices`, `Section.to_dxf/to_svg`, `drawing_scale`, `grid_step` |
| `archaeo.pottery` | `estimate_axis` (candidate axes from the normal lines, robust to handles and fracture faces, refined through the centres of the sections on whole vessels and large sherds, the one with the thinnest profile kept; `sections=False` for the normals only), `profile_at`, `best_profile`, `Profile.measurements`, `rim` (circle of the lip: diameter, arc kept `rim_preserved_pct` and `rim_arc_deg` - the sectors around the centre whose highest point lies on the plane of the lip -, reliability), `rim_diameter_around` (rim diameter as the median of the sections all around the axis, used when the lip does not follow a circle: one section alone can be half a centimetre off on a mesh made from photos), `measure` (profile and measurements of a vessel or sherd, axis moved to the centre of the rim), `percent_class`, `signature`, `signature_distance`, `draw` (SVG, DXF, PNG) |
| `archaeo.terrain` | `contours` (simplified, optional smoothing), `suggest_interval`, `dem_range`, `export_contours`, `volume`, `hillshade`, `slope_degrees` |
| `engine.tin` | `build_tin`, `chunk_tin`, `tin_to_dem`, `contours`, `tin_contours`, `volume`, `tin_volume`, `export`, `read_landxml`, `report`, `triangulate`, `rasterize`, `contour_segments`, `prism_volume`, `Tin` |
| `archaeo.breaklines` | `records`, `new_record`, `for_tin`, `as_arrays`, `write_lines`, `KINDS` |
| `archaeo.coreg` | `coregister` (initial search on the slopes for shifts of metres, then the Nuth & Kääb shift with bias and tilt on the stable ground), `Coregistration`, `coregister_chunk`, `reference_dem`, `summary`, `bilinear`, `xdem_available` |
| `archaeo.stratigraphy` | `UnitPolygon`, `mask_to_polygons`, `export_units` |
| `bim.ifc` | `export_ifc`, `export_chunk_ifc`, `export_proxies_ifc`, `split_mesh_by_units`, `global_id` (IFC GlobalId from the `node_uuid` of a US form), `read_ifc_elements` |
| `archaeo.stratigraphy` (relations) | `RELATION_EDGES` (the relations of PyArchInit's forms in Italian, English and German as Extended Matrix edges), `stratigraphic_edges` (each declared relation once, from the start of its edge; `>` / `<` are `is_after`, the paradata links `>>` / `<<` of `PARADATA_LINKS` are left out) |
| `ai.classify` | `classify_chunk`, `classify_by_units`, `unit_class_name`, `units_table_csv`, `assign_class_by_polygons`, `class_statistics`, `set_class`, `clear_manual`, `class_names` |
| `ai.learn` | `point_features`, `train`, `predict`, `ClassifierModel`, `train_on_chunk`, `classify_chunk_with_model` (see below) |
| `ai.sam` | `Sam2Segmenter`, `segment_orthomosaic`, `auto_units`, `classify_from_masks`, `segment_photo_and_classify` |
| `pyarchinit` | `PyArchInit`, `register_media`, `connect` |

## Coordinate conventions

* Internal frame = frame of the SfM solution; `chunk.transform` (similarity) maps it to the
  chunk CRS. Dense cloud and mesh are stored internally; rasters and exports are in the CRS.
* Image coordinates follow COLMAP: the centre of the first pixel is (0.5, 0.5).
* Cameras: OpenCV axes (+X right, +Y down, +Z forward); `camera.transform` is
  `world_from_cam` in the internal frame.

## Demo data and interface

| Call | Description |
| --- | --- |
| `ppg.demo.create_demo(folder, process=False)` | synthetic trench photos + GCPs, project, pottery meshes, PyArchInit DB (`DemoData`) |
| `pyarchinit_photogrammetry.gui.main(argv)` | starts the desktop interface (`ppg-gui`) |
| `ppg.core.progress.Progress` | progress callback with `sub()` ranges; `cancel()` stops every sub-step |
| `window.model_view.pivot()` | the centre of rotation of the 3D view (world coordinates of the chunk), or None |
| `window.model_view.set_pivot(point, recentre=False)` | a new centre of rotation; the view moves only with `recentre` ([3D view and trackball](gui/view3d.md)) |
| `window.model_view.set_trackball_mode(mode)` | when the trackball is drawn: `"auto"`, `"always"`, `"never"` |
| `window.model_view.set_ortho(on)` · `ortho()` | the orthographic (parallel) projection of the 3D view on or off, and whether it is on ([Orthographic projection](gui/view3d.md#orthographic-projection)) |


## Added in 0.3

* `chunk.crop_point_cloud(zmin=, zmax=, radius=, center=(x, y), bounds=(xmin, ymin, xmax, ymax))`
  keeps the dense points inside the limits (world coordinates) and drops the model products.
* `PyArchInit.connect(url=None, config_path=None, media_root=None)`, `pa.ensure_site(sito, ...)`,
  `pa.site_exists(sito)`, `pa.label`.
* `pyarchinit.demo_db.create_demo_database(home, size="small"|"large", overwrite=False, demo_content=True)`
  with the PyArchInit 5 schema (`pyarchinit5_schema.sql`).
* `demo.create_demo(..., with_pottery=True)` and `demo.process_pottery_demo(doc, profile_svg)`;
  `testing.synthetic.make_turntable_scene()`, `render_mesh()`, `write_pottery_dataset()`.
* `engine.isolate.run_isolated(fn, *args, timeout=, cancel_check=)` runs a module-level
  function in a fresh interpreter (used by the Poisson reconstruction). With `progress=callback`
  it relays what `fn` passes to `engine.isolate.report(fraction, message)` (used by the fusion of
  the depth maps).


## Trainable point classification

Label some points by hand, train a classifier on them, classify the rest of the cloud and,
with the saved model, the clouds of other projects (like CloudCompare's 3DMASC/CANUPO).
Needs scikit-learn (`pip install "pyarchinit-photogrammetry[learn]"`, included in `[gui]` and `[all]`).

```python
from pyarchinit_photogrammetry.ai import classify, learn

classify.set_class(chunk, lasso_mask, 64, label="Muro")   # class + "labelled by hand" flag
model = learn.train_on_chunk(chunk)                        # learns from the hand-labelled points
print(model.summary())                                     # out-of-bag accuracy, precision/recall per class
pc, confidence = learn.classify_chunk_with_model(chunk, model, min_confidence=0.6)
model.save("scavo.ppgclf")
other = learn.ClassifierModel.load("scavo.ppgclf")          # apply it to another project
```

| Call | Description |
| --- | --- |
| `classify.set_class(chunk, mask, code, manual=True, label=None)` | gives the selected dense points (boolean mask or indices) a class and flags them as labelled by hand; `manual=False` removes the flag; returns the count |
| `classify.label_points(pc, mask, code, manual=True)` | the same on a `PointCloud` in memory: label several selections, then store the cloud once (`chunk.point_cloud = pc`) |
| `classify.clear_manual(chunk, mask=None)` | forgets the hand-labelled flag (classes unchanged) |
| `learn.point_features(xyz, rgb=None, normals=None, scales=None, ground=None, progress=None)` | `(N, F)` float32 feature matrix and feature names; world coordinates, z up |
| `learn.suggest_scales(xyz)` | default core voxel and radii: 5, 14 and 40 times the point spacing |
| `learn.estimate_spacing(xyz)` | the point spacing of a cloud |
| `learn.train(xyz, codes, rgb=None, ..., method="random_forest", n_estimators=None, max_per_class=20000, random_state=0)` | `ClassifierModel`; `codes` 1-255, 0 or negative = unlabelled; `method="gradient_boosting"` for smaller files |
| `learn.predict(model, xyz, rgb=None, ..., min_confidence=0.0)` | `(codes uint8, confidence float32)`; points below `min_confidence` become 1 (unclassified) |
| `learn.train_on_chunk(chunk, labels="manual")` | trains on the hand-labelled points (`labels="all"`: every point with a class above 1) |
| `learn.classify_chunk_with_model(chunk, model, overwrite_manual=False, min_confidence=0.0)` | classifies and stores the dense cloud; returns `(point_cloud, confidence)` |
| `model.save(path)` | writes the model file |
| `ClassifierModel.load(path)` | reads a model file |
| `learn.read_model_info(path)` | reads the metadata only |
| `model.summary()` | a readable description: out-of-bag accuracy, precision/recall per class |
| `model.classes` | the class codes of the model |
| `model.class_names` | their names |
| `model.feature_names` | the names of the features |
| `model.scales` | the neighbourhood radii (metres) |
| `model.oob_score` | the out-of-bag accuracy (random forest) |
| `model.training_accuracy` | the accuracy on the training samples |
| `model.confusion_matrix` | the confusion matrix (rows true class, columns predicted) |
| `model.stats` | the training statistics |

* **Features** (per radius): linearity, planarity, sphericity, omnivariance, eigenentropy,
  change of curvature, verticality of the normal and of the main axis, density, height above
  the lowest and below the highest neighbour, vertical spread, roughness; then height above
  ground (progressive morphological filter, or `ground=` a DTM GeoTIFF / ground elevations),
  colour (normalised RGB, HSV, excess green) and colour contrast with the neighbours.
  They are computed on a *core* cloud (one point per voxel; voxel = point spacing, coarser
  above `max_core_points`, default 1 M) and every point takes the values of its voxel; each
  radius uses its own voxel level and at most 64 neighbours. About 15 s per million core
  points on 4 threads (`n_jobs`).
* **Hand labels**: `PointCloud.manual` (boolean per point, `None` when nothing was labelled)
  is stored as the PLY property `manual`; files without it load as before. The rule-based
  `classify_chunk` and `classify_chunk_with_model` keep the class of these points unless
  `overwrite_manual=True` (then the flag stays where the new class agrees).
* **Training**: one sample per core voxel (the class most of its labelled points carry), at most
  `max_per_class` per class, classes weighted inversely to their size; the random forest
  (100 trees, each on at most 10,000 samples) is validated out of bag, gradient boosting on
  20 % held out. Deterministic for a given `random_state`.
* **Model file** (`.ppgclf`): a ZIP with `model.json` (format version, classes and names,
  feature names, radii and settings, core voxel, statistics, versions of the package,
  scikit-learn and NumPy, training chunk and CRS) and `estimator.pkl` (the scikit-learn
  estimator). The estimator is unpickled with an allow-list of scikit-learn and NumPy types,
  so a file that tries to run other code is refused. The radii are in metres: apply a model to
  clouds with a similar point spacing and a metric CRS (a local chunk without scale has
  arbitrary units).
* **CLI**: `ppg classify-train scavo.ppg modello.ppgclf [--labels manual|all] [--method
  random_forest|gradient_boosting] [--scales 0.05,0.15,0.4] [--trees 100]` and
  `ppg classify-apply scavo.ppg modello.ppgclf [--min-confidence 0.6] [--overwrite-manual]`.
