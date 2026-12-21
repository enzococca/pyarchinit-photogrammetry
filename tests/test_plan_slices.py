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


def test_the_rings_of_a_rough_surface_are_closed():
    """The cut of a rough sphere far from the origin: two triangles that share an edge give the same point to within
    the rounding, never a gap; the length is that of the segments."""
    import trimesh

    ball = trimesh.creation.icosphere(6, radius=3)
    rng = np.random.default_rng(1)
    turn = np.array([[.36, -.48, .8], [.8, .6, 0], [-.48, .64, .6]]) * 2.5  # world = internal turned and scaled
    v = (ball.vertices + rng.normal(0, 0.004, ball.vertices.shape)) @ np.linalg.inv(turn).T @ turn.T + BASE
    mesh = trimesh.Trimesh(v, ball.faces, process=False)
    for z in np.arange(98.0, 102.0, 0.0131):
        segs = trimesh.intersections.mesh_plane(mesh, [0, 0, 1.0], [0, 0, z])[..., :2]
        lines = sections._join_segments(segs, np.ptp(segs[..., 0]) * 1e-7)
        assert all(len(x) > 3 and np.allclose(x[0], x[-1], atol=1e-6) for x in lines), z  # closed: no gap
        length = sum(np.linalg.norm(np.diff(x, axis=0), axis=1).sum() for x in lines)
        assert length == pytest.approx(np.linalg.norm(segs[:, 1] - segs[:, 0], axis=1).sum(), abs=1e-6)


def test_lines_apart_stay_apart():
    """Two open lines a millimetre from each other are not joined; crossing points keep every segment."""
    a = np.array([[[0, 0], [1, 0]], [[1, 0], [2, 0]], [[2.001, 0], [3, 0]]], float)
    assert sorted(len(x) for x in sections._join_segments(a, 1e-7)) == [2, 3]
    cross = np.array([[[0, 0], [1, 1]], [[1, 1], [2, 2]], [[0, 2], [1, 1]], [[1, 1], [2, 0]]], float)
    lines = sections._join_segments(cross, 1e-7)
    assert sum(np.linalg.norm(np.diff(x, axis=0), axis=1).sum() for x in lines) == pytest.approx(4 * 2 ** 0.5)
    assert sections._join_segments(np.empty((0, 2, 2)), 1e-7) == []


def test_file_names_never_collide():
    heights = sections.slice_heights(0.0035, 0.0065, 0.001)
    names = [sections.plan_slice_path("x", z).name for z in heights]
    assert names == ["pianta_0.0035.dxf", "pianta_0.0045.dxf", "pianta_0.0055.dxf", "pianta_0.0065.dxf"]
    zero = [z for z in sections.slice_heights(-0.3, 0.3, 0.1) if abs(z) < 1e-9]
    assert len(zero) == 1 and sections.plan_slice_path("x", zero[0]).name == "pianta_0.000.dxf"
    assert sections.plan_slice_path("x", -0.0).name == "pianta_0.000.dxf"
    assert sections.plan_slice_path("x", 102.5).name == "pianta_102.500.dxf"


def test_a_series_again_on_a_lower_model(tmp_path):
    """The drawings of the series are replaced only when asked; the one of a height that no longer cuts goes, the
    files that are not of this series stay."""
    _doc, ch = make_project(tmp_path)
    out = tmp_path / "out"
    sections.export_plan_slices(ch, out, 104.0, 105.5, 0.5)
    (out / "pianta_103.000.dxf").write_text("another series")
    (out / "note.txt").write_text("mine")
    from pyarchinit_photogrammetry.io.mesh_ply import write_mesh_ply

    v, f = tower()
    v[:, 2] *= 0.8  # the top at 104.8 now
    write_mesh_ply(ch.product_path("model"), ch.to_internal(v + BASE), f, double=True)
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    with pytest.raises(FileExistsError, match="pianta_104.000.dxf"):
        sections.export_plan_slices(ch, out, 104.0, 105.5, 0.5)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before
    got = sections.export_plan_slices(ch, out, 104.0, 105.5, 0.5, overwrite=True)
    assert got["empty"] == [105.0, 105.5]
    assert [p.name for p in got["removed"]] == ["pianta_105.000.dxf", "pianta_105.500.dxf"]
    assert sorted(p.name for p in out.iterdir()) == ["note.txt", "pianta_103.000.dxf", "pianta_104.000.dxf",
                                                     "pianta_104.500.dxf"]
    assert (out / "pianta_103.000.dxf").read_text() == "another series"


def test_only_the_files_of_this_chunk_are_replaced(tmp_path):
    """With consent too: the slices of another chunk, a drawing made by hand with such a name and a file that cannot be
    read are never written over nor deleted; they are named and nothing is written."""
    import ezdxf

    doc, ch = make_project(tmp_path)
    other = doc.add_chunk("Altra torre")
    other.crs, other.transform = ch.crs, np.array(ch.transform)
    v, f = tower()
    from pyarchinit_photogrammetry.io.mesh_ply import write_mesh_ply

    other._set_product("model", write_mesh_ply(other.data_dir / "model.ply", other.to_internal(v + BASE), f,
                                               double=True))
    out = tmp_path / "out"
    path = out / "pianta_104.500.dxf"

    def refused(start=104.0, end=107.0):  # 104.5 cuts, 106.5 does not
        before = {p.name: p.read_bytes() for p in out.iterdir()}
        for overwrite in (False, True):
            with pytest.raises(FileExistsError, match=path.name):
                sections.export_plan_slices(ch, out, start, end, 0.5, overwrite=overwrite)
        assert {p.name: p.read_bytes() for p in out.iterdir()} == before

    sections.export_plan_slices(other, out, 104.5, 104.5, 0.5)
    refused()
    hand = ezdxf.new("R2010")
    hand.modelspace().add_line((0, 0), (1, 1))
    for path in (path, out / "pianta_106.500.dxf"):
        for p in out.iterdir():
            p.unlink()
        hand.saveas(path)
        refused()
        path.write_bytes(b"\x00\xff not a drawing")
        refused()
    path.unlink()
    got = sections.export_plan_slices(ch, out, 104.0, 107.0, 0.5)
    first = got["files"][0][1]
    text = first.read_text()
    assert str(tmp_path) not in text and "Torre" not in text  # the mark says nothing of the project
    assert ezdxf.readfile(first).audit().has_errors is False
    first.write_text(text[:len(text) // 2])  # cut short: with the mark, but not a drawing any more
    path = first
    refused()


def test_command_line(tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc, _ch = make_project(tmp_path)
    run = CliRunner().invoke
    r = run(app, ["plan-slices", str(doc.path), str(tmp_path / "o"), "--start", "105", "--end", "107", "--step", "0.5"])
    assert r.exit_code == 0, r.output
    assert "2 DXF" in r.output and "nothing to cut at 106.000, 106.500, 107.000" in " ".join(r.output.split())
    again = ["plan-slices", str(doc.path), str(tmp_path / "o"), "--start", "105", "--end", "107", "--step", "0.5"]
    old = (tmp_path / "o" / "pianta_106.000.dxf")
    old.write_bytes((tmp_path / "o" / "pianta_105.500.dxf").read_bytes())  # this chunk's, of an earlier model
    r = run(app, again)
    assert r.exit_code != 0 and "--overwrite" in r.output and old.exists()
    r = run(app, [*again, "--overwrite"])
    assert r.exit_code == 0 and "2 DXF" in r.output and "removed" in r.output and not old.exists()
    old.write_text("by hand")
    r = run(app, [*again, "--overwrite"])
    assert r.exit_code != 0 and "pianta_106.000.dxf" in r.output and "Traceback" not in r.output
    assert old.read_text() == "by hand"
    old.unlink()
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
        stale, other = out / "pianta_106.000.dxf", out / "pianta_99.000.dxf"
        stale.write_bytes((out / "pianta_105.500.dxf").read_bytes())  # a height that does not cut now
        other.write_text("another series")
        monkeypatch.setattr(mw, "choice", lambda *a, **k: asked.append(a) or 0)
        go()
        assert not stale.exists() and other.exists() and "pianta_106.000.dxf" in asked[-1][3]
        assert "pianta_106.000.dxf" in said[-1] and "1 " in said[-1].split("altre quote")[0][-60:]
        said.pop()
        stale.write_text("by hand")  # not of this chunk: nothing asked, nothing written, the file named
        n = len(asked)
        go()
        assert len(asked) == n and len(said) == 1 and "pianta_106.000.dxf" in warned.pop()
        assert stale.read_text() == "by hand"
        stale.unlink()
        values["step"] = 0.0
        go()
        assert warned and len(said) == 1
        assert doc.path.read_bytes() == before
    finally:
        w.setWindowModified(False)
        w.close()
        app.processEvents()
