"""Circular coded targets numbered as Metashape numbers them: the tables of the codes, the drawing, the detection
(synthetic photos turned, in perspective, blurred, noisy and small; crops of a real drone survey checked against
Metashape's own centres), the sheets (PNG, vector PDF and SVG), the scale bars and turntable mats, the chunk and the
command line."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from pyarchinit_photogrammetry.markers import circular as C
from pyarchinit_photogrammetry.markers import targets

DATA = Path(__file__).parent / "data" / "circular_targets"
COUNTS = {"circular_12bit": 161, "circular_14bit": 561, "circular_16bit": 2001, "circular_20bit": 26013}


def _bits(*sectors):
    return sum(1 << s for s in sectors)


# ------------------------------------------------------------------ tables
def test_tables_count_unique_canonical_and_sorted():
    for family, n in COUNTS.items():
        bits = C.bits_of(family)
        codes = [C.code_of(family, k) for k in range(1, n + 1)]
        assert C.count(family) == n and targets.dictionary_size(family) == n
        # as printed, every code is already its own smallest rotation, and they grow with the number
        assert all(C.canonical(c, bits) == c for c in codes)
        assert codes == sorted(set(codes))
        assert all(bin(c).count("1") % 2 == 0 and 0 < c < (1 << bits) - 1 for c in codes)


def test_pages_read_by_hand():
    """The black sectors of a few printed pages, read on the pages (sector j from j * 360 / bits degrees,
    counter-clockwise from +x): page k is target k."""
    assert C.code_of("circular_12bit", 1) == _bits(0, 1, 2, 6)  # a quarter from +x to +y, and 180-210 degrees
    assert C.code_of("circular_12bit", 2) == _bits(0, 1, 3, 6)
    assert C.code_of("circular_12bit", 7) == _bits(0, 1, 2, 3, 4, 6)
    assert C.code_of("circular_14bit", 1) == _bits(0, 1, 2, 7)
    assert C.code_of("circular_16bit", 1) == _bits(0, 1, 2, 8)
    assert C.code_of("circular_20bit", 1) == _bits(0, 1, 2, 10)
    assert sorted(C.black_sectors("circular_12bit", 1)) == [(0.0, 90.0), (180.0, 210.0)]
    assert sorted(C.black_sectors("circular_20bit", 1)) == [(0.0, 54.0), (180.0, 198.0)]


def test_numbers_whatever_the_rotation():
    for family in COUNTS:
        bits = C.bits_of(family)
        for number in (1, 2, C.count(family) // 2, C.count(family)):
            code = C.code_of(family, number)
            for k in range(bits):
                turned = ((code << k) | (code >> (bits - k))) & ((1 << bits) - 1)
                assert C.number_of(family, turned) == number
    assert C.number_of("circular_12bit", 0b1) is None  # not a target
    with pytest.raises(ValueError):
        C.code_of("circular_12bit", 0)  # numbers start from 1, as in Metashape
    with pytest.raises(ValueError):
        targets.target_image("circular_12bit", 162)


# ------------------------------------------------------------------ detection on synthetic photos
def _scene(family, numbers, size_px, rng, angle=None, persp=0.0, blur=0.0, noise=0.0, shape=(700, 1000)):
    """Targets pasted on a textured grey ground, each turned at random (or by ``angle``), the whole photo warped by a
    perspective of strength ``persp``, blurred and noisy. Returns the photo and number -> true centre."""
    h, w = shape
    ground = cv2.resize(rng.uniform(90, 170, (h // 8, w // 8)).astype(np.float32), (w, h),
                        interpolation=cv2.INTER_CUBIC)
    img = ground.copy()
    truth = {}
    step = w / len(numbers)
    for i, n in enumerate(numbers):
        t = C.target_image(family, int(n), size_px, margin=0.9).astype(np.float32)
        side = t.shape[0]
        a = rng.uniform(0, 360) if angle is None else angle
        M = cv2.getRotationMatrix2D(((side - 1) / 2, (side - 1) / 2), a, 1.0)
        t = cv2.warpAffine(t, M, (side, side), flags=cv2.INTER_LINEAR, borderValue=255)
        cx, cy = step * (i + 0.5), h / 2 + rng.uniform(-40, 40)
        x0, y0 = int(round(cx - side / 2)), int(round(cy - side / 2))
        img[y0:y0 + side, x0:x0 + side] = t
        truth[int(n)] = np.array([x0 + (side - 1) / 2, y0 + (side - 1) / 2])
    if persp:
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        dst = np.float32([[persp * w, persp * h], [w - persp * w, 0], [w, h], [0, h - persp * h]])
        H = cv2.getPerspectiveTransform(src, dst)
        img = cv2.warpPerspective(img, H, (w, h), flags=cv2.INTER_CUBIC, borderValue=128)
        for n, p in truth.items():
            q = H @ np.array([p[0], p[1], 1.0])
            truth[n] = q[:2] / q[2]
    if blur:
        img = cv2.GaussianBlur(img, (0, 0), blur)
    if noise:
        img = img + rng.normal(0, noise, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8), truth


@pytest.mark.parametrize("family", list(COUNTS))
def test_detected_with_their_numbers_and_centres(family):
    rng = np.random.default_rng(C.bits_of(family))
    numbers = rng.choice(np.arange(1, C.count(family) + 1), 5, replace=False)
    big = {"circular_12bit": 40, "circular_14bit": 48, "circular_16bit": 56, "circular_20bit": 70}[family]
    for kw in (dict(size_px=120), dict(size_px=big, blur=0.8, noise=3.0), dict(size_px=90, persp=0.08, blur=0.6)):
        img, truth = _scene(family, numbers, rng=rng, **kw)
        found = {d["code"]: d for d in targets.detect(img, family)}
        assert set(found) == set(truth), kw
        for n, p in truth.items():
            assert np.hypot(*(found[n]["center"] - p)) < (0.35 if kw.get("persp") else 0.15), kw


def test_small_targets_of_12_bit():
    """A target 28 px across (a dot of 4 px), turned, blurred and noisy, as on a drone photo."""
    rng = np.random.default_rng(3)
    img, truth = _scene("circular_12bit", [1, 2, 3, 7, 40, 161], 28, rng, blur=0.9, noise=2.0, shape=(300, 900))
    found = {d["code"]: d for d in C.detect(img, "circular_12bit")}
    assert set(found) == set(truth)
    for n, p in truth.items():
        assert np.hypot(*(found[n]["center"] - p)) < 0.25


def test_textured_ground_gives_no_target():
    rng = np.random.default_rng(11)
    h, w = 900, 1200
    img = np.zeros((h, w), np.float32)
    for scale, amp in ((2, 60), (6, 60), (20, 50)):
        img += cv2.resize(rng.random((h // scale, w // scale)).astype(np.float32), (w, h)) * amp
    img = cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    for family in COUNTS:
        assert C.detect(img, family) == []


def test_crops_of_a_real_survey_match_metashape():
    """Four 12-bit targets about 32 px across in drone photos: the numbers and the centres Metashape's own detection
    gave (its pixel convention: the centre of the first pixel at 0.5, 0.5)."""
    centres = json.loads((DATA / "metashape_centres.json").read_text())
    for number, xy in centres.items():
        img = cv2.imread(str(DATA / f"target_{number}.png"))
        found = C.detect(img, "circular_12bit")
        assert [d["code"] for d in found] == [int(number)]
        assert np.hypot(*(found[0]["center"] + 0.5 - np.array(xy))) < 0.5


# ------------------------------------------------------------------ sheets
@pytest.mark.parametrize("family", list(COUNTS))
def test_png_sheet_round_trip(tmp_path, family):
    numbers = [1, 2, C.count(family)]
    files = targets.generate_sheet(tmp_path / "sheet.png", family, numbers, marker_size_mm=40, dpi=120)
    img = cv2.imread(str(files[0]), cv2.IMREAD_GRAYSCALE)
    assert sorted(d["code"] for d in targets.detect(img, family)) == numbers


def test_default_codes_start_from_one(tmp_path):
    files = targets.generate_sheet(tmp_path / "sheet.png", "circular_12bit", marker_size_mm=30, dpi=100)
    found = set()
    for f in files:
        found |= {d["code"] for d in targets.detect(cv2.imread(str(f), cv2.IMREAD_GRAYSCALE), "circular_12bit")}
    assert found == set(range(1, 13))
    with pytest.raises(ValueError):
        targets.generate_sheet(tmp_path / "bad.png", "circular_12bit", [0])


def test_svg_and_pdf_sheets_are_vector(tmp_path):
    svg = targets.generate_sheet(tmp_path / "s.svg", "circular_16bit", [1, 5], marker_size_mm=50)
    text = svg[0].read_text()
    assert text.count("<path") == sum(len(C.black_sectors("circular_16bit", n)) for n in (1, 5))
    assert text.count("<circle") == 6 and "target 5" in text and "<image" not in text
    pdf = targets.generate_sheet(tmp_path / "s.pdf", "circular_12bit", [1, 2, 3], marker_size_mm=50)
    raw = pdf[0].read_bytes()
    assert raw.startswith(b"%PDF") and b"/Subtype /Image" not in raw
    aruco = targets.generate_sheet(tmp_path / "a.svg", "aruco_4x4_50", [0, 1], marker_size_mm=30)
    assert "<path" in aruco[0].read_text()


@pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="needs pdftoppm to rasterise the PDF")
def test_pdf_round_trip(tmp_path):
    for family, numbers in (("circular_12bit", [1, 7, 161]), ("aruco_4x4_50", [0, 3])):
        pdf = targets.generate_sheet(tmp_path / f"{family}.pdf", family, numbers, marker_size_mm=40)[0]
        subprocess.run([shutil.which("pdftoppm"), "-r", "100", "-gray", "-png", "-singlefile", str(pdf),
                        str(tmp_path / family)], check=True, close_fds=False)
        img = cv2.imread(str(tmp_path / f"{family}.png"), cv2.IMREAD_GRAYSCALE)
        assert sorted(d["code"] for d in targets.detect(img, family)) == numbers


def test_one_target_per_page(tmp_path):
    files = targets.generate_sheet(tmp_path / "one.png", "circular_12bit", [3, 4], marker_size_mm=None, dpi=60,
                                   single=True)
    assert len(files) == 2
    for f, n in zip(files, (3, 4)):
        found = targets.detect(cv2.imread(str(f), cv2.IMREAD_GRAYSCALE), "circular_12bit")
        assert [d["code"] for d in found] == [n]
        assert found[0]["radius"] * 2 * C.RING_OUTER > 0.7 * 210 / 25.4 * 60  # most of the width of the page
    with pytest.raises(ValueError):
        targets.generate_sheet(tmp_path / "big.png", "circular_12bit", [1], marker_size_mm=400, single=True)


def test_scale_bars_and_turntable_mat(tmp_path):
    assert targets.scale_bar_codes("circular_12bit", 2) == [(160, 161), (158, 159)]
    assert targets.scale_bar_codes("aruco_4x4_50") == [(48, 49)]
    files, csv = targets.generate_scale_bar(tmp_path / "bar.png", "circular_12bit", distance_mm=150, dpi=100)
    img = cv2.imread(str(files[0]), cv2.IMREAD_GRAYSCALE)
    found = {d["code"]: d["center"] for d in targets.detect(img, "circular_12bit")}
    assert set(found) == {160, 161}
    assert abs(np.hypot(*(found[160] - found[161])) / (100 / 25.4) - 150) < 0.5
    assert csv.read_text().splitlines()[1] == "160,161,0.15000"
    files, layout = targets.generate_turntable_mat(tmp_path / "mat.png", "circular_14bit", n_targets=8,
                                                   diameter_mm=200, marker_size_mm=30, dpi=100)
    assert sorted(layout) == list(range(1, 9))
    img = cv2.imread(str(files[0]), cv2.IMREAD_GRAYSCALE)
    assert sorted(d["code"] for d in targets.detect(img, "circular_14bit")) == list(range(1, 9))


def test_parse_codes():
    assert targets.parse_codes("1-3, 7,9") == [1, 2, 3, 7, 9]
    assert targets.parse_codes("") == []
    assert targets.check_codes("circular_20bit", [26013]) == [26013]
    with pytest.raises(ValueError):
        targets.check_codes("circular_20bit", [26014])


# ------------------------------------------------------------------ metric: a rendered photo
def test_centres_in_a_rendered_photo_follow_the_colmap_convention():
    """Eight 12-bit targets on the synthetic trench, photographed from above with a distorting lens: the detected
    centres (+0.5, as detect_in_chunk stores them) are the projections of the targets in COLMAP's convention."""
    pytest.importorskip("open3d")
    from pyarchinit_photogrammetry.core.geometry import look_at
    from pyarchinit_photogrammetry.testing import synthetic as S

    scene = S.make_scene(target_type="circular_12bit")
    W, H, f, k1 = 1600, 1200, 1500.0, -0.04
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]])
    pose = look_at(np.array([2.3, 1.3, 4.6]), np.array([2.0, 1.5, 0.0]), up=(0, 1, 0))
    img = S.render(scene, pose, K, size=(W, H), k1=k1)
    found = {d["code"]: d["center"] + 0.5 for d in C.detect(img, "circular_12bit")}
    o = np.array(scene.origin)
    errs = []
    for code, xyz in scene.targets.items():
        pc = pose[:3, :3].T @ (np.array(xyz) - o - pose[:3, 3])
        x, y = pc[0] / pc[2], pc[1] / pc[2]
        d = 1 + k1 * (x * x + y * y)
        u, v = f * x * d + W / 2, f * y * d + H / 2
        if code in found:
            errs.append(math.hypot(found[code][0] - u, found[code][1] - v))
    assert len(errs) == 8
    assert max(errs) < 0.25 and abs(np.mean(errs)) < 0.12


# ------------------------------------------------------------------ chunk and command line
def test_detect_in_chunk(tmp_path):
    from pyarchinit_photogrammetry.core.document import Document

    rng = np.random.default_rng(5)
    paths, truths = [], []
    for i in range(2):
        img, truth = _scene("circular_12bit", [1, 7, 33], 60, rng, blur=0.6)
        p = tmp_path / f"photo_{i}.png"
        cv2.imwrite(str(p), img)
        paths.append(p)
        truths.append(truth)
    doc = Document()
    ch = doc.add_chunk()
    ch.add_photos(paths)
    found = ch.detect_markers("circular_12bit")
    assert sorted(m.label for m in found) == ["target 1", "target 33", "target 7"]
    for m in found:
        assert m.target_type == "circular_12bit" and len(m.projections) == 2
        for cam, truth in zip(ch.cameras, truths):
            pr = m.projections[cam.key]
            assert math.hypot(pr.x - 0.5 - truth[m.code][0], pr.y - 0.5 - truth[m.code][1]) < 0.15


def test_command_line(tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    r = CliRunner().invoke(app, ["markers", "sheet", str(tmp_path / "t.svg"), "--target-type", "circular_14bit",
                                 "--codes", "1,5,9", "--single"])
    assert r.exit_code == 0, r.output
    pages = sorted(tmp_path.glob("t_*.svg"))
    assert len(pages) == 3 and "target 9" in pages[2].read_text()
    r = CliRunner().invoke(app, ["markers", "scalebar", str(tmp_path / "b.pdf"), "--target-type", "circular_12bit"])
    assert r.exit_code == 0 and (tmp_path / "b.csv").read_text().splitlines()[1].startswith("160,161,")
    r = CliRunner().invoke(app, ["detect-markers", str(tmp_path / "x.ppg"), "--target-type", "circular_13bit"])
    assert r.exit_code != 0 and "circular_12bit" in r.output


def test_turntable_scene_of_the_demo_with_both_kinds_of_target():
    """The pottery demo's mat: ArUco by default (codes from 0), circular targets on request (numbers from 1)."""
    from pyarchinit_photogrammetry.testing import synthetic as S

    for target_type, codes in (("aruco_4x4_50", list(range(6))), ("circular_12bit", list(range(1, 7)))):
        scene = S.make_turntable_scene(n_targets=6, marker_mm=30, texel=0.0004, target_type=target_type)
        assert sorted(scene.targets) == codes, target_type


def test_one_number_twice_keeps_the_better_supported():
    """A large clear target 7 and a small blurred one with the same number: the large one is kept, whatever the
    margins of the two."""
    rng = np.random.default_rng(8)
    img, truth = _scene("circular_12bit", [7, 7], 30, rng, shape=(400, 900))
    big = C.target_image("circular_12bit", 7, 150, margin=0.9)
    img[400 // 2 - big.shape[0] // 2:400 // 2 - big.shape[0] // 2 + big.shape[0], 600:600 + big.shape[1]] = big
    raw = C.detect(img, "circular_12bit", _debug=True)
    raw = [d for d in raw if d["code"] == 7]
    small = min(raw, key=lambda d: d["radius"])
    small["margin"] = 0.9  # a small one that reads better than the large one
    kept = C._dedup(raw)
    assert len(kept) == 1 and kept[0]["radius"] > 10


def test_a_circular_target_seen_in_one_photo_only_is_left_out(tmp_path):
    """A real target on the ground is seen from several photos; a ring of stones that reads as a target is usually
    in one. By default a circular target found in a single photo does not become a marker; ``min_photos=1`` keeps
    it, and a marker that already exists keeps what is found."""
    from pyarchinit_photogrammetry.core.document import Document

    rng = np.random.default_rng(6)
    paths = []
    for i, numbers in enumerate(([1, 7, 33], [1, 7])):
        img, _ = _scene("circular_12bit", numbers, 60, rng, blur=0.5)
        paths.append(tmp_path / f"p{i}.png")
        cv2.imwrite(str(paths[-1]), img)
    doc = Document()
    ch = doc.add_chunk()
    ch.add_photos(paths)
    said = []
    assert sorted(m.code for m in ch.detect_markers("circular_12bit", progress=lambda f, msg="": said.append(msg))) \
        == [1, 7]
    assert any("target 33" in s for s in said)  # the user is told which number was left out
    assert sorted(m.code for m in ch.markers) == [1, 7]
    assert sorted(m.code for m in ch.detect_markers("circular_12bit", min_photos=1)) == [1, 7, 33]
    assert len(ch.detect_markers("circular_12bit")) == 3  # target 33 is a marker now: it stays


def test_rings_of_stones_are_not_targets():
    """Two crops of gravel from a drone survey where pebbles around a dark stone read as a 12-bit ring with a high
    correlation (numbers 13 and 1): their uneven white and the ground outside the ring reject them."""
    for name in ("stones_0.png", "stones_1.png"):
        img = cv2.imread(str(DATA / name))
        assert C.detect(img, "circular_12bit") == [], name
        raw = [d for d in C.detect(img, "circular_12bit", _debug=True) if d["code"] in (1, 13)]
        assert raw and all(d["quality"]["spread"] > C._LIMITS["spread"] or d["quality"]["outside"] < C._LIMITS["outside"]
                           for d in raw)
