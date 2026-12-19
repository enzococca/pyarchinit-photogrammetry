"""The frame of the 3D view with the survey alone (``canvas.grab_clean``): no cameras, markers, scale bars, region, nor
the lines and the overlays the program draws over the scene."""
from __future__ import annotations

import os
from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

from pyarchinit_photogrammetry.gui.scene import SceneData  # noqa: E402


def _scene(content: bool = True) -> SceneData:
    g = np.linspace(-1, 1, 60)
    xyz = np.array([(x, y, 0.0) for x in g for y in g], np.float32)
    box = np.array([(x, y, z) for z in (-.2, .5) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], float)
    cam = np.array([(0, 0, 1.0), (-.3, -.3, .6), (.3, -.3, .6), (.3, .3, .6), (-.3, .3, .6)])
    return SceneData(np.zeros(3), points=xyz if content else None,
                     colors=np.full((len(xyz), 3), 120, np.uint8) if content else None, cameras=[cam],
                     camera_labels=["a.jpg"], markers=[("Punto 1", np.array([.5, .5, 0.0]), False)],
                     scalebars=[("1.000 m", np.array([-.5, 0, 0.0]), np.array([.5, 0, 0.0]), False)], region=box,
                     kind="point_cloud" if content else "cameras")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _vtk_canvas():
    """The methods of the VTK canvas on a plotter that draws off screen: a ``QtInteractor`` gives no frame without a
    window on the screen."""
    from types import SimpleNamespace

    import pyvista as pv

    from pyarchinit_photogrammetry.gui import model_view as mvm

    methods = {name: f for c in (mvm._TrackballCanvas, mvm.VtkCanvas) for name, f in vars(c).items()
               if callable(f) and not name.startswith("__")}
    c = type("Canvas", (), methods)()
    c.plotter = pv.Plotter(off_screen=True, window_size=(400, 300))
    c.plotter.set_background("#343840", top="#1f2228")  # as the canvas: the hint is white
    c.width, c.height, c.close, c.deleteLater = lambda: 400, lambda: 300, c.plotter.close, lambda: None
    c.trackball = SimpleNamespace(hidden=False, pivot=None)
    c.sd = SceneData(np.zeros(3))
    c.show_cameras = c.show_markers = c.show_region = True
    c.point_size, c.hint, c.ortho, c.look_on, c._fov_before = 2.0, "", False, False, None
    return c


@pytest.fixture(params=["software", "vtk"])
def canvas(request, qapp):
    from PySide6.QtCore import QEvent

    from pyarchinit_photogrammetry.gui import model_view as mvm

    if request.param == "vtk":
        if os.environ.get("PPG_TEST_VTK") != "1":
            pytest.skip("VTK canvas: opt-in with PPG_TEST_VTK=1 (drawing without an OpenGL context may crash)")
        c = _vtk_canvas()
        yield c
        c.close()
        return
    c = mvm.SoftwareCanvas()
    c.resize(400, 300)
    c.show()
    c.set_trackball_mode("never")
    qapp.processEvents()
    yield c
    c.close()
    c.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _cam(c):
    cam = c.get_cam()
    return np.r_[cam.eye, cam.target, cam.R.ravel(), cam.distance, cam.fov]


def _same(a, b) -> bool:
    return a.shape == b.shape and (np.abs(a.astype(int) - b.astype(int)).max(axis=2) > 8).mean() < 1e-3


def _bare(canvas) -> np.ndarray:
    """The frame of a scene with nothing over it: in the software canvas its image, which never has the line below."""
    if hasattr(canvas, "plotter"):
        return canvas.grab_array()
    from PySide6.QtGui import QImage

    canvas.grab_array()  # drawn now
    img = canvas._image.convertToFormat(QImage.Format.Format_RGB888)
    h, w, line = img.height(), img.width(), img.bytesPerLine()
    return np.frombuffer(img.constBits(), np.uint8).reshape(h, line)[:, :3 * w].reshape(h, w, 3).copy()


def _overlaid(sd) -> SceneData:
    """``sd`` with all the program may draw over it: axes previewed, a measure, a drawing in progress, the line of the
    exaggeration (the heights as they are, so that the frames compare)."""
    line = np.array([(-.8, -.8, 0.0), (.8, -.6, 0.0), (.2, .7, 0.0)])
    return replace(sd, axes=(np.zeros(3), np.eye(3), .8), measure=("line", line), drawing=line[::-1] * .7,
                   exaggeration=2.0)


def test_nothing_but_the_survey_is_in_the_picture(canvas):
    sd = _scene()
    canvas.set_scene(replace(sd, cameras=[], markers=[], scalebars=[], region=None))
    bare, cam = _bare(canvas), _cam(canvas)
    canvas.set_scene(sd, reset=False)
    assert np.allclose(_cam(canvas), cam)
    shown = canvas.grab_array()
    assert not _same(shown, bare)
    assert _same(canvas.grab_clean(), bare)
    assert _same(canvas.grab_array(), shown) and np.allclose(_cam(canvas), cam) and canvas.sd is sd
    assert canvas.show_cameras and canvas.show_markers and canvas.show_region


def test_no_line_nor_overlay_of_the_program_is_in_the_picture(canvas):
    sd = replace(_scene(), cameras=[], markers=[], scalebars=[], region=None)
    canvas.set_scene(sd)
    bare = _bare(canvas)
    for one in ({"axes"}, {"measure"}, {"drawing"}, {"exaggeration"}, {"hint"}, set()):  # each alone, then all
        over = _overlaid(sd)
        names = one or {"axes", "measure", "drawing", "exaggeration", "hint"}
        over = replace(sd, **{n: getattr(over, n) for n in names - {"hint"}})
        canvas.set_scene(over, reset=False)
        canvas.set_hint("Clic per i vertici, Invio per finire" if "hint" in names else "")
        shown = canvas.grab_array()
        assert not _same(shown, bare), names
        assert _same(canvas.grab_clean(), bare), names
        assert _same(canvas.grab_array(), shown) and canvas.sd is over, names
        assert canvas.hint.startswith("Clic") is ("hint" in names)


def test_the_drawings_of_the_user_stay(canvas):
    sd = replace(_scene(), cameras=[], markers=[], scalebars=[], region=None)
    canvas.set_scene(sd)
    bare = _bare(canvas)
    line = np.array([(-.8, -.8, 0.0), (.8, .6, 0.0)])
    drawn = replace(sd, free=[(1, "line", line, "#ff0000", False)])
    canvas.set_scene(drawn, reset=False)
    clean = canvas.grab_clean()
    assert not _same(clean, bare)
    canvas.set_scene(replace(drawn, measure=("line", line[:, [1, 0, 2]]), drawing=line * [1, -1, 1]), reset=False)
    assert _same(canvas.grab_clean(), clean)


def test_a_bar_that_explains_the_colours_stays(canvas):
    """In VTK, where one can be in the frame (the legends of the view are beside it, in no frame)."""
    if not hasattr(canvas, "plotter"):
        pytest.skip("no bar is drawn in the software canvas")
    canvas.set_scene(replace(_scene(), cameras=[], markers=[], scalebars=[], region=None))
    bare = canvas.grab_array()
    canvas.plotter.add_scalar_bar("Scarti (m)", mapper=canvas._cloud_actor.mapper)
    assert not _same(canvas.grab_clean(), bare)


def test_the_exaggeration_is_told(canvas):
    assert canvas.vertical_exaggeration() is None
    canvas.set_scene(_scene())
    assert canvas.vertical_exaggeration() is None
    canvas.set_scene(replace(_scene(), exaggeration=2.5))
    canvas.grab_clean()
    assert canvas.vertical_exaggeration() == 2.5


def test_what_was_off_stays_off(canvas):
    canvas.show_markers = False
    canvas.set_scene(_scene())
    shown = canvas.grab_array()
    canvas.grab_clean()
    assert _same(canvas.grab_array(), shown)
    assert (canvas.show_cameras, canvas.show_markers, canvas.show_region) == (True, False, True)


def test_the_view_comes_back_after_an_error(canvas, monkeypatch):
    canvas.set_scene(_overlaid(_scene()))
    canvas.set_hint("Clic per i vertici")
    shown, cam = canvas.grab_array(), _cam(canvas)

    def fail():
        raise RuntimeError("no frame")

    with monkeypatch.context() as m:
        m.setattr(canvas, "grab_array", fail)
        with pytest.raises(RuntimeError):
            canvas.grab_clean()
    assert _same(canvas.grab_array(), shown) and np.allclose(_cam(canvas), cam)


def test_a_view_of_the_cameras_alone_keeps_them(canvas):
    sd = _scene(content=False)
    canvas.set_scene(replace(sd, markers=[], scalebars=[], region=None))
    shown, cameras = canvas.grab_array(), canvas.grab_clean()
    assert not _same(cameras, _bare(canvas)) if not hasattr(canvas, "plotter") else _same(cameras, shown)
    canvas.set_scene(sd, reset=False)
    assert not _same(canvas.grab_array(), shown)
    assert _same(canvas.grab_clean(), cameras)


@pytest.mark.parametrize("fails", [False, True])
def test_vtk_actors_hidden_for_the_frame_only(fails):
    """The same in VTK without drawing: its actors, one of them hidden already."""
    from types import SimpleNamespace

    from pyarchinit_photogrammetry.gui.model_view import VtkCanvas

    class Actor:
        def __init__(self, shown):
            self.shown = shown

        def GetVisibility(self):
            return self.shown

        def SetVisibility(self, shown):
            self.shown = shown

    cam, mark, off, hint = Actor(1), Actor(1), Actor(0), Actor(1)
    view = SimpleNamespace(_camera_actors=[cam], _mark_actors=[mark, off], _over_actors=lambda: [hint],
                           trackball=SimpleNamespace(hidden=False), plotter=SimpleNamespace(render=lambda: None))
    for cameras in (False, True):
        try:
            with VtkCanvas._without_aids(view, cameras=cameras):
                assert (bool(cam.shown), bool(mark.shown), bool(off.shown)) == (cameras, False, False)
                assert not hint.shown and view.trackball.hidden
                if fails:
                    raise RuntimeError("no frame")
        except RuntimeError:
            assert fails
        assert (cam.shown, mark.shown, off.shown, hint.shown) == (1, 1, 0, 1) and not view.trackball.hidden
