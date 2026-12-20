"""The looks of the reconstructive hypotheses in the published site (:mod:`..io.site_reconstructions`): a GLB and a
plan image made in blender-em, checked against their volume and the caps, cleaned of every name and metadata, and
placed in the frame of the site. The looks here are made in the test (invented data)."""
from __future__ import annotations

import io
import json
import os
import shutil
import struct

import numpy as np
import pytest

from pyarchinit_photogrammetry.io import site_reconstructions, site_volumes
from test_site_golden import GOLDEN_VOLUMES, _digests, _volumes_document

FAKE = "Nome Finto"


def _jpeg(side: int) -> bytes:
    """A JPEG of ``side`` px with EXIF that names a person."""
    from PIL import Image

    im = Image.new("RGB", (side, side), (180, 150, 110))
    exif = Image.Exif()
    exif[0x013B] = FAKE  # Artist
    exif[0x010E] = "/Users/finto/scavo/texture.jpg"  # ImageDescription
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90, exif=exif)
    return out.getvalue()


def _png(side: int = 512) -> bytes:
    """A transparent PNG of ``side`` px with a text chunk that names a person."""
    from PIL import Image, PngImagePlugin

    im = Image.new("RGBA", (side, side), (200, 180, 150, 128))
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", FAKE)
    out = io.BytesIO()
    im.save(out, "PNG", pnginfo=info)
    return out.getvalue()


def _pad(b: bytes, fill: bytes = b"\0") -> bytes:
    return b + fill * (-len(b) % 4)


def _look_glb(bounds, origin, side: int = 512, subdivide: int = 0) -> bytes:
    """A textured box over ``bounds`` (world, Z up) as Blender exports it: Y up, positions relative to ``origin``,
    a JPEG with EXIF, names and ``extras`` that name a person."""
    import trimesh

    mesh = trimesh.creation.box(bounds=bounds)
    for _ in range(subdivide):
        mesh = mesh.subdivide()
    v = np.asarray(mesh.vertices, float) - np.asarray(origin, float)
    pos = np.column_stack([v[:, 0], v[:, 2], -v[:, 1]]).astype(np.float32)
    lo, hi = mesh.vertices.min(0), mesh.vertices.max(0)
    uv = ((mesh.vertices[:, :2] - lo[:2]) / (hi[:2] - lo[:2])).astype(np.float32)
    idx = np.asarray(mesh.faces, np.uint32).ravel()
    image = _jpeg(side)
    parts = [idx.tobytes(), pos.tobytes(), uv.tobytes(), image]
    views, blob = [], b""
    for p in parts:
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(p)})
        blob += _pad(p)
    gltf = {
        "asset": {"version": "2.0", "generator": "Khronos glTF Blender I/O", "copyright": FAKE,
                  "extras": {"autore": FAKE}},
        "extras": {"autore": FAKE, "file": "/Users/finto/scavo/ipotesi.blend"},
        "scene": 0, "scenes": [{"name": FAKE, "nodes": [0]}],
        "nodes": [{"name": f"Ipotesi di {FAKE}", "mesh": 0, "extras": {"autore": FAKE}}],
        "meshes": [{"name": FAKE, "primitives": [{"attributes": {"POSITION": 1, "TEXCOORD_0": 2}, "indices": 0,
                                                  "material": 0}]}],
        "materials": [{"name": FAKE, "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
        "textures": [{"source": 0}],
        "images": [{"name": "/Users/finto/scavo/texture.jpg", "bufferView": 3, "mimeType": "image/jpeg"}],
        "accessors": [
            {"bufferView": 0, "componentType": 5125, "count": int(idx.size), "type": "SCALAR"},
            {"bufferView": 1, "componentType": 5126, "count": len(pos), "type": "VEC3",
             "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
            {"bufferView": 2, "componentType": 5126, "count": len(uv), "type": "VEC2"}],
        "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    text = _pad(json.dumps(gltf).encode("utf-8"), b" ")
    total = 12 + 8 + len(text) + 8 + len(blob)
    return (struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


def _parse(data: bytes) -> tuple[dict, bytes]:
    size = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + size]), data[20 + size + 8:]


def _give_look(ch, entry: dict, *, side: int = 512, subdivide: int = 0, origin=True, png_side: int = 512,
               relative: bool = True):
    """Turn ``entry`` into a hypothesis (USVs) with a look over its own volume (``relative``: its positions
    relative to an origin, else world coordinates and no ``origin``)."""
    import trimesh

    entry["tipo"] = "USVs"
    entry["name"] = f"USVs{entry['us']}"
    mesh = trimesh.load(str(site_volumes.path(ch, entry)), force="mesh")
    lo, hi = mesh.bounds
    world_origin = [float(lo[0]) - 0.25, float(lo[1]) - 0.5, float(lo[2])] if relative else [0.0, 0.0, 0.0]
    origin = origin and relative
    folder = ch.data_dir / "proxies" / "looks"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"ipotesi_{entry['us']}"
    (folder / f"{name}.glb").write_bytes(_look_glb(mesh.bounds, world_origin, side=side, subdivide=subdivide))
    (folder / f"{name}.png").write_bytes(_png(png_side))
    look = {"model": f"looks/{name}.glb", "plan": f"looks/{name}.png",
            "plan_bounds": [float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])], "epoch": "Fase 1",
            "version": 1}
    if origin:
        look["origin"] = world_origin
    entry["look"] = look
    return entry


def _doc(tmp_path, *, both: bool = False, **kw):
    doc = _volumes_document(tmp_path / "progetto")
    ch = doc.chunk
    entries = ch.meta["proxies"]
    _give_look(ch, entries[1], **kw)
    if both:
        _give_look(ch, entries[0])
    doc.save()
    return doc, ch


def _build(doc, folder, products=("units", "proxies", "looks")):
    path = doc.export_site(folder, products=products)
    return path.parent, json.loads(path.read_text(encoding="utf-8"))


def _volumes(site) -> dict:
    return {v["key"]: v for v in json.loads((site / "data" / "proxies.json").read_text(encoding="utf-8"))["volumes"]}


def _node_box(gltf, blob, node_index, translation=(0.0, 0.0, 0.0)):
    """The box (Y up) of the positions of the mesh of a node, moved by ``translation``."""
    node = gltf["nodes"][node_index]
    acc = gltf["accessors"][gltf["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
    view = gltf["bufferViews"][acc["bufferView"]]
    v = np.frombuffer(blob, np.float32, acc["count"] * 3,
                      view.get("byteOffset", 0) + acc.get("byteOffset", 0)).reshape(-1, 3)
    v = v.astype(float) + np.asarray(translation, float)
    return v.min(0), v.max(0)


def _no_leak(data: bytes):
    for word in (FAKE.encode(), b"extras", b"Exif", b"/Users", b"finto", b"Blender", b"ipotesi_", b"copyright",
                 b"xmp", b"VENDOR"):
        assert word not in data, word


def test_look_in_the_frame_of_the_site(tmp_path):
    from PIL import Image

    doc, ch = _doc(tmp_path)
    site, manifest = _build(doc, tmp_path / "site")
    layers = {x["id"]: x for x in manifest["chunks"][0]["layers"]}
    ids = [x["id"] for x in manifest["chunks"][0]["layers"]]
    assert ids.index("volumes") < ids.index("looks")
    layer = layers["looks"]
    assert layer == {"id": "looks", "type": "looks", "url": "data/looks.json",
                     "title": {"it": "Ricostruzione", "en": "Reconstruction"}, "visible": False, "count": 1}
    looks = json.loads((site / "data" / "looks.json").read_text(encoding="utf-8"))["looks"]
    assert len(looks) == 1
    look = looks[0]
    assert set(look) == {"key", "model", "plan", "bounds", "footprint", "group", "record"}
    assert look["key"] == "USVs14" and look["model"] == "data/looks/1.glb" and look["plan"] == "data/looks/1.png"
    assert sorted(p.name for p in (site / "data" / "looks").iterdir()) == ["1.glb", "1.png"]
    volumes = _volumes(site)
    assert volumes["USVs14"]["look"] is True and volumes["USVs14"]["virtual"] is True
    assert "look" not in volumes["US12"]

    # the box of the look on the volume of proxies.glb, within 1 mm
    gltf, blob = _parse((site / "data" / "looks" / "1.glb").read_bytes())
    root = gltf["nodes"][gltf["scenes"][gltf.get("scene", 0)]["nodes"][0]]
    assert gltf["scenes"][gltf.get("scene", 0)]["nodes"] == [len(gltf["nodes"]) - 1]
    assert root["name"] == "USVs14" and len(root["children"]) == 1
    lo, hi = _node_box(gltf, blob, root["children"][0], root["translation"])
    vg, vblob = _parse((site / "data" / "proxies.glb").read_bytes())
    target = next(i for i, n in enumerate(vg["nodes"]) if n.get("name") == "USVs14")
    vlo, vhi = _node_box(vg, vblob, target)
    assert np.allclose(lo, vlo, atol=0.001) and np.allclose(hi, vhi, atol=0.001)
    assert gltf["asset"] == {"version": "2.0", "generator": site_reconstructions.GENERATOR}
    assert all(abs(t) < 100 for t in root["translation"])  # the local frame: no true coordinate
    assert all(abs(x) < 100 for x in look["bounds"])
    for kind in ("nodes", "meshes", "materials", "images", "scenes"):
        assert all("name" not in x for x in gltf[kind] if x is not root), kind
    # the plan in the site frame: the box of the volume in plan, shifted as the units
    units = json.loads((site / "data" / "units.geojson").read_text(encoding="utf-8"))["features"]
    unit14 = np.asarray(next(f for f in units if f["properties"]["us"] == "14")["geometry"]["coordinates"][0])
    assert look["bounds"] == pytest.approx([unit14[:, 0].min(), unit14[:, 1].min(),
                                            unit14[:, 0].max(), unit14[:, 1].max()], abs=1e-4)
    # no polygon of type USVs: the outline of the volume in plan
    ring = np.asarray(look["footprint"]["coordinates"][0])
    assert look["footprint"]["type"] == "Polygon"
    assert ring[:, 0].min() == pytest.approx(look["bounds"][0], abs=0.011)
    assert ring[:, 1].max() == pytest.approx(look["bounds"][3], abs=0.011)
    # cleaned: no extras, no names of people, no EXIF, no path, no text chunk in the PNG
    glb = (site / "data" / "looks" / "1.glb").read_bytes()
    png = (site / "data" / "looks" / "1.png").read_bytes()
    _no_leak(glb)
    _no_leak(png)
    image = gltf["images"][0]
    view = gltf["bufferViews"][image["bufferView"]]
    with Image.open(io.BytesIO(blob[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]])) as im:
        assert im.size == (512, 512) and not im.getexif() and image["mimeType"] == "image/jpeg"
    with Image.open(io.BytesIO(png)) as im:
        assert im.size == (512, 512) and im.mode == "RGBA" and not im.text and not im.getexif()
    for p in (site / "data").rglob("*"):
        if p.is_file():
            data = p.read_bytes()
            assert b"/Users" not in data and str(tmp_path).encode() not in data and FAKE.encode() not in data, p


def test_looks_under_the_caps(tmp_path, monkeypatch):
    for n, kw in enumerate(({"side": 4098}, {"subdivide": 6}, {"png_side": 4098})):
        doc, _ch = _doc(tmp_path / str(n), **kw)
        site, manifest = _build(doc, tmp_path / str(n) / "site")
        volumes = _volumes(site)
        assert "USVs14" in volumes and "look" not in volumes["USVs14"], kw
        assert not (site / "data" / "looks").exists()
        assert all(x["id"] != "looks" for x in manifest["chunks"][0]["layers"])
        assert any("USVs14" in note and "look left out" in note for note in manifest["build"]["notes"]), kw

    # the budget of a chunk: one look fits, the second is left out
    doc, ch = _doc(tmp_path / "budget", both=True)
    notes: list[str] = []
    loaded = site_volumes.load(ch, notes)
    from pyarchinit_photogrammetry.io.site import _Shift

    prepared = site_volumes.prepare(ch, loaded, _Shift(), "local", str, notes)
    checked = site_reconstructions.check(ch, prepared["kept"], notes)
    assert len(checked) == 2
    monkeypatch.setattr(site_reconstructions, "CHUNK_LOOK_BYTES", len(checked[0]["glb"]) + len(checked[0]["png"]))
    site, manifest = _build(doc, tmp_path / "budget" / "site")
    volumes = _volumes(site)
    first, second = (checked[0]["entry"]["name"], checked[1]["entry"]["name"])
    assert volumes[first]["look"] is True and "look" not in volumes[second]
    looks = json.loads((site / "data" / "looks.json").read_text(encoding="utf-8"))["looks"]
    assert [x["key"] for x in looks] == [first]
    assert any(second in note and "look left out" in note for note in manifest["build"]["notes"])


def test_large_looks_fit_the_memory_of_a_tablet(tmp_path, monkeypatch):
    """A texture over 1024 pixels goes as it is; the looks of a chunk that together have too many pixels for the
    graphics card of a tablet have the largest halved, with a note."""
    doc, _ch = _doc(tmp_path, both=True, side=2048)

    def sides(site) -> list[int]:
        return sorted(site_reconstructions._texture_side(p.read_bytes()) for p in (site / "data/looks").glob("*.glb"))

    site, manifest = _build(doc, tmp_path / "site")
    assert sides(site) == [512, 2048] and not any("reduced" in n for n in manifest["build"]["notes"])
    monkeypatch.setattr(site_reconstructions, "LOOK_PIXELS", 1_500_000)
    site, manifest = _build(doc, tmp_path / "small")
    assert sides(site) == [512, 1024]
    assert any("USVs14" in n and "from 2048 to 1024 pixels" in n for n in manifest["build"]["notes"])


def test_the_looks_of_all_the_chunks_share_the_memory(tmp_path, monkeypatch):
    """The page shows the chunks together: what is bounded is the sum, and what a chunk does not need goes to the next."""
    doc = _volumes_document(tmp_path / "progetto")
    first = doc.chunk
    second = doc.add_chunk("Dopo")
    second.crs = first.crs
    second.meta["proxies"] = json.loads(json.dumps(first.meta["proxies"]))
    shutil.copytree(site_reconstructions._folder(first), site_reconstructions._folder(second), dirs_exist_ok=True)
    _give_look(first, first.meta["proxies"][1], side=512)
    _give_look(second, second.meta["proxies"][1], side=2048)
    doc.save()

    def pixels(site) -> int:
        return sum(site_reconstructions._texture_pixels(p.read_bytes()) for p in (site / "data").glob("*/looks/*.glb"))

    monkeypatch.setattr(site_reconstructions, "LOOK_PIXELS", 2048 ** 2 + 512 ** 2)
    site, manifest = _build(doc, tmp_path / "site")
    assert pixels(site) == 2048 ** 2 + 512 ** 2 and not any("texture of the look" in n for n in manifest["build"]["notes"])
    monkeypatch.setattr(site_reconstructions, "LOOK_PIXELS", 2048 ** 2)
    site, manifest = _build(doc, tmp_path / "small")
    assert 0 < pixels(site) <= 2048 ** 2
    assert any(n.startswith("Dopo: texture of the look") for n in manifest["build"]["notes"])


def test_a_look_away_from_its_volume_is_left_out(tmp_path):
    doc, _ch = _doc(tmp_path, origin=False)  # positions relative to a UTM origin the entry does not give
    site, manifest = _build(doc, tmp_path / "site")
    assert not (site / "data" / "looks").exists() and not (site / "data" / "looks.json").exists()
    assert "look" not in _volumes(site)["USVs14"]
    assert any("USVs14" in note and "away from its volume" in note for note in manifest["build"]["notes"])


def test_without_looks_nothing_changes(tmp_path):
    from pyarchinit_photogrammetry.io.site import chunk_products

    doc = _volumes_document(tmp_path / "progetto")
    assert "looks" not in chunk_products(doc.chunk)
    site = doc.export_site(tmp_path / "site", products=("units", "proxies", "looks")).parent
    assert _digests(site) == GOLDEN_VOLUMES
    site = doc.export_site(tmp_path / "site2", products=("units", "proxies")).parent
    assert _digests(site) == GOLDEN_VOLUMES


def test_looks_need_the_volumes(tmp_path):
    from pyarchinit_photogrammetry.io.site import chunk_products

    doc, ch = _doc(tmp_path)
    assert chunk_products(ch)[-1] == "looks"
    site, manifest = _build(doc, tmp_path / "site", products=("units", "looks"))
    assert not (site / "data" / "looks").exists()
    assert "looks need the unit volumes" in manifest["build"]["notes"]


def test_a_malformed_look_is_not_one(tmp_path):
    doc, ch = _doc(tmp_path)
    entry = ch.meta["proxies"][1]
    assert site_reconstructions.look_of(ch, entry)["origin"] == entry["look"]["origin"]
    for change in ({"model": "../../fuori.glb"}, {"plan": "/tmp/x.png"}, {"plan_bounds": [0, 0, 1]},
                   {"version": 2}, {"origin": [0, 0]}, {"model": "looks/manca.glb"}):
        bad = dict(entry, look={**entry["look"], **change})
        assert site_reconstructions.look_of(ch, bad) is None, change
    assert site_reconstructions.look_of(ch, dict(entry, look=None)) is None
    no_origin = dict(entry, look={k: v for k, v in entry["look"].items() if k != "origin"})
    assert site_reconstructions.look_of(ch, no_origin)["origin"] == [0.0, 0.0, 0.0]
    assert [e["name"] for e in site_reconstructions.present(ch)] == ["USVs14"]


def test_repack_refuses_external_files():
    gltf = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": 4, "uri": "dati.bin"}]}
    text = _pad(json.dumps(gltf).encode(), b" ")
    data = struct.pack("<4sII", b"glTF", 2, 20 + len(text)) + struct.pack("<I4s", len(text), b"JSON") + text
    with pytest.raises(ValueError):
        site_reconstructions.repack_glb(data, (0, 0, 0), "x")
    with pytest.raises(ValueError):
        site_reconstructions.repack_glb(b"not a glb", (0, 0, 0), "x")


def test_looks_make_the_site_stale(tmp_path):
    from pyarchinit_photogrammetry.io import site as site_mod

    doc, ch = _doc(tmp_path)
    products = ["units", "proxies", "looks"]
    sources = site_mod.site_sources(doc, None, products)
    path = doc.export_site(tmp_path / "site", products=products)
    record = site_mod.record_site(doc, path, {"products": products, "frame": "local"}, sources)
    assert site_mod.site_stale(doc, record) == []
    png = ch.data_dir / "proxies" / ch.meta["proxies"][1]["look"]["plan"]
    st = png.stat()
    os.utime(png, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    assert site_mod.site_stale(doc, record) == [f"{ch.label}: looks"]


def test_look_in_a_frame_of_true_coordinates(tmp_path):
    """Frame ``crs``: the looks share the origin of the volumes; the footprint is the unit polygon of the same type
    and number when there is one."""
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon

    doc, ch = _doc(tmp_path)
    units = ch.meta["drawings"]["units"]
    polygon = UnitPolygon.from_dict(units[1])
    polygon.tipo = "USVs"
    units[1] = polygon.to_dict()
    doc.save()
    path = doc.export_site(tmp_path / "site", products=("units", "proxies", "looks"), frame="crs")
    site, manifest = path.parent, json.loads(path.read_text(encoding="utf-8"))
    layers = {x["id"]: x for x in manifest["chunks"][0]["layers"]}
    assert layers["looks"]["origin"] == layers["volumes"]["origin"]
    look = json.loads((site / "data" / "looks.json").read_text(encoding="utf-8"))["looks"][0]
    assert look["bounds"] == pytest.approx([1003.0, 5000.0, 1005.0, 5002.0], abs=1e-4)
    ring = np.asarray(look["footprint"]["coordinates"][0])
    assert sorted(map(tuple, ring[:-1].tolist())) == sorted([(1003.0, 5000.0), (1005.0, 5000.0), (1005.0, 5002.0),
                                                             (1003.0, 5002.0)])
    gltf, blob = _parse((site / "data" / "looks" / "1.glb").read_bytes())
    root = gltf["nodes"][-1]
    assert all(abs(t) < 100 for t in root["translation"])
    lo, hi = _node_box(gltf, blob, root["children"][0], root["translation"])
    vg, vblob = _parse((site / "data" / "proxies.glb").read_bytes())
    vlo, vhi = _node_box(vg, vblob, next(i for i, n in enumerate(vg["nodes"]) if n.get("name") == "USVs14"))
    assert np.allclose(lo, vlo, atol=0.001) and np.allclose(hi, vhi, atol=0.001)


def _with_json(data: bytes, change) -> bytes:
    """The GLB ``data`` with its JSON changed by ``change(gltf)``."""
    gltf, blob = _parse(data)
    change(gltf)
    text = _pad(json.dumps(gltf).encode("utf-8"), b" ")
    total = 12 + 8 + len(text) + 8 + len(blob)
    return (struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


def test_repack_keeps_only_the_extensions_the_viewer_reads():
    def change(gltf):
        gltf["extensions"] = {"KHR_xmp_json_ld": {"packets": [{"dc:creator": [FAKE]}]}}
        gltf["nodes"][0]["extensions"] = {"VENDOR_scena": {"path": "/Users/finto/scavo/a.blend"}}
        gltf["materials"][0]["extensions"] = {"KHR_materials_unlit": {},
                                              "KHR_materials_variants": {"variants": [{"name": FAKE}]}}
        gltf["textures"][0]["extensions"] = {"KHR_texture_transform": {"scale": [1, 1], "extras": {"a": FAKE}}}
        gltf["images"][0]["extensions"] = {"KHR_xmp_json_ld": {"packet": 0}}
        gltf["extensionsUsed"] = ["KHR_xmp_json_ld", "VENDOR_scena", "KHR_materials_unlit",
                                  "KHR_materials_variants", "KHR_texture_transform"]

    data = _with_json(_look_glb([[0, 0, 0], [1, 1, 1]], [0, 0, 0]), change)
    out = site_reconstructions.repack_glb(data, (1.0, 2.0, 3.0), "USVs14")
    _no_leak(out)
    gltf, _blob = _parse(out)
    assert gltf["extensionsUsed"] == ["KHR_materials_unlit", "KHR_texture_transform"]
    assert "extensionsRequired" not in gltf and "extensions" not in gltf
    assert gltf["materials"][0]["extensions"] == {"KHR_materials_unlit": {}}
    assert gltf["textures"][0]["extensions"] == {"KHR_texture_transform": {"scale": [1, 1]}}
    assert "extensions" not in gltf["nodes"][0] and "extensions" not in gltf["images"][0]
    assert gltf["asset"] == {"version": "2.0", "generator": site_reconstructions.GENERATOR}
    # an extension the site cannot read, required: refused; one it reads, required: kept as required
    with pytest.raises(ValueError):
        site_reconstructions.repack_glb(_with_json(data, lambda g: g.update(
            extensionsRequired=["KHR_draco_mesh_compression"])), (0, 0, 0), "x")
    kept = site_reconstructions.repack_glb(_with_json(data, lambda g: g.update(
        extensionsRequired=["KHR_texture_transform"])), (0, 0, 0), "x")
    assert _parse(kept)[0]["extensionsRequired"] == ["KHR_texture_transform"]


def test_true_coordinates_in_a_look_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(site_reconstructions, "MAX_POSITION", 1000.0)  # the fixture is at 1000/5000 m
    doc, _ch = _doc(tmp_path, relative=False)
    site, manifest = _build(doc, tmp_path / "site")
    assert not (site / "data" / "looks").exists() and "look" not in _volumes(site)["USVs14"]
    assert any("USVs14" in n and "coordinates too large: give an origin" in n for n in manifest["build"]["notes"])


def test_a_broken_look_leaves_the_build_going(tmp_path, monkeypatch):
    def broken(*_a, **_k):
        raise KeyError("byteLength")

    monkeypatch.setattr(site_reconstructions, "repack_glb", broken)
    doc, ch = _doc(tmp_path)
    site, manifest = _build(doc, tmp_path / "site")
    assert "look" not in _volumes(site)["USVs14"] and not (site / "data" / "looks").exists()
    assert any("USVs14" in n and "look left out" in n for n in manifest["build"]["notes"])
    # the notes name a volume as the site does (scrubbed)
    notes: list[str] = []
    loaded = site_volumes.load(ch, notes)
    from pyarchinit_photogrammetry.io.site import _Shift

    prepared = site_volumes.prepare(ch, loaded, _Shift(), "local", str, notes)
    assert site_reconstructions.check(ch, prepared["kept"], notes, scrub=lambda t: "pulito") == []
    assert notes[-1] == f"{ch.label}: look left out of pulito (its model cannot be read)"


def test_no_footprint_for_a_volume_without_extent_in_plan():
    import trimesh

    from pyarchinit_photogrammetry.io.site import _Shift

    wall = trimesh.Trimesh([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], [[0, 1, 2], [0, 2, 3]], process=False)
    assert site_reconstructions._footprint({"us": "9", "tipo": "USVs"}, wall, [], _Shift()) is None


def test_a_look_under_an_embargo_keeps_its_unit_record(tmp_path):
    """An embargo holds the paradata back, not the look: it goes as geometry with the key of its unit record."""
    import trimesh
    from test_site_paradata import _site_document, _site_rows, _source

    doc = _site_document(tmp_path / "progetto")
    ch = doc.chunk
    folder = ch.data_dir / "proxies"
    folder.mkdir(parents=True, exist_ok=True)
    trimesh.creation.box(bounds=[[1009.0, 5000.0, 99.0], [1011.0, 5002.0, 100.0]]).export(folder / "USVs101.ply")
    entry = {"name": "USVs101", "us": "101", "area": "1", "tipo": "USVs", "file": "proxies/USVs101.ply",
             "volume_m3": 4.0, "area_m2": 4.0, "z_top": [100.0, 100.0], "z_bottom": [99.0, 99.0]}
    ch.meta["proxies"] = [entry]
    _give_look(ch, entry)
    doc.save()
    path = doc.export_site(tmp_path / "site", products=("units", "proxies", "looks"), unit_records=_site_rows(),
                           paradata=_source(tmp_path, embargoes=("2099-01-01",)))
    site = path.parent
    assert not (site / "data" / "paradata.json").exists()
    records = json.loads((site / "data" / "records.json").read_text(encoding="utf-8"))
    look = json.loads((site / "data" / "looks.json").read_text(encoding="utf-8"))["looks"][0]
    assert look["key"] == "USVs101" and look["record"] in records and look["record"].startswith("u")
    assert records[look["record"]]["title"].startswith("USVs 101")
    assert _volumes(site)["USVs101"]["look"] is True


# --- the viewer: the looks in 3D and on the plan, remains / reconstruction, one phase at a time ---

SITE_NAME = "Sito di prova"


def _phases(chunk, site):
    """Two phases (invented): the hypothesis USVs 14 in "Fase 1", the units US 12 and US 20 in "Fase 2"."""
    return [{"kind": "unit_groups", "id": "fasi", "title": {"it": "Fasi", "en": "Phases"},
             "groups": [{"name": "Fase 1", "title": "Fase 1", "colour": "#aa3300",
                         "units": [{"tipo": "USVs", "us": "14"}]},
                        {"name": "Fase 2", "title": "Fase 2", "colour": "#0033aa",
                         "units": [{"tipo": "US", "us": "12"}, {"tipo": "US", "us": "20"}]}]}]


def _second_chunk(doc):
    """A second chunk without looks: the unit US 20 (in "Fase 2"), its polygon and its volume."""
    import trimesh
    from shapely.geometry import box

    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon

    ch = doc.add_chunk("Saggio 2")
    ch.crs = "EPSG:32633"
    doc.save()
    shape = box(1006.0, 5000.0, 1008.0, 5002.0)
    ch.meta["drawings"] = {"units": [UnitPolygon(shape, us="20", area="1", sito=SITE_NAME).to_dict()]}
    folder = ch.data_dir / "proxies"
    folder.mkdir(parents=True, exist_ok=True)
    mesh = trimesh.creation.box(bounds=[[1006.0, 5000.0, 100.0], [1008.0, 5002.0, 100.5]])
    mesh.export(folder / "US20.ply")
    ch.meta["proxies"] = [{"name": "US20", "us": "20", "area": "1", "tipo": "US", "sito": SITE_NAME,
                           "file": "proxies/US20.ply", "volume_m3": 2.0, "area_m2": 4.0, "z_top": [100.5, 100.5],
                           "z_bottom": [100.0, 100.0], "base": "thickness", "thickness": 0.5}]
    doc.save()


def test_reconstruction_in_the_page(tmp_path):
    """The look of a hypothesis is in the 3D view and on the plan (its top render clipped to its footprint): remains
    hide it and the volume of the hypothesis, reconstruction shows it; a click in its footprint on the plan gives the
    hypothesis; "Volumi" shows the translucent volume instead of the look; one phase at a time hides the look and the
    polygons of the other phases; the styles chosen by the viewer survive; a site without looks has no switch; the
    words are in English after the switch; nothing is asked outside the page's own server."""
    from test_site import Browser, _serving, find_browser

    from pyarchinit_photogrammetry.io import site_plugins

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    doc, ch = _doc(tmp_path)
    ch.meta["drawings"]["units"][1]["tipo"] = "USVs"   # the polygon of the hypothesis: its footprint
    doc.save()
    rows = [{"sito": SITE_NAME, "area": "1", "us": "12", "unita_tipo": "US", "d_stratigrafica": "Strato"},
            {"sito": SITE_NAME, "area": "1", "us": "14", "unita_tipo": "USVs", "d_stratigrafica": "Muro ipotizzato"}]
    entry = site_plugins.register(_phases, owner="em", with_site=True)
    try:
        site = doc.export_site(tmp_path / "site", products=("units", "proxies", "looks"), unit_records=rows).parent
        plain = doc.export_site(tmp_path / "plain", products=("units", "proxies"), unit_records=rows).parent
        _second_chunk(doc)
        multi = doc.export_site(tmp_path / "multi", products=("units", "proxies", "looks"), unit_records=rows).parent
    finally:
        site_plugins.unregister(entry)
    look = json.loads((site / "data" / "looks.json").read_text(encoding="utf-8"))["looks"][0]
    assert look["key"] == "USVs14" and look["group"] == "Fase 1"
    assert look["bounds"] == [1.0, -1.0, 3.0, 1.0]
    # a footprint smaller than the bounds of its image (by hand): the image only inside it
    look["footprint"] = {"type": "Polygon", "coordinates": [[[1.0, -1.0], [3.0, -1.0], [2.0, 1.0], [1.0, -1.0]]]}
    (site / "data" / "looks.json").write_text(json.dumps({"looks": [look]}), encoding="utf-8")
    shown = "ppgSite.state.view3d.visibleKeys()"
    plan = "ppgSite.state.recon.plan.filter((p) => p.layer.getVisible()).map((p) => p.look.key)"
    units = ("ppgSite.state.entries.find((e) => e.def.id === 'units').layer.getSource().getFeatures()"
             ".filter((f) => ppgSite.state.entries.find((e) => e.def.id === 'units').layer.getStyleFunction()(f, 1))"
             ".map((f) => f.get('us')).sort()")

    with _serving(site) as port:
        origin = f"http://127.0.0.1:{port}"
        browser = Browser(executable, tmp_path / "profilo", size=(1200, 800))
        try:
            browser.call("Page.navigate", {"url": origin + "/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            assert browser.js("document.documentElement.dataset.state") == "ready", browser.errors
            if browser.js("ppgSite.state.language") != "it":
                browser.js("document.getElementById('language').click()")
            # the switches on the plan, "both" first; the look drawn on the plan
            modes = browser.js("[...document.querySelectorAll('#layers [data-mode]')]"
                               ".map((b) => [b.dataset.mode, b.checked, b.closest('label').textContent.trim()])")
            assert modes == [["remains", False, "Resti"], ["reconstruction", False, "Ricostruzione"],
                             ["both", True, "Entrambi"]], modes
            assert "Volumi" in browser.js("document.querySelector('#layers [data-volumes-only]')"
                                          ".closest('label').textContent")
            assert browser.js("ppgSite.state.recon.mode") == "both"
            assert browser.js(plan) == ["USVs14"]
            # a style chosen on the units layer: kept through the switches (state.looks is the map of the styles)
            browser.js("ppgSite.state.looks.set('data/units.geojson', {colour: '#123456'})")

            # a click in the footprint: the hypothesis, by its record
            box = browser.js("(() => { const r = document.getElementById('map').getBoundingClientRect();"
                             " return [r.left, r.top]; })()")
            px = browser.js("ppgSite.map.getPixelFromCoordinate([2.0, 0.0])")
            browser.click(box[0] + px[0], box[1] + px[1])
            browser.wait("document.querySelector('#info .record') !== null", 10)
            info = browser.js("document.getElementById('info').innerText")
            assert "USVs 14" in info and "Muro ipotizzato" in info, info
            assert browser.js("document.documentElement.dataset.highlight") == look["record"]

            # the top render drawn inside its footprint only (the drawings hidden to see it)
            browser.js("ppgSite.state.entries.forEach((e) => e.layer.setVisible(false)); ppgSite.map.renderSync()")
            shot = browser.screenshot()
            scale = shot.shape[1] / browser.js("window.innerWidth")

            def colour(x, y):
                px = browser.js(f"ppgSite.map.getPixelFromCoordinate([{x}, {y}])")
                return shot[round((box[1] + px[1]) * scale), round((box[0] + px[0]) * scale)][:3].astype(int)

            ground = colour(0.5, 0.0)
            assert np.abs(colour(2.0, -0.5) - ground).sum() > 30              # inside the footprint: the image
            assert np.abs(colour(1.15, 0.8) - ground).sum() < 6                # in its bounds, out of its footprint
            browser.js("ppgSite.setMode('both')")                              # the drawings back

            # remains on the plan: no look, no plan of the hypothesis
            browser.js("ppgSite.setMode('remains')")
            assert browser.js(plan) == []
            assert browser.js(units) == ["12"]
            assert browser.js("document.querySelector('#layers [data-mode=remains]').checked")
            browser.js("ppgSite.setMode('both')")

            # a measured unit under the click in the footprint (a footprint over both units, by hand): what is painted
            # on top, the hypothesis, and the unit by a button; then the hypothesis by a button
            browser.js("ppgSite.state.recon.plan[0].shape = new ol.geom.Polygon([[[-2.5, -1.5], [3.5, -1.5], "
                       "[3.5, 1.5], [-2.5, 1.5], [-2.5, -1.5]]])")
            browser.js("ppgSite.map.getView().fit([-3, -2, 4, 2]); ppgSite.map.renderSync()")   # both in view
            px = browser.js("ppgSite.map.getPixelFromCoordinate([-1.0, 0.0])")
            browser.click(box[0] + px[0], box[1] + px[1])
            browser.wait("document.querySelector('#info .also-here button') !== null", 10)
            title = "document.querySelector('#info .record h3').textContent"
            others = "[...document.querySelectorAll('#info .also-here button')].map((b) => b.textContent)"
            assert "Muro ipotizzato" in browser.js(title)
            assert browser.js(others) == ["US 12"]
            browser.js("document.querySelector('#info .also-here button').click()")
            assert browser.js("document.querySelectorAll('#info .record').length") == 1
            assert "Strato" in browser.js(title) and browser.js(others) == ["USVs 14"]

            # one phase at a time on the plan: the look and the polygon of another phase hidden, the switch hidden
            # without groups (below, the plain site)
            assert browser.js("document.querySelector('#layers [data-phase]') !== null")
            assert browser.js(units) == ["12", "14"]
            browser.js("ppgSite.setPhase('Fase 2')")
            assert browser.js(plan) == []
            assert browser.js(units) == ["12"]
            browser.js("ppgSite.setPhase('Fase 1')")
            assert browser.js(plan) == ["USVs14"]
            assert browser.js(units) == ["14"]
            browser.js("ppgSite.setPhase(null)")
            assert browser.js(units) == ["12", "14"]

            # the 3D view
            browser.js("ppgSite.setTab('3d')")
            browser.wait("document.documentElement.dataset.model === 'ready' && ppgSite.state.view3d.ready()", 60)
            assert browser.js(shown) == {"looks": ["USVs14"], "volumes": ["US12"]}
            assert browser.js("document.querySelectorAll('#layers [data-mode]').length") == 3
            browser.js("ppgSite.setMode('remains')")
            assert browser.js(shown) == {"looks": [], "volumes": ["US12"]}   # no look, the hypothesis hidden
            browser.js("ppgSite.setMode('reconstruction')")
            browser.wait("ppgSite.state.view3d.ready()", 30)
            assert browser.js(shown) == {"looks": ["USVs14"], "volumes": []}
            # the look picked: the hypothesis
            browser.js("(() => { const v = ppgSite.state.view3d; const p = v.pick(...v.project(2.0, 0.0, 0.95));"
                       " window.picked = p && p.feature ? p.feature.properties.us : null; })()")
            assert browser.js("window.picked") == "14"
            # volumes only: the translucent volume instead of the look
            browser.js("document.querySelector('#layers [data-volumes-only]').click()")
            assert browser.js(shown) == {"looks": [], "volumes": ["USVs14"]}
            browser.js("document.querySelector('#layers [data-volumes-only]').click()")
            assert browser.js(shown) == {"looks": ["USVs14"], "volumes": []}
            browser.js("ppgSite.setMode('both')")
            browser.js("ppgSite.setPhase('Fase 2')")
            assert browser.js(shown) == {"looks": [], "volumes": ["US12"]}
            assert browser.js("document.querySelector('#layers select[data-phase]').value") == "Fase 2"
            browser.js("ppgSite.setPhase(null)")
            assert browser.js(shown) == {"looks": ["USVs14"], "volumes": ["US12"]}
            # the hypothesis marked: the edges of its look drawn
            browser.js(f"ppgSite.selectRecord(ppgSite.site.chunks[0], {look['record']!r})")
            browser.wait("ppgSite.state.view3d.models.find((m) => m.looks).looks.get('USVs14').outlines.length > 0",
                         10)
            # its group switched off in the legend of the volumes: the look hidden on the plan too
            browser.js("document.querySelector('#layers [data-group=\"Fase 1\"] input').click()")
            assert browser.js(shown) == {"looks": [], "volumes": ["US12"]}
            assert browser.js(plan) == []
            browser.js("document.querySelector('#layers [data-group=\"Fase 1\"] input').click()")
            assert browser.js(plan) == ["USVs14"]
            # the keyboard: the radio of the modes and the box of the volumes are form controls
            assert browser.js("document.querySelector('#layers [data-mode=remains]').tagName") == "INPUT"
            assert browser.js("ppgSite.state.looks instanceof Map") is True
            assert browser.js("ppgSite.state.looks.get('data/units.geojson').colour") == "#123456"

            # the words in English
            browser.js("document.getElementById('language').click()")
            words = browser.js("document.getElementById('layers').innerText")
            for w in ("Remains", "Reconstruction", "Both", "Volumes", "all", "one at a time"):
                assert w in words, (w, words)
            assert not browser.errors, browser.errors
            outside = [u for u in browser.requests if not u.startswith((origin, "about:", "blob:", "data:"))]
            assert not outside, outside
        finally:
            browser.close()

    # a site without looks: no switch of the modes; its volumes in groups: the phases, on the plan and in 3D
    with _serving(plain) as port:
        browser = Browser(executable, tmp_path / "profilo2")
        try:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            assert browser.js("document.documentElement.dataset.state") == "ready", browser.errors
            assert browser.js("document.querySelector('[data-mode]') === null")
            assert browser.js("document.querySelector('[data-volumes-only]') === null")
            assert browser.js("document.querySelector('#layers select[data-phase]') !== null")
            browser.js("ppgSite.setPhase('Fase 2')")
            assert browser.js(units) == ["12"]
            browser.js("ppgSite.setTab('3d')")
            browser.wait("document.documentElement.dataset.model === 'ready'", 60)
            assert browser.js("document.querySelector('[data-mode]') === null")
            assert browser.js("document.querySelector('#layers select[data-phase]').value") == "Fase 2"
            assert browser.js(shown) == {"looks": [], "volumes": ["US12"]}
            browser.js("ppgSite.setPhase(null)")
            assert browser.js(shown) == {"looks": [], "volumes": ["US12", "USVs14"]}
            assert not browser.errors, browser.errors
        finally:
            browser.close()

    # two chunks, the second without looks: one phase at a time filters both alike, on the plan and in 3D
    by_chunk = ("ppgSite.state.entries.filter((e) => e.def.id === 'units').map((e) => e.layer.getSource()"
                ".getFeatures().filter((f) => e.layer.getStyleFunction()(f, 1)).map((f) => f.get('us')).sort())")
    with _serving(multi) as port:
        browser = Browser(executable, tmp_path / "profilo3")
        try:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            assert browser.js("document.documentElement.dataset.state") == "ready", browser.errors
            assert browser.js(by_chunk) == [["12", "14"], ["20"]]
            browser.js("ppgSite.setPhase('Fase 1')")
            assert browser.js(by_chunk) == [["14"], []]
            browser.js("ppgSite.setPhase('Fase 2')")
            assert browser.js(by_chunk) == [["12"], ["20"]]
            browser.js("ppgSite.setTab('3d')")
            browser.wait("document.documentElement.dataset.model === 'ready' && ppgSite.state.view3d.ready()", 60)
            assert browser.js(shown) == {"looks": [], "volumes": ["US12", "US20"]}
            browser.js("ppgSite.setPhase('Fase 1')")
            browser.wait("ppgSite.state.view3d.ready()", 30)
            assert browser.js(shown) == {"looks": ["USVs14"], "volumes": []}
            assert not browser.errors, browser.errors
        finally:
            browser.close()


@pytest.mark.parametrize("stencil", [True, False])
def test_a_volume_on_the_survey_and_on_a_look(tmp_path, stencil):
    """Where a volume lies on the surface of the survey, a little before it or behind it, it tints all of it; where it
    lies on a look only the look is seen, also with the survey beside it; a click gives its unit all the same. In a browser that gives
    no stencil the volume is drawn once all the same, not twice as dark."""
    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    doc, _ch = _doc(tmp_path)
    site, _manifest = _build(doc, tmp_path / "site")
    browser = Browser(executable, tmp_path / "profilo", size=(1000, 700))
    try:
        with _serving(site) as port:
            if not stencil:
                browser.call("Page.addScriptToEvaluateOnNewDocument", {"source": """(() => {
                  const get = HTMLCanvasElement.prototype.getContext;
                  HTMLCanvasElement.prototype.getContext = function (kind, options) {
                    return get.call(this, kind, options ? {...options, stencil: false} : options); }; })()"""})
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            browser.js("document.getElementById('tab-3d').click()")
            browser.wait("ppgSite.state.view3d && ppgSite.state.view3d.ready()", 60)
            assert browser.js("ppgSite.state.view3d.renderer.getContext().getContextAttributes().stencil") is stencil
            # a survey made by hand: the top of the volume, grey, in strips 2 cm over it and 2 cm under it
            browser.js("""(() => {
              const v = ppgSite.state.view3d;
              const t = window.t = {v, volume: v.models.find((m) => m.volumes).volumes.get('USVs14')};
              t.look = v.models.find((m) => m.looks).looks.get('USVs14').object;
              t.volume.mesh.geometry.computeBoundingBox();
              t.volume.mesh.updateWorldMatrix(true, false);
              const b = t.volume.mesh.geometry.boundingBox.clone().applyMatrix4(t.volume.mesh.matrixWorld);
              const n = 10, at = [];
              for (let i = 0; i < n; i++) {
                const [x0, x1] = [i, i + 1].map((k) => b.min.x + (b.max.x - b.min.x) * k / n);
                const z = b.max.z + (i % 2 ? 0.02 : -0.02);
                at.push(x0, b.min.y, z, x1, b.min.y, z, x1, b.max.y, z, x0, b.min.y, z, x1, b.max.y, z, x0, b.max.y, z);
              }
              const g = t.volume.mesh.geometry.clone();
              const Attribute = g.attributes.position.constructor;
              g.setIndex(null);
              for (const name of Object.keys(g.attributes)) g.deleteAttribute(name);
              g.setAttribute('position', new Attribute(new Float32Array(at), 3));
              const Mesh = t.volume.mesh.constructor, Plain = t.volume.mesh.material.constructor;
              t.survey = new Mesh(g, new Plain({color: 0x808080, side: 2}));
              v.scene.add(t.survey);
              t.show = (look, survey, volume) => {
                t.look.visible = look; t.survey.visible = survey; t.volume.mesh.visible = volume;
              };
              const c = b.getCenter(v.controls.target);
              v.camera.position.set(c.x, c.y - 0.5, b.max.z + 5);
              v.controls.update();
              v.camera.updateMatrixWorld();
              const corner = (x, y) => { const p = c.clone(); p.set(x, y, b.max.z).project(v.camera);
                const r = v.renderer.domElement.getBoundingClientRect();
                return [r.left + (p.x + 1) / 2 * r.width, r.top + (1 - p.y) / 2 * r.height]; };
              const e = 0.08 * (b.max.x - b.min.x);
              t.box = [corner(b.min.x + e, b.max.y - e), corner(b.max.x - e, b.min.y + e)];
            })()""")
            (x0, y0), (x1, y1) = browser.js("t.box")

            def seen(look, survey, volume) -> np.ndarray:
                import time

                browser.js(f"t.show({json.dumps(look)}, {json.dumps(survey)}, {json.dumps(volume)})")
                time.sleep(0.5)
                shot = browser.screenshot()
                k = shot.shape[1] / browser.js("window.innerWidth")
                return shot[round(y0 * k):round(y1 * k), round(x0 * k):round(x1 * k), :3].astype(int)

            def changed(a, b) -> float:
                return float((np.abs(a - b).sum(2) > 12).mean())

            bare = seen(False, True, False)
            ground = np.abs(bare - 128).max(2) <= 2                  # the survey alone (a slit between two strips)
            assert bare.size > 3 * 100 * 100 and ground.mean() > 0.95
            tinted = seen(False, True, True)[ground]
            assert changed(bare[ground][None], tinted[None]) > 0.99
            even = np.abs(tinted - np.median(tinted, axis=0)).max(1) <= 4
            assert even.mean() > 0.99                                                # over the volume and under it
            colour, opacity = browser.js("""[t.volume.mesh.material.color.getHexString(), t.volume.mesh.material.opacity]""")
            colour = np.array(list(bytes.fromhex(colour)))[::-1]  # BGR, as the screenshot

            def once(under):
                return under + opacity * (colour - under)

            def twice(under):
                return once(once(under))

            assert np.abs(np.median(tinted, axis=0) - once(128)).max() <= 3           # one coat of its colour
            empty, alone = (np.median(seen(False, False, x)[ground], axis=0) for x in (False, True))
            assert np.abs(alone - twice(empty)).max() <= 3                            # its top and its bottom
            if stencil:
                assert changed(seen(True, False, False), seen(True, False, True)) < 0.01  # the look wins
                assert changed(seen(True, True, False), seen(True, True, True)) < 0.01    # and the survey in its place
            hit = browser.js(f"(() => {{ const h = t.v.pick({(x0 + x1) / 2}, {(y0 + y1) / 2});"
                             " return h && h.volume && (h.volume.data || h.volume).key; })()")
            assert hit == "USVs14", hit
            assert not browser.errors, browser.errors
    finally:
        browser.close()
