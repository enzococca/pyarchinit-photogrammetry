"""The plates kept in a project (no Qt): what *Stampa vista > Aggiungi alle tavole* adds and the report takes.

A plate is a document of the moment it was made: its :class:`~.print_sheet.Sheet` as plain data and the image of the view at
print resolution, so that it opens and prints on another computer, and after the survey has changed. The entries are in
``document.meta["print_sheets"]``, in the order of the list::

    {"id": "3f...", "name": "Saggio 1", "date": "2026-12-19", "dpi": 300, "image": "tavola-....jpg", "sheet": {...}}

and the images, with the logos of the title blocks, in the folder ``tavole/`` beside the project. ``print_block`` is the title
block the project remembers (author, institution, logos, language, paper).

A file that nothing names any more is deleted by :meth:`Document.save`, once the project is written
(:func:`remove_unused`): an entry removed and not saved can still come back with its image."""
from __future__ import annotations

import dataclasses
import json
import logging
import os
import re
import shutil
import uuid
import warnings
from datetime import date as _date
from pathlib import Path

from ..core.progress import as_progress
from . import print_sheet
from .print_sheet import Sheet, TitleBlock

KEY, BLOCK, FOLDER = "print_sheets", "print_block", "tavole"
LOGOS = 3
LOGO_SIDE = 1200  # pixels
_OURS = re.compile(r"(?:tavola|logo)-[0-9a-f]{12}\.(?:jpg|png)")  # the names given here; no other file is touched
log = logging.getLogger("pyarchinit_photogrammetry")


def folder(document) -> Path:
    """Where the images of the plates are, or would be."""
    return document.files_path / FOLDER


def _known(cls, data: dict) -> dict:
    """The fields of ``data`` that ``cls`` has: a project of a later version may hold more."""
    return {f.name: data[f.name] for f in dataclasses.fields(cls) if f.name in data}


def entries(document) -> list[dict]:
    """The plates of the project in their order; what is no plate is left out."""
    found = document.meta.get(KEY)
    return [e for e in found if isinstance(e, dict) and isinstance(e.get("sheet"), dict)
            and _OURS.fullmatch(str(e.get("image") or ""))] if isinstance(found, list) else []


def block(document) -> dict:
    """The title block the project remembers: ``author``, ``institution``, ``logos`` (names of files in ``tavole/``),
    ``language`` and ``paper``, those it has."""
    data = document.meta.get(BLOCK)
    data = data if isinstance(data, dict) else {}
    out = {k: data[k] for k in ("author", "institution", "language", "paper") if isinstance(data.get(k), str)}
    out["logos"] = [n for n in data.get("logos") or () if isinstance(n, str) and _OURS.fullmatch(n)][:LOGOS]
    return out


def add_logo(src, where) -> str:
    """Copy the image ``src`` into the folder ``where`` as a logo, without the hidden data of its file; return its name.
    ``ValueError``, in words for the user, for an SVG or a file that cannot be read."""
    from .site_page import _clean

    return _clean(Path(src), Path(where) / f"logo-{uuid.uuid4().hex[:12]}", LOGO_SIDE).name


# ------------------------------------------------------------------------------------------------ a plate, kept and read
def _data(sheet: Sheet) -> dict:
    """``sheet`` as it comes back from the file of the project: only the names of its logos."""
    logos = [Path(x).name for x in sheet.block.logos or ()]
    data = dataclasses.asdict(dataclasses.replace(sheet, block=dataclasses.replace(sheet.block, logos=())))
    data["block"]["logos"] = logos
    return json.loads(json.dumps(data, default=float))


def sheet_of(document, entry: dict) -> Sheet:
    """The sheet of a plate, with its logos (one that is missing is left out of the page)."""
    data = _known(Sheet, entry["sheet"])
    texts = _known(TitleBlock, data.get("block") or {})
    where = folder(document)
    texts["logos"] = tuple(str(where / n) for n in texts.get("logos") or () if isinstance(n, str) and _OURS.fullmatch(n))
    for key in ("centre", "transform"):
        if isinstance(data.get(key), list):
            data[key] = tuple(data[key])
    if isinstance(data.get("legend"), dict):
        data["legend"] = print_sheet.Legend(**_known(print_sheet.Legend, data["legend"]))
    return Sheet(**{**data, "block": TitleBlock(**texts)})


def add(document, sheet: Sheet, strips, dpi: float | None = None, name: str = "", date: str | None = None,
        progress=None) -> dict:
    """Keep a plate in the project, last in the list, and return its entry. ``strips``: the image of the view as
    :func:`~.print_sheet.write` takes it, at ``dpi`` (default that of the paper). Its logos are files already in
    ``tavole/``. Cancelled or failed, nothing is left."""
    from PIL import Image

    if document.path is None:
        raise ValueError("save the project first: the plates are kept beside it")
    progress = as_progress(progress)
    dpi = float(dpi or print_sheet.default_dpi(sheet.paper))
    where, made, done = folder(document), [], False
    stem = f"tavola-{uuid.uuid4().hex[:12]}"
    part = where / f".{stem}.part"
    try:
        size = print_sheet.pixels(sheet, dpi)
        print_sheet._make_folder(where, made)
        part.touch(exist_ok=False)  # it can be written there: known before the long work
        canvas = Image.new("RGB", size, "white")
        print_sheet._paste(canvas, (0, 0), size, strips, progress.sub(0.0, 0.85))
        progress(0.85, "Print: writing the file")
        few = print_sheet._indexed(canvas) if size[0] * size[1] <= print_sheet.LOSSLESS_MAX else None
        if few is not None:
            few.save(part, "PNG", dpi=(dpi, dpi))
        else:
            canvas.save(part, "JPEG", quality=print_sheet.JPEG_QUALITY, subsampling=0, dpi=(dpi, dpi))
        del canvas
        progress(0.98)
        image = f"{stem}.{'jpg' if few is None else 'png'}"
        os.replace(part, where / image)
        done = True
    finally:
        print_sheet._close(strips)
        if not done:
            print_sheet._discard(part, made)
    entry = {"id": stem.rpartition("-")[2], "name": " ".join(str(name or sheet.block.title).split()),
             "date": date or _date.today().isoformat(), "dpi": dpi, "image": image, "sheet": _data(sheet)}
    kept = document.meta.get(KEY)
    document.meta[KEY] = [*(kept if isinstance(kept, list) else ()), entry]
    return entry


def size_on_disk(document, entry: dict) -> int | None:
    """Bytes of the image of a plate; None when its file is missing."""
    try:
        return (folder(document) / entry["image"]).stat().st_size
    except OSError:
        return None


def image_of(document, entry: dict, dpi: float | None = None):
    """The image of the view of a plate, of Pillow, at the size :func:`~.print_sheet.pixels` asks for: at the resolution it
    was kept with, or reduced to ``dpi`` for a preview. Where the fonts of this computer, or a later version, give the
    page another room for the view, it is cut or has a white edge all around: its scale never changes.
    ``ValueError`` when the file is missing or cannot be read."""
    from PIL import Image

    path = folder(document) / entry["image"]
    sheet, kept = sheet_of(document, entry), float(entry.get("dpi") or print_sheet.default_dpi(entry["sheet"].get("paper")))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(path) as im:
                im = im.convert("RGB")
    except FileNotFoundError as e:
        raise ValueError(f"the image of the plate {entry.get('name')!r} is missing: {path.name}") from e
    except Exception as e:  # noqa: BLE001 - whatever Pillow raises on a broken file
        raise ValueError(f"the image of the plate {entry.get('name')!r} cannot be read: {path.name}") from e
    w, h = print_sheet.pixels(sheet, kept)
    if im.size != (w, h):
        page = Image.new("RGB", (w, h), "white")
        page.paste(im, (round((w - im.width) / 2), round((h - im.height) / 2)))
        im = page
    if dpi is not None and dpi < kept:
        im = im.resize(print_sheet.pixels(sheet, dpi), Image.Resampling.BOX)
    return im


def write(document, plates, path, progress=None) -> Path:
    """``plates`` (entries of the project) as one PDF, a page each on its own paper, in their order; see
    :func:`~.print_sheet.write`."""
    plates = list(plates)
    sheets = [sheet_of(document, e) for e in plates]
    dpi = [float(e.get("dpi") or print_sheet.default_dpi(s.paper)) for e, s in zip(plates, sheets)]
    return print_sheet.write(sheets, (image_of(document, e) for e in plates), path, dpi, progress)


# ------------------------------------------------------------------------------------------------ the files
def copy_logos(names, source, document) -> list[Path]:
    """The logos ``names`` of the folder ``source`` copied into ``tavole/``, unless they are there; the files made."""
    where, out = document.files_dir / FOLDER, []
    for name in names:
        if (where / name).exists():
            continue
        where.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copyfile(Path(source) / name, where / name)
        except OSError:
            for f in (*out, where / name):
                f.unlink(missing_ok=True)
            raise
        out.append(where / name)
    return out


def remove_unused(document) -> None:
    """The images made here that the project does not name any more deleted: called by :meth:`Document.save` when the
    project is on the disk. No other file is touched; one that cannot be deleted stays, said in the log."""
    where = folder(document)
    if not where.is_dir():
        return
    named = set(_OURS.findall(json.dumps([document.meta.get(KEY), document.meta.get(BLOCK)], default=str)))
    for f in list(where.iterdir()):
        if _OURS.fullmatch(f.name) and f.name not in named and not f.is_dir():
            try:
                f.unlink(missing_ok=True)
            except OSError as exc:
                log.warning("image of a plate not deleted: %s (%s)", f.name, exc)


__all__ = ["KEY", "BLOCK", "FOLDER", "folder", "entries", "block", "add_logo", "add", "sheet_of", "size_on_disk", "image_of",
           "write", "copy_logos", "remove_unused"]
