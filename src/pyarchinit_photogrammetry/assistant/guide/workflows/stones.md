# The stones of a site

The stone tool outlines every stone SAM 2.1 finds on an orthophoto or on the elevation of a wall
([Stone-by-stone drawing](../gui/drawing.md#stone-by-stone-drawing)). This page follows two real cases: the
collapsed structures of a site surveyed by drone, and the face of a tower. Each one gives the command line and the
settings of the dialog that were used.

## What you get

* the outline of each stone as a polygon, in the layer *Stones* of the orthophoto or of the elevation;
* the drawing as DXF (layer `PIETRE`), SVG at a scale or GeoJSON, for QGIS or a CAD program;
* on a wall, the stones measured by the *Masonry* plugin: sizes, courses, mortar share.

## What you need

* SAM 2.1, installed by the program (*Tools > Drawing > Segment Anything (SAM) > Install / update SAM 2.1...*).
* An orthophoto in metres: a drone orthomosaic, a close-range orthophoto of a detail, or an elevation of a wall
  ([Elevations](../gui/processing.md#elevations)).
* The areas to trace, drawn as polygons: units or drawn polygons in the program, or a GeoJSON or GeoPackage for the
  command line, in the coordinates of the orthophoto.

## Example 1: collapsed structures from a drone survey (Wadi Yunus, Oman)

A slope with stone structures collapsed into heaps and spreads, surveyed by drone: a general orthophoto at
1.09 cm/px.

### 1. The areas

The archaeologist drew the areas of the structures on the orthophoto: 17 areas of stones, and the slag areas, which
stay areas only (slag is not drawn stone by stone).

![The areas, the stones (yellow) and the slag areas (red) in QGIS](../img/workflows/stones-wadi-yunus-areas.jpg)

### 2. The stones on the general orthophoto

Tiles of 384 pixels at the pixel of the orthophoto, 48 points per side, quality 0.7, stability 0.85, stones between
8 cm and 1 m, solidity 0.75, and only the stones with their centre in an area.

From the command line, with the areas in a GeoPackage:

```bash
ppg stones orthophoto.tif --out stones.geojson --method tiles --min-size 0.08 --max-size 1.0 \
    --tile 384 --points-per-side 48 --iou 0.7 --stability 0.85 --min-solidity 0.75 \
    --area areas.gpkg --area-layer areas --max-green 0.03
```

One run per area (a GeoJSON with one polygon each) gives one drawing per structure.

From the interface: select the polygon of the area, choose **Stones** from the menu of **SAM**, drag a box around
it. In the dialog: *Smallest stone* 0.08, *Largest stone* 1.0, *Method* Tiles, *Remove plants* ticked with
*Green threshold* 0.03, *Only the stones with their centre in the selected polygon* ticked; under *Advanced* every
field empty (the pixel of the orthophoto, tiles of 384, 48 points, 0.7 and 0.85), *Minimum solidity* 0.75.

### 3. The plants

On a dry slope SAM outlines bushes and tufts of grass as well as stones. The green filter (mean excess green above
0.03) removed 71 outlines of plants and no stone.

### 4. Two structures in detail

Two areas were photographed again from close range and their orthophotos resampled to 3 mm/px. Structures 22-24
(area 2) gave 2,864 stones against 1,043 on the general orthophoto at 1.09 cm/px; structure 16 (area 8) gave
1,756 against 726: about 2.4 to 2.75 times. The small stones of the heaps appear only at the finer pixel.

```bash
ppg stones detail.tif --out detail_stones.geojson --method tiles --resolution 0.003 \
    --min-size 0.08 --max-size 1.0 --max-green 0.03
```

In the dialog: the same values, with *Pixel (m/px)* 0.003 under *Advanced*.

![Structure 16 at 3 mm/px: the orthophoto (left) and the stones (right)](../img/workflows/stones-wadi-yunus-structure.jpg)

![Structures 22-24 at 3 mm/px: the orthophoto (left) and the stones (right)](../img/workflows/stones-wadi-yunus-three-structures.jpg)

### 5. The result

18,577 stones in 17 areas, the two detailed structures included, as GeoJSON for QGIS and as DXF.

To check by hand: stones in deep shadow (SAM follows the shadow or misses the stone) and pebbles on gravel taken as
stones. Delete the wrong ones with *Select* and ++delete++; draw the missing ones by hand.

## Example 2: the face of a tower (Khutm, Oman)

An oval tower with a battered face, ruined at the top and collapsed at the foot, surveyed by drone. The face was
unrolled as a cylindrical elevation ([Elevations](../gui/processing.md#elevations)); the stones are traced on that elevation,
in metres along and up the wall.

### 1. The settings

The elevation was read at 5 mm/px, with stones between 10 cm and 1.2 m, with the one-image method at *Normal*
thoroughness: on an elevation larger than 1024 pixels that method scans tiles of 1024 pixels and joins the stones
cut by their seams (32 tiles here). 1,095 stones in about four minutes.

From the command line:

```bash
ppg stones tower.ppg --elevation "Outer face" --out face_stones.dxf --method merge --thoroughness normale \
    --resolution 0.005 --min-size 0.1 --max-size 1.2
```

From the interface: show the elevation, choose **Stones** from the menu of **SAM**, drag a box over the face. In the
dialog: *Smallest stone* 0.1, *Largest stone* 1.2, *Method* One image, *Thoroughness* Normal, *Remove plants*
not ticked; under *Advanced* *Pixel (m/px)* 0.005.

![Stones on the elevation of the tower (yellow), the wall area for the mortar (cyan) and the courses (red), from the Masonry plugin](../img/workflows/stones-khutm-elevation.jpg)

### 2. Memory

The first attempt, at *High* thoroughness and 1.25 cm/px on the whole elevation, filled the memory of the Apple GPU:
the swap grew to 10.6 GB, then SAM stopped with *MPS out of memory*. *High* also scans crops of every image. On a
large elevation use *Normal*, or the *Tiles* method, whose memory is that of one tile of 384 pixels (the tiles were
added after this survey).

### 3. What is missing

The small rubble at the foot of the tower is not found. The mortar share measured by *Masonry* therefore depends on
the wall area drawn: from 24 % to 42 % on this face. Draw the area of the face where the stones were found, or trace
the rubble by hand.

## Pitfalls

* **The pixel decides**: halving the pixel finds more small stones and takes about four times the tiles.
* **Plants**: tick *Remove plants* on drone orthophotos with bushes; leave it off on walls with green stones or
  lichens.
* **Large stones on fine pixels**: the tile grows by itself to twice the largest stone; a larger tile is slower
  and uses more memory than one of 384 pixels.
* **Memory**: on a large raster prefer *Tiles*; *High* and *Maximum* thoroughness are for small boxes.
