"""The script of *Export for Metashape* (integrations/import_to_metashape.py) run on a fake ``Metashape`` module,
finding Metashape Professional, running it (integrations/metashape_pro.py) and the ``--psx`` of the command.

``test_real_metashape_pro`` runs the real Metashape Professional when ``PPG_TEST_METASHAPE`` is set (to its program,
or to 1 for the usual places) and compares the project it saves with the chunk."""
from __future__ import annotations

import csv
import json
import os
import runpy
import stat
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_exchange import _chunk  # noqa: E402

FAKE = Path(__file__).parent / "fake_metashape"


@pytest.fixture
def fake_metashape(monkeypatch):
    """The fake ``Metashape`` module, imported afresh (its record empty)."""
    monkeypatch.syspath_prepend(str(FAKE))
    sys.modules.pop("Metashape", None)
    import Metashape

    Metashape.CALLS.clear()
    yield Metashape
    sys.modules.pop("Metashape", None)


def _export(tmp_path, **kw):
    from pyarchinit_photogrammetry.io.exchange import export_metashape

    ch = _chunk(tmp_path, **kw)
    out = tmp_path / "ms"
    r = export_metashape(ch, out, products=False)
    return ch, out, r


def _run_script(out: Path, *args) -> int:
    g = runpy.run_path(str(out / "import_to_metashape.py"), run_name="import_to_metashape")
    return g["main"](["--folder", str(out), *args])


def _calls(Metashape, name):
    return [c for c in Metashape.CALLS if c[0] == name]


def test_the_script_is_written_and_compiles(tmp_path):
    _, out, r = _export(tmp_path)
    assert "import_to_metashape.py" in r["files"] and "import_to_metashape.json" in r["files"]
    text = (out / "import_to_metashape.py").read_text(encoding="utf-8")
    compile(text, "import_to_metashape.py", "exec")
    assert "MetashapePro -r import_to_metashape.py" in (out / "README.txt").read_text(encoding="utf-8")
    setup = json.loads((out / "import_to_metashape.json").read_text(encoding="utf-8"))
    assert setup["crs"] == {"local": False, "epsg": 32633, "wkt1": None} and setup["pixel_shift"] == 0.0
    assert all(not os.path.isabs(p["path"]) for p in setup["photos"])  # no folder of this computer in the export


def test_the_script_builds_the_project_as_the_readme_says(tmp_path, fake_metashape):
    Metashape = fake_metashape
    ch, out, r = _export(tmp_path)
    assert _run_script(out) == 0
    result = json.loads((out / "import_to_metashape_result.json").read_text(encoding="utf-8"))
    assert result["ok"] and result["metashape"] == "2.1.3" and result["warnings"] == []
    assert Path(result["psx"]) == out / "Saggio.psx" and (out / "Saggio.psx").exists()
    # photos: the files of the chunk, in the order of list.txt, labelled as the CSVs name them
    (_, (paths,), kw), = _calls(Metashape, "addPhotos")
    assert [Path(p).resolve() for p in paths] == [Path(c.path).resolve() for c in ch.cameras]
    assert kw["load_reference"] is False
    doc = Metashape.app.saved
    chunk = doc.chunk
    assert chunk.label == "Saggio" and [c.label for c in chunk.cameras] == [c.label for c in ch.cameras]
    (_, (path,), kw), = _calls(Metashape, "importCameras")
    assert Path(path) == out / "cameras.out" and Path(kw["image_list"]) == out / "list.txt"
    assert kw["format"] is Metashape.CamerasFormatBundler and kw["load_image_list"] is True
    assert sum(c.transform is not None for c in chunk.cameras) == len(ch.aligned_cameras) == result["counts"]["aligned"]
    # one sensor per calibration XML, fixed, with its photos; the sensor Metashape made from the photos removed
    assert len(chunk.sensors) == 2
    for s, ppg_sensor in zip(chunk.sensors, ch.sensors.values()):
        assert s.label == ppg_sensor.label and (s.width, s.height) == (ppg_sensor.width, ppg_sensor.height)
        assert Path(s.user_calib.path).name == f"calibration_{ppg_sensor.label.replace(' ', '_')}.xml"
        assert s.calibration is s.user_calib and s.fixed_calibration is True
        assert {c.label for c in chunk.cameras if c.sensor is s} == \
            {c.label for c in ch.cameras if c.sensor_key == ppg_sensor.key}
    # reference
    assert chunk.crs.text == "EPSG::32633" and chunk.euler_angles is Metashape.EulerAnglesOPK
    with open(out / "reference_cameras.csv") as fh:
        rows = {r[0]: r for r in csv.reader(fh)}
    for cam in chunk.cameras:
        if cam.label in rows:
            assert cam.reference.location == [float(v) for v in rows[cam.label][1:4]]
            assert cam.reference.rotation == [float(v) for v in rows[cam.label][4:7]]
            assert cam.reference.location_accuracy == [float(v) for v in rows[cam.label][7:10]]
    by_label = {m.label: m for m in chunk.markers}
    assert set(by_label) == {m.label for m in ch.markers}
    for mk in ch.markers:
        m = by_label[mk.label]
        assert np.allclose(m.reference.location, mk.reference.location, atol=1e-6)
        assert m.reference.enabled is (not mk.checkpoint)
        # the pixels of the chunk as they are: both put the centre of the first pixel at (0.5, 0.5)
        seen = {c.label: (p.coord, p.pinned) for c, p in m.projections.items()}
        assert len(seen) == len(mk.projections)
        for key, pr in mk.projections.items():
            coord, pinned = seen[ch.camera(key).label]
            assert pinned and np.allclose(coord, [pr.x, pr.y], atol=1e-4)
    assert result["counts"]["check_points"] == 1 and result["counts"]["control_points"] == 4
    names = [c[0] for c in Metashape.CALLS]
    assert names.index("updateTransform") > names.index("importCameras")
    assert "optimizeCameras" not in names  # off unless asked
    assert names[-1] == "save"


def test_optimize_name_and_an_existing_project(tmp_path, fake_metashape):
    Metashape = fake_metashape
    _, out, _ = _export(tmp_path)
    (out / "rilievo.psx").write_text("the user's project")
    assert _run_script(out, "--save", "rilievo", "--optimize", "--free-calibration") == 0
    result = json.loads((out / "import_to_metashape_result.json").read_text(encoding="utf-8"))
    assert Path(result["psx"]).name == "rilievo_2.psx"
    assert (out / "rilievo.psx").read_text() == "the user's project"
    assert any("exists already" in w for w in result["warnings"])
    assert _calls(Metashape, "optimizeCameras")
    assert all(s.fixed_calibration is False for s in Metashape.app.saved.chunk.sensors)


@pytest.mark.parametrize("version", ["2.1.3", "1.8.5"])
def test_products_with_the_api_of_each_version(tmp_path, fake_metashape, monkeypatch, version):
    Metashape = fake_metashape
    monkeypatch.setattr(Metashape, "VERSION", version)
    if version.startswith("1."):  # 1.8: importPoints, no importPointCloud
        monkeypatch.delattr(Metashape.Chunk, "importPointCloud")
        monkeypatch.setattr(Metashape.Chunk, "importPoints",
                            lambda self, path, format=None, crs=None: Metashape._call("importPoints", path,
                                                                                      format=format, crs=crs),
                            raising=False)
    _, out, _ = _export(tmp_path)
    setup = json.loads((out / "import_to_metashape.json").read_text(encoding="utf-8"))
    for name in ("dense_cloud.laz", "model.obj", "dem.tif", "orthomosaic.tif"):
        (out / name).write_bytes(b"x")
    setup["products"] = [{"kind": "point_cloud", "file": "dense_cloud.laz"}, {"kind": "model", "file": "model.obj"},
                         {"kind": "dem", "file": "dem.tif"}, {"kind": "orthomosaic", "file": "orthomosaic.tif"},
                         {"kind": "dem", "file": "missing.tif"}]
    (out / "import_to_metashape.json").write_text(json.dumps(setup))
    assert _run_script(out) == 0
    result = json.loads((out / "import_to_metashape_result.json").read_text(encoding="utf-8"))
    assert result["products"] == ["dense_cloud.laz", "model.obj", "dem.tif", "orthomosaic.tif"]
    assert result["warnings"] == ["missing.tif not found: not imported"]
    cloud = _calls(Metashape, "importPoints" if version.startswith("1.") else "importPointCloud")
    assert cloud[0][2]["format"] is Metashape.PointCloudFormatLAZ
    rasters = _calls(Metashape, "importRaster")
    assert [c[2]["raster_type"] for c in rasters] == [Metashape.DataSource.ElevationData,
                                                      Metashape.DataSource.OrthomosaicData]
    assert _calls(Metashape, "importModel")[0][2]["format"] is Metashape.ModelFormatOBJ


def test_a_local_frame(tmp_path, fake_metashape):
    _, out, _ = _export(tmp_path, crs="LOCAL")
    assert _run_script(out) == 0
    assert fake_metashape.app.saved.chunk.crs.text.startswith('LOCAL_CS["Local Coordinates (m)"')


def test_missing_photos_stop_with_a_clear_error(tmp_path, fake_metashape):
    ch, out, _ = _export(tmp_path)
    Path(ch.cameras[2].path).unlink()
    assert _run_script(out) == 2
    result = json.loads((out / "import_to_metashape_result.json").read_text(encoding="utf-8"))
    assert result["ok"] is False and "photos not found" in result["error"] and "IMG_002.JPG" in result["error"]
    assert not _calls(fake_metashape, "save")


# ---------------------------------------------------------------- finding and running Metashape Professional
def _fake_app(root: Path) -> Path:
    exe = root / "MetashapePro.app" / "Contents" / "MacOS" / "MetashapePro"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\n")
    return exe


def test_find_metashape_pro(tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.integrations import metashape_pro as mp

    monkeypatch.delenv("PPG_METASHAPE", raising=False)
    monkeypatch.setattr(mp, "standard_locations", lambda platform=None, home=None: [])
    assert mp.find_metashape_pro() is None
    exe = _fake_app(tmp_path)
    assert mp.find_metashape_pro(tmp_path / "MetashapePro.app") == exe  # a bundle, as chosen in a dialog
    monkeypatch.setenv("PPG_METASHAPE", str(exe))
    assert mp.find_metashape_pro() == exe
    with pytest.raises(mp.MetashapeNotFound):  # a path given that is gone: an error, never another install
        mp.find_metashape_pro(tmp_path / "nothing")
    monkeypatch.delenv("PPG_METASHAPE")
    monkeypatch.setattr(mp, "standard_locations", lambda platform=None, home=None: [str(tmp_path / "x"), str(exe)])
    assert mp.find_metashape_pro() == exe


def test_standard_locations_are_the_professional_ones(tmp_path):
    import ntpath
    import posixpath

    from pyarchinit_photogrammetry.integrations.metashape_pro import standard_locations

    mac = standard_locations("darwin", str(tmp_path))
    assert mac[0] == "/Applications/MetashapePro.app/Contents/MacOS/MetashapePro"
    assert all("MetashapePro.app" in p for p in mac)
    win = standard_locations("win32", str(tmp_path))
    assert all(p.endswith(ntpath.join("Agisoft", "Metashape Pro", "metashape.exe")) for p in win)
    linux = standard_locations("linux", str(tmp_path))
    assert posixpath.join(str(tmp_path), "metashape-pro", "metashape.sh") in linux
    assert all("metashape-pro" in p or "pro" in p.lower() for p in linux)


def _fake_exe(tmp_path: Path) -> Path:
    """An executable that behaves as ``MetashapePro -r``, with the fake module."""
    exe = tmp_path / "bin" / "MetashapePro"
    exe.parent.mkdir()
    exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE / "run_fake.py"}" "$@"\n')
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return exe


needs_sh = pytest.mark.skipif(os.name == "nt", reason="the fake Metashape is a shell script")


@needs_sh
def test_run_in_metashape(tmp_path):
    from pyarchinit_photogrammetry.integrations.metashape_pro import run_in_metashape

    _, out, _ = _export(tmp_path)
    seen = []
    r = run_in_metashape(out, _fake_exe(tmp_path), optimize=True, save="prova",
                         progress=lambda f, m: seen.append((f, m)))
    assert r["ok"] and r["returncode"] == 0 and Path(r["psx"]).name == "prova.psx"
    assert "Optimize Cameras" in r["steps"] and r["counts"]["aligned"] == 8
    assert seen[-1] == (1.0, "Progetto Metashape salvato")


@needs_sh
def test_metashape_does_not_inherit_the_environment_of_this_program(tmp_path, monkeypatch):
    """Qt's offscreen platform (tests, headless runs) aborts Metashape; Python and library paths are this program's."""
    from pyarchinit_photogrammetry.integrations.metashape_pro import metashape_env, run_in_metashape

    for k in ("QT_QPA_PLATFORM", "PYTHONPATH", "PROJ_DATA", "QT_PLUGIN_PATH"):
        monkeypatch.setenv(k, "x")
    monkeypatch.setenv("FAKE_METASHAPE_ENV", str(tmp_path / "env.json"))
    _, out, _ = _export(tmp_path)
    run_in_metashape(out, _fake_exe(tmp_path))
    env = json.loads((tmp_path / "env.json").read_text())
    assert not {"QT_QPA_PLATFORM", "PYTHONPATH", "PROJ_DATA", "QT_PLUGIN_PATH"} & set(env)
    assert env["HOME"] == os.environ["HOME"]
    assert metashape_env({"LD_LIBRARY_PATH": "/frozen", "LD_LIBRARY_PATH_ORIG": "/usr/lib"})["LD_LIBRARY_PATH"] == \
        "/usr/lib"


@needs_sh
def test_run_in_metashape_reports_the_error_of_the_script(tmp_path):
    from pyarchinit_photogrammetry.integrations.metashape_pro import run_in_metashape

    ch, out, _ = _export(tmp_path)
    Path(ch.cameras[0].path).unlink()
    with pytest.raises(RuntimeError, match="photos not found"):
        run_in_metashape(out, _fake_exe(tmp_path))


@needs_sh
def test_run_in_metashape_is_cancellable(tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.core.progress import Cancelled, Progress
    from pyarchinit_photogrammetry.integrations.metashape_pro import run_in_metashape

    _, out, _ = _export(tmp_path)
    monkeypatch.setenv("FAKE_METASHAPE_SLEEP", "60")
    p = Progress()
    threading.Timer(0.5, p.cancel).start()
    t0 = time.monotonic()
    with pytest.raises(Cancelled):
        run_in_metashape(out, _fake_exe(tmp_path), progress=p)
    assert time.monotonic() - t0 < 15
    assert not (out / "import_to_metashape_result.json").exists()


@needs_sh
def test_command_export_metashape_psx(tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    ch = _chunk(tmp_path)
    ch.document.save()
    r = CliRunner().invoke(app, ["export-metashape", str(ch.document.path), str(tmp_path / "ms"), "--psx",
                                 "--optimize", "--metashape", str(_fake_exe(tmp_path))])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "ms" / "Saggio.psx").exists() and "Saggio.psx" in r.output


def test_command_psx_without_metashape_pro(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app
    from pyarchinit_photogrammetry.integrations import metashape_pro as mp

    monkeypatch.delenv("PPG_METASHAPE", raising=False)
    monkeypatch.setattr(mp, "standard_locations", lambda platform=None, home=None: [])
    ch = _chunk(tmp_path)
    ch.document.save()
    r = CliRunner().invoke(app, ["export-metashape", str(ch.document.path), str(tmp_path / "ms"), "--psx"])
    assert r.exit_code != 0 and "Metashape Professional not found" in r.output
    assert (tmp_path / "ms" / "import_to_metashape.py").exists()  # the folder is there, for the steps by hand


# ---------------------------------------------------------------- the real Metashape Professional
def _real_exe():
    from pyarchinit_photogrammetry.integrations.metashape_pro import find_metashape_pro

    given = os.environ.get("PPG_TEST_METASHAPE")
    if not given:
        return None
    return find_metashape_pro(None if given == "1" else given)


DUMP = '''
import json, sys
import Metashape
doc = Metashape.Document()
doc.open(sys.argv[1], read_only=True)
ch = doc.chunk
T, crs = ch.transform.matrix, ch.crs
world = lambda v: list(crs.project(T.mulp(v)))
d = {"cameras": {c.label: world(c.center) for c in ch.cameras if c.transform is not None},
     "markers": {m.label: {"ref": list(m.reference.location), "enabled": m.reference.enabled,
                           "est": world(m.position) if m.position is not None else None} for m in ch.markers},
     "sensors": [[s.label, s.fixed_calibration, s.calibration.f] for s in ch.sensors],
     "cloud": ch.point_cloud is not None, "model": ch.model is not None, "dem": ch.elevation is not None,
     "ortho": ch.orthomosaic is not None}
json.dump(d, open(sys.argv[2], "w"))
'''


@pytest.mark.metashape
def test_real_metashape_pro(tmp_path):
    """Metashape Professional builds the project of the processed trench; the project read back by Metashape
    against the chunk: camera centres within 1 cm, the markers where the chunk has them."""
    import subprocess

    exe = _real_exe()
    if exe is None:
        pytest.skip("PPG_TEST_METASHAPE not set (or Metashape Professional not found)")
    from pyarchinit_photogrammetry.demo import create_demo
    from pyarchinit_photogrammetry.integrations.metashape_pro import metashape_env, run_in_metashape
    from pyarchinit_photogrammetry.io.exchange import _world_pose, export_metashape
    import pyarchinit_photogrammetry as ppg

    data = create_demo(tmp_path / "demo", process=True, with_pyarchinit=False, with_pottery=False)
    doc = ppg.Document.open(data.project)
    ch = doc.chunk
    out = tmp_path / "ms"
    export_metashape(ch, out)
    r = run_in_metashape(out, exe, timeout=900)
    assert r["ok"] and r["counts"]["aligned"] == len(ch.aligned_cameras)
    assert set(r["products"]) >= {"model.obj", "dem.tif", "orthomosaic.tif"}
    script = tmp_path / "dump.py"
    script.write_text(DUMP)
    subprocess.run([str(exe), "-r", str(script), r["psx"], str(tmp_path / "dump.json")], check=True, timeout=600,
                   close_fds=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=metashape_env())
    d = json.loads((tmp_path / "dump.json").read_text())
    diffs = [np.linalg.norm(np.array(d["cameras"][c.label]) - _world_pose(ch, c)[0]) for c in ch.aligned_cameras]
    assert max(diffs) < 0.01
    for mk in ch.markers:
        m = d["markers"][mk.label]
        assert np.allclose(m["ref"], mk.reference.location[:3], atol=1e-6)
        if m["est"] is not None and mk.position is not None:
            assert np.linalg.norm(np.array(m["est"]) - ch.to_world(np.asarray(mk.position)[None])[0]) < 0.003
    assert d["cloud"] and d["model"] and d["dem"] and d["ortho"]
    assert all(fixed for _, fixed, _ in d["sensors"])


# ---------------------------------------------------------------- review fixes
def test_from_tools_run_script_an_error_never_closes_metashape(tmp_path, fake_metashape, monkeypatch):
    """Without --exit-code (Tools > Run Script in an open Metashape) the script returns; only the program's launch
    (-r, with --exit-code) ends Metashape with the code."""
    ch, out, _ = _export(tmp_path)
    Path(ch.cameras[1].path).unlink()
    exits = []
    monkeypatch.setattr(os, "_exit", lambda code: exits.append(code))
    script = str(out / "import_to_metashape.py")
    monkeypatch.setattr(sys, "argv", [script, "--folder", str(out)])
    runpy.run_path(script, run_name="__main__")
    assert exits == []
    monkeypatch.setattr(sys, "argv", [script, "--folder", str(out), "--exit-code"])
    runpy.run_path(script, run_name="__main__")
    assert exits == [2]


def test_the_program_asks_for_the_exit_code():
    from pyarchinit_photogrammetry.integrations.metashape_pro import metashape_command

    assert "--exit-code" in metashape_command("/x/MetashapePro", "/f")


def test_a_failed_run_leaves_no_half_project(tmp_path, fake_metashape, monkeypatch):
    _, out, _ = _export(tmp_path)
    monkeypatch.setenv("FAKE_METASHAPE_FAIL_IMPORT", "1")
    assert _run_script(out) == 2
    result = json.loads((out / "import_to_metashape_result.json").read_text(encoding="utf-8"))
    assert not result["ok"] and "Can't import cameras" in result["error"] and result["psx"] is None
    assert not (out / "Saggio.psx").exists() and not (out / "Saggio.files").exists()
    monkeypatch.delenv("FAKE_METASHAPE_FAIL_IMPORT")
    assert _run_script(out) == 0
    result = json.loads((out / "import_to_metashape_result.json").read_text(encoding="utf-8"))
    assert Path(result["psx"]).name == "Saggio.psx" and result["warnings"] == []


@needs_sh
def test_a_cancelled_run_leaves_no_half_project(tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.core.progress import Cancelled, Progress
    from pyarchinit_photogrammetry.integrations.metashape_pro import run_in_metashape

    _, out, _ = _export(tmp_path)
    (out / "rilievo.psx").write_text("the user's project")
    monkeypatch.setenv("FAKE_METASHAPE_PAUSE_IMPORT", "60")
    p = Progress()

    def cancel_once_saved():
        end = time.monotonic() + 20
        while not (out / "Saggio.psx").exists() and time.monotonic() < end:
            time.sleep(0.05)
        p.cancel()

    threading.Thread(target=cancel_once_saved).start()
    with pytest.raises(Cancelled):
        run_in_metashape(out, _fake_exe(tmp_path), progress=p)
    assert not (out / "Saggio.psx").exists() and not (out / "Saggio.files").exists()
    assert (out / "rilievo.psx").read_text() == "the user's project"


@needs_sh
def test_a_timeout_stops_metashape_and_cleans_up(tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.integrations.metashape_pro import run_in_metashape

    _, out, _ = _export(tmp_path)
    monkeypatch.setenv("FAKE_METASHAPE_PAUSE_IMPORT", "60")
    t0 = time.monotonic()
    with pytest.raises(TimeoutError):
        run_in_metashape(out, _fake_exe(tmp_path), timeout=3)
    assert time.monotonic() - t0 < 20
    assert not (out / "Saggio.psx").exists()


@needs_sh
def test_any_error_while_waiting_stops_metashape(tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.integrations import metashape_pro as mp

    _, out, _ = _export(tmp_path)
    monkeypatch.setenv("FAKE_METASHAPE_SLEEP", "60")
    stopped = []
    real_stop = mp._stop
    monkeypatch.setattr(mp, "_stop", lambda proc: (stopped.append(proc.pid), real_stop(proc)))
    calls = []

    def progress(f, m):
        calls.append(m)
        if len(calls) > 1:
            raise ValueError("the window went away")

    monkeypatch.setattr(mp.time, "sleep", lambda s: None)
    with pytest.raises(ValueError):
        mp.run_in_metashape(out, _fake_exe(tmp_path), progress=progress)
    assert len(stopped) == 1


def test_a_wrong_path_given_is_an_error(tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.integrations import metashape_pro as mp

    exe = _fake_app(tmp_path)
    monkeypatch.setattr(mp, "standard_locations", lambda platform=None, home=None: [str(exe)])
    monkeypatch.delenv("PPG_METASHAPE", raising=False)
    with pytest.raises(FileNotFoundError, match="nothing"):
        mp.find_metashape_pro(tmp_path / "nothing")
    monkeypatch.setenv("PPG_METASHAPE", str(tmp_path / "gone"))
    with pytest.raises(FileNotFoundError, match="PPG_METASHAPE"):
        mp.find_metashape_pro()
    assert mp.executable_at(tmp_path / "MetashapePro.app") == exe and mp.executable_at(tmp_path / "x") is None


def test_command_open_or_optimize_need_psx(tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    ch = _chunk(tmp_path)
    ch.document.save()
    for flag in ("--open", "--optimize"):
        r = CliRunner().invoke(app, ["export-metashape", str(ch.document.path), str(tmp_path / "ms"), flag])
        assert r.exit_code != 0 and "--psx" in r.output
    assert not (tmp_path / "ms").exists()


def test_command_wrong_metashape_path(tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    ch = _chunk(tmp_path)
    ch.document.save()
    r = CliRunner().invoke(app, ["export-metashape", str(ch.document.path), str(tmp_path / "ms"), "--psx",
                                 "--metashape", str(tmp_path / "nothing")])
    assert r.exit_code != 0 and "nothing" in r.output and "Traceback" not in r.output


@needs_sh
def test_metashape_ending_by_itself_leaves_no_half_project(tmp_path, monkeypatch):
    """Metashape crashes (or quits) after the first save: the result still says running, the project goes."""
    from pyarchinit_photogrammetry.integrations.metashape_pro import run_in_metashape

    _, out, _ = _export(tmp_path)
    monkeypatch.setenv("FAKE_METASHAPE_CRASH_IMPORT", "1")
    with pytest.raises(RuntimeError, match="code 3"):
        run_in_metashape(out, _fake_exe(tmp_path))
    assert not (out / "Saggio.psx").exists() and not (out / "Saggio.files").exists()
    assert json.loads((out / "import_to_metashape_result.json").read_text())["state"] == "stopped"
