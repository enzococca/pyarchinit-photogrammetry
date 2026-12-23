# Blender ed EMtools

Il plugin *Blender ed EMtools* porta i proxy 3D delle unità stratigrafiche, il rilievo fotogrammetrico e
le camere allineate con le loro foto in [Blender](https://www.blender.org) e nell'Extended Matrix di
[EMtools](https://github.com/zalmoxes-laran/EM-blender-tools), l'add-on di Blender dell'Extended
Matrix (E. Demetrescu, CNR-ISPC), e li tiene aggiornati mentre il lavoro va avanti, come il
collegamento con QGIS tiene aggiornati i disegni in QGIS. Ciò che si modella in Blender torna nel
programma come proxy della sua unità, con il suo volume. La matrice resta dove viene scritta: l'em.json
del sito, esportato da PyArchInit, scritto da EMStudio ed EMtools, o creato dal plugin stesso dalle schede US
del database PyArchInit collegato. Il plugin lo legge, dà a ogni proxy
il nome della sua unità nella matrice (il nome con cui EMtools abbina un proxy) e scrive i file dove un
progetto EM li tiene.

**Video** - *Proxy delle unità in Blender con EMtools* (0:57) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-blender-em.jpg" src="https://ppg-video.pyarchinit.com/pl-blender-em.mp4" width="100%"></video>

Questa pagina descrive la versione 0.6.1 del plugin, che richiede pyarchinit-photogrammetry 2.4.0 o successiva, anche per
le [ricostruzioni su richiesta](#reconstructions). README e codice sorgente sono nel
[repository dei plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/blender-em).

<figure markdown="span">
  ![Il progetto EM in Blender: rilievo, proxy per epoca, camere, un'unità virtuale modellata in Blender](../img/plugins/blender-em/em-project.jpg)
  <figcaption>Il progetto EM scritto dal plugin, in Blender. (a) Il rilievo della trincea con i proxy
  delle unità e le 28 camere allineate. (b) I proxy colorati secondo l'epoca della loro unità
  nell'em.json: il riempimento scavato (US 2, in trasparenza), il muro (USM 3), i due strati sotto il
  piano (US 4, US 5). (c) L'alzato del muro com'era (USVs 101, un'unità virtuale), modellato in Blender
  sul moncone del muro, mandato al programma e ripreso come proxy della sua unità, con il suo volume. I
  volumi sono quelli calcolati dal programma. Uno scavo sintetico, reso in Blender 5.2
  (Cycles).</figcaption>
</figure>

!!! note "L'esempio di questa pagina"
    Le figure vengono dallo scavo **sintetico** dei test del programma: una superficie con texture e
    target, una trincea profonda 0,35 m con dentro il moncone di un muro, 28 foto rese con una
    distorsione radiale e allineate, e un em.json scritto come lo scrive PyArchInit, con unità ed epoche
    inventate. Mostrano che cosa fa il plugin e non dicono nulla di un sito reale. Le scene sono state
    importate in Blender dallo script dal vivo del plugin; le figure sono state fatte con l'interfaccia
    italiana.

!!! note "Extended Matrix, EMtools, em.json"
    L'[Extended Matrix](https://www.extendedmatrix.org) è il grafo della stratigrafia di un sito: unità,
    rapporti, epoche, fonti e ricostruzioni. Il suo file di lavoro è l'**em.json** (da s3dgraphy 1.6):
    un file con uno o più grafi, letto da EMStudio, EMtools 1.6 ed Heriverse. Il GraphML (yEd) resta la
    via d'ingresso per le matrici disegnate a mano. In Blender un *proxy* è il solido di un'unità, un
    oggetto con il nome del suo nodo: EMtools lo colora per epoca, lo mostra e lo nasconde con la
    matrice e lo esporta per il web.

## In breve

1. Costruisci i proxy delle unità: *Strumenti > Archeologia > Proxy 3D delle US...* (le US disegnate, o quelle di un
   sito PyArchInit, tra il DEM e una base).
2. In PyArchInit (QGIS) esporta la matrice del sito: *Extended Matrix → Esporta progetto EM per
   EMStudio…* scrive `<sito>.em.json` nella cartella `EM` di un progetto EM, l'albero in cui il plugin
   scrive (*Extended Matrix → Esporta sito in em.json…* scrive il file da solo). Oppure, con il database
   PyArchInit collegato nel programma, senza passare da QGIS: *Crea l'em.json da PyArchInit...* scrive
   `<sito>.ppg.em.json` dalle schede US e lo collega al chunk ([sotto](#build)).
3. Nel programma, *Plugin > Blender ed EMtools > Collega l'em.json del sito...*: il pannello elenca le
   unità della matrice e il proxy abbinato a ciascuna.
4. *Apri in Blender (aggiornato dal vivo)*: i proxy vanno in `EM/proxies`, il rilievo in `RB`, e
   Blender si apre con loro; con EMtools 1.6 l'em.json è caricato e i proxy sono abbinati alle unità.
   Spunta prima *Camere e foto* per avere anche le camere allineate, ciascuna con la sua foto.
5. Continua a lavorare nel programma (ricostruisci un proxy, togline un altro, ricostruisci il
   modello): Blender segue entro un paio di secondi.
6. In Blender avvia la sincronizzazione di EMtools (*Sync*) e spunta *Sincronizza con EMtools* nel
   pannello: un proxy scelto in Blender seleziona la sua unità nel pannello, un'unità scelta nel
   pannello seleziona e inquadra il suo proxy in Blender.
7. Modella in Blender ciò che il programma non può costruire dai DEM (una ricostruzione, un'unità che
   non c'è più) e rimandalo con *Invia al programma* (il pannello *PPG* in Blender): entra nel chunk
   come proxy della sua unità, con volume, area e quote.
8. Oppure chiedi all'assistente di costruire la ricostruzione: la propone come unità virtuale, e tu la accetti o no
   ([Ricostruzioni su richiesta](#reconstructions)).

## Che cosa fa

| Passo | Che cosa dà | Utile per |
|---|---|---|
| Crea l'em.json da PyArchInit | `<sito>.ppg.em.json` dalle schede US del database collegato: unità, epoche, rapporti; collegato al chunk | una matrice per Blender, EMtools e il sito web senza esportare da QGIS |
| Collega l'em.json | le unità della matrice con la loro epoca, e il proxy del chunk abbinato a ciascuna; i proxy che la matrice non ha, e quelli ambigui, detti | controllare che ogni proxy abbia la sua unità prima di andare in Blender |
| Esporta nel progetto EM | `EM/proxies/<unità>.glb` per ogni proxy, con il nome del suo nodo; `RB/<chunk>/<chunk>.glb` il rilievo con i suoi colori o la texture; `ppg_scene.json` | EMtools, Heriverse, qualsiasi visualizzatore glTF; un progetto EM che tiene la sua geometria anche fuori da Blender |
| Apri in Blender | Blender sul progetto EM con lo script dal vivo del plugin; l'em.json caricato in EMtools 1.6 | modellare la ricostruzione (le unità virtuali) sui proxy reali e sul rilievo; render; il flusso di lavoro EM |
| Camere e foto | le camere allineate come camere di Blender, ciascuna con dietro la sua foto raddrizzata | modellare dove le foto lo mostrano; controllare un proxy sulla foto; render dal punto di vista di una foto |
| Aggiornamento dal vivo | ogni proxy ricostruito, ogni modello cambiato riscritti, e ricaricati da Blender | lavorare nei due programmi insieme senza esportare a mano |
| Sincronizza con EMtools | la selezione condivisa con EMtools 1.6 | leggere la scheda di un'unità scelta in 3D; trovare in 3D l'unità della matrice |
| Proxy in Blender | EMtools crea il proxy di un'unità che non ne ha, un parallelepipedo legato al suo nodo, dove l'unità è disegnata | cominciare il modello di un'unità che non ha proxy nel programma |
| Importa da Blender | gli oggetti mandati da Blender, nel chunk come proxy delle loro unità, con volume, area e quote | le misure di ciò che si è modellato in Blender, nelle tabelle, nelle sezioni del programma e in PyArchInit |
| Ricostruzioni su richiesta | ciò che chiedi all'assistente, costruito in Blender sui resti e proposto come unità virtuale; accettato, un'unità della matrice e un proxy del chunk | una prima ipotesi da guardare e ritoccare; il suo volume; le fasi di un edificio |

Che cosa resta altrove: la matrice si modifica in EMStudio, in EMtools o nelle schede di PyArchInit (le unità virtuali accettate vanno
in un file loro); le ricostruzioni si modellano in Blender, da te o dall'assistente; i proxy delle unità scavate li costruisce il programma
(*Strumenti > Archeologia > Proxy 3D delle US...*), come solidi tra due superfici con il loro volume.

## Che cosa serve prima { #before }

* **Il plugin**, installato dal programma: vedi [Guide ai plugin](guides.md#install).
* **I proxy delle unità nel chunk**, fatti con *Strumenti > Archeologia > Proxy 3D delle US...* (vedi
  [Proxy 3D delle US](../gui/archaeology.md#proxy-3d-delle-us)), e/o **un modello**. Senza nessuno dei due non c'è niente da mandare.
* **L'em.json del sito**, consigliato. Lo scrive PyArchInit (*Extended Matrix → Esporta sito in em.json…*, s3dgraphy 1.6), come
  EMStudio ed EMtools 1.6; il plugin lo crea dal database PyArchInit collegato
  ([Crea l'em.json da PyArchInit](#build)). Senza, i proxy tengono i nomi del programma (`US12`, `USM3`) ed EMtools li
  abbina solo se la sua matrice usa quei nomi.
* **Blender** 4.2 o successivo (provato con la 5.2), cercato dove è installato o scelto con *Scegli il
  programma Blender...* (o con la variabile `PPG_BLENDER`).
* **EMtools** in Blender, facoltativo. Con la **1.6** l'em.json è caricato da solo e la
  sincronizzazione dal vivo funziona; con la **1.5** (solo GraphML) i file, le camere, lo script dal
  vivo e il ritorno da Blender funzionano lo stesso, e la matrice si carica in EMtools a mano.
* **Un database PyArchInit collegato** nel programma, facoltativo: dà a ogni proxy il `node_uuid` della
  sua scheda US, l'id che PyArchInit dà all'unità nell'em.json, così l'abbinamento non dipende dai
  nomi.
* **Per le ricostruzioni su richiesta**, l'[assistente](../gui/assistant.md) impostato con un modello, e *rust-blender-mcp*, che si
  installa dal pannello ([Installazione](#recon-install)).
* **Per le camere**, le camere allineate del chunk con le loro foto dove il progetto dice che sono.

## I dati { #data }

### L'em.json { #emjson }

Il plugin legge l'em.json; scrive solo il suo, `<sito>.ppg.em.json`, quando lo crei da PyArchInit
([sotto](#build)), mai il file di PyArchInit o di EMtools. Del file usa:

* le **unità** (i nodi stratigrafici: US, USVs, USVn, SF, VSF, USD, TSU, serie...): il loro id, il nome
  (PyArchInit scrive `area.tipoNUMERO`, `1.US12`) e US, area e tipo della scheda che PyArchInit
  conserva con loro;
* la loro **epoca** (la prima), il cui colore diventa il colore del proxy;
* lo **spostamento** del progetto (il suo nodo di georeferenziazione), quando c'è;
* i **rapporti** fra le unità (dalla 0.3.0).

Un file con più grafi (PyArchInit ne scrive uno per saggio, se richiesto) è letto tutto; lo scaffale
degli asset e il corpus della documentazione sono lasciati fuori. È letto anche un file nella forma di
prima del contenitore (un grafo solo).

### Crea l'em.json da PyArchInit { #build }

Con il database PyArchInit collegato nel programma (il pannello *PyArchInit*), *Crea l'em.json da
PyArchInit...* - nel menu del plugin, nel pannello (*Crea em.json da PyArchInit...*) e sulla voce *Progetto EM
(Blender)* dello spazio di lavoro - crea l'em.json dalle schede US, così le unità arrivano a Blender, EMtools e al
sito web senza esportare da QGIS. Prende il sito del progetto (altrimenti il sito dei proxy, quello mostrato nel
pannello PyArchInit, o quello scelto), chiede dove scrivere **`<sito>.ppg.em.json`** (accanto al progetto di
norma, accanto all'em.json già collegato, in `EM/` quando si sceglie la cartella di un progetto EM; mai con il nome
del file di PyArchInit o di EMtools) e lo collega al chunk. Scrive la parte dell'*Esporta sito in em.json* di
PyArchInit che il plugin legge ed EMtools mostra:

* un'**unità** per scheda US, con il `node_uuid` della scheda come id e `<area>.<tipo><numero>` come nome
  (`1.USM2`), la descrizione, US, area, tipo e periodi;
* un'**epoca** per periodo e fase di `periodizzazione_table` (e quelli che le schede nominano), con le sue date e un
  colore; ogni unità nella sua prima epoca, sopravvissuta nelle successive fino al suo ultimo periodo;
* i **rapporti** delle schede come archi:

    | Nella scheda | Arco |
    |---|---|
    | *Copre* / *Coperto da* | `overlies` |
    | *Taglia* / *Tagliato da* | `cuts` |
    | *Riempie* / *Riempito da* | `fills` |
    | *Si appoggia a* / *Gli si appoggia* | `abuts` |
    | `>` / `<` | `is_after` |
    | *Uguale a* | `equals` |
    | *Si lega a* | `bonded_to` |

    Un rapporto scritto in tutte e due le schede (*Copre 2* nella US 1, *Coperto da 1* nella US 2) diventa un arco
    solo.

**Ciò che è elencato, non indovinato.** Alla fine un elenco dice ciò che non è diventato un arco (un'unità di un
altro sito o di un'area esclusa, un'unità senza scheda, una parola che la tabella non conosce), le scelte fra due
schede con lo stesso numero (US 2 e USM 2 della stessa area: la regola di PyArchInit, il tipo scritto nel rapporto,
altrimenti la prima scheda), le schede scritte due volte, un `node_uuid` condiviso da due schede e i cicli
dell'ordine nel tempo. Quegli archi sono scritti come dichiarati: la matrice si corregge in PyArchInit. Un file che
c'è già **non è mai sovrascritto senza chiedere** (da riga di comando, `--force`).

### L'abbinamento dei proxy con le unità { #pairing }

Ogni proxy del chunk è abbinato a una sola unità, in quest'ordine:

1. con il **`node_uuid` della sua scheda US**, quando un database PyArchInit è collegato: l'id
   dell'unità nell'em.json di PyArchInit;
2. con la **scheda**: lo stesso numero di US e lo stesso tipo (`USM` non è `US`), e la stessa area
   quando entrambi ne hanno una;
3. con il **nome**: `US12`, `1.US12`, o un nome di nodo che finisce con `.US12`.

Un'unità va a un solo proxy. Due unità possibili per un proxy non sono una scommessa: il pannello
elenca i candidati, e il proxy tiene il nome del programma finché l'area del proxy o delle schede non
dice quale. I proxy senza unità sono scritti con il nome del programma e segnati *non nella matrice*.

### Il progetto EM { #project }

```
<progetto>/EM/<sito>.em.json         la matrice (di PyArchInit, di EMStudio)
<progetto>/EM/proxies/<unità>.glb    un proxy per unità, con il nome del suo nodo
<progetto>/RB/<chunk>/<chunk>.glb    il rilievo (reality-based)
<progetto>/RB/<chunk>/foto/          le foto raddrizzate per le camere in Blender
<progetto>/ppg_scene.json            il manifest che lo script dal vivo segue
<progetto>/ppg_inbox/                ciò che Blender rimanda, finché il programma non lo prende
```

È l'albero standard di un progetto EM (s3dgraphy, EMtools 1.6). Quando l'em.json sta nella cartella
`EM` di un progetto, i file vanno in quel progetto; un em.json altrove li ha accanto a sé (`proxies/`,
`RB/`), come fa EMtools. Senza em.json il plugin chiede una volta la cartella del progetto e la
conserva con il chunk.

**Coordinate.** glTF ha la Y in alto; Blender lo riporta con la Z in alto all'importazione. Le
coordinate sono **spostate di un numero intero di metri**, perché un float32 tiene un quarto di metro a
quattromila chilometri: dello spostamento dell'em.json quando c'è, altrimenti dell'angolo più basso di
ciò che si scrive, arrotondato per difetto (per esempio `300000, 4500000, 99`). Una volta scelto, lo
spostamento resta per il progetto, così un aggiornamento non sposta mai ciò che Blender mostra; la scena
lo conserva (`ppg_shift`, e i `BL_x_shift`... che EMtools legge, quando non sono ancora impostati). Ciò
che torna da Blender è riportato nelle coordinate del chunk.

**File di altri programmi.** Un file è riscritto solo quando cambia ciò da cui viene (il proxy, il
modello, lo spostamento, il nome, il colore dell'epoca), e **mai sopra un file che un altro programma
ha scritto o cambiato** nello stesso posto: EMtools scrive in `EM/proxies` anche i proxy modellati in
Blender. Un file così resta com'è e il resoconto lo dice. Il file di un proxy tolto dal chunk è
cancellato solo se è ancora quello scritto dal plugin.

## Passo per passo nel programma { #program }

Il pannello *Blender ed EMtools* (*Plugin > Blender ed EMtools > Pannello Blender ed EMtools*, a destra)
mostra l'em.json collegato, il progetto EM, Blender e lo stato della sincronizzazione, i pulsanti, i tre
interruttori (*Aggiornamento dal vivo*, *Sincronizza con EMtools*, *Camere e foto*) e la tabella delle
unità: unità, tipo, epoca, proxy (il suo volume). La voce *Progetto EM (Blender)* sotto il chunk
nell'area di lavoro apre il pannello e ha le stesse azioni nel suo menu.

<figure markdown="span">
  ![Il pannello Blender ed EMtools con la sincronizzazione accesa e un'unità scelta in Blender](../img/plugins/blender-em/pane.png)
  <figcaption>Il pannello con l'em.json del sito collegato (5 unità, 3 epoche), l'aggiornamento dal vivo,
  la sincronizzazione e le camere accesi. Il muro, scelto in Blender, è selezionato nella tabella; sotto,
  la sua descrizione nella matrice e le misure del suo proxy. USVs 101 ha il proxy modellato in Blender.
  Qui la sincronizzazione parla con un host di prova che usa il protocollo di EMtools
  1.6.</figcaption>
</figure>

### 1. Collega l'em.json { #link }

*Collega em.json...*: il `.em.json` del sito; oppure *Crea l'em.json da PyArchInit...*, che scrive
`<sito>.ppg.em.json` dal database collegato e lo collega ([Crea l'em.json da PyArchInit](#build)). Il pannello elenca le unità della matrice con il proxy
abbinato a ciascuna, poi i proxy che la matrice non ha; un messaggio li nomina. Il collegamento è
conservato con il chunk (anche relativo al progetto, così un progetto spostato insieme al suo progetto
EM lo ritrova), e l'em.json è riletto ogni volta che cambia: esportato di nuovo da PyArchInit, salvato
da EMStudio.

### 2. Esporta nel progetto EM { #export }

*Esporta nel progetto EM* scrive i proxy e il rilievo e riporta ciò che ha scritto, ciò che era
invariato, ciò che ha lasciato com'era (file di un altro programma), i proxy non nella matrice, le foto
raddrizzate e lo spostamento. Il rilievo è il modello attivo del chunk, con la sua texture quando ce
l'ha.

### 3. Apri in Blender { #blender }

*Apri in Blender (aggiornato dal vivo)* esporta, poi avvia Blender sul progetto: il `.blend` più recente
nella cartella del progetto quando c'è, altrimenti una scena nuova (salvala lì, e si aprirà la volta
dopo). In Blender:

* i proxy sono nella collezione **PPG Proxy**, il rilievo in **PPG Rilievo**, le camere in **PPG
  Camere**; ogni oggetto conserva unità, area, tipo, epoca, id del nodo e volume come proprietà
  personalizzate (*Proprietà oggetto > Proprietà personalizzate*);
* la scheda **PPG** della barra laterale della vista 3D (tasto N) mostra il progetto, la revisione del
  manifest, *Dal vivo: sì/no*, il pulsante per ricaricare, *Invia al programma*, *Carica l'em.json in
  EMtools* e gli oggetti cambiati in Blender;
* con EMtools 1.6, in una scena nuova, l'em.json è caricato in EMtools da solo; i proxy sono abbinati
  alle unità per nome.

**Ciò che cambi in Blender non è mai sovrascritto.** Un oggetto i cui vertici non sono più quelli
importati dal plugin (un proxy modellato a mano) è *staccato*: la nuova versione del programma non lo
sostituisce, e il pannello lo elenca. Il materiale dato da EMtools (il colore dell'epoca) resta quando
la mesh di un proxy è sostituita.

### 4. Aggiornamento dal vivo { #live }

*Aggiornamento dal vivo* (acceso anche da *Apri in Blender*): ogni due secondi il programma guarda i
proxy, il modello e l'em.json del chunk attivo; quando qualcosa è cambiato riscrive il progetto EM in
background (senza finestra di avanzamento, e non mentre gira un'elaborazione) e Blender, che legge il
manifest ogni secondo, ricarica ciò che è cambiato. Un proxy ricostruito sostituisce la mesh del suo
oggetto, un proxy tolto scompare, il rilievo di un modello ricostruito sostituisce quello vecchio. Ciò
che Blender ha rimandato entra nel chunk nello stesso momento (vedi [sotto](#take)).

### 5. Sincronizza con EMtools { #sync }

EMtools 1.6 *ospita* la sincronizzazione dal vivo dell'Extended Matrix, quella che usa EMStudio: in
Blender avviala dal pannello di EMtools (*Sync*). Poi spunta **Sincronizza con EMtools** nel pannello.
Il programma si collega a Blender (`127.0.0.1`, porta 8788; un'altra porta con l'impostazione `port` del
plugin), dice quale matrice ha aperto (EMtools avverte quando i due non sono sullo stesso studio) e
chiede il grafo di EMtools: senza un em.json collegato, il pannello e i nomi dei proxy seguono quel
grafo.

* **Un proxy scelto in Blender** seleziona la sua unità nella tabella del pannello, con tipo, epoca e le
  misure del suo proxy (volume, area, quote) sotto la tabella.
* **Un'unità scelta nel pannello** seleziona e inquadra il suo proxy in Blender. EMtools deve accettare
  la selezione (il suo default: *Accept: everything* o *selection*).

Il programma manda la selezione e, quando glielo chiedi con *Proxy in Blender* (sotto), il comando di
EMtools che crea un proxy; non manda mai modifiche al grafo, che sono di EMtools e di EMStudio. Quando
Blender si chiude e si riapre, il programma si ricollega da solo.

### 6. Camere e foto { #cameras }

Con **Camere e foto** spuntato, la prossima esportazione (e *Apri in Blender*) scrive anche le camere
allineate del chunk:

* ogni **foto raddrizzata** con la calibrazione del suo sensore (ogni modello di camera del programma,
  anche i fisheye) e rimpicciolita, 2048 pixel sul lato lungo, in `RB/<chunk>/foto/`; la camera di
  Blender non ha distorsione dell'obiettivo, quindi la foto deve perderla prima;
* ogni **camera** in Blender, nella collezione *PPG Camere*: la sua posa nelle coordinate del progetto,
  la sua lunghezza focale e il suo punto principale sul fotogramma della foto, e la foto raddrizzata
  come immagine di sfondo. La dimensione del render è impostata sul fotogramma delle foto, una volta
  (una dimensione impostata a mano dopo resta).

Guarda attraverso una camera in Blender (selezionala, *Vista > Camere > Imposta oggetto attivo come
camera*, Ctrl Tastierino 0): il rilievo e i proxy stanno sulla foto, e una ricostruzione si modella dove
la foto la mostra. Una foto è riscritta solo quando cambiano la foto, la sua calibrazione o la
dimensione; togliendo la spunta, le camere e le loro foto vanno via alla prossima esportazione. Le foto
che il progetto non trova sono nominate nel resoconto, e le loro camere lasciate fuori.

<figure markdown="span">
  ![Una foto com'è stata scattata, poi i proxy attraverso la sua camera in Blender, sulla foto raddrizzata](../img/plugins/blender-em/camera-photo.jpg)
  <figcaption>(a) Una foto della trincea come è stata scattata, con la distorsione del suo obiettivo.
  (b) La stessa foto raddrizzata dal plugin, dietro la sua camera in Blender: i proxy visti attraverso la
  camera stanno dove la foto mostra le unità, il riempimento scavato (rosa) sulla trincea vuota, il muro
  sul suo moncone. (c) Un'altra camera, una foto quasi verticale. Il rilievo nasconde ciò che sta sotto
  terra, come nella foto. Foto sintetiche, rese in Blender 5.2.</figcaption>
</figure>

### 7. Da Blender di nuovo nel programma { #take }

Ciò che si modella in Blender torna nel chunk come proxy della sua unità:

1. In Blender modella il solido dell'unità (una ricostruzione, un'unità virtuale USVs o USVn, un'unità
   scavata e mai rilevata) e dai all'oggetto il nome della sua unità (`1.USVs101`, `USVs101`), oppure
   parti da un oggetto con il suo nodo (un proxy del programma, o uno creato da EMtools, sotto).
2. Selezionalo e fai **Invia al programma** nel pannello *PPG*; senza selezione sono mandati gli oggetti
   cambiati in Blender. Ognuno va in `ppg_inbox` accanto al manifest, come glTF, con l'id del suo nodo.
3. Nel programma, **Importa da Blender** (il pannello, o *Plugin > Blender ed EMtools > Importa i proxy
   da Blender*); con *Aggiornamento dal vivo* acceso avviene da solo entro due secondi.

Ogni oggetto diventa un proxy del chunk, come li fa *Strumenti > Archeologia > Proxy 3D delle US...*: un PLY nelle
coordinate del chunk, accanto agli altri, con

* l'**unità**: dall'id del suo nodo, altrimenti dal nome (anche con il codice del grafo che EMtools gli
  mette davanti, `SCAVO.1.US12`);
* il **volume**, quando il solido è chiuso: i buchi piccoli sono chiusi prima; una mesh aperta (una
  superficie, un foglio) non ha volume, e il resoconto lo dice;
* l'**area in pianta** e le **quote** del tetto e del fondo (le facce rivolte in su e in giù).

Un proxy del chunk con lo stesso nome è sostituito: il proxy costruito dai DEM lascia il posto a quello
modellato. Il pannello dei proxy della finestra, la tabella di questo pannello e il progetto EM seguono;
l'oggetto resta in Blender, ora come proxy del programma. Un proxy già pubblicato in PyArchInit è
nominato nel resoconto, *da ripubblicare in PyArchInit*: la sua geometria è cambiata.

### 8. Proxy in Blender { #emtools-proxy }

Per un'unità della matrice di cui il programma non ha il proxy, EMtools può cominciarne uno. Con la
sincronizzazione accesa, scegli le unità nella tabella e fai **Proxy in Blender**: il programma manda a
EMtools il suo comando `create_proxy_for_unit`, ed EMtools crea, per ciascuna, un parallelepipedo legato
al nodo dell'unità. Quando l'unità è disegnata nel chunk, il parallelepipedo è grande quanto l'unità
disegnata, nel suo mezzo, con il tetto sul DEM; altrimenti EMtools lo mette sul cursore 3D. Modellalo,
poi rimandalo con *Invia al programma*.

Il pulsante è attivo mentre la sincronizzazione è collegata, a meno che EMtools non dica di rifiutare i
comandi: in Blender spunta **Accept commands from EMStudio** nel pannello di sincronizzazione di EMtools
(è spento per default). Un'unità che ha già un proxy in Blender è detta, e lasciata com'è.

## Ricostruzioni su richiesta { #reconstructions }

L'assistente del programma può costruire in Blender, su richiesta, la parte perduta di una struttura: legge la matrice e misura i
resti, costruisce l'ipotesi accanto a essi e la propone come **unità virtuale** dell'Extended Matrix. Decidi tu: solo ciò che
accetti entra nella matrice e nel chunk. Servono pyarchinit-photogrammetry 2.4.0 o successivo, Blender 4.2 o successivo, un em.json
collegato al chunk e *rust-blender-mcp*, un programma libero che collega l'assistente a Blender. Il resto del plugin funziona senza.

### Installazione { #recon-install }

Nel pannello, sotto *Ricostruzioni*, **Installa rust-blender-mcp...** dice che cosa sta per fare e chiede prima di farlo:

* scarica la versione 0.5.7 di [rust-blender-mcp](https://github.com/EL4CTEO/rust-blender-mcp) (6-7 MB, licenza Apache-2.0) dalla
  sua release su GitHub, ne controlla lo SHA-256 e la tiene nella cartella dei dati del plugin, `bin/rust-blender-mcp-0.5.7`;
* installa e attiva nel tuo Blender l'estensione **Blender MCP (Rust)**, che da allora parte con Blender. L'installatore di
  rust-blender-mcp tiene anche una copia di sé in una sua cartella del tuo account.

Blender deve essere chiuso. *Controlla l'installazione* mostra che cosa trova rust-blender-mcp. Per toglierlo: in Blender, *Modifica >
Preferenze > Estensioni*, rimuovi *Blender MCP (Rust)*; poi cancella la cartella del plugin qui sopra. **Windows su ARM**:
rust-blender-mcp non c'è per quel sistema; lì le ricostruzioni fatte su un altro computer si possono rivedere e accettare, non costruire.

### Come si chiede { #recon-ask }

1. *Apri in Blender*: l'assistente costruisce solo nel Blender aperto dal programma. Uno rimasto aperto da una sessione precedente
   non viene riconosciuto: salva e chiudilo prima.
2. Se vuoi, seleziona un'unità in Blender, poi chiedi nel pannello *Assistente*. Di' l'altezza, la forma e l'epoca, quando le conosci:
    * «Rialza il muro USM 12 fino a 2,40 m dalla sua base, con la pianta che ha. È di età romana.»
    * «Chiudi l'apertura tra USM 4 e USM 5 con un arco a tutto sesto spesso 30 cm, impostato sulla loro sommità.»
    * «Completa la struttura circolare di cui resta USM 8: stesso centro, spessore e altezza.»
    * «Ricostruisci il piano di calpestio antico nell'area di US 20: il terreno del rilievo 30 cm più in basso.»
    * «Ricostruisci la torre in due fasi: alta 4 m nella prima, rialzata a 6 m nella seconda.»
    * «Rialza la torre circolare USM 9 fino a 7 m dalla base, con la stessa scarpa che hanno i resti.»
    * «Rialza i muri della stanza USM 14 fino a 3 m, con le facce esterne inclinate di 5 gradi verso l'interno e quelle interne a piombo.»
    * «Rialza la torre ovale USM 101 fino a 6 m: faccia esterna un'ellisse di semiassi 7,5 e 5 m, quello lungo a 60 gradi, muro spesso 0,8 m.»
    * «Costruisci il recinto lungo USM 102 con la sommità 1,5 m sopra il terreno del rilievo.»
    * «Mettici intorno delle palme e un canale, per ambientare la scena.»
3. Ogni ipotesi compare nel pannello come una scheda: tipo, epoca, che cosa completa o su che cosa poggia, dimensioni, volume, su che
   cosa si basa e che cosa è supposto. Correggi il tipo, l'epoca, l'area, o di' che è un'aggiunta posteriore.
4. **Accetta**: diventa un'unità della matrice (USVs, USVn o VSF, con il primo numero libero) e la sua geometria un proxy del chunk.
   Con un database PyArchInit collegato si può scrivere anche la sua scheda US: una scheda che c'è già non viene mai cambiata.
   **Ritocca in Blender** seleziona i suoi oggetti perché tu ci lavori; **Aggiorna da Blender** porta nel chunk la nuova forma.
   **Scarta** toglie i suoi oggetti da Blender, e lì un Ctrl+Z li rimette. **Ritira** toglie un'ipotesi accettata dalla matrice e
   dal chunk. Quando più ipotesi non hanno altro da scegliere, **Accetta le N pronte...** le accetta insieme dopo averne mostrato i nomi: con
   *Realistico* acceso gli aspetti per il sito si preparano una volta sola alla fine, e si dividono lo spazio che il sito concede. Ciò che va storto con una non
   ferma le altre ed è detto con il suo nome; dopo *Annulla* leggi quante sono state accettate, e nessun aspetto viene preparato.

Chiedere di nuovo di un'ipotesi non ancora accettata («falla più alta») la sostituisce, e tiene ciò che avevi scelto.

Muri, torri, tratti di cerchio, muri ovali e archi li fa il plugin con le misure che dà il modello, sulla pianta dei resti: sono solidi chiusi, con il
loro volume. Le stanze dentro i muri restano vuote e, se i resti sono in più tratti, si alzano tutti; i tratti che si toccano sono tenuti a un
millimetro o due l'uno dall'altro dove si toccano, perché un taglio fatto poi in Blender (una porta, un corridoio) lasci il solido chiuso.
Un muro ovale si dà con il centro, i due semiassi esterni, l'azimut di quello lungo e lo spessore, uguale tutto intorno. La sommità di un muro
è in piano se la richiesta non dice altro: può salire da un punto a un altro (i muri laterali di una rampa), stare su un piano per tre punti, o
seguire l'altezza del rilievo, di un proxy o di un terreno fatto prima, tanti metri più su (un recinto 2 m sopra il terreno); non insieme a una
scarpa. Quando un taglio lascia aperto un solido la risposta lo dice subito, con l'altro modo di tagliare da provare.

**Sulla testa dei resti.** Ciò che si ricostruisce non copre ciò che esiste. Un muro, un anello o un ovale può *poggiare sui resti di
un'unità*: dillo all'assistente («rialza il muro USM 12 fino a 4 m partendo dalla testa dei resti»; il campo è `on` dello strumento `solid`, e a mano
si usano gli stessi strumenti). Il solido è allora solo ciò che manca:

* la sua base è la testa dei resti, pietra per pietra, letta dal modello del rilievo ogni 2,5 cm (dal proxy quando in Blender non c'è il
  rilievo) dopo avere tolto piante e punte più sottili di 25 cm, o di metà di un muro più sottile, e vi entra di 2,5 cm, perché non passi luce. Giunti
  e buchi più stretti di 25 cm sono scavalcati, non riempiti;
* le sue facce sono verticali, sulla pianta che hai dato. Dove i resti sono più in fuori ne resta in vista una risega; dove sono più in dentro la
  pianta rientra con loro in un metro circa di muro, per tutta l'altezza, perché non sporga mai da loro più di 5 cm. Un paramento sulla pianta che hai
  disegnato resta la faccia del muro anche se il nucleo dietro è più alto, purché il paramento sia conservato per più di quanto il nucleo lo supera;
  su resti più bassi di così - una fondazione, uno zoccolo - il muro va con la faccia più alta, e quelli restano in vista;
* dove il muro non c'è più - una breccia, un tratto intero - parte dal terreno. `z` è la quota più bassa a cui può scendere e la sommità.

Dietro un paramento più basso del resto, la scheda dice di quanto i resti sono più alti e quanto rientrano: se quella è una faccia vera, disegna la pianta su di essa, o il solido la copre. Quando il volume
del solido dista più del 25 % da ciò che manca sulla sua pianta (quella ricalcata, con `trace`), la proposta ti avverte: la pianta è più larga dei resti o fuori posto, o il solido è venuto male. Guardalo in Blender.

Un muro che segue una linea si dà con `path`: i suoi punti, lo spessore, chiuso o no. Un solo percorso attraverso i tratti e le lacune di un recinto fa
un muro solo. Il proxy dell'unità resta com'è; l'ipotesi lo completa nella parte *mancante*, e il suo volume è solo quella. Sulla scheda: per quanto
del contorno c'è sotto una faccia conservata, la luce al piede e quanto il solido entra (95 % e massimo, letti ogni centimetro e mezzo lungo il suo piede finito, sul rilievo com'è, giunti compresi; esclusi estremità rotte e angoli).
La risega è contata fino alla faccia conservata più esterna, anche un paramento più basso quando è conservato per più di quanto è sotto la testa. Non vale per archi, muri a scarpa,
inclinati o con la sommità in pendenza. Le sue misure sono in metri: anche il progetto deve esserlo. Ciò che il rilievo ha tra i resti e supera la sommità data resta dentro il solido.

Verticale è la scelta se non dici altro: i resti pendono e si gonfiano perché si sono mossi, o perché il muro era a scarpa, e il plugin non può
sapere quale dei due, quindi non porta la loro pendenza nell'ipotesi. Scegli la pianta che meglio si adatta alla testa, perché risega e sporgenza siano piccole: la scheda dà tutte e due
(mediana, 95 % e massimo). Chiedi facce che *seguono i resti* (`faces: "follow"`) quando la loro pendenza è quella dell'edificio: partono dal bordo
delle facce conservate e vanno alla pianta un centimetro ogni quattro di altezza, senza gradini.

Chiedi la pianta *ricalcata sui resti* (`faces: "trace"`: «rialza il muro sul suo bordo vero, non su un anello regolare») quando il muro non è mai stato regolare come la pianta che
disegni. La pianta fa allora da guida, entro 90 cm: è spostata sul bordo conservato come una curva regolare, senza le singole pietre, e le facce vi sono verticali. Di un muro che
gira attorno a un luogo si ricalcano **tutte e due le facce**, così è spesso quanto lo mostra il rilievo, dove è sottile e dove è grosso (da due terzi dello spessore dato a 40 cm in più). La faccia interna si
legge dove la superficie scende al riempimento; una testa più sottile di due terzi del muro è una sola faccia rimasta in piedi, e lì, come dove la faccia interna è sepolta o
scomparsa, la nuova va da ciò che è conservato prima a ciò che è conservato dopo. Dove è caduta la metà esterna, la faccia esterna è
rimessa alla distanza da quella interna che ha accanto alla rottura. La scheda dice di quanto si è spostata la pianta, lo spessore minimo, mediano e massimo (lontano da estremità,
angoli e bracci), per quanti metri la faccia interna non è stata letta e per quanti quella esterna è caduta. Una pianta che si sposterebbe più di 1,3 m, o cambierebbe molto una stanza, è rifiutata: disegnala più vicina. Dove lungo il muro corre un gradino più basso, disegna la guida vicino al bordo giusto: se gli sta tutta entro 35 cm non passa al gradino.

**Quanto copre.** A ogni proposta il plugin guarda le facce conservate delle unità che l'ipotesi completa o su cui poggia - linee in piano da 360
punti, fuori e dentro, e se il solido è entro 80 cm davanti a loro - e avverte quando ne nasconde più del 2 %. Le estremità rotte di un muro, contro cui va ciò che manca, non contano.
I resti più bassi di 30 cm non hanno facce da guardare: la risposta dice che non sono stati misurati. Una rampa o una scala contro
un muro ne nasconde una parte: sta a te dire se è giusto.

Se la proposta della parte mancante, fatta di un solo solido, ne nasconde più del 15 %, il plugin prova per conto suo, senza costruire niente, lo stesso solido da altre quote di partenza, sulla testa dei resti, e con la pianta ricalcata sul
bordo conservato. Se uno di questi ne nasconde la metà o meno, la proposta è rifiutata una volta e l'assistente riceve quella costruzione già pronta, con le due percentuali. Lo stesso vale per un solido che
non copre niente perché resta sospeso sopra i resti per più del 35 % della sua pianta. Un solido che parte più in alto può restare
sopra il terreno dove i resti sono più bassi: la risposta dice per quanti metri. Se vuoi proprio che i resti siano coperti, dillo, e la proposta è presa com'è.

**Piante regolari.** Il contorno che un rilievo dà di un muro è irregolare, e alzato com'è disegnerebbe scanalature per tutta l'altezza. I muri sono
regolari: la pianta presa da un'unità diventa, contorno per contorno, lati dritti con spigoli vivi, un cerchio o un'ellisse, o una curva liscia se nessuno di
questi va bene e il contorno non ha lati dritti, ogni vano con la sua forma; i lati quasi paralleli o quasi in squadra lo diventano. Senza che tu lo chieda si fa solo se nessun
punto della pianta si sposta di più di 10 cm. La risposta e la scheda dicono lo scarto massimo e quello medio dai resti. Una rientranza o una
sporgenza profonda meno di 10 cm si perde con il resto: chiedi «la pianta com'è nei resti» per tenere ogni irregolarità.

Se una forma regolare sposterebbe la pianta di più, la pianta resta com'è, e la risposta e la scheda dicono di quanto e dove, per esempio «fino a 31 cm sul lato nord
della faccia esterna, a 3,2 m dal capo ovest: forse una rientranza o una sporgenza, o una pietra caduta; così le irregolarità dei resti salgono per tutta l'altezza». Guarda lì. Se è costruita, lascia la pianta com'è; se è uno spigolo caduto o un vuoto, premi **Regolarizza la pianta (sposta fino a 31 cm a N)** sulla
scheda della proposta. Puoi farlo solo tu: il modello no, qualunque cosa dica la richiesta, e la risposta ti dice del pulsante. Il solido viene rifatto al suo posto, come farebbe un ritocco,
la scheda dice che è una tua scelta, il registro la conserva, e in Blender un solo Ctrl+Z la annulla. Allora la forma sta entro 10 cm da almeno tre quarti di ogni contorno (meno per un vano piccolo), e in nessun punto oltre 50 cm, o
oltre metà dello spessore del muro, e la scheda dice che può aver chiuso una rientranza o una sporgenza. Una pianta disegnata con pochi vertici non si tocca.

**Vani riempiti.** A volte un modello copia i vertici di una pianta e ne perde i vani. Se una proposta chiude vani dell'unità che completa, al modello viene detto una volta,
e se la ripete la scheda dice «Riempie 2 vani della pianta di 1.USM2». Solai, tetti e volte, per il nome o per la forma, non si
contano; un blocco costruito in filari sottili sì. Puoi accettarla lo stesso.

**Muri a scarpa.** Ciò che si rialza parte dalla pianta della *sommità* dei resti, il livello più alto dove sono ancora interi, e non dal
loro piede, che in un muro inclinato è più largo. Lì l'assistente legge di quanti gradi sono inclinate le facce esterne e quelle interne, dai
contorni a nove altezze nei due terzi superiori - il crollo al piede resta fuori -, con la differenza fra un tratto e l'altro; su meno di
30 cm di altezza, o se i tratti differiscono di più di 5 gradi, dice che la scarpa non si misura: dalla tu. Se le facce sono inclinate in modo diverso - una sola delle due di un muro dritto - dice da quanti gradi a quanti, perché una sola scarpa non le descrive. Non dà un numero neppure per una scarpa che cambia quanto è grande lei stessa, o che fa rientrare le facce
meno di due maglie del rilievo. **Conta dove è disegnato il contorno dell'unità**: su di esso il programma ritaglia il proxy dal modello di elevazione. Disegnato al piede del muro,
lascia le facce come sono nel rilievo; disegnato sul bordo della sommità, i lati sono quelli del taglio, verticali qualunque cosa faccia il muro, e la risposta dice che da lì non si leggono
né scarpa né pendenza: dalle tu. Pilastrini e tratti di muro che finiscono sotto la sommità, o più sottili di 10 cm quando le facce sono inclinate, non sono nella pianta, e la risposta dice quanti sono. Dove un anello - tondo o ovale, anche quando nessun cerchio gli si adatta - è perso per più di un quarto del giro, ciò che resta non distingue la pendenza dalla
scarpa: nessuna pendenza viene detta, le facce vicino ai capi della lacuna - che lì scendono - restano fuori, e se un lato delle facce è inclinato in modo diverso la risposta lo dice («da 4 a 12 gradi»)
e non dà un numero per l'altro. Con una lacuna più stretta pendenza e scarpa possono ancora essere dette, senza quelle stesse facce. Puoi dare la scarpa che vuoi,
per le facce esterne e per quelle interne: ogni faccia è piana e ha quell'inclinazione. Le facce interne sono quelle intorno
a una stanza, o quelle di un muro curvo che guardano verso il suo centro: di un muro dritto isolato sono tutte esterne, anche le due testate, e si inclinano allo stesso modo. Le estremità di un tratto di cerchio restano a piombo. Se le facce si incontrassero prima della sommità chiesta, il solido non si fa e
viene detta l'altezza a cui si ferma. Il contorno di un rilievo, fatto di lati di pochi centimetri, viene per questo semplificato, al più di 10 cm (meno in
un muro sottile), e la risposta dice di quanto.

**Torri che pendono.** Se una torre pende tutta intera, come dove ha ceduto il terreno, pendenza e scarpa vengono dette separate («pende di circa 7 gradi verso est; scarpa 5 gradi»; in un rilievo dall'alto, che non vede ciò che è a sbalzo, con un grado o due di errore per le piante tonde, ovali e di un solo vano). Coi muri dritti - a L, a U, con più vani - ciò che si vede può essere pendenza o scarpa:
allora non dà la scarpa, e dice da quanti a quanti gradi («pende fra 4 e 8 gradi verso est; dal rilievo non si distingue la pendenza dalla scarpa»); un intervallo il cui massimo è più
del doppio del minimo non dice nulla, e nessuna pendenza viene detta. Ciò che vi si rialza sta diritto, come dicono la risposta e la scheda, anche quando dai le misure invece del nome
dell'unità. Solo tu lo fai seguire l'inclinazione, col pulsante **Segui l'asse dei resti (7,5° verso NE)** sulla scheda della proposta, che c'è quando il rilievo dà la pendenza con un numero;
le direzioni sono azimut, in gradi da nord in senso orario. Il modello non può, qualunque cosa dica la richiesta, e la sua risposta ti dice del pulsante. Come per la pianta regolarizzata, il
solido viene rifatto al suo posto, la scheda dice che è una tua scelta, e in Blender un solo Ctrl+Z la annulla.

Il modello non lo inclina nemmeno dopo. Su un solido alzato su resti che pendono una rotazione che non sia attorno a z, una mesh che sostituisce la sua, un modificatore che lo piega, un'estrusione di sbieco vengono rifiutati - anche su ciò da cui dipende, e su una sua copia -, e la risposta ti dice del pulsante; quello che hai fatto pendere tu non viene più girato, specchiato o scalato in modo diverso sui tre assi. Girarlo attorno a z, spostarlo, aprirgli una porta si può: ma i pulsanti rifanno il solido com'era quando è stato alzato, e toglierebbero la modifica. Perciò dopo una modifica del modello la scheda non li offre più, e la risposta lo dice: per riaverli il solido va tolto e rifatto, e poi modificato di nuovo. Spostato, la scheda non dice più nemmeno quanto la pianta dista dai resti. Per la stessa ragione i pulsanti non ci sono sui solidi fatti con una versione precedente del plugin. Nemmeno un'istanza di una collezione lo mostra una seconda volta, perché girata lo mostrerebbe inclinato: il modello non crea l'istanza di una collezione che contiene un solido alzato su resti che pendono, né mette un tale solido in una collezione che un'istanza già mostra (le istanze fatte dal modello sono riconosciute da un loro contrassegno; quelle che fai tu a mano in Blender no), e lo duplica.

Anche un ritocco fatto da te a mano andrebbe perso con i pulsanti. Per questo di ogni solido la proposta ricorda il numero di triangoli e le dimensioni di quando è stato alzato: se in Blender non sono più quelli, i pulsanti restano spenti e dicono perché; annullato il ritocco tornano attivi. Lo stesso accade se l'assistente toglie un solido e lo rifà con lo stesso nome, in un'altra forma: i pulsanti dicono che è stato cambiato dopo che è stato fatto, e una nuova proposta dell'assistente li rimette a posto. Un ritocco che non cambia né gli uni né le altre - il solido solo spostato, o girato - non è riconosciuto, e il pulsante lo rimette dov'era.

Una ricostruzione accettata dice come sono fatti i suoi solidi adesso: se dopo l'accettazione un solido non porta più ciò che lo diceva alzato diritto, o inclinato per tua scelta, o con la pianta regolarizzata - perché è stato rifatto, o cambiato dal modello -, la scheda smette di dirlo quando Blender viene riletto, e **Aggiorna da Blender** lo toglie anche dal documento dell'ipotesi nella matrice. Un ritocco a mano che lascia il solido com'è per Blender non cambia ciò che la scheda dice.

Un piano antico è steso sul rilievo alla distanza che dici. **Uno più basso del rilievo ne è coperto**, come dal proxy dello
strato che ha sopra: per vederlo nascondili in Blender (l'occhio nell'elenco degli oggetti). Le ipotesi sono forme semplici, all'inizio
di un solo colore: mostrano ciò che si suppone, non l'aspetto che aveva. Vedi *Ipotesi o realistico* qui sotto.

### Ipotesi e contesto illustrativo { #recon-kinds }

Ciò che è proposto come unità è un'**ipotesi**: va nella collezione `PPG Ricostruzioni` di Blender, una collezione per
epoca, e nella vista 3D del programma è in trasparenza. Piante, acqua, campi, persone vanno in `PPG Contesto ambientale`: sono
**illustrativi**, aiutano a leggere la scena e non sono mai proposti, né scritti nella matrice, nel chunk o in PyArchInit. Dal pannello si
possono nascondere o svuotare.

Le unità virtuali sono scritte in un file loro, `<sito>.recon.em.json`, accanto all'em.json del sito, che non viene toccato: PyArchInit
ed EMtools possono riscriverlo senza perderle. Un'unità dello stesso tempo di quella che completa ha nella matrice il rapporto
`has_same_time`; la scheda US lo dice a parole e non come *Si lega a* o *Uguale a*, che affermano un legame fisico.

### Ipotesi o realistico { #recon-look }

*Aspetto*, nel pannello, vale per tutta la scena. **Ipotesi**, quello di partenza, dà a ogni ricostruzione il colore della sua
epoca. **Realistico** la mostra con la **muratura dei resti**: dalle fotografie del modello, sul tratto migliore dell'unità che completa, il
plugin ricava un campione che si ripete senza giunture e lo mette sull'ipotesi in scala, con i filari in piano e alla quota di quelli
veri. La prima volta servono una decina di secondi per unità su un modello di un milione di facce; si può annullare. Cambia solo come Blender mostra le ricostruzioni: la matrice, i volumi, la scheda
US, l'IFC e la vista *Proxy delle US* del programma restano quelli dell'ipotesi; il sito web e la vista
*Ricostruzioni (aspetto)* mostrano l'aspetto di un'ipotesi solo quando è stato preparato per loro ([gli aspetti delle
ipotesi](#web-site), [vedere gli aspetti nel programma](#recon-in-ppg)).

Dalla 0.6.1 puoi anche chiederlo all'assistente: «mostra le ricostruzioni con un aspetto realistico», «torna ai colori semplici». Gira lo
stesso interruttore, e dice quali ricostruzioni non hanno fotografie buone e restano com'erano.

* **Materiale**, sulla scheda, con *Realistico* acceso: *Come 1.USM2* per ogni unità completata o su cui poggia, poi intonaco, terra cruda, legno, foglie di
  palma, terreno, acqua. La muratura di un'unità su cui soltanto poggia - una scala o una rampa che non completa nulla - non si prende da sola:
  la scegli tu, o la chiede la richiesta. Un'unità senza fotografie adatte è in elenco ma non si può scegliere, e sotto c'è il motivo. Il plugin parte dalla prima muratura
  usabile, altrimenti dall'intonaco (dal terreno per una superficie); l'assistente può proporne un altro, ma la tua scelta vale di più e
  resta quando accetti, ritocchi o ritiri l'ipotesi.
* *Dettaglio basso* vuol dire che le fotografie mostrano poco da vicino; *campione piccolo*, sotto i 3 m circa, che la ripetizione può vedersi. Il cielo che una fotografia lascia lungo il bordo di un muro resta fuori dalla muratura.
* **La muratura ricostruita è un po' più chiara di quella dei resti**, della stessa tinta, e **una sottile linea scura di stacco**,
  di due o tre centimetri, corre dove li incontra: è voluto, come in un restauro, perché ciò che è aggiunto si distingua da ciò che è
  stato trovato. La chiarezza è misurata sui resti come li mostra il modello, al sole e in ombra, e va un gradino oltre; la linea la
  disegna il materiale e non cambia la forma (un'ipotesi che sta davanti ai resti senza toccarli la ha lungo il bordo inferiore).
* **I proxy delle unità che il modello fotografico mostra si nascondono da soli**, perché lo coprirebbero con il loro colore; non se il modello
  manca o è nascosto, e mai le ipotesi accettate. Si vedono invece i proxy di ciò che è stato scavato, come il riempimento di una fossa o di una buca di
  palo, la fossa di fondazione, un pavimento rimosso anche di 3 cm: il modello ne ha solo il taglio o quello che c'era sotto. Se ne rimostri uno nascosto
  con il suo occhio resta visibile. Tornando a *Ipotesi* ognuno è come l'avevi lasciato.
* **Luce del giorno**: se la scena non ha luci tue e ha il mondo iniziale di Blender, nelle viste *Rendered* ci sono un sole morbido da sud-ovest, alto 45
  gradi, e un cielo (*PPG Sole*, *PPG Cielo*), uguali per i resti e per le ipotesi. La lampada che Blender mette in ogni scena nuova, se è
  com'era, intanto è spenta. *Ipotesi* toglie sole e cielo, con i cambiamenti che ci hai fatto, e rimette il tuo mondo e la lampada: per un cielo che
  resti crea un mondo nuovo. Con luci o un mondo tuoi il plugin non tocca niente.
* Piante, acqua e terreno del contesto hanno il loro materiale nel riquadro *Ambiente*, in tutti e due gli aspetti; con *Ipotesi* è smorzato. Quello che
  scegli tu, *Nessuno* compreso, l'assistente non lo cambia, nemmeno se rifà l'oggetto; un oggetto tolto da Blender perde il suo.
* **Salva immagine...** salva la vista 3D di Blender in PNG, 1600 o 3200 pixel sul lato lungo. Nell'angolo c'è scritto *Ricostruzione
  ipotetica*, con le unità, quante altre forme non proposte si vedono, l'aspetto e la data; le stesse parole sono nei dati del file. Non ci sono coordinate, cartelle, nomi di
  persone o la tua richiesta. Non sostituisce un file senza chiedere. Una vista *Rendered* con Cycles viene renderizzata apposta, da dove guardi e con quello
  che vedi: in quel mentre, al massimo un minuto o poco più, Blender non risponde. Le impostazioni e l'ultimo render del tuo file restano com'erano.

Limiti dell'aspetto realistico:

* Il contorno resta quello della forma costruita: spigoli dritti, senza pietre sporgenti.
* Su un muro tondo o ovale che si restringe verso l'alto la muratura è stesa a fasce di circa un metro, ciascuna con le pietre della
  larghezza giusta a metà altezza: in una torre di 4 m di raggio, alta 10 m, con la scarpa del 10 %, una pietra è larga o stretta circa
  del 2 % al più rispetto al vero (stesa tutta insieme arriverebbe al 14 %); sono valori calcolati, non misurati su un'immagine.
* Oltre 60.000 facce, o su una forma fatta di migliaia di pezzi staccati, la muratura è proiettata da tre lati: i filari non girano attorno al muro.
* Mentre sposti o modifichi un oggetto la muratura si muove con lui; i filari tornano alla loro quota quando si ferma.
* Un Ctrl+Z in Blender può riportare la scena all'aspetto di prima: il pannello continua a dire *Realistico*. Premi *Ipotesi* e poi *Realistico* per rimetterlo.

### Vedere gli aspetti nel programma { #recon-in-ppg }

Gli aspetti che blender-em ha preparato nel chunk ([gli aspetti delle ipotesi](#web-site)) si vedono anche nella vista
3D del programma, sopra il rilievo. Si aprono dal pannello *Proxy US* con la freccia di **Vedi in 3D** › **Con
l'aspetto**, oppure scegliendo **Ricostruzioni (aspetto)** nell'elenco delle viste. Un clic semplice su *Vedi in 3D*
mostra ancora i volumi, come prima; *Con l'aspetto* è grigio finché nessuna ipotesi del chunk ha un aspetto.

* Le ipotesi con un aspetto sono disegnate con la sua texture, i proxy di ciò che è stato scavato nei loro colori, le
  ipotesi senza aspetto in blu pieno; tutto opaco.
* Sotto c'è il rilievo del chunk: il modello con texture se c'è, altrimenti il modello colorato. Il cursore
  **Opacità** sotto la vista sbiadisce solo il rilievo, non le ricostruzioni; è la stessa impostazione dell'opacità
  degli altri chunk.
* Un aspetto che non si può leggere (un file mancante o rovinato, nessuna immagine) lascia la sua ipotesi in blu, con
  una riga nel log; gli altri aspetti si vedono lo stesso.
* Le immagini degli aspetti sono riunite una volta in `proxies/looks_display.jpg` del chunk, con la sua impronta
  `proxies/looks_display.json`; tutti e due sono rifatti quando cambia un aspetto o un colore e si possono cancellare
  quando si vuole.

Per vederli Blender non serve: il programma legge i file che il plugin ha lasciato nel chunk. A parte quei due file,
la vista non scrive niente nel progetto, salvo che un rilievo grande senza texture può ricevere l'anteprima ridotta del
modello che fanno già le viste del modello.

### Sui prospetti di restauro { #recon-elevations }

Con la versione 0.5.0 le ipotesi di un chunk compaiono anche come contorni tratteggiati sui
[prospetti di restauro del plugin *Conservazione*](conservation.md#prospetti-di-restauro) (0.5.0), accanto a ciò che è
originale, restaurato e perso. Ogni contorno ha il nome della sua unità, e il nome e il colore della sua epoca quando
l'em.json è collegato al chunk. Non c'è niente da preparare, e Blender non deve essere aperto.

### Riservatezza { #recon-privacy }

* **Al modello** vanno la tua richiesta e ciò che legge per rispondere: nomi, tipi, epoche, descrizioni (i primi 200 caratteri) e
  rapporti delle unità, nomi e misure degli oggetti in Blender, con le coordinate nel sistema traslato del progetto. Con un modello su
  questo computer non esce niente.
* **Non** vanno la traslazione, quindi nemmeno dov'è il sito, né i percorsi dei tuoi file, le foto, le texture o un'immagine della
  scena: l'assistente la guarda a parole. Le regole di riservatezza dell'assistente valgono come per ogni altra domanda.
* Il modello non può eseguire Python in Blender, né leggere o scrivere file. Scrive solo nelle due collezioni qui sopra: i proxy, il
  rilievo, le camere e tutto il resto del file per lui sono in sola lettura.
* Blender e rust-blender-mcp partono senza le variabili d'ambiente che il programma ha ricevuto in confidenza: quelle che nel nome hanno
  KEY, TOKEN, SECRET o PASSWORD (le chiavi dei modelli, di un database, del web). Un file .blend esegue gli script di chi l'ha fatto.
* **Che cosa resta nel progetto.** La tua richiesta, parola per parola, è conservata solo in `recon.json`, nella cartella del progetto
  EM. In `<sito>.recon.em.json`, che viaggia con l'em.json, la richiesta e il metodo sono scritti dopo le stesse regole: senza le persone e
  i luoghi che il programma conosce, le cartelle, gli indirizzi e le posizioni; di un modello tenuto in una cartella c'è solo il nome. La
  richiesta non è scritta né nella descrizione dell'unità né nella scheda US.
* Da quei testi è tolto ciò che è chiaramente una posizione (due coordinate cartografiche o geografiche insieme, un numero di 6-7
  cifre accanto a E o N), perché il testo di scavo resti intero. Un modo insolito di scriverla può passare: leggi il file prima di
  pubblicarlo.

### Limiti { #recon-limits }

* Un muro le cui facce *seguono i resti* può incrociare sé stesso per qualche centimetro quadrato appena sopra la testa, dove un angolo dei resti è rotto.
* Una ricostruzione vale ciò su cui si basa: prima di accettarla controlla le misure sulla scheda e la forma in Blender. Le misure
  *approssimate* sono quelle della scatola che racchiude un oggetto.
* I modelli sono molto diversi tra loro, e la stessa richiesta può riuscire diversamente due volte: riescono meglio le richieste
  brevi, con i numeri.
* Per una richiesta: al massimo 40 giri di strumenti, 100 passi in una costruzione (circa 45 se sono muri, torri e archi)
  e circa due milioni di facce aggiunte.
* Un oggetto con una scala obliqua (figlio ruotato di un oggetto stirato) non si può esportare com'è: applica prima la scala.
* Ciò che il programma aggiorna in Blender azzera il suo *ripeti* (Ctrl+Shift+Z), non il suo *annulla*.
* Chiudere il programma chiude il collegamento, mai Blender.

**Quanto riesce un modello.** Il 17 e il 18 dicembre 2026 a Qwen4-35B-A3B, sul servizio PCSS, sono state chieste in italiano dieci ricostruzioni su due
trincee sintetiche e una su una torre circolare a scarpa, tre volte ciascuna, misurando ciò che costruiva (altezze entro 5 cm, pianta entro il 10 %). Con gli strumenti
come sono ora:

| | ultimo giro | tutti i giri, mentre si correggevano gli strumenti |
|---|---|---|
| prima trincea | 15 su 15 | da 12 a 15 su 15, in 17 giri |
| seconda trincea, il controllo | 14 su 15 | da 11 a 15 su 15, in 10 giri |
| torre a scarpa | 3 su 3 | da 1 a 3 su 3, in 11 giri |

Un primo giro, quando il plugin non faceva ancora da sé i solidi, ne aveva dati 5 su 15. Gli strumenti sono stati migliorati sulla prima trincea, quindi dice poco di altri siti, e due messaggi sono stati corretti dopo un errore visto sul controllo: nemmeno
questo è del tutto a parte. Sulle trincee, in tutti i giri, è fallita circa una richiesta su dieci; sulla torre 7 su 33. Controlla le misure. Che cosa è fallito: un'ipotesi costruita e poi non
proposta, la luce di una porta misurata male, un basamento a due gradini con il gradino alla quota sbagliata, una torre cominciata da terra invece che dalla sommità dei resti, un arco cominciato 30 cm sotto i pilastri che aveva misurato. Non sono stati provati né
resti veri né altri modelli.

## Nel sito web di un rilievo { #web-site }

Con la versione 0.2.0 (richiede pyarchinit-photogrammetry 2.1.0) il plugin dà al
[sito web di un rilievo](../gui/web-publish.md#schede-e-volumi-delle-us) le epoche delle unità come gruppi dei loro
volumi: per ogni epoca dell'em.json collegato al chunk che contiene unità, il nome, il colore e le sue unità
(numero, tipo e area, quando nota), ogni unità nell'epoca in cui compare per prima; i gruppi seguono l'inizio delle
epoche. Il visualizzatore li mostra nella legenda di *Volumi delle US*, colorati per epoca, con un interruttore per
gruppo; i volumi che non stanno in nessun gruppo vanno sotto *Senza gruppo*, con i colori del programma. Si inviano
solo nomi, colori e numeri delle unità: nulla della scena di Blender (percorsi, sistema di riferimento, traslazione)
arriva al sito, e senza un em.json leggibile il sito si costruisce senza gruppi.

Con il programma 2.5.2 o successivo ogni ipotesi accettata ha anche il suo nome nell'elenco della vista 3D - quello con cui è stata accettata, com'è scritto - e
sta con quelle della stessa unità (*Completa USM 12*, *Poggia su USM 12*: solo tipo e numero, perché che cosa sia l'unità resta nella sua scheda, che puoi non pubblicare): un muro, un tetto o una scala si nasconde da solo o con quelli del suo genere.
Un nome in cui c'è una persona nota al progetto, una cartella o una posizione non viene dato, e quando si prepara il sito il registro dice per quale ipotesi.

**Gli aspetti delle ipotesi.** Da pyarchinit-photogrammetry 2.4.0 il sito può mostrare un'ipotesi com'è in Blender,
al posto del suo volume trasparente, con i comandi *Resti*, *Ricostruzione* ed *Entrambi*
([ricostruzioni, paradati e allegati](../gui/web-publish.it.md#ricostruzioni-paradati-e-allegati)). Il programma
legge l'aspetto dalla voce dell'ipotesi fra i proxy del chunk (`entry["look"]`,
[il formato](../api.it.md#il-rilievo-come-sito-web)): un binario glTF e un'immagine vista dall'alto con i suoi
limiti, entrambi nella cartella `proxies/` del chunk. Che cosa deve essere un aspetto, per chiunque lo scriva:

* **Y in alto**, come in glTF (il programma lo porta alla Z in alto del sito);
* le posizioni **relative a `origin`**, il punto del mondo scritto con lui: un float32 non tiene le coordinate vere,
  e una posizione a più di 100 km dall'origine fa rifiutare l'aspetto;
* **niente Draco, meshopt, Basis o WebP**: la pagina non porta decodificatori, e un aspetto che ne richiede uno resta
  fuori;
* le texture **JPEG o PNG incorporate** nel GLB (nessun file nominato fuori), al massimo 4096 pixel per lato
  (1024 fino alla 2.5.0), anche l'immagine della pianta; al massimo 20.000 facce, a contatto con la scatola del suo volume.

Un aspetto che non va bene resta fuori con una nota della costruzione, e il suo volume resta nel sito com'è. Nomi,
`extras`, generatore e metadati delle texture sono tolti da ogni aspetto prima della pubblicazione.

blender-em 0.4.0 li scrive: con *Realistico* acceso, *Aggiorna da Blender* e l'invio di un'ipotesi accettata al chunk
fanno cuocere a Blender anche il suo aspetto - una texture JPEG di al massimo 4096 pixel (dalla 0.6.0; 1024 con il programma fino alla 2.5.0) del colore di base dei
materiali di *Realistico* (la chiarezza e la linea di stacco comprese, non il rilievo delle pietre), la forma alleggerita
ad al massimo 20.000 facce, l'immagine della pianta - in `proxies/looks/` del chunk. *Aspetto per il sito*, sulla scheda
di un'ipotesi nel chunk, lo rifà, *Aspetti per il sito* per tutte (le ipotesi mandate con una versione precedente ne
hanno uno solo così). È rifatto quando la forma è mandata di nuovo e tolto quando è mandata con *Ipotesi* o ritirata;
non porta nomi, cartelle o coordinate del sito, e le sue posizioni sono relative a un punto scritto accanto. Un'ipotesi
ritoccata dopo l'invio richiede prima *Aggiorna da Blender*; una cottura richiede qualche secondo di Blender per ipotesi,
e se fallisce non ferma mai la geometria. Niente rilievo, niente trasparenza. I particolari sono nel
[README del plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/blob/main/plugins/blender-em/README.it.md#gli-aspetti-delle-ipotesi).

## Tempo reale: come funziona { #realtime }

Il collegamento con Blender funziona come il [collegamento con QGIS](../integrations.md#qgis-dal-vivo):
file che l'altro programma rilegge, più un canale per ciò che deve essere immediato.

| | Collegamento con QGIS | Blender ed EMtools |
|---|---|---|
| Che cosa viaggia | i disegni, in un GeoPackage | i proxy, il rilievo e le camere, in file glTF e foto del progetto EM |
| Chi guarda | QGIS ridisegna i layer ogni secondo | lo script del plugin in Blender legge il manifest ogni secondo |
| Quando il programma scrive | a ogni modifica dei disegni | quando cambiano proxy, modello o em.json (al massimo ogni due secondi) |
| Che cosa torna | i disegni fatti in QGIS | gli oggetti mandati con *Invia al programma*, presi come proxy con il loro volume |
| Canale immediato | - | il WebSocket di EMtools 1.6: la selezione, nei due sensi; il comando che crea un proxy |
| Ciò che l'altro lato cambia | - | conservato: oggetti staccati, materiali di EMtools, file scritti da EMtools |

## Dalla riga di comando { #cli }

```bash
# le unità dell'em.json e i proxy abbinati
ppg plugin blender-em status scavo.ppg --emjson Scavo/EM/Scavo.em.json

# il progetto EM dell'em.json (EM/proxies, RB, ppg_scene.json)
ppg plugin blender-em export scavo.ppg --emjson Scavo/EM/Scavo.em.json

# con le camere e le loro foto raddrizzate, 3000 pixel sul lato lungo
ppg plugin blender-em export scavo.ppg --cameras --photo-side 3000

# senza em.json, in una cartella; solo i proxy
ppg plugin blender-em export scavo.ppg --out Scavo --no-survey

# esporta e apri Blender (l'em.json collegato al chunk quando non è indicato)
ppg plugin blender-em open scavo.ppg --blender /Applications/Blender.app/Contents/MacOS/Blender

# i proxy mandati da Blender nel chunk, e il progetto salvato
ppg plugin blender-em take scavo.ppg

# l'em.json creato dal database PyArchInit (quello collegato, o --db FILE|URL / --config),
# <sito>.ppg.em.json collegato al chunk; --force sovrascrive un file che c'è già
ppg plugin blender-em emjson scavo.ppg --db pyarchinit_DB_folder/scavo.sqlite
ppg plugin blender-em emjson scavo.ppg --config config.cfg --site Scavo --area 1 --out EM/Scavo.ppg.em.json --force

# i Blender trovati
ppg plugin blender-em blender
```

`--chunk ETICHETTA` lavora su un chunk diverso da quello attivo. Senza `--cameras`, un'esportazione
conserva le camere che il progetto EM ha già. Lo script che gira in Blender si può anche avviare a mano:
`blender --python blender_live.py -- ppg_scene.json` (il file è nella cartella del plugin), o dal
pannello in Blender, *Scegli il manifest...*.

## Leggere i risultati { #reading }

* **Non nella matrice.** Un proxy senza unità tiene il nome del programma: o l'unità manca
  dall'em.json (esporta di nuovo l'em.json da PyArchInit, o crealo di nuovo, dopo averne creato la scheda), o numero, tipo
  o area sono diversi.
* **Più unità possibili.** Lo stesso numero di US in due aree, e un proxy senza area: dai l'area
  all'unità disegnata (o costruisci i proxy dal sito PyArchInit), o collega il database per il
  `node_uuid`.
* **Lasciati com'erano.** Un file con lo stesso nome scritto da EMtools: cancellalo nel progetto EM se il
  proxy del programma deve sostituirlo.
* **Staccati in Blender.** Il proxy è stato modellato in Blender: la versione del programma non è
  applicata. Per riaverla, cancella l'oggetto in Blender e fai *Aggiorna ora* nel pannello PPG: l'oggetto
  è importato di nuovo. Per avere invece nel programma quello modellato, mandalo con *Invia al
  programma*.
* **Non chiusi, senza volume.** Un oggetto mandato da Blender con buchi che il programma non sa
  chiudere, o una superficie: entra con area e quote, e volume 0. Chiudilo in Blender (*Mesh > Pulisci >
  Riempi buchi*, o un solido modellato chiuso) e mandalo di nuovo.
* **Da ripubblicare in PyArchInit.** Un proxy pubblicato in PyArchInit è stato sostituito da quello di
  Blender: pubblicalo di nuovo perché i media della scheda US mostrino la nuova geometria.
* **Foto non trovate.** Il progetto non trova quelle foto dove dice che sono: le loro camere sono
  lasciate fuori.

### Limiti { #limits }

* **Ciò che torna è il solido**: un proxy con le sue misure. Materiali, texture, modificatori non
  applicati e i rapporti della matrice restano in Blender e nel progetto di EMtools; la matrice si
  modifica in EMStudio, EMtools o PyArchInit.
* **Un chunk**: quello attivo, con i suoi proxy, il suo modello e le sue camere.
* **Il rilievo in un solo file**: un modello grande fa un glTF grande; decimalo prima (il plugin *Mesh
  (MeshLab)*) quando Blender deve restare leggero.
* **Le foto delle camere** sono copie, raddrizzate e più piccole (2048 pixel per default, `--photo-side`
  dalla riga di comando): gli originali restano dove sono.
* **La sincronizzazione richiede EMtools 1.6** (una versione di sviluppo a ottobre 2026); EMtools 1.5
  legge GraphML e non ha né la sincronizzazione né i comandi: lì la matrice si carica a mano. *Proxy in
  Blender* richiede anche che EMtools accetti i comandi.
* **I proxy in coordinate cartografiche costruiti con il programma fino alla 1.3.4** sono stati salvati
  in precisione singola: con milioni di metri nella coordinata nord, i loro vertici stanno su una
  griglia da un quarto a mezzo metro, in Blender come nel programma. Ricostruiscili con una versione
  successiva (che li salva in doppia precisione, come questo plugin salva ciò che torna da Blender).

## File scritti { #files }

* `EM/proxies/<unità>.glb` (o `proxies/` accanto all'em.json): un glTF binario per proxy, un nodo e una
  mesh con il nome dell'unità, un materiale nel colore della sua epoca; nei suoi extras unità, area,
  tipo, id del nodo, volume, sistema di riferimento e spostamento.
* `RB/<chunk>/<chunk>.glb`: il rilievo, con i suoi colori o la sua texture.
* `RB/<chunk>/foto/<foto>.jpg`: le foto delle camere, raddrizzate (con *Camere e foto*).
* `ppg_scene.json` nella cartella del progetto: il manifest (revisione, sistema di riferimento,
  spostamento, em.json, gli oggetti con i loro file, le loro sorgenti e i loro checksum, le camere con
  posa e calibrazione), letto dallo script in Blender.
* `<sito>.ppg.em.json` (con *Crea l'em.json da PyArchInit...*): l'em.json creato dalle schede di PyArchInit,
  accanto al progetto se non si sceglie un altro posto.
* `<sito>.recon.em.json` accanto all'em.json: le unità virtuali accettate, con i loro rapporti e come sono state fatte.
* `recon.json` nella cartella del progetto: le ricostruzioni proposte, accettate e scartate, con le tue richieste.
* `ppg_inbox/<oggetto>.glb` e `.json`: ciò che Blender ha mandato, finché il programma non lo prende
  (poi cancellato).
* Nel chunk, `proxies/<unità>.ply` per ogni proxy preso da Blender, in doppia precisione, e la sua voce
  tra i proxy (base *blender*, il nome dell'oggetto in Blender).
* Il progetto conserva con il chunk l'em.json collegato e la cartella del progetto EM.
* Le impostazioni del plugin (Blender, aggiornamento dal vivo, sincronizzazione, camere, porta) nella
  sua cartella del programma (vedi [Plugin](../plugins.md)).
