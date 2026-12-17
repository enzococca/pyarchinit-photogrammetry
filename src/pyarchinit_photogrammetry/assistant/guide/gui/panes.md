# Panes

Around the central views the window has its panes, each a dock of its own as in Metashape. At the first
start they are in three groups:

| Where | Panes |
| --- | --- |
| left | [Workspace](#workspace), [Reference](#reference), [Layer](#layer) - always there |
| right | [PyArchInit](#pyarchinit), [US proxies](#us-proxies), [Multispectral and Thermal](multispectral.md), [Wall traced on the plan](#wall-traced-on-the-plan), the panes of the plugins |
| bottom | [Photos](#photos), [Sections](#sections), [Python console](#python-console), [Assistant](#assistant), [Log](#log) |

The tabs of a group are on top, each with the icon of its pane; the title bar under them names the pane in
front.

## Moving the panes

| To... | do this |
| --- | --- |
| **move** a pane | drag it by its tab (or the whole group by its title bar) to another side of the window, onto another pane - they become tabs of one group - or beside it, which splits the side |
| **float** it | the first button of the title bar, or a double click on it: the pane becomes a window of its own (on a second screen, for instance); a double click on its title, or dragging it back onto the window, docks it again |
| **close** it | the second button of the title bar. *Workspace*, *Reference* and *Layer* are always there: they move and float, but they have no close button |
| **open it again** | *View > Panes* lists every pane with a tick; ticking a closed pane brings it back where it was, in front |
| **go from pane to pane** | click the tabs, or *View > Panes > Next pane* (++f6++) and *Previous pane* (++shift+f6++): they go round the panes grouped with the one holding the keyboard focus |
| **start again** | *View > Panes > Restore the layout of the panes*: every pane back in its first place, all of them open |

The program also brings back by itself the pane it shows you - *Reference*, *Layer*, *Sections*, *Photos*,
*Multispectral* when photos with bands are added, the *Python console* with ++ctrl+shift+p++ - closed or
floating as it may be.

The layout is saved when the window closes and comes back at the next start, the panes of the plugins
included. The layout of a version before 1.3.4, when the panes were the tabs of two docks, is not applied: the
first start of 1.3.4 shows the default layout.

## Workspace

![The Workspace pane](../img/gui/pane-workspace.png){ align=right width=330 }

The project as Metashape's Workspace shows it: the project, its chunks and, under each chunk:

* its coordinate system (double click to change it);
* *Cameras* (aligned / all; green camera aligned, red not aligned), *Markers*, *Scale bars*;
* *Tie points*, *Depth maps* (how many, with which quality), *Dense cloud*, *3D model* and its texture;
* *DEM* and *Orthophoto* with their sizes and resolution, the relief rasters, the coverage of the photos and
  the precision of the DEM;
* the elevations, the products of the multispectral and thermal captures, the results of the raster
  calculator and the products of the plugins.

The **active chunk** - the one the tools work on - is in bold with *[active]*; a disabled chunk and a disabled
photo are grey.

A click selects (++ctrl++ + click and ++shift++ + click select several items); a double click or ++enter++
makes a chunk the active one, and opens a photo, a product or a version after making its chunk the active one.

With more than one chunk, each chunk has a **box** (application **1.7.5**): ticked, the chunk is drawn in the 3D view
together with the active one, before and after *Align chunks* ([several chunks together](view3d.md#several-chunks-together));
the box of the active chunk stays ticked.

![The boxes of the chunks](../img/gui/chunks-workspace.png){ width=300 }

<div style="clear: both"></div>

**The bar above the tree** has icons only (their tooltips name them; on a narrow pane the » at its end holds the
buttons that do not fit):

| Button | What it does |
| --- | --- |
| *Add chunk* | an empty chunk with the name you give it, which becomes the active one |
| *Append projects...* | the chunks of other projects (`.ppg`, `.psx`, WebODM) as new chunks, as *File > Append projects...* |
| *Add photos...*, *Add folder...* | photos, or a folder of photos, into the active chunk |
| *Make active* | the chunk selected becomes the active one (a double click does the same) |
| *Enable*, *Disable* | a disabled chunk stays in the project, out of the batch steps and of the chunks *Align chunks* and *Merge chunks* propose; a disabled photo stays out of the next alignment and builds |
| *Rename...* | the chunk or the version selected (++f2++) |
| *Remove* | what is selected (++delete++ or ++backspace++): see below |

**The right click** has the commands of each item:

| On... | Commands |
| --- | --- |
| a chunk | *Make active*, *Rename...*, *Duplicate chunk...* (all its photos, those selected in the Photos pane or those framing the polygon selected on the orthophoto: a new chunk with their poses, where depth maps and the rest are built again without aligning), *Enable* or *Disable*, *Remove chunk* |
| the dense cloud, the model, the DEM, the orthophoto | *Show*, *Keep a copy as a version*, *Rename this version...*, *Remove* |
| a kept version | *Show*, *Make active*, *Difference with the active DEM*, *Export...*, *Rename...*, *Remove* |
| a photo | *Open*, *Enable* or *Disable*, *Remove the photo* |
| a marker | *Filter the photos of ...*, *Remove the marker* |
| *Cameras*, *Markers*, *Scale bars* | the removal of all they hold |
| several items | *Enable*, *Disable*, *Remove N items* |
| the project | *Add chunk*, *Append projects...* |
| *Merged products* | *Merged orthophoto and DEM...* |
| a merged product | *Show*, *Open the folder*, *Remove* ([merged products](multi-survey.md#merged-orthophoto-and-dem)) |
| an elevation | *Show*, *Export...*, *Export for publication...*, *Drawings from another elevation...*, *Same elevation on other chunks...*; in a group of campaigns also *Comparison sheet...* and *Composite of the campaigns...*; on a composite *Make the composite again*; *Remove* ([a wall traced on the plan](processing.md#a-wall-traced-on-the-plan)) |

The commands work on chunks that are not the active one too: removing, renaming, enabling and disabling act
on the chunk of the item and leave the active chunk as it is, while showing an item and the commands of its
versions make its chunk the active one first.

### Removing

Everything the tree lists can be removed, the coordinate system apart: whole chunks (the last one too: the
project gets an empty chunk), the products, the depth maps (often most of the space a chunk takes), the relief
rasters, the multispectral and thermal products, kept versions, elevations, photos (their files are never
touched; the next alignment leaves them out), markers (with the scale bars that end at them) and scale bars.

* The tie points take the alignment with them (the photos are no longer aligned; dense cloud, model, DEM and
  orthophoto stay), the model takes its texture.
* The kept versions of a product stay when the product is removed: remove them one by one with the right
  click.
* A question first says what goes and what happens to the files; *Cancel* there changes nothing.

!!! tip "Removing is undone"
    *Edit > Undo* puts back what was removed as it was - a chunk in its place and active again if it was, the
    files where they were - and *Redo* takes it away again. The files are moved aside inside the files folder
    of the project (`<project>.ppg.files/.removed/`: same disk, instant), never deleted at once. A file
    outside the chunk's own folder (a DEM exported by Metashape that an imported project points to) is never
    moved or deleted: it only leaves the project. When the project is closed, or another one is opened, the
    files follow the project as last saved: what it no longer lists is deleted, what it still lists goes back
    in its place. After a crash, the next opening of the project does the same.

## Reference

![The Reference pane](../img/gui/pane-reference.png){ align=right width=330 }

The markers and the cameras with their coordinates, as Metashape's Reference pane:

* the markers with *Use* and *Check*, coordinates and accuracy (double click to change them), the errors in
  metres and in pixels; the camera positions, each with its tick: unticked, the position of the photo no longer
  counts in the georeference and in the optimisation (right click: *Use* or *Do not use the references of the
  selected cameras* - a right click selects the camera under it - and *... of all the cameras*);
* the scale bars below the markers ([scale bars](photos-markers.md#scale-bars));
* the RMSE of the control and check points and of the bars;
* the GPS error of the photos per flight, when they make two groups or more: a flight starts after a pause of more
  than 90 s between two photos (not the 20-minute GNSS sessions of the GNSS quality table), the photos without a
  time are one group (*no time*); per flight the photos, the mean dX, dY, dZ (estimated minus reference), their
  standard deviation, the RMSE and the height offset. The *Flight* and *Z offset* columns of the cameras say the
  flight of each photo and the offset its error is measured after. A flight whose height offset (estimated on the
  joint model, also with the option off) is larger than 3 times the scatter within a flight and than 1 m is in
  red, and the summary suggests *GPS height by flight*.

The tooltip of a marker tells how it is placed: triangulated from N photos, on the surface from one photo,
or added on the model or the orthophoto.

<div style="clear: both"></div>

| Button | What it does |
| --- | --- |
| *Import CSV...* | the coordinates of the markers |
| *Update* | the georeference from the control points |
| *Optimise cameras* | with 3 or more control points they take part in the bundle adjustment and bend the block; check points stay out; the errors before and after go to the log |
| *Precision* | the precision of cameras, markers and tie points ([precision](processing.md#precision)) |
| *Scale bar...*, *Import bars...* | a known distance between two markers, or a list of them from a CSV |
| *Estimated coordinates* | as Metashape's *View Estimated*: the X, Y, Z columns show the estimated coordinates instead of the reference ones (on by itself when no marker has reference coordinates) |
| *Find stakes...* | stakes and benchmarks near points of known coordinates, proposed as known ties ([benchmarks and stakes](ties.md#benchmarks-and-stakes)) |
| *GPS height by flight* | the georeference on the GPS of the photos estimates one vertical offset per flight: for a drone that starts its relative altitude again with every battery, so that a whole flight sits metres above or below the others. GPS only: the biggest flight is the datum (heights relative to the main flight). 1-2 control points with the GPS: every flight free, the control points give the heights. 3 or more control points: they place the survey, the offsets are only measured. Ticking it georeferences the chunk again; the project keeps the choice when that succeeds. When the flights do not determine the offsets (one line per battery) the plain fit stays and the summary says why. Offered with two flights or more ([API](../api.md#gps-height-by-flight)) |

The right click on the markers filters the photos on them, refines their blue flags, merges them (a coded
target and the GCP placed by hand on it), moves one again in the 3D view, creates a scale bar between two of
them, and deletes them. Every table has *Export table to Excel...* in its right click.

## Layer

![The Layer pane](../img/gui/pane-layers.png){ align=right width=330 }

Everything drawn on the orthophoto and the DEM is a layer: stratigraphic units, the US polygons loaded from
PyArchInit, section traces, contour lines, plan slices, spot heights, markers, measuring points, measures,
stones, patches.

* **Background** (application **1.7.5**): the first row, *Background: Orthophoto* (or *DEM*, the relief, *Elevation
  «name»*, *Section «name»*), is the raster under the drawings. Untick it to hide the raster and see only what is drawn
  on it, on a plain grey background; *Opacity* (0-100 %) fades it instead. The same as **View > Show the background**
  (++ctrl+shift+b++). Each raster keeps its choice while the program is open (the orthophoto hidden, the DEM shown, an
  elevation faded...) and gets it back when it is shown again; the drawing tools, the heights under the cursor and the
  exports work as usual. Not saved in the project.
* **Other chunks** (application **1.7.5**): with more than one chunk, under the background a row for each other chunk
  that has a DEM or an orthophoto - its DEM under a DEM, its orthophoto under an orthophoto, else the one it has. Tick it
  to draw that raster over the background of the active chunk, under the drawings; its slider sets its opacity (60 % to
  begin with), so that two campaigns on the same trench can be compared. A raster built before *Align chunks* is moved
  with its chunk - in plan and, for a DEM, in height (the row says so; for a chunk also tilted the plan is approximate:
  build it again); a chunk in another coordinate system is warped into the active one's; one in a local frame next to a
  system of the world is superimposed, its middle on the middle of the active raster ("not placed"). Only a reduced copy is drawn (2000 pixels at most), nothing is read at full resolution. The ticks and the
  opacities are saved in the project; on an elevation or a section there are no rows.

  ![The rows of the other chunks](../img/gui/chunks-layers-rows.png){ width=260 }
  ![The orthophoto of another chunk, not aligned yet, over the active one at 55 %](../img/gui/chunks-2d-before.png){ width=420 }

* Tick to show or hide a layer, double click to zoom (a layer or a single feature), *Remove* takes it away;
  *All* and *None* tick every drawn layer (one step of *Edit > Undo*) and leave the background as it is.
* The right click on a layer of free drawings with polygons has *Crop with this mask...* (a [colour mask](multi-survey.md#mask-from-a-colour)) or *Crop with the polygons of this layer...*: the crop of the products with their union.
* In *Pan / query* mode a click on a feature shows its attributes (US, area, m2, elevation of a contour...)
  here and in the status bar.
* **Editing the attributes**: double click a value under *Attributes* to change it (US, area, type, label,
  any free field; computed fields such as m2 and length are read-only).
* **Labels** (application **1.5.2**): select a layer, then use **Labels > Show labels** to show or hide
  its text on the map while keeping the geometries visible. **Show all** and **Hide all** in this menu
  control the labels of every layer; the *All* and *None* buttons still control the layers themselves.
* To change a label, select a feature and choose **Labels > Edit label...**, or edit its `etichetta`
  attribute. A custom map label does not change the unit's US or UT number. Label text and visibility
  are saved in the project for each chunk and restored when you reopen it.
* **Label style** (application **1.5.4**): **Labels > Label style...** sets the font, the size, bold and
  italic, the colour (or the colour of the layer) and a halo around the letters - a dark outline that keeps
  them readable on any orthophoto - for the labels of the layer selected; **Labels > Style of all
  labels...** does it for every layer, and *Restore Defaults* puts the default back. The style is saved with
  the chunk, taken by the features added later, and undone with *Modifica > Annulla*.
* *Unit form* opens the PyArchInit form of the unit selected.

<div style="clear: both"></div>

!!! note "Units of PyArchInit"
    Units loaded from PyArchInit keep their `gid`: *Save changes in PyArchInit* (it appears under the list
    when there is something to save) writes the changes back to `pyunitastratigrafiche`. Drawn units and spot
    heights are written with *Publish*; written features keep their `gid`, so nothing is written twice.

## Photos

![The Photos pane](../img/gui/pane-photos.png)

The thumbnails of the photos, with a badge for aligned or not aligned and, at the bottom, the markers on each
photo (green: measured, blue: to confirm; the tooltip lists them). A double click opens the photo in the
central *Photos* view.

The bar above shows the **filter** in use - *Photos of point 1*, *Photos with markers*, the photos of a point
or of an area - with *Show all* and *Previous* / *Next*. The filters come from:

* the right click on markers in *Reference* (*Filter the photos of ...*);
* the right click on the orthophoto in *Pan* mode (*Filter the photos that see this point*, *Add a marker
  here*);
* the selection menu of a polygon (*Filter the photos framing this area*);
* *Photos of the point* in the 3D view;
* a new marker, which filters the photos on itself.

The right click on the thumbnails also measures the **image quality** (the sharpness of every photo compared
with the sharpest ones; *blurred* under 0.5), disables the blurred photos, enables or disables the selected
ones (a disabled photo keeps its pose, its thumbnail is greyed with a grey badge, and the next steps leave it out), sets their masks and their lens model (see [Photos and markers](photos-markers.md)).

## Sections

The sections of the project: the list, the preview of the SVG drawing (fitted to the pane, with lines and
labels thickened so that a drawing metres long on paper stays readable), and the buttons:

| Button | What it does |
| --- | --- |
| *Zoom to the trace* | the trace on the orthophoto |
| *Open folder* | the DXF profile and the 3D DXF in `sezioni/` |
| *Elevation* | the orthophoto of the wall on the plane of the trace ([elevations](processing.md#elevations)) |
| *Publish in PyArchInit* | the trace in `pyarchinit_sezioni` |
| *Delete* | the section and its drawings |

The sections are saved in `sezioni/sezioni.json` next to the project and come back when it is opened again.
How to draw them is in [Drawing and measures](drawing.md#sections).

## Python console

![The Python console](../img/gui/pane-console.png)

A Python console with the project at hand: `doc` (the project), `chunk` (the active chunk), `app`, `ppg` (the
library), `np` and `window`. What it changes shows in the window. A pasted block of several lines runs at once. ++ctrl+shift+p++ brings it to the front.

The bar over the output runs a whole Python file (since 1.7.4):

* **Run .py file...** chooses a file (the dialog opens in the folder of the last one) and runs it;
* **Run again** runs the last file again (its name in the tooltip);
* **Recent** lists the last ten files run (the ones that no longer exist drop out);
* **Open in the editor** opens the last file in the script editor of the [assistant](assistant.md);
* **Clear** empties the output.

A `.py` file dragged onto the console runs too (other files are refused with a line in the output).
The file runs in the background as *Tools > Automation > Run Python script...* does: the progress window can stop it,
the window stays usable, and whatever it changes in the project is **one** step of *Edit > Undo*, also when it fails
halfway; while another step is running it does not start (the console says so). What it prints appears in the
console as it prints it, between `>>> run <file>` and a closing line with the result (ok, error or cancelled)
and the seconds it took; an error shows its traceback. During the run `sys.argv` is `[file]`, `__file__` is the
file and its folder comes first in `sys.path`, so it can import the modules beside it. Afterwards the names the
file defined (variables, functions, classes; not the `_private` ones and not the imported modules) are copied into
the console, as IPython's `%run` does, and listed in one line (*New names: ...*): you can go on with them at the
prompt. From the console the same is `window.run_python_file(path)` (a script already runs in the background,
so a file it asks to run is refused).

## Assistant

![The Assistant pane](../img/gui/pane-assistant.png)

On the left a conversation with a language model about the project and the program - a model on this
computer, Claude or OpenAI - with the dot that says whether anything leaves the computer and *What is sent*;
on the right a script editor: *Run* runs the script on the project in the background and *Undo the script*
takes it all back in one step. Everything is in [The assistant](assistant.md).

## Log

![The Log pane](../img/gui/pane-log.png)

Time, level and message of everything that happened. *Show* filters (all, warnings and errors, errors),
the search box finds a word, and the buttons *Copy*, *Save...*, *Log folder* and *Clear*. The traceback of an
error is in the tooltip of its row and in the saved file. See [Errors and updates](help.md).

## PyArchInit

![The PyArchInit pane](../img/gui/pane-pyarchinit.png){ align=right width=280 }

The database of the excavation:

* **Project site**: the excavation the units and spot heights of the project belong to;
* *Connect...*, *Demo database*, *New site...*, *New US...*;
* the tree of the sites with their stratigraphic units and documentation: a double click on a US opens its
  PyArchInit form;
* the **media** of the US (or the site) selected, from PyArchInit's `media_to_entity_table`: a double click
  opens the file (the original, else its resized copy) with the program of the system.

What can be done with PyArchInit is in [Tools for archaeology](archaeology.md#pyarchinit).

<div style="clear: both"></div>

## US proxies

![The US proxies pane](../img/gui/pane-proxies.png){ align=right width=280 }

The 3D solids of the units (*Tools > Archaeology > 3D proxies of the units...*), with volume, plan area and elevations:

* *Create proxies...*, *View in 3D* (coloured over the model);
* *Export (Extended Matrix)*: one OBJ with an object per unit (`US12`, `USM3`) and the coordinate offset;
* *Publish in PyArchInit* (a 3D media linked to each US), *Heights in the US form*, *US form*, *Delete*.

How the solids are made and how they follow their units is in
[Tools for archaeology](archaeology.md#us-proxies).

<div style="clear: both"></div>

## Wall traced on the plan

*Workflow > Elevations and developments > Wall traced on the plan...* opens it, in front, and starts the tracing. The
elevation of a wall that turns
corners or curves, in five steps, each with its mark (to do, running, done) and a line that says what it found:

1. *Line of the wall on the plan*: *Trace on the plan* (clicks on the 2D view), *Follow the wall between two clicks*,
   *Use SAM where the wall is low*, *Keep*, *Add via points*, *Propose the walls*;
2. *Snap onto the face of the wall*: the snapped line proposed on the plan with how far it moved the vertices, *Snap
   to the face* (off by default: the elevation is built on the clicked line), *Search band*, *Smooth the line*, *Snap
   again*;
3. *Side, heights and depths*: *Side to look from*, *Lowest height*, *Highest height*, *Depth in front*, *Depth
   behind*, *Extend before*, *Extend after*;
4. *Elevation*: *Resolution*, *Blending*, *Colour correction*, *Without the backlit photos*, *Name*, *Build the
   elevation*, *Export for publication...*;
5. *Other campaigns*: *Same elevation on other chunks...*, *Comparison sheet...*, *Composite of the campaigns...*,
   *Make the composite again*.

The line belongs to the active chunk: another chunk or another project empties the pane. Each step is described in
[A wall traced on the plan](processing.md#a-wall-traced-on-the-plan).
