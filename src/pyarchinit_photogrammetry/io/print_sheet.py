"""The sheet of a print: a view on paper at a true scale, with its metric references and its title block (no Qt).

A :class:`Sheet` says what the plate is: the kind of view, the paper, the scale, the centre, the references, the texts.
From it follow the area of the view on the page (:func:`drawing_area`, mm), the window of the plane of the view it shows
(:func:`window`, metres) and the size of its image (:func:`pixels`). Who renders the view makes an image of exactly that
window at exactly that size; :func:`write` puts it on the page as it is, never resampled, and refuses any other size.

The page is laid out once, in millimetres (:func:`layout`: lines, rectangles, outlines, texts, pictures), and drawn by
two small back ends, fpdf2 for the PDF (vectors and texts; the view is an image) and Pillow for the PNG: the two cannot
differ.

What a plate never says: a scale on a perspective view, a north on anything but a plan, coordinates when they are
hidden. Hidden, the names of the systems and the values of a plan are left out, its crosses are a net of round metres laid
from the centre of the window (neither their place nor their spacing tells where the survey is), and the heights of an
elevation start from 0 at the lowest mark, those of the legend of a DEM (and the values of a formula, which may be
heights) from 0 at the low end of its bar. The files carry the title and the name of the program, nothing else.
"""
from __future__ import annotations

import errno
import io
import logging
import math
import os
import re
import stat
import threading
import uuid
import warnings
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..core.progress import as_progress
from . import drawing_legend
from .report_content import LANGUAGES, Words, font_files, nice_length

log = logging.getLogger("pyarchinit_photogrammetry")

PAPERS = {"A4": (210.0, 297.0), "A3": (297.0, 420.0), "A2": (420.0, 594.0), "A1": (594.0, 841.0),
          "A0": (841.0, 1189.0)}  # mm, portrait
SCALES = (10, 20, 25, 50, 100, 200, 250, 500, 1000)
SCALE_RANGE = (1, 1_000_000)
KINDS = ("plan", "elevation", "ortho3d", "perspective")

INK, GREY, WHITE = (25, 25, 25), (110, 110, 110), (255, 255, 255)
PT = 25.4 / 72  # mm
THIN, FRAME = 0.15, 0.3  # widths of the lines, mm
VALUE_SIZE = 6.5  # points: the values on the frame (A4 and A3; larger papers have all the texts larger)
TITLE, SUBTITLE, INFO = 12.0, 8.5, 7.0  # points
GRID_MM = 30.0  # the least distance of two crosses; never over 4 times as much
BAR_MM = 50.0  # the longest scale bar
JPEG_QUALITY = 92
SMALL = 1_000_000  # pixels: an image of the view up to this size is lossless in the PDF
COLOURS = 256  # as is one with no more colours than these, up to
LOSSLESS_MAX = 40_000_000  # pixels (an A1 at 200 dpi, an A2 at 300): fpdf2 copies it five times to compress it
MAX_PIXELS = 170_000_000  # an A0 at 300 dpi; over it Pillow takes an image for an attack
FIELD_LIMIT = 1000  # characters of a text of the title block, more than any paper shows
NORTH_TOLERANCE = 0.1  # degrees between the arrow and the north of the grid
LEGEND_MM = 62.0  # the legend of the colours in the title block
BLOCK_LIMIT = 45.0  # mm: how high long texts can make the title block
DRAWINGS_PART = 0.24  # of the height inside the margins: the most the legend of the drawings takes
COLUMN_MM = (46.0, 64.0)  # its columns at their narrowest, when there is no room for all, and at their widest
SIGN_MM = (8.0, 3.2)  # the room of a sign
PALE = 200  # a sign as light as this has a grey behind it: the paper is white
CHIP = (138, 143, 150)
SIGNS_SHOWN = 4  # of one entry

TEXT = {
    "scale": ("Scala {}", "Scale {}"),
    "paper": ("formato {}", "{} paper"),
    "perspective": ("vista prospettica, non in scala", "perspective view, not to scale"),
    "unscaled": ("vista non in scala", "view not to scale"),
    "oblique": ("in scala sul piano della vista", "to scale on the plane of the view"),
    "metres": ("quote e distanze in metri", "heights and distances in metres"),
    "relative": ("altezze relative e distanze in metri", "relative heights and distances in metres"),
    "grid_north": ("N di griglia", "grid N"),
    "author": ("Autore", "Author"),
    "institution": ("Ente", "Institution"),
    "date": ("Data", "Date"),
    "crs": ("Sistema di riferimento", "Coordinate system"),
    "heights": ("Quote", "Heights"),
    "from_low": ("Quota dal limite inferiore", "Height above the lower limit"),
    "above_low": ("{}, dal limite inferiore", "{}, from the lower limit"),
    "more_units": ("e altre {} unità", "and {} more units"),
    "more": ("e altre {} voci", "and {} more entries"),
    "one_more_units": ("e un'altra unità", "and 1 more unit"),
    "one_more": ("e un'altra voce", "and 1 more entry"),
}


# -------------------------------------------------------------------------------------------------- what a plate is
@dataclass(frozen=True)
class Window:
    """A rectangle of the plane of the view, in metres (``y`` upwards). ``transform``: see :class:`Sheet`."""

    x0: float
    y0: float
    x1: float
    y1: float
    transform: tuple | None = None

    def grid(self, x: float, y: float) -> tuple[float, float]:
        """The values of the grid at a point of the plane."""
        a, b, c, d, e, f = _affine(self.transform)
        return a * x + b * y + c, d * x + e * y + f


@dataclass(frozen=True)
class TitleBlock:
    """The texts of the plate; an empty one takes no room. ``logos``: up to three images (paths, or the bytes of their
    files), each kept in its proportions; one that cannot be read is left out."""

    title: str = ""
    subtitle: str = ""
    author: str = ""
    institution: str = ""
    date: str = ""
    crs: str = ""
    heights: str = ""
    logos: tuple = ()


@dataclass(frozen=True)
class Legend:
    """What the colours of a raster of values stand for. ``name``: the quantity (or the pair of its names in Italian and
    in English: the plate takes the one of its language). ``colours``: ``"#rrggbb"``, evenly spaced along the bar from
    ``low`` to ``high``, in ``unit``; with ``labels`` (as many, each a text or a pair) the patches of classes instead.
    ``heights``: the values are heights; when the coordinates are hidden they are written from ``low``. ``maybe_heights``:
    they may be (the result of a formula): written from ``low`` too then, under their own name."""

    name: str | tuple = ""
    unit: str = ""
    colours: tuple = ()
    low: float = 0.0
    high: float = 1.0
    labels: tuple = ()
    heights: bool = False
    maybe_heights: bool = False

    def __post_init__(self):  # lists when read back from a project
        def frozen(value):
            return tuple(frozen(v) for v in value) if isinstance(value, (list, tuple)) else value

        for key in ("name", "colours", "labels"):
            object.__setattr__(self, key, frozen(getattr(self, key)))


@dataclass(frozen=True)
class Sheet:
    """A plate. ``kind``: ``plan`` (also the 3D from above), ``elevation`` (also sections and the 3D with a horizontal
    line of sight: ``x`` along the wall, ``y`` the height, in metres), ``ortho3d`` (an oblique orthographic view; with
    ``scale=None`` one of no known scale, and the plate says so) or ``perspective``. ``scale``: the denominator of the ratio (50 for 1:50), for
    metres, from 1 to 1,000,000; it is used as it is written, with one decimal at most. ``centre``: of the window, in
    metres on the plane of the view. ``north``: degrees clockwise from the top of the page, None when it is not known.

    ``transform``: from metres of the plane to the values of the grid, ``(a, b, c, d, e, f)`` with
    ``X = a x + b y + c`` and ``Y = d x + e y + f``; None when they are the same. A grid in feet, in degrees, or of a
    plan that is not north up; on an elevation it may only shift. ``grid`` draws the crosses and, unless ``show_coordinates`` is False, the values on the
    frame. ``language``: ``it`` or ``en`` (default: that of the interface). ``legend``: of a raster of values, in the
    title block unless ``show_legend`` is False; a dictionary of its fields will do. ``drawings``: the legend of the drawings
    (:class:`~.drawing_legend.Drawings`, or its plain data), in a band over the title block unless ``show_drawings`` is
    False."""

    kind: str = "plan"
    paper: str = "A3"
    landscape: bool = True
    scale: float | None = 100
    centre: tuple = (0.0, 0.0)
    block: TitleBlock = field(default_factory=TitleBlock)
    grid: bool = True
    north: float | None = None
    show_coordinates: bool = True
    language: str | None = None
    transform: tuple | None = None
    legend: Legend | None = None
    show_legend: bool = True
    drawings: drawing_legend.Drawings | None = None
    show_drawings: bool = True

    def __post_init__(self):
        if isinstance(self.legend, dict):
            object.__setattr__(self, "legend", Legend(**self.legend))
        if isinstance(self.drawings, dict):
            object.__setattr__(self, "drawings", drawing_legend.read(self.drawings))


def _affine(transform) -> tuple:
    return (1.0, 0.0, 0.0, 0.0, 1.0, 0.0) if transform is None else tuple(float(v) for v in transform)


def grid_north(transform) -> float:
    """Where the north of the grid (its Y axis) points on the page of a plan: degrees clockwise from the top."""
    a, b, _c, d, e, _f = _affine(transform)
    det = a * e - b * d
    return math.degrees(math.atan2(-b / det, a / det))  # the plane vector of one unit of Y


def _finite(*values) -> bool:
    try:
        return all(math.isfinite(float(v)) for v in values)
    except (TypeError, ValueError):
        return False


def _check(s: Sheet) -> None:
    if s.kind not in KINDS:
        raise ValueError(f"kind: one of {', '.join(KINDS)}, not {s.kind!r}")
    if s.paper not in PAPERS:
        raise ValueError(f"paper: one of {', '.join(PAPERS)}, not {s.paper!r}")
    if s.language is not None and s.language not in LANGUAGES:
        raise ValueError(f"language: one of {', '.join(LANGUAGES)}, not {s.language!r}")
    for name in ("landscape", "grid", "show_coordinates"):
        if not isinstance(getattr(s, name), bool):  # "no" would be yes
            raise ValueError(f"{name}: True or False, not {getattr(s, name)!r}")
    if _has_legend(s):
        lg = s.legend
        if not lg.colours or not all(isinstance(c, str) and re.fullmatch("#[0-9a-fA-F]{6}", c) for c in lg.colours):
            raise ValueError("legend: its colours, as #rrggbb")
        if lg.labels and len(lg.labels) != len(lg.colours):
            raise ValueError("legend: a label for each colour")
        if not lg.labels and not (_finite(lg.low, lg.high) and lg.low <= lg.high):
            raise ValueError(f"legend: from a value to a higher one, not {lg.low!r}, {lg.high!r}")
    if _has_drawings(s):
        drawing_legend.check(s.drawings)
    if _unscaled(s):
        return
    if isinstance(s.scale, bool) or not _finite(s.scale) or not SCALE_RANGE[0] <= float(s.scale) <= SCALE_RANGE[1]:
        raise ValueError(f"scale: from {SCALE_RANGE[0]} to {SCALE_RANGE[1]}, not {s.scale!r}")
    if len(s.centre) != 2 or not _finite(*s.centre):
        raise ValueError(f"centre: two numbers, not {s.centre!r}")
    if s.north is not None and not _finite(s.north):
        raise ValueError(f"north: degrees or None, not {s.north!r}")
    if s.transform is not None:
        if len(s.transform) != 6 or not _finite(*s.transform):
            raise ValueError("transform: six numbers")
        a, b, _c, d, e, _f = _affine(s.transform)
        if abs(a * e - b * d) <= 1e-9 * math.hypot(a, b) * math.hypot(d, e):
            raise ValueError("transform: it cannot be inverted")
        if s.kind == "elevation" and max(abs(a - 1), abs(b), abs(d), abs(e - 1)) > 1e-9:
            raise ValueError("transform: an elevation is in metres, it can only be shifted")
    if _has_grid_north(s):
        off = (float(s.north) - grid_north(s.transform) + 180.0) % 360.0 - 180.0
        if abs(off) > NORTH_TOLERANCE:
            raise ValueError(f"north: {off:+.2f} degrees from that of the grid (the transform)")


def _unscaled(s: Sheet) -> bool:
    """No ratio, no bar: a perspective, an orthographic 3D view whose scale is not known."""
    return s.kind == "perspective" or s.kind == "ortho3d" and s.scale is None


def _scale(s: Sheet) -> float:
    """The scale in use: the one written on the plate."""
    return round(float(s.scale), 1)


def _k(s: Sheet) -> float:
    """How much larger texts and signs are on the larger papers, read from farther away."""
    return {"A2": 1.2, "A1": 1.4, "A0": 1.7}.get(s.paper, 1.0)


def _margin(s: Sheet) -> float:
    return 10.0 if s.paper in ("A4", "A3") else 15.0


def page_size(sheet: Sheet) -> tuple[float, float]:
    """Width and height of the page, mm."""
    w, h = PAPERS[sheet.paper]
    return (h, w) if sheet.landscape else (w, h)


def default_dpi(paper: str) -> int:
    """The resolution of a paper: 300 dpi up to A2, 200 for A1 and A0."""
    return 200 if paper in ("A1", "A0") else 300


def _has_grid(s: Sheet) -> bool:
    return s.grid and s.kind in ("plan", "elevation")


def _has_values(s: Sheet) -> bool:
    """Values on the frame: those of a plan are coordinates, an elevation has its distances and relative heights."""
    return _has_grid(s) and (s.show_coordinates or s.kind == "elevation")


def _has_north(s: Sheet) -> bool:
    return s.kind == "plan" and s.north is not None


def _has_legend(s: Sheet) -> bool:
    return s.show_legend and s.legend is not None


def _has_drawings(s: Sheet) -> bool:
    return s.show_drawings and s.drawings is not None


def _has_grid_north(s: Sheet) -> bool:
    """The arrow says it is the north of the grid."""
    return _has_north(s) and bool(_clean(s.block.crs))


# ------------------------------------------------------------------------------------------------- the layout, in mm
@dataclass
class Line:
    x1: float
    y1: float
    x2: float
    y2: float
    width: float = THIN
    colour: tuple = INK


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float
    fill: tuple | None = None
    stroke: tuple | None = INK
    width: float = THIN
    view: bool = False  # the frame of the view: in the PNG on the very edge of its pixels


@dataclass
class Outline:
    points: list
    fill: tuple | None = INK
    width: float = THIN
    stroke: tuple | None = INK


@dataclass
class Text:
    """``x``, ``y``: the start of the baseline; ``upright``: read from the right, going up the page."""

    x: float
    y: float
    text: str
    size: float  # points
    bold: bool = False
    colour: tuple = INK
    upright: bool = False


@dataclass
class Picture:
    x: float
    y: float
    w: float
    h: float
    image: object = None  # of Pillow, RGB; None: the image of the view


@dataclass
class Layout:
    width: float
    height: float
    area: tuple
    items: list


@lru_cache(maxsize=2)
def _measure_font(bold: bool):
    files = font_files()
    path = files.get("B" if bold else "") or files.get("")
    return _truetype(path, 1000) if path else None


def _truetype(path, size):
    from PIL import ImageFont

    try:
        return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)
    except TypeError:  # Pillow before 10.1: whole sizes only
        return ImageFont.truetype(str(path), max(1, round(size)), layout_engine=ImageFont.Layout.BASIC)


@lru_cache(maxsize=4096)
def _advance(char: str, bold: bool) -> float:
    """Advance of a character, in units of the size of the font (as fpdf2 sums them: no kerning)."""
    font = _measure_font(bold)
    return 0.6 if font is None else font.getlength(char) / 1000.0


def text_width(text: str, size: float, bold: bool = False) -> float:
    """Width in mm of ``text`` at ``size`` points."""
    return sum(_advance(c, bold) for c in text) * size * PT


def _fit(text: str, width: float, size: float, bold: bool = False) -> str:
    """``text`` cut to ``width`` mm with an ellipsis."""
    if text_width(text, size, bold) <= width:
        return text
    while text and text_width(text + "…", size, bold) > width:
        text = text[:-1]
    return text.rstrip(" ,;:-") + "…"


def _wrap(text: str, width: float, size: float, bold: bool, lines: int) -> list[str]:
    """``text`` in at most ``lines`` lines of ``width`` mm; what does not fit is cut with an ellipsis."""
    out, line = [], ""
    words = str(text).split()
    for i, word in enumerate(words):
        trial = f"{line} {word}" if line else word
        if text_width(trial, size, bold) <= width:
            line = trial
            continue
        if len(out) == lines - 1:  # the last one takes the rest
            return out + [_fit(" ".join([line] * bool(line) + words[i:]), width, size, bold)]
        if line:
            out.append(line)
        while text_width(word, size, bold) > width and len(out) < lines - 1:  # a word longer than the line
            n = len(word)
            while n > 1 and text_width(word[:n], size, bold) > width:
                n -= 1
            out.append(word[:n])
            word = word[n:]
        if len(out) == lines - 1 and text_width(" ".join([word] + words[i + 1:]), size, bold) > width:
            return out + [_fit(" ".join([word] + words[i + 1:]), width, size, bold)]
        line = word
    return out + [line] if line else out


def _clean(text) -> str:
    """A field as it is printed: no line breaks nor control characters, of a reasonable length."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(text or "")[:FIELD_LIMIT]).split())


def _logo(source):
    """The image of a logo in RGB, on white where it is transparent; None when it cannot be read."""
    if isinstance(source, (bytes, bytearray)):
        return _logo_image(bytes(source), 0, 0)
    try:
        st = os.stat(source)
        return _logo_image(str(source), st.st_mtime_ns, st.st_size)
    except (OSError, TypeError, ValueError):
        return None  # said by who writes the plates, once: a plate asks for its logos many times


@lru_cache(maxsize=6)
def _logo_image(source, _mtime, _size):
    from PIL import Image, ImageOps

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as im:
                im = ImageOps.exif_transpose(im).convert("RGBA")
        im.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
        page = Image.new("RGB", im.size, WHITE)
        page.paste(im, mask=im.getchannel("A"))
        return page
    except Exception as e:  # noqa: BLE001 - whatever a plugin of Pillow raises on a broken file
        log.debug("print: a logo cannot be read (%s)", type(e).__name__)
        return None


def _lost(s: Sheet) -> int:
    """How many logos of a sheet cannot be read: it is drawn without them."""
    return sum(_logo(src) is None for src in list(s.block.logos or ())[:3])


def _word(s: Sheet, w: Words, key: str, *args) -> str:
    return TEXT[key][0 if w.language == "it" else 1].format(*args)


def _ratio(w: Words, scale: float) -> str:
    text = f"{scale:.1f}".removesuffix(".0")
    return "1:" + (text.replace(".", ",") if w.language == "it" else text)


def _left_cell(s: Sheet, w: Words, width: float, lines: tuple) -> tuple[float, list]:
    """Logos, title, subtitle and the fields of the title block, from its top left corner, with at most so many
    ``lines`` for the title, the subtitle and a field: ``(height, items)``."""
    k, b = _k(s), s.block
    pad, items = 4.0 * k, []
    fields = [(_word(s, w, key), _clean(getattr(b, key))) for key in ("author", "institution", "date", "crs", "heights")
              if s.show_coordinates or key not in ("crs", "heights")]
    fields = [(label, text) for label, text in fields if text]
    side = width >= 190.0 * k and bool(fields)  # the fields beside the title, else under it
    title_w = (width * 0.55 if side else width) - 2 * pad

    logos = [im for im in (_logo(src) for src in list(b.logos or ())[:3]) if im is not None]
    x, bottom = pad, 0.0
    if logos:
        gap, high = 3.0 * k, 13.0 * k
        texts = _clean(b.title) or _clean(b.subtitle)
        each = min(34.0 * k, (title_w * (0.42 if texts else 1.0) - gap * (len(logos) - 1)) / len(logos))
        for im in logos:
            f = min(each / im.width, high / im.height)
            lw, lh = im.width * f, im.height * f
            items.append(Picture(x, 3.5 * k + (high - lh) / 2, lw, lh, im))
            x += lw + gap
        bottom = 3.5 * k + high + 1.0 * k
        x += 1.5 * k
    room = pad + title_w - x
    y = 3.0 * k
    for text, size, bold, most in ((_clean(b.title), TITLE * k, True, lines[0]),
                                   (_clean(b.subtitle), SUBTITLE * k, False, lines[1])):
        for part in _wrap(text, room, size, bold, most):
            y += size * PT * 1.22
            items.append(Text(x, y - size * PT * 0.22, part, size, bold))
        y += 0.8 * k if text else 0.0
    bottom = max(bottom, y)

    if fields:
        size = INFO * k
        step = size * PT * 1.4
        if side:
            fx, fy = width * 0.55 + pad, 3.2 * k
            items.append(Line(width * 0.55, 0.0, width * 0.55, math.inf, THIN, GREY))
        else:
            fx, fy = pad, bottom + (1.2 * k if bottom > 3.0 * k else 0.0)
        label_w = max(text_width(label, size) for label, _t in fields) + 3.0 * k
        for label, text in fields:
            items.append(Text(fx, fy + size * PT, label, size, False, GREY))
            for part in _wrap(text, width - pad - fx - label_w, size, False, lines[2]):
                items.append(Text(fx + label_w, fy + size * PT, part, size))
                fy += step
        bottom = max(bottom, fy)
    return bottom + 2.5 * k, items


def _bar(s: Sheet, w: Words, x: float, y: float) -> list:
    """The scale bar from ``x``: a round length of metres, its values under it."""
    k, mm = _k(s), 1000.0 / _scale(s)  # mm on the page of a metre
    length = nice_length(BAR_MM * k / mm * (1 + 1e-9))
    first = int(f"{length:.0e}"[0])  # 1, 2 or 5
    parts = 5 if first == 5 else 4
    unit, f = ("mm", 1000.0) if length < 0.01 else ("cm", 100.0) if length < 1 else ("km", 0.001) \
        if length >= 2000 else ("m", 1.0)
    part, high, size = length * mm / parts, 1.6 * k, VALUE_SIZE * k
    items = [Rect(x + i * part, y, part, high, INK if i % 2 == 0 else WHITE) for i in range(parts)]

    def value(i: int) -> str:
        v = length * f * i / parts
        return w.number(v, _decimals(v) if i else 0, group=False)

    at = list(range(parts + 1)) if parts == 5 else [0, 2, 4]
    if parts == 5 and any(text_width(value(i), size) + 1.0 * k > part for i in at):
        at = [0, parts]
    for i in at:
        text = value(i)
        # the value is centred under its mark, the unit follows the last one
        items.append(Text(x + i * part - text_width(text, size) / 2, y + high + size * PT * 1.15,
                          text + (f" {unit}" if i == parts else ""), size))
    return items


def _arrow(s: Sheet, cx: float, cy: float) -> list:
    """An arrow of 11 mm around its centre, turned to the north, with its letter at the tip."""
    k, a = _k(s), math.radians(float(s.north))

    def at(along: float, across: float) -> tuple[float, float]:
        return (cx + (along * math.sin(a) + across * math.cos(a)) * k,
                cy + (-along * math.cos(a) + across * math.sin(a)) * k)

    tip, left, right, notch = at(5.5, 0), at(-5.5, -2.4), at(-5.5, 2.4), at(-3.4, 0)
    size = 8.0 * k
    x, y = at(7.9, 0)
    return [Outline([tip, right, notch], WHITE, THIN * k), Outline([tip, left, notch], INK, THIN * k),
            Text(x - text_width("N", size, True) / 2, y + size * PT * 0.365, "N", size, True)]


def _metric_cell(s: Sheet, w: Words) -> tuple[float, float, list]:
    """Ratio, scale bar and north, or why there is none: ``(width, height, items)`` from its top left corner."""
    k = _k(s)
    if _unscaled(s):
        size, width, items, y = 8.0 * k, 58.0 * k, [], 4.0 * k
        for part in _wrap(_word(s, w, "perspective" if s.kind == "perspective" else "unscaled"), width - 8.0 * k, size, False, 3):
            items.append(Text(4.0 * k, y + size * PT * 0.8, part, size))
            y += size * PT * 1.3
        return width, y + 3.0 * k, items
    width = BAR_MM * k + 13.0 * k
    x = 4.5 * k
    ratio, paper = _word(s, w, "scale", _ratio(w, _scale(s))), _word(s, w, "paper", s.paper)
    size, small = 13.0 * k, INFO * k
    room = width - x - 3.0 * k - text_width(paper, small) - 2.0 * k
    size *= min(1.0, room / text_width(ratio, size, True))
    items = [Text(x, 7.5 * k, ratio, size, True),
             Text(x + text_width(ratio, size, True) + 2.5 * k, 7.5 * k, paper, small, False, GREY)]
    items += _bar(s, w, x, 11.0 * k)
    height = 18.5 * k
    if s.kind == "ortho3d":
        items.append(Text(x, 20.5 * k, _word(s, w, "oblique"), small))
        height = 23.5 * k
    elif s.kind == "elevation" and _has_values(s):
        note = _word(s, w, "metres" if s.show_coordinates else "relative")
        small *= min(1.0, (width - x - 3.0 * k) / text_width(note, small))
        items.append(Text(x, 20.5 * k, note, small, False, GREY))
        height = 23.5 * k
    if _has_north(s):
        arrow = _arrow(s, width + 8.5 * k, 10.8 * k)
        items += arrow
        height = 22.5 * k
        if _has_grid_north(s):
            size = 6.0 * k
            text = _word(s, w, "grid_north")
            low = max([y for i in arrow if isinstance(i, Outline) for _x, y in i.points] + [arrow[-1].y])
            items.append(Text(width + 8.5 * k - text_width(text, size) / 2, low + 3.4 * k, text, size, False, GREY))
            height = 25.5 * k
        width += 19.0 * k
    return width, height, items


def _said(w: Words, text) -> str:
    """A text of the legend, or the one of its pair in the language of the plate."""
    return _clean(text[0 if w.language == "it" else -1] if isinstance(text, tuple) and text else text or "")


def _rgb(colour: str) -> tuple:
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def _round_values(lo: float, hi: float) -> list[tuple[float, list[float]]]:
    """Three to five round values between two, finer and finer: ``(step, values)``; one when the two are the same."""
    if hi - lo <= 1e-9 * max(abs(lo), abs(hi), 1e-9):
        return [(10.0 ** math.floor(math.log10(max(abs(lo), 1e-9)) - 2), [lo])]
    power = math.floor(math.log10(hi - lo))
    steps = [f * 10.0 ** p for p in (power, power - 1) for f in (5, 2.5, 2, 1)]
    return [(step, values) for step in steps for values in (_multiples(lo, hi, step),) if 3 <= len(values) <= 5]


def _legend_cell(s: Sheet, w: Words, width: float, wide: bool) -> tuple[float, list]:
    """The legend of the colours, from its top left corner: the name above the bar, or the patches; ``wide``: the name
    at their left, in a row across the page. ``(height, items)``."""
    k, lg = _k(s), s.legend
    size, small, pad = INFO * k, VALUE_SIZE * k, 4.0 * k
    relative = (lg.heights or lg.maybe_heights) and not s.show_coordinates
    name = _said(w, lg.name)
    if relative:
        name = _word(s, w, "above_low", name) if name and not lg.heights else _word(s, w, "from_low")
    unit = _clean(lg.unit)
    if unit and not lg.labels:
        name = f"{name} ({unit})" if name else unit
    items, y = [], 2.6 * k
    name_w = 46.0 * k if wide else width - 2 * pad
    for part in _wrap(name, name_w, size, False, 2):
        items.append(Text(pad, y + size * PT, part, size))
        y += size * PT * 1.3
    x, under = (pad + name_w + 4.0 * k if wide else pad), y
    y = 2.6 * k if wide else y + 1.0 * k
    room = width - pad - x

    if lg.labels:
        labels = [_said(w, t) for t in lg.labels]
        box, gap, step = 3.4 * k, 1.4 * k, 4.4 * k
        rows = 2 if wide else 5
        widest = min(max(text_width(t, small) for t in labels) + box + gap + 4.0 * k, room + 4.0 * k)
        columns = max(1, math.floor((room + 4.0 * k) / widest + 1e-6))
        most = rows * columns
        rows = min(rows, math.ceil(len(labels) / columns))
        for i, (colour, text) in enumerate(zip(lg.colours, labels)):
            px, py = x + (i % columns) * widest, y + (i // columns) * step
            if i == most - 1 and len(labels) > most:  # the rest does not fit
                items.append(Text(px, py + box - 0.6 * k, "…", small))
                break
            items.append(Rect(px, py, box, box, _rgb(colour), INK, THIN))
            items.append(Text(px + box + gap, py + box - 0.6 * k, _fit(text, widest - box - gap - 4.0 * k + 1e-6, small), small))
        return max(under, y + rows * step) + 1.8 * k, items

    high, n = 4.0 * k, len(lg.colours)
    x, room = x + 3.0 * k, min(room - 6.0 * k, 100.0 * k)  # half of a value may stick out of the bar
    for i, colour in enumerate(lg.colours):  # each goes on under the next: no hairline between two
        items.append(Rect(x + room * i / n, y, room * (n - i) / n, high, _rgb(colour), None))
    items.append(Rect(x, y, room, high, None, INK, THIN))
    lo, hi = (0.0, float(lg.high) - float(lg.low)) if relative else (float(lg.low), float(lg.high))
    best = None
    for step, values in _round_values(lo, hi):
        marks = []
        for v in values:
            text = w.coordinate(v, _decimals(step)).replace("-", "−")
            at = x + room * ((v - lo) / (hi - lo) if hi > lo else 0.5)
            marks.append((at, "0" if relative and v == 0 else ("+" if relative else "") + text))
        need = max([(text_width(a, small) + text_width(b, small)) / 2 / (q - p - 1.2 * k)
                    for (p, a), (q, b) in zip(marks, marks[1:]) if q - p > 1.2 * k] + [0.0])
        if best is None or need <= 1.0:
            best = marks, min(1.0, 1.0 / need if need else 1.0)
        if need > 1.0:
            break
    marks, smaller = best
    for at, text in marks:
        tw = text_width(text, small * smaller)
        items.append(Line(at, y + high, at, y + high + 1.0 * k))
        items.append(Text(min(max(at - tw / 2, pad * 0.5), width - tw - pad * 0.5), y + high + 1.4 * k + small * PT * 0.8, text, small * smaller))
    return max(under, y + high + 1.4 * k + small * PT) + 2.2 * k, items


def _legend_beside(s: Sheet, texts_w: float) -> bool:
    """Whether the legend goes between the texts (``texts_w`` mm with it) and the scale, or in a row above them."""
    return texts_w - LEGEND_MM * _k(s) >= 100.0 * _k(s)


def legend_left_out(sheet: Sheet) -> int:
    """How many classes of the legend have no room in the title block (the plate ends it with an ellipsis)."""
    if not _has_legend(sheet) or not sheet.legend.labels:
        return 0
    w, whole = Words(sheet.language), page_size(sheet)[0] - 2 * _margin(sheet)
    beside = _legend_beside(sheet, whole - _metric_cell(sheet, w)[0])
    items = _legend_cell(sheet, w, LEGEND_MM * _k(sheet) if beside else whole, not beside)[1]
    return len(sheet.legend.labels) - sum(isinstance(i, Rect) for i in items)


# ------------------------------------------------------------------------------------------ the legend of the drawings
def _pale(*colours) -> bool:
    return all(min(c) >= PALE for c in colours if c)


def _sign(sign: drawing_legend.Sign, w: float, h: float) -> list:
    """A sign in a box ``w`` by ``h`` mm from the top left corner, its widths, dashes and hatch as they are on the view."""
    stroke, fill, ink = (_rgb(c) if c else None for c in (sign.stroke, sign.fill, sign.ink))
    thick = min(sign.width, h / 2)
    items: list = []
    if sign.kind == "line":
        if stroke is not None:
            if _pale(stroke):
                items.append(Rect(0.0, 0.0, w, h, CHIP, None))
            items += [Line(a, h / 2, b, h / 2, thick, stroke) for a, b in drawing_legend.dashes(sign.dash, w)]
        return items
    if sign.kind == "point":
        radius, colour = min(sign.size, h * 1.15) / 2, fill or stroke
        if colour is not None:
            if _pale(colour):
                items.append(Rect((w - h) / 2, 0.0, h, h, CHIP, None))
            ring = [(w / 2 + radius * math.cos(a), h / 2 + radius * math.sin(a)) for a in np.arange(32) * math.pi / 16]
            items.append(Outline(ring, colour, thick, stroke if fill else None))
        return items
    if fill is None and _pale(stroke, ink) and (stroke or ink):
        fill = CHIP
    if fill is not None:
        items.append(Rect(0.0, 0.0, w, h, fill, None))
    if sign.hatch and ink is not None:
        items += [Line(*line, drawing_legend.HATCH_WIDTH, ink)
                  for line in drawing_legend.hatch_lines(sign.hatch, (0.0, 0.0, w, h), drawing_legend.HATCH_MM)]
    if stroke is not None and thick > 0:
        e = thick / 2  # inside the box
        if not sign.dash:
            items.append(Rect(e, e, w - thick, h - thick, None, stroke, thick))
        else:
            for x1, y1, x2, y2 in ((0, e, w, e), (w - e, 0, w - e, h), (w, h - e, 0, h - e), (e, h, e, 0)):
                n = math.hypot(x2 - x1, y2 - y1)
                items += [Line(x1 + (x2 - x1) * a / n, y1 + (y2 - y1) * a / n, x1 + (x2 - x1) * b / n, y1 + (y2 - y1) * b / n,
                               thick, stroke) for a, b in drawing_legend.dashes(sign.dash, n)]
    if fill not in (None, CHIP) and _pale(stroke, fill, ink):
        items.append(Rect(0.1, 0.1, w - 0.2, h - 0.2, None, CHIP, 0.2))  # white on white paper: its edge, over its stroke
    return items


def _flow(sizes: list[int], rows: int) -> tuple[list[tuple[int, int]], int]:
    """Groups of ``sizes`` lines (the first is a heading, never alone at the foot of a column) in columns of ``rows``: the
    place ``(column, row)`` of every line in turn, and how many columns they take."""
    at, out = 0, []
    for n in sizes:
        if n > 1 and at % rows == rows - 1 and rows > 1:
            at += 1
        out += [divmod(at + i, rows) for i in range(n)]
        at += n
    return out, math.ceil(at / rows)


def _shares(counts: list[int], rows: int, columns: int) -> list[int]:
    """How many entries of each group are shown in so many ``columns`` of ``rows`` lines: all of them, or equal parts of the
    room, at least one each and a line for what is left out (never for one entry: it would take its place)."""
    def whole(shown):
        return [n if n - k <= 1 else k for n, k in zip(counts, shown)]

    def fits(shown):
        return _flow([1 + k + (k < n) for n, k in zip(counts, shown)], rows)[1] <= columns

    level = min(max(counts), rows * columns)
    while level > 1 and not fits(whole([min(n, level) for n in counts])):
        level -= 1
    shown = whole([min(n, level) for n in counts])
    grown = fits(shown)
    while grown:  # what is left of the room
        grown = False
        for i, n in enumerate(counts):
            more = whole([k + (j == i) if k < counts[j] else k for j, k in enumerate(shown)])
            if shown[i] < n and fits(more):
                shown, grown = more, True
    return shown


def _left_out(key: str, n: int, language: str) -> str:
    """The line for ``n`` entries of the group ``key`` that have no room."""
    units, lang = key == "units", 0 if language == "it" else 1
    return TEXT[("one_" if n == 1 else "") + ("more_units" if units else "more")][lang].format(n)


@lru_cache(maxsize=64)
def _drawings_cell(drawings: drawing_legend.Drawings, language: str, k: float, width: float, limit: float) -> tuple:
    """The legend of the drawings from its top left corner, in columns: ``(height, items, entries left out)``. Its texts are
    never smaller than the others of the plate: what has no room is counted."""
    w = Words(language)
    size, pad, gap = VALUE_SIZE * k, 4.0 * k, 5.0 * k
    step, (sw, sh), space = 4.5 * k, (v * k for v in SIGN_MM), 1.6 * k
    groups = [g for g in drawings.groups if g.entries]
    if not groups:
        return drawings.room, (), 0
    items: list = []
    title, top = _said(w, drawings.title), 2.2 * k
    if title:
        items.append(Text(pad, top + INFO * k * PT, _fit(title, width - 2 * pad, INFO * k, True), INFO * k, True))
        top += INFO * k * PT * 1.3 + 0.8 * k

    def said(key: str, n: int) -> str:
        return _left_out(key, n, language)

    texts = [(_said(w, g.title), [_said(w, e.text) for e in g.entries]) for g in groups]
    need = max([text_width(head, size, True) for head, _t in texts]
               + [min(len(e.signs), SIGNS_SHOWN) * (sw + space) + text_width(t, size)
                  for g, (_h, lines) in zip(groups, texts) for e, t in zip(g.entries, lines)]
               + [text_width(said(g.key, len(g.entries)), size) for g in groups if len(g.entries) > 1])
    across = width - 2 * pad
    wide = min(need, COLUMN_MM[1] * k, across)
    columns, narrow = (max(1, math.floor((across + gap) / (v + gap) + 1e-6)) for v in (wide, min(wide, COLUMN_MM[0] * k)))
    most = max(2, math.floor((limit - top - 1.4 * k) / step))
    while columns < narrow and _flow([1 + len(g.entries) for g in groups], most)[1] > columns:
        columns += 1  # longer texts are cut before entries are left out
        wide = (across + gap) / columns - gap
    left_out, counts = 0, [len(g.entries) for g in groups]
    dropped = 0
    while len(counts) > 1 and _flow([min(n + 1, 3) for n in counts] + [1] * bool(dropped), most)[1] > columns:
        dropped += counts.pop()  # not even an entry of each group: the last ones are only counted
    room = most * columns - bool(dropped)
    shown = _shares(counts, most, columns) if room else [0] * len(counts)
    sizes = [1 + a + (a < n) for n, a in zip(counts, shown)] + [1] * bool(dropped)
    while dropped and max(shown) > 1 and _flow(sizes, most)[1] > columns:  # the line of the groups left out: a place for it
        i = max(range(len(shown)), key=shown.__getitem__)
        shown[i] = max(1, shown[i] - (2 if shown[i] == counts[i] else 1))
        sizes = [1 + a + (a < n) for n, a in zip(counts, shown)] + [1]
    rows = next((r for r in range(1, most) if _flow(sizes, r)[1] <= columns), most)
    places = iter(_flow(sizes, rows)[0])

    def place() -> tuple[float, float]:
        column, row = next(places)
        return pad + column * (wide + gap), top + row * step

    base = (sh + size * PT * 0.73) / 2  # of a text in the middle of its sign
    for g, (head, lines), n, a in zip(groups, texts, counts, shown):
        x, y = place()
        items.append(Text(x, y + base, _fit(head, wide, size, True), size, True))
        for entry, text in zip(g.entries[:a], lines):
            x, y = place()
            for sign in entry.signs[:SIGNS_SHOWN]:
                items += [_moved(i, x, y, math.inf) for i in _sign(sign, sw, sh)]
                x += sw + space
            used = min(len(entry.signs), SIGNS_SHOWN) * (sw + space)
            items.append(Text(x, y + base, _fit(text, wide - used + 1e-6, size), size))
        if a < n:
            left_out += n - a
            x, y = place()
            items.append(Text(x, y + base, _fit(said(g.key, n - a), wide, size), size, False, GREY))
    if dropped:
        left_out += dropped
        x, y = place()
        items.append(Text(x, y + base, _fit(said("", dropped), wide, size), size, False, GREY))
    used = max(1, max(r for _c, r in _flow(sizes, rows)[0]) + 1)
    return max(drawings.room, top + used * step + 0.9 * k), tuple(items), left_out


def _drawings(s: Sheet, w: Words) -> tuple:
    (W, H), m = page_size(s), _margin(s)
    return _drawings_cell(s.drawings, w.language, _k(s), W - 2 * m, DRAWINGS_PART * (H - 2 * m)) if _has_drawings(s) \
        else (0.0, (), 0)


def drawings_height(sheet: Sheet) -> float:
    """The height of the legend of the drawings on the page, mm; 0 without one."""
    return _drawings(sheet, Words(sheet.language))[0]


def drawings_left_out(sheet: Sheet) -> int:
    """How many entries of the legend of the drawings have no room (the plate says how many)."""
    return _drawings(sheet, Words(sheet.language))[2]


def _moved(item, dx: float, dy: float, bottom: float):
    """``item`` of a cell at its place on the page; an endless line stops at ``bottom``."""
    if isinstance(item, Line):
        return replace(item, x1=item.x1 + dx, y1=item.y1 + dy, x2=item.x2 + dx, y2=min(item.y2 + dy, bottom))
    if isinstance(item, Outline):
        return replace(item, points=[(x + dx, y + dy) for x, y in item.points])
    return replace(item, x=item.x + dx, y=item.y + dy)


def _rooms(s: Sheet) -> tuple[float, float, float, float]:
    """Room of the values around the view: left, top, right, bottom (mm)."""
    k = _k(s)
    if not _has_values(s):
        return 0.0, 0.0, 0.0, 0.0
    return (4.6 * k,) * 4 if s.kind == "plan" else (14.5 * k, 0.0, 14.5 * k, 4.6 * k)


def _block(s: Sheet, w: Words) -> tuple[tuple, list]:
    """The title block along the bottom of the page: its top and the view above it ``(x, y, w, h)``, and its items."""
    (W, H), m, k = page_size(s), _margin(s), _k(s)
    metric_w, metric_h, metric = _metric_cell(s, w)
    left_w, legend_w, legend_h, row_h, legend = W - 2 * m - metric_w, 0.0, 0.0, 0.0, []
    if _has_legend(s):  # between the texts and the scale, or where these would be left too narrow a row above them
        if _legend_beside(s, left_w):
            legend_w = LEGEND_MM * k
            legend_h, legend = _legend_cell(s, w, legend_w, False)
            left_w -= legend_w
        else:
            row_h, legend = _legend_cell(s, w, W - 2 * m, True)
    for lines in ((3, 3, 3), (3, 2, 2), (2, 2, 2), (2, 2, 1), (2, 1, 1), (1, 1, 1)):
        left_h, left = _left_cell(s, w, left_w, lines)
        if left_h <= BLOCK_LIMIT * k:
            break
    high = max(left_h, metric_h, legend_h)
    top, bottom = H - m - high - row_h, H - m
    cells, row_top = top + row_h, top
    draw_h, drawings, _out = _drawings(s, w)
    items = [Rect(m, top, W - 2 * m, high + row_h, None, INK, FRAME)]
    if draw_h:  # a band of its own, over the title block
        top -= draw_h
        if drawings:
            items.append(Rect(m, top, W - 2 * m, draw_h, None, INK, FRAME))
            items += [_moved(i, m, top, top + draw_h) for i in drawings]
    if row_h:
        items.append(Line(m, cells, W - m, cells))
        items += [_moved(i, m, row_top, cells) for i in legend]
    elif legend:
        items.append(Line(m + left_w, cells, m + left_w, bottom))
        items += [_moved(i, m + left_w, cells, bottom) for i in legend]
    items.append(Line(W - m - metric_w, cells, W - m - metric_w, bottom))
    items += [_moved(i, m, cells, bottom) for i in left]
    items += [_moved(i, W - m - metric_w, cells, bottom) for i in metric]
    l, t, r, b = _rooms(s)
    return (m + l, m + t, W - 2 * m - l - r, top - 2.0 * k - b - m - t), items


def drawing_area(sheet: Sheet) -> tuple[float, float, float, float]:
    """Where the view is on the page: ``(x, y, w, h)`` in mm from the top left. It depends on the paper, the kind, the
    references and the texts, never on the centre or the scale."""
    _check(sheet)
    return _block(sheet, Words(sheet.language))[0]


def window(sheet: Sheet) -> Window:
    """What the view shows: the rectangle of its plane, in metres. ``ValueError`` for a view without a scale
    (a perspective, an ``ortho3d`` with ``scale=None``: :func:`pixels` is all it needs)."""
    if _unscaled(sheet):
        raise ValueError("a view without a scale has no window in metres")
    _x, _y, w, h = drawing_area(sheet)
    f = _scale(sheet) / 2000.0
    cx, cy = (float(v) for v in sheet.centre)
    return Window(cx - w * f, cy - h * f, cx + w * f, cy + h * f, sheet.transform)


def pixels(sheet: Sheet, dpi: float) -> tuple[int, int]:
    """Width and height in pixels of the image of the view at ``dpi``."""
    if not _finite(dpi) or dpi <= 0:
        raise ValueError(f"dpi: a positive number, not {dpi!r}")
    _x, _y, w, h = drawing_area(sheet)
    return max(1, round(w / 25.4 * dpi)), max(1, round(h / 25.4 * dpi))


def propose_scale(width_m: float, height_m: float, paper: str, landscape: bool = False, sheet: Sheet | None = None) -> int:
    """The largest scale of :data:`SCALES` (its denominator) that shows ``width_m`` by ``height_m`` metres; beyond the
    list 2000, 5000, 10000... ``sheet``: the plate it is for (its kind, references and texts change the room there is);
    without it a plan with its grid and an ordinary title block."""
    if not _finite(width_m, height_m) or width_m < 0 or height_m < 0 or max(width_m, height_m) <= 0:
        raise ValueError("the size of the view: two positive numbers")
    if sheet is None:
        sheet = Sheet(block=TitleBlock("-", "-", "-", "-", "-", "-", "-"), north=0.0)
    _x, _y, w, h = drawing_area(replace(sheet, paper=paper, landscape=landscape))
    need = max(width_m * 1000.0 / w, height_m * 1000.0 / h) * (1 - 1e-9)
    for scale in SCALES:
        if scale >= need:
            return scale
    for scale in (first * power for power in (1000, 10_000, 100_000, 1_000_000) for first in (1, 2, 5)):
        if need <= scale <= SCALE_RANGE[1]:
            return scale
    raise ValueError(f"the view is too large for a scale of 1:{SCALE_RANGE[1]}")


# ----------------------------------------------------------------------------------------------------------- the grid
def _step(span: float) -> float:
    """The first step of :func:`archaeo.sections.grid_step` not under ``span``, at any order of magnitude."""
    from ..archaeo.sections import grid_step

    power = 10.0 ** math.floor(math.log10(span) + 1e-9)
    return grid_step(span / power * (1 - 1e-9), 1) * power


def _grid_affine(s: Sheet) -> tuple:
    """From the plane of the view to the values of the grid drawn. With the coordinates hidden it says nothing of where
    the survey is: for a plan metres from the centre of the window, turned as the arrow; for an elevation the heights
    are from the centre too, the distances are the true ones."""
    if s.show_coordinates:
        return _affine(s.transform)
    cx, cy = (float(v) for v in s.centre)
    if s.kind == "elevation":
        return 1.0, 0.0, _affine(s.transform)[2], 0.0, 1.0, -cy
    t = math.radians(float(s.north) if _has_north(s) else grid_north(s.transform))
    a, b = math.cos(t), math.sin(t)
    return a, -b, -(a * cx - b * cy), b, a, -(b * cx + a * cy)


def grid_steps(sheet: Sheet) -> tuple[float, float]:
    """Distance of the lines of X and of those of Y, 3 to 12 cm on the page: in the units of the grid, in metres when
    the coordinates are hidden."""
    if not sheet.show_coordinates:
        return (_step(GRID_MM * _k(sheet) * _scale(sheet) / 1000.0),) * 2
    a, b, _c, d, e, _f = _affine(sheet.transform)
    metres = GRID_MM * _k(sheet) * _scale(sheet) / 1000.0
    return _step(metres * math.hypot(a, b)), _step(metres * math.hypot(d, e))


def _decimals(step: float) -> int:
    return next((d for d in range(12) if abs(round(step, d) - step) <= abs(step) * 1e-6), 12)


def _multiples(lo: float, hi: float, step: float) -> list[float]:
    """The multiples of ``step`` between two values, both included."""
    return [i * step for i in range(math.ceil(lo / step - 1e-6), math.floor(hi / step + 1e-6) + 1)]


def _clip(x1, y1, x2, y2, area):
    """The part of a segment inside the area, or None."""
    x, y, w, h = area
    t0, t1, dx, dy = 0.0, 1.0, x2 - x1, y2 - y1
    for p, q in ((-dx, x1 - x), (dx, x + w - x1), (-dy, y1 - y), (dy, y + h - y1)):
        if abs(p) < 1e-12:
            if q < 0:
                return None
        elif p < 0:
            t0 = max(t0, q / p)
        else:
            t1 = min(t1, q / p)
    return None if t0 >= t1 else (x1 + t0 * dx, y1 + t0 * dy, x1 + t1 * dx, y1 + t1 * dy)


def _grid(s: Sheet, w: Words, area: tuple) -> list:
    """The crosses on the view and, around it, the values: those of a plan above, below and at the sides, read from the
    right there; the heights of an elevation at both sides, the distances along it below."""
    win = window(s)
    x, y, wide, high = area
    k, mm = _k(s), 1000.0 / _scale(s)
    a, b, c, d, e, f = _grid_affine(s)
    det = a * e - b * d
    xs, ys = zip(*((a * px + b * py + c, d * px + e * py + f) for px in (win.x0, win.x1) for py in (win.y0, win.y1)))
    sx, sy = grid_steps(s)
    eastings, northings = _multiples(min(xs), max(xs), sx), _multiples(min(ys), max(ys), sy)

    def page(px: float, py: float) -> tuple[float, float]:
        return x + (px - win.x0) * mm, y + (win.y1 - py) * mm

    arms = []
    half = 2.5 * k
    for ux, uy in ((e / det, -d / det), (-b / det, a / det)):  # the axes of the grid on the plane
        n = math.hypot(ux, uy)
        arms.append((ux / n * half, -uy / n * half))
    halo, dark = [], []
    for gx in eastings:
        for gy in northings:
            px, py = page((e * (gx - c) - b * (gy - f)) / det, (a * (gy - f) - d * (gx - c)) / det)
            if not (x <= px <= x + wide and y <= py <= y + high):
                continue
            for dx, dy in arms:
                part = _clip(px - dx, py - dy, px + dx, py + dy, area)
                if part:
                    halo.append(Line(*part, 0.55 * k, WHITE))  # it shows on a dark view too
                    dark.append(Line(*part, 0.18 * k, INK))
    items = halo + dark
    if not _has_values(s):
        return items

    size, tick, gap = VALUE_SIZE * k, 1.2 * k, 0.8 * k
    plan = s.kind == "plan"
    names = (" E", " N") if _clean(s.block.crs) else (" X", " Y")

    # once for both axes, at 45 degrees and askew too: which one has its values above and below, the other at the sides
    upright = 0 if abs(a * e) >= abs(b * d) * (1 - 1e-9) else 1
    shown = [v for v in northings if win.y0 - 1e-9 <= (v - f) / e <= win.y1 + 1e-9] if not plan else []
    base = 0.0 if s.show_coordinates or not shown else shown[0]  # hidden: the heights from the lowest mark

    def text_of(value: float, step: float, axis: int) -> str:
        if plan:
            return w.coordinate(value, _decimals(step)).replace("-", "−") + names[axis]
        if axis == 0:
            return w.coordinate(value, _decimals(step)).replace("-", "−")
        if not s.show_coordinates:
            value -= base
            return "0" if abs(value) < step * 1e-6 else "+" + w.coordinate(value, _decimals(step))
        text = w.coordinate(abs(value), max(2, _decimals(step)))
        return ("±" if abs(value) < step * 1e-6 else "+" if value > 0 else "−") + text

    def place(centre: float, width: float, lo: float, hi: float, ends: list) -> float | None:
        """Where a value as wide as ``width`` starts: centred on its line but inside the side of the frame; None when
        it would touch the one before it."""
        start = min(max(centre - width / 2, lo), hi - width)
        if start < lo - 1e-6 or (ends and start < ends[-1] + 1.0 * k):
            return None
        ends.append(start + width)
        return start

    for axis, (values, step, p, q, r) in enumerate(((eastings, sx, a, b, c), (northings, sy, d, e, f))):
        if axis == upright:  # its lines go up the page: above and below
            for edge, side in ((win.y1, -1), (win.y0, 1))[0 if plan else 1:]:
                ends: list = []
                py = y if side < 0 else y + high
                for value, px in sorted(((v, page((v - r - q * edge) / p, 0)[0]) for v in values), key=lambda i: i[1]):
                    if not x - 1e-6 <= px <= x + wide + 1e-6:
                        continue
                    text = text_of(value, step, axis)
                    start = place(px, text_width(text, size), x, x + wide, ends)
                    if start is not None:
                        items.append(Line(px, py, px + side * tick * max(-1.0, min(1.0, q / p)), py + side * tick))  # along its line
                        items.append(Text(start, py - tick - gap if side < 0 else py + tick + gap + size * PT * 0.73,
                                          text, size))
        else:  # across the page: at the sides
            for edge, side in ((win.x0, -1), (win.x1, 1)):
                ends = []
                px = x if side < 0 else x + wide
                for value, py in sorted(((v, page(0, (v - r - p * edge) / q)[1]) for v in values), key=lambda i: i[1]):
                    if not y - 1e-6 <= py <= y + high + 1e-6:
                        continue
                    text = text_of(value, step, axis)
                    if plan:
                        width = text_width(text, size)
                        start = place(py, width, y, y + high, ends)
                        if start is None:
                            continue
                        at = px - tick - gap if side < 0 else px + tick + gap + size * PT * 0.73
                        items.append(Text(at, start + width, text, size, upright=True))
                    else:
                        cap = size * PT * 0.73
                        start = place(py, cap, y, y + high, ends)
                        if start is None:
                            continue
                        small = min(1.0, (_rooms(s)[0] - tick - gap) / text_width(text, size))
                        width = text_width(text, size * small)
                        at = px - tick - gap - width if side < 0 else px + tick + gap
                        items.append(Text(at, start + cap, text, size * small))
                    items.append(Line(px, py, px + side * tick, py + side * tick * max(-1.0, min(1.0, p / q))))
    return items


def layout(sheet: Sheet) -> Layout:
    """The page in millimetres from its top left, in the order it is drawn."""
    _check(sheet)
    w = Words(sheet.language)
    area, block = _block(sheet, w)
    items: list = [Picture(*area)]
    if _has_grid(sheet):
        items += _grid(sheet, w, area)
    items.append(Rect(*area, None, INK, FRAME, view=True))
    return Layout(*page_size(sheet), area, items + block)


# -------------------------------------------------------------------------------------------------------- the back ends
def _close(source) -> None:
    close = getattr(source, "close", None)
    if callable(close):
        close()


def _pixels_of(image):
    """An image of Pillow of any mode as RGB, RGBA or L."""
    if image.mode in ("RGB", "RGBA", "L"):
        return np.asarray(image)
    if image.mode.startswith("I;16"):  # 16 bits: their upper 8, where Pillow would clip them
        return (np.asarray(image).astype(np.uint16) >> 8).astype(np.uint8)
    alpha = image.mode in ("LA", "La", "PA", "RGBa") or "transparency" in image.info
    return np.asarray(image.convert("RGBA" if alpha else "RGB"))


def _paste(canvas, at: tuple[int, int], size: tuple[int, int], strips, progress) -> None:
    """The strips ``(top, array)`` of a view on ``canvas``, its corner ``at``. ``ValueError`` unless together they are
    an image of ``size``, every row once; a generator is closed whatever happens."""
    from PIL import Image

    w, h = size
    rows = np.zeros(h, bool)
    if isinstance(strips, (np.ndarray, Image.Image)):
        strips = [(0, strips)]
    try:
        progress(0.0, "Print: the view")
        for top, strip in strips:
            strip = _pixels_of(strip) if isinstance(strip, Image.Image) else np.asarray(strip)
            if strip.dtype != np.uint8 or strip.ndim not in (2, 3) or strip.ndim == 3 and strip.shape[2] not in (3, 4):
                raise ValueError(f"the image of the view: RGB of 8 bits, not {strip.dtype} {strip.shape}")
            n, top = strip.shape[0], int(top)
            if strip.shape[1] != w or top < 0 or top + n > h or rows[top:top + n].any():
                raise ValueError(f"the image of the view: {w} x {h} pixels, every row once, not rows {top}-{top + n} "
                                 f"of {strip.shape[1]}")
            rows[top:top + n] = True
            for r in range(0, n, 256):  # a little at a time: a whole view is never there twice
                part = strip[r:r + 256]
                if part.ndim == 3 and part.shape[2] == 4:
                    alpha = part[..., 3:].astype(np.uint16)
                    part = ((part[..., :3] * alpha + 255 * (255 - alpha) + 127) // 255).astype(np.uint8)
                canvas.paste(Image.fromarray(np.ascontiguousarray(part)).convert("RGB"), (at[0], at[1] + top + r))
            progress(rows.sum() / h)
        if not rows.all():
            raise ValueError(f"the image of the view: {w} x {h} pixels, {int((~rows).sum())} rows are missing")
    finally:
        _close(strips)


class _Png:
    """The page drawn with Pillow."""

    def __init__(self, sheet: Sheet, dpi: float):
        from PIL import Image, ImageDraw

        self.f = dpi / 25.4
        self.page = Image.new("RGB", (round(page_size(sheet)[0] * self.f), round(page_size(sheet)[1] * self.f)), WHITE)
        self.draw_ = ImageDraw.Draw(self.page)
        self.size = pixels(sheet, dpi)
        self.files = font_files()
        self.fonts: dict = {}

    def view(self, area, strips, progress) -> None:
        self.at = (round(area[0] * self.f), round(area[1] * self.f))
        _paste(self.page, self.at, self.size, strips, progress)

    def draw(self, items) -> None:
        for i in items:
            if isinstance(i, Line):
                self._line(i)
            elif isinstance(i, Rect):
                self._rect(i)
            elif isinstance(i, Outline):
                pts = [(x * self.f, y * self.f) for x, y in i.points]
                self.draw_.polygon(pts, fill=i.fill)
                if i.stroke is not None:
                    self.draw_.line(pts + pts[:2], fill=i.stroke, width=max(1, round(i.width * self.f)), joint="curve")
            elif isinstance(i, Text):
                self._text(i)
            elif i.image is not None:
                from PIL import Image

                size = max(1, round(i.w * self.f)), max(1, round(i.h * self.f))
                self.page.paste(i.image.resize(size, Image.Resampling.LANCZOS), (round(i.x * self.f), round(i.y * self.f)))

    def _bar(self, x1, y1, x2, y2, width, colour) -> None:
        """An upright or level line between two points in pixels, of a whole width."""
        n = max(1, round(width * self.f))
        if abs(x2 - x1) < abs(y2 - y1):
            x = round(x1 - n / 2)
            box = (x, round(min(y1, y2)), x + n - 1, round(max(y1, y2)) - 1)
        else:
            y = round(y1 - n / 2)
            box = (round(min(x1, x2)), y, round(max(x1, x2)) - 1, y + n - 1)
        if box[2] >= box[0] and box[3] >= box[1]:
            self.draw_.rectangle(box, fill=colour)

    def _line(self, i: Line) -> None:
        pts = [v * self.f for v in (i.x1, i.y1, i.x2, i.y2)]
        if abs(i.x1 - i.x2) < 1e-6 or abs(i.y1 - i.y2) < 1e-6:
            self._bar(*pts, i.width, i.colour)
        else:
            self.draw_.line(pts, fill=i.colour, width=max(1, round(i.width * self.f)))

    def _rect(self, i: Rect) -> None:
        if i.view:
            x0, y0 = self.at
            x1, y1 = x0 + self.size[0], y0 + self.size[1]
        else:
            x0, y0, x1, y1 = (round(v * self.f) for v in (i.x, i.y, i.x + i.w, i.y + i.h))
        if i.fill is not None:
            self.draw_.rectangle((x0, y0, x1 - 1, y1 - 1), fill=i.fill)
        if i.stroke is not None:
            o = max(1, round(i.width * self.f)) / 2
            for a in ((x0 - o, y0, x1 + o, y0), (x0 - o, y1, x1 + o, y1), (x0, y0, x0, y1), (x1, y0, x1, y1)):
                self._bar(*a, i.width, i.stroke)

    def _text(self, i: Text) -> None:
        from PIL import Image, ImageDraw, ImageFont

        px = i.size * PT * self.f
        font = self.fonts.get((px, i.bold))
        if font is None:
            path = self.files.get("B" if i.bold else "") or self.files.get("")
            font = _truetype(path, px) if path else ImageFont.load_default()
            self.fonts[px, i.bold] = font
        anchor = "ls" if hasattr(font, "getmetrics") else None
        x, y = i.x * self.f, i.y * self.f
        if not i.upright:
            for c in i.text:  # letter by letter, where the layout has them: as in the PDF
                self.draw_.text((x, y), c, fill=i.colour, font=font, anchor=anchor)
                x += _advance(c, i.bold) * px
            return
        up, down = math.ceil(px * 1.1), math.ceil(px * 0.4)
        length = math.ceil(sum(_advance(c, i.bold) for c in i.text) * px) + 2
        mask = Image.new("L", (length, up + down), 0)
        pen, at = ImageDraw.Draw(mask), 0.0
        for c in i.text:
            pen.text((at, up), c, fill=255, font=font, anchor=anchor)
            at += _advance(c, i.bold) * px
        self.draw_.bitmap((round(x) - up, round(y) - length), mask.transpose(Image.Transpose.ROTATE_90), fill=i.colour)


def render(sheet: Sheet, strips, dpi: float, progress=None):
    """The page as an image of Pillow: what the PNG is, and the preview at a low ``dpi``. ``strips``: the image of the
    view at ``pixels(sheet, dpi)``, whole (an array) or as ``(top, array)``."""
    plan = layout(sheet)
    out = _Png(sheet, dpi)
    out.view(plan.area, strips, as_progress(progress))
    out.draw(plan.items)
    return out.page


def _indexed(canvas):
    """``canvas`` with a palette when it has at most :data:`COLOURS` colours (the same pixel by pixel), else None."""
    from PIL import Image

    found = canvas.getcolors(COLOURS)
    if found is None:
        return None
    palette = np.array(sorted(c for _n, c in found), np.uint32)
    codes = palette[:, 0] << 16 | palette[:, 1] << 8 | palette[:, 2]
    w, h = canvas.size
    out = np.empty((h, w), np.uint8)
    for r in range(0, h, 256):
        part = np.asarray(canvas.crop((0, r, w, min(h, r + 256))), np.uint32)
        out[r:r + 256] = np.searchsorted(codes, part[..., 0] << 16 | part[..., 1] << 8 | part[..., 2])
    image = Image.frombuffer("P", (w, h), out, "raw", "P", 0, 1)
    image.putpalette(palette.astype(np.uint8).tobytes())
    return image


def _program() -> str:
    from .. import __version__

    return f"pyarchinit-photogrammetry {__version__}"


def _pdf(title: str, language: str):
    """An empty PDF with the fonts and the metadata of the plates."""
    from fpdf import FPDF, ViewerPreferences

    pdf = FPDF(unit="mm", format="A4")
    files = font_files()
    for style in ("", "B") if files.get("") else ():
        pdf.add_font("ppgsans", style, str(files.get(style) or files[""]))
    pdf.ppg_family = "ppgsans" if files.get("") else "helvetica"
    pdf.set_margin(0)
    pdf.set_auto_page_break(False)
    if title:
        pdf.set_title(title)
    pdf.set_creator(_program())
    pdf.set_producer(_program())
    pdf.set_lang(language)
    pdf.viewer_preferences = ViewerPreferences(print_scaling="None")  # printed as large as it is, not "to fit"
    return pdf


def _pdf_page(pdf, sheet: Sheet, strips, dpi: float, progress) -> None:
    from PIL import Image

    plan = layout(sheet)
    size = pixels(sheet, dpi)
    canvas = Image.new("RGB", size, WHITE)
    _paste(canvas, (0, 0), size, strips, progress.sub(0.0, 0.8))
    progress(0.8, "Print: the page")
    if size[0] * size[1] > SMALL:
        view = _indexed(canvas) if size[0] * size[1] <= LOSSLESS_MAX else None
        if view is None:
            view = io.BytesIO()
            canvas.save(view, "JPEG", quality=JPEG_QUALITY, subsampling=0)
        canvas = None
    else:
        view = canvas
    progress(0.9)
    pdf.add_page(orientation="P", format=(plan.width, plan.height))
    for i in plan.items:
        if isinstance(i, Line):
            pdf.set_draw_color(*i.colour)
            pdf.set_line_width(i.width)
            pdf.line(i.x1, i.y1, i.x2, i.y2)
        elif isinstance(i, Rect):
            pdf.set_line_width(i.width)
            if i.stroke is not None:
                pdf.set_draw_color(*i.stroke)
            if i.fill is not None:
                pdf.set_fill_color(*i.fill)
            pdf.rect(i.x, i.y, i.w, i.h, style=("D" if i.stroke is not None else "") + ("F" if i.fill is not None else ""))
        elif isinstance(i, Outline):
            pdf.set_line_width(i.width)
            pdf.set_draw_color(*(i.stroke or INK))
            pdf.set_fill_color(*i.fill)
            pdf.polygon(i.points, style="DF" if i.stroke is not None else "F")
        elif isinstance(i, Text):
            pdf.set_font(pdf.ppg_family, "B" if i.bold else "", i.size)
            pdf.set_text_color(*i.colour)
            text = i.text
            if pdf.ppg_family == "helvetica":  # no Unicode font on this computer
                text = text.replace("−", "-").encode("cp1252", "replace").decode("cp1252")
            if i.upright:
                with pdf.rotation(90, i.x, i.y):
                    pdf.text(i.x, i.y, text)
            else:
                pdf.text(i.x, i.y, text)
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", Image.DecompressionBombWarning)
                pdf.image(view if i.image is None else i.image, i.x, i.y, i.w, i.h)
    progress(1.0)


def _save_pdf(pdf, path: Path) -> None:
    from fpdf.output import OutputProducer

    class Producer(OutputProducer):
        def _add_info(self):
            info = super()._add_info()
            info.creation_date = None  # neither when nor, by its time zone, where it was made
            return info

    pdf.output(str(path), output_producer_class=Producer)


def _make_folder(folder: Path, made: list) -> None:
    """``folder`` and those above it that are missing; the ones made here are added to ``made``."""
    missing = []
    while not folder.exists():
        missing.append(folder)
        if folder.parent == folder:  # a drive or a share that is not there: mkdir says so
            break
        folder = folder.parent
    for f in reversed(missing):
        try:
            f.mkdir()
        except FileExistsError:  # made by somebody else meanwhile
            continue
        made.append(f)


def _discard(part: Path, made: list) -> None:
    """After a failure: the temporary file and the folders made for it, unless something else is there now."""
    try:
        part.unlink(missing_ok=True)
        for folder in reversed(made):
            folder.rmdir()
    except OSError:  # it must not hide why the writing failed
        pass


def _check_target(target: Path) -> None:
    """``OSError`` for a target that can never be written: a folder, a name the disk does not take."""
    try:
        mode = os.stat(target).st_mode
    except FileNotFoundError:
        return
    if stat.S_ISDIR(mode):
        raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), str(target))


def _save_png(page, part: Path, progress, **options) -> None:
    """``page`` compressed in a thread of its own, seconds for a large one, while ``progress`` goes on being told (the window
    answers). Cancelled, it ends first: the file is then deleted."""
    failed = []

    def save():
        try:
            page.save(part, "PNG", **options)
        except BaseException as exc:  # noqa: BLE001 - raised again by the caller
            failed.append(exc)

    worker = threading.Thread(target=save, name="ppg-png", daemon=True)
    worker.start()
    try:
        while worker.is_alive():
            worker.join(0.05)
            progress(0.95)
    finally:
        worker.join()
    if failed:
        raise failed[0]


def write(sheets, images, path, dpi=None, progress=None) -> Path:
    """The plates as a file: a PDF with a page for each, on its own paper, or a PNG (``.png``, one plate only).

    ``images``: for each sheet the image of its view, at ``pixels(sheet, dpi)`` exactly: an array (rows, columns, RGB,
    RGBA over white or grey, 8 bits) or an iterable of strips ``(top, array)``, in any order, every row once. It may be
    a generator, asked for the next one when the page before is done; the generators are closed at the end, also after
    an error. ``dpi``: one for all, or one for each sheet; default that of the paper (:func:`default_dpi`).

    Written beside ``path`` and renamed at the end: a cancelled or failed writing leaves nothing (the folders it made
    are removed too) and a file that was there as it was. A target that cannot be written is refused before the first
    image is asked for; a symbolic link is written through. Returns the path."""
    progress = as_progress(progress)
    path, sheets = Path(path), list(sheets)
    target = Path(os.path.realpath(path)) if path.is_symlink() else path
    part = target.with_name(f".{uuid.uuid4().hex}.part")
    made: list = []  # the folders made here
    done = False
    it = iter(images)
    try:
        suffix = path.suffix.lower()
        if suffix not in (".pdf", ".png"):
            raise ValueError(f"a .pdf or a .png, not {path.suffix!r}")
        if not sheets or suffix == ".png" and len(sheets) > 1:
            raise ValueError("no sheet" if not sheets else "a PNG holds one sheet")
        if hasattr(images, "__len__") and len(images) != len(sheets):
            raise ValueError(f"{len(sheets)} sheets and {len(images)} images")
        each = list(dpi) if isinstance(dpi, (list, tuple)) else [dpi] * len(sheets)
        if len(each) != len(sheets):
            raise ValueError(f"{len(sheets)} sheets and {len(each)} resolutions")
        each = [default_dpi(s.paper) if d is None else d for s, d in zip(sheets, each)]
        for s, d in zip(sheets, each):
            w, h = pixels(s, d)
            if w * h > MAX_PIXELS:
                raise ValueError(f"{w} x {h} pixels are too many: a lower resolution")
        _check_target(target)
        _make_folder(target.parent, made)
        part.touch(exist_ok=False)  # it can be written there: known before the long work
        title = next((t for t in (_clean(s.block.title) for s in sheets) if t), "")
        pdf = _pdf(title, Words(sheets[0].language).language) if suffix == ".pdf" else None
        page = None
        for n, (s, d) in enumerate(zip(sheets, each)):
            if lost := _lost(s):
                log.warning("print: sheet %d without %d logos that cannot be read", n + 1, lost)
            strips = next(it, None)
            if strips is None:
                raise ValueError(f"{len(sheets)} sheets and {n} images")
            step = progress.sub(0.9 * n / len(sheets), 0.9 / len(sheets))
            if pdf is not None:
                _pdf_page(pdf, s, strips, d, step)
            else:
                page = render(s, strips, d, step)
            del strips
        if next(it, None) is not None:
            raise ValueError(f"more images than the {len(sheets)} sheets")
        progress(0.9, "Print: writing the file")
        if pdf is not None:
            _save_pdf(pdf, part)
        else:
            from PIL.PngImagePlugin import PngInfo

            info = PngInfo()
            if title:
                info.add_itxt("Title", title)
            info.add_text("Software", _program())
            _save_png(page, part, progress, dpi=(each[0], each[0]), pnginfo=info)
        progress(0.99)
        os.replace(part, target)
        done = True
    finally:
        try:
            _close(it)
        finally:
            if not done:
                _discard(part, made)
    if not progress.cancel_requested:  # the file is there: a late cancellation does not undo it
        progress(1.0, "Print written")
    return path


__all__ = ["PAPERS", "SCALES", "KINDS", "Window", "TitleBlock", "Legend", "Sheet", "drawing_area", "window", "pixels",
           "propose_scale", "legend_left_out", "drawings_left_out", "drawings_height", "default_dpi", "page_size", "grid_north", "grid_steps", "layout", "render", "write"]
