"""The attachments of a published site: the files PyArchInit links to the records, turned into files a site can carry.

Every image is re-encoded (Pillow) with its orientation applied, its colours converted to sRGB and without EXIF, XMP,
IPTC, GPS or a colour profile, its long side at most :data:`IMAGE_SIDE` (never enlarged), with a thumbnail of
:data:`THUMB_SIDE` (a video: :data:`POSTER_SIDE`, :func:`poster`); an image Pillow cannot open or re-encode is left out (its position could not be removed), never
published as it is (its resized copy in PyArchInit is used instead when there is one). A PDF is rewritten (pypdf)
without its Info dictionary, without the XMP of any object and with the EXIF/XMP/IPTC/comments of its JPEG images
removed, and the result is checked; one that cannot be rewritten or checked (pypdf missing, encrypted, broken) and
every other file (video, office files, archives, 3D) is published as it is and listed in
:attr:`Attachments.uncleaned` - the consent window names them as "metadata not removed". Active content - the
types of :data:`ACTIVE_TYPES`, a file whose first bytes are HTML, SVG or XML whatever its name, a PDF with scripts,
actions or embedded files (:func:`pdf_active`) - would run on the address of the site or in its reader: it is left
out and listed in :attr:`Attachments.refused`, with the images that cannot be read.

A published file is named by a sequential number (``media/<k>.<ext>``), never by its original name or path; its
caption is the ``descrizione`` of the media with the paths of the computer removed (``scrub``). Files over
:data:`~.site_publish.PAGES_FILE_BYTES` are written and reported; files over :data:`~.site_publish.R2_PUT_BYTES`
are left out. The originals are only read: everything is written under the folder of the site.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import warnings
import zlib
from pathlib import Path

from .site_publish import PAGES_FILE_BYTES, R2_PUT_BYTES, VIDEO_TYPES

IMAGE_SIDE = 2048
THUMB_SIDE = 256
POSTER_SIDE = 640  # of a video: its tile and what is seen before it plays
POSTER_LEAST = 320  # a preview of PyArchInit smaller than this is not enough for a poster
QUALITY = 85
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp", ".gif", ".heic", ".heif", ".avif", ".dng",
               ".cr2", ".cr3", ".nef", ".arw", ".orf", ".raf", ".rw2")
ACTIVE_TYPES = (".html", ".htm", ".xhtml", ".xht", ".shtml", ".mht", ".mhtml", ".svg", ".svgz", ".js", ".mjs", ".cjs",
                ".xml", ".xsl", ".xslt",
                # XML data: a browser renders them as XML and runs the XHTML script in them (zipped ones too: .kmz
                # holds a .kml, .qgz a .qgs)
                ".kml", ".kmz", ".gpx", ".gml", ".qgs", ".qgz", ".dae", ".x3d", ".xsd", ".rss", ".atom", ".rdf",
                ".owl", ".xspf")
# names that make a PDF run something: scripts, actions on opening or on events, programs, embedded files, forms
PDF_ACTIVE_NAMES = frozenset({b"JS", b"JavaScript", b"AA", b"Launch", b"EmbeddedFile", b"EmbeddedFiles",
                              b"RichMedia", b"XFA"})
_IMAGE_MEDIATYPES = ("immagine", "foto")


def kind_of(path, mediatype=None) -> str:
    """``"active"`` for :data:`ACTIVE_TYPES` (any case, whatever the media type says); ``"pdf"`` for ``.pdf`` (before
    the media type: a PDF given the type of an image is still a PDF); ``"video"`` for :data:`~.site_publish
    .VIDEO_TYPES`, what a browser plays in the page (before the media type too); ``"image"`` for :data:`IMAGE_TYPES` or a media
    type that starts with ``image`` or is ``Immagine``/``foto`` (whether Pillow can open it or not); else
    ``"file"``. By the name only: :func:`looks_active` and :func:`pdf_active` read the file."""
    ext = Path(str(path or "")).suffix.lower()
    if ext in ACTIVE_TYPES:
        return "active"
    if ext == ".pdf":
        return "pdf"
    if ext in VIDEO_TYPES:
        return "video"
    kind = str(mediatype or "").strip().lower()
    if ext in IMAGE_TYPES or kind.startswith("image") or kind in _IMAGE_MEDIATYPES:
        return "image"
    return "file"


def looks_active(path) -> bool:
    """Whether the file ``path`` starts as markup (HTML, SVG, XML of any root): after a byte order mark (UTF-8 or
    UTF-16) and blanks, ``<`` followed by a letter, ``?`` or ``!``, whatever its name. False when it cannot be
    read."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(1024)
    except OSError:
        return False
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        head = head.decode("utf-16", errors="ignore").encode("utf-8", errors="ignore")
    head = head.removeprefix(b"\xef\xbb\xbf").lstrip(b" \t\r\n\x0c\x00")
    return head[:1] == b"<" and (head[1:2].isalpha() or head[1:2] in (b"?", b"!"))


_PDF_NAME = re.compile(rb"/([^\s/<>\[\]()%{}]*)")
_PDF_STREAM = re.compile(rb">>\s*stream\r?\n(.*?)endstream", re.S)


def _pdf_names(text: bytes):
    for m in _PDF_NAME.finditer(text):
        name = m.group(1)
        if b"#" in name:  # /J#61vaScript is /JavaScript
            name = re.sub(rb"#([0-9A-Fa-f]{2})", lambda h: bytes([int(h.group(1), 16)]), name)
        yield name


def pdf_active(path) -> bool:
    """Whether the PDF ``path`` holds scripts or actions (:data:`PDF_ACTIVE_NAMES`: ``/JS``, ``/JavaScript``,
    ``/AA``, ``/Launch``, embedded files, rich media, XFA forms; an ``/OpenAction`` counts through the script or
    the program it starts). Reads the bytes, pypdf or not: every dictionary outside the streams, and the compressed
    object streams (``/ObjStm``), where a PDF 1.5 keeps its dictionaries. An object stream that cannot be read
    (encrypted, an unknown filter) cannot be checked: counted as active. A file over
    :data:`~.site_publish.R2_PUT_BYTES` is never read: :class:`MemoryError`."""
    with open(path, "rb") as fh:
        if os.fstat(fh.fileno()).st_size > R2_PUT_BYTES:
            raise MemoryError(f"PDF over {R2_PUT_BYTES} bytes")
        data = fh.read(R2_PUT_BYTES + 1)
    if len(data) > R2_PUT_BYTES:  # grown while read
        raise MemoryError(f"PDF over {R2_PUT_BYTES} bytes")
    pieces, last = [], 0
    for m in _PDF_STREAM.finditer(data):
        head = data[last:m.start()]
        pieces.append(head)
        start = head.rfind(b" obj")
        if b"/ObjStm" in head[start if start >= 0 else 0:]:
            try:
                pieces.append(zlib.decompressobj().decompress(m.group(1).rstrip(b"\r\n")))
            except zlib.error:
                return True
        last = m.end()
    pieces.append(data[last:])
    return any(name in PDF_ACTIVE_NAMES for piece in pieces for name in _pdf_names(piece))


def _remove(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def _eight_bit(im):
    """``im`` with 8 bits a sample: 16-bit (``I;16*``) and 32-bit (``I``) greys scaled from their range (a 16-bit
    range unless a value is over it), floats (``F``) from 0-1 or their largest value."""
    import numpy as np
    from PIL import Image

    if not (im.mode.startswith("I") or im.mode == "F"):
        return im
    a = np.asarray(im).astype(np.float64)
    top = float(a.max()) if a.size else 0.0
    if im.mode == "F":
        scale = 255.0 if top <= 1.0 else (255.0 / top if top > 255.0 else 1.0)
    else:
        scale = 255.0 / 65535.0 if top <= 65535.0 else 255.0 / top
    return Image.fromarray(np.clip(np.rint(a * scale), 0, 255).astype(np.uint8), "L")


def _to_srgb(im, icc: bytes | None, alpha: bool):
    """``im`` with the colours of its embedded profile ``icc`` converted to sRGB; as it is when there is no profile
    or it cannot be applied (the profile is dropped either way)."""
    if not icc:
        return im
    try:
        from PIL import ImageCms

        return ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"),
                                         outputMode="RGBA" if alpha else "RGB")
    except Exception:  # noqa: BLE001 - a broken profile, a mode it does not fit: the pixels as they are
        return im


def clean_image(src, dst_stem: Path, side: int = IMAGE_SIDE) -> Path:
    """Re-encode the image ``src`` as ``dst_stem`` + ``.png`` (when it has transparency) or ``.jpg`` (quality
    :data:`QUALITY`): orientation applied, colours converted to sRGB from an embedded profile, 8 bits a sample, long
    side at most ``side`` (never enlarged), no colour under full transparency, no EXIF, XMP, IPTC, colour profile or any
    other text of the original. Return the path written.

    Raises ``ValueError`` when Pillow cannot open or re-encode it (an unknown format, a broken file, an image over
    ``Image.MAX_IMAGE_PIXELS``); nothing is left written then."""
    from PIL import Image, ImageOps

    dst_stem = Path(dst_stem)
    written = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(src) as im:
                if im.format == "JPEG":
                    im.draft("RGB", (side, side))  # decode at a reduced scale when the JPEG allows it
                im.load()
                icc = im.info.get("icc_profile")
                im = ImageOps.exif_transpose(im)
                alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
                im = _eight_bit(im)
                if im.mode == "P":
                    im = im.convert("RGBA" if alpha else "RGB")
                im = _to_srgb(im, icc, alpha)
                im = im.convert("RGBA" if alpha else "RGB")
                im.thumbnail((side, side), Image.Resampling.LANCZOS)
                # a new image of the pixels only: nothing of the original's info (exif, xmp, icc, comments) follows
                clean = Image.frombytes(im.mode, im.size, im.tobytes())
                if alpha:  # what was erased is still in the colours of the pixels: it goes
                    clean.paste((0, 0, 0, 0), mask=clean.getchannel("A").point(lambda a: 0 if a else 255))
        written = Path(f"{dst_stem}{'.png' if alpha else '.jpg'}")
        written.parent.mkdir(parents=True, exist_ok=True)
        part = written.with_name(written.name + ".part")
        if alpha:
            clean.save(part, "PNG", optimize=True)
        else:
            clean.save(part, "JPEG", quality=QUALITY, optimize=True)
        os.replace(part, written)
        return written
    except Exception as e:  # noqa: BLE001 - UnidentifiedImageError, OSError, DecompressionBombError/Warning, and
        # whatever else a plugin of Pillow raises on a broken file (struct.error, IndexError...): not readable
        if written is not None:
            _remove(written.with_name(written.name + ".part"))
        raise ValueError(f"image not readable: {type(e).__name__}") from e


# JPEG segments kept in a PDF's image: APP0 (JFIF), APP2 when it is an ICC profile, APP14 (Adobe colour transform);
# every other APPn (APP1 EXIF/XMP, APP13 IPTC, makers' notes, MPF) and comments go
def _strip_jpeg(data: bytes) -> bytes:
    """The JPEG ``data`` without its metadata segments and without anything after its end (a second picture).
    Raises ``ValueError`` when it is not a JPEG that can be walked."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    out, i, n = bytearray(b"\xff\xd8"), 2, len(data)
    while i + 1 < n:
        if data[i] != 0xFF:
            raise ValueError("broken JPEG")
        while i + 1 < n and data[i + 1] == 0xFF:  # fill bytes
            i += 1
        marker = data[i + 1]
        if marker == 0xDA:  # start of scan: the image data to the end of the picture
            end = data.find(b"\xff\xd9", i)
            if end < 0:
                raise ValueError("JPEG without end")
            out += data[i:end + 2]
            return bytes(out)
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            out += data[i:i + 2]
            i += 2
            continue
        if i + 4 > n:
            raise ValueError("broken JPEG")
        length = int.from_bytes(data[i + 2:i + 4], "big")
        segment = data[i:i + 2 + length]
        keep = marker == 0xE0 or marker == 0xEE or (marker == 0xE2 and segment[4:16] == b"ICC_PROFILE\x00") or \
            not (0xE0 <= marker <= 0xEF or marker == 0xFE)
        if keep:
            out += segment
        i += 2 + length
    raise ValueError("JPEG without image data")


def _filters(stream) -> set[str]:
    f = stream.get("/Filter")
    return {str(x) for x in f} if isinstance(f, list) else ({str(f)} if f is not None else set())


def _dct_only(stream) -> bool | None:
    """True when ``stream`` is a JPEG (``/DCTDecode`` its only filter), None when DCT comes after another filter (not
    walked), False otherwise."""
    f = stream.get("/Filter")
    names = [str(x) for x in f] if isinstance(f, list) else ([str(f)] if f is not None else [])
    if "/DCTDecode" not in names and "/DCT" not in names:
        return False
    return True if len(names) == 1 else None


# the people in a PDF's notes: the author of an annotation (/T, also on its popup) and its rich text (/RC, which
# can name the author again); removed from every annotation by clean_pdf
ANNOTATION_PEOPLE = ("/T", "/RC")


def _is_annotation(o) -> bool:
    """Whether the dictionary ``o`` is an annotation: ``/Type /Annot``, or a popup/markup that names its parent."""
    return o.get("/Type") == "/Annot" or (o.get("/Subtype") == "/Popup") or ("/Popup" in o and "/Rect" in o)


def _walk_pdf(start, owner, visit) -> set[int]:
    """Visit every object reachable from ``start`` (dictionaries, streams, arrays, through the indirect references
    of ``owner``); return the numbers of the indirect objects reached. ``visit(obj)`` may change a dictionary before
    its values are followed."""
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

    reached: set[int] = set()
    stack = [start]
    while stack:
        o = stack.pop()
        if isinstance(o, IndirectObject):
            if o.pdf is not owner or o.idnum in reached:
                continue
            reached.add(o.idnum)
            o = o.get_object()
        if isinstance(o, DictionaryObject):
            visit(o)
            stack.extend(dict.values(o))
        elif isinstance(o, ArrayObject):
            stack.extend(list.__iter__(o))
    return reached


def _pdf_clean_enough(path: Path) -> bool:
    """Whether the PDF written at ``path`` has no Info dictionary, no XMP (``/Metadata``, ``/PieceInfo``, objects of
    type ``/Metadata``) in any object, no author (``/T``, ``/RC``) in any annotation, no metadata segment in any JPEG
    and no JPEG 2000 image (its XMP boxes are not stripped)."""
    import pypdf
    from pypdf.generic import DictionaryObject, StreamObject

    reader = pypdf.PdfReader(str(path))
    if "/Info" in reader.trailer:
        return False
    bad = []

    def check(o):
        if not isinstance(o, DictionaryObject):
            return
        if "/Metadata" in o or "/PieceInfo" in o or o.get("/Type") == "/Metadata":
            bad.append(o)
        elif _is_annotation(o) and ("/T" in o or "/RC" in o):  # a person's name in a note
            bad.append(o)
        elif isinstance(o, StreamObject) and _filters(o) & {"/JPXDecode", "/JPX"}:  # JPEG 2000: XMP not stripped
            bad.append(o)
        elif isinstance(o, StreamObject):
            dct = _dct_only(o)
            if dct is None:
                bad.append(o)
            elif dct:
                try:
                    if _strip_jpeg(o._data) != o._data:
                        bad.append(o)
                except ValueError:
                    bad.append(o)

    for number in range(1, int(reader.trailer.get("/Size", 0))):
        try:
            obj = reader.get_object(number)
        except Exception:  # noqa: BLE001 - a free entry of the table
            continue
        _walk_pdf(obj, reader, check)
        if bad:
            return False
    raw = path.read_bytes()
    return not any(m in raw for m in (b"<x:xmpmeta", b"http://ns.adobe.com/xap", b"Exif\x00\x00"))


def clean_pdf(src, dst) -> bool:
    """Rewrite the PDF ``src`` as ``dst`` with pypdf: a new document with its pages and only what they reach, no Info
    dictionary, no ``/Metadata`` or ``/PieceInfo`` in any object (document, pages, images, fonts...), no author
    (:data:`ANNOTATION_PEOPLE`) in any annotation or its popup, the JPEG
    images without their EXIF, XMP, IPTC, comments and other ``APPn`` segments (JFIF, ICC profile and Adobe colour
    transform kept, image data unchanged). The written file is checked (:func:`_pdf_clean_enough`). False, and
    nothing written, when pypdf is missing, the file is encrypted or cannot be read, or the check fails: the caller
    then publishes it as it is and names it."""
    try:
        import pypdf
        from pypdf.generic import DictionaryObject, NameObject, NullObject, StreamObject
    except ImportError:
        return False
    dst = Path(dst)
    part = dst.with_name(dst.name + ".part")
    try:
        reader = pypdf.PdfReader(str(src))
        if reader.is_encrypted:
            return False
        writer = pypdf.PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        writer.metadata = None

        def scrub(o):
            if not isinstance(o, DictionaryObject):
                return
            for key in ("/Metadata", "/PieceInfo"):
                if key in o:
                    del o[NameObject(key)]
            if _is_annotation(o):
                for key in ANNOTATION_PEOPLE:
                    if key in o:
                        del o[NameObject(key)]
            if isinstance(o, StreamObject) and _dct_only(o):
                o._data = _strip_jpeg(o._data)

        reached = _walk_pdf(writer._root_object.indirect_reference, writer, scrub)
        for number in range(1, len(writer._objects) + 1):  # what nothing reaches any more (the XMP streams) goes
            if number not in reached and writer._objects[number - 1] is not None:
                writer._objects[number - 1] = NullObject()
        dst.parent.mkdir(parents=True, exist_ok=True)
        with open(part, "wb") as fh:
            writer.write(fh)
        if not _pdf_clean_enough(part):
            _remove(part)
            return False
        os.replace(part, dst)
        return True
    except Exception:  # noqa: BLE001 - any failure of pypdf on a broken file: the file is not rewritten
        _remove(part)
        return False


def _pdf_active(path: Path) -> bool | None:
    """:func:`pdf_active`, or None when the PDF cannot be read (an error of the system, or no memory for it)."""
    try:
        return pdf_active(path)
    except (OSError, MemoryError):
        return None


def _extension(path: Path) -> str:
    """The extension of ``path`` lowercased, when it is a plain one (letters and digits); else none."""
    ext = path.suffix.lower()
    return ext if re.fullmatch(r"\.[a-z0-9]{1,8}", ext) else ""


def _size(path: Path) -> int | None:
    try:
        return path.stat().st_size if path.is_file() else None
    except OSError:
        return None


def _frame(video: Path) -> io.BytesIO | None:
    """A frame of ``video`` near its start (a tenth of it, else the first), as a PNG; None when it cannot be read."""
    try:
        import cv2

        film = cv2.VideoCapture(str(video))
        try:
            count = int(film.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            for at in dict.fromkeys((max(0, count // 10), 0)):
                film.set(cv2.CAP_PROP_POS_FRAMES, at)
                ok, frame = film.read()
                if ok and frame is not None:
                    ok, data = cv2.imencode(".png", frame)
                    if ok:
                        return io.BytesIO(data.tobytes())
        finally:
            film.release()
    except Exception:  # noqa: BLE001 - no codec, a broken file: the video goes without
        return None
    return None


def poster(item: dict, video: Path, dst_stem: Path) -> Path | None:
    """The picture of a video (its tile, its poster), long side :data:`POSTER_SIDE`: the preview PyArchInit keeps of
    it (the resized copy, the thumbnail) when it is at least :data:`POSTER_LEAST`, else a frame of ``video``, else the
    small preview; None when there is none."""
    from PIL import Image

    def side(path) -> int:
        try:
            with Image.open(path) as im:
                return max(im.size)
        except Exception:  # noqa: BLE001 - not an image (PyArchInit may keep the video itself as its copy)
            return 0

    previews = [Path(item[k]) for k in ("resize", "thumb") if item.get(k)]
    sides = {p: side(p) for p in previews}
    previews = sorted((p for p in previews if sides[p]), key=lambda p: -sides[p])
    sources = [p for p in previews if sides[p] >= POSTER_LEAST]
    small = [p for p in previews if sides[p] < POSTER_LEAST]
    for source in (*sources, _frame, *small):
        source = source(video) if source is _frame else source
        if source is None:
            continue
        try:
            return clean_image(source, dst_stem, side=POSTER_SIDE)
        except ValueError:
            continue
    return None


class Attachments:
    """The attachments of one chunk of a site, written in ``folder / "media"``: one file per ``id_media`` however
    many records or nodes link it.

    ``rel``: the folder as the site names it (``data`` or ``data/<n>``); ``scrub``: what removes the paths of the
    computer from a text. :meth:`add` takes the media dictionaries of ``PyArchInit.media_rows``.

    ``items``: ``k`` -> ``{"type", "file", "thumb", "caption", "bytes"}`` (what ``media.json`` holds); ``report``:
    one entry per ``id_media``, ``{"what": "attachment", "label", "type", "reason", "cleaned", "bytes", "source"}``;
    ``uncleaned``: the files published with their metadata (``{"type", "caption", "file"}``); ``refused``: active
    content and images that cannot be read, left out (``{"type", "caption", "reason"}``).
    """

    def __init__(self, folder: Path, rel: str, scrub):
        self.folder = Path(folder)
        self.rel = str(rel).rstrip("/")
        self.scrub = scrub
        self.items: dict[str, dict] = {}
        self.report: list[dict] = []
        self.uncleaned: list[dict] = []
        self.refused: list[dict] = []
        self._keys: dict = {}  # id_media -> k, or None when left out
        self._seen = 0

    @property
    def media(self) -> Path:
        return self.folder / "media"

    def _caption(self, item: dict) -> str | None:
        text = item.get("descrizione")
        if text is None or not str(text).strip():
            return None
        out = self.scrub(str(text).strip())
        return out if out and str(out).strip() else None

    def add(self, item: dict) -> str | None:
        """Publish the attachment ``item`` (once per ``id_media``) and return its key ``k``; None when it is left
        out (the reason in :attr:`report`)."""
        id_media = item.get("id_media")
        if id_media in self._keys:
            return self._keys[id_media]
        self._seen += 1
        caption = self._caption(item)
        label = caption or f"Attachment {self._seen}"
        name = Path(str(item.get("filepath") or ""))
        original = Path(item["original"]) if item.get("original") else None
        kind = kind_of(original or name, item.get("mediatype"))
        entry = {"what": "attachment", "label": label, "type": kind, "reason": None, "cleaned": False,
                 "bytes": None, "source": None}
        self.report.append(entry)
        self._keys[id_media] = None

        def left_out(reason: str, listed: bool = False) -> None:
            entry["reason"] = reason
            if listed:
                self.refused.append({"type": _extension(original or name).lstrip("."), "caption": caption,
                                     "reason": reason})

        if kind == "active":
            left_out("active content", listed=True)
            return None
        sources = [("original", original)]
        if kind == "image":
            sources += [("resize", item.get("resize")), ("thumb", item.get("thumb"))]
        sources = [(what, Path(p)) for what, p in sources if p and _size(Path(p)) is not None]
        if not sources:
            left_out("remote" if item.get("remote") else "missing")
            return None
        if kind != "image" and _size(sources[0][1]) > R2_PUT_BYTES:  # before any reading of the file
            left_out("over 315 MB")
            return None
        if looks_active(sources[0][1]):
            left_out("active content", listed=True)
            return None
        if kind == "pdf":
            active = _pdf_active(sources[0][1])
            if active is None:
                left_out("file not readable")
                return None
            if active:
                left_out("active content", listed=True)
                return None

        k = str(len(self.items) + 1)
        stem = self.media / k
        thumb = None
        if kind == "image":
            written, reason = None, None
            for what, src in sources:  # the original; if it cannot be read, its cleaned copies in PyArchInit
                entry["source"] = what
                if _size(src) > R2_PUT_BYTES:
                    reason = reason or "over 315 MB"
                    continue
                if looks_active(src):
                    reason = "image not readable"
                    continue
                try:
                    written = clean_image(src, stem)
                    break
                except ValueError:
                    reason = "image not readable"
            if written is None:
                left_out(reason, listed=reason == "image not readable")
                return None
            entry["cleaned"] = True
            try:
                thumb = clean_image(written, self.media / f"{k}-t", side=THUMB_SIDE)
            except ValueError:
                thumb = None
        else:
            src = sources[0][1]
            entry["source"] = "original"
            if _size(src) > R2_PUT_BYTES:
                left_out("over 315 MB")
                return None
            ext = ".pdf" if kind == "pdf" else _extension(src)
            written = self.media / f"{k}{ext}"
            self.media.mkdir(parents=True, exist_ok=True)
            if kind == "pdf" and clean_pdf(src, written):
                entry["cleaned"] = True
            else:
                part = written.with_name(written.name + ".part")
                try:
                    shutil.copyfile(src, part)
                    os.replace(part, written)
                except OSError:
                    _remove(part)
                    left_out("file not readable")
                    return None
            if kind == "video":
                thumb = poster(item, written, self.media / f"{k}-t")
            elif item.get("thumb") and _size(Path(item["thumb"])) is not None:
                try:
                    thumb = clean_image(Path(item["thumb"]), self.media / f"{k}-t", side=THUMB_SIDE)
                except ValueError:
                    thumb = None
        size = written.stat().st_size
        entry["bytes"] = size
        if size > PAGES_FILE_BYTES:
            entry["reason"] = "over 25 MiB"
        published = f"{self.rel}/media/{written.name}"
        if not entry["cleaned"]:
            self.uncleaned.append({"type": written.suffix.lstrip("."), "caption": caption, "file": published})
        self.items[k] = {"type": kind, "file": published,
                         "thumb": f"{self.rel}/media/{thumb.name}" if thumb is not None else None,
                         "caption": caption, "bytes": size}
        self._keys[id_media] = k
        return k

    def write(self) -> dict | None:
        """Write ``media.json`` (``{"media": {k: item}}``) beside the ``media`` folder and return ``{"url", "count",
        "bytes"}`` (the bytes of the attachments); None, and nothing written, when no attachment was published."""
        if not self.items:
            return None
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "media.json").write_text(json.dumps({"media": self.items}, ensure_ascii=False,
                                                           separators=(",", ":")), encoding="utf-8")
        return {"url": f"{self.rel}/media.json", "count": len(self.items),
                "bytes": sum(i["bytes"] for i in self.items.values())}
