"""The plates of the project at the end of the processing report (io.report_plates): the PDF, the HTML page, the window
and the command. Every name is invented."""
from __future__ import annotations

import re
from datetime import datetime

import numpy as np
import pytest
from PIL import Image

import pyarchinit_photogrammetry as ppg
from pyarchinit_photogrammetry.core.progress import Cancelled, Progress
from pyarchinit_photogrammetry.io import print_plates as pp
from pyarchinit_photogrammetry.io import print_sheet as ps
from pyarchinit_photogrammetry.io import report_content
from pyarchinit_photogrammetry.io.pdf_report import generate_pdf_report
from pyarchinit_photogrammetry.io.report import generate_report

pytest.importorskip("fpdf")
pypdf = pytest.importorskip("pypdf")

DPI = 50


@pytest.fixture
def doc(tmp_path):
    d = ppg.Document()
    d.add_chunk("Saggio 1")
    (tmp_path / "progetto").mkdir()
    d.save(tmp_path / "progetto" / "scavo.ppg")
    return d


def _add(doc, name, paper="A4", landscape=False, **kw):
    block = ps.TitleBlock(f"Titolo di {name}", "Pianta", "Autrice Inventata", "", "19/12/2026", "EPSG:32633 inventato", "mare")
    sheet = ps.Sheet(**{"paper": paper, "landscape": landscape, "scale": 50, "centre": (400010.0, 4500020.0), "block": block,
                        "north": 0.0, "language": "it", **kw})
    w, h = ps.pixels(sheet, DPI)
    return pp.add(doc, sheet, np.random.default_rng(len(name)).integers(0, 256, (h, w, 3), np.uint8), DPI, name)


def _three(doc):
    return [_add(doc, "Alfa"), _add(doc, "Beta", "A3", True), _add(doc, "Gamma", "A1", True)]


def _read(path):
    return pypdf.PdfReader(str(path))


def _sizes(pdf):
    return [tuple(round(float(v) / 72 * 25.4) for v in (p.mediabox.width, p.mediabox.height)) for p in pdf.pages]


def _text(page) -> str:
    return " ".join(page.extract_text().split())


def _marks(outline, level=0):
    for m in outline:
        if isinstance(m, list):
            yield from _marks(m, level + 1)
        else:
            yield level, m


def test_the_plates_follow_the_last_page_each_on_its_paper(doc, tmp_path):
    plain = _read(generate_pdf_report(doc, tmp_path / "senza.pdf", language="it"))
    _three(doc)
    pdf = _read(generate_pdf_report(doc, tmp_path / "con.pdf", language="it"))
    n = len(plain.pages)
    assert _sizes(pdf) == [(210, 297)] * n + [(210, 297), (420, 297), (841, 594)]
    for page, name in zip(pdf.pages[n:], ("Alfa", "Beta", "Gamma")):
        text = _text(page)
        assert f"Titolo di {name}" in text and "Scala 1:50" in text
        assert "Pagina" not in text and "Rapporto di elaborazione" not in text  # nothing of the report over a plate
    contents = _text(pdf.pages[0])
    assert re.search(rf"Tavole {n + 1}\b", contents) and "Tavole" not in _text(plain.pages[0])
    for old, new in zip(plain.pages[1:], pdf.pages[1:n]):  # the other pages as they were
        numbered = [re.search(r"Pagina (\d+) di", _text(p)).group(1) for p in (old, new)]
        assert numbered[0] == numbered[1]
        cut = [re.sub(r"Pagina \d+ di \d+", "", _text(p)) for p in (old, new)]
        assert cut[0] == cut[1]
    marks = [(level, m.title, pdf.get_destination_page_number(m) + 1) for level, m in _marks(pdf.outline)]
    assert marks[-4:] == [(0, "Tavole", n + 1), (1, "Alfa", n + 1), (1, "Beta", n + 2), (1, "Gamma", n + 3)]
    for _level, m in list(_marks(pdf.outline))[-3:]:  # at the top of their page
        page = pdf.pages[pdf.get_destination_page_number(m)]
        assert float(m.top) == pytest.approx(float(page.mediabox.height), abs=0.1)


def test_the_image_is_the_one_kept_and_the_length_true(doc, tmp_path):
    entry = _add(doc, "Beta", "A3", True)
    page = _read(generate_pdf_report(doc, tmp_path / "r.pdf", language="en")).pages[-1]
    sheet = pp.sheet_of(doc, entry)
    im = page.images[0].image
    assert im.size == ps.pixels(sheet, DPI)
    back = np.abs(np.asarray(im.convert("RGB"), int) - np.asarray(pp.image_of(doc, entry), int)).mean()
    assert back < 12  # noise
    found = [m for m in re.findall(r"([\d.]+) 0 0 ([\d.]+) ([\d.]+) ([\d.]+) cm\s*/I\d+ Do", page.get_contents().get_data().decode("latin-1"))]
    width = float(found[0][0]) / 72 * 25.4
    assert width == pytest.approx(ps.drawing_area(sheet)[2], abs=0.1)
    assert width / 1000 * 50 == pytest.approx(ps.window(sheet).x1 - ps.window(sheet).x0, rel=1e-3)


def test_the_order_is_that_of_the_list(doc, tmp_path):
    _three(doc)
    doc.meta[pp.KEY] = doc.meta[pp.KEY][::-1]
    assert _sizes(_read(generate_pdf_report(doc, tmp_path / "r.pdf")))[-3:] == [(841, 594), (420, 297), (210, 297)]


def test_a_missing_and_a_broken_plate_are_left_out_and_said(doc, tmp_path):
    first, second, third = _three(doc)
    (pp.folder(doc) / first["image"]).unlink()
    broken = pp.folder(doc) / second["image"]
    broken.write_bytes(broken.read_bytes()[:3000])  # its header can still be read
    out = []
    pdf = _read(generate_pdf_report(doc, tmp_path / "it.pdf", language="it", left_out=out))
    assert [p for p in _sizes(pdf) if p != (210, 297)] == [(841, 594)]
    text = _text(pdf.pages[0])
    assert "Tavola 1 non inserita, «Alfa»: il file della sua immagine non c'è" in text
    assert "Tavola 2 non inserita, «Beta»: non si può leggere" in text
    assert "Gamma" not in text and [(p.name, p.missing) for p in out] == [("Alfa", True), ("Beta", False)]
    text = _text(_read(generate_pdf_report(doc, tmp_path / "en.pdf", language="en")).pages[0])
    assert "Plate 1 left out, “Alfa”: the file of its image is missing" in text and "“Beta”: it cannot be read" in text
    (pp.folder(doc) / third["image"]).unlink()
    pdf = _read(generate_pdf_report(doc, tmp_path / "none.pdf", language="it"))
    assert set(_sizes(pdf)) == {(210, 297)} and "«Gamma»" in _text(pdf.pages[0])
    assert "Tavole" not in [m.title for _l, m in _marks(pdf.outline)]


def test_a_plate_without_a_logo_that_is_gone_is_said(doc, tmp_path):
    Image.new("RGB", (60, 30), (10, 90, 160)).save(tmp_path / "l.png")
    pp.folder(doc).mkdir(parents=True, exist_ok=True)
    names = [pp.add_logo(tmp_path / "l.png", pp.folder(doc)) for _ in range(3)]
    _three(doc)
    for n, logos in ((0, names[:1]), (1, names[1:])):
        doc.meta[pp.KEY][n]["sheet"]["block"]["logos"] = logos
    for name in names:
        (pp.folder(doc) / name).unlink()
    out = []
    pdf = _read(generate_pdf_report(doc, tmp_path / "r.pdf", language="it", left_out=out))
    assert _sizes(pdf)[-3:] == [(210, 297), (420, 297), (841, 594)] and not out
    text = _text(pdf.pages[0])
    assert "Tavola 1, «Alfa»: senza un logo, il suo file non c'è più" in text
    assert "Tavola 2, «Beta»: senza 2 loghi, i loro file non ci sono più" in text and "Tavola 3" not in text
    page = generate_report(doc, tmp_path / "r.html", language="en").read_text("utf-8")
    assert "Plate 1, “Alfa”: without a logo, its file is gone" in page
    assert "Plate 2, “Beta”: without 2 logos, their files are gone" in page


def test_without_the_plates_the_report_is_as_before(doc, tmp_path, monkeypatch):
    # the page says when the report was made, to the minute: two reports across a change of minute would differ
    class Stopped(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 19, 9, 24, tzinfo=tz)

    monkeypatch.setattr(report_content, "datetime", Stopped)
    plain = _read(generate_pdf_report(doc, tmp_path / "a.pdf", language="it"))
    assert "print_scaling" not in str(plain.trailer["/Root"]) and "/ViewerPreferences" not in plain.trailer["/Root"]
    entry = _three(doc)[0]
    (pp.folder(doc) / entry["image"]).unlink()
    pdf = _read(generate_pdf_report(doc, tmp_path / "b.pdf", language="it", plates=False))
    assert [_text(p) for p in pdf.pages] == [_text(p) for p in plain.pages]
    # the report of a chunk alone has none unless asked: they belong to the project
    chunk = doc.chunks[0]
    assert len(_read(chunk.generate_pdf_report(tmp_path / "c.pdf", language="it")).pages) == len(plain.pages)
    assert len(_read(chunk.generate_pdf_report(tmp_path / "d.pdf", language="it", plates=True)).pages) == len(plain.pages) + 2


def test_with_plates_it_is_printed_as_large_as_it_is(doc, tmp_path):
    _add(doc, "Alfa")
    root = _read(generate_pdf_report(doc, tmp_path / "a.pdf")).trailer["/Root"]
    assert root["/ViewerPreferences"]["/PrintScaling"] == "/None"


def test_hidden_coordinates_stay_hidden(doc, tmp_path):
    """The kept sheet has the true centre and system also when the plate hides them: nothing of it is written, not even
    for a plate that cannot be drawn."""
    import base64

    place = {"show_coordinates": False, "centre": (413579.0, 4587654.0)}
    _add(doc, "Alfa", **place)
    lost = _add(doc, "Beta", "A3", **place)
    (pp.folder(doc) / lost["image"]).unlink()
    assert "413579" in str(pp.entries(doc)[0]["sheet"]) and "32633" in str(pp.entries(doc)[0]["sheet"])
    out = []
    raw = generate_pdf_report(doc, tmp_path / "r.pdf", language="it", left_out=out).read_bytes()
    pdf = _read(tmp_path / "r.pdf")
    streams = [o.get_object() for o in (pypdf.generic.IndirectObject(n, 0, pdf) for n in range(1, pdf.trailer["/Size"]))]
    drawn = b"".join(o.get_data() for o in streams if isinstance(o, pypdf.generic.StreamObject) and o.get("/Subtype") != "/Image")
    page = generate_report(doc, tmp_path / "r.html", language="it").read_text("utf-8")
    pictures = [base64.b64decode(b) for b in re.findall(r"base64,([^']+)", page)]
    texts = (" ".join(_text(p) for p in pdf.pages) + str([m.title for _l, m in _marks(pdf.outline)]) + str(pdf.metadata),
             raw.decode("latin-1"), drawn.decode("latin-1"), re.sub(r"base64,[^']+", "", page), str(out),
             "".join(b.decode("latin-1") for b in pictures))
    assert "Alfa" in texts[0] and "Beta" in texts[0] and "Alfa" in texts[3] and "Beta" in texts[3]
    for text in texts:
        for hidden in ("32633", "413579", "413.579", "413 579", "4587654", "4.587.654", "4 587 654", lost["image"]):
            at = text.find(hidden)
            assert at < 0, text[max(at - 30, 0):at + 30]


BROKEN = {"un testo": lambda e: "un testo", "niente": lambda e: None, "senza foglio": lambda e: {**e, "sheet": 5},
          "altri dpi": lambda e: {**e, "dpi": 2 * DPI}, "immagine": lambda e: {**e, "image": "../../foto.jpg"},
          "senza show_coordinates": lambda e: {**e, "sheet": {k: v for k, v in e["sheet"].items() if k != "show_coordinates"}},
          "mezzo carattere": lambda e: {**e, "sheet": {**e["sheet"], "block": {**e["sheet"]["block"], "title": "a\ud800"}}},
          **{f"{k}={v!r}": (lambda e, k=k, v=v: {**e, "sheet": {**e["sheet"], k: v}}) for k, v in (
              ("paper", "B1"), ("paper", ["A4"]), ("scale", "x"), ("scale", None), ("centre", "qui"), ("block", [1]),
              ("legend", {"colours": 3}), ("kind", {}), ("transform", "abc"), ("show_coordinates", "no"))}}


@pytest.mark.parametrize("what", list(BROKEN))
def test_broken_values_leave_out_that_plate_with_its_number(doc, tmp_path, what):
    _three(doc)
    plates = doc.meta[pp.KEY]
    plates[1] = BROKEN[what](plates[1])
    out = []
    pdf = _read(generate_pdf_report(doc, tmp_path / "r.pdf", language="it", left_out=out))
    assert _sizes(pdf)[-1] == (841, 594) and (420, 297) not in _sizes(pdf)
    assert [p.number for p in out] == [2] and "Tavola 2 non inserita" in _text(pdf.pages[0])
    page = generate_report(doc, tmp_path / "r.html", language="en").read_text("utf-8")
    assert "Plate 2 left out" in page and "Gamma - A1, 1:50" in page


@pytest.mark.parametrize("said", [None, "tanti", float("inf"), -3])
def test_a_resolution_not_said_is_that_of_the_image(doc, tmp_path, said):
    _three(doc)
    doc.meta[pp.KEY][1]["dpi"] = said
    out = []
    pdf = _read(generate_pdf_report(doc, tmp_path / "r.pdf", language="it", left_out=out))
    assert _sizes(pdf)[-2:] == [(420, 297), (841, 594)] and not out
    assert "Beta - A3, 1:50" in generate_report(doc, tmp_path / "r.html", language="en").read_text("utf-8")


def test_a_list_of_plates_that_is_none(doc, tmp_path):
    for value in ("testo", 7, {"a": 1}, [None]):
        doc.meta[pp.KEY] = value
        assert set(_sizes(_read(generate_pdf_report(doc, tmp_path / "r.pdf")))) == {(210, 297)}


def test_a_name_that_is_no_text(doc, tmp_path):
    _three(doc)
    doc.meta[pp.KEY][0]["name"] = {"a": 1}
    doc.meta[pp.KEY][1]["name"] = "due\nrighe"
    pdf = _read(generate_pdf_report(doc, tmp_path / "r.pdf"))
    assert [m.title for _l, m in _marks(pdf.outline)][-3:] == ["1", "due righe", "Gamma"]


def test_a_name_with_half_a_character(doc, tmp_path):
    first, *_ = _three(doc)
    doc.meta[pp.KEY][0]["name"] = "Alfa\ud800"
    doc.meta[pp.KEY][1]["name"] = "Beta\ud800"
    (pp.folder(doc) / first["image"]).unlink()
    out = []
    pdf = _read(generate_pdf_report(doc, tmp_path / "r.pdf", language="it", left_out=out))
    assert [m.title for _l, m in _marks(pdf.outline)][-2:] == ["Beta?", "Gamma"] and "«Alfa?»" in _text(pdf.pages[0])
    assert [p.name for p in out] == ["Alfa?"]
    page = generate_report(doc, tmp_path / "r.html", language="it").read_text("utf-8")
    assert "Beta? - A3, 1:50" in page and "«Alfa?»" in page


@pytest.mark.parametrize("plates", [False, True])
def test_cancelled_at_any_call_the_old_report_stays(doc, tmp_path, plates):
    """Whatever the call a cancel comes at: said as cancelled, the file is the one of before."""
    _add(doc, "Alfa")
    calls = []
    generate_pdf_report(doc, tmp_path / "prova.pdf", progress=lambda f, t: calls.append(f), plates=plates)
    for at in range(max(len(calls) - 6, 0), len(calls)):
        target, n = tmp_path / "r.pdf", []
        target.write_bytes(b"di prima")

        def stop(_fraction, _text):
            n.append(1)
            if len(n) == at + 1:
                progress.cancel()

        progress = Progress(stop)
        try:
            generate_pdf_report(doc, target, progress=progress, plates=plates)
        except Cancelled:
            assert target.read_bytes() == b"di prima"
        else:
            assert at == len(calls) - 1 and target.read_bytes() != b"di prima"


def test_cancelled_in_the_plates_nothing_is_written(doc, tmp_path):
    _three(doc)
    target = tmp_path / "r.pdf"
    target.write_bytes(b"di prima")
    seen = []

    def stop(_fraction, text):
        seen.append(text)
        if "Gamma" in text:
            progress.cancel()

    progress = Progress(stop)
    with pytest.raises(Cancelled):
        generate_pdf_report(doc, target, progress=progress)
    assert target.read_bytes() == b"di prima" and not list(tmp_path.glob("*.tmp"))
    assert any("Alfa" in t for t in seen)


def test_the_html_page_shows_each_plate_with_its_name(doc, tmp_path):
    import base64
    import io

    _three(doc)
    (pp.folder(doc) / pp.entries(doc)[0]["image"]).unlink()
    out = []
    page = generate_report(doc, tmp_path / "r.html", language="it", left_out=out).read_text("utf-8")
    plates = page[page.rindex("<h2"):]
    assert re.match(r"<h2 id='s\d+'>Tavole</h2>", plates) and "'>Tavole</a>" in page
    figures = re.findall(r"<figure><img alt='([^']*)' src='data:([^;]*);base64,([^']*)'>.*?<figcaption>(.*?)</figcaption>", plates)
    assert [f[0] for f in figures] == ["Beta - A3, 1:50", "Gamma - A1, 1:50"] == [f[3] for f in figures]
    for (_alt, _mime, data, _cap), (w, h) in zip(figures, ((420, 297), (841, 594))):
        im = Image.open(io.BytesIO(base64.b64decode(data)))
        assert max(im.size) <= 2000 and im.width / im.height == pytest.approx(w / h, rel=0.01) and len(data) < 3_000_000
    assert "la scala vale" in plates and "«Alfa»: il file della sua immagine non c&#x27;è" in plates
    assert [p.name for p in out] == ["Alfa"]
    assert "Tavole" not in generate_report(doc, tmp_path / "n.html", language="it", plates=False).read_text("utf-8")
    chunk = doc.chunks[0]
    assert "Tavole" not in chunk.generate_report(tmp_path / "c.html", language="it").read_text("utf-8")
    assert "Tavole" in chunk.generate_report(tmp_path / "d.html", language="it", plates=True).read_text("utf-8")


def test_the_command_takes_them_unless_told(doc, tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    _three(doc)
    (pp.folder(doc) / pp.entries(doc)[0]["image"]).unlink()
    doc.save()
    pdf, html = tmp_path / "r.pdf", tmp_path / "r.html"
    args = ["report", str(doc.path), "--lang", "it", "--chunk", "Saggio 1", "--pdf", str(pdf), "--html", str(html)]
    res = CliRunner().invoke(app, args)
    assert res.exit_code == 0, res.output
    assert "plate 1 left out: Alfa" in res.output and _sizes(_read(pdf))[-1] == (841, 594) and "Tavole" in html.read_text("utf-8")
    res = CliRunner().invoke(app, [*args, "--no-plates"])
    assert res.exit_code == 0, res.output
    assert "Alfa" not in res.output and _sizes(_read(pdf))[-1] == (210, 297) and "Tavole" not in html.read_text("utf-8")


def test_the_command_says_that_the_report_has_coordinates_a_plate_hides(doc, tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    _add(doc, "Alfa")
    doc.save()
    args = ["report", str(doc.path), "--html", str(tmp_path / "r.html")]
    assert "coordinates" not in CliRunner().invoke(app, args).stderr
    _add(doc, "Beta", show_coordinates=False)
    doc.save()
    res = CliRunner().invoke(app, args)
    assert res.exit_code == 0 and "coordinates" in res.stderr and "--no-plates" in res.stderr and "Beta" not in res.stderr
    assert "coordinates" not in CliRunner().invoke(app, [*args, "--no-plates"]).stderr


def test_the_assistant_says_that_the_report_has_coordinates_a_plate_hides(doc, tmp_path):
    from pyarchinit_photogrammetry.assistant import actions

    chunk = doc.chunks[0]
    _add(doc, "Alfa")
    assert "warning" not in actions.export(chunk, None, "report", "pdf", path=tmp_path / "a.pdf")
    _add(doc, "Beta", show_coordinates=False)
    for fmt in ("pdf", "html"):
        r = actions.export(chunk, None, "report", fmt, path=tmp_path / f"b.{fmt}")
        assert "nasconde le coordinate" in r["warning"] and "Beta" not in str(r)


# ---------------------------------------------------------------------------------------- the window
@pytest.fixture
def window(doc, tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from pyarchinit_photogrammetry.gui import main_window as mwmod

    app = QApplication.instance() or QApplication([])
    w = mwmod.MainWindow(doc, autoconnect=False)
    w.runner.show_dialog = False
    w.opened, w.told, w.path = [], [], tmp_path / "rapporto.pdf"
    monkeypatch.setattr(mwmod.QFileDialog, "getSaveFileName", lambda *a, **k: (str(w.path), ""))
    monkeypatch.setattr(mwmod.QDesktopServices, "openUrl", lambda url: w.opened.append(url.toLocalFile()))
    monkeypatch.setattr(mwmod.MainWindow, "_warn", lambda self, text, *a: w.told.append(text))
    yield w
    w.setWindowModified(False)
    w.close()
    app.processEvents()


def _field(monkeypatch, plates=None):
    """The dialog answered as it opens, but for ``plates``; the field of the plates it had."""
    from pyarchinit_photogrammetry.gui import main_window as mwmod

    seen = []

    def ask(parent, title, fields, intro=""):
        values = mwmod.ParamDialog(title, fields, parent, intro).values()
        seen.append(next(f for f in fields if f.name == "plates"))
        return values if plates is None else {**values, "plates": plates}

    monkeypatch.setattr(mwmod.ParamDialog, "ask", ask)
    return seen


def test_the_tick_is_off_with_its_reason_without_plates(window, monkeypatch):
    seen = _field(monkeypatch)
    window.generate_pdf_report()
    window.runner.wait()
    assert not seen[0].enabled and seen[0].default is False and "Stampa vista" in seen[0].tip
    assert set(_sizes(_read(window.path))) == {(210, 297)} and not window.told


def test_the_tick_is_on_with_plates_and_the_message_names_those_left_out(window, doc, monkeypatch):
    first, *_ = _three(doc)
    seen = _field(monkeypatch)
    window.generate_pdf_report()
    window.runner.wait()
    assert seen[0].enabled and seen[0].default is True and "3" in seen[0].label
    assert _sizes(_read(window.path))[-3:] == [(210, 297), (420, 297), (841, 594)] and not window.told
    (pp.folder(doc) / first["image"]).unlink()
    window.generate_pdf_report()
    window.runner.wait()
    assert len(window.told) == 1 and "1. Alfa: il file non c'è" in window.told[0] and len(window.opened) == 2
    _field(monkeypatch, plates=False)
    window.generate_pdf_report()
    window.runner.wait()
    assert set(_sizes(_read(window.path))) == {(210, 297)} and len(window.told) == 1


def test_the_window_says_that_the_report_has_coordinates_a_plate_hides(window, doc, monkeypatch):
    from PySide6.QtWidgets import QLabel

    from pyarchinit_photogrammetry.gui import main_window as mwmod

    said = []

    def ask(parent, title, fields, intro=""):
        dialog = mwmod.ParamDialog(title, fields, parent, intro)
        said.append([lab.text() for lab in dialog.findChildren(QLabel) if "coordinate" in lab.text() and not lab.isHidden()])

    monkeypatch.setattr(mwmod.ParamDialog, "ask", ask)
    _add(doc, "Alfa")
    window.generate_pdf_report()
    _add(doc, "Beta", show_coordinates=False)
    window.generate_pdf_report()
    assert said[0] == [] and len(said[1]) == 1 and "nasconde le coordinate" in said[1][0]


def test_the_html_asks_about_the_coordinates_a_plate_hides(window, doc, monkeypatch, tmp_path):
    from pyarchinit_photogrammetry.gui import dialogs
    from pyarchinit_photogrammetry.gui import main_window as mwmod

    asked, answers = [], []

    def choice(parent, kind, title, text, options, default=0, cancel="Annulla"):
        asked.append((text, options, default))
        return answers.pop(0)

    monkeypatch.setattr(dialogs, "choice", choice)
    monkeypatch.setattr(mwmod, "choice", choice)
    monkeypatch.setattr(mwmod.MainWindow, "_need_chunk", lambda self, *a, **k: True)
    window.path = tmp_path / "r.html"

    def written():
        window.path.unlink(missing_ok=True)
        window.generate_report()
        window.runner.wait()
        return window.path.read_text("utf-8") if window.path.exists() else None

    _add(doc, "Alfa")
    assert "Alfa - A4" in written() and not asked
    _add(doc, "Beta", show_coordinates=False)
    answers[:] = [0, 1, None]
    assert "Beta - A4" in written()
    text, options, default = asked[0]
    assert "coordinate" in text and len(options) == 2 and default == 1  # Enter leaves the plates out
    page = written()
    assert "Alfa" not in page and "Beta" not in page
    assert written() is None and len(asked) == 3


def test_the_card_of_the_assistant_says_it_before_and_after(window, doc):
    pane = window.assistant
    said = "nasconde le coordinate"

    def card(**args):
        from concurrent.futures import Future

        return pane._add_card("export", args, Future(), "Saggio 1")

    _add(doc, "Alfa")
    assert said not in card(what="report", format="pdf").text()
    _add(doc, "Beta", show_coordinates=False)
    assert said not in card(what="dem", format="tif").text()
    c = card(what="report", format="pdf")
    assert said in c.text()
    from pyarchinit_photogrammetry.assistant import actions

    c.finish({"ran": True, "what": "report", "warning": actions.HIDDEN_COORDINATES})
    assert said in c.result_label.text() and "warning" not in c.result_label.text()
