# Guide ai plugin

Un plugin aggiunge strumenti a pyarchinit-photogrammetry senza modificarlo: un pannello, azioni nei menu,
comandi della riga di comando, formati di esportazione. I plugin sono raccolti nel
[repository dei plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins) e il programma
li installa da solo. Queste guide spiegano come usarli - i dati che servono, i passi, come leggere i
risultati - per archeologi che non scrivono codice. Come funzionano i plugin, e come scriverne uno, sta in
[Plugin](../plugins.md).

I flussi di lavoro che uniscono il programma e più plugin, passo per passo, sono in [Flussi di lavoro](../workflows/index.md).

## Installare un plugin { #install }

Nel programma:

1. *Strumenti > Plugin...* (*Tools > Plugins...* nell'interfaccia inglese).
2. *Aggiorna l'elenco*: la tabella in basso mostra i plugin del repository, con versione, autore,
   descrizione e una nota: se è già installato o se si può aggiornare, oppure che cosa gli serve - per
   esempio una versione più recente del programma.
3. Seleziona il plugin e premi *Installa / aggiorna*: il programma lo scarica, lo controlla e lo mette
   nella propria cartella dei plugin.
4. *Riavvia ora*: il plugin è attivo dall'avvio successivo, con il suo pannello e il suo menu
   (*Plugin > nome del plugin*).

La tabella in alto elenca i plugin installati - attivi, disattivati, o l'errore che ne ha tenuto fuori
uno - con *Attiva / disattiva* e *Rimuovi*. Per aggiornare un plugin, installalo di nuovo quando la nota
dice che si può aggiornare - oppure lascia fare al programma, che aggiorna da solo i plugin che ha
installato ([Aggiornamenti](../plugins.md#aggiornamenti)). I plugin sono codice Python con gli stessi
diritti del programma: installa solo quelli di cui ti fidi.

Dalla riga di comando:

```bash
ppg plugins available              # i plugin del repository
ppg plugins install geoarchaeology
ppg plugins list                   # quelli installati, attivi o no
ppg plugin geoarchaeology help     # i comandi di un plugin
```

L'applicazione desktop non ha pip: il programma installa i plugin in una cartella propria. Per
installarli con pip in un ambiente Python, vedi [Plugin](../plugins.md).

## Le guide

| Plugin | Che cosa fa | Guida |
|---|---|---|
| Geoarcheologia (`geoarchaeology`) | sondaggi, carote e sezioni di scavo sul rilievo: colonne stratigrafiche, superfici di contatto e spessori per kriging, sezioni, un modello 3D delle unità con i volumi | [Geoarcheologia](geoarchaeology.md) |
| Terreno (`terrain`) | analisi del DEM con WhiteboxTools: corsi d'acqua e bacini, posizione topografica e forme del terreno, curvatura e rugosità, conche e rilievi annidati con i loro volumi, visibilità; mappe di microrilievo per muri bassi e fossi; dove ristagna la pioggia, dopo quante ore e quanta | [Terreno](terrain.md) |
| Geofisica (`geophysics`) | griglie di prospezioni magnetometriche, di resistività, GPR ed EM: importazione, georeferenziazione sui picchetti della griglia, filtri, sovrapposizione all'ortofoto e al DEM, esportazioni; tomografia di resistività elettrica con pyGIMLi (sezioni in 2D e nella vista 3D) | [Geofisica](geophysics.md) |
| Archivio GIS (`gis-archive`) | quote, curve di livello, US, sezioni, pietre, marker, DEM e ortofoto di un progetto in un database GeoPackage, PostGIS o SpatiaLite | [Archivio GIS](gis-archive.md) |
| Giornale di Scavo (`giornale-scavo`) | i punti RTK dell'app Giornale di Scavo (iPhone, Android) dallo ZIP del sito: target sui loro marker come punti di controllo o di verifica, quote e reperti come punti 3D, limiti come unità stratigrafiche, dall'antenna al terreno e nel sistema del chunk; le schede US con i loro rapporti in PyArchInit | [Giornale di Scavo](giornale-scavo.md) |
| VirtualP (`virtualp`) | presentazioni dal vivo dello scavo nel browser: la ricostruzione che si smonta e rimonta con le mani o la voce, piante per fasi, mappe, grafici, linee del tempo, foto, video e PDF delle unità; Jarvis, un assistente vocale (OpenAI) che conosce il progetto | [VirtualP](virtualp.md) |
| terrio (`terrio`) | nuvole di punti di qualsiasi formato, anche dal web, nel progetto; classificazione del terreno; raster di riferimento; esportazioni E57, EPT, PMTiles e MBTiles | [terrio](terrio.md) |
| Spirula (`spirula`) | Gaussian splatting 3D delle foto allineate con Spirula Studio, una mesh dallo splat, l'installazione di Spirula Studio | [Spirula](spirula.md) |
| Linee elettriche (`powerlines`) | linee aeree nella nuvola densa: conduttori come catenarie con freccia, franco e ostacoli, pali, classi, esportazioni 3D | [Linee elettriche](powerlines.md) |
| Mesh (MeshLab) (`mesh-tools`) | i filtri di MeshLab sul modello del chunk: decimazione che conserva la texture, rimaglia isotropa, levigatura Taubin e HC, buchi chiusi lasciando aperto il contorno, topologia riparata, misure; ogni risultato una nuova versione del modello | [Mesh (MeshLab)](mesh-tools.md) |
| Sentinel-2 (`sentinel2`) | serie temporali Sentinel-2 sul rilievo per cercare i crop mark: ricerca in un catalogo pubblico, nuvole mascherate, NDVI, NDRE e NDMI per data, serie e grafico, compositi e mappe dei crop mark sopra l'ortofoto, QGIS ed esportazioni | [Sentinel-2](sentinel2.md) |
| Blender ed EMtools (`blender-em`) | i proxy 3D delle unità, il rilievo e le camere con le loro foto in un progetto Extended Matrix, con i nomi dei nodi dell'em.json di PyArchInit o EMStudio, o di quello che crea dalle schede PyArchInit; Blender aperto sul progetto e aggiornato dal vivo quando i proxy cambiano; ciò che si modella in Blender di nuovo nel programma come proxy con il suo volume; la selezione condivisa dal vivo con EMtools 1.6, che crea i proxy delle unità che non ne hanno | [Blender ed EMtools](blender-em.md) |
| Samgeo (`samgeo`) | ricerca testuale con Grounding DINO + SAM 2.1 o SAM 3 opzionale; proposte da controllare, numerazione e nomi in blocco, gruppi selezionati a mano libera e UT di ricognizione nella TOC “Unità topografiche” | [Samgeo](samgeo.md) |
| GeoAI (`geoai`) | addestramento dai disegni verificati con RGB e input opzionali DEM, multispettrali o termici, da soli o combinati; modelli da applicare come proposte da controllare | [GeoAI](geoai.md) |
| Roboflow (`roboflow`) | gli oggetti che un modello o un Workflow Roboflow riconosce (addestrato sui tuoi scavi, o da Roboflow Universe) trovati nell'ortofoto tassello per tassello, sul serverless di Roboflow o su un server Inference locale dove i tasselli non escono dal computer; la API key solo per la sessione, mai salvata; proposte colorate per classe, poi US, classi della nuvola densa, GeoPackage; i tasselli dove il modello è incerto di nuovo su Roboflow da etichettare per addestrare la versione successiva. Richiede 1.5.1 | [Roboflow](roboflow.md) |
| Subacqueo (`underwater`) | rilievi sott'acqua: foto mosse, velate e piatte segnalate ed escluse, fotogrammi nitidi da video e sequenze veloci dei ROV, colori ripristinati con la distanza di ogni pixel (sul modello di Sea-thru) o una correzione rapida prima dell'allineamento, registri di profondità di ROV e computer subacquei che mettono in bolla e in scala il chunk | [Subacqueo](underwater.md) |
| Paesaggio nel tempo (`landscape`) | come cambia la superficie negli anni con Landlab: creep del suolo e acqua che scorre (erosione e deposito) simulati sul DEM, scenari per un tell in mattoni crudi, un versante in terra e uno scavo esposto, superficie finale, erosione e deposito, area drenata, il bilancio dei volumi, una versione del DEM, il confronto con una fase successiva; scenari, non previsioni | [Paesaggio nel tempo](landscape.md) |
| Relitto (`shipwreck`) | il disegno tecnico di uno scafo scavato dal suo modello 3D: sistema della nave, stazioni, sezioni, longitudinali e orizzontali, una correzione dell'acqua dichiarata, piano di costruzione, piano delle linee d'acqua, profilo, pianta sull'ortofoto, catalogo dei legni con le misure; misura, non ricostruisce; gradini del fasciame a clinker letti sulle sezioni, modello delle fasce dichiarato ipotesi, scambio di file con il Clinker Boat Tool (Houdini); rilievo dello scafo dall'alto con i legni proposti e ricalcati, ogni legno un oggetto 3D (OBJ, GLB, IFC), pianta del relitto (la chiglia da dimensioni digitate è un'ipotesi dichiarata). Richiede la 1.7.1 | [Relitto](shipwreck.md) |
| Elementi architettonici (`architecture`) | elementi parametrici dal modello per l'HBIM: colonne per rivoluzione (asse, profilo misurato, spline per nodi, entasi), modanature e cornici portate lungo un percorso tracciato in pianta, su un prospetto o fra due marker, archi e volte a botte adattati a tutto sesto, ribassati, a sesto acuto, ellittici o come misurati; STEP, IFC parametrico e DXF, ognuno con la sua distanza dal modello | [Elementi architettonici](architecture.md) |
| Murature (`masonry`) | muri, edifici e torri in pietra rilevati per facce (prospetti su piani, cilindri, lati di torri poligonali e muri tracciati in pianta, tratto per tratto): strapiombo, spanciamento, sezioni orizzontali, asse di una torre tonda, due rilievi a confronto; pietre, filari e quota di malta con il tipo che le misure suggeriscono; rapporti fra USM proposti dalla geometria da verificare, salvati in PyArchInit; tavola in scala, DXF, IFC del muro. Richiede la 1.7.0 | [Murature](masonry.md) |
| Conservazione (`conservation`) | lo stato di una faccia muraria mappato su un prospetto come fa il restauratore: aree di degrado, lesioni con l'apertura, interventi e note, con un lessico condiviso (ICOMOS-ISCS, UNI 11182); proposte dal rilievo e dall'ortofoto (mancanze, lesioni, classi di colore, aree di SAM) da nominare e accettare; tavola in scala con legenda, tabelle, DXF, GeoPackage, QGIS, schede PyArchInit, elementi di superficie IFC 4.3; due campagne sulla stessa faccia a confronto; prospetti di restauro di un muro rilevato due volte (originale, restaurato, perso, ipotesi) in tavola, DXF, tabella e relazione; anche su muri tracciati in pianta (programma 2.0.0). Richiede la 1.7.8 | [Conservazione](conservation.md) |
| PhotoCAD (`photocad`) | l'ortofoto, il DEM o un prospetto vettorializzati da PhotoCAD (photocad.ai, servizio esterno a pagamento, un credito a conversione, confermato prima di ogni invio): il disegno torna al suo posto come layer, DXF, GeoPackage e SVG, pietre poligonizzate dalle linee (su un prospetto anche fra le sue pietre, per Murature), contorni in US/USM, disegni liberi; un pannello agganciato. Richiede la 1.7.1 | [PhotoCAD](photocad.md) |
| Piani di volo (`flightplan`) | i piani di volo del drone progettati prima di andare sul campo: area, camera, GSD e quota, sovrapposizioni, strisciate, scatti, tempi e batterie, volo che segue il terreno sul DEM del progetto, copertura prevista, target GNSS come discese; KMZ WPML DJI e DJI Fly, Litchi, QGroundControl, Mission Planner, Parrot, KML, GeoPackage, la scheda del volo; dopo il volo, il piano confrontato con le foto e la copertura ottenuta. Richiede la 1.7.4 | [Piani di volo](flightplan.md) |
| Mappa delle anomalie (`anomalies`) | dove le prospezioni concordano: crop mark di Sentinel-2, magnetometria, resistività, GPR e rilievo relativo del DEM su una griglia, punteggi robusti per fonte, la concordanza delle fonti indipendenti per un muro sepolto o un fossato, poligoni delle anomalie con le loro fonti, verificati con i sondaggi di Geoarcheologia; mai sul sito web pubblico se non scelto. Richiede la 2.2.0 | [Mappa delle anomalie](anomalies.md) |
| CORONA (`corona`) | ortofoto e DEM storici dalle scansioni stereo declassificate CORONA KH-4/4A/4B, sito per sito, con NASA Ames Stereo Pipeline (scaricato una volta): coppie avanti/indietro dai nomi, la camera panoramica compensata e allineata a Copernicus GLO-30 o a un DEM proprio su un riquadro di pochi km, ortofoto 2 m, DEM 5 e 10 m e la differenza dal riferimento, ciascuno con l'NMAD misurato sul terreno stabile e sulla metà non usata per l'allineamento. Richiede la 2.2.0 | [CORONA](corona.md) |

## Numerare e raggruppare molte unità

Con l'app **1.5.1** e Samgeo **0.3**, la conversione delle proposte include l'anteprima di numeri,
nomi e tipo. Per correggere anche unità già create, apri **Layer > Identifica / raggruppa...**.
Dal menu del pulsante **Seleziona**, attiva **Selezione a mano libera (lazo)** e traccia il gruppo
sul canvas; Maiusc/Cmd aggiunge, Alt sottrae. Scegli **Solo selezionate** e **Stesso nome / gruppo**:
le unità condividono il nome ma conservano identificativi distinti e geometrie separate.

Per la ricognizione scegli **UT**, indicando il progetto: nella TOC comparirà **Unità topografiche**,
eventualmente seguita dal nome del gruppo. Per lo scavo rimangono US, USM e gli altri tipi. La
numerazione salta i numeri già occupati; **Modifica > Annulla** ripristina l'intera operazione.
I dati UT si riferiscono alla scheda `ut_table` di PyArchInit e non vengono pubblicati come schede US.

Dall'app **1.5.2**, il menu **Etichette** nel pannello Layer permette di accendere o spegnere le
scritte di un layer mantenendo visibili le geometrie, oppure le etichette di tutti i layer insieme.
Seleziona un elemento e scegli **Modifica etichetta...** per personalizzarne il testo sulla mappa senza
cambiare il numero US o UT. Le scelte si salvano nel progetto per ciascun chunk; vedi il
[pannello Layer](../gui/panes.md#layer).

Ogni guida ha le stesse parti: che cosa fa il plugin e che cosa serve prima, i dati e come prepararli, i
passi nel programma e dalla riga di comando, come leggere i risultati, i file che scrive.
