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
    assert all(kind_of(Path(n), m) == "video" for n in ("a.mp4", "a.WEBM", "a.m4v", "a.mov") for m in ("video", "image"))
    assert kind_of(Path("a.avi"), "video") == "file"  # no browser plays it: a link
    for ext in (".html", ".htm", ".xhtml", ".svg", ".js", ".mjs", ".xml", ".svgz", ".xht", ".xsl", ".xslt", ".shtml",
                ".cjs", ".mht", ".mhtml"):
        assert kind_of(Path("a" + ext.upper()), "image") == "active" and kind_of(Path("a" + ext)) == "active"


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


def test_nothing_is_left_under_full_transparency(tmp_path):
    """What was erased in an image editor is still in the colours of the pixels, for who takes the alpha away."""
    im = Image.new("RGBA", (40, 20), (200, 30, 40, 255))
    im.paste((10, 220, 30, 0), (0, 0, 10, 20))  # erased
    im.paste((10, 20, 230, 1), (10, 0, 20, 20))  # barely seen: not erased
    im.save(tmp_path / "a.png")
    with Image.open(clean_image(tmp_path / "a.png", tmp_path / "b")) as out:
        assert out.mode == "RGBA"
        assert [out.getpixel((x, 5)) for x in (3, 13, 30)] == [(0, 0, 0, 0), (10, 20, 230, 1), (200, 30, 40, 255)]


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
    assert a.items[k] == {"type": "video", "file": "data/2/media/1.mp4", "thumb": None, "caption": "Ripresa",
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


def _film(path: Path, size=(960, 540), frames=20) -> Path:
    """A video of a grey ground that turns lighter; the test is left out where OpenCV has no codec for it."""
    import cv2
    import numpy as np

    film = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, size)
    if not film.isOpened():
        pytest.skip("no codec to write a video")
    for i in range(frames):
        film.write(np.full((size[1], size[0], 3), 40 + 8 * i, np.uint8))
    film.release()
    return path


def test_video_with_its_poster(tmp_path):
    """A video is published as it is and said uncleaned, with a picture of 640 px: PyArchInit's copy, else - that too
    small, or the video itself - a frame of it; without a frame the small thumbnail, or none."""
    film = _film(tmp_path / "giro.mp4")
    large, small = tmp_path / "grande.png", tmp_path / "piccola.png"
    Image.new("RGB", (2000, 1000), (200, 10, 10)).save(large)
    Image.new("RGB", (150, 84), (10, 10, 200)).save(small)
    broken = tmp_path / "rotto.mp4"
    broken.write_bytes(b"\0\0\0\x18ftypmp42")
    att = Attachments(tmp_path / "data", "data", scrub)
    ks = [att.add(_item(n, src, resize=resize, thumb=thumb, mediatype="video", descrizione="Un giro"))
          for n, (src, resize, thumb) in enumerate([(film, large, small), (film, film, small), (broken, None, small),
                                                    (broken, None, None)], 1)]
    assert ks == ["1", "2", "3", "4"]
    item = att.items["1"]
    assert item["type"] == "video" and item["file"] == "data/media/1.mp4" and item["thumb"] == "data/media/1-t.jpg"
    assert [u["type"] for u in att.uncleaned] == ["mp4"] * 4

    def seen(k):
        with Image.open(tmp_path / att.items[k]["thumb"]) as im:
            return im.size, im.convert("RGB").getpixel((im.width // 2, im.height // 2))

    size, colour = seen("1")
    assert size == (640, 320) and colour[0] > 150 and colour[2] < 60
    size, colour = seen("2")
    assert size == (640, 360) and max(colour) - min(colour) < 20      # grey: a frame, not the small blue thumbnail
    size, colour = seen("3")
    assert size == (150, 84) and colour[2] > 150
    assert att.items["4"]["thumb"] is None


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


def test_active_content_by_its_first_bytes(tmp_path):
    """Whatever its extension, a file that starts as HTML, SVG or XML is active content."""
    a = Attachments(tmp_path / "data", "data", scrub)
    heads = {"nota.txt": b"  <!DOCTYPE html><p>x</p>", "disegno.dat": b"<svg xmlns='http://www.w3.org/2000/svg'/>",
             "traccia.kml": b"\xef\xbb\xbf\n<?xml version='1.0'?><kml/>", "foto.jpg": b"<HTML><script>1</script>",
             "senza": b"\r\n<html>"}
    for n, (name, head) in enumerate(heads.items(), 1):
        src = tmp_path / "in" / name
        src.parent.mkdir(exist_ok=True)
        src.write_bytes(head)
        assert a.add(_item(n, src, mediatype="documento")) is None, name
    assert [r["reason"] for r in a.report] == ["active content"] * len(heads)
    assert [r["type"] for r in a.refused] == ["txt", "dat", "kml", "jpg", ""]
    assert not (tmp_path / "data" / "media").exists() or not any((tmp_path / "data" / "media").iterdir())
    plain = tmp_path / "in" / "testo.txt"
    plain.write_bytes(b"Strato di crollo, vedi <html> nel testo")
    assert a.add(_item(99, plain, mediatype="documento")) == "1"


def _hand_pdf(body: bytes) -> bytes:
    """A small PDF written by hand (enough for a scan of its objects, not for a viewer)."""
    return (b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R " + body + b" >>\nendobj\n"
            b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 10 10] /Contents 4 0 R >>\nendobj\n"
            b"4 0 obj\n<< /Length 20 >>\nstream\n/JS /AA BT ET q Q 1\nendstream\nendobj\n"
            b"trailer\n<< /Root 1 0 R >>\n%%EOF\n")


@pytest.mark.parametrize("pypdf_present", [False, True])
def test_pdf_with_scripts_or_actions_left_out(tmp_path, monkeypatch, pypdf_present):
    import zlib

    if pypdf_present:
        pytest.importorskip("pypdf")
    else:
        monkeypatch.setitem(sys.modules, "pypdf", None)
    objstm = zlib.compress(b"5 0 << /S /JavaScript /JS (app.alert(1)) >>")
    bodies = {
        "js": b"/OpenAction << /S /JavaScript /JS (app.alert(1)) >>",
        "aa": b"/AA << /O << /S /GoTo /D [3 0 R /Fit] >> >>",
        "launch": b"/OpenAction << /S /Launch /F (calc.exe) >>",
        "embedded": b"/Names << /EmbeddedFiles << /Names [] >> >>",
        "richmedia": b"/Extra << /Type /RichMedia >>",
        "xfa": b"/AcroForm << /XFA 9 0 R >>",
        "escaped": b"/OpenAction << /S /J#61vaScript >>",
        "objstm": b">>\nendobj\n9 0 obj\n<< /Type /ObjStm /N 1 /First 4 /Filter /FlateDecode /Length "
                  + str(len(objstm)).encode() + b" >>\nstream\n" + objstm + b"\nendstream\nendobj\n10 0 obj\n<<",
    }
    a = Attachments(tmp_path / "data", "data", scrub)
    for n, (name, body) in enumerate(bodies.items(), 1):
        src = tmp_path / "in" / f"{name}.pdf"
        src.parent.mkdir(exist_ok=True)
        src.write_bytes(_hand_pdf(body))
        assert site_media.pdf_active(src), name
        assert a.add(_item(n, src, mediatype="documento", descrizione=name)) is None, name
    assert [r["reason"] for r in a.report] == ["active content"] * len(bodies)
    assert [r["caption"] for r in a.refused] == list(bodies)
    assert not (tmp_path / "data" / "media").exists() or not any((tmp_path / "data" / "media").iterdir())
    # a link to a page of its own (no script, no launch) and names inside a page's content stream are not actions
    plain = tmp_path / "in" / "plain.pdf"
    plain.write_bytes(_hand_pdf(b"/OpenAction [3 0 R /Fit] /PageMode /UseNone"))
    assert not site_media.pdf_active(plain)


def _xmp(text: str) -> bytes:
    return (b'<?xpacket begin=""?><x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://ns.adobe.com/rdf">'
            + text.encode() + b"</rdf:RDF></x:xmpmeta>")


def _pdf_with_photo(tmp_path: Path) -> Path:
    """A PDF (pypdf) showing a JPEG with EXIF (GPS, artist) and a comment, the image with its own XMP, the font
    with XMP, a /PieceInfo on the page, an Info dictionary with an author."""
    import io

    import pypdf
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, \
        StreamObject

    photo = _gps_jpeg(tmp_path / "in" / "foto_pdf.jpg", (64, 48))
    jpeg = photo.read_bytes()
    jpeg = jpeg[:2] + b"\xff\xfe\x00\x0dNome Finto!" + jpeg[2:]  # a COM segment too
    w = pypdf.PdfWriter()
    page = w.add_blank_page(100, 100)

    def meta(text):
        m = DecodedStreamObject()
        m.set_data(_xmp(text))
        m.update({NameObject("/Type"): NameObject("/Metadata"), NameObject("/Subtype"): NameObject("/XML")})
        return w._add_object(m)

    img = StreamObject()
    img._data = jpeg
    img.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
                NameObject("/Width"): NumberObject(64), NameObject("/Height"): NumberObject(48),
                NameObject("/ColorSpace"): NameObject("/DeviceRGB"), NameObject("/BitsPerComponent"): NumberObject(8),
                NameObject("/Filter"): ArrayObject([NameObject("/DCTDecode")]),
                NameObject("/Metadata"): meta("Nome Finto immagine")})
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica"),
                             NameObject("/Metadata"): meta("Nome Finto font")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): w._add_object(img)}),
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): w._add_object(font)})})
    page[NameObject("/PieceInfo")] = DictionaryObject({NameObject("/App"): DictionaryObject(
        {NameObject("/Private"): meta("Nome Finto privato")})})
    content = DecodedStreamObject()
    content.set_data(b"q 64 0 0 48 0 0 cm /Im0 Do Q")
    page[NameObject("/Contents")] = w._add_object(content)
    w._root_object[NameObject("/Metadata")] = meta("Nome Finto documento")
    w.add_metadata({"/Author": "Nome Finto", "/Creator": "Programma Finto"})
    out = io.BytesIO()
    w.write(out)
    src = tmp_path / "in" / "con_foto.pdf"
    src.write_bytes(out.getvalue())
    raw = src.read_bytes()
    assert raw.count(b"Nome Finto") >= 6 and b"Exif" in raw and b"/Metadata" in raw
    return src


def test_pdf_deep_clean(tmp_path):
    pytest.importorskip("pypdf")
    import io

    import pypdf

    src = _pdf_with_photo(tmp_path)
    dst = tmp_path / "pulito.pdf"
    assert clean_pdf(src, dst)
    raw = dst.read_bytes()
    for leak in (b"Nome Finto", b"Programma Finto", b"Exif", b"/Metadata", b"/PieceInfo", b"http://ns.adobe.com",
                 b"xmpmeta", b"/Author"):
        assert leak not in raw, leak
    reader = pypdf.PdfReader(dst)
    image = reader.pages[0]["/Resources"]["/XObject"]["/Im0"].get_object()
    with Image.open(io.BytesIO(image._data)) as im, Image.open(tmp_path / "in" / "foto_pdf.jpg") as before:
        assert im.size == (64, 48) and im.tobytes() == before.tobytes()  # the image data untouched
    a = Attachments(tmp_path / "data", "data", scrub)
    a.add(_item(1, src, mediatype="documento"))
    assert a.report[0]["cleaned"] and not a.uncleaned


def test_pdf_not_verified_is_named(tmp_path, monkeypatch):
    """When the scrubbing leaves something the check finds, the PDF is published as it is and named."""
    pytest.importorskip("pypdf")
    src = _pdf_with_photo(tmp_path)
    monkeypatch.setattr(site_media, "_strip_jpeg", lambda data: data)
    assert not clean_pdf(src, tmp_path / "x.pdf") and not (tmp_path / "x.pdf").exists()
    a = Attachments(tmp_path / "data", "data", scrub)
    a.add(_item(1, src, mediatype="documento", descrizione="Con foto"))
    assert a.uncleaned == [{"type": "pdf", "caption": "Con foto", "file": "data/media/1.pdf"}]


def test_colour_profile_converted_to_srgb(tmp_path, monkeypatch):
    from PIL import ImageCms

    src = tmp_path / "in" / "profilo.jpg"
    src.parent.mkdir()
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.new("RGB", (40, 30), (200, 100, 50)).save(src, quality=95, icc_profile=icc)
    calls = []
    real = ImageCms.profileToProfile

    def spy(im, inp, out, **kw):
        calls.append(kw.get("outputMode"))
        return real(im, inp, out, **kw)

    monkeypatch.setattr(ImageCms, "profileToProfile", spy)
    out = clean_image(src, tmp_path / "out" / "1")
    assert calls == ["RGB"]
    with Image.open(out) as im:
        assert "icc_profile" not in im.info and all(abs(x - y) <= 4 for x, y in zip(im.getpixel((5, 5)), (200, 100, 50)))
    monkeypatch.setattr(ImageCms, "profileToProfile", lambda *a, **k: (_ for _ in ()).throw(ImageCms.PyCMSError("x")))
    out = clean_image(src, tmp_path / "out" / "2")  # a profile that cannot be applied: dropped, the image goes on
    with Image.open(out) as im:
        assert "icc_profile" not in im.info


def test_sixteen_bit_grey(tmp_path):
    import numpy as np

    src = tmp_path / "in" / "grigio16.png"
    src.parent.mkdir()
    Image.fromarray(np.full((20, 30), 4000, dtype=np.uint16)).save(src)
    with Image.open(clean_image(src, tmp_path / "out" / "1")) as im:
        assert abs(im.getpixel((3, 3))[0] - 4000 // 257) <= 1
    tif = tmp_path / "in" / "grigio16.tif"
    Image.fromarray(np.full((20, 30), 65535, dtype=np.uint16)).save(tif)
    with Image.open(clean_image(tif, tmp_path / "out" / "2")) as im:
        assert im.getpixel((3, 3))[0] >= 254


def test_unreadable_original_falls_back_to_its_copy(tmp_path):
    heic = tmp_path / "in" / "telefono.heic"
    heic.parent.mkdir()
    heic.write_bytes(b"\x00\x00\x00\x18ftypheic" + os.urandom(500))
    resize = _gps_jpeg(tmp_path / "pa" / "resize" / "telefono_r.jpg", (800, 600))
    a = Attachments(tmp_path / "data", "data", scrub)
    k = a.add(_item(1, heic, resize=resize))
    assert k == "1" and a.report[0]["source"] == "resize" and a.report[0]["reason"] is None and not a.refused
    assert b"Exif" not in (tmp_path / "data" / "media" / "1.jpg").read_bytes()


def test_copy_that_fails_has_its_reason(tmp_path, monkeypatch):
    src = tmp_path / "in" / "video.mp4"
    src.parent.mkdir()
    src.write_bytes(b"\x00\x00\x00\x18ftypmp42")

    def refuse(a, b):
        raise PermissionError("denied")

    monkeypatch.setattr(site_media.shutil, "copyfile", refuse)
    a = Attachments(tmp_path / "data", "data", scrub)
    assert a.add(_item(1, src, mediatype="video")) is None
    assert a.report[0]["reason"] == "file not readable" and not list((tmp_path / "data" / "media").iterdir())


@pytest.mark.parametrize("fmt", ["PNG", "WEBP", "TIFF"])
def test_other_formats_without_metadata(tmp_path, fmt):
    from PIL import PngImagePlugin

    src = tmp_path / "in" / f"foto.{fmt.lower()}"
    src.parent.mkdir()
    im = Image.new("RGB", (300, 200), (90, 160, 30))
    im.paste((5, 5, 5), (0, 0, 150, 50))
    exif = Image.Exif()
    exif[0x013B] = "Nome Finto"
    exif[0x0112] = 6
    exif[0x8825] = {1: "N", 2: (41.0, 53.0, 0.0)}
    kw = {"exif": exif.tobytes()}
    if fmt == "PNG":
        info = PngImagePlugin.PngInfo()
        info.add_text("Author", "Nome Finto")
        info.add_itxt("XML:com.adobe.xmp", _xmp("Nome Finto").decode())
        kw["pnginfo"] = info
    else:
        kw["xmp"] = _xmp("Nome Finto")
    im.save(src, fmt, **kw)
    assert b"Nome Finto" in src.read_bytes()
    out = clean_image(src, tmp_path / "out" / "1")
    raw = out.read_bytes()
    assert b"Nome Finto" not in raw and b"Exif" not in raw and b"ns.adobe.com" not in raw
    with Image.open(out) as im:
        assert im.size == (200, 300) and dict(im.getexif()) == {}
        assert im.getpixel((im.width - 3, 3))[0] < 60  # oriented


def test_decompression_bomb_warning_refused(tmp_path, monkeypatch):
    src = _gps_jpeg(tmp_path / "in" / "grande.jpg", (400, 300))
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100_000)  # 120000 px: over the cap, under twice the cap
    with pytest.raises(ValueError):
        clean_image(src, tmp_path / "out" / "1")
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())


def _pdf_with(tmp_path: Path, name: str, build) -> Path:
    import io

    import pypdf

    w = pypdf.PdfWriter()
    page = w.add_blank_page(100, 100)
    build(w, page)
    out = io.BytesIO()
    w.write(out)
    path = tmp_path / "in" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(out.getvalue())
    return path


def _annotated(w, page):
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, RectangleObject, TextStringObject

    note = DictionaryObject({NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Text"),
                             NameObject("/Rect"): RectangleObject([0, 0, 10, 10]),
                             NameObject("/Contents"): TextStringObject("Crollo del muro"),
                             NameObject("/T"): TextStringObject("Nome Finto"),
                             NameObject("/RC"): TextStringObject("<body><p>Nome Finto scrive</p></body>")})
    note_ref = w._add_object(note)
    popup = DictionaryObject({NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Popup"),
                              NameObject("/Rect"): RectangleObject([10, 10, 50, 50]), NameObject("/Parent"): note_ref,
                              NameObject("/T"): TextStringObject("Nome Finto")})
    popup_ref = w._add_object(popup)
    note[NameObject("/Popup")] = popup_ref
    page[NameObject("/Annots")] = ArrayObject([note_ref, popup_ref])


def test_pdf_annotation_authors_removed(tmp_path):
    pytest.importorskip("pypdf")
    import pypdf

    src = _pdf_with(tmp_path, "note.pdf", _annotated)
    assert src.read_bytes().count(b"Nome Finto") >= 3
    dst = tmp_path / "pulito.pdf"
    assert clean_pdf(src, dst)
    assert b"Nome Finto" not in dst.read_bytes()
    annots = [a.get_object() for a in pypdf.PdfReader(dst).pages[0]["/Annots"]]
    assert [str(a["/Subtype"]) for a in annots] == ["/Text", "/Popup"]
    assert all("/T" not in a and "/RC" not in a for a in annots)
    assert annots[0]["/Contents"] == "Crollo del muro"  # the note itself stays


def test_pdf_annotation_authors_checked(tmp_path, monkeypatch):
    """An author left in a note by the scrubbing fails the check: published as it is and named."""
    pytest.importorskip("pypdf")
    src = _pdf_with(tmp_path, "note.pdf", _annotated)
    monkeypatch.setattr(site_media, "ANNOTATION_PEOPLE", ())
    assert not clean_pdf(src, tmp_path / "x.pdf") and not (tmp_path / "x.pdf").exists()


def test_pdf_with_jpeg2000_is_named(tmp_path):
    pytest.importorskip("pypdf")
    from pypdf.generic import DictionaryObject, NameObject, NumberObject, StreamObject

    def jpx(w, page):
        img = StreamObject()
        img._data = b"\x00\x00\x00\x0cjP  \r\n\x87\n" + b"\x00" * 64
        img.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
                    NameObject("/Width"): NumberObject(4), NameObject("/Height"): NumberObject(4),
                    NameObject("/Filter"): NameObject("/JPXDecode")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject(
            {NameObject("/Im0"): w._add_object(img)})})

    src = _pdf_with(tmp_path, "jpx.pdf", jpx)
    assert not clean_pdf(src, tmp_path / "x.pdf") and not (tmp_path / "x.pdf").exists()
    a = Attachments(tmp_path / "data", "data", scrub)
    a.add(_item(1, src, mediatype="documento", descrizione="Con JPEG 2000"))
    assert a.uncleaned == [{"type": "pdf", "caption": "Con JPEG 2000", "file": "data/media/1.pdf"}]


@pytest.mark.parametrize("group", [
    (".kml", ".kmz", ".gpx", ".gml", ".qgs", ".qgz"),  # GIS data
    (".dae", ".x3d"),  # 3D scenes
    (".xsd", ".rss", ".atom", ".rdf", ".owl", ".xspf"),  # schemas, feeds, ontologies, playlists
])
def test_xml_data_files_left_out(tmp_path, group):
    """XML data files are active content whatever their first bytes (a browser renders XML and runs XHTML script in
    it): left out and listed, even without an ``<?xml`` declaration."""
    a = Attachments(tmp_path / "data", "data", scrub)
    for n, ext in enumerate(group, 1):
        assert kind_of(Path(f"a{ext.upper()}")) == "active", ext
        src = tmp_path / "in" / f"dati{ext}"
        src.parent.mkdir(exist_ok=True)
        src.write_bytes(b"PK\x03\x04 zip" if ext in (".kmz", ".qgz") else b"<root><h:script xmlns:h='x'/></root>")
        assert a.add(_item(n, src, mediatype="documento", descrizione=f"d{n}")) is None, ext
    assert [r["reason"] for r in a.report] == ["active content"] * len(group)
    assert [r["type"] for r in a.refused] == [e.lstrip(".") for e in group]


def test_any_markup_head_is_active(tmp_path):
    """A head that starts with ``<`` and a letter, ``?`` or ``!`` is markup a browser may run: XML of any root."""
    a = Attachments(tmp_path / "data", "data", scrub)
    heads = {"traccia.txt": b"<kml xmlns='http://www.opengis.net/kml/2.2'><h:script/></kml>",
             "percorso.dat": b"\xef\xbb\xbf  <gpx version='1.1'/>", "nota.txt": b"<!ENTITY x 'y'>",
             "pi.txt": b"<?xml-stylesheet href='a'?>"}
    for n, (name, head) in enumerate(heads.items(), 1):
        src = tmp_path / "in" / name
        src.parent.mkdir(exist_ok=True)
        src.write_bytes(head)
        assert site_media.looks_active(src), name
        assert a.add(_item(n, src, mediatype="documento")) is None, name
    for n, body in enumerate((b"< 3 m di profondita'", b"<= 2 cm", b"<1> prima riga"), 50):
        src = tmp_path / "in" / f"testo{n}.txt"
        src.write_bytes(body)
        assert not site_media.looks_active(src), body


def test_viewer_never_links_an_active_type():
    """The viewer's deny-list (records.js ``ACTIVE``) covers every extension the build leaves out."""
    import re
    js = (Path(site_media.__file__).parents[1] / "web" / "app" / "records.js").read_text(encoding="utf-8")
    pattern = re.search(r"const ACTIVE = /(.+)/i;", js).group(1)
    for ext in site_media.ACTIVE_TYPES:
        assert re.search(pattern, f"data/media/1{ext.upper()}", re.I), ext
    assert not re.search(pattern, "data/media/1.pdf", re.I) and not re.search(pattern, "data/media/1.jpg", re.I)


def test_huge_pdf_checked_only_under_the_cap(tmp_path, monkeypatch):
    """A PDF over the cap is never read whole (left out by its size); a PDF that cannot be read for memory or any
    error of the system is left out with a reason and the build goes on."""
    a = Attachments(tmp_path / "data", "data", scrub)
    huge = _sparse(tmp_path / "in" / "enorme.pdf", R2_PUT_BYTES + 1_000_000, b"%PDF-1.7\n")

    def no_read(*args, **kwargs):
        raise AssertionError("read before the size check")
    monkeypatch.setattr(site_media, "pdf_active", no_read)
    assert a.add(_item(1, huge, mediatype="documento")) is None
    assert a.report[-1]["reason"] == "over 315 MB"

    small = tmp_path / "in" / "piccolo.pdf"
    small.write_bytes(b"%PDF-1.7\n%%EOF\n")
    for n, error in enumerate((MemoryError, PermissionError), 2):
        def fail(*args, error=error, **kwargs):
            raise error()
        monkeypatch.setattr(site_media, "pdf_active", fail)
        assert a.add(_item(n, small, mediatype="documento")) is None
        assert a.report[-1]["reason"] == "file not readable"
    assert not a.items


def test_pdf_active_reads_a_bounded_amount(tmp_path, monkeypatch):
    """pdf_active refuses (MemoryError, caught by the build) a file over the cap instead of reading it whole."""
    big = _sparse(tmp_path / "grande.pdf", 4096, b"%PDF-1.7\n")
    monkeypatch.setattr(site_media, "R2_PUT_BYTES", 1024)
    with pytest.raises(MemoryError):
        site_media.pdf_active(big)
