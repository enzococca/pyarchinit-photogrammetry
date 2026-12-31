# Menus

Every command of the program is in the menus at the top; the [top bar](index.md#the-toolbars), the tool rails of
the views and the [panes](panes.md) repeat the ones used most. The search field of the top bar finds any command of
the menus by a part of its name (++ctrl+k++, ++cmd+k++ on macOS). This page describes the menus one by one, in the
order they appear.

**Video** - *A new project* (0:50)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/gs-03-project.jpg" src="https://ppg-video.pyarchinit.com/gs-03-project.mp4" width="100%"></video>

| Menu | What it is for |
| --- | --- |
| [File](#file) | projects, exports and imports, reports |
| [Edit](#edit) | undo and redo |
| [Workflow](#workflow) | from the photos to the products, one step after the other |
| [Tools](#tools) | drawing, measures, archaeology, multispectral, thermal, satellite, plugins |
| [PyArchInit](#pyarchinit) | the database of the excavation |
| [QGIS](#qgis) | the live link with QGIS |
| [View](#view) | panes, views, theme and language |
| [Help](#help) | guide, diagnosis, updates |
| [Plugins](#plugins) | the commands of the plugins installed |

!!! tip "Shortcuts on the Mac"
    The shortcuts are written with ++ctrl++: on the Mac use ++cmd++ (++cmd+s++ saves, ++cmd+z++ undoes).
    Commands with dots (*Open...*) first open a window with the choices; the others act at once.

## File

![The File menu](../img/gui/menu-file.png)

| Item | What it is for |
| --- | --- |
| **New project** ++ctrl+n++ | an empty project with one chunk |
| **Open...** ++ctrl+o++ | opens a `.ppg` project |
| **Recent projects** | the projects opened last |
| **Save** ++ctrl+s++ · **Save as...** ++ctrl+shift+s++ | saves the project; after every processing step the program saves it by itself, once it has a file. If the same project is open in two windows at once, the one that saves last wins: the changes saved by the other are lost |
| **Export** | the products in other formats: [see below](#file-export) |
| **Import** | projects and data of other programs: [see below](#file-import) |
| **Append projects...** | other projects - `.ppg`, Metashape `.psx`, WebODM `all.zip` or task folder - into the open one, each of their chunks a new chunk, as Metashape's *File > Append* ([Appending projects](../integrations.md#appending-projects)) |
| **Print view...** ++ctrl+p++ | what the plan, an elevation or the 3D view shows as a plate to scale, on paper from A4 to A0, as PDF or PNG, and the plates of the project ([details](print-view.md)) |
| **Generate HTML report...** | the processing report as a web page (the same content as the [PDF report](exports.md#pdf-report)) |
| **Create and open demo project...** | a synthetic trench with photos, targets and a PyArchInit database, to try the program ([Demo](index.md#the-demo-project)) |
| **Start page** | back to the [start page](index.md#the-start-page) |
| **Quit** | closes the program (asks to save when needed) |

### File > Export

![The Export submenu](../img/gui/menu-file-export.png)

| Item | What it writes |
| --- | --- |
| **Point cloud (LAS/COPC/PLY)...** | the dense cloud; LAS keeps classes and confidence, COPC (`.copc.laz`) opens on the web; some classes only can be exported |
| **Model (OBJ/PLY/GLB)...** | the model with its colours and texture |
| **Model as Cesium 3D Tiles...** | a folder with `tileset.json` to open in CesiumJS |
| **Model for ArcGIS and Cesium (I3S, .slpk)...** | an I3S package with levels of detail, for ArcGIS Pro and Online, CesiumJS and deck.gl |
| **Light model with a normal map (GLB/OBJ)...** | few faces with a colour texture and a normal map: for the web, Sketchfab and game engines |
| **Fly-through video (MP4)...** | a camera orbiting the model or the cloud, up to 4K |
| **DEM (GeoTIFF/COG)...** · **Orthophoto (GeoTIFF/COG)...** | the rasters, also as Cloud Optimized GeoTIFF for the web |
| **Cameras (CSV / COLMAP)...** · **References (CSV)...** | positions and orientations of the cameras, markers with coordinates and errors |
| **Tables (Excel)...** | every table of the chunk in one Excel file, a sheet each ([details](exports.md#excel-tables)) |
| **PDF report...** | the processing report to print or hand over ([details](exports.md#pdf-report)) |
| **QField package (tablet in the trench)...** | orthophoto, DEM, units and spot heights to draw on the tablet ([QField](archaeology.md#qfield-in-the-trench)) |
| **Export IFC (BIM)...** | the units or their proxies in an IFC file ([BIM and IFC](../bim.md)) |
| **3D drawings...** | the free drawings as DXF 3D, GeoPackage with Z, GeoJSON or CSV of the vertices ([3D drawings](exports.md#3d-drawings)) |
| **Cropped by a polygon or a box...** | DEM, orthophoto, model and cloud cut to an area ([Crop](processing.md#crop)) |
| **From the plugins** | the formats the installed plugins add, in a submenu at the bottom; not there when no plugin exports ([plugins](../plugins.md)) |

!!! note
    Every export of the cloud, the model, the DEM or the orthophoto writes a `<file>.prov.jsonld` beside the
    file with its history (the [paradata](exports.md#paradata)). Large exports run in the background: the
    bar at the bottom shows how far they are.

### File > Import

![The Import submenu](../img/gui/menu-file-import.png)

| Item | What it reads |
| --- | --- |
| **Laser scans (E57, PTX)...** | one or more scans as the dense cloud of a new chunk |
| **3D model (OBJ, PLY, GLB)...** | a mesh made with another program as the model of a chunk; the previous one stays among the versions |
| **3D drawings...** | lines, polygons and points of a GeoPackage, GeoJSON or DXF as free drawings; heights from the DEM when the file has none ([3D drawings](exports.md#3d-drawings)) |
| **Metashape project (.psx)...** | cameras, markers, scale bars and products of Metashape ([integrations](../integrations.md)) |
| **Model and texture from the Metashape project (reimport)...** | reads the model of the `.psx` again with colours, confidence and texture |
| **WebODM / ODM project (folder or all.zip)...** | cameras, GCPs and products of WebODM |
| **Edits from QField...** | the units and spot heights drawn or corrected on the tablet come back into the chunk |
| **Photo3D session...** | a session of the Photo3D app |

## Edit

![The Edit menu](../img/gui/menu-edit.png)

| Item | What it is for |
| --- | --- |
| **Undo** ++ctrl+z++ | undoes the last edit; the menu says which |
| **Redo** ++ctrl+y++ | does it again |

Undo covers the drawings (units, spot heights, sections), the markers and their measurements, the scale bars,
the patches of the orthophoto, the reconstruction region, the edits of the products (classes given by hand,
points removed with the lasso, cleanings, faces of the model) and what the workspace removes. Every save made
in QGIS through the live link is one entry.

!!! warning "What is not undone"
    Processing steps (alignment, dense cloud, model...) are not undone: to go back, use the
    [versions](processing.md#versions) of the products. The history starts again when another project is
    opened.

## Workflow

![The Workflow menu](../img/gui/menu-workflow.png)

The menu follows the phases of the work: first the photos, the markers and the references, then the alignment
and its checks, the products, several chunks together, last the steps in a row. The step-by-step guide is the
[tutorial](../tutorials/tell.md); the details of every step are in [Processing](processing.md).

| Item | What it is for |
| --- | --- |
| **Photos and chunks** | the photos, the videos and the chunks of the project: [see below](#workflow-photos-and-chunks) |
| **Markers and references** | targets, coordinates and known distances: [see below](#workflow-markers-and-references) |
| **Align photos...** | computes the positions and orientations of the cameras (the window of Metashape's *Align Photos*) |
| **Optimise cameras** | adjusts the block again with the control points and the bars |
| **Alignment checks** | whether the alignment is good, and why it fails: [see below](#workflow-alignment-checks) |
| **Reconstruction region** | the part of the survey to rebuild: [see below](#workflow-reconstruction-region) |
| **Build dense cloud...** | depth maps and dense cloud |
| **Build model...** · **Build texture...** | the mesh and its texture |
| **Build DEM...** · **Build orthophoto...** | the rasters in plan |
| **Elevations and developments** | walls, wells and towers: [see below](#workflow-elevations-and-developments) |
| **Cleaning and cropping** | confidence, points to remove, products of an area: [see below](#workflow-cleaning-and-cropping) |
| **Combine several chunks** | several surveys in one frame, and in one: [see below](#workflow-combine-several-chunks) |
| **Process everything...** ++ctrl+r++ | every step in a row with the default choices |
| **Batch processing...** | a list of steps on several chunks, resumed if it stops ([batch](processing.md#batch-processing)) |
| **Rebuild the stale products** | DEM, orthophoto, elevations and the rasters made in an earlier frame of the chunk, made again in order; one step of *Edit > Undo* |
| **When rebuilding, keep the active DEM and orthomosaic as versions** | a toggle (off by default): the rebuild leaves the DEM and orthophoto of before among the versions |

!!! info "Photos that cannot be read"
    The steps that read the photos (depth maps, texture, orthophoto, *Process everything*) first list the
    photos that do not open, such as the empty files kept online only by Dropbox, iCloud or OneDrive, and
    offer *Relink to another folder*, *Go on without these photos* or *Cancel*.

### Workflow > Photos and chunks

| Item | What it is for |
| --- | --- |
| **Add photos...** · **Add folder...** | photos into the active chunk; multispectral captures are recognised by themselves |
| **Add video...** | the sharpest frames of a video, with the GPS when the `.SRT` of a DJI drone is there |
| **Add 360° photos...** | every spherical photo becomes the six faces of a cube, aligned together |
| **Add chunk** | an empty chunk |
| **Relink photos (another folder)...** | finds the photos with the same names in another folder (moved, on another disk, "online only" on Dropbox) |
| **Change path of the selected photos...** | the photos selected in the *Photos* pane read from another file (one photo) or from the files with the same names in a folder (several); also *Change path...* in the pane's right-click menu |

### Workflow > Markers and references

![The Markers and references submenu](../img/gui/menu-tools-target.png)

| Item | What it is for |
| --- | --- |
| **Detect coded markers...** | finds the printed targets in the photos |
| **Refine the blue flags of the markers** | looks in the photos for the exact point of the estimated positions of the markers ([markers](photos-markers.md#guided-placement)) |
| **Find stakes...** | stakes and benchmarks looked for on the orthophoto and the photos near points of known coordinates, proposed to accept as known ties ([benchmarks and stakes](ties.md#benchmarks-and-stakes)) |
| **Import references...** · **Update georeference** | the coordinates of the control points, then the survey in their system |
| **Orient the local system...** | origin, x axis and horizontal plane of a chunk without coordinates, from three points or a fitted plane ([orienting](processing.md#orienting-a-local-system)) |
| **New scale bar...** · **Import scale bars (CSV)...** | known distances between two markers ([scale bars](photos-markers.md#scale-bars)) |
| **Print target sheets...** | sheets of coded targets to place in the trench |
| **Turntable mat...** | a mat with a ring of targets and the CSV of their coordinates |
| **Printable scale bar...** | two targets at a known distance and a 10 cm ruler to check that it printed at 100 % |

### Workflow > Alignment checks

![The Alignment checks submenu](../img/gui/menu-tools-diagnostics.png)

| Item | What it is for |
| --- | --- |
| **Check before leaving the site** | right after the alignment: areas seen by few photos, blurred photos, markers in few photos |
| **Estimate the precision** | the precision of cameras, markers, tie points and DEM |
| **Measure stable height...** | the height of a chunk on another where the ground did not change (their DEMs compared): a stable height in the ties window, z only ([stable height](ties.md#stable-height)) |
| **Matching graph...** | which photos connect to which: separate groups and isolated photos in red |
| **Matches between two photos...** | the two photos selected in the *Photos* pane, with the points that join them |
| **Tie point residuals in the photo** | where every point was measured and where the model puts it (arrows 20 times longer) |
| **Camera calibration...** | the parameters of the sensors, fixed calibration and the plot of the distortion |

### Workflow > Reconstruction region

![The Reconstruction region submenu](../img/gui/menu-workflow-region.png)

A box (yellow in the 3D view) that limits depth maps, dense cloud, model, DEM and orthophoto: the trench and
not the field around it, the pot and not the table.

| Item | The box |
| --- | --- |
| **Around the tie points** | around the whole survey |
| **Rotated as the 3D view** | turned as the view |
| **On the selected polygon (plan)** | over the polygon chosen in plan |
| **Edit the values...** | centre, size and rotation typed in |
| **Clear the region** | everything the photos see again |
| **Region on markers...** | a thin reconstruction region on the plane of three markers (a wall, an object), its thickness along the normal: depth maps, dense cloud and model stay inside it |

### Workflow > Elevations and developments

| Item | What it is for |
| --- | --- |
| **Elevation or cylindrical development...** | orthophoto and relief of a wall, or a section, on a plane (a section trace, markers with the axes chosen), or of a well or a tower on a cylinder ([elevations](processing.md#elevations)) |
| **Wall traced on the plan...** | the pane of a wall traced on the plan: its line clicked or followed on the plan, snapped onto the face, the elevation unrolled round its corners; other campaigns, comparison sheet, composite ([a wall traced on the plan](processing.md#a-wall-traced-on-the-plan)) |

### Workflow > Cleaning and cropping

![The Cleaning and cropping submenu](../img/gui/menu-workflow-cleaning.png)

| Item | What it is for |
| --- | --- |
| **Compute the confidence...** · **Show the confidence in the 3D view** | how many depth maps confirm every point of the cloud and every vertex of the model |
| **Clean the dense cloud...** | isolated points, points little confirmed, of a class or of a colour |
| **Clean the model...** | detached pieces, stretched triangles, holes, smoothing, fewer faces |
| **Clean the tie points (gradual selection)...** | thresholds on error, number of photos and uncertainty, then the optimisation |
| **Select with the lasso in the 3D view** | points and faces to delete or to keep |
| **Crop with a polygon or a box...** | the products cut to an area |
| **Cut the model with a plane (parts, slices)...** | a horizontal, vertical, three-point or dipping plane |
| **Crop dense cloud...** | by height or with a cylinder around the turntable axis (takes away mat and targets) |

Every cleaning can first keep a copy of the product among the versions. Details in
[Processing](processing.md#confidence-and-cleaning).

### Workflow > Combine several chunks

| Item | What it is for |
| --- | --- |
| **Common points...** | two chunks side by side with linked views: a tie with a click on the same point in each, an end on a photo too ([common points](ties.md#common-points)) |
| **Align chunks...** | brings other chunks into the frame of a reference chunk: markers with the same name, photos in common or overlapping clouds; the summary gives, for each chunk, the share of its points on the reference and their median distance ([several chunks together](view3d.md#several-chunks-together)) |
| **Tie chunks together...** | several chunks solved together from points in common (ties) and known points, with the unknowns chosen for each chunk and a report that shows the wrong ties before applying ([ties between chunks](ties.md)) |
| **Merge chunks...** | a new chunk with the photos, markers, points, clouds and models of chunks already aligned |
| **Merge models into one...** | the models of several chunks in a single model |

## Tools

![The Tools menu](../img/gui/menu-tools.png)

The tools that work on the photos and on the products, gathered by subject: drawing and measures, the rasters,
the cloud and the model, the analyses for archaeology, multispectral, thermal and satellite captures, plugins.

| Item | What it is for |
| --- | --- |
| **Photos and masks** | the parts of the photos not to use, and their colours: [see below](#tools-photos-and-masks) |
| **Drawing** | the tools of the tool rail of the 2D view and SAM: [see below](#tools-drawing) |
| **Orthophoto** | patches, colours, masks and merging of the orthophotos: [see below](#tools-orthophoto) |
| **DEM and terrain** | contours, volumes, TIN and derived rasters: [see below](#tools-dem-and-terrain) |
| **Cloud and model** | classes, colours and sections: [see below](#tools-cloud-and-model) |
| **Archaeology** | units, phases, proxies and pottery: [see below](#tools-archaeology) |
| **Water** | the water level and the basins: [see below](#tools-water) |
| **GNSS** | the positions of the photos from the drone: MRK files, positions, autopilot logs and PPK corrections ([GNSS](photos-markers.md#gnss-positions-of-the-photos)) |
| **Multispectral** · **Thermal** | multispectral and thermal captures: [see below](#tools-multispectral) |
| **Satellite imagery** | satellite scenes on the DEM of the survey: [see below](#tools-satellite-imagery) |
| **Assistant** | *Open the assistant* and *Assistant settings...*: the model that answers ([the assistant](assistant.md)) |
| **Automation** | scripts, other computers and the terminal: [see below](#tools-automation) |
| **Plugins...** | installs, enables and disables the plugins ([plugins](../plugins.md)) |

### Tools > Photos and masks

| Item | What it is for |
| --- | --- |
| **Masks of the photos** | a submenu: its items are in the table below |
| **Calibrate the colours of the photos...** | exposure of every photo and vignetting of the lenses, corrected in orthophoto and texture |

#### Tools > Photos and masks > Masks of the photos

![The Masks of the photos submenu](../img/gui/menu-tools-masks.png)

The masked parts (red on the photo) are not used to align, in the depth maps, in the orthophoto and in the
texture.

| Item | What it is for |
| --- | --- |
| **No drawing (markers)** | the photo is used for the markers again |
| **Draw the mask on the photo** | click the vertices, double click or ++enter++ closes, ++esc++ drops |
| **Remove the mask** | gives an area back (also ++shift++ + double click) |
| **Show the masks** | shows or hides the red |
| **Import masks (images)...** · **Masks from the alpha channel of the photos** | masks made with another program |
| **Masks from the background...** · **Masks from a colour (backdrop)...** | from photos without the object, or from the colour of the backdrop |
| **Masks from the model** · **Masks with SAM 2.1** | only the object stays: from the model or with SAM 2.1 (the object at the centre of the photo) |
| **Export masks...** · **Remove...** | saves the masks, or removes them from the selected photos or all of them |

### Tools > Drawing

![The Drawing submenu](../img/gui/menu-tools-drawing.png)

These are the tools of the tool rail of the 2D view, described with their windows in [Drawing and measures](drawing.md).

| Item | What it is for |
| --- | --- |
| **Pan / query** · **Select** | move over the orthophoto and read attributes; choose features to delete or merge |
| **Draw stratigraphic unit** · **Freehand** | a polygon by its vertices, or traced keeping the mouse pressed |
| **Edit the vertices of the units** · **Reshape a unit with a line** | correct an outline, as in QGIS |
| **Trace section** | two clicks: the drawing of the section in SVG and DXF |
| **Measure distance** · **Measure area and 3D surface** | distances and height differences; areas in plan and on the surface, with the Munsell colour |
| **Spot height** · **Measuring point** | a spot height for PyArchInit; a point with elevation, temperature, bands and indices |
| **Marker** | a marker where you click, projected on the photos that see it |
| **Crop** · **Orthophoto patch** · **Edit DEM** | work on an area: cut, choose the photos, fill the DEM from the ground around it |
| **Segment Anything (SAM)** | units drawn by SAM: touch, box, area, stones: [see below](#tools-drawing-segment-anything-sam) |
| **Snap** | snaps the points to the vertices and segments of the visible layers |
| **Delete selected** · **Merge selected** · **Clear drawings** | remove or merge features |
| **Crop or export with the selected polygon...** | the crop of the products on a unit |
| **Classify a drawing...** | the lines of a plan or elevation drawing sorted by their direction to an axis (along, across, pairs of parallel lines, other), with a check plate and the layers per group, for the Shipwreck and Masonry plugins ([classified drawing](drawing.md#a-drawing-classified-by-orientation)) |
| **Export the break lines...** | the break lines drawn, for another program ([break lines](../tin.md#break-lines)) |

#### Tools > Drawing > Segment Anything (SAM)

![The Segment Anything (SAM) submenu](../img/gui/menu-tools-sam.png)

| Item | What it is for |
| --- | --- |
| **Touch** · **Box** · **Area** | a unit with one click, one object in the box, every unit in the box |
| **Stones** | every stone in the box: the stone-by-stone drawing of a wall |
| **The whole orthophoto (scanned by tiles)...** | every unit of the orthophoto, in the layer *Units from SAM* |
| **Prompts on the photos (on/off)** | segment an object on a photo |
| **Export the drawing of the stones...** | the stones as DXF, SVG at a scale or GeoJSON |
| **Model** | the model of SAM, from the fastest to the most accurate |
| **Install / update SAM 2.1...** · **Remove SAM 2.1** | SAM is installed on request, in its own environment |

### Tools > Orthophoto

| Item | What it is for |
| --- | --- |
| **Orthophoto patch (assign images)** | which photo to use in an area of the orthophoto: the table below |
| **Calibrate the colour with the colour chart...** | a ColorChecker photographed in the trench makes the Munsell colours comparable |
| **Mask from colour...** | the cells of the orthophoto within a range of colours (water, a tarpaulin, the sand) as the polygons of a layer of free drawings, for the crop, the stable height and the water level ([mask from a colour](multi-survey.md#mask-from-a-colour)) |
| **Normal map...** | the normals of the surface (model or DEM) on the grid of the orthophoto, red east, green north, blue up; shown in the 2D view and listed in the Workspace |
| **Merged orthophoto and DEM...** | the orthophotos or DEMs of several tied chunks merged into one raster, by priority or by areas, with the chunk each cell comes from ([merged products](multi-survey.md#merged-orthophoto-and-dem)) |

#### Tools > Orthophoto > Orthophoto patch

![The Orthophoto patch submenu](../img/gui/menu-tools-patch.png)

| Item | What it is for |
| --- | --- |
| **Draw an area and choose its photos** | an area, then the photo to use there (with a preview) |
| **Assign images to the selected polygon...** | the same on a unit already drawn |
| **Update with the patches** | applies the patches not applied yet, on the orthophoto or on the elevation shown |
| **Remove all patches...** | the orthophoto (or the elevation shown) as it was |

How to choose the right photo is in [Processing](processing.md#orthophoto-patches).

### Tools > DEM and terrain

| Item | What it is for |
| --- | --- |
| **Contour lines...** | the contours of the DEM, as a layer to query and export |
| **Cut / fill volume...** | the volume removed and added against a plane or a DEM of before |
| **TIN and break lines** | a network of triangles from the DEM, the ground of the cloud or the spot heights, with the break lines as edges: *TIN...*, *Contour lines from the TIN...*, *Volume from the TIN...*, *DEM from the TIN*, *Export TIN...*, *Draw break lines* ([TIN and break lines](../tin.md)) |
| **Slope of the DEM** · **Aspect of the DEM** | the rasters of slope and aspect, with the degrees under the cursor |
| **Relief visualisations...** | sky-view factor, openness, local and multi-scale relief, hillshades ([relief](archaeology.md#relief-visualisations)) |
| **Raster calculator...** | formulas on the rasters of the project, those of the plugins too, as in QGIS ([calculator](archaeology.md#raster-calculator)) |
| **Interpolate the voids of the DEM...** | the holes without heights inside the survey filled from their edges up to a width and an area; the cells stay marked ([voids](processing.md#voids-of-the-dem)) |
| **Coregister DEM...** | moves the DEM onto the DEM of another survey where the ground did not change ([coregistration](processing.md#dem-coregistration)) |

### Tools > Cloud and model

| Item | What it is for |
| --- | --- |
| **Classification of the cloud** | ground, vegetation, masonry...: the table below |
| **Colours from the photos (scans)...** | colours a laser scan with the aligned photos of another chunk |
| **Section options...** · **Plan slice (horizontal slice)...** | what the sections cut (model or cloud, classes); a plan at a height |

#### Tools > Cloud and model > Classification of the cloud

![The Classification of the cloud submenu](../img/gui/menu-tools-classification.png)

| Item | What it is for |
| --- | --- |
| **Automatic classification (rules)** | ground, vegetation, masonry, noise and the archaeological classes |
| **Show the cloud by classes** | the cloud coloured by class, with its legend |
| **Correct by hand with the lasso (3D view)** | give a class to the points chosen |
| **Classes from the units (polygons)...** | the points inside every unit take its class |
| **Train the classifier...** · **Classify with the trained classifier...** | learns from the corrected points and classifies the rest |
| **Load...** · **Save the classifier...** | reuse a classifier (`.ppgclf`) on other excavations |
| **Forget the corrections by hand** | the classes stay, but the rules may change them again |

The classes drive the products: a DTM from the ground only, an orthophoto without tools and people, a mesh
of the masonry only ([classification](archaeology.md#classification-of-the-cloud)).

### Tools > Archaeology

| Item | What it is for |
| --- | --- |
| **Propose US and relationships (Extended Matrix)...** | number, type and stratigraphic relationships for the units with no number ([US proposal](archaeology.md#us-proposal)) |
| **Excavation phases (volumes and relationships)...** | a survey per phase: volumes between phases and relationships suggested ([phases](archaeology.md#excavation-phases)) |
| **3D proxies of the units...** | the solids of the units for the Extended Matrix and BIM ([proxies](archaeology.md#us-proxies)) |
| **Pottery profile from a mesh...** | diameters, height and profile of a vessel or a sherd ([pottery](archaeology.md#pottery-profiles)) |

### Tools > Water

| Item | What it is for |
| --- | --- |
| **Water level and refraction...** | the level of the water from its edge or by hand, and the dense cloud below it corrected for the refraction as a new version ([water level](multi-survey.md#water-level-and-refraction)) |
| **Water: levels and basins...** | the pane of the water levels and the basins of the chunk |

### Tools > Automation

| Item | What it is for |
| --- | --- |
| **Run Python script...** | a script with the modules of the program ([API](../api.md)) |
| **Network nodes...** | other computers working on the same project ([nodes](processing.md#network-nodes)) |
| **Open a terminal** | the terminal of the system in the folder of the project (the home folder without one), with `ppg`, `npx` and `wrangler` reachable; since 1.10.1 ([limits](../limits.md)) |

### Tools > Multispectral

![The Multispectral submenu](../img/gui/menu-tools-multispectral.png)

The same steps as the *Multispectral* pane ([Multispectral and thermal](multispectral.md)).

| Item | What it is for |
| --- | --- |
| **Add multispectral captures...** | a folder with one file per band of every capture (MicaSense, DJI, Sequoia) |
| **Calibration panel...** | the capture of the panel and its reflectance: the bands become reflectance |
| **Reflectance orthomosaic...** | one band per band on the geometry of the orthophoto |
| **Index and zoning...** | NDVI, NDRE and the other indices; the zones as polygons in a GeoPackage |
| **Measuring point** · **Export the measuring points...** | the values at a point, and their list |

### Tools > Thermal

![The Thermal submenu](../img/gui/menu-tools-thermal.png)

| Item | What it is for |
| --- | --- |
| **Add thermal captures...** | the thermal frames and, when there are any, the visible photos of the same flight |
| **Download DJI Thermal SDK...** | DJI's program that reads the R-JPEGs, after accepting its licence |
| **Thermal measurement parameters...** | emissivity, reflected and ambient temperature, humidity, distance |
| **Thermal orthomosaic...** · **Show the thermal orthomosaic** | the orthophoto in degrees Celsius |
| **Thermal anomalies** | the temperature minus that of its surroundings: buried walls and ditches |
| **Export the temperatures** | GeoTIFF in degrees or in centikelvin, CSV, FLIR radiometric JPEGs |
| **Measuring point** · **Export the measuring points...** · **Thermal pane** | the values at a point; the pane with every step |

### Tools > Satellite imagery

![The Satellite imagery submenu](../img/gui/menu-tools-satellite.png)

| Item | What it is for |
| --- | --- |
| **Orthorectify a scene...** | a scene with its RPCs on the DEM of the survey, as a version of the orthophoto |
| **DSM from two or more scenes...** | the surface from scenes taken from different directions, as a version of the DEM |
| **About the scene...** | size, bands, ground resolution and footprint |

## PyArchInit

![The PyArchInit menu](../img/gui/menu-pyarchinit.png)

The link with the database of the excavation; the forms and the relationships stay in PyArchInit
([PyArchInit](../pyarchinit.md), [tools for archaeology](archaeology.md#pyarchinit)).

| Item | What it is for |
| --- | --- |
| **Connect (config.cfg, SQLite or PostgreSQL)...** | the database configured in PyArchInit, a SQLite file or a PostgreSQL server |
| **Use the demo database** | a test database with three sites |
| **Project site...** | the excavation the units and spot heights of the project belong to |
| **New site...** · **New US form...** | creates the form of a site or of a US |
| **Update the database structure...** | adds the missing PyArchInit 5 columns, after a backup copy |
| **Connect to the PyArchInit database at start-up** | connects by itself when the program opens |
| **Publish orthophoto / DEM / model...** | the products in the media of PyArchInit, linked to the US |
| **Publish the drawn units and spot heights** · **only the units** · **only the spot heights** | writes `pyunitastratigrafiche` and `pyarchinit_quote`; the first is also *Publish in PyArchInit* of the tool rail |
| **Load US polygons on the orthophoto** | shows the units already in the database |
| **Refresh pane** | reads sites, US and documentation again |

## QGIS

![The QGIS menu](../img/gui/menu-qgis.png)

| Item | What it is for |
| --- | --- |
| **Open in QGIS (live link)** | a QGIS project with orthophoto, DEM and drawings |
| **Restore the default styles in QGIS...** | the program's layers in the QGIS project take the program's style again; the styles made by hand and kept are forgotten ([styles](../integrations.md#styles-made-by-hand-in-qgis-are-kept)) |
| **Live link with QGIS (both ways)** | what you draw here reaches QGIS; what you save in QGIS comes back here within a second |
| **Open the folder of the layers for QGIS** | the folder of the shared GeoPackage |

How the link works both ways is in [QGIS, live](../integrations.md#qgis-live).

## View

![The View menu](../img/gui/menu-view.png)

| Item | What it is for |
| --- | --- |
| **Panes** | every pane open or closed: [see below](#view-panes) |
| **Workspace** ... **Log** | brings a pane to the front (the console also with ++ctrl+shift+p++) |
| **Assistant** | *Open the assistant*; **Actions**: *Always ask*, *Quick ones at once* (default), *Run everything (scripts and exports ask)* - when the assistant's actions run ([Actions](assistant.md#actions)) |
| **Model** ++f2++ · **Orthophoto / DEM** ++f3++ · **Photos** ++f4++ | the three central views (in the workspace ++f2++ renames) |
| **Show the background (orthophoto, DEM, elevation)** ++ctrl+shift+b++ | hides or shows the raster of the 2D view under the drawings, as the row *Background* of the [Layer pane](panes.md#layer), where its opacity is (1.7.5) |
| **Orthographic projection** | the 3D view with parallel lines of sight instead of the perspective, for plans and side views; also the key ++o++ and the group *View* of the rail ([3D view and trackball](view3d.md#orthographic-projection)) |
| **Trackball** | when the sphere of rotation of the 3D view is drawn: when the mouse is over the view, always, never ([3D view and trackball](view3d.md)) |
| **Bars** | *Classic drawing bar*: the old horizontal bar of the drawing tools under the top bar, instead of the [tool rail](index.md#the-tool-rail-of-the-2d-view) of the 2D view; remembered |
| **Theme** | light or dark, remembered |
| **Lingua / Language** | Italian, English or Arabic, at the next start (*Restart now* opens the project again at once) |

### View > Panes

![The Panes submenu](../img/gui/menu-view-panes.png)

| Item | What it is for |
| --- | --- |
| a pane with its tick | open; without the tick it is closed. *Workspace*, *Reference* and *Layer* are always there |
| **Next pane** ++f6++ · **Previous pane** ++shift+f6++ | goes round the panes of the same group |
| **Restore the layout of the panes** | every pane back in its first place, all of them open |

Moving, floating and docking the panes again is in [Panes](panes.md#moving-the-panes).

## Help

![The Help menu](../img/gui/menu-help.png)

| Item | What it is for |
| --- | --- |
| **Online documentation** | this guide |
| **Environment diagnosis...** | Python, the libraries and the known problems, with what to do; *Copy* for a bug report |
| **Open the log folder** | the log files to attach to a bug report |
| **Check for updates...** · **at start-up** | a newer version, and whether to look for it at start-up ([updates](help.md#updates)) |
| **Update the plugins by themselves** | whether the plugins installed by the program download their newer versions, put in place at the next start ([plugin updates](../plugins.md#updates)) |
| **Support the project (PayPal)...** | a donation |
| **About** | version, libraries and licence |

## Plugins

The *Plugins* menu appears between *View* and *Help* when at least one plugin is enabled: every plugin puts
its commands there, grouped under its name. The formats a plugin writes go in *File > Export > From the plugins*
instead. They are installed from *Tools > Plugins...* ([plugins](../plugins.md), [plugin guides](../plugins/guides.md)).
