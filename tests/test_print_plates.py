"""The plates kept in a project (io.print_plates): documents of the day they were made. Every name is invented."""
from __future__ import annotations

import dataclasses
import json
import shutil

import numpy as np
import pytest
from PIL import Image

import pyarchinit_photogrammetry as ppg
from pyarchinit_photogrammetry.core.progress import Cancelled, Progress
from pyarchinit_photogrammetry.io import print_plates as pp
from pyarchinit_photogrammetry.io import print_sheet as ps


@pytest.fixture
def doc(tmp_path):
    d = ppg.Document()
    d.add_chunk("Saggio 1")
    (tmp_path / "progetto").mkdir()
    d.save(tmp_path / "progetto" / "scavo.ppg")
    return d


def _sheet(**kw):
    block = ps.TitleBlock("Saggio 1", "Pianta", "Autrice Inventata", "Museo Inventato", "19/12/2026", "EPSG:32633", "mare")
    return ps.Sheet(**{"kind": "plan", "scale": 50, "centre": (400010.0, 4500020.0), "block": block, "north": 0.0,
                       "legend": ps.Legend(("Quota", "Height"), "m", ("#000000", "#ffffff"), 1.0, 2.0), **kw})


def _noise(sheet, dpi, seed=0):
    w, h = ps.pixels(sheet, dpi)
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3), np.uint8)


def _add(doc, name="Tavola", dpi=50, few=False, **kw):
    sheet = _sheet(**kw)
    image = np.full_like(_noise(sheet, dpi), 90) if few else _noise(sheet, dpi)
    return pp.add(doc, sheet, image, dpi, name, "2026-12-19")


def _files(doc):
    return sorted(p.name for p in pp.folder(doc).glob("*")) if pp.folder(doc).exists() else []


def test_a_plate_comes_back_as_it_was(doc, tmp_path):
    logo = tmp_path / "logo.png"
    Image.new("RGB", (40, 20), (200, 30, 30)).save(logo)
    pp.folder(doc).mkdir(parents=True)
    name = pp.add_logo(logo, pp.folder(doc))
    sheet = _sheet()
    sheet = dataclasses.replace(sheet, block=dataclasses.replace(sheet.block, logos=(str(pp.folder(doc) / name),)))
    image = _noise(sheet, 50)
    entry = pp.add(doc, sheet, image, 50, "Prima  tavola", "2026-12-19")
    doc.save()
    assert str(tmp_path) not in json.dumps(doc.meta[pp.KEY])  # no folder of this computer
    moved = tmp_path / "altro computer"
    shutil.copytree(doc.path.parent, moved)
    other = ppg.Document.open(moved / "scavo.ppg")
    kept = pp.entries(other)[0]
    assert kept == entry and kept["name"] == "Prima tavola"
    again = pp.sheet_of(other, kept)
    assert again == dataclasses.replace(sheet, block=dataclasses.replace(
        sheet.block, logos=(str(pp.folder(other) / name),)))
    back = np.asarray(pp.image_of(other, kept), int)
    assert back.shape == image.shape and np.abs(back - image).mean() < 12  # JPEG of noise


def test_few_colours_are_kept_exactly(doc):
    entry = _add(doc, few=True)
    assert entry["image"].endswith(".png") and (np.asarray(pp.image_of(doc, entry)) == 90).all()
    assert _add(doc)["image"].endswith(".jpg")
    assert pp.size_on_disk(doc, entry) == (pp.folder(doc) / entry["image"]).stat().st_size


def test_the_plates_make_one_pdf_in_order(doc, tmp_path):
    pypdf = pytest.importorskip("pypdf")
    _add(doc, "A", paper="A4")
    _add(doc, "B", paper="A3", landscape=False)
    out = pp.write(doc, pp.entries(doc)[::-1], tmp_path / "tavole.pdf")
    sizes = [tuple(round(float(v) / 72 * 25.4) for v in (p.mediabox.width, p.mediabox.height))
             for p in pypdf.PdfReader(str(out)).pages]
    assert sizes == [(297, 420), (297, 210)]


def test_files_go_only_after_the_project_is_saved(doc, monkeypatch):
    from pyarchinit_photogrammetry.core import document

    first, second = _add(doc, "A"), _add(doc, "B")
    (pp.folder(doc) / "appunti.txt").write_text("di altri")
    (pp.folder(doc) / "foto.jpg").write_bytes(b"di altri")
    doc.save()
    doc.meta[pp.KEY] = [second]
    assert first["image"] in _files(doc)
    with monkeypatch.context() as m:  # a save that fails keeps it
        m.setattr(document.json, "dumps", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
        with pytest.raises(OSError):
            doc.save()
    assert first["image"] in _files(doc)
    again = ppg.Document.open(doc.path)  # closed without saving: entry and image are there
    assert [pp.size_on_disk(again, e) is not None for e in pp.entries(again)] == [True, True]
    doc.save()
    assert _files(doc) == sorted(["appunti.txt", "foto.jpg", second["image"]])


def test_cancelled_or_failed_nothing_is_left(doc):
    def stop(fraction, _text):
        if fraction > 0.3:
            progress.cancel()

    sheet, progress = _sheet(), Progress(stop)
    image = _noise(sheet, 50)
    with pytest.raises(Cancelled):
        pp.add(doc, sheet, ((y, image[y:y + 16]) for y in range(0, len(image), 16)), 50, progress=progress)
    with pytest.raises(ValueError):
        pp.add(doc, sheet, image[:-3], 50)
    assert pp.entries(doc) == [] and _files(doc) == [] and not pp.folder(doc).exists()


def test_a_page_with_another_room_keeps_the_scale(doc):
    """The fonts of another computer may give the view some pixels more or less: never stretched."""
    entry = _add(doc, few=True)
    path = pp.folder(doc) / entry["image"]
    w, h = Image.open(path).size
    small = np.full((h - 2, w + 2, 3), 200, np.uint8)
    small[:, w // 2 + 1] = (255, 0, 0)  # the middle
    Image.fromarray(small).save(path, dpi=(50, 50))
    out = np.asarray(pp.image_of(doc, entry))
    assert out.shape == (h, w, 3) and (out[h // 2, w // 2] == (255, 0, 0)).all()
    assert (out[0] == 255).all() and (out[-1] == 255).all() and (out[10, 0] == 200).all()


def test_broken_entries_are_left_out_and_missing_files_said(doc):
    entry = _add(doc)
    doc.meta[pp.KEY] = [None, {"sheet": 3}, {**entry, "image": "../../scavo.ppg"}, entry]
    assert pp.entries(doc) == [entry]
    (pp.folder(doc) / entry["image"]).unlink()
    assert pp.size_on_disk(doc, entry) is None
    with pytest.raises(ValueError, match="missing"):
        pp.image_of(doc, entry)


def test_undo_of_a_script_leaves_the_plates(doc):
    pytest.importorskip("PySide6")
    from pyarchinit_photogrammetry.gui.undo import snapshot_document

    _add(doc)
    doc.meta[pp.BLOCK] = {"author": "Autrice Inventata"}
    doc.meta["note"] = 1
    meta = snapshot_document(doc)["meta"]
    assert "note" in meta and pp.KEY not in meta and pp.BLOCK not in meta


def test_the_classes_left_out_of_a_legend_are_counted():
    names = tuple((f"Classe {i}", f"Class {i}") for i in range(40))
    many = ps.Legend(("Zone", "Zones"), "", tuple("#%02x0000" % (6 * i) for i in range(40)), labels=names)
    few = ps.Legend(("Zone", "Zones"), "", ("#100000", "#200000"), labels=names[:2])
    assert ps.legend_left_out(_sheet(legend=few)) == 0 and ps.legend_left_out(_sheet(legend=None)) == 0
    out = ps.legend_left_out(_sheet(legend=many))
    assert 0 < out < 40
    # what the page really has
    drawn = sum(1 for n in names if any(getattr(i, "text", None) == n[0] for i in ps.layout(_sheet(legend=many)).items))
    assert out == 40 - drawn


# ------------------------------------------------------------------------------------------- the review of the window
def _kept(doc):
    return {e["image"]: pp.size_on_disk(doc, e) is not None for e in pp.entries(doc)}


def test_a_command_saving_the_project_leaves_the_plates_of_the_window(doc):
    """The window has a plate not saved yet; a command opens the file and saves it."""
    entry = _add(doc)
    command = ppg.Document.open(doc.path)
    command.meta["note"] = 1
    command.save()
    assert _files(doc) == [entry["image"]]
    doc.save()
    assert _kept(ppg.Document.open(doc.path)) == {entry["image"]: True}


def test_a_long_batch_saving_late_leaves_the_plates_made_meanwhile(doc):
    batch = ppg.Document.open(doc.path)
    entry = _add(doc)
    doc.save()
    batch.meta["note"] = 1
    batch.save()  # its file does not name the plate, which the window still has
    assert _files(doc) == [entry["image"]]
    doc.save()
    assert _kept(ppg.Document.open(doc.path)) == {entry["image"]: True}


def test_what_another_put_back_in_the_file_is_not_deleted(doc, monkeypatch):
    """Between the writing of the project and the sweep another program writes the file, with the plate."""
    entry = _add(doc)
    doc.save()
    text = doc.path.read_text(encoding="utf-8")
    doc.meta[pp.KEY] = []
    real = pp.remove_unused
    monkeypatch.setattr(pp, "remove_unused", lambda d: (d.path.write_text(text, encoding="utf-8"), real(d)))
    doc.save()
    assert _files(doc) == [entry["image"]]


def test_a_plate_read_from_the_file_and_removed_goes(doc):
    entry = _add(doc)
    doc.save()
    again = ppg.Document.open(doc.path)
    again.meta[pp.KEY] = []
    again.save()
    assert entry["image"] not in _files(again)


BAD = [("scale", "1:50"), ("scale", "abc"), ("scale", [50]), ("paper", 4), ("centre", "qui"), ("block", 7), ("kind", None),
       ("logos", 5), ("legend", 3), ("north", "su")]


@pytest.mark.parametrize("key, value", BAD)
def test_one_wrong_value_is_one_plate_left_out(doc, key, value):
    good, bad = _add(doc, "Buona"), _add(doc, "Guasta")
    if key == "logos":
        bad["sheet"]["block"]["logos"] = value
    else:
        bad["sheet"][key] = value
    assert pp.entries(doc) == ([good, bad] if key == "logos" else [good])
    assert pp.unreadable(doc) == (0 if key == "logos" else 1)
    if key == "logos":
        assert pp.sheet_of(doc, bad).block.logos == ()


def _bar(doc, dpi, **kw):
    """A plate with a bar of 40 mm on its paper."""
    sheet = _sheet(**kw)
    w, h = ps.pixels(sheet, dpi)
    image, n = np.full((h, w, 3), 255, np.uint8), round(40 / 25.4 * dpi)
    image[h // 2:h // 2 + 5, 60:60 + n] = (255, 0, 0)
    return pp.add(doc, sheet, image, dpi, "Con la barra", "2026-12-19")


def _length(doc, entry, path) -> float:
    """The bar on the PDF, mm."""
    pypdf = pytest.importorskip("pypdf")
    from test_print_sheet import read_pdf

    out = pp.write(doc, [entry], path)
    x, y, w, h, pw, ph = max(read_pdf(out)[0]["images"], key=lambda i: i[4])
    image = max((i.image for i in pypdf.PdfReader(out).pages[0].images), key=lambda i: i.size[0])
    row = np.asarray(image.convert("RGB"), int)[ph // 2 + 2]
    return float(((row[:, 0] > 200) & (row[:, 1] < 90)).sum()) / pw * w


PAPERS = [("A4", 150), ("A1", 150), ("A4", 300), ("A3", 200)]


@pytest.mark.parametrize("dpi", ["none", None, 0, "x", -3, True, float("nan")])
def test_the_resolution_is_the_one_of_the_image(doc, tmp_path, dpi):
    """Without a valid one in the project a bar of 40 mm stays 40: never the default of the paper."""
    for paper, kept in PAPERS if dpi == "none" else PAPERS[:1]:
        entry = _bar(doc, kept, paper=paper)
        assert _length(doc, entry, tmp_path / "a.pdf") == pytest.approx(40, abs=0.2)
        if dpi == "none":
            del entry["dpi"]
        else:
            entry["dpi"] = dpi
        assert _length(doc, entry, tmp_path / "b.pdf") == pytest.approx(40, abs=0.2)
        assert pp.resolution_of(doc, entry) == kept and not pp.problems(doc, [entry])


def _strip_dpi(doc, entry):
    path = pp.folder(doc) / entry["image"]
    with Image.open(path) as im:
        im.load()
        Image.fromarray(np.asarray(im.convert("RGB"))).save(path)


@pytest.mark.parametrize("wrong", ["entry", "file", "both", "neither", "pixels", "a little"])
def test_a_resolution_that_is_not_sure_is_not_printed(doc, tmp_path, wrong):
    good, bad = _bar(doc, 150), _bar(doc, 150)
    path = pp.folder(doc) / bad["image"]
    if wrong == "entry":
        bad["dpi"] = 200
    elif wrong == "a little":
        bad["dpi"] = 151
    elif wrong == "neither":
        _strip_dpi(doc, bad)
        del bad["dpi"]
    elif wrong in ("file", "both"):  # both: they agree, and the image says otherwise
        with Image.open(path) as im:
            im.load()
        im.save(path, dpi=(300, 300))
        bad["dpi"] = 300 if wrong == "both" else 150
    else:
        with Image.open(path) as im:
            im = im.convert("RGB").resize((im.width + 8, im.height + 8))
        im.save(path, dpi=(150, 150))
    with pytest.raises(ValueError, match="scale"):
        pp.resolution_of(doc, bad)
    with pytest.raises(ValueError, match="scale"):
        pp.write(doc, [good, bad], tmp_path / "a.pdf")
    assert not list(tmp_path.glob("*.pdf"))
    assert list(pp.problems(doc, [good, bad])) == [1] and pp.entries(doc) == [good, bad]


def test_an_image_without_its_resolution_is_believed_when_the_project_fits_it(doc, tmp_path):
    entry = _bar(doc, 150)
    _strip_dpi(doc, entry)
    assert pp.resolution_of(doc, entry) == 150 and _length(doc, entry, tmp_path / "a.pdf") == pytest.approx(40, abs=0.2)


def test_a_list_this_version_cannot_read_is_not_written_over(doc):
    doc.meta[pp.KEY] = {"di": "un'altra versione"}
    with pytest.raises(ValueError, match="cannot be read"):
        _add(doc)
    assert doc.meta[pp.KEY] == {"di": "un'altra versione"} and _files(doc) == []
    assert pp.entries(doc) == []


def test_the_plates_that_cannot_be_printed_are_found(doc):
    a, b, c = _add(doc, "A"), _add(doc, "B"), _add(doc, "C")
    (pp.folder(doc) / a["image"]).unlink()
    (pp.folder(doc) / c["image"]).write_bytes((pp.folder(doc) / c["image"]).read_bytes()[:900])  # cut
    found = pp.problems(doc, pp.entries(doc))
    assert list(found) == [0, 2] and "missing" in found[0] and "cannot be read" in found[2] and b


def test_a_png_is_written_while_the_window_answers(doc, tmp_path, monkeypatch):
    """The writer tells of itself while Pillow compresses, and a cancel then leaves nothing."""
    import threading
    import time

    sheet, seen, real = _sheet(), [], Image.Image.save

    def slow(self, fp, *a, **k):
        seen.append(threading.current_thread() is threading.main_thread())
        time.sleep(0.3)
        return real(self, fp, *a, **k)

    monkeypatch.setattr(Image.Image, "save", slow)
    ticks = []
    ps.write([sheet], [_noise(sheet, 50)], tmp_path / "a.png", 50, lambda f, t: ticks.append(f))
    assert seen == [False] and sum(0.9 <= f < 0.99 for f in ticks) >= 3

    def stop(fraction, _text):
        if len(seen) == 2:
            progress.cancel()

    progress = Progress(stop)
    with pytest.raises(Cancelled):
        ps.write([sheet], [_noise(sheet, 50)], tmp_path / "b.png", 50, progress)
    assert [p.name for p in tmp_path.glob("*.p*") if p.is_file()] == ["a.png"] and not list(tmp_path.glob(".*"))


# ------------------------------------------------------------------------------- a plate made before the page changed
def _logo_of(doc, size=(200, 600)) -> str:
    pp.folder(doc).mkdir(parents=True, exist_ok=True)
    path = pp.folder(doc) / "nuovo.png"
    Image.new("RGB", size, (10, 90, 160)).save(path)
    name = pp.add_logo(path, pp.folder(doc))
    path.unlink()
    return name


def _measured(path, sheet):
    """On the PDF, in mm: the targets, the crosses, the texts of the grid, the bar, the place of the view."""
    pypdf = pytest.importorskip("pypdf")
    from test_print_sheet import _crosses, blobs, read_pdf

    page, area = read_pdf(path)[0], ps.drawing_area(sheet)
    x, y, w, h, pw, ph = max(page["images"], key=lambda i: i[4])
    assert (x, y, w, h) == pytest.approx(area, abs=0.01)
    image = max((i.image for i in pypdf.PdfReader(path).pages[0].images), key=lambda i: i.size[0]).convert("RGB")
    assert image.size == (pw, ph)
    spots = [(x + c / pw * w, y + r / ph * h) for c, r in blobs(np.asarray(image))]
    bars = [r for r in page["rects"] if r[1] > y + h and r[3] < 3 and r[2] < 60 and r[0] > 120]
    bar = max(r[0] + r[2] for r in bars) - min(r[0] for r in bars)
    return spots, _crosses(page, area), page["texts"], bar, area


CHANGES = ["logo removed", "taller block", "lower block"]


@pytest.mark.parametrize("hidden", [False, True])
@pytest.mark.parametrize("kind", ["plan", "elevation"])
@pytest.mark.parametrize("change", CHANGES)
def test_a_plate_outlives_the_page_it_was_made_for(doc, tmp_path, monkeypatch, change, kind, hidden):
    """Another room for the view: the targets stay on their crosses and values, 2 m stay 2 m, the bar as long as it says."""
    import math

    from test_print_sheet import view

    real = ps._left_cell

    def taller(*a):
        high, items = real(*a)
        return high + 17.3, items

    centre = (400010.0, 4500020.0) if kind == "plan" else (4.0, 12.0)
    block = ps.TitleBlock("Saggio 1", "Pianta", "Autrice Inventata", "Museo Inventato", "19/12/2026", "EPSG:32633", "mare")
    if change == "logo removed":
        block = dataclasses.replace(block, logos=(str(pp.folder(doc) / _logo_of(doc)),))
    sheet = ps.Sheet(kind=kind, paper="A4", scale=50, centre=centre, block=block, north=0.0 if kind == "plan" else None,
                     show_coordinates=not hidden, legend=_sheet().legend)
    if change == "lower block":
        monkeypatch.setattr(ps, "_left_cell", taller)
    before = ps.drawing_area(sheet)
    (cx, cy), marks = centre, [(centre[0] - 2, centre[1] - 2), (centre[0] + 2, centre[1] + 2)]
    entry = pp.add(doc, sheet, view(sheet, 150, marks), 150, "Di allora", "2026-12-19")
    doc.save()
    doc = ppg.Document.open(doc.path)
    entry = pp.entries(doc)[0]
    if change == "logo removed":
        (pp.folder(doc) / entry["sheet"]["block"]["logos"][0]).unlink()
    monkeypatch.setattr(ps, "_left_cell", taller if change == "taller block" else real)
    now = pp.sheet_of(doc, entry)
    assert abs(ps.drawing_area(now)[3] - before[3]) > 3  # mm: much more than the pixels that are tolerated
    assert pp.resolution_of(doc, entry) == 150 and pp.problems(doc, [entry]) == {}
    spots, crosses, texts, bar, (x, y, w, h) = _measured(pp.write(doc, [entry], tmp_path / "a.pdf"), now)
    assert len(spots) == 2 and spots[1][0] - spots[0][0] == pytest.approx(80, abs=0.2)
    assert spots[0][1] - spots[1][1] == pytest.approx(80, abs=0.2)
    assert bar == pytest.approx(40, abs=0.05) and any(t[0] == "2 m" for t in texts)
    for at, (px, py) in zip(spots, marks):
        assert at == pytest.approx((x + w / 2 + (px - cx) * 20, y + h / 2 + (cy - py) * 20), abs=0.2)
        assert min(math.dist(at, c) for c in crosses) < 0.25
    # the values beside the targets, as they were
    size = ps.VALUE_SIZE
    under = {t[0]: t[1] + ps.text_width(t[0], size) / 2 for t in texts if t[2] > y + h and t[2] < y + h + 6}
    if kind == "plan" and hidden:
        assert not under or not any(t.endswith((" E", " X")) for t in under)  # crosses without values
        return
    names = ("400008", "400012") if kind == "plan" else ("2", "6")
    for at, name in zip(spots, names):
        found = [v for k, v in under.items() if k.split()[0] == name]
        assert found and found[0] == pytest.approx(at[0], abs=0.25), under


def test_the_room_of_a_plate_is_kept_and_compared(doc):
    entry = _bar(doc, 150)
    assert entry["area"] == pytest.approx(ps.drawing_area(_sheet())[2:])
    for wrong in ([entry["area"][0] / 2, entry["area"][1] / 2], [entry["area"][0] + 2, entry["area"][1]]):
        with pytest.raises(ValueError, match="scale"):
            pp.resolution_of(doc, {**entry, "area": wrong})
    for none in (None, 3, [1], ["a", "b"], [0, 5], [float("nan"), 2], [True, True]):
        assert pp.resolution_of(doc, {**entry, "area": none}) == 150  # as a plate of before: the page of today


def test_a_logo_that_is_gone_is_counted(doc):
    name = _logo_of(doc)
    entry = _add(doc, block=ps.TitleBlock("Saggio", logos=(str(pp.folder(doc) / name),)))
    assert pp.lost_logos(doc, entry) == 0
    (pp.folder(doc) / name).write_bytes(b"non un'immagine")
    assert pp.lost_logos(doc, entry) == 1
    (pp.folder(doc) / name).unlink()
    assert pp.lost_logos(doc, entry) == 1 and pp.lost_logos(doc, _add(doc)) == 0


@pytest.mark.parametrize("key, value", [(k, v) for k in ("show_coordinates", "landscape", "grid") for v in ("no", 1, None, [])])
def test_the_switches_of_a_sheet_are_true_or_false(doc, key, value):
    good, bad = _add(doc), _add(doc)
    bad["sheet"][key] = value
    assert pp.entries(doc) == [good] and pp.unreadable(doc) == 1
    with pytest.raises(ValueError, match=key):
        ps.drawing_area(dataclasses.replace(_sheet(), **{key: value}))


def test_a_sheet_that_does_not_say_of_the_coordinates_is_not_read(doc):
    entry = _add(doc)
    del entry["sheet"]["show_coordinates"]  # whether they are to be hidden is not known
    assert pp.entries(doc) == []


def test_a_character_that_cannot_be_written_is_found_before(doc, tmp_path):
    good, name, title = _add(doc, "Buona"), _add(doc, "Nome"), _add(doc, "Titolo")
    name["name"] = "Nome\ud800"
    title["sheet"]["block"]["title"] = "Titolo\udfff"
    found = pp.problems(doc, [good, name, title])
    assert list(found) == [2] and "character" in found[2]  # the name is of the list, it is not written
    found[2].encode("utf-8")
    with pytest.raises(ValueError, match="character"):
        pp.write(doc, [good, title], tmp_path / "a.pdf")
    assert pp.write(doc, [good, name], tmp_path / "b.pdf").exists()


def test_the_pdf_does_not_say_when_it_was_made(doc, tmp_path):
    """The hook of fpdf2 that takes the date away is a private one: it may go with a new version."""
    pypdf = pytest.importorskip("pypdf")
    out = pp.write(doc, [_add(doc), _add(doc)], tmp_path / "a.pdf")
    data, pdf = out.read_bytes(), pypdf.PdfReader(out)
    assert not {"/CreationDate", "/ModDate"} & set(pdf.metadata) and pdf.xmp_metadata is None
    assert b"CreationDate" not in data and b"ModDate" not in data


def test_a_lost_logo_is_logged_once_for_each_plate(doc, tmp_path, caplog):
    Image.new("RGB", (60, 30), (10, 90, 160)).save(tmp_path / "l.png")
    pp.folder(doc).mkdir(parents=True, exist_ok=True)
    names = [pp.add_logo(tmp_path / "l.png", pp.folder(doc)) for _ in range(2)]
    plates = [_add(doc), _add(doc), _add(doc)]
    for entry in plates[:2]:
        entry["sheet"]["block"]["logos"] = list(names)
    (pp.folder(doc) / names[0]).unlink()
    (pp.folder(doc) / names[1]).write_bytes(b"not an image")

    def said():
        out = [r for r in caplog.records if "logo" in r.getMessage() and r.levelname == "WARNING"]
        caplog.clear()
        return len(out)

    caplog.clear()
    assert not pp.problems(doc, plates) and pp.write(doc, plates, tmp_path / "a.pdf").exists()
    assert said() == 2
    from pyarchinit_photogrammetry.io.report import generate_report

    generate_report(doc, tmp_path / "r.html", language="it")
    assert said() == 2
