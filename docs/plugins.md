# Plugins

A plugin is a Python package that adds to pyarchinit-photogrammetry without changing it: menu
actions in the window (menu *Plugin*), commands of the command line (`ppg plugin NAME`), export
formats (*File > Esporta > Dai plugin*), long work in the background with a progress bar, settings of its own.
Plugins are collected in the repository
[pyarchinit-photogrammetry-plugins](https://github.com/enzococca/pyarchinit-photogrammetry-plugins),
whose index the program reads.

This page is about installing and writing plugins. How to use them step by step - the data they
need, the dialogs, how to read the results - is in the [Plugin guides](plugins/guides.md).

## Installing plugins

* In the window: *Strumenti > Plugin...* lists the plugins installed (active, disabled, or the error
  that kept one out) and those of the plugin repository: *Installa / aggiorna*, *Attiva / disattiva*,
  *Rimuovi*. Changes apply from the next start (*Riavvia ora*).
* From the command line:

  ```bash
  ppg plugins available          # the plugins of the index
  ppg plugins install NAME       # into the plugin folder of the program
  ppg plugins update [--dry-run] # newer versions of the installed plugins (below)
  ppg plugins list               # installed, enabled or not
  ppg plugins disable NAME       # kept, not loaded
  ppg plugins remove NAME
  ppg plugin                     # the commands the plugins give
  ppg plugin COMMAND ARGS...
  ```

* With pip, in a Python environment: `pip install some-ppg-plugin` - the program finds it by its
  entry point.

The program installs plugins into its own folder (`~/Library/Application Support/pyarchinit-photogrammetry/plugins`
on macOS, `%LOCALAPPDATA%\pyarchinit-photogrammetry\plugins` on Windows, `~/.local/share/...` on
Linux): the packaged application has no pip. A plugin there wins over one of the same name
installed with pip. Only pure-Python plugins (`-py3-none-any` wheels) can be installed that way,
and they may use the modules the program carries (numpy, SciPy, OpenCV, Open3D, pycolmap, rasterio,
shapely, pyproj, SQLAlchemy, PySide6, ...).

**Plugins are Python code with the same rights as the program: install only those you trust.**
`PPG_NO_PLUGINS=1` starts the program without any plugin (`PPG_PLUGINS_ENVIRONMENT=0`: only those
of the plugin folder, none installed with pip); a plugin that fails when it starts is reported (in
the log and in *Strumenti > Plugin*) and left out, the program goes on.

## Updates

From version 1.6.2, the plugins installed by the program update themselves. The program looks at the plugin index together with its
own check for a new version: at most once a day, a few seconds after the start, and at once with
*Help > Check for updates...* (*Aiuto > Controlla aggiornamenti...* in the Italian interface). The index is read
in the background, the window stays free. *Help > Check for updates at start-up* and `PPG_NO_UPDATE_CHECK=1`
switch the daily look off.

* A newer version of a plugin **installed by the program** is downloaded, checked against its SHA-256 and kept
  aside. It becomes the plugin at the **next start** of the program, before any plugin runs. Any copy of the
  program that starts puts the updates in place - also one started while a window is open (a second double click
  on a project on Windows, `ppg plugin NAME` in a terminal): the window already open keeps the modules it has
  loaded, so restart it. A summary says what was downloaded; *Restart now* closes the window and opens it again
  with the open project.
* A plugin installed **with pip** is never touched. A plugin you disabled is updated and stays disabled.
* An update that needs a newer program waits. It is not downloaded: the summary lists it under *Waiting*, with
  the reason (for example the version of the program it needs).
* A plugin that is **new** in the index is only announced, once. The program never installs a plugin by itself:
  *Open the plugin manager* in the summary leads to *Install / update*. The first look only records what the
  index holds: it announces no plugin as new (the updates and the plugins that wait are told, as at any look).
* The summary comes up for what is news. A plugin that waits for a newer program, an update that could be
  installed but was not (the switch below is off) and an update that failed are told **once** for each version -
  a failed one, once for each message - and again only when the index has a newer version of the plugin.
  *Help > Check for updates...* (*Aiuto > Controlla aggiornamenti...*) shows them all again, and the updates
  downloaded earlier that wait for the restart. While a dialog window is open, the summary waits until it is
  closed.
* The switch *Help > Update the plugins by themselves* (*Aiuto > Aggiorna i plugin da soli*; on until you switch
  it off) decides whether the newer versions are downloaded. Off, the summary lists them under *Updates
  available*, and *Tools > Plugins...* (*Strumenti > Plugin...*) installs them, as before. Switching it off also
  drops the updates already downloaded that wait for the restart: a line in the log names them.
* In *Tools > Plugins...* an update already downloaded shows in the column *Notes* as ready, active from the next
  start.

From the command line, `ppg plugins update` does the same look and downloads the newer versions (`--dry-run` only
says which ones could be updated); `ppg plugins available` marks the installed plugins that have a newer one.
`ppg plugin NAME` prints a line for each update it puts in place.

## Starting a plugin: `ppg plugins new`

The program writes the project of a plugin to start from: a small working plugin with the parts
chosen, its tests, READMEs in English and Italian, the licence notice, a `.gitignore` and a GitHub
workflow that builds the wheel of a release.

```bash
ppg plugins new "Conta foto" --dir ~/progetti --author "Your Name" --email you@example.org \
    --description "counts the photos of a chunk" --parts action,background,command,exporter
```

`--parts` says what the plugin starts with, each with a working example: `action` (an action in the
menu *Plugin* that shows a summary of the chunk), `background` (an action that reads the DEM in the
background with the progress bar), `command` (`ppg plugin conta-foto PROJECT`), `exporter` (a format
in *File > Esporta > Dai plugin*). The folder `ppg-conta-foto/` holds the package `ppg_conta_foto` with the class
`ContaFotoPlugin` and the entry point `conta-foto`, `tests/`, `README.md`, `README.it.md`, `LICENSE`,
`.github/workflows/release.yml`. The command ends with the next steps: `pip install -e .` in the
environment of the program, `pytest -q tests`, then the wheel and the pull request (below).

In the window the same is *Strumenti > Plugin... > Nuovo plugin...*: name, title, description,
author, folder and the parts to tick; the folder opens in the file manager when it is written.

## Writing a plugin

A plugin is a package with an entry point in the group `pyarchinit_photogrammetry.plugins`:

```
ppg-chunk-summary/
    pyproject.toml
    ppg_chunk_summary/__init__.py
```

```toml
[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"

[project]
name = "ppg-chunk-summary"
version = "0.1.0"
description = "A summary of the chunk: photos, markers, products"
requires-python = ">=3.10"
dependencies = []          # nothing the program does not already carry

[project.entry-points."pyarchinit_photogrammetry.plugins"]
chunk-summary = "ppg_chunk_summary:SummaryPlugin"
```

```python
from pyarchinit_photogrammetry.plugins import Plugin


class SummaryPlugin(Plugin):
    title = "Chunk summary"
    description = "Photos, aligned photos, markers and products of the chunk"

    def activate(self, context):
        self.context = context
        context.add_action("Riepilogo del chunk", self.show)
        context.add_command("summary", self.command, help="summary of the chunk of a project")
        context.add_exporter("Riepilogo (Markdown)", ".md",
                             lambda chunk, path, progress: path.write_text(self.text(chunk)))

    @staticmethod
    def text(chunk) -> str:
        return (f"# {chunk.label}\n\n- photos: {len(chunk.cameras)}\n"
                f"- aligned: {len(chunk.aligned_cameras)}\n- markers: {len(chunk.markers)}\n")

    def show(self):
        from pyarchinit_photogrammetry.gui.dialogs import message

        chunk = self.context.app.document.chunk
        message(self.context.window, "info", self.title, self.text(chunk))

    def command(self, project):
        import pyarchinit_photogrammetry as ppg

        print(self.text(ppg.Document.open(project).chunk))
        return 0
```

While developing, `pip install -e .` in the environment of the program puts the plugin in use at
the next start (`ppg plugin` lists its command at once).

### What `activate` receives

| `context.` | |
|---|---|
| `app` | the state shared with scripts: `context.app.document` is the open project, `.chunk` its active chunk ([API](api.md)) |
| `window` | the main window, or `None` in the command line |
| `add_action(title, callback, menu="", tip="", processing=False)` | a menu action under *Plugin* (in the plugin's submenu, or in `menu`); `processing=True` disables it while a step runs; since 1.7.4 also when added after `activate` (it goes into the menu then, and the search of the commands finds it); a plugin without a rail group of its own is in the *Plugin* group of the 2D rail with its actions (those with a `menu` in a submenu of that name, as in the menu *Plugin*). Only in the interface thread (`activate`, an action, `done`), never in the function given to `run` |
| `add_rail_group(key, title, icon="plugin", actions=(), view="2d")` | since 1.7.4: a group of the plugin at the end of the tool rail of the 2D view (`view="2d"`) or of the 3D view (`"3d"`): its button with `icon` (a `QIcon` or the name of an icon of the program) opens a flyout with `actions` - the `Action` objects returned by `add_action` (the same as in the menu *Plugin*) or `QAction`s of the plugin; `None` draws a line between them, anything else raises `TypeError` at once. The same `key` and `view` again replace the group. Only in the interface thread, as `add_action`. A plugin with a group of its own is not listed in the *Plugin* group; the groups go away with the plugin; in the command line they are kept and shown nowhere; returns the `RailGroup` |
| `add_command(name, function, help="")` | `ppg plugin NAME ARGS...` calls `function(*args)` with the arguments as strings; an int returned is the exit code |
| `add_exporter(title, suffix, function)` | *File > Esporta > Dai plugin > title...*: `function(chunk, path, progress)` writes `path` in the background |
| `store_drawings()` | writes what the window shows (units and spot heights drawn, stones, sections) into the project before a plugin reads `chunk.meta`; in the interface thread only (an action, `done`), nothing in the command line; the window does it by itself before an exporter runs |
| `run(title, function, done=None)` | `function(progress)` in the background with the progress bar of the window (at once in the command line), then `done(result)` in the interface thread |
| `data_dir` | a folder for the plugin's files |
| `settings`, `save_settings()` | a dictionary kept between sessions |
| `log` | a logger: its messages go to the log of the program |
| `request_polygon(on_finished, on_cancelled=None, hint="")` | since 1.3.2: the user draws a polygon on the 2D view with the program's own tool (drag a box, or click the vertices and double click or Enter; Backspace drops the last vertex, Esc cancels); `on_finished(xy)` gets an `(N, 2)` array in the coordinates of the chunk; `on_cancelled()` when the user picks another tool or another request comes; `False` when there is nothing to draw on |
| `request_line(...)`, `request_point(...)` | the same for a line of two or more vertices and for one point (`(1, 2)`) |
| `on_raster_loaded(callback)` | since 1.3.2: `callback()` each time the 2D view shows another raster, an empty frame or nothing: draw your layers and overlays again there (disconnected by itself when the plugin goes away) |
| `on_refresh(callback)` | since 1.3.3: `callback()` each time the window shows the project again (another project, another active chunk, a processing step done, an undo): a pane of the plugin follows the active chunk there (disconnected by itself when the plugin goes away) |
| `show_frame(bounds, resolution, text="")` | since 1.3.2: an empty frame on the 2D view (`xmin, ymin, xmax, ymax` in the coordinates of the chunk, metres per pixel) to draw on when the chunk has no orthophoto or DEM |
| `mark_modified()` | since 1.3.2: the project has changes to save (`chunk.meta` or the plugin's files changed); since 1.7.3 *Edit > Undo* takes back the plugin's keys of `chunk.meta` (see below) |
| `call_in_gui(function, *args)` | since 1.3.2: `function(*args)` in the interface thread, from the function given to `run` or from an exporter |
| `activate_chunk(chunk)` | since 1.3.4: `chunk` becomes the active one, as when the user picks it in the workspace (the drawings stay with their chunk, the views show the new one, the `on_refresh` callbacks are called); in the command line, the active chunk of its project; since 1.7.5 a `RuntimeError` while *File > Append projects* runs (its chunks are half made) |
| `show_raster(kind=None, chunk=None, path=None)` | since 1.3.4: the orthophoto (`"ortho"`) or the DEM (`"dem"`) of `chunk` (the active one, or it becomes the active one) in the 2D view with the drawings of the window, as the window shows them; `None`: the orthophoto, else the DEM; `path`: another GeoTIFF of that kind (a kept version, a raster of the plugin); `False` when there is nothing of that kind (the view stays as it was) and in the command line |
| `show_model(kind=None, chunk=None, path=None, title="")` | since 1.3.4: `"model"`, `"model_textured"`, `"point_cloud"`, `"tie_points"`, `"cameras"` or `"proxies"` of `chunk` in the 3D view (`None`: the best it has); `path`: a mesh (`"model"`) or a point cloud (`"point_cloud"`) of the plugin, a PLY in the internal frame of the chunk, named `title` beside the list *Mostra* until the user picks another view there; `False` when there is nothing of that kind and in the command line |
| `on_features_deleted(layer, callback)` | since 1.3.4: `callback(features)` when the user deletes features of `layer` on the 2D view (*Seleziona* and Canc, *Elimina selezionati*): their attributes, dicts as the layer held them (`_geom`: type and coordinates), for the plugin to drop its records of them; a layer taken out of the view is not a deletion (disconnected by itself when the plugin goes away) |
| `add_tree_items(provider)` | since 1.3.4: the plugin's products in the workspace, under each chunk after those of the program: `provider(chunk)` returns a list of dicts `{"label", "icon", "tooltip", "children", "activate", "actions", "expanded"}` (`icon`: a name such as `"index"`, `"zones"`, `"multispectral"`, or a QIcon; `activate()` on a double click or Enter; `actions`: `[(text, callback), ...]`, the menu of the right click; a key left out is empty). It is called for every chunk each time the tree is filled; the callbacks run with the chunk of the item the active one; a node keeps the expansion the user gave it; a provider that fails is written in the log and left out; the items go away with the plugin |
| `refresh_tree()` | since 1.3.4: the workspace filled again, the providers asked again (after the plugin made or deleted products) |
| `add_pane(widget, title, icon=None, area="right")` | since 1.3.4: `widget` as a pane of the window, a dock of its own tabbed with the panes of `area` (`"left"`, `"bottom"`, `"right"`): the user moves it, floats it, closes it and opens it again from *Vista > Pannelli*, and the window remembers where it was. `icon` is a `QIcon` or the name of an icon of the program (`"plugin"`, `"relief"`...); returns the dock (its object name `pane_plugin_` + the plugin's name), `None` in the command line; the pane goes away with the plugin |
| `show_pane(widget)` | since 1.3.4: a pane of the plugin in front, also when the user closed it or floated it |
| `add_rasters(provider)` | since 1.4.0: the plugin's rasters by name in the raster calculator (*Strumenti > DEM e terreno > Calcolatore raster*, `engine.rastercalc`): `provider(chunk)` returns dicts `{"name", "label", "path"}` (`name` in the formulas: letters, digits and `_`, made so if it is not). Without it the calculator finds every GeoTIFF of the chunk folder anyway, named by its folder and file (`terrain_twi`) or by its `ppg_name` tag; taken out with the plugin, also in the command line |
| `add_site_contributions(provider)` | since 1.10.0: what the plugin adds to the web site of a survey (`ppg web build`, the pane *Pubblica sul web*): `provider(chunk)` returns a list of contributions - layers of the plan, tabs of cards, pages of text (see [On the web site of a survey](#on-the-web-site-of-a-survey)); taken out with the plugin, also in the command line |
| `publish_layer(record)`, `withdraw_layer(id)`, `layers()` | since 2.2.0 (`supports("layer-register")`): the register of the layers of the chunk (`core.layers`, kept in `chunk.meta["layers"]`): a record per raster of the plugin - `id` (`twi` becomes `<plugin>:twi`), `name` (text or `{"it", "en"}`), `path` (in the chunk folder), `kind` (`continuous`, `categorical`, `rgb`, `points`), `band`, `legend` (`{"ramp", "min", "max", "symmetric"}` or the classes `[{"value", "title", "colour"}]`), `units`, `heights` (`true`: heights of the chunk; `false`: not heights, the site may then publish the ends of the ramp in a local frame; absent: no number published in a local frame), `date` and its `site` block (`{"publish": True}` ticked in the pane *Pubblica sul web*, `False` never offered; `"title"`). The web site offers it among its other rasters, the raster calculator names it by its id (`terrain_twi`); other keys are kept as they are. `layers()` also lists the program's own rasters as virtual records (owner `program`). The records stay with the project when the plugin is disabled; a plugin publishes and withdraws only its own (`<plugin>:`) records |
| `add_ifc_contributions(provider, stage="elements")` | since 2.2.0: what the plugin adds to the IFC 4.3 of the whole project (*File > Esporta > IFC del progetto*, `ppg ifc-project`): `provider(chunk, ifc)` at the stage `elements`, `surfaces` or `openings` (see [In the IFC of the project](#in-the-ifc-of-the-project)); `context.ifc_hook` 1; taken out with the plugin, also in the command line |
| `add_assistant_tools(provider)` | since 2.4.0: tools the plugin gives the AI assistant (the pane *Assistente*): `provider(document)` returns a list of `assistant.plugin_tools.PluginTool` (see [In the AI assistant](#in-the-ai-assistant)); `context.assistant_hook` 1; offered only in the window; `provider` and `run` are called from the assistant's thread (no Qt there) and `run` must time out on its own; taken out with the plugin |
| `rasters(chunk=None)` | since 1.4.0: every raster of `chunk` (the active one) the calculator reads, with its name in the formulas: dicts `name`, `label`, `path`, `source`, `bands`, `width`, `height`, `resolution`; a formula on them: `engine.rastercalc.calculate(chunk, formula, name)` |
| `add_units(polygons, tipo="US", attributes=None, chunk=None)` | since 1.5.0: stratigraphic units made by the plugin, as if drawn in the window - in the live QGIS link, numbered by *Proponi US e rapporti*, in the US forms of PyArchInit. `polygons`: shapely (Multi)Polygons or vertex lists `(N, 2)` in the coordinates of the chunk (an invalid outline is made valid, one with no area left out); `attributes`: one dict for all or one per polygon - `us`, `area`, `tipo`, `sito` and the columns of `pyunitastratigrafiche`, any other key an attribute of the unit; the site is the project's when not given. On the active chunk they are drawn and are one entry of *Modifica > Annulla*; on another chunk, and in the command line, they go into `chunk.meta["drawings"]`. While the window shows an elevation they are in its `(u, v)` and join its drawings; since 1.10.0 `elevation=<id>` sends them to that elevation (in its `(u, v)`) whatever is shown. Only in the interface thread; returns how many were added |
| `shown_elevation()` | since 1.10.0: the id of the elevation or section the 2D view shows, None on the plan and in the command line (use it in place of the window's `drawings_frame`) |
| `show_elevation(elevation, chunk=None)` | since 1.10.0: the elevation or section with that id in the 2D view, with its own drawings, as the window shows it from the workspace (what is drawn there is kept with it); `show_raster()` goes back to the plan. False when its files are missing and in the command line, `KeyError` for an elevation the chunk does not have. The orthophoto of an elevation given to `show_raster("ortho", path=)` is shown as that elevation too |
| `elevations(chunk=None)` | since 1.10.0: the entries of the elevations and sections of the chunk (`id`, `name`, `kind`, `frame`, `bounds`, `v_is_height`, `crs`...), copies |
| `elevation_drawings(elevation=None, chunk=None, world=False)` | since 1.10.0: the drawings kept with an elevation (the one shown when None) as `engine.elevation_drawings.drawings` gives them - units, spot heights, measuring points, lines and stones with shapely geometries in its `(u, v)` metres, with `world` (3D in the system of the elevation) when asked; in the window those being drawn are included; copies, read only |
| `orient(chunk=None, **kw)` | since 1.7.2: the local system of `chunk` (the active one) oriented as `engine.orient.orient` (`points`, `markers`, `plane_xyz`, `toward`, `x_along_ab`, `quota`, `origin_xy`, `distance`, `flip`, `M`, `move_aligned`, `dry_run`): in the window a step of *Modifica > Annulla* with the views shown again, in the command line the plugin saves; refusals raise `engine.orient.OrientRefused` (`reason`, `names`); returns the result (`M`, `describe`, `moved`, `stale`...). `chunk.orient(M)` applies a motion the plugin computed as it is |
| `free_drawings(chunk=None, layer=None)` | since 1.7.2: the free drawings in 3D of `chunk` (the active one), of `layer` only when given: records `id`, `layer`, `kind` (line, polygon, point), `name`, `xyz` (coordinates of the chunk), `attributes`, `created`, `modified`, `colour` when it has one; copies, read only (changing them changes nothing in the project); their measures with `archaeo.measures.feature_measures` |
| `on_transform_changed(callback, keys=())` | since 1.7.2: `callback(chunk, M)` after the transform of a chunk was changed by the motion `M` of an orientation (or its undo and redo) - not after a georeference fitted again, an optimisation, the levelling of a local chunk, chunks aligned or a new system of the survey: move the plugin's data kept in the coordinates of the chunk by `M` there; `keys`: the keys of `chunk.meta` the plugin moves itself (those of plugins that do not listen are listed as not moved); also in the command line, stopped when the plugin goes away |

**The legend of a printed view.** The plate explains what the plugin draws on the 2D view by itself: the layer's name and the
colours, strokes and hatches of its items. Two attributes of a feature (`attrs=` of `add_polygon`, `add_line`, `add_point` of the
view) say it better, since `supports("plate-legend")` (2.5.2): `"_legend"`, the words of its entry, a text or a pair
`("italiano", "English")`, the same for all the features of one class; `"_state"`, one of `original`, `restored`, `lost`,
`hypothesis`, to put it among the states of the restoration. Older programs ignore both. Never put the name of a person there.


**On an elevation or a section.** While the 2D view shows an elevation or a section, what the window lends works in
its frame: `request_polygon`, `request_line` and `request_point` give `(u, v)` - metres of the elevation, u along it
and v upwards (the height when v is vertical) - not the coordinates of the chunk; `add_units` adds to the drawings of
that elevation, and `window.selected_polygon()` is the selection there. The plan's drawings stay in `window.units`,
`window.quote` and `window.probe_points` whatever is shown; those of the elevation shown are in `window.frame_units`,
`window.frame_quote` and `window.frame_points` (`window.drawings_frame` is its id, None on the plan).
`engine.elevation.world_of(entry, u, v, None, chunk=chunk)` gives the world point of a position there. `show_frame`
switches the view back to the plan: after it, the requests and `add_units` work in the coordinates of the chunk again.

`progress(fraction, message)` reports 0-1 and raises `Cancelled` when the user cancels: call it
often in long loops. Widgets are touched only in the callbacks of actions and in `done`, never in
the function given to `run` (it runs in another thread). `deactivate()` releases what `activate`
took beyond its registrations (open files, timers).

**Undo of the plugin's data.** Since 1.7.3 the keys of `chunk.meta` that are not the program's are a part of the
snapshots of *Edit > Undo* ("Plugin data"): `mark_modified()` after a change of them makes one step. The program's
keys are those of `PROGRAM_KEYS` in `engine/orient.py` - its products and their settings (`sfm`, `dense`, `model`,
`dem`, `orthomosaic`, `drawings`, ...) and two the native engine added: `engine` (which engine did each step,
`classic` or `native`) and `timings` (the seconds of each step and of its stages); a plugin keeps its data under a
key of its own, never under one of them. Since 1.7.4:

- **A mark joins the step of its turn.** A change of the plugins' data marked in the same turn of the event loop as
  the last step joins that step, whatever made it: the step the plugin pushed
  (`window.history.push(text, step, document=False)`), the units it added with `context.add_units` (undone together
  with them), the user's edit it reacted to - or another plugin's step pushed in that turn, which then takes the
  change without undoing it. A modal dialog (`exec`, `ParamDialog.ask`, `message`) between the change and the mark,
  or between the end of a background task and the push, ends the turn: the mark becomes a step of its own.
- **A mark while processing ends is no step.** Marked while a processing step of the program ends (its save and
  refresh: a plugin refreshing its data on `context.on_refresh`, say) or while a script of the console runs, the
  change is a part of the processing - a processing step without undo (`run_task` without `undo`): the history
  starts again from it, it cannot be undone - or of the script's step.
- **A key covered by a plugin's steps is left to them.** A plugin that keeps its undo in its own steps says which keys
  of `chunk.meta` they cover: a `meta_keys` attribute of the step class (`meta_keys = ("mine",)`; older programs
  ignore it) or `window.history.push(text, step, document=False, keys=["mine"])` (1.7.4 or later only). From that
  step on, until another project is opened, those keys leave the snapshots: their steps undo them, a cache refreshed
  in them and marked without a step is no step (the project is still to be saved), and undoing another plugin's
  data never puts them back. Without a declaration the program infers the keys from the step: those that changed in
  the turn of the push (or in the background task that ended in that turn), never a key just created empty.
- **Consequence:** whatever the plugin keeps under a covered key and its steps do not undo is no longer undoable
  after its first step - before that step a change of it is a "Plugin data" step, after it none. Keep such data
  (settings, caches the user may want back) under another key, or cover it with a step.

### On the web site of a survey

Since 1.10.0 a plugin adds to the web site of a survey (`ppg web build`, *File > Export > Web site*) with
`context.add_site_contributions(provider)`. When a site is built, `provider(chunk)` is called for every chunk that
goes in and returns a list of dicts, each with a `kind`:

- `"layer"`: a layer of the plan - `id`, `title` (a text or `{"it": ..., "en": ...}`), `features` (a GeoJSON
  FeatureCollection or a list of features in the coordinates of the chunk, `z` included), `colour`, `legend`
  (`{"field": "classe", "items": [{"value", "title", "colour"}]}`: the attribute that gives the class of a feature, a
  colour and a tick per class in the list of layers) and `fields` (`{"classe": {"it": "Classe", "en": "Class"}}`:
  the names of the attributes in the panel of a click);
- `"table"`: a tab of cards - `id`, `title`, `columns` (`[{"key", "title"}]`), `rows` (dicts; the path of a picture
  under the key named by `image`, default `"image"`);
- `"html"`: a tab with a page of text - `id`, `title`, `html`, `images` (`{"name.jpg": path}`: the pictures the page
  shows with `<img src="name.jpg">`).

The site takes care of the rest: the coordinates go into the frame of the site (shifted in the local frame), every
text is cleaned as the texts of the program (no path of the computer, no key starting with `_`; a value that is
neither a text, a number, a list nor a dictionary - a `Path`, a date - is published as its text, cleaned in the same
way: give a record as a dictionary, since an object of another kind - a dataclass, a namespace - is published as
its text, the names in it included), the pictures are made new from their pixels as JPEG of at most 1600 pixels (no EXIF, no GPS, no comment:
nothing of the file but what it shows), and the HTML keeps
only plain tags (paragraphs, headings, lists, tables, emphasis, links to `http(s)` and `mailto`, its own pictures):
no script, no style, no event, no frame; the page cleans it again before showing it. The files go in
`data/plugins/<plugin>/`, listed in `plugins` of the chunk in `site.json`. A provider that raises, or a contribution
that is not understood, is left out and said in the notes of the build; the site is built all the same. The notes are
published with the site (`build.notes` of `site.json`): since 2.0.0 they give the kind alone of an error of the
plugin (`ValueError`), and its text goes to the log of the program, on the computer of whoever builds. Since 2.0.0
the site publishes no name of people either: an attribute of `assistant.privacy.PEOPLE_FIELDS` (`schedatore`,
`direttore_us`, `responsabile_us`, `disegnatore`, `responsabile`, `responsabile_scheda`, `compilatore`,
`nome_compilatore`, `team_members`, `draa`) or of `ACCOUNT_FIELDS` (the account of whoever wrote a record:
`last_modified_by`, `created_by`, `updated_by`, `editing_by`), told by its name as
[Names of people](gui/web-publish.md#names-of-people) says, is left out of the properties of a feature and of the
rows of a table, at any depth, and gets no column, no name in `fields` and no legend - a legend on such a field
would write its values, the names, in `site.json`. Since 2.1.0 a site built with the names of people (the box *Names of people*, `export_site(people=True)`) keeps the attributes of `PEOPLE_FIELDS` that a plugin gives too, by the same filter as the program's own; those of `ACCOUNT_FIELDS` never. What a plugin writes elsewhere is published as given - a name
under another key, in a title, in the text of an `html` page, in the `id`, the `kind` or the `elevation` of a
contribution (a refusal of the program quotes them in the notes): keep the names of people out of it. The `id` is lowercase letters, digits, `-` and `_`, once per plugin.

```python
def activate(self, context):
    context.add_site_contributions(self.site)

def site(self, chunk):
    finds = chunk.meta.get("my_finds") or []
    return [{"kind": "layer", "id": "finds", "title": {"it": "Reperti", "en": "Finds"},
             "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [f["x"], f["y"], f["z"]]},
                           "properties": {"n": f["n"], "classe": f["classe"]}} for f in finds],
             "legend": {"field": "classe", "items": [{"value": "anfora", "title": "Anfore", "colour": "#d62728"}]}},
            {"kind": "table", "id": "catalogue", "title": "Catalogo",
             "columns": [{"key": "n", "title": "N."}, {"key": "classe", "title": "Classe"}],
             "rows": [{"n": f["n"], "classe": f["classe"], "image": f.get("photo")} for f in finds]}]
```

The tests of the program carry a plugin of this kind (`tests/test_site_more.py`, class `Finds`).

**Told the frame of the site, on the elevations, in two languages.** Registered with
`context.add_site_contributions(provider, with_site=True)`, the provider is called as `provider(chunk, site)`.
`site` is read only and says what the site itself publishes, nothing more:

| | |
|---|---|
| `site.frame`, `site.local` | `"local"` or `"crs"`; `True` in the local frame |
| `site.crs` | the reference system the site names, only in the `crs` frame (None in the local one) |
| `site.shift` | `(dx, dy, dz)` the site takes off x, y and the heights (zeros in the `crs` frame) |
| `site.languages` | the languages of the page |
| `site.elevations` | one dict per elevation or section of the chunk on the site: `elevation` (its id in the chunk), `section` (its id on the site), `name`, `kind`, `heights` (`v` is the true height) |
| `site.xy(x, y)`, `site.height(z)`, `site.position(p)` | a point or a height of the chunk in the frame of the site |
| `site.uv(elevation, u, v)` | a point of an elevation as the site shows it (`v` taken down as the heights when it is the true height) |

Use them for the numbers a plugin writes itself in a table or a page - the heights above all - so that they agree
with the plan, the DEM and the sections of the page and never tell the true place in a local site. Geometries are
given in the coordinates of the chunk all the same: the site moves and checks them itself.

- A `"layer"` with `"elevation": <id of an elevation or section of the chunk>` goes on that elevation in the tab
  *Sezioni e prospetti*, its features in the `(u, v)` metres of the elevation (`v` the true height when the elevation
  keeps them, as `chunk.meta["elevations"]` and the drawings of the elevation): a tick, its legend and its attributes
  on a click as on the plan. The same `id` can go on several elevations, one contribution each. The site leaves out
  a layer on an elevation it does not publish, and a layer with a feature off the elevation (world coordinates given
  for `(u, v)` would go out as they are); both said in the notes.
- A value - of an attribute, of a cell, a `label` - can be `{"it": ..., "en": ...}`, as a title: the page shows the
  one of its language, the other when only one is given. A legend matches a value in two languages by either text.
- The `html` of a page can be `{"it": ..., "en": ...}`: a page per language.

A provider of the first form (one argument) works as before. A plugin that wants the second form and still runs on
older programs looks for it:

```python
def activate(self, context):
    hook = getattr(context, "site_hook", 1) if hasattr(context, "add_site_contributions") else 0
    if hook >= 2:
        context.add_site_contributions(self.site_with_frame, with_site=True)
    elif hook == 1:
        context.add_site_contributions(self.site)  # the plan only, values in one language

def site_with_frame(self, chunk, site):
    out = []
    for e in site.elevations:
        out.append({"kind": "layer", "id": "decay", "elevation": e["elevation"], "title": {"it": "Degrado", "en": "Decay"},
                    "features": decay_areas_in_uv(chunk, e["elevation"]),  # (u, v) of the elevation
                    "legend": {"field": "term", "items": [{"value": "Esfoliazione", "colour": "#aa00ff",
                                                            "title": {"it": "Esfoliazione", "en": "Exfoliation"}}]}})
    out.append({"kind": "table", "id": "heights", "title": {"it": "Quote", "en": "Heights"},
                "rows": [{"term": {"it": "Esfoliazione", "en": "Exfoliation"}, "top": site.height(z)} for z in tops(chunk)]})
    return out
```

The tests carry one of this form too (`tests/test_site_more.py`, class `OnElevation`).

**Groups of the units, for their volumes** (since 2.1.0, `site_hook` 3). A contribution of the kind
`"unit_groups"` groups the stratigraphic units; the groups colour the volumes of the units in the 3D view of the
site (product `proxies`, [Unit records and volumes](gui/web-publish.md#unit-records-and-volumes)) and give their
legend, with a switch per group:

```python
{"kind": "unit_groups", "id": "epochs", "title": {"it": "Epoche", "en": "Epochs"},
 "groups": [{"name": "e1", "title": "Epoca I", "colour": "#d62728",
             "units": [{"tipo": "US", "us": "12", "area": "1"}, {"us": 14}]},
            {"name": "e2", "title": {"it": "Epoca II", "en": "Epoch II"}, "colour": "#1f77b4",
             "units": [{"tipo": "USM", "us": "3"}]}]}
```

A unit is named by its type (`"US"` when not given) and its number, compared as text, spaces trimmed; with its
area when the plugin knows it, and then the area of the volume must agree when it has one. A unit named by two
groups belongs to the first; a unit with no volume is ignored; the volumes in no group keep the colours of the
program, in a last group *Senza gruppo* / *No group*. A `colour` that is not `#rrggbb` takes the colour of the
program by the index of the group; a group without a `name` is left out. One set of groups a chunk: a second
`unit_groups` contribution for the same chunk is left out with a note; groups for a chunk without volumes are
ignored. The names and titles are cleaned as every text, and nothing of it is written under `data/plugins/`: the
groups go into `proxies.json` and the layer of the volumes in `site.json`. In this step the groups colour only the
volumes: the polygons of the plan keep their style. The blender-em plugin uses it for the epochs of its `em.json`.

**Names of the units** (`site_hook` 4). A contribution of the kind `"unit_names"` says what the units are called in the
list of the elements of the 3D view ([Taking a reconstruction apart](gui/web-publish.md#taking-a-reconstruction-apart)):

```python
{"kind": "unit_names", "id": "em",
 "units": [{"tipo": "USVs", "us": "5", "area": "1", "title": {"it": "Tetto", "en": "Roof"}},
           {"tipo": "USVs", "us": "1", "title": {"it": "Muro sud", "en": "South wall"},
            "family": {"it": "Muri", "en": "Walls"}}]}
```

The units are named as in the groups. `title`: what the unit is, in a few words (80 characters at most), used when the
unit has no definition in a record of PyArchInit. `family` (optional): its kind, or the unit it completes; the
elements of one family are together in the list, with a box for all of them. `sito` (optional, never published): the
name is for the unit of that site only; give it when two sites of the project have the same number. Title and family are a text or a text in each
language, cleaned as every text and published as written: never the name of a person. They go into `proxies.json`.

An older program does not know this kind and leaves the contribution out with a note, so a plugin that may run on
one gives it only when the hook says so:

```python
def activate(self, context):
    self.context = context
    hook = getattr(context, "site_hook", 1) if hasattr(context, "add_site_contributions") else 0
    if hook >= 2:
        context.add_site_contributions(self.site_with_frame, with_site=True)

def site_with_frame(self, chunk, site):
    out = [...]  # layers, tables, pages as above
    if getattr(self.context, "site_hook", 1) >= 3:  # 2.1.0 and later: the groups of the units
        out.append({"kind": "unit_groups", "id": "epochs", "title": {"it": "Epoche", "en": "Epochs"},
                    "groups": epochs_of(chunk)})
    return out
```

### In the IFC of the project

Since 2.2.0 (`context.ifc_hook` 1) a plugin adds its elements to the IFC 4.3 file of the whole project
(*File > Esporta > IFC del progetto*, `ppg ifc-project`, see [BIM](bim.md#the-ifc-of-the-project)) and to
every IFC the program's writer builds, with `context.add_ifc_contributions(provider, stage="elements")`.
`provider(chunk, ifc)` is called for every chunk in the file; `stage` is when, in the order in which
hosts become available:

1. the program, before: the skeleton (one project, one site, one origin and georeference), the survey
   models, the spot heights;
2. `"elements"`: surveyed building elements others can be hosted on (walls);
3. `"surfaces"`: things on the faces of walls (decay, with a whole-face stand-in when no wall exists);
4. `"openings"`: voids and fillings that need a wall;
5. the program, after: the stratigraphic units (not those a plugin registered), groups, materials,
   relations.

Within a stage the plugins come in name order. `ifc` is a `bim.project.ProjectIfc`:

| Member | What it gives |
| --- | --- |
| `file`, `schema` | the `ifcopenshell.file` (`IFC4X3_ADD2`) |
| `origin`, `crs`, `local`, `to_file(points)` | the file's origin (world) and system; world -> file coordinates |
| `contexts` | `{"Body", "Axis", "Box", "Annotation"}` |
| `site`, `structure(name=None)`, `zone(area)` | the containers: the site, an `IfcBuilding` made on demand (*Strutture*, or one per name), the `IfcSpatialZone` of an excavation area |
| `placement(origin=None, x_axis=None, z_axis=None, container=None)` | an `IfcLocalPlacement` at a world point with world axes, relative to the container's placement (the site, a building, the element it is part of) |
| `global_id(*parts)`, `unit_global_id(tipo, us, area)` | the suite's stable id (a UUID 5 in `bim.project.SUITE_NAMESPACE`); the id of a unit from the `node_uuid` of its form, or None |
| `create(ifc_class, gid, name=None, predefined_type=None, object_type=None, container=None, stand_in=False, placement=None)` | the entity with its GlobalId, contained in `container` (the site; a building; a zone: contained in the site, referenced in the zone; an element: a part of it; `False`: not contained, e.g. an opening), with `PyArchInit_Source` (chunk, plugin and version); `stand_in=True` or a reason adds `PyArchInit_StandIn`. Raises `ifc.Taken` when the GlobalId is already in the file |
| `element(gid)`, `fix(entity, gid)` | the entity of a GlobalId, or None; give an entity the plugin made with IfcOpenShell a GlobalId (refused when another entity holds it) |
| `register_wall(entity, slab)`, `wall_for(point, normal=None, tol=0.05)`, `slab(entity)`, `slabs(entity)` | walls with their slab (`origin`, `u`, `v`, `into`, `thickness`, `outline` in (u, v), optional `depth`: the real one when the thickness is nominal); called again for the same wall it adds a slab (a faceted band - a cylinder, a traced path - is one wall with a slab per facet; `slabs` lists them, `slab` gives the first); the wall one of whose slabs holds a point - inside the convex hull of the outline (a door is a notch of it), from just before the face to the real depth, or twice the thickness when unknown, behind it - a surveyed one before a stand-in, then the nearest |
| `register_unit(entity, tipo, us, area=None)`, `unit(tipo, us, area=None)` | the element that represents a stratigraphic unit: the program writes no proxy or surface for it, and its relations point at it |
| `add_mesh(entity, vertices, faces, colour=None)`, `pset(entity, name, props)`, `quantities(entity, name, values)`, `style(rep, colour)`, `material(entity, name)`, `group(entity, name)` | the program's helpers (world vertices put in the entity's placement; one style, material, group per name) |
| `options`, `language`, `note(text)` | the export's options (`options["plugins"][name]` for the plugin's own), its language, a line for the report |

**One GlobalId, one element.** `create` refuses an id already in the file: look first with `element(gid)`
(the id another plugin wrote, e.g. a wall's) and `wall_for(point, normal)`, and write a stand-in
(`stand_in=...`, registered with `register_wall`) only when both find nothing, so that a later stage can
host on it. Name the sets `PyArchInit_*`, not `Pset_`/`Qto_` (reserved by buildingSMART).

GlobalIds the plugin sets itself (with `create`, `fix`, or `GlobalId=` in `ifc.file.create_entity`) are
kept as they are. What the host's helpers make (property sets, containment, materials, groups) and what
IfcOpenShell gives a random id while the provider runs (`ifcopenshell.guid.new`: `api.pset.add_pset`,
`api.root.create_entity` without an id, `api.aggregate.assign_object`...) get an id derived from their owners,
so an export made again replaces and never adds. A GlobalId already in the file set by the plugin, or a change of
an id already written (other than with `fix`), makes the provider fail.

**Threads.** The providers run in a worker thread (the window exports in the background): never touch a
widget from them - read the chunk, write the file.

**Failures.** Each call runs in a transaction of the file: a provider that raises is undone (nothing of it
stays, its registrations are put back) and the report says "plugin X left out of chunk Y"; the error goes
to the log. An installed plugin without the hook that writes IFC on its own is listed in the report as
adding nothing, with "update the plugin". Taken out when the plugin is disabled; also in the command line.

```python
def activate(self, context):
    if getattr(context, "ifc_hook", 0) >= 1:  # 2.2.0 and later
        context.add_ifc_contributions(self.walls_ifc, stage="elements")

def walls_ifc(self, chunk, ifc):
    for wall in my_walls(chunk):
        gid = ifc.global_id(chunk.key, wall.id)          # stable: the same id at every export
        if ifc.element(gid) is not None:                  # already in the file: one GlobalId, one element
            continue
        box = ifc.structure()                             # IfcBuilding "Strutture", made on demand
        e = ifc.create("IfcWall", gid, wall.name, predefined_type="SOLIDWALL", container=box,
                       placement=ifc.placement(wall.origin, x_axis=wall.u, z_axis=wall.up, container=box))
        ifc.add_mesh(e, wall.vertices, wall.faces, colour=(0.7, 0.6, 0.5))   # world coordinates
        ifc.pset(e, "PyArchInit_Masonry", {"Tecnica": wall.technique})
        ifc.register_wall(e, {"origin": wall.origin, "u": wall.u, "v": wall.up, "into": wall.into,
                              "thickness": wall.thickness, "outline": wall.outline_uv})
```

A plugin's own IFC export can go through the same writer with only itself as contributor
(`bim.project.write_contributions_ifc(chunk, path, [(name, stage, provider)], extent=points, options={"plugins":
{name: selection}})`: the chunk's system and the project's site, the origin from `extent`, the world points of its
elements), so that its file and the project file give an element the same GlobalId.

### In the AI assistant

Since 2.4.0 (`context.assistant_hook` 1) a plugin gives the [AI assistant](gui/assistant.md) tools of its own with
`context.add_assistant_tools(provider)`. Every time the assistant prepares its tools, `provider(document)` is called
with the open project (None when there is none) and returns a list of `PluginTool`
(`pyarchinit_photogrammetry.assistant.plugin_tools`):

| Field | What it is |
| --- | --- |
| `spec` | an `assistant.providers.ToolSpec(name, description, parameters)`: what the model sees - a name (letters, digits, `_`), a description that says when to use it, `parameters` a JSON schema of type object |
| `run(arguments)` | called with the arguments the model gave (a dict); returns a JSON-able dict, the result. An exception becomes `{"error": ...}` for the model, the conversation goes on |
| `local_frame` | `False` (default): the result is filtered as every other fact: coordinates, extents and heights are recognised by the name of their key (`bounds`, `location`, `position`, `x`, `lat`, `easting`, `elevation`...) and taken out, with WKT geometries. Numbers under other keys (`matrix_world`, `bound_box`, `co`, `verts`, `offset`...) are not recognised and reach the model: a tool must not return absolute coordinates under them. `True`: the result is in the shifted local frame of the project (a scene in Blender, say): its coordinates, extents and heights reach the model, since without the shift they place nothing on the Earth; the shift itself (`ppg_shift`, `BL_x_shift`..., any key with `shift` holding numbers), the system (`crs`, `epsg`), WKT geometries, the keys with lat, lon, latitude, longitude, easting, northing, gps or gnss in their name, any list holding a number beyond 100 000 (a vector, a matrix, vertices, a name with its place) whatever its key - the records in a list are filtered one by one - and a single number beyond it under a coordinate key are still taken out. A single number under another key, or degrees of latitude written under a key such as `location`, are not recognised: do not return absolute coordinates from such a tool |
| `rounds` | the rounds of tool calls a request may need when this tool is offered (0: the assistant's own limit); the largest asked raises the bound of the turn |
| `changes` | since 2.5.4 (`context.assistant_hook` 2): what a call that did not answer `error` changed, for the line *From the program* under the answer ([What was really changed](gui/assistant.md#what-was-really-changed)), whatever the model writes. `False`: nothing, the tool only reads; a function `changes(arguments, result)` -> a few words for the user in the language of the interface, or None when that call changed nothing; `True`: always, and the name of the tool is told; `None` (default): not said, and the user reads that the program does not know, also when it answers `error`. An `error` answer that has a `done` field (what was made before it failed) is given to the function too, so that a batch half done says its changes With an older program do not pass it: `PluginTool` does not know the field |
| `where` | since 2.5.4: the other program the changes are in (`"Blender"`), for *No change was made in Blender or in the project*; when a tool that was called does not say it, the line says no place |

The model sees each tool as `<plugin>_<name>` (two plugins hardly take the same name; when they do, the first keeps it);
a name longer than 64 characters, one with other characters than letters, digits, `_` and `-`, or one of the program's
own tools is left out (written in the log). The tools of plugins are offered only when the assistant has a window (not
in `ppg assistant ask`), the names of people and the paths in their results follow the rules of [What leaves the
computer](gui/assistant.md#what-leaves-the-computer), and a placeholder in an argument (`chunk 1`) reaches `run` as the
real name. A provider that fails is written in the log and left out: the assistant keeps working without its tools; they
go away with the plugin.

`provider(document)` and `run(arguments)` are called from the assistant's thread, not the interface thread: no widgets
and no Qt calls there (`context.call_in_gui` for anything that touches the window). `run` must also time out on its own - a
request to another program, a socket, a long computation: *Stop* is checked only between rounds of tool calls, so a
`run` that never returns holds the assistant.

```python
from pyarchinit_photogrammetry.assistant.plugin_tools import PluginTool
from pyarchinit_photogrammetry.assistant.providers import ToolSpec

def activate(self, context):
    if getattr(context, "assistant_hook", 0) >= 1:   # 2.4.0 and later
        context.add_assistant_tools(self.assistant_tools)

def assistant_tools(self, document):
    if document is None:
        return []
    spec = ToolSpec("scene_objects", "The objects of the scene open in Blender, with their extents in the "
                    "local frame of the project.", {"type": "object", "properties": {}})
    return [PluginTool(spec, lambda arguments: self.link.objects(timeout=10), local_frame=True, rounds=12)]
```

### Compatibility

`Plugin.api` is the plugin API the plugin was written for (`pyarchinit_photogrammetry.plugins.API_VERSION`,
now 1): a program with an older API refuses the plugin with a message. The index also gives the
oldest version of the program a plugin works with (`min_app`): a plugin that uses the methods marked
"since 1.3.2" asks for `min_app` 1.3.2, one that uses `on_refresh` 1.3.3, one that uses those "since 1.3.4"
1.3.4, `add_rasters` and `rasters` 1.4.0, `add_units` 1.5.0, `orient`, `on_transform_changed` and `free_drawings` 1.7.2, `add_rail_group` and `add_action` after `activate` 1.7.4, `add_site_contributions` 1.10.0 (1.7.3 and older
ignore an action added later), `shown_elevation`, `show_elevation`, `elevations`, `elevation_drawings` and `add_units(elevation=)` 1.10.0, `add_units(elevation=Context.PLAN)` (units of the plan while an elevation is shown: they are drawn when the plan is shown again) and `supports(feature)` 1.10.1, the site contributions of the kind `unit_groups` (`site_hook` 3) 2.1.0 and
`unit_names` (`site_hook` 4) 2.5.2, `add_ifc_contributions` (`ifc_hook` 1) 2.2.0, `add_assistant_tools` (`assistant_hook` 1) 2.4.0, `PluginTool.changes` (`assistant_hook` 2) 2.5.4 - `Context.FEATURES`: `elevation-drawings`, `elevation-removal-takes-drawings` (removing an elevation removes the drawings kept with it), `plan-units-while-elevation`, `plate-legend` (2.5.2), `layer-register` (2.2.0: `publish_layer`, `withdraw_layer`, `layers`); with an older program `getattr(context, "supports", None)` is None. The plugins written before 1.3.4 put their pane among the tabs of the window with
`window.left_tabs.addTab(pane, icon, title)`, show it with `window.left_tabs.setCurrentWidget(pane)`
followed by `window.d_work.show()` and `window.d_work.raise_()`, and take it away with
`removeTab(indexOf(pane))`: since 1.3.4 every pane is a dock of its own, and these calls still work -
they make, show and remove the dock of the pane.

## Publishing a plugin

1. Build a pure-Python wheel: `python -m build --wheel` (`dist/ppg_chunk_summary-0.1.0-py3-none-any.whl`).
2. Attach it to a release of your repository (or publish it on PyPI).
3. Open a pull request on the [plugin repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins)
   adding your entry to `index.json`:

   ```json
   {
     "name": "chunk-summary",
     "title": "Chunk summary",
     "description": "Photos, aligned photos, markers and products of the chunk",
     "i18n": {"it": {"title": "Riepilogo del chunk", "description": "Foto, foto allineate, marker e prodotti del chunk"}},
     "version": "0.1.0",
     "author": "Your Name",
     "homepage": "https://github.com/you/ppg-chunk-summary",
     "license": "GPL-2.0-or-later",
     "api": 1,
     "min_app": "1.1.0",
     "requires": [],
     "wheel": "https://github.com/you/ppg-chunk-summary/releases/download/v0.1.0/ppg_chunk_summary-0.1.0-py3-none-any.whl",
     "sha256": "the output of: shasum -a 256 ppg_chunk_summary-0.1.0-py3-none-any.whl"
   }
   ```

   `name` is the name of the entry point, `requires` lists the modules the plugin imports beyond
   those of the program, `i18n` gives title and description in other languages (shown when the
   interface speaks them). `python scripts/make_entry.py WHEEL_URL --write` in the plugin repository
   makes the entry from the wheel. The repository checks the entry when the pull request is opened:
   the hash, the entry point, and that the plugin starts with the program. Only the maintainer
   merges: that is the approval. A plugin can also live in the plugin repository itself, under
   `plugins/` (see its README); [`template/`](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/template)
   there is the plugin `ppg plugins new` starts from.
