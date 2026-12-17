# Pannelli

Attorno alle viste centrali la finestra ha i suoi pannelli, ognuno un riquadro a sé come in Metashape. Al primo
avvio sono in tre gruppi:

| Dove | Pannelli |
| --- | --- |
| a sinistra | [Area di lavoro](#area-di-lavoro), [Riferimenti](#riferimenti), [Layer](#layer) - sempre presenti |
| a destra | [PyArchInit](#pyarchinit), [Proxy US](#proxy-us), [Multispettrale e Termico](multispectral.md), [Muro tracciato in pianta](#muro-tracciato-in-pianta), i pannelli dei plugin |
| in basso | [Foto](#foto), [Sezioni](#sezioni), [Console Python](#console-python), [Assistente](#assistente), [Log](#log) |

Le schede di un gruppo sono in alto, ognuna con l'icona del suo pannello; la barra del titolo sotto di esse
dice quale pannello è davanti.

## Spostare i pannelli

| Per... | fai così |
| --- | --- |
| **spostare** un pannello | trascinalo per la sua scheda (o tutto il gruppo per la barra del titolo) su un altro lato della finestra, sopra un altro pannello - diventano schede di un gruppo - o accanto, e il lato si divide |
| **staccarlo** | il primo pulsante della barra del titolo, o un doppio clic su di essa: il pannello diventa una finestra a sé (su un secondo schermo, per esempio); un doppio clic sul suo titolo, o trascinarlo sulla finestra, lo riaggancia |
| **chiuderlo** | il secondo pulsante della barra del titolo. *Area di lavoro*, *Riferimenti* e *Layer* ci sono sempre: si spostano e si staccano, ma non hanno il pulsante di chiusura |
| **riaprirlo** | *Vista > Pannelli* elenca tutti i pannelli con una spunta; spuntare un pannello chiuso lo riporta dove era, davanti |
| **passare da un pannello all'altro** | clic sulle schede, oppure *Vista > Pannelli > Pannello successivo* (++f6++) e *Pannello precedente* (++shift+f6++): girano tra i pannelli raggruppati con quello che ha la tastiera |
| **ricominciare** | *Vista > Pannelli > Ripristina la disposizione dei pannelli*: ogni pannello al suo posto iniziale, tutti aperti |

Il programma riporta anche da solo il pannello che ti mostra - *Riferimenti*, *Layer*, *Sezioni*, *Foto*,
*Multispettrale* quando si aggiungono foto con bande, la *Console Python* con ++ctrl+shift+p++ - chiuso o
staccato che sia.

La disposizione si salva quando la finestra si chiude e torna all'avvio successivo, compresi i pannelli dei
plugin. La disposizione di una versione precedente alla 1.3.4, quando i pannelli erano le schede di due
riquadri, non viene applicata: il primo avvio della 1.3.4 mostra quella iniziale.

## Area di lavoro

![Il pannello Area di lavoro](../img/gui/pane-workspace.png){ align=right width=330 }

Il progetto come lo mostra il Workspace di Metashape: il progetto, i suoi chunk e, sotto ogni chunk:

* il sistema di riferimento (doppio clic per cambiarlo);
* *Camere* (allineate / tutte; camera verde allineata, rossa non allineata), *Marker*, *Barre di scala*;
* *Punti di legame*, *Mappe di profondità* (quante, con quale qualità), *Nuvola densa*, *Modello 3D* e la sua
  texture;
* *DEM* e *Ortofoto* con dimensioni e risoluzione, i raster del rilievo, la copertura delle foto e la
  precisione del DEM;
* i prospetti, i prodotti delle riprese multispettrali e termiche, i risultati del calcolatore raster e i
  prodotti dei plugin.

Il **chunk attivo** - quello su cui lavorano gli strumenti - è in grassetto con *[attivo]*; un chunk
disattivato e una foto disattivata sono grigi.

Un clic seleziona (++ctrl++ + clic e ++shift++ + clic per più elementi); un doppio clic o ++enter++ rende attivo
un chunk, e apre una foto, un prodotto o una versione dopo aver reso attivo il suo chunk.

Con più di un chunk, ogni chunk ha una **casella** (applicazione **1.7.5**): spuntata, il chunk si disegna nella vista 3D
insieme a quello attivo, prima e dopo *Allinea chunk* ([più chunk insieme](view3d.md#piu-chunk-insieme)); la casella del
chunk attivo resta spuntata.

![Le caselle dei chunk](../img/gui/chunks-workspace.it.png){ width=300 }

<div style="clear: both"></div>

**La barra sopra l'albero** ha solo icone (i suggerimenti dicono il nome; in un pannello stretto il » alla fine
tiene i pulsanti che non ci stanno):

| Pulsante | Cosa fa |
| --- | --- |
| *Aggiungi chunk* | un chunk vuoto con il nome che gli dai, che diventa quello attivo |
| *Aggiungi progetti...* | i chunk di altri progetti (`.ppg`, `.psx`, WebODM) come chunk nuovi, come *File > Aggiungi progetti...* |
| *Aggiungi foto...*, *Aggiungi cartella...* | foto, o una cartella di foto, nel chunk attivo |
| *Rendi attivo* | il chunk selezionato diventa quello attivo (lo stesso fa un doppio clic) |
| *Attiva*, *Disattiva* | un chunk disattivato resta nel progetto, fuori dai passi batch e dai chunk che propongono *Allinea chunk* e *Unisci chunk*; una foto disattivata resta fuori dal prossimo allineamento e dalle prossime costruzioni |
| *Rinomina...* | il chunk o la versione selezionati (++f2++) |
| *Rimuovi* | ciò che è selezionato (++delete++ o ++backspace++): vedi sotto |

**Il clic destro** ha i comandi di ogni elemento:

| Su... | Comandi |
| --- | --- |
| un chunk | *Rendi attivo*, *Rinomina...*, *Duplica chunk...* (tutte le sue foto, quelle selezionate nel pannello Foto o quelle che inquadrano il poligono selezionato sull'ortofoto: un nuovo chunk con le loro pose, dove mappe di profondità e il resto si costruiscono di nuovo senza allineare), *Attiva* o *Disattiva*, *Rimuovi chunk* |
| nuvola densa, modello, DEM, ortofoto | *Mostra*, *Conserva una copia come versione*, *Rinomina questa versione...*, *Rimuovi* |
| una versione conservata | *Mostra*, *Rendi attiva*, *Differenza con il DEM attivo*, *Esporta...*, *Rinomina...*, *Rimuovi* |
| una foto | *Apri*, *Attiva* o *Disattiva*, *Rimuovi la foto* |
| un marker | *Filtra le foto di ...*, *Rimuovi il marker* |
| *Camere*, *Marker*, *Barre di scala* | la rimozione di tutto ciò che contengono |
| più elementi | *Attiva*, *Disattiva*, *Rimuovi N elementi* |
| il progetto | *Aggiungi chunk*, *Aggiungi progetti...* |
| *Prodotti uniti* | *Ortofoto e DEM uniti...* |
| un prodotto unito | *Mostra*, *Apri la cartella*, *Rimuovi* ([prodotti uniti](multi-survey.md#ortofoto-e-dem-uniti)) |
| un prospetto | *Mostra*, *Esporta...*, *Esporta per la pubblicazione...*, *Disegni da un altro prospetto...*, *Stesso prospetto su altri chunk...*; in un gruppo di campagne anche *Scheda di confronto...* e *Composito delle campagne...*; su un composito *Rifai il composito*; *Rimuovi* ([un muro tracciato in pianta](processing.md#un-muro-tracciato-in-pianta)) |

I comandi lavorano anche sui chunk che non sono quello attivo: rimuovere, rinominare, attivare e disattivare
agiscono sul chunk dell'elemento e lasciano com'è il chunk attivo, mentre mostrare un elemento e i comandi
delle sue versioni rendono prima attivo il suo chunk.

### Rimuovere

Si può rimuovere tutto ciò che l'albero elenca, tranne il sistema di riferimento: chunk interi (anche
l'ultimo: il progetto riceve un chunk vuoto), i prodotti, le mappe di profondità (spesso la maggior parte dello
spazio di un chunk), i raster del rilievo, i prodotti multispettrali e termici, le versioni conservate, i
prospetti, le foto (i loro file non vengono mai toccati; il prossimo allineamento le lascia fuori), i marker
(con le barre di scala che vi terminano) e le barre di scala.

* I punti di legame portano via l'allineamento (le foto non sono più allineate; nuvola densa, modello, DEM e
  ortofoto restano), il modello porta via la sua texture.
* Le versioni conservate di un prodotto restano quando il prodotto viene rimosso: si tolgono una per una con
  il clic destro.
* Prima una domanda dice cosa se ne va e cosa succede ai file; lì *Annulla* non cambia nulla.

!!! tip "Rimuovere si annulla"
    *Modifica > Annulla* rimette ciò che è stato rimosso com'era - un chunk al suo posto e di nuovo attivo se
    lo era, i file dove erano - e *Ripeti* lo toglie di nuovo. I file vengono spostati da parte dentro la
    cartella dei file del progetto (`<progetto>.ppg.files/.removed/`: stesso disco, istantaneo), mai
    cancellati subito. Un file fuori dalla cartella del chunk (un DEM esportato da Metashape a cui punta un
    progetto importato) non viene mai spostato né cancellato: esce solo dal progetto. Quando il progetto si
    chiude, o se ne apre un altro, i file seguono il progetto come salvato l'ultima volta: ciò che non elenca
    più viene cancellato, ciò che elenca ancora torna al suo posto. Dopo un arresto improvviso, la prossima
    apertura del progetto fa lo stesso.

## Riferimenti

![Il pannello Riferimenti](../img/gui/pane-reference.png){ align=right width=330 }

I marker e le camere con le loro coordinate, come il pannello Reference di Metashape:

* i marker con *Usa* e *Check*, coordinate e accuratezza (doppio clic per cambiarle), gli errori in metri e in
  pixel; le posizioni delle camere, ognuna con la sua spunta: senza, la posizione della foto non conta più nella
  georeferenziazione e nell'ottimizzazione (clic destro: *Usa* o *Non usare i riferimenti delle camere
  selezionate* - il clic destro seleziona la camera sotto il cursore - e *... di tutte le camere*);
* le barre di scala sotto i marker ([barre di scala](photos-markers.md#barre-di-scala));
* gli RMSE dei punti di controllo e di check e delle barre;
* l'errore del GPS delle foto per volo, quando formano due gruppi o più: un volo inizia dopo una pausa di oltre
  90 s tra due foto (non le sessioni GNSS di 20 minuti della tabella di qualità GNSS), le foto senza ora sono un
  gruppo a sé (*senza ora*); per volo le foto, dX, dY, dZ medi (stimata meno riferimento), la loro deviazione
  standard, l'RMSE e l'offset di quota. Le colonne *Volo* e *Offset Z* delle camere dicono il volo di ogni foto e
  l'offset dopo il quale è misurato il suo errore. Un volo il cui offset di quota (stimato sul modello congiunto,
  anche con l'opzione spenta) supera 3 volte la dispersione dentro un volo e 1 m è in rosso, e il riepilogo
  suggerisce *Quota GPS per volo*.

Il suggerimento di un marker dice come è stato posizionato: triangolato da N foto, sulla superficie da una
foto, o aggiunto sul modello o sull'ortofoto.

<div style="clear: both"></div>

| Pulsante | Cosa fa |
| --- | --- |
| *Importa CSV...* | le coordinate dei marker |
| *Aggiorna* | la georeferenziazione dai punti di controllo |
| *Ottimizza camere* | con 3 o più punti di controllo entrano nel bundle adjustment e piegano il blocco; i check restano fuori; gli errori prima e dopo vanno nel log |
| *Precisione* | la precisione di camere, marker e punti di legame ([precisione](processing.md#precisione)) |
| *Barra di scala...*, *Importa barre...* | una distanza nota tra due marker, o un elenco da un CSV |
| *Coordinate stimate* | come *View Estimated* di Metashape: le colonne X, Y, Z mostrano le coordinate stimate invece di quelle di riferimento (attivo da solo quando nessun marker ha coordinate di riferimento) |
| *Cerca picchetti...* | picchetti e capisaldi vicino a punti di coordinate note, proposti come legami a coordinate note ([capisaldi e picchetti](ties.md#capisaldi-e-picchetti)) |
| *Quota GPS per volo* | la georeferenziazione sul GPS delle foto stima un offset verticale per volo: per un drone che riparte con la quota relativa a ogni batteria, così che un volo intero sta metri sopra o sotto gli altri. Solo GPS: il volo più grande fa da riferimento (quote relative al volo principale). 1-2 punti di controllo con il GPS: ogni volo libero, le quote le danno i punti di controllo. 3 o più punti di controllo: collocano loro il rilievo, gli offset sono solo misurati. La spunta rifà la georeferenziazione; il progetto tiene la scelta quando riesce. Se i voli non determinano gli offset (una linea per batteria) resta il fit semplice e il riepilogo dice perché. Disponibile con due voli o più ([API](../api.md#quota-gps-per-volo)) |

Il clic destro sui marker filtra le foto che li vedono, affina le loro bandierine blu, li unisce (un target
codificato e il GCP messo a mano sopra), ne sposta uno nella vista 3D, crea una barra di scala tra due di loro e
li elimina. Ogni tabella ha *Esporta tabella in Excel...* nel clic destro.

## Layer

![Il pannello Layer](../img/gui/pane-layers.png){ align=right width=330 }

Tutto ciò che si disegna su ortofoto e DEM è un layer: unità stratigrafiche, i poligoni US caricati da
PyArchInit, tracce di sezione, curve di livello, piante a quota, quote, marker, punti di misura, misure, pietre,
patch.

* **Sfondo** (app **1.7.5**): la prima riga, *Sfondo: Ortofoto* (o *DEM*, il rilievo, *Prospetto «nome»*, *Sezione
  «nome»*), è il raster sotto i disegni. Togli la spunta per nasconderlo e vedere solo ciò che ci è disegnato sopra, su
  un fondo grigio uniforme; *Opacità* (0-100 %) invece lo sbiadisce. È lo stesso di **Vista > Mostra lo sfondo**
  (++ctrl+shift+b++). Ogni raster tiene la sua scelta finché il programma è aperto (l'ortofoto nascosta, il DEM visibile,
  un prospetto sbiadito...) e la ritrova quando lo rivedi; gli strumenti di disegno, le quote sotto il cursore e le
  esportazioni funzionano come sempre. Non si salva nel progetto.
* **Altri chunk** (app **1.7.5**): con più di un chunk, sotto lo sfondo una riga per ogni altro chunk che ha un DEM o
  un'ortofoto - il suo DEM sotto un DEM, la sua ortofoto sotto un'ortofoto, altrimenti quello che ha. Spuntala per
  disegnare quel raster sopra lo sfondo del chunk attivo, sotto i disegni; il suo cursore ne regola l'opacità (60 % per
  cominciare), così si confrontano due campagne sulla stessa trincea. Un raster costruito prima di *Allinea chunk* viene
  spostato con il suo chunk - in pianta e, per un DEM, in quota (la riga lo dice; per un chunk anche inclinato la pianta è
  approssimata: ricostruiscilo); un chunk in un altro sistema di coordinate viene riproiettato in quello del chunk
  attivo; uno in un sistema locale accanto a un sistema del mondo viene sovrapposto, il suo centro sul centro del raster
  attivo («non collocato»). Si disegna solo una copia ridotta (al massimo 2000 pixel),
  niente viene letto a piena risoluzione. Le spunte e le opacità si salvano nel progetto; su un prospetto o una sezione
  le righe non ci sono.

  ![Le righe degli altri chunk](../img/gui/chunks-layers-rows.it.png){ width=260 }
  ![L'ortofoto di un altro chunk, non ancora allineato, sopra quella attiva al 55 %](../img/gui/chunks-2d-before.it.png){ width=420 }

* La spunta mostra o nasconde un layer, il doppio clic ingrandisce su di esso (un layer o un singolo
  elemento), *Rimuovi* lo toglie; *Tutti* e *Nessuno* spuntano tutti i layer disegnati (un solo passo di *Modifica >
  Annulla*) e lasciano lo sfondo com'è.
* Il tasto destro su un layer di disegni liberi con poligoni ha *Ritaglia con questa maschera...* (una [maschera dal colore](multi-survey.md#maschera-dal-colore)) o *Ritaglia con i poligoni di questo layer...*: il ritaglio dei prodotti con la loro unione.
* In modalità *Sposta / interroga* un clic su un elemento mostra i suoi attributi (US, area, m2, quota di una
  curva...) qui e nella barra di stato.
* **Modificare gli attributi**: doppio clic su un valore sotto *Attributi* per cambiarlo (US, area, tipo,
  etichetta, qualunque campo libero; i campi calcolati come m2 e lunghezza sono in sola lettura).
* **Etichette** (app **1.5.2**): seleziona un layer, poi usa **Etichette > Mostra etichette** per
  accendere o spegnere le sue scritte sulla mappa mantenendo visibili le geometrie. **Mostra tutte** e
  **Nascondi tutte** in questo menu agiscono sulle etichette di tutti i layer; i pulsanti *Tutti* e
  *Nessuno* continuano a mostrare o nascondere i layer stessi.
* Per cambiare una scritta, seleziona un elemento e scegli **Etichette > Modifica etichetta...**, oppure
  modifica il suo attributo `etichetta`. L'etichetta personalizzata sulla mappa non cambia il numero US
  o UT dell'unità. Testi e visibilità delle etichette si salvano nel progetto per ciascun chunk e si
  ritrovano alla riapertura.
* **Stile delle etichette** (app **1.5.4**): **Etichette > Stile delle etichette...** sceglie carattere,
  dimensione, grassetto e corsivo, colore (o quello del layer) e un alone intorno alle lettere - un contorno
  scuro che le rende leggibili su qualsiasi ortofoto - per le etichette del layer selezionato; **Etichette >
  Stile di tutte le etichette...** lo fa per tutti i layer, e *Ripristina predefiniti* rimette lo stile di
  partenza. Lo stile si salva con il chunk, vale anche per gli elementi aggiunti dopo e si annulla con
  *Modifica > Annulla*.
* *Scheda unità* apre la scheda PyArchInit dell'unità selezionata.

<div style="clear: both"></div>

!!! note "Unità di PyArchInit"
    Le unità caricate da PyArchInit tengono il loro `gid`: *Salva modifiche in PyArchInit* (compare sotto
    l'elenco quando c'è qualcosa da salvare) riscrive le modifiche in `pyunitastratigrafiche`. Le unità
    disegnate e le quote si scrivono con *Pubblica*; gli elementi scritti tengono il loro `gid`, così nulla
    viene scritto due volte.

## Foto

![Il pannello Foto](../img/gui/pane-photos.png)

Le miniature delle foto, con un segno per allineata o non allineata e, in basso, i marker su ogni foto (verde:
misurato, blu: da confermare; il suggerimento li elenca). Un doppio clic apre la foto nella vista centrale
*Foto*.

La barra sopra mostra il **filtro** in uso - *Foto di point 1*, *Foto con marker*, le foto di un punto o di
un'area - con *Mostra tutte* e *Precedente* / *Successiva*. I filtri vengono da:

* il clic destro sui marker in *Riferimenti* (*Filtra le foto di ...*);
* il clic destro sull'ortofoto in modalità *Sposta* (*Filtra le foto che vedono questo punto*, *Aggiungi un
  marker qui*);
* il menu di selezione di un poligono (*Filtra le foto che inquadrano quest'area*);
* *Foto del punto* nella vista 3D;
* un nuovo marker, che filtra le foto su di sé.

Il clic destro sulle miniature misura anche la **qualità delle immagini** (la nitidezza di ogni foto confrontata
con le più nitide; *sfocata* sotto 0,5), disattiva le foto sfocate, attiva o disattiva quelle selezionate (una foto disattivata tiene la sua posa, la sua
miniatura è velata di grigio con un distintivo grigio e le elaborazioni successive la lasciano fuori),
imposta le loro maschere e il loro modello di obiettivo (vedi [Foto e marker](photos-markers.md)).

## Sezioni

Le sezioni del progetto: l'elenco, l'anteprima del disegno SVG (adattata al pannello, con linee e scritte
ingrossate perché un disegno lungo metri sulla carta resti leggibile), e i pulsanti:

| Pulsante | Cosa fa |
| --- | --- |
| *Zoom sulla traccia* | la traccia sull'ortofoto |
| *Apri cartella* | il profilo DXF e il DXF 3D in `sezioni/` |
| *Prospetto* | l'ortofoto del muro sul piano della traccia ([prospetti](processing.md#prospetti)) |
| *Pubblica in PyArchInit* | la traccia in `pyarchinit_sezioni` |
| *Elimina* | la sezione e i suoi disegni |

Le sezioni si salvano in `sezioni/sezioni.json` accanto al progetto e tornano quando lo si riapre. Come si
disegnano è in [Disegno e misure](drawing.md#sezioni).

## Console Python

![La console Python](../img/gui/pane-console.png)

Una console Python con il progetto a portata di mano: `doc` (il progetto), `chunk` (il chunk attivo), `app`,
`ppg` (la libreria), `np` e `window`. Ciò che cambia si vede nella finestra. Un blocco incollato di più righe viene eseguito subito. ++ctrl+shift+p++ la porta davanti.

La barra sopra l'output esegue un intero file Python (dalla 1.7.4):

* **Esegui file .py...** sceglie un file (la finestra si apre nella cartella dell'ultimo) e lo esegue;
* **Riesegui** esegue di nuovo l'ultimo file (il nome è nel suggerimento);
* **Recenti** elenca gli ultimi dieci file eseguiti (quelli che non esistono più spariscono dall'elenco);
* **Apri nell'editor** apre l'ultimo file nell'editor degli script dell'[assistente](assistant.md);
* **Pulisci** svuota l'output.

Anche un file `.py` trascinato sulla console viene eseguito (gli altri file sono rifiutati con una riga
nell'output). Il file gira in background come *Strumenti > Automazione > Esegui script Python...*: la finestra di
avanzamento
può fermarlo, la finestra resta utilizzabile e ciò che cambia nel progetto è **un** solo passo di *Modifica >
Annulla*, anche se si ferma a metà per un errore; se un'altra elaborazione è in corso non parte (la console lo
dice). Ciò che stampa compare nella console mentre lo stampa, fra `>>> run <file>` e una riga finale con il
risultato (ok, errore o annullato) e i secondi impiegati; un errore mostra il suo traceback. Durante
l'esecuzione `sys.argv` è `[file]`, `__file__` è il file e la sua cartella viene prima in `sys.path`, così può
importare i moduli che ha accanto. Alla fine i nomi definiti dal file (variabili, funzioni, classi; non quelli
`_privati` né i moduli importati) vengono copiati nella console, come fa `%run` di IPython, ed elencati in una
riga (*Nuovi nomi: ...*): si può continuare a usarli al prompt. Dalla console la stessa cosa è
`window.run_python_file(percorso)` (uno script gira già in background, quindi un file che chiede di eseguire viene
rifiutato).

## Assistente

![Il pannello Assistente](../img/gui/pane-assistant.it.png)

A sinistra una conversazione con un modello linguistico sul progetto e sul programma - un modello su questo
computer, Claude o OpenAI - con il pallino che dice se qualcosa esce dal computer e *Cosa viene inviato*;
a destra un editor di script: *Esegui* fa girare lo script sul progetto in background e *Annulla lo script*
riporta tutto indietro in un passo. Tutto è in [L'assistente](assistant.md).

## Log

![Il pannello Log](../img/gui/pane-log.png)

Ora, livello e messaggio di tutto ciò che è successo. *Mostra* filtra (tutto, avvisi ed errori, errori), la
casella di ricerca trova una parola, e i pulsanti *Copia*, *Salva...*, *Cartella log* e *Pulisci*. Il traceback
di un errore è nel suggerimento della sua riga e nel file salvato. Vedi [Errori e aggiornamenti](help.md).

## PyArchInit

![Il pannello PyArchInit](../img/gui/pane-pyarchinit.png){ align=right width=280 }

Il database dello scavo:

* **Sito del progetto**: lo scavo a cui appartengono le unità e le quote del progetto;
* *Connetti...*, *Database demo*, *Nuovo sito...*, *Nuova US...*;
* l'albero dei siti con le loro unità stratigrafiche e la documentazione: un doppio clic su una US apre la sua
  scheda PyArchInit;
* i **media** della US (o del sito) selezionata, dalla `media_to_entity_table` di PyArchInit: un doppio clic
  apre il file (l'originale, altrimenti la sua copia ridotta) con il programma del sistema.

Cosa si può fare con PyArchInit è in [Strumenti per l'archeologia](archaeology.md#pyarchinit).

<div style="clear: both"></div>

## Proxy US

![Il pannello Proxy US](../img/gui/pane-proxies.png){ align=right width=280 }

I solidi 3D delle unità (*Strumenti > Archeologia > Proxy 3D delle US...*), con volume, area in pianta e quote:

* *Crea proxy...*, *Vedi in 3D* (colorati sopra il modello);
* *Esporta (Extended Matrix)*: un OBJ con un oggetto per unità (`US12`, `USM3`) e lo spostamento delle
  coordinate;
* *Pubblica in PyArchInit* (un media 3D legato a ogni US), *Quote nella scheda US*, *Scheda US*, *Elimina*.

Come si fanno i solidi e come seguono le loro unità è in
[Strumenti per l'archeologia](archaeology.md#proxy-3d-delle-us).

<div style="clear: both"></div>

## Muro tracciato in pianta

*Flusso di lavoro > Prospetti e sviluppi > Muro tracciato in pianta...* lo apre, davanti, e fa partire il tracciamento.
Il prospetto di un
muro che gira gli spigoli o curva, in cinque passi, ognuno con il suo segno (da fare, in corso, fatto) e una riga che
dice cosa ha trovato:

1. *Linea del muro sulla pianta*: *Traccia sulla pianta* (clic nella vista 2D), *Segui il muro fra due clic*, *Usa SAM
   dove il muro è basso*, *Tieni*, *Aggiungi punti di passaggio*, *Proponi i muri*;
2. *Aggancio alla faccia del muro*: la linea agganciata proposta sulla pianta con di quanto ha spostato i vertici,
   *Aggancia alla faccia* (non spuntato all'inizio: il prospetto si costruisce sulla linea cliccata), *Fascia di
   ricerca*, *Smussa la linea*, *Aggancia di nuovo*;
3. *Lato, quote e profondità*: *Lato da cui guardare*, *Quota più bassa*, *Quota più alta*, *Profondità davanti*,
   *Profondità dietro*, *Prolunga prima*, *Prolunga dopo*;
4. *Prospetto*: *Risoluzione*, *Fusione*, *Correzione colore*, *Senza le foto in controluce*, *Nome*, *Costruisci il
   prospetto*, *Esporta per la pubblicazione...*;
5. *Altre campagne*: *Stesso prospetto su altri chunk...*, *Scheda di confronto...*, *Composito delle campagne...*,
   *Rifai il composito*.

La linea appartiene al chunk attivo: un altro chunk o un altro progetto svuota il pannello. Ogni passo è descritto in
[Un muro tracciato in pianta](processing.md#un-muro-tracciato-in-pianta).
