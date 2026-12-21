# Un edificio per l'HBIM: elementi, muri e il loro stato

Un edificio in elevato rilevato in fotogrammetria, portato in IFC per un programma BIM: il plugin *Elementi
architettonici* adatta colonne, modanature, archi, volte, porte e finestre come solidi parametrici; il plugin
*Murature* fa i muri dalle loro facce, con le loro USM; il plugin *Conservazione* mette lo stato di un paramento sul
suo muro; il programma esporta le unità stratigrafiche. Ognuno scrive il proprio file IFC: i file si affiancano nel
programma BIM.

**Video** - *Dal modello all'IFC* (0:42) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-07-architecture-bim.jpg" src="https://ppg-video.pyarchinit.com/cross-07-architecture-bim.mp4" width="100%"></video>

## Che cosa ottieni

* solidi parametrici (STEP e IFC) degli elementi architettonici, ciascuno con il suo scarto dal modello;
* i muri come `IfcWall`, lo spessore misurato fra due facce, le loro USM come parti con i loro rapporti;
* il degrado, le lesioni e gli interventi di un paramento come surface feature IFC 4.3 sul suo muro;
* le unità dello scavo, o i loro proxy, nell'IFC del programma;
* profili e sezioni DXF degli elementi, tavole delle facce.

## Che cosa serve

* Un chunk con un **modello in metri** (un sistema proiettato, o un sistema locale con una scala), un'ortofoto o un
  DEM su cui disegnare in pianta, e prospetti o sezioni dove gli elementi si leggono su di essi
  ([Cosa serve](../plugins/architecture.md#cosa-serve)).
* I plugin **Elementi architettonici** (con CadQuery, circa 900 MB, che installa da sé), **Murature** e
  **Conservazione** ([Installare un plugin](../plugins/guides.md#install)). CadQuery non ha una build per Windows su
  ARM.
* Un programma BIM che apra i file IFC, per metterli insieme.

## I passi

### 1. Il modello, i prospetti e le sezioni

*Flusso di lavoro > Allinea foto...*, *Costruisci nuvola densa...*, *Costruisci modello...*, *Costruisci ortofoto...*;
i prospetti delle facce e le sezioni attraverso aperture e volte con *Flusso di lavoro > Prospetti e sviluppi >
Prospetto o sviluppo cilindrico...* o con il pulsante *Prospetto* ([Prospetti](../gui/processing.md#prospetti)).

### 2. Gli elementi architettonici

Nel pannello *Elementi architettonici*, dopo *Installa CadQuery* ([In breve](../plugins/architecture.md#in-breve)):

* **Colonna...**: la zona della colonna in pianta, due quote ([La colonna](../plugins/architecture.md#la-colonna));
* **Modanatura...**: un percorso sulla pianta, su un prospetto o una sezione, oppure due marker
  ([La modanatura](../plugins/architecture.md#la-modanatura));
* **Arco / volta...**: una sezione del progetto e un clic dentro l'apertura ([L'arco e la volta](../plugins/architecture.md#larco-e-la-volta));
* **Porta / finestra...**: un clic dentro l'apertura sulla pianta; lo spessore del muro quando ne è stata fotografata
  una sola faccia ([Porte e finestre](../plugins/architecture.md#porte-e-finestre)).

Leggi lo **scarto** di ciascuno: la mediana, il 90° percentile e il massimo della distanza del modello dal solido
([Come si legge lo scarto](../plugins/architecture.md#come-si-legge-lo-scarto)). Poi *Esporta IFC...* (o *File >
Esporta > Dai plugin > Elementi architettonici (IFC)*), *Esporta STEP...* o *DXF...* ([File e
formati](../plugins/architecture.md#file-e-formati)).

### 3. I muri

Nel pannello *Murature*, un **Nuovo muro...** con le sue facce su piani (due facce dello stesso muro, rivolte da parti
opposte, danno lo spessore misurato), **Forma**, **Trova le pietre...** e **Misura le pietre**, le USM e **Proponi
rapporti...**, poi **IFC del muro...** ([Facce](../plugins/masonry.md#facce), [Uscite](../plugins/masonry.md#uscite)).
I passi sono quelli di [Un muro in elevato](wall.md).

### 4. Lo stato dei paramenti

Nel pannello *Conservazione*, una campagna sul prospetto di una faccia del muro di Murature, poi **IFC 4.3...**: gli
elementi diventano `IfcSurfaceFeature` su quel muro, con lo stesso GlobalId del file di Murature, quando il plugin
Murature è installato ([IFC 4.3](../plugins/conservation.md#ifc-43)).

### 5. Le unità

*File > Esporta > Esporta IFC (BIM)...*: le unità disegnate, quelle di un sito PyArchInit, o i loro solidi proxy, con o
senza
il rilievo intero ([BIM e IFC](../gui/archaeology.md#bim-e-ifc), [Che cosa contiene l'esportazione IFC](../bim.md)).

### 6. Metterli insieme

Apri insieme i file IFC nel programma BIM: è un passo a mano, perché il programma e i plugin non li uniscono in un file
solo. Ogni file è in metri e porta la sua georeferenziazione come `IfcMapConversion`, ciascuno su un'origine tonda sua:
se si allineano dipende da come il programma BIM la legge, quindi controllali su un elemento che hanno in comune, come
un muro e gli elementi che porta.

## Alla fine

* `<dati del chunk>/architecture/<id>/` per ogni elemento: STEP, STL, la mesh mostrata ed `element.json`; i file IFC e DXF
  che hai esportato;
* l'IFC di ogni muro, l'IFC 4.3 delle campagne di conservazione, l'IFC delle unità;
* le tavole e i disegni delle facce.

## Attenzione, e quanto ci vuole

* **L'apertura vuole un muro nell'IFC**: il plugin Elementi architettonici scrive intorno a ogni apertura un **muro
  sostitutivo** - il tratto misurato intorno a essa - segnato come tale nel suo property set. Non è il muro del plugin
  Murature: nel programma BIM sono due elementi separati sullo stesso tratto.
* **Due schemi IFC**: Elementi architettonici, Murature e il programma scrivono IFC4; Conservazione scrive IFC 4.3
  (`IFC4X3_ADD2`). I visualizzatori reggono male le surface feature: quasi tutti le mostrano come elementi comuni,
  qualcuno per niente.
* **Lo scarto confronta il solido con il modello**, non con il monumento: il modello stesso sta a qualche millimetro
  dalla superficie vera ([Come si legge lo scarto](../plugins/architecture.md#come-si-legge-lo-scarto)).
* **Un sistema che cambia dopo** (riferimenti aggiunti, un altro sistema) lascia gli elementi nel sistema vecchio: il
  plugin li rifiuta finché non premi **Ricostruisci**
  ([Quando il sistema del chunk cambia](../plugins/architecture.md#quando-il-sistema-del-chunk-cambia)).
* **La prima esecuzione di CadQuery** dopo l'installazione prende circa un minuto.
