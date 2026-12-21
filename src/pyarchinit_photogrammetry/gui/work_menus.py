"""The menus *Flusso di lavoro* and *Strumenti*: the work by phase, in the order it is done, and the tools by subject.

Each submenu has a method of its own; a command is in one place only (the same entry in two submenus is there for a kind
of captures: *Punto di misura* of the multispectral and of the thermal ones). The tree as a whole is in
``tests/test_gui_menu_tree.py``. A mixin of :class:`.main_window.MainWindow`, which has the slots."""
from __future__ import annotations

from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu

from .i18n import tr
from .icons import icon

SAM_TOOLS = {"tap": "Tocco: clic sull'oggetto", "box": "Riquadro: un oggetto nel riquadro",
             "area": "Area: tutte le unità nel riquadro",
             "stones": "Pietre: ogni pietra nel riquadro (disegno pietra per pietra)"}
SAM_MODELS = [("tiny", "Molto veloce (tiny)"), ("small", "Veloce (small)"), ("base_plus", "Accurato (base+)"),
              ("large", "Molto accurato (large)")]


class WorkMenus:
    """The two menus (see the module)."""

    # ---------------------------------------------------------------- Flusso di lavoro
    def _build_workflow_menu(self, menu_bar) -> None:
        """The phases of the work, from the photos to the products."""
        m = menu_bar.addMenu(tr("Flusso di &lavoro"))
        self._workflow_photos(m)
        self._workflow_markers(m)
        m.addSeparator()
        self._act(m, tr("Allinea foto..."), self.align_photos, processing=True, icon_name="align")
        self._act(m, tr("Ottimizza camere"), self.optimize_cameras, processing=True, icon_name="optimize")
        self._workflow_checks(m)
        m.addSeparator()
        self._workflow_region(m)
        self._act(m, tr("Costruisci nuvola densa..."), self.build_dense, processing=True, icon_name="dense")
        self._act(m, tr("Costruisci modello..."), self.build_model, processing=True, icon_name="model")
        self._act(m, tr("Costruisci texture..."), self.build_texture, processing=True, icon_name="texture")
        self._act(m, tr("Costruisci DEM..."), self.build_dem, processing=True, icon_name="dem")
        self._act(m, tr("Costruisci ortofoto..."), self.build_ortho, processing=True, icon_name="ortho")
        self._workflow_elevations(m)
        self._workflow_cleaning(m)
        m.addSeparator()
        self._workflow_chunks(m)
        m.addSeparator()
        self._act(m, tr("Elabora tutto..."), self.process_all, "Ctrl+R", processing=True, icon_name="process_all")
        self._act(m, tr("Elaborazione batch..."), self.batch_process, processing=True, icon_name="batch",
                  tip=tr("Passi in sequenza su più chunk, con salvataggio dopo ogni passo e ripresa se si interrompe"))
        self.a_rebuild_stale = self._act(
            m, tr("Ricostruisci i prodotti da rifare"), lambda: self.rebuild_stale(), icon_name="run",
            tip=tr("DEM, ortofoto, prospetti, rilievi e TIN fatti prima dell'ultimo cambio del sistema del chunk, "
                   "rifatti in ordine con i parametri con cui erano stati costruiti"))
        self.a_rebuild_stale.setEnabled(False)
        self.a_rebuild_keep = QAction(tr("Ricostruendo, conserva DEM e ortofoto attivi come versioni"), self,
                                      checkable=True)
        self.a_rebuild_keep.setToolTip(tr("Come «Conservala per confrontarla» nei dialoghi di costruzione: il DEM e "
                                          "l'ortofoto rifatti da Ricostruisci i prodotti da rifare lasciano quelli "
                                          "di prima fra le versioni"))
        # off by default: kept in the system of before they cannot be compared with the rebuilt ones, and they cost
        # disk (GBs on a large survey); Modifica > Annulla already takes a rebuild back
        self.a_rebuild_keep.setChecked(self.settings.value("rebuild_keep_versions", "false") in ("true", True, 1, "1"))
        self.a_rebuild_keep.toggled.connect(
            lambda on: self.settings.setValue("rebuild_keep_versions", "true" if on else "false"))
        m.addAction(self.a_rebuild_keep)

    def _workflow_photos(self, parent) -> None:
        """The photos and the chunks that hold them."""
        m = parent.addMenu(icon("photos"), tr("Foto e chunk"))
        self._act(m, tr("Aggiungi foto..."), self.add_photos, processing=True, icon_name="photos")
        self._act(m, tr("Aggiungi cartella..."), lambda: self.add_photos(folder=True), processing=True,
                  icon_name="folder_photos")
        self._act(m, tr("Aggiungi video..."), self.add_video, processing=True, icon_name="video",
                  tip=tr("Fotogrammi scelti dal video (nitidi, con la sovrapposizione giusta), con il GPS dei droni "
                         "DJI"))
        self._act(m, tr("Aggiungi foto 360°..."), self.add_panoramas, processing=True, icon_name="panorama",
                  tip=tr("Foto sferiche (equirettangolari) divise nelle sei facce di un cubo, allineate come un rig"))
        self._act(m, tr("Aggiungi chunk"), self.add_chunk, processing=True, icon_name="chunk_add")
        m.addSeparator()
        self._act(m, tr("Ricollega foto (altra cartella)..."), lambda: self.relink_photos(), icon_name="relink",
                  tip=tr("Collega le foto ai file con lo stesso nome in un'altra cartella (copia su un altro disco, "
                         "cartella spostata o tenuta «solo online» da Dropbox)"))
        self._act(m, tr("Cambia percorso delle foto selezionate..."), lambda: self.change_photo_paths(),
                  icon_name="relink",
                  tip=tr("Le foto selezionate nel pannello Foto lette da un altro file (una foto) o dai file con lo "
                         "stesso nome in un'altra cartella (più foto)"))

    def _workflow_markers(self, parent) -> None:
        """The markers, the references, the scale bars and what is printed for them."""
        m = parent.addMenu(icon("markers"), tr("Marker e riferimenti"))
        self._act(m, tr("Rileva marker codificati..."), self.detect_markers, processing=True, icon_name="markers")
        self._act(m, tr("Affina le bandierine blu dei marker"), lambda: self.refine_markers(), processing=True,
                  icon_name="refine", tip=tr("Cerca nelle foto, per correlazione, il punto di ogni posizione stimata "
                                             "(bandierina blu) dei marker misurati in almeno una foto"))
        self._act(m, tr("Cerca picchetti..."), self.find_stakes, processing=True, icon_name="markers",
                  tip=tr("Picchetti e capisaldi cercati sull'ortofoto e sulle foto vicino a punti di coordinate note: "
                         "proposte da accettare come legami a coordinate note"))
        m.addSeparator()
        self._act(m, tr("Importa riferimenti..."), self.import_reference, icon_name="reference")
        self._act(m, tr("Aggiorna georeferenziazione"), self.update_transform, processing=True, icon_name="georef")
        self._act(m, tr("Orienta il sistema locale..."), self.orient_local, processing=True, icon_name="chunk",
                  tip=tr("Origine, asse x e piano orizzontale di un chunk in coordinate locali da tre punti o da un "
                         "piano adattato: tutto quello che è nelle sue coordinate lo segue"))
        m.addSeparator()
        self._act(m, tr("Nuova barra di scala (distanza tra due marker)..."), lambda: self.new_scalebar(),
                  icon_name="scalebar")
        self._act(m, tr("Importa barre di scala (CSV)..."), self.import_scalebars, icon_name="scalebar")
        m.addSeparator()
        self._act(m, tr("Stampa fogli di target..."), self.print_targets, icon_name="print")
        self._act(m, tr("Tappetino per turntable..."), self.print_turntable, icon_name="turntable")
        self._act(m, tr("Barra di scala stampabile..."), self.print_scalebar, icon_name="scalebar")

    def _workflow_checks(self, parent) -> None:
        """Whether the alignment can be trusted, and why not."""
        m = parent.addMenu(icon("fieldcheck"), tr("Controllo dell'allineamento"))
        self._act(m, tr("Controllo prima di lasciare il sito"), self.field_check, processing=True,
                  icon_name="fieldcheck", tip=tr("Subito dopo l'allineamento: aree viste da meno di tre foto, foto non "
                                                 "allineate o sfocate, marker in troppo poche foto"))
        self._act(m, tr("Stima la precisione"), self.estimate_precision, processing=True, icon_name="precision",
                  tip=tr("Precisione di camere, marker e punti di legame dalla covarianza del bundle adjustment; "
                         "mappa della precisione del DEM"))
        self._act(m, tr("Misura quota stabile..."), self.measure_stable_height, processing=True, icon_name="chunk",
                  tip=tr("La quota di un chunk rispetto a un altro sul terreno che non è cambiato (confronto dei DEM): "
                         "una quota stabile nella finestra dei legami"))
        m.addSeparator()
        self._act(m, tr("Grafo delle corrispondenze..."), self.match_graph, icon_name="graph",
                  tip=tr("Quali foto si collegano a quali: gruppi separati e foto isolate"))
        self._act(m, tr("Corrispondenze tra due foto..."), lambda: self.pair_matches(), icon_name="matches",
                  tip=tr("Le due foto selezionate nel pannello Foto, con i punti che le collegano"))
        self.a_residuals = QAction(icon("residuals"), tr("Residui dei punti di legame nella foto"), self,
                                   checkable=True)
        self.a_residuals.setStatusTip(tr("Nella vista Foto: dove ogni punto di legame è stato misurato e dove lo "
                                         "rimette il modello (frecce ingrandite 20 volte)"))
        self.a_residuals.toggled.connect(self._residuals_toggled)
        m.addAction(self.a_residuals)
        self._act(m, tr("Calibrazione della camera..."), self.camera_calibration, icon_name="lens",
                  tip=tr("Parametri dei sensori, calibrazione fissa e grafico della distorsione"))

    def _workflow_region(self, parent) -> None:
        """What the reconstruction is limited to."""
        m = parent.addMenu(icon("crop"), tr("Regione di ricostruzione"))
        self._act(m, tr("Attorno ai punti di legame"), self.region_reset, processing=True,
                  tip=tr("Depth map, nuvola densa e modello limitati al riquadro giallo della vista 3D"))
        self._act(m, tr("Ruotata come la vista 3D"), self.region_rotate_to_view, processing=True)
        self._act(m, tr("Sul poligono selezionato (pianta)"), self.region_from_selection, processing=True)
        self._act(m, tr("Modifica i valori..."), self.region_edit, processing=True)
        self._act(m, tr("Togli la regione"), self.region_clear, processing=True)
        self._act(m, tr("Regione sui marker..."), self.region_from_markers, processing=True, icon_name="crop",
                  tip=tr("Regione di ricostruzione sottile sul piano di tre marker (un muro, un oggetto): depth map, "
                         "nuvola densa e modello restano dentro il suo spessore"))

    def _workflow_elevations(self, parent) -> None:
        """The products that are not seen from above."""
        m = parent.addMenu(icon("elevation"), tr("Prospetti e sviluppi"))
        self._act(m, tr("Prospetto o sviluppo cilindrico..."), self.build_elevation, processing=True,
                  icon_name="elevation",
                  tip=tr("Ortofoto e rilievo su un piano (muri) o su un cilindro (pozzi, torri)"))
        self._build_wall_path_actions(m)

    def _workflow_cleaning(self, parent) -> None:
        """Confidence, cleaning and cropping of the cloud and of the model."""
        m = parent.addMenu(icon("clean"), tr("Pulizia e ritaglio"))
        self._act(m, tr("Calcola la confidenza (nuvola densa, modello)..."), self.compute_confidence, processing=True,
                  icon_name="confidence")
        self._act(m, tr("Mostra la confidenza nella vista 3D"), self.show_confidence, icon_name="confidence")
        m.addSeparator()
        self._act(m, tr("Pulisci la nuvola densa..."), self.clean_cloud, processing=True, icon_name="clean")
        self._act(m, tr("Pulisci il modello..."), self.clean_model, processing=True, icon_name="clean")
        self._act(m, tr("Pulisci i punti di legame (selezione graduale)..."), self.clean_tie_points, processing=True,
                  icon_name="tie_clean")
        m.addSeparator()
        self._act(m, tr("Seleziona con il lazo nella vista 3D (elimina, tieni)"), self.lasso_edit, icon_name="select")
        self._act(m, tr("Ritaglia con un poligono o un riquadro..."), self.start_crop, icon_name="crop")
        self._act(m, tr("Taglia il modello con un piano (parti, fette)..."), lambda: self.cut_model(),
                  processing=True, icon_name="crop",
                  tip=tr("Un piano orizzontale, verticale, per tre punti o inclinato: tieni una parte o una fetta "
                         "come modello, oppure salva le due parti o una serie di fette (anche dal pulsante Taglia "
                         "della vista 3D)"))
        self._act(m, tr("Ritaglia nuvola densa..."), self.crop_cloud, processing=True, icon_name="eraser")

    def _workflow_chunks(self, parent) -> None:
        """Several chunks put in one system, then in one chunk."""
        m = parent.addMenu(icon("merge"), tr("Unire più chunk"))
        self._act(m, tr("Punti in comune..."), self.common_points, processing=True, icon_name="chunk",
                  tip=tr("Due chunk affiancati con le viste collegate: un legame con un clic sullo stesso punto in "
                         "ognuna, un estremo anche su una foto"))
        self._act(m, tr("Allinea chunk..."), self.align_chunks, processing=True, icon_name="chunk")
        self._act(m, tr("Aggancia chunk con legami..."), self.tie_chunks, processing=True, icon_name="chunk",
                  tip=tr("Più chunk stimati insieme da punti in comune (legami) e punti noti, con le incognite scelte "
                         "per ogni chunk e un rapporto che mostra i legami sbagliati prima di applicare"))
        m.addSeparator()
        self._act(m, tr("Unisci chunk..."), self.merge_chunks, processing=True, icon_name="merge")
        self._act(m, tr("Unisci i modelli in uno..."), self.merge_models, processing=True, icon_name="merge",
                  tip=tr("I modelli con texture di più chunk come un solo modello di un nuovo chunk (colori "
                         "accordati, sovrapposizioni tolte, aperture lasciate aperte)"))

    # ---------------------------------------------------------------- Strumenti
    def _build_tools_menu(self, menu_bar) -> None:
        """The tools by subject."""
        m = menu_bar.addMenu(tr("&Strumenti"))
        self._tools_photos(m)
        self._tools_drawing(m)
        self._tools_ortho(m)
        self._tools_dem(m)
        self._tools_cloud(m)
        self._tools_archaeology(m)
        self._tools_water(m)
        m.addSeparator()
        self._tools_gnss(m)
        self._tools_multispectral(m)
        self._tools_thermal(m)
        self._tools_satellite(m)
        m.addSeparator()
        self._tools_assistant(m)
        self._tools_automation(m)
        self._act(m, tr("Plugin..."), self.show_plugins, icon_name="plugin",
                  tip=tr("I plugin installati e quelli del repository dei plugin: installa, attiva, disattiva"))

    def _tools_photos(self, parent) -> None:
        """The masks and the colours of the photos."""
        parent = parent.addMenu(icon("mask"), tr("Foto e maschere"))
        m = parent.addMenu(icon("mask"), tr("Maschere delle foto"))
        self.mask_actions: dict[str, QAction] = {}
        mgroup = QActionGroup(self)
        for mode, label in ((None, "Nessun disegno (marker)"),
                            ("mask", "Disegna la maschera sulla foto (clic sui vertici, doppio clic chiude)"),
                            ("unmask", "Togli la maschera (poligono; anche Maiusc + doppio clic)")):
            a = QAction(tr(label), self, checkable=True)
            a.setChecked(mode is None)
            a.triggered.connect(lambda _=False, md=mode: self.set_mask_mode(md))
            mgroup.addAction(a)
            m.addAction(a)
            self.mask_actions[str(mode)] = a
        self.a_show_masks = QAction(tr("Mostra le maschere"), self, checkable=True)
        self.a_show_masks.setChecked(True)
        self.a_show_masks.toggled.connect(self._show_masks)
        m.addAction(self.a_show_masks)
        m.addSeparator()
        self._act(m, tr("Importa maschere (immagini)..."), self.masks_import, processing=True)
        self._act(m, tr("Maschere dal canale alfa delle foto"), lambda: self.masks_import(alpha=True), processing=True)
        self._act(m, tr("Maschere dallo sfondo (foto senza l'oggetto)..."), self.masks_from_background,
                  processing=True)
        self._act(m, tr("Maschere da un colore (fondale)..."), self.masks_from_colour, processing=True)
        self._act(m, tr("Maschere dal modello (resta solo l'oggetto)"), self.masks_from_model, processing=True)
        self._act(m, tr("Maschere con SAM 2.1 (l'oggetto al centro della foto)"), self.masks_with_sam, processing=True)
        m.addSeparator()
        self._act(m, tr("Esporta maschere..."), self.masks_export)
        self._act(m, tr("Rimuovi le maschere delle foto selezionate"), lambda: self.masks_remove(selected=True))
        self._act(m, tr("Rimuovi tutte le maschere"), lambda: self.masks_remove(selected=False))
        self._act(parent, tr("Calibra i colori delle foto..."), self.calibrate_colours, processing=True,
                  icon_name="colour",
                  tip=tr("Esposizione di ogni foto e vignettatura degli obiettivi, corrette in ortofoto e texture"))

    def _tools_drawing(self, parent) -> None:
        """The drawing tools of the 2D view, SAM among them, with the menus of their buttons in the rail."""
        m = parent.addMenu(icon("polygon"), tr("Disegno"))
        self.draw_group = QActionGroup(self)
        self.draw_group.triggered.connect(lambda _a: self._end_request(cancelled=True))
        self.draw_actions: dict[str, QAction] = {}
        for mode, label, ic in (("pan", "Sposta / interroga", "pan"), ("select", "Seleziona", "select"),
                                ("polygon", "Disegna unità stratigrafica", "polygon"),
                                ("vertices", "Modifica i vertici delle unità", "vertices"),
                                ("reshape", "Rimodella un'unità con una linea (come in QGIS)", "reshape"),
                                ("line", "Traccia sezione", "line"), ("measure", "Misura distanza", "measure"),
                                ("area", "Misura area e superficie 3D", "area"),
                                ("quota", "Quota puntuale (pyarchinit_quote)", "point"),
                                ("breakline", "Linea di rottura (per il TIN e la modifica del DEM)", "breakline"),
                                ("free", "Disegno libero: linee, poligoni e punti in layer propri, anche in 3D",
                                 "freehand"),
                                ("probe", "Punto di misura: quota, temperatura, bande e indici nel punto", "probe"),
                                ("marker", "Marker: clic su un punto, proiettato sulle foto che lo vedono", "marker"),
                                ("crop", "Ritaglio: riquadro o poligono (esporta o ritaglia i prodotti)", "crop"),
                                ("patch", "Patch dell'ortofoto: assegna le immagini a un'area", "patch"),
                                ("dem_edit", "Modifica DEM: area da riempire dal terreno attorno", "dem"),
                                ("sam", "Segment Anything (SAM)", "sam")):
            a = QAction(icon(ic), label, self, checkable=True)
            a.setChecked(mode == "pan")
            a.setStatusTip(label)
            a.triggered.connect(lambda _=False, md=mode: self.set_draw_mode(md))
            self.draw_group.addAction(a)
            self.draw_actions[mode] = a
            if mode == "sam":  # its commands in a submenu: an entry with a submenu cannot start the tool itself
                sam = m.addMenu(icon(ic), label)
            else:
                m.addAction(a)
        # the kind of the break lines drawn next: the menu of the button Linee (as in a CAD: the line type)
        from ..archaeo import breaklines as _bl

        self.breakline_menu = QMenu(tr("Tipo di linea di rottura"), self)
        kinds = QActionGroup(self)
        self.breakline_kind_actions: dict[str, QAction] = {}
        current_kind = self.settings.value("draw/breakline_kind", "breakline")
        self.breakline_kind = current_kind if current_kind in _bl.KINDS else "breakline"
        for key in _bl.KINDS:
            a = self.breakline_menu.addAction(tr(_bl.KIND_LABELS[key]))
            a.setCheckable(True)
            a.setChecked(key == self.breakline_kind)
            a.triggered.connect(lambda _=False, k=key: self.set_breakline_kind(k))
            kinds.addAction(a)
            self.breakline_kind_actions[key] = a
        m.addMenu(self.breakline_menu)
        self._build_free_menu()
        m.addMenu(self.free_menu)
        self.a_select_freehand = QAction(icon("freehand"), tr("Selezione a mano libera (lazo)"), self, checkable=True)
        self.a_select_freehand.setChecked(self.settings.value("draw/select_freehand", "false") in ("true", True))
        self.a_select_freehand.toggled.connect(self._selection_shape_changed)
        m.addAction(self.a_select_freehand)
        # drawing options: freehand units, snapping to vertices / segments of the visible layers
        self.a_freehand = QAction(icon("freehand"), tr("Mano libera"), self, checkable=True)
        self.a_freehand.setToolTip(tr("Disegno a mano libera delle unità: tieni premuto, traccia e rilascia per "
                                      "chiudere"))
        self.a_freehand.setChecked(self.settings.value("draw/freehand", "false") in ("true", True))
        self.a_freehand.toggled.connect(lambda _on: self._apply_draw_options())
        m.addAction(self.a_freehand)
        self.snap_menu = QMenu("Snap", self)
        self.a_snap = QAction(icon("snap"), "Snap", self, checkable=True)
        self.a_snap.setToolTip(tr("Aggancia i punti ai vertici e/o ai segmenti dei layer visibili (scegli dal menu)"))
        self.a_snap.setChecked(self.settings.value("draw/snap", "false") in ("true", True))
        self.a_snap.setMenu(self.snap_menu)
        self.a_snap_vertex = self.snap_menu.addAction(tr("Vertici"))
        self.a_snap_segment = self.snap_menu.addAction(tr("Segmenti"))
        for a, key in ((self.a_snap_vertex, "draw/snap_vertex"), (self.a_snap_segment, "draw/snap_segment")):
            a.setCheckable(True)
            a.setChecked(self.settings.value(key, "true") in ("true", True))
        self.snap_menu.addSeparator()
        tol_group = QActionGroup(self)
        self.snap_tol_actions = {}
        for px in (6, 12, 20):
            a = self.snap_menu.addAction(tr("Tolleranza {0} px", px))
            a.setCheckable(True)
            a.setChecked(int(self.settings.value("draw/snap_px", 12)) == px)
            tol_group.addAction(a)
            self.snap_tol_actions[px] = a
        for a in [self.a_snap, self.a_snap_vertex, self.a_snap_segment, *self.snap_tol_actions.values()]:
            a.toggled.connect(lambda _on: self._apply_draw_options())
        m.addAction(self.a_snap)
        # SAM: how the clicks are used, model and thoroughness of the automatic scan: the menu of its button
        self.sam_menu = QMenu("SAM", self)
        sam_tools = QActionGroup(self)
        self.sam_tool_actions = {}
        current_tool = self.settings.value("sam/tool", "tap")
        for key, label in SAM_TOOLS.items():
            a = self.sam_menu.addAction(tr(label))
            a.setCheckable(True)
            a.setChecked(key == current_tool)
            a.triggered.connect(lambda _=False, k=key: self._set_sam_tool(k))
            sam_tools.addAction(a)
            self.sam_tool_actions[key] = a
        self.sam_menu.addSeparator()
        whole = self._act(self.sam_menu, tr("Tutta l'ortofoto (scansione a tasselli)..."),
                          lambda: self.sam_whole_orthomosaic(), processing=True, icon_name="sam")
        self.sam_model_menu = model_menu = self.sam_menu.addMenu(tr("Modello"))
        model_group = QActionGroup(self)
        self.sam_model_actions = {}
        for key, label in SAM_MODELS:
            a = model_menu.addAction(tr(label))
            a.setCheckable(True)
            a.setChecked(key == self.settings.value("sam/model", "small"))
            a.triggered.connect(lambda _=False, k=key: self._set_sam_model(k))
            model_group.addAction(a)
            self.sam_model_actions[key] = a
        # the menu bar: the same commands once, a way of clicking starts the tool too, and SAM on the photos and its
        # installation (the buttons of the rail and of the classic bar keep the menu above)
        started = QActionGroup(self)
        self.sam_start_actions = {}  # the one in use is ticked, with that of the menu of the button (_set_sam_tool)
        for key, label in SAM_TOOLS.items():
            a = self._act(sam, tr(label), lambda k=key: (self._set_sam_tool(k), self.set_draw_mode("sam")),
                          icon_name="sam")
            a.setCheckable(True)
            a.setChecked(key == current_tool)
            started.addAction(a)
            self.sam_start_actions[key] = a
        sam.addAction(whole)
        sam.addSeparator()
        self._act(sam, tr("Prompt sulle foto (attiva/disattiva)"), self.toggle_photo_sam, icon_name="view_photo")
        self._act(sam, tr("Esporta il disegno delle pietre..."), self.export_stones_drawing, icon_name="export",
                  tip=tr("Le pietre disegnate con lo strumento SAM «Pietre» sull'immagine mostrata: DXF (layer "
                         "PIETRE), SVG in scala o GeoJSON"))
        sam.addSeparator()
        sam.addMenu(model_menu)
        self._act(sam, tr("Installa / aggiorna SAM 2.1..."), lambda: self.install_sam(), processing=True,
                  icon_name="export")
        self._act(sam, tr("Rimuovi SAM 2.1"), self.remove_sam, icon_name="clear")
        # sections: what is cut (model or dense cloud) and which point classes: the menu of its button
        self.section_menu = QMenu(tr("Sezione"), self)
        self._act(self.section_menu, tr("Opzioni delle sezioni (modello o nuvola, classi)..."), self.section_options,
                  icon_name="line")
        self.draw_actions["sam"].setToolTip(tr("Segment Anything 2.1: clic su un oggetto (tocco), un riquadro per un "
                                               "oggetto o per tutte le unità di un'area; dal menu anche tutta "
                                               "l'ortofoto"))
        self.ortho_view.sam_tool = current_tool if current_tool in SAM_TOOLS else "tap"
        m.addSeparator()
        self.a_sel_delete = self._act(m, tr("Elimina selezionati"), lambda: self.delete_selected(), icon_name="delete")
        self.a_sel_delete.setToolTip(tr("Elimina gli elementi selezionati (tasto Canc nella modalità Seleziona)"))
        self.a_sel_merge = self._act(m, tr("Unisci selezionati"), lambda: self.merge_selected(), icon_name="merge")
        self.a_sel_merge.setToolTip(tr("Unisce le unità selezionate in un solo poligono, o linee contigue dello "
                                       "stesso layer"))
        for a in (self.a_sel_delete, self.a_sel_merge):
            a.setEnabled(False)
        self.a_identify_units = self._act(m, tr("Identifica e raggruppa unità..."), self.identify_units, icon_name="us")
        self.a_clear_drawings = self._act(m, tr("Cancella disegni"), self.clear_drawings, icon_name="eraser")
        self._act(m, tr("Ritaglia o esporta con il poligono selezionato..."), self.crop_with_selection,
                  icon_name="crop")
        m.addSeparator()
        self._act(m, tr("Classifica un disegno..."), self.open_orient_lines, processing=True, icon_name="classify",
                  tip=tr("Le linee di un disegno della pianta o di un prospetto divise per orientamento rispetto a un "
                         "asse: lungo l'asse, di traverso, coppie di linee parallele; la tavola di controllo e i "
                         "layer per gruppo"))
        self._act(m, tr("Esporta le linee di rottura..."), self.export_breaklines, icon_name="export")

    def _tools_ortho(self, parent) -> None:
        """The orthophoto: its patches, its colours, the rasters that go with it."""
        parent = parent.addMenu(icon("ortho"), tr("Ortofoto"))
        m = parent.addMenu(icon("patch"), tr("Patch dell'ortofoto (assegna immagini)"))
        self._act(m, tr("Disegna un'area e scegli le sue foto"), self.start_patch, icon_name="patch")
        self._act(m, tr("Assegna immagini al poligono selezionato..."), self.patch_with_selection, icon_name="patch")
        self.a_patch_update = self._act(m, tr("Aggiorna con le patch"), self.update_ortho_patches,
                                        processing=True, icon_name="patch_update")
        self._act(m, tr("Rimuovi tutte le patch..."), self.clear_ortho_patches, processing=True,
                  icon_name="patch_remove")
        self._act(parent, tr("Calibra il colore con la tabella colori..."), self.calibrate_colour_chart,
                  processing=True,
                  icon_name="colour",
                  tip=tr("Un riquadro attorno a una ColorChecker fotografata nello scavo: i colori Munsell misurati "
                         "con Misura area diventano confrontabili tra giorni e camere diversi"))
        self._act(parent, tr("Maschera dal colore..."), self.open_colour_mask, processing=True, icon_name="colour",
                  tip=tr("Le celle dell'ortofoto in un intervallo di colori (acqua, un telo, la sabbia) come poligoni "
                         "di un layer di disegni liberi: per ritagliare i prodotti e per la quota stabile"))
        self._act(parent, tr("Mappa delle normali..."), self.build_normal_map, processing=True, icon_name="relief",
                  tip=tr("Le normali della superficie sulla griglia dell'ortofoto (stessi pixel, stesse coordinate): "
                         "rosso est, verde nord, blu alto"))
        self._act(parent, tr("Ortofoto e DEM uniti..."), self.open_mosaic, processing=True, icon_name="merge",
                  tip=tr("Le ortofoto o i DEM di più chunk agganciati uniti in un raster solo, per priorità o per "
                         "aree, con il chunk da cui viene ogni cella"))

    def _tools_dem(self, parent) -> None:
        """The DEM: contour lines, volumes, the TIN, the rasters derived from it, its repair."""
        parent = parent.addMenu(icon("dem"), tr("DEM e terreno"))
        self.a_contours = self._act(parent, tr("Curve di livello..."), self.contours, processing=True,
                                    icon_name="contours")
        self.a_volume = self._act(parent, tr("Volume scavo / riporto..."), self.compute_volume, processing=True,
                                  icon_name="volume")
        m = parent.addMenu(icon("tin"), tr("TIN e linee di rottura"))
        # TIN: a word of every language
        self.a_tin = self._act(m, "TIN...", self.build_tin, processing=True, icon_name="tin",
                               tip=tr("Rete di triangoli dal DEM, dal terreno della nuvola o dalle sole quote, con le "
                                      "linee di rottura disegnate come spigoli che i triangoli non attraversano"))
        self._act(m, tr("Curve di livello dal TIN..."), self.tin_contours, processing=True, icon_name="contours")
        self._act(m, tr("Volume dal TIN..."), self.tin_volume, processing=True, icon_name="volume")
        self._act(m, tr("DEM dal TIN"), self.tin_to_dem, processing=True, icon_name="dem")
        self._act(m, tr("Esporta TIN..."), self.export_tin, icon_name="export")
        m.addSeparator()
        self._act(m, tr("Disegna linee di rottura"), lambda: self.set_draw_mode("breakline"), icon_name="breakline")
        parent.addSeparator()
        self._act(parent, tr("Pendenza del DEM"), lambda: self.terrain_raster("slope"), processing=True,
                  icon_name="slope",
                  tip=tr("Raster della pendenza in gradi, mostrato subito (gradi sotto il cursore)"))
        self._act(parent, tr("Esposizione del DEM"), lambda: self.terrain_raster("aspect"), processing=True,
                  icon_name="aspect",
                  tip=tr("Raster dell'esposizione (verso dove scende il terreno), gradi dal nord"))
        self._act(parent, tr("Visualizzazioni del rilievo..."), lambda: self.relief_visualisation(), processing=True,
                  icon_name="relief",
                  tip=tr("Sky-view factor, openness, rilievo locale e multiscala, ombreggiatura da più direzioni: "
                         "muri, fossati e terrazzamenti appena accennati nel DEM"))
        self._act(parent, tr("Calcolatore raster..."), lambda: self.raster_calculator(), processing=True,
                  icon_name="calculator",
                  tip=tr("Formule sui raster del progetto, anche quelli dei plugin, come nel calcolatore raster di QGIS"))
        parent.addSeparator()
        self._act(parent, tr("Interpola i vuoti del DEM..."), self.fill_dem_voids, processing=True, icon_name="dem",
                  tip=tr("I buchi senza quote dentro il rilievo riempiti dai bordi fino a una dimensione scelta; le "
                         "celle interpolate restano segnate"))
        self._act(parent, tr("Coregistra DEM..."), self.coregister_dem, processing=True, icon_name="dem",
                  tip=tr("Sposta il DEM del chunk sul DEM di un altro rilievo (un altro chunk o una versione) sul "
                         "terreno che non è cambiato: spostamento orizzontale, verticale e inclinazione, così "
                         "volumi e differenze non hanno falso scavo sui pendii"))

    def _tools_cloud(self, parent) -> None:
        """The cloud and the model: classes, colours, what is cut through them."""
        parent = parent.addMenu(icon("point_cloud"), tr("Nuvola e modello"))
        m = parent.addMenu(icon("classify"), tr("Classificazione della nuvola"))
        self._act(m, tr("Classificazione automatica (regole)"), self.classify, processing=True, icon_name="classify")
        self._act(m, tr("Mostra la nuvola per classi"), self.show_classes, icon_name="classify")
        self._act(m, tr("Correggi a mano con il lazo (vista 3D)"), self.classify_with_lasso, icon_name="select")
        self._act(m, tr("Classi dalle US (poligoni)..."), self.units_to_classes, processing=True, icon_name="us")
        m.addSeparator()
        self._act(m, tr("Addestra il classificatore sui punti corretti..."), self.train_classifier, processing=True,
                  icon_name="classify")
        self._act(m, tr("Classifica con il classificatore addestrato..."), self.apply_classifier, processing=True,
                  icon_name="classify")
        self._act(m, tr("Carica un classificatore (.ppgclf)..."), self.load_classifier, icon_name="open")
        self._act(m, tr("Salva il classificatore..."), self.save_classifier, icon_name="save")
        self._act(m, tr("Dimentica le correzioni a mano"), self.clear_manual_labels, icon_name="clear")
        self._act(parent, tr("Colori dalle foto (scansioni)..."), self.colour_scan, processing=True, icon_name="colour",
                  tip=tr("Colora la nuvola del chunk attivo (una scansione laser) con le foto allineate di un altro "
                         "chunk"))
        self.a_slice = self._act(parent, tr("Pianta a quota (slice orizzontale)..."), self.plan_slice, processing=True,
                                 icon_name="slice")
        self._act(parent, tr("Piante a quota in serie (DXF)..."), self.plan_slices, processing=True, icon_name="slice",
                  tip=tr("Il modello tagliato a quote regolari, un DXF per quota: torri e muri"))
        self._act(parent, tr("Opzioni delle sezioni..."), self.section_options, icon_name="line")

    def _tools_archaeology(self, parent) -> None:
        """The units, the phases, the proxies and the pottery."""
        m = parent.addMenu(icon("us"), tr("Archeologia"))
        self.a_propose_units = self._act(
            m, tr("Proponi US e rapporti (Extended Matrix)..."), self.propose_units, processing=True,
            icon_name="timeline",
            tip=tr("Numero di US, tipo e misure per le unità senza numero (SAM o disegnate) e i rapporti "
                   "stratigrafici dei loro contatti, da controllare e scrivere nelle schede US"))
        self._act(m, tr("Fasi dello scavo (volumi e rapporti)..."), self.excavation_phases, processing=True,
                  icon_name="timeline",
                  tip=tr("Un chunk con il DEM per ogni rilievo dello scavo: volume asportato da una fase all'altra e "
                         "per US, rapporti stratigrafici suggeriti dall'ordine in cui le US sono state scavate"))
        self._act(m, tr("Proxy 3D delle US..."), self.create_proxies, processing=True, icon_name="us")
        self._act(m, tr("Profilo ceramico da mesh..."), self.pottery_profile, processing=True, icon_name="pottery")
        # also in the menu of the button SAM of the rail, before the models
        self.sam_menu.insertAction(self.sam_model_menu.menuAction(), self.a_propose_units)

    def _tools_water(self, parent) -> None:
        """The water levels and the refraction."""
        m = parent.addMenu(icon("water"), tr("Acqua"))
        self._act(m, tr("Livello dell'acqua e rifrazione..."), self.open_water, processing=True, icon_name="water",
                  tip=tr("Il livello dell'acqua di uno scavo allagato o di un relitto, dal suo bordo o a mano, e la "
                         "nuvola densa corretta per la rifrazione sotto di esso"))
        self._act(m, tr("Acqua: livelli e bacini..."), self.show_water_pane, processing=True, icon_name="water",
                  tip=tr("Più livelli dell'acqua: un livello e un fattore per chunk o per data, i bacini, il fattore "
                         "dai punti di controllo"))

    def _tools_gnss(self, parent) -> None:
        """The positions of the photos."""
        m = parent.addMenu(icon("reference"), "GNSS")
        self._act(m, tr("File MRK di DJI..."), self.gnss_apply_mrk, icon_name="load",
                  tip=tr("Il Timestamp.MRK della scheda del drone: la posizione di ogni scatto, con il braccio "
                         "di leva dell'antenna, il suo stato RTK e le deviazioni standard"))
        self._act(m, tr("File di posizioni..."), self.gnss_apply_positions, icon_name="load",
                  tip=tr("Un file di testo con una riga per foto: nome, x, y, quota e, se ci sono, le "
                         "deviazioni standard o l'accuratezza e lo stato (drone costruito in casa, "
                         "soluzione PPK di un altro programma)"))
        self._act(m, tr("Log dell'autopilota..."), self.gnss_autopilot_log, icon_name="load",
                  tip=tr("Il log di un autopilota ArduPilot (DataFlash .bin) o PX4 (ULog .ulg): la posizione che "
                         "l'autopilota registra a ogni scatto della camera"))
        from .gnss_pane import ppk_tip

        self._act(m, tr("Correzioni PPK..."), self.gnss_ppk, processing=True, icon_name="run", tip=ppk_tip())
        self._act(m, tr("Pannello GNSS"), lambda: self._show_pane(self.left_tabs, self.gnss_pane),
                  icon_name="reference")

    def _tools_multispectral(self, parent) -> None:
        """The multispectral captures."""
        m = parent.addMenu(icon("multispectral"), tr("Multispettrale"))
        self._act(m, tr("Aggiungi riprese multispettrali..."), self.ms_add,
                  tip=tr("Una cartella con un file per banda di ogni scatto (MicaSense, DJI, Sequoia)"))
        self._act(m, tr("Pannello di calibrazione..."), self.ms_panel,
                  tip=tr("La ripresa del pannello e la sua riflettanza: le bande diventano riflettanza"))
        self._act(m, tr("Ortofoto di riflettanza..."), self.ms_reflectance, processing=True,
                  tip=tr("Una banda per banda sulla geometria dell'ortofoto"))
        self._act(m, tr("Indice e zonizzazione..."), self.ms_index, processing=True,
                  tip=tr("NDVI, NDRE e gli altri; le zone come poligoni in un GeoPackage (mappa di prescrizione)"))
        self._act(m, tr("Punto di misura"), lambda: self.set_draw_mode("probe"), icon_name="probe",
                  tip=tr("Clic sull'ortofoto, termica o multispettrale: un punto con coordinate, quota del DEM, "
                         "temperatura, bande e indici letti lì a piena risoluzione"))
        self._act(m, tr("Esporta i punti di misura..."), self.export_probe_points, icon_name="export")

    def _tools_thermal(self, parent) -> None:
        """The thermal captures."""
        m = parent.addMenu(icon("thermal"), tr("Termico"))
        self._act(m, tr("Aggiungi riprese termiche..."), lambda: self.ms_add(thermal=True),
                  tip=tr("La cartella dei fotogrammi termici e, se ci sono, quella delle foto visibili dello stesso volo"))
        self._act(m, tr("Scarica il DJI Thermal SDK..."), self.ms_thermal_sdk, icon_name="update",
                  tip=tr("Il programma di DJI che legge le temperature delle R-JPEG: scaricato dal sito di DJI "
                         "dopo aver accettato la sua licenza"))
        self._act(m, tr("Parametri di misura della termica..."), self.ms_thermal_params, icon_name="settings",
                  tip=tr("Emissività, temperatura riflessa e ambiente, umidità, distanza: valgono per tutti i fotogrammi"))
        self._act(m, tr("Ortofoto termica..."), self.ms_build_thermal, processing=True, icon_name="ortho",
                  tip=tr("Ortofoto in gradi Celsius: un GeoTIFF a virgola mobile che resta radiometrico in ogni esportazione"))
        self._act(m, tr("Mostra l'ortofoto termica"), lambda: self.ms_show("thermal"), icon_name="view")
        self._act(m, tr("Anomalie termiche"),
                  lambda: self.ms_thermal_anomalies(float(self.thermal_pane.s_radius.value())), processing=True, icon_name="run",
                  tip=tr("La temperatura meno quella dei dintorni: i muri e i fossati sepolti cambiano il suolo sopra di loro"))
        ex_menu = m.addMenu(icon("export"), tr("Esporta le temperature"))
        for fmt, text in self._thermal_formats():
            self._act(ex_menu, text + "...", lambda _c=False, f=fmt: self.ms_thermal_export(f))
        m.addSeparator()
        self._act(m, tr("Punto di misura"), lambda: self.set_draw_mode("probe"), icon_name="probe",
                  tip=tr("Clic sull'ortofoto, termica o multispettrale: un punto con coordinate, quota del DEM, "
                         "temperatura, bande e indici letti lì a piena risoluzione"))
        self._act(m, tr("Esporta i punti di misura..."), self.export_probe_points, icon_name="export")
        self._act(m, tr("Pannello Termico"), lambda: self._show_pane(self.left_tabs, self.thermal_pane),
                  icon_name="thermal")

    def _tools_satellite(self, parent) -> None:
        """The satellite scenes."""
        m = parent.addMenu(icon("satellite"), tr("Immagini satellitari"))
        self._act(m, tr("Ortorettifica una scena..."), self.sat_ortho, processing=True,
                  tip=tr("Una scena satellitare con i suoi RPC sul DEM del rilievo, come versione dell'ortofoto"))
        self._act(m, tr("DSM da due o più scene..."), self.sat_dsm, processing=True,
                  tip=tr("Il modello della superficie da scene prese da direzioni diverse, come versione del DEM"))
        self._act(m, tr("Informazioni sulla scena..."), self.sat_info,
                  tip=tr("Dimensioni, bande, risoluzione a terra e impronta di una scena"))

    def _tools_assistant(self, parent) -> None:
        """The assistant."""
        m = parent.addMenu(icon("assistant"), tr("Assistente"))
        self._act(m, tr("Apri l'assistente"), lambda: self._show_pane(self.bottom_tabs, self.assistant),
                  icon_name="assistant")
        self._act(m, tr("Impostazioni dell'assistente..."), self.assistant_settings, icon_name="settings")

    def _tools_automation(self, parent) -> None:
        """Scripts, the network nodes, a terminal."""
        m = parent.addMenu(icon("script"), tr("Automazione"))
        self._act(m, tr("Esegui script Python..."), self.run_script, icon_name="script")
        self._act(m, tr("Nodi di rete..."), self.show_nodes, icon_name="network",
                  tip=tr("Altri computer che lavorano a questo progetto dalla cartella condivisa"))
        self._act(m, tr("Apri un terminale"), self.open_terminal, icon_name="terminal",
                  tip=tr("Il terminale del sistema nella cartella del progetto, con i comandi del programma (ppg) "
                         "e npx/wrangler raggiungibili"))
