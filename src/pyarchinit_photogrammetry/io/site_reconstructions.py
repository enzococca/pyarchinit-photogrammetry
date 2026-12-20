"""The looks of the reconstructive hypotheses for the published web site.

A hypothesis (a virtual unit, :func:`..archaeo.proxies.is_virtual`) is a translucent volume on the site. blender-em
may give it a look too: ``entry["look"]`` of its entry of ``chunk.meta["proxies"]`` (:func:`look_of`) names a glTF
binary (the hypothesis as it looks in Blender, Y up as glTF has it, its positions relative to the world point
``origin``: float32 cannot hold true coordinates) and an image seen from above for the plan, with its world bounds,
both under the chunk's ``proxies/`` folder. The volume stays the measured truth; the look is a picture of it.

In a site (product ``looks`` of :func:`.site.export_site`, with the volumes: :data:`NEED_VOLUMES` without them)
:func:`check` decides which looks go - under the caps of a phone (:data:`LOOK_SIDE`, :data:`.site_volumes.VOLUME_FACES`
faces, :data:`CHUNK_LOOK_BYTES` a chunk, :data:`LOOK_PIXELS` for all the chunks together), on their volume - before the volumes
are written (only those get
``"look": true`` in ``proxies.json``), and :func:`write` writes them: ``data/[<n>/]looks/<k>.glb`` and
``looks/<k>.png`` (``k`` sequential) and ``looks.json``. Every look is cleaned (:func:`repack_glb`): no ``extras``,
no names, no generator or copyright, its images re-encoded without their metadata; no path, no id, no ``sito``.
"""
from __future__ import annotations

import io
import json
import math
import struct
from pathlib import Path, PurePosixPath

import numpy as np

LOOK_SIDE = 4096  # the side of a texture of a look and of its plan image, at most (never enlarged)
LOOK_PIXELS = 32_000_000  # of the textures of all the looks of a site together: 170 MB on a graphics card
CHUNK_LOOK_BYTES = 60 * 2**20  # the looks of a chunk together, GLB and plan image, at most
LOOK_VERSION = 1
GROW = 0.1  # the box of a volume grown by this part of its size on every side: a look must meet it
NEED_VOLUMES = "looks need the unit volumes"
QUALITY = 85  # of a texture re-encoded as JPEG
MAX_POSITION = 100_000.0  # metres: a GLB position farther from its origin is a true coordinate float32 cannot hold
GENERATOR = "pyarchinit-photogrammetry"  # the one ``asset.generator`` a published look carries
# the extensions of glTF a published look keeps: what the vendored GLTFLoader of the viewer renders by itself, with
# no decoder and nothing in them that can name a person or a path. Every other (KHR_xmp_json_ld: authors; vendor
# extensions: anything; Draco, meshopt, basisu, WebP: decoders the site does not carry) is dropped at every depth
EXTENSIONS = frozenset({"KHR_materials_unlit", "KHR_texture_transform", "KHR_mesh_quantization",
                        "KHR_materials_emissive_strength"})

_JSON, _BIN = 0x4E4F534A, 0x004E4942
_IMAGE_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG"}


# ------------------------------------------------------------------------------------------------ the look of an entry
def _folder(chunk) -> Path:
    return Path(chunk.data_dir) / "proxies"


def _inside(folder: Path, value) -> Path | None:
    """``value`` (a path relative to ``folder``, as blender-em writes it) when it stays inside ``folder`` and the
    file is there; None otherwise."""
    if not isinstance(value, str) or not value.strip():
        return None
    rel = PurePosixPath(value.replace("\\", "/"))
    if rel.is_absolute() or ".." in rel.parts or (rel.parts and rel.parts[0].endswith(":")):
        return None
    path = folder.joinpath(*rel.parts)
    try:
        path.resolve().relative_to(folder.resolve())
    except (OSError, ValueError):
        return None
    return path if path.is_file() else None


def _numbers(value, n: int) -> list[float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != n:
        return None
    try:
        out = [float(v) for v in value]
    except (TypeError, ValueError):
        return None
    return out if all(math.isfinite(v) for v in out) else None


def look_of(chunk, entry: dict) -> dict | None:
    """The look of ``entry`` (an entry of ``chunk.meta["proxies"]``) when it is a valid one, else None:
    ``{"model": Path, "plan": Path, "plan_bounds": [xmin, ymin, xmax, ymax], "origin": [x, y, z], "epoch"}``.

    Valid: ``entry["look"]`` a dict with ``version`` 1, ``model`` (the GLB) and ``plan`` (the image) relative to the
    chunk's ``proxies/`` folder, inside it, the files there, ``plan_bounds`` four numbers with a positive width and
    height; ``origin`` (the world point the positions of the GLB are relative to) three numbers, zeros when absent."""
    look = entry.get("look") if isinstance(entry, dict) else None
    if not isinstance(look, dict) or look.get("version") != LOOK_VERSION or isinstance(look.get("version"), bool):
        return None
    folder = _folder(chunk)
    model, plan = _inside(folder, look.get("model")), _inside(folder, look.get("plan"))
    bounds = _numbers(look.get("plan_bounds"), 4)
    origin = [0.0, 0.0, 0.0] if look.get("origin") is None else _numbers(look.get("origin"), 3)
    if model is None or plan is None or bounds is None or origin is None:
        return None
    if not (bounds[2] > bounds[0] and bounds[3] > bounds[1]):
        return None
    return {"model": model, "plan": plan, "plan_bounds": bounds, "origin": origin, "epoch": look.get("epoch")}


def present(chunk) -> list[dict]:
    """The entries of the volumes of ``chunk`` (:func:`.site_volumes.entries`) with a valid look (:func:`look_of`)."""
    from . import site_volumes

    return [e for e in site_volumes.entries(chunk) if look_of(chunk, e) is not None]


def state(chunk) -> list:
    """What tells the looks of ``chunk`` from the same looks made again (:func:`.site.product_state`): a digest of
    the looks of the entries and the name and time of change of each GLB and image."""
    import hashlib

    from .site import _file_state

    found = present(chunk)
    digest = hashlib.sha1(json.dumps([e.get("look") for e in found], sort_keys=True,
                                     default=str).encode("utf-8")).hexdigest()
    out: list = [digest]
    for e in found:
        look = look_of(chunk, e)
        out += [_file_state(look["model"]), _file_state(look["plan"])]
    return out


# ------------------------------------------------------------------------------------------------ the GLB
def _chunks(data: bytes) -> tuple[dict, bytes]:
    """The JSON and the binary chunk of a GLB; ``ValueError`` when it is not one."""
    if len(data) < 20:
        raise ValueError("not a glTF binary")
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or length > len(data):
        raise ValueError("not a glTF 2.0 binary")
    gltf, blob, at = None, b"", 12
    while at + 8 <= length:
        size, kind = struct.unpack_from("<II", data, at)
        body = data[at + 8:at + 8 + size]
        if len(body) != size:
            raise ValueError("a chunk of the glTF binary is cut short")
        if kind == _JSON and gltf is None:
            try:
                gltf = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as e:
                raise ValueError("the JSON of the glTF binary is not readable") from e
        elif kind == _BIN and not blob:
            blob = body
        at += 8 + size + (-size % 4)
    if not isinstance(gltf, dict):
        raise ValueError("a glTF binary without its JSON")
    return gltf, blob


def _pack(gltf: dict, blob: bytes) -> bytes:
    text = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    blob += b"\0" * (-len(blob) % 4)
    out = [struct.pack("<II", len(text), _JSON), text]
    if blob:
        out += [struct.pack("<II", len(blob), _BIN), blob]
    body = b"".join(out)
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


def _strip(value, names: bool = True):
    """``value`` (the JSON of a glTF) without any ``extras``, any ``name`` (``names``) and any extension but those of
    :data:`EXTENSIONS`, at every depth; inside a kept extension the names stay (``extras`` never do)."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k == "extras" or (names and k == "name") or k in ("extensionsUsed", "extensionsRequired"):
                continue
            if k == "extensions":
                if not isinstance(v, dict):
                    continue
                kept = {e: _strip(x, names=False) for e, x in v.items() if e in EXTENSIONS}
                if kept:
                    out[k] = kept
                continue
            out[k] = _strip(v, names)
        return out
    if isinstance(value, list):
        return [_strip(v, names) for v in value]
    return value


def _used(value, found: set) -> set:
    """The extensions named in the ``extensions`` objects of ``value``, at every depth."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "extensions" and isinstance(v, dict):
                found.update(v)
            _used(v, found)
    elif isinstance(value, list):
        for v in value:
            _used(v, found)
    return found


def _image_side(data: bytes) -> tuple[int, int]:
    from PIL import Image

    with Image.open(io.BytesIO(data)) as im:
        return im.size


def clean_image(data: bytes, kind: str, side: int | None = None) -> bytes:
    """The image ``data`` re-encoded as ``kind`` (``"JPEG"``, quality :data:`QUALITY`, or ``"PNG"``, its
    transparency kept) from its pixels alone: no EXIF, XMP, ICC profile, text or any other metadata; colours to 8
    bits a sample; never turned (the UV coordinates and the bounds of the plan point at its parts), made smaller only to
    ``side`` pixels a side when given. ``ValueError`` when Pillow cannot read it or a side is over :data:`LOOK_SIDE`."""
    import warnings

    from PIL import Image

    from .site_media import _eight_bit, _to_srgb

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as im:
                if max(im.size) > LOOK_SIDE:
                    raise ValueError(f"an image of {max(im.size)} px, over {LOOK_SIDE}")
                im.load()
                icc = im.info.get("icc_profile")
                alpha = kind == "PNG" and (im.mode in ("RGBA", "LA", "PA")
                                           or (im.mode == "P" and "transparency" in im.info))
                im = _eight_bit(im)
                if im.mode == "P":
                    im = im.convert("RGBA" if alpha else "RGB")
                im = _to_srgb(im, icc, alpha)
                im = im.convert("RGBA" if alpha else "RGB")
                if side and max(im.size) > side:
                    f = side / max(im.size)
                    im = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
                clean = Image.frombytes(im.mode, im.size, im.tobytes())
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001 - whatever Pillow raises on a broken file
        raise ValueError("an image that cannot be read") from e
    out = io.BytesIO()
    if kind == "PNG":
        clean.save(out, "PNG", optimize=True)
    else:
        clean.save(out, "JPEG", quality=QUALITY, optimize=True)
    return out.getvalue()


def repack_glb(data: bytes, translation, name: str, side: int | None = None) -> bytes:
    """The glTF binary ``data`` cleaned and placed: every ``extras``, every ``name`` and every extension but those of
    :data:`EXTENSIONS` dropped (``extensionsUsed`` rebuilt), ``asset`` reduced to ``{"version": "2.0", "generator":
    GENERATOR}``, its images (JPEG or PNG) re-encoded without their metadata (:func:`clean_image`), the
    binary chunk rebuilt from the buffer views (4-byte aligned), and one new root node named ``name`` with
    ``translation`` (Y up) holding the roots of its scene, the one scene left. ``side``: its images made smaller to at
    most this many pixels a side.

    ``ValueError`` when it is not a glTF 2.0 binary, names a file outside itself (``uri``), needs an extension
    other than :data:`EXTENSIONS` (``extensionsRequired``: a site carries no decoder), has an image of another type or over :data:`LOOK_SIDE`."""
    gltf, blob = _chunks(data)
    for kind in ("buffers", "images"):
        if any(isinstance(x, dict) and "uri" in x for x in gltf.get(kind) or []):
            raise ValueError("a glTF that names files outside itself")
    if set(gltf.get("extensionsRequired") or ()) - EXTENSIONS:
        raise ValueError("a glTF that needs extensions the site cannot read")
    buffers = gltf.get("buffers") or []
    if len(buffers) > 1:
        raise ValueError("a glTF binary with several buffers")
    views = gltf.get("bufferViews") or []
    images = {}  # bufferView -> the image re-encoded
    for image in gltf.get("images") or []:
        if not isinstance(image, dict) or "bufferView" not in image:
            raise ValueError("an image without its data")
        kind = _IMAGE_TYPES.get(image.get("mimeType"))
        if kind is None:
            raise ValueError("an image neither JPEG nor PNG")
        v = views[image["bufferView"]]
        start = int(v.get("byteOffset", 0))
        images[image["bufferView"]] = clean_image(blob[start:start + int(v["byteLength"])], kind, side)
    new_blob = bytearray()
    new_views = []
    for n, v in enumerate(views):
        if int(v.get("buffer", 0)) != 0:
            raise ValueError("a buffer view outside the binary chunk")
        start, size = int(v.get("byteOffset", 0)), int(v["byteLength"])
        part = images[n] if n in images else blob[start:start + size]
        if len(part) != size and n not in images:
            raise ValueError("a buffer view past the binary chunk")
        new_blob += b"\0" * (-len(new_blob) % 4)
        nv = _strip({k: x for k, x in v.items() if k != "byteOffset"})
        nv.update(buffer=0, byteOffset=len(new_blob), byteLength=len(part))
        if n in images:
            nv.pop("byteStride", None)
        new_views.append(nv)
        new_blob += part
    out = _strip(gltf)
    out["asset"] = {"version": "2.0", "generator": GENERATOR}
    used = sorted(_used(out, set()))
    if used:
        out["extensionsUsed"] = used
        required = sorted(set(gltf.get("extensionsRequired") or ()) & set(used))
        if required:
            out["extensionsRequired"] = required
    if new_views:
        out["bufferViews"] = new_views
        out["buffers"] = [{"byteLength": len(new_blob)}]
    else:
        out.pop("buffers", None)
    scenes = out.get("scenes") or []
    which = out.get("scene", 0)
    roots = list((scenes[which] if 0 <= which < len(scenes) else {}).get("nodes") or [])
    if not roots and not scenes:  # no scene: the nodes no other node holds
        held = {c for node in out.get("nodes") or [] for c in node.get("children") or []}
        roots = [i for i in range(len(out.get("nodes") or [])) if i not in held]
    nodes = out.setdefault("nodes", [])
    root = {"name": str(name), "translation": [float(t) for t in translation]}
    if roots:
        root["children"] = roots
    nodes.append(root)
    out["scenes"], out["scene"] = [{"nodes": [len(nodes) - 1]}], 0
    return _pack(out, bytes(new_blob))


def _place(glb: bytes, translation, name: str) -> bytes:
    """A GLB of :func:`repack_glb` with its root node named ``name`` and moved by ``translation`` (Y up)."""
    gltf, blob = _chunks(glb)
    root = gltf["nodes"][gltf["scenes"][0]["nodes"][0]]
    root["name"], root["translation"] = str(name), [round(float(t), 6) for t in translation]
    return _pack(gltf, blob)


# ------------------------------------------------------------------------------------------------ which looks go
def _texture_side(data: bytes) -> int:
    """The longest side of the images of the GLB ``data`` (0 without any)."""
    gltf, blob = _chunks(data)
    views = gltf.get("bufferViews") or []
    side = 0
    for image in gltf.get("images") or []:
        if not isinstance(image, dict) or "bufferView" not in image:
            continue
        v = views[image["bufferView"]]
        start = int(v.get("byteOffset", 0))
        side = max(side, *_image_side(blob[start:start + int(v["byteLength"])]))
    return side


def _texture_pixels(data: bytes) -> int:
    """The pixels of the images of the GLB ``data`` together."""
    gltf, blob = _chunks(data)
    total = 0
    for image in gltf.get("images") or []:
        v = gltf["bufferViews"][image["bufferView"]]
        w, h = _image_side(blob[int(v.get("byteOffset", 0)):int(v.get("byteOffset", 0)) + int(v["byteLength"])])
        total += w * h
    return total


def pixels(checked: list[dict]) -> int:
    """The pixels of the textures of the looks ``checked`` (:func:`check`) together."""
    return sum(_texture_pixels(x["glb"]) for x in checked)


def _within(chunk, out: list[dict], most: int, notes: list[str], scrub) -> None:
    """The textures of the looks ``out`` made smaller, the largest halved first, until together they have at most
    ``most``: a tablet keeps them all in the memory of its graphics card."""
    from .site_volumes import _name

    sizes = [_texture_pixels(x["glb"]) for x in out]
    halved: dict[int, tuple[int, int]] = {}
    while sum(sizes) > most:
        k = int(np.argmax(sizes))
        side = _texture_side(out[k]["glb"])
        if side < 256:  # many small ones: nothing more to take
            break
        # from the file of the look, not from the one halved before: one JPEG more, not two
        source = out[k]["look"]["model"].read_bytes()
        out[k]["glb"] = repack_glb(source, (0.0, 0.0, 0.0), "look", side // 2)
        sizes[k] = _texture_pixels(out[k]["glb"])
        halved[k] = (halved.get(k, (side, 0))[0], side // 2)
    for k, (before, after) in halved.items():
        name = scrub(_name(out[k]["entry"])) if scrub is not None else _name(out[k]["entry"])
        notes.append(f"{chunk.label}: texture of the look of {name} reduced from {before} to {after} pixels a side (the "
                     "graphics memory of a tablet)")


def _look_mesh(data: bytes, origin):
    """``(mesh, reach)``: the look as one mesh in world coordinates (Z up), its positions (Y up, as glTF) plus
    ``origin``; ``reach``: the largest position of the GLB itself, in absolute value."""
    import trimesh

    scene = trimesh.load(io.BytesIO(data), file_type="glb", process=False)
    if isinstance(scene, trimesh.Scene):  # the nodes' transforms applied
        scene = scene.to_geometry() if hasattr(scene, "to_geometry") else scene.dump(concatenate=True)
    mesh = scene
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        raise ValueError("a look without faces")
    v = np.asarray(mesh.vertices, float)
    world = np.column_stack([v[:, 0], -v[:, 2], v[:, 1]]) + np.asarray(origin, float)
    return trimesh.Trimesh(world, np.asarray(mesh.faces), process=False), float(np.abs(v).max())


def _meets(lo, hi, box_lo, box_hi) -> bool:
    """Whether the box ``lo``-``hi`` meets the box ``box_lo``-``box_hi`` grown by :data:`GROW` of its size."""
    box_lo, box_hi = np.asarray(box_lo, float), np.asarray(box_hi, float)
    grow = (box_hi - box_lo) * GROW
    return bool(np.all(np.asarray(lo, float) <= box_hi + grow) and np.all(np.asarray(hi, float) >= box_lo - grow))


def check(chunk, kept, notes: list[str], scrub=None, most: int | None = None) -> list[dict]:
    """Which looks of the volumes ``kept`` (``[(entry, mesh), ...]``, :func:`.site_volumes.prepare`) of ``chunk``
    go on the site, decided before anything is written: ``[{"entry", "look", "glb", "png", "mesh"}]`` (``look``:
    :func:`look_of`; ``glb`` and ``png``: the files cleaned, :func:`repack_glb` and :func:`clean_image`; ``mesh``:
    the volume's), in the order of ``kept``.

    A hypothesis with a valid look goes when the look has at most :data:`.site_volumes.VOLUME_FACES` faces and its
    textures at most :data:`LOOK_SIDE` px a side, it meets the box of its volume grown by 10 % (in 3D, and its plan
    bounds in plan), its plan image is at most :data:`LOOK_SIDE` px a side, each file under the limit of a Pages
    file, and the looks before it leave room in :data:`CHUNK_LOOK_BYTES`. Textures over ``most`` pixels together
    (default :data:`LOOK_PIXELS`, the share of the chunk) are made smaller (a note says which). Any other is left out
    with a note in ``notes`` (named by ``scrub`` of its name, as the volumes are) and its volume keeps no ``look``: the translucent
    volume on the site, as without a look. A look whose GLB has positions over :data:`MAX_POSITION` m is refused
    too: true coordinates in float32 (its ``origin`` missing). A look that fails in any other way is left out
    with its reason; the build goes on."""
    from ..archaeo.proxies import is_virtual
    from .site_publish import PAGES_FILE_BYTES
    from .site_volumes import VOLUME_FACES, _name

    out: list[dict] = []
    total = 0
    for entry, mesh in kept:
        if not isinstance(entry, dict) or entry.get("look") is None:
            continue
        name = scrub(_name(entry)) if scrub is not None else _name(entry)

        def leave(why, name=name):
            notes.append(f"{chunk.label}: look left out of {name} ({why})")

        look = look_of(chunk, entry)
        if look is None:
            leave("malformed, or its files are missing")
            continue
        if not is_virtual(entry):
            leave("not a reconstructive hypothesis")
            continue
        try:
            data = look["model"].read_bytes()
            png = look["plan"].read_bytes()
        except OSError:
            leave("its files cannot be read")
            continue
        try:
            side = _texture_side(data)
            body, reach = _look_mesh(data, look["origin"])
        except Exception:  # noqa: BLE001 - any broken file leaves the look out, never the site
            leave("its model cannot be read")
            continue
        if not reach <= MAX_POSITION:
            leave("coordinates too large: give an origin")
            continue
        if len(body.faces) > VOLUME_FACES:
            leave(f"{len(body.faces)} faces, over {VOLUME_FACES}")
            continue
        if side > LOOK_SIDE:
            leave(f"a texture of {side} px, over {LOOK_SIDE}")
            continue
        lo, hi = mesh.bounds
        b = look["plan_bounds"]
        if not _meets(body.bounds[0], body.bounds[1], lo, hi) or not _meets(b[:2], b[2:], lo[:2], hi[:2]):
            leave("away from its volume")
            continue
        try:
            plan_side = max(_image_side(png))
        except Exception:  # noqa: BLE001 - whatever Pillow raises on a broken file
            leave("its plan image cannot be read")
            continue
        if plan_side > LOOK_SIDE:
            leave(f"a plan image of {plan_side} px, over {LOOK_SIDE}")
            continue
        try:
            glb = repack_glb(data, (0.0, 0.0, 0.0), "look")
            png = clean_image(png, "PNG")
        except ValueError as e:
            leave(str(e))
            continue
        except Exception:  # noqa: BLE001 - a malformed GLB (a view without its length, an index out of range)
            leave("its model cannot be read")
            continue
        if max(len(glb), len(png)) > PAGES_FILE_BYTES:
            leave(f"a file over {PAGES_FILE_BYTES // 2**20} MiB")
            continue
        if total + len(glb) + len(png) > CHUNK_LOOK_BYTES:
            leave(f"the looks of a chunk over {CHUNK_LOOK_BYTES / 2**20:.0f} MiB")
            continue
        total += len(glb) + len(png)
        out.append({"entry": entry, "look": look, "glb": glb, "png": png, "mesh": mesh})
    _within(chunk, out, LOOK_PIXELS if most is None else most, notes, scrub)
    return out


# ------------------------------------------------------------------------------------------------ the files of the site
def _footprint(entry: dict, mesh, polygons, shift):
    """The plan of a look in the frame of the site (shapely): the unit polygon of the same type and number (and
    area when both have one; a unit drawn in pieces, their union), else the outline of the volume ``mesh`` in plan
    (the union of its faces seen from above, simplified to 1 cm). None when that is empty (a volume with no extent in
    plan): the look has no ``footprint`` then."""
    from shapely import affinity
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    from .site_records import _type, unit_text

    number, kind, where = unit_text(entry.get("us")), _type(entry.get("tipo")), unit_text(entry.get("area"))
    same = [p.geometry for p in polygons or []
            if number and unit_text(getattr(p, "us", None)) == number and _type(getattr(p, "tipo", None)) == kind
            and (not where or not unit_text(getattr(p, "area", None)) or unit_text(p.area) == where)]
    if same:
        shape = unary_union(same)
    else:
        tri = np.asarray(mesh.triangles)[:, :, :2]
        e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        flat = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) > 1e-12
        shape = unary_union([Polygon(t) for t in tri[flat]]).buffer(0).simplify(0.01)
    if shape.is_empty or not shape.area > 0:
        return None
    return affinity.translate(shape, -shift.dx, -shift.dy)


def _rounded(geometry, digits: int):
    from shapely.geometry import mapping

    def r(value):
        if isinstance(value, (list, tuple)) and value and isinstance(value[0], (int, float)):
            return [round(float(x), digits) for x in value[:2]]
        return [r(v) for v in value]

    g = mapping(geometry)
    return {"type": g["type"], "coordinates": r(g["coordinates"])}


def write(checked, keys, volumes_json, data, rel: str, shift, origin, polygons, notes: list[str]) -> dict | None:
    """Write the looks ``checked`` (:func:`check`: only those, nothing is decided here) in ``data`` and return their
    layer of ``site.json``; None without any.

    ``keys``: ``{id(entry): key}``, the key of the volume of each (as in ``proxies.json``); ``volumes_json``: what
    :func:`.site_volumes.write` wrote in ``proxies.json`` (the ``group`` and ``record`` of each volume); ``shift``:
    the local frame of the site; ``origin``: the ``origin`` of the volumes' layer (the frame ``"crs"``), None in a
    local frame; ``polygons``: the unit polygons of the chunk (:func:`.site_records.chunk_polygons`).

    Files ``looks/<k>.glb`` (the cleaned GLB, its root node named by the key of its volume and moved from the
    ``origin`` of the look to the frame of the volumes) and ``looks/<k>.png``, ``k`` from 1; ``looks.json``:
    ``{"looks": [{"key", "model", "plan", "bounds", "footprint", "group", "record"}]}`` (no ``footprint`` when the
    volume has no extent in plan), ``bounds`` (of the plan
    image) and ``footprint`` (a GeoJSON geometry) in the frame of the site."""
    from .site import DECIMALS, TITLES

    if not checked:
        return None
    by_key = {v.get("key"): v for v in (volumes_json or {}).get("volumes") or []}
    base = np.asarray(origin if origin is not None else (shift.dx, shift.dy, shift.dz), float)
    folder = Path(data) / "looks"
    folder.mkdir(parents=True, exist_ok=True)
    looks = []
    for k, item in enumerate(checked, 1):
        entry, look = item["entry"], item["look"]
        key = keys[id(entry)]
        d = np.asarray(look["origin"], float) - base
        (folder / f"{k}.glb").write_bytes(_place(item["glb"], (d[0], d[2], -d[1]), key))
        (folder / f"{k}.png").write_bytes(item["png"])
        b = look["plan_bounds"]
        volume = by_key.get(key) or {}
        one = {"key": key, "model": f"{rel}/looks/{k}.glb", "plan": f"{rel}/looks/{k}.png",
               "bounds": [round(b[0] - shift.dx, DECIMALS), round(b[1] - shift.dy, DECIMALS),
                          round(b[2] - shift.dx, DECIMALS), round(b[3] - shift.dy, DECIMALS)]}
        shape = _footprint(entry, item["mesh"], polygons, shift)
        if shape is not None:
            one["footprint"] = _rounded(shape, DECIMALS)
        one.update(group=volume.get("group"), record=volume.get("record"))
        looks.append(one)
    (Path(data) / "looks.json").write_text(json.dumps({"looks": looks}, ensure_ascii=False, separators=(",", ":")),
                                           encoding="utf-8")
    layer = {"id": "looks", "type": "looks", "url": f"{rel}/looks.json", "title": TITLES["looks"],
             "visible": False, "count": len(looks)}
    if origin is not None:
        layer["origin"] = [float(v) for v in origin]
    return layer


__all__ = ["LOOK_SIDE", "CHUNK_LOOK_BYTES", "LOOK_PIXELS", "NEED_VOLUMES", "look_of", "present", "state", "repack_glb",
           "clean_image", "check", "pixels", "write"]
