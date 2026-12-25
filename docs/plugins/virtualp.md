# VirtualP: presenting an excavation live

VirtualP turns the units of your project into a presentation that opens in the browser: the reconstruction stands
beside you, you point at it with your hands in front of the webcam, take it apart and rebuild it by phases, open
the photos, videos and documents of the units, and talk about it with **Jarvis**, a voice assistant. The pages of
the presentation are in Italian.

![The presentation of an example tower, with Jarvis's controls on the right](../img/plugins/virtualp/show.png)

## What you need

- pyarchinit-photogrammetry 2.5.7 or later, with the **VirtualP** plugin [installed](guides.md#install).
- The volumes of the units (**US proxies** pane). With a PyArchInit database connected the forms, phases,
  relations and attached photos come too.
- A browser (Chrome recommended), a webcam for the hands, a microphone for the voice.
- For Jarvis: an OpenAI key, paid per use.

## Preparing and presenting

1. Make the units' volumes with **US proxies** and save the project.
2. **Plugins > VirtualP > Present in VirtualP**: the builder opens, where you order the scenes, add plans by phase
   (GeoJSON polygons or one image per phase) and attach photos, videos and PDFs to the units.
3. Press **Presenta** and allow the webcam. **Prova con il mouse** works without it.

**Open the example** lets you try everything on an invented tower. The fixed spoken phrases (without OpenAI) need a
model downloaded once: **Download the voice** (47 MB).

## Hands

| Gesture | What it does |
|---|---|
| Index finger | highlights a unit |
| Index and middle | show its form |
| Thumb and index together | move it |
| Four fingers sideways, thumb in | turn the model |
| Palm to the webcam | moves everything |
| Closed fist held | rebuilds by phases |
| Fist opening | takes apart, by periods when there is more than one |
| Two index fingers drawing apart | takes apart, following the fingers |
| Two pinches | enlarge and shrink |
| Finger held on a button | presses it |

*Entra* (or `E`) takes you inside the model. *Cosa dire* (`D`) shows the phrases valid at that moment.
Keys: `S` take apart, `C` rebuild, `R` reset, `H` hide the buttons, `F` full screen, `Esc` back.

## Jarvis: talking with the presentation

### The OpenAI key

Jarvis uses the key of the program's assistant. In the **Assistant** pane choose an OpenAI model, paste the key and
save: it stays in the computer's keyring. The browser page never sees it.

### Switching it on

In the presentation press **Jarvis**. The first time a notice says what is sent to OpenAI: press again to start.
Jarvis speaks Italian.

- **Microphone on key**: hold `J`, or the **Tieni per parlare** button with the mouse or a finger, and release when
  done.
- **Always listening**: you speak and it understands when you have finished. Handy alone or with headphones; in a
  crowded room use the key.
- **Language of the answers**: the **Risponde in ...** button (Italian, English, Spanish, French, German, Arabic):
  it answers in that one whatever you speak.
- **Complete** or **cheaper** voice: chosen before starting.

### What to ask

- Show a unit and say what it covers, take the tower apart, show only the second phase, open the photo of the
  hearth, go to page three and sum it up.
- "Are there problems in the project?": it checks alignment, markers, DEM, clouds and model and suggests what to do.

Check what it says: it is a language model and can be wrong.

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
the browser asks, choose the presentation's tab. The sounds of videos are not in the audio. You can also ask for a
picture of the view open in the program.

### What leaves your computer, and what it costs

While Jarvis is on, the room's audio and what it reads of the project go to OpenAI as they are: names, texts,
documents, coordinates, file names. You pay per use on your key. It switches off after five minutes of silence.
Without Jarvis, webcam and microphone are processed on your computer only.

## When something is wrong

- **Jarvis is missing or says to open the presentation from the program**: open it from **Plugins > VirtualP**, not
  from a saved address.
- **No key / OpenAI refuses it**: register it again in the Assistant pane.
- **Hands do not respond**: check the camera permission in the browser; mouse and keys work.
