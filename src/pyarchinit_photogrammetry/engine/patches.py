"""Patches of the orthomosaic and of the model texture.

Inside a polygon drawn over the orthomosaic the colours come from photos chosen by hand
(``assign``) or from every photo but some (``exclude``): for trees, vehicles, people or
seamlines that the automatic choice of the photos renders badly - the editing of Metashape's
orthomosaic ("assign images" to a polygon), designed on this engine. A patch is a dict kept in
``chunk.meta["orthomosaic"]["patches"]``::

    {"id": "p1", "polygon": [[x, y], ...], "photos": ["DJI_0236"], "mode": "assign", "surface": "dem"}

(coordinates in the CRS of the chunk, photos by label; a later patch covers an earlier one).
``surface`` is where the cells are projected from: ``"dem"`` (a true orthophoto, the default) or
``"ground"``, the ground around the area - the heights of the surface along the polygon,
interpolated inside it - so that trees, vehicles and people come out as the photo shows them
instead of smeared over a DEM that does not fit them (and holes of the DEM are filled).
Every build of the orthomosaic applies the patches, and :func:`update_orthomosaic` redraws only
the cells of the patches added, changed or removed since the file was written. An orthomosaic
of another program (exported by Metashape) is never changed: the first update copies it into
the chunk folder, and the cells of a removed patch take its pixels again.

The texture of the model is corrected the same way: :func:`retexture` colours again, from the
chosen photos, the faces inside a polygon (in plan) or the faces chosen in the 3D view.
"""
from __future__ import annotations

import shutil
import threading
from contextlib import nullcontext
from pathlib import Path

import numpy as np

from ..core.chunk import Chunk
from ..core.progress import Progress, as_progress

MODES = ("assign", "exclude")
SURFACES = ("dem", "ground")


# ---------------------------------------------------------------- the patches of a chunk
def _geometry(polygon):
    """A valid shapely polygon from ``[[x, y], ...]``, or the shapely (multi)polygon itself (the selection of the
    window: several polygons merged)."""
    from shapely.geometry import Polygon

    if hasattr(polygon, "geom_type"):
        geom = polygon
    else:
        xy = np.asarray(polygon, float)[:, :2]
        if len(xy) < 3:
            raise ValueError("a patch needs a polygon of at least three points")
        geom = Polygon(xy)
    if not geom.is_valid:
        geom = geom.buffer(0)
    if geom.is_empty or geom.area <= 0:
        raise ValueError("the polygon of the patch has no area")
    return geom


class _Patch:
    """A patch ready for the tiles: its polygon, and its photos among the readable ones."""

    def __init__(self, data: dict, cams):
        from shapely import prepare as prepare_geom

        self.data = data
        self.mode = data.get("mode", "assign")
        self.surface = data.get("surface", "dem")
        self.geom = _geometry(data["polygon"])
        prepare_geom(self.geom)
        self.bounds = self.geom.bounds
        self.ground = None  # (x, y, z) of the surface along the polygon, for surface "ground"
        labels = set(data.get("photos") or [])
        self.cams = [c for c in cams if c.label in labels or str(c.key) in labels]
        self.keys = {c.key for c in self.cams}

    def photos(self, near):
        """The photos of the cells of this patch, given the photos of the tile."""
        if self.mode == "exclude":
            return [c for c in near if c.key not in self.keys]
        return self.cams

    def ground_from(self, heights, resolution: float) -> None:
        """Sample the surface (``heights(x, y)``) along the polygon, every few cells."""
        from shapely import segmentize

        rings = [self.geom.exterior, *self.geom.interiors] if self.geom.geom_type == "Polygon" else \
            [r for g in self.geom.geoms for r in (g.exterior, *g.interiors)]
        step = max(4 * resolution, sum(r.length for r in rings) / 600)
        xy = np.vstack([np.asarray(segmentize(r, step).coords)[:-1, :2] for r in rings])
        z = heights(xy[:, 0], xy[:, 1])
        ok = np.isfinite(z)
        if ok.sum() >= 3:
            self.ground = (xy[ok, 0], xy[ok, 1], z[ok])

    def ground_heights(self, x, y) -> np.ndarray:
        """The ground inside the polygon: the heights along it, weighted by the inverse square
        distance (smooth, and equal to the surface along the polygon)."""
        bx, by, bz = self.ground
        out = np.empty(len(x))
        step = max(1, 4_000_000 // len(bx))
        for s in range(0, len(x), step):
            dx = x[s:s + step, None] - bx[None]
            dy = y[s:s + step, None] - by[None]
            w = 1.0 / np.maximum(dx * dx + dy * dy, 1e-12)
            out[s:s + step] = (w * bz).sum(axis=1) / w.sum(axis=1)
        return out


def prepare(chunk: Chunk, patches, cams) -> list[_Patch]:
    return [_Patch(dict(p), cams) for p in patches or []]


def _meta(chunk: Chunk) -> dict:
    return chunk.meta.setdefault("orthomosaic", {})


def entry_of(chunk: Chunk, frame: str) -> dict:
    """The entry of the elevation (or section) ``frame`` (its id) in ``chunk.meta["elevations"]``."""
    for entry in chunk.meta.get("elevations") or []:
        if entry.get("id") == frame:
            return entry
    raise KeyError(frame)


def _store(chunk: Chunk, frame: str | None) -> dict:
    """Where the patches are kept: the orthomosaic's meta, or the entry of the elevation ``frame``."""
    return _meta(chunk) if frame is None else entry_of(chunk, frame)


def patches(chunk: Chunk, frame: str | None = None) -> list[dict]:
    """The patches of the orthomosaic of a chunk, or of its elevation ``frame`` (oldest first)."""
    held = (chunk.meta.get("orthomosaic") or {}) if frame is None else entry_of(chunk, frame)
    return [dict(p) for p in held.get("patches") or []]


TEXTURE_IT = ("le patch scelgono le foto di un'area, ma questa immagine è fatta dalla texture del modello (il chunk "
              "non ha foto allineate): ritocca la texture o rifai l'immagine dalle foto")
TEXTURE_EN = ("patches choose the photos of an area, but this image is made from the texture of the model (the chunk has "
              "no aligned photos): retouch the texture or build the image from the photos")


class TexturePainted(ValueError):
    """Patches asked on an orthophoto or an elevation painted from the texture of the model: ``str()`` English,
    ``italian`` Italian."""

    def __init__(self):
        super().__init__(TEXTURE_EN)
        self.english, self.italian = TEXTURE_EN, TEXTURE_IT


COMPOSITE_IT = ("le patch scelgono le foto di un'area, ma questo prospetto è fatto dai raster di altri prospetti (il "
                "composito delle campagne): metti le patch sulle campagne e rifai il composito")
COMPOSITE_EN = ("patches choose the photos of an area, but this elevation is made from the rasters of other elevations "
                "(the composite of the campaigns): patch the campaigns and make the composite again")


class CompositePatched(ValueError):
    """Patches asked on an elevation made from rasters (a composite of campaigns, :mod:`.elevation_composite`):
    ``str()`` English, ``italian`` Italian."""

    def __init__(self):
        super().__init__(COMPOSITE_EN)
        self.english, self.italian = COMPOSITE_EN, COMPOSITE_IT


def from_rasters(chunk: Chunk, frame: str | None) -> bool:
    """Whether the elevation ``frame`` of ``chunk`` was made from rasters (a composite of campaigns): it has no
    photos for patches to choose from."""
    if frame is None:
        return False
    return next((e.get("kind") == "composite" or e.get("source") == "rasters"
                 for e in chunk.meta.get("elevations") or [] if e.get("id") == frame), False)


def refuse_rasters(chunk: Chunk, frame: str | None) -> None:
    """:class:`CompositePatched` when the elevation ``frame`` was made from rasters."""
    if from_rasters(chunk, frame):
        raise CompositePatched()


def texture_painted(chunk: Chunk, frame: str | None = None) -> bool:
    """Whether the orthophoto (or the elevation ``frame``) of ``chunk`` was painted from the texture of the model
    (:mod:`.texture_ortho`): patches of photos do not apply to it."""
    if frame is None:
        return (chunk.meta.get("orthomosaic") or {}).get("source") == "texture"
    return next((e.get("source") == "texture" for e in chunk.meta.get("elevations") or [] if e.get("id") == frame),
                False)


def add_patch(chunk: Chunk, polygon, photos, mode: str = "assign", surface: str = "dem",
              frame: str | None = None) -> dict:
    """A new patch: inside ``polygon`` (CRS of the chunk; (u, v) metres on the elevation ``frame``) the colours come
    only from ``photos`` (labels) with ``mode="assign"``, from every photo but them with ``"exclude"``;
    ``surface`` "dem" or "ground" (see the module; an elevation takes its relief, "dem", only). Call
    :func:`update_orthomosaic` / :func:`update_elevation` (or build the product) to apply it."""
    refuse_rasters(chunk, frame)
    if texture_painted(chunk, frame):
        raise TexturePainted()
    if mode not in MODES:
        raise ValueError(f"mode: one of {', '.join(MODES)}")
    if surface not in SURFACES:
        raise ValueError(f"surface: one of {', '.join(SURFACES)}")
    if frame is not None and surface != "dem":
        raise ValueError("on an elevation a patch takes the relief: surface 'dem'")
    store = _store(chunk, frame)
    labels = []
    for p in photos:
        labels.append(chunk.camera(p).label)  # KeyError for a photo that is not in the chunk
    if not labels:
        raise ValueError("choose at least one photo")
    geom = _geometry(polygon)
    ring = np.asarray(geom.exterior.coords if geom.geom_type == "Polygon" else polygon, float)[:, :2]
    used = [int(p["id"][1:]) for p in patches(chunk, frame) if str(p.get("id", "")).startswith("p")
            and str(p["id"])[1:].isdigit()]
    patch = {"id": f"p{max(used, default=0) + 1}", "polygon": ring.round(4).tolist(), "photos": labels,
             "mode": mode, "surface": surface}
    store.setdefault("patches", []).append(patch)
    return dict(patch)


def remove_patch(chunk: Chunk, patch_id: str, frame: str | None = None) -> None:
    """Take a patch away (:func:`update_orthomosaic` / :func:`update_elevation` then redraws its cells without it)."""
    store = _store(chunk, frame)
    before = store.get("patches") or []
    store["patches"] = [p for p in before if p.get("id") != patch_id]
    if len(store["patches"]) == len(before):
        raise KeyError(patch_id)


def clear_patches(chunk: Chunk, frame: str | None = None) -> None:
    _store(chunk, frame)["patches"] = []


# ---------------------------------------------------------------- updating the orthomosaic
def changed_patches(chunk: Chunk, frame: str | None = None) -> list[dict]:
    """Patches added, changed or removed since the orthomosaic file (or that of the elevation ``frame``) was written."""
    if frame is None:
        held = chunk.meta.get("orthomosaic") or {}
        applied = [] if _external(chunk) else [dict(p) for p in held.get("applied_patches") or []]
    else:
        held = entry_of(chunk, frame)
        applied = [dict(p) for p in held.get("applied_patches") or []]
    current = [dict(p) for p in held.get("patches") or []]
    return [p for p in current if p not in applied] + [p for p in applied if p not in current]


def _external(chunk: Chunk) -> bool:
    """The active orthomosaic is a file of another program (outside the chunk folder)."""
    path = chunk.orthomosaic_path
    return path is not None and path.resolve() != chunk.own_product_path("orthomosaic").resolve()


def update_orthomosaic(chunk: Chunk, progress: Progress | None = None, workers: int | None = None,
                       skip_unreadable: bool = False) -> Path:
    """Redraw the cells of the patches added, changed or removed since the orthomosaic was
    written (the rest of the file is left as it is), then its overviews."""
    import rasterio

    from .ortho import _context, _on_grid, _surface, correction_for, stored_blending, stored_tone
    from .visibility import raycaster_for_chunk, readable_cameras

    progress = as_progress(progress)
    path = chunk.orthomosaic_path
    if path is None or not path.exists():
        raise RuntimeError("build the orthomosaic first")
    if texture_painted(chunk) and changed_patches(chunk):
        raise TexturePainted()
    changed = changed_patches(chunk)
    meta = _meta(chunk)
    if not changed:
        progress(1.0, "Orthomosaic: no patch to apply")
        return path
    progress(0.0, "Checking the photos")
    cams, _bad = readable_cameras(chunk, skip_unreadable)
    own = chunk.own_product_path("orthomosaic")
    chunk._before_product_write("orthomosaic")
    if _external(chunk):
        progress(0.005, f"Copy of {path.name} into the project (the original file is not changed)")
        tmp = own.with_name("orthomosaic.tmp.tif")
        shutil.copy2(path, tmp)
        tmp.replace(own)
        meta["base"] = str(path)
        chunk._set_product("orthomosaic", own)
    base = meta.get("base")
    if base and not Path(base).exists():
        base = None  # the original is gone: the cells of a removed patch are made again
    with rasterio.open(own) as src:
        t, h, w = src.transform, src.height, src.width
    resolution = abs(t.a)
    progress(0.01, "Surface for the orthomosaic")
    raycaster = raycaster_for_chunk(chunk)
    lock = threading.Lock()
    surf = _on_grid(_surface(chunk, resolution, meta.get("surface", "dem"), raycaster, lock), (t.c, t.f),
                    (h, w), resolution)
    current = [dict(p) for p in meta.get("patches") or []]
    blending, sigma = stored_blending(meta)  # as the file was made, so that the patches match the rest
    ctx = _context(chunk, resolution, cams, surf, raycaster, blending,
                   meta.get("max_angle", 70.0), meta.get("max_cameras", 8), workers, meta.get("hidden_classes"),
                   current, 512, lock, sigma, correction_for(chunk, bool(meta.get("colour_correction"))),
                   tone_sigma=stored_tone(meta))
    ctx.redo = [_geometry(p["polygon"]) for p in changed]
    ctx.base = base
    _redraw(ctx, own, len(changed), progress, "Orthomosaic", (2, 4, 8, 16, 32, 64, 128))
    meta["applied_patches"] = current
    progress(1.0, f"Orthomosaic updated: {len(current)} patches")
    return own


def _redraw(ctx, path: Path, n_changed: int, progress: Progress, name: str, levels) -> None:
    """Redraw in ``path`` the cells of the polygons ``ctx.redo`` (the tiles they meet; the other cells of a tile
    as they are; ``ctx.base``: cells taken from the unpatched file of another program), then its overviews (those of
    the changed tiles only when it has them, ``levels`` when it has none)."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import Window

    from . import overviews
    from .ortho import _run_tiles

    with rasterio.open(path) as src:
        t, h, w = src.transform, src.height, src.width
        factors = src.overviews(1)
    resolution, tile, base = ctx.resolution, ctx.tile, ctx.base
    boxes = [g.bounds for g in ctx.redo]
    tiles = []
    for r in range(0, h, tile):
        for c in range(0, w, tile):
            x0, y1 = t.c + c * resolution, t.f - r * resolution
            x1, y0 = x0 + tile * resolution, y1 - tile * resolution
            if any(b[0] <= x1 and b[2] >= x0 and b[1] <= y1 and b[3] >= y0 for b in boxes):
                tiles.append((r, c))
    progress(0.02, f"{name}: {n_changed} patches changed, {len(tiles)} tiles")
    written = []
    with rasterio.Env(GDAL_NUM_THREADS="ALL_CPUS"), rasterio.open(path, "r+") as dst, \
            (rasterio.open(base) if base else nullcontext()) as bsrc:

        def put(r0, c0, result):
            rgba, done, from_base = result
            th, tw = done.shape
            win = Window(c0, r0, tw, th)
            cur = dst.read(window=win)
            if bsrc is not None and from_base.any():
                n = min(bsrc.count, 4)
                b = bsrc.read(list(range(1, n + 1)), window=win, boundless=True, fill_value=0)
                if n < 4:
                    b = np.concatenate([b, np.full((4 - n, th, tw), 255, np.uint8)])
                cur[:, from_base] = b[:4, from_base]
            cur[:, done] = rgba[:, done]
            dst.write(cur, window=win)
            written.append((c0, r0, tw, th))

        if tiles:
            _run_tiles(ctx, tiles, ctx.workers, progress, put, start=0.03, span=0.82)
    # the overviews of the changed tiles only (a minute for all of them on a 45,000 px orthomosaic)
    progress(0.86, f"Overviews of the {name.lower()}")
    if not (factors and (not written or overviews.refresh(path, written, factors))):
        factors = factors or [f for f in levels if min(h, w) // f >= 64]
        if factors:
            with rasterio.Env(GDAL_NUM_THREADS="ALL_CPUS"), rasterio.open(path, "r+") as dst:
                dst.build_overviews(factors, Resampling.average)


def update_elevation(chunk: Chunk, frame: str, progress: Progress | None = None, workers: int | None = None,
                     skip_unreadable: bool = False) -> Path:
    """Redraw the cells of the patches added, changed or removed since the orthophoto of the elevation (or section)
    ``frame`` was written, painted as the elevation was built (the rest of the file is left as it is, its relief
    never changes), then its overviews. Returns the path of the orthophoto."""
    from .elevation import elevation_paths, entry_settings, frame_grid, frame_tile
    from .ortho import _context, correction_for
    from .visibility import raycaster_for_chunk, readable_cameras

    refuse_rasters(chunk, frame)
    if texture_painted(chunk, frame):
        raise TexturePainted()

    progress = as_progress(progress)
    entry = entry_of(chunk, frame)
    path = elevation_paths(chunk, entry)[0]
    if not path.exists():
        raise RuntimeError(f"the orthophoto of the elevation is missing: {path}")
    changed = changed_patches(chunk, frame)
    if not changed:
        progress(1.0, "Elevation: no patch to apply")
        return path
    progress(0.0, "Checking the photos")
    cams, _bad = readable_cameras(chunk, skip_unreadable)
    progress(0.01, "Surface of the elevation")
    raycaster = raycaster_for_chunk(chunk)
    lock = threading.Lock()
    surf = frame_grid(chunk, entry, raycaster, lock)
    resolution = float(entry["resolution"])
    frm = surf.frame
    tile = frame_tile(frm, resolution)  # as built
    settings = entry_settings(entry)  # as the file was made, so that the patches match the rest
    current = [dict(p) for p in entry.get("patches") or []]
    ctx = _context(chunk, resolution, cams, surf, raycaster, settings["blending"], settings["max_angle"],
                   settings["max_cameras"], workers, None, current, tile, lock, settings["blend_sigma"],
                   correction_for(chunk, settings["colour_correction"]), ghosting=settings["ghosting"],
                   fill_holes=settings["fill_holes"])
    ctx.frame = frm
    ctx.redo = [_geometry(p["polygon"]) for p in changed]
    ctx.base = None
    _redraw(ctx, path, len(changed), progress, "Elevation", (2, 4, 8, 16, 32, 64))
    entry["applied_patches"] = current
    progress(1.0, f"Elevation updated: {len(current)} patches")
    return path


# ---------------------------------------------------------------- choosing the photos
def _surface_kind(chunk: Chunk) -> str:
    return (chunk.meta.get("orthomosaic") or {}).get("surface", "dem")


def _area_grid(geom, cells: int):
    x0, y0, x1, y1 = geom.bounds
    res = max(x1 - x0, y1 - y0, 1e-9) / cells
    rows, cols = max(1, int(np.ceil((y1 - y0) / res - 1e-6))), max(1, int(np.ceil((x1 - x0) / res - 1e-6)))
    return (x0, y1), (rows, cols), res


def _frame_surface(chunk: Chunk, entry: dict, origin, shape, res: float, raycaster, lock):
    """The surface of the elevation ``entry`` on the grid ``origin``, ``shape``, ``res`` (an area of it)."""
    from .elevation import FrameSurface, bounds_of, frame_from_dict
    from .ortho import _on_grid

    surf = FrameSurface(chunk, raycaster, frame_from_dict(entry["frame"]), res, lock, tuple(entry["depth"]),
                        bounds_of(chunk, entry))  # never None: that would read the whole model again
    return _on_grid(surf, origin, shape, res)


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    if np.allclose(weights, weights[0], rtol=1e-9, atol=0):  # one grid: the plain median (tiny weights too)
        return float(np.median(values))
    order = np.argsort(values)
    cum = np.cumsum(weights[order])
    return float(values[order][min(int(np.searchsorted(cum, 0.5 * cum[-1])), len(order) - 1)])


def _area_samples(chunk: Chunk, part, cells: int, entry, cams, raycaster, lock) -> dict | None:
    """The points of the surface inside the polygon ``part`` on a grid of ``cells`` a side over its bounds, for
    :func:`photos_for_area`: ``pts`` (internal frame), ``weight`` (the area each point stands for), ``ctx`` (the
    orthomosaic's context at that resolution), ``near`` (the photos that may frame it), and the photo the orthomosaic
    takes for each point (``got``, ``keys``). ``None`` when no point of the surface falls inside."""
    from shapely import contains_xy

    from .ortho import _colour, _context, _on_grid, _surface, _tile_photos, stored_blending

    origin, shape, res = _area_grid(part, cells)
    if entry is None:
        surf = _on_grid(_surface(chunk, res, _surface_kind(chunk), raycaster, lock), origin, shape, res)
    else:
        surf = _frame_surface(chunk, entry, origin, shape, res, raycaster, lock)
    z = surf.tile(0, 0, *shape)
    rows, cols = np.mgrid[0:shape[0], 0:shape[1]]
    X = origin[0] + (cols.ravel() + 0.5) * res
    Y = origin[1] - (rows.ravel() + 0.5) * res
    ok = contains_xy(part, X, Y) & np.isfinite(z.ravel())
    if not ok.any():  # a part thinner than a cell: its centre stands for it
        c = part.representative_point()
        cr = min(max(int((origin[1] - c.y) / res), 0), shape[0] - 1)
        cc = min(max(int((c.x - origin[0]) / res), 0), shape[1] - 1)
        if not np.isfinite(z[cr, cc]):
            return None
        X, Y, zz = np.array([c.x]), np.array([c.y]), np.array([z[cr, cc]])
        ok = np.ones(1, bool)
        cell = part.area  # the one point stands for the whole part
    else:
        zz = z.ravel()
        cell = res * res  # each point stands for its cell: a part partly off the surface weighs what it covers
    if entry is None:
        world = np.column_stack([X[ok], Y[ok], zz[ok]])
        meta = chunk.meta.get("orthomosaic") or {}
        ctx = _context(chunk, res, cams, surf, raycaster, stored_blending(meta)[0], meta.get("max_angle", 70.0),
                       meta.get("max_cameras", 8), 1, None, None, 512, lock)
    else:
        from .elevation import entry_settings

        world = surf.frame.point(X[ok], Y[ok], zz[ok])
        settings = entry_settings(entry)
        ctx = _context(chunk, res, cams, surf, raycaster, settings["blending"], settings["max_angle"],
                       settings["max_cameras"], 1, None, None, 512, lock)
        ctx.frame = surf.frame
        # the photos look at the area from its viewer side, not from above (as the tiles of an elevation do)
        view = ctx.inv[:3, :3] @ surf.frame.view(np.array([X[ok].mean()]), np.array([Y[ok].mean()]))[0]
        ctx.up_int = view / np.linalg.norm(view)
    pts = world @ ctx.inv[:3, :3].T + ctx.inv[:3, 3]
    if entry is None:  # as a tile of the orthomosaic: every photo that sees a point (not those at the median height)
        near = _tile_photos(ctx, part.bounds, world)
    else:
        near = list(ctx.cams)
    _c, got, keys = _colour(ctx, pts, near, want_choice=True, colours=False)
    weight = np.full(len(pts), cell)
    return {"pts": pts, "weight": weight, "ctx": ctx, "near": near, "got": got, "keys": keys}


def photos_for_area(chunk: Chunk, polygon, limit: int = 12, skip_unreadable: bool = True,
                    cells: int = 32, frame: str | None = None) -> list[dict]:
    """The photos that frame the surface inside ``polygon``, best first (the share of the area
    framed times how well: close, from above, near the centre): ``{"label", "key", "coverage"
    (share of the area in the photo), "visible" (share of it not hidden by the model, e.g. the
    ground under trees), "angle" (degrees from the vertical), "gsd" (world units per pixel),
    "score", "used" (share of the area the orthomosaic takes from it now)}``. A patch with one
    photo takes it wherever the photo frames the area, hidden or not, so that a tree or a
    vehicle comes out whole, as that photo shows it. On the elevation ``frame`` (``polygon`` in
    its (u, v) metres) the surface is its relief, every photo is a candidate, "angle" is measured
    from the direction the area is seen from and "used" is the share its orthophoto takes."""
    from .visibility import project_valid, raycaster_for_chunk, readable_cameras

    refuse_rasters(chunk, frame)
    geom = _geometry(polygon)
    cams, _bad = readable_cameras(chunk, skip_unreadable)
    raycaster = raycaster_for_chunk(chunk)
    lock = threading.Lock()
    entry = None if frame is None else entry_of(chunk, frame)
    # each part of a selection of several polygons on a grid of its own: on one grid over the bounds of all, a part
    # smaller than its cells would get no sample (and which photos frame a part would depend on the others). Each part
    # builds its own surface and context: a selection of many polygons costs as many areas.
    parts = [p for p in getattr(geom, "geoms", [geom]) if not p.is_empty and p.area > 0]
    samples = [s for s in (_area_samples(chunk, part, cells, entry, cams, raycaster, lock) for part in parts)
               if s is not None]
    if not samples:
        return []
    total = sum(s["weight"].sum() for s in samples)
    near: dict[int, object] = {}
    for s in samples:
        s["near_keys"] = {int(cam.key) for cam in s["near"]}
        for cam in s["near"]:
            near.setdefault(int(cam.key), cam)
    used: dict[int, float] = {}
    for s in samples:
        keys, w = s["keys"], s["weight"]
        for k in np.unique(keys[s["got"]]):
            used[int(k)] = used.get(int(k), 0.0) + float(w[keys == k].sum() / total)
    out = []
    for cam in near.values():
        sensor = chunk.sensor(cam)
        framed = seen = 0.0
        nadirs, offs, gsds, weights = [], [], [], []
        for s in samples:
            if int(cam.key) not in s["near_keys"]:  # each part with its own candidates, as when it is alone
                continue
            pts, w, ctx = s["pts"], s["weight"], s["ctx"]
            px, depth, inside = project_valid(chunk, cam, pts)
            if not inside.any():
                continue
            framed += float(w[inside].sum())
            if raycaster is not None:
                idx = np.nonzero(inside)[0]
                seen += float((raycaster.visible_from(cam.center, pts[idx], abs_tol=ctx.abs_tol) * w[idx]).sum())
            else:
                seen += float(w[inside].sum())
            ray = pts[inside] - cam.center
            ray /= np.linalg.norm(ray, axis=1, keepdims=True)
            nadirs.append(np.clip(-(ray @ ctx.up_int), 0, 1))
            offs.append(np.hypot(px[inside, 0] / sensor.width - 0.5, px[inside, 1] / sensor.height - 0.5))
            gsds.append(depth[inside] / sensor.focal_px * chunk.scale)
            weights.append(w[inside])
        if not weights:
            continue
        nadir, off, gsd, wi = (np.concatenate(a) for a in (nadirs, offs, gsds, weights))
        out.append({"label": cam.label, "key": cam.key, "coverage": float(framed / total),
                    "visible": float(seen / framed) if framed > 0 else 1.0,
                    "angle": float(np.degrees(np.arccos(np.clip(np.average(nadir, weights=wi), 0, 1)))),
                    "gsd": float(_weighted_median(gsd, wi)),
                    "score": float(np.average((nadir ** 2) * (1 - off) / np.maximum(gsd, 1e-12), weights=wi)),
                    "used": used.get(int(cam.key), 0.0)})
    out.sort(key=lambda d: -d["coverage"] * d["score"])
    return out[:limit]


def preview_grid(polygon, max_side: int = 320, margin: float = 0.1):
    """The grid of the previews of an area: bounds (xmin, ymin, xmax, ymax) of ``polygon`` and
    ``margin`` around it, shape (rows, columns) with at most ``max_side`` cells a side, cell size."""
    geom = _geometry(polygon)
    x0, y0, x1, y1 = geom.bounds
    m = margin * max(x1 - x0, y1 - y0)
    x0, y0, x1, y1 = x0 - m, y0 - m, x1 + m, y1 + m
    res = max(x1 - x0, y1 - y0) / max_side
    shape = (max(1, int(np.ceil((y1 - y0) / res - 1e-6))), max(1, int(np.ceil((x1 - x0) / res - 1e-6))))
    return (x0, y1 - shape[0] * res, x0 + shape[1] * res, y1), shape, res


def preview_area(chunk: Chunk, polygon, photos=None, max_side: int = 320, margin: float = 0.1,
                 patches_too: bool = True) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """The orthophoto of the area of ``polygon`` (and ``margin`` around it) from ``photos``
    only (labels; None: the photos the orthomosaic would choose, with its patches), RGBA
    ``(h, w, 4)``, and its bounds (xmin, ymin, xmax, ymax)."""
    from .ortho import correction_for, render_area, stored_blending, stored_tone

    bounds, shape, res = preview_grid(polygon, max_side, margin)
    cams = None if photos is None else [chunk.camera(p) for p in photos]
    meta = chunk.meta.get("orthomosaic") or {}
    blending, sigma = stored_blending(meta)
    tone = stored_tone(meta)  # cells of the orthomosaic: the same metres on the cells of the preview
    if tone and meta.get("resolution"):
        tone *= float(meta["resolution"]) / res
    rgba = render_area(chunk, (bounds[0], bounds[3]), shape, res, cams=cams, surface=_surface_kind(chunk),
                       max_angle=89.0 if photos is not None else meta.get("max_angle", 70.0),
                       patches=patches(chunk) if (photos is None and patches_too) else None,
                       blending=blending, blend_sigma=sigma, tone_sigma=tone,
                       max_cameras=len(cams) if cams else meta.get("max_cameras", 8),
                       correction=correction_for(chunk, bool(meta.get("colour_correction"))))
    return np.moveaxis(rgba, 0, -1), bounds


def previews(chunk: Chunk, polygon, photos, max_side: int = 320, surfaces=SURFACES, progress=None,
             frame: str | None = None):
    """What a patch of ``polygon`` would look like with each photo: ``({(label, surface): RGBA
    (h, w, 4)}, now, bounds)`` - inside the polygon the area from that photo alone, outside it
    the orthomosaic as it is (``now``, None without one), over :func:`preview_grid`. Quick: one
    photo frames every cell it sees, so no occlusion is tested. On the elevation ``frame`` the
    area is on its relief (``surfaces`` is "dem" only) and ``now`` is its orthophoto."""
    from shapely import contains_xy

    from .ortho import _context, _on_grid, _PhotoCache, _surface, _tile, correction_for

    refuse_rasters(chunk, frame)
    progress = progress or (lambda *_a, **_k: None)
    bounds, shape, res = preview_grid(polygon, max_side)
    rows, cols = np.mgrid[0:shape[0], 0:shape[1]]
    inside = contains_xy(_geometry(polygon), bounds[0] + (cols + 0.5) * res, bounds[3] - (rows + 0.5) * res)
    lock = threading.Lock()
    if frame is None:
        now = current_area(chunk, bounds, shape)
        kind = _surface_kind(chunk)
        raycaster = None
        if kind == "model" or chunk.dem_path is None:
            from .visibility import raycaster_for_chunk

            raycaster = raycaster_for_chunk(chunk)  # the surface itself is the model
        surf = _on_grid(_surface(chunk, res, kind, raycaster, lock), (bounds[0], bounds[3]), shape, res)
        colour_correction = bool((chunk.meta.get("orthomosaic") or {}).get("colour_correction"))
    else:
        from .elevation import elevation_paths
        from .visibility import raycaster_for_chunk

        entry = entry_of(chunk, frame)
        now = current_area(chunk, bounds, shape, path=elevation_paths(chunk, entry)[0])
        surfaces = ("dem",)  # the relief of the elevation: there is no ground around an area of a wall
        raycaster = raycaster_for_chunk(chunk)
        surf = _frame_surface(chunk, entry, (bounds[0], bounds[3]), shape, res, raycaster, lock)
        colour_correction = bool(entry.get("colour_correction"))
    cams = [chunk.camera(p) for p in photos]
    cache = _PhotoCache(len(cams) + 2, correction_for(chunk, colour_correction))
    out = {}
    jobs = [(cam, s) for cam in cams for s in surfaces]
    for i, (cam, s) in enumerate(jobs):
        progress(i / max(len(jobs), 1), f"Area vista da {cam.label}")
        patch = {"id": "anteprima", "polygon": np.asarray(polygon, float)[:, :2].tolist(), "photos": [cam.label],
                 "mode": "assign", "surface": s}
        ctx = _context(chunk, res, [cam], surf, raycaster, "disabled", 89.0, 1, 1, None, [patch],
                       max(shape), lock)  # one photo: nothing to blend
        ctx.cache, ctx.occlusion = cache, False
        if frame is not None:
            ctx.frame = surf.frame
        block = _tile(ctx, 0, 0)
        rgba = np.zeros((*shape, 4), np.uint8) if block is None else np.moveaxis(block, 0, -1)
        img = (now.copy() if now is not None else np.zeros((*shape, 4), np.uint8))
        img[inside] = rgba[inside]
        out[(cam.label, s)] = img
    return out, now, bounds


def current_area(chunk: Chunk, bounds, shape, path=None) -> np.ndarray | None:
    """The orthomosaic of the project (or the raster ``path``, e.g. the orthophoto of an elevation) over ``bounds``
    (xmin, ymin, xmax, ymax) at ``shape``, RGBA ``(h, w, 4)`` (None without the file)."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds

    path = chunk.orthomosaic_path if path is None else Path(path)
    if path is None or not path.exists():
        return None
    with rasterio.open(path) as src:
        win = from_bounds(*bounds, transform=src.transform)
        n = min(src.count, 4)
        arr = src.read(list(range(1, n + 1)), window=win, out_shape=(n, *shape), boundless=True, fill_value=0,
                       resampling=Resampling.average)
    if n < 4:
        arr = np.concatenate([arr, np.full((4 - n, *shape), 255, np.uint8)])
    return np.moveaxis(arr, 0, -1).astype(np.uint8)


# ---------------------------------------------------------------- the texture
def _texture_mesh(chunk: Chunk):
    from ..io.mesh_ply import read_mesh

    path = chunk.product_path("model")
    tex = chunk.product_path("model_textured")
    if path is None or not path.exists() or tex is None or not tex.exists():
        raise RuntimeError("build the texture of the model first")
    if tex.suffix.lower() not in (".jpg", ".jpeg", ".png", ".tif", ".tiff"):
        raise RuntimeError("the texture of this model is an old OBJ: build the texture again to correct it")
    mesh = read_mesh(path)
    if mesh.texcoords is None:
        raise RuntimeError("the model has no texture coordinates: build the texture again")
    return mesh, tex


def faces_in_polygon(chunk: Chunk, polygon, mesh=None) -> np.ndarray:
    """Faces of the model whose centre lies inside ``polygon`` seen from above (CRS)."""
    from shapely import contains_xy

    from ..io.mesh_ply import read_mesh

    geom = _geometry(polygon)
    if mesh is None:
        path = chunk.product_path("model")
        if path is None or not path.exists():
            raise RuntimeError("build the model first")
        mesh = read_mesh(path)
    x0, y0, x1, y1 = geom.bounds
    out = []
    step = 2_000_000
    for s in range(0, len(mesh.faces), step):
        f = mesh.faces[s:s + step]
        c = chunk.to_world(mesh.xyz[f].mean(axis=1))
        box = (c[:, 0] >= x0) & (c[:, 0] <= x1) & (c[:, 1] >= y0) & (c[:, 1] <= y1)
        idx = np.nonzero(box)[0]
        out.append(s + idx[contains_xy(geom, c[idx, 0], c[idx, 1])])
    return np.concatenate(out) if out else np.zeros(0, int)


def _texels(tri: np.ndarray, width: int, height: int, margin: float = 0.75):
    """Texels of triangles in the texture (pixel corners ``(k, 3, 2)``, x right, y down): the
    index of the triangle, the column and row of every texel whose centre is inside it (or less
    than ``margin`` px outside, so that no seam is left) and its barycentric coordinates."""
    lo = np.floor(tri.min(axis=1)).astype(np.int64) - 1
    hi = np.ceil(tri.max(axis=1)).astype(np.int64) + 1
    side = (hi - lo).max(axis=1)
    order = np.argsort(side, kind="stable")
    sorted_side = side[order]
    faces_out, cols_out, rows_out, bary_out = [], [], [], []
    start = 0
    while start < len(order):
        stop = int(np.searchsorted(sorted_side, 2 * sorted_side[start], side="right"))
        group = order[start:stop]
        n = int(side[group].max())
        gy, gx = np.mgrid[0:n, 0:n]
        batch = max(1, 1_000_000 // (n * n))
        for b0 in range(0, len(group), batch):
            f = group[b0:b0 + batch]
            a, b, c = tri[f, 0], tri[f, 1], tri[f, 2]
            v0, v1 = b - a, c - a
            d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
            den = d00 * d11 - d01 ** 2
            good = np.abs(den) > 1e-12
            if not good.any():
                continue
            f, a, v0, v1, d00, d01, d11, den = f[good], a[good], v0[good], v1[good], d00[good], d01[good], \
                d11[good], den[good]
            cx = lo[f, 0][:, None, None] + gx[None] + 0.5
            cy = lo[f, 1][:, None, None] + gy[None] + 0.5
            px, py = cx - a[:, 0, None, None], cy - a[:, 1, None, None]
            d20 = px * v0[:, 0, None, None] + py * v0[:, 1, None, None]
            d21 = px * v1[:, 0, None, None] + py * v1[:, 1, None, None]
            v = (d11[:, None, None] * d20 - d01[:, None, None] * d21) / den[:, None, None]
            w = (d00[:, None, None] * d21 - d01[:, None, None] * d20) / den[:, None, None]
            u = 1.0 - v - w
            area2 = np.abs(v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0])
            # the margin in barycentric units: margin / height of the triangle on each edge
            e_bc = np.linalg.norm(tri[f, 2] - tri[f, 1], axis=1)
            e_ca = np.linalg.norm(tri[f, 0] - tri[f, 2], axis=1)
            e_ab = np.linalg.norm(tri[f, 1] - tri[f, 0], axis=1)
            mu, mv, mw = (margin * e / np.maximum(area2, 1e-12) for e in (e_bc, e_ca, e_ab))
            inside = (u >= -mu[:, None, None]) & (v >= -mv[:, None, None]) & (w >= -mw[:, None, None])
            inside &= (cx >= 0) & (cx < width) & (cy >= 0) & (cy < height)
            k, r, q = np.nonzero(inside)
            if not len(k):
                continue
            bary = np.clip(np.stack([u[k, r, q], v[k, r, q], w[k, r, q]], 1), 0, None)
            bary /= np.maximum(bary.sum(1, keepdims=True), 1e-12)
            faces_out.append(f[k])
            cols_out.append(cx[k, r, q].astype(np.int64))
            rows_out.append(cy[k, r, q].astype(np.int64))
            bary_out.append(bary)
        start = stop
    if not faces_out:
        return np.zeros(0, int), np.zeros(0, int), np.zeros(0, int), np.zeros((0, 3))
    return np.concatenate(faces_out), np.concatenate(cols_out), np.concatenate(rows_out), np.concatenate(bary_out)


def photos_for_faces(chunk: Chunk, faces, limit: int = 12, skip_unreadable: bool = True) -> list[dict]:
    """The photos that see the faces ``faces`` of the model, best first (``label``, ``key``,
    ``coverage``, ``angle`` between the view and the faces, ``gsd``, ``score``)."""
    from ..io.mesh_ply import read_mesh
    from .visibility import Raycaster, project_valid, readable_cameras

    path = chunk.product_path("model")
    if path is None or not path.exists():
        raise RuntimeError("build the model first")
    mesh = read_mesh(path)
    faces = np.unique(np.asarray(faces, int))
    if len(faces) > 3000:  # a sample is enough to rank the photos
        faces = faces[np.linspace(0, len(faces) - 1, 3000).astype(int)]
    tri = mesh.xyz[mesh.faces[faces]]
    centre = tri.mean(axis=1)
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-20)
    cams, _bad = readable_cameras(chunk, skip_unreadable)
    rc = Raycaster(mesh.xyz, mesh.faces)
    out = []
    for cam in cams:
        px, depth, inside = project_valid(chunk, cam, centre)
        if not inside.any():
            continue
        to_cam = cam.center - centre
        dist = np.linalg.norm(to_cam, axis=1)
        cos = (normal * to_cam).sum(1) / np.maximum(dist, 1e-20)
        seen = inside & (cos > 0.1)
        if seen.any():
            idx = np.nonzero(seen)[0]
            pts = centre[idx] + normal[idx] * 1e-6 * dist[idx, None]
            seen[idx[~rc.visible_from(cam.center, pts)]] = False
        if not seen.any():
            continue
        sensor = chunk.sensor(cam)
        gsd = depth[seen] / sensor.focal_px * chunk.scale
        out.append({"label": cam.label, "key": cam.key, "coverage": float(seen.mean()),
                    "angle": float(np.degrees(np.arccos(np.clip(np.mean(cos[seen]), -1, 1)))),
                    "gsd": float(np.median(gsd)),
                    "score": float(np.mean(cos[seen] * (sensor.focal_px / dist[seen]) ** 2))})
    out.sort(key=lambda d: -d["coverage"] * d["score"])
    return out[:limit]


def preview_faces(chunk: Chunk, faces, photo, max_side: int = 320) -> np.ndarray | None:
    """The part of a photo where the faces ``faces`` are seen, with their outline, RGBA
    ``(h, w, 4)`` (None when the photo does not see them)."""
    import cv2

    from ..io.mesh_ply import read_mesh
    from .visibility import project_valid, read_photo

    cam = chunk.camera(photo)
    mesh = read_mesh(chunk.product_path("model"))
    faces = np.unique(np.asarray(faces, int))
    pts = mesh.xyz[mesh.faces[faces]].reshape(-1, 3)
    px, _depth, ok = project_valid(chunk, cam, pts, margin=0)
    if not ok.any():
        return None
    img = read_photo(cam)
    good = px[ok]
    (x0, y0), (x1, y1) = good.min(axis=0), good.max(axis=0)
    m = 0.15 * max(x1 - x0, y1 - y0, 16)
    x0, y0 = int(max(0, np.floor(x0 - m))), int(max(0, np.floor(y0 - m)))
    x1, y1 = int(min(img.shape[1], np.ceil(x1 + m))), int(min(img.shape[0], np.ceil(y1 + m)))
    crop = img[y0:y1, x0:x1].copy()
    tri = px.reshape(-1, 3, 2)
    seen = ok.reshape(-1, 3).all(axis=1)
    poly = [np.round(t - [x0 + 0.5, y0 + 0.5]).astype(np.int32) for t in tri[seen][:20000]]
    overlay = crop.copy()
    cv2.fillPoly(overlay, poly, (255, 0, 255))
    crop = cv2.addWeighted(overlay, 0.25, crop, 0.75, 0)
    k = max_side / max(crop.shape[:2])
    if k < 1:
        crop = cv2.resize(crop, (max(1, int(crop.shape[1] * k)), max(1, int(crop.shape[0] * k))),
                          interpolation=cv2.INTER_AREA)
    rgba = np.dstack([crop[..., ::-1], np.full(crop.shape[:2], 255, np.uint8)])
    return rgba


def retexture(chunk: Chunk, photos, faces=None, polygon=None, mode: str = "assign",
              progress: Progress | None = None, skip_unreadable: bool = True) -> dict:
    """Colour again the faces ``faces`` of the textured model (or those inside ``polygon``
    seen from above) from ``photos`` (labels; ``mode="exclude"``: from every photo but
    them). Every face takes the best of those photos that sees it; texels no chosen photo sees
    keep their colour. The texture image is written in the chunk folder (a texture of another
    program is copied first). Returns ``{"faces", "coloured", "texels"}``."""
    import cv2

    from ..io.mesh_ply import write_mesh
    from .texturing import _face_camera_choice
    from .visibility import ImageCache, Raycaster, project_valid, readable_cameras, sample

    progress = as_progress(progress)
    if mode not in MODES:
        raise ValueError(f"mode: one of {', '.join(MODES)}")
    mesh, tex = _texture_mesh(chunk)
    if faces is None:
        if polygon is None:
            raise ValueError("give the faces or a polygon")
        faces = faces_in_polygon(chunk, polygon, mesh=mesh)
    faces = np.unique(np.asarray(faces, int))
    if not len(faces):
        raise ValueError("no face of the model in the area")
    labels = {chunk.camera(p).label for p in photos}
    cams_all, _bad = readable_cameras(chunk, skip_unreadable)
    cams = [c for c in cams_all if (c.label in labels) == (mode == "assign")]
    if not cams:
        raise ValueError("none of these photos can be used")
    verts, tris = mesh.xyz, mesh.faces
    progress(0.02, f"Texture: {len(faces):,} faces from {len(cams)} photos")
    raycaster = Raycaster(verts, tris)
    choice = _face_camera_choice(chunk, verts, tris[faces], raycaster, progress.sub(0.02, 0.38), cams=cams)
    from .ortho import correction_for
    from .texturing import texture_pages

    pages = texture_pages(chunk) or [tex]
    names = mesh.texture_files if len(pages) > 1 else [tex.name]
    page_of = (np.asarray(mesh.texnumber)[faces] if mesh.texnumber is not None and len(pages) > 1
               else np.zeros(len(faces), int))
    cache = ImageCache(chunk, 3, correction_for(chunk, bool((chunk.meta.get("texture") or {}).get("colour_correction"))))
    written, renamed = 0, False
    chunk._before_product_write("model_textured")
    for n_page, pg in enumerate(np.unique(page_of)):  # each page of the texture the faces are on
        path = pages[pg]
        atlas = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if atlas is None:
            raise RuntimeError(f"cannot read the texture {path}")
        height, width = atlas.shape[:2]
        mine = np.nonzero(page_of == pg)[0]
        uv = mesh.texcoords[faces[mine]].reshape(-1, 3, 2).astype(np.float64)
        tri_px = np.stack([uv[..., 0] * width, (1.0 - uv[..., 1]) * height], -1)
        progress(0.42, "Texels of the faces")
        fi, cols, rows, bary = _texels(tri_px, width, height)
        used = np.unique(choice[mine][choice[mine] >= 0])
        for done, k in enumerate(used):
            sel = np.nonzero(choice[mine][fi] == k)[0]
            pts = (bary[sel, :, None] * verts[tris[faces[mine][fi[sel]]]]).sum(axis=1)
            px, _d, ok = project_valid(chunk, cams[k], pts, margin=0)
            if ok.any():
                col = sample(cache.get(cams[k]), px[ok]).astype(np.float64)
                atlas[rows[sel[ok]], cols[sel[ok]]] = np.clip(col + 0.5, 0, 255).astype(np.uint8)
                written += int(ok.sum())
            progress(0.45 + 0.5 * (n_page + (done + 1) / max(len(used), 1)) / len(np.unique(page_of)),
                     f"Texture from {cams[k].label}")
        own = chunk.data_dir / ("model_texture.jpg" if pg == 0 else f"model_texture_{pg}.jpg")
        out = path if path.resolve().parent == chunk.data_dir.resolve() else own
        ext = out.suffix.lower()
        params = [cv2.IMWRITE_JPEG_QUALITY, 95] if ext in (".jpg", ".jpeg") else []
        tmp = out.with_name(out.stem + ".tmp" + out.suffix)
        if not cv2.imwrite(str(tmp), atlas, params):
            raise RuntimeError(f"cannot write {out}")
        tmp.replace(out)
        if out != path:  # a texture of another program: the model now points at the copy
            names[pg] = out.name
            renamed = True
            if pg == 0:
                chunk._set_product("model_textured", out)
    if renamed:
        mesh.set_texture_files(names)
        chunk._set_product("model", write_mesh(chunk.own_product_path("model"), mesh))
    record = {"faces": int(len(faces)), "photos": sorted(labels), "mode": mode,
              "polygon": None if polygon is None else np.asarray(polygon, float)[:, :2].round(4).tolist()}
    chunk.meta.setdefault("texture", {}).setdefault("patches", []).append(record)
    progress(1.0, f"Texture corrected: {len(faces):,} faces")
    return {"faces": int(len(faces)), "coloured": int((choice >= 0).sum()), "texels": written}


__all__ = ["MODES", "SURFACES", "add_patch", "changed_patches", "clear_patches", "current_area", "entry_of",
           "faces_in_polygon", "patches", "photos_for_area", "photos_for_faces", "preview_area", "preview_faces",
           "preview_grid", "previews", "remove_patch", "retexture", "update_elevation", "update_orthomosaic"]
