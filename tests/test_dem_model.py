"""DEM from a large model: its surface points are made block by block (engine.dem.ModelSurface)."""
import numpy as np
import pytest
import rasterio

import pyarchinit_photogrammetry as ppg
from pyarchinit_photogrammetry.engine import dem as dem_engine
from pyarchinit_photogrammetry.io.mesh_ply import write_mesh_ply

TRANSFORM = np.array([[2.0, 0, 0, 1000.0], [0, 2.0, 0, 2000.0], [0, 0, 2.0, 50.0], [0, 0, 0, 1.0]])


def _height(x, y):
    return 0.5 * np.sin(x / 3.0) * np.cos(y / 4.0) + 0.02 * np.sin(x * 7.0)


def _mesh_chunk(root, side=160, double=False):
    """A chunk whose only product is a model: a height field of 10 x 10 units, scaled and moved by the chunk."""
    doc = ppg.Document()
    ch = doc.add_chunk("mesh")
    doc.save(root / "p.ppg")
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    g = np.linspace(0.0, 10.0, side)
    gx, gy = np.meshgrid(g, g)
    v = np.column_stack([gx.ravel(), gy.ravel(), _height(gx, gy).ravel()])
    idx = np.arange(side * side, dtype=np.int32).reshape(side, side)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()
    model = write_mesh_ply(ch.data_dir / "model.ply", v, np.vstack([np.column_stack([a, b, c]),
                                                                    np.column_stack([a, c, d])]), double=double)
    ch._set_product("model", model)
    ch.meta["levelled"] = True
    ch.transform = TRANSFORM.copy()
    return ch


def _read(path):
    with rasterio.open(path) as src:
        a = src.read(1).astype(np.float64)
        a[a == src.nodata] = np.nan
        return a, src.transform


def _in_blocks(monkeypatch):
    monkeypatch.setattr(dem_engine, "STREAM_FACES", 1)
    monkeypatch.setattr(dem_engine, "FACE_BLOCK", 7000)
    monkeypatch.setattr(dem_engine, "SAMPLE_BLOCK", 20000)


@pytest.mark.parametrize("double", [False, True])
def test_dem_of_a_model_in_blocks_is_the_dem_of_the_model_at_once(tmp_path, monkeypatch, double):
    ch = _mesh_chunk(tmp_path, double=double)
    assert dem_engine.model_surface(ch) is None  # a small model: sampled at once, as before
    whole, frame = _read(ch.build_dem(resolution=0.05, source="model"))
    spacing = dem_engine.point_spacing(dem_engine.surface_points_world(ch, "model")[:, :2])

    _in_blocks(monkeypatch)
    surface = dem_engine.model_surface(ch)
    assert surface is not None and len(surface._areas) > 5  # several blocks of faces
    assert surface.xyz.dtype == (np.float64 if double else np.float32)  # the coordinates as the file holds them
    assert sum(len(p) for p in surface.blocks()) == surface.count
    first, again = np.vstack(list(surface.blocks())), np.vstack(list(surface.blocks()))
    assert np.array_equal(first, again)  # two passes over the model give the same points
    # the spacing of the points (the resolution, when it is not given) as from the points all together
    assert surface.spacing() == pytest.approx(spacing, rel=0.03)
    del surface
    blocks, frame_blocks = _read(ch.build_dem(resolution=0.05, source="model"))
    assert blocks.shape == whole.shape and frame_blocks == frame  # the same grid
    assert np.array_equal(np.isfinite(blocks), np.isfinite(whole))
    assert np.isfinite(blocks).mean() > 0.99
    d = np.abs(blocks - whole)[np.isfinite(whole)]
    # other points of the same surface: the highest in a cell of 5 cm differs by millimetres on a slope
    assert np.median(d) < 0.003 and np.percentile(d, 99) < 0.015, (np.median(d), np.percentile(d, 99))

    # against the surface itself, at the cell centres
    rows, cols = np.nonzero(np.isfinite(blocks))
    x, y = rasterio.transform.xy(frame_blocks, rows, cols)
    truth = 50.0 + 2.0 * _height((np.asarray(x) - 1000.0) / 2.0, (np.asarray(y) - 2000.0) / 2.0)
    error, before = np.median(np.abs(blocks[rows, cols] - truth)), np.median(np.abs(whole[rows, cols] - truth))
    assert error < 0.005 and error < before + 0.0005, (error, before)


def test_dem_of_a_model_too_large_for_the_memory_says_so(tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.engine import satellite

    ch = _mesh_chunk(tmp_path, side=60)
    _in_blocks(monkeypatch)
    monkeypatch.setattr(satellite, "_physical_memory", lambda: 50_000.0)
    with pytest.raises(MemoryError, match="decimate the model"):
        ch.build_dem(resolution=0.05, source="model")


def test_dem_grid_kept_within_the_memory(tmp_path, monkeypatch):
    """The cleaning of a DEM takes about GRID_BYTES_PER_CELL bytes per cell of its grid: a model of 25 million
    faces gave a grid of 300 million cells and a peak of 29 GB on a computer of 24. The resolution found by
    itself is made coarser to fit half the memory, and says so; a resolution asked that does not fit is refused."""
    from pyarchinit_photogrammetry.engine import satellite

    ch = _mesh_chunk(tmp_path, side=60)
    monkeypatch.setattr(dem_engine, "estimate_gsd", lambda chunk: 0.0)  # no photos: the spacing of the points
    fine, _ = _read(ch.build_dem(source="model"))
    resolution = ch.meta["dem"]["resolution"]
    assert "memory_limited" not in ch.meta["dem"]
    ram = 2 * dem_engine.GRID_BYTES_PER_CELL * fine.size / 4  # half of it: a quarter of the cells
    monkeypatch.setattr(satellite, "_physical_memory", lambda: ram)
    coarse, _ = _read(ch.build_dem(source="model"))
    assert coarse.size <= fine.size / 4 + 2 * (coarse.shape[0] + coarse.shape[1])
    assert ch.meta["dem"]["resolution"] == pytest.approx(2 * resolution, rel=0.05)
    assert ch.meta["dem"]["memory_limited"] == pytest.approx(resolution)
    with pytest.raises(MemoryError, match="coarser resolution"):
        ch.build_dem(resolution=resolution, source="model")
    # the dense-cloud path follows the same rule
    pts = dem_engine.surface_points_world(ch, "model")
    monkeypatch.setattr(dem_engine, "surface_points_world", lambda *a, **k: pts)
    with pytest.raises(MemoryError, match="coarser resolution"):
        ch.build_dem(resolution=resolution, source="point_cloud")


def test_a_few_far_points_do_not_widen_the_dem(tmp_path, monkeypatch, caplog):
    """Three points of the cloud 10 km away (Khutm, 2026-11-19: a few stray points refused the fine cells for the
    memory) do not set the extent of the DEM: it covers the 0.5-99.5 percentiles of the points with a margin, at the
    cell asked, and says so in the log and in its record. A region set on the chunk wins: the points outside it are
    left out (a cloud made before the region, or imported, is not cropped by it), the extent is within the region."""
    import logging

    from pyarchinit_photogrammetry.engine import region as region_mod
    from pyarchinit_photogrammetry.engine import satellite

    ch = _mesh_chunk(tmp_path, side=60)
    pts = dem_engine.surface_points_world(ch, "model")
    far = pts[:3] + [10_000.0, 0.0, 0.0]
    monkeypatch.setattr(dem_engine, "surface_points_world", lambda *a, **k: np.vstack([pts, far]))
    cells = (20.0 / 0.05) ** 2  # the 20 x 20 m of the surface at 5 cm
    monkeypatch.setattr(satellite, "_physical_memory", lambda: 8 * dem_engine.GRID_BYTES_PER_CELL * cells)
    with caplog.at_level(logging.INFO):
        dem, frame = _read(ch.build_dem(resolution=0.05, source="point_cloud"))
    assert ch.meta["dem"]["resolution"] == 0.05 and "memory_limited" not in ch.meta["dem"]
    assert dem.shape[1] * 0.05 < 30.0 and np.isfinite(dem).mean() > 0.9
    clipped = ch.meta["dem"]["extent_clipped"]
    assert clipped["points_left_out"] == 3 and len(clipped["box"]) == 4
    assert any("left out of the DEM" in r.getMessage() for r in caplog.records)
    # without the far points nothing is clipped: the DEM as before
    monkeypatch.setattr(dem_engine, "surface_points_world", lambda *a, **k: pts)
    plain, plain_frame = _read(ch.build_dem(resolution=0.05, source="point_cloud"))
    assert "extent_clipped" not in ch.meta["dem"]
    assert plain.shape == dem.shape and plain_frame == frame
    # a region on the chunk: the points outside it left out (Wadi Yunus, 2026-12-11: a cloud fused again after the
    # region reached 1.2 km away and the DEM refused its cell for the memory), no clipping by the percentiles
    centre = pts.mean(axis=0)
    region_mod.set_region(ch, region_mod.Region(center=centre, size=[12.0, 12.0, 100.0], rotation=np.eye(3)))
    monkeypatch.setattr(dem_engine, "surface_points_world", lambda *a, **k: np.vstack([pts, far]))
    boxed, boxed_frame = _read(ch.build_dem(resolution=0.05, source="point_cloud"))
    assert ch.meta["dem"]["resolution"] == 0.05 and "memory_limited" not in ch.meta["dem"]
    assert boxed.shape[0] * 0.05 <= 12.5 and boxed.shape[1] * 0.05 <= 12.5 and np.isfinite(boxed).mean() > 0.9
    assert ch.meta["dem"]["region_left_out"] == int(len(pts) + 3 - np.sum(
        np.all(np.abs(pts - centre) <= [6.0, 6.0, 50.0], axis=1)))


def test_a_sparse_genuine_surround_keeps_the_extent():
    """Only a gap clips: a dense centre with a sparse surround that reaches out without a gap (the edges of a flight,
    a few points over the fields around) keeps its full extent; three points 10 km away beyond a gap are clipped;
    a surround within the footprint of the aligned cameras is kept whatever its gaps."""
    rng = np.random.default_rng(0)
    centre = rng.uniform(0.0, 20.0, (200_000, 2))
    surround = rng.uniform(-60.0, 80.0, (600, 2))  # 0.3 % of the points over 49 times the area
    xy = np.vstack([centre, surround])
    assert dem_engine.robust_extent(xy) is None
    far = np.vstack([xy, [[10_000.0, 5.0], [10_001.0, 6.0], [10_002.0, 7.0]]])
    box = dem_engine.robust_extent(far)
    assert box is not None and box[0] <= -59.0 and box[1] <= -59.0 and 79.0 <= box[2] < 100.0 and box[3] >= 79.0
    lonely = np.vstack([centre, [[200.0, 10.0], [201.0, 11.0], [202.0, 12.0]]])  # beyond a gap, near the block
    assert dem_engine.robust_extent(lonely) is not None
    assert dem_engine.robust_extent(lonely, cameras=np.array([[0.0, 0.0], [210.0, 20.0]])) is None


def test_one_camera_far_away_does_not_widen_the_dem(tmp_path, monkeypatch):
    """The footprint of the aligned cameras is kept only as far as the cameras go without a gap: one camera placed
    10 km away (an exported orthophoto aligned among the photos, Khutm) does not bring the three far points back, and
    the DEM is built at the cell asked."""
    import types

    from pyarchinit_photogrammetry.core.chunk import Chunk
    from pyarchinit_photogrammetry.engine import satellite

    ch = _mesh_chunk(tmp_path, side=60)
    pts = dem_engine.surface_points_world(ch, "model")
    far = pts[:3] + [10_000.0, 0.0, 0.0]
    monkeypatch.setattr(dem_engine, "surface_points_world", lambda *a, **k: np.vstack([pts, far]))
    grid = [(x, y) for x in np.linspace(0.5, 9.5, 6) for y in np.linspace(0.5, 9.5, 6)]  # internal: the 20 m block
    cams = [types.SimpleNamespace(center=np.array([x, y, 30.0])) for x, y in grid]
    cams.append(types.SimpleNamespace(center=np.array([5000.0, 5.0, 30.0])))  # 10 km away once in the world
    monkeypatch.setattr(Chunk, "aligned_cameras", property(lambda self: cams))
    cells = (20.0 / 0.05) ** 2
    monkeypatch.setattr(satellite, "_physical_memory", lambda: 8 * dem_engine.GRID_BYTES_PER_CELL * cells)
    dem, _frame = _read(ch.build_dem(resolution=0.05, source="point_cloud"))
    assert ch.meta["dem"]["resolution"] == 0.05 and dem.shape[1] * 0.05 < 40.0
    assert ch.meta["dem"]["extent_clipped"]["points_left_out"] == 3
    world = np.array([[1000.0 + 2 * x, 2000.0 + 2 * y] for x, y in grid] + [[11000.0, 2010.0]])
    box = dem_engine.robust_extent(np.vstack([pts, far])[:, :2], cameras=world)
    assert box is not None and box[2] < 1100.0


def test_a_region_that_no_point_reaches_is_set_aside(tmp_path, monkeypatch):
    """A region left from before a georeference (no point of the cloud inside it): the DEM is made from the
    points as without a region, and says the region was set aside."""
    from pyarchinit_photogrammetry.engine import region as region_mod

    ch = _mesh_chunk(tmp_path, side=60)
    pts = dem_engine.surface_points_world(ch, "model")
    monkeypatch.setattr(dem_engine, "surface_points_world", lambda *a, **k: pts)
    region_mod.set_region(ch, region_mod.Region(center=pts.mean(axis=0) + [5000.0, 0.0, 0.0], size=[10.0, 10.0, 10.0],
                                                rotation=np.eye(3)))
    dem, _frame = _read(ch.build_dem(resolution=0.05, source="point_cloud"))
    assert np.isfinite(dem).mean() > 0.9 and ch.meta["dem"]["region_set_aside"] is True


def test_with_classes_the_whole_cloud_is_cropped_by_the_region_too(tmp_path, monkeypatch):
    """The ground inside the region, stray points of other classes outside it: the grid of the DEM follows the
    region, not the strays."""
    from pyarchinit_photogrammetry.engine import region as region_mod
    from pyarchinit_photogrammetry.engine import satellite

    ch = _mesh_chunk(tmp_path, side=60)
    pts = dem_engine.surface_points_world(ch, "model")
    strays = pts[:3] + [10_000.0, 0.0, 0.0]
    monkeypatch.setattr(dem_engine, "surface_points_world",
                        lambda chunk, source, classes=None: pts if classes else np.vstack([pts, strays]))
    monkeypatch.setattr(dem_engine, "estimate_gsd", lambda chunk: 0.02)  # no photos aligned in this scene
    monkeypatch.setattr(satellite, "_physical_memory", lambda: 8 * dem_engine.GRID_BYTES_PER_CELL * (20.0 / 0.05) ** 2)
    centre = pts.mean(axis=0)
    region_mod.set_region(ch, region_mod.Region(center=centre, size=[40.0, 40.0, 100.0], rotation=np.eye(3)))
    dem, _frame = _read(ch.build_dem(source="point_cloud", classes=[2]))
    assert dem.shape[1] * ch.meta["dem"]["resolution"] < 45.0 and "memory_limited" not in ch.meta["dem"]


def test_the_region_is_tested_in_blocks(monkeypatch):
    from pyarchinit_photogrammetry.engine import region as region_mod

    rng = np.random.default_rng(1)
    pts = rng.uniform(-10, 10, (1000, 3))
    reg = region_mod.Region(center=[1.0, 2.0, 0.0], size=[8.0, 6.0, 30.0],
                            rotation=np.array([[0.8, -0.6, 0.0], [0.6, 0.8, 0.0], [0.0, 0.0, 1.0]]))
    monkeypatch.setattr(dem_engine, "REGION_BLOCK", 7)
    assert np.array_equal(dem_engine._inside_region(reg, pts), reg.contains(pts))
