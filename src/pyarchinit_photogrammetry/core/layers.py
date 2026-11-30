"""The register of the layers of a chunk (since 2.2.0): one record per raster (or set of points) a plugin or the
program makes, so that every part of the program - the web site (:mod:`..io.site_rasters`), the raster calculator
(:mod:`..engine.rastercalc`), the analyses that cross several of them - finds it, its kind and how to show it,
without importing whoever made it and with that plugin disabled.

The records a plugin publishes are kept in ``chunk.meta["layers"]`` (a list of dicts, saved with the project);
the files stay where the plugin wrote them, in the folder of the chunk. The program's own rasters (the relief
products, the kept versions of the DEM and of the orthophoto, the multispectral indices, the thermal orthophoto,
the results of the raster calculator, the rasters plugins name with ``add_rasters`` and the other GeoTIFFs of the
chunk folder) are *virtual* records of :func:`list_layers`: made when asked, never stored.

A record (only ``id``, ``owner``, ``name``, ``path`` and ``kind`` are needed; every other key - also one this
version does not know - is kept as it is)::

    {"id": "terrain:twi",                    # "<owner>:<local id>", unique in the chunk
     "owner": "terrain",                     # the plugin, or "program"
     "name": {"it": "Indice di umidità", "en": "Wetness index"},   # or one text
     "path": "terrain/twi.tif",              # relative to the folder of the chunk
     "band": 1,                              # 1-based; None: all the bands (rgb)
     "kind": "continuous",                   # continuous | categorical | rgb | points (a GeoJSON)
     "legend": {"ramp": "water", "min": 2.0, "max": 14.0, "symmetric": False},
               # continuous: a ramp (a name of RAMPS or a list of "#rrggbb") and its ends (default: the 2nd and
               # 98th percentiles); categorical: [{"value": 1, "title": "Picco", "colour": "#a00000"}, ...]
     "units": "",                            # said in the legends
     "heights": False,                       # the values are heights of the chunk (in the frame of the site)
     "date": "2026-05-12",                   # of the acquisition, of the survey or of the model; or a period
     "resolution": 0.05,                     # the cell in metres (read from the file when not given)
     "made": "2026-11-30T10:00:00", "stamp": [mtime_ns, size],     # set by publish()
     "site": {"publish": True, "title": ...}}   # the web site: False never offered, True ticked when building

The keys ``role``, ``evidence`` and the stale state of a record are left to a later version (an open schema).

Plugins use :meth:`..plugins.api.Context.publish_layer`, ``withdraw_layer`` and ``layers`` (``context.supports(
"layer-register")``); the functions here are the same from a script or the command line.
"""
from __future__ import annotations

import math
import os
import re
import threading
import time
import weakref
from pathlib import Path

KINDS = ("continuous", "categorical", "rgb", "points")
RASTER_KINDS = ("continuous", "categorical", "rgb")
META_KEY = "layers"
PROGRAM = "program"
RAMPS = {
    "greys": ["#000000", "#ffffff"],
    "viridis": ["#440154", "#482878", "#3e4989", "#31688e", "#26828e", "#1f9e89", "#35b779", "#6ece58", "#b5de2b",
                "#fde725"],
    "heat": ["#000004", "#3b0f70", "#8c2981", "#de4968", "#fe9f6d", "#fcfdbf"],
    "terrain": ["#00441b", "#41ab5d", "#d9f0a3", "#fee391", "#ec7014", "#8c2d04", "#ffffff"],
    "diverging": ["#2166ac", "#67a9cf", "#f7f7f7", "#ef8a62", "#b2182b"],
    "water": ["#f0f8ff", "#4682b4", "#081d58"],
    "vegetation": ["#a50026", "#f46d43", "#fee08b", "#d9ef8b", "#66bd63", "#006837"],
    "circular": ["#ff0000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#ff00ff", "#ff0000"],
}
# the program's own rasters: (name, the rest of their virtual record)
PRODUCT_RECORDS = {
    "slope": ({"it": "Pendenza", "en": "Slope"}, {"legend": {"ramp": "heat"}, "units": "°"}),
    "aspect": ({"it": "Esposizione", "en": "Aspect"},
               {"legend": {"ramp": "circular", "min": 0.0, "max": 360.0}, "units": "°"}),
    "svf": ({"it": "Sky-view factor", "en": "Sky-view factor"}, {"legend": {"ramp": "greys"}}),
    "openness_pos": ({"it": "Apertura positiva", "en": "Positive openness"},
                     {"legend": {"ramp": "greys"}, "units": "°"}),
    "openness_neg": ({"it": "Apertura negativa", "en": "Negative openness"},
                     {"legend": {"ramp": "greys"}, "units": "°"}),
    "slrm": ({"it": "Modello di rilievo locale (SLRM)", "en": "Simple local relief model"},
             {"legend": {"ramp": "diverging", "symmetric": True}, "units": "m"}),
    "msrm": ({"it": "Rilievo locale multiscala (MSRM)", "en": "Multi-scale relief model"},
             {"legend": {"ramp": "diverging", "symmetric": True}, "units": "m"}),
    "multi_hillshade": ({"it": "Ombreggiatura multidirezionale", "en": "Multidirectional hillshade"},
                        {"legend": {"ramp": "greys"}}),
    "dem_precision": ({"it": "Precisione del DEM", "en": "DEM precision"}, {"legend": {"ramp": "viridis"},
                                                                           "units": "m"}),
    "coverage": ({"it": "Copertura", "en": "Coverage"}, {"legend": {"ramp": "viridis"}}),
}
_OWNER = re.compile(r"[^a-z0-9_-]+")


def _owner(text) -> str:
    return _OWNER.sub("-", str(text or "").lower()).strip("-") or "plugin"


def title(record: dict, language: str = "it") -> str:
    """The name of ``record`` in ``language`` (the other one when only that is given)."""
    name = record.get("name")
    if isinstance(name, dict):
        other = "en" if language == "it" else "it"
        return str(name.get(language) or name.get(other) or record.get("id", ""))
    return str(name or record.get("id", ""))


def stored(chunk) -> list[dict]:
    """The records published in ``chunk`` (copies, unknown keys and all)."""
    return [dict(r) for r in (chunk.meta.get(META_KEY) or []) if isinstance(r, dict) and r.get("id")]


def _resolution(path: Path) -> float | None:
    import warnings

    import rasterio
    from rasterio.errors import NotGeoreferencedWarning

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with rasterio.open(path) as src:
            return float(math.hypot(src.transform.a, src.transform.d))


def publish(chunk, record: dict, owner: str | None = None) -> dict:
    """Add ``record`` to the register of ``chunk``, replacing the one of the same id; returned as stored. ``owner``
    (the plugin, set by the context) is put in front of an id without one. The file must lie in the folder of the
    chunk (given relative to it or absolute) and be readable; a raster gets its ``resolution`` when it has none,
    every record ``made`` and the ``stamp`` of its file. Raises ValueError for a record that cannot be kept."""
    if not isinstance(record, dict):
        raise ValueError("a layer is a dict")
    rec = dict(record)
    rid = str(rec.get("id") or "").strip()
    owner = _owner(owner or rec.get("owner") or (rid.split(":", 1)[0] if ":" in rid else PROGRAM))
    if not rid:
        raise ValueError("a layer needs an id")
    if ":" not in rid:
        rid = f"{owner}:{rid}"
    rec["id"], rec["owner"] = rid, owner
    if not rec.get("name"):
        raise ValueError(f"layer {rid}: a name is needed")
    if rec.get("kind") not in KINDS:
        raise ValueError(f"layer {rid}: kind one of {', '.join(KINDS)}")
    if not rec.get("path"):
        raise ValueError(f"layer {rid}: a path is needed")
    data = Path(chunk.data_dir)
    path = Path(str(rec["path"]))
    path = path if path.is_absolute() else data / path
    try:
        rel = Path(os.path.relpath(path.resolve(), data.resolve()))
    except ValueError:  # another drive
        rel = Path("..")
    if rel.parts and rel.parts[0] == "..":
        raise ValueError(f"layer {rid}: the file must lie in the folder of the chunk")
    if not path.is_file():
        raise ValueError(f"layer {rid}: no file {rel.as_posix()}")
    rec["path"] = rel.as_posix()
    if rec["kind"] in RASTER_KINDS and not rec.get("resolution"):
        try:
            rec["resolution"] = _resolution(path)
        except Exception as exc:  # noqa: BLE001 - not a raster rasterio reads
            raise ValueError(f"layer {rid}: not a readable raster") from exc
    st = path.stat()
    rec["made"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    rec["stamp"] = [int(st.st_mtime_ns), int(st.st_size)]
    kept = [r for r in (chunk.meta.get(META_KEY) or []) if not (isinstance(r, dict) and r.get("id") == rid)]
    kept.append(rec)
    chunk.meta[META_KEY] = kept
    return dict(rec)


def withdraw(chunk, layer_id: str) -> bool:
    """Take the record ``layer_id`` out of the register (its file stays); whether there was one."""
    before = chunk.meta.get(META_KEY) or []
    kept = [r for r in before if not (isinstance(r, dict) and r.get("id") == layer_id)]
    if len(kept) == len(before):
        return False
    chunk.meta[META_KEY] = kept
    return True


def withdraw_owner(chunk, owner: str) -> int:
    """Take out every record of ``owner``; how many."""
    before = chunk.meta.get(META_KEY) or []
    kept = [r for r in before if not (isinstance(r, dict) and r.get("owner") == _owner(owner))]
    chunk.meta[META_KEY] = kept
    return len(before) - len(kept)


def _virtual(chunk, r) -> dict:
    """The record of a raster of the raster calculator that nobody published."""
    from ..engine.rastercalc import slug

    data = Path(chunk.data_dir)
    try:
        rel = Path(r.path).resolve().relative_to(data.resolve()).as_posix()
    except ValueError:
        rel = str(r.path)
    label = r.label
    if r.source == "file" and label.lower().endswith((".tif", ".tiff")):
        label = Path(label).stem
    rec = {"id": f"{PROGRAM}:{r.name}", "owner": PROGRAM, "name": label or r.name, "path": rel, "band": 1,
           "kind": None, "source": r.source, "resolution": r.resolution or None}
    if r.source == "product" and r.name == "dem":
        rec.update(name={"it": "DEM", "en": "DEM"}, kind="continuous", legend={"ramp": "terrain"}, units="m",
                   heights=True)
    elif r.source == "product" and r.name == "orthomosaic":
        rec.update(name={"it": "Ortofoto", "en": "Orthophoto"}, kind="rgb", band=None)
    elif r.source == "product" and r.name in PRODUCT_RECORDS:
        name, rest = PRODUCT_RECORDS[r.name]
        rec.update(rest, name=dict(name), kind="continuous", heights=False)
    elif r.source == "version":
        product, _, version = r.label.partition(": ")
        if product == "dem":
            rec.update(name={"it": f"DEM (versione {version})", "en": f"DEM (version {version})"},
                       kind="continuous", legend={"ramp": "terrain"}, units="m", heights=True)
        elif product == "orthomosaic":
            rec.update(name={"it": f"Ortofoto (versione {version})", "en": f"Orthophoto (version {version})"},
                       kind="rgb", band=None)
    elif r.source == "thermal":
        if r.name == "thermal":
            rec.update(name={"it": "Termico", "en": "Thermal"}, kind="continuous", legend={"ramp": "heat"},
                       units="°C", heights=False)
        else:
            rec.update(name={"it": "Anomalie termiche", "en": "Thermal anomalies"}, kind="continuous",
                       legend={"ramp": "diverging", "symmetric": True}, units="°C", heights=False)
    elif r.source == "multispectral" and r.name != "reflectance":
        rec.update(kind="categorical") if r.name.endswith("_zone") else \
            rec.update(kind="continuous", legend={"ramp": "vegetation"}, heights=False)
    elif r.source == "calculator":
        # named by its name, never by its formula (a formula holds values: "dem > 412.5"); what a formula gives
        # is not known to be other than heights (no ``heights``: the site publishes no number of it in a local frame)
        rec.update(name=r.name, legend={"ramp": "viridis"})
    elif r.source == "plugin":
        owner = next((o for o, p in _provider_owners(chunk) if slug(p) == r.name), None)
        if owner:
            rec.update(id=f"{_owner(owner)}:{r.name}", owner=_owner(owner))
    if rec["kind"] is None:
        rec["kind"] = "categorical" if r.integer else ("rgb" if len(r.bands) >= 3 and _bytes(r.path) else
                                                       "continuous")
        if rec["kind"] == "rgb":
            rec["band"] = None
    return rec


def _bytes(path) -> bool:
    import warnings

    import rasterio

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with rasterio.open(path) as src:
                return src.dtypes[0] == "uint8"
    except Exception:  # noqa: BLE001
        return False


def _provider_owners(chunk) -> list[tuple[str, str]]:
    """``(owner, name)`` of the rasters the plugins name with ``add_rasters``."""
    from ..engine import rastercalc

    out = []
    for owner, provider in list(rastercalc._PROVIDERS):
        try:
            for it in provider(chunk) or []:
                if isinstance(it, dict) and it.get("path"):
                    out.append((owner or "plugin", str(it.get("name") or Path(it["path"]).stem)))
        except Exception:  # noqa: BLE001 - said by the raster calculator
            continue
    return out


_CACHE: dict = {}  # (id(chunk), kind) -> (signature, value, weak reference to the chunk)
_CACHE_SIZE = 32
_LOCK = threading.Lock()  # the window's thread and a worker (a site being built) read the cache together


def signature(chunk):
    """What the rasters of ``chunk`` depend on, read without opening a file: the records of the chunk that list
    rasters (products, versions, multispectral, thermal, calculator, the register), the providers of the plugins
    and the GeoTIFFs of the chunk folder with their time of change and size. The same signature: the same list."""
    import json

    from ..engine import rastercalc

    meta = chunk.meta or {}
    keys = {k: meta.get(k) for k in ("versions", "multispectral", "thermal", rastercalc.FOLDER, META_KEY)}
    files = []
    data = Path(chunk.data_dir)
    if data.is_dir():
        for root, dirs, names in os.walk(data):
            dirs[:] = sorted(d for d in dirs if d not in rastercalc.SKIP_DIRS and not d.startswith("."))
            for f in sorted(names):
                if f.lower().endswith((".tif", ".tiff")):
                    try:
                        st = (Path(root) / f).stat()
                    except OSError:
                        continue
                    files.append((os.path.join(root, f), st.st_mtime_ns, st.st_size))
    products = []
    for key, rel in sorted((chunk.products or {}).items()):
        path = data / rel
        try:
            st = path.stat()
            products.append((key, str(path), st.st_mtime_ns, st.st_size))
        except OSError:
            products.append((key, str(path)))
    return (json.dumps(keys, sort_keys=True, default=str), tuple(products), tuple(files), str(chunk.crs),
            _named(chunk))


def _named(chunk) -> tuple:
    """What the providers of the plugins (``add_rasters``) name now: their names and files - they may name another
    raster with no file changed."""
    from ..engine import rastercalc

    out = []
    for owner, provider in list(rastercalc._PROVIDERS):
        try:
            items = list(provider(chunk) or [])
        except Exception:  # noqa: BLE001 - said by the raster calculator when it lists them
            items = []
        out.append((str(owner), id(provider), tuple(
            (str(it.get("name")), str(it.get("path")), str(it.get("label"))) for it in items if isinstance(it, dict))))
    return tuple(out)


def cached(chunk, kind: str, make):
    """``make()`` kept for ``chunk`` until its :func:`signature` changes (one entry per ``kind``): the listing of the
    rasters opens every file, and the window asks for it often."""
    sig = signature(chunk)
    key = (id(chunk), kind)
    with _LOCK:
        for k in [k for k, v in _CACHE.items() if v[2]() is None]:  # chunks gone: their entries too
            del _CACHE[k]
        hit = _CACHE.get(key)
        if hit is not None and hit[0] == sig and hit[2]() is chunk:
            return hit[1]
    value = make()  # outside the lock: it reads files
    with _LOCK:
        if len(_CACHE) >= _CACHE_SIZE:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = (sig, value, weakref.ref(chunk))
    return value


def list_layers(chunk, owner: str | None = None, kind: str | None = None, virtual: bool = True) -> list[dict]:
    """The records of ``chunk``: those published, then (``virtual``) those of the program's own rasters and of the
    other rasters of the chunk folder (``owner`` ``program``, each with its ``source`` among the raster
    calculator's); filtered by ``owner`` and ``kind``. Kept until something they depend on changes
    (:func:`cached`)."""
    out = stored(chunk)
    if virtual:
        out += [dict(r) for r in cached(chunk, "virtual", lambda: _virtuals(chunk, stored(chunk)))]
    if owner is not None:
        out = [r for r in out if r.get("owner") == _owner(owner)]
    if kind is not None:
        out = [r for r in out if r.get("kind") == kind]
    return out


def _virtuals(chunk, published) -> list[dict]:
    """The virtual records: the rasters of the raster calculator whose file no record of ``published`` holds."""
    from ..engine import rastercalc

    data = Path(chunk.data_dir)
    taken = set()
    for rec in published:
        try:
            taken.add(str((data / rec["path"]).resolve()))
        except (OSError, KeyError, TypeError):
            pass
    out = []
    for r in rastercalc.rasters(chunk):
        try:
            if str(Path(r.path).resolve()) in taken:
                continue
        except OSError:
            continue
        out.append(_virtual(chunk, r))
    return out


def get(chunk, layer_id: str) -> dict | None:
    """The record ``layer_id`` (published or virtual), None without one."""
    for rec in stored(chunk):
        if rec["id"] == layer_id:
            return rec
    return next((r for r in list_layers(chunk) if r["id"] == layer_id), None)


def file_of(chunk, record: dict) -> Path:
    """The file of ``record``."""
    path = Path(str(record["path"]))
    return path if path.is_absolute() else Path(chunk.data_dir) / path


__all__ = ["publish", "withdraw", "withdraw_owner", "list_layers", "get", "stored", "title", "file_of", "KINDS",
           "RASTER_KINDS", "RAMPS", "PRODUCT_RECORDS", "META_KEY"]
