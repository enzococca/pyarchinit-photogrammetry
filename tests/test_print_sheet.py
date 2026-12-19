"""The sheet of a print (io.print_sheet): lengths measured on the file written, what a kind of view shows or not,
hidden coordinates, long texts, an interrupted writing."""
from __future__ import annotations

import io
import json
import math
import os
import re
import zlib
from dataclasses import replace

import numpy as np
import pytest
from PIL import Image

from pyarchinit_photogrammetry.core.progress import Cancelled, Progress
from pyarchinit_photogrammetry.io import print_sheet as ps
from pyarchinit_photogrammetry.io.print_sheet import Sheet, TitleBlock

pytest.importorskip("fpdf")

MM = 25.4 / 72  # a point in millimetres
BLOCK = TitleBlock(title="Saggio 1", subtitle="Pianta di fine scavo", author="A. Bianchi", institution="Ente di prova",
                   date="19/12/2026", crs="WGS 84 / UTM 33N (EPSG:32633)", heights="Quote sul livello del mare")
PLAN = Sheet(kind="plan", paper="A3", landscape=True, scale=50, centre=(317503.2, 4649871.7), block=BLOCK, grid=True,
             north=0.0, show_coordinates=True, language="it")
WALL = replace(PLAN, kind="elevation", paper="A4", landscape=False, scale=20, centre=(3.1, 12.4), north=None)


# ------------------------------------------------------------------------------------------- reading the PDF back
def _objects(data: bytes) -> dict:
    out = {}
    for m in re.finditer(rb"(?:^|\n)(\d+) 0 obj\s*", data):
        start = m.end()
        s = data.find(b"stream", start)
        e = data.find(b"endobj", start)
        if 0 <= s < e:
            head = data[start:s]
            length = int(re.search(rb"/Length (\d+)", head).group(1))
            raw = data[s + 7:s + 7 + length]
            out[int(m.group(1))] = (head, zlib.decompress(raw) if b"/FlateDecode" in head else raw)
        else:
            out[int(m.group(1))] = (data[start:e], None)
    return out


def _cmap(stream: bytes) -> dict:
    out = {}
    for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\n", stream):
        out[int(src, 16)] = bytes.fromhex(dst.decode()).decode("utf-16-be", "replace")
    return out


def _mul(m, n):
    """The matrix ``m`` applied before ``n`` (as ``cm`` does)."""
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F)


_TOKEN = re.compile(rb"\((?:[^()\\]|\\.)*\)|[^\s()]+", re.S)
_ESC = {"n": 10, "r": 13, "t": 9, "b": 8, "f": 12}


def _string(raw: bytes) -> bytes:
    def one(m):
        s = m.group(1)
        if s.isdigit():
            return bytes([int(s, 8) & 255])
        return bytes([_ESC[s.decode("latin1")]]) if s.decode("latin1") in _ESC else s

    return re.sub(rb"\\([0-7]{1,3}|.)", one, raw[1:-1], flags=re.S)


def read_pdf(path) -> list[dict]:
    """The pages of a PDF of fpdf2, read from their drawing operators, in mm from the top left of the page:
    ``size``; ``texts`` ``(text, x, y, angle)`` (start of the baseline); ``rects`` ``(x, y, w, h)``; ``lines``
    ``(x1, y1, x2, y2)``; ``paths`` (closed outlines: their points); ``images`` ``(x, y, w, h, pixels w, pixels h)``."""
    data = open(path, "rb").read()
    objs = _objects(data)
    fonts = {}
    for name, num in set(re.findall(rb"/(F\d+) (\d+) 0 R", data)):
        ref = re.search(rb"/ToUnicode (\d+) 0 R", objs[int(num)][0])
        fonts[name] = _cmap(objs[int(ref.group(1))][1])
    sizes = {}
    for name, num in set(re.findall(rb"/(I\d+) (\d+) 0 R", data)):
        head = objs[int(num)][0]
        sizes[name] = tuple(int(re.search(k + rb" (\d+)", head).group(1)) for k in (rb"/Width", rb"/Height"))
    pages = []
    for head, _s in objs.values():
        if not re.search(rb"/Type /Page\b(?!s)", head):
            continue
        box = re.search(rb"/MediaBox \[([^\]]*)\]", head)
        w, h = [float(v) for v in box.group(1).split()][2:]
        stream = objs[int(re.search(rb"/Contents (\d+) 0 R", head).group(1))][1]
        page = {"size": (w * MM, h * MM), "texts": [], "rects": [], "lines": [], "paths": [], "images": []}
        pages.append(page)

        def at(m, x, y):
            return ((m[0] * x + m[2] * y + m[4]) * MM, (h - (m[1] * x + m[3] * y + m[5])) * MM)

        ctm, stack, args, font, pos, path_ = (1, 0, 0, 1, 0, 0), [], [], {}, (0, 0), []
        for tok in _TOKEN.findall(stream):
            if re.fullmatch(rb"[-+.\d]+", tok) or tok[:1] in b"(/[":
                args.append(tok)
                continue
            num = [float(a) for a in args if re.fullmatch(rb"[-+.\d]+", a)]
            if tok == b"q":
                stack.append((ctm, font))
            elif tok == b"Q":
                ctm, font = stack.pop()
            elif tok == b"cm":
                ctm = _mul(tuple(num[-6:]), ctm)
            elif tok == b"Tf":
                font = fonts[args[-2][1:]]
            elif tok == b"Td":
                pos = tuple(num[-2:])
            elif tok == b"Tj":
                raw = _string(args[-1])
                text = "".join(font.get(int.from_bytes(raw[i:i + 2], "big"), "?") for i in range(0, len(raw), 2))
                x, y = at(ctm, *pos)
                page["texts"].append((text, x, y, math.degrees(math.atan2(ctm[1], ctm[0]))))
            elif tok == b"re":
                x, y = at(ctm, num[-4], num[-3])
                x2, y2 = at(ctm, num[-4] + num[-2], num[-3] + num[-1])
                page["rects"].append((min(x, x2), min(y, y2), abs(x2 - x), abs(y2 - y)))
            elif tok == b"m":
                path_ = [at(ctm, *num[-2:])]
            elif tok == b"l":
                path_.append(at(ctm, *num[-2:]))
            elif tok in (b"S", b"s", b"f", b"B", b"b", b"h", b"f*", b"B*") and path_:
                if len(path_) == 2:
                    page["lines"].append(path_[0] + path_[1])
                else:
                    page["paths"].append(path_)
                path_ = []
            elif tok == b"Do":
                x, y = at(ctm, 0, 1)
                x2, y2 = at(ctm, 1, 0)
                page["images"].append((x, y, x2 - x, y2 - y) + sizes[args[-1][1:]])
            args = []
    return pages


def all_bytes(path) -> bytes:
    """The file and everything that is compressed in it."""
    data = open(path, "rb").read()
    if data[:4] != b"%PDF":
        return data
    return data + b"".join(s or b"" for _h, s in _objects(data).values())


def words(page) -> str:
    return "\n".join(t[0] for t in page["texts"])


# ------------------------------------------------------------------------------------------------ images of a view
def view(sheet, dpi, marks=(), rows=200, background=(150, 140, 120)):
    """Strips of a synthetic view: ``marks`` are red squares of 1 mm on paper around points of the plane (m)."""
    w, h = ps.pixels(sheet, dpi)
    img = np.empty((h, w, 3), np.uint8)
    img[:] = background
    if marks:
        win = ps.window(sheet)
        half = max(1, round(0.5 / 25.4 * dpi))
        for x, y in marks:
            c = int((x - win.x0) / (win.x1 - win.x0) * w)
            r = int((win.y1 - y) / (win.y1 - win.y0) * h)
            img[max(0, r - half):r + half + 1, max(0, c - half):c + half + 1] = (255, 0, 0)
    return [(top, img[top:top + rows]) for top in range(0, h, rows)]


def blobs(rgb, colour=(255, 0, 0)):
    """Centres (column, row) of the spots of a colour, from left to right."""
    from scipy import ndimage

    found, n = ndimage.label((np.abs(rgb.astype(int) - colour).sum(axis=2) < 120))
    return sorted((c + 0.5, r + 0.5) for r, c in ndimage.center_of_mass(found > 0, found, range(1, n + 1)))


def rgb_of(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB")), im.info


# --------------------------------------------------------------------------------------------------- the geometry
@pytest.mark.parametrize("paper", list(ps.PAPERS))
@pytest.mark.parametrize("landscape", [False, True])
@pytest.mark.parametrize("kind", ["plan", "elevation", "ortho3d", "perspective"])
def test_the_area_is_inside_the_margins(paper, landscape, kind):
    s = replace(PLAN, paper=paper, landscape=landscape, kind=kind)
    W, H = ps.PAPERS[paper][::-1] if landscape else ps.PAPERS[paper]
    margin = 10 if paper in ("A4", "A3") else 15
    x, y, w, h = ps.drawing_area(s)
    assert x >= margin - 1e-9 and y >= margin - 1e-9 and x + w <= W - margin + 1e-9 and y + h <= H - margin + 1e-9
    assert w > 0.8 * W - 2 * margin and h > 0.5 * H


def test_the_window_is_the_area_at_the_scale():
    for scale in (50, 200, 33.3):
        s = replace(PLAN, scale=scale)
        x, y, w, h = ps.drawing_area(s)
        win = ps.window(s)
        assert win.x1 - win.x0 == pytest.approx(w * scale / 1000) and win.y1 - win.y0 == pytest.approx(h * scale / 1000)
        assert ((win.x0 + win.x1) / 2, (win.y0 + win.y1) / 2) == pytest.approx(s.centre)
        assert ps.pixels(s, 300) == (round(w / 25.4 * 300), round(h / 25.4 * 300))


def test_the_area_does_not_move_with_centre_and_scale():
    """The preview moves the area and changes the scale: the image keeps its size."""
    a = ps.drawing_area(PLAN)
    assert a == ps.drawing_area(replace(PLAN, centre=(0, 0))) == ps.drawing_area(replace(PLAN, scale=1000))


def test_a_perspective_has_no_window():
    with pytest.raises(ValueError):
        ps.window(replace(PLAN, kind="perspective"))
    assert ps.pixels(replace(PLAN, kind="perspective", scale=None), 100)[0] > 1000


@pytest.mark.parametrize("bad", [dict(kind="map"), dict(paper="B5"), dict(scale=0), dict(scale=float("nan")),
                                 dict(centre=(float("inf"), 0)), dict(north=float("nan")), dict(language="fr"),
                                 dict(transform=(1, 2, 0, 2, 4, 0)),
                                 dict(scale=0.5), dict(scale=1_000_001), dict(scale=float("inf")), dict(scale=True),
                                 dict(north=0.2), dict(north=0.2, grid=False), dict(north=0.2, show_coordinates=False),
                                 dict(kind="elevation", transform=(3.28, 0, 0, 0, 3.28, 0)),
                                 dict(kind="elevation", transform=(-1, 0, 0, 0, 1, 0)),
                                 dict(kind="elevation", transform=(1, 0, 0, 0.01, 1, 0))])
def test_a_sheet_that_cannot_be_true_is_refused(bad):
    with pytest.raises(ValueError):
        ps.drawing_area(replace(PLAN, **bad))


def test_the_scale_proposed_is_the_largest_that_shows_everything():
    for sheet in (PLAN, WALL, replace(PLAN, paper="A0")):
        _x, _y, w, h = ps.drawing_area(sheet)
        for i, scale in enumerate(ps.SCALES):
            args = (sheet.paper, sheet.landscape, sheet)
            assert ps.propose_scale(w * scale / 1000, h * scale / 1000, *args) == scale
            if i:
                assert ps.propose_scale(w * ps.SCALES[i - 1] / 1000 * 1.01, 0.01, *args) == scale
                assert ps.propose_scale(0.01, h * ps.SCALES[i - 1] / 1000 * 1.01, *args) == scale


def test_the_scale_proposed_without_a_sheet_and_beyond_the_list():
    assert ps.propose_scale(15.0, 10.0, "A3", True) == 50
    assert ps.propose_scale(0.05, 0.05, "A4") == 10
    assert ps.propose_scale(1500, 1000, "A3", True) == 5000  # a whole landscape: beyond the list, still round
    assert ps.propose_scale(1500, 1000, "A3", True) * 0.4 >= 1500
    with pytest.raises(ValueError):
        ps.propose_scale(0, 0, "A3", True)


@pytest.mark.parametrize("scale,text", [(1_000_000, "1:1000000"), (33.3, "1:33,3"), (33.34, "1:33,3"), (50.0, "1:50"),
                                        (1, "1:1"), (123456.7, "1:123456,7")])
def test_the_ratio_is_written_whole_and_is_the_one_used(scale, text):
    s = replace(PLAN, scale=scale)
    assert f"Scala {text}" in [i.text for i in ps.layout(s).items if isinstance(i, ps.Text)]
    win, written = ps.window(s), float(text[2:].replace(",", "."))
    assert (win.x1 - win.x0) * 1000 / ps.drawing_area(s)[2] == pytest.approx(written, rel=1e-9)


def test_nothing_is_proposed_beyond_the_smallest_scale():
    with pytest.raises(ValueError):
        ps.propose_scale(2_000_000, 10, "A3", True)


def test_resolution_of_each_paper():
    assert [ps.default_dpi(p) for p in ("A4", "A3", "A2", "A1", "A0")] == [300, 300, 300, 200, 200]


# ------------------------------------------------------------------------------------ true lengths, on the page
@pytest.mark.parametrize("scale,length", [(50, 10.0), (200, 40.0)])
def test_a_known_length_on_the_pdf(tmp_path, scale, length):
    s = replace(PLAN, scale=scale)
    cx, cy = s.centre
    marks = [(cx - length / 2, cy - 1), (cx + length / 2, cy + 1)]
    out = ps.write([s], [view(s, 150, marks)], tmp_path / "a.pdf", 150)
    page = read_pdf(out)[0]
    assert page["size"] == pytest.approx((420, 297), abs=0.01)
    x, y, w, h, pw, ph = next(i for i in page["images"] if i[4] > 500)
    assert (x, y, w, h) == pytest.approx(ps.drawing_area(s), abs=0.01)
    assert (pw, ph) == ps.pixels(s, 150)  # never resampled
    # 10 m at 1:50 and 40 m at 1:200 are 200 mm on the page
    spots = blobs(np.concatenate([a for _t, a in view(s, 150, marks)]))
    on_page = [(x + c / pw * w, y + r / ph * h) for c, r in spots]
    assert on_page[1][0] - on_page[0][0] == pytest.approx(200, abs=0.2)
    assert on_page[0][1] - on_page[1][1] == pytest.approx(2000 / scale, abs=0.2)
    assert f"Scala 1:{scale}" in words(page)


@pytest.mark.parametrize("scale,length", [(50, 10.0), (200, 40.0)])
@pytest.mark.parametrize("dpi", [150, 300])
def test_a_known_length_on_the_png(tmp_path, scale, length, dpi):
    s = replace(PLAN, scale=scale)
    cx, cy = s.centre
    out = ps.write([s], [view(s, dpi, [(cx - length / 2, cy - 1), (cx + length / 2, cy + 1)])], tmp_path / "a.png", dpi)
    rgb, info = rgb_of(out)
    assert info["dpi"] == pytest.approx((dpi, dpi), abs=0.02)  # whole pixels a metre
    assert rgb.shape[1] / dpi * 25.4 == pytest.approx(420, abs=0.1) and rgb.shape[0] / dpi * 25.4 == pytest.approx(297, abs=0.1)
    (c0, r0), (c1, r1) = blobs(rgb)
    assert (c1 - c0) / dpi * 25.4 == pytest.approx(200, abs=0.2)
    assert (r0 - r1) / dpi * 25.4 == pytest.approx(2000 / scale, abs=0.2)
    # and at their place on the sheet: the centre of the window is the centre of the area
    x, y, w, h = ps.drawing_area(s)
    assert (c0 + c1) / 2 / dpi * 25.4 == pytest.approx(x + w / 2, abs=0.2)
    assert (r0 + r1) / 2 / dpi * 25.4 == pytest.approx(y + h / 2, abs=0.2)


@pytest.mark.parametrize("scale,metres,unit", [(10, 0.5, "50 cm"), (20, 1, "1 m"), (25, 1, "1 m"), (50, 2, "2 m"),
                                               (100, 5, "5 m"), (200, 10, "10 m"), (250, 10, "10 m"),
                                               (1000, 50, "50 m"), (33.3, 1, "1 m"), (50000, 2000, "2 km")])
@pytest.mark.parametrize("kind", ["plan", "elevation", "ortho3d"])
def test_the_bar_is_as_long_as_it_says(tmp_path, scale, metres, unit, kind):
    s = replace(PLAN, scale=scale, kind=kind, paper="A4", grid=False)
    page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
    assert unit in words(page).split("\n")
    end = next(t for t in page["texts"] if t[0] == unit)
    area = ps.drawing_area(s)
    bars = [r for r in page["rects"] if r[1] > area[1] + area[3] and r[3] < 3 and r[2] < 60 and r[1] < end[2]]
    left, right = min(b[0] for b in bars), max(b[0] + b[2] for b in bars)
    assert right - left == pytest.approx(metres * 1000 / scale, abs=0.05)


def test_the_bar_on_the_png(tmp_path):
    s = replace(PLAN, paper="A4", landscape=False, grid=False)
    rgb, _ = rgb_of(ps.write([s], [view(s, 300)], tmp_path / "a.png", 300))
    x, y, w, h = ps.drawing_area(s)
    below = rgb[round((y + h + 2) / 25.4 * 300):]
    # the longest dark run of a row that is neither the frame nor empty: the border of the bar (2 m = 40 mm)
    best = 0
    for row in below.max(axis=2) < 90:
        edges = np.flatnonzero(np.diff(np.concatenate([[0], row.astype(int), [0]])))
        runs = edges[1::2] - edges[::2]
        best = max([best] + [int(r) for r in runs if r < 60 / 25.4 * 300])
    assert best / 300 * 25.4 == pytest.approx(40, abs=0.35)  # with the width of its line


# ------------------------------------------------------------------------------------------------- the grid
def _crosses(page, area):
    """Centres of the crosses inside the area, from their strokes."""
    x, y, w, h = area
    inside = [ln for ln in page["lines"] if x < (ln[0] + ln[2]) / 2 < x + w and y < (ln[1] + ln[3]) / 2 < y + h]
    return {(round((a + c) / 2, 1), round((b + d) / 2, 1)) for a, b, c, d in inside}


def test_crosses_and_values_are_at_their_places(tmp_path):
    page = read_pdf(ps.write([PLAN], [view(PLAN, 60)], tmp_path / "a.pdf", 60))[0]
    x, y, w, h = area = ps.drawing_area(PLAN)
    win = ps.window(PLAN)
    east = [v for v in range(317480, 317530, 2) if win.x0 < v < win.x1]
    north = [v for v in range(4649850, 4649900, 2) if win.y0 < v < win.y1]
    px = {v: x + (v - win.x0) * 20 for v in east}  # 1:50: 20 mm a metre
    py = {v: y + (win.y1 - v) * 20 for v in north}
    found = _crosses(page, area)
    for e in east:
        for n in north:
            if x + 3 < px[e] < x + w - 3 and y + 3 < py[n] < y + h - 3:
                assert any(math.dist((px[e], py[n]), c) < 0.2 for c in found), (e, n)
    size = ps.VALUE_SIZE
    for e in east:
        hits = [t for t in page["texts"] if t[0] == f"{e} E"]
        assert len(hits) == 2 and {t[2] < y for t in hits} == {True, False}  # above and below
        for t in hits:
            centre = t[1] + ps.text_width(t[0], size) / 2
            if x + 12 < px[e] < x + w - 12:
                assert centre == pytest.approx(px[e], abs=0.2)
    for n in north:
        hits = [t for t in page["texts"] if t[0] == f"{n} N"]
        assert len(hits) == 2 and all(t[3] == pytest.approx(90) for t in hits)
        for t in hits:
            if y + 12 < py[n] < y + h - 12:
                assert t[2] - ps.text_width(t[0], size) / 2 == pytest.approx(py[n], abs=0.2)


@pytest.mark.parametrize("paper", list(ps.PAPERS))
@pytest.mark.parametrize("scale", list(ps.SCALES) + [33.3, 5000, 1])
def test_crosses_are_three_to_twelve_centimetres_apart(paper, scale):
    s = replace(PLAN, paper=paper, scale=scale)
    for step in ps.grid_steps(s):
        assert 30 - 1e-6 <= step * 1000 / scale <= 120


def test_values_in_the_language_and_no_overlap(tmp_path):
    for language, text in (("it", "317503,5 E"), ("en", "317503.5 E")):
        s = replace(PLAN, scale=10, language=language)
        page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
        assert text in words(page)
    feet = 1 / 0.3048
    s = replace(PLAN, paper="A4", landscape=False, scale=10, transform=(feet, 0, 0, 0, feet, 0))
    page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
    labels = sorted((t[1], t[1] + ps.text_width(t[0], ps.VALUE_SIZE)) for t in page["texts"]
                    if t[0].endswith(" E") and t[2] < 20)
    assert len(labels) >= 2 and all(a[1] < b[0] for a, b in zip(labels, labels[1:]))


def test_grid_of_a_crs_in_feet(tmp_path):
    feet = 1 / 0.3048
    s = replace(PLAN, centre=(30.48, 15.24), transform=(feet, 0, 1000, 0, feet, 2000))
    page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
    x, _y, w, _h = ps.drawing_area(s)
    at = next(t for t in page["texts"] if t[0] == "1100 E")  # 100 ft from the origin: the centre of the window
    assert at[1] + ps.text_width(at[0], ps.VALUE_SIZE) / 2 == pytest.approx(x + w / 2, abs=0.2)


def test_grid_of_a_crs_in_degrees(tmp_path):
    k = 1 / 111320
    s = replace(PLAN, centre=(0, 0), transform=(k * 1.4, 0, 12.5, 0, k, 41.9))
    page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
    values = [t[0] for t in page["texts"] if t[0].endswith(" E")]
    assert len(set(values)) >= 3 and all(re.fullmatch(r"12,[45]\d+ E", v) for v in values)
    lon, lat = ps.grid_steps(s)
    assert 30 <= lon / (k * 1.4) * 20 <= 120 and 30 <= lat / k * 20 <= 120


def test_a_turned_plan_has_its_grid_and_arrow_turned(tmp_path):
    """A plan whose up is the grid's azimuth 30: the north is 30 degrees to the left of the top."""
    a = math.radians(30)
    # up on the page = azimuth 30: E = x cos + y sin, N = -x sin + y cos
    turn = (math.cos(a), math.sin(a), 500.0, -math.sin(a), math.cos(a), 800.0)
    assert ps.grid_north(turn) == pytest.approx(-30)
    assert ps.grid_north(None) == 0
    s = replace(PLAN, centre=(0.0, 0.0), transform=turn, north=-30.0)
    page = read_pdf(ps.write([s], [view(s, 60)], tmp_path / "a.pdf", 60))[0]
    x, y, w, h = area = ps.drawing_area(s)
    found = _crosses(page, area)
    assert any(math.dist((x + w / 2, y + h / 2), c) < 0.2 for c in found)  # 500 E, 800 N
    c = (x + w / 2 + 40 * math.sin(-a), y + h / 2 - 40 * math.cos(-a))  # 2 m north of it, 40 mm
    assert any(math.dist(c, p) < 0.2 for p in found)
    with pytest.raises(ValueError):  # the arrow would not be the north of the grid drawn
        ps.write([replace(s, north=0.0)], [view(s, 60)], tmp_path / "b.pdf", 60)


def _no_overlap(sheet):
    boxes = []
    for t in (i for i in ps.layout(sheet).items if isinstance(i, ps.Text)):
        tw, size = ps.text_width(t.text, t.size, t.bold), t.size * MM
        boxes.append((t.x - 0.75 * size, t.y - tw, t.x, t.y) if t.upright else (t.x, t.y - 0.75 * size, t.x + tw, t.y))
    for i, a in enumerate(boxes):
        for c in boxes[i + 1:]:
            assert min(a[2], c[2]) - max(a[0], c[0]) < 0.05 or min(a[3], c[3]) - max(a[1], c[1]) < 0.05, (a, c)


@pytest.mark.parametrize("degrees", [44.9, 45, 45.1, 90, 135, 225, 315, 30])
@pytest.mark.parametrize("skew", [0.0, 0.6, -0.6])
def test_each_axis_has_its_sides_at_any_angle(degrees, skew):
    t = math.radians(degrees)
    r, q = math.cos(t), math.sin(t)
    if degrees == 45:
        r = q = math.sqrt(0.5)
    s = replace(PLAN, centre=(0, 0), north=None, transform=(r, -q, 5e5, q + skew * r, r - skew * q, 46e5))
    texts = [i for i in ps.layout(s).items if isinstance(i, ps.Text)]
    level = {i.text[-1] for i in texts if not i.upright and i.text.endswith((" E", " N"))}
    up = {i.text[-1] for i in texts if i.upright}
    assert len(level) == 1 and len(up) == 1 and level != up
    _no_overlap(s)


def test_without_grid_no_crosses_nor_values(tmp_path):
    s = replace(PLAN, grid=False)
    page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
    assert not _crosses(page, ps.drawing_area(s)) and " E\n" not in words(page)
    assert ps.drawing_area(s)[2] > ps.drawing_area(PLAN)[2]
    assert BLOCK.crs in words(page)


def test_heights_and_distances_of_an_elevation(tmp_path):
    page = read_pdf(ps.write([WALL], [view(WALL, 60)], tmp_path / "a.pdf", 60))[0]
    x, y, w, h = ps.drawing_area(WALL)
    win = ps.window(WALL)
    for v in range(8, 18):
        if win.y0 + 0.1 < v < win.y1 - 0.1:
            hits = [t for t in page["texts"] if t[0] == f"+{v},00"]
            assert len(hits) == 2 and {t[1] < x for t in hits} == {True, False}
            mid = y + (win.y1 - v) * 50
            assert all(0 < t[2] - mid < 1.5 for t in hits)  # the baseline just under the line
    under = [t for t in page["texts"] if t[0] in ("2", "3", "4")]
    assert len(under) == 3 and all(t[2] > y + h for t in under)
    assert "E" not in words(page).split() and "N" not in words(page).split()
    low = replace(WALL, centre=(0, 0))
    text = words(read_pdf(ps.write([low], [view(low, 60)], tmp_path / "b.pdf", 60))[0])
    assert "±0,00" in text and "−1,00" in text and "+1,00" in text


# --------------------------------------------------------------------------------------------- north
def _arrow(page):
    """Tip and tail of the arrow: the outlines below the area."""
    return [p for path in page["paths"] for p in path]


@pytest.mark.parametrize("north", [0.0, 90.0, 215.0])
def test_the_arrow_is_turned(tmp_path, north):
    a = math.radians(-north)
    s = replace(PLAN, north=north, grid=False, centre=(0, 0),
                transform=(math.cos(a), math.sin(a), 0, -math.sin(a), math.cos(a), 0))
    page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
    letter = next(t for t in page["texts"] if t[0] == "N")
    pts = np.array(_arrow(page))
    n_at = np.array([letter[1] + ps.text_width("N", 8, True) / 2, letter[2] - 1.0])
    far = pts[np.argmin(np.hypot(*(pts - n_at).T))]
    back = pts[np.argmax(np.hypot(*(pts - n_at).T))]
    tail = (pts[np.hypot(*(pts - far).T) > 0.8 * np.hypot(*(far - back))]).mean(axis=0)
    d = far - tail
    assert (math.degrees(math.atan2(d[0], -d[1])) - north + 180) % 360 - 180 == pytest.approx(0, abs=1.0)
    assert "N di griglia" in words(page)


def test_no_arrow_without_a_north_nor_on_an_elevation(tmp_path):
    for s in (replace(PLAN, north=None), replace(WALL, north=12.0), replace(PLAN, kind="ortho3d")):
        text = words(read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0])
        assert "N" not in text.split("\n") and "griglia" not in text
    local = replace(PLAN, block=replace(BLOCK, crs=""), north=20.0)
    text = words(read_pdf(ps.write([local], [view(local, 40)], tmp_path / "a.pdf", 40))[0])
    assert "N" in text.split("\n") and "griglia" not in text  # a north, but not that of a grid
    assert " X\n" in text and " E\n" not in text


# --------------------------------------------------------------------------------------------- the kinds
def test_a_perspective_says_so_and_has_no_scale(tmp_path):
    for language, note in (("it", "vista prospettica, non in scala"), ("en", "perspective view, not to scale")):
        s = replace(PLAN, kind="perspective", language=language)
        page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
        text = words(page)
        assert note in " ".join(text.split("\n"))
        assert "1:" not in text and "Scala" not in text and "Scale" not in text
        assert not re.search(r"\d+ (m|cm|km)\b", text) and " E" not in text and "N" not in text.split("\n")
        assert not page["lines"] or not _crosses(page, ps.drawing_area(s))


def test_an_oblique_view_is_to_scale_on_its_plane(tmp_path):
    for language, note in (("it", "in scala sul piano della vista"), ("en", "to scale on the plane of the view")):
        s = replace(PLAN, kind="ortho3d", language=language)
        page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
        text = words(page)
        assert note in text and "1:50" in text and "2 m" in text.split("\n")
        assert " E\n" not in text and not _crosses(page, ps.drawing_area(s))


# ------------------------------------------------------------------------------------- coordinates hidden
@pytest.mark.parametrize("suffix", [".pdf", ".png"])
@pytest.mark.parametrize("sheet", [PLAN, WALL])
def test_hidden_coordinates_are_nowhere(tmp_path, suffix, sheet):
    s = replace(sheet, show_coordinates=False)
    out = ps.write([s], [view(s, 60)], tmp_path / f"a{suffix}", 60)
    data = all_bytes(out)
    for secret in (b"317503", b"464987", b"32633", b"UTM 33N", b"EPSG", b"livello del mare"):
        assert secret not in data
    if suffix == ".pdf":
        texts = words(read_pdf(out)[0])
        assert not any(t in texts for t in ("3175", "46498", "32633", "UTM", "EPSG", "livello", "+11", "+12", "+13"))
        assert _crosses(read_pdf(out)[0], ps.drawing_area(s))  # the crosses stay, without values
        shown = words(read_pdf(ps.write([sheet], [view(sheet, 60)], out, 60))[0])
        assert "UTM" in shown and "livello del mare" in shown


def _spacing(page, area):
    """The centres of the crosses, and the distances of the nearest two along the two directions of the page."""
    pts = np.array(sorted(_crosses(page, area)))
    inner = [p for p in pts if area[0] + 4 < p[0] < area[0] + area[2] - 4 and area[1] + 4 < p[1] < area[1] + area[3] - 4]
    return np.array(inner)


@pytest.mark.parametrize("latitude", [0.0, 41.9, 60.0])
def test_hidden_crosses_do_not_tell_the_latitude(tmp_path, latitude):
    """In degrees the crosses would be nearer along the parallel the farther from the equator."""
    k = 1 / 111320
    s = replace(PLAN, centre=(7.3, 2.1), show_coordinates=False,
                transform=(k / math.cos(math.radians(latitude)), 0, 12.5, 0, k, latitude))
    page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
    x, y, w, h = area = ps.drawing_area(s)
    pts = _spacing(page, area)
    # 2 m at 1:50 on both axes, one at the centre of the window
    off = (pts - [x + w / 2, y + h / 2]) / 40
    assert len(pts) > 20 and np.abs(off - np.round(off)).max() < 0.01
    assert ps.grid_steps(s) == (2.0, 2.0)


def test_hidden_crosses_are_turned_as_the_arrow_and_do_not_move_with_the_coordinates(tmp_path):
    a = math.radians(30)
    feet = 1 / 0.3048
    found = []
    for east in (0.0, 317503.217):
        s = replace(PLAN, centre=(1.234, 5.678), north=-30.0, show_coordinates=False, transform=(
            feet * math.cos(a), feet * math.sin(a), east, -feet * math.sin(a), feet * math.cos(a), 7.7 * east))
        page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
        x, y, w, h = area = ps.drawing_area(s)
        found.append(_crosses(page, area))
    assert found[0] == found[1]
    for d in (0, 1):
        t = a + d * math.pi / 2
        c = (x + w / 2 - 40 * math.sin(t), y + h / 2 - 40 * math.cos(t))
        assert any(math.dist(c, p) < 0.2 for p in found[0])


@pytest.mark.parametrize("crs", ["", BLOCK.crs])
def test_hidden_crosses_follow_any_arrow_drawn(crs):
    """A local frame with a known north too: its axes are not told apart from it."""
    a = math.radians(20)
    turn = (math.cos(a), -math.sin(a), 0, math.sin(a), math.cos(a), 0) if crs else None
    s = replace(PLAN, centre=(1.2, 3.4), north=20.0, show_coordinates=False, transform=turn, block=replace(BLOCK, crs=crs))
    plan = ps.layout(s)
    x, y, w, h = plan.area
    lines = [i for i in plan.items if isinstance(i, ps.Line)
             and math.dist(((i.x1 + i.x2) / 2, (i.y1 + i.y2) / 2), (x + w / 2, y + h / 2)) < 0.01]
    angles = sorted({round(math.degrees(math.atan2(i.x2 - i.x1, i.y1 - i.y2)) % 180, 3) for i in lines})
    assert angles == [20.0, 110.0]
    free = replace(s, north=None, transform=None)  # no arrow: the axes of the frame
    assert ps._grid_affine(free)[:2] == pytest.approx((1, 0))


@pytest.mark.parametrize("language,note", [("it", "altezze relative"), ("en", "relative heights")])
@pytest.mark.parametrize("base", [12.4, 412.4, -3.17])
def test_hidden_heights_are_relative_and_distances_stay(tmp_path, language, note, base):
    s = replace(WALL, show_coordinates=False, centre=(3.1, base), language=language)
    page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
    x, y, w, h = area = ps.drawing_area(s)
    sides = sorted(((t[2], t[0]) for t in page["texts"] if t[1] < x and t[2] < y + h + 1), reverse=True)
    assert [t for _y, t in sides] == ["0", "+1", "+2", "+3", "+4"][:len(sides)] and len(sides) >= 4
    assert sides[0][0] - sides[1][0] == pytest.approx(50, abs=0.05)  # 1 m at 1:20
    crosses = {round(c[1]) for c in _crosses(page, area)}
    assert all(any(abs(v - 0.8 - c) < 1.5 for c in crosses) for v, _t in sides)
    bottom = {t[0]: t[1] + ps.text_width(t[0], ps.VALUE_SIZE) / 2 for t in page["texts"] if y + h < t[2] < y + h + 5}
    win = ps.window(s)
    assert set(bottom) == {"2", "3", "4"}
    assert bottom["3"] == pytest.approx(x + (3 - win.x0) * 50, abs=0.2)
    assert note in words(page) and BLOCK.heights not in words(page)
    # the plate is the same whatever the height
    other = replace(s, centre=(3.1, base + 0.37))
    again = read_pdf(ps.write([other], [view(other, 40)], tmp_path / "b.pdf", 40))[0]
    assert again["texts"] == page["texts"] and again["lines"] == page["lines"]


def test_the_unit_is_said_once(tmp_path):
    for language, note in (("it", "quote e distanze in metri"), ("en", "heights and distances in metres")):
        s = replace(WALL, language=language)
        assert words(read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]).count(note) == 1
        for none in (replace(s, grid=False), replace(PLAN, language=language), replace(s, kind="ortho3d")):
            text = " ".join(t.text for t in ps.layout(none).items if isinstance(t, ps.Text))
            assert note not in text and "relativ" not in text


def test_the_metadata_are_title_and_program(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    pdf = ps.write([PLAN], [view(PLAN, 40)], tmp_path / "a.pdf", 40)
    meta = dict(pypdf.PdfReader(pdf).metadata)
    assert set(meta) <= {"/Title", "/Creator", "/Producer"} and meta["/Title"] == "Saggio 1"
    assert all("pyarchinit-photogrammetry" in meta[k] for k in meta if k != "/Title")
    assert b"PrintScaling /None" in pdf.read_bytes()  # a reader does not shrink it to the margins of the printer
    _rgb, info = rgb_of(ps.write([PLAN], [view(PLAN, 40)], tmp_path / "a.png", 40))
    assert set(info) == {"Title", "Software", "dpi"} and info["Title"] == "Saggio 1"
    for f in ("a.pdf", "a.png"):
        data = all_bytes(tmp_path / f)
        assert str(tmp_path).encode() not in data and b"/Author" not in data


# ---------------------------------------------------------------------------------------- the title block
LOREM = ("Campagna di documentazione delle strutture murarie del settore nord-orientale dell'abitato, con particolare "
         "riguardo alle fasi di abbandono, perché già nell'età del Ferro più città ") * 4


def _logos(sheet):
    return [i for i in ps.layout(sheet).items if isinstance(i, ps.Picture) and i.image is not None]


@pytest.mark.parametrize("paper,landscape", [("A4", False), ("A4", True), ("A3", True), ("A0", False)])
@pytest.mark.parametrize("kind", ["plan", "elevation", "perspective"])
def test_long_texts_stay_in_the_block(tmp_path, paper, landscape, kind):
    logos = []
    for size in ((900, 60), (60, 900), (300, 300)):
        buf = io.BytesIO()
        Image.new("RGB", size, (90, 90, 90)).save(buf, "PNG")
        logos.append(buf.getvalue())
    b = TitleBlock(LOREM, LOREM, LOREM, "W" * 400, LOREM, LOREM, LOREM, tuple(logos))
    s = replace(PLAN, paper=paper, landscape=landscape, kind=kind, block=b)
    x, y, w, h = ps.drawing_area(s)
    W, H = ps.PAPERS[paper][::-1] if landscape else ps.PAPERS[paper]
    assert h > 0.5 * H
    texts = [i for i in ps.layout(s).items if isinstance(i, ps.Text)]
    boxes = []
    for t in texts:
        tw, size = ps.text_width(t.text, t.size, t.bold), t.size * MM
        if t.upright:
            boxes.append((t.x - 0.75 * size, t.y - tw, t.x + 0.2 * size, t.y))
        else:
            boxes.append((t.x, t.y - 0.75 * size, t.x + tw, t.y + 0.2 * size))
    margin = 10 if paper in ("A4", "A3") else 15
    for p in (i for i in ps.layout(s).items if isinstance(i, ps.Picture)):
        boxes.append((p.x, p.y, p.x + p.w, p.y + p.h))
    for i, a in enumerate(boxes):
        assert a[0] >= margin - 0.01 and a[2] <= W - margin + 0.01 and a[3] <= H - margin + 0.01
        for c in boxes[i + 1:]:
            assert min(a[2], c[2]) - max(a[0], c[0]) < 0.05 or min(a[3], c[3]) - max(a[1], c[1]) < 0.05, (a, c)
    assert sum(t.text.endswith("…") for t in texts) >= 4
    assert len(_logos(s)) == 3


def test_the_block_grows_with_its_texts_and_empty_fields_take_no_room():
    areas = [ps.drawing_area(replace(PLAN, paper="A4", landscape=False, block=b))[3]
             for b in (TitleBlock(), BLOCK, replace(BLOCK, title=LOREM[:120]))]
    assert areas[0] > areas[1] > areas[2]
    text = " ".join(t.text for t in ps.layout(replace(PLAN, block=TitleBlock(title="Solo"))).items if isinstance(t, ps.Text))
    assert "Autore" not in text and "Data" not in text and "Sistema" not in text


def test_a_field_is_cut_before_the_layout(monkeypatch):
    seen = []
    real = ps._wrap
    monkeypatch.setattr(ps, "_wrap", lambda text, *a: seen.append(len(text)) or real(text, *a))
    huge = "parola " * 100_000
    ps.drawing_area(replace(PLAN, block=TitleBlock(huge, huge, huge, huge, huge, huge, huge)))
    assert seen and max(seen) <= 1000


def test_logos_keep_their_proportions_and_a_missing_one_is_left_out(tmp_path):
    files = []
    for name, size in (("a", (400, 100)), ("b", (100, 200))):
        files.append(tmp_path / f"{name}.png")
        Image.new("RGBA", size, (0, 0, 0, 0)).save(files[-1])
    (tmp_path / "broken.png").write_bytes(b"not an image")
    s = replace(PLAN, block=replace(BLOCK, logos=(files[0], tmp_path / "gone.png", files[1])))
    pics = _logos(s)
    assert [round(p.w / p.h, 3) for p in pics] == [4, 0.5]
    s2 = replace(s, block=replace(BLOCK, logos=(str(tmp_path / "broken.png"),)))
    assert not _logos(s2)
    page = read_pdf(ps.write([s], [view(s, 40)], tmp_path / "a.pdf", 40))[0]
    assert len(page["images"]) == 3
    assert b"gone.png" not in all_bytes(tmp_path / "a.pdf")


# -------------------------------------------------------------------------------------------- the image of the view
def _embedded(path):
    """The image of the view as it is in the PDF."""
    pypdf = pytest.importorskip("pypdf")
    return max((i.image for i in pypdf.PdfReader(path).pages[0].images), key=lambda i: i.size[0])


def test_the_view_is_lossless_when_it_has_few_colours_and_jpeg_when_it_is_a_photograph(tmp_path):
    w, h = ps.pixels(PLAN, 150)
    assert w * h > ps.SMALL
    flat = np.full((h, w, 3), 255, np.uint8)
    flat[100:200, 300:900] = (10, 120, 200)
    flat[300:301] = (1, 2, 3)
    out = ps.write([PLAN], [[(0, flat)]], tmp_path / "a.pdf", 150)
    assert np.array_equal(np.asarray(_embedded(out).convert("RGB")), flat)
    assert b"/DCTDecode" not in out.read_bytes()
    photo = np.random.default_rng(0).integers(0, 255, (h, w, 3), np.uint8)
    out = ps.write([PLAN], [[(0, photo)]], tmp_path / "b.pdf", 150)
    assert b"/DCTDecode" in out.read_bytes() and _embedded(out).size == (w, h)
    jpeg = next(d for h_, d in _objects(out.read_bytes()).values() if d and b"/DCTDecode" in h_)
    with Image.open(io.BytesIO(jpeg)) as im:  # a colour for every pixel: thin coloured lines stay sharp
        from PIL.JpegImagePlugin import get_sampling

        assert im.size == (w, h) and get_sampling(im) == 0
    small = replace(PLAN, paper="A4")
    w, h = ps.pixels(small, 72)
    out = ps.write([small], [photo[:h, :w]], tmp_path / "c.pdf", 72)
    assert np.array_equal(np.asarray(_embedded(out).convert("RGB")), photo[:h, :w])


def test_the_view_reaches_the_png_pixel_by_pixel(tmp_path):
    s = replace(PLAN, grid=False, paper="A4")
    w, h = ps.pixels(s, 100)
    img = np.random.default_rng(1).integers(0, 255, (h, w, 3), np.uint8)
    rgb, _ = rgb_of(ps.write([s], [[(50, img[50:]), (0, img[:50])]], tmp_path / "a.png", 100))
    x, y, _w, _h = ps.drawing_area(s)
    c, r = round(x / 25.4 * 100), round(y / 25.4 * 100)
    assert np.array_equal(rgb[r + 3:r + h - 3, c + 3:c + w - 3], img[3:-3, 3:-3])


def test_grey_and_transparent_views(tmp_path):
    s = replace(PLAN, grid=False, paper="A4")
    w, h = ps.pixels(s, 50)
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[:, : w // 2] = (200, 10, 10, 255)
    page = np.asarray(ps.render(s, rgba, 50))
    row = page[page.shape[0] // 3]
    assert (row == (200, 10, 10)).all(axis=1).sum() > w // 2 - 5 and (row == 255).all(axis=1).sum() > w // 2 - 5
    assert (np.asarray(ps.render(s, np.full((h, w), 77, np.uint8), 50))[60] == 77).all(axis=1).sum() > w - 8


@pytest.mark.parametrize("mode", ["P", "P transparent", "1", "LA", "CMYK", "I;16", "HSV", "RGB", "L"])
def test_images_of_pillow_of_any_mode(mode):
    s = replace(PLAN, grid=False, paper="A4")
    size = ps.pixels(s, 50)
    colour, expected = (200, 10, 10), (200, 10, 10)
    if mode == "P transparent":
        im = Image.new("P", size, 1)
        im.putpalette([0, 0, 0, 200, 10, 10])
        im.info["transparency"], expected = 1, (255, 255, 255)
    elif mode == "I;16":
        im, expected = Image.fromarray(np.full(size[::-1], 100 * 256 + 7, np.uint16)), (100, 100, 100)
    elif mode in ("1", "LA", "L"):
        im, expected = Image.new(mode, size, {"1": 1, "LA": (90, 255), "L": 90}[mode]), ((255,) * 3 if mode == "1" else (90,) * 3)
    else:
        im = Image.new("RGB", size, colour)
        im = im.quantize(4) if mode == "P" else im.convert(mode)
    for strips in (im, [(0, im)]):
        page = np.asarray(ps.render(s, strips, 50)).astype(int)
        assert np.abs(page[60, 100] - expected).max() <= 3


@pytest.mark.parametrize("wrong", ["wide", "short", "gap", "twice", "outside", "type"])
def test_an_image_of_another_size_is_refused(tmp_path, wrong):
    w, h = ps.pixels(PLAN, 40)
    img = np.zeros((h, w, 3), np.uint8)
    strips = {"wide": [(0, np.zeros((h, w + 1, 3), np.uint8))], "short": [(0, img[:-1])],
              "gap": [(0, img[:50]), (51, img[51:])], "twice": [(0, img), (0, img[:10])],
              "outside": [(1, img)], "type": [(0, img.astype(float))]}[wrong]
    for name in ("a.pdf", "a.png"):
        with pytest.raises(ValueError):
            ps.write([PLAN], [strips], tmp_path / name, 40)
    assert not list(tmp_path.iterdir())


def test_another_number_of_images_is_refused(tmp_path):
    v = view(PLAN, 40)
    for sheets, images, name in (([PLAN], [v, v], "a.pdf"), ([PLAN, PLAN], [v], "a.pdf"), ([], [], "a.pdf"),
                                 ([PLAN, PLAN], [v, v], "a.png"), ([PLAN], [v], "a.gif")):
        with pytest.raises(ValueError):
            ps.write(sheets, images, tmp_path / name, 40)
    assert not list(tmp_path.iterdir())


# -------------------------------------------------------------------------------------------- several pages, writing
def test_every_page_has_its_paper(tmp_path):
    sheets = [PLAN, WALL, replace(PLAN, paper="A0", kind="perspective")]
    made = []

    def images():
        for s in sheets:  # one at a time: the second is made when the first is drawn
            made.append(s.kind)
            yield view(s, 30)

    pages = read_pdf(ps.write(sheets, images(), tmp_path / "a.pdf", 30))
    assert [tuple(round(v) for v in p["size"]) for p in pages] == [(420, 297), (210, 297), (1189, 841)]
    assert made == ["plan", "elevation", "perspective"]
    assert ["Scala 1:50" in words(p) for p in pages] == [True, False, False]


@pytest.mark.parametrize("name", ["a.pdf", "a.png"])
def test_cancel_and_errors_leave_no_file(tmp_path, name):
    out = tmp_path / name
    strips = view(PLAN, 60, rows=50)
    for before in (None, b"the one of yesterday"):
        if before:
            out.write_bytes(before)
        # cancelled at every step in turn, until a writing gets to its end
        for stop in range(1000):
            calls, p = [], Progress()

            def count(_f, _m):
                calls.append(1)
                if len(calls) > stop:
                    p.cancel()

            p.callback = count
            try:
                ps.write([PLAN], [strips], out, 60, p)
            except Cancelled:
                assert [q.name for q in tmp_path.iterdir()] == ([name] if before else [])
                assert not before or out.read_bytes() == before
            else:
                break
        assert stop > 5 and out.stat().st_size > 1000
        out.unlink()


@pytest.mark.parametrize("name", ["a.pdf", "a.png"])
def test_a_disk_that_fills(tmp_path, monkeypatch, name):
    out = tmp_path / name
    out.write_bytes(b"old")
    real = ps.os.replace

    def full(*_a):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ps.os, "replace", full)
    with pytest.raises(OSError):
        ps.write([PLAN], [view(PLAN, 40)], out, 40)
    monkeypatch.setattr(ps.os, "replace", real)
    assert [p.name for p in tmp_path.iterdir()] == [name] and out.read_bytes() == b"old"


@pytest.mark.parametrize("name", ["file/a.pdf", "dir.pdf", "n" * 300 + ".pdf", "shut/a.png"])
def test_an_impossible_target_is_refused_before_any_view(tmp_path, name):
    (tmp_path / "file").write_bytes(b"x")
    (tmp_path / "dir.pdf").mkdir()
    shut = tmp_path / "shut"
    shut.mkdir()
    if name.startswith("shut"):
        shut.chmod(0o500)
        if os.access(shut, os.W_OK):
            pytest.skip("this user writes everywhere")
    rendered = []

    def images():
        rendered.append(1)
        yield view(PLAN, 30)

    try:
        with pytest.raises(OSError):
            ps.write([PLAN], images(), tmp_path / name, 30)
    finally:
        shut.chmod(0o700)
    assert not rendered
    assert sorted(p.name for p in tmp_path.rglob("*")) == ["dir.pdf", "file", "shut"]


def test_a_failed_writing_removes_the_folders_it_made(tmp_path):
    (tmp_path / "there").mkdir()
    for folder in ("there/new/deeper", "there", "new"):
        with pytest.raises(ValueError):
            ps.write([PLAN], [[(0, np.zeros((3, 3, 3), np.uint8))]], tmp_path / folder / "a.pdf", 30)
        assert [p.name for p in tmp_path.rglob("*")] == ["there"]

    def other():  # somebody else puts a file there meanwhile
        (tmp_path / "new" / "mine.txt").write_text("x")
        yield (0, np.zeros((3, 3, 3), np.uint8))

    with pytest.raises(ValueError):
        ps.write([PLAN], [other()], tmp_path / "new" / "deeper" / "a.pdf", 30)
    assert sorted(p.name for p in tmp_path.rglob("*")) == ["mine.txt", "new", "there"]
    assert ps.write([PLAN], [view(PLAN, 30)], tmp_path / "x" / "y" / "a.pdf", 30).exists()


@pytest.mark.parametrize("folder", ["Z:\\tavole\\nuove", "Z:\\", "\\\\server\\share\\tavole"])
def test_a_drive_that_is_not_there(folder):
    """The folder above the root of a drive is the root itself."""
    from pathlib import PureWindowsPath

    asked = []

    class Gone(PureWindowsPath):
        def exists(self):
            asked.append(self)
            assert len(asked) < 20, "it never ends"
            return False

        def mkdir(self):
            raise FileNotFoundError(2, "no such drive", str(self))

    made = []
    with pytest.raises(FileNotFoundError):
        ps._make_folder(Gone(folder), made)
    assert not made


def test_a_symbolic_link_is_written_through(tmp_path):
    real = tmp_path / "far" / "real.pdf"
    real.parent.mkdir()
    real.write_bytes(b"old")
    link = tmp_path / "a.pdf"
    try:
        link.symlink_to(real)
    except OSError:
        pytest.skip("no symbolic links here")
    assert ps.write([PLAN], [view(PLAN, 30)], link, 30) == link
    assert link.is_symlink() and real.read_bytes()[:4] == b"%PDF"
    assert sorted(p.name for p in tmp_path.rglob("*")) == ["a.pdf", "far", "real.pdf"]


def test_the_strips_are_closed_when_the_writing_stops(tmp_path):
    """Who renders the strips puts the view back at the end of its generator."""
    closed = []

    def strips(bad):
        try:
            for i, s in enumerate(view(PLAN, 40, rows=50)):
                if bad and i == 2:
                    yield (0, s[1])
                yield s
        finally:
            closed.append(bad)

    with pytest.raises(ValueError) as keep:  # noqa: F841 - the traceback holds the frames alive
        ps.write([PLAN], [strips(True)], tmp_path / "a.pdf", 40)
    assert closed == [True]


def test_the_arrays_are_not_changed_and_progress_goes_up(tmp_path):
    strips = view(PLAN, 40)
    copies = [a.copy() for _t, a in strips]
    seen = []
    ps.write([PLAN], [strips], tmp_path / "a.pdf", 40, lambda f, m: seen.append(f))
    assert seen == sorted(seen) and seen[-1] == 1.0
    assert all(np.array_equal(a, b) for (_t, a), b in zip(strips, copies))


# ---------------------------------------------------------------------------------------------------- the legend
RAMP = ps.Legend(name=("Quota", "Elevation"), unit="m", colours=tuple("#%02x%02x%02x" % (i * 2, 100, 255 - i * 2) for i in range(96)),
                 low=2481.37, high=2489.12, heights=True)
ZONES = ps.Legend(name="Zone «NDVI»", colours=("#d6604d", "#f7cb78", "#b2df8a"), labels=("Zona 1: 0,1 - 0,3", "Zona 2: 0,3 - 0,5", "Zona 3"))


def _block_boxes(s):
    """The boxes of the texts of the title block."""
    _x, y, _w, h = ps.drawing_area(s)
    return [(t.x, t.y - 0.73 * t.size * MM, t.x + ps.text_width(t.text, t.size, t.bold), t.y + 0.1 * t.size * MM, t.text)
            for t in ps.layout(s).items if isinstance(t, ps.Text) and t.y > y + h + 5.5]


@pytest.mark.parametrize("paper, landscape", [("A4", False), ("A4", True), ("A3", True), ("A1", True)])
@pytest.mark.parametrize("language, name, text", [("it", "Quota (m)", "2482"), ("en", "Elevation (m)", "2482")])
def test_the_bar_of_a_legend(tmp_path, paper, landscape, language, name, text):
    s = replace(PLAN, paper=paper, landscape=landscape, language=language, legend=RAMP)
    page = read_pdf(ps.write([s], [view(s, 30)], tmp_path / "a.pdf", 30))[0]
    shown = [t[0] for t in page["texts"]]
    assert name in shown
    ticks = {t[0] for t in page["texts"] if re.fullmatch(r"248\d", t[0])}
    assert text in ticks and 3 <= len(ticks) <= 5
    items = ps.layout(s).items
    bars = [i for i in items if isinstance(i, ps.Rect) and i.fill and i.stroke is None]
    assert [("#%02x%02x%02x" % i.fill) for i in bars] == list(RAMP.colours)
    x0, x1 = bars[0].x, bars[0].x + bars[0].w
    assert all(abs(i.x + i.w - x1) < 1e-6 for i in bars)  # each under the next: no hairline between them
    for value in ticks:  # centred under its place on the bar
        t = next(i for i in items if isinstance(i, ps.Text) and i.text == value)
        mark = x0 + (float(value) - RAMP.low) / (RAMP.high - RAMP.low) * (x1 - x0)
        assert abs(t.x + ps.text_width(t.text, t.size) / 2 - mark) < 0.05
        assert any(isinstance(i, ps.Line) and abs(i.x1 - mark) < 0.01 and i.y1 > bars[0].y for i in items)
    boxes = _block_boxes(s)
    for i, a in enumerate(boxes):
        assert a[2] <= ps.page_size(s)[0] - ps._margin(s) and a[3] <= ps.page_size(s)[1] - ps._margin(s)
        for b in boxes[i + 1:]:
            assert min(a[2], b[2]) - max(a[0], b[0]) < 0.05 or min(a[3], b[3]) - max(a[1], b[1]) < 0.05, (a, b)
    off = replace(s, show_legend=False)
    assert ps.layout(off) == ps.layout(replace(s, legend=None))


@pytest.mark.parametrize("lo, hi", [(0, 10), (-0.27, 0.27), (0.2, 0.203), (-1e-3, 1e-3), (100, 100), (12.5, 998), (2481.37, 2489.12), (-90, 1e6)])
def test_round_values_of_a_legend(lo, hi):
    s = replace(PLAN, legend=replace(RAMP, low=lo, high=hi, heights=False, name="q"))
    items = ps.layout(s).items
    bars = [i for i in items if isinstance(i, ps.Rect) and i.fill and i.stroke is None]
    ticks = [i for i in items if isinstance(i, ps.Line) and bars and abs(i.y1 - bars[0].y - bars[0].h) < 1e-6]
    assert 3 <= len(ticks) <= 5 if hi > lo else len(ticks) == 1


def test_the_legend_on_the_png(tmp_path):
    s = replace(PLAN, paper="A4", legend=RAMP)
    rgb, _info = rgb_of(ps.write([s], [view(s, 200)], tmp_path / "a.png", 200))
    bars = [i for i in ps.layout(s).items if isinstance(i, ps.Rect) and i.fill and i.stroke is None]
    f = 200 / 25.4
    row = rgb[round((bars[0].y + bars[0].h / 2) * f)]
    for i, j in zip(bars[2:-2:9], bars[3:-1:9]):
        assert np.abs(row[int((i.x + j.x) / 2 * f)].astype(int) - i.fill).max() <= 4


def test_hidden_heights_start_at_the_low_end_of_the_legend(tmp_path):
    s = replace(PLAN, legend=RAMP, show_coordinates=False)
    page = read_pdf(ps.write([s], [view(s, 30)], tmp_path / "a.pdf", 30))[0]
    assert "248" not in words(page)
    shown = [t[0] for t in page["texts"]]
    assert "Quota dal limite inferiore (m)" in shown
    assert [t for t in shown if re.fullmatch(r"0|\+\d", t)][:3] == ["0", "+2", "+4"]
    again = ps.layout(replace(s, legend=replace(RAMP, low=RAMP.low + 0.4, high=RAMP.high + 0.4)))
    assert again.items == ps.layout(s).items
    other = replace(s, legend=replace(RAMP, heights=False, low=0.0, high=30.0, name="Pendenza", unit="°"))
    assert "Pendenza (°)" in [i.text for i in ps.layout(other).items if isinstance(i, ps.Text)]


def test_hidden_values_that_may_be_heights_start_at_the_low_end():
    s = replace(PLAN, show_coordinates=False,
                legend=replace(RAMP, heights=False, maybe_heights=True, name=("Calcolatore", "Calculator"), unit=""))
    for language, name in (("it", "Calcolatore, dal limite inferiore"), ("en", "Calculator, from the lower limit")):
        texts = [i.text for i in ps.layout(replace(s, language=language)).items if isinstance(i, ps.Text)]
        assert name in texts and "+2" in texts and not any(t.startswith("248") for t in texts)
    texts = [i.text for i in ps.layout(replace(s, show_coordinates=True)).items if isinstance(i, ps.Text)]
    assert "Calcolatore" in texts and "2482" in texts


def test_a_view_of_unknown_scale_says_so(tmp_path):
    for language, note in (("it", "vista non in scala"), ("en", "view not to scale")):
        s = replace(PLAN, kind="ortho3d", scale=None, north=None, language=language)
        page = read_pdf(ps.write([s], [view(s, 30)], tmp_path / "a.pdf", 30))[0]
        assert note in words(page) and "1:" not in words(page)
        assert not any("in scala sul piano" in t[0] or "to scale on" in t[0] for t in page["texts"])
    with pytest.raises(ValueError, match="window"):
        ps.window(s)
    for kind in ("plan", "elevation"):
        with pytest.raises(ValueError, match="scale"):
            ps.layout(replace(s, kind=kind))


@pytest.mark.parametrize("paper, landscape", [("A4", False), ("A4", True), ("A0", True)])
def test_the_patches_of_a_legend(paper, landscape):
    s = replace(PLAN, paper=paper, landscape=landscape, legend=ZONES)
    items = ps.layout(s).items
    texts = [i.text for i in items if isinstance(i, ps.Text)]
    assert all(t in texts for t in (*ZONES.labels, ZONES.name))
    fills = ["#%02x%02x%02x" % i.fill for i in items if isinstance(i, ps.Rect) and i.fill]
    assert all(c in fills for c in ZONES.colours)
    many = replace(s, legend=replace(ZONES, colours=("#d6604d",) * 90, labels=tuple(f"Zona {i} di un nome lungo" for i in range(90))))
    items = ps.layout(many).items
    texts = [i.text for i in items if isinstance(i, ps.Text)]
    assert "…" in texts and "Zona 0 di un nome lungo" in texts and 4 <= sum(t.startswith("Zona") for t in texts) < 90
    boxes = _block_boxes(many)
    for i, a in enumerate(boxes):
        assert a[2] <= ps.page_size(s)[0] - ps._margin(s) and a[3] <= ps.page_size(s)[1] - ps._margin(s)
        for b in boxes[i + 1:]:
            assert min(a[2], b[2]) - max(a[0], b[0]) < 0.05 or min(a[3], b[3]) - max(a[1], b[1]) < 0.05, (a, b)
    assert ps.drawing_area(many)[3] > 0.5 * ps.page_size(many)[1]


def test_a_legend_saved_as_plain_data():
    from dataclasses import asdict

    for lg in (RAMP, ZONES):
        s = replace(PLAN, legend=lg)
        d = json.loads(json.dumps(asdict(s)))
        back = Sheet(**{**d, "block": TitleBlock(**d["block"])})
        assert back.legend == lg and ps.layout(back).items == ps.layout(s).items


@pytest.mark.parametrize("bad", [dict(colours=()), dict(low=float("nan")), dict(colours=("red",)), dict(high=0.0), dict(labels=("a",))])
def test_a_legend_that_says_nothing_is_refused(bad):
    with pytest.raises(ValueError):
        ps.layout(replace(PLAN, legend=replace(RAMP, **bad)))
