"""The files of the proxies: a solid the saved project or *Modifica > Annulla* may still want is never written over nor
removed; the program's own files that nothing names any more go away when the session ends."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from shapely.geometry import box
from test_proxy_areas import X0, Y0, _build, _reopened, _renumber, _settle, _unit, _width


@pytest.fixture
def one(trench, monkeypatch):
    """US 1 with its proxy (0.5 m) and US 2 (1 m), saved: ``(w, app, build)``."""
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("2", "1", 2.0, 1.0))
    _build(w, app, mw, monkeypatch)
    w.save_document()
    return w, app, lambda **kw: _build(w, app, mw, monkeypatch, **kw)


def _files(w):
    return sorted(p.name for p in (w.doc.chunks[0].data_dir / "proxies").iterdir())


def _end(w, app):
    """The window closed, what is not saved lost."""
    w.setWindowModified(False)
    w.close()
    app.processEvents()


def _wider(w, app, width=1.5):
    u = w.units[0]
    u.geometry = box(X0 + 0.5, Y0 + 1, X0 + 0.5 + width, Y0 + 2)
    w._unit_outline_changed(u, "US 1 modificata")
    _settle(w, app)


# ------------------------------------------------------------------------------------------------ deleted
def test_deleted_and_not_saved_the_saved_project_has_its_solid(one):
    w, app, _build = one
    w.delete_proxies([0])
    assert [e["us"] for e in w.chunk.meta["proxies"]] == ["2"] and w.isWindowModified()
    _end(w, app)
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}


def test_deleted_then_undone_the_proxy_is_back_with_its_solid(one):
    w, app, _build = one
    before = json.dumps(w.chunk.meta["proxies"])
    w.delete_proxies([0])
    w.save_document()
    assert _reopened(w) == {("2", "1"): 1.0}
    assert "US1" in w.history.undo_text()
    w.undo()
    assert json.dumps(w.chunk.meta["proxies"]) == before and w.isWindowModified()
    assert w.proxies_pane.table.rowCount() == 2
    w.save_document()
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}
    w.redo()
    assert [e["us"] for e in w.chunk.meta["proxies"]] == ["2"]
    w.undo()
    w.save_document()
    _end(w, app)
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}


def test_deleted_and_saved_its_file_goes_when_the_session_ends(one):
    w, app, _build = one
    mine = w.chunk.data_dir / "proxies" / "mio.ply"
    mine.write_bytes(b"ply")  # not a file of the program
    w.delete_proxies([0])
    w.save_document()
    assert _files(w) == ["US1.ply", "US2.ply", "mio.ply"]  # the undo may want it
    _end(w, app)
    assert _files(w) == ["US2.ply", "mio.ply"]


def test_the_project_left_for_another_is_tidied_too(one, tmp_path):
    import pyarchinit_photogrammetry as ppg

    w, _app, _build = one
    w.delete_proxies([0])
    w.save_document()
    left = w.chunk.data_dir / "proxies"
    other = ppg.Document()
    other.add_chunk("Altro")
    w.set_document(other)
    assert sorted(p.name for p in left.iterdir()) == ["US2.ply"]


def test_a_solid_made_in_blender_is_not_removed(one):
    w, app, _build = one
    e = w.chunk.meta["proxies"][0]
    e["base"] = "blender"  # written by the plugin in the file the proxy had
    path = w.chunk.data_dir / e["file"]
    path.write_bytes(path.read_bytes() + b"\n")
    w.delete_proxies([0])
    w.save_document()
    _end(w, app)
    assert _files(w) == ["US1.ply", "US2.ply"]


@pytest.mark.parametrize("why", ["another chunk", "written again", "unreadable project", "in memory"])
def test_a_file_in_doubt_is_not_removed(one, why):
    w, app, _build = one
    e = dict(w.chunk.meta["proxies"][0])
    w.delete_proxies([0])
    if why == "another chunk":
        w.doc.add_chunk("Altro").meta["proxies"] = [{**e, "file": "..\\chunk_0\\proxies\\US1.ply"}]
    w.save_document()
    path = w.doc.chunks[0].data_dir / "proxies" / "US1.ply"
    if why == "written again":
        path.write_bytes(path.read_bytes() + b"\n")
    elif why == "unreadable project":
        w.doc.path.write_text("{")
    elif why == "in memory":  # whoever has the document may still save it
        w.chunk.meta["proxies"].append(e)
    _end(w, app)
    assert path.exists()


def test_a_proxy_built_anew_after_a_deletion_and_the_undo(one):
    """The solid deleted is not written over while the undo can bring it back, nor has the unit two proxies."""
    w, app, build = one
    w.delete_proxies([0])
    w.save_document()
    w.units[0].geometry = box(X0 + 0.5, Y0 + 1, X0 + 2.5, Y0 + 2)
    kept = (w.chunk.data_dir / "proxies" / "US1.ply").read_bytes()
    entries = build()
    assert (w.chunk.data_dir / "proxies" / "US1.ply").read_bytes() == kept
    assert sorted(e["name"] for e in entries) == ["US1", "US2"]
    while w.history.can_undo() and "US1" not in w.history.undo_text():
        w.undo()
    w.undo()
    entries = w.chunk.meta["proxies"]
    assert sorted(e["name"] for e in entries) == ["US1", "US2"]
    assert _width(w, next(e for e in entries if e["name"] == "US1")) == pytest.approx(2, abs=0.05)


def test_the_name_of_a_deleted_proxy_taken_meanwhile(one):
    """US 1 deleted, US 2 becomes 1: undone one by one, each has its name and its solid."""
    w, app, _build = one
    w.delete_proxies([0])
    _renumber(w, (1, "1", "1"))
    (e,) = w.chunk.meta["proxies"]
    assert e["name"] == "US1" and _width(w, e) == pytest.approx(1, abs=0.05)
    w.units[0].us = "5"  # another unit now
    w.chunk.meta["proxies"][0]["ppg_id"] = "x"
    w.history.entries[:] = [x for x in w.history.entries if x.action is not None]
    w.history.index = len(w.history.entries)
    gone = w.history.entries[-1].action.rows[0][1]
    gone.update(us="5")
    w.undo()
    names = [x["name"] for x in w.chunk.meta["proxies"]]
    assert len(set(names)) == 2 and {round(_width(w, x), 1) for x in w.chunk.meta["proxies"]} == {0.5, 1.0}


# ------------------------------------------------------------------------------------------------ built again
def test_the_file_a_rebuild_left_goes_after_a_save(one):
    w, app, _build = one
    _wider(w, app)
    assert _files(w) == ["US1-2.ply", "US1.ply", "US2.ply"]
    w.save_document()
    _end(w, app)
    assert _files(w) == ["US1-2.ply", "US2.ply"] and _reopened(w) == {("1", "1"): 1.5, ("2", "1"): 1.0}


def test_a_rebuild_not_saved_leaves_the_saved_solid_at_the_end(one):
    w, app, _build = one
    _wider(w, app)
    _end(w, app)
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}


def test_built_anew_and_the_save_fails(one, monkeypatch):
    """The menu saves after it: when that fails, the saved project has the solids of its volumes."""
    w, app, build = one

    def full(*a, **k):
        raise OSError("disco pieno")

    before = w.doc.path.read_bytes()
    monkeypatch.setattr(w.doc, "save", full)
    w.units[0].geometry = box(X0 + 0.5, Y0 + 1, X0 + 2, Y0 + 2)
    entries = build()
    assert _width(w, entries[0]) == pytest.approx(1.5, abs=0.05) and w.isWindowModified()
    assert w.doc.path.read_bytes() == before and _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}
    _end(w, app)
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}


def test_built_anew_many_times_two_files_at_most(one):
    w, app, build = one
    for z in (98.0, 97.0, 96.0, 95.0):
        build(z=z)
        assert len(_files(w)) == 4 and len(_reopened(w)) == 2
    _end(w, app)
    assert len(_files(w)) == 2 and _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}


def test_the_files_a_script_may_bring_back_are_not_written_over(one):
    w, app, _build = one
    e = dict(w.chunk.meta["proxies"][0])
    w.doc.chunks[0].meta["proxies"] = w.chunk.meta["proxies"][1:]
    w.doc.save()
    w.chunk.meta["proxies"].insert(0, dict(e))
    snap = {w.chunk.key: {"meta": {"proxies": [dict(e)]}}}
    w.history.push("Script", SimpleNamespace(before=snap, after={}, undo=lambda: None, redo=lambda: None))
    _wider(w, app)
    assert w.chunk.meta["proxies"][0]["file"] == "proxies/US1-2.ply"
    assert _width(w, e) == pytest.approx(0.5, abs=0.05)


# ------------------------------------------------------------------------------------------------ files of others
def _theirs(w, name, content=b"ply: of somebody else"):
    path = w.chunk.data_dir / "proxies" / name
    path.write_bytes(content)
    return path


def _file(w, i=0):
    return w.chunk.meta["proxies"][i]["file"]


@pytest.mark.parametrize("how", ["rebuild", "create"])
@pytest.mark.parametrize("name", ["US1-2.ply", "us1-2.PLY"])
def test_a_file_of_the_user_is_not_written_over(one, how, name):
    w, app, build = one
    mine = _theirs(w, name)
    if not mine.with_name("US1-2.ply").exists():
        pytest.skip("this disk tells capitals apart: another file")
    _wider(w, app) if how == "rebuild" else build()
    assert mine.read_bytes() == b"ply: of somebody else" and _file(w) == "proxies/US1-3.ply"
    w.save_document()
    _wider(w, app, 1.2)
    w.save_document()
    _end(w, app)
    assert mine.read_bytes() == b"ply: of somebody else" and _reopened(w)["1", "1"] == pytest.approx(1.2, abs=0.05)


def test_a_file_of_the_user_under_the_new_name_of_a_proxy(one):
    w, app, _build = one
    _wider(w, app)
    mine = _theirs(w, "US5.ply")
    _renumber(w, (0, "5", "1"))
    (e, _other) = w.chunk.meta["proxies"]
    assert e["name"] == "US5" and _width(w, e) == pytest.approx(1.5, abs=0.05)
    w.save_document()
    _end(w, app)
    assert mine.read_bytes() == b"ply: of somebody else"


def test_a_file_another_program_wrote_over_is_its_own(one):
    """The same project open twice: the solid this window built was replaced by the other's."""
    w, app, _build = one
    _wider(w, app)
    assert _file(w) == "proxies/US1-2.ply"
    other = _theirs(w, "US1-2.ply")
    _wider(w, app, 1.2)
    assert _file(w) == "proxies/US1-3.ply" and other.read_bytes() == b"ply: of somebody else"
    w.save_document()
    _end(w, app)
    assert other.read_bytes() == b"ply: of somebody else"
    assert _files(w) == ["US1-2.ply", "US1-3.ply", "US2.ply"]


def test_a_file_replaced_by_another_program_then_its_proxy_deleted(one):
    w, app, _build = one
    _wider(w, app)
    other = _theirs(w, "US1-2.ply")
    w.delete_proxies([0])
    w.save_document()
    _end(w, app)
    assert other.exists()


@pytest.mark.parametrize("how", ["rebuild", "create"])
@pytest.mark.parametrize("text", [None, "{", "[]"])
def test_the_saved_project_cannot_be_read_for_a_moment(one, monkeypatch, how, text):
    """What it names is not known: every file there may be one of its own."""
    w, app, build = one
    _wider(w, app)  # in US1-2.ply, not saved
    before = {name: (w.chunk.data_dir / "proxies" / name).read_bytes() for name in _files(w)}
    said = w.doc.path.read_text()
    w.doc.path.unlink() if text is None else w.doc.path.write_text(text)

    def out_of_reach(*a, **k):
        raise OSError("disco non raggiungibile")

    monkeypatch.setattr(w.doc, "save", out_of_reach)  # the command saves before its solids take their names
    _wider(w, app, 1.2) if how == "rebuild" else build()
    assert _file(w) == "proxies/US1-3.ply"
    assert {name: (w.chunk.data_dir / "proxies" / name).read_bytes() for name in before} == before
    w.doc.path.write_text(said)
    _end(w, app)
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}


# ------------------------------------------------------------------------------------------------ not saved
@pytest.mark.parametrize("then", ["closed", "new project"])
def test_do_not_save_takes_away_the_files_of_the_session(one, monkeypatch, then):
    from pyarchinit_photogrammetry.gui import main_window as mw

    w, app, _build = one
    folder = w.chunk.data_dir / "proxies"
    mine = _theirs(w, "mio.ply")
    _wider(w, app)
    assert (folder / "US1-2.ply").exists()
    monkeypatch.setattr(mw, "message", lambda *a, **k: mw.QMessageBox.StandardButton.Discard)
    if then == "closed":
        w.close()
    else:
        w.new_document()
    assert sorted(p.name for p in folder.iterdir()) == ["US1.ply", "US2.ply", "mio.ply"] and mine.exists()


def test_a_document_taken_away_by_a_script_keeps_its_files(one):
    """Nobody said not to save it: whoever has it may still do so."""
    import pyarchinit_photogrammetry as ppg

    w, app, _build = one
    doc = w.doc
    _wider(w, app)
    other = ppg.Document()
    other.add_chunk("Altro")
    w.set_document(other)
    doc.save()
    assert all((doc.chunks[0].data_dir / e["file"]).exists() for e in doc.chunks[0].meta["proxies"])
