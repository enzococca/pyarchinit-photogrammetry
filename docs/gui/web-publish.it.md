# Pubblicare il sito web di un rilievo

Il pannello **Pubblica sul web** costruisce il sito di un rilievo come cartella (vedi
[Esportazioni e rapporti](exports.it.md#sito-web-pubblica-sul-web)). Il passo 4, **Pubblica**, mette quella cartella su
**Cloudflare**, gratis, con il tuo account Cloudflare; la cartella può anche andare a mano su qualsiasi altro hosting
statico (in fondo a questa pagina).

**Video** - *Dal rilievo a una ricostruzione sul web* (1:36) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-reconstruction-web.jpg" src="https://ppg-video.pyarchinit.com/cross-reconstruction-web.mp4" width="100%"></video>

Il programma non chiede, non legge e non conserva mai password, token o chiavi: esegue **wrangler**, il programma a
riga di comando di Cloudflare, che installi tu e con cui fai tu l'accesso. Legge solo quello che wrangler risponde, e
quello che ne mostra o ne conserva è ripulito da tutto ciò che somiglia a un token, a un identificativo di account o a
un indirizzo e-mail. Il progetto conserva solo l'indirizzo del sito, il nome del progetto Cloudflare e del bucket, e la
data.

## Che cosa è gratuito (letto sulla documentazione di Cloudflare il 14 novembre 2026)

| Servizio | Piano gratuito | Fonte |
|---|---|---|
| **Pages**: file per sito | 20.000 (100.000 nei piani a pagamento) | [Limiti di Pages](https://developers.cloudflare.com/pages/platform/limits/) |
| **Pages**: dimensione di un file | 25 MiB | stessa pagina |
| **Pages**: richieste e traffico di un sito statico | gratuiti e illimitati | [Prezzi di Pages](https://developers.cloudflare.com/pages/functions/pricing/) |
| **Pages**: progetti per account | 100 | Limiti di Pages |
| **Pages**: richieste per intervalli (range) | risponde con il file intero (`200`), non a pezzi | [Serving Pages](https://developers.cloudflare.com/pages/configuration/serving-pages/) |
| **R2**: spazio | 10 GB-mese al mese (Standard storage) | [Prezzi di R2](https://developers.cloudflare.com/r2/pricing/) |
| **R2**: scritture (Classe A: invio, elenco, regola CORS) | 1 milione al mese | stessa pagina |
| **R2**: letture (Classe B: scaricamento, head) | 10 milioni al mese | stessa pagina |
| **R2**: traffico in uscita (egress) | gratuito | stessa pagina |
| **R2**: un invio con wrangler | fino a 315 MB | [Caricare oggetti](https://developers.cloudflare.com/r2/objects/upload-objects/) |
| **R2**: indirizzo pubblico `r2.dev` | limitato, solo "for development purposes"; niente cache né Access | [Bucket pubblici](https://developers.cloudflare.com/r2/buckets/public-buckets/) |

R2 va attivato una volta sull'account ("R2 subscription", un checkout nella dashboard); le pagine di R2 non dicono se
viene chiesto un metodo di pagamento quando l'uso resta nella quota gratuita: aspettati che la dashboard lo chieda.
I Workers static assets hanno gli stessi limiti di Pages (20.000 file, 25 MiB per file); Pages non è deprecato e
`wrangler pages deploy` pubblica una cartella senza file di configurazione, per questo il programma usa Pages.

Un singolo file oltre 315 MB non va su R2 con wrangler: in un grande rilievo da drone è l'ortofoto. Costruisci di
nuovo il sito con un'ortofoto più grossolana - **Risoluzione dell'ortofoto** tra le opzioni avanzate del pannello, o
`ppg web build ... --ortho-resolution 0.022` - che fa la media di un numero intero di pixel (2,2 cm da 1,1 cm: quattro
volte più piccola); il modello 3D e il DEM restano dettagliati.

**Dove vanno i file.** Con **Automatico** (predefinito) tutto il sito va su Pages quando ogni file sta entro 25 MiB e i
file sono al massimo 20.000 - di solito è così per uno scavo normale con la dimensione predefinita di 500 MB.
Altrimenti la pagina (`index.html`, `site.json`, `app/` e i file della [pagina
iniziale](#la-pagina-iniziale-del-sito)) va su Pages e la cartella `data/` (ortofoto, DEM, modello,
nuvola) in un **bucket R2**, che serve i file a pezzi: il visualizzatore legge i raster grandi un pezzo alla volta. Su
Pages da solo il visualizzatore prende ogni raster intero (fino a 50 MB per file, il suo limite): funziona, si apre solo
più lentamente.

## La prima volta, passo per passo

1. **Un account Cloudflare**: iscriviti gratis su <https://dash.cloudflare.com/sign-up>.
2. **Node.js**: installalo da <https://nodejs.org> (la versione LTS).
3. **wrangler**: in un terminale (*Terminale* su macOS, *PowerShell* su Windows):

        npm install -g wrangler

   Il programma non lo installa mai da solo. Cerca `wrangler` nel PATH e nelle cartelle solite di Node (Homebrew,
   `~/.npm-global/bin`, nvm, Volta), poi `npx --no wrangler` (che non scarica mai nulla).
4. **Fai l'accesso**, una volta. Dalla 1.10.1 il modo più semplice è il programma stesso: premi **Controlla** nel
   passo 4 e, quando dice che wrangler non ha l'accesso, premi **Accedi a Cloudflare** (qui sotto). Oppure nello
   stesso terminale:

        wrangler login

   Quando wrangler non è installato ma `npx` lo trova (sta solo nella cache di npx), `wrangler` da solo risponde
   *command not found*: scrivi invece `npx wrangler login`. Il pannello e `ppg web publish cloudflare` scrivono il
   comando come lo puoi digitare, da quello che hanno trovato. Il browser si apre su Cloudflare: autorizza wrangler.
   Le credenziali restano a wrangler; il programma non le vede.
5. Nel programma: costruisci il sito (passi 1-2 del pannello), poi nel passo 4 scrivi il nome del **Progetto Pages**
   (lettere minuscole, cifre, trattini; il sito sarà su `https://<nome>.pages.dev`; Cloudflare aggiunge un suffisso se
   il nome è già preso, e il pannello mostra l'indirizzo che assegna).
6. Premi **Controlla**: il pannello trova wrangler, guarda se hai fatto l'accesso (`wrangler whoami`) e mostra il
   **piano**: quanti file e MB vanno su Pages e su R2, ogni limite gratuito con *entro* o *oltre*, che cosa diventa
   pubblico, gli avvisi (in arancione) e ciò che impedisce la pubblicazione (in rosso). Non invia nulla.
7. Premi **Pubblica...**: un messaggio dice che il sito diventa **pubblico** - chiunque abbia l'indirizzo può aprirlo e
   scaricarne i file - e chiede conferma. Un sito costruito con le **Coordinate vere** chiede una seconda volta, in
   rosso: dice a chiunque dove si trova il sito. Senza entrambe le risposte non parte nulla.
8. La pubblicazione va in background con *Annulla*; i comandi di wrangler e le sue risposte vanno nel pannello Log. Alla
   fine il pannello e l'Area di lavoro (**Sito web**) mostrano l'indirizzo, con **Apri nel browser** e **Copia
   l'indirizzo**; l'indirizzo resta con il progetto. L'indirizzo si legge nelle risposte di wrangler, non si
   indovina mai: quando non lo dicono, il pannello lo segnala, le risposte vanno intere (ripulite) nel pannello Log -
   mandacele - e scrivi tu l'indirizzo (dalla dashboard, *Workers & Pages*, o da `wrangler pages project list`) nel
   campo sotto.

Pubblicare di nuovo invia solo ciò che è cambiato: Pages salta i file che ha già, e il programma ricorda i file inviati
a R2 (`.ppg-publish.json` nella cartella del sito, mai pubblicato), così invia solo quelli nuovi o cambiati e cancella
quelli che non sono più nel sito. Una connessione persa per un momento non interrompe la pubblicazione: il file viene
ritentato dopo 5, 20, 60 e 120 secondi, e se ancora non va, pubblicare di nuovo riprende dai file già inviati. Quando il
sito viene costruito di nuovo dopo una pubblicazione, il passo 4 dice *da
rifare*.

**Accedi a Cloudflare** (dalla 1.10.1). Quando il controllo dice che wrangler non ha l'accesso, il passo 4 mostra
questo pulsante: il programma avvia il tuo `wrangler login` (lo stesso comando di un terminale), wrangler apre il
browser, accedi lì, e quando wrangler finisce il programma controlla di nuovo da solo (l'accesso e il piano). Intanto
il passo dice *completa nel browser*; **Annulla** ferma wrangler, e dopo 10 minuti senza risposta si ferma da solo.
Nulla di ciò che wrangler scrive - l'indirizzo di accesso, l'account - viene tenuto, scritto nel pannello Log o
mostrato: solo se è riuscito. Il programma non legge mai i file di wrangler.

**Un terminale dal programma** (dalla 1.10.1): *Strumenti > Automazione > Apri un terminale* apre il terminale del
sistema nella cartella del progetto con `ppg`, `npx` e `wrangler` raggiungibili ([Strumenti](menus.md#strumenti)).

**Avviato dall'applicazione** (Finder, menu Start) wrangler non ha una cartella sua in cui lavorare: dalla 1.10.1 il
programma gli dà una cartella di cache tua nella cartella temporanea (`WRANGLER_CACHE_DIR`, se non ne hai impostata
una), così comandi come `pages project list` non finiscono più con *Missing file or directory: /.wrangler/cache*.
Quando un comando fallisce, il messaggio parte dalla riga `[ERROR]` di wrangler.

**"Not logged in" subito dopo un accesso riuscito**: una cartella `~/.wrangler` con solo `cache` o `logs` è stata
creata avviando wrangler con la cartella home come cartella di lavoro, e ora wrangler la prende per la sua
configurazione e non ci trova l'accesso. Cancella quella cartella e premi di nuovo **Controlla**: l'accesso resta
altrove. Dalla 1.10.1 il pannello e i messaggi d'errore indicano la cartella quando la trovano (guardano solo se
esiste).

## Quando i dati vanno su R2

Il pannello chiede il nome di un **bucket** (3-63 lettere minuscole, cifre, trattini). Usa un bucket solo per questo
sito: il programma scrive la sua regola CORS (GET e HEAD con l'intestazione `Range` dall'indirizzo della pagina),
sostituendo ogni altra. Crea il bucket se non c'è, invia ogni file dei dati con il suo tipo e una cache di un'ora, e
attiva l'indirizzo pubblico **r2.dev** del bucket, che la copia pubblicata di `site.json` usa (la cartella sul tuo disco
resta com'è stata costruita). Tutto ciò che è in quel bucket diventa pubblico.

L'indirizzo r2.dev serve per le prove: per un sito che resta in linea collega un **dominio** al bucket nella dashboard
(*R2 > il bucket > Settings > Custom Domains*; il dominio dev'essere su Cloudflare) e scrivi il suo indirizzo `https://`
in **Indirizzo dei dati**: allora il programma non tocca r2.dev.

Non tutti i file dei dati vanno nel bucket. I file che la pagina legge interi come testo - il GeoJSON delle unità, dei
disegni e delle sezioni, le schede (`records.json`), le tabelle e le pagine dei plugin - restano su Pages se ciascuno
sta nei suoi 25 MiB: Pages li comprime (un GeoJSON di 5,7 MB di pietre e curve di livello viaggia in circa 1 MB) e non
limita il ritmo delle richieste, mentre l'indirizzo r2.dev sì (quello stesso file ha impiegato da 8 a 37 secondi). Su
R2 vanno solo i raster (letti a pezzi), le immagini delle tabelle dei plugin, il modello 3D e la nuvola di punti (un
tileset con tutte le sue tessere); il
`site.json` pubblicato indica ogni file dove si trova. Un file che una pubblicazione precedente ha mandato nel bucket e
che ora resta su Pages viene cancellato dal bucket alla pubblicazione successiva.

La pagina stessa non aspetta i disegni: prima arrivano la pianta, i raster e l'elenco dei livelli, e un livello i cui
disegni sono ancora in viaggio mostra *Caricamento…* nella sua riga finché non arrivano. Un livello il cui file non si
può leggere è nominato nell'avviso sopra l'elenco; il resto della pagina funziona.

## La pagina iniziale del sito

Dalla 2.5.0 il sito può aprirsi su una pagina che presenta il progetto: che cos'è, chi ne è responsabile e che cosa si
può vedere. La mappa e il 3D sono a un clic. Senza questa pagina il sito si apre sulla mappa, come prima.

**Che cosa vede il visitatore.** L'indirizzo del sito apre la pagina. Dall'alto in basso: il logo, i collegamenti alle
sezioni e all'altra lingua; un'immagine grande; il titolo, il sottotitolo e la descrizione, con i pulsanti *Apri la
mappa* e *Apri il 3D*; **Esplora**, con la mappa, il modello 3D, i prospetti e le sezioni, le ipotesi ricostruttive;
**I rilievi**, con le loro date; **Responsabili**, con le persone; in fondo i loghi delle istituzioni, la licenza, come
citare il sito e i contatti. C'è solo quello che il sito ha e quello che hai compilato: una sezione lasciata vuota non
compare. Sulla mappa e nel 3D, il collegamento *Pagina iniziale* in alto riporta alla pagina.

![La pagina iniziale di un sito pubblicato: immagine grande, titolo e pulsanti, Esplora, i rilievi con le date, i responsabili, loghi e contatti](../img/gui/web-site-page.png){ width=640 }

### Preparare la pagina

1. Nel pannello **Pubblica sul web**, passo 1, premi **Pagina iniziale...**. La riga accanto al pulsante dice se la
   pagina è accesa e quante persone contiene.
2. **Testi**: titolo, sottotitolo, descrizione, licenza e come citare. Nella descrizione una riga vuota comincia un
   nuovo paragrafo. Senza titolo la pagina prende quello del sito.

    ![La finestra Pagina iniziale del sito, scheda Testi: titolo, sottotitolo, descrizione, licenza e come citare in italiano e in inglese](../img/gui/web-page-texts.png){ width=640 }

3. **Immagini e colori**: l'immagine grande, il logo, lo sfondo (*Chiaro* o *Caldo*), un colore per i pulsanti e i
   titoli, e le figure di *Esplora* ([sotto](#le-immagini)). Il campione accanto al colore mostra come sarà un pulsante;
   un colore troppo chiaro per essere letto viene scurito.

    ![La scheda Immagini e colori: immagine grande, logo, sfondo e colore, le quattro figure di Esplora](../img/gui/web-page-images.png){ width=640 }

4. **Rilievi**: la data di ogni rilievo e una riga di testo ([sotto](#le-date-dei-rilievi)).
5. **Persone**: premi **Aggiungi**, poi scrivi nome, ruolo, istituzione e, se vuoi, un collegamento e una fotografia.
   Senza fotografia la pagina mostra le iniziali. *Su* e *Giù* cambiano l'ordine. Una persona senza nome non compare.
6. **Loghi e contatti**: i loghi di istituzioni e finanziatori, con nome e collegamento, e il testo dei contatti. Un
   indirizzo e-mail o un indirizzo `https://` scritto nei contatti, nella licenza o in come citare diventa un
   collegamento.
7. Premi **Anteprima**: la pagina si apre nel browser come sarà. La vede solo il tuo computer, finché non chiudi la
   finestra. I pulsanti verso la mappa e il 3D funzionano solo nel sito vero. Quello che è rimasto fuori è scritto in
   fondo alla finestra.
8. Premi **OK**. La pagina resta nel progetto, e il progetto viene salvato, con le altre modifiche non ancora salvate.
   Non c'è ancora niente in linea.
9. Premi **Costruisci il sito** (passo 2), guarda il sito intero con **Avvia l'anteprima** (passo 3), poi **Controlla** e
   **Pubblica...** (passo 4), come [per ogni sito](#la-prima-volta-passo-per-passo).

**La casella Il sito si apre su questa pagina**, in cima alla finestra, accende e spegne la pagina. Si accende da sola la
prima volta che scrivi un testo o scegli un'immagine. Se la spegni tu resta spenta, e quello che hai scritto resta nel
progetto. Per togliere la pagina da un sito già in linea, spegni la casella, premi OK, poi costruisci e pubblica di
nuovo. Le copie pubblicate prima si aprono ancora, ognuna al suo indirizzo, con i nomi e le fotografie che avevano: vedi
[Dopo una modifica](#dopo-una-modifica).

**Lingue.** La finestra ha una colonna per ogni lingua spuntata nel passo 1 del pannello. Una casella lasciata vuota in
una lingua mostra il testo dell'altra. Con tutte e due le lingue l'indirizzo apre la pagina italiana, e il collegamento
*English* porta all'altra. I nomi dei chunk, delle persone e delle istituzioni sono gli stessi nelle due.

**I collegamenti** di persone e loghi devono cominciare con `https://` o `mailto:`. Ogni altro è segnato in rosso e
resta fuori dalla pagina.

**Annulla** (o Esc) chiede conferma prima di buttare quello che hai cambiato. **Se il progetto non si può salvare**, un
messaggio dice perché: la pagina è nel progetto aperto ma non sul disco, quindi salva di nuovo il progetto prima di
chiuderlo.

### Le immagini

Usa file JPEG, PNG o WebP. Il programma fa per la pagina una copia senza i dati nascosti della fotografia (posizione,
fotocamera) e la tiene accanto al progetto; il tuo file non viene toccato. Un progetto mai salvato chiede prima di
essere salvato.

- **L'immagine grande** è una fascia larga quanto la finestra, quindi sopra e sotto può essere tagliata: scegli una
  figura larga. Se mostra una ricostruzione, spunta **È un'ipotesi ricostruttiva**: la pagina scrive sotto l'immagine
  che non è lo stato attuale.
- **Le figure di Esplora.** Senza una tua, la mappa prende l'ortofoto e i prospetti prendono il primo prospetto o la
  prima sezione, dal rilievo più recente: quello con la data più recente sulla pagina. Il 3D prende una veduta
  del modello, altrimenti della nuvola di punti o dei volumi, e le ipotesi ricostruttive una veduta di queste sul
  modello, disegnate dal programma da sud-est: danne una tua per un altro lato. Nell'anteprima, le figure prese dal rilievo compaiono solo
  dopo che il sito è stato costruito una volta.
- **Usa la vista 3D** prende quello che la vista 3D mostra in quel momento. Prima di aprire la finestra apri la scheda
  **Modello** e gira il modello come lo vuoi. Le camere, i marker, le barre di scala e la regione restano fuori dalla
  figura; la vista in sé non cambia.
- **Due vedute diverse**, per esempio una per l'immagine grande e una per *Modello 3D*: prendi la prima e premi OK; gira
  il modello; premi di nuovo **Pagina iniziale...** e prendi la seconda.

**Immagini rifiutate.** Un **SVG** non viene mai pubblicato, perché può contenere programmi: salvalo come PNG e usa
quello. Un'immagine **troppo grande** (oltre 89 megapixel) va prima ridotta. Il messaggio dice quale file e perché. Se
un'immagine manca quando il sito viene costruito, la pagina esce senza e il pannello Log lo dice.

### Le date dei rilievi

Ogni riga della scheda **Rilievi** è un chunk del progetto. La sua data è quella impostata sul chunk, altrimenti la prima
delle sue fotografie. Segue il chunk finché non ne scrivi un'altra: bastano l'anno, o l'anno e il mese (`2025`,
`2025-06`, `2025-06-12`). Una data in rosso non è valida: finché non la correggi la
pagina non mostra nessuna data per quel rilievo, nemmeno quella del chunk. L'anteprima e la costruzione lo dicono.

![La scheda Rilievi: una data e una riga di testo per ogni rilievo](../img/gui/web-page-surveys.png){ width=640 }

**Le date che vedi lì diventano pubbliche**, anche se non ne hai scritta nessuna e anche se *Una data alla volta* è
spenta. Per tenerne una fuori dalla pagina, **cancellala**. La pagina mostra solo i rilievi spuntati nel passo 1 del
pannello, in ordine di data.

### Che cosa diventa pubblico con la pagina

I nomi, le fotografie, i contatti e le date che sono sulla pagina, e i testi esattamente come li hai scritti. Due cose da
ricordare:

- un luogo nominato in un testo è pubblico anche lui, anche quando il sito è costruito nel **Sistema locale**;
- la casella **Nomi delle persone** non riguarda questa pagina: vale per le schede e i disegni. Le persone che scrivi qui
  vengono sempre pubblicate. Chiedi prima a loro.

**Controlla** elenca tutto questo: i nomi uno per uno, quante fotografie di persone, se ci sono contatti, quanti rilievi
con la loro data. **Pubblica...** lo ripete prima di chiederti conferma. Se la pagina viene costruita di nuovo con un
cambiamento dopo **Controlla**, la pubblicazione si ferma e chiede un nuovo controllo.

### Dopo una modifica

Quando cambi la pagina, o la data di un chunk che vi compare, il passo 2 dice *da rifare*, con *pagina iniziale* tra i
cambiamenti. Il sito in linea resta com'era finché non costruisci e pubblichi di nuovo.

**Nomi, fotografie e contatti tolti dalla pagina.** Pubblicare di nuovo cambia solo l'indirizzo principale. Cloudflare
Pages conserva ogni copia pubblicata prima a un indirizzo suo, e chi ha quell'indirizzo vede ancora la persona che hai
tolto, o tutta la pagina che hai spento. Dopo aver pubblicato di nuovo, cancella le copie precedenti (i *deployment*): i
comandi sono in [Nomi delle persone](#nomi-delle-persone). Oppure usa **Rimuovi dal web...**
([Cancellare il sito](#cancellare-il-sito)), che le cancella tutte, e pubblica di nuovo.

**File tuoi nella cartella del sito.** Se contiene un file o una cartella tua di nome `map.html`, `page`, `it.html` o
`en.html` dove deve andare la pagina, il programma non la tocca e non costruisce: dice qual è. Spostala, o scegli
un'altra cartella.

**Dalla riga di comando** `ppg web build` usa la pagina che il progetto ha; `--no-page` costruisce il sito senza:

    ppg web build PROGETTO.ppg CARTELLA_SITO             # con la pagina iniziale, quando è accesa
    ppg web build PROGETTO.ppg CARTELLA_SITO --no-page   # il sito si apre sulla mappa

## Schede e volumi delle US

Dalla 2.1.0 un sito può portare le **schede delle unità stratigrafiche** tenute in PyArchInit e i **volumi delle
unità** fatti dal programma (o modellati in Blender e riportati dal plugin blender-em).

**Che cosa trova il visitatore.** Un clic su un'unità - il suo poligono sulla pianta, il suo contorno su un
prospetto, il suo volume nella vista 3D - apre la sua scheda nel pannello laterale: il titolo (`US 12 - Strato`),
poi i campi per gruppo come li raggruppa la scheda US di PyArchInit (identificazione, definizione, localizzazione,
descrizione, cronologia, formazione e caratteri, scavo, misure, quote, muratura) e i rapporti stratigrafici. I campi
vuoti non si vedono; i nomi dei campi sono nelle lingue della pagina, i valori come sono scritti nel database. Ogni
rapporto verso un'unità che il sito contiene è un pulsante: seleziona quell'unità (sulla pianta i suoi poligoni
evidenziati e inquadrati, nella vista 3D il suo volume segnato) e apre la sua scheda; un rapporto verso un'unità che
il sito non ha resta testo. Un'unità senza scheda dice *Nessuna scheda per questa unità.* La vista 3D ha il livello
**Volumi delle US**: un solido trasparente per ogni unità, quello selezionato più opaco e con i suoi spigoli, e il
loro elenco, dove ognuno si può nascondere ([sotto](#scomporre-una-ricostruzione)); un clic su un volume dà la stessa scheda, anche quando il volume sta dietro il modello. Mentre si misura
(*Distanza*, *Area*) un clic prende la superficie più vicina, il modello o un volume, così un volume sotto il terreno
non cambia la misura. Un chunk con i volumi e senza modello ha una vista 3D con i soli volumi.

![La scheda di un'unità nel sito pubblicato: i campi per gruppo e i rapporti come pulsanti](../img/gui/web-site-record.png)

**Le caselle** nel passo 1 del pannello, sotto i prodotti:

- **Schede US da PyArchInit** (spenta in partenza) si può spuntare quando PyArchInit è collegato (menu *PyArchInit*);
  fino ad allora lo dice il suo suggerimento. Spuntata, il pannello scrive accanto quante unità dei chunk spuntati
  hanno la scheda (*12 unità su 15 con la scheda*), contate come le abbinerà la costruzione e seguendo i prodotti
  spuntati; il suo suggerimento elenca le unità senza scheda con il motivo (*senza numero*, *senza sito*, *nessuna
  scheda con questo numero*, *più schede possibili*) e quelle la cui scheda è stata trovata ignorando il tipo o
  l'area. Un database che non si legge è segnalato in rosso accanto alla casella (*PyArchInit non leggibile*,
  l'errore nel suggerimento).
- **Paradati e allegati** (dalla 2.4.0, sotto le schede): vedi
  [Ricostruzioni, paradati e allegati](#ricostruzioni-paradati-e-allegati).
- **Nomi delle persone** (spenta in partenza): vedi [Nomi delle persone](#nomi-delle-persone).

![Il passo 1 del pannello Pubblica sul web: Schede US da PyArchInit spuntata con il conto delle unità trovate, Quote delle USM e Nomi delle persone](../img/gui/web-pane-records.png){ width=420 }

**Che cosa diventa pubblico** con le schede: la scheda di ogni unità del sito che corrisponde a una sola riga di
`us_table` - le colonne che descrivono l'unità (identificazione, definizioni, localizzazione, testi, cronologia,
formazione, scavo, misure, quote, rapporti, la scheda della muratura), 101 in tutto, con i testi come sono scritti
(descrizioni, interpretazioni, osservazioni). Mai pubblicate: le colonne di sistema e amministrative, gli account di
chi ha scritto una scheda, i numeri di catalogo e gli elenchi di documenti e luoghi che fuori dal database non
significano niente (27 colonne), e ogni colonna che un PyArchInit più nuovo aggiunge e il programma non conosce. Le
tre colonne con i nomi delle persone (`schedatore`, `direttore_us`, `responsabile_us`) solo con la casella **Nomi
delle persone**. Nessuna fotografia di un'unità va nel sito senza la casella **Paradati e allegati**
([sotto](#ricostruzioni-paradati-e-allegati)). Il passo 4 elenca le schede tra quello che diventa
pubblico (**Controlla**, e `--dry-run` dalla riga di comando), e **Pubblica...** lo dice nella sua conferma:
*diventano pubbliche anche le schede di 12 unità stratigrafiche, testi compresi: i nomi scritti dentro un testo non
vengono cercati*. Un nome scritto dentro una descrizione, un'interpretazione o una nota viene pubblicato com'è
scritto, con la casella **Nomi delle persone** spuntata o no: leggi i testi prima di pubblicare, oppure lascia
spenta la casella delle schede.

![La conferma di Pubblica...: diventano pubbliche le schede delle unità e i nomi delle persone](../img/gui/web-publish-consent.png){ width=360 }

**Come un'unità trova la sua scheda.** Il sito di un'unità è il `sito` del suo poligono, altrimenti il sito del
progetto; un'unità senza sito o senza numero non ha scheda, e le unità di un altro sito non vengono mai lette. Tra le
righe di quel sito con lo stesso numero (confrontato come testo, senza spazi ai lati): quelle con la stessa area e lo
stesso tipo; se non ce ne sono, quelle con la stessa area qualunque sia il tipo (un poligono è `US` finché qualcuno
non ne imposta il tipo); un poligono senza area, gli stessi due passi su tutte le aree. Un passo dà la scheda solo
quando resta una riga sola: con più righe l'unità non ne ha - mai un'ipotesi. Un volume prende la scheda del poligono
del suo chunk con lo stesso tipo e numero (e area, quando l'hanno entrambi), altrimenti viene abbinato nello stesso
modo con il sito del progetto. I rapporti vengono da `rapporti` della scheda.

**Una fotografia del momento.** Le schede sono quelle del momento in cui si costruisce il sito: il sito pubblicato è
fatto di file e non parla mai con il database. Una scheda cambiata in PyArchInit arriva nel sito quando il sito
viene costruito e pubblicato di nuovo.

**Quote in un sistema locale.** Nel sistema locale (quello predefinito) il sito non dice dove sta il rilievo, e le
quote del suo DEM sono abbassate di un numero intero di metri. Le quote assolute di una scheda (`quota_abs`,
`quota_max_abs`, `quota_min_abs`) sono abbassate della stessa quantità, così concordano con quello che il visitatore
legge sul DEM; quando niente nel sito fissa quella quantità (nessun DEM, modello, nuvola, volume o quota disegnata)
restano fuori, perché pubblicarle direbbe le quote vere. Le quote relative (`quota_relativa`, `quota_max_rel`,
`quota_min_rel`) vanno come sono scritte. Una quota scritta con la virgola (`245,30`) viene letta; un testo con
dentro altro (`245,30 m s.l.m.`) resta fuori in un sistema locale. Con le **Coordinate vere** ogni quota va com'è
scritta.

**Quote delle USM.** La scheda di PyArchInit non dice se `quota_min_usm` e `quota_max_usm` sono assolute o relative:
dipende da come sono state prese, quindi il programma lo chiede a chi pubblica. La scelta **Quote delle USM** sotto
la casella delle schede: *non pubblicare* (quella predefinita: né una quota vera pubblicata né una relativa resa
sbagliata senza una tua parola), *relative* (pubblicate come sono scritte, come `quota_relativa`) o *assolute*
(abbassate come `quota_abs`, lasciate fuori quando niente fissa la quantità). Con le **Coordinate vere** la scelta
non si vede: le due quote vanno come sono scritte, che è giusto in entrambi i casi. Le due caselle e la scelta
restano con le altre impostazioni del pannello, nel progetto.

**I volumi** sono il prodotto **Volumi delle US** (`proxies`), spuntato in partenza per un chunk che li ha: tutti i
volumi del chunk (`chunk.meta["proxies"]`). Un volume del programma ha quattro facce per ogni cella del DEM; per il
sito ognuno viene sfoltito a circa 20.000 facce, un chunk a circa 600.000, tenendo ogni solido chiuso e il suo
spessore (uno strato di tre centimetri non collassa), e `proxies.glb` resta sotto i 25 MiB di un file di Pages. Un
volume il cui file manca o non si legge, o che non si riesce a sfoltire, resta fuori ed è detto nelle note della
costruzione. In un sistema locale i volumi entrano nella catena che fissa la base delle quote (dopo il DEM, il
modello e la nuvola), così un chunk con i soli volumi non pubblica le loro quote vere. Nessun percorso di file, nessun
id interno e non il `sito` scritto con un volume vanno nel sito. Colori: quelli del programma, a meno che un plugin
raggruppi le unità (per esempio le epoche del plugin blender-em, [plugin](../plugins.it.md#nel-sito-web-di-un-rilievo)):
allora l'elenco ha una casella per ogni gruppo che ha volumi, e i volumi che non sono in nessun gruppo stanno in un
ultimo gruppo *Senza gruppo*. Un'unità misurata fatta di pezzi staccati a terra (i muri di una sola unità muraria,
distanti almeno 5 cm) è pubblicata nei suoi pezzi, dal più grande: nessun nuovo numero di US, niente cambia nel progetto.
Ogni pezzo è sfoltito da solo, così i muri vicini restano staccati. Una briciola - meno dell'1 % della pianta dell'unità
e di 0,25 m² - va con il pezzo più vicino; con più di 200 pezzi ci vanno anche i più piccoli, e le note della costruzione
dicono quanti. Un'unità che non si riesce a dividere è pubblicata intera, e le note dicono anche questo.

![La vista 3D del sito pubblicato: i volumi delle US raggruppati per epoca (plugin blender-em), il modello nascosto, un volume selezionato con la sua scheda](../img/gui/web-site-volumes.png)

**Senza PyArchInit.** Quando la casella è spuntata ma PyArchInit non è collegato, o il suo database non si legge al
momento della costruzione, il pannello costruisce il sito senza le schede e lo dice nel pannello Log (*Sito senza le
schede US: ...*); la costruzione non si ferma. La riga di comando invece si ferma: `ppg web build --pyarchinit`
termina con il codice 1 e non costruisce niente quando il database non si legge (sotto).

## Ricostruzioni, paradati e allegati

Dalla 2.4.0 un sito con le schede delle unità può portare altre tre cose: gli **aspetti delle ipotesi ricostruttive**
modellati in Blender, i **paradati** che dicono su che cosa si basa un'ipotesi, e gli **allegati** delle schede (le
fotografie, i disegni e i documenti che PyArchInit collega a un'unità), con la **licenza** del sito.

**Che cosa trova il visitatore.**

- *I paradati.* In PyArchInit un documento (`DOC`), un estrattore (`Extractor`), un combinatore (`Combinar`) e una
  proprietà (`property`) sono righe di `us_table` come le unità, distinte dal loro tipo, e i legami fra loro sono
  scritti nei loro rapporti: sono i nodi dell'Extended Matrix. Ogni nodo che il sito pubblica ha la sua scheda, che si
  apre come quella di un'unità (gli stessi campi, senza rapporti stratigrafici). La scheda di un'ipotesi (un'unità
  virtuale) finisce con **da dove viene**: sotto ogni proprietà e ogni documento, rientrati, i combinatori, gli
  estrattori e i documenti su cui si basano; ogni nodo è un pulsante che apre la sua scheda (una graffetta dice quanti
  allegati ha), e un nodo che il sito non pubblica è testo semplice. **Apri lo schema** mostra il grafo intero in una
  finestra sopra la pagina, in colonne - le unità su cui si basa, l'ipotesi, le sue proprietà, i combinatori, gli
  estrattori, i documenti; un legame che salta una colonna passa sotto i suoi riquadri (*Chiudi* o Esc la chiude). La scheda di un documento elenca le
  **Ipotesi che si basano su questo documento**, ognuna un pulsante. Un'ipotesi disegnata nel programma e non ancora
  in PyArchInit dice *non ancora in PyArchInit*.
- *Gli allegati.* Un'unità scelta sulla pianta o nella vista 3D ha la sua scheda in cima al pannello, e la barra sopra
  la vista ha un pulsante **Allegati (8)** che porta lì: nella scheda vengono dopo i campi, prima dei rapporti. Ognuno
  è un riquadro con la sua immagine, la didascalia, che cos'è e quanto pesa. Un'immagine o un video si apre in grande
  sopra la pagina, con la didascalia intera e *Apri il file originale*; le frecce (sulla pagina o della tastiera) e una
  strisciata del dito vanno al precedente e al successivo; *Chiudi*, Esc o un tocco accanto all'immagine torna
  indietro. Un video (`.mp4`, `.m4v`, `.webm`, e `.mov` dove il browser lo riproduce) si guarda lì, e prima non se ne
  scarica niente. Un PDF e ogni altro file si aprono a parte.
- *Che cosa c'è in un punto.* Un clic sulla pianta dà quello che lì è dipinto sopra - un'ipotesi sopra i resti - segnato
  da un contorno giallo; quello che sta sotto è nominato sopra la scheda (**In questo punto anche**), ognuno un
  pulsante.
- *La licenza.* In fondo alla pagina: il suo nome, un collegamento al suo testo quando l'indirizzo comincia con
  `https://`, e dopo gli autori quando il sito è costruito con **Nomi delle persone**.
- *Le ricostruzioni.* Un'ipotesi con un aspetto lo mostra nella vista 3D al posto del suo volume trasparente, e sulla
  pianta la sua immagine vista dall'alto, ritagliata sulla sua impronta con un sottile contorno scuro; un clic
  sull'una o sull'altra dà la scheda dell'ipotesi. In cima all'elenco dei livelli (pianta e 3D): **Resti** (il
  modello, la nuvola, l'ortofoto, il rilievo e i volumi misurati; le ipotesi nascoste, anche i loro poligoni),
  **Ricostruzione** (gli aspetti, e il volume trasparente di un'ipotesi che non ne ha; sulla pianta l'ortofoto, il
  rilievo e il DEM nascosti, le US e i disegni tenuti; nella vista 3D il modello, la nuvola e i volumi misurati
  nascosti) o **Entrambi**; la casella **Volumi** mostra ogni ipotesi come il suo volume trasparente invece del suo
  aspetto; **Fasi**: *tutte*, o *una alla volta* con l'elenco delle fasi - i volumi, gli aspetti e i poligoni delle
  unità delle altre fasi nascosti, quelli senza fase tenuti. Le fasi sono i gruppi dei volumi (le epoche del plugin
  blender-em): ci sono anche in un sito senza aspetti. Ogni elemento si può nascondere da solo
  ([sotto](#scomporre-una-ricostruzione)).

**La casella Paradati e allegati** nel passo 1 del pannello, sotto **Schede US da PyArchInit**: si può spuntare solo
con le schede spuntate e PyArchInit collegato (il suo suggerimento dice perché quando non si può). Spuntare le schede
la spunta anche - toglietela per pubblicare solo le schede; togliere le schede la toglie. Come le schede è spenta in
partenza, ed è tenuta con le altre scelte del pannello. Gli aspetti sono il prodotto **Ricostruzione**, spuntato in
partenza per un chunk le cui ipotesi ne hanno uno; richiedono il prodotto **Volumi delle US** (senza, una nota della
costruzione) e non richiedono la casella.

**Che cosa diventa pubblico** con la casella:

- i paradati **collegati** alle unità pubblicate: da ogni unità con la scheda la costruzione segue i legami dei
  rapporti (`>>` e `<<`), nel verso in cui sono scritti, finché uno dei due capi è un nodo dei paradati; un'unità o
  un'ipotesi raggiunta è un capolinea. Un'unità raggiunta che il sito non pubblica compare in uno schema con il solo
  nome, senza scheda né allegati. Il tipo di ogni legame (*has documentation*, *has property*, *has data
  provenance*, *combines*, *extracted from*...) è letto come lo legge PyArchInit (le regole di connessione
  dell'Extended Matrix, modello dei dati 1.6.72); un legame disegnato al contrario resta un legame generico e non è
  percorso all'indietro. I paradati non collegati a nessuna unità pubblicata restano fuori, contati;
- le schede di quei nodi, con le colonne delle schede delle unità (i nomi delle persone solo con la loro casella);
- **tutti gli allegati** di ogni unità con la scheda e di ogni nodo dei paradati pubblicato: immagini, PDF e altri
  file, puliti come sotto;
- la **licenza** del sito.

**La pulizia, e i suoi limiti.** Ogni immagine è rifatta: girata come dice il suo orientamento, i colori in sRGB, al
massimo 2048 pixel sul lato lungo (mai ingrandita) con una miniatura di 256, senza EXIF, XMP, IPTC, posizione GPS,
profilo di colore né altro testo dell'originale. L'immagine di un video (640 pixel) è l'anteprima che PyArchInit ne
tiene, o un fotogramma del video quando quella manca o è piccola. Un PDF è riscritto (con pypdf, l'extra `pdf`, in `[all]` e nelle
applicazioni) senza le informazioni del documento, senza l'XMP di nessuna sua parte, senza i nomi degli autori delle
sue note, e le sue immagini JPEG senza EXIF, XMP e IPTC; il risultato è controllato. Un file è pubblicato con un
numero (`media/3.jpg`), mai con il suo nome o il suo percorso; la sua didascalia è la descrizione del media in
PyArchInit, con i percorsi del computer tolti. Che cosa il programma non fa:

- non guarda dentro i testi: un nome scritto in una didascalia, nella descrizione di un nodo o in una scheda dei
  paradati è pubblicato com'è scritto, come per le schede delle unità; né guarda che cosa mostra un'immagine;
- non ha un pulitore per gli altri file (documenti d'ufficio, video, archivi, modelli 3D...), né per un PDF che non
  riesce a riscrivere o a controllare (pypdf assente, cifrato, rovinato, immagini JPEG 2000): questi sono pubblicati
  **come sono**, con quello che contengono i loro metadati, e ognuno è nominato nel passo 4 e nella conferma
  (*metadati non rimossi*). Togliete dai media di PyArchInit, o dalla casella, quello che non deve andare.

**Allegati lasciati fuori**, ognuno elencato nel passo 4 e nella conferma con il suo motivo:

- il **contenuto attivo**, che girerebbe all'indirizzo del sito o in un lettore di PDF: i file `.html`, `.htm`,
  `.xhtml`, `.xht`, `.shtml`, `.mht`, `.mhtml`, `.svg`, `.svgz`, `.js`, `.mjs`, `.cjs`, `.xml`, `.xsl`, `.xslt`;
  i file di dati XML `.kml`, `.kmz`, `.gpx`, `.gml`, `.qgs`, `.qgz`, `.dae`, `.x3d`, `.xsd`, `.rss`, `.atom`, `.rdf`,
  `.owl`, `.xspf`; ogni file i cui primi byte sono marcatura (`<` seguito da una lettera, `?` o `!`: HTML, SVG, XML di
  ogni tipo) qualunque sia il suo nome; e i PDF con script, azioni, file incorporati, contenuti multimediali o
  moduli XFA;
- le **immagini che non si leggono**, di cui quindi non si potevano togliere la posizione e i metadati: mai
  pubblicate come sono. Quando PyArchInit ha una copia ridotta dell'immagine (la sua copia ridimensionata, altrimenti
  la sua miniatura) il programma pulisce e pubblica quella, e dice quante immagini vengono da una copia così;
- un file che manca da questo computer, uno che non si legge, uno su un archivio remoto (mai scaricato), uno oltre
  315 MB.

Un allegato senza didascalia è nominato negli elenchi con il suo numero e il suo chunk (*allegato 2 del chunk 1*).

**Dimensioni e R2.** Gli allegati contano nella dimensione del sito con i raster, le sezioni e i disegni: al modello
e alla nuvola va quello che resta del limite. Il passo 2 dice quanto ne prendono (*di cui allegati 12,3 MB*). Vanno
dove vanno i dati: su Pages quando ogni file del sito ci sta (un file oltre 25 MiB, o più di 20.000 file in tutto, manda i dati su
R2), altrimenti
nel bucket - tutti, anche quelli abbastanza piccoli da restare su Pages, perché la pagina legge ogni allegato
all'indirizzo dei dati. Un **video** manda i dati su R2 appena si indica un bucket, per quanto sia piccolo: Pages manda
un file solo intero, e Safari (iPhone, iPad, Mac) può allora non riprodurlo nella pagina; senza un bucket il passo 4 lo
dice. Finché in quel bucket ci sono file del sito i dati continuano ad andare lì, anche tolto il video, così ciò che non
è più nel sito viene rimosso; scegliendo **Pages**, un altro bucket o nessuno, il passo 4 dice quanti file restano
pubblici nel primo.

**Licenza ed embargo.** PyArchInit tiene la licenza, gli embarghi e gli autori di un sito nel suo **archivio dei
paradati**, un file GraphML `paradata_<sito>.graphml` (il nome del sito in minuscolo, ogni carattere che non è una
lettera, una cifra o `_` reso `_`, i `_` ai due capi tolti). Il programma lo legge soltanto, dove lo mette PyArchInit: per un database SQLite
accanto al file del database; per PostgreSQL in `<radice>/<host>_<porta>_<database>/<sito>/`, dove la radice è
`PYARCHINIT_WORKSPACE_DIR`, altrimenti l'impostazione di QGIS di PyArchInit *paradata_workspace* (letta dalle
impostazioni del profilo che QGIS apre in partenza), altrimenti `pyarchinit/pyarchinit_DB_folder` nella vostra
cartella home.

- La **licenza** (il suo nome SPDX e il suo indirizzo) è scritta in fondo alla pagina, anche quando un embargo
  trattiene i paradati. Siti con licenze diverse non ne hanno nessuna, e il passo 4 lo dice.
- Un **embargo in vigore** trattiene i paradati del suo sito: le loro schede, i loro nodi e i loro allegati. È in
  vigore quando uno degli embarghi del sito finisce dopo oggi, o quando la sua data manca o non si legge (una data si
  legge come `AAAA-MM-GG`): un embargo che nessuno sa datare non è mai preso per finito. Le schede delle unità e i
  loro allegati sono pubblicati comunque, e i codici dei paradati restano nei rapporti delle schede US come sono
  scritti. Il motivo di un embargo non viene mai letto.
- Un archivio che c'è ma **non si legge** trattiene i paradati come farebbe un embargo (potrebbe contenerne uno), ed
  è nominato così (*archivio dei paradati non leggibile*); così un archivio che il programma non riesce a collocare
  (*archivio dei paradati non trovato*).
- Un sito SQLite **senza archivio** non trattiene niente e non ha licenza.
- Un archivio PostgreSQL **non trovato** non trattiene niente - la sua cartella dipende da impostazioni che il
  programma può non vedere - ma il passo 4 lo nomina con la cartella in cui ha cercato (*paradata store not found
  for a PostgreSQL database: looked in ...*): se PyArchInit tiene l'archivio altrove, un embargo che vi sta non si
  vede. Controllate prima di pubblicare.
- Gli **autori** vanno solo con **Nomi delle persone**, e solo quelli dei siti non trattenuti.

**Il consenso.** Il passo 4 (**Controlla**, e `--dry-run` dalla riga di comando) e la conferma di **Pubblica...**
elencano quello che i paradati aggiungono: quante schede di paradati e quanti allegati diventano pubblici (immagini,
PDF, altri file; con più chunk, contati in ogni chunk che li pubblica), ogni file pubblicato con i suoi metadati,
ogni allegato lasciato fuori e perché, i paradati lasciati fuori (non collegati a un'unità pubblicata, o trattenuti
da un embargo), ogni sito trattenuto con la data del suo embargo o il motivo, che i codici dei paradati restano nei
rapporti, le immagini prese dalla copia ridotta di PyArchInit, la licenza scritta sulla pagina o perché non c'è, e i
problemi incontrati dalla costruzione (un database vecchio senza le tabelle dei media, un archivio non trovato). La
costruzione scrive tutto questo in `.ppg-site-report.json` nella cartella del sito, un file nascosto che non viene
mai pubblicato. Costruire di nuovo il sito chiede sempre un nuovo **Controlla**; e se la cartella del sito viene
costruita di nuovo fra **Controlla** e **Pubblica...** (con `ppg web build`, per esempio) con un cambiamento qualsiasi
in questi elenchi o nella licenza, la pubblicazione si ferma e chiede un nuovo controllo.

## Altri raster

Dalla 2.2.0 il sito può mostrare anche altri raster del chunk come livelli della pianta: i prodotti del rilievo
(pendenza, esposizione, sky-view factor, apertura, modelli di rilievo locale), le versioni tenute del DEM e
dell'ortofoto, gli indici multispettrali e l'ortofoto termica, i risultati del calcolatore raster e i raster dei
plugin (le analisi del plugin Terreno, le mappe Sentinel-2, le griglie geofisiche...). Nel passo 1 del pannello, sotto
*Prodotti*, la riga **Altri raster** elenca quelli che hanno i chunk spuntati, una casella ciascuno, **spente**; un
raster che il suo plugin chiede di pubblicare è già spuntato (la scelta resta con il sito, come le altre opzioni). Non
sono elencati: un raster in un sistema di riferimento diverso da quello del chunk, uno non orientato a nord, il DEM e
l'ortofoto del chunk (sono già livelli del sito).

Ogni raster va come immagine (`data/rasters/<nome>.tif`, un COG WebP trasparente dove il raster non ha dati) nel
sistema del sito, come l'ortofoto: nel sistema locale spostato con tutto il resto e senza sistema di riferimento. I
valori diventano colori alla costruzione - una rampa di colori per una banda, un colore per classe per le classi, i
suoi colori per un raster RGB - così la pagina non deve fare analisi e non si pubblica nessun valore oltre agli estremi
della rampa e alle classi. Nella pagina è un livello della pianta, spento all'apertura, con il suo interruttore e,
sotto, la legenda: la rampa con i due estremi e l'unità, oppure le classi con i loro colori. Gli estremi di una
versione del DEM sono quote del sito (nel sistema locale, dallo stesso zero del DEM del sito - o, quando il sito non
ha altre quote, dal metro intero sotto la cella più bassa della versione stessa), non quelle vere. Nel sistema
locale una rampa mostra i numeri solo quando chi ha fatto il raster ha detto che i valori non sono quote (il
programma per i suoi prodotti del rilievo, indici e raster termici; un plugin con `heights: false` nella scheda): un
raster che nessuno descrive - un GeoTIFF trovato nella cartella del chunk, un risultato del calcolatore raster, che
prende il suo nome e mai la sua formula - può contenere quote vere, e la sua rampa va senza numeri; e le classi che il
programma trova in un raster così (un raster di interi con pochi valori, che può essere un DEM di interi) vanno come
soli colori, senza i loro valori. Un chunk locale
pubblica solo raster senza sistema di riferimento: uno in un sistema sta altrove.

Come si mostra un raster viene dalla sua scheda nel registro dei livelli del progetto (la scrivono i plugin, vedi la
guida dei plugin); senza scheda il programma sceglie da sé: una rampa fra il 2° e il 98° percentile, le classi per un
raster di interi con pochi valori, i suoi colori per tre bande di byte. I raster contano nella dimensione del sito come
l'ortofoto e il DEM: modello e nuvola hanno quello che resta del limite. I nomi dei livelli e delle classi passano per
la stessa pulizia di ogni testo del sito (nessun percorso del computer).

Dalla riga di comando: `ppg web rasters PROGETTO.ppg` elenca i nomi (`*` indica quelli che un plugin chiede di
pubblicare), `ppg web build PROGETTO.ppg SITO --raster NOME` (ripetibile) li pubblica.

## Scomporre una ricostruzione

Nella scheda 3D chi visita può togliere il tetto, aprire un muro, lasciare la sola scala. L'elenco dei livelli ha gli
**Elementi** (*Volumi delle US* in un sito senza ipotesi): ognuno è il volume di un'unità insieme al suo aspetto.

- **Le caselle.** Ogni elemento ha una casella che lo mostra o lo nasconde, in ogni modo (**Resti**, **Ricostruzione**,
  **Entrambi**) e anche con la casella **Volumi**. Quello che è nascosto non risponde ai clic né alle misure, e il suo
  aspetto lascia la memoria del dispositivo.
- **Le unità misurate nel rilievo.** In un sito con gli aspetti delle ipotesi, finché il modello 3D è in vista e la casella
  **Volumi** è spenta, i volumi delle unità misurate non sono dipinti: le mostra il rilievo stesso, in **Resti** come in
  **Entrambi**. Un clic dà lo stesso il loro nome e la loro scheda, e quella segnata è colorata. Non si possono togliere dal
  rilievo una per una: le loro caselle e **Nascondi** sono spenti, e una riga dell'elenco lo dice. I loro volumi sono
  dipinti, e si nascondono uno per uno, con **Volumi** acceso, con il modello 3D spento o allo 0 %, o in un sito senza
  modello 3D.
- **I gruppi**: *Resti* e *Ipotesi* - le fasi, quando un plugin raggruppa le unità - e dentro le famiglie date da un
  plugin (*Muri*, *Tetti*...). La casella di un gruppo lo nasconde o lo mostra tutto, con un trattino quando solo una
  parte è nascosta; toccando il suo nome si chiude o si apre. Con più di otto elementi i gruppi all'inizio sono chiusi.
  L'elenco ha gli elementi del modo e della fase mostrati, nell'ordine dei loro numeri.
- **I pezzi** di un'unità, quando è in pezzi separati (*3 parti*, alla fine della sua riga): ognuno ha la sua casella.
- **Dal modello**: un clic su un elemento - o sul suo nome nell'elenco - lo segna, e sopra il modello compaiono il suo
  nome, **Nascondi** e **Solo questo** (nascosti tutti gli altri che si possono nascondere; il modello e la nuvola tengono la loro casella). Gli
  stessi pulsanti sono sopra la sua scheda.
- **Il ritorno**: finché qualcosa è nascosto, il modello dice quanto (*3 nascosti*) accanto a **Mostra tutto**. Anche la
  pianta non disegna l'aspetto di un elemento nascosto, e dice lo stesso sopra il suo elenco.

![La vista 3D di un sito pubblicato, una casa inventata: il tetto e un muro nascosti nell'elenco degli elementi, la scala segnata, Nascondi, Solo questo e Mostra tutto sopra il modello](../img/gui/web-site-parts.it.png)

Le scelte restano nel browser di chi guarda, per quel sito, come l'opacità dei livelli. **Mostra tutto**
mostra di nuovo quello che hanno il modo, la fase e la data in vista; quello che era nascosto degli altri resta nascosto
finché non è in vista e mostrato. Quello che è tenuto per un elemento che una nuova costruzione non ha più si perde.

**Come si chiama un elemento**: il tipo e il numero, poi che cosa è (*USVs 5 - Tetto*): la definizione stratigrafica
della sua scheda (senza, quella interpretativa); per un'unità senza scheda il titolo dato da un plugin
([plugin](../plugins.it.md#nel-sito-web-di-un-rilievo)), altrimenti l'attributo `nome` del suo poligono (quello del suo
sito, quando due siti del progetto hanno lo stesso numero) quando le unità della pianta sono pubblicate. Senza nessuno di questi, il solo numero. Un nome è pubblicato com'è scritto, come i testi
delle schede. Perché un muro, un tetto o una scala si possano nascondere da soli, dare a ognuno il suo proxy (la sua
`USVs`).

## Opacità e stile dei livelli nella pagina

- **La pianta si apre** su quello che mostra l'ortofoto (il DEM, dove non c'è) senza i suoi bordi vuoti e i frammenti
  isolati più piccoli, finché tutti insieme ne sono meno di un centesimo: tanti piccoli saggi restano.
- **Tutto il rilievo** mostra tutto quello che l'ortofoto copre, per le date mostrate, anche quei frammenti.

Un disegno o una US molto più grandi del rilievo non lo rimpiccioliscono, e si raggiungono allontanando la vista. Un sito costruito con una versione precedente lo prende quando viene ricostruito.

Ogni livello della pianta - l'ortofoto, il rilievo ombreggiato, gli altri raster, le unità stratigrafiche, le tracce
delle sezioni, i disegni e ciascuno dei loro gruppi (*Pietre*, *Curve di livello*...) - ha un piccolo pulsante **⚙** in
fondo alla sua riga nell'elenco dei livelli. Un clic apre un pannello sotto la riga (un secondo clic, o il pulsante di
un altro livello, lo chiude):

- **Opacità**, 0-100 %, per ogni livello; per un raster c'è solo questa: i suoi colori sono fatti alla costruzione e
  nella pagina non cambiano;
- per le unità, i disegni e ogni gruppo di disegni anche **Colore**, **Spessore delle linee** (1-8 px), **Dimensione
  dei punti** (2-12 px, per i punti) e **Riempimento** con la sua **Opacità del riempimento** (per i poligoni); un
  controllo compare solo se il livello o il gruppo ha quel tipo di geometria. Le scelte di un gruppo vengono sopra
  quelle del suo livello; le etichette restano come sono;
- **Ripristina** riporta il livello (o il gruppo) all'aspetto del sito.

Nella scheda 3D il modello e la nuvola di punti hanno lo stesso pulsante con la sola opacità; i volumi delle US tengono
la loro (più chiara quando non sono scelti) e si nascondono uno per uno ([sopra](#scomporre-una-ricostruzione)). Un livello, un gruppo o un modello a 0 % non risponde ai clic, e
un gruppo a 0 % perde anche le etichette.

Le scelte sono di chi guarda: la pagina le tiene in quel browser, per quel sito (restano dopo un ricaricamento e una
nuova costruzione dello stesso sito), e nessun altro le vede; il pulsante di un livello cambiato è colorato. In una
finestra privata o con la memoria del browser bloccata la pagina funziona lo stesso e dimentica le scelte quando viene
chiusa. Niente di questo va nel sito: per cambiare quello che vedono tutti, si cambiano i livelli nel programma e si
pubblica di nuovo.

![La pianta di un sito pubblicato: l'ortofoto al 65 %, le unità in verde, il pannello del gruppo Pietre aperto con colore, spessore e riempimento](../img/gui/web-site-looks.png)

## Nomi delle persone

Dalla 2.0.0 il sito non pubblica gli attributi in cui PyArchInit tiene il nome di una persona:

- `schedatore`, `direttore_us`, `responsabile_us`, `disegnatore`: chi ha schedato un'unità, chi ha diretto, chi era
  responsabile, chi ha disegnato;
- `responsabile`, `responsabile_scheda`, `compilatore`, `nome_compilatore`: chi è responsabile di un'unità
  topografica o di una scheda, chi l'ha compilata;
- `team_members`, la squadra di un'unità topografica, e `draa`, l'autore di un disegno nelle schede dei materiali.

Né quelli in cui tiene l'account di chi ha scritto una scheda: `last_modified_by`, `created_by`, `updated_by`,
`editing_by`. Restano fuori da tutto quello che il sito pubblica - unità, quote, disegni (un layer importato tra i
disegni porta le sue colonne), sezioni e prospetti, le schede delle unità, quello che aggiungono i plugin (i loro
layer, tabelle e legende). Nel progetto e in PyArchInit non cambia niente: i nomi restano lì.

**La casella Nomi delle persone** (dalla 2.1.0, passo 1 del pannello, spenta in partenza; `ppg web build --people`,
`export_site(people=True)`): spuntata, i nomi vanno nel sito - gli attributi qui sopra dovunque il sito li
pubblicherebbe, e nelle schede delle unità il gruppo *Persone* con `schedatore`, `direttore_us` e `responsabile_us`.
Dalla 2.4.0, con la casella **Paradati e allegati**, mette anche gli autori dei siti (dall'archivio dei paradati di
PyArchInit) in fondo alla pagina, dopo la licenza.
Gli account di chi ha scritto una scheda non vengono mai pubblicati, spuntata o no. Un sito costruito con i nomi lo
dice in `site.json` (`"people": true`), il passo 4 li elenca tra quello che diventa pubblico e **Pubblica...** lo
dice nella sua conferma (*diventano pubblici i nomi delle persone delle schede e dei disegni*). Se il sito viene
costruito di nuovo tra **Controlla** e **Pubblica...** con più schede o con i nomi, la pubblicazione si ferma e
chiede un nuovo controllo. La casella decide solo gli attributi nominati qui: un nome scritto dentro un testo non
viene cercato, con la casella spuntata o no (sotto).

Un attributo si riconosce dal nome, maiuscole o minuscole e qualunque cosa ci sia tra le lettere (`Disegnatore`,
`Direttore US`, `direttore-us`, `nomeCompilatore`), anche come uno shapefile taglia un nome lungo: ai primi dieci
caratteri (`responsabi`, `nomeCompil`) o a otto e un numero (`responsa_1`, `lastModi_1`). Quello che contiene resta
fuori per intero; così una colonna il cui nome tagliato è quello di uno di questi campi, anche se conteneva altro
(`last_modified`, una data, tagliato in `last_modif`). Quello che il programma non fa:

- un nome che dice di più è un altro attributo e viene pubblicato (`disegnatore2`, `us_disegnatore`), e così una
  colonna che non è nell'elenco (`autore`, `rilevatore`), e così un nome che uno shapefile ha tagliato in una parola
  a sé (`Direttore US` tagliato in `Direttore`): togli quella colonna dal layer prima di importarlo, oppure lascia i
  disegni fuori dai prodotti del sito (passo 1);
- non cerca i nomi nei testi: un nome scritto altrove - nel titolo o nella descrizione del sito, in un'etichetta,
  in una nota, nel nome di un layer o di un disegno - viene pubblicato com'è scritto.

I siti costruiti con le versioni dalla 1.9.0 alla 1.10.2 contengono quegli attributi insieme agli altri: il pannello
di un clic e i file sotto `data/` mostrano, per esempio, chi ha disegnato un'unità (la 1.9.0 costruiva il sito, da
mettere online a mano; dalla 1.10.0 lo pubblica il programma). Per togliere i nomi da un sito già online:

1. Costruisci di nuovo il sito (passo 2) e pubblicalo di nuovo (passo 4) con la 2.0.0 o successiva: l'indirizzo
   principale e i dati danno allora i file nuovi (i dati entro l'ora della loro cache).
2. Cancella le versioni pubblicate prima (i *deployment*). Cloudflare Pages le conserva, ognuna a un indirizzo suo
   (`<hash>.<nome>.pages.dev`, quello che wrangler stampa): pubblicare di nuovo cambia quello che mostra
   `<nome>.pages.dev` e le lascia dove sono, quindi la copia pubblicata prima si apre ancora al suo indirizzo.
   `npx wrangler pages deployment list --project-name <nome>` le elenca e
   `npx wrangler pages deployment delete <id> --project-name <nome>` ne cancella una (comandi di Cloudflare, letti
   sulla sua documentazione il 15 novembre 2026).

Oppure usa **Rimuovi dal web...** ([Cancellare il sito](#cancellare-il-sito)), che cancella il progetto con tutte le
sue versioni pubblicate, e pubblica di nuovo.

Un sito messo online in un altro modo - la sua cartella copiata su un server, un repository dietro GitHub Pages - si
sostituisce lì con la cartella costruita di nuovo. Dove l'hosting conserva quello che era pubblicato prima, i nomi
restano lì: un repository Git, per esempio, tiene i file precedenti di `data/` nella sua storia finché la storia non
viene riscritta o il repository rifatto.

## Limitare chi può aprire il sito: Cloudflare Access

Il programma pubblica un sito pubblico. Per farlo aprire solo ad alcune persone, imposta **Cloudflare Access** (Zero
Trust) nella dashboard, dopo la pubblicazione:

1. *Workers & Pages* > il progetto > *Settings* > **Enable access policy**: protegge gli indirizzi di anteprima.
2. Per proteggere anche l'indirizzo principale `<nome>.pages.dev`: *Manage* sulla regola appena creata, poi in *Access >
   Applications* apri l'applicazione, *Configure*, e in *Public hostname* cancella l'`*` dal campo *Subdomain* (i passi
   di Cloudflare: [Known issues di Pages](https://developers.cloudflare.com/pages/platform/known-issues/)).
3. Scrivi chi può entrare (per esempio un elenco di indirizzi e-mail, che ricevono un codice per e-mail).

I dati in R2 dietro l'indirizzo r2.dev non si possono proteggere con Access: con un sito riservato usa un dominio per il
bucket e proteggi anche quello con Access, oppure tieni tutto il sito su Pages.

## Cancellare il sito

Dalla 1.10.2 il passo 4 ha **Rimuovi dal web...**, che compare quando la cartella del sito registra una pubblicazione
(il file `.ppg-publish.json` che il programma scrive lì). Il programma cancella solo quello che ha pubblicato lui da
quella cartella:

- il progetto Cloudflare Pages, con tutte le sue versioni pubblicate: l'indirizzo del sito smette di funzionare;
- l'indirizzo pubblico r2.dev del bucket, solo se l'ha acceso il programma;
- i file che ha inviato al bucket R2, uno per uno; gli altri file del bucket non si toccano mai;
- il bucket stesso solo se spunti **Elimina anche il bucket**, attivo solo quando il bucket l'ha creato il programma,
  e solo dopo che tutti i file inviati sono stati cancellati (un bucket con altri file non si cancella).

Un dominio tuo collegato al bucket non si tocca mai, e la cartella del sito sul computer resta. La finestra elenca
cosa si cancella, dice che non si può annullare e attiva il pulsante solo dopo che hai scritto il nome del progetto.
La rimozione va come la pubblicazione: i passi nel log, **Annulla** la ferma. Segue l'ordine dell'elenco: per primo
il progetto Pages, così l'indirizzo del sito smette di rispondere prima della rimozione, più lenta, dei dati. Se la
annulli o un passo non riesce, premi di nuovo **Rimuovi dal web...**: riprende da quello che resta. Quando tutto è
andato, la registrazione nella cartella si cancella e il progetto dimentica l'indirizzo.

wrangler guarda solo nell'account Cloudflare a cui è collegato. Un progetto o un bucket che lì non trova conta come
rimosso, e il programma lo dice: una finestra nell'applicazione, una riga `note:` dalla riga di comando, con il suo
nome e l'indirizzo registrato dalla pubblicazione. Se il sito o i suoi dati rispondono ancora a quell'indirizzo, sono
in un altro account: cancellali dalla dashboard di quell'account (*Workers & Pages*, *R2*).

Pubblicare di nuovo la cartella dopo una rimozione rimasta a metà ricrea quello che era stato rimosso: la rimozione
successiva riparte dall'inizio.

I siti pubblicati prima della 1.10.2 non annotavano se il bucket o il suo indirizzo r2.dev li aveva creati o accesi il
programma: per quelli restano entrambi come sono (la finestra lo dice); spegnili dalla dashboard se vuoi.

A mano, dalla dashboard: *Workers & Pages* > il progetto > *Settings* > **Delete project**; *R2* > il bucket >
cancella gli oggetti, poi il bucket, oppure spegni il suo indirizzo pubblico in *Settings*.

## Dalla riga di comando

    ppg web login cloudflare                                             # il tuo wrangler login (dalla 1.10.1)
    ppg web publish cloudflare CARTELLA_SITO --project NOME --dry-run      # il piano, nulla eseguito né inviato
    ppg web publish cloudflare CARTELLA_SITO --project NOME --yes-public
    ppg web publish cloudflare CARTELLA_SITO --project NOME --bucket NOME-dati --yes-public
    ppg web publish cloudflare CARTELLA_SITO --project NOME --yes-public --yes-true-coordinates   # sito con --frame crs
    ppg web unpublish cloudflare CARTELLA_SITO [--delete-bucket] [--yes]   # lo cancella da Cloudflare (dalla 1.10.2)

`ppg web login cloudflare` non fa nulla quando wrangler ha già l'accesso; altrimenti avvia `wrangler login` (`--timeout`
secondi, 600 se non indicato; Ctrl+C lo ferma) e scrive solo se è riuscito.
`--yes-public` è obbligatorio; un sito costruito con le coordinate vere chiede anche `--yes-true-coordinates`. Altre
opzioni: `--data auto|pages|r2`, `--data-url https://...` (un dominio del bucket), `--origin https://...` (un altro
indirizzo della pagina autorizzato a leggere il bucket), `--record PROGETTO.ppg` (conserva l'indirizzo nel progetto).

I comandi di wrangler che il programma esegue, in ordine: `whoami --json`; `pages project list --json` e, per un
progetto nuovo, `pages project create NOME --production-branch main` (di nuovo con `--force` quando wrangler 4.173 o
successivo lo passa a Workers e lì fallisce, come dice wrangler stesso); con R2: `r2 bucket info BUCKET` (e `r2 bucket
create BUCKET` se manca), `r2 object put BUCKET/CHIAVE --file FILE --content-type TIPO --cache-control "public,
max-age=3600" --remote` per ogni file nuovo o cambiato, `r2 object delete BUCKET/CHIAVE --remote` per ogni file che non
c'è più, `r2 bucket dev-url enable BUCKET -y` e `r2 bucket dev-url get BUCKET` (senza un dominio), `r2 bucket cors set
BUCKET --file REGOLA.json -y`; per ultimo `pages deploy CARTELLA --project-name NOME --branch main --commit-dirty=true`.

`ppg web unpublish cloudflare` scrive cosa cancellerà e, senza `--yes`, chiede di scrivere il nome del progetto;
`--delete-bucket` cancella anche il bucket (solo se l'ha creato il programma); `--record PROGETTO.ppg` fa dimenticare
l'indirizzo al progetto quando tutto è andato. Esce con codice 1 se qualcosa non è stato cancellato: avvialo di nuovo
per continuare. I comandi di wrangler, in ordine: `pages project delete NOME --yes`, `r2 bucket dev-url disable
BUCKET -y` (se l'indirizzo l'ha acceso il programma), `r2 object delete BUCKET/CHIAVE --remote` per ogni file inviato
dal programma, per ultimo `r2 bucket delete BUCKET` (se chiesto e permesso). Un progetto o un bucket che wrangler non
trova nel suo account è scritto come `not found in this Cloudflare account (it counts as removed)`, con una riga
`note:` che indica l'indirizzo da controllare.

Il sito stesso si costruisce con `ppg web build` ([Il rilievo come sito web](../api.it.md#il-rilievo-come-sito-web)).
Dalla 2.1.0, con le schede delle unità e i nomi delle persone:

    ppg web build PROGETTO.ppg CARTELLA_SITO --pyarchinit                         # le schede, database di config.cfg
    ppg web build PROGETTO.ppg CARTELLA_SITO --pyarchinit --url DATABASE          # un percorso SQLite o un URL SQLAlchemy
    ppg web build PROGETTO.ppg CARTELLA_SITO --pyarchinit --usm-heights relative  # none (predefinito), relative, absolute
    ppg web build PROGETTO.ppg CARTELLA_SITO --people                             # anche i nomi delle persone
    ppg web build PROGETTO.ppg CARTELLA_SITO --pyarchinit --paradata              # dalla 2.4.0: paradati, allegati, licenza
    ppg web build PROGETTO.ppg CARTELLA_SITO --no-page                            # dalla 2.5.0: senza la pagina iniziale

`--pyarchinit` legge le righe di `us_table` dei siti delle unità (il database del `config.cfg` di PyArchInit, o
`--url`), scrive `records: N of M units` e, per ogni unità senza scheda, il suo chunk e il motivo (`no number`, `no
site`, `no row`, `several rows`). Quando il database non si legge scrive `PyArchInit cannot be read: ...` e termina
con il codice 1, senza costruire niente - a differenza del pannello, che costruisce il sito senza le schede e lo dice
nel pannello Log. `--usm-heights` è la scelta delle quote delle USM ([sopra](#schede-e-volumi-delle-us)); con
`--frame crs` le due quote vanno come sono scritte, qualunque cosa dica; `--people` funziona con o senza
`--pyarchinit` (anche i nomi dei disegni). `--product proxies` sono i volumi delle US, tra i prodotti presi in
partenza.

`--paradata` (dalla 2.4.0, spenta in partenza, come la casella) aggiunge a `--pyarchinit` i paradati, gli allegati e
la licenza ([sopra](#ricostruzioni-paradati-e-allegati)); senza `--pyarchinit` lo dice e non ne pubblica nessuno.
Dopo la dimensione del sito scrive `paradata: N records, M attachments (X MB)`, poi ogni elemento lasciato fuori con
il suo motivo, i siti trattenuti (`paradata held by an embargo until AAAA-MM-GG: ...`, `the embargo date of ...
cannot be read`, `the paradata store of ... is not found`, `the paradata store of ... cannot be read`), ogni file pubblicato con i suoi metadati (`metadata not
removed`) o lasciato fuori, i problemi incontrati (`problem: ...`) e perché non è scritta una licenza. Quando i
paradati non si leggono dal database il sito è costruito senza, e l'errore è stampato. `--product looks` sono gli
aspetti delle ipotesi (con `proxies`), anche loro tra i prodotti presi in partenza.

## Altri hosting

- **Qualsiasi hosting statico** (un server dell'università, Netlify, un bucket S3...): copia la cartella del sito così
  com'è. L'host dovrebbe rispondere alle richieste per intervalli (`Accept-Ranges: bytes`) per i raster grandi; senza,
  il visualizzatore prende ogni file intero fino a 50 MB.
- **GitHub Pages**: il sito pubblicato può essere al massimo di 1 GB, con un limite morbido di 100 GB di traffico al
  mese e di 10 build all'ora ([limiti di GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits));
  Git rifiuta i file sopra 100 MB. Va bene per rilievi piccoli: metti la cartella in un repository e attiva Pages.
- **Tailscale** per un'anteprima riservata ai colleghi: avvia `ppg web serve CARTELLA_SITO` e, in un altro terminale,
  `tailscale serve 8765` (lo vedono solo i computer della tua tailnet) - oppure `tailscale funnel 8765` per aprirlo a
  internet per un po'.
