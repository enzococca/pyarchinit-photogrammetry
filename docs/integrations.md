# Integrations: QGIS, RustGIS, Metashape, WebODM, Photo3D

## QGIS, live

*QGIS > Apri in QGIS (collegamento dal vivo)* (or the QGIS button in the group *Layers and outputs* of the tool rail)
writes a QGIS project next to the `.ppg` (`<name>_qgis/<name>_ppg.qgs`) and opens it:

* rasters: the orthomosaic, the DEM (hillshade, hidden at first) and the DEM values;
* vectors, in the group *Disegni (aggiornati dal vivo)*: one layer for each layer of the program that has
  drawings (see [below](#one-layer-in-qgis-for-each-layer)), read from the tables of one GeoPackage,
  `disegni_ppg.gpkg`: `unita` (unit polygons with the columns of `pyunitastratigrafiche`,
  label = `etichetta`), `poligoni` (zones, stones, patches, the polygons of plugins), `sezioni`
  (section traces), `curve` (contour lines, label = elevation), `linee` (other lines), `punti`
  (measuring points and other points) and `quote` (spot heights with the columns of
  `pyarchinit_quote`, label = `quota_q`).

The GeoPackage is updated 0.4 s after every change in the interface (new drawing, removed
layer, edited attribute), in place and in one transaction, and the project asks QGIS to redraw
those layers every second: QGIS reads a GeoPackage again at every redraw, so what you draw here
appears in QGIS by itself, without *Refresh*.

**Only the layers ticked go to QGIS.** A layer unticked in the *Layer* pane (also with *Nessuno*, or by a step of
*Modifica > Annulla*) is hidden in QGIS too: within the same 0.4 s its features leave the tables of the GeoPackage,
and they come back - the same rows, with the edits made on them by hand - when the layer is ticked again. Hiding a
layer deletes nothing: its drawings and the edits kept with the chunk stay in the project, and nothing is read back
as deleted in QGIS. What was saved in QGIS on a layer a moment before it was hidden is still taken, and a feature
drawn in QGIS on a hidden layer (its name in the column `layer`) joins that layer here and is hidden with it. The same
holds for the layers of the free drawings in 3D (`disegni_3d_*`) and for RustGIS, which reads the same file. The
layer of QGIS stays in the project, empty while its layer is hidden here; the drawings on elevations and sections
(`prospetto_*`) are always written. **The ticks are saved with the project** (those of the plan with the chunk, in
`layers_hidden`; those of the free drawings with their layers): opened again, it shows - and sends - the layers that
were ticked. A layer that a plugin draws again, or a new one of the same name, stays unticked until it is ticked. The
ticks of the layers of an elevation shown in the 2D view are the view's, and are not saved.

### One layer in QGIS for each layer

The QGIS project has **one layer for each layer of the program that has drawings**, with the name it has in the
*Layer* pane - *Unita' stratigrafiche*, *Quote*, *PhotoCAD: Ortofoto 1*, *Disegni 3D: Muri* - so each can be styled,
hidden, ordered and edited by itself. Each is a view of its table filtered on the column `layer`
(`"layer" = 'PhotoCAD: Ortofoto 1'`: *Layer Properties > Source > Provider Feature Filter*), and has the name of the
layer as the default value of that column: what is drawn in it in QGIS is saved with that name, and comes back in
that layer here.

* A feature is written in the table of its own geometry. A layer that holds lines and polygons - a PhotoCAD drawing
  with open and closed polylines - makes two layers in QGIS, *PhotoCAD: Rilievo - linee* and *PhotoCAD: Rilievo -
  poligoni* (and *- punti*): QGIS has one kind of geometry in a layer.
* A layer without drawings makes none: a project without sections or contour lines has no empty *Sezioni* or
  *Curve di livello* in QGIS. The same holds for the tables of the elevations (`prospetto_*`).
* Rows without a name in `layer` (a feature saved in QGIS without one, in a project written up to
  1.7.8) are shown in a layer with the name of
  their table, *Linee (ppg)*, *Poligoni (ppg)*, *Punti (ppg)*.

**What updates by itself and what needs *Apri in QGIS*.** The layers the QGIS project has are updated live, as
before: features drawn, changed or deleted here, and a layer unticked (emptied) and ticked again (filled again). The
list of the layers is written when the project is: a layer that got its first drawings, was renamed, or was unticked
when the project was written is not in it. The program says so once, in the log and in the status bar (*QGIS: il
progetto aperto non mostra ancora «...»*): choose *QGIS > Apri in QGIS* again, which adds the layers of now to the
project ([styles made by hand stay](#styles-made-by-hand-in-qgis-are-kept)). The first unit, section or spot height of a
project is in the same case: draw it here, then *Apri in QGIS*.

A QGIS project written by 1.7.8 or earlier - seven layers, one for each table - keeps working as it did, both ways,
until *Apri in QGIS* updates it (its layers of whole tables are replaced by one layer for each layer). The GeoPackage of 1.7.8 held every feature of a layer in the table of the first
one drawn (a line among the polygons, which QGIS could not draw): at the first write the rows are moved to the table
of their geometry, with the edits made on them by hand, and nothing is read back as deleted or drawn in QGIS.
RustGIS reads the same file by its tables, as before.

### Styles made by hand in QGIS are kept

The symbology, labels, opacity and the other layers of the QGIS project are the user's: *Apri in QGIS* never writes
them over.

* A project that already shows every layer is **opened as it is** - nothing is written.
* A project that misses layers (a new layer, a renamed one, a new product), or shows layers the program no longer has,
  is **updated in place** by QGIS's own Python: the missing layers are added, the program's layers no longer there
  removed, the rasters pointed at their file again. The user's own layers (a basemap, a cadastre), the groups, the
  layouts and the styles stay as they are. Save the project in QGIS before choosing *Apri in QGIS*: an update written
  while QGIS has the project open is lost when QGIS saves it again.
* Before the project is touched, the style of each layer of the program that was changed in QGIS since the program
  last wrote it is kept as a `.qml` file in `<name>_qgis/<name>_ppg_stili/` (with `stili.json`). A layer written
  again - the project deleted, or the layer removed and back - takes that style instead of the program's.
* The live GeoPackage has in its table `layer_styles` the program's default style of each table, written once: QGIS
  uses it for a layer of the GeoPackage added by hand. A default saved there in QGIS (*Layer Properties > Style >
  Save as Default > Datasource Database*) is never overwritten, and new layers of that table take it.
* *QGIS > Ripristina gli stili predefiniti in QGIS...* forgets the kept styles and gives the program's layers in the
  project the program's style again; the other layers are left as they are.

The rows of the tables are updated in place by identity: a feature keeps its `fid` while it lives, and a table is
made again only when the reference system of the chunk changes.

### Both ways

With *QGIS > Collegamento dal vivo con QGIS (nei due sensi)* on (it is turned on by *Apri in
QGIS*, and stays on for a project already linked), what is saved in QGIS comes back too. Edit
the layers *Unita' stratigrafiche*, *Quote*, *Sezioni*, those of the free drawings (*Disegni 3D: ...*) or
those of the plugins in QGIS as any layer
(*Toggle Editing*, draw, move vertices, change attributes in the attribute table, delete) and save
the edits: within a second the window has them.

* **Units**: the outline and the columns of `pyunitastratigrafiche` - `us_s`, `area_s`,
  `unita_tipo_s`, `scavo_s`, `stratigraph_index_us`, `tipo_us_s`, `disegnatore`, `data`... - and
  the other columns (also those added in QGIS) as attributes of the unit. A unit of several
  polygons is one row per part (`ppg_parte`). A unit drawn in QGIS becomes a unit here, in the
  layer *Unita' stratigrafiche*, with the site of the project when `scavo_s` is empty. A polygon
  loaded from PyArchInit and changed in QGIS waits, as when it is changed here, for *Salva
  modifiche in PyArchInit*.
* **Spot heights**: the point and the columns of `pyarchinit_quote` (`quota_q`, `us_q`...).
* **Sections**: the name (`etichetta`) and the trace (its first and last vertex). A section whose
  trace moved, or drawn in QGIS, is cut again in the background with the options of the chunk,
  when it has the model (or the dense cloud); the drawings of a section deleted in QGIS stay in
  `sezioni/`.
* **Free drawings** (a layer *Disegni 3D: <layer>* for each of their layers, two or three - *- linee*, *-
  poligoni*, *- punti* - when it holds several kinds; tables `disegni_3d_linee`,
  `disegni_3d_poligoni`, `disegni_3d_punti`): the geometry with its heights, the layer (`layer`),
  the name (`name`), the colour (`colour`, `#rrggbb`) and the attributes, each in its column. A
  column added in QGIS is a new attribute, an emptied one takes the attribute away; the JSON of
  the column `attributes` is read too, and a column edited beside it wins. A feature drawn in QGIS
  becomes a free drawing of the layer written in `layer` (made when it does not exist; *Disegni*
  when empty); a feature deleted there is removed here. **Heights**: a vertex keeps the Z it has
  in QGIS. A vertex without one - a layer edited without Z, or a vertex added in QGIS, which
  writes it with Z 0 or with no number at all (NaN: QGIS 3.42, a vertex inserted in a line with
  heights) - takes the height of the DEM under it, or, where the DEM has none, the
  height between its neighbours along the drawing; the log says how many heights came from the
  DEM. With a DEM to be made again and no other height to go by, the feature is not taken (a line
  in the log), and the next change made here writes the program's drawing over it: make the DEM
  again first. A feature of several parts keeps the first, a
  polygon loses its holes: the log says so. The three tables exist once the chunk has a free
  drawing (make one here, then *Apri in QGIS*).
* **The other drawings of the plan** (a layer for each, tables
  `poligoni`, `linee`, `punti`): the layers that only the 2D view holds - those a plugin draws
  (*PhotoCAD: Ortofoto 1*...), those drawn in QGIS. A feature moved, changed in its columns or
  deleted in QGIS is moved, changed or deleted in its layer here (the column `layer` says which);
  the columns of the plugin stay as they are. A feature drawn in QGIS goes to the layer written
  in `layer`, made when it does not exist (*Disegni da QGIS* when empty). A feature of several
  parts keeps the first, a polygon loses its holes, and a geometry that is not of its
  table (a point saved in the table of the lines) is not taken: the log says so. A line drawn in the layer of the
  lines of a layer that began with a polygon, or the other way round, is taken as any other. These edits are kept with
  the chunk (`plan_edits`) and saved with the project: when the plugin draws its layer again from
  its results - after *Salva*, a step, another raster shown - they are put on it again, so a
  feature deleted here or in QGIS stays deleted. An attribute of such a feature changed here, in
  the table of the *Layer* pane or with *Modifica etichetta...*, is kept the same way and goes
  to QGIS in the row of the feature. A new run of the plugin that makes other features (a new
  conversion) starts from its new results: at the next *Salva* the edits made on the features the
  layer no longer draws leave the project (the log says how many; what was drawn in QGIS on the
  layer stays), while a layer that is only hidden keeps them all. The tables are read with the
  plan of the active chunk in the 2D view.

Each save made in QGIS is one entry of *Modifica > Annulla* (*Annulla: Da QGIS: US 6
modificata*; several features: *Da QGIS: 3 modifiche*) and a line of the log for each feature.
The drawings are stored in the chunk, the layers drawn again, and the GeoPackage brought to the
program's version of those rows (its label, its area...). When the outline of a unit that has a
3D proxy changes, the proxy is built again by itself, with the base it was built with (the plane,
the thickness or the DEM after the removal, kept with the proxy since this version; for a proxy
of an earlier version the missing value is asked once); when only its number changes the proxy
takes the new name. Undoing the entry brings the proxies back with the polygons, and the
sections are cut again along the traces they had.

How the program tells the edits of QGIS from its own: every feature has an identity, `ppg_id` (a
UUID kept with the unit, the spot height or the section, and also used by the QField package),
and the rows are written one by one by that identity, so a row keeps its `fid` while its feature
lives and an edit session of QGIS never loses its rows. Each row also holds `ppg_sig`, the
signature of what the program last wrote in it: a row whose geometry or attributes no longer
match was edited by another program. Rows without an identity were drawn there (they get one at
once); rows that disappeared were deleted there. The window looks once a second whether another
program committed to the file (`PRAGMA data_version` of a connection kept open: its own writes do
not count), and never writes over an edit or a deletion it has not read yet. Since the signatures live in the
file, the edits made in QGIS while the program was closed come back when the project is opened
again (deletions made meanwhile excepted: the program writes those features again).

* **Invalid outlines** (a polygon crossing itself) are made valid; one with no area left, or a
  feature without geometry, is skipped, with a line in the log.
* **Reference system**: a layer whose reference system is not the project's is refused (a line
  in the log), as is a single feature written in another one.
* **QGIS holding the file** while it saves: the window reads a moment later.
* **One way only**: the layers the program draws from its own data - contour lines (table
  `curve`), zones, stones, patches, crop and measured areas, measuring points, break lines, the
  TIN, the traces of the ties - are computed again at every change, so there is nothing an edit
  of QGIS could be kept in: it is not taken, the log says so once for each layer (*Da QGIS: il
  layer Pietre è disegnato dal programma dai suoi dati e si modifica nel programma...*), and the
  rows go back as they were at once. Edit them here (stones, zones, patches have their tools),
  or copy them to a layer of yours in QGIS. The drawings on elevations and sections are one-way
  too (below), as are the free drawings and the drawings of the plan in RustGIS. To give a
  drawing of a plugin heights and the tools of the free drawings, make it a free drawing: for a
  PhotoCAD conversion, [*Free drawings...*](plugins/photocad.md#free-drawings) of its pane; for
  any other, *File > Import > 3D drawings...* of its export.
* **What you see in QGIS**: the layers are redrawn every second by the QGIS project the program
  writes (*Apri in QGIS*), also during an edit session; nothing has to be refreshed by hand. If
  QGIS shows a change only after *Refresh*, its project has lost the automatic redraw (below):
  *Apri in QGIS* again.

Up to 0.4.1 the drawings were GeoJSON files set to *reload data every second*, and new
drawings appeared only after *Refresh*: QGIS keeps GeoJSON in memory, and QGIS 3.34-3.42
does not start the refresh timer of a layer read from a project saved with
`autoRefreshMode` (the style, read first, sets the mode while the interval is still 0;
the mode is then set again unchanged), so the map kept showing its cached image. The
project is therefore written with the older `autoRefreshEnabled` attribute, which QGIS
reads in the right order. A project saved again by those QGIS versions gets the new
attribute and loses the automatic redraw on the next opening: open it from here (*Apri in
QGIS* rewrites it). Use *Apri in QGIS* once to move a project linked with 0.4.1 to the
GeoPackage. A project that has been opened in QGIS stays linked when it is reopened here;
rasters made after the QGIS project (a new DEM, a new orthomosaic) appear after *Apri in
QGIS* again. The project is created by QGIS's own
Python (`/Applications/QGIS*.app`, `C:\Program Files\QGIS*`, `/usr/bin/qgis`, or `PPG_QGIS`),
so styles and labels are native QGIS ones. Units published to PyArchInit
(`pyunitastratigrafiche`) are of course visible in the PyArchInit layers of QGIS too.

### Drawings on elevations and sections

The live GeoPackage also holds the drawings made on elevations and sections, placed on the survey in 3D (tables
`prospetto_<id>_unita`, `_quote`, `_punti`, `_pietre`, `_profilo`; PolygonZ, PointZ, LineStringZ in the system of the
chunk), refreshed with the plan's and one-way. QGIS shows them in its 3D view, RustGIS in the group
"<chunk> - prospetti". *QGIS > Apri il prospetto in QGIS*, with an elevation shown, opens a project of the elevation
unfolded: its orthophoto and its drawings in its own metres (u, v), like a plan of the façade, one layer per kind
(`unita`, `quote`, `punti`, `pietre`, `linee` of `<name>_<id>_disegni.gpkg`, no reference system).

That project goes both ways **on request**: what is drawn, moved, changed or deleted in its layers (saved in QGIS)
comes back with *QGIS > Rileggi il prospetto da QGIS*, one step of *Modifica > Annulla*. The program keeps beside the
GeoPackage what it wrote there (`<name>_<id>_disegni.gpkg.ppg.json`) and takes only what QGIS changed since: units,
spot heights and lines by their `ppg_id`, measuring points by their `label`, stones by their outline; a new feature
gets an identity of its own, a spot height moved gets its height from the surface again. Opening the elevation in
QGIS again first reads what was changed there. The live link itself stays one-way for the elevations: its tables
are in 3D in the system of the survey, where a drawing of the façade cannot be edited as such.

## RustGIS

[RustGIS](https://github.com/opengeos/RustGIS) is a desktop GIS that can be driven by other programs on the same
computer. *QGIS > Open in RustGIS (live link)* opens it with the active chunk, and the checkable
*QGIS > Live link with RustGIS (both ways)* keeps it linked: what you draw here reaches RustGIS by
itself, and what you draw, change or delete there comes back, as with QGIS. The link needs **RustGIS 0.4.0 or later**
(an older one is refused, saying which version it needs).

What goes to RustGIS:

* the drawing tables of the chunk, the same GeoPackage as the QGIS link (`disegni_ppg.gpkg`: `unita`, `poligoni`,
  `sezioni`, `curve`, `linee`, `punti`, `quote`), as layers in a group named after the chunk;
* the rasters of the chunk's QGIS project, each once and hidden except the orthomosaic: the orthomosaic, the DEM
  (its values), the multispectral products (reflectance in false colour, indices, zone rasters), the thermal
  orthomosaic and its anomalies, the results of the raster calculator and the rasters of plugins. The shaded relief is
  QGIS's way of drawing the DEM and is not sent. A large tiled GeoTIFF with internal overviews, which RustGIS would
  open from an overview, is served from this computer and read in place, at full resolution where the view needs it;
  the others go as their files, and one RustGIS cannot read as it is goes as a copy it can read (made once, with a
  progress window for the large ones).

What comes back, both ways: the **units** (outline and the columns of `pyunitastratigrafiche`), the **spot heights**
and the **sections** (name and trace; a section whose trace moved is cut again). The contour lines, zones, stones,
patches, measuring points and the drawings of plugins are computed by the program: an edit made to them in RustGIS is
not read back. Each batch of edits is one entry of *Edit > Undo* (*Undo: From RustGIS: ...*), exactly as for QGIS, and
the window looks at RustGIS every two seconds while the link is on. PyArchInit stays on the side of the program: the
units drawn in RustGIS reach it from the window (*Save changes in PyArchInit*, *Publish the drawn units and spot
heights*), never from RustGIS.

**Turn on the control once.** RustGIS serves its tools to other programs only while *Let your Agents Control RustGIS* is
ticked in the settings of its AI Assistant. That box is your consent, kept in RustGIS: the program never changes it. If
it is off, *Open in RustGIS* starts RustGIS when it is not open (on macOS it brings an open one to the front) and waits
for it up to a minute (*Waiting for RustGIS (up to 60 seconds)*), asking every half second: tick the box within that
minute and the link starts without trying again; after the minute a message says what to tick and asks to try again. The
program finds the running RustGIS from the file it publishes in its settings folder and reads its token from there at
every request; the token is never kept, logged or shown.

How it behaves:

* **Timing**: RustGIS never writes its edits to a file, so the window asks it for the layers every few seconds
  (when it lists edits in the linked layers, at least every ten seconds) and straight away when you come back to the
  window from RustGIS, when you save, close the project or change the active chunk. The edits made there come back
  within seconds and when the window is activated; the last ones are read before the question about saving.
* **Waiting for RustGIS**: a RustGIS that is minimized, hidden or has a dialog of its own open does not answer. The
  window says *Waiting for RustGIS: it does not answer (minimized, hidden, or a window of its own open); the link tries
  again by itself* and goes on by itself when RustGIS is back. If RustGIS is closed, or its agent control is turned off,
  the link stops and says so; *Open in RustGIS* starts it again.
* **Local chunks are excluded**: RustGIS shows layers only in a coordinate system with an EPSG code. A chunk in a local
  frame (or in a system without a code) is refused with a message that says so: georeference it, or choose its system
  in the GNSS pane.
* **Systems with a datum shift** (Monte Mario, for instance): the link checks at the start that RustGIS places the
  chunk's system where the program does, with a point written, read by RustGIS and exported again. RustGIS converts
  such systems with a sub-millimetre offset (0.46 mm measured on Monte Mario): below 1 mm the link accepts it, and a
  feature that comes back moved by less than that counts as untouched, never as an edit. A system RustGIS places more
  than 1 mm away is refused, because the drawings would move there.
* **Changing the chunk or its system** (*System and heights*) takes the old layers out of RustGIS and links the new
  ones; what was edited in RustGIS and not read yet is read first. Layers that cannot be taken away stay in RustGIS, no
  longer linked, with a message.

QGIS and RustGIS can be linked at the same time: both read and write the same GeoPackage, and the edits of either
come in through it.

## Appending projects

*File > Append projects...* (also in the bar and the right click of the Workspace) works as Metashape's *File >
Append*: other projects go into the open one, each of their chunks a **new chunk**. One window takes several files
at once - projects of this program (`.ppg`), Metashape projects (`.psx`), WebODM archives (`all.zip`) - and a second
choice the folder of a WebODM/ODM task. Of a `.ppg` or `.psx` with more than one chunk you tick the chunks to take.
From the command line: `ppg append progetto.ppg altro.ppg scavo.psx all.zip [--chunks "Chunk 1,Saggio B"]
[--webodm]` (the project is saved at the end; the exit code is 1 when a source failed).

* **`.ppg`**: every chunk comes with a copy of its data folder (depth maps, clouds, model and texture, DEM,
  orthophoto, versions, elevations; one file at a time, a copy-on-write clone on APFS: instant and taking no space),
  and with its photos, sensors, cameras, markers, scale bars, references, coordinate system, transform, drawings and
  settings. The photos stay where they are: they are stored relative to this project when they are on its disk (inside its
  folder or beside it), absolute otherwise. A DEM or an orthophoto of another program the chunk points to stays where it is too.
* **`.psx`** and **WebODM**: what [the Metashape import](#metashape-psx) and [the WebODM import](#webodm-odm) bring,
  in new chunks of the open project. An `all.zip` is extracted inside the folder of its new chunk.

The projects chosen are only read, never written. A chunk keeps its name; when the project already has one with that
name, the name of the file goes before it (`scavo - Chunk 1`). The active chunk stays the same (when it is empty, the
first chunk appended takes its place). A summary says what came from each source - chunks, photos, products,
coordinate system, warnings - and which sources could not be appended and why: one failing does not stop the others.

What else comes with the chunks of a `.ppg`:

* links between chunks appended together follow them: a chunk aligned to another (*Workflow > Combine several chunks >
  Align chunks*) stays
  aligned to its copy, a DEM coregistered on another chunk names the copy, and files of a sibling chunk (the DEM a
  coregistration or a US proxy used) point at the copies. A link to a chunk *not* appended is dropped and said in the
  summary (never a link to a different chunk of this project); a file of a chunk not appended is left where it is,
  read and never changed, and the summary names it;
* the [ties between chunks](gui/ties.md) of the source between chunks appended together come with them, on the new
  chunks (one more step of *Edit > Undo* takes them away with the chunks); a tie whose name is already used gets the
  name of the file after it (`picchetto (scavo)`). A tie to a chunk *not* appended is not copied, and the summary
  names it; the two chunks of a tie must come in the same append (appending A, then B in another one, leaves the
  tie behind both times: make it again, or append both together);
* the GeoPackages of the multispectral zonings, written beside the source project, are copied into the folder of the
  chunk (QGIS edits the copy);
* the sections of the source project (`sezioni/sezioni.json` beside it) join this project's sections, their SVG and
  DXF copied into its `sezioni` folder (a name already used gets the source's name before it); not when the two
  projects are in the same folder (they share the sections already). As every section of the program, they are
  written at once, not with the project; after an undo or a cancellation the list of sections goes back as it
  was, while the copied SVG and DXF files stay in `sezioni/`;
* the site of this project (*PyArchInit*) does not change: the summary says when the source belongs to another site;
* drawings already published to PyArchInit keep their link to the records they wrote.

The **merged orthophotos and DEMs** of the source ([*Tools > Orthophoto > Merged orthophoto and
DEM...*](gui/multi-survey.md#merged-orthophoto-and-dem))
are not copied: they are files of the source project, made from its chunks where they were then. The summary names
those built from a chunk you append; build them again here once the chunks are tied.

**Nothing is aligned**: each chunk keeps its own frame and coordinate system. To bring them together use *Workflow >
Combine several chunks > Align chunks* (markers, photos in common or points) or *Merge chunks*.

While the append runs, the chunks of the project cannot be added, activated, renamed, enabled or disabled. The project
is marked modified, not saved. *Edit > Undo* takes all the chunks appended away in one step (with the sections they
brought) and *Redo* brings them back; their folders follow the project as last saved: closing without saving deletes
them, and after a crash the next opening deletes the copies the saved project does not list (the append writes the
list of the chunks it makes before copying their folders).

## Metashape (`.psx`)

*File > Importa > Progetto Metashape* or `ppg import-metashape progetto.psx nuovo.ppg` (a new project; to add its chunks to the open one, [*File > Append projects...*](#appending-projects)).
The project is read directly (no Metashape needed): sensors with their calibration
(converted to COLMAP `FULL_OPENCV`: `f`, `cx/cy` from the centre, `b1`, `k1..k3`, `p1/p2`
swapped to OpenCV order; `k4`, `p3/p4` and the skew `b2`, which that model has no place for,
are fitted in: see below), aligned cameras, markers with references, accuracies and
projections, scale bars, tie points with colours, the model (`model.zip`), and the DEM/orthomosaic GeoTIFFs exported next
to the project (folders or names containing *dem/dsm* and *orto/ortho*). Without a usable
exported DEM (none, or an empty file left by a failed export, which is reported), the DEM
kept inside the project is used: Metashape stores it as GeoTIFF tiles listed in
`elevation.zip`, which are mosaicked and warped to the CRS of the chunk at Metashape's
resolution (`dem.tif` in the project; Tell Abu adh-Dhuhur: 8 tiles, 10,241 x 10,545 px at
5.9 cm in 30 s, 2 cm from the tie points, median). The chunk is placed
in the CRS of those GeoTIFFs, otherwise in the projected CRS of the project, or in the UTM
zone for geographic projects (similarity fitted through Metashape's geocentric frame). A GeoTIFF
exported in geographic coordinates (degrees, e.g. EPSG:4326) or in the geocentric frame does not give its CRS to the chunk
and is not linked as its DEM or orthomosaic: the import says so, and the DEM kept inside the
project takes its place.

A georeference that cannot be used - cameras that the transform of the chunk puts far from the
surface of the Earth, or a conversion to the CRS that gives no finite coordinates - does not stop
the import: the chunk comes in local coordinates, with a warning that says why. It is in metres
when the scale is known (Metashape's, or the one of the scale bars), otherwise in Metashape's
internal units; the references of the markers are kept, unticked, in metres (the projected CRS of
the project, or the UTM zone of the references, named in the warning), and the exported GeoTIFFs
are not linked. To place the chunk, set that CRS (*Sistema di riferimento*), tick the references
that are right and run *Aggiorna georeferenziazione*.

A COLMAP model is written from the imported poses, so *Nuvola densa*, *Modello*, *DEM* and
*Ortofoto* run here without aligning again (photos must be where the project says).

Details of the import:

* scale bars between markers come with their distance, their accuracy (the bar's, else the
  chunk's *Scale bar accuracy*) and their type: a bar unticked in Metashape's Reference pane is a
  check bar. Metashape already scaled the chunk with them, so the transform is not fitted again:
  the *Riferimenti* pane shows every bar with its error (on four object projects of a season,
  0.5 m bars came back at 0.5000 m). Bars between cameras, or without a distance, are reported
  and left out. Marker accuracies come from the markers or from the chunk's *Marker accuracy*;
* a chunk in local coordinates scaled by scale bars has a transform with the scale alone (no
  rotation, no translation): it is applied (up to 0.5.1 the scale was dropped and such projects
  came in 3-14 times too large);
* cameras and markers inside groups (folders of Metashape's Workspace) are read; empty
  chunks are skipped and the chunk with most aligned cameras becomes the active one;
* tie points are read from every alignment component, each through its own transform;
  points left by components that no longer exist in the project (a stale frame, hundreds
  of metres away) are left out with a warning;
* cameras, tie points and model vertices are converted to the CRS point by point (camera
  rotations follow the local rotation of the conversion), not through one similarity;
* the model (`mesh.ply` in `model.zip`, up to tens of millions of faces) is extracted as a
  stream and a coarse copy made by vertex clustering (`model_preview.ply`, about 600,000
  faces) is what the 3D view shows; the vertex colours and the texture (a single-page
  `texture.tif`, written as `model_texture.jpg`) come with it, and *File > Importa > Modello
  e texture dal progetto Metashape* adds them to projects imported before;
* Metashape 2.x builds the mesh from depth maps, so most projects have no dense cloud: the
  coloured mesh vertices become the dense cloud (at most 8 million points). For a real dense
  cloud run *Nuvola densa* here (it uses Metashape's poses), or build it in Metashape;
* exported DEM/orthomosaic GeoTIFFs are searched next to the project, not inside other
  projects' folders, and linked only if they cover the cameras.

Checked on the drone projects of a survey season (29-3265 photos): Tell Dlamah imported in
6 s (tie points +3 mm and mesh vertices +4 mm from Metashape's DEM, median), a 425-photo
project with a camera group, a 3265-photo project with a deleted component (+13 mm). Not
read: Metashape's own orthomosaic storage (image blocks and seamlines: export it as
GeoTIFF), dense clouds in Metashape's octree format, masks.

**Calibrations with `k4`, `p3/p4` or the skew `b2`.** COLMAP's `FULL_OPENCV` has no such
terms. When a calibration sets them, the import fits the model's rational radial part
(`k1..k3` over `k4..k6`), its tangential terms and one scale of the focal length to
Metashape's own projection on a grid over the whole photo, corners included (`cx/cy` and the
ratio of `b1` stay exact), favouring the smallest worst error; a calibration without those
terms is mapped as before, untouched. The fitted lens is also held growing, with a positive
denominator, out to 1.3 times the corner radius, so that a point just outside a photo's
footprint cannot project back inside it (the in-view tests of markers and texturing stay
reliable). The worst and RMS residuals against Metashape's projection are reported after the
import and kept in the chunk (`meta["import"]["calibrations"]`, with Metashape's original
terms). Within 0.5 px (Metashape's own tie points sit at
0.3-1 px) the message is information: a `k4` of a few hundredths, `p3/p4` and a skew under a
pixel are absorbed to 0.2 px. Beyond it the message says that the projection is not
reproduced and by how many pixels: a `k4` of the order of 1 (a 48 MP drone lens calibrated
with every term ticked) leaves 1-6 px at the corners, a skew of 25 px about 14 px. Then run
*Ottimizza camere* here, which re-estimates the calibration on the tie points, or
recalibrate in Metashape without those terms (*Optimize Cameras* with `k4` and `b2`
unticked) and export again. Earlier versions dropped `k4` and `b2` with a bare warning: on
such a lens the projection was off by thousands of pixels at the corners and by tens
mid-frame (markers 10-45 px), and the borders of the photos could not even be unprojected.

## WebODM / ODM

*File > Importa > Progetto WebODM* or `ppg import-webodm all.zip nuovo.ppg` (or the task
folder; to add it as a chunk of the open project, [*File > Append projects...*](#appending-projects)). Orthophoto, DSM (or DTM), georeferenced point cloud (`.laz`/`.las`/`.ply`) and the
textured mesh (`odm_textured_model_geo.obj`, relative to the offset in `coords.txt`) become
the products of a chunk in the CRS of the rasters.

The cameras come with their calibration and pose (`cameras.json` and
`odm_report/shots.geojson`, both in `all.zip`), and the GCPs ODM used become markers
(`odm_georeferencing/ground_control_points.geojson`, or `gcp_list_utm.txt`), with their
surveyed coordinates and where they were measured in the photos. They are triangulated at
once: the *Riferimenti* pane shows their errors (the same ODM computed; its own figure is in
the import report), and scale bars can be drawn between them to check the scale. ODM has no
scale bars of its own: the scale of a task comes from the GPS of the photos or from its GCPs.
With the photos (the task folder has them, `all.zip` does not) the dense cloud, model and
texture can be built again here from ODM's poses. OpenSfM camera models: `perspective`,
`brown`, `radial`, `simple_radial`; fisheye and spherical cameras are left out. Poses of a
task that is not georeferenced are not imported.

## Back to Metashape and WebODM

A project can also go on in the other two programs. *File > Export > Export for Metashape...* and *Export for
WebODM...* (or `ppg export-metashape progetto.ppg cartella` and `ppg export-webodm progetto.ppg cartella`) write a
folder with public, documented formats only, and a `README.txt` with the steps to follow there.

**For WebODM / ODM** (`ppg export-webodm PROJECT OUT [--chunk] [--copy-photos | --link-photos]`):

| File | What it holds |
| --- | --- |
| `images/` or `images.txt` | the photos, copied or linked (`--copy-photos`, `--link-photos`), or by default only their list |
| `gcp_list.txt` | ODM's ground control file: the CRS on the first line, then every measurement of a marker with reference coordinates (`geo_x geo_y geo_z im_x im_y image_name gcp_name`); ODM's pixels start at (0, 0) at the centre of the first pixel, this program's at (0.5, 0.5): the shift is applied |
| `check_points.txt` | the check points in the same format (ODM has none: keep them to verify its result) |
| `geo.txt` | the position of every aligned photo in the CRS of the chunk, with its accuracy (ODM option `--geo`); the angles are written `nan`, which ODM reads as "no angles": its yaw, pitch and roll are those of a drone body, with no exact conversion from a camera rotation |
| `cameras.json` | the calibrations as OpenSfM cameras (`brown`, or `fisheye_opencv` for fisheye lenses), for ODM's `--cameras` |

ODM applies a calibration of `cameras.json` to the photos whose camera id - made from their EXIF: make, model, size,
lens model and focal length, as ODM makes it - is its key (with a single camera the key `all` is written too, which ODM applies to every photo); the README lists the options (`--cameras cameras.json`, `--camera-lens`,
`--geo geo.txt`, `--use-fixed-camera-params`). Without a coordinate system (a local frame) `gcp_list.txt` and
`geo.txt` are left out, with a warning.

**For Metashape** (`ppg export-metashape PROJECT OUT [--chunk] [--products/--no-products] [--max-points N]`):

| File | What it holds |
| --- | --- |
| `cameras.out`, `list.txt` | the aligned cameras and the tie points with their observations in the Bundler v0.3 format, for *File > Import > Import Cameras*; in a local frame, the CRS minus a round offset (`transform.txt`) |
| `calibration_<sensor>.xml` | the calibration of every sensor for *Tools > Camera Calibration > Load* (`f`, `cx`, `cy` from the centre, `b1`, `k1`-`k3`, `p1`, `p2`; fisheye lenses as `fisheye`) |
| `reference_cameras.csv`, `reference_markers.csv`, `crs.txt` | the reference for *Import Reference*: camera positions and angles, markers with their accuracy (`Enabled` 0 for check points), the coordinate system |
| `marker_projections.csv` | where every marker was measured in the photos |
| `dense_cloud.laz`, `model.obj`, `dem.tif`, `orthomosaic.tif` | the products the chunk has, in its CRS (`--no-products` leaves them out) |
| `import_to_metashape.py`, `import_to_metashape.json` | a script that does the steps in Metashape Professional and saves a `.psx` (since 2.4.0, see below) |

Exporting again into the same folder loses nothing of yours:

- the new files are written first, each under a temporary name and then put in its place, so an export that stops half
  way leaves the earlier files whole;
- only then are the files of the previous export of the same kind that are no longer needed removed, and only if they
  are unchanged: their size and time are in `.ppg_export_webodm.json` or `.ppg_export_metashape.json`. One you changed
  stays, with a warning;
- a file of yours (or a changed one, or a link) under a name the export needs is moved aside beside it
  (`dem_old1.tif`), with a warning;
- a photo whose name in `images/` belongs to a different file is left out of `gcp_list.txt`, `check_points.txt` and
  `geo.txt`, with a warning, and that file stays: its measurements never go to the wrong picture;
- the exported copy of a photo that cannot be found now (a disk not connected) is kept, with a warning;
- the files the project itself reads - photos, also through the links of an earlier export, and products - are never
  removed, moved or replaced.

In Metashape: add the photos of `list.txt`, import the cameras (Bundler), load the calibrations, import the
reference, place the markers, *Update Transform* and *Optimize Cameras*, then import the products.

**The project made by Metashape Professional** (since 2.4.0). The Professional edition runs Python scripts, and the
folder holds one that does those steps with Metashape's public Python API: `import_to_metashape.py`. Run it from
*Tools > Run Script* in Metashape, or from a terminal:

```bash
/Applications/MetashapePro.app/Contents/MacOS/MetashapePro -r import_to_metashape.py   # macOS
"C:\Program Files\Agisoft\Metashape Pro\metashape.exe" -r import_to_metashape.py      # Windows
metashape-pro/metashape.sh -r import_to_metashape.py                                   # Linux
```

It adds the photos (their paths, relative to the folder, are in `import_to_metashape.json`), imports the cameras and
tie points, gives every sensor its calibration (fixed), sets the coordinate system, the camera reference, the markers
(check points disabled) and their measurements in the photos (pinned), runs *Update Transform*, imports the products
and saves `<chunk>.psx` beside the files. A project already there is never overwritten: the first free
`<chunk>_2.psx`, `_3`... is used. Options after the script: `--save NAME`, `--optimize` (*Optimize Cameras*, off by
default), `--free-calibration` (calibrations not fixed), `--no-products`. What it did - counts, warnings, the path of the
project - is in `import_to_metashape_result.json` and `import_to_metashape.log`; a photo that cannot be found stops it
with its name. A run that fails, or that the program stops, removes the project it had begun: there is never a half
project, and the next run takes the name again. From *Tools > Run Script* an error is reported and Metashape stays
open; only the program's own launch ends Metashape with an error code (`--exit-code`).

When Metashape Professional is on this computer the program runs the script itself: in the dialog of *Export for
Metashape...* tick **Create the project in Metashape Pro (.psx)** (unticked at the start; if wanted also **Open the
project at the end** and **Optimize the cameras in Metashape**). The field **Metashape Pro** shows the program found;
*Sfoglia* chooses another one (an install elsewhere), which is remembered. The options are greyed out, with the reason
in their tooltip, while the field holds no Metashape Professional. From the command line: `ppg export-metashape PROJECT
OUT --psx [--open] [--optimize] [--metashape PATH] [--timeout MINUTES]` (`--open` and `--optimize` need `--psx`). A
run that goes on longer than the timeout (4 hours by default; `--timeout 0` no limit) is taken as stuck - Metashape
waiting on a dialog - and stopped. The program looks for Metashape in the path given (`--metashape`, the field), then
in the environment variable `PPG_METASHAPE` (the program or the `.app`) - a path given that holds no Metashape is an
error, never replaced by another install - then where its installers put it (`/Applications/MetashapePro.app`,
`C:\Program Files\Agisoft\Metashape Pro\metashape.exe`, `metashape-pro/metashape.sh` in `/opt`, `/usr/local` or the
home folder). The Standard edition has no Python: with it the steps are done by hand, as above.

Pixels: Metashape, like this program, puts the centre of the first pixel at (0.5, 0.5), so the measurements of
`marker_projections.csv` go in as they are. On the demo trench (Metashape Professional 2.1.3) the camera centres of the
saved project are within 1 mm of the chunk's and the photos project the markers within 0.04 px of where this program
projects them.

Limits: tested with Metashape Professional 2.1 on macOS; the calls of Metashape 1.8 (`importPoints`, `importDem`,
`importOrthomosaic`) and the launch on Windows and Linux are written from Metashape's documentation and not tried on a
real install. A compound coordinate system with heights above a geoid (`EPSG:32633+3855`) is given to Metashape as its
horizontal system (`EPSG::32633`, with a warning): the heights go in as they are, and Metashape takes them as
ellipsoidal, so GNSS references added later in Metashape would differ from them by the geoid undulation (tens of
metres). Photos with the same file name (named `<n>_<name>` by the export) are labelled so in Metashape; matching them
to `cameras.out` is not verified on a real install.

What the formats cannot carry: Bundler has one focal length and two radial terms per camera, with the principal
point at the centre (the rest is in the calibration XML); neither Bundler nor the CSV carry where the markers were
measured in the photos (hence `marker_projections.csv`, to place them again); OpenSfM and Metashape have no rational
terms (`k4`-`k6` of FULL_OPENCV: a warning names the sensors); `FOV` and thin-prism lenses keep only focal length and
principal point; scale bars, masks, regions and the drawings stay in this program.

## Photo3D

Two ways:

* **as a Photo3D engine** — the Photo3D server runs engines as subprocesses with
  `PHOTO3D_SESSION_DIR` and `PHOTO3D_PRESET`; `ppg photo3d-job` follows that contract:
  `PROGRESS <stage> <pct>` lines, products in `<session>/metashape/` (`model.obj`,
  `pointcloud.ply`, `dem.tif`, `orthophoto.tif`, plus `ppg_project.ppg`) and
  `metashape/result.json`. It reads `gcp_list.txt` (ODM format, raw pixels), `target_list.json`
  (coded targets with surveyed coordinates: ArUco/AprilTag are recognised, Metashape's
  circular 12-bit ones are not) and `scale.json` (two taps and a length in mm: the taps are
  intersected with a local plane fitted to the dense cloud; 0.5 mm median error on 50-180 mm
  distances in the turntable test). Presets: preview / medium / high.
* **as an import** — *File > Importa > Sessione Photo3D* or `ppg import-photo3d <session>`:
  a `.ppg` with photos, targets and GCPs, to process in the interface.

To add the engine to Photo3D (repository `photo3d`, server in `mac/photo3d_server/`):
`config.py` (`ENGINE_NAMES` += `"ppg"`), `queue.py` (`build_command()`: run
`ppg photo3d-job` with the session environment), `engines/registry.py` (availability:
`ppg` on PATH or the packaged app), `api.py` (`health()` → `ppgAvailable`), and the engine
choice in the iOS (`NewSessionSheet.swift`) and Android (`MainActivity.kt`) apps. The
existing endpoints already serve the products from `metashape/` by their fixed names.

## Segment Anything 2.1 in the packaged application

PyTorch is not inside the application. The first time a SAM tool is used, the interface
offers to install it (*Strumenti > Disegno > Segment Anything (SAM) > Installa*): `uv` (from PATH or
downloaded from its official GitHub release) creates a Python 3.12 environment in
`~/Library/Application Support/pyarchinit-photogrammetry/sam-env` (macOS),
`%LOCALAPPDATA%\pyarchinit-photogrammetry\sam-env` (Windows) or `~/.local/share/...` (Linux),
and installs PyTorch and `sam2` (1-2 GB). SAM then runs in a worker process of that
environment (`ai/sam_worker.py`), on the Apple GPU (MPS), CUDA or CPU; the model weights are
downloaded from Hugging Face on first use. A pip installation with the `[sam]` extra keeps
running SAM in process.
