"""The attachments of a published site: the files PyArchInit links to the records, turned into files a site can carry.

Every image is re-encoded (Pillow) with its orientation applied and without EXIF, XMP, IPTC, GPS or a colour profile,
its long side at most :data:`IMAGE_SIDE` (never enlarged), with a thumbnail of :data:`THUMB_SIDE`; an image Pillow
cannot open or re-encode is left out (its position could not be removed), never published as it is. A PDF is
rewritten (pypdf) without its Info dictionary and XMP; one that cannot be rewritten (pypdf missing, encrypted,
broken) and every other file (video, office files, archives, 3D) is published as it is and listed in
:attr:`Attachments.uncleaned` - the consent window names them as "metadata not removed". Active content
(:data:`ACTIVE_TYPES`: it would run script on the address of the site) is left out and listed in
:attr:`Attachments.refused`, with the images that cannot be read.

A published file is named by a sequential number (``media/<k>.<ext>``), never by its original name or path; its
caption is the ``descrizione`` of the media with the paths of the computer removed (``scrub``). Files over
:data:`~.site_publish.PAGES_FILE_BYTES` are written and reported; files over :data:`~.site_publish.R2_PUT_BYTES`
are left out. The originals are only read: everything is written under the folder of the site.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import warnings
from pathlib import Path

IMAGE_SIDE = 2048
THUMB_SIDE = 256
QUALITY = 85
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp", ".gif", ".heic", ".heif", ".avif", ".dng",
               ".cr2", ".cr3", ".nef", ".arw", ".orf", ".raf", ".rw2")
ACTIVE_TYPES = (".html", ".htm", ".xhtml", ".svg", ".js", ".mjs", ".xml")
_IMAGE_MEDIATYPES = ("immagine", "foto")


def kind_of(path, mediatype=None) -> str:
    """``"active"`` for :data:`ACTIVE_TYPES` (whatever the media type says); ``"image"`` for :data:`IMAGE_TYPES` or a
    media type that starts with ``image`` or is ``Immagine``/``foto`` (whether Pillow can open it or not); ``"pdf"``
    for ``.pdf`` (before the media type: a PDF given the type of an image is still a PDF); else ``"file"``."""
    ext = Path(str(path or "")).suffix.lower()
    if ext in ACTIVE_TYPES:
        return "active"
    if ext == ".pdf":  # a PDF stays a PDF whatever media type it was given
        return "pdf"
    kind = str(mediatype or "").strip().lower()
    if ext in IMAGE_TYPES or kind.startswith("image") or kind in _IMAGE_MEDIATYPES:
        return "image"
    return "file"


def _remove(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def clean_image(src, dst_stem: Path, side: int = IMAGE_SIDE) -> Path:
    """Re-encode the image ``src`` as ``dst_stem`` + ``.png`` (when it has transparency) or ``.jpg`` (quality
    :data:`QUALITY`): orientation applied, long side at most ``side`` (never enlarged), no EXIF, XMP, IPTC, colour
    profile or any other text of the original. Return the path written.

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
                im = ImageOps.exif_transpose(im)
                alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
                im = im.convert("RGBA" if alpha else "RGB")
                im.thumbnail((side, side), Image.Resampling.LANCZOS)
                # a new image of the pixels only: nothing of the original's info (exif, xmp, icc, comments) follows
                clean = Image.frombytes(im.mode, im.size, im.tobytes())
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


def clean_pdf(src, dst) -> bool:
    """Rewrite the PDF ``src`` as ``dst`` with pypdf: a new document with its pages, without the Info dictionary
    and without XMP (``/Metadata``, of the document and of its pages). False, and nothing written, when pypdf is
    missing or the file is encrypted or cannot be read."""
    try:
        import pypdf
        from pypdf.generic import NameObject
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
        for page in writer.pages:
            for key in ("/Metadata", "/PieceInfo"):
                if key in page:
                    del page[NameObject(key)]
        if "/Metadata" in writer._root_object:
            del writer._root_object[NameObject("/Metadata")]
        writer.metadata = None
        dst.parent.mkdir(parents=True, exist_ok=True)
        with open(part, "wb") as fh:
            writer.write(fh)
        if "/Info" in pypdf.PdfReader(str(part)).trailer:  # an older pypdf that keeps it: not clean
            _remove(part)
            return False
        os.replace(part, dst)
        return True
    except Exception:  # noqa: BLE001 - any failure of pypdf on a broken file: the file is not rewritten
        _remove(part)
        return False


def _extension(path: Path) -> str:
    """The extension of ``path`` lowercased, when it is a plain one (letters and digits); else none."""
    ext = path.suffix.lower()
    return ext if re.fullmatch(r"\.[a-z0-9]{1,8}", ext) else ""


def _size(path: Path) -> int | None:
    try:
        return path.stat().st_size if path.is_file() else None
    except OSError:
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
        from .site_publish import PAGES_FILE_BYTES, R2_PUT_BYTES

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
        found = next(((what, Path(p)) for what, p in sources if p and _size(Path(p)) is not None), None)
        if found is None:
            left_out("remote" if item.get("remote") else "missing")
            return None
        source_kind, src = found
        entry["source"] = source_kind
        if _size(src) > R2_PUT_BYTES:
            left_out("over 315 MB")
            return None

        k = str(len(self.items) + 1)
        stem = self.media / k
        thumb = None
        if kind == "image":
            try:
                written = clean_image(src, stem)
            except ValueError:
                left_out("image not readable", listed=True)
                return None
            entry["cleaned"] = True
            try:
                thumb = clean_image(written, self.media / f"{k}-t", side=THUMB_SIDE)
            except ValueError:
                thumb = None
        else:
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
                    left_out("missing")
                    return None
            if item.get("thumb") and _size(Path(item["thumb"])) is not None:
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
