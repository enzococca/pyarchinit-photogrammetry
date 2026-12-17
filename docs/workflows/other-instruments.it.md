# Scansioni laser, lidar e fotogrammetria insieme

Nuvole di punti di altri strumenti messe accanto alla fotogrammetria: scansioni laser terrestri, il lidar di un rilievo
regionale, la nuvola di un altro programma. Il programma e il plugin *terrio* le importano, il programma le allinea con
le foto e le colora, terrio ne classifica il terreno e porta le quote sullo stesso riferimento; il plugin *Linee
elettriche* trova le linee aeree nella nuvola, così che DEM e modello si possano costruire senza di esse.

## Che cosa ottieni

* una scansione laser o una nuvola lidar come nuvola densa di un chunk, allineata con il chunk fotogrammetrico, colorata
  dalle sue foto, o unita a esso;
* il terreno della nuvola classificato, un modello del terreno (DTM) costruito da quello;
* DEM e nuvole sulle stesse quote (ellissoidiche o sul geoide), un DEM regionale o un'ortofoto più vecchia sopra il
  rilievo da confrontare;
* i conduttori e i pali delle linee aeree con freccia e franco, e un DEM senza di essi;
* esportazioni per i programmi di scansione laser (E57, EPT), per le mappe web (PMTiles, MBTiles), e le linee in
  GeoPackage 3D, DXF e CSV.

## Che cosa serve

* I plugin **terrio** e **Linee elettriche** ([Installare un plugin](../plugins/guides.md#install)); terrio scarica il
  suo strumento la prima volta (circa 30 MB).
* Le scansioni (E57, PTX) o le nuvole (LAS, LAZ, COPC, EPT, PLY, E57, anche in uno zip o sul web).
* Un chunk fotogrammetrico dello stesso posto.

## I passi

### 1. Portare dentro la nuvola

* Scansioni laser: *File > Importa > Scansioni laser (E57, PTX)*: una o più scansioni diventano la nuvola densa di un
  nuovo chunk ([Scansioni laser](../gui/exports.md#scansioni-laser)).
* Qualunque altra nuvola: *Plugin > terrio > Importa nuvola di punti...*, con la *Destinazione* *un nuovo chunk*, e il
  sistema di riferimento quando il file non lo ha ([Importare una nuvola di punti](../plugins/terrio.md#import)).

### 2. Sulla fotogrammetria

* *Flusso di lavoro > Unire più chunk > Allinea chunk...* porta il nuovo chunk nel sistema di quello fotogrammetrico
  quando non è già nel
  suo sistema di riferimento; spunta i chunk nell'*Area di lavoro* per vederli insieme nella vista 3D prima e dopo
  ([Più chunk insieme](../gui/view3d.md#piu-chunk-insieme)).
* *Strumenti > Nuvola e modello > Colori dalle foto (scansioni)...* colora la scansione con le foto allineate
  dell'altro chunk.
* *Flusso di lavoro > Unire più chunk > Unisci chunk...* fa un nuovo chunk con le nuvole di entrambi, quando ne vuoi
  uno solo ([Menu: Flusso di lavoro](../gui/menus.md#flusso-di-lavoro)).

### 3. Il terreno e le quote

Sul chunk della nuvola (o su quello unito):

* *Plugin > terrio > Classifica il terreno (SMRF, CSF, PMF)...*, poi *Flusso di lavoro > Costruisci DEM...* della classe
  *Terreno*: un modello del terreno ([Classificare il terreno](../plugins/terrio.md#ground));
* *Pulisci la nuvola (LOF, DBSCAN)...* per i punti isolati e i gruppi sospesi ([Pulire la nuvola](../plugins/terrio.md#clean));
* *Quote ellissoidiche e sul geoide...* per mettere sulle stesse quote un rilievo da drone con quote GNSS e un lidar con
  quote sul geoide ([Quote ellissoidiche e sul geoide](../plugins/terrio.md#heights));
* *Raster di riferimento dal web...*: un DEM o un'ortofoto regionale sopra il rilievo, tenuti come versione, da
  confrontare ([Raster di riferimento](../plugins/terrio.md#reference)).

Il modello del terreno alimenta i plugin Terreno e Paesaggio nel tempo (vedi [Prospezione del paesaggio](landscape.md)).

### 4. Le linee aeree

*Plugin > Linee elettriche > Rileva linee elettriche...* sulla nuvola densa, meglio con il terreno già classificato
([Rilevare](../plugins/powerlines.md#detect)). Conduttori e pali compaiono sull'ortofoto e sul DEM; *Elenco delle linee
elettriche...* dà ogni conduttore. I loro punti prendono le classi 14 e 15: togli la spunta a quelle classi in *Flusso
di lavoro > Costruisci DEM...* o *Costruisci modello...* per costruirli senza i cavi
([DEM e modello senza i cavi](../plugins/powerlines.md#dem)).

### 5. Esportazioni

* *File > Esporta > Dai plugin > Nuvola di punti E57 (terrio)...*, *Nuvola di punti EPT (terrio)...*, *Ortofoto PMTiles
  (terrio)...*, *Ortofoto MBTiles (terrio)...* ([Esportazioni](../plugins/terrio.md#exports));
* *File > Esporta > Dai plugin > Linee elettriche (GeoPackage)...*, *(DXF)...*, *(CSV)...*
  ([Esportazioni](../plugins/powerlines.md#export)).

## Alla fine

* un chunk con la scansione o il lidar, allineato e colorato, oppure unito alla fotogrammetria;
* le classi della nuvola (terreno, rumore, cavi, pali), un DTM, versioni del DEM su altre quote o dal web;
* le linee aeree nel progetto e nelle loro esportazioni.

## Attenzione, e quanto ci vuole

* **I cavi sottili** spesso mancano in una nuvola fotogrammetrica vista da lontano: vola vicino alle linee, oppure usa
  una nuvola lidar importata con terrio ([Il volo](../plugins/powerlines.md#flight)).
* **Una nuvola inclinata** in un sistema locale non dà niente di sensato a Linee elettriche: la nuvola dev'essere in
  metri con la z verso l'alto ([Che cosa serve prima](../plugins/powerlines.md#before)).
* **Quote**: un drone con GNSS dà quote ellissoidiche, un DEM nazionale di solito quote sul geoide; portale insieme prima
  di confrontare.
* **Un chunk senza sistema di riferimento** rifiuta al posto della sua nuvola densa un file che ne ha uno: importalo in un
  nuovo chunk ([Nuovo chunk o al posto della nuvola](../plugins/terrio.md#destination)).
