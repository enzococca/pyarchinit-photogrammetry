"""Structure from motion with COLMAP (via pycolmap).

Photos are registered in a COLMAP database inside ``<chunk>/sfm``; the best
(largest) reconstruction is kept in ``<chunk>/sfm/model`` and imported into
the chunk (camera poses, refined intrinsics, tie points).

Photos are aligned with square pixels (one focal length) unless their sensor carries a
calibration that needs two: self-calibrating ``fx`` and ``fy`` separately can end in a
degenerate solution (on the turntable test scene, 1 alignment in 6 converged to
fy = 0.3 x the true focal length, with a folded camera ring and a wrong scale). The
result is written back in the model of the sensor (``OPENCV`` with fx = fy and no
tangential distortion); *Optimize cameras* refines every parameter afterwards.
"""
from __future__ import annotations

import contextlib
import copy
import json
import logging
import os
import shutil
import time
from pathlib import Path, PurePosixPath

import numpy as np

from .. import _native
from ..core.camera import SINGLE_FOCAL as SINGLE_FOCAL_MODELS
from ..core.chunk import QUALITY_DOWNSCALE, Chunk
from ..core.pointcloud import PointCloud
from ..core.progress import Progress, as_progress
from . import colmap_log, timing

log = logging.getLogger(__name__)


def set_engine_verbosity(verbose: bool = False) -> None:
    """COLMAP logs every step; keep only warnings unless ``verbose``.
    Also controlled by the environment variable ``PPG_VERBOSE=1``."""
    import pycolmap

    verbose = verbose or os.environ.get("PPG_VERBOSE") == "1"
    try:
        pycolmap.logging.minloglevel = 0 if verbose else 1
        pycolmap.logging.stderrthreshold = 0 if verbose else 1
    except Exception:  # pragma: no cover
        pass


set_engine_verbosity()

# the seed of the RANSAC of the geometric verification of the matches (COLMAP's ``ransac.random_seed``) and of
# COLMAP's mappers (their ``random_seed``): a whole number, 0 or more, in this variable makes two matchings of the
# same photos verify the same pairs with the same inliers, and two classic alignments of the same matches draw the
# same random numbers (the same result too with one thread of the mappers, PPG_MAPPER_THREADS=1), so the repeats of
# ``ppg bench run --seed`` and the tests compare like with like; unset or empty, COLMAP's default (-1) seeds from the
# clock, another seed at every run
RANSAC_SEED_ENV = "PPG_RANSAC_SEED"


def ransac_seed(environ=None) -> int:
    """The seed of the geometric verification: :data:`RANSAC_SEED_ENV` in ``environ`` (the process's environment
    when not given) as a whole number, 0 or more; ``-1`` when the variable is unset or empty. Any other text
    raises ValueError naming the variable."""
    text = (os.environ if environ is None else environ).get(RANSAC_SEED_ENV, "").strip()
    if not text:
        return -1
    if not (text.isascii() and text.isdigit()):
        raise ValueError(f"{RANSAC_SEED_ENV} must be a whole number, 0 or more, not {text!r}")
    return int(text)


def verification_options():
    """COLMAP's options of the geometric verification of the matches (``TwoViewGeometryOptions``, its defaults)
    with ``ransac.random_seed`` from :func:`ransac_seed`. Every verification of the classic engine takes its
    options from here: COLMAP's matchers (``verification_options=``), ``verify_matches`` of the pairs matched
    on the GPU and of the learned matches."""
    import pycolmap

    opts = pycolmap.TwoViewGeometryOptions()
    opts.ransac.random_seed = ransac_seed()
    return opts


MAPPER_THREADS_ENV = "PPG_MAPPER_THREADS"


def mapper_threads(environ=None) -> int:
    """The threads of COLMAP's mappers: :data:`MAPPER_THREADS_ENV` as a whole number, 1 or more; ``-1`` (every
    core, COLMAP's default) when unset or empty. Any other text raises ValueError naming the variable."""
    text = (os.environ if environ is None else environ).get(MAPPER_THREADS_ENV, "").strip()
    if not text:
        return -1
    if not (text.isascii() and text.isdigit() and int(text) >= 1):
        raise ValueError(f"{MAPPER_THREADS_ENV} must be a whole number, 1 or more, not {text!r}")
    return int(text)


def seed_mapper(opts):
    """COLMAP's options of a mapper (incremental, global or hierarchical), and their inner ``mapper`` options, with
    ``random_seed`` from :func:`ransac_seed` and ``num_threads`` from :func:`mapper_threads`; unset, both stay
    -1 (the clock, every core), COLMAP's defaults. The seed makes the random draws repeat; the same result needs
    one thread too, because the order in which COLMAP's threads finish changes it."""
    seed, threads = ransac_seed(), mapper_threads()
    for o in (opts, getattr(opts, "mapper", None)):
        if o is None:
            continue
        if hasattr(o, "random_seed"):
            o.random_seed = seed
        if hasattr(o, "num_threads"):
            o.num_threads = threads
        if hasattr(o, "num_workers") and threads == 1:  # the clusters of the hierarchical mapper, one at a time
            o.num_workers = 1
    return opts


def mapping_camera(sensor) -> tuple[str, list[float]]:
    """COLMAP model and parameters used to align the photos of ``sensor``: a single focal
    length (``RADIAL`` for ``OPENCV``, ``SIMPLE_PINHOLE`` for ``PINHOLE``) unless the
    sensor has fx != fy or tangential distortion, which only a calibration can give."""
    p = [float(v) for v in sensor.params]
    square = sensor.model in ("OPENCV", "PINHOLE", "OPENCV_FISHEYE") and abs(p[0] - p[1]) <= 1e-9 * abs(p[0])
    if square and sensor.model == "OPENCV" and p[6] == 0.0 and p[7] == 0.0:
        return "RADIAL", [p[0], p[2], p[3], p[4], p[5]]
    if square and sensor.model == "OPENCV_FISHEYE" and p[6] == 0.0 and p[7] == 0.0:
        return "RADIAL_FISHEYE", [p[0], p[2], p[3], p[4], p[5]]
    if square and sensor.model == "PINHOLE":
        return "SIMPLE_PINHOLE", [p[0], p[2], p[3]]
    return sensor.model, p


def sensor_model_params(model: str, params, sensor_model: str) -> tuple[str, list[float]]:
    """The parameters of a camera aligned with :func:`mapping_camera` in the model of its
    sensor (the two describe the same projection)."""
    p = [float(v) for v in params]
    if model == "RADIAL" and sensor_model == "OPENCV":
        return "OPENCV", [p[0], p[0], p[1], p[2], p[3], p[4], 0.0, 0.0]
    if model == "SIMPLE_PINHOLE" and sensor_model == "PINHOLE":
        return "PINHOLE", [p[0], p[0], p[1], p[2]]
    if model == "RADIAL_FISHEYE" and sensor_model == "OPENCV_FISHEYE":
        return "OPENCV_FISHEYE", [p[0], p[0], p[1], p[2], p[3], p[4], 0.0, 0.0]
    return model, p


# photos that say no focal length start from a guess (``core.camera.FOCAL_GUESS``): when the alignment
# with it leaves photos out, it is tried again from these other starts (times the guess) and the
# alignment that places the most photos is kept. On the turntable demo without EXIF a start 1.4
# times too long left 14 alignments in 36 at 2-3 photos, a start 0.8 times too short 1 in 36.
GUESSED_FOCAL_STARTS = (0.75, 1.4)
GUESSED_FOCAL_ENOUGH = 0.9  # the share of the photos an alignment must place to be kept as it is


def _set_db_focals(db_path: Path, chunk: Chunk, focals: dict[int, float]) -> None:
    """The focal length of the database cameras of the photos of the sensors ``focals`` (key: px)."""
    import pycolmap

    names = (chunk.meta.get("sfm") or {}).get("names") or {}
    by_name = {names[str(c.key)]: c.sensor_key for c in chunk.cameras
               if str(c.key) in names and c.sensor_key in focals}
    db = pycolmap.Database.open(str(db_path))
    try:
        ids = {}
        for im in db.read_all_images():
            if im.name in by_name:
                ids[im.camera_id] = by_name[im.name]
        for cid, skey in ids.items():
            cam = db.read_camera(cid)
            params = list(cam.params)
            if cam.model.name in SINGLE_FOCAL_MODELS:
                params[0] = focals[skey]
            else:
                params[0] = params[1] = focals[skey]
            cam.params = params
            db.update_camera(cam)
    finally:
        db.close()


def _restore_sensor_models(chunk: Chunk, rec) -> None:
    """Cameras of a reconstruction aligned with square pixels back to their sensor model."""
    import pycolmap

    names = {v: int(k) for k, v in chunk.meta["sfm"]["names"].items()}
    models: dict[int, str] = {}
    for image in rec.images.values():
        key = names.get(image.name)
        if key is not None:
            models[image.camera_id] = chunk.sensors[chunk.camera(key).sensor_key].model
    for cid, sensor_model in models.items():
        cam = rec.cameras[cid]
        model, params = sensor_model_params(cam.model.name, cam.params, sensor_model)
        if model != cam.model.name:
            cam.model = getattr(pycolmap.CameraModelId, model)
            cam.params = params


def _sfm_dir(chunk: Chunk) -> Path:
    d = chunk.data_dir / "sfm"
    d.mkdir(parents=True, exist_ok=True)
    return d


def image_root_and_names(chunk: Chunk) -> tuple[Path, dict[int, str]]:
    """Common folder of all photos and the COLMAP image name of each camera."""
    paths = {c.key: Path(c.path).resolve() for c in chunk.cameras if c.enabled}
    if not paths:
        raise RuntimeError("the chunk has no enabled photos")
    root = Path(os.path.commonpath([str(p.parent) for p in paths.values()]))
    names = {k: str(PurePosixPath(*p.relative_to(root).parts)) for k, p in paths.items()}
    return root, names


def _same_file(a: str | Path, b: str | Path) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def photo_folder(chunk: Chunk) -> str:
    """Folder from which COLMAP reads the photos by their image names (``meta["sfm"]["names"]``).

    It is the common folder of the photos (``meta["sfm"]["image_root"]``) unless some photos
    were linked elsewhere (:func:`relink_photos`): then a folder of links named after the
    image names, inside the chunk data, points to every photo where it is now."""
    sfm = chunk.meta.get("sfm") or {}
    root, names = sfm.get("image_root"), sfm.get("names") or {}
    cams = {str(c.key): c for c in chunk.cameras}
    moved = {k: cams[k].path for k, name in names.items()
             if k in cams and not (root and _same_file(Path(root) / name, cams[k].path))}
    if root and not moved:
        return str(root)
    links = chunk.data_dir / "photo_links"
    shutil.rmtree(links, ignore_errors=True)
    for k, name in names.items():
        if k not in cams:
            continue
        target, link = Path(cams[k].path), links / name
        link.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.symlink(target, link)
        except OSError:  # Windows without the right to create links: a hard link, else a copy
            try:
                os.link(target, link)
            except OSError:
                if target.exists():
                    shutil.copy2(target, link)
    return str(links)


def relink_photos(chunk: Chunk, folder, only_unreadable: bool = False, cameras=None) -> dict:
    """Point the cameras (all, or ``cameras``) to the photos with the same file name in ``folder`` and its
    subfolders (empty files are not taken). When a name is found more than once, the copy
    whose parent folders match the old path best wins. The common folder of the photos
    (``meta["sfm"]["image_root"]``) follows when every photo of the model is now under one
    folder with the same relative names; otherwise :func:`photo_folder` links them.
    ``only_unreadable``: of those, only the photos that cannot be read now."""
    from ..core.chunk import IMAGE_EXTENSIONS
    from ..io.raw import RAW_EXTENSIONS
    from .visibility import unreadable_photos

    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    index: dict[str, list[Path]] = {}
    for dirpath, _dirs, files in os.walk(folder):
        for f in files:
            path = Path(dirpath) / f
            if path.suffix.lower() in IMAGE_EXTENSIONS or path.suffix.lower() in RAW_EXTENSIONS:
                index.setdefault(f.lower(), []).append(path)
    cams = list(chunk.cameras) if cameras is None else list(cameras)
    if only_unreadable:
        cams = chunk.unreadable_photos(cams)
    relinked, not_found = 0, []
    again = []  # developed raw files: the raw is what was moved, the copy in the project is made again from it
    for cam in cams:
        source = cam.meta.get("raw") if isinstance(cam.meta.get("raw"), dict) else None
        old = Path(source["path"] if source else cam.path)
        found = []
        for cand in index.get(old.name.lower(), []):
            try:
                if cand.stat().st_size > 0:
                    found.append(cand)
            except OSError:
                pass
        if not found:
            not_found.append(cam.label)
            continue

        def common_tail(p: Path) -> int:
            n = 0
            for a, b in zip(reversed(p.parent.parts), reversed(old.parent.parts)):
                if a.lower() != b.lower():
                    break
                n += 1
            return n

        best = max(found, key=common_tail)
        if source:
            if not _same_file(best, old):
                source["path"] = str(best.resolve())
                relinked += 1
            if not Path(cam.path).is_file():
                again.append(cam)
        elif not _same_file(best, old):
            cam.path = str(best.resolve())
            relinked += 1
    if again:
        chunk.develop_raw_photos(cameras=again)
    _follow_image_root(chunk)
    left = unreadable_photos(chunk)
    return {"relinked": relinked, "not_found": not_found, "unreadable": len(left),
            "image_root": (chunk.meta.get("sfm") or {}).get("image_root")}


def set_photo_path(chunk: Chunk, cam, path):
    """The photo of ``cam`` read from ``path`` (any name, any folder); for a developed raw, ``path`` is the raw
    file, developed again when the copy the camera reads is missing. FileNotFoundError for a missing or empty file,
    ValueError when the photo is not of the size of the camera's sensor (another photo would not fit its pose and
    calibration). The common folder of the photos follows as with :func:`relink_photos`."""
    from PIL import Image

    from ..io.raw import is_raw

    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(str(path))
    source = cam.meta.get("raw") if isinstance(cam.meta.get("raw"), dict) else None
    if source is not None and is_raw(path):
        source["path"] = str(path.resolve())
        if not Path(cam.path).is_file():
            chunk.develop_raw_photos(cameras=[cam])
    else:
        sensor = chunk.sensors.get(cam.sensor_key)
        try:
            with Image.open(path) as im:
                size = im.size
        except Exception as exc:  # noqa: BLE001 - not for Pillow: OpenCV, which reads the photos, may
            import cv2

            img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
            if img is None:
                raise ValueError(f"{path.name} is not an image the program reads: {exc}") from exc
            size = (img.shape[1], img.shape[0])
        if sensor is not None and tuple(size) != (sensor.width, sensor.height):
            raise ValueError(f"{path.name} is {size[0]} x {size[1]} pixels, the photos of {cam.label}'s sensor "
                             f"{sensor.width} x {sensor.height}")
        cam.path = str(path.resolve())
        if source is not None:  # an image in place of a developed raw: the raw is not the source any more
            cam.meta.pop("raw", None)
    _follow_image_root(chunk)
    return cam


def _follow_image_root(chunk: Chunk) -> None:
    """``meta["sfm"]["image_root"]`` set to the folder all the photos of the model are under now, with the names the
    model has; left as it is when there is no such folder (:func:`photo_folder` links them)."""
    sfm = chunk.meta.get("sfm")
    if sfm and sfm.get("names"):
        by_key = {str(c.key): Path(c.path).resolve() for c in chunk.cameras}
        roots = set()
        for k, name in sfm["names"].items():
            if k in by_key:
                path, parts = by_key[k], PurePosixPath(name).parts
                if tuple(p.lower() for p in path.parts[-len(parts):]) != tuple(p.lower() for p in parts):
                    roots = set()
                    break
                roots.add(Path(*path.parts[:-len(parts)]))
        if len(roots) == 1:
            sfm["image_root"] = str(roots.pop())


REFERENCE_NEIGHBOURS = 20  # the pairs of every photo with its nearest ones (by position) or the ones around it (in sequence)
PRESELECTIONS = ("source", "estimated", "sequential")  # the reference preselections, named as Metashape names them
MASK_MODES = ("none", "keypoints", "tiepoints")  # what the masks of the photos apply to


def _nearest_pairs(positions: dict[str, np.ndarray], neighbours: int) -> set[tuple[str, str]]:
    """Every photo with its ``neighbours`` nearest ones (planimetric distance)."""
    from scipy.spatial import cKDTree

    names = list(positions)
    if len(names) < 2:
        return set()
    pts = np.array([np.asarray(positions[n], float)[:2] for n in names])
    tree = cKDTree(pts)
    k = min(neighbours + 1, len(names))
    _, idx = tree.query(pts, k=k)
    pairs = set()
    for i, row in enumerate(np.atleast_2d(idx)):
        for j in row:
            if i != j:
                pairs.add(tuple(sorted((names[i], names[int(j)]))))
    return pairs


def _reference_positions(chunk: Chunk, names: dict[int, str]) -> dict[str, np.ndarray]:
    """The reference positions of the photos (the GPS of the drone) on metric axes, by name: only relative to each
    other (no geoid needed: :func:`..markers.gcp.camera_references` with ``relative``)."""
    from ..markers.gcp import camera_references

    positions, _crs = camera_references(chunk, [c for c in chunk.cameras if c.enabled and c.key in names],
                                        relative=True)
    return {names[key]: p for key, p in positions.items()}


def _reference_pairs(chunk: Chunk, names: dict[int, str], neighbors: int = REFERENCE_NEIGHBOURS) -> list | None:
    """Candidate pairs from the reference positions of the cameras - the ``source`` preselection:
    every photo with its ``neighbors`` nearest - or None with fewer than three positions."""
    positions = _reference_positions(chunk, names)
    if len(positions) < 3:
        return None
    return sorted(_nearest_pairs(positions, neighbors))


def _estimated_pairs(chunk: Chunk, names: dict[int, str], neighbours: int = REFERENCE_NEIGHBOURS) -> list | None:
    """Candidate pairs from the positions a previous alignment estimated - the ``estimated``
    preselection: every aligned photo with its ``neighbours`` nearest, the photos not aligned
    yet with every other photo - or None without an alignment."""
    aligned = {names[c.key]: np.asarray(c.center, float) for c in chunk.cameras
               if c.enabled and c.key in names and c.transform is not None}
    if len(aligned) < 3:
        return None
    pairs = _nearest_pairs(aligned, neighbours)
    everyone = list(names.values())
    for a in everyone:
        if a not in aligned:
            pairs.update(tuple(sorted((a, b))) for b in everyone if b != a)
    return sorted(pairs)


def _sequential_pairs(chunk: Chunk, names: dict[int, str], overlap: int = REFERENCE_NEIGHBOURS) -> list:
    """Candidate pairs of photos taken one after the other - the ``sequential`` preselection, a
    video or a walk around an object: every photo with the ``overlap`` before and after it in
    the order of the capture times (the file names where the EXIF has none)."""
    cams = [c for c in chunk.cameras if c.enabled and c.key in names]
    order = sorted(cams, key=lambda c: (str(c.meta.get("datetime") or ""), names[c.key]))
    seq = [names[c.key] for c in order]
    pairs = set()
    for i, a in enumerate(seq):
        for b in seq[i + 1:i + 1 + max(int(overlap), 1)]:
            pairs.add(tuple(sorted((a, b))))
    return sorted(pairs)


PRESELECTION_SIZE = 1024  # pixels of the longer side of the photos matched to find the pairs
PRESELECTION_POINTS = 1024  # points per photo for that
_REC709_BGR = np.array([[0.0722, 0.7152, 0.2126]], np.float32)  # COLMAP's grey (Bitmap::CloneAsGrey), pixel for pixel


def _colmap_taps(dst: int, src: int) -> tuple[np.ndarray, np.ndarray]:
    """The source pixels and weights of every destination pixel of OpenImageIO's ``resize`` with
    the triangle filter (what COLMAP reduces the photos with): a triangle as wide as the step,
    centred on the destination pixel, normalised, all in single precision in its order."""
    f32 = np.float32
    ratio = f32(dst) / f32(src)
    rad = int(np.ceil(f32(1.0) / ratio))
    n = 2 * rad + 1
    x = np.arange(dst, dtype=f32)
    src_f = ((x + f32(0.5)) * (f32(1.0) / f32(dst))) * f32(src)
    src_i = np.floor(src_f).astype(np.int64)
    frac = (src_f - src_i).astype(f32)
    w = np.zeros((dst, n), f32)
    for i in range(n):
        arg = ratio * (f32(i - rad) - (frac - f32(0.5)))
        w[:, i] = np.where(np.abs(arg) < 1, f32(1.0) - np.abs(arg), f32(0.0)).astype(f32)
    total = w[:, 0].copy()
    for i in range(1, n):
        total += w[:, i]
    idx = np.clip(src_i[:, None] - rad + np.arange(n)[None, :], 0, src - 1)
    return idx, w / total[:, None]


def _rescale_as_colmap(img: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    """A grey photo (uint8) reduced as COLMAP reduces it before extracting the features:
    OpenImageIO's ``resize`` with the ``triangle`` filter, the sum of the taps in single precision
    in the same order, the result rounded as it rounds (99.98 % of the pixels equal, the rest off by
    one). The GPU extractor then finds the points COLMAP's extractor finds; a box filter
    (``cv2.INTER_AREA``) kept the image sharper and found a third more points, elsewhere."""
    f32 = np.float32
    h, w = img.shape
    if (new_w, new_h) == (w, h):
        return img
    src = img.astype(f32) * f32(1.0 / 255.0)
    ix, wx = _colmap_taps(new_w, w)
    iy, wy = _colmap_taps(new_h, h)
    live_x = [i for i in range(wx.shape[1]) if wx[:, i].any()]
    pel = np.zeros((new_h, new_w), f32)
    for j in range(wy.shape[1]):
        if not wy[:, j].any():
            continue
        rows = src[iy[:, j], :]
        for i in live_x:
            pel += (wy[:, j][:, None] * wx[:, i][None, :]).astype(f32) * rows[:, ix[:, i]]
    return np.clip(np.floor(pel * f32(255.0) + f32(0.5)), 0, 255).astype(np.uint8)
PRESELECTION_INLIERS = 15  # verified matches that make two photos a pair
PRESELECTION_PAIRS_PER_PHOTO = 20  # the pairs of each photo with the most matches are matched in full
EXHAUSTIVE_UP_TO = 40  # photos: every pair is matched in full (cheap enough), above it the pairs are preselected
BA_GLOBAL_RATIO = 1.1  # the incremental mapper adjusts the whole block when it grows by this ratio (COLMAP's 1.1)
BA_GLOBAL_REFINEMENTS = 5  # refinements of every global adjustment (COLMAP's 5)


def strongest_pairs(weights: dict[tuple[str, str], int], per_photo: int, links: int = 10) -> set[tuple[str, str]]:
    """The ``per_photo`` pairs of every photo with the most verified matches (``weights``); a pair
    stays when it is among the strongest of either photo. Where the cut leaves groups of photos
    that the whole set joined - flights at different heights meet through few matches - the
    ``links`` strongest pairs between every two groups come back. (Tell Sultan, 425 photos at four
    heights: every photo overlapped 69 others, the full matching of all those pairs took 25 minutes.)"""
    by_photo: dict[str, list[tuple[int, tuple[str, str]]]] = {}
    for pair, w in weights.items():
        for photo in pair:
            by_photo.setdefault(photo, []).append((w, pair))
    kept: set[tuple[str, str]] = set()
    for pairs in by_photo.values():
        pairs.sort(reverse=True)
        kept.update(p for _, p in pairs[:per_photo])
    parent = {photo: photo for photo in by_photo}

    def root(photo):
        while parent[photo] != photo:
            parent[photo] = parent[parent[photo]]
            photo = parent[photo]
        return photo

    for a, b in kept:
        parent[root(a)] = root(b)
    between: dict[tuple[str, str], list[tuple[int, tuple[str, str]]]] = {}
    for pair, w in weights.items():
        ga, gb = root(pair[0]), root(pair[1])
        if ga != gb:
            between.setdefault((min(ga, gb), max(ga, gb)), []).append((w, pair))
    for pairs in between.values():
        pairs.sort(reverse=True)
        kept.update(p for _, p in pairs[:links])
    return kept


def _preselected_pairs(chunk: Chunk, work: Path, root, by_sensor: dict, masks,
                       names: dict[int, str], gpu_device=None, progress: Progress | None = None) -> list[tuple[str, str]]:
    """The pairs of photos that overlap, found as the generic preselection of Metashape finds them:
    a thousand points of every photo reduced to 1024 pixels, matched in every pair (a fraction of
    the full matching), the pairs with at least ``PRESELECTION_INLIERS`` verified matches kept -
    for each photo the ``PRESELECTION_PAIRS_PER_PHOTO`` with the most (:func:`strongest_pairs`).
    With GPS positions their nearest neighbours are added: a net for photos with little texture.
    The full matching then runs on these pairs only (Tell Sultan sample, 57 photos: 859 pairs of
    1596 in 7 s; orbits of oblique photos find the vertical ones that see the same ground, which a
    choice by the positions of the cameras alone would miss: in the whole survey of 425 photos at
    four heights only 72 % of the pairs that overlap are among the 80 nearest by GPS)."""
    import sqlite3

    import pycolmap

    progress = as_progress(progress)
    db_path = work / "preselection.db"
    db_path.unlink(missing_ok=True)
    try:
        if gpu_device is not None:  # the small photos on the GPU: a few milliseconds each
            try:
                _extract_features_gpu(db_path, root, chunk, list(by_sensor.items()),
                                      lambda s: min(PRESELECTION_SIZE, max(s.width, s.height)), PRESELECTION_POINTS,
                                      masks, gpu_device)
            except Exception as exc:  # noqa: BLE001
                log.warning("GPU SIFT failed in the preselection (%s): COLMAP's extractor", exc)
                db_path.unlink(missing_ok=True)
                gpu_device = None
        with colmap_log.relay(progress, work, phases={"features": (0.0, 0.4), "blocks2": (0.4, 0.6)}):
            for skey, image_names in by_sensor.items():
                if gpu_device is not None:
                    break
                sensor = chunk.sensors[skey]
                ext = pycolmap.FeatureExtractionOptions()
                ext.max_image_size = min(PRESELECTION_SIZE, max(sensor.width, sensor.height))
                ext.sift.max_num_features = PRESELECTION_POINTS
                reader = pycolmap.ImageReaderOptions()
                model, params = mapping_camera(sensor)
                reader.camera_model = model
                reader.camera_params = ",".join(f"{p:.10g}" for p in params)
                if masks is not None:
                    reader.mask_path = str(masks)
                pycolmap.extract_features(str(db_path), str(root), image_names=image_names,
                                          camera_mode=pycolmap.CameraMode.SINGLE, reader_options=reader,
                                          extraction_options=ext)
            pycolmap.match_exhaustive(str(db_path), verification_options=verification_options())
        con = sqlite3.connect(str(db_path))
        try:
            ids = dict(con.execute("SELECT image_id, name FROM images"))
            weights = {}
            for pair_id, rows in con.execute("SELECT pair_id, rows FROM two_view_geometries WHERE rows >= ?",
                                             (PRESELECTION_INLIERS,)):
                a, b = pycolmap.pair_id_to_image_pair(int(pair_id))
                weights[tuple(sorted((ids[a], ids[b])))] = int(rows)
        finally:
            con.close()
        pairs = strongest_pairs(weights, PRESELECTION_PAIRS_PER_PHOTO) if PRESELECTION_PAIRS_PER_PHOTO else set(weights)
    finally:
        for suffix in ("", "-shm", "-wal"):
            Path(str(db_path) + suffix).unlink(missing_ok=True)
    pairs |= set(_reference_pairs(chunk, names, neighbors=8) or [])
    return sorted(pairs)


def _preselection(pair_selection: str, generic, reference) -> tuple[bool | None, str | None]:
    """The generic and reference preselections asked for: by ``generic`` and ``reference`` when
    either is given, else by the older ``pair_selection`` word."""
    if generic is None and reference is None:
        words = {"auto": (None, None), "exhaustive": (False, None), "generic": (True, None),
                 "reference": (False, "source"), "sequential": (False, "sequential")}
        if pair_selection not in words:
            raise ValueError(f"unknown pair selection {pair_selection!r}")
        return words[pair_selection]
    if reference in ("", "none"):
        reference = None
    if reference is not None and reference not in PRESELECTIONS:
        raise ValueError(f"unknown reference preselection {reference!r}: one of {', '.join(PRESELECTIONS)}")
    return (None if generic is None else bool(generic)), reference


def _db_image_names(db_path: Path) -> set[str]:
    """The names of the images of the database, read without touching it (:func:`_image_names_by_id`: a
    read-only connection; pycolmap's ``Database.open`` rewrites the header of a file it only reads, which the native
    step's promise of a project left as it was cannot have)."""
    return set(_image_names_by_id(db_path).values())


COLMAP_MAX_IMAGES = 2147483647  # COLMAP's kMaxNumImages: pair_id = id1 * COLMAP_MAX_IMAGES + id2, id1 < id2
LIST_NAMES_FILE = "pairs_names.json"  # beside the database: the names of the photos aliased for a pair list


def sqlite_file_uri(path: str, windows: bool | None = None) -> str:
    """The ``file:`` URI of the absolute ``path`` for SQLite, with no authority - its parser takes
    none but an empty one or ``localhost``, while ``Path.as_uri`` gives ``file://NAS/...`` for a
    Windows share, and ``resolve`` rewrites a mapped drive to its share - and the path
    percent-escaped: a ``#`` or a ``?`` would end it early and another file be opened ("no such
    table: images" on a project saved as "Saggio #3.ppg"), a ``%`` be decoded. POSIX
    ``file:///home/...``; Windows (``windows``: this system when None) with forward slashes, a
    drive ``file:///C:/...`` as SQLite documents, a share ``file:////NAS/share/...`` - an empty
    authority, then the ``//host/share`` path Win32 takes."""
    from urllib.parse import quote

    if windows is None:
        windows = os.name == "nt"
    if windows:
        path = path.replace("\\", "/")
        if path.startswith("//"):
            return "file://" + quote(path, safe="/:")
        return "file:///" + quote(path.lstrip("/"), safe="/:")
    return "file://" + quote(path, safe="/:")


def read_only_uri(path: Path, *flags: str) -> str:
    """The URI that opens the database at ``path`` read-only (:func:`sqlite_file_uri` of the path
    resolved), with any other ``flags`` of the query (``immutable=1``)."""
    return sqlite_file_uri(str(Path(path).resolve())) + "?" + "&".join(("mode=ro", *flags))


def _plain_name(name: str) -> bool:
    """Whether COLMAP's text readers take an image name as it is: a pair list (``match_list_path``
    of the imported pairing, ``verify_matches``) splits its lines at the blanks and skips those
    that start with ``#``, the reader of ``images.txt`` stops a name at the first blank; neither
    has quoting."""
    return bool(name) and not name.startswith("#") and not any(c.isspace() for c in name)


def _free_prefix(names, base: str) -> str:
    """``base`` with underscores added until no name begins with it: aliases built on it collide
    with none of the names (``images.name`` is unique in COLMAP's database)."""
    names = list(names)
    while any(n.startswith(base) for n in names):
        base += "_"
    return base


def _image_names_by_id(db_path: Path) -> dict[int, str]:
    import sqlite3

    con = sqlite3.connect(read_only_uri(db_path), uri=True)
    try:
        return {int(i): str(n) for i, n in con.execute("SELECT image_id, name FROM images")}
    finally:
        con.close()


def _rename_images(db_path: Path, by_id: dict[int, str]) -> None:
    """The names of the images of the database set to ``by_id``, in one transaction."""
    import sqlite3

    con = sqlite3.connect(str(db_path))
    try:
        con.executemany("UPDATE images SET name = ? WHERE image_id = ?", [(n, i) for i, n in by_id.items()])
        con.commit()
    finally:
        con.close()


def _alias_list_names(db_path: Path) -> dict[str, str]:
    """The photos whose name COLMAP's reader of a pair list cannot take (:func:`_plain_name`)
    renamed in the database to an alias it can, and the mapping name -> alias of every photo (the
    name itself for the others). The originals go first into :data:`LIST_NAMES_FILE` beside the
    database, with their alias, so a call that never ends (the process dies in COLMAP) can be
    undone by :func:`restore_list_names`; a database whose names are all plain is not touched."""
    names = _image_names_by_id(db_path)
    alias = {n: n for n in names.values()}
    renamed = {i: n for i, n in names.items() if not _plain_name(n)}
    if renamed:
        prefix = _free_prefix(names.values(), "ppg_list_")
        for i, n in renamed.items():
            alias[n] = f"{prefix}{i}"
        record = db_path.parent / LIST_NAMES_FILE
        whole = record.with_name(record.name + ".tmp")  # written apart and put in place: never a record half written
        whole.write_text(json.dumps({str(i): [alias[n], n] for i, n in renamed.items()}), encoding="utf-8")
        os.replace(whole, record)
        _rename_images(db_path, {i: alias[n] for i, n in renamed.items()})
    return alias


def _read_record(record: Path) -> dict[int, tuple[str, str]] | None:
    """The record of the aliased names (image id -> alias, name), or None with a warning when it
    cannot be read: a file left empty or cut by a process or a machine that died while it was
    written must not stop every later matching and alignment of the chunk."""
    try:
        kept = json.loads(record.read_text(encoding="utf-8"))
        return {int(i): (str(alias), str(name)) for i, (alias, name) in kept.items()}
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        log.warning("%s beside the database could not be read (%s): dropped, the names of the photos stay as they are",
                    record.name, exc)
        return None


def _interrupted_names_back(db_path: Path) -> None:
    """Before anything reads the names of the photos: those a matching that died in COLMAP left
    aliased (:func:`restore_list_names`) put back, and the log told."""
    back = restore_list_names(db_path)
    if back:
        log.warning("%d photos still had the alias names of an interrupted matching: their names are back", back)


def restore_list_names(db_path: Path) -> int:
    """The names of the photos a pair list aliased (:func:`_alias_list_names`) put back from the
    record beside the database, and the record removed: only the photos still under the alias
    recorded are renamed (a database rebuilt since holds other photos under those ids and is left
    alone); a record that cannot be read is dropped (:func:`_read_record`). Nothing to do without
    a record. Returns how many names came back, in silence: the callers that recover an
    interrupted matching say so (:func:`_interrupted_names_back`), the end of a block does not."""
    record = db_path.parent / LIST_NAMES_FILE
    if not record.exists():
        return 0
    back = 0
    kept = _read_record(record)
    if kept is not None and db_path.exists():
        current = _image_names_by_id(db_path)
        by_id = {i: name for i, (alias, name) in kept.items() if current.get(i) == alias}
        if by_id:
            _rename_images(db_path, by_id)
            back = len(by_id)
    with contextlib.suppress(OSError):
        record.unlink()
    return back


@contextlib.contextmanager
def colmap_list_names(db_path: Path):
    """The names the photos go by in a pair list written for COLMAP. COLMAP reads a line of the
    list as ``name1 name2`` split at the blanks, with no quoting, and a pair whose names it then
    cannot find is logged ("Image ... does not exist") and dropped, with no error: a survey with
    its photos under "2024 camera/..." lost 7,901 of its 10,553 pairs and aligned 34 photos of
    1,356. Inside the block the photos whose name COLMAP's reader cannot take (:func:`_plain_name`)
    are renamed in the database to an alias it can (:func:`_alias_list_names`); the mapping
    name -> alias (the name itself for the others) is yielded to write the list with; the names are
    put back on the way out, whatever happened (:func:`restore_list_names`; a restore that fails,
    the database locked, is logged and leaves the error that ended the block as the one raised: the
    record beside the database lets the next matching or alignment put the names back). The
    matcher reads the features and writes the matches by image id, so the alias is seen nowhere
    else."""
    _interrupted_names_back(db_path)  # a call that never ended (the process died in COLMAP): its names first
    alias = _alias_list_names(db_path)
    try:
        yield alias
    except BaseException:
        try:
            restore_list_names(db_path)
        except Exception as exc:  # noqa: BLE001 - the error that ended the block is the one to see
            log.error("the names of the photos could not be put back in %s (%s): they are kept in %s and go back "
                      "at the next matching or alignment", db_path, exc, LIST_NAMES_FILE)
        raise
    restore_list_names(db_path)


def _unmatched_pairs(db_path: Path, pairs) -> int:
    """How many of the pairs of image names have no two-view geometry in the database. COLMAP
    writes one for every pair of its list it took, also when the verification fails, so these are
    the pairs it never saw: lines of the list it could not read, photos without an entry."""
    import sqlite3

    con = sqlite3.connect(read_only_uri(db_path), uri=True)
    try:
        ids = {str(n): int(i) for i, n in con.execute("SELECT image_id, name FROM images")}
        done = {int(p) for (p,) in con.execute("SELECT pair_id FROM two_view_geometries")}
    finally:
        con.close()
    missing = 0
    for a, b in pairs:
        ia, ib = ids.get(a), ids.get(b)
        if ia is None or ib is None:
            missing += 1
        elif (ia * COLMAP_MAX_IMAGES + ib if ia < ib else ib * COLMAP_MAX_IMAGES + ia) not in done:
            missing += 1
    return missing


def _continuable(chunk: Chunk, db_path: Path, root, names: dict[int, str], matcher: str = "sift") -> bool:
    """Whether the matches and the alignment of the chunk can take more photos: database and
    model exist, the photos sit in the same folder, every photo of the database is still there,
    the points were found by the same ``matcher`` (SIFT's and the learned ones do not match)."""
    info = chunk.meta.get("sfm") or {}
    model = chunk.product_path("reconstruction")
    if not db_path.exists() or model is None or not model.exists() or info.get("image_root") != str(root):
        return False
    if (info.get("matcher") or "sift") != matcher:
        return False
    return _db_image_names(db_path) <= set(names.values())


GPU_CACHE_PHOTOS = 96  # descriptors of this many photos kept in memory for the GPU stream


def _match_with_gpu(db_path: Path, pairs, mopts, devices: list[int], progress: Progress, work: Path) -> dict:
    """The pairs matched by the GPUs and the CPU together: one queue of pairs, a stream per GPU
    (:func:`_native.gpu_match`, a thread that lets the GIL go) taking them one by one from the
    front, the CPU stream (COLMAP's matcher, with its geometric verification) in chunks from the
    back - a first chunk to measure it by, then the rest split by the speeds measured, since every
    call re-reads the features - each as fast as it goes until the queue is empty. The matches of
    the GPUs go into the database between the chunks of the CPU and are verified by COLMAP at the
    end (``verify_matches``), so the alignment sees no difference. The pairs are sorted: a GPU
    keeps the descriptors of the current photo on the device. The lists of pairs for COLMAP name
    the photos as its reader takes them (:func:`colmap_list_names`)."""
    import collections
    import sqlite3
    import threading
    import time

    import pycolmap

    from ..core.progress import Cancelled

    db = pycolmap.Database.open(str(db_path))
    try:
        ids = {im.name: int(im.image_id) for im in db.read_all_images()}
    finally:
        db.close()
    by_id = {v: k for k, v in ids.items()}
    # the descriptors kept on the GPUs are keyed by image id, unique within one database only:
    # another database (another chunk, another project, the tests) starts from 1 again, and a
    # photo with the same count of points would be matched with the points of the old one
    _native.gpu_forget()
    queue = collections.deque(sorted(pairs))
    total = len(queue)
    lock = threading.Lock()
    results: dict[tuple[int, int], np.ndarray] = {}
    done = {"gpu": 0, "cpu": 0}
    by_device = {d: 0 for d in devices}
    failure: list[BaseException] = []
    cancelled: list[bool] = []
    reported = [0.0]
    cache: collections.OrderedDict[int, np.ndarray] = collections.OrderedDict()

    def report(force: bool = False) -> None:
        """The pairs done so far, from any stream, at most twice a second (the GPU streams report
        too: the first chunk of the CPU can take minutes, and the window must move meanwhile)."""
        now = time.perf_counter()
        with lock:
            if not force and now - reported[0] < 0.5:
                return
            reported[0] = now
            g, c = done["gpu"], done["cpu"]
        progress(0.55 + 0.4 * min(1.0, (g + c) / max(total, 1)),
                 f"Matching photos: {g:,} pairs on the GPU, {c:,} on the CPU")
    sift = mopts.sift
    # the descriptors are read without taking any lock on the database (sqlite ``immutable``: the
    # rows of the descriptors never change while the CPU matcher writes its matches): a reader
    # holding a shared lock would make COLMAP's commit fail, and COLMAP aborts the process on it
    reader = sqlite3.connect(read_only_uri(db_path, "immutable=1"), uri=True, check_same_thread=False)

    def descriptors(image_id: int) -> np.ndarray:
        with lock:
            got = cache.get(image_id)
            if got is not None:
                cache.move_to_end(image_id)
                return got
            row = reader.execute("SELECT rows, cols, data FROM descriptors WHERE image_id = ?", (int(image_id),)).fetchone()
            if row is None or not row[2]:
                got = np.zeros((0, 128), np.uint8)
            else:
                got = np.ascontiguousarray(np.frombuffer(row[2], np.uint8).reshape(int(row[0]), int(row[1])))
            cache[image_id] = got
            while len(cache) > GPU_CACHE_PHOTOS:
                cache.popitem(last=False)
            return got

    def gpu_stream(device: int):
        try:
            while True:
                with lock:
                    if not queue or failure or cancelled:
                        return
                    a, b = queue.popleft()
                ia, ib = ids[a], ids[b]
                m = _native.gpu_match(descriptors(ia), descriptors(ib), sift.max_ratio, sift.max_distance,
                                      sift.cross_check, device, a_key=ia, b_key=ib)
                with lock:
                    results[(ia, ib)] = np.asarray(m, dtype=np.uint32)
                    done["gpu"] += 1
                    by_device[device] += 1
                report()
        except Cancelled:  # the user: the CPU stream stops at its next chunk
            cancelled.append(True)
        except BaseException as exc:  # noqa: BLE001 - reported to the main thread
            with lock:
                failure.append(exc)

    gpu_pairs: list[tuple[str, str]] = []

    def flush() -> None:
        """The matches of the GPUs so far into the database (between the chunks of the CPU)."""
        with lock:
            batch = dict(results)
            results.clear()
        if not batch:
            return
        d = pycolmap.Database.open(str(db_path))
        try:
            for (ia, ib), m in batch.items():
                d.write_matches(ia, ib, np.ascontiguousarray(m.reshape(-1, 2), dtype=np.uint32))
                gpu_pairs.append((by_id[ia], by_id[ib]))
        finally:
            d.close()

    vopts = verification_options()  # the one verification for the chunks of the CPU and the pairs of the GPUs
    threads = [threading.Thread(target=gpu_stream, args=(d,), name=f"ppg-gpu-matching-{d}", daemon=True)
               for d in devices]
    least = max(8, 4 * (os.cpu_count() or 4))
    list_path = work / "pairs_cpu.txt"
    cpu_rate = None  # pairs per second of the CPU stream, measured on its first chunk
    with colmap_list_names(db_path) as alias:  # the names as COLMAP reads them off the lists (the GPUs go by id)
        started = time.perf_counter()
        for t in threads:
            t.start()
        try:
            while True:
                with lock:
                    if failure or cancelled or not queue:
                        break
                    left = len(queue)
                    if cpu_rate is None:
                        n = max(1, left // 4)  # a first chunk to measure the CPU by, the GPUs meanwhile measured too
                    else:
                        gpu_rate = done["gpu"] / max(time.perf_counter() - started, 1e-3)
                        n = int(round(left * cpu_rate / max(cpu_rate + gpu_rate, 1e-9)))
                    n = min(left, max(n, min(least, left)))
                    batch = [queue.pop() for _ in range(n)]
                list_path.write_text("\n".join(f"{alias.get(a, a)} {alias.get(b, b)}" for a, b in batch))
                popts = pycolmap.ImportedPairingOptions()
                popts.match_list_path = str(list_path)
                t0 = time.perf_counter()
                pycolmap.match_image_pairs(str(db_path), matching_options=mopts, pairing_options=popts,
                                           verification_options=vopts)
                cpu_rate = n / max(time.perf_counter() - t0, 1e-3)
                with lock:
                    done["cpu"] += n
                flush()
                report(force=True)
        finally:
            for t in threads:
                t.join()
            reader.close()
        if failure:
            raise RuntimeError(f"GPU matching failed: {failure[0]}") from failure[0]
        progress.check()  # cancelled while a GPU stream was reporting: it stopped, the step stops here
        flush()
        if gpu_pairs:  # COLMAP's geometric verification of what the GPUs matched
            progress(0.95, f"Verifying {len(gpu_pairs):,} pairs matched on the GPU")
            gpu_list = work / "pairs_gpu.txt"
            gpu_list.write_text("\n".join(f"{alias.get(a, a)} {alias.get(b, b)}" for a, b in gpu_pairs))
            pycolmap.verify_matches(str(db_path), str(gpu_list), vopts)
    return {"gpu_pairs": done["gpu"], "cpu_pairs": done["cpu"], "by_device": by_device}


def gpu_sift_device(gpu: str | None) -> int | None:
    """The GPU the key points are extracted on (``None``: the CPU extractor of COLMAP): the first
    of :func:`_native.gpu_devices` for the setting, when the native core has the SIFT kernel."""
    if _native.kernel("gpu_sift") is None:
        return None
    try:
        devices = _native.gpu_devices(gpu)
    except Exception:  # noqa: BLE001
        return None
    return devices[0] if devices else None


def _extract_features_gpu(db_path: Path, root: Path, chunk: Chunk, groups: list[tuple[int, list[str]]],
                          max_image_size, max_features: int, masks: Path | None, device: int,
                          progress: Progress | None = None, readers: int = 4) -> int:
    """COLMAP's feature extraction done with the SIFT kernel of the GPU: a camera per sensor
    (``groups``: sensor key, image names) with its rig and a frame per photo as COLMAP writes them,
    the photos read and reduced on the CPU in threads while the GPU extracts one after the other,
    the key points brought back to the pixels of the full photo (the centre of the first pixel at
    0.5, as COLMAP), those under a mask dropped, everything written into the database as the CPU
    extractor writes it. The image is COLMAP's, pixel for pixel: the Rec. 709 grey (cv2's 601
    weights give other pixels and a third of the points elsewhere), the raster of the file with the
    EXIF orientation ignored, reduced with :func:`_rescale_as_colmap` to the longer side of
    ``max_image_size`` (a number or a function of the sensor). Returns how many photos were done."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    import cv2
    import pycolmap

    def load(name: str, limit: int):
        img = cv2.imread(str(root / name), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
        if img is None:
            return name, None, None, None
        if img.ndim == 3:
            img = cv2.transform(img, _REC709_BGR)
        h, w = img.shape
        if limit and max(w, h) > limit:  # COLMAP: the longer side to the limit, the other rounded
            f = limit / max(w, h)
            small = _rescale_as_colmap(img, max(int(np.floor(w * f + 0.5)), 8), max(int(np.floor(h * f + 0.5)), 8))
        else:
            small = img
        mask = None
        if masks is not None:
            m = cv2.imread(str(masks / f"{name}.png"), cv2.IMREAD_GRAYSCALE)
            if m is not None and m.shape == img.shape:
                mask = m
        return name, small.astype(np.float32) / 255.0, (w, h), mask

    done = 0
    total = sum(len(names) for _, names in groups)
    lock = threading.Lock()
    db = pycolmap.Database.open(str(db_path))
    try:
        for skey, image_names in groups:
            sensor = chunk.sensors[skey]
            model, params = mapping_camera(sensor)
            camera = pycolmap.Camera(model=model, width=int(sensor.width), height=int(sensor.height), params=list(params))
            camera.has_prior_focal_length = True
            camera_id = db.write_camera(camera)
            sensor_id = pycolmap.sensor_t(pycolmap.SensorType.CAMERA, camera_id)
            rig = pycolmap.Rig()
            rig.add_ref_sensor(sensor_id)
            rig_id = db.write_rig(rig)
            limit = int(max_image_size(sensor) if callable(max_image_size) else max_image_size)
            with ThreadPoolExecutor(max_workers=readers) as pool:
                for name, small, size, mask in pool.map(lambda n: load(n, limit), image_names):
                    if small is None:
                        log.warning("%s: unreadable, no key points", name)
                        continue
                    kp, desc = _native.gpu_sift(small, max_features=max_features, device=device)
                    kp = np.asarray(kp, np.float32)
                    desc = np.asarray(desc, np.uint8)
                    sx, sy = size[0] / small.shape[1], size[1] / small.shape[0]
                    kp[:, 0] = (kp[:, 0] + 0.5) * sx
                    kp[:, 1] = (kp[:, 1] + 0.5) * sy
                    kp[:, 2] *= 0.5 * (sx + sy)
                    if mask is not None and len(kp):
                        cx = np.clip(kp[:, 0].astype(int), 0, mask.shape[1] - 1)
                        cy = np.clip(kp[:, 1].astype(int), 0, mask.shape[0] - 1)
                        keep = mask[cy, cx] > 0
                        kp, desc = kp[keep], desc[keep]
                    with lock:
                        image = pycolmap.Image(name=name, camera_id=camera_id)
                        iid = db.write_image(image)
                        frame = pycolmap.Frame()
                        frame.rig_id = rig_id
                        frame.add_data_id(pycolmap.data_t(sensor_id, iid))
                        db.write_frame(frame)
                        db.write_keypoints(iid, np.ascontiguousarray(kp))
                        db.write_descriptors(iid, pycolmap.FeatureDescriptors(pycolmap.FeatureExtractorType.SIFT,
                                                                              np.ascontiguousarray(desc)))
                    done += 1
                    if progress is not None and (done % 8 == 0 or done == total):
                        progress(done / max(total, 1), f"Points detected on the GPU: {done} of {total} photos")
    finally:
        db.close()
    return done


def match_photos(chunk: Chunk, quality: str = "high", keypoint_limit: int = 40000, tiepoint_limit: int = 8000,
                 pair_selection: str = "auto", progress: Progress | None = None,
                 exclude_stationary: bool = False, generic: bool | None = None, reference: str | None = None,
                 neighbours: int = REFERENCE_NEIGHBOURS, apply_masks: str = "keypoints",
                 guided_matching: bool = False, reset: bool = True, gpu: str | None = None,
                 matcher: str = "sift") -> None:
    """Detect and match the points of the photos (SIFT), with the choices of Metashape's *Align
    Photos*: ``quality`` (the accuracy: the photos at full size or reduced), the ``generic``
    preselection (the pairs that overlap found first on the photos reduced to 1024 pixels,
    :func:`_preselected_pairs`; None: from ``EXHAUSTIVE_UP_TO`` photos up), the ``reference``
    preselection - ``source`` (every photo with its ``neighbours`` nearest by the reference
    positions, the GPS of the drone), ``estimated`` (by the positions of a previous alignment),
    ``sequential`` (the photos before and after it in the order of the capture) - with the pairs
    of both preselections matched when both are on and every pair when neither is. The older
    ``pair_selection`` word (``auto``, ``exhaustive``, ``generic``, ``sequential``, ``reference``)
    stands in when ``generic`` and ``reference`` are not given.

    ``apply_masks``: the masks of the photos (:mod:`.masks`) applied to the ``keypoints`` (no
    point detected in the masked parts), to the ``tiepoints`` (a point masked in one photo is
    dropped everywhere after the alignment: masking a few photos is enough) or to ``none``.
    ``guided_matching``: the matches searched again with the geometry of the pair (more tie
    points, slower). ``exclude_stationary``: matches that do not move between two photos are
    dropped - the background of a turntable photographed from a fixed camera. ``reset`` False
    keeps the matches and the alignment there are and only detects and matches the photos added
    since (:func:`align_cameras` then registers them into the block); when they cannot be kept
    everything is done again. The faces of 360-degree photos (:mod:`.panorama`) become the
    frames of a rig.

    ``matcher``: ``sift`` (COLMAP's SIFT, on the GPU when there is one), or learned key points
    matched by LightGlue (:mod:`.learned`): ``disk`` or ``aliked`` - more matches on thermal
    frames and on surfaces with little texture, slower. Not for rigs (SIFT is used) nor with the
    guided matching, which is COLMAP's.

    The seconds of the step and those of each of its stages (``features``, ``preselection``, ``pairs``) are
    kept in ``chunk.meta["timings"]["match_photos"]`` (:mod:`.timing`), also when the matching fails or is
    cancelled: then with the stages measured so far and the name of the type of the error under ``failed``
    (never its text)."""
    stages, started = timing.Stages(), time.perf_counter()  # the time of the step and of its parts
    failed = None  # the type of the error that stops the step, if one does
    try:
        _match_photos(chunk, stages, quality=quality, keypoint_limit=keypoint_limit, tiepoint_limit=tiepoint_limit,
                      pair_selection=pair_selection, progress=progress, exclude_stationary=exclude_stationary,
                      generic=generic, reference=reference, neighbours=neighbours, apply_masks=apply_masks,
                      guided_matching=guided_matching, reset=reset, gpu=gpu, matcher=matcher)
    except BaseException as exc:
        failed = type(exc).__name__
        raise
    finally:  # also when the matching fails or is cancelled: the times measured so far, and the type of the error
        timing.store(chunk, "match_photos", time.perf_counter() - started, stages.as_dict(),
                     **({"failed": failed} if failed else {}))


def _match_photos(chunk: Chunk, stages: timing.Stages, *, quality: str, keypoint_limit: int, tiepoint_limit: int,
                  pair_selection: str, progress: Progress | None, exclude_stationary: bool, generic: bool | None,
                  reference: str | None, neighbours: int, apply_masks: str, guided_matching: bool, reset: bool,
                  gpu: str | None, matcher: str) -> None:
    """The matching of :func:`match_photos`, each of its parts timed as a stage of ``stages``."""
    import pycolmap

    from ..markers import gcp
    from . import learned
    from .masks import colmap_mask_folder
    from .panorama import panorama_cameras, rig_configs

    progress = as_progress(progress)
    if apply_masks not in MASK_MODES:
        raise ValueError(f"apply_masks: one of {', '.join(MASK_MODES)}")
    if matcher not in learned.MATCHERS:
        raise ValueError(f"matcher: one of {', '.join(learned.MATCHERS)}")
    ransac_seed()  # a PPG_RANSAC_SEED that is not a whole number is refused before the points are detected
    generic, reference = _preselection(pair_selection, generic, reference)
    try:  # the matching needs no system: what the alignment would refuse is only said here
        gcp.preflight(chunk)
    except Exception as exc:  # noqa: BLE001 - whatever it is (no grid, a system PROJ does not know): the references
        # of the photos may still be switched off before the alignment, which says it again
        log.warning("the alignment will not place the chunk by the positions of the photos while they are switched on: "
                    "%s", exc)
    work = _sfm_dir(chunk)
    db_path = work / "database.db"
    _interrupted_names_back(db_path)  # the names a matching that died in COLMAP left aliased, before anything reads them
    root, names = image_root_and_names(chunk)
    rigs = rig_configs(chunk, names)
    if matcher != "sift" and rigs:
        log.warning("learned features are not used for the rigs of 360-degree photos: SIFT")
        matcher = "sift"
    if matcher != "sift" and guided_matching:
        log.warning("the guided matching is COLMAP's (SIFT): left out with %s", learned.NAMES[matcher])
        guided_matching = False
    keep = (not reset) and not rigs and _continuable(chunk, db_path, root, names, matcher)
    from . import native_match  # imports this module: not at the top

    if keep and (chunk.meta.get("sfm") or {}).get("engine") == "native":
        # a chunk matched by the native engine keeps the descriptors in its stores, not in the database (the mapper
        # needs none): the classic matcher continuing it needs them there, for the pairs of the new photos with the
        # old; without the native core, or without the stores, there is nothing to continue with: every photo again.
        # A native step that died is swept first, so that the stores go with the database; a full disk stops the
        # step with the database and the stores as they are
        native_match._remove_leftovers(work)
        try:
            native_match.export_database(chunk, db_path, descriptors=True)
        except Exception as exc:
            if native_match.disk_full(exc):
                raise native_match.as_disk_full(exc) from exc
            if not isinstance(exc, (OSError, RuntimeError, ValueError)):
                raise
            log.warning("the descriptors of the native matching cannot be put into the database (%s): every photo "
                        "again", exc)
            keep = False
    if not reset and not keep:
        progress(0.0, "No alignment to continue: every photo again")
    if not keep and db_path.exists():
        db_path.unlink()
    if not keep:
        import shutil

        shutil.rmtree(work / "learned", ignore_errors=True)  # the descriptors of the database just removed
        native_match.remove_work(work)  # the stores of the native matching (of other photos now) and its leftovers
    existing = _db_image_names(db_path) if keep else set()
    downscale = QUALITY_DOWNSCALE.get(quality, 2)

    by_sensor: dict[int, list[str]] = {}
    for c in chunk.cameras:
        if c.enabled:
            by_sensor.setdefault(c.sensor_key, []).append(names[c.key])
    new = [n for group in by_sensor.values() for n in group if n not in existing]

    with stages.stage("features"):  # the points of the photos
        masks = colmap_mask_folder(chunk, names, work / "masks") if apply_masks == "keypoints" else None
        faces = {c.sensor_key for c in panorama_cameras(chunk) if c.enabled} if rigs else set()
        progress(0.0, f"Detecting points in {len(new)} photos" + (" (with masks)" if masks else ""))
        from . import nodes

        files_dir = chunk.data_dir.parent
        others = nodes.wanted(files_dir) if not rigs and matcher == "sift" else []
        chunk_nodes: list[str] = []
        nodes_active = bool(others) and len(new) >= 2 * nodes.FEATURE_UNIT_PHOTOS
        sift_device = None
        features = "cpu"
        if matcher != "sift":
            # learned key points, in a worker process of their own (the GPU is free again for the preselection)
            groups = [(skey, [n for n in image_names if n not in existing]) for skey, image_names in by_sensor.items()]
            groups = [(k, n) for k, n in groups if n]
            turns = learned.quarter_turns(chunk, names)  # the networks are not invariant to rotation
            with learned.open_features(matcher) as feats:
                progress(0.0, f"Detecting points with {learned.NAMES[matcher]} on {feats.device.upper()}"
                         + (f", {sum(1 for k in turns.values() if k)} photos turned to the heading of the others"
                            if turns else ""))
                learned.extract_to_database(db_path, root, chunk, groups, lambda s: int(max(s.width, s.height) / downscale),
                                            feats, masks, progress.sub(0.0, 0.5), turns=turns)
            features = matcher
        elif nodes_active:
            # the photos in units of work for the other computers and this one (its own worker): COLMAP's
            # extractor runs there into a database of its own, the points come back and go into ours
            units, cameras = [], {}
            for skey, image_names in by_sensor.items():
                image_names = [n for n in image_names if n not in existing]
                if not image_names:
                    continue
                sensor = chunk.sensors[skey]
                model, params = mapping_camera(sensor)
                cameras[skey] = {"model": model, "params": ",".join(f"{p:.10g}" for p in params),
                                 "width": sensor.width, "height": sensor.height, "names": image_names}
                for k in range(0, len(image_names), nodes.FEATURE_UNIT_PHOTOS):
                    units.append({"kind": "features", "root": str(root), "names": image_names[k:k + nodes.FEATURE_UNIT_PHOTOS],
                                  "camera": {"model": model, "params": cameras[skey]["params"]},
                                  "max_image_size": int(max(sensor.width, sensor.height) / downscale),
                                  "max_num_features": int(keypoint_limit),
                                  "mask_path": str(masks) if masks is not None else None})
            project = files_dir.parent / files_dir.name[:-len(".files")] if files_dir.name.endswith(".files") else None
            progress(0.0, f"Detecting points: {len(units)} units of work shared with {len(others)} other computer(s)")
            results = nodes.run(files_dir, units, progress.sub(0.0, 0.5), "units of photos", project_path=project)
            db = pycolmap.Database.open(str(db_path))
            try:
                camera_ids = {}
                for cam in cameras.values():
                    camera = pycolmap.Camera(model=cam["model"], width=int(cam["width"]), height=int(cam["height"]),
                                             params=[float(v) for v in cam["params"].split(",")])
                    camera.has_prior_focal_length = True
                    cid = db.write_camera(camera)
                    for n in cam["names"]:
                        camera_ids[n] = cid
            finally:
                db.close()
            nodes.import_features(db_path, nodes.folder(files_dir) / "done", [r["result"] for r in results], camera_ids)
            chunk_nodes = sorted({r.get("by") for r in results if r.get("by")})
            nodes.forget(files_dir, [r["name"] for r in results])
        elif (sift_device := (gpu_sift_device(gpu) if not rigs else None)) is not None:
            # the SIFT kernel of the GPU: the same points and descriptors as COLMAP's extractor, 15x faster
            groups = [(skey, [n for n in image_names if n not in existing]) for skey, image_names in by_sensor.items()]
            groups = [(k, n) for k, n in groups if n]
            try:
                _extract_features_gpu(db_path, root, chunk, groups,
                                      lambda s: int(max(s.width, s.height) / downscale), int(keypoint_limit), masks,
                                      sift_device, progress.sub(0.0, 0.5))
                features = "gpu"
            except Exception as exc:  # noqa: BLE001 - the GPU failed on these photos: COLMAP's extractor instead
                log.warning("GPU SIFT failed (%s): COLMAP's extractor on the CPU", exc)
                sift_device = None
        if sift_device is None and not nodes_active and matcher == "sift":
            for i, (skey, image_names) in enumerate(by_sensor.items()):
                image_names = [n for n in image_names if n not in existing]
                if not image_names:
                    continue
                sensor = chunk.sensors[skey]
                ext = pycolmap.FeatureExtractionOptions()
                ext.max_image_size = int(max(sensor.width, sensor.height) / downscale)
                ext.sift.max_num_features = int(keypoint_limit)
                reader = pycolmap.ImageReaderOptions()
                model, params = mapping_camera(sensor)
                reader.camera_model = model
                reader.camera_params = ",".join(f"{p:.10g}" for p in params)
                if masks is not None:
                    reader.mask_path = str(masks)
                # a rig needs a camera per face: the faces of the panoramas are in a folder each
                mode = pycolmap.CameraMode.PER_FOLDER if skey in faces else pycolmap.CameraMode.SINGLE
                with colmap_log.relay(progress.sub(0.5 * i / len(by_sensor), 0.5 / len(by_sensor)), work,
                                      phases={"features": (0.0, 1.0)}):
                    pycolmap.extract_features(str(db_path), str(root), image_names=image_names,
                                              camera_mode=mode, reader_options=reader, extraction_options=ext)
                progress(0.5 * (i + 1) / len(by_sensor), f"Points detected for sensor {sensor.label}")
        if rigs:
            db = pycolmap.Database.open(str(db_path))
            try:
                pycolmap.apply_rig_config(rigs, db)
            finally:
                db.close()

    mopts = pycolmap.FeatureMatchingOptions()
    mopts.max_num_matches = max(int(tiepoint_limit) * 4, 8192)
    mopts.skip_image_pairs_in_same_frame = bool(rigs)  # same centre: nothing to triangulate
    mopts.guided_matching = bool(guided_matching)
    n = len(names)
    if generic is None:
        generic = n > EXHAUSTIVE_UP_TO and not rigs  # every pair is cheap enough up to there
    pairs: set[tuple[str, str]] | None = None
    parts = []
    if generic:
        progress(0.5, "Finding the pairs of photos that overlap")
        with stages.stage("preselection"):
            found = _preselected_pairs(chunk, work, root, by_sensor, masks, names,
                                       gpu_device=gpu_sift_device(gpu) if not rigs else None,
                                       progress=progress.sub(0.5, 0.05))
        if found:  # nothing found on the small images: every pair
            pairs, parts = set(found), ["generic"]
    if reference:
        finder = {"source": _reference_pairs, "estimated": _estimated_pairs, "sequential": _sequential_pairs}[reference]
        with stages.stage("preselection"):
            found = finder(chunk, names, max(int(neighbours), 1))
        if found:
            pairs = (pairs or set()) | set(found)
            parts.append(reference)
        elif not pairs:
            raise RuntimeError(f"the {reference} preselection needs "
                               + ("camera reference positions" if reference == "source" else "an alignment"))
    mode = "+".join(parts) if pairs else "exhaustive"
    if keep:  # only the pairs with a photo added since
        added, everyone = set(new), list(names.values())
        if pairs is None:
            pairs = {tuple(sorted((a, b))) for a in added for b in everyone if a != b}
        else:
            pairs = {p for p in pairs if p[0] in added or p[1] in added}
    with stages.stage("pairs"):  # the matching on the GPUs too (_match_with_gpu)
        # the GPUs: the pairs shared with the CPU (not for rigs, nor with the guided matching, which is COLMAP's)
        devices, gpu_names = [], []
        if not rigs and not guided_matching and matcher == "sift":
            for d in _native.gpu_devices(gpu):
                try:
                    gpu_names.append(_native.kernel("gpu_device_name")(d))
                    devices.append(d)
                except Exception as exc:  # noqa: BLE001 - a GPU that does not work: the others, or the CPU alone
                    log.warning("GPU %s unavailable for the matching (%s)", d, exc)
        gpu_name = ", ".join(gpu_names) if devices else None
        if devices and pairs is None:
            everyone = sorted(names.values())
            pairs = {(a, b) for i, a in enumerate(everyone) for b in everyone[i + 1:]}
        progress(0.55, f"Matching photos ({mode}" + (f", {len(pairs):,} pairs)" if pairs is not None else ")")
                 + (f" on {gpu_name} and the CPU" if devices else "")
                 + (f" with {learned.NAMES[matcher]}" if matcher != "sift" else ""))
        shares = None
        blocks = {"blocks": (0.0, 1.0), "blocks2": (0.0, 1.0)}  # COLMAP's blocks of pairs as the progress
        if matcher != "sift":
            if pairs is None:
                everyone = sorted(names.values())
                pairs = {(a, b) for i, a in enumerate(everyone) for b in everyone[i + 1:]}
            with learned.open_features(matcher) as feats:
                learned.match_pairs(db_path, pairs, feats, progress.sub(0.55, 0.4))
        elif pairs is None:
            with colmap_log.relay(progress.sub(0.55, 0.4), work, phases=blocks):
                pycolmap.match_exhaustive(str(db_path), matching_options=mopts,
                                          verification_options=verification_options())
        elif pairs and devices:
            shares = _match_with_gpu(db_path, pairs, mopts, devices, progress, work)
        elif pairs:
            list_path = work / "pairs.txt"
            popts = pycolmap.ImportedPairingOptions()
            popts.match_list_path = str(list_path)
            with colmap_list_names(db_path) as alias:  # the names as COLMAP reads them off the list
                list_path.write_text("\n".join(f"{alias.get(a, a)} {alias.get(b, b)}" for a, b in sorted(pairs)))
                with colmap_log.relay(progress.sub(0.55, 0.4), work, phases=blocks):
                    pycolmap.match_image_pairs(str(db_path), matching_options=mopts, pairing_options=popts,
                                               verification_options=verification_options())
        # a pair asked for and left without a two-view geometry was never seen by COLMAP (a line of a list it
        # could not read, a photo without an entry): said, not lost in silence; the rigs skip the pairs within
        # a frame on purpose, so theirs are not counted
        unmatched = _unmatched_pairs(db_path, pairs) if pairs and not rigs else 0
        if unmatched:
            log.warning("%s of the %s pairs of photos asked for were not matched by COLMAP: the alignment may "
                        "leave photos out", f"{unmatched:,}", f"{len(pairs):,}")
    removed = remove_stationary_matches(db_path) if exclude_stationary else None
    old = chunk.meta.get("sfm") or {}
    chunk.meta["sfm"] = {"image_root": str(root), "names": {str(k): v for k, v in names.items()}, "features": features,
                         "matcher": matcher,
                         "quality": quality, "pair_selection": mode, "pairs": len(pairs) if pairs is not None else None,
                         "pairs_unmatched": unmatched if pairs is not None else None,
                         "generic": bool(generic), "reference": reference, "neighbours": int(neighbours),
                         "masks": masks is not None, "apply_masks": apply_masks, "guided_matching": bool(guided_matching),
                         "stationary_removed": removed, "rigs": len(rigs),
                         "keypoint_limit": int(keypoint_limit), "tiepoint_limit": int(tiepoint_limit),
                         "continued": keep, "added": new if keep else None, "nodes": chunk_nodes,
                         "gpu": gpu_name if shares else None, "gpu_pairs": shares["gpu_pairs"] if shares else 0,
                         "gpu_shares": ({name: shares["by_device"].get(d, 0) for d, name in zip(devices, gpu_names)}
                                        if shares else None),
                         "cpu_pairs": shares["cpu_pairs"] if shares else (len(pairs) if pairs else None)}
    if keep and old.get("gps_priors"):
        chunk.meta["sfm"]["gps_priors"] = old["gps_priors"]  # the priors already in the database: same axes
    progress(1.0, "Matching finished" + (f" ({removed:,} stationary matches left out)" if removed else "")
             + (f" ({unmatched:,} of {len(pairs):,} pairs not matched)" if unmatched else ""))


def remove_stationary_matches(db_path: Path, min_shift: float = 2.0, min_inliers: int = 15) -> int:
    """Drop the verified matches whose point does not move between the two photos (less than
    ``min_shift`` px, or 0.15 % of the photo): with a fixed camera and a turntable they are the
    background. Pairs left with fewer than ``min_inliers`` are dropped. Edits the COLMAP
    database (its documented sqlite layout); returns the matches removed."""
    import sqlite3

    con = sqlite3.connect(str(db_path))
    try:
        sizes = {i: max(w, h) for i, w, h in con.execute(
            "SELECT images.image_id, cameras.width, cameras.height FROM images JOIN cameras USING (camera_id)")}
        keypoints = {}
        for image_id, rows, cols, data in con.execute("SELECT image_id, rows, cols, data FROM keypoints"):
            if rows and data:
                keypoints[image_id] = np.frombuffer(data, np.float32).reshape(rows, cols)[:, :2]
        removed = 0
        updates = []
        for pair_id, rows, cols, data in con.execute(
                "SELECT pair_id, rows, cols, data FROM two_view_geometries WHERE rows > 0"):
            a, b = divmod(int(pair_id), 2147483647)
            if a not in keypoints or b not in keypoints or not data:
                continue
            m = np.frombuffer(data, np.uint32).reshape(rows, cols)
            shift = np.linalg.norm(keypoints[a][m[:, 0]] - keypoints[b][m[:, 1]], axis=1)
            limit = max(min_shift, 0.0015 * max(sizes.get(a, 0), sizes.get(b, 0)))
            keep = shift >= limit
            if keep.all():
                continue
            removed += int((~keep).sum())
            m = np.ascontiguousarray(m[keep]) if keep.sum() >= min_inliers else np.zeros((0, 2), np.uint32)
            updates.append((len(m), 2, m.tobytes(), pair_id))
        con.executemany("UPDATE two_view_geometries SET rows = ?, cols = ?, data = ? WHERE pair_id = ?", updates)
        con.commit()
        return removed
    finally:
        con.close()


GLOBAL_FROM = 40  # photos of a survey from the air: from here ``auto`` aligns them all at once (global SfM)


def limit_tie_points(db_path: Path, out_path: Path, per_image: int, progress: Progress | None = None,
                     min_per_pair: int = 100) -> dict:
    """A copy of the database for the mapper with at most ``per_image`` key points per photo in
    the verified matches - Metashape's *tie point limit*: for every photo the key points with the
    most verified matches (the longest tracks) stay, the other matches go. The incremental mapper
    runs a global bundle adjustment every time the block grows by a tenth: with the 40,000 points
    a photo of a drone survey it carried 24,000 observations per photo (Tell Tuqan: 4.7 M tie
    points, 7 hours); Metashape aligns with 4,000. The copy holds what the mapper reads (cameras,
    images, key points, priors, rigs, frames, the pruned two-view geometries), not the
    descriptors; without a photo above the limit nothing is written (``pruned`` False).
    ``min_per_pair``: every pair keeps at least so many of its matches (the first ones, COLMAP's
    order of the key points by scale) even outside the limit of its photos, so the weak links
    between distant strips survive (Tell Tuqan: with 4,000 points and no minimum the mapper
    stopped at 430 of 997 photos)."""
    import sqlite3

    import pycolmap

    progress = as_progress(progress)
    src = sqlite3.connect(read_only_uri(db_path), uri=True)
    try:
        pairs = src.execute("SELECT pair_id, rows, cols, data, config, F, E, H, qvec, tvec FROM two_view_geometries "
                            "WHERE rows > 0").fetchall()
        n_kp = {int(i): int(r) for i, r in src.execute("SELECT image_id, rows FROM keypoints")}
    finally:
        src.close()
    out_path = Path(out_path)
    if not pairs:
        out_path.unlink(missing_ok=True)
        return {"pruned": False, "pairs": 0}
    progress(0.1, "Counting the verified matches of every key point")
    ids, kps = [], []
    for pid, rows, cols, data, *_ in pairs:
        m = np.frombuffer(data, np.uint32).reshape(rows, cols)
        i1, i2 = divmod(int(pid), 2147483647)
        ids.append(np.full(rows, i1, np.int64))
        kps.append(m[:, 0].astype(np.int64))
        ids.append(np.full(rows, i2, np.int64))
        kps.append(m[:, 1].astype(np.int64))
    key = (np.concatenate(ids) << 32) | np.concatenate(kps)
    uniq, count = np.unique(key, return_counts=True)
    image = (uniq >> 32).astype(np.int64)
    kp = (uniq & 0xFFFFFFFF).astype(np.int64)
    keep: dict[int, np.ndarray] = {}
    pruned_images = 0
    for iid in np.unique(image):
        sel = np.nonzero(image == iid)[0]
        mask = np.zeros(n_kp.get(int(iid), int(kp[sel].max()) + 1), bool)
        if len(sel) > per_image:  # the most matched first, then the lower index (the larger scales of COLMAP)
            order = np.lexsort((kp[sel], -count[sel]))[:per_image]
            mask[kp[sel[order]]] = True
            pruned_images += 1
        else:
            mask[kp[sel]] = True
        keep[int(iid)] = mask
    total_before = int(sum(r for _, r, *_ in pairs))
    if not pruned_images:
        out_path.unlink(missing_ok=True)
        return {"pruned": False, "pairs": len(pairs), "matches": total_before, "per_image": per_image}
    progress(0.4, f"Tie point limit {per_image:,}: {pruned_images} photos pruned")
    out_path.unlink(missing_ok=True)
    for suffix in ("-wal", "-shm"):
        Path(str(out_path) + suffix).unlink(missing_ok=True)
    pycolmap.Database.open(str(out_path)).close()  # the schema of this pycolmap
    dst = sqlite3.connect(str(out_path))
    try:
        dst.execute("ATTACH DATABASE ? AS src", (str(db_path),))  # read only (SELECTs)
        for table in ("cameras", "images", "keypoints", "pose_priors", "rigs", "rig_sensors", "frames", "frame_data"):
            cols = [r[1] for r in dst.execute(f"PRAGMA table_info({table})")]
            if cols and dst.execute("SELECT name FROM src.sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                names = ", ".join(cols)
                dst.execute(f"INSERT INTO {table} ({names}) SELECT {names} FROM src.{table}")
        dst.commit()
        dst.execute("DETACH DATABASE src")
        total_after = 0
        for pid, rows, cols, data, config, F, E, H, qvec, tvec in pairs:
            m = np.frombuffer(data, np.uint32).reshape(rows, cols)
            i1, i2 = divmod(int(pid), 2147483647)
            ok = keep[i1][np.minimum(m[:, 0], len(keep[i1]) - 1)] & keep[i2][np.minimum(m[:, 1], len(keep[i2]) - 1)]
            if min_per_pair and ok.sum() < min(min_per_pair, rows):
                ok[np.nonzero(~ok)[0][:min(min_per_pair, rows) - int(ok.sum())]] = True
            m2 = np.ascontiguousarray(m[ok])
            total_after += len(m2)
            dst.execute("INSERT INTO two_view_geometries (pair_id, rows, cols, data, config, F, E, H, qvec, tvec) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (pid, len(m2), cols, m2.tobytes(), config, F, E, H, qvec, tvec))
        dst.commit()
    finally:
        dst.close()
    progress(1.0, f"Tie point limit {per_image:,}: {total_after:,} of {total_before:,} verified matches kept")
    return {"pruned": True, "pairs": len(pairs), "matches": total_before, "kept": total_after, "per_image": per_image,
            "photos_pruned": pruned_images}


class GlobalBlockRejected(RuntimeError):
    """The block of the global mapper refused by :func:`_global_check` right after global positioning,
    before any adjustment of it; ``why`` says why, in the words of ``global_fallback``."""

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


def _global_mapping(chunk: Chunk, db_path: Path, root: str, out: Path, n: int):
    """All the cameras at once (COLMAP's global SfM, GLOMAP): rotations averaged over every pair,
    then positions, then the bundle adjustment on a selection of the tracks - ``tiepoint_limit / 4``
    per photo, as the tie point limit of Metashape, retriangulated afterwards. Tell Sultan sample
    (57 photos): 58 s against 293 s one photo at a time, the same cameras within 2 cm.

    The block is judged right after global positioning, before its adjustment (:func:`_global_check`),
    in the model-update callback of the pipeline: COLMAP calls it with the positioned block first, then
    after each round of the adjustment and after the retriangulation - for each component of the
    matches, the largest first. A block that placed too few photos or cannot fit their GPS raises
    :class:`GlobalBlockRejected` there, and the adjustment it would have gone through (an hour on a
    thousand photos) is not paid. Returns the reconstructions by index, as ``pycolmap.global_mapping``
    does, written in ``out``."""
    import pycolmap

    per_view = max(500, int((chunk.meta.get("sfm") or {}).get("tiepoint_limit", 8000)) // 4)
    opts = seed_mapper(pycolmap.GlobalPipelineOptions())
    opts.image_path = opts.mapper.image_path = root  # as pycolmap.global_mapping sets them: the colours of the points
    opts.mapper.track_required_tracks_per_view = per_view
    opts.mapper.keep_max_num_tracks = per_view * max(n, 1)
    manager = pycolmap.ReconstructionManager()
    judged = False

    def on_model_update() -> None:
        nonlocal judged
        if judged:
            return
        judged = True
        why = _global_check(chunk, {i: manager.get(i) for i in range(manager.size())}, n)
        if why:
            raise GlobalBlockRejected(why)

    database = pycolmap.Database.open(str(db_path))
    try:
        pipeline = pycolmap.GlobalPipeline(opts, database, manager)
        pipeline.add_callback(pycolmap.GlobalPipelineCallback.MODEL_UPDATE_CALLBACK, on_model_update)
        pipeline.run()
    finally:
        database.close()
    manager.write(str(out))
    return {i: manager.get(i) for i in range(manager.size())}


def _global_check(chunk: Chunk, recs: dict, n: int, *, record: bool = True) -> str | None:
    """Why the block of a global attempt - ``recs``, its reconstructions of ``n`` photos; the largest is
    judged - is refused, in the words of ``global_fallback``: it placed fewer than 90 % of the photos, or
    its cameras do not sit on the GPS of the photos (:func:`_block_fits_references`: parts at different
    scales, with the matches sound). None when the block passes or cannot be judged (no GPS, few photos,
    a trench: :func:`fits_references`). ``record`` keeps the verdict in ``chunk.meta["sfm"]["global_check"]``
    as the check made right after global positioning: ``after``, ``fits`` (whether the block went on),
    ``residual_m`` (the 90th percentile of the horizontal residuals of the cameras on their GPS, metres;
    None when the block cannot be judged or placed too few photos to be measured)."""
    best = max(recs.values(), key=lambda r: r.num_reg_images()) if recs else None
    placed = best.num_reg_images() if best is not None else 0
    residual = float("nan")
    if placed < 0.9 * n:
        why = f"placed {placed} of {n} photos"
    else:
        fits, residual = _block_fits_references(chunk, best)
        why = None if fits else f"built a block whose cameras miss the GPS of the photos by {residual:.0f} m"
    if record:
        chunk.meta["sfm"]["global_check"] = {"after": "global_positioning", "fits": why is None,
                                            "residual_m": None if np.isnan(residual) else float(residual)}
    return why


GLOBAL_FIT_FACTOR = 3.0  # cameras of a global block may miss their GPS by this times its accuracy (median, horizontal)


def fits_references(centres, references, accuracies, factor: float = GLOBAL_FIT_FACTOR,
                    floor: float = 1.0) -> tuple[bool, float]:
    """Whether the camera ``centres`` of a reconstruction (internal frame) sit on their
    ``references`` (metres, projected axes; ``accuracies`` in metres) once a single similarity
    places them: the 90th percentile of the horizontal residuals within ``factor`` times the
    median accuracy (never less than ``floor`` metres). A sound survey fits within the noise of
    its GPS (Tell Sultan, 425 photos: 2.2 m for an accuracy of 7 m); a block the global mapper
    assembled from parts at different scales fits no similarity at all (Tell Tuqan, 997 photos:
    115 m, with every part consistent inside and the targets reprojected within 3 px). Fewer
    than ten references, or references spanning less than ten times their accuracy (an object,
    a trench), cannot judge the block: ``(True, nan)``. Returns ``(fits, residual)``."""
    from ..core import geometry

    src = np.asarray(centres, float).reshape(-1, 3)
    dst = np.asarray(references, float).reshape(-1, 3)
    acc = np.asarray(accuracies, float).reshape(-1)
    if len(src) < 10 or len(src) != len(dst):
        return True, float("nan")
    typical = float(np.median(acc))
    if float(np.linalg.norm(np.ptp(dst[:, :2], axis=0))) < 10.0 * typical:
        return True, float("nan")
    m = geometry.umeyama(src, dst, with_scale=True)
    placed = (m[:3, :3] @ src.T).T + m[:3, 3]
    residual = float(np.percentile(np.linalg.norm(placed[:, :2] - dst[:, :2], axis=1), 90))
    return residual <= max(factor * typical, floor), residual


def _block_fits_references(chunk: Chunk, rec) -> tuple[bool, float]:
    """:func:`fits_references` for a reconstruction of the chunk's photos against the positions
    of their cameras (the GPS of the photos), brought onto metric axes (the UTM zone of the
    site when they are geographic)."""
    from ..markers.gcp import camera_references

    names = {v: int(k) for k, v in chunk.meta["sfm"]["names"].items()}
    by_key = {c.key: c for c in chunk.cameras}
    pairs = []
    for image in rec.images.values():
        cam = by_key.get(names.get(image.name)) if image.has_pose else None
        if cam is not None and cam.reference.enabled and cam.reference.location:
            pairs.append((image, cam))
    positions, _crs = camera_references(chunk, [cam for _image, cam in pairs], relative=True)  # a shape: no geoid
    pairs = [(image, cam) for image, cam in pairs if cam.key in positions]
    src = [np.asarray(image.projection_center(), float) for image, _cam in pairs]
    dst = [positions[cam.key] for _image, cam in pairs]
    acc = [float(np.mean(cam.reference.accuracy[:2])) if cam.reference.accuracy else 5.0 for _image, cam in pairs]
    return fits_references(src, dst, acc) if src else (True, float("nan"))


def _write_pose_priors(chunk: Chunk, db_path: Path, names: dict[int, str], previous: dict | None = None) -> dict | None:
    """The reference positions of the photos (the GPS of the drone, with their accuracy) into the
    COLMAP database as pose priors, on metric axes less a round offset: the incremental mapper
    then holds the block to them (``use_prior_position``), as Metashape's alignment holds it to
    the camera references. ``previous`` (the report of an earlier call, when the database is
    kept) keeps the same axes: the priors already there are updated in place, the photos without
    one get theirs. Returns the
    report (``count``, ``crs``, ``offset``), None with fewer than three positions."""
    import pycolmap

    from ..markers.gcp import camera_references

    cams = [c for c in chunk.cameras
            if c.enabled and c.key in names and c.reference.enabled and c.reference.location]
    kept = bool(previous and previous.get("crs"))
    positions, crs = camera_references(chunk, cams, previous["crs"] if kept else None)
    if len(positions) < 3:
        return None
    offset = np.asarray(previous["offset"], float) if kept else np.round(np.mean(list(positions.values()), axis=0))
    by_name = {names[c.key]: (positions[c.key] - offset, c.reference.accuracy or [5.0, 5.0, 10.0])
               for c in cams if c.key in positions}
    # COLMAP's feature extraction writes a WGS84 prior from the EXIF GPS of every photo that has
    # one (a unique index per image): those go, ours take their place; the CARTESIAN ones written
    # here before stay when the database is kept
    import sqlite3

    con = sqlite3.connect(str(db_path))
    try:
        if previous:
            con.execute("DELETE FROM pose_priors WHERE coordinate_system != ?",
                        (int(pycolmap.PosePriorCoordinateSystem.CARTESIAN),))
        else:
            con.execute("DELETE FROM pose_priors")
        con.commit()
    finally:
        con.close()
    db = pycolmap.Database.open(str(db_path))
    try:
        images = db.read_all_images()
        # the priors written here before (a continuation keeps the database): COLMAP holds one per frame,
        # so they are updated in place - a second insert fails ("SQLite error: constraint failed", Khutm)
        have = {}
        if previous and db.num_pose_priors():
            for prior in db.read_all_pose_priors():
                have[int(prior.corr_data_id.id)] = prior
        n = 0
        for image in images:
            got = by_name.get(image.name)
            if got is None:
                continue
            pos, acc = got
            acc = np.resize(np.maximum(np.asarray(acc, float).reshape(-1)[:3], 1e-3), 3)
            old = have.get(int(image.data_id.id))
            if old is not None:
                old.position = np.asarray(pos, float)
                old.position_covariance = np.diag(acc ** 2)
                old.coordinate_system = pycolmap.PosePriorCoordinateSystem.CARTESIAN
                db.update_pose_prior(old)
            else:
                prior = pycolmap.PosePrior(position=np.asarray(pos, float), position_covariance=np.diag(acc ** 2),
                                           coordinate_system=pycolmap.PosePriorCoordinateSystem.CARTESIAN)
                prior.corr_data_id = image.data_id
                db.write_pose_prior(prior)
            n += 1
    finally:
        db.close()
    return {"count": n, "crs": crs, "offset": [float(v) for v in offset]}


def _drop_masked_tie_points(chunk: Chunk, rec, names: dict[int, str]) -> int:
    """The masks applied to the tie points: every 3D point with an observation inside the masked
    part of a photo is dropped (masking a few photos is enough). Returns how many."""
    from . import masks as masks_mod

    by_name = {v: k for k, v in names.items()}
    drop = set()
    for image in rec.images.values():
        if not image.has_pose or image.name not in by_name:
            continue
        cam = chunk.camera(by_name[image.name])
        if masks_mod.mask_path(chunk, cam) is None:
            continue
        idxs = list(image.get_observation_point2D_idxs())
        if not idxs:
            continue
        px = np.array([image.points2D[i].xy for i in idxs], float)
        hidden = masks_mod.hidden_by_mask(chunk, cam, px)
        drop.update(int(image.points2D[i].point3D_id) for i, h in zip(idxs, hidden) if h)
    for pid in drop:
        if rec.exists_point3D(pid):
            rec.delete_point3D(pid)
    return len(drop)


ADAPTIVE_MIN_GAIN = 0.01  # the wider lens model is kept when the reprojection error drops by this share at least
ADAPTIVE_ITERATIONS = 50


def _sane_camera(cam) -> bool:
    """Intrinsics within physical bounds: the two focal lengths within 2 % of each other, the
    principal point within 5 % of the centre, tangential distortion below 0.01, radial below 1."""
    p = [float(v) for v in cam.params]
    name = cam.model.name
    if name not in ("OPENCV", "OPENCV_FISHEYE", "PINHOLE", "FULL_OPENCV"):
        return True
    w, h = float(cam.width), float(cam.height)
    fx, fy, cx, cy = p[:4]
    if fx <= 0 or fy <= 0 or abs(fx / fy - 1.0) > 0.02:
        return False
    if abs(cx - w / 2) > 0.05 * w or abs(cy - h / 2) > 0.05 * h:
        return False
    if name in ("OPENCV", "OPENCV_FISHEYE", "FULL_OPENCV") and (abs(p[4]) > 1.0 or abs(p[5]) > 1.0):
        return False
    if name in ("OPENCV", "FULL_OPENCV") and (abs(p[6]) > 0.01 or abs(p[7]) > 0.01):
        return False
    return True


def adaptive_camera_fit(chunk: Chunk, rec, fixed_cameras=()) -> tuple:
    """Metashape's *adaptive camera model fitting*, done our way: the parameters of the lens that
    only a sound block can bear - the principal point, the tangential distortion, two focal
    lengths - are refined on a copy of the reconstruction and kept only when they prove
    reliable: the mean reprojection error drops by :data:`ADAPTIVE_MIN_GAIN` at least and every
    camera stays within physical bounds (:func:`_sane_camera`). Returns ``(reconstruction,
    report)``: the copy when kept, ``rec`` itself otherwise."""
    import pycolmap

    rec.update_point_3d_errors()
    before = float(rec.compute_mean_reprojection_error())
    trial = pycolmap.Reconstruction(rec)
    widened = 0
    for cid, cam in trial.cameras.items():
        if cid in fixed_cameras:
            continue
        p = [float(v) for v in cam.params]
        if cam.model.name == "RADIAL":
            cam.model, cam.params = pycolmap.CameraModelId.OPENCV, [p[0], p[0], p[1], p[2], p[3], p[4], 0.0, 0.0]
        elif cam.model.name == "SIMPLE_PINHOLE":
            cam.model, cam.params = pycolmap.CameraModelId.PINHOLE, [p[0], p[0], p[1], p[2]]
        elif cam.model.name == "RADIAL_FISHEYE":
            cam.model, cam.params = pycolmap.CameraModelId.OPENCV_FISHEYE, [p[0], p[0], p[1], p[2], p[3], p[4], 0.0, 0.0]
        elif cam.model.name not in ("OPENCV", "PINHOLE", "OPENCV_FISHEYE", "FULL_OPENCV"):
            continue
        widened += 1
    if not widened:
        return rec, {"kept": False, "before_px": before, "after_px": before, "why": "no camera to widen"}
    opts = pycolmap.BundleAdjustmentOptions()
    opts.refine_focal_length = True
    opts.refine_principal_point = True
    opts.refine_extra_params = True
    _adjust(trial, _at_most(opts, ADAPTIVE_ITERATIONS), fixed_cameras=fixed_cameras)
    trial.update_point_3d_errors()
    after = float(trial.compute_mean_reprojection_error())
    sane = all(_sane_camera(c) for cid, c in trial.cameras.items() if cid not in fixed_cameras)
    kept = bool(sane and np.isfinite(after) and after <= before * (1.0 - ADAPTIVE_MIN_GAIN))
    report = {"kept": kept, "before_px": before, "after_px": after, "sane": bool(sane)}
    log.info("adaptive camera model fitting: %.3f -> %.3f px, %s", before, after, "kept" if kept else "not kept")
    return (trial if kept else rec), report


def _continuation_model(model_dir: Path, db_path: Path, out: Path) -> Path:
    """A copy of the model with every camera in the model of the database, for the alignment to
    continue from it (the model is kept in the models of the sensors, OPENCV; the database has the
    cameras COLMAP matched the photos with, RADIAL for square pixels: COLMAP wants them equal)."""
    import pycolmap

    rec = pycolmap.Reconstruction(str(model_dir))
    db = pycolmap.Database.open(str(db_path))
    try:
        wanted = {int(c.camera_id): c.model.name for c in db.read_all_cameras()}
    finally:
        db.close()
    back = {("OPENCV", "RADIAL"): lambda p: [(p[0] + p[1]) / 2, p[2], p[3], p[4], p[5]],
            ("PINHOLE", "SIMPLE_PINHOLE"): lambda p: [(p[0] + p[1]) / 2, p[2], p[3]],
            ("OPENCV_FISHEYE", "RADIAL_FISHEYE"): lambda p: [(p[0] + p[1]) / 2, p[2], p[3], p[4], p[5]]}
    for cid, cam in rec.cameras.items():
        want = wanted.get(cid)
        if want is None or want == cam.model.name:
            continue
        convert = back.get((cam.model.name, want))
        if convert is None:
            raise RuntimeError(f"camera {cid}: a {cam.model.name} model cannot continue as {want}")
        cam.model, cam.params = getattr(pycolmap.CameraModelId, want), convert([float(v) for v in cam.params])
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    rec.write(str(out))
    return out


def auto_mapper(chunk: Chunk, photos: int, fixed: bool = False, rigs: bool = False) -> str:
    """The mapper ``auto`` picks: global (all at once) from ``GLOBAL_FROM`` photos of a survey from the
    air - their GPS spread over the site (:func:`engine.dense.aerial_survey`), judged on the enabled
    photos whether aligned or not, since the choice comes before the alignment and on a fresh one
    nothing is aligned yet - without rigs or calibrations held fixed; incremental otherwise. On a room
    photographed from a few stations (four views each) the global one failed 1.5 % of the runs, 24 %
    with the stations 5 cm apart, and all the cameras were placed, so nothing noticed; the incremental
    one failed 0 of 300."""
    from .dense import aerial_survey

    return ("global" if photos >= GLOBAL_FROM and not fixed and not rigs and aerial_survey(chunk, aligned=False)
            else "incremental")


def align_cameras(chunk: Chunk, progress: Progress | None = None, mapper: str = "auto", reset: bool = True,
                  use_gps: bool | None = None, adaptive_fitting: bool = False, tiepoint_limit: int | None = None,
                  ba_global_ratio: float | None = None, ba_global_refinements: int | None = None,
                  engine: str = "classic") -> int:
    """Align the photos (see :func:`_align_cameras`; ``engine="native"``: the native global mapper, the classic chain
    behind it). Photos whose sensor has a guessed focal length
    (:attr:`Sensor.focal_guessed`: the photos say none) that the alignment leaves out are aligned
    again from other focal lengths (:data:`GUESSED_FOCAL_STARTS`); the alignment that places the
    most photos is kept and ``chunk.meta["sfm"]["focal_guess"]`` says what was tried.

    The seconds of the step, every attempt included, and those of each stage COLMAP announces (the
    global mapper's: ``rotation_averaging``, ``global_positioning``, ...) are kept in
    ``chunk.meta["timings"]["align_cameras"]`` (:mod:`.timing`), also when the alignment fails or is
    cancelled: then with the name of the type of the error under ``failed`` (never its text). With the native mapper
    its stages are there under COLMAP's names (``view_graph``, ``rotation_averaging``, ``track_establishment``,
    ``global_positioning``, ``bundle_adjustment``) and ``write``. The native mapper runs at each start of the focal
    lengths that are tried."""
    progress = as_progress(progress)
    stages, started = timing.Stages(), time.perf_counter()  # the step, and the stages COLMAP announces
    failed = None  # the type of the error that stops the step, if one does
    try:
        kwargs = dict(mapper=mapper, reset=reset, use_gps=use_gps, adaptive_fitting=adaptive_fitting,
                      tiepoint_limit=tiepoint_limit, ba_global_ratio=ba_global_ratio,
                      ba_global_refinements=ba_global_refinements, stages=stages, engine=engine)
        guessed = {k: s.focal_px for k, s in chunk.sensors.items() if s.focal_guessed}
        if not guessed or not reset:
            n = _align_cameras(chunk, progress=progress, **kwargs)
            chunk.meta["sfm"].pop("focal_guess", None)
            return n
        saved = {k: (s.model, list(s.params)) for k, s in chunk.sensors.items() if k in guessed}
        total = len((chunk.meta.get("sfm") or {}).get("names") or {})
        db_path = _sfm_dir(chunk) / "database.db"

        def attempt(factor: float) -> int:
            for k, (model, params) in saved.items():  # every attempt starts from the sensors as they were
                s = chunk.sensors[k]
                s.model, s.params, s.focal_source = model, list(params), "guess"
            _set_db_focals(db_path, chunk, {k: f * factor for k, f in guessed.items()})
            try:
                return _align_cameras(chunk, progress=progress, **kwargs)
            except RuntimeError as exc:
                if "no reconstruction" not in str(exc):
                    raise
                return 0

        tried = [(1.0, attempt(1.0))]
        try:
            for factor in GUESSED_FOCAL_STARTS:
                if max(n for _, n in tried) >= GUESSED_FOCAL_ENOUGH * total:
                    break
                progress(0.0, f"Only {max(n for _, n in tried)} of {total} photos aligned with the guessed focal length: "
                              f"again from {factor:g} times it")
                tried.append((factor, attempt(factor)))
            best = max(tried, key=lambda t: t[1])  # the first of the best: the guess when nothing places more
            if best[0] != tried[-1][0]:
                attempt(best[0])
        finally:
            _set_db_focals(db_path, chunk, guessed)  # the database keeps the guess: aligning again tries the same
        chunk.meta["sfm"]["focal_guess"] = {"tried": [{"factor": f, "aligned": n} for f, n in tried], "kept": best[0]}
        if best[1] == 0:
            raise RuntimeError("alignment failed: no reconstruction could be initialised")
        return best[1]
    except BaseException as exc:
        failed = type(exc).__name__
        raise
    finally:  # also when the alignment fails or is cancelled: the times measured so far, and the type of the error
        stages.close()
        timing.store(chunk, "align_cameras", time.perf_counter() - started, stages.as_dict(),
                     **({"failed": failed} if failed else {}))


def _align_cameras(chunk: Chunk, progress: Progress | None = None, mapper: str = "auto", reset: bool = True,
                   use_gps: bool | None = None, adaptive_fitting: bool = False, tiepoint_limit: int | None = None,
                   ba_global_ratio: float | None = None, ba_global_refinements: int | None = None, *,
                   stages: timing.Stages | None = None, engine: str = "classic") -> int:
    """Cameras and tie points from the matches of :func:`match_photos`. ``mapper``: ``incremental``
    (one photo after the other, COLMAP), ``global`` (all at once, GLOMAP: much faster with many
    photos), ``hierarchical`` (the photos in overlapping clusters of up to 500, each reconstructed
    one photo after the other on its own core, then merged and adjusted together) or ``auto`` -
    global from ``GLOBAL_FROM`` photos of a survey from the air (their GPS spread over the site:
    :func:`engine.dense.aerial_survey`), incremental for fewer, for objects and close-range scenes (the
    global one failed now and then without noticing on a room photographed from a few stations,
    the incremental one never), for 360-degree rigs and calibrations held fixed, and whenever the
    global one leaves photos out or builds a block whose cameras do not sit on the GPS of the photos
    (:func:`fits_references`) - judged right after global positioning, before the adjustment of the
    block, and again on the adjusted block (:func:`_global_check`; the first verdict is kept in
    ``chunk.meta["sfm"]["global_check"]``).

    ``use_gps`` (None: when the photos have them): the reference positions of the photos, with
    their accuracy, hold the block during the incremental alignment - COLMAP's pose priors,
    :func:`_write_pose_priors` - as Metashape's alignment holds it to the camera references: a
    long chain or a ring of photos no longer drifts. ``adaptive_fitting``: Metashape's adaptive
    camera model fitting (:func:`adaptive_camera_fit`). ``reset`` False, after
    ``match_photos(reset=False)``, keeps the alignment there is and registers the photos added
    since into it (one photo after the other).

    ``tiepoint_limit`` (None: the ``tiepoint_limit`` of :func:`match_photos`, 0 for none): at most
    so many key points per photo go into the incremental and hierarchical mappers, the most matched
    ones (:func:`limit_tie_points`, Metashape's tie point limit). ``ba_global_ratio`` and
    ``ba_global_refinements`` (None: :data:`BA_GLOBAL_RATIO`, :data:`BA_GLOBAL_REFINEMENTS`): the
    incremental mapper adjusts the whole block every time it grows by this ratio of photos or of
    points, with up to so many refinements each; with 1.1 and 5 COLMAP adjusted a block of a
    thousand photos sixty times.

    ``stages`` (:class:`.timing.Stages`, those of the step, :func:`align_cameras`): the stages COLMAP
    announces in its log while a mapper runs are marked there (:func:`.colmap_log.relay`).

    ``engine``: ``classic`` or ``native``. With ``native`` the mapper is the global one, and the native mapper of
    the native core does it (:func:`.native_map.global_mapping`) in place of COLMAP's. A block it refuses
    (:class:`.native_map.NativeMapperRejected`) or any failure of it - not a cancel, not a full disk, which stop the
    step - is kept in ``meta["sfm"]["native_fallback"]`` with one INFO line (the WARNING is the switch's, once the
    record of the engine takes the reason), and the classic chain does the
    alignment with its own rules: the mapper asked (``auto``: :func:`auto_mapper`), the global one judged after its
    positioning and the incremental one when it is refused. A continuation (``reset`` False after
    ``match_photos(reset=False)``) is always the classic incremental mapper's."""
    import errno

    import pycolmap

    from ..core.progress import Cancelled
    from ..markers import gcp

    if engine not in ("classic", "native"):
        raise ValueError(f"unknown engine {engine!r} of the alignment: classic or native")
    progress = as_progress(progress)
    stages = stages if stages is not None else timing.Stages()
    gcp.preflight(chunk, use_gps)  # what would refuse to place the chunk after the alignment, before it
    work = _sfm_dir(chunk)
    db_path = work / "database.db"
    if not db_path.exists():
        raise RuntimeError("run match_photos() before align_cameras()")
    _interrupted_names_back(db_path)  # the names a matching that died in COLMAP left aliased: the mapper goes by them
    info = chunk.meta["sfm"]
    # what a cancel of the native mapper puts back: the record of the alignment as it was before the call
    kept_info = copy.deepcopy(info) if engine == "native" else None
    root = info["image_root"]
    out = work / "mapper"
    chunk._before_product_write("reconstruction")  # a script runs: the model as it was, for Annulla lo script
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    names = {int(k): v for k, v in info.get("names", {}).items()}
    n = len(names)
    fixed = _fixed_camera_ids(chunk, db_path)
    rigs = bool(info.get("rigs"))
    if mapper not in ("auto", "incremental", "global", "hierarchical"):
        raise ValueError(f"unknown mapper {mapper!r}")
    info.pop("native_mapper", None)  # the report and the reason of an earlier native attempt
    info.pop("native_fallback", None)
    model_dir = work / "model"
    continuing = (not reset) and bool(info.get("continued")) and model_dir.exists()
    asked = mapper  # what the classic chain starts from when the native mapper gives up
    native = engine == "native"
    if continuing:
        mapper = "incremental"
        if native:
            from .native_map import CONTINUATION_REASON

            log.info("native mapper: %s", CONTINUATION_REASON)
            info["native_fallback"], native = CONTINUATION_REASON, False
    elif native:
        mapper = "global"
    elif mapper == "auto":
        mapper = auto_mapper(chunk, n, fixed=bool(fixed), rigs=rigs)
    def pose_priors() -> dict | None:
        """The positions of the photos as pose priors in the database, for the classic mappers."""
        written = None
        if use_gps is None or use_gps:
            written = _write_pose_priors(chunk, db_path, names, info.get("gps_priors") if continuing else None)
            if written:
                log.info("pose priors of %d photos (%s, offset %s)", written["count"], written["crs"],
                         written["offset"])
            elif use_gps:
                progress(0.0, "No reference positions of the photos: aligning without them")
        info["gps_priors"] = written
        return written

    # the native mapper takes the positions itself: the database is written only when the classic chain aligns
    priors = None if native else pose_priors()
    recs = {}
    if native:
        from . import native_map
        from .native_match import as_disk_full, disk_full

        info.pop("global_check", None)  # the record of this attempt's check, once the block is positioned
        why = None
        try:
            # inside: a cancel asked before the mapper starts puts the record back as well
            progress(0.0, f"Aligning {n} cameras at once (native global mapper)")
            recs = native_map.global_mapping(chunk, db_path, root, out, n, progress.sub(0.0, 0.8), stages,
                                             tiepoint_limit=tiepoint_limit, use_gps=use_gps)
        except Cancelled:
            info.clear()  # the project as it was: the record of the alignment before the call
            info.update(kept_info)
            raise
        except native_map.NativeMapperRejected as exc:
            why = exc.why
        except Exception as exc:  # noqa: BLE001 - whatever stopped the native mapper: the classic chain aligns
            if disk_full(exc):  # a full disk, whichever layer says so: no engine can go on
                if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
                    raise
                raise as_disk_full(exc) from exc
            why = f"native mapper failed: {exc}"
        except BaseException:  # an interrupt, a panic of the engine (pyo3's PanicException): as a cancel
            info.clear()
            info.update(kept_info)
            raise
        if why:
            log.info("native mapper: %s: the classic alignment takes over", why)  # the WARNING is the switch's
            progress(0.05, "The native mapper gave up: the classic alignment takes over")
            info["native_fallback"] = why
            if isinstance(info.get("native_mapper"), dict):
                info["native_mapper"]["fallback"] = why
            info.pop("global_check", None)  # the verdict on the block given up: the classic chain judges its own
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir(parents=True)
            recs = {}
            mapper = auto_mapper(chunk, n, fixed=bool(fixed), rigs=rigs) if asked == "auto" else asked
            priors = pose_priors()
        else:
            info.pop("global_fallback", None)
            position = (info.get("native_mapper") or {}).get("position") or {}
            info["gps_priors"] = ({"count": position["positions"], "crs": position.get("crs"),
                                   "offset": position.get("offset")} if position.get("positions") else None)
    if mapper == "global" and not recs:
        progress(0.0, f"Aligning {n} cameras at once (global)")
        info.pop("global_check", None)  # the record of this attempt's check, once the block is positioned
        why = None
        try:
            with colmap_log.relay(progress.sub(0.0, 0.8), work, total=n, phases={"stage": (0.0, 1.0)}, stages=stages):
                recs = _global_mapping(chunk, db_path, root, out, n)
        except GlobalBlockRejected as exc:  # judged right after global positioning: no adjustment paid
            why = exc.why
        except Exception as exc:  # pragma: no cover - a block the global solver cannot handle
            progress(0.05, f"Global alignment failed ({exc}): one photo at a time")
        if why is None:  # the final check, on the block the adjustment and the retriangulation left
            why = _global_check(chunk, recs, n, record=False)
        if why:
            log.warning("global alignment %s: aligning one photo at a time", why)
            progress(0.1, f"Global alignment {why}: one photo at a time")
            chunk.meta["sfm"]["global_fallback"] = why
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir(parents=True)
            recs, mapper = {}, "incremental"
        else:
            chunk.meta["sfm"].pop("global_fallback", None)
    if mapper in ("incremental", "hierarchical"):
        opts = seed_mapper(pycolmap.IncrementalPipelineOptions())
        opts.multiple_models = not continuing
        opts.min_model_size = 3
        opts.extract_colors = True
        if fixed:  # faces of 360-degree photos (exact calibration, rig known), sensors held by the user
            opts.constant_cameras = fixed
            opts.ba_refine_sensor_from_rig = False
        if priors:
            opts.use_prior_position = True
            opts.use_robust_loss_on_prior_position = True  # a wrong GPS fix does not pull the block
        ratio = float(os.environ.get("PPG_BA_GLOBAL_RATIO") or ba_global_ratio or BA_GLOBAL_RATIO)
        refinements = int(os.environ.get("PPG_BA_GLOBAL_REFINEMENTS") or ba_global_refinements or BA_GLOBAL_REFINEMENTS)
        opts.ba_global_frames_ratio = ratio
        opts.ba_global_points_ratio = ratio
        opts.ba_global_max_refinements = refinements
        info["ba_schedule"] = {"ratio": ratio, "refinements": refinements}
        # Metashape's tie point limit: the mapper reads a copy of the database with the most
        # matched key points of every photo only (the whole database stays for everything else)
        mapper_db = db_path
        limit = info.get("tiepoint_limit") if tiepoint_limit is None else tiepoint_limit
        info.pop("tie_point_limit", None)
        if limit and not continuing and not rigs:
            stats = limit_tie_points(db_path, work / "database_mapper.db", int(limit), progress.sub(0.0, 0.05))
            if stats.get("pruned"):
                mapper_db = work / "database_mapper.db"
                info["tie_point_limit"] = stats
        progress(0.05, "Aligning cameras" + (" on the GPS of the photos" if priors else "")
                 + (f" (adding {len(info.get('added') or [])} photos)" if continuing else "")
                 + (" in clusters" if mapper == "hierarchical" else ""))
        # COLMAP's log as the progress: the photos placed so far over all of them
        with colmap_log.relay(progress.sub(0.05, 0.8), work, total=n, phases={"register": (0.0, 1.0)},
                              stages=stages):
            if mapper == "hierarchical":
                hopts = seed_mapper(pycolmap.HierarchicalPipelineOptions())  # its threads; the seed is in opts
                hopts.incremental_options = opts
                recs = pycolmap.hierarchical_mapping(str(mapper_db), root, str(out), hopts)
            else:
                start = str(_continuation_model(model_dir, db_path, work / "continue")) if continuing else ""
                recs = pycolmap.incremental_mapping(str(mapper_db), root, str(out), opts, input_path=start)
        shutil.rmtree(work / "continue", ignore_errors=True)
        if mapper_db != db_path:
            for suffix in ("", "-wal", "-shm"):
                Path(str(mapper_db) + suffix).unlink(missing_ok=True)
    if not recs:
        raise RuntimeError("alignment failed: no reconstruction could be initialised")
    info["mapper"] = mapper
    best = max(recs.values(), key=lambda r: r.num_reg_images())
    info["masked_tie_points"] = _drop_masked_tie_points(chunk, best, names) if info.get("apply_masks") == "tiepoints" else 0
    if adaptive_fitting:
        progress(0.85, "Adaptive camera model fitting")
        best, info["adaptive_fitting"] = adaptive_camera_fit(chunk, best, _rec_fixed_cameras(chunk, best))
    else:
        info.pop("adaptive_fitting", None)
    _restore_sensor_models(chunk, best)
    best.update_point_3d_errors()
    info["reprojection_error"] = float(best.compute_mean_reprojection_error())  # px, as optimize_cameras stores it
    shutil.rmtree(model_dir, ignore_errors=True)
    model_dir.mkdir()
    best.write(str(model_dir))
    chunk._set_product("reconstruction", model_dir)
    progress(0.9, f"Aligned {best.num_reg_images()} of {len(chunk.meta['sfm']['names'])} photos")
    n = import_reconstruction(chunk, best)
    progress(1.0, "Alignment finished")
    return n


def _held_names(chunk: Chunk) -> set[str]:
    """COLMAP image names of the photos whose calibration is not refined: faces of 360-degree
    photos (virtual cameras known exactly) and photos of sensors with ``fixed`` calibration."""
    from .panorama import face_names

    names = (chunk.meta.get("sfm") or {}).get("names") or {}
    held = {names[str(c.key)] for c in chunk.cameras
            if str(c.key) in names and getattr(chunk.sensors.get(c.sensor_key), "fixed", False)}
    return face_names(chunk) | held


def _fixed_camera_ids(chunk: Chunk, db_path: Path) -> set[int]:
    """COLMAP cameras whose calibration is held (:func:`_held_names`) in the database ``db_path``."""
    import pycolmap

    wanted = _held_names(chunk)
    if not wanted:
        return set()
    db = pycolmap.Database.open(str(db_path))
    try:
        return {int(im.camera_id) for im in db.read_all_images() if im.name in wanted}
    finally:
        db.close()


def _rec_fixed_cameras(chunk: Chunk, rec) -> set[int]:
    """The cameras of a reconstruction whose calibration is held (:func:`_held_names`)."""
    wanted = _held_names(chunk)
    return {int(im.camera_id) for im in rec.images.values() if im.name in wanted} if wanted else set()


def _adjust(rec, opts, constant_points=(), fixed_cameras=()) -> None:
    """Bundle adjustment of the aligned images of ``rec``: ``constant_points`` held (they also
    fix the gauge when there are three or more), the intrinsics of ``fixed_cameras`` and the
    rigs not refined."""
    import pycolmap

    if not constant_points and not fixed_cameras:
        pycolmap.bundle_adjustment(rec, opts)
        return
    config = pycolmap.BundleAdjustmentConfig()
    for iid, image in rec.images.items():
        if image.has_pose:
            config.add_image(iid)
    for pid in constant_points:
        config.add_constant_point(pid)
    for cid in fixed_cameras:
        config.set_constant_cam_intrinsics(cid)
    if fixed_cameras:
        opts.refine_sensor_from_rig = False
    if not constant_points:
        config.fix_gauge(pycolmap.BundleAdjustmentGauge.THREE_POINTS)
    pycolmap.create_default_bundle_adjuster(opts, config, rec).solve()


def drop_missing_points(rec) -> int:
    """Unlink the observations of 3D points that a model does not hold (the models written
    from imported poses before version 0.5 referred to points seen by a single photo, which
    were not written); returns how many were unlinked."""
    n = 0
    held = np.sort(np.fromiter(rec.point3D_ids(), np.int64))
    for iid in list(rec.images):
        image = rec.images[iid]
        idxs = image.get_observation_point2D_idxs()  # the features with a point, and (same order) their points
        if not idxs:
            continue
        ids = np.fromiter((p.point3D_id for p in image.get_observation_points2D()), np.int64, len(idxs))
        for k in np.flatnonzero(~np.isin(ids, held, assume_unique=False)):
            image.reset_point3D_for_point2D(idxs[k])
            n += 1
    return n


def repair_reconstruction(chunk: Chunk) -> int:
    """:func:`drop_missing_points` on the chunk's model, rewritten when something changed."""
    p = chunk.product_path("reconstruction")
    if p is None or not p.exists():
        return 0
    rec = load_reconstruction(chunk)
    n = drop_missing_points(rec)
    if n:
        chunk._before_product_write("reconstruction")
        rec.write(str(p))
        log.info("COLMAP model repaired: %d observations of missing points removed", n)
    return n


def load_reconstruction(chunk: Chunk):
    import pycolmap

    p = chunk.product_path("reconstruction")
    if p is None or not p.exists():
        raise RuntimeError("the chunk is not aligned")
    rec = pycolmap.Reconstruction()
    rec.read(str(p))
    return rec


def import_reconstruction(chunk: Chunk, rec) -> int:
    """Copy poses, intrinsics and tie points of a pycolmap reconstruction into the chunk."""
    names = {v: int(k) for k, v in chunk.meta["sfm"]["names"].items()}
    for c in chunk.cameras:
        c.transform = None
    n = 0
    for image in rec.images.values():
        if not image.has_pose:
            continue
        key = names.get(image.name)
        if key is None:
            continue
        cam = chunk.camera(key)
        cfw = np.eye(4)
        cfw[:3, :] = image.cam_from_world().matrix()
        cam.transform = np.linalg.inv(cfw)
        sensor = chunk.sensors[cam.sensor_key]
        rc = rec.cameras[image.camera_id]
        sensor.model = rc.model.name
        sensor.params = [float(p) for p in rc.params]
        if sensor.focal_source == "guess":
            sensor.focal_source = "aligned"  # estimated by the alignment: no longer a guess
        n += 1
    if rec.num_points3D():
        pts = rec.points3D
        xyz = np.array([p.xyz for p in pts.values()])
        rgb = np.array([p.color for p in pts.values()], dtype=np.uint8)
        track = np.array([p.track.length() for p in pts.values()], dtype=np.float32)
        tp = PointCloud(xyz, rgb)
        tp.confidence = track
        chunk.tie_points = tp
    return n


def _g(v) -> str:
    return format(float(v), ".17g")


def write_reconstruction_from_chunk(chunk: Chunk, max_points: int = 60000, max_obs_per_image: int = 4000,
                                    points: PointCloud | None = None) -> Path:
    """COLMAP model of a chunk whose poses come from elsewhere (Metashape, Photo3D, merged
    chunks...): cameras from the sensors, images with the camera poses, and the tie points
    (or ``points``, internal coordinates) as 3D points observed by every camera that sees
    them inside its frame (visibility by projection). Lets the dense step run without
    aligning again. Returns the model folder."""
    import pycolmap

    root, names = image_root_and_names(chunk)
    chunk.meta.setdefault("sfm", {})["image_root"] = str(root)
    chunk.meta["sfm"]["names"] = {str(k): v for k, v in names.items()}
    out = _sfm_dir(chunk) / "model"
    chunk._before_product_write("reconstruction")
    shutil.rmtree(out, ignore_errors=True)
    txt = out.parent / "model_txt"
    shutil.rmtree(txt, ignore_errors=True)
    txt.mkdir(parents=True)
    cams = [c for c in chunk.cameras if c.aligned and c.key in names]
    if not cams:
        raise RuntimeError("no aligned camera to write")
    # COLMAP's reader of images.txt stops a name at the first blank: such a photo goes in under an alias and
    # gets its name back through the API before the model is written (the binary model holds names whole)
    prefix = _free_prefix(names.values(), "ppg_image_")
    renamed = {img_id: names[c.key] for img_id, c in enumerate(cams, 1) if not _plain_name(names[c.key])}
    sensor_ids = {}
    with open(txt / "cameras.txt", "w") as f:
        for i, key in enumerate(sorted({c.sensor_key for c in cams}), 1):
            s = chunk.sensors[key]
            sensor_ids[key] = i
            f.write(f"{i} {s.model} {int(s.width)} {int(s.height)} " + " ".join(_g(v) for v in s.params) + "\n")
    cloud = chunk.tie_points if points is None else points
    pts = cloud.xyz if cloud is not None else np.zeros((0, 3))
    rgb = cloud.rgb if cloud is not None and cloud.rgb is not None else None
    if len(pts) > max_points:
        idx = np.random.default_rng(0).choice(len(pts), max_points, replace=False)
        pts = pts[idx]
        rgb = rgb[idx] if rgb is not None else None
    seen = []  # per camera: (indices of the visible points, their pixels)
    for img_id, c in enumerate(cams, 1):
        s = chunk.sensors[c.sensor_key]
        if not len(pts):
            seen.append((np.zeros(0, int), np.zeros((0, 2))))
            continue
        px, depth = c.project(s, pts)
        ok = np.nonzero((depth > 0) & (px[:, 0] >= 0) & (px[:, 1] >= 0) & (px[:, 0] < s.width) & (px[:, 1] < s.height))[0]
        if len(ok) > max_obs_per_image:
            ok = np.sort(np.random.default_rng(img_id).choice(ok, max_obs_per_image, replace=False))
        seen.append((ok, px[ok]))
    # a 3D point needs two observations: the photos refer only to points that are written
    views = np.bincount(np.concatenate([ok for ok, _ in seen]), minlength=len(pts)) if len(pts) else np.zeros(0, int)
    tracks: dict[int, list[tuple[int, int]]] = {}
    image_lines = []
    for img_id, (c, (ok, uv)) in enumerate(zip(cams, seen), 1):
        cfw = np.linalg.inv(c.transform)
        obs = []
        for pid, (x, y) in zip(ok, uv):
            if views[pid] < 2:
                continue
            tracks.setdefault(int(pid) + 1, []).append((img_id, len(obs)))
            obs.append((x, y, int(pid) + 1))
        q = pycolmap.Rotation3d(cfw[:3, :3]).quat  # x, y, z, w
        t = cfw[:3, 3]
        name = f"{prefix}{img_id}" if img_id in renamed else names[c.key]
        image_lines.append(f"{img_id} " + " ".join(_g(v) for v in (q[3], q[0], q[1], q[2], t[0], t[1], t[2]))
                           + f" {sensor_ids[c.sensor_key]} {name}\n"
                           + " ".join(f"{_g(x)} {_g(y)} {p}" for x, y, p in obs) + "\n")
    with open(txt / "images.txt", "w") as f:
        f.writelines(image_lines)
    with open(txt / "points3D.txt", "w") as f:
        for pid, tr in tracks.items():
            x, y, z = pts[pid - 1]
            r, g, b = (rgb[pid - 1] if rgb is not None else (128, 128, 128))
            f.write(f"{pid} {_g(x)} {_g(y)} {_g(z)} {int(r)} {int(g)} {int(b)} 0.5 " + " ".join(f"{i} {j}" for i, j in tr) + "\n")
    rec = pycolmap.Reconstruction()
    rec.read_text(str(txt))
    for image in rec.images.values():  # the photos written under an alias: their names, whole
        if image.image_id in renamed:
            image.name = renamed[image.image_id]
    out.mkdir(parents=True)
    rec.write(str(out))
    chunk._set_product("reconstruction", out)
    return out


def _square_pixels(chunk: Chunk, rec) -> None:
    """Cameras of a reconstruction with one focal length for the adjustment (see
    :func:`mapping_camera`): fx and fy left free drift apart on some blocks."""
    import pycolmap

    names = {v: int(k) for k, v in chunk.meta["sfm"]["names"].items()}
    done = set()
    for image in rec.images.values():
        key = names.get(image.name)
        if key is None or image.camera_id in done:
            continue
        done.add(image.camera_id)
        cam = rec.cameras[image.camera_id]

        class _S:  # the camera as a sensor for mapping_camera
            model, params = cam.model.name, list(cam.params)

        model, params = mapping_camera(_S)
        if model != cam.model.name:
            cam.model = getattr(pycolmap.CameraModelId, model)
            cam.params = params


MARKER_PIXEL_ACCURACY = 0.5  # px: how well a marker is measured in a photo (Metashape's default)


def _fixed_points(chunk: Chunk, rec, copies: int, points) -> tuple[list[int], set[int]]:
    """Markers as fixed 3D points of the reconstruction at the given positions (internal frame),
    observed where they were measured in the photos; ``points`` is a list of (marker, position).
    Each is added ``copies`` times: a marker measurement weighs that many tie point observations.
    Returns the point ids and the keys of the markers added (two photos or more)."""
    import pycolmap

    names = chunk.meta["sfm"]["names"]
    by_name = {img.name: iid for iid, img in rec.images.items() if img.has_pose}
    pids, added = [], set()
    for m, X in points:
        obs = []
        for cam_key, proj in m.projections.items():
            iid = by_name.get(names.get(str(cam_key), ""))
            if iid is not None and proj.measured:  # estimates from the model are not observations
                obs.append((iid, proj.x, proj.y))
        if len(obs) < 2:
            continue
        added.add(m.key)
        for _ in range(copies):
            track = pycolmap.Track()
            for iid, x, y in obs:  # marker projections are in COLMAP's pixel convention
                pts = rec.images[iid].points2D
                pts.append(pycolmap.Point2D(np.array([x, y], float)))
                track.add_element(iid, len(pts) - 1)
            pids.append(rec.add_point3D(np.asarray(X, float), track, np.array([255, 0, 0], np.uint8)))
    return pids, added


STEP_RESIDUAL_PX = 15.0  # continuation of the fixed markers: each step starts within this reprojection error
MAX_STEPS = 40
STEP_ITERATIONS = 12  # adjustment iterations of the intermediate steps (the last step gets them all)
SUBSET_OBSERVATIONS = 2_500_000  # the continuation runs on the longest tracks up to this many observations
FREE_PASS_ITERATIONS = 20  # the free adjustment before the control points: the block is already adjusted
FINAL_PASS_ITERATIONS = 30  # the adjustment of all the tie points after the continuation on the subset
STALE_POINT_PX = 16.0  # points off by more than this (mean) after the re-triangulation are dropped


def _at_most(opts, iterations: int):
    """A copy of the adjustment options with at most ``iterations`` solver iterations."""
    import copy

    out = copy.deepcopy(opts)
    out.ceres.solver_options.max_num_iterations = min(iterations, opts.ceres.solver_options.max_num_iterations)
    return out


def _point_residuals_px(rec, pids) -> np.ndarray:
    """Reprojection residuals (px) of all the observations of the given points of ``rec``;
    infinite behind a camera."""
    out = []
    for pid in pids:
        p = rec.points3D[pid]
        for el in p.track.elements:
            image = rec.images[el.image_id]
            xc = image.cam_from_world() * p.xyz
            if xc[2] <= 0:
                out.append(np.inf)
                continue
            proj = np.asarray(rec.cameras[image.camera_id].img_from_cam(xc[None, :]))[0]
            out.append(float(np.linalg.norm(proj - image.points2D[el.point2D_idx].xy)))
    return np.array(out, float)


def _adjust_towards(rec, opts, pids, copies, starts, fixed_cameras=(), progress=None) -> int:
    """Bundle adjustment with the markers as fixed points reached by continuation: the fixed points
    (``pids``, ``copies`` per marker, at their references) are moved in steps from where the block
    sees them (``starts``, one per marker; None = the reference) to their references, with an
    adjustment at each step, so that no step starts far from its solution. A single adjustment
    with the points fixed far from where the block sees them (metres at close range: hundreds of
    pixels) diverges, the calibration running away (Tell Tuqan). Returns the number of steps."""
    refs = np.array([rec.points3D[pid].xyz for pid in pids[::copies]])
    starts = np.array([refs[i] if s is None else np.asarray(s, float) for i, s in enumerate(starts)])
    px = _point_residuals_px(rec, pids[::copies])
    median = float(np.median(px)) if len(px) else 0.0
    steps = MAX_STEPS if not np.isfinite(median) else int(np.clip(np.ceil(median / STEP_RESIDUAL_PX), 1, MAX_STEPS))
    for k in range(1, steps + 1):
        f = k / steps
        for i, pid in enumerate(pids):
            rec.points3D[pid].xyz = starts[i // copies] + f * (refs[i // copies] - starts[i // copies])
        step_opts = opts if k == steps else _at_most(opts, STEP_ITERATIONS)
        _adjust(rec, step_opts, constant_points=pids, fixed_cameras=fixed_cameras)
        if progress is not None:
            progress(k / steps, f"Adjustment on the control points, step {k} of {steps}")
    return steps


def _subset(rec, keep_pids, max_observations: int):
    """A copy of ``rec`` with the points of the longest tracks (and ``keep_pids``) up to about
    ``max_observations`` observations: the continuation runs on it in a fraction of the time.
    Every photo keeps its share of points first (its longest tracks), so that no pose is left
    loose: the longest tracks alone crowd where the photos overlap most."""
    import copy

    lengths = {pid: p.track.length() for pid, p in rec.points3D.items()}
    sub = copy.deepcopy(rec)
    kept = set(keep_pids)
    images = [im for im in rec.images.values() if im.has_pose]
    quota = max(100, max_observations // (2 * max(1, len(images))))
    for image in images:
        ids = [p.point3D_id for p in image.points2D if p.has_point3D() and p.point3D_id in lengths]
        ids.sort(key=lambda pid: -lengths[pid])
        kept.update(ids[:quota])
    budget = max_observations - sum(lengths[pid] for pid in kept)
    for pid in sorted(lengths, key=lengths.get, reverse=True):
        if budget <= 0:
            break
        if pid not in kept and lengths[pid] <= budget:
            kept.add(pid)
            budget -= lengths[pid]
    for pid in lengths:
        if pid not in kept:
            sub.delete_point3D(pid)
    return sub


def _transfer_poses(src, dst) -> None:
    """The poses and the intrinsics of ``src`` into ``dst`` (the same frames and cameras)."""
    for fid, frame in src.frames.items():
        if frame.has_pose:
            dst.frames[fid].rig_from_world = frame.rig_from_world
    for cid, cam in src.cameras.items():
        dst.cameras[cid].params = cam.params


def _retriangulate(rec, skip=(), batch: int = 2_000_000) -> int:
    """Every point of ``rec`` (but ``skip``) triangulated again from its observations with the
    current poses and intrinsics (least squares of the rays, all at once): after the cameras have
    moved, the points would start an adjustment hundreds of pixels off and it would not converge.
    Points whose rays do not meet keep their position. Returns the number of points moved."""
    skip = set(skip)
    pids = np.array([pid for pid in rec.points3D.keys() if pid not in skip], dtype=np.int64)
    if len(pids) == 0:
        return 0
    lookup = np.full(int(pids.max()) + 1, -1, dtype=np.int64)
    lookup[pids] = np.arange(len(pids))
    n = len(pids)
    A = np.zeros((n, 3, 3))
    b = np.zeros((n, 3))
    count = np.zeros(n, dtype=np.int64)
    pending: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    size = 0

    def flush():
        nonlocal pending, size
        if not pending:
            return
        ids = np.concatenate([p[0] for p in pending])
        P = np.concatenate([p[1] for p in pending])
        Pc = np.concatenate([p[2] for p in pending])
        for i in range(3):
            for j in range(3):
                A[:, i, j] += np.bincount(ids, weights=P[:, i, j], minlength=n)
            b[:, i] += np.bincount(ids, weights=Pc[:, i], minlength=n)
        count[:] += np.bincount(ids, minlength=n)
        pending, size = [], 0

    for image in rec.images.values():
        if not image.has_pose:
            continue
        obs = [(p.point3D_id, p.xy) for p in image.points2D if p.has_point3D()]
        if not obs:
            continue
        ids = np.array([o[0] for o in obs], dtype=np.int64)
        ids = np.where(ids < len(lookup), lookup[np.minimum(ids, len(lookup) - 1)], -1)
        sel = ids >= 0
        if not sel.any():
            continue
        xy = np.array([o[1] for o in obs], float)[sel]
        ids = ids[sel]
        norm = np.asarray(rec.cameras[image.camera_id].cam_from_img(xy), float)
        d = np.column_stack([norm, np.ones(len(norm))])
        u = d @ image.cam_from_world().rotation.matrix()  # directions in the world (R^T d, as rows)
        u /= np.linalg.norm(u, axis=1, keepdims=True)
        P = np.eye(3)[None] - u[:, :, None] * u[:, None, :]
        c = np.asarray(image.projection_center(), float)
        pending.append((ids, P, P @ c))
        size += len(ids)
        if size >= batch:
            flush()
    flush()
    det = np.linalg.det(A)
    scale = np.trace(A, axis1=1, axis2=2) ** 3 / 27.0
    valid = (count >= 2) & (det > 1e-5 * np.maximum(scale, 1e-300))  # rays at least a tenth of a degree apart
    if not valid.any():
        return 0
    X = np.linalg.solve(A[valid], b[valid][:, :, None])[:, :, 0]
    good = np.isfinite(X).all(axis=1)
    moved = 0
    for pid, x, ok in zip(pids[valid], X, good):
        if ok:
            rec.points3D[int(pid)].xyz = x
            moved += 1
    return moved


def _drop_stale_points(rec, max_px: float, skip=()) -> int:
    """Points whose stored mean reprojection error (``update_point_3d_errors`` first) is above
    ``max_px`` deleted, but ``skip``; returns how many."""
    skip = set(skip)
    bad = [pid for pid, p in rec.points3D.items() if p.error > max_px and pid not in skip]
    for pid in bad:
        rec.delete_point3D(pid)
    return len(bad)


def _control_markers(chunk: Chunk) -> dict:
    """Markers with an enabled reference (not check points, not orientation markers set aside) -> their reference
    in the internal frame."""
    from ..markers import gcp

    return {m.key: chunk.to_internal(np.asarray([m.reference.location], float))[0]
            for m in gcp.control_markers(chunk)}


def _control_points(chunk: Chunk, rec, copies: int) -> list[int]:
    """Markers with an enabled reference (not check points) as fixed 3D points of the
    reconstruction at their reference coordinates, observed where they were measured in the
    photos (see :func:`_fixed_points`)."""
    fixed = _control_markers(chunk)
    return _fixed_points(chunk, rec, copies, [(chunk.marker_by_key(k), X) for k, X in fixed.items()])[0]


def marker_precision(chunk: Chunk, marker) -> float | None:
    """Precision of a triangulated marker (internal units): the accuracy of its measurements in
    the photos (:data:`MARKER_PIXEL_ACCURACY`) carried to its distance from each camera and
    combined over the photos that see it; None when it is not placed."""
    if marker.position is None:
        return None
    inv = 0.0
    for cam_key in marker.projections:
        try:
            cam = chunk.camera(cam_key)
        except KeyError:
            continue
        sensor = chunk.sensors.get(cam.sensor_key)
        if cam.transform is None or sensor is None or not sensor.params:
            continue
        depth = float((marker.position - cam.transform[:3, 3]) @ cam.transform[:3, 2])
        if depth > 0:
            inv += (float(sensor.params[0]) / (MARKER_PIXEL_ACCURACY * depth)) ** 2
    return 1.0 / np.sqrt(inv) if inv > 0 else None


def bar_anchors(chunk: Chunk, bars, fixed: dict | None = None) -> dict:
    """Positions (internal frame) of the markers at the ends of control scale bars that give the
    bars their lengths, each marker moved as little as its precision allows: least squares of
    ``scale * length - distance`` (weighted by ``1 / accuracy**2``) and of the shifts (weighted by
    :func:`marker_precision`). Markers in ``fixed`` (control points: key -> internal position)
    stay where they are. Returns {marker key: position}."""
    from scipy.optimize import least_squares

    fixed = dict(fixed or {})
    s = float(chunk.scale)
    usable = [sb for sb in bars
              if all(chunk.marker_by_key(k).position is not None or k in fixed for k in (sb.marker_a, sb.marker_b))]
    keys = sorted({k for sb in usable for k in (sb.marker_a, sb.marker_b)} - set(fixed))
    if not usable or not keys:
        return {}
    start = {k: np.asarray(chunk.marker_by_key(k).position, float) for k in keys}
    sigma = {k: marker_precision(chunk, chunk.marker_by_key(k)) for k in keys}
    known = [v for v in sigma.values() if v]
    for k in keys:  # a marker without photos to judge it by: as the others
        sigma[k] = sigma[k] or (float(np.median(known)) if known else 1e-3 / s)
    idx = {k: i for i, k in enumerate(keys)}

    def pos(x, k):
        return fixed[k] if k in fixed else x[3 * idx[k]:3 * idx[k] + 3]

    def residuals(x):
        r = [(s * np.linalg.norm(pos(x, sb.marker_a) - pos(x, sb.marker_b)) - sb.distance) / max(sb.accuracy, 1e-6)
             for sb in usable]
        for k in keys:
            r.extend((x[3 * idx[k]:3 * idx[k] + 3] - start[k]) / sigma[k])
        return np.asarray(r)

    x0 = np.concatenate([start[k] for k in keys])
    x = least_squares(residuals, x0, x_scale=np.repeat([sigma[k] for k in keys], 3)).x
    return {k: x[3 * idx[k]:3 * idx[k] + 3] for k in keys}


def _marker_report(chunk: Chunk) -> dict:
    """RMSE of the control and check points and of the control and check scale bars (None: none)."""
    from ..markers import gcp

    out = {}
    rows = gcp.marker_errors(chunk)
    bar_rows = [r for r in gcp.scalebar_errors(chunk) if r["enabled"]]
    for kind in ("control", "check"):
        e = [r["error"] for r in rows if r["type"] == kind and r["error"] is not None]
        out[kind] = float(np.sqrt(np.mean(np.square(e)))) if e else None
        e = [r["error"] for r in bar_rows if r["type"] == kind and r["error"] is not None]
        out[f"scalebar_{kind}"] = float(np.sqrt(np.mean(np.square(e)))) if e else None
    return out


# the formulations of optimize_cameras ("engine"): COLMAP's adjustment with the control points fixed in steps, or our
# own (engine/bundle.py) with everything weighted by its accuracy; "auto" is the choice of the program
OPTIMIZE_ENGINES = ("auto", "colmap", "ppg")
# what "auto" runs: COLMAP's formulation until measurements say otherwise (native engine design 7.4: on the large set
# only the steps reached the targets, one adjustment from metres away diverged; to be decided in milestone 3). The
# native solver is already the default under "ppg" (bundle.NATIVE_BY_DEFAULT)
OPTIMIZE_AUTO_ENGINE = "colmap"
GNSS_MODES = ("auto", "off", "plain", "bias")  # the GNSS positions of the photos in optimize_cameras
GNSS_PRIOR_MAX_M = 0.5  # m: positions this accurate (mean horizontal accuracy: fix, float, PPK) hold the block
GNSS_PRIOR_SPREAD = 50.0  # the positions must spread across the block this many times their accuracy
BEND_FACTOR = 3.0  # an optimisation that leaves the cameras farther from their accurate positions than this
BEND_MARGIN_M = 0.3  # many times the offsets before, and this much more, is undone
# why optimize_cameras kept the focal length of the alignment: report["focal_held"] (None when it was refined)
FOCAL_HELD_BY_POSITIONS = "the camera positions hold the block"
FOCAL_HELD_NO_REFERENCES = "no references: the focal length cannot be told from the depth"
FOCAL_HELD_UNDETERMINED = "the block does not determine the focal length"  # _calibration_check, or its guard
# why that check asked nothing of the core though it was wanted (report["intrinsics"]["reason"]): the optimisation
# refines no intrinsic at all (every calibration is fixed)
NOTHING_TO_JUDGE = "no intrinsic is refined"
# a focal length the block does not determine is not held where a free alignment left it: an alignment that
# refines it on such a block leaves it anywhere along the valley it shares with the height of the cameras (a ring
# flown once: 750 to 3900 px for a lens of 1000). It is held between that estimate and the lens prior - the focal
# length the photos state, kept with the sensor apart from its parameters (lens_prior) -, each weighed by the
# inverse of its variance (lens_target): the estimate has the marginal sd the check of the calibrations gave it,
# the prior LENS_PRIOR_SD of its value - the focal lengths of the EXIF are rounded, crop factors vary. A block
# that hardly knows its focal length ends at the prior, one that nearly determines it stays near its estimate.
# The focal length is walked there in steps of LENS_PRIOR_STEP of its value at most, the block adjusted again at
# each with its calibration held (_to_lens_prior, LENS_PRIOR_ITERATIONS iterations a step). A block whose mean
# reprojection error then ends above LENS_PRIOR_WORSE times the one it started with (and LENS_PRIOR_SLACK_PX
# more) does not follow: it is left as it was. A focal length within LENS_PRIOR_TOLERANCE of its target,
# relative, is at it
LENS_PRIOR_SD = 0.02
LENS_PRIOR_STEP = 0.1
LENS_PRIOR_ITERATIONS = 15
LENS_PRIOR_WORSE = 1.5
LENS_PRIOR_SLACK_PX = 0.1
LENS_PRIOR_TOLERANCE = 1e-9
# along the valley of a block that cannot tell its focal length from the height of its cameras, the other terms of
# a camera go with the focal length to these powers of its ratio - the same lens, pixel for pixel, seen from as
# many times as far: {model: {index of the parameter: power}} for the models of the native core
_VALLEY_POWERS = {"SIMPLE_PINHOLE": {}, "PINHOLE": {}, "SIMPLE_RADIAL": {3: 2}, "RADIAL": {3: 2, 4: 4},
                  "OPENCV": {4: 2, 5: 4, 6: 1, 7: 1},
                  "FULL_OPENCV": {4: 2, 5: 4, 6: 1, 7: 1, 8: 6, 9: 2, 10: 4, 11: 6}}


def accurate_gnss(camera) -> bool:
    """The position of ``camera`` (its enabled reference) is accurate enough to hold the block in the
    optimisation: a mean horizontal accuracy within :data:`GNSS_PRIOR_MAX_M` - an RTK or PPK fix or float, not a
    single position nor the GPS of a drone without RTK (5/5/10 m)."""
    ref = camera.reference
    if not (camera.enabled and ref.enabled and ref.location and ref.accuracy):
        return False
    acc = np.resize(np.asarray(ref.accuracy, float).reshape(-1), 3)
    return bool(np.all(np.isfinite(acc)) and float(np.mean(acc[:2])) <= GNSS_PRIOR_MAX_M)


def _gnss_states(cameras) -> dict:
    """{RTK state: photos} of ``cameras`` (``"fix"``, ``"float"``, ...; ``"none"`` for a position without one)."""
    from collections import Counter

    return dict(Counter((c.meta.get("gnss") or {}).get("status") or "none" for c in cameras))


def _held_positions(chunk: Chunk, cameras) -> tuple[list, dict, str | None]:
    """The cameras among ``cameras`` whose accurate GNSS positions (:func:`accurate_gnss`) can hold the block, and
    those positions in the internal frame: ``(cameras, {key: position}, why not)``. Each position is read in the
    coordinate system of the chunk (one in another system is converted; one that cannot be - a chunk in local
    coordinates and a position in a real system - is left out) and brought into the internal frame by the
    chunk's transform. Three or more are needed, spread across the block (the second axis of their spread at
    least :data:`GNSS_PRIOR_SPREAD` times their accuracy): positions along a single strip cannot tell how the
    block is turned about it, and the adjustment, which first places the block on them, would turn it at random.
    ``why`` is ``"none"`` (no accurate position) or ``"place"`` (they cannot place the block)."""
    from ..core import crs as crs_mod
    from ..markers import gcp

    cams = [c for c in cameras if accurate_gnss(c)]
    if not cams:
        return [], {}, "none"
    if crs_mod.is_geographic(chunk.crs):
        return [], {}, "place"
    world, _crs = gcp.camera_references(chunk, cams, chunk.crs)
    cams = [c for c in cams if c.key in world and np.all(np.isfinite(world[c.key]))]
    if len(cams) < 3:
        return [], {}, "place"
    xyz = np.array([world[c.key] for c in cams], float)
    centred = xyz - xyz.mean(axis=0)
    axes = np.linalg.svd(centred, full_matrices=False)[2]
    across = float(np.ptp(centred @ axes[1]))
    typical = float(np.median([np.mean(np.resize(np.asarray(c.reference.accuracy, float), 3)[:2]) for c in cams]))
    if not across >= GNSS_PRIOR_SPREAD * typical:
        return [], {}, "place"
    internal = chunk.to_internal(xyz)
    return cams, {c.key: internal[n] for n, c in enumerate(cams)}, None


def fixed_points_hold(chunk: Chunk, use_markers: bool = True) -> bool:
    """Fixed points hold the block in :func:`optimize_cameras`: with ``use_markers``, 3 or more control points
    (markers with an enabled reference that are not check points) or 2 or more control scale bars. Then the GNSS
    positions of the photos take no part in it, whatever the engine (GNSS positions and fixed points together in
    COLMAP's pose-prior adjuster diverge). The one rule of the engines, of :func:`gnss_hold` and of the dialog."""
    from ..markers import gcp

    if not use_markers:
        return False
    controls = gcp.control_markers(chunk)
    return len(controls) >= 3 or len(gcp.control_scalebars(chunk)) >= 2


def gnss_hold(chunk: Chunk, use_markers: bool = True) -> dict:
    """What the GNSS positions of the photos do in :func:`optimize_cameras` with ``gnss="auto"`` (either engine):
    ``{"photos", "states", "accurate", "why"}`` - ``photos`` aligned photos hold the block with their positions
    (``states``: {RTK state: photos}); 0 when they do not, and ``why``: ``"none"`` (no aligned photo has an
    accurate position, :func:`accurate_gnss`), ``"markers"`` (fixed points hold it, :func:`fixed_points_hold`),
    ``"rigs"`` (faces of 360-degree photos) or ``"place"`` (the positions cannot place the block: fewer than
    three, along a line, a chunk in local coordinates); ``accurate``: the aligned photos with an accurate
    position."""
    accurate = [c for c in chunk.aligned_cameras if accurate_gnss(c)]
    out = {"photos": 0, "states": _gnss_states(accurate), "accurate": len(accurate), "why": None}
    if not accurate:
        out["why"] = "none"
    elif fixed_points_hold(chunk, use_markers):
        out["why"] = "markers"
    elif (chunk.meta.get("sfm") or {}).get("rigs"):
        out["why"] = "rigs"
    else:
        cams, _positions, out["why"] = _held_positions(chunk, accurate)
        out["photos"] = len(cams)
        out["states"] = _gnss_states(cams) if cams else out["states"]
    return out


def _gnss_priors(chunk: Chunk, rec) -> tuple[list, list]:
    """COLMAP pose priors for the images of ``rec`` whose photos have positions that can hold the block
    (:func:`_held_positions`): the position in the internal frame, its covariance the accuracies squared on the
    axes of the chunk's system carried into the internal frame (the rotation and the scale of
    ``chunk.transform``). Returns ``(priors, cameras)``; none for a reconstruction with rigs."""
    import pycolmap

    if any(len(list(f.image_ids)) > 1 for f in rec.frames.values()):
        return [], []
    names = {v: int(k) for k, v in chunk.meta["sfm"]["names"].items()}
    by_key = {c.key: c for c in chunk.cameras}
    images = {names[im.name]: iid for iid, im in rec.images.items() if im.has_pose and names.get(im.name) in by_key}
    cams, internal, _why = _held_positions(chunk, [by_key[k] for k in images])
    if not cams:
        return [], []
    s = float(chunk.scale)
    rot = np.asarray(chunk.transform, float)[:3, :3] / s
    priors = []
    for cam in cams:
        acc = np.maximum(np.resize(np.asarray(cam.reference.accuracy, float).reshape(-1), 3), 1e-3)
        prior = pycolmap.PosePrior(position=np.asarray(internal[cam.key], float),
                                   position_covariance=rot.T @ np.diag(acc ** 2) @ rot / s ** 2,
                                   coordinate_system=pycolmap.PosePriorCoordinateSystem.CARTESIAN)
        prior.corr_data_id = rec.images[images[cam.key]].data_id
        priors.append(prior)
    return priors, cams


def _adjust_with_priors(rec, opts, priors, fixed_cameras=()):
    """Bundle adjustment of the aligned images of ``rec`` held by the GNSS positions of the photos (COLMAP's
    pose-prior adjuster, ``priors`` from :func:`_gnss_priors`): it places the block on the positions, then adjusts
    tie points and positions together, each position weighted by its covariance. The positions fix the gauge
    and the soft modes of a free adjustment - the dome of a nadir block over flat ground, which the radial
    distortion and the focal length make up for in the photos.

    The focal length found by the alignment is held (the distortion, and the principal point when asked, are
    refined): with the positions holding the cameras, photos taken looking down from one height cannot tell the
    focal length from the distance to the ground - the focal length and every depth scaled together (the radial
    terms with them) leave each photo as it is - and refined it slid along that trade (a synthetic block at 40 m:
    from 1000 to 180 or 6900 px, the cameras on their positions, the ground 33 m above or 234 m below its
    place). The intrinsics of ``fixed_cameras`` are held. Returns the summary of the solve
    (:func:`_solver_outcome`)."""
    import copy

    import pycolmap

    opts = copy.deepcopy(opts)
    opts.refine_focal_length = False
    config = pycolmap.BundleAdjustmentConfig()
    for iid, image in rec.images.items():
        if image.has_pose:
            config.add_image(iid)
    for cid in fixed_cameras:
        config.set_constant_cam_intrinsics(cid)
    if fixed_cameras:
        opts.refine_sensor_from_rig = False
    prior_opts = pycolmap.PosePriorBundleAdjustmentOptions()
    return pycolmap.create_pose_prior_bundle_adjuster(opts, prior_opts, config, priors, rec).solve()


def _solver_outcome(summary, photos: int) -> dict:
    """How the adjustment held by the positions of ``photos`` photos ended (``summary`` of the pose-prior adjuster):
    ``{"termination", "usable"}``, written to the log - its brief report, and a warning when the solution cannot be
    used (Ceres then leaves the parameters as they were: the block stays as the alignment made it). Ending at the
    iteration cap (NO_CONVERGENCE) is usable."""
    termination = summary.termination_type.name
    usable = bool(summary.is_solution_usable())
    log.info("adjustment held by the GNSS positions of %d photos: %s", photos, summary.brief_report())
    if not usable:
        log.warning("the adjustment held by the GNSS positions of %d photos failed (%s): the block is left as the "
                    "alignment made it", photos, termination)
    return {"termination": termination, "usable": usable}


NET_CAMERAS = 5  # the safety net judges a block with at least this many accurate positions


def _gnss_offsets(chunk: Chunk, placed: bool = False, bias: dict | None = None) -> dict:
    """{camera key: distance in metres from its position} of the aligned photos with an accurate GNSS position
    (:func:`accurate_gnss`) in a georeferenced chunk (the positions and the cameras of
    :func:`markers.gcp.camera_reference_errors`). ``placed``: once the cameras are placed on the positions by the
    similarity that fits them best - the shape of the block against the shape of the positions, whatever the
    georeference (control points measured in another height system than the GNSS, a base on a wrong point: the
    whole block moves, nothing bends). ``bias`` ({camera key: vector in the chunk CRS}, :func:`_flight_bias`): the
    bias our adjustment estimated for the flight of each camera, which it adds to the centre before comparing it
    with the position (a measured position = the true one + the bias of its flight). Empty with fewer than
    :data:`NET_CAMERAS`; not a number for a camera that is not one."""
    from ..core import geometry
    from ..markers import gcp

    accurate = {c.key for c in chunk.cameras if accurate_gnss(c)}
    if len(accurate) < NET_CAMERAS:
        return {}
    rows = [(k, e) for k, e in gcp.camera_reference_errors(chunk).items()
            if k in accurate and "estimated" in e and np.all(np.isfinite(e["reference"]))]
    if len(rows) < NET_CAMERAS:
        return {}
    estimated = np.array([e["estimated"] for _k, e in rows], float)
    reference = np.array([e["reference"] for _k, e in rows], float)
    if bias:
        estimated = estimated + np.array([bias.get(k, np.zeros(3)) for k, _e in rows], float)
    if not np.all(np.isfinite(estimated)):
        return {k: float("nan") for k, _e in rows}
    if placed:
        m = geometry.umeyama(estimated, reference, with_scale=True)
        estimated = estimated @ m[:3, :3].T + m[:3, 3]
    return {k: float(d) for (k, _e), d in zip(rows, np.linalg.norm(estimated - reference, axis=1))}


def _flight_bias(chunk: Chunk) -> dict:
    """{camera key: bias of its flight in the chunk CRS} from the report of our adjustment with ``gnss="bias"``
    (``gnss_bias``, one vector per flight of :func:`.bundle.flights`); empty for any other run."""
    per_flight = ((chunk.meta.get("sfm") or {}).get("optimize") or {}).get("gnss_bias") or {}
    if not per_flight:
        return {}
    from .bundle import flights

    return {key: np.asarray(per_flight[str(flight)], float)
            for key, flight in flights(chunk.cameras).items() if str(flight) in per_flight}


def _keep_alignment(chunk: Chunk) -> dict | None:
    """What an optimisation changes, kept to put it back: a copy of the COLMAP model next to it (a copy that
    cannot be finished - a full disk - is removed and the error raised), the georeference, the marker positions,
    the rolling-shutter velocities our adjustment writes into the cameras, the report of the optimisation before
    (``meta["sfm"]["optimize"]``, which the PDF and the tables print as the optimisation step). None without a
    model (the optimisation says so)."""
    import copy

    model = chunk.product_path("reconstruction")
    if model is None or not model.is_dir():
        return None
    kept = model.with_name(model.name + ".before_optimize")
    shutil.rmtree(kept, ignore_errors=True)
    try:
        shutil.copytree(model, kept)
    except BaseException:
        shutil.rmtree(kept, ignore_errors=True)
        raise
    return {"model": kept, "transform": np.array(chunk.transform, float), "crs": chunk.crs,
            # the drawings, the stamps of the products, the marks of a followed frame: put back with the transform
            "meta": copy.deepcopy({k: v for k, v in chunk.meta.items() if k != "sfm"}),
            "markers": {m.key: None if m.position is None else np.array(m.position, float) for m in chunk.markers},
            "rolling_shutter": {c.key: list(c.meta["rolling_shutter"]) for c in chunk.cameras
                                if c.meta.get("rolling_shutter") is not None},
            "report": copy.deepcopy((chunk.meta.get("sfm") or {}).get("optimize")),
            "had_report": "optimize" in (chunk.meta.get("sfm") or {}), "restored": False}


def _put_back(chunk: Chunk, kept: dict) -> float:
    """The alignment kept by :func:`_keep_alignment` back in place: the model on disk, the cameras, the
    calibration and the tie points from it, the georeference, the markers, the rolling-shutter velocities and the
    report of the optimisation before (none when there was none: a run that stopped leaves no report of its own).
    Returns its mean reprojection error."""
    import copy

    model = chunk.product_path("reconstruction")
    bent = model.with_name(model.name + ".bent")
    shutil.rmtree(bent, ignore_errors=True)
    os.replace(model, bent)
    try:
        os.replace(kept["model"], model)
    except OSError:  # never no model at all: the optimised one stays
        os.replace(bent, model)
        raise
    shutil.rmtree(bent, ignore_errors=True)
    rec = load_reconstruction(chunk)
    import_reconstruction(chunk, rec)
    chunk.transform = kept["transform"]
    chunk.crs = kept["crs"]
    if "meta" in kept:
        for key in [k for k in chunk.meta if k != "sfm"]:
            if key not in kept["meta"]:
                del chunk.meta[key]
        for key, value in kept["meta"].items():
            chunk.meta[key] = copy.deepcopy(value)
    for m in chunk.markers:
        if m.key in kept["markers"]:
            m.position = kept["markers"][m.key]
    for c in chunk.cameras:
        if c.key in kept["rolling_shutter"]:
            c.meta["rolling_shutter"] = list(kept["rolling_shutter"][c.key])
        else:
            c.meta.pop("rolling_shutter", None)
    rec.update_point_3d_errors()
    err = float(rec.compute_mean_reprojection_error())
    sfm_meta = chunk.meta.setdefault("sfm", {})
    sfm_meta["reprojection_error"] = err
    if kept["had_report"]:
        sfm_meta["optimize"] = kept["report"]
    else:
        sfm_meta.pop("optimize", None)
    kept["restored"] = True
    return err


def _undo_a_bend(chunk: Chunk, before: dict, kept: dict, err: float, progress: Progress) -> float:
    """The safety net of :func:`optimize_cameras`: the distances of the cameras from their accurate GNSS
    positions (:func:`_gnss_offsets`) before and after the adjustment, root mean square over the same photos -
    as they are when the georeference is the one of before, else once the best similarity places the block on
    its positions (the optimisation fitted a new georeference: control points, our own adjustment); after our
    adjustment with a bias per flight, each position less the bias of its flight. ``before`` holds both. When
    after is more than :data:`BEND_FACTOR` times before and :data:`BEND_MARGIN_M` more (or not a number), the
    optimisation is undone: either it bent the block - a soft mode that the photos alone do not hold - or the
    positions disagree with what held it (control points); the alignment of before is put back
    (:func:`_put_back`) and the warning says how to keep such an optimisation (switch off the camera
    references). The report gets ``camera_offsets`` (``cameras``, ``before``, ``after`` in metres, ``placed``,
    ``flight_bias`` when the biases were taken off) and ``reverted``; after a revert it describes the alignment
    kept (its ``reprojection_error``), the run undone is under ``undone``. Returns the mean reprojection error of
    the alignment kept."""
    placed = chunk.crs != kept["crs"] or not np.allclose(chunk.transform, kept["transform"], rtol=0.0, atol=1e-9)
    before = before[placed]
    bias = _flight_bias(chunk)
    after = _gnss_offsets(chunk, placed, bias)
    keys = sorted(set(before) & set(after))
    if not keys:
        return err
    b = float(np.sqrt(np.mean([before[k] ** 2 for k in keys])))
    a = float(np.sqrt(np.mean([after[k] ** 2 for k in keys])))
    if not np.isfinite(b):  # nothing to judge by
        return err
    bent = not np.isfinite(a) or a > max(BEND_FACTOR * b, b + BEND_MARGIN_M)
    report = chunk.meta.setdefault("sfm", {}).setdefault("optimize", {})
    offsets = {"cameras": len(keys), "before": b, "after": a, "placed": placed}
    if bias:
        offsets["flight_bias"] = True
    report["camera_offsets"] = offsets
    report["reverted"] = bool(bent)
    if not bent:
        return err
    log.warning("camera optimisation undone: the cameras ended %.3f m (RMS) off their GNSS positions, %.3f m before - "
                "either it bent the block or the GNSS positions disagree with the control points; the alignment "
                "before it is put back (to keep such an optimisation, switch off the camera references)", a, b)
    err = _put_back(chunk, kept)
    undone = {k: v for k, v in report.items() if k not in ("camera_offsets", "reverted")}
    # the report of this run describes the alignment kept, the run undone under "undone"
    chunk.meta["sfm"]["optimize"] = {"reprojection_error": err, "reverted": True, "camera_offsets": offsets,
                                     "undone": undone}
    progress(1.0, f"The optimisation was undone: the cameras ended {a:.3f} m off their GNSS positions ({b:.3f} m "
                  "before); it bent the block or the positions disagree with the control points (switch off the "
                  "camera references to keep it)")
    return err


def lens_prior(chunk: Chunk, sensor) -> float | None:
    """The focal length, in pixels, that the photos of ``sensor`` state (their EXIF: a ``focal_source`` of
    ``exif`` or ``exif_mm``): the one kept with the sensor (``focal_prior``) or, for a project of an older
    version, the one the EXIF kept with each of its photos says again (it is then kept). None for a focal length
    that was guessed - also once an alignment has estimated it - or given by hand: there the alignment's is all
    there is."""
    from ..io import exif

    if sensor.focal_source not in ("exif", "exif_mm"):
        return None
    if sensor.focal_prior:
        return float(sensor.focal_prior)
    for cam in chunk.cameras:
        if cam.sensor_key == sensor.key:
            focal, _source = exif.focal_px(cam.meta or {})
            if focal:
                sensor.focal_prior = float(focal)
                return sensor.focal_prior
    return None


def _along_the_valley(model: str, params, ratio: float) -> list:
    """The parameters of a camera whose focal length becomes ``ratio`` times what it is, the same lens pixel for
    pixel (:data:`_VALLEY_POWERS`): the radial terms by its even powers, the tangential ones by the ratio itself,
    the principal point as it is."""
    from . import bundle

    out = [float(v) for v in params]
    for k in bundle.intrinsic_groups(model)["focal"]:
        out[k] *= ratio
    for k, power in _VALLEY_POWERS[model].items():
        out[k] *= ratio ** power
    return out


# the end of the note of a focal length held because the block gave no covariance (:func:`_calibration_check`)
FOCAL_KEPT_NO_COVARIANCE = "kept at the alignment's estimate, not moved towards the lens prior"


def lens_target(estimate: float, sd: float | None, prior: float) -> float:
    """Where a focal length the block does not determine is held (ruling R26), in pixels: between the
    ``estimate`` of the alignment, whose relative marginal sd in the adjustment is ``sd``, and the lens
    ``prior``, whose sd is :data:`LENS_PRIOR_SD` of it, each weighed by the inverse of its variance -
    ``(estimate / s_e^2 + prior / s_p^2) / (1 / s_e^2 + 1 / s_p^2)`` with ``s_e = sd * estimate`` and ``s_p =
    LENS_PRIOR_SD * prior``. The estimate itself for one without an sd (None or not a number: the block gave no
    covariance, which is no verdict that it does not know its focal length - nothing to weigh, nothing moves) and
    for one without error."""
    estimate, prior = float(estimate), float(prior)
    if sd is None or not np.isfinite(sd):
        return estimate
    own, lens = (float(sd) * estimate) ** 2, (LENS_PRIOR_SD * prior) ** 2
    return estimate + (prior - estimate) * own / (own + lens)


def _confirmed_focals(pb, asked: list, refined: list, verdicts: list) -> dict:
    """The focal lengths among ``refined`` (indices in ``pb``) that had no covariance with the intrinsics ``asked``
    free (``verdicts`` of :func:`bundle.judge_intrinsics` with ``only=("focal",)``), each asked again with only
    its own focal length free - every other intrinsic of every camera held, the poses and the tie points with it.
    The caller knows that the matrix with every focal length held and every other group asked free inverts, so the
    one of the poses alone, a part of it, does too. Returns ``{index: why}`` of the focal lengths that are
    unbounded, which go to the lens prior itself: where that question still meets a pivot (or a curvature) that is
    not positive - the focal length's own information is nil to the last bits -, and where it inverts with a
    relative sd above :data:`bundle.FOCAL_SD_HOLD`: a conditional sd, a lower bound of the marginal one, already
    over the line of a focal length the block does not determine (the nadir grid nothing places: macOS factors the
    whole matrix with an sd 570 times the focal length, GitHub's Windows runner fails it and gives 6.65 % with only
    the focal length free - one end, the lens prior, on both). A small sd there says the failure came from the other
    groups (or from focal lengths that are singular only together: two sensors whose ratio the block determines and
    whose common scale it does not); it and any other failure are no verdict - the focal length is kept at the
    alignment's estimate (:data:`FOCAL_KEPT_NO_COVARIANCE`)."""
    from dataclasses import replace

    from . import bundle

    out = {}
    for c in refined:
        if verdicts[c].get("focal", (None,))[0] != "no covariance":
            continue
        focal = bundle.intrinsic_groups(pb.cameras[c][0])["focal"]
        alone = [[k for k in asked[c] if k in focal] if o == c else [] for o in range(len(pb.cameras))]
        sds, again, _factor = bundle.judge_intrinsics(replace(pb, free_intrinsics=alone), only=("focal",))
        kind, why = again[c].get("focal", (None, None))
        sd = sds[c]["focal"]
        if kind == "no covariance" and "not positive" in str(why):
            out[c] = f"its normal matrix singular with only its focal length free: {why}"
        elif sd is not None and sd > bundle.FOCAL_SD_HOLD:
            out[c] = (f"the block does not determine it: sd {100 * sd:.2f} % with only its focal length free, every "
                      "other intrinsic held")
    return out


def _off_the_lens_prior(chunk: Chunk, sensors: list, pb, sds: dict, unbounded: dict | None = None) -> dict:
    """The focal lengths to walk (:func:`_to_lens_prior`) among the cameras of ``sds`` - {index in ``pb``: the
    relative marginal sd of its focal length, None without one: left where it is}: ``{sensor key: {"estimate", "sd", "prior",
    "target"}}`` for those whose sensor has a lens prior (:func:`lens_prior`) and whose focal length is not at its
    target (:func:`lens_target`). ``unbounded``: {index: why} of the cameras whose focal length has no bound
    (:func:`_confirmed_focals`): nothing of the estimate is known, and the target is the prior itself (``sd`` None,
    ``singular`` why). A focal length that is where an optimisation before this one put it
    (``Sensor.focal_target``) is left there: it is no estimate of the block any more, and weighing it against
    the prior again would bring it nearer the prior at every run."""
    out = {}
    unbounded = unbounded or {}
    for c, sd in sds.items():
        key = sensors[c]
        if key is None or pb.cameras[c][0] not in _VALLEY_POWERS:
            continue
        sensor = chunk.sensors[key]
        prior = lens_prior(chunk, sensor)
        if not prior:
            continue
        estimate = float(pb.cameras[c][1][0])
        if sensor.focal_target and abs(estimate / float(sensor.focal_target) - 1.0) <= LENS_PRIOR_TOLERANCE:
            continue
        target = float(prior) if c in unbounded else lens_target(estimate, sd, prior)
        if abs(target / estimate - 1.0) > LENS_PRIOR_TOLERANCE:
            out[key] = {"estimate": estimate, "sd": None if sd is None else float(sd), "prior": float(prior),
                        "target": float(target)}
            if c in unbounded:
                out[key]["singular"] = unbounded[c]
    return out


def _to_lens_prior(chunk: Chunk, targets: dict, progress: Progress) -> list:
    """Rulings R24 and R26: the focal lengths of the sensors of ``targets`` (:func:`_off_the_lens_prior`) walked
    from where the alignment left them to their target, and the block with them. In steps of
    :data:`LENS_PRIOR_STEP` of the focal length at most: the calibration carried along the valley
    (:func:`_along_the_valley`), the
    photos of the sensor moved along their axes to as many times their distance from what they see, and the block
    adjusted again - poses and tie points, every intrinsic held: nothing is refined that the check of the
    calibrations has not judged. The tie points are then put back where they were by one similarity, so that the
    georeference of the chunk and its markers still fit the ground. The walked model is written and imported
    into the chunk: it is the alignment the optimisation starts from, and stays if the optimisation stops.

    A block whose mean reprojection error ends above :data:`LENS_PRIOR_WORSE` times the one it started with does
    not follow (a prior that is wrong on a block that resists it): nothing is written. Returns, per sensor that
    was off its target, ``{"sensor", "estimate", "sd", "prior", "target", "steps", "reprojection": [before,
    after], "followed"}``; [] when none was, or for a reconstruction our adjustment does not take (rigs). The
    sensor of a focal length that was walked keeps its target (``Sensor.focal_target``)."""
    from dataclasses import replace

    from ..core import geometry
    from . import bundle

    rec = load_reconstruction(chunk)
    drop_missing_points(rec)
    try:
        pb, ids = bundle.problem_from_reconstruction(rec)
    except ValueError:  # rigs: the faces of 360-degree photos
        return []
    sensors = _camera_sensors(chunk, rec, ids["cameras"])
    todo = {}
    for c, (model, params, *_size) in enumerate(pb.cameras):
        aim = targets.get(sensors[c])
        if (aim and model in _VALLEY_POWERS
                and abs(float(aim["target"]) / float(params[0]) - 1.0) > LENS_PRIOR_TOLERANCE):
            todo[c] = (float(params[0]), float(aim["target"]))
    if not todo:
        return []
    steps = max(max(1, int(np.ceil(abs(np.log(target / focal)) / np.log1p(LENS_PRIOR_STEP) - 1e-9)))
                for focal, target in todo.values())
    rec.update_point_3d_errors()
    before = float(rec.compute_mean_reprojection_error())
    start = pb.points.copy()
    order = np.argsort(pb.obs_image, kind="stable")  # the observations photo by photo
    bounds = np.searchsorted(pb.obs_image[order], np.arange(len(pb.centres) + 1))
    pb.free_intrinsics = [[] for _camera in pb.cameras]
    res = None
    for step in range(steps):
        cameras, centres = list(pb.cameras), pb.centres.copy()
        axes = pb.rotations[:, 2, :]  # where each photo looks, in the frame of the block
        depth = np.einsum("ij,ij->i", pb.points[pb.obs_point] - centres[pb.obs_image], axes[pb.obs_image])
        for c, (focal, target) in todo.items():
            ratio = (target / focal) ** (1.0 / steps)
            model, params, width, height = cameras[c]
            cameras[c] = (model, _along_the_valley(model, params, ratio), width, height)
            for i in np.flatnonzero(pb.image_camera == c):
                seen = depth[order[bounds[i]:bounds[i + 1]]]
                seen = seen[np.isfinite(seen) & (seen > 0)]
                if len(seen):  # as many times as far from what it sees, along its axis
                    centres[i] = centres[i] - (ratio - 1.0) * float(np.median(seen)) * axes[i]
        pb = replace(pb, cameras=cameras, centres=centres)
        res = bundle.adjust(pb, max_iterations=LENS_PRIOR_ITERATIONS, progress=progress.sub(step / steps, 1.0 / steps))
        pb = bundle.problem_at(pb, res)
    cameras = list(pb.cameras)
    for c, (_focal, target) in todo.items():  # the target itself, not the product of the steps
        model, params, width, height = cameras[c]
        params = [float(v) for v in params]
        for k in bundle.intrinsic_groups(model)["focal"]:
            params[k] = target
        cameras[c] = (model, params, width, height)
    # the ground back where it was: one similarity puts the tie points on their places of before
    moved = np.all(np.isfinite(pb.points), axis=1) & np.all(np.isfinite(start), axis=1)
    back = geometry.umeyama(pb.points[moved], start[moved], with_scale=True) if moved.sum() >= 3 else np.eye(4)
    scale = float(np.cbrt(np.linalg.det(back[:3, :3])))
    turn = back[:3, :3] / scale
    walked = replace(res, rotations=np.array([r @ turn.T for r in pb.rotations]),
                     centres=geometry.apply(back, pb.centres), points=geometry.apply(back, pb.points),
                     camera_params=[list(params) for _model, params, _width, _height in cameras])
    bundle.write_back(chunk, rec, ids, walked)
    rec.update_point_3d_errors()
    after = float(rec.compute_mean_reprojection_error())
    followed = bool(np.isfinite(after) and after <= LENS_PRIOR_WORSE * before + LENS_PRIOR_SLACK_PX)
    out = [{"sensor": sensors[c], "estimate": float(targets[sensors[c]]["estimate"]),
            "sd": targets[sensors[c]]["sd"], "prior": float(targets[sensors[c]]["prior"]), "target": target,
            "steps": steps, "reprojection": [before, after], "followed": followed,
            **({"singular": targets[sensors[c]]["singular"]} if "singular" in targets[sensors[c]] else {})}
           for c, (_focal, target) in todo.items()]
    if followed:
        chunk._before_product_write("reconstruction")
        rec.write(str(chunk.product_path("reconstruction")))
        import_reconstruction(chunk, rec)
        for row in out:  # where it was put: a later optimisation leaves it there
            chunk.sensors[row["sensor"]].focal_target = float(row["target"])
    return out


def _note_lens_prior(record: dict, walked: list) -> None:
    """What :func:`_to_lens_prior` did, at the head of the notes of ``record`` (:func:`_calibration_check`) and,
    for the focal lengths that were walked, in its ``lens_prior``: ``{"sensor", "estimate" (the focal length of
    the alignment, pixels), "sd" (its relative marginal sd; None without one), "prior" (the lens prior, pixels),
    "prior_sd" (relative: LENS_PRIOR_SD), "target" (where it was put, pixels), "steps"}``."""
    notes = []
    for w in walked:
        before, after = w["reprojection"]
        if w.get("singular"):  # an unbounded focal length (:func:`_confirmed_focals`): the prior is the target
            where = f"the lens prior, the block holding nothing of its estimate {w['estimate']:.2f} px ({w['singular']})"
        elif w["sd"] is None:  # nothing known of the estimate: the prior is the target
            where = f"the lens prior, its estimate {w['estimate']:.2f} px being without an sd"
        else:
            where = (f"between its estimate {w['estimate']:.2f} px (sd {100 * w['sd']:.2f} %) and the lens prior "
                     f"{w['prior']:.2f} px (sd {100 * LENS_PRIOR_SD:.2f} %)")
        if w["followed"]:
            record["lens_prior"].append({"sensor": w["sensor"], "estimate": float(w["estimate"]),
                                         "sd": None if w["sd"] is None else float(w["sd"]),
                                         "prior": float(w["prior"]), "prior_sd": LENS_PRIOR_SD,
                                         "target": float(w["target"]), "steps": int(w["steps"])})
            notes.append(f"sensor {w['sensor']}: focal walked to {w['target']:.2f} px, {where}, in {w['steps']} "
                         f"steps (reprojection {before:.3f} -> {after:.3f} px)")
            log.info("camera optimisation: %s", notes[-1])
        else:
            notes.append(f"sensor {w['sensor']}: focal left at {w['estimate']:.2f} px: the block does not follow to "
                         f"{w['target']:.2f} px, {where} (reprojection {before:.3f} -> {after:.3f} px)")
            log.warning("camera optimisation: %s", notes[-1])
    record["notes"][:0] = notes


def _camera_sensors(chunk: Chunk, rec, camera_ids) -> list:
    """The key of the sensor of each COLMAP camera of ``camera_ids`` in ``rec`` (the sensor of its first photo in
    the chunk; None for a camera no photo of the chunk uses)."""
    names = {v: int(k) for k, v in chunk.meta["sfm"]["names"].items()}
    sensors: dict[int, int] = {}
    for image in rec.images.values():
        key = names.get(image.name)
        if key is not None and image.camera_id not in sensors:
            sensors[image.camera_id] = int(chunk.camera(key).sensor_key)
    return [sensors.get(c) for c in camera_ids]


# the groups of intrinsics the camera optimisation may hold, as its notes name them
_GROUP_WORDS = {"focal": "focal", "tangential": "tangential", "principal_point": "principal point",
                "radial": "radial"}
# why COLMAP's adjustment holds a group of a sensor that determines it, in the notes
_EVERY_OR_NONE = "COLMAP's adjustment holds it for every sensor or for none"
_WHOLE_OR_NOT = "COLMAP's adjustment refines the distortion whole or not at all"


def _calibration_check(chunk: Chunk, rec, pb, ids: dict, hold_undetermined: bool, together: bool = False,
                       marker_weight: float | None = None, progress: Progress | None = None,
                       walk: bool = True) -> tuple[dict, dict, dict]:
    """What an adjustment of ``pb`` (:class:`.bundle.Problem` of ``chunk``, its ``ids``) may refine of each
    calibration: each group of intrinsics only where the block determines it - the rule of the rounds of the
    native mapper, applied to the camera optimisation group by group and on one scale
    (:func:`.bundle.judge_intrinsics`). From the covariance of the adjustment at the alignment (every intrinsic
    still to be refined free together, scaled by the variance factor of the tie points), in this order, each group
    judged in the adjustment as the holds before it leave it:

    * the focal length of a camera whose relative marginal sd is above :data:`.bundle.FOCAL_SD_HOLD`, 0.5 %, is
      held - nadir photos over flat ground cannot tell it from the height, whatever control points on that ground
      say;
    * the tangential terms, the principal point (when the adjustment refines it) and the radial terms, each held
      when the marginal sd of the displacement it causes at the corner of the photo is above
      :data:`.bundle.GROUP_SD_HOLD_PX`, half a pixel - a ring flown once does not determine its tangential terms,
      a nadir grid over flat ground its radial ones (they trade with a dome of the block);
    * without a covariance at all (a normal matrix that cannot be inverted) the group being judged is held: not
      a verdict on the block, said as such in the notes and as a warning in the log.

    The order is fixed: the focal length first, then from what a real lens needs least to what it needs most, so
    that of two groups that trade with each other the earlier is given up and the later may stay - also where the
    earlier one had passed: a later group that fails is judged again without the earlier groups still free, and
    where it then passes they are held in its place.
    ``together``: a group held for one camera is held for every camera that would refine it (COLMAP's adjustment).
    ``marker_weight``: the measurements of the markers count as so many tie point observations each (COLMAP's
    adjustment again: their accuracy follows that of the tie points, variance factor included).
    Nothing is asked with ``hold_undetermined`` False (every calibration is refined as the options say), where the
    adjustment refines no intrinsic (:data:`NOTHING_TO_JUDGE`), and where the core cannot give the covariance
    (:func:`.bundle.covariance_ready`: every calibration is refined as before, one line of the log at INFO says
    that the check needs the native core).

    Returns the record of the check, ``report["intrinsics"]`` of the optimisation - ``hold_undetermined``,
    ``checked`` (the core was asked), ``reason`` (why not), ``variance_factor``, ``focal_sd`` (relative),
    ``tangential_sd``, ``principal_point_sd`` and ``radial_sd`` (pixels at the corner of the photo): [sensor, sd] of
    every camera whose group would be refined (sd None without a covariance), ``held`` ({group: sensors}) and
    ``notes`` (``sensor 3: focal held: undetermined, sd 11.42 %``, ``sensor 3: radial held: undetermined, sd 3.16
    px at the image corner``, ``sensor 3: tangential held: given up for the radial terms (0.91 px at the image
    corner with it free, 0.04 px without)``, ``sensor 3: focal held: not judged, the block gave no covariance
    (...)``): numbers and fixed words, the key of a sensor and never a name -, ``{index of the camera in pb:
    groups to hold}`` and, for the focal lengths the block does not determine that are not at their target
    between the estimate of the alignment and the lens prior, what :func:`_off_the_lens_prior` gives (rulings R24
    and R26: :func:`_to_lens_prior` walks them there)."""
    from . import bundle

    record = _check_record(hold_undetermined)
    if not hold_undetermined:
        return record, {}, {}
    free = bundle._free_intrinsics(pb)
    judged = []
    for c, (model, *_rest) in enumerate(pb.cameras):
        groups = bundle.intrinsic_groups(model)
        judged.append({name: any(k in groups[name] for k in free[c]) for name in bundle.JUDGED})
    if not any(flag for camera in judged for flag in camera.values()):
        record["reason"] = NOTHING_TO_JUDGE
        return record, {}, {}
    reason = bundle.covariance_ready(pb)
    if reason is not None:
        record["reason"] = reason
        log.info("camera optimisation: every calibration is refined, whatever the block determines - the check of "
                 "the calibrations needs the native core (%s)", reason)
        return record, {}, {}
    record["checked"] = True
    sensors = _camera_sensors(chunk, rec, ids["cameras"])
    walks: dict = {}
    sds, verdicts, factor = bundle.judge_intrinsics(pb, together=together, marker_weight=marker_weight,
                                                    progress=progress, walks=walks, walk=walk)
    record["variance_factor"] = None if factor is None else float(factor)
    for c, walked in sorted(walks.items()):  # the radial walks (bundle._radial_walk): numbers and fixed words
        if walked.get("deferred"):
            record["radial_walk_deferred"] = True
            continue
        record["radial_sd_plain"].append([sensors[c], walked["plain"]])
        record["radial_walk"].append([sensors[c], {key: walked[key] for key in
                                                   ("optimum", "at_optimum", "largest", "sd", "steps", "stopped")
                                                   if key in walked}])
    held: dict = {}
    for group in bundle.JUDGED:
        for c, camera in enumerate(judged):
            if camera[group]:
                sd = sds[c][group]
                record[f"{group}_sd"].append([sensors[c], None if sd is None else float(sd)])
        for following in (False, True):  # the sensors that do not determine the group, then those held with them
            for c in range(len(judged)):
                kind, value = verdicts[c].get(group, (None, None))
                if kind is None or not judged[c][group] or (kind == "with") != following:
                    continue
                held.setdefault(c, set()).add(group)
                if kind == "sd":
                    plain = walks.get(c, {}).get("plain") if group in bundle.WALKED else None
                    if group == "focal":
                        note = f"undetermined, sd {100 * value:.2f} %"
                    elif plain is not None and value > plain:
                        note = (f"undetermined along its valley, sd {value:.2f} px at the image corner "
                                f"({plain:.2f} px at the estimate)")
                    else:
                        note = f"undetermined, sd {value:.2f} px at the image corner"
                elif kind == "with":
                    if sensors[c] in record["held"][group]:
                        continue  # another camera of the same sensor has said why
                    note = f"with sensor {sensors[value]} ({_EVERY_OR_NONE})"
                elif kind == "for":
                    note = _given_up_note(*value)
                else:  # nothing to judge it by: not a verdict on the block, and said louder
                    note = f"not judged, the block gave no covariance ({value})"
                    if group == "focal":  # held where the alignment put it: no sd to weigh the lens prior against
                        note += f"; {FOCAL_KEPT_NO_COVARIANCE}"
                    _hold(record, group, sensors[c], note, level=logging.WARNING)
                    continue
                _hold(record, group, sensors[c], note)
    # with the sd of each; a focal length held for want of a covariance stays at the alignment's estimate
    undetermined = {c: sds[c]["focal"] for c in range(len(judged))
                    if judged[c]["focal"] and verdicts[c].get("focal", (None,))[0] == "sd"}
    return record, held, _off_the_lens_prior(chunk, sensors, pb, undetermined)


def _check_record(hold_undetermined: bool, reason: str | None = None) -> dict:
    """The record of a check of the calibrations (:func:`_calibration_check`) that asked nothing of the core."""
    return {"hold_undetermined": bool(hold_undetermined), "checked": False, "reason": reason,
            "variance_factor": None, "focal_sd": [], "tangential_sd": [], "principal_point_sd": [], "radial_sd": [],
            "held": {"focal": [], "tangential": [], "principal_point": [], "radial": []}, "lens_prior": [],
            "radial_sd_plain": [], "radial_walk": [], "notes": []}


def _hold(record: dict, group: str, sensor, note: str, level: int = logging.INFO) -> None:
    """The ``group`` of ``sensor`` among what the check of :func:`_calibration_check` holds, with its note (also
    in the log, at ``level``)."""
    if sensor not in record["held"][group]:
        record["held"][group].append(sensor)
    record["notes"].append(f"sensor {sensor}: {_GROUP_WORDS[group]} held: {note}")
    log.log(level, "camera optimisation: %s", record["notes"][-1])


def _given_up_note(later: str, with_it: float, without_it: float) -> str:
    """The note of a group that passed and is held in place of the group ``later``, which failed with it free
    (:func:`.bundle.judge_intrinsics`): the sd of the later group with this one free and without it."""
    what = {"tangential": "the tangential terms", "principal_point": "the principal point",
            "radial": "the radial terms"}[later]
    return (f"given up for {what} ({with_it:.2f} px at the image corner with it free, {without_it:.2f} px "
            "without)")


def _moved_note(group: str, amount: float) -> str:
    """The note of a group held by the guard of the optimisation (:func:`.bundle.runaways`): a focal length that
    moved by the share ``amount`` of its start, a first radial term that changed by ``amount``."""
    moved = f"moved {100 * amount:.1f} %" if group == "focal" else f"k1 moved by {amount:.2f}"
    return f"{moved} in the optimisation, run again with it held"


def _focal_held(reason: str | None, record: dict) -> str | None:
    """``report["focal_held"]`` of an optimisation whose check of the calibrations is ``record``: the ``reason``
    the optimisation already has, else :data:`FOCAL_HELD_UNDETERMINED` when that check held the focal length of a
    sensor (with how many of those it judged when it did not hold them all), else None."""
    held, judged = len(record["held"]["focal"]), len(record["focal_sd"])
    if reason is not None or not held:
        return reason
    return FOCAL_HELD_UNDETERMINED if held >= judged else f"{FOCAL_HELD_UNDETERMINED} of {held} of {judged} sensors"


def _optimize_own(chunk: Chunk, fit_principal_point: bool, use_markers: bool, gnss: str, rolling_shutter: bool,
                  progress: Progress, hold_focal: bool = False, *, solver: str = "auto",
                  hold_undetermined: bool = True, keep_controls: bool = False) -> float:
    """:func:`optimize_cameras` with our own adjustment (:mod:`.bundle`): control points weighted by
    their accuracy, scale bars as distances, GNSS positions of the photos (with a bias per flight),
    rolling shutter; ``hold_focal``: the focal length of the alignment kept (the positions hold the block).
    On a block whose references do not place it (:attr:`bundle.Problem.absolute` False: fewer than three
    control points and fewer than three positions) the focal length is kept whatever was asked - photos of
    flat ground from one height cannot tell it from the depth, and the native solver walks that valley -
    and ``report["focal_held"]`` says why it was kept (None when it was refined); ``solver``: the one of
    :func:`bundle.adjust` (``report["solver"]`` says which ran). ``hold_undetermined``: each group of the
    intrinsics of a camera is refined only where the block determines it (:func:`_calibration_check`,
    ``report["intrinsics"]``), and an adjustment that moves a focal length or a first radial term it refined too
    far (:func:`bundle.runaways`) runs again from the same start with that group of that camera held. The
    adjustment is :func:`bundle.adjust_to_references`: the block honours its control points
    (``report["references"]``)."""
    from dataclasses import replace

    from ..markers import gcp
    from . import bundle

    rec = load_reconstruction(chunk)
    drop_missing_points(rec)
    controls = gcp.control_markers(chunk)
    bars = gcp.control_scalebars(chunk) if use_markers else []
    referenced = (use_markers and (len(controls) >= 3 or bars)) or gnss != "off"
    if referenced:
        gcp.update_transform(chunk)  # references, bars and GNSS positions in the internal frame
    before = _marker_report(chunk) if use_markers else {}

    def judged(rec, walk: bool = True):
        """The problem of the block as ``rec`` has it, why its focal length is held whatever the block says, what
        the check of the calibrations holds of it, and the focal lengths to walk towards their lens prior.
        ``walk`` False: the radial terms are not walked along their valley (the record says they were deferred)."""
        pb, ids = bundle.problem_from_chunk(chunk, rec, use_markers=use_markers, gnss=gnss,
                                            rolling_shutter=rolling_shutter,
                                            fit_principal_point=fit_principal_point, hold_focal=hold_focal)
        asked = [list(free) for free in bundle._free_intrinsics(pb)]
        refined = [c for c, (model, *_rest) in enumerate(pb.cameras)
                   if any(k in bundle.intrinsic_groups(model)["focal"] for k in asked[c])]
        if not pb.absolute:  # nothing places the block: the focal length and the depth scale together at one cost
            bundle.hold_focal_length(pb)
            why = FOCAL_HELD_NO_REFERENCES
        else:
            why = FOCAL_HELD_BY_POSITIONS if hold_focal else None
        check, undetermined, lost = _calibration_check(chunk, rec, pb, ids, hold_undetermined,
                                                       progress=progress.sub(0.0, 0.05), walk=walk)
        if check["checked"] and not pb.absolute and refined:
            # held without a verdict on the block: what the block knows of its focal length is asked apart - the
            # sd it has with the focal length free - and weighed against the lens prior as anywhere else
            sds, verdicts, _factor = bundle.judge_intrinsics(replace(pb, free_intrinsics=asked), only=("focal",))
            sensors = _camera_sensors(chunk, rec, ids["cameras"])
            # the check inverted the matrix with the focal lengths held and every other group free when every group
            # it judged has an sd (a group held for want of a covariance has none): a focal length without one is
            # then asked again alone, which tells an unbounded focal length from a failure of the other groups
            held_sds = [sd for group in bundle.JUDGED for _sensor, sd in check[f"{group}_sd"]]
            inverted = bool(held_sds) and all(sd is not None for sd in held_sds)
            unbounded = _confirmed_focals(pb, asked, refined, verdicts) if inverted else {}
            for c in refined:
                if sds[c]["focal"] is None and sensors[c] is not None and c not in unbounded:
                    note = f"sensor {sensors[c]}: focal: the block gave no covariance; {FOCAL_KEPT_NO_COVARIANCE}"
                    if note not in check["notes"]:
                        check["notes"].append(note)
                        log.warning("camera optimisation: %s", note)
            lost.update(_off_the_lens_prior(chunk, sensors, pb, {c: sds[c]["focal"] for c in refined}, unbounded))
        return pb, ids, why, check, undetermined, lost

    # the radial walk waits for the walk to the lens prior: where that is followed the block is judged again there
    pb, ids, focal_held, check, undetermined, lost = judged(rec, walk=False)
    walked = _to_lens_prior(chunk, lost, progress.sub(0.0, 0.05)) if lost else []
    if any(w["followed"] for w in walked):  # judged again where the block now is
        rec = load_reconstruction(chunk)
        drop_missing_points(rec)
        if referenced:
            gcp.update_transform(chunk)
        pb, ids, focal_held, check, undetermined, _lost = judged(rec)
    elif check.pop("radial_walk_deferred", False):  # the same block: judged again with the radial terms walked
        pb, ids, focal_held, check, undetermined, _lost = judged(rec)
    _note_lens_prior(check, walked)
    while True:  # once, or again from the same start with what ran away held
        for c, groups in undetermined.items():
            index = bundle.intrinsic_groups(pb.cameras[c][0])
            gone = {k for group in groups for k in index[group]}
            pb.free_intrinsics[c] = [k for k in pb.free_intrinsics[c] if k not in gone]
        res, references = bundle.adjust_to_references(pb, max_iterations=200, progress=progress.sub(0.05, 0.85),
                                                      solver=solver, keep_controls=keep_controls)
        moved = {c: bundle.runaways(model, params, res.camera_params[c], pb.free_intrinsics[c])
                 for c, (model, params, *_size) in enumerate(pb.cameras)} if check["checked"] else {}
        moved = {c: groups for c, groups in moved.items() if groups}
        if not moved:
            break
        sensors = _camera_sensors(chunk, rec, ids["cameras"])
        for c, groups in moved.items():
            for group, amount in groups.items():
                undetermined.setdefault(c, set()).add(group)
                _hold(check, group, sensors[c], _moved_note(group, amount))
    focal_held = _focal_held(focal_held, check)
    bundle.write_back(chunk, rec, ids, res)
    rec.update_point_3d_errors()
    chunk._before_product_write("reconstruction")
    rec.write(str(chunk.product_path("reconstruction")))
    import_reconstruction(chunk, rec)
    for n, key in enumerate(ids["markers"]):  # the adjusted marker positions, not a new triangulation
        chunk.marker_by_key(key).position = np.asarray(res.markers[n], float)
    if referenced:
        gcp.update_transform(chunk)
    err = float(rec.compute_mean_reprojection_error())
    lin = chunk.transform[:3, :3] if chunk.transform is not None else np.eye(3)
    key_of = {v: int(k) for k, v in chunk.meta["sfm"]["names"].items()}
    held = [chunk.camera(key_of[rec.images[ids["images"][i]].name]) for i, *_ in pb.gnss]
    report = {"engine": "ppg", "reprojection_error": err, "iterations": res.iterations, "converged": res.success,
              "solver": {"requested": solver, "used": res.solver, "fallback": res.fallback,
                         "seconds": float(res.seconds), "linear_solver": res.linear_solver},
              "control_points": len(pb.gcps), "scale_bars": len(pb.bars), "gnss_positions": len(pb.gnss),
              "gnss_bias": {str(f): [float(v) for v in lin @ b] for f, b in res.bias.items()},
              "gnss": {"mode": gnss, "photos": len(held), "states": _gnss_states(held)},
              "focal_held": focal_held, "intrinsics": check,
              "references": _references_record(chunk, ids, references)}
    if res.rolling_shutter is not None:
        speed = np.linalg.norm(lin @ res.rolling_shutter[:, :3].T, axis=0)
        report["rolling_shutter_m"] = {"median": float(np.median(speed)), "max": float(speed.max())}
    if use_markers:
        report.update({"before": before, "after": _marker_report(chunk)})
    chunk.meta.setdefault("sfm", {})["reprojection_error"] = err
    chunk.meta["sfm"]["optimize"] = report
    progress(1.0, f"Mean reprojection error {err:.3f} px")
    return err


def _references_record(chunk: Chunk, ids: dict, record: dict) -> dict:
    """The record of :func:`bundle.adjust_to_references` as the chunk keeps it: the control points by the key and
    the label of their markers, the lengths in the units of the chunk's coordinates (``error_m``, ``shift_m``,
    ``shift_allowed_m``) and the labels of the suspects and of the doubtful ones (``suspect_labels``,
    ``doubtful_labels``)."""
    scale = float(chunk.scale) if chunk.transform is not None else 1.0
    out = {k: v for k, v in record.items()
           if k not in ("controls", "shift", "shift_allowed", "suspects", "doubtful")}

    def marker(index: int):
        return chunk.marker_by_key(ids["markers"][index])

    out["controls"] = [{"key": int(marker(c["marker"]).key), "label": marker(c["marker"]).label,
                        "clicks": c["clicks"], "error_m": c["error"] * scale, "ratio": c["ratio"],
                        "suspect": c["suspect"], "doubtful": c["doubtful"]} for c in record["controls"]]
    for name, labels in (("suspects", "suspect_labels"), ("doubtful", "doubtful_labels")):
        out[name] = [int(marker(m).key) for m in record[name]]
        out[labels] = [marker(m).label for m in record[name]]
    for name in ("shift", "shift_allowed"):
        out[f"{name}_m"] = None if record[name] is None else record[name] * scale
    return out


def resolve_optimize_engine(engine: str) -> str:
    """The formulation that :func:`optimize_cameras` runs for ``engine`` (:data:`OPTIMIZE_ENGINES`): ``"auto"`` is
    :data:`OPTIMIZE_AUTO_ENGINE`; a word that is not an engine raises a ValueError that names them."""
    if engine not in OPTIMIZE_ENGINES:
        raise ValueError(f"unknown adjustment engine {engine!r}: auto, colmap or ppg")
    return OPTIMIZE_AUTO_ENGINE if engine == "auto" else engine


def optimize_cameras(chunk: Chunk, fit_principal_point: bool = False, use_markers: bool = True,
                     marker_weight: int = 4, progress: Progress | None = None, engine: str = "auto",
                     gnss: str = "auto", rolling_shutter: bool = False, *, solver: str = "auto",
                     hold_undetermined: bool = True, keep_controls: bool = False) -> float:
    """Global bundle adjustment of poses, calibration and tie points.

    With ``use_markers`` the control points and the control scale bars take part in it, as in
    Metashape. Control points (markers with an enabled reference and two or more projections;
    check points are left out) are fixed points at their reference coordinates, so the block
    bends to fit them (a deformation such as the "dome" of a wrong radial distortion is
    corrected, not only the similarity of the georeference). Scale bars: the markers at their
    ends are fixed where the bars get their lengths, moved as little as the precision of each
    marker allows (:func:`bar_anchors`): with two bars or more, or with control points, the block
    bends towards the lengths (a single bar only gives the scale, set by the georeference). The
    constrained adjustment needs three fixed points or more, not on a line. The report
    (reprojection error, control/check point and bar errors before and after) goes into
    ``chunk.meta["sfm"]["optimize"]``. Returns the mean reprojection error in pixels.

    ``gnss``: the GNSS positions of the photos. ``"auto"``: without fixed points (fewer than three
    control points in use, fewer than two control bars) the accurate positions - a mean horizontal
    accuracy within :data:`GNSS_PRIOR_MAX_M`: fix, float, PPK - hold the block, each weighted by its
    accuracy (COLMAP's pose priors, :func:`_adjust_with_priors`, in the internal frame of the chunk,
    as the incremental alignment holds it; the focal length of the alignment is kept): a free
    adjustment of a nadir block over flat ground lets it curve into a dome while the radial
    distortion and the focal length make up for it in the photos (82 RTK-fix captures of a DJI P4
    Multispectral: cameras from 3 cm to metres off their positions, the reprojection error
    unchanged). With fixed points the markers hold it as above:
    fixed points and positions together in COLMAP's pose-prior adjuster diverge (Tell Tuqan).
    ``"off"``: the positions take no part (the adjustment of before). Fixed points:
    :func:`fixed_points_hold`. ``report["gnss"]`` says how many photos held the block (``photos``,
    ``states``; ``termination`` and ``usable`` of the solve: a solve that cannot be used holds
    nothing), ``report["focal_held"]`` why the focal length of the alignment was kept
    (:data:`FOCAL_HELD_BY_POSITIONS`; with ``engine="ppg"`` also :data:`FOCAL_HELD_NO_REFERENCES`,
    below), None when it was refined.

    A safety net for every engine: with accurate positions, the root mean square distance of the
    cameras from them is measured before and after (:func:`_undo_a_bend`; when the optimisation fits a
    new georeference, once the best similarity places the block on its positions: a new georeference
    does not count, a bend does); an optimisation that leaves it above :data:`BEND_FACTOR` times and
    :data:`BEND_MARGIN_M` more than before is undone - it bent the block, or the positions disagree
    with the control points (switch off the camera references to keep it) - and the alignment of
    before is put back, the model on disk included (``report["reverted"]``,
    ``report["camera_offsets"]``, the run undone in ``report["undone"]``, a warning in the log). It
    is put back as well when the optimisation stops with an error or is cancelled.

    ``engine="ppg"``: our own adjustment (:mod:`.bundle`) instead of COLMAP's, with the control
    points pulled to their coordinates by their accuracy, the bars as distances between their
    markers, the GNSS positions of the photos (``gnss`` "plain", or "bias" with a bias per
    flight, the focal length refined; "auto" is "plain" with the focal length of the alignment
    kept when the positions can hold the block and no fixed points do, else "off") and the
    ``rolling_shutter`` of the camera (a velocity per photo). The control points are honoured where the data
    allow it (:func:`.bundle.adjust_to_references`): if the tie points, weighed as independent measurements, leave
    the block farther from them than correct control points would be, the sigma of the tie points is raised until
    it is not - never by more than the limits there, never for a control point that disagrees with the others (a
    suspect: set aside and named - it is wrong, or it alone samples a deformation the block really has;
    ``keep_controls=True`` is the word that the control points are right, and none is then set aside or doubted -
    the limits on the shift and on the factor and the floor of five control points still hold; with
    ``engine="colmap"`` it is refused before any work), never for
    fewer than five control points (they do not check each other), never with GNSS positions or the rolling
    shutter in the adjustment. ``report["references"]`` says what was done: ``factor``, ``honoured`` (None where
    the block was not judged: control points the others place elsewhere without being enough to say which is
    wrong - ``doubtful``, ``doubtful_labels``: all stay in the adjustment, nothing is loosened), ``reason``, ``judged`` (on how many control points),
    ``misfit_before``,
    ``misfit_after``, ``expected``, ``bound``, ``suspects`` (marker keys) and ``suspect_labels``, ``controls``
    (per control point ``key``, ``label``, ``clicks``, ``error_m``, ``ratio``, ``suspect``, ``doubtful``),
    ``shift_m``,
    ``shift_allowed_m``, ``focal_change``, ``click_sigma`` and ``stages``; after it the errors of the control
    points are what the adjustment aimed at, not a measure of its accuracy: the check points are. ``converged``
    is of the last adjustment, at the function tolerance its stage states. On a block nothing
    places (fewer than three control points and fewer than three positions in the adjustment: no references, or scale
    bars alone; :attr:`bundle.Problem.absolute`) the focal length is held whatever was asked, and
    ``report["focal_held"]`` says why: photos of flat ground from one height cannot tell it from the
    depth, the two scale together at the same cost, and the native solver, a Newton method, walks
    that valley. ``solver`` (an option of ``engine="ppg"``, :data:`bundle.SOLVERS`): ``"auto"`` the
    solver of the program (the native one since it passed its gate, :data:`bundle.NATIVE_BY_DEFAULT`;
    scipy where it cannot run), ``"native"`` the Levenberg-Marquardt of the core, ``"scipy"`` the
    reference; where the native one cannot run scipy adjusts the block and ``report["solver"]`` says
    so (``requested``, ``used``, ``fallback``, ``seconds``, ``linear_solver``). With
    ``engine="colmap"`` any ``solver`` but ``"auto"`` is refused before any work.

    ``engine="auto"`` (the default, as for the other steps of the program): the formulation the program chooses,
    :data:`OPTIMIZE_AUTO_ENGINE` (COLMAP's until measurements say otherwise; the native solver is the default under
    ``"ppg"``), with the restrictions of the one it is; ``report["engine_choice"]`` says which was asked and which
    ran.

    ``hold_undetermined`` (True by default, either engine): each group of the intrinsics of a camera is refined
    only where the block determines it, the rule of the rounds of the native mapper taken group by group and on
    one scale (:func:`_calibration_check`, :func:`.bundle.judge_intrinsics`). Before the first adjustment the
    marginal sds are taken from the covariance of the adjustment at the alignment - every intrinsic still to be
    refined free together, the control points, the bars and the positions that take part in it at their accuracy,
    scaled by the variance factor of the tie points. A focal length whose relative sd is above
    :data:`.bundle.FOCAL_SD_HOLD` (0.5 %) is held: nadir photos over flat ground cannot tell the focal length from
    the height, whatever control points on that ground say, and an adjustment that refines it there slides along
    that trade (a ring flown once over flat ground: the focal length ten times longer, the cameras 131 m higher,
    the check targets 0.6 m off). It is not held where the alignment left it either: an alignment that refined
    it leaves it anywhere along that trade (COLMAP's mapper on that ring: 750 to 3900 px for a lens of 1000, the
    check targets 20 to 230 mm off once it is held there). It is held between that estimate and the lens prior -
    the focal length its photos state (:func:`lens_prior`: their EXIF, kept with the sensor apart from its
    parameters) -, each weighed by the inverse of its variance (:func:`lens_target`): the estimate has the
    marginal sd just taken, the prior :data:`LENS_PRIOR_SD` (2 %) of its value - the focal lengths of the EXIF
    are rounded, crop factors vary. A block that hardly knows its focal length (that ring: an sd of 6 to 22 % of
    the mapper's estimates) ends within 2 % of the prior; one that nearly determines it (0.6 %) stays near its
    estimate when its photos state a focal length 3 % off (a tenth of the way). The focal length is first walked
    to that target in steps of a tenth at most, the block adjusted again at each with its calibration held and
    carried along (:func:`_to_lens_prior`), and the calibration judged again from there
    (``report["intrinsics"]["lens_prior"]``: per sensor the estimate, its sd, the prior, its sd, the target and
    the steps; the walked block is written as the alignment before the optimisation goes on). The sensor keeps
    where its focal length was put (``Sensor.focal_target``): a later optimisation that finds it there leaves it
    - it is no estimate of the block any more. A focal length that was guessed, or given by hand, has no prior
    and stays where the alignment left it. Then the tangential terms, the principal
    point (when asked: ``fit_principal_point``) and the radial terms, each judged by the displacement it causes at
    the corner of the photo: held when the marginal sd of that displacement is above
    :data:`.bundle.GROUP_SD_HOLD_PX` (half a pixel). Each group is judged in the adjustment as the holds before
    it leave it: the radial terms of that ring are lost with its focal length free (1.6 px) and well determined
    once it is held (0.12 px), so they are refined; those of a nadir grid over flat ground are not (3 px: they
    trade with a dome of the block that control points at its corners do not see) and stay as the alignment left
    them. The order is fixed, the focal length first and then from what a real lens needs least to what it needs
    most: of two groups that trade with each other the earlier is given up and the later, judged without it, may
    stay (the tangential terms of our own formulation on that ring, 1.6 px, and not its radial terms). An earlier
    group that passed is given up too for a later one that fails only with it free: the later group is judged
    again without the earlier groups still free, and where it then passes they are held in its place (on a block
    of many tie points the tangential terms of that ring pass at 0.5 px and its radial terms, with them free, fail
    at 0.9 px: the tangential terms are held, the radial terms refined). The focal length goes this way for the
    radial terms alone, never for the tangential terms or the principal point. Without a covariance at all the
    group being judged is held, with a warning: nothing was judged. A guard watches what was refined
    (:func:`.bundle.runaways`): a focal length moved by more than :data:`.bundle.FOCAL_MOVE_HOLD` (20 %) of its
    start, or a first radial term changed by more than :data:`.bundle.K1_MOVE_HOLD` (0.5), has the optimisation
    run again from the start with the focal length, or the radial terms, held. COLMAP's adjustment refines a group
    for every camera or for none, and the distortion whole or not at all: with several sensors, what is held for
    one is held for all, and either kind of distortion term takes the other with it (our own adjustment holds
    each group sensor by sensor). ``report["intrinsics"]`` says what was judged, in numbers and by the key of each
    sensor (``checked``, ``variance_factor``, ``focal_sd``, ``tangential_sd``, ``principal_point_sd``,
    ``radial_sd``, ``held`` by group, ``notes``: ``sensor 0: focal held: undetermined, sd 11.42 %``; ``reason``
    when nothing was asked: no intrinsic to refine, or a core that cannot give the covariance - missing, older than
    API 18, a camera model it does not know: the calibration is then refined as before and the log says so once),
    ``report["focal_held"]`` is then :data:`FOCAL_HELD_UNDETERMINED`. ``hold_undetermined=False``: every
    calibration is refined as the other options say, whatever the block determines, and nothing is guarded (the
    optimisation of before)."""
    from .bundle import SOLVERS

    progress = as_progress(progress)
    requested, engine = engine, resolve_optimize_engine(engine)
    if gnss not in GNSS_MODES:
        raise ValueError(f"gnss: one of {', '.join(GNSS_MODES)}, not {gnss!r}")
    if engine == "colmap" and gnss in ("plain", "bias"):
        raise ValueError(f"gnss={gnss!r} is an option of engine='ppg': COLMAP's adjustment takes 'auto' or 'off'")
    if solver not in SOLVERS:
        raise ValueError(f"solver {solver!r}: auto, native or scipy")
    if engine == "colmap" and solver != "auto":
        raise ValueError(f"solver={solver!r} is an option of engine='ppg': COLMAP's adjustment has no solver to choose")
    if engine == "colmap" and keep_controls:
        raise ValueError("keep_controls is an option of engine='ppg': COLMAP's adjustment sets no control point aside")
    before = {False: _gnss_offsets(chunk), True: _gnss_offsets(chunk, placed=True)}
    frame = _internal_frame(chunk)  # where the cameras are in the internal frame, under which georeference
    kept = None
    try:
        kept = _keep_alignment(chunk) if before[False] else None  # what the safety net puts back
        try:
            if engine == "ppg":
                mode, hold_focal = gnss, False
                if gnss == "auto":  # the positions hold the block as with COLMAP: no fixed points, focal length kept
                    held = not fixed_points_hold(chunk, use_markers) and bool(
                        _held_positions(chunk, chunk.aligned_cameras)[0])
                    mode, hold_focal = ("plain", True) if held else ("off", False)
                err = _optimize_own(chunk, fit_principal_point, use_markers, mode, rolling_shutter, progress,
                                    hold_focal=hold_focal, solver=solver, hold_undetermined=hold_undetermined,
                                    keep_controls=keep_controls)
            else:
                err = _optimize_colmap(chunk, fit_principal_point, use_markers, marker_weight, gnss, progress,
                                       hold_undetermined=hold_undetermined)
            chunk.meta.setdefault("sfm", {}).setdefault("optimize", {})["engine_choice"] = {"requested": requested,
                                                                                            "used": engine}
            _follow_internal_frame(chunk, frame)
            if kept is not None:
                err = _undo_a_bend(chunk, before, kept, err, progress)
        except BaseException as exc:  # stopped half way (an error, a cancel): the alignment of before comes back
            if kept is not None and not kept["restored"]:
                try:
                    _put_back(chunk, kept)
                    log.warning("camera optimisation stopped (%s): the alignment before it is put back",
                                type(exc).__name__)
                except Exception:  # pragma: no cover - the original error is the one to see
                    log.exception("the alignment before the optimisation could not be put back")
            raise
    finally:
        if kept is not None:
            shutil.rmtree(kept["model"], ignore_errors=True)
        # the georeference fitted again on the adjusted block (or put back by the safety net): the free drawings stay
        # on the model - once, by the whole change of the transform
        from ..core import free_drawings

        free_drawings.follow(chunk)
    return err


def _internal_frame(chunk: Chunk) -> dict:
    """The camera centres of ``chunk`` in its internal frame ({key: centre}) with its georeference (``transform``,
    ``crs``): what :func:`_follow_internal_frame` compares the adjusted block with."""
    return {"centres": {c.key: np.asarray(c.center, float) for c in chunk.aligned_cameras},
            "transform": np.array(chunk.transform, float), "crs": chunk.crs}


def _follow_internal_frame(chunk: Chunk, frame: dict) -> dict | None:
    """The georeference after an adjustment that nothing held in its frame: a free adjustment fixes the gauge of the
    block in its own way and may scale, turn and move the whole block in the internal frame (Khutm, 2026-11-19: 7
    times, with scipy and the native solver), while ``chunk.transform`` still maps the frame of before - the photos
    out of place in the CRS until ``update_transform``. The transform follows the frame: composed with the
    similarity that puts the adjusted camera centres back on those of before, so the cameras stay where they were
    in the CRS whatever placed the chunk (references, ties, a transform set by hand). Nothing is done when the
    adjustment fitted the georeference itself (control points, bars, our own adjustment with references), when the
    GNSS positions of the photos held the block (their priors are in the internal frame) or on a chunk without a
    georeference. ``report["internal_frame"]`` of the optimisation: ``scale`` (of the new frame against the old),
    ``rotation_deg``, ``shift`` (RMS motion of the cameras in the units of the CRS, before the follow),
    ``residual_m`` (RMS of the cameras off the similarity: what the adjustment changed in the shape of the block),
    ``followed`` (the similarity differs from the identity by more than :data:`FRAME_FOLLOW_TOL` in scale, rotation
    or shift relative to the block), ``stale_products``. Followed, the rasters in the coordinate system that were
    current are stamped with the new transform (:func:`..core.stamps.rebase`: they did not move), the products in the
    internal frame (:data:`INTERNAL_PRODUCTS`) are marked in ``chunk.meta["frame_moved"]`` until rebuilt and said in
    the log. Returns it, None when nothing was judged."""
    from ..core import free_drawings, geometry
    from ..markers import gcp

    old = frame["transform"]
    if chunk.crs != frame["crs"] or not np.allclose(np.asarray(chunk.transform, float), old, rtol=0.0, atol=1e-12):
        return None  # the adjustment fitted the georeference again
    if np.allclose(old, np.eye(4), rtol=0.0, atol=1e-12):
        return None  # no georeference: the internal frame is the chunk's own
    report = chunk.meta.setdefault("sfm", {}).setdefault("optimize", {})
    if ((report.get("gnss") or {}).get("photos") or 0) > 0:
        return None  # the positions of the photos held the block in its frame
    keys = [c.key for c in chunk.aligned_cameras if c.key in frame["centres"]]
    if len(keys) < 3:
        return None
    new = np.array([chunk.camera(k).center for k in keys], float)
    was = np.array([frame["centres"][k] for k in keys], float)
    if not (np.all(np.isfinite(new)) and np.all(np.isfinite(was))) or not gcp._non_collinear(was):
        return None
    m = geometry.umeyama(new, was, with_scale=True)  # new internal -> old internal
    scale = float(np.cbrt(np.linalg.det(m[:3, :3])))
    rot = m[:3, :3] / scale
    angle = float(np.degrees(np.arccos(np.clip((np.trace(rot) - 1.0) / 2.0, -1.0, 1.0))))
    to_world = float(np.cbrt(abs(np.linalg.det(old[:3, :3]))))
    shift = float(np.sqrt(np.mean(np.sum((new - was) ** 2, axis=1)))) * to_world
    residual = float(np.sqrt(np.mean(np.sum((geometry.apply(m, new) - was) ** 2, axis=1)))) * to_world
    size = float(np.sqrt(np.mean(np.sum((was - was.mean(0)) ** 2, axis=1)))) or 1.0
    middle = new.mean(0)
    moved = float(np.linalg.norm(geometry.apply(m, middle[None])[0] - middle)) / size
    followed = max(abs(scale - 1.0), float(np.radians(angle)), moved) > FRAME_FOLLOW_TOL
    out = {"scale": 1.0 / scale, "rotation_deg": angle, "shift": shift, "residual_m": residual, "followed": followed}
    report["internal_frame"] = out
    if followed:
        from ..core import stamps

        free_drawings.follow(chunk)  # anything pending under the transform of before, first
        chunk.transform = old @ m
        drawings = chunk.meta.get("drawings")
        if drawings:  # the model stays where it was in the CRS: so do the drawings on it
            free_drawings.based(drawings, chunk.meta.get("alignment_id"), chunk.transform)
        # the rasters in the coordinate system did not move either: those current before are current now
        stamps.rebase(chunk, old, chunk.transform)
        from ..markers import flights

        flights.rebase(chunk, old, chunk.transform)  # the GPS offsets per flight, likewise
        # the products in the internal frame are no longer in it: marked until rebuilt (Chunk._set_product)
        inside = [name for name in INTERNAL_PRODUCTS if (chunk.products or {}).get(name)]
        out["stale_products"] = inside
        if inside:
            mark = chunk.meta.setdefault("frame_moved", {"products": []})
            mark["products"] = list(dict.fromkeys([*mark.get("products", []), *inside]))
            log.warning("camera optimisation: the internal frame moved (scale %.4g): %s no longer match the "
                        "cameras - build them again (dense cloud, model)", 1.0 / scale, ", ".join(inside))
        log.info("camera optimisation: the block moved in its internal frame (scale %.4g, %.2f degrees, cameras "
                 "%.3g CRS units) - the georeference follows it, the cameras stay where they were", 1.0 / scale,
                 angle, shift)
    return out


FRAME_FOLLOW_TOL = 1e-6  # the frame is followed when its scale, rotation (rad) or shift (share of the block) moved more
INTERNAL_PRODUCTS = ("point_cloud", "model", "model_textured")  # products written in the internal frame of the chunk


def _before_adjusting(chunk: Chunk) -> dict:
    """What COLMAP's formulation changes in ``chunk`` before it writes the adjusted model (the georeference and
    the markers fitted again after its free pass; the cameras, the calibration and the tie points, which are those
    of the model on disk): kept for :func:`_back_to_the_start`."""
    return {"transform": np.array(chunk.transform, float), "crs": chunk.crs, "levelled": "levelled" in chunk.meta,
            "markers": {m.key: None if m.position is None else np.array(m.position, float) for m in chunk.markers}}


def _back_to_the_start(chunk: Chunk, start: dict) -> None:
    """``chunk`` as it was when :func:`_before_adjusting` kept ``start``: the cameras, the calibration and the tie
    points from the model on disk (which an optimisation writes only at its end), the georeference and the markers
    from ``start``."""
    import_reconstruction(chunk, load_reconstruction(chunk))
    chunk.transform = np.array(start["transform"], float)
    chunk.crs = start["crs"]
    if not start["levelled"]:
        chunk.meta.pop("levelled", None)
    for m in chunk.markers:
        if m.key in start["markers"]:
            m.position = start["markers"][m.key]


def _for_every_sensor(record: dict, group: str, refined: dict, why: str | None = None) -> None:
    """COLMAP's adjustment holds a group of intrinsics for every camera it refines or for none: when ``record``
    (:func:`_calibration_check`) holds ``group`` for a sensor - or ``why`` says what the group goes with -, the
    other sensors that would refine it (``refined``: {sensor: whether it would}) are held with it, each with a
    note that says so."""
    if why is None:
        if not record["held"][group]:
            return
        why = f"with sensor {record['held'][group][0]} ({_EVERY_OR_NONE})"
    for sensor, would in refined.items():
        if would and sensor not in record["held"][group]:
            _hold(record, group, sensor, why)


def _whole_distortion(record: dict, held: set, tangential: dict, radial: dict) -> set:
    """COLMAP's adjustment refines the distortion of its cameras whole or not at all: when ``held`` (the groups
    the check holds) has one kind of distortion term and not the other, the other kind is held with it for every
    sensor that would refine it (``tangential``, ``radial``: {sensor: whether it would refine those terms}), each
    with a note in ``record`` that says so. Returns the groups to hold."""
    kinds = held & {"radial", "tangential"}
    if len(kinds) != 1:
        return held
    kind = next(iter(kinds))
    other, refined = ("tangential", tangential) if kind == "radial" else ("radial", radial)
    if not any(refined.values()):
        return held
    _for_every_sensor(record, other, refined, f"with the {kind} terms ({_WHOLE_OR_NOT})")
    return held | {other}


def _colmap_calibration_check(chunk: Chunk, rec, *, hold_undetermined: bool, positions: bool, use_markers: bool,
                              fit_principal_point: bool, marker_weight: int, progress: Progress | None = None,
                              walk: bool = True) -> tuple[dict, set, dict]:
    """:func:`_calibration_check` for COLMAP's adjustment of ``rec`` (its cameras as that adjustment has them: one
    focal length, :func:`_square_pixels`): on the problem of our own formulation that frees what COLMAP frees - the
    focal length, the distortion and, when asked, the principal point of every camera that is not fixed -, with
    ``use_markers`` the control points by their accuracy, the control bars and their measured markers, each
    measurement weighing ``marker_weight`` tie point observations as COLMAP's fixed points do; with ``positions``
    (the positions of the photos hold the block: COLMAP's pose priors) the positions by their accuracy and the
    focal length held, as that adjustment holds it. A reconstruction with rigs is not judged (the faces of
    360-degree photos are fixed cameras). COLMAP refines a group for every camera or for none, and the distortion
    - radial and tangential terms - whole or not at all: what is held for one sensor is held for all, and either
    kind of distortion term takes the other with it. Returns the record, the groups to hold and the focal
    lengths to walk to their lens prior ({sensor: prior}, :func:`_calibration_check`)."""
    from . import bundle

    if not hold_undetermined:
        return _check_record(False), set(), {}
    try:
        pb, ids = bundle.problem_from_chunk(chunk, rec, use_markers=use_markers, gnss="plain" if positions else "off",
                                            fit_principal_point=fit_principal_point, hold_focal=positions)
    except ValueError as exc:  # rigs: our formulation does not take them
        return _check_record(True, str(exc)), set(), {}
    record, held, lost = _calibration_check(chunk, rec, pb, ids, True, together=True,
                                            marker_weight=max(1, int(marker_weight)), progress=progress, walk=walk)
    groups = {group for held_groups in held.values() for group in held_groups}
    if groups & {"radial", "tangential"}:
        sensors = _camera_sensors(chunk, rec, ids["cameras"])
        free = bundle._free_intrinsics(pb)
        would = {kind: {sensors[c]: any(k in bundle.intrinsic_groups(model)[kind] for k in free[c])
                        for c, (model, *_rest) in enumerate(pb.cameras)} for kind in ("tangential", "radial")}
        groups = _whole_distortion(record, groups, would["tangential"], would["radial"])
    return record, groups, lost


def _optimize_colmap(chunk: Chunk, fit_principal_point: bool, use_markers: bool, marker_weight: int, gnss: str,
                     progress: Progress, hold_undetermined: bool = True) -> float:
    """:func:`optimize_cameras` with COLMAP's adjustment. ``hold_undetermined``: each group of the intrinsics is
    refined only where the block determines it (:func:`_colmap_calibration_check`, once, before the first
    adjustment: what it holds is held in every adjustment of the run, ``report["intrinsics"]``); a run that moves
    a focal length or a first radial term it refined too far (:func:`.bundle.runaways`) is run again from the
    start (:func:`_back_to_the_start`) with that group held - the focal lengths, or the distortion, of every
    camera: COLMAP refines a group for all of them or for none."""
    import pycolmap

    from ..markers import gcp
    from . import bundle

    def errors():
        out = {}
        rows = gcp.marker_errors(chunk)
        bar_rows = [r for r in gcp.scalebar_errors(chunk) if r["enabled"]]
        for kind in ("control", "check"):
            e = [r["error"] for r in rows if r["type"] == kind and r["error"] is not None]
            out[kind] = float(np.sqrt(np.mean(np.square(e)))) if e else None
            e = [r["error"] for r in bar_rows if r["type"] == kind and r["error"] is not None]
            out[f"scalebar_{kind}"] = float(np.sqrt(np.mean(np.square(e)))) if e else None
        return out

    controls = gcp.control_markers(chunk)
    bars = gcp.control_scalebars(chunk) if use_markers else []
    with_gcps = use_markers and len(controls) >= 3
    constrained = fixed_points_hold(chunk, use_markers)  # fewer control points do not place the chunk
    start = _before_adjusting(chunk) if hold_undetermined else None
    check = None  # the record of the check of the calibrations (report["intrinsics"]), made once
    undetermined: set = set()  # the groups held by that check, then by its guard
    walked = None  # the focal lengths walked to their lens prior (ruling R24), once
    first = None  # the errors before the optimisation
    while True:  # once, or again from the start with what ran away held
        rec = load_reconstruction(chunk)
        drop_missing_points(rec)  # models written from imported poses by earlier versions
        if constrained:
            gcp.update_transform(chunk)  # the reference coordinates and the bars in the internal frame
        before = errors() if constrained else {}
        first = before if first is None else first
        priors, held = ([], []) if gnss == "off" or constrained else _gnss_priors(chunk, rec)
        solver = None
        progress(0.1, "Optimizing camera alignment" + (" on the control points and scale bars" if constrained else "")
                 + (f" held by the GNSS positions of {len(priors)} photos" if priors else ""))
        _square_pixels(chunk, rec)
        opts = pycolmap.BundleAdjustmentOptions()
        if check is None:
            # the radial walk waits for the walk to the lens prior (judged again where that is followed)
            check, undetermined, lost = _colmap_calibration_check(
                chunk, rec, hold_undetermined=hold_undetermined, positions=bool(priors), use_markers=constrained,
                fit_principal_point=fit_principal_point, marker_weight=marker_weight,
                progress=progress.sub(0.0, 0.08), walk=walked is not None)
            if walked is None:
                walked = _to_lens_prior(chunk, lost, progress.sub(0.0, 0.08)) if lost else []
                if any(w["followed"] for w in walked):  # the block is elsewhere now: from there, judged again
                    start, check = _before_adjusting(chunk), None
                    continue
                if check.pop("radial_walk_deferred", False):  # the same block: judged again, the radial terms walked
                    check, undetermined, lost = _colmap_calibration_check(
                        chunk, rec, hold_undetermined=hold_undetermined, positions=bool(priors),
                        use_markers=constrained, fit_principal_point=fit_principal_point,
                        marker_weight=marker_weight, progress=progress.sub(0.0, 0.08))
            _note_lens_prior(check, walked)
        try:
            opts.refine_principal_point = fit_principal_point and "principal_point" not in undetermined
        except AttributeError:  # pragma: no cover - option name differs between versions
            pass
        if "focal" in undetermined:
            opts.refine_focal_length = False
        if undetermined & {"radial", "tangential"}:  # COLMAP's distortion is one option: whole or not at all
            opts.refine_extra_params = False
        fixed_cams = _rec_fixed_cameras(chunk, rec)
        before_run = {cid: (cam.model.name, list(cam.params)) for cid, cam in rec.cameras.items()}
        if constrained:  # the block first finds its own shape and calibration, then bends to the references
            _adjust(rec, _at_most(opts, FREE_PASS_ITERATIONS), fixed_cameras=fixed_cams)
            _restore_sensor_models(chunk, rec)
            import_reconstruction(chunk, rec)
            gcp.update_transform(chunk)
            _square_pixels(chunk, rec)
            progress(0.5, "Optimizing camera alignment on the control points and scale bars")
        copies = max(1, int(marker_weight))
        points = []
        if constrained:
            fixed = _control_markers(chunk) if with_gcps else {}
            anchors = bar_anchors(chunk, bars, fixed) if bars else {}
            points = [(chunk.marker_by_key(k), X) for k, X in {**fixed, **anchors}.items()]
        pids, used = _fixed_points(chunk, rec, copies, points) if points else ([], set())
        placed = np.array([rec.points3D[pid].xyz for pid in pids[::copies]]) if pids else np.zeros((0, 3))
        steps = 0
        if len(placed) >= 3 and gcp._non_collinear(placed):
            starts = [m.position for m, _ in points if m.key in used]  # where the block sees them now
            observations = sum(p.track.length() for p in rec.points3D.values())
            if observations > SUBSET_OBSERVATIONS:  # the continuation on the strongest tracks, then everything
                sub = _subset(rec, pids, SUBSET_OBSERVATIONS)
                steps = _adjust_towards(sub, opts, pids, copies, starts, fixed_cams, progress.sub(0.5, 0.3))
                _transfer_poses(sub, rec)
                for pid in pids:
                    rec.points3D[pid].xyz = sub.points3D[pid].xyz
                del sub
                progress(0.8, "Adjustment of all the tie points on the control points")
                _retriangulate(rec, skip=pids)  # the other points follow the cameras before the adjustment
                rec.update_point_3d_errors()
                dropped = _drop_stale_points(rec, STALE_POINT_PX, skip=pids)  # what no longer fits the cameras
                log.info("control points: %d steps, %d tie points dropped, %d kept", steps, dropped,
                         rec.num_points3D())
                _adjust(rec, _at_most(opts, FINAL_PASS_ITERATIONS), constant_points=pids, fixed_cameras=fixed_cams)
            else:
                steps = _adjust_towards(rec, opts, pids, copies, starts, fixed_cams, progress.sub(0.5, 0.45))
        else:
            pids, points = _drop_points(rec, pids), []
            if constrained and gnss != "off":  # the markers could not be fixed: the positions hold the block
                priors, held = _gnss_priors(chunk, rec)
            if priors:
                solver = _solver_outcome(_adjust_with_priors(rec, opts, priors, fixed_cams), len(priors))
            else:
                _adjust(rec, opts, fixed_cameras=fixed_cams)
        moved = {}
        if check["checked"]:  # the guard: a focal length or a first radial term the run refined and moved too far
            refined = {"focal": opts.refine_focal_length and not priors, "radial": opts.refine_extra_params}
            for cid, (model, params) in before_run.items():
                if cid in fixed_cams or rec.cameras[cid].model.name != model:
                    continue
                groups = bundle.intrinsic_groups(model)
                free = [k for name in ("focal", "radial") if refined[name] for k in groups[name]]
                ran = bundle.runaways(model, params, rec.cameras[cid].params, free)
                if ran:
                    moved[cid] = ran
        if not moved:
            break
        cameras = [cid for cid in before_run if cid not in fixed_cams]
        sensors = dict(zip(cameras, _camera_sensors(chunk, rec, cameras)))
        for cid, groups in moved.items():
            for group, amount in groups.items():
                undetermined.add(group)
                _hold(check, group, sensors[cid], _moved_note(group, amount))
        for group in sorted({group for groups in moved.values() for group in groups}):
            _for_every_sensor(check, group, {sensors[cid]: True for cid in cameras})
        if opts.refine_extra_params:  # the radial terms held: the tangential ones of the run go with them
            terms = {kind: {sensors[cid]: bool(bundle.intrinsic_groups(before_run[cid][0])[kind]) for cid in cameras}
                     for kind in ("tangential", "radial")}
            undetermined = _whole_distortion(check, undetermined, terms["tangential"], terms["radial"])
        _back_to_the_start(chunk, start)
    pids = _drop_points(rec, pids)
    _restore_sensor_models(chunk, rec)
    rec.update_point_3d_errors()  # the adjustment does not refresh the stored errors
    chunk._before_product_write("reconstruction")
    rec.write(str(chunk.product_path("reconstruction")))
    import_reconstruction(chunk, rec)
    err = float(rec.compute_mean_reprojection_error())
    used = used if points else set()
    report = {"reprojection_error": err,
              "control_points": sum(1 for m in controls if m.key in used) if with_gcps else 0,
              "scale_bars": sum(1 for sb in bars if {sb.marker_a, sb.marker_b} <= used), "steps": steps}
    holding = bool(solver and solver["usable"])  # a solve that cannot be used held nothing
    report["gnss"] = {"mode": gnss, "photos": len(priors) if holding else 0,
                      "states": _gnss_states(held) if holding else {}, **(solver or {})}
    report["focal_held"] = _focal_held(FOCAL_HELD_BY_POSITIONS if holding else None, check)
    report["intrinsics"] = check
    if points or gcp.control_scalebars(chunk):
        gcp.update_transform(chunk)  # the bars and the control points on the adjusted block
    else:
        chunk.triangulate_markers()
    if points:
        report.update({"before": first, "after": errors()})
    chunk.meta.setdefault("sfm", {})["reprojection_error"] = err
    chunk.meta["sfm"]["optimize"] = report
    progress(1.0, f"Mean reprojection error {err:.3f} px")
    return err


def _drop_points(rec, pids: list[int]) -> list[int]:
    """Take the fixed marker points out of the reconstruction again (their observations were
    appended last to their images). Returns []."""
    added: dict[int, int] = {}
    for pid in pids:
        for el in rec.points3D[pid].track.elements:
            added[el.image_id] = added.get(el.image_id, 0) + 1
        rec.delete_point3D(pid)
    for iid, n in added.items():
        pts = rec.images[iid].points2D
        for _ in range(n):
            pts.pop()
    return []


def camera_view_graph(chunk: Chunk) -> dict[int, dict[int, int]]:
    """Number of shared tie points between aligned cameras (for neighbour selection)."""
    rec = load_reconstruction(chunk)
    names = {v: int(k) for k, v in chunk.meta["sfm"]["names"].items()}
    img_to_key = {iid: names[img.name] for iid, img in rec.images.items() if img.name in names}
    graph: dict[int, dict[int, int]] = {k: {} for k in img_to_key.values()}
    for p in rec.points3D.values():
        ids = sorted({el.image_id for el in p.track.elements})
        keys = [img_to_key[i] for i in ids if i in img_to_key]
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                graph[a][b] = graph[a].get(b, 0) + 1
                graph[b][a] = graph[b].get(a, 0) + 1
    return graph
