"""Other rasters of a chunk on the web site of a survey (:mod:`.site`, since 2.2.0): the relief products (slope,
sky-view factor, openness...), the kept versions of the DEM and of the orthophoto, the multispectral indices, the
thermal orthophoto, the results of the raster calculator and the rasters of the plugins (terrain analyses,
Sentinel-2 maps, geophysical grids, landscape simulations...).

Which rasters a chunk has is the register of its layers (:mod:`..core.layers`): the records plugins publish and
the virtual ones of the program's own rasters. :func:`available` gives those a site can show - in the reference
system of the chunk (or with none), north up, not the DEM and the orthophoto of the chunk, which the site publishes
as its own layers, not those whose ``site`` block says ``publish: False``. ``export_site(..., rasters=[names])``
publishes them, none by default; a name is :func:`site_name` of the record (``terrain:twi`` -> ``terrain_twi``,
``program:slope`` -> ``slope``) or its id.

What the site reads of a record: ``kind`` (``continuous``: a ramp over one band; ``categorical``: a colour per
class; ``rgb``: three bands), ``band`` (or ``bands`` for rgb), ``legend`` (continuous: ``ramp`` - a name of
:data:`..core.layers.RAMPS` or a list of ``#rrggbb`` from the low end up -, ``min``, ``max``, ``symmetric``; the
ends default to the 2nd and 98th percentiles; categorical: the list of ``{"value", "title", "colour"}``, default a
colour per value found), ``units``, ``heights`` (the values are heights of the chunk: the ends in the legend in the
heights of the site, never the true ones in the local frame), ``name``, and its ``site`` block: ``publish``
(False: never offered; True: ticked by default in the pane) and ``title`` (another name on the page).

At the build every raster is turned into colours and written as an image (``data/rasters/<name>.tif``, a WebP COG
with transparency where the raster has no data) on its own grid moved into the frame of the site as the orthophoto
is (:func:`.site._vrt`): nothing of the source file goes out but the colours. The page shows it as a layer of the
plan, off at first, with a switch and its legend: the ramp with its ends and unit, or the classes. Titles of the
classes and of the layer go through the cleaning of every text of the site.
"""
from __future__ import annotations

import json
import logging
import math
import re
import warnings
from pathlib import Path

import numpy as np

from ..core import layers
from ..core.layers import RAMPS

log = logging.getLogger(__name__)

FOLDER = "rasters"  # data/rasters/<name>.tif
KINDS = ("continuous", "categorical", "rgb")
MAX_CLASSES = 32  # an integer raster with more values is a ramp
SAMPLE = 2048  # side of the reading the ends of a ramp are taken from
BLOCK = 512  # rows rendered at a time
MARGIN = 64 * 1024 * 1024  # free disk asked beyond the colours of a raster: its COG, compressed, and the rest
CLASS_COLOURS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22",
                 "#17becf", "#aec7e8", "#ffbb78", "#98df8a", "#ff9896", "#c5b0d5", "#c49c94", "#f7b6d2", "#c7c7c7",
                 "#dbdb8d", "#9edae5"]
OWN = ("program:dem", "program:orthomosaic")  # the site's own layers
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


# ------------------------------------------------------------------------------------------------ colours
def _rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def ramp_colours(ramp) -> list[str]:
    """The colours of ``ramp`` (a name of :data:`RAMPS`, or a list of ``#rrggbb``), from the low end up; greys for
    anything else."""
    if isinstance(ramp, str):
        return list(RAMPS.get(ramp, RAMPS["greys"]))
    if isinstance(ramp, (list, tuple)):
        colours = [str(c).lower() for c in ramp if isinstance(c, str) and _HEX.match(c)]
        if len(colours) >= 2:
            return colours
    return list(RAMPS["greys"])


def render(values: np.ndarray, legend: dict) -> np.ndarray:
    """RGBA (h, w, 4) bytes of ``values`` (one band, NaN where nothing) by ``legend``: ``continuous`` - its
    ``colours`` spaced evenly from ``min`` to ``max``, clipped at the ends; ``categorical`` - the colour of each of
    its ``items`` (``value``, ``colour``), transparent for a value of none. Transparent where NaN."""
    values = np.asarray(values, dtype=np.float64)
    ok = np.isfinite(values)
    rgba = np.zeros(values.shape + (4,), np.uint8)
    if legend.get("kind") == "categorical":
        seen = np.zeros(values.shape, bool)
        for item in legend.get("items", []):
            hit = ok & (values == float(item["value"]))
            rgba[hit, :3] = _rgb(item["colour"])
            seen |= hit
        rgba[..., 3] = np.where(seen, 255, 0)
        return rgba
    colours = np.array([_rgb(c) for c in ramp_colours(legend.get("colours"))], float)
    lo, hi = float(legend.get("min", 0.0)), float(legend.get("max", 1.0))
    t = np.clip((np.where(ok, values, lo) - lo) / (hi - lo if hi != lo else 1.0), 0.0, 1.0)
    pos = np.linspace(0.0, 1.0, len(colours))
    for k in range(3):
        rgba[..., k] = np.rint(np.interp(t, pos, colours[:, k])).astype(np.uint8)
    rgba[..., 3] = np.where(ok, 255, 0)
    return rgba


# ------------------------------------------------------------------------------------------------ what a chunk has
def _words(value, fallback: str) -> dict:
    if isinstance(value, dict):
        it, en = value.get("it"), value.get("en")
        if it or en:
            return {"it": str(it or en), "en": str(en or it)}
    if isinstance(value, str) and value.strip():
        return {"it": value.strip(), "en": value.strip()}
    return {"it": fallback, "en": fallback}


def _same_system(chunk_crs, src_crs) -> bool:
    """A raster in the frame of the chunk: a local chunk takes only rasters with no system (one in a system is
    elsewhere: a UTM raster would land kilometres away from the local frame); a chunk in a system takes a raster
    with none (written in the frame of the chunk) or one in the same system."""
    from ..core import crs as crs_mod

    if crs_mod.is_local(chunk_crs):
        return src_crs is None
    if src_crs is None:
        return True
    try:
        from pyproj import CRS

        mine = CRS.from_user_input(crs_mod.horizontal(chunk_crs) or chunk_crs)
        return mine.equals(CRS.from_wkt(src_crs.to_wkt()), ignore_axis_order=True)
    except Exception:  # noqa: BLE001 - a system pyproj does not read is not the chunk's
        return False


def _probe(path: Path) -> dict | None:
    """The bands, the system and whether a raster is north up; None when it cannot be read."""
    import rasterio
    from rasterio.errors import NotGeoreferencedWarning

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", NotGeoreferencedWarning)
            with rasterio.open(path) as src:
                t = src.transform
                return {"count": src.count, "crs": src.crs,
                        "upright": abs(t.b) < 1e-12 and abs(t.d) < 1e-12 and t.e < 0 < t.a}
    except Exception:  # noqa: BLE001
        return None


def site_name(record: dict) -> str:
    """The name of a layer on the site and of its file: the id of a program's raster without ``program:``, the id
    of a plugin's as the raster calculator names it (``terrain:twi`` -> ``terrain_twi``)."""
    from ..engine.rastercalc import slug

    owner, _, local = str(record["id"]).partition(":")
    return slug(local if owner == layers.PROGRAM else record["id"])


def _style(record: dict) -> dict:
    """What the build reads of a record: kind, band(s), ramp or classes, ends, unit, heights."""
    legend = record.get("legend")
    heights = record.get("heights")  # True: heights; False: said by its owner not to be; None: not known
    style = {"kind": record.get("kind"), "unit": record.get("units") or "",
             "heights": heights if isinstance(heights, bool) else None}
    if record.get("band") is not None:
        style["band"] = record["band"]
    if record.get("bands"):
        style["bands"] = record["bands"]
    if isinstance(legend, dict):
        style.update({k: legend[k] for k in ("ramp", "min", "max", "symmetric") if k in legend})
    elif isinstance(legend, (list, tuple)):
        style["classes"] = list(legend)
    return style


def candidates(chunk) -> list[dict]:
    """Every raster of the register of ``chunk`` (:func:`..core.layers.list_layers`, published and virtual) the site
    could show - not the DEM and the orthophoto of the chunk, nor those whose ``site`` says ``publish: False`` -
    each ``{"record", "id", "name", "title", "style", "ticked", "problem"}``: ``problem`` says why it cannot go
    (another reference system, not north up, unreadable), None when it can; ``ticked``: ``site.publish`` is True."""
    return [dict(c) for c in layers.cached(chunk, "site", lambda: _candidates(chunk))]


def _candidates(chunk) -> list[dict]:
    out, names = [], set()
    for rec in layers.list_layers(chunk):
        if rec.get("kind") not in KINDS or rec["id"] in OWN:
            continue
        site = rec.get("site") if isinstance(rec.get("site"), dict) else {}
        if site.get("publish") is False:
            continue
        name = site_name(rec)
        if name in names:
            continue
        names.add(name)
        probe = _probe(layers.file_of(chunk, rec))
        problem = None
        if probe is None:
            problem = "unreadable"
        elif not probe["upright"]:
            problem = "rotated"
        elif not _same_system(chunk.crs, probe["crs"]):
            problem = "reference system"
        title = _words(site.get("title") or rec.get("name"), rec["id"])
        out.append({"record": rec, "id": rec["id"], "name": name, "title": title, "style": _style(rec),
                    "ticked": site.get("publish") is True, "problem": problem})
    return out


def available(chunk) -> list[dict]:
    """The rasters of ``chunk`` a site can show, as the pane and ``ppg web rasters`` list them: ``name`` (what
    ``export_site(rasters=...)`` takes; the ``id`` of the record is taken too), ``id``, ``title``
    (``{"it", "en"}``), ``owner``, ``kind`` and ``ticked`` (the record asks to be published). No path."""
    return [{"name": c["name"], "id": c["id"], "title": c["title"], "owner": c["record"].get("owner"),
             "kind": c["style"].get("kind"), "ticked": c["ticked"]}
            for c in candidates(chunk) if c["problem"] is None]


def source_state(chunk, name: str):
    """What tells the raster ``name`` (or id) of ``chunk`` built again or changed - its file and time of change -
    for :func:`.site.product_state`; None when the chunk has no such raster."""
    from .site import _file_state

    import hashlib
    import json

    for c in candidates(chunk):
        if name in (c["name"], c["id"]):
            rec = c["record"]
            shown = {k: rec.get(k) for k in ("name", "kind", "band", "bands", "legend", "units", "heights", "site")}
            digest = hashlib.sha1(json.dumps(shown, sort_keys=True, default=str).encode("utf-8")).hexdigest()
            return [_file_state(layers.file_of(chunk, rec)), digest]
    return None


# ------------------------------------------------------------------------------------------------ the build
def _band(style: dict, count: int) -> int:
    try:
        band = int(style.get("band", 1))
    except (TypeError, ValueError):
        band = 1
    return band if 1 <= band <= count else 1


def _read(src, band: int, window=None, out_shape=None) -> np.ndarray:
    """A band as float64, NaN where it has no data."""
    a = src.read(band, window=window, out_shape=out_shape, masked=True)
    return np.ma.filled(a.astype(np.float64), np.nan)


def _number(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _ends(v: np.ndarray) -> tuple[float, float]:
    v = v[np.isfinite(v)]
    return (float(np.percentile(v, 2)), float(np.percentile(v, 98))) if v.size else (0.0, 1.0)


def _legend(src, style: dict, scrub) -> dict:
    """The legend of a raster from its style and its values: ``continuous`` with its colours and ends (in the
    values of the raster), ``categorical`` with its items, ``rgb`` with the bands and their ends."""
    kind = style.get("kind") or "continuous"
    sample = (min(src.height, SAMPLE), min(src.width, SAMPLE))
    if kind == "rgb":
        bands = list(style.get("bands") or [1, 2, 3])[:3]
        bands = [b if isinstance(b, int) and 1 <= b <= src.count else min(i + 1, src.count)
                 for i, b in enumerate(bands)]
        bands = (bands + bands[-1:] * 3)[:3]
        lo, hi = _number(style.get("min")), _number(style.get("max"))
        if lo is None or hi is None:
            if src.dtypes[0] == "uint8":
                ends = (0.0, 255.0)
            else:
                ends = _ends(np.concatenate([_read(src, b, out_shape=sample).ravel() for b in bands]))
            lo = ends[0] if lo is None else lo
            hi = ends[1] if hi is None else hi
        return {"kind": "rgb", "bands": bands, "min": lo, "max": hi if hi > lo else lo + 1e-6}
    band = _band(style, src.count)
    if kind == "categorical":
        declared = style.get("classes")
        items = []
        if isinstance(declared, (list, tuple)) and declared:
            for i, item in enumerate(declared):
                if not isinstance(item, dict) or _number(item.get("value")) is None:
                    continue
                value = _number(item["value"])
                value = int(value) if value.is_integer() else value
                colour = str(item.get("colour") or "")
                text = item.get("title")
                items.append({"value": value,
                              "title": _words(scrub(text) if text else None, str(value)),
                              "colour": colour.lower() if _HEX.match(colour) else
                              CLASS_COLOURS[i % len(CLASS_COLOURS)]})
        else:
            found: set = set()
            for _, window in src.block_windows(band):
                v = _read(src, band, window=window)
                found.update(np.unique(v[np.isfinite(v)]).tolist())
                if len(found) > MAX_CLASSES:
                    break
            if len(found) <= MAX_CLASSES:
                for i, value in enumerate(sorted(found)):
                    value = int(value) if float(value).is_integer() else value
                    items.append({"value": value, "title": {"it": str(value), "en": str(value)},
                                  "colour": CLASS_COLOURS[i % len(CLASS_COLOURS)]})
            else:
                kind = "continuous"
        if kind == "categorical":  # "found": the classes are the values of the raster, nobody named them
            return {"kind": "categorical", "band": band, "items": items,
                    "found": not (isinstance(declared, (list, tuple)) and declared)}
    lo, hi = _number(style.get("min")), _number(style.get("max"))
    if lo is None or hi is None:
        p2, p98 = _ends(_read(src, band, out_shape=sample))
        if style.get("symmetric"):
            m = max(abs(p2), abs(p98)) or 1.0
            p2, p98 = -m, m
        lo = p2 if lo is None else lo
        hi = p98 if hi is None else hi
    if hi <= lo:
        hi = lo + 1e-6
    out = {"kind": "continuous", "band": band, "colours": ramp_colours(style.get("ramp", "viridis")),
           "min": lo, "max": hi}
    if style.get("unit"):
        out["unit"] = str(style["unit"])
    return out


def _render_rgb(src, legend: dict, window) -> np.ndarray:
    bands = [_read(src, b, window=window) for b in legend["bands"]]
    ok = np.logical_and.reduce([np.isfinite(b) for b in bands])
    lo, hi = legend["min"], legend["max"]
    rgba = np.zeros(bands[0].shape + (4,), np.uint8)
    for k, b in enumerate(bands):
        t = np.clip((np.where(ok, b, lo) - lo) / (hi - lo), 0, 1)
        rgba[..., k] = np.rint(t * 255).astype(np.uint8)
    rgba[..., 3] = np.where(ok, 255, 0)
    return rgba


def _paint(path: Path, dst: Path, legend: dict) -> Path:
    """The colours of the raster ``path`` written to ``dst`` (4 bands of bytes, no place), a strip at a time."""
    import rasterio
    from rasterio.errors import NotGeoreferencedWarning
    from rasterio.windows import Window

    with rasterio.open(path) as src, warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        profile = {"driver": "GTiff", "width": src.width, "height": src.height, "count": 4, "dtype": "uint8",
                   "tiled": True, "blockxsize": 256, "blockysize": 256, "compress": "deflate", "zlevel": 1,
                   "BIGTIFF": "IF_SAFER"}
        with rasterio.open(dst, "w", **profile) as out:
            for row in range(0, src.height, BLOCK):
                window = Window(0, row, src.width, min(BLOCK, src.height - row))
                if legend["kind"] == "rgb":
                    rgba = _render_rgb(src, legend, window)
                else:
                    rgba = render(_read(src, legend["band"], window=window), legend)
                out.write(np.moveaxis(rgba, -1, 0), window=window)
    return dst


def _published_legend(legend: dict, style: dict, dz: float, local: bool = False, fixed: bool = True) -> dict:
    """The legend as the page shows it. In the ``crs`` frame the ends as they are. In the local frame the ends of a
    raster of heights are in the heights of the site (lowered by ``dz``) when the site has a base for its heights
    (``fixed``), else left out; the ends of any other raster only when its owner said its values are not heights
    (``heights: False``): a raster nobody describes may hold true heights (a DEM in a folder, a formula on the DEM),
    so its ramp goes without numbers."""
    if legend["kind"] == "rgb":
        return {"kind": "rgb"}
    out = {k: v for k, v in legend.items() if k not in ("band", "found")}
    heights = style.get("heights")
    if legend["kind"] == "categorical":
        # classes found in the values of a raster nobody described may be true heights (an integer DEM): in the
        # local frame their colours alone, no value and no title
        if local and legend.get("found") and heights is not False:
            out["items"] = [{"colour": item["colour"]} for item in legend["items"]]
        # classes with the same title and colour (one per object of a run) are one row; the colours of the image
        # were painted class by class already
        rows, seen = [], set()
        for item in out["items"]:
            key = (json.dumps(item.get("title"), sort_keys=True), item["colour"])
            if key not in seen:
                seen.add(key)
                rows.append(item)
        out["items"] = rows
        return out
    if legend["kind"] != "continuous":
        return out
    if local and (heights is None or (heights is True and not fixed)):
        return {"kind": "continuous", "colours": out["colours"]}
    lift = dz if heights is True else 0.0
    out["min"] = round(float(legend["min"]) - lift, 4)
    out["max"] = round(float(legend["max"]) - lift, 4)
    return out


def heights_low(chunk, names) -> float | None:
    """The lowest cell of the rasters of heights among ``names`` of ``chunk`` (read whole), None without one: a base
    of the heights of a local site when it has nothing else of heights."""
    from .site import _dem_heights

    found = {}
    for c in candidates(chunk):
        found.setdefault(c["name"], c)
        found.setdefault(c["id"], c)
    lows = []
    for n in names:
        c = found.get(n)
        if c is None or c["problem"] is not None or c["style"].get("heights") is not True \
                or c["style"].get("kind") != "continuous":
            continue
        try:
            got = _dem_heights(layers.file_of(chunk, c["record"]))
        except Exception:  # noqa: BLE001 - a raster not read gives no base
            got = None
        if got:
            lows.append(got[0])
    return min(lows) if lows else None


def _free_bytes(path: Path) -> int:
    import shutil

    return shutil.disk_usage(path).free


class _NoRoom(OSError):
    """Not enough free disk for the colours of a raster."""


def resolve(chunks, names) -> dict:
    """``{id(chunk): [names]}``: the rasters ``names`` (names or ids) each of ``chunks`` has, the order kept.
    Raises ValueError for a name none of them has."""
    names = [names] if isinstance(names, str) else list(names or [])
    out, seen = {}, set()
    for ch in chunks:
        known = {}
        for c in candidates(ch):
            known.setdefault(c["name"], c["name"])
            known.setdefault(c["id"], c["name"])
        mine = []
        for n in names:
            if n in known:
                seen.add(n)
                if known[n] not in mine:
                    mine.append(known[n])
        out[id(ch)] = mine
    missing = [n for n in names if n not in seen]
    if missing:
        raise ValueError(f"no raster {', '.join(missing)} in the chunks of the site (ppg web rasters lists them)")
    return out


def write(chunk, names, data: Path, rel: str, tmp: Path, shift, keep_crs: bool, scrub, notes: list[str],
          quality: int = 90, fixed: bool = True) -> list[dict]:
    """The rasters ``names`` (names or ids) of ``chunk`` among :func:`candidates` written as
    ``data/rasters/<name>.tif`` (see the module docstring); the layers of the manifest, in the order of ``names``.
    A raster that cannot go (another reference system, rotated, unreadable, no room on the disk, an error) is left
    out and said in ``notes``. ``keep_crs``: the ``crs`` frame; ``fixed``: the local site has a base for its heights
    (:func:`_published_legend`). Each layer has a ``"_box"`` (its bounds in the frame of the site), for the extent,
    which the caller takes out."""
    import rasterio

    from .site import _raster_info, _vrt
    from .web import export_cog

    found: dict = {}
    for c in candidates(chunk):
        found.setdefault(c["name"], c)
        found.setdefault(c["id"], c)
    out_layers, done = [], set()
    for wanted in names:
        c = found.get(wanted)
        if c is None or c["name"] in done:
            continue
        name = c["name"]
        done.add(name)
        if c["problem"] is not None:
            reason = {"reference system": "in another reference system than the chunk",
                      "rotated": "not north up", "unreadable": "not readable"}[c["problem"]]
            notes.append(f"{scrub(chunk.label)}: raster {name} left out, {reason}")
            continue
        path = layers.file_of(chunk, c["record"])
        painted = tmp / f"{name}.rgba.tif"
        try:
            info = _raster_info(path)
            # the colours are written once before the COG: 4 bytes a cell at most (deflated, usually far less);
            # the COG beside them is WebP, a fraction of it: the margin
            need = info["width"] * info["height"] * 4 + MARGIN
            free = _free_bytes(tmp)
            if free < need:
                raise _NoRoom(f"{need / 1e6:.0f} MB of free disk needed, {free / 1e6:.0f} MB free")
            with rasterio.open(path) as src:
                legend = _legend(src, c["style"], scrub)
            _paint(path, painted, legend)
            bands = [(painted, 1, "Red"), (painted, 2, "Green"), (painted, 3, "Blue"), (painted, 4, "Alpha")]
            vrt = _vrt(tmp / f"{name}.vrt", info, bands, "Byte", shift, keep_crs)
            classes = legend["kind"] == "categorical"  # lossless and never blended: the colours of the legend
            out = export_cog(vrt, data / FOLDER / f"{name}.tif", "webp", 100 if classes else quality,
                             resampling="NEAREST" if classes else None)
        except _NoRoom as exc:  # the figures of this computer's disk go to the log, not to the published notes
            log.warning("raster %s of %s not published, not enough free disk: %s", name, chunk.label, exc)
            notes.append(f"{scrub(chunk.label)}: raster {name} left out")
            continue
        except Exception as exc:  # noqa: BLE001 - one raster never takes the site down
            log.warning("raster %s of %s not published: %s", name, chunk.label, exc)
            notes.append(f"{scrub(chunk.label)}: raster {name} left out ({type(exc).__name__})")
            continue
        finally:
            for f in (painted, tmp / f"{name}.vrt"):  # the colours are in the COG now: their room back at once
                f.unlink(missing_ok=True)
        with rasterio.open(out) as done_file:
            size, res = [done_file.width, done_file.height], round(float(done_file.transform.a), 6)
            box = tuple(done_file.bounds)
        out_layers.append({"id": f"raster-{name}", "type": "image", "url": f"{rel}/{FOLDER}/{name}.tif",
                           "title": {k: scrub(v) for k, v in c["title"].items()}, "visible": False, "size": size,
                           "resolution": res, "_box": box,
                           "legend": _published_legend(legend, c["style"], shift.dz, local=not keep_crs,
                                                       fixed=fixed)})
    return out_layers


__all__ = ["available", "candidates", "heights_low", "render", "ramp_colours", "resolve", "site_name", "source_state",
           "write", "KINDS"]
