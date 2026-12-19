"""The 3D view drawn at print resolution for a plate at a true scale (gui.model_prints).

Every test runs on the software canvas; on the VTK one too with ``PPG_TEST_VTK=1`` and a platform with OpenGL (on a Mac
``QT_QPA_PLATFORM=cocoa``: the window is never put on the screen)."""
from __future__ import annotations

import math
import os
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyarchinit_photogrammetry.core.progress import Cancelled, Progress  # noqa: E402
from pyarchinit_photogrammetry.gui.scene import OrbitCamera, SceneData  # noqa: E402
from pyarchinit_photogrammetry.io import print_sheet as ps  # noqa: E402

UTM = "EPSG:32633"
OFF = np.array([400000.0, 4500000.0, 100.0])  # where the scene is in the world
RED, GREEN, BLUE = (220, 20, 20), (20, 170, 20), (20, 20, 220)
TARGETS = {RED: (0.5, 0.5, 0.0), GREEN: (2.5, 0.5, 0.6), BLUE: (2.5, 1.5, -0.4)}  # centre of each, scene coordinates
SIDE = 0.12


@pytest.fixture(scope="module")
def qapp(tmp_path_factory):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("settings")))
    return app


@pytest.fixture(params=["software", "vtk"])
def view(request, qapp, monkeypatch):
    from PySide6.QtCore import QEvent, Qt

    from pyarchinit_photogrammetry.gui.model_view import ModelView

    if request.param == "vtk" and (os.environ.get("PPG_TEST_VTK") != "1" or qapp.platformName() == "offscreen"):
        pytest.skip("VTK canvas: opt-in with PPG_TEST_VTK=1 and a platform with OpenGL (QT_QPA_PLATFORM=cocoa)")
    monkeypatch.setenv("PPG_RENDERER", request.param)
    v = ModelView()
    assert v.backend == request.param
    v.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    v.resize(760, 560)
    v.show()
    v.set_trackball_mode("never", save=False)
    v.set_ortho(True, save=False)
    qapp.processEvents()
    yield v
    v.close()
    v.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _chunk(crs=UTM):
    from pyarchinit_photogrammetry.core.document import Document

    ch = Document().add_chunk("trench")
    ch.crs = crs
    return ch


def _box(c, half, rgb):
    """A box around ``c`` (``half`` sides): vertices per face, so that each face has its own normal."""
    v, f = [], []
    half = np.broadcast_to(np.asarray(half, float), 3)
    for axis in range(3):
        for side in (-1, 1):
            u, w = [a for a in range(3) if a != axis]
            quad = np.zeros((4, 3))
            quad[:, axis] = side
            quad[:, u], quad[:, w] = (-1, 1, 1, -1), (-1, -1, 1, 1)
            f += [[len(v), len(v) + 1, len(v) + 2], [len(v), len(v) + 2, len(v) + 3]]
            v += list(quad * half + np.asarray(c, float))
    return np.array(v), np.array(f), np.tile(np.array(rgb, np.uint8), (len(v), 1))


def _targets() -> SceneData:
    """A grey slab 3 x 2 m with a coloured box on each target: the same from above and from the sides."""
    parts = [_box((1.5, 1.0, -1.0), (1.5, 1.0, 0.05), (150, 150, 150))]
    parts += [_box(c, SIDE / 2, rgb) for rgb, c in TARGETS.items()]
    n, v, f, c = 0, [], [], []
    for pv, pf, pc in parts:
        v.append(pv)
        f.append(pf + n)
        c.append(pc)
        n += len(pv)
    return SceneData(OFF.copy(), mesh_vertices=np.vstack(v).astype(np.float32), mesh_faces=np.vstack(f),
                     mesh_colors=np.vstack(c), kind="model")


def _put(view, sd, crs=UTM, **meta):
    view.chunk = _chunk(crs)
    view.chunk.meta.update(meta)
    view.kind = sd.kind
    view.base_sd = view.sd = sd
    view.canvas.set_scene(sd)


def _camera(view, forward, up=(0, 0, 1), target=(1.5, 1.0, 0.0), half=1.6, ortho=True):
    """The camera of the view: ``half`` the height it shows."""
    cam = view.canvas.get_cam()
    cam.ortho = ortho
    cam.R = OrbitCamera.looking(np.asarray(forward, float), np.asarray(up, float))
    cam.target = np.asarray(target, float)
    cam.distance = half / math.tan(math.radians(cam.fov) / 2)
    view.canvas.ortho = ortho
    view.canvas._put_cam(cam)


def _above(view, turn=0.0, **kw):
    t = math.radians(turn)
    _camera(view, (0, 0, -1), (math.sin(t), math.cos(t), 0), **kw)


def _sheet(view, scale=20, paper="A4", **kw):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    return ps.Sheet(paper=paper, scale=scale, **{**mp.shown_model(view).sheet_fields(), **kw})


def _image(view, sheet, dpi=150, **kw):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    if sheet.kind in ("elevation", "ortho3d") and sheet.scale is not None:
        kw.setdefault("shown", mp.shown_model(view))
    w, h = ps.pixels(sheet, dpi)
    out, rows = np.zeros((h, w, 3), np.uint8), np.zeros(h, int)
    for top, a in mp.model_source(view, sheet, dpi, **kw):
        assert a.dtype == np.uint8 and a.shape[1:] == (w, 3)
        out[top:top + len(a)] = a
        rows[top:top + len(a)] += 1
    assert (rows == 1).all()
    return out


def _colour(img, rgb):
    """The pixels of a target, whatever its light."""
    a = img.astype(int)
    i = int(np.argmax(rgb))
    others = [j for j in range(3) if j != i]
    return (a[..., i] > 60) & (a[..., i] > 2.0 * a[..., others].max(-1))


def _found(sheet, img, rgb):
    """The middle of a target on the plane of the sheet, metres."""
    win, (h, w) = ps.window(sheet), img.shape[:2]
    r, c = np.nonzero(_colour(img, rgb))
    assert len(r), "nothing there"
    x, y = (c.min() + c.max() + 1) / 2, (r.min() + r.max() + 1) / 2
    return np.array([win.x0 + x / w * (win.x1 - win.x0), win.y1 - y / h * (win.y1 - win.y0)])


def _mm(metres, sheet):
    return np.asarray(metres) * 1000.0 / sheet.scale


def _software(view):
    return view.backend == "software"


# ------------------------------------------------------------------------------------------------ places and lengths
@pytest.mark.parametrize("turn", [0.0, 30.0, -120.0])
def test_from_above_it_is_the_plan(view, qapp, tmp_path, turn):
    import rasterio
    from rasterio.transform import from_origin

    from pyarchinit_photogrammetry.gui import model_prints as mp
    from pyarchinit_photogrammetry.gui import view_prints as vp
    from pyarchinit_photogrammetry.gui.image_views import RasterView

    _put(view, _targets())
    _above(view, turn)
    shown = mp.shown_model(view)
    assert (shown.kind, shown.refused, shown.crs_known, shown.resolution) == ("plan", "", True, None)
    assert mp.kind_of(view) == "plan" and "32633" in shown.crs
    # the view turned to the right of the north: the north is as much to the left of the top of the page
    assert shown.north == pytest.approx(-turn, abs=1e-6) == mp.north_of(view)
    assert shown.window.grid(*shown.centre) == pytest.approx((OFF[0] + 1.5, OFF[1] + 1.0), abs=1e-6)
    sheet = _sheet(view)
    img = _image(view, sheet)
    for rgb, c in TARGETS.items():
        found = ps.window(sheet).grid(*_found(sheet, img, rgb))
        assert np.hypot(*(np.array(found) - OFF[:2] - c[:2])) * 1000 / 20 < 0.3
    if turn:
        return
    assert sheet.transform is None
    data = np.full((2000, 3000, 3), 150, np.uint8)  # the same as an orthomosaic, 1 mm
    for rgb, c in TARGETS.items():
        x, y, n = round(c[0] * 1000), round((2 - c[1]) * 1000), round(SIDE * 500)
        data[y - n:y + n, x - n:x + n] = rgb
    path = tmp_path / "o.tif"
    with rasterio.open(path, "w", driver="GTiff", height=2000, width=3000, count=3, dtype="uint8", crs=UTM,
                       transform=from_origin(OFF[0], OFF[1] + 2, 0.001, 0.001)) as dst:
        dst.write(np.moveaxis(data, -1, 0))
    raster = RasterView()
    raster.load(path, "ortho")
    fields = {k: v for k, v in vp.shown(raster).sheet_fields().items() if k not in ("centre", "legend")}
    assert fields == {k: v for k, v in shown.sheet_fields().items() if k not in ("centre", "legend")}
    plan = np.vstack([a for _t, a in vp.plan_source(raster, sheet, 150)])
    for rgb in TARGETS:
        assert np.abs(_mm(_found(sheet, plan, rgb) - _found(sheet, img, rgb), sheet)).max() < 0.3
    raster.close()


def test_a_known_length_at_two_scales_whatever_the_widget(view, qapp):
    _put(view, _targets())
    _above(view)
    for size in ((760, 560), (900, 320)):
        view.resize(*size)
        qapp.processEvents()
        _above(view)
        for scale, dpi in ((20, 150), (50, 300)):
            sheet = _sheet(view, scale)
            img = _image(view, sheet, dpi)
            a, b = (_found(sheet, img, rgb) for rgb in (RED, GREEN))
            page = np.hypot(*(b - a)) * 1000 / scale
            assert page == pytest.approx(2000 / scale, abs=0.2)


def test_horizontal_has_heights_and_distances(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _targets())
    _camera(view, (0, 1, 0), half=1.2)  # from the south, looking north
    shown = mp.shown_model(view)
    assert (shown.kind, shown.north, shown.transform, shown.refused) == ("elevation", None, None, "")
    assert mp.kind_of(view) == "elevation" and mp.north_of(view) is None
    assert shown.centre == pytest.approx((0.0, 100.0), abs=1e-6)
    sheet = _sheet(view, 20)
    img = _image(view, sheet)
    for rgb, (x, _y, z) in TARGETS.items():
        assert np.abs(_mm(_found(sheet, img, rgb) - (x - 1.5, 100.0 + z), sheet)).max() < 0.2
    _camera(view, (-1, 0, 0), target=(1.5, 1.0, 0.3), half=1.2)  # from the east: the north at the right
    sheet = _sheet(view, 20)
    assert sheet.centre == pytest.approx((0.0, 100.3), abs=1e-6)
    img = _image(view, sheet)
    for rgb in (GREEN, BLUE):
        _x, y, z = TARGETS[rgb]
        assert np.abs(_mm(_found(sheet, img, rgb) - (y - 1.0, 100.0 + z), sheet)).max() < 0.2


def test_oblique_is_in_scale_on_the_plane_of_the_view(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _targets())
    _camera(view, (0.5, 0.7, -0.6), half=1.8)
    shown = mp.shown_model(view)
    assert (shown.kind, shown.north, shown.transform, shown.centre) == ("ortho3d", None, None, (0.0, 0.0))
    sheet = _sheet(view, 20)
    img = _image(view, sheet)
    R = view.canvas.get_cam().basis()
    for rgb, c in TARGETS.items():
        d = np.array(c) - (1.5, 1.0, 0.0)
        assert np.abs(_mm(_found(sheet, img, rgb) - (R[0] @ d, -R[1] @ d), sheet)).max() < 0.2


def test_a_hair_off_the_vertical_is_the_plan_and_drawn_so(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _targets())
    for tilt, kind in ((0.08, "plan"), (0.2, "ortho3d")):
        t = math.radians(tilt)
        _camera(view, (0, math.sin(t), -math.cos(t)), (0, 1, 0))
        assert mp.kind_of(view) == kind
    for tilt, kind in ((0.08, "elevation"), (0.2, "ortho3d")):
        t = math.radians(tilt)
        _camera(view, (0, math.cos(t), -math.sin(t)))
        assert mp.kind_of(view) == kind
        _camera(view, (0, 1, 0), (math.sin(t), 0, math.cos(t)))  # rolled
        assert mp.kind_of(view) == kind
    _camera(view, (0, 1, 0), (0, 0, -1))  # upside down
    assert mp.kind_of(view) == "ortho3d"
    _camera(view, (0, 0, 1), (0, 1, 0))  # from below: a mirrored plan is no plan
    assert mp.kind_of(view) == "ortho3d" and mp.north_of(view) is None
    # 0.08 degrees over a drop of a metre are 1.4 mm on the ground; a plan has none of it
    sd = _targets()
    _put(view, replace(sd, mesh_vertices=sd.mesh_vertices * np.array([1, 1, 20], np.float32)))
    t = math.radians(0.08)
    _camera(view, (0, math.sin(t), -math.cos(t)), (0, 1, 0))
    sheet = _sheet(view, 20)
    img = _image(view, sheet)
    places = {rgb: np.array(ps.window(sheet).grid(*_found(sheet, img, rgb))) - OFF[:2] for rgb in TARGETS}
    assert places[GREEN][1] - places[RED][1] == pytest.approx(0.0, abs=0.004)  # 12 m higher: it would be 17 mm


def test_a_view_moved_after_prints_what_was_chosen(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _targets())
    _camera(view, (0, 1, 0), half=1.2)
    shown = mp.shown_model(view)
    sheet = ps.Sheet(paper="A4", scale=20, **shown.sheet_fields((0.4, 100.1)))
    before = _image(view, sheet, shown=shown)
    _camera(view, (1, 0, 0), target=(0, 0, 0), half=3)
    assert (np.abs(before.astype(int) - _image(view, sheet, shown=shown)) <= 2).all()
    _above(view, 10)
    plan = _sheet(view)
    _above(view, 40)
    with pytest.raises(ValueError, match="cambiata|changed"):
        mp.model_source(view, plan, 100)
    with pytest.raises(ValueError, match="kind"):
        mp.model_source(view, sheet, 100)


# ------------------------------------------------------------------------------------------------ joins and sizes
def _busy(view, tmp_path):
    """Points, a lit surface, long lines and dots on it."""
    g = np.linspace(0, 3, 160)
    xx, yy = np.meshgrid(g, g * 2 / 3)
    z = 0.15 * np.sin(5 * xx) * np.cos(4 * yy)
    n = len(g)
    i = np.arange(n - 1)[:, None] * n + np.arange(n - 1)
    faces = np.vstack([np.c_[i.ravel(), i.ravel() + 1, i.ravel() + n + 1], np.c_[i.ravel(), i.ravel() + n + 1, i.ravel() + n]])
    xyz = np.c_[xx.ravel(), yy.ravel(), z.ravel()].astype(np.float32)
    rng = np.random.default_rng(3)
    points = (rng.uniform((0, 0, 0.3), (3, 2, 0.9), (3000, 3))).astype(np.float32)
    t = np.linspace(0, 40, 2500)
    wave = np.c_[0.07 * t, 1 + 0.8 * np.sin(t * 2), 0.2 + 0 * t]
    sd = SceneData(OFF.copy(), mesh_vertices=xyz, mesh_faces=faces, points=points,
                   colors=rng.integers(0, 255, (3000, 3), np.uint8), kind="model")
    sd.free = [("1", "line", wave, "#d00000", False), ("2", "line", np.array([(-1, -.3, .5), (4, 2.3, .5)]), "#0000d0", True),
               ("3", "point", np.array([(1.0, 1.0, 1.0)]), "#00a000", False)]
    sd.markers = [(f"P{i}", np.array([0.3 * i, 0.2 * i, 1.0]), bool(i % 2)) for i in range(10)]
    sd.scalebars = [("1,000 m", np.array([0, 0, 1.0]), np.array([1.0, 0, 1.0]), True)]
    return sd


@pytest.mark.parametrize("ortho", [True, False])
def test_strips_and_tiles_have_no_seams(view, tmp_path, ortho, monkeypatch):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _busy(view, tmp_path))
    _camera(view, (0.3, 0.7, -0.8), half=1.2, ortho=ortho)
    sheet = _sheet(view, 20) if ortho else ps.Sheet(paper="A4", **mp.shown_model(view).unscaled_fields())
    whole = _image(view, sheet, 110, strip=5000, markers=True).astype(int)
    monkeypatch.setattr(mp, "TILE", 173)
    parts = _image(view, sheet, 110, strip=61, markers=True).astype(int)
    off = np.abs(whole - parts).max(-1)
    assert (whole.min(-1) < 250).mean() > 0.2  # there is something to see
    h, w = off.shape
    rows = np.zeros(h, bool)
    for e in range(61, h, 61):
        rows[e - 2:e + 2] = True
    cols = np.zeros(w, bool)
    for e in range(173, w, 173):
        cols[e - 2:e + 2] = True
    assert (off > 40).mean() < 2e-4 and (off > 12).mean() < 2e-3
    assert (off[rows] > 12).mean() < 4e-3 and (off[:, cols] > 12).mean() < 4e-3


@pytest.mark.parametrize("dpi", [96, 300])
def test_lines_and_dots_keep_their_size_on_paper(view, dpi):
    sd = _targets()
    sd.free = [("1", "line", np.array([(-5.0, 1.02, 2.0), (9.0, 1.02, 2.0)]), "#0000ff", False),
               ("2", "line", np.array([(-5.0, 0.3, 2.0), (9.0, 0.3, 2.0)]), "#0000ff", True),  # selected
               ("3", "point", np.array([(1.5, 1.6, 2.0)]), "#0000ff", False)]
    _put(view, sd)
    _above(view)
    sheet = _sheet(view, 20)
    img = _image(view, sheet, dpi)
    win, (h, w) = ps.window(sheet), img.shape[:2]
    ink = (255 - img[..., :2].astype(float).mean(-1)) / 255  # blue on white: 1 where the line is
    col = round((OFF[0] + 3.3 - win.x0) / (win.x1 - win.x0) * w)  # right of the slab: the paper
    line = 2 if _software(view) else 3

    def rows_of(y0, y1):
        a, b = ((win.y1 - OFF[1] - v) / (win.y1 - win.y0) * h for v in (y1, y0))
        return slice(round(a), round(b))

    for y in (1.02, 0.3):  # the one selected is no thicker
        part = ink[rows_of(y - 0.1, y + 0.1), col:col + 20].sum(0).mean()
        assert part * 25.4 / dpi == pytest.approx(line * 25.4 / 96, abs=0.08)


def test_a_point_of_the_cloud_has_the_size_of_the_screen(view):
    sd = SceneData(OFF.copy(), points=np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0)], np.float32),
                   colors=np.zeros((3, 3), np.uint8), kind="point_cloud")
    _put(view, sd)
    view.canvas.set_point_size(6)
    _above(view, target=(0.5, 0.5, 0))
    sheet = _sheet(view, 10)
    for dpi in (96, 300):
        img = _image(view, sheet, dpi)
        area = (255 - img.mean(-1)).sum() / 255 / 3
        assert math.sqrt(area) * 25.4 / dpi == pytest.approx(6 * 25.4 / 96, rel=0.12)
        win, (h, w) = ps.window(sheet), img.shape[:2]
        r, c = np.nonzero(img.mean(-1) < 128)
        x = win.x0 + (c.mean() + 0.5) / w * (win.x1 - win.x0) - OFF[0]
        y = win.y1 - (r.mean() + 0.5) / h * (win.y1 - win.y0) - OFF[1]
        assert (x, y) == pytest.approx((2 / 3, 1 / 3), abs=0.002)  # 0.2 mm on the page


# ------------------------------------------------------------------------------------------------ what is on the plate
def _aids(sd):
    cam = np.array([(0, 0, 3.0), (-.3, -.3, 2.6), (.3, -.3, 2.6), (.3, .3, 2.6), (-.3, .3, 2.6)])
    box = np.array([(x, y, z) for z in (-.2, 2) for x, y in ((-1, -1), (4, -1), (4, 3), (-1, 3))], float)
    line = np.array([(0, 0, 2.0), (3, 2, 2.0), (3, 0, 2.0)])
    return replace(sd, cameras=[cam], camera_labels=["a"], markers=[("Punto 1", np.array([3.2, 1.8, 0.5]), False)],
                   scalebars=[("1,000 m", np.array([0, 2.2, 0.5]), np.array([1, 2.2, 0.5]), False)], region=box,
                   axes=(np.zeros(3), np.eye(3), 1.0), measure=("line", line), drawing=line[::-1])


def test_the_aids_of_the_view_are_not_on_the_plate(view):
    sd = _targets()
    _put(view, sd)
    _above(view)
    sheet = _sheet(view)
    bare = _image(view, sheet, 100)
    assert (bare[:3] == 255).all() and (bare[:, :3] == 255).all()  # the paper, whatever the theme of the view
    view.canvas.set_scene(_aids(sd), reset=False)
    view.canvas.set_hint("Clic per i vertici")
    view.set_trackball_mode("always", save=False)
    _above(view)
    assert (np.abs(_image(view, sheet, 100).astype(int) - bare) <= 2).all()
    marked = _image(view, sheet, 100, markers=True)
    win, (h, w) = ps.window(sheet), marked.shape[:2]
    c, r = (OFF[0] + 3.2 - win.x0) / (win.x1 - win.x0) * w, (win.y1 - OFF[1] - 1.8) / (win.y1 - win.y0) * h
    off = np.abs(marked.astype(int) - bare).max(-1) > 40
    assert off[int(r) - 20:int(r) + 2, int(c) - 2:int(c) + 60].any()
    assert off.mean() < 0.03  # the marker, its name and the bar: no region, cameras or axes


def test_a_marker_behind_the_model_is_not_seen(view):
    if _software(view):
        pytest.skip("the software canvas draws the markers over the scene, on the screen too")
    sd = _targets()
    sd.markers = [("sotto", np.array([1.5, 1.0, -3.0]), False)]
    _put(view, sd)
    _above(view)
    sheet = _sheet(view)
    assert (_image(view, sheet, 100) == _image(view, sheet, 100, markers=True)).all()


def test_the_cameras_alone_are_printed(view):
    _put(view, replace(_aids(SceneData(OFF.copy(), kind="cameras")), axes=None, measure=None, drawing=None))
    _above(view, target=(0, 0, 0))
    assert (_image(view, _sheet(view), 100) < 200).any()


def _state(view, qapp):
    c = view.canvas
    qapp.processEvents()
    cam = c.get_cam()
    out = [cam.eye, cam.target, cam.R, cam.distance, cam.fov, cam.ortho, c.size().toTuple(), c.trackball.mode,
           c.trackball.hidden, c.trackball.pivot, c.show_cameras, c.show_markers, c.show_region, c.hint, c.sd is view.sd,
           c.point_size]
    if hasattr(c, "plotter"):
        ren, rw = c.plotter.renderer, c.plotter.ren_win
        out += [tuple(rw.GetSize()), ren.GetBackground(), ren.GetGradientBackground(), rw.GetMultiSamples(),
                ren.GetActiveCamera().GetClippingRange(), ren.GetActiveCamera().GetWindowCenter(),
                [(a.GetVisibility(), a.GetProperty().GetLineWidth(), a.GetProperty().GetPointSize(), a.GetMapper().GetMTime())
                 for a in ren.actors.values() if hasattr(a, "GetMapper") and hasattr(a.GetProperty(), "GetLineWidth")],
                ren.GetLights().GetNumberOfItems()]
    return out, c.grab_array()


def _equal(a, b):
    if isinstance(a, np.ndarray):
        return np.array_equal(a, b)
    return all(_equal(x, y) for x, y in zip(a, b)) and len(a) == len(b) if isinstance(a, (list, tuple)) else a == b


@pytest.mark.parametrize("how", ["done", "cancel", "error", "dropped"])
def test_the_view_is_as_it_was(view, qapp, how, monkeypatch, tmp_path):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _aids(_targets()))
    _camera(view, (0.4, 0.6, -0.5))
    sheet = _sheet(view, 20)
    before, frame = _state(view, qapp)
    progress = Progress()
    source = mp.model_source(view, sheet, 100, shown=mp.shown_model(view), markers=True, progress=progress)
    if how == "done":
        list(source)
    elif how == "cancel":
        next(source)
        progress.cancel()
        with pytest.raises(Cancelled):
            list(source)
    elif how == "error":
        next(source)
        with pytest.raises(OSError):
            source.throw(OSError("disk full"))
    else:
        next(source)
        source.close()
    after, again = _state(view, qapp)
    assert _equal(before, after)
    assert (np.abs(frame.astype(int) - again) <= 2).all()


def test_an_elevation_made_into_a_file(view, tmp_path):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _targets())
    _camera(view, (0, 1, 0), half=1.2)
    sheet = _sheet(view, 20)
    ps.write([sheet], [mp.model_source(view, sheet, 100, shown=mp.shown_model(view))], tmp_path / "t.pdf", 100)
    assert (tmp_path / "t.pdf").read_bytes().startswith(b"%PDF")


def test_perspective_keeps_the_framing(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _targets())
    _camera(view, (0.4, 0.6, -0.5), half=1.6, ortho=False)
    shown = mp.shown_model(view)
    assert (shown.kind, shown.north, shown.window, shown.refused) == ("perspective", None, None, "")
    cam, (vw, vh) = view.canvas.get_cam(), view.canvas.view_size()
    for paper, landscape in (("A4", True), ("A4", False)):
        sheet = ps.Sheet(paper=paper, landscape=landscape, **shown.unscaled_fields())
        w, h = ps.pixels(sheet, 100)
        img = _image(view, sheet, 100)
        f = min(w / vw, h / vh)  # the whole screen is on the page, as large as it can be
        for rgb, c in TARGETS.items():
            corners = np.array(c) + SIDE / 2 * np.array([(a, b, d) for a in (-1, 1) for b in (-1, 1) for d in (-1, 1)])
            x, y, _z, _ok = cam.project(corners, vw, vh)
            x, y = (x - vw / 2) * f + w / 2, (y - vh / 2) * f + h / 2
            rows, cols = np.nonzero(_colour(img, rgb))
            assert (cols.min() + cols.max() + 1) / 2 == pytest.approx((x.min() + x.max()) / 2, abs=1.5)
            assert (rows.min() + rows.max() + 1) / 2 == pytest.approx((y.min() + y.max()) / 2, abs=1.5)
    with pytest.raises(ValueError, match="kind"):
        mp.model_source(view, ps.Sheet(kind="ortho3d", scale=20), 100)


def test_it_looks_as_the_view_does(view, qapp, tmp_path):
    """Textures, lights, translucent volumes: the print at the size of the screen against the frame of the view."""
    if _software(view):
        pytest.skip("the surface is sampled anew for the print")
    import cv2

    from pyarchinit_photogrammetry.gui import model_prints as mp

    rng = np.random.default_rng(0)
    tex = cv2.resize(rng.integers(0, 255, (8, 8, 3), np.uint8), (256, 256), interpolation=cv2.INTER_CUBIC)
    cv2.imwrite(str(tmp_path / "t.png"), tex)
    v, f, rgb = _box((1.5, 1.0, 0), (1.0, 0.7, 0.5), (200, 120, 60))
    uv = np.tile(np.array([(0, 0), (1, 0), (1, 1), (0, 1)], np.float32), (6, 1))
    base = SceneData(OFF.copy(), mesh_vertices=v.astype(np.float32), mesh_faces=f)
    survey = replace(base, mesh_vertices=(v * (1.4, 1.2, 0.2)).astype(np.float32), mesh_uv=uv, texture=tmp_path / "t.png",
                     kind="model_textured")
    alpha = np.where(v[:, 0] > 2, 0.4, 1.0).astype(np.float32)
    for sd in (replace(base, mesh_colors=rgb, kind="model"), replace(base, kind="model"), survey,
               replace(base, mesh_colors=rgb, mesh_opacity=alpha, kind="proxies"),
               replace(base, mesh_uv=uv, texture=tmp_path / "t.png", kind="proxies_looks", context=survey, others_opacity=0.4)):
        for ortho in (True, False):
            _put(view, sd)
            _camera(view, (0.4, 0.6, -0.5), half=1.6, ortho=ortho)
            qapp.processEvents()
            clean = view.canvas.grab_clean()
            h, w = clean.shape[:2]
            frame = mp._screen_frame(view.canvas.get_cam(), (w, h), (w, h))
            got = np.vstack([a for _t, a in mp._strips(mp._scene_of(view.canvas), frame, (w, h), 1.0, None, 100, Progress())])
            back = (got == 255).all(-1)
            solid = cv2.erode((~back).astype(np.uint8), np.ones((5, 5))) > 0
            assert solid.mean() > 0.1
            off = np.abs(got.astype(int) - clean).max(-1)[solid]
            if sd.mesh_opacity is None and sd.context is None:  # what is seen through has the paper behind
                assert np.percentile(off, 98) <= 12, (sd.kind, ortho)
            else:
                assert np.median(off) <= 70


# ------------------------------------------------------------------------------------------------ no scale
def test_no_scale_says_why(view):
    from pyarchinit_photogrammetry.gui import i18n
    from pyarchinit_photogrammetry.gui import model_prints as mp
    from pyarchinit_photogrammetry.gui.scene import exaggerated

    i18n.set_current("it")
    sd = _targets()
    _put(view, sd, None)  # only aligned
    _above(view)
    assert "scala" in mp.shown_model(view).refused
    with pytest.raises(ValueError, match="scala"):
        mp.model_source(view, _sheet(view), 100)
    _put(view, sd, None, metric=True)
    _above(view)
    shown = mp.shown_model(view)
    assert (shown.refused, shown.crs_known, shown.north, shown.crs) == ("", False, None, "")
    for crs, word in (("EPSG:4326", "gradi"), ("EPSG:3857", "terreno")):
        _put(view, sd, crs)
        _above(view)
        assert word in mp.shown_model(view).refused
    tall = exaggerated(sd, 2.5)
    _put(view, tall)
    _above(view)
    shown = mp.shown_model(view)
    assert shown.refused == "" and shown.exaggeration == 2.5  # from above the plan is true
    for forward in ((0, 1, 0), (0.4, 0.6, -0.5)):
        _camera(view, forward)
        shown = mp.shown_model(view)
        assert "2,5" in shown.refused and "esager" in shown.refused.lower()
        with pytest.raises(ValueError, match="esager"):
            mp.model_source(view, _sheet(view), 100)
        sheet = ps.Sheet(paper="A4", **shown.unscaled_fields())
        texts = " ".join(i.text for i in ps.layout(replace(sheet, language="it")).items if isinstance(i, ps.Text))
        assert "vista non in scala" in texts and "1:" not in texts
        assert _colour(_image(view, sheet, 60), RED).any()
    try:
        i18n.set_current("en")
        assert "exagger" in mp.shown_model(view).refused
    finally:
        i18n.set_current("it")


def test_feet(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    ny = np.array([980000.0, 200000.0, 30.0])
    _put(view, replace(_targets(), offset=ny), "EPSG:2263")  # New York, US feet
    _above(view)
    shown = mp.shown_model(view)
    assert shown.refused == "" and shown.transform[0] == pytest.approx(3.28083, abs=1e-4)
    sheet = _sheet(view, 10)
    img = _image(view, sheet)
    a, b = (_found(sheet, img, rgb) for rgb in (RED, GREEN))
    assert np.hypot(*(b - a)) == pytest.approx(2 * 0.3048006, abs=0.002)  # two feet, in metres
    assert ps.window(sheet).grid(*a) == pytest.approx(ny[:2] + (0.5, 0.5), abs=0.01)
    _camera(view, (0, 1, 0))
    assert "pied" in mp.shown_model(view).refused


def test_a_scene_that_is_not_level_has_no_plan(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    up = np.array([0.1, 0.2, 1.0]) / np.linalg.norm([0.1, 0.2, 1.0])
    _put(view, replace(_targets(), up=up), None, metric=True)
    _camera(view, -up, (0, 1, 0))
    assert mp.kind_of(view) == "ortho3d" and mp.shown_model(view).refused == ""


def test_nothing_shown(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    assert mp.shown_model(view) is None and mp.kind_of(view) is None and mp.north_of(view) is None
    with pytest.raises(ValueError):
        mp.model_source(view, ps.Sheet(), 100)


def test_the_scale_proposed_shows_what_is_seen(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _targets())
    _above(view, half=5.0)  # small in the middle of the view
    win = mp.shown_model(view).window
    assert (win.x1 - win.x0, win.y1 - win.y0) == pytest.approx((3.0, 2.0), abs=1e-3)
    _above(view, half=0.5)  # only a part
    win = mp.shown_model(view).window
    w, h = view.canvas.view_size()
    assert (win.x1 - win.x0, win.y1 - win.y0) == pytest.approx((w / h, 1.0), abs=1e-3)


# ------------------------------------------------------------------------------------------------ the colours by value
def _cloud(tmp_path, crs=UTM):
    from pyarchinit_photogrammetry.core.pointcloud import PointCloud

    rng = np.random.default_rng(2)
    ch = _chunk(crs)
    xyz = np.c_[rng.uniform(0, 3, (4000, 2)), rng.uniform(0, 2, 4000)] + (OFF if crs else 0)
    pc = PointCloud(xyz, np.full((4000, 3), 90, np.uint8))
    pc.classification = np.where(xyz[:, 0] - xyz[:, 0].min() < 1.5, 2, 64).astype(np.uint8)
    path = tmp_path / "cloud.ply"
    pc.save(path)
    return ch, pc, path


def test_colours_by_value_have_their_legend(view, tmp_path):
    from pyarchinit_photogrammetry.gui import model_prints as mp
    from pyarchinit_photogrammetry.gui import scene

    ch, pc, path = _cloud(tmp_path)
    for mode in ("elevation", "class", "rgb"):
        sd = scene.build_scene(ch, "point_cloud", color_mode=mode, paths={"point_cloud": str(path)})
        view.chunk, view.kind, view.sd, view.base_sd = ch, "point_cloud", sd, sd
        view._fill_color_combo("point_cloud")
        view._filling = True
        view.color_combo.setCurrentIndex(view.color_combo.findData(mode))
        view._filling = False
        view.legend.set_counts(sd.class_counts, {64}, {}) if mode == "class" else None
        view.canvas.set_scene(sd)
        _above(view)
        legend = mp.shown_model(view).legend
        if mode == "rgb":
            assert legend is None
        elif mode == "class":
            assert legend.labels == (("Terreno", "Terrain"),) and legend.colours == ("#a6763c",)
        else:
            z = pc.xyz[:, 2]
            assert (legend.low, legend.high) == pytest.approx(tuple(np.percentile(z, [2, 98])), abs=1e-3)
            assert legend.heights and legend.unit == "m" and legend.name == ("Quota", "Elevation")
            assert legend.colours[0] == "#1e5ac8" and legend.colours[-1] == "#fafafa"
            sheet = _sheet(view)
            with pytest.raises(ValueError, match="legenda|legend"):
                mp.model_source(view, replace(sheet, legend=replace(legend, high=500.0)), 100)
            next(mp.model_source(view, replace(sheet, legend=replace(legend, name="Altezze")), 60))


def test_the_deviations_from_another_chunk(view):
    from pyarchinit_photogrammetry.gui import chunk_views
    from pyarchinit_photogrammetry.gui import model_prints as mp

    sd = _targets()
    pts = np.random.default_rng(0).uniform(0, 2, (500, 3)).astype(np.float32)
    layer = chunk_views.OtherLayer(1, "2023", "#4363d8", points=pts, rgb=np.zeros((500, 3), np.uint8),
                                   distances=np.linspace(-0.03, 0.03, 500), covered=np.ones(500, bool))
    for mode in ("distance", "chunk", "rgb"):
        chunk_views.colour_scene(sd, [layer], mode, "#f58231")
        sd.others = [layer]
        _put(view, sd)
        view._others_filling = True
        view.others_combo.setCurrentIndex(view.others_combo.findData(mode))
        view._others_filling = False
        _above(view)
        legend = mp.shown_model(view).legend
        if mode == "distance":
            assert (legend.low, legend.high, legend.unit, legend.heights) == (-0.05, 0.05, "m", False)
            assert legend.colours[0] == "#2166ac" and legend.colours[-1] == "#b2182b"
        elif mode == "chunk":
            assert legend.labels == (view.chunk.label, "2023") and legend.colours[1] == "#4363d8"
        else:
            assert legend is None


# ------------------------------------------------------------------------------------------------ several prints
def test_a_sheet_of_a_side_needs_what_it_was_made_from(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    _put(view, _targets())
    for forward in ((0, 1, 0), (0.4, 0.6, -0.5)):
        _camera(view, forward)
        shown, sheet = mp.shown_model(view), _sheet(view)
        _camera(view, (-forward[0], -forward[1], forward[2]))  # the other side, the same kind
        with pytest.raises(ValueError, match="shown"):
            mp.model_source(view, sheet, 50)
        assert _colour(_image(view, sheet, 50, shown=shown), RED).any()


def test_two_prints_at_once_do_not_mix(view):
    from pyarchinit_photogrammetry.gui import model_prints as mp

    sd = _targets()
    sd.free = [("1", "line", np.array([(0, 1, 2.0), (3, 1, 2.0)]), "#0000ff", False)]
    _put(view, sd)
    _above(view)
    plan, above = _sheet(view), mp.shown_model(view)
    _camera(view, (0.4, 0.6, -0.5), half=1.4)
    side, oblique = _sheet(view, 10), mp.shown_model(view)
    jobs = ((plan, above, 90), (side, oblique, 130))
    alone = [_image(view, s, dpi, shown=sh, strip=64) for s, sh, dpi in jobs]
    open_ = [mp.model_source(view, s, dpi, shown=sh, strip=64) for s, sh, dpi in jobs]
    parts = ([], [])
    for _ in range(3):  # a strip each, then one is left unfinished
        for source, got in zip(open_, parts):
            got.append(next(source)[1])
    open_[0].close()
    parts[1].extend(a for _t, a in open_[1])
    assert (np.vstack(parts[0]) == alone[0][:3 * 64]).all()
    assert (np.vstack(parts[1]) == alone[1]).all()
    assert (_image(view, plan, 90, shown=above, strip=64) == alone[0]).all()


def test_a_view_closed_while_printing_takes_nothing_from_the_print(view, qapp, monkeypatch):
    """OpenGL objects are numbers in the current context: a view that closes must not delete those of the prints, nor a
    print those of a view."""
    from PySide6.QtCore import QEvent, Qt

    from pyarchinit_photogrammetry.gui import model_prints as mp
    from pyarchinit_photogrammetry.gui.model_view import ModelView

    _put(view, _targets())
    _above(view)
    sheet, other = _sheet(view), ModelView()
    other.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    other.resize(400, 300)
    other.show()
    _put(other, _targets())
    qapp.processEvents()
    before, frame = _image(view, sheet, 80), view.canvas.grab_array()
    source = mp.model_source(view, sheet, 80, strip=100)
    rows = [next(source)[1]]
    other.close()
    other.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    rows += [a for _t, a in source]
    assert (np.vstack(rows) == before).all()
    assert (_image(view, sheet, 80) == before).all()
    assert (np.abs(view.canvas.grab_array().astype(int) - frame) <= 2).all()


def test_large_points_at_a_high_resolution(view):
    sd = SceneData(OFF.copy(), points=np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0)], np.float32),
                   colors=np.zeros((3, 3), np.uint8), kind="point_cloud")
    _put(view, sd)
    view.canvas.set_point_size(8)  # the largest of the view: 50 pixels at 600 dpi, 100 where it is drawn finer
    _above(view, target=(0.5, 0.5, 0))
    img = _image(view, _sheet(view, 10), 600)
    side = math.sqrt((255 - img[..., 0].astype(float)).sum() / 255 / 3)
    assert side == pytest.approx(50, abs=1.5)


@pytest.mark.parametrize("language, text", [("it", "3,200 m  (+1,5 mm)"), ("en", "3.200 m  (+1.5 mm)")])
def test_a_scale_bar_is_in_the_language_of_the_sheet(view, language, text):
    """The program writes it in the language of the interface: the same plate from either text."""
    sheet, images = None, []
    for written in ("3,200 m  (+1,5 mm)", "3.200 m  (+1.5 mm)"):
        sd = _targets()
        sd.scalebars = [(written, np.array([0.2, 1.0, 1]), np.array([2.8, 1.0, 1]), False)]
        _put(view, sd)
        _above(view)
        sheet = sheet or _sheet(view, language=language)
        images.append(_image(view, sheet, 150, markers=True))
    assert (images[0] == images[1]).all()
    other = _image(view, replace(sheet, language="en" if language == "it" else "it"), 150, markers=True)
    assert (images[0] != other).any()
    from pyarchinit_photogrammetry.gui import model_prints as mp

    assert mp._Over(view.canvas, True, False, language).bars[0][0] == text


LOOP = """
import os, sys
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QApplication
app = QApplication([])
import test_model_prints as t
from pyarchinit_photogrammetry.gui import model_prints as mp
from pyarchinit_photogrammetry.gui.model_view import ModelView
how = sys.argv[1]
v = ModelView()
v.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
v.resize(400, 300)
v.show()
v.set_ortho(True, save=False)
t._put(v, t._targets())
t._above(v)
sheet, kept, left = t._sheet(v), [], [3]

def step():
    source = mp.model_source(v, sheet, 60, strip=64)
    if how == "never":
        left[0] = 1
    elif how == "open":  # left halfway, still there when the program ends
        next(source)
        kept.append(source)
    elif how == "failed":
        next(source)
        try:
            source.throw(OSError("disk full"))
        except OSError:
            pass
    else:
        assert sum(len(a) for _t, a in source) == mp.print_sheet.pixels(sheet, 60)[1]
    left[0] -= 1
    QTimer.singleShot(100, step if left[0] else end)

def end():
    v.close()
    if how == "deleted":
        v.deleteLater()
    QTimer.singleShot(300, app.quit)

QTimer.singleShot(100, step)
app.exec()
print("the end")
"""


@pytest.mark.parametrize("how", ["done", "deleted", "open", "failed", "never"])
def test_the_program_lives_through_its_prints_and_ends(qapp, tmp_path, how):
    """With the event loop of a real program: on macOS what is left of a window is freed there, not in processEvents."""
    if os.environ.get("PPG_TEST_VTK") != "1" or qapp.platformName() == "offscreen":
        pytest.skip("VTK canvas: opt-in with PPG_TEST_VTK=1 and a platform with OpenGL (QT_QPA_PLATFORM=cocoa)")
    from pathlib import Path

    script = tmp_path / "loop.py"
    script.write_text(LOOP, encoding="utf-8")
    here = Path(__file__).resolve().parent
    path = os.pathsep.join([str(here), str(here.parent / "src"), os.environ.get("PYTHONPATH", "")])
    done = subprocess.run([sys.executable, str(script), how], env={**os.environ, "PPG_RENDERER": "vtk", "PYTHONPATH": path},
                          capture_output=True, text=True, timeout=120, close_fds=False)
    assert done.returncode == 0 and "the end" in done.stdout, done.stderr[-2000:]


def test_a_print_left_open_closes_when_the_module_is_emptied(monkeypatch):
    """At the end of Python the names of a module are None before the prints still open are closed."""
    from types import SimpleNamespace

    from pyarchinit_photogrammetry.gui import model_prints as mp

    monkeypatch.setattr(mp, "_STAGE", None)
    scene = SimpleNamespace(copies=[1])
    mp._VtkScene.close(scene)
    assert scene.copies == []
