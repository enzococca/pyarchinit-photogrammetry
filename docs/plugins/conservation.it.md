# Conservazione

Il plugin *Conservazione* mappa **lo stato di conservazione di un paramento** sui prospetti del programma, come fa un
restauratore su un fotopiano:

**Video** - *Mappatura del degrado sui prospetti* (0:57) (in inglese)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-conservation.jpg" src="https://ppg-video.pyarchinit.com/pl-conservation.mp4" width="100%"></video>

- il **degrado** come aree, ciascuna con il suo termine di un glossario condiviso;
- le **lesioni** come linee, con la loro apertura;
- gli **interventi**: le parti da trattare e quelle già trattate;
- le **note** in un punto.

La mappatura diventa una tavola in scala con la legenda, tabelle di aree e lunghezze, un DXF, GeoPackage per il GIS,
un progetto QGIS, record in PyArchInit ed elementi di superficie in un modello IFC 4.3. Una seconda campagna sullo
stesso paramento, mesi o anni dopo, si confronta con la prima. Da due rilievi di un muro il plugin fa anche i [prospetti
di restauro](#prospetti-di-restauro): originale, restaurato, perso e ipotesi in un solo disegno.

Il plugin non giudica al posto tuo. I termini vengono dai glossari delle norme e li scegli tu; le classi di condizione
e di urgenza della EN 16096 sono tue, il plugin mostra solo un *suggerimento* con la regola che lo dà; quello che
trovano i rilevatori automatici è una *proposta* finché non la accetti.

Questa pagina descrive la versione 0.6.1 del plugin, che **richiede pyarchinit-photogrammetry 1.7.8**; i prospetti lungo un muro tracciato in pianta vogliono la 2.0.0. Il README e il codice sono nel [repository dei
plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/conservation).

## In breve

1. Fai un **prospetto** del paramento con il programma (pulsante *Prospetto* o `ppg elevation`): su un piano per un
   muro, su un cilindro per una torre circolare o un'abside, lungo un muro tracciato in pianta per un muro che gira gli
   angoli.
2. Nel pannello *Conservazione* (a destra) scegli il prospetto e premi **Nuova campagna...**: data, rilevatore,
   metodo, condizioni meteo, note.
3. **Mappatura**: scegli un termine nell'elenco (per famiglia, con la ricerca in italiano, inglese o francese), poi
   **Area**, **Linea** o **Punto** e disegna sul prospetto. Una scheda chiede intensità, apertura, causa, urgenza e
   note.
4. **Proposte...**: lesioni, mancanze di materiale, classi di colore e segmenti di SAM proposti dall'immagine e dal
   rilievo. **Accetta**, **Accetta tutte** (quelle con un termine: dice quante restano da nominare) o **Scarta**.
5. **Interventi**: **Intervento (area)** / **Intervento (linea)**, oppure **Da restaurare** su un'area di degrado
   scelta nella tabella.
6. **Classi CC e UC...** (EN 16096) per il paramento, **Raccomandazione RC...** per l'oggetto in quella data.
7. **Tavola...**, **Tabelle...**, **Disegni...**, **Apri in QGIS**, **Salva in PyArchInit**, **IFC 4.3...**.
8. **Confronta...** due campagne dello stesso paramento.
9. **Restauro: proponi** e **Prospetto di restauro**: le parti restaurate e perse fra due rilievi, con le pietre originali
   e le ipotesi, in una tavola, un DXF, una tabella e una relazione.

<figure markdown="span">
  ![La finestra con una campagna sul prospetto di una torre e il pannello Conservazione](../img/plugins/conservation/window.it.jpg)
  <figcaption>Una campagna su cinque metri del prospetto sviluppato di una torre circolare (Khutm), nella vista 2D del
  programma: una mancanza dove il paramento è crollato (viola, retino verticale), pietre smosse (rosa, punti), perdita di
  malta (marrone, retino incrociato) con una nota, alveolizzazione (contorni viola) e le lesioni trovate dal rilevatore
  (rosso), una con una stuccatura da eseguire (azzurro, tratteggiata). A destra il pannello <em>Conservazione</em> con
  la scelta dei termini e la tabella della campagna.</figcaption>
</figure>

## Cosa serve a ogni passo

| Passo | Serve |
|---|---|
| Campagna e mappatura | un prospetto del programma (piano, cilindro, muro tracciato in pianta o sezione) con la sua ortofoto; un muro tracciato vuole il programma 2.0.0 |
| Proposte dal rilievo (lesioni, mancanze) | il rilievo del prospetto (`relief.tif`, scritto con ogni prospetto): lavorano dove ha valori e dicono quanta parte della finestra hanno coperto |
| Proposte dall'immagine (colori, SAM) | solo l'ortofoto; SAM 2.1 installato dal programma (*Strumenti > Disegno > Segment Anything (SAM)*) |
| Foto di un elemento | un chunk con le camere allineate |
| US legate agli elementi | US o USM disegnate sullo stesso prospetto con *Disegna US* del programma |
| QGIS | QGIS installato |
| PyArchInit | il programma collegato a PyArchInit (menu *PyArchInit*) e il sito del progetto scelto |
| IFC 4.3 | un prospetto su piano, su cilindro o lungo un muro tracciato (le sezioni sono rifiutate); ifcopenshell, presente nell'app |
| Confronto | due campagne dello stesso paramento; per un rilievo successivo, un secondo chunk **già allineato** al primo (*Allinea chunk*) |
| Prospetto di restauro | una campagna su ciascuno di due rilievi, in due chunk allineati; per le pietre originali il plugin *Murature*, per le ipotesi le unità virtuali ([che cosa serve](#che-cosa-serve)) |

## Le norme e cosa dà ciascuna

- **ICOMOS-ISCS 2008**, *Illustrated glossary on stone deterioration patterns*: i sei gruppi (termini generali;
  fessure e deformazioni; distacchi; forme dovute a perdita di materiale; alterazioni cromatiche e depositi;
  colonizzazione biologica), 39 termini principali e i loro sottotipi. I suoi termini sono i **codici** del plugin
  (`ISCS.CRACK`, `ISCS.CRACK.HAIR_CRACK`, `ISCS.ALVEOLIZATION`, `ISCS.CRUST.BLACK_CRUST`...). [Il glossario sul sito
  di ICOMOS](https://www.icomos.org/public/publications/monuments_and_sites/15/pdf/Monuments_and_Sites_15_ISCS_Glossary_Stone.pdf).
- **UNI 11182:2006**, *Materiali lapidei naturali ed artificiali - Descrizione della forma di alterazione*: i 27
  termini italiani (alterazione cromatica, alveolizzazione, crosta, distacco, efflorescenza, erosione, fessurazione,
  lacuna, mancanza, patina biologica...). Ognuno è collegato al termine o ai termini ICOMOS-ISCS a cui corrisponde.
  Una tabella ufficiale non esiste: **la corrispondenza è del plugin**, tenuta come dati. Un elemento conserva
  entrambi i codici; l'interfaccia italiana mostra prima il termine UNI, quella inglese il termine ICOMOS-ISCS; la
  tavola li stampa entrambi.
- **Termini locali** (`LOCAL.*`): sintomi murari e strutturali che nessuno dei due glossari ha (fuori piombo,
  spanciamento, perdita di malta, conci spostati, giunto aperto). In ogni esportazione sono segnalati come non
  normativi. Un progetto può aggiungere i suoi.
- **EN 15898:2019**, *Main general terms and definitions*: le parole dei record (condizione, danno, degrado,
  conservazione, restauro, intervento, trattamento...) e le famiglie degli interventi (preventivi; correttivi: pulitura,
  consolidamento, desalinizzazione, biocida, stuccatura, iniezione, ristilatura dei giunti, protezione, reintegrazione,
  sostituzione, rimozione di materiali precedenti; restauro).
- **EN 16096:2012**, *Condition survey and report of built cultural heritage*: per componente (qui il paramento) una
  **classe di condizione CC 0-3** e una **classe di urgenza UC 0-3**; per l'oggetto intero una **classe di
  raccomandazione RC 0-3**, una per data di rilievo. Le diciture delle classi sono quelle citate dalla norma nella
  letteratura (il testo non è liberamente disponibile; quelle italiane sono una traduzione del plugin): controllale
  sulla tua copia della norma.
- **IFC 4.3 (ISO 16739-1:2024)**: `IfcSurfaceFeature` (DEFECT, TREATMENT) attaccato al muro con
  `IfcRelAdheresToElement`.

Le classi della EN 16096 come le mostra il plugin. **Le diciture inglesi vengono da una fonte secondaria** (una tesi
che cita la norma, il cui testo non è liberamente disponibile); quelle italiane sono una traduzione del plugin:
controllale sulla tua copia della norma prima di stamparle in un rapporto.

| Classe | Condizione (CC) | Urgenza (UC) | Raccomandazione (RC) |
|---|---|---|---|
| 0 | Nessun sintomo | Lungo termine | Nessuna misura |
| 1 | Sintomi lievi | Medio termine | Manutenzione / conservazione preventiva |
| 2 | Sintomi moderatamente forti | Breve termine | Riparazione moderata e/o ulteriori indagini |
| 3 | Sintomi gravi | Urgente e immediato | Interventi importanti basati sulla diagnosi |

I nomi dei termini sono quelli dei glossari. Le definizioni di una riga sono parafrasi del plugin, con la pagina o la
sezione della fonte: per il testo vero leggi i glossari.

### La legenda

**Nessuna norma prescrive colori o retini** (i retini della vecchia NorMaL 1/88 non sono arrivati in una forma
usabile): la legenda qui sotto è quella predefinita del plugin. Colore e retino di un termine si cambiano per il
progetto (nella 0.1.0 dalla riga di comando, `legend --set`), e la legenda è scritta anche come stili QGIS. La
tabella è generata dal vocabolario del plugin (`scripts/legend_table.py`).

<!-- legend:start -->
**Termini dei glossari (ICOMOS-ISCS e UNI 11182)**

| Codice | Nome ICOMOS-ISCS | Nome UNI 11182 | Colore | Retino (matplotlib / DXF) |
|---|---|---|---|---|
| `ISCS.ALTERATION` | Alteration | - | <span style="color:#7f7f7f">&#9632;</span> `#7f7f7f` | `//` / `ANSI31` |
| `ISCS.DAMAGE` | Damage | - | <span style="color:#999999">&#9632;</span> `#999999` | `\\` / `ANSI32` |
| `ISCS.DECAY` | Decay | - | <span style="color:#666666">&#9632;</span> `#666666` | `xx` / `ANSI37` |
| `ISCS.DEGRADATION` | Degradation | - | <span style="color:#b3b3b3">&#9632;</span> `#b3b3b3` | `..` / `DOTS` |
| `ISCS.DETERIORATION` | Deterioration | - | <span style="color:#4d4d4d">&#9632;</span> `#4d4d4d` | `++` / `CROSS` |
| `ISCS.WEATHERING` | Weathering | - | <span style="color:#8c8c8c">&#9632;</span> `#8c8c8c` | `--` / `LINE` |
| `ISCS.CRACK` | Crack | fessurazione | <span style="color:#d62728">&#9632;</span> `#d62728` | `//` / `ANSI31` |
| `ISCS.CRACK.FRACTURE` | Fracture | fessurazione | <span style="color:#e8505b">&#9632;</span> `#e8505b` | `\\` / `ANSI32` |
| `ISCS.CRACK.STAR_CRACK` | Star crack | - | <span style="color:#b2182b">&#9632;</span> `#b2182b` | `xx` / `ANSI37` |
| `ISCS.CRACK.HAIR_CRACK` | Hair crack | - | <span style="color:#ff6f61">&#9632;</span> `#ff6f61` | `..` / `DOTS` |
| `ISCS.CRACK.CRAQUELE` | Craquele | - | <span style="color:#c51b7d">&#9632;</span> `#c51b7d` | `++` / `CROSS` |
| `ISCS.CRACK.SPLITTING` | Splitting | - | <span style="color:#8b0000">&#9632;</span> `#8b0000` | `--` / `LINE` |
| `ISCS.DEFORMATION` | Deformation | deformazione | <span style="color:#ff3355">&#9632;</span> `#ff3355` | `\|\|` / `ANSI33` |
| `ISCS.BLISTERING` | Blistering | rigonfiamento | <span style="color:#ff7f0e">&#9632;</span> `#ff7f0e` | `//` / `ANSI31` |
| `ISCS.BURSTING` | Bursting | - | <span style="color:#fdae61">&#9632;</span> `#fdae61` | `\\` / `ANSI32` |
| `ISCS.DELAMINATION` | Delamination | distacco | <span style="color:#e6550d">&#9632;</span> `#e6550d` | `xx` / `ANSI37` |
| `ISCS.DELAMINATION.EXFOLIATION` | Exfoliation | esfoliazione | <span style="color:#fd8d3c">&#9632;</span> `#fd8d3c` | `..` / `DOTS` |
| `ISCS.DISINTEGRATION` | Disintegration | disgregazione | <span style="color:#d95f0e">&#9632;</span> `#d95f0e` | `++` / `CROSS` |
| `ISCS.DISINTEGRATION.CRUMBLING` | Crumbling | - | <span style="color:#f16913">&#9632;</span> `#f16913` | `--` / `LINE` |
| `ISCS.DISINTEGRATION.GRANULAR_DISINTEGRATION` | Granular disintegration | disgregazione | <span style="color:#feb24c">&#9632;</span> `#feb24c` | `\|\|` / `ANSI33` |
| `ISCS.DISINTEGRATION.POWDERING` | Powdering, chalking | disgregazione | <span style="color:#cc4c02">&#9632;</span> `#cc4c02` | `oo` / `HONEY` |
| `ISCS.DISINTEGRATION.SANDING` | Sanding | - | <span style="color:#ffa64d">&#9632;</span> `#ffa64d` | `**` / `STARS` |
| `ISCS.DISINTEGRATION.SUGARING` | Sugaring | - | <span style="color:#e08214">&#9632;</span> `#e08214` | `///` / `ANSI34` |
| `ISCS.FRAGMENTATION` | Fragmentation | - | <span style="color:#b35806">&#9632;</span> `#b35806` | `\\\` / `ANSI35` |
| `ISCS.FRAGMENTATION.SPLINTERING` | Splintering | - | <span style="color:#f4a582">&#9632;</span> `#f4a582` | `x` / `ANSI38` |
| `ISCS.FRAGMENTATION.CHIPPING` | Chipping | - | <span style="color:#ff9933">&#9632;</span> `#ff9933` | `...` / `AR-SAND` |
| `ISCS.PEELING` | Peeling | - | <span style="color:#d94801">&#9632;</span> `#d94801` | `O` / `ESCHER` |
| `ISCS.SCALING` | Scaling | scagliatura | <span style="color:#fdd0a2">&#9632;</span> `#fdd0a2` | `-` / `DASH` |
| `ISCS.SCALING.FLAKING` | Flaking | scagliatura | <span style="color:#a63603">&#9632;</span> `#a63603` | `\|` / `BRICK` |
| `ISCS.SCALING.CONTOUR_SCALING` | Contour scaling | scagliatura | <span style="color:#ffb366">&#9632;</span> `#ffb366` | `+` / `NET` |
| `ISCS.ALVEOLIZATION` | Alveolization | alveolizzazione | <span style="color:#9467bd">&#9632;</span> `#9467bd` | `//` / `ANSI31` |
| `ISCS.ALVEOLIZATION.COVING` | Coving | - | <span style="color:#6a3d9a">&#9632;</span> `#6a3d9a` | `\\` / `ANSI32` |
| `ISCS.EROSION` | Erosion | erosione | <span style="color:#b39ddb">&#9632;</span> `#b39ddb` | `xx` / `ANSI37` |
| `ISCS.EROSION.DIFFERENTIAL_EROSION` | Differential erosion | degradazione differenziale | <span style="color:#7b4fa0">&#9632;</span> `#7b4fa0` | `..` / `DOTS` |
| `ISCS.EROSION.LOSS_OF_COMPONENTS` | Loss of components | - | <span style="color:#cab2d6">&#9632;</span> `#cab2d6` | `++` / `CROSS` |
| `ISCS.EROSION.LOSS_OF_MATRIX` | Loss of matrix | - | <span style="color:#542788">&#9632;</span> `#542788` | `--` / `LINE` |
| `ISCS.EROSION.ROUNDING` | Rounding | - | <span style="color:#8073ac">&#9632;</span> `#8073ac` | `\|\|` / `ANSI33` |
| `ISCS.EROSION.ROUGHENING` | Roughening | - | <span style="color:#5e3c99">&#9632;</span> `#5e3c99` | `oo` / `HONEY` |
| `ISCS.MECHANICAL_DAMAGE` | Mechanical damage | - | <span style="color:#a68cc4">&#9632;</span> `#a68cc4` | `**` / `STARS` |
| `ISCS.MECHANICAL_DAMAGE.IMPACT_DAMAGE` | Impact damage | - | <span style="color:#3f007d">&#9632;</span> `#3f007d` | `///` / `ANSI34` |
| `ISCS.MECHANICAL_DAMAGE.CUT` | Cut | - | <span style="color:#bcbddc">&#9632;</span> `#bcbddc` | `\\\` / `ANSI35` |
| `ISCS.MECHANICAL_DAMAGE.SCRATCH` | Scratch | - | <span style="color:#756bb1">&#9632;</span> `#756bb1` | `x` / `ANSI38` |
| `ISCS.MECHANICAL_DAMAGE.ABRASION` | Abrasion | - | <span style="color:#9e9ac8">&#9632;</span> `#9e9ac8` | `...` / `AR-SAND` |
| `ISCS.MECHANICAL_DAMAGE.KEYING` | Keying | - | <span style="color:#4a1486">&#9632;</span> `#4a1486` | `O` / `ESCHER` |
| `ISCS.MICROKARST` | Microkarst | - | <span style="color:#dadaeb">&#9632;</span> `#dadaeb` | `-` / `DASH` |
| `ISCS.MISSING_PART` | Missing part | mancanza | <span style="color:#6950a1">&#9632;</span> `#6950a1` | `\|` / `BRICK` |
| `ISCS.MISSING_PART.GAP` | Gap | lacuna | <span style="color:#8e6cbf">&#9632;</span> `#8e6cbf` | `+` / `NET` |
| `ISCS.PERFORATION` | Perforation | - | <span style="color:#2d004b">&#9632;</span> `#2d004b` | `o` / `GRAVEL` |
| `ISCS.PITTING` | Pitting | pitting | <span style="color:#c2a5cf">&#9632;</span> `#c2a5cf` | `*` / `TRIANG` |
| `ISCS.CRUST` | Crust | crosta | <span style="color:#1f77b4">&#9632;</span> `#1f77b4` | `//` / `ANSI31` |
| `ISCS.CRUST.BLACK_CRUST` | Black crust | crosta | <span style="color:#08519c">&#9632;</span> `#08519c` | `\\` / `ANSI32` |
| `ISCS.CRUST.SALT_CRUST` | Salt crust | crosta | <span style="color:#6baed6">&#9632;</span> `#6baed6` | `xx` / `ANSI37` |
| `ISCS.DEPOSIT` | Deposit | deposito superficiale | <span style="color:#3182bd">&#9632;</span> `#3182bd` | `..` / `DOTS` |
| `ISCS.DISCOLOURATION` | Discolouration | alterazione cromatica | <span style="color:#2c7fb8">&#9632;</span> `#2c7fb8` | `++` / `CROSS` |
| `ISCS.DISCOLOURATION.COLOURATION` | Colouration | alterazione cromatica | <span style="color:#253494">&#9632;</span> `#253494` | `--` / `LINE` |
| `ISCS.DISCOLOURATION.BLEACHING` | Bleaching | alterazione cromatica | <span style="color:#41b6c4">&#9632;</span> `#41b6c4` | `\|\|` / `ANSI33` |
| `ISCS.DISCOLOURATION.MOIST_AREA` | Moist area | - | <span style="color:#225ea8">&#9632;</span> `#225ea8` | `oo` / `HONEY` |
| `ISCS.DISCOLOURATION.STAINING` | Staining | macchia | <span style="color:#9ecae1">&#9632;</span> `#9ecae1` | `**` / `STARS` |
| `ISCS.EFFLORESCENCE` | Efflorescence | efflorescenza | <span style="color:#0868ac">&#9632;</span> `#0868ac` | `///` / `ANSI34` |
| `ISCS.ENCRUSTATION` | Encrustation | incrostazione | <span style="color:#4eb3d3">&#9632;</span> `#4eb3d3` | `\\\` / `ANSI35` |
| `ISCS.ENCRUSTATION.CONCRETION` | Concretion | incrostazione | <span style="color:#084081">&#9632;</span> `#084081` | `x` / `ANSI38` |
| `ISCS.FILM` | Film | pellicola | <span style="color:#7bccc4">&#9632;</span> `#7bccc4` | `...` / `AR-SAND` |
| `ISCS.GLOSSY_ASPECT` | Glossy aspect | - | <span style="color:#2b8cbe">&#9632;</span> `#2b8cbe` | `O` / `ESCHER` |
| `ISCS.GRAFFITI` | Graffiti | graffito vandalico | <span style="color:#a6bddb">&#9632;</span> `#a6bddb` | `-` / `DASH` |
| `ISCS.PATINA` | Patina | patina | <span style="color:#045a8d">&#9632;</span> `#045a8d` | `\|` / `BRICK` |
| `ISCS.PATINA.IRON_RICH_PATINA` | Iron rich patina | - | <span style="color:#74a9cf">&#9632;</span> `#74a9cf` | `+` / `NET` |
| `ISCS.PATINA.OXALATE_PATINA` | Oxalate patina | - | <span style="color:#0570b0">&#9632;</span> `#0570b0` | `o` / `GRAVEL` |
| `ISCS.SOILING` | Soiling | deposito superficiale | <span style="color:#c6dbef">&#9632;</span> `#c6dbef` | `*` / `TRIANG` |
| `ISCS.SUBFLORESCENCE` | Subflorescence | - | <span style="color:#3690c0">&#9632;</span> `#3690c0` | `xxx` / `SQUARE` |
| `ISCS.BIOLOGICAL_COLONIZATION` | Biological colonization | colonizzazione biologica | <span style="color:#2ca02c">&#9632;</span> `#2ca02c` | `//` / `ANSI31` |
| `ISCS.ALGA` | Alga | patina biologica | <span style="color:#1b7837">&#9632;</span> `#1b7837` | `\\` / `ANSI32` |
| `ISCS.LICHEN` | Lichen | - | <span style="color:#7fbc41">&#9632;</span> `#7fbc41` | `xx` / `ANSI37` |
| `ISCS.MOSS` | Moss | - | <span style="color:#4d9221">&#9632;</span> `#4d9221` | `..` / `DOTS` |
| `ISCS.MOULD` | Mould | patina biologica | <span style="color:#a6d96a">&#9632;</span> `#a6d96a` | `++` / `CROSS` |
| `ISCS.PLANT` | Plant | presenza di vegetazione | <span style="color:#006837">&#9632;</span> `#006837` | `--` / `LINE` |
| `UNI.ALTERAZIONE_CROMATICA` | Discolouration, Colouration, Bleaching | alterazione cromatica | <span style="color:#1f77b4">&#9632;</span> `#1f77b4` | `//` / `ANSI31` |
| `UNI.ALVEOLIZZAZIONE` | Alveolization | alveolizzazione | <span style="color:#9467bd">&#9632;</span> `#9467bd` | `//` / `ANSI31` |
| `UNI.COLATURA` | Staining | colatura | <span style="color:#08519c">&#9632;</span> `#08519c` | `\\` / `ANSI32` |
| `UNI.COLONIZZAZIONE_BIOLOGICA` | Biological colonization | colonizzazione biologica | <span style="color:#2ca02c">&#9632;</span> `#2ca02c` | `//` / `ANSI31` |
| `UNI.CROSTA` | Crust, Black crust, Salt crust | crosta | <span style="color:#6baed6">&#9632;</span> `#6baed6` | `xx` / `ANSI37` |
| `UNI.DEFORMAZIONE` | Deformation | deformazione | <span style="color:#d62728">&#9632;</span> `#d62728` | `//` / `ANSI31` |
| `UNI.DEGRADAZIONE_DIFFERENZIALE` | Differential erosion | degradazione differenziale | <span style="color:#6a3d9a">&#9632;</span> `#6a3d9a` | `\\` / `ANSI32` |
| `UNI.DEPOSITO_SUPERFICIALE` | Deposit, Soiling | deposito superficiale | <span style="color:#3182bd">&#9632;</span> `#3182bd` | `..` / `DOTS` |
| `UNI.DISGREGAZIONE` | Disintegration, Powdering, chalking, Granular disintegration | disgregazione | <span style="color:#ff7f0e">&#9632;</span> `#ff7f0e` | `//` / `ANSI31` |
| `UNI.DISTACCO` | Delamination, Blistering, Scaling | distacco | <span style="color:#fdae61">&#9632;</span> `#fdae61` | `\\` / `ANSI32` |
| `UNI.EFFLORESCENZA` | Efflorescence, Subflorescence | efflorescenza | <span style="color:#2c7fb8">&#9632;</span> `#2c7fb8` | `++` / `CROSS` |
| `UNI.EROSIONE` | Erosion | erosione | <span style="color:#b39ddb">&#9632;</span> `#b39ddb` | `xx` / `ANSI37` |
| `UNI.ESFOLIAZIONE` | Exfoliation | esfoliazione | <span style="color:#e6550d">&#9632;</span> `#e6550d` | `xx` / `ANSI37` |
| `UNI.FESSURAZIONE` | Crack, Fracture | fessurazione | <span style="color:#e8505b">&#9632;</span> `#e8505b` | `\\` / `ANSI32` |
| `UNI.FRONTE_DI_RISALITA` | Moist area | fronte di risalita | <span style="color:#253494">&#9632;</span> `#253494` | `--` / `LINE` |
| `UNI.GRAFFITO_VANDALICO` | Graffiti | graffito vandalico | <span style="color:#41b6c4">&#9632;</span> `#41b6c4` | `\|\|` / `ANSI33` |
| `UNI.INCROSTAZIONE` | Encrustation, Concretion | incrostazione | <span style="color:#225ea8">&#9632;</span> `#225ea8` | `oo` / `HONEY` |
| `UNI.LACUNA` | Gap, Missing part | lacuna | <span style="color:#7b4fa0">&#9632;</span> `#7b4fa0` | `..` / `DOTS` |
| `UNI.MACCHIA` | Staining | macchia | <span style="color:#9ecae1">&#9632;</span> `#9ecae1` | `**` / `STARS` |
| `UNI.MANCANZA` | Missing part | mancanza | <span style="color:#cab2d6">&#9632;</span> `#cab2d6` | `++` / `CROSS` |
| `UNI.PATINA` | Patina | patina | <span style="color:#0868ac">&#9632;</span> `#0868ac` | `///` / `ANSI34` |
| `UNI.PATINA_BIOLOGICA` | Biological colonization, Alga, Mould | patina biologica | <span style="color:#1b7837">&#9632;</span> `#1b7837` | `\\` / `ANSI32` |
| `UNI.PELLICOLA` | Film | pellicola | <span style="color:#4eb3d3">&#9632;</span> `#4eb3d3` | `\\\` / `ANSI35` |
| `UNI.PITTING` | Pitting | pitting | <span style="color:#542788">&#9632;</span> `#542788` | `--` / `LINE` |
| `UNI.PRESENZA_DI_VEGETAZIONE` | Plant | presenza di vegetazione | <span style="color:#7fbc41">&#9632;</span> `#7fbc41` | `xx` / `ANSI37` |
| `UNI.RIGONFIAMENTO` | Blistering | rigonfiamento | <span style="color:#fd8d3c">&#9632;</span> `#fd8d3c` | `..` / `DOTS` |
| `UNI.SCAGLIATURA` | Scaling, Flaking, Contour scaling | scagliatura | <span style="color:#d95f0e">&#9632;</span> `#d95f0e` | `++` / `CROSS` |

**Termini locali (murature, non normativi)**

| Codice | Nome inglese | Nome italiano | Colore | Retino (matplotlib / DXF) |
|---|---|---|---|---|
| `LOCAL.OUT_OF_PLUMB` | Out of plumb | fuori piombo | <span style="color:#8c564b">&#9632;</span> `#8c564b` | `//` / `ANSI31` |
| `LOCAL.BULGING` | Bulging | spanciamento | <span style="color:#a0522d">&#9632;</span> `#a0522d` | `\\` / `ANSI32` |
| `LOCAL.LOSS_OF_MORTAR` | Loss of mortar | perdita di malta | <span style="color:#6b3e26">&#9632;</span> `#6b3e26` | `xx` / `ANSI37` |
| `LOCAL.DISPLACED_STONES` | Displaced stones | pietre smosse | <span style="color:#c49c94">&#9632;</span> `#c49c94` | `..` / `DOTS` |
| `LOCAL.OPEN_JOINT` | Open joint | giunto aperto | <span style="color:#7f4f24">&#9632;</span> `#7f4f24` | `++` / `CROSS` |

**Interventi (famiglie di EN 15898)**

| Codice | Nome inglese | Nome italiano | Colore | Retino (matplotlib / DXF) |
|---|---|---|---|---|
| `INT.PREVENTIVE` | Preventive conservation | conservazione preventiva | <span style="color:#17becf">&#9632;</span> `#17becf` | `\|` / `ANSI33` |
| `INT.REMEDIAL` | Remedial conservation | conservazione curativa | <span style="color:#00a0b0">&#9632;</span> `#00a0b0` | `-` / `LINE` |
| `INT.CLEANING` | Cleaning | pulitura | <span style="color:#0e7c86">&#9632;</span> `#0e7c86` | `+` / `NET` |
| `INT.CONSOLIDATION` | Consolidation | consolidamento | <span style="color:#5fd3d6">&#9632;</span> `#5fd3d6` | `x` / `ANSI37` |
| `INT.DESALINATION` | Desalination | desalinizzazione | <span style="color:#007a87">&#9632;</span> `#007a87` | `o` / `GRAVEL` |
| `INT.BIOCIDE` | Biocide treatment | trattamento biocida | <span style="color:#2ec4b6">&#9632;</span> `#2ec4b6` | `.` / `DOTS` |
| `INT.FILLING` | Filling | stuccatura | <span style="color:#00b4d8">&#9632;</span> `#00b4d8` | `/` / `ANSI31` |
| `INT.GROUTING` | Grouting | iniezione | <span style="color:#0096c7">&#9632;</span> `#0096c7` | `\` / `ANSI32` |
| `INT.REPOINTING` | Repointing | ristilatura dei giunti | <span style="color:#48cae4">&#9632;</span> `#48cae4` | `*` / `TRIANG` |
| `INT.PROTECTION` | Protection, coating | protezione | <span style="color:#03045e">&#9632;</span> `#03045e` | `O` / `HONEY` |
| `INT.REINTEGRATION` | Reintegration | reintegrazione | <span style="color:#00838f">&#9632;</span> `#00838f` | `\|\|` / `BRICK` |
| `INT.REPLACEMENT` | Replacement | sostituzione | <span style="color:#26a69a">&#9632;</span> `#26a69a` | `--` / `DASH` |
| `INT.REMOVAL` | Removal of earlier materials | rimozione di materiali precedenti | <span style="color:#4dd0e1">&#9632;</span> `#4dd0e1` | `++` / `CROSS` |
| `INT.RESTORATION` | Restoration | restauro | <span style="color:#006064">&#9632;</span> `#006064` | `xx` / `SQUARE` |

**Prospetti di restauro (termini del plugin)**

| Codice | Nome inglese | Nome italiano | Colore | Retino (matplotlib / DXF) |
|---|---|---|---|---|
| `LOSS.MATERIAL` | Material lost since the earlier campaign | Perdita di materiale dopo la campagna precedente | <span style="color:#ff00ff">&#9632;</span> `#ff00ff` | `\\\\` / `ANSI37` |
<!-- legend:end -->

## Il pannello, passo per passo

### 1. Prospetto e campagna

Il pannello elenca i prospetti del chunk con le loro campagne. Una campagna è un rilievo di un paramento in una data:
viene proposta la data del chunk. **Mostra** mostra il prospetto con gli elementi della campagna nei layer *Degrado*,
*Lesioni*, *Interventi*, *Note* e *Perso* (e *Proposte*, tratteggiate). Quando il paramento appartiene a un muro del plugin
*Murature*, prende il nome del muro.

Un prospetto lungo un **muro tracciato in pianta** (plugin 0.3.0, programma 2.0.0) è un paramento come gli altri:
campagne, elementi, tavole e tabelle lavorano nelle sue (u, v), e un elemento a cavallo di un angolo si misura sulla
faccia. Il GeoPackage 3D segue la traccia attorno agli angoli, e l'IFC fa aderire gli elementi al muro di *Murature*
di ogni tratto (vedi [IFC 4.3](#ifc-43)).

<figure markdown="span">
  ![Il pannello Conservazione](../img/plugins/conservation/pane.it.png){ width="420" }
  <figcaption>Il pannello: prospetto e campagna, la scelta dei termini, i pulsanti della mappatura, la tabella degli
  elementi, gli interventi, la valutazione EN 16096, gli esiti, la sovrapposizione di un confronto e il riepilogo della
  campagna con il suggerimento del plugin.</figcaption>
</figure>

### 2. Mappatura

Scegli il termine nell'elenco: per famiglia, con la ricerca nelle tre lingue, i preferiti e gli ultimi dieci usati.

<figure markdown="span">
  ![La scelta dei termini per famiglia](../img/plugins/conservation/terms.it.png){ width="420" }
  ![La ricerca trova il termine ICOMOS-ISCS e quello UNI 11182](../img/plugins/conservation/terms-search.it.png){ width="420" }
  <figcaption>A sinistra i termini per famiglia di ICOMOS-ISCS, poi UNI 11182 e i termini locali; a destra la ricerca di
  «alveol» trova il termine ICOMOS-ISCS con il suo sottotipo e il termine UNI 11182.</figcaption>
</figure>

Poi:

- **Area**: un poligono (degrado, o una parte persa);
- **Linea**: una lesione o un giunto aperto;
- **Punto**: una nota.

L'elemento prende il termine, la sua estensione (m² o m) e la campagna. La scheda chiede l'intensità (bassa, media,
alta), l'apertura di una lesione (mm), la profondità di una mancanza (mm), causa, urgenza e note. **Foto** apre la foto
che vede meglio l'elemento, centrata su di esso: le foto sono quelle le cui camere vedono il centro dell'elemento
sulla superficie.

<figure markdown="span">
  ![La scheda di un elemento con l'elenco dei termini aperto](../img/plugins/conservation/feature-form.it.png)
  <figcaption>La scheda di una mancanza: il termine (con l'elenco aperto a destra, qui i termini ICOMOS-ISCS delle forme
  indotte da perdita di materiale), intensità, profondità, causa, urgenza, note, le foto tenute e le foto che vedono
  l'elemento, ognuna con distanza e angolo.</figcaption>
</figure>

La tabella elenca gli elementi della campagna (termine, tipo, estensione, intensità, stato, foto, note), con
l'ordinamento e un filtro per famiglia. **Modifica...** cambia il termine e gli attributi; per cambiare una geometria,
ridisegnala. *Seleziona* e Canc nella vista del programma eliminano.

Un elemento è legato alle US o USM disegnate sul paramento che ne coprono almeno **un decimo dell'area**.

### 3. Proposte (i rilevatori)

**Proposte...** fa girare un rilevatore su tutto il paramento, sull'area scelta nella tabella o su una finestra
disegnata sulla vista, in background. Oltre 30 milioni di pixel lesioni e mancanze girano a tasselli (sovrapposti di
20 cm, poi uniti); le classi di colore chiedono una finestra più piccola. Niente entra nella campagna senza
**Accetta**: le proposte sono disegnate tratteggiate, e un elemento accettato conserva `proposed:<rilevatore>` come
fonte, così le tabelle dicono cosa era automatico. Ogni rilevatore scrive i suoi parametri nelle note dell'elemento.

<figure markdown="span">
  ![La finestra Proposte con i parametri dei rilevatori](../img/plugins/conservation/proposals-dialog.it.png)
  <figcaption>La finestra <em>Proposte</em>: cosa proporre, la finestra, i parametri di lesioni e mancanze, delle classi di
  colore e di SAM.</figcaption>
</figure>

<figure markdown="span">
  ![Le proposte sul prospetto, tratteggiate, quasi tutte da nominare](../img/plugins/conservation/proposals.jpg)
  <figcaption>Le proposte sugli stessi cinque metri, tratteggiate e chiare: le lesioni (rosso) sono arrivate con il loro
  termine; i segmenti di SAM e le mancanze senza termine hanno un «?» e sono ancora da nominare. Nella campagna mostrata
  sopra le lesioni sono state accettate e il resto scartato; gli alveoli vengono da un passaggio precedente del
  rilevatore su una finestra più grande, e le aree più grandi sono state disegnate a mano.</figcaption>
</figure>

| Rilevatore | Cosa fa | Parametri (predefiniti) |
|---|---|---|
| **Lesioni** | Le valli del rilievo a più scale (hessiana, alla Frangi) unite alle linee scure e sottili dell'ortofoto (black-hat su L), assottigliate e seguite come polilinee. L'apertura è la mediana lungo la lesione della larghezza scura e, dove il rilievo ha valori, della larghezza a metà profondità. Una linea che per più del 60 % della lunghezza sta su un giunto fra due pietre disegnate sul paramento (entro 1 cm) viene scartata. Una linea più larga dell'apertura massima è un giunto di malta, non una lesione: tolta e contata. Senza pietre disegnate il pannello lo dice prima di partire e propone di disegnarle o di cambiare l'apertura massima (un giunto di questo muro, misurato). Il limite vale anche con le pietre disegnate: una vera lesione strutturale più larga viene tolta e contata, a meno di alzare il limite. | scale 2, 5, 10, 20 mm; lunghezza minima 10 cm; apertura massima 12 mm; valle minima 0,5 mm; contrasto minimo 12 L |
| **Mancanze di materiale** | Le depressioni del rilievo rispetto al muro intorno, come poligoni con la loro profondità mediana. Su una finestra con il lato minore di almeno 2 m il riferimento è una superficie di secondo grado (scarpa, spanciamento ampio) e poi una superficie locale (scala 1 m), rifatta senza le depressioni trovate, così un buco non tira il proprio riferimento; su una finestra più piccola il piano robusto della finestra. *Mancanza* oltre 0,05 m², *alveolizzazione* per le parti sotto 0,02 m² quando la finestra ne ha almeno cinque; le altre da nominare. Una depressione oltre 0,25 m² o oltre il 20 % della finestra resta da nominare con la nota «da verificare: può essere la forma del muro». | profondità minima 2 cm; area minima 0,0025 m² nel pannello, 0,01 m² dalla riga di comando; scala del riferimento 1 m |
| **Classi di colore** | k-means su CIELAB della finestra; ogni classe ripulita (apertura di 3 px) e vettorializzata. Le classi che sembrano verdi, scure o chiare arrivano con un termine suggerito (colonizzazione biologica; efflorescenza o deposito...): le classi le nomini tu, la finestra propone soltanto. | 5 classi; area minima 0,005 m² |
| **Aree di SAM** | I segmenti di SAM 2.1 nella finestra, come aree *da nominare* (`PPG.UNNAMED`). Nominane una, poi **Come questo** dà il suo termine ai segmenti con colore e tessitura simili (media e dispersione in Lab, energia del gradiente, un piccolo istogramma di tessitura) entro la distanza indicata. | accuratezza "normale"; sui paramenti oltre 4 m² l'immagine è letta al massimo a 5 mm/px |

Solo lesioni e mancanze di materiale si danno un termine da sole. Un'area ancora da nominare non si può accettare e
resta fuori da ogni esito (i messaggi dicono quante sono).

<figure markdown="span">
  ![Dare un nome alle classi di colore](../img/plugins/conservation/colour-classes.it.png)
  <figcaption>Le classi di colore della finestra, ognuna con la sua quota e il colore medio: il plugin ne segna una come
  scura e una come verde e metterebbe per primi i termini che suggerisce, ma qui la classe scura è l'ombra dei vuoti e
  quella «verde» il cielo visto sopra il muro. Niente ha un nome in partenza: una classe senza termine resta fuori.</figcaption>
</figure>

### 4. Interventi

Gli stessi strumenti con il vocabolario degli interventi (famiglie della EN 15898). Un intervento è un'area, o una
linea per una lesione sigillata, con tecnica, materiali, data ed *eseguito* / *da eseguire*. **Da restaurare** propone
un intervento sulla geometria dell'area di degrado scelta, con una tecnica abituale per quel termine come
suggerimento. Nella tavola gli interventi hanno retini propri; quelli eseguiti un contorno continuo, quelli da eseguire
tratteggiato.

<figure markdown="span">
  ![La scheda di un intervento proposto da Da restaurare](../img/plugins/conservation/treatment.it.png)
  <figcaption><em>Da restaurare</em> su un'area di perdita di malta: la tecnica suggerita per quel termine, materiali, data,
  eseguito o da eseguire, da chi.</figcaption>
</figure>

### 5. Valutazione (EN 16096)

**Classi CC e UC...** per il paramento della campagna, **Raccomandazione RC...** per l'oggetto intero in quella data
(un record per chunk e data, mostrato in ogni campagna di quella data). Sotto ogni classe il pannello mostra un
*suggerimento del plugin, soglie modificabili*, con la sua regola:

| CC suggerita | Regola (valori predefiniti del plugin) |
|---|---|
| CC 0 | niente di mappato sul paramento |
| CC 1 | degrado fino al 10 % del paramento, nessuna lesione più larga di 1 mm, nessuna mancanza più profonda di 2 cm |
| CC 2 | degrado sul 10-30 % del paramento, o una lesione di 1-5 mm, o una mancanza di 2-5 cm |
| CC 3 | degrado su più del 30 %, o una lesione più larga di 5 mm, o una mancanza più profonda di 5 cm, o un termine della famiglia dei distacchi su più del 5 % del paramento |

La quota è l'unione delle aree di degrado (non i termini generali né una patina senza degrado visibile) sulla
superficie del paramento. **UC** è suggerita come la più alta urgenza data a un elemento. **RC non è mai
suggerita.** Le soglie sono del plugin, non della norma.

<figure markdown="span">
  ![Le classi EN 16096 con il suggerimento del plugin](../img/plugins/conservation/classes.it.png)
  <figcaption>Le classi di condizione e di urgenza del paramento: sopra il suggerimento con la sua regola (una lesione di
  11,1 mm e una mancanza profonda 18 cm danno CC 3; UC è la più alta urgenza degli elementi), le soglie, le classi che
  scegli tu.</figcaption>
</figure>

### 6. Esiti

I file di una campagna stanno in `<dati del chunk>/conservation/<id del prospetto>/<id della campagna>/` se non scegli
un'altra cartella; `<nome>` sono i nomi del prospetto e della campagna.

| Pulsante | File |
|---|---|
| **Tavola...** | `<nome>_tavola.pdf` e `.svg` (A3, scala scelta fra 1:10 ... 1:1000) dell'area degli elementi con mezzo metro intorno, di un'area disegnata sulla vista o di tutta la faccia: ortofoto letta alla risoluzione che la scala chiede, elementi con colori e retini, lesioni con l'apertura (oltre 30 lesioni, le 30 più larghe; le altre con il numero della tabella *Lesioni*), la legenda dei termini presenti con i nomi ICOMOS-ISCS e UNI, il cartiglio (data, rilevatore, metodo, CC, UC, RC, fonti), la barra di scala, la direzione verso cui guarda il paramento quando il piano lo permette |
| **Tabelle...** | `<nome>_tabelle.xlsx` (fogli *Elementi*, *Aree per termine*, *Aree per famiglia*, *Lesioni*, *Interventi*, *Rapporto EN 16096*), `<nome>_tabelle_elementi.csv`, `<nome>_tabelle_aree.csv` |
| **Disegni...** | `<nome>.dxf` (un layer per famiglia, `LESIONI`, `INTERVENTI`, `NOTE`, `BORDO`; retini; un blocco per termine con codice e nomi; `RESTAURO` e `PERSO` quando la campagna ha parti di un [prospetto di restauro](#prospetti-di-restauro)), `<nome>_conservazione.gpkg` (spiegato, metri (u, v), con la colonna `geom_world`), `<nome>_conservazione_mondo.gpkg` (3D nel sistema del rilievo, sul piano del prospetto; lungo un muro tracciato in pianta, seguendo la traccia attorno agli angoli), gli stili QGIS `degrado.qml`, `lesioni.qml`, `interventi.qml`, `note.qml`; con parti perse anche la tabella `perso` e il suo stile |
| **Apri in QGIS** | il progetto QGIS del prospetto del programma con le tabelle del plugin e gli stili della legenda |
| **Salva in PyArchInit** | vedi sotto |
| **IFC 4.3...** | vedi sotto |
| **Prospetto di restauro** | in `restauro/`: tavola A3, DXF, tabella e relazione A4 (vedi [I file](#i-file)) |
| **Apri la cartella** | la cartella della campagna |

L'interfaccia inglese scrive gli stessi file con i nomi inglesi (`_plate`, `_tables`...).

<figure markdown="span">
  ![La tavola della campagna in scala 1:20](../img/plugins/conservation/plate.it.jpg)
  <figcaption>La tavola della campagna qui sopra (A3, scala automatica 1:20), resa dal suo PDF: l'ortofoto del prospetto in
  metri (u, v), gli elementi con i colori e i retini della legenda, le lesioni con la loro apertura, la scala grafica,
  il cartiglio con le classi EN 16096 e la legenda con i nomi ICOMOS-ISCS e UNI 11182 e i codici.</figcaption>
</figure>

### PyArchInit

In PyArchInit non si scrive niente finché non premi **Salva in PyArchInit**:

- la tavola (SVG, PNG come anteprima, PDF) e il DXF sono registrati come **media** di un documento di tipo
  *Prospetto* con il nome del prospetto e della campagna (i media del programma per quel prospetto restano come
  sono), tag `conservazione`, collegati alle schede US a cui sono legati gli elementi;
- in quelle schede US `stato_di_conservazione` prende la parola della CC della campagna: *buono*, *discreto*,
  *mediocre*, *cattivo* per CC 0-3, oppure le parole del thesaurus del database per quel campo, oppure quelle che
  scrivi nella finestra (al massimo 20 caratteri); in `osservazioni` si scrive una riga
  `[conservazione <data>] <termini con le estensioni>`, sostituita e non ripetuta quando la campagna si salva di nuovo;
- le US legate che nel database non hanno una scheda sono elencate, non create.

### IFC 4.3

**IFC 4.3...** scrive un file (`IFC4X3_ADD2`) con le campagne scelte:

- **muri di appoggio**: il muro del plugin *Murature* quando il paramento ne fa parte e quel plugin è installato
  (stessa geometria e stesso GlobalId del file delle murature); altrimenti un `IfcWall` sostitutivo di nome
  "<prospetto> (parete di appoggio)": una lastra dietro un piano, o una fascia a facce del cilindro, dello spessore che
  indichi (0,5 m se non dici altro). Le sezioni sono rifiutate: una sezione è un taglio, non una faccia;
- su un **muro tracciato in pianta** (0.3.0): quando il paramento appartiene a un muro di *Murature*, ogni elemento
  aderisce all'`IfcWall` di Murature del **tratto che ne tiene la maggior parte** (Murature 0.2.0 ne fa uno per
  tratto, con lo stesso GlobalId); un elemento a cavallo di un angolo è detto nel log. Senza Murature il muro di
  appoggio è una fascia sostitutiva lungo la traccia, a facce attorno agli angoli e più sottile dove dietro un angolo
  si ripiegherebbe (detto nel log);
- **elementi**: ciascuno un `IfcSurfaceFeature` (*DEFECT* per degrado, lesioni, parti perse e note; *TREATMENT* per gli
  interventi; `ObjectType` = il codice del termine) attaccato al suo muro con `IfcRelAdheresToElement`. La forma è un
  guscio aperto del poligono portato sulla superficie attraverso il rilievo (una lesione: una striscia larga quanto la
  sua apertura, almeno 5 mm; una nota: un disco di 5 cm), posto rispetto al muro;
- **proprietà**: `Qto_SurfaceFeatureBaseQuantities` (Area o Length), `Pset_Condition` (data, "CC n", "EN 16096",
  termine e note) su ogni elemento e sul muro, `PyArchInit_Conservation` (codici, nomi nelle due lingue,
  famiglia, tipo, intensità, estensione, apertura, profondità, causa, urgenza, campagna, rilevatore, fonte, foto,
  tecnica, materiali, eseguito, US);
- i **GlobalId** sono stabili: la stessa campagna esportata due volte dà gli stessi identificativi, e il plugin
  *Murature* (0.1.2) chiama lo stesso muro con lo stesso GlobalId;
- la georeferenziazione segue l'IFC del programma (`IfcMapConversion` sul pavimento del minimo) quando il chunk ha un
  sistema di riferimento. Nel file non va né ortofoto né texture.

Dalla 0.4.0, con il programma 2.2.0, il file lo scrive il programma (lo stesso progetto, sito e georeferenziazione
dell'IFC del programma, verificato con `ifcopenshell.validate`), ogni campagna è un `IfcGroup` dei suoi elementi
("Campagna <nome> (<data>)"), un muro sostitutivo porta `PyArchInit_StandIn` (perché, chi l'ha scritto) e il set del
plugin si chiama `PyArchInit_Conservation` (era `Pset_PyArchInit_Conservation`: `Pset_` è riservato a buildingSMART;
un abaco costruito sui file vecchi vuole il nome nuovo).

**Nell'IFC del progetto** (*File > Esporta > IFC del progetto (IFC 4.3)*, `ppg ifc-project`, programma 2.2.0): ogni
campagna del chunk su un paramento entra nel file del progetto, dopo i muri del plugin *Murature*. Gli elementi di un
paramento aderiscono al muro già nel file - il muro delle murature con lo stesso GlobalId, altrimenti il muro di un
altro plugin che li contiene dove sono -, e un muro di appoggio si scrive solo se il file non ne ha (la lastra del muro
delle murature ricostruita con il suo GlobalId se quel plugin non l'ha scritta, altrimenti un sostitutivo), così il
file del progetto non ha mai due muri per un paramento. Una lastra sostitutiva è registrata come muro: le porte e le
finestre del plugin *Elementi architettonici* la forano. Con un programma più vecchio della 2.2.0 il file del plugin
resta com'era e nel file del progetto non entra nulla.

I visualizzatori gestiscono male gli elementi di superficie: la maggior parte mostra i gusci come elementi qualsiasi,
qualcuno per niente.

## Confrontare due campagne

**Confronta...** confronta la campagna **A** (quella scelta nel pannello) con una campagna **B** dello stesso
paramento:

- **nello stesso chunk**: un'altra campagna dello stesso prospetto (una seconda visita sulle stesse foto, o una
  verifica);
- **in un altro chunk**: un rilievo successivo. Il suo prospetto deve stare sullo stesso piano, con la stessa
  risoluzione e gli stessi limiti: quando l'altro chunk non lo ha, il plugin lo costruisce con lo strumento dei
  prospetti del programma sullo stesso piano e con le stesse impostazioni (fusione, correzione del colore, angolo,
  filtro dei fantasmi, buchi riempiti), così le due griglie coincidono. Quando un prospetto trovato lì è stato
  dipinto in altro modo, il riepilogo del confronto dice quali impostazioni sono diverse: cambiano anche il colore.
  Lungo un muro tracciato in pianta si rifà sulla stessa traccia con la stessa mappa di `u`.
  Uno sviluppo misurato sul muro (*scala sul muro*) non si rifà uguale: fai il secondo sul cilindro, o confronta
  campagne dello stesso prospetto.

**I due chunk devono essere già nello stesso sistema.** Lo fa il programma con *Flusso di lavoro > Unire più chunk >
Allinea chunk* (marker, camere o punti), non il plugin. Prima del confronto il plugin lo verifica:

- i **marker** del primo chunk che stanno sul paramento, abbinati per nome ai marker del secondo ovunque siano (un
  marker finito fuori dal paramento è un rifiuto, non un marker lasciato fuori): allineati quando la coppia più
  lontana è entro **1 cm**;
- senza marker in comune, lo spostamento fra le due **ortofoto** per correlazione di fase della loro luminosità sulle
  celle dipinte in entrambe: allineati sotto **2 px** della griglia del prospetto.

Altrimenti il confronto è rifiutato con lo spostamento misurato (in px e cm, lungo u e v) e il rimando ad *Allinea
chunk*, e non si scrive niente.

**Un prospetto fatto prima dell'ultimo spostamento del suo chunk è rifiutato**: dopo *Allinea
chunk*, o una nuova georeferenziazione, il suo rilievo è ancora dove il chunk era prima. Attiva quel chunk, usa *Flusso di
lavoro > Ricostruisci i prodotti da rifare*, poi ripeti il confronto: le campagne restano. Due campagne sullo stesso prospetto
non sono mai rifiutate per questo, perché hanno un solo rilievo.

Cosa dà, in `<dati del chunk>/conservation/<id del prospetto>/compare_<campagna A>_<campagna B>/`:

- per termine (sul codice ICOMOS-ISCS, così un disegno UNI e uno ISCS dello stesso fenomeno si incontrano), l'area
  in A, in B, **guadagnata** e **persa**, dalle differenze dei poligoni;
- le **lesioni** di B nuove, più lunghe (di oltre 2 cm e 5 %) o più larghe (di oltre 0,5 mm) di quelle di A entro
  2 cm, e quelle di A non più viste;
- le **aree trattate** di A che in B mostrano degrado, con l'area e i termini;
- `change.tif`: il cambiamento di colore dell'ortofoto in CIELAB (banda 1 il ΔE con segno: negativo dove B è più
  scura; bande 2-4 ΔL, Δa, Δb), tenuto entro 0,5 m dagli elementi delle due campagne, mostrato sul prospetto con una
  palette divergente;
- `relief_change.tif`, quando le due campagne sono due rilievi ciascuno con il suo modello: la superficie di B sulla
  griglia di A meno il rilievo di A, in cm, positivo verso chi guarda, mostrato come secondo strato;
- `confronto.xlsx` (fogli *Confronto per termine*, *Lesioni*, *Interventi*), `confronto.pdf` (le due ortofoto e il
  cambiamento, con un riepilogo) e `confronto.json`.

Un confronto è fatto di file, mai di record: rifallo quando le campagne cambiano.

<figure markdown="span">
  ![La finestra Confronta](../img/plugins/conservation/compare-dialog.it.png)
  ![Il PDF del confronto](../img/plugins/conservation/compare.it.jpg)
  <figcaption>Sopra, la campagna A (la prova del plugin su dieci metri della torre) confrontata con la campagna B (il
  rilievo mostrato in questa pagina) dello stesso prospetto. Sotto, la pagina di <code>confronto.pdf</code>: le due
  ortofoto, il cambiamento di colore e il riepilogo (degrado in più e in meno, lesioni nuove, invariate, più lunghe e
  non più viste). Le due campagne sono disegnate sulle stesse foto, quindi il cambiamento di colore è nullo: con un
  rilievo successivo in un chunk allineato il terzo riquadro mostra dove il paramento è diventato più scuro o più
  chiaro.</figcaption>
</figure>

## Prospetti di restauro

Un prospetto di restauro mostra in un solo disegno che cosa è successo a un muro fra due rilievi e che cosa si pensa ci
fosse. Serve a restauratori, archeologi, architetti e committenti: una tavola da stampare, un DXF per lo studio, le aree
in una tabella e le pagine per una relazione. (Ogni vista del programma va su carta con
[Stampa vista](../gui/print-view.it.md).) Ha quattro stati, ognuno con la sua linea o il suo retino:

| Stato | Come è disegnato | Da dove viene |
|---|---|---|
| **Originale** | le pietre una per una, contorno nero continuo | le pietre disegnate con il plugin *Murature* sul prospetto del rilievo precedente |
| **Restaurato** | contorno verde petrolio con retino verticale | le parti proposte dal plugin e accettate, o una *reintegrazione* disegnata a mano e segnata come eseguita |
| **Perso** | magenta, riempimento leggero con retino obliquo | le parti proposte dal plugin e accettate, o le aree disegnate a mano con il termine *Perdita di materiale dopo la campagna precedente* |
| **Ipotesi** | contorno tratteggiato senza riempimento, sopra tutto il resto, anche oltre la cima del muro | le unità virtuali del progetto, come le [ricostruzioni di *Blender ed EMtools*](blender-em.md#reconstructions) |

Un'ipotesi ha il colore della sua epoca. Un colore troppo vicino a un altro della tavola viene cambiato, e il log lo dice.
L'ortofoto sotto il disegno è quella del rilievo successivo.

**Su una tavola del programma.** Con pyarchinit-photogrammetry 2.5.2 o successivo, su una tavola di [Stampa vista](../gui/print-view.it.md)
le aree, le lesioni e gli interventi hanno nella legenda il nome del loro termine, non il codice, e le parti restaurate e perse stanno fra
gli stati del restauro. La spunta *Mostra originale e ipotesi sul prospetto* del pannello (all'inizio spenta) mostra nella vista anche le
pietre originali e le ipotesi, così la tavola ha i quattro stati. Le pietre sono quelle che *Prospetto di restauro* propone per prime. Con
una mesh grande la prima lettura può richiedere qualche secondo. Con un programma precedente la spunta non c'è.

<figure markdown="span">
  ![Un prospetto di restauro con i quattro stati](../img/plugins/conservation/restoration-plate.it.jpg)
  <figcaption>La tavola di un muro sintetico, fatto per questa pagina. I due corsi in alto sono stati aggiunti e l'area a
  destra è caduta: il plugin li ha proposti entrambi. L'area restaurata a sinistra è a filo della vecchia faccia ed è
  disegnata a mano. I due contorni tratteggiati sono ipotesi, ognuna con il colore della sua epoca.</figcaption>
</figure>

### Che cosa serve

- **Due rilievi del muro in due chunk, già allineati** (vedi [Confrontare due campagne](#confrontare-due-campagne)). Il
  plugin fa la stessa verifica. Quando la verifica non riesce ti dice che cosa ha trovato e decidi tu
  ([più sotto](#allineamento-non-verificato)). Due cose sono sempre rifiutate: i rilievi in sistemi di riferimento diversi, e
  [un prospetto fatto prima dell'ultimo spostamento o allineamento del suo chunk](#confrontare-due-campagne), finché non lo rifai
  con *Flusso di lavoro > Ricostruisci i prodotti da rifare*.
- **Una campagna su ciascuno**, su due prospetti con lo stesso piano, la stessa risoluzione e la stessa profondità. La via
  più semplice è *Stesso prospetto su altri chunk...* (programma 2.0.0, clic destro sul prospetto nell'area di lavoro). Se
  il muro è stato rialzato, fai prima il prospetto sul rilievo successivo: il confronto copre i limiti dei due prospetti
  insieme, e ciò che sta sopra entrambi non si vede.
- **Per l'originale**: il plugin *Murature* e le pietre disegnate sul prospetto del rilievo precedente. Senza, la tavola
  non ha le pietre, e gli altri stati escono come sempre.
- **Per le ipotesi**: unità virtuali in un chunk con lo stesso sistema di riferimento; si disegnano quelle che stanno entro la
  profondità del prospetto. Il plugin *Blender ed EMtools* 0.5.0 aggiunge le loro epoche dall'em.json. Senza, i contorni
  sono blu e non hanno l'epoca. Senza unità virtuali non c'è
  nessuna ipotesi. Blender non deve essere aperto.

### Passo per passo

1. Apri la campagna del rilievo **successivo** e premi **Restauro: proponi**. Scegli la campagna precedente, quella
   successiva e la soglia: di quanto la faccia deve sporgere o rientrare per essere proposta (3 cm se non la cambi).
2. Il plugin mette i due rilievi sulla stessa griglia e li confronta. Ciò che sporge, o c'è dove prima non c'era niente, è
   proposto come restaurato. Ciò che rientra, o non c'è più, è proposto come perso. Restano fuori le parti sotto 0,02 m² e
   le strisce più strette di 2 cm o di tre pixel del prospetto. Se l'allineamento non è stato verificato,
   [chiede prima di andare avanti](#allineamento-non-verificato).
3. Controlla le proposte nella tabella e sul prospetto, poi **Accetta**, **Accetta tutte** o **Scarta**. Scarta quelle dove
   uno dei due rilievi non vedeva il muro, e quelle sul [terreno](#a-che-cosa-stare-attenti).
4. Disegna a mano ciò che manca. Una parte restaurata: **Intervento (area)**, tecnica *reintegrazione*, con *Eseguito*
   spuntato. Una parte persa: il termine *Perdita di materiale dopo la campagna precedente* (cerca «perso»), poi **Area**.
5. Premi **Prospetto di restauro**. Se ci sono proposte non ancora accettate, dice quante resteranno fuori. Se le pietre
   sono disegnate su più prospetti del muro, chiede quali sono quelle originali. Alla fine si apre la cartella.

Puoi premere di nuovo **Restauro: proponi** con un'altra soglia. Le proposte non ancora accettate sono sostituite, e quelle
che avevi scartato tornano. Le parti accettate restano.

<figure markdown="span">
  ![La finestra di Restauro: proponi](../img/plugins/conservation/restoration-dialog.it.png)
  <figcaption>Le due campagne, ognuna con il suo chunk, e la soglia.</figcaption>
</figure>

### Quando l'allineamento non è verificato { #allineamento-non-verificato }

Due rilievi fatti a distanza di anni spesso non hanno marker in comune, e le ortofoto di un muro rifatto possono essere
troppo diverse per confrontarle. Allora la verifica non può dire se i rilievi combaciano. In altri casi trova uno
spostamento oltre i suoi limiti. In entrambi si apre la finestra **Allineamento non verificato**. Dice:

- che cosa ha trovato la verifica;
- quanto distano i due rilievi, nelle celle che entrambi coprono e che distano meno di 25 cm: la **mediana** della differenza
  (positiva verso chi guarda), la sua **dispersione**, e quanta parte del muro in comune sono quelle celle;
- la **soglia** minima per questi scarti: la mediana, senza il segno, più due volte la dispersione. Se la tua è più bassa,
  quella consigliata è già selezionata; puoi prendere invece quella che avevi scelto. Con una soglia più bassa molte proposte
  sono solo lo scarto fra i rilievi.

Premi **Continua senza verifica** o **Annulla**. Se annulli non si scrive niente. Se continui, i rilievi non vengono
spostati, e i file lo dicono:

- la relazione scrive che l'allineamento **non è stato verificato** quando la verifica non ha potuto decidere, e che ha
  **trovato i due rilievi NON allineati**, con la misura, quando ha misurato uno spostamento. In entrambi i casi scrive che il
  confronto è stato accettato dall'operatore;
- la tavola A3, le pagine di disegno della relazione A4, il DXF e la tabella portano l'avviso *Allineamento non verificato:
  confronto accettato dall'operatore*, finché fra le parti accettate ce ne sono di proposte da quel confronto.

**È ragionevole continuare** quando i due chunk sono georiferiti nello stesso sistema di riferimento, e la mediana e la
dispersione sono piccole rispetto ai cambiamenti che cerchi. Devono venire da una faccia che non è cambiata: guarda su quanta
parte del muro sono misurate.

**Non continuare** quando la verifica ha misurato uno spostamento, quando la mediana o la dispersione sono grandi quanto i
cambiamenti, quando nessuna parte delle due facce dista meno di 25 cm, o quando i chunk hanno solo un sistema locale ciascuno.
Allineali prima con *Flusso di lavoro > Unire più chunk > Allinea chunk*, poi attiva il chunk che si è spostato e usa *Flusso
di lavoro > Ricostruisci i prodotti da rifare*: il suo prospetto va rifatto dove il chunk è adesso. Poi premi di nuovo
**Restauro: proponi**.

La mediana è misurata perpendicolarmente alla faccia. Non mostra uno spostamento lungo il muro: confronta sui due prospetti una
pietra o uno spigolo che non è cambiato.

### I file

Stanno nella cartella `restauro` della campagna successiva; `<nome>` sono i nomi del prospetto e della campagna.

| File | Che cosa contiene |
|---|---|
| `<nome>_restauro.pdf` e `.svg` | la tavola A3 a una scala standard: i quattro stati, gli altri elementi della campagna, le quote, la barra di scala, il cartiglio con le campagne confrontate, la legenda |
| `<nome>_restauro.dxf` | il disegno in metri (u, v), con i layer `ORIGINALE_PIETRE`, `RESTAURO`, `PERSO`, `IPOTESI`, `QUOTE` e `BORDO` (il bordo della faccia), e `AVVERTENZE` solo quando c'è l'avviso sull'[allineamento](#allineamento-non-verificato); gli altri elementi sui loro layer, come in **Disegni...** |
| `<nome>_restauro.xlsx` | il foglio *Stati*: per ogni stato le parti, le pietre, l'area e le campagne. Le parti restaurate disegnate a linea sono contate a parte, in *Linee* e *Lunghezza (m)*, e non entrano nell'area. Non ha un totale |
| `<nome>_restauro_relazione.pdf` | pagine A4 per una relazione: il disegno, poi le campagne confrontate, il metodo, le aree per stato e l'elenco delle ipotesi con le loro epoche |

La pagina del metodo riporta i parametri con cui è stato fatto il confronto, come è stato verificato l'allineamento e il suo
scarto massimo, quante parti sono state proposte e accettate e quante disegnate a mano. Se l'allineamento non è stato
verificato, o i rilievi sono risultati non allineati, lo scrive, con l'esito della verifica, la mediana e la dispersione dei
due rilievi e la soglia usata. Anche qui le linee restaurate sono contate a parte, con il numero e la lunghezza.

**Muri lunghi.** Quando il disegno intero sta in una pagina A4 solo a 1:200 o più piccolo, la prima pagina è un quadro
d'insieme e le successive mostrano il muro a tratti, a 1:100 o alla prima scala in cui la sua altezza ci sta. Ogni tratto si
sovrappone al successivo di mezzo metro. Il quadro d'insieme segna dove comincia e finisce ogni tratto e in che pagina è.

<figure markdown="span">
  ![La pagina del metodo della relazione A4](../img/plugins/conservation/restoration-report.it.png)
  <figcaption>La seconda pagina della relazione dello stesso muro: campagne, metodo, aree per stato, ipotesi.</figcaption>
</figure>

### A che cosa stare attenti

- **I rifacimenti a filo della vecchia faccia e i giunti ristilati non si trovano**: il rilievo non cambia. Disegnali a
  mano, come reintegrazione eseguita o come perdita.
- **Un vuoto in uno dei due rilievi può sembrare una perdita o un restauro**: un albero, un cumulo di terra, la fine della
  striscia fotografata. Il plugin non può saperlo. Guarda le foto e scarta.
- **Anche il terreno scavato o accumulato al piede del muro è proposto**, come perso o come restaurato. Il plugin confronta
  superfici: non distingue il muro dal terreno. Accetta solo le parti sul muro. Quando una proposta unisce muro e terreno,
  scartala e disegna a mano la parte sul muro.
- **Le macerie appoggiate alla faccia precedente la nascondono**: ciò che stava dietro non è nel rilievo precedente, e una
  volta tolte le macerie il loro posto può essere proposto come perso. Le pietre delle macerie non sono del muro: non
  disegnarle come originali.
- **Giunti ristilati larghi**: quando i giunti cambiati coprono circa metà del muro, le pietre piccole fra loro possono
  essere inglobate, e tutta l'area proposta come una parte sola. Ridisegnala a mano.
- **Le reintegrazioni ancora da eseguire restano fuori**, e un messaggio dice quante sono. Gli altri interventi da eseguire
  restano, tratteggiati, come sulla tavola normale.
- **Le proposte non accettate restano fuori** da tutti i file.
- **Un'ipotesi è il contorno del suo solido visto di fronte**: un muro che incontra la faccia ad angolo retto è disegnato
  come il suo spessore.
- **L'area di un'ipotesi è ipotetica**: non è misurata sul muro e non entra in nessun totale.
- **Un tuo prospetto fatto prima di ricostruire il modello** si legge con il vecchio rilievo. Rifallo prima del confronto.

## Riga di comando

```
ppg plugin conservation list PROGETTO
ppg plugin conservation campaign PROGETTO [--elevation NOME] --new [--date 2026-05-14] [--name ...] [--surveyor ...]
ppg plugin conservation map PROGETTO --term ISCS.CRUST.BLACK_CRUST --wkt "POLYGON ((...))" [--intensity high]
ppg plugin conservation map PROGETTO --term ISCS.CRACK --gpkg lesioni.gpkg --table linee [--width-mm 3]
ppg plugin conservation detect cracks|loss|colours|sam PROGETTO [--bounds u0,v0,u1,v1] [--accept] [--name 2=ISCS.ALGA]
ppg plugin conservation plate|export PROGETTO [--campaign NOME] [--scale 20] [--folder CARTELLA]
ppg plugin conservation pyarchinit PROGETTO [--sito ...] [--words buono,discreto,mediocre,cattivo]
ppg plugin conservation ifc PROGETTO --out paramento.ifc [--campaign A --campaign B] [--thickness 0.5]
ppg plugin conservation compare PROGETTO --campaign A --with B [--chunk-b "Rilievo 2027"] [--folder CARTELLA]
ppg plugin conservation legend PROGETTO [--set ISCS.ALGA=#2ca02c:xx] [--qml CARTELLA]
```

Opzioni comuni: `--chunk ETICHETTA`, `--elevation ID|NOME`, `--campaign ID|NOME`. Geometrie in metri (u, v) del
prospetto, da WKT (testo o file) o da una tabella di un GeoPackage.

## Limiti

- I **rilevatori** propongono, non riconoscono il degrado. Le lesioni lungo i giunti di malta sono scartate solo dove
  le pietre sono disegnate; classi di colore e segmenti di SAM non sono termini finché non li nomini.
- L'**apertura** di una lesione è misurata sull'ortofoto e sul rilievo alla loro risoluzione: un capello più sottile
  di un pixel non ha un'apertura affidabile.
- La **profondità** di una mancanza è misurata rispetto a una superficie del muro intorno (scala 1 m): una mancanza
  più grande di quella scala non si distingue dalla forma del muro e resta «da verificare».
- Il **GeoPackage nel mondo** mette gli elementi sul piano del prospetto (lungo la traccia, per un muro tracciato in
  pianta), come i disegni del programma; l'**IFC** li
  porta sulla superficie attraverso il rilievo, sul piano dove il rilievo non ha valore (lo dice il log).
- Le **classi EN 16096** sono tue; le soglie del suggerimento sono valori predefiniti del plugin, non della norma.
- **Confronto**: il plugin verifica l'allineamento, non allinea. Due campagne disegnate da due persone differiscono
  anche per come sono state disegnate: leggi aree guadagnate e perse con le tavole affiancate.
- **Prospetti di restauro**: vedi [A che cosa stare attenti](#a-che-cosa-stare-attenti).
- Non fatto nella 0.1.0: analisi strutturale e monitoraggio delle lesioni, riconoscimento dei materiali, volumi di
  perdita in 3D, mappe di umidità e termiche, datazione dei danni, costi.
