"""Coded targets: printable sheets and automatic detection.

Two kinds of targets:

* ArUco / AprilTag squares (OpenCV). The *marker point* is the centre of the square, computed in the photo as the
  intersection of the diagonals of the four detected corners (the projective image of the centre). On the printed
  sheet small ticks around each target point to that centre.
* circular coded targets of 12, 14, 16 and 20 bit (:mod:`.circular`) with the numbering of Metashape: the marker
  point is the centre of the dot; their numbers start from 1.

Sheets, scale bars and turntable mats are written as PNG (raster), PDF or SVG (vector) by :mod:`.sheets`.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from ..core.marker import Marker, Projection
from ..core.progress import Progress, as_progress
from . import circular
from .sheets import Page, save

TARGET_TYPES = {
    "aruco_4x4_50": cv2.aruco.DICT_4X4_50,
    "aruco_4x4_100": cv2.aruco.DICT_4X4_100,
    "aruco_4x4_250": cv2.aruco.DICT_4X4_250,
    "aruco_5x5_100": cv2.aruco.DICT_5X5_100,
    "aruco_5x5_250": cv2.aruco.DICT_5X5_250,
    "aruco_6x6_250": cv2.aruco.DICT_6X6_250,
    "aruco_7x7_250": cv2.aruco.DICT_7X7_250,
    "apriltag_16h5": cv2.aruco.DICT_APRILTAG_16h5,
    "apriltag_25h9": cv2.aruco.DICT_APRILTAG_25h9,
    "apriltag_36h11": cv2.aruco.DICT_APRILTAG_36h11,
}

PAGE_SIZES_MM = {"A4": (210, 297), "A3": (297, 420), "A2": (420, 594), "Letter": (216, 279)}


def target_type_names() -> list[str]:
    """Every target type: the ArUco / AprilTag dictionaries and the circular coded targets."""
    return list(TARGET_TYPES) + list(circular.FAMILIES)


def _dictionary(target_type: str):
    try:
        return cv2.aruco.getPredefinedDictionary(TARGET_TYPES[target_type])
    except KeyError:
        raise ValueError(f"unknown target type {target_type!r}; choose one of {target_type_names()}") from None


def dictionary_size(target_type: str) -> int:
    """How many targets the type has: ArUco / AprilTag codes go from 0 to size - 1, circular targets from 1 to
    size."""
    if circular.is_circular(target_type):
        return circular.count(target_type)
    return int(_dictionary(target_type).bytesList.shape[0])


def code_start(target_type: str) -> int:
    """The first code of a type: 1 for the circular targets (as Metashape numbers them), 0 for the others."""
    return 1 if circular.is_circular(target_type) else 0


def check_codes(target_type: str, codes: Iterable[int]) -> list[int]:
    """The codes as a list; ValueError when one does not exist in the type."""
    codes = [int(c) for c in codes]
    lo, n = code_start(target_type), dictionary_size(target_type)
    bad = [c for c in codes if not lo <= c < lo + n]
    if bad:
        raise ValueError(f"codes {bad[:5]} out of range for {target_type}: {lo} to {lo + n - 1}")
    return codes


def parse_codes(text: str) -> list[int]:
    """Codes written as ranges and lists: "0-11", "1,5,7", "1-3, 9"; an empty text gives an empty list."""
    codes: list[int] = []
    for part in str(text or "").split(","):
        part = part.strip()
        if not part:
            continue
        a, sep, b = part.partition("-")
        codes += list(range(int(a), int(b) + 1)) if sep else [int(a)]
    return codes


def target_image(target_type: str, code: int, size_px: int = 600) -> np.ndarray:
    """The black-and-white pattern of one target (no quiet zone), uint8; ``size_px``: the side of the square, or
    the outer diameter of the ring of a circular target."""
    check_codes(target_type, [code])
    if circular.is_circular(target_type):
        return circular.target_image(target_type, code, size_px)
    return cv2.aruco.generateImageMarker(_dictionary(target_type), int(code), int(size_px), borderBits=1)


def _place_target(page: Page, target_type: str, code: int, cx: float, cy: float, size: float,
                  label: str | None) -> None:
    """A target and its label on a page (millimetres); ArUco / AprilTag squares get ticks pointing to the centre,
    circular targets have their dot."""
    page.target(target_type, code, cx, cy, size)
    half = size / 2
    if circular.is_circular(target_type):
        below = half + size * 0.05
    else:
        gap, tick = size * 0.06, size * 0.12
        for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            x0, y0 = cx + sx * (half + gap), cy + sy * (half + gap)
            page.line(x0, y0, x0 + sx * tick, y0 + sy * tick, max(0.1, size / 150))
        below = half + gap + tick + size * 0.05
    if label:
        page.text(cx, cy + below, label, max(2.2, min(size / 9, 8.0)), anchor="mt")


def _label(target_type: str, code: int, size: float) -> str:
    if circular.is_circular(target_type):
        return f"target {code}  {circular.bits_of(target_type)} bit  {size:g} mm"
    return f"{code}  {target_type}  {size:g} mm"


def generate_sheet(path: str | Path, target_type: str = "aruco_4x4_50", codes: Iterable[int] | None = None,
                   marker_size_mm: float | None = 40.0, page: str = "A4", dpi: int = 300, margin_mm: float = 12.0,
                   labels: bool = True, single: bool = False) -> list[Path]:
    """Write printable sheets (PNG, PDF or SVG by extension) with the given target codes.

    Returns the written files (one per page for PNG and SVG, one multi-page PDF; PDF and SVG are vector).
    ``marker_size_mm``: the side of the black square, or the outer diameter of the ring of a circular target, when
    printed at 100%. ``single``: one target per page, as large as the page allows when ``marker_size_mm`` is None.
    Codes default to the first twelve of the type.
    """
    lo = code_start(target_type)
    codes = (list(range(lo, lo + min(12, dictionary_size(target_type)))) if codes is None
             else check_codes(target_type, codes))
    pw_mm, ph_mm = PAGE_SIZES_MM[page]
    room = 1.35 if circular.is_circular(target_type) else 1.9  # a target with its ticks and label
    pages = []
    if single:
        fit = min(pw_mm - 2 * margin_mm, (ph_mm - 2 * margin_mm - 30) / 1.15)
        size = fit if marker_size_mm is None else float(marker_size_mm)
        if size > fit + 1e-9:
            raise ValueError(f"a target of {size:g} mm does not fit on {page}: at most {fit:.0f} mm")
        for code in codes:
            pg = Page(pw_mm, ph_mm)
            _place_target(pg, target_type, code, pw_mm / 2, margin_mm + 5 + size / 2, size,
                          _label(target_type, code, size) if labels else None)
            pg.ruler(margin_mm, ph_mm - margin_mm)
            pages.append(pg)
        return save(pages, path, dpi)
    size = 40.0 if marker_size_mm is None else float(marker_size_mm)
    cell_mm = size * room
    cols = max(1, int((pw_mm - 2 * margin_mm) // cell_mm))
    rows = max(1, int((ph_mm - 2 * margin_mm - 20) // cell_mm))
    per_page = cols * rows
    for start in range(0, len(codes), per_page):
        pg = Page(pw_mm, ph_mm)
        for i, code in enumerate(codes[start:start + per_page]):
            r, c = divmod(i, cols)
            cx = margin_mm + (c + 0.5) * cell_mm
            cy = margin_mm + (r + 0.45) * cell_mm
            _place_target(pg, target_type, code, cx, cy, size, _label(target_type, code, size) if labels else None)
        pg.ruler(margin_mm, ph_mm - margin_mm)
        pages.append(pg)
    return save(pages, path, dpi)


def scale_bar_codes(target_type: str = "aruco_4x4_50", count: int = 1) -> list[tuple[int, int]]:
    """The code pairs of printed scale bars: the last codes of the type (target sheets and turntable mats start
    from the first)."""
    last = code_start(target_type) + dictionary_size(target_type) - 1
    return [(last - 1 - 2 * i, last - 2 * i) for i in range(count)]


def generate_scale_bar(path: str | Path, target_type: str = "aruco_4x4_50", codes=None, distance_mm: float = 200.0,
                       marker_size_mm: float = 40.0, page: str = "A4", dpi: int = 300,
                       count: int = 1) -> tuple[list[Path], Path]:
    """Printable scale bars: two coded targets whose centres are ``distance_mm`` apart on a
    landscape page, a 10 cm ruler to check that it was printed at 100 %, and the CSV of the bars
    (``marker_a,marker_b,distance`` with the target codes and metres) to import once the targets
    are detected - glue the page on something rigid. ``codes``: the pairs of codes, default
    :func:`scale_bar_codes`. Returns ``(pages, csv)``."""
    path = Path(path)
    pairs = [tuple(int(c) for c in pair) for pair in codes] if codes else scale_bar_codes(target_type, count)
    check_codes(target_type, [c for pair in pairs for c in pair])
    ph_mm, pw_mm = PAGE_SIZES_MM[page]  # landscape
    margin = 12.0
    room = 1.0 if circular.is_circular(target_type) else 1.4
    if distance_mm + room * marker_size_mm > pw_mm - 2 * margin:
        raise ValueError(f"{distance_mm:g} mm between targets of {marker_size_mm:g} mm do not fit on {page}: "
                         f"at most {pw_mm - 2 * margin - room * marker_size_mm:g} mm")
    pages = []
    for a, b in pairs:
        pg = Page(pw_mm, ph_mm)
        cy = ph_mm / 2
        for code, x_mm in ((a, pw_mm / 2 - distance_mm / 2), (b, pw_mm / 2 + distance_mm / 2)):
            _place_target(pg, target_type, code, x_mm, cy, marker_size_mm, f"{code}")
        pg.text(pw_mm / 2, margin, f"Barra di scala {a}-{b}: {distance_mm:g} mm tra i centri "
                f"({target_type}, target di {marker_size_mm:g} mm)", 4.5, anchor="mt")
        pg.text(pw_mm / 2, margin + 7, "Stampa al 100% e incolla su un supporto rigido; se il righello non misura "
                "10 cm, correggi la distanza della barra", 3.2, anchor="mt")
        pg.ruler(margin, ph_mm - margin)
        pages.append(pg)
    files = save(pages, path, dpi)
    csv = path.with_suffix(".csv")
    csv.write_text("marker_a,marker_b,distance\n" + "".join(f"{a},{b},{distance_mm / 1000:.5f}\n" for a, b in pairs),
                   encoding="utf-8")
    return files, csv


def turntable_layout(n_targets: int = 12, diameter_mm: float = 180.0,
                     first_code: int = 0) -> dict[int, tuple[float, float, float]]:
    """Code -> (x, y, z) in metres of the targets of a turntable mat (z = 0, origin = rotation axis)."""
    r = diameter_mm / 2000.0
    return {first_code + i: (r * math.cos(2 * math.pi * i / n_targets), r * math.sin(2 * math.pi * i / n_targets), 0.0)
            for i in range(n_targets)}


def generate_turntable_mat(path: str | Path, target_type: str = "aruco_4x4_50", n_targets: int = 12,
                           diameter_mm: float = 180.0, marker_size_mm: float = 22.0, page: str = "A3",
                           dpi: int = 300, first_code: int | None = None,
                           ) -> tuple[list[Path], dict[int, tuple[float, float, float]]]:
    """A ring of coded targets to glue on a turntable. The object stands in the
    middle; the known target layout gives scale, a vertical axis and the rotation
    centre, so the scan comes out levelled and in millimetres.

    Returns the written files and the target coordinates (metres) to use as reference.
    ``first_code``: the code of the first target (default the first of the type).
    """
    start = code_start(target_type) if first_code is None else int(first_code)
    check_codes(target_type, range(start, start + n_targets))
    pw_mm, ph_mm = PAGE_SIZES_MM[page]
    pg = Page(pw_mm, ph_mm)
    cx_mm, cy_mm = pw_mm / 2, ph_mm / 2 - 10
    layout = turntable_layout(n_targets, diameter_mm, start)
    for code, (x, y, _) in layout.items():
        # page y axis points down: flip so the mat matches the right-handed layout seen from above
        _place_target(pg, target_type, code, cx_mm + x * 1000, cy_mm - y * 1000, marker_size_mm, str(code))
    pg.line(cx_mm - 6, cy_mm, cx_mm + 6, cy_mm, 0.3)
    pg.line(cx_mm, cy_mm - 6, cx_mm, cy_mm + 6, 0.3)
    pg.text(10, 10, f"Turntable mat {target_type} - ring {diameter_mm:g} mm - targets {marker_size_mm:g} mm", 4)
    pg.ruler(12, ph_mm - 12)
    return save([pg], Path(path), dpi), layout


def detect(image: np.ndarray, target_type: str = "aruco_4x4_50") -> list[dict]:
    """Detect targets in an image (BGR or grey). Returns dicts with
    ``code``, ``center`` (x, y) and ``corners`` (4x2), sub-pixel refined; for circular targets ``code`` is the
    number of the target and there are no corners (see :func:`.circular.detect`). OpenCV pixel convention (the
    centre of the first pixel at 0, 0)."""
    if circular.is_circular(target_type):
        return circular.detect(image, target_type)
    grey = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    params.cornerRefinementWinSize = 5
    detector = cv2.aruco.ArucoDetector(_dictionary(target_type), params)
    corners, ids, _ = detector.detectMarkers(grey)
    out = []
    if ids is None:
        return out
    for c, code in zip(corners, ids.ravel()):
        q = c.reshape(4, 2).astype(float)
        out.append({"code": int(code), "corners": q, "center": _diagonal_intersection(q)})
    return out


def _diagonal_intersection(q: np.ndarray) -> np.ndarray:
    p1, p3, p2, p4 = q[0], q[2], q[1], q[3]
    a = np.array([p3 - p1, p2 - p4]).T
    t = np.linalg.solve(a, p2 - p1)[0]
    return p1 + t * (p3 - p1)


def detect_in_chunk(chunk, target_type: str = "aruco_4x4_50", cameras=None, progress: Progress | None = None,
                    min_photos: int | None = None) -> list[Marker]:
    """Detect the targets in the enabled photos and put them in the markers of the chunk (``target <code>``; the
    projections in COLMAP's pixel convention; a projection pinned by hand is kept).

    ``min_photos``: a target found in fewer photos is not added as a new marker (an existing marker keeps what was
    found). Default 2 for the circular targets - a real target on the ground is seen from several photos, while a
    ring of stones that happens to read as a target is not - and 1 for ArUco / AprilTag."""
    progress = as_progress(progress)
    if min_photos is None:
        min_photos = 2 if circular.is_circular(target_type) else 1
    existing = {m.key for m in chunk.markers}
    cams = [c for c in (cameras or chunk.cameras) if c.enabled]
    by_code = {m.code: m for m in chunk.markers if m.code is not None and m.target_type == target_type}
    touched: dict[int, Marker] = {}
    for i, cam in enumerate(cams):
        img = cv2.imread(str(cam.path), cv2.IMREAD_GRAYSCALE | cv2.IMREAD_IGNORE_ORIENTATION)
        if img is None:
            continue
        for det in detect(img, target_type):
            m = by_code.get(det["code"])
            if m is None:
                m = Marker(key=chunk._next_key(chunk.markers), label=f"target {det['code']}", code=det["code"],
                           target_type=target_type)
                chunk.markers.append(m)
                by_code[det["code"]] = m
            prev = m.projections.get(cam.key)
            if prev is None or not prev.pinned:
                # OpenCV -> COLMAP pixel convention (+0.5)
                m.projections[cam.key] = Projection(float(det["center"][0]) + 0.5, float(det["center"][1]) + 0.5, False)
            touched[m.key] = m
        progress((i + 1) / len(cams), f"Detected targets in {cam.label}")
    weak = {k for k, m in touched.items() if k not in existing and len(m.projections) < min_photos}
    if weak:
        labels = ", ".join(sorted(touched[k].label for k in weak))
        chunk.markers[:] = [m for m in chunk.markers if m.key not in weak]
        touched = {k: m for k, m in touched.items() if k not in weak}
        progress(1.0, f"Seen in fewer than {min_photos} photos, not kept: {labels}")
    if chunk.aligned_cameras:
        chunk.triangulate_markers()
    return list(touched.values())
