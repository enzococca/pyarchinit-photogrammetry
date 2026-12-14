"""Build ``markers/circular_codes.json.gz`` from the target sheets printed with Metashape's *Print Markers*.

Each page of those PDFs (one target per page, A4) is vector graphics: black pie wedges of the coded ring, a white
disk of 2.25 dot radii over them, the black centre dot, its white hole and, outside the page, the number of the
target as text. This script reads, for every page, the number and the black sectors of the ring, writes the code
(bit ``j`` = sector ``j``, counted counter-clockwise from +x on the page, every sector ``360 / bits`` degrees) and
checks that the number is the page, that the codes are distinct after any rotation and that every geometry is the
same. Needs pypdf (not a dependency of the program)::

    python tools/circular_target_tables.py /path/to/folder/with/12bit.pdf,14bit.pdf,16bit.pdf,20bit.pdf
"""
from __future__ import annotations

import gzip
import json
import math
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "pyarchinit_photogrammetry" / "markers" / "circular_codes.json.gz"


def _page_paths(data: str):
    """(fill colour, path operations) of every filled path, and the text shown, of a content stream."""
    toks = data.split()
    stack, colour, path, paths, label = [], None, [], [], None
    for i, t in enumerate(toks):
        if t in ("m", "l"):
            path.append((t, float(stack[-2]), float(stack[-1])))
        elif t == "c":
            path.append(("c", *map(float, stack[-6:])))
        elif t == "rg":
            colour = tuple(map(float, stack[-3:]))
        elif t == "f":
            paths.append((colour, path))
            path = []
        elif t.startswith("(") and i + 1 < len(toks) and toks[i + 1] == "Tj":
            label = t[1:-1]
        else:
            stack.append(t)
            continue
        stack = []
    return paths, label


def read_family(pdf: Path, bits: int) -> list[int]:
    import pypdf

    step = 360.0 / bits
    codes, geometry = [], set()
    for number, page in enumerate(pypdf.PdfReader(str(pdf)).pages, start=1):
        paths, label = _page_paths(page.get_contents().get_data().decode("latin-1"))
        if label != str(number):
            raise ValueError(f"{pdf.name} page {number}: the target number is {label!r}")
        white = next(k for k, (c, _) in enumerate(paths) if c == (1.0, 1.0, 1.0))
        cx, cy = paths[0][1][0][1:]
        radii = tuple(round(cx - p[0][1], 3) for _, p in paths[white:])
        code = 0
        for colour, p in paths[:white]:
            pts = [(p[1][1], p[1][2])] + [(q[-2], q[-1]) for q in p[2:] if q[0] == "c"]
            angles = [math.degrees(math.atan2(y - cy, x - cx)) for x, y in pts]
            sweep = sum((b - a + 180.0) % 360.0 - 180.0 for a, b in zip(angles, angles[1:])) / step
            first = angles[0] / step
            if colour != (0.0, 0.0, 0.0) or abs(sweep - round(sweep)) > 0.02 or abs(first - round(first)) > 0.02:
                raise ValueError(f"{pdf.name} page {number}: a wedge off the sectors")
            n, first = round(sweep), round(first)
            for k in range(abs(n)):
                code |= 1 << (((first - 1 - k) if n < 0 else (first + k)) % bits)
            geometry.add(round(math.hypot(pts[0][0] - cx, pts[0][1] - cy), 2))
        geometry.add(radii)
        codes.append(code)
    mask = (1 << bits) - 1
    canonical = [min(((c >> k) | (c << (bits - k))) & mask for k in range(bits)) for c in codes]
    if len(set(canonical)) != len(codes):
        raise ValueError(f"{pdf.name}: two targets with the same code")
    print(f"{pdf.name}: {len(codes)} targets, geometry {sorted(geometry, key=str)}")
    return codes


def main(folder: str) -> None:
    tables = {}
    for bits in (12, 14, 16, 20):
        codes = read_family(Path(folder) / f"{bits}bit.pdf", bits)
        deltas = [codes[0]] + [b - a for a, b in zip(codes, codes[1:])]
        tables[str(bits)] = deltas
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump({"format": "the codes of targets 1, 2, ... as deltas", "families": tables}, f,
                  separators=(",", ":"))
    print(OUT, OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
