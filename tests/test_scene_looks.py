"""The looks of the reconstructive hypotheses in the 3D view (:mod:`..gui.scene_looks`): every look with its own image
in one texture atlas, the volumes without a look as plain swatches in it, the atlas kept until the looks change. The
looks here are made in the test (invented data)."""
from __future__ import annotations

import json
import os

import numpy as np

from pyarchinit_photogrammetry.gui import scene_looks
from pyarchinit_photogrammetry.gui.scene import PROXY_COLORS, VIRTUAL_RGB, available_views, build_scene
from pyarchinit_photogrammetry.io import site_reconstructions
from test_site_reconstructions import _doc

OFF = np.array([1000.0, 5000.0, 100.0])
BOX = 36  # corners of a box of 12 triangles, unrolled


def _image_glb(mesh_world, origin, image) -> bytes:
    """``mesh_world`` (Z up) as blender-em writes a look: Y up, positions relative to ``origin``, ``image`` (PIL) as
    its base colour with UVs from the plan of the box."""
    import trimesh
    from trimesh.visual import TextureVisuals
    from trimesh.visual.material import PBRMaterial

    v = np.asarray(mesh_world.vertices, float) - np.asarray(origin, float)
    lo, hi = mesh_world.vertices.min(0), mesh_world.vertices.max(0)
    uv = (mesh_world.vertices[:, :2] - lo[:2]) / (hi[:2] - lo[:2])
    mesh = trimesh.Trimesh(np.column_stack([v[:, 0], v[:, 2], -v[:, 1]]), mesh_world.faces, process=False)
    mesh.visual = TextureVisuals(uv=uv, material=PBRMaterial(baseColorTexture=image))
    return mesh.export(file_type="glb")


def _set_image(ch, entry, image):
    """The GLB of the look of ``entry`` made again with ``image``."""
    import trimesh

    from pyarchinit_photogrammetry.io import site_volumes

    look = site_reconstructions.look_of(ch, entry)
    box = trimesh.load(str(site_volumes.path(ch, entry)), force="mesh", process=False)
    look["model"].write_bytes(_image_glb(box, look["origin"], image))
    return look


def _solid(rgb, mode="RGB", side=64):
    from PIL import Image

    if mode == "L":
        return Image.new("L", (side, side), rgb)
    return Image.new(mode, (side, side), tuple(rgb) + ((255,) if mode == "RGBA" else ()))


def _pixels(atlas, uv) -> np.ndarray:
    """The colours of ``atlas`` at ``uv`` (OpenGL convention, as the software renderer reads them)."""
    from PIL import Image

    img = np.asarray(Image.open(atlas).convert("RGB"))
    h, w = img.shape[:2]
    cx = np.clip((uv[:, 0] * w).astype(int), 0, w - 1)
    cy = np.clip(((1 - uv[:, 1]) * h).astype(int), 0, h - 1)
    return img[cy, cx].astype(int)


def test_look_uses_its_image(tmp_path):
    doc, ch = _doc(tmp_path)
    _set_image(ch, ch.meta["proxies"][1], _solid((220, 20, 20)))
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    assert notes == [] and atlas is not None and atlas.name == "looks_display.jpg"
    assert v.dtype == np.float32 and uv.dtype == np.float32 and len(v) == len(uv) == f.size
    assert np.abs(_pixels(atlas, uv[BOX:]) - (220, 20, 20)).max() < 25  # every corner of the look on red
    sd = build_scene(ch, "proxies_looks")
    assert sd.texture == atlas and sd.mesh_uv is not None and sd.mesh_opacity is None and sd.mesh_colors is None


def test_look_image_keeps_its_orientation(tmp_path):
    from PIL import Image

    doc, ch = _doc(tmp_path)
    image = Image.new("RGB", (128, 128), (20, 200, 20))  # green below, red in the upper half of the picture
    image.paste((220, 20, 20), (0, 0, 128, 64))
    look = _set_image(ch, ch.meta["proxies"][1], image)
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    import trimesh

    mesh = trimesh.load(str(look["model"]), process=False, force="mesh")
    expected = trimesh.visual.color.uv_to_color(mesh.visual.uv, image)[:, :3].astype(int)[mesh.faces].reshape(-1, 3)
    assert {tuple(c) for c in expected} == {(220, 20, 20), (20, 200, 20)}
    assert np.abs(_pixels(atlas, uv[BOX:]) - expected).max() < 40


def test_rgba_and_grey_images_become_rgb(tmp_path):
    doc, ch = _doc(tmp_path, both=True)
    _set_image(ch, ch.meta["proxies"][0], _solid((30, 40, 230), "RGBA"))
    _set_image(ch, ch.meta["proxies"][1], _solid(140, "L"))
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    assert notes == []
    assert np.abs(_pixels(atlas, uv[:BOX]) - (30, 40, 230)).max() < 25
    assert np.abs(_pixels(atlas, uv[BOX:]) - 140).max() < 25


def test_volume_without_look_is_blue_swatch(tmp_path):
    doc, ch = _doc(tmp_path)
    ch.meta["proxies"][0]["tipo"] = "USVs"  # a hypothesis without a look
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    assert np.abs(_pixels(atlas, uv[:BOX]) - VIRTUAL_RGB.astype(int)).max() < 25


def test_excavated_proxy_keeps_its_colour(tmp_path):
    doc, ch = _doc(tmp_path)
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    assert np.abs(_pixels(atlas, uv[:BOX]) - PROXY_COLORS[0].astype(int)).max() < 25


def test_broken_glb_falls_back_with_note(tmp_path):
    doc, ch = _doc(tmp_path)
    site_reconstructions.look_of(ch, ch.meta["proxies"][1])["model"].write_bytes(b"glTF not really")
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    assert notes == ["Aspetto di USVs14 non mostrato (GLB illeggibile): il suo volume in blu"]  # Italian, for the log
    assert len(v) == 2 * BOX  # the volume instead of the look
    assert np.abs(_pixels(atlas, uv[BOX:]) - VIRTUAL_RGB.astype(int)).max() < 25


def test_look_without_image_uses_its_colour(tmp_path):
    import trimesh
    from trimesh.visual import TextureVisuals
    from trimesh.visual.material import PBRMaterial

    from pyarchinit_photogrammetry.io import site_volumes

    doc, ch = _doc(tmp_path)
    entry = ch.meta["proxies"][1]
    look = site_reconstructions.look_of(ch, entry)
    box = trimesh.load(str(site_volumes.path(ch, entry)), force="mesh", process=False)
    w = np.asarray(box.vertices, float) - look["origin"]
    mesh = trimesh.Trimesh(np.column_stack([w[:, 0], w[:, 2], -w[:, 1]]), box.faces, process=False)
    mesh.visual = TextureVisuals(material=PBRMaterial(baseColorFactor=[200, 120, 40, 255]))
    look["model"].write_bytes(mesh.export(file_type="glb"))
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    assert notes == []
    assert np.abs(_pixels(atlas, uv[BOX:]) - (200, 120, 40)).max() < 25


def test_world_position_matches_look_mesh(tmp_path):
    doc, ch = _doc(tmp_path)
    look = site_reconstructions.look_of(ch, ch.meta["proxies"][1])
    mesh, _reach = site_reconstructions._look_mesh(look["model"].read_bytes(), look["origin"])
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    expected = np.asarray(mesh.vertices, float)[np.asarray(mesh.faces)].reshape(-1, 3) - OFF
    assert np.abs(v[BOX:].astype(float) - expected).max() < 1e-4
    assert np.array_equal(f, np.arange(len(v)).reshape(-1, 3))


def test_view_offered_only_with_a_look(tmp_path):
    doc, ch = _doc(tmp_path)
    views = available_views(ch)
    assert views[views.index("proxies") + 1] == "proxies_looks"
    ch.meta["proxies"][1].pop("look")
    assert "proxies_looks" not in available_views(ch) and "proxies" in available_views(ch)


def test_atlas_cached_until_looks_change(tmp_path):
    doc, ch = _doc(tmp_path)
    entry = ch.meta["proxies"][1]
    _set_image(ch, entry, _solid((220, 20, 20)))
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    sidecar = atlas.with_suffix(".json")
    stamp = atlas.stat().st_mtime_ns
    text = sidecar.read_text(encoding="utf-8")
    assert str(tmp_path) not in text and json.loads(text)["digest"]  # nothing absolute in the cache
    scene_looks.looks_scene(ch, OFF)
    assert atlas.stat().st_mtime_ns == stamp  # the same looks: the atlas kept
    look = _set_image(ch, entry, _solid((20, 200, 20)))  # blender-em writes the look again
    t = look["model"].stat().st_mtime_ns + 10**9
    os.utime(look["model"], ns=(t, t))
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    assert np.abs(_pixels(atlas, uv[BOX:]) - (20, 200, 20)).max() < 25


def test_cells_never_under_the_minimum(tmp_path):
    from PIL import Image

    doc, ch = _doc(tmp_path, both=True)
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF, max_side=2 * scene_looks.MIN_CELL)
    assert notes == []  # two looks in four cells
    side = scene_looks.MIN_CELL + 10  # one cell: no room for a look beside the blue swatch
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF, max_side=side)
    assert len(notes) == 1 and "2" in notes[0]  # one line for the looks left out
    assert max(Image.open(atlas).size) <= side and len(v) == 2 * BOX
    assert np.abs(_pixels(atlas, uv) - VIRTUAL_RGB.astype(int)).max() < 25


def test_image_reduced_to_the_look_side(tmp_path):
    doc, ch = _doc(tmp_path)
    _set_image(ch, ch.meta["proxies"][1], _solid((220, 20, 20), side=2048))
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    from PIL import Image

    assert max(Image.open(atlas).size) <= 2 * site_reconstructions.LOOK_SIDE


def test_without_proxies_nothing(tmp_path):
    doc, ch = _doc(tmp_path)
    ch.meta["proxies"] = []
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    assert v.shape == (0, 3) and f.shape == (0, 3) and uv.shape == (0, 2) and atlas is None


def test_broken_image_falls_back_alone(tmp_path):
    from PIL import Image

    doc, ch = _doc(tmp_path, both=True)
    _set_image(ch, ch.meta["proxies"][0], _solid((220, 20, 20)))
    noise = Image.fromarray(np.random.default_rng(0).integers(0, 255, (64, 64, 3), np.uint8))
    look = _set_image(ch, ch.meta["proxies"][1], noise)
    data = bytearray(look["model"].read_bytes())
    at = data.index(b"IDAT") + 4  # the pixels of the embedded PNG broken, its header kept: decoded only when read
    data[at:at + 200] = b"\xff" * 200
    look["model"].write_bytes(bytes(data))
    v, f, uv, atlas, notes = scene_looks.looks_scene(ch, OFF)
    assert atlas is not None and len(notes) == 1 and "USVs14" in notes[0]
    assert np.abs(_pixels(atlas, uv[:BOX]) - (220, 20, 20)).max() < 25  # the other look still shown
    assert np.abs(_pixels(atlas, uv[BOX:]) - VIRTUAL_RGB.astype(int)).max() < 25
