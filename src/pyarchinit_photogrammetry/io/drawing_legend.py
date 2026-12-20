"""The legend of the drawings of a plate as plain data (no Qt): which signs are on it and what they stand for.

Who draws the view (:mod:`..gui.drawn_things`) reads every sign from the item it prints; :mod:`.print_sheet` lays them out
in millimetres and draws them as vectors. Widths, dashes, dots and hatches are in millimetres on paper, the same on the view
and in the legend: :func:`hatch_lines` is the one place that knows how a hatch is made.

A text is a string or the pair of it in Italian and in English: the plate takes the one of its language."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, fields

SIGNS = ("area", "line", "point")
HATCHES = {"-": (0.0,), "|": (90.0,), "+": (0.0, 90.0), "/": (45.0,), "\\": (-45.0,), "x": (45.0, -45.0)}  # degrees
HATCH_MM = 8 * 25.4 / 96  # between two lines, along the page: 8 pixels of a screen of 96 dpi
HATCH_WIDTH = 25.4 / 96  # mm: a pixel
GROUPS = ("states", "units", "areas", "lines", "points")  # in the order of the legend
TITLE = ("Legenda dei disegni", "Legend of the drawings")
_COLOUR = re.compile("#[0-9a-fA-F]{6}")


@dataclass(frozen=True)
class Sign:
    """How something is drawn. ``stroke`` and ``fill``: ``"#rrggbb"`` as they are on white, "" none; ``width``: of the
    stroke, mm; ``dash``: the lengths of strokes and gaps in turn, mm, () for a solid line; ``hatch``: a key of
    :data:`HATCHES` in the colour ``ink``; ``size``: across a point, mm."""

    kind: str = "area"
    stroke: str = ""
    width: float = 0.5
    dash: tuple = ()
    fill: str = ""
    hatch: str = ""
    ink: str = ""
    size: float = 0.0


@dataclass(frozen=True)
class Entry:
    """A text and the signs it explains, one or more."""

    text: str | tuple = ""
    signs: tuple = ()


@dataclass(frozen=True)
class Group:
    """Entries of one kind (``key``: of :data:`GROUPS`) under their title."""

    key: str = "areas"
    title: str | tuple = ""
    entries: tuple = ()


@dataclass(frozen=True)
class Drawings:
    """The legend of the drawings of a plate. ``room``: the least height it takes on the page, mm. The room of the view
    hangs on that of the legend and the entries on what the view shows: where the two chase each other the room is kept."""

    title: str | tuple = TITLE
    groups: tuple = field(default=())
    room: float = 0.0


def _frozen(value):
    return tuple(_frozen(v) for v in value) if isinstance(value, (list, tuple)) else value


def _made(cls, data, **parts):
    """``cls`` from plain data: the fields it has (a later version may write more), lists as tuples."""
    if isinstance(data, cls):
        return data
    if not isinstance(data, dict):
        raise ValueError(f"legend of the drawings: {cls.__name__}")
    known = {f.name: _frozen(data[f.name]) for f in fields(cls) if f.name in data}
    for key, make in parts.items():
        if key in data:
            known[key] = tuple(make(v) for v in data[key] or ())
    return cls(**known)


def read(data) -> Drawings | None:
    """A legend read back from the file of a project; None stays None."""
    def entry(d):
        return _made(Entry, d, signs=lambda s: _made(Sign, s))

    return None if data is None else _made(Drawings, data, groups=lambda g: _made(Group, g, entries=entry))


def _number(value, low: float = 0.0) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= low


def _text(value) -> bool:
    return isinstance(value, str) or isinstance(value, tuple) and len(value) == 2 and all(isinstance(v, str) for v in value)


def check(legend: Drawings) -> None:
    """``ValueError`` for a legend that cannot be drawn."""
    if not (isinstance(legend, Drawings) and _text(legend.title) and _number(legend.room)):
        raise ValueError("legend of the drawings: its title and its room")
    for group in legend.groups:
        if not (isinstance(group, Group) and isinstance(group.key, str) and _text(group.title)):
            raise ValueError("legend of the drawings: a group")
        for entry in group.entries:
            if not (isinstance(entry, Entry) and _text(entry.text) and entry.signs):
                raise ValueError("legend of the drawings: an entry has a text and a sign")
            for s in entry.signs:
                if not isinstance(s, Sign) or s.kind not in SIGNS or s.hatch and s.hatch not in HATCHES \
                        or not all(c == "" or isinstance(c, str) and _COLOUR.fullmatch(c) for c in (s.stroke, s.fill, s.ink)) \
                        or not (_number(s.width) and _number(s.size) and isinstance(s.dash, tuple)
                                and all(_number(d) for d in s.dash)) or s.dash and sum(s.dash) <= 0:
                    raise ValueError(f"legend of the drawings: a sign that cannot be drawn, {s!r}")


def count(legend: Drawings | None) -> int:
    """How many entries it has."""
    return sum(len(g.entries) for g in legend.groups) if legend is not None else 0


def hatch_lines(hatch: str, box: tuple[float, float, float, float], step: float) -> list[tuple[float, float, float, float]]:
    """The lines ``(x1, y1, x2, y2)`` of a hatch that cross ``box`` (x0, y0, x1, y1; ``y`` down the page), ``step`` from one to
    the next along the page. Their places hang on those of the page alone, not on the box: parts drawn one by one join."""
    x0, y0, x1, y1 = box
    out = []

    def every(lo: float, hi: float) -> range:
        return range(math.ceil((lo - step / 2) / step), math.floor((hi - step / 2) / step) + 1)

    for angle in HATCHES[hatch]:
        if angle == 0.0:
            out += [(x0, (i + 0.5) * step, x1, (i + 0.5) * step) for i in every(y0, y1)]
        elif angle == 90.0:
            out += [((i + 0.5) * step, y0, (i + 0.5) * step, y1) for i in every(x0, x1)]
        elif angle > 0:  # going up to the right: x + y is the same along it
            for c in ((i + 0.5) * step for i in every(x0 + y0, x1 + y1)):
                a, b = max(x0, c - y1), min(x1, c - y0)
                out.append((a, c - a, b, c - b))
        else:
            for c in ((i + 0.5) * step for i in every(x0 - y1, x1 - y0)):
                a, b = max(x0, c + y0), min(x1, c + y1)
                out.append((a, a - c, b, b - c))
    return [line for line in out if math.hypot(line[2] - line[0], line[3] - line[1]) > 1e-9]


def dashes(dash: tuple, length: float) -> list[tuple[float, float]]:
    """The strokes of a line ``length`` long, ``(start, end)``: the whole of it without a ``dash``."""
    if not dash:
        return [(0.0, length)]
    out, at, i = [], 0.0, 0
    dash = dash * 2 if len(dash) % 2 else dash
    while at < length and len(out) < 1000:
        if i % 2 == 0 and dash[i % len(dash)] > 0:
            out.append((at, min(at + dash[i % len(dash)], length)))
        at += dash[i % len(dash)]
        i += 1
    return out


__all__ = ["SIGNS", "HATCHES", "HATCH_MM", "HATCH_WIDTH", "GROUPS", "TITLE", "Sign", "Entry", "Group", "Drawings", "read", "check",
           "count", "hatch_lines", "dashes"]
