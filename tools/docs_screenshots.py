"""Screenshots of the desktop guide (``docs/gui/``): the window of the program on the demo
project, its menus, bars and panes, in English and in Italian.

    QT_QPA_PLATFORM=offscreen PPG_RENDERER=software python tools/docs_screenshots.py [DEMO] [--out docs/img/gui]

``DEMO`` is the folder of the processed demo project (``ppg demo DEMO --process``), made when it is
missing. Every picture is written twice: ``<name>.png`` in English and ``<name>.it.png`` in
Italian, the name the Italian pages of the site pick by themselves (mkdocs-static-i18n). The
program runs with its own settings, plugins and home folder, so nothing of the user's is read or
written. The GNSS pictures come from a made-up flight over the demo (``tools/docs_gnss.py``), its photos given PPK
positions in memory only; the lists of the permanent stations are kept in ``DEMO/gnss_data``."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIZE = (1400, 860)  # the size of the screenshots of the tutorial
ORIENT_OUT = ROOT / "docs" / "img"  # the pictures of the orientation of a local system (docs/gui/processing.md)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("demo", nargs="?", type=Path, default=Path(tempfile.gettempdir()) / "ppg-docs-demo")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "img" / "gui")
    ap.add_argument("--lang", nargs="+", default=["en", "it"])
    ap.add_argument("--only", nargs="*", default=None, help="names of the pictures to make (default: all)")
    ap.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.worker:
        return _worker(args)
    project = args.demo / "scavo.ppg"
    if not project.exists():
        print(f"Demo project in {args.demo}")
        subprocess.run([sys.executable, "-m", "pyarchinit_photogrammetry.cli", "demo", str(args.demo), "--process"],
                       check=True)
    args.out.mkdir(parents=True, exist_ok=True)
    for lang in args.lang:
        home = Path(tempfile.mkdtemp(prefix="ppg-docs-home-"))
        screen = home / "screen.json"  # a tall screen: a long menu stays in one column, as on a desktop
        screen.write_text(json.dumps({"screens": [{"name": "docs", "x": 0, "y": 0, "width": 2560, "height": 2048,
                                                   "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
        env = dict(os.environ, PPG_LANG=lang, HOME=str(home), USERPROFILE=str(home), PPG_NO_UPDATE_CHECK="1",
                   PPG_PLUGINS_DIR=str(home / "plugins"), PPG_PLUGINS_ENVIRONMENT="0",
                   PPG_GNSS_DIR=str(args.demo / "gnss_data"),  # the lists of the permanent stations, read once
                   QT_QPA_PLATFORM=f"offscreen:configfile={screen}",
                   PPG_RENDERER=os.environ.get("PPG_RENDERER", "software"))
        cmd = [sys.executable, __file__, str(args.demo), "--out", str(args.out), "--worker", lang]
        if args.only:
            cmd += ["--only", *args.only]
        subprocess.run(cmd, check=True, env=env)
    return 0


# ---------------------------------------------------------------- in the window, one language
def _worker(args) -> int:
    from PySide6.QtCore import QPoint, QRect, QSettings, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
    from PySide6.QtWidgets import QApplication, QDialog, QDockWidget, QToolBar

    lang, out, only = args.worker, args.out, set(args.only or [])
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    app = QApplication.instance() or QApplication([sys.argv[0]])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      os.path.join(os.environ["HOME"], "settings"))
    app.setApplicationName("pyarchinit-photogrammetry")
    app.setOrganizationName("pyarchinit")
    app.setFont(QFont("Inter", 10))
    from pyarchinit_photogrammetry.core.document import Document
    from pyarchinit_photogrammetry.gui import i18n, install_translations, theme

    if not i18n.install(app):  # Italian: the buttons of Qt's own windows in Italian too, as in the program
        install_translations(app)
    theme.apply(app, "light")
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    def pump(ms: int = 200) -> None:
        end = time.monotonic() + ms / 1000
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)

    def wanted(name: str) -> bool:
        return not only or name in only

    def save(image, name: str, folder: Path | None = None) -> None:
        img = image.toImage() if hasattr(image, "toImage") else image
        path = (folder or out) / (f"{name}.png" if lang == "en" else f"{name}.{lang}.png")
        img.save(str(path), "PNG")
        _shrink(path, flat=not name.startswith("window"))
        print(f"  {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}  {img.width()}x{img.height()}")

    # dialogs opened by the actions are shown, taken and closed instead of waiting for the user
    taken: dict[str, QImage] = {}

    def fake_exec(self, *a):
        self.show()
        pump(300)
        from PySide6.QtWidgets import QLabel, QLineEdit

        for field in self.findChildren(QLineEdit) + self.findChildren(QLabel):  # the demo as in a home folder
            if str(args.demo) in field.text():
                field.setText(field.text().replace(str(args.demo), "~/ppg_demo"))
        pump(50)
        taken["last"] = self.grab().toImage()
        self.hide()
        return QDialog.DialogCode.Rejected

    QDialog.exec = fake_exec

    doc = Document.open(args.demo / "scavo.ppg")
    w = MainWindow(doc, autoconnect=False, check_updates=False)
    w.runner.show_dialog = False
    w.resize(*SIZE)
    w.show()
    pump(1500)
    for _ in range(50):  # the thumbnails of the photos come in the background
        pump(100)
    w._show_raster("dem")  # the DEM in its colours, as in the tutorial
    pump(800)
    import rasterio

    with rasterio.open(w.chunk.dem_path) as src:  # the cursor in the middle of the DEM: its values in the bar
        b = src.bounds
        cx, cy = b.left + 0.62 * (b.right - b.left), b.bottom + 0.55 * (b.top - b.bottom)
        cz = float(next(src.sample([(cx, cy)]))[0])
    w.ortho_view.mouse_world.emit(cx, cy, cz)
    pump(200)
    print(f"{lang}: {w.windowTitle()}")

    # ---- the window with the numbers of its areas
    if wanted("window-areas"):
        save(_areas(w, QPainter, QColor, QPen, QFont, QRect, QPoint, QDockWidget, QToolBar), "window-areas")

    # ---- the menus
    for name, path in _MENUS:
        if wanted(name):
            save(_menu_picture(w, path, pump, QImage, QPainter, QColor, QPen, QPoint, QRect), name)

    # ---- the top bar, the rail of the 2D view with a flyout open, and the icons of their buttons (the same in
    # every language)
    bars = {b.objectName(): b for b in w.findChildren(QToolBar)}
    if wanted("toolbar-workflow"):  # the top bar as far as its search field
        top = bars["workflow_toolbar"]
        right = max(x.geometry().right() for x in (top.widgetForAction(a) for a in top.actions()) if x is not None)
        save(top.grab(QRect(0, 0, min(right + 12, top.width()), top.height())), "toolbar-workflow")
    if wanted("toolbar-drawing"):
        save(_rail_picture(w, w.raster_rail, w.ortho_view, "draw", pump, QRect), "toolbar-drawing")
    if wanted("icons"):
        _icons(w, bars, out / "icons", lang)

    # a modal window opened by Qt itself (a question, a file dialog) is taken and closed
    from PySide6.QtCore import QTimer

    def close_modal() -> None:
        m = app.activeModalWidget()
        if m is not None:
            taken["modal"] = m.grab().toImage()
            m.close()

    guard = QTimer()
    guard.timeout.connect(close_modal)
    guard.start(400)

    # ---- the PyArchInit database of the demo: the pane, the units on the orthophoto, the layers
    w.pyarchinit_connect(config=str(args.demo / "pyarchinit" / "pyarchinit_DB_folder" / "config.cfg"))
    pump(500)
    w.set_project_site("Saggio dimostrativo")
    w.pyarchinit_load_units()
    pump(800)
    from PySide6.QtWidgets import QLabel

    for label in w.pa_pane.findChildren(QLabel):  # the database as it is in a home folder, not in this run's
        if str(args.demo) in label.text():
            label.setText(label.text().replace(str(args.demo), "~/ppg_demo"))

    def dock_of(widget):
        for d in w.findChildren(QDockWidget):
            if d.widget() is widget or (d.widget() is not None and d.widget().isAncestorOf(widget)):
                return d
        raise LookupError(widget)

    def pane_shot(widget, name: str) -> None:
        """The pane in front of its group, with the tabs of the group above it."""
        from PySide6.QtWidgets import QTabBar

        d = dock_of(widget)
        d.show()
        d.raise_()
        pump(400)
        r = d.geometry()
        for bar in w.findChildren(QTabBar):
            if bar.metaObject().className() != "QMainWindowTabBar" or not bar.isVisible():
                continue
            b = QRect(bar.mapTo(w, QPoint(0, 0)), bar.size())
            if b.left() < r.right() and b.right() > r.left() and abs(b.bottom() - r.top()) < 8:
                r = r.united(b)
        save(w.grab(r), name)

    panes = [("pane-workspace", w.workspace), ("pane-reference", w.reference), ("pane-layers", w.layers_pane),
             ("pane-photos", w.photos), ("pane-log", w.log_pane), ("pane-console", w.console),
             ("pane-pyarchinit", w.pa_pane), ("pane-proxies", w.proxies_pane), ("pane-multispectral", w.ms_pane),
             ("pane-thermal", w.thermal_pane)]

    def layers_ready() -> None:  # the units of PyArchInit open, the first one with its attributes
        tree = w.layers_pane.tree
        tree.collapseAll()
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            if item.text(0).startswith("US da PyArchInit") or "PyArchInit" in item.text(0):
                item.setExpanded(True)
                if item.childCount():
                    tree.setCurrentItem(item.child(0))
                    w.layers_pane._clicked(item.child(0), 0)
                break
        pump(300)

    w.resizeDocks([dock_of(w.photos)], [300], Qt.Orientation.Vertical)  # the names under the thumbnails
    pump(300)

    def tall_shot(widget, name: str, width: int = 400) -> None:
        """A pane of steps floated on its own and tall enough to show all of them."""
        d = dock_of(widget)
        d.setFloating(True)
        d.resize(width, 1240)
        pump(600)
        img = d.grab().toImage()
        bg = img.pixel(img.width() // 2, img.height() - 12)
        bottom = img.height() - 12  # the empty part under the last step left out
        while bottom > 200 and all(img.pixel(x, bottom) == bg for x in range(8, img.width() - 24, 2)):
            bottom -= 1
        save(img.copy(0, 0, img.width(), min(img.height(), bottom + 16)), name)
        d.setFloating(False)
        pump(400)

    def assistant_ready() -> None:
        """A conversation with a model on this computer (made up: no server is asked) and a script run."""
        from pyarchinit_photogrammetry.assistant.providers import Reply

        it = lang == "it"
        question = "Quanto è grande il DEM?" if it else "How large is the DEM?"
        cells = "celle" if it else "cells"
        script = ("import rasterio\n\nwith rasterio.open(chunk.dem_path) as src:\n"
                  f"    print(src.width, 'x', src.height, '{cells},', round(src.res[0], 3), 'm')")
        answer = (("Il DEM del chunk attivo copre la trincea a piena risoluzione. Per leggerne la dimensione "
                   "esatta e la cella:" if it else
                   "The DEM of the active chunk covers the trench at full resolution. To read its exact size "
                   "and cell:") + f"\n\n```python\n{script}\n```\n")

        class Shown:
            kind, model = "local", "qwen3-coder-30b"
            label = f"Locale · lmstudio · {model}" if it else f"Local · lmstudio · {model}"

            def complete(self, messages, tools=None, on_text=None, cancel=None):
                return Reply(answer, [], "end", {})

            def list_models(self):
                return [self.model]

            def check(self):
                return "ok"

        pane = w.assistant
        pane.set_provider(Shown())
        pane.ask(question)
        for _ in range(200):
            pump(50)
            if not pane.busy:
                break
        pane.open_in_editor(pane.scripts[-1])
        pane.run_editor()
        w.runner.wait()
        pump(300)

    for name, widget in panes:
        if wanted(name):
            if name == "pane-layers":
                layers_ready()
            if name in ("pane-multispectral", "pane-thermal"):
                tall_shot(widget, name)
            else:
                pane_shot(widget, name)
    if wanted("pane-assistant"):
        assistant_ready()
        dock = dock_of(w.assistant)
        w.resizeDocks([dock], [430], Qt.Orientation.Vertical)
        pane_shot(w.assistant, "pane-assistant")
        w.resizeDocks([dock], [230], Qt.Orientation.Vertical)
    for widget in (w.workspace, w.photos, w.pa_pane):  # the panes in front as at the start
        dock_of(widget).raise_()
    pump(300)

    # ---- the central views
    def view_shot(name: str) -> None:
        pump(1200)
        save(w.stack.grab(), name)

    if wanted("view-ortho-units"):
        w._show_raster("ortho")
        view_shot("view-ortho-units")
    if wanted("view-vertices"):  # the Vertici tool on US 1: its vertices and the middle of its sides
        w._show_raster("ortho")
        pump(400)
        view = w.ortho_view
        layer = next(n for n in view.layers if "PyArchInit" in n)
        item = view.layers[layer]["features"][0][0]
        w.set_draw_mode("vertices")
        view.begin_vertex_edit(item)
        r = item.sceneBoundingRect()
        view.fitInView(r.adjusted(-0.35 * r.width(), -0.9 * r.height(), 0.35 * r.width(), 0.9 * r.height()),
                       Qt.AspectRatioMode.KeepAspectRatio)
        view_shot("view-vertices")
        view.end_vertex_edit(commit=False)
        w.set_draw_mode("pan")
    if wanted("view-model"):
        w._show_model("model_textured")
        view_shot("view-model")
    if wanted("view-cloud"):
        w._show_model("point_cloud")
        view_shot("view-cloud")
    if wanted("view-photo"):
        w.open_photo(w.chunk.cameras[6])
        view_shot("view-photo")
    w._show_raster("dem")
    pump(300)

    # ---- windows opened by the commands
    def dialog_shot(name: str, call) -> None:
        taken.pop("last", None)
        taken.pop("modal", None)
        call()
        pump(600)
        img = taken.get("last") or taken.get("modal")
        if img is None:
            print(f"  {name}: no window")
            return
        save(img, name)

    def error_window() -> None:  # a real error: a project that is not where it was
        import traceback

        from pyarchinit_photogrammetry.gui.dialogs import ErrorDialog
        from pyarchinit_photogrammetry.gui.i18n import tr

        try:
            Document.open(args.demo / "scavo_spostato.ppg")
        except Exception as exc:  # noqa: BLE001 - shown as the program shows it
            ErrorDialog("Apertura progetto", tr("Impossibile aprire {0}: {1}", "scavo_spostato.ppg", exc),
                        traceback.format_exc(), parent=w).exec()

    def stones_window() -> None:  # Pietre (SAM) on the orthophoto, with a polygon selected (its area field shown)
        from shapely.geometry import box

        w._show_raster("ortho")
        pump(300)
        bounds = w.ortho_view.visible_world_bounds()
        w._sam_available = lambda then=None: True  # the dialog whether SAM is installed here or not
        w.selected_polygon = lambda: box(*bounds)
        try:
            w.draw_stones(bounds)
        finally:
            del w._sam_available, w.selected_polygon
            w._show_raster("dem")

    dialogs = [("dialog-error", error_window),
               ("dialog-raster-calculator", lambda: w.raster_calculator("dem - dem_prima", "differenza")),
               ("dialog-contours", w.contours),
               ("dialog-us-form", lambda: w.open_us_form("Saggio dimostrativo", "1", "1", "US")),
               ("dialog-align", w.align_photos), ("dialog-dense", w.build_dense), ("dialog-model", w.build_model),
               ("dialog-texture", w.build_texture), ("dialog-dem", w.build_dem), ("dialog-ortho", w.build_ortho),
               ("dialog-clean-cloud", w.clean_cloud), ("dialog-cut-model", lambda: w.cut_model()),
               ("dialog-batch", w.batch_process), ("dialog-nodes", w.show_nodes),
               ("dialog-relief", lambda: w.relief_visualisation()), ("dialog-volume", w.compute_volume),
               ("dialog-proxies", w.create_proxies), ("dialog-stones", stones_window)]
    for name, call in dialogs:
        if wanted(name):
            dialog_shot(name, call)

    # ---- GNSS: a made-up flight over the demo (tools/docs_gnss.py), its photos given PPK positions in memory only
    gnss_pictures = ("pane-gnss", "dialog-ppk-station", "dialog-ppk-ppp", "dialog-stations", "dialog-survey-crs",
                     "dialog-survey-crs-preview", "report-gnss")
    if any(wanted(n) for n in gnss_pictures):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import docs_gnss
        from pyarchinit_photogrammetry.gnss import heights, ppk
        from pyarchinit_photogrammetry.gui.ppk_dialog import PpkDialog
        from pyarchinit_photogrammetry.gui.stations_dialog import StationsDialog

        scene = docs_gnss.make_scene(w.chunk, args.demo / "scavo" / "photos", args.demo / "gnss")
        print(f"  GNSS: {scene.result['status']} against {scene.station.id}, {scene.distance_km:.1f} km")
        w._gnss_changed()
        pump(600)

        def neutral(widget) -> None:  # the demo as in a home folder, as fake_exec does
            from PySide6.QtWidgets import QLabel, QLineEdit

            for field in widget.findChildren(QLineEdit) + widget.findChildren(QLabel):
                if str(args.demo) in field.text():
                    field.setText(field.text().replace(str(args.demo), "~/ppg_demo"))

        def window_shot(dlg, name: str, ready=lambda: True, timeout: float = 90.0) -> None:
            dlg.show()
            end = time.monotonic() + timeout
            while time.monotonic() < end and not ready():
                pump(100)
            pump(500)
            neutral(dlg)
            pump(50)
            save(dlg.grab(), name)
            dlg.close()

        if wanted("pane-gnss"):
            tall_shot(w.gnss_pane, "pane-gnss", width=1100)  # wide: the table of the flights whole
        if wanted("dialog-ppk-station"):  # the permanent station nearby as the base
            dlg = PpkDialog(scene.mrk, w, ppk.work_folder(w.chunk), chunk=w.chunk)
            dlg._added = []  # the navigation files of the last run's base: none of this base
            dlg.station = scene.station
            dlg.base.set_paths([])
            dlg.from_station.setChecked(True)
            dlg._sources = None  # the list made again for the drone alone
            dlg._update()
            window_shot(dlg, "dialog-ppk-station", ready=lambda: not dlg._pending)
        if wanted("dialog-ppk-ppp"):  # the user's own base, placed by a static PPP
            dlg = PpkDialog(scene.mrk, w, ppk.work_folder(w.chunk), chunk=w.chunk)
            dlg.by_ppp.setChecked(True)
            dlg.base.set_paths([scene.base])
            dlg._update()
            window_shot(dlg, "dialog-ppk-ppp", ready=lambda: not dlg._pending)
        if wanted("dialog-stations"):
            dlg = StationsDialog(scene.lat, scene.lon, scene.when, parent=w)
            window_shot(dlg, "dialog-stations", ready=lambda: not dlg.loading)
        if wanted("dialog-survey-crs"):
            dialog_shot("dialog-survey-crs", w.gnss_survey_crs)
        if wanted("dialog-survey-crs-preview"):  # what the change would do, asked before it is done (and refused)
            w._save_sections = lambda: None  # the sections of the demo left as they are on disk
            taken.pop("last", None)
            w._set_survey_crs(heights.survey_crs(scene.lon, scene.lat, geoid=False))
            end = time.monotonic() + 300
            while "last" not in taken and time.monotonic() < end:
                pump(200)
            if "last" in taken:
                save(taken["last"], "dialog-survey-crs-preview")
            else:
                print("  dialog-survey-crs-preview: no window")
        if wanted("report-gnss"):
            from PySide6.QtCore import QSize

            from pyarchinit_photogrammetry.io.pdf_report import generate_pdf_report

            pdf = Path(tempfile.mkdtemp(prefix="ppg-docs-report-")) / "report.pdf"
            generate_pdf_report(w.doc, pdf, language=lang, chunks=[w.chunk])
            page = _pdf_page(pdf, ("GNSS", "PPK"), QSize)
            if page is not None:
                save(page, "report-gnss")
            else:
                print("  report-gnss: no page with the GNSS section")

    # ---- the start page (File > Pagina iniziale): its card whole, the panes put aside meanwhile
    if wanted("start-page"):
        from PySide6.QtWidgets import QWidget

        docks = [d for d in w.findChildren(QDockWidget) if d.isVisible()]
        for d in docks:
            d.hide()
        w.show_start_page()
        pump(800)
        card = w.start_page.findChild(QWidget, "card")
        r = QRect(card.mapTo(w.stack, QPoint(0, 0)), card.size()).adjusted(-24, -24, 24, 24)
        save(w.stack.grab(r.intersected(w.stack.rect())), "start-page")
        for d in docks:
            d.show()
    # ---- Orienta il sistema locale: a clone of the demo made LOCAL and tilted, next to the demo, deleted after
    if wanted("orient-dialog") or wanted("orient-preview"):
        _orient_shots(w, args.demo, pump, lambda img, name: save(img, name, ORIENT_OUT), wanted)
    # ---- free drawings in 3D: a clone of the demo with a few of them, deleted after
    if wanted("free-3d") or wanted("free-plan") or wanted("free-form"):
        _free_shots(w, args.demo, pump, lambda img, name: save(img, name, ORIENT_OUT), wanted)
    # ---- ties between chunks: a clone of the demo with a second campaign moved by a known error, deleted after
    if wanted("ties-dialog") or wanted("ties-common-points"):
        _ties_shots(w, args.demo, pump, save, wanted)
    # ---- stakes near known points: a clone of the demo with stake heads painted on its orthophoto and photos
    if wanted("stakes-dialog"):
        _stakes_shots(w, args.demo, pump, save)
    # ---- colour mask, water level, merged products: a clone of the demo with a pond and a second campaign
    if any(wanted(n) for n in ("colour-mask-dialog", "water-dialog", "mosaic-dialog", "mosaic-view")):
        _multi_survey_shots(w, args.demo, pump, save, wanted)

    guard.stop()
    w.setWindowModified(False)
    w.close()
    return 0


def _clone(demo: Path, name: str) -> Path:
    """A copy of the demo project in ``demo/<name>`` (an APFS clone when the disk allows it). Returns its folder."""
    import shutil

    folder = demo / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    for part in ("scavo.ppg", "scavo.ppg.files", "scavo"):
        source = demo / part
        if subprocess.run(["cp", "-cRp", str(source), str(folder / part)], capture_output=True).returncode != 0:
            if source.is_dir():
                shutil.copytree(source, folder / part)
            else:
                shutil.copy2(source, folder / part)
    return folder


def _free_shots(w, demo: Path, pump, save, wanted) -> None:
    """Free drawings on a clone of the demo: a line over the wall stub of the trench (its heights from the DEM every
    2 cm, as *Drappeggia sul modello* puts vertices on the surface), the outline of the top of the wall in a layer
    "Muri", a polygon on the floor and a point; then the 3D view, the plan with the Layer pane, the form of the
    polygon. The clone is deleted after; nothing is saved."""
    import shutil

    import numpy as np
    import rasterio

    from pyarchinit_photogrammetry.core import free_drawings as fd
    from pyarchinit_photogrammetry.core.document import Document

    folder = _clone(demo, "free_clone")
    try:
        doc = Document.open(folder / "scavo.ppg")
        w.set_document(doc)
        pump(1500)
        ch = w.chunk
        ox, oy = 2480000.0, 4500000.0  # the origin of the synthetic trench (testing.synthetic.make_scene)

        def on_dem(xy):
            with rasterio.open(ch.dem_path) as src:
                return [[x, y, float(v[0])] for (x, y), v in zip(xy, src.sample([(x, y) for x, y in xy]))]

        across = [(ox + 2.0, oy + y) for y in np.linspace(1.0, 1.8, 41)]
        fd.add(ch, "line", on_dem(across), name="Sezione sul muro")
        fd.set_layer(ch, "Muri", colour="#e53935")
        top = [(ox + 1.72, oy + 1.32), (ox + 2.28, oy + 1.32), (ox + 2.28, oy + 1.48), (ox + 1.72, oy + 1.48)]
        fd.add(ch, "polygon", on_dem(top), layer="Muri", name="USM 2", attributes={"materiale": "pietra"})
        floor = [(ox + 1.2, oy + 1.0), (ox + 1.6, oy + 1.0), (ox + 1.6, oy + 1.25), (ox + 1.2, oy + 1.25)]
        polygon = fd.add(ch, "polygon", on_dem(floor), name="Piano di calpestio")
        fd.add(ch, "point", on_dem([(ox + 2.6, oy + 1.8)]), name="Moneta")
        w._draw_free()
        pump(500)
        if wanted("free-3d"):
            from PySide6.QtWidgets import QDockWidget

            docks = [d for d in w.findChildren(QDockWidget) if d.isVisible()]
            for d in docks:
                d.hide()
            w._show_model("model_textured")
            w.model_view.cb_cams.setChecked(False)
            w.model_view.set_trackball_mode("never")
            w._draw_free_3d()
            pump(800)
            from PySide6.QtCore import Qt

            for _ in range(4):  # closer: the drawings in the trench fill the view
                w.model_view.canvas.view_key(Qt.Key.Key_Plus)
            pump(1500)
            save(w.stack.grab(), "free-3d")
            w.model_view.set_trackball_mode("auto")
            w.model_view.cb_cams.setChecked(True)
            for d in docks:
                d.show()
        if wanted("free-plan"):
            w._show_raster("ortho")
            pump(800)
            w._show_pane(w.left_tabs, w.layers_pane)
            from PySide6.QtWidgets import QDockWidget

            layers_dock = next(d for d in w.findChildren(QDockWidget) if d.isAncestorOf(w.layers_pane))
            others = [d for d in w.findChildren(QDockWidget) if d.isVisible() and d is not layers_dock]
            for d in others:  # the Layer pane beside the plan, nothing else (the panes below show folders)
                d.hide()
            view = w.ortho_view
            rect = None
            for name in [n for n in view.layer_order if n.startswith("Disegni 3D: ")]:
                r = view.layer_rect(name)
                rect = r if rect is None else rect.united(r)
            pump(800)  # the view laid out beside the pane first, then the zoom on the drawings
            view.zoom_to(rect, margin=0.4)
            pump(1500)
            save(w.grab(), "free-plan")
            for d in others:
                d.show()
        if wanted("free-form"):
            from pyarchinit_photogrammetry.gui.free_drawing_dialog import FreeDrawingDialog

            dlg = FreeDrawingDialog(w, ch, polygon)
            dlg.show()
            pump(800)
            save(dlg.grab(), "free-form")
            dlg.close()
        w.setWindowModified(False)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _ties_shots(w, demo: Path, pump, save, wanted) -> None:
    """*Aggancia chunk con legami* and *Punti in comune* on a clone of the demo: the chunk duplicated as a second
    campaign "2025" (its DEM and orthophoto copied, built where it was), then moved as a drone GPS would put it (1.5
    degrees, some decimetres); five ties on the trench, one of them 30 cm off. The dialog after *Controlla* (the wrong
    tie in red, robust weights; a stable height of 2025 on 2024 in its own table) and the two linked views with the
    residuals. The clone is deleted after; nothing is saved."""
    import shutil

    import numpy as np
    import rasterio

    from pyarchinit_photogrammetry.core import stamps
    from pyarchinit_photogrammetry.core.camera import Reference
    from pyarchinit_photogrammetry.core.document import Document
    from pyarchinit_photogrammetry.engine import stable_height, ties

    folder = _clone(demo, "ties_clone")
    try:
        doc = Document.open(folder / "scavo.ppg")
        a = doc.chunk
        a.label = "2024"
        b = doc.duplicate_chunk(a, label="2025")
        for m in b.markers:  # the second campaign: no control points, the drone's GPS only
            m.reference = Reference()
        for name in ("dem", "orthomosaic"):  # its rasters, built before it moved (to be rebuilt after the solve)
            target = b.data_dir / Path(a.product_path(name)).name
            b.data_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(a.product_path(name), target)
            b._set_product(name, target)
            stamps.stamp(b, name)
        with rasterio.open(a.dem_path) as src:
            left, bottom, right, top = src.bounds
        spots = [(0.25, 0.3), (0.75, 0.3), (0.5, 0.55), (0.25, 0.8), (0.75, 0.8)]
        for i, (fx, fy) in enumerate(spots, start=1):
            x, y = left + fx * (right - left), bottom + fy * (top - bottom)
            p = ties.world_to_internal(a, (x, y, None))
            q = p.copy()
            if i == 3:  # the wrong one: the point picked 30 cm away in the other campaign
                q[:2] += np.array([0.3, 0.0]) / float(a.scale)
            ties.add_tie(doc, a, p, b, q, name=f"P{i}")
        centre = np.array([(left + right) / 2, (bottom + top) / 2, 0.0])
        t = np.radians(1.5)
        moved = np.eye(4)  # 1.5 degrees about the middle of the trench and a shift, in the world of the chunk
        moved[:2, :2] = [[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]]
        moved[:3, 3] = centre - moved[:3, :3] @ centre + np.array([0.35, -0.2, 0.12])
        b.transform = moved @ np.asarray(b.transform, float)
        # a stable height of 2025 on 2024 (their DEMs on the ground that did not change): a row of *Quote stabili*
        stable_height.add(doc, stable_height.measure(doc, b, a))
        doc.chunk = a
        w.set_document(doc)
        pump(1500)
        w.tie_chunks()
        pump(600)
        dlg = w._live_ties_dialog()
        dlg.resize(1100, 900)
        dlg.c_robust.setChecked(True)  # Huber weights: the wrong tie alone stands out
        dlg.run_check()
        for _ in range(200):  # the check runs in the worker
            pump(100)
            if dlg.result is not None:
                break
        pump(400)
        if wanted("ties-dialog"):
            save(dlg.grab(), "ties-dialog")
        if wanted("ties-common-points"):
            cp = w.common_points()
            cp.resize(1400, 760)
            pump(1200)
            side = cp.sides[0]
            v = side.view
            cx, cy = (left + right) / 2, bottom + 0.55 * (top - bottom)
            cp.centre_on(side, cx, cy)
            pump(1200)
            save(cp.grab(), "ties-common-points")
            w._close_common_points()
        w._close_ties_dialog()
        pump(300)
        w.setWindowModified(False)
        w.set_document(Document.open(demo / "scavo.ppg"))  # the clone left: nothing writes into it after
        pump(800)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _stakes_shots(w, demo: Path, pump, save) -> None:
    """*Cerca picchetti* on a clone of the demo: four stake heads (5 cm, dark) painted on its orthophoto and on every
    aligned photo that sees them (projected through the cameras), a table of known points a few centimetres off as a
    GNSS survey gives them, one of them 0.4 m off (in red after the search); the window after *Cerca* with a head
    confirmed by the photos selected. The clone is deleted after; nothing is saved."""
    import shutil

    import cv2
    import numpy as np
    import rasterio
    from rasterio.windows import Window

    from pyarchinit_photogrammetry.core.document import Document
    from pyarchinit_photogrammetry.engine import stakes
    from pyarchinit_photogrammetry.markers.refine import _pixels_per_metre

    folder = _clone(demo, "stakes_clone")
    try:
        doc = Document.open(folder / "scavo.ppg")
        ch = doc.chunk
        diameter = 0.05
        with rasterio.open(ch.dem_path) as src:
            left, bottom, right, top = src.bounds
            spots = [(0.15, 0.15), (0.88, 0.2), (0.8, 0.78), (0.18, 0.8)]  # the ground around the trench
            heads = []
            for fx, fy in spots:
                x, y = left + fx * (right - left), bottom + fy * (top - bottom)
                heads.append((x, y, float(next(src.sample([(x, y)]))[0])))
        with rasterio.open(ch.product_path("orthomosaic"), "r+") as src:
            cell = abs(src.res[0])
            r = int(np.ceil(diameter / cell)) + 2
            for x, y, _z in heads:
                col, row = ~src.transform * (x, y)
                win = Window(int(col) - r, int(row) - r, 2 * r + 1, 2 * r + 1)
                data = np.ascontiguousarray(np.moveaxis(src.read([1, 2, 3], window=win), 0, -1))
                centre = (int(round((col - 0.5 - win.col_off) * 16)), int(round((row - 0.5 - win.row_off) * 16)))
                cv2.circle(data, centre, int(round(diameter / 2 / cell * 16)), (38, 34, 30), -1, cv2.LINE_AA, 4)
                src.write(np.moveaxis(data, -1, 0), [1, 2, 3], window=win)
        axes = stakes._plane_axes(ch)
        internals = ch.to_internal(np.array(heads, float))
        for cam in ch.aligned_cameras:
            img = cv2.imread(str(cam.path), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
            if img is None:
                continue
            px, depth = cam.project(ch.sensor(cam), internals)
            drawn = False
            for X, (u, v), d in zip(internals, px, depth):
                if d <= 0 or not (0 <= u < img.shape[1] and 0 <= v < img.shape[0]):
                    continue
                ppm = _pixels_per_metre(ch, cam, X, *axes) / max(float(ch.scale), 1e-12)
                centre = (int(round((u - 0.5) * 16)), int(round((v - 0.5) * 16)))
                cv2.circle(img, centre, max(16, int(round(diameter / 2 * ppm * 16))), (30, 34, 38), -1, cv2.LINE_AA, 4)
                drawn = True
            if drawn:
                cv2.imwrite(str(cam.path), img, [cv2.IMWRITE_JPEG_QUALITY, 97])
        offsets = [(0.03, -0.02), (-0.02, 0.04), (-0.4, 0.05), (0.01, 0.03)]  # the third point given 40 cm off
        table = folder / "punti_noti.csv"
        lines = ["nome,x,y,z,precisione"]
        for i, ((x, y, z), (dx, dy)) in enumerate(zip(heads, offsets), start=1):
            lines.append(f"CS{i},{x + dx:.3f},{y + dy:.3f},{z:.3f},0.03")
        table.write_text("\n".join(lines) + "\n", encoding="utf-8")
        w.set_document(doc)
        pump(1500)
        dlg = w.find_stakes()
        dlg.resize(1400, 720)
        dlg.set_csv(table)
        dlg.s_radius.setValue(1.0)
        dlg.search()
        for _ in range(300):  # the search runs in the worker
            pump(100)
            if dlg.proposals:
                break
        dlg.e_file.setText("~/ppg_demo/punti_noti.csv")
        confirmed = [p.point.name for p in dlg.proposals if p.best is not None and not p.best.ortho_only]
        dlg.select(confirmed[:1] or [dlg.proposals[0].point.name])
        dlg.wait_preview()
        pump(600)
        save(dlg.grab(), "stakes-dialog")
        w._close_stakes_dialog()
        pump(300)
        w.setWindowModified(False)
        w.set_document(Document.open(demo / "scavo.ppg"))  # the clone left: nothing writes into it after
        pump(800)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _multi_survey_shots(w, demo: Path, pump, save, wanted) -> None:
    """*Maschera dal colore*, *Livello dell'acqua e rifrazione* and *Ortofoto e DEM uniti* on a clone of the demo: a
    blue pond painted on the ground of its orthophoto, the mask of its colour, the level measured from its edge; the
    chunk duplicated as a second campaign "2025" (its orthophoto copied and warmed, so the merge shows which cells come
    from it) and the two merged with an area each. The clone is deleted after; nothing is saved."""
    import shutil

    import cv2
    import numpy as np
    import rasterio
    from shapely.geometry import box

    from pyarchinit_photogrammetry.core import stamps
    from pyarchinit_photogrammetry.core.document import Document
    from pyarchinit_photogrammetry.engine import mosaic

    def wait() -> None:
        for _ in range(600):
            pump(100)
            if not w.runner.busy:
                break
        pump(400)

    folder = _clone(demo, "multi_clone")
    try:
        doc = Document.open(folder / "scavo.ppg")
        a = doc.chunk
        a.label = "2024"
        with rasterio.open(a.dem_path) as src:
            left, bottom, right, top = src.bounds
        pond = (left + 0.84 * (right - left), bottom + 0.22 * (top - bottom))  # on the ground beside the trench
        with rasterio.open(a.product_path("orthomosaic"), "r+") as src:
            cell = abs(src.res[0])
            data = np.ascontiguousarray(np.moveaxis(src.read([1, 2, 3]), 0, -1))
            col, row = ~src.transform * pond
            axes = (int(round(0.22 / cell * 16)), int(round(0.14 / cell * 16)))
            cv2.ellipse(data, (int(round(col * 16)), int(round(row * 16))), axes, 20, 0, 360, (40, 110, 160), -1,
                        cv2.LINE_AA, 4)
            src.write(np.moveaxis(data, -1, 0), [1, 2, 3])
            factors = src.overviews(1)
            if factors:  # the reduced copies (the preview of the mask, the 2D view) see the pond too
                from rasterio.enums import Resampling

                src.build_overviews(factors, Resampling.average)
        b = doc.duplicate_chunk(a, label="2025")
        for name in ("dem", "orthomosaic"):
            target = b.data_dir / Path(a.product_path(name)).name
            b.data_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(a.product_path(name), target)
            b._set_product(name, target)
            stamps.stamp(b, name)
        with rasterio.open(b.product_path("orthomosaic"), "r+") as src:  # the other campaign: warmer light
            rgb = src.read([1, 2, 3]).astype(np.float32)
            rgb[0] *= 1.12
            rgb[2] *= 0.82
            src.write(np.clip(rgb, 0, 255).astype(np.uint8), [1, 2, 3])
            factors = src.overviews(1)
            if factors:
                from rasterio.enums import Resampling

                src.build_overviews(factors, Resampling.average)
        doc.chunk = a
        w.set_document(doc)
        pump(1500)
        w._show_raster("ortho")
        pump(800)
        mask = w.open_colour_mask()
        mask.resize(760, mask.height())  # the buttons with their whole text
        mask.sampled(np.array([pond]))
        mask.s_opening.setValue(0.02)
        pump(800)
        mask.update_preview()
        if wanted("colour-mask-dialog"):
            save(mask.grab(), "colour-mask-dialog")
        mask.create()
        wait()
        layer = next(iter(fd_layers(a)), None)
        w._close_colour_mask_dialog()
        water = w.open_water()
        water.resize(780, water.height())
        if layer is not None:
            water.r_layer.setChecked(True)
            water.c_layer.setCurrentText(layer)
        water.measure()
        wait()
        if wanted("water-dialog"):
            save(water.grab(), "water-dialog")
        w._close_water_dialog()
        dlg = w.open_mosaic()
        dlg.resize(760, 640)
        dlg.set_order(["2024", "2025"])
        mid_x = (left + right) / 2
        dlg.set_area(a.key, box(left + 0.12 * (right - left), bottom + 0.15 * (top - bottom), mid_x,
                                bottom + 0.85 * (top - bottom)), _drawn())
        dlg.set_area(b.key, box(mid_x, bottom + 0.15 * (top - bottom), left + 0.88 * (right - left),
                                bottom + 0.85 * (top - bottom)), _drawn())
        dlg.table.selectRow(1)
        pump(600)
        if wanted("mosaic-dialog"):
            save(dlg.grab(), "mosaic-dialog")
        dlg.build()
        wait()
        w._close_mosaic_dialog()
        pump(600)
        assert mosaic.mosaics_of(doc), "the merged product was not built"
        w._show_coords(left + 0.7 * (right - left), bottom + 0.5 * (top - bottom), None)
        from PySide6.QtCore import Qt

        for item in w.workspace._walk():  # the chunks closed: the node of the merged products in sight
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if data and data[0] == "chunk":
                item.setExpanded(False)
        pump(400)
        if wanted("mosaic-view"):
            save(w.grab(), "mosaic-view")
        w.setWindowModified(False)
        w.set_document(Document.open(demo / "scavo.ppg"))  # the clone left: nothing writes into it after
        pump(800)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _drawn() -> str:
    from pyarchinit_photogrammetry.gui.i18n import tr

    return tr("disegnata")


def fd_layers(chunk) -> list[str]:
    from pyarchinit_photogrammetry.gui.water_dialog import polygon_layers

    return polygon_layers(chunk)


def _orient_clone(demo: Path) -> Path:
    """A copy of the demo project in ``demo/orient_clone`` (an APFS clone when the disk allows it), made LOCAL and
    tilted by 12 degrees as a survey without coordinates comes out of the alignment. Returns the project file."""
    import shutil

    import numpy as np

    from pyarchinit_photogrammetry.core import crs as crs_mod
    from pyarchinit_photogrammetry.core.camera import Reference
    from pyarchinit_photogrammetry.core.document import Document

    folder = demo / "orient_clone"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    for name in ("scavo.ppg", "scavo.ppg.files", "scavo"):
        source = demo / name
        if subprocess.run(["cp", "-cRp", str(source), str(folder / name)], capture_output=True).returncode != 0:
            if source.is_dir():
                shutil.copytree(source, folder / name)
            else:
                shutil.copy2(source, folder / name)
    doc = Document.open(folder / "scavo.ppg")
    ch = doc.chunk
    for m in ch.markers:  # no coordinates: the markers stay where the photos put them
        m.reference = Reference()
    for c in ch.cameras:
        c.reference = Reference()
    ch.crs = crs_mod.LOCAL
    t0 = np.array(ch.transform, float)
    t0[:3, 3] -= np.floor(t0[:3, 3] / 1000.0) * 1000.0
    t0[2, 3] -= np.floor(t0[2, 3] / 100.0) * 100.0

    def turn(axis, deg):
        a = np.asarray(axis, float) / np.linalg.norm(axis)
        t = np.radians(deg)
        k = np.array([[0.0, -a[2], a[1]], [a[2], 0.0, -a[0]], [-a[1], a[0], 0.0]])
        return np.eye(3) + np.sin(t) * k + (1 - np.cos(t)) * k @ k

    bad = np.eye(4)  # 12 degrees of tilt towards 40, turned by 35 about z, and a few metres off
    bad[:3, :3] = turn([np.cos(np.radians(40)), -np.sin(np.radians(40)), 0.0], 12.0) @ turn([0, 0, 1], 35.0)
    bad[:3, 3] = (3.0, -2.0, 1.5)
    ch.transform = bad @ t0
    doc.save()
    return folder / "scavo.ppg"


def _orient_shots(w, demo: Path, pump, save, wanted) -> None:
    """*Orienta il sistema locale* on the tilted clone: the dialog with A, B and C taken on the floor of the trench and
    its summary, then the 3D view with the axes it previews. The clone is deleted after."""
    import shutil

    import numpy as np

    from pyarchinit_photogrammetry.core.document import Document
    from pyarchinit_photogrammetry.io.mesh_ply import read_mesh

    project = _orient_clone(demo)
    try:
        doc = Document.open(project)
        w.set_document(doc)
        pump(1500)
        ch = w.chunk
        xyz = ch.to_world(read_mesh(ch.product_path("model")).xyz)
        centre = xyz.mean(axis=0)
        _u, _s, vt = np.linalg.svd(xyz - centre, full_matrices=False)
        reach = np.percentile(np.abs((xyz - centre) @ vt[:2].T), 80, axis=0)

        def on_model(p):  # the vertex of the model nearest to p
            return xyz[int(np.argmin(np.linalg.norm(xyz - p, axis=1)))]

        a = on_model(centre)
        b = on_model(centre + reach[0] * vt[0])
        c = on_model(centre + reach[1] * vt[1])
        w._show_model("model_textured")
        pump(800)
        w.orient_local()
        pump(600)
        dlg = w._orient_dialog
        for label, p in (("A", a), ("B", b), ("C", c)):
            dlg.set_point(label, p)
        pump(800)
        if wanted("orient-dialog"):
            dlg.adjustSize()
            pump(300)
            save(dlg.grab(), "orient-dialog")
        if wanted("orient-preview"):  # the view alone and large, without the cameras: the axes in sight
            from PySide6.QtWidgets import QDockWidget

            docks = [d for d in w.findChildren(QDockWidget) if d.isVisible()]
            for d in docks:
                d.hide()
            dlg.move(w.geometry().right() + 40, w.geometry().top())  # out of the picture
            w.model_view.cb_cams.setChecked(False)
            pump(600)
            from PySide6.QtCore import Qt

            w.model_view.set_trackball_mode("never")  # the sphere would hide the axes
            for _ in range(3):  # closer: the trench and the axes fill the view
                w.model_view.canvas.view_key(Qt.Key.Key_Plus)
            pump(1500)
            save(w.stack.grab(), "orient-preview")
            w.model_view.set_trackball_mode("auto")
            w.model_view.cb_cams.setChecked(True)
            for d in docks:
                d.show()
        w._close_orient_dialog()
        pump(300)
        w.setWindowModified(False)
    finally:
        shutil.rmtree(project.parent, ignore_errors=True)


def _pdf_page(path: Path, words: tuple[str, ...], QSize):
    """The first page of the PDF ``path`` that has all ``words``, drawn at about 130 dpi; None when none has them."""
    from PySide6.QtPdf import QPdfDocument

    doc = QPdfDocument()
    doc.load(str(path))
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPainter

    for i in range(doc.pageCount()):
        if all(word in doc.getAllText(i).text() for word in words):
            size = doc.pagePointSize(i)
            page = doc.render(i, QSize(int(size.width() * 1.8), int(size.height() * 1.8)))
            paper = page.copy()
            paper.fill(Qt.GlobalColor.white)  # the page is drawn on nothing: on white, as on paper
            painter = QPainter(paper)
            painter.drawImage(0, 0, page)
            painter.end()
            return paper
    return None


def _rail_picture(w, rail, view, group: str, pump, QRect):
    """The rail of a view with the flyout of ``group`` open, cut from the view."""
    rail.open(group)
    pump(300)
    right = max(rail.geometry().right(), rail.flyout.geometry().right()) + 10
    bottom = max(rail.groups[k].button.geometry().bottom() for k in rail.groups) + rail.geometry().top()
    bottom = max(bottom, rail.flyout.geometry().bottom()) + 10
    picture = view.grab(QRect(0, 0, min(right, view.width()), min(bottom, view.height())))
    rail.close()
    pump(100)
    return picture


def _icons(w, bars, folder: Path, lang: str) -> None:
    """The icon of every button of the top bar, of the steps of its workflow menu, of the drawing tools and
    of the groups of the rail of the 2D view, 20 px at twice the resolution, named by the Italian text of the button
    (written once, in the Italian run); ``icons.json`` lists names and texts."""
    import re
    import unicodedata

    from PySide6.QtCore import QSize

    from pyarchinit_photogrammetry.gui.icons import icon

    folder.mkdir(parents=True, exist_ok=True)
    listed = {}
    index = folder / "icons.json"
    if index.exists():
        listed = json.loads(index.read_text(encoding="utf-8"))

    made: dict[str, set] = {}  # the buttons there are now: entries of buttons no longer there go

    def keep(group: str, n, text: str, name: str, qicon) -> None:
        made.setdefault(group, set()).add(str(n))
        entry = listed.setdefault(group, {}).setdefault(str(n), {})
        entry[lang] = text
        if lang == "it":
            slug = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
            slug = re.sub(r"[^a-z0-9]+", "-", slug.lower()).strip("-") or f"{group}-{n}"
            entry["file"] = f"{slug}.png"
            qicon.pixmap(QSize(40, 40)).save(str(folder / f"{slug}.png"), "PNG")

    for key in ("workflow_toolbar", "drawing_toolbar"):
        for n, a in enumerate(bars[key].actions()):
            if a.isSeparator() or a.icon().isNull():
                continue
            keep(key, n, (a.toolTip() or a.text()).replace("&", "").split("\n")[0], a.text().replace("&", ""), a.icon())
    from pyarchinit_photogrammetry.gui.i18n import tr

    keep("top", "search", tr("Cerca un comando... ({0})", "Ctrl+K"), "search", icon("search"))
    for key, it, en in (("step_done", "passo fatto", "step done"), ("step_todo", "passo da fare", "step to do")):
        keep("workflow_menu", key, it if lang == "it" else en, it, icon(key))  # what the menu shows of a step
    for key, g in w.raster_rail.groups.items():  # the groups of the rail of the 2D view
        keep("rail_2d", key, g.title, "rail-" + key, g.button.icon())
    listed = {g: {n: e for n, e in entries.items() if n in made.get(g, ())} for g, entries in listed.items()
              if g in made}
    index.write_text(json.dumps(listed, ensure_ascii=False, indent=1), encoding="utf-8")


# the menus of the guide: (picture, titles from the menu bar down to the submenu shown open)
_MENUS = [
    ("menu-file", ["File"]),
    ("menu-file-export", ["File", "Esporta"]),
    ("menu-file-import", ["File", "Importa"]),
    ("menu-edit", ["Modifica"]),
    ("menu-workflow", ["Flusso di lavoro"]),
    ("menu-workflow-cleaning", ["Flusso di lavoro", "Pulizia e ritaglio"]),
    ("menu-workflow-region", ["Flusso di lavoro", "Regione di ricostruzione"]),
    ("menu-tools", ["Strumenti"]),
    ("menu-tools-target", ["Flusso di lavoro", "Marker e riferimenti"]),
    ("menu-tools-diagnostics", ["Flusso di lavoro", "Controllo dell'allineamento"]),
    ("menu-tools-masks", ["Strumenti", "Foto e maschere", "Maschere delle foto"]),
    ("menu-tools-drawing", ["Strumenti", "Disegno"]),
    ("menu-tools-patch", ["Strumenti", "Ortofoto", "Patch dell'ortofoto (assegna immagini)"]),
    ("menu-tools-classification", ["Strumenti", "Nuvola e modello", "Classificazione della nuvola"]),
    ("menu-tools-sam", ["Strumenti", "Disegno", "Segment Anything (SAM)"]),
    ("menu-tools-multispectral", ["Strumenti", "Multispettrale"]),
    ("menu-tools-thermal", ["Strumenti", "Termico"]),
    ("menu-tools-satellite", ["Strumenti", "Immagini satellitari"]),
    ("menu-pyarchinit", ["PyArchInit"]),
    ("menu-qgis", ["QGIS"]),
    ("menu-view", ["Vista"]),
    ("menu-view-panes", ["Vista", "Pannelli"]),
    ("menu-help", ["Aiuto"]),
]


def _shrink(path: Path, flat: bool) -> None:
    """The PNG written again smaller: a menu, a bar or a dialog in 256 colours (they have few), a
    window with photos and rasters in 256 colours with dithering."""
    from PIL import Image

    im = Image.open(path).convert("RGB")
    dither = Image.Dither.NONE if flat else Image.Dither.FLOYDSTEINBERG
    im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=dither).save(path, "PNG", optimize=True)


def _find(actions, title: str):
    """The action of ``title`` (the Italian text of the code) among ``actions``, in any language."""
    from pyarchinit_photogrammetry.gui.i18n import tr

    names = {title, tr(title), tr("&" + title)}
    for a in actions:
        text = a.text().replace("&", "")
        if text in {n.replace("&", "") for n in names}:
            return a
    raise LookupError(f"no menu {title!r} among {[a.text() for a in actions]}")


def _menu_picture(w, path, pump, QImage, QPainter, QColor, QPen, QPoint, QRect):
    """The menu bar with the menu of ``path[0]`` open under its title and, for a longer path,
    the submenus open to its right, as they cascade in the window."""
    mb = w.menuBar()
    top = _find(mb.actions(), path[0])
    mb.setActiveAction(top)  # the title highlighted and its menu open
    pump(250)
    menu = top.menu()
    bar = mb.grab()
    title = mb.actionGeometry(top)
    layers = []  # (image, x, y) in the picture
    x, y = title.x(), mb.height()
    current = menu
    for depth, name in enumerate(path[1:], 1):
        act = _find(current.actions(), name)
        current.setActiveAction(act)  # the item of the submenu highlighted
        pump(150)
        layers.append((current.grab().toImage(), x, y))
        item = current.actionGeometry(act)
        x, y = x + current.width() - 4, y + item.y() - 4
        sub = act.menu()
        current.hide()
        sub.popup(w.mapToGlobal(QPoint(0, 0)))
        pump(250)
        current = sub
    layers.append((current.grab().toImage(), x, y))
    current.hide()
    menu.hide()
    mb.setActiveAction(None)
    pump(100)
    pad = 16
    if len(path) > 1:  # a submenu on its own: the section of the guide names where it is
        layers = [(layers[-1][0], 0, 0)]
        bar = None
    width = max(title.right() + pad if bar is not None else 0, max(lx + img.width() for img, lx, _ in layers) + pad)
    height = max(ly + img.height() for img, _lx, ly in layers) + pad
    if bar is not None:  # as wide as the titles of the bar: none of them cut
        titles = mb.actionGeometry([a for a in mb.actions() if a.isVisible()][-1]).right() + pad
        width = min(max(width, titles), mb.width())
    pic = QImage(width, height, QImage.Format.Format_RGB32)
    pic.fill(QColor("#ffffff"))
    p = QPainter(pic)
    if bar is not None:
        p.drawPixmap(0, 0, bar, 0, 0, width, mb.height())
        p.setPen(QPen(QColor("#d0d4dc"), 1))
        p.drawLine(0, mb.height() - 1, width, mb.height() - 1)
    for img, lx, ly in layers:
        for k, alpha in ((6, 18), (4, 26), (2, 40)):  # a soft shadow under the menu
            p.fillRect(QRect(lx + k, ly + k, img.width(), img.height()), QColor(0, 0, 0, alpha))
        p.drawImage(lx, ly, img)
        p.setPen(QPen(QColor("#b8bec9"), 1))
        p.drawRect(QRect(lx, ly, img.width() - 1, img.height() - 1))
    p.end()
    return pic


def _areas(w, QPainter, QColor, QPen, QFont, QRect, QPoint, QDockWidget, QToolBar):
    """The window with the numbers of its areas (the table of *The window* in the guide)."""
    img = w.grab().toImage()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def at(widget, where: str = "right"):
        r = QRect(widget.mapTo(w, QPoint(0, 0)), widget.size())
        if where == "right":
            return QPoint(r.right() - 22, r.center().y())
        if where == "title":
            return QPoint(r.right() - 70, r.top() + 14)
        return r.center()

    def last_button(bar):
        widgets = [bar.widgetForAction(a) for a in bar.actions()]
        right = max((b.geometry().right() for b in widgets if b is not None and b.isVisible()),
                    default=bar.width() - 40)
        r = QRect(bar.mapTo(w, QPoint(0, 0)), bar.size())
        return QPoint(min(r.left() + right + 26, w.width() - 20), r.center().y())

    mb = w.menuBar()
    last = mb.actionGeometry(mb.actions()[-1])
    marks = [QPoint(mb.mapTo(w, QPoint(last.right() + 28, mb.height() // 2)))]
    bars = {b.objectName(): b for b in w.findChildren(QToolBar)}
    rail = w.raster_rail  # the rail of the 2D view: the number under its last group
    last_group = list(rail.groups.values())[-1].button
    below = last_group.mapTo(w, QPoint(last_group.width() // 2, last_group.height() + 24))
    marks += [last_button(bars["workflow_toolbar"]), below if rail.isVisible() else None]
    from PySide6.QtWidgets import QTabBar

    central = QRect(w.centralWidget().mapTo(w, QPoint(0, 0)), w.centralWidget().size())
    groups = {}  # the tab bars of the groups of panes, by side
    for bar in w.findChildren(QTabBar):
        if bar.metaObject().className() != "QMainWindowTabBar" or not bar.isVisible() or bar.count() < 2:
            continue
        r = QRect(bar.mapTo(w, QPoint(0, 0)), bar.size())
        side = "left" if r.right() <= central.left() else "right" if r.left() >= central.right() else "bottom"
        groups[side] = (bar, r)

    def after_tabs(bar, r):
        end = bar.tabRect(bar.count() - 1).right() + 24
        return QPoint(r.left() + min(end, r.width() - 16), r.center().y())

    tabs = w.tabs.tabBar()
    r = QRect(tabs.mapTo(w, QPoint(0, 0)), tabs.size())
    marks += [after_tabs(*groups["left"]) if "left" in groups else None,
              QPoint(r.left() + tabs.tabRect(tabs.count() - 1).right() + 26, r.center().y()),
              after_tabs(*groups["bottom"]) if "bottom" in groups else None,
              QPoint(groups["right"][1].right() - 64, groups["right"][1].bottom() + 16) if "right" in groups else None]
    sb = w.statusBar()
    marks += [QPoint(sb.mapTo(w, QPoint(0, 0)).x() + 300, sb.mapTo(w, QPoint(0, 0)).y() + sb.height() // 2)]
    font = QFont("Inter", 11)
    font.setBold(True)
    p.setFont(font)
    for n, c in enumerate(marks, 1):
        if c is None:
            continue
        p.setPen(QPen(QColor("#ffffff"), 2))
        p.setBrush(QColor("#e65100"))
        p.drawEllipse(c, 13, 13)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRect(c.x() - 13, c.y() - 13, 26, 26), 0x0084, str(n))  # AlignCenter
    p.end()
    return img


if __name__ == "__main__":
    sys.exit(main())
