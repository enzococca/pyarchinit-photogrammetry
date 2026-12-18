"""Attachments of a published site (io.site_media): copies without their metadata, under the caps of the site."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from PIL import Image

from pyarchinit_photogrammetry.io import site_media
from pyarchinit_photogrammetry.io.site import _scrub
from pyarchinit_photogrammetry.io.site_media import Attachments, clean_image, clean_pdf, kind_of
from pyarchinit_photogrammetry.io.site_publish import PAGES_FILE_BYTES, R2_PUT_BYTES

ROOTS = [str(Path.home())]


def scrub(text):
    return _scrub(text, ROOTS)


def _gps_jpeg(path: Path, size=(3000, 2000)) -> Path:
    """A JPEG with an artist, a GPS position, an orientation of 6 (rotated 90 degrees) and an XMP packet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", size, (200, 120, 40))
    im.paste((10, 10, 10), (0, 0, size[0] // 2, size[1] // 4))  # a mark: the top-left corner is dark
    exif = Image.Exif()
    exif[0x013B] = "Nome Finto"
    exif[0x0112] = 6
    exif[0x8825] = {1: "N", 2: (41.0, 53.0, 0.0), 3: "E", 4: (12.0, 29.0, 0.0)}
    xmp = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://ns.adobe.com/x"/></x:xmpmeta>'
    im.save(path, "JPEG", exif=exif.tobytes(), xmp=xmp)
    raw = path.read_bytes()
    assert b"Exif" in raw and b"Nome Finto" in raw and b"http://ns.adobe.com" in raw
    return path


def _item(id_media, original=None, *, resize=None, thumb=None, remote=False, descrizione=None, mediatype="image",
          filepath=None):
    return {"id_media": id_media, "filepath": filepath or (str(original) if original else None),
            "filetype": None, "mediatype": mediatype, "descrizione": descrizione,
            "original": original, "resize": resize, "thumb": thumb, "remote": remote}


def _sparse(path: Path, size: int, head: bytes = b"") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(head)
        fh.truncate(size)
    return path


def test_kind_of():
    assert kind_of(Path("a.JPG")) == "image" and kind_of(Path("a.heic")) == "image"
    assert kind_of(Path("a.bin"), "Immagine") == "image" and kind_of(Path("a"), "image/png") == "image"
    assert kind_of(Path("a.dat"), "FOTO") == "image"
    assert kind_of(Path("a.pdf")) == "pdf" and kind_of(Path("a.PDF"), "image") == "pdf"
    assert kind_of(Path("a.mp4"), "video") == "file"
    for ext in (".html", ".htm", ".xhtml", ".svg", ".js", ".mjs", ".xml"):
        assert kind_of(Path("a" + ext.upper()), "image") == "active"


def test_image_without_metadata(tmp_path):
    src = _gps_jpeg(tmp_path / "in" / "foto.jpg")
    out = clean_image(src, tmp_path / "out" / "1")
    assert out == tmp_path / "out" / "1.jpg"
    raw = out.read_bytes()
    assert b"Exif" not in raw and b"http://ns.adobe.com" not in raw and b"Nome Finto" not in raw
    with Image.open(out) as im:
        assert dict(im.getexif()) == {}
        assert im.size == (1365, 2048)  # rotated: portrait, long side 2048
        assert "icc_profile" not in im.info and "exif" not in im.info
        assert im.getpixel((im.width - 5, 5))[0] < 60  # the dark corner went to the top right
    small = clean_image(src, tmp_path / "out" / "1-t", side=site_media.THUMB_SIDE)
    with Image.open(small) as im:
        assert max(im.size) == 256

    # never enlarged; a PNG with transparency stays a PNG with transparency
    png = tmp_path / "in" / "trasp.png"
    Image.new("RGBA", (300, 100), (255, 0, 0, 0)).save(png, pnginfo=None)
    out = clean_image(png, tmp_path / "out" / "2")
    assert out.suffix == ".png"
    with Image.open(out) as im:
        assert im.mode == "RGBA" and im.size == (300, 100) and im.getpixel((0, 0))[3] == 0
    assert clean_image(png, tmp_path / "out" / "2-t", side=256).suffix == ".png"

    # through Attachments: published image and thumbnail
    a = Attachments(tmp_path / "site" / "data", "data", scrub)
    k = a.add(_item(7, src))
    assert k == "1" and a.items[k]["type"] == "image"
    assert a.items[k]["file"] == "data/media/1.jpg" and a.items[k]["thumb"] == "data/media/1-t.jpg"
    with Image.open(tmp_path / "site" / "data" / "media" / "1-t.jpg") as im:
        assert max(im.size) == 256
    assert a.report[0]["cleaned"] and a.report[0]["source"] == "original" and not a.uncleaned


def test_pdf_without_author(tmp_path):
    pytest.importorskip("pypdf")
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_author("Nome Finto")
    pdf.set_creator("Programma Finto")
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    pdf.cell(text="Relazione di scavo")
    src = tmp_path / "in" / "relazione.pdf"
    src.parent.mkdir()
    pdf.output(str(src))
    assert b"Nome Finto" in src.read_bytes()

    dst = tmp_path / "out.pdf"
    assert clean_pdf(src, dst)
    raw = dst.read_bytes()
    assert b"/Author" not in raw and b"Nome Finto" not in raw and b"Programma Finto" not in raw
    assert b"/Metadata" not in raw and b"/Info" not in raw

    import pypdf
    assert len(pypdf.PdfReader(dst).pages) == 1

    a = Attachments(tmp_path / "data", "data", scrub)
    k = a.add(_item(1, src, mediatype="documento"))
    assert a.items[k]["type"] == "pdf" and a.items[k]["file"] == "data/media/1.pdf" and a.items[k]["thumb"] is None
    assert a.report[0]["cleaned"] and not a.uncleaned

    # an encrypted PDF is not rewritten
    w = pypdf.PdfWriter()
    w.add_blank_page(100, 100)
    w.encrypt("segreta")
    locked = tmp_path / "in" / "chiuso.pdf"
    with open(locked, "wb") as fh:
        w.write(fh)
    assert not clean_pdf(locked, tmp_path / "chiuso.pdf") and not (tmp_path / "chiuso.pdf").exists()
    broken = tmp_path / "in" / "rotto.pdf"
    broken.write_bytes(b"%PDF-1.4\nnot really")
    assert not clean_pdf(broken, tmp_path / "rotto.pdf") and not (tmp_path / "rotto.pdf").exists()


def test_pdf_without_pypdf_is_listed(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdf", None)  # import pypdf raises ImportError
    src = tmp_path / "in" / "relazione.pdf"
    src.parent.mkdir()
    src.write_bytes(b"%PDF-1.4\n% Nome Finto\n%%EOF\n")
    assert not clean_pdf(src, tmp_path / "x.pdf") and not (tmp_path / "x.pdf").exists()
    a = Attachments(tmp_path / "data", "data", scrub)
    k = a.add(_item(3, src, descrizione="Relazione"))
    assert (tmp_path / "data" / "media" / f"{k}.pdf").read_bytes() == src.read_bytes()
    assert a.uncleaned == [{"type": "pdf", "caption": "Relazione", "file": "data/media/1.pdf"}]
    assert not a.report[0]["cleaned"]


def test_files_by_size(tmp_path):
    a = Attachments(tmp_path / "data", "data/2", scrub)
    mp4 = tmp_path / "in" / "Video.MP4"
    mp4.parent.mkdir()
    mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64)
    k = a.add(_item(1, mp4, mediatype="video", descrizione="Ripresa"))
    assert a.items[k] == {"type": "file", "file": "data/2/media/1.mp4", "thumb": None, "caption": "Ripresa",
                          "bytes": mp4.stat().st_size}
    assert a.uncleaned == [{"type": "mp4", "caption": "Ripresa", "file": "data/2/media/1.mp4"}]

    big = _sparse(tmp_path / "in" / "grande.zip", PAGES_FILE_BYTES + 2**20, b"PK\x03\x04")
    k = a.add(_item(2, big, mediatype="archivio"))
    assert (tmp_path / "data" / "media" / f"{k}.zip").stat().st_size == big.stat().st_size
    assert a.report[-1]["reason"] == "over 25 MiB" and a.report[-1]["bytes"] == big.stat().st_size

    huge = _sparse(tmp_path / "in" / "enorme.las", R2_PUT_BYTES + 1_000_000)
    assert a.add(_item(3, huge, mediatype="nuvola")) is None
    assert a.report[-1]["reason"] == "over 315 MB" and a.report[-1]["label"] == "Attachment 3"
    assert sorted(p.name for p in (tmp_path / "data" / "media").iterdir()) == ["1.mp4", "2.zip"]

    info = a.write()
    assert info == {"url": "data/2/media.json", "count": 2,
                    "bytes": mp4.stat().st_size + big.stat().st_size}
    assert json.loads((tmp_path / "data" / "media.json").read_text())["media"]["2"]["file"] == "data/2/media/2.zip"


def test_fallbacks_reported(tmp_path):
    resize = _gps_jpeg(tmp_path / "pa" / "resize" / "x_r.jpg", (800, 600))
    thumb = _gps_jpeg(tmp_path / "pa" / "thumb" / "x_t.jpg", (150, 100))
    a = Attachments(tmp_path / "data", "data", scrub)
    k1 = a.add(_item(1, None, resize=resize, thumb=thumb, filepath=str(tmp_path / "persa.jpg")))
    k2 = a.add(_item(2, None, thumb=thumb, filepath=str(tmp_path / "persa2.jpg")))
    assert a.add(_item(3, None, remote=True, filepath="s3://archivio/remota.jpg")) is None
    assert a.add(_item(4, None, filepath=str(tmp_path / "persa3.pdf"), mediatype="documento")) is None
    # a PDF with only its thumbnail in PyArchInit: not published (a PDF needs its original)
    assert a.add(_item(5, None, thumb=thumb, filepath=str(tmp_path / "persa4.pdf"), mediatype="documento")) is None
    assert [r["source"] for r in a.report[:2]] == ["resize", "thumb"]
    assert [r["reason"] for r in a.report[2:]] == ["remote", "missing", "missing"]
    with Image.open(tmp_path / "data" / "media" / f"{k1}.jpg") as im:
        assert max(im.size) == 800 and dict(im.getexif()) == {}
    assert (tmp_path / "data" / "media" / f"{k2}.jpg").exists()
    for f in (tmp_path / "data" / "media").iterdir():
        assert b"Exif" not in f.read_bytes()
    assert not a.refused  # remote and missing are reported, not listed as refused


def test_pdf_thumbnail_from_pyarchinit(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdf", None)
    src = tmp_path / "in" / "r.pdf"
    src.parent.mkdir()
    src.write_bytes(b"%PDF-1.4\n%%EOF\n")
    thumb = _gps_jpeg(tmp_path / "pa" / "thumb" / "r_t.jpg", (150, 200))
    a = Attachments(tmp_path / "data", "data", scrub)
    k = a.add(_item(1, src, thumb=thumb, mediatype="documento"))
    assert a.items[k]["thumb"] == "data/media/1-t.jpg"
    assert b"Exif" not in (tmp_path / "data" / "media" / "1-t.jpg").read_bytes()


def test_one_file_per_media_however_many_nodes(tmp_path):
    src = _gps_jpeg(tmp_path / "in" / "a.jpg", (400, 300))
    a = Attachments(tmp_path / "data", "data", scrub)
    first = a.add(_item(9, src))
    assert a.add(_item(9, src)) == first == "1"
    assert a.add(_item(4, src)) == "2"
    assert len(a.items) == 2 and len(a.report) == 2
    assert sorted(p.name for p in (tmp_path / "data" / "media").iterdir()) == ["1-t.jpg", "1.jpg", "2-t.jpg",
                                                                              "2.jpg"]
    # an id left out stays left out, reported once
    gone = _item(11, None, remote=True, filepath="s3://x/y.jpg")
    assert a.add(gone) is None and a.add(gone) is None and len(a.report) == 3


def test_an_image_that_cannot_be_cleaned_is_left_out(tmp_path, monkeypatch):
    noise = tmp_path / "in" / "rumore.jpg"
    noise.parent.mkdir()
    noise.write_bytes(os.urandom(2000) + b"GPS" + os.urandom(2000))
    heic = tmp_path / "in" / "telefono.heic"
    heic.write_bytes(b"\x00\x00\x00\x18ftypheic" + os.urandom(500))
    big = _gps_jpeg(tmp_path / "in" / "grande.jpg", (400, 300))

    with pytest.raises(ValueError):
        clean_image(noise, tmp_path / "x" / "n")
    assert not (tmp_path / "x").exists() or not any((tmp_path / "x").iterdir())

    a = Attachments(tmp_path / "data", "data", scrub)
    assert a.add(_item(1, noise, descrizione="Rumore")) is None
    assert a.add(_item(2, heic)) is None
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)
    assert a.add(_item(3, big)) is None
    assert [r["reason"] for r in a.report] == ["image not readable"] * 3
    assert a.refused == [{"type": "jpg", "caption": "Rumore", "reason": "image not readable"},
                         {"type": "heic", "caption": None, "reason": "image not readable"},
                         {"type": "jpg", "caption": None, "reason": "image not readable"}]
    media = tmp_path / "data" / "media"
    assert not media.exists() or not any(media.iterdir())
    assert a.items == {} and a.write() is None and not (tmp_path / "data" / "media.json").exists()


def test_active_content_left_out(tmp_path):
    a = Attachments(tmp_path / "data", "data", scrub)
    for n, ext in enumerate((".html", ".svg", ".js", ".xml"), 1):
        src = tmp_path / "in" / f"pagina{ext}"
        src.parent.mkdir(exist_ok=True)
        src.write_text("<script>alert(1)</script>")
        assert a.add(_item(n, src, mediatype="image" if ext == ".svg" else "documento", descrizione=f"d{n}")) is None
    assert [r["reason"] for r in a.report] == ["active content"] * 4
    assert a.refused == [{"type": t, "caption": f"d{n}", "reason": "active content"}
                         for n, t in enumerate(("html", "svg", "js", "xml"), 1)]
    assert not (tmp_path / "data" / "media").exists() or not any((tmp_path / "data" / "media").iterdir())


def test_no_original_name_or_path(tmp_path):
    src = _gps_jpeg(tmp_path / "in" / "Mario_Rossi_scavo.jpg", (300, 200))
    doc = tmp_path / "in" / "Mario_Rossi_note.DOCX"
    doc.write_bytes(b"PK\x03\x04 Mario")
    a = Attachments(tmp_path / "data", "data", scrub)
    k = a.add(_item(1, src, descrizione=str(Path.home() / "a.jpg")))
    k2 = a.add(_item(2, doc, mediatype="documento", descrizione="   "))
    assert (k, k2) == ("1", "2")
    assert a.items[k]["caption"] == "a.jpg" and a.items[k2]["caption"] is None
    assert a.report[1]["label"] == "Attachment 2"
    assert sorted(p.name for p in (tmp_path / "data" / "media").iterdir()) == ["1-t.jpg", "1.jpg", "2.docx"]
    a.write()
    text = (tmp_path / "data" / "media.json").read_text()
    assert "Mario" not in text and str(Path.home()) not in text and str(tmp_path) not in text
    assert "Mario" not in json.dumps(a.report) and "Mario" not in json.dumps(a.uncleaned)


def test_never_writes_beside_the_originals(tmp_path):
    src = _gps_jpeg(tmp_path / "in" / "a.jpg", (300, 200))
    before = sorted(p.name for p in src.parent.iterdir())
    mtime = src.stat().st_mtime_ns
    a = Attachments(tmp_path / "data", "data", scrub)
    a.add(_item(1, src))
    a.write()
    assert sorted(p.name for p in src.parent.iterdir()) == before and src.stat().st_mtime_ns == mtime
