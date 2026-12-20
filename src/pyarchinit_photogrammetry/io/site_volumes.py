"""Unit volumes (proxies) for the published web site.

A proxy built on a DEM at 1 cm has tens of thousands of faces per square metre; the site carries about
:data:`VOLUME_FACES` faces a volume and :data:`CHUNK_VOLUME_FACES` a chunk. Thinning must keep each solid
closed, its volume and its thickness: a layer a few centimetres thick must not collapse. :func:`thin_volume`
keeps a small solid as it is, else tries the quadric decimation of the meshing engine (Open3D, optional) and
accepts it only when it stays sound, else rebuilds the solid on a coarser grid from vertical rays, else
leaves the volume out.

In a site (product ``proxies`` of :func:`.site.export_site`) the volumes of a chunk are its entries of
``chunk.meta["proxies"]`` (:func:`entries`) read from their PLY (:func:`load`), thinned and packed
(:func:`prepare`, before the records of the site are matched, so that a volume left out has no record) and
written as ``data/[<n>/]proxies.glb`` and ``proxies.json`` (:func:`write`): no path, no id, no ``sito`` of an
entry.
"""
from __future__ import annotations

import logging
import math
import re

import numpy as np

log = logging.getLogger("pyarchinit_photogrammetry")

VOLUME_FACES = 20_000
CHUNK_VOLUME_FACES = 600_000

_VOLUME_TOLERANCE = 0.1  # relative
_Z_TOLERANCE = 0.005  # metres, on the lowest and the highest point
_FACE_SLACK = 1.1

PIECE_GAP = 0.05  # metres: what is nearer than this on the ground is one piece of its unit
PIECE_LEAST = 0.01  # of the plan of the unit: a smaller piece goes with the nearest one...
PIECE_AREA = 0.25  # square metres: ...unless it is as large as this, a pillar or a block
PIECE_FACES = 12  # at least, a piece: a box
PIECE_MANY = 200  # pieces of a unit: of more, the smallest go with the nearest one, and a note says it
NAME_CHARS = 80


def _sound(new, old, target_faces: int) -> bool:
    """``new`` may stand for ``old`` on the site: closed, no more than 10 % above the target faces, its volume
    within 10 % and its lowest and highest points within 5 mm."""
    if new is None or len(new.faces) == 0 or len(new.faces) > _FACE_SLACK * target_faces:
        return False
    if not new.is_watertight:
        return False
    v_old, v_new = abs(float(old.volume)), abs(float(new.volume))
    if abs(v_new - v_old) > _VOLUME_TOLERANCE * v_old:
        return False
    lo_old, hi_old = old.bounds[0][2], old.bounds[1][2]
    lo_new, hi_new = new.bounds[0][2], new.bounds[1][2]
    return abs(lo_new - lo_old) <= _Z_TOLERANCE and abs(hi_new - hi_old) <= _Z_TOLERANCE


def _plan_area(mesh) -> float:
    """Area of the solid seen from above: every vertical line through it crosses the surface twice, so the
    projected areas of all faces add up to twice the plan."""
    tri = np.asarray(mesh.triangles)
    e1, e2 = tri[:, 1, :2] - tri[:, 0, :2], tri[:, 2, :2] - tri[:, 0, :2]
    return float(np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum() / 4.0)


def _regrid(mesh, target_faces: int):
    """The solid rebuilt as a prism on a grid of side ``sqrt(plan_area * 6 / target_faces)`` (:func:`_prism_on`);
    the walls take faces too, so a solid over the target is built again on a grid made coarser by the excess (a
    few times at most). ``None`` when nothing is left."""
    plan = _plan_area(mesh)
    if not plan > 0 or target_faces <= 0:
        return None
    side = math.sqrt(plan * 6.0 / target_faces)
    new = None
    for _ in range(4):
        new = _prism_on(mesh, side)
        if new is None or len(new.faces) <= target_faces:
            return new
        side *= math.sqrt(len(new.faces) / target_faces) * 1.02
    return new


def _prism_on(mesh, side: float):
    """The solid rebuilt as a prism on a grid of cells of ``side``: a vertical ray at each cell centre, cells hit
    at least twice, top the highest hit and bottom the lowest. ``None`` when nothing is left."""
    from ..archaeo.proxies import prism_mesh, surfaces

    (x_min, y_min, z_min), (x_max, y_max, z_max) = mesh.bounds
    nx = max(1, int(math.ceil((x_max - x_min) / side)))
    ny = max(1, int(math.ceil((y_max - y_min) / side)))
    dx, dy = (x_max - x_min) / nx, -(y_max - y_min) / ny  # north-up rows, as a DEM
    cx = x_min + (np.arange(nx) + 0.5) * dx
    cy = y_max + (np.arange(ny) + 0.5) * dy
    gx, gy = np.meshgrid(cx, cy)
    start = float(z_max) + 1.0
    origins = np.column_stack([gx.ravel(), gy.ravel(), np.full(gx.size, start)])
    dirs = np.tile([0.0, 0.0, -1.0], (gx.size, 1))
    locs, ray_idx, _ = mesh.ray.intersects_location(origins, dirs, multiple_hits=True)
    if len(ray_idx) == 0:
        return None
    count = np.bincount(ray_idx, minlength=gx.size)
    top = np.full(gx.size, -np.inf)
    bottom = np.full(gx.size, np.inf)
    np.maximum.at(top, ray_idx, locs[:, 2])
    np.minimum.at(bottom, ray_idx, locs[:, 2])
    mask = (count >= 2).reshape(gx.shape)
    if not mask.any():
        return None
    top = np.where(mask.ravel(), top, 0.0).reshape(gx.shape)
    bottom = np.where(mask.ravel(), bottom, 0.0).reshape(gx.shape)
    hi, lo = surfaces(top, bottom)
    return prism_mesh(hi, lo, mask, float(x_min), float(y_max), dx, dy)


def thin_volume(mesh, target_faces: int):
    """``(mesh, how)``: ``how`` is ``"kept"`` (already small enough, the same object), ``"quadric"``
    (decimated), ``"regrid"`` (rebuilt on a coarser grid) or ``"dropped"`` (``mesh`` is ``None``: no thinned
    solid was sound, the caller leaves the volume out with a note)."""
    if len(mesh.faces) <= target_faces:
        return mesh, "kept"
    from ..engine import meshing

    try:
        new = meshing._decimate(mesh, target_faces)
    except Exception:  # noqa: BLE001 - Open3D is optional and may fail on any mesh
        new = None
    if new is not None and new is not mesh and _sound(new, mesh, target_faces):
        return new, "quadric"
    try:
        new = _regrid(mesh, target_faces)
    except Exception:  # noqa: BLE001 - a ray engine failure leaves the volume out
        new = None
    if new is not None and new.is_watertight and len(new.faces) <= _FACE_SLACK * target_faces:
        return new, "regrid"
    return None, "dropped"


# ------------------------------------------------------------------------------------------------ the volumes of a chunk
def path(chunk, entry: dict):
    """The PLY of ``entry`` (written relative to ``chunk.data_dir``)."""
    from ..archaeo.proxies import file_path

    return file_path(chunk.data_dir, entry)


def entries(chunk) -> list[dict]:
    """The well-formed entries of ``chunk.meta["proxies"]``: a dict with a ``file`` relative to the folder of the
    chunk's data, inside it. Whether the file is there is :func:`load`'s to say."""
    from pathlib import PurePath

    out = []
    for e in chunk.meta.get("proxies") or []:
        if not isinstance(e, dict) or not isinstance(e.get("file"), str) or not e["file"].strip():
            continue
        p = PurePath(e["file"].replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts:
            continue
        out.append(e)
    return out


def present(chunk) -> list[dict]:
    """The entries (:func:`entries`) whose file is there."""
    return [e for e in entries(chunk) if path(chunk, e).is_file()]


def listed(chunk) -> list[dict]:
    """The entries :func:`load` would read, short of reading their files: present (:func:`present`) with their
    heights as pairs. Cheap: what the pane counts while the user ticks its boxes."""
    return [e for e in present(chunk) if _pair(e.get("z_top")) and _pair(e.get("z_bottom"))]


def _name(entry: dict) -> str:
    from ..archaeo.proxies import proxy_name

    return str(entry.get("name") or proxy_name(entry.get("tipo"), entry.get("us")))


def _pair(value) -> bool:
    """A height pair of an entry (``z_top``, ``z_bottom``) as the program writes it: absent, or a list."""
    return value is None or isinstance(value, (list, tuple))


def load(chunk, notes: list[str]) -> list[tuple[dict, object]]:
    """``[(entry, mesh), ...]``: the volumes of ``chunk`` read from their PLY (world coordinates); an entry that is
    malformed (its heights not pairs), a file that is missing or unreadable, or one with no faces is left out with
    a note in ``notes``. An open mesh is read all the same (blender-em keeps some open on purpose): at or under the
    target of faces it is published as given, over it :func:`thin_volume` rebuilds it closed or leaves it out."""
    import trimesh

    out = []
    for e in entries(chunk):
        if not (_pair(e.get("z_top")) and _pair(e.get("z_bottom"))):
            notes.append(f"{chunk.label}: volume {_name(e)} left out (malformed entry)")
            continue
        p = path(chunk, e)
        if not p.is_file():
            notes.append(f"{chunk.label}: volume {_name(e)} left out (missing)")
            continue
        try:
            mesh = trimesh.load(str(p), force="mesh", process=True)
        except Exception:  # noqa: BLE001 - any broken file leaves the volume out, never the site
            mesh = None
        if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
            notes.append(f"{chunk.label}: volume {_name(e)} left out (unreadable)")
            continue
        out.append((e, mesh))
    return out


def lowest(loaded) -> float | None:
    """The lowest point of the volumes ``loaded`` (:func:`load`), None without any."""
    lows = [float(m.bounds[0][2]) for _e, m in loaded]
    return min(lows) if lows else None


def bounds(loaded) -> tuple[float, float, float, float] | None:
    """The plan box of the volumes ``loaded`` (:func:`load`)."""
    if not loaded:
        return None
    lo = np.min([m.bounds[0] for _e, m in loaded], axis=0)
    hi = np.max([m.bounds[1] for _e, m in loaded], axis=0)
    return float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])


def _height(value, dz: float):
    try:
        z = float(value)
    except (TypeError, ValueError):
        return None
    return round(z - dz, 3) if math.isfinite(z) else None


def _number(value, digits: int):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return round(x, digits) if math.isfinite(x) else None


def _part(mesh, faces):
    """The solid of the ``faces`` of ``mesh`` alone."""
    import trimesh

    own = np.asarray(mesh.faces)[faces]
    used, index = np.unique(own, return_inverse=True)
    return trimesh.Trimesh(np.asarray(mesh.vertices)[used], index.reshape(own.shape), process=False)


def _shares(counts: list[int], target: int) -> list[int]:
    """The faces each piece of a solid may have, of the ``target`` of the whole: a small piece keeps its own, the others
    part what is left, half of it alike and half by their size; never less than :data:`PIECE_FACES`, even over the
    target."""
    shares = [0] * len(counts)
    left, order = target, sorted(range(len(counts)), key=lambda i: counts[i])
    while order and counts[order[0]] <= left // len(order):
        shares[order[0]] = counts[order[0]]
        left -= counts[order.pop(0)]
    total = sum(counts[i] for i in order)
    for i in order:
        shares[i] = max(PIECE_FACES, int(left / len(order) / 2 + left * counts[i] / total / 2))
    return shares


def _thinned(chunk, loaded, parted, target: int, notes: list[str]) -> list[tuple[dict, list, list]]:
    """``[(entry, solids, pieces), ...]``: each volume thinned to ``target`` faces, whole (one solid, no pieces) or, for a
    unit in :func:`pieces` (``parted``), a solid each. A piece that cannot be thinned leaves its unit whole,
    with a note."""
    def thin(mesh, faces):
        new, _how = thin_volume(mesh, faces)
        if new is None and faces < 4 * PIECE_FACES:  # so few that its shape cannot be kept: a few more
            new, _how = thin_volume(mesh, 4 * PIECE_FACES)
        return new

    out = []
    for (e, mesh), (solids, apart) in zip(loaded, parted):
        if apart:
            new = [thin(m, t) for m, t in zip(solids, _shares([len(m.faces) for m in solids], target))]
            if all(m is not None for m in new):
                out.append((e, new, apart))
                continue
            notes.append(f"{chunk.label}: volume {_name(e)} in one piece (a piece of it could not be thinned)")
        new, _how = thin_volume(mesh, target)
        if new is None:
            notes.append(f"{chunk.label}: volume {_name(e)} left out (it could not be thinned to {target} faces "
                         "and stay closed)")
            continue
        out.append((e, [new], []))
    return out


def _footprint(flat, faces, points):
    """The plan of a connected solid: its triangles ``faces`` of the plan ``points``, joined. The triangles that look up
    cover it once in a solid built on a DEM, and then their outline is enough (a million faces in a second or two)."""
    import shapely

    e1, e2 = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
    area = (e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2
    up = area > 0
    whole = float(area[up].sum())
    if whole > 0 and abs(whole + float(area[~up].sum())) <= 1e-6 * whole:
        edges = np.sort(np.vstack([faces[up][:, [0, 1]], faces[up][:, [1, 2]], faces[up][:, [2, 0]]]), axis=1)
        edges, times = np.unique(edges, axis=0, return_counts=True)
        try:
            outline = shapely.build_area(shapely.multilinestrings(points[edges[times == 1]]))
        except shapely.errors.GEOSException:  # lines that cross: the sides of a wall measured are not upright
            outline = shapely.Polygon()
        box = (*flat.reshape(-1, 2).min(axis=0), *flat.reshape(-1, 2).max(axis=0))
        if not outline.is_empty and abs(outline.area - whole) <= 1e-6 * whole and np.allclose(outline.bounds, box, rtol=0, atol=1e-6):
            return outline  # where two of them overlap, the areas would differ
    solid = flat[area != 0]
    return shapely.union_all(shapely.polygons(solid if len(solid) else flat[:1]))


def pieces(mesh, joined: list | None = None) -> list[dict]:
    """The separate pieces of the solid of a unit (the walls of one masonry unit), the largest first:
    ``[{"faces": indices, "area": m² on the plan}, ...]``; ``[]`` when it is one piece, or no solid at all.

    Apart means apart on the ground, by :data:`PIECE_GAP`: the blocks of one wall that touch, overlap or lie one over
    the other are one piece. A crumb - less than :data:`PIECE_LEAST` of the unit and than :data:`PIECE_AREA` - goes with
    the piece nearest to it, and so do the smallest of more than :data:`PIECE_MANY` (``joined``: their number is added
    to it)."""
    import shapely
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    faces, points = np.asarray(mesh.faces), np.asarray(mesh.vertices, float)
    if not len(faces) or not np.isfinite(points).all():
        return []

    if len(points) > 2 * len(faces):  # loose triangles: a closed solid has half as many points as faces
        points, one = np.unique(points, axis=0, return_inverse=True)
        faces = one.reshape(-1)[faces]

    def groups(a, b, n):
        return connected_components(coo_matrix((np.ones(len(a), np.int8), (a, b)), (n, n)), directed=False)[1]

    edges = np.vstack([faces[:, :2], faces[:, 1:]])
    _, of_face = np.unique(groups(*edges.T, len(points))[faces[:, 0]], return_inverse=True)
    of_face = of_face.reshape(-1)
    if of_face.max() == 0:
        return []
    points = points[:, :2] - points[:, :2].min(axis=0)
    solids = np.split(np.argsort(of_face, kind="stable"), np.cumsum(np.bincount(of_face))[:-1])
    plans = np.array([_footprint(points[faces[own]], faces[own], points) for own in solids])
    a, b = shapely.STRtree(plans).query(plans, predicate="dwithin", distance=PIECE_GAP)
    near = groups(a, b, len(plans))
    near = np.unique(near, return_inverse=True)[1].reshape(-1)
    if near.max() == 0:
        return []
    plans = np.array([shapely.union_all(plans[own]) for own in
                      np.split(np.argsort(near, kind="stable"), np.cumsum(np.bincount(near))[:-1])])
    areas = shapely.area(plans)
    order = np.lexsort((np.arange(len(areas)), -np.round(areas, 3)))
    big = order[(areas[order] >= PIECE_LEAST * areas.sum()) | (areas[order] >= PIECE_AREA)]
    if len(big) < 2:
        return []
    if len(big) > PIECE_MANY:
        if joined is not None:
            joined.append(len(big) - PIECE_MANY)
        big = big[:PIECE_MANY]
    home = np.zeros(len(plans), int)
    home[big] = np.arange(len(big))
    small = np.setdiff1d(np.arange(len(plans)), big)
    if len(small):
        of, to = shapely.STRtree(plans[big]).query_nearest(plans[small], all_matches=False)
        home[small[of]] = to
    piece, total = home[near][of_face], np.bincount(home, weights=areas)
    return [{"faces": np.flatnonzero(piece == i), "area": float(total[i])} for i in
            np.lexsort((np.arange(len(total)), -np.round(total, 3)))]


def prepare(chunk, loaded, shift, frame: str, scrub, notes: list[str]) -> dict | None:
    """The volumes ``loaded`` (:func:`load`) of ``chunk`` thinned and packed as ``proxies.glb``, before anything
    is written: ``{"kept": [(entry, thinned mesh), ...], "keys", "parts", "blob", "lo", "hi", "origin"}``, None when no
    volume is left. Run before the records are matched (``kept`` are the volumes the site publishes).

    Each volume is thinned to ``min(VOLUME_FACES, CHUNK_VOLUME_FACES // n)`` faces (:func:`thin_volume`); a
    ``proxies.glb`` over the limit of a Pages file has its targets halved once, else the volumes are left out with
    a note. ``shift``: the local frame (``frame == "local"``); in ``"crs"`` the positions are around the centre of
    the volumes, the ``origin`` of the layer. A measured unit in separate :func:`pieces` has a node each
    (``USM20#1``...; ``parts``, one list a volume, empty for a unit in one piece), parted as it was built and then thinned
    piece by piece, so that near walls do not grow together; a hypothesis is one element, as it was modelled. ``scrub``: what removes the paths of the computer from a text (the
    keys, the names of the nodes)."""
    import trimesh

    from .site_publish import PAGES_FILE_BYTES
    from .web import _glb

    if not loaded:
        return None
    target = min(VOLUME_FACES, CHUNK_VOLUME_FACES // len(loaded))
    parted = [_parted(chunk, e, mesh, notes) for e, mesh in loaded]
    for attempt in (target, target // 2):
        tried: list[str] = []
        kept = _thinned(chunk, loaded, parted, attempt, tried)
        if not kept:
            notes.extend(tried)
            return None
        lo = np.min([m.bounds[0] for _e, solids, _p in kept for m in solids], axis=0)
        hi = np.max([m.bounds[1] for _e, solids, _p in kept for m in solids], axis=0)
        if frame == "crs":
            centre = (lo + hi) / 2
            origin = [float(v) for v in centre]
        else:
            centre = np.array([shift.dx, shift.dy, shift.dz], float)
            origin = None
        keys, parts, names, prims = [], [], [], []
        for e, solids, apart in kept:
            key = scrub(_name(e)) or "volume"
            base, k = key, 2
            while key in keys:
                key, k = f"{base}-{k}", k + 1
            keys.append(key)
            parts.append([{"node": f"{key}#{k}", "area_m2": round(p["area"], 3)} for k, p in enumerate(apart, 1)])
            for node, mesh in zip([p["node"] for p in parts[-1]] or [key], solids):
                v = np.asarray(mesh.vertices, float) - centre
                names.append(node)
                prims.append({"position": np.column_stack([v[:, 0], v[:, 2], -v[:, 1]]),
                              "index": np.asarray(mesh.faces, np.uint32).ravel()})
        blob = _glb(prims, names=names)
        if len(blob) <= PAGES_FILE_BYTES:
            notes.extend(tried)
            return {"kept": [(e, solids[0] if len(solids) == 1 else trimesh.util.concatenate(solids))
                             for e, solids, _p in kept], "keys": keys, "parts": parts, "blob": blob, "lo": lo, "hi": hi, "origin": origin}
    notes.append(f"{chunk.label}: volumes left out (proxies.glb over {PAGES_FILE_BYTES // 2**20} MiB a file "
                 "even with half the faces)")
    return None


def _parted(chunk, entry: dict, mesh, notes: list[str]) -> tuple[list, list[dict]]:
    """``(solids, pieces)`` of the volume of ``entry``: ``([], [])`` for a hypothesis and a unit in one piece."""
    from ..archaeo.proxies import is_virtual

    if is_virtual(entry):
        return [], []
    try:
        joined: list[int] = []
        apart = pieces(mesh, joined)
        solids = [_part(mesh, p["faces"]) for p in apart]
    except Exception:  # noqa: BLE001 - a shape that cannot be parted stays whole
        log.exception("site: the volume %s of %s not parted in its pieces", _name(entry), chunk.label)
        notes.append(f"{chunk.label}: volume {_name(entry)} in one piece (its separate pieces could not be found)")
        return [], []
    if joined:
        notes.append(f"{chunk.label}: volume {_name(entry)}: {joined[0] + PIECE_MANY} separate pieces, the {joined[0]} "
                     f"smallest joined to the nearest of the {PIECE_MANY} largest")
    return solids, apart


def short_name(value):
    """What a unit is called, for a list: a text on one line of at most :data:`NAME_CHARS` characters, or one in each
    language (``{"it", "en"}``); None for anything else or nothing."""
    if isinstance(value, dict):
        out = {k: t for k in ("it", "en") if isinstance(value.get(k), str) and (t := short_name(value[k]))}
        return out or None
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return (text if len(text) <= NAME_CHARS else text[:NAME_CHARS - 1].rstrip() + "…") or None


def named(units, v: dict) -> dict | None:
    """The first of ``units`` (``{"tipo", "us", "area"}``) that names the volume ``v``: its type (``US`` when not
    given) and number, and its area when both have one."""
    from .site_records import _type, unit_text

    tipo, us, area = _type(v.get("tipo")), unit_text(v.get("us")), unit_text(v.get("area"))
    if not us:
        return None
    return next((u for u in units or () if _type(u.get("tipo")) == tipo and unit_text(u.get("us")) == us
                 and (not area or not unit_text(u.get("area")) or unit_text(u.get("area")) == area)), None)


def write(chunk, prepared, data, rel: str, shift, scrub, record_of, groups, notes: list[str],
          looks=None, words=None) -> dict | None:
    """Write the volumes ``prepared`` (:func:`prepare`) of ``chunk`` in ``data``: ``proxies.glb`` (one mesh and one
    node per volume, named by its key, Y-up as the tiles of the model) and ``proxies.json`` (what the viewer shows
    of each), and return their layer of ``site.json``; None when no volume is left (``prepared`` None).

    Heights less ``shift.dz``. ``scrub``: what removes the paths of the computer from a text; ``record_of(entry)``:
    the key of the record of a volume, None: no record (None: the site has no records, no ``record`` is written);
    ``groups``: the unit groups a plugin gives (:func:`apply_groups`; None: each volume the colour of the program by
    its index). The ``sito`` of an entry, its file and its ids are never written. A reconstructive hypothesis
    (:func:`..archaeo.proxies.is_virtual`) has ``virtual: true``, the colour of the virtual units of the Extended
    Matrix and an ``opacity`` of its own, whatever its group; a volume that is an estimate
    (:func:`..archaeo.proxies.is_approximate`) has ``approximate: true``. ``looks``: the ids (``id(entry)``) of the
    hypotheses whose look goes on the site (:func:`.site_reconstructions.check`): those, and only those, have
    ``look: true``. ``words(entry, volume)``: what a unit is called, ``{"name", "family"}`` (:func:`short_name` of
    each; written only when there is one). ``parts``: the pieces of a unit, the nodes of proxies.glb (:func:`prepare`)."""
    import json

    from ..archaeo.proxies import PROXY_COLOURS, VIRTUAL_COLOUR, VIRTUAL_OPACITY, is_approximate, is_virtual, \
        named_with_area, proxy_name
    from .site import DECIMALS, TITLES

    if not prepared:
        return None
    every = chunk.meta.get("proxies") or []
    kept, keys, lo, hi = prepared["kept"], prepared["keys"], prepared["lo"], prepared["hi"]
    volumes = []
    for n, ((e, _mesh), key) in enumerate(zip(kept, keys)):
        index = next((i for i, x in enumerate(every) if x is e), n)
        tipo = str(e.get("tipo") or "US")
        us = e.get("us")
        label = f"{tipo} {us}" if us not in (None, "") else tipo
        if named_with_area(re.sub(r"-\d+$", "", str(e.get("name") or "")), proxy_name(tipo, us), e.get("area")):
            # a unit of another area has the number too: called with its area
            label = f"{str(e['area']).strip()}.{label}"
        v = {"key": key, "label": scrub(label),
             "us": None if us in (None, "") else scrub(str(us)),
             "area": None if e.get("area") in (None, "") else scrub(str(e["area"])), "tipo": scrub(tipo),
             "volume_m3": _number(e.get("volume_m3"), 4), "area_m2": _number(e.get("area_m2"), 3),
             "z_top": [_height(z, shift.dz) for z in list(e.get("z_top") or [None, None])[:2]],
             "z_bottom": [_height(z, shift.dz) for z in list(e.get("z_bottom") or [None, None])[:2]],
             "colour": PROXY_COLOURS[index % len(PROXY_COLOURS)], "group": None}
        if record_of is not None:
            record = record_of(e)
            if record:
                v["record"] = record
        for field, value in (words(e, v) if words is not None else {}).items():
            value = short_name(value)
            if value:
                v[field] = value
        if prepared.get("parts") and prepared["parts"][n]:
            v["parts"] = prepared["parts"][n]
        volumes.append(v)
    legend = apply_groups(volumes, groups)
    for (e, _mesh), v in zip(kept, volumes):
        if is_virtual(e):
            v.update(virtual=True, colour=VIRTUAL_COLOUR, opacity=VIRTUAL_OPACITY)
        if is_approximate(e):
            v["approximate"] = True
        if looks and id(e) in looks:
            v["look"] = True
    (data / "proxies.glb").write_bytes(prepared["blob"])
    (data / "proxies.json").write_text(json.dumps({"title": TITLES["volumes"], "volumes": volumes,
                                                   "groups": legend},
                                                  ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    box_lo, box_hi = lo - np.array([shift.dx, shift.dy, shift.dz]), hi - np.array([shift.dx, shift.dy, shift.dz])
    layer = {"id": "volumes", "type": "volumes", "url": f"{rel}/proxies.glb", "data": f"{rel}/proxies.json",
             "title": TITLES["volumes"], "visible": True, "count": len(volumes),
             "box": [round(float(x), DECIMALS) for x in (*box_lo, *box_hi)],
             "bytes": (data / "proxies.glb").stat().st_size + (data / "proxies.json").stat().st_size}
    if legend:
        layer["groups"] = legend
    if prepared["origin"] is not None:
        layer["origin"] = prepared["origin"]
    return layer


NO_GROUP = {"it": "Senza gruppo", "en": "No group"}


def apply_groups(volumes: list[dict], groups: dict | None) -> list[dict]:
    """Set ``group`` and ``colour`` of each of ``volumes`` (as :func:`write` makes them) by the unit groups of a
    plugin (``{"plugin", "id", "title", "groups": [{"name", "title", "colour", "units": [{"tipo", "us",
    "area"}]}]}``, :func:`.site_plugins.write`): a volume goes to the first group naming its type and number, and
    its area when both have one (trimmed text, the type in capitals). Returns the legend ``[{"name", "title",
    "colour", "count"}]``, one row a group, and last ``{"name": "", "title": Senza gruppo / No group, "colour":
    None}`` for the volumes in no group, which keep the colours of the program; ``[]`` without groups."""
    if not groups or not groups.get("groups"):
        return []
    legend = [{"name": g["name"], "title": g["title"], "colour": g["colour"], "count": 0} for g in groups["groups"]]
    rest = 0
    for v in volumes:
        found = next((n for n, g in enumerate(groups["groups"]) if named(g.get("units"), v)), None)
        if found is None:
            rest += 1
            continue
        v["group"], v["colour"] = legend[found]["name"], legend[found]["colour"]
        legend[found]["count"] += 1
    if rest:
        legend.append({"name": "", "title": dict(NO_GROUP), "colour": None, "count": rest})
    return legend
