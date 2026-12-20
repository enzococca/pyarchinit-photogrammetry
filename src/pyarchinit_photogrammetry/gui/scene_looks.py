"""The looks of the reconstructive hypotheses in the 3D view (view ``proxies_looks``).

Every entry of ``chunk.meta["proxies"]`` is drawn: with its look (:func:`..io.site_reconstructions.look_of`, the GLB
that blender-em baked) when it has a valid one, else as its volume in a plain colour (an excavated unit in its
:data:`.scene.PROXY_COLORS`, a hypothesis in :data:`.scene.VIRTUAL_RGB`). One texture atlas carries everything: the
base-colour image of each look in a square cell of a grid (at most :data:`..io.site_reconstructions.LOOK_SIDE` px,
never under :data:`MIN_CELL`) and one cell per plain colour, so the single-texture path of both renderers draws the
scene unchanged. The atlas is kept as ``proxies/looks_display.jpg`` beside the looks, with a digest of what it is
made of (``looks_display.json``): it is made again only when the looks or the colours change.

A look that cannot be shown (a broken GLB, no faces, no image nor colour) falls back to its volume in blue with one
note; when the atlas has no room left, the extra looks fall back too, with one note for them all.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import numpy as np

from ..engine.texturing import PAGE_SIZE
from ..io.site_reconstructions import LOOK_SIDE
from .i18n import tr

ATLAS = "looks_display.jpg"
MIN_CELL = 64  # px: a cell of the atlas is never smaller (more looks: the extra ones in blue)
QUALITY = 90
_VERSION = 1  # of the layout of the atlas: a change makes every cached atlas stale


class _Piece:
    """Triangles of the scene: their corners (F, 3, 3) in world coordinates and either a picture with the UVs of the
    corners (F, 3, 2) in it (OpenGL convention) or a plain colour."""

    def __init__(self, corners, uv=None, image=None, colour=None, key=None):
        self.corners, self.uv, self.image, self.colour, self.key = corners, uv, image, colour, key


def _volume(chunk, entry: dict) -> np.ndarray | None:
    """The corners (F, 3, 3) of the volume of ``entry`` in world coordinates, None without its file."""
    import trimesh

    from ..archaeo.proxies import file_path

    path = file_path(chunk.data_dir, entry)
    if not path.exists():
        return None
    try:
        m = trimesh.load(str(path), process=False, force="mesh")
    except (ValueError, OSError):
        return None
    if not len(getattr(m, "faces", ())):
        return None
    return np.asarray(m.vertices, float)[np.asarray(m.faces)]


def _colour(material) -> tuple | None:
    """The ``baseColorFactor`` (or ``main_color``) of ``material`` as RGB 0-255, None without one."""
    for name in ("baseColorFactor", "main_color"):
        value = getattr(material, name, None)
        if value is None:
            continue
        c = np.asarray(value, float).ravel()[:3]
        if len(c) < 3 or not np.isfinite(c).all():
            continue
        if c.max() <= 1.0 and np.asarray(value).dtype.kind == "f":
            c = c * 255.0
        return tuple(int(round(x)) for x in np.clip(c, 0, 255))
    return None


def _look_pieces(look: dict, index: int) -> list[_Piece]:
    """The pieces of a look: each primitive of its GLB in world coordinates (Y up of glTF turned to Z up, plus the
    ``origin`` in float64), with its base-colour image and UVs, or its base colour. ValueError when it cannot be
    shown."""
    import trimesh

    try:
        loaded = trimesh.load(io.BytesIO(look["model"].read_bytes()), file_type="glb", process=False)
    except Exception as exc:  # trimesh raises many kinds on a broken file
        raise ValueError(tr("GLB illeggibile")) from exc
    try:  # images are decoded lazily (the copies of dump, the first read of their pixels): a broken one fails here
        geoms = loaded.dump(concatenate=False) if isinstance(loaded, trimesh.Scene) else [loaded]
    except Exception as exc:
        raise ValueError(tr("immagine illeggibile")) from exc
    origin = np.asarray(look["origin"], float)
    out = []
    for k, g in enumerate(geoms):
        if not isinstance(g, trimesh.Trimesh) or not len(g.faces):
            continue
        v = np.asarray(g.vertices, float)
        world = np.column_stack([v[:, 0], -v[:, 2], v[:, 1]]) + origin
        faces = np.asarray(g.faces)
        visual = g.visual
        material = getattr(visual, "material", None)
        uv = getattr(visual, "uv", None)
        image = getattr(material, "baseColorTexture", None)
        if image is None:
            image = getattr(material, "image", None)
        if image is not None and uv is not None and len(uv) == len(v):
            out.append(_Piece(world[faces], np.asarray(uv, float)[faces], image=_rgb(image), key=[index, k]))
            continue
        colour = _colour(material) if material is not None else None
        if colour is None:
            raise ValueError(tr("senza immagine"))
        out.append(_Piece(world[faces], colour=colour))
    if not out:
        raise ValueError(tr("senza facce"))
    return out


def _rgb(image):
    """``image`` (PIL) decoded now, in RGB (RGBA, grey, palette converted), at most :data:`LOOK_SIDE` px a side.
    ValueError when its pixels cannot be read."""
    from PIL import Image

    try:
        out = image.convert("RGB")
        if max(out.size) > LOOK_SIDE:
            f = LOOK_SIDE / max(out.size)
            out = out.resize((max(1, int(out.size[0] * f)), max(1, int(out.size[1] * f))), Image.Resampling.LANCZOS)
    except Exception as exc:  # PIL raises OSError, SyntaxError, ValueError... on broken data
        raise ValueError(tr("immagine illeggibile")) from exc
    return out


def _entries(chunk, notes: list[str]) -> list[tuple[int, tuple, list[_Piece]]]:
    """``(index, plain colour, pieces)`` of every entry of the proxies, in their order; an entry without anything to
    show is left out."""
    from ..archaeo.proxies import is_virtual
    from ..io.site_reconstructions import look_of
    from .scene import PROXY_COLORS, VIRTUAL_RGB

    out = []
    for i, entry in enumerate(chunk.meta.get("proxies") or []):
        if not isinstance(entry, dict):
            continue
        plain = tuple(int(c) for c in (VIRTUAL_RGB if is_virtual(entry) else PROXY_COLORS[i % len(PROXY_COLORS)]))
        look = look_of(chunk, entry)
        if look is not None:
            try:
                out.append((i, plain, _look_pieces(look, i)))
                continue
            except ValueError as exc:
                notes.append(tr("Aspetto di {0} non mostrato ({1}): il suo volume in blu",
                                entry.get("name") or entry.get("us") or i, exc))
                plain = tuple(int(c) for c in VIRTUAL_RGB)
        corners = _volume(chunk, entry)
        if corners is not None:
            out.append((i, plain, [_Piece(corners, colour=plain)]))
    return out


def _fallback(chunk, i: int) -> np.ndarray | None:
    entries = chunk.meta.get("proxies") or []
    return _volume(chunk, entries[i]) if 0 <= i < len(entries) else None


def _layout(chunk, entries, max_side: int, notes: list[str]):
    """``(pieces, cells, cell)``: every piece; the cells of the atlas in order (a piece with a picture, or an RGB
    tuple); the side of a cell. Looks beyond the room of the atlas fall back to their volumes in blue."""
    from .scene import VIRTUAL_RGB

    blue = tuple(int(c) for c in VIRTUAL_RGB)
    room = max(1, max_side // MIN_CELL) ** 2
    dropped = 0
    while True:
        pieces = [p for _i, _plain, ps in entries for p in ps]
        images = [p for p in pieces if p.image is not None]
        colours = sorted({p.colour for p in pieces if p.image is None})
        if len(images) + len(colours) <= room or not images:
            break
        last = max(k for k, (_i, _plain, ps) in enumerate(entries) if any(p.image is not None for p in ps))
        i = entries[last][0]
        corners = _fallback(chunk, i)
        entries = entries[:last] + ([(i, blue, [_Piece(corners, colour=blue)])] if corners is not None else []) + \
            entries[last + 1:]
        dropped += 1
    if dropped:
        notes.append(tr("{0} aspetti non mostrati (non c'è più spazio nella texture): i loro volumi in blu", dropped))
    cells = images + colours
    cols = max(1, int(np.ceil(np.sqrt(len(cells))))) if cells else 1
    largest = max([1024, *(max(p.image.size) for p in images)])  # no cell larger than the textures need
    cell = max(1, min(LOOK_SIDE, largest, max_side // cols))
    return pieces, cells, cell


def _digest(chunk, cells, cell: int, cols: int) -> str:
    from ..io.site_reconstructions import state

    layout = [c.key if isinstance(c, _Piece) else list(c) for c in cells]
    text = json.dumps([_VERSION, state(chunk), layout, cell, cols], sort_keys=True, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _write_atlas(out: Path, cells, cell: int, cols: int, rows: int) -> None:
    from PIL import Image

    canvas = Image.new("RGB", (cols * cell, rows * cell), (127, 127, 127))
    for k, c in enumerate(cells):
        r, q = divmod(k, cols)
        if isinstance(c, _Piece):
            tile = c.image.resize((cell, cell), Image.Resampling.LANCZOS)
        else:
            tile = Image.new("RGB", (cell, cell), c)
        canvas.paste(tile, (q * cell, r * cell))
    canvas.save(out, "JPEG", quality=QUALITY, subsampling=0)


def looks_scene(chunk, off: np.ndarray, max_side: int = PAGE_SIZE):
    """``(vertices, faces, uv, atlas, notes)`` of the view ``proxies_looks``: vertices (N, 3) float32 in world
    coordinates minus ``off``, unrolled per corner of every face as in ``model_textured``; faces (N/3, 3); uv (N, 2)
    float32 into ``atlas`` (the cached image, None when there is nothing to show or it cannot be written); notes:
    short lines for the log (looks that could not be shown)."""
    notes: list[str] = []
    empty = (np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int64), np.zeros((0, 2), np.float32), None, notes)
    entries = _entries(chunk, notes)
    pieces, cells, cell = _layout(chunk, entries, int(max_side), notes)
    if not pieces:
        return empty
    cols = max(1, int(np.ceil(np.sqrt(len(cells)))))
    rows = max(1, int(np.ceil(len(cells) / cols)))
    width, height = cols * cell, rows * cell
    where = {}
    for k, c in enumerate(cells):
        where[id(c) if isinstance(c, _Piece) else c] = divmod(k, cols)
    off = np.asarray(off, float)
    V, UV = [], []
    for p in pieces:
        V.append((p.corners.reshape(-1, 3) - off).astype(np.float32))  # the offset applied in float64
        r, q = where[id(p) if p.image is not None else p.colour]
        x0, y0 = q * cell + 0.5, r * cell + 0.5  # centres of the first pixels: nothing read from a neighbour
        span = cell - 1
        if p.image is not None:
            uv = np.clip(p.uv.reshape(-1, 2), 0.0, 1.0)
            px, row = x0 + uv[:, 0] * span, y0 + (1.0 - uv[:, 1]) * span
        else:
            n = p.corners.shape[0] * 3
            px, row = np.full(n, x0 + span / 2), np.full(n, y0 + span / 2)
        UV.append(np.column_stack([px / width, 1.0 - row / height]).astype(np.float32))
    vertices, uv = np.vstack(V), np.vstack(UV)
    faces = np.arange(len(vertices)).reshape(-1, 3)
    folder = Path(chunk.data_dir) / "proxies"
    atlas, sidecar = folder / ATLAS, (folder / ATLAS).with_suffix(".json")
    digest = _digest(chunk, cells, cell, cols)
    try:
        current = json.loads(sidecar.read_text(encoding="utf-8")).get("digest") == digest and atlas.is_file()
    except (OSError, ValueError, AttributeError):
        current = False
    if not current:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            _write_atlas(atlas, cells, cell, cols, rows)
            sidecar.write_text(json.dumps({"digest": digest, "version": _VERSION}), encoding="utf-8")
        except OSError as exc:
            notes.append(tr("Impossibile scrivere la texture degli aspetti ({0})", exc.strerror or exc))
            return vertices, faces, uv, None, notes
    return vertices, faces, uv, atlas, notes
