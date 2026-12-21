# Anomaly map

The *Anomaly map* plugin brings together what the other prospection plugins have found and shows where it agrees.
It takes Sentinel-2 crop marks, magnetometry, resistivity, GPR and the relative relief of the DEM, and puts them on
one grid. For each cell and each target (a buried **wall** or a **ditch**) it counts the sources that see something
unusual there, out of those that cover the cell. Where at least two independent sources agree, the cells become an
**anomaly**: a polygon with its concordance, its sources and, when there are boreholes, whether they confirm it.

**Video** - *An anomaly map from several sources* (0:34)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-anomalies.jpg" src="https://ppg-video.pyarchinit.com/pl-anomalies.mp4" width="100%"></video>

One source alone is often wrong. A modern road shows as a crop mark, an iron nail as a magnetic dipole, a
field boundary as an edge. Two sources that see the same thing in the same place, by different physics, are much
harder to fool. The map does not replace reading each source. It points to where reading them together is most
worth it, and it tells how well this held where boreholes were drilled.

This page describes version 0.1.0 of the plugin, which needs pyarchinit-photogrammetry 2.2.0 or later (the
register of the layers). Its README and source code are in the
[plugin repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/anomalies).

## In short

1. A chunk in a reference system on the Earth: a UTM zone or a national grid, not a local frame.
2. The evidence layers in the register of the layers. To get them:
   * make a crop-mark map with [Sentinel-2](sentinel2.md);
   * place a grid with [Geophysics](geophysics.md);
   * compute the relative relief with [Terrain](terrain.md).

   Each plugin publishes its layers there by itself.
3. Optional: the boreholes of [Geoarchaeology](geoarchaeology.md), with the units flagged as archaeological. A mask,
   such as the deposition of [Landscape](landscape.md).
4. Open the *Anomalies* pane (*Plugin > Anomaly map*). The evidence layers are listed, all ticked. Choose the
   targets, the thresholds, the area and the masks.
5. Click *Compute the anomaly map*. The anomalies fill the table and are drawn on the view, in the layer
   *Anomalie concordanti*.
6. Read the check with the boreholes, export the GeoPackage, or open the concordance from the register.

## What it reads { #inputs }

The plugin never opens another plugin's files on its own. It reads the **register of the layers** of the chunk (see
[Plugins](../plugins.md)), where each plugin declares its rasters and what they mean. A record's `role` says what the
anomaly map can do with it:

| Role | Who publishes it | What the map does with it |
|---|---|---|
| `evidence` | Sentinel-2 (crop-mark maps), Geophysics (placed grids, one record per GPR slice), Terrain (relative relief) | a source of the map: its `evidence` block says what it measures, how to read it, its signs over a wall and over a ditch, its group, its reliability and its positional uncertainty |
| `mask` | Landscape (`dz`, the deposition of a simulation) | the cells where the value is over 0.5 m are left out: what lies there is buried too deep for a surface prospection |
| `validation` | Geoarchaeology (the boreholes) | the points the anomalies are checked against |
| `derived` | the anomaly map itself (its concordance) | never read back as evidence: the map does not feed on itself |

The program's own **thermal anomalies** and **multispectral indices** are offered too, unticked. They have no
evidence block, so the plugin gives them one: raw values, sign 0 for both targets (any deviation counts), and one
group for the thermal and one for the multispectral indices.

A layer in a **local frame** (survey metres, a geophysical grid not yet placed) cannot be put on the chunk's grid.
It is left out, and the notes of the run say so.

## The method { #method }

### One score per source

Each source is turned into a **score**, on its own grid, before anything is combined.

* A crop-mark map from Sentinel-2 is already a score and is taken as it is.
* Any other layer first has its **background** taken away: the slow variation of the field, the geology, the
  slope. This is a Gaussian of a few metres (5 m for geophysics, 10 m for other raw values; none for the relative
  relief, which is already relative). A layer can ask for a median instead, which also removes a sharp step such as
  a field boundary.
* What is left is divided by its spread. The spread is measured robustly, as 1.4826 times the median absolute
  deviation, so a few strong anomalies do not hide themselves. This **z-score** reads "how many typical deviations
  away from its surroundings". It is the same convention Sentinel-2 uses.
* Two cells along every border, and around every gap, are dropped: the background is not reliable there.

### Seeing a target

A **sign** for each target says which way the source should move over a wall and over a ditch:

| Quantity | Wall | Ditch |
|---|---|---|
| crop mark (NDVI, NDRE, NDMI z) | -1 (weaker crop) | +1 (greener crop) |
| magnetometry | 0 (dipole or negative stone) | +1 (enhanced fill) |
| resistivity | +1 | -1 |
| GPR amplitude | +1 | 0 |
| EM conductivity | -1 | +1 |
| relative relief | +1 (bank, rubble) | -1 |

Sign 0 means either direction counts (the absolute value). A source **sees** a target where its signed score
reaches the threshold, **z >= 2** by default.

* A lone cell over the threshold is a spike, not a feature, and is ignored.
* What a source sees is widened by its **tolerance**: its positional uncertainty, and at least half its cell. That
  is 5 m for Sentinel-2, about half a metre for a placed geophysical grid, and a quarter of a metre for the relief
  of a 0.25 m DEM. A 10 m pixel refined to a finer grid gains no detail, and its tolerance stays large.

### One vote per group

Layers of one **group** count as one source, the maximum of them. A group is, for example, the indices of one
Sentinel-2 period, or the slices of one GPR survey. Without this, three indices of one date would outvote one
magnetometry survey.

### Concordance

On a common grid, in the system of the chunk, with the finest cell of the sources (at most 4000 cells on the longer
side), each cell and each target gets two numbers:

* **n**, the number of groups that see the target there;
* **C**, the **concordance**: the share of the groups that see it, out of those that cover the cell, weighted by
  each group's weight and reliability. C = 1 means every source that could see something does.

A cell is anomalous when **n >= 2** and **C >= 0.5**. Both numbers can be changed. The n rule matters most where
only one source covers the cell: there C is 1 from a single vote.

The anomalous cells that touch become one polygon. The polygon is slightly smoothed, and polygons under **4 m²**
are dropped.

## Step by step in the program { #program }

### The pane

*Plugin > Anomaly map* opens the *Anomalies* pane, a dock on the right. From top to bottom:

1. **Evidence layers.** The register's evidence layers, all ticked; the program's thermal and multispectral rasters
   unticked. Hover over a layer for its id, quantity and group.
2. **Per-layer settings.** One row per layer, for overriding:
   * its own z threshold ("common": the one below);
   * its weight (1 by default);
   * its tolerance in metres ("the layer's": the value the publishing plugin gave);
   * its signs over a wall and over a ditch.

   The values are kept with the map.
3. **Targets and thresholds.**
   * *Walls*, *Ditches*.
   * *Least z per source* (2.0), *Least concordance C* (0.5), *At least agreeing sources* (2), *Least area (m²)* (4).
   * *Cell (m)*: automatic, the finest source's.
   * *Area*: the union of the chosen layers, the extent of the DEM or orthophoto, or a polygon you drew on the plan.
   * *Boreholes*: the validation layer.
   * *Borehole depth (m)*: "from the register" by default, see [The check with the boreholes](#boreholes).
4. **Masks.** The mask layers, all ticked.
5. **Compute the anomaly map.** The map is computed in the background, with the progress bar. When it is done it is
   added to the project and its polygons are drawn on the view.
6. **Maps.** The maps made, newest last:
   * a table of the anomalies of the chosen map: id, target, area, highest C, sources, nearby boreholes, check;
   * below it, the confusion table, the per-source table, the notes, and a table of the boreholes;
   * *Show on the view*, *Export GeoPackage...* and *Delete*;
   * *Publish on the web site*: see [On the web site](#site).

If a layer has changed since a map was made (republished on another file), the pane says so: compute the map again.

### On the view and in the project tree

The polygons go into the layer **Anomalie concordanti** of the plan view: red for walls, blue for ditches. Click
one to read its attributes. Under the chunk, the *Workspace* has an *Anomaly map* node with one item per map:

* a double click shows it;
* the context menu shows, exports or deletes it.

The concordance itself is in the register as a `derived` layer, one per target. The program's own layer list shows
it over the orthophoto with its colour ramp.

## The check with the boreholes { #boreholes }

The boreholes come from Geoarchaeology's validation layer, one point per borehole. A borehole is **positive** when
it meets a unit flagged archaeological within the borehole depth, **negative** when its log covers that depth and
meets none, and **unknown** otherwise.

* With "from the register", the depth is the one Geoarchaeology used (2 m by default), and its outcome is taken as
  it is.
* With another depth:
  * a unit within that depth makes the borehole positive;
  * the borehole is negative only when you look no deeper than Geoarchaeology did and it said negative;
  * anything else is unknown. A unit met deeper does not prove the log has no gap above it.

A borehole is **predicted** positive when it lies inside an anomaly, or within 2 m plus the anomaly's tolerance.
The pane gives:

* the **confusion table**: true and false positives, false and true negatives, precision and recall, and how many
  boreholes counted. Unknown boreholes, and boreholes off the map, are left out and named in the notes;
* the same table for **each source alone**. It shows which sources earn their weight;
* per anomaly, the boreholes near it and its check: *confirmed*, *contradicted* or *untested*;
* per borehole, its outcome, the distance to the nearest anomaly, C and n at its place, and the groups that see
  something there.

!!! warning "Few and biased"
    With fewer than ten boreholes the table says little, and the pane warns you. Boreholes are usually drilled on
    anomalies, not at random, so the sample is biased and the precision looks better than it is.

The boreholes' coordinates are moved into the chunk's system. They can be in any system the validation layer names
(longitude and latitude when it names none). A validation layer in a local frame is not checked, and the notes say
so.

## On the web site { #site }

!!! danger "Le anomalie mostrano siti non scavati: pubblicarle può favorire scavi clandestini."
    (The anomalies show unexcavated sites: publishing them can help illicit digging.)

    Nothing of the anomaly map goes on the web site of the survey by default: not the polygons, not the
    concordance. Ticking *Publish on the web site* shows this warning, and the map is published only if you confirm.
    Unticking it takes it off again.

## From the command line { #cli }

The same steps with `ppg plugin anomalies WHAT PROJECT ...`. The commands work on the active chunk (`--chunk LABEL`
for another one) and save the project when they change it.

```bash
ppg plugin anomalies layers scavo.ppg
ppg plugin anomalies run scavo.ppg
ppg plugin anomalies run scavo.ppg --layers sentinel2:cropmarks_NDVI_2023_summer_50m_chunk,geophysics:mag1 --n 2
ppg plugin anomalies run scavo.ppg --targets ditch --z 2.5 --area products --masks none --depth 3
ppg plugin anomalies list scavo.ppg
ppg plugin anomalies export scavo.ppg run-1 anomalie.gpkg
ppg plugin anomalies site scavo.ppg run-1 on --yes
ppg plugin anomalies remove scavo.ppg run-1
```

| Command | Options |
|---|---|
| `layers PROJECT` | the evidence, mask and validation layers of the register, with their groups |
| `run PROJECT` | `--layers` ids (all the published evidence layers); `--z` (2.0), `--c` (0.5), `--n` (2), `--cell` m, `--min-area` m² (4), `--targets wall,ditch`; `--area union`, `products`, `drawing:<id>` or `x0,y0,x1,y1`; `--masks` ids or `none` (all); `--validation` id, `auto` or `none`; `--depth` m (the validation layer's). Prints the map as JSON |
| `list PROJECT` | the maps, their anomalies and whether they are on the web site |
| `export PROJECT RUN PATH` | the anomalies of a map into a GeoPackage |
| `site PROJECT RUN on\|off` | `on` prints the warning and publishes only with `--yes` |
| `remove PROJECT RUN` | deletes a map, its files and its layers in the register |

## Files written { #files }

Everything goes into the folder of the chunk, under `<project>.ppg.files/chunk_<n>/anomalies/run-<n>/`:

* `concordance.tif`: C, band 1 walls, band 2 ditches (float32, empty where no source covers);
* `count.tif`: n, the agreeing groups, per target (uint8);
* `support.tif`: the groups covering each cell (uint8);
* `sources.tif`: which groups agree, one bit per group, per target (uint16). The meaning of each bit is in the
  map's record;
* `anomalies.gpkg`: the polygons, table `anomalies`. Its fields are `id`, `target`, `area_m2`, `c_max`, `c_mean`,
  `n_sources`, `sources`, `boreholes`, `check`, `tolerance_m`, and `z_<group>` (the mean evidence of each group
  inside the polygon);
* `boreholes.json`: the check with the boreholes, in full.

The map's record (its thresholds, per-layer settings, inputs with their state, groups, notes and check) is kept in
the project.

## Limits { #limits }

* **It is only as good as its sources.** A source wrongly placed, or with the wrong sign, adds noise; a source that
  misses a feature removes a vote. Check the per-source table, and the sign table above.
* **Correlated sources.** Two layers derived from the same measurement are not independent. Put them in one group,
  or the map will agree with itself.
* **Coarse sources.** A 10 m crop mark with a 5 m tolerance makes a wide band. Where it meets a noisy fine source,
  small blobs can appear beside a real feature. The minimum area and the per-layer threshold keep them down.
* **A surface prospection.** What lies under deep deposits is masked or missed, and the boreholes are judged only
  within the chosen depth.
* **Grid size.** At most 4000 cells on the longer side: over a large area the cell grows, and so does what one cell
  averages.
