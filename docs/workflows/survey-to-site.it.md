# Dal piano di volo al sito web

Il rilievo da drone di un sito, dal piano del volo fino a un sito web che chiunque può aprire: il volo progettato
prima di andare sul campo, le foto posizionate dalle loro coordinate GNSS, il DEM e l'ortofoto, il rilievo letto con
il plugin Terreno, pietre e muri proposti da Samgeo, i disegni archiviati in PyArchInit o in un database GIS, e il
sito pubblicato sul web.

**Video** - *Da un rilievo al suo sito web* (0:59) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-02-survey-to-site.jpg" src="https://ppg-video.pyarchinit.com/cross-02-survey-to-site.mp4" width="100%"></video>

## Che cosa ottieni

* un piano di volo nel formato del tuo drone, con i target GNSS come discese, e dopo il volo il confronto fra gli
  scatti previsti e le foto fatte;
* la nuvola densa, il DEM e l'ortofoto del sito, posizionati dal GNSS delle foto e dai target;
* visualizzazioni del rilievo, reticolo idrografico e bacini, conche e rilievi del terreno;
* pietre o muri proposti sull'ortofoto, controllati da te e trasformati in unità;
* ortofoto, DEM e unità in PyArchInit, oppure in un database GeoPackage, PostGIS o SpatiaLite;
* un sito web statico del rilievo, visto in anteprima sul tuo computer e, se vuoi, pubblicato su Cloudflare.

## Che cosa serve

* I plugin **Piani di volo**, **Terreno** e **Samgeo**, e **Archivio GIS** se archivi fuori da PyArchInit
  ([Installare un plugin](../plugins/guides.md#install)).
* Un progetto con un chunk in un sistema di riferimento proiettato (un fuso UTM, una griglia nazionale): il piano
  di volo ci disegna sopra e calcola la copertura solo in un sistema così ([Cosa serve](../plugins/flightplan.md#cosa-serve)).
* Meglio ancora, un DEM o un'ortofoto di un rilievo precedente o di un volo veloce di ricognizione, per seguire il
  terreno e come sfondo del piano. Senza, il piano si fa su un suolo piano.
* Per il sito web, un account Cloudflare con Node.js e wrangler, oppure un altro hosting statico qualsiasi
  ([La prima volta, passo per passo](../gui/web-publish.md#la-prima-volta-passo-per-passo)).

## I passi

### 1. Progettare il volo

*Plugin > Piani di volo > Pannello Piani di volo*. Segui i passi nell'ordine: l'[area](../plugins/flightplan.md#1-area)
(disegnata sulla vista, da un layer o da un file), la [camera](../plugins/flightplan.md#2-camera), i
[parametri](../plugins/flightplan.md#3-parametri) con l'obiettivo (*Ortofoto*, *Modello del terreno (DEM)*,
*Modello 3D completo*...) e **Progetta**. Con un DEM del progetto spunta **Segui il terreno**
([Terreno](../plugins/flightplan.md#terrain)) e leggi la [copertura prevista](../plugins/flightplan.md#coverage).
Aggiungi i target GNSS *Da CSV...* o *Dai marker del chunk* ([Target](../plugins/flightplan.md#7-target)): il drone
scende sopra ognuno.

Poi **Esporta...** nel formato del tuo drone, oppure **Copia in DJI Fly...** ([Esporta](../plugins/flightplan.md#8-esporta)).
Lo spazio aereo, i permessi e gli ostacoli restano compito del pilota.

### 2. Le foto e le loro posizioni

Dopo il volo, *Flusso di lavoro > Foto e chunk > Aggiungi cartella...* (o *Aggiungi foto...*) porta le foto nel chunk.
Le posizioni
vengono dal GPS dell'EXIF; per un drone con RTK o una base, dagliene di migliori nel pannello *GNSS* (*Strumenti >
GNSS > Pannello GNSS*): *File MRK di DJI...*, *Correzioni PPK...* o *File di posizioni...*
([Posizioni GNSS delle foto](../gui/photos-markers.md#posizioni-gnss-delle-foto)).

Di nuovo nel pannello *Piani di volo*, **Confronta** mette le foto a fronte del piano: gli scatti abbinati, quelli
mancanti (il layer rosso *Piano di volo: scatti mancanti*), gli scarti ([Dopo il volo](../plugins/flightplan.md#9-dopo-il-volo)).
Fallo finché puoi ancora volare di nuovo.

### 3. Allineare, controllare, georeferenziare

*Flusso di lavoro > Allinea foto...* ([Allineare le foto](../gui/processing.md#allineare-le-foto)). I target:
*Flusso di lavoro > Marker e riferimenti > Rileva marker codificati...* per i target codificati stampati, oppure i
marker messi nelle foto
([Marker](../gui/photos-markers.md#marker)); poi *Importa riferimenti...* con le loro coordinate e *Ottimizza
camere*. *Flusso di lavoro > Controllo dell'allineamento > Controllo prima di lasciare il sito* elenca le aree viste da
poche foto, le foto sfocate
e i marker in poche foto ([Controllo prima di lasciare il sito](../gui/processing.md#controllo-prima-di-lasciare-il-sito)).

### 4. Nuvola densa, DEM, ortofoto

*Flusso di lavoro > Costruisci nuvola densa...*, *Costruisci DEM...*, *Costruisci ortofoto...*
([I prodotti](../gui/processing.md#i-prodotti)). Per l'acqua, le conche e i rilievi del suolo nudo, classifica la
nuvola (*Strumenti > Nuvola e modello > Classificazione della nuvola*) e costruisci un secondo DEM della sola classe
*Terreno*; rendilo
la versione attiva (tasto destro nell'*Area di lavoro*, *Rendi attiva (la usano gli altri strumenti)*) prima delle
analisi di Terreno ([Superficie o terreno](../plugins/terrain.md#dsm-dtm)).

### 5. Leggere il rilievo

* *Strumenti > DEM e terreno > Visualizzazioni del rilievo...*: sky-view factor, openness, rilievo locale e multiscala e
  l'*Ombreggiatura da più direzioni* ([Visualizzazioni del rilievo](../gui/archaeology.md#visualizzazioni-del-rilievo)).
* *Plugin > Terreno > Analisi del terreno...* apre il pannello *Terreno*: *Idrologia...* per il reticolo e i bacini
  ([Idrologia](../plugins/terrain.md#hydrology)), *Geomorfometria...* per la posizione topografica e le forme del
  rilievo, *Depressioni e rilievi...* per buche e cumuli con il loro volume
  ([Depressioni e rilievi](../plugins/terrain.md#depressions)). *Vettori nei layer* mette reticolo, bacini e conche
  fra i layer della vista.

### 6. Pietre e muri proposti da Samgeo

*Plugin > Samgeo > Pannello Samgeo* ([I passi nel programma](../plugins/samgeo.md#program)): **Cerca** *pietre* o
*muri*, il **Raster** (l'ortofoto, o una visualizzazione del rilievo del DEM), **Dove**, poi *Trova*. Per i muri,
**Sopra il suolo (DEM)** tiene solo ciò che sta sopra il suolo locale. Elimina le proposte sbagliate con *Seleziona*
e Canc ([Controllare le proposte](../plugins/samgeo.md#check)), poi *US...* trasforma le altre in unità stratigrafiche
del chunk ([US](../plugins/samgeo.md#units)).

### 7. Nell'archivio

* **PyArchInit**: *PyArchInit > Connetti...*, scegli il sito del progetto, poi *PyArchInit > Pubblica ortofoto / DEM
  / modello...* e *Pubblica unita' e quote disegnate* ([Pubblicare](../gui/archaeology.md#pubblicare)).
* **Un database GIS a sé**: *Plugin > Archivio GIS > Salva in un database GIS...* scrive quote, curve di livello,
  unità, sezioni, pietre, marker, DEM e ortofoto in un database GeoPackage, PostGIS o SpatiaLite
  ([Salvare in un database GIS](../plugins/gis-archive.md#dialog)). Non scrive nelle tabelle di PyArchInit.

### 8. Il sito web

*File > Esporta > Sito web (Pubblica sul web)...* apre il pannello **Pubblica sul web**, in quattro passi: **Scegli i
contenuti** (chunk, prodotti, lingue, **Sistema locale** o **Coordinate vere**; con PyArchInit collegato, **Schede US
da PyArchInit**), **Costruisci**, **Anteprima** nel browser, **Pubblica** su Cloudflare dopo **Controlla**
([Sito web](../gui/exports.md#sito-web-pubblica-sul-web), [Pubblicare il sito web](../gui/web-publish.md)).

Facoltativo: spunta *Altri raster* nel passo 1 (prodotti del rilievo, versioni del DEM, raster dei plugin come le
analisi del Terreno); ognuno diventa un livello della pianta con la sua legenda, spento all'apertura della pagina (riga
di comando: `ppg web rasters` / `--raster NOME`).

## Alla fine

* il piano di volo e il suo confronto con il volo, nel chunk;
* nuvola densa, DEM (superficie e terreno), ortofoto, georeferenziati;
* le visualizzazioni del rilievo e i prodotti del pannello Terreno, con le esportazioni GeoTIFF e GeoPackage;
* le unità nate dalle proposte di Samgeo, nel progetto e in PyArchInit o nel database GIS;
* la cartella del sito web accanto al progetto e, una volta pubblicato, il suo indirizzo.

## Attenzione, e quanto ci vuole

* **Il confronto dopo il volo** è stato provato solo su dati sintetici, e con un GPS semplice (± 5 m) i suoi scarti
  sono soprattutto l'errore del GPS ([Dopo il volo](../plugins/flightplan.md#9-dopo-il-volo)).
* **Un DEM della superficie non è il terreno**: un albero diventa un rilievo, un'auto parcheggiata una diga di
  traverso a un solco. Per acqua, conche e rilievi usa il DEM della classe *Terreno*.
* **Scaricamenti la prima volta**: WhiteboxTools per Terreno (circa 40 MB), PyTorch e i modelli per Samgeo (circa
  2 GB, poi circa 1 GB di pesi alla prima ricerca).
* **Samgeo sul processore** impiega decine di secondi per un tassello di 1024 pixel: cerca prima nella parte
  visibile della vista o in un poligono disegnato.
* **Che cosa arriva nel sito web** è ciò che elenca il passo 1 del suo pannello: ortofoto, DEM, unità, disegni,
  modello, sezioni e prospetti, la nuvola se spuntata. I raster del pannello Terreno restano nel progetto, in QGIS e
  nelle loro esportazioni.
* **Le coordinate vere** nel sito dicono a tutti dove si trova il sito: il pannello le segnala in rosso, e il
  *Sistema locale* è la scelta predefinita.
