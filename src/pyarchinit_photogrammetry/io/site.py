"""A survey as a web site: one folder any static server can publish (since 1.10.0).

:func:`export_site` (``document.export_site``, ``ppg web build``) writes::

    site/
      index.html          the viewer (with a page that presents the site, :mod:`.site_page`, that page: the
                          viewer is map.html then, and en.html or it.html and page/ are there too)
      site.json           the manifest: title, languages, frame, the chunks with their extent, what
                          their orthophoto, or else the DEM, covers (``surveyed``; ``survey``
                          without the stray patches) and layers
      app/                the viewer: plain ES modules, OpenLayers, three.js, 3DTilesRendererJS; no CDN, no build
      data/               (data/1/, data/2/... with several chunks)
        ortho.tif         the orthophoto, Cloud Optimized GeoTIFF, WebP with its alpha
        dem.tif           the DEM, COG float32 (deflate): the heights read on a click
        dem_hillshade.tif the shaded relief, COG 8 bit (WebP, transparent where the DEM is empty)
        rasters/<name>.tif other rasters asked for (:mod:`.site_rasters`), in their colours: WebP COG
        units.geojson     the stratigraphic units of the plan with their attributes
        drawings.geojson  spot heights, break lines, measuring points and free drawings, each with its ``layer``
        model-<tag>/      the 3D model as 3D Tiles 1.1 (tileset.json, tiles/*.glb with their textures): the 3D view
        proxies.glb       the volumes of the units (:mod:`.site_volumes`), one named node each, thinned
        proxies.json      what the viewer shows of each volume: label, unit, volume, top and bottom, colour, record

``frame``: ``"local"`` (default) shifts every coordinate to an origin at the centre of the survey (whole metres; the
heights to the whole metre under the lowest cell of the DEMs, read whole, so that no cell is under zero; under the
lowest vertex of the models where there is no DEM, then of the clouds, then of the unit volumes, under the lowest
drawn height where there is none of them) and
writes no reference system anywhere: nothing in the folder says where the site is. The origin is not written
either. ``"crs"`` keeps the coordinates and the reference system of the chunks: an explicit choice. The model is in
the same frame: in the local one its tiles are in the metres of the plan, with no transform to the globe, so that a
point measured on the model and on the plan has the same coordinates; in the ``crs`` one its tileset is the one of
:func:`.web.export_3dtiles`, placed on the globe around the centre of the model, whose coordinates the manifest
gives (``origin`` of the layer) for the viewer. In both frames the rasters go through a description of their pixels
alone (a VRT), so no tag of the source files reaches the site, the photos and their EXIF are never copied, and every
text typed by the user - the attributes and their names, the names of chunks, layers and drawings, the title and the
description - that holds the path of a computer is cut to its last name.

The names of people are not published unless the build is asked for them (``people=True``; ``site.json`` says
which, ``people``): an attribute that holds one (``assistant.privacy.PEOPLE_FIELDS``: who drew, who recorded, who
filled in, who directed, who was in charge, the team) is left out of every feature of the site - units, spot heights,
lines, points, free drawings and the layers imported among them, the drawings of the elevations - and of what the
plugins give (:mod:`.site_plugins`), wherever the record keeps it and however its name is written (:func:`_attributes`,
the one filter of them all; how a name is recognised: ``assistant.privacy.is_people_field``). The account of whoever
wrote the record (``ACCOUNT_FIELDS``: who created it, who changed it last) never is, whatever the build. Names are
not looked for in the texts: one written elsewhere - a title, a description, a label, a note, another attribute - is
published as written.

:func:`server` (``ppg web serve``) is a static server with HTTP range requests - the viewer reads the rasters by
parts - bound to this computer alone unless another host is asked for; :class:`Preview` runs it in a thread of its
own and stops it (the window's pane *Pubblica sul web*).

The site built last from a project is kept in ``document.meta["web_site"]`` (:func:`record_site`): its folder
(relative to the project's when it lies there), the options, the time, the size and the state of the products it
holds; :func:`site_stale` says which of them were built again or changed since.

The viewer reads the three rasters with its own small reader (``app/cog.js``): the tiles of a WebP COG are WebP
images the browser decodes, those of the DEM are inflated by the browser. It reads what is written here, not any
GeoTIFF.
"""
from __future__ import annotations

import hashlib
import html
import json
import logging
import math
import os
import re
import shutil
import sys
import tempfile
import threading
from collections.abc import Mapping
from datetime import date
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote
from xml.sax.saxutils import escape

import numpy as np

from ..assistant.privacy import is_account_field, is_people_field
from ..core import crs as crs_mod
from ..core.progress import as_progress
from . import site_reconstructions, site_records, site_volumes

log = logging.getLogger(__name__)

FORMAT = "ppg-site"
FORMAT_VERSION = 1
FRAMES = ("local", "crs")
PRODUCTS = ("orthomosaic", "dem", "units", "drawings", "model", "cloud", "sections",  # the relief goes with the DEM
            "proxies", "looks")
DEFAULT_PRODUCTS = ("orthomosaic", "dem", "units", "drawings", "model", "sections",  # the cloud only when asked
                    "proxies", "looks")
MODEL_TEXTURE = 1024  # the largest side of the texture of a tile of the model: 5.6 MB on a graphics card, so that
# little of its memory goes to what is out of the view
MODEL_FACES = 150_000  # faces of a tile of the model
BUDGET_MB = 500.0  # the size of a whole site the build keeps to by thinning the model and the cloud
CLOUD_POINTS = 3_000_000  # points of a cloud at most: what a browser draws smoothly
MAX_MODEL_FACES = 4_000_000  # faces of a model at full detail a browser takes
MAX_TEXTURE = 2048  # of the texture of a tile: larger ones would fill the memory of a tablet with a few tiles
MIN_TEXTURE = 256  # a smaller one is cut in too many tiles
MAX_TILE_FACES = 500_000  # faces of one tile
MIN_MODEL_FACES = 50_000  # the fewest a model is thinned to
MIN_CLOUD_POINTS = 100_000
MODEL_FACE_BYTES = 80.0  # bytes of a face of the model on the site (leaves and coarser levels), measured
TEXTURED_FACE_BYTES = 42.0  # the same with textures: its vertices are shared and its coordinates short
TEXEL_BYTES = 0.82  # bytes of a texel on the model (the room between the charts and the coarser levels), measured
SHARPER = 1.2  # texels of the finest level for one of the project, along a side: what reading it again would lose
TEXTURE_SHARE = 0.6  # of the bytes of a model that the texture keeps when both it and the faces have to give
LANGUAGES = ("it", "en")
MANIFEST = "site.json"
REPORT = ".ppg-site-report.json"  # what the build did with the paradata and the attachments: never published
VIEWER_PAGE = "map.html"  # the viewer of a site whose index.html is the page that presents it (:mod:`.site_page`)
# what a site holds only with that page: ours or the user's by their content alone (:func:`.site_page.is_ours`)
PAGE_OWN = (VIEWER_PAGE, "it.html", "en.html", "page")
OWN = ("index.html", MANIFEST, "app", "data", REPORT)  # what a site folder holds: rewritten when built again
WORK = ".ppg-site-"  # the temporary folder of a build, inside the site folder (left behind when the build is stopped)
BUILDING = WORK + "building"  # an empty file, there from the first file of a build to its manifest
PUBLISH_STATE = ".ppg-publish.json"  # the record of the publications (:data:`.site_publish.STATE`): kept by a build
LEFTOVERS = 3  # of the files in the way of a build (:func:`build_leftovers`), how many a message names
VIEWER = Path(__file__).resolve().parents[1] / "web"  # index.html and app/, copied as they are
DECIMALS = 4  # of the coordinates of the drawings: a tenth of a millimetre

TITLES = {  # the layers of the viewer, in the languages of the page
    "ortho": {"it": "Ortofoto", "en": "Orthophoto"},
    "hillshade": {"it": "Rilievo ombreggiato", "en": "Shaded relief"},
    "dem": {"it": "Quote (DEM)", "en": "Heights (DEM)"},
    "units": {"it": "Unità stratigrafiche", "en": "Stratigraphic units"},
    "drawings": {"it": "Disegni", "en": "Drawings"},
    "model": {"it": "Modello 3D", "en": "3D model"},
    "cloud": {"it": "Nuvola di punti", "en": "Point cloud"},
    "sections": {"it": "Sezioni e prospetti", "en": "Sections and elevations"},
    "volumes": {"it": "Volumi delle US", "en": "Unit volumes"},
    "looks": {"it": "Ricostruzione", "en": "Reconstruction"},
}
GROUPS = {  # the kinds of drawings of the plan: the name of their ``layer``, its title, its colour in the program
    "quote": ("Quote", {"it": "Quote", "en": "Spot heights"}, "#f59e0b"),
    "lines": ("Linee di rottura", {"it": "Linee di rottura", "en": "Break lines"}, "#ff7f0e"),
    "points": ("Punti di misura", {"it": "Punti di misura", "en": "Measuring points"}, "#ff5d8f"),
}
UNIT_COLOUR = "#e6194b"
FIELDS = {  # the attributes the viewer names in both languages (the others keep the name of their column)
    "label": {"it": "Etichetta", "en": "Label"}, "us": {"it": "US", "en": "Unit"},
    "area": {"it": "Area", "en": "Area"}, "sito": {"it": "Sito", "en": "Site"}, "tipo": {"it": "Tipo", "en": "Type"},
    "layer": {"it": "Livello", "en": "Layer"}, "name": {"it": "Nome", "en": "Name"},
    "quota": {"it": "Quota (m)", "en": "Height (m)"}, "z": {"it": "Quota (m)", "en": "Height (m)"},
    "z_min": {"it": "Quota minima (m)", "en": "Lowest height (m)"},
    "z_max": {"it": "Quota massima (m)", "en": "Highest height (m)"},
    "area_m2": {"it": "Superficie (m²)", "en": "Surface (m²)"},
    "volume_m3": {"it": "Volume (m³)", "en": "Volume (m³)"},  # of a unit volume (proxies.json), as in the program
}
_TECHNICAL = ("ppg_id", "ppg_sig", "ppg_parte", "basis")  # identities of the program: of no use on a page
# ``record`` is the build's own key of a unit record: an attribute so named (of a drawing, an imported layer, a
# plugin's feature) is never published, so only the build sets it, after the cleaning
_RESERVED = _TECHNICAL + ("record",)


# ------------------------------------------------------------------------------------------------ what goes out
def _chunks(document, chunks) -> list:
    """The chunks asked for (objects, keys or labels); None: every chunk with something to show."""
    if chunks is None:
        return [c for c in document.chunks if _has_content(c)]
    if not isinstance(chunks, (list, tuple)):
        chunks = [chunks]
    out = []
    for c in chunks:
        ch = c if hasattr(c, "meta") else next(
            (x for x in document.chunks if x.label == c or str(x.key) == str(c)), None)
        if ch is None:
            raise ValueError(f"no chunk {c!r} in the project")
        if not _has_content(ch):
            raise ValueError(f"chunk {ch.label!r} has nothing to publish: no orthophoto, DEM, model or drawings")
        out.append(ch)
    return out


def _raster(chunk, product: str) -> Path | None:
    path = chunk.orthomosaic_path if product == "orthomosaic" else chunk.dem_path
    return Path(path) if path is not None and Path(path).exists() else None


def _model(chunk) -> Path | None:
    path = chunk.product_path("model")
    return Path(path) if path is not None and Path(path).exists() else None


def _model_extent(chunk) -> tuple[tuple[float, float, float, float], float]:
    """The plan box of the model in the coordinates of the chunk and its lowest height."""
    return _model_info(chunk, [])[:2]


def _model_info(chunk, notes: list[str]
                ) -> tuple[tuple[float, float, float, float], float, int, tuple[float, float] | None]:
    """The plan box of the model, its lowest height, its faces and, with a texture, the area of its surface and the
    size of a texel on it, on average (square metres and metres, in units of the chunk). A texture that cannot be read
    is none, said in ``notes``."""
    from PIL import Image

    from .tile_texture import native_texel, surface
    from .web import _world_mesh, unreadable_page

    world, faces, _c, uv, pages, number = _world_mesh(chunk)
    lo, hi = world.min(0), world.max(0)
    texture = None
    first = chunk.product_path("model_textured")
    if not pages and first is not None and not first.exists():
        notes.append(f"{chunk.label}: {unreadable_page(first)}")
    sizes = []
    if uv is not None:
        for p in pages:
            try:
                with Image.open(p) as im:
                    sizes.append(im.size)
            except Exception:  # noqa: BLE001 - whatever Pillow raises on a broken file
                notes.append(f"{chunk.label}: {unreadable_page(p)}")
                break
    if pages and len(sizes) == len(pages):
        texture = float(surface(world, faces).sum()), native_texel(world, faces, uv, number, sizes)
    return (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])), float(lo[2]), int(len(faces)), texture


def _cloud(chunk) -> Path | None:
    path = chunk.product_path("point_cloud")
    return Path(path) if path is not None and Path(path).exists() else None


def _has_content(chunk) -> bool:
    from . import site_sections

    d = chunk.meta.get("drawings") or {}
    return bool(_raster(chunk, "orthomosaic") or _raster(chunk, "dem") or _model(chunk)
                or any(d.get(k) for k in ("units", "quote", "lines", "points", "free"))
                or site_sections.entries(chunk) or _cloud(chunk) or site_volumes.present(chunk))


def _private_roots(document, others=()) -> list[str]:
    """Folders of this computer no text of the site may name: the home, the project's (and those of the projects of
    ``others``, chunks of other projects), the temporary one."""
    roots = {str(Path.home()), tempfile.gettempdir(), str(Path(tempfile.gettempdir()).resolve())}
    docs = [document] + [getattr(c, "document", None) for c in others]
    for doc in docs:
        if doc is not None and doc.path is not None:
            roots |= {str(Path(doc.path).parent), str(Path(doc.path).resolve().parent)}
    return sorted((r for r in roots if len(r) > 1), key=len, reverse=True)


# a text that holds the path of a computer whatever its folder: a home, a volume, a drive, a share, a file URL
_PATH = re.compile(r"""(?:^|[\s"'(\[=:;,<|«“‘])(?:~[/\\]|/(?:Users|home|Volumes|private|tmp|var|mnt|media|root|opt"""
                   r"""|Library|Applications)/|[A-Za-z]:[/\\]|\\\\[^\\\s])|file:/""")


_OF_WINDOWS = re.compile(r"[A-Za-z]:(?:[/\\]|$)|.*\\")  # a folder as Windows writes it


def _decoded(text: str) -> str:
    """``text`` with what an address writes as ``%3A`` or ``%5C`` read, twice written too."""
    for _ in range(3):
        if "%" not in text:
            break
        text, before = unquote(text), text
        if text == before:
            break
    return text


def _alike(text: str, roots: list[str]) -> list[tuple[str, str]]:
    """``(text, root)`` for each of ``roots`` the text may name, both written the same way. The paths of Windows are
    the same in any case of the letters, with ``/`` as with ``\\``, and each separator can be doubled;
    a ``+`` is the space of an address."""
    out, plain = [], None
    for r in roots:
        if not _OF_WINDOWS.match(r):
            if r in text:
                out.append((text, r))
            continue
        if plain is None:
            plain = re.sub(r"[/\\]+", "/", text).replace("+", " ").lower()
        r = re.sub(r"[/\\]+", "/", r).replace("+", " ").lower()
        if r in plain:
            out.append((plain, r))
    return out


def _whole(root: str) -> str:
    """The expression of ``root`` as a text names it. A drive alone starts a word: ``s:/`` is in ``https://``."""
    return ("(?<![a-z])" if re.fullmatch("[a-z]:/", root) else "") + re.escape(root)


def _names_root(text: str, roots: list[str]) -> bool:
    """Whether ``text`` names one of the folders ``roots``: whole, followed by a separator, by another character no
    name goes on with, or by nothing. ``/tmpl``, ``/tmp.html`` and ``/tmp-2`` do not name ``/tmp``."""
    return any(re.search(_whole(r) + ("" if r[-1] in "/\\" else r"(?![.-]*\w)"), t) for t, r in _alike(text, roots))


_WEB = re.compile(r"""(?i)\bhttps?://[^\s<>"',;|]+""")


def _names_neighbour(text: str, roots: list[str]) -> bool:
    """Whether ``text`` names a folder beside one of ``roots`` whose name goes on from it (``/srv/scavi_2025/a.tif``
    beside ``/srv/scavi``), at the start of a word and with something in it: a path of this computer too. The web
    addresses are not looked at: ``https://e.example/tmpl/a`` is none."""
    return any(re.search(r"(?<![\w/\\.~%-])" + _whole(r) + r"[^\s/\\]*[/\\]", t)
               for t, r in _alike(_WEB.sub(" ", text), roots))


def _scrub(value, roots: list[str]):
    """``value`` (JSON-like) without paths of this computer: a text that names one of ``roots``, or that holds
    a path as computers write them, keeps its last name. The keys of a dictionary are texts as well. A mapping of
    any kind is read as a dictionary, a set as a list (in the order of the texts of its items); what is none of
    these - a ``Path``, a date, an object - goes out as its text, cleaned as every other text."""
    if isinstance(value, str):
        if _names_root(value, roots) or _names_neighbour(value, roots) or _PATH.search(value):
            value = value.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        read = _decoded(value)  # an address can hold the same folder written with %5C and %3A
        return _scrub(read, roots) if read != value and _names_root(read, roots) else value
    if isinstance(value, Mapping):
        return {_scrub(str(k), roots): _scrub(v, roots) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v, roots) for v in value]
    if isinstance(value, (set, frozenset)):
        return [_scrub(v, roots) for v in sorted(value, key=str)]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _scrub(str(value), roots)


def _personal(name, people: bool = False) -> bool:
    """Whether an attribute named ``name`` is left out of the site: the account of whoever wrote the record
    (``assistant.privacy.ACCOUNT_FIELDS``) always, the name of a person (``PEOPLE_FIELDS``) unless the build is
    asked for them (``people``), however the name is written."""
    return is_account_field(name) or (not people and is_people_field(name))


def _without_people(value, people: bool = False):
    """``value`` (JSON-like) without the attributes that hold an account, nor the name of a person unless
    ``people``, at any depth."""
    if isinstance(value, Mapping):
        return {k: _without_people(v, people) for k, v in value.items() if not _personal(k, people)}
    if isinstance(value, (list, tuple)):
        return [_without_people(v, people) for v in value]
    return value


def _attributes(values: dict, roots: list[str], people: bool = False) -> dict:
    """The attributes of a feature as the page shows them: no private key, no identity, no empty value, no
    account of whoever wrote the record (``assistant.privacy.ACCOUNT_FIELDS``) and - unless ``people``, the box
    of the build - no name of a person (``PEOPLE_FIELDS``), also inside a value: the site is public and they are
    names of other people. Everything the site publishes of a record passes through here. The names of the
    attributes are judged as they are published - after the cleaning of the paths, which cuts one to its last
    name."""
    out = {}
    for k, v in (values or {}).items():
        if str(k).startswith("_") or k in _RESERVED or v is None or v == "":
            continue
        key = _scrub(str(k), roots)
        if not _personal(key, people):
            out[key] = _without_people(_scrub(v, roots), people)
    return out


class _Shift:
    """The frame of the site: what is taken off every coordinate (nothing in the ``crs`` frame)."""

    def __init__(self, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0):
        self.dx, self.dy, self.dz = float(dx), float(dy), float(dz)

    def xy(self, x, y) -> list[float]:
        return [round(float(x) - self.dx, DECIMALS), round(float(y) - self.dy, DECIMALS)]

    def z(self, z):
        return None if z is None or not math.isfinite(float(z)) else round(float(z) - self.dz, DECIMALS)

    def position(self, p) -> list[float]:
        z = self.z(p[2]) if len(p) > 2 else None
        return self.xy(p[0], p[1]) + ([z] if z is not None else [])

    def geometry(self, geom) -> dict:
        """A shapely geometry as a GeoJSON geometry in the frame."""
        from shapely.geometry import mapping

        def walk(c):
            if c and isinstance(c[0], (int, float)):
                return self.position(c)
            return [walk(x) for x in c]

        m = mapping(geom)
        return {"type": m["type"], "coordinates": walk(m["coordinates"])}


def _unit_features(chunk, shift: _Shift, roots, people: bool = False, record_of=None) -> list[dict]:
    """The unit polygons of the plan as features; ``record_of(unit)``: the key of the record of a unit
    (:class:`.site_records.ChunkRecords`), None when it has none, written as ``record``. A reconstructive hypothesis
    (:func:`..archaeo.proxies.is_virtual`) has ``virtual: true`` and a look of its own: the colour of the virtual
    units of the Extended Matrix, filled translucent (``fill_opacity``)."""
    from ..archaeo.proxies import VIRTUAL_COLOUR, VIRTUAL_OPACITY, is_virtual
    from ..archaeo.stratigraphy import UnitPolygon

    feats = []
    for d in (chunk.meta.get("drawings") or {}).get("units") or []:
        try:
            u = UnitPolygon.from_dict(d)
        except Exception:  # a broken record: left out, as the window does
            continue
        if u.geometry is None or u.geometry.is_empty:
            continue
        tipo = u.tipo or "US"
        props = {"label": f"{tipo} {u.us}" if u.us else tipo, "us": u.us, "area": u.area, "sito": u.sito,
                 "tipo": tipo, "area_m2": round(float(u.geometry.area), 3)}
        props.update(_attributes(u.attributes, roots, people))
        props = _attributes(props, roots, people)
        if is_virtual(u):
            props.update(virtual=True, colour=VIRTUAL_COLOUR, fill_opacity=VIRTUAL_OPACITY)
        key = record_of(u) if record_of is not None else None
        if key:
            props["record"] = key
        feats.append({"type": "Feature", "properties": props, "geometry": shift.geometry(u.geometry)})
    return feats


def _drawing_features(chunk, shift: _Shift, roots, people: bool = False) -> tuple[list[dict], list[dict]]:
    """The other drawings of the plan as features, each with its ``layer``, and the layers met:
    ``{name, title, colour, count}``."""
    from ..archaeo import breaklines
    from ..core import free_drawings

    d = chunk.meta.get("drawings") or {}
    feats: list[dict] = []
    groups: dict[str, dict] = {}

    def add(name: str, title: dict, colour: str, geometry: dict, props: dict) -> None:
        g = groups.setdefault(name, {"name": name, "title": title, "colour": colour, "count": 0})
        g["count"] += 1
        feats.append({"type": "Feature", "properties": {"layer": name, **_attributes(props, roots, people)},
                      "geometry": geometry})

    name, title, colour = GROUPS["quote"]
    for q in d.get("quote") or []:
        try:
            xy = shift.xy(q["x"], q["y"])
        except (KeyError, TypeError, ValueError):
            continue
        try:
            height = shift.z(q.get("quota_q"))
        except (TypeError, ValueError):
            height = None
        props = {"label": f"{height:.3f}" if height is not None else "", "quota": height,
                 **{k: v for k, v in q.items() if k not in ("x", "y", "quota_q")}}
        add(name, title, colour, {"type": "Point", "coordinates": xy}, props)

    name, title, _ = GROUPS["lines"]
    for r in breaklines.records(chunk):
        zs = [shift.z(z) for z in breaklines.heights(r)]
        coords = [shift.xy(c[0], c[1]) + ([z] if all(v is not None for v in zs) else [])
                  for c, z in zip(r["coords"], zs)]
        known = [z for z in zs if z is not None]
        props = {"label": breaklines.label(r), "kind": r["kind"], "tipo": breaklines.KIND_LABELS[r["kind"]],
                 "z_min": min(known) if known else None, "z_max": max(known) if known else None,
                 "colour": breaklines.COLOURS[r["kind"]], **(r.get("attributes") or {})}
        add(name, title, breaklines.COLOURS["breakline"], {"type": "LineString", "coordinates": coords}, props)

    name, title, colour = GROUPS["points"]
    for p in d.get("points") or []:
        try:
            xy = shift.xy(p["x"], p["y"])
            z = shift.z(p.get("z"))
        except (KeyError, TypeError, ValueError):
            continue
        props = {**{k: v for k, v in p.items() if k not in ("x", "y", "z")}, "z": z}
        add(name, title, colour, {"type": "Point", "coordinates": xy + ([z] if z is not None else [])}, props)

    colours = {x["name"]: x.get("colour") or free_drawings.DEFAULT_COLOUR for x in free_drawings.layers(chunk)}
    for rec in free_drawings.features_in_world(chunk):
        xyz = [shift.position(p) for p in rec["xyz"]]
        if rec["kind"] == "line":
            geometry = {"type": "LineString", "coordinates": xyz}
        elif rec["kind"] == "polygon":
            geometry = {"type": "Polygon", "coordinates": [xyz + [xyz[0]]]}
        else:
            geometry = {"type": "Point", "coordinates": xyz[0]}
        colour = colours.get(rec["layer"], free_drawings.DEFAULT_COLOUR)
        layer = _scrub(str(rec["layer"]), roots) or "-"  # a name typed by the user, as every other text
        props = {"label": rec.get("name") or "", "name": rec.get("name") or "", **(rec.get("attributes") or {})}
        if rec.get("colour"):
            props["colour"] = rec["colour"]
        add(layer, {"it": layer, "en": layer}, colour, geometry, props)
    return feats, list(groups.values())


def _lowest(feats: list[dict]) -> float | None:
    """The lowest height the features carry: in their vertices and in the heights of their attributes."""
    found = []

    def walk(c):
        if c and isinstance(c[0], (int, float)):
            if len(c) > 2:
                found.append(c[2])
        else:
            for x in c or []:
                walk(x)

    for f in feats:
        walk(f["geometry"]["coordinates"])
        found.extend(f["properties"].get(k) for k in ("quota", "z", "z_min"))
    found = [float(z) for z in found if isinstance(z, (int, float)) and not isinstance(z, bool) and math.isfinite(z)]
    return min(found) if found else None


def _dem_heights(path: Path) -> tuple[float, float] | None:
    """The lowest and the highest height of a DEM, read block by block: the true ones, whatever its size (a
    reduced reading would miss a narrow pit, and the frame of the site must lie under every cell)."""
    import numpy as np
    import rasterio

    lo, hi = math.inf, -math.inf
    with rasterio.open(path) as src:
        for _, window in src.block_windows(1):
            block = src.read(1, window=window, masked=True)
            cells = np.asarray(block.compressed(), dtype=float)
            cells = cells[np.isfinite(cells)]
            if cells.size:
                lo, hi = min(lo, float(cells.min())), max(hi, float(cells.max()))
    return (lo, hi) if lo <= hi else None


def _bounds(feats: list[dict]) -> tuple[float, float, float, float] | None:
    xs, ys = [], []

    def walk(c):
        if c and isinstance(c[0], (int, float)):
            xs.append(c[0])
            ys.append(c[1])
        else:
            for x in c:
                walk(x)

    for f in feats:
        walk(f["geometry"]["coordinates"])
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def _union(boxes) -> tuple[float, float, float, float] | None:
    boxes = [b for b in boxes if b is not None]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _write_geojson(path: Path, feats: list[dict], crs: str | None) -> None:
    data: dict = {"type": "FeatureCollection"}
    code = crs_mod.epsg_code(crs) if crs else None
    if code:
        data["crs"] = {"type": "name", "properties": {"name": f"urn:ogc:def:crs:EPSG::{code}"}}
    data["features"] = feats
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


# ------------------------------------------------------------------------------------------------ rasters
def _raster_info(path: Path) -> dict:
    import rasterio

    with rasterio.open(path) as src:
        t = src.transform
        if abs(t.b) > 1e-12 or abs(t.d) > 1e-12 or t.e >= 0 or t.a <= 0:
            raise ValueError(f"{path.name}: a rotated or flipped raster cannot be published")
        return {"width": src.width, "height": src.height, "count": src.count, "dtype": src.dtypes[0],
                "nodata": src.nodata, "transform": t, "bounds": tuple(src.bounds),
                "wkt": src.crs.to_wkt() if src.crs else None}


STRAY = 0.01  # of what a raster covers: its smallest patches, as long as they are less than this all together


def _bulk(mask: np.ndarray) -> tuple[int, int, int, int] | None:
    """``(first row, last row + 1, first column, last column + 1)`` of what ``mask`` covers without its empty edges and
    the stray patches; None when it is empty. Stray are the smallest ones, while all those left out are together under
    :data:`STRAY` of what is covered; patches alike (the next less than twice as large) stay together, so that of many
    small trenches none is left out."""
    from scipy import ndimage

    patches, count = ndimage.label(mask, np.ones((3, 3)))
    if not count:
        return None
    sizes = np.bincount(patches.ravel(), minlength=count + 1)[1:]
    order = np.argsort(sizes, kind="stable")
    ranked = sizes[order]
    stray = int(np.count_nonzero(np.cumsum(ranked) < STRAY * ranked.sum()))
    while stray and ranked[stray] < 2 * ranked[stray - 1]:
        stray -= 1
    boxes = ndimage.find_objects(patches)
    kept = [boxes[n] for n in order[stray:]]
    return (min(r.start for r, _c in kept), max(r.stop for r, _c in kept),
            min(c.start for _r, c in kept), max(c.stop for _r, c in kept))


def _covered(path: Path) -> tuple[tuple, tuple] | None:
    """The bounds of what the raster ``path`` shows, without its stray patches (:func:`_bulk`) and with them, from its
    mask read reduced to about 1024 cells a side; None when it is empty."""
    import rasterio

    with rasterio.open(path) as src:
        shrink = max(1.0, max(src.width, src.height) / 1024)
        mask = src.dataset_mask(out_shape=(max(1, round(src.height / shrink)), max(1, round(src.width / shrink)))) > 0
        left, bottom, right, top = src.bounds
    bulk = _bulk(mask)
    if bulk is None:
        return None
    dx, dy = (right - left) / mask.shape[1], (top - bottom) / mask.shape[0]
    rows, cols = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
    return tuple((left + c0 * dx, top - r1 * dy, left + c1 * dx, top - r0 * dy)
                 for r0, r1, c0, c1 in (bulk, (rows[0], rows[-1] + 1, cols[0], cols[-1] + 1)))


def _vrt(dst: Path, info: dict, bands: list[tuple], dtype: str, shift: _Shift, keep_crs: bool,
         nodata=None, lift: float = 0.0, step: int = 1) -> Path:
    """A GDAL virtual raster of ``bands`` (``(file, source band, colour)``) on the grid of ``info`` moved by
    ``shift``: the pixels of the sources and nothing else of them - no tag, no name of a file once it is copied.
    ``lift``: added to the values (a DEM brought to the heights of the frame), the empty cells left empty.
    ``step``: pixels of the source a pixel of the raster takes on each side (their average; whole blocks, so the
    partial block at the right and bottom edges is left out), 1: as they are."""
    t = info["transform"]
    step = max(1, min(int(step), info["width"], info["height"]))
    width, height = info["width"] // step, info["height"] // step  # whole blocks: the partial last one left out
    lines = [f'<VRTDataset rasterXSize="{width}" rasterYSize="{height}">']
    if keep_crs and info["wkt"]:
        lines.append(f"<SRS>{escape(info['wkt'])}</SRS>")
    lines.append(f"<GeoTransform>{t.c - shift.dx!r}, {t.a * step!r}, 0.0, {t.f - shift.dy!r}, 0.0, "
                 f"{t.e * step!r}</GeoTransform>")
    size = f'xOff="0" yOff="0" xSize="{width * step}" ySize="{height * step}"'
    dst_size = f'xOff="0" yOff="0" xSize="{width}" ySize="{height}"'
    resampling = "" if step == 1 else ' resampling="average"'
    for i, (source, band, colour) in enumerate(bands, 1):
        lines.append(f'<VRTRasterBand dataType="{dtype}" band="{i}">')
        if nodata is not None:
            lines.append(f"<NoDataValue>{nodata!r}</NoDataValue>")
        if colour:
            lines.append(f"<ColorInterp>{colour}</ColorInterp>")
        kind = "ComplexSource" if lift or nodata is not None else "SimpleSource"
        lines.append(f"<{kind}{resampling}><SourceFilename relativeToVRT=\"0\">{escape(str(source))}</SourceFilename>"
                     f"<SourceBand>{band}</SourceBand><SrcRect {size}/><DstRect {dst_size}/>")
        if kind == "ComplexSource":
            if nodata is not None:
                lines.append(f"<NODATA>{nodata!r}</NODATA>")
            lines.append(f"<ScaleOffset>{lift!r}</ScaleOffset><ScaleRatio>1</ScaleRatio>")
        lines.append(f"</{kind}></VRTRasterBand>")
    lines.append("</VRTDataset>")
    dst.write_text("\n".join(lines), encoding="utf-8")
    return dst


def _metres_a_unit(info: dict) -> float:
    """Metres in a unit of the grid of a raster (:func:`_raster_info`): of its reference system (a foot, a degree at
    the latitude of its centre), 1 without one (a local frame)."""
    if not info.get("wkt"):
        return 1.0
    from pyproj import CRS

    crs = CRS.from_wkt(info["wkt"])
    if crs.is_geographic:
        t = info["transform"]
        lat = t.f + t.e * info["height"] / 2
        return 111_320.0 * float(np.cos(np.radians(lat)))
    return float(crs.axis_info[0].unit_conversion_factor or 1.0)


def _image_layer(kind: str, url: str, path: Path, visible: bool) -> dict:
    info = _raster_info(path)
    return {"id": kind, "type": "heights" if kind == "dem" else "image", "url": url, "title": TITLES[kind],
            "visible": visible, "size": [info["width"], info["height"]],
            "resolution": round(float(info["transform"].a), 6)}


def _tiles_box(node: dict) -> tuple[list[float], list[float]]:
    """The box of a tile (its ``box`` bounding volume, axis aligned as :func:`.web.export_3dtiles` writes it)."""
    b = node["boundingVolume"]["box"]
    h = (abs(b[3]), abs(b[7]), abs(b[11]))
    return [b[i] - h[i] for i in range(3)], [b[i] + h[i] for i in range(3)]


def _model_faces(folder: Path, tileset: dict) -> int:
    """The faces of the model at full detail: those of the leaves."""
    import struct

    total = 0

    def walk(node):
        nonlocal total
        if node.get("children"):
            for k in node["children"]:
                walk(k)
            return
        data = (folder / node["content"]["uri"]).read_bytes()
        size = struct.unpack_from("<I", data, 12)[0]
        gltf = json.loads(data[20:20 + size])
        for mesh in gltf["meshes"]:
            for prim in mesh["primitives"]:
                total += gltf["accessors"][prim["indices"]]["count"] // 3 if "indices" in prim else \
                    gltf["accessors"][prim["attributes"]["POSITION"]]["count"] // 3

    walk(tileset["root"])
    return total


# ------------------------------------------------------------------------------------------------ the site
def _system_file(name: str) -> bool:
    """A file macOS or Windows leaves in a folder by itself (``.DS_Store``, ``._name`` on a disk that is not a Mac one,
    ``Thumbs.db``): not something of the user's."""
    return name in (".DS_Store", "Thumbs.db", "desktop.ini") or name.startswith("._")


def folder_kind(folder: str | os.PathLike) -> str:
    """What ``folder`` is for a site: ``"new"`` (not there), ``"empty"``, ``"site"`` (a site built by this program,
    which a build rewrites), ``"file"`` (not a folder) or ``"other"`` (a folder with other files: never written)."""
    folder = Path(folder)
    if not folder.exists():
        return "new"
    if not folder.is_dir():
        return "file"
    if not any(f for f in folder.iterdir() if not _system_file(f.name)):
        return "empty"
    try:
        ours = json.loads((folder / MANIFEST).read_text(encoding="utf-8")).get("format") == FORMAT
    except (OSError, ValueError, AttributeError):
        ours = False
    return "site" if ours or _stopped_build(folder) else "other"


def _stopped_build(folder: Path) -> bool:
    """``folder`` is what a build stopped before its manifest leaves: only names of a site (:data:`OWN`, and those of
    :data:`PAGE_OWN` that are ours), the temporary folder of a build and the record of the publications, with one of
    the last two to tell it from a folder of the user's that merely holds a ``data`` folder."""
    from .site_page import is_ours

    names = [f.name for f in folder.iterdir() if not _system_file(f.name)]
    marked = any(n.startswith(WORK) or n == PUBLISH_STATE for n in names)
    return marked and all(n in OWN or n.startswith(WORK) or n == PUBLISH_STATE or
                          (n in PAGE_OWN and is_ours(folder / n)) for n in names)


def build_leftovers(folder: str | os.PathLike) -> list[str]:
    """The files of the user's in a ``folder`` where a build stopped halfway (it has the temporary folder of a build or
    the record of the publications, and no ``site.json``): they keep it from being built again. Empty for any other
    folder, a site and one that never held a build among them."""
    from .site_page import is_ours

    folder = Path(folder).expanduser()
    if folder_kind(folder) != "other":
        return []
    names = [f.name for f in folder.iterdir() if not _system_file(f.name)]
    if not any(n.startswith(WORK) or n == PUBLISH_STATE for n in names):
        return []
    return sorted(n for n in names if n not in OWN and not n.startswith(WORK) and n != PUBLISH_STATE
                  and not (n in PAGE_OWN and is_ours(folder / n)))


def page_names(languages) -> list[str]:
    """The names of :data:`PAGE_OWN` a site in ``languages`` with a page that presents it writes."""
    return [n for n in PAGE_OWN if n in (VIEWER_PAGE, "page", *(f"{x}.html" for x in list(languages)[1:]))]


def page_clash(folder: str | os.PathLike, languages) -> list[str]:
    """The files of the user's in ``folder`` where a page in ``languages`` would be written: a build with it is
    refused."""
    from .site_page import is_ours

    folder = Path(folder).expanduser()
    return [n for n in page_names(languages) if os.path.lexists(folder / n) and not is_ours(folder / n)]


def _prepare(folder: Path, page_languages=None) -> None:
    """``folder`` ready for a site: new, empty, or a site built here before (its own files removed). A folder with
    anything else is never touched: :class:`FileExistsError`; nor one where the page that presents the site, in
    ``page_languages`` (None: no page), would write over a file of the user's. The files of a page are told from the
    user's by their content, whatever built the site last."""
    from . import site_page

    kind = folder_kind(folder)
    if kind == "file":
        raise FileExistsError(f"{folder} is a file: choose a folder")
    left = build_leftovers(folder) if kind == "other" else []
    if left:
        more = f" and {len(left) - LEFTOVERS} more" if len(left) > LEFTOVERS else ""
        raise FileExistsError(f"a build of the site stopped halfway in {folder}, and files not written by this program "
                              f"are in the way: {', '.join(left[:LEFTOVERS])}{more}. Nothing was touched: move them "
                              "and build the site again")
    if kind == "other":
        raise FileExistsError(f"{folder} holds other files and is not a site built by this program: "
                              "it was left as it is, choose another folder")
    if kind == "site":  # the manifest last: a removal stopped halfway leaves a folder still known as a site
        clash = page_clash(folder, page_languages) if page_languages is not None else []
        if clash:
            raise FileExistsError(f"{folder} holds {', '.join(clash)}, not written by this program, where the page of "
                                  "the site goes: it was left as it is, move them or choose another folder")
        for name in PAGE_OWN:
            site_page.remove(folder / name)
        stale = [f.name for f in folder.iterdir() if f.name.startswith(WORK)]  # of a build stopped before
        for name in stale + sorted(OWN, key=lambda n: n == MANIFEST):
            target = folder / name
            if target.is_dir():
                _remove_tree(target)
            elif target.exists():
                target.unlink(missing_ok=True)
    folder.mkdir(parents=True, exist_ok=True)


def _remove_tree(path: Path) -> None:
    """``shutil.rmtree`` where a file already gone is no error: on a disk that is not a Mac one (exFAT, FAT, a network
    share) macOS removes the ``._name`` file kept beside each file together with it, after the folder was listed."""
    def gone(_func, _path, exc):
        exc = exc[1] if isinstance(exc, tuple) else exc
        if not isinstance(exc, FileNotFoundError):
            raise exc

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=gone)
    else:
        shutil.rmtree(path, onerror=gone)


PAGE_STYLE = "page.css"  # in app/: only of the sites with a page that presents them


def _viewer_size() -> int:
    """The bytes of the viewer as :func:`_copy_viewer` copies it (``page.css`` is counted with the page)."""
    return _size(VIEWER) - _size(VIEWER / "app" / PAGE_STYLE)


def _copy_viewer(folder: Path, title: str, language: str, name: str = "index.html") -> None:
    """The viewer in ``folder``, its page as ``name``."""
    if not (VIEWER / "index.html").exists():
        raise RuntimeError(f"the viewer is missing from this installation ({VIEWER})")
    # page.css is of the page that presents the site: :func:`.site_page.write_page` copies it, when there is one
    shutil.copytree(VIEWER / "app", folder / "app", ignore=shutil.ignore_patterns(PAGE_STYLE),
                    dirs_exist_ok=True)  # there already with the style of the page
    page = (VIEWER / "index.html").read_text(encoding="utf-8")
    page = page.replace("{{title}}", html.escape(title)).replace("{{language}}", html.escape(language))
    (folder / name).write_text(page, encoding="utf-8")


def _page_roots(document, roots: list[str]) -> list[str]:
    """``roots`` and the files folder of the project: in no other root when the project is saved in ``/``."""
    return roots + ([str(document.files_path)] if document.path is not None else [])


def _write_page(document, folder: Path, page: dict, facts: dict, plan: list[dict], entries: list[dict],
                roots: list[str]) -> list[str]:
    """The page that presents the site (:func:`.site_page.write_page`) in ``folder``, from the ``entries`` of the
    chunks of ``plan``, also while the model and the cloud are still to write; ``facts``: title, languages, licence. The
    chunks carry their ``key`` here and only here (``site.json`` never does), none for a chunk of another project:
    its key says nothing in this one; their date too, when the site is not by date. The pictures no one
    chose are made in a temporary folder. Return the notes."""
    from . import site_page

    chunks = []
    for item, entry in zip(plan, entries):
        ch = item["chunk"]
        layers = entry["layers"] if isinstance(entry["layers"], list) else list(entry["layers"].values())
        later = [{"id": k, "type": t} for k, t in (("model", "tiles"), ("cloud", "points"))
                 if item[k] is not None and not any(x["id"] == k for x in layers)]
        chunks.append({**{k: entry[k] for k in ("label", "sections") if k in entry},
                       "date": entry.get("date") or chunk_date(ch),
                       "key": str(ch.key) if getattr(ch, "document", None) is document else "",
                       "layers": layers + later})
    facts = {**facts, "chunks": chunks}
    with tempfile.TemporaryDirectory(prefix=WORK, dir=folder) as tmp:
        return site_page.write_page(folder, page, facts, site_page.image_folder(document),
                                    roots=_page_roots(document, roots),
                                    pictures=site_page.default_pictures(folder, page, facts, Path(tmp)))


def survey_names(document, notes: list[str]) -> list[str]:
    """``notes`` of a page, to show to the user, with the labels of the chunks of ``document`` where they name a survey
    by its key. Never for ``site.json``: a chunk that is not published has no name there."""
    from .site_page import removed_chunks

    labels = {repr(str(ch.key)): repr(str(ch.label)) for ch in [*removed_chunks(document), *document.chunks]}
    return [re.sub(r"(?<=the survey )'\d+'", lambda m: labels.get(m.group(), m.group()), n) for n in notes]


_PREVIEW_VIEW = {  # what the buttons of the page open when it is looked at alone
    "it": ("La mappa e il 3D", "La mappa e il 3D arrivano insieme al sito: costruiscilo da «Pubblica sul web» per "
                               "vederli qui.", "Torna alla pagina"),
    "en": ("The map and the 3D", "The map and the 3D come with the site: build it from “Publish on the web” to see "
                                 "them here.", "Back to the page"),
}


def _built_chunks(document, built: Path, manifest: dict, roots: list[str]) -> dict[str, dict]:
    """The chunks of the ``manifest`` of the site in ``built`` by the key they have in ``document``, which ``site.json``
    never says: its record (:func:`record_site`) names them in the order of the build, both that of :func:`_chunks`.
    Empty when the record is of another site or does not match: the pictures of another survey would be shown."""
    record, chunks = site_record(document), manifest.get("chunks") or []
    if record is None or site_folder(document, record).resolve() != built.resolve():
        return {}
    sources = record.get("sources") or {}
    labels = [_scrub(str(s.get("label", "")), roots) for s in sources.values()]
    return dict(zip(sources, chunks)) if labels == [str(c.get("label", "")) for c in chunks] else {}


def preview_page(document, folder: str | os.PathLike, page: dict, images: Path, options: dict, built=None,
                 keep: str | os.PathLike | None = None) -> list[str]:
    """Write in ``folder`` the page ``page`` alone (:func:`.site_page.write_page`), to look at it before the site is
    built: as a build with ``options`` (those of ``record_site``: ``chunks`` as keys, ``products``, ``rasters``,
    ``languages``, ``title``) would write it. ``images``: the folder of its images; ``built``: the folder
    of the site built last, for the pictures of the cards no one chose (:func:`_built_chunks`); ``keep``: a folder where
    these stay, to be taken as they are the next time (made each time without it). Its buttons lead to a
    short page that says the viewer comes with the site. Return the notes."""
    from . import site_page

    folder, page = Path(folder), site_page.normalise(page)
    folder.mkdir(parents=True, exist_ok=True)
    chosen, products = set(options.get("chunks") or []), set(options.get("products") or [])
    languages = list(options.get("languages") or LANGUAGES)
    roots = _private_roots(document)
    layers = {"orthomosaic": ("ortho", "image"), "dem": ("dem", "image"), "units": ("units", "vector"),
              "drawings": ("drawings", "vector"), "model": ("model", "tiles"), "cloud": ("cloud", "points"),
              "proxies": ("volumes", "volumes")}
    layers.update({"looks": ("looks", "looks")} if "proxies" in products else {})  # they need the volumes
    chunks = []
    for ch in document.chunks:
        if str(ch.key) not in chosen:
            continue
        have = [p for p in chunk_products(ch) if p in products]
        chunks.append({"key": str(ch.key), "label": _scrub(str(ch.label), roots),
                       "date": chunk_date(ch),
                       "layers": [dict(zip(("id", "type"), layers[p])) for p in have if p in layers],
                       "sections": [{}] if "sections" in have else []})
    if options.get("rasters") and chunks:
        chunks[0]["layers"].append({"id": "raster", "type": "image"})
    name = options.get("title") or (document.meta or {}).get("sito") or \
        (Path(document.path).stem if document.path else "Rilievo")
    facts = {"title": _scrub(str(name), roots), "languages": languages, "chunks": chunks}
    with tempfile.TemporaryDirectory(prefix=WORK) as tmp:
        pictures = {}
        try:
            manifest = json.loads((Path(built) / MANIFEST).read_text(encoding="utf-8")) if built is not None else {}
            if manifest.get("licence"):
                facts["licence"] = manifest["licence"]
            known = _built_chunks(document, Path(built), manifest, roots) if manifest else {}
            ticked = [{**known[str(ch.key)], "key": str(ch.key), "date": chunk_date(ch)} for ch in document.chunks
                      if str(ch.key) in chosen and str(ch.key) in known]
            where = Path(tmp if keep is None else keep)
            where.mkdir(parents=True, exist_ok=True)
            pictures = site_page.default_pictures(Path(built), page, {"chunks": ticked}, where)
        except Exception as exc:  # noqa: BLE001 - a site gone or half written: the page is shown without its pictures
            log.info("pictures of the site built last not read: %s", exc)
        notes = site_page.write_page(folder, page, facts, images, roots=_page_roots(document, roots),
                                     pictures=pictures)
    for n, lang in enumerate(languages):
        path = folder / ("index.html" if n == 0 else f"{lang}.html")
        text = path.read_text(encoding="utf-8")  # a quote typed by the user is escaped: these are our links
        path.write_text(text.replace('href="map.html', f'href="map-{lang}.html'), encoding="utf-8")
        title, words, back = _PREVIEW_VIEW[lang]
        (folder / f"map-{lang}.html").write_text(f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{site_page.POLICY}">
<title>{title}</title>
<link rel="stylesheet" href="{site_page.FOLDER}/colours.css">
<link rel="stylesheet" href="app/page.css">
</head>
<body>
<main><section><div class="wide"><h2>{title}</h2>
<p>{words}</p>
<p class="buttons"><a class="button" href="{path.name}">{back}</a></p>
</div></section></main>
</body>
</html>
""", encoding="utf-8")
    return survey_names(document, notes)


def _lookup(mapping, chunk):
    """The value ``mapping`` (a dict, or ``(chunk, value)`` pairs: a chunk object is no key of a dict) gives
    ``chunk``: by the chunk itself, its label or its key."""
    if not mapping:
        return None
    for k, v in (mapping.items() if isinstance(mapping, dict) else mapping):
        if k is chunk or (isinstance(k, str) and k in (str(chunk.label), str(chunk.key))):
            return v
    return None


def _iso_date(value) -> str | None:
    """A date (a ``date``, a ``datetime`` or an ISO text) as ``YYYY-MM-DD``; ValueError for a text that is not one."""
    from datetime import datetime

    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text).date().isoformat()
    except ValueError:
        raise ValueError(f"date {text!r}: write it as YYYY-MM-DD") from None


def chunk_date(chunk) -> str | None:
    """When ``chunk`` was surveyed (``YYYY-MM-DD``): the date set on it, else the earliest date of its photos
    (:func:`..archaeo.timeline.phase_date`); None when neither is known."""
    from ..archaeo.timeline import phase_date

    try:
        d = phase_date(chunk)
    except Exception:  # noqa: BLE001 - photos that cannot be read give no date
        d = None
    return d.date().isoformat() if d is not None else None


def _model_bytes(faces: int, texture: tuple[float, float] | None) -> float:
    """What a model takes on the site: ``texture`` the area of its surface and the size of a texel (None: without)."""
    if texture is None:
        return faces * MODEL_FACE_BYTES
    return faces * TEXTURED_FACE_BYTES + texture[0] / texture[1] ** 2 * TEXEL_BYTES


def _fit_model(share: float, faces: int, texture: tuple[float, float] | None) -> tuple[int, float | None]:
    """The faces and the size of a texel of a model that fit in ``share`` bytes: the texture keeps
    :data:`TEXTURE_SHARE` of them, or what the faces leave; the faces the rest, :data:`MIN_MODEL_FACES` at least."""
    if texture is None:
        return int(min(faces, max(MIN_MODEL_FACES, share / MODEL_FACE_BYTES))), None
    area, texel = texture
    want = area / texel ** 2 * TEXEL_BYTES
    share = max(share, 0.0)
    least = min(faces, MIN_MODEL_FACES) * TEXTURED_FACE_BYTES
    mine = min(want, max(TEXTURE_SHARE * share, share - faces * TEXTURED_FACE_BYTES, least))
    left = int(min(faces, max(MIN_MODEL_FACES, (share - mine) / TEXTURED_FACE_BYTES)))
    return left, float(np.sqrt(area * TEXEL_BYTES / mine)) if mine < want else texel


def _metres_a_unit_of(crs: str | None) -> float:
    """Metres in a unit of the plan of ``crs`` (1 in a local frame)."""
    if crs is None or crs_mod.is_local(crs):
        return 1.0
    from pyproj import CRS

    return float(CRS.from_user_input(crs_mod.horizontal(crs)).axis_info[0].unit_conversion_factor or 1.0)


def _tagged(folder: Path) -> Path:
    """``folder`` renamed with a tag made of its files: a browser that keeps the data of a site for a while never pairs
    the tiles of one build with the tileset of another, and the same tiles built again keep their address."""
    digest = hashlib.sha256()
    for f in sorted(x for x in folder.rglob("*") if x.is_file() and not _system_file(x.name)):
        digest.update(f.relative_to(folder).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    out = folder.with_name(f"{folder.name}-{digest.hexdigest()[:10]}")
    try:
        os.replace(folder, out)
    except OSError as e:  # a file held open by another program (Windows): the same site, its address the same as before
        log.warning("%s keeps its name: %s", folder, e)
        return folder
    return out


def _size(path: Path) -> int:
    return sum(f.stat().st_size for f in Path(path).rglob("*") if f.is_file()) if Path(path).is_dir() else \
        (Path(path).stat().st_size if Path(path).exists() else 0)


RASTER_PREFIX = "raster:"  # the other rasters among the products of a record of the site (site_sources)
LAYER_ORDER = ("ortho", "hillshade", "dem", "model", "cloud", "volumes", "looks", "sections", "units", "drawings")


def _int_or_none(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _media_order(item: dict) -> tuple:
    media = _int_or_none(item.get("id_media"))
    return (media is None, media or 0, str(item.get("filepath") or ""))


class _Paradata:
    """The paradata and the attachments of a build (``export_site(paradata=...)``): :meth:`chunk` writes those of a
    chunk, :meth:`manifest` adds the licence and the authors to ``site.json``, :meth:`report` is :data:`REPORT`.

    ``source``: the :class:`.site_paradata.ParadataSource`; ``rows``: the rows of ``us_table`` the records come
    from, None when there are no records: nothing is published then, but the report still says what could not be
    read."""

    def __init__(self, source, rows, people: bool, scrub):
        from . import site_paradata

        self.sp = site_paradata
        self.source, self.rows, self.people, self.scrub = source, rows or [], people, scrub
        self.publish = rows is not None
        self.held = frozenset() if source is None else frozenset(
            s for s, site in source.sites.items() if site_paradata.embargo_in_force(site, source.today))
        self.kept = self.records = self.generic = 0
        self.kept_rows: set[int] = set()
        self.left_out: list[dict] = []
        self.attachments = {"image": 0, "pdf": 0, "video": 0, "file": 0, "bytes": 0, "uncleaned": [], "refused": [],
                            "over_pages": [], "left_out": [], "from_copies": []}

    def chunk(self, records, data: Path, rel: str, chunk_id: str, **options) -> tuple[dict, dict]:
        """The records of ``records`` (:class:`.site_records.ChunkRecords`) with their attachments and those of
        the paradata kept, as ``records.json`` holds them, and the keys the chunk entry gains (``paradata``,
        ``media``). Writes ``paradata.json``, ``media/`` and ``media.json`` in ``data``. ``options``: of
        :func:`.site_paradata.chunk_paradata` (``frame``, ``dz``, ``fixed``, ``usm_heights``)."""
        from .site_media import Attachments
        from .site_records import _natural

        out = dict(records.records)
        if not self.publish:
            return out, {}
        graph = self.sp.chunk_paradata(records, self.rows, people=self.people, scrub=self.scrub,
                                       held_sites=self.held, **options)
        # the attachments in a fixed order, the numbers of their files with it: the units by key, then the
        # paradata nodes by key, each in the order of id_media; a file linked twice is written once
        owners = [(key, (records.rows.get(key) or {}).get("id_us")) for key in sorted(out, key=_natural)]
        if graph is not None:
            owners += sorted(((k, i) for k, i in graph.media_of.items() if k not in out),
                             key=lambda pair: _natural(pair[0]))
        files = Attachments(data, rel, self.scrub)
        media_of: dict[str, list[str]] = {}
        for key, id_us in owners:
            items = sorted(self.source.media.get(_int_or_none(id_us)) or [], key=_media_order)
            ks = list(dict.fromkeys(k for k in (files.add(item) for item in items) if k is not None))
            if ks:
                media_of[key] = ks
        extra: dict = {}
        if graph is not None:
            out.update(graph.records)
            for key, node in graph.nodes.items():
                node["media"] = media_of.get(key, []) if node["record"] is not None else []
            text = json.dumps({"nodes": graph.nodes, "edges": graph.edges, "rests_on": graph.rests_on},
                              ensure_ascii=False, separators=(",", ":"))
            (data / "paradata.json").write_text(text, encoding="utf-8")
            extra["paradata"] = {"url": f"{rel}/paradata.json", "count": len(graph.nodes)}
            self.kept += len(graph.nodes)
            self.records += len(graph.records)
            self.generic += graph.generic
            self.kept_rows |= graph.kept_rows
            self.left_out += [{**r, "label": self.scrub(r["label"]), "chunk": chunk_id} for r in graph.report]
        out = {key: ({**record, "media": media_of[key]} if key in media_of else record)
               for key, record in out.items()}
        written = files.write()
        if written is not None:
            extra["media"] = written
        a = self.attachments
        for item in files.items.values():
            a[item["type"]] += 1
            a["bytes"] += item["bytes"]
        a["uncleaned"] += [{**u, "chunk": chunk_id} for u in files.uncleaned]
        a["refused"] += [{**u, "chunk": chunk_id} for u in files.refused]
        for entry in files.report:
            if entry["reason"] == "over 25 MiB":
                a["over_pages"].append({"label": entry["label"], "type": entry["type"], "bytes": entry["bytes"],
                                        "chunk": chunk_id})
            elif entry["reason"]:
                a["left_out"].append({"label": entry["label"], "type": entry["type"], "reason": entry["reason"],
                                      "chunk": chunk_id})
            if entry["source"] in ("resize", "thumb"):  # an image published from a copy of PyArchInit's
                a["from_copies"].append({"label": entry["label"], "source": entry["source"],
                                                        "chunk": chunk_id})
        return out, extra

    @property
    def has_attachments(self) -> bool:
        return self.attachments["bytes"] > 0 or any(self.attachments[k] for k in ("image", "pdf", "video", "file"))

    def manifest(self, manifest: dict) -> None:
        """``licence`` (published even under an embargo) and, with the names of people, ``authors`` of the sites
        not held, in ``manifest``; nothing when there are none."""
        if not self.publish:
            return
        licence, _problem = self.sp.licence_of(list(self.source.sites.values()))
        if licence is not None:
            manifest["licence"] = licence
        if self.people:
            authors = [self.scrub(a) for s, site in sorted(self.source.sites.items(), key=lambda kv: str(kv[0]))
                       if site is not None and s not in self.held for a in site.authors]
            authors = list(dict.fromkeys(a for a in authors if a and a.strip()))
            if authors:
                manifest["authors"] = authors

    def report(self) -> dict:
        """What :data:`REPORT` holds: the paradata kept (``kept`` nodes, ``records`` of paradata, ``generic``
        edges), what was left out (the links reported, the paradata connected to no published unit, those held
        back), the attachments, the sites held (``until`` dates, ``not_placed`` stores, ``unreadable`` stores - there
        but not readable -, ``date_not_readable`` embargoes), the licence problem and every problem of the sources, also when nothing was published."""
        from .site_paradata import is_paradata

        left_out = list(self.left_out)
        if self.publish:
            paradata = [r for r in self.rows if is_paradata(r)]
            names = {str(s).strip() for s in self.held}
            held = sum(1 for r in paradata if str(r.get("sito") or "").strip() in names)
            loose = sum(1 for r in paradata
                        if str(r.get("sito") or "").strip() not in names and id(r) not in self.kept_rows)
            if loose:
                left_out.append({"what": "paradata", "reason": "not connected to a published unit", "count": loose})
            if held:
                left_out.append({"what": "paradata", "reason": "held back by an embargo", "count": held})
        sites = self.source.sites
        held_sites = sorted(str(s) for s in self.held)
        until = sorted({sites[s].embargo for s in self.held if sites.get(s) is not None and sites[s].embargo})
        stored = [s for s in self.held if sites.get(s) is not None and sites[s].held]  # held for their store
        unreadable = sorted(str(s) for s in stored if sites[s].problem.startswith(self.sp.STORE_UNREADABLE))
        not_placed = sorted(str(s) for s in stored if str(s) not in unreadable)
        # held by an embargo whose until date is missing or cannot be read: it counts as in force
        no_date = sorted(str(s) for s in self.held
                         if sites.get(s) is not None and not sites[s].held and sites[s].embargo is None)
        problems = list(self.source.problems)
        problems += [f"{s}: {site.problem}" for s, site in sorted(sites.items(), key=lambda kv: str(kv[0]))
                     if site is not None and site.problem]
        licence_problem = self.sp.licence_of(list(sites.values()))[1] if sites else ""
        return {"paradata": {"kept": self.kept, "records": self.records, "generic": self.generic},
                "left_out": left_out, "attachments": self.attachments,
                "held": {"sites": held_sites, "until": until, "not_placed": not_placed, "unreadable": unreadable,
                         "date_not_readable": no_date},
                "licence_problem": licence_problem, "problems": problems}


def export_site(document, folder: str | os.PathLike, chunks=None, products=None, frame: str = "local",
                title: str | None = None, description: str | None = None, language=LANGUAGES, quality: int = 85,
                model_texture: int | None = MODEL_TEXTURE, model_faces: int = MODEL_FACES,
                budget_mb: float | None = BUDGET_MB, cloud_points: int | None = CLOUD_POINTS,
                cloud_copc: bool = True, labels: dict | None = None, dates: dict | None = None,
                timeline: bool | None = None, people: bool = False, unit_records: list[dict] | None = None,
                usm_heights: str = "none", rasters=None, ortho_resolution: float | None = None,
                paradata=None, page: dict | None = None, progress=None) -> Path:
    """Build the web site of ``document`` in ``folder`` (see the module docstring) and return the path of its
    manifest, ``site.json``.

    ``chunks``: chunk objects, keys or labels (default: every chunk with something to publish; they must share one
    reference system); chunk objects of other projects are taken as they are (several surveys of one site in one
    page: they must be in one frame, a common georeference or aligned chunks). ``products``: among :data:`PRODUCTS`
    (default :data:`DEFAULT_PRODUCTS`, those the chunk has: the point cloud only when asked for);
    ``frame``: ``"local"`` (default: shifted coordinates, no reference system written) or ``"crs"``;
    ``title`` and ``description``: of the page (default: the site of the project, else the name of its file);
    ``language``: the languages of the page among :data:`LANGUAGES`, the first shown first; ``quality``: of the
    WebP of the orthophotos; ``model_texture``: the largest side of the texture of a tile of the model, at most
    :data:`MAX_TEXTURE` and not under :data:`MIN_TEXTURE` (None or 0: the vertex colours
    alone); ``model_faces``: the faces of a tile of the model; ``ortho_resolution``: the
    orthophotos made coarser to about this size of a pixel (in metres whatever the reference system, a whole number
    of their pixels averaged; never finer than they are), to fit what wrangler sends to R2 in one go: None, as they
    are.

    ``budget_mb``: the size of the whole site in MB (None or 0: no limit). The rasters, the sections and the
    drawings go as they are; the model and the cloud share what is left: the pixels of its texture are made larger
    and the model has fewer faces (:func:`.web.export_3dtiles` ``texel``, ``max_total_faces``), the cloud fewer points. A
    model is never above :data:`MAX_MODEL_FACES` faces, :data:`MAX_TEXTURE` pixels a side and :data:`MAX_TILE_FACES`
    faces a tile, a cloud above ``cloud_points`` points (default :data:`CLOUD_POINTS`), whatever the budget. What was
    reduced is said in ``build`` of ``site.json`` (``notes``, ``reduced``). ``cloud_copc``: the cloud also as COPC
    to download.

    ``labels``: ``{chunk: text}`` (by label or key; or ``[(chunk, text), ...]`` with chunk objects, those of other
    projects) the name of a chunk on the page; ``dates``: ``{chunk: "YYYY-MM-DD"}`` (or pairs) the date of its
    survey. ``timeline``: the page shows one date at a time with a
    selector of the dates (default: when ``dates`` is given); every chunk needs a date then - given, set on the
    chunk, or that of its photos (:func:`chunk_date`); chunks of one date are shown together. ``people``: the
    names of people of the records and of what the plugins give are published too (the module docstring; the
    accounts of who wrote a record never are).

    ``unit_records``: rows of PyArchInit's ``us_table`` (dicts, :meth:`..pyarchinit.PyArchInit.us_rows`); each unit
    of the plan, of the sections and elevations that matches exactly one of them (:mod:`.site_records`; a unit
    without a site takes ``document.meta["sito"]``) gets its record: ``data/[<n>/]records.json`` and ``record`` on
    its features, the columns of :func:`.site_records.published_columns`. ``usm_heights``: among
    :data:`.site_records.USM_HEIGHTS`, what the heights of a masonry unit are in a local frame. None: no record,
    the site as without them.

    ``paradata``: what PyArchInit gives beyond the records (:class:`.site_paradata.ParadataSource`,
    ``PyArchInit.paradata_source``), used with ``unit_records`` only (else a note, and nothing of it published).
    Each chunk gets the paradata connected to its units with a record (:func:`.site_paradata.chunk_paradata`):
    ``data/[<n>/]paradata.json`` (``nodes``, ``edges``, ``rests_on``), their records after those of the units in
    ``records.json`` (``records.count`` still counts the units), and the attachments of every unit with a record
    and of every paradata node, cleaned (:class:`.site_media.Attachments`) in ``data/[<n>/]media/`` with
    ``media.json``; a record or a node lists its attachments in ``media``. The paradata of a site under an embargo
    in force, or whose store could not be placed or read, are left out; the attachments of its units are not.
    ``site.json`` gains ``licence`` (:func:`.site_paradata.licence_of`) and, with ``people``, ``authors`` (of the
    sites not held). What was kept, left out, held back or published with its metadata goes to the hidden
    :data:`REPORT`, written last (never published; read by the consent to publish). None: none of this, the site
    as without it.

    ``rasters``: other rasters of the chunks (:mod:`.site_rasters`: the relief products, the kept DEM versions,
    the rasters of the plugins in the register of the layers, :mod:`..core.layers`), by their name or the id of
    their record (``ppg web rasters`` lists them); each goes as an image of the plan with its colours and legend,
    off at first, in every chunk that has it. None (default): none.

    ``page``: the content of the page that presents the site (:func:`.site_page.normalise`; what the project holds is
    ``document.meta["site_page"]``, its images :func:`.site_page.image_folder`). When it is ``enabled``, ``index.html``
    is that page and the viewer is :data:`VIEWER_PAGE`, which opens on the view and in the language of its address
    (``?view=plan|3d|sections|looks&lang=it|en``); ``page`` of ``site.json`` says how many people, photos of them and
    whether contacts are on it, never which. The map and the sections take a reduced orthophoto when no picture was
    chosen for them. None, or not enabled: the site as without it.

    A folder that holds anything but a site built here is refused."""
    from ..archaeo.terrain import hillshade
    from . import site_cloud, site_page, site_plugins, site_rasters, site_sections
    from .web import export_3dtiles, export_cog

    progress = as_progress(progress)
    if frame not in FRAMES:
        raise ValueError(f"frame: one of {', '.join(FRAMES)}")
    if usm_heights not in site_records.USM_HEIGHTS:
        raise ValueError(f"usm_heights: one of {', '.join(site_records.USM_HEIGHTS)}")
    languages = [language] if isinstance(language, str) else list(language or LANGUAGES)
    if not languages or any(x not in LANGUAGES for x in languages):
        raise ValueError(f"language: among {', '.join(LANGUAGES)}")
    products = tuple(DEFAULT_PRODUCTS if products is None else ([products] if isinstance(products, str)
                                                                 else products))
    if any(p not in PRODUCTS for p in products):
        raise ValueError(f"products: among {', '.join(PRODUCTS)}")
    chosen = _chunks(document, chunks)
    if not chosen:
        raise ValueError("nothing to publish: no chunk has an orthophoto, a DEM, a model or drawings")
    systems = {None if crs_mod.is_local(c.crs) else c.crs for c in chosen}
    if len(systems) > 1:
        raise ValueError("the chunks are in different reference systems: " + ", ".join(sorted(map(str, systems))))
    crs = next(iter(systems))
    if crs is not None and crs_mod.is_geographic(crs):
        raise ValueError(f"{crs} is in degrees: a site needs a chunk in a metric system")
    timeline = bool(dates) if timeline is None else bool(timeline)
    when = {}
    for ch in chosen:
        when[id(ch)] = _iso_date(_lookup(dates, ch)) or (chunk_date(ch) if timeline else None)
        if timeline and when[id(ch)] is None:
            raise ValueError(f"chunk {ch.label!r} has no date: give one (dates, --date) or set it on the chunk")
    folder = Path(folder)
    page = site_page.normalise(page)
    page = page if page["enabled"] else None
    roots = _private_roots(document, chosen)
    budget = float(budget_mb) * 1e6 if budget_mb else None
    tile_faces = int(min(max(int(model_faces), 1000), MAX_TILE_FACES))
    if model_texture and not model_texture >= MIN_TEXTURE:
        raise ValueError(f"model_texture: {model_texture} is too small, {MIN_TEXTURE} pixels at least (None: the "
                         "colours of the vertices)")
    texture = int(min(model_texture, MAX_TEXTURE)) if model_texture else None
    notes: list[str] = []
    reduced: list[dict] = []

    # what every chunk gives, measured in its own coordinates: the origin of the local frame comes from all of them
    plan = []
    for ch in chosen:
        ortho = _raster(ch, "orthomosaic") if "orthomosaic" in products else None
        dem = _raster(ch, "dem") if "dem" in products else None
        raw = _Shift()
        units = _unit_features(ch, raw, roots, people) if "units" in products else []
        drawn = _drawing_features(ch, raw, roots, people)[0] if "drawings" in products else []
        model = _model_info(ch, notes if texture else []) if "model" in products and _model(ch) is not None else None
        cloud = _cloud(ch) if "cloud" in products else None
        sections = site_sections.entries(ch) if "sections" in products else []
        volumes = site_volumes.load(ch, notes) if "proxies" in products else []
        if "looks" in products and "proxies" not in products and site_reconstructions.present(ch) \
                and site_reconstructions.NEED_VOLUMES not in notes:
            notes.append(site_reconstructions.NEED_VOLUMES)
        traces = []
        for entry in sections:
            from ..engine.elevation import bounds_of

            g = site_sections.trace(entry, bounds_of(ch, entry))
            if g is not None:
                traces.append({"type": "Feature", "properties": {}, "geometry": g})
        box = _union([_raster_info(p)["bounds"] for p in (ortho, dem) if p is not None]
                     + [_bounds(units), _bounds(drawn), model[0] if model else None, _bounds(traces),
                        site_volumes.bounds(volumes)])
        cloud_box = None
        if cloud is not None:
            pc = ch.point_cloud.transformed(ch.transform)
            if len(pc):
                lo, hi = pc.xyz.min(0), pc.xyz.max(0)
                cloud_box = (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
                cloud = (pc, float(lo[2]))
            else:
                cloud = None
        if box is None:
            box = cloud_box
        if box is None and not sections:
            if chunks is None:
                continue
            raise ValueError(f"chunk {ch.label!r} has none of the products asked for")
        plan.append({"chunk": ch, "ortho": ortho, "dem": dem, "box": box, "model": model, "cloud": cloud,
                     "sections": sections, "heights": _dem_heights(dem) if dem is not None else None,
                     "volumes": volumes, "volumes_low": site_volumes.lowest(volumes),
                     "lowest": _lowest(units + drawn)})
    if not plan:
        raise ValueError("nothing to publish: no chunk has the products asked for")
    extra = site_rasters.resolve([p["chunk"] for p in plan], rasters) if rasters else {}
    shift = _Shift()
    lows: list[float] = []
    if frame == "local":
        box = _union(p["box"] for p in plan) or (0.0, 0.0, 0.0, 0.0)
        # the heights start at the whole metre under the lowest cell of the DEMs: no cell is under zero and the
        # true heights are not told. The drawn heights decide only where there is no DEM: a drawing made
        # without heights lies at zero, and taking it as the base would publish the true heights of all the rest
        lows = [p["heights"][0] for p in plan if p["heights"]]
        if not lows:
            lows = [p["model"][1] for p in plan if p["model"]]
        if not lows:
            lows = [p["cloud"][1] for p in plan if p["cloud"]]
        if not lows:
            lows = [p["volumes_low"] for p in plan if p["volumes_low"] is not None]
        if not lows:  # the rasters of heights asked for (a kept DEM): their lowest cell, as a DEM's
            lows = [low for low in (site_rasters.heights_low(p["chunk"], extra.get(id(p["chunk"]), []))
                                    for p in plan) if low is not None]
        if not lows:
            lows = [p["lowest"] for p in plan if p["lowest"] is not None]
        shift = _Shift(round((box[0] + box[2]) / 2), round((box[1] + box[3]) / 2),
                       float(math.floor(min(lows))) if lows else 0.0)
    written_crs = crs if frame == "crs" else None
    heights_fixed = frame == "crs" or bool(lows)  # the true heights of the records are lowered by dz, or left out
    project_site = (document.meta or {}).get("sito")
    with_records = False
    paradata_build = None  # the paradata and the attachments (``paradata``), None without them

    def clean(values):  # the one filter of every record of the site, the plugins' included
        return _attributes(values, roots, people)

    def scrub(text):
        return _scrub(text, roots)

    if paradata is not None:
        if unit_records is None:
            notes.append("the paradata and the attachments come with the records of the units: none published")
        paradata_build = _Paradata(paradata, unit_records, people, scrub)
    # from here on the folder is written: everything that can be refused was, above (or is, before a file is touched)
    _prepare(folder, page_languages=languages if page is not None else None)
    (folder / BUILDING).touch()  # until the manifest is there: what a stopped build leaves is known as its own
    entries = []
    several = len(plan) > 1
    # the textures of the looks of all the chunks together: an equal part for each, and what one leaves to the others
    look_pixels = site_reconstructions.LOOK_PIXELS
    with_looks = sum(bool(p["volumes"]) and bool(site_reconstructions.present(p["chunk"])) for p in plan) \
        if "looks" in products else 0
    # first what goes as it is: the rasters, the sections, the drawings, what the plugins add
    for n, item in enumerate(plan):
        ch = item["chunk"]
        sub = progress.sub(0.6 * n / len(plan), 0.6 / len(plan))
        rel = "data" if not several else f"data/{n + 1}"
        data = folder / rel
        data.mkdir(parents=True, exist_ok=True)
        item["rel"], item["data"] = rel, data
        layers, boxes, survey = {}, [], None
        records = None
        # the volumes thinned and packed first: one left out (thinning, size) has no record and no match
        volumes = site_volumes.prepare(ch, item["volumes"], shift, frame, scrub, notes) if item["volumes"] else None
        item["volumes"] = None  # the meshes read are not needed any more
        if unit_records is not None:
            records = site_records.chunk_records(
                ch, unit_records, project_site, frame=frame, dz=shift.dz, fixed=heights_fixed,
                usm_heights=usm_heights, people=people, scrub=scrub, units="units" in products,
                sections=item["sections"], volumes=[e for e, _m in volumes["kept"]] if volumes else [])
        with tempfile.TemporaryDirectory(prefix=WORK, dir=folder) as tmp:
            tmp = Path(tmp)
            if item["ortho"] is not None:
                sub(0.05, f"{ch.label}: orthophoto")
                info = _raster_info(item["ortho"])
                if info["dtype"] != "uint8" or info["count"] < 3:
                    raise ValueError(f"{ch.label}: the orthophoto is not an 8-bit colour image")
                alpha = 4 if info["count"] >= 4 else "mask,1"
                bands = [(item["ortho"], 1, "Red"), (item["ortho"], 2, "Green"), (item["ortho"], 3, "Blue"),
                         (item["ortho"], alpha, "Alpha")]
                native = abs(info["transform"].a) * _metres_a_unit(info)  # metres a pixel
                step = max(1, round(ortho_resolution / native)) if ortho_resolution else 1
                vrt = _vrt(tmp / "ortho.vrt", info, bands, "Byte", shift, frame == "crs", step=step)
                out = export_cog(vrt, data / "ortho.tif", "webp", quality)
                layers["ortho"] = _image_layer("ortho", f"{rel}/ortho.tif", out, True)
                survey = _covered(out)
                boxes.append(_raster_info(out)["bounds"])
            if item["dem"] is not None:
                sub(0.4, f"{ch.label}: DEM")
                info = _raster_info(item["dem"])
                vrt = _vrt(tmp / "dem.vrt", info, [(item["dem"], 1, None)], "Float32", shift, frame == "crs",
                           nodata=info["nodata"], lift=-shift.dz)
                out = export_cog(vrt, data / "dem.tif", "deflate")
                sub(0.6, f"{ch.label}: shaded relief")
                shade = hillshade(item["dem"], tmp / "shade.tif")
                bands = [(shade, 1, "Red"), (shade, 1, "Green"), (shade, 1, "Blue"), (item["dem"], "mask,1", "Alpha")]
                vrt = _vrt(tmp / "shade.vrt", info, bands, "Byte", shift, frame == "crs")
                relief = export_cog(vrt, data / "dem_hillshade.tif", "webp", 90)
                layers["hillshade"] = _image_layer("hillshade", f"{rel}/dem_hillshade.tif", relief,
                                                   item["ortho"] is None)
                layer = _image_layer("dem", f"{rel}/dem.tif", out, True)
                if item["heights"]:
                    lo, hi = item["heights"]
                    layer["range"] = [round(lo - shift.dz, 3), round(hi - shift.dz, 3)]
                layers["dem"] = layer
                survey = survey or _covered(out)  # a DEM often goes far beyond the orthophoto, which is what one sees
                boxes.append(_raster_info(out)["bounds"])
            if extra.get(id(ch)):
                sub(0.7, f"{ch.label}: rasters")
                for layer in site_rasters.write(ch, extra[id(ch)], data, rel, tmp, shift, frame == "crs", scrub,
                                                notes, quality=max(int(quality), 90), fixed=heights_fixed):
                    boxes.append(layer.pop("_box"))
                    layers[layer["id"]] = layer
        section_list = []
        if item["sections"]:
            sub(0.75, f"{ch.label}: sections")
            section_list, traces, _ = site_sections.write_sections(
                ch, data, rel, shift, quality, clean, scrub, progress=sub.sub(0.75, 0.15),
                prefix=f"{n + 1}-" if several else "",
                record_of=None if records is None else
                (lambda rec: records.key(rec.get("sito"), rec.get("area"), rec.get("tipo"), rec.get("us"))))
            if traces:
                _write_geojson(data / "sections.geojson", traces, written_crs)
                layers["sections"] = {"id": "sections", "type": "vector", "url": f"{rel}/sections.geojson",
                                      "title": TITLES["sections"], "visible": True, "count": len(traces),
                                      "colour": site_sections.COLOUR}
                boxes.append(_bounds(traces))
        sub(0.9, f"{ch.label}: drawings")
        if "units" in products:
            feats = _unit_features(ch, shift, roots, people, record_of=None if records is None else
                                   (lambda u: records.key(u.sito, u.area, u.tipo, u.us)))
            if feats:
                _write_geojson(data / "units.geojson", feats, written_crs)
                layers["units"] = {"id": "units", "type": "vector", "url": f"{rel}/units.geojson",
                                   "title": TITLES["units"], "visible": True, "count": len(feats),
                                   "colour": UNIT_COLOUR}
                boxes.append(_bounds(feats))
        if "drawings" in products:
            feats, groups = _drawing_features(ch, shift, roots, people)
            if feats:
                _write_geojson(data / "drawings.geojson", feats, written_crs)
                layers["drawings"] = {"id": "drawings", "type": "vector", "url": f"{rel}/drawings.geojson",
                                      "title": TITLES["drawings"], "visible": True, "count": len(feats),
                                      "groups": groups}
                boxes.append(_bounds(feats))
        unit_groups: list[dict] = []  # one set a chunk, for its volumes (ignored without volumes)
        unit_names: list[dict] = []
        plugin_layers, plugin_list, _ = site_plugins.write(
            ch, data, rel, shift, clean, scrub, notes, frame=frame, crs=written_crs, languages=languages,
            sections=list(zip(item["sections"], section_list)),  # write_sections keeps the order of the entries
            unit_groups=unit_groups, unit_names=unit_names)
        for layer in plugin_layers:
            layers[layer["id"]] = layer
            path = folder / layer["url"]
            boxes.append(_bounds(json.loads(path.read_text(encoding="utf-8"))["features"]))
        if volumes:
            sub(0.95, f"{ch.label}: unit volumes")
            polygons = site_records.chunk_polygons(ch)

            def volume_record(entry, polygons=polygons, records=records):
                unit = site_records.volume_unit(entry, polygons, project_site)
                return records.key(*unit) if unit is not None else None

            unit_of = {id(e): site_records.volume_unit(e, polygons, project_site or "-") for e, _m in volumes["kept"]}
            drawn: dict[tuple, str] = {}  # the names the plan of the site has already
            for u in polygons if "units" in products else ():
                name = site_volumes.short_name(_attributes(u.attributes, roots, people).get("nome"))
                if name:
                    drawn.setdefault(site_records.unit_key(u.sito or project_site or "-", u.area, u.tipo, u.us), name)

            def volume_words(entry, volume, records=records, unit_names=unit_names, drawn=drawn, unit_of=unit_of):
                """What the unit of a volume is called: its definition in its record, else what a plugin says, else
                the name written with its polygon. The same number in another site of the excavation is another unit."""
                unit = unit_of[id(entry)]
                record = (records.records.get(volume.get("record")) if records is not None else None) or {}
                fields = {c: v for g in record.get("groups") or () for c, v in g["fields"]}
                where = site_records.unit_text(unit[0]) if unit else ""
                mine = [u for u in unit_names if not u.get("sito") or u["sito"] == where]
                said = site_volumes.named([u for u in mine if u.get("title")], volume) or {}
                family = site_volumes.named([u for u in mine if u.get("family")], volume) or {}
                return {"name": fields.get("d_stratigrafica") or fields.get("d_interpretativa") or said.get("title")
                        or (drawn.get(site_records.unit_key(*unit)) if unit else None), "family": family.get("family")}

            # the looks decided before the volumes are written: only those that go give their volume ``look``
            checked = site_reconstructions.check(ch, volumes["kept"], notes, scrub, look_pixels // max(with_looks, 1)) \
                if "looks" in products else []
            if checked:
                look_pixels -= site_reconstructions.pixels(checked)
                with_looks -= 1
            layer = site_volumes.write(ch, volumes, data, rel, shift, scrub,
                                       None if records is None else volume_record,
                                       unit_groups[0] if unit_groups else None, notes,
                                       looks={id(x["entry"]) for x in checked} if checked else None,
                                       words=volume_words)
            if layer is not None:
                layers["volumes"] = layer
                b = layer["box"]
                boxes.append((b[0], b[1], b[3], b[4]))
            if layer is not None and checked:
                keys = {id(e): key for (e, _m), key in zip(volumes["kept"], volumes["keys"])}
                looks = site_reconstructions.write(
                    checked, keys, json.loads((data / "proxies.json").read_text(encoding="utf-8")), data, rel,
                    shift, volumes["origin"], polygons, notes)
                if looks is not None:
                    layers["looks"] = looks
            checked = None
            volumes = None
        label = _lookup(labels, ch)
        entry = {"id": str(n + 1), "label": scrub(str(label if label else ch.label)), "layers": layers,
                 "boxes": boxes}
        if survey is not None:  # what the plan opens on, and what its button shows: its bounds may be far larger
            entry["survey"], entry["surveyed"] = ([round(float(v), DECIMALS) for v in box] for box in survey)
        if when.get(id(ch)):
            entry["date"] = when[id(ch)]
        if section_list:
            entry["sections"] = section_list
        if plugin_list:
            entry["plugins"] = plugin_list
        if records is not None:
            published, more = (records.records, {}) if paradata_build is None else paradata_build.chunk(
                records, data, rel, entry["id"], frame=frame, dz=shift.dz, fixed=heights_fixed,
                usm_heights=usm_heights)
            if records.records:
                (data / "records.json").write_text(json.dumps(published, ensure_ascii=False,
                                                              separators=(",", ":")), encoding="utf-8")
                entry["records"] = {"url": f"{rel}/records.json", "count": len(records.records)}
                with_records = True
            entry.update(more)
            if records.report:
                notes.append(f"{entry['label']}: records of {records.matched} of {len(records.report)} units")
            for r in records.report:  # the list goes to the log, not to the page (call 10)
                how = f"step {r['step']}" + (f", {' and '.join(r['ignored'])} ignored" if r["ignored"] else "") \
                    if r["step"] else r["reason"]
                log.info("site records, %s: %s %s - %s", entry["label"], r["what"], r["label"], how)
        entries.append(entry)

    name = title or (document.meta or {}).get("sito") or (Path(document.path).stem if document.path else "Rilievo")
    if page is not None:  # before the model and the cloud: what it takes of the budget is not left to them
        facts = {"title": _scrub(str(name), roots), "languages": languages}
        if paradata_build is not None:
            paradata_build.manifest(facts)  # the licence
        page_notes = _write_page(document, folder, page, facts, plan, entries, roots)
        before_page = len(notes)
        notes += page_notes
    # then the model and the cloud, in what the budget leaves them
    viewer = _viewer_size()
    fixed = _size(folder) + viewer
    wants = []
    for item in plan:
        model = item["model"]
        if model is not None:
            faces = model[2]
            if faces > MAX_MODEL_FACES:
                reduced.append({"chunk": item["chunk"].label, "product": "model", "what": "faces",
                                "from": faces, "to": MAX_MODEL_FACES, "why": "browser"})
                faces = MAX_MODEL_FACES
            surface = (model[3][0], model[3][1] / SHARPER) if texture and model[3] else None
            item["model_plan"] = [faces, surface]
            wants.append(("model", item, _model_bytes(faces, surface)))
        if item["cloud"] is not None:
            per = site_cloud.POINT_BYTES + (site_cloud.COPC_BYTES if cloud_copc else 0)
            n_all = len(item["cloud"][0])
            points = min(n_all, int(cloud_points or CLOUD_POINTS))
            if points < n_all:
                reduced.append({"chunk": item["chunk"].label, "product": "cloud", "what": "points", "from": n_all,
                                "to": points, "why": "browser"})
            item["cloud_plan"] = points
            wants.append(("cloud", item, points * per))
    total = sum(w for _, _, w in wants)
    left = (budget - fixed) if budget else None
    if budget and fixed > budget:
        attached = paradata_build is not None and paradata_build.has_attachments
        what = "sections, drawings and attachments" if attached else "sections and drawings"
        notes.append(f"the orthophotos, DEMs, rasters, {what} alone take {fixed / 1e6:.0f} MB, over the "
                     f"budget of {budget / 1e6:.0f} MB: the model and the cloud are kept to their least")
    if left is not None and total > left:
        for kind, item, want in wants:
            share = max(left, 0.0) * want / total
            label = item["chunk"].label
            if kind == "model":
                faces, surface = item["model_plan"]
                new_faces, new_texel = _fit_model(share, faces, surface)
                if new_faces < faces:
                    reduced.append({"chunk": label, "product": "model", "what": "faces", "from": faces,
                                    "to": new_faces, "why": "budget"})
                item["model_plan"] = [new_faces, (surface[0], new_texel) if surface else None]
            else:
                per = site_cloud.POINT_BYTES + (site_cloud.COPC_BYTES if cloud_copc else 0)
                points = int(max(MIN_CLOUD_POINTS, share / per))
                if points < item["cloud_plan"]:
                    reduced.append({"chunk": label, "product": "cloud", "what": "points",
                                    "from": item["cloud_plan"], "to": points, "why": "budget"})
                    item["cloud_plan"] = points
    for n, (item, entry) in enumerate(zip(plan, entries)):
        ch, rel, data = item["chunk"], item["rel"], item["data"]
        sub = progress.sub(0.6 + 0.35 * n / len(plan), 0.35 / len(plan))
        layers, boxes = entry["layers"], entry.pop("boxes")
        if item["model"] is not None:
            sub(0.0, f"{ch.label}: 3D model")
            faces, surface = item["model_plan"]
            tiles = data / "model"
            # local frame: the tiles in the metres of the plan, nothing that places them on the globe; crs frame:
            # the tileset of the program, around the centre of the model, whose coordinates the viewer adds
            unread: list[str] = []
            tileset = export_3dtiles(ch, tiles, max_faces=tile_faces, progress=sub.sub(0.0, 0.6),
                                     origin=(shift.dx, shift.dy, shift.dz) if frame == "local" else None,
                                     texture_size=texture if surface else None,
                                     max_total_faces=faces if faces < item["model"][2] else None,
                                     texel=surface[1] if surface else None, notes=unread)
            notes.extend(f"{ch.label}: {x}" for x in unread)
            ts = json.loads(tileset.read_text(encoding="utf-8"))
            extras = ts.get("extras") or {}
            texel = extras.get("texel")  # what it came to, on average
            if texel:
                metres = 1000 * _metres_a_unit_of(ch.crs)
                mine, worst, asked, theirs = (round(x * metres, 2) for x in (texel, extras["texel_max"], surface[1],
                                                                            item["model"][3][1]))
                uneven = extras["enlarged"] > 1.5  # some tile lost detail: not one as coarse as the project is there
                if mine > theirs * 1.05 or uneven:
                    # the larger of the two steps: from the project to what the budget leaves, from that to the tiles
                    why = "budget" if mine > theirs * 1.05 and asked / theirs >= mine / asked else "tile"
                    reduced.append({"chunk": ch.label, "product": "model", "what": "texture", "from": theirs,
                                    "to": mine, "why": why} | ({"worst": worst} if uneven else {}))
            tiles = _tagged(tiles)
            layer = {"id": "model", "type": "tiles", "url": f"{rel}/{tiles.name}/tileset.json",
                     "title": TITLES["model"], "visible": True, "faces": extras.get("faces") or _model_faces(tiles, ts),
                     "textured": bool(texel)}
            if texel:
                layer["texel_mm"] = mine
                if uneven:
                    layer["texel_max_mm"] = worst
            if frame == "crs":
                layer["origin"] = (ts.get("extras") or {}).get("origin")
            lo, hi = _tiles_box(ts["root"])
            o = layer.get("origin") or [0.0, 0.0, 0.0]
            layer["box"] = [round(lo[i] + o[i], DECIMALS) for i in range(3)] + \
                [round(hi[i] + o[i], DECIMALS) for i in range(3)]
            layer["bytes"] = _size(tiles)
            layers["model"] = layer
            boxes.append((layer["box"][0], layer["box"][1], layer["box"][3], layer["box"][4]))
        if item["cloud"] is not None:
            sub(0.6, f"{ch.label}: point cloud")
            pc = item["cloud"][0]
            keep = site_cloud.thin(len(pc), item["cloud_plan"])
            xyz = pc.xyz[keep]
            rgb = pc.rgb[keep] if pc.rgb is not None else None
            if frame == "local":
                local = xyz - np.array([shift.dx, shift.dy, shift.dz])
                transform, extras, origin = None, None, None
            else:
                from .web import _enu_to_ecef

                centre = (xyz.min(0) + xyz.max(0)) / 2
                local = xyz - centre
                transform = _enu_to_ecef(ch, centre)
                origin = [float(v) for v in centre]
                extras = {"crs": ch.crs, "origin": origin}
            tileset = site_cloud.write_cloud_tiles(data / "cloud", local, rgb, transform=transform, extras=extras,
                                                   progress=sub.sub(0.6, 0.3))
            ts = json.loads(tileset.read_text(encoding="utf-8"))
            layer = {"id": "cloud", "type": "points", "url": f"{rel}/cloud/tileset.json", "title": TITLES["cloud"],
                     "visible": "model" not in layers, "points": int(len(keep)), "bytes": _size(data / "cloud")}
            if origin is not None:
                layer["origin"] = origin
            lo, hi = _tiles_box(ts["root"])
            o = origin or [0.0, 0.0, 0.0]
            layer["box"] = [round(lo[i] + o[i], DECIMALS) for i in range(3)] + \
                [round(hi[i] + o[i], DECIMALS) for i in range(3)]
            if cloud_copc:
                from .copc import write_copc

                copc = write_copc(data / "cloud.copc.laz", local if frame == "local" else xyz, rgb,
                                  crs_wkt=crs_mod.wkt(ch.crs) if frame == "crs" else None)
                layer["download"] = f"{rel}/cloud.copc.laz"
                layer["bytes"] += copc.stat().st_size
            layers["cloud"] = layer
            boxes.append((layer["box"][0], layer["box"][1], layer["box"][3], layer["box"][4]))
        order = [k for k in LAYER_ORDER if k in layers] + [k for k in layers if k not in LAYER_ORDER]
        entry["layers"] = [layers[k] for k in order]
        extent = _union(boxes) or _union([(s["trace"]["coordinates"][0][0], s["trace"]["coordinates"][0][1]) * 2
                                          for s in entry.get("sections", []) if "trace" in s]) or (-1, -1, 1, 1)
        entry["extent"] = [round(v, DECIMALS) for v in extent]
        entry_keys = ["id", "label", "date", "extent", "survey", "surveyed", "layers", "sections", "plugins", "records",
                      "paradata", "media"]
        entries[n] = {k: entry[k] for k in entry_keys if k in entry}

    if page is not None and any(item["model"] is not None or item["cloud"] is not None for item in plan):
        # again, now that there is a model or a cloud to take the picture of its card from
        notes[before_page:before_page + len(page_notes)] = _write_page(document, folder, page, facts, plan, entries,
                                                                       roots)

    from .. import __version__

    manifest = {
        "format": FORMAT, "version": FORMAT_VERSION,
        "generator": {"name": "pyarchinit-photogrammetry", "version": __version__},
        "created": date.today().isoformat(),
        "title": _scrub(str(name), roots), "description": _scrub(str(description or ""), roots),
        "languages": languages,
        "frame": frame, "crs": written_crs, "unit": "m",
        "people": bool(people),
        # the columns of the US form named also without records - a unit drawn with them carries them as attributes -
        # but for the names of people, which a unit without records never shows unless asked
        "fields": FIELDS | (site_records.COLUMN_TITLES if with_records else
                            {k: v for k, v in site_records.COLUMN_TITLES.items() if not _personal(k, people)}),
    }
    if paradata_build is not None:
        paradata_build.manifest(manifest)
    if with_records:
        groups = list(site_records.RECORD_FIELDS) + ([site_records.PEOPLE_GROUP] if people else [])
        manifest["record_groups"] = {gid: title for gid, title, _columns in groups}
    if page is not None:  # how many, never who: the names are on the page alone
        public = site_page.names_public(page)
        manifest["page"] = {"enabled": True, "people": len(public["people"]), "photos": public["photos"],
                            "contacts": public["contacts"]}
    manifest["chunks"] = entries
    if timeline:
        days: dict[str, list[str]] = {}
        for e in entries:
            days.setdefault(e["date"], []).append(e["id"])
        manifest["timeline"] = [{"date": d, "label": " · ".join(e["label"] for e in entries if e["id"] in ids),
                                 "chunks": ids} for d, ids in sorted(days.items())]
    progress(0.97, "viewer")
    _copy_viewer(folder, manifest["title"], languages[0], VIEWER_PAGE if page is not None else "index.html")
    size = _size(folder)
    for r in reduced:
        what = {"faces": "faces", "texture": "mm a pixel of the texture", "points": "points"}[r["what"]]
        why = {"budget": "the size budget", "tile": "the largest texture of a tile"}.get(
            r["why"], "what a browser takes")
        most = f", up to {r['worst']} in places" if "worst" in r else ""
        notes.append(f"{r['chunk']}: {r['product']} reduced from {r['from']} to {r['to']} {what}{most} ({why})")
    if budget and size > budget:
        notes.append(f"the site is {size / 1e6:.0f} MB, over the budget of {budget / 1e6:.0f} MB")
    manifest["build"] = {"budget": int(budget) if budget else None, "size": size,
                         "reduced": [{k: (scrub(str(v)) if k == "chunk" else v) for k, v in r.items()}
                                     for r in reduced],
                         "notes": [scrub(x) for x in notes]}
    path = folder / MANIFEST
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / BUILDING).unlink(missing_ok=True)
    if paradata_build is not None:  # last, after site.json: neither the size of the site nor its budget counts it
        report = paradata_build.report()
        for problem in report["problems"]:
            log.info("site paradata: %s", problem)
        (folder / REPORT).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    progress(1.0, f"site: {len(entries)} chunk(s) in {folder.name}")
    return path


def build_notes(manifest: str | os.PathLike) -> list[str]:
    """What the build of the site of ``manifest`` (its ``site.json``) reduced or could not keep to."""
    try:
        return list((json.loads(Path(manifest).read_text(encoding="utf-8")).get("build") or {}).get("notes") or [])
    except (OSError, ValueError):
        return []


# ------------------------------------------------------------------------------------------------ the local server
_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
          ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
          ".json": "application/json; charset=utf-8", ".geojson": "application/geo+json; charset=utf-8",
          ".tif": "image/tiff", ".tiff": "image/tiff", ".svg": "image/svg+xml", ".png": "image/png",
          ".jpg": "image/jpeg", ".webp": "image/webp", ".txt": "text/plain; charset=utf-8",
          ".md": "text/plain; charset=utf-8", ".glb": "model/gltf-binary", ".laz": "application/octet-stream",
          ".pdf": "application/pdf", ".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm",
          ".mov": "video/quicktime"}


def _byte_range(header: str, size: int) -> tuple[int, int] | None:
    """``(first, last)`` of a ``Range`` header of one range of bytes within ``size``; None when it cannot be met."""
    unit, _, spec = header.partition("=")
    if unit.strip().lower() != "bytes" or "," in spec:
        return None
    first, dash, last = spec.strip().partition("-")
    try:
        if not dash:
            return None
        if first == "":  # the last n bytes
            n = int(last)
            return (max(0, size - n), size - 1) if n > 0 and size > 0 else None
        start = int(first)
        end = min(int(last), size - 1) if last else size - 1
    except ValueError:
        return None
    return (start, end) if 0 <= start <= end < size else None


class _Handler(SimpleHTTPRequestHandler):
    """Files of the folder, with ``Range`` requests of one range (206, ``Content-Range``); no list of a folder.
    ``ranges`` False: as a host that ignores ``Range`` and answers with the whole file."""

    protocol_version = "HTTP/1.1"
    quiet = True
    ranges = True

    def guess_type(self, path):
        return _TYPES.get(Path(str(path)).suffix.lower()) or super().guess_type(path)

    def list_directory(self, path):
        self.send_error(HTTPStatus.NOT_FOUND, "File not found")
        return None

    def end_headers(self):
        if self.ranges:
            self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_head(self):
        self._left = None
        header = self.headers.get("Range")
        path = Path(self.translate_path(self.path))
        if not header or not self.ranges or not path.is_file():
            return super().send_head()
        size = path.stat().st_size
        span = _byte_range(header, size)
        if span is None:
            self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        try:
            f = open(path, "rb")
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        first, last = span
        f.seek(first)
        self._left = last - first + 1
        self.send_response(HTTPStatus.PARTIAL_CONTENT)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        self.send_header("Content-Length", str(self._left))
        self.send_header("Last-Modified", self.date_time_string(path.stat().st_mtime))
        self.end_headers()
        return f

    def copyfile(self, source, outputfile):
        left = getattr(self, "_left", None)
        if left is None:
            return super().copyfile(source, outputfile)
        while left > 0:
            block = source.read(min(left, 64 * 1024))
            if not block:
                break
            outputfile.write(block)
            left -= len(block)

    def log_message(self, format, *args):  # noqa: A002 - the name of the base class
        if not self.quiet:
            super().log_message(format, *args)


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        import sys

        if isinstance(sys.exc_info()[1], ConnectionError):
            return  # the browser dropped a download it no longer wants: nothing to report
        super().handle_error(request, client_address)


def server(folder: str | os.PathLike, host: str = "127.0.0.1", port: int = 0, quiet: bool = True,
           ranges: bool = True):
    """A static server of ``folder`` with range requests, bound to ``host`` (this computer alone by default) and
    ``port`` (0: a free one, read it from ``server_address``); not started: ``serve_forever()`` runs it,
    ``shutdown()`` and ``server_close()`` end it. ``ranges`` False: the whole file whatever is asked, to see the
    page as on a host without range requests."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"{folder} is not a folder")
    handler = type("SiteHandler", (_Handler,), {"quiet": quiet, "ranges": ranges})
    return _Server((host, port), partial(handler, directory=str(folder)))


class Preview:
    """A :func:`server` of ``folder`` running in a thread of its own, to look at a site from a program that goes on
    (the window's *Pubblica sul web*): :meth:`start` binds and serves, :meth:`stop` ends the thread and frees the
    port. Bound to this computer alone unless another host is asked for."""

    def __init__(self, folder: str | os.PathLike, host: str = "127.0.0.1", port: int = 0, ranges: bool = True):
        self.folder = Path(folder)
        self.host = host
        self.httpd = server(self.folder, host=host, port=port, ranges=ranges)
        self.thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return int(self.httpd.server_address[1])

    @property
    def url(self) -> str:
        local = self.host in ("127.0.0.1", "localhost", "::1")
        return f"http://{'127.0.0.1' if local else self.host}:{self.port}/"

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self) -> "Preview":
        if self.thread is None:
            self.thread = threading.Thread(target=self.httpd.serve_forever, name="ppg-site-preview", daemon=True)
            self.thread.start()
        return self

    def stop(self, timeout: float = 5.0) -> None:
        """The server ended, its socket closed and its thread joined; again: nothing."""
        if self.thread is not None:
            self.httpd.shutdown()
            self.thread.join(timeout)
            self.thread = None
        self.httpd.server_close()


# ------------------------------------------------------------------------------------------------ the site of a project
META_KEY = "web_site"  # ``document.meta[META_KEY]``: the site built last from the project (:func:`record_site`)
_DRAWN = ("quote", "lines", "points", "free")  # the drawings of the plan that go in ``drawings``


def chunk_products(chunk) -> list[str]:
    """The products of :data:`PRODUCTS` that ``chunk`` has now, in their order."""
    d = chunk.meta.get("drawings") or {}
    have = {"orthomosaic": _raster(chunk, "orthomosaic") is not None, "dem": _raster(chunk, "dem") is not None,
            "units": bool(d.get("units")), "drawings": any(d.get(k) for k in _DRAWN),
            "model": _model(chunk) is not None, "cloud": _cloud(chunk) is not None,
            "sections": bool(_section_entries(chunk)), "proxies": bool(site_volumes.present(chunk)),
            "looks": bool(site_reconstructions.present(chunk))}
    return [p for p in PRODUCTS if have[p]]


def _section_entries(chunk) -> list[dict]:
    from .site_sections import entries

    return entries(chunk)


def _file_state(path: Path | None) -> list | None:
    try:
        return [path.name, int(path.stat().st_mtime_ns)] if path is not None else None
    except OSError:
        return None


def _drawn_state(chunk, keys) -> str:
    import hashlib

    d = chunk.meta.get("drawings") or {}
    text = json.dumps([d.get(k) for k in keys], sort_keys=True, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def product_state(chunk, product: str):
    """What tells ``product`` of ``chunk`` from the same product built again or changed later: the name and the time
    of change of its files (a raster, the cloud; the model with its texture pages; the orthophotos of the sections;
    the PLY of each volume, with a digest of their entries), a digest of the records (units, drawings, the sections
    and their drawings)."""
    if product in ("orthomosaic", "dem"):
        return _file_state(_raster(chunk, product))
    if product.startswith(RASTER_PREFIX):
        from .site_rasters import source_state

        return source_state(chunk, product[len(RASTER_PREFIX):])
    if product == "cloud":
        return _file_state(_cloud(chunk))
    if product == "sections":
        from ..engine.elevation import elevation_paths

        import hashlib

        found = _section_entries(chunk)
        digest = hashlib.sha1(json.dumps(found, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        return [_drawn_state(chunk, ("frames",)), digest] + [_file_state(elevation_paths(chunk, e)[0]) for e in found]
    if product == "model":
        from ..engine.texturing import texture_pages

        model = _model(chunk)
        return None if model is None else [_file_state(model)] + [_file_state(Path(p)) for p in texture_pages(chunk)]
    if product == "proxies":
        import hashlib

        found = site_volumes.entries(chunk)
        bare = [{k: v for k, v in e.items() if k != "ppg_id"} for e in found]
        digest = hashlib.sha1(json.dumps(bare, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        return [digest] + [_file_state(site_volumes.path(chunk, e)) for e in found]
    if product == "looks":
        return site_reconstructions.state(chunk)
    return _drawn_state(chunk, ("units",) if product == "units" else _DRAWN)


def site_sources(document, chunks=None, products=None, rasters=None) -> dict:
    """The state of what a site of ``chunks`` with ``products`` and ``rasters`` (as :func:`export_site` takes them)
    is made of, chunk by chunk (by key): the transform of the chunk and :func:`product_state` of each of its products
    that goes in (a raster as ``raster:<name>``)."""
    from .site_rasters import candidates

    products = tuple(DEFAULT_PRODUCTS if products is None else ([products] if isinstance(products, str)
                                                                 else products))
    wanted = [rasters] if isinstance(rasters, str) else list(rasters or [])
    out = {}
    for ch in _chunks(document, chunks):
        had = [p for p in chunk_products(ch) if p in products]
        if wanted:
            names = {}
            for c in candidates(ch):
                names.setdefault(c["name"], c["name"])
                names.setdefault(c["id"], c["name"])
            had += [RASTER_PREFIX + names[n] for n in dict.fromkeys(wanted) if n in names]
        if not had:
            continue
        out[str(ch.key)] = {"label": str(ch.label), "placed": np.asarray(ch.transform, float).tolist(),
                            "products": {p: product_state(ch, p) for p in had}}
    return out


def page_state(document, chunks) -> list | None:
    """What tells the page that presents the site (``document.meta["site_page"]``) from the same one changed later: a
    digest of its content, the names and the times of change of its images. ``chunks``: the keys of those in the site
    (:func:`site_sources` has them); only their surveys count, each with the date the page shows, the one typed
    or that of the chunk. None without one, or not enabled."""
    import hashlib

    from . import site_page

    page = site_page.normalise((document.meta or {}).get(site_page.KEY))
    if not page["enabled"]:
        return None
    names = [page["hero"], page["logo"], *page["cards"].values(), *(p["photo"] for p in page["people"]),
             *(x["image"] for x in page["logos"])]
    folder = site_page.image_folder(document)
    wanted = {str(k) for k in chunks}
    shown = {}
    for ch in document.chunks:
        if str(ch.key) in wanted:
            line = page["surveys"].get(str(ch.key), {})
            shown[str(ch.key)] = {**line, "date": site_page.shown_date(line, chunk_date(ch))}
    page["surveys"] = shown
    digest = hashlib.sha1(json.dumps(page, sort_keys=True).encode("utf-8")).hexdigest()
    return [digest] + [_file_state(folder / n) for n in names if n]


def _stored_folder(document, folder: Path) -> str:
    """``folder`` relative to the folder of the project (posix) when it lies in it - the project and its site move
    together -, else absolute."""
    folder = Path(folder).resolve()
    if document.path is not None:
        try:
            return folder.relative_to(Path(document.path).resolve().parent).as_posix()
        except ValueError:
            pass
    return str(folder)


def record_site(document, manifest: str | os.PathLike, options: dict, sources: dict,
                page: list | None = None) -> dict:
    """The site just built (``manifest``, its ``site.json``) kept with the project in ``document.meta``: its folder
    (:func:`_stored_folder`), the ``options`` it was built with, when, its size, the chunks and the products it holds
    and their ``sources`` (:func:`site_sources`, taken before the build); ``page``: the state of the page that presents
    it (:func:`page_state` of the chunks of ``sources``, taken before the build too), when it has one. Returned."""
    from datetime import datetime

    folder = Path(manifest).parent
    try:
        data = json.loads(Path(manifest).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    record = {"folder": _stored_folder(document, folder), "options": dict(options),
              "when": datetime.now().isoformat(timespec="seconds"), "size": site_size(folder),
              "frame": data.get("frame", options.get("frame")), "sources": sources}
    if page is not None:
        record["page"] = page
    prior = document.meta.get(META_KEY)
    if isinstance(prior, dict) and isinstance(prior.get("published"), dict):
        record["published"] = prior["published"]  # where it was published (:mod:`.site_publish`): kept
    document.meta[META_KEY] = record
    return record


def site_size(folder: str | os.PathLike) -> int:
    """The bytes of the files of a site folder that are published (:func:`.site_publish.site_files`): the hidden
    ones (the report of the paradata, the record of the publications) not counted."""
    from .site_publish import site_files

    return sum(e.size for e in site_files(folder))


def site_record(document) -> dict | None:
    """The site built last from the project (:func:`record_site`), None without one."""
    record = document.meta.get(META_KEY)
    return record if isinstance(record, dict) and record.get("folder") else None


def site_folder(document, record: dict) -> Path:
    """The folder of ``record``: a relative one is read against the folder of the project."""
    folder = Path(str(record.get("folder")))
    if not folder.is_absolute() and document.path is not None:
        folder = Path(document.path).parent / folder
    return folder


def site_stale(document, record: dict) -> list[str]:
    """What changed since the site of ``record`` was built, as ``"<chunk>: <product>"`` (or the chunk alone when it
    was removed or placed elsewhere): a product built again, changed or removed; ``"page"``: the page that presents
    it, changed (the date of a chunk it shows too), switched on or off. Empty: the site is current."""
    from ..core.stamps import same_transform

    chunks = {str(c.key): c for c in document.chunks}
    out = []
    for key, src in (record.get("sources") or {}).items():
        ch = chunks.get(str(key))
        label = str(ch.label if ch is not None else src.get("label", key))
        placed = src.get("placed")
        if ch is None or placed is None or not same_transform(placed, ch.transform):
            out.append(label)
            continue
        for product, state in (src.get("products") or {}).items():
            if json.loads(json.dumps(product_state(ch, product))) != state:
                out.append(f"{label}: raster {product[len(RASTER_PREFIX):]}" if product.startswith(RASTER_PREFIX)
                           else f"{label}: {product}")
    if json.loads(json.dumps(page_state(document, record.get("sources") or ()))) != record.get("page"):
        out.append("page")
    return out


__all__ = ["export_site", "build_notes", "chunk_date", "server", "Preview", "folder_kind", "chunk_products",
           "site_sources", "page_state", "page_clash", "build_leftovers", "preview_page", "survey_names", "record_site",
           "site_record", "site_folder", "site_stale", "site_size", "FRAMES", "PRODUCTS", "DEFAULT_PRODUCTS",
           "BUDGET_MB", "LANGUAGES", "MANIFEST", "FORMAT", "FORMAT_VERSION", "META_KEY"]
