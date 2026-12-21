"""2D views: orthomosaic/DEM with drawing tools, and photos with marker placement."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import inspect
import json
from pathlib import Path
import weakref

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform
from PySide6.QtWidgets import (QGraphicsEllipseItem, QGraphicsItem, QGraphicsPathItem, QGraphicsPixmapItem,
                               QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView, QInputDialog, QLabel, QMenu)
import shiboken6

from ..engine.multispectral import INDEX_PALETTES, index_colors, index_limits  # noqa: F401 (the ramps live with the indices)
from .i18n import tr
from .relay import sender

RELIEF_KINDS = ("svf", "openness_pos", "openness_neg", "slrm", "msrm", "multi_hillshade")  # archaeo.relief
SCALAR_KINDS = ("dem", "diff", "sigma", "coverage", "slope", "aspect", "index", "zones", "thermal",
                "thermal_anomaly", "calc") + RELIEF_KINDS  # one band of values, coloured
ZONE_COLORS = [(214, 96, 77), (247, 203, 120), (178, 223, 138), (26, 152, 80), (0, 109, 44), (69, 117, 180),
               (152, 78, 163), (255, 127, 0), (166, 86, 40), (120, 120, 120)]  # the classes of a zoning, 1 = lowest
US_COLORS = ["#e6194b", "#3cb44b", "#ffe119", "#4363d8", "#f58231", "#911eb4", "#46f0f0", "#f032e6", "#bcf60c",
             "#fabebe", "#008080", "#e6beff", "#9a6324", "#800000", "#aaffc3", "#808000"]


def _apply(t, x: float, y: float) -> tuple[float, float]:
    """Apply an affine (rasterio) transform to one point."""
    return t.a * x + t.b * y + t.c, t.d * x + t.e * y + t.f


def to_qimage(rgb: np.ndarray) -> QImage:
    rgb = np.ascontiguousarray(rgb)
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[2] not in (3, 4):  # Qt would read beyond the array
        raise ValueError(f"an image of RGB or RGBA of 8 bits, not {rgb.dtype} {rgb.shape}")
    h, w = rgb.shape[:2]
    if rgb.ndim == 3 and rgb.shape[2] == 4:
        return QImage(rgb.data, w, h, 4 * w, QImage.Format.Format_RGBA8888).copy()
    return QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


def dem_limits(z: np.ndarray) -> tuple[float, float]:
    """Heights mapped to the two ends of the colour ramp (1st and 99th percentile)."""
    valid = np.isfinite(z)
    if not valid.any():
        return 0.0, 1.0
    lo, hi = np.percentile(z[valid], [1, 99])
    return float(lo), float(hi)


def dem_colors(z: np.ndarray, res: float, limits: tuple[float, float] | None = None, fill: float | None = None) -> np.ndarray:
    """Hypsometric tint x hillshade, RGBA (transparent where no data). ``limits``: the heights
    at the ends of the colour ramp (default: from ``z``; a detail window keeps those of the
    whole DEM, so its colours match). ``fill``: the height the shading takes where there is none (default: the mean of
    ``z``; parts read one by one are given the same, or the edge of the data would change from one to the next)."""
    valid = np.isfinite(z)
    rgba = np.zeros(z.shape + (4,), np.uint8)
    if not valid.any():
        return rgba
    lo, hi = limits if limits is not None else dem_limits(z)
    t = np.clip((np.where(valid, z, lo) - lo) / max(hi - lo, 1e-9), 0, 1)
    stops = np.array([[0.0, 40, 90, 160], [0.25, 60, 160, 120], [0.5, 230, 220, 120], [0.75, 200, 130, 60],
                      [1.0, 250, 250, 250]])
    col = np.stack([np.interp(t, stops[:, 0], stops[:, k]) for k in (1, 2, 3)], -1)
    zf = np.where(valid, z, np.nanmean(z[valid]) if fill is None else fill)
    gy, gx = np.gradient(zf, res)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(gy, -gx)
    # sun at azimuth 315 (north-west, the cartographic convention) and 45 degrees high: the
    # compass azimuth becomes the angle of the aspect formula as in terrain.hillshade (using
    # 315 directly lit the view from the south-east and the relief looked inverted)
    az, alt = np.radians(360.0 - 315.0 + 90.0), np.radians(45.0)
    shade = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
    shade = np.clip(shade, 0, 1) * 0.7 + 0.3
    rgba[..., :3] = np.clip(col * shade[..., None], 0, 255).astype(np.uint8)
    rgba[..., 3] = np.where(valid, 255, 0)
    return rgba


def zone_colors(c: np.ndarray) -> np.ndarray:
    """The classes of a zoning (1, 2, ...), one colour each; transparent where no class."""
    valid = np.isfinite(c) & (c > 0)
    rgba = np.zeros(c.shape + (4,), np.uint8)
    if not valid.any():
        return rgba
    k = (np.where(valid, c, 1).astype(int) - 1) % len(ZONE_COLORS)
    rgba[..., :3] = np.asarray(ZONE_COLORS, np.uint8)[k]
    rgba[..., 3] = np.where(valid, 255, 0)
    return rgba


def band_limits(path, bands: tuple[int, int, int]) -> list[tuple[float, float]]:
    """The 2nd-98th percentile stretch of three bands of a multi-band raster, read at a reduced
    size: the same for the whole raster and for the details."""
    import rasterio
    from rasterio.enums import Resampling

    out = []
    with rasterio.open(path) as src:
        f = max(1, int(np.ceil(max(src.width, src.height) / 2048)))
        for b in bands:
            a = src.read(b, out_shape=(max(src.height // f, 1), max(src.width // f, 1)), resampling=Resampling.nearest,
                         masked=True).astype(np.float64).filled(np.nan)
            v = a[np.isfinite(a)]
            lo, hi = (np.percentile(v, [2, 98]) if v.size > 16 else (0.0, 1.0))
            out.append((float(lo), float(hi) if hi > lo else float(lo) + 1e-6))
    return out


def stretched_rgba(arr: np.ndarray, limits: list[tuple[float, float]]) -> np.ndarray:
    """Three float bands ``(h, w, 3)`` stretched between their limits into RGBA, transparent
    where a band has no value."""
    h, w = arr.shape[:2]
    rgba = np.zeros((h, w, 4), np.uint8)
    valid = np.isfinite(arr).all(axis=-1)
    for k, (lo, hi) in enumerate(limits[:3]):
        rgba[..., k] = np.clip((np.nan_to_num(arr[..., k], nan=lo) - lo) / max(hi - lo, 1e-9) * 255, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.where(valid, 255, 0)
    return rgba


def diff_colors(d: np.ndarray, limit: float | None = None) -> tuple[np.ndarray, float]:
    """Differences between two DEMs: blue below zero, white at zero, red above (symmetric,
    saturated at ``limit``, default the 98th percentile of the absolute differences). Returns
    RGBA and that limit."""
    valid = np.isfinite(d)
    rgba = np.zeros(d.shape + (4,), np.uint8)
    if not valid.any():
        return rgba, 0.0
    lim = float(limit) if limit else float(max(np.percentile(np.abs(d[valid]), 98), 1e-6))
    t = np.clip(np.where(valid, d, 0) / lim, -1, 1)
    stops = np.array([[-1.0, 33, 102, 172], [-0.5, 103, 169, 207], [0.0, 247, 247, 247], [0.5, 239, 138, 98],
                      [1.0, 178, 24, 43]])
    rgba[..., :3] = np.stack([np.interp(t, stops[:, 0], stops[:, k]) for k in (1, 2, 3)], -1).astype(np.uint8)
    rgba[..., 3] = np.where(valid, 255, 0)
    return rgba, lim


def sigma_colors(s: np.ndarray, limit: float | None = None) -> tuple[np.ndarray, float]:
    """Precision (sigma) of a DEM: green where it is small, through yellow and orange, to red at
    ``limit`` (default the 95th percentile). Returns RGBA and that limit."""
    valid = np.isfinite(s)
    rgba = np.zeros(s.shape + (4,), np.uint8)
    if not valid.any():
        return rgba, 0.0
    lim = float(limit) if limit else float(max(np.percentile(s[valid], 95), 1e-9))
    t = np.clip(np.where(valid, s, 0) / lim, 0, 1)
    stops = np.array([[0.0, 26, 152, 80], [0.35, 166, 217, 106], [0.6, 254, 224, 139], [0.8, 244, 109, 67],
                      [1.0, 165, 0, 38]])
    rgba[..., :3] = np.stack([np.interp(t, stops[:, 0], stops[:, k]) for k in (1, 2, 3)], -1).astype(np.uint8)
    rgba[..., 3] = np.where(valid, 255, 0)
    return rgba, lim


COVERAGE_COLORS = [(0, (120, 0, 30)), (1, (215, 48, 39)), (2, (244, 109, 67)), (3, (254, 224, 139)),
                   (5, (166, 217, 106)), (9, (26, 152, 80))]  # photos framing a cell: from that count up


def coverage_colors(n: np.ndarray) -> np.ndarray:
    """Count of photos framing every cell: dark red none, red one, orange two, yellow three or
    four, light green five to eight, green nine or more; transparent outside the area."""
    valid = np.isfinite(n) & (n >= 0)
    rgba = np.zeros(n.shape + (4,), np.uint8)
    k = np.where(valid, n, 0)
    for lo, rgb in COVERAGE_COLORS:
        rgba[k >= lo - 0.5, :3] = rgb
    rgba[..., 3] = np.where(valid, 255, 0)
    return rgba


def slope_colors(s: np.ndarray, limit: float | None = None) -> tuple[np.ndarray, float]:
    """Slope in degrees: white flat, through yellow and orange, to dark red at ``limit``
    (default the 98th percentile, at least 10 degrees)."""
    valid = np.isfinite(s)
    rgba = np.zeros(s.shape + (4,), np.uint8)
    if not valid.any():
        return rgba, 0.0
    lim = float(limit) if limit else float(max(np.percentile(s[valid], 98), 10.0))
    t = np.clip(np.where(valid, s, 0) / lim, 0, 1)
    stops = np.array([[0.0, 255, 255, 255], [0.3, 254, 224, 139], [0.6, 244, 109, 67], [1.0, 120, 0, 30]])
    rgba[..., :3] = np.stack([np.interp(t, stops[:, 0], stops[:, k]) for k in (1, 2, 3)], -1).astype(np.uint8)
    rgba[..., 3] = np.where(valid, 255, 0)
    return rgba, lim


def aspect_colors(a: np.ndarray) -> np.ndarray:
    """Aspect in degrees from north: a colour wheel (north red, east yellow-green, south cyan-blue,
    west violet), flat ground (-1) grey."""
    valid = np.isfinite(a)
    rgba = np.zeros(a.shape + (4,), np.uint8)
    flat = valid & (a < 0)
    h = np.where(valid & ~flat, a, 0) / 60.0
    i = np.floor(h).astype(int) % 6
    f = h - np.floor(h)
    v, q, t = np.full_like(h, 230.0), 230.0 * (1 - 0.7 * f), 230.0 * (1 - 0.7 * (1 - f))
    p = np.full_like(h, 69.0)
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = r, g, b
    rgba[flat, :3] = 190
    rgba[..., 3] = np.where(valid, 255, 0)
    return rgba


def relief_limits(z: np.ndarray, kind: str) -> tuple[float, float]:
    """The stretch of a relief visualisation: its 2nd and 98th percentiles; symmetric around zero
    for the local relief models and around 90 degrees (flat ground) for the openness, so that
    flat ground is a middle grey."""
    v = z[np.isfinite(z)]
    if not v.size:
        return 0.0, 1.0
    if kind.startswith("openness"):
        d = max(float(np.percentile(np.abs(v - 90.0), 98)), 1.0)
        return 90.0 - d, 90.0 + d
    lo, hi = (float(x) for x in np.percentile(v, [2, 98]))
    if kind in ("slrm", "msrm"):
        lim = max(abs(lo), abs(hi), 1e-6)
        return -lim, lim
    return lo, max(hi, lo + 1e-9)


def relief_colors(z: np.ndarray, kind: str, limits: tuple[float, float] | None = None) -> np.ndarray:
    """Relief visualisations in grey from the 2nd percentile (black) to the 98th (white); the
    negative openness the other way round (ditches dark); the local relief models diverging,
    red above the surroundings and blue below."""
    lo, hi = limits if limits is not None else relief_limits(z, kind)
    if kind in ("slrm", "msrm"):
        return diff_colors(z, max(abs(lo), abs(hi)))[0]
    valid = np.isfinite(z)
    t = np.clip((np.where(valid, z, lo) - lo) / max(hi - lo, 1e-12), 0, 1)
    if kind == "openness_neg":
        t = 1 - t
    rgba = np.zeros(z.shape + (4,), np.uint8)
    rgba[..., :3] = (t * 255).astype(np.uint8)[..., None]
    rgba[..., 3] = np.where(valid, 255, 0)
    return rgba


def read_window_rgba(path, kind: str, window: tuple[int, int, int, int], out_shape: tuple[int, int],
                     dem_range: tuple[float, float] | None = None, diff_limit: float | None = None,
                     bands: tuple[int, int, int] | None = None, limits: list | None = None,
                     palette: str = "rdylgn", overview: int | None = None, fill: float | None = None) -> np.ndarray:
    """RGBA ``(h, w, 4)`` of a window ``(col, row, width, height)`` of a raster read at
    ``out_shape`` (the overviews of the file are used when smaller), coloured like the whole
    raster: orthomosaic bands as they are, DEM tinted and shaded, difference of DEMs diverging,
    a vegetation index on its ramp, a zoning by class, a reflectance orthomosaic by three of its
    bands (1-based ``bands``) stretched between ``limits``. ``overview``: the window is of that overview of the file (its
    index), not of its full size; ``fill``: see :func:`dem_colors`."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import Window

    col, row, width, height = window
    h, w = out_shape
    with rasterio.open(path, **({} if overview is None else {"overview_level": overview})) as src:
        win = Window(col, row, width, height)
        if kind in SCALAR_KINDS:
            z = src.read(1, window=win, out_shape=(h, w), masked=True,
                         resampling=Resampling.nearest if kind in ("coverage", "aspect", "zones") else Resampling.average
                         ).astype(np.float64).filled(np.nan)
            if kind == "slope":
                return slope_colors(z, diff_limit)[0]
            if kind == "aspect":
                return aspect_colors(z)
            if kind == "diff":
                return diff_colors(z, diff_limit)[0]
            if kind == "sigma":
                return sigma_colors(z, diff_limit)[0]
            if kind == "coverage":
                return coverage_colors(z)
            if kind in ("index", "calc"):  # a result of the raster calculator: on the ramp of the indices
                return index_colors(z, dem_range, palette)
            if kind == "thermal":  # degrees on a thermal ramp between the limits of the whole raster (or the user's)
                from ..engine.thermal import colours as thermal_colours

                return thermal_colours(z, dem_range, palette)
            if kind == "thermal_anomaly":
                return diff_colors(z, diff_limit)[0]
            if kind == "zones":
                return zone_colors(z)
            if kind in RELIEF_KINDS:
                return relief_colors(z, kind, dem_range)
            res = abs(src.transform.a) * width / max(w, 1)
            return dem_colors(z, res, dem_range, fill)
        if kind == "reflectance":
            bands = bands or (1, 2, 3)
            arr = src.read(list(bands), window=win, out_shape=(3, h, w), resampling=Resampling.average,
                           masked=True).astype(np.float64).filled(np.nan)
            return stretched_rgba(np.moveaxis(arr, 0, -1), limits or band_limits(path, bands))
        n = min(src.count, 4)
        arr = np.moveaxis(src.read(list(range(1, n + 1)), window=win, out_shape=(n, h, w),
                                   resampling=Resampling.average), 0, -1)
    if n == 3:
        arr = np.dstack([arr, np.full((h, w), 255, np.uint8)])
    elif n < 3:
        arr = np.dstack([arr[..., 0]] * 3 + [np.full((h, w), 255, np.uint8)])
    return arr.astype(np.uint8)


VIEW_BACKGROUND = "#343840"  # behind a raster shown at full opacity (and around it)

# The name of a raster in the row *Sfondo* of the Layer pane, by the kind it is shown as (translated when shown); the
# window gives its own for an elevation, a section, a version, a result of the calculator, a file of a plugin.
RASTER_TITLES = {"ortho": "Ortofoto", "dem": "DEM", "reflectance": "Ortofoto di riflettanza",
                 "thermal": "Ortofoto termica", "thermal_anomaly": "Anomalie termiche", "index": "Indice",
                 "zones": "Zone", "diff": "Differenza fra DEM", "sigma": "Precisione del DEM (sigma Z)",
                 "coverage": "Copertura delle foto", "slope": "Pendenza", "aspect": "Esposizione",
                 "calc": "Calcolatore raster", "svf": "Rilievo: sky-view factor",
                 "openness_pos": "Rilievo: openness positiva", "openness_neg": "Rilievo: openness negativa",
                 "slrm": "Rilievo locale (SLRM)", "msrm": "Rilievo multiscala (MSRM)",
                 "multi_hillshade": "Ombreggiatura da più direzioni"}


class _ReducedCopy(QGraphicsPixmapItem):
    """The reduced copy of a raster. Faded (opacity < 1) under the full-resolution detail, it is not painted where the
    detail is (``hole``, scene rectangle): two translucent layers would compose to more than the opacity chosen."""

    hole: QRectF | None = None

    def paint(self, painter, option, widget=None) -> None:
        hole = self.hole
        if hole is None:
            super().paint(painter, option, widget)
            return
        painter.save()
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.OddEvenFill)
        path.addRect(self.boundingRect())
        path.addRect(self.mapRectFromScene(hole))
        painter.setClipPath(path, Qt.ClipOperation.IntersectClip)
        super().paint(painter, option, widget)
        painter.restore()


class _ZoomView(QGraphicsView):
    """Wheel zoom around the cursor, middle/space drag to pan."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QColor(VIEW_BACKGROUND))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.pixmap_item: QGraphicsPixmapItem | None = None

    def wheelEvent(self, ev) -> None:
        f = 1.2 ** (ev.angleDelta().y() / 120.0)
        self.scale(f, f)
        self._view_changed()

    def _view_changed(self) -> None:
        """The visible area or the zoom changed (overridden by the raster view)."""

    def fit(self) -> None:
        if self.pixmap_item is not None:
            self.fitInView(self.pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

    def _pen(self, color, width=2.0) -> QPen:
        pen = QPen(QColor(color), width)
        pen.setCosmetic(True)
        return pen


def _set_outline(item, path) -> None:
    """A new outline for a drawn feature and for its halo (:meth:`RasterView.add_polygon`)."""
    item.setPath(path)
    for child in item.childItems():
        if isinstance(child, QGraphicsPathItem) and child.data(NOT_PICKED):
            child.setPath(path)


NOT_PRINTED = 3  # data key of a graphics item that is a notice or a tool of the view: it stays out of its prints
NOT_PICKED = 2  # data key of a graphics item that clicks, queries and selections pass through (the edges of a TIN)


# Few Qt calls per drawing. With Python 3.11 and PySide6 6.12.0 on Linux every call of QPainterPath.moveTo, lineTo
# and addPolygon releases a reference to None it never took (tests/probe_none.py): a path built vertex by vertex - the
# thousands of edges of a TIN, a long line - drained the count of None to zero and aborted the interpreter. A polyline
# is therefore one addPolygon, a bundle of segments one item painted with one drawLines.
def polyline_path(points, close: bool = False) -> QPainterPath:
    """A path through ``points`` (QPointF or (x, y)) made with one call; ``close``: back to the first point."""
    pts = [p if isinstance(p, QPointF) else QPointF(float(p[0]), float(p[1])) for p in points]
    if close and len(pts) > 2 and pts[0] != pts[-1]:
        pts.append(QPointF(pts[0]))
    path = QPainterPath()
    if pts:
        path.addPolygon(QPolygonF(pts))
    return path


class SegmentsItem(QGraphicsItem):
    """Many disjoint segments (``(n, 2, 2)`` scene coordinates) painted with one ``drawLines``, and optional dots
    (``(m, 2)``) with one ``drawPoints``: the edges of a TIN, the residuals of tie points, the lines between matched
    points. ``pen()``/``setPen()`` as a path item; the shape is the bounding box (it is never picked)."""

    def __init__(self, segments, pen: QPen, dots=None, dot_pen: QPen | None = None, parent=None):
        super().__init__(parent)
        seg = self.segments = np.asarray(segments, float).reshape(-1, 2, 2)
        self._lines = [QLineF(a, b, c, d) for (a, b), (c, d) in seg.tolist()]
        dots = np.asarray(dots if dots is not None else np.zeros((0, 2)), float).reshape(-1, 2)
        self.dots = dots
        self._dots = QPolygonF([QPointF(x, y) for x, y in dots.tolist()]) if len(dots) else None
        self._pen, self._dot_pen = QPen(pen), QPen(dot_pen) if dot_pen is not None else None
        allp = np.vstack([seg.reshape(-1, 2), dots]) if len(seg) or len(dots) else np.zeros((1, 2))
        lo, hi = allp.min(axis=0), allp.max(axis=0)
        pad = max(float((hi - lo).max()) * 1e-6, 1e-6)
        self._rect = QRectF(float(lo[0]) - pad, float(lo[1]) - pad, float(hi[0] - lo[0]) + 2 * pad,
                            float(hi[1] - lo[1]) + 2 * pad)

    def boundingRect(self) -> QRectF:
        return self._rect

    def pen(self) -> QPen:
        return QPen(self._pen)

    def dot_pen(self) -> QPen:
        return QPen(self._dot_pen or self._pen)

    def setPen(self, pen: QPen) -> None:
        self._pen = QPen(pen)
        self.update()

    def paint(self, painter, _option, _widget=None) -> None:
        painter.setPen(self._pen)
        if self._lines:
            painter.drawLines(self._lines)
        if self._dots is not None:
            painter.setPen(self._dot_pen or self._pen)
            painter.drawPoints(self._dots)

# The style of the labels of a layer (``layer_settings[layer]["label_style"]``); None = the default of the
# layer's kind: units in bold white 11 pt, lines and points in their own colour, the window's font.
LABEL_STYLE_KEYS = ("font", "size", "bold", "italic", "color", "halo", "halo_color", "halo_width")
LABEL_STYLE_DEFAULT = {"font": None, "size": None, "bold": None, "italic": False, "color": None, "halo": False,
                       "halo_color": "#000000", "halo_width": 1.5}


class RasterView(_ZoomView):
    """Orthomosaic or DEM in world coordinates, with drawing tools.

    Modes: ``pan``; ``select`` (click, shift/cmd-click or drag a box to select features;
    ``selection_shape='freehand'`` draws a lasso instead, Alt subtracts,
    Delete to remove them); ``polygon`` (click vertices, double click to close: a unit; with
    ``freehand`` press, draw and release);
    ``line`` (two clicks: a section trace); ``measure`` (two clicks: distance and
    height difference); ``point`` (one click: elevation / SAM prompt); ``crop`` and ``patch``
    (drag a box, or click the vertices of a polygon: an area to cut, or whose photos to choose);
    ``vertices`` (click a unit: drag its vertices, drag the middle of a side for a new one, Alt+click
    or right click removes one; Enter or another unit keeps the outline, Esc puts it back);
    ``reshape`` (click the vertices of a line that crosses the outline of a unit, double click or
    Enter: as *Reshape Features* in QGIS).

    Snapping (``snap_vertex``, ``snap_segment``, tolerance ``snap_px`` in screen pixels) moves
    the points of every drawing tool onto the vertices or the segments of the visible layers.

    A large raster is shown from a reduced copy (at most ``max_side`` px, one overview of the
    file) so that it opens at once; zooming in further, the visible part is read again from the
    file at the resolution of the screen, up to the full one (``detail``), in a thread."""

    DRAW_MODES = ("polygon", "line", "measure", "quota", "marker", "crop", "patch", "dem_edit", "probe",
                  "req_polygon", "req_line", "req_point", "reshape", "breakline", "orient_pick", "free_line",
                  "free_polygon", "free_point")
    AREA_MODES = ("crop", "patch", "dem_edit", "area", "chart", "req_polygon")  # drag a box or click a polygon
    REQUEST_MODES = ("req_polygon", "req_line", "req_point")  # the drawing lent to a plugin (request_geometry)
    LINE_MODES = ("req_line", "reshape", "breakline", "free_line")  # click the vertices, double click or Enter to end
    FREE_MODES = ("free_line", "free_polygon", "free_point")  # free drawings (core.free_drawings): free_finished
    VERTEX_PX = 7.0  # vertex editing: how near (screen pixels) a press grabs a vertex or the middle of a side
    SAM_TOOLS = ("tap", "box", "area")

    mouse_world = Signal(float, float, object)  # x, y, z or None
    polygon_finished = Signal(object)  # (N,2) world XY
    crop_finished = Signal(object)  # (N,2) world XY: a polygon or a box drawn with the crop tool
    crop_requested = Signal()  # "crop with the selected polygon" from the selection menu
    patch_finished = Signal(object)  # (N,2) world XY: the area of a patch of the orthomosaic
    patch_requested = Signal()  # "assign photos to the selected polygon" from the selection menu
    dem_edit_finished = Signal(object)  # (N,2) world XY: an area of the DEM to fill again
    dem_edit_requested = Signal()  # "edit the DEM in the selected polygon" from the selection menu
    area_finished = Signal(object)  # (N,2) world XY: an area to measure
    area_requested = Signal()  # "measure the selected polygon" from the selection menu
    chart_finished = Signal(object)  # (N,2) world XY: the area of a colour chart on the orthomosaic
    line_finished = Signal(object, object)
    quota_clicked = Signal(float, float)  # spot height at world x, y
    marker_clicked = Signal(float, float)  # a marker at world x, y (the height from the DEM)
    probe_clicked = Signal(float, float)  # a measuring point at world x, y (elevation, temperature, bands)
    orient_clicked = Signal(float, float)  # a point for Orienta il sistema locale at world x, y (z from the DEM)
    request_finished = Signal(object)  # (N,2) world XY drawn for a request: polygon, line or one point
    request_cancelled = Signal()  # Esc during a request
    vertices_edited = Signal(str, object, object)  # layer, attributes of the unit part (the dict itself), outline (N,2)
    reshape_finished = Signal(object)  # (N,2) world XY: the line of a reshape
    breakline_finished = Signal(object)  # (N,2) world XY: a break line drawn (its kind is the window's)
    # a free drawing (core.free_drawings): kind line | polygon | point, (N, 2) coordinates of the view (the plan's x, y
    # or the (u, v) of the elevation shown)
    free_finished = Signal(str, object)
    feature_double_clicked = Signal(str, dict)  # layer, attributes: a double click on a feature (pan or select)
    context_actions = ()  # QAction of the window, in the menus of the right click
    raster_loaded = Signal()  # a raster, an empty frame or nothing is now shown: layers must be drawn again
    raster_visibility_changed = Signal(bool, float)  # the raster shown or hidden, its opacity (0-1)
    photos_at_point = Signal(float, float)  # filter the photos that see world x, y
    photos_in_area_requested = Signal()  # filter the photos that frame the selected polygon
    sam_click = Signal(float, float, int, bool)  # x, y, label (1 add / 0 remove), True = a new object
    sam_rect = Signal(float, float, float, float)  # world xmin, ymin, xmax, ymax dragged with the box/area tool
    sam_key = Signal(str)  # "accept" (Enter) or "cancel" (Esc)
    measured = Signal(str)
    layers_changed = Signal()
    layer_shown = Signal(str, bool)  # a layer shown or hidden (the pane, a step undone, a plugin): what QGIS gets
    labels_changed = Signal()  # user label visibility changed (save with the chunk)
    feature_clicked = Signal(str, dict)  # layer name, attributes (query in pan mode)
    selection_changed = Signal(int)  # number of selected features
    delete_requested = Signal()  # Delete/Backspace or context menu in select mode
    merge_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.mode = "pan"
        self.kind = None
        self.path: Path | None = None
        self.tr = None  # rasterio Affine of the displayed (decimated) array
        self.z = None  # DEM values at display resolution
        self._clicks: list[QPointF] = []
        self._click_xy: list[tuple[float, float]] = []  # the same points in world coordinates, exact when snapped
        self._rubber: QGraphicsPathItem | None = None
        self.overlays: list = []
        self.layers: dict[str, dict] = {}  # name -> {"kind", "visible", "features": [(item, label_item, attrs)]}
        self.layer_order: list[str] = []
        self.layer_settings: dict[str, dict] = {}
        # the layers unticked in the Layers pane, by name: one drawn again, or drawn later (the project reopened), is
        # hidden from its first feature (the window keeps them with the chunk)
        self.hidden_layers: set[str] = set()
        self.selection: list = []  # graphics items of the selected features
        self._sel_marks: list = []  # highlight items drawn over the selection
        self._band_origin: QPointF | None = None
        self._band = None
        self._selection_shape = "rectangle"
        self._lasso_points: list[QPointF] = []
        self._lasso_item: QGraphicsPathItem | None = None
        self._crop_press_xy = None  # world point of the press that may start a crop box
        self._press_mods = Qt.KeyboardModifier.NoModifier
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # Delete / Esc in select mode
        self.freehand = False  # polygon tool: press, draw, release
        self._stroking = False
        self.snap_vertex = False
        self.snap_segment = False
        self.snap_px = 12.0
        self._snap_cache = None  # (vertices (n, 2), segments (m, 2, 2)) in world coordinates
        self._snap_skip = None  # the feature whose vertices are being moved: not a snapping target
        self._snap_marks: dict = {}
        self._vedit: dict | None = None  # the unit outline whose vertices are being edited
        self._batch = 0  # > 0 inside batch(): one layers_changed at the end
        self._batch_changed = False
        self._inv_of = self._inv = None  # self.tr and its inverse
        self.sam_tool = "tap"  # SAM mode: tap (points), box (one object), area (every object inside)
        self._sam_items: list = []  # preview of the current SAM mask and its prompts
        # full-resolution detail of the visible area (see the class docstring)
        self.detail = True
        self._detail_item: QGraphicsPixmapItem | None = None
        self._detail_key = None  # (source window, output shape) of the detail shown or asked for
        self._detail_gen = 0
        self._src_size = self._base_size = (0, 0)
        self._dem_range: tuple[float, float] | None = None
        self.diff_limit = 0.0
        self.palette = "rdylgn"  # the ramp of a vegetation index (INDEX_PALETTES)
        self.thermal_palette = "iron"  # the ramp of the temperatures (engine.thermal.PALETTES)
        self.thermal_range: tuple[float, float] | None = None  # the user's limits in degrees; None: 2nd-98th percentile
        self._detail_pool = ThreadPoolExecutor(1, thread_name_prefix="raster-detail")
        self._detail_timer = QTimer(self)
        self._detail_timer.setSingleShot(True)
        self._detail_timer.setInterval(120)
        self._detail_timer.timeout.connect(self.update_detail)
        # the raster shown (reduced copy and detail) can be hidden or faded so that the drawings on top can be seen;
        # the choice is kept per raster (kind, file) for the session and comes back when that raster is shown again
        self.raster_title = ""  # its name in the Layer pane ("Ortofoto", "Prospetto «Parete sud»"...)
        self._raster_visible = True
        self._raster_opacity = 1.0
        self._raster_choices: dict[tuple[str, str], tuple[bool, float]] = {}
        # the rasters of other chunks over the one shown (MainWindow, gui.chunk_views.overlay_image): key -> pixmap item
        self.chunk_overlays: dict = {}
        for bar in (self.horizontalScrollBar(), self.verticalScrollBar()):
            bar.valueChanged.connect(self._view_changed)
            bar.rangeChanged.connect(self._view_changed)
        # a notice over the raster (a stale raster, see MainWindow._shown_raster_stale): a child of the viewport, not
        # of the scene, so that loading another raster does not take it away; the window decides after each load
        self._banner = QLabel(self.viewport())
        self._banner.setObjectName("rasterBanner")
        self._banner.setWordWrap(True)
        self._banner.setStyleSheet("QLabel#rasterBanner { background: #fff3cd; color: #3d2f00; padding: 6px; "
                                   "border-bottom: 1px solid #e0c97a; }")
        self._banner.hide()

    def set_banner(self, text: str | None) -> None:
        """A notice fixed at the top of the view, over the raster and the drawings (``None`` or "" hides it). Loading
        or clearing the raster leaves it as it is."""
        if not text:
            self._banner.clear()
            self._banner.hide()
            return
        self._banner.setText(text)
        self._place_banner()
        self._banner.show()
        self._banner.raise_()

    def banner_text(self) -> str:
        """The notice shown at the top of the view; "" when none."""
        return self._banner.text() if not self._banner.isHidden() else ""

    def _place_banner(self) -> None:
        w = self.viewport().width()
        self._banner.setFixedWidth(max(1, w))
        self._banner.adjustSize()
        self._banner.move(0, 0)

    @contextmanager
    def batch(self):
        """Add or remove many features (contour lines, a reloaded drawing) with a single
        ``layers_changed`` at the end, instead of one per feature: the layer pane and the
        QGIS link then update once."""
        self._batch += 1
        try:
            yield self
        finally:
            self._batch -= 1
            if not self._batch and self._batch_changed:
                self._batch_changed = False
                self.layers_changed.emit()

    def _changed(self) -> None:
        if self._batch:
            self._batch_changed = True
        else:
            self.layers_changed.emit()

    # ----------------------------------------------------------- data
    def _empty_scene(self) -> None:
        """Everything on the scene deleted, and with it the layers, the selection and the overlays
        that pointed to its items."""
        had_selection = bool(self.selection)
        self.selection, self._sel_marks, self._band, self._band_origin = [], [], None, None  # deleted by clear()
        self._lasso_points, self._lasso_item = [], None
        self._snap_marks, self._snap_cache, self._stroking = {}, None, False
        self._sam_items = []
        self._detail_item, self._detail_key = None, None
        self._detail_gen += 1  # a detail still being read belongs to the previous raster
        self.pixmap_item = None  # deleted by clear()
        self.chunk_overlays = {}  # deleted by clear()
        self.scene().clear()
        self.overlays, self._clicks, self._click_xy, self._rubber = [], [], [], None
        self.layers, self.layer_order = {}, []
        self._changed()
        if had_selection:
            self.selection_changed.emit(0)

    def clear_raster(self, text: str = "") -> None:
        """No raster to show (a chunk without DEM or orthophoto): the scene emptied as :meth:`load`
        empties it, ``text`` in its place."""
        self._empty_scene()
        self.tr = None
        self._src_size = self._base_size = (0, 0)
        self.raster_title = ""
        self._set_raster_state(True, 1.0)
        if text:
            self.scene().addText(text)
        self.raster_loaded.emit()

    def show_frame(self, bounds, resolution: float, text: str = "") -> None:
        """An empty frame in world coordinates instead of a raster (``bounds`` = xmin, ymin, xmax,
        ymax; ``resolution`` = metres per pixel of the view): layers and overlays of plugins can be
        drawn on it with no orthophoto or DEM (a geophysical grid before the survey has one)."""
        from rasterio.transform import from_origin

        x0, y0, x1, y1 = (float(v) for v in bounds)
        if not (x1 > x0 and y1 > y0) or not resolution > 0:
            raise ValueError("an empty frame needs xmin < xmax, ymin < ymax and a positive resolution")
        self._empty_scene()
        w = max(1, int(np.ceil((x1 - x0) / resolution)))
        h = max(1, int(np.ceil((y1 - y0) / resolution)))
        self.path, self.kind, self.z = None, "frame", None
        self.raster_title = ""  # an empty frame: no background to hide
        self._set_raster_state(True, 1.0)
        self.tr = from_origin(x0, y1, resolution, resolution)
        self._src_size = self._base_size = (w, h)
        self._dem_lookup = None
        self.pixmap_item = None
        frame = self.scene().addRect(QRectF(0, 0, w, h), self._pen("#9aa0a6", 1))
        frame.setZValue(-2)
        frame.setData(NOT_PRINTED, True)
        if text:
            label = self.scene().addText(text)
            label.setPos(4, 4)
            label.setData(NOT_PRINTED, True)
        self.setSceneRect(QRectF(0, 0, w, h))
        self.fit()
        self.raster_loaded.emit()

    def load(self, path: str | Path, kind: str, max_side: int = 6000, bands=None, title: str | None = None) -> None:
        """``path`` shown as ``kind`` ("ortho", "dem", a relief...); ``title``: its name in the Layer pane (by
        default the kind's, :data:`RASTER_TITLES`). Shown or hidden, and faded, as the last time it was shown in
        this session."""
        import rasterio
        from rasterio.enums import Resampling

        self._empty_scene()
        self.path, self.kind = Path(path), kind
        self.raster_title = title or tr(RASTER_TITLES.get(kind, "Raster"))
        with rasterio.open(path) as src:
            f = max(1.0, max(src.width, src.height) / max_side)
            levels = src.overviews(1) if f > 1 else []
            if levels:  # a whole overview level: averaging a larger one took seconds (41000 px orthophoto)
                f = float(min((o for o in levels if o >= f), default=f))
            h, w = int(round(src.height / f)), int(round(src.width / f))
            self.tr = src.transform @ src.transform.scale(src.width / w, src.height / h)
            self._src_size, self._base_size = (src.width, src.height), (w, h)
            if kind in SCALAR_KINDS:
                z = src.read(1, out_shape=(h, w), masked=True,
                             resampling=Resampling.nearest if kind in ("coverage", "aspect") else Resampling.average)
                self.z = z.astype(np.float64).filled(np.nan)
                if kind == "diff":  # a difference of DEMs: diverging colours, the limit for the legend
                    rgba, self.diff_limit = diff_colors(self.z)
                elif kind == "sigma":  # the precision of the DEM: the limit of the colours for the legend
                    rgba, self.diff_limit = sigma_colors(self.z)
                elif kind == "coverage":  # photos framing every cell
                    rgba = coverage_colors(self.z)
                elif kind == "slope":  # degrees
                    rgba, self.diff_limit = slope_colors(self.z)
                elif kind == "aspect":  # degrees from north
                    rgba = aspect_colors(self.z)
                elif kind in RELIEF_KINDS:  # the stretch of the whole raster, also for the detail
                    self._dem_range = relief_limits(self.z, kind)
                    rgba = relief_colors(self.z, kind, self._dem_range)
                elif kind in ("index", "calc"):  # an index, a result of the raster calculator: a ramp between
                    # the percentiles of the whole raster
                    self._dem_range = index_limits(self.z)
                    rgba = index_colors(self.z, self._dem_range, self.palette)
                elif kind == "thermal":  # degrees: the user's range, else the percentiles of the whole raster
                    from ..engine.thermal import colours as thermal_colours, limits as thermal_limits

                    lo_hi = self.thermal_range or (None, None)
                    self._dem_range = thermal_limits(self.z, *lo_hi)
                    rgba = thermal_colours(self.z, self._dem_range, self.thermal_palette)
                elif kind == "thermal_anomaly":  # degrees around zero, diverging
                    rgba, self.diff_limit = diff_colors(self.z)
                elif kind == "zones":  # the classes of a zoning
                    rgba = zone_colors(self.z)
                else:
                    self._dem_range = dem_limits(self.z)
                    rgba = dem_colors(self.z, abs(self.tr.a), self._dem_range)
            elif kind == "reflectance":  # three bands of a float multi-band raster, stretched
                self.z = None
                self._bands = tuple(int(b) for b in (bands or (1, 2, 3)))[:3]
                self._band_limits = band_limits(path, self._bands)
                arr = src.read(list(self._bands), out_shape=(3, h, w), resampling=Resampling.average,
                               masked=True).astype(np.float64).filled(np.nan)
                rgba = stretched_rgba(np.moveaxis(arr, 0, -1), self._band_limits)
            else:
                self.z = None
                n = min(src.count, 4)
                arr = src.read(list(range(1, n + 1)), out_shape=(n, h, w), resampling=Resampling.average)
                arr = np.moveaxis(arr, 0, -1)
                if n == 3:
                    arr = np.dstack([arr, np.full((h, w), 255, np.uint8)])
                elif n < 3:  # grey, as the detail shows it (read_window_rgba)
                    arr = np.dstack([arr[..., 0]] * 3 + [np.full((h, w), 255, np.uint8)])
                rgba = arr.astype(np.uint8)
        self.pixmap_item = _ReducedCopy(QPixmap.fromImage(to_qimage(rgba)))
        self.scene().addItem(self.pixmap_item)
        self.pixmap_item.setZValue(-2)  # the detail (-1) and the drawings go over it
        self._set_raster_state(*self._raster_choices.get(self.raster_key(), (True, 1.0)))
        self.setSceneRect(QRectF(0, 0, w, h))
        self.fit()
        self._view_changed()
        self.raster_loaded.emit()

    def follow_files(self, moved) -> None:
        """The same raster read from ``moved(path)`` from now on (the project saved in another folder): nothing else of
        the view changes."""
        if self.path is not None:
            self.path = Path(moved(self.path))
        self._raster_choices = {(kind, str(moved(path))): v for (kind, path), v in self._raster_choices.items()}

    def raster_rect(self) -> QRectF:
        """The raster (or the empty frame) shown, in scene pixels."""
        w, h = self._base_size
        return QRectF(0, 0, w, h) if w and h else QGraphicsView.sceneRect(self)

    def sceneRect(self) -> QRectF:  # noqa: N802 - Qt's name
        """The raster shown, in its pixels (:meth:`raster_rect`): what the window and the plugins size their arrays and
        overlays from. The area Qt lets the view scroll over can be larger - the rasters of other chunks beyond it
        (:meth:`set_chunk_overlay`), at most one raster size on each side - and is not this."""
        return self.raster_rect() if self._base_size[0] and self._base_size[1] else QGraphicsView.sceneRect(self)

    def _update_scroll_rect(self) -> None:
        """The area the view scrolls over: the raster and the visible rasters of other chunks, bounded to the raster
        grown by its own size on each side; back to the raster when they are hidden or removed."""
        base = self.raster_rect()
        rect = QRectF(base)
        for item in self.chunk_overlays.values():
            if item.isVisible():
                rect = rect.united(item.mapRectToScene(item.boundingRect()))
        rect = rect.intersected(base.adjusted(-base.width(), -base.height(), base.width(), base.height()))
        QGraphicsView.setSceneRect(self, rect)

    # ----------------------------------------------------------- rasters of other chunks
    def set_chunk_overlay(self, key, rgba: np.ndarray, affine, opacity: float = 0.6, shown: bool = True) -> None:
        """The raster of another chunk over the one shown, under the drawings: ``rgba`` ``(H, W, 4)`` uint8 and
        ``affine`` (a rasterio Affine) from its pixels to the world of the view; replaces the one of ``key``."""
        from PySide6.QtGui import QTransform

        self.remove_chunk_overlay(key)
        if self.tr is None:
            return
        a = (~self.tr) @ affine  # its pixels -> pixels of the view
        item = QGraphicsPixmapItem(QPixmap.fromImage(to_qimage(rgba)))
        item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        item.setTransform(QTransform(a.a, a.d, a.b, a.e, a.c, a.f))
        item.setZValue(-0.6)  # over the raster and its detail, under the overlays of the plugins and the drawings
        item.setOpacity(min(max(float(opacity), 0.0), 1.0))
        item.setVisible(bool(shown))
        self.scene().addItem(item)
        self.chunk_overlays[key] = item
        self._update_scroll_rect()  # the view can be moved over it, also beyond the raster (a chunk not aligned yet)

    def set_chunk_overlay_state(self, key, shown: bool | None = None, opacity: float | None = None) -> None:
        item = self.chunk_overlays.get(key)
        if item is None:
            return
        if shown is not None and bool(shown) != item.isVisible():
            item.setVisible(bool(shown))
            self._update_scroll_rect()
        if opacity is not None:
            item.setOpacity(min(max(float(opacity), 0.0), 1.0))

    def remove_chunk_overlay(self, key) -> None:
        item = self.chunk_overlays.pop(key, None)
        if item is not None and item.scene() is self.scene():
            self.scene().removeItem(item)
            self._update_scroll_rect()

    # ----------------------------------------------------------- the raster shown or hidden
    def has_raster(self) -> bool:
        """A raster is shown (not an empty frame, not nothing): it can be hidden and faded."""
        return self.pixmap_item is not None

    def raster_key(self) -> tuple[str, str] | None:
        """The raster shown for the choices kept in the session: its kind and its file (an elevation is its own
        file); None for an empty frame or nothing."""
        if not self.has_raster() or self.path is None:
            return None
        return str(self.kind), str(self.path)

    @property
    def raster_visible(self) -> bool:
        return self._raster_visible

    @property
    def raster_opacity(self) -> float:
        return self._raster_opacity

    def set_raster_visible(self, visible: bool) -> None:
        """The raster shown (``True``) or hidden: the drawings stay, on the neutral background of the theme. Nothing
        happens without a raster (an empty frame has nothing to hide)."""
        if self.has_raster():
            self._set_raster_state(bool(visible), self._raster_opacity, remember=True)

    def set_raster_opacity(self, opacity: float) -> None:
        """The opacity of the raster, 0 (transparent) to 1."""
        if self.has_raster():
            self._set_raster_state(self._raster_visible, min(max(float(opacity), 0.0), 1.0), remember=True)

    def _set_raster_state(self, visible: bool, opacity: float, remember: bool = False) -> None:
        changed = (visible, opacity) != (self._raster_visible, self._raster_opacity)
        self._raster_visible, self._raster_opacity = visible, opacity
        if remember and self.raster_key() is not None:
            self._raster_choices[self.raster_key()] = (visible, opacity)
        for item in (self.pixmap_item, self._detail_item):
            if item is not None:
                item.setOpacity(opacity)
        if self.pixmap_item is not None:
            self.pixmap_item.setVisible(visible)
        if not visible:  # nothing read for a raster nobody sees; a detail being read is dropped
            self._detail_timer.stop()
            self._detail_gen += 1
            self._detail_key = None
            if self._detail_item is not None:
                self._detail_item.setVisible(False)
        elif changed:
            self._view_changed()
        self._update_hole()
        self.refresh_background()
        if changed and remember:
            self.raster_visibility_changed.emit(visible, opacity)

    def refresh_background(self) -> None:
        """The background of the view: dark grey behind a raster shown at full opacity; the neutral background of the
        theme (:data:`.theme.LIGHT` / ``DARK`` ``canvas_off``) behind a hidden or faded raster, so that the drawings
        read on it. Called again when the theme changes."""
        from . import theme

        off = self.has_raster() and (not self._raster_visible or self._raster_opacity < 1.0)
        self.setBackgroundBrush(QColor(theme.tokens()["canvas_off"] if off else VIEW_BACKGROUND))

    # ----------------------------------------------------------- full-resolution detail
    def _view_changed(self, *_args) -> None:
        if self.detail and self.tr is not None and self.path is not None and self._raster_visible:
            self._detail_timer.start()  # once the zoom or the panning pauses

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        if not self._banner.isHidden():
            self._place_banner()
        self._view_changed()

    def _detail_request(self):
        """(source window, output shape, scene rect) of the detail the view needs now, or None
        when the reduced copy is fine enough (zoomed out, or a small raster)."""
        if self.tr is None or self.path is None or not self._base_size[0]:
            return None
        (sw, sh), (bw, bh) = self._src_size, self._base_size
        fx, fy = sw / bw, sh / bh  # source pixels in a pixel of the reduced copy
        dpr = max(float(self.devicePixelRatioF()), 1.0)
        screen = abs(self.transform().m11()) * dpr  # screen pixels per pixel of the reduced copy
        if screen * 0.8 <= 1.0 or max(fx, fy) <= 1.0:
            return None  # the reduced copy already has a pixel per screen pixel
        vis = self.mapToScene(self.viewport().rect()).boundingRect()
        m = 0.25 * max(vis.width(), vis.height())  # a margin: short pans need no new reading
        rect = vis.adjusted(-m, -m, m, m).intersected(self.raster_rect())
        if rect.isEmpty():
            return None
        c0, r0 = max(int(np.floor(rect.left() * fx)), 0), max(int(np.floor(rect.top() * fy)), 0)
        c1, r1 = min(int(np.ceil(rect.right() * fx)), sw), min(int(np.ceil(rect.bottom() * fy)), sh)
        if c1 <= c0 or r1 <= r0:
            return None
        # source pixels per screen pixel: never finer than the file
        step = max(1.0, min(fx, fy) / screen)
        ow, oh = max(1, int(np.ceil((c1 - c0) / step))), max(1, int(np.ceil((r1 - r0) / step)))
        scene = QRectF(c0 / fx, r0 / fy, (c1 - c0) / fx, (r1 - r0) / fy)
        return (c0, r0, c1 - c0, r1 - r0), (oh, ow), scene

    def update_detail(self, wait: bool = False) -> None:
        """Read the visible part of the raster again at the resolution of the screen (in a
        thread; ``wait`` reads it here, for tests and snapshots). Nothing is read while the raster is hidden."""
        req = self._detail_request() if self._raster_visible else None
        if req is None:
            if self._detail_item is not None:
                self._detail_item.setVisible(False)
            self._detail_key = None
            self._update_hole()
            return
        window, shape, scene = req
        if self._detail_key is not None:
            (kc, kr, kw, kh), kshape = self._detail_key
            inside = kc <= window[0] and kr <= window[1] and kc + kw >= window[0] + window[2] \
                and kr + kh >= window[1] + window[3]
            same_step = abs(np.log((kw / kshape[1]) / (window[2] / shape[1]))) < 0.35
            if inside and same_step:
                return  # what is shown (or being read) already covers this view
        self._detail_key = (window, shape)
        self._detail_gen += 1
        job = (self._detail_gen, str(self.path), self.kind, window, shape, scene, self._dem_range,
               self.diff_limit, getattr(self, "_bands", None), getattr(self, "_band_limits", None),
               self.thermal_palette if self.kind == "thermal" else self.palette)
        if wait:
            self._show_detail(*self._read_detail(job))
        else:
            self._detail_pool.submit(self._read_detail_async, self._read_detail, job, sender(self._show_detail))

    def read_raster(self, window, shape, overview: int | None = None) -> np.ndarray:
        """RGBA ``(h, w, 4)`` of a window of the file shown (of one of its overviews) at ``shape``, with the colours and
        the limits of the whole, as the detail (:func:`read_window_rgba`): for a print, part by part."""
        kind = self.kind if self.kind in SCALAR_KINDS or self.kind == "reflectance" else "ortho"
        fill = None
        if kind == "dem" and self.z is not None and np.isfinite(self.z).any():
            fill = float(np.nanmean(self.z))
        return read_window_rgba(self.path, kind, window, shape, self._dem_range, self.diff_limit,
                                bands=getattr(self, "_bands", None), limits=getattr(self, "_band_limits", None),
                                palette=self.thermal_palette if kind == "thermal" else self.palette,
                                overview=overview, fill=fill)

    def editing_items(self) -> list:
        """What the tools draw over the view - selection, snapping, rubber bands, vertices, SAM preview: never printed."""
        items = [*self._sel_marks, *self._sam_items, *self._snap_marks.values(), self._rubber, self._band,
                 self._lasso_item, *((self._vedit or {}).get("marks") or [])]
        return [it for it in items if it is not None and shiboken6.isValid(it)]

    @staticmethod
    def _read_detail(job):
        gen, path, kind, window, shape, scene, dem_range, diff_limit, bands, limits, palette = job
        kind = kind if kind in SCALAR_KINDS or kind == "reflectance" else "ortho"
        rgba = read_window_rgba(path, kind, window, shape, dem_range, diff_limit, bands=bands, limits=limits,
                                palette=palette)
        return gen, to_qimage(rgba), scene

    @staticmethod
    def _read_detail_async(read, job, send) -> None:
        """In the pool, which never holds the view (:mod:`.relay`)."""
        try:
            result = read(job)
        except Exception:  # pragma: no cover - a file replaced while reading: the next view change retries
            return
        send(*result)

    def _show_detail(self, gen: int, image, scene: QRectF) -> None:
        if gen != self._detail_gen or self.tr is None or not self._raster_visible:
            return  # an older request, another raster, or a raster hidden meanwhile
        pix = QPixmap.fromImage(image)
        if self._detail_item is None or self._detail_item.scene() is not self.scene():
            self._detail_item = self.scene().addPixmap(pix)
            self._detail_item.setZValue(-1)
            self._detail_item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
            self._detail_item.setOpacity(self._raster_opacity)
        else:
            self._detail_item.setPixmap(pix)
        self._detail_item.setPos(scene.topLeft())
        self._detail_item.setTransform(QTransform.fromScale(scene.width() / max(image.width(), 1),
                                                            scene.height() / max(image.height(), 1)))
        self._detail_item.setVisible(True)
        self._update_hole()

    def _update_hole(self) -> None:
        """The reduced copy left out where the detail is drawn while the raster is faded (:class:`_ReducedCopy`)."""
        base = self.pixmap_item
        if not isinstance(base, _ReducedCopy):
            return
        detail = self._detail_item
        hole = None
        if (detail is not None and detail.scene() is self.scene() and detail.isVisible()
                and self._raster_opacity < 1.0):
            hole = detail.mapRectToScene(detail.boundingRect())
        if hole != base.hole:
            base.hole = hole
            base.update()

    def detail_resolution(self) -> float | None:
        """Ground size of a pixel of the detail shown (world units), None without detail."""
        if self._detail_item is None or not self._detail_item.isVisible() or self._detail_key is None:
            return None
        (_c, _r, width, _h), (_oh, ow) = self._detail_key
        return abs(self.tr.a) * self._base_size[0] / self._src_size[0] * width / ow

    def set_dem(self, path: str | Path) -> None:
        """Elevations for the cursor readout while showing the orthomosaic."""
        import rasterio
        from rasterio.enums import Resampling

        if self.tr is None:
            return
        with rasterio.open(path) as src:
            w = int(self.raster_rect().width())
            h = int(self.raster_rect().height())
            z = src.read(1, out_shape=(max(1, h // 4), max(1, w // 4)), resampling=Resampling.average, masked=True)
            self._dem_lookup = (z.filled(np.nan).astype(float), src.transform @ src.transform.scale(
                src.width / max(1, w // 4), src.height / max(1, h // 4)))

    def clear_dem(self) -> None:
        """No elevations for the cursor readout from :meth:`set_dem` (a raster whose heights are not those of that DEM:
        a merged orthophoto)."""
        self._dem_lookup = None

    def world(self, p: QPointF) -> tuple[float, float]:
        x, y = _apply(self.tr, p.x(), p.y())
        return float(x), float(y)

    def _inverse(self):
        """World -> pixel transform of the displayed raster (cached: inverting it for every
        vertex of thousands of contour lines took seconds)."""
        if self._inv_of is not self.tr:
            self._inv_of, self._inv = self.tr, ~self.tr
        return self._inv

    def scene_pt(self, x: float, y: float) -> QPointF:
        c, r = _apply(self._inverse(), x, y)
        return QPointF(c, r)

    def elevation(self, x: float, y: float) -> float | None:
        if self.z is not None:
            c, r = _apply(self._inverse(), x, y)
            arr = self.z
        elif getattr(self, "_dem_lookup", None) is not None:
            arr, t = self._dem_lookup
            c, r = _apply(~t, x, y)
        else:
            return None
        r, c = int(r), int(c)
        if 0 <= r < arr.shape[0] and 0 <= c < arr.shape[1] and np.isfinite(arr[r, c]):
            return float(arr[r, c])
        return None

    # ----------------------------------------------------------- overlays and layers
    # Everything drawn on the raster belongs to a named layer (units, section traces, contour
    # lines, spot heights...). Layers can be hidden, zoomed to, removed, and their features
    # carry attributes shown when clicked in navigation mode.
    def _layer(self, name: str, kind: str) -> dict:
        lay = self.layers.get(name)
        if lay is None:
            lay = {"kind": kind, "visible": name not in self.hidden_layers, "features": [],
                   "labels_visible": self.layer_settings.get(name, {}).get("labels_visible", True)}
            self.layers[name] = lay
            self.layer_order.append(name)
        return lay

    def _register(self, layer: str, kind: str, item, label_item, attrs: dict | None) -> None:
        lay = self._layer(layer, kind)
        attrs = dict(attrs or {})  # the same dict is shared with the item: edits are visible everywhere
        attrs.setdefault("_default_label", label_item.text() if label_item is not None else "")
        overrides = self.layer_settings.get(layer, {}).get("label_overrides", {})
        override = overrides.get(self._label_key(attrs)) if overrides else None
        if override is not None:
            attrs["etichetta"] = override
            if label_item is None:
                label_item = self._new_feature_label(item, kind)
            label_item.setText(override)
        item.setData(0, layer)
        item.setData(1, attrs)
        if label_item is not None:
            self._style_label(label_item, layer, kind, item)
        lay["features"].append((item, label_item, attrs))
        self._snap_cache = None
        for it in (item, label_item):
            if it is not None:
                it.setVisible(lay["visible"] and (it is item or lay["labels_visible"]))
                self.overlays.append(it)
        self._changed()

    def add_polygon(self, xy, label: str = "", color: str = "#ff3030", fill_alpha: int = 50,
                    layer: str = "Unita' stratigrafiche", attrs: dict | None = None, halo: str | None = None):
        """A polygon of ``layer``; ``halo``: a wider outline of that colour behind it, so a dark line still reads
        on a dark or busy raster (the stones on an elevation). The halo follows its polygon (shown, hidden, removed)
        and is never picked."""
        path = polyline_path([self.scene_pt(x, y) for x, y in xy], close=True)
        item = self.scene().addPath(path, self._pen(color, 2))
        if halo:
            back = QGraphicsPathItem(path, item)
            back.setPen(self._pen(halo, 5))
            back.setFlag(back.GraphicsItemFlag.ItemStacksBehindParent)
            back.setData(NOT_PICKED, True)
        c = QColor(color)
        c.setAlpha(fill_alpha)
        item.setBrush(QBrush(c))
        t = None
        if label:
            t = QGraphicsSimpleTextItem(label)
            t.setBrush(QColor("white"))
            t.setFont(QFont(self.font().family(), 11, QFont.Weight.Bold))
            t.setFlag(t.GraphicsItemFlag.ItemIgnoresTransformations)
            t.setPos(path.boundingRect().center())
            self.scene().addItem(t)
        self._register(layer, "polygon", item, t, {"etichetta": label, **(attrs or {}),
                                                     "_geom": ("Polygon", [[float(x), float(y)] for x, y in xy])})
        return item

    def add_line(self, xy, color: str = "#ffd000", label: str = "", layer: str = "Linee", attrs: dict | None = None,
                 width: float = 2.5, dash: bool = False):
        xy = np.asarray(xy, float)[:, :2]
        inv = self._inverse()  # all the vertices at once: contour layers have hundreds of thousands
        cols = inv.a * xy[:, 0] + inv.b * xy[:, 1] + inv.c
        rows = inv.d * xy[:, 0] + inv.e * xy[:, 1] + inv.f
        pts = [QPointF(c, r) for c, r in zip(cols.tolist(), rows.tolist())]
        path = QPainterPath()
        path.addPolygon(QPolygonF(pts))  # an open subpath
        pen = self._pen(color, width)
        if dash:
            pen.setStyle(Qt.PenStyle.DashLine)
        item = self.scene().addPath(path, pen)
        t = None
        if label:
            t = QGraphicsSimpleTextItem(label)
            t.setBrush(QColor(color))
            t.setFlag(t.GraphicsItemFlag.ItemIgnoresTransformations)
            t.setPos(pts[0])
            self.scene().addItem(t)
        self._register(layer, "line", item, t, {"etichetta": label, **(attrs or {}), "_geom": ("LineString", xy.tolist())})
        return item

    def add_segments(self, segments, color: str = "#8d6e63", layer: str = "Segmenti", attrs: dict | None = None,
                     width: float = 1.0):
        """Many segments ((n, 2, 2) world XY: the edges of a TIN) as one feature of ``layer``, one path: drawn and
        hidden at once, below the drawings (over the raster), no geometry of their own for snapping or QGIS, never
        picked by a click, a query or a box or lasso selection (:data:`NOT_PICKED`)."""
        seg = np.asarray(segments, float).reshape(-1, 2, 2)
        inv = self._inverse()
        cols = inv.a * seg[..., 0] + inv.b * seg[..., 1] + inv.c
        rows = inv.d * seg[..., 0] + inv.e * seg[..., 1] + inv.f
        item = SegmentsItem(np.stack([cols, rows], axis=-1), self._pen(color, width))
        self.scene().addItem(item)
        item.setZValue(-0.5)  # the raster is at -2 and -1, the drawings at 0: the units stay on top
        item.setData(NOT_PICKED, True)
        self._register(layer, "line", item, None, {"etichetta": "", **(attrs or {})})
        return item

    def add_dots(self, xy, color: str = "#00a5e0", layer: str = "Punti", attrs: dict | None = None,
                 size: float = 5.0):
        """Many points ((n, 2) world XY: the cells of the edge of the water read for its level) as one feature of
        ``layer``, painted with one call (:class:`SegmentsItem` without segments): drawn and hidden at once, over the
        raster, never picked (:data:`NOT_PICKED`), no geometry of their own for QGIS."""
        xy = np.asarray(xy, float).reshape(-1, 2)
        inv = self._inverse()
        cols = inv.a * xy[:, 0] + inv.b * xy[:, 1] + inv.c
        rows = inv.d * xy[:, 0] + inv.e * xy[:, 1] + inv.f
        dot = QPen(QColor(color), size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        dot.setCosmetic(True)
        item = SegmentsItem(np.zeros((0, 2, 2)), dot, dots=np.column_stack([cols, rows]), dot_pen=dot)
        self.scene().addItem(item)
        item.setZValue(-0.5)
        item.setData(NOT_PICKED, True)
        self._register(layer, "point", item, None, {"etichetta": "", **(attrs or {})})
        return item

    def add_point(self, x: float, y: float, color: str = "#30ff60", label: str = "", layer: str = "Punti",
                  attrs: dict | None = None):
        mark = QGraphicsEllipseItem(-5, -5, 10, 10)
        mark.setPos(self.scene_pt(x, y))
        mark.setFlag(mark.GraphicsItemFlag.ItemIgnoresTransformations)
        mark.setBrush(QColor(color))
        mark.setPen(self._pen("white", 1))
        self.scene().addItem(mark)
        t = None
        if label:
            t = QGraphicsSimpleTextItem(label)
            t.setBrush(QColor(color))
            t.setFlag(t.GraphicsItemFlag.ItemIgnoresTransformations)
            t.setPos(self.scene_pt(x, y))
            self.scene().addItem(t)
        self._register(layer, "point", mark, t, {"etichetta": label, "x": round(x, 3), "y": round(y, 3),
                                                   **(attrs or {}), "_geom": ("Point", [float(x), float(y)])})
        return mark

    def set_feature_attribute(self, name: str, index: int, key: str, value, *, remember_label: bool = True) -> dict | None:
        """Change one attribute of a feature; ``etichetta`` also changes the label on the map."""
        lay = self.layers.get(name)
        if lay is None or not 0 <= index < len(lay["features"]):
            return None
        item, label_item, attrs = lay["features"][index]
        attrs[key] = value
        item.setData(1, attrs)
        if key == "etichetta":
            text = str(value) if value is not None else ""
            attrs[key] = text
            if label_item is None:
                label_item = self._new_feature_label(item, lay["kind"])
                lay["features"][index] = (item, label_item, attrs)
                self.overlays.append(label_item)
            label_item.setText(text)
            label_item.setVisible(lay["visible"] and lay["labels_visible"])
            settings = self.layer_settings.setdefault(name, {})
            overrides = settings.setdefault("label_overrides", {})
            if remember_label:
                overrides[self._label_key(attrs)] = text
            else:
                overrides.pop(self._label_key(attrs), None)
                attrs["_default_label"] = text
        self._changed()
        return attrs

    @staticmethod
    def _label_key(attrs: dict) -> str:
        """Stable feature identity; geometry is a fallback for imported anonymous features."""
        for key in ("ppg_id", "_label_id"):
            if attrs.get(key) is not None:
                return f"{key}:{attrs[key]}"
        return hashlib.sha256(json.dumps(attrs.get("_geom"), sort_keys=True).encode()).hexdigest()

    def _new_feature_label(self, item, kind: str):
        label = QGraphicsSimpleTextItem()
        color = "white" if kind == "polygon" else (
            item.brush().color() if kind == "point" else item.pen().color())
        label.setBrush(QColor(color))
        label.setFlag(label.GraphicsItemFlag.ItemIgnoresTransformations)
        if kind == "polygon":
            label.setFont(QFont(self.font().family(), 11, QFont.Weight.Bold))
        label.setPos(item.mapToScene(item.boundingRect().center()))
        self.scene().addItem(label)
        layer = item.data(0)
        if layer:
            self._style_label(label, layer, kind, item)
        return label

    def label_style(self, name: str) -> dict:
        """The style of the labels of a layer: its own keys over :data:`LABEL_STYLE_DEFAULT`."""
        own = (self.layer_settings.get(name) or {}).get("label_style") or {}
        return {**LABEL_STYLE_DEFAULT, **{k: v for k, v in own.items() if k in LABEL_STYLE_KEYS}}

    def _style_label(self, label, layer: str, kind: str, item) -> None:
        """Font, colour and halo of one label, from the style of its layer (defaults by kind)."""
        style = self.label_style(layer)
        polygon = kind == "polygon"
        font = QFont(style["font"] or self.font().family())
        size = style["size"] or (11 if polygon else self.font().pointSizeF())
        font.setPointSizeF(float(size) if size and size > 0 else 11.0)
        bold = polygon if style["bold"] is None else bool(style["bold"])
        font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
        font.setItalic(bool(style["italic"]))
        label.setFont(font)
        if style["color"]:
            colour = QColor(style["color"])
        elif polygon:
            colour = QColor("white")
        else:
            colour = item.brush().color() if kind == "point" else item.pen().color()
        label.setBrush(colour)
        if style["halo"]:
            pen = QPen(QColor(style["halo_color"] or "#000000"))
            pen.setWidthF(max(0.1, float(style["halo_width"] or 1.5)))
            label.setPen(pen)
        else:
            label.setPen(QPen(Qt.PenStyle.NoPen))

    def set_layer_label_style(self, name: str | None, style: dict | None) -> None:
        """The style of the labels of layer ``name`` (every layer when None); ``style`` None or empty
        puts back the default. Saved with the layer settings of the chunk, undone with Modifica > Annulla."""
        names = [n for n in self.layer_order if n in self.layers] if name is None else [name]
        clean = {k: v for k, v in (style or {}).items() if k in LABEL_STYLE_KEYS and v != LABEL_STYLE_DEFAULT[k]}
        for n in names:
            settings = self.layer_settings.setdefault(n, {})
            if clean:
                settings["label_style"] = dict(clean)
            else:
                settings.pop("label_style", None)
            self._restyle_layer(n)
        self.labels_changed.emit()
        self._changed()

    def _restyle_layer(self, name: str) -> None:
        lay = self.layers.get(name)
        if lay is None:
            return
        for item, label, _attrs in lay["features"]:
            if label is not None:
                self._style_label(label, name, lay["kind"], item)

    def set_layer_labels_visible(self, name: str, visible: bool) -> None:
        lay = self.layers.get(name)
        if lay is None:
            return
        lay["labels_visible"] = bool(visible)
        self.layer_settings.setdefault(name, {})["labels_visible"] = bool(visible)
        for _item, label, _attrs in lay["features"]:
            if label is not None:
                label.setVisible(lay["visible"] and bool(visible))
        self.labels_changed.emit()
        self._changed()

    def restore_layer_settings(self, settings: dict) -> None:
        """Replace chunk preferences without treating project loading as a user edit."""
        self.layer_settings = deepcopy(settings or {})
        for name, lay in self.layers.items():
            lay["labels_visible"] = self.layer_settings.get(name, {}).get("labels_visible", True)
            for index, (item, label, attrs) in enumerate(lay["features"]):
                overrides = self.layer_settings.get(name, {}).get("label_overrides", {})
                override = (overrides.get(self._label_key(attrs), attrs.get("_default_label", ""))
                            if overrides else attrs.get("_default_label", ""))
                if override is not None:
                    attrs["etichetta"] = override
                    if label is None:
                        label = self._new_feature_label(item, lay["kind"])
                        lay["features"][index] = (item, label, attrs)
                        self.overlays.append(label)
                    label.setText(override)
                    item.setData(1, attrs)
                if label is not None:
                    label.setVisible(lay["visible"] and lay["labels_visible"])
            self._restyle_layer(name)

    def features(self, name: str) -> list[dict]:
        """Attribute dicts (with the hidden ``_geom``) of a layer, in drawing order."""
        lay = self.layers.get(name)
        return [attrs for _i, _l, attrs in lay["features"]] if lay else []

    def set_layer_visible(self, name: str, visible: bool) -> None:
        lay = self.layers.get(name)
        if lay is None:
            return
        changed = bool(lay.get("visible", True)) != bool(visible)
        lay["visible"] = bool(visible)
        (self.hidden_layers.discard if visible else self.hidden_layers.add)(name)
        self._snap_cache = None
        for item, label_item, _ in lay["features"]:
            item.setVisible(visible)
            if label_item is not None:
                label_item.setVisible(visible and lay["labels_visible"])
        if changed:
            self.layer_shown.emit(name, bool(visible))

    def remove_layer(self, name: str) -> None:
        lay = self.layers.pop(name, None)
        if lay is None:
            return
        self.layer_order.remove(name)
        self._snap_cache = None
        gone = {id(f[0]) for f in lay["features"]}
        if any(id(it) in gone for it in self.selection):
            self.select_items([it for it in self.selection if id(it) not in gone])
        for item, label_item, _ in lay["features"]:
            for it in (item, label_item):
                if it is None or not shiboken6.isValid(it):  # deleted with its scene
                    continue
                if it.scene() is self.scene():
                    self.scene().removeItem(it)
                if it in self.overlays:
                    self.overlays.remove(it)
        self._changed()

    def layer_rect(self, name: str) -> QRectF | None:
        lay = self.layers.get(name)
        if not lay or not lay["features"]:
            return None
        rect = QRectF()
        for item, _, _ in lay["features"]:
            rect = rect.united(item.sceneBoundingRect())
        return rect

    def zoom_to(self, rect: QRectF | None, margin: float = 0.25) -> None:
        if rect is None or rect.isNull():
            return
        m = max(rect.width(), rect.height(), 20) * margin
        self.fitInView(rect.adjusted(-m, -m, m, m), Qt.AspectRatioMode.KeepAspectRatio)

    def zoom_to_layer(self, name: str) -> None:
        self.zoom_to(self.layer_rect(name))

    def zoom_to_feature(self, name: str, index: int) -> None:
        lay = self.layers.get(name)
        if lay and 0 <= index < len(lay["features"]):
            self.zoom_to(lay["features"][index][0].sceneBoundingRect())

    def feature_at(self, scene_pos: QPointF, radius_px: float = 8.0):
        """(layer, attributes) of the topmost visible feature under a scene position."""
        r = radius_px / max(self.transform().m11(), 1e-9)
        area = QRectF(scene_pos.x() - r, scene_pos.y() - r, 2 * r, 2 * r)
        for it in self.scene().items(area):
            layer = it.data(0)
            if layer and it.isVisible() and not it.data(NOT_PICKED):
                lay = self.layers.get(layer, {"features": []})
                idx = next((i for i, f in enumerate(lay["features"]) if f[0] is it), -1)
                attrs = dict(it.data(1) or {})
                attrs["_index"] = idx
                return layer, attrs
        return None

    def clear_overlays(self) -> None:
        self.clear_selection()
        if self._vedit is not None:  # its feature goes with the overlays
            self._vedit_clear()
            self._vedit = None
        self._snap_cache = None
        for it in self.overlays:
            self.scene().removeItem(it)
        self.overlays = []
        self.layers, self.layer_order = {}, []
        self._changed()

    # ----------------------------------------------------------- SAM preview
    def show_sam_preview(self, geom=None, points=None, box=None) -> None:
        """The SAM mask being edited (dashed, not a layer feature yet) with its prompts:
        ``points`` = [(x, y, label)], ``box`` = (xmin, ymin, xmax, ymax), world coordinates."""
        self.clear_sam_preview()
        if self.tr is None:
            return
        pen = self._pen("#00e5ff", 2.0)
        pen.setStyle(Qt.PenStyle.DashLine)
        if geom is not None and not geom.is_empty:
            path = QPainterPath()
            for g in getattr(geom, "geoms", [geom]):
                for ring in [g.exterior, *g.interiors]:
                    # a ring of shapely is closed already: one call per ring
                    path.addPolygon(QPolygonF([self.scene_pt(x, y) for x, y in np.asarray(ring.coords)[:, :2]]))
            item = self.scene().addPath(path, pen, QBrush(QColor(0, 229, 255, 60)))
            item.setZValue(9000)
            self._sam_items.append(item)
        if box is not None:
            x0, y0, x1, y1 = box
            item = self.scene().addRect(QRectF(self.scene_pt(x0, y1), self.scene_pt(x1, y0)).normalized(), pen)
            item.setZValue(9001)
            self._sam_items.append(item)
        for x, y, label in points or []:
            mark = QGraphicsEllipseItem(-5, -5, 10, 10)
            mark.setPos(self.scene_pt(x, y))
            mark.setFlag(mark.GraphicsItemFlag.ItemIgnoresTransformations)
            mark.setBrush(QColor("#30ff60" if label else "#ff3030"))
            mark.setPen(self._pen("white", 1))
            mark.setZValue(9002)
            self.scene().addItem(mark)
            self._sam_items.append(mark)

    def clear_sam_preview(self) -> None:
        for it in self._sam_items:
            if it.scene() is self.scene():
                self.scene().removeItem(it)
        self._sam_items = []

    def visible_world_bounds(self) -> tuple[float, float, float, float] | None:
        """World extent of what the view shows, within the raster."""
        if self.tr is None:
            return None
        rect = self.mapToScene(self.viewport().rect()).boundingRect().intersected(self.raster_rect())
        if rect.isEmpty():
            rect = self.raster_rect()
        x0, y0 = self.world(rect.bottomLeft())
        x1, y1 = self.world(rect.topRight())
        return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)

    def set_mode(self, mode: str) -> None:
        if self._vedit is not None:
            self.end_vertex_edit(commit=True)
        if mode != "select" and self.selection:
            self.clear_selection()
        if mode != "sam":
            self.clear_sam_preview()
        self.mode = mode
        self._clicks, self._click_xy = [], []
        self._stroking = False
        self._show_snap(None, None)
        if self._rubber is not None:
            self.scene().removeItem(self._rubber)
            self._rubber = None
        self._end_band()
        self._end_lasso()
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag if mode == "pan" else QGraphicsView.DragMode.NoDrag)
        cursor = {"pan": Qt.CursorShape.OpenHandCursor,
                  "select": Qt.CursorShape.CrossCursor if self.selection_shape == "freehand"
                            else Qt.CursorShape.ArrowCursor}
        self.viewport().setCursor(cursor.get(mode, Qt.CursorShape.CrossCursor))

    # ----------------------------------------------------------- snapping
    def _snap_data(self):
        """Vertices and segments of the visible layers, in world coordinates (cached)."""
        if self._snap_cache is None:
            verts, segs = [], []
            for lay in self.layers.values():
                if not lay["visible"]:
                    continue
                for item, _label, attrs in lay["features"]:
                    gtype, coords = attrs.get("_geom", (None, None))
                    if gtype is None or item is self._snap_skip:
                        continue
                    if gtype == "Point":
                        verts.append(np.asarray([coords], float)[:, :2])
                        continue
                    c = np.asarray(coords, float)[:, :2]
                    if gtype == "Polygon" and len(c) > 2 and not np.allclose(c[0], c[-1], rtol=0.0, atol=1e-9):
                        c = np.vstack([c, c[:1]])
                    verts.append(c)
                    if len(c) >= 2:
                        segs.append(np.stack([c[:-1], c[1:]], axis=1))
            self._snap_cache = (np.vstack(verts) if verts else np.zeros((0, 2)),
                                np.vstack(segs) if segs else np.zeros((0, 2, 2)))
        return self._snap_cache

    def snap(self, scene_pos: QPointF):
        """``(position, kind)``: the nearest vertex (preferred) or point on a segment within
        ``snap_px`` screen pixels, ``kind`` "vertex"/"segment"; the position itself otherwise."""
        pos, kind, _xy = self.snap_world(scene_pos)
        return pos, kind

    def snap_world(self, scene_pos: QPointF):
        """:meth:`snap` plus the world coordinates of the result: those of the vertex or of the
        point on the segment exactly (a round trip through the view would move them by a
        fraction of a nanometre, enough to leave a gap between units that share an edge)."""
        p = np.array(self.world(scene_pos))
        if self.tr is None or not (self.snap_vertex or self.snap_segment):
            return scene_pos, None, (float(p[0]), float(p[1]))
        tol = self.snap_px / max(self.transform().m11(), 1e-12) * abs(self.tr.a)  # screen px -> world units
        verts, segs = self._snap_data()
        if self.snap_vertex and len(verts):
            d = np.hypot(*(verts - p).T)
            i = int(np.argmin(d))
            if d[i] <= tol:
                return self.scene_pt(*verts[i]), "vertex", (float(verts[i][0]), float(verts[i][1]))
        if self.snap_segment and len(segs):
            a, b = segs[:, 0], segs[:, 1]
            near = ((np.minimum(a[:, 0], b[:, 0]) - tol <= p[0]) & (p[0] <= np.maximum(a[:, 0], b[:, 0]) + tol)
                    & (np.minimum(a[:, 1], b[:, 1]) - tol <= p[1]) & (p[1] <= np.maximum(a[:, 1], b[:, 1]) + tol))
            if near.any():
                a, b = a[near], b[near]
                ab = b - a
                t = np.clip(np.sum((p - a) * ab, axis=1) / np.maximum(np.sum(ab * ab, axis=1), 1e-24), 0.0, 1.0)
                q = a + t[:, None] * ab
                d = np.hypot(*(q - p).T)
                i = int(np.argmin(d))
                if d[i] <= tol:
                    return self.scene_pt(*q[i]), "segment", (float(q[i][0]), float(q[i][1]))
        return scene_pos, None, (float(p[0]), float(p[1]))

    def _show_snap(self, pos: QPointF | None, kind: str | None) -> None:
        """A magenta square on a vertex, a circle on a segment."""
        for k, it in list(self._snap_marks.items()):
            if it.scene() is not self.scene():
                del self._snap_marks[k]
        for k in ("vertex", "segment"):
            it = self._snap_marks.get(k)
            if k != kind or pos is None:
                if it is not None:
                    it.setVisible(False)
                continue
            if it is None:
                pen = self._pen("#ff00ff", 2.0)
                it = (self.scene().addRect(QRectF(-6, -6, 12, 12), pen) if k == "vertex"
                      else self.scene().addEllipse(QRectF(-6, -6, 12, 12), pen))
                it.setFlag(it.GraphicsItemFlag.ItemIgnoresTransformations)
                it.setZValue(10002)
                self._snap_marks[k] = it
            it.setPos(pos)
            it.setVisible(True)

    def _finish_stroke(self) -> None:
        """End of a freehand stroke: the traced polygon, simplified within half a pixel (the
        kept points are original ones, so snapped points stay on their target)."""
        self._stroking = False
        if len(self._click_xy) >= 3:
            xy = np.array(self._click_xy)
            from shapely.geometry import LineString

            tol = 0.5 / max(self.transform().m11(), 1e-12) * abs(self.tr.a)
            simple = np.asarray(LineString(xy).simplify(tol, preserve_topology=False).coords)
            if len(simple) >= 3:
                mode = self.mode
                self.set_mode(mode)
                if mode == "free_polygon":
                    self.free_finished.emit("polygon", simple)
                else:
                    self.polygon_finished.emit(simple)
                return
        self.set_mode(self.mode)

    # ----------------------------------------------------------- selection
    @property
    def selection_shape(self) -> str:
        return self._selection_shape

    @selection_shape.setter
    def selection_shape(self, shape: str) -> None:
        if shape not in ("rectangle", "freehand"):
            raise ValueError("Selection shape must be 'rectangle' or 'freehand'")
        if shape != self._selection_shape:
            self._end_band()
            self._end_lasso()
        self._selection_shape = shape
        if self.mode == "select":
            self.viewport().setCursor(Qt.CursorShape.CrossCursor if shape == "freehand"
                                      else Qt.CursorShape.ArrowCursor)

    def _feature_items(self, items) -> list:
        """Feature items (not labels, highlights or the raster) among graphics items, visible only."""
        return [it for it in items if it.data(0) in self.layers and it.isVisible() and not it.data(NOT_PICKED)]

    def item_at(self, scene_pos: QPointF, radius_px: float = 8.0):
        r = radius_px / max(self.transform().m11(), 1e-9)
        area = QRectF(scene_pos.x() - r, scene_pos.y() - r, 2 * r, 2 * r)
        found = self._feature_items(self.scene().items(area, Qt.ItemSelectionMode.IntersectsItemShape,
                                                       Qt.SortOrder.DescendingOrder, self.viewportTransform()))
        return found[0] if found else None

    def items_in_rect(self, rect: QRectF) -> list:
        return self._feature_items(self.scene().items(rect.normalized(), Qt.ItemSelectionMode.IntersectsItemShape,
                                                      Qt.SortOrder.AscendingOrder, self.viewportTransform()))

    def items_in_polygon(self, scene_points) -> list:
        """Visible feature shapes intersecting a closed lasso in scene coordinates.

        Qt's shape test includes polygons that contain the lasso, as well as features enclosed
        by it; labels, selection highlights and hidden layers are excluded like box selection.
        """
        points = list(scene_points)
        if len(points) < 3:
            return []
        path = polyline_path(points, close=True).simplified()
        if path.isEmpty():
            return []
        return self._feature_items(self.scene().items(path, Qt.ItemSelectionMode.IntersectsItemShape,
                                                      Qt.SortOrder.AscendingOrder, self.viewportTransform()))

    def select_items(self, items, mode: str = "replace") -> None:
        """``mode``: replace, add, remove or toggle."""
        items = list(dict.fromkeys(items))
        if mode == "replace":
            sel = items
        elif mode == "add":
            sel = self.selection + [it for it in items if it not in self.selection]
        elif mode == "remove":
            sel = [it for it in self.selection if it not in items]
        elif mode == "toggle":
            sel = [it for it in self.selection if it not in items] + [it for it in items if it not in self.selection]
        else:
            raise ValueError("Unknown selection operation")
        self.selection = sel
        self._draw_selection()
        self.selection_changed.emit(len(self.selection))

    def select_at(self, scene_pos: QPointF, toggle: bool = False, *, mode: str | None = None) -> None:
        mode = mode or ("toggle" if toggle else "replace")
        it = self.item_at(scene_pos)
        if it is None:
            if mode == "replace":
                self.select_items([])
            return
        self.select_items([it], mode)
        if len(self.selection) == 1:  # one feature: show its attributes like a click in navigation mode
            ref = self.selected_features()[0]
            self.feature_clicked.emit(ref[0], {**ref[2], "_index": ref[1]})

    def select_in_rect(self, rect: QRectF, add: bool = False, *, mode: str | None = None) -> None:
        self.select_items(self.items_in_rect(rect), mode or ("add" if add else "replace"))

    def select_in_polygon(self, scene_points, mode: str = "replace") -> None:
        self.select_items(self.items_in_polygon(scene_points), mode)

    @staticmethod
    def _selection_operation(modifiers, *, click=False) -> str:
        if modifiers & Qt.KeyboardModifier.AltModifier:
            return "remove"
        if modifiers & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier
                         | Qt.KeyboardModifier.MetaModifier):
            return "toggle" if click else "add"
        return "replace"

    def _update_lasso(self) -> None:
        path = polyline_path(self._lasso_points, close=True)
        if self._lasso_item is None:
            pen = self._pen("#00e5ff", 1.5)
            pen.setStyle(Qt.PenStyle.DashLine)
            self._lasso_item = self.scene().addPath(path, pen, QBrush(QColor(0, 229, 255, 40)))
            self._lasso_item.setZValue(10001)
        else:
            self._lasso_item.setPath(path)

    def _end_lasso(self) -> None:
        if self._lasso_item is not None and self._lasso_item.scene() is self.scene():
            self.scene().removeItem(self._lasso_item)
        self._lasso_item = None
        self._lasso_points = []

    def _finish_lasso(self, point: QPointF) -> None:
        points, modifiers = self._lasso_points + [point], self._press_mods
        origin = self.mapFromScene(points[0])
        dragged = any((self.mapFromScene(p) - origin).manhattanLength() > 4 for p in points[1:])
        self._end_lasso()
        if dragged:
            # An incomplete stroke is cancelled without replacing the existing selection.
            if len(points) >= 3:
                path = polyline_path(points, close=True)
                if not path.simplified().isEmpty():
                    self.select_in_polygon(points, self._selection_operation(modifiers))
        else:
            self.select_at(points[0], mode=self._selection_operation(modifiers, click=True))

    def clear_selection(self) -> None:
        if self.selection or self._sel_marks:
            self.selection = []
            self._draw_selection()
            self.selection_changed.emit(0)

    def selected_features(self) -> list[tuple[str, int, dict]]:
        """``(layer, index, attributes)`` of the selected features, in selection order."""
        out = []
        for it in self.selection:
            lay = self.layers.get(it.data(0))
            if lay is None:
                continue
            idx = next((i for i, f in enumerate(lay["features"]) if f[0] is it), -1)
            if idx >= 0:
                out.append((it.data(0), idx, lay["features"][idx][2]))
        return out

    def _draw_selection(self) -> None:
        for m in self._sel_marks:
            if m.scene() is self.scene():
                self.scene().removeItem(m)
        self._sel_marks = []
        pen = self._pen("#00e5ff", 3.0)
        pen.setStyle(Qt.PenStyle.DashLine)
        for it in self.selection:
            if isinstance(it, SegmentsItem):  # a bundle of segments: its box
                m = self.scene().addRect(it.boundingRect(), pen)
            elif isinstance(it, QGraphicsPathItem):
                polygon = self.layers.get(it.data(0), {}).get("kind") == "polygon"
                m = self.scene().addPath(it.path(), pen, QBrush(QColor(0, 229, 255, 70)) if polygon else QBrush())
            else:  # a point marker: a ring around it, constant size on screen
                m = QGraphicsEllipseItem(-10, -10, 20, 20)
                m.setPos(it.pos())
                m.setFlag(m.GraphicsItemFlag.ItemIgnoresTransformations)
                m.setPen(pen)
                self.scene().addItem(m)
            m.setZValue(10000)
            self._sel_marks.append(m)

    def _end_band(self) -> None:
        if self._band is not None and self._band.scene() is self.scene():
            self.scene().removeItem(self._band)
        self._band, self._band_origin = None, None

    def _selection_menu(self, global_pos) -> None:
        menu = QMenu(self)
        a_del = menu.addAction(tr("Elimina selezionati ({0})", len(self.selection)))
        a_merge = menu.addAction(tr("Unisci selezionati"))
        a_merge.setEnabled(len(self.selection) > 1)
        polygon = any(layer and self.layers[layer]["kind"] == "polygon" for layer, _i, _a in self.selected_features())
        a_crop = menu.addAction(tr("Ritaglia o esporta con questo poligono..."))
        a_crop.setEnabled(polygon)
        a_patch = menu.addAction(tr("Assegna immagini a quest'area (patch dell'ortofoto)..."))
        a_patch.setEnabled(polygon and self.kind == "ortho")
        a_photos = menu.addAction(tr("Filtra le foto che inquadrano quest'area"))
        a_photos.setEnabled(polygon)
        a_dem = menu.addAction(tr("Modifica il DEM in quest'area (riempi dal terreno attorno)..."))
        a_dem.setEnabled(polygon)
        a_area = menu.addAction(tr("Misura l'area e la superficie"))
        a_area.setEnabled(polygon)
        a_clear = menu.addAction(tr("Deseleziona tutto"))
        self._add_context(menu)
        chosen = menu.exec(global_pos)
        if chosen is a_del:
            self.delete_requested.emit()
        elif chosen is a_merge:
            self.merge_requested.emit()
        elif chosen is a_crop:
            self.crop_requested.emit()
        elif chosen is a_patch:
            self.patch_requested.emit()
        elif chosen is a_photos:
            self.photos_in_area_requested.emit()
        elif chosen is a_dem:
            self.dem_edit_requested.emit()
        elif chosen is a_area:
            self.area_requested.emit()
        elif chosen is a_clear:
            self.clear_selection()

    def keyPressEvent(self, ev) -> None:
        if self.mode == "vertices" and self._vedit is not None:
            if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.end_vertex_edit(commit=True)
                return
            if ev.key() == Qt.Key.Key_Escape:
                self.end_vertex_edit(commit=False)
                return
            if ev.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self._vedit["current"] is not None:
                self.remove_vertex(self._vedit["current"])
                return
        if self.mode in (*self.REQUEST_MODES, "reshape", "breakline", "free_line", "free_polygon"):
            if ev.key() == Qt.Key.Key_Escape:
                mode = self.mode
                self.set_mode(mode)
                if mode in self.REQUEST_MODES:
                    self.request_cancelled.emit()
                return
            if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._finish_request()
                return
            if ev.key() == Qt.Key.Key_Backspace and self._clicks:  # the last vertex away
                self._clicks.pop()
                self._click_xy.pop()
                if self._clicks:
                    self._update_rubber()
                elif self._rubber is not None:
                    self.scene().removeItem(self._rubber)
                    self._rubber = None
                return
        if self.mode == "sam":
            if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.sam_key.emit("accept")
                return
            if ev.key() == Qt.Key.Key_Escape:
                self.sam_key.emit("cancel")
                return
        if self.mode == "select":
            if ev.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.selection:
                self.delete_requested.emit()
                return
            if ev.key() == Qt.Key.Key_Escape:
                if self._lasso_points or self._band_origin is not None:
                    self._end_lasso()
                    self._end_band()
                else:
                    self.clear_selection()
                return
        super().keyPressEvent(ev)

    # ----------------------------------------------------------- events
    def _update_rubber(self, cursor: QPointF | None = None) -> None:
        pts = list(self._clicks) + ([cursor] if cursor is not None else [])
        if not pts:
            return
        path = polyline_path(pts)
        if self._rubber is None:
            self._rubber = self.scene().addPath(path, self._pen("#00e0ff", 2))
        else:
            self._rubber.setPath(path)

    def mouseMoveEvent(self, ev) -> None:
        super().mouseMoveEvent(ev)
        if self.tr is None:
            return
        sp = self.mapToScene(ev.position().toPoint())
        x, y = self.world(sp)
        self.mouse_world.emit(x, y, self.elevation(x, y))
        if self.mode == "select" and self._lasso_points:
            last = self.mapFromScene(self._lasso_points[-1])
            if (ev.position().toPoint() - last).manhattanLength() >= 3:
                self._lasso_points.append(sp)
                self._update_lasso()
            return
        if self.mode == "vertices" and self._vedit is not None and self._vedit["drag"] is not None:
            snapped, kind, xy = self.snap_world(sp)
            self._show_snap(snapped if kind else None, kind)
            self._vedit["xy"][self._vedit["drag"]] = [xy[0], xy[1]]
            self._vedit_draw()
            return
        if self.mode in self.DRAW_MODES:
            snapped, kind, xy = self.snap_world(sp)
            self._show_snap(snapped if kind else None, kind)
            if self._stroking:
                last = self.mapFromScene(self._clicks[-1])
                if (ev.position().toPoint() - last).manhattanLength() >= 3:
                    self._clicks.append(snapped)
                    self._click_xy.append(xy)
                    self._update_rubber()
            elif self._clicks:
                self._update_rubber(snapped)
        elif self._clicks:
            self._update_rubber(sp)
        if self.mode in ("select", "sam", *self.AREA_MODES) and self._band_origin is not None:
            start = self.mapFromScene(self._band_origin)
            if self._band is None and (ev.position().toPoint() - start).manhattanLength() > 4:
                pen = self._pen("#00e5ff", 1.5)
                pen.setStyle(Qt.PenStyle.DashLine)
                self._band = self.scene().addRect(QRectF(self._band_origin, sp), pen, QBrush(QColor(0, 229, 255, 40)))
                self._band.setZValue(10001)
            elif self._band is not None:
                self._band.setRect(QRectF(self._band_origin, sp).normalized())

    def mouseReleaseEvent(self, ev) -> None:
        if self.mode == "select" and self._lasso_points and ev.button() == Qt.MouseButton.LeftButton:
            self._finish_lasso(self.mapToScene(ev.position().toPoint()))
            return
        if self.mode == "vertices" and self._vedit is not None and self._vedit["drag"] is not None:
            self._vedit["drag"] = None
            self._show_snap(None, None)
            return
        if self._stroking and ev.button() == Qt.MouseButton.LeftButton:
            self._finish_stroke()
            return
        if self.mode in self.AREA_MODES and self._band_origin is not None and ev.button() == Qt.MouseButton.LeftButton:
            rect = self._band.rect() if self._band is not None else None
            origin, xy = self._band_origin, self._crop_press_xy
            self._end_band()
            if rect is not None and rect.width() > 0 and rect.height() > 0:  # a box: done
                x0, y0 = self.world(rect.bottomLeft())
                x1, y1 = self.world(rect.topRight())
                box = np.array([[min(x0, x1), min(y0, y1)], [max(x0, x1), min(y0, y1)],
                                [max(x0, x1), max(y0, y1)], [min(x0, x1), max(y0, y1)]])
                mode = self.mode
                self.set_mode(mode)
                self._area_signal(mode).emit(box)
            else:  # a click: the first vertex of a polygon
                self._clicks.append(origin)
                self._click_xy.append(xy)
                self._update_rubber()
            return
        if self.mode == "sam" and self._band_origin is not None and ev.button() == Qt.MouseButton.LeftButton:
            origin = self._band_origin
            rect = self._band.rect() if self._band is not None else None
            self._end_band()
            if rect is not None and rect.width() > 0 and rect.height() > 0:
                x0, y0 = self.world(rect.bottomLeft())
                x1, y1 = self.world(rect.topRight())
                self.sam_rect.emit(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            elif self.sam_tool == "box":  # a click without dragging: a point prompt
                x, y = self.world(origin)
                self.sam_click.emit(x, y, 1, True)
            return
        if self.mode == "select" and self._band_origin is not None and ev.button() == Qt.MouseButton.LeftButton:
            mods = self._press_mods
            if self._band is not None:
                rect = self._band.rect()
                self._end_band()
                self.select_in_rect(rect, mode=self._selection_operation(mods))
            else:
                origin = self._band_origin
                self._end_band()
                self.select_at(origin, mode=self._selection_operation(mods, click=True))
            return
        super().mouseReleaseEvent(ev)

    def _add_context(self, menu: QMenu) -> None:
        """The commands of the window at the end of a menu of the right click."""
        if self.context_actions:
            menu.addSeparator()
            menu.addActions(self.context_actions)

    def _point_menu(self, global_pos, x: float, y: float) -> None:
        """Right click in pan mode: the photos that see the point, a marker there."""
        menu = QMenu(self)
        a_photos = menu.addAction(tr("Filtra le foto che vedono questo punto"))
        a_marker = menu.addAction(tr("Aggiungi un marker qui"))
        self._add_context(menu)
        chosen = menu.exec(global_pos)
        if chosen is a_photos:
            self.photos_at_point.emit(x, y)
        elif chosen is a_marker:
            self.marker_clicked.emit(x, y)

    def mousePressEvent(self, ev) -> None:
        if self.mode == "pan" and self.tr is not None and ev.button() == Qt.MouseButton.LeftButton:
            hit = self.feature_at(self.mapToScene(ev.position().toPoint()))
            if hit is not None:
                self.feature_clicked.emit(*hit)
        if self.mode == "pan" and self.tr is not None and ev.button() == Qt.MouseButton.RightButton:
            self._point_menu(ev.globalPosition().toPoint(), *self.world(self.mapToScene(ev.position().toPoint())))
            return
        if self.mode == "pan" or self.tr is None or ev.button() == Qt.MouseButton.MiddleButton:
            return super().mousePressEvent(ev)
        sp = self.mapToScene(ev.position().toPoint())
        if self.mode == "vertices":
            self._vertex_press(ev, sp)
            return
        if self.mode == "select":
            if ev.button() == Qt.MouseButton.LeftButton:
                self.setFocus()
                self._press_mods = ev.modifiers()
                if self.selection_shape == "freehand":
                    self._lasso_points = [sp]
                    self._update_lasso()
                else:
                    self._band_origin = sp
            elif ev.button() == Qt.MouseButton.RightButton:
                if self._lasso_points or self._band_origin is not None:
                    self._end_lasso()
                    self._end_band()
                elif self.selection:
                    self._selection_menu(ev.globalPosition().toPoint())
            return
        if self.mode == "sam":
            self.setFocus()
            x, y = self.world(sp)
            shift = bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            if ev.button() == Qt.MouseButton.RightButton:
                self.sam_click.emit(x, y, 0, False)  # remove this part from the current mask
            elif ev.button() == Qt.MouseButton.LeftButton:
                if shift:
                    self.sam_click.emit(x, y, 1, False)  # add this part to the current mask
                elif self.sam_tool == "tap":
                    self.sam_click.emit(x, y, 1, True)
                else:
                    self._band_origin, self._press_mods = sp, ev.modifiers()
            return
        xy = self.world(sp)
        if self.mode in self.DRAW_MODES and ev.button() != Qt.MouseButton.RightButton:
            sp, _kind, xy = self.snap_world(sp)
        if self.mode in ("quota", "marker", "probe", "orient_pick"):
            if ev.button() == Qt.MouseButton.LeftButton:
                {"quota": self.quota_clicked, "marker": self.marker_clicked, "probe": self.probe_clicked,
                 "orient_pick": self.orient_clicked}[self.mode].emit(*xy)
            return
        if self.mode == "free_point":
            if ev.button() == Qt.MouseButton.LeftButton:
                self.free_finished.emit("point", np.array([[float(xy[0]), float(xy[1])]]))
            return
        if ev.button() == Qt.MouseButton.RightButton:  # cancel the current drawing
            self.set_mode(self.mode)
            return
        if self.mode in self.AREA_MODES and not self._clicks:  # drag a box, or click the first vertex of a polygon
            self._band_origin, self._press_mods, self._crop_press_xy = sp, ev.modifiers(), xy
            return
        if self.mode in ("polygon", "free_polygon") and self.freehand:  # start a stroke; release closes it
            self._clicks, self._click_xy = [sp], [xy]
            self._stroking = True
            self._update_rubber()
            return
        self._clicks.append(sp)
        self._click_xy.append(xy)
        self._update_rubber()
        if self.mode == "req_point":
            self._finish_request()
            return
        if self.mode in ("line", "measure") and len(self._clicks) == 2:
            a, b = (np.array(p) for p in self._click_xy)
            if self.mode == "line":
                self.line_finished.emit(a, b)
            else:
                za, zb = self.elevation(*a), self.elevation(*b)
                txt = tr("Distanza {0:.3f} m", np.linalg.norm(b - a))
                if za is not None and zb is not None:
                    txt += tr(", dislivello {0:+.3f} m, distanza inclinata {1:.3f} m",
                              zb - za, np.sqrt(np.sum((b - a) ** 2) + (zb - za) ** 2))
                self.measured.emit(txt)
            self.set_mode(self.mode)

    def mouseDoubleClickEvent(self, ev) -> None:
        if self.mode == "sam":  # a second press: nothing more (Enter accepts the mask)
            return
        if self.mode in self.LINE_MODES:
            self._finish_request()
            return
        if self.mode in ("polygon", "free_polygon", *self.AREA_MODES) and len(self._click_xy) >= 3:
            xy = np.array(self._click_xy)
            mode = self.mode
            self.set_mode(mode)
            if mode == "free_polygon":
                self.free_finished.emit("polygon", xy)
            else:
                (self.polygon_finished if mode == "polygon" else self._area_signal(mode)).emit(xy)
        elif self.mode in ("pan", "select") and self.tr is not None and ev.button() == Qt.MouseButton.LeftButton:
            hit = self.feature_at(self.mapToScene(ev.position().toPoint()))
            if hit is not None:
                self.feature_double_clicked.emit(*hit)
            else:
                super().mouseDoubleClickEvent(ev)
        else:
            super().mouseDoubleClickEvent(ev)

    def _area_signal(self, mode: str):
        return {"patch": self.patch_finished, "dem_edit": self.dem_edit_finished, "area": self.area_finished,
                "chart": self.chart_finished, "req_polygon": self.request_finished}.get(mode, self.crop_finished)

    def _finish_request(self) -> None:
        """The geometry of a request, when it has enough vertices (polygon 3, line 2, point 1); a
        vertex clicked again on the same screen pixel (a slow double click) counts once."""
        need = {"req_polygon": 3, "req_line": 2, "req_point": 1, "reshape": 2, "breakline": 2, "free_line": 2,
                "free_polygon": 3}[self.mode]
        # one screen pixel in world units: a relative tolerance would join vertices metres apart in UTM
        pixel = abs(self.tr.a) / max(self.transform().m11(), 1e-12) if self.tr is not None else 0.0
        xy = [p for i, p in enumerate(self._click_xy)
              if i == 0 or np.hypot(p[0] - self._click_xy[i - 1][0], p[1] - self._click_xy[i - 1][1]) > pixel]
        if len(xy) < need:
            return
        mode = self.mode
        self.set_mode(mode)
        if mode in ("free_line", "free_polygon"):
            self.free_finished.emit(mode[5:], np.array(xy, float))
            return
        {"reshape": self.reshape_finished, "breakline": self.breakline_finished}.get(
            mode, self.request_finished).emit(np.array(xy, float))

    # ----------------------------------------------------------- vertex editing
    def editing_vertices(self) -> bool:
        """An outline is being edited (its vertices shown)."""
        return self._vedit is not None

    def begin_vertex_edit(self, item) -> bool:
        """The vertices of the unit part drawn by ``item`` shown, to move, add or remove; False when
        it is not the outline of a unit."""
        layer = item.data(0)
        lay = self.layers.get(layer)
        if lay is None or lay["kind"] != "polygon":
            return False
        attrs = next((f[2] for f in lay["features"] if f[0] is item), None)
        if attrs is None or "_unit" not in attrs:
            return False
        coords = (attrs.get("_geom") or (None, []))[1] or []
        xy = [[float(c[0]), float(c[1])] for c in coords]
        if len(xy) > 3 and xy[0] == xy[-1]:
            xy = xy[:-1]
        if len(xy) < 3:
            return False
        self._vedit = {"layer": layer, "attrs": attrs, "item": item, "xy": xy, "orig": [list(p) for p in xy],
                       "path": QPainterPath(item.path()), "drag": None, "current": None, "marks": []}
        self._snap_skip, self._snap_cache = item, None
        self._vedit_draw()
        return True

    def end_vertex_edit(self, commit: bool = True) -> None:
        """The edit ends: with ``commit`` and a changed outline :attr:`vertices_edited`, else the outline as it was."""
        ed, self._vedit = self._vedit, None
        if ed is None:
            return
        self._vedit_clear(ed)
        self._snap_skip, self._snap_cache = None, None
        self._show_snap(None, None)
        if commit and ed["xy"] != ed["orig"]:
            self.vertices_edited.emit(ed["layer"], ed["attrs"], np.array(ed["xy"], float))
        elif shiboken6.isValid(ed["item"]):
            _set_outline(ed["item"], ed["path"])

    def move_vertex(self, index: int, x: float, y: float) -> None:
        """Vertex ``index`` of the outline being edited to world ``x``, ``y``."""
        self._vedit["xy"][index] = [float(x), float(y)]
        self._vedit["current"] = index
        self._vedit_draw()

    def insert_vertex(self, after: int, x: float, y: float) -> int:
        """A new vertex after vertex ``after``, at world ``x``, ``y``; returns its index."""
        self._vedit["xy"].insert(after + 1, [float(x), float(y)])
        self._vedit["current"] = after + 1
        self._vedit_draw()
        return after + 1

    def remove_vertex(self, index: int) -> bool:
        """Vertex ``index`` away (an outline keeps three at least)."""
        xy = self._vedit["xy"]
        if len(xy) <= 3 or not 0 <= index < len(xy):
            return False
        del xy[index]
        self._vedit["current"] = None
        self._vedit_draw()
        return True

    def _vedit_clear(self, ed: dict | None = None) -> None:
        for m in (ed or self._vedit or {}).get("marks", []):
            if shiboken6.isValid(m) and m.scene() is self.scene():
                self.scene().removeItem(m)
        if ed is None and self._vedit is not None:
            self._vedit["marks"] = []

    def _vedit_mids(self) -> list:
        xy = self._vedit["xy"]
        return [[(xy[i][0] + xy[(i + 1) % len(xy)][0]) / 2, (xy[i][1] + xy[(i + 1) % len(xy)][1]) / 2]
                for i in range(len(xy))]

    def _vedit_draw(self) -> None:
        """The outline being edited with its vertices (squares) and the middles of its sides (circles)."""
        ed = self._vedit
        self._vedit_clear()
        pts = [self.scene_pt(x, y) for x, y in ed["xy"]]
        path = polyline_path(pts, close=True)
        if shiboken6.isValid(ed["item"]):
            _set_outline(ed["item"], path)
        pen = self._pen("#202020", 1.2)
        for k, p in enumerate(pts):
            m = self.scene().addRect(QRectF(-4.5, -4.5, 9, 9), pen,
                                     QBrush(QColor("#ff3030" if k == ed["current"] else "#ffffff")))
            m.setFlag(m.GraphicsItemFlag.ItemIgnoresTransformations)
            m.setPos(p)
            m.setZValue(10003)
            ed["marks"].append(m)
        for x, y in self._vedit_mids():
            m = self.scene().addEllipse(QRectF(-3, -3, 6, 6), pen, QBrush(QColor("#00e5ff")))
            m.setFlag(m.GraphicsItemFlag.ItemIgnoresTransformations)
            m.setPos(self.scene_pt(x, y))
            m.setZValue(10003)
            ed["marks"].append(m)

    def _vedit_hit(self, view_pos) -> tuple[str, int] | None:
        """``("vertex", i)`` or ``("mid", i)`` (the middle of the side after vertex ``i``) under a
        position of the view; vertices first."""
        for kind, pts in (("vertex", self._vedit["xy"]), ("mid", self._vedit_mids())):
            best, near = None, self.VERTEX_PX
            for i, (x, y) in enumerate(pts):
                q = self.mapFromScene(self.scene_pt(x, y))
                d = float(np.hypot(q.x() - view_pos.x(), q.y() - view_pos.y()))
                if d <= near:
                    best, near = i, d
            if best is not None:
                return kind, best
        return None

    def _vertex_press(self, ev, sp) -> None:
        self.setFocus()
        hit = self._vedit_hit(ev.position()) if self._vedit is not None else None
        if ev.button() == Qt.MouseButton.RightButton or (
                ev.button() == Qt.MouseButton.LeftButton and hit and hit[0] == "vertex"
                and ev.modifiers() & Qt.KeyboardModifier.AltModifier):
            if hit and hit[0] == "vertex":
                self.remove_vertex(hit[1])
            return
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        if hit is not None:
            kind, i = hit
            if kind == "mid":
                x, y = self._vedit_mids()[i]
                i = self.insert_vertex(i, x, y)
            self._vedit["drag"] = self._vedit["current"] = i
            self._vedit_draw()
            return
        if self._vedit is not None and self.item_at(sp) is self._vedit["item"]:
            return
        self.end_vertex_edit(commit=True)  # the outline kept, then the unit clicked (drawn again meanwhile)
        it = self.item_at(sp)
        if it is not None:
            self.begin_vertex_edit(it)


class PhotoView(_ZoomView):
    """A photo with its markers, as in Metashape: green flags are measured (placed by hand or
    detected), blue ones only estimated from the model and to be confirmed - drag a flag onto the
    point, or double click it when it is already right; the red cross is where the survey puts a
    marker not yet placed here. Right click places, confirms or removes; Page Up/Down open the
    previous/next photo of the list (the filtered one). Masks: the masked parts of the photo show
    in red; in mask mode clicks draw a polygon (double click or Enter closes it, Esc drops it) that
    is masked - or given back with "unmask" / Shift."""

    markers_changed = Signal(object)  # the marker changed (None: not known)
    marker_created = Signal(object)  # a new marker placed on this photo
    navigate = Signal(int)  # -1 previous photo, +1 next
    look_requested = Signal(object)  # the 3D view through this photo (the camera)
    sam_prompt = Signal(object, float, float, int)  # camera, x, y, label
    mask_changed = Signal(object)  # the camera whose mask was drawn

    MEASURED, ESTIMATED, PREDICTED = "#30e050", "#40a0ff", "#ff4040"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.chunk = None
        self.camera = None
        self.items: list = []
        self.sam_mode = False
        self.mask_mode: str | None = None  # "mask" or "unmask": clicks draw a polygon
        self.show_masks = True
        self.mask_item = None
        self._mask_poly: list[tuple[float, float]] = []
        self._mask_poly_item = None
        self._drag = None  # the marker whose flag is being dragged
        self._drag_offset = (0.0, 0.0)  # from the mouse to the foot of the flag (image pixels)
        # more entries of the right-click menu (the window's: an end of a tie on this photo): (menu, x, y) -> None
        self.context_hook = None
        self.setMouseTracking(True)

    @property
    def context_hook(self):
        """The extra entries of the right-click menu: a callable ``(menu, x, y)``, or None. A bound method (the main
        window's) is held weakly: a child widget holding its window would make a cycle only the garbage collector
        frees, possibly from a worker thread."""
        ref = self._context_hook
        return None if ref is None else ref()

    @context_hook.setter
    def context_hook(self, fn) -> None:
        if fn is None:
            self._context_hook = None
        elif inspect.ismethod(fn):  # a bound method (a builtin's __self__ is its module: no WeakMethod for it)
            self._context_hook = weakref.WeakMethod(fn)
        else:
            self._context_hook = lambda: fn

    def show_camera(self, chunk, camera, focus=None) -> None:
        """Show a photo; with ``focus`` (a marker) centred on it at full resolution."""
        import cv2

        self.chunk, self.camera = chunk, camera
        self.scene().clear()
        self.items = []
        self.residual_items = []
        img = cv2.imread(camera.path, cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
        if img is None:
            self.pixmap_item = None
            self.scene().addText(tr("Impossibile leggere {0}", camera.path))
            return
        self.pixmap_item = self.scene().addPixmap(QPixmap.fromImage(to_qimage(img[:, :, ::-1])))
        self.setSceneRect(QRectF(0, 0, img.shape[1], img.shape[0]))
        self.mask_item, self._mask_poly, self._mask_poly_item = None, [], None
        self.draw_mask()
        self.draw_markers()
        self.fit()
        if focus is not None:
            self.focus_marker(focus)

    def clear_photo(self, text: str = "") -> None:
        """No photo shown (it, or its chunk, went out of the project), ``text`` in its place."""
        self.chunk, self.camera = None, None
        self.scene().clear()
        self.items, self.residual_items = [], []
        self.pixmap_item = None
        self.mask_item, self._mask_poly, self._mask_poly_item = None, [], None
        if text:
            self.scene().addText(text)

    def marker_xy(self, marker):
        """Where a marker (or an internal point) is in this photo: its flag, else where the survey
        projects it; None when it is not in the frame."""
        if self.chunk is None or self.camera is None:
            return None
        if isinstance(marker, np.ndarray):
            position = marker
        else:
            pr = marker.projections.get(self.camera.key)
            if pr is not None:
                return pr.x, pr.y
            position = marker.position
        if position is None or not self.camera.aligned:
            return None
        sensor = self.chunk.sensor(self.camera)
        px, depth = self.camera.project(sensor, np.asarray(position, float)[None])
        u, v = px[0]
        if depth[0] > 0 and 0 <= u <= sensor.width and 0 <= v <= sensor.height:
            return float(u), float(v)
        return None

    def focus_marker(self, marker) -> bool:
        """Centre the view on a marker (or an internal point, shown with a cross) at full
        resolution, not less than the whole photo."""
        xy = self.marker_xy(marker)
        if xy is None or self.pixmap_item is None:
            return False
        if isinstance(marker, np.ndarray):
            self._cross(*xy, self.PREDICTED)
        fit = self.transform().m11()
        self.setTransform(QTransform.fromScale(max(1.0, fit), max(1.0, fit)))
        self.centerOn(QPointF(*xy))
        return True

    def show_residuals(self, measured, projected, scale: float = 20.0) -> dict:
        """Residuals of the tie points: a dot where each was measured and a line ``scale`` times
        longer than the way to where its 3D point projects - green under 1 px, orange under 3,
        red more. Returns the count and the mean and largest residual (pixels)."""
        self.clear_residuals()
        measured, projected = np.asarray(measured, float).reshape(-1, 2), np.asarray(projected, float).reshape(-1, 2)
        d = projected - measured
        err = np.hypot(d[:, 0], d[:, 1])
        for lo, hi, colour in ((0, 1, "#2a9d55"), (1, 3, "#f4a261"), (3, np.inf, "#d1495b")):
            sel = (err >= lo) & (err < hi)
            if not sel.any():
                continue
            m = measured[sel]
            pen = QPen(QColor(colour), 1.5)
            pen.setCosmetic(True)
            dot = QPen(QColor(colour), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            dot.setCosmetic(True)
            item = SegmentsItem(np.stack([m, m + d[sel] * scale], axis=1), pen, dots=m, dot_pen=dot)
            item.setZValue(5)
            self.scene().addItem(item)
            self.residual_items.append(item)
        return {"count": int(len(err)), "mean": float(err.mean()) if len(err) else 0.0,
                "max": float(err.max()) if len(err) else 0.0}

    def clear_residuals(self) -> None:
        for it in getattr(self, "residual_items", []):
            if it.scene() is self.scene():
                self.scene().removeItem(it)
        self.residual_items = []

    def draw_markers(self) -> None:
        for it in self.items:
            self.scene().removeItem(it)
        self.items = []
        if self.chunk is None or self.camera is None:
            return
        cam = self.camera
        for m in self.chunk.markers:
            pr = m.projections.get(cam.key)
            if pr is not None:
                self._flag(pr.x, pr.y, m.label if pr.measured else f"{m.label} ?",
                           self.MEASURED if pr.measured else self.ESTIMATED)
            elif m.position is not None and cam.aligned:
                xy = self.marker_xy(m)
                if xy is not None:
                    self._cross(*xy, self.PREDICTED)

    def _flag(self, x, y, label, color) -> None:
        pen = self._pen(color, 2)
        item = QGraphicsPathItem(polyline_path([(0, 0), (0, -22), (12, -17), (0, -12)]))
        item.setPen(pen)
        item.setBrush(QColor(color))
        item.setPos(QPointF(x, y))
        item.setFlag(item.GraphicsItemFlag.ItemIgnoresTransformations)
        self.scene().addItem(item)
        t = QGraphicsSimpleTextItem(label)
        t.setBrush(QColor(color))
        t.setFont(QFont(self.font().family(), 10, QFont.Weight.Bold))
        t.setFlag(t.GraphicsItemFlag.ItemIgnoresTransformations)
        t.setPos(QPointF(x, y))
        t.setTransform(t.transform().translate(14, -24))
        self.scene().addItem(t)
        self.items += [item, t]

    def _cross(self, x, y, color) -> None:
        path = polyline_path([(-7, 0), (7, 0)])
        path.addPolygon(QPolygonF([QPointF(0, -7), QPointF(0, 7)]))
        item = QGraphicsPathItem(path)
        item.setPen(self._pen(color, 1.5))
        item.setPos(QPointF(x, y))
        item.setFlag(item.GraphicsItemFlag.ItemIgnoresTransformations)
        self.scene().addItem(item)
        self.items.append(item)

    def _nearest_projection(self, x, y, radius_px: float):
        best, dmin = None, radius_px
        for m in self.chunk.markers:
            pr = m.projections.get(self.camera.key)
            if pr is not None:
                d = np.hypot(pr.x - x, pr.y - y)
                if d < dmin:
                    best, dmin = m, d
        return best

    def flag_at(self, pos):
        """The marker whose flag (pole or pennant) is under a point of the widget, or None."""
        if self.chunk is None or self.camera is None:
            return None
        sp = self.mapToScene(pos)
        s = max(self.transform().m11(), 1e-9)
        best, dmin = None, None
        for m in self.chunk.markers:
            pr = m.projections.get(self.camera.key)
            if pr is None:
                continue
            dx, dy = (sp.x() - pr.x) * s, (sp.y() - pr.y) * s  # screen pixels from the foot of the pole
            if -8 <= dx <= 16 and -26 <= dy <= 8:
                d = np.hypot(dx, dy)
                if dmin is None or d < dmin:
                    best, dmin = m, d
        return best

    # ---------------------------------------------------------------- masks
    def draw_mask(self) -> None:
        """The masked part of the photo in translucent red (at most 2048 px a side, stretched)."""
        import cv2

        if self.mask_item is not None:
            self.scene().removeItem(self.mask_item)
            self.mask_item = None
        if not self.show_masks or self.chunk is None or self.camera is None or self.pixmap_item is None:
            return
        from ..engine.masks import read_mask

        keep = read_mask(self.chunk, self.camera)
        if keep is None:
            return
        h, w = keep.shape
        f = min(1.0, 2048 / max(h, w))
        small = cv2.resize(keep.astype(np.uint8), (max(1, int(w * f)), max(1, int(h * f))),
                           interpolation=cv2.INTER_NEAREST) > 0 if f < 1 else keep
        rgba = np.zeros(small.shape + (4,), np.uint8)
        rgba[~small] = (230, 40, 40, 105)
        item = self.scene().addPixmap(QPixmap.fromImage(to_qimage(rgba)))
        item.setScale(w / small.shape[1])
        item.setZValue(1)
        self.mask_item = item

    def set_mask_mode(self, mode: str | None) -> None:
        """``mask`` / ``unmask``: clicks draw a polygon masked / given back; None: back to markers."""
        self.mask_mode = mode if mode in ("mask", "unmask") else None
        self._mask_cancel()
        self.setDragMode(QGraphicsView.DragMode.NoDrag if self.mask_mode else QGraphicsView.DragMode.ScrollHandDrag)
        if self.mask_mode:
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.viewport().unsetCursor()

    def _mask_click(self, x: float, y: float) -> None:
        self._mask_poly.append((float(x), float(y)))
        if self._mask_poly_item is not None:
            self.scene().removeItem(self._mask_poly_item)
        path = polyline_path(self._mask_poly)
        pen = self._pen("#ff3030" if self.mask_mode != "unmask" else "#30d0ff", 2)
        pen.setStyle(Qt.PenStyle.DashLine)
        self._mask_poly_item = self.scene().addPath(path, pen)
        self._mask_poly_item.setZValue(5)

    def _mask_close(self, unmask: bool = False) -> None:
        poly = [p for i, p in enumerate(self._mask_poly) if i == 0 or p != self._mask_poly[i - 1]]
        self._mask_cancel()
        if len(poly) < 3 or self.chunk is None or self.camera is None:
            return
        from ..engine.masks import paint_polygon

        paint_polygon(self.chunk, self.camera, poly, masked=not (unmask or self.mask_mode == "unmask"))
        self.draw_mask()
        self.mask_changed.emit(self.camera)

    def _mask_cancel(self) -> None:
        if self._mask_poly_item is not None:
            self.scene().removeItem(self._mask_poly_item)
        self._mask_poly, self._mask_poly_item = [], None

    def mousePressEvent(self, ev) -> None:
        if self.mask_mode and self.camera is not None:
            if ev.button() == Qt.MouseButton.LeftButton:
                sp = self.mapToScene(ev.position().toPoint())
                self._mask_click(sp.x(), sp.y())
            elif ev.button() == Qt.MouseButton.RightButton:
                self._mask_cancel()
            return
        if self.sam_mode and self.camera is not None and ev.button() in (Qt.MouseButton.LeftButton,
                                                                         Qt.MouseButton.RightButton):
            sp = self.mapToScene(ev.position().toPoint())
            lab = 0 if ev.button() == Qt.MouseButton.RightButton else 1
            self.sam_prompt.emit(self.camera, sp.x(), sp.y(), lab)
            return
        if ev.button() == Qt.MouseButton.LeftButton and not self.sam_mode:
            m = self.flag_at(ev.position().toPoint())
            if m is not None:  # drag the flag onto the point: it moves as much as the mouse
                pr, sp = m.projections[self.camera.key], self.mapToScene(ev.position().toPoint())
                self._drag, self._drag_offset = m, (pr.x - sp.x(), pr.y - sp.y())
                self.setDragMode(QGraphicsView.DragMode.NoDrag)
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev) -> None:
        if self._drag is not None:
            sp = self.mapToScene(ev.position().toPoint())
            pr = self._drag.projections.get(self.camera.key)
            if pr is not None:
                pr.x, pr.y = float(sp.x() + self._drag_offset[0]), float(sp.y() + self._drag_offset[1])
                self.draw_markers()
            return
        if not self.sam_mode and ev.buttons() == Qt.MouseButton.NoButton:
            if self.flag_at(ev.position().toPoint()) is not None:
                self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.viewport().unsetCursor()
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev) -> None:
        if self._drag is not None:
            m, self._drag = self._drag, None
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
            self.viewport().unsetCursor()
            sp = self.mapToScene(ev.position().toPoint())
            self._place(m, sp.x() + self._drag_offset[0], sp.y() + self._drag_offset[1])
            return
        super().mouseReleaseEvent(ev)

    def mouseDoubleClickEvent(self, ev) -> None:
        if self.mask_mode:
            self._mask_close(unmask=bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        m = self.flag_at(ev.position().toPoint()) if not self.sam_mode else None
        if m is not None:
            pr = m.projections[self.camera.key]
            self._place(m, pr.x, pr.y)  # confirmed where it is
            return
        super().mouseDoubleClickEvent(ev)

    def keyPressEvent(self, ev) -> None:
        if self.mask_mode and ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._mask_close(unmask=bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        if self.mask_mode and ev.key() == Qt.Key.Key_Escape:
            self._mask_cancel()
            return
        if ev.key() in (Qt.Key.Key_PageDown, Qt.Key.Key_BracketRight):
            self.navigate.emit(1)
        elif ev.key() in (Qt.Key.Key_PageUp, Qt.Key.Key_BracketLeft):
            self.navigate.emit(-1)
        else:
            super().keyPressEvent(ev)

    def contextMenuEvent(self, ev) -> None:
        if self.chunk is None or self.camera is None or self.sam_mode or self.mask_mode:
            return
        sp = self.mapToScene(ev.pos())
        x, y = sp.x(), sp.y()  # scene units = pixels, first pixel centre at (0.5, 0.5) as in COLMAP
        menu = QMenu(self)
        near = self.flag_at(ev.pos())
        if near is None:
            radius = 15 / max(self.transform().m11(), 1e-9)
            near = self._nearest_projection(x, y, radius)
        if near is not None:
            pr = near.projections[self.camera.key]
            if not pr.measured:
                menu.addAction(tr("Conferma {0} dov'è (bandierina giusta)", near.label)).triggered.connect(
                    lambda: self._place(near, pr.x, pr.y))
            menu.addAction(tr("Sposta {0} qui", near.label)).triggered.connect(lambda: self._place(near, x, y))
        place = menu.addMenu(tr("Posiziona marker qui"))
        for m in self.chunk.markers:
            place.addAction(m.label).triggered.connect(lambda _=False, mm=m: self._place(mm, x, y))
        place.addSeparator()
        place.addAction(tr("Nuovo marker...")).triggered.connect(lambda: self._new_marker(x, y))
        if near is not None:
            menu.addAction(tr("Rimuovi proiezione di {0}", near.label)).triggered.connect(lambda: self._remove(near))
        menu.addSeparator()
        menu.addAction(tr("Foto successiva (Pagina giù)")).triggered.connect(lambda: self.navigate.emit(1))
        menu.addAction(tr("Foto precedente (Pagina su)")).triggered.connect(lambda: self.navigate.emit(-1))
        if self.camera.aligned:
            cam = self.camera
            menu.addSeparator()
            menu.addAction(tr("Guarda dalla foto nella vista 3D")).triggered.connect(
                lambda: self.look_requested.emit(cam))
        if self.context_hook is not None:
            self.context_hook(menu, x, y)
        menu.exec(ev.globalPos())

    def _place(self, marker, x, y) -> None:
        from ..markers import gcp

        self.chunk.add_marker_projection(marker, self.camera, x, y, pinned=True)
        gcp.exclude_photo(self.chunk, marker, self.camera.key, excluded=False)
        self.draw_markers()
        self.markers_changed.emit(marker)

    def _new_marker(self, x, y) -> None:
        names = {m.label for m in self.chunk.markers}
        n = 1
        while f"point {n}" in names:
            n += 1
        label, ok = QInputDialog.getText(self, tr("Nuovo marker"), tr("Etichetta:"), text=f"point {n}")
        if ok and label:
            m = self.chunk.add_marker(label)
            self._place(m, x, y)
            self.marker_created.emit(m)

    def _remove(self, marker) -> None:
        from ..markers import gcp

        marker.projections.pop(self.camera.key, None)
        gcp.exclude_photo(self.chunk, marker, self.camera.key)  # no blue flag goes back there
        self.draw_markers()
        self.markers_changed.emit(marker)

    def show_mask(self, mask: np.ndarray, color=(255, 60, 200)) -> None:
        rgba = np.zeros(mask.shape + (4,), np.uint8)
        rgba[mask] = (*color, 110)
        item = self.scene().addPixmap(QPixmap.fromImage(to_qimage(rgba)))
        self.items.append(item)
