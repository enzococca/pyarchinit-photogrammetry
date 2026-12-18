# Benchmark

pyarchinit-photogrammetry (ppg nelle tabelle), Agisoft Metashape Pro e ODM (il motore di WebODM) sulle
stesse foto di un tell, sullo stesso computer, con le stesse risoluzioni: il tempo di ogni passo e la
qualità dei risultati.

## Come

* **Computer**: Apple M4 Pro (8 core ad alte prestazioni e 4 ad alta efficienza), 24 GB, macOS 27.
  **pyarchinit-photogrammetry usa la GPU (tramite wgpu, qui su Metal) oltre alla CPU, come Metashape
  (Metal); ODM usa solo la CPU**, in Docker (una macchina virtuale Linux con 11 core e 16 GB; 8 GB nella
  sua prima prova).
* **Versioni**: pyarchinit-photogrammetry 2.3.5, provato a dicembre 2026. La versione 1.1, di ottobre
  2026, usava solo la CPU: resta nelle tabelle come colonna precedente, per mostrare i progressi. Le prove
  di Metashape sono quelle di ottobre 2026, con la versione 2.1.3. ODM 3.6.2 è stato provato a ottobre e
  di nuovo a dicembre. Due cambiamenti fatti dopo la 2.3.5 (*dalla 2.4.0*) sono stati misurati a dicembre
  2026 e hanno sezioni proprie: il terreno coperto su Tell Sultan e i punti di controllo su Tell Tuqan. Le
  tabelle dei tempi restano quelle della 2.3.5.
* **Dati**: Tell Sultan (Siria), drone DJI con fotocamera FC8482 (4032 × 2268 pixel):
  le 57 foto del [tutorial](tutorials/tell.md) (circa 110 m dal suolo, 3,6 cm per pixel) e l'intero
  rilievo di 425 foto (voli verticali a circa 40, 65 e 110 m, e foto oblique).
* **Impostazioni**: punti cercati sulle foto a metà dimensione (Metashape precisione *Media*, ppg
  *Alta*, ODM `--feature-quality high`), mappe di profondità a un quarto (Metashape *Media*, ppg
  *Media*, ODM `--pc-quality medium`), filtro moderato, DEM dalla nuvola densa, ortofoto sul DEM,
  fusione a mosaico; DEM e ortofoto di ODM alle risoluzioni scelte da Metashape. Georeferenziazione con
  il GPS del drone: su Tell Sultan non ci sono punti di controllo.
* **Qualità**: i prodotti di ogni programma vengono portati su quelli di Metashape - uno spostamento
  trovato con la correlazione di fase delle ombreggiature, poi affinato insieme a offset, inclinazione e
  scala delle quote con l'adattamento ai minimi quadrati delle superfici: ogni programma colloca in modo
  un po' diverso un rilievo noto solo dal GPS del drone - e confrontati: NMAD e 95° percentile delle
  differenze di quota, terreno coperto, nitidezza delle ortofoto dove le coprono tutti. L'errore di
  riproiezione è la RMS su tutte le osservazioni dei punti di legame, in pixel delle foto.

Gli script sono nel repository (`benchmark/`): puoi rifarlo sui tuoi dati e sul tuo computer.

!!! note "GPU e CPU"
    Su questo Mac pyarchinit-photogrammetry e Metashape eseguono i passi più pesanti - l'abbinamento delle
    foto e le mappe di profondità - sulla GPU, oltre che sulla CPU; ODM fa tutto sulla CPU, in una macchina
    virtuale. I tempi confrontano i programmi come girano su questo computer, non gli algoritmi sullo
    stesso hardware. Le prime parti di pyarchinit-photogrammetry sulla GPU sono arrivate con la versione
    1.2: vedi *Con la GPU* più sotto.

## 57 foto (il tutorial)

Tempi in secondi:

| Passo | ppg 2.3.5 (GPU + CPU) | ppg 1.1 (CPU) | Metashape Pro 2.1.3 (GPU + CPU) | ODM 3.6.2 (CPU) |
|---|---:|---:|---:|---:|
| Allineamento | 36 | 190 | 18 | 119 |
| Mappe di profondità e nuvola densa | 44 | 158 | 79 | 170 |
| Mesh | 48 | 32 | 32 | 51 ¹ |
| Texture | 7 ² | 8 ² | 19 | 54 |
| DEM | 5 | 8 | 4 | 3 |
| Ortofoto | 21 | 20 | 26 | 7 |
| **Totale** | **161** | **416** | **179** | **418** ³ |

Risultati:

| | ppg 2.3.5 | ppg 1.1 | Metashape | ODM ⁴ |
|---|---:|---:|---:|---:|
| Foto allineate | 57 / 57 | 57 / 57 | 57 / 57 | 57 / 57 |
| Punti di legame | 243.000 | 316.000 | 65.000 | 55.000 |
| Errore di riproiezione (RMS) | 0,88 px | 0,97 px | 1,05 px | - |
| Nuvola densa | 3,7 M punti | 3,1 M | 4,2 M | 6,1 M |
| DEM | 17 cm | 19 cm | 15 cm | 15 cm |
| DEM rispetto a quello di Metashape: NMAD / 95° percentile | 12,8 / 48 cm | 14,4 / 52 cm | - | 14,2 / 75 cm, poi 21,4 / 116 cm |
| Terreno coperto dal DEM ⁵ | 94 % | 95 % | 100 % | 93 % |
| Ortofoto | 3,6 cm | 3,6 cm | 3,8 cm | 3,8 cm |
| Nitidezza dell'ortofoto ⁶ | 60,1 | 58,3 | 51,7 | 32,4 |
| Terreno coperto dall'ortofoto ⁷ | 73 % | 64 % | 93 % | 83 % |

¹ la mesh 2,5D ha esaurito la memoria una volta ed è stata rifatta con meno processi.
² senza la correzione del colore delle foto, come Metashape senza la sua calibrazione dei colori.
³ prima prova, a ottobre, con la georeferenziazione e il rapporto; la seconda prova, a dicembre con le
stesse impostazioni, ha richiesto 443 s.
⁴ due prove con le stesse impostazioni: le differenze di quota sono date per entrambe, prima e seconda; il
terreno coperto e la nitidezza sono quelli della seconda prova.
⁵ celle della griglia comune con una quota, DEM di Metashape = 100 %.
⁶ varianza del laplaciano dell'immagine in grigi a 2 cm, mediana dei tasselli coperti da tutti.
⁷ quota dei tasselli dell'impronta comune; ODM riempie fino ai bordi del volo.

Le quote di terreno coperto e la nitidezza si misurano sul terreno comune ai prodotti confrontati, quindi
anche i valori di Metashape cambiano un po' da un confronto all'altro. Le colonne di Metashape e di ODM
vengono dal confronto con ppg 2.3.5. In quello con ppg 1.1 l'ortofoto di Metashape aveva una nitidezza di
52,8 e copriva il 79 % del terreno, e la prima prova di ODM aveva il 99 % del terreno nel DEM, una
nitidezza di 35,0 e il 90 % del terreno nell'ortofoto. Allo stesso modo la nitidezza di Metashape era 347
sulle 425 foto e 780 su Tell Tuqan quando è stato confrontato con ppg 1.1.

![Ombreggiature dei tre DEM, 57 foto: Metashape, ppg 2.3.5, seconda prova di ODM](img/benchmark/sultan57-hillshades.png)

Note:

* L'intera catena richiede 161 s con ppg e 179 s con Metashape. Metashape è più veloce nell'allineamento
  (18 s contro 36 s) e nella mesh, ppg nelle mappe di profondità con la nuvola densa, nella texture e
  nell'ortofoto.
* ppg ha costruito la mesh dall'intera nuvola densa, 3,7 M punti. Il primo tentativo della superficie di
  Poisson è fallito e il programma lo ha ripetuto: i 48 s li comprendono entrambi. Lo stesso è successo
  sulle 425 foto e su Tell Tuqan.
* Con la 2.3.5 Metashape copre più terreno: il 93 % contro il 73 % nell'ortofoto, il 100 % contro il 94 % nel
  DEM. Dalla 2.4.0 ppg ne copre altrettanto (*Dalla 2.4.0: il terreno di due foto*, qui sotto).
* La seconda prova di ODM ha dato un DEM peggiore della prima con le stesse impostazioni: 21,4 cm (NMAD) e
  1,16 m (95° percentile) contro 14,2 cm e 75 cm. Il suo risultato cambia da una prova all'altra, quindi
  una prova sola non basta per giudicarlo.
* ppg calcola le mappe di profondità di un rilievo aereo con il PatchMatch del suo nucleo nativo:
  niente gradini a forma di curve di livello e bande, che lo stereo a coppie disegnava su questo tell.
* L'ortofoto di ODM è la più morbida: è proiettata su una mesh 2,5D semplificata a 400.000 facce; il suo
  DSM riempie i vuoti con toppe a lati dritti (visibili a nord).
* La linea che attraversa il nord-ovest dell'ombreggiatura di ppg è il bordo del terreno visto da tre o
  più foto; oltre, il terreno lo vedono due foto. La nuvola densa di ppg tiene i punti visti da almeno tre
  foto. Nella versione 1.1 la superficie oltre la linea stava circa 20 cm più in alto; non è stato
  misurato di nuovo. Le ombreggiature mostrano anche una zona ruvida a ovest del tell nel DEM di ppg, e
  una a nord del tell in quello di Metashape. Dalla 2.4.0 il terreno oltre la linea entra nella nuvola di
  un rilievo aereo (qui sotto).
* Un blocco volato a una sola quota e collocato con il solo GPS del drone non fissa la scala delle sue
  quote. Questo è stato misurato con la versione 1.1: rispetto al DEM di Metashape dell'intero rilievo
  (425 foto, tre quote di volo), le quote dei rilievi a 57 foto di *entrambi* i programmi erano stirate di
  circa il 3 % (una scala delle quote di 0,97 le riportava, con una cupola residua di 23 cm NMAD per
  Metashape e 34 cm per ppg). Il confronto qui sopra, fra i prodotti delle stesse 57 foto, non la vede.
* L'ortofoto di ppg è la più nitida: per ogni punto prende la foto che lo vede alla risoluzione più
  alta.

### Dalla 2.4.0: il terreno di due foto

Due cambiamenti per un rilievo aereo, uno la maggior parte delle cui foto guarda in basso (la mediana degli
assi delle camere entro 30 gradi dalla verticale). Il terreno che vedono solo due foto entra nella nuvola
densa: nella fusione su GPU, mappe di coppia aggiungono i loro punti dove la nuvola di tre foto lascia il
terreno vuoto, e in nessun altro punto. L'ortofoto dipinge il terreno che le foto vedono fino a 75 gradi
dalla verticale, invece di 70. Un'orbita intorno a una struttura, le foto da terra e il close range tengono
le mappe di profondità e i 70 gradi della 2.3.5. Sulle 57 foto, confrontate con Metashape come sopra:

| | ppg 2.3.5 | ppg dalla 2.4.0 | Metashape |
|---|---:|---:|---:|
| Terreno coperto dal DEM ⁵ | 94 % | 100 % | 100 % |
| Terreno coperto dall'ortofoto ⁷ | 73 % | 94,0 % | 92,8 % |
| DEM rispetto a quello di Metashape: NMAD / 95° percentile | 12,8 / 48 cm | 12,4 / 51 cm | - |
| Nitidezza dell'ortofoto ⁶ | 60,1 | 60,3 | 51,7 |

* Il DEM copre tanto terreno quanto quello di Metashape, l'ortofoto un po' di più. Il terreno nuovo lo
  vedono due foto soltanto: le sue quote sono meno sicure, e il 95° percentile delle differenze cresce di
  3 cm; la NMAD non cambia.
* Sette foto oblique dal bordo sud del volo vedono i campi a nord del tell a 70-75 gradi dalla verticale:
  quel terreno aveva quote nel DEM ma restava trasparente nell'ortofoto al limite di 70 gradi, dove
  Metashape lo dipinge.
* I tempi non sono stati misurati di nuovo su un computer scarico: le tabelle qui sopra sono quelle della
  2.3.5.

## 425 foto (l'intero rilievo)

Tempi in secondi:

| Passo | ppg 2.3.5 (GPU + CPU) | ppg 1.1 (CPU) | Metashape Pro 2.1.3 (GPU + CPU) | ODM 3.6.2 (CPU) |
|---|---:|---:|---:|---:|
| Allineamento | 362 | 1.775 | 205 | 903 |
| Mappe di profondità e nuvola densa | 327 | 1.111 | 872 | ⁸ |
| Mesh | 56 | 216 | 278 | |
| Texture | 30 | 122 | 131 | |
| DEM | 55 | 71 | 16 | |
| Ortofoto | 111 | 112 | 146 | |
| **Totale** | **941** (16 min) | **3.407** (57 min) | **1.648** (27 min) | non completato ⁸ |

⁸ ODM si è fermato per mancanza di memoria in entrambe le prove, mentre univa le mappe di profondità
delle 425 foto: a ottobre con 8 GB, anche a tasselli; a dicembre con 16 GB, dopo 45 minuti e al 71 % della
fusione. Non ha lasciato una nuvola densa. Il tempo dell'allineamento è quello di ottobre. ODM non è stato
provato su un computer con più memoria.

Risultati:

| | ppg 2.3.5 | ppg 1.1 | Metashape |
|---|---:|---:|---:|
| Foto allineate | 425 / 425 | 425 / 425 | 425 / 425 |
| Coppie di foto abbinate | 6.056 | 6.060 | - |
| Punti di legame | 1.468.000 | 1.985.000 | 556.000 |
| Errore di riproiezione (RMS) | 1,04 px | 1,22 px | 1,34 px |
| Nuvola densa | 28,1 M punti | 22,2 M | 15,5 M |
| Mesh | 1,87 M facce | 1,48 M | 1,24 M |
| DEM | 6,2 cm | 7,1 cm | 8,2 cm |
| DEM rispetto a quello di Metashape: NMAD / 95° percentile | 9,3 / 38 cm | 12,0 / 39 cm | - |
| Terreno coperto dal DEM ⁵ | 95 % | 98 % | 100 % |
| Ortofoto | 2,0 cm | 2,0 cm | 2,0 cm |
| Nitidezza dell'ortofoto ⁶ | 616 | 636 | 343 |

![Ombreggiature dei DEM, 425 foto: Metashape e ppg 2.3.5](img/benchmark/sultan425-hillshades.png)

Note:

* ppg richiede 16 minuti, Metashape 27. Metashape resta più veloce nell'allineamento (205 s contro 362 s) e
  nel DEM (16 s contro 55 s); dopo l'allineamento a ppg servono 579 s, a Metashape 1.443 s.
* I tempi della mesh non corrispondono alla stessa quantità di lavoro: ppg ha prima ridotto la sua nuvola
  densa da 28,1 a 5,2 M punti, per restare nella memoria del computer, e ha costruito la mesh da quelli. I
  suoi 56 s comprendono un primo tentativo di Poisson fallito e ripetuto.
* La nuvola densa di ppg tiene i punti visti da almeno tre foto: ai margini dei voli è rada e lì il DEM
  è interpolato (più liscio di quello di Metashape), mentre è molto più densa dove si sovrappongono
  decine di foto (i voli bassi sopra il centro). Il suo DEM copre un po' meno terreno di quello di
  Metashape, e di quello della versione 1.1. Dalla 2.4.0 ne copre il 99 % (qui sotto).
* Collocato ogni rilievo sull'altro, i due DEM concordano entro 9,3 cm (NMAD). Resta una differenza
  ampia: un anello intorno al centro del tell fino a circa 10 cm più basso di Metashape, i bordi più
  alti. Con la versione 1.1 l'anello era 15-25 cm più basso, e la causa trovata era una differenza di
  autocalibrazione: ppg affinava due coefficienti radiali con il punto principale fisso, Metashape tre
  radiali, due tangenziali e il punto principale. La versione 2.3.5 affina anche il punto principale e due
  coefficienti tangenziali, e sempre due radiali. Le mappe di profondità non c'entravano: calcolate
  dall'allineamento di Metashape, quelle della versione 1.1 concordavano con i punti di legame di
  Metashape entro 2 cm per foto. Collocati con il solo GPS del drone, nessuno dei due rilievi si può dire
  giusto. Il benchmark su Tell Tuqan, qui sotto, con i punti di controllo a terra, misura l'accuratezza
  assoluta dei due programmi.

### Dalla 2.4.0

Gli stessi due cambiamenti sulle 425 foto (75 gradi nell'ortofoto), confrontate con Metashape come sopra:

| | ppg 2.3.5 | ppg dalla 2.4.0 | Metashape |
|---|---:|---:|---:|
| Terreno coperto dal DEM ⁵ | 95 % | 99 % | 100 % |
| Terreno coperto dall'ortofoto ⁷ | 52 % | 76 % | 49 % |
| DEM rispetto a quello di Metashape: NMAD / 95° percentile | 9,3 / 38 cm | 9,6 / 38 cm | - |

I due confronti sono stati fatti su impronte comuni leggermente diverse, per questo la quota dell'ortofoto
di Metashape è il 49,0 % nel primo e il 49,4 % nel secondo. I tempi non sono stati misurati di nuovo.

## 997 foto con punti di controllo a terra (Tell Tuqan)

Tell Tuqan (Siria), il volo dei target: 997 foto di 8064 × 4536 pixel (48 Mpx, DJI FC8482) e 11 target
codificati misurati a terra - 7 punti di controllo, 4 di verifica, accuratezza 2 cm in orizzontale e 3 cm
in verticale - con le stesse proiezioni dei marker (misurate in Metashape dal topografo) date a entrambi i
programmi. Impostazioni come sopra, scalate alle foto da 48 Mpx: punti cercati sulle foto a un quarto
(2016 px: Metashape *Low*, ppg *Medium*), mappe di profondità a un ottavo (1008 px), filtro moderato, mesh
con numero medio di facce, texture 4096, DEM dalla nuvola densa, ortofoto sul DEM. ODM non è stato
lanciato: sono molti più dati delle 425 foto, che non ha potuto completare con la memoria di questo
computer.

Tempi in secondi:

| Passo | ppg 2.3.5 (GPU + CPU) | ppg 1.1 (CPU) | Metashape Pro 2.1.3 (GPU + CPU) |
|---|---:|---:|---:|
| Abbinamento | 603 | 3.391 | 972 |
| Allineamento | 555 | 23.110 ⁹ | 455 |
| Ottimizzazione sui punti di controllo | 1.646 | 2.231 | 25 |
| Mappe di profondità e nuvola densa | 600 | 2.884 | 4.218 |
| Mesh | 45 | 244 | 2.579 |
| Texture | 209 | 3.076 | 2.621 |
| DEM | 98 | 166 | 85 |
| Ortofoto | 908 | 10.903 ¹⁰ | 2.401 |
| **Totale** | **4.665** (1 h 18 min) | **46.007** (12 h 47 min) | **13.355** (3 h 43 min) |

⁹ con l'allineamento incrementale; la versione 2.3.5 ha usato quello globale, come sulle 425 foto.
¹⁰ durante questo passo il disco con le foto era condiviso con altro lavoro.

Risultati:

| | ppg 2.3.5 | ppg 1.1 | Metashape |
|---|---:|---:|---:|
| Foto allineate | 993 / 997 | 988 / 997 | 995 / 997 |
| Punti di legame | 3.838.000 | 4.681.000 | 1.244.000 |
| Punti di controllo: RMSE (orizzontale / verticale) | 4,5 cm (0,4 / 4,5) | 2,7 cm (0,3 / 2,7) | 2,7 cm (2,3 / 1,6) |
| Punti di verifica: RMSE (orizzontale / verticale) | 30,6 cm (11,6 / 28,4) | 66,3 cm (51,4 / 42,0) | 28,6 cm (13,4 / 25,2) |
| Nuvola densa | 41,6 M punti | 37,6 M | 78,7 M |
| Mesh | 2,28 M facce | 2,51 M | 4,61 M |
| DEM | 7,3 cm | 5,5 cm | 4,1 cm |
| DEM rispetto a quello di Metashape: NMAD / 95° percentile ¹¹ | 42 cm / 1,13 m | 50 cm / 1,36 m | - |
| Terreno coperto dal DEM ⁵ | 91 % | 91 % | 100 % |
| Ortofoto | 7,8 mm | 8,0 mm | 5,1 mm |
| Nitidezza dell'ortofoto ⁶ | 930 | 915 | 699 |

¹¹ confrontati così come sono, senza la registrazione usata su Tell Sultan: i due rilievi stanno sugli
stessi punti di controllo. Le due figure qui sotto sono fatte allo stesso modo.

![Ombreggiature dei DEM, 997 foto: Metashape e ppg 2.3.5](img/benchmark/tuqan-hillshades.png)

![Differenze di quota, ppg 2.3.5 meno Metashape, in metri](img/benchmark/tuqan-dem-differences.png)

Note:

* Il volo dei target è un anello chiuso intorno al tell, largo circa 650 m, percorso una volta sola con
  la camera sui target e senza RTK (il GPS delle foto è preciso a 5 m in orizzontale e 10 m in
  verticale). Quello che i due programmi ricostruiscono è la fascia di terreno sotto l'anello: il tell
  al centro non è coperto, come mostrano le ombreggiature.
* Sui punti di verifica, che i programmi non usano, ppg è vicino a Metashape: 30,6 cm contro 28,6 cm.
  Target per target, gli errori di ppg sono 5, 25, 18 e 53 cm, quelli di Metashape 5, 44, 22 e 29 cm.
* Sui punti di controllo ppg è peggiore: 4,5 cm contro 2,7 cm, quasi tutti in verticale. I due errori più
  grandi sono 9,2 e 6,8 cm, contro 4,8 e 4,2 cm di Metashape sugli stessi target. La versione 1.1 qui
  aveva 2,7 cm, ma 66,3 cm sui punti di verifica.
* I due DEM, confrontati così come sono, differiscono ancora di 42 cm (NMAD). La differenza non è rumore:
  lungo gran parte dell'anello ppg è più alto di Metashape sul lato esterno della fascia e più basso su
  quello interno, e a est è più alto su quasi tutta la fascia. I colori della mappa si fermano a ±30 cm; un
  ventesimo delle celle differisce di più di 1,13 m. Con errori di circa 30 cm sui punti di verifica di
  entrambi i programmi, nessuno dei due DEM si può prendere come quello vero.
* I dieci punti RTK misurati a terra cadono fuori dalla fascia: il DEM di ppg non ha una cella su nessuno
  di essi, quello di Metashape ne raggiunge tre, due entro 0,6 m e uno a 2 m in una zona che ha interpolato
  attraverso un buco (le punte nella sua ombreggiatura).
* I tempi della mesh, 45 s per ppg e 2.579 s per Metashape, non corrispondono alla stessa quantità di
  lavoro: ppg ha prima ridotto la sua nuvola densa da 41,6 a 5,2 M punti, per restare nella memoria del
  computer, e ha costruito la mesh da quelli. Il suo tempo comprende un primo tentativo di Poisson fallito
  e ripetuto.
* ppg richiede 1 h 18 min, Metashape 3 h 43 min. Con la 2.3.5 l'ottimizzazione sui punti di controllo è il
  passo più lungo di ppg, 27 minuti contro i 25 secondi di Metashape (dalla 2.4.0, con il motore *Proprio*,
  261 s: qui sotto), e anche l'allineamento è più veloce in Metashape. I prodotti non sono ugualmente fini: con le stesse impostazioni Metashape ha fatto una nuvola
  densa e una mesh con circa il doppio dei punti e delle facce, e un DEM e un'ortofoto con pixel più
  piccoli.

### Dalla 2.4.0: i punti di controllo con il motore *Proprio*

Con la 2.3.5 i punti di verifica erano a 30,6 cm e l'ottimizzazione richiedeva 27 minuti. La causa,
misurata su quella prova: i 20,7 milioni di osservazioni dei punti di legame, ognuna pesata come una misura
indipendente di un pixel, mettono in minoranza le 21 coordinate dei sette punti di controllo, e il blocco si
piega fra di essi. Il percorso di COLMAP - dieci passate con un peso crescente dei marker, ognuna fermata al
suo limite di iterazioni - lo nascondeva e consumava il tempo.

Dalla 2.4.0 la nostra compensazione regola prima il blocco con i pesi dichiarati; se i suoi punti di
controllo restano più lontani di quanto lo sarebbero punti giusti (il loro scarto contro il limite al 95 %
del chi quadro), alza la sigma dei punti di legame di un fattore unico finché non lo sono più. Ha delle
cautele: un punto di controllo che gli altri collocano altrove viene nominato (*sospetto* o *dubbio*),
niente viene allentato con meno di cinque punti di controllo, le foto non possono spostarsi più di tre
volte il residuo dei punti di controllo, e quando il percorso finisce fuori dai suoi limiti si tiene il
blocco dei pesi dichiarati (vedi [Ottimizzazione delle camere](api.md#ottimizzazione-delle-camere)). Su
Tell Tuqan, dallo stesso allineamento con le stesse proiezioni dei marker:

| | ppg 2.3.5 | ppg dalla 2.4.0, motore *Proprio* | Metashape |
|---|---:|---:|---:|
| Ottimizzazione sui punti di controllo | 1.646 s | 261 s | 25 s |
| Punti di controllo: RMSE (orizzontale / verticale) | 4,5 cm (0,4 / 4,5) | 3,1 cm (1,4 / 2,8) | 2,7 cm (2,3 / 1,6) |
| Punti di verifica: RMSE (orizzontale / verticale) | 30,6 cm (11,6 / 28,4) | 17,9 cm (11,0 / 14,1) | 28,6 cm (13,4 / 25,2) |
| Punti di verifica 3 / 8 / 16 / 18 | 5,0 / 52,8 / 24,9 / 18,1 cm | 5,4 / 15,1 / 27,0 / 17,1 cm | 5,5 / 28,7 / 43,8 / 22,2 cm |
| Punti di controllo 1 / 2 (gli errori più grandi della 2.3.5) | 9,2 / 6,8 cm | 3,7 / 4,7 cm | 4,8 / 4,2 cm |

* Sui punti di verifica ppg è ora migliore di Metashape: 17,9 cm contro 28,6 cm, soprattutto in quota
  (14,1 contro 25,2 cm); il target 8 passa da 52,8 a 15,1 cm.
* Metashape resta migliore sui punti di controllo, 2,7 cm contro 3,1 cm, e resta circa dieci volte più
  veloce nell'ottimizzazione: 25 s contro 261 s.
* La sigma dei punti di legame è stata alzata due volte (×16,9, poi ×25,8) e lo scarto è finito entro il
  limite; nessun punto di controllo sospetto o dubbio, e le foto si sono spostate di 1,01 m sugli 1,93 m
  consentiti.
* È stata ripetuta solo l'ottimizzazione: la nuvola densa, il DEM e l'ortofoto della tabella qui sopra sono
  quelli della 2.3.5.
* `engine="auto"`, il predefinito, è ancora la formulazione di COLMAP. Il nuovo comportamento si chiede con
  `chunk.optimize_cameras(engine="ppg")`, `ppg optimize progetto.ppg --engine ppg` o *Motore: Proprio* nella
  finestra ([Ottimizzare le camere](gui/processing.md#ottimizzare-le-camere)). Non si applica con le
  posizioni GNSS delle foto o il rolling shutter nella compensazione, né con meno di tre punti di controllo.
  Se un punto di controllo viene nominato sospetto e si sa che è giusto, `keep_controls=True`
  (`--keep-controls`, *Tieni tutti i punti di controllo*) li tiene tutti.
* Con soli cinque punti di controllo una deformazione reale al bordo di un blocco può sembrare un punto di
  controllo sbagliato: viene allora nominato dubbio e si tiene il blocco dei pesi dichiarati, sicuro ma
  senza il guadagno, che `keep_controls` lascia cercare alla compensazione.

## Con la GPU (versione 1.2)

Le misure di questa sezione sono quelle della versione 1.2 e del lavoro che l'ha seguita, tenute come
storia: i tempi della versione 2.3.5 sono nelle tabelle qui sopra.

Dalla versione 1.2 pyarchinit-photogrammetry esegue due dei suoi passi più pesanti su qualsiasi GPU
tramite wgpu (Metal sul Mac, Vulkan e DirectX 12 altrove) insieme alla CPU: l'abbinamento dei
descrittori SIFT e le mappe di profondità PatchMatch. Misurato sullo stesso computer e sulle stesse
foto di sopra (la GPU dell'M4 Pro è quella integrata), l'intero passo dell'abbinamento - i punti
caratteristici, la preselezione delle coppie e l'abbinamento vero e proprio - in secondi:

| Foto | Solo CPU (1.1) | GPU + CPU (1.2) |
|---|---:|---:|
| 57 (689 coppie, circa 50.000 descrittori per foto) | 104 | 98 |
| 425 (6.065 coppie) | 1.103 | 957 |

Su questo Mac la GPU integrata prende un quarto delle coppie: il suo kernel abbina una coppia di
50.000 × 50.000 descrittori in 318 ms (2 TFLOP/s), il matcher di COLMAP sui 12 core in 131 ms compresa
la verifica geometrica, così i due insieme possono essere al massimo il 29 % più veloci della sola CPU
(l'abbinamento vero e proprio è passato da 75 a 67 s sulle 57 foto); su un computer con una GPU
discreta il rapporto si ribalta. Le mappe di profondità guadagnano di più: sulla scena sintetica di
prova 26 mappe PatchMatch richiedono 1,9 s sulla GPU contro 12,2 s sulla CPU, con le stesse quote entro
un decimo di millimetro.

Dopo la 1.2.2 altri due passi sono passati alla GPU, con gli stessi
risultati del codice di COLMAP: i punti SIFT - le foto lette e ridotte esattamente come le legge
COLMAP, così la GPU trova il 99 % dei punti del suo estrattore con gli stessi descrittori - e la
fusione delle mappe di profondità nella nuvola densa, un thread per pixel confrontato con le mappe
covisibili, con la confidenza di ogni punto contata nello stesso passaggio. Sulle 57 foto i punti
richiedono 11 s contro 19 s sui 12 core (0,19 s per foto sulla GPU, 3,2 s su un core), la fusione
1,8 s contro 4,5 s della fusione di COLMAP più la confidenza; la nuvola fusa non assorbe più i pixel
intorno a un punto, quindi è densa quanto le mappe (sulla scena sintetica 2,7 volte i punti, il 90°
percentile degli errori in quota 2,4 mm contro 3,0, il DEM 3,5 mm contro 5,7). Le prove
della versione 2.3.5 qui sopra, Tell Tuqan compreso, usano tutte queste parti GPU.

## Stereo satellitare contro il lidar (WorldView-3)

I modelli della superficie dalle scene satellitari (*Strumenti > Immagini satellitari*,
`ppg satellite ... dsm`) sono stati provati su dati pubblici: il *Multi-View Stereo Benchmark for
Satellite Imagery* della JHU/APL (ritagli pancromatici WorldView-3 di circa 0,3 m con i loro RPC, lidar
aereo di ogni sito; Bosch et al., AIPR 2016; immagini per cortesia di DigitalGlobe), due siti presso San
Fernando, Argentina: *Explorer* e *MasterProvisional3*. Cinque scene per sito, prese in 18 giorni di
giugno 2015 da direzioni distanti 11-29 gradi (12, 18, 19, 24 e 30 giugno); il programma ha scelto
quattro coppie fra loro. Griglia di 0,3 m (quella del lidar), quote sull'ellissoide WGS84 come quelle
del lidar; misura dentro il poligono di ogni sito. Ogni superficie è confrontata così com'è e dopo un
allineamento fatto solo per la misura: lo spostamento orizzontale (celle intere del lidar, entro 3 m) e
lo scarto verticale che rendono minimo l'errore assoluto mediano, come fa lo strumento del benchmark.
La *completezza* è la parte delle celle del lidar con una quota entro 1 m. Script:
`benchmark/satellite_wv3.py`.

| Sito | Superficie | Errore ass. mediano (m) | NMAD (m) | RMSE (m) | Completezza | Tempo |
|---|---|---:|---:|---:|---:|---:|
| Explorer | 5 scene, 4 coppie, RPC corretti | 0,59 | 0,88 | 3,1 | 60,6 % | 21 s |
| Explorer | migliore coppia da sola (19 gradi), corretta | 0,59 | 0,88 | 5,8 | 55,2 % | 8 s |
| Explorer | 5 scene, RPC come forniti | 2,22 | 3,29 | 5,4 | 12,0 % | 10 s |
| Explorer | migliore coppia, RPC come forniti | 2,38 | 3,53 | 12,8 | 18,5 % | 8 s |
| MasterProvisional3 | 5 scene, 4 coppie, RPC corretti | 1,03 | 1,53 | 6,3 | 38,3 % | 17 s |
| MasterProvisional3 | migliore coppia da sola (19 gradi), corretta | 1,05 | 1,56 | 11,1 | 35,1 % | 8 s |
| MasterProvisional3 | 5 scene, RPC come forniti | 3,70 | 5,49 | 8,6 | 3,4 % | 8 s |
| MasterProvisional3 | migliore coppia, RPC come forniti | 3,15 | 4,67 | 12,8 | 13,5 % | 6 s |

(dopo l'allineamento; tempi sul M4 Pro, punti di legame compresi)

* **È la correzione relativa a farlo funzionare.** Gli RPC delle diverse acquisizioni non concordano
  di 1,7-4,8 pixel (gli spostamenti trovati); senza correzione le righe delle due scene rettificate non
  si incontrano, l'abbinamento fallisce su gran parte del terreno e le coppie danno quote a metri l'una
  dall'altra, così la loro fusione tiene metà delle celle o meno. Con la correzione i punti di legame
  (5.388 su Explorer, 4.223 su MasterProvisional3) passano da 2,95 / 2,78 a 0,33 / 0,37 pixel RMS.
* **Prima dell'allineamento** le superfici corrette stanno 2,1 m (Explorer) e 1,6 m
  (MasterProvisional3) sopra il lidar e circa 1 m di lato, uguale nei due siti: è l'errore assoluto
  degli RPC di queste cinque scene insieme, che nessuna correzione senza punti a terra può vedere (le
  quote del lidar sono ellissoidiche: con quote ortometriche lo scarto sarebbe di oltre dieci metri, l'ondulazione del geoide lì).
* **Più coppie contro la migliore**: la fusione guadagna 5 punti di completezza su Explorer e 3 su
  MasterProvisional3, e soprattutto l'RMSE si dimezza (spariscono gli errori grossi delle singole
  coppie); inoltre la fusione non ha bisogno di sapere quale coppia è la migliore.
* **MasterProvisional3** è quasi tutto alberi: gli errori sono sulle chiome, che cambiano fra le immagini
  e il lidar (la mappa degli errori mostra il terreno aperto vicino al lidar, le chiome lontane). Sette scene (con il 14 e il 19
  luglio) e fino a dieci coppie portano la completezza al 44,2 % (mediana 1,13 m).
* **Numeri pubblicati** per confronto, da Zhang et al., *Leveraging Vision Reconstruction Pipelines for
  Satellite Imagery* (ICCVW 2019), su tre siti degli stessi dati (il loro sito 1, 0,46 km², ha circa
  l'estensione di Explorer), griglia di 0,5 m col punto più alto per cella, allineamento proprio: S2P,
  vincitore della sfida originale, 65,6 % di completezza e 0,43 m di errore mediano sul sito 1 (media di
  10 coppie scelte perché S2P va bene su di esse), 53,9-62,8 % e 0,42-0,44 m sugli altri due; lo stereo
  multi-vista di COLMAP su tutte le viste 72,5 % / 0,32 m sul sito 1. I nostri numeri sono dello stesso
  ordine, un po' indietro su Explorer (SGBM invece di MGM, griglia più fine di 0,3 m, cinque scene invece
  di quaranta); non sono misurati esattamente sulla stessa griglia e lo stesso poligono, quindi il
  confronto vale come ordine di grandezza.

## Misurare su modelli e nuvole grandi (versione 1.10)

Come si comportano il clic e le misure della vista 3D su dati grandi, misurato con `tools/bench_model_pick.py` (un
terreno procedurale, due seni su un quadrato di 100 x 100 m, come griglia di triangoli o come punti a caso con 2 mm di
rumore, in un chunk la cui trasformazione lo scala, lo ruota e lo porta in coordinate UTM, EPSG:32633). Mac mini M4
Pro, 24 GB, macOS 27, con altri lavori in corso. Errore di un clic: la distanza fra il bersaglio e il punto scelto al
pixel del bersaglio stesso (la linea di vista che vi passa incontra il terreno nel bersaglio), 40 bersagli a caso.

| Dati | Mostrato | Pronto per misurare¹ | Memoria di picco | Clic | Errore del clic, mediana / max | Solo il mostrato² |
| --- | --- | --- | --- | --- | --- | --- |
| modello 5 M facce, 4 pagine di texture | intero, con texture (misura VTK) | 2,4 s | 2,9 GB | 0,3 ms | 0,04 / 0,17 mm | 27 / 44 mm |
| modello 20 M facce | anteprima 600.000 facce | 9,3 s | 3,4 GB | 0,8 ms | 0,013 / 0,07 mm | 88 / 124 mm |
| modello 50 M facce | anteprima 600.000 facce | 24 s | 5,2 GB | 1,8 ms | 0,010 / 0,06 mm | 78 / 143 mm |
| nuvola 20 M punti | 3 M punti (misura VTK) | 8,2 s | 2,9 GB | 39 ms | 1,1 / 3,3 mm | 25 / 74 mm |
| nuvola 50 M punti | 3 M punti | 23 s | 4,9 GB | 42 ms | 0,31 / 0,86 mm | 34 / 60 mm |

¹ il lanciatore di raggi del modello o l'indice della nuvola, costruiti in un thread di lavoro quando comincia una
misura; la pausa più lunga dell'interfaccia intanto è stata di 0,12-0,21 s (il lanciatore si costruisce a pezzi di
500.000 facce: Open3D costruisce l'albero di ricerca di una mesh tenendo il lock dell'interprete, circa 1 s ogni 5
milioni di facce in un pezzo solo). ² il punto o vertice mostrato più vicino entro 8 pixel: ciò che dava prima il clic
su un modello grande, finché il lanciatore non era pronto.

Lungo la superficie, la sezione di 84,29 m da (15, 20) a (80, 70): 84,2902 m su 5 M facce (-0,4 mm), 84,2906 m su
20 M (0,0 mm), 84,2908 m su 50 M (+0,1 mm); prima, drappeggiata ogni 20 pixel, -124 mm su un modello di 1 M facce.
Superficie del modello dentro un quadrilatero di 888,47 m²: entro 2 parti per milione a ogni dimensione, leggendo solo
le facce intorno al poligono (3,6 s a 5 M, 15 s a 20 M, 41 s a 50 M, in sottofondo). Un clic fuori dal modello non dà
niente in 0,1-1,7 ms invece di proiettare tutti i vertici mostrati (0,2-0,6 s per un modello con texture di 5 M facce).

Attraverso VTK stesso (pyvista fuori schermo; la finestra Qt del programma non si può pilotare senza uno schermo): la
scena mostrata dalla vista disegnata da VTK, la proiezione e la linea di vista della vista VTK lette da quella camera
VTK, il nostro clic al centro di un pixel contro `vtkCellPicker` di VTK sulla geometria disegnata: 0,001 mm di scarto
sul modello con texture mostrato intero, 0,5-0,6 mm (max 2,3 mm) sull'anteprima di 600.000 facce, dove VTK sceglie la
copia ridotta e noi il modello intero. Il buffer di profondità riletto concorda con il nostro clic entro 0,02 mm su una
nuvola (mediana); su una mesh è spostato di circa 1 cm, il polygon offset che VTK applica alle superfici. I picker
hardware di VTK (`vtkWorldPointPicker`, `vtkPropPicker`) vanno in crash fuori schermo su questo Mac; il programma non
li usa, i suoi clic si calcolano dalle matrici della camera. Tempo per mostrare una nuvola di 50 M punti: 9,7 s, la
nuvola intera letta nel thread dell'interfaccia per campionarla (non cambiato qui).

## Cosa è cambiato in pyarchinit-photogrammetry 1.1

Le prime prove, a ottobre 2026, hanno cambiato il programma. Questo elenco descrive la versione 1.1, e i
suoi numeri sono quelli di allora, non della versione 2.3.5:

* allineamento di molte foto: le coppie che si sovrappongono trovate prima su foto ridotte a 1024
  pixel, le 20 più forti di ogni foto abbinate per intero, tutte le camere collocate insieme
  (allineamento globale): 57 foto 472 → 177 s, 425 foto 42 → 27 min, le stesse
  camere entro 1 cm (RMS);
* mappe di profondità dei rilievi aerei con PatchMatch, ogni piano confermato da due foto, e una fusione
  che mantiene la densità delle mappe: 57 foto da 1,1 a 3,1 M punti, niente gradini a forma di curve di
  livello;
* DEM: risoluzione dal terreno che la nuvola copre; picchi, punti spuri e le buche di pochi punti
  sbagliati tolti; i margini radi interpolati come una superficie unica invece che a puntini: 425 foto,
  dal 45 al 64 % del terreno comune, 95° percentile delle differenze da 87 a 39 cm;
* ottimizzazione sui punti di controllo lontani metri dal blocco: i target si raggiungono a passi (per
  continuazione) sulle tracce più forti, poi tutto il blocco viene ritriangolato e compensato; una
  compensazione unica da così lontano divergeva (Tell Tuqan: target di controllo da 2,6 m a 2,7 cm).
