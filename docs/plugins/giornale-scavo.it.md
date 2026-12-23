# Giornale di Scavo

Il plugin *Giornale di Scavo* porta nel progetto i punti battuti in RTK con l'app Giornale di Scavo, per
iPhone e Android: i target che georiferiscono il modello, le quote, i reperti e i limiti delle unità
stratigrafiche. Legge lo ZIP che l'app esporta per un sito, senza CSV e senza colonne da abbinare: ogni
punto va al suo posto secondo il tipo scelto nell'app, portato dall'antenna al terreno e nel sistema di
riferimento del chunk. Le schede US dello stesso ZIP, con i loro rapporti, vanno in PyArchInit.

Questa pagina descrive la versione 0.2.0 del plugin, che richiede pyarchinit-photogrammetry 2.5.5 o
successiva. Il README e il codice sono nel
[repository dei plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/giornale-scavo).

<figure markdown="span">
  ![La tabella dei punti di un sito prima dell'importazione](../img/plugins/giornale-scavo/table.png)
  <figcaption>La tabella di <em>Plugin > Giornale di Scavo > Importa un sito...</em> con un sito di prova:
  cinque target, uno dei quali di verifica, due quote, un reperto, i quattro vertici del limite della US 13
  e un punto preso con il GPS del telefono, escluso.</figcaption>
</figure>

## In breve

1. Nell'app dai a ogni punto il suo tipo e, ai target, l'ID stampato; poi esporta il sito in ZIP.
2. Nel programma apri il progetto e allinea le foto.
3. *Flusso di lavoro > Marker e riferimenti > Rileva marker codificati...*, con il tipo dei target stampati.
4. *Plugin > Giornale di Scavo > Importa un sito...* e scegli lo ZIP.
5. Controlla la tabella, poi *Importa*: il modello viene georiferito sui target.

## Che cosa fa

| Punto nell'app | Nel progetto |
|---|---|
| Target | le coordinate del marker con lo stesso ID stampato, altrimenti con lo stesso nome; punto di controllo o di verifica |
| Quota | un punto 3D nel layer *Rilievo: quote* |
| Reperto | un punto 3D nel layer *Rilievo: reperti* |
| Limite US | un poligono della US, con i vertici nell'ordine in cui sono stati battuti; tipo, area e definizione vengono dalla sua scheda |
| Scheda US | una scheda di PyArchInit, con i suoi rapporti: solo quando lo chiedi ([Schede US](#forms)) |
| Altro | un punto 3D nel layer *Rilievo: altri punti* |

I punti 3D sono [disegni liberi](../gui/drawing.md): si vedono sulla pianta e sul modello, e portano con sé
US, nota, tipo di fix, precisioni, satelliti, data e sistema del rilievo.

## Che cosa serve prima { #before }

* **Il plugin**, installato dal programma: vedi [Guide ai plugin](guides.md#install).
* **Lo ZIP del sito**, esportato dall'app. Il plugin lo legge soltanto, non lo modifica.
* **I target stampati**, se vuoi georiferire il modello: *Flusso di lavoro > Marker e riferimenti > Stampa
  fogli di target...*. Servono almeno tre target di controllo, ben distribuiti; uno in più, di verifica,
  misura l'errore.

!!! warning "Gli ID devono esistere nel tipo di target"
    Ogni tipo di target ha un numero fisso di codici. `aruco_4x4_50`, il predefinito, va da 0 a 49: il
    target 101 non c'è. Per numeri più alti stampa un tipo più grande, per esempio `circular_12bit` (da 1 a
    161, gli stessi di Metashape) o `aruco_4x4_250` (da 0 a 249), e scegli lo stesso tipo quando rilevi i
    marker ([Target codificati](../gui/photos-markers.md#target-codificati)).

## Passo per passo { #steps }

### 1. Nell'app { #app }

Per ogni punto scegli il tipo. A un target scrivi l'ID stampato e indica se è di controllo o di verifica; a
quote, reperti e limiti scrivi il numero di US. I limiti si battono girando attorno all'unità: il contorno
si chiude nell'ordine in cui prendi i punti.

### 2. La tabella { #table }

| Colonna | Che cosa mostra |
|---|---|
| *Punto* | il nome; la spunta dice se viene importato |
| *Tipo* | che cos'è il punto: si può cambiare |
| *ID target* | l'ID stampato: si può scrivere o correggere |
| *US* | il numero dell'unità: si può scrivere o correggere |
| *Contorno* | per un limite, a quale contorno della US appartiene ([Più contorni](#outlines)) |
| *Verifica* | il target misura l'errore e non entra nella georeferenziazione |
| *Fix*, *Precisione* | la qualità della posizione, in pianta e in quota |
| *Nota* | la nota scritta nell'app |
| *Va in* | dove finirà il punto; per un target già trovato, il marker e in quante foto si vede |

Le modifiche valgono per l'importazione: lo ZIP resta com'è. Sotto la tabella il programma dice in quale
sistema arrivano i punti, oppure che cosa va corretto prima di importare.

* **Punti esclusi.** Quelli che non sono *RTK Fix* - un *RTK Float*, il GPS del telefono - partono senza
  spunta: la loro precisione va dai decimetri ai metri. Spuntali se ti servono lo stesso.
* **Punti senza tipo.** Un sito esportato da una versione dell'app che non aveva ancora i tipi si legge
  ugualmente: il tipo è proposto dal nome (`T1`, `Q1`, `R1`, `US12_1`) o dalla nota. Controllalo.

### 3. Target e georeferenziazione { #targets }

I target passano ai marker, e il programma aggiorna la georeferenziazione se le foto sono allineate. Se un
target non ha ancora un marker, il plugin ne crea uno con le sue coordinate. Per completarlo:

* rileva i marker nelle foto e **importa di nuovo lo stesso ZIP**: le coordinate passano ai marker trovati;
* oppure metti il marker a mano sulle foto ([Foto e marker](../gui/photos-markers.md)).

Dopo l'importazione controlla gli errori dei marker nel pannello dei riferimenti: un target scambiato con
un altro si riconosce da un errore molto più grande degli altri.

### 4. Più contorni della stessa US { #outlines }

Nello ZIP un limite è una serie di punti con lo stesso numero di US: due contorni separati della stessa
unità non si distinguono. Scrivi 1 nella colonna *Contorno* per i punti del primo, 2 per quelli del
secondo. Ogni contorno vuole almeno tre punti. Un contorno che si incrocia viene importato e segnalato alla
fine: di solito un vertice è stato battuto fuori ordine.

### 5. Importare di nuovo { #again }

Lo stesso sito, esportato di nuovo dopo altri rilievi, aggiunge i punti nuovi e aggiorna quelli già
importati, senza doppioni. Un punto rinominato o corretto nell'app resta lo stesso punto. I campi che hai
aggiunto a mano ai disegni e alle US restano; le coordinate e i dati del rilievo tornano quelli dell'app.
Un punto cancellato nell'app non viene tolto dal progetto.

## Schede US in PyArchInit { #forms }

*Plugin > Giornale di Scavo > Schede US in PyArchInit...* scrive le schede dello ZIP nel database a cui il
programma è collegato (pannello *PyArchInit*). È un passo a parte: importare i punti non tocca il database.

<figure markdown="span">
  ![Le schede US di un sito prima di scriverle in PyArchInit](../img/plugins/giornale-scavo/forms.png)
  <figcaption>Le due schede del sito di prova, tutte e due nuove, con il loro rapporto.</figcaption>
</figure>

1. Controlla il **sito**: il programma propone quello del progetto, altrimenti il nome del sito nell'app. Se in
   PyArchInit non esiste, sotto la tabella si legge che verrà creato.
2. Scrivi l'**area** delle schede che nell'app non ce l'hanno. Se nel sito c'è già una sola US con quel numero,
   vale la sua area.
3. Togli la spunta alle schede che non vuoi, poi *Scrivi in PyArchInit*.

* **Quello che è già in PyArchInit non viene mai cambiato.** Una scheda già presente resta com'è; con *Completa
  i campi vuoti delle schede già presenti* il plugin riempie solo i campi vuoti.
* **I rapporti** vanno in tutte e due le schede: *Taglia* nella 13, *Tagliato da* nella 12. Se fra le due US il
  database ha già un rapporto diverso, resta quello e il riepilogo lo dice. Un rapporto con una US senza scheda
  viene saltato e segnalato.
* **I campi** vanno nella colonna corrispondente: definizione, descrizione, interpretazione, datazione, colore,
  consistenza, quote minima e massima, misure, responsabile. Quelli senza una colonna loro - Munsell, fase,
  tipo di sedimento, potenza, date di apertura e chiusura - vanno nelle osservazioni, ognuno con il suo nome.
* **I poligoni** delle US si salvano in PyArchInit con i comandi del programma ([PyArchInit](../pyarchinit.md)):
  prima controlla che area e numero del poligono siano quelli della scheda.

## Coordinate e quote { #coordinates }

* **Dall'antenna al terreno.** L'app conserva la posizione dell'antenna. Il plugin toglie l'altezza
  dell'asta, anche inclinata; sposta il punto in pianta solo se l'app ha potuto misurare la direzione
  dell'inclinazione.
* **Il sistema dei punti.** Ogni punto dice in quale sistema è stato preso, per esempio RDN2008 per le reti
  RTK italiane. Se non lo dice, il plugin lo chiede: non lo prende mai per WGS 84.
* **Il sistema del chunk.** I punti sono convertiti in quello. Un chunk in coordinate locali o in gradi
  passa al fuso UTM del luogo: in Italia RDN2008 / UTM.
* **Le quote** vengono da quelle ellissoidiche. In un chunk con quote sul geoide il programma le converte, e
  gli serve la griglia del geoide
  ([Quote sul geoide](../gui/photos-markers.md#quote-sul-geoide-e-sistema-del-rilievo)).
* **La quota s.l.m. del ricevitore** resta fra i dati del punto. *Usa la quota s.l.m. del ricevitore invece
  di quella ellissoidica* la mette al posto dell'altra: solo se tutte le altre quote del progetto sono sullo
  stesso geoide del ricevitore.
* **Se il modello viene georiferito di nuovo**, i punti battuti restano sulle loro coordinate.

## Dalla riga di comando { #cli }

```bash
ppg plugin giornale-scavo scavo.ppg sito.zip --dry-run
ppg plugin giornale-scavo scavo.ppg sito.zip
ppg plugin giornale-scavo scavo.ppg sito.zip --crs EPSG:6706 --chunk "Chunk 2"
```

| Opzione | Che cosa fa |
|---|---|
| `--dry-run` | elenca i punti e che cosa diventano, senza cambiare nulla |
| `--chunk` | il nome del chunk (quello attivo, come predefinito) |
| `--crs` | il sistema dei punti che non lo dichiarano |
| `--all` | importa anche i punti che non sono *RTK Fix* |
| `--sea-level` | usa la quota s.l.m. del ricevitore |

Il comando salva il progetto. Tipi, ID e contorni si correggono solo nella tabella del programma.

Le schede US hanno un comando loro, che vuole sempre il database:

```bash
ppg plugin giornale-scavo-us sito.zip --database scavi.sqlite --dry-run
ppg plugin giornale-scavo-us sito.zip --database scavi.sqlite --sito "Il mio scavo" --area 1
```

| Opzione | Che cosa fa |
|---|---|
| `--database` | il file SQLite di PyArchInit, o l'indirizzo di un database PostgreSQL |
| `--config` | al posto di `--database`: il `config.cfg` di PyArchInit |
| `--sito` | il sito di PyArchInit (come predefinito, il nome del sito nell'app) |
| `--area` | l'area delle schede che non la dicono (1, come predefinito) |
| `--fill` | completa i campi vuoti delle schede già presenti |
| `--dry-run` | elenca le schede e dice quali sono nuove, senza scrivere nulla |

## Se qualcosa non va { #problems }

| Messaggio | Che cosa fare |
|---|---|
| *non è un sito esportato dal Giornale di Scavo* | scegli lo ZIP esportato dall'app, senza scompattarlo e ricomprimerlo |
| *Il sistema di riferimento non è dichiarato per...* | sceglilo nell'elenco sotto la tabella: è quello della rete RTK usata |
| *Lo stesso target è battuto più volte* | lascia la spunta a un solo punto, il migliore |
| *Il target ... corrisponde a più marker* | unisci i marker doppi o rinominane uno |
| *Il modello non è georiferito: servono almeno 3 target...* | rileva prima i marker nelle foto; oppure importa solo i target, e il resto dopo |
| *... contorno ...: ne servono almeno 3* | un contorno ha meno di tre punti: aggiungili o togli la spunta |

## Limiti { #limits }

* Foto, diario, capisaldi e punti di livellazione non vengono importati.
* Il plugin legge dall'app e non scrive verso l'app.
* I contorni sono poligoni in pianta: le quote minima e massima dei vertici restano fra i dati della US.
