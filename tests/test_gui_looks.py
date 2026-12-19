"""The view «Ricostruzioni (aspetto)» of the 3D view: the looks of the reconstructive hypotheses drawn with their
images over the survey of the chunk, the opacity slider fading the survey only, the notes of the looks in the log.
Software renderer, offscreen; the chunk, its model and its look are made in the test (invented data)."""
from __future__ import annotations

import numpy as np
import pytest

from test_scene_looks import _set_image, _solid
from test_site_reconstructions import _doc

RED = (220, 20, 20)  # the look
GREEN = (40, 210, 40)  # the survey (vertex colours of the model)


def _with_model(tmp_path, half: float = 5.0):
    """The project of the looks with one hypothesis (US 14, its look in red) and a model under it: a green plane a
    little below the bottom of the volume, wider than it."""
    from pyarchinit_photogrammetry.io.mesh_ply import write_mesh_ply

    doc, ch = _doc(tmp_path)
    ch.meta["proxies"] = ch.meta["proxies"][1:]  # the excavated unit (its colour is red too) left out
    _set_image(ch, ch.meta["proxies"][0], _solid(RED))
    n = 21
    x, y = np.meshgrid(np.linspace(1004.0 - half, 1004.0 + half, n), np.linspace(5001.0 - half, 5001.0 + half, n))
    xyz = np.column_stack([x.ravel(), y.ravel(), np.full(n * n, 99.7)])
    faces = []
    for r in range(n - 1):
        for c in range(n - 1):
            a = r * n + c
            faces += [[a, a + 1, a + n + 1], [a, a + n + 1, a + n]]
    path = write_mesh_ply(ch.data_dir / "model.ply", xyz, np.asarray(faces), np.tile(np.array(GREEN, np.uint8),
                                                                                       (n * n, 1)))
    ch._set_product("model", path)
    doc.save()
    return doc, ch


@pytest.fixture
def app(tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    return app


@pytest.fixture
def view(app, monkeypatch):
    monkeypatch.setenv("PPG_RENDERER", "software")
    from pyarchinit_photogrammetry.gui.model_view import ModelView

    mv = ModelView()
    mv.resize(640, 480)
    mv.show()
    app.processEvents()
    yield mv
    mv.close()


def _image(mv, app) -> np.ndarray:
    """What the canvas shows, RGB."""
    app.processEvents()
    img = mv.canvas.grab().toImage()
    from PySide6.QtGui import QImage

    img = img.convertToFormat(QImage.Format.Format_RGB888)
    w, h = img.width(), img.height()
    return np.frombuffer(img.constBits(), np.uint8, img.bytesPerLine() * h).reshape(h, -1)[:, :3 * w].reshape(h, w, 3).copy()


def _is(img, rgb, tol=60) -> np.ndarray:
    return (np.abs(img.astype(int) - np.asarray(rgb, int)) < tol).all(axis=2)


def _show_looks(mv, ch, app) -> np.ndarray:
    mv.set_chunk(ch, "proxies_looks")
    assert mv.kind == "proxies_looks"
    mv.canvas.top_view()
    mv.canvas.cam.distance *= 4  # the view frames the looks: farther, the survey around them shows
    mv.canvas.redraw()
    return _image(mv, app)


def test_view_listed_with_its_label(tmp_path, view):
    _doc_, ch = _with_model(tmp_path)
    view.set_chunk(ch)  # a chunk with a look: the list of the views has the looks, nothing raised
    labels = [view.combo.itemText(i) for i in range(view.combo.count())]
    assert "Ricostruzioni (aspetto)" in labels
    assert view.combo.itemData(labels.index("Ricostruzioni (aspetto)")) == "proxies_looks"


def test_looks_over_the_survey(tmp_path, view, app):
    _doc_, ch = _with_model(tmp_path)
    img = _show_looks(view, ch, app)
    red, green = _is(img, RED), _is(img, GREEN)
    assert red.sum() > 200, "the look is not drawn"
    assert green.sum() > 2000, "the survey is not drawn"
    assert view.others_row.isVisible() and not view.others_combo.isVisible()  # the slider of the survey only


def test_opacity_changes_only_the_survey(tmp_path, view, app):
    _doc_, ch = _with_model(tmp_path)
    before = _show_looks(view, ch, app)
    red, green = _is(before, RED), _is(before, GREEN)
    view.others_slider.setValue(20)
    view._others_opacity_apply()  # what the timer of the slider calls
    after = _image(view, app)
    # (the lines of the trackball drawn over the view change colour with it: a few pixels left out)
    look = np.abs(after[red].astype(int) - before[red].astype(int)).max(axis=1)
    assert np.percentile(look, 97) <= 2, "the look changed"
    survey = np.abs(after[green].astype(int) - before[green].astype(int)).max(axis=1)
    assert np.median(survey) > 60, "the survey did not"
    view.refresh()  # the opacity kept when the scene is built again (the slider, the setting of the project)
    again = _image(view, app)
    assert np.percentile(np.abs(again[green].astype(int) - after[green].astype(int)).max(axis=1), 97) <= 2


def test_large_survey_whole_in_an_orthographic_view(tmp_path, view, app):
    """A survey far larger than the looks the view frames (a tell under a tower): seen obliquely in an orthographic
    view, its near half is not cut away by the camera standing too close behind the looks."""
    _doc_, ch = _with_model(tmp_path, half=20.0)
    view.set_ortho(True, save=False)
    view.set_chunk(ch, "proxies_looks")
    view.canvas.reset_view()  # oblique, framing the looks
    cam = view.canvas.cam
    cam.distance *= 2  # a little farther, still nearer than the survey is wide (in an orthographic view the zoom
    # also moves the camera back)
    cam.pitch = 5.0  # low over the ground: the survey towards the camera lies along the lines of sight
    view.canvas.redraw()
    img = _image(view, app)
    assert _is(img, RED).sum() > 20
    h = img.shape[0]
    far, near = _is(img[:h // 2], GREEN).sum(), _is(img[h // 2:], GREEN).sum()  # near: on the side of the camera
    assert far > 1000 and near > 0.6 * far, "the survey near the camera is clipped"


def test_rebuilt_atlas_shown_when_the_view_is_reopened(tmp_path, view, app):
    _doc_, ch = _with_model(tmp_path)
    assert _is(_show_looks(view, ch, app), RED).sum() > 200
    yellow = (230, 220, 20)
    _set_image(ch, ch.meta["proxies"][0], _solid(yellow))  # blender-em wrote a new look: same atlas path
    img = _show_looks(view, ch, app)
    assert _is(img, yellow).sum() > 200 and _is(img, RED).sum() < 20


def test_survey_without_texture_is_the_coloured_model(tmp_path):
    from pyarchinit_photogrammetry.gui.scene import build_scene

    _doc_, ch = _with_model(tmp_path)
    sd = build_scene(ch, "proxies_looks")
    assert sd.context is not None and sd.context.texture is None
    assert (sd.context.mesh_colors == GREEN).all() and len(sd.context.mesh_faces) == 800
    small = build_scene(ch, "proxies_looks", max_faces=100)
    assert len(small.context.mesh_faces) <= 100
    assert np.allclose(sd.context.mesh_vertices[:, 2].min() + sd.offset[2], 99.7, atol=1e-3)  # the same offset
    assert build_scene(ch, "model").context is None  # only the view of the looks has the survey under it


def _textured_model(ch) -> None:
    """The model of the chunk made again with a texture (a green page over grey vertices)."""
    import cv2
    from engine_gaps_helpers import grid_mesh

    from pyarchinit_photogrammetry.io.mesh_ply import MeshData, write_mesh

    xyz, faces, uv = grid_mesh(999.0, 4996.0, 1009.0, 5006.0, 10, 10, z=lambda x, y: 0.0 * x + 99.7)
    v = np.empty(len(xyz), [("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("red", "u1"), ("green", "u1"), ("blue", "u1")])
    v["x"], v["y"], v["z"] = xyz.T
    v["red"], v["green"], v["blue"] = 128, 128, 128  # grey vertices: what shows green is the texture
    page = np.zeros((64, 64, 3), np.uint8)
    page[:] = GREEN[::-1]
    cv2.imwrite(str(ch.data_dir / "model_texture.jpg"), page)
    mesh = MeshData(v, faces, uv, [], None)
    mesh.set_texture_file("model_texture.jpg")
    ch._set_product("model", write_mesh(ch.data_dir / "model.ply", mesh))
    ch._set_product("model_textured", ch.data_dir / "model_texture.jpg")


def test_survey_textured_when_the_model_has_a_texture(tmp_path, view, app):
    from pyarchinit_photogrammetry.gui.scene import build_scene

    _doc_, ch = _with_model(tmp_path)
    _textured_model(ch)
    sd = build_scene(ch, "proxies_looks")
    assert sd.context.texture is not None and sd.context.mesh_uv is not None
    img = _show_looks(view, ch, app)
    assert _is(img, RED).sum() > 200 and _is(img, GREEN).sum() > 2000


def _drawn(sd):
    """What ``VtkCanvas.set_scene`` gives to the plotter for the scene itself: ``[(mesh, keywords)]``."""
    pytest.importorskip("pyvista")
    from types import SimpleNamespace

    from pyarchinit_photogrammetry.gui.model_view import VtkCanvas

    made = []
    plotter = SimpleNamespace(clear=lambda: None, enable_lightkit=lambda: None, render=lambda: None,
                              add_mesh=lambda mesh, **kw: made.append((mesh, kw)))
    view = SimpleNamespace(plotter=plotter, show_cameras=False, show_markers=False, show_region=False, point_size=2,
                           hint="", ortho=False, look_on=False, _add_axes=lambda sd: None, _add_free=lambda sd: None,
                           _add_context=lambda ctx, opacity: None, _add_other=lambda ly, opacity: None)
    VtkCanvas.set_scene(view, sd, reset=False)
    return made


def test_vtk_looks_lit_the_textured_model_not(tmp_path):
    """In VTK the looks are lit volumes, faceted (normals of the faces); the textured model keeps its own light."""
    from pyarchinit_photogrammetry.gui.scene import build_scene

    _doc_, ch = _with_model(tmp_path)
    (mesh, kw), = _drawn(build_scene(ch, "proxies_looks"))
    assert kw["lighting"] is True and not kw.get("smooth_shading")
    assert "Normals" in mesh.point_data and mesh.active_texture_coordinates is not None
    assert mesh.n_points == len(build_scene(ch, "proxies_looks").mesh_vertices)  # no point split nor merged
    _textured_model(ch)
    (_mesh, kw), = _drawn(build_scene(ch, "model_textured"))
    assert kw["lighting"] is False


def test_vtk_canvas_looks_over_the_survey(tmp_path, app, monkeypatch):
    """The real VTK canvas: the actor of the looks lit, the survey an actor faded by the opacity setter, the
    textured model unlit."""
    import os

    from pyarchinit_photogrammetry.gui import model_view as mvm
    from pyarchinit_photogrammetry.gui.scene import build_scene

    monkeypatch.setenv("PPG_RENDERER", "vtk")
    if os.environ.get("PPG_TEST_VTK") != "1":
        pytest.skip("VTK canvas: opt-in with PPG_TEST_VTK=1 (a QtInteractor without an OpenGL context may "
                    "crash on some platforms)")
    if not mvm._vtk_usable():
        pytest.skip("VTK is not usable here (no OpenGL context or no pyvistaqt)")
    _doc_, ch = _with_model(tmp_path)
    c = mvm.VtkCanvas()
    c.resize(400, 300)
    c.show()
    app.processEvents()
    try:
        c.set_scene(build_scene(ch, "proxies_looks"))
        survey = c._other_actors[-1]
        textured = [a for a in c.plotter.renderer.actors.values()
                    if hasattr(a, "GetTexture") and a.GetTexture() is not None]
        assert len(textured) == 1 and textured[0] is not survey  # the looks (the survey is in vertex colours)
        assert textured[0].GetProperty().GetLighting()
        c.set_others_opacity(0.3)
        assert survey.GetProperty().GetOpacity() == pytest.approx(0.3)
        assert textured[0].GetProperty().GetOpacity() == pytest.approx(1.0)
        _textured_model(ch)
        c.set_scene(build_scene(ch, "model_textured"))
        textured = [a for a in c.plotter.renderer.actors.values()
                    if hasattr(a, "GetTexture") and a.GetTexture() is not None]
        assert len(textured) == 1 and not textured[0].GetProperty().GetLighting()
    finally:
        c.close()


def test_atlas_not_written_falls_back_to_plain_colours(tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.gui import scene_looks
    from pyarchinit_photogrammetry.gui.scene import VIRTUAL_RGB, build_scene

    _doc_, ch = _with_model(tmp_path)
    real = scene_looks.looks_scene

    def no_atlas(chunk, off, *a, **k):
        v, f, uv, _atlas, notes = real(chunk, off, *a, **k)
        return v, f, uv, None, notes + ["Impossibile scrivere la texture degli aspetti (finto)"]

    monkeypatch.setattr(scene_looks, "looks_scene", no_atlas)
    sd = build_scene(ch, "proxies_looks")
    assert sd.texture is None and sd.mesh_uv is None and sd.mesh_opacity is None
    assert sd.mesh_colors is not None and len(sd.mesh_colors) == len(sd.mesh_vertices)
    assert (sd.mesh_colors == VIRTUAL_RGB).all()  # the hypothesis in its plain colour, opaque
    assert sd.notes[-1].startswith("Impossibile scrivere")


def test_notes_reach_the_log_once(tmp_path, app, monkeypatch):
    from pyarchinit_photogrammetry.gui import main_window as mwmod
    from pyarchinit_photogrammetry.gui.main_window import MainWindow
    from pyarchinit_photogrammetry.io import site_reconstructions

    doc, ch = _with_model(tmp_path)
    site_reconstructions.look_of(ch, ch.meta["proxies"][0])["model"].write_bytes(b"glTF not really")
    monkeypatch.setattr(mwmod, "message", lambda *a, **k: None)
    w = MainWindow(doc, autoconnect=False, check_updates=False)
    try:
        note = "Aspetto di USVs14 non mostrato (GLB illeggibile): il suo volume in blu"
        w.model_view.set_chunk(ch, "proxies_looks")
        w.model_view.refresh()  # drawn again (a colour, the slider): not logged again
        app.processEvents()
        assert w.log_pane.text(visible_only=False).count(note) == 1
        w.model_view.set_chunk(ch, "model")
        w.model_view.set_chunk(ch, "proxies_looks")  # shown again: logged again
        app.processEvents()
        assert w.log_pane.text(visible_only=False).count(note) == 2
    finally:
        w.close()


def test_pane_menu_opens_the_looks_only_when_there_are_some(tmp_path, app):
    """«Vedi in 3D» of the proxies pane: a plain click still shows the volumes, its menu has «Volumi» and «Con
    l'aspetto», the latter disabled while the chunk has no look."""
    from pyarchinit_photogrammetry.gui.panels import ProxiesPane

    pane = ProxiesPane()
    shown, looks = [], []
    pane.show_requested.connect(lambda: shown.append(1))
    pane.looks_requested.connect(lambda: looks.append(1))
    acts = {a.text(): a for a in pane.b_show.menu().actions()}
    assert set(acts) == {"Volumi", "Con l'aspetto"}
    has = [False]
    pane.looks_check = lambda: has[0]
    pane.set_proxies([])
    assert not acts["Con l'aspetto"].isEnabled()
    has[0] = True
    pane.b_show.menu().aboutToShow.emit()  # checked again when the menu opens
    assert acts["Con l'aspetto"].isEnabled()
    pane.b_show.click()
    acts["Volumi"].trigger()
    acts["Con l'aspetto"].trigger()
    assert shown == [1, 1] and looks == [1]


def test_pane_looks_open_the_view_in_the_window(tmp_path, app, monkeypatch):
    from pyarchinit_photogrammetry.gui import main_window as mwmod
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    doc, ch = _with_model(tmp_path)
    monkeypatch.setattr(mwmod, "message", lambda *a, **k: None)
    w = MainWindow(doc, autoconnect=False, check_updates=False)
    try:
        pane = w.proxies_pane
        act = next(a for a in pane.b_show.menu().actions() if a.text() == "Con l'aspetto")
        assert act.isEnabled()
        act.trigger()
        app.processEvents()
        assert w.model_view.kind == "proxies_looks"
        for e in ch.meta["proxies"]:
            e.pop("look", None)  # the looks gone (blender-em run again): the action off at the next refresh
        pane.set_proxies(ch.meta["proxies"])
        assert not act.isEnabled()
    finally:
        w.close()


@pytest.mark.parametrize("kind", ["model_textured", "proxies_looks"])
@pytest.mark.parametrize("exaggeration", [1.0, 1.5])
def test_the_textures_are_read_from_the_folder_of_a_project_saved_elsewhere(tmp_path, app, monkeypatch, kind, exaggeration):
    """The scene reads its images again at each change: after *save as* from the new folder, the old one may be gone."""
    import shutil

    from pyarchinit_photogrammetry.gui import main_window as mw

    monkeypatch.setenv("PPG_RENDERER", "software")
    doc, ch = _with_model(tmp_path)
    _textured_model(ch)
    old, target = doc.files_path, tmp_path / "altrove" / "copia.ppg"
    target.parent.mkdir()
    monkeypatch.setattr(mw.QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), ""))
    w = mw.MainWindow(doc, autoconnect=False)
    try:
        view = w.model_view
        view.set_chunk(ch, kind)
        view.set_exaggeration(exaggeration)
        assert view.kind == kind and w.save_document(ask=True)
        shutil.rmtree(old)
        new = doc.files_path.resolve()
        for sd in (view.sd, view.base_sd, view.canvas.sd):
            found = [s.texture for s in (sd, sd.context) if s is not None and s.texture is not None]
            assert found and all(p.resolve().is_relative_to(new) and p.exists() for p in found)
        view.set_exaggeration(2.0)
        w.resize(900, 600)
        w.show()
        w.show_view(view)
        view.canvas.top_view()
        assert _is(_image(view, app), GREEN).sum() > 500
    finally:
        w.setWindowModified(False)
        w.close()
        w.deleteLater()
        app.processEvents()
