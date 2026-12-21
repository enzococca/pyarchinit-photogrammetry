# Un muro in elevato, dalle foto ai disegni

Un muro fotografato faccia per faccia diventa un prospetto del programma; il plugin *Murature* ne misura la forma e
le pietre e propone i rapporti delle sue USM; il plugin *Conservazione* mappa il suo stato sullo stesso prospetto;
*PhotoCAD* può vettorializzarlo; i risultati vanno in PyArchInit, in DXF e in IFC.

**Video** - *Un muro: prospetti, pietre, conservazione* (1:04) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-03-wall.jpg" src="https://ppg-video.pyarchinit.com/cross-03-wall.mp4" width="100%"></video>

## Che cosa ottieni

* un'ortofoto e un rilievo del paramento, in metri del muro (`u` lungo il muro, `v` verso l'alto);
* strapiombo, spanciamento e sezioni orizzontali della faccia; le pietre, i filari e la quota di malta;
* le USM della faccia con i loro rapporti, controllati da te e scritti in PyArchInit;
* una campagna di conservazione: aree di degrado, lesioni con la loro apertura, interventi, le classi EN 16096;
* tavole in scala (SVG, PDF), disegni DXF, tabelle, un progetto QGIS, un IFC del muro con gli elementi della
  conservazione.

## Che cosa serve

* I plugin **Murature** e **Conservazione**; **PhotoCAD** solo se vuoi la sua vettorializzazione, che è un servizio
  esterno a pagamento ([Installare un plugin](../plugins/guides.md#install)).
* Un chunk con un **modello in metri** - un sistema di riferimento proiettato, o un sistema locale con una scala - e
  un'ortofoto o un DEM su cui tracciare la faccia in pianta
  ([Che cosa serve a ogni passo](../plugins/masonry.md#che-cosa-serve-a-ogni-passo)).
* SAM 2.1, installato dal programma (*Strumenti > Disegno > Segment Anything (SAM) > Installa / aggiorna SAM 2.1...*),
  per lo strumento delle pietre e per le proposte SAM di Conservazione.
* PyArchInit collegato (*PyArchInit > Connetti...*) con il sito del progetto scelto, per scrivere unità e rapporti.

## I passi

### 1. Il modello del muro

Fotografa il paramento per tutta la sua lunghezza, da una distanza che dia il dettaglio delle pietre più piccole.
*Flusso di lavoro > Allinea foto...*, *Costruisci nuvola densa...*, *Costruisci modello...*, *Costruisci ortofoto...*
([Elaborazione](../gui/processing.md)). Barre di scala o punti di controllo danno i metri
([Barre di scala](../gui/photos-markers.md#barre-di-scala)).

### 2. Una faccia del muro

Nel pannello *Murature*: **Nuovo muro...** (un nome e un tipo), poi **Faccia su un piano...**, due punti tracciati in
pianta; per una torre tonda, un pozzo o un'abside **Faccia su un cilindro...**; per una torre poligonale **Torre
poligonale...**; per un muro che gira gli angoli **Faccia lungo un muro tracciato...**
([Facce](../plugins/masonry.md#facce)). Ogni faccia è un prospetto del programma. Un prospetto fatto prima con il
pulsante *Prospetto* del programma - su un piano, su un cilindro o lungo un muro tracciato - può diventare una faccia
così com'è (**Prospetto esistente**).

!!! note "Un muro che gira gli angoli"
    Il programma svolge in un solo prospetto un muro che piega attorno ai suoi angoli (*Flusso di lavoro > Prospetti e
    sviluppi > Muro tracciato in pianta...*, [Un muro tracciato in
    pianta](../gui/processing.md#un-muro-tracciato-in-pianta)).
    Murature 0.2.0 e Conservazione 0.3.0 prendono quel prospetto come faccia, con il programma 2.0.0: Murature lo
    misura tratto per tratto (un piano, uno strapiombo e uno spanciamento per ogni tratto, l'angolo a ogni spigolo) e
    scrive un muro IFC per tratto; Conservazione lo mappa come ogni faccia e fissa i suoi elementi al muro di ogni
    tratto.

### 3. Forma e pietre

* **Forma**: strapiombo e spanciamento, con lo spanciamento sopra il prospetto; poi **Sezioni...**, e **Confronta
  rilievi...** quando un altro chunk, già allineato, contiene un rilievo successivo dello stesso muro
  ([Forma](../plugins/masonry.md#forma)).
* **Trova le pietre...** avvia sulla faccia lo strumento delle pietre del programma (SAM 2.1); correggi a mano le
  pietre dove ha sbagliato, poi **Misura le pietre**: dimensioni, filari, quota di malta e il tipo che le misure
  suggeriscono ([Pietre e filari](../plugins/masonry.md#pietre-e-filari)).

### 4. Le USM, disegnate o vettorializzate

Disegna le USM sulla faccia con *Disegna US* del programma mentre il prospetto è mostrato
([Unità stratigrafiche](../gui/drawing.md#unita-stratigrafiche)).

Oppure lasciale disegnare a **PhotoCAD**: *Plugin > PhotoCAD...* apre il suo pannello; con il prospetto mostrato nella
vista 2D, **Prospetto mostrato...**, l'area e la conferma con i crediti che servono ([Il pannello](../plugins/photocad.md#il-pannello)).
Il disegno torna al suo posto sul prospetto come layer `PhotoCAD: <nome>`. Seleziona i contorni chiusi delle unità e
**Converti in US / USM...** con il tipo USM: diventano unità nei disegni del prospetto mostrato, gli stessi disegni che
legge Murature ([Converti in US / USM](../plugins/photocad.md#converti-in-us-usm)). Le pietre che PhotoCAD
poligonizza vanno in un layer a parte (`PhotoCAD: <nome> (pietre)`) e, con PhotoCAD 0.2.0, anche fra le pietre del
prospetto (layer «Pietre»), dove **Misura le pietre** di Murature le legge insieme a quelle dello strumento e a quelle
disegnate a mano. Un nuovo risultato della conversione sostituisce solo le sue pietre; una pietra PhotoCAD che ne
copre per più di metà una già presente si salta
([Pietre di un prospetto per Murature](../plugins/photocad.md#pietre-di-un-prospetto-per-murature)).

### 5. I rapporti in PyArchInit

**Proponi rapporti...** legge la geometria delle USM sulla faccia e propone *si appoggia a*, *taglia*, *copre*,
*riempie*, ognuno con la sua evidenza; spunta solo quelli che hai verificato. **Salva in PyArchInit** crea le schede
US che mancano, scrive i rapporti nei due versi e registra i disegni della faccia come media
([USM e rapporti](../plugins/masonry.md#usm-e-rapporti)).

### 6. Lo stato del paramento

Nel pannello *Conservazione* scegli lo stesso prospetto - quando è una faccia di un muro di Murature porta il nome
del muro - e **Nuova campagna...** ([Prospetto e campagna](../plugins/conservation.md#1-prospetto-e-campagna)). Poi:

* **Mappatura**: un termine del glossario, poi **Area**, **Linea** o **Punto** sul prospetto
  ([Mappatura](../plugins/conservation.md#2-mappatura));
* **Proposte...**: lesioni e mancanze dal rilievo, classi di colore e aree di SAM dall'ortofoto, da accettare
  (**Accetta**) o scartare (**Scarta**) ([Proposte](../plugins/conservation.md#3-proposte-i-rilevatori));
* **Intervento (area)**, **Intervento (linea)** o **Da restaurare** ([Interventi](../plugins/conservation.md#4-interventi)),
  poi **Classi CC e UC...**.

Un elemento si collega alle USM disegnate sulla faccia che coprono almeno un decimo della sua area.

### 7. Le uscite

| Dove | Pulsante | Che cosa scrive |
|---|---|---|
| Murature | **Tavola...**, **Esporta tutto...** | la tavola in SVG e PDF; `_muratura.dxf` con i layer PIETRE, CORSI, USM, SEZIONI, BORDO, QUOTE; tabelle; i disegni della faccia |
| Murature | **IFC del muro...** | un `IfcWall` (uno per tratto su un muro tracciato) con le USM come sue parti e i rapporti accettati |
| Conservazione | **Tavola...**, **Tabelle...**, **Disegni...** | la tavola con la legenda; Excel e CSV; un DXF con un layer per famiglia e i GeoPackage |
| Conservazione | **Salva in PyArchInit** | tavola e DXF come media collegati alle schede US; `stato_di_conservazione` dalla classe CC |
| Conservazione | **IFC 4.3...** | gli elementi come surface feature sul muro di Murature, con lo stesso GlobalId del file di Murature |
| PhotoCAD | **Esporta...** | il disegno in DXF, GeoPackage o SVG |

Vedi [Uscite](../plugins/masonry.md#uscite), [Esiti di Conservazione](../plugins/conservation.md#6-esiti),
[IFC 4.3](../plugins/conservation.md#ifc-43) e [Esportare e rimuovere](../plugins/photocad.md#esportare-e-rimuovere).

## Alla fine

* nel progetto: il muro con le sue facce, le pietre, le USM e i loro rapporti, una campagna per ogni rilievo del
  paramento;
* in PyArchInit: le schede US delle USM con i loro rapporti, i disegni della faccia e della campagna come media;
* sul disco: tavole, DXF, tabelle, GeoPackage, l'IFC del muro e dei suoi elementi.

## Attenzione, e quanto ci vuole

* **Risoluzione**: una faccia il cui prospetto è più grossolano di un quarto della pietra più piccola viene rifiutata
  per le pietre, con i numeri.
* **PhotoCAD** manda l'immagine a photocad.ai, un credito per tessera di al massimo 2400 pixel: un paramento lungo ne
  prende più d'una. Manda la parte visibile o un'area disegnata, e non mandare ciò che non si può condividere.
* **Le proposte sono proposte**: niente va in PyArchInit e niente entra in una campagna senza la tua spunta o il tuo
  *Accetta*.
* **Spessore nell'IFC**: un muro rilevato da un lato solo vuole il suo spessore per *IFC del muro...*.
* **Un rilievo successivo** del paramento vuole un secondo chunk già allineato con il primo; poi **Confronta...** in
  Conservazione e **Confronta rilievi...** in Murature li mettono a confronto
  ([Conservazione](../plugins/conservation.md#confrontare-due-campagne)).
