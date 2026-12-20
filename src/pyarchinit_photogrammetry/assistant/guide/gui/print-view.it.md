# Stampare una vista in scala

**Stampa vista...** mette quello che vedi su un foglio: la vista, una cornice con i riferimenti metrici e un cartiglio.
Il risultato si chiama **tavola**. È un PDF, o un'immagine PNG, da mettere in una relazione o in una pratica di restauro,
da dare a un committente, da misurare con il righello.

Serve a chi ha un rilievo e vuole un disegno in scala senza passare da un altro programma: archeologi, restauratori,
studi di architettura. Si stampano la pianta (ortofoto, DEM e gli altri raster), i prospetti e le sezioni, la vista 3D,
con i layer e i disegni accesi in quel momento. La vista e il progetto non cambiano.

## La prima tavola in cinque passi

1. Apri la vista da stampare e inquadra quello che ti serve. Accendi i layer che vuoi sulla tavola, spegni gli altri.
2. *File > Stampa vista...* (++ctrl+p++). Il comando è anche nelle colonne degli strumenti delle due viste e nel clic
   destro sulla vista. Nella vista 3D il clic destro apre il menu, il trascinamento con il destro sposta la scena. Il menu
   non si apre mentre disegni, misuri o selezioni.
3. Scegli **Formato** e **Orientamento**. Il programma propone la scala; l'anteprima mostra la tavola intera. Trascinala
   per spostare l'area.
4. Nel **Cartiglio** scrivi titolo, autore, istituzione, e aggiungi i loghi.
5. **Salva PDF...**, **Salva PNG...**, oppure **Aggiungi alle tavole** per tenerla nel progetto.

![La finestra Stampa vista](../img/gui/print-window.png)

## Scala e foglio

La scala proposta è la più grande della lista (1:10, 1:20, 1:25, 1:50, 1:100, 1:200, 1:250, 1:500, 1:1000, 1:2000, 1:5000 e oltre) che fa stare
sul foglio tutto quello che la vista mostra. Puoi sceglierne un'altra o scriverla, per esempio `1:75`. Anche la rotella
sull'anteprima la cambia. **Adatta** torna alla scala proposta e rimette l'area al centro.

Il rapporto scritto sulla tavola è quello vero: un metro misurato sul foglio a 1:50 è lungo 2 cm.

Che scala viene proposta per un'area in pianta, con il foglio in orizzontale e un cartiglio normale:

| Area | A4 | A3 | A2 | A1 | A0 |
| --- | --- | --- | --- | --- | --- |
| 5 x 4 m | 1:50 | 1:20 | 1:20 | 1:10 | 1:10 |
| 10 x 7 m | 1:50 | 1:50 | 1:25 | 1:20 | 1:10 |
| 20 x 15 m | 1:100 | 1:100 | 1:50 | 1:50 | 1:25 |
| 50 x 35 m | 1:250 | 1:200 | 1:200 | 1:100 | 1:50 |
| 100 x 70 m | 1:500 | 1:500 | 1:250 | 1:200 | 1:100 |
| 200 x 150 m | 1:1000 | 1:1000 | 1:500 | 1:500 | 1:250 |
| 500 x 350 m | 1:5000 | 1:2000 | 1:2000 | 1:1000 | 1:500 |

Un cartiglio più alto (titolo lungo, legenda) lascia meno posto alla vista, e la scala può scendere di un gradino.

## Che cosa dice la tavola di sé

![Una pianta con griglia, legenda e nord](../img/gui/print-plan.jpg)

* **Scala**: il rapporto, il formato del foglio e una barra graduata.
* **Griglia**: crocette a distanza regolare, in metri tondi. I valori sono sulla cornice: est (E) sopra e sotto, nord (N)
  ai lati. Si toglie con la spunta **Griglia**.
* **Nord**: la freccia indica il **nord di griglia** (*N di griglia*), cioè la direzione delle linee nord-sud del sistema
  di riferimento. Non è il nord geografico: fra i due c'è un piccolo angolo, che cambia da un posto all'altro e in UTM può
  arrivare a qualche grado. La tavola usa quello di griglia perché è il nord delle crocette e delle coordinate scritte.
  Se la pianta non ha il nord in alto, la freccia è girata.
* **Sistema di riferimento**: il nome e il codice EPSG del rilievo.
* **Quote riferite a**: rispetto a che cosa sono le altezze (un geoide, l'ellissoide, il livello del mare). Se il sistema
  del rilievo lo dice, il programma lo propone; altrimenti scrivilo tu, se lo sai. Un campo vuoto non compare.

Un rilievo in un sistema locale non ha un nord noto: la spunta **Nord** è spenta e la riga sotto dice perché.

### Legenda dei colori

Quando i colori sono valori (un DEM, la pendenza, un indice, le classi di una zonizzazione, la nuvola colorata per quota)
la tavola ha la **Legenda dei colori**. I limiti sono quelli della vista. Se le classi sono troppe per il posto che c'è,
la finestra dice quante ne restano fuori: prova un foglio più grande. Un'ortofoto non ha legenda.

### Legenda dei disegni

![Una pianta con la legenda dei suoi disegni](../img/gui/print-drawings.jpg)

La spunta **Legenda dei disegni** mette sopra il cartiglio una fascia che spiega ciò che è disegnato sulla vista:

* le **unità stratigrafiche**, raggruppate per tipo, con il numero e la definizione della scheda, se c'è;
* le **aree** e le **linee**, per livello o per genere: curve di livello, sezioni, linee di rottura;
* i **punti**: marker e punti di controllo, punti di verifica, quote, reperti;
* gli **stati del restauro** su un prospetto, quando sono disegnati.

C'è solo ciò che sta dentro la cornice, con i colori, i tratti e i retini della vista. Se sposti l'area o cambi la scala, la
legenda segue. Un livello spento non c'è.

Sotto la spunta scegli quali gruppi mostrare e puoi scrivere un altro titolo; un titolo vuoto non occupa posto. Il programma
ricorda la spunta e i gruppi.

La fascia occupa al massimo circa un quarto dell'altezza del foglio, e il testo non diventa mai più piccolo. Se le voci sono troppe, la
tavola dice quante ne mancano (*e altre 34 unità*) e la finestra ti avvisa: prova un foglio più grande o togli un gruppo.

I nomi dei livelli che hai scritto tu sono stampati come li hai scritti. I nomi delle persone nelle schede non sono mai
stampati.

## Prospetti e sezioni

![Un prospetto con le quote ai lati](../img/gui/print-elevation.jpg)

Le altezze sono scritte ai lati, le distanze lungo il muro sotto. Non c'è la freccia del nord. Vanno sulla tavola anche i
disegni del prospetto accesi nella vista. Per una tavola con gli stati di restauro c'è anche il
[Prospetto di restauro](../plugins/conservation.it.md#prospetti-di-restauro) del plugin *Conservazione*.

![Un prospetto con gli stati di un restauro](../img/gui/print-states.jpg)

Nella [legenda dei disegni](#legenda-dei-disegni) le parti restaurate e quelle perse disegnate con *Conservazione* hanno il
loro nome. Le parti originali e l'ipotesi ci sono solo quando un livello della vista le disegna.

## La vista 3D

![Una vista 3D obliqua, in scala sul piano della vista](../img/gui/print-3d.jpg)

Che cosa può dire la tavola dipende da come guardi il modello. Per avere una scala accendi prima la
[proiezione ortografica](view3d.it.md#proiezione-ortografica) (tasto ++o++).

| Vista | Che cosa ha la tavola |
| --- | --- |
| Ortografica, **dall'alto** | è una pianta: griglia, nord, scala |
| Ortografica, **orizzontale** (di fronte, di lato) | è un prospetto: altezze ai lati, distanze sotto, scala |
| Ortografica, **obliqua** (un'assonometria) | scala e barra, con la nota «in scala sul piano della vista» |
| **Prospettica** | nessuna scala: la tavola dice «vista prospettica, non in scala» |

* In una vista obliqua si misura solo ciò che è parallelo allo schermo. Un piano inclinato appare più corto del vero.
* In prospettiva le cose vicine sono più grandi di quelle lontane: nessun rapporto sarebbe vero.
* Con l'**esagerazione verticale** una vista di lato o obliqua non è in scala. La tavola lo dice, e il sottotitolo
  proposto scrive il fattore. Dall'alto la scala resta giusta.
* La finestra propone un titolo che dice da dove si guarda: *Vista dall'alto*, *Vista da sud*, *Assonometria*,
  *Prospettiva*. Se il nord non è noto, di fianco scrive *Vista di lato*. Puoi cambiarlo.
* **Marker e barre di scala** li mette o li toglie dalla tavola senza cambiare la vista.

## Nascondere le coordinate

**Nascondi le coordinate** serve quando la tavola va in giro e il posto non deve essere noto.

Che cosa fa:

* toglie il sistema di riferimento e i valori della griglia; le crocette restano, spostate, e servono solo a misurare;
* scrive le altezze di un prospetto e della legenda a partire da 0, non quelle vere;
* toglie le etichette delle quote;
* nel file restano solo il titolo e il nome del programma: niente autore, percorsi o posizione. Questo vale per ogni tavola.

Che cosa **non** fa:

* non cambia i testi scritti da te: titolo, sottotitolo, nomi delle US e dei marker. Rileggili;
* non cambia l'immagine: una strada o un edificio noti fanno riconoscere il posto;
* non toglie la posizione dal progetto. Il progetto la conserva anche per le tavole che la nascondono: dai via il PDF,
  non il progetto;
* non tocca le altre pagine del [rapporto](#nel-rapporto-di-elaborazione), che scrivono sistema e coordinate.

## Risoluzione

**Risoluzione** dice quanti punti per pollice ha l'immagine stampata: 300 fino all'A2, 200 per A1 e A0, che si guardano da
più lontano. Puoi scegliere 150, 200 o 300. Testi, cornice e griglia del PDF sono vettoriali, sempre nitidi.

Il programma non può aggiungere dettagli che il raster non ha. Quando a quella scala il raster ha meno punti di quelli
chiesti, la finestra lo scrive:

* da 150 punti per pollice in su è solo un'informazione: la stampa è buona;
* sotto i 150 è un **avviso**: si vedrà sgranato. La finestra dice da quale scala è nitido: usa quella (1:100 invece di
  1:50, per esempio), oppure rifai l'ortofoto a una risoluzione più alta, se le foto lo permettono.

## Cartiglio e loghi

Titolo, sottotitolo e data sono proposti e si possono riscrivere. Un campo vuoto non occupa posto. **Lingua della
tavola** sceglie fra italiano e inglese, qualunque sia la lingua del programma.

I loghi sono al massimo tre, in JPEG, PNG o WebP; un SVG va prima convertito. Ne viene fatta una copia senza i dati nascosti
del file. Clic su un logo per toglierlo. Il progetto ricorda autore, istituzione, loghi, lingua e formato per la
prossima tavola. Se il progetto non è mai stato salvato, i loghi restano quando lo salvi: stanno in una cartella accanto
al progetto.

## Le tavole del progetto

![Le tavole del progetto](../img/gui/print-plates.png)

**Aggiungi alle tavole** tiene la tavola nel progetto. La scheda **Tavole del progetto** le elenca: puoi cambiarne
l'ordine (**Su**, **Giù**), il nome (**Rinomina...**), toglierle (**Togli...**).

Una tavola è un documento del giorno in cui è stata fatta. Se poi rifai l'ortofoto o cambi un disegno, la tavola resta
com'era. Per averne una aggiornata, fanne un'altra.

**Salva questa in PDF...** ne salva una. **Salva tutte in un PDF...** le mette in un solo file, nell'ordine della lista,
ognuna sul suo foglio. Se il file di una tavola manca o è rovinato, la finestra nomina la tavola e
propone **Salva le altre**.

Sotto la lista può comparire «2 tavole non leggibili da questa versione»: sono tavole rovinate, o fatte con una versione più
nuova del programma. Non si vedono e non si stampano, ma restano nel progetto: nessuno le cancella.

Le immagini sono nella cartella `tavole`, fra i file del progetto: se sposti il progetto, porta anche quelli. Le tavole
restano quando salvi il progetto.

### Nel rapporto di elaborazione

![La spunta Tavole nella finestra del rapporto](../img/gui/print-report.png)

Con la spunta **Tavole**, [*File > Esporta > Rapporto PDF...*](exports.it.md#rapporto-pdf) le aggiunge dopo l'ultima
pagina, ognuna sul suo foglio. Sono tutte le tavole del progetto, anche quando il rapporto è di un solo chunk. *File >
Genera report HTML...* ne mostra un'immagine ridotta con il nome. Una tavola il cui file manca o non si può leggere resta
fuori, e il rapporto lo dice. Dice anche quando il file di un logo non c'è più: quella tavola c'è, senza il logo.

Non hanno tavole i rapporti HTML scritti dall'elaborazione batch e da *Elaborazione completa*: falli dal menu *File*.

!!! warning "Coordinate nascoste"
    Il rapporto scrive il sistema di riferimento e le coordinate del rilievo. Se una tavola le nasconde, non darla via
    dentro il rapporto: salvala da sola. La finestra del rapporto PDF lo ricorda; quello HTML chiede se mettere le tavole.

## Stampare su carta

Stampa al **100 %**, cioè con l'opzione *Dimensioni effettive*, e mai con *Adatta alla pagina*: un foglio ridotto non è
più in scala. Il PDF lo chiede al programma che lo apre, ma non tutti lo ascoltano. Il foglio della stampante deve essere
quello della tavola.

Un rapporto intero stampato su A4 **taglia** le tavole A3 e più grandi. Stampa quelle pagine da sole, sul loro foglio,
oppure salva le tavole a parte con **Salva tutte in un PDF...**.

Poi misura la barra graduata con un righello. A 1:50 la parte lunga 1 m deve essere 20 mm. Se non lo è, la stampante ha
ridotto il foglio: la barra dice ancora il vero, il rapporto scritto no.

## Limiti

* Una vista prospettica non ha mai una scala.
* Un chunk senza scala (nessuna barra di scala, nessun marker con coordinate) si stampa solo non in scala.
* Un prospetto di un rilievo in piedi, in gradi o in Web Mercator non si stampa in scala. Porta il chunk in un sistema
  metrico, per esempio UTM, e rifai il prospetto. Una pianta invece si stampa in scala: i piedi e i gradi sono portati in
  metri.
* Con coordinate in gradi una pianta molto estesa non è in scala ovunque: la finestra lo dice e propone un rapporto.
* La vista 3D non ha la legenda dei suoi disegni.
* I testi in cinese, giapponese o arabo e le emoji non sono disegnati bene nella legenda e nel cartiglio.
* La legenda non sa quando un disegno è coperto del tutto da un altro: li nomina entrambi.
* I colori delle unità si ripetono quando sono tante: a distinguerle è il numero sul disegno.
* I disegni sono parte dell'immagine, non linee separate nel PDF. Per un disegno vettoriale ci sono le esportazioni in DXF.
* Gli elementi della pagina hanno un posto fisso. Per una composizione libera porta l'ortofoto in QGIS.
