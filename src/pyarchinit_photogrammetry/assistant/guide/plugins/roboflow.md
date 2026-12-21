# Roboflow

The *Roboflow* plugin finds in the orthophoto the objects that a [Roboflow](https://roboflow.com) model
recognises. This can be a model you trained on your own excavations - pottery sherds, stones, bones, mosaic
tesserae, graves seen from above - or a public one from [Roboflow Universe](https://universe.roboflow.com). Every
run is a **layer of proposals** on the 2D view, coloured by class: you check it, delete what is wrong, and only
then turn it into stratigraphic units, classes of the dense cloud or a GeoPackage. The tiles where the model was
unsure can go back to your Roboflow project, to be labelled there and to train a better version of the model.

**Video** - *Find objects with a Roboflow model* (0:37)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-roboflow.jpg" src="https://ppg-video.pyarchinit.com/pl-roboflow.mp4" width="100%"></video>

Where [Samgeo](samgeo.md) finds what you *write* and [GeoAI](geoai.md) learns on your computer from the units
you drew, Roboflow uses a model trained on the Roboflow platform, with its labelling and evaluation tools. It
suits classes that come back from one season or one site to the next, such as the types of sherd of a
project.

The plugin needs pyarchinit-photogrammetry 1.5.1 or later and nothing else: no PyTorch, no environment to
install. Its README and source code are in the
[plugin repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/roboflow).

## In short

1. Build the orthophoto of the chunk (*Workflow > Build orthophoto...*).
2. Open the *Roboflow* pane (*Plugins > Roboflow > Roboflow pane*).
3. Write the model (`project/version`, for example `cocci-scavo/3`), choose the server and type the API key.
4. Choose the raster, where to look and the resolution the model was trained at, then click *Find*.
5. Check the proposals on the view: delete the wrong ones with *Select* and Del.
6. *Units...*, *Classes of the cloud* or *GeoPackage...* for what is left; *Send to Roboflow...* for the tiles
   to label.

## What it does

| From a run | What you get |
|---|---|
| The layer `roboflow: <name>` | the objects found, coloured by class, each with its number, class, score and area in m²; drawn again on every raster the view shows; a proposal deleted on the view leaves the run too |
| Units | the proposals - those selected on the view, those not yet units, or all; of one class or of all - become stratigraphic units of the chunk, of the kind chosen (US, USM...), with the class, the score, the model and the run as attributes (`roboflow_class`, `roboflow_score`, `roboflow_model`, `roboflow_run`); one entry of *Edit > Undo* for all of them |
| Classes of the dense cloud | the points inside the proposals, in plan view, get one class per class of the model, `roboflow: <class>` |
| GeoPackage | the runs chosen, a layer each |
| The mask | the objects numbered in a GeoTIFF that the raster calculator reads by itself (`roboflow_<run>_mask`); with the program 2.2.0 or later also in the register of the layers, coloured by class |
| Send to Roboflow | the tiles of the run into a Roboflow project, in a batch named after the run, to label and train the next version of the model |

The units made by the plugin are units as those you draw: they are in the live link with QGIS, *Tools > Archaeology >
Propose US and relationships (Extended Matrix)...* numbers them, and they go to the US forms of PyArchInit.

## What you need first { #before }

* **The plugin**, installed from the program: see [Plugin guides](guides.md#install).
* **A Roboflow account and a model.** The model must be of *object detection* (boxes) or *instance
  segmentation* (outlines). A *classification* model says what a whole tile is, not where the objects are, and
  the plugin refuses it. A Workflow of the platform (`workspace/workflow`) can be used in place of a model, when
  it gives boxes or outlines.
* **The API key** of the Roboflow workspace (*Settings > API Keys* on app.roboflow.com). Type it in the pane:
  it is kept **for the session only**. You can also put it in the environment variable `ROBOFLOW_API_KEY`. The
  plugin never saves it - not in the project, not in the settings, not in the log - and takes it out of every
  error message.
* **An orthophoto**, or another raster of the chunk: any raster the raster calculator lists can be searched.
* **The resolution of the model.** Note the ground resolution (cm/px) of the images the model was trained on:
  the run should read the orthophoto at the same resolution, so that the objects have the size the model knows.

### Where the tiles go { #server }

The plugin sends the orthophoto to the model in tiles. Where they go depends on the server chosen in the pane,
and the pane says so under it:

| Server | What happens to the tiles |
|---|---|
| **Roboflow serverless** (`https://serverless.roboflow.com`, the default) | They are sent to Roboflow's servers, and every tile uses credits of the account. A run of more than 50 tiles asks first |
| **Inference server on this computer** (`http://localhost:9001`) or on a device of the local network | The [Roboflow Inference](https://inference.roboflow.com) server, in Docker, runs the model locally: the tiles **never leave the computer or the local network**. A field computer or a small GPU device can serve the whole team |
| **A dedicated deployment** (`https://<name>.roboflow.cloud`) | As the serverless API, on a GPU reserved to you |

For unpublished excavation data, or data bound by agreements with the authorities of the country, use a local
server. To start one on a computer with Docker:

```bash
pip install inference-cli
inference server start          # the server on http://localhost:9001
```

The local server downloads the weights of your model the first time, with your key; after that it works
from its cache.

## The steps in the program { #program }

### The pane

The *Roboflow* pane opens on the right of the window, tabbed with the other panes. From the top:

* **What**: *Model (project/version)* or *Workflow (workspace/workflow)*;
* **Name**: the model, for example `cocci-scavo/3`, or the Workflow, with the name of its image input
  (`image` by default);
* **Server**: Roboflow serverless, the Inference server on this computer, or any address you type; under it,
  where the tiles go;
* **API key**: for this session only; empty, the variable `ROBOFLOW_API_KEY` is used;
* **Classes**: only these classes of the model, separated by commas (empty: all);
* **Raster**: the orthophoto, or another raster of the chunk;
* **Where**: *The whole raster*, *A polygon to draw* (the program's drawing tool: drag a box, or click the
  vertices and double click), *The part shown in the 2D view*;
* **Least confidence** (0.40): higher, fewer and surer proposals;
* **Resolution**: the one of the training images (automatic: that of the raster, not finer than 1 cm/px);
* **Tiles**: 512, 640 (default), 800 or 1024 pixels, overlapping by 128;
* **Smallest area** and **Largest area** in m² (empty: no limit);
* *Find*;
* the runs of the active chunk: the box shows or hides a layer, a double click zooms to it;
* *Units...*, *Classes of the cloud*, *GeoPackage...*, *Send to Roboflow...*, *Zoom to*, *Remove* for the run
  selected.

The runs are also under the chunk in the workspace (*Roboflow*), with the same actions in the menu of the right
click.

### Checking the proposals { #check }

The proposals are drawn in the colour of their class; clicking one in navigation mode shows its number,
class, score and area. Delete the wrong ones as any feature of the view (*Select*, then Del or *Delete
selected*): they leave the run, its GeoPackage and its mask. A run can be made again with another model,
threshold or resolution: each is a layer of its own (`cocci-scavo/3`, `cocci-scavo/3 2`...).

### Units { #units }

*Units...* asks which proposals - those selected on the view, those not yet units, or all - of which class,
and the kind (US, USM, USR, USD, USV). The units are made without a number: *Tools > Archaeology > Propose US and
relationships (Extended Matrix)...* numbers them, and **Layers > Identify / group...** gives them identifiers
and names in bulk, as for those of [Samgeo](samgeo.md#units). One **Edit > Undo** takes them all away. The
proposals already made units stay in the layer as outlines; when all of them are units, the layer is hidden.

### Classes of the dense cloud { #classes }

*Classes of the cloud* gives the points of the dense cloud inside the proposals (those selected on the view,
else all) one class per class of the model, `roboflow: <class>`, with codes from 200 up; the cloud is shown by
classes. The points you classified by hand keep their class.

**The register of the layers.** With the program 2.2.0 or later, the mask of every run goes in the register of
the layers as `roboflow:<run>_mask`, categorical: every object in the colour of its class, with the class in the
legend. The web site of the survey (*Pubblica sul web*) offers it as a layer of the plan. With an older program
nothing changes.

### Send to Roboflow { #send }

A model gets better on an excavation by learning from its own mistakes there. *Send to Roboflow...* sends the
tiles of the run, read again exactly as the model saw them, into a project of your workspace
(`workspace/project`), in a batch named after the run:

* *Where the model is unsure*: the tiles with an object under a confidence (0.6 by default);
* *Where it found something*: the tiles with any object;
* *All*: every tile of the area.

On Roboflow you label those tiles - correcting what the model missed or got wrong - train a new version, and
run it here again. The images leave the computer: the dialog says so. The same tile sent twice is skipped.

## The command line { #cli }

The key is read from `ROBOFLOW_API_KEY` only, never from the arguments, so that it does not end up in the
history of the shell.

```bash
export ROBOFLOW_API_KEY=...
ppg plugin roboflow status                                      # the key, and where the tiles go
ppg plugin roboflow detect scavo.ppg cocci-scavo/3              # the whole orthophoto, on Roboflow
ppg plugin roboflow detect scavo.ppg cocci-scavo/3 --server http://localhost:9001 --resolution 0.005
ppg plugin roboflow detect scavo.ppg cocci-scavo/3 --area 2480000,4500000,2480004,4500003 --units
ppg plugin roboflow detect scavo.ppg mio-workspace/cocci --workflow --classes impasto,depurata
ppg plugin roboflow list scavo.ppg
ppg plugin roboflow export scavo.ppg roboflow.gpkg --run cocci-scavo/3
ppg plugin roboflow upload scavo.ppg cocci-scavo/3 mio-workspace/cocci --which unsure
ppg plugin roboflow remove scavo.ppg cocci-scavo/3
```

`--chunk LABEL` works on another chunk than the active one, `--raster NAME` on another raster (its name in the
raster calculator), `--threshold` sets the least confidence, `--tile` the size of the tiles, `--units` makes
units of everything found. More than 50 tiles to a remote server need `--yes`.

## How a run works { #how }

1. The area is read at the resolution of the run in square tiles (640 pixels by default) that overlap by 128.
   Three bands of 8 bits are read as they are; any other raster (16 bits, reflectances, one band) is stretched
   between the 2nd and the 98th percentile of the area, one band as grey. Tiles almost without data are not
   sent.
2. Each tile goes to the model as a JPEG; its boxes, or its outlines for a segmentation model, become polygons in
   the coordinates of the chunk. Busy servers are tried again a few times.
3. Class by class, an object cut by the border of a tile is joined with its other part from the next tile (two
   boxes into the box around both); two proposals of one class on the same object leave the better one. Then
   the confidence and area filters and, with a polygon, only what lies inside it.

## Reading the results { #results }

* **Proposals, not a drawing.** A model finds what it learned to find, on images like those it was trained on.
  Check the proposals before making units.
* **The score** is the model's confidence. Raising the least confidence leaves fewer, surer proposals;
  lowering it finds more, and more errors.
* **The resolution** matters most: a model trained on photos at 0.5 cm/px does not recognise the same sherds
  read at 2 cm/px. Use the resolution of the training images.
* **Boxes or outlines.** A detection model gives boxes: their area is that of the box, not of the object. For
  areas and for classes of the dense cloud, a segmentation model is better.
* **Another site, another light.** A model trained on one excavation can do worse on another soil or another
  season: send the unsure tiles to Roboflow and train a new version.

## Files { #files }

In the folder of the chunk, `roboflow/`:

* `<run>.gpkg`: the objects (table `roboflow`, multipolygons: `n`, the number in the mask; `label`, the class;
  `score`; `kind`, `box` or `mask`; `area_m2`; `tile`, the tile that saw it);
* `<run>_mask.tif`: the objects numbered (0 where there is none).

The runs - model or Workflow, server, raster, area, parameters, number of objects per class, the tiles sent to
Roboflow - are kept in the project; the API key never is.

Roboflow is a service of Roboflow, Inc.; the plugin is not made or endorsed by it. Its use is subject to
Roboflow's terms and to the licence of each model.
