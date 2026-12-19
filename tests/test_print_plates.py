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
    small = np.full((h - 6, w + 4, 3), 200, np.uint8)
    small[:, w // 2 + 2] = (255, 0, 0)  # the middle
    Image.fromarray(small).save(path)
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
