"""Printable pages of targets: a page is a list of drawing items in millimetres (origin at the top left, y down),
written as PNG (raster, at a resolution), PDF (vector, one file with every page) or SVG (vector, one file per page).

The items: coded targets (ArUco / AprilTag squares or circular coded targets), lines, text and the 10 cm ruler that
checks the print scale. Vector pages keep the exact geometry whatever the printer's resolution.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import circular


@dataclass
class Page:
    width: float  # mm
    height: float
    items: list = field(default_factory=list)

    def target(self, target_type: str, code: int, cx: float, cy: float, size: float) -> None:
        """A target centred at (cx, cy); ``size``: the side of the black square of an ArUco / AprilTag target, the
        outer diameter of the ring of a circular one."""
        self.items.append(("target", target_type, int(code), cx, cy, size))

    def line(self, x0: float, y0: float, x1: float, y1: float, width: float = 0.3) -> None:
        self.items.append(("line", x0, y0, x1, y1, width))

    def text(self, x: float, y: float, text: str, size: float, anchor: str = "lt") -> None:
        """``size``: the font size in mm (the em); ``anchor``: "lt" (left, top) or "mt" (middle, top)."""
        self.items.append(("text", x, y, text, size, anchor))

    def ruler(self, x: float, y: float, length: int = 100) -> None:
        """A ruler of ``length`` mm with a tick every millimetre, its baseline at height ``y``."""
        self.line(x, y, x + length, y, 0.3)
        for mm in range(0, length + 1):
            h = 3 if mm % 10 == 0 else (2 if mm % 5 == 0 else 1)
            self.line(x + mm, y, x + mm, y - h, 0.15)
        self.text(x, y + 2, f"{length} mm - verify print scale", 3)


# ------------------------------------------------------------------ geometry
def _aruco_cells(target_type: str, code: int) -> np.ndarray:
    """The black (True) cells of an ArUco / AprilTag target, border included."""
    from .targets import _dictionary

    d = _dictionary(target_type)
    n = d.markerSize + 2
    import cv2

    return cv2.aruco.generateImageMarker(d, int(code), n, borderBits=1) < 128


def _arc(cx, cy, r, a0, a1, step=1.0):
    """Points of an arc of a circle in page millimetres (y down) from ``a0`` to ``a1`` degrees counter-clockwise."""
    n = max(2, int(math.ceil(abs(a1 - a0) / step)) + 1)
    t = np.radians(np.linspace(a0, a1, n))
    return list(zip(cx + r * np.cos(t), cy - r * np.sin(t)))


def _circular_shapes(target_type: str, code: int, cx: float, cy: float, size: float):
    """The shapes of a circular target, painted in order: ("sector", r_in, r_out, a0, a1) black,
    ("disk", r, black?)."""
    radius = size / (2 * circular.RING_OUTER)
    out = [("sector", circular.RING_INNER * radius, circular.RING_OUTER * radius, a0, a1)
           for a0, a1 in circular.black_sectors(target_type, code)]
    out += [("disk", radius, True), ("disk", circular.HOLE * radius, False), ("disk", circular.PIN * radius, True)]
    return out


# ------------------------------------------------------------------ PNG
def _font(size_px: int):
    for name in ("DejaVuSans.ttf", "Arial.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size_px)
        except OSError:
            continue
    return ImageFont.load_default()


def render_png(page: Page, dpi: int = 300) -> Image.Image:
    ppm = dpi / 25.4
    canvas = Image.new("L", (int(page.width * ppm), int(page.height * ppm)), 255)
    d = ImageDraw.Draw(canvas)
    for item in page.items:
        kind = item[0]
        if kind == "target":
            _, tt, code, cx, cy, size = item
            if circular.is_circular(tt):
                px = int(round(size * ppm))
                img = Image.fromarray(circular.target_image(tt, code, px))
                canvas.paste(img, (int(round(cx * ppm - img.width / 2)), int(round(cy * ppm - img.height / 2))))
            else:
                from .targets import target_image

                px = int(round(size * ppm))
                pattern = Image.fromarray(target_image(tt, code, px))
                canvas.paste(pattern, (int(round(cx * ppm - px / 2)), int(round(cy * ppm - px / 2))))
        elif kind == "line":
            _, x0, y0, x1, y1, w = item
            d.line([(x0 * ppm, y0 * ppm), (x1 * ppm, y1 * ppm)], fill=0, width=max(1, int(round(w * ppm))))
        elif kind == "text":
            _, x, y, text, size, anchor = item
            d.text((x * ppm, y * ppm), text, fill=0, font=_font(max(8, int(size * ppm))), anchor=anchor)
    return canvas


# ------------------------------------------------------------------ PDF
def _pdf_text(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1")


def write_pdf(pages: list[Page], path: Path) -> None:
    from fpdf import FPDF

    pdf = FPDF(unit="mm")
    pdf.set_auto_page_break(False)
    pdf.set_creator("pyarchinit-photogrammetry")
    for page in pages:
        pdf.add_page(format=(page.width, page.height))
        pdf.set_fill_color(0)
        pdf.set_draw_color(0)
        for item in page.items:
            kind = item[0]
            if kind == "target":
                _, tt, code, cx, cy, size = item
                if circular.is_circular(tt):
                    for shape in _circular_shapes(tt, code, cx, cy, size):
                        if shape[0] == "sector":
                            _, r0, r1, a0, a1 = shape
                            pts = _arc(cx, cy, r1, a0, a1, 0.5) + _arc(cx, cy, r0, a1, a0, 0.5)
                        else:
                            _, r, black = shape
                            pdf.set_fill_color(0 if black else 255)
                            pts = _arc(cx, cy, r, 0.0, 360.0, 0.5)[:-1]
                        pdf.polygon([(float(x), float(y)) for x, y in pts], style="F")
                        pdf.set_fill_color(0)
                else:
                    cells = _aruco_cells(tt, code)
                    cell = size / cells.shape[0]
                    x0, y0 = cx - size / 2, cy - size / 2
                    for r, c in zip(*np.nonzero(cells)):
                        # a hair wider than the cell so that adjacent cells leave no white seam
                        pdf.rect(x0 + c * cell, y0 + r * cell, cell + 0.01, cell + 0.01, style="F")
            elif kind == "line":
                _, x0, y0, x1, y1, w = item
                pdf.set_line_width(w)
                pdf.line(x0, y0, x1, y1)
            elif kind == "text":
                _, x, y, text, size, anchor = item
                pdf.set_font("helvetica", size=size / 25.4 * 72)
                text = _pdf_text(text)
                w = pdf.get_string_width(text)
                pdf.text(x - (w / 2 if anchor[0] == "m" else 0), y + 0.75 * size, text)  # top -> baseline
    pdf.output(str(path))


# ------------------------------------------------------------------ SVG
def page_svg(page: Page) -> str:
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{page.width:g}mm" height="{page.height:g}mm" '
           f'viewBox="0 0 {page.width:g} {page.height:g}">', f'<rect width="{page.width:g}" height="{page.height:g}" '
           'fill="white"/>']

    def pt(cx, cy, r, a):
        t = math.radians(a)
        return f"{cx + r * math.cos(t):.4f} {cy - r * math.sin(t):.4f}"

    for item in page.items:
        kind = item[0]
        if kind == "target":
            _, tt, code, cx, cy, size = item
            if circular.is_circular(tt):
                for shape in _circular_shapes(tt, code, cx, cy, size):
                    if shape[0] == "sector":
                        _, r0, r1, a0, a1 = shape
                        large = 1 if a1 - a0 > 180 else 0
                        # counter-clockwise on the page is sweep 0 with y down
                        out.append(f'<path d="M {pt(cx, cy, r1, a0)} A {r1:.4f} {r1:.4f} 0 {large} 0 '
                                   f'{pt(cx, cy, r1, a1)} L {pt(cx, cy, r0, a1)} A {r0:.4f} {r0:.4f} 0 {large} 1 '
                                   f'{pt(cx, cy, r0, a0)} Z" fill="black"/>')
                    else:
                        _, r, black = shape
                        out.append(f'<circle cx="{cx:.4f}" cy="{cy:.4f}" r="{r:.4f}" '
                                   f'fill="{"black" if black else "white"}"/>')
            else:
                cells = _aruco_cells(tt, code)
                cell = size / cells.shape[0]
                x0, y0 = cx - size / 2, cy - size / 2
                rects = "".join(f"M{x0 + c * cell:.4f} {y0 + r * cell:.4f}h{cell:.4f}v{cell:.4f}h{-cell:.4f}z"
                                for r, c in zip(*np.nonzero(cells)))
                out.append(f'<path d="{rects}" fill="black" shape-rendering="crispEdges"/>')
        elif kind == "line":
            _, x0, y0, x1, y1, w = item
            out.append(f'<line x1="{x0:.3f}" y1="{y0:.3f}" x2="{x1:.3f}" y2="{y1:.3f}" stroke="black" '
                       f'stroke-width="{w:g}"/>')
        elif kind == "text":
            _, x, y, text, size, anchor = item
            ta = "middle" if anchor[0] == "m" else "start"
            out.append(f'<text x="{x:.3f}" y="{y + 0.75 * size:.3f}" font-family="Helvetica, Arial, sans-serif" '
                       f'font-size="{size:.3f}" text-anchor="{ta}">{escape(text)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def save(pages: list[Page], path: str | Path, dpi: int = 300) -> list[Path]:
    """Write the pages by the extension of ``path``: .pdf (one vector file), .svg (vector, one file per page) or
    an image format (PNG...: one raster file per page). Returns the files written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        write_pdf(pages, path)
        return [path]
    out = []
    for i, page in enumerate(pages):
        f = path if len(pages) == 1 else path.with_name(f"{path.stem}_{i + 1}{path.suffix}")
        if suffix == ".svg":
            f.write_text(page_svg(page), encoding="utf-8")
        else:
            render_png(page, dpi).save(f, dpi=(dpi, dpi))
        out.append(f)
    return out
