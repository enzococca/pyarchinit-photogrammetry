"""The legend of the drawings on a plate (io.drawing_legend, io.print_sheet): its room, its signs, what is left out."""
from __future__ import annotations

import json
from dataclasses import asdict, replace

import numpy as np
import pytest

from pyarchinit_photogrammetry.io import drawing_legend as dl
from pyarchinit_photogrammetry.io import print_sheet as ps

RED = dl.Sign("area", "#e6194b", 0.529, (), "#fad1da")
DASHED = dl.Sign("line", "#2ca02c", 0.529, (2.1, 1.05))
DOT = dl.Sign("point", "#ffffff", 0.265, (), "#00e5ff", size=2.646)
HATCHED = dl.Sign("area", "#007a87", 0.529, (), "#a6d3d8", "/", "#007a87")
FEW = dl.Drawings(dl.TITLE, (
    dl.Group("units", ("Unità stratigrafiche (US)", "Stratigraphic units (US)"),
             (dl.Entry("US 12 – crollo", (RED,)), dl.Entry("US 14", (HATCHED,)))),
    dl.Group("lines", ("Linee", "Lines"), (dl.Entry(("Sezioni", "Sections"), (DASHED,)),)),
    dl.Group("points", ("Punti", "Points"), (dl.Entry("Marker", (DOT,)),))))


def _sheet(drawings=FEW, **kw):
    return ps.Sheet(**{"kind": "plan", "paper": "A4", "scale": 50, "centre": (5.0, 5.0), "north": 0.0, "language": "it",
                       "block": ps.TitleBlock("Saggio 1", "", "", "Ente", "2026", "UTM 33N"), "drawings": drawings, **kw})


def _many(units=80, text="US {} – strato di crollo con frammenti"):
    entries = tuple(dl.Entry(text.format(i), (RED,)) for i in range(1, units + 1))
    return replace(FEW, groups=(replace(FEW.groups[0], entries=entries), *FEW.groups[1:]))


def _texts(sheet):
    return [i.text for i in ps.layout(sheet).items if isinstance(i, ps.Text)]


def _band(sheet):
    """The items in the band of the legend, and its box."""
    box = [i for i in ps.layout(sheet).items if isinstance(i, ps.Rect) and i.width == ps.FRAME and not i.view][1]
    items, _out = ps._drawings(sheet, ps.Words(sheet.language))[1:]
    return items, box


def test_without_drawings_the_page_is_the_one_of_before():
    plain = _sheet(None)
    for other in (_sheet(FEW, show_drawings=False), _sheet(replace(FEW, groups=()))):
        assert ps.layout(other).items == ps.layout(plain).items
        assert ps.drawing_area(other) == ps.drawing_area(plain)
    assert ps.drawings_height(plain) == 0 and ps.drawings_left_out(plain) == 0


def test_the_legend_is_a_band_over_the_title_block():
    plain, s = _sheet(None), _sheet()
    h = ps.drawings_height(s)
    assert h > 5
    a, b = ps.drawing_area(plain), ps.drawing_area(s)
    assert b[:3] == a[:3] and b[3] == pytest.approx(a[3] - h)
    items, box = _band(s)
    assert box.h == pytest.approx(h) and items
    assert {"US 12 – crollo", "US 14", "Sezioni", "Marker", "Linee", "Legenda dei disegni"} <= set(_texts(s))
    english = _texts(replace(s, language="en"))
    assert "Sections" in english and "Legend of the drawings" in english and "Sezioni" not in english


def test_the_title_is_that_of_the_user():
    assert "I miei disegni" in _texts(_sheet(replace(FEW, title="I miei disegni")))
    untitled = _sheet(replace(FEW, title=""))
    assert ps.drawings_height(untitled) < ps.drawings_height(_sheet())


@pytest.mark.parametrize("paper", list(ps.PAPERS))
@pytest.mark.parametrize("landscape", [True, False])
@pytest.mark.parametrize("units", [1, 7, 80, 900])
def test_the_entries_stay_in_the_band_and_the_rest_is_counted(paper, landscape, units):
    s = _sheet(_many(units), paper=paper, landscape=landscape)
    height, items, out = ps._drawings(s, ps.Words("it"))
    (W, H), m, k = ps.page_size(s), ps._margin(s), ps._k(s)
    assert height <= ps.DRAWINGS_PART * (H - 2 * m) + 1e-6
    texts = [i for i in items if isinstance(i, ps.Text)]
    for i in texts:
        assert i.size >= ps.VALUE_SIZE * k - 1e-9  # never smaller than the values of the frame
        assert 0 <= i.x and i.x + ps.text_width(i.text, i.size, i.bold) <= W - 2 * m and 0 < i.y < height
    boxes = sorted((round(i.y, 3), i.x, i.x + ps.text_width(i.text, i.size, i.bold)) for i in texts)
    assert all(b[1] >= a[2] for a, b in zip(boxes, boxes[1:]) if a[0] == b[0])  # no text over the next
    shown = sum(t.text.startswith("US ") for t in texts)
    said = [t.text for t in texts if t.text.startswith("e altre")]
    assert shown + out == units
    assert said == ([f"e altre {out} unità"] if out else [])
    assert {"Sezioni", "Marker"} <= {t.text for t in texts}  # the small groups keep their place
    assert ps.drawings_left_out(s) == out and (units < 80 or paper != "A4" or out)


def test_more_groups_than_lines_are_counted_too():
    groups = tuple(dl.Group("areas", f"Gruppo {g}", tuple(dl.Entry(f"voce {g}.{i}", (RED,)) for i in range(5))) for g in range(40))
    s = _sheet(dl.Drawings("", groups))
    height, items, out = ps._drawings(s, ps.Words("it"))
    shown = sum(i.text.startswith("voce") for i in items if isinstance(i, ps.Text))
    assert shown >= 1 and shown + out == 200 and height <= ps.DRAWINGS_PART * 190 + 1e-6


def test_one_entry_is_never_replaced_by_a_count_of_one():
    for n in range(1, 60):
        s = _sheet(_many(n))
        assert ps.drawings_left_out(s) != 1


def test_the_signs_are_vectors_with_their_true_width_and_dash():
    items = ps._sign(DASHED, *ps.SIGN_MM)
    assert [type(i) for i in items] == [ps.Line] * len(items)
    assert all(i.width == pytest.approx(0.529) and i.colour == (44, 160, 44) for i in items)
    assert [round(i.x2 - i.x1, 2) for i in items[:2]] == [2.1, 2.1] and items[1].x1 == pytest.approx(3.15)
    assert any(isinstance(i, ps.Line) and i.colour == (0, 122, 135) for i in ps._sign(HATCHED, *ps.SIGN_MM))
    pale = ps._sign(dl.Sign("line", "#ffffff", 0.4), *ps.SIGN_MM)
    assert pale[0].fill == ps.CHIP and pale[1].colour == (255, 255, 255)  # seen on white paper


@pytest.mark.parametrize("sign", [dl.Sign("area", "#ffffff", 0.529, (), "#ffffff"), dl.Sign("area", "", 0.0, (), "#fdfdf0"),
                                  dl.Sign("area", "#ffffff", 0.5, (1.0, 1.0), "#ffffff", "/", "#ffffff")])
def test_a_white_area_is_seen_on_white_paper(sign):
    s = _sheet(dl.Drawings("", (dl.Group("areas", "Aree", (dl.Entry("bianca", (sign,)),)),)))
    w, h = ps.pixels(s, 300)
    page = np.asarray(ps.render(s, np.full((h, w, 3), 255, np.uint8), 300).convert("RGB"))
    x0, y0 = next((i.x, i.y) for i in ps.layout(s).items if isinstance(i, ps.Text) and i.text == "bianca")
    mm = 300 / 25.4  # the box of the sign, left of its text
    box = page[int((y0 - 4) * mm):int((y0 + 2) * mm), int((x0 - 10.5) * mm):int((x0 - 1) * mm)]
    edge = (box < 200).all(2)
    assert edge.any(0).sum() > 7 * mm and edge.any(1).sum() > 2.8 * mm  # its four sides, as printed
    dark = ps._sign(replace(sign, stroke="#101010", width=0.5), *ps.SIGN_MM)
    assert not any(isinstance(i, ps.Rect) and i.stroke == ps.CHIP for i in dark)


def test_no_line_falls_out_of_its_columns():
    """Many groups of any size on any room: every text inside the band, every entry shown or counted."""
    import random

    rnd = random.Random(7)
    for _ in range(6000):
        sizes = [rnd.choice((1, 1, 2, 3, 4, 9, 40)) for _ in range(rnd.randint(1, 14))]
        groups = tuple(dl.Group("areas", f"G{g}", tuple(dl.Entry(f"v{g}.{i}", (RED,)) for i in range(n))) for g, n in enumerate(sizes))
        width, limit = rnd.uniform(60.0, 400.0), rnd.uniform(16.0, 90.0)
        height, items, out = ps._drawings_cell.__wrapped__(dl.Drawings("", groups), "it", 1.0, width, limit)
        texts = [i for i in items if isinstance(i, ps.Text)]
        assert all(i.x + ps.text_width(i.text, i.size, i.bold) <= width and i.y <= height for i in texts), (sizes, width, limit)
        assert sum(i.text.startswith("v") for i in texts) + out == sum(sizes), (sizes, width, limit)
        assert height <= max(limit, 2.2 + 2 * 4.5 + 0.9) + 1e-6, (sizes, width, limit)


def test_one_left_out_is_said_in_the_singular():
    assert [ps._left_out(k, 1, lang) for k in ("units", "lines") for lang in ("it", "en")] == \
        ["e un'altra unità", "and 1 more unit", "e un'altra voce", "and 1 more entry"]
    assert ps._left_out("units", 34, "en") == "and 34 more units"


@pytest.mark.parametrize("hatch", list(dl.HATCHES))
def test_a_hatch_drawn_by_parts_joins(hatch):
    def on(lines, at=20.0):
        """Where the lines cross the level ``at``."""
        return sorted(round(x1 + (at - y1) * (x2 - x1) / (y2 - y1), 6) for x1, y1, x2, y2 in lines if y1 != y2
                      and min(y1, y2) <= at <= max(y1, y2))

    whole = dl.hatch_lines(hatch, (0.0, 0.0, 40.0, 40.0), 2.0)
    assert all(0 <= v <= 40 for line in whole for v in line)
    above, under = (dl.hatch_lines(hatch, (0.0, a, 40.0, b), 2.0) for a, b in ((0.0, 20.0), (20.0, 40.0)))
    if hatch != "-":
        assert len(on(whole)) >= 19 and set(on(above)) | set(on(under)) == set(on(whole))


def test_the_legend_is_in_the_pdf_and_in_the_png(tmp_path):
    from PIL import Image
    from test_print_sheet import read_pdf, words

    s, dpi = _sheet(), 100
    w, h = ps.pixels(s, dpi)
    for name in ("t.pdf", "t.png"):
        ps.write([s], [np.full((h, w, 3), 255, np.uint8)], tmp_path / name, dpi)
    text = words(read_pdf(tmp_path / "t.pdf")[0])
    assert "Sezioni" in text and "crollo" in text
    png = np.asarray(Image.open(tmp_path / "t.png").convert("RGB")).reshape(-1, 3)
    for colour in ((0, 229, 255), (44, 160, 44), (250, 209, 218), (230, 25, 75)):
        assert (png == colour).all(1).any(), colour


def test_a_legend_saved_as_plain_data_comes_back():
    s = _sheet(replace(FEW, room=31.5))
    d = json.loads(json.dumps(asdict(s)))
    d["drawings"]["groups"][0]["entries"][0]["signs"][0]["glow"] = 3  # of a later version
    back = ps.Sheet(**{**d, "block": ps.TitleBlock(**d["block"])})
    assert back.drawings == s.drawings and ps.layout(back).items == ps.layout(s).items


@pytest.mark.parametrize("bad", [dict(kind="cloud"), dict(stroke="red"), dict(width=-1.0), dict(dash=(0.0, 0.0)), dict(hatch="?"),
                                 dict(size=float("nan"))])
def test_a_sign_that_cannot_be_drawn_is_refused(bad):
    wrong = replace(FEW, groups=(dl.Group("lines", "Linee", (dl.Entry("x", (replace(DASHED, **bad),)),)),))
    with pytest.raises(ValueError):
        ps.layout(_sheet(wrong))
    ps.layout(_sheet(wrong, show_drawings=False))


def test_old_plates_have_no_legend_of_the_drawings_and_new_ones_keep_it(tmp_path):
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.io import print_plates as pp

    doc = ppg.Document()
    doc.add_chunk("Saggio")
    doc.save(tmp_path / "p.ppg")
    for s in (_sheet(), _sheet(None)):
        w, h = ps.pixels(s, 50)
        pp.add(doc, s, np.full((h, w, 3), 200, np.uint8), 50)
    old = doc.meta[pp.KEY][1]["sheet"]
    del old["drawings"], old["show_drawings"]  # as 2.5 wrote it
    doc.save()
    again = ppg.Document.open(tmp_path / "p.ppg")
    new, before = pp.entries(again)
    assert pp.sheet_of(again, new).drawings == FEW and pp.sheet_of(again, before).drawings is None
    assert ps.drawing_area(pp.sheet_of(again, before)) == ps.drawing_area(_sheet(None))
    pp.write(again, [new, before], tmp_path / "t.pdf")
    doc.meta[pp.KEY][0]["sheet"]["drawings"] = "no"
    assert pp.unreadable(doc) == 1
