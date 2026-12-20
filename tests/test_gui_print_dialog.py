"""The window *Stampa vista...*: the plate of the 2D and of the 3D view, and the plates of the project. Every name is
invented."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np
import pytest
import rasterio
from PIL import Image
from rasterio.transform import from_origin

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

import pyarchinit_photogrammetry as ppg  # noqa: E402
from pyarchinit_photogrammetry.gui import i18n  # noqa: E402
from pyarchinit_photogrammetry.io import print_plates as pp  # noqa: E402
from pyarchinit_photogrammetry.io import print_sheet as ps  # noqa: E402

UTM = "EPSG:32633"
X0, Y0 = 400000.0, 4500000.0


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def settings(tmp_path):
    from PySide6.QtCore import QSettings

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))


@pytest.fixture
def doc(tmp_path):
    d = ppg.Document()
    d.add_chunk("Saggio 1")
    (tmp_path / "progetto").mkdir()
    d.save(tmp_path / "progetto" / "scavo.ppg")
    return d


def _raster(path, w=400, h=300, px=0.02, dem=False, crs=UTM):
    yy, xx = np.mgrid[:h, :w]
    data = (100 + xx / w).astype(np.float32)[None] if dem else \
        np.stack([xx % 256, yy % 256, np.full_like(xx, 90)]).astype(np.uint8)
    with rasterio.open(path, "w", driver="GTiff", width=w, height=h, count=len(data), dtype=data.dtype, crs=crs,
                       transform=from_origin(X0, Y0, px, px)) as dst:
        dst.write(data)
    return path


@pytest.fixture
def plan(qapp, tmp_path):
    from pyarchinit_photogrammetry.gui.image_views import RasterView

    v = RasterView()
    v.resize(600, 400)
    v.show()
    qapp.processEvents()
    v.load(_raster(tmp_path / "orto.tif"), "ortho")
    yield v
    v.close()
    v.deleteLater()
    qapp.processEvents()


@pytest.fixture
def model(qapp, monkeypatch):
    from types import SimpleNamespace

    from pyarchinit_photogrammetry.gui.model_view import ModelView
    from pyarchinit_photogrammetry.gui.scene import SceneData

    monkeypatch.setenv("PPG_RENDERER", "software")
    v = ModelView()
    v.resize(600, 450)
    v.show()
    v.set_ortho(True, save=False)
    yy, xx = np.mgrid[0:3:40j, 0:4:50j]
    xyz = np.column_stack([xx.ravel(), yy.ravel(), 0.1 * np.sin(xx.ravel())]).astype(np.float32)
    sd = SceneData(np.array([X0, Y0, 100.0]), cloud_xyz=xyz, cloud_rgb=np.full((len(xyz), 3), 120, np.uint8),
                   kind="point_cloud") if hasattr(SceneData, "cloud_xyz") or "cloud_xyz" in SceneData.__dataclass_fields__ \
        else None
    if sd is None:
        n = len(xyz)
        idx = np.arange(n).reshape(40, 50)
        a, b, c, d = (idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:])
        faces = np.vstack([np.column_stack([q.ravel() for q in t]) for t in ((a, b, c), (b, d, c))])
        sd = SceneData(np.array([X0, Y0, 100.0]), mesh_vertices=xyz, mesh_faces=faces,
                       mesh_colors=np.full((n, 3), 120, np.uint8), kind="model")
    v.chunk = SimpleNamespace(crs=UTM, meta={}, label="Saggio 1", markers=[], is_local=False,
                              product_path=lambda *_a: None)
    v.kind = sd.kind
    v.base_sd = v.sd = sd
    v.canvas.set_scene(sd)
    v.canvas.top_view()
    qapp.processEvents()
    yield v
    v.close()
    v.deleteLater()
    qapp.processEvents()


@pytest.fixture
def said(monkeypatch):
    """What the messages of the window say; nothing opened."""
    from pyarchinit_photogrammetry.gui import print_dialog as D

    out: list = []
    monkeypatch.setattr(D, "message", lambda parent, kind, title, text, *a, **k: out.append(text))
    monkeypatch.setattr(D.QDesktopServices, "openUrl", lambda url: out.append(url.toLocalFile()) or True)
    return out


@pytest.fixture
def asked(monkeypatch):
    """The questions of the window; each takes the next of ``asked.answers`` (none left: cancel)."""
    from pyarchinit_photogrammetry.gui import print_dialog as D

    class Asked(list):
        answers: list = []

    out = Asked()
    out.answers = []

    def choice(parent, kind, title, text, options, default=0, cancel="Annulla"):
        out.append(text)
        return out.answers.pop(0) if out.answers else None

    monkeypatch.setattr(D, "choice", choice)
    return out


@pytest.fixture
def make(qapp, said, asked, monkeypatch):
    from PySide6.QtCore import QEvent

    from pyarchinit_photogrammetry.gui import print_dialog as D

    monkeypatch.setattr(D, "DELAY", 1)
    made = []

    def build(document, source=None, **kw):
        dlg = D.PrintDialog(document, source, label=kw.pop("label", "Saggio 1"), **kw)
        made.append(dlg)
        dlg.resize(900, 640)
        dlg.show()
        _wait(qapp, dlg)
        return dlg

    yield build
    for dlg in made:
        dlg.done(0)  # nothing asked
        assert not dlg.work.exists()  # its temporary folder
        dlg.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


def _wait(qapp, dlg, seconds=30):
    end = time.monotonic() + seconds
    qapp.processEvents()
    while (dlg.drawing() or dlg._plate_timer.isActive()) and time.monotonic() < end:  # a timer may take 15 ms on Windows
        qapp.processEvents()
    assert not dlg.drawing() and not dlg._plate_timer.isActive()


def _plan(view, crs=UTM, **kw):
    from pyarchinit_photogrammetry.gui.print_dialog import PlanSource

    return PlanSource(view, crs, **kw)


def _model(view):
    from pyarchinit_photogrammetry.gui.print_dialog import ModelSource

    return ModelSource(view)


def _to(monkeypatch, path):
    """The system's window of the files answers ``path``; what it was proposed is returned."""
    from pyarchinit_photogrammetry.gui import print_dialog as D

    proposed = []
    monkeypatch.setattr(D.QFileDialog, "getSaveFileName",
                        lambda _p, _t, name, _f: proposed.append(name) or (str(path), ""))
    return proposed


def _drag(page, dx, dy):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    start = page.view_rect().center()
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    for kind, at, b, bs in ((QMouseEvent.Type.MouseButtonPress, start, left, left),
                            (QMouseEvent.Type.MouseMove, start + QPointF(dx, dy), none, left),
                            (QMouseEvent.Type.MouseButtonRelease, start + QPointF(dx, dy), left, none)):
        ev = QMouseEvent(kind, at, page.mapToGlobal(at), b, bs, Qt.KeyboardModifier.NoModifier)
        {QMouseEvent.Type.MouseButtonPress: page.mousePressEvent, QMouseEvent.Type.MouseMove: page.mouseMoveEvent,
         QMouseEvent.Type.MouseButtonRelease: page.mouseReleaseEvent}[kind](ev)


# ---------------------------------------------------------------------------------------------------- the scale
@pytest.mark.parametrize("text, value", [("1:50", 50), ("75", 75), (" 1 : 12,5 ", 12.5), ("1:1.000", 1000),
                                         ("2,500", 2500), ("1:0", None), ("", None), ("1:", None), ("-5", None),
                                         ("1e3", None), ("nan", None), ("abc", None), ("1:2000000", None)])
def test_a_scale_is_read_as_it_is_written(text, value):
    from pyarchinit_photogrammetry.gui.print_dialog import read_scale

    assert read_scale(text) == value


def test_the_window_proposes_the_plate(make, doc, plan):
    dlg = make(doc, _plan(plan))
    w = dlg.source.shown.window
    assert dlg.scale == ps.propose_scale(w.x1 - w.x0, w.y1 - w.y0, "A4", dlg.sheet().landscape, dlg.sheet())
    assert dlg.scale_box.currentText() == f"1:{dlg.scale:.0f}"
    assert dlg.fields["title"].text() == "Saggio 1 - Ortofoto" and dlg.fields["date"].text()
    assert dlg.fields["author"].text() == "" and dlg.fields["institution"].text() == ""  # nothing of the computer
    assert dlg.page.pixmap is not None and dlg.b_pdf.isEnabled()
    assert [dlg.dpi.itemData(i) for i in range(dlg.dpi.count())] == [150, 200, 300]


def test_typing_a_scale(make, doc, plan, qapp):
    dlg = make(doc, _plan(plan))
    edit = dlg.scale_box.lineEdit()
    edit.setText("1:37")
    edit.textEdited.emit("1:37")
    assert dlg.scale == 37 and dlg.scale_box.currentText() == "1:37"
    edit.setText("1:boh")
    edit.textEdited.emit("1:boh")
    assert dlg.scale == 37 and edit.property("wrong") and "1:37" in dlg.scale_note.text()
    dlg.paper.setCurrentIndex(dlg.paper.findData("A3"))
    assert dlg.scale == 37  # chosen: another paper keeps it
    dlg.fit()
    assert dlg.scale_box.currentText() == f"1:{dlg.scale:.0f}" and not edit.property("wrong")


def test_dragging_and_the_wheel_move_the_plate_not_the_view(make, doc, plan, qapp):
    dlg = make(doc, _plan(plan))
    before = plan.transform(), plan.horizontalScrollBar().value(), plan.verticalScrollBar().value()
    x, y = dlg.shown.centre
    f = dlg.page.place()[1]
    _drag(dlg.page, 40, 25)
    nx, ny = dlg.shown.centre
    assert nx == pytest.approx(x - 40 / f * dlg.scale / 1000) and ny == pytest.approx(y + 25 / f * dlg.scale / 1000)
    assert dlg.drawing()  # drawn again on release
    _wait(qapp, dlg)
    scale = dlg.scale
    dlg._wheel(1)
    assert dlg.scale == max(s for s in ps.SCALES if s < scale)
    dlg._wheel(-2)
    assert dlg.scale == min(s for s in ps.SCALES if s > scale)
    _wait(qapp, dlg)
    assert (plan.transform(), plan.horizontalScrollBar().value(), plan.verticalScrollBar().value()) == before
    dlg.fit()
    assert dlg.shown.centre == pytest.approx((x, y)) and dlg.scale == scale


def test_the_preview_is_the_plate(make, doc, plan, qapp):
    """The pixmap is what render gives for the sheet of the window."""
    from pyarchinit_photogrammetry.gui import print_dialog as D
    from pyarchinit_photogrammetry.gui import view_prints as vp

    dlg = make(doc, _plan(plan))
    sheet, size = dlg.sheet(), ps.page_size(dlg.sheet())
    dpi = dlg.page.place(size)[1] * 25.4 * max(D.FINER, dlg.page.devicePixelRatioF())
    page = D._pixmap(ps.render(sheet, vp.plan_source(plan, sheet, dpi, UTM), dpi))
    assert dlg.page.pixmap.toImage() == page.toImage()


def test_many_changes_are_drawn_once(make, doc, plan, qapp, monkeypatch):
    from pyarchinit_photogrammetry.gui import print_dialog as D

    dlg = make(doc, _plan(plan))
    calls = []
    real = ps.render
    monkeypatch.setattr(D.print_sheet, "render", lambda *a, **k: calls.append(1) or real(*a, **k))
    monkeypatch.setattr(D, "DELAY", 60)
    for n in range(8):
        dlg.fields["title"].setText("T" * n)
        dlg.fields["title"].textEdited.emit("T" * n)
        qapp.processEvents()
    assert not calls
    _wait(qapp, dlg)
    assert len(calls) == 1


# ---------------------------------------------------------------------------------------------------- what cannot be
def test_reasons_are_said(make, doc, plan, model, tmp_path):
    from pyarchinit_photogrammetry.gui import print_dialog as D

    dlg = make(doc, _plan(plan))
    assert dlg.ticks[D.GRID].isEnabled() and dlg.ticks[D.NORTH].isEnabled()
    assert not dlg.ticks[D.LEGEND].isEnabled() and "valori" in dlg.tick_notes[D.LEGEND].text()
    assert not dlg.ticks[D.MARKERS].isVisibleTo(dlg)

    plan.load(_raster(tmp_path / "locale.tif", crs=None), "ortho")
    local = make(doc, _plan(plan, "LOCAL"))
    assert not local.ticks[D.NORTH].isEnabled() and not local.ticks[D.NORTH].isChecked()
    assert "nord non è noto" in local.tick_notes[D.NORTH].text() and local.sheet().north is None

    model.set_ortho(False, save=False)
    persp = make(doc, _model(model))
    assert not persp.scale_box.isEnabled() and not persp.b_fit.isEnabled() and not persp.page.movable
    assert "prospettica" in persp.scale_note.text() and persp.sheet().kind == "perspective"
    assert all(not persp.ticks[k].isEnabled() and persp.tick_notes[k].text() for k in (D.GRID, D.NORTH))
    assert persp.b_pdf.isEnabled() and persp.page.pixmap is not None


def test_the_wish_for_the_grid_comes_back(make, doc, plan, model):
    """A grid the view cannot have is off, but the user wanted it: the next window has it."""
    from pyarchinit_photogrammetry.gui import print_dialog as D

    model.set_ortho(False, save=False)
    dlg = make(doc, _model(model))
    dlg.done(0)
    assert make(doc, _plan(plan)).ticks[D.GRID].isChecked()


def test_an_elevation_out_of_metres_is_printed_without_a_scale(make, doc, plan, tmp_path, monkeypatch):
    feet = {"id": "e1", "name": "Muro nord", "v_is_height": True}
    dlg = make(doc, _plan(plan, "EPSG:2263", elevation=feet))
    if not dlg.shown.refused:
        pytest.skip("this elevation is in metres")
    assert not dlg.scale_box.isEnabled() and dlg.scale_note.text().startswith(dlg.shown.refused[:20])
    assert dlg.sheet().scale is None and dlg.b_pdf.isEnabled() and dlg.page.pixmap is not None
    _to(monkeypatch, tmp_path / "muro.png")
    dlg.dpi.setCurrentIndex(0)
    assert dlg.save_file(".png") and (tmp_path / "muro.png").exists()


def test_a_coarse_raster_is_said(make, doc, plan):
    from pyarchinit_photogrammetry.gui.icons import PALETTE

    dlg = make(doc, _plan(plan))
    dlg.set_scale(10)
    assert dlg.source.shown.paper_dpi(10) < 150  # 2 cm a pixel: 13 dots per inch
    text, style = dlg.resolution_note.text(), dlg.resolution_note.styleSheet()
    assert PALETTE["amber"] in style and "1:200" in text
    dlg.set_scale(200)  # the one it proposes: 254 dots per inch
    assert "254" in dlg.resolution_note.text() and PALETTE["grey"] in dlg.resolution_note.styleSheet()
    dlg.set_scale(1000)
    assert not dlg.resolution_note.text()


def _drawn(view, units=3):
    for i in range(units):
        x, y = X0 + 0.2 + (i % 20) * 0.35, Y0 - 0.3 - (i // 20) * 0.4
        view.add_polygon([(x, y), (x + 0.3, y), (x + 0.3, y - 0.3), (x, y - 0.3)], f"US {i + 1}", "#e6194b",
                         attrs={"us_s": str(i + 1), "unita_tipo_s": "US", "area_s": "", "_unit": i})
    view.add_line([(X0 + 1, Y0 - 5), (X0 + 7, Y0 - 5)], layer="Sezioni")


def _rows(dlg, language=0):
    d = dlg.sheet().drawings
    return [e.text if isinstance(e.text, str) else e.text[language] for g in d.groups for e in g.entries] if d else []


def test_the_legend_of_the_drawings(make, doc, plan, qapp):
    from pyarchinit_photogrammetry.gui import print_dialog as D

    dlg = make(doc, _plan(plan))
    tick = dlg.ticks[D.DRAWINGS]
    assert tick.isVisible() and not tick.isEnabled() and dlg.tick_notes[D.DRAWINGS].text() and dlg.sheet().drawings is None
    _drawn(plan)
    dlg = make(doc, _plan(plan, definitions={("US", "1", "2"): "crollo"}))
    tick = dlg.ticks[D.DRAWINGS]
    assert tick.isChecked() and not dlg.tick_notes[D.DRAWINGS].text()
    assert _rows(dlg) == ["US 1", "US 2 – crollo", "US 3", "Sezioni"]
    shown = {k for k, t in dlg.group_ticks.items() if t.isVisible()}
    assert shown == {"units", "lines"}
    w, full = ps.window(dlg.sheet()), dlg.source.shown.window  # the scale proposed holds the view and its legend
    assert w.x0 <= full.x0 + 1e-6 and w.y0 <= full.y0 + 1e-6 and w.x1 >= full.x1 - 1e-6 and w.y1 >= full.y1 - 1e-6
    dlg.group_ticks["units"].click()
    assert _rows(dlg) == ["Sezioni"]
    assert dlg.sheet().drawings.title == dlg.drawings_title.text() == "Legenda dei disegni"
    dlg.language.setCurrentIndex(dlg.language.findData("en"))
    assert dlg.sheet().drawings.title == "Legend of the drawings" and _rows(dlg, 1) == ["Sections"]
    dlg.drawings_title.setText("What is drawn")
    dlg.drawings_title.textEdited.emit("What is drawn")
    dlg.language.setCurrentIndex(dlg.language.findData("it"))
    assert dlg.sheet().drawings.title == "What is drawn"
    _wait(qapp, dlg)
    tick.click()
    assert dlg.sheet().drawings is None and not dlg.drawings_box.isVisible()
    dlg.done(0)
    again = make(doc, _plan(plan))  # the choices come back
    assert not again.ticks[D.DRAWINGS].isChecked()
    again.ticks[D.DRAWINGS].click()
    assert _rows(again) == ["Sezioni"]


def test_the_legend_of_the_drawings_follows_the_frame(make, doc, plan, qapp):
    _drawn(plan)
    dlg = make(doc, _plan(plan))
    dlg.set_scale(10)
    _wait(qapp, dlg)
    dlg.shown = dlg.shown.at((X0 + 4, Y0 - 5))
    dlg._changed()
    assert _rows(dlg) == ["Sezioni"]
    _wait(qapp, dlg)


def test_too_many_drawings_are_said(make, doc, plan):
    from pyarchinit_photogrammetry.gui import print_dialog as D

    _drawn(plan, 200)
    dlg = make(doc, _plan(plan))
    out = ps.drawings_left_out(dlg.sheet())
    assert out > 100 and str(out) in dlg.tick_notes[D.DRAWINGS].text()


def test_the_legend_of_the_drawings_is_kept_with_the_plate(make, doc, plan, tmp_path):
    _drawn(plan)
    dlg = make(doc, _plan(plan))
    before = dlg.sheet().drawings
    assert dlg.add_plate() is not None
    doc.save()
    plan.remove_layer("Sezioni")
    kept = pp.entries(ppg.Document.open(doc.path))[0]
    assert pp.sheet_of(doc, kept).drawings == before


def test_the_3d_view_has_no_legend_of_its_drawings(make, doc, model):
    from pyarchinit_photogrammetry.gui import print_dialog as D

    dlg = make(doc, _model(model))
    assert not dlg.ticks[D.DRAWINGS].isVisible() and not dlg.drawings_box.isVisible() and dlg.sheet().drawings is None


def test_a_legend_too_long_is_said(make, doc, qapp, tmp_path):
    from pyarchinit_photogrammetry.gui import print_dialog as D
    from pyarchinit_photogrammetry.gui.image_views import RasterView

    path = tmp_path / "zone.tif"
    with rasterio.open(path, "w", driver="GTiff", width=400, height=300, count=1, dtype="int32", nodata=0, crs=UTM,
                       transform=from_origin(X0, Y0, 0.02, 0.02)) as dst:
        dst.write((1 + np.mgrid[:300, :400][1] // 10).astype("int32"), 1)
    v = RasterView()
    v.resize(500, 400)
    v.show()
    qapp.processEvents()
    v.load(path, "zones")
    dlg = make(doc, _plan(v))
    assert dlg.ticks[D.LEGEND].isChecked()
    assert str(ps.legend_left_out(dlg.sheet())) in dlg.tick_notes[D.LEGEND].text()
    dlg.ticks[D.LEGEND].click()
    assert not dlg.tick_notes[D.LEGEND].text()
    v.close()
    v.deleteLater()


# ---------------------------------------------------------------------------------------------------- the files
def test_saving_a_pdf(make, doc, plan, tmp_path, monkeypatch, said):
    dlg = make(doc, _plan(plan))
    before = (dlg.sheet(), doc.path.read_bytes())
    proposed = _to(monkeypatch, tmp_path / "uscita.pdf")
    dlg.dpi.setCurrentIndex(0)
    assert dlg.save_file(".pdf") == tmp_path / "uscita.pdf"
    assert proposed[0].endswith("Saggio 1 - Ortofoto.pdf")
    assert (tmp_path / "uscita.pdf").read_bytes().startswith(b"%PDF")
    assert dlg.b_open.isVisible() and dlg.b_folder.isVisible() and "uscita.pdf" in dlg.said.text()
    dlg.open_written()
    dlg.show_written()
    assert [Path(p) for p in said] == [tmp_path / "uscita.pdf", tmp_path]  # Qt writes every path with /
    assert dlg.sheet() == before[0] and doc.path.read_bytes() == before[1]
    again = make(doc, _plan(plan))
    proposed = _to(monkeypatch, "")
    assert again.save_file(".png") is None and proposed[0].startswith(str(tmp_path))  # the last folder


def test_cancelled_nothing_is_left(make, doc, plan, tmp_path, monkeypatch):
    out = tmp_path / "uscita"
    out.mkdir()
    (out / "vecchia.pdf").write_bytes(b"prima")
    dlg = make(doc, _plan(plan))
    _to(monkeypatch, out / "vecchia.pdf")
    real = dlg._progress
    drawing = []

    def progress(f, text):
        drawing.append(dlg.drawing())
        dlg.redraw()  # a window resized meanwhile
        real(f, text)
        dlg.reject()  # Esc gives the file up, the window stays

    monkeypatch.setattr(dlg, "_progress", progress)
    assert dlg.save_file(".pdf") is None
    assert [p.name for p in out.iterdir()] == ["vecchia.pdf"] and (out / "vecchia.pdf").read_bytes() == b"prima"
    assert dlg.isVisible() and "Annullato" in dlg.said.text() and not any(drawing)
    assert dlg.b_pdf.isEnabled() and not dlg.bar.isVisible()
    assert pp.BLOCK not in doc.meta and dlg.add_plate() is None
    assert pp.entries(doc) == [] and not pp.folder(doc).exists()


def test_a_preview_never_runs_with_a_file(make, doc, plan, tmp_path, monkeypatch):
    """The preview under way is closed before the file begins, and begins again after."""
    from pyarchinit_photogrammetry.gui import print_dialog as D

    dlg = make(doc, _plan(plan))
    dlg.set_scale(20)
    dlg.page.resized.disconnect()  # the bar makes the page smaller, which closes it too
    monkeypatch.setattr(D, "BUDGET", 0)  # one strip at a time
    dlg._draw()
    dlg._tick()
    assert dlg._job is not None
    seen = []
    real = ps.write
    monkeypatch.setattr(ps, "write", lambda *a, **k: seen.append(dlg._job) or real(*a, **k))
    _to(monkeypatch, tmp_path / "a.pdf")
    dlg.dpi.setCurrentIndex(0)
    dlg.save_file(".pdf")
    assert seen == [None] and dlg.drawing()


def test_the_model_source_gets_the_view_of_the_sheet(make, doc, model, monkeypatch, tmp_path):
    from pyarchinit_photogrammetry.gui import model_prints

    dlg = make(doc, _model(model))
    shown = []
    real = model_prints.model_source
    monkeypatch.setattr(model_prints, "model_source", lambda *a, **k: shown.append(k["shown"]) or real(*a, **k))
    _drag(dlg.page, 30, 0)
    _to(monkeypatch, tmp_path / "a.png")
    dlg.dpi.setCurrentIndex(0)
    assert dlg.save_file(".png")
    assert shown and all(s is dlg.shown for s in shown)


def test_a_raster_changed_on_the_disk(make, doc, plan, tmp_path, monkeypatch, said):
    dlg = make(doc, _plan(plan))
    time.sleep(0.02)
    _raster(tmp_path / "orto.tif", w=380)
    _to(monkeypatch, tmp_path / "a.pdf")
    assert dlg.save_file(".pdf") is None
    assert "chiudila e riaprila" in said[0] and not (tmp_path / "a.pdf").exists()


def test_a_failure_says_why(make, doc, plan, tmp_path, monkeypatch, said):
    import errno

    dlg = make(doc, _plan(plan))

    def full(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(ps, "write", full)
    _to(monkeypatch, tmp_path / "a.pdf")
    assert dlg.save_file(".pdf") is None
    assert said == ["La tavola non è stata salvata: il disco è pieno"]
    assert pp.BLOCK not in doc.meta


def test_coordinates_hidden_in_the_file(make, doc, plan, tmp_path, monkeypatch):
    pypdf = pytest.importorskip("pypdf")
    dlg = make(doc, _plan(plan))
    dlg.dpi.setCurrentIndex(0)
    texts = []
    for n in range(2):
        _to(monkeypatch, tmp_path / f"{n}.pdf")
        dlg.save_file(".pdf")
        texts.append(" ".join(p.extract_text() for p in pypdf.PdfReader(str(tmp_path / f"{n}.pdf")).pages))
        if not n:
            assert not dlg.hide_note.isVisible()
            dlg.hide_box.click()
            assert "relative" in dlg.hide_note.text() and "scritti da te" in dlg.hide_note.text()
            assert not dlg.fields["heights"].isEnabled()
    plain, hidden = (t.replace(" ", "").replace(".", "").replace("\u202f", "").replace("\xa0", "") for t in texts)
    assert "32633" in plain and "40000" in plain
    assert "32633" not in hidden and "40000" not in hidden and "449999" not in hidden and "45000" not in hidden


# ---------------------------------------------------------------------------------------------------- the title block
def test_the_title_block_is_remembered(make, doc, plan, tmp_path, monkeypatch):
    logo = tmp_path / "logo.png"
    Image.new("RGB", (60, 30), (10, 90, 160)).save(logo)
    marked = []
    dlg = make(doc, _plan(plan), modified=lambda: marked.append(1))
    dlg.fields["author"].setText("Autrice Inventata")
    dlg.fields["institution"].setText("Museo Inventato")
    dlg.fields["title"].setText("Solo di questa")
    dlg._typed.add("title")
    dlg.add_logo(logo)
    dlg.language.setCurrentIndex(dlg.language.findData("en"))
    dlg.paper.setCurrentIndex(dlg.paper.findData("A3"))
    assert pp.BLOCK not in doc.meta and not pp.folder(doc).exists()  # only when a plate is made
    _to(monkeypatch, tmp_path / "a.pdf")
    dlg.dpi.setCurrentIndex(0)
    dlg.save_file(".pdf")
    assert marked
    doc.save()
    again = ppg.Document.open(doc.path)
    block = pp.block(again)
    assert block == {"author": "Autrice Inventata", "institution": "Museo Inventato", "logos": dlg.logos, "language": "en",
                     "paper": "A3"}
    assert (pp.folder(again) / dlg.logos[0]).exists()
    new = make(again, _plan(plan))
    assert new.fields["author"].text() == "Autrice Inventata" and new.paper.currentData() == "A3"
    assert new.language.currentData() == "en" and new.fields["title"].text() == "Saggio 1 - Orthophoto"
    assert len(new.sheet().block.logos) == 1
    new.fields["date"].setText("")
    assert new.sheet().block.date == ""


def test_closing_changes_nothing(make, doc, plan, asked):
    before = json.dumps(doc.meta, default=str)
    dlg = make(doc, _plan(plan), modified=lambda: pytest.fail("modified"))
    dlg.set_scale(20)
    dlg.reject()
    assert not dlg.isVisible() and not asked and json.dumps(doc.meta, default=str) == before
    assert not pp.folder(doc).exists() and not dlg.work.exists()


def test_closing_asks_for_an_author_typed(make, doc, plan, asked):
    dlg = make(doc, _plan(plan))
    dlg.fields["author"].setText("Autrice Inventata")
    dlg.close()
    assert len(asked) == 1 and dlg.isVisible()  # stay
    asked.answers = [1]
    dlg.close()
    assert not dlg.isVisible() and pp.BLOCK not in doc.meta
    dlg = make(doc, _plan(plan))
    dlg.fields["author"].setText("Autrice Inventata")
    asked.answers = [0]
    dlg.reject()
    assert pp.block(doc)["author"] == "Autrice Inventata"


def test_logos(make, doc, plan, tmp_path, said):
    dlg = make(doc, _plan(plan))
    svg = tmp_path / "logo.svg"
    svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    dlg.add_logo(svg)
    assert dlg.logos == [] and "PNG" in said[0]
    exif = Image.Exif()
    exif[0x013B] = "Persona Nascosta"
    Image.new("RGB", (60, 30), (10, 90, 160)).save(tmp_path / "l.jpg", exif=exif)
    for _ in range(4):
        dlg.add_logo(tmp_path / "l.jpg")
    assert len(dlg.logos) == 3 and not dlg.b_logo.isEnabled()
    assert all(b"Persona Nascosta" not in dlg.logo_path(n).read_bytes() for n in dlg.logos)
    dlg.remove_logo(dlg.logos[0])
    assert len(dlg.logos) == 2 and dlg.b_logo.isEnabled()


def test_last_choices_come_back(make, doc, plan):
    from pyarchinit_photogrammetry.gui import print_dialog as D

    dlg = make(doc, _plan(plan))
    dlg.paper.setCurrentIndex(dlg.paper.findData("A2"))
    dlg.orientation.setCurrentIndex(1)
    dlg.ticks[D.GRID].click()
    dlg.hide_box.click()
    dlg.reject()
    again = make(doc, _plan(plan))
    assert again.paper.currentData() == "A2" and not again.orientation.currentData()
    assert not again.ticks[D.GRID].isChecked() and again.ticks[D.NORTH].isChecked() and again.hide_box.isChecked()


# ---------------------------------------------------------------------------------------------------- the plates
def _three(make, doc, plan, **kw):
    dlg = make(doc, _plan(plan), **kw)
    dlg.dpi.setCurrentIndex(0)
    for name in ("Prima", "Seconda", "Terza"):
        dlg.fields["title"].setText(name)
        assert dlg.add_plate()["name"] == name
    return dlg


def test_the_list_of_plates(make, doc, plan, asked, monkeypatch, tmp_path, qapp):
    from pyarchinit_photogrammetry.gui import print_dialog as D

    marked = []
    dlg = _three(make, doc, plan, modified=lambda: marked.append(1))

    def names():
        return [e["name"] for e in pp.entries(doc)], [dlg.plates.item(i).text().split("\n")[0] for i in
                                                      range(dlg.plates.count())]

    assert names() == (["Prima", "Seconda", "Terza"], ["1. Prima", "2. Seconda", "3. Terza"])
    assert "B" in dlg.plates.item(0).text().split(", ")[-1] and "(3)" in dlg.tabs.tabText(1)
    dlg.tabs.setCurrentIndex(1)
    _wait(qapp, dlg)
    assert dlg.plate_page.pixmap is not None and not dlg.b_pdf.isVisible()
    marked.clear()
    dlg.plates.setCurrentRow(2)
    assert not dlg.b_down.isEnabled()
    dlg.move_plate(-1)
    assert names()[0] == ["Prima", "Terza", "Seconda"] and dlg.plates.currentRow() == 1 and marked
    monkeypatch.setattr(D.QInputDialog, "getText", lambda *a, **k: ("  Pianta   finale ", True))
    dlg.rename_plate()
    assert names()[1][1] == "2. Pianta finale"
    dlg.remove_plate()
    assert len(asked) == 1 and len(pp.entries(doc)) == 3  # not confirmed
    gone = pp.entries(doc)[1]["image"]
    asked.answers = [0]
    dlg.remove_plate()
    assert names()[0] == ["Prima", "Seconda"] and (pp.folder(doc) / gone).exists()
    doc.save()
    assert not (pp.folder(doc) / gone).exists() and len(list(pp.folder(doc).glob("tavola-*"))) == 2
    proposed = _to(monkeypatch, tmp_path / "tutte.pdf")
    assert dlg.save_plates() == tmp_path / "tutte.pdf" and proposed[0].endswith("scavo tavole.pdf")
    assert (tmp_path / "tutte.pdf").read_bytes().startswith(b"%PDF")


def test_a_plate_is_a_document_of_its_day(make, doc, plan, tmp_path, monkeypatch):
    """The survey gone, the plate opens and prints as it was."""
    dlg = _three(make, doc, plan)
    entry = pp.entries(doc)[0]
    first = np.asarray(pp.image_of(doc, entry)).copy()
    doc.save()
    plan.clear_raster()
    (tmp_path / "orto.tif").unlink()
    doc.remove_chunk(doc.chunks[0]) if hasattr(doc, "remove_chunk") else doc.chunks.clear()
    doc.save()
    again = ppg.Document.open(doc.path)
    alone = make(again, None, why="La vista è vuota")
    assert not alone.tabs.isTabEnabled(0) and alone.tabs.tabToolTip(0) == "La vista è vuota"
    assert alone.plates.count() == 3 and alone.plate_page.pixmap is not None
    assert (np.asarray(pp.image_of(again, pp.entries(again)[0])) == first).all()
    _to(monkeypatch, tmp_path / "una.pdf")
    assert alone.save_plate() == tmp_path / "una.pdf"
    assert dlg is not None


def test_a_project_never_saved(make, plan, asked, tmp_path, monkeypatch):
    d = ppg.Document()
    d.add_chunk("Saggio 1")
    dlg = make(d, _plan(plan), save=lambda: d.save(tmp_path / "nuovo.ppg"))
    dlg.dpi.setCurrentIndex(0)
    _to(monkeypatch, tmp_path / "a.pdf")
    assert dlg.save_file(".pdf") and not asked  # a file needs no project
    assert dlg.add_plate() is None and len(asked) == 1 and d.path is None
    asked.answers = [0]
    assert dlg.add_plate() and d.path is not None and len(pp.entries(d)) == 1


def _bad(doc):
    """Three plates of which the second holds a wrong scale, and something that is no plate."""
    doc.meta[pp.KEY][1]["sheet"]["scale"] = "1:50"
    doc.meta[pp.KEY].append("boh")


def test_bad_plates_do_not_stop_the_window(make, doc, plan, monkeypatch, tmp_path):
    _three(make, doc, plan)
    _bad(doc)
    doc.meta[pp.KEY][2]["dpi"] = None
    dlg = make(doc, _plan(plan))
    assert [dlg.plates.item(i).text().split("\n")[0] for i in range(dlg.plates.count())] == ["1. Prima", "3. Terza"]
    assert dlg.plates_bad.text() == "2 tavole non leggibili da questa versione."
    dlg.tabs.setCurrentIndex(1)
    dlg._plate_chosen(1)
    assert dlg.plate_page.pixmap is not None and not dlg.plate_page.text
    dlg.plates.setCurrentRow(1)
    dlg.move_plate(-1)
    assert len(doc.meta[pp.KEY]) == 4 and "boh" in doc.meta[pp.KEY]  # kept for the version that reads them


def test_a_plate_of_unsure_scale_is_said_and_not_printed(make, doc, plan, monkeypatch, tmp_path, asked):
    _three(make, doc, plan)
    doc.meta[pp.KEY][1]["dpi"] = 999
    dlg = make(doc, _plan(plan))
    dlg.tabs.setCurrentIndex(1)
    dlg._plate_chosen(1)
    assert dlg.plates.count() == 3 and dlg.plate_page.pixmap is None and "la scala non sarebbe" in dlg.plate_page.text
    _to(monkeypatch, tmp_path / "t.pdf")
    assert dlg.save_plates() is None and "2. Seconda: " in asked[0] and "la scala non sarebbe" in asked[0]


def test_a_plate_whose_logo_is_gone_is_printed_with_a_note(make, doc, plan, monkeypatch, tmp_path, asked):
    pp.folder(doc).mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (200, 600), (10, 90, 160)).save(tmp_path / "l.png")
    dlg = make(doc, _plan(plan))
    dlg.dpi.setCurrentIndex(0)
    dlg.add_logo(tmp_path / "l.png")
    assert dlg.add_plate()
    dlg.tabs.setCurrentIndex(1)
    dlg._plate_chosen(0)
    assert dlg.plate_said.isHidden()
    (pp.folder(doc) / pp.entries(doc)[0]["sheet"]["block"]["logos"][0]).unlink()
    dlg._plate_chosen(0)
    assert "logo" in dlg.plate_said.text() and not dlg.plate_said.isHidden() and dlg.plate_page.pixmap is not None
    _to(monkeypatch, tmp_path / "t.pdf")
    assert dlg.save_plates() == tmp_path / "t.pdf" and not asked and "senza" in dlg.said.text()


def test_a_wrong_title_block_does_not_stop_the_window(make, doc, plan):
    doc.meta[pp.BLOCK] = {"logos": 4, "author": ["x"], "paper": "A9", "language": "zz"}
    dlg = make(doc, _plan(plan))
    assert dlg.logos == [] and dlg.fields["author"].text() == "" and dlg.paper.currentData() == "A4"


def test_save_all_without_the_bad_ones(make, doc, plan, monkeypatch, tmp_path, asked, said):
    pypdf = pytest.importorskip("pypdf")
    dlg = _three(make, doc, plan)
    (pp.folder(doc) / pp.entries(doc)[1]["image"]).unlink()
    _to(monkeypatch, tmp_path / "t.pdf")
    assert dlg.save_plates() is None and "2. Seconda" in asked[0] and not (tmp_path / "t.pdf").exists()
    asked.answers = [0]
    assert dlg.save_plates() and len(pypdf.PdfReader(str(tmp_path / "t.pdf")).pages) == 2
    for e in pp.entries(doc):
        (pp.folder(doc) / e["image"]).unlink(missing_ok=True)
    assert dlg.save_plates() is None and "1. Prima" in said[-1] and "3. Terza" in said[-1]


def test_a_list_of_another_version_is_said(make, doc, plan, said):
    doc.meta[pp.KEY] = {"x": 1}
    dlg = make(doc, _plan(plan))
    assert dlg.add_plate() is None and "elenco delle tavole" in said[0] and doc.meta[pp.KEY] == {"x": 1}


def test_logos_of_a_project_never_saved_are_not_lost_in_silence(make, plan, asked, tmp_path, monkeypatch):
    d = ppg.Document()
    d.add_chunk("Saggio 1")
    Image.new("RGB", (60, 30), (10, 90, 160)).save(tmp_path / "l.png")
    dlg = make(d, _plan(plan), save=lambda: d.save(tmp_path / "nuovo.ppg"))
    dlg.add_logo(tmp_path / "l.png")
    dlg.dpi.setCurrentIndex(0)
    _to(monkeypatch, tmp_path / "a.pdf")
    assert dlg.save_file(".pdf") and "loghi" in dlg.said.text()
    asked.answers = [0]  # remember; then: save the project? no
    dlg.reject()
    assert len(asked) == 2 and dlg.isVisible() and d.path is None
    asked.answers = [0, 0]
    dlg.reject()
    assert not dlg.isVisible() and pp.block(d)["logos"] == dlg.logos and (pp.folder(d) / dlg.logos[0]).exists()


@pytest.fixture
def fresh(qapp, tmp_path, monkeypatch, said):
    """The window on a project never saved, with an orthophoto, a DEM, an index, an elevation, a kept DEM and a model; the
    system's window of the files saves it in ``w.target``."""
    import shutil

    import trimesh

    from pyarchinit_photogrammetry.core import versions
    from pyarchinit_photogrammetry.gui import main_window as mw

    d = ppg.Document()
    ch = d.add_chunk("Saggio 1")
    ch.crs = UTM
    for name, dem in (("orthomosaic", False), ("dem", True), ("index", True), ("elevation", False)):
        _raster(ch.data_dir / f"{name}.tif", dem=dem, w=420 if name == "elevation" else 400)
    ch._set_product("orthomosaic", ch.data_dir / "orthomosaic.tif")
    ch._set_product("dem", ch.data_dir / "dem.tif")
    versions.keep_active(ch, "dem")
    ch.meta["elevations"] = [{"id": "e1", "name": "Nord", "kind": "elevation", "orthophoto": "elevation.tif", "relief": "none.tif",
                              "v_is_height": True, "resolution": 0.02, "size": [420, 300], "depth": [-1.0, 1.0],
                              "bounds": [X0, Y0 - 6, X0 + 8.4, Y0], "crs": UTM,
                              "frame": {"kind": "plane", "origin": [0, 0, 0], "u_axis": [1, 0, 0], "v_axis": [0, 0, 1]}}]
    trimesh.creation.box((4.0, 3.0, 1.0)).export(ch.data_dir / "model.ply")
    ch._set_product("model", ch.data_dir / "model.ply")
    shutil.copy(ch.data_dir / "model.ply", ch.data_dir / "vecchio.ply")
    w = mw.MainWindow(d, autoconnect=False)
    w.runner.show_dialog = False
    w.resize(1200, 800)
    w.target = tmp_path / "salvato" / "scavo.ppg"
    w.target.parent.mkdir()
    monkeypatch.setattr(mw.QFileDialog, "getSaveFileName", lambda *a, **k: (str(w.target), ""))
    w.show()
    qapp.processEvents()
    yield w
    w.setWindowModified(False)
    w.close()
    w.deleteLater()
    qapp.processEvents()


def _show(w, what):
    view, ch = w.ortho_view, w.chunk
    if what == "dem":
        w._load_raster("dem")
    elif what == "index":
        w._load_raster("index", ch.data_dir / "index.tif")
    elif what == "version":
        w.show_version("dem", ch.meta["versions"]["dem"][0]["id"])
    elif what == "elevation":
        w.show_elevation(ch.meta["elevations"][0])
    else:
        view = w.model_view
        view.show_kind("model")
        if what == "3d version":
            view.show_version("model", ch.data_dir / "vecchio.ply", "di prima")
        view.set_ortho(True, save=False)
        cam = view.canvas.get_cam()
        cam.distance *= 0.7
        view.canvas._put_cam(cam)
    w.show_view(view)
    return view


def _state(w, view):
    """What a view shows, its files as they are called in the project."""
    root = w.doc.files_path.resolve()

    def rel(p):
        return None if p is None else str(Path(p).resolve().relative_to(root))

    if view is w.model_view:
        cam = view.canvas.get_cam()
        return view.kind, {k: rel(p) for k, p in view.paths.items()}, cam.distance, cam.R.tolist(), list(cam.target)
    z = None if view.z is None else np.nansum(view.z)
    t = view.transform()
    return (view.kind, rel(view.path), view.raster_title, w._raster_version, w.drawings_frame, view._dem_range, z,
            view.raster_visible, view.raster_opacity, t.m11(), view.mapToScene(0, 0).toTuple(), sorted(view.layers))


def test_the_legend_of_what_the_program_draws(qapp, fresh, make):
    """The units of the project with the definition of their record, and the marker: as the program itself draws them."""
    from types import SimpleNamespace

    from shapely.geometry import box

    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon

    w = fresh
    _show(w, "dem")
    w.units = [UnitPolygon(box(X0 + 1 + i, Y0 - 2, X0 + 1.8 + i, Y0 - 1), us=str(i + 1), area="1", sito="Scavo",
                           attributes={"disegnatore": "Maria Rossi"}) for i in range(3)]
    rows = [dict(unita_tipo="US", area="1", us=1, d_stratigrafica="strato di crollo", schedatore="Maria Rossi"),
            dict(unita_tipo="US", area="1", us=2, d_stratigrafica=None, d_interpretativa="taglio"),
            dict(unita_tipo="US", area="1", us=3, d_stratigrafica="una"), dict(unita_tipo="US", area="1", us=3, d_stratigrafica="altra")]
    w.pa = SimpleNamespace(us_rows=lambda sites: rows if "Scavo" in sites else [], close=lambda: None)
    try:
        for i, u in enumerate(w.units):
            w._draw_unit(u, i)
        dlg = make(w.doc, w._print_source()[0]())
        assert _rows(dlg)[:3] == ["US 1 – strato di crollo", "US 2 – taglio", "US 3"]  # two records of one number: not said
        assert "Rossi" not in repr(dlg.sheet().drawings)

        def broken(_sites):
            raise OSError("no answer")

        w.pa.us_rows = broken
        assert _rows(make(w.doc, w._print_source()[0]()))[:3] == ["US 1", "US 2", "US 3"]
    finally:
        w.pa = None


def test_the_directions_are_asked_only_where_they_are_read(qapp, fresh, monkeypatch):
    """*Visualizzazioni del rilievo*: the hillshade from several directions has its own four lights."""
    from pyarchinit_photogrammetry.gui import dialogs

    _show(fresh, "dem")
    seen = {}

    def look(dialog):
        box, spin = dialog.widgets["method"][1], dialog.widgets["directions"][1]
        for i in range(box.count()):
            box.setCurrentIndex(i)
            seen[box.itemData(i)] = spin.isEnabled()
        return 0

    monkeypatch.setattr(dialogs.ParamDialog, "exec", look)
    fresh.relief_visualisation()
    assert {k for k, on in seen.items() if on} == {"svf", "openness_pos", "openness_neg"} and "multi_hillshade" in seen


SHOWN = ["dem", "index", "version", "elevation", "3d", "3d version"]


@pytest.mark.parametrize("what", SHOWN)
def test_a_plate_of_a_project_never_saved(qapp, fresh, asked, make, what):
    """It is saved first, and the view stays on what is being printed."""
    w = fresh
    view = _show(w, what)
    if view is w.ortho_view:
        view.scale(1.7, 1.7)
        view.set_raster_opacity(0.6)
        view.add_line([(X0 + 1, Y0 - 1), (X0 + 2, Y0 - 2)], layer="Di un plugin")
    qapp.processEvents()
    before = _state(w, view)
    source, why = w._print_source()
    assert not why

    def save():
        w.save_document()
        if view is w.ortho_view:  # a disk that keeps the times of the files to two seconds
            os.utime(view.path, (view.path.stat().st_mtime + 2,) * 2)

    dlg = make(w.doc, source(), save=save)
    dlg.dpi.setCurrentIndex(0)
    dlg.fields["title"].setText("Titolo mio")
    dlg.fields["author"].setText("Ada Esempio")
    asked.answers = [0]
    entry = dlg.add_plate()
    assert entry and entry["name"] == "Titolo mio" and entry["sheet"]["block"]["author"] == "Ada Esempio"
    assert w.doc.path == w.target.resolve() and _state(w, view) == before and not dlg.source.changed()
    assert pp.problems(w.doc, [entry]) == {}


@pytest.mark.parametrize("what", SHOWN)
def test_saving_leaves_the_views_on_what_they_show(qapp, fresh, what):
    w = fresh
    assert w.save_document()
    view = _show(w, what)
    qapp.processEvents()
    before = _state(w, view)
    assert w.save_document() and _state(w, view) == before
    w.target = w.target.with_name("altro.ppg")
    assert w.save_document(ask=True) and _state(w, view) == before  # in the folder of the new one
    qapp.processEvents()
    assert _state(w, view) == before


def test_a_raster_rebuilt_before_saving_is_still_refused(qapp, fresh, asked, make, said):
    w = fresh
    _show(w, "dem")
    dlg = make(w.doc, w._print_source()[0](), save=w.save_document)
    dem = w.chunk.data_dir / "dem.tif"
    _raster(dem, dem=True)
    os.utime(dem, (dem.stat().st_mtime + 60,) * 2)
    asked.answers = [0]
    assert dlg.add_plate() is None and "cambiato" in said[-1]


def test_the_shortcut_is_written_as_the_system_does(fresh):
    from PySide6.QtGui import QKeySequence

    native = QKeySequence("Ctrl+P").toString(QKeySequence.SequenceFormat.NativeText)
    fresh.show_view(fresh.ortho_view)
    assert f"({native})" in fresh.a_print_view.toolTip()


def test_what_cannot_be_read_keeps_its_place(make, doc, plan, asked):
    dlg = _three(make, doc, plan)
    a, b, c = doc.meta[pp.KEY]
    doc.meta[pp.KEY] = ["boh", a, {"x": 1}, b, c]
    dlg.fill_plates(0)
    dlg.move_plate(1)
    assert doc.meta[pp.KEY] == ["boh", b, {"x": 1}, a, c]
    asked.answers = [0]
    dlg.remove_plate()
    assert doc.meta[pp.KEY] == ["boh", b, {"x": 1}, c]


def test_save_all_names_a_plate_with_half_a_character(make, doc, plan, monkeypatch, tmp_path, asked):
    dlg = _three(make, doc, plan)
    doc.meta[pp.KEY][0]["name"] = "Prima\ud800"
    doc.meta[pp.KEY][1]["sheet"]["block"]["title"] = "Seconda\ud800"
    dlg.fill_plates(0)
    asked.answers = [0]
    _to(monkeypatch, tmp_path / "t.pdf")
    assert dlg.save_plates() and "carattere" in asked[0] and "2. Seconda" in asked[0]


@pytest.mark.parametrize("forward, up, it, en", [
    ((0, 0, -1), (0, 1, 0), "Vista dall'alto", "View from above"), ((0, 1, 0), (0, 0, 1), "Vista da sud", "View from the south"),
    ((-1, 0, 0), (0, 0, 1), "Vista da est", "View from the east"), ((0, -1, 0), (0, 0, 1), "Vista da nord", "View from the north"),
    ((1, 1, 0), (0, 0, 1), "Vista da sud-ovest", "View from the south-west"), ((1, 1, -1), (0, 0, 1), "Assonometria", "Axonometric view")])
def test_the_title_of_a_3d_view(make, doc, model, forward, up, it, en):
    from pyarchinit_photogrammetry.gui.scene import OrbitCamera

    cam = model.canvas.get_cam()
    cam.ortho, cam.R = True, OrbitCamera.looking(np.asarray(forward, float), np.asarray(up, float))
    model.canvas._put_cam(cam)
    dlg = make(doc, _model(model))
    assert dlg.fields["title"].text() == f"Saggio 1 - {it}"
    dlg.language.setCurrentIndex(dlg.language.findData("en"))
    assert dlg.fields["title"].text() == f"Saggio 1 - {en}"


def test_the_title_of_a_perspective_and_of_a_local_side(make, doc, model):
    from pyarchinit_photogrammetry.gui.scene import OrbitCamera

    cam = model.canvas.get_cam()
    cam.ortho, cam.R = True, OrbitCamera.looking(np.array([0.0, 1, 0]), np.array([0.0, 0, 1]))
    model.canvas._put_cam(cam)
    model.chunk.crs = "LOCAL"
    assert make(doc, _model(model)).fields["title"].text() == "Saggio 1 - Vista di lato"  # its north is not known
    model.set_ortho(False, save=False)
    assert make(doc, _model(model)).fields["title"].text() == "Saggio 1 - Prospettiva"


def _right(canvas, *points):
    """The right button pressed at the first of ``points``, moved to the others and released at the last."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    right, none = Qt.MouseButton.RightButton, Qt.MouseButton.NoButton

    def event(kind, p, b, bs):
        at = QPointF(*p)
        return QMouseEvent(kind, at, canvas.mapToGlobal(at), b, bs, Qt.KeyboardModifier.NoModifier)

    canvas.mousePressEvent(event(QMouseEvent.Type.MouseButtonPress, points[0], right, right))
    for p in points[1:]:
        canvas.mouseMoveEvent(event(QMouseEvent.Type.MouseMove, p, none, right))
    canvas.mouseReleaseEvent(event(QMouseEvent.Type.MouseButtonRelease, points[-1], right, none))


def test_a_right_click_is_no_drag_and_a_drag_is_no_click(model):
    canvas, asked = model.canvas, []
    canvas.menu_requested.connect(asked.append)
    at = np.array(canvas.get_cam().target)
    _right(canvas, (100, 100), (102, 101))
    assert len(asked) == 1 and (canvas.get_cam().target == at).all()  # a hand that trembles moves nothing
    _right(canvas, (100, 100), (180, 100), (101, 100))  # away and back
    assert len(asked) == 1
    _right(canvas, (100, 100), (160, 100))
    assert len(asked) == 1 and not np.allclose(canvas.get_cam().target, at)


@pytest.mark.parametrize("how", ["drawing", "measure", "selection"])
def test_no_menu_while_something_is_being_done(model, how):
    asked = []
    model.canvas.menu_requested.connect(asked.append)
    if how == "drawing":
        model.start_drawing("line")
    elif how == "measure":
        model.start_measure("line")
    else:
        model.start_lasso()
    _right(model.canvas, (100, 100))
    assert not asked


# ---------------------------------------------------------------------------------------------------- how it looks
def test_the_controls_are_as_wide_as_their_own_font(make, doc, plan, qapp):
    """The style gives the window a font of its own: a large one of the system does not widen the column."""
    from pyarchinit_photogrammetry.gui import theme

    font, style, palette, widths = qapp.font(), qapp.styleSheet(), qapp.palette(), []
    theme.apply(qapp, "light")
    try:
        for factor in (1.0, 2.5):
            larger = qapp.font()
            larger.setPointSizeF(font.pointSizeF() * factor)
            qapp.setFont(larger)
            widths.append(make(doc, _plan(plan)).column.width())
    finally:
        qapp.setStyleSheet(style)
        qapp.setPalette(palette)
        qapp.setFont(font)
    assert widths[0] == widths[1]


@pytest.mark.parametrize("factor", [1.0, 1.3, 1.6])
@pytest.mark.parametrize("language", ["it", "en"])
def test_nothing_is_cut(make, doc, plan, qapp, tmp_path, factor, language):
    from PySide6.QtWidgets import QAbstractButton, QLabel

    from pyarchinit_photogrammetry.gui import theme

    font = qapp.font()
    larger = qapp.font()
    larger.setPointSizeF(font.pointSizeF() * factor)
    i18n.set_current(language)
    style, palette = qapp.styleSheet(), qapp.palette()
    theme.apply(qapp, "light")
    qapp.setFont(larger)
    try:
        _drawn(plan, 200)
        plan.add_point(X0 + 1, Y0 - 5.5)
        dlg = make(doc, _plan(plan, "LOCAL"))
        Image.new("RGB", (900, 300), (10, 90, 160)).save(tmp_path / "largo.png")
        for _ in range(3):
            dlg.add_logo(tmp_path / "largo.png")
        dlg.hide_box.click()
        dlg.resize(1280, 760)
        _wait(qapp, dlg)
        assert dlg.width() <= 1280 and dlg.height() <= 760
        assert dlg.page.width() >= 320 and dlg.page.height() >= 280
        inner = dlg.column.widget()
        assert inner.width() <= dlg.column.viewport().width()
        assert len(dlg.logos) == 3
        right = dlg.column.viewport().mapToGlobal(dlg.column.viewport().rect().topRight()).x()
        logos = [b for b in inner.findChildren(QAbstractButton) if not b.icon().isNull() and not b.text()
                 and b.isVisible()]  # not those taken away, deleted later
        for w in (dlg.b_fit, dlg.b_logo, *logos):
            assert w.mapToGlobal(w.rect().topRight()).x() <= right, w.text()
        assert len(logos) == 3
        for w in inner.findChildren(QAbstractButton) + inner.findChildren(QLabel):
            if not w.isVisible() or not w.text():
                continue
            assert w.geometry().right() <= w.parentWidget().width(), w.text()
            if isinstance(w, QLabel) and w.wordWrap():
                assert w.height() >= w.heightForWidth(w.width()), w.text()
            else:
                assert w.width() >= w.minimumSizeHint().width(), w.text()
    finally:
        qapp.setStyleSheet(style)
        qapp.setPalette(palette)
        qapp.setFont(font)
        i18n.set_current("it")


# ---------------------------------------------------------------------------------------------------- in the window
def test_the_command_in_the_window(qapp, processed, tmp_path, monkeypatch):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    from pyarchinit_photogrammetry.gui import print_actions, print_dialog
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    document, ch, _ = processed
    w = MainWindow(document, autoconnect=False)
    w.runner.show_dialog = False
    w.resize(1300, 800)
    w.show()
    qapp.processEvents()
    try:
        a = w.a_print_view
        assert a.shortcut().toString() == "Ctrl+P" and a in w.file_menu.actions()
        assert a not in w.drawing_toolbar.actions()  # with the fonts of Windows it has no room for another text
        assert a in w.raster_rail.actions_of("layers") and a in w.model_view.rail.actions_of("view")
        seen = []

        class Dialog:
            def __init__(self, doc, source, why="", **kw):
                seen.append((source, kw["label"]))

            setModal = deleteLater = lambda self, *a: None

            def exec(self):
                return 0

        monkeypatch.setattr(print_dialog, "PrintDialog", Dialog)
        w.show_view(w.ortho_view)
        assert a.isEnabled()
        a.trigger()
        assert isinstance(seen[0][0], print_dialog.PlanSource) and seen[0][1] == ch.label and seen[0][0].crs == ch.crs
        w.show_view(w.model_view)
        a.trigger()
        assert isinstance(seen[1][0], print_dialog.ModelSource)
        w.show_view(w.photo_view)
        assert not a.isEnabled() and "Ortofoto / DEM" in a.toolTip()
        w.show_view(w.ortho_view)
        w.ortho_view.clear_raster()
        assert not a.isEnabled() and "ortofoto" in a.toolTip()
        w.show_view(w.model_view)
        w._busy(True)
        w._busy(False)
        assert a.isEnabled()

        # right click on the 3D view: a menu without dragging, a pan when dragging
        asked = []
        canvas = w.model_view.canvas
        canvas.menu_requested.disconnect()
        canvas.menu_requested.connect(asked.append)
        right, none = Qt.MouseButton.RightButton, Qt.MouseButton.NoButton
        for dx in (0, 60):
            at = QPointF(100 + dx, 100)
            canvas.mousePressEvent(QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(100, 100),
                                               canvas.mapToGlobal(QPointF(100, 100)), right, right, Qt.KeyboardModifier.NoModifier))
            canvas.mouseReleaseEvent(QMouseEvent(QMouseEvent.Type.MouseButtonRelease, at, canvas.mapToGlobal(at), right, none,
                                                 Qt.KeyboardModifier.NoModifier))
            assert len(asked) == 1
        menus = []

        class Menu(print_actions.QMenu):
            def exec(self, *_a):
                menus.append([x.text() for x in self.actions()])

        monkeypatch.setattr(print_actions, "QMenu", Menu)
        w._model_menu(asked[0])
        assert "Stampa vista..." in menus[0]
        assert list(w.ortho_view.context_actions) == [a]
    finally:
        w.setWindowModified(False)
        w.close()


def test_a_frame_that_is_no_place_has_no_system():
    from pyarchinit_photogrammetry.gui.print_actions import in_area_of_use

    assert in_area_of_use(UTM, X0, Y0) and not in_area_of_use(UTM, 3.0, 2.0)
    assert not in_area_of_use("LOCAL", X0, Y0) and in_area_of_use("EPSG:2193", 1750000, 5430000)
