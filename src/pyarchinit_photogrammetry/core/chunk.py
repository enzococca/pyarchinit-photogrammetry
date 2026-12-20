"""Chunk: a set of photos processed together, with all its products.

The chunk keeps every product in its *internal* frame (the frame of the
structure-from-motion solution). ``chunk.transform`` maps internal
coordinates to the chunk CRS (a similarity: scale, rotation, translation).
Rasters (DEM, orthomosaic) are written directly in the chunk CRS.
"""
from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Iterable

import numpy as np

from . import crs as crs_mod
from . import geometry, stamps
from . import paths as paths_mod
from .camera import FOCAL_GUESS, Camera, Reference, Sensor
from .marker import Marker, Projection, ScaleBar
from .pointcloud import PointCloud
from .progress import Cancelled, ProgressCallback, as_progress

log = logging.getLogger(__name__)

if TYPE_CHECKING:  # pragma: no cover
    from .document import Document

# the images read as they are; the camera raw files (io.raw.RAW_EXTENSIONS, DNG among them) are developed first
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}

# Downscale factor per quality level (same scale of values a photogrammetrist expects).
QUALITY_DOWNSCALE = {"ultra": 1, "highest": 1, "high": 2, "medium": 4, "low": 8, "lowest": 16}


@dataclass
class Chunk:
    key: int
    label: str
    document: "Document | None" = None
    enabled: bool = True
    crs: str = crs_mod.LOCAL
    transform: np.ndarray = field(default_factory=geometry.identity)
    sensors: dict[int, Sensor] = field(default_factory=dict)
    cameras: list[Camera] = field(default_factory=list)
    markers: list[Marker] = field(default_factory=list)
    scalebars: list[ScaleBar] = field(default_factory=list)
    products: dict[str, str] = field(default_factory=dict)  # name -> file relative to data_dir
    meta: dict = field(default_factory=dict)
    _tie_points: PointCloud | None = field(default=None, repr=False)
    _surface_cache: dict = field(default_factory=dict, repr=False)  # markers measured in one photo
    # the photo paths (absolute) that the project file stored relative when it was read: they stay relative when the
    # volume of a missing photo cannot be told (core.paths.portable)
    _stored_relative: set = field(default_factory=set, repr=False, compare=False)
    # while a script runs (core.versions.keep_during): every product it writes again is kept first as a version
    keep_versions: bool = field(default=False, repr=False, compare=False)
    _kept_during: dict = field(default_factory=dict, repr=False, compare=False)  # product -> version id
    _kept_folders: list = field(default_factory=list, repr=False, compare=False)  # (product, id) taken out of the list

    # ------------------------------------------------------------------ paths
    @property
    def data_dir(self) -> Path:
        if self.document is None:
            raise RuntimeError("chunk is not attached to a document")
        d = self.document.files_dir / f"chunk_{self.key}"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def product_path(self, name: str) -> Path | None:
        rel = self.products.get(name)
        return None if rel is None else self.data_dir / rel

    def _set_product(self, name: str, path: Path) -> None:
        self.products[name] = os.path.relpath(path, self.data_dir)

    def _frame_moved(self) -> list[str]:
        """The products marked as left in an earlier internal frame (``meta["frame_moved"]``, an optimisation whose
        georeference followed the frame: :func:`..engine.sfm._follow_internal_frame`)."""
        moved = self.meta.get("frame_moved")
        return list(moved.get("products") or []) if isinstance(moved, dict) else []

    def _unmark(self, name: str) -> None:
        marked = self._frame_moved()
        if name in marked:
            marked = [p for p in marked if p != name]
            if marked:
                self.meta["frame_moved"]["products"] = marked
            else:
                self.meta.pop("frame_moved", None)

    def _rebuilt(self, name: str) -> None:
        """The product ``name`` was built again from the alignment of now (a builder, not an edit in place): it is no
        longer marked as left in an earlier internal frame."""
        self._unmark(name)

    def _drop_product(self, name: str) -> None:
        """The product ``name`` taken away from the chunk, with its mark of an earlier internal frame."""
        self.products.pop(name, None)
        self._unmark(name)

    def own_product_path(self, name: str) -> Path:
        """Where a product changed in place (cleaned, cropped, with its confidence) is written:
        always the chunk folder. A product that is a file of another program - the DEM or the
        orthomosaic exported by Metashape - is never overwritten: the changed copy replaces
        it in the project only."""
        files = {"point_cloud": "point_cloud.ply", "model": "model.ply", "dem": "dem.tif",
                 "orthomosaic": "orthomosaic.tif", "normal_map": "normal_map.tif"}
        return self.data_dir / files.get(name, f"{name}.dat")

    def _before_product_write(self, name: str) -> None:
        """Called by every builder right before it writes the file of the product ``name``: while
        :attr:`keep_versions` is on (a script runs, :func:`.versions.keep_during`) the product as it is
        now is kept first - once per product - so that *Annulla lo script* can bring it back."""
        if self.keep_versions:
            from . import versions

            versions.before_write(self, name)

    # ------------------------------------------------------------ properties
    @property
    def aligned_cameras(self) -> list[Camera]:
        return [c for c in self.cameras if c.enabled and c.aligned]

    @property
    def tie_points(self) -> PointCloud | None:
        if self._tie_points is None and self.product_path("tie_points"):
            self._tie_points = PointCloud.load(self.product_path("tie_points"))
        return self._tie_points

    @tie_points.setter
    def tie_points(self, value: PointCloud | None) -> None:
        self._tie_points = value
        if value is not None and self.document is not None:
            self._before_product_write("tie_points")
            path = value.save_ply(self.data_dir / "tie_points.ply")
            self._set_product("tie_points", path)

    @property
    def point_cloud(self) -> PointCloud | None:
        p = self.product_path("point_cloud")
        return PointCloud.load(p) if p and p.exists() else None

    @point_cloud.setter
    def point_cloud(self, value: PointCloud) -> None:
        self._before_product_write("point_cloud")
        path = value.save_ply(self.data_dir / "point_cloud.ply")
        self._set_product("point_cloud", path)

    def point_classes(self) -> dict[int, int]:
        """Points per class of the dense cloud (empty without one); reads only the class column."""
        p = self.product_path("point_cloud")
        return PointCloud.read_class_counts(p) if p and p.exists() else {}

    @property
    def model(self):
        """The mesh as a ``trimesh.Trimesh`` in internal coordinates with its vertex colours (or
        ``None``). Read with :func:`io.mesh_ply.read_mesh`: trimesh alone drops the colours of a
        mesh with texture coordinates and splits its vertices along the seams."""
        p = self.product_path("model")
        if not p or not p.exists():
            return None
        import trimesh

        from ..io.mesh_ply import read_mesh

        m = read_mesh(p)
        return trimesh.Trimesh(m.xyz, m.faces, vertex_colors=m.colors, process=False)

    @property
    def dem_path(self) -> Path | None:
        return self.product_path("dem")

    @property
    def orthomosaic_path(self) -> Path | None:
        return self.product_path("orthomosaic")

    @property
    def scale(self) -> float:
        return geometry.decompose_similarity(self.transform)[0]

    def sensor(self, camera: Camera) -> Sensor:
        return self.sensors[camera.sensor_key]

    def camera(self, label_or_key) -> Camera:
        for c in self.cameras:
            if c.key == label_or_key or c.label == label_or_key:
                return c
        raise KeyError(label_or_key)

    def set_cameras_enabled(self, cameras: Iterable[Camera | str], enabled: bool) -> int:
        """Enable or disable photos (objects of the chunk, keys or labels): a disabled photo stays in
        the chunk with its pose but alignment, depth maps, orthomosaic and texture leave it out from
        their next run. Returns how many photos changed; KeyError for a name that is not there
        (nothing changed then), ValueError for a Camera object of another chunk (a duplicate shares the keys
        of its source: its photos are never taken for those of this chunk)."""
        targets = []
        for c in cameras:
            if isinstance(c, Camera):
                if not any(c is own for own in self.cameras):
                    raise ValueError(f"the photo {c.label} is not a photo of the chunk {self.label}")
                targets.append(c)
            else:
                targets.append(self.camera(c))
        changed = 0
        for cam in {id(c): c for c in targets}.values():
            if cam.enabled != bool(enabled):
                cam.enabled = bool(enabled)
                changed += 1
        return changed

    def marker(self, label_or_key) -> Marker:
        for m in self.markers:
            if m.key == label_or_key or m.label == label_or_key or (m.code is not None and m.code == label_or_key):
                return m
        raise KeyError(label_or_key)

    def to_world(self, points: np.ndarray) -> np.ndarray:
        return geometry.apply(self.transform, points)

    def to_internal(self, points: np.ndarray) -> np.ndarray:
        return geometry.apply(np.linalg.inv(self.transform), points)

    # ----------------------------------------------------------------- photos
    def add_photos(self, paths: Iterable[str | os.PathLike], *, recursive: bool = False, raw: dict | None = None,
                   prefer: str = "jpeg", progress: ProgressCallback | None = None) -> list[Camera]:
        """Add photos (files or folders). Photos sharing camera body, lens and
        resolution share one :class:`Sensor`. EXIF GPS becomes the camera reference; its accuracy comes from
        the RTK state in the XMP of DJI photos, else it is [5, 5, 10] m. With *only the fix positions* on, the
        references of the photos added are switched off unless they are RTK fixes.

        Camera raw files (DNG, CR2, CR3, NEF, ARW, RAF, ORF, RW2, PEF...: :mod:`..io.raw`, needs rawpy) are
        developed once into the chunk folder, all in the same way, and the camera points to the developed copy:
        ``camera.meta["raw"]`` names the raw file, whose EXIF is the camera's. ``raw``: the development
        (``format`` "jpg" or "tif", ``quality``, ``exposure`` in EV, ``tone`` "auto", "camera", "local", "file" or "linear",
        ``half_size``, ``detail``; default
        :data:`..io.raw.DEFAULTS`). A raw and an image of the same shot (same folder and name) make one photo:
        the image by default, the raw with ``prefer="raw"``; a shot already in the chunk is not added again."""
        from ..gnss.apply import accuracy, keep_only_fix, set_camera_position
        from ..gnss.dji import SOURCE_XMP
        from ..io import raw as rawio
        from ..io.exif import read_exif

        progress = as_progress(progress)
        files, left = rawio.photo_files(paths, IMAGE_EXTENSIONS, recursive=recursive, prefer=prefer)
        if left:
            from ..gui.i18n import tr

            other = "JPEG" if prefer == "jpeg" else "raw"
            progress.message(tr("{0} file non aggiunti: dello stesso scatto c'è il file {1}", len(left), other))
        existing = set(self.photo_sources())
        # the kinds (raw or not) of the files of each shot: a raw and an image of one shot are one photo, two
        # images of the same name (DJI_0002.JPG and DJI_0002.png) stay two
        shots: dict[tuple, set[bool]] = {}
        for p in existing:
            shots.setdefault(rawio.shot_key(p), set()).add(rawio.is_raw(p))
        todo = []
        for f in files:
            f = f.resolve()
            kinds = shots.setdefault(rawio.shot_key(f), set())
            if f in existing or (not rawio.is_raw(f)) in kinds:
                continue
            existing.add(f)
            kinds.add(rawio.is_raw(f))
            todo.append(f)
        raws = [f for f in todo if rawio.is_raw(f)]
        developed = rawio.develop(self.data_dir / rawio.FOLDER, raws, raw, progress) if raws else {}
        added = []
        for f in todo:
            meta_raw = None
            if f in developed:
                d = developed[f]
                info = {**d["info"], "width": d["width"], "height": d["height"]}
                path, meta_raw = d["path"], d["record"]
            else:
                info, path = read_exif(f), f
            sensor = self._sensor_for(info)
            cam = Camera(key=self._next_key(self.cameras), label=f.stem, path=str(path), sensor_key=sensor.key,
                         meta={k: v for k, v in info.items() if k not in ("gps", "rtk")})
            if meta_raw:
                cam.meta["raw"] = meta_raw
            if info.get("gps"):
                rtk = info.get("rtk") or {}
                set_camera_position(cam, info["gps"], "EPSG:4326", accuracy(rtk.get("status"), rtk.get("std")),
                                    SOURCE_XMP if rtk else "exif", status=rtk.get("status"),
                                    extra={k: v for k, v in rtk.items() if k != "status"})
            self.cameras.append(cam)
            added.append(cam)
        if added:
            keep_only_fix(self)
        return added

    def photo_sources(self) -> dict[Path, Camera]:
        """The cameras by the files they come from: the photo each one reads and, for a developed raw, the raw
        file too (resolved paths)."""
        out: dict[Path, Camera] = {}
        for c in self.cameras:
            out[Path(c.path).resolve()] = c
            source = (c.meta.get("raw") or {}).get("path")
            if source:
                out[Path(source).resolve()] = c
        return out

    def develop_raw_photos(self, raw: dict | None = None, cameras: Iterable[Camera] | None = None,
                           force: bool = False, progress: ProgressCallback | None = None) -> dict:
        """Develop again the raw files of the cameras (all, or ``cameras``): the copies that are missing, those
        whose raw changed and, with ``raw`` (see :meth:`add_photos`), all with other settings. The size of the
        photos must stay the one of their sensor, so ``half_size`` stays as each photo was added. Returns
        ``{"developed": n, "missing": [labels of the cameras whose raw file is not found]}``."""
        from ..io import raw as rawio

        chosen = [c for c in (self.cameras if cameras is None else cameras) if c.meta.get("raw")]
        missing = [c.label for c in chosen if not Path(c.meta["raw"]["path"]).is_file()]
        chosen = [c for c in chosen if c.label not in missing]
        groups: dict[bool, list[Camera]] = {}
        for c in chosen:
            groups.setdefault(bool((c.meta["raw"].get("settings") or {}).get("half_size")), []).append(c)
        progress = as_progress(progress)
        count = 0
        for i, (half, cams) in enumerate(groups.items()):
            base = cams[0].meta["raw"].get("settings") or {}
            opts = rawio.settings({**base, **{k: v for k, v in (raw or {}).items() if v is not None},
                                   "half_size": half})
            sources = {Path(c.meta["raw"]["path"]): c for c in cams}
            suffix = "." + opts["format"]
            names = {src: Path(c.path).with_suffix(suffix).name for src, c in sources.items()}
            before = {src: (Path(c.path).stat().st_mtime_ns if Path(c.path).is_file() else None)
                      for src, c in sources.items()}
            done = rawio.develop(self.data_dir / rawio.FOLDER, list(sources), opts,
                                 progress.sub(i / len(groups), 1 / len(groups)), force=force, names=names)
            for src, d in done.items():
                cam = sources[src]
                sensor = self.sensors[cam.sensor_key]
                if (d["width"], d["height"]) != (sensor.width, sensor.height):
                    raise ValueError(f"{cam.label}: the developed photo is {d['width']} x {d['height']}, its "
                                     f"sensor {sensor.width} x {sensor.height}")
                old = Path(cam.path)
                if old.resolve() != d["path"].resolve():
                    old.unlink(missing_ok=True)
                elif before[src] == d["path"].stat().st_mtime_ns:
                    cam.meta["raw"] = d["record"]
                    continue
                cam.path, cam.meta["raw"] = str(d["path"]), d["record"]
                count += 1
        self._surface_cache.clear()
        return {"developed": count, "missing": missing}

    def _sensor_for(self, info: dict) -> Sensor:
        sig = (info.get("make"), info.get("model"), info["width"], info["height"], info.get("focal_length_mm"))
        for s in self.sensors.values():
            if (s.label, s.width, s.height, s.focal_length_mm) == (f"{sig[0] or ''} {sig[1] or ''}".strip() or "camera", sig[2], sig[3], sig[4]):
                return s
        from ..io import exif

        w, h = info["width"], info["height"]
        f_px, source = exif.focal_px(info)
        if f_px is None:
            f_px, source = FOCAL_GUESS * max(w, h), "guess"
            log.warning("%s: the photos say no focal length, guessed %.0f px (a %.0f mm lens on a 35 mm camera); "
                        "the alignment estimates it", sig[1] or "camera", f_px, 36.0 * FOCAL_GUESS)
        f35 = 36.0 * f_px / max(w, h)
        lens = f"{info.get('lens') or ''} {sig[1] or ''}".lower()
        fisheye = "fisheye" in lens or "fish-eye" in lens or (source != "guess" and f35 <= 15)
        sensor = Sensor(key=self._next_key(self.sensors.values()),
                        label=f"{sig[0] or ''} {sig[1] or ''}".strip() or "camera",
                        width=w, height=h, model="OPENCV_FISHEYE" if fisheye else "OPENCV",
                        params=[f_px, f_px, w / 2.0, h / 2.0, 0.0, 0.0, 0.0, 0.0],
                        focal_length_mm=info.get("focal_length_mm"), focal_source=source,
                        focal_prior=None if source == "guess" else float(f_px))
        self.sensors[sensor.key] = sensor
        return sensor

    def set_sensor_model(self, sensor_key: int, model: str) -> Sensor:
        """Another lens model for a sensor (e.g. ``OPENCV_FISHEYE`` for a fisheye that was not
        recognised): focal length and principal point kept, distortion reset; align again after."""
        s = self.sensors[sensor_key]
        s.model, s.params = model, s.converted(model)
        return s

    @staticmethod
    def _next_key(items) -> int:
        keys = [i.key for i in items]
        return max(keys, default=-1) + 1

    def unreadable_photos(self, cameras: Iterable[Camera] | None = None) -> list[Camera]:
        """Aligned cameras (or ``cameras``) whose photo cannot be read: missing, empty (a
        Dropbox / iCloud / OneDrive file kept online only) or not an image."""
        from ..engine.visibility import unreadable_photos

        return unreadable_photos(self, None if cameras is None else list(cameras))

    def missing_photos(self, cameras: Iterable[Camera] | None = None) -> list[Camera]:
        """Enabled cameras (or ``cameras``) whose photo file is missing or empty, found without reading the photos
        (:func:`..engine.visibility.missing_photos`): what a project just opened reports."""
        from ..engine.visibility import missing_photos

        return missing_photos(self, None if cameras is None else list(cameras))

    def relink_photos(self, folder: str | os.PathLike, only_unreadable: bool = False,
                      cameras: Iterable[Camera] | None = None) -> dict:
        """Point the cameras to the photos with the same names in ``folder`` (searched with its
        subfolders), e.g. a copy on another disk of a folder kept online only by Dropbox.
        ``only_unreadable``: only the photos that cannot be read now; ``cameras``: only these. Returns
        ``{"relinked", "not_found", "unreadable", "image_root"}``."""
        from ..engine.sfm import relink_photos

        return relink_photos(self, folder, only_unreadable=only_unreadable,
                             cameras=None if cameras is None else list(cameras))

    def set_photo_path(self, camera: Camera, path: str | os.PathLike) -> Camera:
        """The photo of ``camera`` read from the file ``path`` from now on (another name, another folder: Metashape's
        *Change Path*); for a developed raw, ``path`` is the raw file, developed again when its copy is missing.
        FileNotFoundError for a missing or empty file, ValueError when its size is not the one of the camera's
        sensor (:func:`..engine.sfm.set_photo_path`)."""
        from ..engine.sfm import set_photo_path

        return set_photo_path(self, camera, path)

    def remove_cameras(self, cameras: Iterable[Camera]) -> None:
        """Photos out of the chunk (their files stay where they are), with their measurements of the
        markers and their names in the alignment model: the model keeps their images, which nothing
        maps to a photo any more, so optimising or refining it leaves them out, and a new alignment
        does not use them."""
        drop = {c.key for c in cameras}
        self.cameras = [c for c in self.cameras if c.key not in drop]
        for m in self.markers:
            for k in drop:
                m.projections.pop(k, None)
        names = (self.meta.get("sfm") or {}).get("names")
        if isinstance(names, dict):
            for k in drop:
                names.pop(str(k), None)
        self._surface_cache.clear()

    # ------------------------------------------------------------- alignment
    def match_photos(self, quality: str = "high", keypoint_limit: int = 40000, tiepoint_limit: int = 8000,
                     pair_selection: str = "auto", progress: ProgressCallback | None = None,
                     exclude_stationary: bool = False, generic: bool | None = None, reference: str | None = None,
                     neighbours: int = 20, apply_masks: str = "keypoints", guided_matching: bool = False,
                     reset: bool = True, gpu: str | None = None, matcher: str = "sift", *,
                     engine: str | None = None) -> None:
        """Detect and match features (SIFT) between photos, with the choices of Metashape's
        *Align Photos* (see :func:`engine.sfm.match_photos`): ``quality`` (the accuracy), the
        ``generic`` preselection (None: from 40 photos up), the ``reference`` preselection
        (``source``: the GPS of the photos, ``estimated``: a previous alignment, ``sequential``:
        the capture order; every photo with its ``neighbours`` nearest), ``apply_masks``
        (``keypoints``, ``tiepoints`` or ``none``), ``guided_matching``, ``exclude_stationary``
        (matches that do not move between photos dropped: the background of a turntable
        photographed from a fixed camera); ``reset`` False keeps the matches and the alignment
        there are and only matches the photos added since. The older ``pair_selection`` word
        stands in when ``generic`` and ``reference`` are not given. ``gpu``: ``auto`` (the best
        GPU shares the pairs with the CPU), ``off``, an adapter index or part of its name
        (None: the ``PPG_GPU`` environment variable, ``auto`` by default). ``matcher``: ``sift``,
        or learned key points matched by LightGlue, ``disk`` or ``aliked`` (:mod:`engine.learned`:
        more matches on thermal frames and on surfaces with little texture). ``engine``:
        ``auto``, ``classic`` or ``native`` (None: the ``PPG_ENGINE`` environment variable,
        ``auto`` by default; :mod:`engine.switch`). The native engine does this step
        (:mod:`engine.native_match`: its own SIFT, preselection and matching, the result exported
        to COLMAP's database for the alignment) when it is asked for and nothing keeps it from
        running - the native core missing or switched off, a learned ``matcher``, rigs of
        360-degree photos, processing nodes, a camera model it does not know -; otherwise, and
        when it fails half way, the classic step runs with the same arguments and the reason is
        kept (with ``auto``, a request the native engine does not take goes to the classic step
        as the program's choice: no reason kept, no warning - an INFO line when the native core is
        missing, switched off or too old; :func:`engine.switch.decline`); a
        cancel, a full disk and a request the step refuses (an argument, a chunk without photos:
        the error the classic step gives) stop the step as they are. ``auto`` is the native
        engine for this step since the native matching passed its gate. What was asked and what
        was used are kept in ``meta["engine"]``."""
        from ..engine import sfm, switch

        choice = switch.resolve("match_photos", engine)
        kwargs = dict(quality=quality, keypoint_limit=keypoint_limit, tiepoint_limit=tiepoint_limit,
                      pair_selection=pair_selection, progress=as_progress(progress),
                      exclude_stationary=exclude_stationary, generic=generic, reference=reference,
                      neighbours=neighbours, apply_masks=apply_masks, guided_matching=guided_matching,
                      reset=reset, gpu=gpu)
        if choice.used == "native":
            from ..engine import native_match

            reason = native_match.cannot_run(self, matcher, reset)
            if reason is not None:
                choice = switch.decline(choice, reason, notice=native_match.core_unavailable() is not None)
        if choice.used == "native":
            try:
                native_match.match_photos(self, **kwargs)
            except Cancelled:
                raise
            except Exception as exc:  # noqa: BLE001 - whatever stopped the native step: the classic one does the step
                if native_match.disk_full(exc):  # a full disk, whichever layer says so: no engine can go on
                    raise
                if native_match.refused(exc):  # an error of the request: the caller's, whichever engine runs
                    raise
                choice = switch.fall_back(choice, f"native matching failed: {exc}")
        if choice.used == "classic":
            sfm.match_photos(self, matcher=matcher, **kwargs)
        switch.record(self, "match_photos", choice)

    def align_cameras(self, progress: ProgressCallback | None = None, mapper: str = "auto", reset: bool = True,
                      use_gps: bool | None = None, adaptive_fitting: bool = False, tiepoint_limit: int | None = None,
                      ba_global_ratio: float | None = None, ba_global_refinements: int | None = None,
                      gps_height_by_flight: bool | None = None, *, engine: str | None = None) -> int:
        """Estimate camera poses and sparse tie points. Returns the number of aligned photos.
        ``mapper``: ``incremental``, ``global`` or ``auto``; ``use_gps`` (None: when the photos
        have them): the GPS positions of the photos hold the block during the incremental
        alignment; ``adaptive_fitting``: Metashape's adaptive camera model fitting; ``reset``
        False registers the photos added since the last alignment into it (see
        :func:`engine.sfm.align_cameras`); ``engine``: ``auto``, ``classic`` or ``native`` (None: the
        ``PPG_ENGINE`` environment variable, ``auto`` by default; :mod:`engine.switch`). ``native``
        aligns the photos with the global mapper of the native engine (:mod:`engine.native_map`) when
        nothing keeps it from running - the native core missing, switched off (``PPG_NATIVE=0``) or
        without the mapper, the ``incremental`` or ``hierarchical`` mapper asked, photos added to an
        alignment (``reset`` False), rigs, calibrations held fixed, a camera model it does not know -;
        otherwise the classic alignment runs and the reason is kept. A block the native mapper refuses
        (photos left out, cameras off the GPS of the photos, a large reprojection error) or a failure of
        it hands the alignment to the classic chain, which aligns with its own rules, and the reason is
        kept too; a cancel and a full disk stop the step. ``auto`` is the native alignment (since its
        gate) when the mapper it picks is the global one, with the same fallbacks; else the classic one.
        ``classic`` keeps the classic alignment. What was asked and what was used are kept in
        ``meta["engine"]``.

        A new alignment lives in a new arbitrary frame: the chunk transform is reset and,
        when references exist (>= 3 GCPs or GNSS camera positions, or scale bars), the
        chunk is georeferenced/scaled again automatically; ``gps_height_by_flight`` (None: the
        choice of the chunk) is passed to :meth:`update_transform`: one vertical offset per flight of
        the photos in the fit on their GPS. The alignment itself does not take the offsets: with
        ``use_gps`` the incremental mapper is still held, with a robust loss, to the raw GPS heights.
        """
        from ..engine import native_map, sfm, switch
        from ..markers import flights as flights_mod

        choice = switch.resolve("align_cameras", engine)
        if choice.requested == "auto" and choice.used == "native" and not native_map.auto_takes(self, mapper):
            choice = switch.Choice("auto", "classic", None)  # auto chose the classic mapper: not a fallback
        if choice.used == "native":
            reason = native_map.cannot_run(self, mapper, reset)
            if reason is not None:
                choice = switch.decline(choice, reason, notice=native_map.core_unavailable() is not None)
        n = sfm.align_cameras(self, progress=as_progress(progress), mapper=mapper, reset=reset, use_gps=use_gps,
                              adaptive_fitting=adaptive_fitting, tiepoint_limit=tiepoint_limit,
                              ba_global_ratio=ba_global_ratio, ba_global_refinements=ba_global_refinements,
                              engine=choice.used)
        gave_up = (self.meta.get("sfm") or {}).get("native_fallback")
        if choice.used == "native" and gave_up:  # the native mapper gave up: the classic chain aligned
            choice = switch.fall_back(choice, gave_up)
        switch.record(self, "align_cameras", choice)  # the alignment is there, whatever its georeference meets
        # a new frame: what was kept in the old one knows it. Also with reset=False (photos added to the block):
        # COLMAP continues from the old model but its mapper scales and moves it again (the cameras of the test
        # trench moved by a similarity of scale 0.90), so the old internal coordinates are not the new ones
        self.meta["alignment_id"] = uuid.uuid4().hex
        self.transform = geometry.identity()
        self.meta.pop("levelled", None)
        self.meta.pop(flights_mod.RECORD, None)  # offsets per flight of the old frame
        self.forget_precision()
        if any(m.projections for m in self.markers):
            self.triangulate_markers()
        has_refs = (sum(1 for m in self.markers if m.reference.location and m.position is not None) >= 3
                    or sum(1 for c in self.aligned_cameras if c.reference.location) >= 3 or self.scalebars)
        if has_refs:
            self.update_transform(gps_height_by_flight=gps_height_by_flight)  # kept when the fit succeeds
        elif gps_height_by_flight is not None:  # nothing to fit now: the choice kept for the first georeference
            if gps_height_by_flight:
                self.meta[flights_mod.OPTION] = True
            else:
                self.meta.pop(flights_mod.OPTION, None)
        return n

    def optimize_cameras(self, fit_principal_point: bool = False, use_markers: bool = True, marker_weight: int = 4,
                         progress: ProgressCallback | None = None, engine: str = "auto", gnss: str = "auto",
                         rolling_shutter: bool = False, solver: str = "auto",
                         hold_undetermined: bool = True, keep_controls: bool = False) -> float:
        """Global bundle adjustment; with 3 or more control points, or 2 or more control scale
        bars, they are part of it (the block bends to fit them), else ``gnss="auto"`` holds the
        block to the accurate GNSS positions of the photos (fix, float, PPK; ``"off"``: not used);
        an adjustment that bends the block away from those positions is undone (see
        :func:`engine.sfm.optimize_cameras`; ``engine="ppg"``: our own adjustment, with the GNSS
        positions of the photos - ``gnss`` "plain" or "bias" - the rolling shutter and its ``solver``:
        ``"auto"``, ``"native"`` (the core) or ``"scipy"``, the one that ran in the report; ``engine="auto"``, the
        default: the formulation the program chooses, :data:`engine.sfm.OPTIMIZE_AUTO_ENGINE`). Each group of the
        intrinsics of a camera is refined only where the block determines it (``hold_undetermined``, True by
        default: a focal length the block does not determine - nadir photos over flat ground - is held between
        the estimate of the alignment and the one its photos state, each weighed by how well it is known, or
        where the alignment left it when they state none; the tangential terms, a principal
        point asked for and the radial terms whose effect at the corner of the photo the block determines to worse
        than half a pixel stay those of the alignment;
        ``meta["sfm"]["optimize"]["intrinsics"]`` says which groups of which sensors and why; False refines every
        calibration whatever the block determines). ``keep_controls`` (``engine="ppg"``): no control point is set
        aside as a suspect - the word that they are right, where one was left out because it alone samples a
        deformation of the block; the limits of the path and its floor of five control points still hold, and
        COLMAP's adjustment refuses it (``meta["sfm"]["optimize"]["references"]``). Returns the mean reprojection error
        in pixels; the
        control/check point, scale bar and GNSS report is in ``meta["sfm"]["optimize"]``."""
        from ..engine import sfm

        err = sfm.optimize_cameras(self, fit_principal_point=fit_principal_point, use_markers=use_markers,
                                   marker_weight=marker_weight, progress=as_progress(progress), engine=engine,
                                   gnss=gnss, rolling_shutter=rolling_shutter, solver=solver,
                                   hold_undetermined=hold_undetermined, keep_controls=keep_controls)
        if any(m.projections for m in self.markers) and sfm.resolve_optimize_engine(engine) != "ppg":
            # ours adjusts them with the block
            self.triangulate_markers()
        self.forget_precision()
        return err

    def estimate_precision(self, marker_px: float = 0.5, progress: ProgressCallback | None = None) -> dict:
        """Precision of the cameras, the tie points and the markers from the covariance of the
        adjustment and, when there is a DEM, the raster of its vertical precision (see
        :mod:`engine.precision`). Returns the report (also in ``meta["precision"]``)."""
        from ..engine import precision

        p = as_progress(progress)
        has_dem = self.dem_path is not None and self.dem_path.exists()
        report = precision.estimate_precision(self, marker_px=marker_px, progress=p.sub(0, 0.85 if has_dem else 1.0))
        if has_dem:
            precision.dem_precision(self, progress=p.sub(0.85, 0.15))
        return report

    def forget_precision(self) -> None:
        """Drop the precision estimated for an earlier alignment or georeference."""
        self.meta.pop("precision", None)
        self.products.pop("dem_precision", None)
        for c in self.cameras:
            c.meta.pop("precision", None)

    def reset_alignment(self) -> None:
        self.meta["alignment_id"] = uuid.uuid4().hex
        self.transform = geometry.identity()
        self.meta.pop("levelled", None)
        self.meta.pop("gps_flights", None)  # the offsets per flight of the frame dropped (markers.flights.RECORD)
        for c in self.cameras:
            c.transform = None
        for m in self.markers:
            m.position = None
        self._tie_points = None
        for k in ("tie_points", "reconstruction"):
            self.products.pop(k, None)

    def clean_tie_points(self, max_reprojection_error: float | None = None, min_image_count: int | None = None,
                         max_reconstruction_uncertainty: float | None = None,
                         max_projection_accuracy: float | None = None, optimize: bool = False,
                         progress: ProgressCallback | None = None) -> dict:
        """Gradual selection of the tie points, as in Metashape: remove the points whose mean
        reprojection error (px) or reconstruction uncertainty is above the threshold, that fewer
        photos than ``min_image_count`` see, or measured on keypoints larger than
        ``max_projection_accuracy`` (px); ``optimize`` runs :meth:`optimize_cameras` afterwards.
        Criteria left ``None`` are not used. Returns the counts per criterion, the points
        removed and left and the reprojection error before and after (see
        :mod:`engine.tiepoints`)."""
        from ..engine import tiepoints

        progress = as_progress(progress)
        progress(0.0, "Measuring the tie points")
        sel = tiepoints.select_tie_points(self, max_reprojection_error=max_reprojection_error,
                                          min_image_count=min_image_count,
                                          max_reconstruction_uncertainty=max_reconstruction_uncertainty,
                                          max_projection_accuracy=max_projection_accuracy)
        out = tiepoints.remove_tie_points(self, sel["ids"], optimize=optimize, progress=progress.sub(0.1, 0.9))
        out.update({"selected": sel["selected"], "by_criterion": sel["by_criterion"], "total": sel["total"]})
        return out

    # ---------------------------------------------------------------- markers
    def detect_markers(self, target_type: str = "aruco_4x4_50", cameras: Iterable[Camera] | None = None,
                       progress: ProgressCallback | None = None, min_photos: int | None = None) -> list[Marker]:
        """Detect coded targets in the photos and create/update markers (``min_photos``: see
        :func:`..markers.targets.detect_in_chunk`; circular targets seen in one photo only are left out)."""
        from ..markers import targets

        return targets.detect_in_chunk(self, target_type=target_type, cameras=cameras,
                                       progress=as_progress(progress), min_photos=min_photos)

    def add_marker(self, label: str, position: np.ndarray | None = None, reference: Iterable[float] | None = None) -> Marker:
        m = Marker(key=self._next_key(self.markers), label=label,
                   position=None if position is None else np.asarray(position, float))
        if reference is not None:
            m.reference = Reference(location=list(map(float, reference)))
        self.markers.append(m)
        return m

    def add_marker_projection(self, marker: Marker, camera: Camera, x: float, y: float, pinned: bool = True) -> None:
        marker.projections[camera.key] = Projection(float(x), float(y), pinned)

    def triangulate_markers(self, min_views: int = 2) -> None:
        """Compute marker positions (internal frame) from their projections."""
        from ..markers import gcp

        gcp.triangulate_markers(self, min_views=min_views)

    def add_scalebar(self, marker_a, marker_b, distance: float, accuracy: float = 0.001,
                     checkpoint: bool = False, label: str | None = None) -> ScaleBar:
        """A scale bar: the known ``distance`` (metres) between two markers (objects, labels,
        keys or target codes). A control bar scales the chunk at :meth:`update_transform`, a
        check bar (``checkpoint``) only measures the error. The same pair again changes the bar."""
        from ..markers.gcp import resolve_marker

        a, b = resolve_marker(self, marker_a), resolve_marker(self, marker_b)
        if a.key == b.key:
            raise ValueError("a scale bar needs two different markers")
        if not distance or float(distance) <= 0:
            raise ValueError("the distance of a scale bar must be positive")
        for sb in self.scalebars:
            if {sb.marker_a, sb.marker_b} == {a.key, b.key}:
                sb.distance, sb.accuracy, sb.checkpoint = float(distance), float(accuracy), bool(checkpoint)
                if label:
                    sb.label = label
                return sb
        sb = ScaleBar(key=self._next_key(self.scalebars), label=label or f"{a.label}_{b.label}",
                      marker_a=a.key, marker_b=b.key, distance=float(distance), accuracy=float(accuracy),
                      checkpoint=bool(checkpoint))
        self.scalebars.append(sb)
        return sb

    def remove_markers(self, markers) -> None:
        """Remove markers (objects, keys or labels) and the scale bars that end at them."""
        keys = {self._marker_ref(m).key for m in markers}
        self.markers = [m for m in self.markers if m.key not in keys]
        self.scalebars = [sb for sb in self.scalebars if sb.marker_a not in keys and sb.marker_b not in keys]
        table = self.meta.get("marker_excluded") or {}
        for k in keys:
            table.pop(str(k), None)

    def merge_markers(self, markers, label: str | None = None) -> Marker:
        """Markers that are the same point made one (a coded target and the GCP placed by hand on
        it): the first keeps its key; it takes the measurements of all (in a photo measured in
        several, the one placed by hand first), the first reference found and the photos where
        any was not to be estimated; scale bars ending at the others end at it, the others go."""
        ms = [self._marker_ref(m) for m in markers]
        ms = [m for i, m in enumerate(ms) if all(m.key != o.key for o in ms[:i])]
        if len(ms) < 2:
            raise ValueError("two markers or more are merged")
        keep, others = ms[0], ms[1:]
        for m in others:
            for cam_key, proj in m.projections.items():
                old = keep.projections.get(cam_key)
                rank = {True: 0, False: 1, None: 2}
                if old is None or rank[proj.pinned] < rank[old.pinned]:
                    keep.projections[cam_key] = proj
            if not keep.reference.location and m.reference.location:
                keep.reference = m.reference
            if keep.code is None and m.code is not None:
                keep.code, keep.target_type = m.code, m.target_type
        table = self.meta.get("marker_excluded") or {}
        excluded = set(table.get(str(keep.key), []))
        for m in others:
            excluded |= set(table.pop(str(m.key), []))
        excluded -= set(keep.projections)
        if excluded:
            self.meta.setdefault("marker_excluded", {})[str(keep.key)] = sorted(excluded)
        gone = {m.key for m in others}
        for sb in self.scalebars:
            sb.marker_a = keep.key if sb.marker_a in gone else sb.marker_a
            sb.marker_b = keep.key if sb.marker_b in gone else sb.marker_b
        self.scalebars = [sb for sb in self.scalebars if sb.marker_a != sb.marker_b]
        self.markers = [m for m in self.markers if m.key not in gone]
        if label:
            keep.label = label
        if any(p.measured for p in keep.projections.values()):
            self.triangulate_markers()
        return keep

    def _marker_ref(self, ref) -> Marker:
        """A marker from itself, its key (an int) or its label."""
        if isinstance(ref, Marker):
            return ref
        if isinstance(ref, (int, np.integer)):
            return self.marker_by_key(int(ref))
        from ..markers.gcp import resolve_marker

        return resolve_marker(self, ref)

    def marker_by_key(self, key: int) -> Marker:
        """The marker with this key (:meth:`marker` also takes labels and target codes, and a
        code can be another marker's key)."""
        for m in self.markers:
            if m.key == key:
                return m
        raise KeyError(key)

    def scalebar(self, label_or_key) -> ScaleBar:
        for sb in self.scalebars:
            if sb.key == label_or_key or sb.label == label_or_key:
                return sb
        raise KeyError(label_or_key)

    def remove_scalebar(self, label_or_key) -> None:
        sb = self.scalebar(label_or_key)
        self.scalebars = [s for s in self.scalebars if s is not sb]

    def import_scalebars(self, path: str | os.PathLike, accuracy: float = 0.001, delimiter: str | None = None) -> dict:
        """Scale bars from a CSV/TXT file: ``marker_a, marker_b, distance[, accuracy[, check]]``
        (markers by label or target code, metres; a header line is skipped), e.g. the file
        written with a printable scale bar. Returns ``{"bars", "missing"}``."""
        from ..markers import gcp

        return gcp.import_scalebars(self, path, accuracy=accuracy, delimiter=delimiter)

    # -------------------------------------------------------------- reference
    def import_reference(self, path: str | os.PathLike, crs: str | None = None, delimiter: str | None = None,
                         columns: str = "nxyz", skip_rows: int = 0, create_markers: bool = True,
                         imported: list | None = None) -> int:
        """Import marker coordinates from a CSV/TXT file. ``columns`` uses
        ``n`` = label, ``x``/``y``/``z`` = coordinates, ``a`` = accuracy, ``-`` = skip
        (see :func:`..markers.gcp.import_reference`; ``imported`` gets the labels of the markers given coordinates)."""
        from ..markers import gcp

        return gcp.import_reference(self, path, crs=crs, delimiter=delimiter, columns=columns,
                                    skip_rows=skip_rows, create_markers=create_markers, imported=imported)

    def export_reference(self, path: str | os.PathLike) -> Path:
        from ..markers import gcp

        return gcp.export_reference(self, path)

    def update_transform(self, use_cameras: bool | None = None, gps_height_by_flight: bool | None = None) -> dict:
        """Georeference (or scale) the chunk from markers, scale bars and camera
        references. With scale bars and no control points the chunk stays in local coordinates
        (an object, a trench) unless the GPS of the photos covers a much larger area than its
        accuracy; ``use_cameras`` forces the choice. ``gps_height_by_flight``: one vertical offset
        per flight of the photos estimated with the fit on their GPS (a drone that starts its
        altitude again with every battery); None keeps the choice of the chunk
        (``meta["gps_height_by_flight"]``, off by default), True or False sets it (see
        :mod:`markers.flights`). Returns an accuracy report (see
        :func:`markers.gcp.update_transform`; the errors per flight in ``report["gps_flights"]``).
        The free drawings follow the new transform (:func:`core.free_drawings.follow`; not after a
        new alignment)."""
        from ..markers import gcp
        from . import free_drawings

        self.forget_precision()
        report = gcp.update_transform(self, use_cameras=use_cameras, gps_height_by_flight=gps_height_by_flight)
        free_drawings.follow(self)
        return report

    def orient(self, M=None, **kw) -> dict:
        """The local system of the chunk oriented by three points, a plane or a given motion ``M``, kept by three
        orientation markers (see :func:`engine.orient.orient`). Since 1.7.2."""
        from ..engine import orient

        return orient.orient(self, M=M, **kw)

    def reference_errors(self) -> list[dict]:
        from ..markers import gcp

        return gcp.marker_errors(self)

    # ------------------------------------------------------------ dense & mesh
    def build_depth_maps(self, quality: str = "medium", filter_mode: str = "moderate", backend: str = "auto",
                         progress: ProgressCallback | None = None, skip_unreadable: bool = False,
                         gpu: str | None = None, *, engine: str | None = None) -> None:
        """Depth maps of the aligned photos; photos that cannot be read (e.g. kept online only
        by Dropbox) stop the step unless ``skip_unreadable``. ``gpu``: the PatchMatch kernel on
        the GPU (``auto``, ``off``, an adapter; None: ``PPG_GPU``). ``engine``: as in
        :meth:`match_photos`."""
        from ..engine import dense, switch

        choice = switch.resolve("build_depth_maps", engine)
        switch.classic_only("build_depth_maps", choice)
        dense.build_depth_maps(self, quality=quality, filter_mode=filter_mode, backend=backend,
                               progress=as_progress(progress), skip_unreadable=skip_unreadable, gpu=gpu)
        switch.record(self, "build_depth_maps", choice)

    def build_point_cloud(self, point_colors: bool = True, progress: ProgressCallback | None = None,
                          gpu: str | None = None) -> PointCloud:
        from ..engine import dense

        return dense.build_point_cloud(self, point_colors=point_colors, progress=as_progress(progress), gpu=gpu)

    def crop_point_cloud(self, zmin: float | None = None, zmax: float | None = None, radius: float | None = None,
                         center=(0.0, 0.0), bounds=None, region=None) -> "PointCloud":
        """Keep only the dense points inside the given limits (world coordinates): a height
        range, a cylinder around ``center`` (the turntable axis), ``bounds`` (xmin, ymin,
        xmax, ymax) or a polygon ``region`` (see :func:`engine.crop.as_polygon`). Returns and
        stores the cropped cloud."""
        pc = self.point_cloud
        if pc is None:
            raise RuntimeError("build the dense cloud first")
        world = self.to_world(pc.xyz)
        keep = np.ones(len(pc), bool)
        if region is not None:
            from ..engine.crop import inside_xy

            keep &= inside_xy(region, world[:, 0], world[:, 1])
        if zmin is not None:
            keep &= world[:, 2] >= zmin
        if zmax is not None:
            keep &= world[:, 2] <= zmax
        if radius is not None:
            keep &= np.hypot(world[:, 0] - center[0], world[:, 1] - center[1]) <= radius
        if bounds is not None:
            x0, y0, x1, y1 = bounds
            keep &= (world[:, 0] >= x0) & (world[:, 0] <= x1) & (world[:, 1] >= y0) & (world[:, 1] <= y1)
        if keep.sum() < 100:
            raise RuntimeError(f"only {int(keep.sum())} points would remain inside the crop")
        self.point_cloud = pc.subset(keep)  # the model stays: crop it too (crop_model) or build it again
        return self.point_cloud

    # ------------------------------------------------------------ cleaning
    def compute_confidence(self, target: str = "point_cloud", tol: float = 0.01,
                           progress: ProgressCallback | None = None) -> dict:
        """Confidence (depth maps agreeing on each point) of the dense cloud (``target=
        "point_cloud"``) or of the vertices of the model (``"model"``), stored in their files."""
        from ..engine import confidence

        fn = confidence.compute_model_confidence if target == "model" else confidence.compute_point_confidence
        return fn(self, tol=tol, progress=as_progress(progress))

    def clean_point_cloud(self, progress: ProgressCallback | None = None, **filters) -> dict:
        """Remove noise from the dense cloud: ``min_confidence``, ``remove_classes``,
        ``statistical=(neighbours, std_ratio)``, ``sparse=(radius, min_neighbours)``,
        ``groups=(distance, min_points)``, ``color=((r, g, b), tolerance)`` (see
        :func:`engine.cleaning.point_filters`). Returns the counts."""
        from ..engine import cleaning

        return cleaning.clean_point_cloud(self, progress=as_progress(progress), **filters)

    def clean_model(self, progress: ProgressCallback | None = None, **options) -> dict:
        """Clean the model: ``min_confidence``, ``min_component`` (fraction of the largest piece
        or faces), ``max_edge`` (times the median edge), ``repair``, ``fill_holes`` (radius),
        ``smooth`` (iterations), ``target_faces`` (see :func:`engine.cleaning.clean_model`)."""
        from ..engine import cleaning

        return cleaning.clean_model(self, progress=as_progress(progress), **options)

    def crop_model(self, region, zmin: float | None = None, zmax: float | None = None) -> dict:
        """Keep only the faces of the model inside a polygon (chunk CRS) and height range."""
        from ..engine import crop

        return crop.crop_model(self, region, zmin, zmax)

    def crop_dem(self, region) -> Path:
        """Crop the DEM to a polygon (no data outside it)."""
        from ..engine import crop

        return crop.crop_raster_product(self, "dem", region)

    def crop_orthomosaic(self, region) -> Path:
        """Crop the orthomosaic to a polygon (transparent outside it)."""
        from ..engine import crop

        return crop.crop_raster_product(self, "orthomosaic", region)

    def build_model(self, source: str = "point_cloud", surface: str = "arbitrary", face_count: int | str = "medium",
                    voxel_size: float | None = None, vertex_colors: bool = True, classes=None,
                    fill_holes: float | None = None, progress: ProgressCallback | None = None):
        """Build a mesh. ``surface='arbitrary'`` (Poisson, true 3D) or ``'height_field'`` (2.5D, for terrain).

        ``source='depth_maps'`` fuses the depth maps of :meth:`build_depth_maps` (TSDF, no
        dense cloud needed); ``voxel_size`` (chunk CRS units, e.g. metres) sets its detail,
        by default twice the size of a depth-map pixel on the surface. ``classes``: only the
        dense points of these classes (e.g. without vegetation and excavation tools).

        ``fill_holes`` (height field; metres): closes the holes of the surface up to this gap
        between measured points. By default nothing is closed; what is closed is interpolated
        and ``meta["model"]`` reports it (``holes_filled``, ``interpolated_area`` in m²)."""
        from ..engine import meshing

        return meshing.build_model(self, source=source, surface=surface, face_count=face_count,
                                   voxel_size=voxel_size, vertex_colors=vertex_colors, classes=classes,
                                   fill_holes=fill_holes, progress=as_progress(progress))

    def build_texture(self, texture_size: int = 0, progress: ProgressCallback | None = None,
                      skip_unreadable: bool = False, mapping: str = "auto",
                      colour_correction: bool | None = None, page_size: int | None = None) -> Path:
        """Texture of the model: ``mapping`` "orthophoto" (adaptive, for terrain seen from the
        air), "generic" (objects) or "auto". Returns the texture image (beside ``model.ply``,
        which gets the texture coordinates); a ``texture_size`` above ``page_size`` (8192) gives
        several pages; 0 (the default) chooses it from the surface of the model and the resolution of the photos.
        ``colour_correction``: see :meth:`calibrate_colours` (None = the one
        measured in the chunk, if any)."""
        from ..engine import texturing

        return texturing.build_texture(self, texture_size=texture_size, progress=as_progress(progress),
                                       skip_unreadable=skip_unreadable, mapping=mapping,
                                       colour_correction=colour_correction,
                                       page_size=page_size or texturing.PAGE_SIZE)

    def build_dem(self, resolution: float | None = None, source: str = "point_cloud", interpolate: bool = True,
                  classes=None, progress: ProgressCallback | None = None, fill_voids: float | None = None,
                  fill_voids_area: float | None = None) -> Path:
        """DEM (GeoTIFF). ``classes``: only the dense points of these classes, e.g. ``[2]`` for a
        terrain model (DTM) without vegetation, people or tools; noise never counts. ``fill_voids`` /
        ``fill_voids_area``: also the voids inside the data up to this width (m) / area (m2) interpolated
        (see :meth:`fill_dem_voids`)."""
        from ..engine import dem

        return dem.build_dem(self, resolution=resolution, source=source, interpolate=interpolate, classes=classes,
                             progress=as_progress(progress), fill_voids=fill_voids, fill_voids_area=fill_voids_area)

    def fill_dem_voids(self, max_width: float | None = 1.0, max_area: float | None = None, keep_version: bool = True,
                       version_name: str | None = None, progress: ProgressCallback | None = None) -> dict:
        """Interpolate the voids of the DEM: the holes enclosed by heights up to ``max_width`` (m) and ``max_area``
        (m2; None = no limit), by a smooth surface from their edges; the ground outside the data
        and larger holes stay empty, the cells filled are marked in the DEM's mask. Not the ``fill_holes`` of the
        mesh. The DEM as it was is kept as a version first (:mod:`engine.dem_voids`)."""
        from ..engine import dem_voids

        return dem_voids.fill_voids(self, max_width, max_area, keep_version, version_name,
                                    progress=as_progress(progress))

    def build_orthomosaic(self, resolution: float | None = None, surface: str = "dem", blending: str = "mosaic",
                          hide_classes=None, progress: ProgressCallback | None = None,
                          skip_unreadable: bool = False, workers: int | None = None,
                          max_angle: float | None = None, blend_sigma: float = 8.0,
                          colour_correction: bool | None = None, ghosting: bool = False,
                          fill_holes: bool = False, texture: bool | None = None,
                          supersample: int | None = None, tone_sigma: float = 128.0) -> Path:
        """Orthomosaic (GeoTIFF RGBA), made tile by tile (any size). ``hide_classes``: where the
        visible surface belongs to these classes of the dense cloud the orthomosaic is
        transparent. Photos that cannot be read stop the step unless ``skip_unreadable``.
        ``workers``: tiles made at once (default: the cores but two). ``max_angle``: cells seen
        only from further than this from the vertical (degrees) stay transparent (None: 75 for a flight that
        looks down, else 70, :func:`engine.ortho.default_max_angle`). ``blending``:
        ``mosaic`` (seamless), ``disabled`` or ``average``; ``tone_sigma``: in the mosaic, the tone of the
        photos levelled over that many cells (0 = off, see :data:`engine.ortho.TONE_SIGMA`);
        ``colour_correction``: gains of the
        photos and vignetting (None = the one measured in the chunk, see :meth:`calibrate_colours`);
        ``ghosting``: people and vehicles seen by a few photos left out; ``fill_holes``: small holes
        no photo sees filled from their edges. ``texture``: from the texture of the model instead of the photos
        (None: when the chunk has no aligned photo - an imported or merged model; ``supersample`` rays per cell
        side there), see :mod:`engine.texture_ortho`."""
        from ..engine import ortho

        return ortho.build_orthomosaic(self, resolution=resolution, surface=surface, blending=blending,
                                       hide_classes=hide_classes, progress=as_progress(progress),
                                       skip_unreadable=skip_unreadable, workers=workers, max_angle=max_angle,
                                       blend_sigma=blend_sigma, colour_correction=colour_correction,
                                       ghosting=ghosting, fill_holes=fill_holes, texture=texture,
                                       supersample=supersample, tone_sigma=tone_sigma)

    def provenance(self, product: str, path: str | os.PathLike | None = None, operator: str | None = None) -> dict:
        """How ``product`` was made, as W3C PROV in JSON-LD (:mod:`core.paradata`); ``path``: a copy
        of it (an export) to describe as such."""
        from . import paradata

        return paradata.provenance(self, product, path=path, operator=operator)

    def build_relief(self, method: str = "svf", radius: float | None = None, directions: int = 16,
                     min_size: float | None = None, max_size: float | None = None, scaling: float = 2.0,
                     progress: ProgressCallback | None = None) -> Path:
        """A relief visualisation of the DEM (:mod:`archaeo.relief`: ``svf``, ``openness_pos``,
        ``openness_neg``, ``slrm``, ``msrm``, ``multi_hillshade``): product ``method`` in
        ``<data>/terrain/``, its parameters and the stretch of its values in ``meta["relief"]``."""
        from ..archaeo import relief

        if self.dem_path is None or not self.dem_path.exists():
            raise RuntimeError("build the DEM first")
        out = self.data_dir / "terrain" / f"{method}.tif"
        info = relief.build_relief(self.dem_path, out, method, radius=radius, directions=directions,
                                   min_size=min_size, max_size=max_size, scaling=scaling,
                                   crs=None if crs_mod.is_local(self.crs) else self.crs, progress=as_progress(progress))
        self._set_product(method, out)
        record = {k: v for k, v in info.items() if k != "path"}
        self.meta.setdefault("relief", {})[method] = stamps.inherit_entry(self, record, "dem")  # in the DEM's coordinates
        return out

    @property
    def region(self):
        """The reconstruction region (:class:`engine.region.Region`, world coordinates) or None:
        depth maps, dense cloud and mesh are limited to it."""
        from ..engine.region import get_region

        return get_region(self)

    @region.setter
    def region(self, value) -> None:
        from ..engine.region import Region, set_region

        set_region(self, value if value is None or isinstance(value, Region) else Region.from_dict(value))

    def reset_region(self, source: str = "tie_points", margin: float = 0.05, angle_deg: float = 0.0):
        """The region around the tie points (or the dense cloud), turned by ``angle_deg`` about the
        vertical."""
        from ..engine.region import reset_region

        return reset_region(self, source, margin, angle_deg)

    def region_from_markers(self, a, b, c, thickness: float, extent: str = "region"):
        """A thin box on the plane of three markers (label, key or target code): the axes of the
        plane and its normal towards the photos, ``thickness`` along the normal centred on the
        plane; the extent in the plane from the region there was (``extent="region"``) or from
        the tie points (``"tie_points"``). Stored and returned."""
        from ..engine.region import region_from_markers

        return region_from_markers(self, a, b, c, thickness, extent)

    def build_normal_map(self, source: str = "auto", progress: ProgressCallback | None = None) -> Path:
        """The normal map on the grid of the orthomosaic (same pixels, same coordinates): an RGBA
        GeoTIFF, red east, green north, blue up, from the model (``source="model"``, rays cast
        straight down), the DEM (``"dem"``) or the model when there is one (``"auto"``); the
        product ``normal_map`` of the chunk."""
        from ..engine.normalmap import normal_map_on_grid

        return normal_map_on_grid(self, source, progress=progress)

    def edit_dem(self, polygon, method: str = "plane", value: float | None = None, breaklines=None,
                 keep_version: bool = True, version_name: str | None = None,
                 progress: ProgressCallback | None = None, lines: str = "selection") -> dict:
        """New heights for the DEM inside ``polygon`` from the ground around it: ``method``
        "plane", "constant" (``value``, default the median around), "idw" or "linear";
        ``breaklines`` keep their heights; ``lines="drawn"``: also the break lines drawn on the plan
        that reach the area. The DEM as it was is kept as a version first (:mod:`engine.dem_edit`)."""
        from ..engine import dem_edit

        return dem_edit.fill_area(self, polygon, method, value, breaklines, keep_version, version_name,
                                  progress=as_progress(progress), lines=lines)

    def coregister_dem(self, reference, stable=None, exclude=None, tilt: bool = True, max_iter: int = 10,
                       method: str = "auto", name: str | None = None, search: float | None = None,
                       progress: ProgressCallback | None = None) -> dict:
        """The DEM moved onto the DEM of ``reference`` - another chunk, ``(chunk, version id)`` or a
        file - over the ground that did not change (:mod:`archaeo.coreg`: horizontal shift, vertical
        bias and, with ``tilt``, a plane; ``exclude``: the areas dug in between, ``stable``: where the
        ground may be stable; ``search``: metres of the initial search for large shifts, 0 = none, None =
        from the DEMs). The result becomes the active DEM, the DEM as it was stays among the versions; the
        measures in ``meta["dem"]["coregistration"]``."""
        from ..archaeo import coreg

        return coreg.coregister_chunk(self, reference, stable=stable, exclude=exclude, tilt=tilt, max_iter=max_iter,
                                      method=method, name=name, search=search, progress=as_progress(progress))

    def calibrate_colours(self, vignetting: bool = True, samples: int = 20000,
                          progress: ProgressCallback | None = None) -> dict:
        """Measure the exposure gain of every photo and the vignetting of every lens on points of
        the surface seen by several photos (:mod:`engine.colour`); the orthomosaic and the
        texture use them from now on. Returns the gains, the falloff and the scatter before/after;
        ``applied`` is False (and the gains empty) when the calibration does not lower the scatter."""
        from ..engine import colour

        return colour.estimate(self, samples=samples, vignetting=vignetting, progress=as_progress(progress))

    def add_ortho_patch(self, polygon, photos, mode: str = "assign", surface: str = "dem",
                        frame: str | None = None) -> dict:
        """A patch of the orthomosaic: inside ``polygon`` (chunk CRS) the colours come only from
        ``photos`` (labels), or from every photo but them with ``mode="exclude"`` - trees,
        vehicles or seamlines the automatic choice renders badly. Applied by
        :meth:`update_orthomosaic` and by every later build (see :mod:`..engine.patches`).
        ``frame``: the id of an elevation or section, ``polygon`` in its (u, v) metres, applied by
        :meth:`update_elevation`."""
        from ..engine import patches

        return patches.add_patch(self, polygon, photos, mode, surface, frame=frame)

    def remove_ortho_patch(self, patch_id: str, frame: str | None = None) -> None:
        from ..engine import patches

        patches.remove_patch(self, patch_id, frame=frame)

    @property
    def ortho_patches(self) -> list[dict]:
        from ..engine import patches

        return patches.patches(self)

    def elevation_patches(self, frame: str) -> list[dict]:
        """The patches of the elevation (or section) ``frame`` (its id)."""
        from ..engine import patches

        return patches.patches(self, frame=frame)

    def update_orthomosaic(self, progress: ProgressCallback | None = None, skip_unreadable: bool = False,
                           workers: int | None = None) -> Path:
        """Redraw only the cells of the patches added, changed or removed since the orthomosaic
        was written (an orthomosaic of another program is copied into the chunk first)."""
        from ..engine import patches

        return patches.update_orthomosaic(self, progress=as_progress(progress), workers=workers,
                                          skip_unreadable=skip_unreadable)

    def update_elevation(self, frame: str, progress: ProgressCallback | None = None, workers: int | None = None,
                         skip_unreadable: bool = False) -> Path:
        """Redraw only the cells of the patches of the elevation (or section) ``frame`` added, changed or removed
        since its orthophoto was written."""
        from ..engine import patches

        return patches.update_elevation(self, frame, progress=as_progress(progress), workers=workers,
                                        skip_unreadable=skip_unreadable)

    def patch_texture(self, photos, polygon=None, faces=None, mode: str = "assign",
                      progress: ProgressCallback | None = None) -> dict:
        """Colour again from ``photos`` the faces of the textured model inside ``polygon`` (seen
        from above) or the faces ``faces`` (indices, e.g. chosen in the 3D view)."""
        from ..engine import patches

        return patches.retexture(self, photos, faces=faces, polygon=polygon, mode=mode,
                                 progress=as_progress(progress))

    # ---------------------------------------------------------------- export
    def export_point_cloud(self, path: str | os.PathLike, source: str = "point_cloud", classes=None, region=None,
                           zmin: float | None = None, zmax: float | None = None) -> Path:
        """Write the cloud in world coordinates (LAS keeps the classes and the confidence; a name
        ending in ``.copc.laz`` writes a Cloud Optimized Point Cloud, see :mod:`io.copc`);
        ``classes``: only the points of these classes; ``region`` (a polygon in the chunk CRS)
        and ``zmin``/``zmax``: only the points inside."""
        pc = self.point_cloud if source == "point_cloud" else self.tie_points
        if pc is None:
            raise RuntimeError(f"no {source} in chunk {self.label}")
        if classes is not None:
            keep = pc.class_mask(classes)
            if not keep.any():
                raise ValueError("no point of the chosen classes")
            pc = pc.subset(keep)
        if region is not None or zmin is not None or zmax is not None:
            from ..engine.crop import points_inside

            keep = points_inside(self, pc.xyz, region, zmin, zmax)
            if not keep.any():
                raise ValueError("no point lies inside the region")
            pc = pc.subset(keep)
        if str(path).lower().endswith(".copc.laz"):
            from ..io.copc import write_copc

            world = pc.transformed(self.transform)
            return write_copc(path, world.xyz, world.rgb, world.classification, world.confidence,
                              crs_wkt=crs_mod.wkt(self.crs))
        return pc.transformed(self.transform).save(path, crs_wkt=crs_mod.wkt(self.crs))

    def import_model(self, path: str | os.PathLike, frame: str = "world", offset=None, scale: float = 1.0,
                     up: str = "auto", crs: str | None = None, keep: bool = True, name: str | None = None,
                     progress: ProgressCallback | None = None) -> dict:
        """A mesh of another program (OBJ, PLY, GLB/glTF, STL, ...) as the model of the chunk, with
        its colours and texture; the current model kept as a version (``keep``). See
        :func:`io.mesh_import.import_model` for the coordinates (``frame``, ``offset``, ``scale``,
        ``up``, ``crs``)."""
        from ..io.mesh_import import import_model

        return import_model(self, path, frame=frame, offset=offset, scale=scale, up=up, crs=crs, keep=keep,
                            name=name, progress=as_progress(progress))

    def cut_model(self, point, normal, keep: str = "above", thickness: float | None = None,
                  step: float | None = None, count: int | None = None, out: str | os.PathLike | None = None,
                  as_version: bool = True, name: str | None = None, cap: bool = True,
                  progress: ProgressCallback | None = None) -> dict:
        """Cut the model with the plane through ``point`` with ``normal`` (world coordinates): one side
        (``keep`` "above"/"below"), a slice of ``thickness`` ("slab") as the new model or to the file
        ``out``; both sides ("both") or slices every ``step`` ("series") to files; ``cap``: closed
        solids closed on the plane. See :func:`engine.mesh_cut.cut_model`."""
        from ..engine.mesh_cut import cut_model

        return cut_model(self, point, normal, keep=keep, thickness=thickness, step=step, count=count, out=out,
                         as_version=as_version, name=name, cap=cap, progress=as_progress(progress))

    def export_model(self, path: str | os.PathLike, region=None, zmin: float | None = None,
                     zmax: float | None = None, groups: str = "none", labels=None,
                     max_texture: int | None = None) -> Path:
        """The model in world coordinates (OBJ with the texture when built, PLY with colours and
        confidence, GLB with the texture around its centre, see :func:`io.web.export_glb`);
        ``region``/``zmin``/``zmax``: only the faces inside (not for GLB). OBJ: ``groups`` "none",
        "source" (the groups kept with the model: source chunks of a merged model, objects of an
        imported OBJ), "component" (connected pieces), or ``labels`` (a label per face); ``max_texture``:
        pages reduced to this side (pixels) in the copies. See :func:`io.exports.export_mesh`."""
        if str(path).lower().endswith(".glb"):
            if region is not None or zmin is not None or zmax is not None:
                raise ValueError("GLB: export the whole model (crop it in the project first)")
            from ..io.web import export_glb

            return export_glb(self, path)
        from ..io import exports

        return exports.export_model(self, path, region=region, zmin=zmin, zmax=zmax, groups=groups, labels=labels,
                                    max_texture=max_texture)

    def export_3dtiles(self, folder: str | os.PathLike, max_faces: int = 150_000,
                       progress: ProgressCallback | None = None, *, origin=None,
                       texture_size: int | None = None, texel: float | None = None) -> Path:
        """The model as Cesium 3D Tiles (``folder/tileset.json``, see :func:`io.web.export_3dtiles`)."""
        from ..io.web import export_3dtiles

        return export_3dtiles(self, folder, max_faces=max_faces, progress=as_progress(progress), origin=origin,
                              texture_size=texture_size, texel=texel)

    def export_i3s(self, path: str | os.PathLike, mode: str = "global", max_faces: int = 20_000,
                   texture_size: int = 2048, progress: ProgressCallback | None = None) -> Path:
        """The model as an I3S scene layer package (``.slpk``, Integrated Mesh, version 1.7) for
        ArcGIS, CesiumJS and loaders.gl (see :func:`io.i3s.export_slpk`; ``mode`` "global" in WGS84
        or "local" in the projected CRS of the chunk)."""
        from ..io.i3s import export_slpk

        return export_slpk(self, path, max_faces=max_faces, texture_size=texture_size, mode=mode,
                           progress=as_progress(progress))

    def export_cameras(self, path: str | os.PathLike, fmt: str = "colmap") -> Path:
        from ..io import exports

        return exports.export_cameras(self, path, fmt=fmt)

    def export_dem(self, path: str | os.PathLike, region=None, cog: str | None = None) -> Path:
        """The DEM (GeoTIFF); ``region``: only the window of the polygon, no data outside it;
        ``cog``: a Cloud Optimized GeoTIFF with this compression (zstd, deflate, lzw). A DEM with interpolated
        heights gets its mask beside it, ``<name>_interpolata.tif`` (1 between points, 2 voids filled)."""
        out = self._export_dem_file(path, region, cog)
        if Path(out).suffix.lower() in (".tif", ".tiff"):
            from ..engine.dem_voids import export_mask

            export_mask(self, out, region)
        return out

    def _export_dem_file(self, path, region, cog) -> Path:
        if cog:
            return self._export_cog("dem", path, region, cog)
        if region is not None:
            from ..engine.crop import crop_raster

            if self.dem_path is None:
                raise RuntimeError("no DEM in chunk")
            return crop_raster(self.dem_path, path, region)
        from ..io import exports

        return exports.copy_raster(self.dem_path, path)

    def export_orthomosaic(self, path: str | os.PathLike, region=None, cog: str | None = None,
                           quality: int = 85) -> Path:
        """The orthomosaic (GeoTIFF); ``region``: only the polygon, transparent outside it;
        ``cog``: a Cloud Optimized GeoTIFF with this compression (jpeg, webp, zstd, ...)."""
        if cog:
            return self._export_cog("orthomosaic", path, region, cog, quality)
        if region is not None:
            from ..engine.crop import crop_raster

            if self.orthomosaic_path is None:
                raise RuntimeError("no orthomosaic in chunk")
            return crop_raster(self.orthomosaic_path, path, region)
        from ..io import exports

        return exports.copy_raster(self.orthomosaic_path, path)

    def _export_cog(self, product: str, path, region, compression: str, quality: int = 85) -> Path:
        import tempfile

        from ..io.web import export_cog

        src = self.dem_path if product == "dem" else self.orthomosaic_path
        if src is None:
            raise RuntimeError(f"no {product} in chunk")
        if region is None:
            return export_cog(src, path, compression, quality)
        from ..engine.crop import crop_raster

        with tempfile.TemporaryDirectory(dir=self.data_dir) as tmp:
            cut = crop_raster(src, Path(tmp) / "cut.tif", region)
            return export_cog(cut, path, compression, quality)

    def generate_report(self, path: str | os.PathLike, language: str | None = "en",
                        progress: ProgressCallback | None = None, **options) -> Path:
        """The processing report as an HTML page (``language``: ``en``, ``it``, None for the
        language of the interface or of the system); ``options``: those of :func:`io.report.generate_report`
        (``plates=True`` adds the plates of the project)."""
        from ..io import report

        return report.generate_report(self, path, language=language, progress=progress, **options)

    def generate_pdf_report(self, path: str | os.PathLike, language: str | None = None,
                            progress: ProgressCallback | None = None, **options) -> Path:
        """The processing report of this chunk as a printable PDF (:func:`io.pdf_report.generate_pdf_report`:
        ``title``, ``description``, ``index_palette``, ``thermal_palette``, ``plates``)."""
        from ..io.pdf_report import generate_pdf_report

        return generate_pdf_report(self, path, language=language, progress=progress, **options)

    def export_tables(self, path: str | os.PathLike, language: str | None = None,
                      progress: ProgressCallback | None = None) -> Path:
        """Every table of the chunk in one Excel workbook, a sheet each (:func:`io.tables.project_tables`)."""
        from ..io.tables import export_tables

        return export_tables(self, path, language=language, progress=progress)

    # ----------------------------------------------------------- serialisation
    def _base_dir(self) -> Path | None:
        doc = self.document
        return None if doc is None or doc.path is None else doc.path.parent

    def to_dict(self, inside_only: bool = False) -> dict:
        """The chunk as the project file stores it. The photo paths are relative to the folder of the project file
        when on its volume (:func:`.paths.portable`), each with its absolute path beside it (``path_abs``,
        ``raw_path_abs``, ``image_root_abs``: read when the relative one does not lead to the file);
        ``inside_only``: relative only inside that folder. The disk is looked at once per folder of photos."""
        base = self._base_dir()
        rel = self._stored_relative
        folders = paths_mod.Folders()
        top = {}
        cams = []
        for c in self.cameras:
            d = c.to_dict()
            d["path"] = _portable(c.path, base, rel, inside_only, folders)
            if d["path"] != c.path:
                d["path_abs"] = c.path
            source = (d.get("meta") or {}).get("raw")
            if isinstance(source, dict) and source.get("path"):  # the raw of a developed photo, beside the project
                stored = _portable(source["path"], base, rel, inside_only, folders)
                d["meta"] = {**d["meta"], "raw": {**source, "path": stored}}
                if stored != source["path"]:
                    d["raw_path_abs"] = source["path"]
            cams.append(d)
        meta = dict(self.meta)
        if "sfm" in meta and meta["sfm"].get("image_root"):
            root = meta["sfm"]["image_root"]
            stored = _portable_folder(root, base, rel, inside_only, folders)
            meta["sfm"] = {**meta["sfm"], "image_root": stored}
            if stored != root:
                top["image_root_abs"] = root
        return {
            "key": self.key, "label": self.label, "enabled": self.enabled, "crs": self.crs,
            "transform": np.asarray(self.transform).tolist(),
            "sensors": [s.to_dict() for s in self.sensors.values()],
            "cameras": cams,
            "markers": [m.to_dict() for m in self.markers],
            "scalebars": [s.to_dict() for s in self.scalebars],
            "products": self.products, "meta": meta, **top,
        }

    @classmethod
    def from_dict(cls, d: dict, document: "Document | None" = None) -> "Chunk":
        base = None if document is None or document.path is None else document.path.parent
        base = None if base is None else Path(os.path.realpath(base))
        rel: set[str] = set()
        folders = paths_mod.Folders()
        d = dict(d)
        d["cameras"] = [{**c, "path": _resolve(c["path"], base, rel, c.get("path_abs"), folders)}
                        for c in d.get("cameras", [])]
        for c in d["cameras"]:
            source = (c.get("meta") or {}).get("raw")
            if isinstance(source, dict) and source.get("path"):
                c["meta"] = {**c["meta"], "raw": {**source, "path": _resolve(source["path"], base, rel,
                                                                            c.get("raw_path_abs"), folders)}}
        meta = dict(d.get("meta", {}))
        if "sfm" in meta and meta["sfm"].get("image_root"):
            meta["sfm"] = {**meta["sfm"], "image_root": _resolve(meta["sfm"]["image_root"], base, rel,
                                                                 d.get("image_root_abs"), folders)}
        if isinstance(meta.get("proxies"), list):  # written with "\\" on Windows up to 2.3.5: one form on every system
            meta["proxies"] = [{**e, "file": e["file"].replace("\\", "/")} if isinstance(e, dict)
                               and isinstance(e.get("file"), str) else e for e in meta["proxies"]]
        d["meta"] = meta
        chunk = cls(
            key=d["key"], label=d["label"], document=document, enabled=d.get("enabled", True),
            crs=d.get("crs", crs_mod.LOCAL), transform=np.asarray(d.get("transform", np.eye(4).tolist()), float),
            sensors={s["key"]: Sensor.from_dict(s) for s in d.get("sensors", [])},
            cameras=[Camera.from_dict(c) for c in d.get("cameras", [])],
            markers=[Marker.from_dict(m) for m in d.get("markers", [])],
            scalebars=[ScaleBar.from_dict(s) for s in d.get("scalebars", [])],
            products=d.get("products", {}), meta=d.get("meta", {}),
        )
        chunk._stored_relative = rel
        return chunk


def _portable_folder(path: str, base: Path | None, relative: set | None = None, inside_only: bool = False,
                     folders=None) -> str:
    """The stored form of a folder of photos: as a photo in it would be (:func:`_portable`)."""
    if not path:
        return path
    probe = _portable(os.path.join(path, "_"), base, {os.path.join(p, "_") for p in relative or ()}, inside_only,
                      folders)
    if not probe.endswith("/_"):
        return path
    return probe[:-2] if probe != "./_" else "./"  # the folder of the project itself: "./"


def _portable(path: str, base: Path | None, relative: set | None = None, inside_only: bool = False,
              folders=None) -> str:
    """The stored form of a photo path (:func:`.paths.portable`): relative to the folder of the project file when the
    photo is on its volume. ``relative``: the paths that were stored relative when the project was read."""
    return paths_mod.portable(path, base, was_relative=bool(relative) and path in relative, inside_only=inside_only,
                              cache=folders)


def _resolve(path: str, base: Path | None, relative: set | None = None, path_abs: str | None = None,
             folders=None) -> str:
    """The absolute path of a stored one (:func:`.paths.choose`: the relative one, else ``path_abs`` when only that
    leads to the file); those that were relative join ``relative``."""
    out = paths_mod.choose(path, path_abs, base, folders)
    if relative is not None and paths_mod.is_relative(path) and base is not None:
        relative.add(out)
    return out
