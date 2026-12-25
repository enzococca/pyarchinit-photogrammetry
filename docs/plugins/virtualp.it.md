# VirtualP: presentare lo scavo dal vivo

VirtualP prende le unità del tuo progetto e ne fa una presentazione che si apre nel browser: la ricostruzione sta
accanto a te, la indichi con le mani davanti alla webcam, la smonti e la ricostruisci per fasi, apri foto, video e
documenti delle US, e puoi parlarne con **Jarvis**, un assistente vocale.

![La presentazione di una torre d'esempio, con i comandi di Jarvis a destra](../img/plugins/virtualp/show.png)

## Cosa serve

- pyarchinit-photogrammetry 2.5.7 o successivo, con il plugin **VirtualP** [installato](guides.md#install).
- I volumi delle US (pannello **Proxy US**). Con un database PyArchInit collegato arrivano anche schede, fasi,
  rapporti e le foto allegate.
- Un browser (Chrome consigliato), la webcam per le mani, il microfono per la voce.
- Per Jarvis: una chiave OpenAI, a pagamento.

## Preparare e presentare

1. Crea i volumi delle US con **Proxy US** e salva il progetto.
2. **Plugin > VirtualP > Presenta in VirtualP**: si apre il costruttore, dove ordini le scene, aggiungi piante per
   fase (poligoni GeoJSON o un'immagine per fase) e alleghi foto, video e PDF alle unità.
3. Premi **Presenta** e consenti la webcam. **Prova con il mouse** funziona senza.

Con **Apri l'esempio** provi tutto su una torre inventata. La voce con le frasi fisse (senza OpenAI) richiede un
modello da scaricare una volta: **Scarica la voce** (47 MB).

## Le mani

| Gesto | Cosa fa |
|---|---|
| Indice | evidenzia un'unità |
| Indice e medio | ne mostrano la scheda |
| Pollice e indice uniti | la spostano |
| Quattro dita di lato, pollice chiuso | girano il modello |
| Palmo verso la webcam | sposta tutto |
| Pugno tenuto chiuso | ricostruisce per fasi |
| Pugno che si apre | smonta, per periodi se sono più di uno |
| Due indici che si allontanano | smonta, seguendo le dita |
| Due pizzichi | ingrandiscono e rimpiccioliscono |
| Dito fermo su un pulsante | lo preme |

«Entra» (o `E`) porta dentro il modello. «Cosa dire» (`D`) mostra le frasi che valgono in quel momento.
Tasti: `S` smonta, `C` ricostruisce, `R` azzera, `H` nasconde i pulsanti, `F` schermo intero, `Esc` indietro.

## Jarvis: parlare con la presentazione

### La chiave OpenAI

Jarvis usa la stessa chiave dell'assistente del programma. Nel pannello **Assistente** scegli un modello OpenAI,
incolla la chiave e salva: resta nel portachiavi del computer. La pagina del browser non la vede mai.

### Accenderlo

Nella presentazione premi **Jarvis**. La prima volta un avviso spiega cosa viene mandato a OpenAI: premi ancora
per avviarlo.

- **Microfono: a tasto**: tieni premuto `J`, oppure il pulsante **Tieni per parlare** col mouse o col dito, e
  rilascia quando hai finito.
- **Microfono: sempre**: parli e lui capisce quando hai finito. Comodo da soli o in cuffia; in una sala affollata
  meglio il tasto.
- **Lingua delle risposte**: il pulsante **Risponde in ...** (italiano, inglese, spagnolo, francese, tedesco,
  arabo): risponde in quella qualunque lingua tu parli.
- **Voce completa** o **economica**: si sceglie prima di avviarlo.

### Cosa chiedergli

- «Mostrami l'US 7 e dimmi cosa copre», «smonta la torre», «fai vedere solo la seconda fase»,
  «apri la foto del focolare», «vai a pagina tre e riassumila».
- «Ci sono problemi nel progetto?»: controlla allineamento, marker, DEM, nuvole e modello e propone soluzioni.

Controlla quello che dice: è un modello linguistico e può sbagliare.

### Fargli fare qualcosa

Con il progetto aperto nel programma può mostrare le viste, selezionare foto, disegnare le pietre, ricostruire
DEM, ortofoto, nuvole o modello, segmentare le US, esportare, eseguire uno script e salvare.

![La scheda di conferma, con il codice di uno script](../img/plugins/virtualp/card.png)

- **Quello che chiedi viene eseguito subito** (pulsante **Esegue subito**). Premendolo diventa **Chiede conferma**:
  allora ciò che modifica il progetto aspetta la scheda, col mouse, col dito o con `Invio`; `Esc` rifiuta.
- **Uno script** scritto dal modello si conferma sempre, col mouse o la tastiera. Leggilo: gira con tutti i tuoi permessi.
- Quello che il programma sa annullare si annulla da **Modifica > Annulla**. Le finestre per scegliere dove salvare
  i file si aprono nel programma.

### Foto e registrazioni

**Foto** e **Registra** salvano immagini e filmati, con la tua voce e quella di Jarvis, nella cartella
`virtualp/registrazioni` del progetto. Il browser cattura solo dopo un clic o un tasto: se lo chiedi a voce compare
**Avvia**. Quando il browser lo chiede, scegli la scheda della presentazione. Nell'audio non ci sono i suoni dei
video. Puoi anche chiedergli una foto della vista aperta nel programma.

### Cosa esce dal computer, e quanto costa

Mentre Jarvis è acceso vanno a OpenAI l'audio della stanza e quello che legge del progetto, così com'è: nomi,
testi, documenti, coordinate, nomi dei file. Si paga a consumo sulla tua chiave. Si spegne dopo cinque minuti di
silenzio. Senza Jarvis, webcam e microfono sono elaborati solo sul tuo computer.

## Se qualcosa non va

- **Jarvis non compare o dice di aprire la presentazione dal programma**: aprila da **Plugin > VirtualP**, non da
  un indirizzo salvato.
- **Manca la chiave / OpenAI la rifiuta**: registrala di nuovo nel pannello Assistente.
- **Le mani non rispondono**: controlla il permesso della fotocamera nel browser; mouse e tasti funzionano.
