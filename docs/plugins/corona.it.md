# CORONA

Il plugin *CORONA* fa ortofoto e DEM storici dalle fotografie stereo declassificate CORONA (KH-4, KH-4A e KH-4B,
1962-1972), sito per sito. Mostra il terreno com'era prima delle arature, delle costruzioni, delle dighe e degli scavi
clandestini moderni. Il lavoro lo fa [NASA Ames Stereo Pipeline](https://github.com/NeoGeographyToolkit/StereoPipeline)
(ASP), un programma open source a parte che il plugin scarica una volta.

Il DEM storico è allineato a uno moderno e la sua accuratezza è misurata su di esso. Ogni prodotto porta la cifra
misurata per lui, mai una migliore.

Questa pagina descrive la versione 0.1.0 del plugin, che richiede pyarchinit-photogrammetry 2.2.0 o successivo (il
registro dei livelli). Il README e il codice sorgente sono nel
[repository dei plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/corona).

## In breve

1. Scarica da [USGS Earth Explorer](https://earthexplorer.usgs.gov) (*Declassified Data > Declass 1*) una scansione
   avanti e una indietro dello stesso passaggio, come file NITF.
2. Apri un progetto con un chunk in un sistema proiettato (un fuso UTM). Basta un chunk vuoto.
3. Apri il pannello *CORONA* (*Plugin > CORONA: ortofoto e DEM storici*). Installa Ames Stereo Pipeline se il
   pannello lo propone.
4. Aggiungi le due scansioni. Il plugin trova la coppia.
5. Indica il riquadro del sito: il centro in longitudine e latitudine e i lati (8 km di base), oppure disegnalo sulla
   mappa.
6. Tieni Copernicus GLO-30 come riferimento, o scegli il DEM del chunk o un file.
7. Fai clic su *Elabora*. Circa 50 minuti per un riquadro di 8 km; i prodotti si aprono nella vista ed entrano nel
   registro dei livelli.

## I passi del pannello { #steps }

Ogni passo del pannello mostra il suo stato: un punto finché è da fare, un segno di spunta quando è fatto, un punto
esclamativo per un problema.

### 1. Ames Stereo Pipeline { #asp }

ASP ha licenza Apache-2.0 e non è mai incluso nel plugin. *Scarica e installa* prende la versione ufficiale per il
computer (macOS arm64 e x86_64, Linux x86_64 e aarch64, circa 370-700 MB) e ne controlla lo SHA-256. ASP non
funziona in un percorso con spazi o simboli. Quando la cartella del plugin ne ha nel percorso (come su macOS, sotto
*Application Support*), ASP va in `~/.ppg-corona/asp` e il plugin lo dice.

Per usare una copia propria, imposta la variabile d'ambiente `PPG_ASP` sulla sua cartella, o metti `parallel_stereo`
nel PATH. La riga di stato indica la versione; il suo suggerimento indica la cartella.

ASP non esiste per Windows. Su Windows, usa il programma sotto WSL o su Linux.

### 2. Scansioni e coppia { #scans }

Earth Explorer fornisce ogni fotogramma come file NITF col nome della sua entità, per esempio `DS1117-9999DF501` (inventato):
missione 1117, passaggio 9999, camera avanti (`DF`; `DA` è la camera indietro), fotogramma 501. La missione dà il
sistema: KH-4 (missioni 9031-9062), KH-4A (1001-1052) o KH-4B (1101-1117).

Gli angoli del fotogramma vengono, in quest'ordine, dall'intestazione NITF (IGEOLO), dai GCP di un GeoTIFF, o dal
file dei metadati di Earth Explorer salvato accanto alla scansione con lo stesso nome e `.txt`. Quel file dà anche la
data delle fotografie. Senza, indica la data nel pannello (passo 5). Una scansione tagliata in pezzi (`_a`, `_b`
...) è rifiutata: il modello della camera vuole il fotogramma intero.

Il plugin accoppia un fotogramma avanti col fotogramma indietro dello stesso passaggio che lo sovrappone di più al
suolo. L'elenco mostra la sovrapposizione. Una coppia richiede una sovrapposizione di almeno metà del fotogramma più piccolo.

### 3. Riquadro del sito { #area }

Il plugin elabora un riquadro di pochi km attorno al sito, non tutta la striscia: un fotogramma CORONA copre circa
17 x 230 km e il modello della camera tiene bene solo localmente. Indica il centro in longitudine e latitudine e i due
lati in km (da 1 a 30 km), oppure fai clic su *Disegna sulla mappa* su un chunk in un sistema proiettato.

I prodotti sono fatti nel sistema del chunk quando è proiettato in metri, altrimenti nel fuso UTM del sito. Un
sistema verticale del chunk è lasciato da parte: le quote sono sempre EGM2008. Il
riquadro è allineato a una griglia di 10 m. Il pannello avvisa quando il riquadro esce dalla parte comune dei
fotogrammi, quando è entro 2 km dai loro bordi, o quando è più grande di 12 km.

### 4. DEM di riferimento { #reference }

Il riferimento allinea il DEM storico e lo misura.

* **Copernicus GLO-30**: il DEM a 30 m dell'Agenzia spaziale europea, scaricato tessera per tessera dal suo archivio
  pubblico su AWS e tenuto nella cache del plugin. Le sue quote sono sul geoide EGM2008.
* **Il DEM del chunk**, quando ne ha uno.
* **Un file**: un GeoTIFF in qualunque sistema di riferimento, con quote in metri o piedi su EGM2008, EGM96 o
  sull'ellissoide.

Il plugin porta il riferimento a quote ellissoidiche per l'elaborazione e i prodotti di nuovo su EGM2008.

### 5. Elaborazione { #process }

L'elaborazione gira in background, con la sua barra di avanzamento, e si può fermare. Un'elaborazione fermata
o fallita resta nell'elenco dei prodotti come non finita: selezionala e fai clic su *Riprendi* per andare avanti dal
passo che aveva raggiunto (`ppg plugin corona run PROGETTO.ppg --resume RUN`).

1. Le scansioni sono copiate, quella indietro girata di 180 gradi, e ridotte a 1/16 per i primi passi.
2. Le camere panoramiche (il modello *optical bar* di ASP) sono costruite dagli angoli. I valori di base sono quelli
   CORONA: focale 609,6 mm, passo di scansione 7 micron.
3. Compensazione della coppia a 1/16, poi un DEM di tutta la striscia allineato al riferimento.
4. La focale e il moto del film sono ricavati, con le quote tenute al riferimento.
5. Il riquadro a piena risoluzione, in due passaggi: a 4 m con un margine di 2 km, poi le camere allineate su di
   esso, e il passaggio finale a 2 m.
6. La correzione della deformazione del film (sotto), la verifica sulle metà e i prodotti.

L'opzione *Correggi la deformazione del film* aggiunge camere CSM linescan e `jitter_solve` di ASP con punti di
controllo ricavati dal DEM di riferimento. È attiva di base; con la sua verifica richiede circa 35 minuti in più su un
riquadro di 8 km. I DEM e l'ortofoto corretti sono consegnati solo se migliorano le metà del riquadro tenute fuori dal
controllo ([Accuratezza](#accuracy)); altrimenti si consegna il modello panoramico ed entrambe le cifre vanno nella
nota. Sulla coppia di prova non le ha migliorate, ed è stato consegnato il modello panoramico. Senza l'opzione
(`--no-distortion`) un riquadro di 8 km richiede circa 15 minuti.

Ogni strumento scrive un log nella cartella `logs` dell'elaborazione, che comincia col suo comando. I file di lavoro
occupano circa 11 GB per un riquadro di 8 km.

### 6. Prodotti { #products }

I prodotti vanno in `<cartella del chunk>/corona/<run>/products/`, con quote in metri sul geoide EGM2008:

| File | Che cos'è |
|---|---|
| `corona_ortho.tif` | l'ortofoto, 2 m |
| `corona_dem5.tif` | il DEM, 5 m |
| `corona_dem10.tif` | il DEM, 10 m |
| `corona_diff.tif` | CORONA meno il riferimento, con una legenda divergente da -10 a +10 m |
| `README.txt` | la nota, le cifre e i crediti |

Ogni prodotto entra nel registro dei livelli (`corona:<run>_<tipo>`) con la sua legenda, la sua data e la sua nota.
L'elaborazione è una voce dell'albero del progetto, con i suoi prodotti. *Rimuovi i file di lavoro* libera lo spazio
una volta fatti i prodotti; i prodotti e i log restano.

## Accuratezza { #accuracy }

Per ogni elaborazione si misurano due cifre, sul terreno stabile (pendenza sotto i 5 gradi):

* l'**NMAD nel riquadro**: la dispersione della differenza dal riferimento, dopo l'allineamento sul riquadro stesso;
* la **verifica sulle metà**, per il modello consegnato: il riferimento di una metà del riquadro è tolto, il riquadro
  è allineato (e la deformazione del film corretta) con l'altra metà, e il DEM è misurato sulla metà tolta. Si fa in
  quattro modi (da ovest a est, da est a ovest, da sud a nord, da nord a sud); si danno il peggiore NMAD e il
  peggiore scarto medio.

La verifica rifà senza la metà misurata l'allineamento del riquadro, i punti di controllo e `jitter_solve`. Non rifà
l'orientamento dell'intera striscia a 1/16 (allineamento, focale e moto del film), che ha usato il riferimento di
tutta la striscia, con entrambe le metà. Su terreno davvero mai visto le cifre possono essere un po' peggiori.

Sulla coppia di prova (KH-4B, un riquadro di 8,5 x 9 km su terreno dolcemente ondulato):

| | Scarto medio | NMAD |
|---|---|---|
| prima dell'allineamento | circa 50 m | circa 11 m |
| modello panoramico (consegnato), nel riquadro | 0,2 m | 2,6 m |
| modello panoramico, sulle metà tenute fuori | fino a 5,3 m | 3,1-3,5 m |
| deformazione del film corretta, sulle metà tenute fuori | fino a 4,7 m | 2,9-5,7 m |
| deformazione del film corretta, nel riquadro su cui è adattata | 0,1 m | 2,2 m |
| lontano dal riquadro (oltre pochi km) | | 15 m e più |

Le cifre valgono solo vicino al riquadro. Le differenze da un DEM moderno comprendono gli errori del riferimento
(Copernicus GLO-30 è un modello di superficie, con edifici e alberi) e i cambiamenti reali dagli anni Sessanta: sono
ciò che un archeologo legge per rilievi spianati e fossati colmati, ma vanno lette tenendo conto di questi errori. Su
terreno accidentato, in ombra profonda o con pochi dettagli, aspettati cifre peggiori.

La camera panoramica CORONA non ha una calibrazione pubblica. Il modello optical bar di ASP è nato per il KH-9 ed è
documentato anche per il KH-4B; qui il moto del film e la focale sono ricavati dalle fotografie. Per il KH-4B il
metodo è sperimentale. KH-4 e KH-4A hanno la stessa ottica e una risoluzione al suolo più grossolana (circa 7,6 m e
2,7 m contro 1,8 m), e così i loro DEM.

## Dalla riga di comando { #cli }

```
ppg plugin corona status
ppg plugin corona install
ppg plugin corona scans CARTELLA
ppg plugin corona run PROGETTO.ppg --forward AVANTI.ntf --aft INDIETRO.ntf --centre LON LAT --size 8
ppg plugin corona run PROGETTO.ppg --forward AVANTI.ntf --aft INDIETRO.ntf --box XMIN YMIN XMAX YMAX --crs EPSG:32633
ppg plugin corona list PROGETTO.ppg
ppg plugin corona clean PROGETTO.ppg RUN
ppg plugin corona remove PROGETTO.ppg RUN
```

`run` accetta anche `--reference DEM.tif --datum egm2008|egm96|ellipsoid`, `--no-distortion`, `--date AAAA-MM-GG`,
`--work CARTELLA` (i file di lavoro su un altro disco), `--chunk ETICHETTA` e `--resume RUN`. Stampa i prodotti e le
cifre in JSON.

## Crediti { #credits }

* Ames Stereo Pipeline: Beyer, R. A., Alexandrov, O., e McMichael, S. (2018). The Ames Stereo Pipeline: NASA's open
  source software for deriving and processing terrain data. *Earth and Space Science*, 5, 537-548,
  doi:10.1029/2018EA000409. Apache-2.0.
* Copernicus DEM GLO-30: produced using Copernicus WorldDEM-30 (c) DLR e.V. 2010-2014 and (c) Airbus Defence and Space
  GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
* Immagini CORONA: per gentile concessione dello U.S. Geological Survey.
