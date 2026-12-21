# Murature

Il plugin *Murature* rileva muri, edifici e torri in pietra **per facce**. Ogni faccia è un prospetto del programma, su
un piano, su un cilindro o lungo un muro tracciato in pianta che gira gli angoli. Su una faccia il plugin misura:

**Video** - *Muri e torri per facce* (0:43) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-masonry.jpg" src="https://ppg-video.pyarchinit.com/pl-masonry.mp4" width="100%"></video>

- **la forma**: strapiombo, spanciamento, sezioni orizzontali, asse di una torre tonda, due rilievi a confronto;
- **le pietre**: misure, filari, quota di malta e una riga sul tipo di muratura che le misure suggeriscono;
- **le USM**: rapporti proposti dalla geometria, che verifichi prima che vengano scritti in PyArchInit.

Produce la tavola in scala, il DXF, le tabelle e l'IFC del muro.

Le misure dicono come sta un muro. Non lo giudicano mai: uno strapiombo è un numero con la sua direzione, e un tipo è
quello che le misure *suggeriscono*, con le regole che lo suggeriscono.

Questa pagina descrive la versione 0.2.0 del plugin, che **richiede pyarchinit-photogrammetry 1.7.0** (i disegni
tenuti con i prospetti); corsi e giunti da un disegno classificato vogliono la 1.7.7, le facce lungo un muro tracciato
in pianta la 2.0.0. Il README e il codice sono nel [repository dei
plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/masonry).

<figure markdown="span">
  ![La tavola di una faccia](../img/plugins/masonry/plate.jpg)
  <figcaption>La tavola della faccia dell'esempio in scala 1:20. Mostra l'ortofoto della faccia, le pietre trovate da
  SAM 2.1 (nero), i filari (tratteggio blu), le due USM (rosso), le linee delle sezioni orizzontali (verde), le curve
  dello spanciamento (cm) e il cartiglio con le misure.</figcaption>
</figure>

!!! note "L'esempio di questa pagina"
    Figure e numeri vengono da un **muro sintetico** di 6 × 2,6 m. In basso ci sono cinque filari di pietre di
    contorno noto (malta 12,2 %, giunti arretrati di 1,5 cm); sopra c'è un'unità di pietrame senza filari. La faccia
    strapiomba di 2° verso chi guarda e ha uno spanciamento gaussiano di 3 cm.

    Il renderer del programma lo ha fotografato (45 foto), poi il programma lo ha allineato, densificato e modellato
    come farebbe con foto vere. Le pietre sono state trovate dallo strumento Pietre del programma, con SAM 2.1. La
    verità è nota, quindi la guida può dire quanto il plugin ci si è avvicinato. Lo script è `proof/make_proof.py`
    nella cartella del plugin.

## In breve

1. **Nuovo muro...** nel pannello *Murature* (a destra): un nome e un tipo (muro, edificio, torre).
2. **Faccia su un piano...**: traccia in pianta la faccia del muro con due punti. Per una torre tonda, un pozzo o
   un'abside usa **Faccia su un cilindro...**; per una torre poligonale usa **Torre poligonale...**; per un muro che
   gira gli angoli usa **Faccia lungo un muro tracciato...** (due o più punti).
3. **Forma**: strapiombo e spanciamento, con lo spanciamento sopra il prospetto. Poi **Sezioni...** e **Asse della
   torre...**; **Confronta rilievi...** se un altro chunk contiene un secondo rilievo dello stesso muro.
4. **Trova le pietre...** (lo strumento Pietre del programma sulla faccia), oppure disegna letti e giunti e usa
   **Corsi e giunti da un disegno classificato...**; poi **Misura le pietre**.
5. Disegna le USM sulla faccia con *Disegna US* del programma, poi **Proponi rapporti...** e spunta quelli che hai
   verificato. **Salva in PyArchInit** li scrive.
6. Esporta la faccia con **Tavola...** o **Esporta tutto...**, il muro con **IFC del muro...**, oppure apri la faccia
   con **Apri la faccia in QGIS**.

<figure markdown="span">
  ![La finestra con la faccia e il suo spanciamento](../img/plugins/masonry/window.it.jpg)
  <figcaption>La faccia nella vista 2D del programma con lo spanciamento sovrapposto e la sua legenda; il pannello a
  destra.</figcaption>
</figure>

## Che cosa serve a ogni passo

| Passo | Serve |
|---|---|
| Facce | un chunk con un **modello** in metri (un sistema proiettato, o un sistema locale con una scala); un'ortofoto o un DEM su cui tracciare in pianta (senza, una cornice vuota intorno al modello) |
| Forma | una faccia; nient'altro: si misura sul rilievo del prospetto, la superficie del modello sulla griglia della faccia |
| Sezioni, asse della torre | il modello (le sezioni orizzontali del programma) |
| Due rilievi | un secondo chunk del progetto con un modello, **già allineato** nello stesso sistema |
| Pietre | pietre disegnate sulla faccia: dallo strumento Pietre del programma (serve SAM 2.1, installato dal programma) o a mano; una faccia con un prospetto più grossolano di **un quarto della pietra più piccola** viene rifiutata, con i numeri |
| USM | almeno due unità disegnate sulla faccia (*Disegna US* del programma sul prospetto, `unita_tipo` USM); la regola *taglia* vuole anche le pietre misurate |
| PyArchInit | il programma collegato a PyArchInit (menu *PyArchInit*) |
| Facce lungo un muro tracciato | il programma 2.0.0 o successivo |
| IFC | una faccia piana o lungo un muro tracciato; per un muro rilevato da un solo lato serve lo spessore |

## Facce

Un muro è una scheda con le sue facce. Ogni faccia è un prospetto del programma, creato da *Nuova faccia*, quindi
sopra funzionano gli strumenti del programma: pietre, disegno delle US, QGIS, esportazioni.

- **Su un piano**: il piano verticale per i due punti tracciati in pianta, limitato al tratto fra i due punti, visto
  dalla parte delle foto (o dalla parte che scegli). Su questa faccia `v` è la quota.
- **Su un cilindro**: per tre o più punti in pianta, o il cerchio adattato alla sezione orizzontale del modello a una
  quota. Il cerchio si adatta a tutti i pezzi della sezione (un anello in rovina arriva in più archi): vince il
  cerchio che copre l'arco più ampio, poi l'adattamento si rifinisce sull'anello intero, così una torre ovale dà il
  suo cerchio medio. La sintesi dà l'arco coperto e il numero dei pezzi; un arco sotto i 90° viene rifiutato. La
  faccia la vedi da fuori (una torre tonda) o da dentro (un pozzo, un'abside). La sua fascia di profondità è il 15 %
  del raggio per parte (almeno 0,5 m), così una torre a scarpa ci sta dentro; la risoluzione proposta è quella del
  modello (il suo lato mediano, mai sotto 1 mm) e una faccia che supererebbe i 20 000 px su un lato viene rifiutata
  con la risoluzione che ci sta (`--force` da riga di comando la costruisce lo stesso).
- **Torre poligonale**: il contorno della sezione a una quota viene semplificato in un poligono. Ogni lato più lungo
  del minimo (0,5 m di base) diventa una faccia sul suo piano, vista da fuori.
- **Lungo un muro tracciato** (plugin 0.2.0, programma 2.0.0): *Faccia lungo un muro tracciato...*: traccia il muro
  in pianta con due o più punti, uno per angolo. La faccia è il prospetto del programma che segue il muro negli
  angoli (gli angoli arrotondati; `u` è la lunghezza lungo il muro, `v` la quota), visto dal lato delle foto o da
  quello che scegli (a sinistra o a destra della traccia). La traccia si aggancia alla faccia del modello se non
  togli la spunta (`--no-snap`); la fascia di profondità è mezzo metro per parte, come quella del programma. Da riga
  di comando `ppg plugin masonry face PROGETTO MURO --trace X1,Y1,X2,Y2,X3,Y3 --side left|right [--no-snap]`. Forma,
  sezioni, pietre, corsi, USM, tavole e confronto fra due rilievi lavorano come su un piano, nelle sue `(u, v)`; la
  forma e l'IFC si fanno **tratto per tratto** (vedi sotto).
- **Prospetto esistente** (plugin 0.1.1): un prospetto già fatto dal programma con il pulsante *Prospetto* o con
  `ppg elevation` (su un piano o un cilindro, anche sviluppato sull'asse della torre, o lungo un muro tracciato in
  pianta) diventa una faccia così com'è:
  non si ricostruisce niente, le sue patch, i suoi disegni e la sua risoluzione restano quelli del programma. Da
  riga di comando `ppg plugin masonry face PROGETTO MURO --existing "nome o id"`. Le sezioni e i prospetti senza
  ortofoto vengono rifiutati; un prospetto può essere faccia di un solo muro.

Una faccia tiene solo la superficie dentro la sua **fascia di profondità** (di base 0,5 m davanti al piano e 0,3 m
dietro). Quello che sta più avanti, come un ponteggio o un testimone lasciato davanti al muro, resta fuori. Se la
superficie tocca il limite della fascia, la sintesi della forma lo dice: una parte del muro può restarne fuori, quindi
rifai la faccia con una fascia più larga. Se dentro la fascia c'è una seconda superficie, dietro la faccia (un piano
arretrato, il muro dietro un parapetto, una risega) o davanti (una tavola, un cespuglio, un contrafforte), con le
profondità più di 10 cm da quelle della faccia, la faccia è la superficie con più celle: l'altra resta fuori
dall'adattamento e dalla carta dello spanciamento, e la sintesi dice quante celle ha preso e da che parte sta. Se le
due parti si equivalgono (entro il 5 %) si tiene quella davanti e la sintesi dice che sono paragonabili: ridisegna
la faccia più stretta.

Il pannello elenca ogni faccia con larghezza, altezza, risoluzione e i disegni che contiene (pietre, US, quote,
punti). Rimuovere una faccia la toglie dal muro. Il suo prospetto resta nel progetto, se non chiedi di toglierlo.

## Forma

- **Adattamento**: il piano (o, su un cilindro, il cilindro) viene adattato ai minimi quadrati con il peso di Huber
  alla superficie del modello dentro la faccia. Un lampione, un palo o un ciuffo d'erba contano meno del muro senza
  essere buttati via. La sintesi dice quando la superficie non è quella adattata: un piano con residuo (rms) oltre
  5 cm o il 2 % dell'altezza della faccia "non è piano"; un cilindro con rms oltre 10 cm o il 2 % del raggio, o i
  cui anelli (cinque sezioni lungo la faccia) sono fuori tondo di più di 10 cm o del 5 % del raggio, "non è un
  cilindro (ovale o a scarpa)", con raggio e fuori tondo per quota; un cilindro il cui raggio non concorda con i suoi
  anelli di altrettanto è stato adattato ad altro dentro la fascia (restringila). In questi casi lo strapiombo è
  segnato **non affidabile** nella sintesi, sulla tavola e nell'IFC, e lo spanciamento è la distanza dalla superficie
  migliore.
- **Strapiombo**: l'inclinazione del piano adattato rispetto alla verticale, in gradi e in cm/m. Viene con l'azimut
  verso cui va la sommità, e con il verso: verso chi guarda (strapiombo) o all'indietro.
- **Spanciamento**: un raster sulla griglia della faccia (`bulge.tif`, cm). È la distanza della superficie dalla
  superficie adattata, positiva verso chi guarda. Si vede sopra il prospetto con una scala divergente (rosso verso chi
  guarda, blu dentro il muro) e una legenda. La sintesi ne dà il 0,5° e il 99,5° percentile e l'rms.
- **Sezioni**: sezioni orizzontali del modello alle quote scelte, sovrapposte in un DXF (ognuna alla sua quota) e in
  un SVG (disegnato lungo la faccia, con la profondità esagerata). Gli scarti fra loro si misurano a stazioni lungo la
  faccia, verso chi guarda, dalla sezione più bassa che incontra la faccia (il testo dice quale se non è la più
  bassa). A ogni stazione il plugin prende la superficie che la faccia vede, mai il retro di un muro spesso: una
  traccia cliccata sull'asse del muro dà gli stessi scarti, e la sintesi dice che la traccia non è sulla faccia. Le
  sezioni cercano la faccia fin dove arriva la sua fascia di profondità (almeno 1 m), così un muro a scarpa viene
  incontrato a ogni quota.
- **Asse di una torre tonda**: i cerchi adattati alle sezioni a più quote, ognuno su tutti i pezzi del suo anello e
  cercato intorno all'asse a quella quota. L'asse che passa per i loro centri dà inclinazione, direzione e cm/m; ogni
  quota dà il suo raggio, l'arco coperto e il fuori tondo (l'escursione del raggio fra il 0,5° e il 99,5°
  percentile). La sezione orizzontale di un cilindro inclinato è un'ellisse: a 8° di inclinazione il fuori tondo vale
  circa l'1 % del raggio per sola geometria. Un anello resta fuori dall'asse quando non è della torre: fuori tondo
  molto più degli altri (oltre il 15 % del raggio o tre volte l'anello più tondo), o con un raggio che si scosta di
  più del 20 % dagli altri (il terreno, un crollo, una terrazza tagliati da quella sezione). Con meno di due anelli
  rimasti, o quando i centri scivolano di più di tan 10° per metro di altezza (anelli tirati di lato da un crollo),
  l'asse non viene dato: la sintesi dice perché ed elenca le quote da evitare, così tagli più in alto, e la tabella
  del raggio per quota resta.
- **Lungo un muro tracciato**: la forma si misura **tratto per tratto**. Ogni tratto ha un piano adattato alla sua
  parte dritta (fuori gli archi degli angoli), con il suo strapiombo e l'azimut verso cui guarda; a ogni spigolo
  l'angolo misurato fra i piani dei suoi due tratti si dà accanto a quello tracciato; lo spanciamento è la distanza
  dal piano di ogni tratto (nell'arco di un angolo, il più vicino dei due). L'asse di una torre lì non ha senso: senza
  quote è rifiutato con il motivo.
- **Due rilievi**: la superficie del modello dell'altro chunk sulla stessa griglia della faccia. La differenza viene
  scritta come raster (cm, positiva dove l'altro rilievo sta verso chi guarda), con la mediana e il 90° percentile del
  suo valore assoluto.

Nell'esempio:

| Misura | Plugin | Verità |
|---|---|---|
| strapiombo | 2,05°, verso chi guarda, azimut 180° | 2,00°, 180° |
| spanciamento, 99,5° percentile | 2,67 cm | 3,00 cm |
| carta dello spanciamento contro la verità (sulle pietre e sul pietrame, non nei giunti) | mediana −0,12 cm, p90 del valore assoluto 0,29 cm | |

<figure markdown="span">
  ![Lo spanciamento misurato e quello vero](../img/plugins/masonry/bulge.png)
  <figcaption>La carta dello spanciamento dell'esempio (a sinistra) e la verità (a destra). Nella carta misurata i
  giunti, arretrati di 1,5 cm, si vedono come la griglia blu.</figcaption>
</figure>

## Pietre e filari

**Trova le pietre...** mostra il prospetto della faccia e avvia sopra lo strumento Pietre del programma: SAM 2.1 a
tasselli, con la pietra più piccola e la più grande che indichi. Le pietre restano con il prospetto, come qualsiasi
pietra disegnata lì, quindi puoi correggerle a mano. **Misura le pietre** poi le legge:

- **per pietra**: larghezza e altezza (l'ingombro lungo `u` e `v`), area e ellisse equivalente (asse maggiore e
  minore, allungamento = maggiore / minore, orientamento dell'asse maggiore rispetto all'orizzontale della faccia). Dà
  anche la rettangolarità: l'area divisa per l'area del rettangolo minimo che la contiene;
- **quota di malta**: 1 − l'area delle pietre divisa per l'area del muro. L'area delle pietre è la loro unione: due
  contorni sovrapposti per più di metà sono la stessa pietra disegnata due volte (un secondo passaggio dello strumento
  Pietre, una correzione a mano) e contano una volta, tenendo il più recente; la sintesi dice quante sono state unite.
  Anche una pietra disegnata tutta dentro un'altra resta fuori e viene nominata. L'area del muro sono i limiti della
  faccia come sono ora, o un poligono che disegni sulla faccia con **Area del muro...**, tenuto per le volte
  successive;
- **filari**: ogni pietra unita alla vicina a destra con cui condivide almeno metà dell'altezza; le catene così fatte
  sono i filari, quindi un filare inclinato di qualche grado resta un filare. Due catene alla stessa quota e con la
  stessa pendenza, separate da un vuoto fino a tre larghezze di pietra (una pietra che SAM non ha visto, una buca
  pontaia, un rifacimento), sono un filare solo. Una catena è un filare se ha 3 pietre o più con i centri entro un
  quarto del suo spessore (rms) dalla retta che li attraversa. Ogni filare dà la quota media, il numero di pietre,
  lo spessore (l'altezza mediana delle sue pietre) e la pendenza.

Una pietra disegnata in più parti si misura sulla parte maggiore. Le pietre con il lato minore sotto quattro pixel del
prospetto della faccia (un frammento, una scheggia di SAM) restano fuori dalle misure e vengono nominate con la
posizione; si rifiuta solo una faccia in cui sono troppo piccole quasi tutte.

Le tabelle vengono scritte in `pietre.csv`, `filari.csv`, `pietre.xlsx` (fogli *Pietre*, *Filari*, *Sintesi*) e in un
GeoPackage (`pietre_misure`, nelle `(u, v)` della faccia e in 3D sul suo piano).

### Il tipo che le misure suggeriscono

La sintesi finisce con una riga che comincia con *"Le misure suggeriscono…"*. È un suggerimento, e dice i numeri che
lo sostengono:

| Parola | Regola |
|---|---|
| **a filari** | almeno il **70 %** delle pietre sta in filari di **3 pietre o più** inclinati meno di **2°** |
| **regolare** | lo spessore dei filari varia poco: deviazione mediana assoluta / mediana **< 20 %** (non valutabile con meno di due filari) |
| **a conci squadrati** | rettangolarità mediana delle pietre **> 0,8** |
| **allungati** | allungamento mediano delle pietre **2 o più** (si aggiunge alla parola precedente) |

I numeri si confrontano come la riga li mostra (20 % non è sotto il 20 %). Un filare inclinato di 2° o più resta un
filare, ma le sue pietre non contano come pietre in filari.

Le parole opposte sono *senza filari evidenti*, *irregolare* e *di pietre non squadrate*. Le regole non conoscono la
pietra, la lavorazione, il periodo o la tecnica costruttiva. Dicono com'è la forma delle cose sulla faccia, e il tipo
di muratura lo decidi tu.

Nell'esempio SAM ha trovato 57 pietre su 60:

| Misura | Plugin | Verità |
|---|---|---|
| pietre trovate / abbinate / in più | 57 / 54 / 3 | 60 |
| larghezza, altezza | mediana −0,6 cm e −0,5 cm, p90 del valore assoluto 1,4 cm e 1,3 cm; IoU mediana 0,93 | |
| filari e loro quote | 5: 0,177, 0,527, 0,878, 1,221, 1,573 m | 5: 0,175, 0,525, 0,875, 1,225, 1,575 m |
| quota di malta | 22,9 % | 12,2 % |
| tipo | *a filari, regolare, a conci squadrati* | |

La quota di malta segue le pietre che le dai. Sei pietre non sono state trovate, quasi tutte agli estremi della
faccia, dove l'ortofoto del prospetto ha dei vuoti. Inoltre i contorni trovati da SAM stanno circa mezzo centimetro
dentro le pietre. Tutte e due le cose fanno crescere la malta. Con le pietre disegnate o corrette a mano la misura
segue il disegno; nei test, su pietre disegnate, sta entro il 3 %.

<figure markdown="span">
  ![Le pietre trovate e quelle vere](../img/plugins/masonry/stones.jpg)
  <figcaption>Le pietre dell'esempio: contorni veri (azzurro) e quelli trovati da SAM 2.1 sul prospetto della faccia
  (giallo).</figcaption>
</figure>

### Corsi e giunti da un disegno classificato

Col programma **1.7.7 o successivo** (con un programma più vecchio il pulsante è nascosto), **Corsi e giunti da un
disegno classificato...** trasforma le linee disegnate sulla faccia in filari e pietre. Disegna i letti e i giunti sul
prospetto della faccia con gli strumenti di linea del programma, oppure dai un GeoPackage, GeoJSON o DXF già nelle
`(u, v)` della faccia. Il programma classifica le linee lungo l'orizzontale della faccia ([Un disegno classificato per
orientamento](../gui/drawing.md#un-disegno-classificato-per-orientamento)); il significato dei gruppi lo dà il plugin:

| Gruppo della classificazione | Nel muro |
|---|---|
| linee lungo l'asse | **letti**: i giunti orizzontali fra due filari |
| coppie lungo l'asse (due linee vicine, anche una fascia tracciata come poligono) | un **filare** di spessore noto: le sue due linee sono i letti sotto e sopra |
| linee di traverso | **giunti**: i giunti verticali fra due pietre di un filare |
| coppie di traverso | due giunti (un giunto largo disegnato sui due lati lascia fra le due linee una cella troppo stretta per essere una pietra) |
| altre direzioni | lasciate fuori, e contate |

Un filare sta fra un letto e il letto subito sopra, nel tratto che coprono tutti e due. Le sue pietre sono le celle
del filare divise dai giunti che ne coprono **almeno metà dell'altezza**; un giunto così vale per tutto il filare. Un
giunto alla fine di un filare lo chiude. Le celle più strette o più basse della **pietra più piccola** (5 cm) non sono
pietre. I contorni delle USM disegnate sulla faccia restano fuori, salvo che tu li spunti. Un giunto rettilineo
disegnato con una sola linea attraverso più filari li divide tutti.

Niente si scrive prima della **tavola di controllo**. Mostra le pietre proposte, numerate, i letti in blu, i giunti
che dividono un filare in arancione e quelli che non ne dividono nessuno tratteggiati in grigio, il nome di ogni filare
a sinistra, con la sintesi: filari, quota media, spessore e pietre. **Aggiungi le pietre** le accoda alle pietre della
faccia, le stesse che tiene lo strumento Pietre del programma: *Misura le pietre* le legge e puoi correggerle a mano.
Una pietra proposta che si sovrappone per più di metà a una pietra già sulla faccia viene saltata, e la tavola e la
barra di stato dicono quante: ripetere lo stesso disegno, o ridisegnarlo spostato di qualche millimetro, non aggiunge
nulla. La casella **Sostituisci le pietre della faccia** le mette al loro posto. L'aggiunta è un passo di *Modifica >
Annulla*, che rimette tutto l'elenco delle pietre della faccia com'era: anche le pietre corrette a mano dopo
l'importazione tornano indietro. Lanciata da uno script della console, l'importazione non fa un passo suo.

La tavola si scrive in `<dati del chunk>/masonry/<muro>/<faccia>/classificato/tavola_controllo.png`. Da riga di
comando `ppg plugin masonry classified` stampa filari e pietre (e scrive la tavola con `--plate`); senza `--accept`
non salva niente, e con `--accept` le pietre doppie vengono saltate allo stesso modo. Qui `--accept` non prende un
valore; per `usm` ne vuole uno (`all` o i numeri delle proposte): un `--accept` da solo lì è un errore, così nessun
rapporto viene accettato per sbaglio.

## Superficie netta

**Superficie netta...** (sezione *Superfici* del pannello; plugin successivo alla 0.3.1) dà, per i computi e il
restauro, la **superficie lorda** di ogni faccia del muro, l'area di **ogni apertura** e quello che resta: la
**superficie netta**, in metri quadrati, con le somme del muro quando ha più facce. La tabella si esporta con
**Esporta CSV...**; lì l'area di un'apertura è negativa, così le righe di una faccia sommate danno la netta.

**Superficie lorda.** Si misura sulla superficie di riferimento della faccia, **non su quella scabra delle pietre**: il
piano verticale della faccia, lo sviluppo del cilindro, il muro srotolato lungo la traccia. Una faccia inclinata vale
la sua proiezione su quel piano.

- Con un'area disegnata con **Area del muro...**, la lorda è quel poligono; un suo buco conta come apertura. Disegnala
  per misurare il muro com'era prima che cadesse la cima, o per lasciare fuori terreno, piante o un altro edificio.
- Senza un'area disegnata, è ciò che il modello copre sulla faccia: a ogni passo lungo il muro, dal punto più basso al
  più alto con il modello. **Dove manca la cima del muro, manca anche nella lorda.** I vuoti dentro il muro ne fanno
  parte. Un tratto senza modello a nessuna altezza resta fuori, e la tabella dice quanto è largo. Vi entra tutto ciò
  che sta nella fascia di profondità: il terreno al piede, una pianta, un muro dietro o davanti. Lo dice la riga della
  faccia, nella tabella e nel CSV, con i metri quadrati che stanno a più di 30 cm dalla superficie della faccia. Per il
  solo muro disegna l'area.

**Aperture.** Vengono da due parti:

- **Disegna apertura...** traccia sulla faccia il contorno di una porta, di una finestra o di un vano. Funziona con
  questo plugin da solo; *Togli l'apertura disegnata*, nella tabella, ne toglie una.
- le porte, le finestre e le altre aperture misurate da [Elementi architettonici](architecture.md) nello stesso chunk
  si trovano da sole, con l'arco che le chiude. Un'apertura è di una faccia quando il suo contorno esterno o interno
  sta sul muro misurato subito accanto a lei, quindi anche fra le lesene, oltre una risega o dove il muro è curvo. Una
  che è chiaramente di un altro muro, lasciato entrare dalla fascia di profondità, a più di mezzo metro da ciò che ha
  accanto, è elencata con la sua distanza e **non si sottrae**. La larghezza è quella del contorno più vicino, quindi una finestra
  strombata è più larga sulla faccia interna. Si leggono dal progetto: quel plugin può anche non essere installato.
  Con quel plugin da solo la superficie netta non c'è, perché non conosce facce di muro.

Un'apertura in parte fuori dal muro conta solo per la parte dentro. Dove due si sovrappongono (anche la stessa finestra
disegnata e misurata) la parte comune si sottrae **una volta sola**, con la prima. Le note della tabella dicono l'una
e l'altra cosa. Una porta che arriva a terra, senza modello sotto, va disegnata o misurata per far parte della lorda.

**Quando il chunk si sposta.** Le aperture e l'area disegnate restano con il loro posto sul muro: se il chunk viene
spostato o orientato di nuovo, e il prospetto ricostruito, vengono rimesse lì. Quando non si può - è cambiata la scala,
le foto sono state allineate di nuovo - l'apertura non si sottrae e la sua riga dice di ridisegnarla, e un'area
disegnata è rifiutata finché non la ridisegni. Un'apertura disegnata su una faccia è sempre di quella faccia: se il
chunk si è allontanato dal suo piano si sottrae lo stesso, con una nota. Un'area o un'apertura disegnata con una
versione precedente non ha un posto suo: si usa com'è, e la tabella lo dice.

**Le facce che si sovrappongono** (lo stesso lato costruito due volte, due tratti uno sopra l'altro) sono nominate con
i metri quadrati che hanno in comune: le somme del muro non cambiano, li contano due volte.

Le superfici si rifiutano quando il chunk **non ha una scala**, o quando la faccia è stata costruita prima che
cambiasse la georeferenziazione del chunk. Le aperture dell'altro plugin fatte prima di quel cambio non si sottraggono,
e la tabella le nomina. Si sottrae ogni apertura, anche piccola, e la superficie degli stipiti non si aggiunge: le regole diverse di
un prezzario si applicano a mano alla tabella. Senza un'area disegnata, il bordo del muro è noto a circa un pixel della
faccia. Le superfici si misurano di nuovo ogni volta e non restano nel progetto; ci restano solo le aperture disegnate.

## USM e rapporti

Disegna le unità sulla faccia con *Disegna US* del programma (`unita_tipo` USM) e compila i campi. **Proponi
rapporti...** legge la loro geometria sulla faccia (`v` verso l'alto) e propone:

| Rapporto | Regola |
|---|---|
| **si appoggia a** | un'unità sopra un'altra che la tocca per almeno il **20 %** della propria larghezza |
| **taglia** | un'unità il cui contorno interrompe un filare delle pietre di un'altra: la retta per i centri del filare, dentro l'altra unità, entra nella prima. Questa regola vuole le pietre misurate |
| **copre** | un'unità sopra un'altra (il suo punto più basso non sotto la sommità dell'altra) che ne segue almeno il 90 % della sommità e la copre per tutta la larghezza |
| **riempie** | un'unità racchiusa da un'altra: dentro di essa, con l'altra che ne segue almeno il 90 % del contorno - un'apertura o una lacuna tamponata in un muro. Il muro intorno non riceve altri rapporti con essa |

Per una coppia si propone il rapporto più forte: *riempie*, poi *taglia*, poi *copre*, poi *si appoggia a*. Ognuno
viene con la sua evidenza, per esempio *"USM 13 sta sopra USM 11, ne segue la sommità per il 100 % e lo copre per
tutta la larghezza"*. Il contatto di *si appoggia a* si misura dentro la larghezza dell'altra unità.

Le regole leggono forme sulla faccia. Non distinguono un taglio da un giunto dritto dove un'unità si appoggia a
un'altra, né il taglio di un'apertura tamponata dall'apertura stessa: il taglio, quando lo vedi, è un'unità a sé che
disegni.

La finestra mostra le proposte **senza spunta**. Si tengono solo quelle che spunti, e **niente viene scritto senza la
tua verifica**. **Salva in PyArchInit** poi, attraverso il bridge del programma:

- crea le schede US delle unità che non ce l'hanno (con i campi disegnati);
- aggiunge i rapporti nei due sensi nel formato di PyArchInit, per esempio `[['Si appoggia a', '1', '1', 'Sito']]`
  con il suo inverso *Gli si appoggia*;
- registra i disegni della faccia (DXF e SVG del programma) come media collegati a quelle schede.

Salvare di nuovo non scrive niente due volte.

Nell'esempio le due unità, il muro a filari e il pietrame steso su tutta la sua sommità, hanno dato la proposta
attesa: *USM 2 copre USM 1*.

## Uscite

- **Tavola...**: SVG e PDF alla scala normalizzata più dettagliata in cui la faccia sta in un foglio A3 (o alla scala
  che scegli). Mostra ortofoto, pietre, filari, USM con il numero, linee delle sezioni e quote, con le curve dello
  spanciamento (lisciate su 5 cm) se le vuoi: lo spanciamento è disegnato al 45 % sopra l'ortofoto e il passo delle
  curve è scelto perché ci siano al massimo 12 livelli nel suo intervallo (la legenda dice il passo). Si numerano solo
  i filari veri. Ha la barra di scala e il cartiglio con faccia, muro, scala, data e
  misure.
- **Esporta tutto...**, in una sola cartella:
  - la tavola;
  - `_muratura.dxf`, con i layer **PIETRE, CORSI, USM, SEZIONI, BORDO, QUOTE** nei metri `(u, v)` della faccia;
  - l'esportazione dei disegni della faccia fatta dal programma (DXF, SVG, PNG, il GeoPackage spiegato e quello in 3D),
    con la tabella `pietre_misure` aggiunta accanto a `pietre`;
  - le tabelle CSV ed Excel, le sezioni, il raster dello spanciamento, i confronti e il JSON del muro.
- **IFC del muro...**: IFC 4.3, scritto dal programma (il sito e la georeferenziazione del progetto; IFC4 con un
  programma più vecchio della 2.2.0):
  - un **`IfcWall`** il cui solido è il contorno di una faccia (l'area del muro disegnata, altrimenti i suoi limiti)
    estruso dentro il muro. Due facce piane sono le due parti di un muro se guardano in versi opposti entro **15°**,
    stanno a meno di **3 m** e hanno il muro in mezzo: la sezione del modello a metà altezza, fra le due superfici a
    quella quota, non deve incontrare altro che loro (un muro interno, un corridoio, la camera d'aria di un muro doppio
    rifiutano la coppia; senza modello decidono le prime due regole). Lo spessore è allora **misurato** fra le due
    superfici, anche su un muro inclinato o spanciato. Ogni altra faccia - un muro rilevato da una parte sola, i lati
    di una torre o di una stessa sezione poligonale (i lati opposti non sono mai le due facce di un muro) - fa un
    `IfcWall` suo con lo spessore che indichi; senza, si nominano le facce che lo richiedono. Dalla 0.2.0 due facce,
    per essere abbinate, devono anche **correre una accanto all'altra**, e si prende la più vicina;
  - su una **faccia lungo un muro tracciato**, **un `IfcWall` per tratto**, tagliato agli angoli della traccia e
    unito da `IfcRelConnectsPathElements`. Le lastre non sono tagliate a 45°: in un angolo convesso due lastre
    condividono un quadrato dello spessore, in uno rientrante quel quadrato manca. Lo spessore è quello indicato, o
    misurato tratto per tratto contro la faccia più vicina rivolta all'opposto che corre accanto al tratto;
  - **`PyArchInit_Masonry`**: strapiombo, p90 dello spanciamento, pietre, filari, quota di malta, la riga del
    tipo, i conteggi, lo spessore e la sua origine;
  - le USM come **`IfcBuildingElementPart`** (USERDEFINED, "USM") del muro, con `PyArchInit_US` (il GlobalId è
    sempre quello della suite; il `node_uuid` della scheda PyArchInit, quando il programma ce l'ha, è la proprietà
    `NodeUUID`), e i rapporti accettati come `IfcRelConnectsElements`, ognuno scritto una volta con un GlobalId
    stabile.

  L'IFC dell'esempio passa `ifcopenshell.validate` senza errori.

  **Nell'IFC del progetto** (0.3.0, programma 2.2.0): ogni muro del chunk entra in *File > Esporta > IFC del progetto
  (IFC 4.3)* (`ppg ifc-project`), nell'`IfcBuilding` *Strutture* (un edificio o una torre in uno suo), con gli stessi
  GlobalId del file del muro. Le lastre sono registrate come muri: i degradi di Conservazione vi aderiscono e le porte
  e finestre di Elementi architettonici le forano. Le parti USM stanno per le loro unità (il programma non ne scrive il
  proxy). Un muro rilevato da una parte sola usa lo spessore dato all'ultimo *IFC del muro...*; senza, resta fuori e il
  resoconto lo dice. I property set ora si chiamano `PyArchInit_Masonry` e `PyArchInit_US` (`Pset_` è riservato a
  buildingSMART): un abaco costruito sui file vecchi vuole i nomi nuovi.
- **Apri la faccia in QGIS**: un progetto QGIS nelle coordinate della faccia (spiegata). Contiene l'ortofoto, lo
  spanciamento con una scala divergente, i disegni e le pietre con le misure. Anche il progetto QGIS della pianta
  riceve le misure delle pietre, in 3D sul piano della faccia.
- *File > Esporta > Dai plugin*: **Muro (IFC)** e **Tavola della faccia (PDF)**. L'esportazione IFC non può chiedere uno
  spessore: un muro il cui spessore non è misurato fra due facce lì viene rifiutato, e *IFC del muro...* nel pannello
  lo chiede.

Il plugin scrive solo in `<dati del chunk>/masonry/<muro>/<faccia>/` e nelle cartelle che scegli. I prospetti e i
disegni del programma non cambiano formato.

## Riga di comando

```
ppg plugin masonry face PROGETTO "Muro nord" --line X1,Y1,X2,Y2 [--side X,Y] [--resolution 0.004]
ppg plugin masonry face PROGETTO Torre --kind tower --slice 314.0 [--inside]      # oppure --circle X1,Y1,X2,Y2,X3,Y3
ppg plugin masonry face PROGETTO Torre --kind tower --polygon 314.0 [--min-side 0.5]
ppg plugin masonry face PROGETTO "Recinto" --trace X1,Y1,X2,Y2,X3,Y3 [--side left|right] [--no-snap]   # programma 2.0.0
ppg plugin masonry shape PROGETTO "Muro nord" [FACCIA] [--sections Z1,Z2 --stations U1,U2] [--compare CHUNK]
ppg plugin masonry shape PROGETTO Torre --axis [--heights Z1,Z2,Z3]
ppg plugin masonry stones PROGETTO "Muro nord" [FACCIA] [--region "POLYGON((u v, ...))"] [--export CARTELLA]
ppg plugin masonry classified PROGETTO "Muro nord" [FACCIA] [--file DISEGNO] [--plate tavola.png] [--accept [--replace]]
    [--joint-cover 0.5] [--min-stone 0.05] [--pair-isolation 1.5] [--with-units] [--param CHIAVE=VALORE ...]
ppg plugin masonry area PROGETTO "Muro nord" [FACCIA] [--out superfici.csv] [--json]
    [--opening "POLYGON((u v, ...))" [--name Finestra]] [--remove-opening NOME]
ppg plugin masonry usm PROGETTO "Muro nord" [FACCIA] [--accept all|1,3] [--write --config config.cfg]
ppg plugin masonry plate|export PROGETTO "Muro nord" [FACCIA] --out CARTELLA [--scale 20]
ppg plugin masonry ifc PROGETTO "Muro nord" --out muro.ifc [--thickness 0.6]
ppg plugin masonry list|remove PROGETTO ["Muro nord" [FACCIA]] [--elevations]
```

## Limiti

- La **forma** si misura sul prospetto della faccia alla sua risoluzione, dentro la sua fascia di profondità. Un muro
  che strapiomba fuori dalla fascia viene tagliato, e la sintesi lo dice.
- I **filari** sono catene di pietre affiancate. Dove le pietre di due filari si sovrappongono per metà dell'altezza
  (un'apparecchiatura irregolare) possono unirsi in una catena sola, che poi non supera la prova del filare.
- La **quota di malta** e il **tipo** dipendono dalle pietre disegnate. Le pietre mancanti, agli estremi di una
  faccia o dove l'ortofoto ha dei vuoti, alzano la quota di malta.
- La regola **taglia** vuole le pietre misurate e un filare interrotto. Un taglio che corre lungo un filare senza
  interromperlo non viene trovato.
- Il **muro IFC** è un prisma: il contorno di una faccia estruso attraverso il muro. Strapiombo e spanciamento stanno
  nel suo Pset, non nella sua forma. La faccia sviluppata di una torre tonda non diventa una lastra IFC. Su un muro
  tracciato in pianta l'IFC ha una lastra per tratto, senza taglio a 45° agli angoli.
- Una seconda superficie, dietro la faccia o davanti, si mette da parte se sta a più di 10 cm dalla faccia e prende
  meno celle di lei; un arretramento minore fa parte della faccia e si vede nello spanciamento, e un ostacolo che
  copre più celle del muro diventa lui la faccia: disegna la faccia intorno.
- Due archi che stanno sullo stesso cerchio non si distinguono per geometria: una struttura che condivide il cerchio
  dell'anello (un tratto crollato, un muro posteriore sulla stessa linea) conta come anello nel cerchio e nell'arco
  coperto. Vi si unisce anche una curva del terreno che corre lungo l'anello dentro la sua fascia (una terrazza, un
  piede più largo): è la stessa geometria di una torre a scarpa, quindi il raggio a livello del suolo può essere
  quello della terrazza. Taglia sopra il terreno e il crollo.
- Due facce si accoppiano in un muro IFC solo dove il modello fra loro è pieno a metà altezza. Una faccia non ancora
  misurata prende la superficie dal rilievo del prospetto; dove il rilievo non ha un valore nel punto campionato si
  usa il piano della faccia, e un muro a scarpa molto inclinato può venire rifiutato finché non ci lanci **Forma**.
- Non previsti nella 0.1.0: USM automatiche, disegno dei giunti di malta, datazione, analisi strutturale, solidi 3D
  delle pietre, volte e tetti (vedi [Elementi architettonici](architecture.md)).
