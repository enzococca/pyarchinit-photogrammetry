"""Exports for WebODM/ODM and Agisoft Metashape (io/exchange.py), read back with this program's own readers."""
from __future__ import annotations

import csv
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from pyarchinit_photogrammetry.core import geometry


def _look_at(centre, target) -> np.ndarray:
    """world_from_cam (OpenCV axes) of a camera at ``centre`` looking at ``target``."""
    z = np.asarray(target, float) - centre
    z /= np.linalg.norm(z)
    x = np.cross(z, [0.0, 1.0, 0.0])
    if np.linalg.norm(x) < 1e-6:
        x = np.array([1.0, 0.0, 0.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    m = np.eye(4)
    m[:3, :3] = np.column_stack([x, y, z])
    m[:3, 3] = centre
    return m


def _chunk(tmp_path, crs="EPSG:32633", with_reconstruction=True):
    """An aligned chunk built by hand: two sensors (RADIAL centred, OPENCV with tangential terms), eight photos
    over a field of tie points, four referenced markers measured in the photos and one check point; the internal
    frame a similarity of the CRS (scale, rotation, large offset)."""
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.core.camera import Camera, Sensor
    from pyarchinit_photogrammetry.core.pointcloud import PointCloud

    doc = ppg.Document()
    ch = doc.add_chunk("Saggio")
    doc.save(tmp_path / "p.ppg")
    ch.sensors[0] = Sensor(key=0, label="Cam A", width=4000, height=3000, model="RADIAL",
                           params=[3200.0, 2000.0, 1500.0, -0.05, 0.02])
    ch.sensors[1] = Sensor(key=1, label="Cam B", width=3000, height=2000, model="OPENCV",
                           params=[2500.0, 2504.0, 1512.3, 990.7, -0.08, 0.03, 0.0007, -0.0004])
    photos = tmp_path / "photos"
    photos.mkdir()
    rng = np.random.default_rng(3)
    for i in range(8):
        p = photos / f"IMG_{i:03d}.JPG"
        p.write_bytes(b"x")
        cam = Camera(key=i, label=p.stem, path=str(p), sensor_key=i % 2)
        centre = np.array([(i % 4) * 1.5 - 2.2, (i // 4) * 2.0 - 1.0, -6.0]) + rng.normal(0, 0.1, 3)
        cam.transform = _look_at(centre, [0.2 * (i % 3), 0.1 * (i % 2), 0.0])
        ch.cameras.append(cam)
    pts = np.column_stack([rng.uniform(-3, 3, 400), rng.uniform(-2.5, 2.5, 400), rng.normal(0, 0.2, 400)])
    ch.tie_points = PointCloud(pts, rng.integers(0, 255, (400, 3)).astype(np.uint8))
    rot = np.array([[np.cos(0.4), -np.sin(0.4), 0], [np.sin(0.4), np.cos(0.4), 0], [0, 0, 1.0]])
    t = np.eye(4)
    t[:3, :3] = 1.7 * rot
    t[:3, 3] = [500123.4, 4500456.7, 120.0]
    ch.crs = crs
    ch.transform = t
    for j, xyz in enumerate([[-2, -1.5, 0], [2, -1.5, 0.1], [2, 1.5, -0.1], [-2, 1.5, 0], [0, 0, 0.2]]):
        mk = ch.add_marker(f"GCP{j + 1}", reference=ch.to_world(np.array(xyz, float)[None])[0].tolist())
        mk.checkpoint = j == 4
        for cam in ch.cameras:
            px, depth = cam.project(ch.sensor(cam), np.array([xyz], float))
            s = ch.sensor(cam)
            if depth[0] > 0 and 0 <= px[0, 0] < s.width and 0 <= px[0, 1] < s.height:
                ch.add_marker_projection(mk, cam, float(px[0, 0]), float(px[0, 1]), pinned=True)
    if with_reconstruction:
        from pyarchinit_photogrammetry.engine.sfm import write_reconstruction_from_chunk

        write_reconstruction_from_chunk(ch, max_obs_per_image=100000)
    return ch


@pytest.fixture
def chunk(tmp_path):
    return _chunk(tmp_path)


# ---------------------------------------------------------------- WebODM
def test_webodm_gcp_list_round_trip(chunk, tmp_path):
    from pyarchinit_photogrammetry.integrations.photo3d import parse_gcp_list
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    out = export_webodm(chunk, tmp_path / "odm")
    assert (tmp_path / "odm" / "images.txt").read_text().splitlines()[0] == "../photos/IMG_000.JPG"
    assert {"images.txt", "gcp_list.txt", "geo.txt", "cameras.json", "README.txt", "check_points.txt"} <= set(out["files"])
    g = parse_gcp_list((tmp_path / "odm" / "gcp_list.txt").read_text())
    assert g["crs"] == "EPSG:32633"
    by_photo = {Path(c.path).name: c for c in chunk.cameras}
    seen = set()
    for name, e, n, z, px, py, photo in g["points"]:
        mk = chunk.marker(name)
        assert not mk.checkpoint
        assert np.allclose([e, n, z], mk.reference.location, atol=1e-6)
        pr = mk.projections[by_photo[photo].key]
        assert abs(px + 0.5 - pr.x) < 1e-6 and abs(py + 0.5 - pr.y) < 1e-6  # ODM pixels: COLMAP's - 0.5
        seen.add((name, photo))
    expected = {(m.label, Path(chunk.camera(k).path).name) for m in chunk.markers if not m.checkpoint
                for k in m.projections}
    assert seen == expected and out["markers"] == 4
    check = parse_gcp_list((tmp_path / "odm" / "check_points.txt").read_text())
    assert {p[0] for p in check["points"]} == {"GCP5"}


def test_webodm_geo_txt_and_cameras_json(chunk, tmp_path):
    from pyarchinit_photogrammetry.integrations.webodm import sensor_from_opensfm
    from pyarchinit_photogrammetry.io.exchange import export_webodm
    export_webodm(chunk, tmp_path / "odm")
    lines = (tmp_path / "odm" / "geo.txt").read_text().splitlines()
    assert lines[0] == "EPSG:32633"
    rows = {ln.split()[0]: [float(v) for v in ln.split()[1:]] for ln in lines[1:]}
    for c in chunk.aligned_cameras:
        r = rows[Path(c.path).name]
        assert np.allclose(r[:3], chunk.to_world(c.center[None])[0], atol=1e-5)
        # ODM reads columns 4-6 as a drone's yaw, pitch, roll (pitch 0 = looking at the horizon): no angles
        assert np.isnan(r[3:6]).all() and r[6:] == [0.1, 0.1]
        assert len(r) == 8
    cams = json.loads((tmp_path / "odm" / "cameras.json").read_text())
    assert len(cams) == 2 and all(k.startswith("v2   ") for k in cams)  # no EXIF: empty make and model, as ODM
    for s in chunk.sensors.values():
        key = next(k for k, v in cams.items() if v["width"] == s.width)
        model, params = sensor_from_opensfm(cams[key])
        from pyarchinit_photogrammetry.core.camera import Sensor

        back = Sensor(key=9, label="back", width=s.width, height=s.height, model=model, params=params)
        gx, gy = np.meshgrid(np.linspace(0.5, s.width - 0.5, 9), np.linspace(0.5, s.height - 0.5, 7))
        dirs = s.unproject(np.column_stack([gx.ravel(), gy.ravel()]))
        rays = np.column_stack([dirs, np.ones(len(dirs))])
        assert np.abs(back.project(rays) - s.project(rays)).max() < 1e-6


def test_webodm_geo_txt_photo_not_aligned_has_no_angles(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    cam = chunk.cameras[0]
    cam.reference.location = chunk.to_world(cam.center[None])[0].tolist()
    cam.reference.accuracy = [0.03, 0.03, 0.05]
    cam.transform = None  # not aligned: its reference, never "0 0 0" angles (a pitch of 0 looks at the horizon)
    export_webodm(chunk, tmp_path / "odm")
    row = next(ln.split() for ln in (tmp_path / "odm" / "geo.txt").read_text().splitlines()
               if ln.startswith(Path(cam.path).name))
    assert row[4:7] == ["nan", "nan", "nan"] and [float(v) for v in row[7:]] == [0.03, 0.05]


def test_odm_camera_id_as_odm_makes_it(chunk, tmp_path):
    from pyarchinit_photogrammetry.core.camera import Sensor
    from pyarchinit_photogrammetry.io.exchange import export_webodm, odm_focal_ratio, opensfm_camera_id

    s = Sensor(key=0, label="R5", width=8192, height=5464, model="OPENCV")
    canon = {"make": "Canon", "model": "Canon EOS R5", "focal_length_mm": 24.0, "focal_plane_mm_per_px": 0.0045}
    # no 35 mm focal: the focal length over the sensor width (8192 px x 0.0045 mm); the make stays in the model
    assert opensfm_camera_id(s, canon, "brown") == "v2 canon canon eos r5 8192 5464 brown 0.6510"
    assert opensfm_camera_id(s, {**canon, "focal_length_35mm": 24}, "brown").endswith(" brown 0.6666")
    assert odm_focal_ratio({"make": "Canon"}, 8192) == (0.85, True)
    assert opensfm_camera_id(s, None, "brown") == "v2   8192 5464 brown 0.85"
    for c in chunk.cameras:  # one sensor: also the key "all"
        c.sensor_key = 0
    export_webodm(chunk, tmp_path / "odm")
    cams = json.loads((tmp_path / "odm" / "cameras.json").read_text())
    assert set(cams) == {"all", "v2   4000 3000 brown 0.85"} and cams["all"] == cams["v2   4000 3000 brown 0.85"]


def test_export_again_into_the_same_folder_leaves_nothing_stale(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape, export_webodm

    out = tmp_path / "odm"
    out.mkdir()
    (out / "mine.txt").write_text("not ours")
    export_webodm(chunk, out, photos="copy")
    assert (out / "gcp_list.txt").exists() and len(list((out / "images").iterdir())) == 8
    for m in chunk.markers:  # the GCPs taken away, a photo disabled
        m.reference.location = None
    chunk.cameras[0].enabled = False
    r = export_webodm(chunk, out, photos="list")
    assert not (out / "gcp_list.txt").exists() and not (out / "check_points.txt").exists()
    assert not list((out / "images").iterdir()) and (out / "mine.txt").read_text() == "not ours"
    assert "gcp_list.txt" not in r["files"]
    ms = tmp_path / "ms"
    ortho = tmp_path / "ortho.tif"
    ortho.write_bytes(b"ortho")
    chunk._set_product("orthomosaic", ortho)
    export_metashape(chunk, ms)
    assert (ms / "orthomosaic.tif").read_bytes() == b"ortho"
    chunk.products.pop("orthomosaic")  # a product the chunk no longer has: its old copy goes
    export_metashape(chunk, ms)
    assert not (ms / "orthomosaic.tif").exists() and (ms / "cameras.out").exists()


def test_files_of_the_user_survive_an_export(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape

    out = tmp_path / "ms"
    out.mkdir()
    mine = {"dem.tif": b"my dem", "orthomosaic.tif": b"my ortho", "model.mtl": b"my mtl", "notes.txt": b"n"}
    for name, data in mine.items():
        (out / name).write_bytes(data)
    export_metashape(chunk, out, products=False)
    export_metashape(chunk, out, products=False)  # and again: still not ours
    assert all((out / n).read_bytes() == d for n, d in mine.items())


def test_photos_already_in_images_are_never_deleted(tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    ch = _chunk(tmp_path)
    out = tmp_path / "task"
    (out / "images").mkdir(parents=True)
    for c in ch.cameras:  # ODM's layout: the photos of the project live in <out>/images
        dst = out / "images" / Path(c.path).name
        dst.write_bytes(b"photo " + c.label.encode())
        c.path = str(dst)
    for mode in ("copy", "link", "copy"):
        export_webodm(ch, out, photos=mode)
        for c in ch.cameras:
            p = Path(c.path)
            assert p.is_file() and not p.is_symlink() and p.read_bytes() == b"photo " + c.label.encode(), mode
    # a different file of the user under the name of a photo: left alone, with a warning
    ch2 = _chunk(tmp_path / "second")
    out2 = tmp_path / "task2"
    (out2 / "images").mkdir(parents=True)
    (out2 / "images" / "IMG_003.JPG").write_bytes(b"someone else's")
    r = export_webodm(ch2, out2, photos="copy")
    assert (out2 / "images" / "IMG_003.JPG").read_bytes() == b"someone else's"
    assert any("same name" in w for w in r["warnings"])


def test_an_export_of_the_other_kind_is_left_alone(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape, export_webodm

    out = tmp_path / "both"
    export_metashape(chunk, out, products=False)
    export_webodm(chunk, out)
    export_webodm(chunk, out)  # its own earlier files go, the Metashape ones stay
    assert (out / "cameras.out").exists() and (out / "reference_markers.csv").exists()
    assert (out / "gcp_list.txt").exists()
    export_metashape(chunk, out, products=False)
    assert (out / "gcp_list.txt").exists() and (out / "cameras.json").exists()


def _images(out: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in (out / "images").iterdir()}


def _photo_column(out: Path, name: str) -> set[str]:
    col = {"geo.txt": 0, "gcp_list.txt": 5, "check_points.txt": 5}[name]
    return {ln.split()[col] for ln in (out / name).read_text().splitlines()[1:]}


def _distinct_photos(ch) -> None:
    for c in ch.cameras:
        Path(c.path).write_bytes(b"photo " + c.label.encode())


def test_what_is_stale_goes_only_after_everything_is_written(chunk, tmp_path, monkeypatch):
    """An export that stops half way removes nothing and leaves whole files; the next one takes up from there."""
    from pyarchinit_photogrammetry.io import exchange

    out = tmp_path / "odm"
    exchange.export_webodm(chunk, out, photos="copy")
    before = _images(out)
    gcps = (out / "gcp_list.txt").read_bytes()

    def broken(*_a, **_k):
        raise RuntimeError("stopped")

    with monkeypatch.context() as m:
        m.setattr(exchange, "opensfm_camera", broken)
        with pytest.raises(RuntimeError, match="stopped"):
            exchange.export_webodm(chunk, out, photos="list")
    assert _images(out) == before and (out / "gcp_list.txt").read_bytes() == gcps
    assert not [p for p in out.iterdir() if p.name.startswith(".ppg_export_tmp")]
    r = exchange.export_webodm(chunk, out, photos="list")
    assert _images(out) == {} and not list(out.glob("*_old*")), r["warnings"]


def test_an_interrupted_write_leaves_the_earlier_file_whole(chunk, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.io import exchange

    ortho = tmp_path / "ortho.tif"
    ortho.write_bytes(b"first")
    chunk._set_product("orthomosaic", ortho)
    out = tmp_path / "ms"
    exchange.export_metashape(chunk, out)

    def half(path, *_a, **_k):
        Path(path).write_bytes(b"ha")
        raise OSError("disk full")

    monkeypatch.setattr(type(chunk), "export_orthomosaic", lambda self, path: half(path))
    r = exchange.export_metashape(chunk, out)
    assert (out / "orthomosaic.tif").read_bytes() == b"first"  # the product is still the chunk's: its copy stays
    assert "orthomosaic.tif" not in r["files"] and any("disk full" in w for w in r["warnings"])


def test_files_changed_after_the_export_are_not_removed(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape, export_webodm

    ortho = tmp_path / "ortho.tif"
    ortho.write_bytes(b"ortho")
    chunk._set_product("orthomosaic", ortho)
    ms = tmp_path / "ms"
    export_metashape(chunk, ms)
    (ms / "orthomosaic.tif").write_bytes(b"retouched by hand")
    r = export_metashape(chunk, ms)  # written again: the retouched one aside
    assert (ms / "orthomosaic.tif").read_bytes() == b"ortho"
    assert (ms / "orthomosaic_old1.tif").read_bytes() == b"retouched by hand"
    assert any("orthomosaic_old1.tif" in w for w in r["warnings"])
    (ms / "orthomosaic.tif").write_bytes(b"retouched again")
    r = export_metashape(chunk, ms, products=False)  # not written: left where it is
    assert (ms / "orthomosaic.tif").read_bytes() == b"retouched again"
    assert (ms / "orthomosaic_old1.tif").read_bytes() == b"retouched by hand"
    assert any("orthomosaic.tif" in w for w in r["warnings"])

    _distinct_photos(chunk)
    out = tmp_path / "odm"
    export_webodm(chunk, out, photos="copy")
    (out / "images" / "IMG_001.JPG").write_bytes(b"edited")
    for mode in ("copy", "link", "list"):
        r = export_webodm(chunk, out, photos=mode)
        assert (out / "images" / "IMG_001.JPG").read_bytes() == b"edited", mode
        assert any("IMG_001.JPG" in w for w in r["warnings"]), mode


def test_a_manifest_without_sizes_and_times_removes_nothing(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    out = tmp_path / "odm"
    export_webodm(chunk, out, photos="copy")
    names = [p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file() and not p.name.startswith(".")]
    (out / ".ppg_export_webodm.json").write_text(json.dumps({"export": "webodm", "files": names}))
    before = _images(out)
    for m in chunk.markers:
        m.reference.location = None
    export_webodm(chunk, out, photos="list")
    assert _images(out) == before and (out / "gcp_list.txt").exists() and (out / "check_points.txt").exists()


def test_photos_that_cannot_be_read_keep_their_exported_copies(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    _distinct_photos(chunk)
    out = tmp_path / "odm"
    export_webodm(chunk, out, photos="copy")
    before = _images(out)
    (tmp_path / "photos").rename(tmp_path / "unplugged")
    for mode in ("copy", "link", "list"):
        r = export_webodm(chunk, out, photos=mode)
        assert _images(out) == before, mode
        assert any("kept" in w and "IMG_000.JPG" in w for w in r["warnings"]), mode
        assert _photo_column(out, "geo.txt") == set(before)  # the copies are those photos
    (tmp_path / "unplugged").rename(tmp_path / "photos")
    export_webodm(chunk, out, photos="list")  # the disk is back: the copies are no longer needed
    assert _images(out) == {}


@pytest.mark.parametrize("mode", ["copy", "link", "list"])
def test_copies_stay_when_the_project_moved_and_its_photos_are_missing(tmp_path, mode):
    """The photos are stored relative to the project: in a moved project no path is the one of the manifest."""
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    ch = _chunk(tmp_path / "project")
    _distinct_photos(ch)
    ch.document.save()
    out = tmp_path / "odm"
    export_webodm(ch, out, photos="copy")
    before = _images(out)
    (tmp_path / "project" / "photos").rename(tmp_path / "unplugged")
    (tmp_path / "project").rename(tmp_path / "moved")
    ch = ppg.Document.open(tmp_path / "moved" / "p.ppg").chunks[0]
    assert not any(Path(c.path).exists() for c in ch.cameras)
    for _ in range(2):  # and they are still known as copies the second time
        r = export_webodm(ch, out, photos=mode)
        assert _images(out) == before and len(before) == 8
        assert any("kept" in w and "IMG_000.JPG" in w for w in r["warnings"])
    (tmp_path / "unplugged").rename(tmp_path / "moved" / "photos")
    r = export_webodm(ch, out, photos="copy")  # the photos are back
    assert _images(out) == before and len(_photo_column(out, "geo.txt")) == 8
    assert all("EXIF" in w for w in r["warnings"])


def test_with_a_photo_missing_the_copies_of_those_present_still_go(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    _distinct_photos(chunk)
    out = tmp_path / "odm"
    export_webodm(chunk, out, photos="copy")
    Path(chunk.cameras[0].path).unlink()
    export_webodm(chunk, out, photos="list")
    assert _images(out) == {"IMG_000.JPG": b"photo IMG_000"}


def test_files_rewritten_by_a_killed_export_are_still_ours(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    _distinct_photos(chunk)
    out = tmp_path / "odm"
    export_webodm(chunk, out, photos="copy")
    manifest = out / ".ppg_export_webodm.json"
    earlier = manifest.read_bytes()
    chunk.markers[0].reference.location[2] += 1.0
    Path(chunk.cameras[0].path).write_bytes(b"developed again")
    export_webodm(chunk, out, photos="copy")
    manifest.write_bytes(earlier)  # as if killed before its manifest was written
    r = export_webodm(chunk, out, photos="copy")
    assert all("EXIF" in w for w in r["warnings"]) and not list(out.glob("*_old*"))
    for m in chunk.markers:
        m.reference.location = None
    export_webodm(chunk, out, photos="list")
    assert not (out / "gcp_list.txt").exists() and _images(out) == {}


def test_leftovers_of_killed_exports(chunk, tmp_path):
    import os
    import time

    from pyarchinit_photogrammetry.io.exchange import export_webodm

    out = tmp_path / "odm"
    old, recent, similar = (out / n for n in (".ppg_export_tmp_ab12_xyz", ".ppg_export_tmp_cd34_xyz",
                                              ".ppg_export_tmp_notes of mine"))
    for d in (old, recent, similar):
        d.mkdir(parents=True)
        (d / "half.tif").write_bytes(b"half")
    two_days = time.time() - 2 * 86400
    target = tmp_path / "target"
    target.mkdir()
    (target / "a.txt").write_text("a")
    for d in (old, similar, target):
        os.utime(d, (two_days, two_days))
    link = out / ".ppg_export_tmp_ef56_xyz"
    if sys.platform != "win32":
        link.symlink_to(target, target_is_directory=True)
        os.utime(link, (two_days, two_days), follow_symlinks=False)
    export_webodm(chunk, out)
    assert not old.exists() and (recent / "half.tif").exists() and (similar / "half.tif").exists()
    assert (target / "a.txt").exists() and (sys.platform == "win32" or link.is_symlink())


def test_a_missing_photo_is_not_replaced_by_another_of_the_same_name(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    _distinct_photos(chunk)
    out = tmp_path / "odm"
    export_webodm(chunk, out, photos="copy")
    (tmp_path / "other").mkdir()
    twin = tmp_path / "other" / "IMG_000.JPG"
    twin.write_bytes(b"another picture")
    first, second = chunk.cameras[0], chunk.cameras[1]
    Path(first.path).unlink()
    first.enabled = False  # its copy, now the only one, holds the name that the other photo would take
    second.path = str(twin)
    r = export_webodm(chunk, out, photos="copy")
    assert (out / "images" / "IMG_000.JPG").read_bytes() == b"photo IMG_000"
    assert "IMG_000.JPG" not in _photo_column(out, "geo.txt") | _photo_column(out, "gcp_list.txt")
    assert any("IMG_000.JPG" in w for w in r["warnings"])


def test_files_in_the_way_are_moved_aside(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape, export_webodm

    out = tmp_path / "odm"
    out.mkdir()
    (out / "geo.txt").write_text("mine")
    (out / "geo_old1.txt").write_text("mine too")
    r = export_webodm(chunk, out)
    assert (out / "geo_old2.txt").read_text() == "mine" and (out / "geo_old1.txt").read_text() == "mine too"
    assert (out / "geo.txt").read_text().startswith("EPSG") and any("geo_old2.txt" in w for w in r["warnings"])
    # unchanged files of either kind are replaced without copies (README.txt is of both)
    export_metashape(chunk, out, products=False)
    r = export_webodm(chunk, out)
    assert not (out / "README_old1.txt").exists() and not (out / "geo_old3.txt").exists()
    assert "WebODM" in (out / "README.txt").read_text()
    assert not any("aside" in w or "changed" in w for w in r["warnings"])


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_links_under_an_output_name_are_not_written_through(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    out = tmp_path / "odm"
    out.mkdir()
    target = tmp_path / "elsewhere.txt"
    target.write_text("untouched")
    (out / "geo.txt").symlink_to(target)
    export_webodm(chunk, out)
    assert target.read_text() == "untouched" and not (out / "geo.txt").is_symlink()
    assert (out / "geo_old1.txt").is_symlink() and (out / "geo_old1.txt").read_text() == "untouched"
    # images/ itself a link to a folder of the user: nothing is written in that folder
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "IMG_002.JPG").write_bytes(b"another picture")
    two = tmp_path / "two"
    two.mkdir()
    (two / "images").symlink_to(folder, target_is_directory=True)
    r = export_webodm(chunk, two, photos="copy")
    assert [p.name for p in folder.iterdir()] == ["IMG_002.JPG"] and (two / "images").is_symlink()
    assert "IMG_002.JPG" not in _photo_column(two, "geo.txt") and any("images/" in w for w in r["warnings"])


def test_products_the_project_reads_from_the_folder_stay(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape

    ortho = tmp_path / "ortho.tif"
    ortho.write_bytes(b"ortho")
    chunk._set_product("orthomosaic", ortho)
    out = tmp_path / "ms"
    export_metashape(chunk, out)
    chunk._set_product("orthomosaic", out / "orthomosaic.tif")  # the project now reads the exported one
    r = export_metashape(chunk, out)
    assert "orthomosaic.tif" in r["products"]
    export_metashape(chunk, out, products=False)
    assert (out / "orthomosaic.tif").read_bytes() == b"ortho" and not (out / "orthomosaic_old1.tif").exists()
    # the same file read by another chunk of the project, while this one exports its own
    other = chunk.document.add_chunk("Altro")
    other._set_product("orthomosaic", out / "orthomosaic.tif")
    ortho.write_bytes(b"new ortho")
    chunk._set_product("orthomosaic", ortho)
    r = export_metashape(chunk, out)
    assert (out / "orthomosaic.tif").read_bytes() == b"ortho" and "orthomosaic.tif" not in r["products"]
    assert any("orthomosaic.tif" in w for w in r["warnings"])


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_photo_paths_that_are_links_of_an_earlier_export_keep_working(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    _distinct_photos(chunk)
    out = tmp_path / "odm"
    export_webodm(chunk, out, photos="link")
    for c in chunk.cameras:
        c.path = str(out / "images" / Path(c.path).name)
    for mode in ("copy", "list", "link", "copy"):
        export_webodm(chunk, out, photos=mode)
        assert all(Path(c.path).read_bytes() == b"photo " + c.label.encode() for c in chunk.cameras), mode
        assert len(_photo_column(out, "geo.txt")) == 8, mode


def test_blocked_photos_are_left_out_of_the_tables(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    _distinct_photos(chunk)
    for mode in ("copy", "link", "list"):
        out = tmp_path / mode
        (out / "images").mkdir(parents=True)
        (out / "images" / "IMG_003.JPG").write_bytes(b"someone else's")
        (out / "images" / "IMG_004.JPG").write_bytes(b"photo IMG_004")  # the very photo, put there by hand
        r = export_webodm(chunk, out, photos=mode)
        for table in ("geo.txt", "gcp_list.txt", "check_points.txt"):
            names = _photo_column(out, table)
            assert "IMG_003.JPG" not in names and "IMG_004.JPG" in names, (mode, table)
        assert any("IMG_003.JPG" in w and "gcp_list.txt" in w for w in r["warnings"]), mode


def test_photos_in_images_through_every_mode(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    out = tmp_path / "task"
    (out / "images").mkdir(parents=True)
    for c in chunk.cameras:
        c.path = str(out / "images" / Path(c.path).name)
    _distinct_photos(chunk)
    before = _images(out)
    for mode in ("copy", "link", "copy", "list", "copy"):
        export_webodm(chunk, out, photos=mode)
        assert _images(out) == before and not any(p.is_symlink() for p in (out / "images").iterdir()), mode
        assert _photo_column(out, "geo.txt") == set(before), mode


def test_a_manifest_reaches_nothing_outside_the_folder(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    outside = tmp_path / "outside.txt"
    outside.write_text("untouched")
    st = outside.stat()
    out = tmp_path / "odm"
    out.mkdir()
    entry = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    (out / ".ppg_export_webodm.json").write_text(
        json.dumps({"export": "webodm", "files": {"../outside.txt": entry, str(outside): entry}}))
    export_webodm(chunk, out)
    assert outside.read_text() == "untouched"


def test_photo_names_that_differ_only_in_case(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import _image_names

    chunk.cameras[1].path = str(tmp_path / "other" / "img_000.jpg")
    names = list(_image_names(chunk.cameras).values())
    assert names[:2] == ["IMG_000.JPG", "2_img_000.jpg"]


def test_webodm_photos_copied_or_linked(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    export_webodm(chunk, tmp_path / "copy", photos="copy")
    assert sorted(p.name for p in (tmp_path / "copy" / "images").iterdir()) == sorted(
        Path(c.path).name for c in chunk.cameras)
    export_webodm(chunk, tmp_path / "link", photos="link")
    linked = list((tmp_path / "link" / "images").iterdir())
    assert len(linked) == len(chunk.cameras)
    if sys.platform != "win32":
        assert all(p.is_symlink() for p in linked)
    listed = (tmp_path / "copy" / "images.txt")
    assert not listed.exists()
    with pytest.raises(ValueError):
        export_webodm(chunk, tmp_path / "bad", photos="move")


def test_webodm_without_crs_warns(tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_webodm

    ch = _chunk(tmp_path, crs="LOCAL")
    out = export_webodm(ch, tmp_path / "odm")
    assert "gcp_list.txt" not in out["files"] and "geo.txt" not in out["files"]
    assert {"images.txt", "cameras.json", "README.txt"} <= set(out["files"])
    assert any("coordinate system" in w for w in out["warnings"])


# ---------------------------------------------------------------- Metashape
def _read_bundler(path: Path):
    """A tiny reader of Bundler v0.3: cameras ``(f, k1, k2, R, t)`` and points ``(xyz, rgb, views)``."""
    tok = path.read_text().split("\n", 1)[1].split()
    it = iter(tok)
    n_cams, n_pts = int(next(it)), int(next(it))
    cams = []
    for _ in range(n_cams):
        f, k1, k2 = (float(next(it)) for _ in range(3))
        r = np.array([float(next(it)) for _ in range(9)]).reshape(3, 3)
        t = np.array([float(next(it)) for _ in range(3)])
        cams.append((f, k1, k2, r, t))
    pts = []
    for _ in range(n_pts):
        xyz = np.array([float(next(it)) for _ in range(3)])
        rgb = [int(next(it)) for _ in range(3)]
        views = []
        for _ in range(int(next(it))):
            views.append((int(next(it)), int(next(it)), float(next(it)), float(next(it))))
        pts.append((xyz, rgb, views))
    return cams, pts


def test_metashape_bundler_round_trip(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape

    out = export_metashape(chunk, tmp_path / "ms", products=False)
    cams, pts = _read_bundler(tmp_path / "ms" / "cameras.out")
    assert not any("projected" in w for w in out["warnings"])
    off = out["offset"]
    assert np.all(np.mod(off, 100) == 0) and np.linalg.norm(off) > 1e6  # a round shift near the photos
    listed = (tmp_path / "ms" / "list.txt").read_text().splitlines()
    assert listed == [Path(c.path).name for c in chunk.cameras]  # bare names: no folders of this computer
    _s, rot, _t = geometry.decompose_similarity(chunk.transform)
    flip = np.diag([1.0, -1.0, -1.0])
    for c, (f, k1, k2, r, t) in zip(chunk.cameras, cams):
        centre = -r.T @ t + off
        assert np.allclose(centre, chunk.to_world(c.center[None])[0], atol=1e-6)
        assert np.allclose(flip @ r, (rot @ c.transform[:3, :3]).T, atol=1e-9)
    assert len(pts) == out["points"] > 100
    # reprojection with Bundler's model: exact for the centred RADIAL sensor; for the OPENCV one the principal
    # point offset (~13 px), fx != fy and p1, p2 are not in Bundler: within 20 px there
    worst = {0: 0.0, 1: 0.0}
    for xyz, _rgb, views in pts:
        for ci, _kp, x, y in views:
            f, k1, k2, r, t = cams[ci]
            p = r @ xyz + t
            q = -p[:2] / p[2]
            n2 = q @ q
            proj = f * (1 + k1 * n2 + k2 * n2 * n2) * q
            key = chunk.cameras[ci].sensor_key
            worst[key] = max(worst[key], float(np.linalg.norm(proj - [x, y])))
    assert worst[0] < 1e-6 and worst[1] < 20.0


def test_metashape_bundler_max_points_and_no_model(tmp_path):
    from pyarchinit_photogrammetry.io.exchange import _write_bundler

    ch = _chunk(tmp_path, with_reconstruction=False)  # tie points projected in the photos
    (tmp_path / "b").mkdir()
    b = _write_bundler(ch, tmp_path / "b", max_points=50)
    cams, pts = _read_bundler(tmp_path / "b" / "cameras.out")
    assert b["points"] == len(pts) == 50 and all(len(v) >= 2 for _x, _c, v in pts)
    assert not b["measured"]
    from pyarchinit_photogrammetry.io.exchange import export_metashape

    out = export_metashape(ch, tmp_path / "ms", products=False)
    assert any("projected" in w for w in out["warnings"])
    assert "not image measurements" in (tmp_path / "ms" / "README.txt").read_text()


def test_metashape_photos_with_the_same_name(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape

    other = tmp_path / "other"
    other.mkdir()
    twin = other / Path(chunk.cameras[0].path).name
    twin.write_bytes(b"x")
    chunk.cameras[1].path = str(twin)  # two photos named IMG_000.JPG in two folders
    out = export_metashape(chunk, tmp_path / "ms", products=False)
    listed = (tmp_path / "ms" / "list.txt").read_text().splitlines()
    assert listed[:2] == ["IMG_000.JPG", "2_IMG_000.JPG"] and len(set(listed)) == len(listed)
    with open(tmp_path / "ms" / "reference_cameras.csv") as fh:
        labels = [r[0] for r in csv.reader(fh)][1:]
    assert labels[:2] == ["IMG_000", "2_IMG_000"]
    with open(tmp_path / "ms" / "marker_projections.csv") as fh:
        photos = {r[1] for r in csv.reader(fh)} - {"Photo"}
    assert photos <= set(labels)
    assert any("share their file name" in w for w in out["warnings"])


def test_metashape_calibration_xml_round_trip(chunk, tmp_path):
    from pyarchinit_photogrammetry.integrations.metashape import metashape_pixels
    from pyarchinit_photogrammetry.io.exchange import export_metashape

    out = export_metashape(chunk, tmp_path / "ms", products=False)
    for s in chunk.sensors.values():
        root = ET.parse(tmp_path / "ms" / f"calibration_{s.label.replace(' ', '_')}.xml").getroot()
        assert root.tag == "calibration" and root.findtext("projection") == "frame"
        w, h = int(root.findtext("width")), int(root.findtext("height"))
        assert (w, h) == (s.width, s.height)
        calib = {k: float(root.findtext(k)) for k in ("f", "cx", "cy", "b1", "b2", "k1", "k2", "k3", "k4", "p1", "p2",
                                                       "p3", "p4") if root.find(k) is not None}
        gx, gy = np.meshgrid(np.linspace(0.5, w - 0.5, 13), np.linspace(0.5, h - 0.5, 9))
        dirs = s.unproject(np.column_stack([gx.ravel(), gy.ravel()]))
        mine = s.project(np.column_stack([dirs, np.ones(len(dirs))]))
        assert np.abs(metashape_pixels(calib, w, h, dirs) - mine).max() < 0.01
        assert out["calibration_residuals"][s.label] < 0.01


def test_metashape_reference_csvs(chunk, tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape

    export_metashape(chunk, tmp_path / "ms", products=False)
    with open(tmp_path / "ms" / "reference_markers.csv") as fh:
        rows = list(csv.reader(fh))
    assert rows[0][0] == "#Label" and len(rows) == 6
    for r in rows[1:]:
        mk = chunk.marker(r[0])
        assert np.allclose([float(v) for v in r[1:4]], mk.reference.location, atol=1e-6)
        assert r[7] == ("0" if mk.checkpoint else "1")
    with open(tmp_path / "ms" / "reference_cameras.csv") as fh:
        rows = list(csv.reader(fh))
    assert len(rows) == 1 + len(chunk.aligned_cameras)
    for r in rows[1:]:
        c = chunk.camera(r[0])
        assert np.allclose([float(v) for v in r[1:4]], chunk.to_world(c.center[None])[0], atol=1e-5)
    assert (tmp_path / "ms" / "crs.txt").read_text().startswith("EPSG:32633")


def test_metashape_without_crs(tmp_path):
    from pyarchinit_photogrammetry.io.exchange import export_metashape

    ch = _chunk(tmp_path, crs="LOCAL")
    out = export_metashape(ch, tmp_path / "ms")
    assert np.allclose(out["offset"], 0) and out["products"] == []
    assert (tmp_path / "ms" / "crs.txt").read_text().startswith("LOCAL")
    assert any("coordinate system" in w for w in out["warnings"])


def test_exports_of_the_processed_trench_and_the_commands(processed, tmp_path):
    """The trench processed by the pipeline: the products beside the Metashape files, and both commands."""
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc, ch, _ = processed
    r = CliRunner().invoke(app, ["export-metashape", str(doc.path), str(tmp_path / "ms"), "--max-points", "500"])
    assert r.exit_code == 0, r.output
    names = {p.name for p in (tmp_path / "ms").iterdir()}
    assert {"cameras.out", "list.txt", "dem.tif", "orthomosaic.tif", "model.obj", "README.txt"} <= names
    assert names & {"dense_cloud.laz", "dense_cloud.las"}
    r = CliRunner().invoke(app, ["export-webodm", str(doc.path), str(tmp_path / "odm")])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "odm" / "gcp_list.txt").exists() and (tmp_path / "odm" / "geo.txt").exists()
