# Workflows

The guides of the program and of each plugin explain one tool at a time. These pages follow a piece of work
from start to finish, step by step, through the program and several plugins: what you get, what you need, the
steps in order, the products at the end, and the pitfalls. Each step links to the section of the guide that
describes it in full.

Where two tools are joined by a manual step - a file exported from one and opened in another, an export made in
PyArchInit - the page says so.

| Workflow | Tools | What you get |
|---|---|---|
| [From the flight plan to the web site](survey-to-site.md) | Flight plans, program, Terrain, Samgeo, PyArchInit or GIS archive, web site | a drone survey planned, flown, processed, read, archived and published |
| [A standing wall](wall.md) | program elevations, Masonry, PhotoCAD, Conservation, PyArchInit | shape and stones of a face, USM with relationships, the map of its state, plates, DXF, IFC |
| [The stones of a site](stones.md) | the stone tool (SAM 2.1) on orthophotos and elevations, Masonry | every stone of collapsed structures or of a wall face, drawn and measured |
| [A clean splat](splat.md) | masks with SAM 2.1, Spirula, Mesh (MeshLab), Blender and EMtools | a splat of an object without its background, a mesh from it, light enough for a presentation in Blender |
| [Stratigraphy in 3D](stratigraphy-3d.md) | unit drawings, GeoAI, US proxies, PyArchInit, Blender and EMtools, IFC, web site | units drawn and learnt, their solids and volumes, the Extended Matrix in Blender, an IFC model |
| [Landscape prospection](landscape.md) | terrio or the program's classification, Sentinel-2, Geophysics, Terrain, Geoarchaeology, Landscape through time, Anomaly map | crop marks, geophysical anomalies, an anomaly map checked against the boreholes, landforms, borehole surfaces and scenarios of the surface in one project |
| [Underwater and wrecks](underwater.md) | Underwater, program, Shipwreck, Mesh (MeshLab) | a wreck survey with restored colours and depths, the drawings of the hull, the timber catalogue |
| [Architecture and BIM](architecture-bim.md) | Architectural elements, Masonry, Conservation, the program's IFC | parametric elements, walls and their state as IFC files for a BIM program |
| [Other instruments](other-instruments.md) | laser scans, terrio, Powerlines | scans and lidar with the photogrammetry, a ground model, overhead lines found and left out of the DEM |

The plugins are installed from the program (*Tools > Plugins...*): see
[Installing a plugin](../plugins/guides.md#install).

## Which tool feeds which

Built only from the steps of these pages: what one tool makes, which tool takes it, and what comes out.

| Input | Taken by | Output |
|---|---|---|
| a DEM or an orthophoto of the project | Flight plans | terrain following, coverage on the real ground, the background of the plan |
| the markers of the chunk with coordinates | Flight plans | GNSS targets as descents of the drone |
| the photos of the flight, with their positions | Flight plans (*Compare*) | shots matched and missing, the coverage obtained |
| the cloud classified as ground (program, or terrio) | the program (*Build DEM...*) | a ground model (DTM) |
| the active DEM | Terrain, Landscape through time | hydrology, landforms, hollows and mounds; scenarios of erosion and deposition |
| a run of Landscape through time | the versions of the DEM | a simulated surface that Terrain and the program's tools can use when it is active |
| the crop marks of Sentinel-2, the grids of Geophysics, the relief of Terrain, the boreholes of Geoarchaeology (register of the layers) | Anomaly map | where independent sources agree, anomaly polygons checked against the boreholes |
| the orthophoto, or a relief visualisation of the DEM | Samgeo | proposals that become units, classes of the cloud, a GeoPackage |
| the units drawn and reviewed | GeoAI | a model applied to another survey, proposals that become units |
| the orthophoto, and a model trained on Roboflow | Roboflow | proposals by class that become units, classes of the cloud, a GeoPackage; the unsure tiles back to Roboflow to label |
| units in plan and the DEMs | the program (*3D proxies of the units...*) | closed solids with volume |
| the US forms of the PyArchInit database connected | Blender and EMtools (*Build em.json from PyArchInit...*) | `<site>.ppg.em.json` with units, epochs and relations, linked to the chunk |
| the proxies, the active model, the em.json (exported by PyArchInit or built by the plugin) | Blender and EMtools | an EM project in Blender; virtual units back as proxies with volume |
| the proxies and the em.json linked | the web site | unit volumes grouped by epoch |
| the proxies or the units | the program (*Export IFC (BIM)...*) | IFC4 with quantities and relationships |
| an elevation of the program on a plane, a cylinder or a wall traced on the plan | Masonry, Conservation | faces, stones, USM; decay, cracks, interventions |
| an elevation shown, the orthophoto or the DEM | PhotoCAD | a vector drawing in place; outlines into US or USM |
| the stones of a PhotoCAD conversion of an elevation | Masonry (*Measure the stones*) | sizes, courses and mortar share, with the stones of the stone tool and those drawn by hand |
| USM in the drawings of an elevation (drawn, or from PhotoCAD) | Masonry (*Propose relationships...*) | relationships written into PyArchInit |
| a Masonry wall | Conservation (*IFC 4.3...*) | surface features on that wall (on the wall of each stretch along a traced wall), with its GlobalId |
| the model and the sections of the chunk | Architectural elements | parametric solids, STEP and IFC |
| the masks of the photos and the dense cloud | Spirula | a splat that leaves the masked parts out |
| a splat | Spirula (*Mesh from the splat...*) | a mesh kept as a version of the model |
| the active model | Mesh (MeshLab) | a new version: decimated, remeshed, smoothed, repaired |
| photos restored and levelled by Underwater | the program | products in metres with heights below the surface |
| the model of a hull | Shipwreck | sections, drawings, the timber catalogue, 3D timbers |
| the markers on the pegs of a grid | Geophysics | the grid georeferenced on the survey |
| the DEM | Geoarchaeology | the elevations of the collars left empty |
| the 3D model of the units of Geoarchaeology | Geophysics (ERT) | the ERT section in the 3D view with the units and the cores |
| a laser scan or a lidar cloud (program, or terrio) | the program (*Align chunks...*, *Colours from the photos (scans)...*) | the cloud on the photogrammetry, coloured from the photos |
| a dense cloud with its wires | Powerlines | conductors and poles; classes 14 and 15 to leave out of the DEM |
