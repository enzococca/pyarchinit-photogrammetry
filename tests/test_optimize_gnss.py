"""*Ottimizza camere* held by the GNSS positions of the photos, and the safety net that undoes an optimisation that
bends the block.

A nadir block over nearly flat ground has a soft mode: the block curves into a dome while the radial distortion and
the focal length make up for it in the photos, at almost no cost in reprojection error. The incremental alignment
holds it to the positions of the photos (pose priors); COLMAP's free adjustment, without them, slides along the mode
(82 RTK-fix captures of a DJI P4 Multispectral: cameras from 3 cm to metres off their positions, reprojection error
unchanged). The blocks here are synthetic COLMAP models, the observations with half a pixel of noise: no photos are
read, every adjustment takes a couple of seconds."""
from __future__ import annotations

import logging
import types

import numpy as np
import pytest

import pyarchinit_photogrammetry as ppg
from pyarchinit_photogrammetry import _native
from pyarchinit_photogrammetry.core.camera import Camera, Sensor
from pyarchinit_photogrammetry.engine import sfm
from pyarchinit_photogrammetry.gnss.apply import set_camera_position
from pyarchinit_photogrammetry.markers import gcp

pycolmap = pytest.importorskip("pycolmap")

needs_native = pytest.mark.skipif(not (_native.enabled() and _native.has("bundle")),
                                  reason="the native core with the bundle adjustment (API 12) is not installed, or "
                                         "PPG_NATIVE=0")
SOLVERS = ["scipy", pytest.param("native", marks=needs_native)]  # the solvers of our own adjustment
W, H, F = 1000, 750, 1000.0
K1, K2 = -0.05, 0.01
ORIGIN = np.array([500000.0, 4500000.0, 60.0])  # the internal frame is the projected system less this


def _look_down(yaw: float, pitch: float = 0.0) -> np.ndarray:
    """world -> camera of a photo looking straight down, turned by ``yaw`` and leaning forward by ``pitch``."""
    down = np.array([[1.0, 0, 0], [0, -1.0, 0], [0, 0, -1.0]])
    c, s = np.cos(yaw), np.sin(yaw)
    turned = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1.0]]) @ down
    c, s = np.cos(pitch), np.sin(pitch)
    return np.array([[c, 0, s], [0, 1.0, 0], [-s, 0, c]]) @ turned


def _rtk_block(folder, seed: int = 0, accuracy=(0.02, 0.02, 0.02), status: str | None = "fix",
               pitch: float = 0.0):
    """A drone block as an alignment leaves it: 5 strips of 8 nadir photos 40 m above ground with 3 dm of relief
    (EPSG:32632 less :data:`ORIGIN`), its COLMAP model (6000 points, observations with 0.5 px of noise, the radial
    distortion of the lens) and every photo with a position 1 cm (per axis) off its camera, of the given accuracy
    and RTK ``status``. ``pitch``: the photos lean forward by so many radians (a gimbal pitched on a flight flown
    one way and back: the strips look opposite ways, which tells the focal length from the height). Returns the
    document and the chunk."""
    rng = np.random.default_rng(seed)
    rotations, centres = [], []
    for row in range(5):
        xs = (np.arange(8) - 3.5) * 8.0
        for x in (xs if row % 2 == 0 else xs[::-1]):  # flown one way and back
            rotations.append(_look_down(np.pi * (row % 2), pitch))
            centres.append([x, (row - 2) * 12.0, 40.0])
    xy = rng.uniform([-52.0, -45.0], [52.0, 45.0], (6000, 2))
    points = np.column_stack([xy, 0.3 * np.sin(xy[:, 0] / 15.0) + 0.2 * np.cos(xy[:, 1] / 11.0)])
    lens = pycolmap.Camera(model="OPENCV", width=W, height=H, params=[F, F, W / 2, H / 2, K1, K2, 0.0, 0.0])
    seen, tracks = [], {}
    for i, (r, c) in enumerate(zip(rotations, centres)):
        pc = (points - c) @ r.T
        px = np.asarray(lens.img_from_cam(pc))[:, :2]
        ids = np.flatnonzero((pc[:, 2] > 0) & (px[:, 0] > 2) & (px[:, 0] < W - 2) & (px[:, 1] > 2) & (px[:, 1] < H - 2))
        seen.append((ids, px[ids] + rng.normal(0.0, 0.5, (len(ids), 2))))
        for n, pid in enumerate(ids):
            tracks.setdefault(int(pid), []).append((i + 1, n))
    doc = ppg.Document()
    ch = doc.add_chunk("rtk")
    doc.save(folder / "rtk.ppg")
    txt = ch.data_dir / "sfm" / "model_txt"
    txt.mkdir(parents=True)
    (txt / "cameras.txt").write_text(f"1 OPENCV {W} {H} {F} {F} {W / 2} {H / 2} {K1} {K2} 0 0\n")
    lines = []
    for i, (r, c, (ids, xy_obs)) in enumerate(zip(rotations, centres, seen)):
        q, t = pycolmap.Rotation3d(r).quat, -r @ np.asarray(c)  # quat: x, y, z, w
        pose = " ".join(format(float(v), ".17g") for v in (q[3], q[0], q[1], q[2], *t))
        obs = " ".join(f"{x:.17g} {y:.17g} {pid + 1 if len(tracks[int(pid)]) >= 2 else -1}"
                       for (x, y), pid in zip(xy_obs, ids))
        lines.append(f"{i + 1} {pose} 1 p{i:03d}.jpg\n{obs}\n")
    (txt / "images.txt").write_text("".join(lines))
    (txt / "points3D.txt").write_text("".join(
        f"{pid + 1} {points[pid][0]:.17g} {points[pid][1]:.17g} {points[pid][2]:.17g} 128 128 128 0.5 "
        + " ".join(f"{a} {b}" for a, b in tr) + "\n" for pid, tr in tracks.items() if len(tr) >= 2))
    rec = pycolmap.Reconstruction()
    rec.read_text(str(txt))
    model = ch.data_dir / "sfm" / "model"
    model.mkdir()
    rec.write(str(model))
    ch.sensors[0] = Sensor(key=0, label="drone", width=W, height=H, params=[F, F, W / 2, H / 2, K1, K2, 0.0, 0.0])
    names = {}
    for i, c in enumerate(centres):
        cam = Camera(key=i, label=f"p{i:03d}", path=f"p{i:03d}.jpg", sensor_key=0)
        ch.cameras.append(cam)
        names[str(i)] = f"p{i:03d}.jpg"
        position = np.asarray(c) + ORIGIN + rng.normal(0.0, 0.01, 3)
        set_camera_position(cam, [float(v) for v in position], "EPSG:32632", list(accuracy), "positions_file",
                            status=status, height="ellipsoidal")
    ch.meta["sfm"] = {"names": names, "image_root": str(folder)}
    ch._set_product("reconstruction", model)
    sfm.import_reconstruction(ch, rec)
    ch.crs = "EPSG:32632"
    ch.transform = np.eye(4)
    ch.transform[:3, 3] = ORIGIN
    doc.save()
    return doc, ch


def _ground(x, y):
    return 0.3 * np.sin(x / 15.0) + 0.2 * np.cos(y / 11.0)


def _add_control_points(ch, height_offset: float = 0.0) -> list:
    """Five markers on the ground of :func:`_rtk_block` (the corners of the block and its middle), measured exactly in
    every photo that sees them, with references ``height_offset`` metres above where they are (another height datum
    than the GNSS of the photos); accuracy 5 mm."""
    out = []
    for n, (x, y) in enumerate([(-24.0, -20.0), (24.0, -20.0), (24.0, 20.0), (-24.0, 20.0), (1.0, 1.0)]):
        point = np.array([x, y, _ground(x, y)])
        m = ch.add_marker(f"GCP {n + 1}", reference=list(point + ORIGIN + [0.0, 0.0, height_offset]))
        for cam in ch.cameras:
            px, depth = cam.project(ch.sensors[0], point[None])
            if depth[0] > 0 and 2 < px[0, 0] < W - 2 and 2 < px[0, 1] < H - 2:
                ch.add_marker_projection(m, cam, px[0, 0], px[0, 1], pinned=True)
        out.append(m)
    ch.triangulate_markers()
    return out


def _offsets(ch) -> np.ndarray:
    """``estimated - reference`` (m) of every camera, in the order of the cameras."""
    errors = gcp.camera_reference_errors(ch)
    return np.array([errors[c.key]["delta"] for c in ch.cameras], float)


def _rms(d: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.sum(d * d, axis=1))))


def _model_centres(ch) -> np.ndarray:
    rec = sfm.load_reconstruction(ch)
    return np.array([rec.images[i].projection_center() for i in sorted(rec.images)], float)


def _mean_reprojection_error(ch) -> float:
    rec = sfm.load_reconstruction(ch)
    rec.update_point_3d_errors()
    return float(rec.compute_mean_reprojection_error())


def _dome(rec, depth: float = 0.002) -> None:
    """Bend ``rec`` the way a free adjustment does: every camera raised by ``depth`` times the square of its
    distance from the middle of the block (1.8 m at 30 m)."""
    poses = {fid: f.rig_from_world for fid, f in rec.frames.items() if f.has_pose}
    centres = {fid: -p.rotation.matrix().T @ p.translation for fid, p in poses.items()}
    middle = np.mean(list(centres.values()), axis=0)
    for fid, pose in poses.items():
        lift = np.array([0.0, 0.0, depth * float(np.sum((centres[fid][:2] - middle[:2]) ** 2))])
        rec.frames[fid].rig_from_world = pycolmap.Rigid3d(pose.rotation,
                                                          pose.translation - pose.rotation.matrix() @ lift)


class _Summary:
    """Stands for COLMAP's summary of a solve."""

    def __init__(self, termination: str = "CONVERGENCE", usable: bool = True):
        self.termination_type = types.SimpleNamespace(name=termination)
        self.usable = usable

    def is_solution_usable(self) -> bool:
        return self.usable

    def brief_report(self) -> str:
        return f"Ceres Solver Report: Iterations: 1, Termination: {self.termination_type.name}"


class _BendingAdjuster:
    """Stands for COLMAP's pose-prior adjuster: its solve bends the block."""

    def __init__(self, rec):
        self.rec = rec

    def solve(self):
        _dome(self.rec)
        return _Summary()


class _FailingAdjuster:
    """Stands for COLMAP's pose-prior adjuster whose solve fails: Ceres leaves the parameters as they were."""

    def __init__(self, rec):
        self.rec = rec

    def solve(self):
        return _Summary("FAILURE", usable=False)


def _unchanged(pb, moved=None, bias=None):
    """What our adjustment returns for ``pb`` (:class:`.bundle.Result`), the centres moved by ``moved`` (index ->
    vector) and the biases per flight ``bias``."""
    from pyarchinit_photogrammetry.engine import bundle

    centres = np.array(pb.centres, float)
    for i, delta in (moved or {}).items():
        centres[i] = centres[i] + delta
    return bundle.Result(np.array(pb.rotations), centres, [list(c[1]) for c in pb.cameras], np.array(pb.points),
                         np.array(pb.markers), None, dict(bias or {}), 0.0, 0.0, 0.5, 0.5, 1, True)


def test_rtk_block_stays_on_its_positions(tmp_path):
    """The default optimisation of a block of RTK fixes (positions at 2 cm) keeps the cameras on their positions:
    the offsets no more than twice those the alignment left, every camera height within 5 cm of its reference. The
    ground stays where it was too: with the cameras held, photos taken looking down from one height cannot tell
    the focal length from the distance to the ground, and the focal length of the alignment is kept."""
    doc, ch = _rtk_block(tmp_path)
    aligned = _offsets(ch)
    ground, focal = float(np.median(ch.tie_points.xyz[:, 2])), ch.sensors[0].params[0]
    err = ch.optimize_cameras()
    optimised = _offsets(ch)
    assert _rms(optimised) <= 2.0 * _rms(aligned), (_rms(aligned), _rms(optimised))
    assert np.abs(optimised[:, 2]).max() <= 0.05, np.abs(optimised[:, 2]).max()
    assert abs(float(np.median(ch.tie_points.xyz[:, 2])) - ground) < 0.02
    assert ch.sensors[0].params[0] == pytest.approx(focal, rel=1e-9)
    assert ch.sensors[0].params[4] == pytest.approx(K1, abs=0.002)  # the distortion is refined, near the true one
    rep = ch.meta["sfm"]["optimize"]
    assert {k: rep["gnss"][k] for k in ("mode", "photos", "states")} == {"mode": "auto", "photos": 40,
                                                                          "states": {"fix": 40}}
    assert rep["gnss"]["usable"] is True and rep["gnss"]["termination"] in ("CONVERGENCE", "NO_CONVERGENCE")
    assert rep["focal_held"] == sfm.FOCAL_HELD_BY_POSITIONS
    assert rep["reverted"] is False
    assert rep["camera_offsets"] == {"cameras": 40, "before": pytest.approx(_rms(aligned)),
                                     "after": pytest.approx(_rms(optimised)), "placed": False}
    assert err < 0.8  # half a pixel of noise on the observations
    doc.save()
    again = ppg.Document.open(doc.path).chunk  # the adjusted block is the one saved
    assert np.allclose(_offsets(again), optimised, atol=1e-6)


@pytest.mark.parametrize("gnss", ["off", "auto"])
def test_unconstrained_bend_is_reverted(tmp_path, monkeypatch, caplog, gnss):
    """An adjustment that takes the cameras far from their accurate positions (here one that only bends the
    block) is undone: the reconstruction, the cameras and the georeference of before are put back, the report
    says so and the log warns."""
    doc, ch = _rtk_block(tmp_path)
    centres = {c.key: c.center for c in ch.cameras}
    model = _model_centres(ch)
    transform = ch.transform.copy()
    error = _mean_reprojection_error(ch)
    built = []

    def adjuster(options, prior_options, config, priors, rec):
        built.append(len(priors))
        return _BendingAdjuster(rec)

    if gnss == "off":
        monkeypatch.setattr(sfm, "_adjust", lambda rec, *args, **kwargs: _dome(rec))
    else:
        monkeypatch.setattr(pycolmap, "create_pose_prior_bundle_adjuster", adjuster)
    with caplog.at_level(logging.WARNING):
        err = ch.optimize_cameras(gnss=gnss)
    rep = ch.meta["sfm"]["optimize"]
    assert rep["reverted"] is True
    offsets = rep["camera_offsets"]
    assert offsets["cameras"] == 40 and offsets["after"] > offsets["before"] + 0.3
    assert built == ([] if gnss == "off" else [40])
    # the report is the one of the alignment kept: the run undone is under "undone"
    assert set(rep) == {"reprojection_error", "reverted", "camera_offsets", "undone"}
    assert rep["reprojection_error"] == pytest.approx(error)
    assert rep["undone"]["gnss"]["photos"] == (0 if gnss == "off" else 40)
    for cam in ch.cameras:
        assert np.allclose(cam.center, centres[cam.key], atol=1e-9)
    assert np.allclose(_model_centres(ch), model, atol=1e-9)  # the model on disk too
    assert np.allclose(ch.transform, transform)
    assert err == pytest.approx(error)
    assert ch.meta["sfm"]["reprojection_error"] == pytest.approx(error)
    # (a block that gives no covariance to judge its calibration by has a warning of its own before this one)
    warning = next(r.getMessage() for r in caplog.records
                   if r.levelno == logging.WARNING and "not judged" not in r.getMessage())
    assert "bent the block" in warning and "disagree with the control points" in warning
    assert "switch off the camera references" in warning
    assert not list((ch.data_dir / "sfm").glob("*before*"))  # the copy of the model goes away


def test_gnss_off_keeps_todays_behaviour(tmp_path, monkeypatch):
    """``gnss="off"`` is the adjustment of before: COLMAP's free bundle adjustment, never the pose-prior one. On
    photos whose positions are not accurate (a drone without RTK: 5/5/10 m) the default is the same, with the same
    result, and there is nothing for the safety net to judge. The calibration is refined here whatever the block
    determines (``hold_undetermined=False``, the optimisation of before): looking straight down over flat ground
    this block does not determine its focal length, and the default holds it (tests/test_optimize_undetermined.py)."""
    doc, ch = _rtk_block(tmp_path / "rtk")
    built, free = [], []
    real_adjuster, real_free = pycolmap.create_pose_prior_bundle_adjuster, pycolmap.bundle_adjustment
    monkeypatch.setattr(pycolmap, "create_pose_prior_bundle_adjuster",
                        lambda *args: built.append(1) or real_adjuster(*args))
    monkeypatch.setattr(pycolmap, "bundle_adjustment", lambda *args, **kwargs: free.append(1) or real_free(*args, **kwargs))
    ch.optimize_cameras(gnss="off", hold_undetermined=False)
    assert built == [] and free == [1]
    rep = ch.meta["sfm"]["optimize"]
    gnss = rep.get("gnss") or rep["undone"]["gnss"]  # a free adjustment that bent the block is undone
    assert gnss == {"mode": "off", "photos": 0, "states": {}}

    doc, ch = _rtk_block(tmp_path / "gps", accuracy=(5.0, 5.0, 10.0), status=None)
    rec = sfm.load_reconstruction(ch)  # what the optimisation did before: the free adjustment of COLMAP
    sfm._square_pixels(ch, rec)
    real_free(rec, pycolmap.BundleAdjustmentOptions())
    expected = {name: np.asarray(rec.images[i].projection_center()) for name, i in
                ((im.name, i) for i, im in rec.images.items())}
    names = ch.meta["sfm"]["names"]
    built.clear()
    free.clear()
    ch.optimize_cameras(hold_undetermined=False)
    assert built == [] and free == [1]
    rep = ch.meta["sfm"]["optimize"]
    assert rep["gnss"] == {"mode": "auto", "photos": 0, "states": {}} and rep["focal_held"] is None
    assert "reverted" not in rep and "camera_offsets" not in rep
    for cam in ch.cameras:
        assert np.allclose(cam.center, expected[names[str(cam.key)]], atol=1e-4)


def test_cli_optimize_gnss_option(tmp_path, monkeypatch):
    """``ppg optimize --gnss auto|off|plain|bias``: auto by default, which says how many photos held the block;
    plain and bias are options of our own engine."""
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app
    from pyarchinit_photogrammetry.core.chunk import Chunk

    doc, ch = _rtk_block(tmp_path)
    run = CliRunner().invoke
    result = run(app, ["optimize", str(doc.path)])
    assert result.exit_code == 0, result.output
    assert "held by the GNSS positions of 40 photos (fix 40)" in result.output
    assert "focal length of the alignment held" in result.output
    assert "camera offsets from their GNSS positions" in result.output
    helptext = run(app, ["optimize", "--help"]).output
    assert "focal length of the alignment is then kept" in " ".join(helptext.replace("\u2502", " ").split())
    saved = ppg.Document.open(doc.path).chunk
    assert saved.meta["sfm"]["optimize"]["gnss"]["photos"] == 40
    assert np.abs(_offsets(saved)[:, 2]).max() <= 0.05

    with monkeypatch.context() as bending:  # an optimisation the net undoes: the way out, in English
        bending.setattr(sfm, "_adjust", lambda rec, *args, **kwargs: _dome(rec))
        result = run(app, ["optimize", str(doc.path), "--gnss", "off"])
    assert result.exit_code == 0, result.output
    said = " ".join(result.output.split())
    assert "(the alignment kept); the optimisation was undone" in said
    assert "Reference pane, right click, Do not use the references of all the cameras" in said
    assert "Riferimenti" not in said

    seen = []

    def optimise(self, **kwargs):
        seen.append(kwargs)
        return 0.5

    monkeypatch.setattr(Chunk, "optimize_cameras", optimise)
    for args, engine, gnss in ((["--gnss", "off"], "auto", "off"), ([], "auto", "auto"),
                               (["--engine", "ppg"], "ppg", "auto"),
                               (["--engine", "ppg", "--gnss", "bias"], "ppg", "bias"),
                               (["--engine", "ppg", "--gnss", "plain"], "ppg", "plain")):
        result = run(app, ["optimize", str(doc.path), *args])
        assert result.exit_code == 0, result.output
        assert (seen[-1]["engine"], seen[-1]["gnss"]) == (engine, gnss)
    count = len(seen)
    for args in (["--gnss", "plain"], ["--gnss", "bias"], ["--gnss", "always"], ["--engine", "ppg", "--gnss", "x"]):
        result = run(app, ["optimize", str(doc.path), *args])
        assert result.exit_code != 0, args
    assert "--engine ppg" in run(app, ["optimize", str(doc.path), "--gnss", "plain"]).output
    assert len(seen) == count  # refused before the adjustment


def test_cli_optimize_solver_option(tmp_path, monkeypatch):
    """``ppg optimize --engine ppg --solver auto|native|scipy`` (hidden): the solver of our own adjustment, auto by
    default, refused with COLMAP's adjustment and when it is not a solver; the line printed names the solver that
    ran when it is the native one or when scipy stood in for it."""
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app
    from pyarchinit_photogrammetry.core.chunk import Chunk

    doc, ch = _rtk_block(tmp_path)
    run = CliRunner().invoke
    assert "--solver" not in run(app, ["optimize", "--help"]).output
    seen = []

    def optimise(self, **kwargs):
        seen.append(kwargs)
        self.meta.setdefault("sfm", {})["optimize"] = {"engine": kwargs["engine"], "reprojection_error": 0.5}
        if kwargs["engine"] == "ppg":
            self.meta["sfm"]["optimize"]["solver"] = {"requested": kwargs["solver"], "used": "native",
                                                      "fallback": None, "seconds": 0.1, "linear_solver": "dense"}
        return 0.5

    monkeypatch.setattr(Chunk, "optimize_cameras", optimise)
    for args, solver in (([], "auto"), (["--engine", "ppg"], "auto"),
                         (["--engine", "ppg", "--solver", "native"], "native"),
                         (["--engine", "ppg", "--solver", "scipy"], "scipy")):
        result = run(app, ["optimize", str(doc.path), *args])
        assert result.exit_code == 0, result.output
        assert seen[-1]["solver"] == solver
        assert (", solver native" in result.output) == ("ppg" in args)
    count = len(seen)
    for args in (["--solver", "native"], ["--solver", "scipy"], ["--engine", "ppg", "--solver", "ceres"]):
        result = run(app, ["optimize", str(doc.path), *args])
        assert result.exit_code != 0, args
    assert "--engine ppg" in run(app, ["optimize", str(doc.path), "--solver", "native"]).output
    assert len(seen) == count  # refused before the adjustment


def test_dialog_says_how_many_photos_hold_the_block(tmp_path, monkeypatch):
    """*Ottimizza camere* says before the run how many photos hold the block and with which RTK state, the log
    says it after; an optimisation that bends the block is undone and the window warns."""
    pytest.importorskip("PySide6")
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PPG_RENDERER", "software")
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import QApplication

    from pyarchinit_photogrammetry.gui import main_window as mw

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    doc, ch = _rtk_block(tmp_path)
    w = mw.MainWindow(doc, autoconnect=False)
    w.runner.show_dialog = False
    seen, warned = [], []
    answer = {"markers": False, "weight": 4, "pp": False, "engine": "colmap", "gnss": "auto", "rolling": False}

    def ask(cls, parent, title, fields, intro=""):
        seen.append(({f.name: f for f in fields}, intro))
        return dict(answer)

    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(ask))
    monkeypatch.setattr(w, "_warn", warned.append)
    try:
        w.optimize_cameras()
        w.runner.wait()
        app.processEvents()
        fields, intro = seen[-1]
        assert fields["gnss"].default == "auto" and fields["markers"].default is False
        assert "Posizioni GNSS usate come vincolo: 40 foto, fix." in intro
        log = " ".join(e[2] for e in w.log_pane.entries)
        assert "blocco tenuto dalle posizioni GNSS di 40 foto (fix)" in log
        assert "scarto delle camere dalle posizioni GNSS" in log and not warned
        # a free adjustment that bends the block: the alignment of before comes back, the window says so
        monkeypatch.setattr(sfm, "_adjust", lambda rec, *args, **kwargs: _dome(rec))
        answer["gnss"] = "off"
        w.optimize_cameras()
        w.runner.wait()
        app.processEvents()
        assert w.chunk.meta["sfm"]["optimize"]["reverted"] is True
        assert len(warned) == 1 and "Ottimizzazione annullata" in warned[0]
        assert "non concordano con i punti di controllo" in warned[0]
        assert "togli la spunta alle camere nel pannello Riferimenti" in warned[0]
        assert "Non usare i riferimenti di tutte le camere" in warned[0]
        log = " ".join(e[2] for e in w.log_pane.entries)
        assert "(l'allineamento tenuto)" in log
        # the way out: the camera references switched off in Riferimenti (a tick per photo, or all at once)
        pane = w.reference
        pane.set_chunk(w.chunk)
        first = pane.cams.item(0, 0)
        assert first.flags() & Qt.ItemFlag.ItemIsUserCheckable and first.checkState() == Qt.CheckState.Checked
        first.setCheckState(Qt.CheckState.Unchecked)
        assert w.chunk.cameras[0].reference.enabled is False

        def entries():  # the right click on the cameras
            return {a.text(): a for a in pane.camera_menu().actions() if a.text()}

        pane.cams.selectRow(3)  # what a right click on a row does: that camera selected
        entries()["Non usare i riferimenti delle camere selezionate"].trigger()
        assert [c.key for c in w.chunk.cameras if not c.reference.enabled] == [0, 3]
        assert {"Usa i riferimenti delle camere selezionate", "Usa i riferimenti di tutte le camere",
                "Non usare i riferimenti di tutte le camere"} <= set(entries())
        pane.cams.selectRow(7)
        entries()["Non usare i riferimenti di tutte le camere"].trigger()  # the one the warning names
        assert not any(c.reference.enabled for c in w.chunk.cameras)
        assert pane.cams.item(5, 0).checkState() == Qt.CheckState.Unchecked
        w.optimize_cameras()  # the same bending adjustment: nothing to judge it by, it stays
        w.runner.wait()
        app.processEvents()
        assert "reverted" not in w.chunk.meta["sfm"]["optimize"] and len(warned) == 1
        entries()["Usa i riferimenti di tutte le camere"].trigger()
        assert all(c.reference.enabled for c in w.chunk.cameras)
    finally:
        w.setWindowModified(False)
        w.close()


def test_control_points_in_another_height_datum_are_kept(tmp_path):
    """Control points whose heights are 30 m off the GNSS heights of the photos (orthometric against ellipsoidal):
    the optimisation on them fits a new georeference, 30 m higher, and the safety net judges the shape of the block
    against its positions (``placed``), so it does not undo a sound optimisation. The fixed points hold the block,
    so the GNSS positions take no part - the dialog's verdict and the engine's agree. The control points lie on
    the flat ground the photos look straight down on: they do not tell the focal length from the height either,
    and the focal length of the alignment is kept."""
    doc, ch = _rtk_block(tmp_path)
    _add_control_points(ch, height_offset=30.0)
    assert sfm.fixed_points_hold(ch) and sfm.gnss_hold(ch)["why"] == "markers"
    lifted, heights = ch.transform[2, 3], _world_centres(ch)[:, 2]
    ch.optimize_cameras()
    rep = ch.meta["sfm"]["optimize"]
    assert rep["reverted"] is False, rep["camera_offsets"]
    assert rep["camera_offsets"]["placed"] is True and rep["camera_offsets"]["after"] < 0.05, rep["camera_offsets"]
    assert rep["control_points"] == 5 and rep["after"]["control"] < 0.01
    assert rep["gnss"]["photos"] == 0
    if rep["intrinsics"]["checked"]:  # the focal length kept: the cameras rise with the control points, 30 m
        assert rep["focal_held"] == sfm.FOCAL_HELD_UNDETERMINED
        assert float(np.mean(_world_centres(ch)[:, 2] - heights)) == pytest.approx(30.0, abs=0.05)
    else:  # without the core that judges the block the focal length is refined, and slides with the height
        assert rep["focal_held"] is None
        assert ch.transform[2, 3] - lifted == pytest.approx(30.0, abs=0.05)  # the new georeference stays


def test_everything_the_optimisation_changed_is_put_back(tmp_path, monkeypatch):
    """An optimisation undone by the safety net leaves nothing of itself: the model on disk, the cameras, the
    calibration, the coordinate system and the georeference, the markers and the rolling-shutter velocities of
    our adjustment come back as they were."""
    doc, ch = _rtk_block(tmp_path)
    markers = _add_control_points(ch)
    ch.cameras[3].meta["rolling_shutter"] = [0.1, 0.0, 0.0, 0.0, 0.0, 0.0]
    kept = {"centres": {c.key: c.center for c in ch.cameras}, "params": list(ch.sensors[0].params),
            "model": _model_centres(ch), "crs": ch.crs, "transform": ch.transform.copy(),
            "markers": {m.key: np.array(m.position) for m in markers}}

    def everything(rec, *args, **kwargs):  # a bend, another lens, another georeference, moved markers
        _dome(rec)
        for cam in rec.cameras.values():
            cam.params = [p * 1.1 if i == 0 else p for i, p in enumerate(cam.params)]
        ch.crs = "EPSG:32633"
        ch.transform = ch.transform.copy()
        ch.transform[:3, 3] += [10.0, -5.0, 2.0]
        for cam in ch.cameras:
            cam.meta["rolling_shutter"] = [0.5, 0.0, 0.0, 0.0, 0.0, 0.0]

    monkeypatch.setattr(sfm, "_adjust", everything)
    ch.optimize_cameras(use_markers=False, gnss="off")
    assert ch.meta["sfm"]["optimize"]["reverted"] is True
    assert ch.crs == kept["crs"] and np.allclose(ch.transform, kept["transform"])
    assert list(ch.sensors[0].params) == pytest.approx(kept["params"])
    assert np.allclose(_model_centres(ch), kept["model"], atol=1e-9)
    for cam in ch.cameras:
        assert np.allclose(cam.center, kept["centres"][cam.key], atol=1e-9)
        assert cam.meta.get("rolling_shutter") == ([0.1, 0.0, 0.0, 0.0, 0.0, 0.0] if cam.key == 3 else None)
    for m in markers:
        assert np.allclose(m.position, kept["markers"][m.key])


def test_a_cancelled_optimisation_puts_the_alignment_back(tmp_path, monkeypatch):
    """Cancelled half way - the model written, the cameras imported and the report of the run written, the net
    not reached - the optimisation puts the alignment of before back, its report too (none when there was none:
    the PDF and the tables print it as the optimisation step), and the cancellation goes on; no copy is left."""
    from pyarchinit_photogrammetry.core.progress import Cancelled, Progress

    doc, ch = _rtk_block(tmp_path)
    centres = {c.key: c.center for c in ch.cameras}
    model = _model_centres(ch)
    error = _mean_reprojection_error(ch)
    running = {}

    def bend_then_cancel(rec, *args, **kwargs):
        _dome(rec)
        running["progress"].cancel()  # pressed while the adjustment ran: the next report of progress stops the step

    monkeypatch.setattr(sfm, "_adjust", bend_then_cancel)
    for previous in (None, {"reprojection_error": 0.5, "control_points": 0, "steps": 0}):
        if previous is not None:
            ch.meta["sfm"]["optimize"] = dict(previous)
        assert ("optimize" in ch.meta["sfm"]) == (previous is not None)
        running["progress"] = Progress(lambda fraction, message: None)
        with pytest.raises(Cancelled):
            ch.optimize_cameras(gnss="off", progress=running["progress"])
        for cam in ch.cameras:
            assert np.allclose(cam.center, centres[cam.key], atol=1e-9)
        assert np.allclose(_model_centres(ch), model, atol=1e-9)
        assert not list((ch.data_dir / "sfm").glob("model.*"))
        assert ch.meta["sfm"].get("optimize") == previous  # no report of the run that stopped
        assert ch.meta["sfm"]["reprojection_error"] == pytest.approx(error)


def test_a_copy_that_cannot_be_made_leaves_nothing(tmp_path, monkeypatch):
    """The copy of the model the safety net needs cannot be finished (a full disk): the half copy is removed, the
    optimisation does not start and the error says why; the model is untouched."""
    doc, ch = _rtk_block(tmp_path)
    model = _model_centres(ch)
    ran = []
    monkeypatch.setattr(sfm, "_adjust", lambda *args, **kwargs: ran.append(1))

    def half_copy(src, dst, *args, **kwargs):
        (dst / "cameras.bin").parent.mkdir(parents=True)
        (dst / "cameras.bin").write_bytes(b"half")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(sfm.shutil, "copytree", half_copy)
    with pytest.raises(OSError, match="No space left"):
        ch.optimize_cameras(gnss="off")
    assert ran == [] and not list((ch.data_dir / "sfm").glob("model.*"))
    assert np.allclose(_model_centres(ch), model, atol=1e-9)


def test_an_unusable_solve_holds_nothing(tmp_path, monkeypatch, caplog):
    """A pose-prior adjustment whose solve cannot be used (Ceres FAILURE: the parameters are left as they were) is
    not reported as a block held by the positions: the report says how it ended and the log warns."""
    doc, ch = _rtk_block(tmp_path)
    centres = {c.key: c.center for c in ch.cameras}
    monkeypatch.setattr(pycolmap, "create_pose_prior_bundle_adjuster",
                        lambda options, prior_options, config, priors, rec: _FailingAdjuster(rec))
    with caplog.at_level(logging.INFO):
        ch.optimize_cameras()
    rep = ch.meta["sfm"]["optimize"]
    assert rep["gnss"] == {"mode": "auto", "photos": 0, "states": {}, "termination": "FAILURE", "usable": False}
    assert rep["focal_held"] is None and rep["reverted"] is False
    for cam in ch.cameras:
        assert np.allclose(cam.center, centres[cam.key], atol=1e-6)
    messages = [r.getMessage() for r in caplog.records]
    assert any("Ceres Solver Report" in m for m in messages)
    assert any("failed (FAILURE)" in r.getMessage() for r in caplog.records if r.levelno == logging.WARNING)


def test_bias_mode_judges_each_position_less_the_bias_of_its_flight(tmp_path, monkeypatch):
    """Our adjustment with a bias per flight: the positions of each flight are off by its bias, the cameras end where
    the positions less the bias put them. The net measures each camera against its position less the bias of its
    flight, and keeps the result; measured against the raw positions it would undo it (two flights 1.2 m apart,
    strip by strip)."""
    from pyarchinit_photogrammetry.engine import bundle

    doc, ch = _rtk_block(tmp_path)
    for cam in ch.cameras:  # the even strips flown first, the odd ones an hour later: two flights
        strip = cam.key // 8
        cam.meta["datetime"] = f"2026:10:27 {10 + strip % 2:02d}:{strip:02d}:{cam.key % 8 * 3:02d}"
    flights = bundle.flights(ch.cameras)
    assert len(set(flights.values())) == 2
    bias = {1: np.array([0.0, 0.0, 0.6]), 2: np.array([0.0, 0.0, -0.6])}

    def adjust(pb, max_iterations=100, progress=None, solver="auto"):  # measured = true + bias: cameras move by -bias
        return _unchanged(pb, {i: -bias[flight] for i, _target, _sigma, flight in pb.gnss}, bias)

    monkeypatch.setattr(bundle, "adjust", adjust)
    ch.optimize_cameras(engine="ppg", gnss="bias")
    rep = ch.meta["sfm"]["optimize"]
    assert rep["reverted"] is False and rep["camera_offsets"]["flight_bias"] is True
    assert rep["camera_offsets"]["after"] < 0.05, rep["camera_offsets"]

    doc, ch = _rtk_block(tmp_path / "raw")  # the same, judged on the raw positions: undone
    for cam in ch.cameras:
        strip = cam.key // 8
        cam.meta["datetime"] = f"2026:10:27 {10 + strip % 2:02d}:{strip:02d}:{cam.key % 8 * 3:02d}"
    monkeypatch.setattr(sfm, "_flight_bias", lambda chunk: {})
    ch.optimize_cameras(engine="ppg", gnss="bias")
    assert ch.meta["sfm"]["optimize"]["reverted"] is True


def test_our_engine_holds_the_focal_length_under_auto(tmp_path, monkeypatch):
    """Our adjustment under ``gnss="auto"``: the accurate positions hold the block with the focal length of the
    alignment kept, as with COLMAP; ``"plain"`` asked for leaves it to the adjustment, which refines it where the
    block determines it - this one, looking straight down over flat ground, does not, and keeps its focal length
    (the distortion is still refined) unless ``hold_undetermined=False`` says to refine it whatever the block
    determines; with fixed points (the same rule as the dialog's) the positions take no part."""
    from pyarchinit_photogrammetry.engine import bundle

    seen = []

    def adjust(pb, max_iterations=100, progress=None, solver="auto", function_tolerance=None):
        seen.append(pb)
        return _unchanged(pb)

    monkeypatch.setattr(bundle, "adjust", adjust)
    doc, ch = _rtk_block(tmp_path)
    assert sfm.gnss_hold(ch)["photos"] == 40
    ch.optimize_cameras(engine="ppg")
    rep = ch.meta["sfm"]["optimize"]
    assert rep["gnss"]["mode"] == "plain" and rep["gnss"]["photos"] == 40
    assert rep["focal_held"] == sfm.FOCAL_HELD_BY_POSITIONS
    assert seen[-1].free_intrinsics[0] == [4, 5, 6, 7]  # OPENCV: the distortion refined, fx, fy (and cx, cy) held
    ch.optimize_cameras(engine="ppg", gnss="plain", hold_undetermined=False)
    rep = ch.meta["sfm"]["optimize"]
    assert rep["focal_held"] is None and seen[-1].free_intrinsics[0] == [0, 1, 4, 5, 6, 7]
    checked = bundle.covariance_ready(seen[-1]) is None  # the core that judges the block is there
    ch.optimize_cameras(engine="ppg", gnss="plain")
    rep = ch.meta["sfm"]["optimize"]
    assert rep["intrinsics"]["checked"] is checked
    assert rep["focal_held"] == (sfm.FOCAL_HELD_UNDETERMINED if checked else None)
    assert seen[-1].free_intrinsics[0] == ([4, 5, 6, 7] if checked else [0, 1, 4, 5, 6, 7])

    _add_control_points(ch)
    assert sfm.gnss_hold(ch)["why"] == "markers"
    ch.optimize_cameras(engine="ppg", hold_undetermined=False)
    rep = ch.meta["sfm"]["optimize"]
    assert rep["gnss"]["mode"] == "off" and rep["gnss"]["photos"] == 0 and rep["focal_held"] is None
    assert seen[-1].gnss == [] and len(seen[-1].gcps) == 5 and seen[-1].free_intrinsics[0] == [0, 1, 4, 5, 6, 7]


@pytest.mark.parametrize("solver", SOLVERS)
def test_a_block_without_references_holds_its_focal_length(tmp_path, monkeypatch, solver):
    """A block nothing places - the references of the cameras off, no control point, no scale bar - through our
    own adjustment keeps the focal length of every sensor exactly, by either solver and whatever was asked
    (``gnss="plain"`` with no position to use, the principal point fitted): seen from one height over flat
    ground, the focal length and the depth of the scene scale together at the same cost, and a Newton solver
    walks that valley. The report says why it was held; the rest of the calibration is refined where the block
    determines it (photos looking straight down do not determine the radial terms either: with the core that
    judges the block they stay as well); the first photo and the farthest from it hold the block."""
    from pyarchinit_photogrammetry.engine import bundle

    doc, ch = _rtk_block(tmp_path)
    for cam in ch.cameras:
        cam.reference.enabled = False
    assert sfm.gnss_hold(ch)["why"] == "none" and not sfm.fixed_points_hold(ch)
    focal = tuple(ch.sensors[0].params[:2])
    seen = []
    real = bundle.adjust
    monkeypatch.setattr(bundle, "adjust", lambda pb, **kwargs: seen.append(pb) or real(pb, **kwargs))
    err = ch.optimize_cameras(engine="ppg", solver=solver)
    rep = ch.meta["sfm"]["optimize"]
    assert err < 1.0 and rep["solver"]["used"] == solver and rep["solver"]["fallback"] is None
    assert rep["focal_held"] == sfm.FOCAL_HELD_NO_REFERENCES
    assert rep["gnss"] == {"mode": "off", "photos": 0, "states": {}}
    assert rep["control_points"] == rep["scale_bars"] == rep["gnss_positions"] == 0
    assert tuple(ch.sensors[0].params[:2]) == focal  # exactly
    assert ch.sensors[0].params[4] == pytest.approx(K1, abs=0.002)  # the distortion near the true one

    def refined(asked):
        """What the adjustment frees of ``asked``: the groups the check of the calibrations does not hold."""
        held = rep["intrinsics"]["held"]
        gone = {k for group, columns in (("principal_point", (2, 3)), ("radial", (4, 5)), ("tangential", (6, 7)))
                if held[group] for k in columns}
        return [[k for k in asked if k not in gone]]

    pb = seen[-1]
    assert not pb.absolute and pb.free_intrinsics == refined([4, 5, 6, 7])  # OPENCV: fx, fy (and cx, cy) held
    assert rep["intrinsics"]["held"]["focal"] == []  # the reason is that nothing places the block
    if rep["intrinsics"]["checked"]:
        assert rep["intrinsics"]["held"]["radial"] == [0] and pb.free_intrinsics == [[6, 7]]
    far = int(np.argmax(np.linalg.norm(pb.centres - pb.centres[0], axis=1)))
    assert pb.fixed_images == {0, far}
    assert "reverted" not in rep and "camera_offsets" not in rep  # nothing for the safety net to judge

    monkeypatch.setattr(bundle, "adjust", lambda pb, **kwargs: seen.append(pb) or _unchanged(pb))
    ch.optimize_cameras(engine="ppg", gnss="plain", fit_principal_point=True, solver=solver)
    rep = ch.meta["sfm"]["optimize"]
    assert rep["gnss"]["mode"] == "plain" and rep["gnss_positions"] == 0  # asked for, with no position to use
    assert rep["focal_held"] == sfm.FOCAL_HELD_NO_REFERENCES
    assert seen[-1].free_intrinsics == refined([2, 3, 4, 5, 6, 7]) and tuple(ch.sensors[0].params[:2]) == focal


def test_the_report_names_the_rows_of_the_optimisation(tmp_path, monkeypatch):
    """The PDF and the tables print the optimisation's parameters with their names in both languages - the focal
    length held, an optimisation undone - and, for one undone, the alignment kept rather than the run undone."""
    from pyarchinit_photogrammetry.io import report_content as rc

    def rows(ch, language):
        w = rc.Words(language)
        return [(label, value) for step, label, value in rc.parameter_rows(ch, w) if step == w("step_optimize")]

    doc, ch = _rtk_block(tmp_path)
    ch.optimize_cameras()
    english = rows(ch, "en")
    assert ("Focal length of the alignment held", f"yes ({sfm.FOCAL_HELD_BY_POSITIONS})") in english
    assert ("Undone by the safety net", "no") in english
    assert all(label in {t[1] for t in rc.TEXT.values()} for label, _value in english), english  # no raw key
    italian = rows(ch, "it")
    assert ("Focale dell'allineamento tenuta", f"si ({sfm.FOCAL_HELD_BY_POSITIONS})") in italian
    assert ("Annullata dalla rete di sicurezza", "no") in italian
    # a report written when the row was yes or no alone, and one of a block whose focal length was refined
    ch.meta["sfm"]["optimize"]["focal_held"] = True
    assert ("Focal length of the alignment held", "yes") in rows(ch, "en")
    ch.meta["sfm"]["optimize"]["focal_held"] = None
    assert ("Focal length of the alignment held", "no") in rows(ch, "en")
    assert ("Focale dell'allineamento tenuta", "no") in rows(ch, "it")

    kept = _mean_reprojection_error(ch)
    monkeypatch.setattr(sfm, "_adjust", lambda rec, *args, **kwargs: _dome(rec))
    ch.optimize_cameras(gnss="off")
    english = rows(ch, "en")
    assert [label for label, _value in english] == ["Reprojection error (px)", "Undone by the safety net"]
    assert english[1][1] == "yes" and float(english[0][1]) == pytest.approx(kept, abs=1e-3)


def _world_centres(ch) -> np.ndarray:
    """The camera centres in the CRS of the chunk, in the order of the cameras."""
    return np.array([ch.to_world(c.center) for c in ch.cameras], float)


def _drift(rec, scale: float = 7.0) -> None:
    """What a free adjustment can do to the gauge of a block (Khutm, 2026-11-19: 7 times): the whole block scaled,
    turned and moved in its internal frame, its shape kept."""
    turn = pycolmap.Rotation3d(np.array([0.0, 0.0, np.sin(0.15), np.cos(0.15)]))  # x, y, z, w: 17 degrees
    rec.transform(pycolmap.Sim3d(scale, turn, np.array([3.0, -2.0, 1.5])))


def _tiny(rec) -> None:
    """A drift far below anything that matters: a scale of 1 + 1e-8."""
    rec.transform(pycolmap.Sim3d(1.0 + 1e-8, pycolmap.Rotation3d(np.array([0.0, 0.0, 0.0, 1.0])), np.zeros(3)))


def test_a_negligible_drift_is_not_followed(tmp_path, monkeypatch):
    """A frame that moved by numerical noise (a scale of 1 + 1e-8) is not followed: the transform and every stamp
    stay as they were."""
    doc, ch = _rtk_block(tmp_path, accuracy=(5.0, 5.0, 10.0), status=None)
    transform = ch.transform.copy()
    monkeypatch.setattr(sfm, "_adjust", lambda rec, *args, **kwargs: _tiny(rec))
    ch.optimize_cameras()
    assert ch.meta["sfm"]["optimize"]["internal_frame"]["followed"] is False
    assert np.array_equal(ch.transform, transform)


def test_products_after_a_followed_frame(tmp_path, monkeypatch, caplog):
    """When the georeference follows the frame, the products in the coordinate system did not move: those that were
    current are stamped with the new transform (current still), one already stale stays stale; the products in the
    internal frame (dense cloud, model) are no longer in it: marked, said in the log, the mark gone once rebuilt."""
    import logging

    from pyarchinit_photogrammetry.core import stamps

    doc, ch = _rtk_block(tmp_path, accuracy=(5.0, 5.0, 10.0), status=None)
    old = ch.transform.copy()
    for name in ("dem", "orthomosaic", "point_cloud", "model"):
        ch.products[name] = f"{name}.dat"
    stamps.stamp(ch, "dem")
    ch.meta["built_in"]["orthomosaic"] = old.tolist()
    ch.meta["built_in"]["orthomosaic"][0][3] += 5.0  # built in another transform: stale
    ch.meta["relief"] = {"hillshade": stamps.stamp_entry(ch, {"file": "relief.tif"})}
    monkeypatch.setattr(sfm, "_adjust", lambda rec, *args, **kwargs: _drift(rec))
    with caplog.at_level(logging.WARNING):
        ch.optimize_cameras()
    assert not np.allclose(ch.transform, old)
    stale = {x["product"] for x in stamps.stale_products(ch)}
    assert "dem" not in stale and "hillshade" not in stale and "orthomosaic" in stale
    assert np.allclose(ch.meta["built_in"]["dem"], ch.transform)
    assert sorted(ch.meta["frame_moved"]["products"]) == ["model", "point_cloud"]
    assert ch.meta["sfm"]["optimize"]["internal_frame"]["stale_products"] == ["point_cloud", "model"]
    assert any("dense cloud" in r.getMessage() or "point_cloud" in r.getMessage() for r in caplog.records)
    ch._set_product("point_cloud", ch.data_dir / "point_cloud.ply")  # an edit in place (cleaned): still stale
    assert sorted(ch.meta["frame_moved"]["products"]) == ["model", "point_cloud"]
    ch._rebuilt("point_cloud")  # built again from the alignment of now
    assert ch.meta["frame_moved"]["products"] == ["model"]
    ch._rebuilt("model")
    assert "frame_moved" not in ch.meta


def test_the_mark_of_a_moved_frame_follows_the_products(tmp_path, monkeypatch):
    """The mark of a product left in an old internal frame stays across edits in place, goes with a product taken
    away, and goes when the builders make the product again from the alignment of now - the model built from a dense
    cloud still marked stays marked, as does the texture of a marked model."""
    from pyarchinit_photogrammetry.engine import meshing, texturing

    doc, ch = _rtk_block(tmp_path)
    for name in ("point_cloud", "model", "model_textured"):
        ch.products[name] = f"{name}.dat"
    ch.meta["frame_moved"] = {"products": ["point_cloud", "model", "model_textured"]}
    ch._drop_product("model_textured")
    assert "model_textured" not in ch.products and ch.meta["frame_moved"]["products"] == ["point_cloud", "model"]
    assert meshing._rebuilt_model(ch, "point_cloud") is False  # from a cloud still in the old frame
    assert ch.meta["frame_moved"]["products"] == ["point_cloud", "model"]
    assert meshing._rebuilt_model(ch, "tie_points") is True
    assert ch.meta["frame_moved"]["products"] == ["point_cloud"]
    ch.meta["frame_moved"]["products"] += ["model", "model_textured"]
    assert texturing._rebuilt_texture(ch) is False  # on a model still in the old frame
    ch._rebuilt("model")
    assert texturing._rebuilt_texture(ch) is True and ch.meta["frame_moved"]["products"] == ["point_cloud"]


def test_an_undone_bend_after_a_followed_frame_puts_the_drawings_back(tmp_path, monkeypatch):
    """A free adjustment that bends the block (the safety net undoes it) after the georeference followed its frame:
    the free drawings come back with their basis of before, where they were."""
    from pyarchinit_photogrammetry.core import free_drawings

    doc, ch = _rtk_block(tmp_path)
    free_drawings.add(ch, "line", [[500000.0, 4500000.0, 60.0], [500010.0, 4500000.0, 60.0]])
    drawings = json_copy(ch.meta["drawings"])
    monkeypatch.setattr(sfm, "_adjust", lambda rec, *args, **kwargs: (_drift(rec, 1.5), _dome(rec)))
    ch.optimize_cameras(gnss="off")
    rep = ch.meta["sfm"]["optimize"]
    assert rep["reverted"] is True and rep["undone"]["internal_frame"]["followed"] is True
    assert ch.meta["drawings"] == drawings


def json_copy(value):
    import json

    return json.loads(json.dumps(value))


def test_a_drifting_free_adjustment_leaves_the_cameras_in_place(tmp_path, monkeypatch):
    """An optimisation without fixed points on photos with GPS of the drone (5 m: nothing holds the block) whose
    adjustment scales and moves the whole block in its internal frame (Khutm: 7 times) keeps the georeference: the
    chunk transform follows the new internal frame, the cameras stay where they were in the CRS and the report says
    by how much the frame changed (without it the photos were out of place until ``update_transform``)."""
    doc, ch = _rtk_block(tmp_path, accuracy=(5.0, 5.0, 10.0), status=None)
    before = _world_centres(ch)
    monkeypatch.setattr(sfm, "_adjust", lambda rec, *args, **kwargs: _drift(rec))
    ch.optimize_cameras()
    assert np.abs(_world_centres(ch) - before).max() < 1e-6
    frame = ch.meta["sfm"]["optimize"]["internal_frame"]
    assert frame["scale"] == pytest.approx(7.0, rel=1e-6) and frame["followed"] is True


@pytest.mark.parametrize("solver", SOLVERS)
def test_our_free_adjustment_keeps_the_georeference(tmp_path, monkeypatch, solver):
    """The same through our own adjustment (scipy and the native solver): the block scaled 7 times in its internal
    frame by the adjustment, the cameras in the CRS where the same adjustment without the drift puts them (within a
    millimetre) and within a few centimetres of where they were (the shape the adjustment refined)."""
    from pyarchinit_photogrammetry.engine import bundle

    _doc, plain = _rtk_block(tmp_path / "plain", accuracy=(5.0, 5.0, 10.0), status=None)
    before = _world_centres(plain)
    plain.optimize_cameras(engine="ppg", solver=solver)
    expected = _world_centres(plain)
    assert np.abs(expected - before).max() < 0.05

    _doc, ch = _rtk_block(tmp_path / "drift", accuracy=(5.0, 5.0, 10.0), status=None)
    real = bundle.write_back

    def drifted(chunk, rec, ids, res):
        real(chunk, rec, ids, res)
        _drift(rec)

    monkeypatch.setattr(bundle, "write_back", drifted)
    ch.optimize_cameras(engine="ppg", solver=solver)
    assert np.abs(_world_centres(ch) - expected).max() < 1e-3
    assert ch.meta["sfm"]["optimize"]["internal_frame"]["scale"] == pytest.approx(7.0, rel=1e-3)


def test_colmaps_free_adjustment_keeps_the_cameras_in_the_crs(tmp_path):
    """COLMAP's real free adjustment of the synthetic block moves it in its internal frame (its own gauge: cameras up
    to 45 cm from where they were); the georeference follows, the cameras in the CRS within centimetres (the shape
    the adjustment refined: the free adjustment lets a flat block curve a little). A chunk with RTK fixes holding the
    block keeps its transform as it was."""
    doc, ch = _rtk_block(tmp_path / "gps", accuracy=(5.0, 5.0, 10.0), status=None)
    before = _world_centres(ch)
    ch.optimize_cameras()
    assert np.abs(_world_centres(ch) - before).max() < 0.1
    frame = ch.meta["sfm"]["optimize"]["internal_frame"]
    assert frame["followed"] is True and frame["residual_m"] < 0.05 and frame["shift"] > frame["residual_m"]

    doc, ch = _rtk_block(tmp_path / "rtk")
    transform = ch.transform.copy()
    ch.optimize_cameras()
    assert "internal_frame" not in ch.meta["sfm"]["optimize"] and np.array_equal(ch.transform, transform)


def _observations(ch) -> int:
    rec = sfm.load_reconstruction(ch)
    return sum(p.track.length() for p in rec.points3D.values())


def test_a_duplicate_carries_the_tie_points_and_their_observations(tmp_path):
    """A duplicate of a chunk carries its sparse model whole - the tie points with the observations of the photos -
    so that an optimisation of the copy adjusts what the original would (Khutm, 2026-11-19: the copy was written from
    the poses, the observations projected exactly, and its optimisation stopped at 1 iteration with 0.000 px). With
    some of the photos the copy keeps their observations, the points still seen by two of them."""
    doc, ch = _rtk_block(tmp_path)
    dup = doc.duplicate_chunk(ch)
    assert _observations(dup) == _observations(ch)
    assert _mean_reprojection_error(dup) == pytest.approx(_mean_reprojection_error(ch), rel=1e-9)
    assert _mean_reprojection_error(dup) > 0.3  # half a pixel of noise: not projections written exactly
    assert dup.optimize_cameras(gnss="off") == pytest.approx(ch.optimize_cameras(gnss="off"), rel=1e-6)

    doc, ch = _rtk_block(tmp_path / "subset")
    some = ch.cameras[:16]  # the first two strips
    part = doc.duplicate_chunk(ch, some)
    rec = sfm.load_reconstruction(part)
    names = {ch.meta["sfm"]["names"][str(c.key)] for c in some}
    assert {im.name for im in rec.images.values() if im.has_pose} == names
    assert all(p.track.length() >= 2 for p in rec.points3D.values())
    assert all(rec.images[el.image_id].name in names for p in rec.points3D.values() for el in p.track.elements)
    assert _mean_reprojection_error(part) > 0.3
    assert part.optimize_cameras(gnss="off") > 0.3


def test_the_engine_of_the_optimisation_is_auto_by_default(tmp_path, monkeypatch):
    """``engine="auto"`` is the default of the optimisation, as of the other steps of the program: the formulation
    the program chooses (:data:`sfm.OPTIMIZE_AUTO_ENGINE`; the native solver is the default of ``"ppg"`` since its
    gate), recorded in the report with the one asked for; the options of our own adjustment are refused under
    ``auto`` while it is COLMAP's, as under ``colmap``; a word that is not an engine is refused."""
    import inspect

    from pyarchinit_photogrammetry.core.chunk import Chunk

    assert inspect.signature(Chunk.optimize_cameras).parameters["engine"].default == "auto"
    assert inspect.signature(sfm.optimize_cameras).parameters["engine"].default == "auto"
    assert sfm.resolve_optimize_engine("auto") == sfm.OPTIMIZE_AUTO_ENGINE
    assert sfm.resolve_optimize_engine("ppg") == "ppg" and sfm.resolve_optimize_engine("colmap") == "colmap"
    with pytest.raises(ValueError, match="auto, colmap or ppg"):
        sfm.resolve_optimize_engine("native")
    doc, ch = _rtk_block(tmp_path)
    ch.optimize_cameras()
    assert ch.meta["sfm"]["optimize"]["engine_choice"] == {"requested": "auto", "used": sfm.OPTIMIZE_AUTO_ENGINE}
    ch.optimize_cameras(engine="ppg")
    assert ch.meta["sfm"]["optimize"]["engine_choice"] == {"requested": "ppg", "used": "ppg"}
    if sfm.OPTIMIZE_AUTO_ENGINE == "colmap":
        with pytest.raises(ValueError, match="engine='ppg'"):
            ch.optimize_cameras(gnss="plain")

    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    seen = []
    def optimise(self, **kwargs):
        seen.append(kwargs)
        self.meta.setdefault("sfm", {})["optimize"] = {"reprojection_error": 0.5}
        return 0.5

    monkeypatch.setattr(Chunk, "optimize_cameras", optimise)
    result = CliRunner().invoke(app, ["optimize", str(doc.path)])
    assert result.exit_code == 0, result.output
    assert seen[-1]["engine"] == "auto"
