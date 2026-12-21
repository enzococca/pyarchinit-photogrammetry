# Masonry

The *Masonry* plugin records walls, buildings and stone towers **by their faces**. Each face is an elevation of the
program, on a plane, on a cylinder or along a wall traced on the plan round its corners. On a face the plugin measures:

**Video** - *Walls and towers by their faces* (0:43)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-masonry.jpg" src="https://ppg-video.pyarchinit.com/pl-masonry.mp4" width="100%"></video>

- **its shape**: lean, bulge, horizontal sections, the axis of a round tower, two surveys compared;
- **its stones**: sizes, courses, mortar share, and a line on the masonry type that the measures suggest;
- **its USM**: relationships proposed from the geometry, which you check before they are written to PyArchInit.

It makes the plate at scale, the DXF, the tables and the wall's IFC.

The measures say how a wall stands. They never judge it: a lean is a number with its direction, and a type is what the
measures *suggest*, with the rules that suggest it.

This page describes version 0.2.0 of the plugin, which **requires pyarchinit-photogrammetry 1.7.0** (the drawings kept
with the elevations); courses and joints from a classified drawing need 1.7.7, faces along a wall traced on the plan
need 2.0.0. The README and the code are in the [plugin
repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/masonry).

<figure markdown="span">
  ![The plate of a face](../img/plugins/masonry/plate.jpg)
  <figcaption>The plate of the face of the example at 1:20. It shows the face's orthophoto, the stones found by SAM 2.1
  (black), the courses (blue dashes), the two USM (red), the lines of the horizontal sections (green), the bulge's
  contours (cm) and the title block with the measures.</figcaption>
</figure>

!!! note "The example of this page"
    The figures and the numbers come from a **synthetic wall**, 6 × 2.6 m. Below are five courses of stones with known
    outlines (12.2 % mortar, joints recessed 1.5 cm); above is a unit of rubble with no courses. The face leans 2°
    towards the viewer and has a Gaussian bulge of 3 cm.

    The program's renderer photographed it (45 photos), then the program aligned, densified and meshed it as it does
    real photos. The stones were found by the program's stone tool, with SAM 2.1. The truth is known, so the guide can
    say how close the plugin came. The script is `proof/make_proof.py` in the plugin's folder.

## In short

1. **New wall...** in the pane *Murature* / *Masonry* (on the right): a name and a kind (wall, building, tower).
2. **Face on a plane...**: trace the face of the wall on the plan with two points. For a round tower, a well or an
   apse, use **Face on a cylinder...**; for a polygonal tower, use **Polygonal tower...**; for a wall that turns
   corners, use **Face along a traced wall...** (two or more points).
3. **Shape**: lean and bulge, with the bulge shown over the elevation. Then **Sections...** and **Axis of the
   tower...**; **Compare surveys...** when another chunk holds a second survey of the same wall.
4. **Find the stones...** (the program's stone tool on the face), or draw the beds and joints and use **Courses and
   joints from a classified drawing...**; then **Measure the stones**.
5. Draw the USM on the face with the program's *Disegna US*, then **Propose relationships...** and tick those you
   checked. **Save in PyArchInit** writes them.
6. Export the face with **Plate...** or **Export all...**, the wall with **Wall IFC...**, or open the face with
   **Open the face in QGIS**.

<figure markdown="span">
  ![The window with the face and its bulge](../img/plugins/masonry/window.jpg)
  <figcaption>The face shown in the program's 2D view with the bulge as an overlay and its legend; the pane on the
  right.</figcaption>
</figure>

## What each step needs

| Step | Needs |
|---|---|
| Faces | a chunk with a **model** in metres (a projected CRS, or a local frame with a scale); an orthophoto or a DEM to trace on in plan (without them an empty frame around the model) |
| Shape | a face; nothing else: it is measured on the elevation's relief, the model's surface on the face's grid |
| Sections, tower axis | the model (the program's horizontal slices) |
| Two surveys | a second chunk of the project with a model, **already aligned** in the same system |
| Stones | stones drawn on the face: by the program's stone tool (needs SAM 2.1, installed by the program) or by hand; a face whose elevation is coarser than **a quarter of its smallest stone** is refused, with the numbers |
| USM | at least two units drawn on the face (the program's *Disegna US* on the elevation, `unita_tipo` USM); the rule *cuts* also needs the stones measured |
| PyArchInit | the program connected to PyArchInit (menu *PyArchInit*) |
| Faces along a traced wall | the program 2.0.0 or later |
| IFC | a plane face or a face along a traced wall; a wall surveyed on one side only needs its thickness |

## Faces

A wall is a record with its faces. Each face is an elevation of the program, made by *New face*, so the program's own
tools work on it: stones, US drawing, QGIS, exports.

- **On a plane**: the vertical plane through the two points you trace on the plan, limited to the stretch between
  them, seen from the side of the photos (or the side you choose). On this face `v` is the height.
- **On a cylinder**: through three or more points of the plan, or the circle fitted to the horizontal slice of the
  model at a height. The circle is fitted to every piece of the slice (a ruined ring comes in several arcs): the
  circle that covers the widest arc wins, then the fit is refined on the whole ring, so an oval tower gives its mean
  circle. The summary gives the arc covered and the number of pieces; an arc under 90° is refused. You see the face
  from outside (a round tower) or from inside (a well, an apse). Its depth band is 15 % of the radius on each side
  (0.5 m at least), so a battered tower stays within it; the resolution proposed is the model's own (its median
  edge, never finer than 1 mm) and a face that would exceed 20 000 px on a side is refused with the resolution that
  fits (`--force` on the command line builds it anyway).
- **Polygonal tower**: the outline of the slice at a height is simplified into a polygon. Each side longer than the
  minimum (0.5 m by default) becomes a face on its own plane, seen from outside.
- **Along a traced wall** (plugin 0.2.0, program 2.0.0): *Face along a traced wall...*: trace the wall on the plan
  with two or more points, one per corner. The face is the program's elevation that follows the wall round its
  corners (the corners rounded; `u` is the length along the wall, `v` the height), seen from the side of the photos
  or the one you choose (left or right of the trace). The trace is snapped onto the model's face unless you untick
  it (`--no-snap`); the depth band is half a metre on both sides, as the program's. On the command line
  `ppg plugin masonry face PROJECT WALL --trace X1,Y1,X2,Y2,X3,Y3 --side left|right [--no-snap]`. Shape, sections,
  stones, courses, USM, plates and the comparison of two surveys work on it as on a plane, in its `(u, v)`; the
  shape and the IFC are made **stretch by stretch** (see below).
- **Existing elevation** (plugin 0.1.1): an elevation the program already made with its *Elevation* button or
  `ppg elevation` (on a plane or a cylinder, also one developed on the tower's own axis, or along a wall traced on the
  plan) becomes a face as it is:
  nothing is rebuilt, its patches, drawings and resolution stay the program's. On the command line
  `ppg plugin masonry face PROJECT WALL --existing "name or id"`. Sections and elevations without their orthophoto
  are refused; an elevation can be the face of one wall only.

A face keeps only the surface within its **depth band** (0.5 m in front of the plane and 0.3 m behind it, by default).
Whatever stands further in front, such as scaffolding or a section left in front of the wall, is left out. When the
surface touches the edge of the band, the shape's summary says so: part of the wall may be outside it, so make the
face again with a wider band. When a second surface stands within the band, behind the face (a set-back storey, the
wall behind a parapet, a *risega*) or in front of it (a board, a bush, a buttress), with its depths more than 10 cm
from those of the face, the surface with the larger share of the cells is the face: the other is left out of the fit
and of the bulge map, and the summary says how many cells it took and on which side. When the two shares are within
5 % of each other the front one is kept and the summary says they are comparable: draw the face again, narrower.

The pane lists each face with its width, height, resolution and the drawings it holds (stones, US, spot heights,
points). Removing a face takes it out of the wall. Its elevation stays in the project unless you ask to remove it too.

## Shape

- **Fit**: the plane (or, on a cylinder, the cylinder) is fitted by least squares with Huber's weight to the model's
  surface within the face. A lamp, a pole or a patch of plants counts less than the wall without being thrown away.
  The summary says when the surface is not what was fitted: a plane whose residual (rms) exceeds 5 cm or 2 % of
  the face's height "is not plane"; a cylinder whose rms exceeds 10 cm or 2 % of the radius, or whose rings (five
  slices over the face) are out of round by more than 10 cm or 5 % of the radius, "is not a cylinder (oval or
  battered)", with the radius and the out-of-round by height; a cylinder whose radius disagrees with its rings by
  that much was fitted to something else in the band (narrow it). In those cases the lean is marked **not
  reliable** in the summary, on the plate and in the IFC, and the bulge is the distance from the best surface.
- **Lean**: the tilt of the fitted plane from the vertical, in degrees and in cm/m. It comes with the azimuth the top
  goes towards, and whether that is towards the viewer (overhang) or away from them.
- **Bulge**: a raster on the face's grid (`bulge.tif`, cm). It is the distance of the surface from the fit, positive
  towards the viewer. It is shown over the elevation with a diverging palette (red towards the viewer, blue into the
  wall) and a legend. The summary gives its 0.5th and 99.5th percentiles and its rms.
- **Sections**: horizontal slices of the model at the heights you choose, stacked in one DXF (each at its height) and
  one SVG (drawn along the face, with the depth exaggerated). The offsets between them are measured at stations along
  the face, towards the viewer, from the lowest section that meets the face (the text says which when it is not the
  lowest). At each station the plugin takes the surface the face sees, never the back of a thick wall: a trace
  clicked on the wall's axis gives the same offsets, and the summary says that the trace is not on the face. The
  sections look for the face as far as its depth band (1 m at least), so a battered wall is met at every height.
- **Axis of a round tower**: the circles fitted to the slices at several heights, each on every piece of its ring
  and looked for around the axis at that height. The axis through their centres gives its inclination, direction
  and cm/m; each height gives its radius, the arc covered and the out-of-round (the spread of the radius, 0.5th to
  99.5th percentile). A horizontal slice of a leaning cylinder is an ellipse: at 8° of lean the out-of-round reads
  about 1 % of the radius by geometry alone. A ring is left out of the axis when it is not the tower's: out of
  round far beyond the other rings (more than 15 % of the radius or three times the roundest ring), or with a
  radius more than 20 % from the others' (the ground, a collapse, a terrace cut by that slice). With fewer than two
  rings left, or when the centres drift by more than tan 10° per metre of height (rings pulled sideways by a
  collapse), no axis is given: the summary says why and lists the heights to avoid, so you can slice higher, and
  the table of radius by height is kept.
- **Along a traced wall**: the shape is measured **stretch by stretch**. Each stretch has a plane fitted to its
  straight part (the arcs of the corners left out), with its lean and the azimuth it faces; at each corner the angle
  measured between the planes of its two stretches is given beside the angle traced; the bulge is the distance from
  the plane of each stretch (in a corner's arc, the nearer of the two). The axis of a tower has no meaning there:
  without heights it is refused with the reason.
- **Two surveys**: the surface of the other chunk's model on the same face grid. The difference is written as a raster
  (cm, positive where the other survey stands towards the viewer), with its median and the 90th percentile of its
  size.

In the example:

| Measure | Plugin | Truth |
|---|---|---|
| lean | 2.05°, towards the viewer, azimuth 180° | 2.00°, 180° |
| bulge, 99.5th percentile | 2.67 cm | 3.00 cm |
| bulge map against the truth (on the stones and the rubble, not in the joints) | median −0.12 cm, p90 of the size 0.29 cm | |

<figure markdown="span">
  ![The bulge measured and the truth](../img/plugins/masonry/bulge.png)
  <figcaption>The bulge map of the example (left) and the truth (right). In the measured map the joints, recessed
  1.5 cm, show as the blue grid.</figcaption>
</figure>

## Stones and courses

**Find the stones...** shows the face's elevation and starts the program's stone tool on it: SAM 2.1 in tiles, with
the smallest and the largest stone you give. The stones are kept with the elevation, like any stone drawn there, so
you can correct them by hand. **Measure the stones** then reads them:

- **per stone**: its width and height (its extent along `u` and `v`), area, and the best-fit ellipse (major and minor
  axes, elongation = major / minor, orientation of the major axis from the face's horizontal). It also gives
  rectangularity: the area over the area of the smallest enclosing rectangle;
- **mortar share**: 1 − the stones' area over the wall's area. The stones' area is their union: two outlines that
  overlap by more than half are the same stone drawn twice (a second run of the stone tool, a correction by hand) and
  count once, the later one kept, and the summary says how many were merged; a stone drawn wholly inside another is
  left out and named too. The wall's area is the face's bounds as they are now, or a polygon you draw on the face with
  **Wall area...**, kept for the next runs;
- **courses**: each stone joined to its neighbour on the right that shares at least half of its height with it; the
  chains so made are the courses, so a course sloping a few degrees stays one course. Two chains at the same height
  and slope with a gap of up to three stone widths between them (a stone SAM missed, a putlog hole, a repair) are one
  course. A chain is a course when it has 3 stones or more whose centres lie within a quarter of its thickness (rms)
  of the line through them. Each course gives its mean height, number of stones, thickness (the median height of its
  stones) and slope.

A stone drawn in several parts is measured on its largest part. Stones smaller than four pixels of the face's
elevation on their smaller side (a fragment, a sliver of SAM) are left out of the measures and named with their
position; only a face where most stones are too small is refused.

The tables are written as `pietre.csv`, `filari.csv`, `pietre.xlsx` (the sheets *Pietre*, *Filari*, *Sintesi*) and a
GeoPackage (`pietre_misure`, in the face's `(u, v)` and in 3D on its plane).

### The type the measures suggest

The summary ends with a line that begins *"Le misure suggeriscono…"* ("the measures suggest"). It is a suggestion, and
it says the numbers behind it:

| Word | Rule |
|---|---|
| **coursed** (*a filari*) | at least **70 %** of the stones sit in courses of **3 stones or more** sloping less than **2°** |
| **regular** (*regolare*) | the courses' thickness varies little: median absolute deviation / median **< 20 %** (not assessable with fewer than two courses) |
| **squared** (*a conci squadrati*) | the stones' median rectangularity **> 0.8** |
| **elongated** (*allungati*) | the stones' median elongation **2 or more** (added to the previous word) |

The numbers are compared as the line shows them (20 % is not under 20 %). A course sloping 2° or more is still a
course, but its stones do not count as coursed.

The opposite words are *senza filari evidenti* (uncoursed), *irregolare* and *di pietre non squadrate*. The rules do
not know the stone, the dressing, the period or the building technique. They say what the shapes on the face are,
and the masonry type is your call.

In the example, SAM found 57 stones out of 60:

| Measure | Plugin | Truth |
|---|---|---|
| stones found / matched / extra | 57 / 54 / 3 | 60 |
| width, height | median −0.6 cm and −0.5 cm, p90 of the size 1.4 cm and 1.3 cm; median IoU 0.93 | |
| courses and their heights | 5: 0.177, 0.527, 0.878, 1.221, 1.573 m | 5: 0.175, 0.525, 0.875, 1.225, 1.575 m |
| mortar share | 22.9 % | 12.2 % |
| type | *a filari, regolare, a conci squadrati* | |

The mortar share follows the stones it is given. Six stones were not found, almost all at the ends of the face, where
the elevation's orthophoto has gaps. The outlines SAM found also lie about half a centimetre inside the stones. Both
make the mortar grow. With stones drawn or corrected by hand, the measure follows the drawing; in the tests, on drawn
stones, it is within 3 %.

<figure markdown="span">
  ![The stones found and the true ones](../img/plugins/masonry/stones.jpg)
  <figcaption>The stones of the example: true outlines (cyan) and those found by SAM 2.1 on the face's elevation
  (yellow).</figcaption>
</figure>

### Courses and joints from a classified drawing

With the program **1.7.7 or later** (on an older program the button is hidden), **Courses and joints from a classified
drawing...** turns the lines you drew on the face into courses and stones. Draw the bed joints and the head joints
on the face's elevation with the program's line tools, or give a GeoPackage, GeoJSON or DXF already in the face's
`(u, v)`. The program classifies the lines along the face's horizontal ([A drawing classified by
orientation](../gui/drawing.md#a-drawing-classified-by-orientation)); the plugin gives the groups their meaning:

| Group of the classification | In the wall |
|---|---|
| lines along the axis | **beds**: the bed joints between two courses |
| pairs along the axis (two lines close together, also a band traced as a polygon) | a **course** of known thickness: its two lines are the beds below and above it |
| lines across the axis | **joints**: the head joints between two stones of a course |
| pairs across the axis | two joints (a wide joint drawn on both sides leaves between them a cell too narrow to be a stone) |
| other directions | left out, and counted |

A course lies between a bed and the bed directly above it, over the stretch both cover. Its stones are the cells of
the course split by the joints that cover **at least half of its height**; each such joint is taken across the whole
course. A joint at the end of a course closes it. Cells narrower or lower than the **smallest stone** (5 cm) are not
stones. The outlines of the USM drawn on the face are left out unless you tick them. A straight joint drawn as one
line through several courses splits each of them.

Nothing is written before the **check plate**. It shows the stones proposed, numbered, the beds in blue, the joints
that split a course in orange and those that split none dashed grey, each course named on its left, with the summary:
courses, their mean height, thickness and stones. **Add the stones** appends them to the stones of the face, the same
the program's stone tool keeps, so *Measure the stones* reads them and you can correct them by hand. A proposed stone
that overlaps a stone already on the face by more than half is skipped, and the plate and the status bar say how many:
taking the same drawing again, or a redrawing a few millimetres off, adds nothing. The box **Replace the stones of the
face** puts the proposal in their place. The addition is one step of *Edit > Undo*, which puts back the whole list of
stones of the face as it was: stones you corrected by hand after the import go back too. Run from a script of the
console, the import makes no step of its own.

The plate is written in `<chunk data>/masonry/<wall>/<face>/classificato/tavola_controllo.png`. On the command line
`ppg plugin masonry classified` prints the courses and stones (and writes the plate with `--plate`); without
`--accept` nothing is saved, and with `--accept` the duplicates are skipped the same way. Here `--accept` takes no
value; for `usm` it needs one (`all` or the numbers of the proposals): a bare `--accept` there is an error, so that
no relationship is accepted by mistake.

## Net area

**Net area...** (section *Areas* of the pane; plugin later than 0.3.1) gives, for quantities and restoration, the
**gross area** of each face of the wall, the area of **each opening** and what is left: the **net area**, in square
metres, with the sums of the wall when it has several faces. The table is exported with **Export CSV...**; there the
area of an opening is negative, so the rows of a face add up to its net area.

**Gross area.** It is measured on the reference surface of the face, **not on the rough surface of the stones**: the
vertical plane of the face, the development of a cylinder, the wall unrolled along its trace. A face that leans
counts as its projection on that plane.

- With an area drawn by **Wall area...**, the gross area is that polygon; a hole in it counts as an opening. Draw it
  to measure the wall as it was before the top fell, or to leave out ground, plants or another building.
- With no area drawn, it is what the model covers on the face: at every step along the wall, from the lowest to the
  highest point with the model. **Where the top of the wall is missing, it is missing from the gross area too.** The
  voids inside the wall belong to it. A stretch with no model at any height is left out, and the table says how wide
  it is. It takes in whatever else is within the depth band: the ground at the foot, a plant, a wall behind or in front.
  The row of the face says so, in the table and in the CSV, with the square metres that are more than 30 cm from the
  surface of the face. For the wall alone, draw the area.

**Openings.** They come from two places:

- **Draw opening...** traces the outline of a door, a window or a gap on the face. This works with this plugin alone;
  *Remove the opening drawn*, in the table, takes one away.
- the doors, windows and other openings measured by [Architectural elements](architecture.md) in the same chunk are
  found by themselves, with the arch that closes them. An opening belongs to a face when its outer or inner outline
  is on the wall measured just beside it, so also between pilasters, beyond a step or where the wall bows. One clearly
  of another wall that the depth band also lets in, more than half a metre from what is beside it, is listed with its
  distance, **not subtracted**. The width is that of the nearer outline, so a splayed window is wider on the
  inner face. They are read from the project: that plugin need not be installed. With that plugin alone there is no
  net area, because it knows no wall face.

An opening partly outside the wall counts only for the part inside. Where two overlap (also the same window drawn and
measured) the common part is subtracted **once**, from the first. The notes of the table say both. A door that reaches
the ground, with no model below it, must be drawn or measured to be part of the gross area.

**When the chunk moves.** The openings and the area drawn are kept with their place on the wall: when the chunk is
moved or oriented again, and the elevation rebuilt, they are put back there. When that cannot be done - the scale
changed, the photos were aligned again - the opening is not subtracted and its row says to draw it again, and an area
drawn is refused until you do. An opening drawn on a face is always of that face: if the chunk moved away from its plane
it is still subtracted, with a note. An area or an opening drawn with an earlier version has no place of its own: it is
used as it is, and the table says so.

**Faces that overlap** (the same side built twice, two stretches one over the other) are named with how many square
metres they share: the sums of the wall are not changed, they count them twice.

The areas are refused when the chunk has **no scale**, or when the face was built before the chunk's georeference
changed. Openings of the other plugin made before that change are not subtracted, and the table names them. Every
opening is subtracted, however small, and the surface of the reveals is not added: price lists that say otherwise are applied to the
table by hand. Without an area drawn, the edge of the wall is known to about one pixel of the face. The areas are
measured again each time and are not kept in the project; only the openings drawn are.

## USM and their relationships

Draw the units on the face with the program's *Disegna US* (`unita_tipo` USM) and fill their fields. **Propose
relationships...** reads their geometry on the face (`v` upwards) and proposes:

| Relationship | Rule |
|---|---|
| **si appoggia a** (abuts) | a unit above another, touching it along at least **20 %** of its own width |
| **taglia** (cuts) | a unit whose outline interrupts a course of the stones of another: the line through the course's centres, within the other unit, enters the first. This rule needs the stones measured |
| **copre** (covers) | a unit above another (its lowest point not below the other's top) that runs along at least 90 % of the other's top and spans its whole width |
| **riempie** (fills) | a unit enclosed by another: within it, the other running along at least 90 % of its outline - an opening or a gap blocked inside a wall. The wall around it gets no other relationship to it |

For one pair the strongest relationship is proposed: *riempie*, then *taglia*, then *copre*, then *si appoggia a*.
Each comes with its evidence, for example *"USM 13 lies above USM 11, runs along 100 % of its top and spans its whole
width"*. The contact of *si appoggia a* is measured within the other unit's width.

The rules read shapes on the face. They cannot tell a cut from a straight joint where one unit abuts another, nor the
cut of a blocked opening from the opening itself: the cut, when you see one, is a unit of its own that you draw.

The dialog shows the proposals **unticked**. Only those you tick are kept, and **nothing is written without your
check**. **Save in PyArchInit** then, through the program's bridge:

- creates the US forms of the units that have none (with the fields drawn);
- adds the relationships both ways in PyArchInit's format, e.g. `[['Si appoggia a', '1', '1', 'Site']]` with its
  inverse *Gli si appoggia*;
- registers the face's drawings (the program's DXF and SVG) as media linked to those forms.

Saving again writes nothing twice.

In the example the two units, the coursed wall and the rubble lying on its whole top, gave the expected proposal:
*USM 2 copre USM 1*.

## Outputs

- **Plate...**: SVG and PDF at the most detailed standard scale at which the face fits an A3 sheet (or the scale you
  choose). It shows the orthophoto, stones, courses, USM with their numbers, section lines and spot heights, with
  bulge contours (smoothed over 5 cm) if you want them: the bulge is drawn at 45 % over the orthophoto and the
  contour step is chosen so that there are at most 12 levels over its range (the legend says the step). Only real
  courses are numbered. It has a scale bar and a title block with the face, the wall,
  the scale, the date and the measures.
- **Export all...**, into one folder:
  - the plate;
  - `_muratura.dxf`, with the layers **PIETRE, CORSI, USM, SEZIONI, BORDO, QUOTE** in the face's `(u, v)` metres;
  - the program's export of the face's drawings (DXF, SVG, PNG, the unfolded GeoPackage and the 3D one), with the table
    `pietre_misure` added beside `pietre`;
  - the CSV and Excel tables, the sections, the bulge raster, the comparisons and the wall's JSON.
- **Wall IFC...**: IFC 4.3, written by the program's IFC writer (the project's site and georeference; IFC4 with a
  program older than 2.2.0):
  - an **`IfcWall`** whose solid is the outline of a face (the wall's area drawn on it, else its bounds) extruded into
    the wall. Two plane faces are the two sides of one wall when they look within **15°** of opposite ways, lie less
    than **3 m** apart and have the wall between them: the model's slice at mid-height, between the two surfaces at
    that height, must meet nothing but them (an inner wall, a corridor, the cavity of a double wall refuse the pair;
    without a model, the two first rules decide). The thickness is then **measured** between the two surfaces, on a
    leaning or bulging wall as well. Every other face - a wall surveyed on one side, the sides of a tower or of one
    polygonal slice (its opposite sides are never the two faces of one wall) - makes an `IfcWall` of its own with the
    thickness you give; without it, the faces that need it are named. Since 0.2.0 two faces must also **run beside
    each other** to be paired, and the nearest one is taken;
  - on a **face along a traced wall**, **one `IfcWall` per stretch**, cut at the corners of the trace and joined by
    `IfcRelConnectsPathElements`. The slabs are not mitred: at a convex corner two slabs share a square of the
    thickness, at a re-entrant one that square is left out. The thickness is the one you give, or measured stretch by
    stretch against the nearest face looking the other way that runs beside the stretch;
  - **`PyArchInit_Masonry`**: lean, bulge p90, stones, courses, mortar share, the type line, the counts, the
    thickness and where it came from;
  - the USM as **`IfcBuildingElementPart`** (USERDEFINED, "USM") of the wall, with `PyArchInit_US` (the GlobalId is
    always the suite's; the `node_uuid` of the PyArchInit form, when the program has it, is the property `NodeUUID`),
    and the accepted relationships as `IfcRelConnectsElements`, each written once with a stable GlobalId.

  The example's IFC passes `ifcopenshell.validate` with no error.

  **In the IFC of the project** (0.3.0, program 2.2.0): every wall of the chunk goes into *File > Esporta > IFC del
  progetto (IFC 4.3)* (`ppg ifc-project`), in the `IfcBuilding` *Strutture* (a building or a tower in one of its own),
  with the same GlobalIds as the wall's own file. The slabs are registered as walls: Conservation's features adhere to
  them and Architecture's doors and windows void them. The USM parts stand for their units (the program writes no
  proxy of them). A wall surveyed on one side uses the thickness given at its last *Wall IFC...*; without one it is
  left out and the report says so. The property sets are now `PyArchInit_Masonry` and `PyArchInit_US` (`Pset_` is
  reserved by buildingSMART): a schedule built on older files needs the new names.
- **Open the face in QGIS**: a QGIS project in the face's coordinates (unfolded). It holds the orthophoto, the bulge
  with a diverging ramp, the drawings and the stones with their measures. The QGIS project of the plan also gets the
  stones' measures in 3D on the face's plane.
- *File > Export > From the plugins*: **Wall (IFC)** and **Plate of the face (PDF)**. The IFC exporter cannot ask a
  thickness: a wall
  whose thickness is not measured between two faces is refused there, and *Wall IFC...* in the pane asks it.

The plugin writes only under `<chunk data>/masonry/<wall>/<face>/` and in the folders you choose. The program's
elevations and drawings keep their formats.

## Command line

```
ppg plugin masonry face PROJECT "North wall" --line X1,Y1,X2,Y2 [--side X,Y] [--resolution 0.004]
ppg plugin masonry face PROJECT Tower --kind tower --slice 314.0 [--inside]      # or --circle X1,Y1,X2,Y2,X3,Y3
ppg plugin masonry face PROJECT Tower --kind tower --polygon 314.0 [--min-side 0.5]
ppg plugin masonry face PROJECT "Enclosure" --trace X1,Y1,X2,Y2,X3,Y3 [--side left|right] [--no-snap]   # program 2.0.0
ppg plugin masonry shape PROJECT "North wall" [FACE] [--sections Z1,Z2 --stations U1,U2] [--compare CHUNK]
ppg plugin masonry shape PROJECT Tower --axis [--heights Z1,Z2,Z3]
ppg plugin masonry stones PROJECT "North wall" [FACE] [--region "POLYGON((u v, ...))"] [--export FOLDER]
ppg plugin masonry classified PROJECT "North wall" [FACE] [--file DRAWING] [--plate plate.png] [--accept [--replace]]
    [--joint-cover 0.5] [--min-stone 0.05] [--pair-isolation 1.5] [--with-units] [--param KEY=VALUE ...]
ppg plugin masonry area PROJECT "North wall" [FACE] [--out areas.csv] [--json]
    [--opening "POLYGON((u v, ...))" [--name Window]] [--remove-opening NAME]
ppg plugin masonry usm PROJECT "North wall" [FACE] [--accept all|1,3] [--write --config config.cfg]
ppg plugin masonry plate|export PROJECT "North wall" [FACE] --out FOLDER [--scale 20]
ppg plugin masonry ifc PROJECT "North wall" --out wall.ifc [--thickness 0.6]
ppg plugin masonry list|remove PROJECT ["North wall" [FACE]] [--elevations]
```

## Limits

- The **shape** is measured on the face's elevation at its resolution, within its depth band. A wall leaning out of
  the band is cut short, and the summary says so.
- **Courses** are chains of stones side by side. Where the stones of two courses overlap by half their height (an
  irregular bond), they may join in one chain, which then fails the course test.
- The **mortar share** and the **type** depend on the stones drawn. Missing stones, at the ends of a face or where the
  orthophoto has gaps, raise the mortar share.
- The rule **taglia** needs the stones measured and a course interrupted. A cut that runs along a course without
  breaking it is not found.
- The **IFC wall** is a prism: the outline of one face extruded across the wall. The lean and the bulge are in its
  Pset, not in its shape. The developed face of a round tower does not make an IFC slab. On a wall traced on the plan
  the IFC has one slab per stretch, not mitred at the corners.
- A second surface, behind the face or in front of it, is set aside when it is more than 10 cm from the face and
  takes fewer cells than the face; a set-back closer than that is part of the face and shows in the bulge, and an
  obstacle that covers more of the face than the wall becomes the face: draw the face around it.
- Two arcs that lie on one circle cannot be told apart by geometry: a structure that shares the ring's circle (a
  collapsed stretch, a later wall on the same line) counts as ring in the circle and in the arc covered. A ground
  contour that runs along the ring within its band (a terrace, a wider foot) joins it too: that is the same geometry
  as a battered tower, so the radius at ground level may be the terrace's. Slice above the ground and the collapse.
- Two faces are paired into one IFC wall only where the model between them is solid at mid-height. A face not yet
  measured takes its surface from the elevation's relief; where the relief has no value at the sampled point the
  face's plane is used, and a heavily battered wall may be refused until **Shape** has run on it.
- Not done in 0.1.0: automatic USM, mortar joints drawn, dating, structural analysis, 3D stone solids, vaults and roofs
  (see [Architectural elements](architecture.md)).
