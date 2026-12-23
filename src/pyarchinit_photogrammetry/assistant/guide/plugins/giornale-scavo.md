# Giornale di Scavo

The *Giornale di Scavo* plugin brings into the project the points surveyed in RTK with the app Giornale di
Scavo ("excavation journal"), for iPhone and Android: the targets that georeference the model, the spot
heights, the finds and the outlines of the stratigraphic units. It reads the ZIP the app exports for a
site, with no CSV and no columns to pair: each point goes to its place by the type chosen in the app,
brought from the antenna to the ground and into the reference system of the chunk. The unit forms of the
same ZIP, with their relationships, go into PyArchInit.

This page describes version 0.2.0 of the plugin, which needs pyarchinit-photogrammetry 2.5.5 or later.
Its README and source code are in the
[plugin repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/giornale-scavo).

<figure markdown="span">
  ![The table of the points of a site before the import](../img/plugins/giornale-scavo/table.png)
  <figcaption>The table of <em>Plugins > Giornale di Scavo > Import a site...</em> with a test site: five
  targets, one of them a check point, two heights, a find, the four vertices of the outline of unit 13 and
  a point taken with the GPS of the phone, left out.</figcaption>
</figure>

## In short

1. In the app give each point its type and, to the targets, the printed ID; then export the site as a ZIP.
2. In the program open the project and align the photos.
3. *Workflow > Markers and references > Detect coded markers...*, with the type of the targets printed.
4. *Plugins > Giornale di Scavo > Import a site...* and choose the ZIP.
5. Check the table, then *Import*: the model is georeferenced on the targets.

## What it does

| Point in the app | In the project |
|---|---|
| Target | the coordinates of the marker with the same printed ID, else with the same name; a control or a check point |
| Height | a 3D point in the layer *Survey: heights* |
| Find | a 3D point in the layer *Survey: finds* |
| Unit outline | a polygon of the unit, its vertices in the order they were surveyed; type, area and definition come from its form |
| Unit form | a form of PyArchInit, with its relationships: only when you ask ([Unit forms](#forms)) |
| Other | a 3D point in the layer *Survey: other points* |

The 3D points are [free drawings](../gui/drawing.md): they show on the plan and on the model, and carry
their unit, note, kind of fix, accuracies, satellites, date and the system of the survey.

## Before you start { #before }

* **The plugin**, installed from the program: see [Plugin guides](guides.md#install).
* **The ZIP of the site**, exported by the app. The plugin only reads it.
* **Printed targets**, to georeference the model: *Workflow > Markers and references > Print target
  sheets...*. At least three control targets are needed, well spread; one more, as a check point, measures
  the error.

!!! warning "The IDs must exist in the type of target"
    Each type of target has a fixed number of codes. `aruco_4x4_50`, the default, goes from 0 to 49: there
    is no target 101. For higher numbers print a larger type, such as `circular_12bit` (1 to 161, the same
    as Metashape's) or `aruco_4x4_250` (0 to 249), and choose the same type when you detect the markers
    ([Coded targets](../gui/photos-markers.md#coded-targets)).

## Step by step { #steps }

### 1. In the app { #app }

Choose the type of each point. For a target write the printed ID and say whether it is a control or a check
point; for heights, finds and outlines write the number of the unit. Survey an outline by walking around the
unit: it is closed in the order in which you take the points.

### 2. The table { #table }

| Column | What it shows |
|---|---|
| *Point* | the name; the tick says whether it is imported |
| *Type* | what the point is: it can be changed |
| *Target ID* | the printed ID: it can be written or corrected |
| *Unit* | the number of the unit: it can be written or corrected |
| *Outline* | for an outline point, which outline of the unit it belongs to ([Several outlines](#outlines)) |
| *Check* | the target measures the error and takes no part in the georeference |
| *Fix*, *Accuracy* | the quality of the position, in plan and in height |
| *Note* | the note written in the app |
| *Goes to* | where the point will go; for a target already found, the marker and in how many photos it is seen |

The changes hold for the import: the ZIP stays as it is. Below the table the program says in which system
the points arrive, or what must be corrected before the import.

* **Points left out.** Those that are not *RTK Fix* - an *RTK Float*, the GPS of the phone - start without a
  tick: their accuracy goes from decimetres to metres. Tick them if you need them all the same.
* **Points without a type.** A site exported by a version of the app that had no types yet is read too: the
  type is proposed from the name (`T1`, `Q1`, `R1`, `US12_1`) or from the note. Check it.

### 3. Targets and georeference { #targets }

The targets go to the markers, and the program updates the georeference if the photos are aligned. For a
target that has no marker yet the plugin makes one with its coordinates. To complete it:

* detect the markers in the photos and **import the same ZIP again**: the coordinates go to the markers
  found;
* or place the marker by hand on the photos ([Photos and markers](../gui/photos-markers.md)).

After the import check the errors of the markers in the reference pane: a target taken for another shows an
error much larger than the others.

### 4. Several outlines of one unit { #outlines }

In the ZIP an outline is a series of points with the same unit number: two separate outlines of one unit
cannot be told apart. Write 1 in the column *Outline* for the points of the first, 2 for those of the
second. Each outline needs at least three points. An outline that crosses itself is imported and reported at
the end: usually a vertex was surveyed out of order.

### 5. Importing again { #again }

The same site, exported again after more survey, adds the new points and updates those already imported,
with no doubles. A point renamed or corrected in the app is still the same point. The fields you added by
hand to the drawings and the units stay; the coordinates and the survey data go back to those of the app. A
point deleted in the app is not removed from the project.

## Unit forms into PyArchInit { #forms }

*Plugins > Giornale di Scavo > Unit forms into PyArchInit...* writes the forms of the ZIP into the database the
program is connected to (*PyArchInit* pane). It is a step of its own: importing the points does not touch the
database.

<figure markdown="span">
  ![The unit forms of a site before they are written into PyArchInit](../img/plugins/giornale-scavo/forms.png)
  <figcaption>The two forms of the test site, both new, with their relationship.</figcaption>
</figure>

1. Check the **site**: the program proposes that of the project, else the name of the site in the app. If it is
   not in PyArchInit, the line below the table says that it will be created.
2. Write the **area** of the forms that have none in the app. If the site already has a single unit with that
   number, its area is used.
3. Take the tick away from the forms you do not want, then *Write into PyArchInit*.

* **What is already in PyArchInit is never changed.** A form already there stays as it is; with *Complete the
  empty fields of the forms already there* the plugin fills only the empty fields.
* **The relationships** go into both forms: *Taglia* (cuts) in 13, *Tagliato da* (cut by) in 12. If the database
  already has a different relationship between the two units, that one stays and the summary says so. A
  relationship with a unit that has no form is skipped and reported.
* **The fields** go to the matching column: definition, description, interpretation, dating, colour,
  consistency, lowest and highest height, measurements, person in charge. Those without a column of their own -
  Munsell, phase, type of sediment, thickness, opening and closing dates - go into the observations
  (*osservazioni*), each with its name.
* **The polygons** of the units are saved into PyArchInit with the commands of the program
  ([PyArchInit](../pyarchinit.md)): check first that the area and the number of the polygon are those of the form.

## Coordinates and heights { #coordinates }

* **From the antenna to the ground.** The app keeps the position of the antenna. The plugin takes away the
  height of the pole, tilted too; it moves the point in plan only when the app could measure the direction of
  the tilt.
* **The system of the points.** Each point says in which system it was taken, for example RDN2008 for the
  Italian RTK networks. When it does not, the plugin asks: it is never taken for WGS 84.
* **The system of the chunk.** The points are converted into it. A chunk in local coordinates or in degrees
  goes to the UTM zone of the place: in Italy RDN2008 / UTM.
* **The heights** come from the ellipsoidal ones. In a chunk with heights above the geoid the program
  converts them, and needs the grid of the geoid
  ([Heights above the geoid](../gui/photos-markers.md#heights-above-the-geoid-and-the-system-of-the-survey)).
* **The receiver's height above the sea** stays among the data of the point. *Use the receiver's height above
  the sea instead of the ellipsoidal one* puts it in place of the other: only when all the other heights of
  the project are above the same geoid as the receiver's.
* **If the model is georeferenced again**, the surveyed points stay on their coordinates.

## From the command line { #cli }

```bash
ppg plugin giornale-scavo excavation.ppg site.zip --dry-run
ppg plugin giornale-scavo excavation.ppg site.zip
ppg plugin giornale-scavo excavation.ppg site.zip --crs EPSG:6706 --chunk "Chunk 2"
```

| Option | What it does |
|---|---|
| `--dry-run` | lists the points and what they become, changing nothing |
| `--chunk` | the name of the chunk (the active one by default) |
| `--crs` | the system of the points that do not declare one |
| `--all` | imports the points that are not *RTK Fix* too |
| `--sea-level` | uses the receiver's height above the sea |

The command saves the project. Types, IDs and outlines are corrected only in the table of the program.

The unit forms have a command of their own, which always needs the database:

```bash
ppg plugin giornale-scavo-us site.zip --database excavations.sqlite --dry-run
ppg plugin giornale-scavo-us site.zip --database excavations.sqlite --sito "My excavation" --area 1
```

| Option | What it does |
|---|---|
| `--database` | the SQLite file of PyArchInit, or the address of a PostgreSQL database |
| `--config` | in place of `--database`: the `config.cfg` of PyArchInit |
| `--sito` | the site of PyArchInit (by default the name of the site in the app) |
| `--area` | the area of the forms that do not say it (1 by default) |
| `--fill` | completes the empty fields of the forms already there |
| `--dry-run` | lists the forms and says which are new, writing nothing |

## If something goes wrong { #problems }

| Message | What to do |
|---|---|
| *is not a site exported by Giornale di Scavo* | choose the ZIP exported by the app, not one unpacked and packed again |
| *The reference system is not declared for...* | choose it in the list below the table: it is that of the RTK network used |
| *The same target is surveyed more than once* | leave the tick on one point only, the best |
| *The target ... is several markers* | merge the double markers or rename one |
| *The model is not georeferenced: at least 3 control targets...* | detect the markers in the photos first; or import only the targets, and the rest later |
| *... outline ...: at least 3 are needed* | an outline has fewer than three points: add them or take the tick away |

## Limits { #limits }

* Photos, diary, benchmarks and levelling points are not imported.
* The plugin reads from the app and writes nothing to it.
* The outlines are polygons in plan: the lowest and the highest height of the vertices stay among the data of
  the unit.
