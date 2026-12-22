"""Sections, profiles and plan slices for archaeological drawings.

All inputs and outputs are in world (chunk CRS) coordinates. A vertical
section is described by its trace ``p1 -> p2`` in plan; the result is drawn in
section coordinates ``(distance along the trace, elevation)``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

DRAWING_SCALES = (20, 50, 100, 200, 500, 1000, 2000, 5000, 10000)  # 1:20, the usual scale of sections, at most
MAX_DRAWING_MM = 1000.0  # widest drawing chosen automatically (about an A0 sheet)


def drawing_scale(width_m: float, height_m: float = 0.0, max_mm: float = MAX_DRAWING_MM) -> int:
    """The most detailed standard scale (1:20, 1:50, 1:100...) at which a drawing of
    ``width_m`` x ``height_m`` metres fits in ``max_mm`` millimetres of paper: 1:20 for a
    trench section, 1:200 for a section across a tell."""
    size = max(float(width_m), float(height_m))
    return next((s for s in DRAWING_SCALES if size * 1000.0 / s <= max_mm), DRAWING_SCALES[-1])


def grid_step(span_m: float, lines: int = 12) -> float:
    """Spacing of an elevation grid: a round value giving at most about ``lines`` lines over
    ``span_m`` (10 cm for a trench, 1 or 2 m on a tell)."""
    for step in (0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1.0, 2.0, 2.5, 5.0, 10.0, 20.0, 25.0, 50.0, 100.0):
        if span_m / step <= lines:
            return step
    return float(10 ** np.ceil(np.log10(span_m / lines)))


@dataclass
class Section:
    p1: np.ndarray
    p2: np.ndarray
    polylines: list[np.ndarray] = field(default_factory=list)  # each (N,2): distance, elevation
    points: np.ndarray | None = None  # (N,2) projected cloud points inside the slab
    label: str = "Sezione"
    kind: str = "vertical"  # or "plan" for horizontal slices (then coordinates are X, Y)

    @property
    def length(self) -> float:
        return float(np.linalg.norm(self.p2[:2] - self.p1[:2]))

    def to_world(self, poly: np.ndarray) -> np.ndarray:
        """Section coordinates back to 3D world coordinates."""
        if self.kind == "plan":
            return np.column_stack([poly, np.full(len(poly), self.p1[2])])
        d = (self.p2[:2] - self.p1[:2]) / self.length
        xy = self.p1[:2] + poly[:, :1] * d
        return np.column_stack([xy, poly[:, 1]])

    # ----------------------------------------------------------- drawing
    def to_dxf(self, path: str | Path, world: bool = False, grid: float | bool | None = True,
               mark: str | None = None) -> Path:
        """DXF in metres. ``world=False``: section coordinates (x = distance, y = elevation)
        with an elevation grid (``grid``: spacing in metres, True for a round spacing that
        suits the height of the section, None for no grid); ``world=True``: true 3D
        polylines placed in the CRS. The profile has a 0.5 mm line weight, the grid 0.13 mm.
        ``mark``: a text kept in the custom properties of the drawing (:data:`SERIES_TAG`), which a CAD ignores."""
        import ezdxf

        doc = ezdxf.new("R2010", setup=True)
        doc.units = ezdxf.units.M
        doc.header["$LWDISPLAY"] = 1  # show line weights
        if mark:
            doc.header.custom_vars.append(SERIES_TAG, mark)
        msp = doc.modelspace()
        for name, color, weight in (("SEZ_PROFILO", 7, 50), ("SEZ_PUNTI", 8, 18), ("SEZ_GRIGLIA", 9, 13),
                                    ("SEZ_TESTI", 1, 18)):
            if name not in doc.layers:
                doc.layers.add(name, color=color, lineweight=weight)
        for poly in self.polylines:
            if len(poly) < 2:
                continue
            if world:
                msp.add_polyline3d(self.to_world(poly).tolist(), dxfattribs={"layer": "SEZ_PROFILO"})
            else:
                msp.add_lwpolyline(poly.tolist(), dxfattribs={"layer": "SEZ_PROFILO"})
        if not world and self.polylines:
            allp = np.vstack(self.polylines)
            (x0, y0), (x1, y1) = allp.min(0), allp.max(0)
            if grid is True:
                grid = grid_step(y1 - y0)
            if grid:
                for z in np.arange(np.floor(y0 / grid) * grid, y1 + grid, grid):
                    msp.add_line((x0, z), (x1, z), dxfattribs={"layer": "SEZ_GRIGLIA"})
                    msp.add_text(f"{z:.2f}", height=grid * 0.15,
                                 dxfattribs={"layer": "SEZ_TESTI"}).set_placement((x0 - grid * 0.9, z))
            msp.add_text(self.label, height=grid * 0.3 if grid else 0.05,
                         dxfattribs={"layer": "SEZ_TESTI"}).set_placement((x0, y1 + (grid or 0.1) * 0.6))
        path = Path(path)
        doc.saveas(path)
        return path

    def to_svg(self, path: str | Path, scale: float | None = None, stroke_mm: float = 0.5) -> Path:
        """SVG at the drawing scale 1:``scale`` (None: the most detailed standard scale at
        which the section fits about an A0 sheet, see :func:`drawing_scale`), units in
        millimetres of paper; the profile is drawn with a ``stroke_mm`` line."""
        if not self.polylines:
            raise ValueError("empty section")
        allp = np.vstack(self.polylines)
        lo, hi = allp.min(0), allp.max(0)
        if not scale:
            scale = drawing_scale(hi[0] - lo[0], hi[1] - lo[1])
        k = 1000.0 / scale  # metres -> paper millimetres
        margin = 10
        w = (hi[0] - lo[0]) * k + 2 * margin
        h = (hi[1] - lo[1]) * k + 2 * margin + 8

        def tr(p):
            return np.column_stack([(p[:, 0] - lo[0]) * k + margin, (hi[1] - p[:, 1]) * k + margin + 8])

        paths = []
        for poly in self.polylines:
            q = tr(poly)
            d = "M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in q)
            paths.append(f'<path d="{d}" fill="none" stroke="black" stroke-width="{stroke_mm}"/>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.1f}mm" height="{h:.1f}mm" '
               f'viewBox="0 0 {w:.3f} {h:.3f}">'
               f'<text x="{margin}" y="6" font-size="4" font-family="sans-serif">{self.label} - 1:{scale:g}</text>'
               + "".join(paths) + "</svg>")
        path = Path(path)
        path.write_text(svg)
        return path


def _end_nodes(segments: np.ndarray, tol: float) -> np.ndarray:
    """The number of the node of each end of the segments ``(N, 2)``: ends within ``tol`` of each other are one node.
    By distance, not by rounding to a grid: two ends a nanometre apart on the two sides of a cell are the same."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    points, index = np.unique(segments.reshape(-1, 2), axis=0, return_inverse=True)
    pairs = cKDTree(points - points.mean(axis=0)).query_pairs(tol, output_type="ndarray")
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(points), len(points)))
    return connected_components(graph, directed=False)[1][index.ravel()].reshape(-1, 2)


def _join_segments(segments: np.ndarray, tol: float) -> list[np.ndarray]:
    """Chain 2D segments ``(N,2,2)`` into polylines, joining the ends within ``tol``. A segment shorter than that is
    a point of the line (left out: the walk could pass it by and leave it as a piece of its own)."""
    if len(segments) == 0:
        return []
    from collections import defaultdict

    q = _end_nodes(segments, tol)
    long = q[:, 0] != q[:, 1]
    if long.any():
        segments, q = segments[long], q[long]
    q = q.tolist()
    ends = defaultdict(list)
    for i, (a, b) in enumerate(q):
        ends[a].append((i, 0))
        ends[b].append((i, 1))
    used = np.zeros(len(segments), bool)
    lines = []
    for start in range(len(segments)):
        if used[start]:
            continue
        used[start] = True
        chain = [segments[start, 0], segments[start, 1]]
        for direction in (1, 0):  # grow forward then backward
            key = q[start][direction]
            while True:
                nxt = next(((i, e) for i, e in ends[key] if not used[i]), None)
                if nxt is None:
                    break
                i, e = nxt
                used[i] = True
                other = segments[i, 1 - e]
                if direction == 1:
                    chain.append(other)
                else:
                    chain.insert(0, other)
                key = q[i][1 - e]
        lines.append(np.asarray(chain))
    return lines


def _world_mesh(chunk):
    mesh = chunk.model
    if mesh is None:
        raise RuntimeError("build the model first")
    mesh.apply_transform(chunk.transform)
    return mesh


def _class_points(chunk) -> tuple[np.ndarray, np.ndarray]:
    """The dense points in world coordinates and their classes, noise left out."""
    from ..core.pointcloud import NOISE_CLASSES

    pc = chunk.point_cloud
    if pc is None:
        raise RuntimeError("the classes come from the dense cloud: build it first")
    keep = pc.class_mask(exclude=NOISE_CLASSES)
    return chunk.to_world(pc.xyz[keep]), pc.classification[keep]


def _segments_of_classes(chunk, segs: np.ndarray, classes, normal, origin, points=None) -> np.ndarray:
    """The segments of a mesh cut (``(n, 2, 3)``, world) that lie on dense points of ``classes``:
    each segment takes the class of the nearest point of the cloud (noise ignored) among
    those near the cutting plane, so the parts the mesh interpolates (the sides of a bush
    in a 2.5D model) go with the object they come from. ``points``: :func:`_class_points` already read."""
    from scipy.spatial import cKDTree

    xyz, codes = _class_points(chunk) if points is None else points
    seg_len = np.linalg.norm(segs[:, 1] - segs[:, 0], axis=1)
    slab = 20.0 * float(np.median(seg_len))  # mesh edges on either side of the plane: the ground below too
    near = np.abs((xyz - np.asarray(origin, float)) @ np.asarray(normal, float)) <= slab
    wanted = np.isin(codes, np.asarray([int(c) for c in classes]))
    if not (near & wanted).any():
        return segs[:0] if near.any() else segs
    tree = cKDTree(xyz[near])
    sample = xyz[near][:: max(1, int(near.sum()) // 2000)]
    spacing = float(np.median(tree.query(sample, k=2)[0][:, 1]))
    mids = segs.mean(axis=1)
    _, i = tree.query(mids)
    # the nearest point is of a chosen class, and both ends lie on points of the chosen
    # classes (not on a stretch the mesh interpolates over an object left out)
    wanted_tree = cKDTree(xyz[near & wanted])
    reach = max(2.0 * spacing, float(np.median(seg_len)))
    ends = np.maximum(wanted_tree.query(segs[:, 0])[0], wanted_tree.query(segs[:, 1])[0])
    return segs[wanted[near][i] & (ends <= reach)]


def section(chunk, p1, p2, source: str = "model", thickness: float = 0.01, label: str = "Sezione",
            classes=None) -> Section:
    """Vertical section along the trace ``p1 -> p2`` (world XY, optional Z ignored).

    ``classes``: only the dense points of these classes; on the model, only the parts of the
    cut next to points of these classes (the class of a stretch is that of the nearest
    point), e.g. a profile without vegetation or tools."""
    p1 = np.asarray(p1, float)[:2]
    p2 = np.asarray(p2, float)[:2]
    length = np.linalg.norm(p2 - p1)
    if length <= 0:
        raise ValueError("p1 and p2 coincide")
    d = (p2 - p1) / length
    normal = np.array([-d[1], d[0], 0.0])
    origin = np.array([p1[0], p1[1], 0.0])
    sec = Section(np.r_[p1, 0], np.r_[p2, 0], label=label)
    if source == "model":
        import trimesh

        mesh = _world_mesh(chunk)
        origin[2] = mesh.vertices[:, 2].mean()
        segs = trimesh.intersections.mesh_plane(mesh, normal, origin)
        if len(segs) and classes is not None:
            segs = _segments_of_classes(chunk, segs, classes, normal, origin)
        if len(segs):
            s = (segs[..., :2] - p1) @ d
            seg2d = np.stack([s, segs[..., 2]], -1)
            keep = (seg2d[..., 0] >= -1e-9).all(1) & (seg2d[..., 0] <= length + 1e-9).all(1)
            scale = max(np.ptp(seg2d[keep][..., 0]) if keep.any() else 1.0, 1e-3)
            sec.polylines = _join_segments(seg2d[keep], tol=scale * 1e-7)
    else:
        pc = chunk.point_cloud if source == "point_cloud" else chunk.tie_points
        if classes is not None:
            pc = pc.subset(pc.class_mask(classes))
        xyz = chunk.to_world(pc.xyz)
        off = (xyz - origin) @ normal
        s = (xyz[:, :2] - p1) @ d
        m = (np.abs(off) <= thickness / 2) & (s >= 0) & (s <= length)
        pts = np.column_stack([s[m], xyz[m, 2]])
        sec.points = pts
        if len(pts):
            step = max(thickness, length / 2000)
            bins = (pts[:, 0] / step).astype(int)
            top = np.full(bins.max() + 1, -np.inf)
            np.maximum.at(top, bins, pts[:, 1])
            ok = np.isfinite(top)
            sec.polylines = [np.column_stack([(np.nonzero(ok)[0] + 0.5) * step, top[ok]])]
    return sec


def sections_along(chunk, baseline, interval: float, half_width: float, source: str = "model",
                   prefix: str = "Sez.", classes=None) -> list[Section]:
    """Cross sections perpendicular to a baseline polyline (world XY), every ``interval`` metres."""
    base = np.asarray(baseline, float)[:, :2]
    seg_len = np.linalg.norm(np.diff(base, axis=0), axis=1)
    total = seg_len.sum()
    out = []
    for i, dist in enumerate(np.arange(0, total + 1e-9, interval)):
        k = min(np.searchsorted(np.cumsum(seg_len), dist, side="right"), len(seg_len) - 1)
        before = np.cumsum(seg_len)[k] - seg_len[k]
        t = (dist - before) / seg_len[k]
        p = base[k] + t * (base[k + 1] - base[k])
        dirv = (base[k + 1] - base[k]) / seg_len[k]
        perp = np.array([-dirv[1], dirv[0]])
        out.append(section(chunk, p - perp * half_width, p + perp * half_width, source=source,
                           label=f"{prefix} {i + 1}", classes=classes))
    return out


def plan_slice(chunk, elevation: float, label: str | None = None, classes=None) -> Section:
    """Horizontal slice of the model at ``elevation`` (e.g. the plan of a wall at a given level);
    ``classes``: only the parts next to dense points of these classes (see :func:`section`)."""
    return _slice(chunk, _world_mesh(chunk), elevation, label, classes)


def _slice(chunk, mesh, elevation: float, label: str | None = None, classes=None, points=None) -> Section:
    """:func:`plan_slice` on a world ``mesh`` (and :func:`_class_points`) already read."""
    import trimesh

    segs = trimesh.intersections.mesh_plane(mesh, [0, 0, 1.0], [0, 0, float(elevation)])
    if len(segs) and classes is not None:
        segs = _segments_of_classes(chunk, segs, classes, [0, 0, 1.0], [0, 0, float(elevation)], points)
    sec = Section(np.array([0, 0, elevation], float), np.array([1, 0, elevation], float),
                  label=label or f"Pianta a quota {elevation:.3f}", kind="plan")
    if len(segs):
        seg2d = segs[..., :2]
        scale = max(np.ptp(seg2d[..., 0]), 1e-3)
        sec.polylines = _join_segments(seg2d, tol=scale * 1e-7)
    return sec


MIN_SLICE_STEP = 0.001  # metres
MAX_SLICES = 2000


def slice_heights(start: float, end: float, step: float) -> list[float]:
    """The heights from ``start`` to ``end`` every ``step`` metres: ``end`` too when it falls on a step, never past it;
    downwards when ``end`` is the lower one."""
    start, end, step = float(start), float(end), float(step)
    if not np.isfinite([start, end, step]).all():
        raise ValueError("the heights and the step must be numbers")
    if step < MIN_SLICE_STEP:
        raise ValueError(f"the step between two heights must be at least {MIN_SLICE_STEP} m")
    count = int(np.floor(abs(end - start) / step + 1e-6)) + 1
    if count > MAX_SLICES:
        raise ValueError(f"{count} heights are too many (at most {MAX_SLICES}): use a larger step")
    way = 1.0 if end >= start else -1.0
    return [round(start + way * i * step, 6) + 0.0 for i in range(count)]  # + 0.0: never a minus zero


def plan_slice_path(folder: str | Path, elevation: float) -> Path:
    """The DXF of the slice at ``elevation`` in ``folder``: :func:`height_text` in its name."""
    return Path(folder) / f"pianta_{height_text(elevation)}.dxf"


def height_text(elevation: float) -> str:
    """A height with millimetres (``102.500``), with more decimals when it has them (``0.0035``): two heights of a
    series never have the same text."""
    z = round(float(elevation), 6) + 0.0
    whole, decimals = f"{z:.6f}".split(".")
    return f"{whole}.{decimals[:3]}{decimals[3:].rstrip('0')}"


def export_plan_slices(chunk, folder: str | Path, start: float, end: float, step: float, classes=None,
                       progress=None, overwrite: bool = False) -> dict:
    """Horizontal slices of the model in series: at each of :func:`slice_heights` the line of the cut as 3D polylines
    in the chunk's CRS, one DXF per height (``pianta_<height>.dxf``) in ``folder``. ``classes``: see
    :func:`plan_slice`. Returns ``{"files": [(height, path)], "empty": [height], "removed": [path]}``: ``empty`` the
    heights where there was nothing to cut, for which no file is written.

    Each file carries the mark of the chunk (:func:`series_mark`). Files of these heights already in ``folder`` with
    this mark are refused (``FileExistsError``) unless ``overwrite``: then they are replaced, and those of the heights
    that cut nothing any more are ``removed``, so that a drawing of an earlier model is never taken for a result. A file
    of such a name without this mark (another chunk's, made by hand, unreadable) is always refused, by its name, before
    anything is written. No other file is touched."""
    from ..core.progress import as_progress

    progress = as_progress(progress)
    heights = slice_heights(start, end, step)
    there, foreign = existing_slices(chunk, folder, heights)
    if foreign:
        raise ForeignFiles(folder, foreign)
    if there and not overwrite:
        raise FileExistsError(f"already in {folder}: {', '.join(p.name for p in there)}")
    progress(0.0, "Reading the model")
    mesh = _world_mesh(chunk)
    points = None if classes is None else _class_points(chunk)
    folder = Path(folder)
    files, empty, removed = [], [], []
    mark = series_mark(chunk)
    for i, z in enumerate(heights):
        progress(0.1 + 0.9 * i / len(heights), f"Slice at {z:.3f} m ({i + 1}/{len(heights)})")
        sec = _slice(chunk, mesh, z, classes=classes, points=points)
        if not sec.polylines:
            empty.append(z)
            path = plan_slice_path(folder, z)
            if path.exists():
                path.unlink()
                removed.append(path)
            continue
        folder.mkdir(parents=True, exist_ok=True)
        files.append((z, sec.to_dxf(plan_slice_path(folder, z), world=True, mark=mark)))
    progress(1.0, f"{len(files)} slices written")
    return {"files": files, "empty": empty, "removed": removed}


SERIES_TAG = "PPG_PLAN_SLICES"  # the custom property of a DXF written by export_plan_slices


class ForeignFiles(FileExistsError):
    """Files of the names a series needs that are not of the series of this chunk: ``paths``."""

    def __init__(self, folder, paths):
        self.paths = list(paths)
        super().__init__(f"not slices in series of this chunk, never replaced: "
                         f"{', '.join(p.name for p in self.paths)} in {folder}. Move them or choose another folder")


def series_mark(chunk) -> str:
    """What tells the slices in series of ``chunk`` from any other file: a digest of where its files are, its key and
    its name (nothing of them can be read in it). A project moved elsewhere has another one: its old files are then not
    recognised, and kept."""
    import hashlib

    text = "\0".join((str(Path(chunk.data_dir).resolve()), str(chunk.key), str(chunk.label)))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def _marked(path: Path, mark: str) -> bool:
    """Whether ``path`` is a DXF that can be read and carries ``mark``."""
    import ezdxf

    try:
        return path.is_file() and ezdxf.readfile(path).header.custom_vars.get(SERIES_TAG) == mark
    except Exception:  # noqa: BLE001 - whatever is wrong with it, it is not known to be ours
        return False


def existing_slices(chunk, folder: str | Path, heights) -> tuple[list[Path], list[Path]]:
    """``(own, foreign)``: the files of the slices at ``heights`` that ``folder`` already holds, those of the series of
    ``chunk`` (:func:`series_mark`) and all the others."""
    own, foreign, mark = [], [], series_mark(chunk)
    for path in (plan_slice_path(folder, z) for z in heights):
        if path.exists() or path.is_symlink():
            (own if _marked(path, mark) else foreign).append(path)
    return own, foreign


def other_slices(folder: str | Path, heights) -> int:
    """How many plan slices of other heights ``folder`` holds (another series, or slices made one by one)."""
    mine = {plan_slice_path(folder, z).name for z in heights}
    return sum(1 for p in Path(folder).glob("pianta_*.dxf") if p.name not in mine)
