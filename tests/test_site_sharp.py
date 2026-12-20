"""The model of a site is as sharp as in the project: at random points of the surface the texture of the tiles is
the texture of the project, at every level, for both mappings of the texture, for a model thinned or not."""
from __future__ import annotations

import io
import json
import struct
from pathlib import Path

import numpy as np
import pytest

SIDE = 6.0  # metres of the synthetic ground


def _pattern(p: np.ndarray) -> np.ndarray:
    """A colour (RGB, 0-255) for every point: stones of 10-40 cm, continuous over the edges of the walls."""
    x, y, z = np.asarray(p, np.float64).T
    a = np.sin(17 * x + 5 * z) * np.sin(19 * y - 7 * z)
    b = np.sin(31 * (x + z)) * np.cos(29 * (y - z))
    c = np.sin(23 * x) * np.cos(26 * y + 21 * z)
    return np.clip(127 + np.column_stack([75 * a + 45 * b, 80 * b + 40 * c, 75 * c + 45 * a]), 0, 255)


def _surface(step: float = 0.03) -> tuple[np.ndarray, np.ndarray]:
    """A rough ground with a block that stands 1 m over it (steep faces on every side): vertices, faces."""
    n = int(round(SIDE / step)) + 1
    g = np.linspace(0, SIDE, n)
    x, y = np.meshgrid(g, g)
    rng = np.random.default_rng(3)
    d = np.maximum(np.abs(x - SIDE / 2), np.abs(y - SIDE / 2))
    z = 1.0 * np.clip((1.3 - d) / 0.25, 0, 1) + 0.05 * np.sin(2 * x) * np.cos(3 * y) + rng.normal(0, 0.002, x.shape)
    v = np.column_stack([x.ravel(), y.ravel(), z.ravel()])
    i = np.arange(n * n).reshape(n, n)
    a, b, c, e = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    return v, np.concatenate([np.column_stack([a, b, c]), np.column_stack([a, c, e])])


def _cells(v, f, s: int = 10, unseen=None):
    """The generic mapping of the project (two faces a cell, the cells in an order of their own): page, uv.
    ``unseen`` (per face): no photo saw it, its place in the page stays grey."""
    from pyarchinit_photogrammetry.engine.texturing import _cell_layout, _cell_uv

    n = len(f)
    per = int(np.ceil(np.sqrt(np.ceil(n / 2))))
    side = per * s
    uv = _cell_uv(n, 0, per, s, side, side)
    which, bary, _ = _cell_layout(s)
    img = np.full((side, side, 3), 127, np.uint8)
    cy, cx = np.divmod(np.arange(n) // 2, per)
    yy, xx = np.divmod(np.arange(s * s), s)
    for t in (0, 1):
        px = np.nonzero(which == t)[0]
        ids = np.arange(t, n, 2)
        if unseen is not None:
            ids = ids[~unseen[ids]]
        p = np.einsum("pk,fkj->fpj", bary[px], v[f[ids]])
        img[cy[ids][:, None] * s + yy[px], cx[ids][:, None] * s + xx[px]] = _pattern(p.reshape(-1, 3)).reshape(
            len(ids), len(px), 3)
    return img, uv


def _model(tmp_path: Path, mapping: str, hole: bool = False):
    """A chunk with the synthetic model and its texture in the project: ``(chunk, v, f, uv, pages, page of a face)``.
    ``hole``: the faces of a corner (x, y under 1.5 m) have no texture, the vertices are all red."""
    v, f = _surface()
    if mapping == "generic":  # shuffled: neighbours on the ground are not neighbours in the texture; two pages
        if not hole:  # what no photo saw is together in a page, as the faces of a mesh come
            f = f[np.random.default_rng(5).permutation(len(f))]
        half = len(f) // 2
        unseen = (v[f][..., :2] < 1.5).all((1, 2)) if hole else np.zeros(len(f), bool)
        parts = [_cells(v, f[:half], unseen=unseen[:half]), _cells(v, f[half:], unseen=unseen[half:])]
        pages, uv = [p[0] for p in parts], np.concatenate([p[1] for p in parts])
        number = np.repeat([0, 1], [half, len(f) - half])
    else:
        size = 1500
        c = (np.arange(size) + 0.5) / size * SIDE
        x, y = np.meshgrid(c, c[::-1])
        from scipy.interpolate import RegularGridInterpolator

        n = int(np.sqrt(len(v)))
        z = RegularGridInterpolator((v[::n, 1], v[:n, 0]), v[:, 2].reshape(n, n))((y.ravel(), x.ravel()))
        pages = [_pattern(np.column_stack([x.ravel(), y.ravel(), z])).astype(np.uint8).reshape(size, size, 3)]
        uv = (v[f][..., :2] / SIDE)
        number = np.zeros(len(f), int)
    ch = _chunk(tmp_path, v, f, uv, pages, number, "jpg" if hole else "png",  # a JPEG, as in a project: the grey is not
                red=hole)  # flat beside a colour
    return ch, v, f, uv, pages, number


def _chunk(tmp_path: Path, v, f, uv, pages, number, kind: str = "png", red: bool = False, doc=None, label="Saggio"):
    """A chunk (of ``doc``, default a new project) with the mesh ``v``, ``f`` and its texture; ``red``: its vertices."""
    from PIL import Image

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.io.mesh_ply import read_mesh, write_mesh, write_mesh_ply

    if doc is None:
        doc = ppg.Document()
        doc.save(tmp_path / "prova.ppg")
    ch = doc.add_chunk(label)
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    names = [f"model_texture.{kind}"] + [f"model_texture_{k}.{kind}" for k in range(1, len(pages))]
    for name, img in zip(names, pages):
        Image.fromarray(img).save(ch.data_dir / name, quality=92)
    mesh = read_mesh(write_mesh_ply(ch.data_dir / "model.ply", v, f, double=True,
                                    colors=np.full((len(v), 3), (200, 30, 20), np.uint8) if red else None))
    mesh.texcoords = uv.reshape(-1, 6)
    mesh.texnumber = number.astype(np.int32) if len(pages) > 1 else None
    mesh.set_texture_files(names)
    write_mesh(ch.data_dir / "model.ply", mesh)
    ch._set_product("model", ch.data_dir / "model.ply")
    ch._set_product("model_textured", ch.data_dir / names[0])
    return ch


def _flat(size: int = 1500):
    """A flat ground with a block, in faces of 2 m, with an orthophoto as texture: what a simplified model is."""
    g = np.arange(4) * SIDE / 3
    x, y = np.meshgrid(g, g)
    v = np.column_stack([x.ravel(), y.ravel(), np.zeros(16)])
    i = np.arange(16).reshape(4, 4)
    quads = [(i[r, c], i[r, c + 1], i[r + 1, c + 1], i[r + 1, c]) for r in range(3) for c in range(3) if (r, c) != (1, 1)]
    foot = [i[1, 1], i[1, 2], i[2, 2], i[2, 1]]
    v = np.concatenate([v, v[foot] + (0, 0, 0.5)])
    quads += [(foot[k], foot[(k + 1) % 4], 16 + (k + 1) % 4, 16 + k) for k in range(4)] + [(16, 17, 18, 19)]
    f = np.array([t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))])
    at = (np.arange(size) + 0.5) / size * SIDE
    x, y = np.meshgrid(at, at[::-1])
    page = _pattern(np.column_stack([x.ravel(), y.ravel(), np.zeros(size * size)])).astype(np.uint8)
    return v, f, v[f][..., :2] / SIDE, [page.reshape(size, size, 3)], np.zeros(len(f), int)


def _box(size=(2.0, 2.0, 2.0)):
    """A box of twelve faces, each with its own place in the texture."""
    c = np.array([[x, y, z] for z in (0, 1) for y in (0, 1) for x in (0, 1)], float) * size
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    f = np.array([t for a, b, d, e in quads for t in ((a, b, d), (a, d, e))])
    page, uv = _cells(c, f, s=400)
    return c, f, uv, [page], np.zeros(len(f), int)


def _sampled(img, st) -> np.ndarray:
    """The bilinear colour of ``img`` at ``st`` (0-1, from the top left corner)."""
    from pyarchinit_photogrammetry.engine.visibility import sample

    return sample(np.asarray(img), st * [img.shape[1], img.shape[0]]).astype(float)


def _tile(path: Path) -> list[dict]:
    """The primitives of a tile: ``p`` (Z up), ``f``, ``uv`` and ``image`` (its own texture) or ``page``, ``rgb``."""
    from PIL import Image

    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    g, blob = json.loads(data[20:20 + size]), data[28 + size:]

    def view(k):
        w = g["bufferViews"][k]
        return blob[w.get("byteOffset", 0):w.get("byteOffset", 0) + w["byteLength"]]

    def read(k):
        a = g["accessors"][k]
        kind = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]]
        out = np.frombuffer(view(a["bufferView"]), kind)
        out = out.reshape(a["count"], -1)[:, :{"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]]
        return out / np.iinfo(out.dtype).max if a.get("normalized") else out

    out = []
    for prim in (p for m in g["meshes"] for p in m["primitives"]):
        at = prim["attributes"]
        p = read(at["POSITION"]).astype(float)
        one = {"p": np.column_stack([p[:, 0], -p[:, 2], p[:, 1]]), "f": read(prim["indices"]).reshape(-1, 3).astype(int)}
        m = g["materials"][prim["material"]]
        if "TEXCOORD_0" in at:
            one["uv"] = read(at["TEXCOORD_0"]).astype(float)
            tex = m["pbrMetallicRoughness"].get("baseColorTexture")
            if tex is not None:
                image = g["images"][g["textures"][tex["index"]]["source"]]
                one["image"] = np.asarray(Image.open(io.BytesIO(view(image["bufferView"]))).convert("RGB"))
            else:  # a site of before: the page shared by the tiles
                name = path.parent.parent / "textures" / f"page_{m['extras']['page']}.jpg"
                one["image"] = np.asarray(Image.open(name).convert("RGB"))
        else:
            c = read(at["COLOR_0"])[:, :3].astype(float)
            one["rgb"] = np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055) * 255
        out.append(one)
    return out


def _levels(tileset: Path) -> list[list[dict]]:
    """The tiles of every level, the root first (a leaf counts at its own level alone)."""
    out: list[list[dict]] = []

    def walk(node, depth):
        while len(out) <= depth:
            out.append([])
        out[depth].append(node)
        for k in node.get("children") or []:
            walk(k, depth + 1)

    walk(json.loads(tileset.read_text(encoding="utf-8"))["root"], 0)
    return out


def _random(v, f, n: int, seed: int = 1):
    """``n`` random points on the faces, by their area: points, faces, barycentric coordinates."""
    rng = np.random.default_rng(seed)
    t = v[f]
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    i = rng.choice(len(f), n, p=area / area.sum())
    b = rng.dirichlet((1, 1, 1), n)
    return np.einsum("nk,nkj->nj", b, t[i]), i, b


class _Project:
    """The texture of the project: the colour near a point, averaged within a radius."""

    def __init__(self, v, f, uv, pages, number):
        from scipy.spatial import cKDTree

        self.p, i, b = _random(v, f, 1_500_000)
        st = np.einsum("nk,nkj->nj", b, uv[i])
        self.rgb = np.zeros((len(st), 3))
        for k, img in enumerate(pages):
            s = number[i] == k
            self.rgb[s] = _sampled(img, np.column_stack([st[s, 0], 1 - st[s, 1]]))
        self.tree = cKDTree(self.p)

    def at(self, points, radius: float) -> np.ndarray:
        k = int(np.clip(len(self.p) / (2 * SIDE ** 2) * np.pi * radius ** 2, 1, 60))
        near = self.tree.query(points, k=k)[1].reshape(len(points), k)
        return self.rgb[near].mean(1)


def _error(project: _Project, folder: Path, nodes: list[dict], radius: float) -> float:
    """The mean difference of colour (0-255) between the tiles ``nodes`` and the project at random points."""
    out = []
    for k, node in enumerate(nodes):
        for prim in _tile(folder / node["content"]["uri"]):
            p, i, b = _random(prim["p"], prim["f"], max(200, 20_000 // len(nodes)), seed=k)
            if "uv" in prim:
                mine = _sampled(prim["image"], np.einsum("nk,nkj->nj", b, prim["uv"][prim["f"]][i]))
            else:
                mine = np.einsum("nk,nkj->nj", b, prim["rgb"][prim["f"]][i])
            out.append(np.abs(mine - project.at(p, radius)))
    return float(np.concatenate(out).mean())


@pytest.fixture(scope="module", params=["generic", "orthophoto"])
def model(request, tmp_path_factory):
    ch, v, f, uv, pages, number = _model(tmp_path_factory.mktemp(request.param), request.param)
    return ch, _Project(v, f, uv, pages, number), len(f)


@pytest.mark.parametrize("thinned", [False, True])
def test_every_level_has_the_colours_of_the_project(model, tmp_path, thinned):
    """The colour of the tiles at random points of the surface against the texture of the project: near the floor
    (two bilinear samplings and a JPEG) at the finest level, and near the project seen from farther away - its
    texture averaged over a texel - at the coarser ones."""
    from pyarchinit_photogrammetry.io.web import export_3dtiles

    ch, project, faces = model
    path = export_3dtiles(ch, tmp_path / "t", max_faces=6000, origin=(0.0, 0.0, 0.0), texture_size=512,
                          max_total_faces=faces // 3 if thinned else None)
    levels = _levels(path)
    assert len(levels) >= 3
    leaves = [n for level in levels for n in level if not n.get("children")]
    finest = _error(project, path.parent, leaves, 0.0)
    coarse = [_error(project, path.parent, [n for n in level if n.get("children")], 0.012 * 2 ** k)
              for k, level in enumerate(reversed(levels[:-1]))]
    print(f"thinned={thinned}: leaves {finest:.1f}, coarser {[round(c, 1) for c in coarse]}")
    assert finest < (9.0 if thinned else 7.0)
    assert max(coarse) < 16.0


def test_the_tiles_meet_at_every_level(model, tmp_path):
    """The border of a tile is that of its neighbours whatever the level of each: nothing is seen between two tiles.
    Every edge of a cut is the same in the coarse tile and in the fine ones under it."""
    from pyarchinit_photogrammetry.io.web import export_3dtiles

    ch, _project, _faces = model
    path = export_3dtiles(ch, tmp_path / "t", max_faces=6000, origin=(0.0, 0.0, 0.0), texture_size=512)

    def edges(nodes) -> tuple[set, set]:
        """The edges of the tiles together (pairs of points), and those of one face only, not on the edge of the model."""
        tiles = [_tile(path.parent / n["content"]["uri"])[0] for n in nodes]
        corners = np.concatenate([t["p"][t["f"]] for t in tiles])
        p, inv = np.unique(corners.reshape(-1, 3), axis=0, return_inverse=True)
        f = inv.reshape(-1, 3)
        e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
        e, n = np.unique(e, axis=0, return_counts=True)
        inside = ((p[:, :2] > 0.05) & (p[:, :2] < SIDE - 0.05)).all(1)
        out = [tuple(map(tuple, p[x])) for x in e]
        return set(out), {x for x, k, i in zip(out, n, inside[e].all(1)) if k == 1 and i}

    def leaves(node) -> list[dict]:
        return [x for k in node["children"] for x in leaves(k)] if node.get("children") else [node]

    coarse = [n for level in _levels(path)[1:] for n in level if n.get("children")]
    assert coarse
    for node in coarse:
        _all, border = edges(leaves(node))
        assert len(border) > 50 and border <= edges([node])[0]


@pytest.mark.parametrize("thinned", [False, True])
def test_a_face_no_photo_saw_has_the_colour_of_its_vertices(tmp_path, thinned):
    """The texture of the project is a flat grey there: the colours of the points the model is made of say more."""
    from pyarchinit_photogrammetry.io.web import export_3dtiles

    ch, _v, f, _uv, _pages, _number = _model(tmp_path, "generic", hole=True)
    path = export_3dtiles(ch, tmp_path / "t", max_faces=6000, origin=(0.0, 0.0, 0.0), texture_size=512,
                          max_total_faces=len(f) // 3 if thinned else None)
    for level in _levels(path):
        got = []
        for node in level:
            prim, = _tile(path.parent / node["content"]["uri"])
            p, i, b = _random(prim["p"], prim["f"], 20_000)
            rgb = _sampled(prim["image"], np.einsum("nk,nkj->nj", b, prim["uv"][prim["f"]][i]))
            got.append(rgb[(p[:, :2] > 0.2).all(1) & (p[:, :2] < 1.3).all(1)])
        got = np.concatenate(got)
        assert len(got) == 0 or (np.abs(got - (200, 30, 20)).max(1) < 25).mean() > 0.97


def test_the_size_of_a_tile_and_of_its_texel(model, tmp_path):
    """No texture is larger than asked (its memory on a graphics card is bounded), each tile has one of its own and no
    page is shared; a coarser texel gives a lighter model and is the one written."""
    from pyarchinit_photogrammetry.io.web import export_3dtiles

    ch, _project, _faces = model

    def built(name, **kw):
        path = export_3dtiles(ch, tmp_path / name, max_faces=6000, origin=(0.0, 0.0, 0.0), texture_size=512, **kw)
        for level in _levels(path):
            for node in level:
                prim, = _tile(path.parent / node["content"]["uri"])
                assert max(prim["image"].shape[:2]) <= 512 and prim["uv"].min() >= 0 and prim["uv"].max() <= 1
        assert not (path.parent / "textures").exists()
        return json.loads(path.read_text(encoding="utf-8"))["extras"]["texel"], sum(
            p.stat().st_size for p in path.parent.rglob("*.glb"))

    texel, size = built("fine")
    coarse, less = built("coarse", texel=3 * texel)
    assert 2.5 * texel < coarse <= 3.5 * texel and less < size


def test_a_layout_never_goes_out_of_its_texture():
    """A face longer than a texture is laid smaller, not cut off at the edge of the image."""
    from pyarchinit_photogrammetry.io.tile_texture import layout

    v = np.array([[0, 0, 0], [6, 0, 0], [6, 0.3, 0], [0, 0.3, 0]], float)
    lay = layout(v, np.array([[0, 1, 2], [0, 2, 3]]), 0.005, 256)
    assert lay.uv.min() >= 0 and lay.uv[..., 0].max() <= lay.width <= 256 and lay.uv[..., 1].max() <= lay.height <= 256
    assert 6 / 256 < lay.texel < 1.15 * 6 / 256


@pytest.mark.parametrize("shape", [_flat, _box])
def test_faces_longer_than_a_tile(tmp_path, shape):
    """A model of few large faces (a simplified one, a box) is as sharp as any other: its faces are cut for the tiles,
    along the edge they share (a closed box stays closed), and not more than the tiles need."""
    from pyarchinit_photogrammetry.io.tile_texture import native_texel
    from pyarchinit_photogrammetry.io.web import export_3dtiles

    v, f, uv, pages, number = shape()
    ch = _chunk(tmp_path, v, f, uv, pages, number)
    path = export_3dtiles(ch, tmp_path / "t", max_faces=6000, origin=(0.0, 0.0, 0.0), texture_size=256)
    leaves = [n for level in _levels(path) for n in level if not n.get("children")]
    assert _error(_Project(v, f, uv, pages, number), path.parent, leaves, 0.0) < 7.0
    native = native_texel(v, f, uv, None, [p.shape[1::-1] for p in pages])
    assert json.loads(path.read_text(encoding="utf-8"))["extras"]["texel"] < 1.1 * native
    tiles = [_tile(path.parent / n["content"]["uri"])[0] for n in leaves]
    p, inv = np.unique(np.concatenate([t["p"][t["f"]] for t in tiles]).reshape(-1, 3), axis=0, return_inverse=True)
    cut = inv.reshape(-1, 3)
    assert len(f) < len(cut) < 10_000
    if shape is _box:
        e = np.sort(np.concatenate([cut[:, [0, 1]], cut[:, [1, 2]], cut[:, [2, 0]]]), axis=1)
        assert set(np.unique(e, axis=0, return_counts=True)[1].tolist()) == {2}


def _uneven(kind: str):
    """A ground whose texture is not equally dense: the generic mapping gives every face the same pixels. ``corner``: a
    rough corner (x, y under 1.5 m) has faces six times smaller than the rest; ``stray``: one wrong triangle 30 m long
    over an even ground. Returns the mesh with its texture and the faces that must lose nothing."""
    from scipy.spatial import Delaunay

    if kind == "stray":
        v, f = _surface(0.04)
        v = np.concatenate([v, [[-12.0, 1.0, 3.0], [18.0, 1.5, 3.0], [3.0, 31.0, 4.0]]])
        f = np.concatenate([f, [[len(v) - 3, len(v) - 2, len(v) - 1]]])
        fine = np.arange(len(f)) < len(f) - 1
    else:
        g, h = np.arange(0, 6.01, 0.06), np.arange(0, 1.5, 0.01)
        p = np.concatenate([np.array(np.meshgrid(a, a)).reshape(2, -1).T for a in (g, h)])
        p = p[(np.arange(len(p)) >= len(g) ** 2) | (p >= 1.5 - 1e-9).any(1)]
        f = Delaunay(p).simplices
        v = np.column_stack([p, 0.03 * np.sin(5 * p[:, 0]) * np.cos(4 * p[:, 1])])
        fine = (p[f] < 1.45).all((1, 2))
    page, uv = _cells(v, f)
    return v, f, uv, [page], np.zeros(len(f), int), fine


@pytest.mark.parametrize("thinned", [False, True])
@pytest.mark.parametrize("kind", ["corner", "stray"])
def test_a_part_with_a_denser_texture_keeps_it(tmp_path, kind, thinned):
    """Every part of the surface has the texel the project has there, not the mean of the model; the pixels
    together are those of the project, and nothing is said of a texture that lost nothing."""
    from pyarchinit_photogrammetry.io.tile_texture import native_texel, surface
    from pyarchinit_photogrammetry.io.web import export_3dtiles

    *mesh, fine = _uneven(kind)
    v, f, uv, pages, number = mesh
    ch = _chunk(tmp_path, *mesh)
    sizes = [p.shape[1::-1] for p in pages]
    theirs = native_texel(v, f[fine], uv[fine], None, sizes)
    path = export_3dtiles(ch, tmp_path / "t", max_faces=20_000, origin=(0.0, 0.0, 0.0), texture_size=512,
                          max_total_faces=int(0.7 * len(f)) if thinned else None)
    area = texels = pixels = 0.0
    for node in (n for level in _levels(path) for n in level if not n.get("children")):
        prim, = _tile(path.parent / node["content"]["uri"])
        t = prim["uv"][prim["f"]] * prim["image"].shape[1::-1]
        d1, d2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        px, m2 = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / 2, surface(prim["p"], prim["f"])
        c = prim["p"][prim["f"]]
        on = (c[..., :2] < 1.4).all((1, 2)) if kind == "corner" else (c[..., 2] < 2).all(1)
        area, texels, pixels = area + m2[on].sum(), texels + px[on].sum(), pixels + px.sum()
    mine = np.sqrt(area / texels)
    print(f"{kind} thinned={thinned}: {1000 * mine:.2f} mm for {1000 * theirs:.2f}")
    assert mine < 1.2 * theirs
    average = native_texel(v, f, uv, None, sizes)
    assert pixels < 1.25 * surface(v, f).sum() / average ** 2
    extras = json.loads(path.read_text(encoding="utf-8"))["extras"]
    assert extras["texel"] == pytest.approx(average, rel=0.1) and extras["enlarged"] < 1.05


@pytest.mark.parametrize("gap", [0.0, 1e-12, 1e-9, 1e-6])
def test_a_face_of_no_size_takes_no_texels(gap):
    """A face whose corners are in one place, or as good as, with its own cell in the texture: the others keep their detail
    (one had taken it all, and the model was published dark)."""
    from pyarchinit_photogrammetry.io.tile_texture import sizes_of_texels

    v, f = _surface()
    st = np.tile([[0.0, 0.0], [10.0, 0.0], [0.0, 10.0]], (len(f), 1, 1))
    alone = sizes_of_texels(v, f, st, 0.01)
    if gap:
        corners = v[200] + gap * np.eye(3)
        v, face = np.vstack([v, corners]), np.arange(len(v), len(v) + 3)
    else:
        face = np.full(3, 200)
    f, st = np.vstack([f, face[None]]), np.concatenate([st, st[:1]])
    assert np.allclose(sizes_of_texels(v, f, st, 0.01)[:-1], alone, rtol=0.05)


@pytest.mark.parametrize("value", [np.nan, np.inf, 1000.0])
def test_a_wrong_texture_coordinate_is_of_one_face(tmp_path, value):
    """One corner without a coordinate, or with one far out of the page, as an imported model may have: the site is made,
    and the other faces keep their colours."""
    from pyarchinit_photogrammetry.io.web import export_3dtiles

    v, f = _surface()
    page, uv = _cells(v, f)
    wrong = uv.copy()
    wrong.reshape(-1, 3, 2)[300, 1] = value
    ch = _chunk(tmp_path, v, f, wrong, [page], np.zeros(len(f), int))
    path = export_3dtiles(ch, tmp_path / "t", max_faces=6000, origin=(0.0, 0.0, 0.0), texture_size=512)
    leaves = [n for level in _levels(path) for n in level if not n.get("children")]
    assert _error(_Project(v, f, uv, [page], np.zeros(len(f), int)), path.parent, leaves, 0.0) < 7.0


def test_cutting_long_faces():
    """Every piece is where its corners in the face it comes from say, the area is the same, and a surface that would
    take too many pieces is cut less."""
    from pyarchinit_photogrammetry.io.tile_texture import shortened, surface

    v, f, *_ = _flat()
    new, g, parent, at = shortened(v, f, 0.5)
    assert np.allclose(np.einsum("nck,nkj->ncj", at, v[f[parent]]), new[g])
    assert surface(new, g).sum() == pytest.approx(surface(v, f).sum())
    assert np.bincount(parent, surface(new, g)) == pytest.approx(surface(v, f))
    assert max(np.linalg.norm(new[g] - new[g[:, [1, 2, 0]]], axis=2).ravel()) <= 0.5
    assert np.array_equal(shortened(v, f, 5.0)[1], f)
    assert len(f) < len(shortened(v, f, 1e-4, most=1000)[1]) <= len(f) + 1000


# ------------------------------------------------------------------------------------------------ in the page
def _as_before(site: Path) -> None:
    """The model of ``site`` written as the sites built up to 2.5.0 have it: the textures are pages beside the tiles
    (``extras.textures``), a tile names its page in ``extras.page`` of its material."""
    folder, = (site / "data").glob("model-*")
    (folder / "textures").mkdir()
    names = []
    for path in sorted((folder / "tiles").glob("*.glb")):
        data = path.read_bytes()
        size = struct.unpack_from("<I", data, 12)[0]
        g, blob = json.loads(data[20:20 + size]), data[28 + size:]
        view = g["bufferViews"][g["images"][0]["bufferView"]]
        names.append(f"textures/page_{len(names)}.jpg")
        (folder / names[-1]).write_bytes(blob[view["byteOffset"]:view["byteOffset"] + view["byteLength"]])
        for key in ("images", "textures", "samplers"):
            del g[key]
        del g["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]
        g["materials"][0]["extras"] = {"page": len(names) - 1}
        text = json.dumps(g).encode()
        text += b" " * (-len(text) % 4)
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(blob))
                         + struct.pack("<I4s", len(text), b"JSON") + text
                         + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
    tileset = json.loads((folder / "tileset.json").read_text(encoding="utf-8"))
    tileset["extras"] = {"textures": names}
    (folder / "tileset.json").write_text(json.dumps(tileset), encoding="utf-8")


_SHOWN = """(() => {
  const m = ppgSite.state.view3d.models.find((x) => x.tiles);
  const maps = [];
  m.holder.traverse((o) => { if (o.isMesh) maps.push(o.material.map && o.material.map.image ? o.material.map.image.width : 0); });
  const cache = m.tiles.lruCache;
  let used = 0;
  for (const t of cache.itemList) used += cache.getMemoryUsage(t);
  return {maps, used, most: cache.maxBytesSize, error: m.tiles.errorTarget};
})()"""


@pytest.mark.parametrize("before", [False, True])
def test_the_page_shows_the_texture_within_its_memory(tmp_path, before):
    """The model in the page has its textures, in a site of now and in one built before; with little memory the view
    is refined less, and settles with what it loaded under the limit."""
    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    ch, *_ = _model(tmp_path, "generic")
    ch.document.save()
    site = ch.document.export_site(tmp_path / "site", title="Prova", products=["model"], model_faces=6000,
                                   model_texture=512).parent
    if before:
        _as_before(site)
    browser = Browser(executable, tmp_path / "profilo", size=(1000, 700))
    try:
        with _serving(site) as port:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            browser.js("document.getElementById('tab-3d').click()")
            browser.wait("ppgSite.state.view3d && ppgSite.state.view3d.ready()", 60)
            shown = browser.js(_SHOWN)
            assert shown["maps"] and min(shown["maps"]) > 1, shown
            assert shown["used"] <= shown["most"] <= 600e6
            if not before:
                # little memory, and a target that asks for all the finest tiles
                browser.js("""(() => { const v = ppgSite.state.view3d; const m = v.models.find((x) => x.tiles);
                  m.tiles.lruCache.minBytesSize = 4e6; m.tiles.lruCache.maxBytesSize = 6e6;
                  v.camera.position.sub(v.controls.target).multiplyScalar(0.35).add(v.controls.target);
                  v.controls.update(); })()""")
                browser.wait("(() => { const v = ppgSite.state.view3d, m = v.models.find((x) => x.tiles);"
                             " return m.tiles.errorTarget > 16 && v.ready(); })()", 60)
                shown = browser.js(_SHOWN)
                assert shown["used"] <= 6e6 * 1.3 and min(shown["maps"]) > 1, shown
            assert not browser.errors, browser.errors
    finally:
        browser.close()


def test_a_hidden_date_gives_its_memory_to_the_one_shown(tmp_path):
    """Two dates in the page, with memory for the tiles of one: each alone is as sharp as if the other were not there,
    whichever was shown before, and comes back whole."""
    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    ch, *mesh = _model(tmp_path, "generic")
    _chunk(tmp_path, *mesh, doc=ch.document, label="Dopo")
    ch.document.save()
    site = ch.document.export_site(tmp_path / "site", title="Prova", products=["model"], model_faces=6000,
                                   model_texture=256).parent
    browser = Browser(executable, tmp_path / "profilo", size=(1000, 700))
    ready = "ppgSite.state.view3d && ppgSite.state.view3d.ready()"
    try:
        with _serving(site) as port:
            browser.call("Page.addScriptToEvaluateOnNewDocument", {"source": """window.warned = [];
              console.warn = (...a) => window.warned.push(a.join(' '));"""})
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            browser.js("document.getElementById('tab-3d').click()")
            browser.wait(ready, 60)
            browser.js("""(() => { const v = window.v = ppgSite.state.view3d;
              window.only = (shown) => { // the switches of the page, then a small memory
                v.models.forEach((m, k) => v.setVisible(k, shown.includes(k)));
                const cache = v.models[0].tiles.lruCache;
                cache.minBytesSize = 4e6; cache.maxBytesSize = 5e6; };
              only([0]);  // the other has its first tiles alone
              v.camera.position.sub(v.controls.target).multiplyScalar(0.35).add(v.controls.target);
              v.controls.update(); })()""")

            def shown(*which) -> list:
                import time

                browser.js(f"only({list(which)})")
                time.sleep(1.0)
                browser.wait(ready, 60)
                return browser.js(f"""v.models.filter((m, k) => {list(which)}.includes(k)).map((m) =>
                  [m.tiles.errorTarget, m.tiles.visibleTiles.size])""")

            # whatever is kept of a date hidden before, the next one has the memory of one
            seen = [shown(*k)[0] for k in ((0,), (1,), (0,), (1,))]
            errors, tiles = np.array(seen).T
            assert errors.max() < 2 * errors.min() and tiles.min() > 1, seen
            shown(0, 1)
            assert shown(0)[0][0] < 2 * errors.min()
            assert not [w for w in browser.js("warned") if "Priority" in w]  # nothing said of the queues
            # a lost graphics context comes back with the same background
            browser.js("""(() => { only([]); const gl = v.renderer.getContext();
              const lose = gl.getExtension('WEBGL_lose_context');
              v.renderer.domElement.addEventListener('webglcontextrestored', () => { window.back = true; });
              v.renderer.domElement.addEventListener('webglcontextlost', () => setTimeout(() => lose.restoreContext(), 100));
              lose.loseContext(); })()""")
            browser.wait("window.back === true", 20)
            assert browser.js("""new Promise((done) => requestAnimationFrame(() => { v.renderer.render(v.scene, v.camera);
              const gl = v.renderer.getContext(), p = new Uint8Array(4);
              gl.readPixels(2, 2, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p); done([...p]); }))""") == [0xdf, 0xe3, 0xe6, 255]
            assert not browser.errors, browser.errors
    finally:
        browser.close()


def test_models_over_the_memory_settle(tmp_path):
    """Models that do not fit together are refined less, once: with the camera still nothing more is asked for, though
    the last digits of its place change at every frame, as the controls leave them."""
    import time

    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    ch, *mesh = _model(tmp_path, "generic")
    for k in range(2):
        _chunk(tmp_path, *mesh, doc=ch.document, label=f"Dopo {k}")
    ch.document.save()
    site = ch.document.export_site(tmp_path / "site", title="Prova", products=["model"], model_faces=6000,
                                   model_texture=256).parent
    browser = Browser(executable, tmp_path / "profilo", size=(1000, 700))
    try:
        with _serving(site) as port:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            browser.js("document.getElementById('tab-3d').click()")
            browser.wait("ppgSite.state.view3d && ppgSite.state.view3d.ready()", 60)
            browser.js("""(() => { const v = window.v = ppgSite.state.view3d;
              const cache = v.models[0].tiles.lruCache;
              cache.minBytesSize = 3e6; cache.maxBytesSize = 4e6;
              v.camera.position.sub(v.controls.target).multiplyScalar(0.35).add(v.controls.target);
              const update = v.controls.update.bind(v.controls);
              let sign = 1;
              v.controls.update = (...a) => { const r = update(...a);
                v.camera.position.multiplyScalar(1 + (sign = -sign) * 4e-16); return r; };
              })()""")
            time.sleep(1.0)
            browser.wait("v.ready()", 30)
            assert browser.js("Math.max(...v.models.map((m) => m.tiles.errorTarget))") > 16  # they did not fit
            time.sleep(0.5)
            before = len(browser.requests)
            states = []
            for _ in range(20):
                time.sleep(0.15)
                states.append(browser.js("v.ready()"))
            assert all(states) and len(browser.requests) == before, (states, len(browser.requests) - before)
            # another view is another matter: the error starts again from the finest
            browser.js("v.camera.position.z += 0.5; v.models.forEach((m) => { m.least = 400; })")
            time.sleep(0.5)
            assert browser.js("Math.max(...v.models.map((m) => m.least))") < 400
            assert not browser.errors, browser.errors
    finally:
        browser.close()


# ------------------------------------------------------------------------------------------------ what the build says
def _site(ch, folder, **kw):
    ch.document.save()
    path = ch.document.export_site(folder, title="Prova", products=["model"], **kw)
    manifest = json.loads(path.read_text(encoding="utf-8"))
    return manifest, manifest["chunks"][0]["layers"][0]


def test_why_a_texture_is_coarser(tmp_path, monkeypatch):
    """The size of a texel of the site is the mean over the surface, the largest beside it when it is another matter,
    and the reason is the true one: the budget, or the tiles."""
    from pyarchinit_photogrammetry.io import tile_texture

    ch = _chunk(tmp_path, *_box())
    manifest, layer = _site(ch, tmp_path / "a", model_texture=256)
    assert manifest["build"]["reduced"] == [] and "texel_max_mm" not in layer
    manifest, layer = _site(ch, tmp_path / "b", model_texture=256, budget_mb=1.4)
    one, = manifest["build"]["reduced"]
    assert one["why"] == "budget" and one["to"] == layer["texel_mm"] > one["from"]
    assert any("the size budget" in n for n in manifest["build"]["notes"])
    monkeypatch.setattr(tile_texture, "MOST_CUTS", 0)  # a surface too large to be cut as it should
    manifest, layer = _site(ch, tmp_path / "c", model_texture=256)
    one, = manifest["build"]["reduced"]
    assert one["why"] == "tile" and one["to"] == layer["texel_mm"] > 1.05 * one["from"]
    assert any("the largest texture of a tile" in n for n in manifest["build"]["notes"])


@pytest.mark.parametrize("how", ["missing", "broken", "cut short"])
@pytest.mark.parametrize("page", [0, 1])
def test_a_texture_that_cannot_be_read(tmp_path, how, page):
    """The site is built with the colours of the vertices, and says which file."""
    ch, *_ = _model(tmp_path, "generic", hole=True)
    name = ["model_texture.jpg", "model_texture_1.jpg"][page]
    path = ch.data_dir / name
    if how == "missing":
        path.unlink()
    else:
        path.write_bytes(b"nothing" if how == "broken" else path.read_bytes()[:20_000])
    manifest, layer = _site(ch, tmp_path / "site")
    assert layer["textured"] is False and "texel_mm" not in layer
    assert [n for n in manifest["build"]["notes"] if name in n and n.startswith("Saggio: ")], manifest["build"]["notes"]
    manifest, _layer = _site(ch, tmp_path / "plain", model_texture=None)
    assert not any(name in n for n in manifest["build"]["notes"])  # not asked for, nothing to say


def test_the_tiles_of_another_build_have_another_address(tmp_path):
    """A browser keeps the data of a site for an hour: it must not put the tiles of a build under the tileset of
    the next. The same model built again keeps its address: nothing is sent again."""
    ch = _chunk(tmp_path, *_box())
    urls = [_site(ch, tmp_path / str(k), model_texture=side)[1]["url"] for k, side in enumerate((256, 256, 512))]
    assert urls[0] == urls[1] != urls[2]
    for k, url in enumerate(urls):
        assert (tmp_path / str(k) / url).is_file() and len(list((tmp_path / str(k) / "data").iterdir())) == 1


def test_a_small_texture_is_refused(tmp_path):
    ch = _chunk(tmp_path, *_box())
    for side in (1, 255, -5):
        with pytest.raises(ValueError, match="256"):
            _site(ch, tmp_path / "site", model_texture=side)
    assert not (tmp_path / "site").exists()


def test_a_build_stopped_in_the_model_is_built_again(tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.io import site, web

    ch = _chunk(tmp_path, *_box())

    def stop(*_a, **_k):
        raise KeyboardInterrupt

    with monkeypatch.context() as m, pytest.raises(KeyboardInterrupt):
        m.setattr(web, "_glb", stop)
        _site(ch, tmp_path / "site")
    assert (tmp_path / "site" / "data").is_dir() and not (tmp_path / "site" / "site.json").exists()
    assert site.folder_kind(tmp_path / "site") == "site"
    _site(ch, tmp_path / "site")
    assert not [p.name for p in (tmp_path / "site").iterdir() if p.name.startswith(".ppg-site-b")]
