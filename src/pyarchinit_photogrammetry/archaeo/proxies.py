"""3D proxies of stratigraphic units.

A proxy is a closed solid standing for one unit (the "proxy" of the Extended Matrix): the
plan of the unit (its polygon) between a top and a bottom surface. The top is a DEM (the
surface documented when the unit was exposed); the bottom is a plane at a given
elevation, another DEM (the surface after the unit was removed), a constant thickness,
or the lowest point inside the polygon. The solid is built on the DEM grid (cells whose
centre falls inside the polygon), with shared corners, so it is watertight and its
volume equals the cut/fill volume of :func:`archaeo.terrain.volume` on the same cells.

Proxies are named like Extended Matrix nodes (``US12``, ``USM3``, ``USVs101``; the second unit of a chunk with the
same number, of another area, ``2.US12``: :func:`place_proxies`) and can be
exported as OBJ/PLY in world coordinates, published to PyArchInit as 3D media linked to
the unit, and used as solid IFC elements.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# the colours of the proxies in the program (one per unit, in turn); the published site uses the same ones
PROXY_COLOURS: tuple[str, ...] = ("#e6194b", "#3cb44b", "#ffe119", "#4363d8", "#f58231", "#911eb4",
                                  "#46f0f0", "#f032e6", "#bcf60c", "#008080", "#9a6324", "#800000")

# Virtual units: the reconstructive hypotheses of the Extended Matrix (a proxy blender-em brings back with
# ``"virtual": true``, or a unit of one of these types). They are kept apart from the measured units: out of the
# measured volumes, listed with :data:`VIRTUAL_LABEL`, drawn translucent in :data:`VIRTUAL_COLOUR` on the site and
# in the IFC.
VIRTUAL_TYPES: frozenset[str] = frozenset({"USVS", "USVN", "VSF", "SERUSVS", "SERUSVN", "SERVSF"})  # in capitals
VIRTUAL_LABEL = "ipotesi ricostruttiva"
VIRTUAL_COLOUR = "#4ea5ff"
VIRTUAL_OPACITY = 0.35
_TYPE_KEYS = ("unita_tipo", "tipo", "node_type")


def _flag(value) -> bool:
    """A mark of an entry: ``True``, ``"true"`` or ``1``."""
    return value is True or (isinstance(value, str) and value.strip().lower() in ("true", "1")) or (
        type(value) is int and value == 1)


def _approximate(unit, key: str) -> bool:
    return _flag((unit if isinstance(unit, dict) else getattr(unit, "attributes", None) or {}).get(key))


def is_approximate(unit) -> bool:
    """Whether the volume of ``unit`` (an entry of ``chunk.meta["proxies"]`` or a :class:`UnitProxy`) is an estimate:
    its ``approximate`` is true. The blender-em plugin says so of a solid modelled in Blender whose parts overlap or
    whose surface crosses itself; the proxies the program builds are exact."""
    return _approximate(unit, "approximate")


def is_unchecked(unit) -> bool:
    """Whether nobody looked if the volume of ``unit`` is exact (``unchecked``: a mesh too large)."""
    return _approximate(unit, "unchecked")


def is_virtual(unit) -> bool:
    """Whether ``unit`` (an entry of ``chunk.meta["proxies"]``, a dict of attributes, a :class:`UnitProxy` or a
    unit polygon) is a reconstructive hypothesis: its ``virtual`` is true (``True``, ``"true"``, ``1``) or its type
    (``unita_tipo``, ``tipo`` or ``node_type``) is a virtual one (:data:`VIRTUAL_TYPES`), with or without the flag."""
    if unit is None:
        return False
    if isinstance(unit, dict):
        values = unit
    else:
        values = {**(getattr(unit, "attributes", None) or {}), "tipo": getattr(unit, "tipo", None)}
    if _flag(values.get("virtual")):
        return True
    return any(str(values.get(k) or "").strip().upper() in VIRTUAL_TYPES for k in _TYPE_KEYS)


def proxy_marks(entry: dict) -> dict:
    """The ``attributes`` of the :class:`UnitProxy` of ``entry`` that the IFC reads: ``virtual``, ``approximate``."""
    return {**({"virtual": True} if is_virtual(entry) else {}),
            **({"approximate": True} if is_approximate(entry) else {})}


def split_virtual(entries) -> tuple[list, list]:
    """``(measured, virtual)``: ``entries`` (proxy entries or units) parted by :func:`is_virtual`, in their order."""
    measured, virtual = [], []
    for e in entries or ():
        (virtual if is_virtual(e) else measured).append(e)
    return measured, virtual


def volume_totals(entries) -> dict:
    """The volumes of the proxy entries ``entries`` added up apart: ``{"measured", "measured_m3", "virtual",
    "virtual_m3"}`` (counts and m³); a hypothesis never goes into the measured total. ``"measured_approximate"`` and
    ``"virtual_approximate"``: whether one of the volumes of the total is an estimate (:func:`is_approximate`)."""
    def total(items):
        s = 0.0
        for e in items:
            try:
                s += float(e.get("volume_m3") or 0.0)
            except (TypeError, ValueError):
                pass
        return s

    measured, virtual = split_virtual(entries)
    return {"measured": len(measured), "measured_m3": total(measured), "virtual": len(virtual),
            "virtual_m3": total(virtual), "measured_approximate": any(map(is_approximate, measured)),
            "virtual_approximate": any(map(is_approximate, virtual))}


def entry_site(unit_site: str | None, chosen_site: str | None, project_site: str | None) -> str:
    """The site a new proxy entry records: the site of its unit polygon, else the PyArchInit site chosen in the
    dialog, else the site of the project; ``""`` when none is known."""
    for s in (unit_site, chosen_site, project_site):
        if s:
            return str(s)
    return ""


@dataclass
class UnitProxy:
    name: str
    us: str | None
    area: str | None
    tipo: str
    mesh: object  # trimesh.Trimesh, world coordinates
    volume_m3: float
    area_m2: float
    z_top: tuple[float, float]  # min, max of the top surface
    z_bottom: tuple[float, float]
    attributes: dict = field(default_factory=dict)
    sito: str | None = None


def proxy_name(tipo: str | None, us: str | None) -> str:
    return f"{tipo or 'US'}{us}" if us else (tipo or "US")


def _word(value) -> str:
    return "" if value is None else str(value).strip()


def number_text(value) -> str | None:
    """A number of a form (an area, a unit) as text: stripped, without leading zeros ("01" is "1"); None when empty."""
    t = _word(value)
    return ((t.lstrip("0") or "0") if t.isdigit() else t) or None


def named_with_area(name, label: str, area) -> bool:
    """Whether ``name`` is ``label`` (``US1``) with ``area`` before it: ``2.US1``."""
    prefix, _, rest = str(name or "").rpartition("." + label)
    return not rest and bool(prefix) and number_text(prefix) == number_text(area)


def same_number(entry: dict, tipo, us, area=None) -> bool:
    """Whether ``entry`` (of ``chunk.meta["proxies"]``) is of a unit of this type and number, whatever its area: by
    its fields, or by its name when it has no number (``area``: the one its name may start with)."""
    if _word(entry.get("us")) and _word(us):
        return _word(entry["us"]) == _word(us) and (_word(entry.get("tipo")) or "US") == (_word(tipo) or "US")
    label = proxy_name(tipo, us)
    return entry.get("name") == label or named_with_area(entry.get("name"), label, area)


def agree(a, b) -> bool:
    """Whether two areas, or two sites, may be the same one: equal, or either not known."""
    a, b = number_text(a), number_text(b)
    return a is None or b is None or a == b


def _keeps(name, label: str, area) -> bool:
    """Whether ``name`` is one :func:`proxy_names` gives to the unit ``label`` (``US12``) of ``area``."""
    names = (str(name or ""), re.sub(r"-\d+$", "", str(name or "")))
    return any(n == label or named_with_area(n, label, area) for n in names)


def proxy_names(entries, wanted, taken=()) -> list[str]:
    """The names of the proxies ``wanted`` (``[(entry or None, tipo, us, area), ...]``) in a chunk with ``entries``:
    ``US12``; when that is the name of another proxy, ``2.US12`` with the area (the rule of the blender-em plugin);
    then ``2.US12-2``... An entry keeps its name while it is one of those of its unit. ``taken``: other names that
    cannot be given. Names differ also as file names, capitals aside (the disks of macOS and Windows)."""
    own = {id(e) for e, *_ in wanted if e is not None}
    used = set()

    def use(name):
        used.update((str(name).casefold(), proxy_file(str(name)).casefold()))

    for e in entries or ():
        if id(e) not in own:
            use(e.get("name"))
    for name in taken:
        use(name)
    out: list[str | None] = []
    for e, tipo, us, area in wanted:
        name = e.get("name") if e is not None else None
        kept = bool(name) and _keeps(name, proxy_name(tipo, us), area) and str(name).casefold() not in used
        out.append(name if kept else None)
        if kept:
            use(name)
    for i, (_e, tipo, us, area) in enumerate(wanted):
        if out[i] is not None:
            continue
        label = proxy_name(tipo, us)
        longer = f"{_word(area)}.{label}" if _word(area) else label
        name, k = label, 1
        while name.casefold() in used or proxy_file(name).casefold() in used:
            name, k = (longer if k == 1 else f"{longer}-{k}"), k + 1
        out[i] = name
        use(name)
    return out


def place_proxies(entries, units) -> list[tuple[dict | None, str]]:
    """Where the proxies built for ``units`` (``[(tipo, us, area, ppg_id or None, site), ...]``) go among the
    ``entries`` of a chunk: for each ``(the entry it replaces or None, its name)``.

    The area and the site are part of the identity of a unit: an entry is replaced by the unit of its type, number,
    area and site; by the polygon it was built on (``ppg_id``) also when that was put in another area. An area or a
    site that is not known, of the entry or of the unit, is any, if no other unit has a better claim: so blender-em
    reads them, and so the program has always read the entries of earlier versions. The polygons of one unit are one
    proxy."""
    units = [tuple(u) for u in units]
    keys = [(_word(tipo) or "US", _word(us), number_text(area), _word(site)) for tipo, us, area, _pid, site in units]
    groups: dict[tuple, list[int]] = {}
    for i, key in enumerate(keys):
        if not key[3]:  # a piece without its site is of the only site its unit has here
            sites = list(dict.fromkeys(k[3] for k in keys if k[:3] == key[:3] and k[3]))
            key = (*key[:3], sites[0]) if len(sites) == 1 else key
        groups.setdefault(key, []).append(i)
    found: dict[tuple, dict] = {}
    claimed: set[int] = set()

    def claim(match) -> None:
        for key, members in groups.items():
            if key in found:
                continue
            tipo, us, area, site = key
            free = [e for e in entries or () if id(e) not in claimed and same_number(e, tipo, us, area)
                    and match(e, area, site, {units[i][3] for i in members} - {None, ""})]
            if free:
                e = next((e for e in free if e.get("name") == proxy_name(tipo, us)), free[0])
                found[key] = e
                claimed.add(id(e))

    claim(lambda e, _area, _site, pids: e.get("ppg_id") in pids)
    claim(lambda e, area, site, _pids: number_text(e.get("area")) == area and _word(e.get("sito")) == site)
    claim(lambda e, area, site, _pids: number_text(e.get("area")) == area and agree(e.get("sito"), site))
    claim(lambda e, area, site, _pids: agree(e.get("area"), area) and agree(e.get("sito"), site))
    wanted = []
    for key, members in groups.items():
        tipo, us, area, _pid, _site = units[members[0]]
        wanted.append((found.get(key), tipo, us, area))
    names = dict(zip(groups, proxy_names(entries, wanted)))
    out: list = [None] * len(units)
    for key, members in groups.items():
        for i in members:
            out[i] = (found.get(key), names[key])
    return out


def stored_file(path, folder) -> str:
    """``path`` as the ``file`` of an entry: relative to ``folder`` (the data of the chunk), with ``/`` on every system,
    so that a project moves between them."""
    return path.relative_to(folder).as_posix()


def _slashes(file) -> str:
    """The ``file`` of an entry with ``/``: up to 2.3.5 Windows wrote it with ``\\``."""
    return str(file or "").replace("\\", "/")


def file_key(file) -> str:
    """What two ``file`` have in common when they are the same one, whatever the system that wrote them (separators,
    capitals): to compare them, never to open one."""
    return _slashes(file).casefold()


def file_path(folder: str | Path, entry: dict) -> Path:
    """The file of ``entry`` in ``folder`` (the data of the chunk)."""
    return Path(folder) / _slashes(entry.get("file"))


def file_stem(entry: dict) -> str:
    """The name of the file of ``entry``, without folder and suffix; ``""`` when it has none."""
    return Path(_slashes(entry.get("file"))).stem


# what an entry keeps of its publication in PyArchInit: the media (with its file and database) and the US form linked
PUBLISHED_FIELDS = ("id_media", "media_file", "media_db", "linked", "id_us", "link_by_hand")


def free_stem(name: str, own: str, entries, saved=frozenset()) -> str:
    """The file name for a proxy called ``name`` whose solid is, or was, in the file ``own`` (``""``: in none yet).
    ``saved``: the files of the project as it is saved, in lower case. One of those is neither moved away nor taken by
    another proxy: ``own`` stays when it is there. Else the name, or ``own`` when the name is that of a file of the
    other ``entries`` or of ``saved``, or ``US1-2``..."""
    used = {file_stem(e).casefold() for e in entries}
    if own.casefold() in saved and own.casefold() not in used:
        return own
    stem, k = proxy_file(name), 2
    for s in (stem, own):
        if s and s.casefold() not in used | set(saved):
            return s
    while f"{stem}-{k}".casefold() in used | set(saved):
        k += 1
    return f"{stem}-{k}"


def drop_files(folder: str | Path, files, entries) -> None:
    """Remove the proxy ``files`` (relative to ``folder``, the data of the chunk) that none of ``entries`` uses."""
    kept = {file_key(e.get("file")) for e in entries or ()}
    for f in files:
        if f and file_key(f) not in kept:
            try:
                file_path(folder, {"file": f}).unlink(missing_ok=True)
            except OSError:
                pass


def proxy_file(name: str) -> str:
    """``name`` as a file name: an area such as ``A/1`` is no folder."""
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def surfaces(top: np.ndarray, bottom: np.ndarray, min_thickness: float = 0.002) -> tuple[np.ndarray, np.ndarray]:
    """The upper and lower surfaces of a solid between ``top`` and ``bottom`` (in either order: a unit removed
    later lies between the two), at least ``min_thickness`` apart so a thin layer never collapses."""
    hi = np.maximum(top, bottom)
    lo = np.minimum(top, bottom)
    hi = np.where(hi - lo < min_thickness, lo + min_thickness, hi)
    return hi, lo


def prism_mesh(top: np.ndarray, bottom: np.ndarray, mask: np.ndarray, x0: float, y0: float,
               dx: float, dy: float):
    """The closed solid of the cells of ``mask`` between the grids ``top`` and ``bottom`` (``top >= bottom``,
    as :func:`surfaces` gives them). Cell ``(r, c)`` spans ``x0 + c dx .. x0 + (c+1) dx`` and
    ``y0 + r dy .. y0 + (r+1) dy``; corners are shared (each the mean of the inside cells around it), so the
    solid is watertight and its volume is the sum of the cells'. Two cells that touch only at a corner (a
    diagonal, the other two cells outside) do not share it: each keeps its own copy, at its own heights, or the
    vertical edge there would bound four walls and the solid would not be closed. The copies may lie at the
    same point, so the mesh is built without merging vertices."""
    import trimesh

    h, w = mask.shape

    # corner grid: each corner takes the mean of the inside cells around it
    def corners(vals):
        acc = np.zeros((h + 1, w + 1))
        cnt = np.zeros((h + 1, w + 1))
        v = np.where(mask, vals, 0.0)
        m = mask.astype(float)
        for dr in (0, 1):
            for dc in (0, 1):
                acc[dr:dr + h, dc:dc + w] += v
                cnt[dr:dr + h, dc:dc + w] += m
        with np.errstate(invalid="ignore"):
            return acc / np.where(cnt > 0, cnt, np.nan), cnt > 0

    ztop, used = corners(top)
    zbot, _ = corners(bottom)
    # corners where two cells meet on a diagonal only: the cell of the second one gets a copy of the corner
    pad = np.pad(mask, 1)
    nw, ne, sw, se = pad[:-1, :-1], pad[:-1, 1:], pad[1:, :-1], pad[1:, 1:]
    main = nw & se & ~ne & ~sw  # cells (i-1, j-1) and (i, j); the copy is corner a of (i, j)
    anti = ne & sw & ~nw & ~se  # cells (i-1, j) and (i, j-1); the copy is corner b of (i, j-1)
    mi, mj = np.nonzero(main)
    ai, aj = np.nonzero(anti)
    ztop[mi, mj], zbot[mi, mj] = top[mi - 1, mj - 1], bottom[mi - 1, mj - 1]
    ztop[ai, aj], zbot[ai, aj] = top[ai - 1, aj], bottom[ai - 1, aj]
    idx_t = -np.ones((h + 1, w + 1), np.int64)
    idx_t[used] = np.arange(used.sum())
    n = int(used.sum())
    idx_b = np.where(used, idx_t + n, -1)
    # per cell, its corners a, b, c, d (as in the loop below)
    cell_t = np.stack([idx_t[:-1, :-1], idx_t[:-1, 1:], idx_t[1:, 1:], idx_t[1:, :-1]], axis=-1)
    cell_b = np.stack([idx_b[:-1, :-1], idx_b[:-1, 1:], idx_b[1:, 1:], idx_b[1:, :-1]], axis=-1)
    k_main, k = len(mi), len(mi) + len(ai)
    extra = np.arange(k)
    cell_t[mi, mj, 0], cell_b[mi, mj, 0] = 2 * n + extra[:k_main], 2 * n + k + extra[:k_main]
    cell_t[ai, aj - 1, 1], cell_b[ai, aj - 1, 1] = 2 * n + extra[k_main:], 2 * n + k + extra[k_main:]
    rr, cc = np.nonzero(used)
    er, ec = np.concatenate([mi, ai]), np.concatenate([mj, aj])
    et = np.concatenate([top[mi, mj], top[ai, aj - 1]])
    eb = np.concatenate([bottom[mi, mj], bottom[ai, aj - 1]])

    def points(r, c, z):
        return np.column_stack([x0 + c * dx, y0 + r * dy, z])

    verts = np.vstack([points(rr, cc, ztop[rr, cc]), points(rr, cc, zbot[rr, cc]), points(er, ec, et),
                       points(er, ec, eb)])
    faces = []
    for r, c in zip(*np.nonzero(mask)):
        ta, tb, tc, td = cell_t[r, c]
        ba, bb, bc, bd = cell_b[r, c]
        faces += [(ta, td, tc), (ta, tc, tb), (ba, bb, bc), (ba, bc, bd)]
        for (nr, nc), (tp, tq, bp, bq) in (((r - 1, c), (ta, tb, ba, bb)), ((r, c + 1), (tb, tc, bb, bc)),
                                           ((r + 1, c), (tc, td, bc, bd)), ((r, c - 1), (td, ta, bd, ba))):
            if not (0 <= nr < h and 0 <= nc < w and mask[nr, nc]):
                faces += [(tp, bq, bp), (tp, tq, bq)]
    # top faces are counter-clockwise seen from above for a north-up grid (dy < 0), bottom
    # and wall faces follow, so the winding is consistent by construction; a south-up grid
    # turns everything inside out, which the volume sign reveals. Every vertex is used and finite, and merging
    # would join the copies of a diagonal corner again
    mesh = trimesh.Trimesh(verts, np.asarray(faces, np.int64), process=False)
    if mesh.volume < 0:
        mesh.invert()
    return mesh


def unit_proxy(dem_path: str | Path, polygon, base=None, thickness: float | None = None,
               top_dem: str | Path | None = None, us: str | None = None, area: str | None = None,
               tipo: str = "US", min_thickness: float = 0.002) -> UnitProxy:
    """Solid proxy of one unit. ``dem_path`` is the top surface (or ``top_dem`` when given);
    ``base``: None (lowest point), a float (plane elevation) or a DEM path (resampled);
    ``thickness`` instead of ``base``: constant depth below the top."""
    from ..engine.dem import read_dem
    from .terrain import _coverage, _resample_to

    z, tr, _, _ = read_dem(Path(top_dem or dem_path))
    inside = (_coverage(polygon, z.shape, tr) >= 0.5) & np.isfinite(z)
    if not inside.any():
        raise ValueError("the unit polygon does not overlap the DEM")
    rows, cols = np.nonzero(inside)
    r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
    top = z[r0:r1, c0:c1].astype(float)
    mask = inside[r0:r1, c0:c1]
    if thickness is not None:
        bottom = top - float(thickness)
    elif base is None:
        bottom = np.full_like(top, np.nanmin(top[mask]))
    elif isinstance(base, (int, float)):
        bottom = np.full_like(top, float(base))
    else:
        full = _resample_to(Path(base), z.shape, tr)
        bottom = full[r0:r1, c0:c1]
        mask &= np.isfinite(bottom)
    hi, lo = surfaces(top, bottom, min_thickness)
    mesh = prism_mesh(hi, lo, mask, tr.c + c0 * tr.a, tr.f + r0 * tr.e, tr.a, tr.e)
    cell = abs(tr.a * tr.e)
    return UnitProxy(proxy_name(tipo, us), us, area, tipo, mesh, float(abs(mesh.volume)), float(mask.sum() * cell),
                     (float(np.nanmin(hi[mask])), float(np.nanmax(hi[mask]))),
                     (float(np.nanmin(lo[mask])), float(np.nanmax(lo[mask]))))


def proxies_for_units(dem_path, units, base=None, thickness=None, top_dem=None, progress=None) -> list[UnitProxy]:
    """One proxy per unit polygon (``UnitPolygon`` list); units without overlap are skipped."""
    out = []
    for k, u in enumerate(units):
        if progress:
            progress(k / max(len(units), 1), f"Proxy {proxy_name(u.tipo, u.us)}")
        geoms = getattr(u.geometry, "geoms", [u.geometry])
        parts = []
        for g in geoms:
            try:
                parts.append(unit_proxy(dem_path, g, base=base, thickness=thickness, top_dem=top_dem, us=u.us,
                                        area=u.area, tipo=u.tipo or "US"))
            except ValueError:
                continue
        if not parts:
            continue
        if len(parts) > 1:
            import trimesh

            p = parts[0]
            p.mesh = trimesh.util.concatenate([q.mesh for q in parts])
            p.volume_m3 = sum(q.volume_m3 for q in parts)
            p.area_m2 = sum(q.area_m2 for q in parts)
            # each pair is (min, max) of its surface: the unit's spans every part, not the first only
            p.z_top = (min(q.z_top[0] for q in parts), max(q.z_top[1] for q in parts))
            p.z_bottom = (min(q.z_bottom[0] for q in parts), max(q.z_bottom[1] for q in parts))
        proxy = parts[0]
        proxy.attributes = {k: v for k, v in (u.attributes or {}).items() if not str(k).startswith("_")}
        proxy.sito = getattr(u, "sito", None)
        out.append(proxy)
    return out


def save_proxy(proxy: UnitProxy, folder: str | Path, fmt: str = "ply", offset=None, stem: str | None = None) -> Path:
    """Write the proxy mesh (world coordinates; ``offset`` subtracted when given) in a file called as the proxy, or
    ``stem``. A PLY keeps the
    coordinates in double precision: in single precision a UTM northing of 4 500 km keeps only half a
    metre, and the proxy would collapse onto a grid of that step."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    mesh = proxy.mesh.copy()
    if offset is not None:
        mesh.vertices = np.asarray(mesh.vertices) - np.asarray(offset, float)
    path = folder / f"{stem or proxy_file(proxy.name)}.{fmt}"
    if fmt == "obj":
        mesh.metadata["name"] = proxy.name
        text = mesh.export(file_type="obj", include_normals=False)
        path.write_text(f"o {proxy.name}\n" + text, encoding="utf-8")
    elif fmt == "ply":
        from ..io.mesh_ply import write_mesh_ply

        write_mesh_ply(path, np.asarray(mesh.vertices, float), np.asarray(mesh.faces), double=True)
    else:
        mesh.export(str(path))
    return path


def export_extended_matrix(proxies: list[UnitProxy], path: str | Path, offset=None) -> Path:
    """One OBJ with one named object per unit (``o US12``...), as Extended Matrix tools
    expect proxies; ``offset`` (e.g. the integer part of the coordinates) keeps numbers small
    and is written in a comment and in ``<path>.offset.txt``."""
    path = Path(path)
    off = np.asarray(offset if offset is not None else np.zeros(3), float)
    lines = ["# pyarchinit-photogrammetry: stratigraphic unit proxies",
             f"# offset {off[0]:.3f} {off[1]:.3f} {off[2]:.3f}"]
    base = 1
    for p in proxies:
        v = np.asarray(p.mesh.vertices) - off
        lines.append(f"o {p.name}")
        lines += [f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in v]
        lines += [f"f {a + base} {b + base} {c + base}" for a, b, c in np.asarray(p.mesh.faces)]
        base += len(v)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.with_suffix(path.suffix + ".offset.txt").write_text(f"{off[0]:.3f} {off[1]:.3f} {off[2]:.3f}\n")
    return path


__all__ = ["UnitProxy", "unit_proxy", "proxies_for_units", "proxy_name", "proxy_names", "place_proxies", "save_proxy",
           "export_extended_matrix"]
