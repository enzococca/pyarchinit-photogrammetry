# VirtualP: presenting an excavation live

VirtualP turns the units of your project into a presentation that opens in the browser: the reconstruction stands
beside you, you point at it with your hands in front of the webcam, take it apart and rebuild it by phases, open
the photos, videos and documents of the units, add maps, timelines, charts and comparisons, and talk about it with
**Jarvis**, a voice assistant. The pages of the presentation are in Italian.

![The presentation of an example tower, taken apart by period](../img/plugins/virtualp/show.jpg)

This page describes VirtualP 0.5.0. The screenshots show the example tower (invented), with a few trial scenes added.

## What you need

- pyarchinit-photogrammetry 2.5.7 or later, with the **VirtualP** plugin [installed](guides.md#install).
- The volumes of the units (**US proxies** pane). With a PyArchInit database connected the forms, phases, relations
  and attached photos come too (the first four of each unit).
- A browser (Chrome recommended), a webcam for the hands, a microphone for the voice.
- For maps and searches: the internet.
- For Jarvis: an OpenAI key, paid per use.

## Preparing and presenting

1. Make the units' volumes with **US proxies** and save the project.
2. **Plugins > VirtualP > Present in VirtualP**: the builder opens.
3. Order the scenes, add new ones, attach photos, videos and PDFs to the units.
4. Press **Presenta** and allow the webcam. **Prova con il mouse** works without it.

![The builder: scenes on the left, preview in the middle, the scene's settings on the right](../img/plugins/virtualp/builder.jpg)

**Open the example** lets you try everything on an invented tower. The fixed spoken phrases (without OpenAI) need a
model downloaded once: **Download the voice** (47 MB).

When the chunk has a model, its part around the units goes too, textured and fixed: it is what is there today. The
textured survey needs Open3D: the packaged application has it, with `pip` install
`pyarchinit-photogrammetry[mesh]`.

## The scenes

The project's model is one scene. In the builder you can add text slides or large images, screens around you, videos,
comparisons, timelines, charts, plans by phase, maps, a 3D model from a file (GLB, glTF, OBJ, STL, PLY, FBX) or from a
folder, and import PowerPoint and PDF files. Six drafts help you start.

### Plans by phase

Add the GeoJSON polygons of the units, or one image per phase. While presenting you pick a phase or see them all.

![The plan by phase, with the period buttons](../img/plugins/virtualp/plan.jpg)

### Maps

A **Mappa** scene goes down from the region to the site, with relief and buildings. It can carry the surroundings
with photos and text, an orthophoto (GeoTIFF or image) and the 3D model set in its place. **Più vicino** (closer),
**Più lontano** (farther), **Intorno** (around, `I`) and **Satellite** move it.

![The map arrived on the old town of San Gimignano](../img/plugins/virtualp/map.jpg)

### Charts and timelines

A chart is made from a table you type, paste from Excel or take from a CSV; **Tabella** shows the numbers. A timeline
has events with date, text and photo, browsed one at a time.

![A column chart with example numbers](../img/plugins/virtualp/chart.jpg)

### Before and after

Two images on top of each other: drag the slider, or pinch, to uncover one or the other.

![Two views of the example tower with the slider half way](../img/plugins/virtualp/compare.jpg)

### The collection

Under **Aspetto** you put photos, finds, plans, people and PDFs that are not slides: ask Jarvis for them while
presenting.

## The model while presenting

- **Smonta** (take apart) and **Ricostruisci** (rebuild), by periods when there is more than one.
- **Entra** (or `E`): walk through the rooms with your palm, change floor with a flat hand.
- **Misura** (or `L`): two points, an area by points, one piece or the whole model. If the model is not in metres,
  type in the builder what one of its units is worth.
- **Materiali veri** (in the builder): the textures instead of the hologram. With both the remains and the rebuilt
  pieces, you go from **Insieme** (together) to **Com'è oggi** (as it is today) to **Ricostruita** (rebuilt); taking
  apart lifts the reconstruction while the remains stay.
- **Photos, videos, PDFs**: from a unit's form, hold your finger on the thumbnail (or `M`). Videos pause and
  restart, a PDF goes to the page you want.
- **Reading aloud**: with a PDF open, **Leggi** (or `L`) reads the chosen paragraph, or the page, with an Italian
  voice of the computer; the text does not leave it.

## Hands

| Gesture | What it does |
|---|---|
| Index finger | highlights a unit |
| Index and middle | show its form; again, on the same piece or on nothing, close it |
| Closing the hand on the piece you point at (pinch or fist) | takes it; open to let go |
| Open hand twisting on itself, as when screwing | turns the model |
| Closed fist, with no piece pointed at | holds the model: twist or move sideways to turn, bend the wrist or move up and down to tilt |
| Two index fingers drawing apart / closer | take apart / put together, following the fingers |
| Two closed hands, fists or pinches | enlarge or shrink; moved together, move everything |
| Finger held on a button | presses it |
| Open, still hand | rest: does nothing |

Rebuilding and the views from above or below are asked with the buttons or by voice. Under **Aspetto** you can choose
**Solo indicare** (point only) or **Indicare e girare** (point and turn).

### You on screen

**Tu in piccolo** (`N`, or «mettimi in piccolo») takes you to the bottom right, inside a ring of light; once more
(«nascondimi») you disappear, then you come back («figura intera»). The hands always work on the whole screen. While
Jarvis explains you step aside and then return. How to start is chosen under **Aspetto**, **Quanto ti si vede**.

### Fixed phrases, mouse and keys

**Cosa dire** (`D`) shows the phrases valid at that moment, in Italian: «smonta», «ricostruisci», «vista dall'alto»,
«unità sette», «azzera». With the mouse: hovering points, a click pinches, the wheel zooms. Keys: `S` take apart,
`C` rebuild, `R` reset, `G` turn, `H` hide the buttons, `F` full screen, `Esc` back.

## Jarvis: talking with the presentation

### The OpenAI key

Jarvis uses the key of the program's assistant. In the **Assistant** pane choose an OpenAI model, paste the key and
save: it stays in the computer's keyring. The browser page never sees it.

### Switching it on

In the presentation press **Jarvis**. The first time a notice says what is sent to OpenAI: press again to start. The
settings are under **Opzioni**, above the button.

![Jarvis's settings: microphone, voice, language and execution](../img/plugins/virtualp/options.jpg)

- **Microfono: a tasto** (on key): hold `J`, the button with the mouse, or your finger on it, and release when done.
  **Microfono: sempre** (always listening): it understands by itself when you have finished; in a crowded room use the key.
- **Voice**: complete, cheaper or **continuous conversation** (GPT-Live). In continuous conversation the microphone
  is always open, you can interrupt by speaking and you choose the voice; it costs more.
- **Language of the answers**: Italian, English, Spanish, French, German or Arabic, whatever you speak.
- **Esegue subito** (does it at once) or **Chiede conferma** (asks first), see below.

### What to ask

It knows the whole presentation, not only the open scene, and looks at the screen when needed. It speaks Italian
unless you choose another language.

- Show a unit and say what it covers, take the tower apart, open the photo of the hearth, go to page three.
- "Are there problems in the project?": it checks alignment, markers, DEM, clouds and model and suggests what to do.
- "Take us from Tuscany to San Gimignano": opens the map and goes down step by step.
- "Search the web…", "show me pictures of…": answers with their sources, pictures from Wikimedia Commons with author
  and licence.
- "How many vessels are in unit 12?": queries the connected PyArchInit database, read-only; personal data of the
  inventories stay out.
- "Give a three-minute guided tour": it tells the story, moving scenes and model. "Stop the tour", `Esc` or an arrow
  key stops it. The **Appunti per Jarvis** (notes) of a scene, written in the builder, are not shown: it uses them to
  tell it.
- "Translate into English" (`U`): subtitles for a foreign audience while you speak, with a voice too.
- In the builder: "add a slide about the foundation", "put a map from Umbria to Assisi", "undo".

Check what it says and what it finds: it is a language model and can be wrong.

### Having it do things

With the project open in the program it can show views, select photos, draw stones, build the DEM, orthomosaic,
clouds or model, segment units, export, run a script and save.

![The confirmation card, with the code of a script](../img/plugins/virtualp/card.png)

- **What you ask is done at once** (button **Esegue subito**). Press it to get **Chiede conferma**: then whatever
  changes the project waits for its card, by mouse, finger or `Enter`; `Esc` refuses.
- **A script** written by the model is always confirmed, by mouse or keyboard. Read it: it runs with all your rights.
- What the program can undo is undone from **Edit > Undo**. The dialogs asking where to save files open in the
  program.

### Pictures and recordings

**Foto** and **Registra** save pictures and films, with your voice and Jarvis's, in `virtualp/registrazioni` of the
project. The browser captures only after a click or a key: when you ask by voice an **Avvia** button appears. When
the browser asks, choose the presentation's tab. The sounds of videos and of reading aloud are not in the audio. You
can also ask for a picture of the view open in the program.

## What leaves your computer, and what it costs

The plugin's server answers your computer only. Without Jarvis, webcam and microphone are processed there.

- **While Jarvis is on**, the room's audio, the texts of the presentation, the screen when it looks at it and what it
  reads of the project and the database go to OpenAI as they are: names, texts, documents, coordinates, file names.
  With translation on, also your voice while you speak to the audience. You pay per use on your key. It switches off
  after five minutes of silence, ten in continuous conversation.
- **Maps and searches** start only when you use them, and the services see your network address and what you ask:
  OpenStreetMap (place names), OpenFreeMap, Mapterhorn and EOX (map, relief, satellite), Wikipedia and Wikimedia
  Commons. The EOxCloudless satellite layer is **for non-commercial use only**. Keep the credits on the map visible.

## When something is wrong

- **Jarvis is missing or says to open the presentation from the program**: open it from **Plugins > VirtualP**, not
  from a saved address.
- **No key / OpenAI refuses it**: register it again in the Assistant pane.
- **Hands do not respond**: check the camera permission in the browser; mouse and keys work.
