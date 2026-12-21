"""Docked panes: workspace, photos, reference, Python console, log, PyArchInit."""
from __future__ import annotations

import code
import io
import logging
import os
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QThread, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QImage, QKeyEvent, QPainter, QPixmap, QTextCursor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QSizePolicy,
                               QSlider, QSplitter, QTableWidget, QTableWidgetItem, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from .flow_layout import FlowLayout
from .i18n import decimal_comma, engine, number, tr, translate
from .icons import PALETTE, icon
from .image_views import to_qimage

PRODUCT_LABELS = {"tie_points": "Punti di legame", "point_cloud": "Nuvola densa", "model": "Modello 3D",
                  "model_textured": "Modello con texture", "dem": "DEM", "orthomosaic": "Ortofoto",
                  "hillshade": "Ombreggiatura", "report": "Report"}
OTHER_PRODUCTS = {"depth_maps": "Mappe di profondità", "coverage": "Copertura delle foto",
                  "dem_precision": "Precisione del DEM (sigma Z)", "slope": "Pendenza", "aspect": "Esposizione",
                  "svf": "Sky-view factor", "openness_pos": "Openness positiva", "openness_neg": "Openness negativa",
                  "slrm": "Rilievo locale (SLRM)", "msrm": "Rilievo multiscala (MSRM)",
                  "multi_hillshade": "Ombreggiatura da più direzioni", "ms:reflectance": "Ortofoto di riflettanza",
                  "ms:thermal": "Ortofoto termica", "ms:thermal_anomaly": "Anomalie termiche",
                  "normal_map": "Mappa delle normali", "tin": "TIN"}


def product_name(key: str) -> str:
    """The name of a product of the workspace (a key of ``chunk.products``, ``depth_maps``, ``ms:...``) in
    the language of the interface."""
    if key.startswith("ms:index:"):
        return tr("Indice {0}", key[len("ms:index:"):])
    if key.startswith("ms:zones:"):
        return tr("Zone {0}", key[len("ms:zones:"):])
    return tr(OTHER_PRODUCTS.get(key) or PRODUCT_LABELS.get(key) or key)


_SUMMARIES: dict = {}


def _precision(sigma) -> str:
    """Standard deviations in metres along X, Y, Z as millimetres ("0.7 / 0.7 / 1.6")."""
    if not sigma:
        return ""
    return " / ".join(f"{v * 1000:.1f}" if v < 0.1 else f"{v * 1000:.0f}" for v in sigma)


def _it(value: float, decimals: int = 0) -> str:
    return number(value, decimals)


def product_summary(key: str, path) -> str:
    """How large a product is, as Metashape shows it in the workspace: points, faces, pixels
    (read from the headers of the files only, and remembered until the file changes)."""
    from pathlib import Path

    if path is None:
        return ""
    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        return ""
    cache_key = (str(path), st.st_mtime_ns, st.st_size, key)
    if cache_key in _SUMMARIES:
        return _SUMMARIES[cache_key]
    text = ""
    try:
        if key in ("tie_points", "point_cloud"):
            if path.suffix.lower() in (".las", ".laz"):
                import laspy

                with laspy.open(str(path)) as f:
                    n = f.header.point_count
            else:
                from ..io.mesh_ply import read_header

                with open(path, "rb") as f:
                    n = next(e["count"] for e in read_header(f)[1] if e["name"] == "vertex")
            text = tr("{0} punti", _it(n))
        elif key == "model":
            from ..io.mesh_ply import face_count

            n = face_count(path)
            text = tr("{0} facce", _it(n)) if n is not None else ""
        elif key == "model_textured":
            from PIL import Image

            image = path.parent / "texture.jpg" if path.suffix.lower() == ".obj" else path
            with Image.open(image) as im:
                text = f"texture {_it(im.size[0])} x {_it(im.size[1])} px"
            pages = 1 + sum(1 for q in path.parent.glob(f"{path.stem}_*{path.suffix}")
                            if q.stem[len(path.stem) + 1:].isdigit())
            if pages > 1:
                text += tr(", {0} pagine", pages)
        elif key in ("dem", "orthomosaic"):
            import rasterio

            with rasterio.open(path) as src:
                res = abs(src.res[0])
                size = f"{_it(res * 100, 2)} cm/px" if res < 1 else f"{_it(res, 2)} m/px"
                text = f"{_it(src.width)} x {_it(src.height)} px, {size}"
    except Exception:
        text = ""
    _SUMMARIES[cache_key] = text
    return text


def _tool(name: str, text: str, tip: str = "") -> QToolButton:
    b = QToolButton()
    b.setIcon(icon(name))
    b.setText(text)
    b.setToolTip(tip or text)
    b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    b.setAutoRaise(True)
    return b


# the kinds of the items of the workspace that can be removed (Rimuovi, the Delete key)
REMOVABLE = {"chunk", "product", "version", "elevation", "camera", "cameras", "marker", "markers", "scalebar",
             "scalebars", "mosaic"}


COMPASS = {"it": ["N", "NE", "E", "SE", "S", "SO", "O", "NO"], "en": ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]}


def axis_text(tilt: dict | None) -> str:
    """The axis of a cylindrical development as the interface says it: "asse verticale" or "asse inclinato di
    6,6° verso NE" (``tilt``: the ``info`` of :func:`engine.elevation.cylinder_axis`)."""
    from .i18n import current

    if not tilt or float(tilt.get("tilt_deg") or 0.0) < 0.05:
        return tr("asse verticale")
    points = COMPASS["en" if current() == "en" else "it"]
    where = points[int((float(tilt.get("azimuth_deg") or 0.0) % 360.0) / 45.0 + 0.5) % 8]
    return tr("asse inclinato di {0}° verso {1}", number(float(tilt["tilt_deg"]), 1), where)


class WorkspaceTree(QTreeWidget):
    """Document > chunks > photos / markers / scale bars / products, and the products of the plugins
    (:meth:`plugins.api.Context.add_tree_items`) under them, as Metashape's Workspace: a double click
    (or Enter) makes a chunk active and opens a photo or a product, the selection takes several items
    (Cmd/Ctrl and Shift + click), Delete or Backspace asks to remove them, F2 renames."""

    activated_item = Signal(str, object, object)  # kind, chunk, payload
    context_requested = Signal(str, object, object, object)  # kind, chunk, payload, global position
    remove_requested = Signal(object)  # [(kind, chunk, payload)] of the items selected
    rename_requested = Signal(str, object, object)  # kind, chunk, payload of the current item
    populated = Signal()  # filled again (the selection is gone)
    shown_in_3d = Signal(object, bool)  # a chunk ticked or unticked: shown in the 3D view with the active one
    group_shown_3d = Signal(str, bool)  # the box of a group of chunks: all its chunks shown or hidden
    chunks_dropped = Signal(object, object, object)  # [chunk keys], group id or None, before chunk key or None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setColumnCount(1)
        self.setIconSize(QSize(18, 18))
        self.setIndentation(16)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.itemDoubleClicked.connect(self._double)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context)
        self.document = None
        self.providers: list[tuple[str, object]] = []  # (plugin, provider(chunk) -> items) of the plugins
        self._plugin_items: list[tuple[str, dict]] = []  # (plugin, item) shown (their index is in the data)
        self._plugin_nodes: list[tuple[QTreeWidgetItem, tuple]] = []  # their nodes, by plugin, chunk and labels
        self._filling = False
        self.itemChanged.connect(self._item_changed)
        # chunks dragged into a group of chunks (or out of it, onto the project): the window changes the groups
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)

    @staticmethod
    def _place(item) -> tuple | None:
        """What a node is, apart from its text: the expansion the user gave it stays when the tree is
        filled again."""
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data or data[0] == "plugin":
            return None
        kind, chunk, payload = data
        if not isinstance(payload, (str, int, tuple, type(None))):
            payload = payload.get("id") if isinstance(payload, dict) else getattr(payload, "key", None)
        return kind, getattr(chunk, "key", None), payload

    def populate(self, document) -> None:
        try:  # the nodes of the plugins keep the expansion the user gave them, and so do the others
            states = {key: node.isExpanded() for node, key in self._plugin_nodes}
            opened = {}
            if self.document is document:
                for item in self._walk():
                    place = self._place(item)
                    if place is not None and item.childCount():
                        opened[place] = item.isExpanded()
            scroll = self.verticalScrollBar().value()
        except RuntimeError:  # pragma: no cover - the tree was destroyed
            states, opened, scroll = {}, {}, 0
        self._plugin_items, self._plugin_nodes = [], []
        self.document = document
        self._filling = True
        try:
            self._fill(document, states, opened, scroll)
        finally:
            self._filling = False

    def _item_changed(self, item, _column) -> None:
        """The box of a chunk (*Mostra nella vista 3D*): told to the window; the active chunk is always shown, its box
        stays ticked."""
        if self._filling:
            return
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data and data[0] == "chunk_group":  # a group: all its chunks (partly ticked by a click: shown)
            self.group_shown_3d.emit(data[2], item.checkState(0) != Qt.CheckState.Unchecked)
            return
        if not data or data[0] != "chunk" or data[1] is None:
            return
        shown = item.checkState(0) == Qt.CheckState.Checked
        if self.document is not None and data[1] is self.document.chunk:
            if not shown:
                self._filling = True
                item.setCheckState(0, Qt.CheckState.Checked)
                self._filling = False
            return
        self.shown_in_3d.emit(data[1], shown)

    def _fill(self, document, states, opened, scroll) -> None:
        self.clear()
        name = document.path.name if document.path else tr("Progetto senza nome")
        root = QTreeWidgetItem([tr("{0}  ({1} chunk)", name, len(document.chunks))])
        root.setIcon(0, icon("project"))
        root.setData(0, Qt.ItemDataRole.UserRole, ("document", None, None))
        root.setToolTip(0, tr("Tasto destro: aggiungi un chunk"))
        self.addTopLevelItem(root)
        from . import theme

        dark = theme.is_dark()
        from . import chunk_groups

        group_parent, groups_finish = chunk_groups.tree_nodes(self, document, root)
        for ch in document.chunks:
            n_al = len(ch.aligned_cameras)
            active = tr("  [attivo]") if ch is document.chunk else ""
            off = "" if ch.enabled else tr("  (disattivato)")
            ci = QTreeWidgetItem([tr("{0}{1}   {2} foto, {3} allineate", ch.label, active, len(ch.cameras), n_al)
                                  + off])
            ci.setIcon(0, icon("chunk_off") if not ch.enabled else  # slate does not show on the dark theme
                       icon("chunk", "blue" if ch is document.chunk else ("grey" if dark else None)))
            ci.setData(0, Qt.ItemDataRole.UserRole, ("chunk", ch, None))
            ci.setToolTip(0, tr("Chunk attivo: gli strumenti lavorano su di lui. Tasto destro: rinomina, attiva o "
                                "disattiva, rimuovi") if ch is document.chunk else
                          tr("Doppio clic per renderlo attivo; tasto destro: rinomina, attiva o disattiva, rimuovi"))
            if len(document.chunks) > 1:  # several chunks: each can be shown in the 3D view with the active one
                from .chunk_views import settings

                shown = ch is document.chunk or ch.key in settings(document)["chunks_3d"]
                ci.setFlags(ci.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                ci.setCheckState(0, Qt.CheckState.Checked if shown else Qt.CheckState.Unchecked)
                ci.setToolTip(0, ci.toolTip(0) + "\n" + (
                    tr("Il chunk attivo è sempre nella vista 3D") if ch is document.chunk else
                    tr("Spunta: mostra nella vista 3D insieme al chunk attivo (prima e dopo Allinea chunk)")))
            f = ci.font(0)
            f.setBold(ch is document.chunk)
            ci.setFont(0, f)
            if not ch.enabled:
                ci.setForeground(0, QColor(PALETTE["grey"]))
            group_parent(ch).addChild(ci)
            info = QTreeWidgetItem([tr("Sistema di riferimento: {0}", ch.crs)])
            info.setIcon(0, icon("crs"))
            info.setData(0, Qt.ItemDataRole.UserRole, ("crs", ch, None))
            info.setToolTip(0, tr("Doppio clic per cambiare il sistema di riferimento"))
            ci.addChild(info)
            cams = QTreeWidgetItem([tr("Camere  ({0}/{1} allineate)", n_al, len(ch.cameras))])
            cams.setIcon(0, icon("cameras"))
            cams.setData(0, Qt.ItemDataRole.UserRole, ("cameras", ch, None))
            ci.addChild(cams)
            for cam in ch.cameras:
                it = QTreeWidgetItem([cam.label + ("" if cam.enabled else tr("  (disattivata)"))])
                it.setIcon(0, icon("camera_ok" if cam.aligned else "camera_bad"))
                it.setData(0, Qt.ItemDataRole.UserRole, ("camera", ch, cam))
                if not cam.enabled:
                    it.setForeground(0, QColor(PALETTE["grey"]))
                    it.setToolTip(0, tr("Disattivata: resta fuori dal prossimo allineamento e dalle prossime "
                                        "costruzioni"))
                elif not cam.aligned:
                    it.setForeground(0, QColor(PALETTE["red"]))
                    it.setToolTip(0, tr("Non allineata"))
                cams.addChild(it)
            mk = QTreeWidgetItem([f"Marker  ({len(ch.markers)})"])
            mk.setIcon(0, icon("marker"))
            mk.setData(0, Qt.ItemDataRole.UserRole, ("markers", ch, None))
            ci.addChild(mk)
            for m in ch.markers:
                kind = "check" if m.checkpoint else ("GCP" if m.reference.location else "")
                it = QTreeWidgetItem([tr("{0}   {1}   {2} proiezioni", m.label, kind,
                                         len(m.projections)).replace("    ", "  ")])
                it.setIcon(0, icon("checkpoint" if m.checkpoint else ("gcp" if m.reference.location else "marker")))
                it.setData(0, Qt.ItemDataRole.UserRole, ("marker", ch, m))
                mk.addChild(it)
            if ch.scalebars:
                sb = QTreeWidgetItem([tr("Barre di scala  ({0})", len(ch.scalebars))])
                sb.setIcon(0, icon("scalebar"))
                sb.setData(0, Qt.ItemDataRole.UserRole, ("scalebars", ch, None))
                ci.addChild(sb)
                for s in ch.scalebars:
                    it = QTreeWidgetItem([f"{s.label}: {s.distance:.4f} m" + ("  check" if s.checkpoint else "")
                                          + ("" if s.enabled else tr("  (non usata)"))])
                    it.setIcon(0, icon("scalebar"))
                    it.setData(0, Qt.ItemDataRole.UserRole, ("scalebar", ch, s))
                    sb.addChild(it)
            from ..core import versions

            for key in ("tie_points", "depth_maps", "point_cloud", "model", "model_textured", "dem", "orthomosaic"):
                if key == "depth_maps":
                    item = self._depth_maps_item(ch)
                    if item is not None:
                        ci.addChild(item)
                    continue
                kept = versions.versions(ch, key) if key in versions.PRODUCTS else []
                if not ch.product_path(key) and not kept:
                    continue
                label = tr(PRODUCT_LABELS[key])
                size = product_summary(key, ch.product_path(key))
                if size:
                    label += f"  ({size})"
                named = key in versions.PRODUCTS and (kept or (ch.meta.get("active_versions") or {}).get(key))
                if named:
                    label += (f"  -  {versions.active_info(ch, key)['name']}" if ch.product_path(key)
                              else tr("  -  nessuna versione attiva"))
                it = QTreeWidgetItem([label])
                it.setIcon(0, icon(key))
                it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, key))
                if key in versions.PRODUCTS:
                    it.setToolTip(0, tr("Doppio clic per vederlo; tasto destro: versioni (conserva, rinomina...), "
                                        "rimuovi"))
                elif key == "tie_points":
                    it.setToolTip(0, tr("Doppio clic per vederli; tasto destro: rimuovi (con l'allineamento)"))
                ci.addChild(it)
                for e in reversed(kept):
                    when = e["created"][:16].replace("T", " ")
                    try:
                        size = product_summary(key, versions.version_file(ch, key, e["id"]))
                    except Exception:
                        size = ""
                    vi = QTreeWidgetItem([f"{e['name']}   ({size + ', ' if size else ''}{when})"])
                    vi.setIcon(0, icon("version"))
                    vi.setData(0, Qt.ItemDataRole.UserRole, ("version", ch, (key, e["id"])))
                    vi.setToolTip(0, tr("Versione conservata: doppio clic per vederla; tasto destro per renderla "
                                        "attiva, confrontarla, rinominarla o eliminarla"))
                    it.addChild(vi)
                it.setExpanded(bool(kept))
            tin = ch.product_path("tin")
            if tin is not None and tin.exists():
                info = ch.meta.get("tin") or {}
                it = QTreeWidgetItem([tr("TIN  ({0} triangoli, {1} spigoli vincolati)",
                                         number(info.get("n_triangles", 0)), number(info.get("n_constrained", 0)))])
                it.setIcon(0, icon("tin"))
                it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, "tin"))
                it.setToolTip(0, tr("Doppio clic per vederlo nella vista 3D; tasto destro: curve di livello, volume, "
                                    "DEM dal TIN, esporta, rimuovi"))
                ci.addChild(it)
            for key, text, tip in (("slope", "Pendenza", "gradi"), ("aspect", "Esposizione", "gradi dal nord"),
                                   ("svf", "Sky-view factor", "SVF"), ("openness_pos", "Openness positiva", "gradi"),
                                   ("openness_neg", "Openness negativa", "gradi"),
                                   ("slrm", "Rilievo locale (SLRM)", "cm"), ("msrm", "Rilievo multiscala (MSRM)", "cm"),
                                   ("multi_hillshade", "Ombreggiatura da più direzioni", "0-1")):
                path = ch.product_path(key)
                if path is not None and path.exists():
                    it = QTreeWidgetItem([tr(text)])
                    it.setIcon(0, icon(key))
                    it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, key))
                    it.setToolTip(0, tr("Doppio clic per vederla ({0} sotto il cursore)", tr(tip)))
                    ci.addChild(it)
            cov = ch.product_path("coverage")
            if cov is not None and cov.exists():
                it = QTreeWidgetItem([tr("Copertura delle foto")])
                it.setIcon(0, icon("fieldcheck"))
                it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, "coverage"))
                it.setToolTip(0, tr("Doppio clic per vederla: quante foto inquadrano ogni punto (rosso: meno di tre)"))
                ci.addChild(it)
            normals = ch.product_path("normal_map")
            if normals is not None and normals.exists():
                it = QTreeWidgetItem([tr("Mappa delle normali")])
                it.setIcon(0, icon("relief"))
                it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, "normal_map"))
                it.setToolTip(0, tr("Doppio clic per vederla: rosso est, verde nord, blu alto, sulla griglia "
                                    "dell'ortofoto"))
                ci.addChild(it)
            prec = ch.product_path("dem_precision")
            if prec is not None and prec.exists():
                it = QTreeWidgetItem([tr("Precisione del DEM (sigma Z)")])
                it.setIcon(0, icon("precision"))
                it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, "dem_precision"))
                it.setToolTip(0, tr("Doppio clic per vederla: deviazione standard delle quote, dai punti di legame"))
                ci.addChild(it)
            wnode = self._water_item(ch)
            if wnode is not None:
                ci.addChild(wnode)
            elevations = (ch.meta or {}).get("elevations") or []
            if elevations:
                el = QTreeWidgetItem([tr("Prospetti  ({0})", len(elevations))])
                el.setIcon(0, icon("elevation"))
                ci.addChild(el)
                for e in elevations:
                    w, h = e.get("size", [0, 0])
                    it = QTreeWidgetItem([f"{e['name']}  ({w} x {h} px, {e.get('resolution', 0) * 100:.2f} cm/px)"])
                    it.setIcon(0, icon("elevation"))
                    it.setData(0, Qt.ItemDataRole.UserRole, ("elevation", ch, e))
                    tip = tr("Doppio clic per vederlo; tasto destro: esporta, elimina")
                    if e.get("tilt"):
                        tip += "\n" + axis_text(e["tilt"])
                    if (e.get("frame") or {}).get("kind") == "path":  # a wall traced on the plan
                        tip += "\n" + (tr("Muro tracciato in pianta: u = lunghezza sulla faccia del muro")
                                        if e.get("scale") == "wall" else
                                        tr("Muro tracciato in pianta: u = lunghezza lungo la traccia"))
                    elif e.get("scale") == "wall":
                        tip += "\n" + tr("Scala sulla parete: u = lunghezza lungo il muro")
                    tip += campaign_tip(document, ch, e) + composite_tip(document, ch, e)
                    it.setToolTip(0, tip)
                    el.addChild(it)
                    for child in elevation_drawing_items(ch, e):  # the drawings kept with it, under it
                        it.addChild(child)
                el.setExpanded(True)
            ms = (ch.meta or {}).get("multispectral") or {}
            bands = list(ms.get("bands") or [])
            spectral = any(b not in ("Visible", "LWIR") for b in bands)
            th_info = ch.meta.get("thermal") or {}
            if ms.get("captures") and spectral:  # the products of the multispectral captures, in the tree as the others
                node = QTreeWidgetItem([tr("Multispettrale  ({0} riprese: {1})", ms["captures"],
                                           ", ".join(b for b in bands if b != "LWIR"))])
                node.setIcon(0, icon("multispectral"))
                node.setData(0, Qt.ItemDataRole.UserRole, ("multispectral", ch, None))
                node.setToolTip(0, tr("Doppio clic: il pannello Multispettrale con i passi da fare"))
                ci.addChild(node)
                refl = ms.get("reflectance")
                if refl and (ch.data_dir / refl).exists():
                    it = QTreeWidgetItem([tr("Ortofoto di riflettanza  ({0} bande)", len(ms.get("reflectance_bands") or []))])
                    it.setIcon(0, icon("ortho"))
                    it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, "ms:reflectance"))
                    it.setToolTip(0, tr("Doppio clic per vederla in falso colore (NIR, Red, Green)"))
                    node.addChild(it)
                for iname, info in (ms.get("indices") or {}).items():
                    if (ch.data_dir / info.get("file", "")).exists():
                        it = QTreeWidgetItem([tr("Indice {0}", iname)])
                        it.setIcon(0, icon("index"))
                        it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, f"ms:index:{iname}"))
                        it.setToolTip(0, info.get("formula") or "")
                        node.addChild(it)
                for zname, z in (ms.get("zoning") or {}).items():
                    if z.get("raster") and (ch.data_dir / z["raster"]).exists():
                        it = QTreeWidgetItem([tr("Zone {0}  ({1} classi, {2} poligoni)", zname, z.get("classes"),
                                                 z.get("polygons"))])
                        it.setIcon(0, icon("zones"))
                        it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, f"ms:zones:{zname}"))
                        it.setToolTip(0, tr("Doppio clic per vederle; i poligoni sono in {0}", z.get("file", "")))
                        node.addChild(it)
                node.setExpanded(True)
            if "LWIR" in bands or th_info.get("file"):  # the temperatures, under their own node
                tnode = QTreeWidgetItem([tr("Termico  ({0} fotogrammi)", sum(1 for c in ch.cameras
                                                                            if "LWIR" in (c.meta.get("bands") or {})))])
                tnode.setIcon(0, icon("thermal"))
                tnode.setData(0, Qt.ItemDataRole.UserRole, ("thermal", ch, None))
                tnode.setToolTip(0, tr("Doppio clic: il pannello Termico con i passi da fare"))
                ci.addChild(tnode)
                if th_info.get("file") and (ch.data_dir / th_info["file"]).exists():
                    st = th_info.get("stats") or {}
                    it = QTreeWidgetItem([tr("Ortofoto termica  ({0} - {1} °C)", f"{st.get('p2', 0):.1f}", f"{st.get('p98', 0):.1f}")])
                    it.setIcon(0, icon("ortho"))
                    it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, "ms:thermal"))
                    it.setToolTip(0, tr("Doppio clic per vederla; le temperature restano in gradi nel GeoTIFF"))
                    tnode.addChild(it)
                    an = th_info.get("anomaly") or {}
                    if an.get("file") and (ch.data_dir / an["file"]).exists():
                        it = QTreeWidgetItem([tr("Anomalie termiche  (raggio {0} m)", f"{an.get('radius_m', 0):g}")])
                        it.setIcon(0, icon("index"))
                        it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, "ms:thermal_anomaly"))
                        tnode.addChild(it)
                tnode.setExpanded(True)
            calc = [(n, info) for n, info in ((ch.meta or {}).get("calculator") or {}).items()
                    if (ch.data_dir / str(info.get("file", ""))).is_file()]
            if calc:  # the results of the raster calculator
                cnode = QTreeWidgetItem([tr("Calcolatore raster  ({0})", len(calc))])
                cnode.setIcon(0, icon("calculator"))
                cnode.setData(0, Qt.ItemDataRole.UserRole, ("calculator", ch, None))
                cnode.setToolTip(0, tr("Doppio clic: il calcolatore raster"))
                ci.addChild(cnode)
                for cname, info in calc:
                    it = QTreeWidgetItem([f"{cname} = {info.get('formula', '')}"])
                    it.setIcon(0, icon("calculator"))
                    it.setData(0, Qt.ItemDataRole.UserRole, ("product", ch, f"calc:{cname}"))
                    it.setToolTip(0, tr("Doppio clic per vederlo; tasto destro: un'altra formula, rimuovi"))
                    cnode.addChild(it)
                cnode.setExpanded(True)
            self._add_plugin_items(ci, ch, states)
            ci.setExpanded(ch is document.chunk)
        groups_finish()
        merged = self._mosaics_item(document)
        if merged is not None:
            root.addChild(merged)
            merged.setExpanded(True)
        web = self._web_site_item(document)
        if web is not None:
            root.addChild(web)
        root.setExpanded(True)
        if opened:  # filled again (something removed, a product built): the nodes as the user left them,
            for item in self._walk():  # the active chunk open
                place = self._place(item)
                if place in opened and item.childCount():
                    item.setExpanded(opened[place] or (place[0] == "chunk" and place[1] == getattr(document.chunk,
                                                                                                    "key", None)))
            self.verticalScrollBar().setValue(scroll)
        self.populated.emit()

    def _walk(self):
        """Every node of the tree, parents before their children, in the order of the tree."""
        def walk(item):
            yield item
            for i in range(item.childCount()):
                yield from walk(item.child(i))
        for i in range(self.topLevelItemCount()):
            yield from walk(self.topLevelItem(i))

    @staticmethod
    def _depth_maps_item(chunk) -> QTreeWidgetItem | None:
        """The depth maps of the chunk (``<data>/dense``), as Metashape lists them: how many and with which
        quality; removing them frees most of the space a chunk takes."""
        settings = chunk.meta.get("dense") or {}
        if not settings:  # written with the maps (and taken away with them)
            return None
        folder = chunk.data_dir / "dense" / "stereo" / "depth_maps"
        names = set()
        try:
            for e in os.scandir(folder):
                for suffix in (".geometric.bin", ".photometric.bin"):
                    if e.name.endswith(suffix):
                        names.add(e.name[:-len(suffix)])
        except OSError:
            pass
        from .dialogs import QUALITY

        quality = dict(QUALITY).get(settings.get("quality"), settings.get("quality") or "")
        label = (tr("Mappe di profondità  ({0}, qualità {1})", len(names), tr(quality)) if quality
                 else tr("Mappe di profondità  ({0})", len(names)))
        it = QTreeWidgetItem([label])
        it.setIcon(0, icon("depth_maps"))
        it.setData(0, Qt.ItemDataRole.UserRole, ("product", chunk, "depth_maps"))
        it.setToolTip(0, tr("Le mappe di profondità delle foto: servono alla nuvola densa, alla confidenza e alla "
                            "mesh dalle mappe. Tasto destro: rimuovi, per liberare spazio"))
        return it

    # ---------------------------------------------------------------- the products of the plugins
    def _add_plugin_items(self, parent: QTreeWidgetItem, chunk, states: dict) -> None:
        """The items the providers of the plugins give for ``chunk``, after the program's products; a
        provider that fails is written in the log and left out. A node keeps the expansion the user
        gave it (by plugin, chunk and labels), else its ``expanded``."""
        for plugin, provider in list(self.providers):
            expand: list = []
            mark = len(self._plugin_items), len(self._plugin_nodes)
            try:
                nodes = [self._plugin_node(chunk, plugin, item, (), expand) for item in provider(chunk) or []]
            except Exception:
                del self._plugin_items[mark[0]:], self._plugin_nodes[mark[1]:]
                logging.getLogger("pyarchinit_photogrammetry").exception(
                    "the plugin %s did not give its products for the workspace", plugin)
                continue
            parent.addChildren(nodes)
            for node, key, default in expand:  # in the tree now: a node out of it does not expand
                node.setExpanded(states.get(key, default))

    @staticmethod
    def _renameable(data) -> bool:
        """A chunk, a kept version, a product with versions (its active version is renamed)."""
        return bool(data) and (data[0] in ("chunk", "version", "chunk_group") or
                               (data[0] == "product" and data[2] in ("point_cloud", "model", "dem", "orthomosaic")))

    def event(self, event) -> bool:
        """F2 renames in the tree (elsewhere it shows the 3D view), Delete and Backspace remove: the tree
        takes these keys before the shortcuts of the window."""
        if event.type() == QEvent.Type.ShortcutOverride and not event.modifiers():
            key = event.key()
            if (key == Qt.Key.Key_F2 and self._renameable(self._data(self.currentItem()))) or \
                    key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                event.accept()
                return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        """Enter opens the current item as a double click does (makes a chunk active), Delete or
        Backspace asks to remove the items selected, F2 renames the current one."""
        data = self._data(self.currentItem())
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and data:
            self.activated_item.emit(*data)
            return
        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            items = self.selected_items()
            if items:
                self.remove_requested.emit(items)
                return
        if key == Qt.Key.Key_F2 and self._renameable(data):
            self.rename_requested.emit(*data)
            return
        super().keyPressEvent(event)

    def selected_items(self) -> list[tuple]:
        """``(kind, chunk, payload)`` of the items selected, in the order of the tree."""
        return [data for data in (self._data(item) for item in self._walk() if item.isSelected()) if data]

    def _plugin_node(self, chunk, plugin: str, item: dict, path: tuple, expand: list) -> QTreeWidgetItem:
        label = str(item.get("label") or "")
        node = QTreeWidgetItem([label])
        ic = item.get("icon")
        if isinstance(ic, QIcon):
            node.setIcon(0, ic)
        elif ic:
            node.setIcon(0, icon(str(ic)))
        if item.get("tooltip"):
            node.setToolTip(0, str(item["tooltip"]))
        node.setData(0, Qt.ItemDataRole.UserRole, ("plugin", chunk, len(self._plugin_items)))
        self._plugin_items.append((plugin, item))
        key = (plugin, getattr(chunk, "key", None), path + (label,))
        node.addChildren([self._plugin_node(chunk, plugin, child, key[2], expand)
                          for child in item.get("children") or []])
        if node.childCount():
            self._plugin_nodes.append((node, key))
            expand.append((node, key, bool(item.get("expanded"))))
        return node

    def _data(self, item):
        """``(kind, chunk, payload)`` of a node; for an item of a plugin the payload is the name of
        the plugin and the item's dict."""
        data = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if data and data[0] == "plugin":
            return ("plugin", data[1], self._plugin_items[data[2]])
        return data

    @staticmethod
    def _mosaics_item(document):
        """"Prodotti uniti (n)" at the level of the document (:mod:`..engine.mosaic`), a child for each merged
        orthophoto or DEM with its chunks; one to merge again (a chunk moved, rebuilt or gone) marked "da rifare".
        Double click: shown in the 2D view (a merged product) or the window *Ortofoto e DEM uniti* (the node)."""
        from ..engine import mosaic

        records = mosaic.mosaics_of(document)
        if not records:
            return None
        node = QTreeWidgetItem([tr("Prodotti uniti  ({0})", len(records))])
        node.setIcon(0, icon("merge"))
        node.setData(0, Qt.ItemDataRole.UserRole, ("mosaics", None, None))
        node.setToolTip(0, tr("Ortofoto e DEM di più chunk uniti in uno. Doppio clic: Ortofoto e DEM uniti"))
        for rec in records:
            mid = str(rec.get("id"))
            labels = rec.get("labels") or {}
            names = ", ".join(str(labels.get(str(k), k)) for k in rec.get("chunks") or [])
            try:
                stale = mosaic.is_stale(document, rec)
            except Exception:  # a broken record: said as one to make again
                stale = ["?"]
            res = rec.get("resolution")
            text = tr("{0}  ({1}; {2} cm)", rec.get("name", mid), names, number(float(res) * 100, 1)) if res else \
                tr("{0}  ({1})", rec.get("name", mid), names)
            if stale:
                text += tr("  -  da rifare")
            it = QTreeWidgetItem([text])
            it.setIcon(0, icon("warning") if stale else icon("dem" if rec.get("product") == "dem" else "orthomosaic"))
            it.setData(0, Qt.ItemDataRole.UserRole, ("mosaic", None, mid))
            tip = tr("Doppio clic per vederlo nella vista 2D; tasto destro: mostra, apri la cartella, rimuovi")
            if stale:
                it.setForeground(0, QColor(PALETTE["red"]))
                tip = tr("Da rifare: {0} spostati, ricostruiti o tolti dopo l'unione", ", ".join(stale)) + "\n" + tip
            it.setToolTip(0, tip)
            node.addChild(it)
        return node

    @staticmethod
    def _web_site_item(document):
        """"Sito web" at the level of the document when the project has built one (:func:`..io.site.record_site`):
        its time and size, marked "da rifare" when a product it holds was built again or changed since. Double click:
        the pane *Pubblica sul web*."""
        from ..io import site

        record = site.site_record(document)
        if record is None:
            return None
        try:
            stale = site.site_stale(document, record)
        except Exception:  # a broken record: said as one to build again
            stale = ["?"]
        size = number(int(record.get("size") or 0) / 1e6, 1)
        text = tr("Sito web  ({0} MB; {1})", size, site.site_folder(document, record).name)
        if stale:
            text += tr("  -  da rifare")
        it = QTreeWidgetItem([text])
        it.setIcon(0, icon("warning") if stale else icon("web"))
        it.setData(0, Qt.ItemDataRole.UserRole, ("web_site", None, None))
        tip = tr("Costruito il {0} in {1}", str(record.get("when") or "?").replace("T", " "),
                 site.site_folder(document, record))
        if record.get("frame") == "crs":
            tip += "\n" + tr("Contiene le coordinate vere del rilievo")
        published = record.get("published") if isinstance(record.get("published"), dict) else None
        if published and published.get("address"):
            it.setText(0, text + "  -  " + str(published["address"]).split("://", 1)[-1])
            tip += "\n" + tr("Pubblicato il {0} su {1}", str(published.get("when") or "?").replace("T", " "),
                             published["address"])
        if stale:
            it.setForeground(0, QColor(PALETTE["red"]))
            names = ", ".join(tr("pagina iniziale") if x == "page" else x for x in stale)
            tip = tr("Da rifare: cambiati dopo il sito {0}", names) + "\n" + tip
        it.setToolTip(0, tip + "\n" + tr("Doppio clic: Pubblica sul web"))
        return it

    @staticmethod
    def _water_item(ch):
        """"Acqua: livello z, n" when the chunk has a water level (:func:`..engine.water.level_of`: in the world of the
        chunk now); double click: the window of the water."""
        if not isinstance((ch.meta or {}).get("water"), dict):
            return None
        from ..engine import water

        try:
            lv = water.level_of(ch)
        except Exception:  # a broken record: not in the tree
            return None
        if lv is None:
            return None
        it = QTreeWidgetItem([tr("Acqua: livello {0} m, n {1}", number(lv["level"], 3), number(lv["n"], 2))])
        it.setIcon(0, icon("water"))
        it.setData(0, Qt.ItemDataRole.UserRole, ("water", ch, None))
        tip = tr("Dal bordo dell'acqua") if lv["source"] == "edge" else tr("A mano")
        if (ch.meta.get("dense") or {}).get("refraction"):
            tip += "\n" + tr("Nuvola densa corretta per la rifrazione")
        it.setToolTip(0, tip + "\n" + tr("Doppio clic: Livello dell'acqua e rifrazione"))
        return it

    # ---------------------------------------------------------------- chunks dragged into groups
    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt's name
        from . import chunk_groups

        if event.source() is self and chunk_groups.dragged_chunks(self):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802 - Qt's name
        from . import chunk_groups

        if event.source() is self and chunk_groups.dragged_chunks(self) and \
                chunk_groups.drop_target(self, event) is not False:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt's name
        """Never a move of the nodes by Qt: the window puts the chunks into the group and fills the tree again."""
        from . import chunk_groups

        target = chunk_groups.drop_target(self, event) if event.source() is self else False
        keys = [c.key for c in chunk_groups.dragged_chunks(self)]
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        if target is not False and keys:
            self.chunks_dropped.emit(keys, target[0], target[1] if target[1] not in keys else None)

    def _double(self, item, _col) -> None:
        data = self._data(item)
        if data:
            self.activated_item.emit(*data)

    def _context(self, pos) -> None:
        data = self._data(self.itemAt(pos))
        if data:
            self.context_requested.emit(*data, self.viewport().mapToGlobal(pos))


def read_thumbnail(path: str, width: int = 150) -> QImage:
    """Small image of a photo: the preview the camera stores in the EXIF (a few milliseconds,
    also for a large drone photo on a slow disk), else the photo decoded at 1/8 of its size.
    Safe in a worker thread (QImage, not QPixmap); a null image when the file cannot be read."""
    import io

    import numpy as np

    try:
        from PIL import ExifTags, Image

        with Image.open(path) as im:
            ifd1 = im.getexif().get_ifd(ExifTags.IFD.IFD1)
            raw = im.info.get("exif", b"")
        off, n = ifd1.get(0x0201), ifd1.get(0x0202)  # JPEGInterchangeFormat(Length)
        if off and n and raw[:6] == b"Exif\x00\x00":
            with Image.open(io.BytesIO(raw[6 + off:6 + off + n])) as th:
                return to_qimage(np.asarray(th.convert("RGB")))
    except Exception:
        pass
    import cv2

    img = cv2.imread(path, cv2.IMREAD_REDUCED_COLOR_8 | cv2.IMREAD_IGNORE_ORIENTATION)
    if img is None:
        return QImage()
    f = width / max(img.shape[1], 1)
    img = cv2.resize(img, (width, max(1, int(img.shape[0] * f))), interpolation=cv2.INTER_AREA)
    return to_qimage(img[:, :, ::-1])


class _ThumbLoader(QThread):
    """Reads the thumbnails of a list of photos in the background."""

    loaded = Signal(int, str, QImage)  # generation, path, image (null: unreadable)

    def __init__(self, generation: int, paths: list[str], parent=None):
        super().__init__(parent)
        self.generation, self.paths = generation, paths

    def run(self) -> None:
        for path in self.paths:
            if self.isInterruptionRequested():
                return
            try:
                img = read_thumbnail(path)
            except Exception:
                img = QImage()
            self.loaded.emit(self.generation, path, img)


class PhotosPane(QListWidget):
    """Thumbnails of the active chunk's photos (double click opens the photo). They are read in
    the background (hundreds of drone photos took minutes, with the window frozen)."""

    open_camera = Signal(object)
    thumbs_progress = Signal(int, int)  # read, total
    filter_changed = Signal(str)  # what the photos shown are ("" = every photo)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(QSize(150, 112))
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setSpacing(6)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.itemDoubleClicked.connect(lambda it: self.open_camera.emit(it.data(Qt.ItemDataRole.UserRole)))
        self._cache: dict[str, QPixmap] = {}
        self._items: dict[str, list[QListWidgetItem]] = {}
        self._generation = 0
        self._loader: _ThumbLoader | None = None
        self._stale: list[_ThumbLoader] = []
        self._done = self._total = 0
        self.chunk = None
        self._flags: dict[int, tuple[int, int, list]] = {}  # camera key -> (measured, estimated, labels)
        self._filter: set | None = None
        self.filter_title = ""
        self.focus = None  # the marker (or internal point) the filtered photos are about
        self._missing: set[str] = set()  # paths of the photos whose file is missing or empty

    @staticmethod
    def _placeholder(broken: bool = False) -> QPixmap:
        pm = QPixmap(150, 112)
        pm.fill(QColor("#6b5050" if broken else "#555"))
        return pm

    @staticmethod
    def _icon(pm: QPixmap, aligned: bool, flags: tuple = (0, 0), enabled: bool = True) -> QIcon:
        """The thumbnail with the aligned badge and, at the bottom, the markers on the photo:
        green = measured, blue = estimated and to be confirmed (as Metashape's flags). A disabled
        photo: the thumbnail veiled in grey and a grey badge with a bar."""
        out = QPixmap(pm)
        p = QPainter(out)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not enabled:
            p.fillRect(out.rect(), QColor(128, 128, 128, 150))
        col = QColor("#7a7a7a" if not enabled else PALETTE["green"] if aligned else PALETTE["red"])
        p.setBrush(QBrush(col))
        p.setPen(QColor("white"))
        p.drawEllipse(5, 5, 18, 18)
        f = p.font()
        f.setBold(True)
        f.setPointSize(11)
        p.setFont(f)
        p.drawText(5, 5, 18, 18, Qt.AlignmentFlag.AlignCenter, "–" if not enabled else "✓" if aligned else "✕")
        x = 5
        for count, colour in ((flags[0], "#30a050"), (flags[1], "#2f7fd8")):
            if count:
                text = f"⚑ {count}"
                w = 14 + 8 * len(str(count))
                p.setBrush(QBrush(QColor(colour)))
                p.setPen(QColor("white"))
                p.drawRoundedRect(x, out.height() - 23, w, 18, 4, 4)
                p.drawText(x, out.height() - 23, w, 18, Qt.AlignmentFlag.AlignCenter, text)
                x += w + 4
        p.end()
        return QIcon(out)

    def _marker_flags(self) -> dict:
        flags: dict[int, list] = {}
        for m in getattr(self.chunk, "markers", None) or []:
            for k, pr in m.projections.items():
                f = flags.setdefault(k, [0, 0, []])
                f[0 if pr.measured else 1] += 1
                f[2].append(m.label + ("" if pr.measured else tr(" (da confermare)")))
        return {k: tuple(v) for k, v in flags.items()}

    @staticmethod
    def _missing_paths(cams) -> set[str]:
        """The photos whose file is not in its folder: each folder listed once (:class:`..core.paths.Folders`), no
        photo looked at on its own - on the interface thread, at every refresh of the pane. Empty files (kept online
        only) are found by the thumbnail reader, in the background."""
        from ..core.paths import Folders

        folders = Folders()
        out = set()
        for c in cams:
            try:
                if not folders.exists(c.path):
                    out.add(c.path)
            except (TypeError, ValueError):
                out.add(c.path)
        return out

    def _mark_missing(self, it, cam) -> None:
        """The name of a photo that cannot be found in red (its tooltip says where it was looked for)."""
        missing = cam.path in self._missing
        it.setForeground(QBrush(QColor(PALETTE["red"])) if missing else QBrush())

    def _tooltip(self, cam) -> str:
        f = self._flags.get(getattr(cam, "key", None))
        if cam.path in self._missing:
            text = tr("Foto mancante o non leggibile (file vuoto), cercata in:\n{0}\n(Cambia percorso... nel menu "
                      "del tasto destro)", cam.path)
            return text + (f"\nMarker: {', '.join(f[2])}" if f and f[2] else "")
        text = f"{cam.path}\n{'allineata' if cam.aligned else 'non allineata'}"
        if not getattr(cam, "enabled", True):
            text += tr(" (disattivata: le prossime elaborazioni la lasciano fuori)")
        meta = getattr(cam, "meta", None) or {}
        if meta.get("panorama"):
            text += tr("\nFaccia «{0}» della foto 360° {1}", meta.get('face'), meta['panorama'])
        if meta.get("precision"):
            text += tr("\nPrecisione della posizione X/Y/Z: {0} mm", _precision(meta['precision']))
        q = meta.get("quality")
        if q is not None:
            text += decimal_comma(tr("\nQualità dell'immagine {0:.2f}", q)) + (tr(" (sfocata)") if q < 0.5 else "")
        return text + (f"\nMarker: {', '.join(f[2])}" if f and f[2] else "")

    def update_flags(self) -> None:
        """Draw again the marker badges (after markers were placed, moved or removed)."""
        self._flags = self._marker_flags()
        for i in range(self.count()):
            it = self.item(i)
            cam = it.data(Qt.ItemDataRole.UserRole)
            pm = self._cache.get(cam.path)
            f = self._flags.get(getattr(cam, "key", None), (0, 0, []))
            it.setIcon(self._icon(pm if pm is not None else self._placeholder(), cam.aligned, f[:2],
                                  getattr(cam, "enabled", True)))
            it.setToolTip(self._tooltip(cam))

    def set_filter(self, keys=None, title: str = "", focus=None) -> int:
        """Show only the photos with these camera keys (None: every photo), as Metashape's
        *Filter Photos*; ``focus`` (a marker or an internal point) is what opening them centres
        on. Returns how many photos are shown."""
        self._filter = None if keys is None else set(keys)
        self.filter_title, self.focus = (title, focus) if keys is not None else ("", None)
        shown = 0
        for i in range(self.count()):
            it = self.item(i)
            hide = self._filter is not None and getattr(it.data(Qt.ItemDataRole.UserRole), "key",
                                                        None) not in self._filter
            it.setHidden(hide)
            shown += not hide
        self.filter_changed.emit(self.filter_title)
        return shown

    def visible_cameras(self) -> list:
        """The cameras of the photos shown, in their order (the list Page Up/Down goes through)."""
        return [self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count()) if not self.item(i).isHidden()]

    def select_camera(self, camera) -> None:
        for i in range(self.count()):
            it = self.item(i)
            if it.data(Qt.ItemDataRole.UserRole) is camera:
                self.setCurrentItem(it)
                self.scrollToItem(it)
                return

    def set_chunk(self, chunk) -> None:
        self.stop()
        self._generation += 1
        self.chunk = chunk
        self.clear()
        self._items = {}
        self._filter, self.filter_title, self.focus = None, "", None
        if chunk is None:
            self.filter_changed.emit("")
            return
        todo = []
        self._flags = self._marker_flags()
        self._missing = self._missing_paths(chunk.cameras)
        for cam in chunk.cameras:
            pm = self._cache.get(cam.path)
            f = self._flags.get(getattr(cam, "key", None), (0, 0, []))
            it = QListWidgetItem(self._icon(pm if pm is not None else self._placeholder(), cam.aligned, f[:2],
                                            getattr(cam, "enabled", True)),
                                 cam.label)
            it.setData(Qt.ItemDataRole.UserRole, cam)
            it.setToolTip(self._tooltip(cam))
            self._mark_missing(it, cam)
            self.addItem(it)
            self._items.setdefault(cam.path, []).append(it)
            if pm is None and cam.path not in todo:
                todo.append(cam.path)
        self.filter_changed.emit("")  # once the photos are in: the panel counts them
        self._done, self._total = 0, len(todo)
        if todo:
            self._loader = _ThumbLoader(self._generation, todo, self)
            self._loader.loaded.connect(self._loaded)
            self._loader.start()

    def _loaded(self, generation: int, path: str, img: QImage) -> None:
        if generation != self._generation:
            return
        if img.isNull():
            pm = self._placeholder(broken=True)
        else:
            pm = QPixmap.fromImage(img.scaledToWidth(150, Qt.TransformationMode.SmoothTransformation)
                                   if img.width() != 150 else img)
        self._cache[path] = pm
        for it in self._items.get(path, []):
            cam = it.data(Qt.ItemDataRole.UserRole)
            it.setIcon(self._icon(pm, cam.aligned, self._flags.get(getattr(cam, "key", None), (0, 0, []))[:2],
                                  getattr(cam, "enabled", True)))
            if img.isNull() and cam.path not in self._missing:
                it.setToolTip(tr("{0}\nfoto non leggibile (file vuoto o mancante)", cam.path))
        self._done += 1
        self.thumbs_progress.emit(self._done, self._total)

    def stop(self) -> None:
        """Stop reading thumbnails (another chunk, the window closing)."""
        if self._loader is not None:
            self._loader.requestInterruption()
            if not self._loader.wait(3000):  # a photo on a slow disk: let it finish on its own
                self._stale.append(self._loader)
            self._loader = None
        self._stale = [t for t in self._stale if t.isRunning()]

    def selected_cameras(self) -> list:
        return [it.data(Qt.ItemDataRole.UserRole) for it in self.selectedItems()]


class PhotosPanel(QWidget):
    """The thumbnails with a bar: the filter in use (by marker, point or area, as Metashape's
    *Filter Photos*), *Mostra tutte*, *Foto con marker* and the previous/next photo."""

    step = Signal(int)  # -1 previous photo of the list, +1 next
    with_markers = Signal()

    def __init__(self, pane: PhotosPane, parent=None):
        super().__init__(parent)
        self.pane = pane
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        bar = FlowLayout()
        self.label = QLabel(tr("Tutte le foto"))
        self.b_all = _tool("photos", tr("Mostra tutte"), tr("Togli il filtro: tutte le foto del chunk"))
        self.b_markers = _tool("marker", tr("Foto con marker"), tr("Solo le foto con almeno un marker (bandierina "
                                                                   "verde: misurato, blu: da confermare)"))
        self.b_prev = _tool("previous", tr("Precedente"), tr("Apri la foto precedente dell'elenco (Pagina su nella "
                                                             "foto)"))
        self.b_next = _tool("next", tr("Successiva"),
                            tr("Apri la foto successiva dell'elenco (Pagina giù nella foto)"))
        for w in (self.label, self.b_all, self.b_markers, self.b_prev, self.b_next):
            bar.addWidget(w)
        lay.addLayout(bar)
        lay.addWidget(pane, 1)
        self.b_all.clicked.connect(lambda: pane.set_filter(None))
        self.b_markers.clicked.connect(self.with_markers)
        self.b_prev.clicked.connect(lambda: self.step.emit(-1))
        self.b_next.clicked.connect(lambda: self.step.emit(1))
        pane.filter_changed.connect(self._filter_changed)
        self._filter_changed("")

    def _filter_changed(self, title: str) -> None:
        n = len(self.pane.visible_cameras())
        self.label.setText(tr("<b>{0}</b> ({1} foto)", title, n) if title else tr("Tutte le foto ({0})", n))
        self.b_all.setEnabled(bool(title))


def _fmt(v, nd=4) -> str:
    return "" if v is None else f"{v:.{nd}f}"


class ReferencePane(QWidget):
    """Markers (GCP / check points) with coordinates and errors, scale bars, camera references.

    Scale bars as in Metashape: select two markers, right click *Crea barra di scala*, type the
    distance; *Aggiorna* scales the survey (in local coordinates without control points) and
    shows the error of every bar. A check bar only measures."""

    import_requested = Signal()
    update_requested = Signal()
    by_flight_requested = Signal(bool)  # the tick "Quota GPS per volo": georeference again with the option
    optimize_requested = Signal()
    changed = Signal()
    scalebar_requested = Signal(object)  # keys of the markers chosen (0, 1 or 2)
    filter_photos_requested = Signal(object)  # keys of the markers whose photos are to be shown
    refine_requested = Signal(object)  # keys of the markers whose blue flags are to be looked for (none: all)
    precision_requested = Signal()
    merge_requested = Signal(object)  # keys of the markers to make one
    move3d_requested = Signal(int)  # key of the marker to place again in the 3D view
    remove_requested = Signal(object)  # keys of the markers to delete
    scalebar_import_requested = Signal()
    stakes_requested = Signal()

    BAR_COLS = ["Usa", "Barra", "Marker A", "Marker B", "Distanza (m)", "Accur. (m)", "Check", "Stimata (m)",
                "Errore (m)"]

    COLS = ["Usa", "Marker", "Check", "X / Est", "Y / Nord", "Z", "Accur. (m)", "Errore (m)", "dX", "dY", "dZ",
            "Proiez.", "Errore (px)", "Precisione X/Y/Z (mm)"]

    FLIGHT_COLS = ["Volo", "Inizio", "Foto", "dX medio", "dY medio", "dZ medio", "Dev. st. X/Y/Z", "RMSE (m)",
                   "Offset Z (m)"]

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        bar = FlowLayout()
        self.b_import = _tool("reference", tr("Importa CSV..."), tr("Importa le coordinate dei marker"))
        self.b_update = _tool("georef", tr("Aggiorna"), tr("Ricalcola la georeferenziazione"))
        self.b_opt = _tool("optimize", tr("Ottimizza camere"), tr("Bundle adjustment con i riferimenti"))
        self.b_bar = _tool("scalebar", tr("Barra di scala..."), tr("Distanza nota tra due marker: scala il rilievo "
                                                                   "(anche in coordinate locali, come per gli "
                                                                   "oggetti)"))
        self.b_bar_import = _tool("scalebar", tr("Importa barre..."), tr("Barre di scala da un CSV (marker A, marker "
                                                                         "B, distanza in metri)"))
        self.b_est = _tool("markers", tr("Coordinate stimate"), tr("X, Y, Z dei marker stimate dal rilievo "
                                                                   "(triangolate dalle foto o, con una foto sola, "
                                                                   "sulla superficie) al posto di quelle di "
                                                                   "riferimento, come 'View Estimated' di Metashape"))
        self.b_est.setCheckable(True)
        self._est_chosen = False  # chosen by hand: no longer follows the project
        self.b_est.toggled.connect(self._estimated_toggled)
        self.b_prec = _tool("precision", tr("Precisione"), tr("Precisione di camere, marker e punti di legame dalla "
                                                              "covarianza del bundle adjustment, e mappa della "
                                                              "precisione del DEM"))
        bar.addWidget(self.b_import)
        bar.addWidget(self.b_update)
        bar.addWidget(self.b_opt)
        bar.addWidget(self.b_prec)
        bar.addWidget(self.b_bar)
        bar.addWidget(self.b_bar_import)
        bar.addWidget(self.b_est)
        self.b_stakes = _tool("markers", tr("Cerca picchetti..."), tr("Picchetti e capisaldi cercati sull'ortofoto e "
                                                                      "sulle foto vicino a punti di coordinate note: "
                                                                      "proposte da accettare come legami a "
                                                                      "coordinate note"))
        bar.addWidget(self.b_stakes)
        self.c_by_flight = QCheckBox(tr("Quota GPS per volo"))
        self.c_by_flight.setToolTip(tr(
            "La georeferenziazione sul GPS delle foto stima un offset verticale per ogni volo (foto a più di 90 s "
            "l'una dall'altra iniziano un nuovo volo; il volo più grande fa da riferimento). Serve quando un drone "
            "riparte con la quota relativa a ogni batteria: un volo intero sta metri sopra o sotto gli altri. Con "
            "1-2 punti di controllo insieme al GPS ogni volo è libero e le quote le danno loro; con 3 o più punti di "
            "controllo sono loro a collocare il rilievo e gli offset sono solo misurati. Un volo qui è separato da "
            "una pausa di oltre 90 s (non i 20 minuti della tabella di qualità GNSS). Se i voli non determinano gli "
            "offset (una linea per batteria) resta il fit semplice e il riepilogo lo dice"))
        self.c_by_flight.toggled.connect(self._by_flight_toggled)
        bar.addWidget(self.c_by_flight)
        lay.addLayout(bar)
        self.b_stakes.clicked.connect(self.stakes_requested)
        self.b_import.clicked.connect(self.import_requested)
        self.b_update.clicked.connect(self.update_requested)
        self.b_opt.clicked.connect(self.optimize_requested)
        self.b_prec.clicked.connect(self.precision_requested)
        self.b_bar.clicked.connect(lambda: self.scalebar_requested.emit(self.selected_markers()))
        self.b_bar_import.clicked.connect(self.scalebar_import_requested)
        self.crs_label = QLabel("")
        self.crs_label.setWordWrap(True)
        lay.addWidget(self.crs_label)
        split = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.itemChanged.connect(self._edited)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._marker_menu)
        split.addWidget(self.table)
        self.bars = QTableWidget(0, len(self.BAR_COLS))
        self.bars.setHorizontalHeaderLabels(self.BAR_COLS)
        self.bars.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.bars.setAlternatingRowColors(True)
        self.bars.verticalHeader().setVisible(False)
        self.bars.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.bars.itemChanged.connect(self._bar_edited)
        self.bars.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.bars.customContextMenuRequested.connect(self._bar_menu)
        split.addWidget(self.bars)
        self.cams = QTableWidget(0, 12)
        self.cams.setHorizontalHeaderLabels(["Camera", tr("Allineata"), "X", "Y", "Z", tr("Rif. X"), tr("Rif. Y"),
                                             tr("Rif. Z"), tr("Errore (m)"), tr("Precisione X/Y/Z (mm)"), tr("Volo"),
                                             tr("Offset Z (m)")])
        self.cams.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.cams.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.cams.setAlternatingRowColors(True)
        self.cams.verticalHeader().setVisible(False)
        self.cams.itemChanged.connect(self._camera_edited)
        self.cams.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.cams.customContextMenuRequested.connect(self._camera_menu)
        split.addWidget(self.cams)
        self.flights = QTableWidget(0, len(self.FLIGHT_COLS))
        self.flights.setHorizontalHeaderLabels([tr(c) for c in self.FLIGHT_COLS])
        self.flights.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.flights.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.flights.setAlternatingRowColors(True)
        self.flights.verticalHeader().setVisible(False)
        self.flights.setToolTip(tr("Errore del GPS delle foto per volo (stimata - riferimento): media, deviazione "
                                   "standard e RMSE; un volo inizia dopo una pausa di oltre 90 s tra due foto"))
        self.flights.setVisible(False)
        split.addWidget(self.flights)
        lay.addWidget(split, 1)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.chunk = None
        self._filling = False
        self.last_report: dict | None = None

    def set_chunk(self, chunk, report: dict | None = None) -> None:
        """The tables of ``chunk``: emptied first, filled with new items, without repainting and without their
        signals (itemChanged is how an edit by hand is read: nothing of it runs while they are filled)."""
        tables = (self.table, self.cams, self.bars, self.flights)
        blocked = [t.blockSignals(True) for t in tables]
        for t in tables:
            t.setUpdatesEnabled(False)
        try:
            self._fill(chunk, report)
        finally:
            for t, was in zip(tables, blocked):
                t.setUpdatesEnabled(True)
                t.blockSignals(was)
            self._filling = False

    def _fill(self, chunk, report: dict | None = None) -> None:
        from ..markers import gcp

        self.chunk = chunk
        if report is not None:
            self.last_report = report
        self._filling = True
        self.table.setRowCount(0)
        self.cams.setRowCount(0)
        self.bars.setRowCount(0)
        self.flights.setRowCount(0)
        self.flights.setVisible(False)
        if chunk is None:
            self._filling = False
            return
        self.crs_label.setText(tr("Sistema di riferimento: <b>{0}</b>  -  scala {1:.6g}", chunk.crs, chunk.scale))
        try:
            errs = {e["label"]: e for e in gcp.marker_errors(chunk)}
        except Exception:  # a damaged marker must not leave the pane empty: the rows without their errors
            logging.getLogger("pyarchinit_photogrammetry").exception("errors of the markers")
            errs = {}
        if not self._est_chosen:  # no reference coordinates: the estimated ones are what there is to see
            self.b_est.blockSignals(True)
            self.b_est.setChecked(not any(m.reference.location for m in chunk.markers)
                                  and any(m.position is not None for m in chunk.markers))
            self.b_est.blockSignals(False)
        estimated = self.b_est.isChecked()
        precision = (chunk.meta.get("precision") or {}).get("markers", {})
        names = ["X stimata", "Y stimata", "Z stimata"] if estimated else ["X / Est", "Y / Nord", "Z"]
        for c, name in enumerate(names, 3):
            self.table.setHorizontalHeaderItem(c, QTableWidgetItem(tr(name)))
        self.table.setRowCount(len(chunk.markers))
        one_photo = 0
        for r, m in enumerate(chunk.markers):
            e = errs.get(m.label, {})
            loc = m.reference.location or [None, None, None]
            if estimated:
                loc = chunk.to_world(m.position[None])[0] if m.position is not None else [None, None, None]
            views = gcp.views_of(chunk, m)
            one_photo += views == 1
            todo = gcp.views_of(chunk, m, estimated=True)
            how = (tr("triangolato da {0} foto", views) if views >= 2 else
                   tr("su una foto sola: posizione dove il suo raggio incontra la superficie (nuvola densa o "
                      "punti di legame); mettilo su una seconda foto per triangolarlo") if views == 1 else
                   tr("messo sul modello, sulla nuvola o sull'ortofoto") if m.position is not None else
                   tr("non ancora posizionato: tasto destro su una foto, oppure strumento Marker sul modello o "
                      "sull'ortofoto"))
            if todo:
                how += (tr("; +{0}: bandierine blu da confermare in altrettante foto (tasto destro > Filtra le foto, "
                           "poi trascinale sul punto esatto)", todo))
            acc = m.reference.accuracy[0] if m.reference.accuracy else None
            use = QTableWidgetItem()
            use.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            use.setCheckState(Qt.CheckState.Checked if m.reference.enabled else Qt.CheckState.Unchecked)
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Checked if m.checkpoint else Qt.CheckState.Unchecked)
            label = QTableWidgetItem(m.label)
            label.setIcon(icon("checkpoint" if m.checkpoint else ("gcp" if m.reference.location else "marker")))
            vals = [use, label, chk] + [QTableWidgetItem(_fmt(v)) for v in loc] + [
                QTableWidgetItem(_fmt(acc, 4)), QTableWidgetItem(_fmt(e.get("error"), 4)),
                QTableWidgetItem(_fmt(e.get("dx"), 4)), QTableWidgetItem(_fmt(e.get("dy"), 4)),
                QTableWidgetItem(_fmt(e.get("dz"), 4)),
                QTableWidgetItem(f"{e.get('projections', '')}" + (f" (+{e['estimated']})" if e.get("estimated") else "")),
                QTableWidgetItem(_fmt(e.get("pixel_error"), 2)),
                QTableWidgetItem(_precision(precision.get(str(m.key))))]
            for c, it in enumerate(vals):
                if c == 13 and precision.get(str(m.key)):
                    it.setToolTip(tr("Precisione stimata della posizione dalle foto (deviazione standard): misura "
                                     "nelle "
                                     "foto, incertezza delle camere e dei riferimenti"))
                if c in (1, 7, 8, 9, 10, 11, 12, 13) or (estimated and c in (3, 4, 5)):
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if estimated and c in (3, 4, 5):
                    it.setForeground(QColor(PALETTE["grey"]))
                    font = it.font()
                    font.setItalic(True)
                    it.setFont(font)
                    it.setToolTip(tr("Coordinata stimata: {0}", how))
                if c in (1, 11):
                    it.setToolTip(how)
                if c == 1 and e.get("type") == "orientation":
                    it.setForeground(QColor(PALETTE["grey"]))
                    it.setToolTip(tr("Orientamento, non usato: i punti di controllo (o le posizioni delle foto) collocano "
                                     "il rilievo; le coordinate del marker sono nel sistema orientato a mano"))
                if c == 7 and e.get("error") is not None and e["error"] > 0.02:
                    it.setForeground(QColor(PALETTE["red"]))
                self.table.setItem(r, c, it)
        bar_errors = {e["label"]: e for e in gcp.scalebar_errors(chunk)}
        self.bars.setRowCount(len(chunk.scalebars))
        for r, sb in enumerate(chunk.scalebars):
            e = bar_errors.get(sb.label, {})
            use = QTableWidgetItem()
            use.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            use.setCheckState(Qt.CheckState.Checked if sb.enabled else Qt.CheckState.Unchecked)
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            chk.setCheckState(Qt.CheckState.Checked if sb.checkpoint else Qt.CheckState.Unchecked)
            label = QTableWidgetItem(sb.label)
            label.setIcon(icon("scalebar"))
            vals = [use, label, QTableWidgetItem(e.get("marker_a", "")), QTableWidgetItem(e.get("marker_b", "")),
                    QTableWidgetItem(_fmt(sb.distance, 4)), QTableWidgetItem(_fmt(sb.accuracy, 4)), chk,
                    QTableWidgetItem(_fmt(e.get("estimated"), 4)), QTableWidgetItem(_fmt(e.get("error"), 4))]
            for c, it in enumerate(vals):
                if c in (1, 2, 3, 7, 8):
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if c == 8 and e.get("error") is not None and abs(e["error"]) > max(3 * sb.accuracy, 0.005):
                    it.setForeground(QColor(PALETTE["red"]))
                self.bars.setItem(r, c, it)
        self.cams.setRowCount(len(chunk.cameras))
        import numpy as np

        from ..markers.gcp import camera_reference_errors

        from ..markers import flights as flights_mod

        try:  # the GPS of the photos in the chunk CRS, as the georeferencing uses it
            cam_refs = camera_reference_errors(chunk)
        except Exception:  # an unknown CRS: the references as they were read
            cam_refs = {}
        groups = flights_mod.flight_groups(chunk.cameras)
        for r, cam in enumerate(chunk.cameras):
            c = chunk.to_world(cam.center) if cam.aligned else [None] * 3
            entry = cam_refs.get(cam.key, {})
            ref = entry.get("reference")
            ref = ref if ref is not None else (cam.reference.location or [None, None, None])
            row = [cam.label, tr("sì") if cam.aligned else tr("no"), _fmt(c[0], 3), _fmt(c[1], 3), _fmt(c[2], 3),
                   _fmt(ref[0], 3), _fmt(ref[1], 3), _fmt(ref[2], 3), _fmt(entry.get("error"), 3),
                   _precision(cam.meta.get("precision")),
                   str(groups[cam.key]) if groups.get(cam.key) else tr("senza ora"), _fmt(entry.get("offset"), 3)]
            for k, v in enumerate(row):
                it = QTableWidgetItem(v)
                if k == 0:
                    it.setIcon(icon("camera_ok" if cam.aligned else "camera_bad"))
                    if cam.reference.location:  # ticked: the position of the photo counts
                        it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                        it.setCheckState(Qt.CheckState.Checked if cam.reference.enabled else Qt.CheckState.Unchecked)
                        it.setToolTip(tr("Con la spunta la posizione della foto (GPS, GNSS) conta nella "
                                         "georeferenziazione e nell'ottimizzazione"))
                if k == 8 and entry.get("offset") is not None:
                    it.setToolTip(tr("Errore dopo l'offset di quota del suo volo ({0} m)", _fmt(entry["offset"], 2)))
                self.cams.setItem(r, k, it)
        self._fill_flights(chunk, cam_refs, groups)
        rep = self.last_report or {}
        parts = []
        cam_errors = [e["delta"] for e in cam_refs.values() if "delta" in e]
        if cam_errors:  # as the total error of the cameras in Metashape
            d = np.asarray(cam_errors)
            parts.append(tr("Camere (GPS): errore {0} m (X {1}, Y {2}, Z {3})", _fmt(float(np.sqrt((d ** 2).sum(1).mean())), 2),
                            _fmt(float(np.sqrt((d[:, 0] ** 2).mean())), 2), _fmt(float(np.sqrt((d[:, 1] ** 2).mean())), 2),
                            _fmt(float(np.sqrt((d[:, 2] ** 2).mean())), 2)))
        record = flights_mod.current(chunk)
        if record.get("by_flight_failed"):
            parts.append("<span style='color:%s'>%s</span>" % (PALETTE["red"], tr(
                "quota GPS per volo: offset non determinati ({0}), resta il fit semplice", record["by_flight_failed"])))
        elif record.get("offsets"):
            shifts = ", ".join(f"{f}: {float(o):+.2f}" for f, o in record["offsets"].items() if float(o) != 0.0)
            parts.append(tr("offset di quota per volo (m) {0}", shifts or "0")
                         + (tr(" (misurati: le quote le danno i punti di controllo)") if record.get("measured") else ""))
        if not record.get("by_flight"):
            off = record.get("suggest") or []
            if off:
                parts.append("<span style='color:%s'>%s</span>" % (PALETTE["red"], tr(
                    "quota GPS del volo {0} spostata rispetto agli altri: prova «Quota GPS per volo»",
                    ", ".join(map(str, off)))))
        for key, name in (("control_rmse", "RMSE controllo"), ("check_rmse", "RMSE check")):
            if rep.get(key) is not None:
                parts.append(f"{tr(name)}: <b>{rep[key] * 1000:.1f} mm</b>")
        for key, name in (("scalebar_control_rmse", "RMSE barre"), ("scalebar_check_rmse", "RMSE barre check")):
            if rep.get(key) is not None:
                parts.append(f"{tr(name)}: <b>{rep[key] * 1000:.1f} mm</b>")
        aside = [e["label"] for e in errs.values() if e.get("type") == "orientation"]
        if aside:
            parts.append(tr("orientamento a mano non usato ({0}): lo danno i punti di controllo", ", ".join(aside)))
        if rep.get("method") == "scalebars":
            parts.append(tr("scala dalle barre, coordinate locali"))
        elif str(rep.get("method", "")).endswith("+scalebars"):
            parts.append(tr("scala da riferimenti e barre insieme, pesati con l'accuratezza"))
        if one_photo:
            parts.append(tr("{0} marker su una foto sola: posizione sulla superficie, su una seconda foto vengono "
                            "triangolati", one_photo))
        prec = chunk.meta.get("precision") or {}
        if (prec.get("tie_points") or {}).get("median"):
            parts.append(tr("precisione dei punti di legame (mediana) {0} mm",
                            _precision(prec['tie_points']['median'])))
        self.summary.setText("  |  ".join(parts) if parts else tr("Importa i riferimenti o crea una barra di scala, "
                                                                  "poi premi Aggiorna."))
        self._filling = False

    def _fill_flights(self, chunk, cam_refs: dict, groups: dict) -> list[dict]:
        """The table of the GPS error per flight (shown with two groups of photos or more) and the tick of the
        option, which is offered with two flights or more among the photos with a position. Returns the rows."""
        from ..markers import flights as flights_mod

        try:
            rows = flights_mod.flight_errors(chunk, cam_refs)
        except Exception:  # an unknown CRS: nothing per flight
            rows = []
        self.c_by_flight.blockSignals(True)
        self.c_by_flight.setChecked(bool(chunk.meta.get(flights_mod.OPTION)))
        self.c_by_flight.blockSignals(False)
        positioned = [c.key for c in chunk.cameras if c.reference.location]
        self.c_by_flight.setEnabled(len(flights_mod.timed_flights(groups, positioned)) >= 2
                                    or self.c_by_flight.isChecked())
        self.flights.setVisible(len(rows) >= 2)
        if len(rows) < 2:
            return rows
        record = flights_mod.current(chunk)
        off = set(record.get("suggest") or []) if not record.get("by_flight") else set()
        self.flights.setRowCount(len(rows))
        for r, row in enumerate(rows):
            values = [str(row["flight"]) if row["flight"] != flights_mod.NO_TIME else tr("senza ora"),
                      row["start"] or "-", str(row["photos"]), *(_fmt(v, 2) for v in row["mean"]),
                      " / ".join(_fmt(v, 2) for v in row["sd"]), _fmt(row["rmse"], 2),
                      _fmt(row["offset"], 2) if row["offset"] is not None else "-"]
            for c, v in enumerate(values):
                it = QTableWidgetItem(v)
                if c == 5 and row["flight"] in off:
                    it.setForeground(QColor(PALETTE["red"]))
                    it.setToolTip(tr("La quota GPS di questo volo è spostata rispetto agli altri di più di 3 volte la "
                                     "dispersione dentro un volo (e di più di 1 m): prova «Quota GPS per volo»"))
                self.flights.setItem(r, c, it)
        return rows

    def _by_flight_toggled(self, on: bool) -> None:
        """An aligned chunk: the georeference asked again with the option (:attr:`by_flight_requested`), which the
        chunk keeps only when the fit succeeds (the window puts the tick back otherwise). A chunk not aligned yet: the
        choice kept at once, for its first georeference."""
        from ..markers import flights as flights_mod

        if self.chunk is None or self._filling:
            return
        if self.chunk.aligned_cameras:
            self.by_flight_requested.emit(bool(on))
            return
        if on:
            self.chunk.meta[flights_mod.OPTION] = True
        else:
            self.chunk.meta.pop(flights_mod.OPTION, None)
        self.changed.emit()

    def _estimated_toggled(self, _on: bool) -> None:
        self._est_chosen = True
        self.set_chunk(self.chunk)

    def selected_markers(self) -> list:
        """Keys of the markers whose rows are selected."""
        if self.chunk is None:
            return []
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.chunk.markers[r].key for r in rows if r < len(self.chunk.markers)]

    def _marker_menu(self, pos) -> None:
        from PySide6.QtWidgets import QMenu

        keys = self.selected_markers()
        menu = QMenu(self)
        names = [self.chunk.marker_by_key(k).label for k in keys] if self.chunk is not None else []
        a_bar = menu.addAction(tr("Crea barra di scala tra {0} e {1}...", names[0], names[1]) if len(keys) == 2
                               else tr("Crea barra di scala... (seleziona due marker)"))
        a_bar.setIcon(icon("scalebar"))
        a_photos = menu.addAction(icon("filter"), tr("Filtra le foto di {0}", ', '.join(names)) if names
                                  else tr("Filtra le foto... (seleziona uno o più marker)"))
        a_photos.setEnabled(bool(keys))
        a_refine = menu.addAction(icon("refine"), tr("Affina le bandierine blu di {0}", ', '.join(names)) if names
                                  else tr("Affina le bandierine blu di tutti i marker"))
        a_refine.setToolTip(tr("Cerca per correlazione, nelle foto, il punto di ogni posizione stimata"))
        menu.addSeparator()
        a_merge = menu.addAction(icon("merge"), tr("Unisci {0} in un marker", ', '.join(names)) if len(keys) >= 2
                                 else tr("Unisci i marker... (selezionane due o più)"))
        a_merge.setEnabled(len(keys) >= 2)
        a_remove = menu.addAction(icon("delete"), tr("Elimina {0}", ', '.join(names)) if names
                                  else tr("Elimina marker... (seleziona uno o più marker)"))
        a_remove.setEnabled(bool(keys))
        a_move = menu.addAction(icon("marker"), tr("Sposta {0} nella vista 3D", names[0]) if len(keys) == 1
                                else tr("Sposta nella vista 3D... (seleziona un marker)"))
        a_move.setEnabled(len(keys) == 1)
        from .table_export import add_excel_action

        add_excel_action(menu, self.table, "Marker")  # the same word in English
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is a_move:
            self.move3d_requested.emit(keys[0])
        elif chosen is a_merge:
            self.merge_requested.emit(keys)
        elif chosen is a_remove:
            self.remove_requested.emit(keys)
        if chosen is a_bar:
            self.scalebar_requested.emit(keys)
        elif chosen is a_photos:
            self.filter_photos_requested.emit(keys)
        elif chosen is a_refine:
            self.refine_requested.emit(keys)

    def _bar_menu(self, pos) -> None:
        from PySide6.QtWidgets import QMenu

        rows = sorted({i.row() for i in self.bars.selectedIndexes()})
        menu = QMenu(self)
        a_del = menu.addAction(icon("delete"), tr("Elimina {0} barre di scala", len(rows)) if len(rows) > 1
                               else tr("Elimina la barra di scala"))
        a_del.setEnabled(bool(rows))
        from .table_export import add_excel_action

        add_excel_action(menu, self.bars, tr("Barre di scala"))
        if menu.exec(self.bars.viewport().mapToGlobal(pos)) is a_del:
            self.delete_bars(rows)

    def delete_bars(self, rows) -> None:
        if self.chunk is None:
            return
        gone = [self.chunk.scalebars[r].key for r in rows if r < len(self.chunk.scalebars)]
        self.chunk.scalebars = [sb for sb in self.chunk.scalebars if sb.key not in gone]
        self.set_chunk(self.chunk)
        self.changed.emit()

    def _bar_edited(self, item) -> None:
        from PySide6.QtCore import QTimer

        if self._filling or self.chunk is None:
            return
        r, c = item.row(), item.column()
        if r >= len(self.chunk.scalebars):
            return
        sb = self.chunk.scalebars[r]
        refill = lambda: QTimer.singleShot(0, lambda: self.set_chunk(self.chunk))  # noqa: E731
        if c == 0:
            sb.enabled = item.checkState() == Qt.CheckState.Checked
        elif c == 6:
            sb.checkpoint = item.checkState() == Qt.CheckState.Checked
        elif c in (4, 5):
            try:
                v = float(item.text().replace(",", "."))
            except ValueError:
                v = 0.0
            if v <= 0:  # not a length: the value of the bar comes back
                refill()
                return
            if c == 4:
                sb.distance = v
            else:
                sb.accuracy = v
        else:
            return
        refill()  # the error of the bar with its new distance
        self.changed.emit()

    def _camera_edited(self, item) -> None:
        """A camera's tick: its reference (the position of the photo) counts or not."""
        if self._filling or self.chunk is None or item.column() != 0 or item.row() >= len(self.chunk.cameras):
            return
        cam = self.chunk.cameras[item.row()]
        on = item.checkState() == Qt.CheckState.Checked
        if cam.reference.location and cam.reference.enabled != on:
            cam.reference.enabled = on
            self.changed.emit()

    def camera_menu(self):
        """The right click on the cameras: the export to Excel and, when photos have positions, their references
        switched on or off for the selected cameras (a right click selects the one under the cursor) or for all of
        them."""
        from .table_export import excel_menu

        menu = excel_menu(self.cams, tr("Camere"))
        if self.chunk is not None and any(c.reference.location for c in self.chunk.cameras):
            menu.addSeparator()
            menu.addAction(tr("Usa i riferimenti delle camere selezionate"), lambda: self.use_camera_references(True))
            menu.addAction(tr("Usa i riferimenti di tutte le camere"),
                           lambda: self.use_camera_references(True, every=True))
            menu.addAction(tr("Non usare i riferimenti delle camere selezionate"),
                           lambda: self.use_camera_references(False))
            menu.addAction(tr("Non usare i riferimenti di tutte le camere"),
                           lambda: self.use_camera_references(False, every=True))
        return menu

    def _camera_menu(self, pos) -> None:
        self.camera_menu().exec(self.cams.viewport().mapToGlobal(pos))

    def use_camera_references(self, on: bool, every: bool = False) -> int:
        """The references of the selected cameras (``every``: of all of them) switched on or off, as the tick of
        each one: how many changed."""
        if self.chunk is None:
            return 0
        rows = range(len(self.chunk.cameras)) if every else sorted({i.row() for i in self.cams.selectedItems()})
        changed = 0
        for r in rows:
            cam = self.chunk.cameras[r]
            if cam.reference.location and cam.reference.enabled != on:
                cam.reference.enabled = on
                changed += 1
        if changed:
            self.set_chunk(self.chunk)
            self.changed.emit()
        return changed

    def _edited(self, item) -> None:
        if self._filling or self.chunk is None:
            return
        r, c = item.row(), item.column()
        m = self.chunk.markers[r]
        if c == 0:
            m.reference.enabled = item.checkState() == Qt.CheckState.Checked
        elif c == 2:
            m.checkpoint = item.checkState() == Qt.CheckState.Checked
        elif c in (3, 4, 5):
            try:
                v = float(item.text().replace(",", "."))
            except ValueError:
                return
            loc = list(m.reference.location or [0.0, 0.0, 0.0])
            loc[c - 3] = v
            m.reference.location = loc
        elif c == 6:
            try:
                a = float(item.text().replace(",", "."))
            except ValueError:
                return
            m.reference.accuracy = [a, a, a]
        self.changed.emit()


class _Stream(io.TextIOBase):
    def __init__(self, write):
        self._write = write

    def write(self, s):
        self._write(s)
        return len(s)


class ConsolePane(QWidget):
    """Python console bound to the open project: ``doc``, ``chunk``, ``app``, ``ppg``.

    Over the output a bar runs a ``.py`` file (since 1.7.4): *Esegui file .py...*, *Riesegui* (the last file
    again), *Recenti* (the last ten, setting ``console/recent``), *Apri nell'editor*, *Pulisci*; a ``.py`` dropped
    on the console runs too. The pane only asks: ``file_requested(path)`` / ``edit_requested(path)`` go to the
    window, which runs the file in the worker (``MainWindow.run_python_file``) and writes back through
    :meth:`begin_file`, :meth:`feed` (from any thread: queued to this one) and :meth:`end_file`."""

    executed = Signal()
    file_requested = Signal(str)
    edit_requested = Signal(str)
    _incoming = Signal(str)  # what a file prints in the worker, delivered in the interface thread
    paste_runs_blocks = True
    RECENT_KEY = "console/recent"
    DIR_KEY = "console/last_dir"
    MAX_RECENT = 10

    def __init__(self, namespace_factory, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        bar = FlowLayout()
        self.b_run_file = _tool("script", tr("Esegui file .py..."),
                                tr("Scegli un file Python ed eseguilo sul progetto"))
        self.b_rerun = _tool("refresh", tr("Riesegui"), tr("Esegui di nuovo l'ultimo file"))
        self.b_recent = _tool("recent", tr("Recenti"), tr("Gli ultimi file eseguiti"))
        self.recent_menu = QMenu(self.b_recent)
        self.recent_menu.aboutToShow.connect(self.refresh_recent)
        self.b_recent.setMenu(self.recent_menu)
        self.b_recent.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_edit = _tool("edit", tr("Apri nell'editor"), tr("Apri l'ultimo file eseguito nell'editor"))
        self.b_clear = _tool("clear", tr("Pulisci"), tr("Svuota l'output della console"))
        self.b_run_file.clicked.connect(self.choose_file)
        self.b_rerun.clicked.connect(self.rerun)
        self.b_edit.clicked.connect(lambda: self.last_file and self.edit_requested.emit(self.last_file))
        self.b_clear.clicked.connect(self.clear_output)
        for b in (self.b_run_file, self.b_rerun, self.b_recent, self.b_edit, self.b_clear):
            bar.addWidget(b)
        lay.addLayout(bar)
        self.out = QPlainTextEdit()
        self.out.setObjectName("consoleOut")
        self.out.setReadOnly(True)
        self.out.setAcceptDrops(False)  # a file dropped on the output goes to the pane (dropEvent)
        self.out.viewport().setAcceptDrops(False)
        mono = QFont("Menlo")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self.out.setFont(mono)
        self.inp = _HistoryLine()
        self.inp.setFont(mono)
        self.inp.setPlaceholderText(">>>  chunk.build_dem(resolution=0.01)      (doc, chunk, app, ppg, np, window)")
        self.inp.returnPressed.connect(self._run)
        self.inp.block_pasted.connect(self._run_block)
        lay.addWidget(self.out, 1)
        lay.addWidget(self.inp)
        self.setAcceptDrops(True)
        self._incoming.connect(self.write)
        self._line_open = False  # the output ends without a newline (a print(..., end=""))
        self.last_file: str | None = None
        self._factory = namespace_factory
        self.console = code.InteractiveConsole(self._factory())
        self.prompt = ">>> "
        self._set_last(None)
        self.write("pyarchinit-photogrammetry - console Python\n"
                   "Variabili: doc (progetto), chunk (chunk attivo), app (ppg.app), ppg (modulo), np, window\n")

    def clear_output(self) -> None:
        """*Pulisci*: the output emptied."""
        self.out.clear()
        self._line_open = False

    # ------------------------------------------------------------------ files
    @staticmethod
    def _settings():
        from . import app_settings

        return app_settings()

    def recent_files(self) -> list[str]:
        """The files run last, the newest first; the ones that are gone are dropped (also from the setting)."""
        s = self._settings()
        value = s.value(self.RECENT_KEY, []) or []
        listed = [value] if isinstance(value, str) else [str(p) for p in value]
        kept = [p for p in listed if Path(p).is_file()]
        if kept != listed:
            s.setValue(self.RECENT_KEY, kept)
        return kept

    def remember(self, path: str) -> None:
        """``path`` at the top of *Recenti* (ten at most) and the last file of *Riesegui* / *Apri nell'editor*."""
        path = str(path)
        s = self._settings()
        rec = [p for p in self.recent_files() if p != path]
        s.setValue(self.RECENT_KEY, [path, *rec][:self.MAX_RECENT])
        s.setValue(self.DIR_KEY, str(Path(path).parent))
        self._set_last(path)

    def _set_last(self, path: str | None) -> None:
        self.last_file = path
        self.b_rerun.setEnabled(path is not None)
        self.b_edit.setEnabled(path is not None)
        name = Path(path).name if path else ""
        self.b_rerun.setToolTip(tr("Esegui di nuovo {0}", name) if path else tr("Esegui di nuovo l'ultimo file"))
        self.b_edit.setToolTip(tr("Apri {0} nell'editor", name) if path else
                               tr("Apri l'ultimo file eseguito nell'editor"))

    def refresh_recent(self) -> None:
        self.recent_menu.clear()
        rec = self.recent_files()
        for p in rec:
            a = self.recent_menu.addAction(icon("script"), Path(p).name)
            a.setData(p)
            a.setToolTip(p)
            a.triggered.connect(lambda _=False, pp=p: self.file_requested.emit(pp))
        if not rec:
            a = self.recent_menu.addAction(tr("Nessun file eseguito"))
            a.setEnabled(False)
        self.recent_menu.setToolTipsVisible(True)

    def ask_file(self, parent=None) -> str | None:
        """A ``.py`` chosen in a file dialog that starts in the folder of the last one; None when cancelled."""
        start = str(self._settings().value(self.DIR_KEY, "") or "") or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(parent or self, tr("Script Python"), start, "Python (*.py)")
        return path or None

    def choose_file(self) -> None:
        path = self.ask_file()
        if path:
            self.file_requested.emit(path)

    def rerun(self) -> None:
        if self.last_file:
            self.file_requested.emit(self.last_file)

    def begin_file(self, path: str) -> None:
        """A file starts: its line in the output, it goes to *Recenti*."""
        self.remember(path)
        self.write(f"\n>>> run {path}\n")

    def feed(self, text: str) -> None:
        """What the running file prints; from any thread (queued to the interface thread)."""
        self._incoming.emit(text)

    def end_file(self, outcome: str, seconds: float, traceback_text: str | None = None,
                 names: dict | None = None) -> None:
        """The file ended: its traceback, ``<<< ok|errore|annullato · seconds``; the ``names`` it defined copied into
        the console's namespace and listed."""
        if self._line_open and not self.out.document().isEmpty():  # what the file printed last had no newline
            self.write("\n")
        if traceback_text:
            self.write(traceback_text if traceback_text.endswith("\n") else traceback_text + "\n")
        if names:
            self.console.locals.update(names)
            self.write(tr("Nuovi nomi: {0}", ", ".join(sorted(names))) + "\n")
        self.write(f"<<< {outcome} · {number(seconds, 2)} s\n")

    @staticmethod
    def _local_files(mime) -> list[Path]:
        if mime is None or not mime.hasUrls():
            return []
        return [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()]

    def accepts(self, mime) -> bool:
        """A drop the console takes: one or more local ``.py`` files."""
        files = self._local_files(mime)
        return bool(files) and all(f.suffix.lower() == ".py" for f in files)

    def dragEnterEvent(self, ev) -> None:
        if self._local_files(ev.mimeData()):
            ev.acceptProposedAction()  # also other files: the drop says why they do not run
        else:
            ev.ignore()

    def dragMoveEvent(self, ev) -> None:
        if self._local_files(ev.mimeData()):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dropEvent(self, ev) -> None:
        files = self._local_files(ev.mimeData())
        if not files:
            ev.ignore()
            return
        ev.acceptProposedAction()
        runs = [f for f in files if f.suffix.lower() == ".py"]
        for f in files:
            if f.suffix.lower() != ".py":
                self.write(tr("{0}: solo i file .py si eseguono nella console", f.name) + "\n")
        if runs:
            if len(runs) > 1:
                self.write(tr("Si esegue un file alla volta: {0}", runs[0].name) + "\n")
            self.file_requested.emit(str(runs[0]))

    def write(self, s: str) -> None:
        if not s:
            return
        self.out.moveCursor(QTextCursor.MoveOperation.End)
        self.out.insertPlainText(s)
        self.out.moveCursor(QTextCursor.MoveOperation.End)
        self._line_open = not s.endswith("\n")

    @staticmethod
    def _is_block(src: str) -> bool:
        """True for a source of several lines or several statements."""
        import ast

        multi = "\n" in src.strip("\n")
        if not multi and ";" not in src:
            return False
        try:
            return multi or len(ast.parse(src).body) > 1
        except SyntaxError:
            return multi

    def _run_block(self, src: str) -> None:
        self.inp.add_history(src)
        self.run_source(src)
        self.prompt = ">>> "
        self.executed.emit()

    def run_source(self, src: str) -> bool:
        """Run one line (as typed) or a block of lines; returns True when more input is needed."""
        if self._is_block(src):
            if self.console.buffer:
                self.console.resetbuffer()
                self.write(tr("Il blocco incollato sostituisce l'istruzione rimasta a metà") + "\n")
            return self._exec_block(src)
        self.console.locals.update({k: v for k, v in self._factory().items() if k in ("doc", "chunk", "app", "ppg")})
        from ..assistant.scripts import capture

        stream = _Stream(self.write)
        with capture(stream):  # only what this thread prints: a script running in the worker keeps its own
            try:
                more = self.console.push(src)
            except SystemExit as exc:  # exit() in the console ends the command, never the program
                self.console.resetbuffer()
                self.write(f"SystemExit: {exc.code}\n" if exc.code not in (None, 0) else "SystemExit\n")
                more = False
        return more

    def _exec_block(self, src: str) -> bool:
        """Run a pasted block in ``exec`` mode in the console's namespace, echoed line by line."""
        from ..assistant.scripts import capture

        self.console.locals.update({k: v for k, v in self._factory().items() if k in ("doc", "chunk", "app", "ppg")})
        lines = src.strip("\n").split("\n")
        self.write("".join(f"{'>>> ' if i == 0 else '... '}{ln}\n" for i, ln in enumerate(lines)))
        with capture(_Stream(self.write)):
            try:
                exec(compile(src, "<console>", "exec"), self.console.locals)
            except SystemExit as exc:
                self.write(f"SystemExit: {exc.code}\n" if exc.code not in (None, 0) else "SystemExit\n")
            except SyntaxError:
                self.console.showsyntaxerror()
            except BaseException:
                self.console.showtraceback()
        return False

    def _run(self) -> None:
        src = self.inp.text()
        self.inp.add_history(src)
        self.inp.clear()
        self.write(f"{self.prompt}{src}\n")
        more = self.run_source(src)
        self.prompt = "... " if more else ">>> "
        self.executed.emit()


class _HistoryLine(QLineEdit):
    block_pasted = Signal(str)

    def __init__(self):
        super().__init__()
        self.history: list[str] = []
        self.pos = 0

    def add_history(self, s: str) -> None:
        if s.strip():
            self.history.append(s)
        self.pos = len(self.history)

    def dragEnterEvent(self, ev) -> None:
        """Files dropped on the input line go to the console (a ``.py`` runs), not into the line as text."""
        if ev.mimeData() is not None and ev.mimeData().hasUrls():
            ev.ignore()
            return
        super().dragEnterEvent(ev)

    def insertFromMimeData(self, mime) -> None:
        """A paste with a newline is a block: it runs at once (after the text already typed)."""
        text = mime.text() if mime is not None and mime.hasText() else ""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if "\n" in text.strip("\n"):
            self.block_pasted.emit(self.text() + text if not self.text() else self.text() + "\n" + text)
            self.clear()
        elif text:
            self.insert(text.strip("\n"))

    def paste(self) -> None:
        from PySide6.QtWidgets import QApplication

        self.insertFromMimeData(QApplication.clipboard().mimeData())

    def contextMenuEvent(self, ev) -> None:
        """Our own menu: Qt's Paste slot is not virtual, so the standard menu cannot be rewired."""
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)
        sel = self.hasSelectedText()
        for item in (
                (tr("Annulla", context="undo"), self.undo, self.isUndoAvailable()),
                (tr("Ripeti"), self.redo, self.isRedoAvailable()),
                None,
                (tr("Taglia"), self.cut, sel),
                (tr("Copia"), self.copy, sel),
                (tr("Incolla"), self.paste, True),
                (tr("Elimina"), self.del_, sel),
                None,
                (tr("Seleziona tutto"), self.selectAll, bool(self.text()))):
            if item is None:
                menu.addSeparator()
                continue
            label, slot, enabled = item
            act = menu.addAction(label)
            act.setEnabled(enabled)
            act.triggered.connect(slot)
        self.run_menu(menu, ev.globalPos())
        menu.deleteLater()

    def run_menu(self, menu, pos) -> None:
        """Shows the menu (a seam for tests)."""
        menu.exec(pos)

    def keyPressEvent(self, ev: QKeyEvent) -> None:
        from PySide6.QtGui import QKeySequence

        if ev.matches(QKeySequence.StandardKey.Paste):
            self.paste()
        elif ev.key() == Qt.Key.Key_Up and self.history:
            self.pos = max(0, self.pos - 1)
            self.setText(self.history[self.pos])
        elif ev.key() == Qt.Key.Key_Down and self.history:
            self.pos = min(len(self.history), self.pos + 1)
            self.setText(self.history[self.pos] if self.pos < len(self.history) else "")
        else:
            super().keyPressEvent(ev)


# ---------------------------------------------------------------- log
class _LogBridge(QObject):
    message = Signal(int, str, str)  # level, text, details


class LogHandler(logging.Handler):
    """Forwards log records (from any thread) to the log pane."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.bridge = _LogBridge()

    def emit(self, record) -> None:
        if getattr(record, "from_pane", False):
            return  # a line the pane wrote itself, kept in the log file: already shown
        try:
            text, _, details = record.getMessage().partition("\n")
            if record.exc_info:
                details = (details + "\n" if details else "") + logging.Formatter().formatException(record.exc_info)
            self.bridge.message.emit(record.levelno, text, details.strip())
        except RuntimeError:
            pass


_pane_log = logging.getLogger("pyarchinit_photogrammetry.gui.pane")

LEVELS = {logging.DEBUG: ("debug", "info"), logging.INFO: ("info", "info"), logging.WARNING: ("avviso", "warning"),
          logging.ERROR: ("errore", "error"), logging.CRITICAL: ("errore", "error")}


class LogPane(QWidget):
    """Messages of the session: time, level and text, with filter, search, copy and save.

    Errors keep their traceback as the row tooltip and in the saved file."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        bar = FlowLayout()
        self.level = QComboBox()
        self.level.addItem(tr("Tutto"), logging.DEBUG)
        self.level.addItem(tr("Avvisi ed errori"), logging.WARNING)
        self.level.addItem(tr("Solo errori"), logging.ERROR)
        self.level.currentIndexChanged.connect(lambda _: self._refilter())
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Cerca nel log"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self._refilter())
        self.b_copy = _tool("copy", tr("Copia"), tr("Copia le righe visibili"))
        self.b_save = _tool("save", tr("Salva..."), tr("Salva il log in un file di testo"))
        self.b_folder = _tool("folder", tr("Cartella log"), tr("Apri la cartella dei file di log"))
        self.b_clear = _tool("clear", tr("Pulisci"))
        self.b_copy.clicked.connect(self.copy_visible)
        self.b_save.clicked.connect(self.save_as)
        self.b_folder.clicked.connect(self.open_folder)
        self.b_clear.clicked.connect(self.clear)
        bar.addWidget(QLabel(tr("Mostra:")))
        bar.addWidget(self.level)
        bar.addWidget(self.search)  # expanding: takes the free space of its line
        for b in (self.b_copy, self.b_save, self.b_folder, self.b_clear):
            bar.addWidget(b)
        lay.addLayout(bar)
        self.table = QTableWidget(0, 3)
        self.table.setObjectName("logTable")
        self.table.setHorizontalHeaderLabels([tr("Ora"), tr("Livello"), tr("Messaggio")])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setShowGrid(False)
        lay.addWidget(self.table, 1)
        self.entries: list[tuple[float, int, str, str]] = []
        self.counts = {"error": 0, "warning": 0}
        self.handler = LogHandler()
        self.handler.bridge.message.connect(self.log)
        logging.getLogger("pyarchinit_photogrammetry").addHandler(self.handler)
        logging.getLogger("pyarchinit_photogrammetry").setLevel(logging.INFO)

    # ------------------------------------------------------------ API
    def log(self, level: int, text: str, details: str = "") -> None:
        text = engine(text)  # also the messages of the engine and of the logger
        self.entries.append((time.time(), int(level), text, details))
        if len(self.entries) > 5000:
            del self.entries[:1000]
            self._refilter()
            return
        if level >= logging.ERROR:
            self.counts["error"] += 1
        elif level >= logging.WARNING:
            self.counts["warning"] += 1
        if self._visible(level, text):
            self._add_row(self.entries[-1])

    def info(self, text: str) -> None:
        self.log(logging.INFO, text)

    def warning(self, text: str) -> None:
        self.log(logging.WARNING, text)
        self._to_file(logging.WARNING, text)

    def error(self, text: str, details: str = "") -> None:
        self.log(logging.ERROR, text, details)
        self._to_file(logging.ERROR, text, details)

    @staticmethod
    def _to_file(level: int, text: str, details: str = "") -> None:
        """A warning or an error the window says in the pane, kept in the log file too (what went wrong in a
        session is read there afterwards); not shown a second time (:class:`LogHandler`)."""
        _pane_log.log(level, "%s", f"{text}\n{details}" if details else text, extra={"from_pane": True})

    def appendPlainText(self, text: str) -> None:  # compatibility with the previous pane
        self.info(text)

    def clear(self) -> None:
        self.entries = []
        self.counts = {"error": 0, "warning": 0}
        self.table.setRowCount(0)

    def text(self, visible_only: bool = True) -> str:
        rows = []
        for ts, level, text, details in self.entries:
            if visible_only and not self._visible(level, text):
                continue
            level_name = tr(LEVELS.get(level, ("?", ""))[0])
            rows.append(f"{time.strftime('%H:%M:%S', time.localtime(ts))}  {level_name:7s} {text}")
            if details:
                rows.append(details.rstrip())
        return "\n".join(rows)

    def detach(self) -> None:
        logging.getLogger("pyarchinit_photogrammetry").removeHandler(self.handler)

    # ------------------------------------------------------------ actions
    def copy_visible(self) -> None:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self.text())

    def save_as(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("Salva log"), str(Path.home() / "ppg-log.txt"),
                                              tr("Testo (*.txt)"))
        if path:
            Path(path).write_text(self.text(visible_only=False), encoding="utf-8")

    def open_folder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from .logging_setup import log_dir

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_dir())))

    # ------------------------------------------------------------ internals
    def _visible(self, level: int, text: str) -> bool:
        if level < (self.level.currentData() or logging.DEBUG):
            return False
        q = self.search.text().strip().lower()
        return not q or q in text.lower()

    def _refilter(self) -> None:
        self.table.setRowCount(0)
        for e in self.entries:
            if self._visible(e[1], e[2]):
                self._add_row(e)

    def _add_row(self, entry) -> None:
        ts, level, text, details = entry
        name, iname = LEVELS.get(level, ("info", "info"))
        r = self.table.rowCount()
        self.table.insertRow(r)
        items = [QTableWidgetItem(time.strftime("%H:%M:%S", time.localtime(ts))), QTableWidgetItem(tr(name)),
                 QTableWidgetItem(text.splitlines()[0] if text else "")]
        items[1].setIcon(icon(iname))
        tip = text + ("\n\n" + details if details else "")
        for it in items:
            it.setToolTip(tip)
            if level >= logging.ERROR:
                it.setForeground(QColor(PALETTE["red"]))
            elif level >= logging.WARNING:
                it.setForeground(QColor(PALETTE["orange"]))
        for c, it in enumerate(items):
            self.table.setItem(r, c, it)
        self.table.scrollToBottom()


class PyArchInitPane(QWidget):
    """Sites, stratigraphic units and documentation of the connected PyArchInit database."""

    connect_requested = Signal()
    demo_requested = Signal()
    new_site_requested = Signal()
    us_requested = Signal(str, str, str, str)  # sito, area, us, unita_tipo ("" us = new record)
    site_changed = Signal(str)  # the site of the project chosen in the combo

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        site_row = QHBoxLayout()
        site_row.addWidget(QLabel(tr("Sito del progetto:")))
        self.site_combo = QComboBox()
        self.site_combo.setEditable(True)
        self.site_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.site_combo.setToolTip(tr("Lo scavo a cui appartengono le US e le quote disegnate in questo progetto "
                                      "(un database PyArchInit può contenere più siti)"))
        self.site_combo.activated.connect(lambda _i: self._site_edited())
        self.site_combo.lineEdit().editingFinished.connect(self._site_edited)
        site_row.addWidget(self.site_combo, 1)
        lay.addLayout(site_row)
        self._project_site = ""
        row = FlowLayout()
        self.b_connect = _tool("database", tr("Connetti..."), tr("Connetti al database di PyArchInit (config.cfg, "
                                                                 "SQLite, PostgreSQL)"))
        self.b_demo = _tool("demo_db", tr("Database demo"), tr("Usa il database dimostrativo"))
        self.b_new_site = _tool("site", tr("Nuovo sito..."), tr("Crea la scheda Sito in PyArchInit"))
        self.b_new_us = _tool("us", tr("Nuova US..."), tr("Crea una scheda US nel sito selezionato"))
        row.addWidget(self.b_connect)
        row.addWidget(self.b_demo)
        row.addWidget(self.b_new_site)
        row.addWidget(self.b_new_us)
        lay.addLayout(row)
        self.b_connect.clicked.connect(self.connect_requested)
        self.b_demo.clicked.connect(self.demo_requested)
        self.b_new_site.clicked.connect(self.new_site_requested)
        self.b_new_us.clicked.connect(lambda: self.us_requested.emit(self.current_site() or "", "1", "", "US"))
        self.status = QLabel(tr("Non connesso"))
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Elemento"), tr("Descrizione")])
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setAlternatingRowColors(True)
        self.tree.itemDoubleClicked.connect(self._open_us)
        self.tree.currentItemChanged.connect(lambda cur, _prev: self._show_media(cur))
        lay.addWidget(self.tree, 1)
        self.media_label = QLabel(tr("Media: seleziona una US o un sito"))
        self.media_label.setObjectName("pageSubtitle")
        lay.addWidget(self.media_label)
        self.media = QListWidget()
        self.media.setViewMode(QListWidget.ViewMode.IconMode)
        self.media.setIconSize(QSize(96, 96))
        self.media.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.media.setMovement(QListWidget.Movement.Static)
        self.media.setWordWrap(True)
        self.media.setMaximumHeight(150)
        self.media.setToolTip(tr("Media di PyArchInit collegati: doppio clic per aprirli"))
        self.media.itemDoubleClicked.connect(self._open_media)
        lay.addWidget(self.media)
        hint = QLabel(tr("Doppio clic su una US per aprire la scheda"))
        hint.setObjectName("pageSubtitle")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.pa = None

    def set_connection(self, pa, label: str) -> None:
        self.pa = pa
        kind = ("PostgreSQL" if pa.db.is_postgres else "SpatiaLite" if pa.db.spatialite
                else tr("SQLite (senza mod_spatialite)"))
        self.status.setText(tr("Connesso ({0}): {1}", kind, label))
        self.refresh()

    def set_disconnected(self, text: str = "Non connesso") -> None:
        self.pa = None
        self.status.setText(tr(text))
        self.tree.clear()

    def set_project_site(self, sito: str) -> None:
        """Show the site of the project (no signal); the tree then lists only that site."""
        self._project_site = sito or ""
        self.site_combo.blockSignals(True)
        self.site_combo.setCurrentText(self._project_site)
        self.site_combo.blockSignals(False)
        self.refresh()

    def _site_edited(self) -> None:
        text = self.site_combo.currentText().strip()
        if text != self._project_site:
            self._project_site = text
            self.site_changed.emit(text)
            self.refresh()

    def refresh(self) -> None:
        self.tree.clear()
        names = self.site_names() if self.pa is not None else []
        self.site_combo.blockSignals(True)
        self.site_combo.clear()
        self.site_combo.addItems(names if not self._project_site or self._project_site in names
                                 else [self._project_site, *names])
        self.site_combo.setCurrentText(self._project_site)
        self.site_combo.blockSignals(False)
        if self.pa is None:
            return
        try:
            sites = self.pa.sites()
        except Exception as exc:
            self.status.setText(tr("Errore: {0}", exc))
            return
        if self._project_site and any(str(s.get("sito")) == self._project_site for s in sites):
            sites = [s for s in sites if str(s.get("sito")) == self._project_site]
        for s in sites:
            name = s.get("sito")
            si = QTreeWidgetItem([str(name), str(s.get("comune") or "")])
            si.setIcon(0, icon("site"))
            self.tree.addTopLevelItem(si)
            us_root = QTreeWidgetItem([tr("Unità stratigrafiche"), ""])
            us_root.setIcon(0, icon("us"))
            si.addChild(us_root)
            try:
                for u in self.pa.stratigraphic_units(name):
                    it = QTreeWidgetItem([f"{u.get('unita_tipo') or 'US'} {u.get('us')} (area {u.get('area')})",
                                          str(u.get("d_stratigrafica") or "")])
                    it.setData(0, Qt.ItemDataRole.UserRole, (str(name), str(u.get("area") or ""), str(u.get("us")),
                                                             str(u.get("unita_tipo") or "US")))
                    us_root.addChild(it)
                doc_root = QTreeWidgetItem([tr("Documentazione"), ""])
                doc_root.setIcon(0, icon("doc"))
                si.addChild(doc_root)
                for d in self.pa.documentation(name):
                    doc_root.addChild(QTreeWidgetItem([str(d.get("nome_doc")),
                                                       str(d.get("tipo_documentazione") or "")]))
            except Exception as exc:
                us_root.addChild(QTreeWidgetItem([tr("errore: {0}", exc), ""]))
            si.setExpanded(True)
            us_root.setExpanded(True)
        self.tree.resizeColumnToContents(0)

    def site_names(self) -> list[str]:
        if self.pa is None:
            return []
        try:
            return [str(s.get("sito")) for s in self.pa.sites() if s.get("sito")]
        except Exception:
            return []

    def current_site(self) -> str | None:
        if self._project_site:
            return self._project_site
        it = self.tree.currentItem()
        while it is not None and it.parent() is not None:
            it = it.parent()
        if it is not None:
            return it.text(0)
        names = self.site_names()
        return names[0] if names else None

    def _show_media(self, item) -> int:
        """The media linked to the US (or the site) of ``item`` as thumbnails; returns how many."""
        self.media.clear()
        if item is None or self.pa is None:
            return 0
        data = item.data(0, Qt.ItemDataRole.UserRole)
        try:
            if data:
                media = self.pa.us_media(data[0], data[1], data[2], data[3])
                what = f"{data[3]} {data[2]} (area {data[1]})"
            elif item.parent() is None:  # a site
                media = self.pa.site_media(item.text(0))
                what = tr("sito {0}", item.text(0))
            else:
                self.media_label.setText(tr("Media: seleziona una US o un sito"))
                return 0
        except Exception as exc:
            self.media_label.setText(tr("Media non letti: {0}", exc))
            return 0
        for m in media:
            it = QListWidgetItem(str(m["filename"]))
            preview = m["thumb"] or m["resize"]
            it.setIcon(QIcon(str(preview)) if preview is not None else icon("doc"))
            it.setToolTip(f"{m['filename']}.{m['filetype']} - {m['mediatype']}"
                          + (f"\n{m['descrizione']}" if m.get("descrizione") else "")
                          + ("" if m["path"] or m["resize"] else tr("\n(file non presente su questo computer)")))
            it.setData(Qt.ItemDataRole.UserRole, m)
            self.media.addItem(it)
        self.media_label.setText(tr("Media di {0}: {1}", what, len(media)) if media
                                 else tr("Nessun media collegato a {0}", what))
        return len(media)

    def _open_media(self, item) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        m = item.data(Qt.ItemDataRole.UserRole) or {}
        path = m.get("path") or m.get("resize") or m.get("thumb")
        if path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _open_us(self, item, _col) -> None:
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data:
            self.us_requested.emit(*data)


# ---------------------------------------------------------------- layers
LAYER_ICONS = {"polygon": "polygon", "line": "line", "point": "point"}


class LayersPane(QWidget):
    """Layers drawn on the orthomosaic/DEM view: show/hide, zoom, remove, attributes of the
    clicked feature (editable: double click a value, Enter to confirm). Above them the row *Sfondo*: the raster
    under the drawings (orthophoto, DEM, relief, elevation, section) shown or hidden, and its opacity."""

    attribute_edited = Signal(str, int, str, object)  # layer, feature index, field, new value
    attribute_editing = Signal(str, int, str)  # layer, feature index, field: about to change, the feature as it was
    us_form_requested = Signal(str, int)  # layer, feature index
    visibility_changed = Signal(str, bool)  # layer, shown: by its box (the window may keep it)
    visibility_set = Signal(dict)  # by Tutti / Nessuno: {layer: (shown before, shown now)} of the layers it changed
    chunk_overlay_changed = Signal(int, bool, float)  # another chunk's raster: key, shown, opacity (0-1)
    READ_ONLY = {"layer", "x", "y", "area_m2", "lunghezza_m", "z", "svg", "dxf"}
    MAX_LISTED = 500  # features listed under a layer
    layer_actions = None  # callable(layer name) -> [(text, icon name, slot)]: the window's commands in the layer menu

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        bar = FlowLayout()
        self.b_all = _tool("ok", tr("Tutti"), tr("Mostra tutti i layer disegnati (lo sfondo resta com'è)"))
        self.b_none = _tool("eraser", tr("Nessuno"), tr("Nascondi tutti i layer disegnati (lo sfondo resta com'è)"))
        self.b_zoom = _tool("search", "Zoom", tr("Zoom sul layer o sull'elemento selezionato"))
        self.b_remove = _tool("clear", tr("Rimuovi"), tr("Rimuovi il layer selezionato dalla vista"))
        self.b_us = _tool("us", tr("Scheda unità"), tr("Apri (o crea) la scheda PyArchInit dell'unità selezionata"))
        self.b_us.clicked.connect(lambda: self.us_form_requested.emit(*self._current) if self._current else None)
        self.b_labels = _tool("label", tr("Etichette"), tr("Mostra, nascondi o modifica le etichette"))
        from PySide6.QtWidgets import QMenu

        self._labels_menu = QMenu(self.b_labels)
        self._labels_menu.aboutToShow.connect(self._fill_labels_menu)
        self.b_labels.setMenu(self._labels_menu)
        self.b_labels.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        for b in (self.b_all, self.b_none, self.b_zoom, self.b_labels, self.b_remove, self.b_us):
            bar.addWidget(b)
        lay.addLayout(bar)
        # the raster under the drawings: shown or hidden, faded (RasterView.set_raster_visible / _opacity)
        self.raster_row = QWidget()
        rrow = QVBoxLayout(self.raster_row)
        rrow.setContentsMargins(2, 2, 2, 2)
        rrow.setSpacing(2)
        self.raster_box = QCheckBox()
        self.raster_box.setToolTip(tr("Mostra o nasconde il raster sotto i disegni (Vista > Mostra lo sfondo)"))
        rrow.addWidget(self.raster_box)
        orow = QHBoxLayout()
        orow.setContentsMargins(20, 0, 0, 0)
        title = QLabel(tr("Opacità"))
        orow.addWidget(title)
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setValue(100)
        self.opacity_slider.setToolTip(tr("Opacità dello sfondo: più bassa, i disegni si leggono meglio"))
        orow.addWidget(self.opacity_slider, 1)
        self.opacity_label = QLabel("100 %")
        self.opacity_label.setMinimumWidth(self.opacity_label.fontMetrics().horizontalAdvance("100 %") + 4)
        orow.addWidget(self.opacity_label)
        rrow.addLayout(orow)
        self.raster_row.hide()
        lay.addWidget(self.raster_row)
        # the DEM or orthophoto of the other chunks over the raster shown (set_chunk_rows): one row each, with opacity
        self.chunks_box = QWidget()
        self.chunks_rows = QVBoxLayout(self.chunks_box)
        self.chunks_rows.setContentsMargins(2, 2, 2, 2)
        self.chunks_rows.setSpacing(2)
        self.chunks_box.hide()
        lay.addWidget(self.chunks_box)
        self._chunk_widgets: dict = {}  # key -> (box, slider, percent label)
        self.raster_box.toggled.connect(self._raster_toggled)
        self.opacity_slider.valueChanged.connect(self._opacity_moved)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setAlternatingRowColors(True)
        lay.addWidget(self.tree, 1)
        title = QLabel(tr("ATTRIBUTI"))
        title.setObjectName("sectionTitle")
        lay.addWidget(title)
        self.attrs = QTableWidget(0, 2)
        self.attrs.setHorizontalHeaderLabels([tr("Campo"), tr("Valore")])
        self.attrs.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.attrs.verticalHeader().setVisible(False)
        self.attrs.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                   | QAbstractItemView.EditTrigger.EditKeyPressed
                                   | QAbstractItemView.EditTrigger.AnyKeyPressed)
        self.attrs.setMaximumHeight(200)
        self.attrs.itemChanged.connect(self._attr_changed)
        from .table_export import install_excel_menu

        install_excel_menu(self.attrs, tr("Attributi"))
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        lay.addWidget(self.attrs)
        hint = QLabel(tr("Doppio clic su un valore per modificarlo"))
        hint.setObjectName("pageSubtitle")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.view = None
        self._filling = False
        self._current: tuple[str, int] | None = None  # layer, feature index shown in the table
        self.tree.itemChanged.connect(self._changed)
        self.tree.itemDoubleClicked.connect(lambda it, _c: self._zoom_item(it))
        self.tree.itemClicked.connect(self._clicked)
        self.b_all.clicked.connect(lambda: self._set_all(True))
        self.b_none.clicked.connect(lambda: self._set_all(False))
        self.b_zoom.clicked.connect(lambda: self._zoom_item(self.tree.currentItem()))
        self.b_remove.clicked.connect(self._remove_current)

    def set_view(self, view) -> None:
        self.view = view
        view.layers_changed.connect(self.rebuild)
        view.feature_clicked.connect(self.show_attributes)
        view.raster_loaded.connect(self.sync_raster)
        view.raster_visibility_changed.connect(self.sync_raster)
        self.rebuild()
        self.sync_raster()

    def sync_raster(self, *_args) -> None:
        """The row *Sfondo* as the view is: the name of the raster, shown or hidden, its opacity; no row without a
        raster (nothing shown, an empty frame)."""
        view = self.view
        if view is None or not view.has_raster():
            self.raster_row.hide()
            return
        for w in (self.raster_box, self.opacity_slider):
            w.blockSignals(True)
        try:
            self.raster_box.setText(tr("Sfondo: {0}", view.raster_title))
            self.raster_box.setChecked(view.raster_visible)
            percent = int(round(view.raster_opacity * 100))
            self.opacity_slider.setValue(percent)
            self.opacity_label.setText(f"{percent} %")
            self.opacity_slider.setEnabled(view.raster_visible)
        finally:
            for w in (self.raster_box, self.opacity_slider):
                w.blockSignals(False)
        self.raster_row.show()

    def set_chunk_rows(self, rows) -> None:
        """The rows of the other chunks: ``[(key, text, shown, opacity, note)]``; none: the part is hidden. The same
        chunks again: their rows updated in place (a row being used keeps its focus)."""
        if [r[:2] for r in rows] == [(k, w[0].text()) for k, w in self._chunk_widgets.items()]:
            for key, _text, shown, opacity, note in rows:
                box, slider, label, hint = self._chunk_widgets[key]
                for widget in (box, slider):
                    widget.blockSignals(True)
                box.setChecked(bool(shown))
                slider.setValue(int(round(opacity * 100)))
                slider.setEnabled(bool(shown))
                label.setText(f"{slider.value()} %")
                box.setToolTip(note or tr("Mostra o nasconde il raster di questo chunk"))
                hint.setText(note)
                hint.setVisible(bool(note))
                for widget in (box, slider):
                    widget.blockSignals(False)
            self.chunks_box.setVisible(bool(rows))
            return
        while self.chunks_rows.count():
            item = self.chunks_rows.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        self._chunk_widgets = {}
        if not rows:
            self.chunks_box.hide()
            return
        title = QLabel(tr("ALTRI CHUNK"))
        title.setObjectName("sectionTitle")
        title.setToolTip(tr("Il DEM o l'ortofoto degli altri chunk sopra il raster mostrato, sotto i disegni: per "
                            "confrontare due campagne o vedere come si sovrappongono prima e dopo Allinea chunk"))
        self.chunks_rows.addWidget(title)
        for key, text, shown, opacity, note in rows:
            row = QWidget()
            col = QVBoxLayout(row)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(0)
            box = QCheckBox(text)
            box.setChecked(bool(shown))
            box.setToolTip(note or tr("Mostra o nasconde il raster di questo chunk"))
            col.addWidget(box)
            orow = QHBoxLayout()
            orow.setContentsMargins(20, 0, 0, 0)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(int(round(opacity * 100)))
            slider.setEnabled(bool(shown))
            slider.setToolTip(tr("Opacità del raster di questo chunk"))
            orow.addWidget(slider, 1)
            label = QLabel(f"{slider.value()} %")
            label.setMinimumWidth(label.fontMetrics().horizontalAdvance("100 %") + 4)
            orow.addWidget(label)
            col.addLayout(orow)
            hint = QLabel(note)
            hint.setObjectName("pageSubtitle")
            hint.setWordWrap(True)
            hint.setContentsMargins(20, 0, 0, 0)
            hint.setVisible(bool(note))
            col.addWidget(hint)
            self.chunks_rows.addWidget(row)
            self._chunk_widgets[key] = (box, slider, label, hint)
            box.toggled.connect(lambda on, k=key: self._chunk_row_changed(k))
            slider.valueChanged.connect(lambda _v, k=key: self._chunk_row_changed(k))
        self.chunks_box.show()

    def _chunk_row_changed(self, key) -> None:
        box, slider, label, _hint = self._chunk_widgets[key]
        label.setText(f"{slider.value()} %")
        slider.setEnabled(box.isChecked())
        self.chunk_overlay_changed.emit(int(key), box.isChecked(), slider.value() / 100.0)

    def _raster_toggled(self, shown: bool) -> None:
        if self.view is not None:
            self.view.set_raster_visible(shown)
            self.sync_raster()

    def _opacity_moved(self, value: int) -> None:
        self.opacity_label.setText(f"{value} %")
        if self.view is not None:
            self.view.set_raster_opacity(value / 100.0)

    def rebuild(self) -> None:
        if self.view is None:
            return
        self._filling = True
        current = self.tree.currentItem()
        current_key = current.data(0, Qt.ItemDataRole.UserRole) if current else None
        expanded = {self.tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)[0]
                    for i in range(self.tree.topLevelItemCount()) if self.tree.topLevelItem(i).isExpanded()}
        self.tree.clear()
        for name in self.view.layer_order:
            lay = self.view.layers[name]
            top = QTreeWidgetItem([f"{translate(name)}  ({len(lay['features'])})"])  # the name stays the key
            top.setIcon(0, icon(LAYER_ICONS.get(lay["kind"], "line")))
            top.setFlags(top.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            top.setCheckState(0, Qt.CheckState.Checked if lay["visible"] else Qt.CheckState.Unchecked)
            top.setData(0, Qt.ItemDataRole.UserRole, (name, -1))
            self.tree.addTopLevelItem(top)
            if current_key == (name, -1):
                self.tree.setCurrentItem(top)
            feats = lay["features"]
            for i, (_item, _label, attrs) in enumerate(feats[:self.MAX_LISTED]):
                shown = [(k, v) for k, v in attrs.items() if not str(k).startswith("_")]
                text = str(attrs.get("etichetta") or "") or ", ".join(f"{k} {v}" for k, v in shown[:2])
                child = QTreeWidgetItem([text or tr("elemento {0}", i + 1)])
                child.setData(0, Qt.ItemDataRole.UserRole, (name, i))
                top.addChild(child)
                if current_key == (name, i):
                    self.tree.setCurrentItem(child)
            if len(feats) > self.MAX_LISTED:  # thousands of contour lines: listing them would only slow down
                more = QTreeWidgetItem([tr("... altri {0} elementi (clic sulla mappa per interrogarli)",
                                           len(feats) - self.MAX_LISTED)])
                more.setData(0, Qt.ItemDataRole.UserRole, (name, -2))  # not a feature, not the layer
                top.addChild(more)
            top.setExpanded(name in expanded or len(feats) <= 12)
        self._filling = False

    def _changed(self, item, _col) -> None:
        if self._filling or self.view is None:
            return
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data and data[1] == -1:
            visible = item.checkState(0) == Qt.CheckState.Checked
            self.view.set_layer_visible(data[0], visible)
            self.visibility_changed.emit(data[0], visible)

    def _set_all(self, visible: bool) -> None:
        """*Tutti* / *Nessuno*: every layer shown or hidden; the window told once, with the layers that changed (one
        step of Modifica > Annulla for all of them)."""
        if self.view is None:
            return
        changed = {}
        for name in list(self.view.layer_order):
            before = bool(self.view.layers[name].get("visible", True))
            if before != visible:
                self.view.set_layer_visible(name, visible)
                changed[name] = (before, visible)
        if changed:
            self.visibility_set.emit(changed)
        self.rebuild()

    def _zoom_item(self, item) -> None:
        if item is None or self.view is None:
            return
        name, idx = item.data(0, Qt.ItemDataRole.UserRole)
        if idx < 0:
            self.view.zoom_to_layer(name)
        else:
            self.view.zoom_to_feature(name, idx)

    def _clicked(self, item, _col) -> None:
        if self.view is None:
            return
        name, idx = item.data(0, Qt.ItemDataRole.UserRole)
        if idx >= 0:
            self.show_attributes(name, {**self.view.layers[name]["features"][idx][2], "_index": idx})
        else:
            self._current = None

    def _remove_current(self) -> None:
        item = self.tree.currentItem()
        if item is None or self.view is None:
            return
        name, _ = item.data(0, Qt.ItemDataRole.UserRole)
        self.view.remove_layer(name)

    def _tree_menu(self, pos) -> None:
        item = self.tree.itemAt(pos) or self.tree.currentItem()
        if item is None or self.view is None:
            return
        self.tree.setCurrentItem(item)
        name, idx = item.data(0, Qt.ItemDataRole.UserRole)
        self.layer_menu(name, idx).exec(self.tree.viewport().mapToGlobal(pos))

    def layer_menu(self, name: str, index: int = -1):
        """The context menu of a layer of the tree: its attributes into Excel."""
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)
        self._add_label_actions(menu, name, index)
        menu.addSeparator()
        for text, icon_name, slot in (self.layer_actions(name) if self.layer_actions is not None else []):
            menu.addAction(icon(icon_name), text).triggered.connect(lambda _=False, f=slot: f())
        a = menu.addAction(icon("excel"), tr("Esporta gli attributi di {0} in Excel...", translate(name)))
        a.triggered.connect(lambda _=False: self.export_layer(name))
        a.setEnabled(self.view is not None and bool(self.view.features(name)))
        return menu

    def _fill_labels_menu(self) -> None:
        self._labels_menu.clear()
        current = self.tree.currentItem()
        data = current.data(0, Qt.ItemDataRole.UserRole) if current else self._current
        if self._current and (data is None or data[0] == self._current[0]):
            data = self._current
        if data and self.view is not None and data[0] in self.view.layers:
            self._add_label_actions(self._labels_menu, *data)
            self._labels_menu.addSeparator()
        self._labels_menu.addAction(tr("Mostra tutte"), lambda: self._set_all_labels(True))
        self._labels_menu.addAction(tr("Nascondi tutte"), lambda: self._set_all_labels(False))
        self._labels_menu.addAction(tr("Stile di tutte le etichette..."), lambda: self.edit_label_style(None))

    def _add_label_actions(self, menu, name: str, index: int) -> None:
        lay = self.view.layers.get(name) if self.view is not None else None
        a = menu.addAction(tr("Mostra etichette"))
        a.setCheckable(True)
        a.setChecked(bool(lay and lay["labels_visible"]))
        a.setEnabled(lay is not None)
        a.toggled.connect(lambda checked: self.view.set_layer_labels_visible(name, checked))
        edit = menu.addAction(tr("Modifica etichetta..."))
        edit.setEnabled(lay is not None and 0 <= index < len(lay["features"]))
        edit.triggered.connect(lambda: self.edit_feature_label(name, index))
        style = menu.addAction(tr("Stile delle etichette..."))
        style.setEnabled(lay is not None)
        style.triggered.connect(lambda: self.edit_label_style(name))

    def _set_all_labels(self, visible: bool) -> None:
        if self.view is not None:
            with self.view.batch():
                for name in self.view.layer_order:
                    self.view.set_layer_labels_visible(name, visible)

    def edit_feature_label(self, name: str, index: int) -> None:
        from PySide6.QtWidgets import QInputDialog

        feats = self.view.features(name) if self.view is not None else []
        if not 0 <= index < len(feats):
            return
        value, ok = QInputDialog.getText(self, tr("Modifica etichetta..."), tr("Testo dell'etichetta:"),
                                        text=str(feats[index].get("etichetta") or ""))
        if ok:
            self.attribute_editing.emit(name, index, "etichetta")
            self.view.set_feature_attribute(name, index, "etichetta", value)
            self.attribute_edited.emit(name, index, "etichetta", value)
            self.show_attributes(name, {**self.view.features(name)[index], "_index": index})

    LabelStyleDialog = None  # set below: replaced in the tests (a modal dialog)

    def edit_label_style(self, name: str | None) -> None:
        """Font, size, colour and halo of the labels of layer ``name`` (of every layer when None)."""
        if self.view is None or (name is not None and name not in self.view.layers):
            return
        first = name if name is not None else next(iter(self.view.layer_order), None)
        style = self.view.label_style(first) if first else None
        dlg = self.LabelStyleDialog(style, translate(name) if name else None, self.font().family(), self)
        if dlg.exec():
            self.view.set_layer_label_style(name, dlg.style())

    def layer_table(self, name: str) -> tuple[list[str], list[list]]:
        """The attributes of every feature of a layer: the fields of all of them, a row each."""
        feats = self.view.features(name) if self.view is not None else []
        keys: list[str] = []
        for attrs in feats:
            for k in attrs:
                if not str(k).startswith("_") and k not in keys:
                    keys.append(k)
        return keys, [[attrs.get(k) for k in keys] for attrs in feats]

    def export_layer(self, name: str, path: str | None = None):
        """The attribute table of a layer into an Excel workbook (asked where, unless ``path``)."""
        from .table_export import export_rows

        headers, rows = self.layer_table(name)
        return export_rows(self, translate(name), headers, rows, path)

    def show_attributes(self, layer: str, attrs: dict) -> None:
        idx = int(attrs.get("_index", -1))
        self._current = (layer, idx) if idx >= 0 else None
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            if top.data(0, Qt.ItemDataRole.UserRole)[0] == layer:
                child = top.child(idx) if 0 <= idx < min(top.childCount(), self.MAX_LISTED) else None
                self.tree.setCurrentItem(child or top)
                break
        rows = [("layer", translate(layer))] + [(k, v) for k, v in attrs.items() if not str(k).startswith("_")]
        self._filling = True
        self.attrs.setRowCount(len(rows))
        for r, (k, v) in enumerate(rows):
            key = QTableWidgetItem(str(k))
            key.setFlags(key.flags() & ~Qt.ItemFlag.ItemIsEditable)
            val = QTableWidgetItem("" if v is None else str(v))
            if k in self.READ_ONLY or self._current is None:
                val.setFlags(val.flags() & ~Qt.ItemFlag.ItemIsEditable)
                val.setForeground(QColor(PALETTE["grey"]))
            self.attrs.setItem(r, 0, key)
            self.attrs.setItem(r, 1, val)
        self._filling = False

    def _attr_changed(self, item) -> None:
        if self._filling or item.column() != 1 or self._current is None or self.view is None:
            return
        key = self.attrs.item(item.row(), 0).text()
        layer, idx = self._current
        old = self.view.features(layer)[idx].get(key) if idx < len(self.view.features(layer)) else None
        value = _typed(item.text(), old)
        self.attribute_editing.emit(layer, idx, key)
        self.view.set_feature_attribute(layer, idx, key, value)
        self.attribute_edited.emit(layer, idx, key, value)


def _typed(text: str, old):
    """Keep numbers numeric when the field was numeric."""
    text = text.strip()
    if isinstance(old, bool):
        return text.lower() in ("1", "true", "si", "sì", "vero", "yes")
    if isinstance(old, (int, float)) and not isinstance(old, bool):
        try:
            return type(old)(float(text.replace(",", "."))) if isinstance(old, float) else int(float(text.replace(",", ".")))
        except ValueError:
            return old
    return text


# ---------------------------------------------------------------- sections
class SectionsPane(QWidget):
    """Sections drawn on the orthomosaic: list, preview of the drawing, files, actions."""

    zoom_requested = Signal(dict)
    publish_requested = Signal(dict)
    delete_requested = Signal(dict)
    folder_requested = Signal()
    elevation_requested = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QScrollArea
        from PySide6.QtSvgWidgets import QSvgWidget

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        bar = FlowLayout()
        self.b_zoom = _tool("search", tr("Zoom sulla traccia"))
        self.b_folder = _tool("folder", tr("Apri cartella"))
        self.b_publish = _tool("publish", tr("Pubblica in PyArchInit"), tr("Scrive la traccia in pyarchinit_sezioni"))
        self.b_delete = _tool("clear", tr("Elimina"))
        self.b_elevation = _tool("elevation", tr("Prospetto"),
                                 tr("Ortofoto e rilievo della parete lungo questa traccia"))
        for b in (self.b_zoom, self.b_folder, self.b_publish, self.b_elevation, self.b_delete):
            bar.addWidget(b)
        outer.addLayout(bar)
        lay = QHBoxLayout()
        outer.addLayout(lay, 1)
        self.list = QListWidget()
        self.list.setIconSize(QSize(16, 16))
        self.list.currentItemChanged.connect(lambda cur, _p: self._show(cur))
        lay.addWidget(self.list)
        right = QVBoxLayout()
        self.info = QLabel(tr("Traccia una sezione: Disegno > Traccia sezione, poi due clic sull'ortofoto."))
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        right.addWidget(self.info)
        self.svg = QSvgWidget()
        self.svg.setStyleSheet("background: white;")
        scroll = self._scroll = QScrollArea()
        scroll.setWidget(self.svg)
        scroll.setWidgetResizable(False)
        scroll.setStyleSheet("background: white;")
        right.addWidget(scroll, 1)
        lay.addLayout(right, 1)
        self.sections: list[dict] = []
        self.b_zoom.clicked.connect(lambda: self._emit(self.zoom_requested))
        self.b_publish.clicked.connect(lambda: self._emit(self.publish_requested))
        self.b_delete.clicked.connect(lambda: self._emit(self.delete_requested))
        self.b_elevation.clicked.connect(lambda: self._emit(self.elevation_requested))
        self.b_folder.clicked.connect(self.folder_requested)

    def current(self) -> dict | None:
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it is not None else None

    def _emit(self, signal) -> None:
        s = self.current()
        if s is not None:
            signal.emit(s)

    def set_sections(self, sections: list[dict]) -> None:
        self.sections = list(sections)
        self.list.clear()
        for s in self.sections:
            it = QListWidgetItem(icon("line" if s.get("kind", "vertical") == "vertical" else "slice"),
                                 f"{s['label']}  ({s.get('length', 0):.2f} m)")
            it.setData(Qt.ItemDataRole.UserRole, s)
            self.list.addItem(it)
        if self.sections:
            self.list.setCurrentRow(len(self.sections) - 1)

    def add(self, section: dict) -> None:
        self.set_sections(self.sections + [section])

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt name
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self._show(self.list.currentItem())  # the preview follows the width of the pane

    def _show(self, item) -> None:
        if item is None:
            self.svg.load(b"")
            return
        s = item.data(Qt.ItemDataRole.UserRole)
        svg = s.get("svg")
        if svg and Path(svg).exists():
            data, size = svg_preview(Path(svg), max_width=max(400, self._scroll.viewport().width() - 4))
            self.svg.load(data)
            if size is not None:
                self.svg.setFixedSize(size)
        p1, p2 = s.get("p1", [0, 0]), s.get("p2", [0, 0])
        self.info.setText(tr("<b>{0}</b>  lunghezza {1:.3f} m  -  da ({2:.2f}, {3:.2f}) a ({4:.2f}, {5:.2f})<br>SVG: "
                             "{6}<br>DXF: {7}  -  3D: {8}", s['label'], s.get('length', 0), p1[0], p1[1], p2[0], p2[1],
                             s.get('svg', ''), s.get('dxf', ''), s.get('dxf3d', '')))



def svg_preview(path: Path, max_width: int = 1400, min_line_px: float = 1.6, min_text_px: float = 11.0):
    """An SVG drawing for an on-screen preview: reduced to ``max_width`` pixels, with its
    lines and texts made thick enough to be seen at that size (a section drawn at scale is
    often metres long on paper: reduced 20 times, a 0.5 mm line is a twentieth of a pixel).
    Returns ``(bytes, QSize or None)``."""
    import re

    from PySide6.QtCore import QByteArray
    from PySide6.QtSvg import QSvgRenderer

    text = path.read_text(encoding="utf-8", errors="replace")
    size = QSvgRenderer(QByteArray(text.encode("utf-8"))).defaultSize()
    box = re.search(r'viewBox="\s*[-\d.eE+]+[\s,]+[-\d.eE+]+[\s,]+([\d.eE+]+)[\s,]+([\d.eE+]+)', text)
    if size.width() <= 0 or box is None or float(box.group(1)) <= 0:
        return text.encode("utf-8"), None
    f = min(1.0, max_width / size.width())
    shown = QSize(max(1, int(size.width() * f)), max(1, int(size.height() * f)))
    px_per_unit = shown.width() / float(box.group(1))

    def line(m):
        return f'stroke-width="{max(float(m.group(1)), min_line_px / px_per_unit):.4g}"'

    def label(m):  # larger, but not above the top of the drawing
        attrs = m.group(1)
        y = re.search(r'\by="([\d.eE+-]+)"', attrs)
        room = float(y.group(1)) * 0.95 if y else float("inf")

        def size(fm):
            return f'font-size="{max(float(fm.group(1)), min(min_text_px / px_per_unit, room)):.4g}"'

        return "<text " + re.sub(r'font-size="([\d.eE+-]+)"', size, attrs) + ">"

    text = re.sub(r'stroke-width="([\d.eE+-]+)"', line, text)
    text = re.sub(r"<text ([^>]*)>", label, text)
    return text.encode("utf-8"), shown


def _volume_text(volume, approximate: bool) -> str:
    """A volume in m3 as people read it: ``circa`` before an estimate."""
    text = f"{volume:.3f}"
    return tr("circa {0}", text) if approximate else text


def proxies_created_line(entries: list[dict]) -> str:
    """The log line after *Crea proxy*: how many proxies and the volume of the measured ones only; reconstructive
    hypotheses (:func:`..archaeo.proxies.is_virtual`) are counted apart, outside the volume."""
    from ..archaeo.proxies import volume_totals

    t = volume_totals(entries)
    if t["measured_approximate"] or t["virtual_approximate"]:
        measured, guessed = (_volume_text(t[f"{k}_m3"], t[f"{k}_approximate"]) for k in ("measured", "virtual"))
        if t["virtual"]:
            return tr("{0} proxy creati, volume misurato {1} m3 ({2} misurati); {3} ipotesi ricostruttive "
                      "({4} m3), fuori dal volume", len(entries), measured, t["measured"], t["virtual"], guessed)
        return tr("{0} proxy creati, volume {1} m3", len(entries), measured)
    if t["virtual"]:
        return tr("{0} proxy creati, volume misurato {1:.3f} m3 ({2} misurati); {3} ipotesi ricostruttive "
                  "({4:.3f} m3), fuori dal volume", len(entries), t["measured_m3"], t["measured"], t["virtual"],
                  t["virtual_m3"])
    return tr("{0} proxy creati, volume {1:.3f} m3", len(entries), t["measured_m3"])


class ProxiesPane(QWidget):
    """3D proxies of the stratigraphic units: list, 3D view, export, link to PyArchInit."""

    create_requested = Signal()
    show_requested = Signal()
    looks_requested = Signal()  # the view of the hypotheses with their looks (blender-em)
    export_requested = Signal()
    publish_requested = Signal(list)  # indices
    quote_requested = Signal(list)
    us_requested = Signal(int)
    delete_requested = Signal(list)

    COLS = ["Proxy", "US", "Area", "Volume m3", "Pianta m2", "Quota sup.", "Quota inf.", "PyArchInit"]

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        bar = FlowLayout()
        self.b_new = _tool("model", tr("Crea proxy..."), tr("Solidi delle US tra la superficie e una base"))
        self.b_show = _tool("view3d", tr("Vedi in 3D"))
        # a click shows the volumes; the arrow also offers the hypotheses with their looks (blender-em)
        self.looks_check = None  # set by the window: whether the active chunk has a valid look
        show_menu = QMenu(self.b_show)
        self.a_volumes = show_menu.addAction(tr("Volumi"))
        self.a_looks = show_menu.addAction(tr("Con l'aspetto"))
        self.a_looks.setToolTip(tr("Le ipotesi ricostruttive con l'aspetto fatto in Blender, sopra il rilievo"))
        self.a_looks.setEnabled(False)
        show_menu.setToolTipsVisible(True)
        show_menu.aboutToShow.connect(self._update_looks)
        self.b_show.setMenu(show_menu)
        self.b_show.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.a_volumes.triggered.connect(self.show_requested)
        self.a_looks.triggered.connect(self.looks_requested)
        self.b_export = _tool("export", tr("Esporta (Extended Matrix)"), tr("Un OBJ con un oggetto per US (US12, "
                                                                            "USM3...)"))
        for b in (self.b_new, self.b_show, self.b_export):
            bar.addWidget(b)
        lay.addLayout(bar)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.itemDoubleClicked.connect(lambda it: self.us_requested.emit(it.row()))
        from .table_export import install_excel_menu

        install_excel_menu(self.table, tr("Proxy US"))
        lay.addWidget(self.table, 1)
        bar2 = FlowLayout()
        self.b_pub = _tool("publish", tr("Pubblica in PyArchInit"), tr("Modello 3D collegato alla scheda US (media)"))
        self.b_quote = _tool("dem", tr("Quote nella scheda US"), tr("Scrive quota minima e massima assolute nella "
                                                                    "scheda"))
        self.b_us = _tool("us", tr("Scheda US"))
        self.b_del = _tool("clear", tr("Elimina"))
        for b in (self.b_pub, self.b_quote, self.b_us, self.b_del):
            bar2.addWidget(b)
        lay.addLayout(bar2)
        self.total = QLabel("")
        self.total.setWordWrap(True)
        lay.addWidget(self.total)
        self.b_new.clicked.connect(self.create_requested)
        self.b_show.clicked.connect(self.show_requested)
        self.b_export.clicked.connect(self.export_requested)
        self.b_pub.clicked.connect(lambda: self.publish_requested.emit(self.selected()))
        self.b_quote.clicked.connect(lambda: self.quote_requested.emit(self.selected()))
        self.b_us.clicked.connect(lambda: self.us_requested.emit(self.selected()[0]) if self.selected() else None)
        self.b_del.clicked.connect(lambda: self.delete_requested.emit(self.selected()))

    def selected(self) -> list[int]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return rows or list(range(self.table.rowCount()))

    def _update_looks(self) -> None:
        """«Con l'aspetto» enabled only when the active chunk has a valid look (``looks_check``)."""
        self.a_looks.setEnabled(bool(self.looks_check and self.looks_check()))

    def set_proxies(self, entries: list[dict]) -> None:
        """The proxies of the chunk; the reconstructive hypotheses (``virtual``) in italics, with a tooltip, and out
        of the total volume, which is the measured one. An approximate volume is said so, and a column *Nota* shows
        while there is one (its number stays a number in Excel). «Con l'aspetto» of «Vedi in 3D» checked again."""
        from ..archaeo.proxies import is_approximate, is_unchecked, is_virtual, volume_totals
        from .scene import PROXY_COLORS
        from .table_export import RAW_ROLE

        noted = any(is_approximate(e) for e in entries)
        self.table.setColumnCount(len(self.COLS) + noted)
        if noted:
            self.table.setHorizontalHeaderItem(len(self.COLS), QTableWidgetItem(tr("Nota")))
        self.table.setRowCount(len(entries))
        for r, e in enumerate(entries):
            virtual, approximate = is_virtual(e), is_approximate(e)
            vals = [e["name"], e.get("us") or "", e.get("area") or "", _volume_text(e["volume_m3"], approximate),
                    f"{e['area_m2']:.3f}",
                    f"{e['z_top'][1]:.3f}", f"{e['z_bottom'][0]:.3f}",
                    (tr("collegato") if e.get("id_media") else "")]
            tips = [tr("ipotesi ricostruttiva: fuori dal volume misurato")] if virtual else []
            if approximate:
                tips.append(tr("volume approssimato: non è stato controllato se i solidi si sovrappongono")
                            if is_unchecked(e) else
                            tr("volume approssimato: i solidi si sovrappongono o la superficie attraversa sé stessa"))
            if noted:
                vals.append(tips[-1] if approximate else "")
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 0:
                    col = PROXY_COLORS[r % len(PROXY_COLORS)]
                    it.setForeground(QColor(int(col[0]), int(col[1]), int(col[2])))
                if virtual:
                    font = it.font()
                    font.setItalic(True)
                    it.setFont(font)
                if approximate and c == 3:
                    it.setData(RAW_ROLE, round(float(e["volume_m3"]), 3))
                if tips:
                    it.setToolTip("\n".join(tips))
                self.table.setItem(r, c, it)
        self._update_looks()
        t = volume_totals(entries)
        if not entries:
            self.total.setText(tr("Nessun proxy: crea i solidi delle US con 'Crea proxy'"))
        elif t["measured_approximate"] or t["virtual_approximate"]:
            measured, guessed = (_volume_text(t[f"{k}_m3"], t[f"{k}_approximate"]) for k in ("measured", "virtual"))
            if t["virtual"]:
                self.total.setText(tr("{0} proxy misurati, volume totale {1} m3; {2} ipotesi ricostruttive ({3} m3), "
                                      "fuori dal totale", t["measured"], measured, t["virtual"], guessed))
            else:
                self.total.setText(tr("{0} proxy, volume totale {1} m3", len(entries), measured))
        elif t["virtual"]:
            self.total.setText(tr("{0} proxy misurati, volume totale {1:.3f} m3; {2} ipotesi ricostruttive "
                                  "({3:.3f} m3), fuori dal totale", t["measured"], t["measured_m3"], t["virtual"],
                                  t["virtual_m3"]))
        else:
            self.total.setText(tr("{0} proxy, volume totale {1:.3f} m3", len(entries), t["measured_m3"]))


def _label_style_dialog_class():
    from PySide6.QtWidgets import (QCheckBox, QColorDialog, QDialog, QDialogButtonBox, QDoubleSpinBox,
                                   QFontComboBox, QFormLayout)

    class _LabelStyleDialog(QDialog):
        """The style of the labels of a layer: font, size, bold, italic, colour (the layer's own when
        not chosen), halo of a colour and width around the letters, so they read on any orthophoto."""

        def __init__(self, style: dict | None, layer: str | None, default_font: str, parent=None):
            super().__init__(parent)
            from .image_views import LABEL_STYLE_DEFAULT

            s = {**LABEL_STYLE_DEFAULT, **(style or {})}
            self.setWindowTitle(tr("Stile delle etichette di {0}", layer) if layer else tr("Stile di tutte le etichette"))
            form = QFormLayout(self)
            self.font_box = QFontComboBox()
            self.font_box.setCurrentFont(QFont(s["font"] or default_font))
            form.addRow(tr("Carattere"), self.font_box)
            self.size = QDoubleSpinBox()
            self.size.setRange(0, 96)
            self.size.setDecimals(1)
            self.size.setSpecialValueText(tr("automatica"))
            self.size.setValue(float(s["size"] or 0))
            form.addRow(tr("Dimensione (pt)"), self.size)
            self.bold = QCheckBox(tr("Grassetto"))
            self.bold.setTristate(True)
            self.bold.setCheckState(Qt.CheckState.PartiallyChecked if s["bold"] is None
                                    else Qt.CheckState.Checked if s["bold"] else Qt.CheckState.Unchecked)
            self.bold.setToolTip(tr("A metà: come il tipo del layer (grassetto per le US)"))
            self.italic = QCheckBox(tr("Corsivo"))
            self.italic.setChecked(bool(s["italic"]))
            row = QHBoxLayout()
            row.addWidget(self.bold)
            row.addWidget(self.italic)
            form.addRow("", row)
            self.own_colour = QCheckBox(tr("Colore del layer"))
            self.own_colour.setChecked(not s["color"])
            self.colour = QColor(s["color"] or "#ffffff")
            self.b_colour = QToolButton()
            self.b_colour.clicked.connect(lambda: self._pick("colour", self.b_colour))
            self.own_colour.toggled.connect(lambda on: self.b_colour.setEnabled(not on))
            self.b_colour.setEnabled(not self.own_colour.isChecked())
            row = QHBoxLayout()
            row.addWidget(self.own_colour)
            row.addWidget(self.b_colour)
            form.addRow(tr("Colore"), row)
            self.halo = QCheckBox(tr("Alone intorno alle lettere"))
            self.halo.setChecked(bool(s["halo"]))
            self.halo_colour = QColor(s["halo_color"] or "#000000")
            self.b_halo = QToolButton()
            self.b_halo.clicked.connect(lambda: self._pick("halo_colour", self.b_halo))
            self.halo_width = QDoubleSpinBox()
            self.halo_width.setRange(0.5, 6)
            self.halo_width.setSingleStep(0.5)
            self.halo_width.setValue(float(s["halo_width"] or 1.5))
            row = QHBoxLayout()
            row.addWidget(self.halo)
            row.addWidget(self.b_halo)
            row.addWidget(self.halo_width)
            form.addRow(tr("Alone"), row)
            self._paint(self.b_colour, self.colour)
            self._paint(self.b_halo, self.halo_colour)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                                       | QDialogButtonBox.StandardButton.RestoreDefaults)
            buttons.accepted.connect(self.accept)
            buttons.rejected.connect(self.reject)
            buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(self._defaults)
            form.addRow(buttons)
            self._default = False

        @staticmethod
        def _paint(button, colour: QColor) -> None:
            button.setText(colour.name())
            button.setStyleSheet(f"background-color: {colour.name()}; color: "
                                 f"{'#000000' if colour.lightness() > 128 else '#ffffff'};")

        def _pick(self, attr: str, button) -> None:
            chosen = QColorDialog.getColor(getattr(self, attr), self, tr("Colore"),
                                           QColorDialog.ColorDialogOption.DontUseNativeDialog)
            if chosen.isValid():
                setattr(self, attr, chosen)
                self._paint(button, chosen)

        def _defaults(self) -> None:
            self._default = True
            self.accept()

        def style(self) -> dict | None:
            """The style chosen; None for the default."""
            if self._default:
                return None
            bold = self.bold.checkState()
            return {"font": self.font_box.currentFont().family(), "size": self.size.value() or None,
                    "bold": None if bold == Qt.CheckState.PartiallyChecked else bold == Qt.CheckState.Checked,
                    "italic": self.italic.isChecked(),
                    "color": None if self.own_colour.isChecked() else self.colour.name(),
                    "halo": self.halo.isChecked(), "halo_color": self.halo_colour.name(),
                    "halo_width": self.halo_width.value()}

    return _LabelStyleDialog


LabelStyleDialog = _label_style_dialog_class()
LayersPane.LabelStyleDialog = LabelStyleDialog


def campaign_tip(document, chunk, entry: dict) -> str:
    """The line of the tooltip of an elevation that is a campaign of a wall (a member of a group,
    :mod:`..engine.elevation_groups`): its group and its date; empty for one in no group."""
    from ..engine import elevation_groups as G

    found = G.group_of(document, chunk, entry.get("id")) if document is not None else None
    if found is None:
        return ""
    _ref, group = found
    record = next(m for m in group["members"] if m.get("chunk") == chunk.key and m.get("entry") == entry.get("id"))
    return "\n" + tr("Campagna del gruppo «{0}» ({1} campagne), data {2}", group.get("name") or group["id"],
                     len(group["members"]), record.get("date") or tr("non nota"))


def composite_tip(document, chunk, entry: dict) -> str:
    """The lines of the tooltip of a composite of campaigns (:mod:`..engine.elevation_composite`): how many
    campaigns and the threshold, and whether it is to be made again; empty for any other elevation."""
    if entry.get("kind") != "composite":
        return ""
    from ..engine import elevation_composite as C

    tip = "\n" + tr("Composito di {0} campagne: una più vecchia prende la cella se è più profonda di {1} m",
                     len(entry.get("sources") or []), f"{float(entry.get('threshold', C.DEEPER)):g}")
    try:
        stale = document is not None and C.is_stale(document, chunk, entry)
    except Exception:  # noqa: BLE001 - a broken record: the tree is shown all the same
        stale = False
    if stale:
        tip += "\n" + tr("Composito da rifare: una campagna è cambiata dopo che è stato fatto")
    return tip


# the drawings kept with an elevation, as rows under it in the workspace: (kind, label, icon)
ELEVATION_DRAWING_ROWS = (("units", "Unità stratigrafiche ({0})", "us"), ("quote", "Quote ({0})", "point"),
                          ("points", "Punti di misura ({0})", "probe"), ("lines", "Linee ({0})", "breakline"),
                          ("stones", "Pietre ({0})", "sam"))


def elevation_drawing_items(chunk, entry: dict) -> list:
    """The rows of the drawings kept with the elevation ``entry`` (:mod:`..engine.elevation_drawings`), one per kind
    drawn there with how many; a double click shows the elevation."""
    from ..engine.elevation_drawings import counts

    try:
        n = counts(chunk, entry["id"])
    except Exception:  # noqa: BLE001 - a broken record: the tree is shown all the same
        return []
    out = []
    for kind, label, name in ELEVATION_DRAWING_ROWS:
        if n.get(kind):
            it = QTreeWidgetItem([tr(label, n[kind])])
            it.setIcon(0, icon(name))
            it.setData(0, Qt.ItemDataRole.UserRole, ("elevation_drawings", chunk, entry))
            it.setToolTip(0, tr("Disegnati sul prospetto, nelle sue coordinate (u, v): doppio clic per vederlo"))
            out.append(it)
    return out
