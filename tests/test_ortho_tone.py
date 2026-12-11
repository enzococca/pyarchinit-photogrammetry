"""The tone of the photos levelled over metres in the seamless mosaic (``tone_sigma``): only there, never on the
values of a float source, recorded with the orthomosaic and off for the files made before it."""
from __future__ import annotations

import shutil

import cv2
import numpy as np
import pytest
import rasterio

from pyarchinit_photogrammetry.engine import colour, nodes, ortho, visibility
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


def _read(path):
    with rasterio.open(path) as src:
        return src.read()


@pytest.fixture
def uneven(processed, tmp_path, monkeypatch):
    """A copy of the trench whose photos are read with exposures 12 % apart, every other one darker: the seams the
    levelling has to take away."""
    real = visibility.read_photo

    def darker(cam, flags=None):
        img = real(cam) if flags is None else real(cam, flags)
        return np.clip(img * (0.88 if cam.key % 2 else 1.0), 0, 255).astype(np.uint8)

    monkeypatch.setattr(ortho, "read_photo", darker)
    _doc, ch = _copy(processed, tmp_path)
    return ch, tmp_path


def _build(ch, tmp_path, name, **kw):
    return _read(ortho.build_orthomosaic(ch, resolution=0.01, colour_correction=False, out_path=tmp_path / name,
                                         **kw))


def _low(img, ref) -> float:
    """Mean difference of the low frequencies of the grey image from ``ref``, after the overall exposure."""
    m = (img[3] == 255) & (ref[3] == 255)
    a, r = img[:3].astype(np.float32).mean(axis=0), ref[:3].astype(np.float32).mean(axis=0)
    a *= np.median(r[m]) / np.median(a[m])
    return float(np.abs(cv2.GaussianBlur(a, (0, 0), 4) - cv2.GaussianBlur(r, (0, 0), 4))[m].mean())


def test_only_the_seamless_mosaic_is_levelled(uneven, monkeypatch):
    ch, tmp = uneven
    flat = _build(ch, tmp, "flat.tif", tone_sigma=0)
    level = _build(ch, tmp, "level.tif")
    assert np.array_equal(flat[3], level[3])
    with monkeypatch.context() as m:  # the photos as they were taken, every one with the same exposure
        m.setattr(ortho, "read_photo", visibility.read_photo)
        even = _build(ch, tmp, "even.tif", tone_sigma=0)
    # the exposures of the photos met over metres: far nearer the mosaic of photos all exposed alike
    assert _low(level, even) < 0.5 * _low(flat, even)
    for blending in ("disabled", "average"):  # one photo per cell, or all of them: the same bit for bit
        assert np.array_equal(_build(ch, tmp, f"{blending}0.tif", blending=blending, tone_sigma=0),
                              _build(ch, tmp, f"{blending}1.tif", blending=blending))


def test_float_values_are_never_levelled(uneven):
    """Reflectance and temperatures: the values of the source as they are, whatever ``tone_sigma`` says."""
    ch, tmp = uneven

    def values(cam):
        return ortho.read_photo(cam).astype(np.float32) / 255.0

    a = _read(ortho.build_orthomosaic(ch, resolution=0.01, source=values, out_path=tmp / "a.tif", tone_sigma=0))
    b = _read(ortho.build_orthomosaic(ch, resolution=0.01, source=values, out_path=tmp / "b.tif"))
    assert np.array_equal(a, b, equal_nan=True)


def test_without_tone_the_levelling_is_never_made(uneven, monkeypatch):
    ch, tmp = uneven
    before = _build(ch, tmp, "before.tif", tone_sigma=0)

    def never(*_a, **_k):
        raise AssertionError("levelled with tone_sigma 0")

    monkeypatch.setattr(ortho, "_Tone", never)
    assert np.array_equal(_build(ch, tmp, "after.tif", tone_sigma=0), before)


def test_the_tone_is_recorded_and_old_files_read_as_without_it():
    assert ortho.stored_tone(None) == 0.0
    assert ortho.stored_tone({"blending": "mosaic", "blend_sigma": 8.0}) == 0.0  # made before the levelling
    assert ortho.stored_tone({"blending": "mosaic", "blend_sigma": 8.0, "tone_sigma": 64.0}) == 64.0
    assert ortho.stored_tone({"blending": "disabled", "tone_sigma": 64.0}) == 0.0
    assert ortho.stored_tone({"blending": "mosaic", "tone_sigma": 64.0}) == 0.0  # before the seamless mosaic


def test_context_levels_the_mosaic_of_colours_only(processed):
    _doc, ch, _ = processed
    surf = ortho._surface(ch, 0.01, "dem", None, None)

    def ctx(**kw):
        return ortho._context(ch, 0.01, ch.aligned_cameras, surf, None, **kw)

    assert ctx(tone_sigma=64.0).tone_sigma == 64.0
    assert ctx().tone_sigma == 0.0  # off unless asked (previews, elevations, texture of a terrain)
    assert ctx(blending="disabled", tone_sigma=64.0).tone_sigma == 0.0
    assert ctx(blending="average", tone_sigma=64.0).tone_sigma == 0.0
    assert ctx(tone_sigma=64.0, float_output=True).tone_sigma == 0.0


def test_command_line_width_in_metres(processed, tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc, ch = _copy(processed, tmp_path)
    run = CliRunner()
    r = run.invoke(app, ["ortho", str(doc.path), "--resolution", "0.01", "--tone-width", "0.5"])
    assert r.exit_code == 0, r.output + repr(r.exception)
    import pyarchinit_photogrammetry as ppg

    meta = ppg.Document.open(doc.path).chunk.meta["orthomosaic"]
    assert meta["tone_sigma"] == pytest.approx(50.0)
    r = run.invoke(app, ["ortho", str(doc.path), "--resolution", "0.01", "--tone-width", "0"])
    assert r.exit_code == 0, r.output + repr(r.exception)
    assert ppg.Document.open(doc.path).chunk.meta["orthomosaic"]["tone_sigma"] == 0.0


def _ctx(ch, res=0.01, cams=None, **kw):
    """A context of the orthomosaic on the DEM, without occlusions (no mesh): enough for the coarse grid."""
    surf = ortho._surface(ch, res, "dem", None, None)
    return ortho._context(ch, res, list(ch.aligned_cameras if cams is None else cams), surf, None, **kw)


def _whole(ctx):
    return ortho._Tone(ctx, 0, 0, *ctx.shape)


def test_a_patch_is_levelled_as_the_mosaic_around_it(uneven):
    """The cells of a patch take the gain of their photo as every other cell does: a patch drawn with the photo the
    mosaic takes there anyway leaves the orthophoto as it was, with no outline of the polygon (the cells of a patch
    left as their photo is were 5-7 levels off the levelled mosaic around them)."""
    from shapely import contains_xy
    from shapely.geometry import Polygon

    ch, _tmp = uneven
    ch.build_orthomosaic(resolution=0.01, colour_correction=False)
    before = _read(ch.orthomosaic_path)
    with rasterio.open(ch.orthomosaic_path) as src:
        b, tr = src.bounds, src.transform
    cx, cy = (b.left + b.right) / 2, (b.bottom + b.top) / 2
    hw, hh = 0.15 * (b.right - b.left), 0.15 * (b.top - b.bottom)
    poly = [[cx - hw, cy - hh], [cx + hw, cy - hh], [cx + hw, cy + hh], [cx - hw, cy + hh]]
    most = max(P.photos_for_area(ch, poly), key=lambda d: d["used"])
    P.add_patch(ch, poly, [most["label"]])
    P.update_orthomosaic(ch)
    after = _read(ch.orthomosaic_path)
    rows, cols = np.mgrid[0:after.shape[1], 0:after.shape[2]]
    x, y = tr.c + (cols + 0.5) * tr.a, tr.f + (rows + 0.5) * tr.e
    inside = contains_xy(Polygon(poly).buffer(-0.03), x, y) & (after[3] == 255) & (before[3] == 255)
    assert inside.sum() > 1000

    def grey(img):
        return cv2.GaussianBlur(img[:3].astype(np.float32).mean(axis=0), (0, 0), 3)

    ratio = np.log(np.maximum(grey(after), 1) / np.maximum(grey(before), 1))[inside]
    assert np.median(np.abs(ratio)) < 0.01
    # the patches updated as a new build makes them, and taking the patch away gives the orthomosaic back
    assert np.array_equal(_read(ch.build_orthomosaic(resolution=0.01, colour_correction=False)), after)
    P.remove_patch(ch, "p1")
    P.update_orthomosaic(ch)
    assert np.array_equal(_read(ch.orthomosaic_path), before)


def test_footprints_over_a_range_of_heights(processed):
    """The photos of a box over a range of heights: every photo whose footprint meets it at some height between."""
    _doc, ch, _ = processed
    fp = _ctx(ch, 0.004).footprints
    z0 = float(np.median(fp.centres[:, 2])) - 2.0
    x0, y0 = fp.centres[:, 0].min(), fp.centres[:, 1].min()
    for box in ((x0, y0, x0 + 0.2, y0 + 0.2), (x0 + 1.0, y0 + 0.5, x0 + 1.1, y0 + 0.9)):
        both = set(fp.candidates(box, (z0 - 1.0, z0 + 0.8)).tolist())
        every = set()
        for z in np.linspace(z0 - 1.0, z0 + 0.8, 9):
            every |= set(fp.candidates(box, float(z)).tolist())
        assert every <= both and set(fp.candidates(box, z0).tolist()) <= both


def test_the_photo_of_a_coarse_point_does_not_depend_on_the_tile(processed, monkeypatch):
    """The coarse points of a tile take their photo among all the photos that could see them, not those whose
    footprint meets their box at the median height: on relief, near the edge of what the photos frame, a tile whose
    points lie mostly higher lost the photos of its lower points, and two tiles gave another photo - and another
    gain - at the same point."""
    _doc, ch, _ = processed
    res = 0.004
    base = _ctx(ch, res)
    r0, c0, n = 600, 1000, 64
    cx, cy = base.origin[0] + (c0 + n / 2) * res, base.origin[1] - (r0 + n / 2) * res
    far = [c for c, p in zip(base.cams, base.footprints.centres) if np.hypot(p[0] - cx, p[1] - cy) > 0.6]
    ctx = _ctx(ch, res, cams=far, tone_sigma=16.0)  # a coarse point every 2 cells: a small box
    step_x = base.origin[0] + 993 * res  # three quarters of the points one metre higher
    real = ortho._surface_heights
    monkeypatch.setattr(ortho, "_surface_heights", lambda s, x, y: real(s, x, y) + 1.0 * (np.asarray(x) > step_x))
    tone = ortho._Tone(ctx, r0, c0, n, n)
    _c, got, keys = ortho._paint(ctx, tone.pts, ctx.cams, want_choice=True, colours=False)
    assert got.sum() > 1000
    assert np.array_equal(tone.choice, np.where(got, keys, -1))


def _gains(tone, key):
    g = tone._gains(key)
    return None if g is None else np.log(g)


def test_a_shadow_in_one_photo_does_not_move_its_tone(uneven, monkeypatch):
    """Samples that differ from the mosaic by far more than an exposure (a shadow that moved, a vehicle, a photo
    out of register on a contrasted ground) are left out, not clipped: clipped at a factor of 2 they still pulled the
    tone of the photo by several per cent around them."""
    ch, _tmp = uneven
    ctx = _ctx(ch, tone_sigma=64.0)
    clean = _whole(ctx)
    key = int(np.bincount(clean.choice[clean.choice >= 0]).argmax())
    cam = next(c for c in ch.aligned_cameras if c.key == key)
    real = ortho.read_photo

    def shaded(c, flags=None):
        img = real(c)
        if c.key == key:
            img = img.copy()
            img[:, : img.shape[1] // 3] = (img[:, : img.shape[1] // 3] * 0.35).astype(np.uint8)
        return img

    monkeypatch.setattr(ortho, "read_photo", shaded)
    tone = _whole(_ctx(ch, tone_sigma=64.0))
    px, s = ortho._scores(ch, cam, tone.pts, ctx.centres, ctx.up_int, ctx.min_cos)
    lit = np.isfinite(s) & (px[:, 0] > ch.sensor(cam).width / 3 + 40)
    grid = np.zeros(tone.shape[0] * tone.shape[1], bool)
    grid[tone.at[lit]] = True
    cover = tone._difference(key)[1].reshape(-1) > 0.15
    keep = grid & cover
    assert keep.sum() > 50
    a, b = _gains(clean, key).reshape(-1, 3)[keep], _gains(tone, key).reshape(-1, 3)[keep]
    # 0.25 when clipped; what is left, next to the shadow only, is the share of the mean the other photos lose there
    assert np.abs(a - b).max() < 0.05 and np.median(np.abs(a - b)) < 0.005


def test_blown_and_black_pixels_are_told_before_the_correction(uneven, monkeypatch):
    """A sky blown in the photo stays blown when the correction makes it darker: its samples say nothing."""
    ch, _tmp = uneven
    real = ortho.read_photo

    def blown(c, flags=None):
        img = real(c).copy()
        img[: img.shape[0] // 2] = 255
        return img

    monkeypatch.setattr(ortho, "read_photo", blown)
    corr = colour.Correction(ch, {"gains": {str(c.key): [1.25, 1.25, 1.25] for c in ch.aligned_cameras}})
    ctx = _ctx(ch, tone_sigma=ortho.TONE_SIGMA, correction=corr)
    tone = _whole(ctx)
    cam = ch.aligned_cameras[0]
    px, s = ortho._scores(ch, cam, tone.pts, ctx.centres, ctx.up_int, ctx.min_cos)
    top = np.isfinite(s) & (px[:, 1] < ch.sensor(cam).height / 2 - 2)
    low = np.isfinite(s) & (px[:, 1] > ch.sensor(cam).height / 2 + 2)
    _log, ok = tone._sample(cam.key)
    assert top.sum() > 50 and not ok[top].any() and ok[low].mean() > 0.5


def test_the_correction_fades_where_a_photo_sees_little(uneven):
    """Where a photo sees only a few points of the smoothing around a point its correction fades to none, instead of
    resting on a couple of samples at its edge and then snapping to none."""
    ch, _tmp = uneven
    tone = _whole(_ctx(ch, tone_sigma=ortho.TONE_SIGMA))
    jumps = []
    for key in {int(k) for k in tone.choice if k >= 0}:
        g = _gains(tone, key)
        if g is not None:
            jumps += [np.abs(np.diff(g, axis=0)).max(), np.abs(np.diff(g, axis=1)).max()]
    # 0.1 when it snapped; the steepest now where the surface ends and the photos stop seeing
    assert jumps and max(jumps) < 0.03


def test_the_preview_of_a_patch_levels_over_the_same_metres(processed, monkeypatch):
    _doc, ch, _ = processed
    meta = dict(ch.meta["orthomosaic"], resolution=0.004, blending="mosaic", blend_sigma=8.0, tone_sigma=128.0)
    monkeypatch.setitem(ch.meta, "orthomosaic", meta)
    seen = {}

    def fake(chunk, origin, shape, resolution, **kw):
        seen.update(kw, resolution=resolution)
        return np.zeros((4, int(shape[0]), int(shape[1])), np.uint8)

    monkeypatch.setattr(ortho, "render_area", fake)
    x, y = ch.to_world(ch.point_cloud.xyz[:1])[0, :2]
    P.preview_area(ch, [[x - 0.3, y - 0.3], [x + 0.3, y - 0.3], [x + 0.3, y + 0.3], [x - 0.3, y + 0.3]])
    assert seen["resolution"] != 0.004
    assert seen["tone_sigma"] == pytest.approx(128.0 * 0.004 / seen["resolution"])


def test_command_line_refuses_a_negative_width_and_lets_the_texture_be(tmp_path):
    from engine_gaps_helpers import checker, grid_mesh, new_doc, textured_chunk
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc = new_doc(tmp_path)
    x0, y0 = 500000.0, 4400000.0
    xyz, f, uv = grid_mesh(x0, y0, x0 + 1.0, y0 + 1.0, 10, 10, z=lambda x, y: 10.0 + 0.0 * x)
    textured_chunk(doc, "Importato", xyz, f, uv, [checker(128, 128)], shift=(x0, y0, 50.0), crs="EPSG:32633")
    doc.save()
    run = CliRunner()
    r = run.invoke(app, ["ortho", str(doc.path), "--tone-width", "-1"])
    assert r.exit_code != 0 and "tone" in r.output.lower()
    r = run.invoke(app, ["ortho", str(doc.path), "--tone-width", "1.5"])  # no photo: from the texture, no width
    assert r.exit_code == 0, r.output + repr(r.exception)


def test_tiles_made_by_a_node_are_levelled_as_those_made_here(uneven, monkeypatch):
    """The width goes to the nodes with the other options: a node makes the same pixels."""
    ch, tmp = uneven
    spec = {}

    def share(ctx, tiles, put, progress, shared, **kw):
        spec.update(shared[1])
        ortho._run_tiles(ctx, tiles, ctx.workers, progress, put)

    monkeypatch.setattr(ortho, "_nodes_folder", lambda chunk, n: tmp)
    monkeypatch.setattr(ortho, "_share_tiles", share)
    here = _build(ch, tmp, "here.tif", tile=256, workers=1)
    assert spec["tone_sigma"] == ortho.TONE_SIGMA
    monkeypatch.setattr(nodes, "node_chunk", lambda root, state, mapping: (ch, {"ortho": spec}))
    node = ortho._node_context(tmp, "state", None)
    blocks = {}
    ortho._run_tiles(node, [(r, c) for r in range(0, here.shape[1], 256) for c in range(0, here.shape[2], 256)], 1,
                     ortho.as_progress(None), lambda r0, c0, block: blocks.__setitem__((r0, c0), block))
    there = np.zeros_like(here)
    for (r0, c0), block in blocks.items():
        there[:, r0:r0 + block.shape[1], c0:c0 + block.shape[2]] = block
    assert np.array_equal(there, here)
