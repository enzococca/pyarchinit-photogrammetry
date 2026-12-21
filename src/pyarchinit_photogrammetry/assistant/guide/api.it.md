# API Python

```python
import pyarchinit_photogrammetry as ppg
```

## Documento e chunk

| Chiamata | Descrizione |
| --- | --- |
| `ppg.Document(path=None)`, `Document.open(path)`, `doc.save(path=None)` | file di progetto `.ppg` + cartella `.ppg.files/` |
| `doc.add_chunk(label)`, `doc.chunks`, `doc.chunk` | i chunk; `doc.chunk` è quello attivo (assegnalo per cambiarlo) |
| `ppg.app.document` | il progetto condiviso da script, CLI (`ppg run`) e interfaccia |

## Flusso di lavoro del chunk

Una riga per metodo di `Chunk`, nell'ordine del flusso di lavoro; i parametri che contano di più. Le
spiegazioni più lunghe seguono la tabella.

| Metodo | Che cosa fa |
| --- | --- |
| `add_photos(paths, recursive=False, raw=None, prefer="jpeg")` | file o cartelle; sensori raggruppati per corpo, obiettivo e risoluzione; il GPS dell'EXIF diventa il riferimento della camera; i file raw delle fotocamere sono sviluppati dentro il progetto (*File raw delle fotocamere*, sotto) |
| `develop_raw_photos(raw=None, cameras=None, force=False)` | i file raw delle foto sviluppati di nuovo: copie mancanti, raw cambiati, altre impostazioni; restituisce `{"developed", "missing"}` |
| `detect_markers(target_type="aruco_4x4_50", min_photos=None)` | marker `target <codice>` con le loro proiezioni; dizionari ArUco/AprilTag o i cerchi codificati `circular_12bit`, `circular_14bit`, `circular_16bit`, `circular_20bit` numerati come in Metashape (da 1); `min_photos` (2 per i target circolari, 1 altrimenti): un numero visto in meno foto non diventa un nuovo marker |
| `match_photos(quality, keypoint_limit, tiepoint_limit, generic=None, reference=None, apply_masks="keypoints", guided_matching=False, exclude_stationary=False, reset=True, gpu=None, matcher="sift", engine=None)` | punti chiave e corrispondenze, con le scelte di *Allinea foto* di Metashape (*Coppie*, sotto); SIFT o punti appresi (*Punti appresi*, sotto); il motore classico o quello nativo (*Il matching nativo*, sotto) |
| `align_cameras(mapper="auto", use_gps=None, adaptive_fitting=False, reset=True, tiepoint_limit=None, ba_global_ratio=None, ba_global_refinements=None, gps_height_by_flight=None, engine=None)` | le foto collocate, dal mapper globale, da quello incrementale o da quello gerarchico (*Mapper*, sotto) o dal mapper globale del motore nativo (*L'allineamento nativo*, sotto), tenute al GPS delle foto; la trasformazione viene azzerata e la georeferenziazione rifatta quando ci sono riferimenti (`gps_height_by_flight`: come in `update_transform`) |
| `optimize_cameras(fit_principal_point=False, use_markers=True, marker_weight=4, gnss="auto", engine="auto", hold_undetermined=True, keep_controls=False)` | compensazione di pose, calibrazione e punti di legame, sui punti di controllo e sulle barre di scala quando ce ne sono, altrimenti tenuta dalle posizioni GNSS accurate delle foto (*Ottimizzazione delle camere*, sotto); `engine="auto"` (il predefinito, come per gli altri passi) è per ora la formulazione di COLMAP (`engine.sfm.OPTIMIZE_AUTO_ENGINE`), `"ppg"` la nostra; ogni gruppo di intrinseci di una camera viene rifinito solo dove il blocco lo determina (`hold_undetermined`); restituisce l'errore di riproiezione (px) |
| `import_reference(csv, crs, columns="nxyz")` | riferimenti di marker e camere da un file di testo: `n` etichetta, `x y z`, `a` accuratezza, `-` salta |
| `export_reference(csv)` | i riferimenti in un file di testo |
| `add_marker(...)`, `add_marker_projection(...)` | marker a mano (come vengono collocati: *Barre di scala*) |
| `add_scalebar(marker_a, marker_b, distance)` | una barra di scala tra due marker (*Barre di scala*) |
| `triangulate_markers()` | i marker collocati dalle loro proiezioni (due foto o più), o sulla superficie da una sola |
| `update_transform(use_cameras=None, gps_height_by_flight=None)` | la similarità sui riferimenti (pesata, 7 parametri); restituisce l'RMSE di controllo e di verifica, l'errore di ogni marker e di ogni barra e l'errore del GPS per volo (*Quota GPS per volo*, sotto) |
| `build_depth_maps(quality, filter_mode, backend)` | mappe di profondità; backend `auto`, `cpu`, `patchmatch`, `colmap`, `openmvs` |
| `build_point_cloud()` | la nuvola densa dalle mappe di profondità |
| `build_model(source, surface, face_count, voxel_size, vertex_colors, classes, fill_holes)` | la mesh da `point_cloud`, `tie_points` o `depth_maps` (*Mesh dalle mappe di profondità* e *Campo di altezze*, sotto) |
| `build_texture(texture_size, page_size=8192)` | la texture del modello, a pagine sopra `page_size` (*Pagine della texture*, sotto) |
| `build_dem(resolution, source)` | il DEM, un GeoTIFF nel CRS del chunk; per difetto una cella per punto. Un modello grande (`source="model"`, da 2 milioni di facce) viene campionato a blocchi; una griglia che occuperebbe più di metà della memoria (circa 150 byte per cella durante la pulizia) prende una risoluzione più grossolana (`meta["dem"]["memory_limited"]` tiene quella dei punti; l'interfaccia lo dice in una finestra di messaggio dopo il passo), una `resolution` richiesta che non ci sta viene rifiutata con un MemoryError. Pochi punti lontani dagli altri (punti spuri a chilometri) non decidono l'estensione: senza una regione sul chunk, quando il riquadro di tutti i punti è più del doppio di quello dei loro percentili 0,5-99,5 con un margine del 10 %, il DEM copre quest'ultimo allargato su ogni lato finché i punti continuano senza un vuoto (un quarto della dimensione del grosso dei punti; la pianta delle camere allineate sempre tenuta, senza una camera oltre un vuoto), così un contorno rado ma continuo resta, i punti lasciati fuori detti nel log e tenuti in `meta["dem"]["extent_clipped"]` (`box`, `points_left_out`); una regione impostata sul chunk decide da sé |
| `build_orthomosaic(resolution, surface, blending, colour_correction, ghosting, fill_holes)` | l'ortofoto sul DEM o sul modello (*Ortofoto senza cuciture e correzione del colore*) |
| `calibrate_colours()` | esposizione e vignettatura delle foto (*Ortofoto senza cuciture e correzione del colore*) |
| `export_point_cloud(path)`, `export_model(path)`, `export_dem(path)`, `export_orthomosaic(path)` | i prodotti in coordinate mondo (formati e opzioni: *Esportazioni per il web*, *Confidenza, pulizia e ritaglio*) |
| `export_cameras(fmt="csv")` | le camere, `csv`, `xlsx` o `colmap` |
| `generate_report(path, language="en")` | il rapporto HTML del chunk (*Rapporti e tabelle*, sotto) |
| `generate_pdf_report(path, language=None, title=, description=)` | il rapporto PDF da stampare del chunk (*Rapporti e tabelle*) |
| `export_tables(path, language=None)` | tutte le tabelle del chunk in un file Excel (*Rapporti e tabelle*) |

Ogni metodo di elaborazione accetta `progress=callback(fraction, message)`.

### Quota GPS per volo

Un drone senza RTK che vola con più batterie può avere un errore di quota diverso in ogni volo: un drone DJI
riparte con la quota relativa a ogni batteria, così un volo intero sta metri sopra o sotto gli altri mentre le sue
posizioni in pianta tornano. L'allineamento colloca le foto per quello che vedono; la georeferenziazione sul GPS
delle foto trova poi voli che non concordano in quota, e l'errore delle camere cresce di metri.

Le foto sono divise in voli secondo l'ora di scatto (`markers.flights.flight_groups`): in ordine di tempo, un
nuovo volo dopo una pausa di oltre 90 s tra due foto, qualunque sia la camera; le foto senza ora sono un gruppo a
sé (numero 0, "senza ora"). Non è la divisione della tabella di qualità GNSS e del bias per volo della nostra
compensazione (`gnss="bias"`), che aprono una nuova sessione GNSS dopo 20 minuti, per sensore: con cambi di
batteria a pochi minuti di distanza il pannello Riferimenti mostra tre voli dove la tabella GNSS ne mostra uno.

Dopo ogni georeferenziazione sulle posizioni delle foto `update_transform` restituisce, e tiene in
`chunk.meta["gps_flights"]`, l'errore per volo: `flights` con `flight`, `photos`, `start`, `mean` (dX, dY, dZ,
stimata meno riferimento), `sd`, `rmse` e `offset`. Con due voli o più gli offset sono sempre stimati sul modello
congiunto qui sotto, anche con l'opzione spenta (la sua trasformazione viene allora scartata e il fit è quello
semplice, identico bit per bit), e `suggest` elenca i voli il cui offset si scosta dal livello della maggior parte
dei voli (la mediana degli offset, un voto per volo, non il volo di riferimento: il volo più grande può essere quello
spostato) di più sia di 3 volte la dispersione delle quote dentro un volo sia di 1 m; un errore di questa diagnosi
non fa mai fallire la georeferenziazione. Lo dicono il report, il pannello Riferimenti e il log, suggerendo l'opzione. La nota
non viene mai dai residui del fit semplice, che inclina il blocco per assorbire un volo fatto su una sua striscia.

`gps_height_by_flight=True` (anche `ppg align --gps-height-by-flight` e `ppg reference --gps-height-by-flight`;
tenuto in `chunk.meta["gps_height_by_flight"]` quando il fit riesce, `False` lo spegne) applica gli offset:

* solo GPS: un offset verticale per volo risolto insieme alla similarità (Gauss-Newton su scala, rotazione,
  traslazione e offset insieme, `markers.flights.joint_fit`). Il volo più grande fa da riferimento (offset 0): le
  quote sono quelle del volo principale, con il suo errore GPS (le quote assolute richiedono comunque punti di
  controllo); le foto senza ora non vengono mai spostate. `method` dice `cameras+flights`.
* 1-2 punti di controllo con il GPS: nessun volo di riferimento, ogni volo libero, le quote le danno i punti di
  controllo (`markers+cameras+flights`).
* 3 o più punti di controllo: collocano il chunk come prima; l'offset di ogni volo è solo misurato sulle camere
  (`meta["gps_flights"]["measured"]`), riportato e usato per gli errori delle camere.

Gli offset devono essere determinati: un gruppo di foto con la stessa quota (un volo, quello di riferimento, le
foto mai spostate) deve coprire un'area in pianta, e il numero di condizione della matrice normale congiunta
scalata a diagonale unitaria deve restare sotto 1000 (voli su tutto il sito danno circa 10, una striscia per
batteria circa 90; una linea per batteria con le linee parallele è un'inclinazione attorno alle linee identica agli
offset). Altrimenti resta il fit semplice, `method` resta `cameras` e `meta["gps_flights"]["by_flight_failed"]`
dice perché ("not determined: ..."); il report, il pannello e il log dicono "offset non determinati". Un volo
solo: nessun offset.

L'offset è di quanto le quote GPS di un volo stanno sopra il punto in cui il fit mette le sue foto; gli errori delle
camere (`markers.gcp.camera_reference_errors`, con `"offset"`, anche una colonna del pannello Riferimenti e della
tabella delle camere della cartella Excel) sono misurati sul riferimento meno l'offset. Il record porta la
trasformazione su cui è stato calcolato: una trasformazione cambiata altrove (legami, allineamento dei chunk,
orientamento a mano) lo fa cadere, e i suoi offset non si applicano più; un'ottimizzazione la cui
georeferenziazione segue il suo sistema interno (le camere non si sono mosse nel sistema di riferimento) lo
aggiorna, e una georeferenziazione che fallisce lo lascia com'era. Gli offset arrivano solo alla
georeferenziazione: con `use_gps` l'allineamento incrementale resta tenuto, con una perdita robusta, alle quote GPS
grezze (un volo spostato di 13 m può piegarlo un po'), e le posizioni GNSS che tengono un'ottimizzazione sono solo
quelle accurate (RTK, PPK).

```python
report = chunk.update_transform(gps_height_by_flight=True)
for f in report["gps_flights"]["flights"]:
    print(f["flight"], f["photos"], f["mean"][2], f["offset"])
```

### File raw delle fotocamere

Le foto possono essere i file raw della fotocamera: DNG (anche Apple ProRAW e Adobe DNG), CR2 e CR3,
NEF, ARW, RAF, ORF, RW2, PEF, SRW, 3FR, IIQ e gli altri che LibRaw legge. Serve il modulo opzionale
`rawpy` (`pip install "pyarchinit-photogrammetry[raw]"`, già compreso in `[all]` e nell'applicazione
desktop); senza, un raw è rifiutato con un messaggio e la *Diagnostica* lo dice.

Un raw non è un'immagine che le librerie dell'elaborazione sanno leggere (ne aprirebbero la piccola
anteprima), quindi `add_photos` lo **sviluppa** una volta sola in un'immagine normale nella cartella
del progetto (`<progetto>.ppg.files/chunk_N/raw/`) e la camera punta a quella copia: allineamento,
mappe di profondità, texture, ortofoto, miniature e vista della foto funzionano come con ogni foto. Il
file raw è soltanto letto e resta dov'è; `camera.meta["raw"]` ne conserva percorso, dimensione, data e
le impostazioni dello sviluppo, e l'EXIF del raw (corpo, obiettivo, focale, ora, GPS, stato RTK) è
quello della camera ed è scritto nella copia.

I fotogrammi di una fotocamera sono sviluppati allo stesso modo, come vuole la fotogrammetria: bilanciamento del bianco
della fotocamera, nessuna luminosità automatica, sRGB, 8 bit, la risoluzione piena del sensore e i
pixel come il sensore li ha letti (un fotogramma scattato in verticale non viene girato, così tutti
condividono un sensore; l'orientamento resta in `camera.meta["orientation"]`). `raw` lo cambia:

| Chiave | Predefinito | Che cosa fa |
| --- | --- | --- |
| `format` | `"jpg"` | la copia: `"jpg"` o `"tif"` (8 bit, senza perdita, molto più grande) |
| `quality` | `95` | qualità del JPEG |
| `exposure` | `1.0` | esposizione in EV, uguale per tutti i fotogrammi: uno sviluppo lineare è circa uno stop più scuro del JPEG della fotocamera; `0` lascia i valori del sensore |
| `tone` | `"auto"` | il contrasto della copia (sotto): `"camera"`, `"local"`, `"linear"`, `"file"` o `"auto"` |
| `detail` | `"auto"` | dettaglio messo in risalto come fa un telefono nel suo JPEG (una banda tra sfocature di 0,6 e 3 px aggiunta questo numero di volte, da 0 a 4); `"auto"`: 2,3 con il tono `"file"`, 0 con gli altri |
| `half_size` | `False` | metà risoluzione, prove veloci (un mosaico: un pixel per cella 2x2, senza demosaicizzazione; un DNG lineare come ProRAW: sviluppato intero, poi media di ogni cella 2x2) |

Uno sviluppo lineare è molto più piatto del JPEG che scrive una fotocamera, e l'allineamento trova i
punti chiave dal loro contrasto: su raw di quattro fotocamere le copie lineari hanno dato da un terzo
a un sesto dei punti chiave dei JPEG della fotocamera. Da qui il **tono**, uguale per tutti i
fotogrammi di una fotocamera, che cambia i valori e non sposta nessun pixel:

- `"camera"`: una curva di contrasto fissa, come quella di un JPEG della fotocamera;
- `"local"`: la curva e il contrasto uniformato sul fotogramma (CLAHE sulla luminosità, i colori
  come sono). Serve per i raw dei telefoni che non sono un mosaico del sensore (DNG lineare, Apple
  ProRAW): il telefono li completa con una mappa di tono locale conservata nel file, che LibRaw non
  applica. Un gruppo di fotogrammi ProRAW che si allinea dai suoi JPEG non si è allineato con la sola
  curva e si allinea con `"local"`. Sui raw delle altre fotocamere è troppo (texture dure);
- `"file"`: l'aspetto che il DNG porta con sé. Apple ProRAW conserva l'aspetto del telefono in tag -
  BaselineExposure, una mappa di tono locale (ProfileGainTableMap: un guadagno per ogni punto del
  fotogramma e ogni luminosità) e una ProfileToneCurve - che LibRaw non applica; vengono applicati come
  dice la specifica DNG, ed `exposure` sposta dalla luminosità del telefono (il predefinito `1.0` è
  quella del telefono). Su fotogrammi ProRAW veri i toni sono quelli del JPEG del telefono entro tre
  livelli di grigio. Il telefono inoltre rende più nitido il suo JPEG (`detail`): 30 fotogrammi di un
  vaso hanno dato, dai JPEG della fotocamera, 30 allineati, circa 4.100 punti di legame e 26.000-28.000
  punti densi a media qualità; dai raw con `"local"` 28 allineati, 3.200 punti di legame e
  16.000-19.000 punti densi; con `"file"` e il suo dettaglio 30 allineati, circa 4.150 punti di legame e
  21.000-25.000 punti densi. Un raw senza questi tag è sviluppato come con `"auto"`;
- `"linear"`: né l'una né l'altro: i valori dello sviluppo, per misure sui colori;
- `"auto"`: `"file"` per un raw che non è un mosaico e porta il suo aspetto, `"local"` per uno che non è
  un mosaico e non lo porta, `"camera"` per gli altri.

```python
chunk.add_photos(["raw/"], raw={"format": "tif", "exposure": 0.5})
chunk.develop_raw_photos({"tone": "local"})   # pochi punti di legame su fotogrammi piatti: più contrasto locale
chunk.develop_raw_photos({"exposure": 0.0})   # tutte le copie di nuovo, più scure
chunk.develop_raw_photos()                    # solo ciò che manca o è cambiato
```

Una fotocamera impostata su raw + JPEG scrive due file per scatto: sono **una** foto. `prefer="jpeg"`
(il predefinito) prende il JPEG, `prefer="raw"` il raw, e uno scatto già nel chunk non viene aggiunto
di nuovo. Le copie si fanno una volta: aggiungere di nuovo gli stessi raw, o aprire il progetto
altrove, non sviluppa nulla; una copia perduta è rifatta da `develop_raw_photos` (o da *ricollega
foto* quando i raw sono stati spostati). Dalla riga di comando: `ppg add-photos progetto.ppg raw/
--prefer-raw --raw-format tif --raw-exposure 0.5 --raw-tone camera` (`--raw-half-size` per copie a
metà dimensione, `--raw-detail` per il dettaglio) e `ppg develop-raw progetto.ppg --raw-tone local` (senza opzioni: solo ciò che manca
o è cambiato).

### Coppie

Le scelte sono quelle di *Allinea foto* di Metashape. `quality` è la precisione: `ultra`, `high`,
`medium`, `low` o `lowest`, le foto a piena dimensione o ridotte a 1/2, 1/4, 1/8, 1/16 del lato.
`generic` è la preselezione generica: le coppie che si sovrappongono vengono trovate prima sulle foto
ridotte a 1024 pixel e le 20 coppie più forti di ogni foto vengono abbinate per intero (`None`: da 40
foto in su; sotto, tutte le coppie costano poco). `reference` è la preselezione di riferimento:
`source` (ogni foto con le `neighbours` più vicine per posizione di riferimento, il GPS del drone),
`estimated` (per le posizioni stimate da un allineamento precedente; le foto non ancora allineate con
tutte le altre), `sequential` (le foto scattate prima e dopo, nell'ordine dei tempi di scatto: un
video, un giro intorno a un oggetto). Con entrambe le preselezioni accese si abbinano le coppie di
entrambe; con nessuna, tutte le coppie. La vecchia parola `pair_selection` (`auto`, `exhaustive`,
`generic`, `sequential`, `reference`) vale quando `generic` e `reference` non vengono dati.

`apply_masks` applica le maschere delle foto ai `keypoints` (nelle parti mascherate non si cercano
punti), ai `tiepoints` (un punto mascherato in una foto viene tolto ovunque dopo l'allineamento:
bastano poche foto mascherate) o a `none`. `guided_matching` cerca di nuovo le corrispondenze con la
geometria di ogni coppia (più punti di legame, più lento); `exclude_stationary` toglie le
corrispondenze che non si muovono tra due foto (lo sfondo fermo di un turntable). `reset=False`
tiene le corrispondenze e l'allineamento che ci sono e abbina solo le foto aggiunte dopo;
`align_cameras(reset=False)` poi le colloca nel blocco, una foto dopo l'altra (quando non si può
tenere niente, si rifà tutto). Su un chunk allineato con il GPS delle sue foto i priori di posa già nel
database vengono aggiornati sul posto (gli stessi assi), le foto aggiunte ricevono i loro. `meta["sfm"]` registra cosa è stato fatto: `pair_selection`
(`exhaustive`, `generic`, `generic+source`, ...), `pairs`, `apply_masks`, `masked_tie_points`, `added`,
`matcher`.

### Il matching nativo

`match_photos(engine="native")` (oppure `PPG_ENGINE=native`; `engine` è `auto`, `classic` o `native`, e
`auto`, il predefinito, è il motore nativo per questo passo da quando ha superato il suo collaudo, come per
l'allineamento - il classico per le depth map) fa il passo con il motore nativo del nucleo
(`engine.native_match`, `ppg_core` API 15): il suo SIFT (che segue quello di VLFeat, come fa COLMAP) sulle GPU e sulla CPU insieme, la preselezione generica sulle
immagini piccole e un abbinamento delle coppie in due fasi - prima i punti delle scale più grandi, poi
lungo le linee epipolari del modello che danno; forza bruta dove la prima fase è incerta, e una coppia
che la preselezione non ha scelto viene scartata quando ha troppo poco. Il risultato viene scritto nel
`database.db` di COLMAP come lo scrive il passo classico, così `align_cameras` vi fa girare il mapper
dell'uno o dell'altro motore. Gli argomenti sono quelli del passo classico; `guided_matching` viene ignorato (il matching
nativo segue sempre le linee epipolari). `PPG_RANSAC_SEED` (il seme della verifica geometrica di COLMAP e dei suoi mapper,
`ppg bench run --seed`) vale solo per il matching e l'allineamento classici: i passi nativi non lo leggono. Un allineamento classico con il seme dà
ogni volta lo stesso risultato solo con un thread dei mapper di COLMAP: `PPG_MAPPER_THREADS=1` (se non c'è: tutti i core).

Quando il motore nativo non può fare il passo - il nucleo assente, spento (`PPG_NATIVE=0`) o più vecchio
dell'API 15, un `matcher` appreso, rig di foto a 360 gradi, nodi di elaborazione, un modello di camera
che non conosce - o fallisce a metà, gira il passo classico con gli stessi argomenti, una riga nel log
dice perché e `meta["engine"]["match_photos"]` tiene `requested`, `used` e il motivo del `fallback`. Con
`auto` una richiesta che il motore nativo non accetta (l'elenco qui sopra, non un errore) è la scelta del
programma per il passo classico: nessun motivo tenuto, e nessuna riga nel log salvo una riga INFO quando
il nucleo è assente, spento o troppo vecchio (`switch.decline`). Un
annullamento e un disco pieno invece fermano il passo: un disco pieno è un `OSError` di ENOSPC
qualunque strato lo dica (il sistema, sqlite, pycolmap; `native_match.disk_full`), e il progetto resta
com'era. Lo stesso vale per una richiesta che il passo rifiuta - un `apply_masks`, una preselezione o un
numero di vicini che non accetta, una preselezione per riferimento che non trova coppie, un chunk senza
foto abilitate o fuori da un progetto: chi chiama riceve l'errore che dà il passo classico, qualunque
motore giri, prima che sia rilevato alcun punto.

`meta["sfm"]` ha le chiavi del record classico più `engine` (`native`), `features` (`gpu`, `cpu` o
`gpu+cpu`: chi ha trovato i punti), `routes` (le coppie per strada: `guided`, `brute_force`,
`dropped`), `preselection_size` e le impostazioni lette dall'ambiente (`native_dct`, `native_guided`,
`native_guided_ratio`, `native_guided_band`, `native_guided_check`, sotto; un record di benchmark le
conserva); `gpu` e le chiavi
di `gpu_shares` nominano gli adattatori come il record classico, `gpu_shares`, `gpu_pairs` e `cpu_pairs` contano le coppie di cui ciascuno ha fatto la prima fase (con una GPU i thread della CPU prendono da lei la loro prima fase, così `cpu_pairs` conta le coppie di una GPU persa o di nessuna). `meta["timings"]["match_photos"]` ha le fasi `features`, `preselection`,
`pairs` ed `export`.

Variabili d'ambiente: `PPG_NATIVE_DCT=1` decodifica un JPEG alla scala DCT che la sua riduzione
permette, scelta per la maggiore delle sue due riduzioni - quella del matching e quella della
preselezione - così una sola decodifica dà entrambe (di norma ogni JPEG viene decodificato per intero e
ridotto come lo riduce COLMAP: la scala DCT è un po' più veloce ma dà un'altra immagine e meno punti di
legame);
`PPG_NATIVE_CPU_SHARE=0` lascia le foto e le coppie alle GPU quando ce n'è una (di norma i thread della CPU lavorano accanto a loro: sulle coppie fanno la seconda fase e la verifica, con la prima fase dalla GPU). Quattro regolano la seconda
fase di una coppia, il matching lungo le linee epipolari del modello della prima: `PPG_NATIVE_GUIDED=0`
confronta invece ogni punto con ogni punto nelle coppie affidabili (la prima fase decide ancora quali
coppie sono affidabili, tenute o scartate), `PPG_NATIVE_GUIDED_RATIO` (un numero sopra 0, al massimo 1; di
norma 0,6: lì un punto è confrontato con meno punti che nella prima fase) è il test del rapporto della seconda, dove un punto è
confrontato solo con i punti della sua banda, e `PPG_NATIVE_GUIDED_BAND` (sopra 0; di norma 1,0) è la
semilarghezza della banda come multiplo della soglia della verifica, e `PPG_NATIVE_GUIDED_CHECK=0` (per
le prove; acceso di norma) toglie il controllo della seconda fase: una corrispondenza deve anche passare
il test del rapporto della prima fase (0,8) contro il rivale che ciascuno dei suoi punti ha avuto nella
prima fase, sull'intera foto (ogni punto di una foto che ne ha al più 8.000; altrimenti le sue scale più
grandi), così che un candidato solo nella sua banda il cui descrittore ha un gemello altrove - una
tessitura ripetitiva, che la verifica non può rifiutare lungo la linea e che diventa un punto di legame
alla profondità sbagliata - non viene abbinato. Gli archivi fatti senza il controllo non vengono
continuati (`reset=False` rifà ogni foto). Un valore che non lo è ferma il
passo con un errore che nomina la variabile. Una GPU persa a metà
del passo restituisce il suo lavoro alle altre; se era l'ultima, la CPU prende quello che resta, anche
con `PPG_NATIVE_CPU_SHARE=0`. Una foto o una coppia che fallisce su un dispositivo e poi anche sulla CPU viene lasciata
(la foto senza punti, la coppia scartata) con una riga nel log. Una foto la cui riduzione - o la cui
immagine di preselezione - è sotto 8 x 8 pixel non ha punti, e il log dice che è troppo piccola per i
kernel.

Gli archivi stanno in `<sfm>/native/`: `features/` (l'archivio dei punti: ogni foto, i suoi punti
chiave nei pixel della foto intera con il centro di COLMAP e i suoi descrittori), `small/` (l'archivio
della preselezione, tolto alla fine del passo) e `matches/` (l'archivio delle corrispondenze). Un
matching lavora in `native.tmp/` e `database.native.tmp.db` e li mette al loro posto solo quando ha
finito: prima gli archivi, per ultimo il database, con negli archivi un record del database a cui
appartengono (`commit.json`: la dimensione e l'ora di modifica del database) finché non sono a posto
entrambi; quello che un arresto improvviso lascia viene ripulito all'inizio del passo successivo. La
pulizia tiene gli archivi che vanno con il database al suo posto, o li toglie quando non può dirlo (si
rifà allora il matching di ogni foto); un database la cui dimensione o ora di modifica è cambiata tra
l'arresto e la pulizia (una copia che non tiene le ore) può lasciare gli archivi vecchi accanto al
database nuovo fino al matching successivo, che riscrive il database dagli archivi.

`reset=False` continua dagli archivi quando il record del chunk dice `native` con la stessa qualità,
lo stesso limite di punti, le stesse maschere e la stessa cartella delle foto; da un database classico,
che prima viene importato in archivi nuovi; altrimenti si rifà tutto - anche quando il database è
l'esportazione di un matching nativo con altre impostazioni, che ha i punti chiave ma non i
descrittori. Il passo classico che continua un chunk nativo scrive prima nel database i descrittori
degli archivi. Le due direzioni sono funzioni a sé: `native_match.export_database(chunk, db_path,
descriptors=False)` scrive gli archivi in un database di COLMAP (tenendo gli id del database che
continua) e `native_match.import_database(db_path, features_dir, matches_dir)` legge un database
classico negli archivi (le coppie di foto senza descrittori restano fuori); entrambe accettano
`progress`, contano le coppie e si possono annullare.

`ppg bench run FOTO OUT --name NOME --engine native` misura il matching nativo contro un'esecuzione con
`--engine classic`, e `ppg bench pairs A B` mette a confronto le coppie verificate da due esecuzioni
tenute (`benchmark/README.md`, *Measuring the native matching*).

### Punti appresi

`matcher` sceglie i punti: `sift` (il SIFT di COLMAP, sulla GPU quando c'è) oppure punti chiave
trovati da una piccola rete neurale e abbinati da LightGlue, `disk` o `aliked` (`engine.learned`,
kornia su PyTorch: l'extra `[learned]`, oppure l'ambiente separato di SAM 2.1 che l'applicazione
installa su richiesta). Trovano corrispondenze dove SIFT ne trova poche - fotogrammi termici, intonaco
liscio, sabbia - e sono più lenti. Le reti non sono invarianti alla rotazione, SIFT sì: ogni foto viene
prima girata di quarti di giro verso la direzione comune alle foto (`quarter_turns`: l'imbardata che il
drone scrive nella foto, quella del gimbal o del velivolo nell'XMP di DJI oppure `GPSImgDirection`
dell'EXIF; la rotta delle strisciate modulo 90 gradi, così le strisciate di andata e ritorno e quelle
incrociate finiscono tutte dritte allo stesso modo), e i suoi punti vengono riportati sulla foto com'è.
Senza questo, i fotogrammi di un volo termico abbinati tra strisciate percorse in versi opposti
fallivano quasi sempre. Le reti girano sempre in un processo a parte (`learned_worker.py`): PyTorch e
pycolmap portano ciascuno un runtime OpenMP e il secondo che parte fa abortire il processo
(`OMP: Error #15`); lo stesso vale per SAM 2.1. Per le reti le foto si riducono a 1600 pixel al
massimo; i descrittori restano in `sfm/learned/<tipo>/` accanto al database di COLMAP, le
corrispondenze vanno nel database e la verifica geometrica di COLMAP decide gli inlier. Non per i rig
delle foto a 360 gradi, né con l'abbinamento guidato (entrambi di COLMAP). `ppg align PROGETTO
--matcher disk`.

Sui 407 fotogrammi termici di un volo di un Mavic 2 Enterprise Advanced a 20 m (foto a 320 pixel,
`quality="high"`), SIFT ne ha allineati 405 una foto alla volta (la sua soluzione globale mancava il GPS
di 78 m) dopo 108 s di abbinamento e 229 s di allineamento; DISK li ha allineati tutti e 407 insieme
(513 s e 22 s), ALIKED 404 (1229 s e 29 s); le ortofoto delle temperature sono venute nitide allo
stesso modo e le camere vicine al GPS allo stesso modo (1,7-1,9 m di mediana). Senza girare le foto
DISK ne allineava 267. SIFT resta la scelta predefinita: i punti appresi servono per le foto che SIFT
non riesce a tenere insieme.

### La GPU

`gpu` (predefinito: la variabile d'ambiente `PPG_GPU`, altrimenti `auto`) mette l'abbinamento anche
sulla GPU: `auto` prende la GPU migliore del computer, `all` tutte quelle che ha (ognuna con il
suo flusso di coppie), `off` lascia tutto alla CPU, un indice di adattatore o parte del suo nome ne
sceglie una (`ppg doctor` le elenca). I kernel sono scritti una
volta in WGSL e girano attraverso wgpu - Metal su macOS, Vulkan su Linux e Windows (anche ARM),
DirectX 12 su Windows - nel nucleo nativo (`pyarchinit-photogrammetry-core` 0.3,
`ppg_core.gpu_match`): un passaggio su una coppia di foto dà i prodotti scalari migliore e secondo
in entrambe le direzioni, così il test del rapporto, quello della distanza e il controllo incrociato
di COLMAP ne escono esatti (i descrittori sono quelli uint8 di COLMAP, i prodotti scalari interi
esatti; un Apple M4 Pro fa una coppia da 40.000 descrittori in 0,2 s). Le coppie formano una coda
sola: la GPU le prende una alla volta dalla testa, la CPU (il matcher di COLMAP) a blocchi dalla
coda, ognuna alla sua velocità, così la divisione segue la velocità delle due; le corrispondenze
della GPU vanno nel database e passano la verifica geometrica di COLMAP, e l'allineamento non vede
differenze. L'abbinamento guidato e i rig di foto a 360 gradi restano sulla CPU.
`meta["sfm"]["gpu"]`, `gpu_pairs` e `cpu_pairs` dicono chi ha fatto cosa.

Le liste di coppie passate a COLMAP (i blocchi della CPU, la verifica delle coppie della GPU e
delle corrispondenze apprese) sono righe `nome1 nome2` che COLMAP spezza agli spazi, senza
virgolette, e ogni coppia che poi non trova la lascia cadere in silenzio: una foto con uno spazio
nel nome della cartella o del file entra nella lista sotto un alias per la durata della chiamata, e
il nome torna subito dopo (un rilievo con le foto in "2024 camera/..." aveva perso così 7.901 coppie
su 10.553, allineando 34 foto su 1.356). Finché gli alias sono in uso, `pairs_names.json` accanto al
database conserva i nomi: se nel frattempo il processo muore dentro COLMAP, il prossimo abbinamento o
allineamento li rimette a posto da lì e lo dice. `pairs_unmatched` conta le coppie chieste che COLMAP
ha lasciato senza geometria a due viste; se ce ne sono, il log lo dice.

Anche i punti: con il nucleo nativo 0.4 il SIFT di COLMAP (quello di VLFeat) è a sua volta un
insieme di kernel WGSL (`ppg_core.gpu_sift`) - la piramide gaussiana, le sue differenze, gli estremi
con il loro raffinamento, le orientazioni e i descrittori di una foto, un'ottava per invio. Le foto
vengono lette e ridotte sulla CPU, in thread, esattamente come le legge COLMAP (il suo grigio Rec.
709, il raster del file, il filtro triangle di OpenImageIO in precisione singola, il lato lungo alla
misura della qualità), così la GPU trova i punti che trova l'estrattore di COLMAP, con gli stessi
descrittori (il 99 % sulla trincea sintetica). Un Apple M4 Pro fa una foto da 2016 pixel in 0,19 s
dove un core dell'estrattore di COLMAP ne impiega 3,2; contro tutti i suoi core il guadagno è
minore (57 foto di Tell Sultan: 11 s contro 19), maggiore su una GPU dedicata. Le maschere valgono
come prima; le facce delle foto a 360 gradi restano all'estrattore di COLMAP, come una foto che la
GPU non riesce a fare. `meta["sfm"]["features"]` dice `gpu` o `cpu`.

Anche la fusione delle mappe di profondità (`build_point_cloud(gpu=...)`, `ppg_core.gpu_fuse`):
un thread per pixel di ogni mappa invece della traversata di COLMAP, le mappe covisibili con essa
(fino a 64, tenute sulla GPU in una cache) controllate con i test stessi di COLMAP - il pixel
dell'altra mappa riproiettato entro 2 px, la profondità entro l'1 %, le normali entro 20 gradi -, i
pixel coerenti mediati nel punto, che emette la prima mappa che lo contiene (nessuna mappa ripete
un punto che un'altra ha già fatto), tenuto con i `min_num_pixels` pixel della modalità di filtro.
Nessun pixel viene assorbito da un punto vicino, così la nuvola è densa quanto le mappe (sulla
trincea sintetica 2,7 volte quella di COLMAP, con il 90° percentile degli errori in quota a 2,4 mm
contro 3,0), e la confidenza di ogni punto - le mappe che concordano sulla sua profondità entro
l'1 % - esce dallo stesso passaggio, senza rifare `depth_map_support` (57 foto di Tell Sultan,
mappe da 1008 pixel: 1,8 s contro 4,5 s della fusione di COLMAP più la confidenza; più il rilievo è
grande, più cresce il guadagno, perché la traversata di COLMAP rallenta col numero di mappe).
`meta["dense"]["fusion"]` dice `gpu` o `colmap`; una GPU che fallisce lascia il lavoro alla
fusione di COLMAP.

**Il terreno visto da due foto.** Le mappe di profondità di un rilievo aereo tengono solo i piani
visti da due foto compagne, e un punto della nuvola richiede tre pixel concordi: il terreno
inquadrato da due sole foto - le estremità delle strisciate, i bordi del blocco - andrebbe perso.
Per un volo che guarda in basso (`engine.dense.looks_down`: le posizioni delle foto coprono il sito
e la mediana degli angoli dei loro assi dalla verticale è entro 30 gradi, `PAIR_MAX_TILT`; non lo
sono un'orbita attorno a una torre né le foto fatte da terra con una palina GNSS) e con una GPU per
la fusione, i pixel di una foto la cui finestra è vista da una sola compagna vengono messi da
parte in mappe proprie (`<data>/dense/stereo/pair_maps`) quando i due raggi si incontrano a 3,5
gradi o più (`PAIR_MIN_PARALLAX`; sotto, la quota non è affidabile) e il raggio del pixel è entro
75 gradi dalla verticale (`PAIR_MAX_RAY`, il limite dell'ortofoto: lo sfondo lontano delle foto
oblique resta fuori); gli altri sono scartati. Sono fuse per conto loro - un punto dove le mappe di entrambe le foto concordano - e i
loro punti sono aggiunti solo dove la nuvola delle mappe di profondità non ne ha, in celle in
pianta di 16 passi tra i punti: dove tre foto hanno dato punti non cambia nulla, e nulla è
estrapolato. `meta["dense"]["pairs"]` dice se il passo ha fatto quelle mappe (deciso una volta da
`build_depth_maps(gpu=...)` e mandato ai nodi della rete con le unità; mai con il filtro
`aggressive`, né con la fusione di COLMAP sulla CPU, che non le legge), `meta["dense"]["pair_points"]`
quanti punti hanno dato. Questi punti vengono solo dalle mappe a coppie: la mesh fatta dalle mappe
di profondità (TSDF) non ha quel terreno, e una confidenza ricalcolata (`depth_map_support`) conta
le sole mappe di profondità, quindi un filtro sulla confidenza li toglie. Sulle 57 foto di Tell
Sultan, con il limite dell'ortofoto di un tale volo (75 gradi): DEM dal 94 % al 100 % del terreno coperto da
Metashape, ortofoto dal 73 % al 94 % dei riquadri comuni (Metashape 93 %), le differenze dal DEM di
Metashape invariate sul terreno di prima.

Le mappe di profondità PatchMatch prendono la stessa scelta (`build_depth_maps(gpu=...)`): il
kernel del nucleo nativo gira sulla GPU, un thread per pixel, con lo stesso costo (la correlazione
incrociata normalizzata della finestra attraverso il piano del pixel in fino a sei foto, contando
le tre migliori), la stessa propagazione e la stessa partenza, l'intera corsa di una foto in un solo
invio. Le foto formano una coda servita da un lavoratore per GPU e uno per il kernel CPU (che usa
tutti i core), così GPU e CPU se le dividono secondo la loro velocità; una foto che una GPU non
riesce a fare passa al kernel CPU. `meta["dense"]["gpu"]` dice quali GPU sono state usate.

### Camere multispettrali

`engine.multispectral`: una camera multispettrale (MicaSense RedEdge / Altum, DJI Mavic 3
Multispectral, Parrot Sequoia, DJI P4 Multispectral) scrive un file per banda di ogni scatto, fianco
a fianco; le bande si riconoscono dai suffissi (`_1`..`_6`, `_MS_G` ..., `_GRE` ...) o dal `BandName`
dell'XMP, gli scatti di un P4 Multispectral (sei file con numeri propri) dal loro `CaptureUUID`, una
numerazione che riparte in una seconda cartella dal nome della cartella (`detect_bands(paths,
recursive=False)`; `looks_multispectral(paths)` dice dai primi file se una cartella contiene riprese,
ciò su cui la finestra fa la domanda). `add_captures(chunk, paths, reference=None, recursive=False)`
fa della banda di riferimento (la rossa, se c'è) la foto di ogni scatto - una copia a 8 bit stirata,
con i tag dell'originale, allineata e ricostruita come una foto qualsiasi - e tiene le altre bande
in `camera.meta["bands"]`; chiamata di nuovo con un'altra cartella del volo aggiunge alle riprese
che ci sono (i nomi che si ripetono prendono la cartella, la banda di riferimento resta, i file già
nel chunk restano fuori). La radiometria (`radiance_image`, `reflectance_image`) segue i tag: il
modello MicaSense (livello di nero, guadagno - l'ISO / 100 - ed esposizione dalla directory EXIF, i
coefficienti di `RadiometricCalibration`, il polinomio di vignettatura radiale o quello 2D della
RedEdge-P e dell'Altum-PT, numeri digitali divisi per 2^N con N i bit del file: 16, o 12 per la
RedEdge-P e l'Altum-PT), altrimenti numeri normalizzati per esposizione e guadagno; la riflettanza
viene da un pannello di calibrazione ripreso nel volo (`calibrate_panel(chunk, camera, region=None,
reflectance=None)`: la riflettanza nota per banda sulla radianza del pannello; senza riquadro, il
pannello che una camera MicaSense ha trovato da sé - `ReflectArea` e l'`Albedo` letto dal codice QR,
`panel_in_tags`, `panel_captures(chunk)` - e una banda che non li ha prende gli angoli di un'altra
banda attraverso la registrazione) o dall'irradianza del sensore di luce nei tag (`irradiance_of`,
`dls_irradiance(tags)` con il modo in cui è stata ricavata: l'irradianza orizzontale del DLS 2,
scritta in centesimi di W/m2/nm, che la camera ha già corretto per l'inclinazione del sensore; diretta
x sin(elevazione del sole) + diffusa con il firmware che la calcolava male; la lettura di un DLS 1
corretta per l'inclinazione con il modello pubblicato da MicaSense - `dls1_horizontal`: l'angolo fra
il sole e la normale del sensore da `Yaw`, `Pitch`, `Roll` del DLS, la trasmissione di Fresnel del
diffusore, luce diffusa un sesto della diretta - con la posizione del sole dai tag o da GPS e ora,
`sun_position(lat, lon, quando)`, equazioni del NOAA). Con pannello e sensore di luce insieme (il
predefinito quando la ripresa del pannello e il volo hanno il DLS, `calibrate_panel(...,
follow_dls=None)`) il pannello dà il livello di ogni banda e il DLS segue la luce: il fattore di ogni
scatto è quello del pannello per l'irradianza del DLS al pannello diviso quella dello scatto, come
consigliano le guide di MicaSense e di DJI. Il metodo resta in `meta["multispectral"]["radiometry"]`
(`radiometry_method(chunk)`: `panel+dls`, `panel`, `dls`, `normalised`) e si vede nel pannello e in
`ppg multispectral ... panel` (`--no-dls` per il solo pannello). Una banda termica MicaSense (Altum,
Altum-PT) è in centikelvin: gradi Celsius. Le bande di uno scatto si portano sulla banda di
riferimento con un'omografia trovata sulle immagini (`register_bands`: lo spostamento per
correlazione di fase sulle magnitudini del gradiente, un'affine a dimensione ridotta, l'omografia a
dimensione piena; con `cameras=band_cameras(tags)` - focale, punto principale, `RigRelatives` e
distorsione dell'obiettivo `PerspectiveDistortion` di MicaSense per banda, `lens_of(tags)` - ogni
banda viene prima raddrizzata con il suo obiettivo e ruotata secondo la sua posizione nel rig nel
fotogramma senza distorsione della banda di riferimento, e la registrazione che resta è l'obiettivo
della banda, la matrice fra i raggi delle due bande e l'obiettivo della banda di riferimento: dai
pixel della banda di riferimento, distorti come scattati, a quelli della banda, `map_points(h, pts)`,
`warp_band(img, h, shape)`; la banda termica, che ha gli stessi bordi delle altre ma non lo stesso
contrasto, non passa da ECC ma viene rifinita a partire dalla geometria delle camere sull'accordo
delle orientazioni del gradiente - angoli raddoppiati, così una strada calda e chiara e un albero
fresco e chiaro nel NIR vanno d'accordo - con le bande registrate, dal grossolano al fine, un'affine
entro 3 pixel termici e il 3 % di scala, tenuta solo se l'accordo cresce; gli scatti a distanza di
braccio, dove la parallasse del rig non è una piccola correzione, tengono la geometria delle camere), a
catena per lunghezza d'onda: ogni banda viene abbinata
alle bande già registrate più vicine in lunghezza d'onda (una foglia è chiara e piena di texture nel
NIR, scura e liscia nel rosso: NIR sul rosso converge di rado, NIR sul red-edge sempre; su un P4
Multispectral sulla macchia le correlazioni passano da 0,1-0,3 a 0,9). Il modello radiometrico DJI
(polinomio di vignettatura, livello di nero dell'EXIF, guadagno, esposizione, correzione del
guadagno, irradianza del sensore di luce) segue la loro guida.

Verificato sugli scatti di esempio del repository di MicaSense (github.com/micasense/imageprocessing,
`data/`: RedEdge-MX, RedEdge-MX Dual, RedEdge-P, Altum, Altum-PT, uno scatto del pannello e uno in
volo per ciascuna) contro i numeri della libreria di MicaSense: radianza identica pixel per pixel
(differenza relativa mediana sotto lo 0,001 %), banda termica identica, irradianza del DLS identica,
radianza media del pannello sull'area trovata dalla camera entro lo 0,01 % (noi la prendiamo
sull'immagine com'è, loro su quella senza distorsione), quindi fattori del pannello e riflettanza
coincidono. Tutte e cinque le camere sono riconosciute: le bande prendono il nome dal `BandName` (un
suffisso `_6` è la banda termica di un'Altum, la pancromatica di una RedEdge-P o di un'Altum-PT, un
blu della seconda camera di una Dual; la seconda camera della Dual dà `Blue444`, `Green531`,
`Red650`, `RedEdge705`, `RedEdge740`, nomi che una formula può usare). Per le camere a 12 bit la
libreria di MicaSense legge i file con OpenCV, che li porta a 16 bit mentre il livello di nero resta
a 12: la sua radianza esce circa 16 volte troppo alta (l'irradianza del pannello a 17 W/m2/nm, il
DLS dice 1,2); letta con i numeri digitali veri coincide con la nostra. Registrazione sugli scatti
in volo: correlazione 0,8-0,99 fra bande vicine, spostamenti residui in 3 x 3 tasselli del
fotogramma 0,05-0,45 px (RedEdge-MX, Dual, Altum), 0,1-0,25 px per l'Altum-PT e circa 0,5 px per la
RedEdge-P (0,5-1,1 px senza il modello dell'obiettivo, 4-8 px prima di partire dalla geometria delle
camere). La banda termica, contro la rossa in 4 x 4 tasselli sull'accordo dei bordi: mediana 1,8 pixel
termici sull'Altum e 1,7 sull'Altum-PT con la sola omografia del rig, 0,7 e 1,3 senza distorsione
(come la mette la libreria di MicaSense: 0,7 e 1,2), 0,24 e 0,26 rifinita sui bordi (contro il verde
0,24 e 0,29, il NIR 0,29 e 0,46). Il sensore di luce: la riflettanza del pannello dal solo DLS vale
0,64-2,2 volte l'albedo su questi esempi (0,31-1,16 invece di 0,49-0,53), e la libreria di MicaSense
dà gli stessi numeri: l'irradianza orizzontale della camera è già corretta per l'inclinazione, e il
suo errore cambia da banda a banda nello stesso scatto (Altum-PT: 0,64 volte nel blu, 1,17 nella
pancromatica), cosa che nessuna correzione dell'angolo spiega; il modello del DLS 1 di MicaSense sulle
stesse letture dà 0,65-1,6 volte. Fra la ripresa del pannello e il volo la variazione di luce del DLS
è la stessa in ogni banda entro il 2 % (da 1,04 a 1,27 volte): segue bene la luce, il suo livello non
è affidabile - da qui il pannello con il DLS. La posizione del sole coincide con quella del DLS 2 entro
0,04 gradi. Non verificati: la riflettanza contro una misura a terra, un DLS 1 sui suoi file, un volo
intero fino all'ortofoto. `build_reflectance(chunk, bands=None, resolution=None, balance=True)`
fa girare il motore dell'ortofoto sulla geometria della banda di riferimento con le bande
registrate come valori a virgola mobile: `<dati>/multispectral/reflectance.tif`, una banda float32
per banda spettrale, NaN dove non c'è niente. `balance` porta prima le foto alla stessa riflettanza
dove si sovrappongono (`balance_gains`: punti della superficie, 80 per foto, proiettati in ogni
scatto e letti nelle sue bande; i logaritmi dei valori divisi in un valore del punto e, per ogni
foto, un guadagno e un piano attraverso il fotogramma, più un termine radiale per banda; minimi
quadrati per alternanza con guadagni a media zero, ogni valore pesato con la biweight di Tukey di
ciò che resta dopo la correzione della sua foto, così l'ombra di un albero spostata tra due voli
non inclina il piano di una foto; il piano di una foto vale sulla parte del fotogramma coperta dai
suoi punti): spariscono le strisce tra le linee di volo e anche la luce che cambia dentro un
fotogramma - l'ombra di una nuvola, la vegetazione vista di lato, i bordi più chiari del centro -
mentre il livello medio resta. Su un rilievo DJI P4 Multispectral di 547 scatti con nuvole
di passaggio, i valori di un punto differivano del 27 % tra le foto, del 18 % con un guadagno per
foto e del 14 % con i piani. Guadagni, piani, termini radiali, la loro dispersione e il residuo per
banda stanno in `meta["multispectral"]["balance"]`. `index_raster(chunk, "NDVI")` (anche NDRE, GNDVI,
SAVI, NDWI, OSAVI, CIRE, Thermal, o una formula qualsiasi sui nomi delle bande) fa l'indice sulla
stessa griglia; `export_zoning(chunk, "NDVI", "zone.gpkg", classes=3, method="quantiles" | "equal"
| "jenks" | "kmeans")` lo taglia in classi (le macchie piccole assorbite dal contorno) e scrive i poligoni
con classe, intervallo, media e area in un GeoPackage - la mappa di prescrizione dell'agricoltura;
in archeologia le tracce sulle colture sopra muri e fossati sepolti. `jenks` sono le interruzioni
naturali di Fisher (`natural_breaks(values, classes)`): le soglie con la minima somma dei quadrati
degli scarti dalle medie delle classi, l'ottimo che il k-means cerca per approssimazioni successive
senza la garanzia di raggiungerlo. Su un indice con suolo nudo sul 60 % del campo, erba sul 30 % e
una traccia sulle colture sul 10 %, i quantili tagliano in mezzo al suolo e all'erba, il k-means
divide il suolo e unisce erba e traccia, le interruzioni naturali tengono separate le tre. Sono
esatte su 3000 valori a ranghi equidistanti dell'indice (presi fra 200.000 celle estratte con un
seme fisso quando sono di più: sempre le stesse soglie), trovate per programmazione dinamica in un
decimo di secondo; una soglia sta a metà fra l'ultimo valore di una classe e il primo della
successiva. `ppg multispectral PROGETTO add|panel|reflectance|index|zoning|bands` (`--method jenks`).

### Camere termiche

Una camera termica da drone scatta insieme una foto visibile e un fotogramma termico (DJI Mavic 2
Enterprise Advanced, M30T, Mavic 3 Thermal, H20T: `DJI_0517_W.JPG` e `DJI_0518_T.JPG`; MicaSense
Altum: la sesta banda, LWIR). `add_captures` li riconosce: le coppie si trovano dal numero quando è
lo stesso, altrimenti dall'ora e dal luogo dello scatto (queste camere numerano ogni file, e i due
tipi possono stare in cartelle diverse), la foto visibile è la foto dello scatto così com'è, il
fotogramma termico la sua banda `LWIR`. I fotogrammi termici senza foto visibili sono scatti a sé:
si allinea una copia a 8 bit di ciascuno, tutte con un unico stiramento dei conteggi grezzi.

`engine.thermal` porta i fotogrammi in gradi Celsius (`temperature(chunk, cam)`, `decode_file`):
gli R-JPEG DJI con il Thermal SDK di DJI (`dji_irp -a measure --measurefmt float32`, tutti i
fotogrammi in una sola esecuzione; Windows e Linux direttamente, sul Mac in Docker con un'immagine
che il programma prepara la prima volta: Docker Desktop deve essere avviato), i TIFF LWIR di
MicaSense in centikelvin, i TIFF già in gradi o in kelvin, i JPEG radiometrici FLIR (`decode_flir`) e i
TIFF di valori interi di altre camere (WIRIS...), che diventano gradi con `scale` e `offset` dei
parametri (gradi = valore x scala + offset; `RAW_PRESETS`: centikelvin 0,01 e -273,15, centesimi di
grado da -100 0,01 e -100), fotogramma per fotogramma prima del mosaico, dove Metashape trasforma
l'ortofoto finita. I JPEG FLIR e i TIFF di temperature sono fotogrammi termici da soli;
`add_captures(chunk, percorsi, thermal=True)` (`ppg multispectral PROGETTO add CARTELLA --thermal`)
prende ogni immagine radiometrica senza banda, anche i TIFF di interi. L'SDK va nella cartella `dji_tsdk` dei
dati del programma (o `PPG_DJI_TSDK`); è gratuito su dji.com e non è distribuito con il programma:
`install_sdk(progress=None)` (`ppg thermal-sdk --install --accept-license`) lo scarica dal sito di DJI per chi ne
ha accettato la licenza (MIT per gli esempi e i programmi di utilità come dji_irp, la licenza d'uso del SDK di DJI
per il resto), ne controlla lo SHA-256 sull'archivio pubblicato da DJI, lo estrae senza lasciare uscire nessun
file dalla sua cartella e lo mette al suo posto in un colpo solo. I conteggi grezzi di un R-JPEG
(`raw_counts`, i suoi segmenti APP3) crescono con la temperatura ma non sono gradi: servono solo
alla geometria. I parametri della misura (`params_of`, `set_params`) valgono per tutti i
fotogrammi: emissività 0,95, temperatura riflessa e ambiente 22 °C (i valori di fabbrica delle camere
DJI), umidità 70 %, la distanza uguale all'altezza di volo limitata a 1-25 m come vuole l'SDK;
cambiandoli i fotogrammi vengono decodificati di nuovo.

`build_thermal(chunk, resolution=None, balance=True)` crea `<dati>/multispectral/thermal.tif`, una
banda float32 in gradi Celsius con i parametri nei tag, NaN dove non c'è niente, alla dimensione a
terra di un pixel termico se non si chiede altro. Con le foto visibili il fotogramma termico di ogni
scatto va sulla sua foto con un'omografia (`registrations`): la prima stima dalle focali, o una
ricerca della parte di foto che il fotogramma copre, affinata con ECC sulle magnitudini del
gradiente; un'omografia per il volo (la mediana degli scatti che si accordano meglio: la camera è
rigida), affinata scatto per scatto solo dove si accorda chiaramente meglio. Il motore legge le
temperature su una griglia ridotta della foto visibile (`thermal_stack`), e una cella prende la foto
migliore il cui fotogramma ci arriva, per quante foto migliori la inquadrino solo al bordo (in un volo
a due quote le foto visibili basse vincono per risoluzione dove i loro fotogrammi termici non arrivano).
`balance_offsets` toglie
uno scostamento per fotogramma trovato dove i fotogrammi si sovrappongono (le camere non raffreddate
derivano tra una correzione di campo piatto e l'altra, e il terreno si scalda durante il volo: in un
volo di 28 minuti di un Mavic 2 Enterprise Advanced gli scostamenti hanno una deviazione di circa un
grado), conservando il livello medio. `anomalies(chunk, radius_m)` è la temperatura meno quella dei
dintorni (`thermal_anomaly.tif`, gradi attorno allo zero); `difference` sottrae un'altra ortofoto
termica dello stesso terreno (notte contro giorno). `export(chunk, path, "tif" | "tif16" | "csv" |
"flir")` conserva le temperature: GeoTIFF float32 in gradi, GeoTIFF a 16 bit in centikelvin (gradi =
valore / 100 - 273,15, con scala e offset impostati), CSV di x, y e temperatura, i parametri nei tag
o nell'intestazione, oppure JPEG radiometrici FLIR (`export_flir`, `write_flir_jpeg`): un file
`<nome>.jpg` a piena risoluzione quando l'ortofoto sta in un file FLIR (256 segmenti APP1:
`FLIR_MAX_CELLS`, 8.386.048 celle, qualunque sia la forma, e al massimo 65.500 celle per lato:
`flir_fits`), con il suo world file (`.jgw`) e il sistema di riferimento (`.aux.xml`). Quando non ci
sta, `single=True` scrive un solo file con celle più grandi - le temperature mediate su blocchi di k
x k celle, senza contare le celle vuote e leggendo a strisce, con k il più piccolo numero intero che
la fa stare (`flir_factor`) - con il world file delle celle più grandi; altrimenti tasselli chiamati
`<nome>_r<riga>_c<colonna>.jpg` (la riga e la colonna del tassello), ognuno con il suo world file e
il suo sistema di riferimento, in numero minimo perché ognuno stia in un file, in parti uguali e il
più possibile quadrati (senza `tile`: 9000 x 1000 celle sono 2 tasselli di 4500 x 1000 e 3000 x 3000
celle 2 di 3000 x 1500; un `tile` indicato fa tasselli esatti di quel lato, al massimo 2895, anche
per un'ortofoto che starebbe in un file) e un indice `<nome>_tiles.csv`. Tutte le immagini hanno la
stessa scala di colori, quella dell'intera ortofoto. `flir_plan(source)` dice quale di queste serve
a un'ortofoto (le celle, `fits`, `factor`, i tasselli). L'immagine è la resa con la tavolozza; i
conteggi grezzi sono costruiti con l'inversa del modello di FLIR (raw2temp di Thermimage) per i
parametri della misura come li stampa ExifTool, così ExifTool, i programmi di FLIR e quelli
costruiti su di essi (Thermal-Image-Analysis, flirimageextractor, flyr) rileggono gli stessi gradi,
entro 0,01 °C. Il formato non ha un valore vuoto: le celle senza temperatura prendono la più fredda
dell'immagine (nere nell'immagine). I JPEG radiometrici FLIR si leggono anche (`read_flir`,
`decode_flir`: i dati grezzi come conteggi a 16 bit o come PNG, le costanti di Planck della camera,
i parametri della misura del chunk). `ppg thermal PROGETTO status|params|build|anomalies|export
[--format flir --tile N --single]`.

`engine.probe` legge cosa contengono i prodotti in un punto, a piena risoluzione: `Probe(chunk)` tiene
aperti il DEM, l'ortofoto termica e le sue anomalie, la riflettanza e gli indici; `probe.at(x, y,
fields=None)` dà `{"z", "temp_c", "anomaly_c", "refl_<banda>", "<indice>"}` (solo i valori che i
prodotti hanno lì), `probe.record(x, y, label=...)` un punto di misura arrotondato a ciò che i valori
significano, `write_points(punti, percorso, crs)` un GeoPackage (tabella `punti_misura`), un CSV o un
GeoJSON. La finestra tiene i suoi punti di misura in `chunk.meta["drawings"]["points"]`.

### Immagini satellitari

`engine.satellite`: una scena satellitare arriva con i suoi *coefficienti polinomiali razionali*
(RPC), due razionali cubiche che danno colonna e riga di un punto a terra qualsiasi (longitudine,
latitudine, quota ellissoidica). `read_rpc(scena, rpc=None)` li legge dal GeoTIFF, da un file
`_RPC.TXT` / `.RPB` / `.rpc` accanto o dall'`RPC_*.XML` di un prodotto DIMAP (Pléiades, SPOT: la
loro numerazione dei pixel da 1 viene portata a 0); `project` e `ground` sono il modello e il suo
inverso (centro del primo pixel in (0, 0)). `scene_info` dà dimensioni, bande, risoluzione a terra
e impronta nel CRS del chunk. `ortho_scene(chunk, scena, name=None, rpc=None, resolution=None,
height_offset=0, rgb=None)` ortorettifica la scena sul DEM del chunk (`orthorectify`: ogni cella
portata alla quota del DEM, proiettata nella scena, la scena ricampionata lì, a tasselli in
thread): il risultato completo, tutte le bande nel tipo della scena, in
`<dati>/satellite/<nome>_ortho.tif`, e una resa RGBA a 8 bit conservata come versione
dell'ortofoto, così l'ortofoto del drone e l'immagine satellitare dello stesso terreno si
confrontano cella per cella. Le quote degli RPC sono ellissoidiche: con un DEM in quote
ortometriche indica l'ondulazione del geoide in `height_offset`. `dsm_from_pair(chunk, scena_a,
scena_b, name=None, resolution=None, height_range=None, use_dem=True)` costruisce un modello della
superficie da una coppia stereo (`stereo_dsm`): a tasselli, le due scene vengono ricampionate sul
piano del terreno a una quota di riferimento (la mediana del DEM lì, altrimenti quella degli RPC)
lungo la direzione della loro base; un punto sopra o sotto il piano si sposta lungo la linea di
vista di ogni scena, così la disparità trovata con l'abbinamento semi-globale (SGBM di OpenCV) dà
la sua quota e la posizione vera si recupera togliendo lo spostamento; il risultato, un GeoTIFF
float32 con i buchi riempiti, resta come versione del DEM e in `<dati>/satellite/`. Sulla trincea
sintetica vista da due "satelliti" a proiezione parallela a 25 gradi dal nadir (base/altezza 0,93)
il DSM sta entro 0,6 mm (mediana) dal DEM. `ppg satellite PROGETTO info|ortho|dsm SCENA [SCENA_B]
[--rpc] [--resolution] [--height-offset] [--height-range zmin,zmax] [--rgb 3,2,1]`.

**Tre scene o più.** Gli RPC di acquisizioni diverse non sono compensati insieme: ognuno ha un
errore di puntamento di qualche pixel, così due coppie dello stesso terreno danno superfici a metri
l'una dall'altra e fonderle peggiora entrambe. `multi_view_dsm(scene, out, crs=None, dem=None,
rpcs=None, pairs=None, max_pairs=6, min_angle=5, max_angle=30, correct_bias=True, min_count=None,
agree=None)` prima li corregge fra loro (`relative_bias`): punti di legame SIFT nella parte di ogni
scena che vede l'area, abbinamenti di ogni coppia controllati con la geometria epipolare e uniti in
tracce (`tie_points`), poi una sola compensazione trova il punto a terra di ogni traccia e uno
spostamento dell'immagine per scena (Gauss-Newton con i punti eliminati, pesi di Huber, un vincolo
debole che tiene lo spostamento medio vicino a zero: la correzione è relativa, la superficie resta
dove la mettono gli RPC insieme; `corrected_rpc` applica uno spostamento). Le coppie sono quelle
date o quelle che trova `choose_pairs`: angolo d'intersezione fra le linee di vista
nell'intervallo, prima le date d'acquisizione più vicine (`acquisition_date`: metadati NITF/TIFF,
il nome di catalogo DigitalGlobe `15SEP01135603`, una data ISO nel nome), ogni scena usata una volta
prima che un'altra lo sia due. A tasselli ogni coppia dà le sue quote su una griglia comune (come
`stereo_dsm`, senza riempire) e `fuse_heights` tiene la mediana di quelle entro `agree` metri dalla
mediana di tutte (predefinito 2,5 celle diviso il rapporto base/altezza mediano) dove almeno
`min_count` concordano (2 con tre coppie o più); poi si riempiono i buchi piccoli. Il risultato
riporta le coppie (angolo, giorni, base/altezza, parte abbinata, scarto mediano dalla superficie
fusa), la correzione (spostamenti, punti di legame, residui prima e dopo) e la parte di celle con
una quota. `read_rpc` legge anche gli `rpc_<ritaglio>.txt` separati da virgole dei ritagli del
benchmark multi-vista JHU/APL (`parse_rpc_list`: la posizione del ritaglio nell'immagine intera
viene riportata negli offset). Nel progetto: `dsm_from_scenes(chunk, scene, ...)`, una versione del
DEM con le coppie e la correzione annotate; `ppg satellite PROGETTO dsm A B C ...
[--correct/--no-correct] [--max-pairs] [--min-angle] [--max-angle]` (con due scene e `--correct`
viene corretta anche la coppia). Sulla trincea sintetica vista da tre direzioni con RPC sbagliati di
1-5 pixel i residui dei punti di legame passano da qualche pixel a meno di 0,3 e la superficie fusa è vicina al
DEM quanto la coppia esatta; per le scene WorldView-3 contro il lidar vedi la pagina *Benchmark*.

### Altri computer

Il lavoro che si divide per foto va agli altri computer della rete attraverso la cartella del
progetto (`engine.nodes`): su ognuno, con la cartella del progetto montata, `ppg node
<progetto>.ppg.files` prende unità di lavoro da `nodes/todo` (poche foto ciascuna, prese con una
rinomina atomica, restituite se un nodo muore) e lascia i risultati in `nodes/done`. Punti chiave:
il nodo fa girare l'estrattore di COLMAP in un database suo e rimanda punti e descrittori, il
programma principale li scrive nel proprio database, così l'allineamento non vede differenze.
Mappe di profondità PatchMatch: il nodo apre il progetto in sola lettura sulla cartella condivisa
e calcola le sue unità nello spazio di lavoro lì, con le sue GPU e la sua CPU. Ortofoto
(`build_orthomosaic`, RGB) e texture (`build_texture`): il programma principale condivide il chunk
come lo ha in memoria, salvato o no - livellato, con la correzione del colore appena misurata - in
`nodes/state`; un nodo ricostruisce il passo una volta, lo tiene per le unità successive dello
stesso passo e rimanda i pixel: tasselli di 512 x 512 celle (`nodes.ORTHO_UNIT_TILES` per unità;
anche l'ortofoto della texture di un terreno) e righe intere di celle della texture
(`nodes.TEXTURE_UNIT_TEXELS` texel per unità: ogni faccia sceglie la sua foto da sola, quindi una
riga non dipende dalle altre), che il programma principale scrive nel suo file man mano che
arrivano. I pixel sono gli stessi di quando questo computer lavora da solo: un tassello guarda le
sue foto, la sua superficie e la sua griglia, mai i tasselli attorno. Un nodo deve avere la stessa
versione del programma e trovare foto, DEM e modello sulla cartella condivisa; un'unità che non
riesce a fare (una foto che non legge, un'altra versione) la rifà il programma principale, e un
passo annullato o fallito ritira le sue unità. Il programma
principale è un nodo anche lui (prende quello che nessuno ha preso), quindi senza nodi non cambia
niente; `PPG_NODES=0` tiene tutto qui. Un nodo mappa i percorsi del programma principale sui
propri (la cartella del progetto da sola, `--map SRC=DST` per le foto). Via SSH, `ppg remote
utente@host:/cartella progetto.ppg [--photos ...]` copia lì la cartella del progetto (e le foto)
con rsync, avvia il nodo e copia avanti e indietro unità e risultati mentre un passo gira qui.
`meta["sfm"]["nodes"]` e `meta["dense"]["nodes"]` dicono quali computer hanno partecipato.
L'allineamento in sé resta su una macchina sola.

### Mapper

`mapper` è `incremental` (una foto dopo l'altra, COLMAP), `global` (tutte le camere insieme,
GLOMAP: rotazioni, posizioni, poi la compensazione su `tiepoint_limit / 4` tracce per foto,
ritriangolate; sulle 57 foto del tutorial di Tell Sultan 58 s contro 293 s, le stesse camere
entro 2 cm) o `auto`: globale da 40 foto di un rilievo aereo (il GPS delle foto sparso sul sito),
incrementale sotto, per oggetti e scene ravvicinate, per i rig a 360 gradi e le
calibrazioni tenute fisse, quando il globale colloca meno del 90 % delle foto e quando le sue
camere non si accordano con il GPS delle foto. `meta["sfm"]["mapper"]` dice quale ha girato. Il blocco
globale viene giudicato sul GPS delle foto subito dopo il posizionamento globale, prima della sua
compensazione: `meta["sfm"]["global_check"]` tiene quel verdetto (`after`, `fits`, `residual_m`, il 90°
percentile dei residui orizzontali delle camere sul loro GPS), e la chiave manca quando il posizionamento
non è mai stato raggiunto. Le foto si
allineano con una sola focale (pixel quadrati): stimare fx e fy separatamente può scivolare in una
soluzione degenere. Il risultato resta nel modello del sensore (`OPENCV` con fx = fy, senza
distorsione tangenziale); un sensore calibrato con fx != fy o con distorsione tangenziale viene
allineato com'è, e `optimize_cameras()` affina ogni parametro.

`use_gps` (`None`: quando le foto ce l'hanno) dà al mapper incrementale le posizioni di riferimento
delle foto, con la loro accuratezza, come prior di posa: il blocco viene tenuto su di esse mentre
cresce, come l'allineamento di Metashape lo tiene sui riferimenti delle camere, e una lunga catena o
un anello di foto non deriva più (una posizione GPS sbagliata viene smorzata da una loss robusta); la
ricostruzione sta poi sugli assi metrici dei riferimenti meno un offset tondo,
`meta["sfm"]["gps_priors"]`. `adaptive_fitting` è l'adattamento adattivo del modello della camera
di Metashape, fatto a modo nostro: i parametri che solo un blocco sano regge - punto principale,
distorsione tangenziale, due focali - vengono affinati su una copia della ricostruzione e tenuti solo
se l'errore medio di riproiezione scende almeno dell'1 % e ogni camera resta entro limiti fisici
(`meta["sfm"]["adaptive_fitting"]`).

`tiepoint_limit` (predefinito: il limite dato a `match_photos`) è il limite dei tie point di
Metashape alla maniera del mapper: i mapper incrementale e gerarchico leggono una copia del database
che tiene, per ogni foto, solo i suoi punti chiave più abbinati (`meta["sfm"]["tie_point_limit"]` conta
cosa è rimasto; 0 tiene tutto). `ba_global_ratio` e `ba_global_refinements` diradano le compensazioni
globali del mapper incrementale, che per impostazione compensa l'intero blocco ogni volta che cresce del
10 % con fino a 5 raffinamenti ciascuna (`meta["sfm"]["ba_schedule"]`): su un blocco di mille foto è la
gran parte del tempo di allineamento. `mapper="hierarchical"` è la pipeline gerarchica di COLMAP:
gruppi di foto allineati sui core, poi uniti.

### L'allineamento nativo

`align_cameras(engine="native")` (o `PPG_ENGINE=native`) allinea le foto con il mapper globale del motore
nativo (`engine.native_map`, `ppg_core` API 19) al posto di quello di COLMAP: legge le camere, i punti chiave e
le coppie verificate di `database.db` (qualunque motore le abbia abbinate), costruisce il grafo delle viste,
media le rotazioni, stabilisce le tracce (`tiepoint_limit / 4` per foto, almeno 500, come il mapper globale
classico), posiziona le camere - sul GPS delle foto quando almeno tre ce l'hanno, sugli stessi assi metrici
meno un offset tondo dei prior di posa del motore classico, partendo da quelle posizioni (i soli raggi solo come
ripiego di una partenza che non supera il suo controllo); sistema `gnss` quando le posizioni orientano il
blocco, `similarity` quando si spargono troppo poco per la loro accuratezza e lo collocano soltanto, `free`
senza di esse - e compensa il blocco a turni (focale e distorsione radiale libere dal secondo, solo dove il
blocco le determina: una camera la cui focale ha uno scarto a posteriori marginale (con liberi tutti i termini
che l'ultimo turno libera: anche fx e fy, il punto principale e i termini di decentramento dove quel turno
allarga la camera a OPENCV) sopra lo 0,5 % dopo il primo turno - un blocco nadirale piatto, che non distingue
la focale dalla quota - tiene ferma la focale, con il punto principale e i termini di decentramento, e i suoi
termini radiali sono giudicati con la focale ferma: liberi dove lo scarto dello spostamento che causano
all'angolo della foto è al più 0,5 px, fermi sopra; un turno libero che sposta la focale di più del 20 %, o
l'angolo di più di un quarto della semidiagonale con i termini radiali, viene ripetuto con essi fermi;
`report["focal_sd"]`, `report["intrinsics_held"]` (la focale ferma), `report["radial_sd"]`,
`report["radial_held"]` e le note lo dicono; i termini radiali liberati con la focale ferma sono provvisori,
`meta["sfm"]["native_mapper"]["radial_provisional"]`, giudicati di nuovo dall'ottimizzazione delle camere). Dopo i
turni ogni traccia di tre foto o più viene triangolata di nuovo e il blocco compensato ancora una volta con tutte, filtrato prima e dopo in pixel come filtra la
ritriangolazione di COLMAP (un'osservazione a più di 4 px, un punto i cui raggi si incontrano a meno di 1,5
gradi: le opzioni `final_max_reprojection_px` e `final_min_triangulation_deg` del mapper, i valori predefiniti
C++ del mapper incrementale di COLMAP); una camera i cui termini radiali sono rimasti fermi viene provata dopo
una correzione radiale adattata ai suoi errori (nulla viene riscritto), a 4 px o a quattro sigma robusti degli
errori corretti, il maggiore dei due. Il modello viene
scritto nel formato di COLMAP e l'allineamento prosegue come con i mapper classici. `auto`, il predefinito,
è l'allineamento nativo da quando ha superato il suo collaudo (nove blocchi reali, 2026-11-25) quando il mapper
che `auto` sceglie per il chunk è quello globale, con la catena classica dietro come sotto; `engine="classic"`
mantiene l'allineamento classico.

Ciò che il mapper nativo non fa resta classico, con il motivo nel log e in
`meta["engine"]["align_cameras"]["fallback"]` (con `auto` l'allineamento classico è allora la scelta del
programma, senza ripiego registrato): il core nativo assente o più vecchio dell'API 19
(un core più vecchio porta il mapper che non ha superato il collaudo dell'allineamento)
(`the native core with the mapper (API 19) is not installed`), `PPG_NATIVE=0`, il mapper `incremental` o
`hierarchical` richiesto, foto aggiunte a un allineamento (`reset=False`), rig a 360 gradi, calibrazioni tenute
fisse, un modello di camera che non conosce (uno fisheye).

Il blocco viene giudicato come quello globale classico: subito dopo le rotazioni (deve collocare il 90 % delle
foto), subito dopo il posizionamento (le sue camere devono stare sul GPS delle foto,
`meta["sfm"]["global_check"]`) e sul modello scritto (errore di riproiezione mediano al più 2 px, almeno metà
delle osservazioni tenute). Un blocco che non passa, o un errore del mapper, passa l'allineamento alla catena
classica, che allinea con le sue regole (il mapper richiesto, `auto` compreso: quello globale con il suo
controllo, quello incrementale quando viene rifiutato); `meta["sfm"]["native_fallback"]` e il registro del
motore tengono il motivo (`placed 24 of 48 photos`, `built a block whose cameras miss the GPS of the photos by
99 m`, `native mapper failed: ...`). Un annullamento e un disco pieno fermano il passo e lasciano il modello e il
database com'erano.

`meta["sfm"]["native_mapper"]` riporta ogni fase in numeri e parole (mai un nome di foto o un percorso):
`input`, `view_graph`, `rotations`, `tracks`, `position` (con `frame`, `placed`, `positions`, `crs`,
`offset`), `refine` (i turni), `report` (il rapporto intero del mapper: `median_reprojection_px`,
`tracks_kept_share`, `sigma_h`, `sigma_v`, gli scarti dei voli...). `meta["timings"]["align_cameras"]` ha le
fasi `view_graph` (lettura del database compresa), `rotation_averaging`, `track_establishment`,
`global_positioning`, `bundle_adjustment` e `write`. Per le prove: `PPG_NATIVE_TRACKS_PER_PHOTO` (le tracce
tenute per foto) e `PPG_NATIVE_FINAL_ALL_TRACKS=0` (niente ultimo turno con tutte le tracce).

### Ottimizzazione delle camere

Con 3 o più punti di controllo (marker con un riferimento abilitato, non punti di verifica) a una
compensazione libera ne segue una in cui i marker sono punti fissi alle loro coordinate di
riferimento, osservati nelle foto (ogni misura pesa `marker_weight` osservazioni di punti di legame):
il blocco si piega per adattarsi a loro, cosa che una similarità da sola non può fare. I punti fissi si
raggiungono per continuazione: spostati a passi da dove il blocco li vede fino ai loro riferimenti, con
una compensazione a ogni passo, così che nessun passo parta lontano dalla sua soluzione (una sola
compensazione con i punti fissati a metri di distanza diverge, con la calibrazione che scappa; sulle
997 foto di Tell Tuqan i target partono a 1,8 m e vengono raggiunti in 20 passi). Sui blocchi grandi
(più di 2,5 milioni di osservazioni) i passi girano su una copia con le tracce più forti, ogni foto
con la sua quota; poi le pose tornano al blocco intero, ogni punto di legame viene triangolato di
nuovo, i punti che non tornano più vengono scartati e una compensazione di tutto chiude. Le barre di
scala di controllo (2 o più, o insieme a punti di controllo) entrano allo stesso modo: i loro marker
sono fissati a `engine.sfm.bar_anchors` (vedi *Barre di scala*).
`meta["sfm"]["optimize"]` riporta `control_points`, `scale_bars`, `steps` e l'RMSE di punti e barre di
controllo e di verifica prima e dopo (`ppg optimize`).

Senza punti fissi `gnss="auto"` (il predefinito) tiene il blocco alle posizioni GNSS accurate delle
foto (accuratezza orizzontale media entro `engine.sfm.GNSS_PRIOR_MAX_M`, 0,5 m: fix, float, PPK),
sparse su tutto il blocco: il pose-prior adjuster di COLMAP, ogni posizione con la sua covarianza
portata nel sistema interno, la focale dell'allineamento tenuta ferma (foto che guardano in basso da
una sola quota non la distinguono dalla distanza dal suolo). I punti fissi sono
`engine.sfm.fixed_points_hold(chunk, use_markers)`, l'unica regola dei due motori e del dialogo;
`engine.sfm.gnss_hold(chunk)` dice che cosa faranno le posizioni. `report["gnss"]` dice quante foto
hanno tenuto il blocco, con la `termination` della soluzione e se è `usable` (una soluzione che non lo è
non tiene nulla), `report["focal_held"]` perché la focale dell'allineamento è rimasta quella (`"the camera
positions hold the block"`; con la nostra compensazione anche `"no references: the focal length cannot be
told from the depth"`, sotto), None quando è stata rifinita; `gnss="off"`
lascia fuori le posizioni. Una rete di sicurezza per ogni motore: quando le camere finiscono più lontane
dalle loro posizioni accurate di 3 volte lo scarto di prima e di 0,3 m più di quello (scarto quadratico
medio; dopo la similarità che meglio colloca il blocco quando l'ottimizzazione calcola una nuova
georeferenziazione; ogni posizione meno il bias del suo volo dopo la nostra compensazione con
`gnss="bias"`), l'ottimizzazione viene annullata: piegava il blocco, o le posizioni non concordano con i
punti di controllo (per tenerla, disattivare i riferimenti delle camere). Si rimette l'allineamento di
prima, modello su disco compreso, e il resoconto descrive quello (`reprojection_error`, `reverted`,
`camera_offsets`; l'ottimizzazione annullata in `undone`). L'allineamento torna anche quando
l'ottimizzazione si ferma per un errore o viene annullata a mano, con il resoconto dell'ottimizzazione di prima
(nessuno quando non c'era).

Ogni gruppo di intrinseci di una camera viene rifinito solo dove il blocco lo determina
(`hold_undetermined=True`, il predefinito, con entrambi i motori: la regola dei giri dell'allineamento nativo,
sopra, presa gruppo per gruppo e su una sola scala). Prima della prima compensazione si prendono gli scarti
quadratici medi marginali a posteriori dalla covarianza della compensazione all'allineamento - con liberi insieme
tutti gli intrinseci che le opzioni liberano (la distorsione, il punto principale con `fit_principal_point`), i
punti di controllo, le barre e le posizioni che entrano nella compensazione con la loro accuratezza, scalata con
il fattore di varianza dei punti di legame (`engine.bundle.judge_intrinsics`, sul core nativo, `ppg_core` API
18). La focale viene giudicata per prima: quella il cui scarto relativo supera lo 0,5 % (`bundle.FOCAL_SD_HOLD`)
resta ferma. Foto nadirali su terreno piatto non distinguono la focale dalla quota di volo, qualunque cosa dicano
i punti di controllo su quel terreno, e una compensazione che lì la rifinisce scivola lungo quello scambio (un
anello volato una volta su terreno piatto, ottimizzato su sei target: focale dieci volte più lunga, camere 131 m
più in alto, target di verifica fuori di 0,6 m).

Non resta nemmeno dove l'ha lasciata l'allineamento. Un allineamento che rifinisce la focale di un blocco così la
lascia in un punto qualunque dello stesso scambio (il mapper di COLMAP su quell'anello: da 750 a 3900 px per un
obiettivo da 1000, ogni volta altrove; tenuta lì, i target di verifica erano fuori da 20 a 230 mm). Resta ferma
tra quella stima e il valore dell'obiettivo - la focale che dichiarano le foto (il loro EXIF, tenuto con il
sensore a parte dai parametri che un allineamento sovrascrive: `Sensor.focal_prior`, `sfm.lens_prior`) -,
ciascuno pesato con l'inverso della sua varianza (`sfm.lens_target`): la stima ha lo scarto marginale appena
misurato, il valore dell'obiettivo il 2 % di se stesso (`sfm.LENS_PRIOR_SD`: le focali dell'EXIF sono
arrotondate, e i fattori di crop variano). Un blocco che della focale non sa quasi nulla finisce sul valore
dell'obiettivo: quell'anello, le cui stime hanno uno scarto dal 6 al 22 % di se stesse, finisce entro il 2 % (da
996 a 1018 px). Uno che la determina quasi resta vicino alla propria stima: una griglia appena inclinata, che
conosce la focale allo 0,6 %, fa un decimo della strada verso un valore delle foto più lungo del 3 % (2,5 px su
30). L'ottimizzazione prima porta la focale a quel valore a passi di un decimo al massimo, compensando di nuovo
il blocco a ogni passo con la calibrazione ferma e portata con sé (i termini radiali vanno con il quadrato della
focale, le camere con la loro distanza da ciò che vedono); il blocco così portato sostituisce l'allineamento, la
calibrazione viene giudicata di nuovo da lì, e `report["intrinsics"]["lens_prior"]` dice che cosa è stato
pesato, per sensore: `estimate` e il suo `sd` (relativo), `prior` e `prior_sd`, `target`, `steps`. Il sensore
ricorda dove è stata messa la sua focale (`Sensor.focal_target`), e un'ottimizzazione che la trova lì la lascia:
non è più una stima del blocco, e pesata di nuovo con il valore dell'obiettivo gli si avvicinerebbe a ogni
corsa. Ogni corsa della catena classica su quell'anello finisce allora entro 2 mm sui target di controllo e 5 mm
su quelli di verifica; le sue camere finiscono lontane dalla quota vera quanto il valore scelto lo è dalla
focale vera (dallo 0,1 all'1,8 %: da 1 a 27 cm su quell'anello), che è quello che costa dare ascolto alla stima
di un blocco così. Un blocco il cui errore di riproiezione finirebbe una volta e mezza più grande non segue e
resta com'era, con una nota. Una focale che era stata ipotizzata, o data a mano, non ha un valore
dell'obiettivo: resta dove l'ha lasciata l'allineamento.

Poi i termini tangenziali, il punto principale (quando è stato chiesto) e i termini radiali, ciascuno per quello
che sposta nella foto: un gruppo resta fermo quando lo scarto marginale dello spostamento che causa all'angolo
della foto supera mezzo pixel (`bundle.GROUP_SD_HOLD_PX`). Ogni gruppo viene giudicato nella compensazione come la
lasciano i gruppi già tenuti: la covarianza viene ripresa senza ciò che è stato tenuto. L'ordine è fisso - la
focale per prima, con tutti gli altri gruppi liberi, come la giudica l'allineamento nativo; poi da ciò che serve
meno a un obiettivo vero a ciò che gli serve di più: i termini tangenziali, vicini a zero nella maggior parte
degli obiettivi, il punto principale, vicino al centro della foto, i termini radiali per ultimi. Di due gruppi
che si scambiano tra loro si rinuncia al primo, e il secondo, giudicato senza di lui, può restare libero - anche
dove il primo da solo era passato: un gruppo successivo che non passa viene giudicato di nuovo senza i gruppi
precedenti ancora liberi (prima i termini tangenziali), e dove allora passa sono loro a restare fermi al suo
posto. Alla focale si rinuncia così solo per i termini radiali, quando nient'altro basta: è la prima per quello
che un blocco piatto non sa distinguere, non perché un obiettivo ne possa fare a meno (una griglia appena
inclinata: la focale passa allo 0,4 %, i termini tangenziali con lei libera no, 0,57 px; restano fermi loro, e
la focale viene rifinita).

I termini radiali che passano vengono percorsi lungo la loro valle prima di essere liberati (il percorso radiale;
non la valle della focale dell'allineamento nativo, né il percorso di una focale verso il valore dell'obiettivo
descritto sopra). Su un blocco piatto si scambiano con una flessione del blocco, e solo al secondo ordine, così la
covarianza presa a termini radiali lontani dall'obiettivo vero - con il blocco piegato per adattarsi a loro - li
trova determinati proprio per quella flessione (l'anello debole: da 0,4 a 0,5 px all'angolo, per stime da 1,6 a
2,2 px lontane dall'obiettivo vero su cinque rese; un anello numerico di solo rumore bianco: 5,9 px all'obiettivo
vero, 0,35 px a 2 px da lì). Il blocco viene compensato con loro liberi, poi il primo termine radiale viene
spostato in modo che l'angolo della foto si muova di mezzo pixel alla volta (`bundle.RADIAL_WALK_STEP_PX`, fino a 3
px per parte; gli altri termini radiali restano dove li ha messi quella compensazione), il blocco compensato con i
termini radiali tenuti lì e la loro covarianza ripresa, finché le osservazioni lo consentono (il chi quadro al
massimo 9 sopra l'ottimo, `bundle.RADIAL_WALK_CHI2`). Dove lo scarto più grande incontrato supera di oltre la metà
quello alla stima (`bundle.RADIAL_WALK_FACTOR`) i termini radiali vengono giudicati con quello: un rivelatore di
una direzione debole più che uno scarto marginale, che sbaglia verso il tenerli fermi. La nota dà entrambi i
valori (`radial held: undetermined along its valley, sd 1.33 px at the image corner (0.49 px at the estimate)`) e
il resoconto li conserva (`radial_sd`, `radial_sd_plain`) con i passi di ogni percorso e perché si è fermato
(`radial_walk`; un percorso la cui compensazione non converge lo dice lì e nel log). Vengono percorsi solo i
termini radiali tra 0,1 px (`bundle.RADIAL_WALK_FLOOR_PX`: sotto, il primo passo è comunque respinto dal chi
quadro) e la soglia: un blocco ben determinato non paga nulla, uno vicino alla soglia paga una compensazione e fino
a 12 brevi per camera, annunciate nell'avanzamento e interrotte da un annullamento. Un anello convergente vicino
alla soglia (0,37 px) tiene il suo valore lungo il percorso (al massimo 0,39 px). L'anello debole tiene allora i
termini radiali dove li ha messi l'allineamento nativo (1,3 px lungo la valle con la formulazione di COLMAP, 2,4
px con la nostra; l'errore vero di k1 sulle cinque rese si sparge di 1,8 px all'angolo), k1 entro 0,006 da quello
vero, i target di controllo a 1 mm e quelli di verifica a 5 mm. L'allineamento nativo li libera ancora su un
blocco così (0,26 px, il suo giudizio, preso dopo il suo primo turno con i termini radiali ai valori di partenza,
senza percorso), e il record dell'allineamento tiene quella liberazione come provvisoria
(`meta["sfm"]["native_mapper"]["radial_provisional"]`, `[camera, sd]`,
solo quando ce n'è una; il log lo dice): è questa ottimizzazione a
giudicarli. Liberarli lì resta giusto: tenuti a zero lasciano i target di verifica a 17 mm, e la stima libera è
quella che i punti di legame preferiscono (la lente vera sta circa 10 sopra di essa nel chi quadro sulle due rese
percorse). Tenere il k1 dell'anello debole alla lente vera invece che alla stima non cambia nessuno dei due errori
oltre la dispersione delle rese (verifica 4,6 contro 4,9 mm, controllo 1,8 contro 1,6 mm, media di cinque), un
centro della valle sposta k1 da 0,1 a 0,5 px all'angolo senza guadagno misurabile, e un vincolo verso zero lo tira
dalla parte sbagliata. Un ordine secondo quanto ogni gruppo supera il suo limite,
provato prima del percorso lungo la valle, rinunciava ai termini radiali al posto di quelli tangenziali della
nostra formulazione (3,1 px finché quelli sono liberi) e lasciava i target di verifica a 17 mm.
Foto oblique intorno a un rilievo determinano ogni gruppo (la trincea sintetica: 0,02 % e 0,05 px), e l'intera
calibrazione viene rifinita come prima. Un gruppo che non ha affatto una covarianza (una matrice normale che non
si può invertire) resta fermo senza essere stato giudicato: la sua nota lo dice con parole sue (`not judged, the
block gave no covariance`) e nel log c'è un avviso. Una focale tenuta così resta alla stima dell'allineamento:
nessuna deviazione standard non è un verdetto che il blocco non la conosca, e nulla viene pesato contro il valore
dell'obiettivo (`kept at the alignment's estimate, not moved towards the lens prior`). Un caso è comunque un
verdetto: su un blocco che nulla colloca, la cui focale viene interrogata a parte lasciandola libera, una matrice
normale che si inverte con la focale ferma (ogni gruppo giudicato dal controllo ha il suo scarto) e fallisce
appena è libera viene interrogata di nuovo con libera solo quella focale - ferma ogni altra intrinseca di ogni
camera, con le pose e i punti di legame (`sfm._confirmed_focals`). Un pivot non positivo lì dice che la focale non
ha limite - singolare fino agli ultimi bit, cosa che una piattaforma fattorizza con uno scarto centinaia di volte
la focale e un'altra no (la griglia nadirale dei test: macOS e il runner Windows di GitHub): va proprio sul valore
dell'obiettivo, con `sd` None in `lens_prior` e una nota che nomina il pivot (`the block holding nothing of its
estimate ... singular with only its focal length free`). Dove quella domanda si inverte decide il suo scarto:
sopra lo 0,5 % - uno scarto condizionato, mai maggiore di quello marginale, già oltre la soglia di una focale che
il blocco non determina (il runner Windows di GitHub su quella griglia: 6,65 %, con i termini radiali fermi) - la
focale è anch'essa senza limite e va proprio sul valore dell'obiettivo (`the block does not determine it: sd ...
with only its focal length free`), dove arriva macOS con il suo scarto di 570 volte; sotto, il fallimento veniva
dagli altri gruppi e la focale resta alla stima dell'allineamento, con l'avviso. Due focali singolari solo insieme - due
sensori sulla stessa griglia piatta di cui il blocco determina il rapporto ma non la scala comune - si invertono
ciascuna da sola con uno scarto piccolo, ed entrambe restano alla stima.

Su una griglia nadirale su terreno piatto i termini radiali si scambiano con una cupola del blocco - il centro
più alto o più basso dei bordi -, che i punti di controllo agli angoli non vedono: una cupola passa per tutti
(una griglia sintetica di 40 foto: 3,2 px). Lì restano fermi anche i termini radiali, e un punto nel mezzo di
quella griglia finisce a 3 mm - da 4 a 6 cm rifinendo i termini radiali, da 11 a 28 cm rifinendo tutto. La regola
impedisce all'ottimizzazione di piegare un blocco così; non può raddrizzarne uno che l'allineamento ha già
piegato: un punto di controllo nel mezzo del blocco, o almeno un punto di verifica lì, è ciò che mostra una
cupola.

Una guardia sorveglia ciò che è stato rifinito (`bundle.runaways`): una focale spostata di più del 20 % dal suo
valore di partenza (`bundle.FOCAL_MOVE_HOLD`), o un primo termine radiale cambiato di più di 0,5
(`bundle.K1_MOVE_HOLD`), fa ripartire l'ottimizzazione dall'inizio con la focale, o i termini radiali, tenuti. La
compensazione di COLMAP rifinisce un gruppo per tutte le camere o per nessuna, e la distorsione tutta o per
niente: con più sensori, ciò che è tenuto per uno lo è per tutti, e ciascun tipo di termine di distorsione porta
con sé l'altro (la nostra compensazione tiene ogni gruppo sensore per sensore). `report["intrinsics"]` dice che
cosa è stato giudicato, in numeri e con la chiave di ogni sensore: `checked`, `variance_factor`, `focal_sd`
(relativo), `tangential_sd`, `principal_point_sd` e `radial_sd` (pixel all'angolo della foto; ciascuno una lista
di `[sensore, scarto]`), `held` (i sensori tenuti, per gruppo: `focal`, `tangential`, `principal_point`,
`radial`), `notes` (`sensor 0: focal held: undetermined, sd 11.42 %`, `sensor 0: radial held: undetermined, sd
3.16 px at the image corner`), e `reason` quando non è stato chiesto nulla - nessun intrinseco da rifinire (una
calibrazione fissa), rig a 360 gradi, o un core che non può dare la covarianza (assente, più vecchio dell'API 18,
`PPG_NATIVE=0`, un modello di camera che non conosce): la calibrazione viene allora rifinita come prima e il log
lo dice una volta. Dove la regola tiene una focale, `report["focal_held"]` vale `"the block does not determine
the focal length"`. `hold_undetermined=False` (`ppg optimize --free-undetermined`, l'ultima spunta della
finestra) rifinisce ogni calibrazione come dicono le altre opzioni, qualunque cosa determini il blocco, e non
sorveglia nulla.

Un'ottimizzazione che niente tiene nel suo sistema (nessun punto fisso, posizioni non abbastanza
accurate da tenere il blocco: il GPS di un drone) lascia che la compensazione fissi a modo suo il
riferimento del blocco, e può scalare, ruotare e spostare tutto il blocco nel sistema interno (sette volte
più grande su un blocco vero, con scipy e con il risolutore nativo). La georeferenziazione lo segue: la
trasformazione del chunk viene composta con la similitudine che riporta i centri delle camere compensati
su quelli di prima, così le camere restano dov'erano nel CRS qualunque cosa abbia collocato il chunk
(riferimenti, legami, una trasformazione messa a mano), e i disegni liberi con loro;
`report["internal_frame"]` dice di quanto si è mosso il sistema (`scale`, `rotation_deg`, `shift`,
`residual_m`: ciò che la compensazione ha cambiato nella forma del blocco, `followed`: oltre 1e-6 di scala, rotazione o spostamento rispetto al blocco). I raster nel sistema di coordinate (DEM, ortofoto, ...) non si sono mossi: quelli aggiornati prima ricevono il timbro della nuova trasformazione e restano aggiornati; la nuvola densa e il modello, scritti nel sistema interno, sono segnati in `chunk.meta["frame_moved"]` e detti nel log finché non vengono ricostruiti dall'allineamento di adesso (le modifiche sul posto tengono il segno; un modello fatto da una nuvola densa ancora segnata resta segnato). Un'ottimizzazione annullata dalla rete di sicurezza rimette tutto com'era. Non si fa niente
quando la compensazione ha stimato da sé la georeferenziazione, quando le posizioni GNSS hanno tenuto il
blocco, o su un chunk senza georeferenziazione.

`engine="auto"` è il predefinito: la formulazione che sceglie il programma, `engine.sfm.OPTIMIZE_AUTO_ENGINE`
- quella di COLMAP finché le misure su blocchi grandi non dicono altro (il progetto del motore nativo, 7.4);
il risolutore nativo è già il predefinito sotto `"ppg"` - con i limiti di quella che è;
`report["engine_choice"]` registra il motore chiesto e quello usato (`ppg optimize --engine
auto|colmap|ppg`, il *Motore* della finestra).

`engine="ppg"` usa invece la nostra compensazione (sotto), con `gnss="plain"` o `"bias"` (entrambe
lasciano la focale alla compensazione, che la rifinisce dove il blocco la determina; `"auto"` vale `"plain"`
con la focale tenuta quando le posizioni possono tenere il
blocco e nessun punto fisso lo tiene, altrimenti `"off"`), `rolling_shutter=True` e `solver="auto"`,
`"native"` o `"scipy"` (sotto; un'opzione della nostra compensazione: con `engine="colmap"` qualsiasi
parola diversa da `"auto"` viene rifiutata prima di ogni lavoro). Su un blocco che nulla colloca - meno di
tre punti di controllo e meno di tre posizioni delle camere nella compensazione: nessun riferimento, o solo
barre di scala - la focale resta ferma qualunque cosa sia stato chiesto, e `report["focal_held"]` dice
perché: foto di un terreno piano prese da una sola quota non distinguono la focale dalla profondità, le due
scalano insieme allo stesso costo, e il risolutore nativo, un metodo di Newton, percorre quella valle (la
prima foto e la più lontana da essa tengono posto e dimensione di un blocco così; `bundle.Problem.absolute`
dice se i riferimenti lo collocano). `report["solver"]` dice quale
risolutore ha girato: `requested`, `used`, `fallback` (perché quello nativo non ha girato benché
richiesto), i `seconds` della soluzione, `linear_solver`; il resoconto di elaborazione stampa una riga
*Risolutore* quando ha girato quello nativo o quando scipy ne ha preso il posto, con il motivo
(`ppg optimize --engine ppg --solver native`).

Con tre o più punti di controllo (e senza posizioni GNSS né rolling shutter nella compensazione) la nostra
compensazione li rispetta dove i dati lo consentono (`bundle.adjust_to_references`). I punti di legame pesano
come misure indipendenti di un pixel ciascuna, e un blocco ne ha milioni contro una manciata di coordinate: su
una strisciata lunga che si piega tra i punti di controllo li mettono in minoranza. Il blocco viene compensato
prima con i pesi dichiarati; se i punti di controllo ne restano più lontani di quanto lo sarebbero punti
corretti - lo scarto, cioè i loro residui rapportati all'accuratezza e a quanto i clic lasciano incerto,
confrontato con il chi quadrato a 3n - 7 gradi di libertà -, il sigma dei punti di legame viene aumentato di un
fattore finché non lo sono più. Con delle cautele: un punto di controllo in disaccordo sia con il blocco sia con
gli altri è un *sospetto*, nominato ed escluso dalla compensazione. Un sospetto ha due letture: le sue coordinate
o le sue misure nelle foto sono sbagliate (va corretto o disattivato, poi si ottimizza di nuovo), oppure è
giusto e il blocco è davvero deformato dove solo lui lo vede (si ottimizza di nuovo con `keep_controls=True`,
`--keep-controls`, *Tieni tutti i punti di controllo*: nessuno viene allora escluso); la georeferenziazione lo
usa ancora. I punti di controllo si controllano a vicenda solo se sono ridondanti: con meno di cinque non si
cerca alcun sospetto e i punti di legame non vengono mai allentati; dove i dati non dicono quale di più punti
sia sbagliato (un angolo troppo alto equivale all'angolo opposto troppo basso), o dove escludendo un sospetto
ne resterebbero meno di cinque, quei punti sono *dubbi*: nominati, restano tutti nella compensazione, niente
viene allentato e il blocco non viene giudicato. Le foto non possono spostarsi più di tre volte quanto i punti
di controllo erano lontani (coordinate peggiori dell'accuratezza dichiarata - il predefinito è 5 mm -
piegherebbero altrimenti il blocco); il fattore non supera mai 100, e se il percorso finisce con i punti di controllo ancora non rispettati - a quel limite, al limite sullo
spostamento, o dove allentare non avvicina più il blocco - il blocco resta quello dei pesi dichiarati, a meno
che l'ultimo blocco allentato entro i limiti sia entro 1,25 volte la soglia (lontano da lì nessun peso spiega
punti di controllo così: le coordinate sono peggiori del dichiarato). `keep_controls` non cambia nessuno di
questi limiti, e la compensazione di COLMAP lo rifiuta. `report["references"]` dice che cosa è
stato fatto: `factor`, `honoured` (None: non giudicati), `reason` (`shift`, `cap`, `stalled`, `unchecked` - meno
di cinque - quando i punti di controllo non sono rispettati; `doubt`, `gnss`, `rolling_shutter`,
`few_controls` quando non sono stati giudicati), `judged` (su quanti punti di controllo), `misfit_before`,
`misfit_after`, `expected`, `bound`, `suspects`, `suspect_labels`, `doubtful`, `doubtful_labels`,
`keep_controls`, `controls` (per punto `key`, `label`, `clicks`, `error_m`, `ratio`, `suspect`, `doubtful`),
`shift_m`, `shift_allowed_m`, `focal_change`, `click_sigma`,
`stages`. Con un fattore maggiore di 1 gli errori dei punti di controllo sono l'obiettivo della compensazione,
non una misura della sua accuratezza: lo sono i punti di verifica. Il riepilogo dell'ottimizzazione e la riga
*Punti di controllo nella compensazione* del rapporto di elaborazione dicono lo stesso. `bundle.adjust(...,
function_tolerance=)` fissa la diminuzione relativa del costo che chiude una compensazione.

### La nostra compensazione

`engine.bundle.problem_from_chunk(chunk, rec, use_markers, gnss, rolling_shutter)`,
`bundle.adjust(problem, solver="auto")` e `bundle.write_back(...)`: il problema (`bundle.Problem`)
risolto da uno di due risolutori. I minimi quadrati sparsi a regione di fiducia di scipy sono il
riferimento (`solver="scipy"`; lo jacobiano per differenze finite raggruppate secondo la struttura: un
residuo dipende da una foto, un punto, una camera; proiezione con i modelli di camera di COLMAP). Il
risolutore nativo del nucleo (`solver="native"`, `ppg_core` API 12) è lo stesso problema in Rust:
Levenberg-Marquardt sul sistema delle camere ridotto con il complemento di Schur, jacobiani analitici,
una loss robusta (`loss="huber"` o `"cauchy"` con `loss_scale`) sui punti di legame; prende i sei
modelli di camera del motore nativo (SIMPLE_PINHOLE, PINHOLE, SIMPLE_RADIAL, RADIAL, OPENCV,
FULL_OPENCV) e nessun rig. `solver="auto"` è il risolutore nativo da quando ha superato la sua
verifica (`bundle.NATIVE_BY_DEFAULT`; prima era scipy, e `PPG_ENGINE=native` continua a chiederlo per
nome). Dove il risolutore nativo non
può girare - nucleo assente o più vecchio dell'API 12, spento da `PPG_NATIVE=0`, un altro modello di
camera - scipy compensa il blocco, `Result.fallback` dice perché e il log ha una riga: mai un errore
(una loss robusta viene allora lasciata cadere su un blocco con riferimenti, e il motivo lo dice).
`bundle.Result` porta il blocco compensato e com'è andata la soluzione: `cost`, `gradient_max`,
`solver`, `fallback`, `seconds`, `linear_solver` (`dense`, `sparse`, `pcg`), `termination`;
`bundle.evaluate(problem)` dà residui, gradiente e jacobiano di un problema con il motore nativo,
`bundle.problem_at(problem, result)` un problema che parte dove un risultato è finito,
`bundle.intrinsics_covariance(problem)` la covarianza degli intrinseci liberi delle camere ai parametri del
problema (il blocco dell'inversa della matrice normale alle loro colonne, dal sistema ridotto; `ppg_core` API 18)
e `bundle.judge_intrinsics(problem)` lo scarto marginale di ogni gruppo di intrinseci di ogni camera - la focale
(relativo), i termini tangenziali, il punto principale e i termini radiali (quello che ciascuno sposta all'angolo
della foto, in pixel) - con i gruppi da tenere, scalato con il fattore di varianza dei punti di legame
(`bundle.tie_variance_factor`): ciò con cui l'ottimizzazione delle camere giudica un blocco. Sui
problemi sintetici di `testing.bundle_problems` (uno per tipo di residuo e per modello di camera) il risolutore
nativo raggiunge l'ottimo di scipy - un costo non superiore a quello di scipy, i parametri entro un
decimo della loro deviazione standard - in poche iterazioni dove scipy fa un centinaio di valutazioni.

Punti di controllo tirati
verso il loro riferimento secondo la loro accuratezza (non fissi), barre di scala di controllo come
distanze tra i loro marker, posizioni GNSS delle foto con un bias per volo (`bundle.flights`: per
sensore, un nuovo volo dopo 20 minuti senza foto), rolling shutter (una velocità lineare e una
angolare per foto, l'istante di un'osservazione dalla sua riga; un prior debole verso una camera ferma,
grande quanto 2 pixel di spostamento alla profondità della foto: sulle foto con otturatore globale le
velocità restano vicine a zero). Rapporto: `gnss_bias` (per volo, nel CRS), `rolling_shutter_m`. I rig
(facce delle foto a 360 gradi) vengono rifiutati: la compensazione di COLMAP li tiene.

### Pagine della texture

Una texture più grande di `page_size` viene divisa in pagine come in Metashape (`model_texture.jpg`,
`model_texture_1.jpg`...; commenti `TextureFile` e il `texnumber` di ogni faccia in `model.ply`,
come li legge MeshLab): la mappatura generica mette su ogni pagina gruppi di facce vicine, la
mappatura ortofoto un tassello della pianta (le facce ripide su pagine a parte).
`engine.texturing.texture_pages(chunk)` elenca le pagine; le esportazioni scrivono un materiale per
pagina (OBJ), le pagine e il `texnumber` (PLY), una mesh per pagina (GLB); la vista 3D le mostra una
accanto all'altra in un'unica immagine ridotta (`display_texture`); versioni, annulla, patch della
texture e l'importazione da Metashape (pagine e `texnumber` di `mesh.ply`) portano con sé ogni pagina.

### Mesh dalle mappe di profondità

`chunk.build_model(source="depth_maps", surface="arbitrary", face_count="medium", voxel_size=None,
vertex_colors=True)` costruisce la mesh direttamente dalle mappe di profondità di `build_depth_maps()`,
senza la nuvola densa (come *dati di origine: mappe di profondità*). Le mappe di profondità vengono
fuse in un campo di distanza con segno troncato (TSDF in un `VoxelBlockGrid` di Open3D: si conservano
solo i blocchi vicini alla superficie) e la superficie viene estratta con i marching cubes, con i
colori dei vertici mediati dalle foto. Un voxel conta quando lo vedono tante mappe di profondità
quante ne vuole la fusione della nuvola densa per la modalità di filtro (3 per `moderate`, 2 per
`mild`/`none`); i pezzi più piccoli dell'1 % del più grande vengono scartati. La mesh viene decimata a
`face_count` (`high`/`medium`/`low` = 1/5, 1/15, 1/45 dei punti che le mappe di profondità danno alla
loro risoluzione, oppure un numero) e salvata come `model.ply` come la mesh Poisson, così texture,
DEM, ortofoto e sezioni funzionano come prima; `surface="height_field"` ritriangola la superficie fusa
in 2,5D. `voxel_size` è in unità del chunk (metri una volta georeferenziato): per impostazione
predefinita il doppio di un pixel di mappa di profondità sulla superficie, alzato (con un avviso)
quando la superficie richiederebbe più di un quarto della memoria. La fusione gira in un processo
figlio (un crash non chiude il programma; avanzamento e annullamento funzionano come sempre) e ha
bisogno di mappe di profondità del backend `cpu`, `patchmatch` o `colmap` (OpenMVS tiene il suo
formato). `engine.tsdf.fuse_depth_maps(chunk, voxel_size=, min_views=, colors=, memory_gb=)`
restituisce la superficie fusa (`FusedMesh`, sistema interno) senza salvarla. Sulla trincea sintetica
dei test (mappe di profondità a qualità `high`) impiega circa 4 s ed è più vicina alla superficie vera
della mesh Poisson della nuvola densa: distanza mediana 0,9 mm, 90° percentile 2,2 mm (Poisson 1,0 e
2,8 mm). CLI: `ppg mesh project.ppg --source depth_maps [--voxel-size 0.005]`.

### Campo di altezze

`chunk.build_model(surface="height_field", fill_holes=None)` triangola i punti in pianta (Delaunay, una quota
per posto: terreno, pavimenti, il fondo di una trincea) e toglie le facce che scavalcano più di quanto i punti
intorno permettono. Il limite è locale: un lato resta quando è più corto di 4 volte la spaziatura dei punti ai
suoi due estremi (la media delle due; la spaziatura di un punto è la distanza dal suo 8° vicino in pianta). Una
nuvola di densità non uniforme - densa dove molte foto si sovrappongono, più rada ai margini o su terreno scuro
e uniforme - dà quindi una superficie senza buchi dove è più rada, mentre le aree senza punti e le facce lunghe
attraverso il margine esterno sono ancora tagliate. (Fino alla 1.7.7 valeva un limite solo per tutta la nuvola,
4 volte il lato mediano: lo fissava la parte densa, e le parti più rade uscivano piene di buchi.)

`fill_holes` è il vuoto più largo, in metri, da chiudere: un buco rimasto si chiude con le facce della
triangolazione che lo coprono quando nessuna ha un lato più lungo di questo, cioè quando non si uniscono due
punti misurati più lontani. Quello che arriva al contorno della nuvola è l'esterno del rilievo e non si chiude
mai. Il valore predefinito è `None`, non si chiude niente: la superficie resta dove qualcosa è stato misurato, e
un buco dice che lì non lo è stato. Le facce che chiudono un buco sono interpolate tra i punti del suo bordo,
non misurate, e `chunk.meta["model"]` dice quanto: `fill_holes`, `holes_filled`, `holes_left` (buchi più larghi
del vuoto) e `interpolated_area` (metri quadrati in pianta). L'opzione vale solo per il campo di altezze (anche
dalle mappe di profondità e quando Poisson ripiega su di esso); la superficie arbitraria è già chiusa da
Poisson. Con `mapping="auto"` la texture di un campo di altezze usa la mappatura da ortofoto quando la
superficie guarda in gran parte il cielo, qualunque sia il numero di facce. CLI:
`ppg mesh project.ppg --surface height_field [--fill-holes 0.5]`; le stesse due opzioni in `ppg process`.

## Allineare e unire i chunk

I chunk si allineano separatamente (ciascuno nel suo sistema arbitrario), si portano in un unico
sistema, poi si uniscono, come con *Flusso di lavoro > Unire più chunk > Allinea chunk* e *Unisci chunk*. I chunk senza
marker, foto o superfici in comune si legano con punti scelti a mano: [legami fra chunk](gui/ties.md) (`ppg ties` qui
sotto).

| Chiamata | Descrizione |
| --- | --- |
| `doc.align_chunks(reference, chunks=None, method="markers", fix_scale=False, initial="auto", max_points=200_000, progress=None, check=False)` | porta `chunks` (oggetti Chunk, chiavi o etichette; predefinito: gli altri chunk abilitati) nel sistema mondo e nel CRS di `reference`; restituisce un rapporto; `check=True`: ogni chunk misurato sul riferimento una volta allineato (`distances` nella sua voce) |
| `engine.chunks.cloud_distances(reference, chunk, max_points=200_000, threshold=None, surface=None, doc=None)` | quanto distano i punti di `chunk` dalla superficie di `reference` (1.7.5): `median`, `nmad`, `p95` della distanza con segno sui punti che hanno il riferimento sopra o sotto, `overlap` (quota di tutti i punti entro `threshold`, predefinita tre spaziature dei punti del riferimento), `covered`, `points`, `what`, `placed` |
| `engine.chunks.DistanceSurface(reference, max_points=200_000)` | la superficie su cui misurare, tenuta per più chunk: `.distances(world_xyz)` -> distanze con segno (lungo la normale del punto più vicino, rivolta in alto; oltre il bordo la distanza dal punto più vicino) e `covered` |
| `engine.chunks.preview_points(chunk, max_points=200_000, kind="auto")` | al massimo `max_points` punti della nuvola densa, dei punti di legame o dei vertici del modello, a passo nel file mappato in memoria: xyz interni, colori, cosa sono |
| `engine.chunks.shown_in(chunk, internal_xyz, crs)` | punti interni di un chunk nel mondo di `crs` (PROJ fra due sistemi del mondo); `placed` False per un sistema locale con un sistema del mondo |
| `doc.merge_chunks(chunks, label=None, merge_markers=True, merge_tie_points=True, merge_point_clouds=True, merge_models=False, progress=None)` | nuovo chunk (etichetta predefinita `Merged chunk`) nel sistema del primo chunk; quelli di partenza restano; i legami fra chunk non passano al chunk unito: puntano ancora a quelli di partenza - rifalli sul chunk unito ([legami fra chunk](gui/ties.md)) |
| `ppg align-chunks project.ppg [CHUNKS...] -r REF --method markers\|points\|cameras [--fix-scale] [--initial ...] [--check] [--json]` | riga di comando (riferimento predefinito: il chunk attivo); `--check` stampa la sovrapposizione e le distanze di ogni chunk |
| `ppg chunk-distances project.ppg [CHUNKS...] -r REF [--max-points N] [--threshold T] [--json]` | riga di comando: le distanze dei chunk dalla superficie di un riferimento, allineati o no (predefinito: gli altri chunk abilitati da quello attivo) |
| `ppg ties add project.ppg CHUNK_A X,Y[,Z] CHUNK_B X,Y[,Z] [--precision P] [--name N]` | riga di comando: un legame, lo stesso punto in due chunk, ciascuno nelle coordinate del mondo del suo chunk (senza Z: letta dal suo DEM; valori negativi così come sono); un marker in ogni chunk |
| `ppg ties known project.ppg CHUNK X,Y[,Z] E,N,H [--precision P] [--name N]` | riga di comando: un punto di un chunk con le sue coordinate note (un marker con quelle come riferimento) |
| `ppg ties from-markers project.ppg A B` / `ppg ties import project.ppg FILE.csv` | riga di comando: un legame per ogni nome di marker presente nei due chunk; legami da una tabella (`chunk_a,x_a,y_a,z_a,chunk_b,x_b,y_b,z_b[,precisione][,nome]`, `chunk_b` vuoto = coordinate note) |
| `ppg ties list project.ppg [--json]` / `ppg ties remove project.ppg ID [--keep-markers]` | riga di comando: i legami (id, estremi, precisione, attivo o perché no); un legame tolto per id o nome, con i marker che aveva creato salvo `--keep-markers` |
| `ppg ties check project.ppg --unknowns A=fixed,B=plan,C=similarity [--robust] [--no-references] [--json]` | riga di comando: la stima unica e i suoi controlli (residui, gradi di libertà in avanzo, distanze fra legami, leave-one-out, plausibilità), senza cambiare nulla; incognite `similarity`, `rigid`, `plan`, `shift`, `height`, `fixed` |
| `ppg ties solve project.ppg --unknowns ... [--robust] [--no-references] [--yes [--accept-no-check]]` | riga di comando: lo stesso rapporto, poi le trasformazioni nuove applicate e il progetto salvato, con `--yes` o dopo la conferma; senza gradi di libertà in avanzo (nessun controllo) una conferma a parte, e con `--yes` serve anche `--accept-no-check` |
| `engine.auto_ties.find_pairs(doc, chunks=None, margin=5.0, min_overlap=0.05, same_group=False, progress=None)` / `engine.auto_ties.match(doc, a, b, source="ortho", margin=5.0, cell=None, progress=None)` / `engine.auto_ties.accept(doc, result, max_ties=12, precision=None, replace=True)` | legami automatici: le coppie candidate (sovrapposizione delle impronte dei DEM dove sono ora i chunk); una coppia abbinata (SIFT sulle ortofoto o sui DEM ombreggiati, RANSAC di una similitudine 3D, raffinamento per correlazione) come `PairResult` (`status` "ok"/"rejected", `messages`, `transform`, `rotation_deg`, `scale_ppm`, `shift`, `rms`, `nmad`, `points_a`/`points_b`), niente salvato; `accept` fa al più `max_ties` legami distribuiti (marker "auto N") e registra la coppia in `doc.meta["auto_ties"]`; `auto_ties.run(doc, pairs, ...)`, `auto_ties.report_text(result)` |
| `ppg ties auto project.ppg [--chunks A,B] [--pairs A:B] [--source ortho\|relief] [--margin M] [--whole] [--cell C] [--same-group] [--area AREA] [--min-matches N] [--accept] [--max-ties N] [--json FILE]` | riga di comando: le coppie, l'abbinamento e il rapporto dei residui; con `--accept` i legami fatti e il progetto salvato. `--area`: si abbina solo il terreno al suo interno (la zona stabile di un sito i cui scavi sono cambiati) - `xmin,ymin,xmax,ymax` nel sistema del riferimento, un layer di poligoni dei disegni liberi o un file .gpkg/.geojson/.dxf (`auto_ties.match(..., area=...)`, ogni punto tenuto vi cade dentro); `--min-matches`: le corrispondenze che devono concordare per una coppia (12; `min_matches=`) |
| `core.groups.add_group(doc, name=None, chunks=())` / `groups.assign(doc, chunks, group=None, before=None)` / `groups.rename_group`, `groups.remove_group`, `groups.groups_of(doc)`, `groups.members(doc, group)`, `groups.group_of(doc, chunk)` | gruppi di chunk salvati in `doc.meta["chunk_groups"]` (un chunk in un solo gruppo); in `ties.solve` un chunk con le incognite `ties.GROUP` ("group") si muove con il suo gruppo come un blocco |
| `engine.stable_height.measure(doc, chunk, reference, area=None, exclude=None, plane=False, name=None, progress=None)` | di quanto `chunk` (B) sta più in alto di `reference` (A) sul terreno stabile, con i DEM come sono messi adesso: un `HeightTie` (`dz`, `nmad`, `cells`, un'ancora o tre con `plane`), non salvato; `area`/`exclude` il nome di un layer dei disegni liberi, un file o `{"layer"}`/`{"file"}`, None = trovato da solo; `stable_height.add(doc, tie)` lo tiene (solo z nella stima), `heights_of`, `remove`, `remeasure` |
| `ppg ties height project.ppg CHUNK REFERENCE [--layer L \| --area FILE] [--exclude L] [--plane] [--name N]` / `ppg ties heights project.ppg [--json]` / `ppg ties remeasure project.ppg ID` | riga di comando: una quota stabile misurata e tenuta (`--plane`: scostamento e inclinazione, l'inclinazione di un blocco GPS corretta nella stima con i legami); l'elenco delle quote stabili; una rimisurata dove i chunk sono adesso |
| `engine.plan_height.measure(doc, chunk, reference, area=None, exclude=None, reject=3.0)` / `plan_height.apply(doc, result)` | un chunk agganciato a un altro con un legame in pianta e un piano delle quote: la pianta dai legami a punti fra i due (una similitudine 2D, ogni punto con il suo residuo e il suo leave-one-out, il peggiore escluso finché supera `reject` mediane degli altri), le quote da un piano adattato con pesi di Huber alla differenza dei loro DEM sul terreno stabile (un'area come per `ties height`, altrimenti le regole del terreno stabile), una sola affine 4x4 (`transform`, mondo -> mondo) messa davanti alla trasformazione del chunk da `apply` (metodo `"plan_plane"` in `chunk_alignment`; `ties.restore` la annulla); `measure` non cambia niente, nemmeno il chunk (gira in un worker). Un chunk in un altro sistema proiettato è portato in quello del riferimento come lo porta la stima con i legami (`ties.world_in`, l'adattamento in `system_fit_rms`); un riferimento geografico è rifiutato. Finestra: *Aggancia chunk con legami > Pianta e piano...* |
| `ppg ties plan-height project.ppg CHUNK REFERENCE [--layer L \| --area FILE] [--exclude L] [--reject K] [--apply] [--json FILE]` | riga di comando: il rapporto di `plan_height.measure`; `--apply` lo applica e salva (poi ricostruisci DEM e ortofoto di CHUNK) |
| `engine.stakes.known_points(source, crs=None, doc=None)` / `engine.stakes.find(doc, chunk, points, radius=3, head=(0.03, 0.12), min_contrast=25, min_photos=3, max_candidates=5, progress=None)` | picchetti e capisaldi: punti noti da un CSV (`nome,x,y[,z][,precisione]`), da un chunk (i suoi marker con coordinate) o `"ties"`; una `Proposal` per punto (`best`, `others`, `displacement`, `flags`), niente salvato; `stakes.check(proposals)` (distanze, sospetti, spostamento mediano, punti fuori), `stakes.preview(chunk, proposal)` (ortofoto e foto, RGB), `stakes.next_candidate(proposal)`, `stakes.accept(doc, chunk, proposals, names=None)` (legami a coordinate note con le misure delle foto concordi) |
| `ppg stakes find project.ppg CHUNK PUNTI [--crs C] [--radius R] [--head MIN,MAX] [--min-contrast N] [--min-photos N] [--out FILE.json]` / `ppg stakes accept project.ppg CHUNK FILE.json (--ids N1,N2 \| --agreeing) [--yes]` | riga di comando: le proposte scritte in un file JSON con un'immagine ognuna, il progetto invariato; poi quelle accettate come legami a coordinate note (senza `--yes` solo cosa farebbe) |
| `doc.duplicate_chunk(chunk, cameras=None, label=None, keep_products=False)` | nuovo chunk (etichetta predefinita `<etichetta> (copia)`, poi `(copia 2)`... se già usata: `engine.chunks.duplicate_label`) con le foto `cameras` di `chunk` (tutte con None) e le loro pose e il loro stato attivo, i marker con le proiezioni su quelle foto, le barre di scala, trasformazione, CRS e impostazioni; il modello sparso della sorgente copiato intero - punti di legame e osservazioni, così un'ottimizzazione della copia compensa ciò che compenserebbe l'originale; con una parte delle foto si tolgono le osservazioni delle altre, i punti rimasti con meno di due viste e le loro pose - (un modello COLMAP scritto dalle pose solo per un chunk senza un modello suo, pose importate), così le mappe di profondità girano senza allineare; le maschere delle foto tenute e le foto che stanno nella cartella del chunk (copie di riferimento delle riprese multispettrali e termiche) copiate, le camere puntate sulle copie; le impostazioni delle riprese restano, i loro prodotti no; i punti di legame copiati quando si tengono tutte le foto (una parte delle foto ne ha bisogno: ValueError senza); i prodotti mai copiati (`keep_products` è riservato); `chunk` non cambia; CLI `ppg duplicate-chunk` |
| `chunk.set_cameras_enabled(cameras, enabled)` | attiva o disattiva foto (oggetti del chunk, chiavi o etichette; KeyError per un nome che non c'è, ValueError per una Camera di un altro chunk, per esempio di un duplicato, che ne condivide le chiavi): una foto disattivata tiene la sua posa, allineamento, mappe di profondità, ortofoto e texture la lasciano fuori; restituisce quante sono cambiate; CLI `ppg photos enable\|disable` |
| `engine.chunks.cameras_in_area(chunk, polygon)` | le foto la cui immagine inquadra la superficie dentro `polygon` (coordinate del chunk) |
| `ppg duplicate-chunk project.ppg [--chunk C] [--photos nomi.txt \| --area WKT] [--label L]` | riga di comando: tutte le foto, quelle elencate in un file di testo (una per riga) o quelle che inquadrano un poligono (WKT, GeoJSON o un file GeoJSON) |
| `ppg photos enable\|disable project.ppg NOMI... [--chunk C]` | riga di comando: foto per etichetta (o chiave) |
| `ppg merge-chunks project.ppg [CHUNKS...] [--label L] [--no-markers] [--no-tie-points] [--no-point-clouds] [--models] [--activate]` | riga di comando (predefinito: tutti i chunk abilitati) |
| `core.append.append_projects(doc, sources, chunks=None, webodm=False, progress=None)` | altri progetti (`.ppg`, `.psx`, `all.zip` o cartella di un task WebODM) come chunk nuovi di `doc`, come *File > Aggiungi progetti...*: le sorgenti solo lette, il chunk attivo invariato, `doc` non salvato; un `Appended` (`path`, `kind`, `chunks`, `error`, `warnings`, `ties` copiati, `ties_dropped`) per sorgente; i legami fra chunk aggiunti insieme arrivano con loro; una che non riesce non lascia nulla e le altre proseguono |
| `ppg append project.ppg SORGENTI... [--chunks NOMI] [--webodm]` | riga di comando (`--chunks`: nomi separati da virgole; codice d'uscita 1 se una sorgente non è entrata) |

Metodi di `align_chunks`:

* `markers`: marker con la stessa etichetta nei due chunk (almeno 3, con una posizione),
  minimi quadrati (Umeyama).
* `cameras`: foto presenti in entrambi i chunk (lo stesso file, o la stessa etichetta quando è
  unica in ciascun chunk). Minimi quadrati sui centri delle camere; con 1-2 foto in comune, o
  foto lungo una linea, la rotazione viene dagli orientamenti delle camere. Con 4 foto in comune o
  più la stima è robusta a poche foto assurde (un'ortofoto esportata finita fra le foto, collocata a
  chilometri): la minima mediana dei quadrati su terne di foto, poi le foto entro 5 residui mediani
  (mai meno dello 0,2 % della loro estensione, `engine.chunks.robust_inliers`) stimate di nuovo; le
  foto lasciate fuori sono segnate `rejected` nei `residuals`, elencate in `rejected` (anche in
  `chunk.meta["chunk_alignment"]`, nel log, in `ppg align-chunks` e nella finestra), e RMSE e
  corrispondenze contano le foto usate; `rmse_all` è l'RMSE su tutte le foto in comune e
  `robust_check` dice se il controllo ha potuto girare (foto quasi su una linea: tutte usate, detto nel log); entrambi restano in `chunk_alignment` e il messaggio di *Allinea chunk* li dice.
* `points`: registrazione delle nuvole dense (i punti di legame per un chunk che non ne ha una).
  Posizione iniziale dai marker in comune, altrimenti dalla georeferenziazione (entrambi i chunk
  in un CRS proiettato, o riferiti alla stessa griglia locale), altrimenti dalle foto in comune,
  altrimenti da una registrazione globale (descrittori FPFH di Open3D, abbinati con un RANSAC
  seminato: serve l'extra `[mesh]`); `initial="markers"|"reference"|"cameras"|"global"` ne impone
  una. Un ICP point-to-plane con scala la affina; il risultato è accettato quando la maggior parte
  dei punti sovrapposti torna e, con i colori, la luminosità dei punti abbinati concorda
  (altrimenti `ValueError`). Partendo da marker, georeferenziazione o foto, i colori di un altro
  giorno (un'altra luce, la grana dei singoli sassi contro un rilievo più rado) possono concordare
  poco punto per punto: l'adattamento è allora accettato quando la tessitura combacia dove il chunk
  si posa, cioè la luminosità media in celle di metà della distanza di adattamento concorda lì
  almeno 0,15 e di 0,1 più che con il chunk spostato di cinque distanze di lato lungo il suo stesso
  piano, in almeno tre direzioni su quattro (`color_located` nel resoconto; quando non si può dire,
  l'adattamento è rifiutato come prima).
  Partendo da marker, georeferenziazione o foto, l'ICP usa la parte di un riferimento grande attorno
  al chunk collocato da quella posizione (il suo riquadro in pianta allargato della distanza iniziale
  dell'ICP e di un decimo della sua dimensione, a qualsiasi quota), diradata lì e non su tutto il
  rilievo: un dettaglio piccolo sul rilievo da drone di un intero sito conserva la densità del
  riferimento dove si trova (`cropped` nel resoconto).
  La distanza entro cui un punto conta come corrispondente segue quella densità (tre volte la spaziatura
  del ritaglio), quindi le parti cambiate fra i due rilievi pesano contro l'adattamento più che sul
  rilievo intero. Partendo dalla georeferenziazione o dalle foto, un errore di quota su cui i punti
  concordano (la quota GPS di un drone, spesso sbagliata di decine di metri e diversa per ogni volo)
  viene tolto prima dell'ICP: la mediana delle differenze di quota con i punti del riferimento più
  vicini in pianta, quando il loro scarto interquartile è sotto un quarto di essa, almeno il 30 % dei
  punti ha un punto del riferimento vicino in pianta e l'errore supera dieci volte la distanza di
  adattamento (quelli minori li corregge l'ICP). `height_shift` nel resoconto è la correzione aggiunta
  alle quote del chunk (l'errore cambiato di segno), 0 quando non c'è. Un terreno abbassato in modo
  uniforme fra i due rilievi (uno scavo) appare come un errore GPS: questi chunk vanno allineati con i marker.
* `fix_scale=True`: allineamento rigido che conserva la scala di ogni chunk; solo per chunk già
  in metri (CRS, riferimenti o barre di scala), altrimenti `ValueError`.

Cambiano solo `chunk.transform` e `chunk.crs`; foto, punti di legame, nuvola densa e mesh restano
nel sistema interno del chunk. Le stime usano sistemi locali (coordinate mondo meno un offset
arrotondato), così le coordinate di griglia nazionale/UTM non perdono precisione. Un riferimento
locale non livellato viene livellato prima (come farebbe poi `build_dem`). Se un chunk non si può
allineare, non cambia nulla. I riferimenti dei marker di un chunk in un altro CRS proiettato vengono
convertiti nel nuovo. DEM e ortofoto di un chunk allineato sono nel suo vecchio sistema: costruiscili
di nuovo (`stale_products` nel rapporto).

Il rapporto: `{"reference": {"key", "label"}, "method", "fix_scale", "crs", "levelled_reference",
"chunks": [...]}`, una voce per chunk con `key`, `label`, `method`, `correspondences`, `rmse`
(unità mondo del riferimento, metri una volta georeferenziato o scalato), `scale` (scala applicata),
`transform` (il nuovo `chunk.transform`), `delta` (vecchio mondo -> mondo del riferimento),
`stale_products`; `residuals` (per marker o foto: `error`, `dx`, `dy`, `dz`; `angle_deg` per le
foto) e `max_error` per marker/camere; `initial`, `source`/`target` (`point_cloud` o `tie_points`),
`fitness`, `overlap`, `inlier_ratio`, `color_corr`, `color_located`, `attempts` e `check` (residui dei marker in
comune; quando l'ICP è partito da loro ne sono anche le ancore - termini punto-punto che insieme
pesano quanto la nuvola - così una nuvola piatta o rumorosa non può scivolare via da loro,
`anchored`) per i punti; con `check=True`, `distances` (`cloud_distances` del chunk una volta allineato, `None` quando
non ha nulla da misurare). `chunk.meta["chunk_alignment"]` ne conserva un riassunto.

`merge_chunks` vuole chunk in un unico sistema (allineati, o georeferenziati in CRS proiettati; un
altro CRS viene convertito con una similarità stimata, con un avviso sopra i 5 mm). Il chunk unito
ha CRS, trasformazione e sistema interno del primo chunk, e contiene:

* sensori e camere con chiavi nuove; una foto presente in più chunk viene tenuta una volta (la
  prima copia allineata). Calibrazioni identiche restano sensori separati.
* marker uniti per etichetta (proiezioni combinate, posizioni triangolate di nuovo), oppure tutti
  conservati con `merge_markers=False`; barre di scala rimappate.
* punti di legame, nuvole dense (colori, normali, classi) e, con `merge_models=True`, mesh (colori
  dei vertici) concatenati nel sistema comune.
* un modello COLMAP delle camere unite (`engine.sfm.write_reconstruction_from_chunk`, con i punti
  di legame uniti come punti 3D), così mappe di profondità, nuvola densa, mesh, DEM e ortofoto si
  possono costruire di nuovo sul chunk unito.

DEM, ortofoto e texture non vengono uniti. `merged.meta["merge"]` elenca i chunk di origine, le
foto trovate in più di un chunk e gli avvisi.

## Più rilievi: maschere, acqua, prodotti uniti

Il motore di [più rilievi](gui/multi-survey.md) (applicazione 1.7.7): maschere da un colore dell'ortofoto, livello
dell'acqua con la correzione della rifrazione, ortofoto e DEM uniti di più chunk. Gli errori sono `ValueError` con il
messaggio in inglese (`str()`) e in italiano (`.italian`): `MaskError`, `WaterError`, `MosaicError`.

| Chiamata | Descrizione |
| --- | --- |
| `engine.colour_mask.HsvRange(hue=(lo, hi), sat=(lo, hi), val=(lo, hi))` | un intervallo di colori: tinta in gradi 0-360 (minimo sopra il massimo passa per lo 0, i rossi), saturazione e valore in % |
| `engine.colour_mask.sample(chunk, x, y, radius=0.1, tolerance=(15, 20, 20))` | l'intervallo attorno al colore dell'ortofoto in un cerchio in `(x, y)` (mondo) |
| `engine.colour_mask.mask(chunk, rng, opening=0.05, fill_holes=True, keep="largest", min_area=0.05, margin=0.0, bounds=None, progress=None)` | le celle dell'ortofoto dentro `rng` (letta al massimo a `MASK_SIDE` = 4000 pixel di lato), pulite: un `MaskResult` (`polygons`, `area`, `share`, `cell`, `holes`), niente scritto |
| `engine.colour_mask.to_layer(chunk, result, layer=None, replace=True)` | la maschera come poligoni di un layer di disegni liberi (di solito `Maschera colore N`), quote dal DEM; una maschera precedente del layer sostituita, i disegni a mano tenuti; gli id |
| `engine.colour_mask.union(chunk, layer)` | l'unione dei poligoni di un layer nel mondo attuale del chunk (shapely) |
| `engine.water.level_from_edge(chunk, water, progress=None)` | il livello dell'acqua dal suo bordo: `water` un poligono, una lista, un `HsvRange` o il nome di un layer; il DEM letto dal lato della terra a 2 e 4 celle dal contorno, la mediana di `2 z2 - z4`: `level`, `spread` (NMAD), `p10`, `p90`, `edge_cells`, `slope_bias`; niente scritto |
| `engine.water.set_level(chunk, level, source="hand", n=1.34, **info)` / `water.level_of(chunk)` | il livello conservato in `chunk.meta["water"]` (con il timbro della trasformazione); il livello nel mondo attuale del chunk (`level`, `n`, `source`, `spread`) o None |
| `engine.water.correct_cloud(chunk, n=None, rebuild_dem=False, progress=None)` | la nuvola densa sotto il livello corretta (`z' = L - n (L - z)`, parassiale) come nuova versione, la nuvola di prima tenuta; `rebuild_dem` anche una nuova versione del DEM |
| `engine.mosaic.build(doc, chunks, product="orthomosaic", areas=None, resolution=None, background="faded", name=None, progress=None)` | le ortofoto (o `product="dem"`) di `chunks` (in ordine di priorità) unite nel sistema del primo: le `areas` `[(chunk, poligono)]` vincono sull'elenco al loro interno, `background` `"faded"` o `"none"` fuori; ogni sorgente collocata dalla trasformazione in cui è stata costruita; file in `<progetto>.ppg.files/mosaics/<id>/` (`mosaic.tif`, `sources.tif`, `areas.gpkg`, `mosaic.json`), il record aggiunto a `doc.meta["mosaics"]` e restituito (il documento non salvato) |
| `engine.mosaic.mosaics_of(doc)` / `record_of(doc, id)` / `remove(doc, id, delete_files=True)` | i prodotti uniti; uno; uno tolto (la cartella cancellata, o tenuta con `delete_files=False`) |
| `engine.mosaic.is_stale(doc, record)` / `source_at(doc, id, x, y)` / `read_areas(doc, path, system)` | i chunk da unire di nuovo (spostati, sorgente ricostruita, tolti); il chunk da cui viene una cella; le aree di un GeoPackage (attributo `chunk`, `priority` facoltativo) |
| `core.removal.MosaicRemoval(doc, ids)` | prodotti uniti tolti con le loro cartelle messe da parte, come fa la finestra (`apply`, `undo`, `redo`; `MosaicRemoval.added(doc, ids)` annulla una costruzione) |
| `ppg mask colour progetto.ppg CHUNK (--hue A,B [--sat A,B] [--val A,B] \| --sample X,Y [--radius R]) [--opening M] [--holes] [--all] [--min-area A] [--margin M] [--layer NOME]` | riga di comando: la maschera come layer di disegni liberi |
| `ppg water level progetto.ppg CHUNK (--set Z \| --layer NOME \| --hue A,B [--sat A,B] [--val A,B] \| --sample X,Y) [--n N \| --sea \| --fresh]` / `ppg water correct progetto.ppg CHUNK [--n N] [--dem]` / `ppg water show progetto.ppg CHUNK` | riga di comando: il livello a mano o dal bordo dell'acqua; la nuvola densa corretta (una nuova versione); il livello adesso |
| `ppg mosaic build progetto.ppg --chunks A,B[,C] [--dem] [--areas FILE.gpkg] [--resolution R] [--background faded\|none] [--name N]` / `ppg mosaic list progetto.ppg [--json]` / `ppg mosaic remove progetto.ppg ID` | riga di comando: un prodotto unito costruito (i chunk collocati dal loro timbro e quelli inclinati segnalati); l'elenco con i chunk da unire di nuovo; uno tolto con i suoi file |
| `engine.water.basin(name, level=None, n=1.34, polygon=None, shore=None)` / `water.set_basins(chunk, basins)` / `water.basins_of(chunk)` | bacini d'acqua con il loro livello (o un piano adattato ai punti della riva, `shore`), fattore e poligono (shapely, WKT, un anello; None: dappertutto altrove), marcati e spostati con il chunk; `set_basins(chunk, [])` torna a un solo livello |
| `engine.water.plane_from_shore(points)` / `water.surface_at(chunk, xy, owner=False)` | il piano dell'acqua per i punti della riva (`level`, `a`, `b`, `x0`, `y0`, scarti, `rmse`, `tilt_deg`); livello e fattore in punti del mondo (NaN dove non c'è bacino) |
| `engine.water.control_points(chunk, markers=None, points=None, source="dem")` / `water.estimate_factor(chunk, controls, fit_level=False, basin_name=None)` / `water.apply_factor(chunk, fit)` | punti di controllo di quota vera nota (marker triangolati attraverso l'acqua, o righe lette sul DEM o sulla nuvola); il fattore efficace ai minimi quadrati (e il livello con `fit_level`) con lo scarto di ogni punto; il fattore salvato sul chunk o sul suo bacino |
| `engine.water.read_table(path)` / `water.apply_table(doc, rows)` | livelli e fattori per chunk o per data del rilievo (CSV `chunk`/`date`, `level`, `n`) |
| `engine.model_merge.merge_models(doc, chunks, label=None, reference=None, colour="none", match_distance=None, remove_overlaps=False, priority=None, overlap_distance=None, pages="keep", page_size=8192, max_page=None, progress=None)` / `Document.merge_models(chunks, ...)` | i modelli di `chunks` come un solo modello con texture di un nuovo chunk (sistema del primo; pagine tenute o riunite; colori accordati con `gain` o `lab` sulle sovrapposizioni; facce sovrapposte tolte per priorità; aperture lasciate aperte; il chunk di partenza di ogni faccia come suo gruppo): `(chunk, rapporto)` |
| `engine.texture_ortho.build_orthomosaic(chunk, resolution=None, supersample=None, bounds=None, out_path=None)` / `Chunk.build_orthomosaic(..., texture=None, supersample=None)` | l'ortofoto dalla texture del modello, a tasselli (qualsiasi dimensione); `texture=None` la sceglie quando il chunk non ha foto allineate; `engine.elevation.build_elevation(..., texture=None)` lo stesso per i prospetti |
| `Chunk.export_model(path, groups="none", labels=None, max_texture=None)` / `io.exports.face_groups(mesh, groups)` / `io.exports.components(faces)` | OBJ a gruppi `source` (tenuti con il modello), `component` (parti connesse) o un'etichetta per faccia, `usemtl` per pagina; pagine di texture ridotte a `max_texture`; `MeshData.groups`, `group_names`, `set_groups` tengono i gruppi nel PLY |
| `ppg water basin progetto.ppg CHUNK --name N (--level Z \| --shore X,Y,Z;...) [--polygon WKT \| --layer NOME] [--n N]` / `--clear` / `ppg water factor progetto.ppg CHUNK (--points CSV \| --markers A,B) [--source dem\|cloud] [--basin N] [--fit-level] [--apply]` / `ppg water table progetto.ppg CSV` | riga di comando: bacini, il fattore dai punti di controllo, livelli per chunk o per data |
| `ppg merge-models progetto.ppg A B [C] [--colour none\|gain\|lab] [--reference C] [--remove-overlaps] [--priority A,B] [--overlap-distance M] [--pages keep\|repack] [--page-size PX] [--max-page PX] [--label L]` / `ppg ortho progetto.ppg [--texture\|--photos] [--supersample K]` / `ppg export progetto.ppg --model m.obj [--groups source\|component\|none] [--labels FILE] [--max-texture PX]` | riga di comando: modello unito, ortofoto dalla texture, OBJ a gruppi |

## Orientare un chunk locale

Un chunk in un sistema locale (senza coordinate del mondo: un oggetto, un rilievo senza GNSS né
target) si può livellare e orientare a mano: tre punti o un piano diventano l'orizzontale, A->B
(o la x attuale) l'asse x, A l'origine a una quota scelta, e una distanza A-B digitata la scala.
Tutto ciò che è tenuto nelle coordinate del chunk segue il movimento (disegni, quote, sezioni,
prospetti con i loro disegni, proxy, la regione, le patch, i riferimenti digitati di marker e
foto); DEM, ortofoto e raster su griglia risultano da rifare. Tre marker di orientamento
(*Orientamento A/B/C*, con i riferimenti nel sistema nuovo) tengono il sistema anche dopo un nuovo
allineamento.

| Chiamata | Descrizione |
| --- | --- |
| `engine.orient.orient(chunk, points=None, markers=None, plane_xyz=None, toward=None, x_along_ab=True, quota=0.0, origin_xy=(0, 0), distance=None, flip=False, M=None, move_aligned=True, dry_run=False)` | orienta `chunk`; restituisce `M`, `describe` (`tilt_deg`, `tilt_direction_deg`, `heading_deg`, `translation`, `scale`), `moved` (conteggi per archivio), `stale`, `aligned` / `aligned_left`, `kept`, `sent_out`, `weak_markers`, `cameras_replaced`, `bar_dropped`, `plugins_unaware` e `state` per annullarlo |
| `chunk.orient(M=None, **kw)` | lo stesso sul chunk; con `M` (una similitudine 4x4, per esempio calcolata da un plugin) il movimento si applica così com'è e i marker di orientamento vanno su punti del modello (`engine.orient.third_point`) |
| `engine.orient.undo(chunk, result)` | tutto rimesso com'era prima dell'orientamento, compresi i marker di orientamento precedenti |
| `engine.orient.points_in_plan(chunk, polygon)` | i punti (nuvola densa, altrimenti vertici del modello, altrimenti punti di legame; coordinate del chunk) dentro un poligono in pianta: il `plane_xyz` di un piano |
| `engine.orient.toward_cameras(chunk, xyz)` | la mediana dei centri delle foto allineate: il lato da cui si vede il piano (`toward`) |
| `engine.orient.on_transform_changed(callback, keys=())` | `callback(chunk, M)` dopo ogni movimento di un chunk (e il suo annullamento); restituisce la funzione che lo ferma |
| `ppg orient progetto.ppg --points "xA,yA,zA;xB,yB,zB[;xC,yC,zC]" \| --markers "A,B[,C]" \| --plane-from POLIGONO [--points "xA,yA,zA;xB,yB,zB"] [--x-kept] [--quota Z] [--origin X,Y] [--distance L] [--flip] [--no-aligned] [--chunk C] [--dry-run]` | riga di comando: scrive inclinazione, la sua direzione, orientamento di x, traslazione, scala, cosa si è mosso, i prodotti da rifare, i chunk allineati, cosa resta com'era e cosa è uscito dal programma; salva tranne con `--dry-run`; un rifiuto esce con codice 1 e il motivo |

Rifiuti (`engine.orient.OrientRefused`, `reason`, `names`): `crs` (il chunk è in un sistema del
mondo: usare marker con coordinate), `markers` (tre o più marker di controllo con coordinate
digitate danno l'orientamento), `aligned_to` (orientare il chunk di riferimento: quelli allineati
a lui lo seguono), `scalebars` (le barre di scala di controllo danno la scala), `points`,
`collinear`, `plane_points`, `plane_rough`, `nan`. Le posizioni delle foto digitate nel sistema
locale vengono portate dal movimento e i marker di orientamento prendono il loro posto nel calcolo
della trasformazione (`cameras_replaced`). I dati dei plugin in `chunk.meta` si muovono solo con i
plugin in ascolto (`on_transform_changed` con le loro `keys`); gli altri sono elencati in
`plugins_unaware`.

## Disegni liberi

Linee, poligoni e punti disegnati sul modello (nella vista 3D, oppure sulla pianta e sui prospetti
della vista 2D con la quota del DEM o del rilievo) come elementi generici in layer dell'utente: non
unità di PyArchInit. Restano in `chunk.meta["drawings"]` nelle coordinate del chunk e seguono ogni
cambio della sua trasformazione fatto dentro il programma; lunghezze e aree si calcolano, non si
salvano.

| Chiamata | Descrizione |
| --- | --- |
| `core.free_drawings.features(chunk, layer=None)` | i disegni (copie): `id`, `layer`, `kind` (line, polygon, point), `name`, `xyz`, `attributes`, `created`, `modified`, `colour` quando ce l'ha |
| `core.free_drawings.layers(chunk)` | i layer (`name`, `colour`, `visible`), prima "Disegni 3D" |
| `core.free_drawings.add(chunk, kind, xyz, layer="Disegni 3D", name="", attributes=None, colour=None, id=None)` | un disegno nuovo; restituisce il suo record |
| `core.free_drawings.update(chunk, fid, **fields)` | cambia `layer`, `name`, `xyz`, `attributes`, `colour` (None: quello del layer) |
| `core.free_drawings.remove(chunk, fids)` | toglie dei disegni; restituisce quanti |
| `core.free_drawings.set_layer(chunk, name, colour=None, visible=None, rename=None)` | un layer aggiunto, colorato, mostrato o nascosto, rinominato |
| `archaeo.measures.feature_measures(rec, model=None, toward=None)` | linea: `length_3d`, `length_plan`, `dz`; poligono: `perimeter_3d`, `area_3d`, `area_plan`, `slope`, `aspect`, `model_surface` con un modello; punto: `z` |
| `io.free_drawings.export(chunk, path, fmt=None, layer=None)` | DXF 3D, GeoPackage con Z, GeoJSON o CSV dei vertici (dall'estensione) |
| `io.free_drawings.read(path)` | i disegni di un GeoPackage, GeoJSON o DXF |
| `io.free_drawings.import_features(chunk, path, layer=None)` | aggiunti al chunk; restituisce `added`, `dem_z`, `skipped`, `holes_dropped` |
| `ppg drawings3d progetto.ppg list [--layer L] [--chunk C]` | riga di comando: una riga per disegno (id, layer, tipo, nome, vertici, lunghezza 3D, area 3D) |
| `ppg drawings3d progetto.ppg export --out FILE [--format dxf\|gpkg\|geojson\|csv] [--layer L] [--chunk C]` | i disegni scritti in un file; il progetto non si salva |
| `ppg drawings3d progetto.ppg import FILE [--layer L] [--chunk C]` | un GeoPackage, GeoJSON o DXF importato; il progetto si salva |

Un file senza quote le prende dal DEM (un vertice fuori dal DEM ha la quota interpolata lungo il
disegno; un disegno senza nessun vertice sul DEM resta fuori); il layer viene da `--layer`,
altrimenti dalla colonna `layer` del file, altrimenti dal nome del file; un'identità che il chunk
ha già ne riceve una nuova. Un poligono tiene solo il contorno: i suoi buchi vengono contati.

## Un disegno classificato per orientamento

Il motore di [*Classifica un disegno*](gui/drawing.md#un-disegno-classificato-per-orientamento) (applicazione 1.7.7,
`engine/orient_lines.py`): polilinee 2D su un piano divise secondo la loro direzione rispetto a un asse. Il programma
non dà nomi agli elementi; i plugin Relitti e Murature danno loro un significato. Gli errori sono `OrientLinesError`
(un `ValueError`) con il messaggio in inglese (`str()`) e in italiano (`.italian`).

| Chiamata | Descrizione |
| --- | --- |
| `engine.orient_lines.DEFAULTS` | i parametri: `simplify` 0,01 m, `min_length` 0,05 m, `along_deg` 15, `across_deg` 15, `join_deg` 5, `join_offset` 0,02 m, `join_gap` 0,10 m, `across_bin` 0,10 m, `pair_deg` 5, `pair_min` 0,02 m, `pair_max` 0,50 m, `pair_overlap` 0,5 (i dodici del piano); `EXTRA_DEFAULTS`: `pair_isolation` 1,5 (1: basta la linea più vicina, 0: le più vicine per prime) |
| `engine.orient_lines.lines_from_layer(chunk, layer)` | le linee e i poligoni di un layer di disegni liberi, array `(n, 2)` di x, y del mondo attuale del chunk; un poligono come anello chiuso |
| `engine.orient_lines.lines_from_elevation(chunk, eid, units=True)` | i disegni di un prospetto nel suo `(u, v)`: le sue linee e, con `units`, gli anelli delle sue unità (senza le pietre) |
| `engine.orient_lines.lines_from_file(path, chunk=None)` | le linee e i poligoni di un GeoPackage, GeoJSON o DXF; con `chunk` messi nel suo sistema come fa l'importazione dei disegni liberi (rifiutati quando non si può), senza così come li ha il file (l'`(u, v)` di un prospetto) |
| `engine.orient_lines.elevation_axis(chunk, eid)` | l'orizzontale di un prospetto piano sulla pianta, `((x1, y1), (x2, y2))` a un metro di distanza |
| `engine.orient_lines.classify(lines, axis, params=None, frame=None)` | una `Classification`: `axis`, `params`, `segments`, `elements`, `frame` (None per la pianta, l'id del prospetto); rifiutata per un asse più corto di 1e-6, nessuna linea, un parametro fuori intervallo |
| `Classification.counts()` / `.to_dict()` / `.plate(path, size=(2000, 1400), language="it", names=None)` | gli elementi per gruppo (`along`, `across`, `pair_along`, `pair_across`, `other`); pronta per il JSON; la tavola di controllo in PNG o SVG (`names`: testo scritto al posto del numero di un elemento) |
| `engine.orient_lines.to_layers(chunk, result, prefix="Classificato")` | gli elementi di un disegno della pianta come disegni liberi, un layer per gruppo, con le quote del DEM e gli attributi `gruppo`, `elemento`, `angolo`, `larghezza`; `{layer: numero}` |
| `ppg classify-lines progetto.ppg CHUNK (--layer NOME \| --file F \| --elevation ID) (--axis X1,Y1,X2,Y2 \| --axis-from ID) [--param nome=valore ...] [--plate out.png] [--json out.json] [--layers]` | riga di comando: i conteggi per gruppo; la tavola, il JSON, i layer (il progetto viene salvato solo con `--layers`) |

Un `Segment` è un tratto dritto: `id`, `source` (l'indice della sua linea), `p0`, `p1`, `length`, `angle` (gradi
dall'asse, da -90 a 90), `s0`, `s1` (posizioni lungo l'asse), `t` (scarto con segno di traverso, positivo a sinistra),
`group`. Un `Element` è quello che legge un plugin: `id`, `group`, `segments`, `geometry` (una LineString di shapely,
o un Polygon per una coppia, nel piano dei dati), `position` (lungo l'asse), `side` (-1, 0, 1), `width` (di una
coppia), `angle`, `offset` (di traverso), `length`.

I pezzi di una linea disegnata restano una linea. Pezzi separati si uniscono quando angolo, scarto laterale e
distanza stanno entro `join_deg`, `join_offset` e `join_gap`; una linea disegnata andata e ritorno su se stessa sono
due. Coppie: prima i due lati di un poligono chiuso (gli altri lati dentro la coppia ne fanno parte, mai in coppia con una linea sciolta); poi una linea più vicina di `pair_min` e di `join_offset` a
un'altra (disegnata due volte, un lato in comune) conta una volta con quella; poi le linee sciolte, le più vicine per
prime, se ognuna è la più vicina dell'altra e la successiva linea dello stesso gruppo accanto a ognuna è almeno
`pair_isolation` (1,5) volte più lontana, così le linee a passo regolare non diventano coppie. Le linee di traverso
rimaste si uniscono quando stanno dalla stessa parte, entro `across_bin` l'una dall'altra lungo l'asse e una dopo
l'altra.

## Prodotti da classi di punti scelte

Le classi della nuvola densa (regole, lazo, classificatore addestrato o unità stratigrafiche)
scelgono che cosa entra nei prodotti. Il rumore (`NOISE_CLASSES` = 7, 18) non fa mai un DEM o una mesh.

| Chiamata | Descrizione |
| --- | --- |
| `chunk.point_classes()` | punti per classe della nuvola densa, letti dalla sola colonna delle classi (`PointCloud.read_class_counts(path)`) |
| `chunk.build_dem(..., classes=[2])` | DEM solo da queste classi: `[2]` dà un modello del terreno (DTM) senza vegetazione, persone o attrezzi; `meta["dem"]["classes"]` |
| `chunk.build_orthomosaic(..., hide_classes=[3, 71])` | trasparente dove la superficie visibile è di queste classi; `meta["orthomosaic"]["hidden_classes"]` |
| `chunk.build_model(source="point_cloud", ..., classes=[2, 64])` | mesh da queste classi (la superficie si chiude sopra ciò che resta fuori); solo con la nuvola densa come sorgente; `meta["model"]["classes"]` |
| `sections.section(chunk, p1, p2, source=, classes=)` | una sezione attraverso la nuvola densa o il modello, limitata a queste classi |
| `sections.sections_along(..., classes=)` | sezioni trasversali perpendicolari a una linea di base, con lo stesso filtro di classi |
| `sections.plan_slice(chunk, z, classes=)` | una pianta a quota `z` tagliata nel modello, con lo stesso filtro di classi |
| `sections.export_plan_slices(chunk, folder, start, end, step, classes=, overwrite=False)` | piante a quota in serie, un DXF per quota; restituisce `files` (quota, percorso), `empty`, le quote senza niente da tagliare, e `removed`, i loro vecchi file; `FileExistsError` se la cartella ha già i suoi file di queste quote e `overwrite` è falso, e sempre se un file con quel nome non è di questo chunk |
| `chunk.export_point_cloud(path, classes=[64])` | solo queste classi (il LAS conserva i codici delle classi) |
| `PointCloud.class_mask(classes=None, exclude=())` | maschera booleana dei punti da usare |
| `classify.classify_by_units(chunk, units, base_code=100, keep_manual=True)` | una classe per unità stratigrafica (`unit_class_name`: `US 12 (area 1)`), punti sul bordo compresi; restituisce una riga per unità |
| `classify.units_table_csv(rows, path)` | scrive le righe di `classify_by_units` in un CSV (punti e virgola) |

**`chunk.build_dem(..., classes=[2])`** interpola i vuoti sotto ciò che resta fuori.

**`chunk.build_orthomosaic(..., hide_classes=[3, 71])`** prende come superficie visibile il punto
denso più alto, su una griglia al passo dei punti e allargato di una cella;
`engine.ortho.hidden_cells(chunk, origin, shape, resolution, classes)` dà quelle celle.

**`sections.section(...)`**, `sections_along` e `plan_slice` con `classes=` prendono, dalla nuvola
densa, solo i punti di queste classi; dal modello, solo i tratti del taglio il cui punto medio è più
vicino a un punto di queste classi e i cui estremi stanno su punti di quelle classi (non le parti che
la mesh interpola sopra ciò che resta fuori).

**`classify.classify_by_units(...)`** prende codici liberi da 100 e dà lo stesso codice quando viene
lanciata di nuovo (la vecchia estensione torna a 1); restituisce per unità `name`, `code`, `sito`,
`area_s`, `us`, `points`, `area_m2` (in pianta, dei poligoni), `z_min`, `z_mean`, `z_max`.

Riga di comando: `ppg dem scavo.ppg --classes 2`, `ppg ortho scavo.ppg --hide-classes 3,71`,
`ppg mesh scavo.ppg --classes 2,64`, `ppg section scavo.ppg x1 y1 x2 y2 --classes 2`,
`ppg export scavo.ppg --cloud muri.las --classes 64`,
`ppg classify-units scavo.ppg [--pyarchinit-site SITO] [--csv us.csv] [--no-keep-manual]`
(le unità disegnate nel progetto, o i poligoni US di un sito PyArchInit).

## Versioni dei prodotti

`core.versions` conserva i risultati precedenti di nuvola densa, modello, DEM e ortofoto per
confrontarli. La versione *attiva* è il prodotto che ogni strumento usa (i file soliti del chunk); le
versioni conservate stanno in `versions/<prodotto>/<id>/` dentro la cartella del chunk, elencate in
`chunk.meta["versions"]` con nome, data e i parametri con cui sono state costruite.

| Chiamata | Descrizione |
| --- | --- |
| `versions.keep_active(chunk, product, move=False)` | mette la versione attiva tra quelle conservate; restituisce la voce |
| `versions.restore(chunk, product, entry)` | annulla un `keep_active(move=True)` (una costruzione fallita) |
| `versions.keep_during(chunk)` | contesto: i prodotti riscritti al suo interno vengono prima conservati (uno script, per *Modifica > Annulla*) |
| `versions.set_active_name(chunk, product, name)` | dà un nome alla versione attiva (predefinito `DEM del 16/10 11:20 (classi 2)`) |
| `versions.active_info(chunk, product)` | nome e data della versione attiva |
| `versions.versions(chunk, product)` | le versioni conservate |
| `versions.version_file(chunk, product, id)` | il file principale di una versione conservata |
| `versions.activate(chunk, product, id)` | rende attiva una versione conservata; quella attiva viene conservata al suo posto |
| `versions.rename(chunk, product, id_or_None, name)` | rinomina una versione conservata (`None`: quella attiva) |
| `versions.delete(chunk, product, id)` | elimina una versione conservata e i suoi file |
| `versions.dem_difference(chunk, id, out=None)` | DEM attivo meno uno conservato, sulla griglia di quello attivo (GeoTIFF float32) |

**`versions.keep_active(...)`** copia la versione attiva, oppure la sposta con `move` quando i suoi
file stanno dentro la cartella del chunk: un file di un altro programma viene sempre copiato.

**`versions.dem_difference(...)`**: superficie meno terreno = altezza di muri e vegetazione, dopo
meno prima = profondità scavata.

`chunk.build_depth_maps(..., skip_unreadable=True)` lascia fuori le foto che non si possono leggere
(`chunk.unreadable_photos()`: mancanti, segnaposto vuoti di file tenuti solo online, non immagini);
senza, sollevano `engine.visibility.UnreadablePhotos` (importabile anche da `engine.dense`).
`build_texture` e `build_orthomosaic` prendono la stessa opzione;
`chunk.relink_photos(folder, only_unreadable=False, cameras=None)` fa puntare le foto (tutte, o `cameras`) ai
file con gli stessi nomi in un'altra cartella (COLMAP poi le legge dalla loro cartella comune, o da una cartella di
link quando sono sparse in più cartelle, `engine.sfm.photo_folder`); `chunk.set_photo_path(camera, path)` legge una
foto da un altro file con qualsiasi nome (FileNotFoundError se manca o è vuoto, ValueError se la dimensione non è
quella del suo sensore; per un raw sviluppato `path` è il file raw). `chunk.missing_photos(cameras=None)`: le camere
attive il cui file manca o è vuoto, guardato senza leggere le foto (quello che dice un progetto appena aperto).
`camera.path` è assoluto in memoria; il file del progetto lo salva relativo al file del progetto quando la foto sta
sullo stesso volume (`./foto/...`, `./../foto/...`, separatori POSIX, con accanto il percorso assoluto in `path_abs`, `raw_path_abs` e
`image_root_abs` del chunk, letto quando il relativo non porta al file) e assoluto altrimenti
(`core.paths.portable`, `core.paths.resolve`; decide `core.paths.same_volume`, `windows_same_volume` per unità e
condivisioni). Il modello COLMAP scritto da pose importate
fa riferimento solo a punti con due osservazioni; `engine.sfm.repair_reconstruction(chunk)` ripara i
modelli scritti dalle versioni precedenti (fatto prima delle mappe di profondità e
dell'ottimizzazione delle camere).

## Confidenza, pulizia e ritaglio

| Chiamata | Descrizione |
| --- | --- |
| `chunk.compute_confidence("point_cloud" or "model", tol=0.01)` | le mappe di profondità che concordano su ogni punto o vertice, conservate come proprietà `confidence` della PLY; restituisce le statistiche |
| `engine.confidence.depth_map_support(chunk, points, tol, abs_tol=None)` | lo stesso conteggio per punti qualsiasi del sistema interno |
| `chunk.clean_point_cloud(min_confidence=, remove_classes=, statistical=(k, std), sparse=(radius, n), groups=(distance, n), color=((r, g, b), tol))` | toglie ciò che `engine.cleaning.point_filters` seleziona (distanze 0 = automatiche dal passo dei punti); restituisce i conteggi per filtro |
| `chunk.clean_model(min_confidence=, min_component=, max_edge=, repair=True, fill_holes=, smooth=, target_faces=)` | pulizia del modello (`engine.cleaning.face_filters` per i conteggi) |
| `chunk.clean_tie_points(max_reprojection_error=, min_image_count=, max_reconstruction_uncertainty=, max_projection_accuracy=, optimize=False)` | selezione graduale (`engine.tiepoints.tie_point_metrics`, `select_tie_points`, `remove_tie_points`) |
| `engine.cleaning.delete_points(chunk, mask, keep_selected=False)` | l'elimina / ritaglia selezione di Metashape sulla nuvola densa |
| `engine.cleaning.delete_faces(...)` | lo stesso sulle facce del modello |
| `chunk.export_dem(path, region=)` | il DEM tagliato con un poligono nel CRS del chunk |
| `chunk.export_orthomosaic(path, region=)` | l'ortofoto tagliata con un poligono |
| `chunk.export_model(path, region=, zmin=, zmax=)` | il modello tagliato con un poligono e tra due quote |
| `chunk.export_point_cloud(path, region=, zmin=, zmax=)` | la nuvola densa tagliata con un poligono e tra due quote |
| `chunk.crop_dem(region)` | lo stesso taglio, scritto nel progetto |
| `chunk.crop_orthomosaic(region)` | lo stesso per l'ortofoto |
| `chunk.crop_model(region, zmin, zmax)` | lo stesso per il modello |
| `chunk.crop_point_cloud(region=)` | lo stesso per la nuvola densa |
| `chunk.build_orthomosaic(..., workers=None, max_angle=None)` | l'ortofoto tassello per tassello, i tasselli in parallelo |

**`chunk.compute_confidence(...)`** conta le mappe di profondità che concordano entro `tol` della
distanza (mezzo lato per un vertice); il conteggio è anche una dimensione extra bytes delle
esportazioni LAS.

**`chunk.export_dem(path, region=)`** e le altre esportazioni prendono la regione come anello
`(N, 2)`, riquadro, WKT, GeoJSON o geometria shapely (`engine.crop.as_polygon`).

**`chunk.crop_dem(region)`** e gli altri ritagli non sovrascrivono mai un prodotto che è un file di
un altro programma (`chunk.own_product_path`).

**`chunk.build_orthomosaic(..., workers=None, max_angle=None)`** costruisce l'ortofoto tassello per
tassello (la superficie letta una finestra alla volta, ogni tassello scritto in una volta, le overview
alla fine): qualsiasi dimensione, i tasselli in parallelo; ogni cella prende la migliore delle foto
che la inquadrano (le quattro migliori vengono provate una dopo l'altra contro le occlusioni), così la
scelta non dipende mai dal tassello intorno; le celle che ogni foto vede da oltre `max_angle` gradi
dalla verticale restano trasparenti. Senza `max_angle` il limite è quello del rilievo
(`engine.ortho.default_max_angle(chunk)`): 75 gradi per un volo che guarda in basso
(`engine.dense.looks_down`: le posizioni delle foto coprono il sito e la mediana degli assi delle
camere è entro 30 gradi dalla verticale), le cui poche foto oblique vedono il terreno oltre il blocco
nadirale a 70-75 gradi sopra le quote delle loro stesse mappe di profondità; 70 gradi per tutto il
resto (un'orbita attorno a una torre, foto da terra, una trincea), dove una vista più radente
stira soltanto la foto sulla superficie. La finestra mostra il limite del chunk; un angolo indicato
(API, `ppg ortho --max-angle`, la finestra) è sempre quello usato.

## Ortofoto senza cuciture e correzione del colore

| Chiamata | Descrizione |
| --- | --- |
| `chunk.build_orthomosaic(..., blending="mosaic", blend_sigma=8.0)` | come le foto vengono fuse: `mosaic`, `disabled` (una foto per cella) o `average` |
| `chunk.calibrate_colours(vignetting=True, samples=20000)` | guadagno di esposizione di ogni foto (per canale) e vignettatura di ogni obiettivo, conservati in `chunk.meta["colour"]` |
| `engine.colour.estimate(chunk)` | la stessa misura come funzione del modulo |
| `build_orthomosaic(colour_correction=None)` | None: la calibrazione del chunk se c'è; True: misurata prima se manca; False: nessuna |
| `build_texture(colour_correction=None)` | la stessa opzione per la texture |
| `build_orthomosaic(tone_sigma=128.0)` | `mosaic`: il tono delle foto livellato su questo numero di celle (sigma gaussiana) sotto le cuciture; 0 = spento |
| `build_orthomosaic(ghosting=False)` | con `True`, persone e veicoli visti da poche foto vengono lasciati fuori |
| `build_orthomosaic(fill_holes=False)` | i buchi di al massimo 100 celle che nessuna foto vede riempiti dai loro bordi (`cv2.inpaint`, solo le celle dello stesso gruppo); i buchi più grandi restano trasparenti |

**`chunk.build_orthomosaic(..., blending="mosaic", blend_sigma=8.0)`**: `mosaic` prende i dettagli
di ogni cella dalla sua foto migliore, le basse frequenze sfumate attraverso le cuciture su qualche
cella (`blend_sigma`, gaussiana), così esposizioni diverse non lasciano un bordo e niente viene
sfocato; `disabled`: una foto per cella; `average`: ogni foto pesata per quanto bene vede la cella.
Una patch non cambia mai i pixel intorno a sé: fuori dalle patch i pesi vengono dalle foto che le
celle prenderebbero senza alcuna patch, dentro una patch dalle sue celle (`engine.ortho._blend`).

**`build_orthomosaic(..., tone_sigma=128.0)`**: sotto le cuciture il mosaico livella il tono delle
foto su `tone_sigma` celle (1,4 m a 1,09 cm/px, 13 cm a 1 mm/px). Dopo la calibrazione dei colori le
foto possono differire ancora del 5-8 % in alcuni punti (il sole che si sposta durante il volo, foto
con poche osservazioni); sfumato solo su `blend_sigma` un salto così è un bordo netto e diritto
nell'ortofoto vista da lontano. Su una griglia grossolana allineata a tutta l'ortofoto (un punto ogni
16 celle) ogni foto è confrontata con la foto che il mosaico prende in ogni punto, il rapporto
logaritmico smussato dove vede la superficie (lasciati fuori i campioni neri o bruciati nella foto
come è stata scattata, o lontani più del 35 % dal mosaico: un'ombra che si è spostata, un mezzo); le
foto sono portate al tono delle foto prese intorno, pesate come le pesa la banda fine, e il guadagno
è interpolato nelle celle, sfumando dove una foto vede poco. Lontano dalle cuciture non cambia
niente, i dettagli restano quelli della foto della cella, e due tasselli danno lo stesso guadagno
nella stessa cella (le foto dei punti grossolani sono cercate su tutte le loro quote). Si livella
solo il mosaico senza cuciture dei colori: mai `disabled`, `average` o i valori di una sorgente
float (riflettanza, temperature). Le celle di una patch prendono il guadagno della loro foto come le
altre, e i guadagni non dipendono dalle patch: una patch disegnata con la foto che il mosaico prende
lì comunque non lascia contorni. `chunk.meta["orthomosaic"]["tone_sigma"]` conserva la larghezza
(un'ortofoto fatta prima non ce l'ha: non livellata, e le sue patch si ridisegnano così). Riga di
comando: `ppg ortho scavo.ppg --tone-width 1.5` (metri; `0` = spento). Sul saggio sintetico con i
guadagni sbagliati del 5-8 % i salti delle cuciture si dimezzano e le basse frequenze si avvicinano
alla scena di cinque volte; un tassello richiede lì il 18 % di tempo in più, circa il 10 % in più su
un rilievo vero di 1043 foto a 1,09 cm/px.

**`chunk.calibrate_colours(...)`** stima la vignettatura come `v(r) = b1 r^2 + b2 r^4 + b3 r^6` sul
raggio rapportato alla mezza diagonale, da punti della superficie visti da più foto, minimi quadrati
su tutte le osservazioni insieme (`scipy.sparse.linalg.lsqr`, valori anomali lasciati fuori tra un
giro e l'altro); `chunk.meta["colour"]` conserva il risultato con la dispersione dei colori
prima/dopo (`rms_before`, `rms_after`: la dispersione dei colori logaritmici di un punto tra le foto
che lo vedono, sulle stesse osservazioni). I punti sono quelli della nuvola più altrettanti
distribuiti in modo uniforme sul DEM (sulla mesh se il DEM manca), così anche le foto ai bordi del
blocco vengono misurate. Si misurano solo le differenze tra le foto: l'esposizione comune è scelta in
modo che il mosaico conservi il tono delle foto (la metà centrale delle correzioni della foto da cui
ogni punto della superficie prende il colore ha media zero). Una foto con meno di 50 osservazioni
prende l'esposizione delle quattro foto misurate più vicine (elencate in `from_neighbours`); la
vignettatura di un obiettivo è stimata solo se le sue osservazioni coprono abbastanza del raggio, ed
è tenuta costante oltre il raggio fino a cui è stata misurata (`vignetting_radius`). Una calibrazione
che non riduce la dispersione di almeno il 2 % non viene applicata: `applied` è `False`, i guadagni
sono vuoti e ortofoto e texture usano le foto come sono.

**`build_orthomosaic(colour_correction=None)`** e `build_texture` applicano la correzione
(`engine.colour.Correction.correct(cam, image)`) man mano che le foto vengono lette.

**`build_orthomosaic(ghosting=False)`**: dove tre o più foto candidate vedono una cella, si prende la
migliore che concorda con il loro colore mediano (entro 30 livelli).

## Qualità delle immagini e video

| Chiamata | Descrizione |
| --- | --- |
| `engine.quality.estimate_quality(chunk, cams=None)` | nitidezza di ogni foto rispetto alla più nitida del chunk (0-1, `camera.meta["quality"]`) |
| `engine.quality.low_quality(chunk, threshold=0.5)` | le foto mosse o sfocate |
| `engine.quality.sharpness(image)` | la sola misura |
| `engine.video.add_video(chunk, video, folder=None, srt=None, overlap=0.7, every=None, max_frames=None)` | fotogrammi di un video aggiunti come foto, uno nuovo quando la vista si sposta oppure uno ogni `every` secondi |
| `engine.video.extract_frames(video, folder, ...)` | i soli fotogrammi, scritti come file |
| `engine.video.read_srt(path)` | le posizioni di una traccia `.SRT` DJI |
| `engine.video.position_at(track, t)` | la posizione della traccia a un istante, interpolata |

**`engine.quality.estimate_quality(...)`** misura, per cella di una griglia 6 x 6 con texture, il
dettaglio più fine rispetto al dettaglio largo qualche pixel, lungo x e lungo y, il minore dei due
(il mosso in una direzione conta), 80° percentile delle celle; indipendente da quanta texture ha la
scena.

**`engine.video.add_video(...)`** aggiunge un nuovo fotogramma quando la vista si è spostata di
`1 - overlap` della sua larghezza (spostamento mediano delle corrispondenze ORB; un fotogramma con
troppo poche corrispondenze conta solo se nitido), il più nitido nei 0,4 s successivi; oppure uno
ogni `every` secondi. Il `.SRT` DJI accanto al video (`[latitude] [longitude] [abs_alt]`,
`GPS(lon,lat,alt)` o `GPS (lon, lat, alt)`) dà a ogni fotogramma la sua posizione (EPSG:4326,
interpolata nel tempo).

## Obiettivi fisheye e foto a 360 gradi

| Chiamata | Descrizione |
| --- | --- |
| `chunk.add_photos(...)` | un obiettivo fisheye riceve un sensore `OPENCV_FISHEYE` (Kannala-Brandt: `fx, fy, cx, cy, k1-k4`) |
| `chunk.set_sensor_model(sensor_key, model)` | un altro modello di camera per un sensore (`OPENCV`, `OPENCV_FISHEYE`, `FULL_OPENCV`, `PINHOLE`, qualsiasi modello COLMAP): focale e punto principale conservati, distorsione azzerata; dopo, allinea di nuovo |
| `engine.panorama.add_panoramas(chunk, paths, size=None, fov=100, faces=None)` | le foto equirettangolari diventano le facce di un cubo: foto pinhole con un unico sensore `PINHOLE` fisso |
| allineamento | le facce di ogni panorama sono un frame di un rig COLMAP (`engine.panorama.rig_configs`) |
| `engine.panorama.split_panorama(path, folder=None, size=None, fov=100, faces=None)` | le facce di un solo panorama, scritte come file |
| `engine.panorama.face_maps(...)` | le mappe `cv2.remap` di una faccia |
| `engine.panorama.face_rotation(yaw, pitch)` | la rotazione dalla camera di una faccia al sistema del panorama |

**`chunk.add_photos(...)`** riconosce un obiettivo il cui nome nell'EXIF dice fisheye (`LensModel`,
o il modello della fotocamera), oppure una focale equivalente a 35 mm fino a 15 mm; il sensore
viene allineato con una sola focale (`RADIAL_FISHEYE`) a meno che una calibrazione non dica
altrimenti. Le proiezioni lontane dall'asse non vengono più tagliate al riquadro pinhole.

**Focale delle foto** (`Sensor.focal_source`): dall'equivalente 35 mm dell'EXIF (`exif`), altrimenti
dalla focale in mm sulla dimensione del pixel del sensore (`FocalPlaneXResolution`, `exif_mm`;
`io.exif.focal_px(info)`); le foto che non dicono né l'una né l'altra partono da un'ipotesi,
`core.camera.FOCAL_GUESS` (0,85 volte il lato lungo, un 31 mm su una camera 35 mm: telefoni e droni
sono più grandangolari, l'1,2 di COLMAP era troppo lungo per loro), `focal_source = "guess"`
(`Sensor.focal_guessed`), un avviso nel registro e una riga nel report. Quando l'allineamento
dall'ipotesi colloca meno del 90% delle foto viene rifatto da 0,75 e 1,4 volte (`engine.sfm.GUESSED_FOCAL_STARTS`)
e si tiene quello che ne colloca di più (`chunk.meta["sfm"]["focal_guess"]`); dopo l'allineamento la
focale è `aligned`.

**`engine.panorama.add_panoramas(...)`** prende foto equirettangolari (larghezza doppia
dell'altezza; le altre restano fuori) e scrive le facce di un cubo (`front`, `right`, `back`,
`left`, `up`, `down`, o quelle in `faces`): foto pinhole di `fov` gradi (più di 90: le facce vicine
si sovrappongono), `size` px di lato (predefinito: la risoluzione del panorama al loro centro), in
`facce_360/<faccia>/<panorama>.jpg` accanto ai panorami, un unico sensore `PINHOLE` fisso;
`camera.meta["panorama"]`, `meta["face"]`; il GPS del panorama è il riferimento delle sue facce.

**allineamento**: un rig per cartella `facce_360`, facce alla loro rotazione nota, senza
traslazione: tengono un solo centro e la loro rotazione relativa, la loro calibrazione non viene
affinata (nemmeno in `optimize_cameras`), le coppie di facce dello stesso panorama non vengono
abbinate. Le mappe di profondità accoppiano una faccia con le facce di altri panorami che guardano
fino a 50 gradi più in là (i panorami sono girati in qualunque modo).

## Media di PyArchInit

`PyArchInit.us_media(sito, area, us, unita_tipo=None)` e `site_media(sito)`: i media collegati a
un'unità stratigrafica o a un sito (`media_to_entity_table`), ciascuno con `id_media`, `filename`,
`filetype`, `mediatype`, `descrizione` e i percorsi completi dell'originale (`path`), della miniatura
(`thumb`) e della copia ridotta (`resize`) - None dove il file non è su questo computer o su un
archivio remoto.

## Mesh di altri programmi e taglio del modello

| Chiamata | Descrizione |
| --- | --- |
| `chunk.import_model(path, frame="world", offset=None, scale=1.0, up="auto", crs=None, keep=True, name=None)` | una mesh (OBJ, PLY, GLB/glTF, STL, OFF...) come modello del chunk, con colori e texture; il modello attuale conservato come versione |
| `io.mesh_import.import_model_chunk(doc, path, label=None, **kw)` | lo stesso in un nuovo chunk, tolto di nuovo se l'importazione fallisce; restituisce `(chunk, report)` |
| `io.mesh_import.read_mesh_file(path)` | la mesh di un file nelle sue coordinate: posizioni, facce, colori, coordinate di texture per angolo di faccia, pagine |
| `chunk.cut_model(point, normal, keep="above", thickness=None, step=None, count=None, out=None, as_version=True)` | taglia il modello con un piano in coordinate del mondo: una parte o una fetta come modello o in un file, le due parti o una serie di fette in file |
| `engine.mesh_cut.horizontal(z)`, `vertical(a, b)`, `through_points(p1, p2, p3)`, `dipping(point, dip_direction, dip)` | piani come `(punto, normale)` in coordinate del mondo |
| `engine.mesh_cut.clip(mesh, point, normal, keep, cap=False)`, `slab(...)`, `series(...)` | i tagli su un `MeshData` nel sistema del piano; `cap`: i solidi chiusi chiusi sul piano |
| `engine.mesh_cut.close_cut(mesh, point, inward)` | riempie gli anelli aperti da un taglio: contorni meno le cavità al loro interno, ogni solido sui suoi vertici |

**`chunk.import_model(...)`**: `frame="world"` legge il file nel sistema di riferimento del chunk
(scalato di `scale`, poi spostato di `offset`); `frame="internal"` nel sistema interno del chunk (il
suo `model.ply` modificato altrove). `up="auto"` porta i file glTF da Y in alto a Z in alto; il GLB
scritto da questo programma prende l'origine dal file JSON accanto. Un chunk senza foto, prodotti né
riferimenti prende le coordinate della mesh: il suo sistema interno parte da un'origine tonda sotto di
essa e `crs` ne indica il sistema di riferimento. Tutti gli oggetti del file formano una sola mesh, ogni
immagine di texture diventa una pagina (`model_texture.jpg`, `model_texture_1.jpg`, ...), i vertici
nella stessa posizione vengono uniti, i colori dei vertici di una mesh con texture vengono letti dalla
texture. Il report dà vertici, facce, pagine, `distance` dai dati del chunk in metri (0 quando si
sovrappongono) e `kept` (la versione conservata). Riga di comando: `ppg import-model`.

**`chunk.cut_model(...)`**: `keep` "above" è il lato verso cui punta la normale (per `vertical(a, b)` la
sinistra di chi cammina da a verso b), "below" l'altro, "slab" la fetta di spessore `thickness` attorno
al piano; senza `out` la parte diventa il modello (quello di prima conservato come versione), con `out`
(.ply o .obj) viene scritta lì in coordinate del mondo. "both" scrive `<out>_sopra` e `<out>_sotto`,
"series" fette di spessore `thickness` ogni `step` nella cartella `out` (`fetta_+0.500.ply`, lo
spostamento lungo la normale). Le facce attraversate dal piano vengono tagliate sul piano: nuovi vertici
sui lati attraversati, condivisi dalle due facce del lato, con ogni proprietà dei vertici e le
coordinate di texture interpolate. `cap=True` (il predefinito di `cut_model`, `--cap/--no-cap`) chiude ogni
solido chiuso sul piano: gli anelli di lati sul piano, percorsi come li orientano le facce, sono contorni
(antiorari visti dalla parte tenuta) o cavità (orari); ogni contorno meno le cavità al suo interno viene
triangolato sui suoi vertici, così unità accostate tengono i loro colori. Riga di comando: `ppg cut-model`.

## Scansioni laser

| Chiamata | Descrizione |
| --- | --- |
| `io.scans.read_ptx(path)` | le scansioni di un file PTX: la griglia di ogni scansione con la sua registrazione 4 x 4 (i ritorni vuoti restano fuori) |
| `io.scans.read_e57(path)` | le scansioni `data3D` di un file E57 con le loro pose, cartesiane o sferiche (extra `scans`: pye57) |
| `io.scans.read_scans(path)` | l'uno o l'altro lettore, dall'estensione del file |
| `io.scans.import_scans(doc, paths, label=None, crs=None, max_points=None)` | un nuovo chunk la cui nuvola densa è l'insieme delle scansioni nel loro sistema registrato; `meta["scans"]`, `meta["metric"]` |
| `doc.align_chunks(photo_chunk, [scan_chunk], method="points", fix_scale=True)` | la scansione sul chunk fotogrammetrico (registrazione globale, poi ICP); non serve quando entrambi sono nello stesso CRS |
| `io.scans.colour_from_photos(target, photos)` | i punti di `target` prendono il colore della foto allineata di `photos` che li vede più da vicino |

**`io.scans.read_ptx(path)`**, `read_e57` e `read_scans` restituiscono le scansioni di un file come
oggetti `Scan`: `xyz` registrate, `rgb`, `intensity` 0-1, `position` dello scanner.

**`io.scans.import_scans(...)`** conserva i colori, altrimenti l'intensità in grigio;
`meta["metric"]` vuol dire metri anche in coordinate locali (*Allinea chunk* senza scala lo accetta).

**`doc.align_chunks(photo_chunk, [scan_chunk], method="points", fix_scale=True)`**: sulla trincea
sintetica le quote concordano a 0,2 mm; in pianta i muri della nuvola densa spostano l'adattamento di
qualche millimetro.

**`io.scans.colour_from_photos(...)`** sceglie tra le foto dove il modello non nasconde il punto
(tolleranza 2 %).

## Esportazioni per il web

| Chiamata | Descrizione |
| --- | --- |
| `chunk.export_orthomosaic(path, region=None, cog=None, quality=85)` | l'ortofoto come Cloud Optimized GeoTIFF con la compressione `cog` |
| `chunk.export_dem(path, region=None, cog=None)` | il DEM come Cloud Optimized GeoTIFF |
| `io.web.export_cog(src, dst, compression="auto")` | qualsiasi GeoTIFF come Cloud Optimized GeoTIFF |
| `chunk.export_point_cloud("x.copc.laz")` | la nuvola densa come Cloud Optimized Point Cloud 1.0 |
| `io.copc.write_copc(path, xyz, rgb, classification, confidence, crs_wkt)` | lo scrittore COPC per punti qualsiasi |
| `chunk.export_model("x.glb")` | glTF binario con la texture (o i colori dei vertici) |
| `io.web.export_glb(chunk, path)` | lo stesso come funzione del modulo |
| `engine.normalmap.light_model(chunk, target_faces=50000, texture_size=4096, folder=None)` | un modello leggero per il web e i motori di gioco: `light.glb`, `light.obj` + `.mtl`, `light_color.jpg`, `light_normal.png` |
| `engine.normalmap.bake_maps(full_verts, full_faces, light_verts, light_faces, ...)` | la sola cottura delle mappe |
| `io.flythrough.orbit_video(chunk, path, kind=None, seconds=12, fps=25, size=(1280, 720), pitch=35, zoom=1, turns=1, backend="auto")` | un MP4 di una camera che orbita attorno al modello o alla nuvola |
| `chunk.export_3dtiles(folder, max_faces=150000, origin=None, texture_size=None, texel=None)` | Cesium 3D Tiles 1.1: `tileset.json` e tasselli GLB in un quadtree in pianta |
| `io.web.export_3dtiles` | lo stesso come funzione del modulo |
| `chunk.export_i3s(path, mode="global", max_faces=20000, texture_size=2048)` | pacchetto di scene layer I3S 1.7 Integrated Mesh (`.slpk`: ArcGIS Pro, ArcGIS Online ed Earth, CesiumJS, loaders.gl) |
| `io.i3s.export_slpk(chunk, path, ...)` | lo stesso come funzione del modulo |
| `io.i3s.read_slpk(path)` | rilegge un pacchetto (layer, nodi, geometrie) |

**`chunk.export_orthomosaic(..., cog=)`**, `export_dem` ed `export_cog` scrivono un Cloud Optimized
GeoTIFF (a tasselli, con overview, letto a pezzi attraverso la rete): `jpeg` (l'alfa dell'ortofoto
diventa una maschera), `webp` (conserva l'alfa), `zstd`/`deflate`/`lzw` senza perdita con il
predittore (in virgola mobile per i DEM).

**`chunk.export_point_cloud("x.copc.laz")`** scrive un LAZ 1.4 (formato di punto 7, confidenza come
extra byte) ordinato in un octree (ogni nodo un punto per cella di una griglia 128^3, il resto ai
suoi figli, fino a 100.000 punti), un chunk LAZ per nodo, il VLR `copc info` e l'EVLR della
gerarchia; QGIS, Potree e il `CopcReader` di laspy leggono solo ciò che mostrano.

**`chunk.export_model("x.glb")`** tiene le coordinate attorno al centro del modello (la precisione
singola conserva i millimetri), il centro e il CRS negli `extras` della scena e in `x.json`.

**`engine.normalmap.light_model(...)`**: decimazione quadrica (Open3D), facce in celle di un atlante
e, per ogni texel, la superficie leggera spostata lungo la sua normale sul modello completo - il suo
colore (texture o colori dei vertici) in `light_color.jpg`, la sua normale nello spazio tangente
della faccia leggera (x lungo U, y lungo V, verde verso l'alto come OpenGL, come vuole il glTF) in
`light_normal.png`; `light.glb` (materiale PBR con entrambe, coordinate locali), `light.obj` + `.mtl`
(`map_Kd`, `norm`).

**`engine.normalmap.bake_maps(...)`**: su una superficie increspata cotta su due triangoli le normali
decodificate stanno entro 3 gradi (mediana).

**`io.flythrough.orbit_video(...)`** disegna con VTK fuori schermo (con la texture) o con il renderer
software della vista 3D (punti campionati sulla superficie, con z-buffer), scrittore OpenCV (H.264 o
MPEG-4).

**`chunk.export_3dtiles(...)`**: a ogni livello il modello con meno facce (colori dei vertici,
clustering), le foglie a pieno dettaglio; la trasformazione della radice da est-nord-alto al centro
del modello alle coordinate geocentriche (pyproj; quote così come sono). `origin` (x, y, z nelle
coordinate del chunk): i tasselli invece in un sistema proprio, le coordinate meno `origin`, senza
trasformazione verso il globo e senza sistema di riferimento né origine scritti (il modello di un sito
web). `texture_size`: ogni tassello di un modello con la texture, anche i più grossolani, ne ha una propria
nel suo GLB, di al massimo quei pixel di lato, fatta dalla texture intera del
progetto per le facce di quel tassello, nitida come nel progetto; `texel` invece la dimensione media di un pixel, in
unità del modello. Dove la texture del progetto è più fitta o più rada della sua media lo sono anche i tasselli, dello
stesso fattore dappertutto. La dimensione a cui si è arrivati è negli `extras` del tileset: `texel` in media sulla
superficie, `texel_max` quella del tassello più grossolano, `enlarged` quante volte più grandi del voluto sono i pixel di
qualche tassello (1: niente di perso). Una faccia più lunga di un quinto di una texture (un modello semplificato, una scatola) viene tagliata lungo
gli spigoli che condivide, così niente si apre fra due facce; `extras.faces` è allora quante erano. Un tassello combacia con i vicini a ogni livello, una faccia
che nessuna foto ha visto ha il colore dei suoi vertici, e questi tasselli non hanno luci
(`KHR_materials_unlit`). Una pagina della texture che manca o non si legge lascia il modello con i colori dei vertici,
con un avviso nel log.

**`chunk.export_i3s(...)`** costruisce un quadtree in pianta con livelli di dettaglio (foglie con al
massimo `max_faces` facce, gli altri nodi raggruppati a quel numero, una radice senza mesh), ogni
nodo con una texture propria, una potenza di due dimensionata su ciò che mostra fino a
`texture_size` (una foglia le cui facce stanno insieme nella texture del modello, come con una
mappatura ortofoto, prende quella parte così com'è e cuoce accanto solo le sue poche altre facce; le
altre foglie cuociono le pagine della texture o i colori dei vertici faccia per faccia; gli altri nodi
proiettano sul modello), pagine di nodi, buffer di geometria gzip, la tabella degli hash MD5 dei
percorsi per ultima; `mode="global"` WGS84 con riquadri orientati est-nord-alto e normali
geocentriche, `mode="local"` il CRS proiettato del chunk (serve un codice EPSG in metri).

## Il rilievo come sito web

Una cartella che qualunque server statico può pubblicare (GitHub Pages, Cloudflare Pages, una cartella
di un server web): i prodotti dei chunk e una pagina che li mostra in pianta e, per i modelli 3D, in una
vista 3D. Sul server non va
installato nulla e la pagina non chiede niente fuori dalla propria cartella (nessun CDN).

| Chiamata | Descrizione |
| --- | --- |
| `document.export_site(folder, chunks=None, products=None, frame="local", title=None, description=None, language=("it", "en"), quality=85, model_texture=1024, model_faces=150000, progress=None, budget_mb=500, cloud_points=3000000, cloud_copc=True, labels=None, dates=None, timeline=None, people=False, unit_records=None, usm_heights="none", paradata=None, page=None)` | il sito dei chunk (oggetti, chiavi o etichette, o chunk di altri progetti; predefinito ogni chunk con qualcosa da pubblicare); restituisce il percorso di `site.json`. Dalla 1.10.0 la nuvola, le sezioni, le date, il limite di dimensione (sotto); dalla 2.1.0 i nomi delle persone (`people`), le schede delle unità (`unit_records`, `usm_heights`) e il prodotto `proxies` (sotto); dalla 2.4.0 i paradati, gli allegati e la licenza (`paradata`) e il prodotto `looks` (sotto); dalla 2.5.0 la pagina che presenta il sito (`page`, sotto) |
| `io.site.build_notes(manifest)` | dalla 1.10.0: quello che la costruzione ha ridotto o lasciato fuori (`build.notes` di `site.json`, pubblicate con il sito; dalla 2.0.0 dell'errore di un plugin danno solo il tipo, il suo testo è nel log del programma) |
| `io.site.chunk_date(chunk)` | dalla 1.10.0: la data di un rilievo, `AAAA-MM-GG`: quella impostata sul chunk (`archaeo.timeline.set_phase_date`), altrimenti la prima delle sue foto |
| `io.site.export_site(document, folder, ...)` | lo stesso come funzione di modulo |
| `io.site.server(folder, host="127.0.0.1", port=0, ranges=True)` | un server statico con richieste HTTP a intervalli (range) per la cartella di un sito, non avviato (`serve_forever()`, `shutdown()`, `server_close()`); `port=0` una porta libera, in `server_address`; `ranges=False` risponde con i file interi, come un host senza richieste a intervalli |
| `io.site.Preview(folder, host="127.0.0.1", port=0, ranges=True)` | lo stesso server in un suo thread: `.start()`, `.url`, `.port`, `.stop()` (il thread concluso, la porta liberata); l'anteprima della finestra |
| `io.site.record_site(document, manifest, options, sources)`, `site_record(document)`, `site_stale(document, record)` | l'ultimo sito costruito tenuto in `document.meta["web_site"]` (cartella relativa al progetto quando sta lì, scelte, ora, dimensione, lo stato dei suoi prodotti da `site_sources(document, chunks, products)` preso prima della costruzione); `site_stale` elenca i prodotti ricostruiti o cambiati da allora |
| `ppg web build project.ppg CARTELLA [--chunk C]... [--frame local\|crs] [--title T] [--description D] [--language it\|en]... [--product orthomosaic\|dem\|units\|drawings\|model\|cloud\|sections\|proxies\|looks]... [--quality Q] [--model-texture 1024] [--budget 500] [--cloud-points 3000000] [--no-copc] [--date CHUNK=AAAA-MM-GG]... [--label CHUNK=TESTO]... [--timeline] [--pyarchinit [--url URL] [--paradata]] [--people] [--usm-heights none\|relative\|absolute] [--page\|--no-page]` | riga di comando: il sito scritto, e quello che la costruzione ha ridotto; `--chunk ALTRO.ppg:ETICHETTA` prende un chunk di un altro progetto; dalla 2.1.0 `--pyarchinit` le schede delle unità dal database del `config.cfg` di PyArchInit (o `--url`: un percorso SQLite o un URL SQLAlchemy), con `records: N of M units` e le unità senza scheda stampate - codice di uscita 1, niente costruito, quando il database non si legge; `--people` i nomi delle persone; `--usm-heights` le quote delle USM (predefinito `none`); dalla 2.4.0 `--paradata` (spenta in partenza) i paradati, gli allegati e la licenza, con quello che è stato pubblicato, lasciato fuori e trattenuto stampato; dalla 2.5.0 la pagina che il progetto ha va con il sito, quando è accesa, `--no-page` la lascia fuori |
| `io.site_page.normalise(data)`, `add_image(document, src)`, `image_folder(document)`, `names_public(page)` | dalla 2.5.0: il contenuto della pagina che presenta il sito con tutte le chiavi (sotto); un'immagine copiata nel progetto senza i suoi metadati, di cui restituisce il nome (`ValueError` per un SVG, un file illeggibile o troppo grande, un progetto mai salvato); dove stanno quelle immagini; i nomi, il numero di fotografie di persone e se ci sono contatti |
| `io.site.preview_page(document, folder, page, images, options, built=None, keep=None)`, `page_clash(folder, languages)` | dalla 2.5.0: la sola pagina scritta in `folder`, per guardarla prima di una costruzione (restituisce le note di quello che è rimasto fuori; `keep`: una cartella dove le immagini fatte per le schede restano per la volta dopo); i file dell'utente nella cartella di un sito dove andrebbe la pagina |
| `io.site_records.published_columns(people=False)` | dalla 2.1.0: le colonne di `us_table` che un sito pubblica (101, poi `schedatore`, `direttore_us`, `responsabile_us` con `people`); `RECORD_FIELDS` (i gruppi), `PEOPLE_COLUMNS`, `NEVER_COLUMNS` (27), `USM_HEIGHTS` (`"none"`, `"relative"`, `"absolute"`) |
| `io.site_records.match_unit(rows, sito, area, tipo, us)` | dalla 2.1.0: la riga di `us_table` di un'unità, come `Found` (`row`, `step`: 0 nessuna, 1 area e tipo, 2 solo area, 3 ogni area; `reason`: `"no number"`, `"no site"`, `"no row"`, `"several rows"`; `ignored`) |
| `io.site_records.unit_sites(document, chunks=None)` | dalla 2.1.0: i siti delle cui righe possono essere le unità dei chunk (quello di ogni poligono e contorno, altrimenti `document.meta["sito"]`; anche quello del progetto quando un chunk ha volumi); mai uno vuoto |
| `io.site_records.match_report(document, chunks, rows, *, read=True, products=None)`, `summary(report)` | dalla 2.1.0: come le unità corrispondono alle righe, senza scrivere niente (un dizionario per unità: `chunk`, `what`, `label`, `step`, `reason`, `ignored`; `read=False` i volumi non letti, come conta il pannello); `summary` dà `(abbinate, totale)` |
| `io.site_volumes.thin_volume(mesh, target_faces)` | dalla 2.1.0: un volume di unità sfoltito per il sito, chiuso e con il suo spessore: `(mesh, how)`, `how` fra `"kept"`, `"quadric"`, `"regrid"`, `"dropped"` (mesh None); `VOLUME_FACES` (20.000), `CHUNK_VOLUME_FACES` (600.000) |
| `PyArchInit.us_rows(sites)` | dalla 2.1.0: le righe di `us_table` dei `sites` (ognuno letto una volta, senza spazi; uno vuoto lasciato fuori; un solo testo è un sito), mai una richiesta senza sito |
| `io.site_paradata.chunk_paradata(records, rows, *, frame, dz, fixed, usm_heights, people, scrub, held_sites=frozenset())` | dalla 2.4.0: i paradati di `rows` (`us_table`) collegati alle unità con la scheda di un chunk (`records`, un `io.site_records.ChunkRecords`), o None: un `ChunkParadata` (`nodes`, `edges`, `rests_on`, `records`, `media_of`, `generic`, `report`, `kept_rows`); le righe di un sito in `held_sites` non sono mai raggiunte |
| `io.site_paradata.edge_type(source_tipo, target_tipo)`, `node_kind(tipo)`, `canonical_type(tipo)`, `is_paradata(row)`, `edges(rows)` | dalla 2.4.0: l'arco dell'Extended Matrix fra due tipi di `unita_tipo` (la prima di `EDGE_RULES` che corrisponde in questo verso, altrimenti `GENERIC`, `"generic_connection"`), il tipo di un nodo (`document`, `extractor`, `combiner`, `property`, `hypothesis`, `unit`), un tipo scritto come lo scrive PyArchInit (`PARADATA_TYPES`: `DOC`, `Extractor`, `Combinar`, `property`), i legami scritti nei rapporti; `DATA_MODEL` `"1.6.72"` |
| `io.site_paradata.SiteParadata`, `ParadataSource`, `embargo_in_force(site, today)`, `licence_of(sites)` | dalla 2.4.0: la licenza, gli embarghi e gli autori di un sito (`held`, `problem`, `embargo`: l'ultima data di fine); quello che PyArchInit dà a un sito oltre le schede (`media`, `sites`, `today`, `problems`); se i paradati di un sito sono trattenuti; l'unica licenza dei siti, `(dict, "")` o `(None, "several licences")` |
| `io.site_media.Attachments(folder, rel, scrub)` | dalla 2.4.0: gli allegati di un chunk in `folder/media/`: `add(item)` (un elemento di `PyArchInit.media_rows`; la sua chiave `k`, o None quando resta fuori), `write()` (`media.json`), `items`, `report`, `uncleaned`, `refused` |
| `io.site_media.clean_image(src, dst_stem, side=2048)`, `clean_pdf(src, dst)`, `kind_of(path, mediatype=None)`, `looks_active(path)`, `pdf_active(path)` | dalla 2.4.0: un'immagine ricodificata senza i suoi metadati (`.jpg`, o `.png` con trasparenza; `ValueError` quando non si legge); un PDF riscritto senza i suoi metadati (`False` quando non si può: pypdf assente, cifrato, rovinato, immagini JPEG 2000); `"active"`, `"pdf"`, `"image"` o `"file"` dal nome; un file che comincia come HTML, SVG o XML; un PDF con script, azioni, file incorporati, contenuti multimediali o XFA; `ACTIVE_TYPES`, `IMAGE_SIDE` (2048), `THUMB_SIDE` (256) |
| `io.site_reconstructions.look_of(chunk, entry)`, `present(chunk)`, `check(chunk, kept, notes, scrub=None)`, `write(...)`, `repack_glb(data, translation, name)` | dalla 2.4.0: l'aspetto di una voce dei volumi quando è valido (sotto), le voci che ne hanno uno, quali vanno nel sito (entro i limiti), i file scritti (`looks/<k>.glb`, `looks/<k>.png`, `looks.json`), un GLB pulito (niente `extras`, nomi, generatore o copyright, estensioni tenute solo da `EXTENSIONS`, le sue immagini ricodificate); `LOOK_SIDE` (1024), `CHUNK_LOOK_BYTES` (60 MiB), `MAX_POSITION` (100 km) |
| `PyArchInit.media_rows(id_us, problems=None)` | dalla 2.4.0: gli allegati delle unità `id_us` come li collega PyArchInit (`media_to_entity_table`, `entity_type` `US`): `id_us` -> `[{"id_media", "filepath", "filetype", "mediatype", "descrizione", "original", "resize", "thumb", "remote"}]` nell'ordine di `id_media`, i file su questo computer o None; un allegato i cui file il sistema rifiuta di guardare resta fuori da solo, `"attachment not readable: <motivo>"` (mai il percorso) aggiunto a `problems`; solo lettura |
| `PyArchInit.paradata_source(rows, sites, today=None)` | dalla 2.4.0: un `io.site_paradata.ParadataSource` per `export_site(paradata=)`: gli allegati delle unità delle righe e l'archivio dei paradati di ogni sito (`pyarchinit.paradata_store.store_path`, `read_site_paradata`); un database senza le tabelle dei media non dà allegati e dà un problema, non un errore |
| `pyarchinit.paradata_store.store_path(db, sito)`, `read_site_paradata(path, *, postgres=False)`, `workspace_root()`, `store_name(sito)` | dalla 2.4.0: dove PyArchInit tiene l'archivio dei paradati di un sito (accanto a un database SQLite; `<radice>/<host>_<porta>_<database>/<sito>/` per PostgreSQL, la radice da `PYARCHINIT_WORKSPACE_DIR`, dall'impostazione di QGIS `pyarchinit/paradata_workspace`, altrimenti `~/pyarchinit/pyarchinit_DB_folder`), letto con la sola libreria standard: None quando non c'è, un `SiteParadata` trattenuto quando non si colloca o non si legge |
| `ppg web serve CARTELLA [--port 8765] [--host 127.0.0.1] [--open] [--no-ranges]` | riga di comando: il sito servito per guardarlo, su questo solo computer se `--host` non dice altro; `--no-ranges` per vedere la pagina come su un host senza richieste a intervalli |

**La cartella**: `index.html`, `site.json` (il manifesto: formato `ppg-site` versione 1, titolo, lingue,
sistema, i chunk ciascuno con la sua estensione e i suoi livelli), `app/` (la pagina: moduli ES semplici,
OpenLayers in `app/vendor/` con la sua licenza e `app/THIRD_PARTY.txt`), `data/` (`data/1/`, `data/2/`...
con più chunk): `ortho.tif` (Cloud Optimized GeoTIFF, WebP con il suo alfa), `dem.tif` (COG float32,
deflate), `dem_hillshade.tif` (il rilievo ombreggiato, COG a 8 bit, trasparente dove il DEM è vuoto),
`units.geojson` (le unità stratigrafiche della pianta con i loro attributi, una `label` e `area_m2`),
`drawings.geojson` (quote, linee di rottura, punti di misura e i disegni liberi, ogni elemento con il suo
`layer`), `model/` (il modello 3D in 3D Tiles 1.1: `tileset.json`, `tiles/*.glb`, ognuno con la sua texture), dalla 1.10.0
`cloud/` e `cloud.copc.laz` (la nuvola di punti), `sections/` e `sections.geojson` (le sezioni e i prospetti) e
`plugins/<plugin>/` (quello che aggiungono i plugin), dalla 2.1.0 `records.json` (le schede delle unità) e
`proxies.glb` con `proxies.json` (i volumi delle unità).
`products` sceglie fra `"orthomosaic"`, `"dem"` (con il suo rilievo), `"units"`, `"drawings"`, `"model"`, `"cloud"`,
`"sections"`, `"proxies"` (dalla 2.1.0); in partenza tutto quello che il chunk ha tranne la nuvola, che va solo se richiesta.
`model_texture` è il lato massimo della texture di un tassello del modello (predefinito 1024, al massimo 2048:
circa 6 e 22 MB su una scheda grafica; sotto 256 è rifiutato; la nitidezza è quella del progetto in ogni caso, un tassello più piccolo mostra
solo meno; `None` o `--model-texture 0` per
i soli colori dei vertici); `model_faces` le facce di un tassello. Un chunk senza modello non ha la vista 3D.
La cartella dei tasselli prende il nome dal loro contenuto (`data/model-<sigla>`): un modello cambiato, anche di poco,
viene pubblicato di nuovo per intero, tutti i suoi tasselli.

**`frame="local"`** (predefinito) toglie a ogni coordinata un'origine al centro del rilievo (metri
interi) e a ogni quota il metro intero sotto la cella più bassa dei DEM (letti per intero: nessuna cella
è sotto zero; senza DEM vale il vertice più basso dei modelli, senza né l'uno né gli altri la quota più
bassa disegnata), e non scrive alcun sistema di riferimento: i raster non ne hanno, i GeoJSON non hanno
`crs`, `site.json` ha `"crs": null`, i tasselli del modello sono negli stessi metri locali senza
trasformazione verso il globo, e l'origine non è scritta da nessuna parte. Un punto misurato sul modello e
in pianta ha le stesse coordinate e la stessa quota. Distanze, aree e dislivelli restano veri; dove si trova il sito non esce
dal computer. **`frame="crs"`** tiene le coordinate e il sistema di riferimento dei chunk: una scelta da
fare sapendolo (il tileset del modello è allora quello di `export_3dtiles`, sul globo, con il centro del
modello in `origin` del suo livello). In entrambi i casi le foto non vengono mai copiate, nessun tag dei raster di origine
arriva al sito, e ogni testo scritto dall'utente (gli attributi e i loro nomi, i nomi di chunk, layer e disegni, titolo
e descrizione) che contiene il percorso di un computer è ridotto al suo ultimo nome.
Un valore che non è un testo, un numero, una lista né un dizionario (un `Path`, una data) viene pubblicato come il
suo testo, ripulito allo stesso modo.
Dalla 2.0.0 i nomi delle persone non vengono pubblicati: un attributo di `assistant.privacy.PEOPLE_FIELDS`
(`schedatore`, `direttore_us`, `responsabile_us`, `disegnatore`, `responsabile`, `responsabile_scheda`,
`compilatore`, `nome_compilatore`, `team_members`, `draa`) o di `ACCOUNT_FIELDS` (l'account di chi ha scritto la
scheda: `last_modified_by`, `created_by`, `updated_by`, `editing_by`) resta fuori da ogni elemento - unità, quote,
linee, punti, disegni liberi e i layer importati tra questi, i disegni dei prospetti - e da quello che danno i
plugin, anche dentro un valore che è un dizionario o una lista. `assistant.privacy.is_people_field(nome)` e
`is_account_field(nome)` riconoscono un attributo così dal nome: le sue lettere e cifre, maiuscole o minuscole e
qualunque cosa ci sia in mezzo (`Direttore US`, `nomeCompilatore`), o quello che ne tiene uno shapefile
(`responsabi`, `nomeCompil`, `responsa_1`); un nome che dice di più (`disegnatore2`) è un altro attributo. Un nome scritto altrove
(un titolo, una descrizione, un'etichetta, una nota, un altro attributo) viene pubblicato com'è scritto. Le versioni
dalla 1.9.0 alla 1.10.2 pubblicavano quegli attributi con gli altri
([Nomi delle persone](gui/web-publish.it.md#nomi-delle-persone)). Dalla 2.1.0 `people=True` (`--people`, la casella
*Nomi delle persone*) li pubblica, anche nelle schede delle unità; `site.json` dice quale (`"people"`). Gli account
non vengono mai pubblicati.
I chunk di un sito devono avere un solo sistema di riferimento, in metri (un sistema in gradi è
rifiutato).

**La cartella non è mai di qualcun altro**: una cartella che contiene altro da un sito costruito da
questo programma è rifiutata (`FileExistsError`) e lasciata com'è; ricostruendo si sostituiscono
`index.html`, `site.json`, `app/` e `data/` e ogni altro file resta (un `CNAME`, un `_headers`).

**La pagina**: ortofoto, rilievo ombreggiato, unità e disegni con l'elenco dei livelli; un clic dà le
coordinate, la quota del DEM in quel punto e gli attributi di ciò che c'è sotto; distanza e area misurate
in pianta; italiano e inglese. Con un modello, una scheda **3D** (three.js e 3DTilesRendererJS, caricati
solo quando la scheda si apre): i modelli dei chunk, senza globo, Z in alto; trascinare per ruotare, tasto
destro o due dita per spostare, rotella o pizzico per avvicinarsi, *Vista iniziale* per tornare. Un clic
sul modello dà X, Y e quota del punto; *Distanza* misura una polilinea presa sul modello (lunghezza 3D,
lunghezza in pianta, dislivello dal primo all'ultimo punto), *Area* un poligono (superficie 3D - l'area del
poligono sul suo piano medio -, superficie in pianta, perimetro); un doppio clic o *Fine* chiude la misura,
Esc la annulla, *Cancella* la toglie. I punti si prendono sui tasselli mostrati, i più fini caricati dove ci
si è avvicinati: avvicinarsi ai punti da misurare per avere il millimetro. Legge i raster a pezzi (richieste a intervalli), che quasi ogni host statico
serve; un file aperto dal disco (`file://`) non funziona, per questo c'è `ppg web serve`.
Su un host che risponde invece con il file intero la pagina lo dice e scarica per intero ogni raster
sotto i 50 MB; uno più grande non viene scaricato, e il suo livello è nominato nell'avviso e lasciato fuori. La pagina legge
i GeoTIFF scritti da questo programma, non un GeoTIFF qualunque.

**La nuvola di punti** (dalla 1.10.0, `products` con `"cloud"`, `--product cloud`): la nuvola densa in 3D Tiles di
punti in `data/cloud/` - l'octree dell'esportazione COPC (un nodo tiene un punto per ogni cella di una griglia di 128
celle sopra di lui, i figli gli altri), ogni nodo un tassello raffinato aggiungendo i figli - letta dallo stesso
renderer del modello: la scheda 3D elenca *Modello* e *Nuvola di punti*, ognuno con la sua spunta (la nuvola parte
nascosta quando c'è un modello), i punti più fini si caricano avvicinandosi, e un clic o una misura prende un punto
della nuvola come sul modello. Gli stessi punti vanno in `cloud.copc.laz` da scaricare (QGIS, CloudCompare, Potree;
`cloud_copc=False`, `--no-copc` lo lascia fuori), nel sistema del sito. Al massimo `cloud_points` punti (3 milioni:
quello che un browser disegna senza fatica), meno per restare nel limite di dimensione: una scelta a caso su tutta la
nuvola. Perché non il COPC letto nella pagina: servirebbero WebAssembly permesso dalla politica della pagina, le
richieste a intervalli dall'host, un'altra libreria con il suo decodificatore e un secondo modo di caricare e prendere
i punti; i tasselli sono file piccoli letti interi e hanno tutto in comune con il modello.

**Sezioni e prospetti** (dalla 1.10.0, `"sections"`): ogni sezione e prospetto del chunk (*Prospetti e sezioni*) in
`data/sections/<n>/`: la sua ortofoto (COG, WebP) e il suo disegno (`drawing.geojson`: il profilo dove il piano taglia
il modello, le unità, le pietre, le linee, i punti e le quote disegnati sopra) nei metri `(u, v)` del prospetto, e lo
stesso disegno come `drawing.svg` a una scala di disegno con la griglia delle quote. La sua traccia in pianta (la
linea dove il piano incontra il terreno, l'arco di un cilindro) è in `sections.geojson`. La pagina ha una scheda
**Sezioni**: l'elenco delle sezioni, ognuna sul suo piano con spostamento e zoom, un clic che dà `u` e `v` (la quota
quando il prospetto tiene le quote) e gli attributi, distanze e aree misurate sul piano; *Mostra in pianta* ne disegna
la traccia sulla pianta, e un clic su una traccia in pianta apre la sua sezione. Nel sistema locale `v` e ogni quota
di un disegno sono abbassate della base delle quote del sito, come il DEM.

**Più date** (dalla 1.10.0): chunk dello stesso luogo rilevati in giorni diversi - di un progetto, o chunk di altri
progetti passati come oggetti (`chunks=[a, altro_doc.chunks[1]]`, `--chunk altro.ppg:Rilievo 2`), tutti in uno stesso
sistema (una georeferenziazione comune o chunk allineati) - vanno come voci di un solo sito con la loro data. `dates`
(`{"Rilievo 1": "2025-06-02"}` per etichetta o chiave, o `[(chunk, "2025-06-02"), ...]`; `--date CHUNK=AAAA-MM-GG`)
dà le date e accende `timeline`; `timeline=True` (`--timeline`) prende la data impostata su ogni chunk, altrimenti la
prima delle sue foto, e rifiuta un chunk senza. `labels` (`--label CHUNK=TESTO`) dà il nome dei chunk nella pagina.
`site.json` riceve una `timeline` (`[{"date", "label", "chunks"}]`, i chunk di una data insieme); la pagina mostra
una data alla volta, la più recente per prima, con un cursore e un pulsante per data che cambiano pianta, vista 3D e
sezioni, la vista ferma dov'è (una sola origine locale per tutte le date).

**Il limite di dimensione** (dalla 1.10.0): `budget_mb` (500 MB, `--budget`; `None` o 0 nessun limite) è la
dimensione del sito intero. I raster, le sezioni, i disegni e la pagina vanno come sono; il modello e la nuvola si
dividono quello che resta in proporzione a quanto prenderebbero: i pixel della texture del modello
diventano più grandi e le sue facce meno (raggruppamento dei vertici, la texture rifatta per loro:
`export_3dtiles(..., texel=T, max_total_faces=N)`), la nota dice quanti millimetri ha un pixel in
media (e il più grande, dove una parte è molto più grossolana) e se il motivo è il limite o la misura dei tasselli, e la nuvola ha meno punti. Qualunque sia il
limite, un modello non supera mai 4 milioni di facce al dettaglio pieno, 2048 pixel la texture di un tassello o 500 000
facce un tassello, né una nuvola `cloud_points`. Quello che è stato ridotto è in `site.json` (`build`: `budget`,
`size`, `reduced` - chunk, prodotto, cosa, da, a, perché - e `notes`), stampato da `ppg web build` e scritto nel
pannello Log.

**Schede delle unità** (dalla 2.1.0, `unit_records`): le righe di `us_table` di PyArchInit - lette da chi chiama, il
sito non si collega mai a un database: `PyArchInit.us_rows(io.site_records.unit_sites(doc))` - e ogni unità della
pianta, ogni contorno di unità di una sezione o di un prospetto e ogni volume che corrisponde a una sola di esse ha la
sua scheda in `data/[<n>/]records.json` (`{chiave: {"title", "groups": [{"name", "fields": [[colonna, valore],
...]}], "relations": [[tipo, us, area, chiave o null]]}}`), e `record` (la sua chiave) sul suo elemento; `site.json`
dà a ogni chunk con schede `records` (`url`, `count`) e i titoli dei gruppi (`record_groups`). Il sito di un'unità è
il suo, altrimenti `document.meta["sito"]`; l'abbinamento (`io.site_records.match_unit`) non tira mai a indovinare:
più righe, nessuna scheda. Le colonne sono quelle di `published_columns(people)`; una colonna che il programma non
conosce non viene mai pubblicata. I rapporti vengono da `rapporti`; un rapporto verso un'unità del sito porta la sua
chiave. Quote: nel sistema locale quelle assolute abbassate della base delle quote del sito, come il DEM, e lasciate
fuori quando niente la fissa; quelle relative come sono scritte; `quota_min_usm` e `quota_max_usm` secondo
`usm_heights` - `"none"` (predefinito, fuori), `"relative"` (come sono scritte) o `"absolute"` (come le assolute);
nel sistema `crs` tutte come sono scritte. Le schede sono una fotografia della costruzione: si aggiornano costruendo
di nuovo. `None` (il predefinito): nessuna scheda, e un sito costruito di nuovo senza non ha `records.json`, né
`record`, né `records` in `site.json`. Quello che il pannello mostra e chiede:
[Schede e volumi delle US](gui/web-publish.it.md#schede-e-volumi-delle-us).

**Volumi delle unità** (dalla 2.1.0, `"proxies"`, preso in partenza per un chunk che li ha): i volumi di
`chunk.meta["proxies"]` sfoltiti a circa 20.000 facce ciascuno e 600.000 per chunk (ogni solido tenuto chiuso, uno
strato sottile tenuto spesso), in `proxies.glb` (un nodo per unità, con il nome della sua chiave, nel sistema e negli
assi delle tile del modello, sotto i 25 MiB) e `proxies.json` (etichetta, unità, volume, area, sommità e base nel
sistema del sito, colore, gruppo, `name`, `family`, `parts` - i pezzi di un'unità, ognuno un nodo suo, `record`, `approximate` quando il volume è una stima); nessun percorso di file, nessun id, non il `sito` di una voce. Un volume
prende la scheda del poligono del suo chunk con lo stesso tipo e numero. Un volume il cui file manca o non si legge,
o che non si riesce a sfoltire, resta fuori con una nota. Nel sistema locale i volumi fissano la base delle quote
dopo i DEM, i modelli e le nuvole. La scheda 3D ha il livello *Volumi delle US* con la sua legenda; un plugin può
raggruppare le unità (`unit_groups`, aggancio al sito 3) e dar loro un nome (`unit_names`, aggancio al sito 4; [Plugin](plugins.it.md#nel-sito-web-di-un-rilievo)). Dalla
2.1.0 un volume fatto dalle unità disegnate registra il sito della sua unità, altrimenti quello del progetto (non più
il primo sito del database).

```python
from pyarchinit_photogrammetry.io import site_records
from pyarchinit_photogrammetry.pyarchinit import PyArchInit

rows = PyArchInit.connect().us_rows(site_records.unit_sites(doc))
print(site_records.summary(site_records.match_report(doc, None, rows)))   # (abbinate, totale)
doc.export_site("sito_schede", unit_records=rows, usm_heights="relative")
```

**Paradati, allegati e licenza** (dalla 2.4.0, `paradata`, solo con `unit_records` - senza, una nota, e niente
di questo pubblicato): `paradata` è quello che restituisce `PyArchInit.paradata_source(rows,
io.site_records.unit_sites(doc))`. Ogni chunk riceve i paradati collegati alle sue unità con la scheda
(`io.site_paradata.chunk_paradata`: da quelle unità in avanti lungo i legami di `rapporti`, con il tipo dato dalle
regole dell'Extended Matrix del modello dei dati 1.6.72 come le legge PyArchInit; un'unità o un'ipotesi raggiunta è un
capolinea) in `data/[<n>/]paradata.json` (`nodes`: chiave -> `{"kind", "label", "record", "media"}`, i nodi dei
paradati con le chiavi `p1`, `p2`..., le unità raggiunte che il sito non pubblica `x1`, `x2`... senza scheda;
`edges`: `[da, a, tipo]`; `rests_on`: chiave di un documento -> le ipotesi che si basano su di esso), le loro schede
dopo quelle delle unità in `records.json` (`records.count` conta ancora le unità), e gli allegati di ogni unità con
la scheda e di ogni nodo dei paradati puliti (`io.site_media.Attachments`) in `data/[<n>/]media/<k>.<ext>` (con le
loro miniature `<k>-t.jpg` o `.png`) e `media.json` (`{"media": {k: {"type", "file", "thumb", "caption",
"bytes"}}}`; `type` è `image`, `video`, `pdf` o `file`, la miniatura di un video larga 640 pixel); una scheda o un nodo elenca i suoi allegati in `media`, e il chunk in `site.json` riceve `paradata` e
`media` (`url`, `count`, e i `bytes` degli allegati). Il contenuto attivo e le immagini che non si leggono restano
fuori, i file senza pulitore sono pubblicati come sono. I paradati di un sito sotto un embargo in vigore, o il cui
archivio non si è potuto collocare o leggere, restano fuori; gli allegati delle sue unità no. `site.json` riceve
`licence` (`{"spdx", "url"}`, l'url solo se `https://`) e, con `people`, `authors` (dei siti non trattenuti). Quello
che è stato tenuto, lasciato fuori, trattenuto o pubblicato con i suoi metadati va nel file nascosto
`.ppg-site-report.json` (`io.site.REPORT`), scritto per ultimo e mai pubblicato: `site_publish.plan` lo legge per
quello che diventa pubblico. None (il predefinito): niente di tutto questo, il sito come senza. Quello che il
pannello mostra e chiede: [Ricostruzioni, paradati e allegati](gui/web-publish.it.md#ricostruzioni-paradati-e-allegati).

```python
from pyarchinit_photogrammetry.io import site_records
from pyarchinit_photogrammetry.pyarchinit import PyArchInit

pa = PyArchInit.connect()
sites = site_records.unit_sites(doc)
rows = pa.us_rows(sites)
doc.export_site("sito_paradati", unit_records=rows, paradata=pa.paradata_source(rows, sites))
```

**Gli aspetti delle ipotesi** (dalla 2.4.0, `"looks"`, preso in partenza per un chunk che li ha, con `"proxies"`):
un'ipotesi ricostruttiva fra `chunk.meta["proxies"]` può avere un aspetto, scritto da un plugin (blender-em) nella sua
voce:

```python
entry["look"] = {
    "version": 1,
    "model": "looks/a.glb",            # il binario glTF, relativo alla cartella proxies/ del chunk, al suo interno
    "plan": "looks/a.png",             # l'immagine vista dall'alto, per la pianta
    "plan_bounds": [xmin, ymin, xmax, ymax],   # dove sta l'immagine, nelle coordinate del chunk
    "origin": [x, y, z],               # il punto a cui sono relative le posizioni del GLB (zeri se manca)
    "epoch": "...",                    # facoltativo
}
```

Il GLB ha la Y in alto (come glTF), le posizioni relative a `origin` (un float32 non tiene le coordinate vere: una
posizione a più di 100 km da esso fa rifiutare l'aspetto), è autosufficiente (niente `uri`), le sue texture JPEG o
PNG dentro di lui, nessuna estensione che la pagina non sa leggere senza un decodificatore (niente Draco, meshopt,
Basis o WebP). Un aspetto va nel sito quando ha al massimo 20.000 facce e texture e immagine della pianta di al
massimo 4096 pixel per lato, tocca la scatola del suo volume allargata del 10 %, ogni file sta sotto i 25 MiB e gli
aspetti del chunk restano sotto i 60 MiB (le texture più grandi si dimezzano, con una nota, finché gli aspetti di un
chunk superano la sua parte dei 32 milioni di pixel che tutti i chunk hanno insieme; quello che a un chunk non serve va ai
successivi); ogni altro resta fuori con una nota e il suo volume resta trasparente. Ogni
aspetto è pulito (`repack_glb`) e scritto come `data/[<n>/]looks/<k>.glb` e `looks/<k>.png` con `looks.json` (`key`,
`model`, `plan`, `bounds`, `footprint`, `group`, `record`); il suo volume in `proxies.json` riceve `"look": true`.

**La pagina iniziale** (dalla 2.5.0, `page`): il contenuto di una pagina che presenta il sito, tenuto dalla finestra in
`document.meta["site_page"]` e passato così com'è. Quando il suo `enabled` è vero, `index.html` è quella pagina nella
prima lingua (`en.html` o `it.html` l'altra, le sue immagini e i colori in `page/`) e il visualizzatore è `map.html`,
che prende la vista e la lingua dal suo indirizzo: `map.html?view=3d&lang=en` (`view`: `plan`, `3d`, `sections`,
`looks`; un valore sconosciuto è ignorato). La pagina è HTML senza script. Le sue chiavi: `title`, `subtitle`,
`description`, `licence`, `citation`, `contacts` (ognuna `{"it", "en"}`), `hero`, `hero_is_reconstruction`, `logo`,
`theme` (`"light"`, `"warm"`), `accent` (`"#rrggbb"`), `cards` (`plan`, `3d`, `sections`, `looks`: una figura), `people`
(`name`, `role`, `institution`, `photo`, `link`), `logos` (`image`, `name`, `link`) e `surveys` (chiave del chunk ->
`{"it", "en", "date"}`; senza `date` quella del chunk, vuota per nessuna); un'immagine è un nome restituito da
`add_image`. `site.json` riceve `page` (quante persone e fotografie, se ci sono contatti, mai quali). Un'immagine o un
collegamento che non può uscire resta fuori ed è scritto in `build.notes`. Un file dell'utente dove deve andare la
pagina ferma la costruzione (`FileExistsError`). None (predefinito), o non accesa: il sito come senza. Che cosa chiede
la finestra e che cosa diventa pubblico: [La pagina iniziale del sito](gui/web-publish.it.md#la-pagina-iniziale-del-sito).

```python
from pyarchinit_photogrammetry.io import site_page

doc.meta[site_page.KEY] = site_page.normalise({
    "enabled": True,
    "title": {"it": "Saggio 1", "en": "Trench 1"},
    "hero": site_page.add_image(doc, "saggio.jpg"),
    "people": [{"name": "Nome Cognome", "role": {"it": "Direzione dello scavo"}}],
})
doc.save()
doc.export_site("sito", page=doc.meta[site_page.KEY])
```

**Quello che aggiungono i plugin** (dalla 1.10.0): un plugin registra `context.add_site_contributions(provider)` (vedi
[Plugin](plugins.it.md#nel-sito-web-di-un-rilievo)); i suoi livelli sono disegnati in pianta con una legenda e i loro
attributi a un clic, le sue tabelle e pagine sono schede della pagina. I loro file sono in `data/plugins/<plugin>/`,
elencati in `plugins` del chunk in `site.json`. Registrato con `with_site=True`, il provider sa anche il sistema del
sito (`io.site_plugins.Site`: `frame`, `crs`, `shift`, `elevations`, `xy`/`height`/`position`/`uv`), può mettere un
livello su un prospetto nei suoi `(u, v)` (in `layers` di quella sezione in `site.json`) e dare valori e pagine nelle
due lingue.

```python
path = doc.export_site("site", title="Saggio 1")           # sistema locale
doc.export_site("site_crs", chunks=["Saggio 1"], frame="crs", language="en")
doc.export_site("site_full", products=["orthomosaic", "dem", "model", "cloud", "sections"], budget_mb=300)
doc.export_site("site_date", dates={"Rilievo 1": "2025-06-02", "Rilievo 2": "2025-06-09"})  # una data alla volta
```

```bash
ppg web build scavo.ppg site --title "Saggio 1"
ppg web build scavo.ppg site_full --product orthomosaic --product dem --product model --product cloud --budget 300
ppg web build scavo.ppg site_date --chunk "Rilievo 1" --chunk "altro.ppg:Rilievo 2" \
    --date "Rilievo 1=2025-06-02" --date "Rilievo 2=2025-06-09"
ppg web serve site --open
```

Dalla finestra: *File > Esporta > Sito web (Pubblica sul web)...*, il pannello con le stesse scelte, la costruzione in
background, l'anteprima e il sito tenuto con il progetto (vedi
[Esportazioni](gui/exports.it.md#sito-web-pubblica-sul-web)).

**Pubblicare su Cloudflare** (`pyarchinit_photogrammetry.io.site_publish`, con il `wrangler` dell'utente; il programma
non tocca mai un token - vedi [Pubblicare il sito web](gui/web-publish.it.md)):

| Chiamata | Che cosa fa |
|---|---|
| `site_publish.plan(folder, project, bucket=None, data="auto", data_url=None)` | che cosa andrebbe dove (Pages, R2), file e byte, i limiti gratuiti rispettati o superati (`limits`), che cosa diventa pubblico (`public`), `problems` e `warnings`; nulla eseguito né inviato (`lines()` come testo) |
| `site_publish.publish(plan, public=False, coordinates=False, origins=None, progress=None)` | esegue wrangler; rifiuta (`ConsentError`) senza `public=True`, e senza `coordinates=True` per un sito costruito con `frame="crs"`; restituisce un `Result` con `address` e `data_address` |
| `site_publish.Wrangler().status()` | `missing`, `logged_out` o `ready` (`wrangler --version`, `wrangler whoami --json`) |
| `site_publish.record_published(document, result)` | l'indirizzo, il progetto, il bucket e la data in `document.meta["web_site"]["published"]` |
| `site_publish.removal_plan(folder, delete_bucket=False)` | dalla 1.10.2: che cosa si cancellerebbe da Cloudflare, letto solo da `.ppg-publish.json` della cartella (`project`, `bucket`, `objects` inviati dal programma, `dev_url`, `bucket_rule`, `delete_bucket`, `bucket_missing` se un'esecuzione precedente non ha trovato il bucket; `problems` senza una pubblicazione registrata); nulla eseguito |
| `site_publish.unpublish(folder, delete_bucket=False, progress=None)` | dalla 1.10.2: cancella per primo il progetto Pages (l'indirizzo smette di rispondere), spegne l'indirizzo r2.dev se l'ha acceso il programma, cancella gli oggetti inviati, per ultimo il bucket se chiesto e creato dal programma; riprende da dove si è fermato; restituisce un `Removed` (`complete`, `failures`, `notes` con i loro `codes`; `not_found` nomina `"project"` o `"bucket"` quando wrangler non l'ha trovato nell'account a cui è collegato, e conta come rimosso: `address` e `data_address` dicono dove controllare); `NotPublished` senza una pubblicazione registrata |
| `site_publish.forget_published(document)` | dimentica `document.meta["web_site"]["published"]` dopo la rimozione |

```bash
ppg web publish cloudflare site --project scavo-2026 --dry-run
ppg web publish cloudflare site --project scavo-2026 --yes-public --record scavo.ppg
ppg web unpublish cloudflare site --delete-bucket --record scavo.ppg   # dalla 1.10.2: chiede il nome del progetto
```

## Misure

| Chiamata | Descrizione |
| --- | --- |
| `archaeo.measures.surface_area(dem_path, polygon, model=None)` | dentro un poligono in pianta: aree `plan` e `surface` dal DEM, `mean_slope`, `z_min`, `z_max`; con una mesh anche `model_surface`, `model_plan`, `model_faces` |
| `measures.slope_aspect_at(dem_path, x, y)` | pendenza ed esposizione (gradi; esposizione in senso orario da nord, verso dove il terreno scende, -1 piatto) dalle celle 3 x 3 (Horn) |
| `measures.aspect_raster(dem_path, out)` | raster dell'esposizione |
| `archaeo.terrain.slope_degrees(dem_path, out)` | raster della pendenza |
| `measures.ground_surface(xyz, classes, cell=None)` | il terreno su una griglia dai punti della classe 2 (mediana di ogni cella, buchi interpolati) |
| `measures.height_above_ground(xyz, classes)` | l'altezza di ogni punto sopra quel terreno |
| `archaeo.timeline.phases(doc)` | i chunk con un DEM come fasi dello scavo in ordine di data |
| `timeline.phase_date(chunk)` | la data di una fase (`meta["date"]`, altrimenti la data EXIF più vecchia delle foto) |
| `timeline.set_phase_date(chunk, date)` | la data di una fase impostata a mano |
| `timeline.removed(doc, polygon=None, coregister=False, reference="first", tilt=True)` | volume asportato e aggiunto da ogni fase alla successiva, e dentro ogni unità disegnata sulla fase precedente; con `coregister` i DEM delle fasi vengono prima coregistrati |
| `timeline.coregister_phases(doc, folder, reference="first", tilt=True)` | ogni fase coregistrata sulla prima (o su quella prima di lei), i DEM scritti in `folder`; il progetto non cambia |
| `timeline.suggested_relations(doc)` | unità esposte prima che si sovrappongono in pianta a unità esposte dopo, come `Copre` / `Coperto da` |
| `timeline.timeline(doc, coregister=False, reference="first")` | il rapporto completo |
| `timeline.timeline_csv(report)` | il rapporto come CSV |
| `timeline.write_relations(pa, relations)` | i rapporti suggeriti aggiunti ai `rapporti` delle schede US (nei due versi; quelli già presenti restano fuori) |
| `pa.add_relationships(sito, area, us, rels)` | rapporti aggiunti ai `rapporti` di una scheda US |
| `archaeo.us_proposal.propose_for_chunk(chunk, units, first_us, area=None, sito=None, step=0.02, cuts=True, lang="it")` | US proposte per le unità senza numero: misure, contatti, numeri e rapporti, ogni rapporto con il suo `why` |
| `us_proposal.write_proposal(pa, proposal, sito)` | le unità scelte come schede US (`create_us`: `node_uuid`, `entity_uuid`; le schede esistenti restano) e i loro rapporti nei due versi |
| `pa.next_us(sito)` | il numero dopo la US più alta di un sito |
| `chunk.provenance(product, path=None, operator=None)` | W3C PROV-O in JSON-LD: il prodotto, l'attività che l'ha fatto, da che cosa deriva, gli agenti |
| `core.paradata.provenance(...)` | lo stesso come funzione del modulo |
| `paradata.write_provenance(chunk, product, path)` | `<file>.prov.jsonld` accanto a un'esportazione o a una copia pubblicata |
| `paradata.summary(chunk, product)` | un riassunto di una riga (la nota di PyArchInit) |
| `io.qfield.export_package(chunk, folder, resolution=0.02, project=True)` | pacchetto QField: `ortofoto.tif`, `dem.tif`, `rilievo.gpkg`, `<chunk>.qgs` e `ppg_qfield.json` |
| `qfield.read_edits(folder)` | le unità e le quote aggiunte, cambiate ed eliminate sul tablet |
| `qfield.import_edits(chunk, folder)` | quelle modifiche applicate a `chunk.meta["drawings"]` |
| `io.gpkg.read_table(path, table)` | gli elementi di una tabella GeoPackage letti con `sqlite3` |
| `gpkg.geometry(blob)` | una geometria dal formato binario GeoPackage |
| `archaeo.munsell.calibrate_chart(rgb)` | un ColorChecker Classic trovato in un'immagine (`mcc` di OpenCV): la matrice di correzione 3 x 3 in luce lineare (`ccm` di OpenCV, perdita CIEDE2000) |
| `munsell.correct(rgb, ccm)` | la matrice applicata ai colori |
| `munsell.munsell(rgb)` | notazione Munsell (illuminante C, colour-science) e chip più vicino della tavola dei suoli |
| `munsell.area_colour(raster, polygon, ccm=None)` | il colore mediano di un raster dentro un poligono, ombre e riflessi lasciati fuori |
| `archaeo.stones.find_stones(raster, segmenter, bounds=None, min_size=0.05, max_size=1.0, min_solidity=0.75, thoroughness='alta', resolution=None, progress=None, *, method='auto', tile=None, points_per_side=None, iou_threshold=None, stability_threshold=None, area=None, max_green=None)` | disegno pietra a pietra: le maschere automatiche di SAM su qualsiasi raster RGB a tasselli, una partizione, poi `keep_stones` |
| `stones.stones_by_tiles(raster, segmenter, bounds=None, resolution=None, tile=384, ...)` | i contorni candidati della scansione a tasselli: ogni maschera tenuta dal tassello il cui nucleo ne contiene il centro, le maschere tagliate da un bordo interno lasciate al vicino |
| `stones.tile_cores(tiles, bounds, margin)`, `stones.cut_by_inner_border(mask, tile, bounds)`, `stones.resolve_overlaps(polygons, min_area)` | i pezzi della scansione a tasselli: i nuclei (ogni tassello meno metà della sovrapposizione sui lati interni), la prova del bordo, le sovrapposizioni risolte dalla più piccola |
| `stones.excess_green(raster, polygons, resolution=None)` | l'eccesso di verde medio `2g - r - b` di ogni poligono (coordinate cromatiche), letto a finestre |
| `stones.read_area(path, layer=None)` | il poligono di un'area da un GeoJSON o un GeoPackage, nelle sue coordinate |
| `stones.export_stones(stones, path, scale=20)` | i contorni come DXF (layer `PIETRE`), SVG in scala 1:`scale` (millimetri sulla carta) o GeoJSON |
| `ai.sam.auto_units(..., path=raster)` | segmenta qualsiasi raster |
| `ai.sam_env.ExternalSam2Segmenter(model='small', max_requests=50, memory_limit_mb=6144)` | SAM 2.1 nel suo processo a parte (quello che restituisce `make_segmenter()`): dopo ogni richiesta il processo restituisce la cache della GPU e viene sostituito da uno nuovo, senza che chi lo usa se ne accorga, dopo `max_requests` segmentazioni automatiche (`segment_auto`), quando si è chiuso o non è partito, oppure quando la sua memoria prima di una richiesta (su macOS l'impronta fisica, GPU Apple compresa) supera `memory_limit_mb`; 0 disattiva l'uno o l'altro, valori predefiniti da `PPG_SAM_MAX_REQUESTS` e `PPG_SAM_MEMORY_LIMIT_MB`; `memory`, `restarts` |
| `chunk.build_relief(method="svf", radius=None, directions=16, min_size=None, max_size=None, scaling=2.0)` | visualizzazione del rilievo del DEM, prodotto `method` in `<data>/terrain/`: `svf`, `openness_pos`, `openness_neg`, `slrm`, `msrm`, `multi_hillshade` |
| `archaeo.relief.build_relief(dem_path, out, method, ...)` | lo stesso su qualsiasi file DEM (tasselli con il margine che ogni metodo richiede, più thread; il risultato è quello dell'intero DEM) |
| `relief.compute(z, resolution, method, ...)` | lo stesso su un array |
| `measures.ground_dem(chunk)` | un DTM conservato come versione del DEM (costruito dalla sola classe 2) |
| `measures.ground_dem_at(path, x, y)` | la sua quota in un punto |

**`archaeo.measures.surface_area(...)`** conta ogni cella `sqrt(1 + gx^2 + gy^2)` volte, le celle di
bordo per la frazione interna; la mesh deve essere nelle stesse coordinate e `model_faces` sono le
facce con il centro all'interno.

**`timeline.removed(..., coregister=True)`**: rilievi di giorni diversi non sono mai registrati alla
perfezione, e uno spostamento di qualche centimetro fra due DEM è falso scavo e riporto su ogni
pendio. `coregister_phases` sposta ogni fase sulla prima (`reference="first"`) o sulla fase prima di
lei, già spostata (`"previous"`), con `archaeo.coreg.coregister` (vedi *Coregistrazione dei DEM*): il
terreno stabile lascia fuori le unità disegnate sulle fasi dal riferimento alla fase (se non resta
troppo poco terreno), le celle cambiate vengono trovate comunque. I DEM coregistrati stanno in una
cartella temporanea del progetto mentre si misurano i volumi. Ogni passo riceve `"coregistration"`
(le misure della sua fase successiva: `dx`, `dy`, `dz`, `tilt_x`, `tilt_y`, `nmad_before`,
`nmad_after`, `cells`, `reference`, `units_excluded`, oppure `error` quando la fase non si è potuta
coregistrare e ha tenuto il suo DEM); `timeline(...)` le dà a ogni fase e aggiunge
`"coregistration": {"reference", "tilt"}`; `timeline_csv` aggiunge una tabella degli spostamenti e
`coregistration_text(measures)` scrive una riga.

**`archaeo.us_proposal.propose_for_chunk(...)`** esegue `measure_units` (area, perimetro, quote dal
DEM, colore Munsell, classe maggioritaria della nuvola classificata), `contacts` (coppie che si
toccano: lunghezza, frazione di ogni contorno, inclusione, gradino del DEM attraverso il contatto da
una striscia su ciascun lato) e `propose` (numeri dall'unità più alta, USM dalla classe della
muratura, riempimenti dei tagli con il loro taglio, *Copre* dal gradino, *Si appoggia a* contro la
muratura; ogni rapporto con il suo `why`).

**`chunk.provenance(...)`** descrive il prodotto (file, SHA-256, dimensione, CRS, risoluzione,
versione attiva) come `prov:Entity`, la `prov:Activity` che l'ha fatto con le sue impostazioni, le
entità da cui deriva risalendo fino alle foto e alla georeferenziazione (RMSE di controllo e di
verifica), il programma e l'operatore come agenti.

**`paradata.write_provenance(...)`** e `summary`: `pa.publish_orthomosaic/dem/model` scrivono
entrambi.

**`io.qfield.export_package(...)`**: `ortofoto.tif` è un COG JPEG alla `resolution`, `rilievo.gpkg`
ha i layer `unita` e `quote` con `ppg_id` e le colonne di PyArchInit, `<chunk>.qgs` è scritto dal
Python di QGIS (percorsi relativi, mappe di valori) e `ppg_qfield.json` dice che cosa è stato
esportato.

**`munsell.munsell(rgb)`** riprova e, se non converge, prende il chip più vicino in CIELAB.

**`archaeo.stones.find_stones(...)`** legge l'ortofoto o l'ortofoto di un prospetto; `keep_stones`
tiene un diametro equivalente compreso tra le due dimensioni e una solidità >= `min_solidity`.

`method="tiles"` scandisce tasselli quadrati di `tile` pixel (384) sovrapposti di un terzo (di più se `max_size` è
più largo, mai oltre mezzo tassello) con `TILE_SAM` (`points_per_side` 48, `crop_n_layers` 0, `pred_iou_thresh`
0,7, `stability_score_thresh` 0,85): la memoria di SAM è quella di un tassello. `method="merge"` è la scansione di
`auto_units` (1024 pixel, `thoroughness`). `method="auto"` prende `merge` quando l'area sta in un'immagine di 1024
pixel, `tiles` altrimenti. `points_per_side`, `iou_threshold` e `stability_threshold` sostituiscono i valori
predefiniti di entrambi; `area` tiene le pietre col centro nel poligono e restringe la ricerca intorno a esso;
`max_green` (None: spento) toglie i contorni più verdi della soglia. Da riga di comando: `ppg stones
PROGETTO|ORTOFOTO.tif --out pietre.dxf|.svg|.geojson` con `--method`, `--resolution`, `--tile`, `--points-per-side`,
`--iou`, `--stability`, `--min-solidity`, `--area FILE [--area-layer TABELLA]`, `--max-green`; i parametri sono
spiegati in [Disegno pietra per pietra](gui/drawing.md#disegno-pietra-per-pietra).

**`chunk.build_relief(...)`** conserva i parametri e i percentili 2°/98° in `meta["relief"]`: `svf`
sky-view factor (1 - seno medio dell'angolo dell'orizzonte), `openness_pos` / `openness_neg`
(angolo zenitale medio dell'orizzonte, gradi), `slrm` (DEM meno la sua media sul raggio, metri),
`msrm` (rilievo multiscala: differenza media dei livelli passa-basso di raggio `k ** scaling` da
`min_size` a `max_size`), `multi_hillshade` (quattro luci pesate secondo l'esposizione, 0-1,
terreno piano 0.5; `directions` non vale); raggio predefinito circa 20 celle.

## Diagnostica dell'allineamento, calibrazione, marker

| Chiamata | Descrizione |
| --- | --- |
| `engine.diagnostics.match_graph(chunk, verified=True)` | `{(chiave camera a, b): corrispondenze}` di ogni coppia abbinata, dal database COLMAP; anche per le foto che non si sono allineate |
| `diagnostics.components(keys, graph, min_matches=1)` | gruppi di foto collegate da coppie con abbastanza corrispondenze, il più grande per primo (gruppi separati, foto isolate) |
| `diagnostics.pair_matches(chunk, a, b)` | i punti chiave delle due foto e le corrispondenze candidate e verificate (coppie di indici) |
| `diagnostics.shared_tie_points(chunk, a, b)` | i punti di legame visti da entrambe le foto |
| `diagnostics.residuals(chunk, key)` | pixel misurati e riproiettati dei punti di legame di una foto |
| `Sensor.converted(model)` | i parametri in un altro modello di camera (focale e punto principale conservati); `Chunk.set_sensor_model` lo usa |
| `Sensor.fixed` | la calibrazione è bloccata: allineamento (`constant_cameras`) e ottimizzazione delle camere non la affinano, come per le facce delle foto a 360 gradi |
| `chunk.merge_markers(markers, label=None)` | marker che sono lo stesso punto fusi in uno: il primo tiene la sua chiave |
| `chunk.remove_markers(markers)` | marker (oggetti, chiavi o etichette) tolti insieme alle barre di scala che finiscono su di loro |

**`engine.diagnostics.match_graph(...)`** conta le corrispondenze coerenti con la geometria della
coppia, altrimenti (`verified=False`) tutte le candidate.

**`Sensor.fixed`**: le importazioni non lo impostano più (la loro calibrazione è il punto di partenza
dell'allineamento).

**`chunk.merge_markers(...)`**: il primo marker prende le misure di tutti (in una foto misurata in
più d'uno, quella messa a mano), il primo riferimento, le foto escluse; le barre di scala che
finivano sugli altri finiscono su di lui.

## Annulla e ripeti (interfaccia)

`gui.undo.UndoHistory(get_state, set_state, get_chunk, limit=50, file_limit=10)`: `record(text=None)`
dopo una modifica conserva le parti di `get_state()` (serializzabili in JSON) che differiscono
dall'ultima istantanea; `backup(products)` prima di una modifica copia i file di quei prodotti del
chunk (`gui.undo.clone`: `clonefile` su macOS, altrimenti una copia) in `<dati chunk>/undo/`, e il
`record` successivo li conserva; `undo()`/`redo()` restituiscono le parti a
`set_state(parts, names, products)` e scambiano i file; `rebase()` dopo un'elaborazione (non una
modifica); `reset()` per un altro progetto o chunk (copie eliminate). La finestra registra a ogni
cambiamento del progetto, `run_task(..., undo=True)` per le modifiche fatte in background.

Un passo che si annulla da sé entra con `push(text, action, document=True)`: `action.undo()`, `action.redo()` e, se
c'è, `action.drop()` quando la voce esce dalla cronologia. Uno script è un passo di questo tipo:

| Chiamata | Descrizione |
| --- | --- |
| `MainWindow.run_script_source(source, label="Script", on_done=None)` | esegue `source` nel worker (`assistant.scripts.run_script`), con i nomi preparati nel thread dell'interfaccia; alla fine - anche con un errore - una sola voce `label` di *Modifica > Annulla*; `on_done(result)`; `False` se un altro passo è in corso |
| `assistant.scripts.run_script(source, namespace, progress, name="script")` | lo esegue con `progress` e `cancel` tra i nomi; restituisce `ScriptResult(output, error, traceback, external, elapsed)`; solo `Cancelled` si propaga, `SystemExit` chiude lo script |
| `assistant.scripts.ExternalCalls()` | gestore di contesto: le chiamate di `EXTERNAL` (scritture in PyArchInit, `LiveLink.write`, `io.exports.export_*`) fatte come sempre ed elencate in `calls` |
| `gui.undo.snapshot_document(doc)` | `{chiave del chunk: chunk.to_dict()}` con `"meta"` e `"order"` |
| `gui.undo.files_under(folder)` | i file sotto una cartella, senza versioni, copie di Annulla e rimozioni |
| `gui.undo.ScriptAction(window, before, after, versions, new_files, new_chunks, removed_chunks, kept_folders=None)` | la voce di uno script: chunk e impostazioni del progetto dalle istantanee, i prodotti conservati come versioni scambiati con quelli dello script, file e chunk nuovi messi da parte e rimessi, i chunk tolti (`core.removal.ChunkRemoval`, per chiave) rimessi e tolti di nuovo; solleva `ScriptChanged` (la voce esce dalla cronologia) se il progetto non è come lo script l'ha lasciato |
| `gui.gui_thread.call(fn, *args)` / `GuiProxy(obj)` | da un altro thread: una chiamata fatta nel thread dell'interfaccia, aspettandone il risultato; un oggetto i cui attributi e metodi vanno lì (`window` in uno script) |
| `versions.keep_during(chunk)` | finché si è dentro (`chunk.keep_versions`), ogni prodotto che i costruttori riscrivono viene prima conservato, una volta (`Chunk._before_product_write(name)`) |
| `versions.set_aside(chunk, product, id)` / `versions.bring_back(chunk, product, entry)` | il prodotto attivo portato fuori dal progetto (non elencato) e rimesso |

## Elaborazione batch

| Chiamata | Descrizione |
| --- | --- |
| `batch.step(op, chunks="all", **params)` | un passo: una delle `batch.OPERATIONS` con i suoi parametri (i predefiniti completati, i nomi sconosciuti rifiutati); `chunks`: `"all"`, `"enabled"` o etichette/chiavi |
| `batch.run_batch(doc, steps, resume=True, retries=1, on_error="continue")` | ogni passo su tutti i suoi chunk, poi il successivo; restituisce `done`, `failed` (`"chunk:step"` -> errore), `skipped`, `seconds` |
| `batch.load_steps(path)` | i passi di un file batch (JSON) |
| `batch.save_steps(steps, path)` | scrive un file batch |
| `batch.pending(doc, steps=None)` | lo stato di un batch non finito |
| `batch.targets(doc, chunks)` | i chunk su cui gira un passo |
| `batch.run_step(doc, chunk, op, params)` | un'operazione su un chunk |

**`batch.step(...)`**: le `batch.OPERATIONS` sono `detect_markers`, `import_reference`, `align_photos`,
`match_photos`, `align_cameras`, `update_transform`, `optimize_cameras`, `field_check`,
`build_depth_maps`, `build_point_cloud`, `build_model`, `build_texture`, `build_dem`,
`build_orthomosaic`, `calibrate_colours`, `estimate_precision`, `export_point_cloud`,
`export_model`, `export_dem`, `export_orthomosaic`, `generate_report`. I percorsi possono usare
`{project}`, `{name}`, `{chunk}`. `build_model` accetta `fill_holes` (metri, 0 = nessuno: il vuoto più
largo del [campo di altezze](#campo-di-altezze) da chiudere; la parte chiusa è interpolata, e il log dice
quanta).

**`batch.run_batch(...)`** salva il progetto dopo ogni passo di ogni chunk con lo stato in
`<progetto>.ppg.files/batch.json`; `resume`: un batch non finito con gli stessi passi (uno fermato prima
che un parametro fosse aggiunto è lo stesso) prosegue (i
passi fatti non vengono rilanciati, quelli falliti vengono riprovati); un passo che fallisce viene
riprovato `retries` volte, poi i passi successivi del suo chunk vengono saltati (oppure `BatchError`
con `on_error="stop"`).

## Controllo sul campo prima di lasciare il sito

| Chiamata | Descrizione |
| --- | --- |
| `engine.fieldcheck.field_check(chunk, min_photos=3, resolution=None, quality=True)` | subito dopo l'allineamento: le foto non allineate o mosse, i marker misurati in troppo poche foto, la copertura di ogni cella; rapporto in `chunk.meta["field_check"]` |
| `engine.fieldcheck.coverage(chunk, resolution=None)` | i soli conteggi: `(counts, transform, heights)` |

**`engine.fieldcheck.field_check(...)`** elenca le foto non allineate, quelle mosse (qualità delle
immagini stimata dove manca), i marker misurati in nessuna foto (con un riferimento), in una sola o
in due soltanto, e la copertura: su una griglia sopra il 98 % centrale dei punti di legame (400 celle
lungo il lato più lungo per impostazione predefinita), alla quota del DEM o dei punti di legame della
cella (le celle vuote interpolate), quante foto allineate inquadrano ogni cella (senza occlusione:
veloce); un GeoTIFF di conteggi (prodotto `coverage`, -1 fuori dall'area). Il rapporto in
`chunk.meta["field_check"]` ha `weak_fraction`, `weak_area` m2, `median_photos`, `unaligned`,
`blurred`, `markers`, `tie_points_weak`.

## Precisione dell'allineamento

| Chiamata | Descrizione |
| --- | --- |
| `chunk.estimate_precision(marker_px=0.5)` | deviazioni standard in metri lungo X, Y, Z del CRS di camere, punti di legame e marker, dalla covarianza della compensazione di COLMAP |
| `engine.precision.estimate_precision(chunk, ...)` | lo stesso come funzione del modulo |
| `engine.precision.dem_precision(chunk, max_side=1024)` | sigma Z dei punti di legame interpolata sul DEM, prodotto GeoTIFF `dem_precision` |
| `engine.precision.precision_at(chunk, x, y)` | sigma Z del DEM in un punto |
| `engine.precision.tie_point_precision(chunk)` | i punti di legame con la loro |
| quote | la precisione del DEM nel punto in cui si prende una quota viene conservata insieme alla quota (`precisione_q`) |
| `bim.ifc.export_chunk_ifc(..., quote=...)` | le quote nell'IFC come `IfcAnnotation` (`SpotHeight`) (PredefinedType `SURVEY`) con `PyArchInit_Quota` (Quota, Precisione, US, ...) |
| `bim.ifc.spot_heights(quote)` | le quote del progetto come punti per l'esportazione IFC |

**`chunk.estimate_precision(...)`** imposta la compensazione come fa l'ottimizzazione delle camere
(punti di controllo tenuti al loro riferimento, altrimenti tre punti di legame; calibrazione
bloccata) e prende la covarianza delle pose delle camere di COLMAP
(`pycolmap.estimate_ba_covariance`; spazio tangente di cam_from_world, rotazione perturbata come
`Exp(2d) R`, traslazione sommata). Camere: covarianza del centro. Punti di legame e marker (due foto o
più): la covarianza completa del punto triangolato, `s^2 H^-1 + H^-1 H_pc S_cc H_cp H^-1` - le sue
misure (`s` = l'errore di riproiezione della compensazione, `marker_px` per i marker) e
l'incertezza delle camere che lo vedono. Datum: l'accuratezza dei punti di controllo (o delle
posizioni delle camere che collocano il chunk), `a^2 (1 + d^2 / r^2)` per asse. Deviazioni standard
in metri lungo X, Y, Z del CRS: `camera.meta["precision"]`, `chunk.meta["precision"]` (`datum`,
`sigma0_px`, mediane, `markers`), punti di legame in `<data>/precision/tie_points.npz`. Con un DEM,
anche il raster descritto sotto. Un nuovo allineamento, ottimizzazione o georeferenziazione la cancella
(`chunk.forget_precision()`). Trincea sintetica: errori di quota dei punti di legame / sigma stimata
= 1,07 (RMS), camere 0,5-0,7.

**`engine.precision.dem_precision(...)`** interpola linearmente (il più vicino all'esterno), nel CRS
del DEM, al massimo 1024 celle per lato (come le mappe di precisione di James et al., 2017, dalla
covarianza).

**quote**: la precisione viene scritta in `rilievo_originale` ("Fotogrammetria (±1,2 mm)",
PyArchInit non ha una colonna apposita).

## Regione di ricostruzione

| Chiamata | Descrizione |
| --- | --- |
| `chunk.region = engine.region.Region(center, size, rotation)` | una scatola orientata in coordinate mondo (`chunk.meta["region"]`) che delimita ogni prodotto |
| `chunk.region = None` | nessuna regione |
| `chunk.reset_region(source="tie_points", margin=0.05, angle_deg=0)` | attorno al 98 % centrale dei punti di legame (o della nuvola densa), girata attorno alla verticale |
| `engine.region.region_from_box(chunk, (xmin, ymin, xmax, ymax), zmin=None, zmax=None)` | sopra un rettangolo in pianta, le quote dai punti al suo interno |
| `chunk.region_from_markers(a, b, c, thickness, extent="region")` | una scatola sottile sul piano di tre marker (etichetta, chiave o codice del target): gli assi del piano e la sua normale verso le foto, `thickness` lungo la normale centrato sul piano; l'estensione nel piano dalla regione che c'era (`"region"`) o dai punti di legame (`"tie_points"`); CLI `ppg region-markers` |
| `engine.region.region_from_markers(chunk, a, b, c, thickness, extent="region", margin=0.05)` | lo stesso come funzione del modulo; `margin` allarga l'estensione presa dai punti di legame |
| `Region.contains(world)` | quali punti mondo stanno dentro la scatola |
| `Region.corners()` | gli 8 spigoli della scatola |
| `Region.footprint()` | l'estensione della scatola in pianta |
| `engine.region.inside_internal(chunk, pts)` | quali punti del sistema interno stanno dentro la regione |
| `engine.region.depth_mask(...)` | i pixel di una mappa di profondità la cui superficie sta dentro la regione |
| `engine.region.crop_mesh(...)` | una mesh senza le facce con il centro fuori dalla regione |

**`chunk.region = engine.region.Region(...)`**: le mappe di profondità (CPU e, dopo, quelle di COLMAP)
non hanno profondità fuori di essa, la nuvola densa e la mesh vengono tagliate su di essa (una
superficie Poisson non si gonfia più oltre l'oggetto), così DEM e ortofoto coprono solo quella.

**`chunk.region_from_markers(a, b, c, thickness)`**: il piano è quello di
`engine.elevation.plane_from_markers` (`u` da `a` verso `b`, `v` perpendicolare nel piano, la normale
rivolta verso la media delle camere allineate). Con `extent="region"` e una regione, gli spigoli di
quella regione vengono proiettati sul piano e la scatola nuova ne prende l'estensione (una scatola
proiettata su un piano inclinato cresce al più della sua altezza); senza regione, o con
`extent="tie_points"`, i percentili 1-99 dei punti di legame nel piano, allargati di `margin`. I
marker devono avere una posizione (foto allineate, o messi a mano); tre marker su una linea, o un
`thickness` non maggiore di 0, danno `ValueError`. Un marker dato come numero viene cercato prima come
codice del target, poi come chiave (`markers.gcp.resolve_marker`): con i target, indicare le chiavi
come etichette o codici.

## Mappa delle normali

| Chiamata | Descrizione |
| --- | --- |
| `chunk.build_normal_map(source="auto")` | la mappa delle normali sulla griglia dell'ortofoto (stessi larghezza, altezza, trasformazione e CRS): un GeoTIFF RGBA uint8, R verso est, G verso nord, B verso l'alto (`(n + 1) / 2 * 255`), A 255 dove c'è una superficie sotto un pixel opaco; il prodotto `normal_map` (`normal_map.tif`); CLI `ppg normal-map` |
| `engine.normalmap.normal_map_on_grid(chunk, source="auto", path=None)` | lo stesso come funzione del modulo, in `path` (allora non è un prodotto del chunk) |

**`chunk.build_normal_map(source)`**: `"dem"` ricampiona il DEM sulla griglia (bilineare) e prende le
pendenze con il kernel di Horn; `"model"` lancia un raggio verticale verso il basso sul centro di ogni
cella (`RaycastingScene` di Open3D, tasselli di 1024 x 1024 raggi) e prende la normale della faccia
che incontra, ogni normale rivolta verso l'alto; `"auto"` è `"model"` quando il chunk ha un modello
che Open3D riesce a caricare e leggere e che copre qualche cella della griglia, altrimenti `"dem"`. Un
modello chiesto per nome che non copre nessuna cella dà una mappa tutta trasparente (con un avviso nel
registro); un DEM che non ne copre nessuna è un errore. `chunk.meta["normal_map"]["source"]` dice quale è
stato usato. A vale 255 dove l'ortofoto è opaca (la sua banda alfa, o la sua maschera: nodata, una
maschera interna) e c'è una normale; R, G e B valgono 0 dove A è 0. La griglia viene calcolata e
scritta a blocchi di righe (`engine.normalmap.NORMAL_BLOCK_ROWS`), quindi un'ortofoto grande richiede
solo la memoria di un blocco. Un chunk locale (senza CRS) dà una mappa delle normali senza CRS, come
la sua ortofoto; un'ortofoto in gradi viene rifiutata. È la mappa delle normali della superficie in pianta (come quella di Metashape), per illuminare
un disegno da un altro lato o mettere il rilievo sotto un disegno in QGIS; la mappa delle normali in
spazio tangente di un modello leggero è `engine.normalmap.light_model`.

## Modifica del DEM

| Chiamata | Descrizione |
| --- | --- |
| `chunk.edit_dem(polygon, method="plane", value=None, breaklines=None, keep_version=True, version_name=None)` | nuove quote per le celle dentro `polygon` (CRS del chunk) da quelle in un anello di tre celle intorno; restituisce `cells`, `dz_mean`, `dz_max`, `version` |
| `engine.dem_edit.fill_area(...)` | lo stesso come funzione del modulo |
| `chunk.fill_dem_voids(max_width=1.0, max_area=None, keep_version=True, version_name=None)` | i vuoti (buchi circondati da quote) fino a `max_width` m e `max_area` m2 (None: nessun limite) riempiti per interpolazione armonica dai bordi, a finestre; il terreno fuori dai dati e i vuoti più grandi restano vuoti; restituisce `holes`, `cells`, `area`, `skipped`, `skipped_cells`, `skipped_area`, `version`; anche `chunk.build_dem(..., fill_voids=larghezza, fill_voids_area=area)` |
| `engine.dem_voids.mask_path(chunk)` / `mask_stats(chunk)` / `interpolated_at(chunk, x, y)` | la maschera delle celle interpolate del DEM in uso (uint8, 1 tra i punti alla costruzione, 2 vuoti riempiti, 0 misurate; legata al suo DEM dal tag GeoTIFF `PPG_INTERPOLATED`), i suoi conteggi, il valore in un punto |
| `engine.dem_voids.fill_voids_array(dem, resolution, max_width, max_area)` | lo stesso su un array (NaN = vuoto): `(dem, maschera dei riempiti, info)` |
| `engine.dem_edit.new_heights(known, target, method, value=None)` | la sola interpolazione |

**`chunk.edit_dem(...)`**: `plane` (il piano che meglio si adatta), `linear` (triangolazione
dell'anello, IDW fuori di essa), `idw`, `constant` (`value`, predefinito la mediana dell'anello);
`breaklines` (linee (N, 2) o (N, 3); senza z, il DEM ai loro vertici) conservano le loro quote. Il
DEM com'era viene prima conservato come versione; un DEM di un altro programma viene modificato come
copia nella cartella del chunk; overview aggiornate nella finestra; `chunk.meta["dem_edits"]` elenca
le modifiche.

## TIN e linee di rottura

Il TIN di un chunk ([TIN e linee di rottura](tin.md)) è il prodotto `tin`: `tin/tin.npz` + `tin.json` nella cartella
del chunk, in coordinate locali (mondo = locale + `origin`, un numero tondo di chilometri), `chunk.meta["tin"]`.

| Chiamata | Descrizione |
| --- | --- |
| `engine.tin.build_tin(chunk, source="dem", max_error=None, breaklines=None, boundary=None, spots=True, classes=None)` | costruisce e conserva il TIN; restituisce un `Tin`; CLI `ppg tin build` |
| `engine.tin.chunk_tin(chunk)` | il TIN conservato dal chunk, o None |
| `engine.tin.tin_to_dem(chunk, resolution=None, name=None)` | il TIN rasterizzato come DEM attivo (il DEM di prima resta come versione, "DEM dal TIN"); CLI `ppg tin dem` |
| `engine.tin.contours(tin, interval, base=0.0, index_every=5)` | curve di livello, esatte sui triangoli: `[{"elevation", "index", "coords"}]` |
| `engine.tin.tin_contours(chunk, interval=None)` | lo stesso sul TIN del chunk (equidistanza predefinita: circa 50 livelli); CLI `ppg tin contours` |
| `engine.tin.volume(tin, reference=None)` | scavo e riporto esatti rispetto a una quota o a un piano `(a, b, c)`; CLI `ppg tin volume` |
| `engine.tin.tin_volume(chunk, reference=None)` | lo stesso sul TIN del chunk |
| `engine.tin.export(tin, path, crs=None)` | `.dxf`, `.ply`, `.obj`, `.gpkg`, `.xml`/`.landxml`; CLI `ppg tin export` |
| `engine.tin.report(tin)` | il TIN in poche righe |
| `engine.tin.read_landxml(path)` | vertici e triangoli di una superficie LandXML |
| `engine.tin.triangulate(xy, constraints=None)` | la sola triangolazione di Delaunay vincolata (`Triangulation`) |
| `archaeo.breaklines.records(chunk, frame=None)` | le linee disegnate sulla pianta, o sul prospetto `frame` |
| `archaeo.breaklines.new_record(kind, coords, attributes=None)` | il record di una linea (`breakline`, `soft`, `boundary`) |
| `archaeo.breaklines.for_tin(recs)` | i record come `breaklines` di `build_tin` |
| `archaeo.breaklines.as_arrays(recs)` | i record come array (n, 3) per `chunk.edit_dem(breaklines=...)` |
| `archaeo.breaklines.write_lines(recs, path, crs=None)` | `.dxf`, `.gpkg` o `.geojson` |

**`build_tin(...)`**: `source` `"dem"` raffina il DEM finché ogni cella è entro `max_error` (predefinito il doppio
del rumore del DEM, l'NMAD attorno a una mediana 3 x 3, e almeno `FLOOR_CELLS` = un quinto di cella; al massimo
`MAX_VERTICES` = 2 M); `"cloud"` prende il terreno della nuvola densa (classe 2, o `classes`) diradato alla sua
spaziatura; `"spots"` solo le quote puntuali e le linee di rottura. `breaklines` sono dizionari `{id, kind, coords}`:
`breakline` spigoli vincolati (quote dalla linea, o dal DEM ai vertici che non ne hanno), `soft` solo i vertici,
`boundary` un vincolo chiuso fuori dal quale non resta alcun triangolo; `boundary` (un poligono shapely, mondo) fa lo
stesso; `spots` mette le quote puntuali del chunk come vertici con la loro quota. I vincoli che si incrociano sono
spezzati in un vertice nuovo.

**`Tin`**: `origin`, `xy`, `z`, `triangles` (antiorari), `constrained` (coppie di vertici), `spots`, `source`,
`info` (tolleranza, giri, `error_max`, `error_p95`, `warnings`); `world_xy`, `world_xyz`, `n_vertices`,
`n_triangles`, `save(folder)`, `Tin.load(path)`.

**`volume(tin, reference)`**: le chiavi di `archaeo.terrain.volume` (`area_m2`, `cut_m3`, `fill_m3`, `net_m3`,
`above_m3`, `below_m3`, `quota_min`, `quota_max`); con un riferimento lo scavo è il TIN sotto di esso, il riporto
quello sopra; con None il vertice più basso fa da fondo e `cut_m3` è il deposito sopra di esso.

**Senza il nucleo nativo** (`pyarchinit-photogrammetry-core` >= 0.7, API 10, il crate spade) `triangulate` usa la
triangolazione di Delaunay di SciPy: i vincoli sono ignorati (`Triangulation.native` False) e `info["warnings"]`
contiene `engine.tin.NOT_CONSTRAINED`; rasterizzazione, curve e volumi usano le stesse formule in NumPy.

`chunk.edit_dem(..., lines="drawn")` conserva anche le quote delle linee di rottura disegnate sulla pianta che
raggiungono l'area.

## Calcolatore raster

| Chiamata | Descrizione |
| --- | --- |
| `engine.rastercalc.rasters(chunk)` | tutti i raster del chunk che il calcolatore legge, ognuno un `Raster` con il suo `name` nelle formule, `label`, `path`, `source` (`product`, `version`, `multispectral`, `thermal`, `calculator`, `plugin`, `file`), i nomi delle sue `bands`, dimensioni e cella |
| `engine.rastercalc.calculate(chunk, formula, name, grid=None, resolution=None, progress=None)` | il risultato di `formula` come `<dati del chunk>/calculator/<name>.tif`, sulla griglia del raster `grid` (predefinito: il primo della formula) alla risoluzione `resolution` (predefinito: la sua); restituisce la sua voce di `chunk.meta["calculator"]` (`file`, `formula`, `inputs`, `grid`, `resolution`, `size`, `stats`) |
| `engine.rastercalc.parse(formula, catalog)` | la formula letta rispetto ai raster per nome (`Formula`: i suoi `inputs`, `evaluate(values)`); `FormulaError` (un `ValueError` con un `code`) dice che cosa non va |
| `engine.rastercalc.register(provider, owner=None)` / `unregister(entry)` | `provider(chunk)` dà un nome a dei raster per il calcolatore: dizionari `name`, `label`, `path` (quello che fa `context.add_rasters` di un plugin) |
| `ppg calc PROGETTO FORMULA --name NOME [--grid RASTER] [--resolution M]`, `ppg calc PROGETTO --list` | lo stesso dalla riga di comando; `--list` stampa i nomi |

**Nomi.** Un prodotto con la sua chiave (`dem`, `orthomosaic`, `slope`, `aspect`, `svf`...), una
versione conservata con il prodotto e il nome (`dem_prima_dello_scavo`), la riflettanza come
`reflectance` con le bande per nome, un indice con il suo nome (`ndvi`) e le sue zone (`ndvi_zone`),
l'ortofoto termica (`thermal`, `thermal_anomaly`), un risultato con il suo nome, e ogni altro GeoTIFF
della cartella del chunk con la cartella e il file (`terrain_twi`, `satellite_<scena>_ortho`; il tag
`ppg_name` è la sua etichetta), a meno che un plugin non gli dia un nome. Restano fuori i prospetti (un
riferimento loro) e le immagini senza posizione.

**Formule.** Come nel calcolatore raster di QGIS: una banda come `dem@1`, `"orthomosaic@2"` o
`reflectance@NIR`, un raster di una banda anche con il nome solo; `+ - * /`, `^` o `**` (potenza), `%`,
`//`; `< <= > >= = == != <>` danno 1 dove è vero e 0 dove è falso; `AND OR NOT` (o `and or not`);
`if(condizione, a, b)`; le funzioni `abs sqrt exp ln log log10 log2 sin cos tan asin acos atan atan2
degrees radians hypot floor ceil round min max mean clip where isnan coalesce` e le costanti `pi e
nan`. Una cella dove un raster non ha dati (il suo nodata, NaN, la parte trasparente di un'ortofoto)
non ha dati nel risultato, a meno che `isnan` o `coalesce` la riempiano; una divisione per zero o un
numero troppo grande non dà dati, anche per il resto della formula (`coalesce(a / b, 0)` la riempie).
`&`, `|` e `~` sono rifiutati (nella grammatica di Python legano più dei confronti: `AND`, `OR`,
`NOT` al loro posto). La formula è letta con `ast` e si calcola solo quello che è elencato qui: nessun
attributo, nessuna chiamata d'altro, mai eseguita come Python.

**Il risultato.** Float a 32 bit, NaN dove non ci sono dati, sulla griglia di `grid` (o a un'altra
`resolution` sugli stessi limiti); i raster su un'altra griglia, anche in un altro sistema di
riferimento o in nessuno (un chunk locale), vengono ricampionati su di essa (bilineare, il più vicino
per i raster di interi: zone, classi); calcolato a blocchi di 1024 x 1024 celle (la dimensione è
limitata dal disco), con le overview; la formula è anche nel GeoTIFF (tag `ppg_formula`). La finestra
lo mostra su una scala di colori tra il 2° e il 98° percentile e lo mette nel progetto QGIS.

## Coregistrazione dei DEM

| Chiamata | Descrizione |
| --- | --- |
| `archaeo.coreg.coregister(reference_path, dem_path, out_path=None, stable=None, exclude=None, tilt=True, max_iter=10, method="auto", search=None)` | un DEM spostato su un riferimento sul terreno che non è cambiato, anche da metri di distanza; restituisce una `Coregistration`, scrive il DEM spostato con `out_path` |
| `chunk.coregister_dem(reference, stable=None, exclude=None, tilt=True, max_iter=10, method="auto", name=None)` | il DEM del chunk spostato su un altro chunk, `(chunk, id della versione)` o un file; conservato come versione attiva |
| `coreg.coregister_chunk(chunk, reference, ..., search=None)` | lo stesso come funzione del modulo |
| `coreg.reference_dem(reference)` | percorso, etichetta e chiavi di un riferimento |
| `coreg.summary(result)` | una riga: spostamento, scarto verticale, inclinazione, NMAD prima e dopo |
| `coreg.bilinear(z, transform, x, y, strict=True)` | quote di una griglia in punti dati (NaN fuori) |
| `coreg.xdem_available()` | se si può usare `method="xdem"` |

**`archaeo.coreg.coregister(...)`** lavora sul *terreno stabile*: le celle presenti in entrambi i
DEM, non più ripide di `max_slope` (60 gradi: muri e pareti di una trincea), dentro `stable` e fuori
da `exclude` (geometrie shapely nelle coordinate dei DEM, o per `stable` una griglia booleana del
riferimento), senza le celle cambiate - oltre `k` (3) NMAD dalla mediana delle differenze, cercate di
nuovo a ogni iterazione. Il modello è quello di Nuth e Kääb (2011): un DEM che mostra il terreno
spostato di `a` verso l'azimut `b` differisce, su un pendio `α` esposto verso `ψ`, di
`dh = a cos(b - ψ) tan α` (cioè `-∇z · (dx, dy)`, con la pendenza del riferimento, Horn). Le due
componenti dello spostamento vengono stimate ai minimi quadrati con pesi di Huber *insieme* allo
scarto verticale e, con `tilt`, a un piano: stimate una dopo l'altra, un'inclinazione viene presa per
uno spostamento su un rilievo i cui fianchi guardano nelle sue direzioni (un tell, un tumulo). Il DEM
viene spostato di quanto trovato (bilineare) e la stima rifatta finché lo spostamento cambia meno di
`tolerance` (0,01 celle) o dopo `max_iter` iterazioni; la prima non lascia fuori celle e non stima
l'inclinazione, perché lo spostamento è ancora nelle differenze. Poi lo scarto verticale (mediana) e
l'inclinazione (piano robusto) vengono misurati di nuovo sul DEM spostato. Su terreno piano, o dove
i pendii guardano tutti da una parte (un piano, una valle diritta lungo il suo asse), uno spostamento
orizzontale non si distingue da uno verticale - e non cambia alcun volume: la parte che non si può
misurare resta 0 e `horizontal` è False. I DEM con più di 2 milioni di celle si misurano su un
campione regolare del riferimento (`max_samples`, `step`), con le pendenze dalle celle vicine a piena
risoluzione. I due DEM possono avere griglie diverse; sistemi di riferimento diversi o raster ruotati
danno `ValueError`, come DEM che non si sovrappongono o che differiscono quasi ovunque.

**Spostamenti di metri.** La stima è locale: trova uno spostamento solo se è più corto della scala
del rilievo (circa 1,5 m su un terreno con ondulazioni di 0,4-3 m), e due rilievi georeferenziati
con GPS diversi distano metri. Per questo le pendenze dei due DEM vengono prima confrontate per
correlazione su tutti gli spostamenti in una volta: entrambi sono mediati su un reticolo di al
massimo 512 celle per lato (almeno 2 celle del riferimento ciascuna), lisciati allo stesso modo, e la
correlazione incrociata normalizzata dei loro vettori pendenza (est, nord) viene calcolata con la FFT
tenendo conto delle maschere di entrambi - a ogni spostamento contano solo le celle presenti in tutti
e due, quindi contorni irregolari e sovrapposizioni parziali non disturbano - sugli spostamenti a cui
i due si sovrappongono almeno per il 30 % del massimo possibile. Pendenze e non quote o
ombreggiature: non vedono lo scarto verticale (metri tra due GPS), un'inclinazione aggiunge loro solo
una costante che la normalizzazione toglie, e non dipendono dalla direzione di una luce. Una
correlazione e non una piramide di stime dal grossolano al fine: prova tutti gli spostamenti, quindi
non conta quanto sia lungo lo spostamento ma solo che il terreno mostri qualcosa - i fianchi di un
tell, le pareti di una trincea, i pochi fossati di un campo piano - mentre una piramide di stime
arriva più lontano solo dove il terreno ha rilievo a scale maggiori (un tell, non un campo piano con
poche tracce). I quattro spostamenti migliori vengono correlati di nuovo senza le celle che lì
risultano cambiate (le pareti ripide di una buca scavata nel frattempo, la vegetazione cresciuta), e
il migliore viene preso se ha una correlazione di almeno 0,2, nessuno spostamento altrove gli arriva
entro il 10 % (altrimenti `ambiguous`: un terreno che si ripete - arature, filari di vite, una
griglia di buche) e gli spostamenti quasi altrettanto buoni non si allineano lungo una retta (un
fossato lungo, dei solchi: `ambiguous` anche questo); terreno piano e DEM di terreni diversi danno
`none`. `search` (metri) limita gli spostamenti cercati (`0`: nessuna ricerca); se più lontano c'è
una corrispondenza nettamente migliore, la migliore a portata assomiglia solo al terreno e non viene
usata (`beyond`).

La stima parte sempre dal DEM così com'è: se finisce entro 1,5 celle della ricerca dallo spostamento
trovato (`confirmed`) non si fa altro - i pochi centimetri tra le fasi di uno scavo danno lo stesso
risultato di prima. Altrimenti viene rifatta partendo dallo spostamento trovato e tenuta (`used`)
solo se lascia in disaccordo al massimo la metà del terreno in pendenza (almeno 3 gradi: il terreno
che rivela uno spostamento orizzontale) - oltre `k` volte il minore dei due NMAD - e ne mette
d'accordo almeno un 5 % in più; altrimenti resta la stima dal DEM così com'è (`rejected`). Non è
l'NMAD a decidere: su un terreno piano con poche tracce, quelle che uno spostamento sbagliato lascia
fuori posto vengono prese per terreno cambiato e l'NMAD del resto è altrettanto piccolo; inoltre
leggere un DEM tra le sue celle ne media il rumore, quindi l'NMAD dipende anche da dove cade lo
spostamento tra una cella e l'altra. DEM che così come sono non si sovrappongono (un errore del GPS
più grande dei rilievi) vengono coregistrati dallo spostamento trovato se lì la stima si stabilizza
(`nmad_before` è allora None); senza la ricerca danno `ValueError`. Una direzione che le pendenze
non possono misurare non viene toccata dalla stima: resta 0, o dove l'ha messa la ricerca. Con DSM
di un terreno la cui vegetazione è cambiata tra un rilievo e l'altro (colture, cespugli) la ricerca
può non trovare nulla: si coregistrano i DTM (`chunk.build_dem(..., classes=[2])`).

La `Coregistration` dà `dx`, `dy` (il DEM mostrava il terreno tanto più a est e a nord del
riferimento), `dz` (tanto più in alto in `centre`, il centro del DEM), `tilt_x`, `tilt_y` (metri per
metro), `nmad_before`, `nmad_after`, `rmse_before`, `rmse_after`, `median_before`, `median_after`
(sulle celle stabili), `cells` (stabili alla fine), `compared`, `step`, `iterations`, `converged`,
`horizontal`, `initial` (cosa ha fatto la ricerca: `off`, `none`, `ambiguous`, `beyond`,
`confirmed`, `used`, `rejected`), `initial_shift` (lo spostamento trovato, metri verso est e nord),
`initial_score` (la correlazione delle pendenze lì), `search_cell` (le sue celle, metri),
`method_used` (`"search+nuth_kaab"` quando la stima è partita dalla ricerca), `stable_index` (righe e
colonne delle celle stabili sulla griglia del riferimento), `to_dict()` e `correction(x, y)`;
`summary()` dice cosa ha fatto la ricerca. Il DEM scritto è `z(x + dx, y + dy) - (dz + tilt_x (x -
x0) + tilt_y (y - y0))` sulla griglia del DEM di partenza, float32 con NaN dove è vuoto (BigTIFF
quando serve, overview). Su un rilievo sintetico a celle di 1 cm spostato di 7 e -4 cm, alzato di
1,5 cm e inclinato di 1,8 mm/m, con una buca scavata nel frattempo, lo spostamento torna entro un
millesimo di cella, `dz` entro 0,2 mm, l'NMAD sul terreno stabile passa da 15 a 1 mm (il rumore) e il
volume della buca è giusto entro lo 0,2 % (sbagliato dell'11,5 % prima). Due rilievi spostati di
4,3 m verso est e 2,7 m verso sud, 3 m più in alto e inclinati di 2,2 mm/m, sovrapposti sull'80 %
dell'area, con una buca scavata nel frattempo, su un terreno accidentato con rilievi tutti più corti
dello spostamento: la ricerca trova lo spostamento entro un decimo delle sue celle, la stima entro un
millesimo di cella, l'NMAD passa da 21 cm a 3 mm e il volume della buca è giusto entro lo 0,2 % (senza
la ricerca il DEM resta dov'è: mancano tre quarti della buca e compaiono 0,56 m³ di riporto che non
c'è). 4 milioni di celle richiedono 3 s e 36 milioni 15 s, di cui circa un secondo per la ricerca.

**`chunk.coregister_dem(...)`**: il DEM com'era resta tra le versioni (`versions`), quello spostato
diventa il DEM attivo nella cartella del chunk, con il nome `name` o "DEM coregistrato su
<riferimento>"; `chunk.meta["dem"]["coregistration"]` conserva le misure con `reference`,
`reference_chunk`, `reference_version`, `version` (il DEM conservato) e `when`. Un riferimento che è
il DEM stesso dà `ValueError`.

**`method="xdem"`** usa la libreria xdem (`pip install pyarchinit-photogrammetry[coreg]`; non è in
`all` né nell'applicazione pacchettizzata): `NuthKaab` e, con `tilt`, `Deramp` di primo grado,
stimati sul terreno stabile di questo modulo (le celle cambiate trovate sulle differenze prima della
coregistrazione), senza la ricerca iniziale: per DEM distanti metri serve `"auto"`. Quanto xdem ha
applicato viene misurato sul suo risultato, così spostamento, scarto e inclinazione si leggono come
sopra; quando le griglie sono diverse il risultato copre la parte del DEM sulla griglia del
riferimento. `"auto"` e `"nuth_kaab"` sono l'implementazione del programma.

## Prospetti: ortofoto e rilievo su un piano o un cilindro

Un sistema di riferimento porta una cella raster `(u, v)` (u lungo la superficie, da sinistra a destra
come la vede l'osservatore, v verso l'alto, metri) e una profondità `d` (verso l'osservatore) nel
mondo: `engine.elevation.Plane(origin, u_axis, v_axis)` (`normal = u x v`) o `Cylinder(centre, axis,
radius, inside, start)` (inside: visto dall'asse, un pozzo o un'abside; outside: una torre o una
colonna). La superficie di una cella è il primo punto in cui un raggio dal lato dell'osservatore
colpisce il modello, tenuto entro `depth=(dmin, dmax)` (ciò che sta davanti a `dmax` - un ponteggio,
una sezione lasciata davanti al muro - viene attraversato).

| Chiamata | Descrizione |
| --- | --- |
| `engine.elevation.plane_from_line(chunk, p1, p2, side=None)` | il piano verticale per la traccia di un muro (punti in pianta), visto da `side` (predefinito: da dove stanno le foto) |
| `plane_from_points(points, toward=None)` | il piano di tre o più punti mondo (marker su un muro) |
| `plane_from_markers(points, a, b, c=None, d=None, toward=None, heights=True)` | il piano dei marker con gli assi scelti, come la proiezione planare di Metashape: u da `a` verso `b` (0 su `a`), v lungo `c` -> `d` o perpendicolare e verso l'alto; rivolto verso `toward` (le camere) |
| `plane_from_view(centre, toward, up, heights=True)` | il piano di una vista: per `centre`, rivolto verso `toward`, v lungo l'`up` dello schermo |
| `with_heights(plane)`, `heights_measured(frame)` | v diventa la quota mondo quando l'asse v è verticale entro un grado; se lo è |
| `cylinder_from_circle(chunk, points, inside=True, axis="vertical", axis_points=None, depth=None)` | il cilindro per un cerchio adattato a punti in pianta; il suo asse da `cylinder_axis`, tenuto in `Cylinder.tilt` |
| `cylinder_axis(chunk, circle, method="vertical", points=None, tolerance=0.3, depth=None)` | l'asse di un cilindro e `info` (`method`, `tilt_deg`, `azimuth_deg`, `residual_m`, `centre_z`) |
| `build_elevation(chunk, frame, resolution=None, name=None, depth=None, blending="mosaic", colour_correction=None, ghosting=False, fill_holes=True, progress=None, workers=None, max_angle=80, bounds=None, kind="elevation", scale=None, u_map=None, texture=None, extend=None, heights=None, skip_backlit=False)` | ortofoto e rilievo (`d`, float32) del sistema come GeoTIFF in metri del sistema, elencati in `chunk.meta["elevations"]`; `kind="section"` tiene solo quello che sta dietro al piano e salva il profilo; `scale` per difetto `cylinder` su un cilindro, `wall` su un muro tracciato; `extend` e `heights` per un muro tracciato; `skip_backlit` lascia fuori le foto in controluce |
| `build_like(chunk, entry, name=None, progress=None, workers=None, source=None, same_frame=False)` | un prospetto di `chunk` sul sistema e sulla griglia di `entry` (di questo chunk o di `source`, nello stesso sistema di riferimento): gli stessi pixel, per confrontare le campagne |
| `same_crs(a, b)` | due sistemi di riferimento di chunk confrontati per significato, non per testo |
| `wall_map(surface)`, `wall_length(entry)` | la `u_map` che fa di u la lunghezza lungo il muro; la lunghezza del muro tutto intorno |
| `cut_profile(chunk, frame, bounds=None, simplify=0)` | la linea dove un piano taglia il modello, polilinee di `(u, v)` |
| `read_profile(chunk, entry)`, `write_profile_dxf(chunk, entry, path)` | il profilo di una sezione; come DXF nelle coordinate del prospetto (layer PROFILO, MARKER) |
| `markers_on(chunk, entry)` | `(nome, u, v, d)` dei marker che stanno su un prospetto |
| `elevations(chunk)` | i prospetti di un chunk |
| `elevation_paths(chunk, entry)` | i file dell'ortofoto e del rilievo di uno |
| `remove_elevation(chunk, id)` | ne toglie uno |

**`build_elevation(...)`** fa girare il motore dell'ortofoto sul sistema del prospetto (stessa scelta
delle foto, fusione, correzione del colore) e scrive i file in `<dati chunk>/elevations/<id>/`
(sistema nei tag e in `frame.json`). `bounds=(u0, v0, u1, v1)` costruisce solo quella parte (quello che
mostra una vista); senza, la parte del modello dentro la fascia di profondità. La voce dice `kind`,
`bounds`, `v_is_height` e, per una sezione, il file `profile`. Riga di comando: `ppg elevation`.

**L'asse di un cilindro.** I metodi di `cylinder_axis`: `vertical` ([0, 0, 1], centro a quota 0, v = la
quota); `region` (l'asse Z locale di `chunk.meta["region"]`, ValueError senza regione); `crest` (la normale
verso l'alto del piano della cresta: il vertice più alto del modello ogni 5 gradi dentro la fascia radiale
`depth`, predefinita (-3, 3) m, un piano adattato due volte senza i punti oltre 3 MAD; ValueError quando il
90° percentile degli scarti supera `tolerance`); `points` (due punti mondo, in basso e in alto, distanti
almeno 1 m). L'azimut è la direzione verso cui pende la sommità dell'asse (0 = nord, in senso orario).
Un asse inclinato passa per il centro della torre: il muro (i vertici entro `depth` dal cerchio in pianta)
guardato lungo l'asse, un cerchio adattato lì (`info["fitted_radius"]`), il punto dell'asse a `centre_z` in
`info["centre"]` - lì v = 0 (la quota media della cresta, il punto medio dei due punti, la quota media del
modello); `points` dà anche `info["points_drift_m"]` e
`info["points_angle_deg"]`: il muro (i vertici della fascia sul cerchio robusto, non il terreno) guardato lungo la linea dei punti, cerchi adattati al suo quinto più basso e
a quello più alto, lo spostamento dei loro centri e l'angolo che fa - quanto la linea è lontana dall'essere
parallela alla torre. Con un
asse inclinato v è la distanza lungo l'asse. L'inclinazione è scritta nel sistema (`"tilt"`) e nella voce (`entry["tilt"]`).

**La scala sulla parete.** `Cylinder(..., u_map=[[theta_gradi, u], ...])`: theta da `start` nel verso in
cui cresce u, un giro intero, entrambe le colonne crescenti; `point` e `coords` la interpolano nei due sensi.
Senza, u = theta x raggio. `build_elevation(scale="wall")` misura la profondità mediana del muro in colonne di
1 grado, costruisce la mappa con la lunghezza della traccia del muro (da -180 gradi, u = 0 su `start`: la
cucitura resta dove sta senza mappa) e costruisce lo sviluppo su di essa; `entry["scale"] = "wall"`. Con
`scale="cylinder"` la mappa di un sistema viene lasciata fuori (lo sviluppo è sul cilindro, come chiesto). Le voci
senza `tilt` e `u_map` sono verticali e sul cilindro, come prima della 1.7.1.

**La stessa griglia in un altro chunk.** `scale="wall"` misura di nuovo la mappa sul rilievo del chunk in cui
costruisce, quindi un'altra campagna sullo stesso muro avrebbe un'altra griglia. Per tenerla:
`build_elevation(..., u_map=mappa)` (lo sviluppo su quella mappa, `scale` allora "wall"), `scale="keep"` (il sistema
così com'è: un sistema letto con `frame_from_dict(entry["frame"])` tiene la sua mappa, un cilindro senza resta sul
cilindro), o `build_like(chunk, entry, source=None)` - il sistema con la sua mappa, la risoluzione, `bounds`, la fascia di
profondità, il tipo, la fusione, la correzione del colore (attiva o no, rimisurata sulle foto di questo chunk), il
filtro delle immagini fantasma, il riempimento dei buchi e l'angolo massimo di `entry`, così le due ortofoto e i due
rilievi stanno sugli stessi pixel. Non si copiano le patch e i disegni del prospetto di partenza. I chunk devono essere
nello stesso sistema di riferimento, confrontato per significato (`same_crs`; altrimenti ValueError). Due chunk LOCAL
hanno mondi propri: un prospetto di un altro chunk con un sistema locale si rifiuta, a meno che `same_frame=True`
dica che i due stanno nello stesso sistema (allineati, uniti, orientati sugli stessi marker) - altrimenti la griglia
potrebbe venire vuota o fuori posto senza dirlo. Senza `name` il nuovo prende il nome di partenza reso distinto
("Torre (2)"). La voce nuova dice `grid_of` (l'id di `entry`) e `grid_of_stale` quando quello di partenza è stato
costruito in una trasformazione di un'altra scala (detto anche nel log). Riga di comando: `ppg elevation --like ID
[--like-chunk CHUNK] [--same-frame]`.

**Foto in controluce.** `elevation.blown_share(cam)` è la quota dei pixel di una foto (letta ridotta di 4) con tutti e
tre i canali a `BLOWN_LEVEL` (250) o oltre; `build_elevation(..., skip_backlit=True)` lascia fuori le foto oltre
`BACKLIT_SHARE` (0,02), la voce dice `skip_backlit` e `backlit_skipped`, la correzione del colore è misurata sulle
foto tenute solo per quella costruzione; `RuntimeError` quando tutte le foto sono in controluce. `build_like` costruisce
come era stato costruito il prospetto di partenza. Riga di comando: `ppg elevation ... --skip-backlit`. Sono aperte ed esaminate solo le foto che
vedono la parte costruita (`elevation.photos_seeing(chunk, surface)`: una griglia di punti del riferimento proiettata
in ogni foto, solo pose e sensori), e le loro quote restano in `chunk.meta["blown_shares"]` (chiave della camera ->
dimensione, ora, quota; nessun percorso, valgono anche a progetto spostato): una costruzione successiva, una ricostruzione o una campagna dello stesso chunk decodifica
solo le foto il cui file è cambiato (`elevation.blown_shares`).

### Muri tracciati in pianta

Un muro tracciato in pianta è il sistema `engine.wall_path.WallPath` (anche `elevation.WallPath`, `kind` "path"): una
linea della pianta (x, y nel sistema del chunk) con un arco a ogni vertice, così la sua normale gira senza salti -
davanti a uno spigolo convesso la striscia si apre a ventaglio, in uno spigolo rientrante non si ripiega. `u` è la
lunghezza lungo la linea (attraverso `u_map`, coppie `[s, u]`: la lunghezza sulla faccia), da sinistra a destra per chi
guarda stando a destra del verso di percorrenza; `v` è la quota (Z del mondo); `d` lo scostamento lungo la normale,
verso chi guarda. Dove due parti della linea sono ugualmente vicine (il centro di un arco, metà di una stanza) il
sistema finisce `CLEARANCE` (0,02 m) prima di quel posto: nessun punto del mondo si vede due volte. `frame_from_dict`
legge `"path"`, `"cylinder"`, `"plane"` (o nessun tipo); un altro tipo è un `ValueError`.

| Chiamata | Descrizione |
| --- | --- |
| `WallPath(vertices, radius=DEFAULT_RADIUS, radii=None, u_map=None, clicked=None)` | il sistema; `point(u, v, d)`, `view(u, v)`, `coords(p)` (NaN fuori dai suoi limiti), `max_depth_at(u)`, `min_depth_at(u)`, `length()`, `min_radius()`, `corners()` (`s`, `u`, `angle_deg` - positivo se convesso -, `radius`, `xy` di ogni spigolo), `u_of(s)`, `s_of(u)`, `trace_line(u0=None, u1=None)` (la linea in pianta con gli spigoli vivi), `to_dict()` |
| `wall_path.TraceRefused(reason, message="")` | un `ValueError`; `reason` in `REASONS`: `points` (meno di due punti diversi), `crosses` (la linea si incrocia o si tocca), `turns_back` (una svolta oltre `MAX_TURN_DEG`, 170), `side` |
| `wall_path.corner_radii(vertices, front=0.5, back=0.5)` | l'arco di ogni vertice: `front + CLEARANCE`, meno a una svolta stretta, così uno spigolo rientrante tiene la profondità davanti |
| `wall_path.ordered(points, side)`, `smooth_trace(points, sigma)` | la linea nell'ordine di chi guarda; una linea cliccata con molti punti smussata su `sigma` m |
| `engine.wall_trace.side_votes(chunk, points)` | `{"left": peso, "right": peso}`: le foto allineate dai due lati, ognuna pesata per come vede la faccia (una foto nadirale non pesa) |
| `wall_trace.side_of(chunk, points, side="auto")` | `"left"` o `"right"`: una parola com'è, un punto in pianta `(x, y)` dal lato di chi guarda, o `auto` (le foto) |
| `wall_trace.snap_trace(chunk, points, side="auto", band=2.5, heights=None, step=0.05, samples=40, progress=None)` | la linea cliccata spostata sulla faccia del modello, un tratto dritto alla volta: `points`, `snapped`, `shift` (per vertice), `median_shift`, `max_shift` (la fascia al massimo, tranne a un angolo), `segments` (ognuno con `kept`: la linea trovata non è stata presa - oltre la fascia, o un'altra faccia rispetto ai vicini), `kept` |
| `wall_trace.path_from_trace(chunk, points, side="auto", front=0.5, back=0.5, snap=True, band=2.5, heights=None, smooth=0.0, clicked=None)` | `(WallPath, rapporto)`; il rapporto dice `side`, `snapped`, `median_shift`, `max_shift`, `kept`, `length`, `corners` |
| `elevation.face_map(surface, samples=200)` | la `u_map` che fa di `u` la lunghezza sulla faccia (colonne di `FACE_COLUMN`, 0,01 m; una colonna è della faccia dove il modello è incontrato a `FACE_ROWS`, il 10 %, delle sue quote; `NoSurface` quando nessuna lo è) |
| `elevation.height_range(chunk, frame, depth, span=None)` | le quote `(v0, v1)` del muro lungo la linea (percentili 0,5 e 99,5 del modello nella fascia), arrotondate verso l'esterno a `HEIGHT_STEP` (0,05 m) |
| `elevation.NoSurface` | un `ValueError`: nessuna faccia lungo la linea |
| `elevation.traces(chunk)`, `trace_layer(chunk)`, `TRACES_LAYER` | le tracce dei prospetti di un chunk (non le sezioni): `id`, `name`, `kind`, `geometry` (LineString GeoJSON), `length_m`; come layer di linee "Tracce dei prospetti" (`etichetta`, `prospetto`, `prospetto_id`, `tipo`, `lunghezza_m`) |

**`build_elevation` su un muro tracciato.** `depth` è per difetto 0,5 m davanti alla linea e 0,5 m dietro, limitata
per ogni `u` dal sistema; senza `bounds` la parte costruita è la traccia da un capo all'altro, prolungata di
`extend=(prima, dopo)` metri lungo le tangenti ai capi, fra `heights=(v0, v1)` (per difetto `height_range`).
`scale="wall"` (il predefinito) misura `face_map` e la tiene nel sistema (`entry["scale"]` "wall"); `scale="trace"`:
`u` lungo la linea; `scale="keep"`: il sistema com'è; `u_map`: quella mappa. `bounds` sono in metri di quella `u` e si
danno al posto di `extend` e `heights`. Non vi si fa una sezione. Il nome predefinito è "Prospetto del muro".
`wall_length(entry)` è la lunghezza del muro da un capo all'altro della sua traccia sulla faccia. Un orientamento che
inclina un chunk con prospetti di muri tracciati viene rifiutato (`orient.OrientRefused`, `"path_elevations"`, con i
loro nomi) prima di cambiare qualsiasi cosa; una rotazione intorno a Z, uno spostamento e una scala muovono vertici,
archi e `u_map` con il chunk.

**Disegni.** Il collocamento in 3D dei disegni di un prospetto su muro tracciato (`world_tables`, il GeoPackage del
mondo, il DXF 3D, `elevation_drawings.drawings(world=True)`) infittisce ogni geometria a `max(2 x risoluzione,
PLACE_STEP)` (0,02 m) e mette ogni vertice in `frame.point(u, v, d)`, con `d` letta sul rilievo; un vuoto del rilievo
fino a `PLACE_GAP` (0,25 m) lungo `u` è scavalcato. `elevation_drawings.transfer` su un prospetto di muro tracciato
sposta un record solo quando ogni vertice cade sul sistema, dentro la sua fascia di profondità ed entro
`max(3 x risoluzione, 0,05)` m dal suo rilievo.

**Campagne: `engine.elevation_groups`.** I prospetti di un muro in più chunk, costruiti su una griglia sola, restano
come un gruppo in `chunk.meta["elevation_groups"]` (`KEY`) del chunk di riferimento: `id` (`g` + 8 esadecimali),
`name`, `reference`, `members` (`chunk`, `id`, `date`), `composite`.

| Chiamata | Descrizione |
| --- | --- |
| `build_on_chunks(doc, chunk, entry, chunks, same_frame=False, dates=None, progress=None, workers=None)` | `entry` costruito di nuovo su ciascuno di `chunks` (`build_like`), ognuno un membro del suo gruppo: `{"group", "built": [(chunk, entry)], "refused": [{"chunk", "code", "reason"}], "empty": [nomi]}`; `code` in `CODES`: `already`, `no_model`, `crs` (con `theirs` e `mine`), `local`; un errore tiene quello che è stato costruito (`exc.campaigns`) |
| `campaign_date(chunk)`, `parse_date(text)` | la data di una campagna: `chunk.meta["date"]`, se no la data EXIF mediana delle sue foto; `AAAA-MM-GG` |
| `groups(chunk)`, `group_of(doc, chunk, eid)` | i gruppi tenuti in un chunk; `(chunk di riferimento, gruppo)` di un prospetto, o None |
| `new_group(chunk, entry)`, `add_member(group, chunk, entry, date=None)`, `set_date(group, chunk_key, eid, date)` | un gruppo e i suoi membri, a mano |
| `members(doc, chunk, group)` | i membri risolti: `chunk`, `entry`, `date`, `label`, `record`, per data (quelli senza data per ultimi) |
| `engine.elevation_sheet.comparison_sheet(doc, chunk, group, out_path, title=None, max_width=6000, dpi=200, progress=None, overwrite=True)` | la scheda di confronto (PNG o JPEG, un PDF accanto): fasce su un asse `u` solo, quote ogni `HEIGHT_TICK` (0,5 m), spigoli tratteggiati; restituisce `image`, `pdf`, `factor`, `px_per_m`, `bands`, `v_ticks`, `u_ticks`, `corners`, `skipped`, `reasons`, `codes` (`gone`, `grid`, `shift`); `FileExistsError` con `overwrite=False` quando un file c'è già |
| `engine.elevation_composite.composite(doc, chunk, group, threshold=0.15, name=None, match=True, progress=None)` | il composito nel chunk di riferimento: per ogni cella la campagna più recente, una più vecchia più profonda di oltre `threshold` (`DEEPER`) o dove la cella è vuota; `match` i colori (guadagno tenuto entro `GAIN_LIMITS`, 0,5-2; solo la media sotto `MATCH_MIN_CELLS` celle in comune); rifatto al suo posto; `sources.tif` per cella; `Undated` (un `ValueError`) finché una campagna non ha data |
| `elevation_composite.is_stale(doc, chunk, entry)`, `composites(chunk)`, `undated(doc, chunk, group)`, `match_colours(rgb, reference, where, info=None)` | se un composito è da rifare (una fonte ricostruita, corretta, sparita, o le campagne o le loro date cambiate); i compositi di un chunk; le campagne senza data |
| `elevation.entry_from_rasters(chunk, like, rgba, relief, name=None, kind="composite", extra=None, replace=None)` | un prospetto fatto da raster sulla griglia di `like`; `source` "rasters"; le patch vi sono rifiutate (`patches.CompositePatched`) |
| `elevation.source_stamp(entry)`, `grid_of(entry)`, `new_build()` | il timbro di una costruzione e delle sue patch; `(origine, forma)` della griglia; il segno di una costruzione |

**Finitura: `engine.elevation_finish`.** Un'esportazione: il prospetto non cambia.

| Chiamata | Descrizione |
| --- | --- |
| `finish(chunk, entry, out_path, fill=True, mask=True, level=True, targets=True, reduce=1, quality=92, max_hole=0.5, progress=None)` | il prospetto rifinito e scritto come JPEG o GeoTIFF RGBA (con la trasformazione e i tag del prospetto, `ppg_finish`): le mire (`TARGET_HALF_SIDE`, 0,18 m) fatte buchi, i buchi riempiti (`fillable`: fino a `max_hole` sempre, più grandi dove il rilievo ha superficie, se no un'apertura contata in `openings`), il colore uniformato (Lab, `LEVEL_SIGMA_PX` 250), fuori dall'estensione mascherato; rifiutato dentro i dati del progetto, oltre `MAX_PIXELS` (nomina il `reduce` che ci sta) |
| `span(valid)`, `fillable(holes, measured, cell, max_hole=0.5)`, `fill_holes(rgb, valid, holes)`, `level_colours(rgb, valid, sigma=250.0)`, `inside_folder(path, folder)` | i passi, uno per uno |

**Tracciamento automatico: `engine.wall_auto`.** Sul DEM del chunk.

| Chiamata | Descrizione |
| --- | --- |
| `follow(chunk, points, mask=None, radius=2.0, progress=None)` | la linea fra i capi cliccati (e i punti di passaggio, in ordine) lungo la cresta: `{"points", "on_ridge", "cell"}`; `on_ridge` sotto 0,5 è debole; `FollowRefused` (`points`, `outside`, `no_path`); `RuntimeError` senza DEM |
| `proposals(chunk, min_height=0.3, min_length=3.0, radius=2.0, progress=None)` | i muri della pianta come linee candidate, le più lunghe prima |
| `sam_mask(chunk, segmenter, points, margin=10.0, max_side=1536)` | `(maschera, trasformazione)` del muro sull'ortofoto ritagliato da SAM 2.1 (un processo a parte) a partire dai clic, per `follow(mask=...)` |
| `crest_map(dem, resolution, reach=2.0)` | `(height, centred, walled)` di ogni cella: quanto sta sopra il terreno da tutte e due le parti entro `reach` m (il terreno cercato solo fino alla prima cella più alta di `BLOCK` = 0,10 m), quanto è vicina al mezzo della cima (0-1) e se un lato è una struttura più alta (`STEP_RISE` 0,5 m; forza per `STEP_WEIGHT` 0,5); prima il DEM è aperto e chiuso con un disco di `SMOOTH` 0,1 m |
| `strength_map(dem, resolution, ortho=None, mask=None, radius=2.0)`, `least_cost(strength, start, goal, resolution)`, `simplify_line(points, tolerance=0.1)` | i pezzi |

**Riga di comando.** `ppg elevation P --path "X1,Y1 X2,Y2 ..." [--side auto|left|right|X,Y] [--extend A,B]
[--heights V0,V1] [--snap] [--snap-band 2.5] [--smooth 0] [--scale wall|trace] [--skip-backlit]` (la linea
come data se manca `--snap`; `path_from_trace` da sola aggancia per default, i chiamanti del programma passano `snap`
esplicitamente);
`--like ID --chunks "A,B" [--dates "A=AAAA-MM-GG,..."] [--same-frame]`; `--like ID --compare OUT [--title T]
[--overwrite]`; `--like ID --composite [--deeper 0.15]`; `--like ID --finish OUT [--no-fill] [--no-mask] [--no-level]
[--no-targets] [--reduce N] [--max-hole 0.5]`. Vedi [la guida](gui/processing.md#un-muro-tracciato-in-pianta).

### Disegni sui prospetti e sulle sezioni

La finestra tiene ciò che si disegna su un prospetto o una sezione nel suo sistema:
`chunk.meta["drawings"]["frames"][<id del prospetto>] = {"units", "quote", "points", "stones"}`, in metri `(u, v)`;
i disegni della pianta restano in cima a `chunk.meta["drawings"]` (i progetti senza `frames` si leggono come prima).
`MainWindow.drawings_frame` è None sulla pianta, l'id del prospetto quando ne è mostrato uno. Una quota su un
prospetto tiene `u`, `v` e ha `x`, `y`, `quota_q` = il suo punto nel mondo sulla superficie.

| Chiamata | Descrizione |
| --- | --- |
| `engine.elevation.world_of(entry, u, v, d=None, chunk=None)` | il punto nel mondo (CRS del chunk) di `(u, v)` alla profondità `d`; `d` None: sulla superficie, dal rilievo (serve `chunk`; None dove il rilievo non ha valore) |
| `relief_at(chunk, entry, u, v)` | la profondità della superficie in `(u, v)` |
| `frame_drawings(chunk, id)` | i disegni tenuti con il prospetto `id` |
| `export_drawings(chunk, entry, folder, scale=None, stem=None, raster=False, dxf_3d=True)` | `{"dxf", "svg", "png", "gpkg", "gpkg_world"}` (+ `"dxf_3d"`, `<stem>_disegni_3d.dxf` nelle coordinate del rilievo, con `dxf_3d`; + `"ortho"` con `raster`): DXF in `(u, v)` (layer US, USM, QUOTE, PIETRE, PUNTI, PROFILO), SVG in scala 1:`scale` sopra l'ortofoto, PNG, il GeoPackage sviluppato (tabella `frame` con il piano; `unita`, `quote`, `punti`, `pietre` in `(u, v)`, senza CRS, con una colonna `geom_world` in WKT) e il GeoPackage in 3D sul rilievo |
| `world_tables(chunk, entry, data=None, trace=False)`, `write_world_tables(con, tables, srs_id, prefix="")` | i disegni collocati sul rilievo in 3D (`unita`, `quote`, `punti`, `pietre`, `profilo` di una sezione; con `trace`, `traccia`: la traccia in pianta a metà altezza con `nome`, `prospetto`, `prospetto_id`, `tipo`), nel CRS del prospetto (`entry["crs"]`); su un muro tracciato ogni vertice va sulla superficie del muro; scritti con la Z in un GeoPackage aperto |
| `io.qgis_link.LiveLink.write_elevations({id: (crs, tabelle)})`, `elevation_tables()` | quelle tabelle nel GeoPackage dal vivo come `prospetto_<id>_<nome>` (in un solo senso), lette anche dal collegamento con RustGIS (`RustGisLink.refresh_elevations()`) |
| `io.qgis_link.PLAN_TABLES`, `two_way_tables()`, `plan_identities(layers)` | le tabelle degli altri disegni della pianta (`poligoni`, `curve`, `linee`, `punti`), rilette da `LiveLink.read_changes()` come quelle nei due sensi; tutte le tabelle rilette; `{ppg_id: (tabella, layer, attributi)}` degli elementi dei layer della vista 2D come `LiveLink.write` identifica le loro righe. Un layer dato a `LiveLink.write` con `"sent": False` (nascosto nel pannello *Layer*) è trattenuto: identificato con gli altri, le sue righe escono dal file e dal suo registro (niente riletto come eliminato) finché non viene inviato di nuovo; lo stesso per i disegni liberi di un layer non visibile (`free_drawings.set_layer(..., visible=False)`); `RasterView.layer_shown(nome, mostrato)` è emesso quando un layer viene mostrato o nascosto. La finestra tiene le modifiche dei layer che non disegna lei in `chunk.meta["plan_edits"]` (`{layer: {"rev", "changed", "deleted", "added"}}`) |
| `io.qgis_link.live_vectors(path)`, `layer_subset(layer)`, `project_layers(qgs)`, `layers_not_in_project(have, vectors)`, `feature_kind(attrs, default)`, `legacy_identities(layers)` | i layer che `build_project` dà a QGIS per i disegni della pianta: uno per ogni layer con righe nel GeoPackage dal vivo, filtrato sulla colonna `layer` (`"subset"`) con il suo nome come valore predefinito di quella colonna (`LiveLink.free_vectors()` fa lo stesso per i disegni liberi, `elevation_tables(filled=True)` lascia fuori le tabelle vuote); i `(tabella, layer)` che un `.qgs` scritto mostra e i layer che non mostra ancora; il tipo di un elemento dalla sua geometria (la sua tabella); `{identità fino alla 1.7.8: identità di adesso}` degli elementi di un layer di linee e poligoni |
| `io.qgis_link.build_project(..., restyle=False)`, `io.qgis_styles.harvest(qgs)`, `qml_for(qgs, key)`, `kept_styles(qgs)`, `reset(qgs)`, `ensure_default_styles(con, tables)`, `user_default_tables(gpkg)` | il progetto dell'utente tenuto: lasciato com'è quando mostra tutti i layer, altrimenti aggiornato sul posto dal Python di QGIS (`report["kept"]`, `"added"`, `"removed"`, `"restyled"`); gli stili cambiati a mano in QGIS conservati come `.qml` in `<progetto>_stili/` e dati ai layer scritti di nuovo; `restyle` ridà ai layer del programma il suo stile; lo stile predefinito del programma per ogni tabella dal vivo in `layer_styles`, scritto una volta, uno predefinito salvato in QGIS rispettato |
| `PyArchInit.register_elevation_media(chunk, entry, paths, sito=None, link_us=None)` | il DXF e l'SVG registrati come media "Prospetto"/"Sezione" del sito (miniatura: `paths["png"]`), id tenuti in `entry["media"]`: una chiamata successiva riscrive file e anteprime con gli stessi id e collega le US aggiunte nel frattempo |

La finestra tiene i disegni della pianta in `units`, `quote`, `probe_points` e `stones` qualunque cosa sia mostrata, e
quelli del prospetto mostrato in `frame_units`, `frame_quote`, `frame_points` e `frame_stones`; gli strumenti di
disegno, il ridisegno dei layer e Modifica > Annulla lavorano sugli insiemi mostrati (`shown_units`...). Il pacchetto
QField porta solo i disegni della pianta; il collegamento dal vivo con QGIS aggiunge quelli dei prospetti in 3D.

`engine.elevation_drawings` (dalla 1.10.0) legge e cambia i disegni di un prospetto fuori dalla finestra - per i
plugin, gli script e la riga di comando. Il formato salvato è quello sopra (`frames[<id>]`: `units`, `quote`,
`points`, `lines`, `stones` `{<id>: [WKT]}`); unità, linee e pietre stanno sul piano (`d` = 0), quote e punti di misura
sulla superficie (i loro `x`, `y` e quota). I piani sono nel sistema in cui il prospetto è stato fatto, `entry["crs"]`.

| Chiamata | Descrizione |
| --- | --- |
| `entries(chunk)`, `entry_of(chunk, id)`, `frame_of(entry)` | i prospetti del chunk, uno per id, il suo piano o cilindro |
| `world_of_uv(entry, uv, d=0.0)`, `uv_of(entry, xyz)` | da `(u, v)` (+ profondità) a punti nel mondo `(N, 3)`, e ritorno a `(u, v, d)` |
| `surface_depths(chunk, entry, uv)` | la profondità della superficie (il rilievo) in ogni `(u, v)`; NaN dove non ce l'ha |
| `drawings(chunk, id, world=False)` | i disegni come record con geometrie shapely in `(u, v)` (`units`: `id`, `us`, `area`, `tipo`, `sito`, `layer`, `attributes`, `geometry`; `quote`, `points`: `id`, `u`, `v`, `geometry`, `record`; `lines`: `id`, `kind`, `attributes`, `geometry`; `stones`: `n`, `geometry`), con `world` (Z, nel sistema del prospetto) se richiesto; copie |
| `counts(chunk, id)`, `has_drawings(chunk, id)` | quanti di ogni tipo |
| `add_units(chunk, id, units)` | `UnitPolygon` in `(u, v)` tra i disegni del prospetto (non quello mostrato dalla finestra: `Context.add_units(..., elevation=)` li gestisce tutti e due) |
| `take_frame(chunk, id)`, `give_frame(chunk, id, data)` | i disegni fuori dal chunk e di nuovo dentro (la rimozione del prospetto: lo fanno `core.removal` e `engine.elevation.remove_elevation`) |
| `transfer(chunk, source, target, copy_=True, surface=True)` | i disegni di un prospetto dati a un altro attraverso i loro punti nel mondo (sulla superficie del primo dove ha un rilievo); le quote tengono il loro punto nel mondo |
| `migrate_legacy(chunk)` | i disegni dei progetti prima della 1.7.0 spostati dalla pianta al loro prospetto (lo chiama `Document` all'apertura, in memoria); restituisce quanti sono stati spostati e quanti stanno su più prospetti (quelli restano) |
| `write_dxf_3d(chunk, entry, path)` | i disegni in 3D come DXF (polilinee 3D e punti) nel sistema del prospetto |
| `world_features(chunk, eids=None, data=None)` | i disegni come elementi 3D (`id`, `kind`, `xyz`, `elevation`) per la vista 3D (`ModelView.set_guests`) |
| `write_snapshot(gpkg)`, `read_unfolded(gpkg)`, `apply_unfolded(chunk, id, gpkg)` | il GeoPackage sviluppato di *Apri il prospetto in QGIS*: ciò che vi è stato scritto, ciò che QGIS ha cambiato da allora (`changed`, `added`, `deleted` per tipo), quei cambiamenti nei disegni |

La finestra li mostra nella vista 3D (*Vista > Disegni dei prospetti nella vista 3D*, `ModelView.set_guests`, in sola
lettura), li elenca sotto il loro prospetto nell'area di lavoro (righe di tipo `"elevation_drawings"`), rilegge il
progetto QGIS del prospetto (*QGIS > Rileggi il prospetto da QGIS*) e dà i disegni di un prospetto a un altro
(*Disegni da un altro prospetto...*). Plugin: `Context.shown_elevation()`, `Context.show_elevation(id)`, `Context.elevations(chunk=None)`,
`Context.elevation_drawings(elevation=None, chunk=None, world=False)` e `Context.add_units(..., elevation=id)`
([Plugin](plugins.it.md)).

## Maschere delle foto

Una maschera è un PNG a un canale grande quanto la sua foto, bianco dove la foto conta e nero dove è
mascherata (la convenzione di Metashape e di COLMAP), conservato in `<dati chunk>/masks/<chiave
camera>.png`. Le aree mascherate restano fuori dall'abbinamento (COLMAP ignora i loro punti chiave;
le foto senza maschera ne ricevono una bianca, perché COLMAP salta una foto la cui maschera manca),
dalle mappe di profondità (nessuna profondità lì, anche dopo il PatchMatch di COLMAP:
`engine.dense.mask_depth_maps`), dall'ortofoto e dalla texture (una foto non vede una cella o una
faccia mascherata).

| Chiamata | Descrizione |
| --- | --- |
| `engine.masks.import_masks(chunk, folder, template=None, invert=False)` | da file immagine con il nome delle foto (`{stem}_mask.png`, `{stem}.png`, `{name}.png`... o `template` con `{name}`, `{stem}`, `{label}`); `folder=None`: il canale alfa delle foto |
| `export_masks(chunk, folder, template="{stem}_mask.png")` | le maschere scritte come file con il nome delle foto |
| `read_mask(chunk, cam)` | la maschera di una foto come array (`keep`: True dove la foto conta) |
| `write_mask(chunk, cam, keep)` | conserva un array come maschera di una foto |
| `remove_masks(chunk, cams=None)` | toglie le maschere (tutte per impostazione predefinita) |
| `masked_cameras(chunk)` | le foto che hanno una maschera |
| `masks_from_background(chunk, folder, tolerance=12)` | l'oggetto è ciò che differisce da foto dello sfondo scattate dalle stesse posizioni |
| `masks_from_colour(chunk, colour, tolerance=40)` | un fondale di un solo colore (RGB) mascherato |
| `masks_from_model(chunk, cams=None)` | si tiene solo ciò che il modello copre (dopo una prima ricostruzione) |
| `masks_with_sam(chunk, segmenter, cams=None)` | SAM 2.1: l'oggetto al centro di ogni foto |
| `paint_polygon(chunk, cam, polygon, masked=True)` | maschera (o restituisce) un poligono di pixel a mano |
| `chunk.match_photos(..., exclude_stationary=True)` | scartate le corrispondenze verificate che non si muovono tra due foto: lo sfondo di un turntable fotografato da una camera fissa |
| `engine.sfm.remove_stationary_matches(db)` | lo stesso su un database COLMAP |

**`masks_from_background(...)`** prende una foto dello sfondo per foto (stessi nomi), oppure una
sola per una camera fissa.

**`chunk.match_photos(..., exclude_stationary=True)`** scarta le corrispondenze che si muovono meno
di 2 px o dello 0,15 % della foto.

## Patch dell'ortofoto e della texture

Una patch prende i colori di un'area dell'ortofoto da foto scelte a mano: un dict in
`chunk.meta["orthomosaic"]["patches"]`, `{"id", "polygon" [[x, y], ...] (CRS del chunk), "photos"
[etichette], "mode" "assign"|"exclude", "surface" "dem"|"ground"}` (una patch successiva copre una
precedente).

| Chiamata | Descrizione |
| --- | --- |
| `chunk.add_ortho_patch(polygon, photos, mode="assign", frame=None)` | una nuova patch; `frame` è l'id di un prospetto: la patch resta su quel prospetto (poligono nei suoi metri `(u, v)`) |
| `engine.patches.add_patch(chunk, polygon, photos, mode, surface="dem", frame=None)` | lo stesso; `surface="ground"` proietta l'area sul terreno circostante invece che sul DEM (`ValueError` su un prospetto) |
| `chunk.update_orthomosaic(progress=None, skip_unreadable=False)` | ridisegna solo le celle delle patch aggiunte, cambiate o tolte da quando il file è stato scritto, poi le overview di quelle finestre |
| `chunk.ortho_patches` | le patch della pianta |
| `chunk.elevation_patches(frame)`, `engine.patches.patches(chunk, frame=None)`, `engine.patches.entry_of(chunk, frame)` | le patch di un prospetto (o della pianta); la voce del prospetto |
| `chunk.update_elevation(frame, progress=None, workers=None, skip_unreadable=False)` | come `update_orthomosaic` per l'ortofoto di un prospetto: ridisegna solo le celle delle sue patch cambiate, con le impostazioni con cui è stata costruita (`engine.elevation.entry_settings(entry)`) |
| `chunk.remove_ortho_patch(id, frame=None)` | ne toglie una |
| `engine.patches.remove_patch(chunk, id, frame=None)`, `clear_patches(chunk, frame=None)` | ne tolgono una, o tutte |
| `engine.patches.changed_patches(chunk, frame=None)` | le patch aggiunte, cambiate o tolte da quando il file dell'ortofoto (o del prospetto) è stato scritto |
| `engine.patches.photos_for_area(chunk, polygon, limit=12, frame=None)` | le foto che inquadrano l'area, le migliori per prime: `label`, `coverage`, `visible`, `angle`, `gsd`, `score`, `used` |
| `engine.patches.previews(chunk, polygon, photos, max_side=320, frame=None)` | `({(label, surface): RGBA}, now, bounds)`: l'area da ogni foto su ogni superficie, il resto com'è |
| `chunk.patch_texture(photos, polygon=None, faces=None, mode="assign")` | colora di nuovo le facce del modello con texture dentro un poligono (visto dall'alto) o scelte per indice, dalle foto scelte |
| `engine.patches.photos_for_faces(chunk, faces)` | le foto che vedono quelle facce, le migliori per prime |
| `engine.patches.preview_faces(chunk, faces, photo)` | la parte di una foto in cui si vedono le facce |

**`engine.patches.add_patch(..., surface="ground")`** prende le quote lungo il poligono, pesate con
l'inverso della distanza all'interno: alberi e veicoli come li mostra la foto, buchi del DEM
riempiti.

**`chunk.update_orthomosaic(...)`** aggiorna le overview con `engine.overviews.refresh` (attraverso
il GDAL di rasterio; ogni overview rifatta quando non ci riesce); un'ortofoto di un altro programma
viene prima copiata nel chunk e i suoi pixel tornano dove si toglie una patch.

**`engine.patches.photos_for_area(...)`**: `visible` è la frazione non nascosta dal modello, `used`
la frazione che l'ortofoto prende adesso da quella foto.

**`chunk.patch_texture(...)`**: i texel che nessuna foto scelta vede tengono il loro colore.

`chunk.build_orthomosaic(..., patches=None)` applica le patch del chunk (passa `[]` per lasciarle
fuori). Le foto di ogni tassello sono ordinate su tutte le sue celle, così un aggiornamento dà gli
stessi pixel di una costruzione.

## Barre di scala

Una barra di scala è la distanza nota tra due marker (`core.marker.ScaleBar`: `label`, `marker_a`,
`marker_b` (chiavi dei marker), `distance` in metri, `accuracy`, `enabled`, `checkpoint`).

| Chiamata | Descrizione |
| --- | --- |
| `chunk.add_scalebar(marker_a, marker_b, distance, accuracy=0.001, checkpoint=False, label=None)` | marker come oggetti, etichette, chiavi o codici dei target; la stessa coppia di nuovo modifica la barra |
| `chunk.scalebar(label_or_key)` | una barra |
| `chunk.remove_scalebar(label_or_key)` | ne toglie una |
| `chunk.scalebars` | tutte le barre |
| `chunk.import_scalebars(path, accuracy=0.001, delimiter=None)` | `marker_a, marker_b, distance[, accuracy[, check]]` per riga; restituisce `{"bars": [etichette], "missing": ["A-B"]}` |
| `markers.gcp.scalebar_errors(chunk)` | ogni barra: `label`, `marker_a`, `marker_b`, `distance`, `accuracy`, `type` (control/check), `enabled`, `estimated`, `error` (metri) |
| `markers.targets.generate_scale_bar(path, target_type="aruco_4x4_50", codes=None, distance_mm=200, marker_size_mm=40, page="A4", count=1)` | barre stampabili e il loro CSV, `(pages, csv)` |

`chunk.update_transform()` usa le barre di controllo (abilitate, non di verifica) così:

* nessun punto di controllo e nessun riferimento delle camere (o riferimenti delle camere che
  coprono meno di dieci volte la loro accuratezza, `cameras_span_their_accuracy`): la scala è la
  soluzione ai minimi quadrati di `scale * |a - b| = distance` pesata con `1 / accuracy²` (di due
  barre misurate ugualmente bene conta di più la più lunga); l'orientamento resta, l'origine è
  quella interna e il CRS diventa `LOCAL` (`method == "scalebars"`);
* lo stesso su un chunk georeferenziato altrove (un progetto importato, CRS non `LOCAL`) senza
  riferimenti abilitati: le barre lo scalano attorno al loro centro, conservando posizione,
  orientamento e CRS;
* tre o più punti di controllo, o riferimenti delle camere: la similarità è l'adattamento congiunto
  pesato ai minimi quadrati dei punti (`1 / accuracy²` sui loro residui 3D) e delle barre
  (`1 / accuracy²` su `scale * length - distance`), `markers.gcp.similarity_with_bars`: rotazione e
  posizione vengono dai punti, la scala da punti e barre insieme (`"markers+scalebars"`,
  `"cameras+scalebars"`, `"markers+cameras+scalebars"`); `use_cameras=True` o `False` impone l'uso
  dei riferimenti delle camere.

Il rapporto aggiunge `scale` (unità mondo per unità interna), `scalebars` (come `scalebar_errors`),
`scalebar_control_rmse` e `scalebar_check_rmse` (metri, None senza barre di quel tipo).

I marker vengono collocati da `chunk.triangulate_markers()` (`markers.gcp.triangulate_markers`): da
due foto o più vengono triangolati; misurati in una sola foto stanno dove il suo raggio incontra la
superficie, `gcp.surface_point(chunk, camera, x, y)` (la nuvola densa, altrimenti i punti di legame,
attraverso `core.geometry.point_on_ray`: un piano adattato ai punti attorno al raggio, prima in un
cilindro largo, poi in uno di circa 20 pixel alla profondità trovata; conservato per misura); un
marker senza proiezioni tiene la sua posizione. `gcp.views_of(chunk, marker)` conta le foto allineate
che lo misurano, `gcp.camera_ray(chunk, camera, x, y)` è il raggio di un pixel. Un marker collocato
in 3D (sistema interno) viene proiettato sulle foto che lo vedono con `gcp.project_marker(chunk,
marker, point, max_photos=60)`: dentro il fotogramma, davanti alla camera, non nascosto dalla
superficie vicino al marker, come proiezioni stimate.

Una proiezione (`core.marker.Projection`) ha `pinned` True quando è messa o confermata a mano, False
quando è rilevata (target codificati), None quando è solo stimata dal modello (le bandierine blu di
Metashape; le versioni precedenti leggono None come un rilevamento). `Projection.measured` è True per
le prime due: un marker con proiezioni misurate viene collocato solo da quelle, le stime servono solo
per un marker collocato in 3D e non entrano mai nell'ottimizzazione delle camere.
`gcp.photos_seeing(chunk, point, occlusion=True)` elenca `(camera, x, y, depth)` delle foto che
vedono un punto, prima le più vicine al centro (*Filtra le foto che vedono questo punto*);
`gcp.project_marker(chunk, marker, point=None, max_photos=60)` sostituisce le proiezioni stimate di
un marker dalla sua posizione; `gcp.views_of(chunk, marker, estimated=False)` conta le foto che lo
misurano (o, con `estimated`, che lo stimano soltanto).

`markers.refine.refine_markers(chunk, markers=None, min_score=0.8)` cerca ogni bandierina blu nella
sua foto per correlazione d'immagine: un ritaglio della foto in cui il marker è misurato (messo a mano
per primo, altrimenti la vista più nitida) e la foto della bandierina vengono campionati entrambi
sulla stessa griglia di punti sulla superficie al marker (il piano della nuvola densa, altrimenti dei
punti di legame, intorno a lui; un campione per pixel della foto più grossolana, levigato contro
l'aliasing), così prospettiva, rotazione, scala e distorsione dell'obiettivo non contano; un picco
netto della correlazione normalizzata (almeno `min_score`, 0,1 sopra ogni altro picco, entro +-10
campioni) sposta lì la bandierina a una frazione di pixel e ne fa una misura automatica (`pinned`
False); il marker viene triangolato di nuovo e le bandierine rimaste vengono stimate dalla sua nuova
posizione. Restituisce `{chiave marker: {"refined": {chiave camera: (dx, dy, score)}, "failed":
[chiavi camera], "reference": chiave}}`; `refine_marker(chunk, marker, ...)` fa un solo marker. Sulla
trincea sintetica, bandierine a 2-6 px dal target tornano entro 0,3 px dal centro rilevato.

Nell'ottimizzazione delle camere (`chunk.optimize_cameras`) le barre di controllo sono punti fissi
come i punti di controllo: `engine.sfm.bar_anchors(chunk, bars, fixed=None)` sposta i marker alle
loro estremità in modo che le barre abbiano la loro lunghezza, minimi quadrati di
`scale * length - distance` (pesati con `1 / accuracy²`) e degli spostamenti, pesati con
`engine.sfm.marker_precision(chunk, marker)` (l'accuratezza in pixel delle sue misure, 0,5 px,
portata alla sua distanza da ogni camera e combinata sulle foto); la compensazione poi tiene quelle
posizioni, osservate nelle foto. Servono tre punti fissi o più, non allineati: due barre, o barre e
punti di controllo. Sulla trincea sintetica, con marker misurati a 0,5 mm, una barra 6 mm troppo
lunga con un'accuratezza di 0,1 mm piega il blocco di 0,2 mm: le foto lo tengono, come in una
compensazione congiunta.

Importazioni: `integrations.metashape.import_psx` porta le barre di scala del progetto
(`MsScaleBar`: due `endpoint marker_id`, `reference d`, accuratezza `sd` o l'`accuracy_scalebars`
del chunk, senza spunta = barra di verifica); `integrations.webodm.import_task` porta le pose delle
camere (`read_cameras`: `cameras.json`, `odm_report/shots.geojson`) e i GCP come marker
(`read_gcps`), triangolati subito.

## Rapporti e tabelle

| Chiamata | Che cosa fa |
| --- | --- |
| `io.pdf_report.generate_pdf_report(doc_o_chunk, path, language=None, chunks=None, title=None, description="", index_palette="rdylgn", thermal_palette="iron", plates=None, left_out=None, progress=None)` | il rapporto di elaborazione in un PDF A4 |
| `io.report.generate_report(doc_o_chunk, path, language="en", plates=None, left_out=None)` | lo stesso rapporto in una pagina HTML (figure incluse) |
| `io.report_content.collect(doc_o_chunk, language=None, chunks=None, ...)` | il contenuto da cui sono disegnati: un `Report` di `Section` con `KeyValues`, `Table`, `Figure`, `Paragraph` |
| `io.tables.write_xlsx(path, {foglio: (intestazioni, righe)})` | tabelle in un file Excel, un foglio ciascuna |
| `io.tables.project_tables(chunk, language=None)`, `io.tables.export_tables(chunk, path, language=None)` | tutte le tabelle di un chunk, come `Sheet` o scritte in un file |
| `io.tables.read_xlsx(path)` | i valori di ogni foglio, riga per riga |

`generate_pdf_report` accetta un `Document` (i suoi chunk attivi, o i `chunks` dati come oggetti,
chiavi o nomi) o un `Chunk`. `language` e' `it` o `en`; senza, il rapporto parla la lingua
dell'interfaccia (*Vista > Lingua*, `PPG_LANG`), altrimenti quella del sistema. Il rapporto ha una
prima pagina (titolo, descrizione, progetto, data, versione, i chunk e l'indice con le pagine) e,
per ogni chunk, le parti che ha: dati del rilievo (con la posizione delle camere e dei marker
sull'ortofoto), calibrazione delle camere, riferimenti e loro errori (punti di controllo e di
verifica con l'RMSE in X, Y, Z, XY e totale, barre di scala, errore del GPS delle foto), i parametri
di elaborazione tenuti in `chunk.meta`, nuvola densa e classi dei punti, modello, DEM (tinte
ipsometriche sull'ombreggiatura, barra dei colori in metri), ortofoto, i prodotti multispettrali
(bande, modello e calibrazione radiometrica, registrazione, pareggiamento, riflettanza in falso
colore e statistiche di ogni banda, ogni indice con `index_palette`, la sua barra dei colori e le
statistiche, le zone con legenda e aree), i prodotti termici (decodifica, fotogrammi, parametri
della misura, scostamenti tra i fotogrammi, l'ortofoto termica con `thermal_palette`, barra dei
colori in gradi Celsius e statistiche, le anomalie) e i punti di misura. Una parte che non si
riesce a leggere diventa una nota; il rapporto continua. Le figure hanno al massimo 1600 pixel di
lato (JPEG, PNG per le zone), con barra di scala e freccia del nord; il testo e' in DejaVu Sans
(`report_content.font_files`: i font di matplotlib, altrimenti del sistema, altrimenti quelli di
base). Il vecchio `chunk.generate_report` resta in inglese se non si passa `language`.

Le tavole del progetto ([Stampare una vista in scala](gui/print-view.it.md)) seguono l'ultima pagina del PDF, ognuna sul
suo foglio; nella pagina HTML sono immagini di al massimo 2000 pixel per lato. `plates=None` le prende per un `Document` e
non per un `Chunk`, `True` e `False` decidono. Una tavola che manca o non si può leggere resta fuori, il rapporto lo dice, e
la lista data come `left_out` la riceve (`number`, `name`, `missing`). Dalla riga di comando ci sono, se non si scrive
`--no-plates`.

`project_tables` da' progetto, camere (posizioni stimate e di riferimento, omega/phi/kappa, errori,
punti di legame per foto, precisione), sensori e parametri, marker, barre di scala, parametri di
elaborazione, prodotti, classi dei punti, versioni, bande, indici e zone multispettrali, misura
termica e scostamenti dei fotogrammi, punti di misura, quote, unita' disegnate, pietre, proxy US e
sezioni del progetto, con le intestazioni in `language`. `write_xlsx` tiene i numeri come numeri
(anche quelli di numpy; NaN e None vuoti) con un formato numerico per colonna (`Sheet.decimals`,
altrimenti dai valori), scrive come testo un testo che comincia con `=`, rende validi e unici i
nomi dei fogli (`sheet_names`), blocca la riga delle intestazioni e ci mette il filtro.

`markers.gcp.export_reference(chunk, "x.xlsx")`, `chunk.export_cameras(path, fmt="xlsx")` e
`engine.probe.write_points(punti, "x.xlsx", crs)` scrivono un file Excel invece del CSV.

Dalla riga di comando:

```bash
ppg report scavo.ppg                                  # scavo_report.pdf, tutti i chunk attivi
ppg report scavo.ppg --pdf rapporto.pdf --html rapporto.html --lang it --chunk "Saggio 1" \
    --title "Saggio 1, campagna 2026" --description "Rilievo fotogrammetrico"
ppg report scavo.ppg --no-plates                      # senza le tavole del progetto
ppg tables scavo.ppg tabelle.xlsx --chunk "Saggio 1" --lang en
```

## L'assistente dalla riga di comando

```bash
ppg assistant models --kind local                      # tutti i server locali che rispondono, con i loro modelli
ppg assistant models --kind local --base-url http://127.0.0.1:8080/v1
ppg assistant ask scavo.ppg "Qual è la risoluzione del DEM?" --kind local --show-sent
ppg assistant eval scavo.ppg --kind local --base-url http://127.0.0.1:8080/v1 --out locale.json --record
ppg assistant eval scavo.ppg --kind reference          # le risposte di riferimento del set: ogni controllo è raggiungibile
```

`ask` fa una domanda su un progetto (`--kind local|claude|openai`, `--model`, `--base-url`, `--lang it|en`) e stampa
la risposta; `--show-sent` stampa anche quello che è stato inviato (con un modello locale non esce nulla: ogni voce è
segnata così) e `ppg assistant sent` stampa lo stesso per l'ultimo `ask` del processo. `models` elenca i modelli di
un server locale, di Claude o dell'account OpenAI. Un indirizzo locale è sempre e solo di questo computer.

`eval` pone il set di valutazione (`assistant/evaluation/cases.json` nel pacchetto, scritto per il progetto dimostrativo di
`ppg demo CARTELLA --process`): 8 domande, ognuna in una conversazione nuova, superate quando la risposta contiene
tutti i modelli del caso; 6 compiti di script, ogni script eseguito su una copia del progetto (mai sul progetto) e poi
controllato, con l'errore rimandato una volta per un secondo tentativo. `--only questions|scripts`, `--out` scrive i
risultati in JSON e `--record` conserva il punteggio (i compiti di script riusciti) come ultima valutazione del tipo,
mostrata nelle impostazioni dell'assistente ("limitato per gli script" sotto 2).

| Chiamata | Descrizione |
| --- | --- |
| `assistant.evaluate.run_eval(provider, project, cases=CASES, kinds="all", attempts=2, progress=None, language="it")` | il set posto a `provider`: `{"provider", "kind", "model", "language", "date", "elapsed", "questions": {"passed", "of", "results"}, "scripts": {"passed", "of", "first_try", "results"}, "score_scripts", "limited_for_scripts"}`; un risultato per caso è un `CaseResult(id, kind, passed, attempts, detail, elapsed, sent_chars)` come dizionario |
| `assistant.evaluate.write_results(result, out)` | il risultato in JSON |
| `assistant.evaluate.record_score(settings, kind, result)` | `score_scripts` in `assistant/score_<kind>` (solo `local`, `claude`, `openai`) |
| `assistant.evaluate.CasesProvider(cases, language="it")` | un fornitore che risponde con le risposte di riferimento del set (nessun modello) |
| `assistant.evaluate.load_cases(path)` / `table(result)` | il set; il risultato come righe di testo |

## Moduli

| Modulo | Funzioni principali |
| --- | --- |
| `markers.targets` | `generate_sheet` (PNG, PDF o SVG vettoriali; `single=True` un target per pagina), `generate_turntable_mat`, `turntable_layout`, `generate_scale_bar`, `scale_bar_codes`, `detect`, `target_type_names`, `parse_codes` |
| `markers.circular` | cerchi codificati con la numerazione di Metashape: `detect(image, target_type)`, `code_of`, `number_of`, `count`, `black_sectors`, `target_image` |
| `markers.flights` | `flight_groups`, `joint_fit`, `flight_errors`, `off_flights`, `current`, `summary_lines`, `GAP_S`, `OPTION`, `RECORD` |
| `markers.gcp` | `import_reference`, `export_reference`, `triangulate_markers`, `update_transform`, `similarity_with_bars`, `marker_errors`, `scalebar_errors`, `import_scalebars`, `resolve_marker`, `cameras_span_their_accuracy`, `orientation_set_aside` |
| `engine.chunks` | `align_chunks`, `cloud_distances`, `DistanceSurface`, `preview_points`, `shown_in`, `merge_chunks`, `duplicate_chunk`, `cameras_in_area`, `common_markers`, `common_cameras`, `pose_similarity`, `icp`, `global_guesses`, `ransac_rigid`, `registration_quality` |
| `archaeo.sections` | `section`, `sections_along`, `plan_slice`, `slice_heights`, `export_plan_slices`, `Section.to_dxf/to_svg`, `drawing_scale`, `grid_step` |
| `archaeo.pottery` | `estimate_axis` (assi candidati dalle rette normali, robusto ad anse e facce di frattura, affinato con i centri delle sezioni su vasi interi e frammenti grandi, tenuto quello con il profilo più sottile; `sections=False` per le sole normali), `profile_at`, `best_profile`, `Profile.measurements`, `rim` (cerchio dell'orlo: diametro, arco conservato `rim_preserved_pct` e `rim_arc_deg` - i settori attorno al centro il cui punto più alto sta sul piano del labbro -, affidabilità), `rim_diameter_around` (diametro dell'orlo come mediana delle sezioni tutto intorno all'asse, usato quando l'orlo non segue un cerchio: una sola sezione può sbagliare di mezzo centimetro su una mesh fatta da foto), `measure` (profilo e misure di un vaso o di un frammento, asse spostato al centro dell'orlo), `percent_class`, `signature`, `signature_distance`, `draw` (SVG, DXF, PNG) |
| `archaeo.terrain` | `contours` (semplificate, levigatura facoltativa), `suggest_interval`, `dem_range`, `export_contours`, `volume`, `hillshade`, `slope_degrees` |
| `engine.tin` | `build_tin`, `chunk_tin`, `tin_to_dem`, `contours`, `tin_contours`, `volume`, `tin_volume`, `export`, `read_landxml`, `report`, `triangulate`, `rasterize`, `contour_segments`, `prism_volume`, `Tin` |
| `archaeo.breaklines` | `records`, `new_record`, `for_tin`, `as_arrays`, `write_lines`, `KINDS` |
| `archaeo.coreg` | `coregister` (ricerca iniziale sulle pendenze per spostamenti di metri, poi spostamento di Nuth e Kääb con scarto verticale e inclinazione sul terreno stabile), `Coregistration`, `coregister_chunk`, `reference_dem`, `summary`, `bilinear`, `xdem_available` |
| `archaeo.stratigraphy` | `UnitPolygon`, `mask_to_polygons`, `export_units` |
| `bim.ifc` | `export_ifc`, `export_chunk_ifc`, `export_proxies_ifc`, `split_mesh_by_units`, `global_id` (GlobalId IFC dal `node_uuid` di una scheda US), `read_ifc_elements` |
| `archaeo.stratigraphy` (rapporti) | `RELATION_EDGES` (i rapporti delle schede di PyArchInit in italiano, inglese e tedesco come archi dell'Extended Matrix), `stratigraphic_edges` (ogni rapporto dichiarato una volta sola, dall'inizio del suo arco; `>` / `<` sono `is_after`, i legami ai paradati `>>` / `<<` di `PARADATA_LINKS` restano fuori) |
| `ai.classify` | `classify_chunk`, `classify_by_units`, `unit_class_name`, `units_table_csv`, `assign_class_by_polygons`, `class_statistics`, `set_class`, `clear_manual`, `class_names` |
| `ai.learn` | `point_features`, `train`, `predict`, `ClassifierModel`, `train_on_chunk`, `classify_chunk_with_model` (vedi sotto) |
| `ai.sam` | `Sam2Segmenter`, `segment_orthomosaic`, `auto_units`, `classify_from_masks`, `segment_photo_and_classify` |
| `pyarchinit` | `PyArchInit`, `register_media`, `connect` |

## Convenzioni delle coordinate

* Sistema interno = sistema della soluzione SfM; `chunk.transform` (similarità) lo porta nel CRS
  del chunk. Nuvola densa e mesh sono conservate nel sistema interno; raster ed esportazioni sono
  nel CRS.
* Le coordinate immagine seguono COLMAP: il centro del primo pixel è (0.5, 0.5).
* Camere: assi OpenCV (+X a destra, +Y in basso, +Z in avanti); `camera.transform` è
  `world_from_cam` nel sistema interno.

## Dati demo e interfaccia

| Chiamata | Descrizione |
| --- | --- |
| `ppg.demo.create_demo(folder, process=False)` | foto di una trincea sintetica + GCP, progetto, mesh di ceramica, database PyArchInit (`DemoData`) |
| `pyarchinit_photogrammetry.gui.main(argv)` | avvia l'interfaccia desktop (`ppg-gui`) |
| `ppg.core.progress.Progress` | callback di avanzamento con intervalli `sub()`; `cancel()` ferma ogni sotto-passo |
| `window.model_view.pivot()` | il centro di rotazione della vista 3D (coordinate mondo del chunk), o None |
| `window.model_view.set_pivot(point, recentre=False)` | un nuovo centro di rotazione; la vista si sposta solo con `recentre` ([Vista 3D e trackball](gui/view3d.md)) |
| `window.model_view.set_trackball_mode(mode)` | quando si disegna la trackball: `"auto"`, `"always"`, `"never"` |
| `window.model_view.set_ortho(on)` · `ortho()` | la proiezione ortografica (parallela) della vista 3D attiva o no, e se lo è ([Proiezione ortografica](gui/view3d.md#proiezione-ortografica)) |


## Aggiunte nella 0.3

* `chunk.crop_point_cloud(zmin=, zmax=, radius=, center=(x, y), bounds=(xmin, ymin, xmax, ymax))`
  tiene i punti densi dentro i limiti (coordinate mondo) e scarta i prodotti del modello.
* `PyArchInit.connect(url=None, config_path=None, media_root=None)`, `pa.ensure_site(sito, ...)`,
  `pa.site_exists(sito)`, `pa.label`.
* `pyarchinit.demo_db.create_demo_database(home, size="small"|"large", overwrite=False, demo_content=True)`
  con lo schema di PyArchInit 5 (`pyarchinit5_schema.sql`).
* `demo.create_demo(..., with_pottery=True)` e `demo.process_pottery_demo(doc, profile_svg)`;
  `testing.synthetic.make_turntable_scene()`, `render_mesh()`, `write_pottery_dataset()`.
* `engine.isolate.run_isolated(fn, *args, timeout=, cancel_check=)` esegue una funzione a livello
  di modulo in un interprete nuovo (usata dalla ricostruzione Poisson). Con `progress=callback`
  inoltra ciò che `fn` passa a `engine.isolate.report(fraction, message)` (usata dalla fusione delle
  mappe di profondità).


## Classificazione addestrabile dei punti

Etichetta a mano alcuni punti, addestra su di loro un classificatore, classifica il resto della nuvola
e, con il modello salvato, le nuvole di altri progetti (come 3DMASC/CANUPO di CloudCompare).
Serve scikit-learn (`pip install "pyarchinit-photogrammetry[learn]"`, compreso in `[gui]` e `[all]`).

```python
from pyarchinit_photogrammetry.ai import classify, learn

classify.set_class(chunk, lasso_mask, 64, label="Muro")   # classe + contrassegno "etichettato a mano"
model = learn.train_on_chunk(chunk)                        # impara dai punti etichettati a mano
print(model.summary())                                     # accuratezza out-of-bag, precision/recall per classe
pc, confidence = learn.classify_chunk_with_model(chunk, model, min_confidence=0.6)
model.save("scavo.ppgclf")
other = learn.ClassifierModel.load("scavo.ppgclf")          # applicalo a un altro progetto
```

| Chiamata | Descrizione |
| --- | --- |
| `classify.set_class(chunk, mask, code, manual=True, label=None)` | dà ai punti densi selezionati (maschera booleana o indici) una classe e li contrassegna come etichettati a mano; `manual=False` toglie il contrassegno; restituisce il conteggio |
| `classify.label_points(pc, mask, code, manual=True)` | lo stesso su un `PointCloud` in memoria: etichetta più selezioni, poi conserva la nuvola una volta sola (`chunk.point_cloud = pc`) |
| `classify.clear_manual(chunk, mask=None)` | dimentica il contrassegno "etichettato a mano" (classi invariate) |
| `learn.point_features(xyz, rgb=None, normals=None, scales=None, ground=None, progress=None)` | matrice delle feature `(N, F)` float32 e nomi delle feature; coordinate mondo, z verso l'alto |
| `learn.suggest_scales(xyz)` | voxel del nucleo e raggi predefiniti: 5, 14 e 40 volte il passo dei punti |
| `learn.estimate_spacing(xyz)` | il passo dei punti di una nuvola |
| `learn.train(xyz, codes, rgb=None, ..., method="random_forest", n_estimators=None, max_per_class=20000, random_state=0)` | `ClassifierModel`; `codes` 1-255, 0 o negativo = non etichettato; `method="gradient_boosting"` per file più piccoli |
| `learn.predict(model, xyz, rgb=None, ..., min_confidence=0.0)` | `(codes uint8, confidence float32)`; i punti sotto `min_confidence` diventano 1 (non classificato) |
| `learn.train_on_chunk(chunk, labels="manual")` | addestra sui punti etichettati a mano (`labels="all"`: ogni punto con una classe sopra 1) |
| `learn.classify_chunk_with_model(chunk, model, overwrite_manual=False, min_confidence=0.0)` | classifica e conserva la nuvola densa; restituisce `(point_cloud, confidence)` |
| `model.save(path)` | scrive il file del modello |
| `ClassifierModel.load(path)` | legge un file di modello |
| `learn.read_model_info(path)` | legge solo i metadati |
| `model.summary()` | una descrizione leggibile: accuratezza out-of-bag, precision/recall per classe |
| `model.classes` | i codici delle classi del modello |
| `model.class_names` | i loro nomi |
| `model.feature_names` | i nomi delle feature |
| `model.scales` | i raggi dei vicinati (metri) |
| `model.oob_score` | l'accuratezza out-of-bag (random forest) |
| `model.training_accuracy` | l'accuratezza sui campioni di addestramento |
| `model.confusion_matrix` | la matrice di confusione (righe classe vera, colonne classe predetta) |
| `model.stats` | le statistiche dell'addestramento |

* **Feature** (per raggio): linearità, planarità, sfericità, omnivarianza, entropia degli
  autovalori, variazione di curvatura, verticalità della normale e dell'asse principale, densità,
  altezza sopra il vicino più basso e sotto il più alto, dispersione verticale, rugosità; poi
  altezza dal suolo (filtro morfologico progressivo, oppure `ground=` un GeoTIFF DTM / quote del
  terreno), colore (RGB normalizzato, HSV, excess green) e contrasto di colore con i vicini.
  Si calcolano su una nuvola *nucleo* (un punto per voxel; voxel = passo dei punti, più grossolano
  sopra `max_core_points`, predefinito 1 M) e ogni punto prende i valori del suo voxel; ogni raggio
  usa il proprio livello di voxel e al massimo 64 vicini. Circa 15 s per milione di punti del
  nucleo su 4 thread (`n_jobs`).
* **Etichette a mano**: `PointCloud.manual` (booleano per punto, `None` quando non è stato
  etichettato nulla) è conservato come proprietà PLY `manual`; i file che non ce l'hanno si
  caricano come prima. Il `classify_chunk` a regole e `classify_chunk_with_model` conservano la
  classe di questi punti a meno di `overwrite_manual=True` (allora il contrassegno resta dove la
  nuova classe concorda).
* **Addestramento**: un campione per voxel del nucleo (la classe della maggior parte dei suoi
  punti etichettati), al massimo `max_per_class` per classe, classi pesate in modo inverso alla loro
  dimensione; la random forest (100 alberi, ciascuno su al massimo 10.000 campioni) è validata
  out of bag, il gradient boosting sul 20 % tenuto da parte. Deterministico per un dato
  `random_state`.
* **File del modello** (`.ppgclf`): uno ZIP con `model.json` (versione del formato, classi e nomi,
  nomi delle feature, raggi e impostazioni, voxel del nucleo, statistiche, versioni del pacchetto,
  di scikit-learn e di NumPy, chunk di addestramento e CRS) ed `estimator.pkl` (lo stimatore di
  scikit-learn). Lo stimatore viene deserializzato con una lista di tipi ammessi di scikit-learn e
  NumPy, così un file che prova a eseguire altro codice viene rifiutato. I raggi sono in metri:
  applica un modello a nuvole con un passo dei punti simile e un CRS metrico (un chunk locale senza
  scala ha unità arbitrarie).
* **CLI**: `ppg classify-train scavo.ppg modello.ppgclf [--labels manual|all] [--method
  random_forest|gradient_boosting] [--scales 0.05,0.15,0.4] [--trees 100]` e
  `ppg classify-apply scavo.ppg modello.ppgclf [--min-confidence 0.6] [--overwrite-manual]`.
