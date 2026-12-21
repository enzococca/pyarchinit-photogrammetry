# Un relitto sott'acqua, dalle foto ai disegni

Foto o video di un relitto sul fondale: il plugin *Subacqueo* sceglie le foto utili, ne ripristina i colori, mette in
bolla e in scala il rilievo con il registro di profondità; il programma lo allinea e costruisce il modello; il plugin
*Relitto* fa il disegno tecnico dello scafo e il catalogo dei suoi legni; il plugin *Mesh (MeshLab)* alleggerisce il
modello per un visualizzatore o una presentazione.

**Video** - *Dall'immersione al disegno dello scafo* (1:00) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-05-underwater.jpg" src="https://ppg-video.pyarchinit.com/cross-05-underwater.mp4" width="100%"></video>

<small>Foto: data set Sea-thru D3 di D. Akkaynak e T. Treibitz, licenza [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).</small>

## Che cosa ottieni

* le foto valutate, quelle sfocate e velate lasciate fuori, fotogrammi nitidi presi da video o da sequenze di ROV;
* colori ripristinati con la distanza di ogni pixel, un rilievo in bolla in metri con le quote sotto la superficie;
* nuvola densa, DEM, ortofoto e modello con texture del relitto;
* piano di costruzione, piano delle linee d'acqua, profilo e pianta dello scafo in SVG, PDF, PNG e DXF; il catalogo dei
  legni con le misure, in CSV, Excel, GeoPackage, e i legni 3D in OBJ, GLB o IFC;
* una versione più leggera del modello, con la sua texture.

## Che cosa serve

* I plugin **Subacqueo**, **Relitto** e **Mesh (MeshLab)** ([Installare un plugin](../plugins/guides.md#install)).
* Le foto, oppure i video e le sequenze di immagini di un subacqueo o di un ROV; il registro di profondità del ROV o di
  un computer subacqueo, per la messa in bolla e la scala; barre di scala sul sito quando la profondità cambia poco.
* Per i disegni: un **modello in metri** - li danno il registro di profondità, le barre di scala o i riferimenti
  ([Che cosa serve](../plugins/shipwreck.md#che-cosa-serve)).

## I passi

### 1. Foto e fotogrammi

*Plugin > Subacqueo > Pannello Subacqueo*. Porta dentro le foto con *Flusso di lavoro > Foto e chunk > Aggiungi
foto...*, oppure i fotogrammi con *Fotogrammi da un video...* e *Fotogrammi da una sequenza di immagini...*
([Foto e fotogrammi](../plugins/underwater.md#photos)). *Valuta le foto*, guarda quelle segnate, *Escludi le segnate*
([Valutare le foto](../plugins/underwater.md#1-valutare-le-foto)).

### 2. Colori che bastino per allineare

Quando le foto sono troppo blu o troppo scure per allinearle: *Metodo* *Correzione rapida* con *CLAHE*, *Correggi le
foto* e *Usa le foto corrette*, prima dell'allineamento
([Un primo sguardo ai colori](../plugins/underwater.md#2-un-primo-sguardo-ai-colori)).

### 3. Allineare

*Flusso di lavoro > Allinea foto...*. Per una sequenza, togliere la *Preselezione generica* (tutte le coppie) aiuta sulla
sabbia e sulle superfici con poca tessitura ([Allineare le foto](../plugins/underwater.md#3-allineare-le-foto)).

### 4. Profondità, messa in bolla e scala

Nel riquadro *3. Profondità invece del GPS*: l'*Acqua*, *Importa il registro...*, *Stima lo scarto* quando gli orologi
sono diversi, poi *Metti in bolla e in scala*: il chunk diventa in bolla, in metri, con Z = -profondità
([Il registro di profondità, lo scarto di tempo, la messa in bolla](../plugins/underwater.md#4-il-registro-di-profondita-lo-scarto-di-tempo-la-messa-in-bolla)).

### 5. Ripristinare i colori

*Flusso di lavoro > Costruisci nuvola densa...* con *Motore: PatchMatch multi-vista* e *Solo le mappe di profondità*
spuntato ([Le mappe di profondità per il ripristino](../plugins/underwater.md#5-le-mappe-di-profondita-per-il-ripristino)).
Poi *Metodo* *Ripristino fisico*, *Correggi le foto* e *Usa le foto corrette*
([Ripristinare i colori](../plugins/underwater.md#6-ripristinare-i-colori)).

### 6. I prodotti

*Costruisci nuvola densa...*, *Costruisci modello...*, *Costruisci texture...*, *Costruisci DEM...*, *Costruisci
ortofoto...* come per ogni rilievo: usano le foto ripristinate, in metri ([I prodotti](../plugins/underwater.md#7-i-prodotti)).

### 7. Il disegno dello scafo

Nel pannello *Relitto* ([In breve](../plugins/shipwreck.md#in-breve)):

1. **Sistema della nave**: *Traccia la chiglia...* da un estremo all'altro, poi di' quale estremo è la prua
   ([Il sistema della nave](../plugins/shipwreck.md#il-sistema-della-nave));
2. **Stazioni**, regolari o da una tabella, e le **Sezioni** alle stazioni
   ([Stazioni e sezioni](../plugins/shipwreck.md#stazioni-e-sezioni));
3. **Acqua** solo quando parte dello scafo è stata fotografata attraverso la superficie dell'acqua; lasciala spenta per
   un relitto fotografato sott'acqua, e non correggere mai la rifrazione due volte ([L'acqua](../plugins/shipwreck.md#lacqua));
4. **Disegni**: *Genera...* scrive piano di costruzione, piano delle linee d'acqua, profilo e pianta
   ([I disegni](../plugins/shipwreck.md#i-disegni));
5. **Legni**: disegnati sulla vista raster o importati da una tabella, misurati sul modello; *Esporta...* in CSV, XLSX o
   GeoPackage ([I legni](../plugins/shipwreck.md#i-legni)); i legni 3D in OBJ, GLB o IFC4
   ([Esporta 3D](../plugins/shipwreck.md#esporta-3d)).

### 8. Un modello più leggero

Finiti i disegni, *Plugin > Mesh (MeshLab) > Pannello Mesh (MeshLab)*, *Misura*, poi *Decima...* fino a un numero di
facce: la texture si conserva e il risultato è una nuova versione del modello ([Decima](../plugins/mesh-tools.md#decimate)).
Esportalo con *File > Esporta > Modello (OBJ/PLY/GLB)...*, e rendi di nuovo attivo il modello completo per altre misure
([Versioni](../plugins/mesh-tools.md#versions)).

## Alla fine

* il nodo *Subacqueo* sotto il chunk: foto corrette in uso, foto segnate, profondità, messa in bolla;
* i prodotti del chunk, dalle foto ripristinate;
* `<dati del chunk>/shipwreck/drawings` con le tavole, il catalogo dei legni e le sue esportazioni;
* il modello decimato fra le versioni del modello.

## Attenzione, e quanto ci vuole

* **Poca variazione di profondità dice poco sulla scala**: su un sito piatto, una barra di scala e *Scala: dalle barre di
  scala* fanno meglio ([In bolla e in scala](../plugins/underwater.md#in-bolla-e-in-scala)).
* **Il ripristino vuole le mappe di profondità**: dove non arrivano, i colori sono solo plausibili; il plugin avvisa
  quando coprono meno del 40 % delle foto.
* **Fai i disegni sul modello completo**: le quote dei legni sono buone a circa un lato della mesh, quindi un modello
  decimato le dà più grossolane.
* **Uno scafo lungo** a risoluzione fine vuole diversi GB di memoria per i legni 3D; costruisci il rilievo a 1 cm per le
  esportazioni 3D ([Esporta 3D](../plugins/shipwreck.md#esporta-3d)).
* **Relitto misura, non ricostruisce**: ciò che manca resta mancante, e gli strumenti di ricostruzione sono dichiarati
  come ipotesi ([Che cosa non fa](../plugins/shipwreck.md#che-cosa-non-fa)).
