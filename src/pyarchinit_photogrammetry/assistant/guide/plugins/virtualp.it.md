# VirtualP: presentare lo scavo dal vivo

VirtualP prende le unità del tuo progetto e ne fa una presentazione che si apre nel browser: la ricostruzione sta
accanto a te, la indichi con le mani davanti alla webcam, la smonti e la ricostruisci per fasi, apri foto, video e
documenti delle US, aggiungi mappe, linee del tempo, grafici e confronti, e puoi parlarne con **Jarvis**, un
assistente vocale.

![La presentazione di una torre d'esempio, smontata per periodi](../img/plugins/virtualp/show.jpg)

Questa pagina descrive VirtualP 0.5.0. Le schermate vengono dalla torre d'esempio (inventata), con in più qualche
scena di prova.

## Cosa serve

- pyarchinit-photogrammetry 2.5.7 o successivo, con il plugin **VirtualP** [installato](guides.md#install).
- I volumi delle US (pannello **Proxy US**). Con un database PyArchInit collegato arrivano anche schede, fasi,
  rapporti e le foto allegate (le prime quattro di ogni unità).
- Un browser (Chrome consigliato), la webcam per le mani, il microfono per la voce.
- Per le mappe e le ricerche: internet.
- Per Jarvis: una chiave OpenAI, a pagamento.

## Preparare e presentare

1. Crea i volumi delle US con **Proxy US** e salva il progetto.
2. **Plugin > VirtualP > Presenta in VirtualP**: si apre il costruttore.
3. Ordina le scene, aggiungine di nuove, allega foto, video e PDF alle unità.
4. Premi **Presenta** e consenti la webcam. **Prova con il mouse** funziona senza.

![Il costruttore: le scene a sinistra, l'anteprima al centro, le scelte della scena a destra](../img/plugins/virtualp/builder.jpg)

Con **Apri l'esempio** provi tutto su una torre inventata. La voce con le frasi fisse (senza OpenAI) richiede un
modello da scaricare una volta: **Scarica la voce** (47 MB).

Se il chunk ha un modello, arriva anche la parte intorno alle unità, texturizzata e ferma: è lo stato di fatto. Il
rilievo texturizzato richiede Open3D: l'applicazione impacchettata ce l'ha, con `pip` si installa
`pyarchinit-photogrammetry[mesh]`.

## Le scene

Il modello del progetto è una scena. Nel costruttore si aggiungono slide di testo o immagini grandi, schermate
intorno a te, video, confronti, linee del tempo, grafici, piante per fasi, mappe, un modello 3D da un file (GLB,
glTF, OBJ, STL, PLY, FBX) o da una cartella, e si importano PowerPoint e PDF. Per cominciare ci sono sei bozze.

### Piante per fasi

Si aggiungono i poligoni GeoJSON delle US, o un'immagine per fase. In presentazione si sceglie la fase o si vedono
tutte.

![La pianta per fasi, con i pulsanti dei periodi](../img/plugins/virtualp/plan.jpg)

### Mappe

Una scena **Mappa** scende dalla regione al luogo, con rilievo ed edifici. Può portare i dintorni con foto e testo,
un'ortofoto (GeoTIFF o immagine) e il modello 3D posato al suo posto. **Più vicino**, **Più lontano**, **Intorno**
(`I`) e **Satellite** la muovono.

![La mappa arrivata sul centro storico di San Gimignano](../img/plugins/virtualp/map.jpg)

### Grafici e linee del tempo

Il grafico nasce da una tabella scritta a mano, incollata da Excel o presa da un CSV; **Tabella** mostra i numeri.
La linea del tempo ha eventi con data, testo e foto, che si sfogliano uno alla volta.

![Un grafico a colonne con numeri di esempio](../img/plugins/virtualp/chart.jpg)

### Confronto prima e dopo

Due immagini sovrapposte: si trascina il cursore, o si pizzica, per scoprire l'una o l'altra.

![Due viste della torre d'esempio con il cursore a metà](../img/plugins/virtualp/compare.jpg)

### La raccolta

In **Aspetto** si mettono foto, reperti, piante, persone e PDF che non diventano slide: li chiedi a Jarvis mentre
presenti.

## Il modello in presentazione

- **Smonta** e **Ricostruisci**, per periodi quando ce n'è più di uno.
- **Entra** (o `E`): si cammina fra le stanze con il palmo, si cambia piano con la mano piatta.
- **Misura** (o `L`): due punti, un'area a punti, un pezzo o tutto il modello. Se il modello non è in metri, nel
  costruttore scrivi quanto vale una sua unità.
- **Materiali veri** (nel costruttore): le texture invece dell'ologramma. Se ci sono sia i resti sia i pezzi
  ricostruiti, si passa da **Insieme** a **Com'è oggi** a **Ricostruita**; smontando si solleva la ricostruzione e i
  resti stanno fermi.
- **Foto, video, PDF**: dalla scheda di un'unità si aprono tenendo il dito sulla miniatura (o `M`). Il video si
  ferma e riparte, il PDF va alla pagina che vuoi.
- **Lettura ad alta voce**: con un PDF aperto **Leggi** (o `L`) legge il capoverso scelto, o la pagina, con una voce
  italiana del computer; il testo non esce da lì.

## Le mani

| Gesto | Cosa fa |
|---|---|
| Indice | evidenzia un'unità |
| Indice e medio | ne mostrano la scheda; di nuovo, sullo stesso pezzo o nel vuoto, la chiudono |
| Chiudere la mano sul pezzo indicato (pizzico o pugno) | lo prende; aprendola si lascia |
| Mano aperta che torce su se stessa, come avvitando | gira il modello |
| Pugno chiuso, senza aver indicato un pezzo | tiene il modello: torcendo o spostando di lato gira, piegando il polso o alzando e abbassando si inclina |
| Due indici che si allontanano / avvicinano | smonta / rimonta, seguendo le dita |
| Due mani chiuse, a pugno o in pizzico | ingrandiscono o rimpiccioliscono; spostate insieme, muovono tutto |
| Dito fermo su un pulsante | lo preme |
| Mano aperta e ferma | riposo: non fa niente |

Ricostruzione e viste dall'alto o dal basso si chiamano con i pulsanti o a voce. Da **Aspetto** si può scegliere
**Solo indicare** o **Indicare e girare**.

### Tu sullo schermo

**Tu in piccolo** (`N`, o «mettimi in piccolo») ti porta in basso a destra, dentro un cerchio di luce; ancora una
volta («nascondimi») sparisci, poi torni («figura intera»). Le mani lavorano sempre a tutto schermo. Mentre Jarvis
spiega ti fai piccolo da solo e poi torni. Come cominciare si sceglie in **Aspetto**, alla voce **Quanto ti si
vede**.

### Voce fissa, mouse e tasti

**Cosa dire** (`D`) mostra le frasi che valgono in quel momento, per esempio «smonta», «ricostruisci», «vista
dall'alto», «unità sette», «azzera». Con il mouse: passare sopra indica, il clic è il pizzico, la rotella ingrandisce.
Tasti: `S` smonta, `C` ricostruisce, `R` azzera, `G` gira, `H` nasconde i pulsanti, `F` schermo intero, `Esc`
indietro.

## Jarvis: parlare con la presentazione

### La chiave OpenAI

Jarvis usa la stessa chiave dell'assistente del programma. Nel pannello **Assistente** scegli un modello OpenAI,
incolla la chiave e salva: resta nel portachiavi del computer. La pagina del browser non la vede mai.

### Accenderlo

Nella presentazione premi **Jarvis**. La prima volta un avviso spiega cosa viene mandato a OpenAI: premi ancora per
avviarlo. Le scelte stanno in **Opzioni**, sopra il pulsante.

![Le opzioni di Jarvis: microfono, voce, lingua ed esecuzione](../img/plugins/virtualp/options.jpg)

- **Microfono: a tasto**: tieni premuto `J`, il pulsante col mouse o il dito sopra, e rilascia quando hai finito.
  **Microfono: sempre**: capisce da solo quando hai finito; in una sala affollata meglio il tasto.
- **Voce**: completa, economica o **conversazione continua** (GPT-Live). Nella conversazione continua il microfono è
  sempre aperto, si può interrompere parlando e si sceglie la voce; costa di più.
- **Lingua delle risposte**: italiano, inglese, spagnolo, francese, tedesco o arabo, qualunque lingua tu parli.
- **Esegue subito** o **Chiede conferma** (vedi sotto).

### Cosa chiedergli

Conosce tutta la presentazione, non solo la scena aperta, e se serve guarda lo schermo.

- «Mostrami l'US 7 e dimmi cosa copre», «smonta la torre», «apri la foto del focolare», «vai a pagina tre».
- «Ci sono problemi nel progetto?»: controlla allineamento, marker, DEM, nuvole e modello e propone soluzioni.
- «Portaci dalla Toscana a San Gimignano»: apre la mappa e scende tappa per tappa.
- «Cerca sul web…», «mostrami immagini di…»: risposte con le fonti, immagini da Wikimedia Commons con autore e
  licenza.
- «Quanti vasi ci sono nell'US 12?»: interroga in sola lettura il database PyArchInit collegato; i dati personali
  degli inventari restano fuori.
- «Fai una visita guidata di tre minuti»: racconta lui, muovendo scene e modello. «Ferma la visita», `Esc` o una
  freccia la interrompono. Gli **Appunti per Jarvis** di una scena, scritti nel costruttore, non si vedono: li usa
  per raccontarla.
- «Traduci in inglese» (`U`): sottotitoli per il pubblico straniero mentre parli, anche con la voce.
- Nel costruttore: «aggiungi una slide sulla fondazione», «metti una mappa dall'Umbria ad Assisi», «annulla».

Controlla quello che dice e quello che trova: è un modello linguistico e può sbagliare.

### Fargli fare qualcosa

Con il progetto aperto nel programma può mostrare le viste, selezionare foto, disegnare le pietre, ricostruire DEM,
ortofoto, nuvole o modello, segmentare le US, esportare, eseguire uno script e salvare.

![La scheda di conferma, con il codice di uno script](../img/plugins/virtualp/card.png)

- **Quello che chiedi viene eseguito subito** (**Esegue subito**). Premendo il pulsante diventa **Chiede conferma**:
  allora ciò che modifica il progetto aspetta la scheda, col mouse, col dito o con `Invio`; `Esc` rifiuta.
- **Uno script** scritto dal modello si conferma sempre, col mouse o la tastiera. Leggilo: gira con tutti i tuoi
  permessi.
- Quello che il programma sa annullare si annulla da **Modifica > Annulla**. Le finestre per scegliere dove salvare i
  file si aprono nel programma.

### Foto e registrazioni

**Foto** e **Registra** salvano immagini e filmati, con la tua voce e quella di Jarvis, nella cartella
`virtualp/registrazioni` del progetto. Il browser cattura solo dopo un clic o un tasto: se lo chiedi a voce compare
**Avvia**. Quando il browser lo chiede, scegli la scheda della presentazione. Nell'audio non ci sono i suoni dei
video e della lettura ad alta voce. Puoi anche chiedergli una foto della vista aperta nel programma.

## Cosa esce dal computer, e quanto costa

Il server del plugin risponde solo al tuo computer. Senza Jarvis, webcam e microfono sono elaborati lì.

- **Con Jarvis acceso** vanno a OpenAI l'audio della stanza, i testi della presentazione, la schermata quando la
  guarda e ciò che legge del progetto e del database, così com'è: nomi, testi, documenti, coordinate, nomi dei file.
  Con la traduzione accesa, anche la tua voce mentre parli al pubblico. Si paga a consumo sulla tua chiave. Si spegne
  dopo cinque minuti di silenzio, dieci nella conversazione continua.
- **Mappe e ricerche** partono solo quando le usi, e i servizi vedono il tuo indirizzo di rete e ciò che chiedi:
  OpenStreetMap (nomi dei luoghi), OpenFreeMap, Mapterhorn ed EOX (mappa, rilievo, satellite), Wikipedia e Wikimedia
  Commons. Il satellite EOxCloudless è **solo per usi non commerciali**. Lascia visibili le fonti sulla mappa.

## Se qualcosa non va

- **Jarvis non compare o dice di aprire la presentazione dal programma**: aprila da **Plugin > VirtualP**, non da un
  indirizzo salvato.
- **Manca la chiave / OpenAI la rifiuta**: registrala di nuovo nel pannello Assistente.
- **Le mani non rispondono**: controlla il permesso della fotocamera nel browser; mouse e tasti funzionano.
