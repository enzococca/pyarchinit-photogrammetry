"""The plates kept in a project (no Qt): what *Stampa vista > Aggiungi alle tavole* adds and the report takes.

A plate is a document of the moment it was made: its :class:`~.print_sheet.Sheet` as plain data and the image of the view at
print resolution, so that it opens and prints on another computer, and after the survey has changed. The entries are in
``document.meta["print_sheets"]``, in the order of the list::

    {"id": "3f...", "name": "Saggio 1", "date": "2026-12-19", "dpi": 300, "image": "tavola-....jpg", "sheet": {...}}

and the images, with the logos of the title blocks, in the folder ``tavole/`` beside the project. ``print_block`` is the title
block the project remembers (author, institution, logos, language, paper).

The image of an entry removed is deleted by :meth:`Document.save`, once the project is written (:func:`remove_unused`): an
entry removed and not saved can still come back with it. A file this ``Document`` never named is not its own to delete:
another program may have the same project open, with plates not saved yet.

An entry this version cannot read is no plate here (:func:`entries`), but it stays in the project."""
from __future__ import annotations

import dataclasses
import json
import logging
import math
import os
import re
import shutil
import uuid
import warnings
from contextlib import contextmanager
from datetime import date as _date
from pathlib import Path

from ..core.progress import as_progress
from . import print_sheet
from .print_sheet import Sheet, TitleBlock

KEY, BLOCK, FOLDER = "print_sheets", "print_block", "tavole"
LOGOS = 3
SLACK = 2  # pixels the image of a plate may have more or less than its sheet asks for
LOGO_SIDE = 1200  # pixels
_OURS = re.compile(r"(?:tavola|logo)-[0-9a-f]{12}\.(?:jpg|png)")  # the names given here; no other file is touched
log = logging.getLogger("pyarchinit_photogrammetry")


def folder(document) -> Path:
    """Where the images of the plates are, or would be."""
    return document.files_path / FOLDER


def _known(cls, data: dict) -> dict:
    """The fields of ``data`` that ``cls`` has: a project of a later version may hold more."""
    return {f.name: data[f.name] for f in dataclasses.fields(cls) if f.name in data}


def named(meta: dict) -> set[str]:
    """The files of ``tavole/`` that the meta of a project names, whatever the rest of it is."""
    return set(_OURS.findall(json.dumps([meta.get(KEY), meta.get(BLOCK)], default=str)))


def _readable(document, entry) -> bool:
    if not (isinstance(entry, dict) and isinstance(entry.get("sheet"), dict) and _OURS.fullmatch(str(entry.get("image") or ""))):
        return False
    try:
        print_sheet._check(sheet_of(document, entry))
    except Exception:  # noqa: BLE001 - a value of another kind than expected, wherever it is
        return False
    return True


def entries(document) -> list[dict]:
    """The plates of the project in their order; what this version cannot read is left out (:func:`unreadable`). The image
    of one may still be missing or broken (:func:`problems`)."""
    found = document.meta.get(KEY)
    return [e for e in found if _readable(document, e)] if isinstance(found, list) else []


def unreadable(document) -> int:
    """How many entries of the list are no plates this version can read."""
    found = document.meta.get(KEY)
    return len(found) - len(entries(document)) if isinstance(found, list) else 0


def number_of(document, entry: dict) -> int:
    """The number of a plate in the list of the project, from 1: those that cannot be read count too."""
    return next((n for n, e in enumerate(document.meta.get(KEY) or (), 1) if e is entry), 0)


def block(document) -> dict:
    """The title block the project remembers: ``author``, ``institution``, ``logos`` (names of files in ``tavole/``),
    ``language`` and ``paper``, those it has."""
    data = document.meta.get(BLOCK)
    data = data if isinstance(data, dict) else {}
    out = {k: data[k] for k in ("author", "institution", "language", "paper") if isinstance(data.get(k), str)}
    out["logos"] = _names(data.get("logos"))[:LOGOS]
    return out


def _names(value) -> list[str]:
    """The names of files of ``tavole/`` in a list, those that are."""
    return [n for n in value if isinstance(n, str) and _OURS.fullmatch(n)] if isinstance(value, (list, tuple)) else []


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
    if not isinstance(data.get("block") or {}, dict):
        raise ValueError("block: its texts")
    if "show_coordinates" not in data:
        raise ValueError("show_coordinates: not said")  # they may have been hidden
    texts = _known(TitleBlock, data.get("block") or {})
    where = folder(document)
    texts["logos"] = tuple(str(where / n) for n in _names(texts.get("logos")))
    if not all(v is None or isinstance(v, str) for k, v in texts.items() if k != "logos"):
        raise ValueError("block: texts")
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
    if not isinstance(document.meta.get(KEY) or [], list):
        raise ValueError("the list of the plates of the project cannot be read by this version: nothing was added to it")
    progress = as_progress(progress)
    dpi = float(dpi or print_sheet.default_dpi(sheet.paper))
    where, made, done = folder(document), [], False
    stem = f"tavola-{uuid.uuid4().hex[:12]}"
    part = where / f".{stem}.part"
    try:
        area = [float(v) for v in print_sheet.drawing_area(sheet)[2:]]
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
        document.plate_files.add(image)
        done = True
    finally:
        print_sheet._close(strips)
        if not done:
            print_sheet._discard(part, made)
    entry = {"id": stem.rpartition("-")[2], "name": " ".join(str(name or sheet.block.title).split()),
             "date": date or _date.today().isoformat(), "dpi": dpi, "area": area, "image": image,
             "sheet": _data(sheet)}
    document.meta[KEY] = [*(document.meta.get(KEY) or ()), entry]
    return entry


def size_on_disk(document, entry: dict) -> int | None:
    """Bytes of the image of a plate; None when its file is missing."""
    try:
        return (folder(document) / entry["image"]).stat().st_size
    except OSError:
        return None


def _number(value) -> float | None:
    """A resolution as it is written somewhere; None when it is none."""
    try:
        value = None if isinstance(value, (bool, str)) else float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if value is not None and math.isfinite(value) and value > 0 else None


@contextmanager
def _opened(document, entry: dict):
    """The file of the image of a plate, open; ``ValueError`` when it is missing or cannot be read."""
    from PIL import Image

    path = folder(document) / entry["image"]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(path) as im:
                yield im
    except FileNotFoundError as e:
        raise ValueError(f"the image of the plate {entry.get('name')!r} is missing: {path.name}") from e
    except Exception as e:  # noqa: BLE001 - whatever Pillow raises on a broken file
        raise ValueError(f"the image of the plate {entry.get('name')!r} cannot be read: {path.name}") from e


def _area(entry: dict) -> tuple[float, float] | None:
    """Width and height on the page, mm, of the view of a plate when it was made; None when the entry does not say it."""
    value = entry.get("area")
    found = [_number(v) for v in value] if isinstance(value, (list, tuple)) else []
    return tuple(found) if len(found) == 2 and None not in found else None


def resolution_of(document, entry: dict) -> float:
    """The dots per inch a plate was kept with: its scale on the paper hangs on them, so they are never supposed. They are
    written in the file of the image (:func:`add`); those of ``entry``, when it has them, must be the same within 0.5 %,
    and the image as large as the room the view had on the page when it was made (``area`` of the entry, mm; without it
    the one it has today), within :data:`SLACK` pixels. ``ValueError`` when it is not so, or the file cannot be read: such
    a plate is not printed. Only the head of the file is read."""
    with _opened(document, entry) as im:
        written, size = _number((im.info.get("dpi") or (None,))[0]), im.size
    said = _number(entry.get("dpi"))
    if written is not None and abs(written - round(written)) < 0.02:
        written = float(round(written))  # a PNG keeps whole dots per metre
    dpi = said or written
    if dpi is not None and (written is None or abs(written - dpi) <= 0.005 * dpi):
        area = _area(entry) or print_sheet.drawing_area(sheet_of(document, entry))[2:]
        w, h = (round(v / 25.4 * dpi) for v in area)
        if abs(size[0] - w) <= SLACK and abs(size[1] - h) <= SLACK:
            return dpi
    raise ValueError(f"the image of the plate {entry.get('name')!r} does not agree with its sheet: its scale would not be true")


def image_of(document, entry: dict, dpi: float | None = None):
    """The image of the view of a plate, of Pillow, at the size :func:`~.print_sheet.pixels` asks for: at the resolution it
    was kept with, or reduced to ``dpi`` for a preview. Where the page gives the view another room than when the plate
    was made (a logo is gone, a later version), it stays about the same centre, cut or with white around: never
    stretched, so that the grid, the values and the bar are true. ``ValueError`` when it cannot be read or its scale is not sure (:func:`resolution_of`)."""
    from PIL import Image

    sheet, kept = sheet_of(document, entry), resolution_of(document, entry)
    with _opened(document, entry) as im:
        im = im.convert("RGB")
    w, h = print_sheet.pixels(sheet, kept)
    if im.size != (w, h):
        page = Image.new("RGB", (w, h), "white")
        page.paste(im, (round((w - im.width) / 2), round((h - im.height) / 2)))
        im = page
    if dpi is not None and dpi < kept:
        im = im.resize(print_sheet.pixels(sheet, dpi), Image.Resampling.BOX)
    return im


def lost_logos(document, entry: dict) -> int:
    """How many logos of a plate are missing or cannot be read: it is printed without them."""
    return sum(print_sheet._logo(path) is None for path in sheet_of(document, entry).block.logos)


def check_texts(entry: dict) -> None:
    """``ValueError`` when the texts of the sheet of a plate hold half a character (a lone surrogate): no file can have it."""
    try:
        json.dumps(entry["sheet"], ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(f"the texts of the plate {entry.get('name')!r} have a character that cannot be written") from None


def problems(document, plates, progress=None) -> dict[int, str]:
    """Which of ``plates`` cannot be printed, and why: index -> message. Every image is read."""
    plates, out = list(plates), {}
    progress = as_progress(progress)
    for n, entry in enumerate(plates):
        progress(n / len(plates), "Print: reading the plates")
        try:
            check_texts(entry)
            image_of(document, entry)
        except ValueError as exc:
            out[n] = str(exc)
    return out


def write(document, plates, path, progress=None) -> Path:
    """``plates`` (entries of the project) as one PDF, a page each on its own paper, in their order; see
    :func:`~.print_sheet.write`."""
    plates = list(plates)
    for entry in plates:
        check_texts(entry)
    sheets = [sheet_of(document, e) for e in plates]
    return print_sheet.write(sheets, (image_of(document, e) for e in plates), path,
                             [resolution_of(document, e) for e in plates], progress)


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
        document.plate_files.add(name)
    return out


def remove_unused(document) -> None:
    """The images this ``document`` named in this session and does not any more deleted: called by :meth:`Document.save` when
    the project is on the disk. Not one the file names now (another program has just written it), nor one never named
    here: it may be of a plate another program has not saved yet, and is left alone. One that cannot be deleted is tried
    again at the next save, said in the log."""
    now = named(document.meta)
    document.plate_files |= now
    gone = document.plate_files - now
    if not gone:
        return
    gone -= set(_OURS.findall(document.path.read_text(encoding="utf-8", errors="replace")))
    for name in sorted(gone):
        try:
            (folder(document) / name).unlink(missing_ok=True)
            document.plate_files.discard(name)
        except OSError as exc:
            log.warning("image of a plate not deleted: %s (%s)", name, exc)


__all__ = ["KEY", "BLOCK", "FOLDER", "folder", "entries", "unreadable", "number_of", "named", "block", "add_logo", "add",
           "sheet_of", "size_on_disk", "resolution_of", "image_of", "lost_logos", "check_texts", "problems", "write",
           "copy_logos", "remove_unused"]
