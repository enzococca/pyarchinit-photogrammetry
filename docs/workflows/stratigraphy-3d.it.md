# La stratigrafia dello scavo in 3D

Le unità di uno scavo disegnate sull'ortofoto, numerate con i loro rapporti in PyArchInit; un modello GeoAI
addestrato sui disegni che hai controllato e applicato al rilievo di un altro giorno o di un altro saggio; le unità
trasformate in proxy 3D con il loro volume; i proxy in Blender con l'Extended Matrix del sito, in un modello IFC e nel
sito web.

**Video** - *La stratigrafia in 3D* (0:41) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-04-stratigraphy-3d.jpg" src="https://ppg-video.pyarchinit.com/cross-04-stratigraphy-3d.mp4" width="100%"></video>

## Che cosa ottieni

* le unità disegnate, numerate, con le schede US e i rapporti in PyArchInit;
* un modello GeoAI tuo (`.ppgseg`) e le sue proposte su un altro rilievo, controllate e trasformate in unità;
* un solido chiuso per ogni unità con volume, area e quote;
* un progetto EM per Blender ed EMtools, tenuto aggiornato, con le unità virtuali modellate in Blender di nuovo nel
  programma con il loro volume;
* un file IFC4 con le unità come elementi che portano quantità e rapporti;
* nel sito web, le schede delle unità e i loro volumi, raggruppati per epoca.

## Che cosa serve

* Un database PyArchInit collegato (*PyArchInit > Connetti...*) e il sito del progetto scelto
  ([PyArchInit](../gui/archaeology.md#pyarchinit)).
* Un'ortofoto e un DEM dello scavo; per i proxy delle unità asportate, il DEM rilevato dopo l'asportazione (un altro
  chunk nello stesso sistema).
* I plugin **GeoAI** (con PyTorch, che installa da sé; consigliata una scheda grafica) e **Blender ed EMtools**
  ([Installare un plugin](../plugins/guides.md#install)); Blender 4.2 o successivo, EMtools 1.6 in Blender per la
  sincronizzazione dal vivo.
* PyArchInit in QGIS, per esportare l'em.json del sito; o nemmeno quello: Blender ed EMtools 0.3.0 lo crea dal
  database PyArchInit collegato.

## I passi

### 1. Disegnare e controllare le unità

*Strumenti > Disegno > Disegna unità stratigrafica* (o *Mano libera*), con i campi di
`pyunitastratigrafiche` nella sua scheda ([Unità stratigrafiche](../gui/drawing.md#unita-stratigrafiche)). Gli
strumenti SAM del programma (*Strumenti > Disegno > Segment Anything (SAM)*) disegnano un'unità con un clic o un
riquadro ([Segment Anything](../gui/drawing.md#segment-anything)). Controlla ogni contorno: GeoAI impara da quelli.

### 2. Insegnare a GeoAI dai disegni controllati

*Plugin > GeoAI > Pannello GeoAI* ([Nel programma](../plugins/geoai.md#nel-programma)):

1. scegli il campo delle unità (per esempio `tipo`) e assegna a ogni valore una classe e un tipo US;
2. **Disegna area verificata**: solo l'area in cui ogni unità è stata disegnata; il terreno senza unità al suo interno
   è sfondo;
3. **Prepara dataset...** in una nuova cartella (RGB come predefinito; si possono aggiungere un DEM, bande
   multispettrali o termiche, [Input opzionali](../plugins/geoai.md#dem-multispettrale-e-termico-opzionali));
4. **Addestra modello...** in una nuova cartella: la validazione dà la IoU per classe.

### 3. Applicarlo a un altro rilievo

Rendi attivo il chunk di un altro giorno o di un altro saggio (o apri il suo progetto) e **Applica modello...** nel
pannello GeoAI: l'ortofoto deve avere la risoluzione dell'addestramento. Le proposte arrivano in azzurro; elimina quelle
sbagliate con *Seleziona* e Canc, poi **US** trasforma le altre in unità. GeoAI propone classi di materiale e di
aspetto, non rapporti.

### 4. Numeri e rapporti

*Strumenti > Archeologia > Proponi US e rapporti (Extended Matrix)...*: le unità senza numero ne ricevono uno, dopo
l'ultima US del
sito; i rapporti vengono dai contatti in pianta e dal gradino del DEM fra le unità. *Applica e scrivi in PyArchInit*
crea le schede US e scrive i rapporti nei due versi ([Proposta di US e rapporti](../gui/archaeology.md#proposta-di-us-e-rapporti)).
Con un rilievo per fase, *Strumenti > Archeologia > Fasi dello scavo (volumi e rapporti)...* aggiunge i volumi fra le
fasi e i *copre* proposti dall'ordine dei rilievi ([Fasi dello scavo](../gui/archaeology.md#fasi-dello-scavo)).

### 5. I proxy 3D

*Strumenti > Archeologia > Proxy 3D delle US...*: ogni unità diventa un solido chiuso fra il DEM e una base - un piano,
il DEM
rilevato dopo l'asportazione dell'unità, uno spessore, il punto più basso ([Proxy 3D delle US](../gui/archaeology.md#proxy-3d-delle-us)).
Nel pannello *Proxy US*, *Quote nella scheda US* scrive le quote nelle schede e *Pubblica in PyArchInit* registra ogni
proxy come media 3D della sua US.

### 6. La matrice del sito, da PyArchInit

Il plugin crea la matrice dalle schede US senza uscire dal programma: *Crea l'em.json da PyArchInit...* (nel suo
menu o nel suo pannello) scrive `<sito>.ppg.em.json` - un'unità per scheda, un'epoca per periodo e fase, i rapporti
delle schede come archi (*Copre* → `overlies`, *Taglia* → `cuts`, *Riempie* → `fills`, *Si appoggia a* → `abuts`,
`>` → `is_after`, *Uguale a* → `equals`, *Si lega a* → `bonded_to`) - e lo collega al chunk. Ciò che non diventa un
arco è elencato, mai indovinato, e un file che c'è già non è mai sovrascritto senza chiedere; rifallo quando le schede
cambiano ([Crea l'em.json da PyArchInit](../plugins/blender-em.md#build)). Da riga di comando:
`ppg plugin blender-em emjson PROGETTO [--site SITO] [--area AREA]`.

Oppure esportalo da PyArchInit in QGIS: *Extended Matrix → Esporta progetto EM per EMStudio…* scrive `<sito>.em.json`
nella cartella `EM` di un progetto EM, *Extended Matrix → Esporta sito in em.json…* il file da solo; ripetilo quando le
schede cambiano ([In breve](../plugins/blender-em.md#in-breve)).

### 7. Blender ed EMtools

*Plugin > Blender ed EMtools > Pannello Blender ed EMtools*:

1. *Collega em.json...* (già fatto se l'ha creato il plugin): le unità della matrice, ciascuna con il suo proxy ([Collega l'em.json](../plugins/blender-em.md#link));
2. *Apri in Blender (aggiornato dal vivo)*: i proxy in `EM/proxies`, il rilievo in `RB`, Blender aperto su di loro
   ([Apri in Blender](../plugins/blender-em.md#blender));
3. *Sincronizza con EMtools*, dopo *Sync* in EMtools: un proxy scelto in Blender seleziona la sua unità nel pannello, e
   viceversa ([Sincronizza con EMtools](../plugins/blender-em.md#sync));
4. modella in Blender ciò che i DEM non possono dare - un'unità virtuale, una ricostruzione - e rimandalo con **Invia al
   programma** nel pannello *PPG*: entra nel chunk come proxy della sua unità, con il suo volume
   ([Da Blender di nuovo nel programma](../plugins/blender-em.md#take)).

### 8. Il modello IFC

*File > Esporta > Esporta IFC (BIM)...* con i solidi dei proxy: un elemento per unità con `Pset_PyArchInit_US`, volume,
area e quote, gruppi per periodo e fase, e i rapporti come connessioni; il `GlobalId` di un'unità è il `node_uuid` della
sua scheda US, così l'unità ha un solo identificatore in PyArchInit, nella matrice e nell'IFC ([BIM e IFC](../bim.md)).

### 9. Nel sito web

Nel pannello **Pubblica sul web** spunta **Schede US da PyArchInit**: un clic su un'unità apre la sua scheda, e i
volumi delle unità vanno nella vista 3D. Con l'em.json collegato, i volumi sono raggruppati per epoca
([Schede e volumi delle US](../gui/web-publish.md#schede-e-volumi-delle-us),
[Nel sito web di un rilievo](../plugins/blender-em.md#web-site)).

## Alla fine

* in PyArchInit: le schede US con i rapporti, i poligoni in `pyunitastratigrafiche`, i proxy come media 3D, le quote
  nelle schede;
* nel progetto: le unità, le elaborazioni di GeoAI, i proxy con i loro volumi (anche quelli modellati in Blender);
* sul disco: la cartella del modello GeoAI, il progetto EM con i suoi file `.glb`, il file IFC, il sito web.

## Attenzione, e quanto ci vuole

* **L'area verificata** deve contenere solo terreno controllato: un'unità non disegnata lì dentro viene imparata come
  sfondo.
* **GeoAI vuole dati**: almeno quattro colonne di tasselli nell'area verificata, ogni classe presente in addestramento
  e in validazione; la validazione spaziale non prova che il modello funzioni su un altro sito
  ([Ambito della prima versione](../plugins/geoai.md#ambito-della-prima-versione)).
* **I proxy sono 2.5D**: una quota sopra e una sotto per cella; aggetti e nicchie non sono rappresentati
  ([Limiti](../bim.md#limiti)).
* **L'em.json di PyArchInit si legge, non si scrive mai**: il plugin scrive solo il suo `<sito>.ppg.em.json`. Dopo che
  le schede cambiano, rifallo o esportalo di nuovo da PyArchInit; il plugin lo rilegge da solo.
* **Un proxy già pubblicato in PyArchInit** che torna cambiato da Blender viene segnalato nel rapporto, da pubblicare di
  nuovo.
