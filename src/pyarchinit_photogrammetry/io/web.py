"""Exports for the web and for other programs: Cloud Optimized GeoTIFF, binary glTF (GLB) and
Cesium 3D Tiles; the cloud as COPC is in :mod:`.copc`.

* :func:`export_cog`: a raster (orthomosaic, DEM, any GeoTIFF) as a COG - tiled, with overviews,
  read by parts over the network (QGIS, web maps). ``jpeg`` for orthomosaics (the alpha becomes a
  mask), ``webp`` (keeps the alpha, smaller), ``zstd``/``deflate``/``lzw`` lossless (DEMs, with the
  floating point predictor);
* :func:`export_glb`: the model as one GLB with its texture (or its vertex colours), coordinates
  around its centre so that single precision keeps the millimetres - the centre (world, CRS) is in
  the ``extras`` of the scene and in a ``.json`` beside it;
* :func:`export_3dtiles`: the model as 3D Tiles 1.1 for CesiumJS (and Cesium for Unreal, QGIS):
  a quadtree of GLB tiles in plan, each level the model with fewer faces (vertex colours), the
  leaves at full detail; the root placed on the globe from the CRS of the chunk (east, north, up at
  the centre of the model; heights as they are, the geoid not applied). With ``origin`` the tiles
  are in a frame of their own instead (the coordinates less ``origin``, no place on the globe: the
  model of a web site, :mod:`.site`); with ``texture_size`` every tile, the coarse ones too, has a texture of its
  own made from the one of the model (:mod:`.tile_texture`).
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

COMPRESSIONS = ("jpeg", "webp", "zstd", "deflate", "lzw")


def export_cog(src: str | os.PathLike, dst: str | os.PathLike, compression: str = "auto", quality: int = 85,
               overviews: bool = True, resampling: str | None = None) -> Path:
    """Write ``src`` as a Cloud Optimized GeoTIFF (see the module docstring); ``auto``: JPEG for
    8-bit images, ZSTD for anything else. ``quality`` 100 with WebP: lossless. ``resampling``: of the
    overviews (``NEAREST`` for classes), GDAL's default when None."""
    import rasterio
    import rasterio.shutil

    with rasterio.open(src) as s:
        dtype, count = s.dtypes[0], s.count
    comp = compression.lower()
    if comp == "auto":
        comp = "jpeg" if dtype == "uint8" and count in (3, 4) else "zstd"
    if comp not in COMPRESSIONS:
        raise ValueError(f"compression: one of auto, {', '.join(COMPRESSIONS)}")
    if comp in ("jpeg", "webp") and dtype != "uint8":
        raise ValueError(f"{comp} is for 8-bit images (orthomosaics): use zstd or deflate for a DEM")
    opts = {"driver": "COG", "COMPRESS": comp.upper(), "BLOCKSIZE": 512, "BIGTIFF": "IF_SAFER",
            "OVERVIEWS": "AUTO" if overviews else "NONE", "NUM_THREADS": "ALL_CPUS"}
    if resampling:
        opts["RESAMPLING"] = str(resampling).upper()
    if comp in ("jpeg", "webp"):
        opts["QUALITY"] = int(quality)
    elif dtype.startswith("float"):
        opts["PREDICTOR"] = "FLOATING_POINT"
    else:
        opts["PREDICTOR"] = "YES"
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    rasterio.shutil.copy(str(src), str(dst), **opts)
    return dst


def _world_mesh(chunk):
    """The model of the chunk: world vertices (float64), faces, colours, per-face texcoords, the
    texture pages (images; [] without a texture) and the page of every face (None: one page)."""
    from ..engine.texturing import texture_pages
    from .mesh_ply import read_mesh

    path = chunk.product_path("model")
    if path is None or not path.exists():
        raise RuntimeError("build the model first")
    mesh = read_mesh(path)
    world = mesh.xyz @ chunk.transform[:3, :3].T + chunk.transform[:3, 3]
    pages = texture_pages(chunk)
    if not pages or pages[0].suffix.lower() == ".obj" or mesh.texcoords is None:
        pages = []
    return world, np.asarray(mesh.faces, np.int64), mesh.colors, mesh.texcoords, pages, \
        (mesh.texnumber if len(pages) > 1 else None)


def _trimesh(vertices, faces, colors=None, texcoords=None, texture=None):
    """A trimesh with the texture (vertices split per face corner, as the texture coordinates
    are per face) or with the vertex colours."""
    import trimesh

    if texture is not None and texcoords is not None:
        from PIL import Image

        corner = faces.reshape(-1)
        uv = np.asarray(texcoords, np.float64).reshape(-1, 2)
        v = vertices[corner]
        f = np.arange(len(corner)).reshape(-1, 3)
        visual = trimesh.visual.TextureVisuals(uv=uv, image=Image.open(texture))
        return trimesh.Trimesh(v, f, visual=visual, process=False)
    return trimesh.Trimesh(vertices, faces, vertex_colors=colors, process=False)


def export_glb(chunk, path: str | os.PathLike) -> Path:
    """The model as a binary glTF (see the module docstring); returns the path."""
    import trimesh

    world, faces, colors, texcoords, pages, texnumber = _world_mesh(chunk)
    centre = (world.min(0) + world.max(0)) / 2
    local = world - centre
    yup = np.column_stack([local[:, 0], local[:, 2], -local[:, 1]])  # glTF is Y-up
    if texnumber is None:
        scene = trimesh.Scene(_trimesh(yup, faces, colors, texcoords, pages[0] if pages else None))
    else:  # a mesh (a material) per texture page
        scene = trimesh.Scene([_trimesh(yup, faces[texnumber == k], colors, texcoords[texnumber == k], page)
                               for k, page in enumerate(pages) if np.any(texnumber == k)])
    scene.metadata["extras"] = {"crs": chunk.crs, "origin": [float(v) for v in centre], "axes": "x east, y up, z south"}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(scene.export(file_type="glb"))
    path.with_suffix(".json").write_text(json.dumps({"crs": chunk.crs, "origin": [float(v) for v in centre],
                                                     "axes": "glTF: x east, y up, z south"}, indent=2))
    return path


def _enu_to_ecef(chunk, centre) -> list[float]:
    """Column-major 4 x 4 transform from east, north, up at ``centre`` (world, CRS of the chunk) to
    earth-centred coordinates; identity for local coordinates. The globe takes heights above the
    ellipsoid of WGS 84: heights above a geoid are converted with its grid, refused without it
    (:func:`..core.crs.transform_points`); those of a system without heights of its own go as they are."""
    from ..core import crs as crs_mod

    if crs_mod.is_local(chunk.crs):
        return [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
    from pyproj import Transformer

    lon, lat, h = crs_mod.transform_points([[float(v) for v in centre[:3]]], chunk.crs, "EPSG:4979")[0]
    x, y, z = Transformer.from_crs("EPSG:4979", "EPSG:4978", always_xy=True).transform(lon, lat, h)
    lo, la = np.radians(lon), np.radians(lat)
    east = [-np.sin(lo), np.cos(lo), 0.0]
    north = [-np.sin(la) * np.cos(lo), -np.sin(la) * np.sin(lo), np.cos(la)]
    up = [np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]
    return [*east, 0.0, *north, 0.0, *up, 0.0, x, y, z, 1.0]


def _page_images(pages: list[Path]) -> list[np.ndarray]:
    """The texture pages of the model (RGB), whole: what the textures of the tiles are made from. ``ValueError`` that
    names the page that is missing or cannot be read."""
    from PIL import Image

    out = []
    for page in pages:
        try:
            with Image.open(page) as im:
                out.append(np.asarray(im.convert("RGB")))
        except Exception as e:  # noqa: BLE001 - whatever Pillow raises on a broken file
            raise ValueError(unreadable_page(page)) from e
    return out


def unreadable_page(page: Path) -> str:
    """What is said of a page of the texture that is missing or broken."""
    return (f"the texture {page.name} {'cannot be read' if page.exists() else 'is missing'}: the model has the colours "
            "of its vertices")


def _glb(primitives: list[dict], names: list[str] | None = None) -> bytes:
    """A binary glTF of meshes without lights (``KHR_materials_unlit``, both sides): every primitive a dict of
    ``position`` (n, 3, Y-up), ``index`` (m,), and ``uv`` (n, 2, glTF orientation, within 0-1) with its texture
    ``image`` (the bytes of a JPEG, put in the file) or ``colour`` (n, 3, 0-255). ``names``: one per primitive, each
    primitive then its own mesh and its own node of that name (default: one node, one mesh of all the primitives)."""
    import struct

    blob = bytearray()
    views, accessors, meshes_p, materials, images = [], [], [], [], []

    def add(array: np.ndarray, kind: str, component: int, target: int, bounds: bool = False,
            normalized: bool = False) -> int:
        while len(blob) % 4:
            blob.append(0)
        data = np.ascontiguousarray(array).tobytes()
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob.extend(data)
        acc = {"bufferView": len(views) - 1, "componentType": component, "count": int(len(array)), "type": kind}
        if bounds:
            acc["min"] = [float(x) for x in array.min(0)]
            acc["max"] = [float(x) for x in array.max(0)]
        if normalized:
            acc["normalized"] = True
        accessors.append(acc)
        return len(accessors) - 1

    for p in primitives:
        attrs = {"POSITION": add(np.asarray(p["position"], np.float32), "VEC3", 5126, 34962, True)}
        material = {"pbrMetallicRoughness": {"baseColorFactor": [1.0, 1.0, 1.0, 1.0], "metallicFactor": 0.0,
                                             "roughnessFactor": 1.0},
                    "doubleSided": True, "extensions": {"KHR_materials_unlit": {}}}
        if p.get("uv") is not None:
            st = np.round(np.clip(np.asarray(p["uv"], np.float64), 0, 1) * 65535).astype(np.uint16)  # 1/32 of a texel
            attrs["TEXCOORD_0"] = add(st, "VEC2", 5123, 34962, normalized=True)
            while len(blob) % 4:
                blob.append(0)
            views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(p["image"])})
            blob.extend(p["image"])
            material["pbrMetallicRoughness"]["baseColorTexture"] = {"index": len(images)}
            images.append({"bufferView": len(views) - 1, "mimeType": "image/jpeg"})
        elif p.get("colour") is not None:
            srgb = np.asarray(p["colour"], np.float64) / 255.0  # glTF colours are linear
            linear = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
            attrs["COLOR_0"] = add(linear.astype(np.float32), "VEC3", 5126, 34962)
        short = p.get("uv") is not None and len(p["position"]) < 65535
        index = add(np.asarray(p["index"], np.uint16 if short else np.uint32).ravel(), "SCALAR",
                    5123 if short else 5125, 34963)
        materials.append(material)
        meshes_p.append({"attributes": attrs, "indices": index, "material": len(materials) - 1, "mode": 4})
    if names is None:
        nodes, meshes = [{"mesh": 0}], [{"primitives": meshes_p}]
    else:
        if len(names) != len(meshes_p):
            raise ValueError("names: one per primitive")
        nodes = [{"mesh": k, "name": str(n)} for k, n in enumerate(names)]
        meshes = [{"name": str(n), "primitives": [p]} for n, p in zip(names, meshes_p)]
    gltf = {"asset": {"version": "2.0", "generator": "pyarchinit-photogrammetry"},
            "extensionsUsed": ["KHR_materials_unlit"], "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
            "nodes": nodes, "meshes": meshes, "materials": materials,
            "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    if images:  # with mipmaps, the edge repeated
        gltf |= {"images": images, "textures": [{"source": k, "sampler": 0} for k in range(len(images))],
                 "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]}
    text = json.dumps(gltf, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    while len(blob) % 4:
        blob.append(0)
    total = 12 + 8 + len(text) + 8 + len(blob)
    return (struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))


def _textured(v, f, lay, image: bytes) -> list[dict]:
    """The primitive of a tile with its texture ``image`` laid out as ``lay`` (:class:`.tile_texture.Layout`): the
    vertices split only between the pieces of the layout."""
    key = f.reshape(-1).astype(np.int64) * (int(lay.piece.max()) + 1) + np.repeat(lay.piece, 3)
    _uniq, first, inv = np.unique(key, return_index=True, return_inverse=True)
    return [{"position": v[f.reshape(-1)[first]], "index": inv.ravel(), "image": image,
             "uv": lay.uv.reshape(-1, 2)[first] / [lay.width, lay.height]}]


def _cut_long(v, f, colours, longest):
    """:func:`.tile_texture.shortened` for a mesh with the colours of its vertices (or None)."""
    from .tile_texture import shortened

    out, f, parent, at = shortened(v if colours is None else np.column_stack([v, colours]), f, longest)
    if colours is not None:
        colours = np.round(out[:, 3:]).astype(np.uint8)
    return out[:, :3], f, colours, parent, at


TEXTURE_QUALITY = 85  # of the JPEG of a tile
REFINE = 1.25  # pixels of the screen a texel of a tile takes before its children are shown
FACE_TEXELS = 12  # texels of a face of a coarse tile at least, about
SCREEN_ERROR = 16.0  # pixels: the error a tile is refined at, of the viewer of a site and of CesiumJS alike


def export_3dtiles(chunk, folder: str | os.PathLike, max_faces: int = 150_000, progress=None, *,
                   origin=None, texture_size: int | None = None, max_total_faces: int | None = None,
                   texel: float | None = None, notes: list[str] | None = None) -> Path:
    """The model as 3D Tiles 1.1 in ``folder`` (``tileset.json`` and ``tiles/*.glb``, see the
    module docstring): tiles of at most ``max_faces`` faces. Returns the tileset.

    ``origin`` (x, y, z in the coordinates of the chunk): the tiles in a frame of their own, the coordinates
    less ``origin`` (east, north, up), with no transform to the globe and no reference system or origin
    written anywhere. ``texture_size``: every tile of a model with a texture has one of its own, in its GLB, of at most
    this many pixels a side (:mod:`.tile_texture`); a tile that would need more is cut in smaller ones, so this is
    the size of a tile, not its sharpness. ``texel``: the size of a pixel of the finest level in units of the model
    (default: that of the texture of the project, on average); the size it came to is in the ``extras`` of the tileset,
    ``texel`` on average, ``texel_max`` that of the coarsest tile and ``enlarged`` how many times larger than wanted the
    texels of some tile are. Where the texture of the project is denser or coarser than its average so are the tiles, by
    the same factor all over. A face longer than a fifth of a texture is cut, with
    those beside it (``extras.faces``: how many there were before). A model without a texture,
    or with one that cannot be read (said in ``notes``), keeps the vertex colours. Tiles written so have no lights
    (``KHR_materials_unlit``). ``max_total_faces``: a model with more faces is reduced to about that many first (vertex
    clustering, :func:`.mesh_ply.cluster_decimate`): the model of a web site that would not fit its size."""
    import trimesh

    from ..core.progress import as_progress
    from . import tile_texture
    from .mesh_ply import cluster_decimate

    progress = as_progress(progress)
    world, faces, colors, uv, pages, texnumber = _world_mesh(chunk)
    centre = (world.min(0) + world.max(0)) / 2 if origin is None else np.asarray(origin, np.float64)
    textured = texture_size is not None and bool(pages) and uv is not None
    whole = None  # the surface with the texture of the project
    asked = len(faces)  # the faces of the model on the site, before the long ones are cut for the tiles
    reduced = bool(max_total_faces) and asked > int(max_total_faces)
    side = max(64, int(texture_size)) if textured else 0
    if textured:
        try:
            images = _page_images(pages)
        except ValueError as e:  # the model without its texture rather than no model
            log.warning("3D Tiles: %s", e)
            if notes is not None:
                notes.append(str(e))
            textured, side = False, 0
    if textured:
        # within the page: one corner without a coordinate, or far out, would take the texels of all the others
        uv = np.clip(np.nan_to_num(np.asarray(uv, np.float64).reshape(-1, 3, 2), nan=0.0, posinf=1.0, neginf=0.0), 0, 1)
        page = np.zeros(len(faces), int) if texnumber is None else np.asarray(texnumber, int)
        sizes = np.array([[im.shape[1], im.shape[0]] for im in images], np.float64)
        native = tile_texture.native_texel(world, faces, uv, page, sizes)
        texel = max(float(texel or native), 1e-9)
        st = np.stack([uv[..., 0] * sizes[page][:, None, 0], (1 - uv[..., 1]) * sizes[page][:, None, 1]], -1)
        plain = None  # the faces no photo saw, grey in the texture: the colours of their vertices instead
        if colors is not None:
            plain = tile_texture.unseen(st, images, page)
        # the texel wanted on every face: where the project has more detail the site has it too
        wanted = tile_texture.sizes_of_texels(world, faces, st, texel)
        short = tile_texture.LONGEST * side
        if not reduced:  # else the faces it is reduced to are cut, below
            world, faces, colors, parent, at = _cut_long(world, faces, colors, short * wanted)
            if len(faces) > asked:
                st = np.einsum("nck,nkj->ncj", at, st[parent])
                page, plain = page[parent], None if plain is None else plain[parent]
                wanted = wanted[parent]
            del parent, at
        whole = tile_texture.Source(world - centre, faces, st, images, page, wanted, plain, colors)
        del uv, st
    same = True  # the faces of the leaves are those of the project
    if reduced:
        progress(0.02, f"3D Tiles: the model reduced to about {int(max_total_faces)} faces")
        world, faces, colors = cluster_decimate(world, lambda: iter([faces]), colors,
                                                target_faces=int(max_total_faces))
        same = False
        asked = len(faces)
        if textured:
            wanted = whole.size_at((world[faces].mean(1) - centre), np.zeros(3))
            whole.free()  # searched again part by part, below
            area = tile_texture.surface(world, faces)
            wanted = wanted * texel * np.sqrt((area / wanted ** 2).sum() / area.sum())  # the pixels asked, no more
            world, faces, colors, parent, _at = _cut_long(world, faces, colors, short * wanted)
            wanted = wanted[parent]
    valence = np.bincount(faces.ravel(), minlength=len(world)) if textured else None
    folder = Path(folder)
    (folder / "tiles").mkdir(parents=True, exist_ok=True)
    if colors is None:
        colors = np.full((len(world), 3), 200, np.uint8)
    local = world - centre  # east, north, up (the axes of a projected CRS) around the centre
    tri_centre = local[faces].mean(axis=1)
    count = [0]
    done = [0]  # faces already in a leaf

    def yup(v):
        return np.column_stack([v[:, 0], v[:, 2], -v[:, 1]])  # glTF Y-up: the runtime turns it to Z-up

    def write_tile(v, f, c, lay=None, image=None) -> str:
        name = f"tiles/{count[0]}.glb"
        count[0] += 1
        if lay is not None:
            (folder / name).write_bytes(_glb(_textured(yup(v), f, lay, tile_texture.encode(image, TEXTURE_QUALITY))))
        else:
            mesh = trimesh.Trimesh(yup(v), f, vertex_colors=c, process=False)
            (folder / name).write_bytes(trimesh.Scene(mesh).export(file_type="glb"))
        return name

    def box(v) -> list[float]:
        lo, hi = v.min(0), v.max(0)
        c, h = (lo + hi) / 2, np.maximum((hi - lo) / 2, 1e-3)
        return [*map(float, c), float(h[0]), 0.0, 0.0, 0.0, float(h[1]), 0.0, 0.0, 0.0, float(h[2])]

    total = len(faces)

    def tile(sel: np.ndarray):
        F = faces[sel]
        used, inv = np.unique(F, return_inverse=True)
        v = local[used]
        progress(0.05 + 0.9 * done[0] / max(total, 1), f"3D Tiles: tile {count[0] + 1}")
        return v, inv.reshape(-1, 3), colors[used], float(np.linalg.norm(v.max(0) - v.min(0)))

    def cut(sel: np.ndarray) -> np.ndarray:
        """The vertices (of those of :func:`tile`) that a face outside ``sel`` has too: they stay where they are at every
        level, so that a tile meets its neighbours whatever the level of each."""
        used, n = np.unique(faces[sel], return_counts=True)
        return n < valence[used]

    def quarters(sel, v) -> list[np.ndarray]:
        lo, hi = v.min(0), v.max(0)
        mid, i, j = (lo + hi) / 2, 0, 1
        if textured and hi[2] - lo[2] > max(hi[:2] - lo[:2]):  # a piece of a wall: in height as well
            i, j = int(np.argmax(hi[:2] - lo[:2])), 2
        q = (tri_centre[sel, i] >= mid[i]).astype(int) + 2 * (tri_centre[sel, j] >= mid[j]).astype(int)
        if textured and len(sel) > 1 and (q == q[0]).all():  # a face much longer than the rest: by where the faces are
            at = tri_centre[sel]
            mid = (at.min(0) + at.max(0)) / 2
            q = (at[:, i] >= mid[i]).astype(int) + 2 * (at[:, j] >= mid[j]).astype(int)
        return [sel[q == k] for k in range(4) if (q == k).any()]

    def coarse_error(size: float, target: int = max_faces) -> float:
        # the error of the coarse level: the size of its clusters, as the viewer judges it
        return size / np.sqrt(target) * 2

    def node(sel: np.ndarray, depth: int) -> dict:
        v, f, c, size = tile(sel)
        if len(sel) <= max_faces or depth >= 12:
            done[0] += len(sel)
            return {"boundingVolume": {"box": box(v)}, "geometricError": 0.0,
                    "content": {"uri": write_tile(v, f, c)}}
        dv, df, dc = cluster_decimate(v, lambda: iter([f]), c, target_faces=max_faces)
        children = [node(part, depth + 1) for part in quarters(sel, v)]
        return {"boundingVolume": {"box": box(v)}, "geometricError": coarse_error(size), "refine": "REPLACE",
                "content": {"uri": write_tile(dv, df, dc)}, "children": children}

    room = side * side * tile_texture.FILL  # texels of the faces of a tile
    # of the leaves: the largest texel (the mean of a tile), the area, the texels, how many times larger than wanted
    finest = [0.0, 0.0, 0.0, 1.0]
    texels = tile_texture.surface(local, faces) / wanted ** 2 if textured else None

    def textured_node(sel: np.ndarray, near: np.ndarray, depth: int):
        """The tile of the faces ``sel`` and what is under it, and the tile as a source of colours for the one above it;
        ``near``: the faces of the project around it."""
        v, f, c, size = tile(sel)
        parts = quarters(sel, v)
        last = depth >= 12 or len(parts) < 2
        bounds = {"box": box(v)}
        lay = None
        if last or (len(sel) <= max_faces and texels[sel].sum() <= room):
            lay = tile_texture.layout(v, f, wanted[sel], side)
            if lay.grow > 1.001 and not last:  # its charts pack badly: in smaller tiles rather than blurred
                lay = None
        if lay is not None:
            around = None if same else whole.part(near)
            image = tile_texture.bake(v, f, lay, whole if same else around, lay.grow * texel / native,
                                      sel if same else None)
            done[0] += len(sel)
            area = tile_texture.surface(v, f)
            area, number = float(area.sum()), max(float((area / lay.size ** 2).sum()), 1e-30)
            finest[:] = (max(finest[0], np.sqrt(area / number)), finest[1] + area, finest[2] + number,
                         max(finest[3], lay.grow))
            return ({"boundingVolume": bounds, "geometricError": 0.0,
                     "content": {"uri": write_tile(v, f, c, lay, image)}},
                    tile_texture.Source(v, f, lay.uv, [image], np.zeros(len(f), int), lay.size))
        # with as many as its children it would weigh as they do, and a face smaller than a few texels shows nothing
        fewer = int(min(max_faces, max(len(sel) // 3, 500), max(room / FACE_TEXELS, 500)))
        if len(sel) > fewer:
            dv, df, _dc = cluster_decimate(v, lambda: iter([f]), None, target_faces=fewer, fixed=cut(sel))
            if not len(df):
                dv, df = v, f
        else:
            dv, df = v, f
        del f, c
        children, sources = [], []
        for part in parts:
            some = near
            if not same:  # the faces of the project around the quarter: no more are searched
                p = local[faces[part]].reshape(-1, 3)
                lo, hi = p.min(0) - reach, p.max(0) + reach
                some = near[((span_lo[near] <= hi) & (span_hi[near] >= lo)).all(1)]
            child, source = textured_node(part, some, depth + 1)
            children.append(child)
            sources.append(source)
        under = tile_texture.joined(sources)
        middle = (v.min(0) + v.max(0)) / 2
        own = under.size_at(dv[df].mean(1) - middle, middle)
        grow = max(1.5, np.sqrt((tile_texture.surface(dv, df) / own ** 2).sum() / room))
        lay = tile_texture.layout(dv, df, own, side, grow)
        image = tile_texture.bake(dv, df, lay, under, lay.grow)
        error = max(lay.texel * SCREEN_ERROR / REFINE, *(1.01 * k["geometricError"] for k in children))
        if len(sel) > fewer:
            error = max(error, coarse_error(size, fewer))
        return ({"boundingVolume": bounds, "geometricError": float(error), "refine": "REPLACE",
                 "content": {"uri": write_tile(dv, df, None, lay, image)}, "children": children},
                tile_texture.Source(dv, df, lay.uv, [image], np.zeros(len(df), int), lay.size))

    if textured:
        if not same:
            corners = whole.v[whole.f]
            span_lo, span_hi = corners.min(1).astype(np.float32), corners.max(1).astype(np.float32)
            del corners
            # as far as a clustered vertex moves from the model: the size of a cluster, about two faces' worth
            reach = 3 * np.sqrt(2 * tile_texture.surface(local, faces).sum() / max(total, 1)) + 4 * texel
        root = textured_node(np.arange(total), np.arange(len(whole.f)), 0)[0]
    else:
        root = node(np.arange(total), 0)
    extras: dict = {}
    if origin is None:
        root["transform"] = _enu_to_ecef(chunk, centre)
        extras = {"crs": chunk.crs, "origin": [float(x) for x in centre]}
    if textured:
        extras["texel"] = float(np.sqrt(finest[1] / finest[2])) if finest[1] else float(texel)
        extras["texel_max"] = float(finest[0])
        extras["enlarged"] = round(float(finest[3]), 3)
        if total > asked:
            extras["faces"] = asked
    tileset = {"asset": {"version": "1.1", "generator": "pyarchinit-photogrammetry"},
               "geometricError": float(root.get("geometricError", 0.0)) * 2 or 1.0, "root": root}
    if extras:
        tileset["extras"] = extras
    path = folder / "tileset.json"
    path.write_text(json.dumps(tileset, indent=1))
    progress(1.0, f"3D Tiles: {count[0]} tiles")
    return path
