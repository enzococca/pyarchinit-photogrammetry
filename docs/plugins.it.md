# Plugin

Un plugin è un pacchetto Python che aggiunge qualcosa a pyarchinit-photogrammetry senza modificarlo:
azioni nei menu della finestra (menu *Plugin*), comandi della riga di comando (`ppg plugin NOME`),
formati di esportazione (*File > Esporta > Dai plugin*), lavori lunghi in background con la barra di avanzamento,
impostazioni proprie. I plugin sono raccolti nel repository
[pyarchinit-photogrammetry-plugins](https://github.com/enzococca/pyarchinit-photogrammetry-plugins),
di cui il programma legge l'indice.

Questa pagina spiega come installare e scrivere i plugin. Come usarli passo per passo - i dati che
servono, i dialoghi, come leggere i risultati - sta nelle [Guide ai plugin](plugins/guides.md).

## Installare i plugin

* Nella finestra: *Strumenti > Plugin...* elenca i plugin installati (attivi, disattivati, o l'errore
  che ne ha tenuto fuori uno) e quelli del repository dei plugin: *Installa / aggiorna*, *Attiva / disattiva*,
  *Rimuovi*. Le modifiche valgono dal prossimo avvio (*Riavvia ora*).
* Dalla riga di comando:

  ```bash
  ppg plugins available          # i plugin dell'indice
  ppg plugins install NOME       # nella cartella dei plugin del programma
  ppg plugins update [--dry-run] # versioni più nuove dei plugin installati (sotto)
  ppg plugins list               # installati, attivi o no
  ppg plugins disable NOME       # conservato, non caricato
  ppg plugins remove NOME
  ppg plugin                     # i comandi che i plugin mettono a disposizione
  ppg plugin COMANDO ARGOMENTI...
  ```

* Con pip, in un ambiente Python: `pip install some-ppg-plugin`: il programma lo trova dal suo
  entry point.

Il programma installa i plugin in una cartella propria (`~/Library/Application Support/pyarchinit-photogrammetry/plugins`
su macOS, `%LOCALAPPDATA%\pyarchinit-photogrammetry\plugins` su Windows, `~/.local/share/...` su
Linux): l'applicazione impacchettata non ha pip. Un plugin che sta lì vince su uno con lo stesso nome
installato con pip. Così si possono installare solo i plugin in puro Python (wheel `-py3-none-any`),
che possono usare i moduli che il programma porta con sé (numpy, SciPy, OpenCV, Open3D, pycolmap, rasterio,
shapely, pyproj, SQLAlchemy, PySide6, ...).

**I plugin sono codice Python con gli stessi diritti del programma: installa solo quelli di cui ti fidi.**
`PPG_NO_PLUGINS=1` avvia il programma senza nessun plugin (`PPG_PLUGINS_ENVIRONMENT=0`: solo quelli
della cartella dei plugin, nessuno installato con pip); un plugin che fallisce all'avvio viene segnalato
(nel log e in *Strumenti > Plugin*) e lasciato fuori, il programma va avanti.

## Aggiornamenti

Dalla versione 1.6.2 i plugin installati dal programma si aggiornano da soli. Il programma guarda l'indice dei plugin insieme al suo
controllo di una versione nuova: al massimo una volta al giorno, qualche secondo dopo l'avvio, e subito con
*Aiuto > Controlla aggiornamenti...*. L'indice viene letto in background, la finestra resta libera.
*Aiuto > Controlla gli aggiornamenti all'avvio* e `PPG_NO_UPDATE_CHECK=1` spengono il controllo giornaliero.

* Una versione più nuova di un plugin **installato dal programma** viene scaricata, controllata con il suo SHA-256
  e tenuta da parte. Diventa il plugin al **prossimo avvio** del programma, prima che giri qualunque plugin.
  Ogni copia del programma che parte mette a posto gli aggiornamenti - anche una partita mentre una finestra è
  aperta (un secondo doppio clic su un progetto in Windows, `ppg plugin NOME` in un terminale): la finestra già
  aperta tiene i moduli che ha caricato, quindi riavviala. Un riepilogo dice che cosa è stato scaricato; *Riavvia
  ora* chiude la finestra e la riapre con il progetto aperto.
* Un plugin installato **con pip** non viene mai toccato. Un plugin che hai disattivato viene aggiornato e resta
  disattivato.
* Un aggiornamento che richiede un programma più nuovo aspetta. Non viene scaricato: il riepilogo lo elenca sotto
  *In attesa*, con il motivo (per esempio la versione del programma che serve).
* Un plugin **nuovo** nell'indice viene solo annunciato, una volta. Il programma non installa mai un plugin da
  solo: *Apri il gestore dei plugin* nel riepilogo porta a *Installa / aggiorna*. Il primo controllo registra
  soltanto che cosa contiene l'indice: non annuncia nessun plugin come nuovo (gli aggiornamenti e i plugin che
  aspettano vengono detti, come a ogni controllo).
* Il riepilogo compare per ciò che è nuovo. Un plugin che aspetta un programma più nuovo, un aggiornamento che si
  potrebbe installare ma non è stato installato (l'interruttore qui sotto è spento) e un aggiornamento fallito
  vengono detti **una volta** per ogni versione - uno fallito, una volta per ogni messaggio - e di nuovo solo quando
  l'indice ha una versione più nuova del plugin. *Aiuto > Controlla aggiornamenti...* li mostra di nuovo tutti, e
  gli aggiornamenti scaricati prima che aspettano il riavvio. Finché è aperta una finestra di dialogo, il riepilogo
  aspetta che si chiuda.
* L'interruttore *Aiuto > Aggiorna i plugin da soli* (acceso finché non lo spegni) decide se le versioni più nuove
  vengono scaricate. Spento, il riepilogo le elenca sotto *Aggiornamenti disponibili* e si installano da
  *Strumenti > Plugin...*, come prima. Spegnerlo toglie anche gli aggiornamenti già scaricati che aspettano il
  riavvio: una riga nel log li nomina.
* In *Strumenti > Plugin...* un aggiornamento già scaricato compare nella colonna *Note* come pronto, attivo dal
  prossimo avvio.

Dalla riga di comando `ppg plugins update` fa lo stesso controllo e scarica le versioni più nuove (con `--dry-run`
dice soltanto quali si potrebbero aggiornare); `ppg plugins available` segna i plugin installati che ne hanno una
più nuova. `ppg plugin NOME` scrive una riga per ogni aggiornamento che mette a posto.

## Iniziare un plugin: `ppg plugins new`

Il programma scrive il progetto di un plugin da cui partire: un piccolo plugin funzionante con le parti
scelte, i suoi test, i README in inglese e in italiano, la nota di licenza, un `.gitignore` e un workflow
GitHub che costruisce la wheel di una release.

```bash
ppg plugins new "Conta foto" --dir ~/progetti --author "Your Name" --email you@example.org \
    --description "counts the photos of a chunk" --parts action,background,command,exporter
```

`--parts` dice con che cosa parte il plugin, ognuna con un esempio funzionante: `action` (un'azione nel
menu *Plugin* che mostra un riepilogo del chunk), `background` (un'azione che legge il DEM in
background con la barra di avanzamento), `command` (`ppg plugin conta-foto PROGETTO`), `exporter` (un
formato in *File > Esporta > Dai plugin*). La cartella `ppg-conta-foto/` contiene il pacchetto `ppg_conta_foto` con la
classe `ContaFotoPlugin` e l'entry point `conta-foto`, `tests/`, `README.md`, `README.it.md`, `LICENSE`,
`.github/workflows/release.yml`. Il comando finisce con i passi successivi: `pip install -e .`
nell'ambiente del programma, `pytest -q tests`, poi la wheel e la pull request (sotto).

Nella finestra lo stesso si fa da *Strumenti > Plugin... > Nuovo plugin...*: nome, titolo, descrizione,
autore, cartella e le parti da spuntare; la cartella si apre nel gestore dei file appena è scritta.

## Scrivere un plugin

Un plugin è un pacchetto con un entry point nel gruppo `pyarchinit_photogrammetry.plugins`:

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
dependencies = []          # niente che il programma non porti già con sé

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

Mentre sviluppi, `pip install -e .` nell'ambiente del programma mette in uso il plugin dal
prossimo avvio (`ppg plugin` elenca subito il suo comando).

### Che cosa riceve `activate`

| `context.` | |
|---|---|
| `app` | lo stato condiviso con gli script: `context.app.document` è il progetto aperto, `.chunk` il suo chunk attivo ([API](api.md)) |
| `window` | la finestra principale, o `None` nella riga di comando |
| `add_action(title, callback, menu="", tip="", processing=False)` | un'azione di menu sotto *Plugin* (nel sottomenu del plugin, o in `menu`); `processing=True` la disattiva mentre gira un passo dell'elaborazione; dalla 1.7.4 anche se aggiunta dopo `activate` (entra allora nel menu e la ricerca dei comandi la trova); un plugin senza un gruppo suo nella barra degli strumenti sta nel gruppo *Plugin* della barra della vista 2D con le sue azioni (quelle con un `menu` in un sottomenu con quel nome, come nel menu *Plugin*). Solo nel thread dell'interfaccia (`activate`, un'azione, `done`), mai nella funzione data a `run` |
| `add_rail_group(key, title, icon="plugin", actions=(), view="2d")` | dalla 1.7.4: un gruppo del plugin in fondo alla barra degli strumenti della vista 2D (`view="2d"`) o della vista 3D (`"3d"`): il suo pulsante con `icon` (una `QIcon` o il nome di un'icona del programma) apre un pannello con `actions`, cioè gli oggetti `Action` restituiti da `add_action` (gli stessi del menu *Plugin*) o `QAction` del plugin; `None` traccia una linea fra le azioni, qualunque altra cosa solleva subito `TypeError`. La stessa `key` con la stessa `view` sostituisce il gruppo. Solo nel thread dell'interfaccia, come `add_action`. Un plugin con un gruppo suo non compare nel gruppo *Plugin*; i gruppi se ne vanno con il plugin; nella riga di comando vengono tenuti e non si vedono da nessuna parte; restituisce il `RailGroup` |
| `add_command(name, function, help="")` | `ppg plugin NOME ARGOMENTI...` chiama `function(*args)` con gli argomenti come stringhe; un int restituito è il codice d'uscita |
| `add_exporter(title, suffix, function)` | *File > Esporta > Dai plugin > title...*: `function(chunk, path, progress)` scrive `path` in background |
| `store_drawings()` | scrive nel progetto quello che la finestra mostra (unità e quote disegnate, pietre, sezioni) prima che un plugin legga `chunk.meta`; solo nel thread dell'interfaccia (un'azione, `done`), niente nella riga di comando; la finestra lo fa da sola prima di eseguire un esportatore |
| `run(title, function, done=None)` | `function(progress)` in background con la barra di avanzamento della finestra (subito, nella riga di comando), poi `done(result)` nel thread dell'interfaccia |
| `data_dir` | una cartella per i file del plugin |
| `settings`, `save_settings()` | un dizionario conservato da una sessione all'altra |
| `log` | un logger: i suoi messaggi vanno nel log del programma |
| `request_polygon(on_finished, on_cancelled=None, hint="")` | dalla 1.3.2: l'utente disegna un poligono sulla vista 2D con lo strumento del programma (trascina un riquadro, oppure clic per i vertici e doppio clic o Invio; Backspace toglie l'ultimo vertice, Esc annulla); `on_finished(xy)` riceve un array `(N, 2)` nelle coordinate del chunk; `on_cancelled()` quando l'utente sceglie un altro strumento o arriva un'altra richiesta; `False` se non c'è niente su cui disegnare |
| `request_line(...)`, `request_point(...)` | lo stesso per una linea di due o più vertici e per un punto (`(1, 2)`) |
| `on_raster_loaded(callback)` | dalla 1.3.2: `callback()` ogni volta che la vista 2D mostra un altro raster, una cornice vuota o niente: lì si ridisegnano i layer e le sovrapposizioni del plugin (si scollega da sola quando il plugin viene tolto) |
| `on_refresh(callback)` | dalla 1.3.3: `callback()` ogni volta che la finestra mostra di nuovo il progetto (un altro progetto, un altro chunk attivo, un'elaborazione finita, un annulla): lì un pannello del plugin segue il chunk attivo (si scollega da sola quando il plugin viene tolto) |
| `show_frame(bounds, resolution, text="")` | dalla 1.3.2: una cornice vuota sulla vista 2D (`xmin, ymin, xmax, ymax` nelle coordinate del chunk, metri per pixel) su cui disegnare quando il chunk non ha ortofoto né DEM |
| `mark_modified()` | dalla 1.3.2: il progetto ha modifiche da salvare (`chunk.meta` o i file del plugin sono cambiati); dalla 1.7.3 *Modifica > Annulla* riporta indietro le chiavi del plugin in `chunk.meta` (vedi sotto) |
| `call_in_gui(function, *args)` | dalla 1.3.2: `function(*args)` nel thread dell'interfaccia, dalla funzione data a `run` o da un esportatore |
| `activate_chunk(chunk)` | dalla 1.3.4: `chunk` diventa quello attivo, come quando l'utente lo sceglie nell'area di lavoro (i disegni restano col loro chunk, le viste mostrano il nuovo, le callback di `on_refresh` vengono chiamate); nella riga di comando, il chunk attivo del suo progetto; dalla 1.7.5 un `RuntimeError` mentre è in corso *File > Aggiungi progetti* (i suoi chunk sono a metà) |
| `show_raster(kind=None, chunk=None, path=None)` | dalla 1.3.4: l'ortofoto (`"ortho"`) o il DEM (`"dem"`) di `chunk` (quello attivo, oppure diventa quello attivo) nella vista 2D con i disegni della finestra, come li mostra la finestra; `None`: l'ortofoto, altrimenti il DEM; `path`: un altro GeoTIFF di quel tipo (una versione conservata, un raster del plugin); `False` se non c'è niente di quel tipo (la vista resta com'era) e nella riga di comando |
| `show_model(kind=None, chunk=None, path=None, title="")` | dalla 1.3.4: `"model"`, `"model_textured"`, `"point_cloud"`, `"tie_points"`, `"cameras"` o `"proxies"` di `chunk` nella vista 3D (`None`: il meglio che ha); `path`: una mesh (`"model"`) o una nuvola di punti (`"point_cloud"`) del plugin, un PLY nel sistema interno del chunk, col nome `title` accanto all'elenco *Mostra* finché l'utente non sceglie lì un'altra vista; `False` se non c'è niente di quel tipo e nella riga di comando |
| `on_features_deleted(layer, callback)` | dalla 1.3.4: `callback(features)` quando l'utente elimina elementi di `layer` sulla vista 2D (*Seleziona* e Canc, *Elimina selezionati*): i loro attributi, dizionari come li teneva il layer (`_geom`: tipo e coordinate), perché il plugin tolga i suoi record; un layer tolto dalla vista non è un'eliminazione (si scollega da sola quando il plugin viene tolto) |
| `add_tree_items(provider)` | dalla 1.3.4: i prodotti del plugin nell'area di lavoro, sotto ogni chunk dopo quelli del programma: `provider(chunk)` restituisce una lista di dizionari `{"label", "icon", "tooltip", "children", "activate", "actions", "expanded"}` (`icon`: un nome come `"index"`, `"zones"`, `"multispectral"`, o una QIcon; `activate()` al doppio clic o con Invio; `actions`: `[(testo, callback), ...]`, il menu del tasto destro; una chiave che manca è vuota). Viene chiamato per ogni chunk ogni volta che l'albero si riempie; le callback girano con il chunk dell'elemento come chunk attivo; un nodo tiene l'espansione che gli ha dato l'utente; un provider che fallisce finisce nel log e viene saltato; gli elementi se ne vanno con il plugin |
| `refresh_tree()` | dalla 1.3.4: l'area di lavoro riempita di nuovo, i provider interrogati di nuovo (dopo che il plugin ha creato o eliminato prodotti) |
| `add_pane(widget, title, icon=None, area="right")` | dalla 1.3.4: `widget` come pannello della finestra, un dock a sé raggruppato a schede con i pannelli di `area` (`"left"`, `"bottom"`, `"right"`): l'utente lo sposta, lo stacca, lo chiude e lo riapre da *Vista > Pannelli*, e la finestra ricorda dov'era. `icon` è una `QIcon` o il nome di un'icona del programma (`"plugin"`, `"relief"`...); restituisce il dock (nome dell'oggetto `pane_plugin_` + il nome del plugin), `None` nella riga di comando; il pannello se ne va con il plugin |
| `show_pane(widget)` | dalla 1.3.4: un pannello del plugin in primo piano, anche se l'utente lo ha chiuso o staccato |
| `add_rasters(provider)` | dalla 1.4.0: i raster del plugin con un nome nel calcolatore raster (*Strumenti > DEM e terreno > Calcolatore raster*, `engine.rastercalc`): `provider(chunk)` restituisce dizionari `{"name", "label", "path"}` (`name` nelle formule: lettere, cifre e `_`, reso tale se non lo è). Senza di esso il calcolatore trova comunque ogni GeoTIFF della cartella del chunk, con il nome della cartella e del file (`terrain_twi`) o del suo tag `ppg_name`; tolto con il plugin, anche dalla riga di comando |
| `add_site_contributions(provider)` | dalla 1.10.0: quello che il plugin aggiunge al sito web di un rilievo (`ppg web build`, il pannello *Pubblica sul web*): `provider(chunk)` restituisce una lista di contributi - livelli della pianta, schede a cartoline, pagine di testo (vedi [Nel sito web di un rilievo](#nel-sito-web-di-un-rilievo)); tolto con il plugin, anche dalla riga di comando |
| `publish_layer(record)`, `withdraw_layer(id)`, `layers()` | dalla 2.2.0 (`supports("layer-register")`): il registro dei livelli del chunk (`core.layers`, tenuto in `chunk.meta["layers"]`): una scheda per raster del plugin - `id` (`twi` diventa `<plugin>:twi`), `name` (testo o `{"it", "en"}`), `path` (nella cartella del chunk), `kind` (`continuous`, `categorical`, `rgb`, `points`), `band`, `legend` (`{"ramp", "min", "max", "symmetric"}` oppure le classi `[{"value", "title", "colour"}]`), `units`, `heights` (`true`: quote del chunk; `false`: non quote, il sito può allora pubblicare gli estremi della rampa nel sistema locale; assente: nessun numero nel sistema locale), `date` e il blocco `site` (`{"publish": True}` spuntato nel pannello *Pubblica sul web*, `False` mai proposto; `"title"`). Il sito web lo propone fra gli altri raster, il calcolatore raster lo chiama con il suo id (`terrain_twi`); le altre chiavi restano come sono. `layers()` elenca anche i raster del programma come schede virtuali (proprietario `program`). Le schede restano con il progetto quando il plugin è disattivato; un plugin pubblica e toglie solo le proprie (`<plugin>:`) |
| `add_ifc_contributions(provider, stage="elements")` | dalla 2.2.0: quello che il plugin aggiunge all'IFC 4.3 di tutto il progetto (*File > Esporta > IFC del progetto*, `ppg ifc-project`): `provider(chunk, ifc)` nella fase `elements`, `surfaces` o `openings` (vedi [Nell'IFC del progetto](#nellifc-del-progetto)); `context.ifc_hook` 1; tolto con il plugin, anche dalla riga di comando |
| `add_assistant_tools(provider)` | dalla 2.4.0: strumenti che il plugin dà all'assistente IA (il pannello *Assistente*): `provider(document)` restituisce una lista di `assistant.plugin_tools.PluginTool` (vedi [Nell'assistente IA](#nellassistente-ia)); `context.assistant_hook` 1; offerti solo nella finestra; `provider` e `run` sono chiamate dal thread dell'assistente (lì niente Qt) e `run` deve scadere da sola; tolti con il plugin |
| `rasters(chunk=None)` | dalla 1.4.0: tutti i raster di `chunk` (quello attivo) che il calcolatore legge, con il loro nome nelle formule: dizionari `name`, `label`, `path`, `source`, `bands`, `width`, `height`, `resolution`; una formula su di essi: `engine.rastercalc.calculate(chunk, formula, name)` |
| `add_units(polygons, tipo="US", attributes=None, chunk=None)` | dalla 1.5.0: unità stratigrafiche fatte dal plugin, come se fossero disegnate nella finestra - nel collegamento dal vivo con QGIS, numerate da *Proponi US e rapporti*, nelle schede US di PyArchInit. `polygons`: (Multi)Polygon di shapely o liste di vertici `(N, 2)` nelle coordinate del chunk (un contorno non valido viene reso valido, uno senza area lasciato fuori); `attributes`: un dizionario per tutte o uno per poligono - `us`, `area`, `tipo`, `sito` e le colonne di `pyunitastratigrafiche`, ogni altra chiave un attributo dell'unità; il sito è quello del progetto quando non è dato. Sul chunk attivo vengono disegnate e sono una voce di *Modifica > Annulla*; su un altro chunk, e dalla riga di comando, vanno in `chunk.meta["drawings"]`. Mentre la finestra mostra un prospetto sono nei suoi `(u, v)` e si uniscono ai suoi disegni; dalla 1.10.0 `elevation=<id>` le manda a quel prospetto (nei suoi `(u, v)`) qualunque cosa sia mostrata. Solo nel thread dell'interfaccia; restituisce quante ne ha aggiunte |
| `shown_elevation()` | dalla 1.10.0: l'id del prospetto o della sezione mostrata dalla vista 2D, None sulla pianta e dalla riga di comando (da usare al posto di `drawings_frame` della finestra) |
| `show_elevation(elevation, chunk=None)` | dalla 1.10.0: il prospetto o la sezione con quell'id nella vista 2D, con i suoi disegni, come lo mostra la finestra dall'area di lavoro (ciò che vi si disegna resta con lui); `show_raster()` torna alla pianta. False quando mancano i suoi file e dalla riga di comando, `KeyError` per un prospetto che il chunk non ha. Anche l'ortofoto di un prospetto data a `show_raster("ortho", path=)` è mostrata come quel prospetto |
| `elevations(chunk=None)` | dalla 1.10.0: le voci dei prospetti e delle sezioni del chunk (`id`, `name`, `kind`, `frame`, `bounds`, `v_is_height`, `crs`...), copie |
| `elevation_drawings(elevation=None, chunk=None, world=False)` | dalla 1.10.0: i disegni tenuti con un prospetto (quello mostrato quando è None) come li dà `engine.elevation_drawings.drawings` - unità, quote, punti di misura, linee e pietre con geometrie shapely nei suoi metri `(u, v)`, con `world` (3D nel sistema del prospetto) se richiesto; nella finestra comprende quelli in corso di disegno; copie, in sola lettura |
| `orient(chunk=None, **kw)` | dalla 1.7.2: il sistema locale di `chunk` (quello attivo) orientato come `engine.orient.orient` (`points`, `markers`, `plane_xyz`, `toward`, `x_along_ab`, `quota`, `origin_xy`, `distance`, `flip`, `M`, `move_aligned`, `dry_run`): nella finestra è un passo di *Modifica > Annulla* e le viste si aggiornano, dalla riga di comando il plugin salva; i rifiuti sollevano `engine.orient.OrientRefused` (`reason`, `names`); restituisce il risultato (`M`, `describe`, `moved`, `stale`...). `chunk.orient(M)` applica così com'è un movimento calcolato dal plugin |
| `free_drawings(chunk=None, layer=None)` | dalla 1.7.2: i disegni liberi in 3D di `chunk` (quello attivo), solo di `layer` quando è dato: record `id`, `layer`, `kind` (line, polygon, point), `name`, `xyz` (coordinate del chunk), `attributes`, `created`, `modified`, `colour` quando ce l'ha; copie, in sola lettura (cambiarle non cambia niente nel progetto); le loro misure con `archaeo.measures.feature_measures` |
| `on_transform_changed(callback, keys=())` | dalla 1.7.2: `callback(chunk, M)` dopo che la trasformazione di un chunk è cambiata del movimento `M` di un orientamento (o del suo annullamento e ripristino) - non dopo una georeferenziazione rifatta, un'ottimizzazione, il livellamento di un chunk locale, chunk allineati o un nuovo sistema del rilievo: i dati del plugin tenuti nelle coordinate del chunk si spostano lì di `M`; `keys`: le chiavi di `chunk.meta` che il plugin muove da sé (quelle dei plugin che non ascoltano risultano non spostate); anche dalla riga di comando, si ferma quando il plugin se ne va |

**La legenda di una vista stampata.** La tavola spiega da sola ciò che il plugin disegna sulla vista 2D: il nome del livello e
i colori, i tratti e i retini dei suoi elementi. Due attributi di un elemento (`attrs=` di `add_polygon`, `add_line`, `add_point`
della vista) lo dicono meglio, se `supports("plate-legend")` (2.5.2): `"_legend"`, le parole della voce, un testo o una
coppia `("italiano", "English")`, uguale per tutti gli elementi di una classe; `"_state"`, uno fra `original`, `restored`,
`lost`, `hypothesis`, per metterlo fra gli stati del restauro. I programmi precedenti li ignorano. Mai il nome di una persona.


**Su un prospetto o una sezione.** Mentre la vista 2D mostra un prospetto o una sezione, ciò che la finestra presta
lavora nel suo sistema: `request_polygon`, `request_line` e `request_point` danno `(u, v)` - metri del prospetto, u
lungo il prospetto e v verso l'alto (la quota quando v è verticale) - e non le coordinate del chunk; `add_units`
aggiunge ai disegni di quel prospetto, e `window.selected_polygon()` è la selezione lì. I disegni della pianta restano
in `window.units`, `window.quote` e `window.probe_points` qualunque cosa sia mostrata; quelli del prospetto mostrato
sono in `window.frame_units`, `window.frame_quote` e `window.frame_points` (`window.drawings_frame` è il suo id, None
sulla pianta). `engine.elevation.world_of(entry, u, v, None, chunk=chunk)` dà il punto nel mondo di una posizione lì.
`show_frame` riporta la vista sulla pianta: dopo, le richieste e `add_units` lavorano di nuovo nelle coordinate del chunk.

`progress(fraction, message)` riporta un valore tra 0 e 1 e solleva `Cancelled` quando l'utente annulla:
chiamala spesso nei cicli lunghi. I widget si toccano solo nelle callback delle azioni e in `done`, mai
nella funzione data a `run` (gira in un altro thread). `deactivate()` rilascia quello che `activate`
ha preso oltre alle sue registrazioni (file aperti, timer).

**Annullare i dati del plugin.** Dalla 1.7.3 le chiavi di `chunk.meta` che non sono del programma fanno parte delle
istantanee di *Modifica > Annulla* ("Dati dei plugin"): `mark_modified()` dopo averle cambiate fa un passo. Le chiavi
del programma sono quelle di `PROGRAM_KEYS` in `engine/orient.py` - i suoi prodotti e le loro impostazioni (`sfm`,
`dense`, `model`, `dem`, `orthomosaic`, `drawings`, ...) e due aggiunte dal motore nativo: `engine` (quale motore ha
fatto ogni passo, `classic` o `native`) e `timings` (i secondi di ogni passo e delle sue fasi); un plugin tiene i suoi
dati sotto una chiave propria, mai sotto una di quelle. Dalla 1.7.4:

- **Un segno entra nel passo del suo giro.** Un cambiamento dei dati dei plugin segnato nello stesso giro del ciclo
  degli eventi dell'ultimo passo entra in quel passo, chiunque l'abbia fatto: il passo spinto dal plugin
  (`window.history.push(testo, passo, document=False)`), le US aggiunte con `context.add_units` (annullate insieme),
  la modifica dell'utente a cui il plugin ha reagito - o il passo di un altro plugin spinto in quel giro, che allora
  prende il cambiamento senza annullarlo. Un dialogo modale (`exec`, `ParamDialog.ask`, `message`) fra il cambiamento
  e il segno, o fra la fine di un lavoro in background e il push, chiude il giro: il segno diventa un passo a sé.
- **Un segno mentre un'elaborazione finisce non è un passo.** Segnato mentre finisce un'elaborazione del programma
  (il suo salvataggio e aggiornamento: un plugin che aggiorna i suoi dati su `context.on_refresh`, per esempio) o
  mentre gira uno script della console, il cambiamento fa parte dell'elaborazione - un passo di elaborazione senza
  annullamento (`run_task` senza `undo`): la cronologia riparte da lì, non si annulla - o del passo dello script.
- **Una chiave coperta dai passi di un plugin è lasciata a loro.** Un plugin che tiene l'annullamento nei suoi passi
  dice quali chiavi di `chunk.meta` coprono: un attributo `meta_keys` della classe del passo (`meta_keys = ("mia",)`;
  i programmi precedenti lo ignorano) o `window.history.push(testo, passo, document=False, keys=["mia"])` (solo dalla
  1.7.4). Da quel passo, finché non si apre un altro progetto, quelle chiavi escono dalle istantanee: le annullano i
  suoi passi, una cache aggiornata lì e segnata senza un passo non fa un passo (il progetto resta da salvare), e
  annullare i dati di un altro plugin non le riporta mai indietro. Senza dichiarazione il programma ricava le chiavi
  dal passo: quelle cambiate nel giro del push (o nel lavoro in background finito in quel giro), mai una chiave appena
  creata vuota.
- **Conseguenza:** quello che il plugin tiene sotto una chiave coperta e che i suoi passi non annullano non si annulla
  più dopo il suo primo passo - prima di quel passo un cambiamento è un passo "Dati dei plugin", dopo nessuno. Tieni
  questi dati (impostazioni, cache che l'utente potrebbe voler riavere) sotto un'altra chiave, o coprili con un passo.

### Nel sito web di un rilievo

Dalla 1.10.0 un plugin aggiunge qualcosa al sito web di un rilievo (`ppg web build`, *File > Esporta > Sito web*)
con `context.add_site_contributions(provider)`. Quando si costruisce un sito, `provider(chunk)` viene chiamato per
ogni chunk che ci entra e restituisce una lista di dizionari, ognuno con un `kind`:

- `"layer"`: un livello della pianta - `id`, `title` (un testo o `{"it": ..., "en": ...}`), `features` (una
  FeatureCollection GeoJSON o una lista di feature nelle coordinate del chunk, `z` compresa), `colour`, `legend`
  (`{"field": "classe", "items": [{"value", "title", "colour"}]}`: l'attributo che dà la classe di una feature, un
  colore e una spunta per classe nella lista dei livelli) e `fields` (`{"classe": {"it": "Classe", "en": "Class"}}`:
  i nomi degli attributi nel pannello di un clic);
- `"table"`: una scheda a cartoline - `id`, `title`, `columns` (`[{"key", "title"}]`), `rows` (dizionari; il percorso
  di un'immagine sotto la chiave indicata da `image`, di norma `"image"`);
- `"html"`: una scheda con una pagina di testo - `id`, `title`, `html`, `images` (`{"nome.jpg": percorso}`: le
  immagini che la pagina mostra con `<img src="nome.jpg">`).

Il resto lo fa il sito: le coordinate vanno nel sistema del sito (traslate nel sistema locale), ogni testo è ripulito
come i testi del programma (nessun percorso del computer, nessuna chiave che comincia con `_`; un valore che non è un
testo, un numero, una lista né un dizionario - un `Path`, una data - viene pubblicato come il suo testo, ripulito
allo stesso modo: dai un record come dizionario, perché un oggetto di altro tipo - una dataclass, un namespace -
viene pubblicato come il suo testo, nomi compresi), le immagini sono rifatte dai loro pixel in JPEG di al massimo 1600 pixel (niente EXIF, niente GPS,
nessun commento: del file niente oltre a quello che mostra), e l'HTML tiene
solo i tag semplici (paragrafi, titoli, elenchi, tabelle, enfasi, link a `http(s)` e `mailto`, le sue immagini):
niente script, stili, eventi o frame; la pagina lo ripulisce di nuovo prima di mostrarlo. I file vanno in
`data/plugins/<plugin>/`, elencati in `plugins` del chunk in `site.json`. Un provider che solleva un'eccezione, o un
contributo che non si capisce, viene lasciato fuori e detto nelle note della costruzione; il sito si costruisce lo
stesso. Le note sono pubblicate con il sito (`build.notes` di `site.json`): dalla 2.0.0 di un errore del plugin danno
solo il tipo (`ValueError`), e il suo testo va nel log del programma, sul computer di chi costruisce. Dalla 2.0.0 il
sito non pubblica nemmeno nomi di persone: un attributo di `assistant.privacy.PEOPLE_FIELDS` (`schedatore`,
`direttore_us`, `responsabile_us`, `disegnatore`, `responsabile`, `responsabile_scheda`, `compilatore`,
`nome_compilatore`, `team_members`, `draa`) o di `ACCOUNT_FIELDS` (l'account di chi ha scritto una scheda:
`last_modified_by`, `created_by`, `updated_by`, `editing_by`), riconosciuto dal nome come dice
[Nomi delle persone](gui/web-publish.it.md#nomi-delle-persone), resta fuori dalle proprietà di un elemento e dalle
righe di una tabella, a qualsiasi profondità, e non ha colonna, nome in `fields` né legenda - una legenda su un campo
così scriverebbe i suoi valori, i nomi, in `site.json`. Dalla 2.1.0 un sito costruito con i nomi delle persone (la casella *Nomi delle persone*, `export_site(people=True)`) tiene anche gli attributi di `PEOPLE_FIELDS` che dà un plugin, con lo stesso filtro di quelli del programma; quelli di `ACCOUNT_FIELDS` mai. Quello che un plugin scrive altrove viene pubblicato com'è -
un nome sotto un'altra chiave, in un titolo, nel testo di una pagina `html`, nell'`id`, nel `kind` o nell'`elevation` di un
contributo (un rifiuto del programma li cita nelle note): tieni fuori i nomi delle persone. L'`id` è fatto di lettere minuscole, cifre, `-` e `_`, una volta per
plugin.

```python
def activate(self, context):
    context.add_site_contributions(self.site)

def site(self, chunk):
    reperti = chunk.meta.get("miei_reperti") or []
    return [{"kind": "layer", "id": "reperti", "title": {"it": "Reperti", "en": "Finds"},
             "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["x"], r["y"], r["z"]]},
                           "properties": {"n": r["n"], "classe": r["classe"]}} for r in reperti],
             "legend": {"field": "classe", "items": [{"value": "anfora", "title": "Anfore", "colour": "#d62728"}]}},
            {"kind": "table", "id": "catalogo", "title": "Catalogo",
             "columns": [{"key": "n", "title": "N."}, {"key": "classe", "title": "Classe"}],
             "rows": [{"n": r["n"], "classe": r["classe"], "image": r.get("foto")} for r in reperti]}]
```

I test del programma contengono un plugin di questo tipo (`tests/test_site_more.py`, classe `Finds`).

**Il sistema del sito, i prospetti, due lingue.** Registrato con
`context.add_site_contributions(provider, with_site=True)`, il provider viene chiamato come `provider(chunk, site)`.
`site` è di sola lettura e dice quello che il sito stesso pubblica, niente di più:

| | |
|---|---|
| `site.frame`, `site.local` | `"local"` o `"crs"`; `True` nel sistema locale |
| `site.crs` | il sistema di riferimento che il sito nomina, solo nel sistema `crs` (None in quello locale) |
| `site.shift` | `(dx, dy, dz)` che il sito toglie a x, y e alle quote (zeri nel sistema `crs`) |
| `site.languages` | le lingue della pagina |
| `site.elevations` | un dizionario per prospetto o sezione del chunk nel sito: `elevation` (il suo id nel chunk), `section` (il suo id nel sito), `name`, `kind`, `heights` (`v` è la quota vera) |
| `site.xy(x, y)`, `site.height(z)`, `site.position(p)` | un punto o una quota del chunk nel sistema del sito |
| `site.uv(elevation, u, v)` | un punto di un prospetto come lo mostra il sito (`v` abbassata come le quote quando è la quota vera) |

Servono per i numeri che il plugin scrive da sé in una tabella o in una pagina - le quote prima di tutto - perché
tornino con la pianta, il DEM e le sezioni della pagina e non dicano mai il luogo vero in un sito locale. Le geometrie
si danno comunque nelle coordinate del chunk: il sito le sposta e le controlla da sé.

- Un `"layer"` con `"elevation": <id di un prospetto o di una sezione del chunk>` va su quel prospetto nella scheda
  *Sezioni e prospetti*, le sue feature nei metri `(u, v)` del prospetto (`v` la quota vera quando il prospetto la
  tiene, come `chunk.meta["elevations"]` e i disegni del prospetto): una spunta, la sua legenda e i suoi attributi a un
  clic come in pianta. Lo stesso `id` può andare su più prospetti, un contributo per ciascuno. Il sito lascia fuori un
  livello su un prospetto che non pubblica, e un livello con una feature fuori dal prospetto (coordinate del mondo
  date come `(u, v)` uscirebbero così come sono); tutti e due detti nelle note.
- Un valore - di un attributo, di una cella, una `label` - può essere `{"it": ..., "en": ...}`, come un titolo: la
  pagina mostra quello della sua lingua, l'altro quando ce n'è uno solo. Una legenda riconosce un valore in due
  lingue da tutti e due i testi.
- L'`html` di una pagina può essere `{"it": ..., "en": ...}`: una pagina per lingua.

Un provider della prima forma (un argomento) funziona come prima. Un plugin che vuole la seconda forma e gira anche
sui programmi più vecchi la cerca:

```python
def activate(self, context):
    hook = getattr(context, "site_hook", 1) if hasattr(context, "add_site_contributions") else 0
    if hook >= 2:
        context.add_site_contributions(self.sito_con_sistema, with_site=True)
    elif hook == 1:
        context.add_site_contributions(self.sito)  # solo la pianta, valori in una lingua

def sito_con_sistema(self, chunk, site):
    out = []
    for e in site.elevations:
        out.append({"kind": "layer", "id": "degrado", "elevation": e["elevation"], "title": {"it": "Degrado", "en": "Decay"},
                    "features": aree_in_uv(chunk, e["elevation"]),  # (u, v) del prospetto
                    "legend": {"field": "termine", "items": [{"value": "Esfoliazione", "colour": "#aa00ff",
                                                               "title": {"it": "Esfoliazione", "en": "Exfoliation"}}]}})
    out.append({"kind": "table", "id": "quote", "title": {"it": "Quote", "en": "Heights"},
                "rows": [{"termine": {"it": "Esfoliazione", "en": "Exfoliation"}, "sommita": site.height(z)}
                         for z in sommita(chunk)]})
    return out
```

Anche di questa forma i test ne contengono uno (`tests/test_site_more.py`, classe `OnElevation`).

**Gruppi delle unità, per i loro volumi** (dalla 2.1.0, `site_hook` 3). Un contributo del tipo `"unit_groups"`
raggruppa le unità stratigrafiche; i gruppi colorano i volumi delle unità nella vista 3D del sito (prodotto
`proxies`, [Schede e volumi delle US](gui/web-publish.it.md#schede-e-volumi-delle-us)) e ne danno la legenda, con un
interruttore per gruppo:

```python
{"kind": "unit_groups", "id": "epoche", "title": {"it": "Epoche", "en": "Epochs"},
 "groups": [{"name": "e1", "title": "Epoca I", "colour": "#d62728",
             "units": [{"tipo": "US", "us": "12", "area": "1"}, {"us": 14}]},
            {"name": "e2", "title": {"it": "Epoca II", "en": "Epoch II"}, "colour": "#1f77b4",
             "units": [{"tipo": "USM", "us": "3"}]}]}
```

Un'unità si nomina con il tipo (`"US"` quando manca) e il numero, confrontati come testo, senza spazi ai lati; con
l'area quando il plugin la conosce, e allora l'area del volume deve coincidere quando ne ha una. Un'unità nominata da
due gruppi appartiene al primo; un'unità senza volume viene ignorata; i volumi che non sono in nessun gruppo tengono i
colori del programma, in un ultimo gruppo *Senza gruppo* / *No group*. Un `colour` che non è `#rrggbb` prende il
colore del programma secondo l'indice del gruppo; un gruppo senza `name` resta fuori. Un solo insieme di gruppi per
chunk: un secondo contributo `unit_groups` per lo stesso chunk resta fuori con una nota; i gruppi per un chunk senza
volumi vengono ignorati. Nomi e titoli sono puliti come ogni testo, e niente di tutto questo viene scritto sotto
`data/plugins/`: i gruppi vanno in `proxies.json` e nel livello dei volumi in `site.json`. In questo passo i gruppi
colorano solo i volumi: i poligoni della pianta tengono il loro stile. Il plugin blender-em lo usa per le epoche del
suo `em.json`.

**Nomi delle unità** (`site_hook` 4). Un contributo del tipo `"unit_names"` dice come si chiamano le unità nell'elenco
degli elementi della vista 3D ([Scomporre una ricostruzione](gui/web-publish.it.md#scomporre-una-ricostruzione)):

```python
{"kind": "unit_names", "id": "em",
 "units": [{"tipo": "USVs", "us": "5", "area": "1", "title": {"it": "Tetto", "en": "Roof"}},
           {"tipo": "USVs", "us": "1", "title": {"it": "Muro sud", "en": "South wall"},
            "family": {"it": "Muri", "en": "Walls"}}]}
```

Le unità si nominano come nei gruppi. `title`: che cosa è l'unità, in poche parole (80 caratteri al massimo), usato
quando l'unità non ha una definizione in una scheda di PyArchInit. `family` (facoltativo): il suo genere, o l'unità che
completa; gli elementi di una famiglia stanno insieme nell'elenco, con una casella per tutti. `sito`
(facoltativo, mai pubblicato): il nome vale solo per l'unità di quel sito; serve quando due siti del progetto hanno lo
stesso numero. Titolo e famiglia sono un testo
o un testo per lingua, pulito come ogni testo e pubblicato com'è scritto: mai il nome di una persona. Vanno in
`proxies.json`.

Un programma più vecchio non conosce questo tipo e lascia fuori il contributo con una nota, quindi un plugin che può
girarci lo dà solo quando l'aggancio lo dice:

```python
def activate(self, context):
    self.context = context
    hook = getattr(context, "site_hook", 1) if hasattr(context, "add_site_contributions") else 0
    if hook >= 2:
        context.add_site_contributions(self.sito_con_sistema, with_site=True)

def sito_con_sistema(self, chunk, site):
    out = [...]  # layer, tabelle, pagine come sopra
    if getattr(self.context, "site_hook", 1) >= 3:  # dalla 2.1.0: i gruppi delle unità
        out.append({"kind": "unit_groups", "id": "epoche", "title": {"it": "Epoche", "en": "Epochs"},
                    "groups": epoche_di(chunk)})
    return out
```

### Nell'IFC del progetto

Dalla 2.2.0 (`context.ifc_hook` 1) un plugin aggiunge i suoi elementi al file IFC 4.3 di tutto il progetto
(*File > Esporta > IFC del progetto*, `ppg ifc-project`, vedi [BIM](bim.it.md#lifc-del-progetto)) e a ogni
IFC che lo scrittore del programma costruisce, con `context.add_ifc_contributions(provider, stage="elements")`.
`provider(chunk, ifc)` è chiamato per ogni chunk del file; `stage` dice quando, nell'ordine in cui gli
ospiti diventano disponibili:

1. il programma, prima: lo scheletro (un progetto, un sito, un'origine e la georeferenziazione), i modelli
   del rilievo, le quote;
2. `"elements"`: elementi costruiti rilevati su cui altri si appoggiano (muri);
3. `"surfaces"`: cose sulle facce dei muri (degradi, con un sostitutivo a faccia intera se il muro manca);
4. `"openings"`: vuoti e tamponature che hanno bisogno di un muro;
5. il programma, dopo: le unità stratigrafiche (non quelle registrate da un plugin), gruppi, materiali,
   rapporti.

Dentro una fase i plugin vanno in ordine di nome. `ifc` è un `bim.project.ProjectIfc`:

| Membro | Cosa dà |
| --- | --- |
| `file`, `schema` | l'`ifcopenshell.file` (`IFC4X3_ADD2`) |
| `origin`, `crs`, `local`, `to_file(punti)` | l'origine del file (mondo) e il sistema; coordinate mondo -> file |
| `contexts` | `{"Body", "Axis", "Box", "Annotation"}` |
| `site`, `structure(name=None)`, `zone(area)` | i contenitori: il sito, un `IfcBuilding` creato quando serve (*Strutture*, o uno per nome), l'`IfcSpatialZone` di un'area di scavo |
| `placement(origin=None, x_axis=None, z_axis=None, container=None)` | un `IfcLocalPlacement` in un punto del mondo con assi del mondo, relativo al posizionamento del contenitore (il sito, un edificio, l'elemento di cui è parte) |
| `global_id(*parti)`, `unit_global_id(tipo, us, area)` | l'id stabile della suite (un UUID 5 in `bim.project.SUITE_NAMESPACE`); l'id di un'unità dal `node_uuid` della sua scheda, o None |
| `create(ifc_class, gid, name=None, predefined_type=None, object_type=None, container=None, stand_in=False, placement=None)` | l'entità con il suo GlobalId, contenuta in `container` (il sito; un edificio; una zona: contenuta nel sito, riferita nella zona; un elemento: ne è una parte; `False`: non contenuta, per esempio un'apertura), con `PyArchInit_Source` (chunk, plugin e versione); `stand_in=True` o un motivo aggiunge `PyArchInit_StandIn`. Solleva `ifc.Taken` se il GlobalId è già nel file |
| `element(gid)`, `fix(entity, gid)` | l'entità di un GlobalId, o None; dare a un'entità che il plugin ha creato con IfcOpenShell un GlobalId (rifiutato se un'altra entità lo ha) |
| `register_wall(entity, slab)`, `wall_for(punto, normal=None, tol=0.05)`, `slab(entity)`, `slabs(entity)` | i muri con la loro lastra (`origin`, `u`, `v`, `into`, `thickness`, `outline` in (u, v), `depth` facoltativo: la profondità vera quando lo spessore è nominale); chiamato di nuovo per lo stesso muro aggiunge una lastra (una fascia a facce - un cilindro, un percorso tracciato - è un muro con una lastra per faccia; `slabs` le elenca, `slab` dà la prima); il muro una delle cui lastre contiene un punto - dentro l'inviluppo convesso del contorno (una porta ne è un intaglio), da poco prima della faccia fino alla profondità vera, o al doppio dello spessore se non è nota, dietro di essa - un muro rilevato prima di un sostitutivo, poi il più vicino |
| `register_unit(entity, tipo, us, area=None)`, `unit(tipo, us, area=None)` | l'elemento che rappresenta un'unità stratigrafica: il programma non ne scrive proxy o superficie, e i suoi rapporti puntano a lui |
| `add_mesh(entity, vertices, faces, colour=None)`, `pset(entity, name, props)`, `quantities(entity, name, values)`, `style(rep, colour)`, `material(entity, name)`, `group(entity, name)` | gli aiuti del programma (vertici del mondo portati nel posizionamento dell'entità; uno stile, materiale, gruppo per nome) |
| `options`, `language`, `note(testo)` | le opzioni dell'esportazione (`options["plugins"][nome]` quelle del plugin), la lingua, una riga per il rapporto |

**Un GlobalId, un elemento.** `create` rifiuta un id già nel file: cercare prima con `element(gid)` (l'id
scritto da un altro plugin, per esempio quello di un muro) e `wall_for(punto, normale)`, e scrivere un
sostitutivo (`stand_in=...`, registrato con `register_wall`) solo quando non trovano niente, così una fase
successiva può appoggiarsi a lui. Gli insiemi si chiamano `PyArchInit_*`, non `Pset_`/`Qto_` (riservati a
buildingSMART).

I GlobalId che il plugin dà da sé (con `create`, `fix`, o `GlobalId=` in `ifc.file.create_entity`)
restano come sono. Quello che fanno gli aiuti del programma (insiemi di proprietà, contenimento,
materiali, gruppi) e quello a cui IfcOpenShell dà un id a caso mentre il provider gira (`ifcopenshell.guid.new`:
`api.pset.add_pset`, `api.root.create_entity` senza id, `api.aggregate.assign_object`...) riceve un id derivato dai
suoi proprietari, così una nuova esportazione sostituisce e non aggiunge. Un GlobalId già nel file dato dal
plugin, o il cambio di un id già scritto (se non con `fix`), fa fallire il provider.

**Thread.** I provider girano in un thread di lavoro (la finestra esporta in sottofondo): non toccare mai
un widget da lì - leggere il chunk, scrivere il file.

**Errori.** Ogni chiamata gira in una transazione del file: un provider che solleva un errore viene
annullato (non ne resta niente, le sue registrazioni tornano come prima) e il rapporto dice "plugin X
escluso dal chunk Y"; l'errore va nel log. Un plugin installato senza l'aggancio che scrive IFC per conto
suo è elencato nel rapporto come uno che non aggiunge niente, con "aggiorna il plugin". Tolto con il
plugin; anche dalla riga di comando.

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

L'esportazione IFC di un plugin può passare dallo stesso scrittore con solo sé stesso come contributo
(`bim.project.write_contributions_ifc(chunk, path, [(nome, fase, provider)], extent=punti, options={"plugins":
{nome: selezione}})`: il sistema del chunk e il sito del progetto, l'origine da `extent`, i punti del mondo dei suoi
elementi), così il suo file e quello del progetto danno a un elemento lo stesso GlobalId.

### Nell'assistente IA

Dalla 2.4.0 (`context.assistant_hook` 1) un plugin dà all'[assistente IA](gui/assistant.md) strumenti suoi con
`context.add_assistant_tools(provider)`. Ogni volta che l'assistente prepara i suoi strumenti, `provider(document)` è
chiamata con il progetto aperto (None quando non ce n'è uno) e restituisce una lista di `PluginTool`
(`pyarchinit_photogrammetry.assistant.plugin_tools`):

| Campo | Che cos'è |
| --- | --- |
| `spec` | un `assistant.providers.ToolSpec(name, description, parameters)`: quello che vede il modello - un nome (lettere, cifre, `_`), una descrizione che dice quando usarlo, `parameters` uno schema JSON di tipo object |
| `run(arguments)` | chiamata con gli argomenti dati dal modello (un dizionario); restituisce un dizionario serializzabile in JSON, il risultato. Un'eccezione diventa `{"error": ...}` per il modello, la conversazione continua |
| `local_frame` | `False` (predefinito): il risultato è filtrato come ogni altro dato: coordinate, estensioni e quote sono riconosciute dal nome della chiave (`bounds`, `location`, `position`, `x`, `lat`, `easting`, `elevation`...) e tolte, con le geometrie WKT. I numeri sotto altre chiavi (`matrix_world`, `bound_box`, `co`, `verts`, `offset`...) non sono riconosciuti e arrivano al modello: uno strumento non deve restituire coordinate assolute sotto quelle chiavi. `True`: il risultato è nel sistema locale traslato del progetto (una scena in Blender, per esempio): le sue coordinate, estensioni e quote arrivano al modello, perché senza la traslazione non collocano nulla sulla Terra; vengono comunque tolti la traslazione stessa (`ppg_shift`, `BL_x_shift`..., ogni chiave con `shift` che contiene numeri), il sistema (`crs`, `epsg`), le geometrie WKT, le chiavi con lat, lon, latitude, longitude, easting, northing, gps o gnss nel nome, ogni lista che contiene un numero oltre 100 000 (un vettore, una matrice, dei vertici, un nome con la sua posizione) qualunque sia la chiave - i record di una lista sono filtrati uno per uno - e un numero singolo oltre quel valore sotto una chiave di coordinate. Un numero singolo sotto un'altra chiave, o dei gradi di latitudine scritti sotto una chiave come `location`, non sono riconosciuti: uno strumento così non deve restituire coordinate assolute |
| `rounds` | i giri di chiamate che una richiesta può chiedere quando lo strumento è offerto (0: il limite dell'assistente); il più grande chiesto alza il limite del turno |
| `changes` | dalla 2.5.4 (`context.assistant_hook` 2): cosa ha modificato una chiamata che non ha risposto `error`, per la riga *Dal programma* sotto la risposta ([Cosa è stato davvero modificato](gui/assistant.md#cosa-è-stato-davvero-modificato)), qualunque cosa scriva il modello. `False`: niente, lo strumento legge soltanto; una funzione `changes(argomenti, risultato)` -> poche parole per l'utente nella lingua dell'interfaccia, o None quando quella chiamata non ha modificato niente; `True`: sempre, e si dice il nome dello strumento; `None` (il valore di partenza): non detto, e l'utente legge che il programma non lo sa, anche quando risponde `error`. Una risposta `error` con un campo `done` (ciò che è stato fatto prima dell'errore) va anche lei alla funzione, perché una costruzione fatta a metà dica le sue modifiche Con un programma precedente non passarlo: `PluginTool` non conosce il campo |
| `where` | dalla 2.5.4: l'altro programma in cui stanno le modifiche (`"Blender"`), per *Nessuna modifica fatta in Blender o nel progetto*; quando uno strumento chiamato non lo dice, la riga non dice dove |

Il modello vede ogni strumento come `<plugin>_<nome>` (due plugin difficilmente prendono lo stesso nome; se succede, lo
tiene il primo); un nome più lungo di 64 caratteri, con caratteri diversi da lettere, cifre, `_` e `-`, o uguale a uno
strumento del programma è lasciato fuori (scritto nel log). Gli strumenti dei plugin sono offerti solo quando
l'assistente ha una finestra (non in `ppg assistant ask`), i nomi delle persone e i percorsi nei loro risultati seguono
le regole di [Cosa esce dal computer](gui/assistant.md#cosa-esce-dal-computer), e un segnaposto in un argomento (`chunk
1`) arriva a `run` come il nome vero. Un provider che fallisce è scritto nel log e lasciato fuori: l'assistente continua
a funzionare senza i suoi strumenti; se ne vanno con il plugin.

`provider(document)` e `run(arguments)` sono chiamate dal thread dell'assistente, non da quello dell'interfaccia: lì
niente widget e niente chiamate Qt (`context.call_in_gui` per tutto quello che tocca la finestra). `run` deve anche scadere da
sola - una richiesta a un altro programma, un socket, un calcolo lungo: *Ferma* è controllato solo fra un giro di
chiamate e l'altro, quindi una `run` che non ritorna blocca l'assistente.

```python
from pyarchinit_photogrammetry.assistant.plugin_tools import PluginTool
from pyarchinit_photogrammetry.assistant.providers import ToolSpec

def activate(self, context):
    if getattr(context, "assistant_hook", 0) >= 1:   # dalla 2.4.0
        context.add_assistant_tools(self.assistant_tools)

def assistant_tools(self, document):
    if document is None:
        return []
    spec = ToolSpec("scene_objects", "Gli oggetti della scena aperta in Blender, con le loro estensioni nel "
                    "sistema locale del progetto.", {"type": "object", "properties": {}})
    return [PluginTool(spec, lambda arguments: self.link.objects(timeout=10), local_frame=True, rounds=12)]
```

### Compatibilità

`Plugin.api` è l'API dei plugin per cui il plugin è stato scritto (`pyarchinit_photogrammetry.plugins.API_VERSION`,
ora 1): un programma con un'API più vecchia rifiuta il plugin con un messaggio. L'indice dà anche la
versione più vecchia del programma con cui un plugin funziona (`min_app`): un plugin che usa i metodi
indicati "dalla 1.3.2" chiede `min_app` 1.3.2, uno che usa `on_refresh` 1.3.3, uno che usa quelli "dalla 1.3.4"
1.3.4, `add_rasters` e `rasters` 1.4.0, `add_units` 1.5.0, `orient`, `on_transform_changed` e `free_drawings` 1.7.2, `add_rail_group` e `add_action` dopo `activate` 1.7.4, `add_site_contributions` 1.10.0 (la 1.7.3 e le
precedenti ignorano un'azione aggiunta dopo), `shown_elevation`, `show_elevation`, `elevations`, `elevation_drawings` e `add_units(elevation=)` 1.10.0, `add_units(elevation=Context.PLAN)` (US della pianta mentre è mostrato un prospetto: sono disegnate quando si torna alla pianta) e `supports(feature)` 1.10.1, i contributi al sito del tipo `unit_groups` (`site_hook` 3) 2.1.0 e
`unit_names` (`site_hook` 4) 2.5.2, `add_ifc_contributions` (`ifc_hook` 1) 2.2.0, `add_assistant_tools` (`assistant_hook` 1) 2.4.0, `PluginTool.changes` (`assistant_hook` 2) 2.5.4 - `Context.FEATURES`: `elevation-drawings`, `elevation-removal-takes-drawings` (togliere un prospetto toglie i disegni tenuti con lui), `plan-units-while-elevation`, `plate-legend` (2.5.2), `layer-register` (2.2.0: `publish_layer`, `withdraw_layer`, `layers`); con un programma precedente `getattr(context, "supports", None)` è None. I plugin scritti prima della 1.3.4 mettono il loro pannello fra le schede della
finestra con `window.left_tabs.addTab(pane, icon, title)`, lo mostrano con
`window.left_tabs.setCurrentWidget(pane)` seguito da `window.d_work.show()` e `window.d_work.raise_()`,
e lo tolgono con `removeTab(indexOf(pane))`: dalla 1.3.4 ogni pannello è un dock a sé, e queste
chiamate funzionano ancora - creano, mostrano e tolgono il dock del pannello.

## Pubblicare un plugin

1. Costruisci una wheel in puro Python: `python -m build --wheel` (`dist/ppg_chunk_summary-0.1.0-py3-none-any.whl`).
2. Allegala a una release del tuo repository (o pubblicala su PyPI).
3. Apri una pull request sul [repository dei plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins)
   aggiungendo la tua voce a `index.json`:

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

   `name` è il nome dell'entry point, `requires` elenca i moduli che il plugin importa oltre a
   quelli del programma, `i18n` dà titolo e descrizione in altre lingue (mostrati quando l'interfaccia
   le parla). `python scripts/make_entry.py WHEEL_URL --write` nel repository dei plugin
   crea la voce dalla wheel. Il repository controlla la voce quando la pull request viene aperta:
   l'hash, l'entry point, e che il plugin parta con il programma. Solo il manutentore
   fa il merge: quella è l'approvazione. Un plugin può anche stare nel repository dei plugin stesso, sotto
   `plugins/` (vedi il suo README); [`template/`](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/template),
   lì, è il plugin da cui parte `ppg plugins new`.
