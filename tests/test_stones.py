"""Stone-by-stone drawing: SAM's masks filtered by size and shape, exported for a drawing."""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from pyarchinit_photogrammetry.archaeo import stones as st
from pyarchinit_photogrammetry.engine.dem import write_geotiff

RES = 0.005  # a 2 x 1.5 m wall face, 5 mm pixels


class WallSegmenter:
    """SAM-like masks of a wall face: every stone, the mortar around them and a few specks."""

    def segment_auto(self, image, **options):
        dark = (image[..., 0] < 100).astype(np.uint8)
        n, lab = cv2.connectedComponents(dark)
        masks = [lab == i for i in range(1, n)]
        masks.append(dark == 0)  # the mortar: one big mask
        speck = np.zeros(dark.shape, bool)
        speck[5:8, 5:8] = True  # a 1.5 cm speck
        masks.append(speck)
        return masks


@pytest.fixture
def wall(tmp_path):
    rng = np.random.default_rng(3)
    img = np.full((300, 400, 3), 190, np.uint8)  # mortar
    centres = []
    for r in range(40, 300, 70):
        for c in range(45, 400, 85):
            a, b = rng.integers(22, 34), rng.integers(16, 26)
            cv2.ellipse(img, (int(c), int(r)), (int(a), int(b)), float(rng.integers(0, 30)), 0, 360, (70, 60, 55), -1)
            centres.append((c, r))
    path = write_geotiff(tmp_path / "prospetto.tif", np.moveaxis(img, -1, 0), (0.0, 1.5), RES, None)
    return path, len(centres)


def test_keep_stones_by_size_and_shape():
    from shapely.geometry import Point, Polygon

    stone = Point(0, 0).buffer(0.1)  # 20 cm
    speck = Point(1, 1).buffer(0.01)
    face = Polygon([(0, 0), (3, 0), (3, 2), (0, 2)])  # the whole wall: too big
    ring = Point(5, 5).buffer(0.2).difference(Point(5, 5).buffer(0.17))  # a thin crescent: not solid
    kept = st.keep_stones([stone, speck, face, ring], min_size=0.05, max_size=1.0)
    assert kept == [stone]


def test_find_and_export_stones(wall, tmp_path):
    import ezdxf

    path, n = wall
    stones = st.find_stones(path, WallSegmenter(), min_size=0.1, max_size=0.6, resolution=RES)
    assert len(stones) == n  # every stone once, no mortar, no speck
    assert all(0.1 <= st.size_of(s) <= 0.6 for s in stones)
    x0, y0, x1, y1 = path_bounds = (0.0, 0.0, 2.0, 1.5)
    assert all(x0 <= s.bounds[0] and s.bounds[2] <= x1 and y0 <= s.bounds[1] and s.bounds[3] <= y1 for s in stones)
    dxf = st.export_stones(stones, tmp_path / "pietre.dxf")
    lines = [e for e in ezdxf.readfile(dxf).modelspace() if e.dxftype() == "LWPOLYLINE"]
    assert len(lines) == n and all(e.closed and e.dxf.layer == "PIETRE" for e in lines)
    svg = st.export_stones(stones, tmp_path / "pietre.svg", scale=20).read_text()
    width = (max(s.bounds[2] for s in stones) - min(s.bounds[0] for s in stones)) * 50 + 20  # 1:20, 1 cm margins
    assert svg.count("<path") == n and f'width="{width:.1f}mm"' in svg
    gj = st.export_stones(stones, tmp_path / "pietre.geojson").read_text()
    assert gj.count('"Feature"') == n
    part = st.find_stones(path, WallSegmenter(), bounds=(0.0, 0.75, 1.0, 1.5), min_size=0.1, max_size=0.6,
                          resolution=RES)
    assert 0 < len(part) < n and path_bounds


def test_stones_in_the_window(wall, tmp_path, monkeypatch):
    import os

    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PPG_RENDERER", "software")
    import shutil

    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    import pyarchinit_photogrammetry as ppg

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    from pyarchinit_photogrammetry.gui import main_window as mw

    path, n = wall
    doc = ppg.Document()
    ch = doc.add_chunk("Muro")
    doc.save(tmp_path / "muro.ppg")
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    ortho = shutil.copy(path, ch.data_dir / "orthomosaic.tif")
    ch._set_product("orthomosaic", ortho)
    doc.save()
    w = mw.MainWindow(doc, autoconnect=False, check_updates=False)
    w.runner.show_dialog = False
    w.show()
    app.processEvents()
    monkeypatch.setattr(w, "_segmenter", lambda: WallSegmenter())
    monkeypatch.setattr(w, "_sam_available", lambda then=None: True)
    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(
        lambda cls, parent, title, fields, intro="": {"min_size": 0.1, "max_size": 0.6, "thoroughness": "normale",
                                                      "scale": 20.0}))
    w.draw_stones(None)
    w.runner.wait()
    app.processEvents()
    key = "orthomosaic.tif"
    assert len(w.stones[key]) == n and len(w.ortho_view.layers[mw.STONES_LAYER]["features"]) == n
    w.ortho_view.selection = [w.ortho_view.layers[mw.STONES_LAYER]["features"][0][0]]
    assert w.delete_selected(confirm=False) == 1
    assert len(w.stones[key]) == n - 1 and len(w.ortho_view.layers[mw.STONES_LAYER]["features"]) == n - 1
    out = tmp_path / "pietre.dxf"
    monkeypatch.setattr(mw.QFileDialog, "getSaveFileName", lambda *a, **k: (str(out), ""))
    w.export_stones_drawing()
    assert out.exists()
    w.save_document()
    w.setWindowModified(False)
    w.close()
    again = mw.MainWindow(ppg.Document.open(tmp_path / "muro.ppg"), autoconnect=False, check_updates=False)
    assert len(again.stones[key]) == n - 1
    again.setWindowModified(False)
    again.close()


def test_stones_dialog_advanced_fields(wall, tmp_path, monkeypatch):
    """The dialog of *Pietre (SAM)*: method, green filter, area and the advanced SAM settings reach find_stones and
    are kept for next time; an empty advanced field is automatic."""
    import os

    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PPG_RENDERER", "software")
    import shutil

    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication, QLineEdit
    from shapely.geometry import box

    import pyarchinit_photogrammetry as ppg

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    from pyarchinit_photogrammetry.gui import main_window as mw

    path, n = wall
    doc = ppg.Document()
    ch = doc.add_chunk("Muro")
    doc.save(tmp_path / "muro.ppg")
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    ch._set_product("orthomosaic", shutil.copy(path, ch.data_dir / "orthomosaic.tif"))
    doc.save()
    w = mw.MainWindow(doc, autoconnect=False, check_updates=False)
    w.runner.show_dialog = False
    w.show()
    app.processEvents()
    area = box(0.0, 0.75, 1.0, 1.5)
    monkeypatch.setattr(w, "_segmenter", lambda: WallSegmenter())
    monkeypatch.setattr(w, "_sam_available", lambda then=None: True)
    monkeypatch.setattr(w, "selected_polygon", lambda: area)
    seen, asked = {}, []
    real = st.find_stones

    def spy(raster, segmenter, **kw):
        seen.update(kw)
        return real(raster, segmenter, **kw)

    monkeypatch.setattr(st, "find_stones", spy)

    def ask(cls, parent, title, fields, intro=""):
        asked.append([f.name for f in fields])
        dlg = mw.ParamDialog(title, fields, parent)  # the real widgets of the fields
        for name, value in {"resolution": "0.005", "points_per_side": "24", "iou": "0.6", "tile": ""}.items():
            edit = dlg.widgets[name][1]
            assert isinstance(edit, QLineEdit)
            edit.setText(value)
        v = dlg.values()
        dlg.deleteLater()
        return {**v, "min_size": 0.1, "max_size": 0.6, "method": "tiles", "green": True, "max_green": 0.05}

    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(ask))
    w.draw_stones((0.0, 0.0, 2.0, 1.5))
    w.runner.wait()
    app.processEvents()
    assert {"min_size", "max_size", "method", "thoroughness", "green", "max_green", "in_area", "resolution", "tile",
            "points_per_side", "iou", "stability", "min_solidity"} <= set(asked[0])
    assert seen["method"] == "tiles" and seen["resolution"] == 0.005 and seen["points_per_side"] == 24
    assert seen["iou_threshold"] == 0.6 and seen["stability_threshold"] is None and seen["tile"] is None
    assert seen["max_green"] == 0.05 and seen["min_solidity"] == 0.75 and seen["area"].equals(area)
    stones = w.stones["orthomosaic.tif"]
    assert 0 < len(stones) < n and all(area.contains(s.centroid) for s in stones)
    assert w.settings.value("stones/method") == "tiles"
    fields = {f.name: f for f in w._stones_fields(False)}
    assert "in_area" not in fields and fields["points_per_side"].default == 24.0 and fields["tile"].default is None
    good = {"min_size": 0.1, "max_size": 0.6, "method": "tiles"}
    for bad in ({"tile": 16}, {"iou": 1.5}, {"stability": -0.1}, {"resolution": 0}, {"points_per_side": 0},
                {"min_size": 0.7}):
        with pytest.raises(ValueError):
            w._stones_options({**good, **bad})
    assert w.settings.value("stones/method") == "tiles"
    w.setWindowModified(False)
    w.close()


def _stones_window(wall, tmp_path):
    import os

    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PPG_RENDERER", "software")
    import shutil

    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    import pyarchinit_photogrammetry as ppg

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    from pyarchinit_photogrammetry.gui import main_window as mw

    path, _n = wall
    doc = ppg.Document()
    ch = doc.add_chunk("Muro")
    doc.save(tmp_path / "muro.ppg")
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    ch._set_product("orthomosaic", shutil.copy(path, ch.data_dir / "orthomosaic.tif"))
    doc.save()
    w = mw.MainWindow(doc, autoconnect=False, check_updates=False)
    w.runner.show_dialog = False
    w.show()
    app.processEvents()
    return app, mw, w


def test_stones_area_from_the_polygon_selected_before_the_tool(wall, tmp_path, monkeypatch):
    """The documented steps: select a polygon with Seleziona, choose Pietre in the menu of SAM, drag a box. Choosing
    the tool clears the selection of the view; the polygon selected just before is still the area offered."""
    import numpy as np
    from shapely.geometry import box

    app, mw, w = _stones_window(wall, tmp_path)
    monkeypatch.setattr(w, "_segmenter", lambda: WallSegmenter())
    monkeypatch.setattr(w, "_sam_available", lambda then=None: True)
    seen, asked = {}, []
    real = st.find_stones

    def spy(raster, segmenter, **kw):
        seen.update(kw)
        return real(raster, segmenter, **kw)

    monkeypatch.setattr(st, "find_stones", spy)

    def ask(cls, parent, title, fields, intro=""):
        asked.append({f.name: f.default for f in fields})
        return {f.name: f.default for f in fields if f.kind != "heading"} | {"min_size": 0.1, "max_size": 0.6}

    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(ask))
    area = box(0.0, 0.75, 1.0, 1.5)
    view = w.ortho_view
    item = view.add_polygon(np.asarray(area.exterior.coords)[:-1], "area", layer="Aree")
    w.set_draw_mode("select")
    view.select_items([item])
    assert w.selected_polygon() is not None
    w._set_sam_tool("stones")
    w.set_draw_mode("sam")
    w._sam_rect(0.0, 0.0, 2.0, 1.5)
    w.runner.wait()
    app.processEvents()
    assert asked and asked[0].get("in_area") is True
    assert seen["area"].equals(area)
    # a box away from the polygon: no area offered, and the stones of that box found
    asked.clear()
    seen.clear()
    w._sam_rect(1.2, 0.0, 2.0, 0.7)
    w.runner.wait()
    app.processEvents()
    assert asked and "in_area" not in asked[0] and seen["area"] is None
    # the feature deleted (or undone) after it was selected: forgotten
    asked.clear()
    layer = view.layers["Aree"]
    layer["features"] = [f for f in layer["features"] if f[0] is not item]
    view.scene().removeItem(item)
    w._sam_rect(0.0, 0.0, 2.0, 1.5)
    w.runner.wait()
    app.processEvents()
    assert asked and "in_area" not in asked[0] and w._sam_area is None
    # selected again, then another mode in between with nothing selected: the polygon is forgotten
    item = view.add_polygon(np.asarray(area.exterior.coords)[:-1], "area", layer="Aree")
    w.set_draw_mode("select")
    view.select_items([item])
    w.set_draw_mode("sam")
    assert w._sam_area is not None
    asked.clear()
    w.set_draw_mode("pan")
    w.set_draw_mode("sam")
    w._sam_rect(0.0, 0.0, 2.0, 1.5)
    w.runner.wait()
    app.processEvents()
    assert asked and "in_area" not in asked[0]
    w.setWindowModified(False)
    w.close()
