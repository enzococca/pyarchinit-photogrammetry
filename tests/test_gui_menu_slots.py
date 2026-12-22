"""What each command of *Flusso di lavoro*, of *Strumenti* and *Esporta IFC (BIM)* runs.

``COMMANDS`` is data on purpose, as the trees of ``test_gui_menu_tree.py``: a command moved with the wrong slot, that
lost its attribute (other code enables it by that name) or its place among the processing ones (off while something
runs) fails here with its line. Compared with the window before the menus were grouped, every command had the same
method, attribute and flag; only *Traccia sezione* is new (it was the title of a submenu), and *Proponi US* has got an
attribute.

A line is ``submenu > command | what it runs | processing``. What it runs: the method of the window (of a lambda the
methods it calls, with the attributes of the window, the texts and the flags it names), then the attribute that holds
the action; for an action the window makes by itself (the tools, the ticks) only the attribute."""
from __future__ import annotations

import os
import types

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

COMMANDS = """
Esporta > Esporta IFC (BIM)... | export_ifc | processing
Foto e chunk > Aggiungi foto... | add_photos | processing
Foto e chunk > Aggiungi cartella... | add_photos(True) | processing
Foto e chunk > Aggiungi video... | add_video | processing
Foto e chunk > Aggiungi foto 360°... | add_panoramas | processing
Foto e chunk > Aggiungi chunk | add_chunk | processing
Foto e chunk > Ricollega foto (altra cartella)... | relink_photos
Foto e chunk > Cambia percorso delle foto selezionate... | change_photo_paths
Marker e riferimenti > Rileva marker codificati... | detect_markers | processing
Marker e riferimenti > Affina le bandierine blu dei marker | refine_markers | processing
Marker e riferimenti > Cerca picchetti... | find_stakes | processing
Marker e riferimenti > Importa riferimenti... | import_reference
Marker e riferimenti > Aggiorna georeferenziazione | update_transform | processing
Marker e riferimenti > Orienta il sistema locale... | orient_local | processing
Marker e riferimenti > Nuova barra di scala (distanza tra due marker)... | new_scalebar
Marker e riferimenti > Importa barre di scala (CSV)... | import_scalebars
Marker e riferimenti > Stampa fogli di target... | print_targets
Marker e riferimenti > Tappetino per turntable... | print_turntable
Marker e riferimenti > Barra di scala stampabile... | print_scalebar
Flusso di lavoro > Allinea foto... | align_photos | processing
Flusso di lavoro > Ottimizza camere | optimize_cameras | processing
Controllo dell'allineamento > Controllo prima di lasciare il sito | field_check | processing
Controllo dell'allineamento > Stima la precisione | estimate_precision | processing
Controllo dell'allineamento > Misura quota stabile... | measure_stable_height | processing
Controllo dell'allineamento > Grafo delle corrispondenze... | match_graph
Controllo dell'allineamento > Corrispondenze tra due foto... | pair_matches
Controllo dell'allineamento > Residui dei punti di legame nella foto | self.a_residuals
Controllo dell'allineamento > Calibrazione della camera... | camera_calibration
Regione di ricostruzione > Attorno ai punti di legame | region_reset | processing
Regione di ricostruzione > Ruotata come la vista 3D | region_rotate_to_view | processing
Regione di ricostruzione > Sul poligono selezionato (pianta) | region_from_selection | processing
Regione di ricostruzione > Modifica i valori... | region_edit | processing
Regione di ricostruzione > Togli la regione | region_clear | processing
Regione di ricostruzione > Regione sui marker... | region_from_markers | processing
Flusso di lavoro > Costruisci nuvola densa... | build_dense | processing
Flusso di lavoro > Costruisci modello... | build_model | processing
Flusso di lavoro > Costruisci texture... | build_texture | processing
Flusso di lavoro > Costruisci DEM... | build_dem | processing
Flusso di lavoro > Costruisci ortofoto... | build_ortho | processing
Prospetti e sviluppi > Prospetto o sviluppo cilindrico... | build_elevation | processing
Prospetti e sviluppi > Muro tracciato in pianta... | show_wall_path_pane(True) | processing
Pulizia e ritaglio > Calcola la confidenza (nuvola densa, modello)... | compute_confidence | processing
Pulizia e ritaglio > Mostra la confidenza nella vista 3D | show_confidence
Pulizia e ritaglio > Pulisci la nuvola densa... | clean_cloud | processing
Pulizia e ritaglio > Pulisci il modello... | clean_model | processing
Pulizia e ritaglio > Pulisci i punti di legame (selezione graduale)... | clean_tie_points | processing
Pulizia e ritaglio > Seleziona con il lazo nella vista 3D (elimina, tieni) | lasso_edit
Pulizia e ritaglio > Ritaglia con un poligono o un riquadro... | start_crop
Pulizia e ritaglio > Taglia il modello con un piano (parti, fette)... | cut_model | processing
Pulizia e ritaglio > Ritaglia nuvola densa... | crop_cloud | processing
Unire più chunk > Punti in comune... | common_points | processing
Unire più chunk > Allinea chunk... | align_chunks | processing
Unire più chunk > Aggancia chunk con legami... | tie_chunks | processing
Unire più chunk > Unisci chunk... | merge_chunks | processing
Unire più chunk > Unisci i modelli in uno... | merge_models | processing
Flusso di lavoro > Elabora tutto... | process_all | processing
Flusso di lavoro > Elaborazione batch... | batch_process | processing
Flusso di lavoro > Ricostruisci i prodotti da rifare | rebuild_stale = self.a_rebuild_stale
Flusso di lavoro > Ricostruendo, conserva DEM e ortofoto attivi come versioni | self.a_rebuild_keep
Maschere delle foto > Nessun disegno (marker) | self.mask_actions[None]
Maschere delle foto > Disegna la maschera sulla foto (clic sui vertici, doppio clic chiude) | self.mask_actions[mask]
Maschere delle foto > Togli la maschera (poligono; anche Maiusc + doppio clic) | self.mask_actions[unmask]
Maschere delle foto > Mostra le maschere | self.a_show_masks
Maschere delle foto > Importa maschere (immagini)... | masks_import | processing
Maschere delle foto > Maschere dal canale alfa delle foto | masks_import(True) | processing
Maschere delle foto > Maschere dallo sfondo (foto senza l'oggetto)... | masks_from_background | processing
Maschere delle foto > Maschere da un colore (fondale)... | masks_from_colour | processing
Maschere delle foto > Maschere dal modello (resta solo l'oggetto) | masks_from_model | processing
Maschere delle foto > Maschere con SAM 2.1 (l'oggetto al centro della foto) | masks_with_sam | processing
Maschere delle foto > Esporta maschere... | masks_export
Maschere delle foto > Rimuovi le maschere delle foto selezionate | masks_remove(True)
Maschere delle foto > Rimuovi tutte le maschere | masks_remove(False)
Foto e maschere > Calibra i colori delle foto... | calibrate_colours | processing
Disegno > Sposta / interroga | self.draw_actions[pan]
Disegno > Seleziona | self.draw_actions[select]
Disegno > Disegna unità stratigrafica | self.draw_actions[polygon]
Disegno > Modifica i vertici delle unità | self.draw_actions[vertices]
Disegno > Rimodella un'unità con una linea (come in QGIS) | self.draw_actions[reshape]
Disegno > Traccia sezione | self.draw_actions[line]
Disegno > Misura distanza | self.draw_actions[measure]
Disegno > Misura area e superficie 3D | self.draw_actions[area]
Disegno > Quota puntuale (pyarchinit_quote) | self.draw_actions[quota]
Disegno > Linea di rottura (per il TIN e la modifica del DEM) | self.draw_actions[breakline]
Disegno > Disegno libero: linee, poligoni e punti in layer propri, anche in 3D | self.draw_actions[free]
Disegno > Punto di misura: quota, temperatura, bande e indici nel punto | self.draw_actions[probe]
Disegno > Marker: clic su un punto, proiettato sulle foto che lo vedono | self.draw_actions[marker]
Disegno > Ritaglio: riquadro o poligono (esporta o ritaglia i prodotti) | self.draw_actions[crop]
Disegno > Patch dell'ortofoto: assegna le immagini a un'area | self.draw_actions[patch]
Disegno > Modifica DEM: area da riempire dal terreno attorno | self.draw_actions[dem_edit]
Segment Anything (SAM) > Tocco: clic sull'oggetto | _set_sam_tool+set_draw_mode('tap', 'sam')
Segment Anything (SAM) > Riquadro: un oggetto nel riquadro | _set_sam_tool+set_draw_mode('box', 'sam')
Segment Anything (SAM) > Area: tutte le unità nel riquadro | _set_sam_tool+set_draw_mode('area', 'sam')
Segment Anything (SAM) > Pietre: ogni pietra nel riquadro (disegno pietra per pietra) | _set_sam_tool+set_draw_mode('stones', 'sam')
Segment Anything (SAM) > Tutta l'ortofoto (scansione a tasselli)... | sam_whole_orthomosaic | processing
Segment Anything (SAM) > Prompt sulle foto (attiva/disattiva) | toggle_photo_sam
Segment Anything (SAM) > Esporta il disegno delle pietre... | export_stones_drawing
Modello > Molto veloce (tiny) | self.sam_model_actions[tiny]
Modello > Veloce (small) | self.sam_model_actions[small]
Modello > Accurato (base+) | self.sam_model_actions[base_plus]
Modello > Molto accurato (large) | self.sam_model_actions[large]
Segment Anything (SAM) > Installa / aggiorna SAM 2.1... | install_sam | processing
Segment Anything (SAM) > Rimuovi SAM 2.1 | remove_sam
Tipo di linea di rottura > Linea di rottura | self.breakline_kind_actions[breakline]
Tipo di linea di rottura > Linea morbida | self.breakline_kind_actions[soft]
Tipo di linea di rottura > Contorno | self.breakline_kind_actions[boundary]
Disegno libero > Linea | self.free_kind_actions[line]
Disegno libero > Poligono | self.free_kind_actions[polygon]
Disegno libero > Punto | self.free_kind_actions[point]
Disegno libero > Nuovo layer... | _new_free_layer
Disegno libero > Proprietà... | free_properties = self.a_free_props
Disegno > Selezione a mano libera (lazo) | self.a_select_freehand
Disegno > Mano libera | self.a_freehand
Snap > Vertici | self.a_snap_vertex
Snap > Segmenti | self.a_snap_segment
Snap > Tolleranza 6 px | self.snap_tol_actions[6]
Snap > Tolleranza 12 px | self.snap_tol_actions[12]
Snap > Tolleranza 20 px | self.snap_tol_actions[20]
Disegno > Elimina selezionati | delete_selected = self.a_sel_delete
Disegno > Unisci selezionati | merge_selected = self.a_sel_merge
Disegno > Identifica e raggruppa unità... | identify_units = self.a_identify_units
Disegno > Cancella disegni | clear_drawings = self.a_clear_drawings
Disegno > Ritaglia o esporta con il poligono selezionato... | crop_with_selection
Disegno > Classifica un disegno... | open_orient_lines | processing
Disegno > Esporta le linee di rottura... | export_breaklines
Patch dell'ortofoto (assegna immagini) > Disegna un'area e scegli le sue foto | start_patch
Patch dell'ortofoto (assegna immagini) > Assegna immagini al poligono selezionato... | patch_with_selection
Patch dell'ortofoto (assegna immagini) > Aggiorna con le patch | update_ortho_patches = self.a_patch_update | processing
Patch dell'ortofoto (assegna immagini) > Rimuovi tutte le patch... | clear_ortho_patches | processing
Ortofoto > Calibra il colore con la tabella colori... | calibrate_colour_chart | processing
Ortofoto > Maschera dal colore... | open_colour_mask | processing
Ortofoto > Mappa delle normali... | build_normal_map | processing
Ortofoto > Ortofoto e DEM uniti... | open_mosaic | processing
DEM e terreno > Curve di livello... | contours = self.a_contours | processing
DEM e terreno > Volume scavo / riporto... | compute_volume = self.a_volume | processing
TIN e linee di rottura > TIN... | build_tin = self.a_tin | processing
TIN e linee di rottura > Curve di livello dal TIN... | tin_contours | processing
TIN e linee di rottura > Volume dal TIN... | tin_volume | processing
TIN e linee di rottura > DEM dal TIN | tin_to_dem | processing
TIN e linee di rottura > Esporta TIN... | export_tin
TIN e linee di rottura > Disegna linee di rottura | set_draw_mode('breakline')
DEM e terreno > Pendenza del DEM | terrain_raster('slope') | processing
DEM e terreno > Esposizione del DEM | terrain_raster('aspect') | processing
DEM e terreno > Visualizzazioni del rilievo... | relief_visualisation | processing
DEM e terreno > Calcolatore raster... | raster_calculator | processing
DEM e terreno > Interpola i vuoti del DEM... | fill_dem_voids | processing
DEM e terreno > Coregistra DEM... | coregister_dem | processing
Classificazione della nuvola > Classificazione automatica (regole) | classify | processing
Classificazione della nuvola > Mostra la nuvola per classi | show_classes
Classificazione della nuvola > Correggi a mano con il lazo (vista 3D) | classify_with_lasso
Classificazione della nuvola > Classi dalle US (poligoni)... | units_to_classes | processing
Classificazione della nuvola > Addestra il classificatore sui punti corretti... | train_classifier | processing
Classificazione della nuvola > Classifica con il classificatore addestrato... | apply_classifier | processing
Classificazione della nuvola > Carica un classificatore (.ppgclf)... | load_classifier
Classificazione della nuvola > Salva il classificatore... | save_classifier
Classificazione della nuvola > Dimentica le correzioni a mano | clear_manual_labels
Nuvola e modello > Colori dalle foto (scansioni)... | colour_scan | processing
Nuvola e modello > Pianta a quota (slice orizzontale)... | plan_slice = self.a_slice | processing
Nuvola e modello > Piante a quota in serie (DXF)... | plan_slices | processing
Nuvola e modello > Opzioni delle sezioni... | section_options
Archeologia > Proponi US e rapporti (Extended Matrix)... | propose_units = self.a_propose_units | processing
Archeologia > Fasi dello scavo (volumi e rapporti)... | excavation_phases | processing
Archeologia > Proxy 3D delle US... | create_proxies | processing
Archeologia > Profilo ceramico da mesh... | pottery_profile | processing
Acqua > Livello dell'acqua e rifrazione... | open_water | processing
Acqua > Acqua: livelli e bacini... | show_water_pane | processing
GNSS > File MRK di DJI... | gnss_apply_mrk
GNSS > File di posizioni... | gnss_apply_positions
GNSS > Log dell'autopilota... | gnss_autopilot_log
GNSS > Correzioni PPK... | gnss_ppk | processing
GNSS > Pannello GNSS | _show_pane(self.left_tabs, self.gnss_pane)
Multispettrale > Aggiungi riprese multispettrali... | ms_add
Multispettrale > Pannello di calibrazione... | ms_panel
Multispettrale > Ortofoto di riflettanza... | ms_reflectance | processing
Multispettrale > Indice e zonizzazione... | ms_index | processing
Multispettrale > Punto di misura | set_draw_mode('probe')
Multispettrale > Esporta i punti di misura... | export_probe_points
Termico > Aggiungi riprese termiche... | ms_add(True)
Termico > Scarica il DJI Thermal SDK... | ms_thermal_sdk
Termico > Parametri di misura della termica... | ms_thermal_params
Termico > Ortofoto termica... | ms_build_thermal | processing
Termico > Mostra l'ortofoto termica | ms_show('thermal')
Termico > Anomalie termiche | ms_thermal_anomalies(self.thermal_pane) | processing
Esporta le temperature > GeoTIFF in gradi Celsius (32 bit)... | ms_thermal_export(False, 'tif')
Esporta le temperature > GeoTIFF in centikelvin (16 bit)... | ms_thermal_export(False, 'tif16')
Esporta le temperature > CSV (x, y, temperatura)... | ms_thermal_export(False, 'csv')
Esporta le temperature > JPEG radiometrico FLIR (un file; tasselli oltre 8,4 milioni di pixel)... | ms_thermal_export(False, 'flir')
Termico > Punto di misura | set_draw_mode('probe')
Termico > Esporta i punti di misura... | export_probe_points
Termico > Pannello Termico | _show_pane(self.left_tabs, self.thermal_pane)
Immagini satellitari > Ortorettifica una scena... | sat_ortho | processing
Immagini satellitari > DSM da due o più scene... | sat_dsm | processing
Immagini satellitari > Informazioni sulla scena... | sat_info
Assistente > Apri l'assistente | _show_pane(self.bottom_tabs, self.assistant)
Assistente > Impostazioni dell'assistente... | assistant_settings
Automazione > Esegui script Python... | run_script
Automazione > Nodi di rete... | show_nodes
Automazione > Apri un terminale | open_terminal
Strumenti > Plugin... | show_plugins
"""


def _called(window, slot) -> str:
    if isinstance(slot, types.MethodType):
        return slot.__name__
    code = slot.__code__
    methods = [n for n in code.co_names if hasattr(type(window), n)]
    values = [f"self.{n}" for n in code.co_names if n in vars(window)]  # the pane of _show_pane
    values += [repr(x) for x in (*(slot.__defaults__ or ()), *code.co_consts) if isinstance(x, (str, int))]
    return "+".join(methods) + (f"({', '.join(values)})" if values else "")


def _attribute(window, action) -> str:
    for name, value in vars(window).items():
        if value is action:
            return f"self.{name}"
        if isinstance(value, dict):
            for key, item in value.items():
                if item is action:
                    return f"self.{name}[{key}]"
    return ""


def test_each_command_runs_what_it_ran(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from pyarchinit_photogrammetry.core.document import Document
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    QApplication.instance() or QApplication([])
    slots, act = {}, MainWindow._act

    def recorded(self, menu, text, slot, *args, **kwargs):
        action = act(self, menu, text, slot, *args, **kwargs)
        slots[action] = slot
        return action

    monkeypatch.setattr(MainWindow, "_act", recorded)
    w = MainWindow(Document(), autoconnect=False, check_updates=False)

    def lines(menu):
        title = menu.title().replace("&", "")
        for a in menu.actions():
            if a.isSeparator():
                continue
            if a.menu() is not None:
                yield from lines(a.menu())
                continue
            what = _attribute(w, a)
            if a in slots:
                what = _called(w, slots[a]) + (f" = {what}" if what and "[" not in what else "")
            yield (f"{title} > {a.text().replace('&', '')} | {what}"
                   + (" | processing" if a in w._processing_actions else ""))

    try:
        menus = {a.text().replace("&", ""): a.menu() for a in w.menuBar().actions()}
        found = [x for x in lines(w.export_menu) if "Esporta IFC (BIM)" in x]
        found += [*lines(menus["Flusso di lavoro"]), *lines(menus["Strumenti"])]
    finally:
        w.setWindowModified(False)
        w.close()
    assert found == COMMANDS.strip("\n").splitlines()
