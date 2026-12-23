# Mappa delle anomalie

Il plugin *Mappa delle anomalie* mette insieme ciò che gli altri plugin di prospezione hanno trovato e mostra dove i
risultati concordano. Prende i crop mark di Sentinel-2, la magnetometria, la resistività, il GPR e il rilievo
relativo del DEM, e li porta su una griglia. Per ogni cella e per ogni bersaglio (un **muro** o un **fossato**
sepolto) conta le fonti che vi vedono qualcosa di insolito, tra quelle che coprono la cella. Dove almeno due fonti
indipendenti concordano, le celle diventano un'**anomalia**: un poligono con la sua concordanza, le sue fonti e,
quando ci sono carotaggi, il loro verdetto.

**Video** - *Una mappa delle anomalie da più fonti* (0:34) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-anomalies.jpg" src="https://ppg-video.pyarchinit.com/pl-anomalies.mp4" width="100%"></video>

Una fonte da sola sbaglia spesso. Una strada moderna appare come crop mark, un chiodo di ferro come dipolo
magnetico, il confine di un campo come un gradino. Due fonti che vedono la stessa cosa nello stesso punto, con una
fisica diversa, si ingannano molto meno. La mappa non sostituisce la lettura di ogni fonte. Indica dove conviene
leggerle insieme, e dice come è andata dove sono stati fatti i carotaggi.

Questa pagina descrive la versione 0.1.2 del plugin, che richiede pyarchinit-photogrammetry 2.2.0 o successiva (il
registro dei livelli). Il README e il codice sono nel
[repository dei plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/anomalies).

## In breve

1. Un chunk in un sistema di riferimento sulla Terra: un fuso UTM o una griglia nazionale, non un sistema locale.
2. I livelli di evidenza nel registro dei livelli. Per averli:
   * fai una mappa dei crop mark con [Sentinel-2](sentinel2.md);
   * georeferenzia una griglia con [Geofisica](geophysics.md);
   * calcola il rilievo relativo con [Terreno](terrain.md).

   Ogni plugin pubblica da sé i suoi livelli nel registro.
3. Facoltativi: i carotaggi di [Geoarcheologia](geoarchaeology.md), con le unità segnate come archeologiche, e una
   maschera, come la deposizione di [Paesaggio](landscape.md).
4. Apri il pannello *Anomalie* (*Plugin > Mappa delle anomalie*). I livelli di evidenza sono elencati, tutti
   spuntati. Scegli i bersagli, le soglie, l'area e le maschere.
5. Premi *Calcola la mappa delle anomalie*. Le anomalie riempiono la tabella e sono disegnate sulla vista, nel
   livello *Anomalie concordanti*.
6. Leggi la verifica con i carotaggi, esporta il GeoPackage o apri la concordanza dal registro.

## Che cosa legge { #inputs }

Il plugin non apre mai di sua iniziativa i file di un altro plugin. Legge il **registro dei livelli** del chunk (vedi
[Plugin](../plugins.md)), dove ogni plugin dichiara i suoi raster e il loro significato. Il `role` di un record dice
che cosa la mappa può farne:

| Ruolo | Chi lo pubblica | Che cosa ne fa la mappa |
|---|---|---|
| `evidence` | Sentinel-2 (mappe dei crop mark), Geofisica (griglie georeferenziate, un record per fetta GPR), Terreno (rilievo relativo) | una fonte della mappa: il blocco `evidence` dice che cosa misura, come leggerla, i segni sopra un muro e sopra un fossato, il gruppo, l'affidabilità e l'incertezza di posizione |
| `mask` | Paesaggio (`dz`, la deposizione di una simulazione) | le celle dove il valore supera 0,5 m restano fuori: ciò che vi sta sotto è troppo profondo per una prospezione di superficie |
| `validation` | Geoarcheologia (i carotaggi) | i punti con cui si verificano le anomalie |
| `derived` | la mappa stessa (la sua concordanza) | non viene mai riletta come evidenza: la mappa non si alimenta di sé |

Sono proposte anche le **anomalie termiche** e gli **indici multispettrali** del programma, non spuntati. Non hanno
un blocco di evidenza, quindi il plugin ne dà loro uno: valori grezzi, segno 0 per entrambi i bersagli (conta
qualsiasi scarto), un gruppo per il termico e uno per gli indici multispettrali.

Un livello in un **sistema locale** (metri del rilievo, una griglia geofisica non ancora georeferenziata) non può
andare sulla griglia del chunk. Resta fuori, e le note della mappa lo dicono.

## Il metodo { #method }

### Un punteggio per fonte

Ogni fonte diventa un **punteggio**, sulla sua griglia, prima di qualsiasi combinazione.

* Una mappa dei crop mark di Sentinel-2 è già un punteggio e si prende com'è.
* A ogni altro livello si toglie prima il **fondo**: la variazione lenta del campo, la geologia, la pendenza. È una
  gaussiana di qualche metro (5 m per la geofisica, 10 m per gli altri valori grezzi; nessuna per il rilievo
  relativo, che è già relativo). Un livello può chiedere una mediana, che toglie anche un gradino netto come il
  confine di un campo.
* Ciò che resta si divide per la sua dispersione. La dispersione è misurata in modo robusto, come 1,4826 volte la
  mediana degli scarti assoluti, così poche anomalie forti non si nascondono da sole. Questo **z-score** si legge
  "di quante deviazioni tipiche si scosta da ciò che ha intorno". È la stessa convenzione di Sentinel-2.
* Si scartano due celle lungo ogni bordo e intorno a ogni vuoto: lì il fondo non è affidabile.

### Vedere un bersaglio

Un **segno** per bersaglio dice da che parte deve andare la fonte sopra un muro e sopra un fossato:

| Grandezza | Muro | Fossato |
|---|---|---|
| crop mark (z di NDVI, NDRE, NDMI) | -1 (coltura più debole) | +1 (coltura più verde) |
| magnetometria | 0 (dipolo o pietra negativa) | +1 (riempimento magnetizzato) |
| resistività | +1 | -1 |
| ampiezza GPR | +1 | 0 |
| conducibilità EM | -1 | +1 |
| rilievo relativo | +1 (argine, crollo) | -1 |

Segno 0 vuol dire che vale qualsiasi direzione (il valore assoluto). Una fonte **vede** un bersaglio dove il suo
punteggio, col segno, raggiunge la soglia, **z >= 2** in partenza.

* Una cella isolata sopra la soglia è un picco, non un oggetto, e viene ignorata.
* Ciò che una fonte vede si allarga della sua **tolleranza**: la sua incertezza di posizione, e almeno mezza cella.
  Sono 5 m per Sentinel-2, circa mezzo metro per una griglia geofisica georeferenziata, un quarto di metro per il
  rilievo di un DEM da 0,25 m. Un pixel da 10 m portato su una griglia più fine non guadagna dettaglio, e la sua
  tolleranza resta grande.

### Un voto per gruppo

I livelli di uno stesso **gruppo** contano come una fonte sola, il massimo di essi. Un gruppo è, per esempio,
l'insieme degli indici di un periodo di Sentinel-2, o delle fette di un rilievo GPR. Senza questa regola, tre
indici della stessa data metterebbero in minoranza un rilievo magnetometrico.

### Concordanza

Su una griglia comune, nel sistema del chunk, con la cella più fine delle fonti (al massimo 4000 celle sul lato
lungo), ogni cella e ogni bersaglio ricevono due numeri:

* **n**, quanti gruppi vi vedono il bersaglio;
* **C**, la **concordanza**: la quota dei gruppi che lo vedono, su quelli che coprono la cella, pesata col peso e
  l'affidabilità di ogni gruppo. C = 1 vuol dire che ogni fonte che poteva vedere qualcosa lo vede.

Una cella è anomala quando **n >= 2** e **C >= 0,5**. Entrambi si possono cambiare. La regola su n conta soprattutto
dove una sola fonte copre la cella: lì C vale 1 con un voto solo.

Le celle anomale che si toccano diventano un poligono. Il poligono è appena smussato, e quelli sotto i **4 m²**
vengono scartati.

## Passo per passo nel programma { #program }

### Il pannello

*Plugin > Mappa delle anomalie* apre il pannello *Anomalie*, un dock a destra. Dall'alto in basso:

1. **Livelli di evidenza.** I livelli di evidenza del registro, tutti spuntati; i raster termici e multispettrali
   del programma non spuntati. Passandoci sopra si leggono l'id, la grandezza e il gruppo.
2. **Regolazioni per livello.** Una riga per livello, per cambiarne:
   * la *Soglia z* ("comune": quella sotto);
   * il *Peso* (1 in partenza);
   * la *Tolleranza (m)* ("del livello": quella data dal plugin che lo pubblica);
   * il *Segno muro* e il *Segno fossato*.

   I valori restano con la mappa.
3. **Bersagli e soglie.**
   * *Muri*, *Fossati*.
   * *z minimo per fonte* (2,0), *Concordanza minima C* (0,5), *Fonti concordi almeno* (2), *Area minima (m²)* (4).
   * *Cella (m)*: automatica, quella della fonte più fine.
   * *Area*: l'unione dei livelli scelti, l'estensione del DEM o dell'ortofoto, oppure un poligono disegnato in
     pianta.
   * *Carotaggi*: il livello di validazione.
   * *Profondità dei carotaggi (m)*: "dal registro" in partenza, vedi [La verifica con i carotaggi](#boreholes).
4. **Maschere.** I livelli maschera, tutti spuntati.
5. **Calcola la mappa delle anomalie.** La mappa si calcola in secondo piano, con la barra di avanzamento. Quando ha
   finito entra nel progetto e i suoi poligoni sono disegnati sulla vista.
6. **Mappe.** Le mappe fatte, l'ultima in fondo:
   * una tabella delle anomalie della mappa scelta: id, bersaglio, area, C massima, fonti, carotaggi vicini,
     verifica;
   * sotto, la tabella di confusione, quella per fonte, le note e una tabella dei carotaggi;
   * *Mostra sulla vista*, *Esporta GeoPackage...* ed *Elimina*;
   * *Pubblica sul sito web*: vedi [Sul sito web](#site).

Se un livello è cambiato dopo la mappa (ripubblicato su un altro file), il pannello lo dice: rifai la mappa.

### Sulla vista e nell'albero del progetto

I poligoni vanno nel livello **Anomalie concordanti** della vista in pianta: rossi per i muri, blu per i fossati.
Un clic su uno ne mostra gli attributi. Sotto il chunk, l'*Area di lavoro* ha un nodo *Mappa delle anomalie* con una
voce per mappa:

* il doppio clic la mostra;
* il menu contestuale la mostra, la esporta o la elimina.

La concordanza vera e propria è nel registro come livello `derived`, uno per bersaglio. L'elenco dei livelli del
programma la mostra sull'ortofoto con la sua scala di colori.

## La verifica con i carotaggi { #boreholes }

I carotaggi vengono dal livello di validazione di Geoarcheologia, un punto per carotaggio. Un carotaggio è
**positivo** quando incontra un'unità segnata come archeologica entro la profondità dei carotaggi, **negativo**
quando la sua stratigrafia copre quella profondità senza incontrarne, e **ignoto** altrimenti.

* Con "dal registro", la profondità è quella usata da Geoarcheologia (2 m in partenza) e il suo esito si prende
  com'è.
* Con un'altra profondità:
  * un'unità entro quella profondità rende il carotaggio positivo;
  * il carotaggio è negativo solo se non guardi più a fondo di Geoarcheologia ed essa lo diceva negativo;
  * tutto il resto è ignoto. Un'unità incontrata più in basso non prova che la stratigrafia non abbia lacune sopra.

Un carotaggio è **previsto** positivo quando sta dentro un'anomalia, o entro 2 m più la tolleranza dell'anomalia.
Il pannello dà:

* la **tabella di confusione**: veri e falsi positivi, falsi e veri negativi, precisione e richiamo, e quanti
  carotaggi hanno contato. Gli ignoti, e i carotaggi fuori dalla mappa, restano fuori e sono nominati nelle note;
* la stessa tabella per **ogni fonte da sola**. Mostra quali fonti meritano il loro peso;
* per ogni anomalia, i carotaggi vicini e la verifica: *confermata*, *smentita* o *non verificata*;
* per ogni carotaggio, l'esito, la distanza dall'anomalia più vicina, C e n nel suo punto, e i gruppi che lì vedono
  qualcosa.

!!! warning "Pochi e non a caso"
    Con meno di dieci carotaggi la tabella dice poco, e il pannello lo avverte. I carotaggi di solito si fanno sulle
    anomalie, non a caso, quindi il campione è distorto e la precisione sembra migliore di quella che è.

Le coordinate dei carotaggi vengono portate nel sistema del chunk. Possono essere in qualsiasi sistema indicato dal
livello di validazione (longitudine e latitudine se non ne indica nessuno). Un livello di validazione in un sistema
locale non viene verificato, e le note lo dicono.

## Sul sito web { #site }

!!! danger "Le anomalie mostrano siti non scavati: pubblicarle può favorire scavi clandestini."
    Niente della mappa delle anomalie va sul sito web del rilievo se non lo scegli tu: né i poligoni né la
    concordanza. Spuntare *Pubblica sul sito web* mostra questo avviso, e la mappa viene pubblicata solo se
    confermi. Togliere la spunta la ritira.

## Dalla riga di comando { #cli }

Gli stessi passi con `ppg plugin anomalies COSA PROGETTO ...`. I comandi lavorano sul chunk attivo (`--chunk
ETICHETTA` per un altro) e salvano il progetto quando lo cambiano.

```bash
ppg plugin anomalies layers scavo.ppg
ppg plugin anomalies run scavo.ppg
ppg plugin anomalies run scavo.ppg --layers sentinel2:cropmarks_NDVI_2023_summer_50m_chunk,geophysics:mag1 --n 2
ppg plugin anomalies run scavo.ppg --targets ditch --z 2.5 --area products --masks none --depth 3
ppg plugin anomalies list scavo.ppg
ppg plugin anomalies export scavo.ppg run-1 anomalie.gpkg
ppg plugin anomalies site scavo.ppg run-1 on --yes
ppg plugin anomalies remove scavo.ppg run-1
```

| Comando | Opzioni |
|---|---|
| `layers PROGETTO` | i livelli di evidenza, maschera e validazione del registro, con i loro gruppi |
| `run PROGETTO` | `--layers` id (tutti i livelli di evidenza pubblicati); `--z` (2,0), `--c` (0,5), `--n` (2), `--cell` m, `--min-area` m² (4), `--targets wall,ditch`; `--area union`, `products`, `drawing:<id>` o `x0,y0,x1,y1`; `--masks` id o `none` (tutte); `--validation` id, `auto` o `none`; `--depth` m (quella del livello di validazione). Stampa la mappa in JSON |
| `list PROGETTO` | le mappe, le loro anomalie e se sono sul sito web |
| `export PROGETTO MAPPA PERCORSO` | le anomalie di una mappa in un GeoPackage |
| `site PROGETTO MAPPA on\|off` | `on` stampa l'avviso e pubblica solo con `--yes` |
| `remove PROGETTO MAPPA` | elimina una mappa, i suoi file e i suoi livelli nel registro |

## File scritti { #files }

Tutto va nella cartella del chunk, in `<progetto>.ppg.files/chunk_<n>/anomalies/run-<n>/`:

* `concordance.tif`: C, banda 1 muri, banda 2 fossati (float32, vuota dove nessuna fonte copre);
* `count.tif`: n, i gruppi concordi, per bersaglio (uint8);
* `support.tif`: i gruppi che coprono ogni cella (uint8);
* `sources.tif`: quali gruppi concordano, un bit per gruppo, per bersaglio (uint16). Il significato di ogni bit è
  nel record della mappa;
* `anomalies.gpkg`: i poligoni, tabella `anomalies`. I campi sono `id`, `target`, `area_m2`, `c_max`, `c_mean`,
  `n_sources`, `sources`, `boreholes`, `check`, `tolerance_m` e `z_<gruppo>` (l'evidenza media di ogni gruppo nel
  poligono);
* `boreholes.json`: la verifica con i carotaggi, completa.

Il record della mappa (soglie, regolazioni per livello, ingressi col loro stato, gruppi, note e verifica) resta nel
progetto.

## Limiti { #limits }

* **Vale quanto le sue fonti.** Una fonte mal posizionata, o col segno sbagliato, aggiunge rumore; una fonte che non
  vede un oggetto toglie un voto. Guarda la tabella per fonte, e la tabella dei segni sopra.
* **Fonti correlate.** Due livelli ricavati dalla stessa misura non sono indipendenti. Mettili in un gruppo,
  altrimenti la mappa dà ragione a se stessa.
* **Fonti grossolane.** Un crop mark da 10 m con 5 m di tolleranza fa una fascia larga. Dove incontra una fonte fine
  e rumorosa, possono comparire piccole macchie accanto a un oggetto vero. L'area minima e la soglia per livello le
  tengono basse.
* **Una prospezione di superficie.** Ciò che sta sotto depositi profondi viene mascherato o perso, e i carotaggi si
  giudicano solo entro la profondità scelta.
* **Dimensione della griglia.** Al massimo 4000 celle sul lato lungo: su un'area grande la cella cresce, e con lei
  ciò che una cella media.
