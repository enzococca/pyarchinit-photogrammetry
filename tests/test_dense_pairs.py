"""The ground two photos of a survey from the air see: the pixels of a depth map whose window a single partner sees
are set apart (``dense.PAIR_FOLDER``) and fused on their own into points that only fill the ground the cloud of
three photos leaves empty. Only for flights that look down, decided once by the program that starts the step.

Most tests here need no GPU (the CI has none for the fusion): the count, the split, the decision, the cancellation
and the depth maps of the trench by the CPU kernel; the fusion of the pair maps itself runs where a GPU is."""
from __future__ import annotations

import logging
import shutil

import numpy as np
import pytest

import pyarchinit_photogrammetry as ppg
from pyarchinit_photogrammetry.core.pointcloud import PointCloud
from pyarchinit_photogrammetry.core.progress import Cancelled
from pyarchinit_photogrammetry.engine import dense


def _flat(width=200, height=100, focal=500.0, distance=100.0):
    """A plane facing the camera ``distance`` away, and two partners 10 to its right and to its left: a pixel shows
    50 pixels to the left in the first and 50 to the right in the second."""
    k = (focal, focal, width / 2 - 0.5, height / 2 - 0.5)
    depth = np.full((height, width), distance, np.float32)
    normals = np.zeros((height, width, 3), np.float32)
    normals[..., 2] = -1.0
    image = np.zeros((height, width), np.float32)
    sources = [(image, k, np.eye(3), np.array([-10.0, 0.0, 0.0])), (image, k, np.eye(3), np.array([10.0, 0.0, 0.0]))]
    return depth, normals, k, sources


def test_the_partners_that_see_the_window_of_a_pixel():
    depth, normals, k, sources = _flat()
    seen, angle = dense._window_views(depth, normals, k, sources, 8)
    inside = slice(8, 91)  # rows whose window is inside both partners (a bilinear sample needs the next row too)
    # the window of column u spans u - 8 .. u + 8: whole in the first partner from 58, in the second up to 140
    assert (seen[inside, 58:141] == 2).all()
    assert (seen[inside, :58] == 1).all() and (seen[inside, 141:] == 1).all()
    assert (seen[:8] == 0).all() and (seen[91:] == 0).all()
    # 10 beside the camera at a distance of 100: 5.7 degrees between the two rays
    assert np.allclose(angle[inside], np.degrees(np.arctan(0.1)), atol=0.15) and (angle[:8] == 0).all()
    depth[40:60, 100:120] = 0  # no depth: not counted
    seen, angle = dense._window_views(depth, normals, k, sources, 8)
    assert (seen[40:60, 100:120] == 0).all() and (angle[40:60, 100:120] == 0).all()
    turned = normals.copy()
    turned[..., 2] = 1.0  # a plane seen from behind has no cost in the kernel: no partner
    assert (dense._window_views(np.full_like(depth, 100.0), turned, k, sources, 8)[0] == 0).all()


def test_the_count_is_the_one_of_the_kernel():
    """Every plane the kernel gives when it asks for two partners has two by the count made here, and with one
    partner allowed the pixels it adds are the ones the count sets apart."""
    ppg_core = pytest.importorskip("ppg_core")
    from test_native import _plane_views

    ref, _truth, k, sources, _normal = _plane_views()
    sources = sources[:2]
    half, step = dense.PATCHMATCH_WINDOW
    two = ppg_core.patchmatch_depth(ref, k, sources, (1.0, 4.0), iterations=4, max_cost=0.5, min_views=2,
                                    half_window=half, step=step)
    seen, _ = dense._window_views(two[0], two[1], k, sources, half)
    assert (two[0] > 0).mean() > 0.3 and (seen[two[0] > 0] == 2).all()
    one = ppg_core.patchmatch_depth(ref, k, sources, (1.0, 4.0), iterations=4, max_cost=0.5, min_views=1,
                                    half_window=half, step=step)
    seen, angle = dense._window_views(one[0], one[1], k, sources, half)
    valid = one[0] > 0
    assert (seen[valid] >= 1).all()
    single = valid & (seen == 1)
    assert single.sum() > 500 and valid.sum() > (two[0] > 0).sum()
    assert (angle[single] > 2.0).all()  # the partners are 0.25 beside a plane 2 away


def test_points_of_pairs_only_over_the_ground_the_cloud_leaves_empty():
    chunk = ppg.Document().add_chunk()
    rng = np.random.default_rng(0)
    have = np.column_stack([rng.uniform(0, 10, 4000), rng.uniform(0, 10, 4000), np.zeros(4000)])
    new = np.column_stack([rng.uniform(0, 20, 4000), rng.uniform(0, 10, 4000), np.ones(4000)])
    cloud = PointCloud(have, confidence=np.full(4000, 3))
    pairs = PointCloud(new, rgb=np.zeros((4000, 3), np.uint8), confidence=np.full(4000, 2))
    kept = dense._new_ground(chunk, cloud, pairs, cell=1.0)
    assert 1500 < len(kept) < 2500 and (kept.xyz[:, 0] >= 10.0).all() and (kept.confidence == 2).all()
    # by itself the cell is PAIR_CELL spacings of the cloud: here 16 x 0.16, the cells that reach x = 10 are taken
    kept = dense._new_ground(chunk, cloud, pairs)
    assert (kept.xyz[:, 0] >= 10.0).all() and (new[:, 0] >= 10.2 + 2.6).sum() <= len(kept) <= (new[:, 0] >= 10.0).sum()
    assert len(dense._new_ground(chunk, cloud, PointCloud(np.zeros((0, 3))))) == 0
    both = dense._joined(cloud, kept)
    assert len(both) == len(cloud) + len(kept) and both.rgb is None and set(np.unique(both.confidence)) == {2, 3}


def test_a_survey_from_the_air_keeps_the_ground_two_photos_see(processed, scene, tmp_path, monkeypatch):
    """With the trench taken for a flight: the depth maps hold only pixels two partners see, the others are in the
    pair maps, and their points - two maps agreeing, over ground without points - are as right as the others."""
    if not dense.patchmatch_available():
        pytest.skip("native core without PatchMatch")
    ch = _copy(processed, tmp_path)
    fusion_gpu = dense.gpu_fusion_device(None)
    _a_flight(monkeypatch, ch)
    monkeypatch.setattr(dense, "gpu_fusion_device", lambda gpu: 0)  # the choice of the step; the CPU kernel is enough
    ch.build_depth_maps(quality="medium", backend="patchmatch")
    monkeypatch.undo()
    assert ch.meta["dense"]["pairs"] is True
    ws = ch.data_dir / "dense"
    pair_maps = sorted((ws / "stereo" / dense.PAIR_FOLDER).glob("*.bin"))
    assert pair_maps
    in_pairs = sum(int((dense.read_colmap_array(p) > 0).sum()) for p in pair_maps)
    in_maps = sum(int((dense.read_colmap_array(p) > 0).sum()) for p in (ws / "stereo" / "depth_maps").glob("*.bin"))
    assert 0 < in_pairs < in_maps
    for path in pair_maps:  # a pixel is in the depth map or in the pair map, never in both
        other = dense.read_colmap_array(ws / "stereo" / "depth_maps" / path.name)
        assert not ((dense.read_colmap_array(path) > 0) & (other > 0)).any()
    if fusion_gpu is None:
        return  # no GPU for the fusion here (the CI): the maps are checked, the fusion of the pair maps is not
    pc = ch.build_point_cloud()
    assert ch.meta["dense"]["fusion"] == "gpu"
    count = ch.meta["dense"]["pair_points"]
    pairs = np.arange(len(pc)) >= len(pc) - count  # after the points of the depth maps (the trench has no region)
    assert 0 < count < 0.2 * len(pc)
    world = ch.to_world(pc.xyz)
    err = world[:, 2] - scene.world_height(world[:, 0], world[:, 1])
    assert np.percentile(np.abs(err[~pairs]), 90) < 0.004
    assert np.percentile(np.abs(err[pairs]), 90) < 0.008
    from pyarchinit_photogrammetry.engine.dem import point_spacing

    cell = dense.PAIR_CELL * point_spacing(world[~pairs, :2])
    cells = {tuple(c) for c in np.floor(world[~pairs, :2] / cell).astype(int)}
    assert not any(tuple(c) in cells for c in np.floor(world[pairs, :2] / cell).astype(int))


def test_without_a_survey_from_the_air_nothing_is_set_apart(processed):
    _doc, ch, _ = processed
    if not dense.patchmatch_available():
        pytest.skip("native core without PatchMatch")
    assert not dense.pair_maps_wanted(ch, None) and not ch.meta["dense"].get("pairs")
    for pairs in (False, True):  # even asked for: close up the planes one partner sees stay in the depth map
        job = dense.patchmatch_job(ch, ch.data_dir / "dense", "moderate", 4, True, pairs=pairs)
        assert not job.pairs and job.views.get("min_views", 1) == 1
    assert not (ch.data_dir / "dense" / "stereo" / dense.PAIR_FOLDER).exists()


# ---------------------------------------------------------------- helpers
def _copy(processed, tmp_path):
    """The chunk of a copy of the processed trench (the tests here write depth maps and clouds)."""
    doc, _, _ = processed
    d = tmp_path / "copia"
    d.mkdir()
    shutil.copy2(doc.path, d / doc.path.name)
    shutil.copytree(doc.files_dir, d / doc.files_dir.name)
    shutil.copytree(doc.path.parent / "photos", d / "photos")
    return ppg.Document.open(d / doc.path.name).chunk


def _a_flight(monkeypatch, chunk, tilts=None):
    """The trench taken for a survey from the air whose photos look down (or have ``tilts``, by key)."""
    monkeypatch.setattr(dense, "aerial_survey", lambda chunk, aligned=True: True)
    angles = {cam.key: 0.0 for cam in chunk.aligned_cameras} if tilts is None else tilts
    monkeypatch.setattr(dense, "off_nadir", lambda chunk: dict(angles))


def _turned(chunk, keys, degrees):
    """The cameras ``keys`` turned to look ``degrees`` from the vertical of the chunk's coordinates."""
    lin = chunk.transform[:3, :3]
    scale = np.cbrt(np.linalg.det(lin))
    a = np.radians(degrees)
    world_axis = np.array([np.sin(a), 0.0, -np.cos(a)])
    z = (lin / scale).T @ world_axis  # the optical axis in the frame of the alignment
    x = np.cross([0.0, 1.0, 0.0], z)
    x /= np.linalg.norm(x)
    for cam in chunk.cameras:
        if cam.key in keys:
            t = cam.transform.copy()
            t[:3, :3] = np.column_stack([x, np.cross(z, x), z])
            cam.transform = t


# ---------------------------------------------------------------- which surveys
def test_photos_that_look_down(processed, monkeypatch):
    """The ground of two photos is taken from flights that look down: decided on the directions of the cameras,
    not on the spread of their positions alone."""
    doc, _, _ = processed
    ch = ppg.Document.open(doc.path).chunk  # its own cameras: turned here, never saved
    keys = [cam.key for cam in ch.aligned_cameras]
    _turned(ch, set(keys), 0.0)
    assert np.allclose(list(dense.off_nadir(ch).values()), 0.0, atol=1e-4) and len(dense.off_nadir(ch)) == len(keys)
    assert not dense.looks_down(ch)  # a trench: its photos have no positions that span a site
    monkeypatch.setattr(dense, "aerial_survey", lambda chunk, aligned=True: True)
    assert dense.looks_down(ch)
    # a flight in strips with a few oblique photos (Tell Sultan: 7 of 57 at 54 degrees) still looks down
    few = set(keys[: len(keys) // 5])
    _turned(ch, few, 54.0)
    tilts = dense.off_nadir(ch)
    assert np.allclose([tilts[k] for k in few], 54.0, atol=1e-3) and dense.looks_down(ch)
    # an orbit around a tower, photos from the ground with a GNSS pole: most photos do not look down
    _turned(ch, set(keys[: len(keys) // 2 + 1]), 60.0)
    assert not dense.looks_down(ch)
    _turned(ch, set(keys), 90.0)
    assert not dense.looks_down(ch)
    _turned(ch, set(keys), dense.PAIR_MAX_TILT - 1.0)
    assert dense.looks_down(ch)
    ch.transform = np.eye(4)  # the frame of an alignment has no vertical
    assert dense.off_nadir(ch) == {} and not dense.looks_down(ch)


def test_the_choice_is_made_once_from_the_setting_of_the_step(processed, monkeypatch):
    doc, ch, _ = processed
    monkeypatch.setattr(dense._native, "api", lambda: 4)
    monkeypatch.setattr(dense, "looks_down", lambda chunk: True)
    asked = []
    monkeypatch.setattr(dense, "gpu_fusion_device", lambda gpu: asked.append(gpu) or (None if gpu == "off" else 0))
    assert dense.pair_maps_wanted(ch, None) and dense.pair_maps_wanted(ch, "1")
    assert not dense.pair_maps_wanted(ch, "off")  # no GPU for the fusion: COLMAP's does not read the pair maps
    assert asked == [None, "1", "off"]  # the setting of the step, not only the environment
    assert not dense.pair_maps_wanted(ch, None, "aggressive")  # the strictest cloud: three photos or nothing
    monkeypatch.setattr(dense, "looks_down", lambda chunk: False)
    assert not dense.pair_maps_wanted(ch, None)


def test_a_flight_without_a_gpu_for_the_fusion_keeps_two_partners(processed, monkeypatch):
    """What 2.3.5 did, and COLMAP's fusion on the CPU needs: every plane of a depth map seen by two partners, no
    pair map - also on a node with a GPU when the main program has none (the job never asks its own computer)."""
    if not dense.patchmatch_available():
        pytest.skip("native core without PatchMatch")
    _doc, ch, _ = processed
    _a_flight(monkeypatch, ch)
    monkeypatch.setattr(dense, "gpu_fusion_device", lambda gpu: 0)  # this computer has one: not the job's business
    job = dense.patchmatch_job(ch, ch.data_dir / "dense", "moderate", 4, True)
    assert not job.pairs and job.views == {"min_views": 2} and not job.down
    asked = dense.patchmatch_job(ch, ch.data_dir / "dense", "moderate", 4, True, pairs=True)
    assert asked.pairs and asked.views == {"min_views": 2} and asked.pair_views["min_views"] == 1
    assert len(asked.down) == len(ch.aligned_cameras)
    assert all(abs(np.linalg.norm(v) - 1.0) < 1e-9 for v in asked.down.values())


def test_a_photo_of_a_flight_by_the_cpu_kernel(processed, tmp_path, monkeypatch):
    """One photo by the CPU kernel, no GPU needed: the kernel is asked for the planes one partner sees, those
    pixels go to the pair map and leave the depth map; the pixels whose ray grazes the ground go to neither."""
    if not dense.patchmatch_available():
        pytest.skip("native core without PatchMatch")
    ch = _copy(processed, tmp_path)
    ws = ch.data_dir / "dense"
    names = ch.meta["sfm"]["names"]
    keys = [cam.key for cam in ch.aligned_cameras]
    _a_flight(monkeypatch, ch)
    job = dense.patchmatch_job(ch, ws, "moderate", 4, True, pairs=True)
    by_name = {img.name: iid for iid, img in job.rec.images.items()}
    calls = []

    def kernel(*args, **kwargs):
        calls.append(kwargs.get("min_views"))
        return job.kernel(*args, **kwargs)

    shutil.rmtree(ws / "stereo" / dense.PAIR_FOLDER, ignore_errors=True)
    first, second = names[str(keys[0])], names[str(keys[1])]
    assert job.one(by_name[first], kernel) == first and calls == [1]
    pair = dense.read_colmap_array(ws / "stereo" / dense.PAIR_FOLDER / f"{first}.geometric.bin")
    depth = dense.read_colmap_array(ws / "stereo" / "depth_maps" / f"{first}.geometric.bin")
    assert (pair > 0).sum() > 100 and (depth > 0).sum() > (pair > 0).sum() and not ((pair > 0) & (depth > 0)).any()
    # the same photo as 2.3.5 made it (two partners asked of the kernel): the depth map has about the same pixels
    plain = dense.patchmatch_job(ch, ws, "moderate", 4, True)
    assert plain.one(by_name[first], kernel) == first and calls == [1, 2]
    before = dense.read_colmap_array(ws / "stereo" / "depth_maps" / f"{first}.geometric.bin")
    assert abs(int((before > 0).sum()) - int((depth > 0).sum())) < 0.05 * (before > 0).sum()
    # a photo that looks along the ground: every ray beyond the limit, no pair map
    job.down[second] = np.array([1.0, 0.0, 0.0])
    assert job.one(by_name[second], kernel) == second
    assert not (ws / "stereo" / dense.PAIR_FOLDER / f"{second}.geometric.bin").exists()


def test_the_split_keeps_the_parallax_floor():
    """Two partners: the depth map. One, its rays meeting at ``PAIR_MIN_PARALLAX`` or more: the pair map. One
    below the floor, or none: neither."""
    depth = np.full((40, 40), 10.0, np.float32)
    depth[:, 36:] = 0
    seen = np.full((40, 40), 2, np.uint8)
    angle = np.full((40, 40), 20.0, np.float32)
    seen[:, :12] = 1
    angle[:, :6] = dense.PAIR_MIN_PARALLAX - 0.1  # too narrow
    angle[:, 6:12] = dense.PAIR_MIN_PARALLAX
    seen[:, 12:16] = 0
    pair = dense._split_pairs(depth, seen, angle)
    assert (depth[:, :16] == 0).all() and (depth[:, 16:36] == 10.0).all()
    assert (pair[:, 6:12] == 10.0).all() and (pair[:, :6] == 0).all() and (pair[:, 12:] == 0).all()
    assert pair.dtype == np.float32
    # the rays more than ``PAIR_MAX_RAY`` from the vertical are refused: a camera looking 70 degrees from it, with a
    # field of 10 degrees upwards and downwards (focal 110 px, 40 rows)
    tilt = np.radians(70.0)
    down = np.array([0.0, np.sin(tilt), np.cos(tilt)])  # image y downwards: the rows below look nearer the ground
    k = (110.0, 110.0, 19.5, 19.5)
    depth = np.full((40, 40), 10.0, np.float32)
    seen = np.ones((40, 40), np.uint8)
    wide = np.full((40, 40), 20.0, np.float32)
    pair = dense._split_pairs(depth, seen, wide, k, down)
    rows = np.degrees(np.arctan((np.arange(40) - 19.5) / 110.0))  # of the middle column, upwards negative
    grazing = 70.0 - rows > dense.PAIR_MAX_RAY + 0.3
    kept = 70.0 - rows < dense.PAIR_MAX_RAY - 0.3
    assert grazing.sum() > 5 and kept.sum() > 20
    assert (pair[grazing, 19] == 0).all() and (pair[kept, 19] == 10.0).all() and (depth == 0).all()
    few = np.full((40, 40), 10.0, np.float32)
    seen = np.full((40, 40), 2, np.uint8)
    seen[:, :] = 2
    seen[0, :50] = 1
    assert dense._split_pairs(few, seen, angle) is None and (few[0] == 0).all()  # a handful of pixels: no map


def test_the_count_of_the_gpu_kernel_with_three_partners():
    """The GPU kernel computes in float32: its planes of two partners have two by the count but for a few pixels
    whose window ends on the very edge of a partner."""
    pytest.importorskip("ppg_core")
    from test_native import _plane_views

    gpu = dense._native.kernel("gpu_patchmatch_depth")
    if gpu is None or not dense._native.gpu_devices(None):
        pytest.skip("no GPU kernel")
    ref, _truth, k, sources, _normal = _plane_views()
    sources = sources[:3]
    half, step = dense.PATCHMATCH_WINDOW
    depth, normals, _ = gpu(ref, k, sources, (1.0, 4.0), iterations=4, max_cost=0.5, min_views=2, half_window=half,
                            step=step, device=dense._native.gpu_devices(None)[0])
    seen, _ = dense._window_views(depth, normals, k, sources, half)
    valid = depth > 0
    assert valid.mean() > 0.3 and (seen[valid] >= 2).mean() > 0.999 and seen.max() <= 3


def test_the_count_in_blocks_of_rows(monkeypatch):
    depth, normals, k, sources = _flat()
    whole = dense._window_views(depth, normals, k, sources, 8)
    monkeypatch.setattr(dense, "WINDOW_BLOCK", 3 * depth.shape[1])  # three rows at a time
    parts = dense._window_views(depth, normals, k, sources, 8)
    assert (whole[0] == parts[0]).all() and np.array_equal(whole[1], parts[1])


# ---------------------------------------------------------------- the fusion: cancelled, failed
def _fusions(monkeypatch, ch, second):
    """``build_point_cloud`` of ``ch`` with a fusion that gives a small cloud for the depth maps and does
    ``second`` for the pair maps; returns the cloud of the depth maps."""
    ws = ch.data_dir / "dense"
    folder = ws / "stereo" / dense.PAIR_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "a.geometric.bin").write_bytes(b"1&1&1&\x00\x00\x00\x00")
    ch.meta["dense"]["pairs"] = True
    ch.meta["dense"]["pair_points"] = 77  # of an earlier fusion
    rng = np.random.default_rng(1)
    first = PointCloud(rng.uniform(0, 1, (500, 3)), np.zeros((500, 3), np.uint8), np.zeros((500, 3), np.float32),
                       confidence=np.full(500, 3, np.uint8))

    def fusion(chunk, ws, min_pixels, device, progress, folder="depth_maps"):
        return first if folder == "depth_maps" else second()

    monkeypatch.setattr(dense, "gpu_fusion_device", lambda gpu: 0)
    monkeypatch.setattr(dense, "_gpu_fusion", fusion)
    return first


def test_a_cancellation_while_the_pair_maps_are_fused_stops_the_step(processed, tmp_path, monkeypatch):
    ch = _copy(processed, tmp_path)
    ch.meta["dense"]["fusion"] = "before"  # what fused it first, whatever the machine has
    before, meta = len(ch.point_cloud), repr(sorted((k, v) for k, v in ch.meta.items() if k != "dense"))

    def cancelled():
        raise Cancelled("cancelled")

    _fusions(monkeypatch, ch, cancelled)
    with pytest.raises(Cancelled):
        dense._fuse_pairs(ch, ch.data_dir / "dense", 0, lambda *a, **k: None)
    with pytest.raises(Cancelled):
        ch.build_point_cloud()
    assert before > 500 and len(ch.point_cloud) == before  # the chunk keeps its cloud, not the 500 points of now
    assert repr(sorted((k, v) for k, v in ch.meta.items() if k != "dense")) == meta  # nor is it said rebuilt
    assert ch.meta["dense"].get("fusion") == "before"  # and no fusion, COLMAP's or another, was started in its place


def test_a_failure_of_the_pair_maps_keeps_the_cloud_of_the_gpu(processed, tmp_path, monkeypatch, caplog):
    ch = _copy(processed, tmp_path)

    def broken():
        raise ValueError("unreadable pair map")

    first = _fusions(monkeypatch, ch, broken)
    with caplog.at_level(logging.WARNING, logger="pyarchinit_photogrammetry"):
        pc = ch.build_point_cloud()
    assert len(pc) == len(first) and np.array_equal(pc.xyz, first.xyz)  # not COLMAP's fusion all over again
    assert ch.meta["dense"]["fusion"] == "gpu" and "pair_points" not in ch.meta["dense"]
    assert any("unreadable pair map" in r.getMessage() for r in caplog.records)

    def nothing():
        raise dense.NoPoints("no pixel agrees")

    _fusions(monkeypatch, ch, nothing)  # no pixel of two pair maps agrees: no failure, no points
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="pyarchinit_photogrammetry"):
        assert len(ch.build_point_cloud()) == len(first)
    assert "pair_points" not in ch.meta["dense"] and not caplog.records

    far = PointCloud(first.xyz + 1000.0, np.zeros((500, 3), np.uint8), np.zeros((500, 3), np.float32),
                     confidence=np.full(500, 2, np.uint8))
    _fusions(monkeypatch, ch, lambda: far)
    assert len(ch.build_point_cloud()) == 1000 and ch.meta["dense"]["pair_points"] == 500
    ch.meta["dense"]["pairs"] = False  # maps made without the choice (an older project): never read
    assert len(ch.build_point_cloud()) == 500 and "pair_points" not in ch.meta["dense"]


def test_points_of_pairs_that_are_not_numbers_are_dropped():
    chunk = ppg.Document().add_chunk()
    cloud = PointCloud(np.random.default_rng(0).uniform(0, 10, (2000, 3)))
    xyz = np.array([[50.0, 5.0, 0.0], [np.nan, 5.0, 0.0], [60.0, np.inf, 0.0], [5.0, 5.0, 0.0]])
    kept = dense._new_ground(chunk, cloud, PointCloud(xyz), cell=1.0)
    assert len(kept) == 1 and kept.xyz[0, 0] == 50.0


# ---------------------------------------------------------------- the nodes of the network
def test_the_nodes_are_told_what_the_main_program_chose(processed, monkeypatch):
    """Every unit of depth maps carries the choice (and, with pair maps, the version: a node of another version
    refuses the unit and this program makes it), and a node passes it to its job instead of asking its own GPU."""
    from pyarchinit_photogrammetry import __version__
    from pyarchinit_photogrammetry.engine import nodes

    if not dense.patchmatch_available():
        pytest.skip("native core without PatchMatch")
    _doc, ch, _ = processed
    ws = ch.data_dir / "dense"
    saved = dict(ch.meta["dense"])
    sent = []

    def run(files_dir, units, progress, what, gpu=None, project_path=None, local=None):
        sent.extend(units)
        return []

    monkeypatch.setattr(nodes, "wanted", lambda files_dir: [{"name": "other"}])
    monkeypatch.setattr(nodes, "DEPTH_UNIT_PHOTOS", 2)
    monkeypatch.setattr(nodes, "run", run)
    monkeypatch.setattr(nodes, "forget", lambda files_dir, names: None)
    try:
        for wanted in (True, False):
            sent.clear()
            monkeypatch.setattr(dense, "pair_maps_wanted", lambda chunk, gpu, filter_mode="moderate": wanted)
            with pytest.raises(RuntimeError, match="no depth map"):
                dense._patchmatch_depth_maps(ch, ws, "moderate", dense.as_progress(None))
            assert len(sent) > 1 and all(u["pairs"] is wanted for u in sent)
            assert all(u.get("version") == (__version__ if wanted else None) for u in sent)
            assert ch.meta["dense"]["pairs"] is wanted
    finally:
        ch.meta["dense"] = saved
    # the node
    got = {}

    class Job:
        def run(self, ids, gpu=None):
            return []

    def job(chunk, ws, filter_mode, iterations, init, pairs=False):
        got["pairs"] = pairs
        return Job()

    monkeypatch.setattr(dense, "patchmatch_job", job)
    payload = {"project": str(_doc.path), "chunk_dir": ch.data_dir.name, "workspace": str(ws),
               "filter_mode": "moderate", "iterations": 4, "init": True, "image_ids": []}
    monkeypatch.setattr(dense, "gpu_fusion_device", lambda gpu: 0)  # the node has a GPU: it does not matter
    nodes.depth_unit(dict(payload), [], None)
    assert got["pairs"] is False  # a unit of a program that makes no pair maps
    nodes.depth_unit(dict(payload, pairs=True), [], None)
    assert got["pairs"] is True
