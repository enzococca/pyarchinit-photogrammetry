"""The ground two photos of a survey from the air see: the pixels of a depth map whose window a single partner sees
are set apart (``dense.PAIR_FOLDER``) and fused on their own into points that only fill the ground the cloud of
three photos leaves empty."""
from __future__ import annotations

import shutil

import numpy as np
import pytest

import pyarchinit_photogrammetry as ppg
from pyarchinit_photogrammetry.core.pointcloud import PointCloud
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
    if not dense.patchmatch_available() or dense.gpu_fusion_device(None) is None:
        pytest.skip("native core without PatchMatch or no GPU for the fusion")
    doc, _, _ = processed
    d = tmp_path / "copia"
    d.mkdir()
    shutil.copy2(doc.path, d / doc.path.name)
    shutil.copytree(doc.files_dir, d / doc.files_dir.name)
    shutil.copytree(doc.path.parent / "photos", d / "photos")
    ch = ppg.Document.open(d / doc.path.name).chunk
    monkeypatch.setattr(dense, "aerial_survey", lambda chunk, aligned=True: True)
    ch.build_depth_maps(quality="medium", backend="patchmatch")
    ws = ch.data_dir / "dense"
    job = dense.patchmatch_job(ch, ws, "moderate", 4, True)
    assert job.pairs and job.views["min_views"] == 1
    pair_maps = sorted((ws / "stereo" / dense.PAIR_FOLDER).glob("*.bin"))
    assert pair_maps
    in_pairs = sum(int((dense.read_colmap_array(p) > 0).sum()) for p in pair_maps)
    in_maps = sum(int((dense.read_colmap_array(p) > 0).sum()) for p in (ws / "stereo" / "depth_maps").glob("*.bin"))
    assert 0 < in_pairs < in_maps
    for path in pair_maps:  # a pixel is in the depth map or in the pair map, never in both
        other = dense.read_colmap_array(ws / "stereo" / "depth_maps" / path.name)
        assert not ((dense.read_colmap_array(path) > 0) & (other > 0)).any()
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
    job = dense.patchmatch_job(ch, ch.data_dir / "dense", "moderate", 4, True) if dense.patchmatch_available() else None
    if job is None:
        pytest.skip("native core without PatchMatch")
    assert not job.pairs and job.views.get("min_views", 1) == 1
    assert not (ch.data_dir / "dense" / "stereo" / dense.PAIR_FOLDER).exists()
