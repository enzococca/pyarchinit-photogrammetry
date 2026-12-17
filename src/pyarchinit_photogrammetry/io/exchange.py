"""Exports that let a project go on in Agisoft Metashape or in WebODM/ODM.

The program imports both (:mod:`..integrations.metashape`, :mod:`..integrations.webodm`); these are the
way back, written with public, documented formats only.

WebODM / ODM (:func:`export_webodm`), a folder to upload as a task or to give to ODM:

* the photos (``images/``, copied or linked) or ``images.txt`` with their paths;
* ``gcp_list.txt``: ODM's ground control file - the CRS on the first line, then
  ``geo_x geo_y geo_z im_x im_y image_name gcp_name`` for every measurement of a referenced marker. ODM's
  pixels have the centre of the first pixel at (0, 0) (OpenSfM), this program's at (0.5, 0.5) (COLMAP);
* ``geo.txt``: ODM's image geolocation file, ``image_name x y z yaw pitch roll horz_accuracy vert_accuracy``
  for the aligned photos in the chunk CRS. The angles are written ``nan``: ODM reads them as the yaw, pitch
  and roll of a drone body (``opendm/photo.py``, ``compute_opk``) through an ECEF construction that has no
  exact inverse from a camera rotation, and NaN is what ODM takes for "no angles"; the positions and their
  accuracies are what it uses;
* ``cameras.json``: the calibrations as OpenSfM cameras (``--cameras``), normalised by the longer side of
  the photo, the inverse of :func:`..integrations.webodm.sensor_from_opensfm`; keyed by the camera id
  ODM derives from the EXIF of the photos (``v2 make model width height projection focal_ratio``), which is
  how ODM matches a calibration to its photos, and with one sensor also by ``all`` (every camera);
* ``README.txt`` with the ODM options.

Metashape (:func:`export_metashape`), a folder for *File > Import*:

* ``cameras.out`` + ``list.txt``: the aligned photos and the tie points with their observations in the
  Bundler v0.3 format (*Import Cameras*), in a local frame: the chunk CRS minus ``offset`` (``transform.txt``);
* ``calibration_<sensor>.xml``: the calibration of every sensor in Agisoft's camera calibration XML
  (*Tools > Camera Calibration > Load*): ``cx, cy`` from the centre of the photo, Metashape's ``p1, p2``
  OpenCV's ``p2, p1`` (the inverse of the mapping of :mod:`..integrations.metashape`);
* ``reference_cameras.csv``, ``reference_markers.csv``, ``crs.txt``: the reference for *Import Reference*;
* ``marker_projections.csv``: where every marker was measured in the photos (Bundler cannot carry it);
* the products (dense cloud LAZ/LAS, model OBJ, DEM and orthomosaic GeoTIFF) in the chunk CRS;
* ``README.txt`` with the steps in Metashape.

Exporting again into the same folder: the exporter only ever removes files that its own previous export of the same
kind wrote into that folder (``.ppg_export_<kind>.json``), and never the photo a camera of the chunk reads.
"""
from __future__ import annotations

import csv
import os
import shutil
import warnings as _warnings
from pathlib import Path

import numpy as np

from ..core import crs as crs_mod
from ..core import geometry
from .exports import opk_from_rotation

DEFAULT_ACCURACY = 0.1  # metres: the accuracy given to the positions of photos without a reference of their own
FISHEYE_MODELS = {"SIMPLE_RADIAL_FISHEYE", "RADIAL_FISHEYE", "OPENCV_FISHEYE"}
# geo.txt: yaw pitch roll left out (ODM's GeoFile takes NaN for "no angles"; see the module docstring)
NO_ANGLES = "nan nan nan"
_FLIP = np.diag([1.0, -1.0, -1.0])  # OpenCV camera axes (y down, z forward) <-> Bundler's (y up, looking down -z)


# ------------------------------------------------------------------ shared helpers
def _world_pose(chunk, cam) -> tuple[np.ndarray, np.ndarray]:
    """The camera centre in the chunk CRS and its rotation world_from_cam (OpenCV axes)."""
    _s, rot, _t = geometry.decompose_similarity(chunk.transform)
    centre = chunk.to_world(np.asarray(cam.transform[:3, 3], float)[None])[0]
    return centre, rot @ np.asarray(cam.transform[:3, :3], float)


def intrinsics(sensor) -> dict:
    """``fx, fy, cx, cy`` (COLMAP pixels) and the distortion terms of a sensor: ``k1..k6`` (radial; ``k4..k6``
    the rational part of FULL_OPENCV, or the fourth coefficient of OPENCV_FISHEYE in ``k4``), ``p1, p2``
    (OpenCV's order), ``fisheye`` and ``exact`` (False for models whose extra terms are dropped)."""
    m, p = sensor.model, [float(v) for v in sensor.params]
    out = {"k1": 0.0, "k2": 0.0, "k3": 0.0, "k4": 0.0, "k5": 0.0, "k6": 0.0, "p1": 0.0, "p2": 0.0,
           "fisheye": m in FISHEYE_MODELS, "exact": True}
    if m in ("SIMPLE_PINHOLE", "SIMPLE_RADIAL", "RADIAL", "SIMPLE_RADIAL_FISHEYE", "RADIAL_FISHEYE"):
        out.update(fx=p[0], fy=p[0], cx=p[1], cy=p[2])
        rest = p[3:]
        for k, v in zip(("k1", "k2"), rest):
            out[k] = v
        return out
    out.update(fx=p[0], fy=p[1], cx=p[2], cy=p[3])
    if m in ("OPENCV", "FULL_OPENCV"):
        out.update(k1=p[4], k2=p[5], p1=p[6], p2=p[7])
        if m == "FULL_OPENCV":
            out.update(k3=p[8], k4=p[9], k5=p[10], k6=p[11])
    elif m == "OPENCV_FISHEYE":
        out.update(k1=p[4], k2=p[5], k3=p[6], k4=p[7])
    elif m != "PINHOLE":  # FOV, THIN_PRISM_FISHEYE: only the focal length and the principal point
        out["exact"] = False
    return out


def _safe(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in str(text)) or "sensor"


def _image_names(cameras) -> dict[int, str]:
    """A file name per camera, unique in the folder: the photo's name, or ``<n>_<name>`` when two share it."""
    names, used = {}, set()
    for cam in cameras:
        name = Path(cam.path).name
        if name in used:
            stem, n = name, 2
            while f"{n}_{stem}" in used:
                n += 1
            name = f"{n}_{stem}"
        used.add(name)
        names[cam.key] = name
    return names


def _relative(path, folder: Path) -> str:
    """``path`` relative to ``folder`` (forward slashes), or absolute when there is no relative path (another
    drive on Windows)."""
    try:
        return Path(os.path.relpath(Path(path).resolve(), Path(folder).resolve())).as_posix()
    except ValueError:
        return Path(path).resolve().as_posix()


def _odm_crs_line(crs: str) -> str:
    """The CRS of a chunk as ODM reads it on the first line of its files: ``EPSG:<code>`` (the horizontal
    part of a compound system), else a PROJ string."""
    code = crs_mod.epsg_code(crs)
    if code:
        return f"EPSG:{code}"
    return crs_mod.to_pyproj(crs_mod.horizontal(crs)).to_proj4()


def _accuracy(ref, default: float) -> tuple[float, float]:
    """Horizontal and vertical accuracy of a reference (metres), ``default`` without one."""
    if ref is None or not ref.location or not ref.accuracy:
        return default, default
    a = [float(v) for v in ref.accuracy] + [float(ref.accuracy[-1])] * (3 - len(ref.accuracy))
    return max(a[0], a[1]), a[2]


def _fmt(v: float, digits: int = 6) -> str:
    return f"{float(v):.{digits}f}"


def _measured(marker):
    """The measurements of a marker in the photos: placed by hand or detected (not the estimates)."""
    return [(k, p) for k, p in marker.projections.items() if p.measured]


# An export into a folder that holds an earlier export of the same kind first removes the files that earlier export
# wrote, as its manifest (one per kind) lists them. The exporter only ever removes files that its own previous export
# of the same kind wrote into that folder, and never the photo a camera of the chunk reads: no manifest, nothing
# removed. Files of the user are overwritten only when this export writes a file of that very name.


REMOVAL_RULE = ("Exporting again into this folder removes only the files the previous export of the same kind wrote "
                "here (listed in its .ppg_export_<kind>.json), never a photo and never other files.")


def _manifest(kind: str) -> str:
    return f".ppg_export_{kind}.json"


def _state(out: Path) -> dict[str, tuple[int, int]]:
    """Every file under ``out`` (links included, not followed) with its modification time and size."""
    found = {}
    for root, _dirs, names in os.walk(out):
        for n in names:
            p = Path(root) / n
            try:
                st = p.lstat()
            except OSError:
                continue
            found[Path(os.path.relpath(p, out)).as_posix()] = (st.st_mtime_ns, st.st_size)
    for kind in ("webodm", "metashape"):
        found.pop(_manifest(kind), None)
    return found


def _same(a, b) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _clear_previous(out: Path, kind: str, sources) -> tuple[dict, set[str]]:
    """Remove the files the previous export of ``kind`` wrote into ``out`` (its manifest), never one of ``sources``
    (the photos of the chunk; a link is removed, not what it points to). Returns the state of the folder after
    and the files of that manifest (gone now, or kept because they are a photo)."""
    import json

    listed: list[str] = []
    try:
        data = json.loads((out / _manifest(kind)).read_text(encoding="utf-8"))
        if data.get("export") == kind:
            listed = [str(f) for f in data.get("files", [])]
    except (OSError, ValueError, AttributeError):
        pass
    root = out.resolve()
    for rel in listed:
        p = out / rel
        try:
            parent = p.parent.resolve()
        except OSError:
            continue
        if not (parent == root or root in parent.parents):
            continue
        if p.is_symlink():
            p.unlink()
        elif p.is_file() and not any(_same(p, src) for src in sources):
            p.unlink()
    return _state(out), set(listed)


def _write_manifest(out: Path, before: dict, kind: str, keep=()) -> None:
    """The manifest of this export: the files it made or changed under ``out`` (and ``keep``: photos it found in
    place are not among them)."""
    import json

    after = _state(out)
    files = sorted({f for f, st in after.items() if before.get(f) != st} | set(keep))
    (out / _manifest(kind)).write_text(json.dumps({"export": kind, "files": files}, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ WebODM / ODM
def opensfm_camera(sensor) -> tuple[dict, list[str]]:
    """An OpenSfM camera of ``cameras.json`` for a sensor and the warnings: ``brown`` for frame cameras
    (``fisheye_opencv`` for fisheye lenses), normalised by the longer side of the photo, the principal point
    from the centre of the photo."""
    w, h = int(sensor.width), int(sensor.height)
    size = float(max(w, h))
    it = intrinsics(sensor)
    warns = []
    cam = {"width": w, "height": h, "focal_x": it["fx"] / size, "focal_y": it["fy"] / size,
           "c_x": (it["cx"] - w / 2.0) / size, "c_y": (it["cy"] - h / 2.0) / size}
    if it["fisheye"]:
        cam.update(projection_type="fisheye_opencv", k1=it["k1"], k2=it["k2"], k3=it["k3"], k4=it["k4"])
    else:
        cam.update(projection_type="brown", k1=it["k1"], k2=it["k2"], k3=it["k3"], p1=it["p1"], p2=it["p2"])
        if it["k4"] or it["k5"] or it["k6"]:
            warns.append(f"{sensor.label}: the rational terms k4-k6 of FULL_OPENCV are not in OpenSfM's brown model")
    if not it["exact"]:
        warns.append(f"{sensor.label}: the {sensor.model} distortion is not carried (focal length and principal "
                     f"point only)")
    return cam, warns


def odm_focal_ratio(exif: dict | None, width: int) -> tuple[float, bool]:
    """The focal ratio ODM gives a photo (``opendm/photo.py``, ``extract_focal``): the 35 mm equivalent over 36,
    else the focal length over the sensor width from FocalPlaneXResolution, else 0.85. The flag is True for
    that last guess, where ODM looks the camera up in OpenSfM's sensor database first (not available here)."""
    exif = exif or {}
    f35 = exif.get("focal_length_35mm")
    if f35 and float(f35) > 0:
        return float(f35) / 36.0, False
    focal, pitch = exif.get("focal_length_mm"), exif.get("focal_plane_mm_per_px")
    if focal and pitch:
        return float(focal) / (int(width) * float(pitch)), False
    return 0.85, True


def opensfm_camera_id(sensor, exif: dict | None, projection: str) -> str:
    """The camera id ODM gives the photos of a sensor, as ``Photo.camera_id`` of ``opendm/photo.py`` makes it:
    ``v2 <make> <model> <width> <height> <projection> <focal ratio>`` in lower case, make and model as the EXIF
    has them (empty when missing; the make is not taken out of the model), the focal ratio of
    :func:`odm_focal_ratio` cut to six characters."""
    exif = exif or {}
    make = str(exif.get("make") or "").strip()
    model = str(exif.get("model") or "").strip()
    ratio, _guess = odm_focal_ratio(exif, sensor.width)
    return " ".join(["v2", make, model, str(int(sensor.width)), str(int(sensor.height)), projection,
                     str(float(ratio))[:6]]).lower()


def _sensor_exif(chunk, sensor_key: int) -> dict | None:
    from .exif import read_exif

    for cam in chunk.cameras:
        if cam.sensor_key == sensor_key and Path(cam.path).exists():
            try:
                return read_exif(cam.path)
            except Exception:
                return None
    return None


def export_webodm(chunk, out, photos: str = "list", accuracy: float = DEFAULT_ACCURACY, progress=None) -> dict:
    """A folder for a WebODM/ODM task from ``chunk`` (see the module docstring). ``photos``: ``list``
    (``images.txt`` with the paths), ``copy`` or ``link`` (``images/`` with copies or symbolic links).
    ``accuracy``: the accuracy (m) given in ``geo.txt`` to the photos without a reference of their own.
    Without a CRS (a local frame) ``gcp_list.txt`` and ``geo.txt`` are left out with a warning.
    Returns ``{"folder", "files", "photos", "geolocated", "markers", "projections", "warnings"}``."""
    from ..core.progress import as_progress

    if photos not in ("list", "copy", "link"):
        raise ValueError("photos: list, copy or link")
    progress = as_progress(progress)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cams = [c for c in chunk.cameras if c.enabled]
    sources = [c.path for c in chunk.cameras]
    before, _previous = _clear_previous(out, "webodm", sources)
    if not cams:
        raise RuntimeError(f"no enabled photo in chunk {chunk.label}")
    names = _image_names(cams)
    warns: list[str] = []
    files: list[str] = []
    # -- photos
    progress(0.02, "Foto")
    missing = [c for c in cams if not Path(c.path).exists()]
    missing_keys = {c.key for c in missing}
    if missing:
        warns.append(f"{len(missing)} photos not found on this computer (first: {Path(missing[0].path).name})")
    if photos == "list":
        (out / "images.txt").write_text("".join(f"{_relative(c.path, out)}\n" for c in cams), encoding="utf-8")
        files.append("images.txt")
        renamed = [c for c in cams if names[c.key] != Path(c.path).name]
        if renamed:
            warns.append(f"{len(renamed)} photos share their file name with another: copy or link them "
                         f"(the names in gcp_list.txt and geo.txt are those of images/)")
    else:
        img = out / "images"
        img.mkdir(exist_ok=True)
        copied = 0
        blocked: list[str] = []
        for i, c in enumerate(cams):
            if c.key in missing_keys:
                continue
            dst = img / names[c.key]
            if _same(dst, c.path):  # the photo is already there (it may be the photo itself): left as it is
                continue
            if dst.is_symlink():  # a link of an earlier export or of the user: pointing elsewhere, replaced
                dst.unlink()
            elif dst.exists():  # a different file of the user under that name: never overwritten
                blocked.append(names[c.key])
                continue
            if photos == "copy":
                shutil.copy2(c.path, dst)
            else:
                try:
                    os.symlink(Path(c.path).resolve(), dst)
                except OSError:  # no right to make links (Windows without developer mode): a copy
                    shutil.copy2(c.path, dst)
                    copied += 1
            if i % 20 == 0:
                progress(0.02 + 0.7 * i / len(cams), f"Foto {i + 1}/{len(cams)}")
        files.append("images/")
        if copied:
            warns.append(f"{copied} photos copied: links could not be made on this computer")
        if blocked:
            warns.append(f"{len(blocked)} photos not written: images/ holds another file of the same name "
                         f"(first: {blocked[0]})")
    georef = not crs_mod.is_local(chunk.crs)
    by_key = {c.key: c for c in cams}
    n_geo = n_markers = n_proj = 0
    if not georef:
        warns.append("the chunk has no coordinate system (local frame): gcp_list.txt and geo.txt not written")
    else:
        header = _odm_crs_line(chunk.crs) + "\n"
        # -- geo.txt: the aligned photos where the alignment put them, the others at their reference; no angles
        lines = []
        for c in cams:
            if c.aligned:
                centre, rot = _world_pose(chunk, c)
                h, v = _accuracy(c.reference, accuracy) if c.reference.enabled else (accuracy, accuracy)
                lines.append(f"{names[c.key]} {_fmt(centre[0])} {_fmt(centre[1])} {_fmt(centre[2])} "
                             f"{NO_ANGLES} {_fmt(h, 4)} {_fmt(v, 4)}\n")
            elif c.reference.location and c.reference.enabled and len(c.reference.location) >= 3:
                x, y, z = (float(t) for t in c.reference.location[:3])
                h, v = _accuracy(c.reference, accuracy)
                lines.append(f"{names[c.key]} {_fmt(x)} {_fmt(y)} {_fmt(z)} {NO_ANGLES} {_fmt(h, 4)} {_fmt(v, 4)}\n")
        if lines:
            (out / "geo.txt").write_text(header + "".join(lines), encoding="utf-8")
            files.append("geo.txt")
            n_geo = len(lines)
        else:
            warns.append("no aligned or referenced photo: geo.txt not written")
        # -- gcp_list.txt: the referenced markers measured in the photos (ODM pixels: COLMAP's - 0.5)
        control, check = [], []
        for m in chunk.markers:
            loc = m.reference.location
            if not loc or len(loc) < 3 or not m.reference.enabled:
                continue
            rows = []
            for ck, pr in _measured(m):
                cam = by_key.get(ck)
                if cam is None:
                    continue
                rows.append(f"{_fmt(loc[0])} {_fmt(loc[1])} {_fmt(loc[2])} {pr.x - 0.5:.6f} {pr.y - 0.5:.6f} "
                            f"{names[ck]} {_safe(m.label)}\n")
            if not rows:
                continue
            (check if m.checkpoint else control).append(rows)
        if control:
            (out / "gcp_list.txt").write_text(header + "".join(r for rows in control for r in rows), encoding="utf-8")
            files.append("gcp_list.txt")
            n_markers, n_proj = len(control), sum(len(r) for r in control)
        else:
            warns.append("no marker with reference coordinates measured in the photos: gcp_list.txt not written")
        if check:  # ODM has no check points in gcp_list.txt: kept apart, in the same format
            (out / "check_points.txt").write_text(header + "".join(r for rows in check for r in rows), encoding="utf-8")
            files.append("check_points.txt")
    # -- cameras.json
    progress(0.8, "Calibrazioni")
    cameras_json = {}
    used = sorted({c.sensor_key for c in cams})
    for key in used:
        s = chunk.sensors[key]
        cam, w = opensfm_camera(s)
        warns += w
        exif = _sensor_exif(chunk, key)
        if odm_focal_ratio(exif, s.width)[1] and len(used) > 1:
            warns.append(f"{s.label}: no focal length in the EXIF to make ODM's camera id; ODM may take it from "
                         f"its sensor database and then not apply this calibration")
        cameras_json[opensfm_camera_id(s, exif, cam["projection_type"])] = cam
    if len(used) == 1:  # one camera: ODM applies the "all" entry to every camera model, whatever its id
        cameras_json["all"] = dict(next(iter(cameras_json.values())))
    import json

    (out / "cameras.json").write_text(json.dumps(cameras_json, indent=2), encoding="utf-8")
    files.append("cameras.json")
    lens = sorted({c["projection_type"] for c in cameras_json.values()})
    (out / "README.txt").write_text(_webodm_readme(photos, files, lens, chunk.label), encoding="utf-8")
    files.append("README.txt")
    _write_manifest(out, before, "webodm")
    progress(1.0, "Cartella per WebODM pronta")
    return {"folder": out, "files": files, "photos": len(cams), "geolocated": n_geo, "markers": n_markers,
            "projections": n_proj, "warnings": warns}


def _webodm_readme(photos: str, files: list[str], lens: list[str], label: str) -> str:
    lines = [f"WebODM / ODM task from the chunk \"{label}\" (PyArchInit Photogrammetry)", "",
             "Files:"]
    desc = {
        "images/": "the photos of the task",
        "images.txt": "the photos to upload, relative to this folder (ODM does not read this file: upload the "
                      "photos with the task or put them in images/)",
        "gcp_list.txt": "ground control points measured in the photos (ODM's GCP file; WebODM: add it to the "
                        "photos of the task, ODM picks it up from the project folder or with --gcp)",
        "check_points.txt": "check points in the same format: ODM has none, keep them to verify the result",
        "geo.txt": "the positions of the photos with their accuracy, angles left out (nan) "
                   "(ODM option --geo geo.txt; WebODM: add it to the photos of the task)",
        "cameras.json": "the calibrations of the cameras (ODM option --cameras cameras.json)",
    }
    lines += [f"  {f:18} {desc[f]}" for f in files if f in desc]
    lines += ["", "ODM options:",
              "  --cameras cameras.json   use these calibrations (applied to the photos whose camera id matches the "
              "key of the file, made from their EXIF; the key 'all', written for a single camera, applies to every "
              "photo)",
              f"  --camera-lens {lens[0] if len(lens) == 1 else 'auto'}"
              "      the lens model of cameras.json",
              "  --geo geo.txt            the positions of the photos (instead of their GPS)",
              "  gcp_list.txt             found by name in the project folder (or --gcp gcp_list.txt)",
              "", "Pixel coordinates in gcp_list.txt: the centre of the first pixel at (0, 0), as ODM reads them.",
              "Add --use-fixed-camera-params to keep the calibrations as they are."]
    if photos == "list":
        lines += ["", "The photos were not copied: images.txt lists them."]
    lines += ["", REMOVAL_RULE]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ Metashape
def metashape_calibration(sensor) -> tuple[dict, str, list[str]]:
    """Metashape's calibration of a sensor: the terms (``f``, ``cx``, ``cy`` from the centre, ``b1``, ``k1..k4``,
    ``p1``, ``p2`` in Metashape's order), the projection (``frame`` or ``fisheye``) and the warnings."""
    w, h = int(sensor.width), int(sensor.height)
    it = intrinsics(sensor)
    warns = []
    calib = {"f": it["fy"], "cx": it["cx"] - w / 2.0, "cy": it["cy"] - h / 2.0, "b1": it["fx"] - it["fy"],
             "k1": it["k1"], "k2": it["k2"], "k3": it["k3"]}
    if it["fisheye"]:
        calib["k4"] = it["k4"]  # Metashape's fisheye: OpenCV's equidistant polynomial in the angle
        projection = "fisheye"
    else:
        calib.update(p1=it["p2"], p2=it["p1"])  # Metashape's p1 multiplies r² + 2x² in u: OpenCV's p2
        projection = "frame"
        if it["k4"] or it["k5"] or it["k6"]:
            warns.append(f"{sensor.label}: the rational terms k4-k6 of FULL_OPENCV are not in Metashape's frame model")
    if not it["exact"]:
        warns.append(f"{sensor.label}: the {sensor.model} distortion is not carried (focal length and principal "
                     f"point only)")
    return calib, projection, warns


def calibration_xml(sensor) -> tuple[str, list[str]]:
    """Agisoft's camera calibration XML of a sensor and the warnings."""
    calib, projection, warns = metashape_calibration(sensor)
    order = ("f", "cx", "cy", "b1", "k1", "k2", "k3", "k4", "p1", "p2")
    body = "".join(f"  <{k}>{float(calib[k]):.17g}</{k}>\n" for k in order if k in calib)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<calibration>\n'
            f"  <projection>{projection}</projection>\n  <width>{int(sensor.width)}</width>\n"
            f"  <height>{int(sensor.height)}</height>\n{body}</calibration>\n"), warns


def calibration_residual(sensor, calib: dict) -> float | None:
    """Largest distance (pixels) over a grid of the photo between the sensor's projection and Metashape's frame
    model with ``calib``; None for a fisheye calibration."""
    from ..integrations.metashape import metashape_pixels

    if sensor.model in FISHEYE_MODELS:
        return None
    w, h = int(sensor.width), int(sensor.height)
    gx, gy = np.meshgrid(np.linspace(0.5, w - 0.5, 13), np.linspace(0.5, h - 0.5, 9))
    dirs = sensor.unproject(np.column_stack([gx.ravel(), gy.ravel()]))
    dirs = dirs[np.isfinite(dirs).all(1)]
    if not len(dirs):
        return None
    mine = sensor.project(np.column_stack([dirs, np.ones(len(dirs))]))
    theirs = metashape_pixels(calib, w, h, dirs)
    return float(np.max(np.linalg.norm(mine - theirs, axis=1)))


def bundler_camera(sensor) -> tuple[float, float, float]:
    """Bundler's ``f, k1, k2`` of a sensor: one focal length, the principal point at the centre of the photo,
    two radial terms (the rest of the calibration goes in the XML of the sensor)."""
    it = intrinsics(sensor)
    return (it["fx"] + it["fy"]) / 2.0, (0.0 if it["fisheye"] else it["k1"]), (0.0 if it["fisheye"] else it["k2"])


def _offset(chunk, cams) -> np.ndarray:
    """A round offset near the photos (whole hundreds of metres; zero in a local frame) for the local frame."""
    if crs_mod.is_local(chunk.crs) or not cams:
        return np.zeros(3)
    centres = np.array([_world_pose(chunk, c)[0] for c in cams])
    off = np.round(np.median(centres, axis=0) / 100.0) * 100.0
    off[2] = 0.0
    return off


def _tracks(chunk, cams, max_points: int | None):
    """Tie points (internal frame), their colours, their observations ``(camera index, keypoint index, u, v)``
    (COLMAP pixels) and whether those were measured: from the COLMAP model of the alignment (True), else the tie
    points projected in the photos that see them (False: positions computed, not image measurements)."""
    projected = False
    index = {c.key: i for i, c in enumerate(cams)}
    xyz, rgb, views = [], [], []
    rec = None
    if chunk.product_path("reconstruction") is not None and chunk.product_path("reconstruction").exists():
        try:
            from ..engine.sfm import load_reconstruction

            rec = load_reconstruction(chunk)
        except Exception:
            rec = None
    names = {v: int(k) for k, v in ((chunk.meta.get("sfm") or {}).get("names") or {}).items()}
    if rec is not None and rec.num_points3D() and names:
        image_cam = {iid: index.get(names.get(im.name)) for iid, im in rec.images.items()}
        for p in rec.points3D.values():
            obs = []
            for el in p.track.elements:
                ci = image_cam.get(el.image_id)
                if ci is None:
                    continue
                pt = rec.images[el.image_id].points2D[el.point2D_idx].xy
                obs.append((ci, int(el.point2D_idx), float(pt[0]), float(pt[1])))
            if len(obs) >= 2:
                xyz.append(np.asarray(p.xyz, float))
                rgb.append(np.asarray(p.color, int))
                views.append(obs)
    elif chunk.tie_points is not None and len(chunk.tie_points.xyz):
        projected = True
        tp = chunk.tie_points
        pts = np.asarray(tp.xyz, float)
        cols = np.asarray(tp.rgb, int) if tp.rgb is not None else np.full((len(pts), 3), 128)
        per_point: list[list] = [[] for _ in range(len(pts))]
        for ci, c in enumerate(cams):
            if not c.aligned:
                continue
            s = chunk.sensor(c)
            px, depth = c.project(s, pts)
            ok = np.nonzero((depth > 0) & (px[:, 0] >= 0) & (px[:, 1] >= 0) & (px[:, 0] < s.width)
                            & (px[:, 1] < s.height))[0]
            for kp, pid in enumerate(ok):
                per_point[pid].append((ci, kp, float(px[pid, 0]), float(px[pid, 1])))
        for pid, obs in enumerate(per_point):
            if len(obs) >= 2:
                xyz.append(pts[pid])
                rgb.append(cols[pid])
                views.append(obs)
    xyz = np.array(xyz, float).reshape(-1, 3)
    rgb = np.array(rgb, int).reshape(-1, 3)
    if max_points is not None and len(xyz) > max_points:
        keep = np.sort(np.random.default_rng(0).choice(len(xyz), int(max_points), replace=False))
        xyz, rgb, views = xyz[keep], rgb[keep], [views[i] for i in keep]
    return xyz, rgb, views, not projected


def write_bundler(chunk, out, max_points: int | None = None) -> dict:
    """``cameras.out`` (Bundler v0.3) and ``list.txt`` of the enabled photos of ``chunk`` (zeros for the photos
    not aligned, as Bundler writes them) in the local frame ``world - offset``. Returns ``{"offset", "cameras",
    "points", "observations"}``."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cams = [c for c in chunk.cameras if c.enabled]
    aligned = [c for c in cams if c.aligned]
    off = _offset(chunk, aligned)
    xyz, rgb, views, measured = _tracks(chunk, cams, max_points)
    world = chunk.to_world(xyz) - off if len(xyz) else xyz
    lines = ["# Bundle file v0.3\n", f"{len(cams)} {len(world)}\n"]
    for c in cams:
        s = chunk.sensor(c)
        if not c.aligned:
            lines += ["0 0 0\n", "0 0 0\n0 0 0\n0 0 0\n", "0 0 0\n"]
            continue
        f, k1, k2 = bundler_camera(s)
        centre, rot = _world_pose(chunk, c)
        r = _FLIP @ rot.T  # world -> Bundler camera
        t = -r @ (centre - off)
        lines.append(f"{f:.17g} {k1:.17g} {k2:.17g}\n")
        lines += [" ".join(f"{v:.17g}" for v in row) + "\n" for row in r]
        lines.append(" ".join(f"{v:.17g}" for v in t) + "\n")
    n_obs = 0
    for p, col, obs in zip(world, rgb, views):
        lines.append(" ".join(f"{v:.17g}" for v in p) + "\n")
        lines.append(" ".join(str(int(np.clip(v, 0, 255))) for v in col) + "\n")
        parts = [str(len(obs))]
        for ci, kp, u, v in obs:
            s = chunk.sensor(cams[ci])
            parts.append(f"{ci} {kp} {u - s.width / 2.0:.6f} {s.height / 2.0 - v:.6f}")
        n_obs += len(obs)
        lines.append(" ".join(parts) + "\n")
    (out / "cameras.out").write_text("".join(lines), encoding="utf-8")
    names = _image_names(cams)  # the same unique names as for WebODM: two photos may share a file name
    (out / "list.txt").write_text("".join(f"{names[c.key]}\n" for c in cams), encoding="utf-8")
    return {"offset": off, "cameras": len(aligned), "points": len(world), "observations": n_obs, "names": names,
            "measured": measured or not len(world), "renamed": sum(names[c.key] != Path(c.path).name for c in cams)}


def _crs_text(crs: str) -> str:
    if crs_mod.is_local(crs):
        return "LOCAL: a local frame in metres (Metashape: Local Coordinates (m))\n"
    code = crs_mod.epsg_code(crs)
    head = f"{crs}\n" + (f"EPSG:{code}\n" if code and f"EPSG:{code}" != crs else "")
    return head + "\n" + crs_mod.wkt(crs) + "\n"


def export_metashape(chunk, out, products: bool = True, max_points: int | None = None,
                     accuracy: float = DEFAULT_ACCURACY, progress=None) -> dict:
    """A folder for Agisoft Metashape from ``chunk`` (see the module docstring). ``products``: also the dense
    cloud, model, DEM and orthomosaic that the chunk has; ``max_points``: at most so many tie points in
    ``cameras.out`` (all by default); ``accuracy``: the accuracy (m) given to the positions of photos without a
    reference of their own. Returns ``{"folder", "files", "cameras", "points", "observations", "markers",
    "sensors", "offset", "calibration_residuals", "warnings"}``."""
    from ..core.progress import as_progress

    progress = as_progress(progress)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if not chunk.aligned_cameras:
        raise RuntimeError(f"chunk {chunk.label} is not aligned")
    before, _previous = _clear_previous(out, "metashape", [c.path for c in chunk.cameras])
    warns: list[str] = []
    files: list[str] = []
    progress(0.05, "Camere e punti di legame (Bundler)")
    b = write_bundler(chunk, out, max_points=max_points)
    files += ["cameras.out", "list.txt"]
    if not b["measured"]:
        warns.append("no COLMAP model of the alignment: the observations of the tie points in cameras.out are the "
                     "tie points projected in the photos, not measurements")
    labels = {k: Path(n).stem for k, n in b["names"].items()}  # Metashape labels a photo by its file name
    if b["renamed"]:
        warns.append(f"{b['renamed']} photos share their file name with another: list.txt and the CSVs name them "
                     f"<n>_<name>; give the files those names before adding them to Metashape")
    off = b["offset"]
    m = np.eye(4)
    m[:3, 3] = off
    (out / "transform.txt").write_text(
        "Local frame of cameras.out: the coordinates of the chunk CRS minus the offset below\n"
        "(world = local + offset; same axes and scale).\n\n"
        f"offset {off[0]:.3f} {off[1]:.3f} {off[2]:.3f}\n\n"
        "4x4 matrix local -> world:\n" + "\n".join(" ".join(f"{v:.6f}" for v in row) for row in m) + "\n\n"
        "Chunk internal frame -> world (for the record):\n"
        + "\n".join(" ".join(f"{v:.12g}" for v in row) for row in chunk.transform) + "\n", encoding="utf-8")
    files.append("transform.txt")
    # -- calibrations
    progress(0.3, "Calibrazioni")
    residuals = {}
    used = sorted({c.sensor_key for c in chunk.cameras if c.enabled})
    taken = set()
    for key in used:
        s = chunk.sensors[key]
        name = f"calibration_{_safe(s.label)}.xml"
        if name in taken:
            name = f"calibration_{_safe(s.label)}_{key}.xml"
        taken.add(name)
        text, w = calibration_xml(s)
        warns += w
        (out / name).write_text(text, encoding="utf-8")
        files.append(name)
        res = calibration_residual(s, metashape_calibration(s)[0])
        residuals[s.label] = res
        if res is not None and res > 0.01:
            warns.append(f"{s.label}: Metashape's frame model differs from the calibration by up to {res:.3f} px")
    # -- reference
    progress(0.4, "Riferimenti")
    with open(out / "reference_cameras.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["#Label", "X", "Y", "Z", "Omega", "Phi", "Kappa", "X_acc", "Y_acc", "Z_acc"])
        for c in chunk.aligned_cameras:
            centre, rot = _world_pose(chunk, c)
            o, p, k = opk_from_rotation(rot)
            h, v = _accuracy(c.reference, accuracy) if c.reference.enabled else (accuracy, accuracy)
            wr.writerow([labels.get(c.key, c.label), *(_fmt(t) for t in centre), _fmt(o), _fmt(p), _fmt(k), _fmt(h, 4), _fmt(h, 4),
                         _fmt(v, 4)])
    files.append("reference_cameras.csv")
    n_markers = 0
    with open(out / "reference_markers.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["#Label", "X", "Y", "Z", "X_acc", "Y_acc", "Z_acc", "Enabled"])
        for mk in chunk.markers:
            loc = mk.reference.location
            if not loc or len(loc) < 3:
                continue
            acc = [float(a) for a in (mk.reference.accuracy or [0.005] * 3)]
            acc = acc + [acc[-1]] * (3 - len(acc))
            enabled = mk.reference.enabled and not mk.checkpoint
            wr.writerow([mk.label, *(_fmt(t) for t in loc[:3]), *(_fmt(a, 4) for a in acc[:3]), int(enabled)])
            n_markers += 1
    files.append("reference_markers.csv")
    if not n_markers:
        warns.append("no marker with reference coordinates")
    by_key = {c.key: c for c in chunk.cameras}
    with open(out / "marker_projections.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["#Marker", "Photo", "u", "v"])
        for mk in chunk.markers:
            for ck, pr in _measured(mk):
                if ck in by_key:
                    wr.writerow([mk.label, labels.get(ck, by_key[ck].label), f"{pr.x:.4f}", f"{pr.y:.4f}"])
    files.append("marker_projections.csv")
    (out / "crs.txt").write_text(_crs_text(chunk.crs), encoding="utf-8")
    files.append("crs.txt")
    if crs_mod.is_local(chunk.crs):
        warns.append("the chunk has no coordinate system: the reference is in its local frame")
    # -- products
    made = []
    if products:
        jobs = [("point_cloud", "dense_cloud.laz", lambda p: chunk.export_point_cloud(p)),
                ("model", "model.obj", lambda p: chunk.export_model(p)),
                ("dem", "dem.tif", lambda p: chunk.export_dem(p)),
                ("orthomosaic", "orthomosaic.tif", lambda p: chunk.export_orthomosaic(p))]
        for i, (key, name, write) in enumerate(jobs):
            src = chunk.product_path(key)
            if src is None or not src.exists():
                continue
            progress(0.5 + 0.45 * i / len(jobs), f"Prodotto: {name}")
            try:
                with _warnings.catch_warnings():
                    _warnings.simplefilter("ignore")
                    try:
                        write(out / name)
                    except Exception:
                        if not name.endswith(".laz"):
                            raise
                        name = "dense_cloud.las"  # no LAZ writer installed
                        write(out / name)
                made.append(name)
            except Exception as exc:
                warns.append(f"{name} not written: {exc}")
        files += made
    (out / "README.txt").write_text(_metashape_readme(chunk, b, made), encoding="utf-8")
    files.append("README.txt")
    _write_manifest(out, before, "metashape")
    progress(1.0, "Cartella per Metashape pronta")
    return {"folder": out, "files": files, "cameras": b["cameras"], "points": b["points"],
            "observations": b["observations"], "markers": n_markers, "sensors": len(used), "offset": off,
            "calibration_residuals": residuals, "products": made, "warnings": warns}


def _metashape_readme(chunk, b: dict, made: list[str]) -> str:
    off = b["offset"]
    local = crs_mod.is_local(chunk.crs)
    steps = [
        f"Agisoft Metashape folder from the chunk \"{chunk.label}\" (PyArchInit Photogrammetry)",
        "",
        "Steps in Metashape:",
        "1. Workflow > Add Photos: the photos listed in list.txt (file names, same order; Metashape matches them "
        "by name).",
        "2. File > Import > Import Cameras, format Bundler (*.out): cameras.out, with list.txt as the image list.",
        "   The photos come aligned with the tie points, in a local frame (transform.txt: world = local + offset "
        f"{off[0]:.3f} {off[1]:.3f} {off[2]:.3f}).",
        "3. Tools > Camera Calibration: for every sensor Load calibration_<sensor>.xml (Bundler keeps only one focal "
        "length and k1, k2; the XML has the principal point, b1, k3 and p1, p2). Tick Fixed to keep it.",
        "4. Reference pane > Import Reference: reference_markers.csv (markers, Enabled = 1 for control points, 0 "
        "for check points) and reference_cameras.csv (camera positions and omega, phi, kappa, with their "
        "accuracy), comma delimited, the first row a comment.",
        "   Coordinate system: " + ("Local Coordinates (m)." if local else "the one in crs.txt."),
        "5. Place the markers on the photos (marker_projections.csv lists where they were measured: u, v in pixels "
        "from the top left corner of the photo), then Reference > Update Transform and Optimize Cameras.",
    ]
    if made:
        steps += ["6. File > Import: " + ", ".join(
            {"dense_cloud.laz": "Import Point Cloud (dense_cloud.laz)", "dense_cloud.las": "Import Point Cloud "
             "(dense_cloud.las)", "model.obj": "Import Model (model.obj)", "dem.tif": "Import DEM (dem.tif)",
             "orthomosaic.tif": "Import Orthomosaic (orthomosaic.tif)"}[m] for m in made)
                  + ": they are in the coordinates of crs.txt, so after step 4."]
    steps += ["", "Without the reference (step 4) the project stays in the local frame of cameras.out.", "",
              REMOVAL_RULE]
    if not b["measured"]:
        steps += ["", "The chunk had no COLMAP model of its alignment: the observations of the tie points in cameras.out "
                  "are the tie points projected in the photos that see them, not image measurements."]
    return "\n".join(steps) + "\n"


__all__ = ["export_webodm", "export_metashape", "write_bundler", "opensfm_camera", "opensfm_camera_id",
           "metashape_calibration", "calibration_xml", "calibration_residual", "bundler_camera", "intrinsics"]
