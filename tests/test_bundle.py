"""Our own bundle adjustment: a block recovered from wrong poses, the scale from bars, the bias of
the GNSS positions, the rolling shutter of a moving camera; the same by the native solver of the
core (API 12), which gives the residuals of the reference and is chosen, or not, as asked."""
from __future__ import annotations

import logging

import numpy as np
import pytest

from pyarchinit_photogrammetry import _native
from pyarchinit_photogrammetry.core.progress import Cancelled, Progress
from pyarchinit_photogrammetry.engine import bundle
from pyarchinit_photogrammetry.testing.bundle_problems import F, H, W, block, perturb

pycolmap = pytest.importorskip("pycolmap")

NATIVE_MISSING = "the native core with the bundle adjustment (API 12) is not installed"
needs_native = pytest.mark.skipif(not _native.has("bundle"), reason=NATIVE_MISSING)
SOLVERS = ["scipy", pytest.param("native", marks=needs_native)]


def _gcps(truth, sigma=0.002, which=(0, 1, 2, 3)):
    return [(m, truth["markers"][m].copy(), np.full(3, sigma)) for m in which]


@pytest.mark.parametrize("solver", SOLVERS)
def test_a_block_comes_back_to_its_control_points(solver):
    rng = np.random.default_rng(1)
    pb, truth = block(rng)
    pb.gcps = _gcps(truth)
    perturb(pb, rng)
    pb.cameras[0] = ("OPENCV", [F * 1.01, F * 1.01, W / 2, H / 2, 0, 0, 0, 0], W, H)  # the calibration too
    res = bundle.adjust(pb, solver=solver)
    assert res.solver == solver and res.fallback is None
    assert res.success and res.reprojection_before > 10 and res.reprojection_after < 0.01
    assert np.abs(res.centres - truth["centres"]).max() < 0.005
    assert np.abs(res.points - truth["points"]).max() < 0.01
    assert abs(res.camera_params[0][0] - F) < 0.5 and abs(res.camera_params[0][4] + 0.02) < 1e-3
    assert np.linalg.norm(res.markers[4] - truth["markers"][4]) < 0.005  # a marker that is not a control point
    # what the result says of the solve
    assert res.cost < 1e-6 and np.isfinite(res.gradient_max) and res.seconds > 0 and res.iterations > 0
    if solver == "native":
        assert res.linear_solver == "dense" and res.termination in ("function", "gradient", "parameters")
    else:
        assert res.linear_solver is None and res.termination in ("function", "gradient", "parameters")


GRID = [[x, y, 0.1 * np.sin(x) + 0.005 * y] for y in (-10.0, 0.0, 10.0) for x in (-15.0, 0.0, 15.0)] + [[7.0, 5.0, 0.0]]


def _noisy(seed, markers=None, n_points=1500, px=0.3):
    """A block that determines its shape (cameras pitched along the strips), its observations and the clicks on
    its markers with ``px`` pixels of noise."""
    rng = np.random.default_rng(seed)
    pb, truth = block(rng, n_points=n_points, tilt=0.25, markers=markers)
    pb.obs_xy = pb.obs_xy + rng.normal(0, px, pb.obs_xy.shape)
    pb.mobs_xy = pb.mobs_xy + rng.normal(0, px, pb.mobs_xy.shape)
    return pb, truth, rng


def _bent_control(seed=5, bend=0.1, sigma=0.005):
    """Nine control points on a grid (a tenth marker is the check) that ask the block for a bend no rigid motion
    gives - a cylinder ``bend`` metres high at its ends -, the calibration held: thousands of tie points against
    twenty-seven coordinates, and no control point to blame alone."""
    pb, truth, _rng = _noisy(seed, markers=GRID)
    m = truth["markers"]
    asked = m + np.outer(bend * (m[:, 0] / 15.0) ** 2, [0.0, 0.0, 1.0])
    pb.gcps = [(k, asked[k], np.full(3, sigma)) for k in range(9)]
    pb.free_intrinsics = [[]]
    return pb, truth


def _check_error(pb, res, truth, marker=4):
    """How far the marker ``marker`` (no control point) is from the truth, triangulated on the adjusted block."""
    at = bundle.replace(bundle.problem_at(pb, res), gcps=[(marker, truth["markers"][marker], np.full(3, 1.0))] * 3)
    return float(np.linalg.norm(bundle.control_residuals(at)[0]["residual"]))


def test_what_correct_control_points_give():
    """``reference_bounds``: the expectation of the misfit of n correct control points - seven of their 3n
    coordinates place the block - and the chi-square bound it is accepted up to."""
    from scipy.stats import chi2

    for n in (3, 4, 7, 20):
        expected, bound = bundle.reference_bounds(n)
        assert expected == pytest.approx(np.sqrt((3 * n - 7) / (3 * n)))
        assert bound == pytest.approx(np.sqrt(chi2.ppf(bundle.REFERENCE_CONFIDENCE, 3 * n - 7) / (3 * n)))
        assert expected < bound < 1.5
    assert bundle.reference_bounds(7)[0] == pytest.approx(0.816, abs=1e-3)


def test_the_misfit_of_the_control_points_is_in_units_of_what_they_are_known_to():
    """``control_residuals`` and ``control_misfit``: the control points triangulated from their clicks against
    their coordinates, whitened by their accuracy and by what the clicks leave uncertain; the marker of the problem
    is not asked; a control point with two clicks is far less of a witness than one with many; noisy clicks say
    their own sigma; fewer than three control points with two clicks give no misfit."""
    pb, truth = block(np.random.default_rng(3))
    pb.gcps = _gcps(truth, sigma=0.002)
    assert bundle.control_misfit(pb) < 1e-6
    pb.markers = pb.markers + 5.0  # where the adjustment has its markers does not matter
    assert bundle.control_misfit(pb) < 1e-6
    off = np.array([0.2, 0, 0.2])
    pb.gcps = [(m, truth["markers"][m] + off, np.array([0.1, 0.1, 0.2])) for m in (0, 1, 2, 3)]
    rows = bundle.control_residuals(pb)
    assert [r["marker"] for r in rows] == [0, 1, 2, 3] and all(r["click_sigma"] == pb.marker_sigma for r in rows)
    for r in rows:
        assert np.allclose(r["residual"], -off, atol=1e-6) and r["clicks"] == int((pb.mobs_marker == r["marker"]).sum())
        clicks = r["covariance"] - np.diag([0.1, 0.1, 0.2]) ** 2  # what the clicks add: positive, and small here
        assert np.all(np.linalg.eigvalsh(clicks) > 0) and np.trace(clicks) < 0.1 ** 2
        assert r["ratio"] == pytest.approx(np.sqrt(r["chi2"] / 3))
        assert 0.8 * np.sqrt(5 / 3) < r["ratio"] < np.sqrt(5 / 3)
    misfit = bundle.control_misfit(pb)
    assert misfit == pytest.approx(np.sqrt(np.mean([r["chi2"] for r in rows]) / 3))
    assert bundle.control_misfit(pb, exclude=[0]) == pytest.approx(np.sqrt(np.mean([r["chi2"] for r in rows[1:]]) / 3))
    assert bundle.control_misfit(pb, exclude=[0, 1]) is None
    assert bundle.control_misfit(bundle.replace(pb, gcps=pb.gcps[:2])) is None
    # two clicks in neighbouring photos: the same residual is a fraction of the uncertainty of the point
    keep = np.ones(len(pb.mobs_marker), bool)
    keep[np.flatnonzero(pb.mobs_marker == 0)[2:]] = False
    few = bundle.replace(pb, mobs_image=pb.mobs_image[keep], mobs_marker=pb.mobs_marker[keep],
                         mobs_xy=pb.mobs_xy[keep])
    weak = bundle.control_residuals(few)[0]
    stated = np.diag([0.1, 0.1, 0.2]) ** 2
    assert weak["clicks"] == 2 and np.trace(weak["covariance"] - stated) > 3 * np.trace(rows[0]["covariance"] - stated)
    assert weak["ratio"] < rows[0]["ratio"]
    # one click: no point
    keep[np.flatnonzero(pb.mobs_marker == 0)[1:]] = False
    one = bundle.replace(pb, mobs_image=pb.mobs_image[keep], mobs_marker=pb.mobs_marker[keep],
                         mobs_xy=pb.mobs_xy[keep])
    assert [r["marker"] for r in bundle.control_residuals(one)] == [1, 2, 3]
    assert bundle.control_misfit(bundle.replace(one, gcps=one.gcps[:3])) is None
    # clicks two pixels off say so, and count for less
    noisy = bundle.replace(pb, mobs_xy=pb.mobs_xy + np.random.default_rng(1).normal(0, 2.0, pb.mobs_xy.shape))
    assert 1.5 < bundle.control_residuals(noisy)[0]["click_sigma"] < 2.6


@pytest.mark.parametrize("solver", SOLVERS)
def test_tie_points_do_not_outvote_the_control_points(solver):
    """Control points the tie points disagree with, none of them alone: by the stated weights the adjustment
    leaves the block off them; ``adjust_to_references`` raises the sigma of the tie points - the clicks on the
    markers keep theirs - by what the misfit asks, stage after stage, until the block fits them as correct data
    would, within the limits on the factor and on how far the photos move, and says what it did."""
    pb, truth = _bent_control()
    plain = bundle.adjust(pb, solver=solver, max_iterations=60)
    expected, bound = bundle.reference_bounds(9)
    assert bundle.control_misfit(bundle.problem_at(pb, plain)) > 1.5 * bound
    seen = []
    real = bundle.adjust
    try:
        bundle.adjust = lambda problem, **kw: seen.append((problem.pixel_sigma, problem.marker_sigma, kw)) or real(
            problem, **kw)
        res, record = bundle.adjust_to_references(pb, solver=solver, max_iterations=60)
    finally:
        bundle.adjust = real
    assert record["honoured"] and record["reason"] is None and record["suspects"] == []
    assert (record["expected"], record["bound"]) == (expected, bound)
    assert record["misfit_before"] > record["misfit_after"] and record["misfit_after"] <= bound
    assert bundle.control_misfit(bundle.problem_at(pb, res)) == pytest.approx(record["misfit_after"])
    stages = record["stages"]
    assert [s["kept"] for s in stages] == [False] * (len(stages) - 1) + [True] and 2 <= len(stages) <= 5
    assert stages[0]["factor"] == 1.0 and stages[0]["misfit"] > bound and stages[0]["shift"] == 0.0
    for a, b in zip(stages, stages[1:]):  # by what is left of the misfit over its expectation, 1.5 at least
        assert b["factor"] == pytest.approx(a["factor"] * max(a["misfit"] / expected, bundle.TIE_SIGMA_STEP))
        assert b["misfit"] < a["misfit"] and b["shift"] > a["shift"]
    assert all(s["misfit"] > bound for s in stages[:-1])  # it stops at the first that honours
    assert record["factor"] == stages[-1]["factor"] <= bundle.TIE_SIGMA_MAX
    assert 0 < record["shift"] == stages[-1]["shift"] <= record["shift_allowed"]
    assert {s["function_tolerance"] for s in stages} == {bundle.REFERENCE_FUNCTION_TOLERANCE}
    # the tie points are loosened, the clicks are not; the stated weights are called as adjust() is
    assert [call[0] for call in seen] == pytest.approx([s["factor"] for s in stages])
    assert {call[1] for call in seen} == {pb.marker_sigma}
    assert res.solver == solver and res.success
    assert res.iterations == sum(s["iterations"] for s in stages) and res.seconds > 0
    assert res.reprojection_before < 0.5 and res.reprojection_after < 1.0  # in pixels, whatever the sigma
    assert [c["marker"] for c in record["controls"]] == list(range(9)) and record["focal_change"] == 0.0
    assert not any(c["suspect"] for c in record["controls"]) and record["click_sigma"] == pb.marker_sigma
    worst = max(record["controls"], key=lambda c: c["ratio"])
    assert worst["error"] < 0.1 and worst["clicks"] >= 2


@pytest.mark.parametrize("solver", SOLVERS)
def test_a_block_that_honours_its_control_points_keeps_the_stated_weights(solver):
    """Control points the block agrees with - exact ones, and ones with the errors their accuracy states (correct
    data are not asked for a fit tighter than they give: no warning, no factor): one adjustment by the stated
    weights, the one ``adjust`` makes."""
    pb, truth, rng = _noisy(6)
    pb.gcps = _gcps(truth, sigma=0.01)
    res, record = bundle.adjust_to_references(pb, solver=solver, max_iterations=60)
    assert record["misfit_before"] < record["bound"] and record["honoured"] and record["factor"] == 1.0
    assert [(s["factor"], s["function_tolerance"], s["kept"]) for s in record["stages"]] == [
        (1.0, bundle.FUNCTION_TOLERANCE, True)]
    assert record["reason"] is None and record["shift_allowed"] is None and record["suspects"] == []
    plain = bundle.adjust(pb, solver=solver, max_iterations=60)
    assert np.array_equal(res.centres, plain.centres) and np.array_equal(res.markers, plain.markers)
    # a block given off its control points that the stated weights bring back to them: with four control points,
    # for which nothing would be loosened, adjusted once to the last digit
    perturb(pb, rng, centre=0.05, angle=0.002, point=0.05)
    assert bundle.control_misfit(pb) > record["bound"]  # off them as given
    res, record = bundle.adjust_to_references(pb, solver=solver, max_iterations=60)
    assert record["misfit_before"] > record["bound"] and record["honoured"] and record["factor"] == 1.0
    assert [(s["factor"], s["function_tolerance"], s["kept"]) for s in record["stages"]] == [
        (1.0, bundle.FUNCTION_TOLERANCE, True)]
    assert np.abs(res.centres - plain.centres).max() < 0.005  # the same block, as far as either solver repeats it
    # with five, a path could follow: adjusted as stated, the last digits asked for once it is seen to honour them
    pb.gcps = _gcps(truth, sigma=0.01, which=range(5))
    res, record = bundle.adjust_to_references(pb, solver=solver, max_iterations=60)
    assert record["misfit_before"] > record["bound"] and record["honoured"] and record["factor"] == 1.0
    assert [(s["factor"], s["function_tolerance"], s["kept"]) for s in record["stages"]] == [
        (1.0, bundle.REFERENCE_FUNCTION_TOLERANCE, False), (1.0, bundle.FUNCTION_TOLERANCE, True)]


@needs_native
def test_honest_control_points_get_no_warning(caplog):
    """Control points whose errors are what their accuracy states, eight draws: every block ends honoured at the
    stated weights - the threshold is what correct data give, not a fit tighter than that."""
    for seed in range(8):
        pb, truth, rng = _noisy(100 + seed)
        pb.gcps = [(m, truth["markers"][m] + rng.normal(0, 0.01, 3), np.full(3, 0.01)) for m in (0, 1, 2, 3)]
        with caplog.at_level(logging.WARNING):
            res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
        assert record["honoured"] and record["factor"] == 1.0 and record["suspects"] == [], seed
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


SIX = (0, 2, 4, 6, 8, 9)  # of GRID: the corners, the centre and one more


@needs_native
@pytest.mark.parametrize("wrong, offset", [(2, (1.0, 0, 0)), (2, (0.2, 0, 0)), (4, (0, 0, 1.0)), (9, (0, 0, 0.2))])
def test_a_mistyped_control_point_is_a_suspect_and_bends_nothing(wrong, offset, caplog):
    """One control point of six with a coordinate mistyped, in plan or in height: it disagrees with the block and
    with the other five alike, is named a suspect - with both readings of it and the way to overrule - and set
    aside; the tie points are not loosened for it, the five left are honoured by the stated weights, and the
    block is better than the stated weights with it leave it."""
    pb, truth, _rng = _noisy(7, markers=GRID)
    pb.gcps = [(m, truth["markers"][m] + (np.array(offset) if m == wrong else 0), np.full(3, 0.01)) for m in SIX]
    plain = bundle.adjust(pb, solver="native", max_iterations=200)
    with caplog.at_level(logging.WARNING):
        res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
    assert record["suspects"] == [wrong] and record["doubtful"] == [] and record["factor"] == 1.0
    assert record["honoured"] is True and record["reason"] is None and record["judged"] == 5
    assert [c["suspect"] for c in record["controls"]] == [m == wrong for m in SIX]
    row = record["controls"][SIX.index(wrong)]
    assert row["error"] == pytest.approx(np.linalg.norm(offset), rel=0.1) and row["ratio"] > 5
    assert max(c["ratio"] for c in record["controls"] if not c["suspect"]) < 1.5
    assert all(s["factor"] == 1.0 for s in record["stages"])
    said = [r.getMessage() for r in caplog.records]
    named = next(t for t in said if f"control point {wrong} disagrees" in t)
    assert "are wrong" in named and "really deformed" in named and "keep_controls" in named
    assert _check_error(pb, res, truth, marker=1) < 0.02
    assert _check_error(pb, res, truth, marker=1) < 0.7 * _check_error(pb, plain, truth, marker=1)
    assert np.abs(res.centres - truth["centres"]).max() < 0.7 * np.abs(plain.centres - truth["centres"]).max()


@needs_native
def test_a_suspect_is_not_set_aside_when_too_few_would_be_left(caplog):
    """One control point of five mistyped: the other four place it elsewhere, but four are too few to vouch for
    setting it aside (they could not name a wrong one among themselves). It is named as doubtful, with both
    readings and both ways out, stays in the adjustment, nothing is loosened, the block is the one of the stated
    weights and is not said to honour its control points."""
    pb, truth, _rng = _noisy(7)
    pb.gcps = [(m, truth["markers"][m] + ([0.2, 0, 0] if m == 2 else 0), np.full(3, 0.01)) for m in range(5)]
    plain = bundle.adjust(pb, solver="native", max_iterations=200)
    with caplog.at_level(logging.WARNING):
        res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
    assert record["suspects"] == [] and record["doubtful"] == [2] and record["judged"] == 5
    assert record["honoured"] is None and record["reason"] == bundle.REFERENCES_DOUBT and record["factor"] == 1.0
    assert all(s["factor"] == 1.0 for s in record["stages"])
    assert np.abs(res.centres - plain.centres).max() < 0.002
    said = next(r.getMessage() for r in caplog.records if "control point 2:" in r.getMessage())
    assert "too few to say for sure" in said and "really deformed" in said
    assert "switch it off" in said and "keep_controls" in said


@needs_native
def test_a_suspect_is_kept_on_the_word_of_the_user(caplog):
    """``keep_controls``: no suspect is sought, every control point takes part in the adjustment and in the
    misfit - what the limits of the path then allow is all that is done for them."""
    pb, truth, _rng = _noisy(7, markers=GRID)
    pb.gcps = [(m, truth["markers"][m] + ([0.2, 0, 0] if m == 2 else 0), np.full(3, 0.01)) for m in SIX]
    with caplog.at_level(logging.WARNING):
        res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200, keep_controls=True)
    assert record["keep_controls"] and record["suspects"] == [] == record["doubtful"] and record["judged"] == 6
    assert not any(c["suspect"] for c in record["controls"]) and record["honoured"] is not None
    assert not any("disagrees" in r.getMessage() for r in caplog.records)
    _res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
    assert record["suspects"] == [2] and not record["keep_controls"]


def _rigid_rows(rng, n, sigma=0.01, gross=None):
    """Control points on a rigid block that fits them to their accuracy; the second one off by ``gross``."""
    rows = []
    for k in range(n):
        target = np.array([rng.uniform(-50, 50), rng.uniform(-50, 50), rng.uniform(-2, 2)])
        residual = rng.normal(0, sigma, 3) + (gross if gross is not None and k == 1 else 0)
        rows.append({"marker": k, "position": target + residual, "residual": residual,
                     "covariance": np.eye(3) * sigma ** 2})
    return rows


def test_correct_control_points_are_not_accused():
    """The test of a suspect counts what the others leave uncertain of where they place it: on a rigid block that
    fits correct control points to their accuracy none is named - five, six or seven, hundreds of draws (without
    the covariance of the fit, one block of four in eight had a suspect) - and none is doubtful; a coordinate
    20 cm off in plan is named nearly always: a suspect where five are left without it, doubtful among five.
    Four control points do not check each other: no suspect among them, whatever one of them is off."""
    rng = np.random.default_rng(1)
    for n in (5, 6, 7):
        assert not any(any(bundle._seek_suspects(_rigid_rows(rng, n))) for _ in range(300)), n
        found = [bundle._seek_suspects(_rigid_rows(rng, n, gross=np.array([0.2, 0, 0]))) for _ in range(100)]
        named = sum(f == (([], [1]) if n == 5 else ([1], [])) for f in found)
        assert named >= 90, (n, named)
    for gross in (None, np.array([1.0, 0, 0]), np.array([0, 0, 1.0])):
        assert not any(any(bundle._seek_suspects(_rigid_rows(rng, 4, gross=gross))) for _ in range(100))


@needs_native
@pytest.mark.parametrize("offset", [(1.0, 0, 0), (0, 0, 0.2)])
def test_four_control_points_buy_no_loosening(offset, caplog):
    """Four control points, one of them wrong: they cannot name it (among four, an error in height is everyone's),
    so nothing is loosened for them - a wrong coordinate buys no bend. The block is the one of the stated weights,
    not honoured, and the warning says that more control points are needed."""
    pb, truth, _rng = _noisy(7)
    pb.gcps = [(m, truth["markers"][m] + (np.array(offset) if m == 2 else 0), np.full(3, 0.01)) for m in (0, 1, 2, 3)]
    plain = bundle.adjust(pb, solver="native", max_iterations=200)
    with caplog.at_level(logging.WARNING):
        res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
    assert record["suspects"] == [] == record["doubtful"] and record["judged"] == 4
    assert record["honoured"] is False and record["reason"] == bundle.REFERENCES_UNCHECKED
    assert [s["factor"] for s in record["stages"]] == [1.0] and record["factor"] == 1.0  # adjusted once
    assert record["stages"][0]["function_tolerance"] == bundle.FUNCTION_TOLERANCE
    assert np.array_equal(res.centres, plain.centres)
    assert any("too few to check each other" in r.getMessage() for r in caplog.records)


@needs_native
def test_control_points_that_cannot_be_told_apart_are_doubtful(caplog):
    """A corner 1 m too high among four corners and a centre is the opposite corner 1 m too low, the block tilted
    about the diagonal between them: none of the two is set aside, both are named as doubtful, the block is not
    judged and stays the one of the stated weights with all its control points."""
    pb, truth, _rng = _noisy(7)
    pb.gcps = [(m, truth["markers"][m] + ([0, 0, 1.0] if m == 0 else 0), np.full(3, 0.01)) for m in range(5)]
    plain = bundle.adjust(pb, solver="native", max_iterations=200)
    with caplog.at_level(logging.WARNING):
        res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
    assert record["suspects"] == [] and record["doubtful"] == [0, 2] and record["judged"] == 5
    assert record["honoured"] is None and record["reason"] == bundle.REFERENCES_DOUBT and record["factor"] == 1.0
    assert [c["doubtful"] for c in record["controls"]] == [True, False, True, False, False]
    assert all(s["factor"] == 1.0 for s in record["stages"])
    assert np.abs(res.centres - plain.centres).max() < 0.002
    assert any("control point 0, 2" in r.getMessage() and "too few to say" in r.getMessage() for r in caplog.records)


@needs_native
def test_two_control_points_wrong_alike_leave_the_block_unjudged(caplog):
    """Two control points of five wrong by the same half metre: a correct one stands off where the others place it
    and is the one the rule sees. Four would be left without it, too few to be sure: it is named as doubtful,
    not set aside; the block is the one of the stated weights and is not said to honour its control points."""
    pb, truth, _rng = _noisy(7)
    pb.gcps = [(m, truth["markers"][m] + ([0.5, 0, 0] if m in (0, 3) else 0), np.full(3, 0.01)) for m in range(5)]
    plain = bundle.adjust(pb, solver="native", max_iterations=200)
    with caplog.at_level(logging.WARNING):
        res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
    assert record["suspects"] == [] and record["doubtful"] == [4]  # the correct centre: what the rule cannot see
    assert record["honoured"] is None and record["reason"] == bundle.REFERENCES_DOUBT and record["factor"] == 1.0
    assert np.abs(res.centres - plain.centres).max() < 0.002
    assert any("too few to say for sure that it is the wrong one" in r.getMessage() for r in caplog.records)


@needs_native
def test_a_suspect_the_adjustment_cures_comes_back(monkeypatch):
    """A control point named on the block as given is a suspect only if the block adjusted without it still passes
    far from it: where it does not - the block was deformed there, and the others cured it - it is taken back."""
    pb, truth, rng = _noisy(100)
    pb.gcps = [(m, truth["markers"][m] + rng.normal(0, 0.01, 3), np.full(3, 0.01)) for m in range(5)]
    answers = [([2], []), ([], [])]
    monkeypatch.setattr(bundle, "_seek_suspects", lambda rows: answers.pop(0))
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
    assert record["suspects"] == [] and record["judged"] == 5 and record["honoured"] and not answers
    assert len(record["stages"]) >= 2 and record["stages"][-1]["kept"]
    plain = bundle.adjust(pb, solver="native", max_iterations=200)
    assert np.abs(res.centres - plain.centres).max() < 0.002


@needs_native
def test_a_block_off_its_control_points_at_the_last_digit_goes_on(monkeypatch):
    """A block within the bound at the tolerance of the path and beyond it after the adjustment to the last digit
    is not left there unexplained: the path goes on from it, and a block not honoured always says why."""
    pb, truth, rng = _noisy(100)
    pb.gcps = [(m, truth["markers"][m] + rng.normal(0, 0.01, 3), np.full(3, 0.01)) for m in range(5)]
    pb.centres = pb.centres + [0.0, 0.0, 0.3]  # off its control points as given: the path starts at its tolerance
    real, moved = bundle.adjust, []

    def drifting(problem, **kw):
        res = real(problem, **kw)
        if "function_tolerance" not in kw and problem.pixel_sigma == 1.0 and not moved:
            moved.append(True)
            res.centres = res.centres + [0.0, 0.0, 0.2]
        return res

    monkeypatch.setattr(bundle, "adjust", drifting)
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
    stages = record["stages"]
    assert moved and [s["function_tolerance"] for s in stages[:2]] == [1e-6, 1e-9]
    assert stages[0]["misfit"] <= record["bound"] < stages[1]["misfit"]
    assert len(stages) >= 3 and stages[2]["factor"] > 1.0
    assert record["honoured"] or record["reason"] is not None


def test_one_click_on_the_wrong_target_does_not_loosen_every_control_point():
    """The sigma of the clicks is what their own reprojection residuals say, by their median: one click 40 px off
    leaves it where it was, and the other control points as sharp witnesses as before."""
    pb, truth, _rng = _noisy(7)
    pb.gcps = [(m, truth["markers"][m].copy(), np.full(3, 0.01)) for m in range(5)]
    honest = bundle.control_residuals(pb)
    k = np.flatnonzero(pb.mobs_marker == 0)[0]
    pb.mobs_xy = pb.mobs_xy.copy()
    pb.mobs_xy[k] += [40.0, 0.0]
    rows = bundle.control_residuals(pb)
    assert rows[0]["click_sigma"] == pytest.approx(honest[0]["click_sigma"], rel=0.3)
    assert rows[0]["click_sigma"] < 1.0 and len({r["click_sigma"] for r in rows}) == 1
    for now, then in zip(rows[1:], honest[1:]):
        assert np.allclose(now["covariance"], then["covariance"], rtol=0.7)


def test_suspects_are_sought_one_at_a_time_and_never_among_four():
    """``suspect_controls``: none among control points that fit; the one that is off among five; none when a bend
    is shared by all of them; none among four or three."""
    pb, truth = block(np.random.default_rng(3), markers=GRID)
    exact = [(k, truth["markers"][k].copy(), np.full(3, 0.01)) for k in range(9)]

    def suspects(gcps):
        return bundle.suspect_controls(bundle.control_residuals(bundle.replace(pb, gcps=gcps)))

    assert suspects(exact) == []
    off = [(k, t + ([0.3, 0, 0] if k == 4 else 0), s) for k, t, s in exact]
    assert suspects(off) == [4] and suspects(off[2:8]) == [4]
    assert bundle._seek_suspects(bundle.control_residuals(bundle.replace(pb, gcps=off[2:7]))) == ([], [4])
    two = [(k, t + ([0.3, 0, 0] if k == 4 else [0, 0, -5.0] if k == 7 else 0), s) for k, t, s in exact]
    assert suspects(two) == [7, 4]  # the worst first; two errors of one size hide each other (none is named)
    alike = [(k, t + ([0.3, 0, 0] if k == 4 else [0, 0, -0.4] if k == 7 else 0), s) for k, t, s in exact]
    assert suspects(alike) == []
    bent = [(k, t + [0, 0, 0.3 * (t[0] / 15.0) ** 2], s) for k, t, s in exact]
    assert suspects(bent) == []
    assert suspects(off[3:6]) == [] == suspects(off[2:6])  # three fit any rigid body, four do not check each other


@needs_native
def test_accuracies_too_optimistic_do_not_bend_the_block(caplog):
    """Coordinates good to 5 cm with the accuracy left at 5 mm: the control points disagree with the block, none
    of them alone, and fitting them would move the photos far more than they are off. The tie points stay as
    stated - the block is the one ``adjust`` gives -, the record says the control points are not honoured and
    why, and a warning says what to check."""
    for seed in range(3):
        pb, truth, rng = _noisy(200 + seed)
        pb.gcps = [(m, truth["markers"][m] + rng.normal(0, 0.05, 3), np.full(3, 0.005)) for m in range(5)]
        plain = bundle.adjust(pb, solver="native", max_iterations=200)
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
        assert record["honoured"] is False and record["reason"] == bundle.REFERENCES_SHIFT and record["factor"] == 1.0
        assert record["misfit_after"] > record["bound"] and record["shift"] == 0.0
        stages = record["stages"]
        assert [s["kept"] for s in stages] == [True, False] and stages[1]["shift"] > record["shift_allowed"]
        assert np.abs(res.centres - plain.centres).max() < 0.002  # the stated weights (at 1e-6: the same block)
        assert any("coordinates worse than their stated accuracy" in r.getMessage() for r in caplog.records)


@needs_native
def test_the_limits_of_the_path_and_what_is_returned_when_it_fails(monkeypatch):
    """The cap on the factor and on the number of adjustments, the stop when the misfit no longer falls, and the
    block returned when the control points are not honoured: the one of the stated weights - tie points loosened
    all the way that still leave the block off its control points say that no weighting explains them -, or the
    last one within the limit on the shift where that alone ended the path."""
    pb, truth = _bent_control()
    _expected, bound = bundle.reference_bounds(9)
    plain = bundle.adjust(pb, solver="native", max_iterations=60,
                          function_tolerance=bundle.REFERENCE_FUNCTION_TOLERANCE)
    # the factor may not pass its cap: the path ends there, and the block is the one of the stated weights
    monkeypatch.setattr(bundle, "TIE_SIGMA_MAX", 3.0)
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=60)
    stages = record["stages"]
    assert record["honoured"] is False and record["reason"] == bundle.REFERENCES_CAP
    assert [s["factor"] for s in stages][-1] == 3.0 and bound < stages[-1]["misfit"] < stages[0]["misfit"]
    assert record["factor"] == 1.0 and [s["kept"] for s in stages] == [True] + [False] * (len(stages) - 1)
    assert record["misfit_after"] == stages[0]["misfit"] and np.array_equal(res.centres, plain.centres)
    assert bundle.control_misfit(bundle.problem_at(pb, res)) == pytest.approx(record["misfit_after"])
    monkeypatch.setattr(bundle, "TIE_SIGMA_MAX", 100.0)
    # nor the adjustments their number
    monkeypatch.setattr(bundle, "REFERENCE_STAGES", 1)
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=60)
    assert len(record["stages"]) == 2 and record["reason"] == bundle.REFERENCES_CAP and not record["honoured"]
    assert record["factor"] == 1.0 and np.array_equal(res.centres, plain.centres)
    # one rule for every ending: a loosened block not honoured is kept only near the bound
    near = record["stages"][1]["misfit"] / bound
    assert near > bundle.REFERENCE_NEAR == 1.25
    monkeypatch.setattr(bundle, "REFERENCE_NEAR", 1.01 * near)
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=60)
    assert record["reason"] == bundle.REFERENCES_CAP and record["honoured"] is False
    assert record["factor"] == record["stages"][1]["factor"] > 1.0 and record["stages"][1]["kept"]
    assert record["misfit_after"] == record["stages"][1]["misfit"] and not np.array_equal(res.centres, plain.centres)
    monkeypatch.setattr(bundle, "REFERENCE_NEAR", 0.99 * near)
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=60)
    assert record["factor"] == 1.0 and np.array_equal(res.centres, plain.centres)
    monkeypatch.setattr(bundle, "REFERENCE_NEAR", 1.25)
    monkeypatch.setattr(bundle, "REFERENCE_STAGES", 4)
    # a loosened adjustment that brings the block no nearer ends the path; the stated weights are what is returned
    real = bundle.adjust

    def stuck(problem, **kw):
        return real(problem, **kw) if problem.pixel_sigma == 1.0 else real(problem, **{**kw, "max_iterations": 0})

    monkeypatch.setattr(bundle, "adjust", stuck)
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=60)
    assert record["reason"] == bundle.REFERENCES_STALLED and record["honoured"] is False and record["factor"] == 1.0
    assert [s["kept"] for s in record["stages"]] == [True, False] and np.array_equal(res.centres, plain.centres)
    monkeypatch.setattr(bundle, "adjust", real)
    # photos that would move more than the control points are off: the stage is not kept
    monkeypatch.setattr(bundle, "BLOCK_SHIFT_MAX", 0.5)
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=60)
    assert record["reason"] == bundle.REFERENCES_SHIFT and record["honoured"] is False
    kept = [s for s in record["stages"] if s["kept"]]
    assert len(kept) == 1 and kept[0]["shift"] <= record["shift_allowed"] < record["stages"][-1]["shift"]
    assert record["factor"] == kept[0]["factor"] and record["shift"] == kept[0]["shift"]
    # the same rule where the limit on the shift ends the path: far from the bound, the stated weights
    assert kept[0]["misfit"] <= bundle.REFERENCE_NEAR * bound or kept[0]["factor"] == 1.0
    monkeypatch.setattr(bundle, "REFERENCE_NEAR", 0.0)
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=60)
    assert record["reason"] == bundle.REFERENCES_SHIFT and record["factor"] == 1.0 and record["shift"] == 0.0
    assert np.array_equal(res.centres, plain.centres)


@needs_native
def test_control_points_with_two_clicks_are_no_witness_against_the_block():
    """Exact control points clicked in two neighbouring photos each: what their triangulation leaves uncertain is
    in the misfit, and the tie points are not loosened to make two rays meet."""
    for seed in range(3):
        pb, truth, _rng = _noisy(300 + seed)
        keep = np.ones(len(pb.mobs_marker), bool)
        for m in (0, 1, 2, 3):
            keep[np.flatnonzero(pb.mobs_marker == m)[2:]] = False
        pb = bundle.replace(pb, mobs_image=pb.mobs_image[keep], mobs_marker=pb.mobs_marker[keep],
                            mobs_xy=pb.mobs_xy[keep])
        pb.gcps = _gcps(truth, sigma=0.005)
        res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
        assert record["honoured"] and record["factor"] == 1.0 and [c["clicks"] for c in record["controls"]] == [2] * 4


def test_references_of_two_kinds_and_the_rolling_shutter_are_adjusted_as_stated(monkeypatch):
    """GNSS positions of the photos beside the control points (the accuracies weigh them against each other), the
    rolling shutter in the adjustment (its velocities are not in the misfit) or fewer than three control points:
    the adjustment is made once, as ``adjust`` is called, and the record says why."""
    pb, truth = _bent_control()
    calls = []
    real = bundle.adjust
    monkeypatch.setattr(bundle, "adjust", lambda problem, **kw: calls.append((problem, kw)) or real(problem, **kw))
    with_gnss = bundle.replace(pb, gnss=[(i, c.copy(), np.full(3, 0.05), 0) for i, c in enumerate(truth["centres"])])
    cases = [(with_gnss, bundle.REFERENCES_GNSS), (bundle.replace(pb, rolling_shutter=True),
                                                    bundle.REFERENCES_ROLLING_SHUTTER),
             (bundle.replace(pb, gcps=pb.gcps[:2]), bundle.REFERENCES_FEW), (bundle.replace(pb, gcps=[]),
                                                                              bundle.REFERENCES_FEW)]
    for problem, reason in cases:
        _res, record = bundle.adjust_to_references(problem, solver="scipy", max_iterations=3)
        assert record["reason"] == reason and record["honoured"] is None and record["stages"] == []
        assert record["factor"] == 1.0 and record["suspects"] == [] and record["controls"] == []
    assert [c[0].pixel_sigma for c in calls] == [1.0] * 4 and all("function_tolerance" not in kw for _pb, kw in calls)
    # an adjustment by the stated weights is called as before: what stands in for adjust() in a test still does
    calls.clear()
    agreed, truth, _rng = _noisy(7)
    agreed.gcps = _gcps(truth, sigma=0.01)
    bundle.adjust_to_references(agreed, solver="scipy", max_iterations=5)
    assert len(calls) == 1 and "function_tolerance" not in calls[0][1]


@needs_native
def test_the_rolling_shutter_is_not_judged_by_a_misfit_without_it():
    """With the rolling shutter in the adjustment the result is the one ``adjust`` gives: the misfit, which knows
    no velocities, does not loosen the tie points of a block that fits."""
    velocity = np.zeros((18, 3))
    velocity[:, 0] = 0.2
    velocity[6:12, 0] = -0.2
    rng = np.random.default_rng(11)
    pb, truth = block(rng, n_points=1500, tilt=0.25, rolling=velocity)
    pb.obs_xy = pb.obs_xy + rng.normal(0, 0.3, pb.obs_xy.shape)
    pb.mobs_xy = pb.mobs_xy + rng.normal(0, 0.3, pb.mobs_xy.shape)
    pb.gcps = _gcps(truth, sigma=0.01)
    pb.rolling_shutter = True
    plain = bundle.adjust(pb, solver="native", max_iterations=200)
    res, record = bundle.adjust_to_references(pb, solver="native", max_iterations=200)
    assert record["reason"] == bundle.REFERENCES_ROLLING_SHUTTER and record["honoured"] is None
    assert np.array_equal(res.centres, plain.centres) and np.array_equal(res.rolling_shutter, plain.rolling_shutter)


def test_a_cancelled_path_stops_between_its_adjustments():
    """Cancelling during an adjustment of the path raises out of it: no further adjustment is made."""
    pb, _truth = _bent_control()
    progress = Progress()
    made = []
    real = bundle.adjust

    def cancelling(problem, **kw):
        made.append(problem.pixel_sigma)
        res = real(problem, **kw)
        if len(made) == 2:
            progress.cancel()
            kw["progress"](0.5, "")
        return res

    try:
        bundle.adjust = cancelling
        with pytest.raises(Cancelled):
            bundle.adjust_to_references(pb, solver="scipy", max_iterations=60, progress=progress)
    finally:
        bundle.adjust = real
    assert len(made) == 2 and made[0] == 1.0 < made[1]


def test_the_function_tolerance_of_an_adjustment_is_checked():
    pb, _truth = block(np.random.default_rng(8))
    with pytest.raises(ValueError, match="function_tolerance"):
        bundle.adjust(pb, solver="scipy", function_tolerance=0.0)


@pytest.mark.parametrize("solver", SOLVERS)
def test_scale_bars_give_the_size_of_a_free_block(solver):
    rng = np.random.default_rng(2)
    pb, truth = block(rng)
    for name in ("centres", "points", "markers"):  # the block 7% too big
        setattr(pb, name, getattr(pb, name) * 1.07)
    m = truth["markers"]
    pb.bars = [(0, 2, float(np.linalg.norm(m[0] - m[2])), 0.001), (1, 3, float(np.linalg.norm(m[1] - m[3])), 0.001)]
    pb.fixed_images = {0}  # no control point: the first photo holds the place
    res = bundle.adjust(pb, solver=solver)
    assert res.solver == solver
    got = np.linalg.norm(res.markers[0] - res.markers[2])
    assert abs(got - np.linalg.norm(m[0] - m[2])) < 0.002
    d_true = np.linalg.norm(truth["points"][10] - truth["points"][500])
    assert abs(np.linalg.norm(res.points[10] - res.points[500]) - d_true) < 0.005 * d_true


@pytest.mark.parametrize("solver", SOLVERS)
def test_the_bias_of_the_gnss_positions(solver):
    """A bias common to the photos of a flight, found with the block. The camera is calibrated:
    over flat ground a nadir block cannot tell its height from the focal length, so a free
    calibration and a free vertical bias would trade one for the other."""
    rng = np.random.default_rng(3)
    pb, truth = block(rng)
    pb.free_intrinsics = [[]]
    bias = np.array([0.35, -0.2, 0.6])
    pb.gcps = _gcps(truth, which=(0, 1, 2))
    pb.gnss = [(i, c + bias + rng.normal(0, 0.01, 3), np.full(3, 0.02), 1) for i, c in enumerate(truth["centres"])]
    pb.gnss_bias = True
    perturb(pb, rng, centre=0.1, point=0.05)
    res = bundle.adjust(pb, solver=solver)
    assert res.solver == solver
    assert np.linalg.norm(res.bias[1] - bias) < 0.02
    assert np.abs(res.centres - truth["centres"]).max() < 0.03  # each GNSS position has 1 cm of noise
    plain = bundle.Problem(**{**pb.__dict__, "gnss_bias": False})  # without the bias the block is pulled away
    assert np.abs(bundle.adjust(plain, solver=solver).centres - truth["centres"]).max() > 0.05


@pytest.mark.parametrize("solver", SOLVERS)
def test_rolling_shutter_of_a_moving_drone(solver):
    rng = np.random.default_rng(4)
    # 0.4 m along the strips while a frame is read, the strips flown one way and back
    rolling = np.array([[0.4 if (i // 6) % 2 == 0 else -0.4, 0.0, 0.0] for i in range(18)])
    pb, truth = block(rng, rolling=rolling)
    pb.gcps = _gcps(truth)
    still = bundle.adjust(bundle.Problem(**pb.__dict__), solver=solver)
    pb.rolling_shutter = True
    moving = bundle.adjust(pb, solver=solver)
    assert still.solver == moving.solver == solver
    assert still.reprojection_after > 1.0 and moving.reprojection_after < 0.05
    assert np.abs(moving.rolling_shutter[:, :3] - rolling).max() < 0.02
    # the prior on the velocities leaves this problem a weak mode along the strips (the position of a camera
    # against its rolling-shutter velocity): its optimum has the centres 6 cm from the truth, where the native
    # solver converges (cost 1.41930, gradient 2e-5); scipy stops at its 100 evaluations 5 mm from the truth
    # with a higher cost (1.42049, gradient 0.3), and is still 1 cm away and above after 1000
    assert np.abs(moving.centres - truth["centres"]).max() < (0.1 if solver == "native" else 0.01)
    if solver == "native":
        assert moving.cost < 1.42 and moving.gradient_max < 1e-3


def _full_block(rng):
    """The block with every kind of residual: measured markers, three control points, two bars, the
    GNSS position of every photo with a bias per flight (two flights), the rolling shutter, a photo
    held, the calibration 1 % off; perturbed."""
    rolling = np.array([[0.4 if (i // 6) % 2 == 0 else -0.4, 0.0, 0.0] for i in range(18)])
    pb, truth = block(rng, rolling=rolling)
    m = truth["markers"]
    pb.gcps = _gcps(truth, which=(0, 1, 2))
    pb.bars = [(0, 2, float(np.linalg.norm(m[0] - m[2])), 0.001), (1, 3, float(np.linalg.norm(m[1] - m[3])), 0.001)]
    bias = {1: np.array([0.35, -0.2, 0.6]), 2: np.array([-0.1, 0.25, -0.3])}
    pb.gnss = [(i, c + bias[1 + i // 9] + rng.normal(0, 0.01, 3), np.full(3, 0.02), 1 + i // 9)
               for i, c in enumerate(truth["centres"])]
    pb.gnss_bias = True
    pb.rolling_shutter = True
    pb.fixed_images = {3}
    perturb(pb, rng)
    pb.cameras[0] = ("OPENCV", [F * 1.01, F * 1.01, W / 2, H / 2, 0, 0, 0, 0], W, H)
    return pb, truth


@needs_native
def test_the_native_residuals_are_those_of_the_reference():
    """At the start of a problem of every kind of residual the native evaluation gives the residual
    vector of the reference, its cost, the Jacobian on the structure of the reference, and the
    gradient of the cost; a robust loss changes the cost by scipy's formula, not the residuals."""
    rng = np.random.default_rng(5)
    pb, _truth = _full_block(rng)
    model = bundle._Model(pb)
    want = model.residuals(model.start())
    ev = bundle.evaluate(pb)
    assert ev.residuals.shape == want.shape and np.abs(ev.residuals - want).max() < 1e-9
    assert abs(ev.cost - 0.5 * np.sum(want ** 2)) <= 1e-12 * ev.cost
    structure = model.sparsity().tocoo()
    jac = ev.jacobian.tocoo()
    assert jac.shape == structure.shape == (len(want), model.lay.size)
    assert set(zip(jac.row.tolist(), jac.col.tolist())) == set(zip(structure.row.tolist(), structure.col.tolist()))
    assert np.abs(ev.gradient - ev.jacobian.T @ ev.residuals).max() <= 1e-9 * np.abs(ev.gradient).max()
    robust = bundle.evaluate(pb, loss="huber", loss_scale=2.0)
    assert np.array_equal(robust.residuals, ev.residuals)
    tie = 2 * len(pb.obs_image)  # the loss is on the tie points, the other rows stay squared
    s = want[:tie] ** 2
    rho = np.where(s <= 4.0, s, 4.0 * np.sqrt(s) - 4.0)
    assert abs(robust.cost - 0.5 * (rho.sum() + np.sum(want[tie:] ** 2))) <= 1e-12 * robust.cost


def test_the_solver_is_chosen_and_said(monkeypatch, caplog):
    """``solver="native"`` without the native solver falls back on scipy, says why and warns once;
    ``"auto"``, which takes the native solver since its gate, falls back the same way with a line of the
    log that is no warning; a word that is not a solver, or a robust loss on the scipy path with other
    residuals than tie points, is refused."""
    rng = np.random.default_rng(6)
    pb, truth = block(rng, n_points=40)
    tie_only = {"fixed_images": {0, 5}, "markers": np.zeros((0, 3)), "mobs_image": np.zeros(0, int),
                "mobs_marker": np.zeros(0, int), "mobs_xy": np.zeros((0, 2))}
    plain = bundle.Problem(**{**pb.__dict__, **tie_only})
    pb.gcps = _gcps(truth)
    monkeypatch.delenv("PPG_ENGINE", raising=False)
    monkeypatch.delenv("PPG_NATIVE", raising=False)
    monkeypatch.setattr(_native, "has", lambda feature: False)
    with caplog.at_level(logging.WARNING, logger="pyarchinit_photogrammetry"):
        res = bundle.adjust(pb, max_iterations=2, solver="native")
    assert res.solver == "scipy" and "API 12" in res.fallback
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING and "API 12" in r.getMessage()]
    assert len(warnings) == 1
    with caplog.at_level(logging.INFO, logger="pyarchinit_photogrammetry"):
        res = bundle.adjust(pb, max_iterations=2, solver="auto")  # auto wanted the native solver too
    assert res.solver == "scipy" and "API 12" in res.fallback and res.linear_solver is None
    assert isinstance(res.termination, str) and np.isfinite(res.cost) and np.isfinite(res.gradient_max)
    assert res.seconds > 0
    said = [r.levelno for r in caplog.records if "API 12" in r.getMessage()]
    assert said == [logging.WARNING, logging.INFO]  # asked for by name: a warning; auto on its own: a line
    res = bundle.adjust(pb, max_iterations=2, solver="scipy")  # scipy by name has nothing to say
    assert res.solver == "scipy" and res.fallback is None
    with pytest.raises(ValueError, match="auto, native or scipy"):
        bundle.adjust(pb, solver="ceres")
    with pytest.raises(ValueError, match="control point"):  # scipy would weigh the control points by the loss too
        bundle.adjust(pb, solver="scipy", loss="huber")
    with pytest.raises(ValueError, match="none, huber or cauchy"):
        bundle.adjust(plain, solver="scipy", loss="tukey")
    robust = bundle.adjust(plain, max_iterations=2, solver="scipy", loss="huber", loss_scale=2.0)
    assert robust.solver == "scipy" and np.isfinite(robust.cost)  # tie points only: scipy's loss is the same
    monkeypatch.setenv("PPG_NATIVE", "0")
    assert "PPG_NATIVE=0" in bundle.native_ready(pb)


def test_the_fallback_keeps_the_squared_loss_on_a_block_with_references(monkeypatch, caplog):
    """``solver="native", loss="huber"`` on a block with control points where the native solver cannot run:
    scipy adjusts it with the squared loss, the result and the one warning say so, nothing is raised (a
    fallback is never an error); asked for by name, scipy still refuses a robust loss on such a block."""
    rng = np.random.default_rng(11)
    pb, truth = block(rng, n_points=40)
    pb.gcps = _gcps(truth)
    monkeypatch.delenv("PPG_ENGINE", raising=False)
    monkeypatch.setenv("PPG_NATIVE", "0")
    with caplog.at_level(logging.WARNING, logger="pyarchinit_photogrammetry"):
        res = bundle.adjust(pb, max_iterations=2, solver="native", loss="huber", loss_scale=2.0)
    assert res.solver == "scipy" and "PPG_NATIVE=0" in res.fallback and "squared loss" in res.fallback
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1 and "PPG_NATIVE=0" in warnings[0] and "squared loss" in warnings[0]
    assert res.cost == bundle.adjust(pb, max_iterations=2, solver="scipy").cost  # the same squared-loss solve
    with pytest.raises(ValueError, match="control point"):
        bundle.adjust(pb, max_iterations=2, solver="scipy", loss="huber")
    # "auto" turned to the native solver on its own: the fallback is a line of the log, the dropped loss a warning
    assert bundle.NATIVE_BY_DEFAULT is True
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="pyarchinit_photogrammetry"):
        plain = bundle.adjust(pb, max_iterations=2, solver="auto")
        robust = bundle.adjust(pb, max_iterations=2, solver="auto", loss="huber", loss_scale=2.0)
    assert plain.solver == robust.solver == "scipy" and "squared loss" not in plain.fallback
    assert "squared loss" in robust.fallback
    said = [(r.levelno, r.getMessage()) for r in caplog.records if "PPG_NATIVE=0" in r.getMessage()]
    assert [level for level, _ in said] == [logging.INFO, logging.WARNING] and "squared loss" in said[1][1]


@needs_native
def test_auto_takes_the_native_solver_when_the_core_is_present(monkeypatch, caplog):
    """Since its gate ``solver="auto"`` is the native solver (:data:`bundle.NATIVE_BY_DEFAULT`), with or without
    ``PPG_ENGINE=native``; scipy runs by name. Where the native solver cannot take the block - a camera model
    outside its kernels, the core switched off - ``auto`` falls back on scipy as before, with the reason in the
    result and a line of the log (a warning when the native solver was asked for by name)."""
    rng = np.random.default_rng(7)
    pb, truth = block(rng, n_points=40)
    pb.gcps = _gcps(truth)
    monkeypatch.delenv("PPG_ENGINE", raising=False)
    monkeypatch.delenv("PPG_NATIVE", raising=False)
    assert bundle.NATIVE_BY_DEFAULT is True and bundle.native_ready(pb) is None
    res = bundle.adjust(pb, solver="auto")
    assert res.solver == "native" and res.fallback is None and res.linear_solver == "dense"
    monkeypatch.setenv("PPG_ENGINE", "native")
    assert bundle.adjust(pb, max_iterations=2, solver="auto").solver == "native"
    monkeypatch.delenv("PPG_ENGINE")
    assert bundle.adjust(pb, max_iterations=2, solver="scipy").solver == "scipy"
    fisheye = bundle.Problem(**{**pb.__dict__, "cameras": [("OPENCV_FISHEYE", [F, F, W / 2, H / 2, 0, 0, 0, 0], W, H)]})
    assert "OPENCV_FISHEYE" in bundle.native_ready(fisheye)
    with caplog.at_level(logging.INFO, logger="pyarchinit_photogrammetry"):
        res = bundle.adjust(fisheye, max_iterations=2, solver="auto")
    assert res.solver == "scipy" and "OPENCV_FISHEYE" in res.fallback
    assert [r.levelno for r in caplog.records if "OPENCV_FISHEYE" in r.getMessage()] == [logging.INFO]
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="pyarchinit_photogrammetry"):
        res = bundle.adjust(fisheye, max_iterations=2, solver="native")
    assert res.solver == "scipy" and "OPENCV_FISHEYE" in res.fallback
    assert any("OPENCV_FISHEYE" in r.getMessage() for r in caplog.records if r.levelno == logging.WARNING)
    monkeypatch.setenv("PPG_NATIVE", "0")
    res = bundle.adjust(pb, max_iterations=2, solver="auto")
    assert res.solver == "scipy" and "PPG_NATIVE=0" in res.fallback


@needs_native
def test_a_progress_that_raises_stops_the_native_solve():
    class Stop(Exception):
        pass

    rng = np.random.default_rng(8)
    pb, truth = block(rng)
    pb.gcps = _gcps(truth)
    perturb(pb, rng)
    reports = []

    def stop_at_the_second(fraction, message):
        if "iteration" in message:
            reports.append(message)
            if len(reports) == 2:
                raise Stop(message)

    with pytest.raises(Stop, match="iteration 2"):
        bundle.adjust(pb, solver="native", progress=stop_at_the_second)
    assert len(reports) == 2  # the solve stopped there
    # the cancel of a Progress: its next report raises Cancelled, as in every step
    reports.clear()
    progress = Progress()

    def cancel_at_the_second(fraction, message):
        if "iteration" in message:
            reports.append(message)
            if len(reports) == 2:
                progress.cancel()

    progress.callback = cancel_at_the_second
    with pytest.raises(Cancelled):
        bundle.adjust(pb, solver="native", progress=progress)
    assert len(reports) == 2


@pytest.mark.parametrize("solver", SOLVERS)
def test_a_point_seen_once_is_held_by_both_solvers(solver):
    """A tie point with one observation cannot be adjusted: the native solver holds it, scipy would
    move it along its ray; both leave it where it starts and adjust the rest."""
    rng = np.random.default_rng(9)
    pb, truth = block(rng)
    pb.gcps = _gcps(truth)
    perturb(pb, rng)
    cam = pycolmap.Camera(model="OPENCV", width=W, height=H, params=[F, F, W / 2, H / 2, -0.02, 0.01, 0, 0])
    lone = np.array([[0.5, 0.5, 0.0]])
    px = np.asarray(cam.img_from_cam((lone - truth["centres"][8]) @ truth["rotations"][8].T))[:, :2]
    pb.points = np.vstack([pb.points, lone + 0.3])
    pb.obs_image = np.append(pb.obs_image, 8)
    pb.obs_point = np.append(pb.obs_point, len(pb.points) - 1)
    pb.obs_xy = np.vstack([pb.obs_xy, px])
    res = bundle.adjust(pb, solver=solver)
    assert res.solver == solver and res.points.shape == pb.points.shape
    assert np.array_equal(res.points[-1], pb.points[-1])
    assert np.abs(res.points[:-1] - truth["points"]).max() < 0.01
    assert np.abs(res.centres - truth["centres"]).max() < 0.005 and res.reprojection_after < 0.01


@needs_native
def test_the_problem_at_a_result_evaluates_to_its_cost():
    rng = np.random.default_rng(10)
    pb, truth = block(rng)
    pb.gcps = _gcps(truth)
    perturb(pb, rng)
    res = bundle.adjust(pb, solver="native")
    assert res.termination in ("function", "gradient", "parameters") and res.iterations > 0
    at = bundle.problem_at(pb, res)
    assert at.gcps is pb.gcps and at.free_intrinsics is pb.free_intrinsics and at.obs_xy is pb.obs_xy
    assert np.array_equal(at.centres, res.centres) and np.array_equal(at.rotations, res.rotations)
    assert at.cameras[0][1] == [float(v) for v in res.camera_params[0]] and at.cameras[0][2:] == pb.cameras[0][2:]
    assert np.array_equal(at.points, res.points) and np.array_equal(at.markers, res.markers)
    assert np.array_equal(pb.centres, bundle._Model(pb).unpack(bundle._Model(pb).start())[1])  # pb untouched
    ev = bundle.evaluate(at)
    assert abs(ev.cost - res.cost) <= 1e-9 * max(1.0, res.cost)
    assert abs(np.abs(ev.gradient).max() - res.gradient_max) <= 1e-9 * max(1.0, res.gradient_max)


def _copy_of_the_trench(processed, tmp_path):
    """The processed trench copied into ``tmp_path`` (project, files and photos) and opened: what a test that
    writes into the project works on."""
    import shutil

    import pyarchinit_photogrammetry as ppg

    doc, _, _ = processed
    d = tmp_path / "copia"
    d.mkdir()
    shutil.copy2(doc.path, d / doc.path.name)
    shutil.copytree(doc.files_dir, d / doc.files_dir.name)
    shutil.copytree(doc.path.parent / "photos", d / "photos")
    return ppg.Document.open(d / doc.path.name)


@needs_native
def test_own_adjustment_names_a_mistyped_control_point(processed, tmp_path):
    """``optimize_cameras(engine="ppg")`` on the trench with one coordinate of a control point 30 cm off: the
    record of the chunk names it, by key and label, as a suspect set aside; the others are honoured by the stated
    weights, the tie points are not loosened, and the check points stay within the thresholds of the pipeline."""
    from pyarchinit_photogrammetry.markers import gcp

    ch = _copy_of_the_trench(processed, tmp_path).chunk
    for m in ch.markers[:2]:
        m.checkpoint = True
    wrong = gcp.control_markers(ch)[3]
    wrong.reference.location = (np.asarray(wrong.reference.location, float) + [0.3, 0.0, 0.0]).tolist()
    gcp.update_transform(ch)
    ch.optimize_cameras(engine="ppg", solver="native")
    rep = ch.meta["sfm"]["optimize"]
    refs = rep["references"]
    assert refs["suspects"] == [wrong.key] and refs["suspect_labels"] == [wrong.label]
    assert refs["doubtful"] == [] == refs["doubtful_labels"] and refs["keep_controls"] is False
    assert refs["judged"] == len(refs["controls"]) - 1 >= bundle.SUSPECT_JUDGED
    assert refs["honoured"] and refs["factor"] == 1.0 and refs["reason"] is None
    row = next(c for c in refs["controls"] if c["key"] == wrong.key)
    assert row["suspect"] and row["label"] == wrong.label and row["error_m"] == pytest.approx(0.3, abs=0.02)
    assert max(c["error_m"] for c in refs["controls"] if not c["suspect"]) < 0.004
    assert refs["shift_m"] == 0.0 and refs["shift_allowed_m"] is None and len(refs["stages"]) >= 2
    import json

    json.dumps(refs)  # the record is kept in the project file
    # the transform of the chunk is still fitted on every control point, the wrong one too (the user is told to
    # check it): the check points carry a share of its 30 cm, not a bend of the block
    assert rep["after"]["check"] < 0.15
    # the word of the user that it is right: none is set aside; an option of our own adjustment alone
    with pytest.raises(ValueError, match="keep_controls is an option of engine='ppg'"):
        ch.optimize_cameras(engine="colmap", keep_controls=True)
    ch.optimize_cameras(engine="ppg", solver="native", keep_controls=True)
    refs = ch.meta["sfm"]["optimize"]["references"]
    assert refs["keep_controls"] is True and refs["suspects"] == [] and not any(c["suspect"] for c in refs["controls"])


@pytest.mark.parametrize("solver", SOLVERS)
def test_own_adjustment_of_the_trench(processed, tmp_path, monkeypatch, solver):
    """``optimize_cameras(engine="ppg", solver=...)`` on the synthetic trench, by either solver: control
    points pulled by their accuracy, two of them left as check points, the metric thresholds of the
    pipeline kept; the report says which solver ran. The control points place the block, so the focal
    length is refined as before (the report says it was not held)."""
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.markers import gcp

    copy = _copy_of_the_trench(processed, tmp_path)
    ch = copy.chunk
    for m in ch.markers[:2]:
        m.checkpoint = True
    gcp.update_transform(ch)
    sensor = next(iter(ch.sensors.values()))
    focal = tuple(sensor.params[:2])
    seen = []
    real = bundle.adjust
    monkeypatch.setattr(bundle, "adjust", lambda pb, **kwargs: seen.append(pb) or real(pb, **kwargs))
    err = ch.optimize_cameras(engine="ppg", solver=solver)
    rep = ch.meta["sfm"]["optimize"]
    assert rep["engine"] == "ppg" and rep["control_points"] >= 4 and err < 0.5
    assert rep["after"]["control"] < 0.002 and rep["after"]["check"] < 0.003
    assert rep["solver"]["requested"] == solver and rep["solver"]["used"] == solver
    assert rep["solver"]["fallback"] is None and rep["solver"]["seconds"] > 0
    assert rep["solver"]["linear_solver"] == ("dense" if solver == "native" else None)
    assert rep["focal_held"] is None and seen[-1].absolute and seen[-1].free_intrinsics == [[0, 1, 4, 5, 6, 7]]
    refs = rep["references"]  # the control points are honoured, and by the stated weights: the block agrees with them
    assert refs["honoured"] and refs["misfit_after"] <= refs["bound"] and refs["factor"] == 1.0
    assert refs["suspects"] == refs["suspect_labels"] == [] and refs["reason"] is None
    controls = {m.key: m.label for m in gcp.control_markers(ch)}
    assert {c["key"]: c["label"] for c in refs["controls"]} == controls
    assert max(c["error_m"] for c in refs["controls"]) < 0.004 and all(c["clicks"] >= 2 for c in refs["controls"])
    assert tuple(sensor.params[:2]) != focal  # refined
    # the photos of the trench have a global shutter: asked for, the velocities stay close to nothing
    ch.optimize_cameras(engine="ppg", rolling_shutter=True, solver=solver)
    rep = ch.meta["sfm"]["optimize"]
    assert rep["rolling_shutter_m"]["median"] < 0.005
    assert rep["after"]["control"] < 0.002 and rep["after"]["check"] < 0.003
    copy.save()
    again = ppg.Document.open(copy.path).chunk  # the adjusted block is saved, the report with it
    assert len(again.aligned_cameras) == len(ch.aligned_cameras)
    assert again.meta["sfm"]["optimize"]["solver"]["used"] == solver


def test_a_solver_is_an_option_of_our_own_adjustment(processed):
    """``solver=`` belongs to ``engine="ppg"``: with COLMAP's adjustment any word but ``auto`` is refused before
    any work, as is a word that is not a solver."""
    import pyarchinit_photogrammetry as ppg

    doc, _, _ = processed
    ch = ppg.Document.open(doc.path).chunk  # a copy in memory: nothing is written
    with pytest.raises(ValueError, match="engine='ppg'"):
        ch.optimize_cameras(engine="colmap", solver="native")
    with pytest.raises(ValueError, match="auto, native or scipy"):
        ch.optimize_cameras(engine="ppg", solver="ceres")
    assert "optimize" not in ch.meta["sfm"]


@needs_native
def test_cancelling_the_native_optimisation_leaves_the_model_as_it_was(processed, tmp_path):
    """A cancel pressed while the native solver runs: the step stops with ``Cancelled`` at its next report and
    the reconstruction on disk is byte for byte what it was (the model is written only after the solve), no
    report of the run is left, nothing of the safety net stays beside the model."""
    copy = _copy_of_the_trench(processed, tmp_path)
    ch = copy.chunk
    model = ch.product_path("reconstruction")
    files = sorted(p for p in model.rglob("*") if p.is_file())
    before = {p: p.read_bytes() for p in files}
    progress = Progress()
    calls = []

    def cancel_at_the_third(fraction, message):
        calls.append(message)
        if len(calls) == 3:
            progress.cancel()

    progress.callback = cancel_at_the_third
    with pytest.raises(Cancelled):
        ch.optimize_cameras(engine="ppg", solver="native", progress=progress)
    assert len(calls) == 3 and "native" in calls[0] and "iteration 2" in calls[2]
    assert sorted(p for p in model.rglob("*") if p.is_file()) == files
    assert all(p.read_bytes() == before[p] for p in files)
    assert "optimize" not in ch.meta["sfm"]
    assert not model.with_name(model.name + ".before_optimize").exists()


def test_the_plain_problem_of_a_reconstruction_is_the_tie_part_of_the_chunks(processed):
    """``problem_from_reconstruction`` is what ``problem_from_chunk`` starts from: on the trench without its markers
    the two give the same tie points, poses, calibrations and ids; the plain problem holds the first photo and the
    farthest from it, frees every calibration but the principal point, has no reference of any kind, and one
    observation per element of the tracks of the posed images."""
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.engine.sfm import load_reconstruction

    doc, _, _ = processed
    ch = ppg.Document.open(doc.path).chunk  # a copy in memory: nothing is written
    rec = load_reconstruction(ch)
    plain, ids = bundle.problem_from_reconstruction(rec)
    pb, ids_chunk = bundle.problem_from_chunk(ch, rec, use_markers=False)
    for name in ("rotations", "centres", "image_camera", "points", "obs_image", "obs_point", "obs_xy"):
        assert np.array_equal(getattr(plain, name), getattr(pb, name)), name
    assert plain.cameras == pb.cameras and plain.fixed_images == pb.fixed_images
    assert plain.free_intrinsics == pb.free_intrinsics
    assert ids == {**ids_chunk, "markers": []} and ids_chunk["markers"] == []
    far = int(np.argmax(np.linalg.norm(plain.centres - plain.centres[0], axis=1)))
    assert far != 0 and plain.fixed_images == {0, far}
    assert [c[0] for c in plain.cameras] == ["OPENCV"] and plain.free_intrinsics == [[0, 1, 4, 5, 6, 7]]
    assert len(plain.markers) == 0 and len(plain.mobs_image) == 0 and plain.gcps == plain.bars == plain.gnss == []
    assert not plain.rolling_shutter and not plain.gnss_bias and plain.pixel_sigma == 1.0
    posed = {iid for iid, im in rec.images.items() if im.has_pose}
    assert len(plain.obs_image) == sum(sum(1 for el in p.track.elements if el.image_id in posed)
                                       for p in rec.points3D.values())
    # each observation is an element of the track of its point, where the photo has it; the observations of a
    # point follow each other, the points in the order of the ids
    assert np.all(np.diff(plain.obs_point) >= 0)
    first = np.searchsorted(plain.obs_point, np.arange(len(ids["points"]) + 1))
    for n in np.linspace(0, len(ids["points"]) - 1, 300).astype(int):
        mine = sorted((ids["images"][i], *xy) for i, xy in zip(plain.obs_image[first[n]:first[n + 1]],
                                                                 plain.obs_xy[first[n]:first[n + 1]].tolist()))
        track = sorted((el.image_id, *rec.images[el.image_id].points2D[el.point2D_idx].xy.tolist())
                       for el in rec.points3D[ids["points"][n]].track.elements if el.image_id in posed)
        assert mine == track and len(mine) >= 2
    assert len(plain.obs_image) == sum(rec.images[iid].num_points3D for iid in posed)
    assert len(plain.points) == rec.num_points3D() and len(plain.centres) == len(posed) == len(ch.aligned_cameras)
    # the two readings of the features of a photo that have a point go in one order (drop_missing_points pairs them)
    for iid in ids["images"][:3]:
        image = rec.images[iid]
        assert [p.point3D_id for p in image.get_observation_points2D()] == [
            image.points2D[k].point3D_id for k in image.get_observation_point2D_idxs()]
    # a feature linked to a point the model does not hold (models of versions before 0.5) is no observation
    image = rec.images[ids["images"][0]]
    free = next(k for k in range(image.num_points2D()) if not image.points2D[k].has_point3D())
    image.set_point3D_for_point2D(free, max(ids["points"]) + 7)
    again, _ids = bundle.problem_from_reconstruction(rec)
    assert np.array_equal(again.obs_point, plain.obs_point) and np.array_equal(again.obs_xy, plain.obs_xy)


def test_a_fixed_sensor_holds_its_calibration_and_no_photo(processed):
    """A sensor marked ``fixed`` holds its calibration and nothing else: the poses held are the gauge rule's alone -
    none on a block placed by three control points, the first photo and the farthest from it on a block without
    references. The held cameras of ``_rec_fixed_cameras`` are COLMAP camera ids, never image ids: on the trench
    the one sensor's id is also an image id, the coincidence that once froze that photo's pose."""
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.engine.sfm import _rec_fixed_cameras, load_reconstruction

    doc, _, _ = processed
    ch = ppg.Document.open(doc.path).chunk  # a copy in memory: nothing is written
    for sensor in ch.sensors.values():
        sensor.fixed = True
    rec = load_reconstruction(ch)
    held = _rec_fixed_cameras(ch, rec)
    assert held == set(rec.cameras) and held & set(rec.images)  # a held camera id that is an image id too
    pb, _ids = bundle.problem_from_chunk(ch, rec)  # the control points of the trench place the block
    assert len(pb.gcps) >= 3 and pb.fixed_images == set() and pb.free_intrinsics == [[]]
    plain, _ids = bundle.problem_from_chunk(ch, rec, use_markers=False)
    far = int(np.argmax(np.linalg.norm(plain.centres - plain.centres[0], axis=1)))
    assert far != 0 and plain.fixed_images == {0, far} and plain.free_intrinsics == [[]]
    lay = bundle._Layout(plain)
    assert lay.size == 6 * (len(plain.centres) - 2) + 3 * len(plain.points)  # no intrinsic column, two photos held


def test_a_problem_says_whether_its_references_place_it_and_its_focal_length_can_be_held():
    """``Problem.absolute``: three control points or more, or three GNSS positions or more, place the block
    (bars give it a size, not a place); ``hold_focal_length`` takes the focal length out of the free parameters
    of every camera - one index for the models with a single focal length, two for the others - and leaves
    the rest, doing nothing more a second time."""
    rng = np.random.default_rng(12)
    pb, truth = block(rng, n_points=40)
    assert pb.absolute is False and pb.gcps == [] and pb.gnss == []
    pb.gcps = _gcps(truth, which=(0, 1))
    pb.bars = [(0, 2, 1.0, 0.001), (1, 3, 1.0, 0.001)]
    assert pb.absolute is False
    pb.gcps = _gcps(truth)
    assert pb.absolute is True
    pb.gcps = []
    pb.gnss = [(i, truth["centres"][i].copy(), np.full(3, 0.02), 0) for i in range(2)]
    assert pb.absolute is False
    pb.gnss.append((2, truth["centres"][2].copy(), np.full(3, 0.02), 0))
    assert pb.absolute is True
    assert pb.cameras[0][0] == "OPENCV" and pb.free_intrinsics == [[0, 1, 4, 5]]  # the block frees k1, k2 only
    bundle.hold_focal_length(pb)
    assert pb.free_intrinsics == [[4, 5]]
    bundle.hold_focal_length(pb)
    assert pb.free_intrinsics == [[4, 5]]
    two = bundle.Problem(**{**pb.__dict__, "cameras": [("SIMPLE_RADIAL", [F, W / 2, H / 2, 0.0], W, H),
                                                      ("PINHOLE", [F, F, W / 2, H / 2], W, H)],
                            "free_intrinsics": [[0, 1, 2, 3], [0, 1, 2, 3]]})
    bundle.hold_focal_length(two)
    assert two.free_intrinsics == [[1, 2, 3], [2, 3]]


def test_gnss_positions_in_the_coordinate_system_of_the_chunk(processed):
    """The GNSS term pulls each camera towards its position in the coordinate system of the chunk: a position read in
    longitude and latitude (EXIF, XMP, MRK) is converted first, never taken as metres; on a chunk still in local
    coordinates such a position cannot be placed and is left out."""
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.core import crs as crs_mod
    from pyarchinit_photogrammetry.engine.sfm import load_reconstruction
    from pyarchinit_photogrammetry.gnss.apply import set_camera_position

    doc, _, _ = processed
    ch = ppg.Document.open(doc.path).chunk  # a copy in memory: nothing is saved
    assert ch.crs == "EPSG:3004" and len(ch.aligned_cameras) > 3
    for cam in ch.aligned_cameras:
        world = ch.to_world(np.asarray([cam.center], float))
        lonlat = crs_mod.transform_points(world, ch.crs, "EPSG:4979")[0]
        set_camera_position(cam, list(lonlat), "EPSG:4979", [0.01, 0.01, 0.02], "dji_mrk", status="fix",
                            height="ellipsoidal")
    rec = load_reconstruction(ch)
    pb, _ids = bundle.problem_from_chunk(ch, rec, use_markers=False, gnss="plain")
    assert len(pb.gnss) == len(ch.aligned_cameras)
    for index, target, _sigma, _flight in pb.gnss:  # each camera where its position says, within a centimetre
        assert np.linalg.norm(target - pb.centres[index]) * ch.scale < 0.01

    ch.crs = crs_mod.LOCAL
    pb, _ids = bundle.problem_from_chunk(ch, rec, use_markers=False, gnss="plain")
    assert pb.gnss == []
