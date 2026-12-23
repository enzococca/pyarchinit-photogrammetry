# Conservation

The *Conservation* plugin maps **the state of a wall face** on the program's elevations, as a restorer does on a
rectified photograph:

**Video** - *Decay mapping on elevations* (0:57)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/pl-conservation.jpg" src="https://ppg-video.pyarchinit.com/pl-conservation.mp4" width="100%"></video>

- **decay** as areas, each with its term from a shared glossary;
- **cracks** as lines, with their opening;
- **interventions**: the parts to treat and the parts already treated;
- **notes** at a point.

The map becomes a plate at scale with the legend, tables of areas and lengths, a DXF, GeoPackages for GIS, a QGIS
project, records in PyArchInit and surface features in an IFC 4.3 model. A second campaign on the same face, months or
years later, is compared with the first. From two surveys of a wall the plugin also makes [restoration
elevations](#restoration-elevations): what is original, restored, lost and hypothetical on one drawing.

The plugin never judges for you. Terms come from the standards' glossaries and are chosen by you; the condition and
urgency classes of EN 16096 are yours, the plugin only shows a *suggestion* with the rule that gives it; what the
detectors find is a *proposal* until you accept it.

This page describes version 0.6.1 of the plugin, which **requires pyarchinit-photogrammetry 1.7.8**; elevations along a wall traced on the plan need 2.0.0. The README and the code are in the [plugin
repository](https://github.com/enzococca/pyarchinit-photogrammetry-plugins/tree/main/plugins/conservation).

## In short

1. Make an **elevation** of the face with the program (*Elevation* button or `ppg elevation`): on a plane for a wall,
   on a cylinder for a round tower or an apse, along a wall traced on the plan for a wall that turns corners.
2. In the pane *Conservazione* / *Conservation* (on the right), choose the elevation and press **New campaign...**:
   date, surveyor, method, weather, notes.
3. **Map**: choose a term in the list (grouped by family, search in Italian, English or French), then **Area**,
   **Line** or **Point** and draw on the elevation. A form asks intensity, opening, cause, urgency and notes.
4. **Proposals...**: cracks, losses of material, colour classes and SAM segments proposed from the image and the
   relief. **Accept**, **Accept all** (those with a term: it says how many are left to name) or **Discard** them.
5. **Interventions**: **Treatment (area)** / **Treatment (line)**, or **To treat** on a decay area chosen in the
   table.
6. **Classes CC and UC...** (EN 16096) for the face, **Recommendation RC...** for the object on that date.
7. **Plate...**, **Tables...**, **Drawings...**, **Open in QGIS**, **Save in PyArchInit**, **IFC 4.3...**.
8. **Compare...** two campaigns of the same face.
9. **Restoration: propose** and **Restoration elevation**: the parts restored and lost between two surveys, with the
   original stones and the hypotheses, as a plate, a DXF, a table and a report.

<figure markdown="span">
  ![The window with a campaign on the elevation of a tower and the Conservation pane](../img/plugins/conservation/window.jpg)
  <figcaption>A campaign on five metres of the developed elevation of a round tower (Khutm), in the program's 2D view:
  a missing part where the facing collapsed (violet, vertical hatch), displaced stones (pink, dots), loss of mortar
  (brown, cross hatch) with a note, alveolization (violet outlines) and the cracks found by the detector (red), one of
  them with a filling to do (cyan, dashed). On the right the <em>Conservation</em> pane with the term chooser and the
  campaign's table.</figcaption>
</figure>

## What each step needs

| Step | Needs |
|---|---|
| Campaign and mapping | an elevation of the program (plane, cylinder, wall traced on the plan or section) with its orthophoto; a traced wall needs the program 2.0.0 |
| Proposals from the relief (cracks, losses) | the elevation's relief (`relief.tif`, written with every elevation): they work where it has values and say how much of the window they covered |
| Proposals from the image (colours, SAM) | the orthophoto only; SAM 2.1 installed by the program (*Strumenti > Disegno > Segment Anything (SAM)*) |
| Photos of a feature | a chunk with aligned cameras |
| Units linked to features | US or USM drawn on the same elevation with the program's *Disegna US* |
| QGIS | QGIS installed |
| PyArchInit | the program connected to PyArchInit (menu *PyArchInit*) and the project's site chosen |
| IFC 4.3 | a plane, cylinder or traced-wall elevation (sections are refused); ifcopenshell, present in the app |
| Comparison | two campaigns of the same face; for a later survey, a second chunk **already aligned** with the first (*Allinea chunk*) |
| Restoration elevation | a campaign on each of two surveys, in two aligned chunks; for the original stones the *Masonry* plugin, for the hypotheses virtual units ([what you need](#what-you-need)) |

## The standards and what each one gives

- **ICOMOS-ISCS 2008**, *Illustrated glossary on stone deterioration patterns*: the six groups (general terms; crack
  and deformation; detachment; features induced by material loss; discoloration and deposit; biological
  colonization), 39 main terms and their sub-types. Its terms are the plugin's **codes** (`ISCS.CRACK`,
  `ISCS.CRACK.HAIR_CRACK`, `ISCS.ALVEOLIZATION`, `ISCS.CRUST.BLACK_CRUST`...). [The glossary on the ICOMOS
  site](https://www.icomos.org/public/publications/monuments_and_sites/15/pdf/Monuments_and_Sites_15_ISCS_Glossary_Stone.pdf).
- **UNI 11182:2006**, *Materiali lapidei naturali ed artificiali - Descrizione della forma di alterazione*: the 27
  Italian terms (alterazione cromatica, alveolizzazione, crosta, distacco, efflorescenza, erosione, fessurazione,
  lacuna, mancanza, patina biologica...). Each is mapped onto the ICOMOS-ISCS term or terms it corresponds to. No
  official mapping exists: **the mapping is the plugin's**, kept as data. A feature keeps both codes; the Italian
  interface shows the UNI term first, the English one the ICOMOS-ISCS term; the plate prints both.
- **Local terms** (`LOCAL.*`): masonry and structural symptoms that neither glossary has (out of plumb, bulging, loss
  of mortar, displaced stones, open joint). They are flagged as not from a standard in every export. A project can add
  its own.
- **EN 15898:2019**, *Main general terms and definitions*: the words of the records (condition, damage, decay,
  conservation, restoration, intervention, treatment...) and the families of the interventions (preventive, remedial:
  cleaning, consolidation, desalination, biocide, filling, grouting, repointing, protection, reintegration,
  replacement, removal of earlier materials; restoration).
- **EN 16096:2012**, *Condition survey and report of built cultural heritage*: per component (here, the face) a
  **condition class CC 0-3** and an **urgency class UC 0-3**; for the whole object a **recommendation class RC 0-3**,
  once per survey date. The class wordings are those quoted from the standard in the literature (its text is not
  freely available): check them against your copy of the standard.
- **IFC 4.3 (ISO 16739-1:2024)**: `IfcSurfaceFeature` (DEFECT, TREATMENT) attached to the wall with
  `IfcRelAdheresToElement`.

The classes of EN 16096, as the plugin shows them. **These wordings come from a secondary source**, a thesis that
quotes the standard, because the standard's text is not freely available: check them against your copy of the
standard before you print them in a report.

| Class | Condition (CC) | Urgency (UC) | Recommendation (RC) |
|---|---|---|---|
| 0 | No symptoms | Long term | No measures |
| 1 | Minor symptoms | Intermediate term | Maintenance / preventive conservation |
| 2 | Moderately strong symptoms | Short term | Moderate repair and/or further investigation |
| 3 | Major symptoms | Urgent and immediate | Major interventions based on diagnosis |

The names of the terms are the glossaries' own. The one-line definitions are the plugin's paraphrases, with the page
or section of their source: read the glossaries for the real text.

### The legend

**No standard prescribes colours or hatches** (the hatches of the old NorMaL 1/88 have not survived in a usable
form): the legend below is the plugin's default. You can change a term's colour and hatch for the project (0.1.0:
on the command line, `legend --set`), and the legend is also written as QGIS styles. The table is generated from the
plugin's vocabulary (`scripts/legend_table.py`).

<!-- legend:start -->
**Glossary terms (ICOMOS-ISCS and UNI 11182)**

| Code | ICOMOS-ISCS name | UNI 11182 name | Colour | Hatch (matplotlib / DXF) |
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

**Local terms (masonry, not in a standard)**

| Code | English name | Italian name | Colour | Hatch (matplotlib / DXF) |
|---|---|---|---|---|
| `LOCAL.OUT_OF_PLUMB` | Out of plumb | fuori piombo | <span style="color:#8c564b">&#9632;</span> `#8c564b` | `//` / `ANSI31` |
| `LOCAL.BULGING` | Bulging | spanciamento | <span style="color:#a0522d">&#9632;</span> `#a0522d` | `\\` / `ANSI32` |
| `LOCAL.LOSS_OF_MORTAR` | Loss of mortar | perdita di malta | <span style="color:#6b3e26">&#9632;</span> `#6b3e26` | `xx` / `ANSI37` |
| `LOCAL.DISPLACED_STONES` | Displaced stones | pietre smosse | <span style="color:#c49c94">&#9632;</span> `#c49c94` | `..` / `DOTS` |
| `LOCAL.OPEN_JOINT` | Open joint | giunto aperto | <span style="color:#7f4f24">&#9632;</span> `#7f4f24` | `++` / `CROSS` |

**Interventions (families of EN 15898)**

| Code | English name | Italian name | Colour | Hatch (matplotlib / DXF) |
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

**Restoration elevations (the plugin's terms)**

| Code | English name | Italian name | Colour | Hatch (matplotlib / DXF) |
|---|---|---|---|---|
| `LOSS.MATERIAL` | Material lost since the earlier campaign | Perdita di materiale dopo la campagna precedente | <span style="color:#ff00ff">&#9632;</span> `#ff00ff` | `\\\\` / `ANSI37` |
<!-- legend:end -->

## The pane, step by step

### 1. Elevation and campaign

The pane lists the chunk's elevations with their campaigns. A campaign is one survey of one face on a date: the
chunk's date is proposed. **Show** shows the elevation with the campaign's features drawn in the layers *Degrado*,
*Lesioni*, *Interventi*, *Note* and *Perso* (and *Proposte*, dashed). When the face belongs to a wall of the *Masonry* plugin,
it is named after the wall.

An elevation along a **wall traced on the plan** (plugin 0.3.0, program 2.0.0) is a face like any other: campaigns,
features, plates and tables work in its (u, v), and a feature across a corner is measured on the face. The 3D
GeoPackage follows the trace round the corners, and the IFC adheres the features to the *Masonry* wall of each stretch
(see [IFC 4.3](#ifc-43)).

<figure markdown="span">
  ![The Conservation pane](../img/plugins/conservation/pane.png){ width="420" }
  <figcaption>The pane: elevation and campaign, the term chooser, the mapping buttons, the table of the features, the
  interventions, the EN 16096 assessment, the outputs, the overlay of a comparison and the campaign's summary with the
  plugin's suggestion.</figcaption>
</figure>

### 2. Mapping

Choose the term in the list: grouped by family, with a search in the three languages, the favourites and the last ten
used.

<figure markdown="span">
  ![The term chooser grouped by family](../img/plugins/conservation/terms.png){ width="420" }
  ![The search finds the ICOMOS-ISCS and the UNI 11182 term](../img/plugins/conservation/terms-search.png){ width="420" }
  <figcaption>Left, the terms grouped by the families of ICOMOS-ISCS, then UNI 11182 and the local terms; right, a
  search for "alveol" finds the ICOMOS-ISCS term with its sub-type and the UNI 11182 term.</figcaption>
</figure>

Then:

- **Area**: a polygon (decay, or a lost part);
- **Line**: a crack or an open joint;
- **Point**: a note.

The feature takes the term, its extent (m² or m) and the campaign. The form asks intensity (low, medium, high), the
opening of a crack (mm), the depth of a loss (mm), cause, urgency and notes. **Photos** opens the photo that sees the
feature best, centred on it: the photos are those whose cameras see the feature's centre on the surface.

<figure markdown="span">
  ![The form of a feature with its list of terms open](../img/plugins/conservation/feature-form.png)
  <figcaption>The form of a missing part: the term (its list open on the right, here the ICOMOS-ISCS terms of the
  features induced by material loss), intensity, depth, cause, urgency, notes, the photos kept and the photos that see
  the feature, each with its distance and angle.</figcaption>
</figure>

The table lists the campaign's features (term, kind, extent, intensity, status, photos, notes), with sorting and a
filter by family. **Edit...** changes the term and the attributes; to change a geometry, draw it again. *Seleziona*
and Canc in the program's view delete.

A feature is linked to the US or USM drawn on the face that cover at least **a tenth of its area**.

### 3. Proposals (the detectors)

**Proposals...** runs a detector on the whole face, on the area chosen in the table or on a window drawn on the view,
in the background. Beyond 30 million pixels cracks and losses run by tiles (overlapping by 20 cm, then merged); the
colour classes ask for a smaller window. Nothing enters the campaign without **Accept**: the proposals are drawn
dashed, and an accepted feature keeps `proposed:<detector>` as its source, so the tables say what was automatic. Each
detector writes its parameters in the feature's notes.

<figure markdown="span">
  ![The Proposals dialog with the parameters of the detectors](../img/plugins/conservation/proposals-dialog.png)
  <figcaption>The <em>Proposals</em> dialog: what to propose, the window, the parameters of cracks and losses, of the
  colour classes and of SAM.</figcaption>
</figure>

<figure markdown="span">
  ![Proposals on the elevation, dashed, most of them still to be named](../img/plugins/conservation/proposals.jpg)
  <figcaption>The proposals on the same five metres, dashed and pale: the cracks (red) came with their term; the SAM
  segments and the losses without a term carry a "?" and are still to be named. In the campaign shown above the
  cracks were accepted and the rest discarded; the alveoli come from an earlier run of the detector on a larger window,
  and the larger areas were drawn by hand.</figcaption>
</figure>

| Detector | What it does | Parameters (default) |
|---|---|---|
| **Cracks** | Valleys of the relief at several scales (Hessian, Frangi-like) joined with the dark thin lines of the orthophoto (black-hat on L), thinned and followed into polylines. The opening is the median along the crack of the dark width and, where the relief has values, of the width at half depth. A line lying for more than 60 % of its length on a joint between two stones drawn on the face (within 1 cm) is dropped. A line wider than the largest opening is a mortar joint, not a crack: dropped and counted. With no stones drawn the pane says so before running and offers to draw them or to change the largest opening (measure a joint of this wall). The limit applies with the stones drawn too: a real structural crack wider than it is dropped and counted unless you raise the limit. | scales 2, 5, 10, 20 mm; least length 10 cm; largest opening 12 mm; least valley 0.5 mm; least contrast 12 L |
| **Losses of material** | Depressions of the relief against the wall around them, as polygons with their median depth. On a window whose shorter side is at least 2 m the reference is a second-order surface (batter, broad bulge) and then a local surface (scale 1 m), made again without the depressions found, so that a hole does not pull its own reference; on a smaller window the window's robust plane. *Missing part* above 0.05 m², *alveolization* for parts under 0.02 m² when the window holds at least five; the others to be named. A depression over 0.25 m² or over 20 % of the window stays to be named with the note "da verificare: può essere la forma del muro" (to check: it may be the shape of the wall). | least depth 2 cm; least area 0.0025 m² in the pane, 0.01 m² on the command line; reference scale 1 m |
| **Colour classes** | k-means on CIELAB of the window; each class cleaned (opening of 3 px) and vectorised. Classes that look green, dark or bright come with a suggested term (biological colonization; efflorescence or deposit...): you name the classes, the dialog only proposes. | 5 classes; least area 0.005 m² |
| **SAM areas** | The segments of SAM 2.1 in the window, as areas *to be named* (`PPG.UNNAMED`). Name one, then **Like this** gives its term to the segments whose colour and texture resemble it (Lab mean and spread, gradient energy, a small texture histogram) within the distance shown. | thoroughness "normale"; on faces over 4 m² the image is read at 5 mm/px at most |

Only cracks and losses of material claim a term by themselves. An area still to be named cannot be accepted, and it is
left out of every output (the messages say how many).

<figure markdown="span">
  ![Naming the colour classes](../img/plugins/conservation/colour-classes.png)
  <figcaption>The colour classes of the window, each with its share and mean colour: the plugin marks one as dark and
  one as green and would put its suggested terms first, but here the dark class is the shadow of the voids and the
  "green" one the sky seen above the wall. Nothing is named by default: a class without a term is left out.</figcaption>
</figure>

### 4. Interventions

The same tools with the interventions' vocabulary (families of EN 15898). A treatment is an area, or a line for a
crack sealed, with technique, materials, date and *done* / *to do*. **To treat** proposes a treatment on the
geometry of the decay area chosen, with a usual technique for that term as a suggestion. On the plate treatments have
their own hatches; those done have a solid outline, those to do a dashed one.

<figure markdown="span">
  ![The form of a treatment proposed by To treat](../img/plugins/conservation/treatment.png)
  <figcaption><em>To treat</em> on an area of loss of mortar: the technique suggested for that term, materials, date,
  done or to do, by whom.</figcaption>
</figure>

### 5. Assessment (EN 16096)

**Classes CC and UC...** for the face of the campaign, **Recommendation RC...** for the whole object on that date (one
record per chunk and date, shown in every campaign of that date). Under each class the pane shows a *suggestion of
the plugin, thresholds can be changed*, with its rule:

| Suggested CC | Rule (plugin's defaults) |
|---|---|
| CC 0 | nothing mapped on the face |
| CC 1 | decay on up to 10 % of the face, no crack wider than 1 mm, no loss deeper than 2 cm |
| CC 2 | decay on 10-30 % of the face, or a crack of 1-5 mm, or a loss of 2-5 cm |
| CC 3 | decay on more than 30 %, or a crack wider than 5 mm, or a loss deeper than 5 cm, or a term of the detachment family on more than 5 % of the face |

The share is the union of the deterioration areas (not the general terms, nor a patina without visible deterioration)
over the face's surface. **UC** is suggested as the highest urgency you gave to a feature. **RC is never
suggested.** The thresholds are the plugin's, not the standard's.

<figure markdown="span">
  ![The EN 16096 classes with the plugin's suggestion](../img/plugins/conservation/classes.png)
  <figcaption>The condition and urgency classes of the face: the suggestion and its rule above (a crack of 11.1 mm and
  a loss 18 cm deep give CC 3; UC is the highest urgency of the features), the thresholds, the classes you choose.
  </figcaption>
</figure>

### 6. Outputs

Files of a campaign are in `<chunk data>/conservation/<elevation id>/<campaign id>/` unless you choose another
folder; `<stem>` is the elevation's and the campaign's names.

| Button | Files |
|---|---|
| **Plate...** | `<stem>_tavola.pdf` and `.svg` (A3, scale chosen among 1:10 ... 1:1000) of the features' area with half a metre around, of an area drawn on the view or of the whole face: orthophoto read at the resolution the scale needs, features with colours and hatches, cracks with their opening (beyond 30 cracks, the 30 widest; the others with their number of the *Cracks* table), the legend of the terms present with the ICOMOS-ISCS and UNI names, the title block (date, surveyor, method, CC, UC, RC, sources), scale bar, the direction the face looks to when the frame allows |
| **Tables...** | `<stem>_tabelle.xlsx` (sheets *Elementi*, *Aree per termine*, *Aree per famiglia*, *Lesioni*, *Interventi*, *Rapporto EN 16096*), `<stem>_tabelle_elementi.csv`, `<stem>_tabelle_aree.csv` |
| **Drawings...** | `<stem>.dxf` (a layer per family, `LESIONI`, `INTERVENTI`, `NOTE`, `BORDO`; hatches; a block per term with its code and names; `RESTAURO` and `PERSO` when the campaign has parts of a [restoration elevation](#restoration-elevations)), `<stem>_conservazione.gpkg` (unfolded, (u, v) metres, with the `geom_world` column), `<stem>_conservazione_mondo.gpkg` (3D in the survey's CRS, on the plane of the elevation; along a wall traced on the plan, following the trace round the corners), the QGIS styles `degrado.qml`, `lesioni.qml`, `interventi.qml`, `note.qml`; with lost parts also the table `perso` and its style |
| **Open in QGIS** | the elevation's QGIS project of the program with the plugin's tables styled with the legend |
| **Save in PyArchInit** | see below |
| **IFC 4.3...** | see below |
| **Restoration elevation** | in `restauro/`: A3 plate, DXF, table and A4 report (see [The files](#the-files)) |
| **Open the folder** | the campaign's folder |

The English interface writes the same files with English names (`_plate`, `_tables`...).

<figure markdown="span">
  ![The plate of the campaign at 1:20](../img/plugins/conservation/plate.jpg)
  <figcaption>The plate of the campaign above (A3, automatic scale 1:20), drawn here from its PDF: the orthophoto of
  the elevation in (u, v) metres, the features with the legend's colours and hatches, the cracks with their opening,
  the scale bar, the title block with the EN 16096 classes and the legend with the ICOMOS-ISCS and UNI 11182 names and
  the codes.</figcaption>
</figure>

### PyArchInit

Nothing is written to PyArchInit until you press **Save in PyArchInit**:

- the plate (SVG, PNG as its preview, PDF) and the DXF are registered as **media** of a document of type
  *Prospetto* named after the elevation and the campaign (the program's own media of the elevation are left alone),
  tag `conservazione`, linked to the US forms the features are linked to;
- on those US forms, `stato_di_conservazione` takes the word of the campaign's CC: *buono*, *discreto*,
  *mediocre*, *cattivo* for CC 0-3, or the words of the database's thesaurus for that field, or those you type in the
  dialog (20 characters at most); a line `[conservazione <date>] <terms with their extents>` is written in
  `osservazioni` and replaced, not repeated, when the campaign is saved again;
- linked units without a form in the database are listed, not created.

### IFC 4.3

**IFC 4.3...** writes one file (`IFC4X3_ADD2`) with the chosen campaigns:

- **hosts**: the *Masonry* plugin's wall when the face belongs to one and that plugin is installed (same geometry and
  same GlobalId as the masonry file); otherwise a stand-in `IfcWall` named "<elevation> (parete di appoggio)": a
  slab behind a plane, or a faceted band of the cylinder, of the thickness you give (0.5 m by default). Sections are
  refused: a section is a cut, not a face;
- on a **wall traced on the plan** (0.3.0): when the face belongs to a *Masonry* wall, each feature adheres to
  Masonry's `IfcWall` of the **stretch that holds most of it** (Masonry 0.2.0 makes one per stretch, with the same
  GlobalId); a feature across a corner is said in the log. Without Masonry the host is a stand-in band along the
  trace, faceted round the corners and thinner where it would fold behind one (said in the log);
- **features**: each one an `IfcSurfaceFeature` (*DEFECT* for decay, cracks, lost parts and notes; *TREATMENT* for
  interventions; `ObjectType` = the term's code) attached to its host with `IfcRelAdheresToElement`. Its shape is an
  open shell of the polygon lifted on the surface through the relief (a crack: a band as wide as its opening, 5 mm at
  least; a note: a 5 cm disc), placed relative to the host;
- **properties**: `Qto_SurfaceFeatureBaseQuantities` (Area or Length), `Pset_Condition` (date, "CC n", "EN 16096",
  term and notes) on every feature and on the host, `PyArchInit_Conservation` (codes, names in both languages,
  family, kind, intensity, extent, opening, depth, cause, urgency, campaign, surveyor, source, photos, technique,
  materials, done, US);
- **GlobalIds** are stable: the same campaign exported twice gives the same identifiers, and the *Masonry* plugin
  (0.1.2) names the same wall with the same GlobalId;
- the georeferencing follows the program's IFC (`IfcMapConversion` on the floor of the minimum) when the chunk has a
  CRS. No orthophoto or texture goes into the file.

From 0.4.0, with the program 2.2.0, the file is written by the program's IFC writer (the same project, site and
georeference as the program's IFC, checked with `ifcopenshell.validate`), each campaign is an `IfcGroup` of its
features ("Campagna <name> (<date>)"), a stand-in wall carries `PyArchInit_StandIn` (why, by whom) and the plugin's set
is named `PyArchInit_Conservation` (it was `Pset_PyArchInit_Conservation`: `Pset_` is reserved by buildingSMART; a
schedule built on older files needs the new name).

**In the IFC of the project** (*File > Esporta > IFC del progetto (IFC 4.3)*, `ppg ifc-project`, program 2.2.0):
every campaign of the chunk on a face goes into the project's file, after the walls of the *Masonry* plugin. The
features of a face adhere to the wall already in the file - the masonry wall with the same GlobalId, else the wall of
another plugin that holds them where they are -, and a host is written only when the file holds none (the masonry
wall's slab rebuilt with its GlobalId when that plugin did not write it, else a stand-in), so the project file never
holds two walls for one face. A stand-in slab is registered as a wall: the *Architectural elements* plugin's doors and
windows void it. With a program older than 2.2.0 the plugin's own file stays as it was and nothing goes into the
project's.

Viewers support surface features poorly: most show the shells as ordinary elements, some not at all.

## Comparing two campaigns

**Compare...** compares campaign **A** (the one chosen in the pane) with a campaign **B** of the same face:

- **in the same chunk**: another campaign of the same elevation (a second visit on the same photos, or a check);
- **in another chunk**: a later survey. Its elevation must lie on the same frame, with the same resolution and bounds:
  when the other chunk has none, the plugin builds it with the program's elevation tool on the same plane, painted
  with the same settings (blending, colour correction, angle, ghosting filter, filled holes), so the two grids
  coincide. When an elevation found there was painted otherwise, the comparison's summary says which settings
  differ: they change the colour too. Along a wall traced on the plan it is built on the same trace with the same map
  of `u`. A development measured on the wall (*scala sul muro*) cannot be rebuilt the
  same way: make the second one on the cylinder, or compare campaigns of the same elevation.

**The two chunks must already be in the same system.** The program does that with *Workflow > Combine several chunks >
Align chunks* (markers, cameras or points), not the plugin. Before comparing, the plugin checks it:

- the **markers** of the first chunk that lie on the face, matched by label with the second chunk's markers wherever
  they are (a marker moved off the face is a refusal, not a marker left out): aligned when the farthest pair is
  within **1 cm**;
- without markers in common, the shift between the two **orthophotos** by phase correlation of their lightness on the
  cells both painted: aligned under **2 px** of the elevation's grid.

Otherwise the comparison is refused with the shift measured (in px and cm, along u and v) and the pointer to *Align
chunks*, and nothing is written.

**An elevation made before its chunk was last moved is refused**: after *Align chunks*, or a new
georeference, its relief is still where the survey was. Activate that chunk, use *Workflow > Rebuild the stale products*,
then compare again: the campaigns stay. Two campaigns on the same elevation are never refused for this, because they share
one relief.

What it gives, in `<chunk data>/conservation/<elevation id>/compare_<campaign A>_<campaign B>/`:

- per term (on the ICOMOS-ISCS code, so a UNI and an ISCS drawing of one phenomenon meet), the area in A, in B,
  **gained** and **lost**, from the differences of the polygons;
- the **cracks** of B that are new, longer (by more than 2 cm and 5 %) or wider (by more than 0.5 mm) than those of
  A within 2 cm, and those of A not seen again;
- the **treated areas** of A that show decay in B, with the area and the terms;
- `change.tif`: the colour change of the orthophoto in CIELAB (band 1 the signed ΔE: negative where B is darker;
  bands 2-4 ΔL, Δa, Δb), kept within 0.5 m of the features of both campaigns, shown over the elevation with a
  diverging palette;
- `relief_change.tif`, when the two campaigns are two surveys with a model each: the surface of B on A's grid minus
  A's relief, in cm, positive towards the viewer, shown as a second overlay;
- `confronto.xlsx` (sheets *Confronto per termine*, *Lesioni*, *Interventi*), `confronto.pdf` (the two orthophotos
  and the change, with a summary) and `confronto.json`.

A comparison is files, never records: run it again whenever the campaigns change.

<figure markdown="span">
  ![The Compare dialog](../img/plugins/conservation/compare-dialog.png)
  ![The comparison PDF](../img/plugins/conservation/compare.jpg)
  <figcaption>Above, campaign A (the plugin's trial on ten metres of the tower) compared with campaign B (the survey
  shown on this page) of the same elevation. Below, the page of <code>confronto.pdf</code>: the two orthophotos, the
  colour change and the summary (decay gained and lost, cracks new, unchanged, longer and no longer seen). The two
  campaigns are drawn on the same photos, so the colour change is zero: with a later survey in an aligned chunk the
  third panel shows where the face became darker or lighter.</figcaption>
</figure>

## Restoration elevations

A restoration elevation shows on one drawing what happened to a wall between two surveys and what is thought to have
stood there. It is for restorers, archaeologists, architects and clients: a plate to print, a DXF for the studio, the
areas in a table and the pages for a report. (Any view of the program goes on paper with
[Print view](../gui/print-view.md).) It has four states, each with its own line or hatch:

| State | How it is drawn | Where it comes from |
|---|---|---|
| **Original** | the stones one by one, black solid outline | the stones drawn with the *Masonry* plugin on the elevation of the earlier survey |
| **Restored** | teal outline with vertical hatch | parts proposed by the plugin and accepted, or a *Reintegration* drawn by hand and marked done |
| **Lost** | magenta, light fill with slanting hatch | parts proposed by the plugin and accepted, or areas drawn by hand with the term *Material lost since the earlier campaign* |
| **Hypothesis** | dashed outline without fill, over everything, also above the top of the wall | the virtual units of the project, such as the [reconstructions of *Blender and EMtools*](blender-em.md#reconstructions) |

A hypothesis has the colour of its epoch. A colour too close to another one on the plate is changed, and the log says so.
The orthophoto under the drawing is the one of the later survey.

**On a plate of the program.** With pyarchinit-photogrammetry 2.5.2 or later, on a plate of [Print view](../gui/print-view.md) the
areas, the cracks and the treatments have the name of their term in the legend, not its code, and the restored and lost parts are
among the states of the restoration. The tick *Show original and hypotheses on the elevation* in the pane (off at first) also shows in
the view the original stones and the hypotheses, so that the plate has the four states. The stones are those that *Restoration
elevation* proposes first. With a large mesh the first reading can take some seconds. With an older program the tick is not there.

<figure markdown="span">
  ![A restoration elevation with the four states](../img/plugins/conservation/restoration-plate.jpg)
  <figcaption>The plate of a synthetic wall, made for this page. The two courses on top were added and the area on the right
  fell: the plugin proposed both. The restored area on the left is flush with the old face and was drawn by hand. The two
  dashed outlines are hypotheses, each with the colour of its epoch.</figcaption>
</figure>

### What you need

- **Two surveys of the wall in two chunks, already aligned** (see [Comparing two campaigns](#comparing-two-campaigns)).
  The plugin makes the same check. When the check does not pass, it tells you what it found and you decide
  ([below](#alignment-not-verified)). Two things are always refused: surveys in two different reference systems, and
  [an elevation made before its chunk was last moved or aligned](#comparing-two-campaigns), until you make it again with
  *Workflow > Rebuild the stale products*.
- **A campaign on each**, on two elevations with the same plane, resolution and depth. The easy way is *Same elevation on
  other chunks...* (program 2.0.0, right click on the elevation in the workspace). If the wall was raised, make the
  elevation on the later survey first: the comparison covers the limits of the two elevations together, and what is above
  both is not seen.
- **For the original**: the *Masonry* plugin and the stones drawn on the elevation of the earlier survey. Without them
  the plate has no stones, and the other states come out as usual.
- **For the hypotheses**: virtual units in a chunk with the same reference system; those within the depth of the elevation are
  drawn. The plugin *Blender and EMtools* 0.5.0 adds their epochs from the em.json. Without it the outlines are blue and have no epoch. Without virtual units there is
  no hypothesis. Blender does not need to be open.

### Step by step

1. Open the campaign of the **later** survey and press **Restoration: propose**. Choose the earlier and the later campaign
   and the threshold: how far the face must stand out or lie back to be proposed (3 cm by default).
2. The plugin puts the two reliefs on one grid and compares them. What stands out, or is there where nothing was, is
   proposed as restored. What lies further back, or is no longer there, is proposed as lost. Parts under 0.02 m² are left
   out, and so are strips narrower than 2 cm or three pixels of the elevation. If the alignment could not be verified, it
   [asks before going on](#alignment-not-verified).
3. Check the proposals in the table and on the elevation, then **Accept**, **Accept all** or **Discard**. Discard those
   where one of the two surveys did not see the wall, and those on the [ground](#what-to-watch-for).
4. Draw by hand what is missing. A restored part: **Treatment (area)**, technique *Reintegration*, with *Done* ticked.
   A lost part: the term *Material lost since the earlier campaign* (search "lost"), then **Area**.
5. Press **Restoration elevation**. If some proposals are not accepted yet, it says how many will be left out. If the
   stones are drawn on several elevations of the wall, it asks which are the original ones. At the end the folder opens.

You can run **Restoration: propose** again with another threshold. The proposals not yet accepted are replaced, and those
you discarded come back. The accepted parts stay.

<figure markdown="span">
  ![The dialog of Restoration: propose](../img/plugins/conservation/restoration-dialog.png)
  <figcaption>The two campaigns, each with its chunk, and the threshold.</figcaption>
</figure>

### When the alignment is not verified { #alignment-not-verified }

Two surveys made years apart often have no marker in common, and the orthophotos of a rebuilt wall may be too different to
compare. Then the check cannot say whether the surveys match. In other cases it finds a shift over its limits. In both, the
window **Alignment not verified** opens. It says:

- what the check found;
- how far apart the two reliefs are, over the cells that both surveys cover and that are less than 25 cm apart: the
  **median** of the difference (positive towards the viewer), its **spread**, and how much of the common wall those cells are;
- the least **threshold** for these gaps: the median, whatever its sign, plus twice the spread. If yours is lower, the
  advised one is already selected; you can pick the one you chose instead. With a lower threshold many proposals are only
  the gap between the surveys.

Press **Continue without verification** or **Cancel**. Nothing is written if you cancel. If you continue, the surveys are not
moved, and the files say it:

- the report says that the alignment was **not verified** when the check could not decide, and that the two surveys were
  **found NOT aligned**, with the figure, when it measured a shift. In both cases it says that the operator accepted the
  comparison;
- the A3 plate, the drawing pages of the A4 report, the DXF and the table carry the warning *Alignment not verified:
  comparison accepted by the operator*, as long as parts proposed by that comparison are among the accepted ones.

**It is reasonable to go on** when the two chunks are georeferenced in the same reference system, and the median and the
spread are small compared with the changes you are looking for. They must come from a face that did not change: look at the
share of the wall they were measured on.

**Do not go on** when the check measured a shift, when the median or the spread is as large as the changes, when no part of the
two faces is less than 25 cm apart, or when the chunks have only a local system each. Align them first with *Workflow >
Combine several chunks > Align chunks*, then activate the chunk that moved and use *Workflow > Rebuild the stale products*:
its elevation must be made again where the chunk is now. Then run **Restoration: propose** again.

The median is measured across the face. It does not show a shift along the wall: compare a stone or a corner that did not
change on the two elevations.

### The files

They are in the folder `restauro` of the later campaign; `<stem>` is the elevation's and the campaign's names.

| File | What it holds |
|---|---|
| `<stem>_restoration.pdf` and `.svg` | the A3 plate at a standard scale: the four states, the other features of the campaign, heights, scale bar, title block with the campaigns compared, legend |
| `<stem>_restoration.dxf` | the drawing in (u, v) metres, with the layers `ORIGINALE_PIETRE`, `RESTAURO`, `PERSO`, `IPOTESI`, `QUOTE` (the heights) and `BORDO` (the edge of the face), and `AVVERTENZE` only when there is the warning on the [alignment](#alignment-not-verified); the other features on their layers, as in **Drawings...** |
| `<stem>_restoration.xlsx` | the sheet *States*: for each state the parts, the stones, the area and the campaigns. Restored parts drawn as lines are counted apart, in *Lines* and *Length (m)*, and are not in the area. It has no total |
| `<stem>_restoration_report.pdf` | A4 pages for a report: the drawing, then the campaigns compared, the method, the areas by state and the list of the hypotheses with their epochs |

The method page states the settings the comparison was made with, how the alignment was checked and its largest gap, how
many parts were proposed and accepted and how many were drawn by hand. If the alignment was not verified, or the surveys
were found not aligned, it says so, with what the check found, the median and the spread of the two reliefs and the threshold
used. Restored lines are counted apart here too, with their number and length.

**Long walls.** When the whole drawing fits an A4 page only at 1:200 or smaller, the first page is an overview and the
next ones show the wall in strips, at 1:100 or the next scale at which its height fits. Each strip overlaps the next by
half a metre. The overview marks where each strip begins and ends and on which page it is.

<figure markdown="span">
  ![The method page of the A4 report](../img/plugins/conservation/restoration-report.png)
  <figcaption>The second page of the report of the same wall: campaigns, method, areas by state, hypotheses.</figcaption>
</figure>

### What to watch for

- **Repairs flush with the old face and repointed joints are not found**: the relief does not change. Draw them by hand,
  as a reintegration marked done or as a loss.
- **A hole in either survey can look like a loss or a restoration**: a tree, a heap of earth, the end of the photographed
  strip. The plugin cannot tell. Look at the photos and discard.
- **Ground dug away or heaped up at the foot of the wall is proposed too**, as lost or as restored. The plugin compares
  surfaces: it does not know the wall from the ground. Accept only the parts on the wall. When one proposal joins wall and
  ground, discard it and draw the part on the wall by hand.
- **Rubble lying against the earlier face hides it**: what was behind is not in the earlier survey, and once the rubble is
  cleared its place can be proposed as lost. The stones of the rubble are not the wall's: do not draw them as original.
- **Wide repointed joints**: when the joints that changed cover about half of the wall, the small stones between them can
  be taken in and the whole area proposed as one part. Draw it again by hand.
- **Reintegrations still to be done are left out**, and a message says how many. The other treatments still to do stay,
  dashed, as on the ordinary plate.
- **Proposals not accepted are left out** of every file.
- **A hypothesis is the outline of its solid seen from the front**: a wall that meets the face at a right angle is drawn as
  its thickness.
- **The area of a hypothesis is hypothetical**: it was not measured on the wall and is in no total.
- **An elevation of yours made before its model was rebuilt** is read with the old relief. Make it again before comparing.

## Command line

```
ppg plugin conservation list PROJECT
ppg plugin conservation campaign PROJECT [--elevation NAME] --new [--date 2026-05-14] [--name ...] [--surveyor ...]
ppg plugin conservation map PROJECT --term ISCS.CRUST.BLACK_CRUST --wkt "POLYGON ((...))" [--intensity high]
ppg plugin conservation map PROJECT --term ISCS.CRACK --gpkg cracks.gpkg --table lines [--width-mm 3]
ppg plugin conservation detect cracks|loss|colours|sam PROJECT [--bounds u0,v0,u1,v1] [--accept] [--name 2=ISCS.ALGA]
ppg plugin conservation plate|export PROJECT [--campaign NAME] [--scale 20] [--folder FOLDER]
ppg plugin conservation pyarchinit PROJECT [--sito ...] [--words buono,discreto,mediocre,cattivo]
ppg plugin conservation ifc PROJECT --out face.ifc [--campaign A --campaign B] [--thickness 0.5]
ppg plugin conservation compare PROJECT --campaign A --with B [--chunk-b "Survey 2027"] [--folder FOLDER]
ppg plugin conservation legend PROJECT [--set ISCS.ALGA=#2ca02c:xx] [--qml FOLDER]
```

Common options: `--chunk LABEL`, `--elevation ID|NAME`, `--campaign ID|NAME`. Geometry in (u, v) metres of the
elevation, from WKT (text or a file) or a GeoPackage table.

## Limits

- The **detectors** propose; they do not recognise decay. Cracks along mortar joints are dropped only where the
  stones are drawn; colour classes and SAM segments are not terms until you name them.
- The **opening** of a crack is measured on the orthophoto and the relief at their resolution: a hair crack thinner
  than a pixel has no reliable opening.
- **Depth** of a loss is measured against a surface of the wall around it (scale 1 m): a loss larger than that
  scale cannot be told from the shape of the wall and stays "to check".
- The **world GeoPackage** places the features on the elevation's plane (along the trace, for a wall traced on the
  plan), as the program's drawings; the **IFC**
  lifts them on the surface through the relief, on the plane where the relief has no value (said in the log).
- The **EN 16096 classes** are yours; the suggestion's thresholds are the plugin's defaults, not the standard's.
- **Comparison**: the plugin checks the alignment, it does not align. Two campaigns drawn by two people differ also by
  how they drew: read gained and lost areas with the plates side by side.
- **Restoration elevations**: see [What to watch for](#what-to-watch-for).
- Not done in 0.1.0: structural analysis and crack monitoring, material identification, volumes of loss in 3D,
  moisture and thermal mapping, dating of damages, costs.
