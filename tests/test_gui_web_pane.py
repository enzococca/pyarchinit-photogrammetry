"""The pane *Pubblica sul web*: the survey as a web site built, looked at and kept with the project from the window.
A copy of the processed synthetic trench (a synthetic place in Gauss-Boaga, no real site)."""
from __future__ import annotations

import http.client
import json
import os
import shutil
import socket
import tempfile
import threading
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def project(processed, tmp_path_factory):
    """A copy of the processed trench (orthophoto, DEM, model; no drawings): the path of its project file."""
    doc = processed[0]
    base = tmp_path_factory.mktemp("web") / "progetto"
    base.mkdir()
    shutil.copy2(doc.path, base / doc.path.name)
    shutil.copytree(doc.files_dir, base / doc.files_dir.name)
    return base / doc.path.name


@pytest.fixture
def win(qapp, project, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.gui import web_pane
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    doc = ppg.Document.open(project)
    doc.meta.pop("web_site", None)
    doc.meta.pop("sito", None)
    for ch in doc.chunks:
        ch.meta.pop("drawings", None)
    doc.save()
    opened: list = []
    monkeypatch.setattr(web_pane.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    w = MainWindow(doc, autoconnect=False)
    said: list = []
    w.said, w.opened = said, opened
    monkeypatch.setattr(w, "_warn", lambda text: said.append(("warn", text)))
    monkeypatch.setattr(w, "_error", lambda summary, details="", logged=True: said.append(("error", summary)))
    w.runner.show_dialog = False
    w.resize(1400, 900)
    w.show()
    qapp.processEvents()
    yield w
    w.web.close()
    w.setWindowModified(False)
    w.close()


def _settle(qapp):
    for _ in range(3):
        qapp.processEvents()


def _front(w, qapp):
    w.show_web_pane()
    _settle(qapp)
    return w.web_pane


def _get(port, path, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", path, headers=headers or {})
        r = conn.getresponse()
        return r.status, dict((k.lower(), v) for k, v in r.getheaders()), r.read()
    finally:
        conn.close()


def _port_free(port) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _preview_threads():
    return [t for t in threading.enumerate() if t.name == "ppg-site-preview"]


def _build(w, qapp, pane, folder, products=("orthomosaic", "dem")):
    for key, c in pane.products.items():
        c.setChecked(key in products)
    pane.texture.setCurrentIndex(pane.texture.findData(1024))
    pane.folder.setText(str(folder))
    assert pane.b_build.isEnabled(), pane.states["contents"].text()
    assert w.web.build()
    assert pane.step_states["build"] == "running"
    w.runner.wait()
    _settle(qapp)
    assert not w.said, w.said


def test_pane_from_the_menu_and_from_vista_pannelli(win, qapp):
    from pyarchinit_photogrammetry.gui.command_search import clean, menu_commands

    w = win
    dock = w.panes.dock(w.web_pane)
    assert dock.objectName() == "pane_web" and dock.isFloating() is False
    wanted = clean("Sito web (Pubblica sul web)...")
    act = next(a for a in menu_commands(w.menuBar()).values() if clean(a.text()) == wanted)
    assert act in w.export_menu.actions()
    dock.close()
    _settle(qapp)
    assert dock.isHidden()
    act.trigger()  # File > Esporta > Sito web
    _settle(qapp)
    assert not dock.isHidden() and w.panes.groups["left"].currentWidget() is w.web_pane
    menu = {a.text(): a for a in w.panes.menu.actions() if a.text()}
    assert dock.close()
    _settle(qapp)
    assert not menu["Pubblica sul web"].isChecked()
    menu["Pubblica sul web"].trigger()  # Vista > Pannelli > Pubblica sul web
    _settle(qapp)
    assert not dock.isHidden() and menu["Pubblica sul web"].isChecked()


def test_the_texture_of_a_site_of_another_version(win, qapp):
    """Up to 2.5.0 a page of 4096 pixels could be chosen: the largest there is now, not the default."""
    pane = _front(win, qapp)
    for saved, now in ((4096, 2048), (8192, 2048), (2048, 2048), (1500, 1024), (200, 512), (0, 0), (None, 0)):
        win.doc.meta["web_site"] = {"folder": "s", "options": {"products": ["model"],
                                                                 "model_texture": saved}}
        pane.set_document(win.doc)
        assert (pane.options()["model_texture"] or 0) == now, saved


def test_only_the_products_a_chunk_has(win, qapp):
    w = win
    pane = _front(w, qapp)
    assert [ch.label for ch in pane.chosen_chunks()] == [w.chunk.label]  # every chunk with something: the one
    assert pane.products["orthomosaic"].isEnabled() and pane.products["dem"].isEnabled()
    assert pane.products["model"].isEnabled()
    assert not pane.products["units"].isEnabled() and not pane.products["drawings"].isEnabled()
    assert pane.options()["products"] == ["orthomosaic", "dem", "model"]
    assert pane.frame_local.isChecked() and pane.options()["frame"] == "local"
    assert pane.options()["languages"] == ["it", "en"] and pane.options()["quality"] == 85
    assert pane.options()["model_texture"] == 1024
    assert Path(pane.folder.text()) == Path(w.doc.path).parent / "project_sito_web"  # beside the project
    assert pane.step_states == {"contents": "done", "build": "todo", "preview": "todo", "publish": "todo"}
    assert not pane.b_preview.isEnabled() and not pane.b_stop.isEnabled() and not pane.b_open_folder.isEnabled()
    assert "Costruisci prima il sito" in pane.states["publish"].text() and not pane.b_publish.isEnabled()
    from PySide6.QtCore import Qt

    pane.chunks.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert pane.step_states["contents"] == "todo" and not pane.b_build.isEnabled()
    assert not pane.products["dem"].isEnabled()


def test_true_coordinates_say_so(win, qapp):
    pane = _front(win, qapp)
    assert not pane.crs_warning.isVisibleTo(pane)
    pane.frame_crs.setChecked(True)
    assert pane.crs_warning.isVisibleTo(pane) and "posizione reale" in pane.crs_warning.text()
    assert "coordinate vere" in pane.states["contents"].text()
    pane.frame_local.setChecked(True)
    assert not pane.crs_warning.isVisibleTo(pane)


def test_a_foreign_folder_is_refused(win, qapp, tmp_path):
    w = win
    pane = _front(w, qapp)
    other = tmp_path / "documenti"
    other.mkdir()
    (other / "tesi.txt").write_text("mia", encoding="utf-8")
    pane.folder.setText(str(other))
    assert pane.step_states["contents"] == "failed" and not pane.b_build.isEnabled()
    assert "non è un sito" in pane.states["contents"].text()
    assert w.web.build() is False and w.said and "non è un sito" in w.said[-1][1]
    assert [p.name for p in other.iterdir()] == ["tesi.txt"]
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")
    pane.folder.setText(str(tmp_path / "file.txt"))
    assert pane.step_states["contents"] == "failed" and "file" in pane.states["contents"].text()


def test_build_preview_record_and_stale(win, qapp, tmp_path):
    import pyarchinit_photogrammetry as ppg

    w = win
    pane = _front(w, qapp)
    pane.title.setText("Saggio di prova")
    pane.languages["it"].setChecked(False)
    folder = Path(w.doc.path).parent / "sito"
    _build(w, qapp, pane, folder)
    manifest = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    assert manifest["title"] == "Saggio di prova" and manifest["languages"] == ["en"]
    assert manifest["frame"] == "local" and manifest["crs"] is None
    layers = {layer["id"] for layer in manifest["chunks"][0]["layers"]}
    assert layers == {"ortho", "hillshade", "dem"}  # no model: unticked
    text = "".join(f.read_text(encoding="utf-8", errors="ignore") for f in folder.rglob("*")
                   if f.is_file() and f.suffix in (".json", ".html", ".geojson"))
    for p in (str(Path.home()), str(Path(w.doc.path).parent), tempfile.gettempdir()):
        assert p not in text  # no path of this computer
    for word in ("EPSG", "3004"):
        assert word not in json.dumps(manifest)
    # the state: done, the record kept with the project (folder relative to it), the site in the tree
    assert pane.step_states["build"] == "done" and "MB" in pane.states["build"].text()
    record = w.doc.meta["web_site"]
    assert record["folder"] == "sito" and record["options"]["products"] == ["orthomosaic", "dem"]
    assert record["options"]["languages"] == ["en"] and record["size"] > 0 and record["frame"] == "local"
    saved = ppg.Document.open(w.doc.path)
    assert saved.meta["web_site"]["folder"] == "sito"  # saved with the project
    items = [it for it in w.workspace._walk() if (it.data(0, 0x0100) or (None,))[0] == "web_site"]
    assert len(items) == 1 and "da rifare" not in items[0].text(0)
    assert pane.b_preview.isEnabled() and pane.b_open_folder.isEnabled()

    # the preview: 127.0.0.1, a free port, the page and a range request; Ferma frees port and thread
    url = w.web.start_preview()
    assert url and url.startswith("http://127.0.0.1:") and w.opened == [url]
    port = w.web.preview.port
    assert w.web.preview.httpd.server_address[0] == "127.0.0.1"
    assert pane.step_states["preview"] == "running" and pane.address.text() == url
    status, head, body = _get(port, "/index.html")
    assert status == 200 and b"app/main.js" in body
    data = (folder / "data/dem.tif").read_bytes()
    status, head, body = _get(port, "/data/dem.tif", {"Range": "bytes=10-109"})
    assert status == 206 and body == data[10:110] and head["content-range"] == f"bytes 10-109/{len(data)}"
    pane.b_copy.click()
    from PySide6.QtGui import QGuiApplication

    assert QGuiApplication.clipboard().text() == url
    pane.b_stop.click()
    assert w.web.preview is None and not _preview_threads() and _port_free(port)
    assert pane.step_states["preview"] == "todo" and pane.address.text() == ""

    # a product built again after the site: da rifare, in the pane and in the tree
    dem = w.chunk.dem_path
    st = dem.stat()
    try:
        os.utime(dem, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
        w.refresh_all()
        _settle(qapp)
        assert pane.step_states["build"] == "stale" and "dem" in pane.states["build"].text()
        items = [it for it in w.workspace._walk() if (it.data(0, 0x0100) or (None,))[0] == "web_site"]
        assert "da rifare" in items[0].text(0)
    finally:
        os.utime(dem, ns=(st.st_atime_ns, st.st_mtime_ns))
    w.refresh_all()
    assert pane.step_states["build"] == "done"


def test_closing_the_window_stops_the_preview(qapp, project, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.gui import web_pane
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    doc = ppg.Document.open(project)
    doc.meta.pop("web_site", None)
    site = doc.export_site(tmp_path / "sito", products="dem", model_texture=None)
    from pyarchinit_photogrammetry.io import site as site_mod

    site_mod.record_site(doc, site, {"products": ["dem"], "frame": "local"}, site_mod.site_sources(doc, None, ["dem"]))
    monkeypatch.setattr(web_pane.QDesktopServices, "openUrl", lambda url: True)
    w = MainWindow(doc, autoconnect=False)
    w.runner.show_dialog = False
    w.show()
    _settle(qapp)
    assert w.web_pane.step_states["build"] == "done"
    assert w.web_pane.folder.text() == str(tmp_path / "sito")  # outside the project: absolute
    assert w.web.start_preview()
    port = w.web.preview.port
    assert _get(port, "/site.json")[0] == 200 and _preview_threads()
    w.setWindowModified(False)
    w.close()
    _settle(qapp)
    assert w.web.preview is None and not _preview_threads() and _port_free(port)


def test_cloud_budget_and_dates_among_the_contents(win, qapp, tmp_path):
    """The point cloud offered but not ticked by default (a site stays light), the size budget, the points of the
    cloud and one date at a time among the advanced choices, given to the build and kept with the site."""
    import json

    w = win
    pane = _front(w, qapp)
    assert pane.products["cloud"].isEnabled() and not pane.products["cloud"].isChecked()
    assert not pane.products["sections"].isEnabled()  # the trench has no section
    o = pane.options()
    assert (o["budget_mb"], o["cloud_points"], o["timeline"]) == (500, 3_000_000, False)
    pane.budget.setValue(0)
    assert pane.budget.text() == "Nessun limite" and pane.options()["budget_mb"] == 0
    pane.budget.setValue(300)
    pane.cloud_points.setValue(20_000)
    _build(w, qapp, pane, tmp_path / "sito", products=("dem", "cloud"))
    manifest = json.loads((tmp_path / "sito" / "site.json").read_text(encoding="utf-8"))
    layer = next(x for x in manifest["chunks"][0]["layers"] if x["id"] == "cloud")
    assert layer["points"] == 20_000 and manifest["build"]["budget"] == 300_000_000
    assert w.doc.meta["web_site"]["options"]["cloud_points"] == 20_000
    pane.set_document(w.doc)  # the choices of the last site come back
    assert pane.products["cloud"].isChecked() and pane.cloud_points.value() == 20_000 and pane.budget.value() == 300


# --- the unit records of PyArchInit, the names of people, the heights of the masonry units ---

SITE = "Sito di prova"


class FakePyArchInit:
    """What the pane reads of the bridge: ``us_rows`` of the sites asked (US 1 of the trench, and US 2 recorded as a
    USM - found ignoring the type; US 3 has none), or the error of a database that cannot be read."""

    def __init__(self, error: Exception | None = None, source=None):
        self.error = error
        self.asked: list = []
        self.source = source  # what paradata_source gives (a ParadataSource, or an exception raised)
        self.sourced: list = []
        self.threads: list = []  # for each call: whether it ran in the thread of the window

    def us_rows(self, sites):
        self.asked.append(list(sites))
        if self.error is not None:
            raise self.error
        rows = [{"sito": SITE, "area": "1", "us": n, "unita_tipo": kind, "d_stratigrafica": f"Strato {n}",
                 "descrizione": f"Descrizione {n}", "schedatore": "Mario Schedatore"}
                for n, kind in (("1", "US"), ("2", "USM")) if SITE in sites]
        if self.source is not None and rows:  # a document of US 1: its paradata
            for r in rows:
                r["id_us"] = 700 + int(r["us"])
            rows[0]["rapporti"] = repr([[">>", "D.1", "1", SITE]])
            rows.append({"sito": SITE, "area": "1", "us": "D.1", "unita_tipo": "DOC",
                         "d_stratigrafica": "Pianta di scavo", "id_us": 710})
        return rows

    def paradata_source(self, rows, sites):
        self.sourced.append((len(rows), list(sites)))
        self.threads.append(threading.current_thread() is threading.main_thread())
        if isinstance(self.source, Exception):
            raise self.source
        return self.source


def _units(w, qapp):
    """Three unit polygons on the trench (US 1, 2, 3 of area 1) and the site of the project."""
    import rasterio
    from shapely.geometry import box

    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon

    with rasterio.open(w.chunk.dem_path) as src:
        b = src.bounds
    x, y = (b.left + b.right) / 2, (b.bottom + b.top) / 2
    w.doc.meta["sito"] = SITE
    w.chunk.meta["drawings"] = {"units": [
        UnitPolygon(box(x + 0.3 * n, y, x + 0.3 * n + 0.2, y + 0.2), us=str(n + 1), area="1").to_dict()
        for n in range(3)]}
    w._reload_drawings(redraw=False)
    pane = _front(w, qapp)
    pane.set_document(w.doc)
    return pane


def test_records_box_off_by_default_and_needs_pyarchinit(win, qapp):
    pane = _units(win, qapp)
    assert not pane.records.isChecked() and not pane.records.isEnabled()  # no PyArchInit connected
    assert not pane.people.isChecked() and pane.people.isEnabled()
    tip = pane.people.toolTip()
    assert all(c in tip for c in ("schedatore", "direttore_us", "responsabile_us", "disegnatore"))
    assert "testi liberi non vengono cercati" in tip and "nessuno" not in tip  # names in free texts stay
    o = pane.options()
    assert (o["records"], o["people"], o["usm_heights"]) == (False, False, "none")
    assert [pane.usm_heights.itemData(i) for i in range(pane.usm_heights.count())] == ["none", "relative",
                                                                                       "absolute"]
    pane.set_pa(FakePyArchInit())
    assert pane.records.isEnabled() and not pane.records.isChecked()
    pane.records.setChecked(True)
    pane.set_pa(None)  # the bridge went: the box cannot be used, the choice is kept
    assert not pane.records.isEnabled() and pane.options()["records"]


def test_records_note_counts_the_units(win, qapp):
    pane = _units(win, qapp)
    pane.products["units"].setChecked(True)
    fake = FakePyArchInit()
    pane.set_pa(fake)
    assert not pane.records_note.isVisibleTo(pane)
    pane.records.setChecked(True)
    assert fake.asked[-1] == [SITE]
    assert pane.records_note.isVisibleTo(pane)
    assert pane.records_note.text() == "2 unità su 3 con la scheda"
    tip = pane.records_note.toolTip()
    assert "Senza scheda" in tip and "US 3" in tip
    assert "US 2 (ignorando il tipo)" in tip  # matched at a looser step: what it ignored is said (spec 3.2)
    pane.products["units"].setChecked(False)  # the build matches the polygons only with the units
    assert pane.records_note.text() == "0 unità su 0 con la scheda"
    pane.products["units"].setChecked(True)
    assert pane.records_note.text() == "2 unità su 3 con la scheda"
    for i in range(pane.chunks.count()):  # no chunk: no unit
        pane.chunks.item(i).setCheckState(pane.chunks.item(i).checkState().Unchecked)
    assert pane.records_note.text() == "0 unità su 0 con la scheda"


def test_records_note_says_pyarchinit_cannot_be_read(win, qapp):
    pane = _units(win, qapp)
    pane.set_pa(FakePyArchInit(RuntimeError("database is locked")))
    pane.records.setChecked(True)
    assert pane.records.isChecked()  # the box stays ticked
    assert "PyArchInit non leggibile" in pane.records_note.text()
    assert "database is locked" in pane.records_note.toolTip()


def test_usm_heights_hidden_in_true_coordinates(win, qapp):
    pane = _units(win, qapp)
    assert pane.usm_heights.isVisibleTo(pane)
    pane.usm_heights.setCurrentIndex(pane.usm_heights.findData("absolute"))
    pane.frame_crs.setChecked(True)
    assert not pane.usm_heights.isVisibleTo(pane)
    assert pane.options()["usm_heights"] == "absolute"  # kept all the same
    pane.frame_local.setChecked(True)
    assert pane.usm_heights.isVisibleTo(pane)


def test_build_with_records_writes_them(win, qapp, tmp_path):
    w = win
    pane = _units(w, qapp)
    pane.set_pa(FakePyArchInit())
    pane.records.setChecked(True)
    assert "schede US" in pane.states["contents"].text()
    _build(w, qapp, pane, tmp_path / "sito", products=("dem", "units"))
    site_dir = tmp_path / "sito"
    records = json.loads((site_dir / "data" / "records.json").read_text(encoding="utf-8"))
    assert sorted(r["title"] for r in records.values()) == ["US 1 - Strato 1", "USM 2 - Strato 2"]
    manifest = json.loads((site_dir / "site.json").read_text(encoding="utf-8"))
    assert manifest["people"] is False
    assert "Mario Schedatore" not in (site_dir / "data" / "records.json").read_text(encoding="utf-8")


def test_build_without_pyarchinit_says_so(win, qapp, tmp_path, caplog):
    import logging

    w = win
    pane = _units(w, qapp)
    pane.set_pa(FakePyArchInit())
    pane.records.setChecked(True)
    pane.set_pa(FakePyArchInit(RuntimeError("database is locked")))
    with caplog.at_level(logging.WARNING, logger="pyarchinit_photogrammetry.gui"):
        _build(w, qapp, pane, tmp_path / "sito", products=("dem", "units"))
    assert not (tmp_path / "sito" / "data" / "records.json").exists()
    assert any("database is locked" in r.getMessage() for r in caplog.records)
    assert w.doc.meta["web_site"]["options"]["records"] is False  # recorded as not there
    pane.set_pa(None)  # no bridge: the box kept but the contents do not promise the records
    assert pane.records.isChecked() and not pane.records.isEnabled()
    assert "schede US" not in pane.states["contents"].text()
    pane.set_pa(FakePyArchInit())  # PyArchInit back: the site lacks the records the box asks
    assert "Le scelte del passo 1 sono cambiate" in pane.states["build"].text()


def test_options_kept_with_the_project(win, qapp, tmp_path):
    w = win
    pane = _units(w, qapp)
    pane.set_pa(FakePyArchInit())
    pane.records.setChecked(True)
    pane.people.setChecked(True)
    pane.usm_heights.setCurrentIndex(pane.usm_heights.findData("relative"))
    _build(w, qapp, pane, tmp_path / "sito", products=("dem", "units"))
    o = w.doc.meta["web_site"]["options"]
    assert (o["records"], o["people"], o["usm_heights"]) == (True, True, "relative")
    manifest = json.loads((tmp_path / "sito" / "site.json").read_text(encoding="utf-8"))
    assert manifest["people"] is True
    pane.records.setChecked(False)
    pane.people.setChecked(False)
    pane.usm_heights.setCurrentIndex(0)
    assert "Le scelte del passo 1 sono cambiate" in pane.states["build"].text()
    pane.set_document(w.doc)  # the pane opened again on the project: the three choices restored
    assert pane.records.isChecked() and pane.people.isChecked()
    assert pane.usm_heights.currentData() == "relative"
    assert "Le scelte del passo 1 sono cambiate" not in pane.states["build"].text()


def test_a_site_built_before_the_records_keeps_its_choices(win, qapp, tmp_path):
    """A site recorded before the three choices existed: its options lack them, they count as the defaults."""
    w = win
    pane = _front(w, qapp)
    _build(w, qapp, pane, tmp_path / "sito", products=("dem",))
    for k in ("records", "people", "usm_heights"):
        w.doc.meta["web_site"]["options"].pop(k)
    pane.set_document(w.doc)
    assert pane.step_states["build"] == "done"
    assert "Le scelte del passo 1 sono cambiate" not in pane.states["build"].text()


# --- the paradata and the attachments of PyArchInit (with the records) ---

PARADATA_LICENCE = {"spdx": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}


def _paradata_source(folder, svg=False, **site_fields):
    """What ``PyArchInit.paradata_source`` gives for the rows of :class:`FakePyArchInit`: a plan of D.1 (JPEG), and
    with ``svg`` a drawing of US 1 (active content, left out); ``site_fields`` of the site's paradata."""
    from datetime import date

    from PIL import Image

    from pyarchinit_photogrammetry.io.site_paradata import ParadataSource, SiteParadata

    folder.mkdir(parents=True, exist_ok=True)
    plan = folder / "pianta_d1.jpg"
    Image.new("RGB", (64, 48), (60, 60, 200)).save(plan, "JPEG")

    def item(id_media, path, caption, mediatype="image"):
        return {"id_media": id_media, "filepath": path.name, "filetype": path.suffix.lstrip("."),
                "mediatype": mediatype, "descrizione": caption, "original": str(path), "resize": None,
                "thumb": None, "remote": False}

    media = {710: [item(1, plan, "Pianta D.1")]}
    if svg:
        drawing = folder / "schema.svg"
        drawing.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8")
        media[701] = [item(2, drawing, "Schema US 1", "documento")]
    sp = SiteParadata(**({"licence": PARADATA_LICENCE} | site_fields))
    return ParadataSource(media=media, sites={SITE: sp}, today=date(2026, 12, 18))


def test_paradata_box_follows_records(win, qapp, tmp_path):
    pane = _units(win, qapp)
    box = pane.paradata
    assert box.text() in ("Paradati e allegati", "Paradata and attachments")
    assert not box.isChecked() and not box.isEnabled()  # off by default, with the records only
    assert pane.options()["paradata"] is False
    from pyarchinit_photogrammetry.gui.web_pane import OPTION_DEFAULTS

    assert OPTION_DEFAULTS["paradata"] is False
    tip = box.toolTip()
    assert "Schede US" in tip  # off: why it cannot be ticked
    pane.set_pa(FakePyArchInit(source=_paradata_source(tmp_path / "media")))
    assert not box.isEnabled()  # the bridge alone is not enough
    pane.records.setChecked(True)
    assert box.isEnabled() and box.isChecked()  # on with the records
    tip = box.toolTip()
    assert all(w in tip for w in ("allegati", "licenza", "embargo", "metadati"))
    assert "paradati e allegati" in pane.states["contents"].text()
    box.setChecked(False)  # the user may untick it
    assert pane.records.isChecked() and pane.options()["paradata"] is False
    assert "paradati e allegati" not in pane.states["contents"].text()
    pane.records.setChecked(False)
    assert not box.isEnabled() and not box.isChecked() and pane.options()["paradata"] is False
    pane.records.setChecked(True)
    assert box.isChecked() and pane.options()["paradata"] is True
    pane.set_pa(None)  # the bridge went: kept, not usable
    assert box.isChecked() and not box.isEnabled()


def test_build_with_paradata_writes_them(win, qapp, tmp_path):
    w = win
    pane = _units(w, qapp)
    fake = FakePyArchInit(source=_paradata_source(tmp_path / "media"))
    pane.set_pa(fake)
    pane.records.setChecked(True)
    assert pane.paradata.isChecked()
    _build(w, qapp, pane, tmp_path / "sito", products=("dem", "units"))
    assert fake.sourced == [(3, [SITE])]  # read once, with the rows of the records
    assert fake.threads == [False]  # in the worker: the window does not freeze on many attachments
    site_dir = tmp_path / "sito"
    graph = json.loads((site_dir / "data" / "paradata.json").read_text(encoding="utf-8"))
    assert sorted(n["label"] for n in graph["nodes"].values()) == ["DOC D.1", "US 1", "USM 2"]
    media = json.loads((site_dir / "data" / "media.json").read_text(encoding="utf-8"))["media"]
    assert [m["caption"] for m in media.values()] == ["Pianta D.1"]
    manifest = json.loads((site_dir / "site.json").read_text(encoding="utf-8"))
    assert manifest["licence"] == PARADATA_LICENCE
    assert w.doc.meta["web_site"]["options"]["paradata"] is True
    from pyarchinit_photogrammetry.gui.web_pane import size_text

    attached = sum(m["bytes"] for m in media.values())
    assert f"di cui allegati {size_text(attached)}" in pane.states["build"].text()
    pane.paradata.setChecked(False)
    assert "Le scelte del passo 1 sono cambiate" in pane.states["build"].text()
    pane.set_document(w.doc)  # opened again on the project: the choice restored
    assert pane.paradata.isChecked() and pane.paradata.isEnabled()
    assert "Le scelte del passo 1 sono cambiate" not in pane.states["build"].text()

    # without the box: the records alone, the site as before
    pane.paradata.setChecked(False)
    _build(w, qapp, pane, tmp_path / "solo", products=("dem", "units"))
    assert not (tmp_path / "solo" / "data" / "paradata.json").exists()
    assert not (tmp_path / "solo" / "data" / "media.json").exists()
    assert len(fake.sourced) == 1 and w.doc.meta["web_site"]["options"]["paradata"] is False
    assert "di cui allegati" not in pane.states["build"].text()


def test_build_with_paradata_held_and_refused_says_so(win, qapp, tmp_path):
    w = win
    pane = _units(w, qapp)
    pane.set_pa(FakePyArchInit(source=_paradata_source(tmp_path / "media", svg=True, embargoes=("2099-01-01",))))
    pane.records.setChecked(True)
    _build(w, qapp, pane, tmp_path / "sito", products=("dem", "units"))
    assert not (tmp_path / "sito" / "data" / "paradata.json").exists()  # held by the embargo
    text = pane.states["build"].text()
    assert "Paradati trattenuti da un embargo fino al 01/01/2099" in text
    assert "1 allegati esclusi (immagini non leggibili o contenuto attivo)" in text
    pane.set_pa(FakePyArchInit(source=_paradata_source(tmp_path / "media", held=True, problem="no folder")))
    _build(w, qapp, pane, tmp_path / "altro", products=("dem", "units"))
    text = pane.states["build"].text()
    assert f"Paradati trattenuti: archivio dei paradati del sito non trovato ({SITE})" in text
    assert "embargo fino al" not in text
    # a store that is there but cannot be read: said as unreadable, never as not found
    pane.set_pa(FakePyArchInit(source=_paradata_source(tmp_path / "media", held=True,
                                                       problem="paradata store unreadable: broken")))
    _build(w, qapp, pane, tmp_path / "terzo", products=("dem", "units"))
    text = pane.states["build"].text()
    assert f"Paradati trattenuti: archivio dei paradati del sito non leggibile ({SITE})" in text
    assert "non trovato" not in text


def test_build_with_paradata_not_readable_builds_without(win, qapp, tmp_path, caplog):
    import logging

    w = win
    pane = _units(w, qapp)
    pane.set_pa(FakePyArchInit(source=RuntimeError("no such table: media_table")))
    pane.records.setChecked(True)
    with caplog.at_level(logging.WARNING, logger="pyarchinit_photogrammetry.gui"):
        _build(w, qapp, pane, tmp_path / "sito", products=("dem", "units"))
    assert any(r.getMessage() == "Sito senza paradati: PyArchInit non leggibile (no such table: media_table)"
               for r in caplog.records)
    assert (tmp_path / "sito" / "data" / "records.json").exists()
    assert not (tmp_path / "sito" / "data" / "paradata.json").exists()
    o = w.doc.meta["web_site"]["options"]
    assert o["records"] is True and o["paradata"] is False  # recorded as not there
    assert "Le scelte del passo 1 sono cambiate" in pane.states["build"].text()


def test_other_rasters_listed_off_built_and_kept(win, qapp, tmp_path):
    """A raster of a plugin in the register of the layers and one only in the chunk folder: listed in the pane,
    off by default (the one whose record asks to be published ticked), built as layers of the plan, the choice kept
    with the project and the site said stale when the raster changes."""
    import numpy as np
    import rasterio

    from pyarchinit_photogrammetry.core import layers

    w = win
    ch = w.doc.chunk
    made = []
    try:
        with rasterio.open(ch.dem_path) as dem:
            profile = dem.profile | {"dtype": "float32", "nodata": float("nan"), "count": 1}
            values = dem.read(1, masked=True).filled(np.nan).astype("float32")
        for rel in ("prova/indice.tif", "prova/sciolto.tif"):
            path = ch.data_dir / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with rasterio.open(path, "w", **profile) as dst:
                dst.write(values - np.nanmin(values), 1)
            made.append(path)
        layers.publish(ch, {"id": "prova:indice", "name": {"it": "Indice di prova", "en": "Test index"},
                            "path": "prova/indice.tif", "kind": "continuous", "units": "m",
                            "site": {"publish": True}})
        pane = _front(w, qapp)
        pane.set_document(w.doc)
        _settle(qapp)
        assert {"prova_indice", "prova_sciolto"} <= set(pane.raster_checks)
        assert pane.rasters_box.isVisible()
        assert pane.raster_checks["prova_indice"].isChecked()  # the record asks for it
        assert not pane.raster_checks["prova_sciolto"].isChecked()  # off by default
        assert pane.raster_checks["prova_indice"].text() in ("Indice di prova", "Test index")
        _build(w, qapp, pane, tmp_path / "sito", products=("dem",))
        manifest = json.loads((tmp_path / "sito" / "site.json").read_text(encoding="utf-8"))
        ids = [lay["id"] for lay in manifest["chunks"][0]["layers"]]
        assert "raster-prova_indice" in ids and "raster-prova_sciolto" not in ids
        assert (tmp_path / "sito" / "data/rasters/prova_indice.tif").exists()
        assert w.doc.meta["web_site"]["options"]["rasters"] == ["prova_indice"]
        from pyarchinit_photogrammetry.gui.web_pane import same_choice

        assert same_choice("rasters", ["a", "b"], ["b", "a"]) and not same_choice("rasters", ["a"], ["a", "b"])
        w.doc.meta["web_site"]["options"]["rasters"] = ["prova_sciolto", "prova_indice"]
        pane.set_document(w.doc)  # the order of the boxes is not a change of the choices
        assert "Le scelte del passo 1 sono cambiate" not in pane.states["build"].text()
        w.doc.meta["web_site"]["options"]["rasters"] = ["prova_indice"]
        pane.raster_checks["prova_indice"].setChecked(False)
        pane.set_document(w.doc)  # opened again: the choice of the last site
        assert pane.raster_checks["prova_indice"].isChecked() and not pane.raster_checks["prova_sciolto"].isChecked()
        f = made[0]
        os.utime(f, ns=(f.stat().st_atime_ns, f.stat().st_mtime_ns + 5_000_000_000))
        pane.read_record()
        assert any("raster prova_indice" in s for s in pane.stale)
    finally:
        layers.withdraw(ch, "prova:indice")
        for path in made:
            path.unlink(missing_ok=True)
        w.doc.save()


def test_the_build_uses_the_page_of_the_project(win, qapp, tmp_path):
    """The page of the project, when enabled, goes in the site; changed after it, the site is to build again."""
    w = win
    pane = _front(w, qapp)
    folder = Path(w.doc.path).parent / "sito_pagina"
    page = {"enabled": True, "title": {"it": "Torre di prova", "en": ""}}
    w.doc.meta["site_page"] = page
    try:
        _build(w, qapp, pane, folder, products=("orthomosaic",))
        assert (folder / "map.html").exists()
        assert "Torre di prova" in (folder / "index.html").read_text(encoding="utf-8")
        assert w.doc.meta["web_site"]["page"] and pane.step_states["build"] == "done"
        w.doc.meta["site_page"] = {**page, "title": {"it": "Altro", "en": ""}}
        pane.read_record()
        assert pane.step_states["build"] == "stale"
        w.doc.meta["site_page"] = {**page, "enabled": False}
        _build(w, qapp, pane, folder, products=("orthomosaic",))
        assert not (folder / "map.html").exists() and pane.step_states["build"] == "done"
    finally:
        w.doc.meta.pop("site_page", None)


def test_a_file_where_the_page_goes_is_said_before_the_build(win, qapp, tmp_path):
    from pyarchinit_photogrammetry.gui import i18n

    w = win
    pane = _front(w, qapp)
    folder = Path(w.doc.path).parent / "sito_nomi"
    w.doc.meta.pop("site_page", None)
    try:
        _build(w, qapp, pane, folder, products=("orthomosaic",))
        (folder / "map.html").write_text("mia")
        pane.update_states()
        assert pane.b_build.isEnabled()  # no page: the name is not needed
        w.doc.meta["site_page"] = {"enabled": True}
        pane.update_states()
        text = pane.states["contents"].text()
        assert not pane.b_build.isEnabled() and "map.html" in text and "pagina iniziale" in text
        i18n.set_current("en")
        pane.update_states()
        assert "map.html" in pane.states["contents"].text() and "first page" in pane.states["contents"].text()
    finally:
        i18n.set_current("it")
        w.doc.meta.pop("site_page", None)
