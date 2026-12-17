# Le pietre di un sito

Lo strumento delle pietre contorna ogni pietra che SAM 2.1 trova su un'ortofoto o sul prospetto di un muro
([Disegno pietra per pietra](../gui/drawing.md#disegno-pietra-per-pietra)). Questa pagina segue due casi reali: le
strutture crollate di un sito rilevato da drone, e il paramento di una torre. Per ciascuno dà la riga di comando e le
impostazioni della finestra usate.

## Che cosa ottieni

* il contorno di ogni pietra come poligono, nel layer *Pietre* dell'ortofoto o del prospetto;
* il disegno come DXF (layer `PIETRE`), SVG in scala o GeoJSON, per QGIS o un programma CAD;
* su un muro, le pietre misurate dal plugin *Murature*: misure, filari, quota di malta.

## Che cosa serve

* SAM 2.1, installato dal programma (*Strumenti > Disegno > Segment Anything (SAM) > Installa / aggiorna SAM 2.1...*).
* Un'ortofoto in metri: un'ortofoto da drone, un'ortofoto ravvicinata di un dettaglio, o il prospetto di un muro
  ([Prospetti](../gui/processing.md#prospetti)).
* Le aree da disegnare, come poligoni: unità o poligoni disegnati nel programma, oppure un GeoJSON o un GeoPackage
  per la riga di comando, nelle coordinate dell'ortofoto.

## Esempio 1: strutture crollate da un rilievo da drone (Wadi Yunus, Oman)

Un pendio con strutture in pietra crollate in cumuli e spargimenti, rilevato da drone: un'ortofoto generale a
1,09 cm/px.

### 1. Le aree

L'archeologo ha disegnato sull'ortofoto le aree delle strutture: 17 aree di pietre, e le aree di scorie, che restano
solo aree (le scorie non si disegnano pietra per pietra).

![Le aree, le pietre (giallo) e le aree di scorie (rosso) in QGIS](../img/workflows/stones-wadi-yunus-areas.jpg)

### 2. Le pietre sull'ortofoto generale

Tasselli di 384 pixel al pixel dell'ortofoto, 48 punti per lato, qualità 0,7, stabilità 0,85, pietre fra 8 cm e
1 m, compattezza 0,75, e solo le pietre col centro in un'area.

Da riga di comando, con le aree in un GeoPackage:

```bash
ppg stones ortofoto.tif --out pietre.geojson --method tiles --min-size 0.08 --max-size 1.0 \
    --tile 384 --points-per-side 48 --iou 0.7 --stability 0.85 --min-solidity 0.75 \
    --area aree.gpkg --area-layer aree --max-green 0.03
```

Un lancio per area (un GeoJSON con un poligono ciascuno) dà un disegno per struttura.

Dall'interfaccia: seleziona il poligono dell'area, scegli **Pietre** dal menu di **SAM**, trascina un riquadro
intorno. Nella finestra: *Pietra più piccola* 0,08, *Pietra più grande* 1,0, *Metodo* Tasselli, *Togli le piante*
spuntato con *Soglia del verde* 0,03, *Solo le pietre col centro nel poligono selezionato* spuntato; sotto
*Avanzate* tutti i campi vuoti (il pixel dell'ortofoto, tasselli di 384, 48 punti, 0,7 e 0,85), *Compattezza
minima* 0,75.

### 3. Le piante

Su un pendio arido SAM contorna anche cespugli e ciuffi d'erba. Il filtro del verde (eccesso di verde medio sopra
0,03) ha tolto 71 contorni di piante e nessuna pietra.

### 4. Due strutture in dettaglio

Due aree sono state fotografate di nuovo da vicino e le loro ortofoto ricampionate a 3 mm/px. Le strutture 22-24
(area 2) hanno dato 2.864 pietre contro 1.043 sull'ortofoto generale a 1,09 cm/px; la struttura 16 (area 8) 1.756
contro 726: da circa 2,4 a 2,75 volte. Le pietre piccole dei cumuli compaiono solo col pixel più fine.

```bash
ppg stones dettaglio.tif --out pietre_dettaglio.geojson --method tiles --resolution 0.003 \
    --min-size 0.08 --max-size 1.0 --max-green 0.03
```

Nella finestra: gli stessi valori, con *Pixel (m/px)* 0,003 sotto *Avanzate*.

![La struttura 16 a 3 mm/px: l'ortofoto (a sinistra) e le pietre (a destra)](../img/workflows/stones-wadi-yunus-structure.jpg)

![Le strutture 22-24 a 3 mm/px: l'ortofoto (a sinistra) e le pietre (a destra)](../img/workflows/stones-wadi-yunus-three-structures.jpg)

### 5. Il risultato

18.577 pietre in 17 aree, comprese le due strutture di dettaglio, come GeoJSON per QGIS e come DXF.

Da controllare a mano: le pietre in ombra profonda (SAM segue l'ombra o salta la pietra) e i ciottoli sulla ghiaia
presi per pietre. Togli quelle sbagliate con *Seleziona* e ++delete++; disegna a mano quelle che mancano.

## Esempio 2: il paramento di una torre (Khutm, Oman)

Una torre ovale a scarpa, rovinata in cima e crollata al piede, rilevata da drone. Il paramento è stato srotolato in
un prospetto cilindrico ([Prospetti](../gui/processing.md#prospetti)); le pietre si disegnano su quel prospetto, in
metri lungo il muro e in altezza.

### 1. Le impostazioni

Il prospetto è stato letto a 5 mm/px, con pietre fra 10 cm e 1,2 m, col metodo a immagine unica e *Scansione*
*Normale*: su un prospetto più grande di 1024 pixel quel metodo scandisce tasselli di 1024 pixel e unisce le pietre
tagliate dalle loro cuciture (32 tasselli qui). 1.095 pietre in circa quattro minuti.

Da riga di comando:

```bash
ppg stones torre.ppg --elevation "Paramento esterno" --out pietre_paramento.dxf --method merge \
    --thoroughness normale --resolution 0.005 --min-size 0.1 --max-size 1.2
```

Dall'interfaccia: mostra il prospetto, scegli **Pietre** dal menu di **SAM**, trascina un riquadro sul paramento.
Nella finestra: *Pietra più piccola* 0,1, *Pietra più grande* 1,2, *Metodo* Immagine unica, *Scansione* Normale,
*Togli le piante* non spuntato; sotto *Avanzate* *Pixel (m/px)* 0,005.

![Le pietre sul prospetto della torre (giallo), l'area del muro per la malta (azzurro) e i filari (rosso), dal plugin Murature](../img/workflows/stones-khutm-elevation.jpg)

### 2. La memoria

Il primo tentativo, con *Scansione* *Alta* a 1,25 cm/px su tutto il prospetto, ha riempito la memoria della GPU
Apple: lo swap è salito a 10,6 GB, poi SAM si è fermato con *MPS out of memory*. *Alta* scandisce anche ritagli di
ogni immagine. Su un prospetto grande usa *Normale*, oppure il metodo *Tasselli*, la cui memoria è quella di un
tassello di 384 pixel (i tasselli sono arrivati dopo questo rilievo).

### 3. Che cosa manca

Il pietrame minuto al piede della torre non viene trovato. La quota di malta misurata da *Murature* dipende quindi
dall'area del muro disegnata: dal 24 % al 42 % su questo paramento. Disegna l'area del paramento dove le pietre sono
state trovate, o ripassa il pietrame a mano.

## Attenzione

* **Il pixel decide**: dimezzare il pixel trova più pietre piccole e chiede circa quattro volte i tasselli.
* **Piante**: spunta *Togli le piante* sulle ortofoto da drone con cespugli; lascialo spento sui muri con pietre
  verdi o licheni.
* **Pietre grandi con pixel fini**: il tassello cresce da solo fino al doppio della pietra più grande; un tassello
  più grande è più lento e usa più memoria di uno di 384 pixel.
* **Memoria**: su un raster grande preferisci *Tasselli*; *Alta* e *Massima* sono per i riquadri piccoli.
