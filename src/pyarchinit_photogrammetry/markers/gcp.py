"""Ground control points, scale bars and georeferencing."""
from __future__ import annotations

import csv
import logging
import re
from pathlib import Path

import numpy as np

from ..core import crs as crs_mod
from ..core import geometry
from ..core.camera import Reference
from ..core.marker import Marker
from ..gnss import frames

log = logging.getLogger(__name__)

# what is converted that carries no frame and epoch, as the warning of frames.legacy_warning names it
CAMERA_REFERENCES = "the positions of the photos"
MARKERS_READ = "the coordinates of the markers"


def triangulate_markers(chunk, min_views: int = 2, only=None) -> None:
    """Triangulate every marker seen in at least ``min_views`` aligned photos. A marker measured
    in fewer photos is placed where the ray of its measurement meets the surface
    (:func:`surface_point`), as Metashape does on its model: it gets coordinates, shows on the
    model and on the orthophoto and can end a scale bar; measured in a second photo it becomes a
    triangulated point. ``only``: these markers alone (the others keep their positions: tie ends,
    ground control points, positions adjusted with the block)."""
    points = _SurfacePoints(chunk)
    wanted = None if only is None else {id(m) for m in only}
    for m in chunk.markers:
        if wanted is not None and id(m) not in wanted:
            continue
        if not m.projections:  # placed in 3D where no photo sees it (or given a position): kept
            continue
        measured = {k: p for k, p in m.projections.items() if p.measured}
        views, obs, first, dropped = [], [], None, []
        for cam_key, proj in (measured or m.projections).items():  # estimates count only without measures
            try:
                cam = chunk.camera(cam_key)
            except KeyError:
                continue
            if not (cam.enabled and cam.aligned):
                continue
            norm = chunk.sensor(cam).unproject([[proj.x, proj.y]])[0]
            if not np.isfinite(norm).all():  # a pixel the lens model cannot invert (the border of a strong calibration)
                dropped.append(cam.label)
                continue
            views.append(geometry.PinholeView(cam.transform))
            obs.append(norm)
            first = first or (cam, proj)
        if len(views) >= min_views:
            m.position = geometry.triangulate(views, np.asarray(obs))
        elif measured:
            m.position = surface_point(chunk, first[0], first[1].x, first[1].y, points) if first else None
        # estimated projections only, fewer than two photos (placed in 3D): the position stays
        if dropped:  # one line per marker, naming the photos: a strong lens may drop many rays near its borders
            names = ", ".join(dropped)
            if first is None and measured:
                log.warning("marker %s: nessuna misura utilizzabile (%d non proiettabili: %s), non triangolato",
                            m.label, len(dropped), names)
            elif len(dropped) == 1:
                log.warning("marker %s: misura non proiettabile in %s (la calibrazione non si inverte in quel punto), "
                            "ignorata", m.label, names)
            else:
                log.warning("marker %s: %d misure non proiettabili in %s (la calibrazione non si inverte in quei "
                            "punti), ignorate", m.label, len(dropped), names)


def views_of(chunk, marker, estimated: bool = False) -> int:
    """How many aligned photos measure a marker (two or more: triangulated; one: on the surface);
    with ``estimated`` the photos where it is only estimated instead (flags to confirm)."""
    n = 0
    for cam_key, proj in marker.projections.items():
        if proj.measured == estimated:
            continue
        try:
            cam = chunk.camera(cam_key)
        except KeyError:
            continue
        n += bool(cam.enabled and cam.aligned)
    return n


def photos_seeing(chunk, point, occlusion: bool = True) -> list[tuple]:
    """The aligned photos that see a point (internal frame): inside the frame, in front of the
    camera and, with ``occlusion``, not hidden by the surface (the dense cloud, else the tie
    points, near the point). ``[(camera, x, y, depth)]`` in COLMAP pixels, the photos where it
    falls nearest the centre first (Metashape's *Filter Photos by Point*)."""
    point = np.asarray(point, float).reshape(3)
    found = []
    for cam in chunk.aligned_cameras:
        sensor = chunk.sensor(cam)
        px, depth = cam.project(sensor, point[None])
        u, v = float(px[0, 0]), float(px[0, 1])
        if depth[0] <= 0 or not (0 <= u < sensor.width and 0 <= v < sensor.height):
            continue
        off = np.hypot(u - sensor.width / 2, v - sensor.height / 2) / np.hypot(sensor.width / 2, sensor.height / 2)
        found.append((off, cam, u, v, float(depth[0])))
    found.sort(key=lambda f: f[0])
    xyz = _SurfacePoints(chunk).xyz() if occlusion and found else None
    near = None
    if xyz is not None:
        reach = 0.2 * float(np.median([d for *_, d in found]))  # occluders that matter lie near the point
        near = xyz[np.einsum("ij,ij->i", xyz - point, xyz - point) < reach ** 2]
    out = []
    for _off, cam, u, v, depth in found:
        if near is not None and len(near) >= 15:
            origin, direction = camera_ray(chunk, cam, u, v)
            radius = depth * 20.0 / max(chunk.sensor(cam).focal_px, 1e-9)
            hit = geometry.point_on_ray(near, origin, direction, radius)
            dist = float(np.linalg.norm(point - origin))
            if hit is not None and float(np.linalg.norm(hit - origin)) < dist - max(0.01 * dist, 3 * radius):
                continue  # something stands between the camera and the point
        out.append((cam, u, v, depth))
    return out


_LAST_SURFACE: dict = {}  # the last surface read ({"key", "xyz"}): placing markers one after another reads it once


class _SurfacePoints:
    """The surface markers measured in one photo are placed on: the dense cloud, else the tie
    points (internal frame), read when first needed and kept until the file changes."""

    def __init__(self, chunk):
        self.chunk, self._xyz, self.key, self._diag = chunk, None, None, None
        for name in ("point_cloud", "tie_points"):
            path = chunk.product_path(name)
            if path is not None and path.exists():
                st = path.stat()
                self.name, self.key = name, (name, str(path), st.st_mtime_ns, st.st_size)
                break

    def xyz(self) -> np.ndarray | None:
        if self._xyz is None and self.key is not None:
            if _LAST_SURFACE.get("key") == self.key:
                self._xyz = _LAST_SURFACE["xyz"]
            else:
                cloud = self.chunk.point_cloud if self.name == "point_cloud" else self.chunk.tie_points
                xyz = None if cloud is None or len(cloud) < 15 else np.asarray(cloud.xyz)
                if xyz is not None:  # internal coordinates are small: single precision halves the memory
                    xyz = xyz.astype(np.float32 if np.abs(xyz).max() < 1e4 else np.float64)
                _LAST_SURFACE.clear()
                _LAST_SURFACE.update(key=self.key, xyz=xyz)
                self._xyz = xyz
        return self._xyz

    def diag(self) -> float:
        """Diagonal of the bounding box of the surface (0 without one)."""
        if self._diag is None:
            if _LAST_SURFACE.get("key") == self.key and "diag" in _LAST_SURFACE:
                self._diag = _LAST_SURFACE["diag"]
            else:
                xyz = self.xyz()
                self._diag = 0.0 if xyz is None else float(np.linalg.norm(np.ptp(xyz, axis=0)))
                if _LAST_SURFACE.get("key") == self.key:
                    _LAST_SURFACE["diag"] = self._diag
        return self._diag


def excluded_photos(chunk, marker) -> set[int]:
    """Photos where the projection of a marker was removed by hand: no estimate goes back there."""
    return {int(k) for k in chunk.meta.get("marker_excluded", {}).get(str(marker.key), [])}


def exclude_photo(chunk, marker, camera_key: int, excluded: bool = True) -> None:
    """Remember (or forget) that a marker is not to be estimated on a photo (it was removed there)."""
    table = chunk.meta.setdefault("marker_excluded", {})
    keys = excluded_photos(chunk, marker)
    keys = keys | {int(camera_key)} if excluded else keys - {int(camera_key)}
    if keys:
        table[str(marker.key)] = sorted(keys)
    else:
        table.pop(str(marker.key), None)


def project_marker(chunk, marker, point=None, max_photos: int = 60) -> int:
    """Estimated projections of a marker (``pinned`` None: Metashape's blue flags) on the photos
    that see it (:func:`photos_seeing`), at most ``max_photos``, from ``point`` (internal frame;
    default its position): for a marker placed in 3D, or measured in one photo and to be found in
    the others. Photos where it is measured keep their measure; earlier estimates are replaced.
    Dragging a flag in a photo (or confirming it) makes it a measure. Returns how many photos
    show it now as an estimate."""
    point = marker.position if point is None else point
    for k in [k for k, p in marker.projections.items() if not p.measured]:
        del marker.projections[k]
    if point is None:
        return 0
    added = 0
    skip = excluded_photos(chunk, marker)  # removed there by hand
    for cam, u, v, _depth in photos_seeing(chunk, point):
        if added >= max_photos:
            break
        if cam.key in marker.projections or cam.key in skip:  # measured there, or removed by hand
            continue
        chunk.add_marker_projection(marker, cam, u, v, pinned=None)
        added += 1
    return added


def camera_ray(chunk, cam, x: float, y: float) -> tuple[np.ndarray, np.ndarray]:
    """Origin and unit direction (internal frame) of the ray of pixel (x, y) of a photo."""
    xn, yn = chunk.sensor(cam).unproject(np.array([[x, y]]))[0]
    d = cam.transform[:3, :3] @ np.array([xn, yn, 1.0])
    return cam.transform[:3, 3].copy(), d / np.linalg.norm(d)


def surface_point(chunk, cam, x: float, y: float, points: _SurfacePoints | None = None) -> np.ndarray | None:
    """Where the ray of pixel (x, y) of a photo meets the surface, in the internal frame: a local
    plane fitted to the points of the dense cloud (else of the tie points) around the ray
    (:func:`geometry.point_on_ray`), first in a wide cylinder to find the depth, then in one of
    about 20 pixels at that depth. None when the ray meets no surface. Kept per measurement."""
    points = points or _SurfacePoints(chunk)
    if points.key is None:
        return None
    sensor = chunk.sensor(cam)
    key = (cam.key, round(float(x), 3), round(float(y), 3), np.asarray(cam.transform).tobytes(),
           tuple(map(float, sensor.params)), points.key)
    cache = chunk._surface_cache
    if key in cache:
        return None if cache[key] is None else cache[key].copy()
    xyz = points.xyz()
    origin, direction = camera_ray(chunk, cam, x, y)
    found = None
    if xyz is not None and np.isfinite(direction).all():  # a pixel the lens model cannot invert has no ray
        diag = points.diag()
        v = xyz - origin
        t = v @ direction
        near = (t > 0) & (np.einsum("ij,ij->i", v, v) - t * t < (0.03 * diag) ** 2)
        sub = xyz[near]  # the points around the ray: every later pass looks only at them
        for frac in (0.01, 0.03):
            found = geometry.point_on_ray(sub, origin, direction, frac * diag)
            if found is not None:
                break
        if found is not None:
            depth = float((found - origin) @ direction)
            radius = depth * 20.0 / max(sensor.focal_px, 1e-9)  # about 20 pixels at that depth
            for k in (1, 2, 4, 8):
                fine = geometry.point_on_ray(sub, origin, direction, k * radius)
                if fine is not None:
                    found = fine
                    break
    if len(cache) > 1000:
        cache.clear()
    cache[key] = found
    return None if found is None else found.copy()


def marker_reprojection_errors(chunk, marker: Marker) -> dict[int, float]:
    """Pixel error of each projection of a triangulated marker."""
    out = {}
    if marker.position is None:
        return out
    for cam_key, proj in marker.projections.items():
        if not proj.measured:  # an estimate falls where the marker is: no error to speak of
            continue
        try:
            cam = chunk.camera(cam_key)
        except KeyError:  # a photo no longer in the chunk (removed, or the chunk split): nothing to measure on
            continue
        if not cam.aligned:
            continue
        px, depth = cam.project(chunk.sensor(cam), marker.position[None, :])
        if depth[0] > 0:
            out[cam_key] = float(np.hypot(px[0, 0] - proj.x, px[0, 1] - proj.y))
    return out


def _parse_rows(path: Path, delimiter: str | None, skip_rows: int):
    text = path.read_text(encoding="utf-8-sig")
    lines = [ln for ln in text.splitlines()[skip_rows:] if ln.strip() and not ln.lstrip().startswith("#")]
    if delimiter is None:
        sample = "\n".join(lines[:5])
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t ").delimiter
        except csv.Error:  # rows of another shape (a line with the CRS on top): the sign most lines carry
            counts = {d: sum(d in ln for ln in lines) for d in ";\t,"}  # ";" first: decimal commas
            best = max(counts, key=counts.get)
            delimiter = best if 2 * counts[best] > len(lines) else " "
    if delimiter == " ":
        return [ln.split() for ln in lines]
    return [list(r) for r in csv.reader(lines, delimiter=delimiter)]


def _header_crs(path: Path, skip_rows: int) -> str | None:
    """The CRS written on a line of its own above the points (``EPSG:32632``, or a PROJ string as
    ``+proj=utm +zone=32 +datum=WGS84``), as an ``EPSG:`` code; ``None`` without one."""
    for line in path.read_text(encoding="utf-8-sig").splitlines()[skip_rows:]:
        comment = line.lstrip().startswith("#")
        text = line.strip().lstrip("#").strip()
        code = re.match(r"(?i)epsg:(\d+)\b", text)
        if code:
            return f"EPSG:{code.group(1)}"
        if text.startswith("+proj="):
            from pyproj import CRS
            from pyproj.exceptions import CRSError

            try:
                epsg = CRS.from_user_input(text).to_epsg(min_confidence=70)
            except CRSError:
                epsg = None
            if not epsg:
                log.warning("The CRS line of %s has no EPSG code: %s", path.name, text)
            return f"EPSG:{epsg}" if epsg else None
        if text and not comment and any(ch.isdigit() for ch in text.split()[-1]):
            return None  # the points begin: no CRS above them
    return None


def projected_crs_for(crs: str | None, sample_lonlat: np.ndarray | None = None) -> str | None:
    """Photogrammetric products need metric axes: geographic CRS become the local UTM zone."""
    if crs is None or crs_mod.is_local(crs) or not crs_mod.is_geographic(crs):
        return crs
    if sample_lonlat is None:
        raise ValueError(f"{crs} is geographic: give a projected CRS or coordinates to pick the UTM zone")
    lon, lat = np.asarray(sample_lonlat, float)[:2]
    return crs_mod.utm_for_lonlat(lon, lat)


def import_reference(chunk, path, crs: str | None = None, delimiter: str | None = None, columns: str = "nxyz",
                     skip_rows: int = 0, create_markers: bool = True, imported: list | None = None) -> int:
    """Read marker coordinates. ``crs`` is the CRS of the file (without it, a CRS line above the points, else the
    chunk's); geographic coordinates (e.g. EPSG:4326, columns x = longitude, y = latitude) are converted to the
    chunk CRS, which becomes the local UTM zone when the chunk has no metric CRS yet. A name finds the marker of
    the same name, else a target found in the photos whose name differs only in case, spaces, ``_`` and ``-``
    (``target1`` is ``target 1``). The labels of the markers given coordinates are appended to ``imported``."""
    path = Path(path)
    rows = _parse_rows(path, delimiter, skip_rows)
    src_crs = crs or _header_crs(path, skip_rows) or chunk.crs
    parsed = []
    for row in rows:
        vals = dict(zip(columns, row))
        if not {"n", "x", "y"} <= set(vals):
            continue
        try:
            # a cell never holds the delimiter: a comma in it is a decimal comma (columns split by ";", tabs, spaces)
            xyz = np.array([float(str(vals[k]).replace(",", ".")) for k in ("x", "y")]
                           + [float(str(vals.get("z") or 0.0).replace(",", "."))])
        except ValueError:
            continue  # header row
        parsed.append((vals, xyz))
    if not parsed:
        return 0
    if crs_mod.is_local(chunk.crs) or crs_mod.is_geographic(chunk.crs):
        if not crs_mod.is_local(src_crs):
            chunk.crs = projected_crs_for(src_crs, parsed[0][1]) if crs_mod.is_geographic(src_crs) else src_crs
    count = 0
    names = {vals["n"].strip() for vals, _ in parsed}
    # a loose name goes only to a target seen in the photos that no name of the file claims as it is, once
    loose_pool = [m for m in chunk.markers if m.projections and m.label not in names]
    frame = None if crs_mod.is_local(src_crs) else frames.frame_of(src_crs)
    frame = frame if frame in frames.EUROPEAN else None  # recorded: the European frames (heights.mixed_frames)
    for vals, xyz in parsed:
        if not crs_mod.is_local(src_crs) and src_crs != chunk.crs:  # markers carry no frame and epoch
            xyz = crs_mod.transform_points(xyz[None], src_crs, chunk.crs, legacy=frames.Legacy(MARKERS_READ, chunk))[0]
        label = vals["n"].strip()
        marker = _find_marker(chunk, label, loose_pool)
        if marker is None:
            if not create_markers:
                continue
            marker = chunk.add_marker(label)
        acc = float(vals["a"]) if vals.get("a") else marker.reference.accuracy[0]
        marker.reference = Reference(location=xyz.tolist(), accuracy=[acc, acc, acc], enabled=True)
        # the frame the marker was measured in (a European one: a network RTK in RDN2008), for heights.mixed_frames
        recorded = chunk.meta.get("marker_frames") or {}
        if frame:
            recorded[marker.label] = frame
        else:
            recorded.pop(marker.label, None)
        if recorded:
            chunk.meta["marker_frames"] = recorded
        else:
            chunk.meta.pop("marker_frames", None)
        count += 1
        if imported is not None:
            imported.append(marker.label)
    return count


def unseen_references(chunk, labels=None) -> list[str]:
    """The markers with coordinates that no photo shows (of ``labels`` only, when given: the points of one file):
    a name of the file that matched no target found in the photos, or a point still to be placed by hand."""
    wanted = None if labels is None else set(labels)
    return [m.label for m in chunk.markers if m.reference.location is not None and not m.projections
            and (wanted is None or m.label in wanted)]


def _loose(label: str) -> str:
    """A name without case, spaces, ``_`` and ``-``: ``target1`` and ``TARGET_1`` are ``target 1``."""
    return re.sub(r"[\s_\-]+", "", label).casefold()


def _find_marker(chunk, label: str, loose_pool: list | None = None) -> Marker | None:
    """The marker of that label; else, among ``loose_pool``, the one marker whose label differs only in case,
    spaces, ``_`` and ``-`` (taken out of the pool); else the marker of that target code."""
    for m in chunk.markers:
        if m.label == label:
            return m
    if loose_pool is not None:
        loose = [m for m in loose_pool if _loose(m.label) == _loose(label)]
        if len(loose) == 1:  # a survey file writes "target1" for the target detected as "target 1"
            loose_pool.remove(loose[0])
            return loose[0]
    try:
        code = int(label)
    except ValueError:
        return None
    for m in chunk.markers:
        if m.code == code:
            return m
    return None


def export_reference(chunk, path) -> Path:
    """Write markers (reference and estimated coordinates, errors) as CSV, or as an Excel
    workbook when ``path`` ends in ``.xlsx`` (the same columns, numbers as numbers)."""
    path = Path(path)
    errors = {e["label"]: e for e in marker_errors(chunk)}
    header = ["label", "x_ref", "y_ref", "z_ref", "x_est", "y_est", "z_est", "error_m", "projections", "type"]
    rows = []
    for m in chunk.markers:
        ref = m.reference.location or [None] * 3
        est = chunk.to_world(m.position) if m.position is not None else [None] * 3
        e = errors.get(m.label, {})
        rows.append([m.label, *ref, *est, e.get("error"), len(m.projections), "check" if m.checkpoint else "control"])
    if path.suffix.lower() == ".xlsx":
        from ..io.tables import Sheet, write_xlsx

        return write_xlsx(path, {"markers": Sheet(header, rows, [None, 3, 3, 3, 3, 3, 3, 4, 0, None])})
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return path


def camera_reference_errors(chunk) -> dict:
    """``{camera key: {"reference", "estimated", "delta", "error"}}`` for the cameras with a
    reference position (the GPS of the photos): the reference in the chunk CRS (converted from
    the CRS it was read in, as the georeferencing does) and, for an aligned camera of a
    georeferenced chunk, the estimated centre and ``estimated - reference`` in metres. A
    reference in ITRF2020 converts at its own epoch, one written before the frames as before
    (:func:`_converted`). Nothing of the chunk changes; references that cannot be compared yet
    (in a real system while the chunk is still in local coordinates) are left out; references in the local frame of a
    local chunk (a positions file) are compared there. When the georeference estimated a vertical offset for the
    flight of a photo (:mod:`.flights`, ``meta["gps_height_by_flight"]``) the entry has ``"offset"`` and the camera is
    compared with its reference less that offset (``reference`` stays the position as read)."""
    from .flights import camera_offsets

    shifted = camera_offsets(chunk)
    groups: dict[str, list] = {}
    for cam in chunk.cameras:
        if cam.reference.location:
            groups.setdefault(cam.meta.get("reference_crs", chunk.crs), []).append(cam)
    out = {}
    for ref_crs, cams in groups.items():
        locs = np.array([cam.reference.location for cam in cams], float).reshape(-1, 3)
        same = ref_crs == chunk.crs or (crs_mod.is_local(ref_crs) and crs_mod.is_local(chunk.crs))
        if not same:
            if crs_mod.is_local(ref_crs) or crs_mod.is_local(chunk.crs) or crs_mod.is_geographic(chunk.crs):
                continue
            locs = _converted(chunk, cams, locs, ref_crs, chunk.crs)
        for cam, loc in zip(cams, locs):
            entry = {"reference": loc}
            target = loc
            if cam.key in shifted:
                entry["offset"] = shifted[cam.key]
                target = loc - np.array([0.0, 0.0, shifted[cam.key]])
            if cam.aligned:  # in the chunk's own system, local too: the transform puts the camera there
                est = np.asarray(chunk.to_world(cam.center), float)
                entry.update(estimated=est, delta=est - target, error=float(np.linalg.norm(est - target)))
            out[cam.key] = entry
    return out


def camera_references(chunk, cameras, crs: str | None = None, relative: bool = False) -> tuple[dict, str | None]:
    """The reference positions of ``cameras`` (those that have one) in one coordinate system: ``({camera key:
    position}, system)``. Every reference is read in its ``meta["reference_crs"]`` (the chunk's when it has none:
    one chunk can hold the GPS of the EXIF in EPSG:4326 and a positions file in a projected system) and converted to
    ``crs``; without it, to metric axes: the chunk's system when it is projected, else the first projected system of
    the references, else the UTM zone of the geographic ones. A reference in ITRF2020 converts at its own epoch, one
    written before the frames as before (:func:`_converted`). A reference that cannot be converted (a local frame and a
    real coordinate system) is left out.

    ``relative``: only where the photos are relative to each other matters (the pairs of photos, the span of a flight,
    how a block fits them): without ``crs`` they go on the horizontal part of those metric axes
    (:func:`..core.crs.horizontal`), through which their heights pass as they are - no grid of a geoid is needed, and a
    height common to all of them does not matter."""
    groups: dict[str, list] = {}
    for cam in cameras:
        if cam.reference.location:
            groups.setdefault(cam.meta.get("reference_crs", chunk.crs), []).append(cam)
    if crs is None:
        crs = _metric_crs(chunk, groups)
        if relative:
            crs = crs_mod.horizontal(crs)
    out = {}
    for ref_crs, cams in groups.items():
        locs = np.array([cam.reference.location for cam in cams], float).reshape(-1, 3)
        if ref_crs != crs and not (crs_mod.is_local(ref_crs) and crs_mod.is_local(crs)):
            if crs_mod.is_local(ref_crs) or crs_mod.is_local(crs):
                continue
            locs = _converted(chunk, cams, locs, ref_crs, crs)
        out.update((cam.key, loc) for cam, loc in zip(cams, locs))
    return out, crs


def _converted(chunk, cams, locs: np.ndarray, ref_crs: str, dst: str) -> np.ndarray:
    """``locs``, the references of ``cams`` (photos of ``chunk``) in their system ``ref_crs``, in ``dst``. In a system
    of ITRF2020, where positions move with time, a reference whose record names its frame
    (:func:`..gnss.frames.position_frame`, as the program writes them from the frames on) converts at its epoch
    (``meta["gnss"]["epoch"]``); one whose record names none - written before the frames: its frame is unknown, as
    :mod:`..gnss.quality` counts it - by PROJ's own transformation where it has one that is no ballpark, else as a
    position on WGS 84, with a warning for the chunk (:func:`..gnss.frames.legacy_transform`). Between two European
    frames (a base typed in ETRF2014 or ETRF2020, a chunk in RDN2008 or ETRS89: :func:`..gnss.frames.european_hop`) at
    the epoch of each shot - the one of its record, else the date of the photo, else the epoch of the survey. One
    conversion for each kind, each position at its own epoch."""
    if not frames.dynamic(ref_crs):
        if not (frames.european_hop(ref_crs, dst) or frames.dynamic(dst)):
            return crs_mod.transform_points(locs, ref_crs, dst)
        epochs = [frames.shot_epoch(cam) for cam in cams]
        if any(e is None for e in epochs):
            survey = frames.survey_epoch(chunk)
            epochs = [survey if e is None else e for e in epochs]
        return crs_mod.transform_points(locs, ref_crs, dst, epoch=epochs)
    framed = np.array([frames.position_frame(cam.meta.get("gnss")) in frames.DYNAMIC for cam in cams], bool)
    out = np.empty((len(locs), 3))
    if framed.any():
        epochs = [(cam.meta.get("gnss") or {}).get("epoch") for cam, keep in zip(cams, framed) if keep]
        out[framed] = crs_mod.transform_points(locs[framed], ref_crs, dst,
                                               epoch=[np.nan if e is None else e for e in epochs])
    if not framed.all():
        out[~framed] = crs_mod.transform_points(locs[~framed], ref_crs, dst,
                                                legacy=frames.Legacy(CAMERA_REFERENCES, chunk, photos=True))
    return out


def _metric_crs(chunk, groups: dict[str, list]) -> str | None:
    """The metric system :func:`camera_references` brings references grouped by system to."""
    if not crs_mod.is_local(chunk.crs) and not crs_mod.is_geographic(chunk.crs):
        return chunk.crs
    real = [g for g in groups if not crs_mod.is_local(g)]
    if not real:
        return next(iter(groups), chunk.crs)
    projected = next((g for g in real if not crs_mod.is_geographic(g)), None)
    return projected or projected_crs_for(real[0], groups[real[0]][0].reference.location)


def _camera_reference_pairs(chunk) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[int]]:
    """(internal centres, reference positions in chunk CRS, accuracies, camera keys) of referenced cameras; a chunk
    still in local coordinates takes the metric system of the references."""
    cams = [cam for cam in chunk.aligned_cameras if cam.reference.enabled and cam.reference.location]
    positions, crs = camera_references(chunk, cams, None if crs_mod.is_local(chunk.crs) else chunk.crs)
    if crs_mod.is_local(chunk.crs) and not crs_mod.is_local(crs):
        chunk.crs = crs
    cams = [cam for cam in cams if cam.key in positions]
    return (np.asarray([cam.center for cam in cams]).reshape(-1, 3),
            np.asarray([positions[cam.key] for cam in cams]).reshape(-1, 3),
            np.asarray([float(np.mean(cam.reference.accuracy)) for cam in cams]), [cam.key for cam in cams])


def preflight(chunk, use_gps: bool | None = None) -> None:
    """The refusal the georeference of ``chunk`` would meet, raised before the alignment
    (:func:`..engine.sfm.align_cameras`) when its pose priors or the georeference after it will convert the references
    of the photos that are switched on: the position of the first photo of each system of those references is
    converted as :func:`update_transform` and the pose priors convert them all - into the system of the chunk (into the
    metric axes of the references for a chunk still in a local frame) -, so that what the system needs - the grid of a
    geoid (:class:`..gnss.heights.GridMissing`), an epoch in a frame that moves - raises here; what only another photo
    of the same system lacks (its own epoch) is not checked, and is met by the conversion of all of them.

    Nothing to check when fewer than three photos have a position switched on, for a geographic system (the
    georeference says it), and - with ``use_gps`` False, the positions not holding the alignment - when three control
    markers have a position or two measured projections: :func:`update_transform` places the chunk on the markers
    the alignment triangulates, which this cannot know before it (markers whose photos it does not align leave the
    positions of the photos to place the chunk, and the refusal comes after the alignment).
    :func:`..engine.sfm.match_photos` only logs it as a warning: the matching needs no system, and the references of
    the photos may still be switched off before the alignment."""
    cams = [cam for cam in chunk.cameras if cam.enabled and cam.reference.enabled and cam.reference.location]
    if len(cams) < 3 or crs_mod.is_geographic(chunk.crs):
        return
    if use_gps is False:
        markers = [m for m in chunk.markers if not m.checkpoint and m.reference.enabled and m.reference.location
                   and (m.position is not None or sum(p.measured for p in m.projections.values()) >= 2)]
        if len(markers) >= 3:
            return
    first: dict[str, object] = {}
    for cam in cams:
        first.setdefault(cam.meta.get("reference_crs", chunk.crs), cam)
    camera_references(chunk, list(first.values()), None if crs_mod.is_local(chunk.crs) else chunk.crs)


def cameras_span_their_accuracy(chunk, factor: float = 10.0, aligned: bool = True) -> bool:
    """The camera references (the GPS of the photos) cover an area at least ``factor`` times
    their accuracy: they can place and turn the survey (a flight over a site), not an object
    on a table or a trench of a few metres, where they are only noise. The references of the
    aligned cameras; with ``aligned`` False those of every enabled photo, aligned or not - the
    photos an alignment is about to place, when nothing is aligned yet
    (:func:`..engine.sfm.auto_mapper`)."""
    cams = [cam for cam in (chunk.aligned_cameras if aligned else chunk.cameras)
            if cam.enabled and cam.reference.enabled and cam.reference.location]
    positions, _crs = camera_references(chunk, cams, relative=True)  # a span: no geoid needed
    if len(positions) < 3:
        return False
    xy = np.array([positions[cam.key][:2] for cam in cams if cam.key in positions])
    accs = [float(np.mean(cam.reference.accuracy[:2])) if cam.reference.accuracy else 5.0
            for cam in cams if cam.key in positions]
    span = float(np.linalg.norm(np.ptp(xy, axis=0)))
    return span >= factor * float(np.median(accs))


def _non_collinear(points: np.ndarray) -> bool:
    if len(points) < 3:
        return False
    s = np.linalg.svd(points - points.mean(0), compute_uv=False)
    return s[1] > 1e-6 * max(s[0], 1e-12)


def resolve_marker(chunk, ref) -> Marker:
    """A marker of the chunk from itself, its label, its key or its target code (a coded
    target detected in the photos is named ``target <code>``)."""
    if isinstance(ref, Marker):
        return ref
    text = str(ref).strip()
    for m in chunk.markers:
        if m.label == text:
            return m
    if text.lstrip("-").isdigit():
        n = int(text)
        for m in chunk.markers:
            if m.code is not None and int(m.code) == n:
                return m
        for m in chunk.markers:
            if m.key == n:
                return m
    raise KeyError(f"no marker {ref!r} in chunk {chunk.label}")


def _bar_observations(chunk, bars) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(lengths in the internal frame, distances, weights ``1 / accuracy**2``) of the bars whose
    two markers are placed."""
    lengths, distances, weights = [], [], []
    for sb in bars:
        a, b = chunk.marker_by_key(sb.marker_a), chunk.marker_by_key(sb.marker_b)
        if a.position is not None and b.position is not None:
            d = float(np.linalg.norm(a.position - b.position))
            if d > 0:
                lengths.append(d)
                distances.append(sb.distance)
                weights.append(1.0 / max(sb.accuracy, 1e-6) ** 2)
    return np.array(lengths), np.array(distances), np.array(weights)


def _bar_scale(chunk, bars) -> float | None:
    """The scale (world units per internal unit) the control scale bars ask for: least squares of
    ``scale * length - distance`` weighted by ``1 / accuracy**2`` (of two bars measured equally
    well, the longer one gives the scale more precisely); None without usable bars."""
    d, dist, w = _bar_observations(chunk, bars)
    return float(np.sum(w * dist * d) / np.sum(w * d * d)) if len(d) else None


def similarity_with_bars(src, dst, weights, lengths=(), distances=(), bar_weights=()) -> np.ndarray:
    """Weighted similarity mapping the points ``src`` onto ``dst`` with scale bars as further
    observations of the scale (``scale * length = distance``): the joint least-squares solution,
    every observation weighted by ``1 / accuracy**2``. The rotation and the centroid come from the
    points, the scale from points and bars together: a bar measured to the millimetre outweighs
    camera positions known to metres, positions known to centimetres over a whole site outweigh
    a short bar."""
    src, dst, w = np.asarray(src, float), np.asarray(dst, float), np.asarray(weights, float)
    m = geometry.umeyama(src, dst, with_scale=True, weights=w)
    d, dist, wb = (np.asarray(v, float) for v in (lengths, distances, bar_weights))
    if not len(d):
        return m
    _, rot, _ = geometry.decompose_similarity(m)  # the best rotation for any positive scale
    mu_s, mu_d = w @ src / w.sum(), w @ dst / w.sum()
    xs, xd = src - mu_s, dst - mu_d
    scale = ((np.sum(w * np.einsum("ij,ij->i", xd, xs @ rot.T)) + np.sum(wb * dist * d))
             / (np.sum(w * np.einsum("ij,ij->i", xs, xs)) + np.sum(wb * d * d)))
    return geometry.compose_similarity(float(scale), rot, mu_d - scale * rot @ mu_s)


def _has_references(chunk) -> bool:
    """The chunk has enabled coordinates to be placed by: control points or camera positions."""
    return (any(not m.checkpoint and m.reference.enabled and m.reference.location for m in chunk.markers)
            or any(c.reference.enabled and c.reference.location for c in chunk.aligned_cameras))


def control_scalebars(chunk) -> list:
    return [sb for sb in chunk.scalebars if sb.enabled and not sb.checkpoint]


def orientation_set_aside(chunk) -> bool:
    """True when something else places the chunk, so the orientation markers of a hand orientation
    (:mod:`..engine.orient`) no longer do: three or more control markers with typed references that are not
    orientation markers (the total station's or the GNSS points measured later), or - in a real system, not LOCAL -
    three or more photo positions that :func:`update_transform` would use (not an object scaled by control bars
    with positions that do not span their accuracy). Otherwise they keep placing it, whatever the system's name.
    Set aside, they take no part in :func:`update_transform` and :func:`marker_errors` lists them as ``orientation``."""
    if not any(getattr(m, "orientation", False) for m in chunk.markers):
        return False
    others = [m for m in chunk.markers if not getattr(m, "orientation", False) and not m.checkpoint
              and m.reference.enabled and m.reference.location]
    if len(others) >= 3:
        return True
    if crs_mod.is_local(chunk.crs):
        return False
    cams = [c for c in chunk.aligned_cameras if c.reference.enabled and c.reference.location]
    if len(cams) < 3:
        return False
    return not (control_scalebars(chunk) and not cameras_span_their_accuracy(chunk))


def control_markers(chunk) -> list:
    """The control markers: enabled typed references, not check points, and not the orientation markers set aside
    (:func:`orientation_set_aside`). What the fit, the optimisation and its fixed points count."""
    aside = orientation_set_aside(chunk)
    return [m for m in chunk.markers if not m.checkpoint and m.reference.enabled and m.reference.location
            and not (aside and getattr(m, "orientation", False))]


def _orientation_markers(chunk) -> list:
    """The orientation markers of a local system (:mod:`..engine.orient`) with their typed references (none when
    they are set aside, :func:`orientation_set_aside`)."""
    if orientation_set_aside(chunk):
        return []
    return [m for m in chunk.markers if m.orientation and m.reference.enabled and m.reference.location
            and not m.checkpoint]


def _orientation_origin(chunk) -> Marker | None:
    """The orientation marker A (the origin of the frame): by its role - the first key of
    ``meta["orientation"]["markers"]`` - not by its label (it may be renamed); else the first orientation marker."""
    keys = (chunk.meta.get("orientation") or {}).get("markers") or []
    marks = [m for m in chunk.markers if m.orientation]
    return next((m for m in marks if keys and m.key == keys[0]), marks[0] if marks else None)


def _scaled_about_bars(chunk, bars, s: float, centre=None) -> np.ndarray:
    """``chunk.transform`` with the scale ``s``, rotation kept and ``centre`` (chunk coordinates; default the centre
    of the bars' ends) where it is."""
    if centre is None:
        ends = [chunk.marker_by_key(k).position for sb in bars for k in (sb.marker_a, sb.marker_b)
                if chunk.marker_by_key(k).position is not None]
        c = chunk.to_world(np.mean(ends, axis=0)[None])[0]
    else:
        c = np.asarray(centre, float).reshape(3)
    k = s / chunk.scale
    about = np.eye(4)
    about[:3, :3] *= k
    about[:3, 3] = c - k * c
    return about @ chunk.transform


def _orientation_fit(src, dst, weights, s: float, markers, origin) -> np.ndarray:
    """The transform of a chunk placed by its orientation markers only, with the scale ``s`` of the control bars:
    the rotation of the rigid fit of the scaled positions on the references, the translation that puts the first
    orientation marker (the origin, *Orientamento A*) exactly on its reference (a weighted fit passes through no
    point: a later bar rescales the chunk about A)."""
    rigid = geometry.umeyama(s * np.asarray(src, float), np.asarray(dst, float), with_scale=False, weights=weights)
    _, rot, t = geometry.decompose_similarity(rigid)
    anchor = next((i for i, m in enumerate(markers) if origin is not None and m.key == origin.key), None)
    if anchor is not None:
        t = np.asarray(dst[anchor], float) - s * rot @ np.asarray(src[anchor], float)
    return geometry.compose_similarity(s, rot, t)


def update_transform(chunk, use_cameras: bool | None = None, gps_height_by_flight: bool | None = None) -> dict:
    """Fit ``chunk.transform`` and return an accuracy report.

    Priority: control markers (>= 3) -> camera references (>= 3) -> scale bars
    (scale only). Observations are weighted by ``1 / accuracy**2``, so millimetric
    GCPs dominate metre-level GNSS camera positions, and the control scale bars join the fit
    as observations of the scale (:func:`similarity_with_bars`). With scale bars, camera
    positions that cover less than ten times their accuracy (a phone or a drone over an object
    or a trench) are left out: the bars scale the chunk in local coordinates. Check bars and
    check points only measure the result. The report lists control/check point and scale-bar
    errors.

    Orientation markers (a local system oriented by hand, :func:`..engine.orient.orient`): placed alone with control
    bars they give rotation and translation (anchored on A, the origin) and the bars the scale; with scale bars
    alone the frame is kept and only the scale changes, about A; a fit they took part in says
    ``+orientation`` in ``method`` and sets ``meta["levelled"]``. In a real system, or with three or more other
    control markers, they step aside (:func:`orientation_set_aside`): left out of the fit, listed in
    ``orientation_not_used``.

    Flights (:mod:`.flights`): ``gps_height_by_flight`` (None: the choice kept in ``meta["gps_height_by_flight"]``,
    off by default; True or False is kept there for the next georeferences): when the camera positions place the
    chunk and their photos make two flights or more, the fit estimates one vertical offset per flight with the
    similarity (the biggest flight the datum, offset 0; every flight free when control points take part in the fit);
    when control points place the chunk alone the offsets are measured on the cameras. ``method`` then says
    ``+flights``; when the flights do not determine the offsets (:func:`.flights.joint_fit`) the plain fit is kept
    and ``by_flight_failed`` says why. The choice is written only when the fit succeeds. The errors per flight, the
    offsets and the flights whose height looks off (from the joint model, with the option off too) are in
    ``report["gps_flights"]`` and ``meta["gps_flights"]``.

    A fit that raises leaves the chunk's record of the last georeference (``meta["gps_flights"]``) as it was.
    """
    from . import flights as flights_mod

    previous = chunk.meta.get(flights_mod.RECORD)
    try:
        return _update_transform(chunk, use_cameras, gps_height_by_flight)
    except BaseException:
        if previous is not None:  # the transform did not change: its offsets still belong to it
            chunk.meta[flights_mod.RECORD] = previous
        raise


def _update_transform(chunk, use_cameras: bool | None, gps_height_by_flight: bool | None) -> dict:
    """The fit of :func:`update_transform`."""
    from . import flights as flights_mod

    if crs_mod.is_geographic(chunk.crs):
        raise ValueError(f"chunk CRS {chunk.crs} is geographic; use a projected CRS (e.g. the UTM zone)")
    # the choice is written into the chunk only once the fit succeeded (an error leaves the chunk as it was)
    by_flight = bool(chunk.meta.get(flights_mod.OPTION) if gps_height_by_flight is None else gps_height_by_flight)
    chunk.meta.pop(flights_mod.RECORD, None)  # the offsets of an earlier fit do not belong to this one
    groups = flights_mod.flight_groups(chunk.cameras)
    offsets: dict[int, float] | None = None
    datum = None
    joint: dict | None = None  # the joint fit with the offsets, run for the note also with the option off
    chunk.triangulate_markers()
    aside = orientation_set_aside(chunk)
    ctrl = [m for m in chunk.markers if not m.checkpoint and m.reference.enabled and m.reference.location
            and m.position is not None and not (aside and m.orientation)]
    src = np.array([m.position for m in ctrl]).reshape(-1, 3)
    dst = np.array([m.reference.location for m in ctrl], float).reshape(-1, 3)
    acc = np.array([np.mean(m.reference.accuracy) for m in ctrl], float)
    method = None
    if use_cameras is None:
        use_cameras = len(ctrl) < 3
        if use_cameras and control_scalebars(chunk) and not cameras_span_their_accuracy(chunk):
            use_cameras = False  # an object, a trench: local coordinates scaled by the bars
    if use_cameras and ctrl and crs_mod.is_local(chunk.crs):
        use_cameras = False  # local marker frame: GNSS camera positions live in another frame
    ckeys: list[int] = []
    if use_cameras:
        cs, cd, ca, ckeys = _camera_reference_pairs(chunk)
        src, dst, acc = np.vstack([src, cs]), np.vstack([dst, cd]), np.r_[acc, ca]
    bars = control_scalebars(chunk)
    oriented = [m for m in ctrl if m.orientation]
    if _non_collinear(dst) and len(src) >= 3:
        d, dist, wb = _bar_observations(chunk, bars)
        w = 1.0 / np.maximum(acc, 1e-6) ** 2
        s = _bar_scale(chunk, bars) if oriented and len(oriented) == len(ctrl) and not use_cameras else None
        flight = np.r_[np.full(len(ctrl), -1), [groups.get(k, flights_mod.NO_TIME) for k in ckeys]].astype(int)
        timed = flights_mod.timed_flights(groups, ckeys)
        if s:
            # the orientation markers keep the frame, the bars give the scale: the markers' distances do not
            chunk.transform = _orientation_fit(src, dst, w, s, ctrl, _orientation_origin(chunk))
        else:
            plain = similarity_with_bars(src, dst, w, d, dist, wb)
            if len(timed) >= 2:
                # one vertical offset per flight solved with the similarity: the biggest flight is the datum, unless
                # control points take part in the fit and give the heights themselves (every flight free)
                if not len(ctrl):
                    sizes = {f: int(np.sum(flight == f)) for f in timed}
                    datum = max(timed, key=lambda f: (sizes[f], -f))
                try:
                    joint = flights_mod.joint_fit(src, dst, w, flight, datum, d, dist, wb)
                except Exception as exc:  # noqa: BLE001 - the diagnosis never fails a fit the plain one makes
                    log.warning("GPS offsets per flight not computed: %s", exc)
                    joint = {"transform": None, "offsets": {}, "condition": float("nan"), "reason": f"error: {exc}"}
                joint.update(src=src[len(ctrl):], dst=dst[len(ctrl):], flight=flight[len(ctrl):])
            if by_flight and joint is not None and joint["reason"] is None:
                chunk.transform, offsets = joint["transform"], joint["offsets"]
            else:
                chunk.transform = plain  # the option off: the plain fit, as before the flights
        method = "markers+cameras" if use_cameras and len(ctrl) else ("cameras" if use_cameras else "markers")
        if offsets is not None:
            method += "+flights"
        if len(d):
            method += "+scalebars"
        if oriented:
            method += "+orientation"
            chunk.meta["levelled"] = True
    elif bars:
        s = _bar_scale(chunk, bars)
        if s and not crs_mod.is_local(chunk.crs) and not _has_references(chunk):
            # georeferenced elsewhere (an imported project) with nothing to fit it again: the bars
            # scale it where it is, about their centre, in its CRS
            chunk.transform = _scaled_about_bars(chunk, bars, s)
            method = "scalebars"
        elif s and _orientation_markers(chunk):
            # oriented by hand (orientation markers that do not place it now): the frame kept, the new scale about
            # A, the origin (where it is, else its reference), as the fit on the markers anchors it
            a = _orientation_origin(chunk)
            centre = (chunk.to_world(a.position[None])[0] if a.position is not None
                      else np.asarray(a.reference.location, float)) if a is not None else None
            chunk.transform = _scaled_about_bars(chunk, bars, s, centre)
            method = "scalebars+orientation"
            chunk.meta["levelled"] = True
        elif s:
            _, rot, _ = geometry.decompose_similarity(chunk.transform)
            chunk.transform = geometry.compose_similarity(s, rot, np.zeros(3))
            method = "scalebars"
            if not crs_mod.is_local(chunk.crs):  # a scale alone does not place the chunk in a CRS
                chunk.crs = crs_mod.LOCAL
    if gps_height_by_flight is not None:  # the fit succeeded: the choice kept for the next ones
        if gps_height_by_flight:
            chunk.meta[flights_mod.OPTION] = True
        else:
            chunk.meta.pop(flights_mod.OPTION, None)
    report = {"method": method, "crs": chunk.crs, "markers": marker_errors(chunk),
              "gps_flights": _flights_record(chunk, method, by_flight, groups, offsets, datum, joint),
              "scalebars": scalebar_errors(chunk), "scale": float(chunk.scale),
              "orientation_not_used": [m.label for m in chunk.markers if aside and m.orientation]}
    for kind in ("control", "check"):
        errs = [e["error"] for e in report["markers"] if e["type"] == kind and e["error"] is not None]
        report[f"{kind}_rmse"] = float(np.sqrt(np.mean(np.square(errs)))) if errs else None
        errs = [e["error"] for e in report["scalebars"] if e["type"] == kind and e["error"] is not None]
        report[f"scalebar_{kind}_rmse"] = float(np.sqrt(np.mean(np.square(errs)))) if errs else None
    return report


def _flights_record(chunk, method, by_flight: bool, groups: dict, offsets: dict | None, datum,
                    joint: dict | None = None) -> dict | None:
    """The errors of the GPS of the photos per flight after a georeference (:func:`.flights.record`), kept in
    ``meta["gps_flights"]``: with the offsets the fit estimated; when three or more control points placed the chunk
    and the option is on, the offsets measured on the cameras against it. The note (``suggest``) comes from the joint
    model - the offsets of :func:`.flights.joint_fit` (``joint``, run also with the option off) or, with the control
    points in charge, those measured against them -, never from the residuals of the plain fit, which tilts the block
    to take up a flight flown on its own strip. ``by_flight_failed``: why the option could not estimate the offsets
    (the plain fit kept). None (nothing kept) for a chunk not placed in a real system or without aligned cameras
    with a position."""
    from . import flights as flights_mod

    if method is None or crs_mod.is_local(chunk.crs) or method.startswith("scalebars"):
        return None
    cams = [c for c in chunk.aligned_cameras if c.reference.enabled and c.reference.location]
    if not cams:
        return None
    check = None  # (offsets, transform, src, dst, flight) of the joint model, for the note
    if joint is not None and joint["reason"] is None:
        check = (joint["offsets"], joint["transform"], joint["src"], joint["dst"], joint["flight"])
    elif joint is None and method.startswith("markers"):  # the control points placed the chunk: offsets measured
        cs, cd, ca, ckeys = _camera_reference_pairs(chunk)
        if len(flights_mod.timed_flights(groups, ckeys)) >= 2:
            flight = np.array([groups.get(k, flights_mod.NO_TIME) for k in ckeys], int)
            measured = flights_mod.offsets_against(chunk.transform, cs, cd, 1.0 / np.maximum(ca, 1e-6) ** 2, flight)
            check = (measured, chunk.transform, cs, cd, flight)
            if by_flight:
                offsets = measured
    suggest: list[int] = []
    if check is not None:
        found, transform, src, dst, flight = check
        photos = {f: int(np.sum(flight == f)) for f in found}
        sd_within = flights_mod.residual_sd(transform, src, dst, flight, found)
        suggest = flights_mod.off_flights(found, photos, sd_within)
    failed = joint["reason"] if by_flight and joint is not None and joint["reason"] else None
    # every photo with a position takes the offset of its flight, also one switched off (its error is shown)
    keys = {c.key: groups.get(c.key, flights_mod.NO_TIME) for c in chunk.cameras if c.reference.location}
    rec = flights_mod.record(chunk, by_flight, datum if offsets else None, offsets or {}, keys)
    rec["suggest"] = suggest
    rec["measured"] = bool(offsets) and joint is None  # offsets measured against control points, not estimated
    if failed:
        rec["by_flight_failed"] = failed
    return rec


def marker_errors(chunk) -> list[dict]:
    """Per marker its type (``control``, ``check``, or ``orientation`` for the orientation markers set aside,
    :func:`orientation_set_aside`: their references are in the hand frame, so no error), the difference from its
    reference, its projections and its error in the photos."""
    out = []
    aside = orientation_set_aside(chunk)
    for m in chunk.markers:
        if aside and m.orientation:
            kind = "orientation"
        else:
            kind = "check" if m.checkpoint else "control"
        e = {"label": m.label, "type": kind, "error": None,
             "dx": None, "dy": None, "dz": None, "projections": sum(p.measured for p in m.projections.values()),
             "estimated": sum(not p.measured for p in m.projections.values()), "pixel_error": None}
        px = marker_reprojection_errors(chunk, m)
        if px:
            e["pixel_error"] = float(np.sqrt(np.mean(np.square(list(px.values())))))
        if m.position is not None and m.reference.location and kind != "orientation":
            d = chunk.to_world(m.position) - np.asarray(m.reference.location, float)
            e.update(dx=float(d[0]), dy=float(d[1]), dz=float(d[2]), error=float(np.linalg.norm(d)))
        out.append(e)
    return out


def scalebar_errors(chunk) -> list[dict]:
    """Every scale bar: its distance, the distance between its markers in the chunk now and
    the difference (``type`` control or check; check bars and disabled bars do not scale)."""
    out = []
    s = chunk.scale
    for sb in chunk.scalebars:
        a, b = chunk.marker_by_key(sb.marker_a), chunk.marker_by_key(sb.marker_b)
        e = {"label": sb.label, "marker_a": a.label, "marker_b": b.label, "distance": sb.distance,
             "accuracy": sb.accuracy, "type": "check" if sb.checkpoint else "control", "enabled": sb.enabled,
             "estimated": None, "error": None}
        if a.position is not None and b.position is not None:
            est = float(s * np.linalg.norm(a.position - b.position))
            e.update(estimated=est, error=est - sb.distance)
        out.append(e)
    return out


def import_scalebars(chunk, path, accuracy: float = 0.001, delimiter: str | None = None) -> dict:
    """Scale bars from a text file: ``marker_a, marker_b, distance[, accuracy[, check]]`` per
    line (markers by label or target code, metres; separated by commas, semicolons, tabs or
    spaces; a first line that is not numbers is a header, ``#`` starts a comment). Returns
    ``{"bars": [labels], "missing": [pairs whose markers are not in the chunk]}``."""
    lines = [ln for ln in Path(path).read_text(encoding="utf-8-sig").splitlines()
             if ln.strip() and not ln.lstrip().startswith("#")]
    if delimiter is None and lines:
        delimiter = next((d for d in (";", "\t", ",") if d in lines[0]), None)  # None: spaces
    bars, missing = [], []
    for i, line in enumerate(lines):
        row = [c.strip() for c in (line.split(delimiter) if delimiter else line.split())]
        if len(row) < 3:
            continue
        number = row[2].replace(",", ".") if delimiter != "," else row[2]
        try:
            distance = float(number)
        except ValueError:
            if i == 0:
                continue  # a header
            raise ValueError(f"line {i + 1}: the distance {row[2]!r} is not a number") from None
        acc = float(row[3].replace(",", ".")) if len(row) > 3 and row[3] else accuracy
        check = len(row) > 4 and row[4].lower() in ("1", "true", "check", "si", "sì", "yes", "x")
        try:
            a, b = resolve_marker(chunk, row[0]), resolve_marker(chunk, row[1])
        except KeyError:
            missing.append(f"{row[0]}-{row[1]}")
            continue
        bars.append(chunk.add_scalebar(a, b, distance, acc, checkpoint=check).label)
    return {"bars": bars, "missing": missing}
