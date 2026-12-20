"""What the views show, drawn for a plate at print resolution (:mod:`..io.print_sheet`).

:func:`shown` says what the 2D view (:class:`.image_views.RasterView`: orthophoto, DEM and the other rasters of the plan,
elevations, sections) shows now, in metres on the plane of the sheet: extent, centre, north, system, title.
:func:`plan_source` draws the window of a :class:`~..io.print_sheet.Sheet` at its size in pixels, strip by strip.

Nothing of the view is touched: its items are painted here one by one, in their order, on an image of this module. The
raster is read again from its file at the resolution of the print, with the colours of the whole. Pens, dots and labels
have on paper the size they have on a screen of 96 dpi (``SCREEN_DPI``), at any resolution. Qt paints in the thread of the
interface: :func:`plan_source` must be read there; between two strips whoever reads it can let the interface breathe.

The plane of the sheet is in metres, turned as the view is: for a raster that is north up in a projected system in metres
its coordinates are those of the system. ``Sheet.transform`` leads from it to the system (feet, degrees, a turned raster).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from typing import Iterator

import cv2
import numpy as np
import shiboken6
from PySide6.QtCore import QLineF, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontInfo, QImage, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import (QAbstractGraphicsShapeItem, QGraphicsEllipseItem, QGraphicsItem, QGraphicsLineItem,
                               QGraphicsPathItem, QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsSimpleTextItem, QGraphicsTextItem,
                               QGraphicsView, QStyleOptionGraphicsItem)

from ..core import crs as crs_mod
from ..core.progress import as_progress
from ..io import drawing_legend, print_sheet
from .i18n import tr
from .image_views import NOT_PRINTED, SegmentsItem, polyline_path

SCREEN_DPI = 96.0  # the screen the pens and the labels are measured on: a line of 2 pixels is 0.53 mm on paper
STRIP = 512  # rows of a strip
TILE = (1024, 256)  # the raster is read this many pixels of the print at a time
ACCURACY_MM = 0.2  # the most a length on the plate may differ from its ratio
DISTORTED = 0.01  # a projected system whose metres differ this much from those of the ground (Web Mercator) is corrected
CLASSES = ("zones", "coverage", "aspect")  # colours that mean a class: never blended
THINNEST = 1.01  # pixels: the thinnest line asked of Qt
BESIDE = 0.5  # mm between the dot of a point and its name
PALE = 200  # a label as light as this is outlined where the paper is white
MASK = 2048  # pixels of the longer side of the mask that tells
COVERED = 0.98  # ... unless this much of its box is on the raster
INK = "#202020"
RAMP = 96  # colours of the bar of a legend
MANY = 500  # vertices: a path of more is cut to the strip
HEIGHT_KEYS = ("quota_q", "quota", "elevation", "height", "z")  # the attributes of a feature that are its height
DASHES = 4000  # repetitions of a dash in one part
HATCHES = {Qt.BrushStyle.HorPattern: "-", Qt.BrushStyle.VerPattern: "|", Qt.BrushStyle.CrossPattern: "+",
           Qt.BrushStyle.BDiagPattern: "/", Qt.BrushStyle.FDiagPattern: "\\", Qt.BrushStyle.DiagCrossPattern: "x"}


# ------------------------------------------------------------------------------------------------ the plane of the sheet
def _matrix(t) -> np.ndarray:
    """An affine of rasterio, or the six numbers of ``Sheet.transform``, as a 3 x 3 matrix."""
    return np.array([[*tuple(t)[:3]], [*tuple(t)[3:6]], [0.0, 0.0, 1.0]], float)


def _apply(m: np.ndarray, x, y) -> tuple:
    return m[0, 0] * x + m[0, 1] * y + m[0, 2], m[1, 0] * x + m[1, 1] * y + m[1, 2]


def _qt(m: np.ndarray) -> QTransform:
    return QTransform(m[0, 0], m[1, 0], m[0, 1], m[1, 1], m[0, 2], m[1, 2])


class _System:
    """The coordinates of a view and how long their units are on the ground."""

    def __init__(self, crs=None):
        self.name, self.known, self.crs = "", False, None
        self.unit = 1.0  # metres (or radians)
        if crs is None or isinstance(crs, str) and crs_mod.is_local(crs):
            return
        try:
            system = crs_mod.to_pyproj(crs_mod.horizontal(crs if isinstance(crs, str) else crs.to_wkt()))
            if not (system.is_projected or system.is_geographic):
                return  # a local frame with a name
            code = system.to_epsg()
            self.unit = float(system.axis_info[0].unit_conversion_factor or 1.0)
        except Exception:  # noqa: BLE001 - a system PROJ cannot read: not known
            return
        self.crs, self.known = system, True
        self.name = f"{system.name} (EPSG:{code})" if code else system.name
        self.geographic = system.is_geographic

    def lonlat(self, x, y):
        if self.geographic:
            return np.degrees(np.asarray(x, float) * self.unit), np.degrees(np.asarray(y, float) * self.unit)
        from pyproj import Proj

        return Proj(self.crs)(x, y, inverse=True)

    def distance(self, x0, y0, x1, y1):
        """Metres on the ellipsoid between points."""
        lon0, lat0 = self.lonlat(x0, y0)
        lon1, lat1 = self.lonlat(x1, y1)
        return np.asarray(self.crs.get_geod().inv(lon0, lat0, lon1, lat1)[2], float)

    def metres(self, x: float, y: float) -> tuple[float, float, bool]:
        """Metres in a unit of X and of Y at a place, and whether they change from place to place: those of the
        ellipsoid for degrees and for a projection far from true size, else the metres of the projection itself."""
        if not self.known:
            return 1.0, 1.0, False
        d = (1e-3 if self.geographic else 100.0) / (math.degrees(1.0) * self.unit if self.geographic else self.unit)
        try:
            sx = float(self.distance(x - d, y, x + d, y)) / (2 * d)
            sy = float(self.distance(x, y - d, x, y + d)) / (2 * d)
        except Exception:  # noqa: BLE001 - out of the area of the projection
            sx = sy = float("nan")
        good = math.isfinite(sx) and math.isfinite(sy) and sx > 0 and sy > 0
        if self.geographic:
            if not good:
                raise ValueError(tr("Coordinate in gradi fuori dalla Terra: la vista non si può stampare in scala."))
            return sx, sy, True
        if good and max(abs(sx / self.unit - 1), abs(sy / self.unit - 1)) > DISTORTED:
            return sx, sy, True
        return self.unit, self.unit, False


def _system(view, crs, elevation: bool) -> _System:
    if elevation:  # metres on a wall (_refused says when they are not)
        return _System()
    own = None
    if view.path is not None:
        import rasterio

        try:
            with rasterio.open(view.path) as src:
                own = src.crs
        except (rasterio.errors.RasterioError, OSError):
            own = None
    found = _System(own)
    return found if found.known else _System(crs)


def _refused(crs, entry: dict | None) -> str:
    """Why an elevation cannot be in scale, for the user: its coordinates are in the unit of the system of its chunk
    (``crs``; the entry's own when it has one). "" when they are metres, or of a local frame."""
    entry = entry or {}
    system = _System(entry.get("crs") or crs)
    if not system.known:
        return ""
    name = crs_mod.horizontal(entry.get("crs") or crs)
    units = {a.unit_name for a in system.crs.axis_info[:2]} - {"metre", "meter"}
    frame = entry.get("frame") or {}
    place = frame.get("origin") or frame.get("centre") or next(iter(frame.get("vertices") or ()), None)
    if not units and not (place is not None and system.metres(float(place[0]), float(place[1]))[2]):
        return ""
    unit = tr("gradi") if system.geographic else tr("piedi") if any("foot" in u for u in units) else ", ".join(sorted(units)) \
        or tr("metri che non sono quelli del terreno")
    return tr("Il prospetto non si può stampare in scala: il sistema del chunk, {0}, è in {1}. Porta il chunk in un sistema "
              "metrico (per esempio UTM) e rifai il prospetto.", system.name if len(str(name)) > 40 else str(name), unit)


def _heights_text(crs, language: str) -> str:
    """What the heights of ``crs`` are above, for the title block; "" when the system does not say it."""
    from ..gnss import heights

    try:
        kind = heights.height_kind(crs)
        if kind == heights.ORTHOMETRIC:
            code = crs_mod.vertical_part(crs) or ""
            name = heights._heights_name(crs).removesuffix(" height")
            return f"{name} ({code})" if code.startswith("EPSG:") else name
        if kind == heights.ELLIPSOIDAL:
            name = crs_mod.to_pyproj(crs).ellipsoid.name
            return f"sopra l'ellissoide {name}" if language == "it" else f"above the ellipsoid {name}"
    except Exception:  # noqa: BLE001 - a system PROJ cannot read: nothing is known of its heights
        return ""
    return ""


def _height_unit(system: "_System", crs) -> str:
    """The unit of the heights: of the vertical part of the system, else (a projection) of its plan."""
    for text in (crs, system.crs):
        try:
            found = crs_mod.to_pyproj(text) if isinstance(text, str) else text
            parts = list(found.sub_crs_list) if found.is_compound else [found]
            upright = [a for part in parts if part.is_vertical for a in part.axis_info] or list(found.axis_info[2:])
        except Exception:  # noqa: BLE001 - a local frame, a system PROJ cannot read
            continue
        if upright:
            unit = upright[0].unit_name
            return "m" if unit in ("metre", "meter") else "ft" if "foot" in unit else unit
    if not system.known or system.geographic or abs(system.unit - 1) < 1e-9:
        return "m"
    return "ft" if abs(system.unit - 0.3048) < 1e-4 else system.crs.axis_info[0].unit_name


# the quantity of a raster of values, in Italian and in English, and its unit ("z": that of the heights)
QUANTITIES = {
    "dem": ("Quota", "Elevation", "z"), "diff": ("Differenza di quota", "Height difference", "z"),
    "sigma": ("Precisione del DEM (σ)", "Precision of the DEM (σ)", "z"), "slope": ("Pendenza", "Slope", "°"),
    "aspect": ("Esposizione", "Aspect", ""), "coverage": ("Foto che inquadrano il punto", "Photos framing the point", ""),
    "index": ("Indice", "Index", ""), "calc": ("Calcolatore raster", "Raster calculator", ""), "zones": ("Zone", "Zones", ""),
    "thermal": ("Temperatura", "Temperature", "°C"), "thermal_anomaly": ("Scarto di temperatura", "Temperature deviation", "°C"),
    "svf": ("Sky-view factor", "Sky-view factor", ""), "openness_pos": ("Openness positiva", "Positive openness", "°"),
    "openness_neg": ("Openness negativa", "Negative openness", "°"), "slrm": ("Rilievo locale (SLRM)", "Local relief (SLRM)", "z"),
    "msrm": ("Rilievo multiscala (MSRM)", "Multiscale relief (MSRM)", "z")}
COMPASS = (("N", "N"), ("NE", "NE"), ("E", "E"), ("SE", "SE"), ("S", "S"), ("SO", "SW"), ("O", "W"), ("NO", "NW"))


def _values_rgba(view, z: np.ndarray) -> np.ndarray:
    """Values in the colours of the view, as :func:`~.image_views.read_window_rgba` gives them."""
    from . import image_views as iv

    kind = view.kind
    if kind == "dem":  # each on flat ground: the shading of a level place
        return np.concatenate([iv.dem_colors(np.full((2, 2), v), 1.0, view._dem_range)[:1, :1] for v in z.ravel()], 1)
    if kind in ("index", "calc"):
        return iv.index_colors(z, view._dem_range, view.palette)
    if kind == "thermal":
        from ..engine.thermal import colours

        return colours(z, view._dem_range, view.thermal_palette)
    if kind in iv.RELIEF_KINDS:
        return iv.relief_colors(z, kind, view._dem_range)
    if kind in ("diff", "thermal_anomaly", "sigma", "slope"):
        return {"sigma": iv.sigma_colors, "slope": iv.slope_colors}.get(kind, iv.diff_colors)(z, view.diff_limit)[0]
    return {"aspect": iv.aspect_colors, "coverage": iv.coverage_colors, "zones": iv.zone_colors}[kind](z)


def _legend(view, system: "_System", crs, classes=None, heights: bool = True) -> print_sheet.Legend | None:
    """The legend of the raster shown; None when its colours are no values (an orthomosaic, a shading) or it is hidden.
    ``heights``: a DEM is one of heights (not the relief of an elevation)."""
    kind = view.kind
    if kind not in QUANTITIES or not view.has_raster() or not view.raster_visible:
        return None
    from .image_views import COVERAGE_COLORS

    it, en, unit = QUANTITIES[kind]
    named = re.search("«(.+)»", view.raster_title or "")
    if kind in ("index", "calc", "zones"):  # which one
        which = named.group(1) if named else view.path.stem
        it, en = f"{it} «{which}»", f"{en} «{which}»"
    low, high, labels = 0.0, 1.0, ()
    if kind == "aspect":
        values, labels = [*np.arange(0.0, 360.0, 45.0), -1.0], (*COMPASS, ("piano", "flat"))
    elif kind == "coverage":
        values = [float(lo) for lo, _rgb in COVERAGE_COLORS]
        ends = [int(v) - 1 for v in values[1:]]
        labels = tuple(f"{int(a)}" if a == b else f"{int(a)}–{b}" for a, b in zip(values, ends)) + (f"≥ {int(values[-1])}",)
    elif kind == "zones":
        most = int(round(np.nanmax(view.z))) if np.isfinite(view.z).any() else 0
        if most < 1:
            return None
        names = list(classes or ())[:most]
        labels = tuple(names) + tuple((f"Zona {i}", f"Zone {i}") for i in range(len(names) + 1, most + 1))
        values = range(1, most + 1)
    else:
        low, high = (-view.diff_limit, view.diff_limit) if kind in ("diff", "thermal_anomaly") else (0.0, view.diff_limit) \
            if kind in ("sigma", "slope") else view._dem_range
        values = np.linspace(low, high, RAMP)
    rgb = _values_rgba(view, np.array([list(values)], float))[0, :, :3].astype(float)
    rgb = 255.0 + (rgb - 255.0) * view.raster_opacity  # faded on the paper
    return print_sheet.Legend((it, en), _height_unit(system, crs) if unit == "z" else unit,
                              tuple("#%02x%02x%02x" % tuple(int(round(c)) for c in row) for row in rgb), float(low), float(high),
                              labels, kind == "dem" and heights, kind == "calc")  # a formula may give heights


def _turn(linear: np.ndarray) -> float:
    """The direction of the rows of a raster (its affine in metres), radians from the east; 0 when it is north up."""
    angle = math.atan2(linear[1, 0], linear[0, 0])
    return 0.0 if abs(angle) < 1e-9 else angle


def _to_world(view, system: _System, at: tuple[float, float]) -> tuple[np.ndarray, bool]:
    """The plane of the sheet -> the coordinates of the view (3 x 3), for a plate around ``at``; and whether it holds
    only there."""
    ux, uy, local = system.metres(*at)
    unit = np.diag([ux, uy])
    angle = _turn(unit @ _matrix(view.tr)[:2, :2])
    c, s = math.cos(angle), math.sin(angle)
    out = np.eye(3)
    out[:2, :2] = np.diag([1 / ux, 1 / uy]) @ np.array([[c, -s], [s, c]])
    if local:
        out[:2, 2] = at
    return out, local


@dataclass(frozen=True)
class Shown:
    """What the view shows now. ``window`` and ``centre``: metres on the plane of the sheet, with ``transform`` to the
    coordinates of the view (None when they are the same). ``north``: degrees from the top of the page, None when it
    is not known or on an elevation. ``crs``: the name of the system ("" when there is none). ``title``: the name of the
    raster. ``resolution``: metres of a pixel of the file, None without a raster. ``heights``: whether the ``y`` of an
    elevation is the height (False: metres upwards on a wall whose heights were not kept). ``refused``: why it cannot be
    printed in scale, in words for the user; "" when it can. ``legend``: of a raster of values, None for another.
    ``exaggeration``: how many times the heights of a 3D view are the true ones, None when they are true.
    ``height_labels``: there are labels written by the program from a height (spot heights): a plate with hidden
    coordinates leaves them out, their points and lines stay."""

    kind: str
    window: print_sheet.Window
    centre: tuple
    transform: tuple | None
    north: float | None
    crs: str
    crs_known: bool
    title: str
    resolution: float | None
    heights: bool = True
    refused: str = ""
    legend: print_sheet.Legend | None = None
    exaggeration: float | None = None
    height_labels: bool = False
    _crs: str | None = field(default=None, repr=False, compare=False)
    _view: object = field(default=None, repr=False, compare=False)
    _system: object = field(default=None, repr=False, compare=False)

    def at(self, centre) -> "Shown":
        """The same for a plate with its centre at ``centre``, metres on this plane. Degrees take the metres they have
        there: plane, ``centre`` and ``transform`` change together."""
        world = self.window.grid(*centre)
        m, local = _to_world(self._view, self._system, world)
        if not local:
            return replace(self, centre=tuple(float(v) for v in centre))
        back = np.linalg.inv(m)
        w = self.window
        corners = [_apply(back, *w.grid(x, y)) for x in (w.x0, w.x1) for y in (w.y0, w.y1)]
        return _shown(self, m, corners, (0.0, 0.0))

    def sheet_fields(self, centre=None) -> dict:
        """``kind``, ``centre``, ``transform``, ``north`` and ``legend`` of a :class:`~..io.print_sheet.Sheet` of this view, around
        its centre or ``centre`` (metres on this plane)."""
        s = self if centre is None else self.at(centre)
        return {"kind": s.kind, "centre": s.centre, "transform": s.transform, "north": s.north, "legend": s.legend}

    def unscaled_fields(self) -> dict:
        """The fields of a plate without a ratio: of a perspective, and of a 3D view that cannot be in scale
        (``refused``), which the plate then says."""
        return {"kind": "perspective" if self.kind == "perspective" else "ortho3d", "scale": None, "legend": self.legend}

    def heights_text(self, language: str) -> str:
        """What the heights are above, to propose in the title block: the vertical part of the system of the chunk, or
        the ellipsoid of one with such heights. "" when it is not known, and where heights are not shown."""
        return _heights_text(self._crs, language) if self.heights else ""

    def paper_dpi(self, scale: float) -> float | None:
        """The pixels of the raster in an inch of a plate 1:``scale``; None without a raster. Under the resolution of the
        print the raster is the limit: it is interpolated, nothing is added."""
        return None if self.resolution is None else 0.0254 * float(scale) / self.resolution


def _shown(base: Shown, m: np.ndarray, corners, centre=None) -> Shown:
    transform = None if np.array_equal(m, np.eye(3)) else tuple(float(v) for v in m[:2].ravel())
    xy = np.asarray(corners, float)
    (x0, y0), (x1, y1) = xy.min(0), xy.max(0)
    window = print_sheet.Window(float(x0), float(y0), float(x1), float(y1), transform)
    north = print_sheet.grid_north(transform) + 0.0 if base.crs_known and base.kind == "plan" else None
    return replace(base, window=window, transform=transform, north=north,
                   centre=centre or (float(x0 + x1) / 2, float(y0 + y1) / 2))


def _height_label(label, attrs: dict) -> bool:
    """Whether the text of ``label`` is a height of its feature as the program writes it: a number that is the value of
    one of its heights. A text of the user stays, whatever it says."""
    text = label.text().strip().replace("−", "-").removesuffix("m").rstrip()
    number = re.fullmatch(r"[+±]?(-?\d+(?:[.,](\d+))?)", text)
    if not number:
        return False
    value, decimals = float(number[1].replace(",", ".")), len(number[2] or "")
    for key in HEIGHT_KEYS if decimals else HEIGHT_KEYS[:-1]:  # "12" beside a z may be the name of a marker
        try:
            if abs(float(attrs.get(key)) - value) <= 0.5 * 10.0 ** -decimals + 1e-9:
                return True
        except (TypeError, ValueError):
            continue
    return False


def _height_labels(view) -> list:
    """The labels shown that say a height."""
    return [label for layer in view.layers.values() for _item, label, attrs in layer["features"]
            if label is not None and label.isVisible() and _height_label(label, attrs)]


def _visible_rect(view) -> QRectF:
    """The part of the scene in the view, without the emptiness around rasters and drawings."""
    full = QRectF(QGraphicsView.sceneRect(view)).united(view.raster_rect())
    for layer in view.layers.values():
        for item, _label, _attrs in layer["features"]:
            if not item.isVisible():
                continue
            if item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations:
                full = full.united(QRectF(item.scenePos(), item.scenePos()).adjusted(-1e-6, -1e-6, 1e-6, 1e-6))
            else:
                full = full.united(item.sceneBoundingRect())
    rect = view.mapToScene(view.viewport().rect()).boundingRect().intersected(full)
    return full if rect.isEmpty() else rect


def shown(view, crs: str | None = None, elevation: dict | None = None, classes=None) -> Shown | None:
    """What ``view`` shows now, for the window of the prints; None when it shows nothing. ``crs``: the system of the
    chunk, for a raster whose file has none, for an empty frame (None when its coordinates are no place of the world: the
    frame of a section of soil), for the units of an elevation. ``elevation``: the entry of the elevation or section shown
    (``chunk.meta["elevations"]``), None on the plan. ``classes``: the names of the classes of a zoning, from the lowest
    (the view knows only their numbers)."""
    if view.tr is None:
        return None
    system = _system(view, crs, elevation is not None)
    rect = _visible_rect(view)
    tr_ = _matrix(view.tr)
    world = [_apply(tr_, x, y) for x in (rect.left(), rect.right()) for y in (rect.top(), rect.bottom())]
    at = _apply(tr_, rect.center().x(), rect.center().y())
    m, local = _to_world(view, system, at)
    resolution = None
    if view.has_raster():
        ground = np.linalg.inv(m)[:2, :2] @ _to_file(view)[0][:2, :2]
        resolution = float(np.hypot(*ground).max())
    base = Shown("plan" if elevation is None else "elevation", None, None, None, None, system.name, system.known,
                 view.raster_title, resolution, elevation is None or bool(elevation.get("v_is_height")),
                 "" if elevation is None else _refused(crs, elevation),
                 _legend(view, system, crs, classes, elevation is None), None, bool(_height_labels(view)),
                 (elevation or {}).get("crs") or crs, view, system)
    back = np.linalg.inv(m)
    return _shown(base, m, [_apply(back, *w) for w in world], (0.0, 0.0) if local else None)


def _check_metres(sheet, system: _System) -> None:
    """``ValueError`` when a length of the plate would not be in its ratio."""
    w, scale = print_sheet.window(sheet), round(float(sheet.scale), 1)
    ux, uy, local = system.metres(*w.grid(*sheet.centre))
    if local:  # on the ellipsoid: the sides and the diagonals
        p = np.array([(w.x0, w.y0), (w.x1, w.y0), (w.x1, w.y1), (w.x0, w.y1)])
        a, b = p[[0, 1, 2, 3, 0, 1]], p[[1, 2, 3, 0, 2, 3]]
        true = system.distance(*w.grid(*a.T), *w.grid(*b.T))
        off = float(np.abs(true - np.hypot(*(a - b).T)).max()) * 1000 / scale
        if not off <= ACCURACY_MM:
            most = scale * ACCURACY_MM / off if off > 0 else 0  # the error grows with the side of the window
            good = [s for s in (*print_sheet.SCALES, 2000, 5000, 10_000, 20_000, 50_000) if s <= most]
            raise ValueError(tr("Con coordinate in gradi (o in una proiezione non in misura vera) una tavola così estesa "
                                "non è in scala ovunque: usa 1:{0} o più grande, o un foglio più piccolo.",
                                good[-1] if good else max(1, int(most))))
        return
    m = np.diag([ux, uy]) @ _matrix(sheet.transform or (1, 0, 0, 0, 1, 0))[:2, :2]
    stretch = np.abs(np.linalg.svd(m, compute_uv=False) - 1).max() * math.hypot(w.x1 - w.x0, w.y1 - w.y0)
    if stretch * 1000 / scale > ACCURACY_MM or np.linalg.det(m) < 0:
        raise ValueError("transform: the plane of the sheet is not in metres")


# ------------------------------------------------------------------------------------------------ images, resampled
def _sample(image: np.ndarray, to_image: np.ndarray, box: tuple[int, int, int, int], size: tuple[float, float],
            origin: tuple[float, float] = (0.0, 0.0), nearest: bool = False) -> np.ndarray:
    """``image`` (premultiplied RGBA) on the pixels ``box`` (x0, y0, x1, y1) of the print. ``to_image``: from the print to
    the pixels of the whole image, ``size`` wide and high, of which ``image`` is the part that starts at ``origin``.

    A pixel depends on its place alone, not on the box it is asked with: parts made one by one join without a seam.
    Where the image is finer than the print a pixel is the mean of several samples; where it is coarser, interpolated."""
    x0, y0, x1, y1 = box
    ratio = float(np.hypot(to_image[:2, 0], to_image[:2, 1]).max())
    n = 1 if nearest else min(max(math.ceil(ratio - 1e-6), 1), 8)
    xs = (np.arange((x1 - x0) * n) + 0.5) / n + x0
    ys = (np.arange((y1 - y0) * n) + 0.5) / n + y0
    cols, rows = _apply(to_image, xs[None, :], ys[:, None])
    shape = (len(ys), len(xs))
    cols, rows = np.broadcast_to(cols, shape), np.broadcast_to(rows, shape)
    inside = (cols >= 0) & (cols <= size[0]) & (rows >= 0) & (rows <= size[1])
    out = cv2.remap(image, (cols - origin[0] - 0.5).astype(np.float32), (rows - origin[1] - 0.5).astype(np.float32),
                    cv2.INTER_NEAREST if nearest else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    out[~inside] = 0
    return out if n == 1 else cv2.resize(out, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)


def _premultiplied(rgba: np.ndarray) -> np.ndarray:
    alpha = rgba[..., 3:].astype(np.uint16)
    if (alpha == 255).all():
        return np.ascontiguousarray(rgba)
    return np.dstack([((rgba[..., :3] * alpha + 127) // 255).astype(np.uint8), rgba[..., 3]])


def _to_file(view) -> tuple[np.ndarray, tuple[int, int]]:
    """Pixels of the file -> coordinates of the view, and the size of the file."""
    (sw, sh), (bw, bh) = view._src_size, view._base_size
    return _matrix(view.tr) @ np.diag([bw / sw, bh / sh, 1.0]), (sw, sh)


class _Raster:
    """The raster of the view, read again from its file at the resolution of the print."""

    def __init__(self, view, to_world: np.ndarray):
        """``to_world``: pixels of the print -> coordinates of the view."""
        import rasterio

        self.view, self.to_world, self.mask = view, to_world, None
        georef, size = _to_file(view)
        try:
            with rasterio.open(view.path) as src:
                same = (src.width, src.height) == size
                levels = src.overviews(1)
        except (rasterio.errors.RasterioError, OSError) as exc:
            raise ValueError(tr("Il file del raster mostrato non si legge: {0}", str(exc))) from exc
        if not same:
            raise ValueError(tr("Il file del raster è cambiato da quando è mostrato: mostralo di nuovo e ripeti."))
        to_file = np.linalg.inv(georef) @ to_world
        step = float(np.hypot(to_file[:2, 0], to_file[:2, 1]).min())  # pixels of the file in one of the print
        # the overview (its pixels as they are: a window of it read at another size would fall on other pixels from one
        # strip to the next), then whole blocks of 2, 4, 8... of its pixels; never coarser than the print
        fine = [i for i, o in enumerate(levels) if o <= step * (1 + 1e-6)]
        self.overview = max(fine, key=lambda i: levels[i]) if fine else None
        if self.overview is not None:
            with rasterio.open(view.path, overview_level=self.overview) as src:
                level = src.width, src.height
            to_file = np.diag([level[0] / size[0], level[1] / size[1], 1.0]) @ to_file
            step = float(np.hypot(to_file[:2, 0], to_file[:2, 1]).min())
            size = level
        self.block = 1
        while self.block * 2 <= step * (1 + 1e-6) and self.block * 2 <= min(size):
            self.block *= 2
        self.to_blocks = np.diag([1 / self.block, 1 / self.block, 1.0]) @ to_file
        self.size = size[0] / self.block, size[1] / self.block  # the last block may be a part of one
        self.blocks = size[0] // self.block, size[1] // self.block
        self.nearest = view.kind in CLASSES

    def _tile(self, box) -> np.ndarray | None:
        x0, y0, x1, y1 = box
        cols, rows = _apply(self.to_blocks, np.array([x0, x1, x0, x1], float), np.array([y0, y0, y1, y1], float))
        margin = 3  # the interpolation, and the slope of the relief
        c0, r0 = max(math.floor(cols.min()) - margin, 0), max(math.floor(rows.min()) - margin, 0)
        c1 = min(math.ceil(cols.max()) + margin, self.blocks[0])
        r1 = min(math.ceil(rows.max()) + margin, self.blocks[1])
        if c1 <= c0 or r1 <= r0:
            return None
        b = self.block
        # never a single row or column: the relief has no slope there
        c0, r0 = min(c0, max(c1 - 2, 0)), min(r0, max(r1 - 2, 0))
        rgba = self.view.read_raster((c0 * b, r0 * b, (c1 - c0) * b, (r1 - r0) * b), (r1 - r0, c1 - c0), self.overview)
        return _sample(_premultiplied(rgba), self.to_blocks, box, self.size, (c0, r0), self.nearest)

    def covered(self, box, size: tuple[int, int]) -> float:
        """How much of the part of ``box`` on the print (``size``, pixels) has the raster under it, 0 to 1. Read from a
        reduced mask of the whole window made the first time: there can be thousands of labels."""
        if self.mask is None:
            f = max(1.0, max(size) / MASK)
            w, h = max(1, round(size[0] / f)), max(1, round(size[1] / f))
            small = _Raster(self.view, self.to_world @ np.diag([size[0] / w, size[1] / h, 1.0]))
            on = small.strip(0, w, h)[..., 3] > 127
            self.mask = np.pad(on.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        h, w = (n - 1 for n in self.mask.shape)
        fx, fy = w / size[0], h / size[1]
        x0, y0 = min(max(math.floor(box[0] * fx), 0), w - 1), min(max(math.floor(box[1] * fy), 0), h - 1)
        x1, y1 = min(max(math.ceil(box[2] * fx), x0 + 1), w), min(max(math.ceil(box[3] * fy), y0 + 1), h)
        m = self.mask
        return float(m[y1, x1] - m[y0, x1] - m[y1, x0] + m[y0, x0]) / ((x1 - x0) * (y1 - y0))

    def strip(self, top: int, width: int, rows: int) -> np.ndarray:
        out = np.zeros((rows, width, 4), np.uint8)
        for y in range(top, top + rows, TILE[1]):
            for x in range(0, width, TILE[0]):
                box = x, y, min(x + TILE[0], width), min(y + TILE[1], top + rows)
                tile = self._tile(box)
                if tile is not None:
                    out[y - top:box[3] - top, x:box[2]] = tile
        return out


# ------------------------------------------------------------------------------------------------ the drawings
class _PaperPainter(QPainter):
    """A painter whose cosmetic pens, which have a width in pixels of the device, are as wide as on the screen. The
    items written in Python (those of the plugins too) set their pens through it."""

    ppg_k = 1.0

    def setPen(self, pen) -> None:  # noqa: N802 - Qt's name
        super().setPen(_paper_pen(pen, self.ppg_k) if isinstance(pen, QPen) else pen)


def _paper_pen(pen: QPen, k: float) -> QPen:
    if not pen.isCosmetic():
        return pen
    pen, width = QPen(pen), (pen.widthF() or 1.0) * k
    if width < THINNEST:  # a preview: Qt draws a line of one pixel in steps that begin at the edge of the image, so that
        colour = pen.color()  # strips do not join; a little wider it does not, and paler it weighs the same
        colour.setAlphaF(colour.alphaF() * width / THINNEST)
        pen.setColor(colour)
        width = THINNEST
    pen.setWidthF(width)
    pen.setCosmetic(True)
    return pen


def _text_factor() -> float:
    """How much larger a font in points is on a screen of 96 dpi than Qt makes it here (a Mac counts 72 in an inch)."""
    font = QFont()
    font.setPointSizeF(72.0)
    return SCREEN_DPI / max(QFontInfo(font).pixelSize(), 1)


def _polygon(points: np.ndarray) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in points.tolist()])


class _Line:
    """A polyline in pixels of the print, with the length run at each vertex."""

    def __init__(self, points: np.ndarray):
        self.points = points
        self.lengths = np.concatenate([[0.0], np.hypot(*np.diff(points, axis=0).T).cumsum()])

    def inside(self, x0: float, y0: float, x1: float, y1: float, dash: float, pen: QPen) -> list[tuple[np.ndarray, float]]:
        """The parts of it in a rectangle: their points, and the length run where each begins. ``dash``: the width of a
        dashed pen: a part is then cut at every DASHES repetitions too (over 10,000 Qt draws a line solid)."""
        a, d = self.points[:-1], np.diff(self.points, axis=0)
        if not len(a):
            return []
        t0, t1 = np.zeros(len(a)), np.ones(len(a))
        with np.errstate(divide="ignore", invalid="ignore"):
            for axis, lo, hi in ((0, x0, x1), (1, y0, y1)):
                still = d[:, axis] == 0
                u, v = (lo - a[:, axis]) / d[:, axis], (hi - a[:, axis]) / d[:, axis]
                within = (a[:, axis] >= lo) & (a[:, axis] <= hi)
                t0 = np.maximum(t0, np.where(still, np.where(within, 0.0, 2.0), np.fmin(u, v)))
                t1 = np.minimum(t1, np.where(still, 1.0, np.fmax(u, v)))
        keep = np.nonzero(t0 < t1)[0]
        if not len(keep):
            return []
        # a part goes on from a segment to the next when the first is kept to its end and the next from its start
        ends = (np.diff(keep) > 1) | (t1[keep[:-1]] < 1) | (t0[keep[1:]] > 0)
        out = []
        for ids in np.split(keep, np.nonzero(ends)[0] + 1):
            i, j = ids[0], ids[-1]
            end = self.points[j + 1] if t1[j] == 1 else a[j] + t1[j] * d[j]  # the very vertex: Qt joins a closed line there
            points = np.vstack([a[i] + t0[i] * d[i], self.points[i + 1:j + 1], end])
            out.append((points, float(self.lengths[i] + t0[i] * (self.lengths[i + 1] - self.lengths[i]))))
        if not dash and len(out) > 1 and (out[0][0][0] == out[-1][0][-1]).all():  # a closed line seen across its start
            points, start = out.pop()
            out[0] = np.vstack([points, out[0][0][1:]]), start
        if dash:
            most = DASHES * dash * sum(pen.dashPattern())
            out = [piece for points, start in out for piece in _pieces(points, start, most)]
        return out


def _pieces(points: np.ndarray, start: float, most: float) -> list[tuple[np.ndarray, float]]:
    """A polyline cut at every ``most`` of its length, each piece with the length run where it begins."""
    run = np.concatenate([[0.0], np.hypot(*np.diff(points, axis=0).T).cumsum()])
    if run[-1] <= most:
        return [(points, start)]
    out, marks = [], np.append(np.arange(0.0, run[-1], most), run[-1])
    for a, b in zip(marks[:-1], marks[1:]):
        ends = np.column_stack([np.interp([a, b], run, points[:, k]) for k in (0, 1)])
        out.append((np.vstack([ends[:1], points[(run > a) & (run < b)], ends[1:]]), start + a))
    return out


class _Drawn:
    """An item of the scene as it goes on the print: in which place, how opaque, over which rows."""

    def __init__(self, item, to_paper: QTransform, k: float, text: float, raster, size: tuple[int, int], aside: float = 0.0):
        """``aside``: pixels of the screen between the point the item is at and the item: at its right, at its left when
        there is no room there (where more of it shows when there is none at the left either)."""
        self.item, self.k, self.opacity, self.size = item, k, item.effectiveOpacity(), size
        m = item.deviceTransform(to_paper)  # on a screen of 96 dpi, where marks and labels have their size
        if isinstance(item, (QGraphicsSimpleTextItem, QGraphicsTextItem)) and item.font().pointSizeF() > 0:
            m = QTransform.fromScale(text, text) * m
        if aside:
            rect, page = m.mapRect(item.boundingRect()), size[0] / k
            at, right, left = rect.left(), page - rect.left() - aside, rect.left() - aside  # the point, the rooms
            if 0 <= at <= page and rect.width() > right and (rect.width() <= left or left > right):
                aside = -aside - rect.width()
            m = m * QTransform.fromTranslate(aside, 0.0)
        self.matrix = m * QTransform.fromScale(k, k)
        self.image = self.lines = self.outline = None
        rect = self.matrix.mapRect(item.boundingRect())
        pen = item.pen() if isinstance(item, QAbstractGraphicsShapeItem) else None
        margin = k * (2.0 * max(pen.widthF(), 1.0) + 2.0 if pen is not None else 24.0)
        self.top, self.bottom = rect.top() - margin, rect.bottom() + margin
        self.left, self.right = rect.left() - margin, rect.right() + margin
        self.raster, self.pale = raster, False
        if isinstance(item, QGraphicsSimpleTextItem) and pen.style() == Qt.PenStyle.NoPen:
            c = item.brush().color()
            self.pale = min(c.red(), c.green(), c.blue()) >= PALE
            self.box = math.floor(rect.left()), math.floor(rect.top()), math.ceil(rect.right()), math.ceil(rect.bottom())

    def alive(self) -> bool:
        return shiboken6.isValid(self.item) and self.item.scene() is not None

    def _outline(self):
        """A pale label with a dark edge, when it is on the paper: the view has a grey behind it, the paper is white."""
        if self.pale:
            self.pale = False  # decided once, the same in every strip
            if self.raster is None or self.raster.covered(self.box, self.size) < COVERED:
                copy = QGraphicsSimpleTextItem(self.item.text())
                copy.setFont(self.item.font())
                copy.setBrush(self.item.brush())
                copy.setPen(QPen(QColor(INK), 2.0))
                self.outline = copy
        return self.outline

    def _path(self):
        if isinstance(self.item, QGraphicsPathItem):
            return self.item.path()
        if isinstance(self.item, QGraphicsLineItem):
            line = self.item.line()
            return polyline_path([line.p1(), line.p2()])
        path = QPainterPath()
        if isinstance(self.item, QGraphicsRectItem):
            path.addRect(self.item.rect())
        else:
            path.addEllipse(self.item.rect())
        return path

    def _shape(self, p: _PaperPainter, move: QTransform, top: int, rows: int) -> None:
        """A path, a rectangle, a line, an ellipse. A dashed line, or one of many vertices, is cut to the strip first:
        Qt would begin the dashes again at its edge, draw a very long line solid, go through all of it for each strip."""
        pen, path = _paper_pen(self.item.pen(), self.k), self._path()
        drawn, dashed = pen.style() != Qt.PenStyle.NoPen, pen.style() not in (Qt.PenStyle.NoPen, Qt.PenStyle.SolidLine)
        cut = drawn and pen.isCosmetic() and (dashed or path.elementCount() > MANY)
        brush = self.item.brush() if isinstance(self.item, QAbstractGraphicsShapeItem) else QBrush()
        if brush.style() in HATCHES:
            self._hatch(p, move, path, brush, top, rows)
            brush = QBrush()
        if not cut or brush.style() != Qt.BrushStyle.NoBrush:
            p.setBrush(brush)
            QPainter.setPen(p, QPen(Qt.PenStyle.NoPen) if cut else pen)
            p.drawPath(path)
        if not cut:
            return
        if self.lines is None:
            self.lines = [_Line(np.array([(q.x(), q.y()) for q in polygon])) for polygon in path.toSubpathPolygons(self.matrix)]
        margin = 4.0 * pen.widthF() + 4.0
        runs = [run for line in self.lines for run in line.inside(-margin, top - margin, self.size[0] + margin,
                                                                 top + rows + margin, pen.widthF() if dashed else 0.0, pen)]
        if not runs:
            return
        p.setWorldTransform(move)
        out = QPainterPath()
        out.setFillRule(Qt.FillRule.WindingFill)
        if not dashed:
            for points, _start in runs:
                out.addPolygon(_polygon(points))
            p.setBrush(QBrush())
            QPainter.setPen(p, pen)
            p.drawPath(out)
            return
        stroker = QPainterPathStroker()
        stroker.setWidth(pen.widthF())
        stroker.setCapStyle(pen.capStyle())
        stroker.setJoinStyle(pen.joinStyle())
        stroker.setMiterLimit(pen.miterLimit())
        stroker.setDashPattern(pen.dashPattern())
        for points, start in runs:
            stroker.setDashOffset(pen.dashOffset() + start / pen.widthF())
            out.addPath(stroker.createStroke(polyline_path(points.tolist())))
        p.fillPath(out, pen.brush())

    def _hatch(self, p: _PaperPainter, move: QTransform, path: QPainterPath, brush: QBrush, top: int, rows: int) -> None:
        """A hatch, as large on paper as on the screen: the pattern of Qt is in pixels of the print, finer the more there
        are. Its lines are at their place on the page, the same in every strip."""
        m = 4.0 * self.k + 4.0  # the ends of the lines are out of the strip
        box = max(self.left, -m), max(self.top, top - m), min(self.right, self.size[0] + m), min(self.bottom, top + rows + m)
        if box[2] <= box[0] or box[3] <= box[1]:
            return
        mm = self.k * SCREEN_DPI / 25.4
        lines = drawing_legend.hatch_lines(HATCHES[brush.style()], box, drawing_legend.HATCH_MM * mm)
        p.save()
        p.setClipPath(path, Qt.ClipOperation.IntersectClip)
        p.setWorldTransform(move)
        QPainter.setPen(p, QPen(brush.color(), max(drawing_legend.HATCH_WIDTH * mm, THINNEST)))
        p.drawLines([QLineF(*line) for line in lines])
        p.restore()

    def _segments(self, p: _PaperPainter, move: QTransform, top: int, rows: int) -> None:
        """The segments and the dots of the strip: a TIN has hundreds of thousands elsewhere."""
        item, q = self.item, self.matrix
        if self.lines is None:
            linear, shift = np.array([[q.m11(), q.m12()], [q.m21(), q.m22()]]), np.array([q.dx(), q.dy()])
            self.lines = item.segments @ linear + shift, item.dots @ linear + shift
        segments, dots = self.lines
        p.setWorldTransform(move)
        for xy, pen in ((segments, item.pen()), (dots[:, None, :], item.dot_pen())):
            m = 2.0 * max(pen.widthF(), 1.0) * self.k + 4.0
            lo, hi = xy.min(1), xy.max(1)
            xy = xy[(hi[:, 0] > -m) & (lo[:, 0] < self.size[0] + m) & (hi[:, 1] > top - m) & (lo[:, 1] < top + rows + m)]
            if not len(xy):
                continue
            p.setPen(pen)
            if xy.shape[1] == 2:
                p.drawLines([QLineF(*a, *b) for a, b in xy.tolist()])
            else:
                p.drawPoints(_polygon(xy[:, 0]))

    def _pixmap(self, p: _PaperPainter, top: int, width: int, rows: int) -> None:
        item = self.item
        box = (max(math.floor(self.left), 0), max(math.floor(self.top), top), min(math.ceil(self.right), width),
               min(math.ceil(self.bottom), top + rows))
        if box[2] <= box[0] or box[3] <= box[1]:
            return
        if self.image is None:
            q, ratio, at = self.matrix, item.pixmap().devicePixelRatio(), item.offset()
            place = np.array([[q.m11(), q.m21(), q.dx()], [q.m12(), q.m22(), q.dy()], [0.0, 0.0, 1.0]])
            place = place @ np.array([[1 / ratio, 0, at.x()], [0, 1 / ratio, at.y()], [0, 0, 1.0]])
            self.to_image = np.linalg.inv(place)
            pixmap, (w, h) = item.pixmap(), self.size
            cols, rows_ = _apply(self.to_image, np.array([0, w, 0, w], float), np.array([0, 0, h, h], float))
            x0, y0 = max(math.floor(cols.min()) - 8, 0), max(math.floor(rows_.min()) - 8, 0)
            x1, y1 = min(math.ceil(cols.max()) + 8, pixmap.width()), min(math.ceil(rows_.max()) + 8, pixmap.height())
            if x1 <= x0 or y1 <= y0:
                self.right = -1.0  # none of it is on the page
                return
            self.image = _pixmap_rgba(pixmap, QRect(x0, y0, x1 - x0, y1 - y0))  # the part on the page alone
            self.to_image = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1.0]]) @ self.to_image
            while min(self.image.shape[:2]) >= 2 and np.hypot(self.to_image[:2, 0], self.to_image[:2, 1]).min() > 4:
                h, w = self.image.shape[:2]  # much finer than the print: halved, the samples then see all of it
                self.image = cv2.resize(self.image, (max(w // 2, 1), max(h // 2, 1)), interpolation=cv2.INTER_AREA)
                self.to_image = np.diag([self.image.shape[1] / w, self.image.shape[0] / h, 1.0]) @ self.to_image
        h, w = self.image.shape[:2]
        part = _sample(self.image, self.to_image, box, (w, h),
                       nearest=item.transformationMode() == Qt.TransformationMode.FastTransformation)
        _draw_rgba(p, part, box[0], box[1] - top)

    def paint(self, p: _PaperPainter, top: int, width: int, rows: int) -> None:
        if self.bottom < top or self.top > top + rows or self.right < 0 or self.left > width:
            return
        item, move = self.item, QTransform.fromTranslate(0, -top)
        p.save()
        try:
            p.setOpacity(self.opacity)
            if isinstance(item, QGraphicsPixmapItem):
                self._pixmap(p, top, width, rows)
                return
            p.setWorldTransform(self.matrix * move)
            if isinstance(item, (QGraphicsPathItem, QGraphicsRectItem, QGraphicsLineItem, QGraphicsEllipseItem)) and (
                    not isinstance(item, QGraphicsEllipseItem) or item.spanAngle() % 5760 == 0):
                self._shape(p, move, top, rows)
                return
            if type(item) is SegmentsItem:
                self._segments(p, move, top, rows)
                return
            option = QStyleOptionGraphicsItem()
            option.exposedRect = item.boundingRect()
            outline = self._outline()
            if outline is not None:
                outline.paint(p, option, None)
            item.paint(p, option, None)
        finally:
            p.restore()


def _pixmap_rgba(pixmap, part: QRect) -> np.ndarray:
    image = pixmap.toImage()
    image = (image if part == image.rect() else image.copy(part)).convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    return rows[:, :image.width() * 4].reshape(image.height(), image.width(), 4).copy()


def _draw_rgba(p: QPainter, rgba: np.ndarray, x: int, y: int) -> None:
    """Premultiplied RGBA, its pixels on those of the device."""
    rgba = np.ascontiguousarray(rgba)
    h, w = rgba.shape[:2]
    image = QImage(rgba.data, w, h, 4 * w, QImage.Format.Format_RGBA8888_Premultiplied)
    p.setWorldTransform(QTransform())
    p.drawImage(QPointF(x, y), image)


def printed_items(view, heights: bool = True) -> list:
    """The items of the scene that go on the print, from the lowest; without ``heights`` not the labels that say one."""
    tools = {id(it) for it in view.editing_items() + ([] if heights else _height_labels(view))}
    if view._detail_item is not None:  # the raster is read again where its reduced copy is
        tools.add(id(view._detail_item))
    return [it for it in view.scene().items(Qt.SortOrder.AscendingOrder)
            if it.isVisible() and id(it) not in tools and not it.data(NOT_PRINTED)]


def _items(view, to_paper: QTransform, k: float, raster, size: tuple[int, int], heights: bool = True) -> list[_Drawn]:
    """:func:`printed_items` as they are on the print."""
    text = _text_factor()
    under = raster if view.raster_opacity >= 1.0 else None
    # the name of a point starts in its middle: on paper beside its dot and inside the frame, it can be read whole
    beside = {id(label): item.boundingRect().right() + BESIDE / 25.4 * SCREEN_DPI
              for layer in view.layers.values() for item, label, _attrs in layer["features"]
              if label is not None and isinstance(item, QGraphicsEllipseItem)}
    return [_Drawn(it, to_paper, k, text, under, size, beside.get(id(it), 0.0)) for it in printed_items(view, heights)]


# ------------------------------------------------------------------------------------------------ the strips
def unscaled_window(now: print_sheet.Window, w: float, h: float) -> print_sheet.Window:
    """What a plate without a ratio shows in a room ``w`` by ``h``: all of ``now``, in the middle."""
    half = max((now.x1 - now.x0) / w, (now.y1 - now.y0) / h) / 2
    x, y = (now.x0 + now.x1) / 2, (now.y0 + now.y1) / 2
    return print_sheet.Window(x - half * w, y - half * h, x + half * w, y + half * h, now.transform)


def plan_source(view, sheet, dpi: float, crs: str | None = None, progress=None, strip: int = STRIP,
                elevation: dict | None = None) -> Iterator:
    """The image of ``sheet`` drawn from what ``view`` shows now: ``(top, array)``, RGB, ``strip`` rows at a time, for
    :func:`~..io.print_sheet.write`. For a plan and for an elevation (``sheet`` made with :meth:`Shown.sheet_fields`);
    ``crs`` and ``elevation`` as in :func:`shown`. A sheet without a ratio (:meth:`Shown.unscaled_fields`: an elevation that
    is ``refused``) shows all that the view does. With ``show_coordinates`` False the labels that say a height are left
    out (``Shown.height_labels``).

    Refused here, before any drawing (``ValueError``, in words for the user): nothing shown, a file of the raster that is
    gone or changed, a window too wide for a true scale in degrees, an elevation whose system is not in metres. The strips are drawn as they are asked for, in the
    thread of the interface; ``progress`` is told after each, and can cancel. ``RuntimeError`` when the view shows
    something else meanwhile."""
    if view.tr is None:
        raise ValueError(tr("Costruisci prima l'ortofoto o il DEM."))
    unscaled = sheet.kind == "ortho3d" and sheet.scale is None
    if sheet.kind not in ("plan", "elevation") and not unscaled:
        raise ValueError(f"kind: plan or elevation, not {sheet.kind!r}")
    if sheet.kind == "elevation":
        why = _refused(crs, elevation)
        if why:
            raise ValueError(why)
    if sheet.show_legend and sheet.legend is not None:
        now = _legend(view, _system(view, crs, sheet.kind == "elevation"), crs)
        if now is None or (now.colours, now.low, now.high) != (sheet.legend.colours, sheet.legend.low, sheet.legend.high):
            raise ValueError(tr("La legenda della tavola non è quella dei colori della vista: aggiornala."))
    if int(strip) < 1:
        raise ValueError("strip: one row at least")
    w, h = print_sheet.pixels(sheet, dpi)
    if unscaled:
        win = unscaled_window(shown(view, crs, elevation).window, w, h)
    else:
        win = print_sheet.window(sheet)
        _check_metres(sheet, _system(view, crs, sheet.kind == "elevation"))
    sx, sy = (win.x1 - win.x0) / w, (win.y1 - win.y0) / h
    to_world = _matrix(win.transform or (1, 0, 0, 0, 1, 0)) @ np.array([[sx, 0, win.x0], [0, -sy, win.y1], [0, 0, 1.0]])
    k = float(dpi) / SCREEN_DPI
    scene = np.diag([1 / k, 1 / k, 1.0]) @ np.linalg.inv(np.linalg.inv(_matrix(view.tr)) @ to_world)
    raster = _Raster(view, to_world) if view.has_raster() and view.raster_visible else None
    return _strips(view, _qt(scene), k, raster, (w, h), int(strip), as_progress(progress), bool(sheet.show_coordinates))


def _strips(view, to_paper: QTransform, k: float, raster, size: tuple[int, int], rows: int, progress, heights: bool) -> Iterator:
    w, h = size
    shown_tr, base = view.tr, view.pixmap_item
    drawn = _items(view, to_paper, k, raster, size, heights)
    for top in range(0, h, rows):
        progress(top / h)
        if view.tr is not shown_tr or not all(d.alive() for d in drawn):
            raise RuntimeError(tr("La vista è cambiata durante la stampa: ripeti."))
        n = min(rows, h - top)
        image = QImage(w, n, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        p = _PaperPainter(image)
        p.ppg_k = k
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            for d in drawn:
                if d.item is base:
                    if raster is not None:
                        p.setOpacity(d.opacity)
                        _draw_rgba(p, raster.strip(top, w, n), 0, 0)
                        p.setOpacity(1.0)
                else:
                    d.paint(p, top, w, n)
        finally:
            p.end()
        bits = np.frombuffer(image.constBits(), np.uint8).reshape(n, image.bytesPerLine())[:, :4 * w].reshape(n, w, 4)
        yield top, bits[..., 2::-1].copy()
    progress(1.0)


__all__ = ["Shown", "shown", "plan_source", "printed_items", "unscaled_window"]
