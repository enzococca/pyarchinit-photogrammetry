"""What the drawings of the 2D view stand for, for the legend of a plate (:mod:`..io.drawing_legend`).

:class:`DrawnThings` goes through the features of the layers that :mod:`.view_prints` prints, keeps those that are inside
the window of the plate and reads each sign from the very item that is printed: its pen, its brush, its hatch, its dot. The
texts are the numbers of the units with the definition of their record, the names of the layers, the classes of a layer drawn
in several ways. An attribute that may hold the name of a person is never read: only those of :data:`CLASS_KEYS`.

A layer may say its own words: ``attrs["_legend"]`` of a feature, a text or the pair in Italian and in English, is its entry;
``attrs["_state"]``, one of :data:`STATES`, puts it among the states of a restoration. :func:`with_legend` gives a sheet its
legend: the room of the view hangs on the height of the legend, the entries on what the view shows."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace

import numpy as np
import shiboken6
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPolygonF
from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsItem, QGraphicsPathItem

from ..io import drawing_legend as dl
from ..io import print_sheet
from . import i18n
from .image_views import SegmentsItem
from .view_prints import HATCHES, SCREEN_DPI, _apply, _Line, _matrix, _qt, printed_items, unscaled_window

log = logging.getLogger("pyarchinit_photogrammetry.gui")

MM = 25.4 / SCREEN_DPI  # of a pixel of the screen, on paper
TITLES = {"states": ("Stati del restauro", "States of the restoration"), "units": ("Unità stratigrafiche", "Stratigraphic units"),
          "areas": ("Aree", "Areas"), "lines": ("Linee", "Lines"), "points": ("Punti", "Points")}
UNITS = {"US": ("Unità stratigrafiche (US)", "Stratigraphic units (US)"),
         "USM": ("Unità murarie (USM)", "Masonry units (USM)"),
         "USR": ("Unità di rivestimento (USR)", "Facing units (USR)"),
         "USD": ("Unità documentarie (USD)", "Documentary units (USD)"),
         "USV": ("Unità virtuali (USV)", "Virtual units (USV)"),
         "USVS": ("Unità virtuali strutturali (USVs)", "Structural virtual units (USVs)"),
         "USVN": ("Unità virtuali non strutturali (USVn)", "Non-structural virtual units (USVn)"),
         "SF": ("Reperti speciali (SF)", "Special finds (SF)"),
         "VSF": ("Reperti speciali virtuali (VSF)", "Virtual special finds (VSF)"),
         "UT": ("Unità topografiche (UT)", "Topographic units (UT)")}
STATES = {"original": ("Originale", "Original"), "restored": ("Restaurato", "Restored"), "lost": ("Perso", "Lost"),
          "hypothesis": ("Ipotesi", "Hypothesis")}
TO_DO = ("Reintegrazione da eseguire", "Reintegration to be done")
CLASS_KEYS = ("tipo", "classe", "class", "codice", "code", "kind", "stato", "status", "side", "tin")  # never a person
# layers without a name in the catalogue of the interface: those of the program and of the plugins that write them in Italian
NAMES = {"Marker": "Markers", "Degrado": "Decay", "Lesioni": "Cracks", "Interventi": "Treatments", "Perso": "Lost",
         "Proposte": "Proposals", "Tracce dei prospetti": "Traces of the elevations", "Disegni da QGIS": "Drawings from QGIS",
         "Muri proposti": "Proposed walls"}
FAINT = {Qt.BrushStyle.Dense1Pattern: 0.94, Qt.BrushStyle.Dense2Pattern: 0.88, Qt.BrushStyle.Dense3Pattern: 0.63,
         Qt.BrushStyle.Dense4Pattern: 0.5, Qt.BrushStyle.Dense5Pattern: 0.37, Qt.BrushStyle.Dense6Pattern: 0.12,
         Qt.BrushStyle.Dense7Pattern: 0.06}  # the part of the paper that the dots of a brush cover
_PLAN_HEIGHT = re.compile(r"^(Pianta a quota) .*$")  # the name of a layer that says a height


@dataclass
class _Thing:
    layer: str
    kind: str
    item: object
    attrs: dict
    sign: dl.Sign | None = None


def _on_white(colour, opacity: float) -> np.ndarray:
    a = colour.alphaF() * opacity
    return 255.0 + (np.array([colour.red(), colour.green(), colour.blue()], float) - 255.0) * a


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(round(float(c))) for c in rgb)


def sign_of(item, kind: str = "") -> dl.Sign | None:
    """The sign of an item of the view, as the plate draws it; None when nothing of it is seen. ``kind``: of its layer (a
    closed contour line is a line)."""
    opacity = item.effectiveOpacity()
    if opacity <= 0:
        return None
    if type(item) is SegmentsItem:
        dots = not len(item.segments)
        pen = item.dot_pen() if dots else item.pen()
        colour = _hex(_on_white(pen.color(), opacity))
        if dots:
            return dl.Sign("point", fill=colour, width=0.0, size=round((pen.widthF() or 1.0) * MM, 3))
        return dl.Sign("line", stroke=colour, width=round((pen.widthF() or 1.0) * MM, 3))
    if not hasattr(item, "pen"):
        return None
    pen = item.pen()
    stroke, width, dash = "", 0.0, ()
    if pen.style() != Qt.PenStyle.NoPen and pen.color().alpha():
        stroke = _hex(_on_white(pen.color(), opacity))
        width = round((pen.widthF() or 1.0) * MM, 3) if pen.isCosmetic() or \
            item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations else round(MM, 3)
        if pen.style() != Qt.PenStyle.SolidLine:
            dash = tuple(round(float(v) * width, 3) for v in pen.dashPattern())
    fill, hatch, ink = "", "", ""
    paper = np.full(3, 255.0)
    for shape in (item, *(c for c in item.childItems() if isinstance(c, QGraphicsPathItem) and c.isVisible())):
        brush = shape.brush() if hasattr(shape, "brush") else None
        if brush is None or brush.style() == Qt.BrushStyle.NoBrush or not brush.color().alpha():
            continue
        if brush.style() in HATCHES:
            hatch, ink = HATCHES[brush.style()], _hex(_on_white(brush.color(), shape.effectiveOpacity()))
            continue
        a = brush.color().alphaF() * shape.effectiveOpacity() * FAINT.get(brush.style(), 1.0)
        c = brush.color()
        paper = paper + (np.array([c.red(), c.green(), c.blue()], float) - paper) * a
        fill = _hex(paper)
    if isinstance(item, QGraphicsEllipseItem) and item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations:
        return dl.Sign("point", stroke, width, (), fill, size=round(item.rect().width() * MM, 3)) if stroke or fill else None
    if not stroke and not fill and not hatch:
        return None
    area = bool(fill or hatch) or kind == "polygon" or not kind and _closed(item)
    return dl.Sign("area" if area else "line", stroke, width, dash, fill, hatch, ink)


def _closed(item) -> bool:
    if not isinstance(item, QGraphicsPathItem):
        return True
    path = item.path()
    n = path.elementCount()
    return n > 3 and path.elementAt(0).x == path.elementAt(n - 1).x and path.elementAt(0).y == path.elementAt(n - 1).y


def _natural(text: str) -> list:
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p.lower()) for p in re.split(r"(\d+)", text) if p]


def _pair(value) -> tuple[str, str] | None:
    """A text a layer gives of itself, in the two languages."""
    if isinstance(value, dict):
        value = (value.get("it") or value.get("en"), value.get("en") or value.get("it"))
    if isinstance(value, str):
        value = (value, value)
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, str) and v.strip() for v in value):
        return tuple(value)
    return None


class DrawnThings:
    """The drawings of ``view``. ``definitions``: ``(type, area, number)`` of a unit -> its short definition, as the records
    give it (:meth:`..main_window`); ``names``: layer -> its name in Italian and in English, where a plugin gives one."""

    def __init__(self, view, definitions: dict | None = None, names: dict | None = None):
        self.view, self.definitions, self.names = view, dict(definitions or {}), dict(names or {})
        self._stamp = None
        self._found: dict = {}

    # -------------------------------------------------------------- what there is
    def _read(self) -> None:
        """The features that go on the print and the boxes they are in, read again when the layers changed."""
        view = self.view
        stamp = [(name, lay["visible"], len(lay["features"]), *(id(lay["features"][i][0]) for i in (0, -1) if lay["features"]))
                 for name, lay in view.layers.items()], view.tr
        if stamp == self._stamp:
            return
        self._stamp, self._found = stamp, {}
        printed = {id(it) for it in printed_items(view)}
        self.things, boxes = [], []
        for name in view.layer_order:
            lay = view.layers[name]
            for item, _label, attrs in lay["features"]:
                if not shiboken6.isValid(item) or id(item) not in printed:
                    continue
                self.things.append(_Thing(name, lay["kind"], item, attrs))
                if item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations:
                    p = item.scenePos()
                    boxes.append((p.x(), p.y(), p.x(), p.y()))
                else:
                    r = item.sceneBoundingRect()
                    boxes.append((r.left(), r.top(), r.right(), r.bottom()))
        self.boxes = np.array(boxes, float).reshape(-1, 4)

    def _seen(self, thing: _Thing, sign: dl.Sign, plane: np.ndarray, win, mm: float) -> bool:
        """Whether something of it is in the window. ``plane``: from the scene to the plane of the sheet; ``mm``: metres
        there of one on paper."""
        item, half = thing.item, (sign.size + sign.width if sign.kind == "point" else sign.width) / 2 * mm
        x0, y0, x1, y1 = win.x0 - half, win.y0 - half, win.x1 + half, win.y1 + half
        if type(item) is SegmentsItem:
            if sign.kind == "point":
                x, y = _apply(plane, item.dots[:, 0], item.dots[:, 1])
                return bool(((x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)).any())
            a = np.stack(_apply(plane, item.segments[:, 0, 0], item.segments[:, 0, 1]), -1)
            b = np.stack(_apply(plane, item.segments[:, 1, 0], item.segments[:, 1, 1]), -1)
            near = (np.maximum(a, b) >= (x0, y0)).all(1) & (np.minimum(a, b) <= (x1, y1)).all(1)
            return any(_Line(np.array(s)).inside(x0, y0, x1, y1, 0.0, None) for s in zip(a[near], b[near]))
        if sign.kind == "point" and item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations:
            x, y = _apply(plane, item.scenePos().x(), item.scenePos().y())
            dx, dy = max(win.x0 - x, 0.0, x - win.x1), max(win.y0 - y, 0.0, y - win.y1)
            return dx * dx + dy * dy <= half * half
        to_plane = item.sceneTransform() * _qt(plane)
        if hasattr(item, "path"):
            path = item.path()
        else:
            path = item.shape()
        if sign.fill or sign.hatch:
            corners = QPolygonF(QRectF(win.x0, win.y0, win.x1 - win.x0, win.y1 - win.y0))
            back, ok = to_plane.inverted()
            if ok:
                area = path.__class__()
                area.addPolygon(back.map(corners))
                if path.intersects(area):
                    return True
        if not sign.stroke:
            return False
        for polygon in path.toSubpathPolygons(to_plane):
            points = np.array([(q.x(), q.y()) for q in polygon], float)
            if len(points) > 1 and _Line(points).inside(x0, y0, x1, y1, 0.0, None):
                return True
        return False

    def _visible(self, win, mm: float, heights: bool):
        """The first feature of every entry that is in the window, with its sign."""
        self._read()
        if not len(self.boxes):
            return
        plane = np.linalg.inv(_matrix(win.transform or (1, 0, 0, 0, 1, 0))) @ _matrix(self.view.tr)
        b = self.boxes
        x, y = _apply(plane, b[:, [0, 2, 0, 2]], b[:, [1, 1, 3, 3]])
        near = 20.0 * mm  # wider than any pen or dot
        inside = (x.max(1) >= win.x0 - near) & (x.min(1) <= win.x1 + near) & (y.max(1) >= win.y0 - near) & (y.min(1) <= win.y1 + near)
        done = set()
        for i in np.flatnonzero(inside):
            t = self.things[i]
            if not shiboken6.isValid(t.item):
                continue
            t.sign = t.sign or sign_of(t.item, t.kind)
            if t.sign is None:
                continue
            key = t.layer, t.sign, _unit_key(t.attrs), str(t.attrs.get("_legend")), str(t.attrs.get("_state")), \
                tuple(str(t.attrs.get(k)) for k in CLASS_KEYS)
            if key not in done and self._seen(t, t.sign, plane, win, mm):
                done.add(key)
                yield t

    # -------------------------------------------------------------- the words
    def _layer_name(self, name: str, heights: bool) -> tuple[str, str]:
        if not heights:
            name = _PLAN_HEIGHT.sub(r"\1", name)
        if name in self.names:
            return self.names[name]
        with i18n.speaking("en"):
            en = i18n.translate(name)
        return name, NAMES.get(name, name) if en == name else en

    def _unit_text(self, attrs: dict, with_area: bool) -> tuple[str, str]:
        tipo, area, us = _unit_key(attrs)
        text = str(attrs.get("etichetta") or "").strip() or f"{tipo} {us or '?'}".strip()
        said = next((str(v).strip() for v in (attrs.get("d_stratigrafica"), attrs.get("d_interpretativa"),
                                              self.definitions.get((tipo.upper(), area, us)),
                                              None if area else self._anywhere(tipo, us)) if v and str(v).strip()), "")
        it = en = text
        if with_area and area:
            it, en = f"{it} (area {area})", f"{en} (area {area})"
        return (f"{it} – {said}", f"{en} – {said}") if said else (it, en)

    def _anywhere(self, tipo: str, us: str) -> str | None:
        """The definition of a unit drawn without its area, when only one area has its number."""
        found = {v for (t, _a, n), v in self.definitions.items() if t == tipo.upper() and n == us}
        return found.pop() if len(found) == 1 else None

    # -------------------------------------------------------------- the legend
    def groups(self, win, mm: float, heights: bool = True) -> tuple:
        """The entries of what is in ``win`` (a :class:`~..io.print_sheet.Window`), all the groups. ``mm``: metres of the
        plane in a millimetre of paper. ``heights`` False: no name that says one."""
        self._read()
        key = win, round(mm, 9), heights
        if key not in self._found:
            if len(self._found) > 32:
                self._found.clear()
            self._found[key] = self._groups(win, mm, heights)
        return self._found[key]

    def _groups(self, win, mm: float, heights: bool) -> tuple:
        units: dict = {}
        states: dict = {}
        layers: dict = {}
        for t in self._visible(win, mm, heights):
            unit, state = _unit_key(t.attrs), _state(t)
            if unit is not None:
                units.setdefault(unit, []).append(t)
            elif state is not None:
                text = _pair(t.attrs.get("_legend")) or STATES[state]
                signs = states.setdefault((list(STATES).index(state), text), [])
                signs += [t.sign] if t.sign not in signs else []
            else:
                layers.setdefault(t.layer, []).append(t)
        out = []
        if states:
            out.append(dl.Group("states", TITLES["states"], tuple(dl.Entry(text, tuple(signs))
                                                                 for (_n, text), signs in sorted(states.items(), key=lambda s: s[0][0]))))
        order = list(UNITS)
        same = [k[0::2] for k in units]
        for tipo in sorted({k[0] for k in units}, key=lambda v: (order.index(v.upper()) if v.upper() in order else 99, v)):
            found = sorted((k for k in units if k[0] == tipo), key=lambda k: (_natural(k[2]), _natural(k[1])))
            entries = []
            for k in found:
                text = self._unit_text(units[k][0].attrs, same.count(k[0::2]) > 1)
                entries.append(dl.Entry(text, tuple(dict.fromkeys(t.sign for t in units[k]))))
            out.append(dl.Group("units", UNITS.get(tipo.upper(), (tipo, tipo)) if tipo else TITLES["units"], tuple(entries)))
        kinds = {"polygon": "areas", "line": "lines", "point": "points"}
        rows: dict = {"areas": [], "lines": [], "points": []}
        for name, things in layers.items():
            rows[kinds.get(self.view.layers[name]["kind"], "areas")] += self._entries(self._layer_name(name, heights), things)
        out += [dl.Group(key, TITLES[key], tuple(entries)) for key, entries in rows.items() if entries]
        return tuple(out)

    @staticmethod
    def _entries(name: tuple, things: list) -> list:
        """The entries of a layer: what its features say of themselves; else its name, with the class of each sign when one
        of its attributes tells them apart."""
        texts: dict = {}
        rest = []
        for t in things:
            own = _pair(t.attrs.get("_legend")) or (TO_DO if _reintegration(t) else None)
            if own is not None:
                texts.setdefault(own, []).append(t.sign)
            else:
                rest.append(t)
        signs = list(dict.fromkeys(t.sign for t in rest))
        for key in CLASS_KEYS if rest else ():
            values = [(t.sign, str(t.attrs.get(key) if t.attrs.get(key) is not None else "").strip()) for t in rest]
            of = {s: {v for g, v in values if g == s} for s in signs}
            if all(len(v) == 1 and "" not in v for v in of.values()) and \
                    (key in ("code", "codice") or len({v for _s, v in values}) > 1):
                for s, v in values:
                    texts.setdefault(tuple(f"{n}: {v}" for n in name), []).append(s)
                rest = []
                break
        if rest:
            texts.setdefault(name, []).extend(signs)
        return [dl.Entry(text, tuple(dict.fromkeys(found))) for text, found in texts.items()]


def _unit_key(attrs: dict) -> tuple[str, str, str] | None:
    """Type, area and number of a stratigraphic unit; None for another feature."""
    if "_unit" not in attrs and not {"us_s", "unita_tipo_s"} <= attrs.keys():
        return None
    return tuple(str(attrs.get(k) if attrs.get(k) is not None else "").strip() for k in ("unita_tipo_s", "area_s", "us_s"))


def _state(t: _Thing) -> str | None:
    """The state of a restoration a feature is drawn for: the one it says, or that of the records of the *Conservation*
    plugin (a loss; a reintegration done: one still to do is dashed, and is no state of the wall)."""
    said = t.attrs.get("_state")
    if isinstance(said, str) and said in STATES:
        return said
    if "fid" in t.attrs and t.layer == "Perso":
        return "lost"
    return "restored" if _reintegration(t) and not t.sign.dash else None


def _reintegration(t: _Thing) -> bool:
    return "fid" in t.attrs and t.layer == "Interventi" and t.attrs.get("code") == "INT.REINTEGRATION"


def _window(sheet, shown) -> tuple[print_sheet.Window, float]:
    """What a sheet shows and the metres of its plane in a millimetre of it."""
    _x, _y, w, h = print_sheet.drawing_area(sheet)
    win = unscaled_window(shown.window, w, h) if print_sheet._unscaled(sheet) else print_sheet.window(sheet)
    return win, (win.x1 - win.x0) / w


def with_legend(sheet, things: DrawnThings, shown, title=dl.TITLE, without=()):
    """``sheet`` with the legend of the drawings that are in its frame, as large as the legend leaves it; ``without``: the keys
    of the groups not wanted. Where a drawing is in the frame only without the legend that names it, the legend keeps the
    room and leaves it out."""
    bare = replace(sheet, drawings=None)
    heights = bool(sheet.show_coordinates)

    def legend(s, room: float = 0.0):
        groups = tuple(g for g in things.groups(*_window(s, shown), heights) if g.key not in without)
        return dl.Drawings(title, groups, room) if groups or room else None

    first = now = legend(bare)
    for _ in range(4):
        made = replace(bare, drawings=now)
        found = legend(made)
        if found == now:
            return made
        now = found
    room = print_sheet.drawings_height(replace(bare, drawings=first))
    while True:  # fewer entries may take more room (other texts, other columns): it only grows, up to the most there is
        made = replace(bare, drawings=legend(replace(bare, drawings=dl.Drawings(title, (), room)), room))
        height = print_sheet.drawings_height(made)
        if height <= room + 1e-9:
            return made
        room = height


def whole_legend(sheet, things: DrawnThings, shown, title=dl.TITLE, without=()):
    """``sheet`` with the legend of all that the view shows, to propose a scale."""
    heights = bool(sheet.show_coordinates)
    _x, _y, w, _h = print_sheet.drawing_area(replace(sheet, drawings=None))
    groups = things.groups(shown.window, (shown.window.x1 - shown.window.x0) / w, heights)
    groups = tuple(g for g in groups if g.key not in without)
    return replace(sheet, drawings=dl.Drawings(title, groups) if groups else None)


__all__ = ["DrawnThings", "STATES", "sign_of", "with_legend", "whole_legend"]
