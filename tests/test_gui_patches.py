"""Patches of the orthomosaic and of the texture in the interface (offscreen): draw an area,
choose its photo, the orthomosaic changes there only; delete the patch and it comes back."""
from __future__ import annotations

import os
import shutil

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp, processed, tmp_path):
    from PySide6.QtCore import QSettings

    import pyarchinit_photogrammetry as ppg

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    src, _ch, _ = processed
    d = tmp_path / "progetto"
    d.mkdir()
    shutil.copy2(src.path, d / src.path.name)
    shutil.copytree(src.files_dir, d / src.files_dir.name)
    shutil.copytree(src.path.parent / "photos", d / "photos")
    doc = ppg.Document.open(d / src.path.name)
    w = MainWindow(doc, autoconnect=False)
    w.runner.show_dialog = False
    w.resize(1400, 900)
    w.show()
    qapp.processEvents()
    yield w
    w.photos.stop()
    w.setWindowModified(False)
    w.close()


class _Choose:
    """Stands in for PatchDialog: takes the photo the test asks for, remembers what it saw."""

    seen: list = []
    pick = staticmethod(lambda cands: [cands[-1]["label"]])
    texture = False
    surface = "dem"

    def __init__(self, title, current, candidates, intro="", kind="ortho", texture=None, parent=None):
        self.kind, self.current, self.candidates, self.texture_offered = kind, current, candidates, texture
        _Choose.seen.append(self)

    def exec(self):
        from PySide6.QtWidgets import QDialog

        return QDialog.DialogCode.Accepted

    def values(self):
        return {"photos": _Choose.pick(self.candidates), "mode": "assign", "surface": _Choose.surface,
                "texture": bool(_Choose.texture and self.texture_offered is not None)}


def _read(path):
    import rasterio

    with rasterio.open(path) as src:
        return src.read(), src.transform, src.bounds


def test_patch_tool_assigns_a_photo_and_delete_takes_it_away(win, qapp, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from shapely import contains_xy
    from shapely.geometry import Polygon

    from pyarchinit_photogrammetry.gui import main_window as mw

    w = win
    v = w.ortho_view
    ch = w.chunk
    monkeypatch.setattr(mw, "PatchDialog", _Choose)
    _Choose.seen = []
    _Choose.texture = True
    _Choose.surface = "ground"
    before, tr, b = _read(ch.orthomosaic_path)
    w._show_raster("dem")
    w.start_patch()  # the patch tool works on the orthomosaic: the view switches to it
    assert v.kind == "ortho" and v.mode == "patch" and w.draw_actions["patch"].isChecked()
    v.fit()
    qapp.processEvents()

    def vp(fx, fy):
        return v.mapFromScene(v.scene_pt(b.left + fx * (b.right - b.left), b.bottom + fy * (b.top - b.bottom)))

    QTest.mousePress(v.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, vp(0.35, 0.35))
    QTest.mouseMove(v.viewport(), vp(0.5, 0.5))
    QTest.mouseMove(v.viewport(), vp(0.65, 0.6))
    QTest.mouseRelease(v.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, vp(0.65, 0.6))
    w.runner.wait()  # the photos of the area and their previews
    qapp.processEvents()
    w.runner.wait()  # the patch and the update of the orthomosaic
    qapp.processEvents()
    dlg = _Choose.seen[-1]
    assert dlg.kind == "ortho" and len(dlg.candidates) >= 3
    assert all(c["preview"] is not None and c["preview"].shape[2] == 4 for c in dlg.candidates)
    assert all(set(c["previews"]) == {"dem", "ground"} for c in dlg.candidates)
    assert dlg.current is not None and dlg.current.shape == dlg.candidates[0]["preview"].shape
    assert dlg.texture_offered is not None  # the model has a texture: it can be corrected too
    patches = ch.ortho_patches
    assert len(patches) == 1 and patches[0]["photos"] == [dlg.candidates[-1]["label"]]
    assert patches[0]["surface"] == "ground"
    assert ch.meta["orthomosaic"]["applied_patches"] == patches
    assert ch.meta["texture"]["patches"][-1]["photos"] == patches[0]["photos"]
    assert mw.PATCH_LAYER in v.layers and len(v.features(mw.PATCH_LAYER)) == 1
    after, _, _ = _read(ch.orthomosaic_path)
    geom = Polygon(patches[0]["polygon"])
    rows, cols = np.mgrid[0:after.shape[1], 0:after.shape[2]]
    x, y = tr.c + (cols + 0.5) * tr.a, tr.f + (rows + 0.5) * tr.e
    outside = ~contains_xy(geom.buffer(0.01), x, y)
    assert np.array_equal(after[:, outside], before[:, outside])
    assert not np.array_equal(after, before)
    # the patch layer: select it and delete it, the orthomosaic comes back as it was
    w.set_draw_mode("select")
    v.select_items([v.layers[mw.PATCH_LAYER]["features"][0][0]])
    assert w.delete_selected(confirm=False) == 1
    w.runner.wait()
    qapp.processEvents()
    assert ch.ortho_patches == []
    again, _, _ = _read(ch.orthomosaic_path)
    assert np.array_equal(again, before)
    assert not v.features(mw.PATCH_LAYER)


def test_texture_of_faces_chosen_with_the_lasso(win, qapp, monkeypatch):
    from pyarchinit_photogrammetry.gui import main_window as mw
    from pyarchinit_photogrammetry.io.mesh_ply import read_mesh

    w = win
    ch = w.chunk
    monkeypatch.setattr(mw, "PatchDialog", _Choose)
    _Choose.seen = []
    _Choose.pick = staticmethod(lambda cands: [c["label"] for c in cands[:2]])
    w._show_model("model_textured")
    qapp.processEvents()
    mesh = read_mesh(ch.product_path("model"))
    tri = ch.to_world(mesh.xyz)[mesh.faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    up = np.nonzero(n[:, 2] / np.linalg.norm(n, axis=1) > 0.9)[0][:400]
    answers = {"action": "texture", "through": False, "keep_copy": False}
    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(lambda cls, *a, **k: dict(answers)))
    mask = np.zeros(len(mesh.faces), bool)
    mask[up] = True
    w._faces_selected(mask, mask)
    w.runner.wait()
    qapp.processEvents()
    w.runner.wait()
    qapp.processEvents()
    dlg = _Choose.seen[-1]
    assert dlg.kind == "faces" and dlg.candidates and dlg.candidates[0]["preview"] is not None
    rec = ch.meta["texture"]["patches"][-1]
    assert rec["faces"] == len(up) and rec["photos"] == sorted(c["label"] for c in dlg.candidates[:2])
    assert len(read_mesh(ch.product_path("model")).faces) == len(mesh.faces)  # nothing deleted


def test_photos_of_the_selected_area(win, monkeypatch):
    """*Foto dell'area selezionata*: the window's selection is a shapely geometry (one polygon or several merged);
    the photos that frame it are the ones shown."""
    import rasterio
    from shapely.geometry import MultiPolygon, box

    ch = win.chunk
    with rasterio.open(ch.orthomosaic_path) as src:
        b = src.bounds
    w8, h8 = (b.right - b.left) / 8, (b.top - b.bottom) / 8
    corner = box(b.left, b.bottom, b.left + w8, b.bottom + h8)
    monkeypatch.setattr(win, "_selected_polygon", lambda: corner)
    win._photos_in_selected_area()
    one = {c.key for c in win.photos.visible_cameras()}
    assert 0 < len(one) < len(ch.cameras)
    other = box(b.right - w8, b.top - h8, b.right, b.top)
    monkeypatch.setattr(win, "_selected_polygon", lambda: other)
    win._photos_in_selected_area()
    two = {c.key for c in win.photos.visible_cameras()}
    monkeypatch.setattr(win, "_selected_polygon", lambda: MultiPolygon([corner, other]))
    win._photos_in_selected_area()
    both = {c.key for c in win.photos.visible_cameras()}
    # each part sampled on its own grid: the photos of the two together are those of each part, every time
    assert both == one | two


def test_patch_tool_on_an_elevation(win, qapp, monkeypatch):
    """On an elevation the patch tool stays on it: the area drawn in its (u, v), the photos of that area, the patch kept
    on the elevation's entry (never on the plan), its cells redrawn in its file only, the layer showing it; undo takes
    it back on the elevation, Delete on its feature too, without touching the plan's orthomosaic."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from shapely import contains_xy
    from shapely.geometry import Polygon
    from elevation_helpers import ORIGIN, plain, prepare, surface_cell
    from shapely.geometry import box

    from pyarchinit_photogrammetry.engine import elevation as E
    from pyarchinit_photogrammetry.engine import patches as P
    from pyarchinit_photogrammetry.gui import main_window as mw

    w = win
    v = w.ortho_view
    ch = w.chunk
    plain(monkeypatch)
    prepare(ch)
    entry = E.build_elevation(ch, E.plane_from_line(ch, ORIGIN[:2] + [1.05, 0.9], ORIGIN[:2] + [2.95, 0.9],
                                                    side=ORIGIN[:2] + [2.0, 1.5]),
                              resolution=0.01, depth=(-0.08, 0.08), max_angle=89.0, name="Parete sud")
    eid = entry["id"]
    entry = P.entry_of(ch, eid)
    path = E.elevation_paths(ch, entry)[0]
    plan_before, _, _ = _read(ch.orthomosaic_path)
    before, tr, _b = _read(path)
    w.show_elevation(entry)
    w.history.rebase()  # the elevation built here is not an edit to undo
    monkeypatch.setattr(mw, "PatchDialog", _Choose)
    monkeypatch.setattr(w, "_warn", lambda *a, **k: pytest.fail(f"warned: {a}"))
    _Choose.seen = []
    monkeypatch.setattr(_Choose, "texture", False)
    monkeypatch.setattr(_Choose, "surface", "dem")
    # a photo the elevation hardly uses there now, so that the patch changes the cells
    monkeypatch.setattr(_Choose, "pick", staticmethod(lambda cands: [min(cands[:4], key=lambda c: c["used"])["label"]]))
    w.start_patch()  # the elevation stays: its (u, v) are where the patch goes
    assert w.drawings_frame == eid and v.mode == "patch" and w.draw_actions["patch"].isChecked()
    v.fit()
    qapp.processEvents()
    u, vv = surface_cell(ch, entry)

    def vp(x, y):
        return v.mapFromScene(v.scene_pt(x, y))

    QTest.mousePress(v.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, vp(u - 0.15, vv - 0.1))
    QTest.mouseMove(v.viewport(), vp(u, vv))
    QTest.mouseMove(v.viewport(), vp(u + 0.15, vv + 0.1))
    QTest.mouseRelease(v.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, vp(u + 0.15, vv + 0.1))
    w.runner.wait()  # the photos of the area and their previews
    qapp.processEvents()
    w.runner.wait()  # the patch and the update of the elevation
    qapp.processEvents()
    dlg = _Choose.seen[-1]
    assert dlg.candidates and dlg.texture_offered is None  # no texture on an elevation
    assert all(c["preview"] is not None and c["preview"].shape[2] == 4 for c in dlg.candidates)
    assert all("ground" not in (c.get("previews") or {}) for c in dlg.candidates)
    assert [p["id"] for p in P.patches(ch, frame=eid)] == ["p1"] and P.patches(ch) == []
    patch = P.patches(ch, frame=eid)[0]
    assert patch["surface"] == "dem" and patch["photos"] == _Choose.pick(dlg.candidates)
    assert P.changed_patches(ch, frame=eid) == []  # applied
    assert w.drawings_frame == eid and v.path == path  # the view is still the elevation
    feats = v.features(mw.PATCH_LAYER)
    assert len(feats) == 1 and feats[0]["patch"] == "p1" and feats[0]["frame"] == eid
    after, _, _ = _read(path)
    geom = Polygon(patch["polygon"])
    rows, cols = np.mgrid[0:after.shape[1], 0:after.shape[2]]
    x, y = tr.c + (cols + 0.5) * tr.a, tr.f + (rows + 0.5) * tr.e
    outside = ~contains_xy(geom.buffer(0.015), x, y)
    assert np.array_equal(after[:, outside], before[:, outside]) and not np.array_equal(after, before)
    assert np.array_equal(_read(ch.orthomosaic_path)[0], plan_before)  # the plan's orthomosaic untouched
    # undo: the record goes, the cells are drawn again without it, the view stays on the elevation
    w.undo()
    w.runner.wait()
    qapp.processEvents()
    assert P.patches(ch, frame=eid) == [] and P.changed_patches(ch, frame=eid) == []
    assert w.drawings_frame == eid and not v.features(mw.PATCH_LAYER)
    assert np.array_equal(_read(path)[0], before)
    w.redo()
    w.runner.wait()
    qapp.processEvents()
    assert [p["id"] for p in P.patches(ch, frame=eid)] == ["p1"] and np.array_equal(_read(path)[0], after)
    assert len(v.features(mw.PATCH_LAYER)) == 1
    # Delete on its feature: the elevation is updated, not the plan's orthomosaic
    w.set_draw_mode("select")
    assert w.drawings_frame == eid
    v.select_items([v.layers[mw.PATCH_LAYER]["features"][0][0]])
    assert w.delete_selected(confirm=False) == 1
    w.runner.wait()
    qapp.processEvents()
    assert P.patches(ch, frame=eid) == [] and P.patches(ch) == [] and P.changed_patches(ch, frame=eid) == []
    assert np.array_equal(_read(path)[0], before) and np.array_equal(_read(ch.orthomosaic_path)[0], plan_before)
    assert w.drawings_frame == eid and not v.features(mw.PATCH_LAYER)
    # a polygon selected on the elevation (through the window's selection hook): its photos are looked for there
    monkeypatch.setattr(w, "_selected_polygon", lambda: box(u - 0.15, vv - 0.1, u + 0.15, vv + 0.1))
    seen = len(_Choose.seen)
    w.patch_with_selection()
    w.runner.wait()  # the photos of the area
    qapp.processEvents()
    w.runner.wait()  # the patch
    qapp.processEvents()
    assert len(_Choose.seen) == seen + 1 and _Choose.seen[-1].candidates
    assert [p["id"] for p in P.patches(ch, frame=eid)] == ["p1"] and P.patches(ch) == [] and w.drawings_frame == eid


def test_undo_of_plan_and_elevation_patches_is_one_task(win, monkeypatch):
    """An undo entry that changes the patches of the orthomosaic and of an elevation redraws both in ONE task: the
    runner takes one at a time and would refuse a second."""
    from pyarchinit_photogrammetry.engine import elevation as E
    from pyarchinit_photogrammetry.engine import patches as P

    w, ch = win, win.chunk
    ch.meta.setdefault("elevations", []).append({"id": "e1", "name": "Parete"})
    monkeypatch.setattr(E, "elevation_paths", lambda chunk, entry: (ch.orthomosaic_path, ch.orthomosaic_path))
    monkeypatch.setattr(P, "changed_patches", lambda chunk, frame=None: [{"id": "p1"}])
    done = []
    monkeypatch.setattr(ch, "update_orthomosaic", lambda **k: done.append("plan"))
    monkeypatch.setattr(ch, "update_elevation", lambda eid, **k: done.append(eid))
    tasks = []

    def run_task(name, job, on_done, **k):
        tasks.append(name)
        from pyarchinit_photogrammetry.core.progress import Progress

        job(Progress())

    monkeypatch.setattr(w, "run_task", run_task)
    patch = {"id": "p1", "polygon": [[0, 0], [1, 0], [1, 1]], "photos": ["a"], "mode": "assign", "surface": "dem"}
    w._undo_patches({"patches": [], "frame_patches": {"e1": [patch]}})
    assert len(tasks) == 1 and done == ["plan", "e1"]
    assert ch.meta["elevations"][-1]["patches"] == [patch]
    w._undo_patches({"frame_patches": {}})  # no patches: none written into an entry that has none
    ch.meta["elevations"].append({"id": "e2", "name": "Altra"})
    w._undo_patches({"frame_patches": {}})
    assert "patches" not in ch.meta["elevations"][-1]
