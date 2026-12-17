# BIM: cosa contiene l'esportazione IFC

Dalla 2.2 ogni IFC che il programma scrive è **IFC 4.3** (`IFC4X3_ADD2`, `ifcopenshell`), in metri,
georeferenziato con `IfcMapConversion` e `IfcProjectedCRS` (EPSG del chunk), e controllato con
`ifcopenshell.validate` (schema e regole WHERE) prima di dirlo scritto. Si apre in Bonsai/BlenderBIM,
Revit, Archicad, Solibri, BIMcollab Zoom, usBIM o in qualsiasi visualizzatore IFC. Le esportazioni sono
tre, scritte da un solo scrittore (`bim/project.py`):

* *File > Esporta > Esporta IFC (BIM)* (`ppg ifc`): il modello di un chunk, con le sue unità;
* i proxy delle unità (*Proxy solidi delle US* nella stessa finestra);
* **l'IFC del progetto**, *File > Esporta > IFC del progetto (IFC 4.3)* (`ppg ifc-project`): tutti i
  chunk in un file, con quello che aggiungono i plugin (vedi [L'IFC del progetto](#lifc-del-progetto)).

## L'IFC del progetto

Un `IfcProject`, un `IfcSite` (con il nome del sito del progetto) e **un'origine** per tutto il file -
la parte intera del minimo di quello che i chunk scelti contengono (modelli, DEM, proxy, quote) - con un
solo `IfcMapConversion`. La finestra fa scegliere:

* i **chunk**: per difetto tutti quelli attivi con un modello o dei prodotti. Devono stare tutti nello
  stesso sistema (nel file non si riproietta): il file prende il sistema condiviso dal maggior numero di
  chunk georeferenziati (il primo di loro a parità) e gli altri restano fuori, con il motivo nel rapporto;
  un chunk in un sistema geografico (gradi, EPSG:4326) resta sempre fuori - l'IFC vuole un sistema
  proiettato. I chunk LOCALI entrano solo se nessun chunk è georeferenziato: uno, o più di uno se è
  spuntato *Chunk locali nello stesso sistema* (chunk uniti con i legami). Un file LOCALE non ha
  conversione cartografica: l'origine è il posizionamento del sito, così ogni file dello stesso sistema
  (quello di un plugin, quello del progetto) si sovrappone;
* i **modelli del rilievo** (un `IfcGeographicElement` TERRAIN per chunk) e il loro numero di triangoli,
  500 000 per chunk per difetto (0: il modello intero - più modelli interi fanno file di gigabyte);
* le **unità stratigrafiche**: i proxy solidi quando il chunk li ha, altrimenti il modello tagliato con le
  unità della pianta (oppure uno dei due, o nessuna);
* le **quote** (`IfcAnnotation`, PredefinedType `SURVEY`, ObjectType `SpotHeight`);
* i **plugin** che contribuiscono, una spunta ciascuno.

Cosa contiene il file oltre agli elementi:

| Entità IFC | Contenuto |
| --- | --- |
| `IfcBuilding` *Strutture* (senza piani) | le strutture in elevato scritte dai plugin (muri, torri), aggregate nel sito; creato solo quando un plugin lo chiede |
| `IfcSpatialZone` *Area N* (ObjectType *Area di scavo*) | una per area di scavo che ha unità: le unità vi sono *riferite* (un visualizzatore filtra per area), sempre contenute nel sito |
| `PyArchInit_Source` | su ogni elemento: il chunk, la sua chiave e chi l'ha scritto (`program` o il plugin con la sua versione) |
| `PyArchInit_StandIn` | su un elemento che un plugin ha scritto perché mancava quello rilevato (un muro a faccia intera per una mappa del degrado): il motivo e chi l'ha scritto |

I posizionamenti sono relativi a quello del contenitore (sito, edificio, il muro che un'apertura
svuota). I **GlobalId sono stabili**: un'unità tiene il `node_uuid` della sua scheda, gli altri elementi
hanno un UUID 5 del loro chunk e del loro tipo (rilievo, unità, quota), rapporti e insiemi di proprietà
id derivati dai loro proprietari. Esportando di nuovo, il nuovo file sostituisce gli elementi del
precedente in uno strumento BIM; l'IFC di un chunk e quello del progetto danno allo stesso elemento lo
stesso id. I plugin della suite (Masonry, Conservation, Architecture dalla 0.3.0, Shipwreck) usano lo
stesso spazio di nomi: gli id di Masonry e Conservation non sono cambiati, quelli di Architecture, prima
casuali, ora sono stabili.

Il **rapporto** si vede alla fine ed è scritto accanto al file (`<nome>.ifc.json`): elementi per autore,
elementi sostitutivi, chunk esclusi, plugin falliti (un errore di un plugin annulla tutto quello che ha
scritto in quel chunk; il testo dell'errore va nel log) e plugin installati che scrivono IFC per conto loro
ma non aggiungono niente al file del progetto (*aggiorna il plugin*). Riga di comando:

```bash
ppg ifc-project scavo.ppg --out scavo.ifc [--chunk "Saggio 1"]... [--no-survey] [--survey-faces 0] \
    [--units auto|proxies|surfaces|none] [--no-spot-heights] [--same-local-frame] [--no-plugin NOME]... \
    [--sito SITO] [--no-pyarchinit]
```

Le schede US (`node_uuid`, rapporti, periodi) si leggono allo stesso modo dalla finestra, dalla riga di
comando e dall'assistente - il sito del progetto nel database PyArchInit di `config.cfg` (quello collegato
nella finestra; `--sito` ne indica un altro, `--no-pyarchinit` non ne legge) - così un'unità ha lo stesso
GlobalId da tutti e tre. Una scheda si trova per area, numero e tipo: due aree con lo stesso numero di US
non condividono mai una scheda, e quella di un'altra area non si usa nemmeno quando è l'unica con quel numero. Se la
scheda o l'unità non ha l'area, basta il numero.

### Insiemi di proprietà rinominati nella 2.2

`Pset_` e `Qto_` sono riservati agli insiemi di buildingSMART (il servizio di validazione bSI segnala
ogni altro insieme con quei prefissi), così dalla 2.2 gli insiemi del programma si chiamano
`PyArchInit_*`. Un abaco o un filtro costruito su un file della 2.1 deve usare i nomi nuovi:

| Fino alla 2.1 | Dalla 2.2 |
| --- | --- |
| `Pset_PyArchInit_US` | `PyArchInit_US` |
| `Qto_PyArchInit_US` | `PyArchInit_US_Quantities` |
| `Pset_Photogrammetry` | `PyArchInit_Photogrammetry` |
| `Pset_PyArchInit_Quota` | `PyArchInit_Quota` |
| `Pset_PyArchInit_Element`, `Qto_PyArchInit_Element` (Architecture) | `PyArchInit_Element`, `PyArchInit_Element_Quantities` |
| `Pset_PyArchInit_Masonry` (Masonry) | `PyArchInit_Masonry` |
| `Pset_PyArchInit_Conservation` (Conservation) | `PyArchInit_Conservation` |

Gli insiemi standard (`Pset_Condition`, `Qto_SurfaceFeatureBaseQuantities`) tengono il loro nome. I file
della 2.1 e precedenti (IFC4) restano leggibili.

### Per chi scrive plugin: aggiungere all'IFC del progetto

Un plugin aggiunge i suoi elementi con `context.add_ifc_contributions(provider, stage=...)` (dalla 2.2.0,
`getattr(context, "ifc_hook", 0) >= 1`); `provider(chunk, ifc)` è chiamato per ogni chunk del file nella
sua fase - `elements` (muri su cui altri si appoggiano), `surfaces` (elementi sulle loro facce),
`openings` (vuoti e tamponature) - tra il rilievo del programma e le sue unità. `ifc` dà il file, i
contenitori, i posizionamenti relativi, gli id stabili della suite, `create(...)` (che rifiuta un GlobalId
già nel file), `element(gid)` e `wall_for(punto, normale)` per trovare un ospite prima di scrivere un
sostitutivo, `register_unit(...)` per prendere il posto di un'unità. Vedi
[Plugin](plugins.it.md#nellifc-del-progetto).

**Chi scrive cosa.** Murature 0.3.0 scrive i muri (fase `elements`: registrati come muri, le parti USM come
unità, così il programma non ne scrive il proxy); Conservazione 0.4.0 i degradi che vi aderiscono (fase
`surfaces`: un sostitutivo solo per un paramento senza muro, un `IfcGroup` per campagna); Elementi
architettonici 0.3.0 gli elementi e le aperture che forano quei muri (fase `openings`: un sostitutivo solo
per un'apertura che nessun muro contiene). Le versioni precedenti di questi plugin non aggiungono nulla e
il resoconto le elenca con "aggiorna il plugin".

## Due tipi di elementi

* **Superfici del rilievo** — il modello fotogrammetrico, e le unità come superfici drappeggiate:
  un `IfcGeographicElement` (`TERRAIN`) con un `IfcTriangulatedFaceSet`. Vanno bene per il
  contesto e per controllare la geometria, non per le quantità (una superficie non ha volume).
* **Proxy delle US** (*Proxy solidi delle US*) — un solido chiuso per ogni unità stratigrafica,
  costruito tra la superficie superiore dell'unità (DEM) e la sua base (vedi *Strumenti > Archeologia > Proxy 3D
  delle US*). Rendono il file utilizzabile per il computo metrico.

## Cosa porta con sé un elemento proxy

| Entità IFC | Contenuto |
| --- | --- |
| `IfcGeographicElement` (`USERDEFINED`, ObjectType `US` / `USM`...), nome `US12` / `USM3` | `IfcTriangulatedFaceSet` chiuso (watertight), colore per unità |
| `PyArchInit_US` | sito, area, US, tipo e i campi della scheda US di PyArchInit (descrizione, interpretazione, periodo, fase, formazione, ...) |
| `IfcElementQuantity` `PyArchInit_US_Quantities` | `NetVolume` (m³), `GrossArea` (area in pianta, m²), `Height`, `TopElevationMax`, `TopElevationMin`, `BottomElevationMin` |
| un'ipotesi ricostruttiva | dalla 2.4.0, un proxy segnato `"virtual": true` o un'unità di tipo `USVs`, `USVn`, `VSF` (e le loro serie): `Virtual` = True in `PyArchInit_US`, il metodo di misura delle sue quantità "ipotesi ricostruttiva (non misurata)", uno stile traslucido nel blu delle unità virtuali (vedi [Proxy 3D delle US](gui/archaeology.md#proxy-3d-delle-us)) |
| un volume approssimato | un proxy segnato `"approximate": true` (modellato in Blender, con parti che si sovrappongono): `ApproximateVolume` = True in `PyArchInit_US`, accanto a un `NetVolume` che è una stima |
| `IfcMaterial` | la formazione (`formazione`) o la definizione stratigrafica dell'unità |
| `IfcGroup` | `Periodo X - Fase Y`, uno per ogni fase cronologica |
| `IfcRelConnectsElements` | uno per ogni rapporto stratigrafico, con il suo nome (*Copre*, *Taglia*, *Si appoggia a*...) e descritto dal suo arco dell'Extended Matrix (vedi sotto) |
| `GlobalId` | il `node_uuid` della scheda US, quando ce l'ha (vedi sotto) |

Così uno strumento BIM può costruire abachi (volume per US, per materiale, per fase), filtrare per
periodo, e colorare o isolare le unità; gli stessi volumi vengono scritti nella
`computo_metrico_table` di PyArchInit da *Volume scavo / riporto*.

## Identificatori: la stessa unità in PyArchInit, nell'Extended Matrix e nell'IFC

PyArchInit dà a ogni scheda US un `node_uuid`: è l'id del nodo dell'unità nell'Extended Matrix (il
grafo che PyArchInit ed EMStudio costruiscono con s3dgraphy, e che StratiGraph condivide), e
`entity_uuid` è l'identificatore persistente della scheda. Un elemento di un'unità la cui scheda ha
un `node_uuid` prende quell'UUID come `GlobalId` (i 22 caratteri con cui l'IFC scrive un UUID:
`ifcopenshell.guid.expand(GlobalId)` lo restituisce), ed entrambi gli UUID sono anche in
`PyArchInit_US` (`node_uuid`, `entity_uuid`). Un'unità ha quindi un solo identificatore nel
database, nella matrice e nel modello BIM. Le unità senza scheda, o le schede senza `node_uuid`,
ricevono un `GlobalId` stabile del loro chunk, tipo, area e numero; se due elementi portano la stessa
unità (due chunk), il primo tiene il `node_uuid` e il successivo riceve il suo id stabile.

## Rapporti stratigrafici

Un rapporto viene scritto una volta sola, dall'unità da cui parte l'arco, qualunque sia la scheda
che lo dichiara (*Copre 2* nella scheda della US 1 e *Coperto da 1* in quella della US 2 sono una
sola connessione, dalla US 1 alla US 2). Un rapporto che indica l'area dell'altra unità raggiunge solo
l'unità di quell'area, e viene tralasciato quando il file non la contiene. La sua `Description` è l'arco dell'Extended Matrix:

| Scheda US (it / en / de) | Scritto come | Arco dell'Extended Matrix |
| --- | --- | --- |
| Copre, Coperto da / Covers, Covered by / Liegt über, Liegt unter | Copre | `overlies` |
| Taglia, Tagliato da / Cuts, Cut by / Schneidet, Wird geschnitten | Taglia | `cuts` |
| Riempie, Riempito da / Fills, Filled by / Verfüllt, Wird verfüllt durch | Riempie | `fills` |
| Si appoggia a, Gli si appoggia / Abuts, Supports / Stützt sich auf, Wird gestützt von | Si appoggia a | `abuts` |
| `>`, `<` (qualunque tipo di unità) | `>` | `is_after` |
| Continuità successiva a, Continuità precedente a / Subsequent continuity of, Prior continuity of / Nachfolgende Kontinuität von, Vorherige Kontinuität von | Continuità successiva a | `is_after` |
| Posteriore a, Anteriore a (scritti dalle versioni precedenti di questo programma) | Posteriore a | `is_after` |
| Uguale a / Same as / Entspricht | Uguale a (una volta per coppia) | `equals` |
| Si lega a / Connected to / Bindet an | Si lega a (una volta per coppia) | `bonded_to` |

Un rapporto temporale resta temporale e uno fisico resta fisico: `>` / `<` dicono soltanto che
un'unità è posteriore o anteriore, mai che copre; `Si appoggia a` (abuts) è un contatto fisico in cui
l'unità che si appoggia è la più recente, non due unità dello stesso tempo. `>>` / `<<` legano un'unità
ai suoi paradati (documenti, estrattori, proprietà): non sono rapporti stratigrafici e non vengono
scritti. La vecchia grafia *Wird gestüzt von* si legge ancora.

L'esportazione del rilievo con le unità (*Esporta IFC*, unità disegnate o di un sito PyArchInit)
porta gli stessi identificatori e rapporti; i poligoni di una stessa unità fanno un solo elemento.

## Limiti

* I solidi sono 2,5D: una quota superiore e una inferiore per ogni cella del DEM. Aggetti, nicchie
  e gallerie non sono rappresentati; i muri hanno facce verticali lungo la loro pianta.
* Niente oggetti parametrici dal programma (nessun `IfcWall` a strati): le unità archeologiche non
  sono componenti edilizi, e un muro parametrico modificabile sarebbe una reinterpretazione. Muri,
  aperture e degradi vengono dai plugin (Masonry, Architecture, Conservation) nell'IFC del progetto.
* Le unità restano `IfcGeographicElement` (letto da ogni visualizzatore) e non l'`IfcGeotechnicalStratum`
  dell'IFC 4.3, che pochi strumenti mostrano.
* I rapporti usano `IfcRelConnectsElements` con il nome del rapporto e l'arco dell'Extended
  Matrix; non esiste un vocabolario IFC standard per la stratigrafia, così gli altri strumenti li
  mostrano come connessioni generiche.
