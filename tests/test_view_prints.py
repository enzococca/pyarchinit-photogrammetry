"""The plan and the elevations drawn at print resolution for a plate (gui.view_prints)."""
from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.enums import Resampling
from rasterio.transform import from_origin

pytest.importorskip("PySide6")

from pyarchinit_photogrammetry.core.progress import Cancelled, Progress  # noqa: E402
from pyarchinit_photogrammetry.io import print_sheet as ps  # noqa: E402

UTM = "EPSG:32633"
X0, Y0 = 400000.0, 4500000.0  # the top left corner of the rasters made here


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_view(qapp):
    from pyarchinit_photogrammetry.gui.image_views import RasterView

    views = []

    def make(path=None, kind="ortho", **kw):
        v = RasterView()
        v.resize(600, 400)
        v.show()
        qapp.processEvents()
        views.append(v)
        if path is not None:
            v.load(path, kind, **kw)
        return v

    yield make
    for v in views:
        v.close()
        v.deleteLater()
    qapp.processEvents()


def _write(path, data, transform, crs=UTM, nodata=None, overviews=()):
    data = np.asarray(data)
    data = data[None] if data.ndim == 2 else np.moveaxis(data, -1, 0)
    extra = {"photometric": "RGB"} if data.shape[0] >= 3 else {}
    with rasterio.open(path, "w", driver="GTiff", height=data.shape[1], width=data.shape[2], count=data.shape[0],
                       dtype=data.dtype, transform=transform, crs=crs, nodata=nodata, tiled=True, blockxsize=256,
                       blockysize=256, **extra) as dst:
        dst.write(data)
        if overviews:
            dst.build_overviews(list(overviews), Resampling.average)
    return path


def _grey(w, h, value=200):
    return np.full((h, w, 3), value, np.uint8)


def _sheet(view, scale=10, centre=None, paper="A4", landscape=True, crs=None, elevation=None, **kw):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    return ps.Sheet(paper=paper, landscape=landscape, scale=scale,
                    **{**vp.shown(view, crs=crs, elevation=elevation).sheet_fields(centre), **kw})


def _image(view, sheet, dpi=150, **kw):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    w, h = ps.pixels(sheet, dpi)
    out = np.zeros((h, w, 3), np.uint8)
    rows = np.zeros(h, int)
    for top, a in vp.plan_source(view, sheet, dpi, **kw):
        assert a.dtype == np.uint8 and a.shape[1:] == (w, 3)
        out[top:top + len(a)] = a
        rows[top:top + len(a)] += 1
    assert (rows == 1).all()
    return out


def _at(sheet, dpi, x, y):
    """Where a point of the plane is on the image: pixels, the middle of the first at 0.5."""
    win, (w, h) = ps.window(sheet), ps.pixels(sheet, dpi)
    return (x - win.x0) / (win.x1 - win.x0) * w, (win.y1 - y) / (win.y1 - win.y0) * h


def _centroid(mask):
    r, c = np.nonzero(mask)
    assert len(r), "nothing there"
    return c.mean() + 0.5, r.mean() + 0.5


def _mm(px, dpi):
    return px * 25.4 / dpi


def _near(a, b, tol=2):
    return np.abs(np.asarray(a, int) - np.asarray(b, int)).max() <= tol


# ------------------------------------------------------------------------------------------------ places
@pytest.mark.parametrize("dpi", [100, 300])
def test_the_targets_of_the_trench_are_at_their_place(make_view, tmp_path, dpi):
    from pyarchinit_photogrammetry.markers.targets import detect
    from pyarchinit_photogrammetry.testing.synthetic import make_scene

    sc = make_scene()
    h = sc.texture.shape[0]
    path = _write(tmp_path / "o.tif", sc.texture[..., ::-1], from_origin(sc.origin[0], sc.origin[1] + h * sc.texel, sc.texel,
                                                                        sc.texel), crs=sc.crs, overviews=(2, 4))
    v = make_view(path, max_side=512)
    for x, y, _z in sc.targets.values():
        v.add_dots([(x + 0.1, y)], color="#ff00ff", size=4)  # 10 cm east of each target
    sheet = _sheet(v, 20, paper="A3", crs=sc.crs)
    img = _image(v, sheet, dpi)
    found = {d["code"]: d["center"] + 0.5 for d in detect(img[..., ::-1].copy())}
    assert set(found) == set(sc.targets)
    for code, (x, y, _z) in sc.targets.items():
        at = np.array(_at(sheet, dpi, x, y))
        assert _mm(np.hypot(*(found[code] - at)), dpi) < 0.3
        c, r = _at(sheet, dpi, x + 0.1, y)
        n = round(dpi / 10)
        part = img[round(r) - n:round(r) + n, round(c) - n:round(c) + n].astype(int)
        dot = _centroid((part[..., 0] > 180) & (part[..., 2] > 180) & (part[..., 1] < 90))
        assert _mm(math.hypot(dot[0] + round(c) - n - c, dot[1] + round(r) - n - r), dpi) < 0.3


def test_the_raster_is_read_again_at_the_resolution_of_the_print(make_view, tmp_path):
    rng = np.random.default_rng(1)
    rgb = np.repeat(np.repeat(rng.integers(0, 2, (500, 500), np.uint8) * 255, 4, 0), 4, 1)[..., None].repeat(3, 2)
    path = _write(tmp_path / "o.tif", rgb, from_origin(X0, Y0, 0.001, 0.001), overviews=(2, 4, 8))
    v = make_view(path, max_side=256)  # the copy on screen is all grey
    sheet = _sheet(v, 10)
    img = _image(v, sheet, 254)  # a pixel of the print is a pixel of the file
    c, r = _at(sheet, 254, X0, Y0)
    rows, cols = np.mgrid[0:400, 0:400] * 4 + 2
    ok = (cols + c >= 0) & (cols + c < img.shape[1]) & (rows + r >= 0) & (rows + r < img.shape[0])
    assert ok.sum() > 10000
    got = img[(rows[ok] + r).astype(int), (cols[ok] + c).astype(int), 0]
    assert (np.abs(got.astype(int) - rgb[rows[ok], cols[ok], 0]) < 40).mean() > 0.99


@pytest.mark.parametrize("res", [0.02, 0.0004, 0.00007])  # 12 pixels of the print, a quarter, a 24th
@pytest.mark.parametrize("kind", ["ortho", "dem"])
def test_an_edge_of_the_raster_is_at_its_place_at_any_resolution(make_view, tmp_path, res, kind):
    n = min(max(round(0.2 / res), 40), 2400)
    if kind == "ortho":
        data = _grey(n, n, 0)
        data[n // 2:, :] = 255
        data[:, n // 2:] = 255  # black in the top left quarter
    else:
        data = np.full((n, n), -9999, np.float32)
        data[:n // 2, :n // 2] = 5.0  # there are heights there only
    path = _write(tmp_path / "o.tif", data, from_origin(X0, Y0, res, res), nodata=None if kind == "ortho" else -9999)
    v = make_view(path, kind, max_side=200)
    side = n // 2 * res
    sheet = _sheet(v, 5, centre=(X0 + side, Y0 - side))
    img = _image(v, sheet, 300).mean(-1)
    c, r = _at(sheet, 300, X0 + side, Y0 - side)
    back = int(min(side / 2, 0.02) / 5 / 0.0254 * 300)
    for line, at in ((img[int(r) - back], c), (img[:, int(c) - back], r)):
        part = line[int(at) - back:int(at) + back + 12]
        dark = (255 - part).sum() / (255 - part[0])  # pixels of the dark side: up to the edge
        assert dark == pytest.approx(at - (int(at) - back), abs=0.35)


def test_a_thin_line_weighs_the_same_in_a_small_preview(make_view, tmp_path):
    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    v.add_line([(X0 + 0.2, Y0 - 0.7), (X0 + 1.8, Y0 - 0.7)], "#000000", width=1.0)
    for dpi in (48, 192):
        img = _image(v, _sheet(v, 10), dpi)
        assert _mm((255 - img[:, img.shape[1] // 2].mean(-1)).sum() / 255, dpi) == pytest.approx(25.4 / 96, abs=0.03)


def test_a_window_larger_than_the_raster_is_white_around(make_view, tmp_path):
    path = _write(tmp_path / "o.tif", _grey(100, 60), from_origin(X0, Y0, 0.005, 0.005))
    v = make_view(path)
    sheet = _sheet(v, 10)
    img = _image(v, sheet, 150)
    c0, r0 = _at(sheet, 150, X0, Y0)
    c1, r1 = _at(sheet, 150, X0 + 0.5, Y0 - 0.3)
    inside = (img == 200).all(-1)
    r, c = np.nonzero(inside)
    assert abs(c.min() - c0) <= 1 and abs(c.max() + 1 - c1) <= 1 and abs(r.min() - r0) <= 1 and abs(r.max() + 1 - r1) <= 1
    inside[r.min() - 1:r.max() + 2, c.min() - 1:c.max() + 2] = True
    assert (img[~inside] == 255).all()


def test_a_turned_raster_is_printed_as_shown_with_its_north(make_view, tmp_path):
    rgb = _grey(400, 300)
    rgb[100:104, 300:304] = (255, 0, 0)
    t = Affine.translation(X0, Y0) * Affine.rotation(30) * Affine.scale(0.005, -0.005)
    v = make_view(_write(tmp_path / "o.tif", rgb, t))
    from pyarchinit_photogrammetry.gui import view_prints as vp

    s = vp.shown(v)
    assert s.north == pytest.approx(30.0) and s.north == pytest.approx(ps.grid_north(s.transform))
    sheet = _sheet(v, 20)
    img = _image(v, sheet, 200)
    X, Y = t @ (302, 102)
    a, b, c, d, e, f = sheet.transform
    x, y = np.linalg.solve([[a, b], [d, e]], [X - c, Y - f])
    got = _centroid((img[..., 0] > 220) & (img[..., 1] < 100))
    assert _mm(math.dist(got, _at(sheet, 200, x, y)), 200) < 0.2
    corner = _at(sheet, 200, *np.linalg.solve([[a, b], [d, e]], [X0 - c, Y0 - f]))
    assert (img[int(corner[1]) + 2, int(corner[0]) + 2:int(corner[0]) + 200] == 200).all()  # its rows are rows


# ------------------------------------------------------------------------------------------------ units
def _feet_raster(tmp_path):
    foot = 1200 / 3937
    rgb = _grey(400, 300)
    rgb[:, 100:102] = (255, 0, 0)
    rgb[:, 300:302] = (255, 0, 0)  # 200 pixels on
    return _write(tmp_path / "f.tif", rgb, from_origin(2_000_000.0, 700_000.0, 0.01, 0.01), crs="EPSG:2263"), foot


def test_a_raster_in_feet_is_printed_in_metres(make_view, tmp_path):
    path, foot = _feet_raster(tmp_path)
    v = make_view(path)
    sheet = _sheet(v, 10)
    assert sheet.transform[0] == pytest.approx(1 / foot) and sheet.north == 0
    img = _image(v, sheet, 300)
    c = np.nonzero((img[..., 0] > 200) & (img[..., 1] < 90))[1]
    left, right = c[c < c.mean()].mean(), c[c > c.mean()].mean()
    assert _mm(right - left, 300) == pytest.approx(2.0 * foot * 100, abs=0.2)
    win = ps.window(sheet)
    assert win.grid(*sheet.centre)[0] == pytest.approx(2_000_002.0, abs=0.02)


def _degrees_raster(tmp_path, size=400, step=1e-7, lat=43.0):
    rgb = _grey(size, size)
    q = size // 4
    rgb[q:3 * q, q:3 * q] = (255, 0, 0)
    return _write(tmp_path / "d.tif", rgb, from_origin(12.0, lat, step, step), crs="EPSG:4326")


def test_a_raster_in_degrees_is_printed_in_metres(make_view, tmp_path):
    from pyproj import Geod

    v = make_view(_degrees_raster(tmp_path))
    sheet = _sheet(v, 50)
    img = _image(v, sheet, 300)
    red = (img[..., 0] > 200) & (img[..., 1] < 90)
    g = Geod(ellps="WGS84")
    wide = g.inv(12.0, 43.0, 12.0 + 200e-7, 43.0)[2] / 50 * 1000
    high = g.inv(12.0, 43.0, 12.0, 43.0 - 200e-7)[2] / 50 * 1000
    assert _mm(red.any(0).sum(), 300) == pytest.approx(wide, abs=0.2)
    assert _mm(red.any(1).sum(), 300) == pytest.approx(high, abs=0.2)


def test_degrees_too_wide_for_a_true_scale_are_refused(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_degrees_raster(tmp_path, step=1e-4))
    _image(v, _sheet(v, 2000), 30)
    for paper, scale in (("A0", 10_000), ("A3", 100_000)):
        with pytest.raises(ValueError, match="1:"):
            vp.plan_source(v, _sheet(v, scale, paper=paper), 30)


def test_degrees_the_centre_moved_takes_its_own_metres(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_degrees_raster(tmp_path, step=1e-4))
    s = vp.shown(v)
    far = s.at((0.0, 1500.0))
    here, there = ps.Window(0, 0, 1, 1, s.transform).grid(0, 1500.0), ps.Window(0, 0, 1, 1, far.transform).grid(*far.centre)
    assert here == pytest.approx(there, abs=1e-12)
    assert far.transform[0] > s.transform[0]  # farther north a metre is more degrees
    _image(v, _sheet(v, 1000, centre=(0.0, 1500.0)), 30)


def test_web_mercator_is_printed_in_metres_of_the_ground(make_view, tmp_path):
    rgb = _grey(400, 300)
    path = _write(tmp_path / "w.tif", rgb, from_origin(1_400_000.0, 5_300_000.0, 0.01, 0.01), crs="EPSG:3857")
    sheet = _sheet(make_view(path), 10)
    from pyproj import Transformer

    lat = Transformer.from_crs(3857, 4326, always_xy=True).transform(1_400_000.0, 5_300_000.0)[1]
    assert sheet.transform[0] == pytest.approx(1 / math.cos(math.radians(lat)), rel=5e-3)


def test_a_transform_that_is_not_in_metres_is_refused(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    path, _foot = _feet_raster(tmp_path)
    v = make_view(path)
    with pytest.raises(ValueError):
        vp.plan_source(v, _sheet(v, 10, transform=None, centre=(2_000_002.0, 699_998.5)), 100)


# ------------------------------------------------------------------------------------------------ what is drawn
def test_colours_and_limits_of_a_dem_are_those_of_the_whole(make_view, tmp_path):
    z = np.full((600, 800), 10.0, np.float32) + np.arange(800, dtype=np.float32) * 0.0005
    z[:, 780:] = 60.0
    path = _write(tmp_path / "z.tif", z, from_origin(X0, Y0, 0.005, 0.005), overviews=(2, 4))
    v = make_view(path, "dem", max_side=400)
    sheet = _sheet(v, 10, centre=(X0 + 2.0, Y0 - 1.5))
    img = _image(v, sheet, 150)
    whole = v.pixmap_item.pixmap().toImage()
    for x, y in ((1.0, 1.0), (2.0, 1.5), (3.0, 2.0)):
        c, r = _at(sheet, 150, X0 + x, Y0 - y)
        if 0 <= c < img.shape[1] and 0 <= r < img.shape[0]:
            q = whole.pixelColor(int(x / 0.01), int(y / 0.01))
            assert _near(img[int(r), int(c)], (q.red(), q.green(), q.blue()), 3)
    p = img[img.shape[0] // 2, img.shape[1] // 2]
    assert not _near(p, (255, 255, 255), 40)


def test_the_opacity_and_the_hidden_raster(make_view, tmp_path):
    path = _write(tmp_path / "o.tif", _grey(400, 300, 100), from_origin(X0, Y0, 0.005, 0.005))
    v = make_view(path)
    v.add_line([(X0 + 0.5, Y0 - 0.75), (X0 + 1.5, Y0 - 0.75)], color="#0000ff")
    sheet = _sheet(v, 10)
    mid = tuple(int(q) for q in _at(sheet, 150, X0 + 1.0, Y0 - 0.5))[::-1]
    assert _near(_image(v, sheet)[mid], (100,) * 3)
    v.set_raster_opacity(0.4)
    assert _near(_image(v, sheet)[mid], (round(255 * 0.6 + 100 * 0.4),) * 3)
    v.set_raster_visible(False)
    img = _image(v, sheet)
    assert (img[mid] == 255).all()
    assert ((img[..., 2] > 200) & (img[..., 0] < 60)).any()  # the drawings stay


def _three_layers(v):
    v.add_polygon([(X0 + 0.5, Y0 - 0.5), (X0 + 0.9, Y0 - 0.5), (X0 + 0.9, Y0 - 0.9), (X0 + 0.5, Y0 - 0.9)], "US 1",
                  "#ff0000", layer="A")
    v.add_line([(X0 + 1.0, Y0 - 0.2), (X0 + 1.0, Y0 - 1.2)], "#00ff00", "linea", layer="B")
    v.add_point(X0 + 1.4, Y0 - 0.7, "#0000ff", "P", layer="C")


def test_layers_and_labels_off_stay_off(make_view, tmp_path):
    path = _write(tmp_path / "o.tif", _grey(400, 300), from_origin(X0, Y0, 0.005, 0.005))
    v = make_view(path)
    sheet = _sheet(v, 10)
    _three_layers(v)

    def seen():
        a = _image(v, sheet).astype(int)
        return [bool(((a[..., k] - np.delete(a, k, -1).max(-1)) > 150).any()) for k in range(3)]

    assert seen() == [True, True, True]
    v.set_layer_visible("B", False)
    assert seen() == [True, False, True]
    labelled = _image(v, sheet)
    v.set_layer_labels_visible("A", False)
    assert (labelled != _image(v, sheet)).any()
    for name in "ABC":
        v.set_layer_visible(name, False)
    assert (_image(v, sheet) == _image_without(v, sheet)).all()


def _image_without(v, sheet):
    v.clear_overlays()
    return _image(v, sheet)


def test_the_tools_of_the_view_are_not_printed(make_view, tmp_path):
    from PySide6.QtCore import QPointF
    from shapely.geometry import box

    path = _write(tmp_path / "o.tif", _grey(400, 300), from_origin(X0, Y0, 0.005, 0.005))
    v = make_view(path)
    _three_layers(v)
    v.layers["A"]["features"][0][2]["_unit"] = 0
    sheet = _sheet(v, 10)
    clean = _image(v, sheet)
    v.set_banner("ortofoto da rifare")
    v.set_mode("select")
    v.select_items([f[0] for n in "ABC" for f in v.layers[n]["features"]])
    v._show_snap(v.scene_pt(X0 + 1.2, Y0 - 0.4), "vertex")
    v._clicks = [v.scene_pt(X0 + 0.2, Y0 - 0.2)]
    v._update_rubber(QPointF(300, 200))
    v.show_sam_preview(box(X0 + 1, Y0 - 1, X0 + 1.2, Y0 - 0.8), [(X0 + 1.1, Y0 - 0.9, 1)])
    assert v.begin_vertex_edit(v.layers["A"]["features"][0][0])
    assert len(v.editing_items()) > 10
    assert (_image(v, sheet) == clean).all()


def test_the_rasters_of_other_chunks_are_under_the_drawings(make_view, tmp_path):
    path = _write(tmp_path / "o.tif", _grey(400, 300, 100), from_origin(X0, Y0, 0.005, 0.005))
    v = make_view(path)
    rgba = np.full((50, 50, 4), 255, np.uint8)
    rgba[..., :3] = (0, 200, 0)
    v.set_chunk_overlay(7, rgba, from_origin(X0 + 0.8, Y0 - 0.5, 0.01, 0.01), opacity=0.5)
    v.add_line([(X0 + 0.5, Y0 - 0.75), (X0 + 1.5, Y0 - 0.75)], color="#ff0000")
    sheet = _sheet(v, 10, centre=(X0 + 1.0, Y0 - 0.75))
    img = _image(v, sheet, 200)

    def at(x, y):
        c, r = _at(sheet, 200, X0 + x, Y0 - y)
        return img[int(r), int(c)]

    assert _near(at(1.0, 0.65), (50, 150, 50)) and _near(at(0.7, 0.65), (100,) * 3) and _near(at(1.0, 0.75), (255, 0, 0), 5)
    edge = (img[int(_at(sheet, 200, 0, Y0 - 0.65)[1])] - np.array([50, 150, 50]))
    c = np.nonzero((np.abs(edge.astype(int)) < 5).all(-1))[0]
    assert abs(c.min() - _at(sheet, 200, X0 + 0.8, 0)[0]) < 1.5 and abs(c.max() + 1 - _at(sheet, 200, X0 + 1.3, 0)[0]) < 1.5
    v.set_chunk_overlay_state(7, shown=False)
    assert _near(_image(v, sheet, 200)[int(_at(sheet, 200, 0, Y0 - 0.65)[1]), img.shape[1] // 2], (100,) * 3)


def test_classes_do_not_blend_into_other_classes(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui.image_views import ZONE_COLORS

    z = np.ones((40, 60), np.float32)
    z[:, 30:] = 3
    v = make_view(_write(tmp_path / "z.tif", z, from_origin(X0, Y0, 0.05, 0.05)), "zones")
    img = _image(v, _sheet(v, 10, centre=(X0 + 1.5, Y0 - 1.0)), 100)
    colours = {tuple(c) for c in np.unique(img.reshape(-1, 3), axis=0).tolist()}
    assert colours <= {ZONE_COLORS[0], ZONE_COLORS[2], (255, 255, 255)}


# ------------------------------------------------------------------------------------------------ sizes on paper
def _runs(line):
    e = np.diff(np.concatenate([[0], line.astype(int), [0]]))
    return list(zip(np.nonzero(e == 1)[0], np.nonzero(e == -1)[0]))


def _capitals(view):
    """The room of the letters HH at 18 points, bold, in pixels of a screen of 96 dpi, from where the text begins."""
    from PySide6.QtGui import QFont, QFontMetricsF

    font = QFont(view.font().family())
    font.setPixelSize(24)
    font.setWeight(QFont.Weight.Bold)
    return QFontMetricsF(font).tightBoundingRect("HH")


@pytest.mark.parametrize("dpi", [100, 300])
def test_pens_dots_and_labels_keep_their_size_on_paper(make_view, tmp_path, dpi):
    path = _write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005))
    v = make_view(path)
    v.add_line([(X0 + 0.6, Y0 - 0.4), (X0 + 1.4, Y0 - 0.4)], "#000000", width=2)
    v.add_line([(X0 + 0.6, Y0 - 0.5), (X0 + 1.4, Y0 - 0.5)], "#000000", width=4, dash=True)
    v.add_point(X0 + 0.7, Y0 - 0.7, "#000000")
    v.add_dots([(X0 + 1.0, Y0 - 0.7)], "#000000", size=8)
    v.add_point(X0 + 1.2, Y0 - 0.7, "#ff0000", "HH", layer="L")
    v.set_layer_label_style("L", {"size": 18.0, "bold": True, "color": "#0000ff"})
    sheet = _sheet(v, 10, centre=(X0 + 1.0, Y0 - 0.6))
    img = _image(v, sheet, dpi).astype(float)
    dark = (255 - img.mean(-1)) / 255
    px = 25.4 / 96  # mm of a pixel of the screen

    def col(x):
        return int(_at(sheet, dpi, X0 + x, 0)[0])

    def rows(y0, y1):
        return slice(int(_at(sheet, dpi, 0, Y0 - y0)[1]), int(_at(sheet, dpi, 0, Y0 - y1)[1]))

    assert _mm(dark[rows(0.35, 0.45), col(1.0)].sum(), dpi) == pytest.approx(2 * px, abs=0.02)
    r = int(_at(sheet, dpi, 0, Y0 - 0.5)[1])
    dashes = _runs(dark[r] > 0.5)
    starts = np.array([a for a, _b in dashes])
    assert _mm(np.diff(starts).mean(), dpi) == pytest.approx(6 * 4 * px, rel=0.03)  # a dash of 4 widths, a gap of 2
    disc = dark[rows(0.65, 0.75), col(0.67):col(0.73)].sum()
    assert _mm(math.sqrt(disc * 4 / math.pi), dpi) == pytest.approx(9 * px, abs=0.1)  # 10, half the white edge over it
    dot = dark[rows(0.65, 0.75), col(0.97):col(1.03)].sum()
    assert _mm(math.sqrt(dot * 4 / math.pi), dpi) == pytest.approx(8 * px, abs=0.1)
    blue = (img[..., 2] > 128) & (img[..., 0] < 128) & (img[..., 1] < 128)
    r = np.nonzero(blue.any(1))[0]
    # as high as the font of the system makes them at 24 pixels of a screen of 96 dpi, 18 points. On the Windows of the CI
    # there is no font: squares, of about the whole size
    assert _mm(r[-1] - r[0] + 1, dpi) == pytest.approx(_capitals(v).height() * px, rel=0.12)


@pytest.mark.parametrize("dpi", [100, 300])
def test_the_label_of_a_point_is_beside_its_dot(make_view, tmp_path, dpi):
    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    v.add_point(X0 + 1.0, Y0 - 0.7, "#ff0000", "HH", layer="L")
    v.set_layer_label_style("L", {"size": 18.0, "bold": True, "color": "#0000ff"})
    v.add_line([(X0 + 0.5, Y0 - 1.0), (X0 + 0.7, Y0 - 1.0)], "#00a000", "LL")
    sheet, label = _sheet(v, 10, centre=(X0 + 1.0, Y0 - 0.6)), v.layers["L"]["features"][0][1]
    at = label.pos()
    img = _image(v, sheet, dpi).astype(int)
    blue = (img[..., 2] > 128) & (img[..., 0] < 100) & (img[..., 1] < 100)
    first = _mm(np.nonzero(blue.any(0))[0][0] - _at(sheet, dpi, X0 + 1.0, 0)[0], dpi)
    px = 25.4 / 96
    assert first == pytest.approx(5 * px + 0.5 + _capitals(v).left() * px, abs=0.3)  # the radius, 0.5 mm, the side of the H
    assert label.pos() == at and label.transform().isIdentity()  # on the screen as it was


def test_a_label_without_room_at_the_right_is_at_the_left(make_view, tmp_path):
    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    v.add_point(X0 + 1.0, Y0 - 0.7, "#ff0000", "HH", layer="L")
    v.set_layer_label_style("L", {"size": 18.0, "bold": True, "color": "#0000ff"})
    wide = _sheet(v, 10, centre=(X0 + 1.0, Y0 - 0.6))
    half = (ps.window(wide).x1 - ps.window(wide).x0) / 2
    px = 25.4 / 96

    def columns(dot, side):
        """The blue columns, mm from the dot, when it is ``dot`` mm from the edge at that side."""
        x = X0 + 1.0 - side * (half - dot / 100)
        sheet = _sheet(v, 10, centre=(x, Y0 - 0.6))
        img = _image(v, sheet, 300).astype(int)
        blue = np.nonzero(((img[..., 2] > 128) & (img[..., 0] < 100) & (img[..., 1] < 100)).any(0))[0]
        return _mm(blue[[0, -1]] - _at(sheet, 300, X0 + 1.0, 0)[0], 300)

    first, last = columns(60.0, 1)
    whole = last - first
    assert first > 5 * px  # room at the right
    for dot in (2.0, 8.0):
        first, last = columns(dot, 1)
        assert last < -5 * px - 0.3 and last - first == pytest.approx(whole, abs=0.2)
    assert columns(2.0, -1)[0] > 5 * px  # at the left edge it stays at the right
    v.layers["L"]["features"][0][1].setText("H" * 200)  # longer than both sides: where more of it shows
    assert columns(30.0, 1)[1] < 0 < columns(30.0, -1)[0]


def test_a_pale_label_on_the_white_paper_is_outlined(make_view, tmp_path):
    path = _write(tmp_path / "o.tif", _grey(400, 300, 90), from_origin(X0, Y0, 0.005, 0.005))
    v = make_view(path)
    v.add_polygon([(X0 + 0.5, Y0 - 0.5), (X0 + 1.5, Y0 - 0.5), (X0 + 1.5, Y0 - 1.1), (X0 + 0.5, Y0 - 1.1)], "US 12", "#ffffff",
                  fill_alpha=0)
    sheet = _sheet(v, 10)
    assert _image(v, sheet).min() == 90  # on the raster as it is on screen
    v.set_raster_visible(False)
    assert _image(v, sheet).min() < 80
    rgba = np.dstack([_grey(400, 300, 90), np.full((300, 400), 255, np.uint8)])
    rgba[90:230, 90:310, 3] = 0  # a hole of the raster, all around the unit
    v.load(_write(tmp_path / "h.tif", rgba, from_origin(X0, Y0, 0.005, 0.005)), "ortho")
    v.add_polygon([(X0 + 0.5, Y0 - 0.5), (X0 + 1.5, Y0 - 0.5), (X0 + 1.5, Y0 - 1.1), (X0 + 0.5, Y0 - 1.1)], "US 12", "#ffffff",
                  fill_alpha=0)
    assert _image(v, sheet).min() < 80
    assert _near(_image(v, sheet, strip=37), _image(v, sheet, strip=2000), 8)


# ------------------------------------------------------------------------------------------------ strips
def _busy(tmp_path, make_view, kind):
    rng = np.random.default_rng(3)
    if kind == "ortho":
        small = rng.integers(0, 255, (150, 200, 3), np.uint8)
        data = np.repeat(np.repeat(small, 10, 0), 10, 1)
    else:
        yy, xx = np.mgrid[0:1500, 0:2000]
        data = (np.sin(xx / 40) * np.cos(yy / 33) * 0.3 + rng.random((1500, 2000)) * 0.004).astype(np.float32)
        data[(xx - 900) ** 2 + (yy - 700) ** 2 < 200 ** 2] = -9999
    path = _write(tmp_path / f"{kind}.tif", data, from_origin(X0, Y0, 0.00113, 0.00113),
                  nodata=None if kind == "ortho" else -9999, overviews=(2, 4, 8))
    v = make_view(path, kind, max_side=300)
    xy = rng.random((60, 2)) * [2.2, 1.6] + [X0, Y0 - 1.6]
    v.add_line(xy[:30], "#ff0000", dash=True)
    v.add_line(xy[30:], "#00ff00", width=1.0)
    v.add_segments(np.stack([xy[:30], xy[30:]], 1))
    v.add_polygon(xy[:9], "Unità", "#ffff00")
    for k in range(40):
        v.add_point(X0 + 0.04 * k, Y0 - 0.037 * k, "#00ffff", f"quota {k}", layer="Q")
    v.set_layer_label_style("Q", {"halo": True})
    rgba = np.repeat(np.repeat(rng.integers(0, 255, (30, 40, 4), np.uint8), 8, 0), 8, 1)
    v.set_chunk_overlay(1, rgba, from_origin(X0 + 0.3, Y0 - 0.2, 0.0041, 0.0041) * Affine.rotation(7))
    return v


@pytest.mark.parametrize("kind", ["ortho", "dem"])
@pytest.mark.parametrize("dpi", [40, 96, 200])
def test_strips_have_no_seams(make_view, tmp_path, kind, dpi):
    v = _busy(tmp_path, make_view, kind)
    sheet = _sheet(v, 10)
    h = ps.pixels(sheet, dpi)[1]
    whole = _image(v, sheet, dpi, strip=h).astype(int)
    assert len(np.unique(whole.reshape(-1, 3), axis=0)) > 100
    for strip in (64, 101):
        diff = np.abs(_image(v, sheet, dpi, strip=strip) - whole)
        assert diff.max() <= 12 and (diff > 2).mean() < 0.001  # the rounding of smoothed edges


def test_strips_are_made_one_at_a_time(make_view, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_write(tmp_path / "o.tif", _grey(800, 600), from_origin(X0, Y0, 0.002, 0.002)))
    reads = []
    real = v.read_raster
    monkeypatch.setattr(v, "read_raster", lambda w, *a, **k: reads.append(w) or real(w, *a, **k), raising=False)
    src = vp.plan_source(v, _sheet(v, 5), 150, strip=100)
    assert not reads
    top, a = next(iter(src))
    assert top == 0 and len(a) == 100
    first = len(reads)
    assert first
    next(src)
    assert len(reads) > first
    src.close()


# ------------------------------------------------------------------------------------------------ the view after
def _state(v):
    items = [(id(it), it.isVisible(), it.opacity(), it.zValue(), it.pos().toTuple(), it.scale()) for it in v.scene().items()]
    return (items, [id(it) for it in v.selection], v.transform(), v.horizontalScrollBar().value(), v.mode,
            v.verticalScrollBar().value(), v._detail_gen, v._detail_key, v.sceneRect(), v.raster_visible, v.raster_opacity,
            {k: (x["visible"], x["labels_visible"], len(x["features"])) for k, x in v.layers.items()}, v.size().toTuple(),
            v.layers["A"]["features"][0][0].pen().widthF(), v.layers["A"]["features"][0][1].font().toString())


def _ready(make_view, tmp_path):
    v = make_view(_write(tmp_path / "o.tif", _grey(1600, 1200), from_origin(X0, Y0, 0.00125, 0.00125), overviews=(2, 4)),
                  max_side=400)
    _three_layers(v)
    v.set_mode("select")
    v.select_items([v.layers["A"]["features"][0][0]])
    v.scale(5, 5)
    v._detail_timer.stop()
    v.update_detail(wait=True)
    return v


def test_the_view_is_the_same_after(make_view, tmp_path, monkeypatch):
    v = _ready(make_view, tmp_path)
    sheet = _sheet(v, 10)
    seen = []
    for signal in (v.layers_changed, v.raster_loaded, v.selection_changed, v.labels_changed):
        signal.connect(lambda *_a: seen.append(1))
    before = _state(v)
    assert (_image(v, sheet) < 250).any()
    assert _state(v) == before
    with pytest.raises(RuntimeError, match="disk"):
        monkeypatch.setattr(v, "read_raster", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("disk")), raising=False)
        _image(v, sheet)
    assert _state(v) == before and not seen


def test_cancelled_halfway_nothing_is_left(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = _ready(make_view, tmp_path)
    sheet = _sheet(v, 10)
    before = _state(v)
    steps = []

    def callback(f, _text):
        steps.append(f)
        if f > 0.3:
            progress.cancel()

    progress = Progress(callback)
    with pytest.raises(Cancelled):
        ps.write([sheet], [vp.plan_source(v, sheet, 150, strip=64)], tmp_path / "out" / "a.pdf", 150, progress)
    assert len(steps) > 2 and not (tmp_path / "out").exists()
    assert _state(v) == before
    progress = Progress(None)  # its own, without write()
    got = []
    with pytest.raises(Cancelled):
        for s in vp.plan_source(v, sheet, 150, progress=progress, strip=64):
            got.append(s)
            if len(got) == 2:
                progress.cancel()
    assert len(got) == 2 and _state(v) == before


def test_a_view_that_changes_meanwhile_stops_the_print(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = _ready(make_view, tmp_path)
    path = v.path
    for change in (lambda: v.remove_layer("A"), lambda: v.load(path, "ortho")):
        src = vp.plan_source(v, _sheet(v, 10), 150, strip=64)
        next(src)
        change()
        with pytest.raises(RuntimeError):
            list(src)


# ------------------------------------------------------------------------------------------------ what the window asks
def test_what_is_shown_now(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300), from_origin(X0, Y0, 0.005, 0.005)), title="Saggio A")
    s = vp.shown(v)
    assert (s.kind, s.title, s.transform, s.north, s.crs_known) == ("plan", "Saggio A", None, 0.0, True)
    assert "32633" in s.crs and "UTM" in s.crs and s.resolution == pytest.approx(0.005)
    assert s.paper_dpi(100) == pytest.approx(508)
    assert (s.window.x0, s.window.y0, s.window.x1, s.window.y1) == pytest.approx((X0, Y0 - 1.5, X0 + 2, Y0), abs=1e-6)
    assert s.centre == pytest.approx((X0 + 1, Y0 - 0.75))
    p = v.scene_pt(X0 + 0.5, Y0 - 0.5)
    v.fitInView(p.x() - 20, p.y() - 20, 40, 40)
    s = vp.shown(v)
    assert s.centre == pytest.approx((X0 + 0.5, Y0 - 0.5), abs=0.01) and s.window.y1 - s.window.y0 < 0.25


def test_a_local_survey_has_no_north(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300), from_origin(0, 1.5, 0.005, 0.005), crs=None))
    s = vp.shown(v)
    assert s.north is None and not s.crs_known and s.crs == ""
    assert vp.shown(v, crs="LOCAL").north is None
    s = vp.shown(v, crs=UTM)  # the system of the chunk, when the file has none
    assert s.north == 0.0 and s.crs_known


def test_nothing_shown_and_an_empty_frame(make_view):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view()
    assert vp.shown(v) is None
    v.show_frame((0, 0, 10, 8), 0.05, "un avviso")
    v.add_line([(1, 4), (9, 4)], "#ff0000")
    s = vp.shown(v)
    assert s.north is None and s.resolution is None and s.title == ""
    img = _image(v, _sheet(v, 50), 100)
    assert ((img[..., 1] < 100) & (img[..., 0] > 200)).any()
    assert (np.ptp(img.astype(int), axis=-1) > 0).sum() == (img != 255).any(-1).sum()  # neither the notice nor the frame


def test_an_elevation_with_drawings(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    path = _write(tmp_path / "e.tif", _grey(1000, 300), from_origin(-1.0, 103.0, 0.005, 0.005), crs=UTM)
    v = make_view(path, title="Prospetto «Muro»")
    v.add_polygon([(1, 102), (2, 102), (2, 102.5), (1, 102.5)], "USM 4", "#ff0000", fill_alpha=255)
    entry = {"id": "e1", "name": "Muro", "v_is_height": True}
    s = vp.shown(v, elevation=entry)
    assert (s.kind, s.north, s.transform, s.heights) == ("elevation", None, None, True)
    assert not vp.shown(v, elevation={**entry, "v_is_height": False}).heights
    sheet = _sheet(v, 20, elevation=entry)
    img = _image(v, sheet, 200)
    red = (img[..., 0] > 200) & (img[..., 1] < 60)
    r, c = np.nonzero(red)
    (c0, r0), (c1, r1) = _at(sheet, 200, 1, 102.5), _at(sheet, 200, 2, 102)
    pen = 200 / 96
    for got, at in ((c.min(), c0 - pen), (c.max() + 1, c1 + pen), (r.min(), r0 - pen), (r.max() + 1, r1 + pen)):
        assert abs(got - at) <= 1.5
    ps.write([sheet], [vp.plan_source(v, sheet, 100)], tmp_path / "e.pdf", 100)


def test_the_painter_of_a_plugin_item_gets_its_pens_on_paper(make_view, tmp_path):
    from PySide6.QtCore import QLineF, QRectF
    from PySide6.QtGui import QColor, QPen
    from PySide6.QtWidgets import QGraphicsItem

    class Item(QGraphicsItem):
        def boundingRect(self):
            return QRectF(0, 0, 400, 300)

        def paint(self, painter, _option, _widget=None):
            pen = QPen(QColor("black"), 3)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawLine(QLineF(50, 150, 350, 150))

    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    item = Item()
    v.scene().addItem(item)
    img = _image(v, _sheet(v, 10), 300)
    line = (255 - img[:, img.shape[1] // 2].mean(-1)).sum() / 255
    assert _mm(line, 300) == pytest.approx(3 * 25.4 / 96, abs=0.02)
    pen = QPen(QColor("black"), 2)
    pen.setCosmetic(True)
    v.scene().addLine(QLineF(50, 100, 350, 100), pen)  # one of Qt's own, added without a layer
    img = _image(v, _sheet(v, 10), 300)
    line = (255 - img[:, img.shape[1] // 2].mean(-1)).sum() / 255
    assert _mm(line, 300) == pytest.approx(5 * 25.4 / 96, abs=0.03)


def test_a_dead_file_and_a_changed_one_are_said(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    path = _write(tmp_path / "o.tif", _grey(400, 300), from_origin(X0, Y0, 0.005, 0.005))
    v = make_view(path)
    sheet = _sheet(v, 10)
    _write(path, _grey(200, 300), from_origin(X0, Y0, 0.005, 0.005))
    with pytest.raises(ValueError):
        vp.plan_source(v, sheet, 100)
    path.unlink()
    with pytest.raises(ValueError):
        vp.plan_source(v, sheet, 100)


@pytest.mark.parametrize("crs, bounds, metres", [("EPSG:2263", (2_000_000.0, 700_000.0, 2_000_020.0, 700_010.0), 10 * 1200 / 3937),
                                                 ("EPSG:4326", (12.0, 43.0, 12.0 + 2e-4, 43.0 + 1e-4), None), (UTM, (X0, Y0, X0 + 20, Y0 + 10), 10)])
def test_an_empty_frame_takes_the_units_of_its_system(make_view, crs, bounds, metres):
    from pyproj import Geod

    from pyarchinit_photogrammetry.gui import view_prints as vp

    x0, y0, x1, y1 = bounds
    v = make_view()
    v.show_frame(bounds, (x1 - x0) / 400)
    y = (y0 + y1) / 2
    v.add_line([(x0 + 0.25 * (x1 - x0), y), (x0 + 0.75 * (x1 - x0), y)], "#000000", width=2.0)
    s = vp.shown(v, crs=crs)
    assert s.north == 0 and s.crs_known and crs[5:] in s.crs
    sheet = _sheet(v, 100, crs=crs)
    img = _image(v, sheet, 400, crs=crs)
    if metres is None:
        metres = Geod(ellps="WGS84").inv(x0, y, (x0 + x1) / 2, y)[2]
    wide = _mm((img < 128).all(-1).any(0).sum(), 400) - 2 * 25.4 / 96  # the line has square ends
    assert wide == pytest.approx(metres * 10, abs=0.2)


@pytest.mark.parametrize("crs", ["EPSG:2263", "EPSG:4326", "EPSG:3857"])
def test_an_elevation_not_in_metres_is_refused(make_view, tmp_path, crs):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_write(tmp_path / "e.tif", _grey(1000, 300), from_origin(-1.0, 103.0, 0.005, 0.005), crs=None))
    place = [1_400_000.0, 5_300_000.0, 100.0]
    entry = {"id": "e1", "v_is_height": True, "crs": crs, "frame": {"kind": "plane", "origin": place}}
    s = vp.shown(v, elevation=entry)
    assert crs[5:] in s.refused and ("metri" in s.refused or "metres" in s.refused)
    sheet = _sheet(v, 20, elevation=entry)
    with pytest.raises(ValueError) as e:
        vp.plan_source(v, sheet, 50, elevation=entry)
    assert str(e.value) == s.refused
    if crs != "EPSG:3857":  # its unit is enough, without the entry
        with pytest.raises(ValueError):
            vp.plan_source(v, sheet, 50, crs=crs)
    for fine in (None, "LOCAL", UTM):
        assert vp.shown(v, elevation={**entry, "crs": fine, "frame": {"origin": [X0, Y0, 0]}}).refused == ""
    assert vp.shown(v, crs="EPSG:2263", elevation={"id": "e1"}).refused  # an entry of an old project: the chunk's


def test_many_labels_read_the_raster_once(make_view, tmp_path, monkeypatch):
    rgba = np.dstack([_grey(400, 300, 90), np.full((300, 400), 255, np.uint8)])
    rgba[:, 200:, 3] = 0
    v = make_view(_write(tmp_path / "o.tif", rgba, from_origin(X0, Y0, 0.005, 0.005)))
    reads = []
    real = v.read_raster
    monkeypatch.setattr(v, "read_raster", lambda w, *a, **k: reads.append(w) or real(w, *a, **k))
    sheet = _sheet(v, 10)
    _image(v, sheet, 100)
    alone = len(reads)
    for k in range(60):
        v.add_point(X0 + 0.3 + (k % 2) * 1.2, Y0 - 0.02 * k, "#ffffff", "US", layer="L")
    del reads[:]
    img = _image(v, sheet, 100)
    assert len(reads) <= alone + 8
    half = int(_at(sheet, 100, X0 + 1.0, 0)[0])
    assert img[:, :half].min() >= 85 and img[:, half + 2:].min() < 80  # outlined on the hole, as it is on the raster


def _gaps(row):
    return np.diff(np.nonzero(np.diff((row > 128).astype(int)) == 1)[0])


def test_a_very_long_dashed_line_stays_dashed_at_its_phase(make_view, tmp_path):
    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    period = 6 * 2 * 25.4 / 96 / 1000 * 10  # metres on the ground at 1:10
    far, near = round(60_000 / period) * period, 100 * period
    y = Y0 - 0.7
    v.add_line([(X0 + 0.1, y), (X0 + 3, y)], "#000000", width=2, dash=True)
    v.add_line([(X0 + 0.1 - near, y - 0.1), (X0 + far, y - 0.1)], "#000000", width=2, dash=True)
    v.add_line([(X0 + 0.1 - far, y - 0.2), (X0 + 0.1 - far / 2, y + 9.0), (X0 + 0.1 - far / 2, y - 0.2), (X0 + 9, y - 0.2)], "#000000",
               width=2, dash=True)
    sheet = _sheet(v, 10, centre=(X0 + 1.0, Y0 - 0.75))
    img = _image(v, sheet, 300)[..., 0]
    rows = [img[int(_at(sheet, 300, 0, y - d)[1])] for d in (0, 0.1, 0.2)]
    c = int(_at(sheet, 300, X0 + 0.15, 0)[0])
    want = 6 * 2 * 300 / 96
    for row in rows:
        assert np.abs(_gaps(row[c:]) - want).max() <= 1.5
    assert (np.abs(rows[0][c:].astype(int) - rows[1][c:]) > 128).mean() < 0.05  # it began whole periods before
    assert (np.abs(_image(v, sheet, 300, strip=97)[..., 0].astype(int) - img) <= 12).all()


def test_a_long_zigzag_of_dashes_inside_the_page(make_view, tmp_path):
    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    t = np.linspace(0, 1, 4001)
    v.add_line(np.column_stack([X0 + 1 + 0.9 * np.where(np.arange(4001) % 2, 1, -1), Y0 - 0.05 - 1.3 * t]), "#000000", width=1, dash=True)
    dashed = (_image(v, _sheet(v, 10), 200)[..., 0] < 200).mean()
    assert 0.1 < dashed < 0.9  # 450,000 dashes: drawn in one go they came out as a solid line


@pytest.mark.parametrize("what", ["line", "unit", "segments"])
def test_geometry_outside_the_page_costs_nothing(make_view, tmp_path, what):
    import time

    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    rng = np.random.default_rng(0)
    xy = rng.random((200_000, 2)) * 500 + [X0 + 50, Y0 + 50]
    sheet = _sheet(v, 10)
    empty = _image(v, sheet, 200, strip=64)
    xy[0] = X0 + 0.5, Y0 - 0.5
    xy[-1] = X0 + 1.5, Y0 - 0.5
    xy[1], xy[-2] = (X0 + 0.5, Y0 - 1.0), (X0 + 1.5, Y0 - 1.0)  # a part on the page
    if what == "line":
        v.add_line(xy, "#ff0000")
    elif what == "unit":
        v.add_polygon(xy, "", "#ff0000", fill_alpha=0)
    else:
        v.add_segments(np.stack([xy[::2], xy[1::2]], 1), "#ff0000", width=2.0)
    t = time.perf_counter()
    img = _image(v, sheet, 200, strip=64)
    assert time.perf_counter() - t < 6.0
    x, y = _at(sheet, 200, X0 + 0.5, Y0 - 0.75)
    assert _near(img[int(y), int(x)], (255, 0, 0), 60) and (img != empty).any()


def test_a_cut_line_is_the_line(make_view, tmp_path):
    """The stroke of a path of many vertices, cut to each strip, is the one Qt makes of it whole."""
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    a = np.linspace(0, 40, 3000)
    xy = np.column_stack([X0 + 1 + a / 30 * np.cos(a), Y0 - 0.75 + a / 30 * np.sin(a)])
    v.add_line(xy, "#ff0000")
    v.add_polygon(xy[::3] + [0.01, 0.0], "", "#0000ff", fill_alpha=40)
    sheet = _sheet(v, 10)
    cut = _image(v, sheet, 200, strip=90).astype(int)
    many, vp.MANY = vp.MANY, 10**9
    try:
        whole = _image(v, sheet, 200, strip=3000).astype(int)
    finally:
        vp.MANY = many
    diff = np.abs(cut - whole).max(-1)
    assert diff.max() <= 40 and (diff > 12).mean() < 1e-4


def test_a_large_overlay_is_cut_to_the_page(make_view, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    yy, xx = np.mgrid[0:3000, 0:3000]
    rgba = np.dstack([xx % 251, yy % 241, (xx + yy) % 256, np.full_like(xx, 255)]).astype(np.uint8)
    v.set_chunk_overlay(1, rgba, from_origin(X0 - 10, Y0 + 10, 0.01, 0.01), opacity=1.0)
    sizes = []
    real = vp._pixmap_rgba
    monkeypatch.setattr(vp, "_pixmap_rgba", lambda *a: sizes.append(real(*a)) or sizes[-1])
    sheet = _sheet(v, 5, centre=(X0 + 1, Y0 - 0.75))
    img = _image(v, sheet, 127)  # two pixels of the overlay... a centimetre is 10 pixels
    assert len(sizes) == 1 and sizes[0].size < rgba.size / 50
    for x, y in ((0.505, 0.505), (1.205, 0.905)):
        c, r = _at(sheet, 127, X0 + x, Y0 - y)
        assert _near(img[int(r), int(c)], rgba[int((y + 10) / 0.01), int((x + 10) / 0.01), :3], 12)


@pytest.mark.parametrize("crs, it, en", [
    ("EPSG:32633+3855", "EGM2008 (EPSG:3855)", "EGM2008 (EPSG:3855)"), ("EPSG:32633", "", ""), (None, "", ""), ("LOCAL", "", ""),
    ("EPSG:4979", "sopra l'ellissoide WGS 84", "above the ellipsoid WGS 84"), ("not a system", "", "")])
def test_heights_are_named_only_when_they_are_known(make_view, crs, it, en):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view()
    v.show_frame((12.0, 43.0, 12.001, 43.001) if crs == "EPSG:4979" else (X0, Y0, X0 + 20, Y0 + 10), 1e-5 if crs == "EPSG:4979" else 0.05)
    s = vp.shown(v, crs=crs)
    assert (s.heights_text("it"), s.heights_text("en")) == (it, en)
    if crs != "EPSG:4979":
        assert vp.shown(v, crs=crs, elevation={"id": "e", "v_is_height": True}).heights_text("it") == it
        assert vp.shown(v, crs=crs, elevation={"id": "e", "v_is_height": False}).heights_text("it") == ""


def _values(make_view, tmp_path, kind, z=None, crs=UTM, **attrs):
    if z is None:
        z = np.add.outer(np.zeros(60), np.linspace(100.0, 104.0, 80))
    path = tmp_path / f"{kind}.tif"
    with rasterio.open(path, "w", driver="GTiff", height=z.shape[0], width=z.shape[1], count=1, dtype="float32", crs=crs,
                       transform=from_origin(X0, Y0, 0.05, 0.05), nodata=float("nan")) as dst:
        dst.write(z.astype(np.float32), 1)
    v = make_view()
    for k, a in attrs.items():
        setattr(v, k, a)
    v.load(path, kind)
    return v


RAMPS = [("dem", "Quota", "Elevation", "m"), ("diff", "Differenza di quota", "Height difference", "m"),
         ("sigma", "Precisione del DEM (σ)", "Precision of the DEM (σ)", "m"), ("slope", "Pendenza", "Slope", "°"),
         ("index", "Indice «index»", "Index «index»", ""), ("calc", "Calcolatore raster «calc»", "Raster calculator «calc»", ""),
         ("thermal", "Temperatura", "Temperature", "°C"),
         ("thermal_anomaly", "Scarto di temperatura", "Temperature deviation", "°C"), ("svf", "Sky-view factor", "Sky-view factor", ""),
         ("openness_pos", "Openness positiva", "Positive openness", "°"), ("slrm", "Rilievo locale (SLRM)", "Local relief (SLRM)", "m")]


@pytest.mark.parametrize("kind, it, en, unit", RAMPS)
def test_a_raster_of_values_has_the_legend_of_the_view(make_view, tmp_path, kind, it, en, unit):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    z = np.add.outer(np.zeros(60), np.linspace(*{"svf": (0.2, 0.9), "openness_pos": (60, 110), "index": (-0.2, 0.8)}.get(kind, (0, 40)), 80))
    v = _values(make_view, tmp_path, kind, z)
    sheet = _sheet(v, 20)
    lg = sheet.legend
    assert lg == vp.shown(v).legend and sheet.show_legend
    assert lg.name == (it, en) and lg.unit == unit and lg.low < lg.high and lg.heights == (kind == "dem") and not lg.labels
    # the colours are those of the image, at the values they stand for
    img = _image(v, sheet, 120)
    cols = np.array([[int(c[k:k + 2], 16) for k in (1, 3, 5)] for c in lg.colours])
    for c in (20, 40, 60):
        x, y = _at(sheet, 120, X0 + (c + 0.5) * 0.05, Y0 - 1.5)
        t = (z[0, c] - lg.low) / (lg.high - lg.low) * (len(cols) - 1)
        want = [np.interp(t, np.arange(len(cols)), cols[:, k]) for k in range(3)]
        if kind != "dem":  # shaded there
            assert _near(img[int(y), int(x)], want, 8)


def test_classes_have_their_patches(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp
    from pyarchinit_photogrammetry.gui.image_views import ZONE_COLORS

    v = _values(make_view, tmp_path, "zones", np.repeat(np.arange(0, 4), 20)[None].repeat(60, 0).astype(float))
    lg = vp.shown(v).legend
    assert lg.name == ("Zone «zones»", "Zones «zones»") and lg.labels == (("Zona 1", "Zone 1"), ("Zona 2", "Zone 2"), ("Zona 3", "Zone 3"))
    assert lg.colours == tuple("#%02x%02x%02x" % c for c in ZONE_COLORS[:3])
    assert vp.shown(v, classes=["basso", "medio", "alto"]).legend.labels == ("basso", "medio", "alto")
    lg = vp.shown(_values(make_view, tmp_path, "aspect", np.full((60, 80), 45.0))).legend
    assert [a for a, _b in lg.labels] == ["N", "NE", "E", "SE", "S", "SO", "O", "NO", "piano"] and lg.labels[5][1] == "SW"
    lg = vp.shown(_values(make_view, tmp_path, "coverage", np.full((60, 80), 4.0))).legend
    assert lg.labels == ("0", "1", "2", "3–4", "5–8", "≥ 9")


def test_no_legend_without_values(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300), from_origin(X0, Y0, 0.005, 0.005)))
    assert vp.shown(v).legend is None
    assert vp.shown(_values(make_view, tmp_path, "multi_hillshade", np.random.default_rng(0).random((60, 80)))).legend is None
    v = _values(make_view, tmp_path, "dem")
    v.set_raster_opacity(0.5)  # paler on the paper, and in the legend
    full = vp.shown(_values(make_view, tmp_path, "dem")).legend
    assert int(vp.shown(v).legend.colours[0][1:3], 16) == pytest.approx((int(full.colours[0][1:3], 16) + 255) / 2, abs=1)
    v.set_raster_visible(False)
    assert vp.shown(v).legend is None


def test_heights_in_feet_say_so(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    assert vp.shown(_values(make_view, tmp_path, "dem", crs="EPSG:2263")).legend.unit == "ft"
    assert vp.shown(_values(make_view, tmp_path, "slope", crs="EPSG:2263")).legend.unit == "°"


def test_a_legend_of_other_colours_is_refused(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = _values(make_view, tmp_path, "index", np.add.outer(np.zeros(60), np.linspace(-0.2, 0.8, 80)))
    sheet = _sheet(v, 20)
    v.palette = "viridis" if v.palette != "viridis" else "magma"
    v.load(v.path, "index")
    with pytest.raises(ValueError):
        vp.plan_source(v, sheet, 50)
    _image(v, dataclasses.replace(sheet, show_legend=False), 50)
    _image(v, dataclasses.replace(sheet, legend=dataclasses.replace(vp.shown(v).legend, name="NDVI")), 50)  # a name is free


def test_the_legend_of_a_formula_may_hold_heights(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = _values(make_view, tmp_path, "calc", np.add.outer(np.zeros(60), np.linspace(2481.0, 2489.0, 80)))
    assert vp.shown(v).legend.maybe_heights and not vp.shown(v).legend.heights
    assert not vp.shown(_values(make_view, tmp_path, "slope")).legend.maybe_heights

    def texts(**kw):
        return " ".join(i.text for i in ps.layout(_sheet(v, 20, language="it", **kw)).items if isinstance(i, ps.Text))

    assert "248" in texts()
    hidden = texts(show_coordinates=False)
    assert "248" not in hidden and "dal limite inferiore" in hidden and "Calcolatore raster" in hidden


def test_hidden_coordinates_take_the_heights_out_of_the_labels(make_view, tmp_path):
    from pyarchinit_photogrammetry.gui import view_prints as vp

    v = make_view(_write(tmp_path / "o.tif", _grey(400, 300, 255), from_origin(X0, Y0, 0.005, 0.005)))
    v.add_point(X0 + 0.3, Y0 - 0.3, "#ff0000", "US 12", layer="Testi", attrs={"quota_q": 248.13})
    v.add_point(X0 + 0.3, Y0 - 0.6, "#ff0000", "12", layer="Marker", attrs={"z": 12.0})  # a number for a name
    v.add_point(X0 + 0.3, Y0 - 0.9, "#ff0000", "3,50", layer="Testi", attrs={})  # a length the user wrote
    assert not vp.shown(v).height_labels
    sheet = _sheet(v, 10, grid=False)  # no room for the values at the edges: the same window
    hidden = dataclasses.replace(sheet, show_coordinates=False)
    assert (_image(v, sheet) == _image(v, hidden)).all()
    v.add_point(X0 + 1.2, Y0 - 0.3, "#0000ff", "248.13", layer="Quote", attrs={"quota_q": 248.1299})
    v.add_line([(X0 + 1.0, Y0 - 0.9), (X0 + 1.6, Y0 - 0.9)], "#0000ff", "248,5 m", layer="Curve", attrs={"quota": 248.5})
    assert vp.shown(v).height_labels
    full, bare = _image(v, sheet), _image(v, hidden)
    off = (full != bare).any(-1)
    assert off.any()
    c, r = _at(sheet, 150, X0 + 1.2, Y0 - 0.3)
    assert (bare[int(r), int(c)] != 255).any() and not off[int(r) - 2:int(r) + 3, int(c) - 2:int(c) + 3].any()  # the point
    c, r = _at(sheet, 150, X0 + 1.02, Y0 - 0.9)
    assert (bare[int(r) - 3:int(r) + 4, int(c)] < 200).any()  # the line
    left = int(_at(sheet, 150, X0 + 0.95, Y0)[0])
    assert not off[:, :left].any()  # the texts of the user
    only = off[:, left:]
    assert (bare[:, left:][only] < 200).mean() < 0.02  # the paper, but for the edge of the point
    v.set_layer_labels_visible("Quote", False)
    v.set_layer_labels_visible("Curve", False)
    assert not vp.shown(v).height_labels
