"""Patches of the orthomosaic and of the texture: inside a polygon the colours come from the
photos chosen by hand. Every photo is replaced by a plain colour of its own, so the colour of a
pixel tells which photo it comes from."""
from __future__ import annotations

import hashlib
import shutil

import numpy as np
import pytest
import rasterio

from pyarchinit_photogrammetry.engine import patches as P


def _copy(processed, tmp_path, name="copia"):
    import pyarchinit_photogrammetry as ppg

    doc, _ch, _ = processed
    d = tmp_path / name
    d.mkdir()
    shutil.copy2(doc.path, d / doc.path.name)
    shutil.copytree(doc.files_dir, d / doc.files_dir.name)
    shutil.copytree(doc.path.parent / "photos", d / "photos")
    out = ppg.Document.open(d / doc.path.name)
    return out, out.chunk


def _colour_of(key: int) -> tuple[int, int, int]:
    """A colour (BGR) of its own for every photo."""
    rng = np.random.default_rng(1000 + int(key))
    return tuple(int(v) for v in rng.integers(30, 226, 3))


@pytest.fixture
def plain_photos(monkeypatch):
    """Every photo read by the engines is a plain colour of its own."""
    from pyarchinit_photogrammetry.engine import ortho, visibility

    def fake(cam, flags=None):
        s = cam._chunk_sensor
        return np.full((s.height, s.width, 3), _colour_of(cam.key), np.uint8)

    monkeypatch.setattr(ortho, "read_photo", fake)
    monkeypatch.setattr(visibility, "read_photo", fake)
    return fake


def _prepare(ch):
    for cam in ch.cameras:
        cam._chunk_sensor = ch.sensor(cam)


def _read(path):
    with rasterio.open(path) as src:
        return src.read(), src.transform


def _cells(transform, shape, geom, inside: bool, margin: float):
    """Cells whose centre is inside ``geom`` shrunk (or outside it grown) by ``margin``."""
    from shapely import contains_xy

    rows, cols = np.mgrid[0:shape[0], 0:shape[1]]
    x = transform.c + (cols + 0.5) * transform.a
    y = transform.f + (rows + 0.5) * transform.e
    if inside:
        return contains_xy(geom.buffer(-margin), x, y)
    return ~contains_xy(geom.buffer(margin), x, y)


def _area(ch, frac=0.3):
    with rasterio.open(ch.orthomosaic_path) as src:
        b = src.bounds
    cx, cy = (b.left + b.right) / 2, (b.bottom + b.top) / 2
    hw, hh = frac * (b.right - b.left) / 2, frac * (b.top - b.bottom) / 2
    return [[cx - hw, cy - hh], [cx + hw, cy - hh], [cx + hw * 0.6, cy + hh], [cx - hw, cy + hh * 0.8]]


def test_assigned_photo_inside_the_polygon_only(processed, tmp_path, plain_photos):
    from shapely.geometry import Polygon

    _doc, ch = _copy(processed, tmp_path)
    _prepare(ch)
    ch.build_orthomosaic(resolution=0.01, tone_sigma=0)  # the plain colour of a photo tells it: not levelled
    before, tr = _read(ch.orthomosaic_path)
    poly = _area(ch)
    ranked = P.photos_for_area(ch, poly)
    assert ranked and ranked == sorted(ranked, key=lambda d: -d["coverage"] * d["score"])
    assert abs(sum(d["used"] for d in ranked) - 1.0) < 0.05  # the photos the orthomosaic uses now
    # a photo that frames most of it but is hardly used there now (the walls of the trench
    # hide a part of the area from every photo)
    pick = max((d for d in ranked if d["used"] < 0.2), key=lambda d: d["coverage"] * d["visible"])
    assert pick["coverage"] * pick["visible"] > 0.8
    patch = P.add_patch(ch, poly, [pick["label"]])
    assert patch["id"] == "p1" and P.changed_patches(ch) == [patch]
    assert ch.ortho_patches == [patch] == P.patches(ch, frame=None)  # the plan's list
    P.update_orthomosaic(ch)
    after, _ = _read(ch.orthomosaic_path)
    geom = Polygon(poly)
    inside = _cells(tr, after.shape[1:], geom, True, 0.02) & (after[3] == 255)
    assert inside.sum() > 500
    want = _colour_of(ch.camera(pick["label"]).key)  # BGR
    got = after[:3, inside].T[:, ::-1]
    assigned = np.abs(got.astype(int) - want).max(axis=1) <= 1
    assert assigned.mean() > 0.75
    # the cells that photo does not see are made as without the patch
    assert np.array_equal(after[:, inside][:, ~assigned], before[:, inside][:, ~assigned])
    outside = _cells(tr, after.shape[1:], geom, False, 0.02)
    assert np.array_equal(after[:, outside], before[:, outside])  # the rest of the file as it was
    assert P.changed_patches(ch) == []
    # a new build applies the patch the same way, pixel for pixel
    rebuilt, _ = _read(ch.build_orthomosaic(resolution=0.01, tone_sigma=0))
    assert np.array_equal(rebuilt, after)
    # taking the patch away gives the orthomosaic back
    P.remove_patch(ch, "p1")
    P.update_orthomosaic(ch)
    again, _ = _read(ch.orthomosaic_path)
    assert np.array_equal(again, before)


def test_excluded_photo_is_left_out(processed, tmp_path, plain_photos):
    from shapely.geometry import Polygon

    _doc, ch = _copy(processed, tmp_path)
    _prepare(ch)
    ch.build_orthomosaic(resolution=0.01, tone_sigma=0)  # the plain colour of a photo tells it: not levelled
    before, tr = _read(ch.orthomosaic_path)
    poly = _area(ch, 0.4)
    most = max(P.photos_for_area(ch, poly), key=lambda d: d["used"])
    assert most["used"] > 0.05
    colour = np.array(_colour_of(ch.camera(most["label"]).key))
    geom = Polygon(poly)
    inside = _cells(tr, before.shape[1:], geom, True, 0.02) & (before[3] == 255)

    def share(img):
        return float((np.abs(img[:3, inside].T[:, ::-1].astype(int) - colour).max(axis=1) <= 1).mean())

    assert share(before) > 0.05
    P.add_patch(ch, poly, [most["label"]], mode="exclude")
    P.update_orthomosaic(ch)
    after, _ = _read(ch.orthomosaic_path)
    assert share(after) == 0.0
    assert (after[3, inside] == 255).mean() > 0.99  # the other photos fill it
    outside = _cells(tr, after.shape[1:], geom, False, 0.02)
    assert np.array_equal(after[:, outside], before[:, outside])


def test_orthomosaic_of_another_program_is_never_changed(processed, tmp_path, plain_photos):
    from shapely.geometry import Polygon

    _doc, ch = _copy(processed, tmp_path)
    _prepare(ch)
    ch.build_orthomosaic(resolution=0.01)
    other = tmp_path / "metashape" / "ortofoto.tif"
    other.parent.mkdir()
    shutil.move(str(ch.orthomosaic_path), other)
    ch._set_product("orthomosaic", other)
    ch.meta["orthomosaic"] = {}  # as imported: nothing about how it was made
    digest = hashlib.sha256(other.read_bytes()).hexdigest()
    original, tr = _read(other)
    poly = _area(ch)
    pick = P.photos_for_area(ch, poly)[0]
    P.add_patch(ch, poly, [pick["label"]])
    path = P.update_orthomosaic(ch)
    assert path == ch.own_product_path("orthomosaic") == ch.orthomosaic_path
    assert hashlib.sha256(other.read_bytes()).hexdigest() == digest
    after, _ = _read(path)
    outside = _cells(tr, after.shape[1:], Polygon(poly), False, 0.02)
    assert np.array_equal(after[:, outside], original[:, outside])
    assert not np.array_equal(after, original)
    # without the patch: the pixels of the other program again, everywhere
    P.clear_patches(ch)
    P.update_orthomosaic(ch)
    restored, _ = _read(path)
    assert np.array_equal(restored, original)
    assert hashlib.sha256(other.read_bytes()).hexdigest() == digest


def test_preview_from_one_photo(processed, tmp_path, plain_photos):
    _doc, ch = _copy(processed, tmp_path)
    _prepare(ch)
    poly = _area(ch, 0.2)
    pick = P.photos_for_area(ch, poly)[0]
    rgba, bounds = P.preview_area(ch, poly, [pick["label"]], max_side=120)
    assert max(rgba.shape[:2]) == 120 and bounds[0] < poly[0][0]
    seen = rgba[..., 3] == 255
    assert seen.mean() > 0.5
    want = _colour_of(ch.camera(pick["label"]).key)[::-1]  # RGB
    assert (np.abs(rgba[seen, :3].astype(int) - want).max(axis=1) <= 1).mean() > 0.99


def test_texture_faces_from_the_chosen_photo(processed, tmp_path, plain_photos):
    import cv2

    from pyarchinit_photogrammetry.io.mesh_ply import read_mesh

    _doc, ch = _copy(processed, tmp_path)
    _prepare(ch)
    tex = ch.product_path("model_textured")
    before = cv2.imread(str(tex))
    poly = _area(ch, 0.3)
    inside = P.faces_in_polygon(ch, poly)
    mesh = read_mesh(ch.product_path("model"))
    tri = ch.to_world(mesh.xyz)[mesh.faces[inside]]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    faces = inside[n[:, 2] / np.linalg.norm(n, axis=1) > 0.5]  # the floor of the trench, seen from above
    assert len(faces) > 100
    ranked = P.photos_for_faces(ch, faces)
    picks = [d["label"] for d in ranked[:2]]  # the best two (from above, close) see most of the floor
    result = P.retexture(ch, picks, faces=faces)
    assert result["faces"] == len(faces) and result["coloured"] > 0.6 * len(faces)  # walls hide the rest
    after = cv2.imread(str(ch.product_path("model_textured")))
    h, w = after.shape[:2]

    def texels(face_ids):
        uv = mesh.texcoords[face_ids].reshape(-1, 3, 2).astype(float)
        tri = np.stack([uv[..., 0] * w, (1 - uv[..., 1]) * h], -1)
        _f, cols, rows, _b = P._texels(tri, w, h, margin=-0.75)  # well inside the faces
        return rows, cols

    rows, cols = texels(faces)
    colours = np.array([_colour_of(ch.camera(label).key) for label in picks])
    dist = np.abs(after[rows, cols].astype(int)[:, None, :] - colours[None]).max(axis=2).min(axis=1)
    assert (dist <= 8).mean() > 0.8 * result["coloured"] / len(faces)  # one of the chosen photos (JPEG)
    others = np.setdiff1d(np.arange(len(mesh.faces)), faces)[::50]
    rows, cols = texels(others)
    assert np.abs(after[rows, cols].astype(int) - before[rows, cols].astype(int)).mean() < 3
    assert ch.meta["texture"]["patches"][-1]["photos"] == sorted(picks)


def test_patch_on_the_ground_around_the_area_fills_holes_of_the_dem(processed, tmp_path, plain_photos):
    from shapely import contains_xy
    from shapely.geometry import Polygon

    _doc, ch = _copy(processed, tmp_path)
    _prepare(ch)
    poly = _area(ch, 0.3)
    geom = Polygon(poly)
    # a hole in the DEM inside the area (no data where a tree or a vehicle confused the DEM)
    with rasterio.open(ch.dem_path, "r+") as dem:
        z = dem.read(1)
        t = dem.transform
        rows, cols = np.mgrid[0:z.shape[0], 0:z.shape[1]]
        hole = contains_xy(geom.buffer(-0.25 * np.sqrt(geom.area)), t.c + (cols + 0.5) * t.a, t.f + (rows + 0.5) * t.e)
        assert hole.sum() > 20
        z[hole] = dem.nodata if dem.nodata is not None else np.nan
        dem.write(z, 1)
    ch.build_orthomosaic(resolution=0.01)
    before, tr = _read(ch.orthomosaic_path)
    rows, cols = np.mgrid[0:before.shape[1], 0:before.shape[2]]
    x, y = tr.c + (cols + 0.5) * tr.a, tr.f + (rows + 0.5) * tr.e
    in_hole = contains_xy(geom.buffer(-0.3 * np.sqrt(geom.area)), x, y)
    assert (before[3, in_hole] == 0).mean() > 0.95  # no surface, no orthophoto
    pick = P.photos_for_area(ch, poly)[0]
    patch = P.add_patch(ch, poly, [pick["label"]], surface="ground")
    assert patch["surface"] == "ground"
    P.update_orthomosaic(ch)
    after, _ = _read(ch.orthomosaic_path)
    assert (after[3, in_hole] == 255).mean() > 0.95  # the ground around the area fills it
    want = _colour_of(ch.camera(pick["label"]).key)
    got = after[:3, in_hole & (after[3] == 255)].T[:, ::-1]
    assert (np.abs(got.astype(int) - want).max(axis=1) <= 1).mean() > 0.95
    outside = ~contains_xy(geom.buffer(0.02), x, y)
    assert np.array_equal(after[:, outside], before[:, outside])
    # the ground is the surface along the polygon, smooth inside
    prep = P.prepare(ch, [patch], ch.aligned_cameras)[0]
    from pyarchinit_photogrammetry.engine.ortho import _DemSurface, _surface_heights

    surf = _DemSurface(ch.dem_path, 0.01)
    prep.ground_from(lambda a, b: _surface_heights(surf, a, b), 0.01)
    bx, by, bz = prep.ground
    assert np.allclose(prep.ground_heights(bx, by), bz, atol=1e-6)
    inner = prep.ground_heights(x[in_hole][::50], y[in_hole][::50])
    assert inner.min() >= bz.min() - 1e-9 and inner.max() <= bz.max() + 1e-9


def test_previews_show_the_result_of_each_photo(processed, tmp_path, plain_photos):
    from shapely import contains_xy
    from shapely.geometry import Polygon

    _doc, ch = _copy(processed, tmp_path)
    _prepare(ch)
    ch.build_orthomosaic(resolution=0.01)
    poly = _area(ch, 0.25)
    ranked = P.photos_for_area(ch, poly)[:3]
    imgs, now, bounds = P.previews(ch, poly, [d["label"] for d in ranked], max_side=100)
    assert set(imgs) == {(d["label"], s) for d in ranked for s in P.SURFACES}
    h, w = now.shape[:2]
    res = (bounds[2] - bounds[0]) / w
    rows, cols = np.mgrid[0:h, 0:w]
    inside = contains_xy(Polygon(poly), bounds[0] + (cols + 0.5) * res, bounds[3] - (rows + 0.5) * res)
    for d in ranked:
        img = imgs[(d["label"], "dem")]
        assert np.array_equal(img[~inside], now[~inside])  # outside the area: the orthomosaic as it is
        seen = inside & (img[..., 3] == 255)
        want = _colour_of(ch.camera(d["label"]).key)[::-1]
        assert (np.abs(img[seen, :3].astype(int) - want).max(axis=1) <= 1).mean() > 0.99


def test_command_line(processed, tmp_path):
    """ppg patch: the photos of an area, a patch on the ground, the list, and back without it."""
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc, ch = _copy(processed, tmp_path)
    project = str(doc.path)
    before, _ = _read(ch.orthomosaic_path)
    poly = np.array(_area(ch, 0.3))
    lo, hi = poly.min(axis=0), poly.max(axis=0)
    box = f"{lo[0]},{lo[1]},{hi[0]},{hi[1]}"
    run = CliRunner()

    def ok(*args):
        r = run.invoke(app, list(args))
        assert r.exit_code == 0, r.output + repr(r.exception)
        return r.output

    out = ok("patch", project, "--bbox", box, "--suggest")
    best = out.splitlines()[0].split(":")[0]
    assert "frames" in out and ch.camera(best)
    out = ok("patch", project, "--bbox", box, "--photos", best, "--ground", "--texture")
    assert "patch p1" in out and "texture:" in out
    out = ok("patch", project, "--list")
    assert out.startswith(f"p1: only {best} on the ground")
    after, _ = _read(ch.orthomosaic_path)
    assert not np.array_equal(after, before)
    ok("patch", project, "--remove", "all")
    assert ok("patch", project, "--list") == ""
    again, _ = _read(ch.orthomosaic_path)
    assert np.array_equal(again, before)


def test_photos_of_a_tiny_part_far_from_a_big_one(processed):
    """Every part of a selection of several polygons is sampled: a part smaller than a cell of the grid of the whole
    selection still counts (each part on a grid of its own), so the photos of a part alone are among those of the
    selection, and the shares stay shares of the area (a tiny part weighs little)."""
    from shapely.geometry import MultiPolygon, box

    _doc, ch, _ = processed
    with rasterio.open(ch.orthomosaic_path) as src:
        b = src.bounds
    w, h = b.right - b.left, b.top - b.bottom
    big = box(b.left + 0.05 * w, b.bottom + 0.05 * h, b.left + 0.35 * w, b.bottom + 0.35 * h)
    side = w / 400  # far smaller than a cell of the grid of both (1/32 of their extent)
    tiny = box(b.right - 0.06 * w, b.top - 0.06 * h, b.right - 0.06 * w + side, b.top - 0.06 * h + side)
    alone = {d["key"] for d in P.photos_for_area(ch, tiny, limit=100_000) if d["coverage"] > 0}
    assert alone
    rows = P.photos_for_area(ch, MultiPolygon([big, tiny]), limit=100_000)
    both = {d["key"] for d in rows if d["coverage"] > 0}
    assert alone <= both
    assert both == {d["key"] for d in P.photos_for_area(ch, MultiPolygon([big, tiny]), limit=100_000)
                    if d["coverage"] > 0}  # the same answer each time
    only_tiny = alone - {d["key"] for d in P.photos_for_area(ch, big, limit=100_000) if d["coverage"] > 0}
    for d in rows:  # a photo that frames only the tiny part frames a tiny share of the selection
        assert 0 <= d["coverage"] <= 1 and 0 <= d["used"] <= 1
        if d["key"] in only_tiny:
            assert d["coverage"] < 0.01


def test_a_part_half_off_the_surface_weighs_its_covered_half(processed):
    """Every sample stands for its cell: a part of a selection half off the surface (beyond the model) weighs the half
    the surface covers, as on one grid, not its whole area."""
    import threading

    from shapely.geometry import box

    from pyarchinit_photogrammetry.engine.visibility import raycaster_for_chunk, readable_cameras

    _doc, ch, _ = processed
    with rasterio.open(ch.orthomosaic_path) as src:
        b = src.bounds
    w, h = b.right - b.left, b.top - b.bottom
    cams, _bad = readable_cameras(ch, True)
    raycaster, lock = raycaster_for_chunk(ch), threading.Lock()
    inside = box(b.left + 0.3 * w, b.bottom + 0.3 * h, b.left + 0.4 * w, b.bottom + 0.4 * h)
    half = box(b.right - 0.1 * w, b.bottom + 0.3 * h, b.right + 0.1 * w, b.bottom + 0.4 * h)  # half beyond the edge
    full = P._area_samples(ch, inside, 32, None, cams, raycaster, lock)
    part = P._area_samples(ch, half, 32, None, cams, raycaster, lock)
    assert abs(full["weight"].sum() / inside.area - 1) < 0.1
    share = part["weight"].sum() / half.area
    assert 0.3 < share < 0.7, share


def test_the_photos_of_an_area_are_those_the_orthomosaic_looks_among(processed):
    """The photo the orthomosaic takes at the points of an area (the "used" share of the suggestions) was predicted
    among the photos whose footprint met the area at the median height of its points: on the trench a photo that saw
    points of a box of a metre was left out fifteen times in forty boxes, and such a point could take another photo
    than in the mosaic. The area looks among the photos as a tile of the orthomosaic does: every one that sees a point
    of it."""
    import threading

    from shapely.geometry import box

    from pyarchinit_photogrammetry.engine import ortho
    from pyarchinit_photogrammetry.engine.visibility import raycaster_for_chunk

    _doc, ch, _ = processed
    with rasterio.open(ch.orthomosaic_path) as src:
        b = src.bounds
    raycaster, lock = raycaster_for_chunk(ch), threading.Lock()
    rng = np.random.default_rng(0)
    missing, areas = [], 0
    for _ in range(40):
        side = rng.uniform(0.2, 1.2)
        x, y = rng.uniform(b.left, b.right - side), rng.uniform(b.bottom, b.top - side)
        s = P._area_samples(ch, box(x, y, x + side, y + side), 32, None, ch.aligned_cameras, raycaster, lock)
        if s is None:
            continue
        areas += 1
        near, ctx = {c.key for c in s["near"]}, s["ctx"]
        for cam in ctx.cams:
            _px, score = ortho._scores(ch, cam, s["pts"], ctx.centres, ctx.up_int, ctx.min_cos)
            if np.isfinite(score).any() and cam.key not in near:
                missing.append((round(x - b.left, 3), round(y - b.bottom, 3), cam.label))
    assert areas > 20
    assert not missing, f"photos that see points of an area left out of it: {missing[:8]}"
