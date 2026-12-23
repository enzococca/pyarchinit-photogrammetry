# Blender and EMtools

The *Blender and EMtools* plugin takes the 3D proxies of the stratigraphic units, the
photogrammetric survey and the aligned cameras with their photos into [Blender](https://www.blender.org)
and into the Extended Matrix of [EMtools](https://github.com/zalmoxes-laran/EM-blender-tools), the
Blender add-on of the Extended Matrix (E. Demetrescu, CNR-ISPC), and keeps them up to date while the
work goes on - as the QGIS link keeps the drawings up to date in QGIS. What is modelled in Blender
comes back into the program as the proxy of its unit, with its volume. The matrix stays where it is
written: the em.json of the site, exported by PyArchInit, written by EMStudio and EMtools, or built by the
plugin itself from the US forms of the PyArchInit database connected. The plugin reads it, gives every proxy the name of its unit in the matrix - the name EMtools pairs a proxy
with - and writes the files where an EM project keeps them.

**Video** - *Unit proxies in Blender with EMtools* (0:57)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-blender-em.jpg" src="https://ppg-video.pyarchinit.com/pl-blender-em.mp4" width="100%"></video>

This page describes version 0.6.1 of the plugin, which needs pyarchinit-photogrammetry 2.4.0 or later, also for the
[reconstructions on request](#reconstructions).
Its README and source code are in the
[plugin repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/blender-em).

<figure markdown="span">
  ![The EM project in Blender: survey, proxies by epoch, cameras, a virtual unit modelled in Blender](../img/plugins/blender-em/em-project.jpg)
  <figcaption>The EM project written by the plugin, in Blender. (a) The survey of the trench with the
  proxies of the units and the 28 aligned cameras. (b) The proxies coloured by the epoch of their unit
  in the em.json: the fill dug away (US 2, seen through), the wall (USM 3), the two layers under the
  floor (US 4, US 5). (c) The elevation of the wall as it stood (USVs 101, a virtual unit), modelled in
  Blender on the stub of the wall, sent to the program and taken back as the proxy of its unit, with its
  volume. The volumes are those the program computed. A synthetic excavation, rendered in Blender 5.2
  (Cycles).</figcaption>
</figure>

!!! note "The example on this page"
    The figures come from the **synthetic** excavation of the program's tests: a textured surface with
    targets, a trench 0.35 m deep with the stub of a wall in it, 28 photos rendered with a radial
    distortion and aligned, and an em.json written as PyArchInit writes it, with invented units and
    epochs. They show what the plugin does and say nothing of a real site. The scenes were imported
    into Blender by the live script of the plugin; the figures were made with the Italian interface.

!!! note "Extended Matrix, EMtools, em.json"
    The [Extended Matrix](https://www.extendedmatrix.org) is the graph of the stratigraphy - units,
    relations, epochs, sources and reconstructions - of a site. Its working file is the **em.json**
    (from s3dgraphy 1.6): one file holding one or more graphs, read by EMStudio, EMtools 1.6 and
    Heriverse. GraphML (yEd) remains the way in for the matrices drawn by hand. In Blender a *proxy*
    is the solid of a unit, an object named as its node: EMtools colours it by epoch, shows and hides
    it with the matrix, and exports it for the web.

## In short

1. Build the proxies of the units: *Tools > Archaeology > 3D proxies of the units...* (the units drawn, or those of a
   PyArchInit site, between the DEM and a base).
2. In PyArchInit (QGIS), export the matrix of the site: *Extended Matrix → Esporta progetto EM per
   EMStudio…* writes `<site>.em.json` into the `EM` folder of an EM project, the tree the plugin
   writes into (*Extended Matrix → Esporta sito in em.json…* writes the file alone). Or, with the
   PyArchInit database connected in the program, skip QGIS: *Build em.json from PyArchInit...* writes
   `<site>.ppg.em.json` from the US forms and links it to the chunk ([below](#build)).
3. In the program, *Plugins > Blender and EMtools > Link the em.json of the site...*: the pane lists the
   units of the matrix and the proxy paired with each.
4. *Open in Blender (kept up to date)*: the proxies go into `EM/proxies`, the survey into `RB`, and
   Blender opens with them; with EMtools 1.6 the em.json is loaded and the proxies are paired with the
   units. Tick *Cameras and photos* first to have the aligned cameras too, each with its photo.
5. Go on working in the program - build a proxy again, take another one away, build the model again:
   Blender follows within a second or two.
6. In Blender, start the sync of EMtools (*Sync*) and tick *Sync with EMtools* in the pane: a proxy
   picked in Blender selects its unit in the pane, a unit picked in the pane selects and frames its
   proxy in Blender.
7. Model in Blender what the program cannot build from the DEMs - a reconstruction, a unit that is no
   longer there - and send it back with *Invia al programma* (the *PPG* panel in Blender): it comes into
   the chunk as the proxy of its unit, with its volume, area and elevations.
8. Or ask the assistant to build the reconstruction: it proposes it as a virtual unit, and you accept it or not
   ([Reconstructions on request](#reconstructions)).

## What it does

| Step | What it gives | Useful for |
|---|---|---|
| Build em.json from PyArchInit | `<site>.ppg.em.json` from the US forms of the database connected: units, epochs, relations; linked to the chunk | a matrix for Blender, EMtools and the web site without exporting from QGIS |
| Link the em.json | the units of the matrix with their epoch, and the proxy of the chunk paired with each; the proxies the matrix lacks, and the ambiguous ones, said | checking that every proxy has its unit before going into Blender |
| Export into the EM project | `EM/proxies/<unit>.glb` per proxy, named as its node; `RB/<chunk>/<chunk>.glb` the survey with its colours or texture; `ppg_scene.json` | EMtools, Heriverse, any glTF viewer; an EM project that holds its geometry outside Blender |
| Open in Blender | Blender on the EM project with the live script of the plugin; the em.json loaded into EMtools 1.6 | modelling the reconstruction (the virtual units) on the real proxies and on the survey; renders; the EM workflow |
| Cameras and photos | the aligned cameras as Blender cameras, each with its photo undistorted behind it | modelling where the photos show it; checking a proxy against the photo; renders from the point of view of a photo |
| Live update | every proxy built again, every model changed written again, and reloaded by Blender | working in both programs at once without exporting by hand |
| Sync with EMtools | the selection shared with EMtools 1.6 | reading the form of a unit picked in 3D; finding in 3D the unit of the matrix |
| Proxy in Blender | EMtools makes the proxy of a unit without one, a box bound to its node, where the unit is drawn | starting the model of a unit that has no proxy in the program |
| Import from Blender | the objects sent from Blender, into the chunk as the proxies of their units, with volume, area and elevations | the measures of what was modelled in Blender, in the program's tables, sections and in PyArchInit |
| Reconstructions on request | what you ask the assistant, built in Blender on the remains and proposed as a virtual unit; accepted, a unit of the matrix and a proxy of the chunk | a first hypothesis to look at and retouch; its volume; the phases of a building |

What stays elsewhere: the matrix is edited in EMStudio, in EMtools or in PyArchInit's forms (the virtual units accepted go into a file
of their own); the reconstructions are modelled in Blender, by you or by the assistant; the proxies of the units dug are built by the program
(*Tools > Archaeology > 3D proxies of the units...*), as solids between two surfaces with their volume.

## What you need first { #before }

* **The plugin**, installed from the program: see [Plugin guides](guides.md#install).
* **Proxies of the units in the chunk**, made with *Tools > Archaeology > 3D proxies of the units...* (see
  [US proxies](../gui/archaeology.md#us-proxies)), and/or **a model**. Without either there is nothing to send.
* **The em.json of the site** - recommended. PyArchInit writes it (*Extended Matrix → Esporta sito in em.json…*, s3dgraphy 1.6),
  as EMStudio and EMtools 1.6 do; the plugin builds it from the PyArchInit database connected
  ([Build em.json from PyArchInit](#build)). Without it the proxies keep the program's names (`US12`, `USM3`) and
  EMtools pairs them only if its matrix uses those names.
* **Blender** 4.2 or later (tested with 5.2), found where it is installed, or chosen with *Choose the
  Blender program...* (or the variable `PPG_BLENDER`).
* **EMtools** in Blender - optional. With **1.6** the em.json is loaded by itself and the live sync
  works; with **1.5** (GraphML only) the files, the cameras, the live script and the way back work the
  same, and the matrix is loaded in EMtools by hand.
* **A PyArchInit database connected** in the program - optional: it gives each proxy the `node_uuid`
  of its US form, the id PyArchInit gives the unit in the em.json, so the pairing does not depend on
  names.
* **For the reconstructions on request**, the [assistant](../gui/assistant.md) set up with a model, and *rust-blender-mcp*, which the
  pane installs ([Install](#recon-install)).
* **For the cameras**, the aligned cameras of the chunk with their photos where the project says they
  are.

## The data { #data }

### The em.json { #emjson }

The plugin reads the em.json; it writes only its own, `<site>.ppg.em.json`, when you build it from
PyArchInit ([below](#build)), never PyArchInit's or EMtools' file. Of the file it uses:

* the **units** (the stratigraphic nodes: US, USVs, USVn, SF, VSF, USD, TSU, series...): their id,
  their name - PyArchInit writes `area.typeNUMBER`, `1.US12` - and the US, area and type of the form
  PyArchInit keeps with them;
* their **epoch** (the first one), whose colour becomes the colour of the proxy;
* the **shift** of the project (its georeferencing node), when it has one;
* the **relations** between the units (since 0.3.0).

A file with several graphs - PyArchInit writes one per *saggio* when asked - is read whole; the
shelf of assets and the documentation corpus are left out. A file in the shape before the container
(one graph) is read as well.

### Build em.json from PyArchInit { #build }

With the PyArchInit database connected in the program (the *PyArchInit* pane), *Build em.json from
PyArchInit...* - in the menu of the plugin, in the pane and on the *EM project (Blender)* item of the
workspace - builds the em.json from the US forms, so the units reach Blender,
EMtools and the web site without exporting from QGIS. It takes the site of the project (else the site of the
proxies, the one shown in the PyArchInit pane, or the one picked), asks where to write **`<site>.ppg.em.json`**
(beside the project by default, beside the em.json already linked, in `EM/` when an EM project folder is chosen;
never the name of PyArchInit's or EMtools' file) and links it to the chunk. It writes the part of PyArchInit's
own *Esporta sito in em.json* that the plugin reads and EMtools shows:

* a **unit** per US form, with the `node_uuid` of the form as its id and `<area>.<type><number>` as its name
  (`1.USM2`), its description, US, area, type and periods;
* an **epoch** per period and phase of `periodizzazione_table` (and those the forms name), with its dates and a
  colour; each unit in its first epoch, surviving in the later ones up to its last period;
* the **relations** of the forms as edges:

    | In the form | Edge |
    |---|---|
    | *Copre* / *Coperto da* | `overlies` |
    | *Taglia* / *Tagliato da* | `cuts` |
    | *Riempie* / *Riempito da* | `fills` |
    | *Si appoggia a* / *Gli si appoggia* | `abuts` |
    | `>` / `<` | `is_after` |
    | *Uguale a* | `equals` |
    | *Si lega a* | `bonded_to` |

    A relation declared in both forms (*Copre 2* in US 1, *Coperto da 1* in US 2) is written once.

**What is listed, not guessed.** At the end a list says what could not become an edge (a unit of another site or
of an area left out, a unit with no form, a word the table does not know), the choices between two forms with the
same number (US 2 and USM 2 of one area: PyArchInit's own rule, the type written in the relation, else the first
form), forms written twice, a `node_uuid` shared by two forms and the cycles of the time order. Those edges are
written as declared: the matrix is corrected in PyArchInit. A file already there is **never written over without
asking** (on the command line, `--force`).

### Pairing the proxies with the units { #pairing }

Each proxy of the chunk is paired with one unit, in this order:

1. by the **`node_uuid` of its US form**, when a PyArchInit database is connected: the id of the unit
   in PyArchInit's em.json;
2. by the **form**: the same US number and type (`USM` is not `US`), and the same area when both have
   one;
3. by the **name**: `US12`, `1.US12`, or a node name ending in `.US12`.

A unit goes to one proxy only. Two possible units for a proxy are not a guess: the pane lists the
candidates, and the proxy keeps the program's name until the area of the proxy or of the forms says
which one. Proxies without a unit are written with the program's name and marked *not in the matrix*.

### The EM project { #project }

```
<project>/EM/<site>.em.json         the matrix (PyArchInit's, EMStudio's)
<project>/EM/proxies/<unit>.glb     a proxy per unit, named as its node
<project>/RB/<chunk>/<chunk>.glb    the survey (reality-based)
<project>/RB/<chunk>/foto/          the photos undistorted for the cameras in Blender
<project>/ppg_scene.json            the manifest the live script follows
<project>/ppg_inbox/                what Blender sends back, until the program takes it
```

This is the standard tree of an EM project (s3dgraphy, EMtools 1.6). When the em.json sits in the
`EM` folder of a project, the files go into that project; an em.json elsewhere has them beside it
(`proxies/`, `RB/`), as EMtools does. Without an em.json the plugin asks for the folder of the project
once and keeps it with the chunk.

**Coordinates.** glTF has Y up; Blender turns it Z up on import. The coordinates are **shifted by whole
metres**, because a float32 keeps a quarter of a metre at four thousand kilometres: by the shift of the
em.json when it has one, else by the lowest corner of what is written, rounded down (for example
`300000, 4500000, 99`). Once chosen, the shift stays for the project, so an update never moves what
Blender shows; the scene keeps it (`ppg_shift`, and the `BL_x_shift`... that EMtools reads, when they
are not set yet). What comes back from Blender is shifted back into the coordinates of the chunk.

**Files of other programs.** A file is written again only when what it comes from changed (the proxy,
the model, the shift, the name, the colour of the epoch), and **never over a file another program
wrote or changed** in the same place: EMtools writes the proxies modelled in Blender into
`EM/proxies` too. Such a file is left as it is and the report says so. A proxy taken out of the chunk
has its file removed only when it is still the one written by the plugin.

## Step by step in the program { #program }

The *Blender and EMtools* pane (*Plugins > Blender and EMtools > Blender and EMtools pane*, on the
right) shows the em.json linked, the EM project, Blender and the state of the sync, the buttons, the
three switches (*Live update*, *Sync with EMtools*, *Cameras and photos*) and the table of the units:
unit, type, epoch, proxy (its volume). The *EM project (Blender)* item under the chunk in the
workspace opens the pane and has the same actions in its menu.

<figure markdown="span">
  ![The Blender and EMtools pane with the sync on and a unit picked in Blender](../img/plugins/blender-em/pane.png)
  <figcaption>The pane with the em.json of the site linked (5 units, 3 epochs), the live update, the sync
  and the cameras on. The wall, picked in Blender, is selected in the table; under it, its description in
  the matrix and the measures of its proxy. USVs 101 has the proxy modelled in Blender. Here the sync
  talks to a test host that speaks the wire of EMtools 1.6.</figcaption>
</figure>

### 1. Link the em.json { #link }

*Link em.json...*: the `.em.json` of the site; or *Build em.json from PyArchInit...*, which writes
`<site>.ppg.em.json` from the database connected and links it ([Build em.json from PyArchInit](#build)). The pane lists the units of the matrix with the proxy
paired with each, then the proxies the matrix does not have; a message names those. The link is kept
with the chunk (also relative to the project, so a project moved with its EM project finds it again),
and the em.json is read again whenever it changes - exported again from PyArchInit, saved by EMStudio.

### 2. Export into the EM project { #export }

*Export into the EM project* writes the proxies and the survey and reports what it wrote, what was
unchanged, what it left alone (files of another program), the proxies not in the matrix, the photos
undistorted and the shift. The survey is the active model of the chunk, with its texture when it has
one.

### 3. Open in Blender { #blender }

*Open in Blender (kept up to date)* exports, then starts Blender on the project: the newest `.blend`
in the folder of the project when there is one, else a new scene (save it there, and it opens next
time). In Blender:

* the proxies are in the collection **PPG Proxy**, the survey in **PPG Rilievo**, the cameras in **PPG
  Camere**; each object keeps the unit, area, type, epoch, node id and volume as custom properties
  (*Object properties > Custom properties*);
* the **PPG** tab of the sidebar of the 3D view (key N) shows the project, the revision of the
  manifest, *Dal vivo: sì/no* (live: yes/no), the reload button, *Invia al programma* (send to the
  program), *Carica l'em.json in EMtools* (load the em.json into EMtools), and the objects changed in
  Blender;
* with EMtools 1.6, on a new scene, the em.json is loaded into EMtools by itself; the proxies are
  paired with the units by name.

**What you change in Blender is never overwritten.** An object whose vertices are no longer those the
plugin imported - a proxy modelled by hand - is *detached*: the program's new version does not replace
it, and the panel lists it. A material given by EMtools (the colour of the epoch) stays when the mesh
of a proxy is replaced.

### 4. Live update { #live }

*Live update* (also turned on by *Open in Blender*): every two seconds the program looks at the
proxies, the model and the em.json of the active chunk; when something changed it writes the EM
project again in the background - without a progress window, and not while a processing step runs -
and Blender, which reads the manifest every second, reloads what changed. A proxy built again replaces
the mesh of its object, a proxy taken away disappears, the survey of a model built again replaces the
old one. What Blender sent back is taken into the chunk at the same time (see [below](#take)).

### 5. Sync with EMtools { #sync }

EMtools 1.6 *hosts* the live sync of the Extended Matrix, the one EMStudio uses: in Blender, start it
from the panel of EMtools (*Sync*). Then tick **Sync with EMtools** in the pane. The program connects
to Blender (`127.0.0.1`, port 8788; another port with the setting `port` of the plugin), says which
matrix it has open - EMtools warns when the two are not on the same study - and asks for EMtools'
graph: without an em.json linked, the pane and the names of the proxies follow that graph.

* **A proxy picked in Blender** selects its unit in the table of the pane, with its type, epoch and the
  measures of its proxy (volume, area, elevations) under the table.
* **A unit picked in the pane** selects and frames its proxy in Blender. EMtools must accept the
  selection (its default: *Accept: everything* or *selection*).

The program sends the selection and, when asked with *Proxy in Blender* (below), EMtools' command to
make a proxy; it never sends edits of the graph, which are EMtools' and EMStudio's. When Blender
closes and opens again, the program connects again by itself.

### 6. Cameras and photos { #cameras }

With **Cameras and photos** ticked, the next export (and *Open in Blender*) also writes the aligned
cameras of the chunk:

* each **photo undistorted** with the calibration of its sensor - every camera model of the program,
  the fisheye ones too - and made smaller, 2048 pixels on the long side, into `RB/<chunk>/foto/`;
  Blender's camera has no lens distortion, so the photo must lose it first;
* each **camera** in Blender, in the collection *PPG Camere*: its pose in the coordinates of the
  project, its focal length and principal point on the frame of the photo, and the undistorted photo
  as its background image. The size of the render is set to the frame of the photos, once (a size set
  by hand afterwards is kept).

Look through a camera in Blender (select it, *View > Cameras > Set Active Object as Camera*, Ctrl
Numpad 0): the survey and the proxies lie on the photo, and a reconstruction can be modelled where the
photo shows it. A photo is written again only when the photo, its calibration or the size change;
unticking the switch takes the cameras and their photos away at the next export. Photos the project
cannot find are named in the report, and their cameras left out.

<figure markdown="span">
  ![A photo as taken, then the proxies through its camera in Blender, on the undistorted photo](../img/plugins/blender-em/camera-photo.jpg)
  <figcaption>(a) A photo of the trench as it was taken, with the distortion of its lens. (b) The same
  photo undistorted by the plugin, behind its camera in Blender: the proxies seen through the camera lie
  where the photo shows the units - the fill dug away (pink) on the empty trench, the wall on its stub.
  (c) Another camera, a nearly vertical photo. The survey hides what lies under the ground, as in the
  photo. Synthetic photos, rendered in Blender 5.2.</figcaption>
</figure>

### 7. From Blender back into the program { #take }

What is modelled in Blender comes back into the chunk as the proxy of its unit:

1. In Blender, model the solid of the unit - a reconstruction, a virtual unit (USVs, USVn), a unit
   dug away and never surveyed - and give the object the name of its unit (`1.USVs101`, `USVs101`), or
   start from an object with its node (a proxy of the program, or one EMtools made, below).
2. Select it and click **Invia al programma** (send to the program) in the *PPG* panel; without a
   selection, the objects changed in Blender are sent. Each goes into `ppg_inbox` beside the manifest,
   as glTF, with the id of its node.
3. In the program, **Import from Blender** (the pane, or *Plugins > Blender and EMtools > Import the
   proxies from Blender*); with *Live update* on, this happens by itself within two seconds.

Each object becomes a proxy of the chunk, as *Tools > Archaeology > 3D proxies of the units...* makes them: a PLY in
the coordinates of the chunk, beside the others, with

* the **unit**: by the id of its node, else by its name (also with the code of the graph EMtools puts
  before it, `SCAVO.1.US12`);
* the **volume**, when the solid is closed: small holes are closed first; an open mesh - a surface, a
  sheet - has no volume, and the report says so;
* the **area in plan** and the **elevations** of its top and of its bottom (the faces looking up and
  down).

A proxy of the chunk with the same name is replaced: the proxy built from the DEMs gives way to the
one modelled. The proxies pane of the window, the table of this pane and the EM project follow; the
object stays in Blender, now as the program's proxy. A proxy already published in PyArchInit is named
in the report, *to publish again in PyArchInit*: its geometry changed.

### 8. Proxy in Blender { #emtools-proxy }

For a unit of the matrix the program has no proxy of, EMtools can start one. With the sync on, pick the
units in the table and click **Proxy in Blender**: the program sends EMtools its command
`create_proxy_for_unit`, and EMtools makes, for each, a box bound to the node of the unit. When the
unit is drawn in the chunk, the box is as large as the unit drawn, in its middle, with its top on the
DEM; else EMtools puts it at the 3D cursor. Model it, then send it back with *Invia al programma*.

The button is active while the sync is connected, unless EMtools says it refuses commands: in Blender,
tick **Accept commands from EMStudio** in the sync panel of EMtools (it is off by default). A unit that already has a proxy in
Blender is said, and left alone.

## Reconstructions on request { #reconstructions }

The assistant of the program can build in Blender, on request, the part of a structure that is lost: it reads the matrix and
measures the remains, builds the hypothesis beside them and proposes it as a **virtual unit** of the Extended Matrix. You decide:
only what you accept enters the matrix and the chunk. It needs pyarchinit-photogrammetry 2.4.0 or later, Blender 4.2 or later, an
em.json linked to the chunk, and *rust-blender-mcp*, a free program that links the assistant to Blender. The rest of the plugin
works without it.

### Install { #recon-install }

In the pane, under *Reconstructions*, **Install rust-blender-mcp...** says what it is about to do and asks before doing it:

* it downloads version 0.5.7 of [rust-blender-mcp](https://github.com/EL4CTEO/rust-blender-mcp) (6-7 MB, Apache-2.0 licence)
  from its GitHub release, checks its SHA-256 and keeps it in the data folder of the plugin, `bin/rust-blender-mcp-0.5.7`;
* it installs and enables the extension **Blender MCP (Rust)** in your Blender, which from then on starts with Blender. The
  installer of rust-blender-mcp also keeps a copy of itself in its own folder of your account.

Blender must be closed. *Check the installation* shows what rust-blender-mcp finds. To remove it: in Blender, *Edit > Preferences >
Extensions*, remove *Blender MCP (Rust)*; then delete the folder of the plugin above. **Windows on ARM**: rust-blender-mcp has no
build for it; the reconstructions made on another computer can be reviewed and accepted there too, but not built.

### How to ask { #recon-ask }

1. *Open in Blender*: the assistant builds only in the Blender opened from the program. One left open by an earlier session is not
   recognised: save and close it first.
2. Select a unit in Blender, if you like, and ask in the *Assistant* pane. Say the height, the shape and the epoch when you know them:
    * "Raise the wall USM 12 up to 2.40 m above its base, with the plan it has. It is of the Roman age."
    * "Close the opening between USM 4 and USM 5 with a round arch 30 cm thick, springing from their tops."
    * "Complete the circular structure of which USM 8 is left: same centre, thickness and height."
    * "Reconstruct the ancient walking surface in the area of US 20: the ground of the survey 30 cm lower."
    * "Reconstruct the tower in two phases: 4 m high in the first, raised to 6 m in the second."
    * "Raise the round tower USM 9 up to 7 m above its base, with the same batter as the remains."
    * "Raise the walls of the room USM 14 to 3 m, the outer faces leaning 5 degrees inwards and the inner ones upright."
    * "Raise the oval tower USM 101 to 6 m: outer face an ellipse of semi-axes 7.5 and 5 m, the long one to 60 degrees, wall 0.8 m thick."
    * "Build the enclosure along USM 102 with its top 1.5 m above the ground of the survey."
    * "Put some palms and a canal around it, to set the scene."
3. Each hypothesis appears in the pane as a card: type, epoch, what it completes or rests on, size, volume, what it is based on and
   what is guessed. Correct the type, the epoch, the area, or say that it is a later addition.
4. **Accept**: it becomes a unit of the matrix (USVs, USVn or VSF, with the first free number) and its geometry a proxy of the chunk.
   With a PyArchInit database connected you can have its US form written too: a form that is already there is never changed.
   **Retouch in Blender** selects its objects for you to work on; **Update from Blender** brings the new shape into the chunk.
   **Discard** takes its objects out of Blender, and one Ctrl+Z there brings them back. **Withdraw** takes an accepted one out of the
   matrix and of the chunk. When several hypotheses have nothing left to choose, **Accept the N that are ready...** accepts them together after showing their
   names: with *Realistic* on, the looks for the web site are prepared once at the end, and share the room the site gives. What goes wrong with one does not
   stop the others and is said by its name; after *Cancel* you are told how many were accepted, and no look is prepared.

Asking again about a hypothesis not accepted yet ("make it higher") replaces it, and keeps what you had chosen.

Walls, towers, stretches of a circle, oval walls and arches are made by the plugin from the measures the model gives, on the plan of the remains: they
are closed solids, with their volume. The rooms inside the walls stay open and, when the remains are in several stretches, all of them rise;
stretches that touch are kept a millimetre or two apart where they touch, for a cut made later in Blender (a door, a corridor) to leave the solid closed.
An oval wall is given by its centre, its two outer semi-axes, the bearing of the long one and its thickness, the same all round. The top of a
wall is level unless the request says otherwise: it may rise from one point to another (the side walls of a ramp), lie on a plane through three
points, or follow the height of the survey, of a proxy or of a ground made before, so many metres above it (an enclosure 2 m above the ground);
not together with a batter. When a cut leaves a solid open, the answer says so at once, with the other way of cutting to try.

**On the head of the remains.** What is reconstructed does not cover what exists. A wall, a ring or an oval can *stand on the remains of a
unit*: tell the assistant so ("raise the wall of USM 12 to 4 m on the head of its remains"; the field is `on` of the tool `solid`, and by hand
the same tools are used). The solid is then only what is missing:

* its underside is the head of the remains, stone by stone, read from the model of the survey every 2.5 cm (from the proxy when Blender has no
  survey) after plants and spikes thinner than 25 cm, or than half a thinner wall, are taken off, and goes 2.5 cm into it, so that no light passes. Joints
  and holes narrower than 25 cm are bridged, not filled;
* its faces are upright, on the plan you gave. Where the remains are further out, a ledge of them stays in sight; where they are further in, the
  plan comes in with them over a metre or so of wall, all its height, so that it never hangs out of them by more than 5 cm. A facing on the plan you drew
  stays the face of the wall though the core behind it stands higher, as long as the facing is preserved for more than the core rises above it;
  on lower remains than that - a foundation, a plinth - the wall goes with the taller face, and they stay in sight;
* where the wall is gone - a breach, a whole stretch - it starts from the ground. `z` is the lowest it may go and its top.

Behind a facing lower than the rest, the card says how much higher the remains stand and how far back: if that is a true face, draw the plan on it, or the solid covers it. When the volume of the solid
is more than 25 % away from what is missing on its plan (the traced one with `trace`), the proposal warns you: the plan is wider than the remains or out of place, or the solid came out wrong. Look at it in Blender.

A wall that follows a line is given by `path`: its points, its thickness, closed or not. One path through the stretches and the gaps of an enclosure
makes one wall. The proxy of the unit stays as it is; the hypothesis completes it with the part *missing*, and its volume is that part alone. On
the card: how much of the outline has a preserved face under it, the gap at the foot and how deep the solid goes in (95 % and the most, read every centimetre and a half along its finished foot, on the survey as it is, joints included; broken ends and corners apart).
The ledge is counted to the outermost preserved face, a lower facing too when it is preserved for more than it is lower than the head.
It is not for arches, battered, leaning or sloping walls. Its sizes are in metres: the project is to be in metres too. What the survey has between the remains and lies higher than
the top given stays inside the solid.

Upright is what is done unless you say otherwise: remains lean and bulge because they have moved, or because the wall had a batter, and the plugin
cannot tell which, so it does not carry their lean up into the hypothesis. Choose the plan that fits the head best, for the ledge and the overhang to be small: the card gives both
(median, 95 % and the most). Ask for faces that *follow the remains* (`faces: "follow"`) when their lean is the one of the building: they begin on the
edge of the preserved faces and go to the plan a centimetre for each four of height, with no step.

Ask for the plan to be *traced on the remains* (`faces: "trace"`: "raise the wall on its real edge, not on a regular ring") when the wall was never as regular as the plan
you draw. The plan is a guide then, within 90 cm: it is moved onto the preserved edge as an even curve, without the single stones, and the faces are upright on it. Of a wall
that goes round a place **both faces** are traced, so that it is as thick as the survey shows it, where it is thin and where it is thick (from two thirds of the thickness given to 40 cm more). The inner face is
read where the surface comes down to the fill; a head that is thinner than two thirds of the wall is one face left alone, and there, as where the inner face is buried or
gone, the new one goes from what is preserved before to what is preserved after. Where it is the outer half that fell, the outer face is put back
as far from the inner one as it is beside the break. The card says how far the plan was moved, the least, median and largest thickness (away from ends, corners and
arms), for how many metres the inner face was not read, and for how many the outer one is fallen. A plan that would move more than 1.3 m, or change a room by much, is refused: draw it nearer. Where a lower step runs along the wall, draw the guide near the right edge: one within 35 cm of it all round is not taken to the step.

**How much it covers.** At each proposal the plugin looks at the preserved faces of the units it completes or rests on - level lines from 360
places, outside and inside, and whether the solid is within 80 cm before them - and warns when it hides more than 2 % of them. The broken ends of a wall, which what is missing goes against,
do not count. Remains lower than 30 cm have no faces to look at: the answer says that they were not measured. A
ramp or a stair against a wall does hide some, and it is for you to say whether that is right.

When a proposal of the missing part, made of one solid, hides more than 15 % of them, the plugin works out, without building anything, the same solid from other starting heights, on the head of the remains, and with its plan traced on
the preserved edge. If one of them hides half as much or less, the proposal is refused once and the assistant is given that build, ready, with the two percentages. The same is done for a solid that covers
nothing because it hangs above the remains along more than 35 % of its plan. A solid that starts higher may stay
above the ground where the remains are lower: the answer says for how many metres. When you do want the remains covered, say so, and the proposal is taken as it is.

**Regular plans.** The outline a survey gives of a wall is uneven, and raised as it is it would draw flutes up the whole height. Walls are
regular: the plan taken from a unit becomes, ring by ring, straight sides with sharp corners, a circle or an ellipse, or a smooth curve when none of
them fits and the ring has no straight sides, each room with its own shape; sides nearly parallel or square are made so. This is done without asking only when no
point of the plan moves by more than 10 cm. The answer and the card say the greatest and the mean distance from the remains. A recess or a
projection less than 10 cm deep is smoothed with the rest: ask for "the plan as it is in the remains" to keep every unevenness.

When a regular shape would move the plan farther than that, the plan stays as it is, and the answer and the card say by how much and where, as "up to 31 cm on the north
side of the outer face, 3.2 m from its west end: perhaps a recess or a projection, or a fallen stone; so the bumps of the remains go up the whole height". Look there. If it was built, leave the plan as it is; if it is a fallen corner or a hollow, press **Make the plan regular (moves it by up to 31 cm to the N)** on the
card of the proposal. Only you can: the model cannot, whatever the request says, and the answer tells you of the button. The solid is made again in its place, as a retouch would,
the card says that it was your choice, the ledger keeps it, and one Ctrl+Z in Blender takes it back. Then the shape keeps within 10 cm of at least three quarters of each outline (less for a small room), and nowhere farther than 50 cm, or
than half the thickness of the wall, and the card says that a recess or a projection may have been closed. A plan drawn with few corners is left alone.

**Rooms filled.** A model sometimes copies the corners of a plan and loses its rooms. When a proposal closes rooms of the unit it completes, the model is told once,
and if it repeats it the card says "Fills 2 rooms of the plan of 1.USM2". Floors, roofs and vaults, by their name or their shape, are not
counted; a block built in thin courses is. You may accept it all the same.

**Battered walls.** What rises starts from the plan of the *top* of the remains, the highest level where they are still whole, and not from
their foot, which a leaning wall has wider. The assistant reads there how many degrees the outer faces and the inner ones lean, from the
outlines at nine heights over the upper two thirds - the rubble at the foot is left out -, with the spread between one stretch and another;
on less than 30 cm of height, or when the stretches differ by more than 5 degrees, it says that the batter cannot be measured: give it
yourself. When the faces lean differently - one face of a straight wall and not the other - it says from how many degrees to how many, for one batter does not describe them. It gives no number either for a batter that changes as much as it is,
or that takes the faces aside by less than two cells of the survey. **Where the outline of the unit is drawn matters**: the program cuts the proxy out of
the elevation model on it. Drawn at the foot of the wall, it leaves the faces as the survey has them; drawn on the edge of the top, the sides are those of
the cut, upright whatever the wall does, and the answer says that neither batter nor lean can be read there: give them yourself. Posts and stretches of
wall that end below the top, or thinner than 10 cm when the faces lean, are not in the plan, and the answer says how many. Where a ring - round or oval, also when no circle fits it - is gone over more than a quarter of its round, what is left does not tell a lean from a
batter: no lean is told, the faces near the ends of the gap - which slope down there - are left out, and where one side of the faces leans differently the answer says so ("from 4 to 12 degrees")
and gives no number for the other. With a narrower gap the lean and the batter may still be told, without those same faces. You may give any batter, for the outer faces and for the inner ones: every face is plane and has that lean. The inner faces are those around
a room, or those of a curved wall that look to its centre: of a straight wall on its own all the faces are outer ones, its two ends included, and lean alike. The ends of a stretch of circle stay upright. When the faces would meet below the top you asked for, the solid is not made and the
height where it stops is told. The outline of a survey, all of sides a few centimetres long, is made simpler for this, by 10 cm at most (less in a
thin wall), and the answer says by how much.

**Leaning towers.** When a whole tower leans, as where the ground has given way, its lean and its batter are told apart ("leans by about 7 degrees to the east; batter 5 degrees"; in a survey from above, which does not see what overhangs, within a degree or two for round, oval and one-room plans). With straight walls - an L, a U, several rooms - what is seen may be lean or batter:
then it gives no batter, and says from how many degrees to how many ("leans by between 4 and 8 degrees to the east; the survey does not tell the lean from the batter"); a range whose top is more
than twice its bottom says nothing, and no lean is told. What is raised on it stands upright, as the answer and the card say, also when you give its measures instead of the name of the
unit. Only you make it follow the lean, with the button **Follow the axis of the remains (7.5° to NE)** on the card of the proposal, there when the survey gives the lean as a number;
directions are bearings from north, clockwise. The model cannot, whatever the request says, and its answer tells you of the button. As with the plan made regular, the solid is made
again in its place, the card says that it was your choice, and one Ctrl+Z in Blender takes it back.

The model does not tilt it later either. On a solid raised on remains that lean, a rotation that is not about z, a mesh in place of its own, a modifier that bends it, an extrusion aslant are refused - also on what it hangs from, and on a copy of it -, and the answer tells you of the button; one that you made lean is no longer turned, mirrored or scaled differently on the three axes. It may be turned about z, moved, given a door: but the buttons make the solid again as it was when it was raised, and would take the change away. So after a change by the model the card no longer offers them, and the answer says so: to have them back the solid has to be removed and made again, then changed again. Once moved, the card no longer says how far the plan is from the remains either. For the same reason there are no buttons on solids made with an earlier version of the plugin. Nor does an instance of a collection show it a second time, since turned it would show it tilted: the model makes no instance of a collection that holds a solid raised on remains that lean, and puts no such solid into a collection that an instance already shows (the instances the model makes are known by a mark of theirs; those you make by hand in Blender are not), and duplicates it instead.

A retouch you made by hand would be lost with the buttons too. So the proposal remembers, of each solid, the number of triangles and the size it had when it was raised: when they are no longer those in Blender, the buttons stay off and say why; with the retouch undone they work again. The same happens when the assistant removes a solid and makes it again under the same name, with another shape: the buttons say it was changed after it was made, and a new proposal by the assistant sets them right. A retouch that changes neither - the solid only moved, or turned - is not noticed, and the button puts it back where it was.

An accepted reconstruction says how its solids are made now: when after the acceptance a solid no longer bears what said it raised upright, or leaning by your choice, or with its plan made regular - because it was made again, or changed by the model -, the card stops saying so when Blender is read again, and **Update from Blender** takes it out of the document of the hypothesis in the matrix as well. A retouch by hand that leaves the solid as it is for Blender does not change what the card says.

An ancient ground is laid on the survey at the distance you say. **One lower than the survey is
covered by it**, and by the proxy of the layer above: hide both in Blender (the eye in the list of the objects) to see it. The hypotheses
are plain shapes, at first of one colour: they show what is supposed, not how it looked. See *Hypothesis or realistic* below.

### Hypotheses and illustrative context { #recon-kinds }

What is proposed as a unit is a **hypothesis**: it goes into the collection `PPG Ricostruzioni` of Blender, one
collection per epoch, and is seen through in the 3D view of the program. Plants, water, fields, people go into
`PPG Contesto ambientale`: they are **illustrative** - they help to read the scene, and are never proposed, nor written into the matrix,
the chunk or PyArchInit. In the pane they can be hidden or emptied.

The virtual units are written in a file of their own, `<site>.recon.em.json`, beside the em.json of the site, which is not touched:
PyArchInit and EMtools can write it again without losing them. A unit of the same time as the one it completes has the relation
`has_same_time` in the matrix; the US form says it in words and not as *Si lega a* or *Uguale a*, which state a physical bond.

### Hypothesis or realistic { #recon-look }

*Look*, in the pane, is for the whole scene. **Hypothesis**, the one it starts with, gives each reconstruction the colour of its
epoch. **Realistic** shows it with the **masonry of the remains**: from the photographs of the model, on the best stretch of the unit it completes, the
plugin makes a sample that repeats without seams and lays it on the hypothesis at its scale, with the courses level and at the height of the
real ones. The first time it takes about ten seconds for each unit on a model of a million faces, and can be cancelled. Only how Blender shows the reconstructions changes: the matrix, the volumes, the US
form, the IFC and the view *Proxies of the units* of the program stay those of the hypothesis; the web site and the view
*Reconstructions (look)* show the look of a hypothesis only when it was prepared for them ([the looks of the
hypotheses](#web-site), [seeing the looks in the program](#recon-in-ppg)).

Since 0.6.1 you can also ask the assistant: "show the reconstructions with a realistic look", "go back to the plain colours". It turns the
same switch, and says which reconstructions have no good photographs and stay as they were.

* **Material**, on the card, while *Realistic* is on: *As 1.USM2* for each unit it completes or rests on, then plaster, mud brick, wood, palm
  leaves, ground, water. The masonry of a unit it only rests on - a stair or a ramp that completes nothing - is never taken by itself: you
  choose it, or the request asks for it. A unit without suitable photographs is listed but cannot be chosen, and the reason is below. The plugin starts from the first
  masonry that can be used, else from plaster (from ground for a surface); the assistant may propose another, but your choice counts more and stays
  when you accept, retouch or withdraw the hypothesis.
* *Little detail* means that the photographs show little from nearby; *small sample*, under about 3 m, that it may be seen to repeat. The sky a photograph leaves along the edge of a wall is kept out of the masonry.
* **The reconstructed masonry is a little paler than that of the remains**, of the same hue, and **a thin dark line of detachment**,
  two or three centimetres, runs where it meets them: it is meant so, as in a restoration, for what is added to be told from what was
  found. The paleness is measured on the remains as the model shows them, sun and shade, and is a step lighter; the line is drawn by the
  material and does not change the shape (a hypothesis that stands before the remains without touching them has it along its lower rim).
* **The proxies of the units that the photographic model shows hide by themselves**, for they would cover it with their colour; not when the model
  is missing or hidden, and never the accepted hypotheses. The proxies of what was dug away are seen instead, such as the fill of a pit or of a post-hole,
  a foundation trench, a floor that was removed, even of 3 cm: the model has only its cut, or what was under it. A hidden one you show again with its eye
  stays visible. Back in *Hypothesis* each is as you had left it.
* **Daylight**: when the scene has no lights of yours and has the world Blender starts with, the *Rendered* views have a soft sun from the south-west, 45
  degrees high, and a sky (*PPG Sole*, *PPG Cielo*), the same for the remains and for the hypotheses. The lamp Blender puts in every new scene,
  when it is as it was, is off meanwhile. *Hypothesis* takes the sun and the sky away, with what you changed in them, and puts your world and the lamp
  back: for a sky that stays make a new world. With lights or a world of yours the plugin touches nothing.
* Plants, water and ground of the context have their material in the box *Environment*, in both looks; with *Hypothesis* it is muted. What you
  choose, *None* included, the assistant does not change, not even when it makes the object again; an object removed from Blender loses its own.
* **Save a picture...** saves the 3D view of Blender as a PNG, 1600 or 3200 pixels along its longer side. In its corner is written *Hypothetical
  reconstruction*, with the units, how many other shapes not proposed are seen, the look and the date; the same words are in the data of the file. There are no coordinates, folders, names
  of people, nor your request. It replaces no file without asking. A *Rendered* view with Cycles is rendered on purpose, from where you look and with what you
  see: meanwhile, for little more than a minute at most, Blender does not answer. The settings and the last render of your file stay as they were.

Limits of the realistic look:

* The outline stays that of the shape that was built: straight edges, no stones standing out.
* On a round or oval wall that narrows towards the top the masonry is laid in bands of about a metre, each with its stones as wide as they should be
  at its middle: in a tower of 4 m radius, 10 m high, with a batter of 10 %, a stone is at most about 2 % wider or narrower than it is (laid all together it would
  be up to 14 %); these are computed, not measured on a picture.
* Over 60,000 faces, or on a shape made of thousands of loose pieces, the masonry is projected from three sides: the courses do not go round the wall.
* While you move or change an object the masonry moves with it; the courses go back to their height when it stands still.
* A Ctrl+Z in Blender may take the scene back to the look before: the pane still says *Realistic*. Press *Hypothesis*, then *Realistic*, to put it on again.

### Seeing the looks in the program { #recon-in-ppg }

The looks that blender-em has baked into the chunk ([the looks of the hypotheses](#web-site)) are seen in the 3D view of
the program too, over the survey. Open them from the *US proxies* pane with the arrow of **View in 3D** › **With the
look**, or choose **Reconstructions (look)** in the list of the views. A plain click on *View in 3D* still shows the
volumes, as before; *With the look* is greyed out while no hypothesis of the chunk has a look.

* The hypotheses with a look are drawn with its texture, the proxies of what was dug away in their colours, the
  hypotheses without a look in solid blue; all opaque.
* Underneath is the survey of the chunk: the textured model when there is one, else the coloured model. The
  **Opacity** slider under the view fades the survey only, not the reconstructions; it is the same setting as the
  opacity of the other chunks.
* A look that cannot be read (a file missing or broken, no image) leaves its hypothesis in blue, with one line in the
  log; the other looks are shown all the same.
* The images of the looks are put together once in `proxies/looks_display.jpg` of the chunk, with its digest
  `proxies/looks_display.json`; both are made again when a look or a colour changes and can be deleted at any time.

Blender is not needed to see them: the program reads the files the plugin left in the chunk. Apart from those two
files, the view writes nothing in the project, except that a large survey without a texture may get the coarse preview
of the model that the views of the model already make.

### On the restoration elevations { #recon-elevations }

With version 0.5.0 the hypotheses of a chunk also appear as dashed outlines on the
[restoration elevations of the *Conservation* plugin](conservation.md#restoration-elevations) (0.5.0), beside what is
original, restored and lost. Each outline has the name of its unit, and the name and colour of its epoch when the em.json
is linked to the chunk. Nothing has to be prepared, and Blender does not need to be open.

### Privacy { #recon-privacy }

* **To the model** go your request and what it reads to answer: the names, types, epochs, descriptions (the first 200 characters) and
  relations of the units, the names and measures of the objects in Blender, with coordinates in the shifted frame of the project. With
  a model on this computer nothing leaves it.
* **Not** the shift, hence not where the site is, nor the paths of your files, the photos, the textures or any picture of the scene: the
  assistant looks at it in words. The privacy rules of the assistant apply as for any other question.
* The model cannot run Python in Blender, nor read or write files. It writes only in the two collections above: the proxies, the
  survey, the cameras and everything else in the file are read-only for it.
* Blender and rust-blender-mcp start without the environment variables the program was given in confidence: those with KEY, TOKEN,
  SECRET or PASSWORD in their name (the keys of the models, of a database, of the web). A .blend file runs the scripts of whoever made it.
* **What stays in the project.** Your request, word for word, is kept only in `recon.json`, in the folder of the EM project. In
  `<site>.recon.em.json`, which travels with the em.json, the request and the method are written after the same rules: without people and
  places the program knows, folders, addresses and positions; a model kept in a folder is only its name. The request is written neither
  in the description of the unit nor in the US form.
* What is taken out of those texts is what is plainly a position - two map or geographic coordinates together, a number of 6-7
  digits beside E or N - so that the excavation text stays whole. An unusual way of writing one may get through: read the file before
  you publish it.

### Limits { #recon-limits }

* A wall whose faces *follow the remains* may cross itself by some square centimetres just above the head, where a corner of the remains is broken.
* A reconstruction is worth what it is based on: check the measures on the card, and the shape in Blender, before accepting. *Approximate*
  measures are those of the box around an object.
* The models differ a lot, and the same request may come out differently twice: short requests, with numbers, come out best.
* For one request: at most 40 rounds of tools, 100 steps in a build (about 45 when they are walls, towers and arches), and
  about two million faces added by it.
* An object with a sheared scale (a turned child of a stretched parent) cannot be exported as it is: apply the scale first.
* What the program updates in Blender clears its redo (Ctrl+Shift+Z), not its undo.
* Closing the program closes the link, never Blender.

**How well a model does.** On 17 and 18 December 2026 Qwen4-35B-A3B, on the PCSS service, was asked in Italian ten reconstructions on two synthetic
trenches and one on a battered round tower, three times each, and what it built was measured (heights within 5 cm, plan within 10 %). With the tools as they
are now:

| | last round | all the rounds, while the tools were being mended |
|---|---|---|
| first trench | 15 of 15 | 12 to 15 of 15, in 17 rounds |
| second trench, the control | 14 of 15 | 11 to 15 of 15, in 10 rounds |
| battered tower | 3 of 3 | 1 to 3 of 3, in 11 rounds |

A first round, before the plugin made the solids itself, had given 5 of 15. The tools were improved on the first trench, so it says little of other sites, and two messages were mended after a failure seen on the control: it is not
wholly apart either. On the trenches about one request in ten failed over all the rounds; on the tower 7 of 33. Check the measures. What failed: a hypothesis built and then not
proposed, the opening of a door measured wrong, a base in two steps with the step at the wrong height, a tower begun from the ground instead of from the top of its remains, an arch begun 30 cm below the piers it had measured. Neither real remains nor
other models were tried.

## On the web site of a survey { #web-site }

With version 0.2.0 (it needs pyarchinit-photogrammetry 2.1.0) the plugin gives the
[web site of a survey](../gui/web-publish.md#unit-records-and-volumes) the epochs of the units as groups of their
volumes: for each epoch of the em.json linked to the chunk that holds units, its name, its colour and its units
(number, type and area, when known), each unit in the epoch where it first appears; the groups follow the start of
the epochs. The viewer shows them in the legend of *Unit volumes*, coloured by epoch, with a switch per group; the
volumes in no group go under *No group*, with the program's colours. Only names, colours and unit numbers are sent:
nothing of the Blender scene (paths, reference system, shift) reaches the site, and without a readable em.json the
site is built without groups.

With the program 2.5.2 or later each accepted hypothesis also has its name in the list of the 3D view - the one it was accepted with, as it was written - and
stands with those of the same unit (*Completes USM 12*, *Rests on USM 12*: the type and the number only, since what the unit is stays in its record, which you may not publish), so that a wall, a roof or a stair can be hidden by itself or with its kind.
A name in which there is a person known to the project, a folder or a position is not given, and the log says for which hypothesis when the site is made.

**The looks of the hypotheses.** Since pyarchinit-photogrammetry 2.4.0 the site can show a hypothesis as it looks in
Blender, in place of its translucent volume, with the switches *Remains*, *Reconstruction* and *Both*
([reconstructions, paradata and attachments](../gui/web-publish.md#reconstructions-paradata-and-attachments)). The
program reads the look from the entry of the hypothesis in the chunk's proxies (`entry["look"]`,
[the format](../api.md#a-survey-as-a-web-site)): a glTF binary and a picture seen from above with its bounds, both
in the chunk's `proxies/` folder. What a look must be, for whatever writes it:

* **Y up**, as glTF has it (the program turns it to the Z up of the site);
* its positions **relative to `origin`**, the world point written with it: float32 cannot hold true coordinates, and
  a position more than 100 km from the origin refuses the look;
* **no Draco, meshopt, Basis or WebP**: the page carries no decoder, and a look that requires one is left out;
* its textures **JPEG or PNG embedded** in the GLB (no file named outside it), at most 4096 pixels a side
  (1024 up to 2.5.0), the plan picture too; at most 20,000 faces, touching the box of its volume.

A look that does not fit is left out with a note of the build, and its volume stays on the site as it is. Names,
`extras`, the generator and the metadata of the textures are removed from every look before it is published.

blender-em 0.4.0 writes them: with *Realistic* on, *Update from Blender* and sending an accepted hypothesis to the chunk
also have Blender bake its look - one JPEG texture of at most 4096 pixels (since 0.6.0; 1024 with the program up to 2.5.0) of the base colour of the *Realistic*
materials (the paleness and the line of detachment included, not the relief of the stones), the shape thinned to at
most 20,000 faces, the plan picture - into `proxies/looks/` of the chunk. *Look for the web site*, on the card of a
hypothesis in the chunk, makes it again, *Looks for the web site* for all of them (hypotheses sent with an earlier
version get one only so). It is redone when the shape is sent again and dropped when it is sent with *Hypothesis* or
withdrawn; it carries no names, folders or coordinates of the site, its positions relative to a point written beside
it. A hypothesis retouched after it was sent needs *Update from Blender* first; a bake takes a few seconds of Blender
for each hypothesis, and a bake that fails never stops the geometry. No bump, no transparency. The details are in the
[README of the plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/blender-em#the-looks-of-the-hypotheses).

## Real time: how it works { #realtime }

The link with Blender works like the [QGIS link](../integrations.md#qgis-live): files the other program reads
again, plus a channel for what must be immediate.

| | QGIS link | Blender and EMtools |
|---|---|---|
| What travels | the drawings, in a GeoPackage | the proxies, the survey and the cameras, in glTF files and photos of the EM project |
| Who looks | QGIS redraws the layers every second | the script of the plugin in Blender reads the manifest every second |
| When the program writes | at every change of the drawings | when proxies, model or em.json change (every two seconds at most) |
| What comes back | the drawings made in QGIS | the objects sent with *Invia al programma*, taken as proxies with their volume |
| Immediate channel | - | the WebSocket of EMtools 1.6: the selection, both ways; the command that makes a proxy |
| What the other side changes | - | kept: detached objects, materials of EMtools, files written by EMtools |

## From the command line { #cli }

```bash
# the units of the em.json and the proxies paired with them
ppg plugin blender-em status scavo.ppg --emjson Scavo/EM/Scavo.em.json

# the EM project of the em.json (EM/proxies, RB, ppg_scene.json)
ppg plugin blender-em export scavo.ppg --emjson Scavo/EM/Scavo.em.json

# with the cameras and their photos undistorted, 3000 pixels on the long side
ppg plugin blender-em export scavo.ppg --cameras --photo-side 3000

# without an em.json, in a folder; the proxies only
ppg plugin blender-em export scavo.ppg --out Scavo --no-survey

# export and open Blender on it (the em.json linked to the chunk when none is given)
ppg plugin blender-em open scavo.ppg --blender /Applications/Blender.app/Contents/MacOS/Blender

# the proxies sent from Blender into the chunk, and the project saved
ppg plugin blender-em take scavo.ppg

# the em.json built from the PyArchInit database (the one connected, or --db FILE|URL / --config),
# <site>.ppg.em.json linked to the chunk; --force writes over a file already there
ppg plugin blender-em emjson scavo.ppg --db pyarchinit_DB_folder/scavo.sqlite
ppg plugin blender-em emjson scavo.ppg --config config.cfg --site Scavo --area 1 --out EM/Scavo.ppg.em.json --force

# the Blender programs found
ppg plugin blender-em blender
```

`--chunk LABEL` works on another chunk than the active one. Without `--cameras`, an export keeps the
cameras the EM project already has. The script that runs in Blender can also be started by hand:
`blender --python blender_live.py -- ppg_scene.json` (the file is in the folder of the plugin), or from
Blender's panel, *Scegli il manifest...* (choose the manifest).

## Reading the results { #reading }

* **Not in the matrix.** A proxy without a unit keeps the program's name: either the unit is missing
  from the em.json (export it again from PyArchInit, or build it again, after creating its form), or its number,
  type or area differ.
* **Several possible units.** The same US number in two areas, and a proxy without an area: give the
  area to the unit drawn (or build the proxies from the PyArchInit site), or connect the database for
  the `node_uuid`.
* **Left as they were.** A file of the same name that EMtools wrote: delete it in the EM project if
  the program's proxy must replace it.
* **Detached in Blender.** The proxy was modelled in Blender: the program's version is not applied.
  To have it again, delete the object in Blender and click the reload button in the PPG panel: the
  object is imported again. To have the modelled one in the program instead, send it with *Invia al
  programma*.
* **Not closed, no volume.** An object sent from Blender with holes the program cannot close, or a
  surface: it comes in with its area and elevations, and a volume of 0. Close it in Blender (*Mesh >
  Clean Up > Fill Holes*, or a solid modelled closed) and send it again.
* **To publish again in PyArchInit.** A proxy published in PyArchInit was replaced by the one from
  Blender: publish it again for the media of the US form to show the new geometry.
* **Photos not found.** The project does not find those photos where it says they are: their cameras
  are left out.

### Limits { #limits }

* **What comes back is the solid**: a proxy with its measures. Materials, textures, modifiers not
  applied and the relations of the matrix stay in Blender and in EMtools' project; the matrix is
  edited in EMStudio, EMtools or PyArchInit.
* **One chunk**: the active one, with its proxies, its model and its cameras.
* **The survey as one file**: a large model makes a large glTF; decimate it first (the *Mesh (MeshLab)*
  plugin) when Blender must stay light.
* **The photos of the cameras** are copies, undistorted and smaller (2048 pixels by default, `--photo-side`
  from the command line): the originals stay where they are.
* **The sync needs EMtools 1.6** (a development version as of October 2026); EMtools 1.5 reads GraphML
  and has no sync, nor commands: there, load the matrix by hand. *Proxy in Blender* also needs
  EMtools to accept commands.
* **Proxies in map coordinates built with the program up to 1.3.4** were saved in single precision:
  with millions of metres in the northing, their vertices stand on a grid of a quarter to half a metre,
  in Blender as in the program. Build them again with a later version (which saves them in double
  precision, as this plugin saves what comes back from Blender).

## Files written { #files }

* `EM/proxies/<unit>.glb` (or `proxies/` beside the em.json): one glTF binary per proxy, a node and a
  mesh named as the unit, a material in the colour of its epoch; in its extras the unit, area, type,
  node id, volume, CRS and shift.
* `RB/<chunk>/<chunk>.glb`: the survey, with its colours or its texture.
* `RB/<chunk>/foto/<photo>.jpg`: the photos of the cameras, undistorted (with *Cameras and photos*).
* `ppg_scene.json` in the folder of the project: the manifest (revision, CRS, shift, em.json, the
  objects with their files, sources and checksums, the cameras with their pose and calibration), read
  by the script in Blender.
* `<site>.ppg.em.json` (with *Build em.json from PyArchInit...*): the em.json built from the PyArchInit
  forms, beside the project unless another place is chosen.
* `<site>.recon.em.json` beside the em.json: the virtual units accepted, with their relations and how they were made.
* `recon.json` in the folder of the project: the reconstructions proposed, accepted and discarded, with your requests.
* `ppg_inbox/<object>.glb` and `.json`: what Blender sent, until the program takes it (then removed).
* In the chunk, `proxies/<unit>.ply` for each proxy taken from Blender, in double precision, and its
  entry among the proxies (base *blender*, the name of the object in Blender).
* The project keeps the em.json linked and the folder of the EM project with the chunk.
* The settings of the plugin (Blender, live update, sync, cameras, port) in its folder of the program
  (see [Plugins](../plugins.md)).
