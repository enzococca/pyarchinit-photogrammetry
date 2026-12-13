# Flussi di lavoro

Le guide del programma e di ogni plugin spiegano uno strumento alla volta. Queste pagine seguono un lavoro dall'inizio
alla fine, passo per passo, attraverso il programma e più plugin: che cosa ottieni, che cosa serve, i passi in ordine,
i prodotti alla fine e le cose a cui fare attenzione. Ogni passo rimanda alla sezione della guida che lo descrive per
intero.

Dove due strumenti sono uniti da un passo a mano - un file esportato da uno e aperto nell'altro, un'esportazione fatta in
PyArchInit - la pagina lo dice.

| Flusso di lavoro | Strumenti | Che cosa ottieni |
|---|---|---|
| [Dal piano di volo al sito web](survey-to-site.md) | Piani di volo, programma, Terreno, Samgeo, PyArchInit o Archivio GIS, sito web | un rilievo da drone pianificato, volato, elaborato, letto, archiviato e pubblicato |
| [Un muro in elevato](wall.md) | prospetti del programma, Murature, PhotoCAD, Conservazione, PyArchInit | forma e pietre di un paramento, USM con i rapporti, la mappa del suo stato, tavole, DXF, IFC |
| [Le pietre di un sito](stones.md) | lo strumento delle pietre (SAM 2.1) su ortofoto e prospetti, Murature | ogni pietra di strutture crollate o di un paramento, disegnata e misurata |
| [Uno splat pulito](splat.md) | maschere con SAM 2.1, Spirula, Mesh (MeshLab), Blender ed EMtools | uno splat di un oggetto senza il suo sfondo, una mesh da quello, abbastanza leggera da presentare in Blender |
| [La stratigrafia in 3D](stratigraphy-3d.md) | disegni delle unità, GeoAI, proxy delle US, PyArchInit, Blender ed EMtools, IFC, sito web | unità disegnate e imparate, i loro solidi e volumi, l'Extended Matrix in Blender, un modello IFC |
| [Prospezione del paesaggio](landscape.md) | terrio o la classificazione del programma, Sentinel-2, Geofisica, Terreno, Geoarcheologia, Paesaggio nel tempo, Mappa delle anomalie | crop mark, anomalie geofisiche, una mappa delle anomalie verificata con i sondaggi, forme del rilievo, superfici dai sondaggi e scenari della superficie in un solo progetto |
| [Subacqueo e relitti](underwater.md) | Subacqueo, programma, Relitto, Mesh (MeshLab) | il rilievo di un relitto con colori e profondità ripristinati, i disegni dello scafo, il catalogo dei legni |
| [Architettura e BIM](architecture-bim.md) | Elementi architettonici, Murature, Conservazione, l'IFC del programma | elementi parametrici, muri e il loro stato come file IFC per un programma BIM |
| [Altri strumenti](other-instruments.md) | scansioni laser, terrio, Linee elettriche | scansioni e lidar con la fotogrammetria, un modello del terreno, linee aeree trovate e tolte dal DEM |

I plugin si installano dal programma (*Strumenti > Plugin...*): vedi [Installare un plugin](../plugins/guides.md#install).

## Quale strumento alimenta quale

Costruita solo dai passi di queste pagine: che cosa produce uno strumento, quale strumento lo prende, e che cosa ne esce.

| Ingresso | Lo prende | Uscita |
|---|---|---|
| un DEM o un'ortofoto del progetto | Piani di volo | volo che segue il terreno, copertura sul suolo vero, lo sfondo del piano |
| i marker del chunk con coordinate | Piani di volo | target GNSS come discese del drone |
| le foto del volo, con le loro posizioni | Piani di volo (*Confronta*) | scatti abbinati e mancanti, la copertura ottenuta |
| la nuvola classificata come terreno (programma, o terrio) | il programma (*Costruisci DEM...*) | un modello del terreno (DTM) |
| il DEM attivo | Terreno, Paesaggio nel tempo | idrologia, forme del rilievo, conche e rilievi; scenari di erosione e deposito |
| una simulazione di Paesaggio nel tempo | le versioni del DEM | una superficie simulata che Terreno e gli strumenti del programma usano quando è attiva |
| i crop mark di Sentinel-2, le griglie di Geofisica, il rilievo di Terreno, i sondaggi di Geoarcheologia (registro dei livelli) | Mappa delle anomalie | dove fonti indipendenti concordano, poligoni di anomalia verificati con i sondaggi |
| l'ortofoto, o una visualizzazione del rilievo del DEM | Samgeo | proposte che diventano unità, classi della nuvola, un GeoPackage |
| le unità disegnate e controllate | GeoAI | un modello applicato a un altro rilievo, proposte che diventano unità |
| l'ortofoto, e un modello addestrato su Roboflow | Roboflow | proposte per classe che diventano unità, classi della nuvola, un GeoPackage; i tasselli incerti di nuovo su Roboflow da etichettare |
| le unità in pianta e i DEM | il programma (*Proxy 3D delle US...*) | solidi chiusi con il loro volume |
| le schede US del database PyArchInit collegato | Blender ed EMtools (*Crea l'em.json da PyArchInit...*) | `<sito>.ppg.em.json` con unità, epoche e rapporti, collegato al chunk |
| i proxy, il modello attivo, l'em.json (esportato da PyArchInit o creato dal plugin) | Blender ed EMtools | un progetto EM in Blender; unità virtuali di ritorno come proxy con volume |
| i proxy e l'em.json collegato | il sito web | volumi delle unità raggruppati per epoca |
| i proxy o le unità | il programma (*Esporta IFC (BIM)...*) | IFC4 con quantità e rapporti |
| un prospetto del programma su un piano, un cilindro o un muro tracciato in pianta | Murature, Conservazione | facce, pietre, USM; degrado, lesioni, interventi |
| un prospetto mostrato, l'ortofoto o il DEM | PhotoCAD | un disegno vettoriale al suo posto; contorni in US o USM |
| le pietre di una conversione PhotoCAD di un prospetto | Murature (*Misura le pietre*) | dimensioni, filari e quota di malta, con le pietre dello strumento e quelle disegnate a mano |
| USM nei disegni di un prospetto (disegnate, o da PhotoCAD) | Murature (*Proponi rapporti...*) | rapporti scritti in PyArchInit |
| un muro di Murature | Conservazione (*IFC 4.3...*) | surface feature su quel muro (sul muro di ogni tratto lungo un muro tracciato), con il suo GlobalId |
| il modello e le sezioni del chunk | Elementi architettonici | solidi parametrici, STEP e IFC |
| le maschere delle foto e la nuvola densa | Spirula | uno splat che lascia fuori le parti mascherate |
| uno splat | Spirula (*Mesh dallo splat...*) | una mesh tenuta come versione del modello |
| il modello attivo | Mesh (MeshLab) | una nuova versione: decimata, rimagliata, levigata, riparata |
| foto ripristinate e messe in bolla da Subacqueo | il programma | prodotti in metri con le quote sotto la superficie |
| il modello di uno scafo | Relitto | sezioni, disegni, il catalogo dei legni, legni 3D |
| i marker sui picchetti di una griglia | Geofisica | la griglia georeferenziata sul rilievo |
| il DEM | Geoarcheologia | le quote dei collari lasciate vuote |
| il modello 3D delle unità di Geoarcheologia | Geofisica (ERT) | la sezione ERT nella vista 3D con le unità e le carote |
| una scansione laser o una nuvola lidar (programma, o terrio) | il programma (*Allinea chunk...*, *Colori dalle foto (scansioni)...*) | la nuvola sulla fotogrammetria, colorata dalle foto |
| una nuvola densa con i suoi cavi | Linee elettriche | conduttori e pali; classi 14 e 15 da togliere dal DEM |
