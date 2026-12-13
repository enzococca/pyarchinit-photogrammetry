"""Stones by tiles: square tiles with an overlap, each mask kept by the tile whose core holds its centre, masks cut by
an inner tile border left to the neighbour, overlaps resolved smallest first, an area and a green filter. A fake
segmenter stands for SAM: no model, no network."""
from __future__ import annotations

import json
import math

import cv2
import numpy as np
import pytest
from shapely.geometry import Point, Polygon, box

from pyarchinit_photogrammetry.archaeo import stones as st
from pyarchinit_photogrammetry.engine.dem import write_geotiff

RES = 0.01
GREY, GREEN, GROUND = (90, 85, 80), (60, 140, 50), (230, 228, 225)


class DarkSegmenter:
    """SAM-like masks: every connected blob darker than the ground, one mask each. Records the images and options."""

    def __init__(self):
        self.shapes, self.options = [], []

    def segment_auto(self, image, **options):
        self.shapes.append(image.shape[:2])
        self.options.append(options)
        dark = (image.astype(int).sum(2) < 600).astype(np.uint8)
        n, lab = cv2.connectedComponents(dark)
        return [lab == i for i in range(1, n)]


def raster(tmp_path, width, height, disks, name="orto.tif"):
    """A north-up RGB GeoTIFF at RES with its top-left corner at (0, height * RES); ``disks``: (col, row, radius,
    colour) in pixels."""
    img = np.full((height, width, 3), GROUND, np.uint8)
    for c, r, rad, colour in disks:
        cv2.circle(img, (int(c), int(r)), int(rad), colour, -1)
    return write_geotiff(tmp_path / name, np.moveaxis(img, -1, 0), (0.0, height * RES), RES, None)


def world(c, r, height):
    return (c + 0.5) * RES, (height - r - 0.5) * RES


# two tiles of 384 px across 640 px (overlap 128: the second starts at 256), one tile down 384 px
W, H = 640, 384
SEAM = (310, 190, 20, GREY)  # whole in both tiles, its centre in the core of the first (the cores meet at 320)
CUT = (372, 100, 22, GREY)  # cut by the right border of the first tile (383), whole in the second
EDGE = (3, 300, 20, GREY)  # cut by the border of the raster: an outer border, kept as it is
PLAIN = [(100, 100, 18, GREY), (520, 250, 18, GREY), (335, 310, 15, GREY)]
DISKS = [SEAM, CUT, EDGE, *PLAIN]


@pytest.fixture
def two_tiles(tmp_path):
    return raster(tmp_path, W, H, DISKS)


def test_tile_cores():
    """The cores cover the area, each inside its tile, less half the overlap on the inner sides only; on a regular
    grid they meet edge to edge; the last tile, pulled back to end on the border, shares a band with its neighbour."""
    from shapely.ops import unary_union

    from pyarchinit_photogrammetry.ai.sam import _tiles

    margin = 64 * RES
    for bounds in [(0.0, 0.0, 6.4, 3.84), (0.0, 0.0, 10.03, 7.7), (2.0, 3.0, 2.5, 3.2), (0.0, 0.0, 9.0, 3.0)]:
        tiles = list(_tiles(bounds, RES, 384, 128))
        cores = st.tile_cores(tiles, bounds, margin)
        assert len(cores) == len(tiles)
        assert unary_union(cores).area == pytest.approx(box(*bounds).area, rel=1e-9)
        for c, t in zip(cores, tiles):
            assert c.within(box(*t).buffer(1e-9))
    regular = (0.0, 0.0, 8.96, 3.84)  # three tiles across (0, 2.56, 5.12 m): no tile pulled back
    tiles = list(_tiles(regular, RES, 384, 128))
    cores = st.tile_cores(tiles, regular, margin)
    assert len(tiles) == 3 and sum(c.area for c in cores) == pytest.approx(box(*regular).area, rel=1e-9)
    assert cores[0].bounds == pytest.approx((0.0, 0.0, 3.2, 3.84)) and cores[1].bounds[0] == pytest.approx(3.2)
    pulled = (0.0, 0.0, 6.0, 3.84)  # the second tile starts at 2.16 m, not 2.56: its core shares a band
    tiles = list(_tiles(pulled, RES, 384, 128))
    cores = st.tile_cores(tiles, pulled, margin)
    assert cores[0].intersection(cores[1]).area > 0


def test_cut_by_inner_border():
    bounds = (0.0, 0.0, 6.4, 3.84)
    first, second = (0.0, 0.0, 3.84, 3.84), (2.56, 0.0, 6.4, 3.84)
    m = np.zeros((384, 384), bool)
    m[100:120, 370:384] = True  # touches the right border
    assert st.cut_by_inner_border(m, first, bounds)  # the right side of the first tile is inside the area
    assert not st.cut_by_inner_border(m, second, bounds)  # the right side of the second is the border of the area
    left = np.zeros((384, 384), bool)
    left[100:120, 0:10] = True
    assert not st.cut_by_inner_border(left, first, bounds)
    assert st.cut_by_inner_border(left, second, bounds)
    top = np.zeros((384, 384), bool)
    top[0:5, 50:60] = True  # row 0 is the north side: the top of the area for a tile up to its top
    assert not st.cut_by_inner_border(top, first, bounds)
    assert st.cut_by_inner_border(top, (0.0, 0.0, 3.84, 3.0), (0.0, 0.0, 6.4, 3.84))
    inside = np.zeros((384, 384), bool)
    inside[100:120, 100:120] = True
    assert not st.cut_by_inner_border(inside, first, bounds)


def test_each_stone_kept_by_one_tile(two_tiles):
    seg = DarkSegmenter()
    found = st.stones_by_tiles(two_tiles, seg, resolution=RES, tile=384, min_size=0.08, max_size=1.0)
    assert len(seg.shapes) == 2 and all(s == (384, 384) for s in seg.shapes)
    assert len(found) == len(DISKS)
    for c, r, rad, _ in DISKS:
        p = Point(world(c, r, H))
        assert sum(g.contains(p) for g in found) == 1, (c, r)
    cut = next(g for g in found if g.contains(Point(world(CUT[0], CUT[1], H))))
    assert cut.area == pytest.approx(math.pi * (CUT[2] * RES) ** 2, rel=0.1)  # whole, from the second tile
    edge = next(g for g in found if g.contains(Point(world(EDGE[0], EDGE[1], H))))
    assert edge.area < 0.8 * math.pi * (EDGE[2] * RES) ** 2  # cut by the raster: kept as it is seen


def test_find_stones_by_tiles(two_tiles):
    stones = st.find_stones(two_tiles, DarkSegmenter(), min_size=0.08, max_size=1.0, resolution=RES, method="tiles",
                            tile=384)
    assert len(stones) == len(DISKS)
    for c, r, rad, _ in DISKS:
        assert sum(g.contains(Point(world(c, r, H))) for g in stones) == 1


def test_overlaps_smallest_first():
    big = Point(0, 0).buffer(0.3)
    small = Point(0.25, 0).buffer(0.1)
    out = st.resolve_overlaps([big, small], min_area=1e-4)
    assert len(out) == 2
    kept_small = next(g for g in out if g.area < 0.05)
    kept_big = next(g for g in out if g.area > 0.05)
    assert kept_small.equals(small)
    assert kept_big.intersection(small).area < 1e-9
    assert kept_big.area == pytest.approx(big.area - big.intersection(small).area, rel=1e-6)
    assert len(st.resolve_overlaps([big, big], min_area=1e-4)) == 1  # the same mask twice: kept once


@pytest.mark.parametrize("method", ["tiles", "merge"])
def test_only_the_stones_with_their_centre_in_the_area(two_tiles, method):
    area = Polygon([world(0, 0, H), world(300, 0, H), world(300, 383, H), world(0, 383, H)])  # the left part
    stones = st.find_stones(two_tiles, DarkSegmenter(), min_size=0.08, max_size=1.0, resolution=RES, method=method,
                            area=area)
    inside = [d for d in DISKS if d[0] < 300]
    assert len(stones) == len(inside)
    assert all(area.contains(g.centroid) for g in stones)


@pytest.mark.parametrize("method", ["tiles", "merge"])
def test_a_stone_across_the_edge_of_the_area_is_kept_whole(tmp_path, method):
    """The box searched is the area widened by the largest stone: a stone with its centre inside the area and its
    body across the edge is seen whole, and kept whole; a stone with its centre outside is left out."""
    disks = [(200, 200, 30, GREY), (235, 120, 25, GREY), (100, 100, 18, GREY)]
    path = raster(tmp_path, 640, 384, disks)
    x0, y1 = world(0, 0, 384)
    edge_x = (215 + 0.5) * RES  # the right edge of the area, across the first stone (cols 170-230, centre inside)
    area = box(x0 + 0.5, y1 - 3.0, edge_x, y1 - 0.5)  # also cuts through the second stone, whose centre is outside
    seg = DarkSegmenter()
    stones = st.find_stones(path, seg, min_size=0.08, max_size=1.0, resolution=RES, method=method, area=area)
    across = [g for g in stones if g.contains(Point(world(200, 200, 384)))]
    assert len(across) == 1
    assert across[0].area == pytest.approx(math.pi * (30 * RES) ** 2, rel=0.08)  # whole, not cut by the area
    assert across[0].bounds[2] > edge_x + 0.1  # it reaches beyond the edge of the area
    assert not any(g.contains(Point(world(235, 120, 384))) for g in stones)  # centre outside: left out
    assert len(stones) == 2


def test_large_stones_on_the_seams_are_kept(tmp_path, caplog):
    """A wall at 5 mm/px with stones up to 1.2 m: the tile grows (when not forced) so that the largest stone with its
    centre in a core is whole in that tile; a forced tile too small is raised, said in the log."""
    import logging

    res = 0.005
    centres = [(130 + 260 * k, 150 + 290 * (k % 2)) for k in range(7)]  # 1.1 m stones every 1.3 m, two rows
    img = np.full((600, 1950, 3), GROUND, np.uint8)
    for c, r in centres:
        cv2.circle(img, (c, r), 110, GREY, -1)
    path = write_geotiff(tmp_path / "muro.tif", np.moveaxis(img, -1, 0), (0.0, 600 * res), res, None)
    whole = math.pi * (110 * res) ** 2
    for tile in (None, 384):
        seg = DarkSegmenter()
        with caplog.at_level(logging.WARNING):
            stones = st.find_stones(path, seg, min_size=0.1, max_size=1.2, resolution=res, method="tiles", tile=tile)
        assert len(stones) == len(centres), tile
        assert all(g.area == pytest.approx(whole, rel=0.05) for g in stones)
        assert min(min(s) for s in seg.shapes) <= 600 and max(max(s) for s in seg.shapes) >= 2 * 1.2 / res
    assert "tile" in caplog.text.lower()  # the forced 384 was raised, and said
    assert st.tile_for(None, res, 1.2) >= 2 * math.ceil(1.2 / res) and st.tile_for(None, 0.0109, 1.0) == st.TILE
    assert st.tile_for(1024, res, 1.2) == 1024


def test_the_tile_never_passes_one_image(tmp_path, caplog):
    """SAM works on 1024 pixels: a tile the largest stone would need beyond that is not made. Under auto the merge
    scan (which joins the parts across its seams) takes over; under tiles the tile is 1024, said in the log."""
    import logging

    res = 0.002  # 1.2 m stones would need tiles of 1502 pixels
    img = np.full((300, 1300, 3), GROUND, np.uint8)
    for c in (150, 650, 1150):
        cv2.circle(img, (c, 150), 60, GREY, -1)
    path = write_geotiff(tmp_path / "fine.tif", np.moveaxis(img, -1, 0), (0.0, 300 * res), res, None)
    seg = DarkSegmenter()
    stones = st.find_stones(path, seg, min_size=0.1, max_size=1.2, resolution=res)  # auto
    assert len(stones) == 3
    assert seg.options[0].get("crop_n_layers") == 1  # the merge scan at "alta", not TILE_SAM
    assert max(max(s) for s in seg.shapes) <= st.ONE_IMAGE
    seg = DarkSegmenter()
    with caplog.at_level(logging.WARNING):
        stones = st.find_stones(path, seg, min_size=0.1, max_size=1.2, resolution=res, method="tiles")
    assert len(stones) == 3 and seg.options[0]["crop_n_layers"] == 0
    assert max(max(s) for s in seg.shapes) <= st.ONE_IMAGE
    assert "merge" in caplog.text
    assert st.tile_for(None, res, 1.2) == st.ONE_IMAGE and st.tile_for(4096, 0.01, 1.0) == st.ONE_IMAGE
    assert st.tile_for(None, 0.000625, 5.0) == st.ONE_IMAGE


def test_area_keeps_only_tiles_near_it(tmp_path):
    path = raster(tmp_path, 1400, 384, [(100, 100, 18, GREY), (1300, 100, 18, GREY)])
    seg = DarkSegmenter()
    area = Point(world(100, 100, 384)).buffer(0.5)
    stones = st.find_stones(path, seg, min_size=0.08, max_size=1.0, resolution=RES, method="tiles", area=area)
    assert len(stones) == 1 and len(seg.shapes) <= 2  # the far tiles are not read


def test_green_filter(tmp_path):
    disks = [(100, 100, 18, GREY), (250, 120, 18, GREEN), (150, 280, 20, GREY)]
    path = raster(tmp_path, 384, 384, disks)
    every = st.find_stones(path, DarkSegmenter(), min_size=0.08, max_size=1.0, resolution=RES, method="tiles")
    assert len(every) == 3
    green = st.excess_green(path, every)
    assert len(green) == 3
    plant = next(i for i, g in enumerate(every) if g.contains(Point(world(250, 120, 384))))
    assert green[plant] > 0.3 and all(abs(v) < 0.03 for i, v in enumerate(green) if i != plant)
    kept = st.find_stones(path, DarkSegmenter(), min_size=0.08, max_size=1.0, resolution=RES, method="tiles",
                          max_green=0.03)
    assert len(kept) == 2 and not any(g.contains(Point(world(250, 120, 384))) for g in kept)
    assert len(st.excess_green(path, [])) == 0


def test_sam_options_and_auto(tmp_path):
    small = raster(tmp_path, 400, 300, [(100, 100, 18, GREY)], "small.tif")
    seg = DarkSegmenter()
    st.find_stones(small, seg, min_size=0.08, max_size=1.0, resolution=RES)  # default: one image as before
    assert seg.shapes == [(300, 400)]
    seg = DarkSegmenter()
    st.find_stones(small, seg, min_size=0.08, max_size=1.0, resolution=RES, method="tiles", tile=256,
                   points_per_side=20, iou_threshold=0.6, stability_threshold=0.8)
    assert all(s[0] <= 256 and s[1] <= 256 for s in seg.shapes) and len(seg.shapes) == 6  # 3 x 2, overlap 125 px
    o = seg.options[0]
    assert (o["points_per_side"], o["pred_iou_thresh"], o["stability_score_thresh"], o["crop_n_layers"]) == \
        (20, 0.6, 0.8, 0)
    big = raster(tmp_path, 1100, 300, [(100, 100, 18, GREY), (900, 150, 18, GREY)], "big.tif")
    seg = DarkSegmenter()
    stones = st.find_stones(big, seg, min_size=0.08, max_size=1.0, resolution=RES)  # larger than one image: tiles
    assert len(stones) == 2 and max(max(s) for s in seg.shapes) <= st.TILE
    seg = DarkSegmenter()
    st.find_stones(small, seg, min_size=0.08, max_size=1.0, resolution=RES, method="merge", points_per_side=24,
                   iou_threshold=0.66)
    assert seg.options[0]["points_per_side"] == 24 and seg.options[0]["pred_iou_thresh"] == 0.66


def test_bad_parameters(two_tiles):
    with pytest.raises(ValueError):
        st.find_stones(two_tiles, DarkSegmenter(), method="nessuno")
    with pytest.raises(ValueError):
        st.find_stones(two_tiles, DarkSegmenter(), method="tiles", tile=16)


def test_cancel(two_tiles):
    from pyarchinit_photogrammetry.core.progress import Cancelled, Progress

    p = Progress()
    p.cancel()
    with pytest.raises(Cancelled):
        st.find_stones(two_tiles, DarkSegmenter(), min_size=0.08, resolution=RES, method="tiles", progress=p)


def test_read_area(tmp_path):
    from pyarchinit_photogrammetry.io import gpkg

    a, b = box(0, 0, 1, 1), box(2, 2, 3, 3)
    gj = tmp_path / "aree.geojson"
    gj.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {}, "geometry": g.__geo_interface__} for g in (a, b)]}))
    assert st.read_area(gj).area == pytest.approx(2.0)
    gp = gpkg.write_table(tmp_path / "aree.gpkg", "zone", "POLYGON", {"n": "INTEGER"}, [(a, {"n": 1}), (b, {"n": 2})],
                          None)
    assert st.read_area(gp).area == pytest.approx(2.0)
    assert st.read_area(gp, layer="zone").area == pytest.approx(2.0)
    with pytest.raises(ValueError):
        st.read_area(tmp_path / "aree.txt")


def test_cli_options(two_tiles, tmp_path, monkeypatch):
    import shutil

    from typer.testing import CliRunner

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.ai import sam_env
    from pyarchinit_photogrammetry.cli import app

    doc = ppg.Document()
    ch = doc.add_chunk("Scavo")
    doc.save(tmp_path / "scavo.ppg")
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    ch._set_product("orthomosaic", shutil.copy(two_tiles, ch.data_dir / "orthomosaic.tif"))
    doc.save()
    area = tmp_path / "area.geojson"
    area.write_text(json.dumps({"type": "Polygon", "coordinates": [[[0, 0], [3, 0], [3, 3], [0, 3], [0, 0]]]}))
    seen = {}

    def fake(raster, segmenter, **kw):
        seen.update(kw)
        return [Point(1, 1).buffer(0.1)]

    monkeypatch.setattr(st, "find_stones", fake)
    monkeypatch.setattr(sam_env, "make_segmenter", lambda model="small": object())
    out = tmp_path / "pietre.geojson"
    r = CliRunner().invoke(app, ["stones", str(doc.path), "--out", str(out), "--resolution", "0.011", "--tile", "512",
                                 "--points-per-side", "40", "--iou", "0.65", "--stability", "0.8",
                                 "--min-solidity", "0.7", "--area", str(area), "--max-green", "0.03",
                                 "--method", "tiles", "--min-size", "0.08", "--max-size", "1.0"])
    assert r.exit_code == 0, r.output + repr(r.exception)
    assert "1 stones" in r.output and out.exists()
    assert seen["resolution"] == 0.011 and seen["tile"] == 512 and seen["points_per_side"] == 40
    assert seen["iou_threshold"] == 0.65 and seen["stability_threshold"] == 0.8 and seen["min_solidity"] == 0.7
    assert seen["max_green"] == 0.03 and seen["method"] == "tiles" and seen["area"].area == pytest.approx(9.0)
    assert (seen["min_size"], seen["max_size"]) == (0.08, 1.0)
    seen.clear()
    r = CliRunner().invoke(app, ["stones", str(doc.path), "--out", str(out)])
    assert r.exit_code == 0, r.output + repr(r.exception)
    assert seen["method"] == "auto" and seen["area"] is None and seen["max_green"] is None
    assert seen["resolution"] is None and seen["points_per_side"] is None
    r = CliRunner().invoke(app, ["stones", str(two_tiles), "--out", str(out)])  # a GeoTIFF outside a project
    assert r.exit_code == 0, r.output + repr(r.exception)
    r = CliRunner().invoke(app, ["stones", str(two_tiles), "--out", str(out), "--elevation", "Muro"])
    assert r.exit_code != 0 and "project" in r.output  # an elevation is in a project, not in a GeoTIFF
    r = CliRunner().invoke(app, ["stones", str(doc.path), "--out", str(out), "--method", "nessuno"])
    assert r.exit_code != 0
