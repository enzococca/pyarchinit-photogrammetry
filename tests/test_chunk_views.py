"""Several chunks seen together: the points of a chunk placed in the system of another, their distances to its surface
(the overlap after *Allinea chunk*), and the 3D and 2D views that show them before and after the alignment."""
from __future__ import annotations

import os

import numpy as np
import pytest

import pyarchinit_photogrammetry as ppg
from pyarchinit_photogrammetry.core import geometry
from pyarchinit_photogrammetry.core.pointcloud import PointCloud
from pyarchinit_photogrammetry.engine import chunks as chunks_mod

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

MARKS = np.array([[0.2, 0.2], [3.8, 0.4], [3.6, 2.7], [0.5, 2.8]])  # four markers on the trench


def surface(x, y):
    """A trench floor with a bank: shape enough for a normal and a distance, in metres."""
    return 0.15 * np.sin(x * 1.3) + 0.1 * np.cos(y * 1.7) - 0.3 * (x > 2.0)


def _cloud(n, seed, x0=0.0, x1=4.0):
    rng = np.random.default_rng(seed)
    x, y = rng.uniform(x0, x1, n), rng.uniform(0.0, 3.0, n)
    xyz = np.column_stack([x, y, surface(x, y)])
    rgb = np.column_stack([(x * 60) % 256, (y * 80) % 256, np.full(n, 120)]).astype(np.uint8)
    return xyz, rgb


def make_project(path, shift=(0.0, 0.0, 0.03), n=30_000):
    """Three chunks of the same trench: A the reference; B an aligned copy (the same surface, other points); C the
    same as B but shifted by ``shift`` through its transform (a chunk not aligned yet). Markers M1-M4 in each, at the
    true positions of their internal frame."""
    doc = ppg.Document()
    doc.save(path)
    for label, seed, move in (("A", 1, None), ("B", 2, None), ("C", 3, shift)):
        ch = doc.add_chunk(label)
        xyz, rgb = _cloud(n, seed)
        ch.point_cloud = PointCloud(xyz, rgb)
        ch.meta["metric"] = True  # a local frame in metres
        for i, (x, y) in enumerate(MARKS):
            ch.add_marker(f"M{i + 1}", position=np.array([x, y, surface(x, y)]))
        if move is not None:
            T = geometry.identity()
            T[:3, 3] = move
            ch.transform = T
    doc.chunk = doc.chunks[0]
    doc.save()
    return doc


@pytest.fixture
def three(tmp_path):
    return make_project(tmp_path / "tre.ppg")


def test_preview_points_are_a_stride_of_the_file(three):
    a = three.chunks[0]
    xyz, rgb, what = chunks_mod.preview_points(a, 1000)
    assert what == "point_cloud" and 1000 >= len(xyz) >= 900 and rgb.shape == (len(xyz), 3)
    whole = a.point_cloud.xyz
    np.testing.assert_allclose(xyz[1], whole[-(-len(whole) // 1000)])  # every so many points of the file
    empty = three.add_chunk("vuoto")
    with pytest.raises(ValueError):
        chunks_mod.preview_points(empty)


def test_distances_near_zero_for_an_aligned_copy_and_the_shift_for_a_shifted_one(three):
    a, b, c = three.chunks
    surf = chunks_mod.DistanceSurface(a)
    rb = chunks_mod.cloud_distances(a, b, surface=surf)
    rc = chunks_mod.cloud_distances(a, c, surface=surf)
    assert rb["placed"] and rb["what"] == "point_cloud"
    assert abs(rb["median"]) < 0.002 and rb["nmad"] < 0.004 and rb["overlap"] > 0.9
    assert rc["median"] == pytest.approx(0.03, abs=0.003)  # up: the normals turn upwards
    assert rc["overlap"] < 0.3  # 3 cm is more than three spacings of 30 000 points on 12 m2
    # by key or label through the project, the default threshold three spacings
    r = chunks_mod.cloud_distances("A", "C", doc=three, threshold=0.05)
    assert r["threshold"] == 0.05 and r["overlap"] > 0.9


def test_a_point_beyond_the_edge_is_far(tmp_path):
    doc = ppg.Document()
    doc.save(tmp_path / "bordo.ppg")
    a, b = doc.add_chunk("A"), doc.add_chunk("B")
    a.point_cloud = PointCloud(_cloud(20_000, 1, 0.0, 2.0)[0])
    b.point_cloud = PointCloud(_cloud(20_000, 2, 3.0, 4.0)[0])  # the same surface, a metre beyond A
    r = chunks_mod.cloud_distances(a, b)
    assert r["covered"] == 0.0 and r["overlap"] == 0.0 and r["median"] is None


def test_chunks_in_other_systems(tmp_path):
    doc = ppg.Document()
    doc.save(tmp_path / "sistemi.ppg")
    a, b, c = doc.add_chunk("A"), doc.add_chunk("B"), doc.add_chunk("C")
    for ch in (a, b, c):
        ch.point_cloud = PointCloud(_cloud(5000, 1)[0])
    T = geometry.identity()
    T[:3, 3] = (300000.0, 4600000.0, 50.0)
    a.transform, a.crs = T.copy(), "EPSG:32633"
    # B: the same place in the zone next door (EPSG:32634): converted with PROJ
    from pyarchinit_photogrammetry.core import crs as crs_mod

    there = crs_mod.transform_points(np.array([[300000.0, 4600000.0, 50.0]]), "EPSG:32633", "EPSG:32634")[0]
    T2 = geometry.identity()
    T2[:3, 3] = there
    b.transform, b.crs = T2, "EPSG:32634"
    world, placed = chunks_mod.shown_in(b, np.zeros((1, 3)), a.crs)
    assert placed and np.allclose(world[0], T[:3, 3], atol=0.01)
    r = chunks_mod.cloud_distances(a, b)
    assert r["placed"] and abs(r["median"]) < 0.02  # a few mm of the conversion over 4 m
    world, placed = chunks_mod.shown_in(c, np.zeros((1, 3)), a.crs)  # local frame: in its own
    assert not placed and np.allclose(world, 0.0)


def test_align_chunks_check_reports_overlap_and_distance(three):
    report = three.align_chunks("A", ["C"], method="markers", check=True)
    d = report["chunks"][0]["distances"]
    assert d["label"] == "C" and abs(d["median"]) < 0.002 and d["overlap"] > 0.9
    report = three.align_chunks("A", ["B"], method="markers")  # without check: nothing measured
    assert "distances" not in report["chunks"][0]


def test_align_points_keeps_the_whole_reference_when_a_cut_would_not_help(three):
    """C lies on the whole of A: the box around it keeps all of A, the reference is thinned whole as before."""
    info = three.align_chunks("A", ["C"], method="points", max_points=5000)["chunks"][0]
    assert info["initial"] == "markers" and not info["cropped"] and info["height_shift"] == 0.0
    assert abs(info["delta"][2][3] + 0.03) < 0.003  # the 3 cm of C taken out


def test_a_georeference_that_cannot_be_converted_does_not_stop_the_markers(three, monkeypatch, caplog):
    """Every initial position is computed before the first ICP: one PROJ cannot compute (a missing
    grid, a frame) is left out with a warning when it was not asked for, and raised when it was."""
    def broken(*_args):
        raise RuntimeError("no grid for this conversion")

    monkeypatch.setattr(chunks_mod, "_reference_guess", broken)
    with caplog.at_level("WARNING", logger="pyarchinit_photogrammetry.engine.chunks"):
        info = three.align_chunks("A", ["C"], method="points")["chunks"][0]
    assert info["initial"] == "markers" and "no grid for this conversion" in caplog.text
    with pytest.raises(RuntimeError, match="no grid"):
        three.align_chunks("A", ["C"], method="points", initial="reference")


def test_plan_masks_block_by_block():
    rng = np.random.default_rng(5)
    xyz = rng.uniform(-10, 10, (1000, 3))
    L = geometry.compose_similarity(2.0, geometry.rotation_from_euler_ypr(30, 4, -2), [5.0, -3.0, 100.0])
    boxes = [np.array([-5.0, -8.0, 12.0, 4.0]), np.array([30.0, 30.0, 40.0, 40.0])]
    local = geometry.apply(L, xyz)
    for box, mask in zip(boxes, chunks_mod._plan_masks(xyz, L, boxes, block=7)):
        direct = (local[:, 0] >= box[0]) & (local[:, 0] <= box[2]) & (local[:, 1] >= box[1]) & (local[:, 1] <= box[3])
        assert np.array_equal(mask, direct)
    assert mask.sum() == 0 and 0 < chunks_mod._plan_masks(xyz, L, boxes[:1])[0].sum() < len(xyz)


def test_reference_crops_thin_the_cut_and_fall_back():
    """A cut is the points in the box thinned as the whole cloud would be thinned; no cut for a box
    holding half of the cloud or more, fewer than 100 points, or a cloud that is not thinned anyway."""
    rng = np.random.default_rng(6)
    xyz = np.column_stack([rng.uniform(0, 100, 50_000), rng.uniform(0, 100, 50_000), rng.normal(0, 30, 50_000)])
    rgb = rng.integers(0, 255, (50_000, 3)).astype(np.uint8)
    L = geometry.identity()
    small, half, tiny = np.array([10.0, 10.0, 40, 40]), np.array([-1.0, -1, 101, 60]), np.array([0.0, 0, 4, 4])
    cut, wide, few = chunks_mod.reference_crops(xyz, rgb, L, [small, half, tiny], max_points=2000)
    mask = chunks_mod._plan_masks(xyz, L, [small])[0]
    assert 2000 < mask.sum() < 25_000  # thinned, at any height
    expected = chunks_mod._thinned(xyz[mask], rgb[mask], 2000)
    assert np.array_equal(cut[0], expected[0]) and np.array_equal(cut[1], expected[1])
    assert wide is None and few is None
    assert chunks_mod.reference_crops(xyz, None, L, [small], max_points=50_000) == [None]
    assert chunks_mod.reference_crops(xyz, None, L, [small], max_points=2000)[0][1] is None


def test_height_shift_takes_a_consistent_offset_only():
    rng = np.random.default_rng(7)
    x, y = rng.uniform(0, 30, 40_000), rng.uniform(0, 30, 40_000)
    dst = np.column_stack([x, y, surface(x, y)])
    x, y = rng.uniform(5, 20, 5000), rng.uniform(5, 20, 5000)
    placed = np.column_stack([x + 0.3, y, surface(x, y) + 27.0])  # 30 cm off in plan, 27 m too high
    dz, stats = chunks_mod.height_shift(placed, dst, 0.3)
    assert abs(dz + 27.0) < 0.1 and stats["matched"] > 0.9 and stats["iqr"] < 0.2
    noise = placed.copy()
    noise[:, 2] = rng.uniform(-20, 20, len(noise))  # no single height: nothing to take
    assert chunks_mod.height_shift(noise, dst, 0.3)[0] is None
    assert chunks_mod.height_shift(placed + [200.0, 0.0, 0.0], dst, 0.3)[0] is None  # nothing below it


def test_colour_contrast_finds_where_the_texture_lines_up():
    """Brightness averaged in small cells: higher where the chunk is than with it moved aside,
    even when the colours of single points barely agree (another light, the grain of pebbles)."""
    rng = np.random.default_rng(8)

    def texture(x, y):
        return 120 + 50 * np.sin(0.9 * x) * np.cos(0.7 * y) + 35 * np.sin(2.3 * x + 1.9 * y)

    x, y = rng.uniform(0, 30, 200_000), rng.uniform(0, 30, 200_000)
    dst = np.column_stack([x, y, surface(x, y)])
    g = texture(x, y)
    dst_rgb = np.column_stack([g, g, g]).clip(0, 255).astype(np.uint8)
    x, y = rng.uniform(8, 22, 60_000), rng.uniform(8, 22, 60_000)
    placed = np.column_stack([x, y, surface(x, y)])
    g = 40 + 0.5 * texture(x, y) + rng.normal(0, 70, len(x))  # darker, flatter, and a grain of its own
    src_rgb = np.column_stack([g, g, g]).clip(0, 255).astype(np.uint8)
    at, moved = chunks_mod.colour_contrast(placed, src_rgb, dst, dst_rgb, 0.4)
    assert at > 0.3 and at - moved > 0.15
    aside = placed + [4.0, 3.0, 0.0]
    at, moved = chunks_mod.colour_contrast(aside, src_rgb, dst, dst_rgb, 0.4)
    assert at < 0.2 and at - moved < 0.1
    assert chunks_mod.colour_contrast(placed[:10], src_rgb[:10], dst, dst_rgb, 0.4) is None  # too few to tell


@pytest.mark.parametrize("slope", [0.0, 0.1, 0.3])
def test_colour_contrast_moves_the_chunk_along_its_surface(slope):
    """A chunk slid 3 m down a slope whose brightness is only a smooth shading, no texture: moved
    along the slope the shading agrees as much, so the slide is not taken for a located fit."""
    rng = np.random.default_rng(9)
    x, y = rng.uniform(0, 40, 200_000), rng.uniform(0, 40, 200_000)
    dst = np.column_stack([x, y, slope * (x + y)])
    g = 60 + 3 * (x + y)
    dst_rgb = np.column_stack([g, g, g]).clip(0, 255).astype(np.uint8)
    x, y = rng.uniform(12, 28, 60_000), rng.uniform(12, 28, 60_000)
    g = 60 + 3 * (x + y) + rng.normal(0, 30, len(x))
    slid = np.column_stack([x + 3.0, y, slope * (x + 3.0 + y)])
    src_rgb = np.column_stack([g, g, g]).clip(0, 255).astype(np.uint8)
    c = chunks_mod.colour_contrast(slid, src_rgb, dst, dst_rgb, 0.4)
    assert c is not None and c[0] - c[1] < chunks_mod.MIN_COLOUR_CONTRAST


def test_cli_chunk_distances_and_align_check(three):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    r = CliRunner().invoke(app, ["chunk-distances", str(three.path), "B", "C", "--reference", "A"])
    assert r.exit_code == 0, r.output
    assert "B -> A" in r.output and "C -> A" in r.output and "median" in r.output
    r = CliRunner().invoke(app, ["chunk-distances", str(three.path), "C", "-r", "A", "--json"])
    import json

    assert json.loads(r.output)[0]["median"] == pytest.approx(0.03, abs=0.003)
    r = CliRunner().invoke(app, ["align-chunks", str(three.path), "C", "-r", "A", "--check"])
    assert r.exit_code == 0, r.output
    assert "overlap" in r.output and "median distance" in r.output


# ---------------------------------------------------------------- 3D view
@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def model_view(qapp):
    from pyarchinit_photogrammetry.gui.model_view import ModelView

    v = ModelView()
    v.resize(900, 600)
    v.show()
    qapp.processEvents()
    yield v
    v.close()


def _layer(view, label):
    return next(ly for ly in view.base_sd.others if ly.label == label)


def test_3d_view_shows_the_ticked_chunks_where_they_are(three, model_view, qapp):
    from pyarchinit_photogrammetry.gui import chunk_views

    a, b, c = three.chunks
    v = model_view
    v.set_chunk(a, "point_cloud")
    assert v.base_sd.others == [] and not v.others_row.isVisibleTo(v) and not v.chunks_legend.isVisibleTo(v)
    assert chunk_views.set_shown_3d(three, b, True) and chunk_views.set_shown_3d(three, c, True)
    assert not chunk_views.set_shown_3d(three, c, True)  # already shown
    assert three.meta["view"]["chunks_3d"] == [b.key, c.key]
    v.refresh()
    assert [ly.label for ly in v.base_sd.others] == ["B", "C"]
    assert v.others_row.isVisibleTo(v) and v.chunks_legend.isVisibleTo(v)
    lb, lc = _layer(v, "B"), _layer(v, "C")
    assert lb.placed and lb.what == "point_cloud" and len(lb.points) == 30_000
    # C is moved 3 cm up by its transform: its points drawn 3 cm above the same surface
    xyz = lc.points.astype(float) + v.base_sd.offset
    assert np.median(xyz[:, 2] - surface(xyz[:, 0], xyz[:, 1])) == pytest.approx(0.03, abs=1e-4)
    # one colour per chunk (the active one too), legend rows with the names
    assert (lb.colors == chunk_views.rgb_of(chunk_views.chunk_colour(three, b))).all()
    assert (v.base_sd.colors == chunk_views.rgb_of(chunk_views.chunk_colour(three, a))).all()
    rows = [v.chunks_legend.item(i).text() for i in range(v.chunks_legend.count())]
    assert rows == ["A (attivo)", "B", "C"]
    v.set_color_mode("class")  # the active chunk in its chunk colour: no legend of classes beside it
    assert not v.legend.isVisibleTo(v) and v.chunks_legend.isVisibleTo(v)
    v.set_color_mode("rgb")
    # the image: the three colours are on the screen
    img = v.canvas.grab_array()
    for ch in (a, b, c):
        rgb = chunk_views.rgb_of(chunk_views.chunk_colour(three, ch)).astype(int)
        assert (np.abs(img.astype(int) - rgb).sum(axis=2) < 30).sum() > 200, ch.label


def test_3d_distance_colours_and_alignment(three, model_view, qapp):
    from pyarchinit_photogrammetry.gui import chunk_views

    a, b, c = three.chunks
    for ch in (b, c):
        chunk_views.set_shown_3d(three, ch, True)
    v = model_view
    v.set_chunk(a, "point_cloud")
    changed = []
    v.others_changed.connect(lambda: changed.append(1))
    v.others_combo.setCurrentIndex(v.others_combo.findData("distance"))
    assert three.meta["view"]["colour"] == "distance" and changed
    lb, lc = _layer(v, "B"), _layer(v, "C")
    assert abs(lb.stats["median"]) < 0.002 and lc.stats["median"] == pytest.approx(0.03, abs=0.003)
    rows = [v.chunks_legend.item(i).text() for i in range(v.chunks_legend.count())]
    import re

    assert any(re.match(r"C: mediana \+(29|30)(,\d)? mm, NMAD [\d,]+ mm, entro [\d,]+ mm: \d+ %", r) for r in rows), rows
    assert any("Fuori dal chunk attivo" in r for r in rows)
    # C is red (above), B is white (on the surface)
    assert np.median(lc.colors[:, 0].astype(int) - lc.colors[:, 2].astype(int)) > 60
    assert np.median(np.abs(lb.colors.astype(int) - 247).sum(axis=1)) < 60
    # aligned on the markers: C on A, its distances near 0
    three.align_chunks(a, [c], method="markers")
    v.refresh()
    assert abs(_layer(v, "C").stats["median"]) < 0.002 and _layer(v, "C").stats["overlap"] > 0.9
    # the opacity kept with the project; the scene drawn again without reading anything
    v.others_slider.setValue(40)
    v._others_opacity_apply()
    assert three.meta["view"]["opacity"] == pytest.approx(0.4) and v.sd.others_opacity == pytest.approx(0.4)
    # exaggerated heights: the other chunks too
    v.set_exaggeration(3.0)
    shown = next(ly for ly in v.sd.others if ly.label == "B")
    assert np.ptp(shown.points[:, 2]) == pytest.approx(3 * np.ptp(_layer(v, "B").points[:, 2]), rel=0.01)
    # a kept version shown: only the active chunk
    v.show_version("point_cloud", a.product_path("point_cloud"), "copia")
    assert v.base_sd.others == [] and not v.others_row.isVisibleTo(v)


def test_3d_model_preview_of_other_chunks(three, model_view, qapp, tmp_path):
    """With the model shown, the other chunks show the preview of their model; a chunk without one shows its
    points."""
    from pyarchinit_photogrammetry.gui import chunk_views
    from pyarchinit_photogrammetry.io.mesh_ply import write_mesh, MeshData  # noqa: F401

    a, b, c = three.chunks
    import trimesh

    x, y = np.meshgrid(np.linspace(0, 4, 41), np.linspace(0, 3, 31))
    verts = np.column_stack([x.ravel(), y.ravel(), surface(x.ravel(), y.ravel())])
    faces = []
    for r in range(30):
        for q in range(40):
            i = r * 41 + q
            faces += [[i, i + 1, i + 42], [i, i + 42, i + 41]]
    for ch in (a, b):
        path = ch.data_dir / "model.ply"
        trimesh.Trimesh(verts, np.array(faces), process=False).export(path)
        ch._set_product("model", path)
    chunk_views.set_shown_3d(three, b, True)
    chunk_views.set_shown_3d(three, c, True)
    v = model_view
    v.set_chunk(a, "model")
    assert _layer(v, "B").what == "model" and _layer(v, "B").mesh_faces is not None
    assert _layer(v, "C").what == "point_cloud"
    v.canvas.grab_array()  # drawn by the software renderer (the mesh as splats)


# ---------------------------------------------------------------- the window: workspace boxes, 2D rows
def _dem(ch, res=0.02):
    """A DEM of the trench in the internal frame of ``ch``, stamped as built with the identity: a chunk moved later
    (aligned) has it in its old place."""
    import rasterio
    from rasterio.transform import from_origin

    cols, rows = int(4 / res), int(3 / res)
    x = (np.arange(cols) + 0.5) * res
    y = 3.0 - (np.arange(rows) + 0.5) * res
    z = surface(x[None, :], y[:, None]).astype(np.float32)
    path = ch.data_dir / "dem.tif"
    with rasterio.open(path, "w", driver="GTiff", height=rows, width=cols, count=1, dtype="float32",
                       transform=from_origin(0.0, 3.0, res, res), nodata=np.nan) as dst:
        dst.write(z, 1)
    ch._set_product("dem", path)
    ch.meta.setdefault("built_in", {})["dem"] = geometry.identity().tolist()


@pytest.fixture
def win(qapp, tmp_path):
    from PySide6.QtCore import QSettings

    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    doc = make_project(tmp_path / "finestra.ppg", shift=(0.5, 0.0, 0.0), n=20_000)
    for ch in (doc.chunks[0], doc.chunks[2]):
        _dem(ch)
    doc.save()
    w = MainWindow(ppg.Document.open(doc.path), autoconnect=False, check_updates=False)
    w.runner.show_dialog = False
    w.resize(1400, 900)
    w.show()
    qapp.processEvents()
    yield w
    w.setWindowModified(False)
    w.close()


def _chunk_items(w):
    from PySide6.QtCore import Qt

    out = {}
    for item in w.workspace._walk():
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data and data[0] == "chunk":
            out[data[1].label] = item
    return out


def test_workspace_boxes_show_chunks_in_3d(win, qapp):
    from PySide6.QtCore import Qt

    w = win
    items = _chunk_items(w)
    assert items["A"].checkState(0) == Qt.CheckState.Checked  # the active one
    assert items["B"].checkState(0) == Qt.CheckState.Unchecked
    items["B"].setCheckState(0, Qt.CheckState.Checked)
    assert w.doc.meta["view"]["chunks_3d"] == [w.doc.chunks[1].key] and w.isWindowModified()
    assert [ly.label for ly in w.model_view.base_sd.others] == ["B"]
    assert w.history is None or not w.history.can_undo()  # a choice of the view, no step of Modifica > Annulla
    items["A"].setCheckState(0, Qt.CheckState.Unchecked)  # the active one stays
    assert items["A"].checkState(0) == Qt.CheckState.Checked
    w.workspace.populate(w.doc)  # filled again: the box as kept
    assert _chunk_items(w)["B"].checkState(0) == Qt.CheckState.Checked
    _chunk_items(w)["B"].setCheckState(0, Qt.CheckState.Unchecked)
    assert w.doc.meta["view"]["chunks_3d"] == [] and w.model_view.base_sd.others == []


def test_2d_rows_of_the_other_chunks(win, qapp):
    w = win
    a, b, c = w.doc.chunks
    w._show_raster("dem")
    qapp.processEvents()
    pane, view = w.layers_pane, w.ortho_view
    assert pane.chunks_box.isVisibleTo(pane) and list(pane._chunk_widgets) == [c.key]  # B has no DEM
    box, slider, _label, _hint = pane._chunk_widgets[c.key]
    assert not box.isChecked() and not view.chunk_overlays
    box.setChecked(True)
    qapp.processEvents()
    item = view.chunk_overlays[c.key]
    assert item.isVisible() and item.opacity() == pytest.approx(0.6)
    assert w.doc.meta["view"]["chunks_2d"][str(c.key)] == {"shown": True, "opacity": 0.6}
    # C was moved 0.5 m east after its DEM was built: its DEM drawn 0.5 m east of A's
    rect = item.mapRectToScene(item.boundingRect())
    base = view.pixmap_item.mapRectToScene(view.pixmap_item.boundingRect())
    assert view.world(rect.topLeft())[0] - view.world(base.topLeft())[0] == pytest.approx(0.5, abs=0.03)
    # the view can be moved over the part beyond the raster; the raster itself is what it was
    from PySide6.QtWidgets import QGraphicsView

    assert QGraphicsView.sceneRect(view).contains(rect) and view.raster_rect() == base == view.sceneRect()
    _box, _slider, _label, _hint = pane._chunk_widgets[c.key]  # updated in place (the note)
    assert "spostato con il chunk" in _box.toolTip()
    _slider.setValue(30)
    assert item.opacity() == pytest.approx(0.3)
    assert w.doc.meta["view"]["chunks_2d"][str(c.key)]["opacity"] == pytest.approx(0.3)
    _box.setChecked(False)
    qapp.processEvents()
    assert c.key not in view.chunk_overlays  # unticked: away at once
    # aligned on the markers: C's transform is A's again, its old DEM drawn where A's is
    _box = pane._chunk_widgets[c.key][0]
    _box.setChecked(True)
    w.doc.align_chunks(a, [c], method="markers")
    w._show_raster("dem")
    qapp.processEvents()
    item = view.chunk_overlays[c.key]
    rect = item.mapRectToScene(item.boundingRect())
    assert view.world(rect.topLeft())[0] == pytest.approx(view.world(base.topLeft())[0], abs=0.03)


def test_scene_of_a_chunk_without_cameras_has_its_own_origin(tmp_path):
    """No cameras (a laser scan, a cloud of another program) in a projected system: the scene's origin is the middle of
    its points, so that float32 keeps millimetres."""
    from pyarchinit_photogrammetry.gui.scene import build_scene

    doc = ppg.Document()
    doc.save(tmp_path / "scansione.ppg")
    ch = doc.add_chunk("scan")
    ch.point_cloud = PointCloud(_cloud(5000, 1)[0])
    T = geometry.identity()
    T[:3, 3] = (2480000.0, 4500000.0, 100.0)
    ch.transform, ch.crs = T, "EPSG:3004"
    sd = build_scene(ch, "point_cloud")
    assert np.allclose(sd.offset, (2480002.0, 4500002.0, 100.0), atol=1.0)
    back = sd.points.astype(float) + sd.offset
    assert np.abs(back - ch.to_world(ch.point_cloud.xyz)).max() < 1e-4


# ---------------------------------------------------------------- fix round 1
def _utm(ch):
    """The chunk in a projected system, its frame 2 480 000 / 4 500 000 m away from its internal one."""
    T = np.asarray(ch.transform, float).copy()
    T[:3, 3] += (2480000.0, 4500000.0, 100.0)
    ch.transform, ch.crs = T, "EPSG:3004"


def test_a_local_chunk_beside_one_in_a_system_is_superimposed_in_3d(three, model_view, qapp):
    from pyarchinit_photogrammetry.gui import chunk_views

    a, b, c = three.chunks
    _utm(a)  # A in Monte Mario, B and C local frames
    chunk_views.set_shown_3d(three, b, True)
    v = model_view
    v.set_chunk(a, "point_cloud")
    lb = _layer(v, "B")
    assert not lb.placed
    sd = v.base_sd
    # around the middle of A, not millions of metres away: Home frames the trench
    assert np.linalg.norm(np.median(lb.points, axis=0) - sd.center) < 1.0
    assert sd.extent < 20.0
    rows = [v.chunks_legend.item(i).text() for i in range(v.chunks_legend.count())]
    assert "B (sistema locale: sovrapposto, non collocato)" in rows
    v.others_combo.setCurrentIndex(v.others_combo.findData("distance"))
    rows = [v.chunks_legend.item(i).text() for i in range(v.chunks_legend.count())]
    assert any("sovrapposto e non collocato: non misurato" in r for r in rows)


def test_opacity_redraws_without_building_the_scene(three, model_view, qapp):
    from pyarchinit_photogrammetry.gui import chunk_views

    a, b, _c = three.chunks
    chunk_views.set_shown_3d(three, b, True)
    v = model_view
    v.set_chunk(a, "point_cloud")
    calls = []
    v.canvas.set_scene = lambda *args, **kw: calls.append(1)
    v.others_slider.setValue(30)
    v._others_opacity_apply()
    assert not calls and v.canvas.sd.others_opacity == pytest.approx(0.3)


def test_view_choices_are_not_undone(three):
    from pyarchinit_photogrammetry.gui import chunk_views
    from pyarchinit_photogrammetry.gui.undo import snapshot_document

    chunk_views.set_shown_3d(three, three.chunks[1], True)
    assert "view" not in snapshot_document(three)["meta"]


def test_a_dem_built_before_the_alignment_moves_in_height_too(tmp_path):
    from pyarchinit_photogrammetry.gui.chunk_views import overlay_image
    from pyarchinit_photogrammetry.gui.image_views import dem_colors

    doc = make_project(tmp_path / "quota.ppg", shift=(0.5, 0.0, 0.2), n=2000)
    a, _b, c = doc.chunks
    _dem(a)
    _dem(c)  # built with the identity, the chunk moved 0.5 m east and 0.2 m up since
    rgba, affine, kind, note = overlay_image(c, a, "dem", dem_range=(-1.0, 1.0))
    import rasterio

    with rasterio.open(a.dem_path) as src:
        z = src.read(1).astype(float)
    expected = dem_colors(z + 0.2, 0.02, (-1.0, 1.0))
    assert kind == "dem" and affine.c == pytest.approx(0.5) and "spostato con il chunk" in note
    assert np.abs(rgba.astype(int) - expected.astype(int)).max() <= 1


def test_2d_scene_rect_stays_the_raster(win, qapp):
    """The plugins size their overlays from view.sceneRect(): it stays the raster with other chunks drawn; the view
    scrolls over them within a bounded area, back to the raster when they are hidden."""
    from PySide6.QtWidgets import QGraphicsView

    w = win
    a, _b, c = w.doc.chunks
    w._show_raster("dem")
    qapp.processEvents()
    view, pane = w.ortho_view, w.layers_pane
    pane._chunk_widgets[c.key][0].setChecked(True)
    qapp.processEvents()
    item = view.chunk_overlays[c.key]
    raster = view.raster_rect()
    assert view.sceneRect() == raster and (raster.width(), raster.height()) == view._base_size
    scroll = QGraphicsView.sceneRect(view)
    assert scroll.contains(item.mapRectToScene(item.boundingRect())) and scroll != raster
    plugin_array = np.zeros((int(view.sceneRect().height()), int(view.sceneRect().width())))  # as an overlay of a plugin
    assert plugin_array.shape == (view._base_size[1], view._base_size[0])
    pane._chunk_widgets[c.key][0].setChecked(False)
    qapp.processEvents()
    assert QGraphicsView.sceneRect(view) == raster
    # a plugin's frame: no rows, no rasters of other chunks
    view.show_frame((0.0, 0.0, 4.0, 3.0), 0.02)
    qapp.processEvents()
    assert not view.chunk_overlays and not pane.chunks_box.isVisibleTo(pane)


def test_2d_local_chunk_beside_one_in_a_system(win, qapp):
    from PySide6.QtWidgets import QGraphicsView

    w = win
    a, _b, c = w.doc.chunks
    _utm(a)
    import rasterio
    from rasterio.transform import from_origin

    with rasterio.open(a.dem_path, "r+") as dst:  # the DEM of A in its system
        dst.transform = from_origin(2480000.0, 4500003.0, 0.02, 0.02)
        dst.crs = "EPSG:3004"
    a.meta["built_in"]["dem"] = np.asarray(a.transform).tolist()
    w._show_raster("dem")
    qapp.processEvents()
    view, pane = w.ortho_view, w.layers_pane
    pane._chunk_widgets[c.key][0].setChecked(True)
    qapp.processEvents()
    item = view.chunk_overlays[c.key]
    rect = item.mapRectToScene(item.boundingRect())
    raster = view.raster_rect()
    assert raster.adjusted(-raster.width(), -raster.height(), raster.width(), raster.height()).contains(rect)
    assert QGraphicsView.sceneRect(view).width() <= 3 * raster.width() + 1
    assert "sovrapposto al chunk attivo, non collocato" in pane._chunk_widgets[c.key][3].text()


# ---------------------------------------------------------------- final review
def test_a_removed_chunk_leaves_both_views(win, qapp):
    from PySide6.QtCore import Qt

    w = win
    a, b, c = w.doc.chunks
    _chunk_items(w)["C"].setCheckState(0, Qt.CheckState.Checked)
    w._show_raster("dem")
    qapp.processEvents()
    pane, view = w.layers_pane, w.ortho_view
    pane._chunk_widgets[c.key][0].setChecked(True)
    qapp.processEvents()
    assert [ly.label for ly in w.model_view.base_sd.others] == ["C"] and c.key in view.chunk_overlays
    assert w.remove_workspace_items([("chunk", c, None)], confirm=False)
    qapp.processEvents()
    assert w.model_view.base_sd.others == [] and not view.chunk_overlays and c.key not in pane._chunk_widgets
    # the choices forget it: a chunk taking its key later does not come up ticked
    assert c.key not in w.doc.meta["view"]["chunks_3d"] and str(c.key) not in w.doc.meta["view"]["chunks_2d"]
    # Modifica > Annulla: back in the project and in the Layer pane, not ticked
    w.history.undo()
    qapp.processEvents()
    assert any(ch.key == c.key for ch in w.doc.chunks) and c.key in pane._chunk_widgets
    assert not pane._chunk_widgets[c.key][0].isChecked() and not view.chunk_overlays


def test_a_removed_product_of_another_chunk_leaves_the_views(win, qapp):
    from PySide6.QtCore import Qt

    w = win
    a, b, c = w.doc.chunks
    _chunk_items(w)["C"].setCheckState(0, Qt.CheckState.Checked)
    w._show_raster("dem")
    qapp.processEvents()
    pane, view = w.layers_pane, w.ortho_view
    pane._chunk_widgets[c.key][0].setChecked(True)
    qapp.processEvents()
    assert c.key in view.chunk_overlays
    # its DEM removed: no raster, no row; undo puts both back (still ticked); redo takes them away again
    assert w.remove_workspace_items([("product", c, "dem")], confirm=False)
    qapp.processEvents()
    assert c.key not in view.chunk_overlays and c.key not in pane._chunk_widgets
    w.history.undo()
    qapp.processEvents()
    assert c.key in pane._chunk_widgets and pane._chunk_widgets[c.key][0].isChecked() and c.key in view.chunk_overlays
    w.history.redo()
    qapp.processEvents()
    assert c.key not in view.chunk_overlays and c.key not in pane._chunk_widgets
    # its dense cloud removed: nothing of it left to draw in 3D; back with the undo
    assert [ly.label for ly in w.model_view.base_sd.others] == ["C"]
    assert w.remove_workspace_items([("product", c, "point_cloud")], confirm=False)
    qapp.processEvents()
    assert w.model_view.base_sd.others == []
    w.history.undo()
    qapp.processEvents()
    assert [ly.label for ly in w.model_view.base_sd.others] == ["C"]
    w.history.redo()
    qapp.processEvents()
    assert w.model_view.base_sd.others == []
