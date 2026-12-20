# Printing a view to scale

**Print view...** puts what you see on a sheet: the view, a frame with its metric references and a title block. The result
is called a **plate**. It is a PDF, or a PNG image, to put in a report or in a restoration file, to give to a client, to
measure with a ruler.

It is for those who have a survey and want a drawing to scale without going through another program: archaeologists,
conservators, architecture practices. You can print the plan (orthophoto, DEM and the other rasters), the elevations and
the sections, the 3D view, with the layers and the drawings on at that moment. The view and the project do not change.

## The first plate in five steps

1. Open the view to print and frame what you need. Turn on the layers you want on the plate, turn off the others.
2. *File > Print view...* (++ctrl+p++). The command is also in the tool columns of the two views and in the right click on
   the view. In the 3D view a right click opens the menu, a right drag moves the scene. The menu does not open while you
   draw, measure or select.
3. Choose **Size** and **Orientation**. The program proposes the scale; the preview shows the whole plate. Drag it to move
   the area.
4. In the **Title block** write title, author, institution, and add the logos.
5. **Save PDF...**, **Save PNG...**, or **Add to the plates** to keep it in the project.

![The Print view window](../img/gui/print-window.png)

## Scale and paper

The scale proposed is the largest of the list (1:10, 1:20, 1:25, 1:50, 1:100, 1:200, 1:250, 1:500, 1:1000, 1:2000, 1:5000 and on) that holds on
the sheet all that the view shows. You can choose another or type it, `1:75` for example. The wheel over the preview
changes it too. **Fit** goes back to the scale proposed and centres the area again.

The ratio written on the plate is the true one: a metre measured on the sheet at 1:50 is 2 cm long.

The scale proposed for an area in plan, with the sheet in landscape and an ordinary title block:

| Area | A4 | A3 | A2 | A1 | A0 |
| --- | --- | --- | --- | --- | --- |
| 5 x 4 m | 1:50 | 1:20 | 1:20 | 1:10 | 1:10 |
| 10 x 7 m | 1:50 | 1:50 | 1:25 | 1:20 | 1:10 |
| 20 x 15 m | 1:100 | 1:100 | 1:50 | 1:50 | 1:25 |
| 50 x 35 m | 1:250 | 1:200 | 1:200 | 1:100 | 1:50 |
| 100 x 70 m | 1:500 | 1:500 | 1:250 | 1:200 | 1:100 |
| 200 x 150 m | 1:1000 | 1:1000 | 1:500 | 1:500 | 1:250 |
| 500 x 350 m | 1:5000 | 1:2000 | 1:2000 | 1:1000 | 1:500 |

A taller title block (a long title, a legend) leaves less room for the view, and the scale may go down a step.

## What the plate says about itself

![A plan with grid, legend and north](../img/gui/print-plan.jpg)

* **Scale**: the ratio, the size of the paper and a scale bar.
* **Grid**: crosses at a regular distance, in round metres. The values are on the frame: east (E) above and below, north
  (N) at the sides. The tick **Grid** takes it away.
* **North**: the arrow shows the **grid north** (*grid N*), the direction of the north-south lines of the coordinate
  system. It is not true north: between the two there is a small angle, which changes from place to place and in UTM can
  reach a few degrees. The plate uses the grid one because it is the north of the crosses and of the coordinates written.
  If the plan does not have north at the top, the arrow is turned.
* **Coordinate system**: the name and the EPSG code of the survey.
* **Heights above**: what the heights refer to (a geoid, the ellipsoid, sea level). If the system of the survey says it,
  the program proposes it; otherwise write it yourself, if you know it. An empty field is not shown.

A survey in a local system has no known north: the tick **North** is off and the line below says why.

### Legend of the colours

When the colours are values (a DEM, the slope, an index, the classes of a zoning, the cloud coloured by height) the plate
has the **Legend of the colours**. Its limits are those of the view. If there are too many classes for the room there is,
the window says how many are left out: try a larger sheet. An orthophoto has no legend.

### Legend of the drawings

![A plan with the legend of its drawings](../img/gui/print-drawings.jpg)

The tick **Legend of the drawings** puts a band above the title block that explains what is drawn on the view:

* the **stratigraphic units**, grouped by type, with their number and the definition of their record, if there is one;
* the **areas** and the **lines**, by layer or by kind: contours, sections, break lines;
* the **points**: markers and control points, check points, heights, finds;
* the **states of the restoration** on an elevation, when they are drawn.

Only what is inside the frame is there, with the colours, the strokes and the hatches of the view. Move the area or change the
scale, and the legend follows. A layer that is off is not there.

Under the tick you choose which groups to show and you can write another title; an empty title takes no room. The program
remembers the tick and the groups.

The band takes at most about a quarter of the height of the sheet, and the text never gets smaller. When the entries are too many the
plate says how many are missing (*and 34 more units*) and the window tells you: try a larger sheet or take a group away.

Names of layers that you typed are printed as you wrote them. The names of people in the records are never printed.

## Elevations and sections

![An elevation with the heights at its sides](../img/gui/print-elevation.jpg)

The heights are written at the sides, the distances along the wall below. There is no north arrow. The drawings of the
elevation that are on in the view go on the plate too. For a plate with the states of a restoration there is also the
[Restoration elevation](../plugins/conservation.md#restoration-elevations) of the *Conservation* plugin.

![An elevation with the states of a restoration](../img/gui/print-states.jpg)

In the [legend of the drawings](#legend-of-the-drawings) the parts restored and the parts lost drawn with *Conservation* have
their names. The original parts and the hypothesis are there only when a layer of the view draws them.

## The 3D view

![An oblique 3D view, to scale on the plane of the view](../img/gui/print-3d.jpg)

What the plate can say depends on how you look at the model. To have a scale, first turn on the
[orthographic projection](view3d.md#orthographic-projection) (key ++o++).

| View | What the plate has |
| --- | --- |
| Orthographic, **from above** | it is a plan: grid, north, scale |
| Orthographic, **level** (front, side) | it is an elevation: heights at the sides, distances below, scale |
| Orthographic, **oblique** (an axonometric view) | ratio and bar, with the note "to scale on the plane of the view" |
| **Perspective** | no scale: the plate says "perspective view, not to scale" |

* In an oblique view you can measure only what is parallel to the screen. A sloping plane looks shorter than it is.
* In perspective near things are larger than far ones: no ratio would be true.
* With the **vertical exaggeration** a side or oblique view is not to scale. The plate says so, and the subtitle proposed
  gives the factor. From above the scale is still right.
* The window proposes a title that says where you look from: *View from above*, *View from the south*,
  *Axonometric view*, *Perspective*. If the north is not known, from the side it writes *Side view*. You can change it.
* **Markers and scale bars** puts them on the plate or takes them off without changing the view.

## Hiding the coordinates

**Hide the coordinates** is for a plate that goes around when the place must not be known.

What it does:

* it takes away the coordinate system and the values of the grid; the crosses stay, moved, and serve only to measure;
* it writes the heights of an elevation and of the legend from 0, not the true ones;
* it takes away the labels of the spot heights;
* in the file there are only the title and the name of the program: no author, paths or position. This holds for every
  plate.

What it does **not** do:

* it does not change the texts you wrote: title, subtitle, names of the units and of the markers. Read them again;
* it does not change the image: a known road or building gives the place away;
* it does not take the position out of the project. The project keeps it also for the plates that hide it: give away the
  PDF, not the project;
* it does not touch the other pages of the [report](#in-the-processing-report), which give the system and the coordinates.

## Resolution

**Resolution** says how many dots per inch the printed image has: 300 up to A2, 200 for A1 and A0, which are looked at from
farther away. You can choose 150, 200 or 300. Texts, frame and grid of the PDF are vectors, always sharp.

The program cannot add detail that the raster does not have. When at that scale the raster has fewer dots than those
asked for, the window says so:

* from 150 dots per inch up it is only information: the print is good;
* below 150 it is a **warning**: its pixels will be seen. The window says from which scale it is sharp: use that one (1:100
  instead of 1:50, for example), or make the orthophoto again at a higher resolution, if the photos allow it.

## Title block and logos

Title, subtitle and date are proposed and can be rewritten. An empty field takes no room. **Language of the plate** chooses
Italian or English, whatever the language of the program.

There can be three logos at most, in JPEG, PNG or WebP; an SVG must be converted first. A copy is made of them without the
hidden data of the file. Click a logo to take it away. The project remembers author, institution, logos, language and size
for the next plate. If the project was never saved, the logos are kept once you save it: they are in a folder beside the
project.

## The plates of the project

![The plates of the project](../img/gui/print-plates.png)

**Add to the plates** keeps the plate in the project. The tab **Plates of the project** lists them: you can change their
order (**Up**, **Down**), their name (**Rename...**), take them away (**Remove...**).

A plate is a document of the day it was made. If you then make the orthophoto again or change a drawing, the plate stays as
it was. To have an up-to-date one, make another.

**Save this one as PDF...** saves one. **Save all in one PDF...** puts them in a single file, in the order of the list,
each on its own paper. If the file of a plate is missing or broken, the window names the
plate and offers **Save the others**.

Below the list there may be "2 plates this version cannot read.": plates that are broken, or made with a newer version of
the program. They are not shown nor printed, but they stay in the project: nothing deletes them.

Their images are in the folder `tavole`, among the files of the project: if you move the project, take those too. The
plates stay when you save the project.

### In the processing report

![The tick Plates in the window of the report](../img/gui/print-report.png)

With the tick **Plates**, [*File > Export > PDF report...*](exports.md#pdf-report) adds them after the last page, each on
its own paper. They are all the plates of the project, also when the report is of one chunk. *File > Generate HTML
report...* shows a reduced image of each with its name. A plate whose file is missing or cannot be read is left
out, and the report says so. It also says when the file of a logo is gone: that plate is there, without the logo.

The HTML reports written by the batch processing and by *Complete processing* have no plates: make them from the *File* menu.

!!! warning "Hidden coordinates"
    The report gives the coordinate system and the coordinates of the survey. If a plate hides them, do not give it away
    inside the report: save it on its own. The window of the PDF report reminds you; the HTML one asks whether to put the
    plates in.

## Printing on paper

Print at **100 %**, that is with the option *Actual size*, never with *Fit to page*: a reduced sheet is no longer to scale.
The PDF asks this of the program that opens it, but not all of them listen. The paper in the printer must be that of the
plate.

A whole report printed on A4 **cuts** the plates on A3 and larger. Print those pages on their own, on their paper, or save
the plates apart with **Save all in one PDF...**.

Then measure the scale bar with a ruler. At 1:50 the part that is 1 m long must be 20 mm. If it is not, the printer has
reduced the sheet: the bar still tells the truth, the ratio written does not.

## Limits

* A perspective view never has a scale.
* A chunk without a scale (no scale bar, no marker with coordinates) is printed only not to scale.
* An elevation of a survey in feet, in degrees or in Web Mercator is not printed to scale. Take the chunk to a metric
  system, UTM for example, and make the elevation again. A plan instead is printed to scale: feet and degrees are turned
  into metres.
* With coordinates in degrees a very wide plan is not to scale everywhere: the window says so and proposes a ratio.
* The 3D view has no legend of its drawings.
* Texts in Chinese, Japanese or Arabic and emoji are not drawn rightly in the legend and in the title block.
* The legend does not know when a drawing is wholly covered by another one: it names both.
* The colours of the units repeat when there are many: the number on the drawing tells them apart.
* The drawings are part of the image, not separate lines in the PDF. For a vector drawing there are the DXF exports.
* The elements of the page have fixed places. For a free layout take the orthophoto to QGIS.
