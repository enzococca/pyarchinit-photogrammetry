"""Circular coded targets numbered as Metashape numbers them (12, 14, 16 and 20 bit).

A target is a black centre dot of radius ``R`` (with a white hole of ``R / 12`` and a black pin of ``R / 48`` at
its centre, for aiming by hand), a white gap and a ring from ``2.25 R`` to ``3.5 R`` cut into ``bits`` equal
sectors, each black or white. The code is read counter-clockwise on the printed page: bit ``j`` is the sector from
``j * 360 / bits`` to ``(j + 1) * 360 / bits`` degrees from the +x direction. A target turned on the ground reads as
a rotation of its code, so a code is known by its smallest rotation (:func:`canonical`).

The table of the codes of targets 1, 2, 3, ... (``circular_codes.json.gz``) was read from the vector PDFs printed
with Metashape's *Print Markers* (tools/circular_target_tables.py): target ``k`` is page ``k`` and the number the
page carries. The geometry above is the one of those pages, so the sheets written here (:mod:`.targets`) print the
same targets with the same numbers, and the targets Metashape printed are detected with their numbers.

Detection (:func:`detect`): dark blobs of an adaptive threshold on a pyramid of the photo, kept when they are
compact and elliptical; the edge of the dot found at sub-pixel precision on rays (the crossing of the level half way
between the dot and the gap) and an ellipse fitted to it; the gap checked white; the ring read through the affine map
of that ellipse on three radii, with the phase of the sectors searched; the code accepted only when every sector is
clearly black or white and the code is in the table. The centre is the centre of the ellipse of the dot, in OpenCV's
pixel convention (the centre of the first pixel at 0, 0).
"""
from __future__ import annotations

import gzip
import json
import math
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

FAMILIES = {"circular_12bit": 12, "circular_14bit": 14, "circular_16bit": 16, "circular_20bit": 20}
LABELS = {name: f"Cerchi codificati {bits} bit (compatibili Metashape)" for name, bits in FAMILIES.items()}

# radii in centre-dot radii, as on the printed pages
RING_INNER = 2.25
RING_OUTER = 3.5
HOLE = 1.0 / 12.0
PIN = 1.0 / 48.0

_TABLE = Path(__file__).with_name("circular_codes.json.gz")


def is_circular(target_type: str) -> bool:
    return target_type in FAMILIES


def bits_of(target_type: str) -> int:
    try:
        return FAMILIES[target_type]
    except KeyError:
        raise ValueError(f"unknown circular target type {target_type!r}; choose one of {sorted(FAMILIES)}") from None


@lru_cache(maxsize=None)
def _codes(bits: int) -> np.ndarray:
    with gzip.open(_TABLE, "rt", encoding="utf-8") as f:
        deltas = json.load(f)["families"][str(bits)]
    return np.cumsum(np.asarray(deltas, np.int64))


@lru_cache(maxsize=None)
def _numbers(bits: int) -> dict[int, int]:
    return {canonical(int(c), bits): i + 1 for i, c in enumerate(_codes(bits))}


def canonical(code: int, bits: int) -> int:
    """The smallest of the rotations of ``code`` (``bits`` sectors)."""
    mask = (1 << bits) - 1
    return min(((code >> k) | (code << (bits - k))) & mask for k in range(bits))


def count(target_type: str) -> int:
    """How many targets the family has (numbered from 1)."""
    return len(_codes(bits_of(target_type)))


def code_of(target_type: str, number: int) -> int:
    """The code of target ``number`` as printed (bit ``j`` = sector ``j``, counter-clockwise from +x)."""
    codes = _codes(bits_of(target_type))
    if not 1 <= int(number) <= len(codes):
        raise ValueError(f"target {number} out of range for {target_type}: 1 to {len(codes)}")
    return int(codes[int(number) - 1])


def number_of(target_type: str, code: int) -> int | None:
    """The number of the target with ``code`` in any rotation, None when the family has no such target."""
    bits = bits_of(target_type)
    return _numbers(bits).get(canonical(int(code), bits))


def black_sectors(target_type: str, number: int) -> list[tuple[float, float]]:
    """The black arcs of the ring of a target: (start, end) in degrees, counter-clockwise from +x, end > start;
    runs of adjacent black sectors joined."""
    bits = bits_of(target_type)
    code = code_of(target_type, number)
    step = 360.0 / bits
    black = [(code >> j) & 1 for j in range(bits)]
    start = next(j for j in range(bits) if not black[j])  # a white sector exists in every code
    runs, j0 = [], None
    for k in range(1, bits + 1):
        j = (start + k) % bits
        if black[j] and j0 is None:
            j0 = start + k
        if not black[j] and j0 is not None:
            runs.append((j0 * step % 360.0, (j0 * step % 360.0) + (start + k - j0) * step))
            j0 = None
    return runs


def target_image(target_type: str, number: int, size_px: int = 700, margin: float = 0.0) -> np.ndarray:
    """The target drawn (white background, grey anti-aliased edges), uint8; ``size_px`` is the outer diameter of
    the ring and ``margin`` a white border in dot radii. Image rows go down, so counter-clockwise on the page is
    counter-clockwise on screen."""
    radius = size_px / (2.0 * RING_OUTER)
    side = int(round(size_px + 2 * margin * radius))
    ss = 4
    yy, xx = np.mgrid[0:side * ss, 0:side * ss].astype(np.float32)
    c = side * ss / 2.0
    x, y = (xx + 0.5 - c) / (radius * ss), -(yy + 0.5 - c) / (radius * ss)
    r = np.hypot(x, y)
    ang = np.degrees(np.arctan2(y, x)) % 360.0
    black = r <= 1.0
    black &= ~(r <= HOLE) | (r <= PIN)
    ring = (r >= RING_INNER) & (r <= RING_OUTER)
    for a0, a1 in black_sectors(target_type, number):
        black |= ring & (((ang - a0) % 360.0) < (a1 - a0))
    img = np.where(black, 0.0, 255.0).astype(np.float32)
    return cv2.resize(img, (side, side), interpolation=cv2.INTER_AREA).round().astype(np.uint8)


# ------------------------------------------------------------------ detection
def _grey(image: np.ndarray) -> np.ndarray:
    """The darkest channel: black or coloured ink on white paper keeps the most contrast."""
    if image.ndim == 3:
        image = image.min(axis=2)
    if image.dtype != np.uint8:
        image = cv2.normalize(image, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    return image


def _candidates(grey: np.ndarray, min_r: float, max_r: float) -> list[tuple[float, float, float]]:
    """Compact dark blobs: (x, y, equivalent radius) in full-resolution pixels, from every level of a pyramid."""
    out = []
    level, img, scale = 0, grey, 1.0
    while True:
        lo, hi = max(min_r / scale, 1.6), 14.0
        if lo < hi:
            # a dark spot is darker than the mean around it; the gap of a target is wider than its dot radius
            binary = cv2.adaptiveThreshold(img, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 12)
            n, _, stats, cents = cv2.connectedComponentsWithStats(binary, connectivity=8)
            area = stats[:, cv2.CC_STAT_AREA].astype(np.float64)
            bw, bh = stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT]
            fill = area / np.maximum(bw * bh, 1)
            aspect = np.maximum(bw, bh) / np.maximum(np.minimum(bw, bh), 1)
            keep = ((area >= math.pi * lo * lo * 0.6) & (area <= math.pi * hi * hi * 1.3) & (fill > 0.45)
                    & (fill < 0.92) & (aspect < 4.0) & (np.minimum(bw, bh) >= 3))
            keep[0] = False
            for i in np.flatnonzero(keep):
                r = math.sqrt(area[i] / math.pi) * scale
                if r <= max_r:
                    out.append(((cents[i, 0] + 0.5) * scale - 0.5, (cents[i, 1] + 0.5) * scale - 0.5, r))
        if min(img.shape) < 96 or hi * scale >= max_r:
            break
        img = cv2.pyrDown(img)
        scale *= 2.0
        level += 1
    return out


def _sample(grey: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Bilinear samples of ``grey`` at the points (x, y), in the shape of x (remap takes at most 32767 rows)."""
    shape = np.shape(x)
    xf, yf = np.ravel(x).astype(np.float32), np.ravel(y).astype(np.float32)
    n = len(xf)
    cols = 4096 if n > 4096 else max(n, 1)
    pad = (-n) % cols
    if pad:
        xf, yf = np.concatenate([xf, np.zeros(pad, np.float32)]), np.concatenate([yf, np.zeros(pad, np.float32)])
    xf, yf = xf.reshape(-1, cols), yf.reshape(-1, cols)
    out = np.concatenate([cv2.remap(grey, xf[i:i + 30000], yf[i:i + 30000], cv2.INTER_LINEAR,
                                    borderMode=cv2.BORDER_REPLICATE) for i in range(0, len(xf), 30000)])
    return out.ravel()[:n].reshape(shape)


def _ring_points(c, E, radii, angles):
    """Image points of the target points at ``radii`` (dot radii) and page ``angles`` (radians, counter-clockwise,
    y up) through the affine map ``E`` (unit circle -> ellipse of the dot)."""
    u = np.cos(angles)[None, :] * radii[:, None]
    v = -np.sin(angles)[None, :] * radii[:, None]
    return c[0] + E[0, 0] * u + E[0, 1] * v, c[1] + E[1, 0] * u + E[1, 1] * v


def _ellipse_matrix(axes, angle_deg):
    t = math.radians(angle_deg)
    rot = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    return rot @ np.diag([axes[0] / 2.0, axes[1] / 2.0])


_RAYS = np.linspace(0, 2 * math.pi, 48, endpoint=False)
_PROFILE = np.linspace(0.15, 1.9, 36)


def _refine(grey, c, E):
    """Sub-pixel ellipse of the dot: on rays from the centre the crossing of the level half way between the dot and
    the gap. Returns (centre, E, dark, light) or None."""
    for _ in range(3):
        xs, ys = _ring_points(c, E, _PROFILE, _RAYS)
        prof = _sample(grey, xs, ys).astype(np.float64).T  # rays x radii
        inner = prof[:, (_PROFILE > 0.25) & (_PROFILE < 0.6)]
        outer = prof[:, (_PROFILE > 1.4) & (_PROFILE < 1.9)]
        dark, light = float(inner.mean()), float(outer.mean())
        if light - dark < 20 or dark > 0.55 * light:
            return None
        t = 0.5 * (dark + light)
        start = int(np.searchsorted(_PROFILE, 0.5))
        above = prof[:, start:] >= t
        has = above.any(axis=1)
        i = start + np.argmax(above, axis=1)
        k = np.flatnonzero(has & (i > 0))
        i = i[k]
        p0, p1 = prof[k, i - 1], prof[k, i]
        f = (t - p0) / np.maximum(p1 - p0, 1e-9)
        pts = np.column_stack([xs[i - 1, k] + f * (xs[i, k] - xs[i - 1, k]), ys[i - 1, k] + f * (ys[i, k] - ys[i - 1, k]),
                               _PROFILE[i - 1] + f * (_PROFILE[i] - _PROFILE[i - 1])])
        if len(pts) < 24:
            return None
        P = pts
        good = np.abs(P[:, 2] - np.median(P[:, 2])) < 0.25
        if good.sum() < 20:
            return None
        # the gap is light all round
        if np.mean(outer > t) < 0.9:
            return None
        (cx, cy), axes, ang = cv2.fitEllipse(P[good, :2].astype(np.float32))
        if not (np.isfinite(cx) and min(axes) > 1.5):
            return None
        c_new, E_new = np.array([cx, cy]), _ellipse_matrix(axes, ang)
        moved = np.hypot(*(c_new - c))
        c, E = c_new, E_new
        if moved < 0.01:
            break
    return c, E, dark, light


_PER = 8  # samples per sector on the ring


@lru_cache(maxsize=None)
def _templates(bits: int) -> np.ndarray:
    """The spectra of the ring profiles of every target of the family (zero mean, unit norm; ``_PER`` samples per
    sector, black = 1), for the circular correlation with a measured profile."""
    codes = _codes(bits)
    sector = (np.arange(bits * _PER) + 0.5) // _PER
    prof = ((codes[:, None] >> sector[None, :].astype(np.int64)) & 1).astype(np.float64)
    prof -= prof.mean(axis=1, keepdims=True)
    prof /= np.linalg.norm(prof, axis=1, keepdims=True)
    return np.conj(np.fft.rfft(prof, axis=1))


def _ring_profile(grey, c, E, bits):
    n = bits * _PER
    angles = (np.arange(n) + 0.0) * (2 * math.pi / n)
    xs, ys = _ring_points(c, E, np.array([2.65, 2.875, 3.1]), angles)
    return _sample(grey, xs, ys).astype(np.float64)


def _read_ring(grey, c, E, bits, dark, light):
    """The number of the target whose ring best correlates with the ring around the dot, the correlation
    (``corr``, 0 to 1), the next best of another target (``second``) and how dark the black of the ring is
    (``depth``: the contrast of the ring in units of the contrast of the dot)."""
    rings = _ring_profile(grey, c, E, bits)
    v = rings.mean(axis=0)
    # the sectors are radial: the inner and the outer circle of the ring read alike
    a, b = rings[0] - rings[0].mean(), rings[2] - rings[2].mean()
    q = {"radial": float(a @ b / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-9)),
         "depth": float((np.percentile(v, 95) - np.percentile(v, 5)) / max(light - dark, 1e-9))}
    d = -(v - v.mean())  # black = high, as in the templates
    norm = np.linalg.norm(d)
    if norm < 1e-9:
        return None, dict(q, corr=0.0, second=0.0)
    full = np.fft.irfft(np.fft.rfft(d / norm)[None, :] * _templates(bits), n=len(v), axis=1)
    corr = full.max(axis=1)
    order = np.argpartition(-corr, 1)[:2] if len(corr) > 1 else np.array([0, 0])
    i, j = (order if corr[order[0]] >= corr[order[1]] else order[::-1])
    q.update(corr=float(corr[i]), second=float(corr[j]))
    # the levels of the black and white sectors of the best target, against the dot and the gap
    shift = int(np.argmax(full[i]))
    sector = (np.arange(len(v)) + 0.5) // _PER
    black = np.roll(((int(_codes(bits)[i]) >> sector.astype(np.int64)) & 1).astype(bool), shift)
    span = max(light - dark, 1e-9)
    q["white"] = float((light - np.median(v[~black])) / span)
    q["black"] = float((np.median(v[black]) - dark) / span)
    # paper: the white of the ring is even, and outside the ring (4 dot radii) it is light again
    edge = np.abs(((np.arange(len(v)) - shift) % _PER) - (_PER - 1) / 2) < (_PER / 2 - 1.5)  # away from sector edges
    q["spread"] = float(np.std(rings[:, ~black & edge]) / span) if (~black & edge).any() else 1.0
    n = len(v)
    ox, oy = _ring_points(c, E, np.array([3.95, 4.2]), np.arange(n) * (2 * math.pi / n))
    q["outside"] = float(np.mean(_sample(grey, ox, oy) > 0.5 * (dark + light)))
    return int(i) + 1, q


# what a ring must show to be read (see detect): the correlation of its inner and outer circle, how far its black is
# from the black of the dot and how its contrast compares with the dot's (in units of the contrast of the dot); and
# that it is printed on paper: its white is even ("spread", the deviation of the white sectors) and the paper goes on
# outside the ring ("outside", the share of light at 4 dot radii). On light ground a page cut at the ring still
# passes; on dark ground about half a dot radius of paper must show beyond the ring.
# Rings of stones on gravel read as targets with a high correlation but fail these two.
_LIMITS = {"radial": 0.5, "black": 0.95, "depth": 0.1, "spread": 0.08, "outside": 0.6}

_SCREEN = np.linspace(0, 2 * math.pi, 16, endpoint=False)


def _prescreen(grey: np.ndarray, cands: list, min_radius: float) -> list:
    """The candidates whose surroundings look like a target: a dark centre, darker than half the light around it,
    and a light gap all round (one sampling for all of them)."""
    cands = [c for c in cands if c[2] >= 0.8 * min_radius]
    if not cands:
        return []
    a = np.asarray(cands, np.float64)
    x, y, r = a[:, 0:1], a[:, 1:2], a[:, 2:3]
    cs, sn = np.cos(_SCREEN)[None], np.sin(_SCREEN)[None]

    def ring(radii):
        return _sample(grey, np.hstack([x + k * r * cs for k in radii]), np.hstack([y + k * r * sn for k in radii]))

    inner = ring((0.3, 0.55)).astype(np.float32)
    gap = ring((1.5, 1.75, 2.0)).astype(np.float32)
    dark, light = inner.mean(axis=1), gap.mean(axis=1)
    t = 0.5 * (dark + light)
    ok = ((light - dark >= 20) & (dark <= 0.6 * light) & (np.mean(gap >= t[:, None], axis=1) >= 0.85)
          & (np.mean(inner < t[:, None], axis=1) >= 0.85)
          # paper: the gap is evenly light and the dot evenly dark, unlike the dark spots of a textured ground
          & (gap.std(axis=1) <= 0.33 * (light - dark)) & (inner.std(axis=1) <= 0.3 * (light - dark)))
    return [cands[i] for i in np.flatnonzero(ok)]


def detect(image: np.ndarray, target_type: str = "circular_12bit", min_radius: float = 3.5,
           max_radius: float | None = None, min_corr: float = 0.82, min_margin: float | None = None,
           _debug: bool = False) -> list[dict]:
    """Circular coded targets in a photo (BGR or grey). Returns dicts with ``code`` (the number of the target),
    ``center`` (x, y; OpenCV pixel convention: the centre of the first pixel is 0, 0), ``radius`` (of the dot in
    pixels), ``axes`` (the semi-axes of the ellipse of the dot), ``corr`` (the correlation of the ring with the
    target's code, 0 to 1) and ``margin`` (how much better it is than any other target of the family).

    ``min_radius`` / ``max_radius``: the radius of the centre dot in pixels (the whole target is 7 radii across;
    default 3.5 px, up to a sixth of the photo). ``min_corr`` and ``min_margin`` (default ``1.7 / bits``) decide when
    a ring reads as a target."""
    bits = bits_of(target_type)
    min_margin = 1.7 / bits if min_margin is None else min_margin
    grey = _grey(image)
    h, w = grey.shape[:2]
    max_radius = max_radius or min(h, w) / 6.0
    found = []
    for x, y, r in _prescreen(grey, _candidates(grey, min_radius, max_radius), min_radius):
        # a ring and its gap must fit in the photo
        if x < RING_INNER * r or y < RING_INNER * r or x > w - 1 - RING_INNER * r or y > h - 1 - RING_INNER * r:
            continue
        ref = _refine(grey, np.array([x, y]), np.eye(2) * r)
        if ref is None:
            continue
        c, E, dark, light = ref
        rad = math.sqrt(abs(np.linalg.det(E)))
        sv = np.linalg.svd(E, compute_uv=False)
        if not (min_radius <= rad <= max_radius) or sv[0] / sv[1] > 4.0 or dark > 0.5 * light:
            continue
        # the gap between the dot and the ring is light all round, the dot dark
        t = 0.5 * (dark + light)
        gx, gy = _ring_points(c, E, np.array([1.45, 1.75, 2.0]), np.linspace(0, 2 * math.pi, 64, endpoint=False))
        if np.mean(_sample(grey, gx, gy) > t) < 0.92:
            continue
        dx, dy = _ring_points(c, E, np.array([0.3, 0.55, 0.75]), np.linspace(0, 2 * math.pi, 24, endpoint=False))
        if np.mean(_sample(grey, dx, dy) < t) < 0.92:
            continue
        number, q = _read_ring(grey, c, E, bits, dark, light)
        q.update(contrast=light - dark, ratio=dark / max(light, 1.0))
        margin = q["corr"] - q["second"]
        # the ring reads as one target and no other, its sectors are radial, its white is the white of the gap
        # and its black nearly the black of the dot
        good = (number is not None and q["corr"] >= min_corr and margin >= min_margin and q["radial"] >= _LIMITS["radial"]
                and -0.2 <= q["white"] <= 0.25 and q["black"] <= _LIMITS["black"] and _LIMITS["depth"] <= q["depth"] <= 1.4
                and q["spread"] <= _LIMITS["spread"] and q["outside"] >= _LIMITS["outside"])
        if not (good or _debug):
            continue
        found.append({"code": number, "center": np.array([float(c[0]), float(c[1])]), "radius": rad,
                      "axes": (float(sv[0]), float(sv[1])), "corr": q["corr"], "margin": margin, "quality": q})
    if _debug:
        return found
    return _dedup(found)


def _dedup(found: list[dict]) -> list[dict]:
    """One detection per place and per number. Pyramid levels and split blobs find a dot twice, and a black sector
    of a ring can pass for the dot of another target: nothing is kept on the ring of a better one. The better
    supported come first - a clear ring (correlation, margin) on a larger dot - so a small doubtful detection with
    the same number does not evict a real one."""
    found.sort(key=lambda d: -(d["corr"] * d["margin"] * d["radius"]))
    kept: list[dict] = []
    for d in found:
        if any(np.hypot(*(d["center"] - k["center"])) < RING_OUTER * k["radius"] + d["radius"] or d["code"] == k["code"]
               for k in kept):
            continue
        kept.append(d)
    return kept
