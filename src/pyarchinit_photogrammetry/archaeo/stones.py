"""Stone-by-stone drawing: every stone of a wall elevation, a paving or a collapse outlined by SAM 2.1 on
the orthophoto, kept by its size and shape, and written as a draughtsman draws it.

* :func:`find_stones` - SAM's automatic masks over the raster (an orthomosaic, or the orthophoto of an
  elevation in its own metres) at a pixel fine enough for the smallest stone, in one of two ways:

  - ``method="tiles"`` (:func:`stones_by_tiles`): square tiles of ``tile`` pixels (384, or twice the largest
    stone when that is more, at most 1024: :func:`tile_for`) overlapping by a third (or by the largest
    stone); a mask cut by an inner border of its tile is left to the neighbour, which sees it whole; a mask
    is kept only by the tile whose core (:func:`tile_cores`: the tile less half the overlap on its inner
    sides) holds its centre; the overlaps are then resolved smallest first (:func:`resolve_overlaps`). SAM
    sees small images with no crops: the memory is that of one tile whatever the size of the area.
  - ``method="merge"``: :func:`ai.sam.auto_units` - tiles of 1024 pixels, the parts of an object cut by a
    seam joined again, the thoroughness of :data:`ai.sam.THOROUGHNESS`.
  - ``method="auto"`` (default): ``merge`` when the area fits in one image of 1024 pixels (one image for
    SAM, as up to 2.3) or when the largest stone needs tiles beyond 1024 pixels (:func:`needs_merge`),
    ``tiles`` otherwise.

  :func:`keep_stones` keeps the stones; an ``area`` (a polygon) keeps those whose centre is inside it;
  ``max_green`` drops the outlines of plants (:func:`excess_green`).
* :func:`keep_stones` - polygons whose equivalent diameter (``sqrt(4 area / pi)``) is between
  ``min_size`` and ``max_size`` metres and whose solidity (area over its convex hull) is at least
  ``min_solidity``: the mortar, the soil and the wall face as a whole go, the stones stay.
* :func:`export_stones` - the outlines as closed polylines on the layer ``PIETRE`` of a DXF, an
  SVG at a given scale (millimetres on paper), or GeoJSON.
* :func:`read_area` - the polygon of an area from a GeoJSON or a GeoPackage, in the raster's coordinates.
"""
from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path

import numpy as np

from ..core.progress import Progress, as_progress

log = logging.getLogger(__name__)

LAYER = "PIETRE"
METHODS = ("auto", "tiles", "merge")
TILE = 384  # pixels of a tile of the tiled scan
ONE_IMAGE = 1024  # the merge scan: an area up to this many pixels a side is one image for SAM
MIN_TILE = 64
# SAM's automatic mode on a tile of the tiled scan: a dense grid of prompts, no crops (the tile is the crop)
TILE_SAM = {"points_per_side": 48, "crop_n_layers": 0, "pred_iou_thresh": 0.7, "stability_score_thresh": 0.85}
ELONGATION = 1.25  # the length of an elongated stone over its equivalent diameter, for the overlap
_EPS = 1e-6  # metres: a side of a tile on the border of the area searched


def size_of(polygon) -> float:
    """Equivalent diameter of a polygon: the diameter of the circle with its area."""
    return math.sqrt(4.0 * polygon.area / math.pi)


def keep_stones(polygons, min_size: float = 0.05, max_size: float = 1.0, min_solidity: float = 0.75) -> list:
    """The polygons that look like stones (see the module docstring), the largest first."""
    out = []
    for g in polygons:
        for p in getattr(g, "geoms", [g]):
            if p.is_empty or p.area <= 0:
                continue
            hull = p.convex_hull.area
            if min_size <= size_of(p) <= max_size and (hull <= 0 or p.area / hull >= min_solidity):
                out.append(p)
    return sorted(out, key=lambda p: -p.area)


def _polygonal(geom):
    """``geom`` (shapely, a GeoJSON-like mapping or anything with ``__geo_interface__``) as a valid shapely
    geometry."""
    from shapely.geometry import shape

    if not hasattr(geom, "geom_type"):
        geom = shape(geom if isinstance(geom, dict) else geom.__geo_interface__)
    return geom if geom.is_valid else geom.buffer(0)


def _window(raster, bounds, area, resolution, min_size: float, max_size: float):
    """The pixel (m) and the box searched: ``bounds`` (None: the raster) within the raster, narrowed to ``area``
    widened by the largest stone (a stone with its centre inside is whole in the box)."""
    import rasterio

    with rasterio.open(raster) as src:
        native = abs(src.res[0])
        b = src.bounds
    res = max(native, float(resolution or min_size / 8.0))
    box_ = [b.left, b.bottom, b.right, b.top]
    if bounds is not None:
        box_ = [max(bounds[0], box_[0]), max(bounds[1], box_[1]), min(bounds[2], box_[2]), min(bounds[3], box_[3])]
    if area is not None:
        a = area.buffer(max_size).bounds
        box_ = [max(a[0], box_[0]), max(a[1], box_[1]), min(a[2], box_[2]), min(a[3], box_[3])]
    if box_[2] <= box_[0] or box_[3] <= box_[1]:
        raise ValueError("the area is outside the raster")
    return res, tuple(box_)


def _stone_px(res: float, max_size: float) -> int:
    """The pixels across the largest stone, with room for an elongated one (its length up to 1.25 times its
    equivalent diameter)."""
    return math.ceil(ELONGATION * max_size / res)


def _overlap(tile: int, res: float, max_size: float) -> int:
    """Pixels shared by two tiles: a third of the tile, more when the largest stone is wider (a stone whose
    centre is in a core is then whole in that tile), never more than half the tile (:func:`tile_for` makes the
    tile large enough for that)."""
    return int(min(tile // 2, max(tile // 3, _stone_px(res, max_size))))


def tile_for(tile: int | None, res: float, max_size: float) -> int:
    """The side of a tile (pixels) for stones up to ``max_size`` metres at ``res`` m/px: ``tile`` (None:
    :data:`TILE`), raised to twice the largest stone when it is smaller - the overlap is then wide enough that a
    stone with its centre in a core is whole in that tile, and no large stone is lost on a seam. A ``tile`` given
    and raised is said in the log. Never more than :data:`ONE_IMAGE`: SAM works on 1024 pixels (a larger tile is
    shrunk, the small stones lose their detail) and its memory grows with the square of the tile; the stones too
    large for that tile may be lost near a seam, said in the log (:func:`find_stones` with ``method="auto"`` takes
    the merge scan instead)."""
    need = 2 * _stone_px(res, max_size) + 2
    if tile is None:
        out = max(TILE, need)
    elif int(tile) < need:
        log.warning("tile of %d pixels too small for stones of %.2f m at %.4f m/px: %d pixels used", int(tile),
                    max_size, res, need)
        out = need
    else:
        out = int(tile)
    if out > ONE_IMAGE:
        largest = (ONE_IMAGE - 2) / (2 * ELONGATION) * res
        log.warning("tiles of at most %d pixels (SAM works on %d): stones larger than about %.2f m may be lost near "
                    "the seams of the tiles; use a coarser pixel or method merge", ONE_IMAGE, ONE_IMAGE, largest)
        out = ONE_IMAGE
    return out


def needs_merge(res: float, max_size: float) -> bool:
    """Whether the largest stone needs tiles larger than SAM's 1024 pixels (``method="auto"`` then takes the merge
    scan, which joins the parts of a stone across its seams)."""
    return 2 * _stone_px(res, max_size) + 2 > ONE_IMAGE


def tile_cores(tiles, bounds, margin: float) -> list:
    """The core of each tile of :func:`ai.sam._tiles` over ``bounds``: the tile less ``margin`` (half the overlap,
    metres) on its inner sides; a side on the border of ``bounds`` is not cut. On a regular grid the cores meet
    edge to edge, so a mask seen whole by two tiles is kept by one. The last tile of a row or a column, pulled back to
    end on the border, overlaps its neighbour more: there the two cores share a band, both tiles look at it, and a
    stone both keep is kept once by :func:`resolve_overlaps` (a stone only one of them sees is kept too)."""
    from shapely.geometry import box

    return [box(t[0] + margin if t[0] > bounds[0] + _EPS else bounds[0],
                t[1] + margin if t[1] > bounds[1] + _EPS else bounds[1],
                t[2] - margin if t[2] < bounds[2] - _EPS else bounds[2],
                t[3] - margin if t[3] < bounds[3] - _EPS else bounds[3]) for t in tiles]


def cut_by_inner_border(mask: np.ndarray, tile, bounds) -> bool:
    """Whether ``mask`` (rows from north) touches a side of its ``tile`` that is inside ``bounds``: the object goes
    on beyond it, and the neighbour tile sees it whole. A side on the border of ``bounds`` is not inner: an object
    cut there is kept as it is seen."""
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return False
    h, w = mask.shape
    return bool((xs.min() == 0 and tile[0] > bounds[0] + _EPS) or (xs.max() == w - 1 and tile[2] < bounds[2] - _EPS)
                or (ys.min() == 0 and tile[3] < bounds[3] - _EPS) or (ys.max() == h - 1 and tile[1] > bounds[1] + _EPS))


def _sam_options(base: dict, min_area_px: float, points_per_side, iou_threshold, stability_threshold) -> dict:
    opts = {**base, "min_area": max(4, int(min_area_px))}
    if points_per_side:
        opts["points_per_side"] = int(points_per_side)
    if iou_threshold is not None:
        opts["pred_iou_thresh"] = float(iou_threshold)
    if stability_threshold is not None:
        opts["stability_score_thresh"] = float(stability_threshold)
    return opts


def stones_by_tiles(raster: str | os.PathLike, segmenter, bounds=None, resolution: float | None = None,
                    tile: int | None = None, min_size: float = 0.05, max_size: float = 1.0,
                    sam_options: dict | None = None, area=None, progress: Progress | None = None) -> list:
    """The candidate outlines of the tiled scan (module docstring): for each tile of ``tile`` pixels at
    ``resolution`` (m/px; default as :func:`find_stones`) over ``bounds``, SAM's masks not cut by an inner border
    of the tile and whose centre is in the tile's core (and in ``area``, a polygon, when given), as shapely
    polygons simplified at 1.5 pixels. Overlaps are not resolved yet (:func:`resolve_overlaps`). ``sam_options``
    go to SAM's automatic mode over :data:`TILE_SAM`. Only the tiles near ``area`` are read."""
    from shapely.geometry import box

    from ..ai.sam import _segment_auto, _tiles, read_orthomosaic
    from .stratigraphy import mask_to_polygons

    progress = as_progress(progress)
    if tile is not None and int(tile) < MIN_TILE:
        raise ValueError(f"tile: at least {MIN_TILE} pixels")
    area = _polygonal(area) if area is not None else None
    res, b = _window(raster, bounds, area, resolution, min_size, max_size)
    tile = tile_for(tile, res, max_size)
    min_area_m2 = math.pi * (min_size / 2.0) ** 2 * 0.5
    options = {**TILE_SAM, "min_area": max(4, int(min_area_m2 / res ** 2)), **(sam_options or {})}
    overlap = _overlap(tile, res, max_size)
    tiles = list(_tiles(b, res, tile, overlap))
    cores = tile_cores(tiles, b, overlap * res / 2.0)
    near = area.buffer(max_size) if area is not None else None
    found = []
    progress(0.0, f"SAM: {len(tiles)} tasselli")
    for k, (tb, core) in enumerate(zip(tiles, cores)):
        progress(k / len(tiles), f"SAM: tassello {k + 1} di {len(tiles)}, {len(found)} contorni")
        if near is not None and not near.intersects(box(*tb)):
            continue
        try:
            img, valid, tr = read_orthomosaic(raster, tb, resolution=res)
        except ValueError:
            continue
        if valid.mean() < 0.02:
            continue
        r = abs(tr.a)
        for m in _segment_auto(segmenter, img, options):
            m = m & valid
            if m.sum() * r * r < min_area_m2 or cut_by_inner_border(m, tb, b):
                continue
            geom = mask_to_polygons(m, tr, simplify=1.5 * r)
            for g in getattr(geom, "geoms", [geom]):
                g = g.buffer(0)
                if g.is_empty or g.area < min_area_m2:
                    continue
                c = g.centroid
                if core.covers(c) and (area is None or area.contains(c)):
                    found.append(g)
    progress(1.0, f"SAM: {len(found)} contorni da {len(tiles)} tasselli")
    return found


def resolve_overlaps(polygons, min_area: float = 0.0) -> list:
    """The polygons without overlaps, smallest first: each larger one loses what the smaller ones kept cover (a
    stone cut out of the mask of a group of stones); a polygon covered already is dropped. The parts of at least
    ``min_area`` (m2)."""
    from shapely.ops import unary_union
    from shapely.strtree import STRtree

    found = sorted((g for g in polygons if g is not None and not g.is_empty), key=lambda g: g.area)
    tree = STRtree(found) if found else None
    final: dict[int, object] = {}
    for i, g in enumerate(found):
        near = [final[int(j)] for j in tree.query(g, predicate="intersects") if int(j) in final]
        if near:
            g = g.difference(unary_union(near)).buffer(0)
        if not g.is_empty and g.area > 0 and g.area >= min_area:
            final[i] = g
    return [p for g in final.values() for p in getattr(g, "geoms", [g]) if p.area > 0 and p.area >= min_area]


def excess_green(raster: str | os.PathLike, polygons, resolution: float | None = None,
                 block: int = 2048) -> np.ndarray:
    """The mean excess green of each polygon over its pixels of ``raster``: ``2g - r - b`` on the chromatic
    coordinates (each band over the sum of the three), about 0 for grey and brown stones, 0.1-0.7 for leaves. Read
    at ``resolution`` (m/px; default the raster's) in windows of about ``block`` pixels a side, so that a large
    survey never needs its whole raster in memory. NaN where the raster has no data under a polygon."""
    from rasterio.features import rasterize

    from ..ai.sam import read_orthomosaic

    polygons = list(polygons)
    out = np.full(len(polygons), np.nan)
    if not polygons:
        return out
    if resolution is None:
        import rasterio

        with rasterio.open(raster) as src:
            resolution = abs(src.res[0])
    cell = block * float(resolution)
    groups: dict[tuple[int, int], list[int]] = {}
    for i, g in enumerate(polygons):
        c = g.centroid
        groups.setdefault((math.floor(c.x / cell), math.floor(c.y / cell)), []).append(i)
    for idx in groups.values():
        bs = np.array([polygons[i].bounds for i in idx])
        window = (bs[:, 0].min(), bs[:, 1].min(), bs[:, 2].max(), bs[:, 3].max())
        try:
            img, valid, tr = read_orthomosaic(raster, window, resolution=resolution)
        except ValueError:
            continue
        lab = rasterize([(polygons[i], k + 1) for k, i in enumerate(idx)], out_shape=valid.shape, transform=tr,
                        fill=0, dtype="int32")
        rgb = img.astype(float)
        c = rgb / (rgb.sum(2) + 1e-6)[..., None]
        e = 2.0 * c[..., 1] - c[..., 0] - c[..., 2]
        m = (lab > 0) & valid
        n = np.bincount(lab[m], minlength=len(idx) + 1)[1:]
        v = np.bincount(lab[m], weights=e[m], minlength=len(idx) + 1)[1:]
        out[idx] = np.where(n > 0, v / np.maximum(n, 1), np.nan)
    return out


def find_stones(raster: str | os.PathLike, segmenter, bounds=None, min_size: float = 0.05, max_size: float = 1.0,
                min_solidity: float = 0.75, thoroughness: str = "alta", resolution: float | None = None,
                progress: Progress | None = None, *, method: str = "auto", tile: int | None = None,
                points_per_side: int | None = None, iou_threshold: float | None = None,
                stability_threshold: float | None = None, area=None, max_green: float | None = None) -> list:
    """The stones of ``raster`` inside ``bounds`` (its coordinates; None: all of it) as shapely
    polygons (see the module docstring), the largest first.

    ``resolution`` (m/px): default an eighth of the smallest stone, never finer than the raster.
    ``method``: ``"auto"``, ``"tiles"`` or ``"merge"``; ``tile``: pixels of a tile (default 384 for the tiled scan,
    1024 for the merge scan). ``points_per_side`` (the grid of prompts of SAM on each image), ``iou_threshold`` and
    ``stability_threshold`` (how sure SAM must be of a mask) override those of the method (:data:`TILE_SAM`, or the
    ``thoroughness`` of the merge scan, which the tiled scan does not use). ``min_solidity``: see
    :func:`keep_stones`. ``area``: a polygon (shapely or GeoJSON-like) in the raster's coordinates: only the stones
    whose centre is inside it. ``max_green``: drop the stones whose mean excess green (:func:`excess_green`) is
    above it (0.03 drops bushes and tufts on a drone orthophoto); None: no filter."""
    if method not in METHODS:
        raise ValueError(f"method: one of {', '.join(METHODS)}")
    if tile is not None and int(tile) < MIN_TILE:
        raise ValueError(f"tile: at least {MIN_TILE} pixels")
    progress = as_progress(progress)
    area = _polygonal(area) if area is not None else None
    res, box_ = _window(raster, bounds, area, resolution, min_size, max_size)
    if method == "auto":
        one_image = max(box_[2] - box_[0], box_[3] - box_[1]) / res <= ONE_IMAGE
        method = "merge" if one_image or needs_merge(res, max_size) else "tiles"
    diameter_px = min_size / res
    min_area_px = math.pi * (diameter_px / 2) ** 2 / 2
    min_area_m2 = math.pi * (min_size / 2) ** 2 * 0.5
    if method == "tiles":
        options = _sam_options(TILE_SAM, min_area_px, points_per_side, iou_threshold, stability_threshold)
        found = stones_by_tiles(raster, segmenter, bounds=box_, resolution=res, tile=tile,
                                min_size=min_size, max_size=max_size, sam_options=options, area=area,
                                progress=progress.sub(0, 0.9))
        progress(0.92, f"sovrapposizioni: {len(found)} contorni")
        parts = resolve_overlaps(found, min_area_m2)
    else:
        from ..ai.sam import THOROUGHNESS, auto_units

        # SAM drops the objects under min_area pixels (500 by default) and prompts on a grid: both follow the
        # smallest stone, so that a stone of a few pixels is still asked for and kept
        grid = int(min(64, max(32, round(1024 / max(1.5 * diameter_px, 1)))))
        base = {"points_per_side": max(grid, THOROUGHNESS.get(thoroughness, {}).get("points_per_side", 32))}
        options = _sam_options(base, min_area_px, points_per_side, iou_threshold, stability_threshold)
        size = int(tile or ONE_IMAGE)
        units = auto_units(None, segmenter, path=raster, bounds=box_ if bounds is not None or area is not None
                           else None, resolution=res, tile=size, overlap=min(128, size // 4),
                           min_area_m2=min_area_m2, thoroughness=thoroughness, exclusive=True, max_tiles=400,
                           progress=progress.sub(0, 0.95), sam_options=options)
        parts = [u.geometry for u in units]
    stones = keep_stones(parts, min_size, max_size, min_solidity)
    if area is not None:
        stones = [s for s in stones if area.contains(s.centroid)]
    if max_green is not None and stones:
        progress(0.96, f"verde: {len(stones)} pietre")
        green = excess_green(raster, stones, resolution=res)
        stones = [s for s, g in zip(stones, green) if not g > max_green]
    progress(1.0, f"{len(stones)} stones")
    return stones


def read_area(path: str | os.PathLike, layer: str | None = None):
    """The polygon of an area (the union of its polygons) from a GeoJSON (a FeatureCollection, a Feature or a
    geometry) or a GeoPackage (``layer``: its table; None: the first table with geometries), in its coordinates:
    those of the raster searched (nothing is reprojected)."""
    from shapely.geometry import shape
    from shapely.ops import unary_union

    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".geojson", ".json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("type") == "FeatureCollection":
            geoms = [f.get("geometry") for f in data.get("features") or []]
        elif data.get("type") == "Feature":
            geoms = [data.get("geometry")]
        else:
            geoms = [data]
        geoms = [shape(g) for g in geoms if g]
    elif suffix == ".gpkg":
        import sqlite3

        from ..io.gpkg import read_table

        if layer is None:
            con = sqlite3.connect(str(path))
            try:
                row = con.execute("SELECT table_name FROM gpkg_geometry_columns ORDER BY table_name").fetchone()
            finally:
                con.close()
            if row is None:
                raise ValueError(f"{path.name}: no table with geometries")
            layer = row[0]
        geoms = [g for g, _ in read_table(path, layer) if g is not None]
    else:
        raise ValueError(f"{path.name}: GeoJSON or GeoPackage")
    polys = [p for g in geoms for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]
    if not polys:
        raise ValueError(f"{path.name}: no polygon")
    return unary_union([p if p.is_valid else p.buffer(0) for p in polys])


def _rings(polygon):
    yield list(polygon.exterior.coords)
    for hole in polygon.interiors:
        yield list(hole.coords)


def export_stones(stones, path: str | os.PathLike, scale: float = 20.0, title: str | None = None) -> Path:
    """The outlines of ``stones`` in ``path``: ``.dxf`` (closed polylines on the layer
    ``PIETRE``, metres), ``.svg`` (at 1:``scale``, millimetres on paper) or ``.geojson``."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".dxf":
        import ezdxf

        doc = ezdxf.new("R2010")
        doc.units = ezdxf.units.M
        doc.layers.add(LAYER, color=7)
        msp = doc.modelspace()
        for s in stones:
            for ring in _rings(s):
                msp.add_lwpolyline([(x, y) for x, y, *_ in ring], close=True, dxfattribs={"layer": LAYER})
        doc.saveas(path)
    elif suffix == ".svg":
        x0, y0, x1, y1 = _bounds(stones)
        k = 1000.0 / scale  # millimetres on paper for a metre
        w, h = (x1 - x0) * k + 20, (y1 - y0) * k + 20
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.1f}mm" height="{h:.1f}mm" '
                 f'viewBox="0 0 {w:.2f} {h:.2f}">', f"<title>{title or LAYER} 1:{scale:g}</title>",
                 '<g fill="none" stroke="black" stroke-width="0.25" stroke-linejoin="round">']
        for s in stones:
            d = " ".join("M " + " L ".join(f"{(x - x0) * k + 10:.2f} {(y1 - y) * k + 10:.2f}" for x, y, *_ in ring)
                         + " Z" for ring in _rings(s))
            parts.append(f'<path d="{d}"/>')
        parts += ["</g>", "</svg>"]
        path.write_text("\n".join(parts), encoding="utf-8")
    elif suffix in (".geojson", ".json"):
        from shapely.geometry import mapping

        features = [{"type": "Feature", "properties": {"n": i + 1, "area_m2": round(s.area, 5),
                                                         "size_m": round(size_of(s), 4)}, "geometry": mapping(s)}
                    for i, s in enumerate(stones)]
        path.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    else:
        raise ValueError(f"{path.name}: DXF, SVG or GeoJSON")
    return path


def _bounds(stones):
    xs0, ys0, xs1, ys1 = zip(*(s.bounds for s in stones)) if stones else ((0,), (0,), (1,), (1,))
    return min(xs0), min(ys0), max(xs1), max(ys1)
