"""The frame of the 3D view without the cameras, the markers, the scale bars and the region (``canvas.grab_clean``)."""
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
    c.width, c.height, c.close, c.deleteLater = lambda: 400, lambda: 300, c.plotter.close, lambda: None
    c.trackball = SimpleNamespace(hidden=False, pivot=None)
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


def test_nothing_but_the_survey_is_in_the_picture(canvas):
    sd = _scene()
    canvas.set_scene(replace(sd, cameras=[], markers=[], scalebars=[], region=None))
    bare, cam = canvas.grab_array(), _cam(canvas)
    canvas.set_scene(sd, reset=False)
    assert np.allclose(_cam(canvas), cam)
    shown = canvas.grab_array()
    assert not _same(shown, bare)
    assert _same(canvas.grab_clean(), bare)
    assert _same(canvas.grab_array(), shown) and np.allclose(_cam(canvas), cam) and canvas.sd is sd
    assert canvas.show_cameras and canvas.show_markers and canvas.show_region


def test_what_was_off_stays_off(canvas):
    canvas.show_markers = False
    canvas.set_scene(_scene())
    shown = canvas.grab_array()
    canvas.grab_clean()
    assert _same(canvas.grab_array(), shown)
    assert (canvas.show_cameras, canvas.show_markers, canvas.show_region) == (True, False, True)


def test_the_view_comes_back_after_an_error(canvas, monkeypatch):
    canvas.set_scene(_scene())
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
    cameras = canvas.grab_array()
    canvas.set_scene(sd, reset=False)
    assert not _same(canvas.grab_array(), cameras)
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

    cam, mark, off = Actor(1), Actor(1), Actor(0)
    view = SimpleNamespace(_camera_actors=[cam], _mark_actors=[mark, off], plotter=SimpleNamespace(render=lambda: None))
    for cameras in (False, True):
        try:
            with VtkCanvas._without_aids(view, cameras=cameras):
                assert (bool(cam.shown), bool(mark.shown), bool(off.shown)) == (cameras, False, False)
                if fails:
                    raise RuntimeError("no frame")
        except RuntimeError:
            assert fails
        assert (cam.shown, mark.shown, off.shown) == (1, 1, 0)
