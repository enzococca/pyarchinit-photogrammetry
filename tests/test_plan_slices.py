"""Horizontal sections in series: known lengths and radii on a synthetic tower far from the origin, one DXF per height."""
from __future__ import annotations

import numpy as np
import pytest

from pyarchinit_photogrammetry.archaeo import sections

BASE = np.array([500000.0, 4000000.0, 100.0])
RADIUS, HEIGHT, SIDES, RINGS = 3.0, 6.0, 72, 7  # a ring of vertices every metre: slices on the vertices too


def tower():
    """An open tube of ``SIDES`` flat sides: the section at any height is the same closed polygon."""
    a = np.linspace(0, 2 * np.pi, SIDES, endpoint=False)
    z = np.linspace(0, HEIGHT, RINGS)
    v = np.concatenate([np.column_stack([RADIUS * np.cos(a), RADIUS * np.sin(a), np.full(SIDES, h)]) for h in z])
    f = []
    for i in range(RINGS - 1):
        for j in range(SIDES):
            p, q = i * SIDES + j, i * SIDES + (j + 1) % SIDES
            f += [[p, q, q + SIDES], [p, q + SIDES, p + SIDES]]
    return v, np.asarray(f)


def make_project(folder):
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.core.geometry import compose_similarity
    from pyarchinit_photogrammetry.io.mesh_ply import write_mesh_ply

    doc = ppg.Document()
    doc.save(folder / "torre.ppg")
    ch = doc.add_chunk("Torre")
    ch.crs = "EPSG:32633"
    turn = np.radians(30.0)
    rot = np.array([[np.cos(turn), -np.sin(turn), 0], [np.sin(turn), np.cos(turn), 0], [0, 0, 1.0]])
    ch.transform = compose_similarity(2.5, rot, BASE)  # scaled and turned: the slices are in world metres
    v, f = tower()
    ch._set_product("model", write_mesh_ply(ch.data_dir / "model.ply", ch.to_internal(v + BASE), f, double=True))
    doc.chunk = ch
    doc.save()
    return doc, ch


def test_heights():
    assert sections.slice_heights(100, 101, 0.25) == [100.0, 100.25, 100.5, 100.75, 101.0]
    assert sections.slice_heights(0, 0.3, 0.1) == [0.0, 0.1, 0.2, 0.3]  # the end is not lost to rounding
    assert sections.slice_heights(0, 1, 0.4) == [0.0, 0.4, 0.8]  # never past the end
    assert sections.slice_heights(1, 0, 0.5) == [1.0, 0.5, 0.0]  # downwards
    assert sections.slice_heights(2, 2, 0.5) == [2.0]
    for start, end, step in ((0, 1, 0), (0, 1, -1), (0, 1, 0.0001), (0, 1e6, 0.5), (float("nan"), 1, 1)):
        with pytest.raises(ValueError):
            sections.slice_heights(start, end, step)


def test_series_of_a_tower(tmp_path):
    import ezdxf

    doc, ch = make_project(tmp_path)
    before = doc.path.read_bytes()
    seen = []
    got = sections.export_plan_slices(ch, tmp_path / "out", 99.5, 107.5, 0.5, progress=lambda f, m: seen.append(f))
    heights = [h for h, _p in got["files"]]
    assert heights == [100.0 + 0.5 * i for i in range(12)]  # on the rings of vertices and between them
    assert got["empty"] == [99.5, 106.0, 106.5, 107.0, 107.5]  # the open rim at 106 is an edge, not a cut
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [f"pianta_{h:.3f}.dxf" for h in heights]
    true_length = SIDES * 2 * RADIUS * np.sin(np.pi / SIDES)
    for h, path in got["files"]:
        d = ezdxf.readfile(path)
        assert d.units == ezdxf.units.M
        lines = [np.array([tuple(p) for p in e.points()]) for e in d.modelspace().query("POLYLINE")]
        assert len(lines) == 1, h  # one ring, not pieces
        p = lines[0]
        assert np.linalg.norm(np.diff(p, axis=0), axis=1).sum() == pytest.approx(true_length, abs=1e-5)
        assert np.allclose(p[0], p[-1], atol=1e-5) and np.allclose(p[:, 2], h, atol=1e-6)
        r = np.linalg.norm(p[:, :2] - BASE[:2], axis=1)
        assert r.max() == pytest.approx(RADIUS, abs=1e-5) and r.min() >= RADIUS * np.cos(np.pi / SIDES) - 1e-5
    assert seen[-1] == 1.0
    assert doc.path.read_bytes() == before  # an export never saves the project


def test_command_line(tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc, _ch = make_project(tmp_path)
    run = CliRunner().invoke
    r = run(app, ["plan-slices", str(doc.path), str(tmp_path / "o"), "--start", "105", "--end", "107", "--step", "0.5"])
    assert r.exit_code == 0, r.output
    assert "2 DXF" in r.output and "nothing to cut at 106.000, 106.500, 107.000" in " ".join(r.output.split())
    r = run(app, ["plan-slices", str(doc.path), str(tmp_path / "n"), "--start", "200", "--end", "201", "--step", "1"])
    assert r.exit_code == 1 and not list((tmp_path / "n").glob("*.dxf"))
    r = run(app, ["plan-slices", str(doc.path), str(tmp_path / "n"), "--start", "0", "--end", "1", "--step", "0"])
    assert r.exit_code != 0 and "Traceback" not in r.output


def test_dialog(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.gui import main_window as mw

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    doc, _ch = make_project(tmp_path)
    before = doc.path.read_bytes()
    w = mw.MainWindow(ppg.Document.open(doc.path), autoconnect=False, check_updates=False)
    w.runner.show_dialog = False
    try:
        out, said, warned, asked = tmp_path / "piante", [], [], []
        values = {"start": 105.0, "end": 106.5, "step": 0.5, "folder": str(out)}
        fields = {}

        def ask(cls, parent, title, items, intro=""):
            fields.update({f.name: f.default for f in items})
            return dict(values)

        monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(ask))
        monkeypatch.setattr(w, "_info", lambda title, text, *a: said.append(text))
        monkeypatch.setattr(w, "_warn", lambda text, *a: warned.append(text))
        monkeypatch.setattr(mw, "choice", lambda *a, **k: asked.append(a) or None)

        def go():
            w.plan_slices()
            w.runner.wait()
            app.processEvents()

        go()
        assert sorted(p.name for p in out.iterdir()) == ["pianta_105.000.dxf", "pianta_105.500.dxf"]
        assert fields["start"] == pytest.approx(100, abs=0.01) and fields["end"] == pytest.approx(106, abs=0.01)
        assert "2" in said[-1] and "106,000" in said[-1] and "106,500" in said[-1] and not asked
        go()  # the same files again: asked first, and here refused
        assert len(asked) == 1 and len(said) == 1
        values["step"] = 0.0
        go()
        assert warned and len(said) == 1
        assert doc.path.read_bytes() == before
    finally:
        w.setWindowModified(False)
        w.close()
        app.processEvents()
