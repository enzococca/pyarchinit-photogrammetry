# Prospezione del paesaggio in un solo progetto

Un sito e il suo intorno letti con più strumenti in un solo progetto: il modello del terreno dal rilievo da drone, i
crop mark di Sentinel-2, le griglie della prospezione geofisica, le analisi del rilievo, i sondaggi del geoarcheologo
e una simulazione di come la superficie può cambiare negli anni. Ogni plugin lavora sullo stesso chunk, nello stesso
sistema di riferimento, sopra la stessa ortofoto e lo stesso DEM; si incontrano nelle viste 2D e 3D, nelle versioni del
DEM e nel progetto QGIS del programma.

**Video** - *Un paesaggio: nuvole, terreno, cambiamento* (1:01) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-06-landscape.jpg" src="https://ppg-video.pyarchinit.com/cross-06-landscape.mp4" width="100%"></video>

## Che cosa ottieni

* un modello del terreno (DTM) del sito;
* mappe dei crop mark e compositi di una stagione, da Sentinel-2;
* le griglie geofisiche posate sul rilievo, filtrate, con le anomalie che hai disegnato; le sezioni ERT sotto le loro
  linee;
* posizione topografica, forme del rilievo, conche e rilievi, reticolo idrografico;
* superfici di contatto, sezioni e un modello 3D delle unità dai sondaggi;
* scenari di erosione e deposito negli anni, tenuti come versioni del DEM;
* una mappa delle anomalie dove le fonti concordano, verificata con i sondaggi;
* tutto in un solo progetto QGIS, e in file GeoTIFF e GeoPackage.

## Che cosa serve

* Un chunk in un **sistema di riferimento proiettato in metri** (un fuso UTM, una griglia nazionale), con il suo DEM e
  la sua ortofoto: Sentinel-2 vuole un sistema sulla Terra, la georeferenziazione delle griglie vuole un sistema di
  riferimento, i sondaggi vanno misurati nello stesso sistema.
* I plugin **Sentinel-2**, **Geofisica**, **Terreno**, **Geoarcheologia**, **Paesaggio nel tempo** e **Mappa delle anomalie**; **terrio** se
  classifichi il terreno con quello ([Installare un plugin](../plugins/guides.md#install)).
* Le griglie esportate come numeri (Surfer GRD, XYZ o GeoTIFF), i picchetti della griglia visibili nell'ortofoto o
  misurati; i log dei sondaggi come tabelle CSV.

## I passi

### 1. Il modello del terreno

Costruisci la nuvola densa e classificala - *Strumenti > Nuvola e modello > Classificazione della nuvola*, oppure
*Plugin > terrio >
Classifica il terreno (SMRF, CSF, PMF)...* ([Classificare il terreno](../plugins/terrio.md#ground)) - poi *Flusso di
lavoro > Costruisci DEM...* della sola classe *Terreno*. Rendilo la versione attiva (tasto destro nell'*Area di
lavoro*, *Rendi attiva (la usano gli altri strumenti)*): Terreno e Paesaggio lavorano sul DEM attivo
([Superficie o terreno](../plugins/terrain.md#dsm-dtm)).

### 2. I crop mark da Sentinel-2

Nel pannello *Sentinel-2*: l'area *Dal DEM o dall'ortofoto* con un margine, *Cerca* fra due date, *Scarica e calcola*,
poi un indice e una data o un periodo e *Mappa dei crop mark* o *Composito del periodo*
([Passo per passo](../plugins/sentinel2.md#program), [Compositi e mappe dei crop mark](../plugins/sentinel2.md#products)).
I prodotti vanno sopra l'ortofoto con *Sovrapponi*.

### 3. Le griglie geofisiche

Nel pannello *Geofisica*: *Importa griglia...* con il tipo e le unità ([Importare una griglia](../plugins/geophysics.md#import)),
*Georeferenzia...* con *Angoli della griglia = marker* - marker posati sui picchetti degli angoli nell'ortofoto - oppure
con *Origine e azimut*, o con *Coppie di coordinate digitate* ([Georeferenziare](../plugins/geophysics.md#georef)).
*Filtri...* in copie, *Sovrapponi alla vista*, poi *Disegna anomalia* per ciò che leggi, con un'etichetta e una nota
([Anomalie](../plugins/geophysics.md#anomalies)). Un profilo ERT passa per la scheda ERT ([ERT](../plugins/geophysics.md#ert)).

### 4. Il rilievo

*Plugin > Terreno > Analisi del terreno...*: *Geomorfometria...* per la posizione topografica e le forme del rilievo,
*Depressioni e rilievi...* per conche e rilievi annidati con il loro volume, *Idrologia...* per l'acqua
([Terreno](../plugins/terrain.md#program)). Il programma aggiunge *Strumenti > DEM e terreno > Visualizzazioni del
rilievo...* ([Visualizzazioni del rilievo](../gui/archaeology.md#visualizzazioni-del-rilievo)).

### 5. I sondaggi

Nel pannello *Geoarcheologia*: *Importa sondaggi...* ([Importare i sondaggi](../plugins/geoarchaeology.md#import));
lascia vuota la colonna `quota` e il plugin legge dal DEM la quota di ogni collare ([Quote](../plugins/geoarchaeology.md#elevations)).
Controlla l'*Ordine delle unità...*, poi *Superfici...*, sezioni, colonne e *Modello 3D...*
([Modello 3D delle unità](../plugins/geoarchaeology.md#model)).

Con un modello 3D delle unità nel chunk, le sezioni ERT del plugin Geofisica vengono disegnate **Nella vista 3D**
insieme a quelle unità e alle carote al loro posto ([La sezione](../plugins/geophysics.md#ert-section)).

### 6. Il paesaggio negli anni

*Plugin > Paesaggio nel tempo (Landlab) > Paesaggio nel tempo...*: il *DEM di partenza* (il modello del terreno), uno
*Scenario*, gli *Anni*, poi *Avvia la simulazione* ([Lo scenario](../plugins/landscape.md#scenario)).
*Aggiungi come versione del DEM* tiene la superficie finale fra le versioni del DEM
([Una versione del DEM](../plugins/landscape.md#version)): rendila attiva e le analisi di Terreno, le curve e le sezioni
lavorano sulla superficie simulata; rendi di nuovo attivo il modello del terreno per tornare indietro. *Confronta con
un altro chunk...* mette il risultato a fronte del DEM di un rilievo successivo ([Confronto](../plugins/landscape.md#compare)).

### 7. La mappa delle anomalie

Con il programma 2.2.0 ogni plugin qui sopra pubblica i suoi livelli nel registro dei livelli. Nel pannello
*Geoarcheologia*, *Unità archeologiche...* segna quali unità sono archeologiche, e ogni sondaggio diventa positivo,
negativo o sconosciuto ([Unità archeologiche](../plugins/geoarchaeology.md#archaeological)). Poi *Plugin > Mappa delle
anomalie* elenca i crop mark, le griglie e il rilievo, tutti spuntati: scegli il bersaglio (un muro sepolto o un
fossato), l'area e le maschere, e avvia ([Passo per passo](../plugins/anomalies.md#program)). Le celle dove almeno due
fonti indipendenti concordano diventano poligoni di anomalia, ognuno con le sue fonti e, dove ci sono sondaggi, se lo
confermano ([La verifica con i sondaggi](../plugins/anomalies.md#boreholes)). La mappa resta fuori dal sito web pubblico
se non la spunti ([Sul sito web](../plugins/anomalies.md#site)).

### 8. Tutto insieme

Il pulsante *QGIS* o *Apri in QGIS* di Sentinel-2, Geofisica, Geoarcheologia e Terreno apre il progetto QGIS del
programma con i loro prodotti, nascosti all'inizio; ci sono anche le simulazioni di Paesaggio, per un chunk
georeferenziato ([Sentinel-2 in QGIS](../plugins/sentinel2.md#export), [Geofisica in QGIS](../plugins/geophysics.md#export),
[Geoarcheologia in QGIS](../plugins/geoarchaeology.md#export), [Gli strati di una simulazione](../plugins/landscape.md#layers)).
Lì confronti un crop mark, un'anomalia e una conca sullo stesso terreno.

## Alla fine

* il modello del terreno e le sue versioni (fra cui le superfici simulate);
* i prodotti di Sentinel-2, le griglie georeferenziate e le anomalie, i prodotti di Terreno, le superfici dei sondaggi e
  le unità in 3D, le simulazioni di Paesaggio - nel progetto, nell'Area di lavoro e nel progetto QGIS;
* le esportazioni GeoTIFF e GeoPackage di ciascuno, dai loro pulsanti *Esporta...* e da *File > Esporta > Dai plugin*.

## Attenzione, e quanto ci vuole

* **I plugin si incontrano nel registro dei livelli** (programma 2.2.0), nel DEM (la sua versione attiva) e nella vista
  3D delle sezioni ERT. La mappa delle anomalie indica dove le fonti concordano; non sostituisce la lettura di ognuna,
  sulla vista o in QGIS.
* **Lo stesso sistema di riferimento** per tutto: sondaggi e picchetti delle griglie misurati in un altro finiscono nel
  posto sbagliato. Una mediana delle quote dei collari lontana dal DEM vuol dire sistemi di quote diversi
  ([Quote](../plugins/geoarchaeology.md#elevations)).
* **Sentinel-2 ha celle di 10 m**: mostra campi e forme grandi, non muri.
* **Paesaggio dà scenari, non previsioni.** Il pannello stima la durata prima di avviare (oltre 2 ore *Avvia la
  simulazione* è disattivato); una cella più grossa la rende molto più veloce ([Quanto dura](../plugins/landscape.md#time)).
  Landlab si installa la prima volta (circa 500 MB).
* **Scaricamenti**: WhiteboxTools (circa 40 MB) per Terreno; pyGIMLi per l'inversione ERT
  ([Installare pyGIMLi](../plugins/geophysics.md#ert-install)).
