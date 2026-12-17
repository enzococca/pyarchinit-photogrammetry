"""What the end of a step (``on_done`` of ``MainWindow.run_task``) writes in the project is in its file: the step saves the
project before ``on_done`` runs, and again after it when that changed something."""
from __future__ import annotations

import pyarchinit_photogrammetry as ppg
import pytest


def _run(w, app, done, job=lambda p: 1, **kw):
    assert w.run_task("Prova", job, done, **kw)
    w.runner.wait()
    app.processEvents()


def _saved(w):
    return ppg.Document.open(w.doc.path).chunks[0].meta


@pytest.fixture
def window(trench):
    w, app, _mw = trench
    w.doc.save()
    w.setWindowModified(False)
    return w, app


def test_what_on_done_writes_is_saved(window):
    w, app = window
    _run(w, app, lambda r: w.chunk.meta.update(prova=r))
    assert _saved(w)["prova"] == 1 and not w.isWindowModified()


def test_an_on_done_that_changes_nothing_saves_once(window):
    w, app = window
    saves = w.doc.saves
    _run(w, app, lambda r: None)
    assert w.doc.saves == saves + 1 and not w.isWindowModified()


def test_an_error_in_on_done_keeps_what_the_step_did(window, monkeypatch):
    import sys

    w, app = window
    seen = []
    monkeypatch.setattr(sys, "excepthook", lambda *a: seen.append(a[1]))

    def job(p):
        w.chunk.meta["passo"] = 1

    def done(r):
        w.chunk.meta["prova"] = 1
        raise RuntimeError("rotto")

    _run(w, app, done, job)
    assert [str(e) for e in seen] == ["rotto"]
    assert _saved(w)["passo"] == 1 and _saved(w)["prova"] == 1


def test_a_save_that_fails_leaves_the_window_modified(window, monkeypatch):
    w, app = window

    def full():
        raise OSError("disco pieno")

    monkeypatch.setattr(w.doc, "save", full)
    _run(w, app, lambda r: w.chunk.meta.update(prova=r))
    assert w.isWindowModified()


def test_a_step_that_does_not_save_still_does_not(window):
    w, app = window
    saves = w.doc.saves
    _run(w, app, lambda r: (w.chunk.meta.update(prova=r), w.setWindowModified(True)), save=False)
    assert w.doc.saves == saves and w.isWindowModified() and "prova" not in _saved(w)


def test_a_step_started_by_the_end_of_another(window):
    """What the first wrote is saved before the second, which does not save, works on the project."""
    w, app = window

    def done(r):
        w.chunk.meta["prova"] = 1
        w.run_task("Seconda", lambda p: 2, lambda r: None, save=False, refresh=False)

    _run(w, app, done)
    w.runner.wait()
    app.processEvents()
    assert _saved(w)["prova"] == 1


@pytest.mark.parametrize("saves", [False, True])
@pytest.mark.parametrize("writes", [False, True])
def test_what_is_written_after_starting_another_step(window, saves, writes):
    """The first step cannot save while the second runs: the window says so, until a step that saves ends."""
    import threading
    import time

    w, app = window
    gate, ended = threading.Event(), []

    def done(r):
        assert w.run_task("Seconda", lambda p: gate.wait(30), lambda r: None, save=saves, refresh=False)
        if writes:
            w.chunk.meta["prova"] = 1
        ended.append(1)

    assert w.run_task("Prova", lambda p: 1, done)
    until = time.monotonic() + 30
    while not ended and time.monotonic() < until:
        app.processEvents()
        time.sleep(0.01)
    assert ended and w.runner.busy
    assert w.isWindowModified() is writes
    gate.set()
    w.runner.wait()
    app.processEvents()
    assert w.isWindowModified() is (writes and not saves)
    assert ("prova" in _saved(w)) is (writes and saves)


def test_another_project_opened_at_the_end_is_not_written(window, tmp_path):
    w, app = window
    other = ppg.Document()
    other.add_chunk("Altro")
    other.save(tmp_path / "altro.ppg")
    before = (tmp_path / "altro.ppg").read_bytes(), other.saves
    _run(w, app, lambda r: (w.set_document(other), other.chunks[0].meta.update(x=1)))
    assert ((tmp_path / "altro.ppg").read_bytes(), other.saves) == before


def test_the_history_is_as_before(window):
    w, app = window
    n = len(w.history.entries)
    _run(w, app, lambda r: w.chunk.meta.update(proxies=[]))
    assert len(w.history.entries) == n and w.history.unchanged()
