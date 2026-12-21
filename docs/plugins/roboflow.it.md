# Roboflow

Il plugin *Roboflow* trova nell'ortofoto gli oggetti che un modello [Roboflow](https://roboflow.com) riconosce.
Può essere un modello addestrato da te sui tuoi scavi - frammenti ceramici, pietre, ossa, tessere di mosaico,
tombe viste dall'alto - o uno pubblico di [Roboflow Universe](https://universe.roboflow.com). Ogni ricerca è un
**layer di proposte** nella vista 2D, colorate per classe: lo controlli, elimini quello che è sbagliato, e solo
dopo lo trasformi in unità stratigrafiche, classi della nuvola densa o un GeoPackage. I tasselli dove il modello
è stato incerto possono tornare nel tuo progetto Roboflow, per essere etichettati là e addestrare una versione
migliore del modello.

**Video** - *Trovare oggetti con un modello Roboflow* (0:37) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-roboflow.jpg" src="https://ppg-video.pyarchinit.com/pl-roboflow.mp4" width="100%"></video>

Mentre [Samgeo](samgeo.md) trova quello che *scrivi* e [GeoAI](geoai.md) impara sul tuo computer dalle US che
hai disegnato, Roboflow usa un modello addestrato sulla piattaforma Roboflow, con i suoi strumenti di
etichettatura e di valutazione. È adatto a classi che ritornano da una campagna o da un sito all'altro, come i
tipi di frammento di un progetto.

Il plugin richiede pyarchinit-photogrammetry 1.5.1 o successivo e nient'altro: niente PyTorch, nessun ambiente
da installare. Il README e il codice sono nel
[repository dei plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/roboflow).

## In breve

1. Costruisci l'ortofoto del chunk (*Flusso di lavoro > Costruisci ortofoto...*).
2. Apri il pannello *Roboflow* (*Plugin > Roboflow > Pannello Roboflow*).
3. Scrivi il modello (`progetto/versione`, per esempio `cocci-scavo/3`), scegli il server e inserisci la API key.
4. Scegli il raster, dove cercare e la risoluzione con cui il modello è stato addestrato, poi *Trova*.
5. Controlla le proposte nella vista: elimina quelle sbagliate con *Seleziona* e Canc.
6. *US...*, *Classi della nuvola* o *GeoPackage...* per quello che resta; *Invia a Roboflow...* per i tasselli
   da etichettare.

## Cosa fa

| Da una ricerca | Cosa ottieni |
|---|---|
| Il layer `roboflow: <nome>` | gli oggetti trovati, colorati per classe, ciascuno con numero, classe, punteggio e area in m²; ridisegnato su ogni raster che la vista mostra; una proposta eliminata nella vista esce anche dalla ricerca |
| US | le proposte - quelle selezionate nella vista, quelle non ancora US, o tutte; di una classe o di tutte - diventano unità stratigrafiche del chunk, del tipo scelto (US, USM...), con la classe, il punteggio, il modello e la ricerca come attributi (`roboflow_class`, `roboflow_score`, `roboflow_model`, `roboflow_run`); una sola voce di *Modifica > Annulla* per tutte |
| Classi della nuvola densa | i punti dentro le proposte, in pianta, prendono una classe per ogni classe del modello, `roboflow: <classe>` |
| GeoPackage | le ricerche scelte, un layer ciascuna |
| La maschera | gli oggetti numerati in un GeoTIFF che il calcolatore raster legge da solo (`roboflow_<ricerca>_mask`); con il programma 2.2.0 o successivo anche nel registro dei layer, colorata per classe |
| Invia a Roboflow | i tasselli della ricerca in un progetto Roboflow, in un batch con il nome della ricerca, da etichettare per addestrare la versione successiva del modello |

Le US fatte dal plugin sono US come quelle che disegni: sono nel collegamento dal vivo con QGIS, *Strumenti >
Archeologia > Proponi US e rapporti (Extended Matrix)...* le numera, e vanno nelle schede US di PyArchInit.

## Cosa serve prima { #before }

* **Il plugin**, installato dal programma: vedi [Guide ai plugin](guides.md#install).
* **Un account Roboflow e un modello.** Il modello deve essere di *rilevamento oggetti* (riquadri) o di
  *segmentazione di istanze* (contorni). Un modello di *classificazione* dice che cos'è un tassello intero, non
  dove sono gli oggetti, e il plugin lo rifiuta. Al posto di un modello si può usare un Workflow della
  piattaforma (`workspace/workflow`), se restituisce riquadri o contorni.
* **La API key** del workspace Roboflow (*Settings > API Keys* su app.roboflow.com). Scrivila nel pannello: resta
  **solo per la sessione**. Puoi anche metterla nella variabile d'ambiente `ROBOFLOW_API_KEY`. Il plugin non la
  salva mai - né nel progetto, né nelle impostazioni, né nel log - e la toglie da ogni messaggio di errore.
* **Un'ortofoto**, o un altro raster del chunk: si può cercare in qualsiasi raster che il calcolatore raster
  elenca.
* **La risoluzione del modello.** Annota la risoluzione a terra (cm/px) delle immagini con cui il modello è stato
  addestrato: la ricerca deve leggere l'ortofoto alla stessa risoluzione, così gli oggetti hanno la dimensione
  che il modello conosce.

### Dove vanno i tasselli { #server }

Il plugin invia l'ortofoto al modello in tasselli. Dove vanno dipende dal server scelto nel pannello, che lo
dice sotto la scelta:

| Server | Cosa succede ai tasselli |
|---|---|
| **Roboflow serverless** (`https://serverless.roboflow.com`, predefinito) | Vengono inviati ai server di Roboflow, e ogni tassello consuma crediti dell'account. Una ricerca di più di 50 tasselli chiede prima conferma |
| **Server Inference su questo computer** (`http://localhost:9001`) o su un dispositivo della rete locale | Il server [Roboflow Inference](https://inference.roboflow.com), in Docker, esegue il modello in locale: i tasselli **non escono dal computer o dalla rete locale**. Un computer da campo o un piccolo dispositivo con GPU può servire tutta la squadra |
| **Un deployment dedicato** (`https://<nome>.roboflow.cloud`) | Come il serverless, su una GPU riservata |

Per dati di scavo non pubblicati, o legati ad accordi con le autorità del paese, usa un server locale. Per
avviarne uno su un computer con Docker:

```bash
pip install inference-cli
inference server start          # il server su http://localhost:9001
```

Il server locale scarica i pesi del tuo modello la prima volta, con la tua chiave; dopo lavora dalla sua cache.

## I passi nel programma { #program }

### Il pannello

Il pannello *Roboflow* si apre a destra della finestra, a schede con gli altri pannelli. Dall'alto:

* **Cosa**: *Modello (progetto/versione)* o *Workflow (workspace/workflow)*;
* **Nome**: il modello, per esempio `cocci-scavo/3`, o il Workflow, con il nome del suo input immagine (`image`
  di default);
* **Server**: il serverless di Roboflow, il server Inference su questo computer, o un indirizzo qualsiasi; sotto,
  dove vanno i tasselli;
* **API key**: solo per questa sessione; vuota, si usa la variabile `ROBOFLOW_API_KEY`;
* **Classi**: solo queste classi del modello, separate da virgole (vuoto: tutte);
* **Raster**: l'ortofoto, o un altro raster del chunk;
* **Dove**: *Tutto il raster*, *Un poligono da disegnare* (lo strumento di disegno del programma: trascina un
  riquadro, oppure clic sui vertici e doppio clic), *La parte visibile nella vista 2D*;
* **Confidenza minima** (0,40): più alta, meno proposte e più sicure;
* **Risoluzione**: quella delle immagini di addestramento (automatica: quella del raster, non più fine di 1
  cm/px);
* **Tasselli**: 512, 640 (predefinito), 800 o 1024 pixel, sovrapposti di 128;
* **Area minima** e **Area massima** in m² (vuote: nessun limite);
* *Trova*;
* le ricerche del chunk attivo: la casella mostra o nasconde un layer, il doppio clic lo inquadra;
* *US...*, *Classi della nuvola*, *GeoPackage...*, *Invia a Roboflow...*, *Inquadra*, *Rimuovi* per la ricerca
  selezionata.

Le ricerche sono anche sotto il chunk nel workspace (*Roboflow*), con le stesse azioni nel menu del clic destro.

### Controllare le proposte { #check }

Le proposte sono disegnate nel colore della loro classe; un clic su una in modalità navigazione ne mostra
numero, classe, punteggio e area. Elimina quelle sbagliate come qualsiasi elemento della vista (*Seleziona*, poi
Canc o *Elimina selezionati*): escono dalla ricerca, dal suo GeoPackage e dalla sua maschera. Una ricerca si può
rifare con un altro modello, soglia o risoluzione: ognuna è un layer a sé (`cocci-scavo/3`, `cocci-scavo/3 2`...).

### US { #units }

*US...* chiede quali proposte - quelle selezionate nella vista, quelle non ancora US, o tutte - di quale classe,
e il tipo (US, USM, USR, USD, USV). Le US sono create senza numero: *Strumenti > Archeologia > Proponi US e rapporti
(Extended
Matrix)...* le numera, e **Layer > Identifica / raggruppa...** assegna identificativi e nomi in blocco, come per
quelle di [Samgeo](samgeo.md#units). Un solo **Modifica > Annulla** le toglie tutte. Le proposte già diventate
US restano nel layer con il solo contorno; quando lo sono tutte, il layer viene nascosto.

### Classi della nuvola densa { #classes }

*Classi della nuvola* dà ai punti della nuvola densa dentro le proposte (quelle selezionate nella vista,
altrimenti tutte) una classe per ogni classe del modello, `roboflow: <classe>`, con codici da 200 in su; la
nuvola viene mostrata per classi. I punti che hai classificato a mano tengono la loro classe.

**Il registro dei layer.** Con il programma 2.2.0 o successivo, la maschera di ogni ricerca va nel registro dei
layer come `roboflow:<ricerca>_mask`, categorica: ogni oggetto nel colore della sua classe, con la classe nella
legenda. Il sito web del rilievo (*Pubblica sul web*) la offre come layer della pianta. Con un programma più
vecchio non cambia nulla.

### Invia a Roboflow { #send }

Un modello migliora su uno scavo imparando dai suoi errori proprio lì. *Invia a Roboflow...* invia i tasselli
della ricerca, riletti esattamente come il modello li ha visti, in un progetto del tuo workspace
(`workspace/progetto`), in un batch con il nome della ricerca:

* *Dove il modello è incerto*: i tasselli con un oggetto sotto una confidenza (0,6 di default);
* *Dove ha trovato qualcosa*: i tasselli con almeno un oggetto;
* *Tutti*: ogni tassello dell'area.

Su Roboflow etichetti quei tasselli - correggendo quello che il modello ha mancato o sbagliato - addestri una
nuova versione e la rilanci qui. Le immagini escono dal computer: la finestra lo dice. Lo stesso tassello inviato
due volte viene saltato.

## La riga di comando { #cli }

La chiave si legge solo da `ROBOFLOW_API_KEY`, mai dagli argomenti, così non finisce nella cronologia della
shell.

```bash
export ROBOFLOW_API_KEY=...
ppg plugin roboflow status                                      # la chiave, e dove vanno i tasselli
ppg plugin roboflow detect scavo.ppg cocci-scavo/3              # tutta l'ortofoto, su Roboflow
ppg plugin roboflow detect scavo.ppg cocci-scavo/3 --server http://localhost:9001 --resolution 0.005
ppg plugin roboflow detect scavo.ppg cocci-scavo/3 --area 2480000,4500000,2480004,4500003 --units
ppg plugin roboflow detect scavo.ppg mio-workspace/cocci --workflow --classes impasto,depurata
ppg plugin roboflow list scavo.ppg
ppg plugin roboflow export scavo.ppg roboflow.gpkg --run cocci-scavo/3
ppg plugin roboflow upload scavo.ppg cocci-scavo/3 mio-workspace/cocci --which unsure
ppg plugin roboflow remove scavo.ppg cocci-scavo/3
```

`--chunk ETICHETTA` lavora su un chunk diverso da quello attivo, `--raster NOME` su un altro raster (il suo nome
nel calcolatore raster), `--threshold` fissa la confidenza minima, `--tile` la dimensione dei tasselli,
`--units` fa US di tutto quello che trova. Più di 50 tasselli verso un server remoto richiedono `--yes`.

## Come funziona una ricerca { #how }

1. L'area viene letta alla risoluzione della ricerca in tasselli quadrati (640 pixel di default) sovrapposti di
   128. Tre bande a 8 bit si leggono così come sono; ogni altro raster (16 bit, riflettanze, una banda) viene
   stirato tra il 2° e il 98° percentile dell'area, una banda in grigio. I tasselli quasi senza dati non vengono
   inviati.
2. Ogni tassello va al modello come JPEG; i suoi riquadri, o i suoi contorni per un modello di segmentazione,
   diventano poligoni nelle coordinate del chunk. Un server occupato viene riprovato alcune volte.
3. Classe per classe, un oggetto tagliato dal bordo di un tassello viene unito alla sua altra parte del tassello
   vicino (due riquadri nel riquadro che li contiene entrambi); due proposte di una classe sullo stesso oggetto
   lasciano la migliore. Poi i filtri di confidenza e di area e, con un poligono, solo quello che vi sta dentro.

## Leggere i risultati { #results }

* **Proposte, non un disegno.** Un modello trova quello che ha imparato a trovare, su immagini simili a quelle
  dell'addestramento. Controlla le proposte prima di farne US.
* **Il punteggio** è la confidenza del modello. Alzando la confidenza minima restano meno proposte e più sicure;
  abbassandola se ne trovano di più, e più errori.
* **La risoluzione** conta più di tutto: un modello addestrato su foto a 0,5 cm/px non riconosce gli stessi
  frammenti letti a 2 cm/px. Usa la risoluzione delle immagini di addestramento.
* **Riquadri o contorni.** Un modello di rilevamento dà riquadri: la loro area è quella del riquadro, non
  dell'oggetto. Per le aree e per le classi della nuvola densa è meglio un modello di segmentazione.
* **Un altro sito, un'altra luce.** Un modello addestrato su uno scavo può rendere peggio su un altro terreno o in
  un'altra stagione: invia i tasselli incerti a Roboflow e addestra una nuova versione.

## File { #files }

Nella cartella del chunk, `roboflow/`:

* `<ricerca>.gpkg`: gli oggetti (tabella `roboflow`, multipoligoni: `n`, il numero nella maschera; `label`, la
  classe; `score`; `kind`, `box` o `mask`; `area_m2`; `tile`, il tassello che lo ha visto);
* `<ricerca>_mask.tif`: gli oggetti numerati (0 dove non ce n'è nessuno).

Le ricerche - modello o Workflow, server, raster, area, parametri, numero di oggetti per classe, i tasselli
inviati a Roboflow - sono conservate nel progetto; la API key mai.

Roboflow è un servizio di Roboflow, Inc.; il plugin non è realizzato né approvato da Roboflow. Il suo uso è
soggetto ai termini di Roboflow e alla licenza di ciascun modello.
