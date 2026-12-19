"""The plates of the project (:mod:`.print_plates`) at the end of the processing report: in the PDF each is a page on its
own paper, drawn as *Stampa vista* draws it, in the HTML page an image of it with its name.

They belong to the project, not to a chunk: the report of a project has them unless told otherwise, that of a chunk alone
only when asked. A plate whose image is missing or cannot be read is left out, the report says so in its own language and
the caller is told; the rest of the report is made. A report adds nothing to what a plate says but its name, its paper
and its scale: the sheet kept in the project has the true place also when the plate hides it, so no other value of it is
ever written, nor the words of an error about it."""
from __future__ import annotations

import io
import json
import logging
from dataclasses import dataclass

from ..core.progress import as_progress
from . import print_plates, print_sheet
from .report_content import Figure, Paragraph, Section, Words

log = logging.getLogger("pyarchinit_photogrammetry")

SIDE = 2000  # pixels of the long side of the image of a plate in the HTML page
QUALITY = 85


@dataclass(frozen=True)
class LeftOut:
    """A plate that is not in the report: its ``number`` in the list of the project, from 1, its name (it may have none);
    ``missing`` when its file is not there, else it cannot be read."""

    number: int
    name: str
    missing: bool


@dataclass
class Plates:
    """The plates of a report: the entries that can be drawn, in the order of the list, and those left out."""

    document: object
    entries: list
    left_out: list[LeftOut]

    def notes(self, w: Words) -> list[str]:
        return [w("plate_left_out", p.number, w("plate_named", p.name) if p.name else "",
                  w("plate_missing" if p.missing else "plate_broken")) for p in self.left_out]


def _name(entry) -> str:
    """The name of a plate on one line, that any file can hold; "" when it has none that is a text."""
    name = entry.get("name") if isinstance(entry, dict) else None
    return " ".join(name.split()).encode("utf-8", "replace").decode("utf-8") if isinstance(name, str) else ""


def hides_coordinates(document) -> bool:
    """Whether a plate of the project hides its coordinates: the other pages of the report give those of the survey."""
    return any(e["sheet"].get("show_coordinates") is False for e in print_plates.entries(document))


def _open(document, entry: dict) -> tuple:
    """The sheet of a plate, its image and their resolution; ``ValueError`` or the like when it cannot be drawn."""
    if not isinstance(entry["sheet"].get("block") or {}, dict):
        raise ValueError("block")
    if not isinstance(entry["sheet"].get("show_coordinates"), bool):  # whether they are hidden is not known
        raise ValueError("show_coordinates")
    json.dumps(entry["sheet"], ensure_ascii=False).encode("utf-8")  # half a character cannot be written in a PDF
    sheet = print_plates.sheet_of(document, entry)
    dpi = entry.get("dpi")
    if isinstance(dpi, bool) or not isinstance(dpi, (int, float)) or not 1 <= dpi <= 2400:
        raise ValueError("dpi")  # taken for another one, the image would be at a false scale
    w, h = print_sheet.pixels(sheet, dpi)
    if w * h > print_sheet.MAX_PIXELS:
        raise ValueError(f"{w} x {h} pixels are too many")
    return sheet, print_plates.image_of(document, entry), float(dpi)


def choose(target, plates: bool | None = None, progress=None) -> Plates | None:
    """The plates for the report of ``target``, every image read once to know which can be drawn; None when there is
    nothing to say. ``plates``: True or False, None for those of the project when ``target`` is the whole project."""
    from ..core.chunk import Chunk

    chunk = isinstance(target, Chunk)
    document = target.document if chunk else target
    if document is None or not (not chunk if plates is None else plates):
        return None
    progress = as_progress(progress)
    known, listed = print_plates.entries(document), document.meta.get(print_plates.KEY)
    listed = listed if isinstance(listed, list) else []
    out = Plates(document, [], [])
    for n, entry in enumerate(listed):
        progress(n / len(listed), f"Report: plate {_name(entry) or n + 1}")
        try:
            if entry not in known:
                raise TypeError("not a plate")
            print_sheet.layout(_open(document, entry)[0])
        except Exception as exc:  # noqa: BLE001 - the report goes on without it
            log.warning("report: plate %d left out (%s)", n + 1, type(exc).__name__)
            missing = entry in known and print_plates.size_on_disk(document, entry) is None
            out.left_out.append(LeftOut(n + 1, _name(entry), missing))
        else:
            out.entries.append(entry)
    return out if listed else None


def draw(pdf, plates: Plates, progress=None) -> None:
    """A page of ``pdf`` (of fpdf2, with ``ppg_family``) for each plate, with its bookmark."""
    progress = as_progress(progress)
    for n, entry in enumerate(plates.entries):
        step = progress.sub(n / len(plates.entries), 1 / len(plates.entries))
        step(0.0, f"Report: plate {_name(entry)}")
        sheet, image, dpi = _open(plates.document, entry)
        print_sheet._pdf_page(pdf, sheet, image, dpi, step)
        del image
        pdf.set_y(0)
        if n == 0:
            pdf.start_section(pdf.t(pdf.w_("plates")), level=0)
        pdf.start_section(pdf.t(_name(entry) or str(n + 1)), level=1)


def first_height(plates: Plates) -> float:
    """The height of the page of the first plate, mm."""
    return print_sheet.page_size(print_plates.sheet_of(plates.document, plates.entries[0]))[1]


def _figure(document, entry: dict, w: Words) -> Figure:
    sheet = print_plates.sheet_of(document, entry)
    dpi = min(SIDE / max(print_sheet.page_size(sheet)) * 25.4 * 0.999, entry["dpi"])
    page = print_sheet.render(sheet, print_plates.image_of(document, entry, dpi), dpi).convert("RGB")
    data = io.BytesIO()
    page.save(data, "JPEG", quality=QUALITY)
    scale = "" if print_sheet._unscaled(sheet) else ", " + print_sheet._ratio(w, print_sheet._scale(sheet))
    return Figure(data.getvalue(), "image/jpeg", page.width, page.height, f"{_name(entry) or w('plate')} - {sheet.paper}{scale}")


def section(plates: Plates, w: Words, progress=None) -> Section:
    """The part of the HTML page: the plates, reduced."""
    progress = as_progress(progress)
    out = Section(w("plates"), level=0)
    if plates.entries:
        out.blocks.append(Paragraph(w("plates_reduced"), note=True))
    for n, entry in enumerate(plates.entries):
        progress(n / len(plates.entries), f"Report: plate {_name(entry)}")
        out.blocks.append(_figure(plates.document, entry, w))
    out.blocks += [Paragraph(text, note=True) for text in plates.notes(w)]
    return out


__all__ = ["LeftOut", "Plates", "choose", "draw", "hides_coordinates", "section"]
