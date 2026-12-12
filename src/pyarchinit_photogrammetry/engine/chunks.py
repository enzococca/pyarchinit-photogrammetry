"""Align chunks and merge chunks (as *Workflow > Align Chunks* and *Merge Chunks*).

Aligning
--------
:func:`align_chunks` brings chunks into the world frame of a reference chunk. Only
``chunk.transform`` changes (and the CRS, which becomes the reference's): photos, tie
points, dense cloud and mesh stay in the chunk's internal frame. The similarity (rotation,
translation and scale, or no scale with ``fix_scale``) comes from:

``markers``  markers with the same label in both chunks (at least 3), least squares;
``cameras``  photos present in both chunks (the same file, or the same label when the label
             is unique in both): least squares on the camera centres, or the rotation from
             the camera orientations when the common photos are 1-2 or lie on a line;
``points``   registration of the dense clouds (the tie points of a chunk without one): an
             initial guess from the common markers, from the georeference (both chunks in a
             projected CRS, or both referenced in the same local grid) or from the common
             photos, else a global registration (FPFH descriptors from Open3D matched with
             RANSAC), refined by a scaled point-to-plane ICP. A result is accepted when most
             of the overlapping points fit and, with colours, the texture agrees on both sides.
             From an initial guess, the ICP runs on the part of a large reference around the
             chunk placed by it (in plan, at any height), thinned there and not over the
             whole survey: a small detail keeps the density of the reference where it lies.
             A height error of the georeference that the points agree on (the GPS of a
             drone) is taken out before the ICP.

Estimates are computed in local frames (world coordinates minus a rounded offset), so
national grid or UTM coordinates (millions of metres) lose no precision. Residuals are in
the units of the reference's world frame (metres once it is georeferenced or scaled).
A reference that is still an unlevelled local frame is levelled first (as building its DEM
would do later), so that the chunks aligned to it keep its frame. The DEM and orthomosaic
of an aligned chunk were written in its old frame: build them again.

Merging
-------
:func:`merge_chunks` makes a new chunk in the frame of the first chunk (its internal frame,
transform and CRS): sensors and cameras with new keys (a photo present in several chunks is
kept once), markers merged by label (projections combined, positions triangulated again),
scale bars, tie points, dense clouds and (optionally) meshes concatenated, and a COLMAP
model of the merged cameras, so depth maps, dense cloud, mesh, DEM and orthomosaic can be
built again on the merged chunk. DEMs, orthomosaics and textures are not merged. The
chunks should share the world frame (aligned or georeferenced in a CRS) before merging.
"""
from __future__ import annotations

import logging
import os
import shutil
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Iterable

import numpy as np

from ..core import crs as crs_mod
from ..core import geometry
from ..core.camera import Camera, Reference, Sensor
from ..core.marker import Marker, Projection, ScaleBar
from ..core.pointcloud import PointCloud
from ..core.progress import Progress, as_progress
from ..gnss.frames import Legacy

log = logging.getLogger(__name__)

# what converts points from the system of one chunk to another's: they carry no frame and epoch, and from or to ITRF2020
# convert as gnss.frames.legacy_transform does (core.crs.transform_points with legacy, whose warning names them)
ALIGNED_POINTS = "the points of a chunk aligned on another"
ALIGNED_MARKERS = "the markers of a chunk aligned on another"
MERGED_POINTS = "the points of a chunk merged into another"
MERGED_MARKERS = "the markers of the merged chunks"
SHOWN_POINTS = "the points of a chunk shown or compared with another"

if TYPE_CHECKING:  # pragma: no cover
    from ..core.chunk import Chunk
    from ..core.document import Document

ALIGN_METHODS = ("markers", "points", "cameras")
INITIAL_GUESSES = ("auto", "markers", "reference", "cameras", "global")

# A registration is accepted when, among the points that fall on the other cloud (within
# OVERLAP_RADIUS x the final ICP distance), this fraction lies within the final distance.
MIN_INLIER_RATIO = 0.6
OVERLAP_RADIUS = 5.0
MIN_OVERLAP = 0.02  # and at least this fraction of the points overlaps
MIN_COLOR_CORR = 0.4  # and, with colours, the brightness of the matched points agrees this much
# ... or, from a position (not the global registration), the texture lines up there: the brightness
# averaged in cells of half the fit distance agrees at least MIN_LOCATED_CORR, and by MIN_COLOUR_CONTRAST
# more than with the chunk moved COLOUR_SHIFT x the fit distance aside (another day, another light).
MIN_LOCATED_CORR = 0.15
MIN_COLOUR_CONTRAST = 0.1
COLOUR_SHIFT = 5.0
MAX_SCALE_CHANGE = 1.25  # the ICP may change the scale of its initial position by this factor at most


# ------------------------------------------------------------------ helpers
def affine_inverse(m: np.ndarray) -> np.ndarray:
    """Inverse of a 4x4 affine transform (exact for large translations)."""
    m = np.asarray(m, float)
    a = np.linalg.inv(m[:3, :3])
    out = np.eye(4)
    out[:3, :3] = a
    out[:3, 3] = -a @ m[:3, 3]
    return out


def _translation(t) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = t
    return m


def _scale_of(m: np.ndarray) -> float:
    return float(np.cbrt(np.linalg.det(np.asarray(m, float)[:3, :3])))


def _rigid_pose(similarity: np.ndarray, pose: np.ndarray) -> np.ndarray:
    """A camera pose (world_from_cam, rigid) moved by a similarity: the centre goes through
    the similarity, the axes turn with its rotation (the scale stays out of the pose)."""
    s = _scale_of(similarity)
    out = np.eye(4)
    out[:3, :3] = (similarity[:3, :3] / s) @ pose[:3, :3]
    out[:3, 3] = geometry.apply(similarity, pose[:3, 3])
    return out


def _spread(points: np.ndarray, ratio: float = 0.05) -> bool:
    """Whether points span a plane (not all close to a line)."""
    if len(points) < 3:
        return False
    s = np.linalg.svd(points - points.mean(0), compute_uv=False)
    return bool(s[0] > 0 and s[1] > ratio * s[0])


def _path_key(path: str) -> str:
    return os.path.normcase(os.path.realpath(str(path)))


def _list(m: np.ndarray) -> list:
    return np.asarray(m, float).tolist()


def resolve_chunk(doc: "Document", item) -> "Chunk":
    """A chunk of ``doc`` from a Chunk, its key (int) or its label (str; a key as text
    also works when no chunk has that label)."""
    from ..core.chunk import Chunk

    if isinstance(item, Chunk):
        if not any(c is item for c in doc.chunks):
            raise ValueError(f"chunk {item.label!r} does not belong to this document")
        return item
    if isinstance(item, (int, np.integer)) and not isinstance(item, bool):
        found = [c for c in doc.chunks if c.key == int(item)]
    else:
        found = [c for c in doc.chunks if c.label == str(item)] or [c for c in doc.chunks if str(c.key) == str(item)]
    if not found:
        raise KeyError(f"no chunk {item!r} in the document")
    return found[0]


def _resolve_many(doc: "Document", items) -> list["Chunk"]:
    out = []
    for item in items:
        ch = resolve_chunk(doc, item)
        if not any(c is ch for c in out):
            out.append(ch)
    return out


class _Frame:
    """Local frame of a chunk: world coordinates minus a rounded offset near its cameras.
    ``L`` maps internal coordinates to the local frame (a similarity with small numbers)."""

    def __init__(self, chunk: "Chunk"):
        self.chunk = chunk
        T = np.asarray(chunk.transform, float)
        self.offset = np.round(geometry.apply(T, _anchor(chunk)))
        self.L = T.copy()
        self.L[:3, 3] -= self.offset
        self.scale = _scale_of(T)

    def local(self, internal: np.ndarray) -> np.ndarray:
        return geometry.apply(self.L, internal)

    def pose(self, camera: Camera) -> np.ndarray:
        return _rigid_pose(self.L, camera.transform)


def _anchor(chunk: "Chunk") -> np.ndarray:
    cams = chunk.aligned_cameras
    if cams:
        return np.median(np.array([c.center for c in cams]), axis=0)
    pos = [m.position for m in chunk.markers if m.position is not None]
    if pos:
        return np.median(np.array(pos), axis=0)
    tp = chunk.tie_points
    if tp is not None and len(tp):
        return np.median(tp.xyz, axis=0)
    return np.zeros(3)


def _new_transform(W: np.ndarray, frame: _Frame, ref_frame: _Frame) -> np.ndarray:
    """``chunk.transform`` after alignment: internal -> local (frame) -> reference local -> world."""
    T = W @ frame.L
    T[:3, 3] += ref_frame.offset
    return T


def _delta(W: np.ndarray, frame: _Frame, ref_frame: _Frame) -> np.ndarray:
    """The same alignment from the old world coordinates of the chunk to the reference's."""
    D = W.copy()
    D[:3, 3] = W[:3, 3] - W[:3, :3] @ frame.offset + ref_frame.offset
    return D


# ------------------------------------------------------------------ correspondences
def marker_position(chunk: "Chunk", marker: Marker) -> np.ndarray | None:
    """Internal position of a marker: the stored one, else triangulated from its
    projections (at least two aligned photos) without changing the marker."""
    if marker.position is not None:
        return np.asarray(marker.position, float)
    cams = {c.key: c for c in chunk.cameras}
    views, obs = [], []
    for key, proj in marker.projections.items():
        cam = cams.get(key)
        if cam is None or not (cam.enabled and cam.aligned):
            continue
        norm = chunk.sensor(cam).unproject([[proj.x, proj.y]])[0]
        if not np.isfinite(norm).all():  # a pixel the lens model cannot invert: no ray
            continue
        views.append(geometry.PinholeView(cam.transform))
        obs.append(norm)
    if len(views) < 2:
        return None
    return geometry.triangulate(views, np.asarray(obs))


def common_markers(chunk: "Chunk", ref: "Chunk") -> tuple[list[str], np.ndarray, np.ndarray]:
    """Labels and internal positions (in ``chunk`` and in ``ref``) of the markers with the
    same label in both chunks and a position in each."""
    ref_by_label: dict[str, Marker] = {}
    for m in ref.markers:
        ref_by_label.setdefault(m.label, m)
    labels, src, dst, seen = [], [], [], set()
    for m in chunk.markers:
        if m.label in seen or m.label not in ref_by_label:
            continue
        seen.add(m.label)
        p, q = marker_position(chunk, m), marker_position(ref, ref_by_label[m.label])
        if p is None or q is None:
            continue
        labels.append(m.label)
        src.append(p)
        dst.append(q)
    return labels, np.reshape(np.array(src, float), (-1, 3)), np.reshape(np.array(dst, float), (-1, 3))


def common_cameras(chunk: "Chunk", ref: "Chunk") -> list[tuple[Camera, Camera]]:
    """Aligned photos present in both chunks: the same file first, then the same label
    when the label is unique in each chunk (photos copied to another folder)."""
    ref_cams = [c for c in ref.cameras if c.enabled and c.aligned]
    by_path: dict[str, Camera] = {}
    for c in ref_cams:
        by_path.setdefault(_path_key(c.path), c)
    pairs, used_ref, used = [], set(), set()
    for c in chunk.cameras:
        if not (c.enabled and c.aligned):
            continue
        r = by_path.get(_path_key(c.path))
        if r is not None and r.key not in used_ref:
            pairs.append((c, r))
            used_ref.add(r.key)
            used.add(c.key)
    n_chunk = Counter(c.label for c in chunk.cameras)
    n_ref = Counter(c.label for c in ref.cameras)
    by_label = {c.label: c for c in ref_cams if n_ref[c.label] == 1 and c.key not in used_ref}
    for c in chunk.cameras:
        if c.key in used or not (c.enabled and c.aligned) or n_chunk[c.label] != 1:
            continue
        r = by_label.pop(c.label, None)
        if r is not None:
            pairs.append((c, r))
    return pairs


def _rotation_mean(rotations: Iterable[np.ndarray]) -> np.ndarray:
    u, _, vt = np.linalg.svd(np.sum(list(rotations), axis=0))
    d = np.sign(np.linalg.det(u @ vt)) or 1.0
    return u @ np.diag([1.0, 1.0, d]) @ vt


def pose_similarity(src: list[np.ndarray], dst: list[np.ndarray], with_scale: bool = True) -> np.ndarray:
    """Similarity mapping camera poses ``src`` onto ``dst`` (world_from_cam, rigid, same
    photos in two frames): least squares on the centres when they span a plane, else the
    mean rotation of the orientations with scale and translation from the centres."""
    cs = np.array([p[:3, 3] for p in src], float)
    cd = np.array([p[:3, 3] for p in dst], float)
    if len(cs) >= 3 and _spread(cs) and _spread(cd):
        return geometry.umeyama(cs, cd, with_scale=with_scale)
    rot = _rotation_mean(d[:3, :3] @ s[:3, :3].T for s, d in zip(src, dst))
    ms, md = cs.mean(0), cd.mean(0)
    xs, xd = cs - ms, cd - md
    scale = 1.0
    if with_scale:
        den = float((xs ** 2).sum())
        if len(cs) < 2 or den <= 1e-20 * max(1.0, float((ms ** 2).sum())):
            raise ValueError("the scale needs at least two common photos taken from different places "
                             "(or fix the scale)")
        scale = float(np.sum(xd * (xs @ rot.T)) / den)
    return geometry.compose_similarity(scale, rot, md - scale * rot @ ms)


def _residuals(W: np.ndarray, labels: list[str], src: np.ndarray, dst: np.ndarray) -> list[dict]:
    d = geometry.apply(W, src) - dst
    return [{"label": lab, "error": float(np.linalg.norm(v)), "dx": float(v[0]), "dy": float(v[1]),
             "dz": float(v[2])} for lab, v in zip(labels, d)]


def _rmse(res: list[dict]) -> float | None:
    errs = [r["error"] for r in res]
    return float(np.sqrt(np.mean(np.square(errs)))) if errs else None


# ------------------------------------------------------------------ methods
def _align_markers(ch, ref, frame, ref_frame, fix_scale) -> tuple[np.ndarray, dict]:
    labels, src, dst = common_markers(ch, ref)
    if len(labels) < 3:
        raise ValueError(f"{ch.label}: {len(labels)} markers in common with {ref.label} "
                         f"(at least 3 with the same label and a position are needed)")
    src, dst = frame.local(src), ref_frame.local(dst)
    if not (_spread(src, 1e-3) and _spread(dst, 1e-3)):
        raise ValueError(f"{ch.label}: the markers in common with {ref.label} lie on a line")
    W = geometry.umeyama(src, dst, with_scale=not fix_scale)
    res = _residuals(W, labels, src, dst)
    return W, {"method": "markers", "correspondences": len(labels), "residuals": res, "rmse": _rmse(res),
               "max_error": max(r["error"] for r in res)}


CAMERA_OUTLIER_FACTOR = 5.0  # a common photo further than this many median residuals from the robust fit is left out
CAMERA_OUTLIER_FLOOR = 0.002  # ... and never closer than this share of the spread of the photos (RMS from their middle)
CAMERA_OUTLIER_SAMPLES = 400  # triples of photos tried by the robust fit (all of them when there are fewer)


def robust_inliers(src: np.ndarray, dst: np.ndarray, with_scale: bool = True,
                   factor: float = CAMERA_OUTLIER_FACTOR, samples: int = CAMERA_OUTLIER_SAMPLES,
                   floor: float = CAMERA_OUTLIER_FLOOR, seed: int = 0) -> tuple[np.ndarray, bool]:
    """Which of the corresponding points ``src`` -> ``dst`` a similarity can hold together, robust to a few absurd
    ones (a photo placed kilometres away in its chunk: Khutm 2026-11-19, RMSE 206 m with it): the least median of
    squares over triples of points (every triple up to ``samples``, else a random ``samples`` of them), then the
    points within ``factor`` times the median residual of the best triple's fit (never less than ``floor`` times
    the spread of ``dst``: the photos of a block are not equally well placed - obliques, edges), fitted again on
    those and judged once more. A triple close to a line (:func:`_spread`) is not tried. Fewer than four points, points on a line, or a robust fit that keeps fewer than half of
    them: all are kept and the check did not run. Returns ``(mask, ran)``."""
    from itertools import combinations

    src, dst = np.asarray(src, float), np.asarray(dst, float)
    n = len(src)
    keep = np.ones(n, bool)
    if n < 4:
        return keep, False
    combos = list(combinations(range(n), 3)) if n * (n - 1) * (n - 2) // 6 <= samples else None
    rng = np.random.default_rng(seed)
    best, best_med = None, np.inf
    for t in range(samples if combos is None else len(combos)):
        idx = list(combos[t]) if combos is not None else list(rng.choice(n, 3, replace=False))
        # a triple close to a line fits the photos of that line and leaves the turn about it free: on a block whose
        # photos in common are mostly one strip it can beat the triples that hold the block and keep the strip alone
        if not (_spread(src[idx]) and _spread(dst[idx])):
            continue
        try:
            m = geometry.umeyama(src[idx], dst[idx], with_scale=with_scale)
        except (ValueError, np.linalg.LinAlgError):
            continue
        med = float(np.median(np.linalg.norm(geometry.apply(m, src) - dst, axis=1)))
        if med < best_med:
            best, best_med = m, med
    if best is None:
        return keep, False
    span = float(np.sqrt(np.mean(np.sum((dst - dst.mean(0)) ** 2, axis=1))))
    for _ in range(2):  # the triple's fit, then the fit on the photos it keeps
        err = np.linalg.norm(geometry.apply(best, src) - dst, axis=1)
        med = float(np.median(err))
        tol = max(factor * med, floor * span)
        inside = err <= tol
        if inside.sum() < max(3, (n + 1) // 2) or not (_spread(src[inside]) and _spread(dst[inside])):
            return np.ones(n, bool), False
        keep = inside
        best = geometry.umeyama(src[keep], dst[keep], with_scale=with_scale)
    return keep, True


def _align_cameras(ch, ref, frame, ref_frame, fix_scale) -> tuple[np.ndarray, dict]:
    pairs = common_cameras(ch, ref)
    if not pairs or (len(pairs) < 2 and not fix_scale):
        raise ValueError(f"{ch.label}: {len(pairs)} aligned photos in common with {ref.label} "
                         f"(at least 2 are needed, 1 with a fixed scale)")
    src = [frame.pose(c) for c, _ in pairs]
    dst = [ref_frame.pose(r) for _, r in pairs]
    labels = [c.label for c, _ in pairs]
    cs, cd = np.array([p[:3, 3] for p in src]), np.array([p[:3, 3] for p in dst])
    # a photo placed absurdly in one of the chunks (an exported orthophoto among the photos) is left out of the fit
    keep, checked = robust_inliers(cs, cd, with_scale=not fix_scale)
    if not checked and len(pairs) >= 4:
        log.warning("%s: the %d photos in common with %s could not be checked for one out of place (they lie nearly on "
                    "a line, or too few agree): all are used", ch.label, len(pairs), ref.label)
    W = pose_similarity([s for s, k in zip(src, keep) if k], [d for d, k in zip(dst, keep) if k],
                        with_scale=not fix_scale)
    res = _residuals(W, labels, cs, cd)
    rot = W[:3, :3] / _scale_of(W)
    for r, s, d, k in zip(res, src, dst, keep):
        delta = d[:3, :3].T @ rot @ s[:3, :3]
        r["angle_deg"] = float(np.degrees(np.arccos(np.clip((np.trace(delta) - 1) / 2, -1.0, 1.0))))
        if not k:
            r["rejected"] = True
    used = [r for r in res if not r.get("rejected")]
    rejected = [r["label"] for r in res if r.get("rejected")]
    if rejected:
        log.warning("%s: %d photos in common with %s left out of the fit (too far from where the others put them): "
                    "%s", ch.label, len(rejected), ref.label, ", ".join(rejected))
    return W, {"method": "cameras", "correspondences": len(used), "residuals": res, "rmse": _rmse(used),
               "max_error": max(r["error"] for r in used),
               "max_angle_deg": max(r["angle_deg"] for r in used), "rejected": rejected,
               "rmse_all": _rmse(res), "robust_check": bool(checked)}


def _registration_points(chunk: "Chunk") -> tuple[PointCloud, str]:
    """The cloud used to register a chunk, whole: its dense cloud, or its tie points when there is none."""
    pc, kind = chunk.point_cloud, "point_cloud"
    if pc is None or len(pc) < 100:
        pc, kind = chunk.tie_points, "tie_points"
    if pc is None or len(pc) < 20:
        raise ValueError(f"{chunk.label}: no dense cloud or tie points to register")
    return pc, kind


def _pick(n: int, max_points: int, seed: int = 0) -> np.ndarray | None:
    """Sorted indices of ``max_points`` of ``n`` points picked at random (deterministic: ``seed``);
    ``None`` when there are no more than ``max_points``."""
    if n <= max_points:
        return None
    return np.sort(np.random.default_rng(seed).choice(n, max_points, replace=False))


def _thinned(xyz: np.ndarray, rgb: np.ndarray | None, max_points: int,
             seed: int = 0) -> tuple[np.ndarray, np.ndarray | None]:
    """At most ``max_points`` of the points, picked at random (deterministic: ``seed``) and kept in their order."""
    pick = _pick(len(xyz), max_points, seed)
    if pick is not None:
        xyz, rgb = xyz[pick], (rgb[pick] if rgb is not None else None)
    return xyz, rgb


def registration_cloud(chunk: "Chunk", max_points: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray | None, str]:
    """Internal coordinates and colours of the points used to register a chunk (dense
    cloud, or tie points when there is none), randomly thinned to ``max_points``."""
    pc, kind = _registration_points(chunk)
    return (*_thinned(pc.xyz, pc.rgb, max_points, seed), kind)


CROP_MARGIN = 0.1  # reference around a placed chunk: its plan box grown by the ICP start + this x its size
CROP_GAIN = 0.5  # ... used when it keeps less than this share of a reference that has to be thinned anyway


def _plan_masks(xyz: np.ndarray, L: np.ndarray, boxes: list[np.ndarray], block: int = 2_000_000) -> list[np.ndarray]:
    """Per box ``(xmin, ymin, xmax, ymax)`` in a local frame, the points of ``xyz`` (internal
    coordinates) that ``L`` (internal -> local) puts inside it in plan, at any height. Only x and
    y are computed, a block at a time: the reference of a drone survey can have tens of
    millions of points."""
    masks = [np.zeros(len(xyz), bool) for _ in boxes]
    for s in range(0, len(xyz), block):
        part = xyz[s:s + block]
        x = part @ L[0, :3] + L[0, 3]
        y = part @ L[1, :3] + L[1, 3]
        for box, mask in zip(boxes, masks):
            mask[s:s + block] = (x >= box[0]) & (x <= box[2]) & (y >= box[1]) & (y <= box[3])
    return masks


def reference_crops(xyz: np.ndarray, rgb: np.ndarray | None, L: np.ndarray, boxes: list[np.ndarray],
                    max_points: int, seed: int = 0) -> list[tuple[np.ndarray, np.ndarray | None] | None]:
    """Per plan box (see :func:`_plan_masks`), the points of the reference inside it (internal
    coordinates and colours), thinned to ``max_points`` as :func:`_thinned` would thin them; ``None``
    when the box is not worth it: the reference is not thinned anyway (it fits in ``max_points``),
    the box keeps ``CROP_GAIN`` of it or more, or fewer than 100 points (a guess placing the chunk
    where the reference has next to nothing: the whole reference, as before). The indices are thinned
    before the points are gathered: a box can hold millions of points of a large survey."""
    if len(xyz) <= max_points or not boxes:
        return [None] * len(boxes)
    out = []
    for mask in _plan_masks(xyz, L, boxes):
        idx = np.flatnonzero(mask)
        del mask
        if not 100 <= len(idx) < CROP_GAIN * len(xyz):
            out.append(None)
            continue
        pick = _pick(len(idx), max_points, seed)
        if pick is not None:
            idx = idx[pick]
        out.append((xyz[idx], rgb[idx] if rgb is not None else None))
    return out


HEIGHT_SAMPLE = 20_000  # points of the placed chunk compared in height with the reference below them
HEIGHT_CONSISTENCY = 0.25  # a height shift is taken when the IQR of the differences is below this x the shift
HEIGHT_MIN_SHIFT = 10.0  # ... and when it is above this x the distance of a fit: smaller ones are left to the ICP


def height_shift(placed: np.ndarray, dst: np.ndarray, radius: float, sample: int = HEIGHT_SAMPLE,
                 seed: int = 4) -> tuple[float | None, dict]:
    """The vertical offset between a chunk placed by an initial guess (``placed``, reference local
    coordinates) and the reference points ``dst`` below or above it: for every point of the chunk the
    nearest reference point in plan (within ``radius``), the median of their height differences.
    Returns ``(shift, stats)``: the shift to add to the chunk's heights, ``None`` when the differences
    are not consistent (their interquartile range above ``HEIGHT_CONSISTENCY`` x the shift: a guess
    that is right in height, a chunk too far off in plan, or a relief the comparison cannot follow)
    or when fewer than 30 % of the points have a reference point near them in plan."""
    from scipy.spatial import cKDTree

    pick = _pick(len(placed), sample, seed)
    pts = placed if pick is None else placed[pick]
    d, idx = cKDTree(dst[:, :2]).query(pts[:, :2], k=1, distance_upper_bound=radius)
    ok = np.isfinite(d)
    stats = {"matched": float(ok.mean()), "median": None, "iqr": None}
    if ok.sum() < max(30, 0.3 * len(pts)):
        return None, stats
    dz = dst[idx[ok], 2] - pts[ok, 2]
    q1, med, q3 = np.percentile(dz, [25, 50, 75])
    stats.update(median=float(med), iqr=float(q3 - q1))
    return (float(med) if q3 - q1 <= HEIGHT_CONSISTENCY * abs(med) else None), stats


def point_spacing(xyz: np.ndarray, sample: int = 5000) -> float:
    """Median distance between a point and its nearest neighbour."""
    from scipy.spatial import cKDTree

    pick = xyz if len(xyz) <= sample else xyz[np.random.default_rng(1).choice(len(xyz), sample, replace=False)]
    d, _ = cKDTree(xyz).query(pick, k=2)
    d = d[:, 1]
    d = d[d > 0]
    return float(np.median(d)) if len(d) else 1e-3


def estimate_normals(xyz: np.ndarray, tree=None, k: int = 12) -> np.ndarray:
    """Unit normals by principal component analysis of the ``k`` nearest neighbours."""
    from scipy.spatial import cKDTree

    tree = tree or cKDTree(xyz)
    k = min(k, len(xyz))
    _, idx = tree.query(xyz, k=k)
    nb = xyz[idx] - xyz[idx].mean(axis=1, keepdims=True)
    cov = np.einsum("nki,nkj->nij", nb, nb)
    _, vec = np.linalg.eigh(cov)
    return vec[:, :, 0]


def _rodrigues(w: np.ndarray) -> np.ndarray:
    theta = float(np.linalg.norm(w))
    if theta < 1e-15:
        return np.eye(3)
    k = w / theta
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(theta) * kx + (1 - np.cos(theta)) * kx @ kx


def _displacement_jacobian(pc: np.ndarray, nvar: int) -> np.ndarray:
    """Displacement of the points ``pc`` (relative to the centre of the update) for the unknowns
    of one ICP step: rotation w, translation t and, with ``nvar`` 7, the scale ds."""
    J = np.zeros((len(pc), 3, nvar))
    J[:, 0, 1], J[:, 0, 2] = pc[:, 2], -pc[:, 1]
    J[:, 1, 0], J[:, 1, 2] = -pc[:, 2], pc[:, 0]
    J[:, 2, 0], J[:, 2, 1] = pc[:, 1], -pc[:, 0]
    J[:, 0, 3] = J[:, 1, 4] = J[:, 2, 5] = 1.0
    if nvar == 7:
        J[:, :, 6] = pc
    return J


def icp(src: np.ndarray, dst: np.ndarray, init: np.ndarray, with_scale: bool = True, start: float = 1.0,
        final: float = 0.01, tree=None, normals: np.ndarray | None = None, tangential: float = 0.2,
        max_iter: int = 30, scale_below: float | None = None, progress: Progress | None = None,
        anchors: tuple[np.ndarray, np.ndarray] | None = None, anchor_weight: float | None = None) -> np.ndarray:
    """Similarity (rigid with ``with_scale=False``) registering ``src`` onto ``dst`` from
    ``init``: point-to-plane ICP with a small tangential term (``tangential`` = its weight
    relative to the normal one, it keeps flat scenes from sliding), Tukey weights, and a
    correspondence distance going down from ``start`` to ``final``. The scale is refined
    only once the distance is below ``scale_below`` (default ``4 * final``): estimated
    from loose correspondences, it can shrink the cloud onto a small part of the target.
    ``anchors``: pairs of points (in ``src``, in ``dst``) known to coincide - the markers the
    chunks share - kept as point-to-point terms, together weighing as much as all the cloud
    points (``anchor_weight`` per anchor to choose otherwise): a flat or noisy cloud cannot
    slide away from them, and clouds that disagree with them strongly still win."""
    from scipy.spatial import cKDTree

    tree = tree or cKDTree(dst)
    normals = estimate_normals(dst, tree) if normals is None else normals
    M = np.asarray(init, float).copy()
    stages = max(2, int(np.ceil(np.log2(max(start / final, 1.0)))) + 1)
    lam2 = tangential ** 2
    scale_below = 4.0 * final if scale_below is None else scale_below
    if anchors is not None:
        anchors = (np.asarray(anchors[0], float).reshape(-1, 3), np.asarray(anchors[1], float).reshape(-1, 3))
        if len(anchors[0]) == 0:
            anchors = None
    for thr in np.geomspace(max(start, final), final, stages):
        nvar = 7 if with_scale and thr <= scale_below * (1 + 1e-9) else 6
        for _ in range(max_iter):
            if progress is not None:
                progress.check()
            p = geometry.apply(M, src)
            d, idx = tree.query(p, k=1, distance_upper_bound=thr)
            ok = np.isfinite(d)
            if ok.sum() < 6:
                break
            p, q, n = p[ok], dst[idx[ok]], normals[idx[ok]]
            w = (1.0 - (d[ok] / thr) ** 2) ** 2
            c = np.average(p, axis=0, weights=w)
            pc = p - c
            radius = float(np.sqrt(np.average(np.sum(pc ** 2, axis=1), weights=w)))
            e = p - q
            J = _displacement_jacobian(pc, nvar)
            a = np.einsum("ni,nij->nj", n, J)  # normal component of the displacement
            en = np.einsum("ni,ni->n", n, e)
            H = lam2 * np.einsum("n,nai,naj->ij", w, J, J) + (1 - lam2) * np.einsum("n,ni,nj->ij", w, a, a)
            g = lam2 * np.einsum("n,nai,na->i", w, J, e) + (1 - lam2) * np.einsum("n,ni,n->i", w, a, en)
            if anchors is not None:
                pa = geometry.apply(M, anchors[0])
                Ja = _displacement_jacobian(pa - c, nvar)
                wa = float(w.sum()) / len(pa) if anchor_weight is None else float(anchor_weight)
                H += wa * np.einsum("nai,naj->ij", Ja, Ja)
                g += wa * np.einsum("nai,na->i", Ja, pa - anchors[1])
            H += np.eye(nvar) * 1e-9 * max(np.trace(H), 1e-30)
            x = np.linalg.solve(H, -g)
            rot = _rodrigues(x[:3])
            ds = float(np.clip(x[6], -0.05, 0.05)) if nvar == 7 else 0.0
            D = np.eye(4)
            D[:3, :3] = (1.0 + ds) * rot
            D[:3, 3] = c + x[3:6] - (1.0 + ds) * rot @ c
            M = D @ M
            step = max(np.linalg.norm(x[:3]) * radius, np.linalg.norm(x[3:6]), abs(ds) * radius)
            if step < 1e-3 * final:  # the largest displacement of a point
                break
    return M


def registration_quality(src: np.ndarray, dst: np.ndarray, M: np.ndarray, final: float, tree=None,
                         normals: np.ndarray | None = None, src_rgb: np.ndarray | None = None,
                         dst_rgb: np.ndarray | None = None) -> dict:
    """Fit of ``src`` moved by ``M`` on ``dst``: ``fitness`` (fraction of the points within
    ``final``), ``overlap`` (fraction within ``OVERLAP_RADIUS * final``), ``inlier_ratio``
    (fitness / overlap), the point-to-plane RMSE of the inliers and, with colours,
    ``color_corr``: correlation of the brightness of the closest pairs (within ``final / 3``)
    — the same texture on both sides when the registration is right, unrelated otherwise."""
    from scipy.spatial import cKDTree

    tree = tree or cKDTree(dst)
    p = geometry.apply(M, src)
    d, idx = tree.query(p, k=1, distance_upper_bound=OVERLAP_RADIUS * final)
    near = np.isfinite(d)
    inl = near & (d <= final)
    out = {"fitness": float(inl.mean()), "overlap": float(near.mean()),
           "inlier_ratio": float(inl.sum() / max(near.sum(), 1)), "inliers": int(inl.sum()), "rmse": None,
           "color_corr": None}
    if inl.any():
        e = p[inl] - dst[idx[inl]]
        if normals is not None:
            e = np.einsum("ni,ni->n", e, normals[idx[inl]])[:, None]
        out["rmse"] = float(np.sqrt(np.mean(np.sum(e ** 2, axis=1))))
    close = near & (d <= final / 3.0)
    if src_rgb is not None and dst_rgb is not None and close.sum() >= 30:
        luma = np.array([0.299, 0.587, 0.114])
        a = src_rgb[close].astype(float) @ luma
        b = dst_rgb[idx[close]].astype(float) @ luma
        if a.std() > 1.0 and b.std() > 1.0:
            out["color_corr"] = float(np.corrcoef(a, b)[0, 1])
    return out


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb.astype(float) @ np.array([0.299, 0.587, 0.114])


def _cell_brightness(xyz: np.ndarray, luma: np.ndarray, cell: float) -> tuple[np.ndarray, np.ndarray]:
    """The cells of side ``cell`` holding points and the mean brightness of each."""
    keys, inv = np.unique(np.floor(xyz / cell).astype(np.int64), axis=0, return_inverse=True)
    inv = inv.ravel()
    return keys, np.bincount(inv, luma) / np.bincount(inv)


def _cells_corr(a: tuple, b: tuple) -> tuple[float | None, int]:
    """Correlation of the brightness of the cells two sets have in common, and how many they are."""
    keys, inv = np.unique(np.concatenate([a[0], b[0]]), axis=0, return_inverse=True)
    inv = inv.ravel()
    va, vb = np.full(len(keys), np.nan), np.full(len(keys), np.nan)
    va[inv[:len(a[0])]], vb[inv[len(a[0]):]] = a[1], b[1]
    ok = np.isfinite(va) & np.isfinite(vb)
    n = int(ok.sum())
    if n < 30 or va[ok].std() < 1.0 or vb[ok].std() < 1.0:
        return None, n
    return float(np.corrcoef(va[ok], vb[ok])[0, 1]), n


def colour_contrast(placed: np.ndarray, src_rgb: np.ndarray, dst: np.ndarray, dst_rgb: np.ndarray,
                    distance: float) -> tuple[float, float] | None:
    """Whether the texture of a placed chunk lines up with the reference: the correlation of the
    brightness averaged in cells of ``distance / 2`` where the chunk is, and the highest of the same
    with the chunk moved ``COLOUR_SHIFT x distance`` aside in each of four directions. Single points
    of two surveys flown on different days barely agree in colour (another light, the grain of single
    pebbles against the average of a coarser survey); averaged where the chunk truly lies they agree
    more than anywhere near it. The cells lie on the plane of the chunk (its two main axes) and the
    chunk moves along it, so a slope or a wall is compared with itself and not with the air above it.
    ``None`` when it cannot tell: fewer than 30 cells in common, or fewer than three of the moved
    positions with at least half as many."""
    from scipy.spatial import cKDTree

    if not distance > 0 or len(placed) < 30:
        return None
    cell, step = distance / 2.0, COLOUR_SHIFT * distance
    centre = placed.mean(axis=0)
    sample = placed[:: max(1, len(placed) // 20000)] - centre
    axes = np.linalg.svd(sample, full_matrices=False)[2][:2]  # the plane of the chunk
    near = np.isfinite(cKDTree(placed).query(dst, k=1, distance_upper_bound=step + distance)[0])
    ref = _cell_brightness((dst[near] - centre) @ axes.T, _luma(dst_rgb[near]), cell)
    uv, luma = (placed - centre) @ axes.T, _luma(src_rgb)
    at, n = _cells_corr(_cell_brightness(uv, luma, cell), ref)
    if at is None:
        return None
    moved = [_cells_corr(_cell_brightness(uv + d, luma, cell), ref)
             for d in ([step, 0.0], [-step, 0.0], [0.0, step], [0.0, -step])]
    moved = [c for c, m in moved if c is not None and m >= n / 2]
    return (at, max(moved)) if len(moved) >= 3 else None


def _accepted(q: dict) -> bool:
    return (q["inlier_ratio"] >= MIN_INLIER_RATIO and q["overlap"] >= MIN_OVERLAP
            and (q["color_corr"] is None or q["color_corr"] >= MIN_COLOR_CORR or bool(q.get("color_located"))))


def _convincing(q: dict) -> bool:
    """A global registration good enough to stop looking: most points fit and, with colours,
    the colours agree (a mirrored or rotated fit of a symmetric scene does not)."""
    return _accepted(q) and q["inlier_ratio"] >= 0.75 and (q["color_corr"] is None or q["color_corr"] >= 0.5)


def _rank(q: dict) -> tuple:
    return _accepted(q), q["color_corr"] if q["color_corr"] is not None else 0.0, q["fitness"]


def scene_depth(chunk: "Chunk", max_cameras: int = 60, max_points: int = 20000) -> float | None:
    """Median distance from the photos to the tie points they see, in world units."""
    tp = chunk.tie_points
    cams = chunk.aligned_cameras
    if tp is None or len(tp) < 10 or not cams:
        return None
    xyz = tp.xyz
    if len(xyz) > max_points:
        xyz = xyz[np.random.default_rng(2).choice(len(xyz), max_points, replace=False)]
    if len(cams) > max_cameras:
        cams = [cams[i] for i in np.linspace(0, len(cams) - 1, max_cameras).astype(int)]
    vals = []
    for cam in cams:
        s = chunk.sensor(cam)
        px, depth = cam.project(s, xyz)
        ok = (depth > 0) & (px[:, 0] >= 0) & (px[:, 1] >= 0) & (px[:, 0] < s.width) & (px[:, 1] < s.height)
        if ok.sum() >= 5:
            vals.append(float(np.median(depth[ok])))
    return float(np.median(vals) * chunk.scale) if vals else None


def _is_scaled(chunk: "Chunk") -> bool:
    """World units are metres: a CRS, a transform fitted to references or scale bars, or data
    measured in metres (laser scans: ``meta["metric"]``)."""
    return not crs_mod.is_local(chunk.crs) or abs(chunk.scale - 1.0) > 1e-9 or bool(chunk.meta.get("metric"))


def _is_referenced(chunk: "Chunk") -> bool:
    """Georeferenced in a CRS, or referenced in a local grid (control markers or cameras)."""
    if not crs_mod.is_local(chunk.crs):
        return True
    ctrl = sum(1 for m in chunk.markers if not m.checkpoint and m.reference.enabled and m.reference.location)
    cams = sum(1 for c in chunk.cameras if c.reference.enabled and c.reference.location)
    return abs(chunk.scale - 1.0) > 1e-9 and (ctrl >= 3 or cams >= 3)


def _reference_guess(ch, ref, frame, ref_frame, samples_internal: np.ndarray) -> np.ndarray | None:
    """Similarity between the local frames given by the two georeferences."""
    if not (_is_referenced(ch) and _is_referenced(ref)):
        return None
    if ch.crs == ref.crs:
        return _translation(frame.offset - ref_frame.offset)
    if crs_mod.is_local(ch.crs) or crs_mod.is_local(ref.crs):
        return None
    pts = samples_internal
    if len(pts) > 2000:
        pts = pts[np.random.default_rng(3).choice(len(pts), 2000, replace=False)]
    world = crs_mod.transform_points(geometry.apply(ch.transform, pts), ch.crs, ref.crs,
                                     legacy=Legacy(ALIGNED_POINTS, ch))
    src, dst = frame.local(pts), world - ref_frame.offset
    if not (_spread(src, 1e-3) and _spread(dst, 1e-3)):
        return None
    return geometry.umeyama(src, dst, with_scale=True)


def _open3d():
    try:
        import open3d as o3d
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("the global registration of point clouds needs Open3D "
                           "(pip install 'pyarchinit-photogrammetry[mesh]'); markers, common photos "
                           "or a georeference can give the initial position instead") from exc
    return o3d


def fpfh_features(xyz: np.ndarray, voxel: float) -> tuple[np.ndarray, np.ndarray]:
    """Points thinned on a ``voxel`` grid and their FPFH descriptors (Open3D): ``(points
    (n, 3), features (n, 33))``."""
    o3d = _open3d()
    pc = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(np.asarray(xyz, float)))
    pc = pc.voxel_down_sample(voxel)
    pc.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=2.5 * voxel, max_nn=30))
    feat = o3d.pipelines.registration.compute_fpfh_feature(
        pc, o3d.geometry.KDTreeSearchParamHybrid(radius=5.0 * voxel, max_nn=100))
    return np.asarray(pc.points, float), np.asarray(feat.data, float).T


def _feature_matches(fs: np.ndarray, fd: np.ndarray) -> np.ndarray:
    """Pairs (source index, target index) of nearest descriptors, mutual ones when there are
    enough of them."""
    from scipy.spatial import cKDTree

    _, s2d = cKDTree(fd).query(fs, k=1)
    _, d2s = cKDTree(fs).query(fd, k=1)
    pairs = np.column_stack([np.arange(len(fs)), s2d])
    mutual = d2s[s2d] == np.arange(len(fs))
    return pairs[mutual] if mutual.sum() >= 30 else pairs


def _distinct(a: np.ndarray, b: np.ndarray, min_angle: float, min_shift: float) -> bool:
    """Two rigid motions differ by more than ``min_angle`` degrees or ``min_shift``."""
    c = (np.trace(a[:3, :3].T @ b[:3, :3]) - 1.0) / 2.0
    angle = np.degrees(np.arccos(np.clip(c, -1.0, 1.0)))
    return angle > min_angle or np.linalg.norm(a[:3, 3] - b[:3, 3]) > min_shift


def ransac_hypotheses(src: np.ndarray, dst: np.ndarray, threshold: float, samples: int = 60_000, seed: int = 0,
                      count: int = 3, min_angle: float = 15.0) -> list[tuple[np.ndarray, int]]:
    """The ``count`` best rigid motions mapping the putative pairs ``src[i] -> dst[i]`` within
    ``threshold`` that differ from each other (by ``min_angle`` degrees or ``10 x threshold``),
    most inliers first: random triplets with consistent side lengths, solved in batches (Kabsch)
    and scored on every pair, each kept motion refined on its inliers. Deterministic (``seed``).
    A scene with a symmetry (a rectangular trench) gives a wrong motion with nearly as many
    inliers as the right one: keeping several lets the ICP and the colours choose."""
    rng = np.random.default_rng(seed)
    m = len(src)
    if m < 3:
        return [(np.eye(4), 0)]
    batch = max(16, int(4_000_000 // (3 * m)))  # about 100 MB of moved points per batch
    tri = rng.integers(0, m, size=(samples, 3))
    a, b = src[tri], dst[tri]
    la = np.linalg.norm(a - a[:, [1, 2, 0]], axis=2)
    lb = np.linalg.norm(b - b[:, [1, 2, 0]], axis=2)
    ok = (np.minimum(la, lb) >= 0.9 * np.maximum(la, lb)).all(axis=1) & (la.min(axis=1) > 2 * threshold)
    a, b = a[ok], b[ok]
    pool = []  # (inliers, order, matrix): the best motions of every batch
    for start in range(0, len(a), batch):
        aa, bb = a[start:start + batch], b[start:start + batch]
        ca, cb = aa.mean(axis=1), bb.mean(axis=1)
        H = np.einsum("kni,knj->kij", bb - cb[:, None], aa - ca[:, None])
        U, _, Vt = np.linalg.svd(H)
        flip = np.linalg.det(U @ Vt) < 0
        U[flip, :, 2] *= -1
        R = U @ Vt
        t = cb - np.einsum("kij,kj->ki", R, ca)
        moved = np.einsum("kij,nj->kni", R, src) + t[:, None, :]
        inl = (np.sum((moved - dst[None]) ** 2, axis=2) < threshold ** 2).sum(axis=1)
        rest = np.argsort(-inl, kind="stable")
        rest = rest[inl[rest] >= 3]
        for _ in range(3 * count):  # the best motion, then the best one unlike it, and so on
            if not len(rest):
                break
            k = rest[0]
            M = np.eye(4)
            M[:3, :3], M[:3, 3] = R[k], t[k]
            pool.append((int(inl[k]), len(pool), M))
            cos = (np.einsum("ij,kij->k", R[k], R[rest]) - 1.0) / 2.0
            angle = np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))
            rest = rest[(angle > min_angle) | (np.linalg.norm(t[rest] - t[k], axis=1) > 10 * threshold)]
    pool.sort(key=lambda p: (-p[0], p[1]))
    shift = 10 * threshold
    picked = []
    for n, _order, M in pool:
        if all(_distinct(M, P, min_angle, shift) for P, _ in picked):
            picked.append((M, n))
            if len(picked) == 3 * count:
                break
    out = []
    for M, n in picked:
        for _ in range(2):  # least squares on the inliers
            inl = np.sum((geometry.apply(M, src) - dst) ** 2, axis=1) < threshold ** 2
            if inl.sum() < 3:
                break
            M = geometry.umeyama(src[inl], dst[inl], with_scale=False)
            n = int(inl.sum())
        if all(_distinct(M, P, min_angle, shift) for P, _ in out):
            out.append((M, n))
    out.sort(key=lambda p: -p[1])
    return out[:count] or [(np.eye(4), 0)]


def ransac_rigid(src: np.ndarray, dst: np.ndarray, threshold: float, samples: int = 60_000,
                 seed: int = 0) -> tuple[np.ndarray, int]:
    """The rigid motion mapping most of the putative pairs ``src[i] -> dst[i]`` within
    ``threshold`` (see :func:`ransac_hypotheses`). Returns ``(matrix, inliers)``."""
    return ransac_hypotheses(src, dst, threshold, samples, seed, count=1)[0]


def global_guesses(src: np.ndarray, dst: np.ndarray, ratio: float = 1.0, divisions=(50, 30, 80, 40, 65, 20),
                   progress: Progress | None = None):
    """Coarse similarities ``src -> dst`` without any initial position: FPFH descriptors
    (Open3D) on voxel grids of ``extent / division``, matched and filtered with RANSAC. ``ratio``
    is the expected scale between the two clouds (RANSAC fits rigid motions; the ICP refines
    the scale). Yields ``(matrix, voxel)``: the few best distinct motions of every division."""
    cs, cd = src.mean(0), dst.mean(0)
    s0, d0 = (src - cs) * ratio, dst - cd
    extent = float(max(np.ptp(d0, axis=0).max(), np.ptp(s0, axis=0).max()))
    for i, div in enumerate(divisions):
        if progress is not None:
            progress.check()
        voxel = extent / div
        ps, fs = fpfh_features(s0, voxel)
        pd, fd = fpfh_features(d0, voxel)
        if len(ps) < 10 or len(pd) < 10:
            continue
        pairs = _feature_matches(fs, fd)
        for T, _n in ransac_hypotheses(ps[pairs[:, 0]], pd[pairs[:, 1]], 1.5 * voxel, seed=i):
            M = _translation(cd) @ T @ geometry.compose_similarity(ratio, np.eye(3), -ratio * cs)
            yield M, voxel


def _align_points(ch, ref, frame, ref_frame, fix_scale, initial, max_points, progress) -> tuple[np.ndarray, dict]:
    from scipy.spatial import cKDTree

    src_int, src_rgb, src_kind = registration_cloud(ch, max(2000, max_points // 4))
    whole, dst_kind = _registration_points(ref)
    dst_int, dst_rgb = _thinned(whole.xyz, whole.rgb, max_points)
    src, dst = frame.local(src_int), ref_frame.local(dst_int)
    progress(0.05, f"{ch.label}: {len(src):,} {src_kind} on {len(dst):,} {dst_kind} of {ref.label}")
    # the reference thinned over its whole extent: the starting distances of the ICP (how far an
    # initial guess may be off) and the global registration, which has no position to start from
    final = 3.0 * point_spacing(dst)
    extent = float(np.ptp(dst, axis=0).max())
    with_scale = not fix_scale
    targets = {}  # crop (None: the whole reference) -> (points, colours, tree, normals, final)

    def target(crop):
        if crop not in targets:
            pts, rgb = (dst, dst_rgb) if crop is None else crops[crop]
            tree = cKDTree(pts)
            targets[crop] = (pts, rgb, tree, estimate_normals(pts, tree),
                             final if crop is None else 3.0 * point_spacing(pts))
        return targets[crop]

    def positioned():
        if initial in ("auto", "markers"):
            labels, ms, md = common_markers(ch, ref)
            if len(labels) >= 3:
                ms, md = frame.local(ms), ref_frame.local(md)
                if _spread(ms, 1e-3) and _spread(md, 1e-3):
                    W0 = geometry.umeyama(ms, md, with_scale=with_scale)
                    err = float(np.max(np.linalg.norm(geometry.apply(W0, ms) - md, axis=1)))
                    # the markers anchor the ICP too: on a flat or noisy cloud (depth maps of a
                    # few hundred pixels) the point-to-plane cost has a valley the solution could
                    # slide along, a centimetre away from where the measured markers hold it
                    yield "markers", W0, max(10 * final, 3 * err), (ms, md)
            elif initial == "markers":
                raise ValueError(f"{ch.label}: fewer than 3 markers in common with {ref.label}")
        if initial in ("auto", "reference"):
            try:
                W0 = _reference_guess(ch, ref, frame, ref_frame, src_int)
            except Exception as exc:  # noqa: BLE001 - a CRS conversion PROJ cannot do (a missing grid, a frame)
                if initial == "reference":
                    raise
                # the guesses are all computed before the first ICP (the reference is cut around
                # each and then released): with markers that would have done, a failing conversion
                # must not stop an alignment that never needed it
                log.warning("%s: no initial position from the georeference of %s (%s)", ch.label, ref.label, exc)
                W0 = None
            if W0 is not None:
                if fix_scale:
                    W0 = geometry.compose_similarity(1.0, *geometry.decompose_similarity(W0)[1:])
                yield "reference", W0, max(10 * final, 0.05 * extent), None
            elif initial == "reference":
                raise ValueError(f"{ch.label} and {ref.label} do not share a georeference")
        if initial in ("auto", "cameras"):
            pairs = common_cameras(ch, ref)
            if len(pairs) >= (1 if fix_scale else 2):
                ps, pd = [frame.pose(c) for c, _ in pairs], [ref_frame.pose(r) for _, r in pairs]
                try:
                    W0 = pose_similarity(ps, pd, with_scale=with_scale)
                except Exception as exc:  # noqa: BLE001 - as for the georeference above
                    if initial == "cameras":
                        raise
                    log.warning("%s: no initial position from the photos in common with %s (%s)",
                                ch.label, ref.label, exc)
                    return
                err = float(np.max(np.linalg.norm(geometry.apply(W0, np.array([p[:3, 3] for p in ps]))
                                                  - np.array([p[:3, 3] for p in pd]), axis=1)))
                yield "cameras", W0, max(10 * final, 3 * err), None
            elif initial == "cameras":
                raise ValueError(f"{ch.label}: not enough photos in common with {ref.label}")

    # A small chunk on a large reference (a building on the drone survey of a whole site): thinned
    # over the whole survey, the reference keeps a point every metre or so around the chunk, the ICP
    # ends at a correspondence distance of metres and can shrink the chunk onto a few coarse points.
    # From an initial guess, the reference is cut to the plan box of the chunk placed by it, grown by
    # the ICP start of that guess (how far it may be off) and a tenth of the size of the chunk (its
    # rotation and scale may be off too, moving the far ends most), at any height: the GPS heights of
    # a drone can be tens of metres off. The cut is thinned, not the survey, so the ICP gets the
    # density of the reference where the chunk lies. Only for a reference thinned anyway, when the
    # cut keeps less than half of it; the global registration, without a position, keeps it whole.
    guesses = list(positioned())
    boxes = []
    for _name, W0, start, _anchors in guesses:
        placed = geometry.apply(W0, src)[:, :2]
        lo, hi = placed.min(axis=0), placed.max(axis=0)
        margin = start + CROP_MARGIN * float((hi - lo).max())
        boxes.append(np.concatenate([lo - margin, hi + margin]))
    crops = {i: (ref_frame.local(c[0]), c[1])  # guess -> (local points, colours) of the reference around it
             for i, c in enumerate(reference_crops(whole.xyz, whole.rgb, ref_frame.L, boxes, max_points))
             if c is not None}
    del whole  # tens of millions of points for a drone survey: only the thinned clouds are needed now

    # The GPS heights of a drone can be off by tens of metres, and differently for every flight (a
    # detail flown on another day than the survey): more than the ICP looks around from the
    # georeference, so it would start by pulling the chunk onto whatever lies within reach, shrink it
    # or slide it sideways. The plan of such a guess is good to a few metres, so the height error
    # shows as one consistent difference between the chunk and the reference points below it in
    # plan: taken out first, the ICP starts from a height a few decimetres off. Not for markers,
    # measured on both sides, nor for the global registration, which places in 3D anyway.
    def shifted(name, W0, crop):
        if name not in ("reference", "cameras"):
            return W0, None
        pts, _rgb, _tree, _normals, dist = target(crop)
        dz, stats = height_shift(geometry.apply(W0, src), pts, dist)
        if dz is None or abs(dz) <= HEIGHT_MIN_SHIFT * dist:  # within reach of the ICP: as without a shift
            return W0, None
        log.info("%s: the %s position is %.2f m off in height on %s (spread %.2f m, %d%% of the points "
                 "compared): shifted before the ICP", ch.label, name, -dz, ref.label, stats["iqr"],
                 round(100 * stats["matched"]))
        return _translation([0.0, 0.0, dz]) @ W0, dz

    def candidates():
        for i, (name, W0, start, anchors) in enumerate(guesses):
            crop = i if i in crops else None
            W0, dz = shifted(name, W0, crop)
            yield name, W0, start, anchors, crop, dz
        if initial in ("auto", "global"):
            ratio = 1.0
            if with_scale and not (_is_scaled(ch) and _is_scaled(ref)):
                da, db = scene_depth(ref), scene_depth(ch)
                ratio = da / db if da and db else 1.0
            for M, voxel in global_guesses(src, dst, ratio, progress=progress):
                yield "global", M, max(2.0 * voxel, 10 * final), None, None, None

    best = None
    tried = []
    for i, (name, W0, start, anchors, crop, dz) in enumerate(candidates()):
        pts, rgb, tree, normals, dist = target(crop)
        around = f" on {len(pts):,} points of {ref.label} around it" if crop is not None else ""
        progress(min(0.9, 0.15 + 0.1 * i), f"{ch.label}: ICP from the {name} position{around}")
        W = icp(src, pts, W0, with_scale=with_scale, start=start, final=dist, tree=tree, normals=normals,
                progress=progress, anchors=anchors)
        q = registration_quality(src, pts, W, dist, tree, normals, src_rgb, rgb)
        q["scale_change"] = _scale_of(W) / _scale_of(W0)
        if abs(np.log(q["scale_change"])) > np.log(MAX_SCALE_CHANGE):  # collapsed or blown up: not a fit
            q["inlier_ratio"] = 0.0
        q["color_located"] = None
        if (name != "global" and q["color_corr"] is not None and q["color_corr"] < MIN_COLOR_CORR
                and q["inlier_ratio"] >= MIN_INLIER_RATIO and q["overlap"] >= MIN_OVERLAP and rgb is not None):
            # colours of another day: from a position, the texture has to line up where the chunk lands
            c = colour_contrast(geometry.apply(W, src), src_rgb, pts, rgb, dist)
            q["color_located"] = bool(c and c[0] >= MIN_LOCATED_CORR and c[0] - c[1] >= MIN_COLOUR_CONTRAST)
            log.info("%s: colours of single points agree %.2f; averaged in cells %s", ch.label, q["color_corr"],
                     "too few in common" if c is None else f"{c[0]:.2f} there, {c[1]:.2f} aside")
        tried.append({"initial": name, **{k: q[k] for k in ("fitness", "overlap", "inlier_ratio", "color_corr",
                                                            "scale_change", "color_located")}, "cropped": crop is not None,
                      "height_shift": dz or 0.0})
        if best is None or _rank(q) > _rank(best[2]):
            best = (name, W, q, dist, crop is not None, dz or 0.0)
        if _accepted(q) and (name != "global" or _convincing(q)):  # else every global candidate is tried
            break
    if best is None:
        raise ValueError(f"{ch.label}: no way to place it on {ref.label} (no markers, georeference or photos "
                         f"in common, and no global registration)")
    name, W, q, distance, cropped, dz = best
    if not _accepted(q):
        colour = "" if q["color_corr"] is None else f", colour agreement {q['color_corr']:.2f}"
        raise ValueError(f"{ch.label}: the point clouds could not be registered on {ref.label} "
                         f"(best: {q['inlier_ratio'] * 100:.0f}% of the overlapping points fit, "
                         f"overlap {q['overlap'] * 100:.0f}%{colour}); add markers in common or align by cameras")
    info = {"method": "points", "initial": name, "source": src_kind, "target": dst_kind,
            "correspondences": q["inliers"], "rmse": q["rmse"], "fitness": q["fitness"], "overlap": q["overlap"],
            "inlier_ratio": q["inlier_ratio"], "color_corr": q["color_corr"], "color_located": q["color_located"],
            "distance": distance, "cropped": cropped,
            "height_shift": dz, "attempts": tried}
    labels, ms, md = common_markers(ch, ref)
    if labels:  # the markers after the registration (anchors of the ICP when it started from them)
        res = _residuals(W, labels, frame.local(ms), ref_frame.local(md))
        info["check"] = {"markers": res, "rmse": _rmse(res), "anchored": name == "markers"}
    return W, info


# ------------------------------------------------------------------ align
def _convert_references(chunk: "Chunk", src_crs: str, dst_crs: str) -> None:
    """Marker references to another CRS (as before the frames: a marker carries no frame and epoch); camera references
    keep theirs (converted on use)."""
    for m in chunk.markers:
        if m.reference.location:
            loc = crs_mod.transform_points(np.array([m.reference.location], float), src_crs, dst_crs,
                                           legacy=Legacy(ALIGNED_MARKERS, chunk))[0]
            m.reference.location = [float(v) for v in loc]
    for c in chunk.cameras:
        if c.reference.location and "reference_crs" not in c.meta:
            c.meta["reference_crs"] = src_crs


def align_chunks(doc: "Document", reference, chunks=None, method: str = "markers", fix_scale: bool = False,
                 initial: str = "auto", max_points: int = 200_000, progress=None, check: bool = False) -> dict:
    """Bring ``chunks`` (default: every other enabled chunk) into the world frame of ``reference``.

    ``method``: ``"markers"``, ``"points"`` or ``"cameras"`` (see the module documentation);
    ``fix_scale``: rigid alignment, the scale of each chunk stays as it is (chunks already
    scaled or georeferenced); ``initial`` (points only): the initial position, ``"auto"``
    (markers, then georeference, then common photos, then global registration) or one of
    ``"markers"``, ``"reference"``, ``"cameras"``, ``"global"``; ``max_points``: points of the
    reference cloud used by the registration (a quarter of it for the moving clouds).

    Nothing changes when one chunk cannot be aligned (``ValueError``). Returns a report:
    ``{"reference": {...}, "method", "fix_scale", "crs", "levelled_reference", "chunks": [...]}``
    with, per chunk, ``key``, ``label``, ``method``, ``correspondences``, ``rmse``, ``max_error``
    (markers/cameras), ``residuals`` (per marker or photo, reference world units), ``scale``
    (scale applied), ``transform`` (the new ``chunk.transform``), ``delta`` (old world ->
    reference world) and, for points, ``initial``, ``fitness``, ``overlap``, ``check``
    (residuals of the common markers, when there are any). ``check``: each chunk is also measured against the
    reference once aligned (:func:`cloud_distances`): ``distances`` in its entry, with the overlap share and the median
    distance; ``None`` when it has nothing to measure.
    """
    progress = as_progress(progress)
    if method not in ALIGN_METHODS:
        raise ValueError(f"unknown method {method!r}: use one of {', '.join(ALIGN_METHODS)}")
    if initial not in INITIAL_GUESSES:
        raise ValueError(f"unknown initial position {initial!r}: use one of {', '.join(INITIAL_GUESSES)}")
    ref = resolve_chunk(doc, reference)
    items = [c for c in doc.chunks if c is not ref and c.enabled] if chunks is None else chunks
    todo = [c for c in _resolve_many(doc, items) if c is not ref]
    if not todo:
        raise ValueError("no chunk to align: choose chunks other than the reference")
    for ch in [ref] + todo:
        if method == "cameras" and not ch.aligned_cameras:
            raise ValueError(f"chunk {ch.label} is not aligned")
        if fix_scale and not _is_scaled(ch):
            raise ValueError(f"fix_scale keeps the scale of each chunk, but {ch.label} is in arbitrary units "
                             f"(no CRS, references or scale bars): align it with the scale")
    saved = np.asarray(ref.transform, float).copy(), ref.meta.get("levelled")
    levelled = _level_reference(ref)
    results = []
    try:
        ref_frame = _Frame(ref)
        for i, ch in enumerate(todo):
            sub = progress.sub(i / len(todo), 1.0 / len(todo))
            sub(0.0, f"Aligning {ch.label} to {ref.label} ({method})")
            frame = _Frame(ch)
            if method == "markers":
                W, info = _align_markers(ch, ref, frame, ref_frame, fix_scale)
            elif method == "cameras":
                W, info = _align_cameras(ch, ref, frame, ref_frame, fix_scale)
            else:
                W, info = _align_points(ch, ref, frame, ref_frame, fix_scale, initial, max_points, sub)
            T = _new_transform(W, frame, ref_frame)
            info = {"key": ch.key, "label": ch.label, **info, "scale": _scale_of(W),
                    "transform": _list(T), "delta": _list(_delta(W, frame, ref_frame))}
            results.append((ch, T, info))
            sub(1.0, f"{ch.label}: aligned to {ref.label}" + (f", RMSE {info['rmse']:.4g}" if info.get("rmse") else ""))
    except BaseException:  # nothing changes, the reference is not levelled either
        ref.transform = saved[0]
        if saved[1] is None:
            ref.meta.pop("levelled", None)
        else:
            ref.meta["levelled"] = saved[1]
        from ..core import free_drawings

        free_drawings.follow(ref)  # its free drawings, which followed the levelling, back with it
        raise
    for ch, T, info in results:
        if not crs_mod.is_local(ch.crs) and not crs_mod.is_local(ref.crs) and ch.crs != ref.crs:
            _convert_references(ch, ch.crs, ref.crs)
        _placed(ch, T, ref.crs)
        if ref.meta.get("levelled"):
            ch.meta["levelled"] = True
        else:
            ch.meta.pop("levelled", None)
        info["stale_products"] = [k for k in ("dem", "orthomosaic") if ch.products.get(k)]
        ch.meta["chunk_alignment"] = {"reference": ref.label, "reference_key": ref.key, "method": info["method"],
                                      "rmse": info.get("rmse"), "correspondences": info.get("correspondences"),
                                      "fix_scale": bool(fix_scale)}
        if info.get("rejected"):
            ch.meta["chunk_alignment"]["rejected"] = list(info["rejected"])
        for key in ("rmse_all", "robust_check"):  # the photos in common: every one, and whether they were checked
            if key in info:
                ch.meta["chunk_alignment"][key] = info[key]
    from ..core import free_drawings

    for ch in [ref] + [ch for ch, _T, _info in results]:  # the reference too: levelled above
        free_drawings.follow(ch)
    if check and results:
        surface = None
        for ch, _T, info in results:
            try:
                surface = surface or DistanceSurface(ref)
                info["distances"] = cloud_distances(ref, ch, surface=surface)
            except ValueError:  # nothing to measure in one of the two
                info["distances"] = None
    progress(1.0, f"{len(results)} chunks aligned to {ref.label}")
    return {"reference": {"key": ref.key, "label": ref.label}, "method": method, "fix_scale": bool(fix_scale),
            "crs": ref.crs, "levelled_reference": levelled, "chunks": [info for _, _, info in results]}


# ------------------------------------------------------------------ distances between chunks
DISTANCE_POINTS = 200_000  # points of a chunk read to place it or measure it against another (a stride of its file)


def preview_points(chunk: "Chunk", max_points: int = DISTANCE_POINTS,
                   kind: str = "auto") -> tuple[np.ndarray, np.ndarray | None, str]:
    """At most ``max_points`` points of a chunk, spread evenly through its file (a stride through the memory-mapped
    binary PLY: a dense cloud of millions of points is not read whole), as internal coordinates ``(N, 3)``, their
    colours ``(N, 3)`` uint8 (``None`` without colours) and what they are: ``kind`` "point_cloud", "tie_points" or
    "model" (the vertices of the mesh, or of its preview), or "auto": the dense cloud, else the tie points, else the
    model. ``ValueError`` when the chunk has none of them."""
    from ..core.pointcloud import _read_binary_ply_vertices

    order = ("point_cloud", "tie_points", "model") if kind == "auto" else (kind,)
    for what in order:
        path = chunk.product_path(what)
        if path is None or not path.exists():
            continue
        arr = _read_binary_ply_vertices(path, mmap=True)
        if arr is not None and {"x", "y", "z"} <= set(arr.dtype.names or ()):
            part = arr[::max(1, -(-len(arr) // max(max_points, 1)))]
            xyz = np.column_stack([part["x"], part["y"], part["z"]]).astype(np.float64)
            rgb = (np.column_stack([part["red"], part["green"], part["blue"]]).astype(np.uint8)
                   if {"red", "green", "blue"} <= set(arr.dtype.names) else None)
        elif what == "model":
            from ..io.mesh_ply import read_mesh

            m = read_mesh(path)
            step = max(1, -(-len(m.xyz) // max(max_points, 1)))
            xyz = np.asarray(m.xyz, np.float64)[::step]
            rgb = None if m.colors is None else np.asarray(m.colors)[::step, :3].astype(np.uint8)
        else:
            pc = PointCloud.load(path)
            step = max(1, -(-len(pc) // max(max_points, 1)))
            xyz, rgb = pc.xyz[::step], (None if pc.rgb is None else np.asarray(pc.rgb)[::step])
        if len(xyz):
            return xyz, rgb, what
    raise ValueError(f"{chunk.label}: no dense cloud, tie points or model")


def shown_in(chunk: "Chunk", internal: np.ndarray, crs: str | None) -> tuple[np.ndarray, bool]:
    """Internal points of ``chunk`` in the world coordinates of ``crs`` (the system of the chunk they are shown or
    compared with): through ``chunk.transform``, then into ``crs`` with PROJ when both are systems of the world and
    differ. ``(points, placed)``: ``placed`` False when one of the two is a local frame and the other is not - the
    points stay in their own frame (they cannot be put in the other one)."""
    world = geometry.apply(chunk.transform, np.asarray(internal, float))
    if crs is None or chunk.crs == crs or (crs_mod.is_local(chunk.crs) and crs_mod.is_local(crs)):
        return world, True
    if crs_mod.is_local(chunk.crs) or crs_mod.is_local(crs):
        return world, False
    return crs_mod.transform_points(world, chunk.crs, crs, legacy=Legacy(SHOWN_POINTS, chunk)), True


class DistanceSurface:
    """The surface of a reference chunk to measure other chunks against: at most ``max_points`` points of its dense
    cloud (else tie points, else the vertices of its model) in its world coordinates, a k-d tree, their normals turned
    upwards (+z of the world) and their spacing. :meth:`distances` gives signed distances: along the normal of the
    nearest point where the point lies over or under the surface, else the distance to the nearest point (with the
    sign of its normal component): a point beyond the edge of the reference is far, never 0."""

    def __init__(self, reference: "Chunk", max_points: int = DISTANCE_POINTS):
        from scipy.spatial import cKDTree

        internal, _rgb, self.kind = preview_points(reference, max_points)
        if len(internal) < 10:
            raise ValueError(f"{reference.label}: too few points to measure against")
        self.reference = reference
        self.crs = reference.crs
        self.xyz = geometry.apply(reference.transform, internal)
        self.centre = np.round(self.xyz.mean(axis=0), 0)  # local origin: no precision lost in a projected system
        local = self.xyz - self.centre
        self.tree = cKDTree(local)
        normals = estimate_normals(local, self.tree, k=12)
        normals[normals[:, 2] < 0] *= -1.0
        self.normals = normals
        self.spacing = point_spacing(local)

    def distances(self, world: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Signed distances of ``world`` points (in the reference's system) to the surface, and whether each point
        has the surface over or under it (``covered``: its nearest point within three spacings across)."""
        p = np.asarray(world, float) - self.centre
        if not len(p):
            return np.zeros(0), np.zeros(0, bool)
        dnn, idx = self.tree.query(p, k=1)
        dp = np.einsum("ij,ij->i", p - self.tree.data[idx], self.normals[idx])
        across = np.sqrt(np.maximum(dnn ** 2 - dp ** 2, 0.0))
        covered = across <= 3.0 * self.spacing
        d = np.where(covered, dp, np.where(dp >= 0, 1.0, -1.0) * dnn)
        return d, covered


def distance_stats(d: np.ndarray, covered: np.ndarray, threshold: float) -> dict:
    """Robust statistics of signed distances: on the points with the surface over or under them (``covered``) the
    median, the NMAD (1.4826 x median absolute deviation) and the 95th percentile of the absolute distance; on all
    the points the share within ``threshold`` (``overlap``) and the share covered. ``None`` values when no point is
    covered."""
    d = np.asarray(d, float)
    n = len(d)
    out = {"points": int(n), "threshold": float(threshold), "covered": float(covered.mean()) if n else 0.0,
           "overlap": float((np.abs(d) <= threshold).mean()) if n else 0.0, "median": None, "nmad": None, "p95": None}
    c = d[covered]
    if len(c):
        med = float(np.median(c))
        out.update(median=med, nmad=float(1.4826 * np.median(np.abs(c - med))), p95=float(np.percentile(np.abs(c), 95)))
    return out


def cloud_distances(reference, chunk, max_points: int = DISTANCE_POINTS, threshold: float | None = None,
                    surface: DistanceSurface | None = None, doc: "Document | None" = None) -> dict:
    """How far the points of ``chunk`` are from the surface of ``reference`` (Chunk objects, or keys or labels with
    ``doc``): at most ``max_points`` points of each (:func:`preview_points`), ``chunk`` placed in the system of the
    reference (:func:`shown_in`), signed distances (:class:`DistanceSurface`) and :func:`distance_stats` with
    ``threshold`` (default: three times the spacing of the reference's points). Returns ``key``, ``label``,
    ``reference``, ``what`` (the points measured), ``placed`` (False: one of the two is a local frame and the other is
    not, the numbers compare the two frames as they are) and the statistics, in the units of the reference's world.
    ``ValueError`` when one of the two has no points."""
    if doc is not None:
        reference, chunk = resolve_chunk(doc, reference), resolve_chunk(doc, chunk)
    surface = surface if surface is not None and surface.reference is reference else DistanceSurface(reference,
                                                                                                    max_points)
    internal, _rgb, what = preview_points(chunk, max_points)
    world, placed = shown_in(chunk, internal, reference.crs)
    d, covered = surface.distances(world)
    thr = float(threshold) if threshold is not None else 3.0 * surface.spacing
    return {"key": chunk.key, "label": chunk.label, "reference": reference.label, "what": what, "placed": placed,
            **distance_stats(d, covered, thr)}


def _level_reference(ref: "Chunk") -> bool:
    """Level an unlevelled local reference now (building its DEM would do it later and
    move it away from the chunks aligned to it). True when its transform changed."""
    from .dem import ensure_level

    before = np.asarray(ref.transform, float).copy()
    if not ref.aligned_cameras:
        return False
    ensure_level(ref)
    return not np.allclose(before, ref.transform)


# ------------------------------------------------------------------ merge
def _frame_to(chunk: "Chunk", first: "Chunk", warnings: list[str]) -> np.ndarray:
    """Similarity from the internal frame of ``chunk`` to the internal frame of ``first``."""
    if chunk is first:
        return np.eye(4)
    if chunk.crs == first.crs:
        return affine_inverse(first.transform) @ chunk.transform
    if crs_mod.is_local(chunk.crs) or crs_mod.is_local(first.crs):
        raise ValueError(f"chunk {chunk.label} ({chunk.crs}) and {first.label} ({first.crs}) are not in the same "
                         f"frame: align them first (align_chunks)")
    # two CRSs: fitted similarity through the projection, on the cameras and tie points
    pts = [c.center for c in chunk.aligned_cameras]
    tp = chunk.tie_points
    if tp is not None and len(tp):
        pick = tp.xyz[np.random.default_rng(0).choice(len(tp), min(len(tp), 2000), replace=False)]
        pts = list(pts) + list(pick)
    pts = np.array(pts, float).reshape(-1, 3)
    if len(pts) < 3:
        raise ValueError(f"chunk {chunk.label}: nothing to place in {first.crs}")
    world = crs_mod.transform_points(geometry.apply(chunk.transform, pts), chunk.crs, first.crs,
                                     legacy=Legacy(MERGED_POINTS, chunk))
    frame = _Frame(first)
    target = world - frame.offset
    W = geometry.umeyama(pts, target, with_scale=True)
    err = float(np.sqrt(np.mean(np.sum((geometry.apply(W, pts) - target) ** 2, axis=1))))
    if err > 0.005:
        warnings.append(f"{chunk.label}: {chunk.crs} -> {first.crs} approximated within {err:.3f} m")
    return affine_inverse(frame.L) @ W


def _concat_clouds(clouds: list[PointCloud]) -> PointCloud | None:
    clouds = [c for c in clouds if c is not None and len(c)]
    if not clouds:
        return None
    xyz = np.vstack([c.xyz for c in clouds])
    rgb = None
    if any(c.rgb is not None for c in clouds):
        rgb = np.vstack([c.rgb if c.rgb is not None else np.full((len(c), 3), 128, np.uint8) for c in clouds])
    normals = np.vstack([c.normals for c in clouds]) if all(c.normals is not None for c in clouds) else None
    cls = np.concatenate([c.classification for c in clouds])
    conf = None
    if all(c.confidence is not None for c in clouds):
        conf = np.concatenate([np.asarray(c.confidence, np.float32) for c in clouds])
    labels = {}
    for c in clouds:
        labels.update(c.labels)
    manual = None
    if any(c.manual is not None for c in clouds):  # classes corrected by hand
        manual = np.concatenate([c.manual if c.manual is not None else np.zeros(len(c), bool) for c in clouds])
    return PointCloud(xyz, rgb, normals, cls, conf, labels, manual)


def _cloud_info(path: Path) -> tuple[int, set[str]]:
    """Number of points and vertex properties of a point cloud file (from the header of a
    binary PLY, else by reading it)."""
    from ..io.mesh_ply import read_header

    try:
        with open(path, "rb") as f:
            _, elements = read_header(f)
        vertex = next(e for e in elements if e["name"] == "vertex")
        return vertex["count"], {n for n, _ in vertex["props"]}
    except (OSError, ValueError, KeyError, StopIteration):
        pc = PointCloud.load(path)
        props = {"x", "y", "z"} | ({"red", "green", "blue"} if pc.rgb is not None else set())
        return len(pc), props | ({"nx", "ny", "nz"} if pc.normals is not None else set())


def _write_merged_cloud(parts: list[tuple[Path, np.ndarray]], out: Path, progress: Progress) -> int:
    """Dense clouds moved into one frame and written one after the other (one cloud in
    memory at a time), with colours (grey where a cloud has none), normals (when every
    cloud has them), classes and the flags of the classes corrected by hand."""
    infos = [_cloud_info(p) for p, _ in parts]
    with_normals = all({"nx", "ny", "nz"} <= props for _, props in infos)
    with_rgb = any({"red", "green", "blue"} <= props for _, props in infos)
    with_manual = any("manual" in props for _, props in infos)
    fields = [("x", "<f8"), ("y", "<f8"), ("z", "<f8")]
    if with_normals:
        fields += [("nx", "<f4"), ("ny", "<f4"), ("nz", "<f4")]
    if with_rgb:
        fields += [("red", "u1"), ("green", "u1"), ("blue", "u1")]
    fields += [("classification", "u1")]
    if with_manual:
        fields += [("manual", "u1")]
    names = {"<f8": "double", "<f4": "float", "u1": "uchar"}
    total = sum(n for n, _ in infos)
    header = ["ply", "format binary_little_endian 1.0", f"element vertex {total}"]
    header += [f"property {names[t]} {n}" for n, t in fields] + ["end_header"]
    tmp = out.with_suffix(".ply.tmp")
    written = 0
    with open(tmp, "wb") as fh:
        fh.write(("\n".join(header) + "\n").encode("ascii"))
        for i, ((path, S), (count, _)) in enumerate(zip(parts, infos)):
            progress(i / len(parts), f"Dense cloud {i + 1}/{len(parts)}")
            pc = PointCloud.load(path).transformed(S)
            if len(pc) != count:
                raise RuntimeError(f"{path}: {len(pc)} points read, {count} in the header")
            arr = np.empty(len(pc), dtype=fields)
            arr["x"], arr["y"], arr["z"] = pc.xyz.T
            if with_normals:
                arr["nx"], arr["ny"], arr["nz"] = pc.normals.T
            if with_rgb:
                rgb = pc.rgb if pc.rgb is not None else np.full((len(pc), 3), 128, np.uint8)
                arr["red"], arr["green"], arr["blue"] = rgb.T
            arr["classification"] = pc.classification
            if with_manual:
                arr["manual"] = pc.manual if pc.manual is not None else 0
            fh.write(arr.tobytes())
            written += len(pc)
            del pc, arr
    tmp.replace(out)
    return written


def _write_merged_mesh(parts: list[tuple[Path, np.ndarray]], out: Path, progress: Progress) -> tuple[int, int]:
    """Meshes moved into one frame and concatenated (vertex colours kept), streamed from the
    binary PLY files; other layouts are read whole with trimesh."""
    from ..io.mesh_ply import PlyMesh

    meshes = []
    for path, S in parts:
        try:
            meshes.append((PlyMesh(path), S))
        except (ValueError, KeyError, OSError):
            meshes.append((_trimesh_as_ply(path), S))
    colors = any(m.has_colors for m, _ in meshes)
    nv = sum(m.n_vertices for m, _ in meshes)
    nf = sum(m.n_faces for m, _ in meshes)
    vfields = [("x", "<f4"), ("y", "<f4"), ("z", "<f4")] + ([("red", "u1"), ("green", "u1"), ("blue", "u1")]
                                                            if colors else [])
    head = ["ply", "format binary_little_endian 1.0", f"element vertex {nv}"]
    head += [f"property {'float' if t == '<f4' else 'uchar'} {n}" for n, t in vfields]
    head += [f"element face {nf}", "property list uchar int vertex_indices", "end_header"]
    tmp = out.with_suffix(".ply.tmp")
    block = 2_000_000
    with open(tmp, "wb") as fh:
        fh.write(("\n".join(head) + "\n").encode("ascii"))
        for i, (m, S) in enumerate(meshes):
            progress(0.5 * i / len(meshes), f"Model {i + 1}/{len(meshes)}: vertices")
            for start in range(0, m.n_vertices, block):
                idx = slice(start, min(start + block, m.n_vertices))
                xyz = geometry.apply(S, m.xyz(idx))
                v = np.empty(len(xyz), dtype=vfields)
                v["x"], v["y"], v["z"] = xyz.T
                if colors:
                    rgb = m.colors(idx)
                    rgb = rgb if rgb is not None else np.full((len(xyz), 3), 128, np.uint8)
                    v["red"], v["green"], v["blue"] = rgb.T
                fh.write(v.tobytes())
        base = 0
        for i, (m, _) in enumerate(meshes):
            progress(0.5 + 0.5 * i / len(meshes), f"Model {i + 1}/{len(meshes)}: faces")
            for F in m.face_chunks():
                f = np.empty(len(F), dtype=[("n", "u1"), ("v", "<i4", (3,))])
                f["n"] = 3
                f["v"] = F + base
                fh.write(f.tobytes())
            base += m.n_vertices
    tmp.replace(out)
    return nv, nf


class _ArrayMesh:
    """In-memory mesh with the reading interface of :class:`io.mesh_ply.PlyMesh`."""

    def __init__(self, vertices: np.ndarray, faces: np.ndarray, colors: np.ndarray | None):
        self._v = np.asarray(vertices, np.float64)
        self._f = np.asarray(faces, np.int64)
        self._c = None if colors is None else np.asarray(colors)[:, :3].astype(np.uint8)
        self.n_vertices, self.n_faces = len(self._v), len(self._f)

    @property
    def has_colors(self) -> bool:
        return self._c is not None

    def xyz(self, index=None):
        return self._v if index is None else self._v[index]

    def colors(self, index=None):
        if self._c is None:
            return None
        return self._c if index is None else self._c[index]

    def face_chunks(self, size: int = 4_000_000):
        for start in range(0, self.n_faces, size):
            yield self._f[start:start + size]


def _trimesh_as_ply(path: Path) -> _ArrayMesh:
    import trimesh

    mesh = trimesh.load(str(path), process=False, force="mesh")
    colors = None
    vc = getattr(mesh.visual, "vertex_colors", None)
    if getattr(mesh.visual, "kind", None) == "vertex" and vc is not None and len(vc) == len(mesh.vertices):
        colors = vc
    return _ArrayMesh(mesh.vertices, mesh.faces, colors)


def merge_chunks(doc: "Document", chunks, label: str | None = None, merge_markers: bool = True,
                 merge_tie_points: bool = True, merge_point_clouds: bool = True, merge_models: bool = False,
                 progress=None) -> "Chunk":
    """A new chunk with the content of ``chunks`` (at least two; the inputs are kept), in the
    frame of the first one (internal frame, transform and CRS).

    Sensors and cameras get new keys (identical calibrations stay separate sensors); a
    photo present in several chunks is kept once (the first aligned copy) and its marker
    projections are combined. ``merge_markers``: markers with the same label become one
    (projections combined, position triangulated again in the merged frame), else every
    marker is kept. ``merge_tie_points``, ``merge_point_clouds``, ``merge_models``: tie
    points, dense clouds (colours, normals and classes kept) and meshes (vertex colours)
    concatenated in the merged frame. A COLMAP model of the merged cameras is written, so
    the dense cloud, mesh, DEM and orthomosaic can be built again; DEMs, orthomosaics and
    textures are not merged. ``merged.meta["merge"]`` lists the sources and warnings.
    """
    progress = as_progress(progress)
    sources = _resolve_many(doc, chunks)
    if len(sources) < 2:
        raise ValueError("merge_chunks needs at least two chunks")
    first = sources[0]
    warnings: list[str] = []
    frames = [_frame_to(ch, first, warnings) for ch in sources]
    merged = doc.add_chunk(label or "Merged chunk")
    try:
        shutil.rmtree(merged.data_dir, ignore_errors=True)  # a fresh folder (a removed chunk may have left one)
        _merge_into(merged, sources, frames, warnings, merge_markers, merge_tie_points, merge_point_clouds,
                    merge_models, progress)
    except BaseException:
        doc.remove_chunk(merged)
        raise
    return merged


def _merge_into(merged, sources, frames, warnings, merge_markers, merge_tie_points, merge_point_clouds,
                merge_models, progress: Progress) -> None:
    first = sources[0]
    merged.crs = first.crs
    merged.transform = np.asarray(first.transform, float).copy()
    if first.meta.get("levelled"):
        merged.meta["levelled"] = True
    progress(0.0, f"Merging {len(sources)} chunks")

    # sensors and cameras
    sensor_map: dict[tuple[int, int], int] = {}
    camera_map: dict[tuple[int, int], int] = {}
    kept: dict[str, Camera] = {}  # file -> camera of the merged chunk
    for ci, (ch, S) in enumerate(zip(sources, frames)):
        convert = not crs_mod.is_local(ch.crs) and ch.crs != merged.crs
        for s in ch.sensors.values():
            key = len(merged.sensors)
            merged.sensors[key] = Sensor(key=key, label=s.label, width=s.width, height=s.height, model=s.model,
                                         params=[float(v) for v in s.params], pixel_size_mm=s.pixel_size_mm,
                                         focal_length_mm=s.focal_length_mm, fixed=s.fixed)
            sensor_map[(ci, s.key)] = key
        for c in ch.cameras:
            path_key = _path_key(c.path)
            prev = kept.get(path_key)
            if prev is not None and (prev.aligned or not c.aligned):
                camera_map[(ci, c.key)] = prev.key
                continue
            ref = Reference(location=None if c.reference.location is None else [float(v) for v in c.reference.location],
                            accuracy=list(c.reference.accuracy), enabled=c.reference.enabled)
            meta = dict(c.meta)
            if convert and ref.location and "reference_crs" not in meta:
                meta["reference_crs"] = ch.crs
            new = Camera(key=len(merged.cameras) if prev is None else prev.key, label=c.label, path=c.path,
                         sensor_key=sensor_map[(ci, c.sensor_key)], enabled=c.enabled,
                         transform=None if c.transform is None else _rigid_pose(S, c.transform),
                         reference=ref, meta=meta)
            if prev is None:
                merged.cameras.append(new)
            else:  # an aligned copy replaces an unaligned one
                merged.cameras[[k.key for k in merged.cameras].index(prev.key)] = new
            kept[path_key] = new
            camera_map[(ci, c.key)] = new.key
    used = {c.sensor_key for c in merged.cameras}
    merged.sensors = {k: s for k, s in merged.sensors.items() if k in used}
    duplicates = sum(len(ch.cameras) for ch in sources) - len(merged.cameras)
    progress(0.05, f"{len(merged.cameras)} photos ({duplicates} in more than one chunk)")

    # markers and scale bars
    marker_map: dict[tuple[int, int], int] = {}
    by_label: dict[str, Marker] = {}
    mapped_positions: dict[int, list[np.ndarray]] = {}
    for ci, (ch, S) in enumerate(zip(sources, frames)):
        convert = not crs_mod.is_local(ch.crs) and ch.crs != merged.crs

        def reference(m: Marker) -> Reference:
            loc = m.reference.location
            if loc and convert:
                loc = crs_mod.transform_points(np.array([loc], float), ch.crs, merged.crs,
                                               legacy=Legacy(MERGED_MARKERS, ch))[0]
            return Reference(location=[float(v) for v in loc] if loc is not None and len(loc) else None,
                             accuracy=list(m.reference.accuracy), enabled=m.reference.enabled)

        for m in ch.markers:
            target = by_label.get(m.label) if merge_markers else None
            if target is None:
                target = Marker(key=len(merged.markers), label=m.label, code=m.code, target_type=m.target_type,
                                reference=reference(m), checkpoint=m.checkpoint)
                merged.markers.append(target)
                if merge_markers:
                    by_label[m.label] = target
            else:
                if target.code is None and m.code is not None:
                    target.code, target.target_type = m.code, m.target_type
                if not target.reference.location and m.reference.location:
                    target.reference = reference(m)
            marker_map[(ci, m.key)] = target.key
            for cam_key, proj in m.projections.items():
                new_key = camera_map.get((ci, cam_key))
                if new_key is None:
                    continue
                old = target.projections.get(new_key)
                if old is None or (proj.pinned and not old.pinned):
                    target.projections[new_key] = Projection(proj.x, proj.y, proj.pinned)
            if m.position is not None:
                mapped_positions.setdefault(target.key, []).append(geometry.apply(S, m.position))
    seen_bars = set()
    for ci, ch in enumerate(sources):
        for sb in ch.scalebars:
            a, b = marker_map.get((ci, sb.marker_a)), marker_map.get((ci, sb.marker_b))
            if a is None or b is None or frozenset((a, b)) in seen_bars:
                continue
            seen_bars.add(frozenset((a, b)))
            merged.scalebars.append(ScaleBar(key=len(merged.scalebars), label=sb.label, marker_a=a, marker_b=b,
                                             distance=sb.distance, accuracy=sb.accuracy, enabled=sb.enabled,
                                             checkpoint=sb.checkpoint))

    # tie points (also the 3D points of the COLMAP model)
    progress(0.1, "Tie points")
    tie = _concat_clouds([ch.tie_points.transformed(S) if ch.tie_points is not None else None
                          for ch, S in zip(sources, frames)])
    if tie is None:
        warnings.append("no tie points: the COLMAP model has no 3D points (the depth maps need them)")
    elif merge_tie_points:
        merged.tie_points = tie

    # dense clouds
    parts = [(ch.product_path("point_cloud"), S) for ch, S in zip(sources, frames)]
    parts = [(p, S) for p, S in parts if p is not None and p.exists()]
    if merge_point_clouds and parts:
        n = _write_merged_cloud(parts, merged.data_dir / "point_cloud.ply", progress.sub(0.15, 0.4))
        merged._set_product("point_cloud", merged.data_dir / "point_cloud.ply")
        if len(parts) < len(sources):
            warnings.append(f"dense cloud of {len(parts)} chunks out of {len(sources)}")
        progress(0.55, f"Dense cloud: {n:,} points")
    classes = {}
    for ch in sources:
        classes.update(ch.meta.get("classes", {}))
    if classes:
        merged.meta["classes"] = classes

    # meshes
    if merge_models:
        mparts = [(ch.product_path("model"), S) for ch, S in zip(sources, frames)]
        mparts = [(p, S) for p, S in mparts if p is not None and p.exists()]
        if mparts:
            nv, nf = _write_merged_mesh(mparts, merged.data_dir / "model.ply", progress.sub(0.55, 0.3))
            merged._set_product("model", merged.data_dir / "model.ply")
            if len(mparts) < len(sources):
                warnings.append(f"model of {len(mparts)} chunks out of {len(sources)}")
            progress(0.85, f"Model: {nf:,} faces")

    # COLMAP model of the merged cameras, for the dense step
    progress(0.88, "COLMAP model of the merged cameras")
    if merged.aligned_cameras:
        from .sfm import write_reconstruction_from_chunk

        try:
            write_reconstruction_from_chunk(merged, points=tie)
        except Exception as exc:  # photos moved or unreadable: the merged products are still usable
            warnings.append(f"COLMAP model not written ({exc})")
    else:
        warnings.append("no aligned photo: align the merged chunk before building products")

    # marker positions in the merged frame
    for m in merged.markers:
        pos = marker_position(merged, _without_position(m))
        if pos is None and m.key in mapped_positions:
            pos = np.mean(mapped_positions[m.key], axis=0)
        m.position = pos
    merged.meta["merge"] = {"chunks": [{"key": ch.key, "label": ch.label} for ch in sources],
                            "duplicate_photos": duplicates, "markers_merged": bool(merge_markers),
                            "warnings": warnings}
    progress(1.0, f"Merged chunk {merged.label}: {len(merged.cameras)} photos, {len(merged.markers)} markers")


def _without_position(m: Marker) -> Marker:
    return Marker(key=m.key, label=m.label, projections=m.projections)


# what ``chunk.meta`` says of products, versions, drawings and proxies: not carried into a duplicate, which has none
DUPLICATE_DROPPED_META = ("versions", "active_versions", "drawings", "proxies", "dense", "point_cloud_source",
                          "point_cloud_cleaning", "confidence", "model", "texture", "dem", "dem_edits", "precision",
                          "orthomosaic", "normal_map", "relief", "elevations", "calculator", "field_check", "stones",
                          "pottery", "splat", "tin", "elevation_groups")
# the products of the multispectral and thermal captures in their meta (as core.removal._meta_part sees them):
# dropped from a duplicate, which keeps the settings of the captures (bands, panel, registration, parameters)
DUPLICATE_DROPPED_CAPTURES = {"multispectral": ("reflectance", "reflectance_bands", "indices", "zoning"),
                              "thermal": ("file", "resolution", "stats", "anomaly", "decoded")}


def duplicate_label(doc: "Document", chunk: "Chunk") -> str:
    """The default name of a duplicate of ``chunk``: ``"<label> (copia)"``, then ``"<label> (copia 2)"``, ... -
    the first one no chunk of ``doc`` has. A name of the project's data, the same whatever the interface language."""
    taken = {c.label for c in doc.chunks}
    label, n = f"{chunk.label} (copia)", 1
    while label in taken:
        n += 1
        label = f"{chunk.label} (copia {n})"
    return label


def _placed(ch: "Chunk", transform, crs: str) -> None:
    """``ch`` placed by the alignment of chunks: its transform and system, and the GPS offsets per flight of its
    last georeference dropped (they belong to the transform it had: :mod:`..markers.flights`)."""
    from ..markers import flights

    ch.transform = transform
    ch.crs = crs
    ch.meta.pop(flights.RECORD, None)


def _cameras_of(chunk: "Chunk", cameras) -> list[Camera]:
    """The cameras of ``chunk`` named by ``cameras`` (objects of the chunk, keys or labels), in the order
    of the chunk; ValueError for a camera of another chunk, KeyError for a name that is not there."""
    keys = set()
    for c in cameras:
        if isinstance(c, Camera):
            if not any(c is own for own in chunk.cameras):
                raise ValueError(f"the photo {c.label} is not a photo of the chunk {chunk.label}")
            keys.add(c.key)
        else:
            keys.add(chunk.camera(c).key)
    return [c for c in chunk.cameras if c.key in keys]


def cameras_in_area(chunk: "Chunk", polygon) -> list[Camera]:
    """The cameras of ``chunk`` whose photo frames some of the surface (DEM or model) inside
    ``polygon`` (chunk coordinates), in the order of the chunk (:func:`.patches.photos_for_area`)."""
    from .patches import photos_for_area

    keys = {r["key"] for r in photos_for_area(chunk, polygon, limit=100_000) if r.get("coverage", 0) > 0}
    return [c for c in chunk.cameras if c.key in keys]


def _copy_inputs(chunk: "Chunk", dup: "Chunk") -> None:
    """What the photos of ``dup`` need from the folder of ``chunk``: their masks (settings of the photos, not
    products) and the photos themselves when they live in it - the reference copies of multispectral and thermal
    captures - copied to the same place in the folder of ``dup``, the cameras pointed there."""
    from .masks import mask_dir

    src_dir, dst_dir = chunk.data_dir.resolve(), dup.data_dir
    masks = mask_dir(chunk)
    for cam in dup.cameras:
        mask = masks / f"{cam.key}.png"
        if mask.exists():
            target = mask_dir(dup) / mask.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(mask, target)
        try:
            rel = Path(cam.path).resolve().relative_to(src_dir)
        except ValueError:  # a photo outside the chunk folder: shared as it is
            continue
        target = dst_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(cam.path), target)
        cam.path = str(target)


def _copy_sparse_model(chunk: "Chunk", dup: "Chunk", keys: set) -> bool:
    """The COLMAP model of ``chunk`` into ``dup`` whole - the tie points with the observations of the photos, as the
    alignment and the optimisations left them - so that an optimisation of the copy adjusts what the original would
    (a model written again from the poses has its observations projected exactly: nothing to adjust, Khutm
    2026-11-19). With some of the photos (``keys``) the others leave the model: their observations go, a point seen
    by fewer than two of the photos kept goes with them, their poses are deregistered. False when ``chunk`` has no
    model to copy, or its photos are not named in it."""
    import pycolmap

    from .sfm import _sfm_dir

    src = chunk.product_path("reconstruction")
    names = (chunk.meta.get("sfm") or {}).get("names") or {}
    if src is None or not src.is_dir() or not names:
        return False
    rec = pycolmap.Reconstruction()
    rec.read(str(src))
    key_of = {v: int(k) for k, v in names.items()}
    if not any(key_of.get(im.name) in keys for im in rec.images.values()):
        return False
    dropped = {iid for iid, im in rec.images.items() if key_of.get(im.name) not in keys}
    for iid in dropped:
        image = rec.images[iid]
        for idx in list(image.get_observation_point2D_idxs()):
            if image.points2D[idx].has_point3D():
                rec.delete_observation(iid, idx)
    for fid, frame in list(rec.frames.items()):
        if frame.has_pose and all(int(d.id) in dropped for d in frame.data_ids
                                  if d.sensor_id.type == pycolmap.SensorType.CAMERA):
            rec.deregister_frame(fid)
    out = _sfm_dir(dup) / "model"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    rec.write(str(out))
    dup._set_product("reconstruction", out)
    sfm_meta = dup.meta.setdefault("sfm", {})
    sfm_meta["names"] = {k: v for k, v in names.items() if int(k) in keys}  # the photos of the copy, as written
    sfm_meta.setdefault("image_root", (chunk.meta.get("sfm") or {}).get("image_root"))
    return True


def duplicate_chunk(doc: "Document", chunk: "Chunk", cameras=None, label: str | None = None,
                    keep_products: bool = False) -> "Chunk":
    """See :meth:`Document.duplicate_chunk`."""
    import copy

    from .sfm import write_reconstruction_from_chunk

    if keep_products:
        raise ValueError("keep_products is reserved: a duplicate has no products in this version")
    if not any(chunk is c for c in doc.chunks):
        raise ValueError("the chunk does not belong to this document")
    chosen = list(chunk.cameras) if cameras is None else _cameras_of(chunk, cameras)
    if not chosen:
        raise ValueError("no photo to put in the new chunk")
    every = len(chosen) == len(chunk.cameras)
    keys = {c.key for c in chosen}
    tie = chunk.tie_points
    if tie is None and not every and any(c.aligned for c in chosen):
        # a model written from the poses alone has no 3D points: no stereo partners for the depth maps
        raise ValueError(f"the chunk {chunk.label} has no tie points: a duplicate with some of its photos needs "
                         "them (align the photos again, or duplicate all the photos)")
    dup = doc.add_chunk(label or duplicate_label(doc, chunk))
    try:
        shutil.rmtree(dup.data_dir, ignore_errors=True)  # a fresh folder (a removed chunk may have left one)
        dup.crs = chunk.crs
        dup.transform = np.asarray(chunk.transform, float).copy()
        dup.enabled = chunk.enabled
        meta = copy.deepcopy(chunk.meta)
        for key in DUPLICATE_DROPPED_META:
            meta.pop(key, None)
        for part, keys_ in DUPLICATE_DROPPED_CAPTURES.items():
            if isinstance(meta.get(part), dict):
                for key in keys_:
                    meta[part].pop(key, None)
        dup.meta = meta
        dup.cameras = [copy.deepcopy(c) for c in chosen]
        _copy_inputs(chunk, dup)
        used = {c.sensor_key for c in chosen}
        dup.sensors = {k: copy.deepcopy(s) for k, s in chunk.sensors.items() if k in used}
        dup.markers = []
        for m in chunk.markers:
            new = copy.deepcopy(m)
            new.projections = {k: p for k, p in new.projections.items() if k in keys}
            dup.markers.append(new)
        present = {m.key for m in dup.markers}
        dup.scalebars = [copy.deepcopy(b) for b in chunk.scalebars if b.marker_a in present and b.marker_b in present]
        if every and tie is not None:
            src = chunk.product_path("tie_points")
            out = dup.data_dir / src.name
            shutil.copy2(src, out)
            dup._set_product("tie_points", out)
        if any(c.aligned for c in dup.cameras) and not _copy_sparse_model(chunk, dup, keys):
            # no model to copy (poses imported from elsewhere): the poses as a COLMAP model observing the tie
            # points of the source - depth maps run on it
            write_reconstruction_from_chunk(dup, points=tie)
    except BaseException:
        doc.remove_chunk(dup)
        raise
    return dup


__all__ = ["align_chunks", "merge_chunks", "duplicate_chunk", "duplicate_label", "cameras_in_area", "resolve_chunk",
           "common_markers", "common_cameras", "marker_position",
           "pose_similarity", "icp", "global_guesses", "fpfh_features", "ransac_rigid", "ransac_hypotheses",
           "registration_quality",
           "registration_cloud", "scene_depth", "affine_inverse", "ALIGN_METHODS", "INITIAL_GUESSES"]
