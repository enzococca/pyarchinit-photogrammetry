"""The legend of the drawings made from the 2D view (gui.drawn_things): what is in the frame, with the styles it is drawn with."""
from __future__ import annotations

import json
from dataclasses import asdict, replace

import numpy as np
import pytest

pytest.importorskip("PySide6")

from test_view_prints import UTM, X0, Y0, _at, _grey, _image, _sheet, _write, make_view, qapp  # noqa: E402, F401

from pyarchinit_photogrammetry.io import drawing_legend as dl  # noqa: E402
from pyarchinit_photogrammetry.io import print_sheet as ps  # noqa: E402

UNITS = "Unita' stratigrafiche"


@pytest.fixture
def view(make_view, tmp_path):  # noqa: F811 - the fixture of the other module
    from rasterio.transform import from_origin

    return make_view(_write(tmp_path / "o.tif", _grey(400, 300), from_origin(X0, Y0, 0.02, 0.02)))  # 8 x 6 m


def _box(x, y, w=0.5, h=0.5):
    return [(X0 + x, Y0 - y), (X0 + x + w, Y0 - y), (X0 + x + w, Y0 - y - h), (X0 + x, Y0 - y - h)]


def _unit(v, i, us, x, y, tipo="US", area="1", colour="#e6194b", **kw):
    v.add_polygon(_box(x, y), f"{tipo} {us}", colour, layer=UNITS,
                  attrs={"us_s": str(us), "unita_tipo_s": tipo, "area_s": area, "_unit": i, "disegnatore": "Maria Rossi", **kw})


def _legend(v, scale=100, centre=None, definitions=None, names=None, without=(), elevation=None, **kw):
    from pyarchinit_photogrammetry.gui import drawn_things as dt
    from pyarchinit_photogrammetry.gui import view_prints as vp

    s = vp.shown(v, UTM, elevation)
    if centre is not None:
        s = s.at(centre)
    sheet = ps.Sheet(paper="A4", landscape=True, scale=scale, language="it", **{**s.sheet_fields(), **kw})
    return dt.with_legend(sheet, dt.DrawnThings(v, definitions, names), s, without=without)


def _entries(sheet, key=None, language=0):
    if sheet.drawings is None:
        return []
    return [e.text[language] if isinstance(e.text, tuple) else e.text for g in sheet.drawings.groups if key in (None, g.key)
            for e in g.entries]


def test_units_by_type_with_number_and_definition(view):
    _unit(view, 0, 12, 1, 1)
    _unit(view, 1, 2, 2, 1, colour="#3cb44b")
    _unit(view, 2, 31, 3, 1, "USM", colour="#4363d8")
    _unit(view, 0, 12, 1, 3)  # another part of the first
    s = _legend(view, definitions={("US", "1", "12"): "strato di crollo", ("USM", "1", "31"): "muro"})
    groups = s.drawings.groups
    assert [g.title[1] for g in groups] == ["Stratigraphic units (US)", "Masonry units (USM)"]
    assert _entries(s) == ["US 2", "US 12 – strato di crollo", "USM 31 – muro"]
    assert groups[0].entries[1].signs == (dl.Sign("area", "#e6194b", 0.529, (), "#fad2dc"),)
    assert "Rossi" not in json.dumps(asdict(s))  # nobody's name


def test_the_same_number_in_two_areas_says_the_area(view):
    _unit(view, 0, 5, 1, 1, area="1")
    _unit(view, 1, 5, 2, 1, area="2")
    assert _entries(_legend(view)) == ["US 5 (area 1)", "US 5 (area 2)"]


def test_only_what_is_in_the_frame(view):
    _unit(view, 0, 1, 0.2, 0.2)
    _unit(view, 1, 2, 7, 5)
    view.add_line([(X0 + 0.1, Y0 - 5), (X0 + 7.9, Y0 - 0.1)], layer="Diagonale")  # its box is everywhere, the line is not
    view.add_polygon(_box(0.05, 0.05, 7.9, 5.9), "", "#101010", 0, layer="Contorno vuoto")
    view.add_polygon(_box(0.01, 0.01, 7.95, 5.95), "", "#101010", 40, layer="Campitura")
    view.add_point(X0 + 0.45, Y0 - 0.45, layer="Reperti")
    view.add_segments([[(X0 + 7, Y0 - 5), (X0 + 7.5, Y0 - 5.5)]], layer="TIN")
    view.add_dots([(X0 + 7, Y0 - 5)], layer="Bordo")
    assert len(_entries(_legend(view, 100))) == 8
    corner = _legend(view, 2, (X0 + 0.45, Y0 - 0.45))  # 0.5 x 0.3 m
    assert _entries(corner) == ["US 1", "Campitura", "Reperti"]
    far = _legend(view, 2, (X0 + 4.0, Y0 - 0.6))
    assert _entries(far) == ["Campitura"]
    assert _legend(view, 2, (X0 + 100, Y0 + 100)).drawings is None


def test_a_mark_half_in_the_frame_is_there(view):
    view.add_point(X0 + 4, Y0 - 3, layer="Reperti")
    s = _legend(view, 10, (X0 + 4, Y0 - 3))
    w = ps.window(s)
    half = (w.x1 - w.x0) / 2
    for shift, there in ((half + 0.01, True), (half + 0.02, False)):  # 1.32 mm of radius and the pen at 1:10
        assert bool(_entries(_legend(view, 10, (X0 + 4 + shift, Y0 - 3)))) is there


def test_hidden_layers_and_notices_are_not_there(view):
    from pyarchinit_photogrammetry.gui.image_views import NOT_PRINTED

    view.add_line([(X0 + 1, Y0 - 1), (X0 + 2, Y0 - 1)], layer="Sezioni")
    view.add_line([(X0 + 1, Y0 - 2), (X0 + 2, Y0 - 2)], layer="Avviso").setData(NOT_PRINTED, True)
    view.add_line([(X0 + 1, Y0 - 3), (X0 + 2, Y0 - 3)], layer="Trasparente").setOpacity(0.0)
    assert _entries(_legend(view)) == ["Sezioni"] and _entries(_legend(view), language=1) == ["Sections"]
    view.set_layer_visible("Sezioni", False)
    assert _legend(view).drawings is None


def test_lines_and_points_with_their_own_stroke(view):
    for y, colour, width in ((1, "#202020", 1.0), (1.5, "#202020", 1.0), (2, "#ffffff", 1.6)):
        view.add_line([(X0 + 1, Y0 - y), (X0 + 5, Y0 - y)], colour, layer="Curve di livello (0.5 m)", width=width, attrs={"quota": y})
    view.add_line([(X0 + 1, Y0 - 3), (X0 + 2, Y0 - 3), (X0 + 2, Y0 - 4), (X0 + 1, Y0 - 3)], "#202020", layer="Curve di livello (0.5 m)",
                  width=1.0)  # a closed contour line is a line
    view.add_line([(X0 + 1, Y0 - 5), (X0 + 5, Y0 - 5)], "#2ca02c", layer="Linee di rottura", dash=True, width=2.0,
                  attrs={"kind": "soft", "_legend": ("Linea morbida", "Soft line")})
    for x, colour, kind in ((1, "#ff0000", "ceramica"), (2, "#0000ff", "metallo"), (3, "#0000ff", "metallo")):
        view.add_point(X0 + x, Y0 - 5.5, colour, layer="Reperti", attrs={"tipo": kind, "schedatore": "Maria Rossi"})
    s = _legend(view)
    lines, points = s.drawings.groups
    assert [e.text[1] for e in lines.entries] == ["Contours (0.5 m)", "Soft line"]
    assert [(g.kind, g.stroke, g.width) for g in lines.entries[0].signs] == [("line", "#202020", 0.265), ("line", "#ffffff", 0.423)]
    assert lines.entries[1].signs[0].dash == pytest.approx((4 * 0.529, 2 * 0.529), abs=0.002)
    assert [e.text[0] for e in points.entries] == ["Reperti: ceramica", "Reperti: metallo"]
    assert points.entries[0].signs == (dl.Sign("point", "#ffffff", 0.265, (), "#ff0000", size=2.646),)


def test_the_names_a_plugin_gives(view):
    view.add_polygon(_box(1, 1), layer="Umidità", attrs={"code": "A1"})
    view.add_line([(X0 + 1, Y0 - 3), (X0 + 2, Y0 - 3)], layer="Tracciati")
    s = _legend(view, names={"Tracciati": ("Tracciati", "Paths")})
    assert _entries(s) == ["Umidità: A1", "Tracciati"] and _entries(s, language=1) == ["Umidità: A1", "Paths"]


def test_the_groups_not_wanted(view):
    _unit(view, 0, 1, 1, 1)
    view.add_point(X0 + 4, Y0 - 3, layer="Reperti")
    assert _entries(_legend(view, without=("units",))) == ["Reperti"]
    assert _legend(view, without=("units", "points")).drawings is None


def test_heights_in_the_name_of_a_layer_are_hidden_with_the_coordinates(view):
    view.add_line([(X0 + 1, Y0 - 3), (X0 + 2, Y0 - 3)], layer="Pianta a quota 102.35 m")
    assert _entries(_legend(view)) == ["Pianta a quota 102.35 m"]
    assert _entries(_legend(view, show_coordinates=False)) == ["Pianta a quota"]


def test_the_states_of_a_restoration(view):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QBrush, QColor
    from PySide6.QtWidgets import QGraphicsPathItem

    def dashed(item):
        pen = item.pen()
        pen.setStyle(Qt.PenStyle.DashLine)
        item.setPen(pen)

    dashed(view.add_polygon(_box(1, 1), "", "#7b3fa0", 0, layer="Ipotesi", attrs={"_state": "hypothesis"}))
    view.add_polygon(_box(2, 1), "", "#ff00ff", 89, layer="Perso", attrs={"fid": "a", "code": "LOSS.MATERIAL"})
    done = view.add_polygon(_box(3, 1), "", "#007a87", 89, layer="Interventi", attrs={"fid": "b", "code": "INT.REINTEGRATION"})
    child = QGraphicsPathItem(done.path(), done)  # as the plugin hatches it
    child.setPen(QPen_none())
    child.setBrush(QBrush(QColor("#007a87"), Qt.BrushStyle.VerPattern))
    dashed(view.add_polygon(_box(4, 1), "", "#007a87", 89, layer="Interventi", attrs={"fid": "c", "code": "INT.REINTEGRATION"}))
    view.add_polygon(_box(5, 1), "", "#5b3a1e", 0, layer="Pietre", attrs={"_state": "original", "_legend": ("Originale (pietre)",
                                                                                                        "Original (stones)")})
    s = _legend(view, elevation={"id": "e", "v_is_height": True})
    assert s.kind == "elevation"
    assert _entries(s, "states") == ["Originale (pietre)", "Restaurato", "Perso", "Ipotesi"]
    assert _entries(s, "areas") == ["Reintegrazione da eseguire"]
    original, restored, _lost, hypothesis = (e.signs[0] for e in s.drawings.groups[0].entries)
    assert (restored.hatch, restored.ink) == ("|", "#007a87") and restored.fill
    assert hypothesis.dash and not hypothesis.fill and hypothesis.kind == "area" and not original.dash


def QPen_none():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPen

    return QPen(Qt.PenStyle.NoPen)


@pytest.mark.parametrize("scale", range(60, 141, 5))
def test_the_room_and_the_entries_agree_at_any_scale(view, scale):
    """The legend takes room from the view: what it says is what is left in the frame, also where the two chase each other."""
    from pyarchinit_photogrammetry.gui import drawn_things as dt
    from pyarchinit_photogrammetry.gui import view_prints as vp

    for i in range(60):
        _unit(view, i, i + 1, 0.1 + (i % 10) * 0.75, 0.1 + (i // 10) * 0.95)
    s = _legend(view, scale / 2, (X0 + 4, Y0 - 3))
    things = dt.DrawnThings(view)
    inside = things.groups(*dt._window(s, vp.shown(view, UTM)))
    assert [e.text[0] for g in inside for e in g.entries] == _entries(s)
    assert len({e for e in _entries(s)}) == len(_entries(s))


def test_the_signs_are_those_of_the_print(view):
    """A sign and the same thing on the view, both on white: same colours, width, dash and hatch."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QBrush, QColor

    view.set_raster_visible(False)
    area = view.add_polygon(_box(1, 1, 2, 2), "", "#007a87", 89, layer="Campitura")
    area.setPen(QPen_none())
    hatched = view.add_polygon(_box(4, 1, 2, 2), "", "#007a87", layer="Retino")
    hatched.setPen(QPen_none())
    hatched.setBrush(QBrush(QColor("#007a87"), Qt.BrushStyle.VerPattern))
    view.add_line([(X0 + 1, Y0 - 4), (X0 + 7, Y0 - 4)], "#d62728", layer="Tratteggio", dash=True, width=3.0)
    s = _legend(view, 50, (X0 + 4, Y0 - 3))
    signs = {e.text[0]: e.signs[0] for g in s.drawings.groups for e in g.entries}
    for dpi in (150, 300):
        img, mm = _image(view, s, dpi, crs=UTM), dpi / 25.4

        def pixel(x, y):
            c, r = _at(s, dpi, X0 + x, Y0 - y)
            return int(c), int(r)

        c, r = pixel(2, 2)
        assert np.abs(img[r, c].astype(int) - ps._rgb(signs["Campitura"].fill)).max() <= 2
        (a, r), (b, _r) = pixel(4.1, 2), pixel(5.9, 2)
        ink = img[r, a:b].min(1) < 128
        starts = np.flatnonzero(np.diff(ink.astype(int)) == 1)
        assert np.diff(starts).mean() / mm == pytest.approx(dl.HATCH_MM, rel=0.02)  # at any resolution
        (a, r), (b, _r) = pixel(1.5, 4), pixel(6.5, 4)
        ink = img[r, a:b, 1] < 128
        starts = np.flatnonzero(np.diff(ink.astype(int)) == 1)
        assert np.diff(starts).mean() / mm == pytest.approx(sum(signs["Tratteggio"].dash), rel=0.02)
        tall = (img[r - int(3 * mm):r + int(3 * mm), a + starts[0] + 2 + int(mm), 1] < 128).sum() / mm
        assert tall == pytest.approx(signs["Tratteggio"].width, abs=1.5 / mm)


def test_a_hatch_has_no_seams(view):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QBrush, QColor

    for i, style in enumerate(("DiagCrossPattern", "CrossPattern", "BDiagPattern", "FDiagPattern")):
        item = view.add_polygon(_box(0.5 + 1.8 * i, 1, 1.5, 4), "", "#007a87", layer=style)
        item.setBrush(QBrush(QColor("#007a87"), getattr(Qt.BrushStyle, style)))
    s = _sheet(view, 50)
    assert np.abs(_image(view, s, 150, strip=37).astype(int) - _image(view, s, 150, strip=5000)).max() <= 8


@pytest.mark.parametrize("state", [["lost"], {"it": "perso"}, 3, None, "unknown"])
def test_a_state_that_is_none_is_not_one(view, state):
    view.add_polygon(_box(1, 1), layer="Di un plugin", attrs={"_state": state})
    assert _entries(_legend(view)) == ["Di un plugin"]


def test_a_unit_without_a_type_has_a_title(view):
    _unit(view, 0, 7, 1, 1, tipo="")
    s = _legend(view)
    assert s.drawings.groups[0].title == ("Unità stratigrafiche", "Stratigraphic units") and _entries(s) == ["7"]


def test_the_legend_names_only_the_frame_also_when_fewer_entries_take_more_room():
    """A view that shows less may have a higher legend (longer texts, fewer columns): the room grows until the two agree."""
    from pyarchinit_photogrammetry.gui import drawn_things as dt

    sheet = ps.Sheet(kind="plan", paper="A3", landscape=False, scale=20, centre=(0.0, 0.0), language="it")

    def made(key, n, text):
        sign = dl.Sign("area", "#e6194b", 0.5, (), "#fad2dc")
        return (dl.Group("areas", "Aree", tuple(dl.Entry(f"{key}{i} {text}", (sign,)) for i in range(n))),)

    short, long = made("a", 40, "x"), made("b", 36, "un testo molto piu' lungo degli altri, e di parecchio")
    other = made("c", 35, "un testo molto piu' lungo degli altri, e di parecchio")
    heights = [ps.drawings_height(replace(sheet, drawings=dl.Drawings("", g))) for g in (short, long, other)]
    assert heights[0] < heights[1] >= heights[2]
    full = ps.drawing_area(sheet)[3]

    class Things:
        def groups(self, win, mm, _heights):
            taken = full - (win.y1 - win.y0) / mm
            if taken < heights[0] - 0.01:
                return short
            return long if taken < heights[1] - 0.01 else short if taken > heights[1] + 0.01 else other

    things = Things()
    found = dt.with_legend(sheet, things, None, "")
    assert found.drawings.groups == things.groups(*dt._window(found, None), True)
