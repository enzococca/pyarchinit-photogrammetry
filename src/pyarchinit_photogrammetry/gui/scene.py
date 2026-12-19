"""Display data for the 3D view, in world coordinates shifted by an offset
(projected coordinates are millions of metres: float32 graphics need a local origin)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .i18n import current, decimal_comma, tr


@dataclass
class SceneData:
    offset: np.ndarray
    points: np.ndarray | None = None  # (N,3) float32
    colors: np.ndarray | None = None  # (N,3) uint8 RGB
    mesh_vertices: np.ndarray | None = None  # (V,3)
    mesh_faces: np.ndarray | None = None  # (F,3)
    mesh_colors: np.ndarray | None = None  # (V,3) uint8 (per vertex) when not textured
    # (V,) opacity 0-1 per vertex when part of the mesh is translucent (reconstructive hypotheses among the proxies);
    # None: all opaque
    mesh_opacity: np.ndarray | None = None
    mesh_uv: np.ndarray | None = None  # (V,2) when textured (vertices unrolled per corner)
    texture: Path | None = None
    cameras: list[np.ndarray] = field(default_factory=list)  # 5x3: centre + 4 frustum corners
    camera_labels: list[str] = field(default_factory=list)
    markers: list[tuple[str, np.ndarray, bool]] = field(default_factory=list)  # label, xyz, is_check
    scalebars: list[tuple[str, np.ndarray, np.ndarray, bool]] = field(default_factory=list)  # text, ends, is_check
    region: np.ndarray | None = None  # (8,3) corners of the reconstruction region (engine.region.Region)
    up: np.ndarray = field(default_factory=lambda: np.array([0.0, 0.0, 1.0]))
    kind: str = "empty"
    point_codes: np.ndarray | None = None  # class code of each displayed point
    class_counts: dict = field(default_factory=dict)  # class code -> points in the whole cloud
    class_labels: dict = field(default_factory=dict)  # names of the project classes (chunk.meta["classes"])
    bin_counts: dict = field(default_factory=dict)  # confidence range (index in BINS) -> points or vertices
    confidence_missing: bool = False  # confidence colours asked for a cloud or model without confidence
    hag_missing: bool = False  # heights above the ground asked for a cloud without ground points
    shown_index: np.ndarray | None = None  # rows of the whole cloud that are displayed
    exaggeration: float = 1.0  # heights shown multiplied by this along ``up`` around ``pivot``
    pivot: np.ndarray | None = None
    # the axes of a new local system previewed (*Orienta il sistema locale*): origin (scene coordinates), (3, 3) rows
    # x y z as directions of the scene, length of the drawn axes; None: nothing previewed
    axes: tuple | None = None
    # free drawings shown (lines, polygons, points of the user's layers): (id, kind, (N, 3) xyz in scene coordinates,
    # colour "#rrggbb", selected); and the feature being drawn with the end of its rubber band ((N, 3) or None)
    free: list = field(default_factory=list)
    drawing: np.ndarray | None = None
    # the last measure taken on the model (*Misura distanza / area / punto* in the 3D view): (kind, (N, 3) xyz in scene
    # coordinates); None: no measure shown
    measure: tuple | None = None
    # other chunks shown with this one (gui.chunk_views.OtherLayer: points or a mesh in scene coordinates, colours) and
    # their opacity (0-1)
    others: list = field(default_factory=list)
    others_opacity: float = 1.0
    notes: list = field(default_factory=list)  # short lines for the log (looks of the hypotheses not shown)
    # the survey under the looks of the hypotheses (view proxies_looks): the chunk's model as a SceneData of its own
    # (textured or coloured, same offset), faded by ``others_opacity``; None: nothing under them
    context: "SceneData | None" = None
    # what the colours by value stand for: ("elevation" | "hag", lowest, highest) in the coordinates of the chunk; None:
    # the colours are no values
    value_range: tuple | None = None

    def to_display(self, pts) -> np.ndarray:
        """Scene coordinates -> the coordinates shown (heights exaggerated)."""
        pts = np.asarray(pts, np.float64)
        if self.exaggeration == 1.0 or self.pivot is None:
            return pts
        up = self.up / np.linalg.norm(self.up)
        return pts + np.multiply.outer(((pts - self.pivot) @ up) * (self.exaggeration - 1.0), up)

    def from_display(self, pts) -> np.ndarray:
        """The coordinates shown -> scene coordinates (the inverse of :meth:`to_display`)."""
        pts = np.asarray(pts, np.float64)
        if self.exaggeration == 1.0 or self.pivot is None:
            return pts
        up = self.up / np.linalg.norm(self.up)
        return pts + np.multiply.outer(((pts - self.pivot) @ up) * (1.0 / self.exaggeration - 1.0), up)

    def _other_coords(self) -> list:
        return [c for c in (ly.coords() for ly in self.others) if c is not None and len(c)]

    @property
    def extent(self) -> float:
        arrs = [a for a in (self.points, self.mesh_vertices) if a is not None and len(a)] + self._other_coords()
        if not arrs and self.cameras:
            arrs.append(np.vstack(self.cameras))
        if not arrs:
            return 1.0
        allp = np.vstack(arrs)
        return float(np.linalg.norm(np.ptp(allp, axis=0))) or 1.0

    @property
    def center(self) -> np.ndarray:
        others = self._other_coords()
        if others:  # the middle of everything shown: before an alignment the chunks may be far apart
            arrs = [a for a in (self.points, self.mesh_vertices) if a is not None and len(a)] + others
            lo = np.min([a.min(axis=0) for a in arrs], axis=0)
            hi = np.max([a.max(axis=0) for a in arrs], axis=0)
            return (lo + hi) / 2.0
        for a in (self.mesh_vertices, self.points):
            if a is not None and len(a):
                return np.median(a, axis=0)
        if self.cameras:
            return np.vstack(self.cameras).mean(0)
        return np.zeros(3)


def follow_files(sd: SceneData, moved) -> None:
    """Every file the scene keeps read from ``moved(path)`` from now on, those of the survey under the looks too: the
    canvas reads the textures again each time it is given the scene."""
    for name, value in list(vars(sd).items()):
        if isinstance(value, Path):
            setattr(sd, name, Path(moved(value)))
        elif isinstance(value, SceneData):
            follow_files(value, moved)


def exaggerated(sd: SceneData, factor: float) -> SceneData:
    """``sd`` with the heights multiplied by ``factor`` around the centre of the scene, along its
    up direction: a vertical exaggeration of what is shown. Points picked on it go back to the
    true coordinates with :meth:`SceneData.from_display`."""
    import dataclasses

    out = dataclasses.replace(sd, exaggeration=float(factor), pivot=np.asarray(sd.center, np.float64))
    if out.exaggeration == 1.0:
        return out

    def shown(a):
        return None if a is None else out.to_display(a).astype(np.float32)

    out.points, out.mesh_vertices, out.region = shown(sd.points), shown(sd.mesh_vertices), shown(sd.region)
    out.cameras = [shown(c) for c in sd.cameras]
    out.markers = [(label, shown(xyz[None])[0], check) for label, xyz, check in sd.markers]
    out.scalebars = [(text, shown(a[None])[0], shown(b[None])[0], check) for text, a, b, check in sd.scalebars]
    if sd.axes is not None:  # the origin where it is shown; the directions as they are
        out.axes = (out.to_display(np.asarray(sd.axes[0], np.float64)[None])[0], sd.axes[1], sd.axes[2])
    out.free = [(fid, kind, out.to_display(xyz), colour, sel) for fid, kind, xyz, colour, sel in sd.free]
    if sd.others:
        from .chunk_views import shown_layer

        out.others = [shown_layer(ly, out.to_display) for ly in sd.others]
    if sd.drawing is not None:
        out.drawing = out.to_display(sd.drawing)
    if sd.context is not None:
        out.context = dataclasses.replace(sd.context, mesh_vertices=shown(sd.context.mesh_vertices))
    return out


def available_views(chunk) -> list[str]:
    out = []
    if chunk is None:
        return out
    if chunk.product_path("tie_points"):
        out.append("tie_points")
    if chunk.product_path("point_cloud"):
        out.append("point_cloud")
    if chunk.product_path("model"):
        out.append("model")
    if chunk.product_path("model_textured"):
        out.append("model_textured")
    if chunk.meta.get("proxies"):
        out.append("proxies")
        from ..io.site_reconstructions import look_of

        if any(look_of(chunk, e) is not None for e in chunk.meta["proxies"] if isinstance(e, dict)):
            out.append("proxies_looks")
    tin = chunk.product_path("tin")
    if tin is not None and tin.exists():
        out.append("tin")
    return out


# colours of the point classes: ASPRS (as in most LAS viewers) and the archaeological 64-71
CLASS_COLORS = {0: (170, 170, 170), 1: (200, 200, 200), 2: (166, 118, 60), 3: (170, 230, 110), 4: (80, 190, 70),
                5: (20, 120, 40), 6: (220, 60, 50), 7: (255, 0, 255), 9: (40, 120, 255), 17: (120, 120, 160),
                18: (255, 120, 255), 64: (230, 140, 40), 65: (190, 160, 110), 66: (120, 40, 160),
                67: (240, 220, 80), 68: (0, 220, 220), 69: (255, 90, 140), 70: (110, 110, 110), 71: (255, 255, 255)}


def class_palette() -> np.ndarray:
    """(256, 3) uint8: a colour for every LAS class code (fixed ones above, the others
    spread around the colour wheel)."""
    import colorsys

    pal = np.zeros((256, 3), np.uint8)
    for code in range(256):
        h = (code * 0.618034) % 1.0
        pal[code] = np.array(colorsys.hsv_to_rgb(h, 0.65, 0.95)) * 255
    for code, rgb in CLASS_COLORS.items():
        pal[code] = rgb
    return pal


def class_name(code: int, labels: dict | None = None) -> str:
    """Name of a class in the language of the interface; ``labels`` (``chunk.meta["classes"]``) names the
    codes of the project."""
    from ..core.pointcloud import ARCHAEO_CLASSES, ASPRS_CLASSES

    names = {0: "Mai classificati", 1: "Non classificati", 2: "Terreno", 3: "Vegetazione bassa",
             4: "Vegetazione media", 5: "Vegetazione alta", 6: "Edificio", 7: "Rumore (basso)", 9: "Acqua",
             17: "Ponte", 18: "Rumore (alto)"}
    if code in names:
        return tr(names[code])
    if code in ARCHAEO_CLASSES:  # "Italiano / English"
        return ARCHAEO_CLASSES[code].split(" / ")[0 if current() == "it" else -1]
    if code in ASPRS_CLASSES:
        return ASPRS_CLASSES[code]
    name = str((labels or {}).get(str(code)) or "")
    return tr("Classe {0}", code) if not name or name == f"Class {code}" else name  # unnamed in a trained model


def elevation_limits(z: np.ndarray) -> tuple[float, float]:
    """The heights at the ends of :func:`elevation_colors`: the 2nd and 98th percentiles."""
    lo, hi = np.percentile(z, [2, 98]) if len(z) else (0.0, 1.0)
    return float(lo), float(hi)


def elevation_colors(z: np.ndarray, limits: tuple[float, float] | None = None) -> np.ndarray:
    """Hypsometric colours (blue-green-yellow-brown-white) for heights, between ``limits`` (default those of ``z``)."""
    lo, hi = limits or elevation_limits(z)
    t = np.clip((z - lo) / max(hi - lo, 1e-9), 0, 1)
    stops = np.array([[30, 90, 200], [40, 170, 120], [230, 220, 90], [150, 100, 50], [250, 250, 250]], float)
    pos = t * (len(stops) - 1)
    i = np.clip(pos.astype(int), 0, len(stops) - 2)
    f = (pos - i)[:, None]
    return (stops[i] * (1 - f) + stops[i + 1] * f).astype(np.uint8)


def hag_limit(h: np.ndarray) -> float:
    """The height at the red end of :func:`hag_colors`."""
    return max(float(np.percentile(h, 98)), 0.5) if len(h) else 1.0


def hag_colors(h: np.ndarray, lim: float | None = None) -> np.ndarray:
    """Height above the ground: blue at the ground, green, yellow, orange, red at the 98th
    percentile (at least half a metre) or at ``lim``; below the ground dark blue."""
    lim = hag_limit(h) if lim is None else lim
    t = np.clip(h / lim, 0, 1)
    stops = np.array([[0.0, 70, 110, 200], [0.08, 60, 170, 110], [0.35, 240, 220, 90], [0.7, 240, 130, 50],
                      [1.0, 200, 30, 40]])
    out = np.stack([np.interp(t, stops[:, 0], stops[:, k]) for k in (1, 2, 3)], -1).astype(np.uint8)
    out[h < -0.05] = (20, 40, 120)
    return out


_HAG: dict = {}  # the heights above the ground of the last dense cloud read (key: its file)


def height_above_ground(chunk, pc):
    """Height of every point of the dense cloud above the ground (class 2), kept until the file
    changes; None without ground points."""
    from ..archaeo.measures import height_above_ground as hag

    path = chunk.product_path("point_cloud")
    try:
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size, tuple(np.asarray(chunk.transform).ravel()))
    except (AttributeError, OSError):
        key = None
    if key is not None and _HAG.get("key") == key:
        return _HAG["hag"]
    try:
        out = hag(chunk.to_world(pc.xyz), np.asarray(pc.classification))
    except ValueError:  # no ground class
        out = None
    _HAG.clear()
    _HAG.update(key=key, hag=out)
    return out


# confidence ranges (engine.confidence.BINS): grey for 0, red for what one map saw, then to blue
CONFIDENCE_COLORS = np.array([(120, 120, 120), (215, 48, 39), (244, 109, 67), (253, 216, 110), (166, 217, 106),
                              (26, 152, 80), (49, 104, 173)], np.uint8)


def confidence_bins(confidence: np.ndarray) -> np.ndarray:
    """Index of the range of :data:`engine.confidence.BINS` of every confidence value."""
    from ..engine.confidence import BINS

    edges = np.array([hi for _lo, hi in BINS])
    return np.searchsorted(edges, np.asarray(confidence, np.int64), side="left").astype(np.uint8)


def confidence_legend() -> list[tuple[int, str]]:
    from ..engine.confidence import BINS, bin_label

    return [(i, bin_label(lo, hi)) for i, (lo, hi) in enumerate(BINS)]


def _proxy_colors() -> np.ndarray:
    from ..archaeo.proxies import PROXY_COLOURS

    return np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in PROXY_COLOURS], np.uint8)


PROXY_COLORS = _proxy_colors()


def _virtual_rgb() -> np.ndarray:
    from ..archaeo.proxies import VIRTUAL_COLOUR

    return np.array([int(VIRTUAL_COLOUR[i:i + 2], 16) for i in (1, 3, 5)], np.uint8)


VIRTUAL_RGB = _virtual_rgb()  # the reconstructive hypotheses among the proxies


def best_view(chunk) -> str:
    v = available_views(chunk)
    for k in ("model_textured", "model", "point_cloud", "tie_points"):
        if k in v:
            return k
    return "cameras"


def _offset(chunk) -> np.ndarray:
    """The local origin of the scene: the middle of the aligned cameras, rounded to the metre; without cameras (a laser
    scan, a model or a cloud of another program) the middle of a few points of the chunk - world coordinates of a
    projected system in float32 would be rounded to decimetres."""
    cams = chunk.aligned_cameras
    if cams:
        c = chunk.to_world(np.array([cam.center for cam in cams]))
        return np.round(np.median(c, axis=0), 0)
    from ..engine.chunks import preview_points

    try:
        internal, _rgb, _what = preview_points(chunk, 2000)
    except (ValueError, OSError):
        return np.zeros(3)
    return np.round(np.median(chunk.to_world(internal), axis=0), 0)


def _textured_model(chunk, max_faces: int) -> bool:
    """True when the model carries texture coordinates, its image exists and it is not too
    large to show whole (reading only the header of model.ply)."""
    from ..io.mesh_ply import PlyMesh

    path, image = chunk.product_path("model"), chunk.product_path("model_textured")
    if path is None or not path.exists() or image is None or not image.exists():
        return False
    try:
        mesh = PlyMesh(path, check=0)
    except (ValueError, OSError, KeyError):
        return False
    shape = mesh.face_dtype["texcoord"].shape if "texcoord" in (mesh.face_dtype.names or ()) else None
    return shape == (6,) and mesh.n_faces <= max_faces


def build_scene(chunk, kind: str | None = None, max_points: int = 400_000, max_faces: int = 600_000,
                frustum_size: float | None = None, color_mode: str = "rgb", hidden_classes=(),
                paths: dict | None = None, hidden_bins=(), highlight: np.ndarray | None = None,
                max_textured_faces: int = 8_000_000) -> SceneData:
    """Collect what the 3D view shows for ``kind`` (tie_points, point_cloud, model,
    model_textured, cameras). Point clouds are coloured by ``color_mode`` ("rgb", "class",
    "elevation", "confidence"), the model by "rgb" or "confidence"; points of ``hidden_classes``
    and points or faces in the confidence ranges ``hidden_bins`` are left out. ``highlight``
    (a mask over the whole dense cloud) shows those points in red, all of them. ``paths``
    shows other files than the active products (``{"point_cloud": ..., "model": ...}``: a
    kept version)."""
    paths = paths or {}
    if chunk is None:
        return SceneData(np.zeros(3))
    kind = kind or best_view(chunk)
    off = _offset(chunk)
    sd = SceneData(off, kind=kind)
    T = chunk.transform
    from ..core import crs as crs_mod

    levelled = (not crs_mod.is_local(chunk.crs)) or chunk.meta.get("levelled") or not np.allclose(T[:3, :3] / chunk.scale,
                                                                                                    np.eye(3))
    sd.up = np.array([0.0, 0.0, 1.0]) if levelled else _up_internal(chunk, T)

    def W(p):
        return (np.asarray(p, float) @ T[:3, :3].T + T[:3, 3] - off).astype(np.float32)

    if kind in ("tie_points", "point_cloud"):
        if kind == "point_cloud" and paths.get("point_cloud"):
            from ..core.pointcloud import PointCloud

            pc = PointCloud.load(paths["point_cloud"])
        else:
            pc = chunk.tie_points if kind == "tie_points" else chunk.point_cloud
        if pc is not None and len(pc):
            codes = getattr(pc, "classification", None)
            codes = np.asarray(codes, np.uint8) if codes is not None and len(codes) == len(pc) else np.zeros(len(pc),
                                                                                                          np.uint8)
            found, counts = np.unique(codes, return_counts=True)
            sd.class_counts = {int(c): int(n) for c, n in zip(found, counts)}
            sd.class_labels = dict(chunk.meta.get("classes", {}))
            conf = getattr(pc, "confidence", None)
            bins = None
            if color_mode == "confidence":
                if conf is not None and len(conf) == len(pc):
                    bins = confidence_bins(conf)
                    sd.bin_counts = {int(b): int(n) for b, n in enumerate(np.bincount(bins)) if n}
                else:
                    sd.confidence_missing = True
            idx = np.arange(len(pc))
            if hidden_classes and color_mode == "class":
                idx = idx[~np.isin(codes, np.asarray(list(hidden_classes), np.uint8))]
            if hidden_bins and bins is not None:
                idx = idx[~np.isin(bins[idx], np.asarray(list(hidden_bins), np.uint8))]
            if len(idx) > max_points:
                idx = np.sort(np.random.default_rng(0).choice(idx, max_points, replace=False))
            marked = None
            if highlight is not None and len(highlight) == len(pc) and highlight.any():
                extra = np.nonzero(highlight)[0]  # every point to highlight is shown (up to max_points)
                if len(extra) > max_points:
                    extra = np.sort(np.random.default_rng(1).choice(extra, max_points, replace=False))
                idx = np.union1d(idx, extra)
                marked = highlight[idx]
            sd.shown_index = idx
            sd.points = W(pc.xyz[idx])
            sd.point_codes = codes[idx]
            rgb = getattr(pc, "rgb", None)
            if color_mode == "class":
                sd.colors = class_palette()[sd.point_codes]
            elif color_mode == "elevation":
                z = sd.points.astype(float) @ sd.up if len(idx) else np.zeros(0)
                sd.colors = elevation_colors(z)
                if len(z):
                    sd.value_range = ("elevation", *(v + float(off @ sd.up) for v in elevation_limits(z)))
            elif color_mode == "hag":
                hag = height_above_ground(chunk, pc)
                if hag is None:
                    sd.hag_missing = True
                    sd.colors = np.full((len(idx), 3), 160, np.uint8)
                else:
                    sd.colors = hag_colors(hag[idx])
                    sd.value_range = ("hag", 0.0, hag_limit(hag[idx]))
            elif color_mode == "confidence" and bins is not None:
                sd.colors = CONFIDENCE_COLORS[bins[idx]]
            else:
                sd.colors = (np.asarray(rgb)[idx].astype(np.uint8) if rgb is not None and len(rgb)
                             else np.full((len(idx), 3), 200, np.uint8))
            if marked is not None:
                sd.colors = np.array(sd.colors, np.uint8)
                sd.colors[marked] = (255, 20, 60)
    elif kind == "model_textured" and chunk.product_path("model_textured") and \
            chunk.product_path("model_textured").suffix.lower() == ".obj":  # a texture of version 0.5 and earlier
        from ..io.exports import _read_textured_obj

        path = chunk.product_path("model_textured")
        verts, faces, uv = _read_textured_obj(path)
        if len(faces) > max_faces:
            keep = np.random.default_rng(0).choice(len(faces), max_faces, replace=False)
            faces = faces[keep]
            uv = None if uv is None else uv[keep]
        if uv is not None:
            sd.mesh_vertices = W(verts[faces].reshape(-1, 3))
            sd.mesh_faces = np.arange(len(faces) * 3).reshape(-1, 3)
            sd.mesh_uv = uv.reshape(-1, 2).astype(np.float32)
            tex = path.parent / "texture.jpg"
            sd.texture = tex if tex.exists() else None
        else:
            sd.mesh_vertices, sd.mesh_faces = W(verts), faces
    elif kind == "model_textured" and chunk.product_path("model_textured") and _textured_model(chunk, max_textured_faces):
        # the texture coordinates are in model.ply: every face with its corners in the image
        sd.mesh_vertices, sd.mesh_faces, sd.mesh_uv, sd.texture = _textured_mesh(chunk, W)
    elif kind == "proxies":
        volumes = _proxy_volumes(chunk, off)
        if volumes is not None:
            sd.mesh_vertices, sd.mesh_faces, sd.mesh_colors, alpha = volumes
            sd.mesh_opacity = alpha if (alpha < 1.0).any() else None
    elif kind == "proxies_looks":  # the hypotheses with their looks, all in one texture atlas (gui.scene_looks)
        from . import scene_looks

        v, f, uv, atlas, sd.notes = scene_looks.looks_scene(chunk, off)
        if len(f) and atlas is not None:
            sd.mesh_vertices, sd.mesh_faces, sd.mesh_uv, sd.texture = v, f, uv, atlas
        elif len(f):  # the atlas could not be written: the volumes in their plain colours, opaque (no looks)
            volumes = _proxy_volumes(chunk, off)
            if volumes is not None:
                sd.mesh_vertices, sd.mesh_faces, sd.mesh_colors, _alpha = volumes
        sd.context = _survey(chunk, off, W, max_faces, max_textured_faces)
    elif kind == "tin":  # the TIN (engine.tin) as a mesh coloured by height
        from ..engine.tin import chunk_tin

        tin = chunk_tin(chunk)
        if tin is not None and tin.n_triangles:
            faces = np.asarray(tin.triangles, np.int64)
            if len(faces) > max_faces:
                faces = faces[np.random.default_rng(0).choice(len(faces), max_faces, replace=False)]
            sd.mesh_vertices = (tin.world_xyz - off).astype(np.float32)
            sd.mesh_faces = faces
            sd.mesh_colors = elevation_colors(np.asarray(tin.z, float))
            sd.value_range = ("elevation", *elevation_limits(np.asarray(tin.z, float)))
    elif kind in ("model", "model_textured"):  # a texture too large to show: the coloured model
        mesh = display_model(chunk, max_faces, paths.get("model"))
        if mesh is not None:
            faces = _capped_faces(mesh, max_faces)
            bins = None
            if color_mode == "confidence" and kind == "model":
                from ..engine.confidence import read_model_confidence

                src = mesh.metadata.get("ppg_source")
                conf = read_model_confidence(src) if src else None
                if conf is not None and len(conf) == len(mesh.vertices):
                    bins = confidence_bins(conf)
                    sd.bin_counts = {int(b): int(n) for b, n in enumerate(np.bincount(bins)) if n}
                    if hidden_bins:
                        faces = faces[~np.isin(bins[faces], np.asarray(list(hidden_bins), np.uint8)).any(axis=1)]
                else:
                    sd.confidence_missing = True
            sd.mesh_vertices, sd.mesh_faces = W(mesh.vertices), faces
            sd.mesh_colors = CONFIDENCE_COLORS[bins] if bins is not None else _vertex_colours(mesh)
    # cameras as small frusta
    cams = chunk.aligned_cameras
    if cams:
        centers = W(np.array([c.center for c in cams]))
        ext = float(np.linalg.norm(np.ptp(centers, axis=0))) if len(cams) > 1 else 1.0
        size = frustum_size or max(ext * 0.03, 1e-3)
        for cam in cams:
            s = chunk.sensor(cam)
            w2, h2 = s.width / 2, s.height / 2
            f = s.focal_px
            corners = np.array([[-w2, -h2, f], [w2, -h2, f], [w2, h2, f], [-w2, h2, f]]) / f * size / chunk.scale
            pts = np.vstack([cam.center, corners @ cam.transform[:3, :3].T + cam.transform[:3, 3]])
            sd.cameras.append(W(pts))
            sd.camera_labels.append(cam.label)
    for m in chunk.markers:
        if m.position is not None:
            sd.markers.append((m.label, W(m.position[None])[0], bool(m.checkpoint)))
    for sb in chunk.scalebars:
        try:
            a, b = chunk.marker_by_key(sb.marker_a), chunk.marker_by_key(sb.marker_b)
        except KeyError:
            continue
        if a.position is not None and b.position is not None:
            ends = W(np.array([a.position, b.position]))
            error = chunk.scale * float(np.linalg.norm(a.position - b.position)) - sb.distance
            text = decimal_comma(f"{sb.distance:.3f} m  ({error * 1000:+.1f} mm)")
            sd.scalebars.append((text, ends[0], ends[1], bool(sb.checkpoint)))
    region = chunk.region
    if region is not None:
        sd.region = W(chunk.to_internal(region.corners()))
    return sd


def _proxy_volumes(chunk, off):
    """``(vertices, faces, colours, opacity per vertex)`` of the volumes of ``chunk.meta["proxies"]`` (world minus
    ``off``): an excavated unit in its :data:`PROXY_COLORS`, a hypothesis in :data:`VIRTUAL_RGB` and translucent
    (the view of the looks, when its atlas cannot be written, takes them opaque);
    None without any volume."""
    import trimesh

    from ..archaeo.proxies import VIRTUAL_OPACITY, file_path, is_virtual

    V, F, C, A, n = [], [], [], [], 0
    for i, entry in enumerate(chunk.meta.get("proxies", [])):
        path = file_path(chunk.data_dir, entry)
        if not path.exists():
            continue
        m = trimesh.load(str(path), process=False, force="mesh")
        virtual = is_virtual(entry)  # a reconstructive hypothesis: the USV colour, translucent
        V.append((np.asarray(m.vertices, float) - off).astype(np.float32))
        F.append(np.asarray(m.faces) + n)
        colour = VIRTUAL_RGB if virtual else PROXY_COLORS[i % len(PROXY_COLORS)]
        C.append(np.repeat(colour[None], len(m.vertices), 0))
        A.append(np.full(len(m.vertices), VIRTUAL_OPACITY if virtual else 1.0, np.float32))
        n += len(m.vertices)
    if not V:
        return None
    return np.vstack(V), np.vstack(F), np.vstack(C), np.concatenate(A)


def _survey(chunk, off, W, max_faces: int, max_textured_faces: int) -> "SceneData | None":
    """The survey under the looks: the chunk's textured model (as the view ``model_textured`` shows it, when
    :func:`_textured_model` allows it), else its coloured model (:func:`display_model`, at most ``max_faces``
    faces), else None. ``W``: internal coordinates -> scene coordinates (minus ``off``)."""
    model = chunk.product_path("model")
    if model is None or not model.exists():
        return None
    image = chunk.product_path("model_textured")
    if image is not None and image.suffix.lower() != ".obj" and _textured_model(chunk, max_textured_faces):
        out = SceneData(off, kind="model_textured")
        out.mesh_vertices, out.mesh_faces, out.mesh_uv, out.texture = _textured_mesh(chunk, W)
        return out
    mesh = display_model(chunk, max_faces)
    if mesh is None or not len(mesh.faces):
        return None
    return SceneData(off, kind="model", mesh_vertices=W(mesh.vertices), mesh_faces=_capped_faces(mesh, max_faces),
                     mesh_colors=_vertex_colours(mesh))


def _textured_mesh(chunk, W):
    """``(vertices, faces, uv, texture)`` of the chunk's textured model (texture coordinates in model.ply): the
    vertices unrolled per corner of every face (scene coordinates through ``W``), the uv float32 into the display
    texture (:func:`..engine.texturing.display_texture`, pages side by side)."""
    from ..engine.texturing import display_texture
    from ..io.mesh_ply import read_mesh

    mesh = read_mesh(chunk.product_path("model"))
    vertices = W(mesh.xyz)[mesh.faces].reshape(-1, 3)
    faces = np.arange(len(mesh.faces) * 3).reshape(-1, 3)
    texture, uv = display_texture(chunk, mesh.texcoords, mesh.texnumber)
    return vertices, faces, uv.reshape(-1, 2).astype(np.float32), texture


def _capped_faces(mesh, max_faces: int) -> np.ndarray:
    """The faces of ``mesh`` (trimesh), at most ``max_faces`` of them (the same random subset every time)."""
    faces = np.asarray(mesh.faces)
    if len(faces) > max_faces:
        faces = faces[np.random.default_rng(0).choice(len(faces), max_faces, replace=False)]
    return faces


def _vertex_colours(mesh) -> np.ndarray | None:
    """The vertex colours of ``mesh`` (trimesh) as (V, 3) uint8; None when it has none or all are the same."""
    vc = getattr(mesh.visual, "vertex_colors", None)
    if vc is not None and len(vc) == len(mesh.vertices) and np.ptp(vc[:, :3]) > 0:
        return np.asarray(vc)[:, :3].astype(np.uint8)
    return None


def display_model(chunk, max_faces: int = 600_000, path=None):
    """The model for the 3D view: a cached coarse copy (``model_preview.ply``, vertex
    clustering) when the model has more than ``max_faces`` faces, made once and refreshed
    when the model changes; the model itself otherwise. ``path``: another mesh file (a
    kept version, with its preview next to it)."""
    import logging

    import trimesh

    other = path is not None
    path = Path(path) if other else chunk.product_path("model")
    if not path or not path.exists():
        return None

    def load(p):
        from ..io.mesh_ply import read_mesh

        m = read_mesh(p)  # vertex colours kept also when the faces carry texture coordinates
        mesh = trimesh.Trimesh(m.xyz, m.faces, vertex_colors=m.colors, process=False)
        mesh.metadata["ppg_source"] = str(p)  # where the vertex confidence of what is shown is read
        return mesh

    preview = path.parent / "model_preview.ply"
    if preview.exists() and preview.stat().st_mtime >= path.stat().st_mtime:
        return load(preview)
    from ..io.mesh_ply import face_count, make_preview

    n = face_count(path)
    if n is not None and n > max_faces:
        try:
            return load(make_preview(path, preview, max_faces))
        except (ValueError, MemoryError, OSError) as exc:
            logging.getLogger(__name__).warning("Anteprima del modello non creata: %s", exc)
    return load(path)


def _up_internal(chunk, T) -> np.ndarray:
    """In a local, unlevelled chunk the cameras' mean 'up' is the best guess."""
    cams = chunk.aligned_cameras
    if not cams:
        return np.array([0.0, 0.0, 1.0])
    up = -np.mean([c.transform[:3, 1] for c in cams], axis=0)  # OpenCV +Y points down
    up = T[:3, :3] @ up
    n = np.linalg.norm(up)
    return up / n if n > 0 else np.array([0.0, 0.0, 1.0])


# ---------------------------------------------------------------- software renderer
def sample_mesh_colors(sd: SceneData, n: int = 350_000, light=(0.3, -0.4, 0.85)) -> tuple[np.ndarray, np.ndarray]:
    """Surface splats for the software view: points sampled on the triangles with
    their texture colour (or Lambert shading)."""
    v, f = sd.mesh_vertices, sd.mesh_faces
    tri = v[f]
    area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    if area.sum() <= 0:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.uint8)
    rng = np.random.default_rng(1)
    fi = rng.choice(len(f), n, p=area / area.sum())
    r1, r2 = rng.random(n), rng.random(n)
    s = np.sqrt(r1)
    b = np.column_stack([1 - s, s * (1 - r2), s * r2])
    pts = (tri[fi] * b[:, :, None]).sum(1).astype(np.float32)
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    lam = np.clip(np.abs(normal[fi] @ (np.asarray(light) / np.linalg.norm(light))), 0, 1) * 0.65 + 0.35
    if sd.mesh_uv is not None and sd.texture is not None:
        import cv2

        img = cv2.imread(str(sd.texture), cv2.IMREAD_COLOR)
        uv = (sd.mesh_uv[f[fi]] * b[:, :, None]).sum(1)
        h, w = img.shape[:2]
        cx = np.clip((uv[:, 0] * w).astype(int), 0, w - 1)
        cy = np.clip(((1 - uv[:, 1]) * h).astype(int), 0, h - 1)
        col = img[cy, cx, ::-1] * (0.45 + 0.55 * lam[:, None])
    elif sd.mesh_colors is not None:
        col = (sd.mesh_colors[f[fi]] * b[:, :, None]).sum(1)
        col = col * lam[:, None]
    else:
        col = np.outer(lam, [205, 200, 190])
    if sd.mesh_opacity is not None:  # translucent faces: as many splats as their opacity, what lies behind shows
        keep = rng.random(n) < sd.mesh_opacity[f[fi, 0]]
        pts, col = pts[keep], col[keep]
    return pts, np.clip(col, 0, 255).astype(np.uint8)


class OrbitCamera:
    """A camera looking at ``target`` from ``distance``, with an orientation of its own: the rows of
    :meth:`basis` (right, down, forward). ``yaw`` and ``pitch`` are read from the orientation and
    setting one of them gives back the camera without roll at those angles, as before the trackball.

    ``ortho``: an orthographic (parallel) projection instead of the perspective one. What is at the
    distance of the target keeps the size it has in perspective (half the height of the view is
    ``distance * tan(fov / 2)`` there), so changing the projection does not make the view jump, and
    ``distance`` is the zoom: nothing gets nearer, the scale changes. The lines of sight are parallel;
    they start, and the depths are measured, on a plane ``max(distance, back)`` behind the target:
    the canvases set ``back`` so that the whole scene is in front of it."""

    def __init__(self, target, distance: float, yaw: float = -60.0, pitch: float = 35.0, fov: float = 40.0,
                 up=None, ortho: bool = False, back: float = 0.0):
        self.target = np.asarray(target, np.float64)
        self.distance = float(distance)
        self.fov = float(fov)
        self.ortho = bool(ortho)
        self.back = float(back)
        self.up = np.array([0.0, 0.0, 1.0]) if up is None else np.asarray(up, np.float64)
        self.R = self._from_angles(yaw, pitch)

    def _frame(self):
        up = self.up / np.linalg.norm(self.up)
        ref = np.array([1.0, 0, 0]) if abs(up[0]) < 0.9 else np.array([0.0, 1, 0])
        e1 = np.cross(up, ref)
        e1 /= np.linalg.norm(e1)
        return up, e1, np.cross(up, e1)

    def _from_angles(self, yaw: float, pitch: float) -> np.ndarray:
        up, e1, e2 = self._frame()
        y, p = np.radians(yaw), np.radians(pitch)
        horiz = np.cos(y) * e1 + np.sin(y) * e2
        back = np.cos(p) * horiz + np.sin(p) * up  # from target towards the eye
        return self.looking(-back, up, e1)

    @staticmethod
    def looking(fwd, up, fallback=None) -> np.ndarray:
        """The orientation looking along ``fwd`` with ``up`` at the top of the screen."""
        fwd = np.asarray(fwd, np.float64) / np.linalg.norm(fwd)
        right = np.cross(fwd, up)
        if np.linalg.norm(right) < 1e-9:
            right = np.asarray(fallback if fallback is not None else [1.0, 0, 0], np.float64)
            right = right - (right @ fwd) * fwd
        right /= np.linalg.norm(right)
        down = np.cross(fwd, right)
        return np.vstack([right, down, fwd])

    @property
    def yaw(self) -> float:
        up, e1, e2 = self._frame()
        back = -self.R[2]
        horiz = back - (back @ up) * up
        if np.linalg.norm(horiz) < 1e-12:  # straight down: the top of the screen tells the direction
            horiz = -self.R[1] if back @ up > 0 else self.R[1]
        return float(np.degrees(np.arctan2(horiz @ e2, horiz @ e1)))

    @yaw.setter
    def yaw(self, value: float) -> None:
        self.R = self._from_angles(value, self.pitch)

    @property
    def pitch(self) -> float:
        up = self.up / np.linalg.norm(self.up)
        return float(np.degrees(np.arcsin(np.clip(-self.R[2] @ up, -1.0, 1.0))))

    @pitch.setter
    def pitch(self, value: float) -> None:
        self.R = self._from_angles(self.yaw, value)

    def basis(self) -> np.ndarray:
        """Rows: right, down, forward (OpenCV-like camera axes) in world."""
        return self.R.copy()

    def rotate(self, Q: np.ndarray, about) -> None:
        """Turn the camera by the rotation ``Q`` (world) around the point ``about``."""
        about = np.asarray(about, np.float64)
        self.R = self.R @ Q.T
        self.target = about + Q @ (self.target - about)

    @property
    def eye(self) -> np.ndarray:
        """Where the lines of sight start: the eye, or in an orthographic view the middle of the plane they leave."""
        d = max(self.distance, self.back) if self.ortho else self.distance
        return self.target - self.basis()[2] * d

    def focal(self, height: int) -> float:
        """The focal length in pixels of the perspective view ``height`` pixels high."""
        return 0.5 * height / np.tan(np.radians(self.fov) / 2)

    def pixel_size(self, depth: float, height: int) -> float:
        """Scene units of one pixel at ``depth`` along the line of sight (the same at every depth when
        orthographic)."""
        return (self.distance if self.ortho else float(depth)) / self.focal(height)

    def project(self, pts: np.ndarray, width: int, height: int):
        """Pixels ``x``, ``y`` of scene points, their depth along the line of sight and whether they are in front."""
        R = self.basis()
        pc = (np.asarray(pts, np.float64) - self.eye) @ R.T
        f = self.focal(height)
        z = pc[:, 2]
        if self.ortho:
            k = f / self.distance
            return k * pc[:, 0] + width / 2, k * pc[:, 1] + height / 2, z, z > 0
        ok = z > self.distance * 1e-3
        with np.errstate(divide="ignore", invalid="ignore"):
            x = f * pc[:, 0] / z + width / 2
            y = f * pc[:, 1] / z + height / 2
        return x, y, z, ok

    def unproject(self, x, y, depth, width: int, height: int) -> np.ndarray:
        """The scene points seen at pixels (x, y) at ``depth``: the inverse of :meth:`project`."""
        x, y, depth = np.broadcast_arrays(np.asarray(x, np.float64), np.asarray(y, np.float64),
                                          np.asarray(depth, np.float64))
        k = self.pixel_size(1.0, height) * (1.0 if self.ortho else depth)
        pc = np.stack([(x - width / 2) * k, (y - height / 2) * k, depth], axis=-1)
        return self.eye + pc @ self.basis()

    def ray(self, x: float, y: float, width: int, height: int):
        """The line of sight through pixel (x, y): origin and unit direction."""
        R = self.basis()
        if self.ortho:
            return self.unproject(x, y, 0.0, width, height), R[2].copy()
        f = self.focal(height)
        d = R.T @ np.array([(x - width / 2) / f, (y - height / 2) / f, 1.0])
        return self.eye.copy(), d / np.linalg.norm(d)


def _nearest(pts: np.ndarray, cam: OrbitCamera, width: int, height: int, size: int):
    """The nearest point of ``pts`` on each pixel it covers (a square of ``size`` pixels per point): flat pixel
    indices, the index of the point and its depth."""
    x, y, z, ok = cam.project(pts, width, height)
    idx = np.nonzero(ok)[0]
    xi, yi = np.floor(x[ok]).astype(np.int64), np.floor(y[ok]).astype(np.int64)
    zz = z[ok]
    offs = [(0, 0)] if size <= 1 else [(dx, dy) for dx in range(size) for dy in range(size)]
    X = np.concatenate([xi + dx for dx, _ in offs])
    Y = np.concatenate([yi + dy for _, dy in offs])
    Z = np.tile(zz, len(offs))
    C = np.tile(idx, len(offs))
    inside = (X >= 0) & (X < width) & (Y >= 0) & (Y < height)
    X, Y, Z, C = X[inside], Y[inside], Z[inside], C[inside]
    if len(X) == 0:
        return np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros(0)
    pix = Y * width + X
    order = np.lexsort((Z, pix))  # by pixel, nearest first
    pix_s = pix[order]
    first = np.ones(len(pix_s), bool)
    first[1:] = pix_s[1:] != pix_s[:-1]
    sel = order[first]
    return pix[sel], C[sel], Z[sel]


def splat(pts: np.ndarray, colors: np.ndarray, cam: OrbitCamera, width: int, height: int, size: int = 2,
          background=(52, 56, 64)) -> np.ndarray:
    """Z-buffered point splatting into an RGB image (nearest point wins per pixel)."""
    img = np.empty((height, width, 3), np.uint8)
    img[:] = background
    if pts is None or len(pts) == 0:
        return img
    pix, which, _z = _nearest(pts, cam, width, height, size)
    img.reshape(-1, 3)[pix] = colors[which]
    return img


def splat_layers(layers, cam: OrbitCamera, width: int, height: int, size: int = 2,
                 background=(52, 56, 64)) -> np.ndarray:
    """Several point sets ``[(pts, colours, opacity)]`` z-buffered together: each drawn where it is nearer than what
    is already there, blended with it by its opacity (the first set, the active chunk, is opaque)."""
    img = np.empty((height, width, 3), np.float32)
    img[:] = background
    flat = img.reshape(-1, 3)
    depth = np.full(width * height, np.inf)
    for pts, colours, alpha in layers:
        if pts is None or not len(pts):
            continue
        pix, which, z = _nearest(pts, cam, width, height, size)
        front = z < depth[pix]
        pix, which, z = pix[front], which[front], z[front]
        a = float(min(max(alpha, 0.0), 1.0))
        flat[pix] = a * colours[which].astype(np.float32) + (1.0 - a) * flat[pix]
        depth[pix] = z
    return np.clip(img, 0, 255).astype(np.uint8)
