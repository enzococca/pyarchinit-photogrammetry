# Disegno e misure

Sull'ortofoto e sul DEM si disegnano le unità stratigrafiche, le tracce di sezione e le quote, si misurano
distanze, aree e volumi, e SAM disegna unità e pietre al posto tuo. Ciò che disegni si salva con il progetto,
arriva in QGIS con il collegamento dal vivo e va in PyArchInit con *Pubblica*.
Per mettere su carta la pianta o un prospetto con i suoi disegni: [Stampare una vista in scala](print-view.it.md).

**Video** - *Sezioni, misure e tavole stampate* (0:49) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/core-09-sections.jpg" src="https://ppg-video.pyarchinit.com/core-09-sections.mp4" width="100%"></video>

## Gli strumenti di disegno

![La barra laterale con il gruppo Disegno aperto](../img/gui/toolbar-drawing.png)

Gli strumenti sono nella barra laterale a sinistra dell'ortofoto e del DEM, in gruppi: *Naviga*, *Disegno*,
*Misure*, *Sezioni e analisi*, *SAM e patch*, *Layer e uscite*. Un clic su un gruppo apre il suo
pannello con gli strumenti; la scelta di uno strumento, ++esc++ o un clic sulla vista lo chiudono, la puntina lo
tiene aperto (vedi [la barra laterale](index.md#la-barra-laterale-della-vista-2d)). *Vista > Barre > Barra di
disegno classica* li rimette in una barra orizzontale.

| | Strumento | Cosa fa |
| --- | --- | --- |
| ![](../img/gui/icons/sposta-interroga.png){ width=20 } | **Sposta** | spostarsi e ingrandire; un clic su un elemento mostra i suoi attributi |
| ![](../img/gui/icons/seleziona.png){ width=20 } | **Seleziona** | scegliere gli elementi da eliminare, unire o ritagliare ([sotto](#selezionare-eliminare-unire)) |
| ![](../img/gui/icons/disegna-unita-stratigrafica.png){ width=20 } | **Disegna US** | un'unità per vertici; *Mano libera* nel suo menu ([sotto](#unita-stratigrafiche)) |
| ![](../img/gui/icons/modifica-i-vertici-delle-unita.png){ width=20 } | **Vertici** | spostare, aggiungere e togliere i vertici di un'unità; *Rimodella* nel suo menu ([sotto](#modificare-le-unita)) |
| ![](../img/gui/icons/snap.png){ width=20 } | **Snap** | i punti sui vertici e sui segmenti dei layer visibili |
| ![](../img/gui/icons/traccia-sezione.png){ width=20 } | **Sezione** | due clic: la sezione del modello lungo la traccia ([sotto](#sezioni)) |
| ![](../img/gui/icons/misura-distanza.png){ width=20 } | **Misura** | distanza e dislivello |
| ![](../img/gui/icons/quota-puntuale-pyarchinit-quote.png){ width=20 } | **Quota** | una quota per `pyarchinit_quote` ([sotto](#quote)); *Punto di misura* nel suo menu |
| ![](../img/gui/icons/punto-di-misura-quota-temperatura-bande-e-indici-nel-punto.png){ width=20 } | *Punto di misura* (menu di **Quota**) | un punto di misura: quota, temperatura, bande e indici |
| ![](../img/gui/icons/marker-clic-su-un-punto-proiettato-sulle-foto-che-lo-vedono.png){ width=20 } | **Marker** | un marker dove fai clic ([marker](photos-markers.md#marker)) |
| ![](../img/gui/icons/linea-di-rottura-per-il-tin-e-la-modifica-del-dem.png){ width=20 } | **Linee** | linee di rottura, linee morbide e contorni per il TIN e la modifica del DEM; il tipo nel suo menu ([TIN e linee di rottura](../tin.md#linee-di-rottura)) |
| ![](../img/gui/icons/disegno-libero-linee-poligoni-e-punti-in-layer-propri-anche-in-3d.png){ width=20 } | **Libero** (*Disegno libero*) | linee, poligoni e punti in layer tuoi, in 3D sul modello; il tipo, il layer e *Proprietà...* nel suo menu ([sotto](#disegni-liberi-2d-e-3d)) |
| ![](../img/gui/icons/segment-anything-sam.png){ width=20 } | **SAM** | unità e pietre disegnate da Segment Anything ([sotto](#segment-anything)) |
| ![](../img/gui/icons/patch-dell-ortofoto-assegna-le-immagini-a-un-area.png){ width=20 } | **Patch** | la foto da usare in un'area dell'ortofoto o del prospetto mostrato ([patch](processing.md#patch-dellortofoto)) |
| ![](../img/gui/icons/elimina-selezionati.png){ width=20 } | **Elimina** | gli elementi selezionati (++delete++) |
| ![](../img/gui/icons/unisci-selezionati.png){ width=20 } | **Unisci** | le unità selezionate in un solo poligono, o linee contigue |
| ![](../img/gui/icons/cancella-disegni.png){ width=20 } | **Cancella disegni** | tutti i disegni del chunk |
| ![](../img/gui/icons/layer.png){ width=20 } | **Layer** | il [pannello Layer](panes.md#layer); *Sezioni* nel suo menu |
| ![](../img/gui/icons/sezioni.png){ width=20 } | *Sezioni* (menu di **Layer**) | il [pannello Sezioni](panes.md#sezioni) |
| ![](../img/gui/icons/apri-in-qgis-collegamento-dal-vivo.png){ width=20 } | **QGIS** | apre i disegni in QGIS ([QGIS dal vivo](archaeology.md#qgis-dal-vivo)) |
| ![](../img/gui/icons/pubblica.png){ width=20 } | **Pubblica** | scrive in PyArchInit le unità disegnate e le quote |

*Strumenti > Disegno* ha gli stessi strumenti e qualcuno in più che lavora su un'area: *Ritaglio*,
*Modifica DEM*, *Ritaglia o esporta con il poligono selezionato*. *Area e superficie 3D* (gruppo *Misure*) misura
un'area.

## Unità stratigrafiche

![Le unità sull'ortofoto](../img/gui/view-ortho-units.png)

1. **Disegna US**: clic sui vertici, doppio clic per chiudere. Con **Mano libera** (nel menu del pulsante, come
   le tecniche di digitalizzazione di QGIS) premi, traccia e rilascia; il pulsante poi mostra la sua icona.
2. La scheda chiede i campi di `pyunitastratigrafiche` di PyArchInit: area, US (o una US esistente del sito), tipo
   di unità (`unita_tipo_s`), indice stratigrafico (`stratigraph_index_us`: 1 caratterizzazione, 2 limite di US),
   tipo (`tipo_us_s`), disegnatore, data, rilievo originale. Il layer mostra le stesse colonne (`scavo_s`,
   `area_s`, `us_s`...).

Le unità disegnate si salvano nel progetto e tornano quando lo si riapre.

**Snap** (il suo menu: vertici, segmenti, tolleranza 6/12/20 px) mette i punti di ogni strumento di disegno
esattamente sui vertici o sui bordi dei layer visibili, segnati da un quadrato (vertice) o da un cerchio (segmento)
magenta: le unità tracciate lungo un limite esistente lo condividono, senza buchi né sovrapposizioni.

*PyArchInit > Pubblica unità e quote disegnate* scrive `pyunitastratigrafiche`; *Carica poligoni US sull'ortofoto*
mostra le unità già nel database.

??? example "Riga di comando e API"
    `pa.publish_units(units, sito)`, `pa.us_polygons(sito)`, `archaeo.stratigraphy.export_units`

## Modificare le unità

![Lo strumento Vertici](../img/gui/view-vertices.png)

**Vertici** (*Modifica i vertici delle unita'*): fai clic su un'unità e compaiono i suoi vertici (quadrati bianchi)
con la metà di ogni lato (punti azzurri).

| Per... | fai così |
| --- | --- |
| spostare un vertice | trascinalo |
| aggiungere un vertice | trascina la metà di un lato |
| togliere un vertice | ++alt++ + clic o clic destro su di esso, oppure ++delete++ sull'ultimo toccato |
| tenere il contorno | ++enter++, o un clic su un'altra unità |
| rimetterlo com'era | ++esc++ |

*Snap* funziona mentre trascini.

**Rimodella** (*Rimodella un'unita' con una linea*, nel menu di *Vertici*) funziona come *Reshape Features* di
QGIS: fai clic sui vertici di una linea che attraversa due volte il contorno di un'unità, doppio clic o ++enter++, e
il contorno tra i due incroci diventa la linea. Tracciata fuori allarga l'unità, tracciata attraverso toglie la
parte più piccola; i buchi interni restano.

* Ogni modifica è una voce di *Modifica > Annulla* e una riga del log (*Vertici di US 6: area ... m2*, *Rimodellata
  US 6*); un contorno che si incrocerebbe da sé viene rifiutato.
* Il proxy dell'unità (*Proxy US*) viene ricostruito da solo con la sua base, e annullare la modifica riporta anche
  il proxy.
* Un poligono di PyArchInit cambiato così aspetta *Salva modifiche in PyArchInit*. Lo stesso vale per ciò che si
  salva in QGIS con il collegamento dal vivo.

??? example "Riga di comando e API"
    `archaeo.stratigraphy.reshape_polygon(polygon, line)`; `RasterView.begin_vertex_edit`, `move_vertex`,
    `insert_vertex`, `remove_vertex`, `end_vertex_edit`

## Selezionare, eliminare, unire

**Seleziona**: clic su un elemento, ++shift++ / ++ctrl++ + clic per aggiungerne o toglierne uno, trascina un
riquadro per selezionare tutto ciò che tocca (i layer nascosti vengono saltati). La selezione è contornata in ciano
e, per un solo elemento, i suoi attributi compaiono nel pannello *Layer*.

* **Elimina** (o il tasto ++delete++) toglie unità, singole parti di unità in più parti, tracce di sezione con i
  loro disegni, linee di curve e di piante a quota, punti.
* **Unisci** fonde unità in un solo poligono (scegli di chi tenere numero di US, area e tipo; le fessure sottili
  tra unità disegnate affiancate si chiudono) o linee contigue dello stesso layer.
* Il clic destro apre gli stessi comandi; ++esc++ toglie la selezione.

I poligoni caricati da PyArchInit cambiano in `pyunitastratigrafiche` solo con *Salva modifiche in PyArchInit*
(pannello *Layer*), che chiede prima di eliminare.

??? example "Riga di comando e API"
    `pa.update_unit(gid, geometry=..., crs=...)`, `pa.delete_unit(gid)`

## Quote

**Quota** (separata da SAM): un clic legge la quota sul DEM a piena risoluzione, poi i campi di
`pyarchinit_quote`: area, US, tipo di unità, quota (modificabile), unità di misura, disegnatore, data, rilievo
originale. *Non chiedere piu'* li tiene per i clic successivi (scegli di nuovo lo strumento per cambiarli). I punti
vanno nel layer *Quote*, si salvano nel progetto e si scrivono con *Pubblica*.

??? example "Riga di comando e API"
    `pa.publish_quote(points, sito, crs)`, `pa.publish_elevations(chunk, sito, area, us, points)`

## Punti di misura

**Punto** (*Punto di misura*) mette un punto dove fai clic con le sue coordinate, la quota del DEM, la temperatura e
la sua anomalia, la riflettanza di ogni banda e gli indici. I punti vanno nel layer *Punti di misura*, si salvano
con il progetto, arrivano in QGIS con gli altri layer e si esportano come GeoPackage, CSV o GeoJSON (*Esporta i
punti di misura...*). Vedi [Multispettrale e termico](multispectral.md).

## Disegni liberi (2D e 3D)

I disegni liberi sono linee, poligoni e punti posati sul modello in **layer tuoi** (uno predefinito, *Disegni 3D*): il
contorno di un muro, una crepa, un reperto, un profilo, tutto ciò che non è un'unità stratigrafica. Ogni vertice ha la
sua quota sulla superficie; si salvano con il progetto, si vedono nella vista 3D, sulla pianta e sui prospetti, si
misurano in 3D, si esportano e si importano. Niente diventa da sé una US o una scheda di PyArchInit: un poligono
libero può diventare una US più tardi con lo strumento *US*.

![Disegni liberi nella vista 3D: una linea sul muretto, la cresta del muro nel layer "Muri", un poligono sul piano e
un punto](../img/free-3d.png)

**Nella vista 3D** (*Disegna* nella sua barra laterale: *Linea 3D*, *Poligono 3D*, *Punto 3D*):

* ogni clic mette un vertice sulla superficie sotto il cursore (il modello mostrato; senza modello il punto della
  nuvola densa che la linea di vista incontra: il ripiego dei punti scelti); trascinare fra un clic e l'altro fa
  ancora ruotare la vista, che resta viva, con un elastico fino al cursore;
* un vertice si aggancia ai vertici dei disegni liberi e ai marker entro pochi pixel, mai a uno nascosto dietro la
  superficie;
* **Backspace** toglie l'ultimo vertice, **Invio** o un doppio clic finisce la linea o chiude il poligono, **Esc**
  rinuncia; lo strumento resta attivo per il disegno successivo fino a Esc;
* i segmenti sono dritti fra i vertici: **Drappeggia sul modello** aggiunge vertici sulla superficie ogni 20 pixel
  dello schermo, così una linea segue il terreno o un muro;
* **Seleziona e modifica**: un clic sceglie un disegno (più spesso) e mostra i suoi vertici sulla vista ferma; trascina
  un vertice per spostarlo (si riprende sulla superficie dove lo lasci, mai a mezz'aria), Canc toglie il vertice scelto
  o, se nessuno è scelto, il disegno (un poligono tiene tre vertici, una linea due), un doppio clic apre la scheda.
  Un disegno nascosto dal modello non si sceglie dove la vista non lo mostra (con la scheda grafica); il renderer più
  semplice, senza scheda grafica, dipinge i disegni sopra il modello, quindi lì si sceglie ogni disegno che si vede.

**Sulla pianta o su un prospetto** (*Disegno libero* nella barra laterale, il suo menu per *Linea*, *Poligono*,
*Punto*, il layer e *Nuovo layer...*): clic sui vertici come con gli altri strumenti (con lo snap; un poligono anche a
mano libera); sulla pianta ogni vertice prende la quota del DEM in quel punto, su un prospetto la profondità del suo
rilievo, così il disegno è lo stesso elemento 3D. Un vertice senza valore prende quello interpolato lungo il disegno
dai vicini; un disegno senza nessun vertice sul DEM (o sul rilievo) viene rifiutato. Su un raster fatto prima
dell'ultimo cambio del sistema del chunk (*da rifare*) lo strumento è rifiutato, come gli altri strumenti di disegno.

![I disegni liberi sulla pianta, con i loro layer nel pannello Layer](../img/free-plan.png)

**Layer e viste.** Ogni layer tuo è un layer *Disegni 3D: <nome>* della vista 2D, con il suo colore, nel
[pannello Layer](panes.md#layer); nasconderlo lì lo nasconde anche nella vista 3D. Sulla pianta i disegni si vedono per
x, y; su un prospetto quelli che stanno sulla sua faccia (entro la sua profondità, più due celle): un disegno solo in
parte dentro mostra le sue parti dentro, come linee. Seleziona e ++delete++ in 2D eliminano i disegni; ogni modifica è
un passo di *Modifica > Annulla*. I disegni seguono il chunk quando il suo sistema cambia dentro il programma (un
orientamento, il sistema del rilievo, chunk allineati, la georeferenziazione rifatta), non un nuovo allineamento da
solo (i suoi marker riportano il chunk nello stesso sistema). Dopo un nuovo allineamento i disegni fatti prima non si
spostano al primo adattamento della georeferenziazione (*Aggiorna georeferenziazione*), che li adotta nel nuovo
allineamento: da lì seguono gli adattamenti successivi. Quelli disegnati dopo il nuovo allineamento seguono già il
primo.

**La scheda** (doppio clic su un disegno in 2D o in 3D, o *Disegno libero > Proprietà...*): nome, layer (anche nuovo),
colore (vuoto: quello del layer), attributi come righe campo/valore, i vertici con la quota che si può scrivere, e le
misure.

![La scheda di un disegno libero](../img/free-form.png)

**Misure.** Una linea: lunghezza 3D, lunghezza in pianta, dislivello. Un poligono: perimetro 3D, area nel suo piano
medio (vale anche sui muri) e in pianta, pendenza ed esposizione, e la **superficie del modello** al suo interno: la
superficie continua su cui il poligono è stato disegnato, vista dal suo lato (un oggetto con una mesh a sé - una cassa
posata sul terreno, un'isola in una buca - si misura disegnandoci sopra); le facce esattamente verticali in pianta non
contano, i lati verticali dentro il contorno contano la loro area; una copertura sotto 1 dice che il modello non copre
tutto il contorno. *Misura area* su un poligono libero selezionato mostra le stesse misure.

**Fuori e di nuovo dentro.** *File > Esporta > Disegni 3D...* li scrive tutti, o un layer, in DXF 3D (un layer DXF per
layer), GeoPackage con Z, GeoJSON o un CSV dei vertici; *File > Importa > Disegni 3D...* legge un GeoPackage, un
GeoJSON o un DXF ([esportazioni](exports.md#disegni-3d)). Con il collegamento dal vivo arrivano in QGIS come un layer per
ognuno dei loro layer (*Disegni 3D: Muri*; due o tre, *- linee / poligoni / punti*, per un layer con più tipi di
geometria) e in RustGIS come tre layer *Disegni 3D - linee / poligoni / punti (ppg)*. Con QGIS il collegamento è nei due sensi: un disegno
libero modificato, eliminato o disegnato lì e salvato torna qui, con le sue quote (un vertice che non ne ha prende
quella del DEM) - vedi [QGIS dal vivo](../integrations.md#nei-due-sensi); con RustGIS va in un solo senso. Il primo
disegno libero di un layer fatto dopo aver creato il progetto QGIS chiede di crearlo di nuovo (*QGIS > Apri in QGIS*), come per i
prospetti. Dalla riga di comando: `ppg drawings3d progetto.ppg list | export --out FILE | import FILE`.

## Un disegno classificato per orientamento

*Strumenti > Disegno > Classifica un disegno...* divide le linee di un disegno secondo la loro direzione rispetto a un
asse. È il primo passo per i plugin che leggono un disegno fatto a mano: le ordinate e i comenti di uno scafo
([Relitti](../plugins/shipwreck.md)), i corsi e i giunti di un muro ([Murature](../plugins/masonry.md)). Il programma
non dà nomi a quello che trova: dice solo quali linee vanno in quale direzione. Il significato lo danno i plugin, dopo
il controllo sulla tavola.

**Il disegno.** Un layer di [disegni liberi](#disegni-liberi-2d-e-3d) sulla pianta, i disegni di un
[prospetto](processing.md#disegni-sui-prospetti-e-sulle-sezioni) (le sue linee e i contorni delle sue unità, nel suo `(u, v)`) o un file: GeoPackage,
GeoJSON o DXF; un file viene messo nel sistema del chunk come fa *File > Importa > Disegni 3D...* (riproiettato dal
sistema che dichiara, un GeoJSON in longitudine e latitudine letto come WGS 84, rifiutato quando non si può: nessun
sistema con un chunk in uno reale, un sistema reale con un chunk locale). Ogni linea viene semplificata (1 cm in modo predefinito) e divisa nei suoi tratti dritti: un poligono
chiuso conta per i suoi lati, anche quello che lo chiude, una curva per i suoi tratti dritti.

**L'asse.** Due punti, scritti (X1, Y1, X2, Y2) o con *Asse con due clic* sulla vista (la pianta per un disegno della
pianta, il prospetto mostrato per quello di un prospetto), oppure *Dall'orizzontale di un prospetto...*: l'orizzontale
di un prospetto piano riportata sulla pianta. Il disegno di un prospetto si classifica lungo il suo asse u. I due punti
devono essere distinti: un asse senza lunghezza viene rifiutato.

**I gruppi.**

| Gruppo | Che cosa è |
| --- | --- |
| lungo l'asse | linee entro 15 gradi dall'asse; i pezzi di una linea (spezzata, o con una piega lasciata dalla semplificazione) uniti in una |
| di traverso | linee entro 15 gradi dalla perpendicolare; i pezzi di una linea, uno dopo l'altro, entro 10 cm lungo l'asse e dalla stessa parte, uniti - anche i giunti che proseguono uno nell'altro per più corsi (un giunto passante) |
| coppie lungo l'asse / di traverso | due linee parallele a 2-50 cm che si sovrappongono almeno per metà della più corta: prima i due lati di un poligono chiuso (un fasciame o un'ordinata tracciati come poligono, anche a contatto con il successivo; gli altri lati, le teste, ne fanno parte); poi le linee sciolte, ognuna la più vicina all'altra e senza un'altra linea dello stesso gruppo vicina accanto (la successiva almeno 1,5 volte più lontana). I due lati di un elemento: un poligono con la sua **larghezza** |
| altre direzioni | ogni altro tratto dritto |

Le linee a passo regolare (i letti di un muro, ogni 25 cm) non sono coppie: ognuna ha due vicine alla stessa distanza.
Una linea disegnata due volte, o il lato che due poligoni tracciati hanno in comune, conta una volta (più vicine di
2 cm). Le ordinate disegnate come linee sciolte con intervalli larghi quanto le ordinate (12 cm ogni 25 cm) sembrano
linee a passo regolare: tracciale come poligoni, oppure abbassa *Coppie di linee sciolte* a 1 (basta la linea più
vicina) o a 0 (le più vicine per prime).

**Parametri** (*Avanzate*, con *Valori predefiniti*): semplificazione 0,01 m, tratto più corto 0,05 m, lungo l'asse
entro 15 gradi, di traverso entro 15 gradi, unione dei pezzi con al massimo 5 gradi di differenza, 0,02 m di scarto
laterale e 0,10 m di distanza, linee di traverso raggruppate entro 0,10 m lungo l'asse, coppie parallele entro 5 gradi,
distanti da 0,02 a 0,50 m, sovrapposte per 0,5 della più corta; per le linee sciolte, la vicina successiva almeno 1,5
volte più lontana.

**La tavola.** *Classifica* lavora in sottofondo e mostra la tavola nella finestra: ogni elemento nel colore del suo
gruppo con il suo numero, l'asse tratteggiato con una freccia, i conteggi nella legenda. *Salva la tavola...* la
scrive in PNG o SVG.

![La tavola del disegno di uno scafo: le ordinate come coppie di traverso, i comenti lungo l'asse](../img/gui/orient-lines-plate.it.png)

**I layer.** *Scrivi i layer* scrive gli elementi di un disegno della pianta come disegni liberi, un layer per gruppo
(*Classificato - lungo l'asse*, *Classificato - coppie di traverso*, ...; il prefisso si può cambiare), con le quote
del DEM e gli attributi `gruppo`, `elemento`, `angolo` e, per una coppia, `larghezza`. È un passo di *Modifica >
Annulla*. Scrivere di nuovo sostituisce la classificazione precedente in quei layer; i disegni fatti a mano lì restano.
Un elemento tutto fuori dal DEM prende la quota mediana degli altri. Il disegno di un prospetto non si scrive sulla
pianta: i plugin leggono direttamente la sua classificazione.

Dalla riga di comando: `ppg classify-lines progetto.ppg CHUNK (--layer NOME | --file F | --elevation ID) --axis
X1,Y1,X2,Y2 [--param nome=valore ...] [--plate tavola.png] [--json out.json] [--layers]`
([API Python](../api.md#un-disegno-classificato-per-orientamento)).

## Sezioni

1. **Sezione**, poi due clic sull'ortofoto: il modello viene tagliato lungo la traccia.
2. Il disegno compare nel pannello *Sezioni* (SVG, profilo DXF e DXF 3D in `sezioni/`), e la traccia diventa un
   elemento del layer *Sezioni*.

L'SVG è in scala 1:20, o nella scala normalizzata più dettagliata (1:50, 1:100, 1:200...) in cui sta su circa un
foglio A0 (una sezione di 174 m attraverso un tell: 1:200); la linea del profilo è di 0,5 mm e il passo della
griglia del DXF segue l'altezza della sezione (10 cm in un saggio, 1-2 m su un tell).

Il menu del pulsante, *Opzioni delle sezioni*, sceglie se tagliare il modello o la nuvola densa e quali classi
tenere (dal modello, i tratti che stanno su punti di quelle classi). **Pianta a quota** taglia il modello in
orizzontale in un suo layer, con la stessa scelta.

**Piante a quota in serie (DXF)...** (*Strumenti > Nuvola e modello*) taglia il modello a quote regolari in una volta
sola, per torri e muri: la prima quota, l'ultima e il passo fra l'una e l'altra, e una cartella. Ogni quota diventa un
DXF suo (`pianta_102.500.dxf`), con la linea del taglio come polilinee 3D nelle coordinate del chunk: in un CAD i file
stanno uno sopra l'altro. Anche l'ultima quota viene tagliata, quando cade su un passo; non viene mai superata. Alla
fine il programma elenca le quote dove non c'era **niente da tagliare** (sopra o sotto il modello): per quelle non
scrive file. Se nella cartella ci sono già piante di queste quote, chiede prima di sostituirle; quelle delle quote che
non tagliano più niente vengono tolte, perché il disegno di un modello precedente non passi per un risultato. Si
sostituiscono solo le piante di questo chunk, riconosciute da un segno dentro il DXF: se un file con uno di questi nomi
è altro (di un altro chunk, disegnato a mano, illeggibile, o fatto prima di spostare il progetto o rinominare il chunk)
il programma lo nomina e non scrive niente. Le piante di altre quote rimaste nella cartella sono contate alla fine. La serie è
un'esportazione: non disegna niente sull'ortofoto e non cambia il progetto.

??? example "Riga di comando e API"
    `ppg section scavo.ppg x1 y1 x2 y2 --out sezione.svg`; `archaeo.sections.section(chunk, p1, p2)`,
    `sections_along(chunk, baseline, interval, half_width)`, `plan_slice(chunk, elevation)`;
    `ppg plan-slices scavo.ppg cartella --start 100 --end 106 --step 0.5 [--overwrite]`,
    `sections.export_plan_slices(chunk, folder, 100, 106, 0.5)`;
    `pa.publish_section_trace`

## Misure

* **Misura**: distanza e dislivello tra due clic.
* **Misura area e superficie 3D** (*Area e superficie 3D* nel gruppo *Misure*, o *Strumenti > Disegno*: trascina un
  riquadro o fai clic su un
  poligono; oppure *Misura l'area e la superficie* su un poligono selezionato): l'area in pianta e quella della
  superficie dal DEM e dal modello, la pendenza media e le quote; il contorno resta nel layer *Misure*. Dà anche il
  **colore Munsell** dell'ortofoto all'interno: la mediana dei suoi pixel senza il decimo più scuro e quello più
  chiaro (ombre, ciottoli, riflessi), come notazione Munsell e tessera più vicina di una tavola dei suoli (`10YR
  5/4`); vedi [colore Munsell](archaeology.md#colore-munsell).
* Sul DEM la barra di stato mostra la **pendenza** e l'**esposizione** sotto il cursore e, con un DTM conservato
  come versione, l'altezza dal suolo. *Strumenti > DEM e terreno > Pendenza del DEM* ed *Esposizione del DEM* fanno i
  due raster
  (dal bianco al rosso; una ruota di colori dal nord) e li mostrano, con i gradi sotto il cursore. La vista 3D
  colora la nuvola densa per *Altezza dal suolo* una volta classificato il suo terreno.

### Misurare nella vista 3D

Le misure funzionano anche su ciò che mostra la vista 3D - il modello, il modello con texture, la nuvola densa o i
punti di legame - senza ortofoto né DEM. Con la vista 3D davanti, **Misura** e **Misura area e superficie 3D** della
barra di disegno misurano sul modello invece che sull'ortofoto (lo fanno anche quando in 2D non c'è niente su cui
misurare); il pulsante **Misura** nella barra laterale della vista 3D (gruppo *Disegna*) ha *Distanza*, *Area e
superficie*, *Coordinate di un punto* e *Cancella la misura*. I vertici si scelgono come quelli dei
[disegni liberi](#disegni-liberi-2d-e-3d): un clic è un vertice sulla superficie sotto il cursore, trascinare fa ancora
ruotare la vista, Backspace toglie l'ultimo vertice, doppio clic o Invio finisce, Esc annulla la misura in corso.

* **Distanza**: una polilinea con quanti vertici vuoi. Mentre fai clic, la barra di stato e l'angolo della vista
  mostrano la lunghezza 3D fin lì; alla fine la lunghezza 3D (somma dei segmenti dritti), quella in pianta, il
  dislivello fra il primo e l'ultimo vertice e la **lunghezza lungo la superficie** (su un modello, la linea portata
  lungo le linee di vista sul modello a piena risoluzione ogni mezzo lato dei suoi triangoli; su una nuvola,
  drappeggiata ogni 20 pixel come fa *Drappeggia sul modello*). Il risultato va nella barra di stato e nel registro.
* **Area e superficie**: un poligono. L'area in pianta, quella nel piano medio dei vertici, la **superficie del modello
  al suo interno** quando il chunk ha un modello (lo stesso calcolo delle misure di un poligono libero, in sottofondo),
  il perimetro 3D e in pianta, la pendenza del piano medio. Senza modello il messaggio dice che l'area è quella del
  piano medio. Il risultato va in una finestra di messaggio e nel registro, come per l'area in 2D.
* **Coordinate di un punto**: X, Y, Z del punto cliccato nel sistema del chunk (il suo codice EPSG, o *sistema
  locale*).

**Modelli e nuvole grandi.** La vista mostra un modello grande come una copia ridotta (oltre 600.000 facce:
un'anteprima fatta una volta e tenuta accanto al modello; un modello con texture oltre 8 milioni di facce con VTK, 3
milioni con la vista software, senza la texture) e una nuvola grande come un campione dei suoi punti. Le misure non
dipendono da ciò che si vede: un clic si posa sul modello a **piena risoluzione** (un raggio su tutte le facce di
`model.ply`), la lunghezza lungo la superficie e la superficie dentro un poligono si calcolano anch'esse sul modello
intero (il poligono legge solo le facce intorno a sé), e un clic su una nuvola si raffina sul piano della nuvola
**intera** lungo la linea di vista. Su un terreno sintetico di 5, 20 e 50 milioni di facce un punto cade entro 0,2 mm
dalla superficie vera (l'errore dei triangoli stessi), la lunghezza lungo la superficie entro 0,5 mm su 84 m, la
superficie dentro un poligono entro 2 parti per milione; sulla sola anteprima mostrata gli stessi clic sarebbero
spostati di 3-14 cm. Ciò che serve si prepara in sottofondo quando la misura comincia (circa 2 s per 5 milioni di
facce, 9 s per 20 milioni, 24 s per 50 milioni; un indice della nuvola oltre 2 milioni di punti): intanto la vista
continua a ruotare, l'angolo dice *Preparazione del modello per il disegno...* e i clic sono tenuti e posati quando è
pronto, se la vista non si è mossa. Un clic fuori dal modello non dà niente. Numeri e metodo:
[Benchmark](../benchmark.it.md#misurare-su-modelli-e-nuvole-grandi-versione-110).

La misura resta disegnata in magenta finché non inizia la successiva o fino a *Cancella la misura* (o *Cancella
disegni*); non si salva con il progetto. I valori sono in metri nelle coordinate del chunk; un chunk solo allineato -
senza riferimenti, barre di scala né una scala applicata - si misura **in unità del modello**, e ogni risultato lo
dice.

Altre due voci dello stesso menu danno le unità a un chunk così:

* **Il modello è in metri**: una spunta che dichiara in metri le coordinate del chunk (un modello già misurato in
  metri, come lo sono un modello importato o una scansione laser): da lì le misure sono in metri. Segue il chunk
  attivo; quando il chunk è comunque in metri - un sistema di coordinate, marker con coordinate, barre di scala, una
  scala applicata - è spuntata e grigia, e il suggerimento dice perché. *Modifica > Annulla* la toglie.
* **Scala da una distanza nota...**: fai clic su due punti del modello di cui conosci la distanza vera (gli estremi
  di una stadia, due target); la scelta finisce da sola al secondo punto. Una piccola finestra mostra la distanza
  misurata ora e chiede quella vera in metri; con OK il chunk viene scalato della distanza vera divisa per quella
  misurata, **attorno al primo punto** (che resta dov'è). È un movimento del chunk come quello di *Orienta il sistema
  locale*: i disegni, i riferimenti dei marker, le sezioni e la regione di ricostruzione seguono il
  modello; il DEM, l'ortofoto, i prospetti e gli altri raster sono nelle unità di prima e risultano da rifare, con
  *Ricostruisci i prodotti da rifare*. Poi il chunk conta come in metri, il registro dice il fattore, la distanza
  scelta diventa l'ultima misura e *Modifica > Annulla* toglie tutta la scala in un passo. È rifiutata quando il chunk
  ha un sistema di coordinate, marker con coordinate, barre di scala o foto con riferimenti (la scala la danno loro),
  quando è allineato a un altro chunk (scala quello di riferimento) o quando i due punti coincidono.

## Curve di livello e volumi

![La finestra Curve di livello](../img/gui/dialog-contours.png)

**Curve di livello** (*Strumenti > DEM e terreno > Curve di livello...*, anche nella barra laterale) disegna le linee
come un layer da interrogare (quota, curva direttrice), che resta quando passi tra DEM e ortofoto, e le esporta come
DXF, GeoJSON o GeoPackage.

* La finestra mostra l'intervallo di quote del DEM e propone un'equidistanza tonda che dia al massimo circa 50 curve
  (5 cm su un saggio, 50 cm su un tell alto 20 m); chiede prima di un'equidistanza che darebbe più di 300 curve.
* *Levigatura* (gaussiana, in metri) aiuta con i DSM da drone.
* Le linee tengono i loro vertici entro mezzo pixel, e gli anelli chiusi più piccoli di 25 pixel (rumore) restano
  fuori: un tell dà migliaia di linee invece di 158.000, aggiunte alla vista in una volta.

![La finestra Volume scavo / riporto](../img/gui/dialog-volume.png)

**Volume scavo / riporto** (*Strumenti > DEM e terreno > Volume scavo / riporto...*): il riferimento è la superficie
prima del
lavoro - un piano alla quota del piano di campagna originale o il DEM prima dello scavo. *Scavo* è il volume tolto
(ora sotto il riferimento), *riporto* quello aggiunto; con *Quota minima* il deposito sopra il punto più basso. Le
celle parziali lungo il bordo del poligono sono pesate per la parte che coprono. I volumi tra le fasi di uno scavo
sono in [Fasi dello scavo](archaeology.md#fasi-dello-scavo).

??? example "Riga di comando e API"
    `ppg contours`; `archaeo.terrain.contours`, `volume`, `hillshade`, `slope_degrees`; `pa.publish_volume`

## Segment Anything

SAM 2.1 disegna le unità da solo. Si installa a richiesta (*Strumenti > Disegno > Segment Anything (SAM) > Installa /
aggiorna
SAM 2.1...*) nel suo ambiente, con la versione di PyTorch per la scheda grafica: CUDA sulle schede NVIDIA (scelta
dall'installatore su Windows e Linux), la GPU di Apple con MPS sul Mac (circa 3,5 volte più veloce della CPU su un
M4 Pro). La finestra alla fine dell'installazione dice quale si usa.

**SAM** nella barra laterale lavora nel modo scelto dal suo menu:

| Modo | Cosa fai |
| --- | --- |
| **Tocco** | clic su un oggetto: SAM guarda la parte di ortofoto sullo schermo, quindi ingrandisci per i dettagli e allontanati per le unità grandi |
| **Riquadro** | trascina un riquadro attorno a un oggetto |
| **Area** | trascina un riquadro: tutte le unità all'interno |
| **Pietre** | trascina un riquadro su un paramento o un lastricato: ogni pietra ([sotto](#disegno-pietra-per-pietra)) |

La maschera compare tratteggiata con la scheda dell'unità: *Salva*, *Annulla*, o *Correggi* (++shift++ + clic
aggiunge una parte, clic destro ne toglie una, ++enter++ salva, ++esc++ scarta).

* **Tutta l'ortofoto** la scandisce in tasselli sovrapposti da 1024 pixel, a una risoluzione e a una accuratezza
  scelte (normale, alta, massima: più punti e ritagli per tassello): gli oggetti tagliati dai tasselli si
  riuniscono, i doppioni si scartano e le unità non si sovrappongono (le più piccole vengono tolte da quelle più
  grandi). Le unità automatiche vanno nel layer *Unita' da SAM* senza numero di US, pronte per la
  [proposta di US](archaeology.md#proposta-di-us-e-rapporti).
* Il menu sceglie anche il **modello**, da *Molto veloce (tiny)* a *Molto accurato (large)*.
* *Prompt sulle foto* segmenta un oggetto su una foto.
* **Memoria nelle sessioni lunghe.** SAM gira in un processo a parte, che dopo ogni segmentazione restituisce la
  memoria della scheda grafica e viene sostituito da uno nuovo (qualche secondo per ricaricare il modello) dopo 50
  segmentazioni automatiche, oppure quando usa più di 6 GB (sul Mac conta anche la memoria della GPU Apple). Le
  variabili d'ambiente `PPG_SAM_MAX_REQUESTS` e `PPG_SAM_MEMORY_LIMIT_MB` cambiano i due limiti, `0` ne disattiva
  uno: per esempio `PPG_SAM_MEMORY_LIMIT_MB=4000` su un Mac con 16 GB, oppure un limite più alto per il modello
  *large*. Ogni sostituzione viene scritta nel log.

### Disegno pietra per pietra

**Pietre**, sull'ortofoto o sull'ortofoto di un prospetto: trascina un riquadro su un paramento o un lastricato e SAM
2.1 contorna ogni oggetto all'interno. Le pietre restano (diametro equivalente tra la pietra più piccola e la più
grande richieste, forma compatta), la malta e la terra se ne vanno. Formano il layer *Pietre* di quell'immagine,
salvato con il progetto: un riquadro disegnato di nuovo sostituisce le pietre al suo interno, e quelle sbagliate si
tolgono con *Seleziona* e ++delete++.

*Strumenti > Disegno > Segment Anything (SAM) > Esporta il disegno delle pietre* le scrive come DXF (polilinee chiuse
sul layer
`PIETRE`), SVG in scala o GeoJSON, nelle coordinate dell'immagine (metri lungo e su per il muro per un prospetto).

#### Due modi di scansione

* **Tasselli**: tasselli quadrati di 384 pixel sovrapposti di un terzo. Una pietra tagliata dal bordo interno di un
  tassello è lasciata al tassello vicino, che la vede intera; una pietra vista intera da due tasselli la tiene quello
  il cui nucleo ne contiene il centro. Le sovrapposizioni si risolvono poi dalla più piccola: ogni contorno più
  grande perde quello che coprono i più piccoli. SAM vede sempre un solo tassello piccolo, quindi la sua memoria non
  cresce con l'area: è il modo per le aree grandi.
* **Immagine unica**: tutto il riquadro in un'immagine per SAM, o a tasselli di 1024 pixel uniti alle cuciture se
  è più grande, con la *Scansione* (*Alta* e *Massima* guardano anche ritagli di ogni immagine: più pietre piccole,
  molta più memoria).
* **Automatico** (predefinito): immagine unica quando il riquadro sta in 1024 pixel al pixel cercato, tasselli
  altrimenti. Un riquadro piccolo è scandito come prima.

#### I parametri

| Campo | CLI / API | Che cosa fa | Alzalo | Abbassalo | Costo |
| --- | --- | --- | --- | --- | --- |
| *Pietra più piccola (m)* | `--min-size` / `min_size` | le pietre più strette (diametro equivalente) restano fuori; fissa anche il pixel predefinito (un ottavo) | ciottoli e ghiaia affollano il disegno | mancano le pietre piccole | più bassa: pixel predefinito più fine, più tasselli |
| *Pietra più grande (m)* | `--max-size` / `max_size` | i contorni più larghi (un paramento intero, una chiazza di terra) restano fuori | mancano i blocchi grandi | chiazze di terreno passano per pietre | nessuno |
| *Metodo* | `--method` / `method` | `auto`, `tiles` (tasselli), `merge` (immagine unica) | - | - | tasselli: la memoria di un tassello |
| *Scansione (immagine unica)* | `--thoroughness` / `thoroughness` | `normale`, `alta`, `massima`: i ritagli di SAM su ogni immagine; solo immagine unica | mancano pietre piccole in un riquadro piccolo | la memoria finisce su un raster grande | alta e massima: più volte memoria e tempo |
| *Togli le piante*, *Soglia del verde* | `--max-green` / `max_green` | i contorni con eccesso di verde medio (`2g - r - b` sui colori normalizzati) sopra la soglia vengono tolti; spento in partenza | si perdono pietre verdastre | restano ciuffi e cespugli | una lettura in più del raster |
| *Solo le pietre col centro nel poligono selezionato* | `--area` / `area` | tiene le pietre col centro nell'area; i tasselli lontani non vengono letti | - | - | meno: solo i tasselli vicini all'area |
| *Pixel (m/px)* | `--resolution` / `resolution` | il pixel che SAM vede; vuoto: un ottavo della pietra più piccola, mai più fine del raster | il lavoro è troppo lento; le pietre sono grandi | mancano le pietre piccole | più fine: circa quattro volte i tasselli per metà pixel |
| *Tassello (pixel)* | `--tile` / `tile` | il lato di un tassello; vuoto: 384 (tasselli, di più quando la pietra più grande lo chiede) o 1024 (immagine unica) | le pietre piccole sono tante e il lavoro è lento | mancano le pietre piccole | più grande: meno tasselli, ognuno più lento, più memoria |
| *Punti per lato (densità)* | `--points-per-side` / `points_per_side` | SAM prova una griglia di tanti punti per lato su ogni tassello; vuoto: 48 (tasselli) | mancano pietre piccole fra le altre | il lavoro è troppo lento | il tempo cresce col quadrato |
| *Soglia di qualità (IoU)* | `--iou` / `iou_threshold` | quanto buona SAM deve giudicare una maschera; vuoto: 0,7 (tasselli) | contorni dubbi (ombre, giunti) | mancano pietre vere | nessuno |
| *Soglia di stabilità* | `--stability` / `stability_threshold` | quanto poco una maschera può cambiare con la sua soglia; vuoto: 0,85 (tasselli) | contorni sfocati | mancano pietre vere | nessuno |
| *Compattezza minima* | `--min-solidity` / `min_solidity` | area sul suo inviluppo convesso: gruppi di pietre e malta sono meno compatti | gruppi di pietre passano per una | pietre irregolari vengono tolte | nessuno |

I tasselli si sovrappongono di un terzo di tassello, o della pietra più grande quando è più larga. Il tassello
cresce da solo fino al doppio della pietra più grande (con margine per una pietra allungata) quando supera 384
pixel - 602 pixel a 5 mm/px per pietre fino a 1,2 m - così una pietra col centro nel nucleo di un tassello sta
intera in quel tassello e nessuna pietra grande si perde su una cucitura. Un *Tassello* dato più piccolo viene
alzato allo stesso modo, e il log lo dice.

Un tassello non supera mai 1024 pixel: SAM lavora su immagini di 1024 pixel (una più grande viene rimpicciolita
e le pietre piccole perdono il dettaglio) e la sua memoria cresce col quadrato del tassello. Quando la pietra più
grande chiederebbe di più - pietre di 1,2 m a 2 mm/px, per esempio - *Automatico* prende il metodo a immagine
unica, che unisce le parti di una pietra attraverso le cuciture; con *Tasselli* il tassello resta di 1024 pixel,
e il log avverte che le pietre più grandi di circa 409 pixel (0,82 m a 2 mm/px) possono perdersi vicino alle
cuciture: scegli un pixel più grosso o il metodo a immagine unica.

#### Valori di partenza

| Caso | Pixel | Metodo | Più piccola / più grande (m) | Tassello | Punti | Verde |
| --- | --- | --- | --- | --- | --- | --- |
| Ortofoto da drone di crolli, 1-1,5 cm/px | quello del raster (vuoto) | Tasselli | 0,08 / 1,0 | 384 | 48 | 0,03 |
| Ortofoto di dettaglio ravvicinata, 3-5 mm/px | 0,003-0,005 | Tasselli | 0,08 / 1,0 | 384 | 48 | 0,03 dove ci sono piante |
| Prospetto di un muro, 5 mm/px | 0,005 | Tasselli | 0,1 / 1,2 | vuoto (602) | 48 | spento |
| Lastricato | 0,005 | Automatico | 0,05 / 0,8 | vuoto | vuoto | spento |

Le stesse strutture su ortofoto di dettaglio a 3 mm/px hanno dato da circa 2,4 a 2,75 volte le pietre dell'ortofoto da drone a
1,09 cm/px ([Le pietre di un sito](../workflows/stones.md)). Su un prospetto enorme *Alta* a 1,25 cm/px ha riempito la
memoria della GPU Apple: usa *Tasselli*, o *Normale*.

#### Dall'interfaccia

Scegli **Pietre** dal menu di **SAM** nella barra laterale, mostra l'ortofoto (o un prospetto) e trascina un
riquadro. Per tenere solo un'area - il contorno di una struttura, il paramento di un muro - selezionane prima il
poligono con *Seleziona* (un'unità, un poligono disegnato): la finestra offre allora *Solo le pietre col centro nel
poligono selezionato*, e vengono sostituite solo le pietre di prima col centro lì dentro. La finestra ricorda i
valori usati l'ultima volta; un campo vuoto sotto *Avanzate* è automatico.

![La finestra dello strumento delle pietre](../img/gui/dialog-stones.png)

#### Da riga di comando

`ppg stones` prende un progetto (l'ortofoto, o `--elevation NOME`) o un GeoTIFF fuori da un progetto:

```bash
# ortofoto da drone di crolli, 1,09 cm/px: le aree disegnate in un GeoPackage, piante tolte
ppg stones ortofoto.tif --out pietre.dxf --method tiles --min-size 0.08 --max-size 1.0 \
    --area aree.gpkg --area-layer aree --max-green 0.03

# ortofoto di dettaglio ravvicinata ricampionata a 3 mm/px
ppg stones dettaglio.tif --out pietre_dettaglio.geojson --method tiles --resolution 0.003 \
    --min-size 0.08 --max-size 1.0 --max-green 0.03

# prospetto di un muro a 5 mm/px
ppg stones muro.ppg --elevation "Paramento nord" --out pietre_paramento.dxf --method tiles --resolution 0.005 \
    --min-size 0.1 --max-size 1.2
```

`--area` legge un GeoJSON o un GeoPackage (`--area-layer`: la sua tabella; predefinita la prima) nelle coordinate
del raster; più poligoni contano come un'area sola. `--bounds xmin,ymin,xmax,ymax` limita ancora la ricerca a un
riquadro. L'API è `archaeo.stones.find_stones(raster, segmenter, ..., method=, tile=, points_per_side=,
iou_threshold=, stability_threshold=, area=, max_green=)` ([API](../api.md)).

Che cosa controllare a mano dopo: le pietre in ombra profonda (SAM contorna l'ombra, o salta la pietra), i ciottoli
sulla ghiaia presi per pietre, e i contorni uniti attraverso un giunto stretto.

??? example "Riga di comando e API"
    `ppg stones`; `archaeo.stones.find_stones`, `stones_by_tiles`, `excess_green`, `read_area`;
    `ai.sam.segment_orthomosaic(chunk, segmenter, points=, labels=, box=, bounds=)`,
    `auto_units(chunk, segmenter, bounds=, resolution=, thoroughness=)`, `read_orthomosaic`,
    `segment_photo_and_classify(...)`
