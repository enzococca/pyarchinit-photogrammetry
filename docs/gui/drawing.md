# Drawing and measures

On the orthophoto and the DEM you draw the stratigraphic units, the section traces and the spot heights, you
measure distances, areas and volumes, and SAM draws units and stones for you. What you draw is saved with the
project, reaches QGIS through the live link and goes into PyArchInit with *Publish*. To put the plan
or an elevation with its drawings on paper: [Printing a view to scale](print-view.md).

**Video** - *Sections, measures and printed plates* (0:49)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/core-09-sections.jpg" src="https://ppg-video.pyarchinit.com/core-09-sections.mp4" width="100%"></video>

## The drawing tools

![The tool rail with the group Drawing open](../img/gui/toolbar-drawing.png)

The tools are in the rail on the left of the orthophoto and the DEM, in groups: *Navigate*, *Drawing*,
*Measurements*, *Sections and analyses*, *SAM and patches*, *Layers and outputs*. A click on a group opens its
panel with the tools; choosing a tool, ++esc++ or a click on the view close it, the pin keeps it open (see
[the tool rail](index.md#the-tool-rail-of-the-2d-view)). *View > Bars > Classic drawing bar* puts them back in a
horizontal bar.

| | Tool | What it does |
| --- | --- | --- |
| ![](../img/gui/icons/sposta-interroga.png){ width=20 } | **Move** | pan and zoom; a click on a feature shows its attributes |
| ![](../img/gui/icons/seleziona.png){ width=20 } | **Select** | choose features to delete, merge or crop ([below](#select-delete-merge)) |
| ![](../img/gui/icons/disegna-unita-stratigrafica.png){ width=20 } | **Draw US** | a unit by its vertices; *Freehand* in its menu ([below](#stratigraphic-units)) |
| ![](../img/gui/icons/modifica-i-vertici-delle-unita.png){ width=20 } | **Vertices** | move, add and remove the vertices of a unit; *Reshape* in its menu ([below](#editing-the-units)) |
| ![](../img/gui/icons/snap.png){ width=20 } | **Snap** | the points on the vertices and segments of the visible layers |
| ![](../img/gui/icons/traccia-sezione.png){ width=20 } | **Section** | two clicks: the section of the model along the trace ([below](#sections)) |
| ![](../img/gui/icons/misura-distanza.png){ width=20 } | **Measure** | distance and height difference |
| ![](../img/gui/icons/quota-puntuale-pyarchinit-quote.png){ width=20 } | **Height** | a spot height for `pyarchinit_quote` ([below](#spot-heights)); *Measuring point* in its menu |
| ![](../img/gui/icons/punto-di-misura-quota-temperatura-bande-e-indici-nel-punto.png){ width=20 } | *Measuring point* (menu of **Height**) | a measuring point: elevation, temperature, bands and indices |
| ![](../img/gui/icons/marker-clic-su-un-punto-proiettato-sulle-foto-che-lo-vedono.png){ width=20 } | **Marker** | a marker where you click ([markers](photos-markers.md#markers)) |
| ![](../img/gui/icons/linea-di-rottura-per-il-tin-e-la-modifica-del-dem.png){ width=20 } | **Lines** | break lines, soft lines and boundaries for the TIN and the DEM edit; the kind in its menu ([TIN and break lines](../tin.md#break-lines)) |
| ![](../img/gui/icons/disegno-libero-linee-poligoni-e-punti-in-layer-propri-anche-in-3d.png){ width=20 } | **Free** (*Free drawing*) | lines, polygons and points in layers of your own, in 3D on the model; the kind, the layer and *Properties...* in its menu ([below](#free-drawings-2d-and-3d)) |
| ![](../img/gui/icons/segment-anything-sam.png){ width=20 } | **SAM** | units and stones drawn by Segment Anything ([below](#segment-anything)) |
| ![](../img/gui/icons/patch-dell-ortofoto-assegna-le-immagini-a-un-area.png){ width=20 } | **Patch** | the photo to use in an area of the orthophoto or of the elevation shown ([patches](processing.md#orthophoto-patches)) |
| ![](../img/gui/icons/elimina-selezionati.png){ width=20 } | **Delete** | the selected features (++delete++) |
| ![](../img/gui/icons/unisci-selezionati.png){ width=20 } | **Merge** | the selected units into one polygon, or contiguous lines |
| ![](../img/gui/icons/cancella-disegni.png){ width=20 } | **Clear drawings** | every drawing of the chunk |
| ![](../img/gui/icons/layer.png){ width=20 } | **Layer** | the [Layer pane](panes.md#layer); *Sections* in its menu |
| ![](../img/gui/icons/sezioni.png){ width=20 } | *Sections* (menu of **Layer**) | the [Sections pane](panes.md#sections) |
| ![](../img/gui/icons/apri-in-qgis-collegamento-dal-vivo.png){ width=20 } | **QGIS** | opens the drawings in QGIS ([QGIS, live](archaeology.md#qgis-live)) |
| ![](../img/gui/icons/pubblica.png){ width=20 } | **Publish** | writes the drawn units and spot heights in PyArchInit |

*Tools > Drawing* has the same tools and a few more that work on an area: *Crop*, *Edit DEM*,
*Crop or export with the selected polygon*. *Area and 3D surface* (group *Measurements*) measures an area.

## Stratigraphic units

![Units on the orthophoto](../img/gui/view-ortho-units.png)

1. **Draw US**: click the vertices, double click to close. With **Freehand** (in the menu of the button, as the
   digitizing techniques of QGIS) press, trace and release; the button then shows its icon.
2. The form asks the fields of PyArchInit's `pyunitastratigrafiche`: area, US (or an existing US of the site),
   unit type (`unita_tipo_s`), stratigraphic index (`stratigraph_index_us`: 1 characterization, 2 US outline),
   type (`tipo_us_s`), draughtsman, date, original survey. The layer shows the same columns (`scavo_s`, `area_s`,
   `us_s`...).

The drawn units are saved in the project and come back when it is opened again.

**Snap** (its menu: vertices, segments, tolerance 6/12/20 px) puts the points of every drawing tool exactly on the
vertices or the edges of the visible layers, shown by a magenta square (vertex) or circle (segment): units traced
along an existing boundary share it, without gaps or overlaps.

*PyArchInit > Publish the drawn units and spot heights* writes `pyunitastratigrafiche`; *Load US polygons on the
orthophoto* shows the units already in the database.

??? example "Command line and API"
    `pa.publish_units(units, sito)`, `pa.us_polygons(sito)`, `archaeo.stratigraphy.export_units`

## Editing the units

![The Vertices tool](../img/gui/view-vertices.png)

**Vertices** (*Edit the vertices of the units*): click a unit and its vertices appear (white squares) with the
middle of each side (cyan dots).

| To... | do this |
| --- | --- |
| move a vertex | drag it |
| add a vertex | drag the middle of a side |
| remove a vertex | ++alt++ + click or right click on it, or ++delete++ on the last one touched |
| keep the outline | ++enter++, or a click on another unit |
| put it back as it was | ++esc++ |

*Snap* works while dragging.

**Reshape** (*Reshape a unit with a line*, in the menu of *Vertices*) works as *Reshape Features* in QGIS: click
the vertices of a line that crosses the outline of a unit twice, double click or ++enter++, and the outline
between the two crossings becomes the line. Drawn outside it widens the unit, drawn across it cuts away the
smaller part; the holes inside stay.

* Each edit is one entry of *Edit > Undo* and a line of the log (*Vertices of US 6: area ... m2*, *US 6
  reshaped*); an outline that would cross itself is refused.
* The proxy of the unit (*US proxies*) is built again by itself with its own base, and undoing the edit brings the
  proxy back too.
* A polygon of PyArchInit changed this way waits for *Save changes in PyArchInit*. The same happens to what is
  saved in QGIS through the live link.

??? example "Command line and API"
    `archaeo.stratigraphy.reshape_polygon(polygon, line)`; `RasterView.begin_vertex_edit`, `move_vertex`,
    `insert_vertex`, `remove_vertex`, `end_vertex_edit`

## Select, delete, merge

**Select**: click a feature, ++shift++ / ++ctrl++ + click to add or remove one, drag a box to select everything it
touches (hidden layers are skipped). The selection is outlined in cyan and, for a single feature, its attributes
appear in the *Layer* pane.

* **Delete** (or the ++delete++ key) removes units, single parts of multi-part units, section traces with their
  drawings, contour and plan-slice lines, and points.
* **Merge** joins units into one polygon (you choose whose US number, area and type to keep; hairline gaps between
  units drawn side by side are closed) or contiguous lines of the same layer.
* The right click opens the same commands; ++esc++ clears the selection.

Polygons loaded from PyArchInit change in `pyunitastratigrafiche` only with *Save changes in PyArchInit* (*Layer*
pane), which asks before deleting.

??? example "Command line and API"
    `pa.update_unit(gid, geometry=..., crs=...)`, `pa.delete_unit(gid)`

## Spot heights

**Height** (separate from SAM): a click reads the elevation on the DEM at full resolution, then the fields of
`pyarchinit_quote`: area, US, unit type, elevation (editable), unit of measure, draughtsman, date, original survey.
*Do not ask again* keeps them for the next clicks (choose the tool again to change them). The points go in the
*Spot heights* layer, are saved in the project and are written with *Publish*.

??? example "Command line and API"
    `pa.publish_quote(points, sito, crs)`, `pa.publish_elevations(chunk, sito, area, us, points)`

## Measuring points

**Point** (*Measuring point*) places a point where you click with its coordinates, the elevation of the DEM, the
temperature and its anomaly, the reflectance of every band and the indices. The points go into the layer
*Measuring points*, are saved with the project, reach QGIS with the other layers and are exported as GeoPackage,
CSV or GeoJSON (*Export the measuring points...*). See [Multispectral and thermal](multispectral.md).

## Free drawings (2D and 3D)

Free drawings are lines, polygons and points placed on the model in **layers of your own** (a default layer
*Disegni 3D*): the outline of a wall, a crack, a find, a profile, anything that is not a stratigraphic unit. Every
vertex has its height on the surface; they are saved with the project, shown in the 3D view, on the plan and on the
elevations, measured in 3D, exported and imported. Nothing becomes a US or a record of PyArchInit by itself: a free
polygon can become a US later with the *US* tool.

![Free drawings in the 3D view: a line over the wall stub, the top of the wall in the layer "Muri", a polygon on the
floor and a point](../img/free-3d.png)

**In the 3D view** (*Draw* in its tool rail: *3D line*, *3D polygon*, *3D point*):

* each click puts a vertex on the surface under the cursor (the model as shown; without a model the point of the
  dense cloud the line of sight meets - the fallback of the picks); a drag between the clicks still turns the view,
  which stays live, with a rubber band to the cursor;
* a vertex snaps to the vertices of the free drawings and to the markers within a few pixels, never to one hidden
  behind the surface;
* **Backspace** removes the last vertex, **Enter** or a double click ends the line or closes the polygon, **Esc** gives
  up; the tool stays on for the next drawing until Esc;
* the segments are straight between the vertices: **Drape on the model** adds vertices on the surface every 20 pixels
  of the screen, so that a line follows the ground or a wall;
* **Select and edit**: a click chooses a drawing (drawn thicker) and shows its vertices on the frozen view; drag one to
  move it (it is picked again on the surface where you let go, never left in the air), Delete removes the chosen
  vertex or, with none chosen, the drawing (a polygon keeps three vertices, a line two), a double click opens the form.
  A drawing the model hides is not chosen where the view does not show it (with the graphics card); the simpler
  renderer without it paints the drawings over the model, so there any drawing seen is chosen.

**On the plan or on an elevation** (*Free drawing* in the tool rail, its menu for *Line*, *Polygon*, *Point*, the
layer and *New layer...*): click the vertices as with the other tools (snap included; a polygon also freehand);
on the plan each vertex takes the height of the DEM there, on an elevation the depth of its relief, so the drawing
is the same 3D feature. A vertex without a value takes the one interpolated along the drawing from its neighbours; a
drawing with no vertex on the DEM (or the relief) is refused. On a raster made before the last change of the chunk's
system (*to rebuild*) the tool is refused, as the other drawing tools.

![The free drawings on the plan, with their layers in the Layer pane](../img/free-plan.png)

**Layers and views.** Each user layer is a layer *Disegni 3D: <name>* of the 2D view, with its colour, in the
[Layer pane](panes.md#layer); hiding it there hides it in the 3D view too. On the plan the drawings are shown by their
x, y; on an elevation those lying on its face (within its depth, plus two cells): a drawing only partly within it
shows its parts within it, as lines. Select and ++delete++ in 2D delete the drawings; every change is one step of
*Edit > Undo*. The drawings follow the chunk when its system changes inside the program (an orientation, the system
of the survey, chunks aligned, the georeference fitted again), not a new alignment by itself (its markers bring the
chunk back to the same frame). After a new alignment the drawings made before do not move at the first fit of the
georeference (*Update georeference*), which adopts them into the new alignment: from then on they follow the later
fits. Those drawn after the new alignment follow the first one already.

**The form** (double click on a drawing in 2D or 3D, or *Free drawing > Properties...*): name, layer (also a new
one), colour (empty: the layer's), attributes as field/value rows, the vertices with their height that can be typed,
and the measures.

![The form of a free drawing](../img/free-form.png)

**Measures.** A line: 3D length, length in plan, height difference. A polygon: 3D perimeter, area in its best plane
(it works on walls) and in plan, slope and aspect, and the **surface of the model** inside it: the connected surface
the polygon was drawn on, seen from its side (an object meshed apart - a box resting on the ground, an island in a
hole - is measured by drawing on it); exactly vertical faces count nothing in plan, vertical sides inside the outline
count their area; a coverage below 1 says the model did not cover the whole outline. *Measure area* on a selected free
polygon shows the same measures.

**Out and back in.** *File > Export > 3D drawings...* writes them all, or one layer, as DXF 3D (a DXF layer per
layer), GeoPackage with Z, GeoJSON or a CSV of the vertices; *File > Import > 3D drawings...* reads a GeoPackage,
GeoJSON or DXF ([exports](exports.md#3d-drawings)). With the live link they reach QGIS as a layer for each of
their layers (*Disegni 3D: Muri*; two or three, *- linee / poligoni / punti*, for a layer with several kinds of
geometry) and RustGIS as three layers *Disegni 3D - linee / poligoni / punti (ppg)*. With QGIS the link is two-way: a free drawing edited, deleted or drawn
there and saved comes back here, with its heights (a vertex without one takes the DEM's) - see
[QGIS, live](../integrations.md#both-ways); with RustGIS it is one-way. The first free drawing of a layer made after the QGIS
project was built needs it built again (*QGIS > Open in QGIS*), as for the elevations. From the command
line: `ppg drawings3d project.ppg list | export --out FILE | import FILE`.

## A drawing classified by orientation

*Strumenti > Disegno > Classifica un disegno...* sorts the lines of a drawing by their direction to an axis. It is the
first
step for the plugins that read a drawing by hand: the frames and the seams of a hull ([Shipwreck](../plugins/shipwreck.md)),
the courses and the joints of a wall ([Masonry](../plugins/masonry.md)). The program never names what it finds: it
only says which lines go which way. The meaning comes from the plugins, after you have checked the plate.

**The drawing.** A layer of [free drawings](#free-drawings-2d-and-3d) on the plan, the drawings of an
[elevation](processing.md#drawings-on-elevations-and-sections) (its lines and the outlines of its units, in its own `(u, v)`), or a file: GeoPackage,
GeoJSON or DXF; a file is put in the system of the chunk as *File > Import > 3D drawings...* does (reprojected from
the system it says, a GeoJSON in longitude and latitude read as WGS 84, refused when it cannot be: no system with a
chunk in a real one, a real system with a local chunk). Every line is simplified (1 cm by default) and cut into its straight pieces: a closed polygon counts
by its sides, the closing one too, and a curve by its straight pieces.

**The axis.** Two points, typed (X1, Y1, X2, Y2) or with *Asse con due clic* on the view (the plan for a plan drawing,
the elevation shown for an elevation's), or *Dall'orizzontale di un prospetto...*: the horizontal of a flat elevation
drawn on the plan. A drawing of an elevation is sorted along its own u axis. The two points must be apart: an axis
with no length is refused.

**The groups.**

| Group | What it is |
| --- | --- |
| along the axis | lines within 15 degrees of the axis; the pieces of one line (broken, or kinked by the simplification) joined into one |
| across the axis | lines within 15 degrees of the perpendicular; the pieces of one line, end to end, within 10 cm of each other along the axis and on the same side, joined - also joints that continue each other across several courses (a straight joint) |
| pairs along / across the axis | two parallel lines 2-50 cm apart that overlap for at least half of the shorter: first the two sides of one closed polygon (a plank or a frame traced as a polygon, also touching the next one; its other edges, the ends, are part of it); then loose lines, each the nearest line of the other and with no other line of the same group close beside them (the next one at least 1.5 times farther). The two sides of one element: a polygon with its **width** |
| other directions | every other straight piece |

Lines evenly spaced (the beds of a wall, every 25 cm) are not pairs: each has two neighbours at the same distance.
A line drawn twice, or the edge two traced polygons share, counts once (closer than 2 cm). Frames drawn as loose lines
whose gaps are about as wide as the frames (12 cm wide every 25 cm) look like evenly spaced lines: trace them as
polygons, or lower *Coppie di linee sciolte* to 1 (the nearest line is enough) or 0 (nearest first).

**Parameters** (*Avanzate*, with *Valori predefiniti*): simplification 0.01 m, shortest piece 0.05 m, along within
15 degrees, across within 15 degrees, joining pieces at most 5 degrees apart, 0.02 m sideways and 0.10 m of gap,
across lines grouped within 0.10 m along the axis, pairs parallel within 5 degrees, 0.02 to 0.50 m apart, overlapping
for 0.5 of the shorter; for loose lines, the next neighbour at least 1.5 times farther.

**The plate.** *Classifica* runs in the background and shows the plate in the window: each element in the colour of
its group with its number, the axis dashed with an arrow, the counts in the legend. *Salva la tavola...* writes it as
PNG or SVG.

![The plate of a hull drawing: frames as pairs across the axis, strakes along it](../img/gui/orient-lines-plate.png)

**The layers.** *Scrivi i layer* writes the elements of a plan drawing as free drawings, one layer per group
(*Classificato - lungo l'asse*, *Classificato - coppie di traverso*, ...; the prefix can be changed), with the heights
of the DEM and the attributes `gruppo`, `elemento`, `angolo` and, for a pair, `larghezza`. It is one step of
*Modifica > Annulla*. Writing again replaces the earlier classification in those layers; drawings made by hand there
stay. An element wholly outside the DEM takes the median height of the others. A drawing of an elevation is not
written on the plan: the plugins read its classification directly.

From the command line: `ppg classify-lines project.ppg CHUNK (--layer NAME | --file F | --elevation ID) --axis
X1,Y1,X2,Y2 [--param name=value ...] [--plate plate.png] [--json out.json] [--layers]`
([Python API](../api.md#a-drawing-classified-by-orientation)).

## Sections

1. **Section**, then two clicks on the orthophoto: the model is cut along the trace.
2. The drawing appears in the *Sections* pane (SVG, DXF profile and 3D DXF in `sezioni/`), and the trace becomes a
   feature of the *Sections* layer.

The SVG is at 1:20, or at the most detailed standard scale (1:50, 1:100, 1:200...) at which it fits about an A0
sheet (a 174 m section across a tell: 1:200); the profile line is 0.5 mm and the DXF grid spacing suits the height
of the section (10 cm in a trench, 1-2 m on a tell).

The menu of the button, *Section options*, chooses whether to cut the model or the dense cloud and which classes to
keep (from the model, the stretches lying on points of those classes). **Plan slice** cuts the model horizontally
into its own layer, with the same choice.

**Plan slices in series (DXF)...** (*Tools > Cloud and model*) cuts the model at regular heights in one go, for
towers and walls: the first height, the last one and the step between them, and a folder. Each height becomes a DXF
of its own (`pianta_102.500.dxf`), with the line of the cut as 3D polylines in the coordinates of the chunk, so the
files lie one above the other in a CAD. The last height is cut too when it falls on a step; it is never passed. At
the end the program lists the heights that had **nothing to cut** (above or below the model): no file is written for
them. If the folder already holds slices of these heights, the program asks before replacing them; those of the heights
that cut nothing any more are removed, so that a drawing of an earlier model does not pass for a result. Only the
slices of this chunk are replaced, known by a mark inside the DXF: when a file with one of these names is something else
(another chunk's, drawn by hand, unreadable, or made before the project was moved or the chunk renamed) the program
names it and writes nothing. The slices of other heights left in the folder are counted at the end. The series is an export: it
draws nothing on the orthophoto and changes nothing in the project.

??? example "Command line and API"
    `ppg section scavo.ppg x1 y1 x2 y2 --out sezione.svg`; `archaeo.sections.section(chunk, p1, p2)`,
    `sections_along(chunk, baseline, interval, half_width)`, `plan_slice(chunk, elevation)`;
    `ppg plan-slices scavo.ppg cartella --start 100 --end 106 --step 0.5 [--overwrite]`,
    `sections.export_plan_slices(chunk, folder, 100, 106, 0.5)`;
    `pa.publish_section_trace`

## Measures

* **Measure**: distance and height difference between two clicks.
* **Measure area and 3D surface** (*Area and 3D surface* in the group *Measurements*, or *Tools > Drawing*: drag a box
  or click a polygon; or *Measure
  the area and the surface* on a selected polygon): the area in plan and of the surface from the DEM and the model,
  the mean slope and the heights; the outline stays in the *Measurements* layer. It also gives the **Munsell colour** of
  the orthophoto inside: the median of its pixels without the darkest and the brightest tenth (shadows, pebbles,
  glare), as Munsell notation and nearest chip of a soil chart (`10YR 5/4`); see
  [Munsell colour](archaeology.md#munsell-colour).
* On the DEM the status bar shows the **slope** and the **aspect** under the cursor and, with a DTM kept as a
  version, the height above the ground. *Tools > DEM and terrain > Slope of the DEM* and *Aspect of the DEM* make the
  two rasters
  (white to red; a colour wheel from the north) and show them, with the degrees under the cursor. The 3D view
  colours the dense cloud by *Height above the ground* once its ground is classified.

### Measuring on the 3D view

The measures also work on what the 3D view shows - the model, the textured model, the dense cloud or the tie points -
with no orthophoto and no DEM. With the 3D view in front, **Measure** and **Measure area and 3D surface** of the
drawing bar measure on the model instead of the orthophoto (they do the same when there is nothing to measure on in
2D); the button **Measure** in the rail of the 3D view (group *Draw*) has *Distance*, *Area and surface*, *Coordinates
of a point* and *Clear the measure*. The vertices are picked as those of the [free drawings](#free-drawings-2d-and-3d):
a click is a vertex on the surface under the cursor, a drag still turns the view, Backspace removes the last vertex,
a double click or Enter ends, Esc gives up the measure in progress.

* **Distance**: a polyline of any number of vertices. While you click, the status bar and the corner of the view show
  the 3D length so far; at the end the 3D length (sum of the straight segments), the length in plan, the height
  difference between the first and the last vertex and the **length along the surface** (on a model, the line carried
  along the lines of sight onto the model at full resolution every half edge of its triangles; on a cloud, draped
  every 20 pixels as *Drape on the model* does). The result goes to the status bar and the log.
* **Area and surface**: a polygon. The area in plan, the area in the mean plane of the vertices, the **surface of the
  model inside it** when the chunk has a model (the same computation as the measures of a free polygon, in the
  background), the 3D perimeter and in plan, the slope of the mean plane. Without a model the message says that the
  area is the one of the mean plane. The result goes to a message box and the log, as for the area in 2D.
* **Coordinates of a point**: X, Y, Z of the clicked point in the chunk's system (its EPSG code, or *local system*).

**Large models and clouds.** The view shows a big model as a coarse copy (more than 600 000 faces: a preview made once
and kept beside the model; a textured model above 8 million faces with VTK, 3 million with the software view, without
its texture) and a big cloud as a sample of its points. The measures do not depend on what is shown: a click is placed
on the model at **full resolution** (a ray cast on every face of `model.ply`), the length along the surface and the
surface inside a polygon are computed on the full model too (the polygon reads only the faces around it), and a click
on a cloud is refined on the plane of the **whole** cloud along the line of sight. On a synthetic terrain of 5, 20 and
50 million faces a point lands within 0.2 mm of the true surface (the error of the triangles themselves), the length
along the surface within 0.5 mm over 84 m, the surface inside a polygon within 2 parts per million; shown as its
preview alone, the same clicks would be 3-14 cm off. What is needed is prepared in the background when the measure
starts (about 2 s for 5 million faces, 9 s for 20 million, 24 s for 50 million; an index of the cloud for more than 2
million points): meanwhile the view keeps turning, the corner says *Preparing the model for drawing...* and the clicks
are kept and placed when it is ready, unless the view has moved. A click outside the model gives nothing. Numbers and
method: [Benchmark](../benchmark.md#measuring-on-large-models-and-clouds-version-110).

The measure is drawn in magenta until the next one starts or *Clear the measure* (or *Clear drawings*); it is not
saved with the project. Values are in metres in the chunk's coordinates; a chunk only aligned - no reference, no scale
bar, no scale applied - is measured **in model units**, and every result says so.

Two more entries of the same menu set the units of such a chunk:

* **The model is in metres**: a check that declares the chunk's coordinates metres (a model already measured in
  metres, as an imported model or a laser scan is): from then on the measures are in metres. It follows the active
  chunk; when the chunk is in metres anyway - a coordinate system, markers with coordinates, scale bars, a scale
  applied - it is checked and greyed out, and its tooltip says why. *Edit > Undo* takes it back.
* **Scale from a known distance...**: click two points on the model whose true distance you know (the ends of a
  ruler, two targets); the pick ends by itself at the second point. A small window shows the distance as measured
  now and asks the true one in metres; on OK the chunk is scaled by the true distance over the measured one, **about
  the first point** (it stays where it is). It is a motion of the chunk as *Orient the local system* makes one: the
  drawings, the markers' references, the sections and the reconstruction region follow the model;
  the DEM, the orthophoto, the elevations and the other rasters are in the old units and are listed as stale, with
  *Rebuild the stale products*. The chunk then counts as metres, the log says the factor, the picked distance becomes
  the last measure, and *Edit > Undo* takes the whole scale back in one step. It is refused when the chunk has a
  coordinate system, markers with coordinates, scale bars or referenced photos (they give the scale), when it is
  aligned to another chunk (scale the reference), or when the two points coincide.

## Contour lines and volumes

![The Contour lines window](../img/gui/dialog-contours.png)

**Contour lines** (*Tools > DEM and terrain > Contour lines...*, also in the tool rail) draws the lines as a layer to
query (elevation, index line), which stays when you switch between DEM and orthophoto, and exports them as DXF, GeoJSON
or GeoPackage.

* The window shows the elevation range of the DEM and proposes a round interval giving at most about 50 levels (5 cm
  on a trench, 50 cm on a tell 20 m high); it asks before an interval that would give more than 300 levels.
* *Smoothing* (Gaussian, in metres) helps with drone DSMs.
* The lines keep their vertices within half a pixel, and closed rings smaller than 25 pixels (noise) are left out:
  a tell gives thousands of lines instead of 158,000, added to the view in one go.

![The Cut / fill volume window](../img/gui/dialog-volume.png)

**Cut / fill volume** (*Tools > DEM and terrain > Cut / fill volume...*): the reference is the surface before the
work - a plane at
the original ground level or the DEM before the excavation. *Cut* is the volume removed (now below the reference),
*fill* the volume added; with *Minimum height of the area* the deposit above the lowest point. Partial cells along
the edge of the polygon are weighted by the share they cover. The volumes between the phases of an excavation are in
[Excavation phases](archaeology.md#excavation-phases).

??? example "Command line and API"
    `ppg contours`; `archaeo.terrain.contours`, `volume`, `hillshade`, `slope_degrees`; `pa.publish_volume`

## Segment Anything

SAM 2.1 draws the units by itself. It is installed on request (*Tools > Drawing > Segment Anything (SAM) > Install /
update
SAM 2.1...*) in its own environment, with the PyTorch build for the graphics card: CUDA on NVIDIA cards (picked by
the installer on Windows and Linux), Apple's GPU through MPS on the Mac (about 3.5 times faster than the CPU on an M4
Pro). The window at the end of the installation says which one is used.

**SAM** in the tool rail works in the way chosen from its menu:

| Way | What you do |
| --- | --- |
| **Touch** | click an object: SAM looks at the part of the orthophoto on screen, so zoom in for details and out for large units |
| **Box** | drag a box around one object |
| **Area** | drag a box: every unit inside |
| **Stones** | drag a box over a wall face or a paving: every stone ([below](#stone-by-stone-drawing)) |

The mask appears dashed with the form of the unit: *Save*, *Cancel*, or *Correct* (++shift++ + click adds a part,
right click removes one, ++enter++ saves, ++esc++ discards).

* **The whole orthophoto** scans it in overlapping tiles of 1024 pixels, at a chosen resolution and thoroughness
  (normal, high, maximum: more points and crops per tile): objects cut by the tiles are joined, duplicates dropped,
  and the units do not overlap (smaller ones are cut out of larger ones). The automatic units go to the layer *Units
  from SAM* without a US number, ready for the [US proposal](archaeology.md#us-proposal).
* The menu also chooses the **model**, from *Very fast (tiny)* to *Very accurate (large)*.
* *Prompts on the photos* segments an object on a photo.
* **Memory over long sessions.** SAM runs in a process of its own, which gives back the graphics card's memory after
  each segmentation and is replaced by a fresh one (a few seconds to load the model again) after 50 automatic
  segmentations, or when it uses more than 6 GB (on the Mac the memory of the Apple GPU counts too). The environment
  variables `PPG_SAM_MAX_REQUESTS` and `PPG_SAM_MEMORY_LIMIT_MB` change the two limits, `0` turns one off: for
  example `PPG_SAM_MEMORY_LIMIT_MB=4000` on a Mac with 16 GB, or a higher limit for the *large* model. Each
  replacement is written in the log.

### Stone-by-stone drawing

**Stones**, on the orthophoto or on the orthophoto of an elevation: drag a box over a wall face or a paving and SAM
2.1 outlines every object in it. The stones stay (equivalent diameter between the smallest and the largest stone
asked, compact shape), the mortar and the soil go. They form the layer *Stones* of that image, kept with the project:
a box drawn again replaces the stones inside it, and wrong ones go with *Select* and ++delete++.

*Tools > Drawing > Segment Anything (SAM) > Export the drawing of the stones* writes them as DXF (closed polylines on
the layer `PIETRE`), SVG at a scale or GeoJSON, in the coordinates of the image (metres along and up the wall for an
elevation).

#### Two ways of scanning

* **Tiles**: square tiles of 384 pixels that overlap by a third. A stone cut by the inner border of a tile is left to
  the neighbour tile, which sees it whole; a stone seen whole by two tiles is kept by the one whose core holds its
  centre. Overlaps are then resolved smallest first: each larger outline loses what the smaller ones cover. SAM only
  ever sees one small tile, so its memory does not grow with the area: this is the way for large areas.
* **One image**: the whole box in one image for SAM, or in tiles of 1024 pixels joined at the seams when it is
  larger, with the *Thoroughness* (*High* and *Maximum* also look at crops of each image: more small stones, much
  more memory).
* **Automatic** (default): one image when the box fits in 1024 pixels at the pixel searched, tiles otherwise. A
  small box is scanned as before.

#### The parameters

| Field | CLI / API | What it does | Raise it | Lower it | Cost |
| --- | --- | --- | --- | --- | --- |
| *Smallest stone (m)* | `--min-size` / `min_size` | stones narrower than this (equivalent diameter) are left out; also sets the default pixel (an eighth of it) | pebbles and gravel crowd the drawing | small stones are missing | lower: a finer default pixel, more tiles |
| *Largest stone (m)* | `--max-size` / `max_size` | wider outlines (a whole wall face, a patch of soil) are left out | big blocks are missing | patches of ground pass as stones | none |
| *Method* | `--method` / `method` | `auto`, `tiles`, `merge` (one image) | - | - | tiles: memory of one tile |
| *Thoroughness (one image)* | `--thoroughness` / `thoroughness` | `normale`, `alta`, `massima`: SAM's crops on each image; one image only | small stones are missing on a small box | memory runs out on a large raster | high and maximum: several times the memory and time |
| *Remove plants*, *Green threshold* | `--max-green` / `max_green` | outlines whose mean excess green (`2g - r - b` on the normalised colours) is above the threshold are dropped; off by default | greenish stones are dropped | tufts and bushes remain | one more reading of the raster |
| *Only the stones with their centre in the selected polygon* | `--area` / `area` | keeps the stones whose centre is in the area; the tiles far from it are not read | - | - | less: only the tiles near the area |
| *Pixel (m/px)* | `--resolution` / `resolution` | the pixel SAM sees; empty: an eighth of the smallest stone, never finer than the raster | the run is too slow; the stones are large | small stones are missing | finer: about four times the tiles for half the pixel |
| *Tile (pixels)* | `--tile` / `tile` | the side of a tile; empty: 384 (tiles, more when the largest stone needs it) or 1024 (one image) | small stones are many and the run is slow | small stones are missing | larger: fewer tiles, each slower, more memory |
| *Points per side (density)* | `--points-per-side` / `points_per_side` | SAM tries a grid of this many points a side on each tile; empty: 48 (tiles) | small stones between others are missing | the run is too slow | time grows with its square |
| *Quality threshold (IoU)* | `--iou` / `iou_threshold` | how good SAM must judge a mask; empty: 0.7 (tiles) | doubtful outlines (shadows, joints) | real stones are missing | none |
| *Stability threshold* | `--stability` / `stability_threshold` | how little a mask may change with its threshold; empty: 0.85 (tiles) | blurred outlines | real stones are missing | none |
| *Minimum solidity* | `--min-solidity` / `min_solidity` | area over its convex hull: groups of stones and mortar are less compact | groups of stones pass as one | irregular stones are dropped | none |

The tiles overlap by a third of a tile, or by the largest stone when it is wider. The tile itself grows to twice
the largest stone (with room for an elongated one) when that is more than 384 pixels - 602 pixels at 5 mm/px for
stones up to 1.2 m - so that a stone with its centre in a tile's core is whole in that tile and no large stone is
lost on a seam. A *Tile* given smaller is raised the same way, and the log says so.

A tile is never larger than 1024 pixels: SAM works on images of 1024 pixels (a larger one is shrunk and the
small stones lose their detail) and its memory grows with the square of the tile. When the largest stone would
need more - stones of 1.2 m at 2 mm/px, for example - *Automatic* takes the one-image method, which joins the
parts of a stone across its seams; with *Tiles* the tile stays at 1024 pixels, and the log warns that stones
larger than about 409 pixels (0.82 m at 2 mm/px) may be lost near the seams: choose a coarser pixel or the
one-image method.

#### Starting values

| Case | Pixel | Method | Smallest / largest (m) | Tile | Points | Green |
| --- | --- | --- | --- | --- | --- | --- |
| Drone orthophoto of collapses, 1-1.5 cm/px | the raster's (empty) | Tiles | 0.08 / 1.0 | 384 | 48 | 0.03 |
| Close-range detail orthophoto, 3-5 mm/px | 0.003-0.005 | Tiles | 0.08 / 1.0 | 384 | 48 | 0.03 where there are plants |
| Wall elevation, 5 mm/px | 0.005 | Tiles | 0.1 / 1.2 | empty (602) | 48 | off |
| Paving | 0.005 | Automatic | 0.05 / 0.8 | empty | empty | off |

The same structures on detail orthophotos at 3 mm/px gave about 2.4 to 2.75 times the stones of the drone orthophoto at 1.09 cm/px
([The stones of a site](../workflows/stones.md)). On a huge elevation *High* at 1.25 cm/px filled the memory of the
Apple GPU: use *Tiles*, or *Normal*.

#### From the interface

Choose **Stones** from the menu of **SAM** in the tool rail, show the orthophoto (or an elevation) and drag a box. To keep only an area
- the outline of a structure, the face of a wall - select its polygon first with *Select* (a unit, a drawn polygon):
the dialog then offers *Only the stones with their centre in the selected polygon*, and only the stones there before
with their centre in it are replaced. The dialog keeps the values used last; an empty field under *Advanced* is
automatic.

![The dialog of the stone tool](../img/gui/dialog-stones.png)

#### From the command line

`ppg stones` takes a project (the orthomosaic, or `--elevation NAME`) or a GeoTIFF outside a project:

```bash
# drone orthophoto of collapses, 1.09 cm/px: the areas drawn in a GeoPackage, plants removed
ppg stones orthophoto.tif --out stones.dxf --method tiles --min-size 0.08 --max-size 1.0 \
    --area areas.gpkg --area-layer areas --max-green 0.03

# close-range detail orthophoto resampled to 3 mm/px
ppg stones detail.tif --out detail_stones.geojson --method tiles --resolution 0.003 \
    --min-size 0.08 --max-size 1.0 --max-green 0.03

# wall elevation at 5 mm/px
ppg stones wall.ppg --elevation "North face" --out face_stones.dxf --method tiles --resolution 0.005 \
    --min-size 0.1 --max-size 1.2
```

`--area` reads a GeoJSON or a GeoPackage (`--area-layer`: its table; default the first) in the coordinates of the
raster; several polygons count as one area. `--bounds xmin,ymin,xmax,ymax` still limits the search to a box. The
API is `archaeo.stones.find_stones(raster, segmenter, ..., method=, tile=, points_per_side=, iou_threshold=,
stability_threshold=, area=, max_green=)` ([API](../api.md)).

What to check by hand afterwards: stones in deep shadow (SAM outlines the shadow, or misses the stone), pebbles on
gravel taken as stones, and the outlines joined across a narrow joint.

??? example "Command line and API"
    `ppg stones`; `archaeo.stones.find_stones`, `stones_by_tiles`, `excess_green`, `read_area`;
    `ai.sam.segment_orthomosaic(chunk, segmenter, points=, labels=, box=, bounds=)`,
    `auto_units(chunk, segmenter, bounds=, resolution=, thoroughness=)`, `read_orthomosaic`,
    `segment_photo_and_classify(...)`
