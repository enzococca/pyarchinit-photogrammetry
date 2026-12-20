"""The objects that hand the work of a thread to the interface (relays): never deleted while the thread emits.

``emit`` lets the interpreter go on; a relay that is a child of its window was deleted by Qt with the window in that
moment, and the program crashed (CI, 2026-12-20: ``look_view`` in ``relay.ready.emit`` while the view was collected)."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

import shiboken6  # noqa: E402

GUI = Path(__file__).resolve().parents[1] / "src" / "pyarchinit_photogrammetry" / "gui"


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    yield QApplication.instance() or QApplication([])


def test_no_relay_is_a_child_of_its_window():
    found = [f"{p.name}: {m.group()}" for p in sorted(GUI.glob("*.py"))
             for m in re.finditer(r"= _\w*Relay\((self|parent)\)", p.read_text(encoding="utf-8"))]
    assert not found


@pytest.mark.parametrize("name", ["_look_relay", "_caster_relay", "_cloud_relay"])
def test_the_relays_of_the_3d_view_outlive_it_while_a_thread_holds_them(qapp, name):
    from pyarchinit_photogrammetry.gui.model_view import ModelView

    view = ModelView()
    relay = getattr(view, name)
    shiboken6.delete(view)
    assert shiboken6.isValid(relay)
    relay.ready.emit((0, "", None, None), (None, None, ""))  # nobody hears it
    qapp.processEvents()


@pytest.mark.parametrize("name", ["UpdateChecker", "PluginUpdateChecker"])
def test_a_check_is_not_a_child_of_the_window_that_started_it(qapp, name):
    from PySide6.QtWidgets import QWidget

    from pyarchinit_photogrammetry.gui import update_dialog

    owner, heard = QWidget(), []
    checker = getattr(update_dialog, name)(owner)
    owner.destroyed.connect(lambda: heard.append("gone"))
    shiboken6.delete(owner)
    assert heard == ["gone"] and shiboken6.isValid(checker)
    go = threading.Event()
    assert checker._launch(False, lambda: go.wait(10))  # still at work without its window: nobody hears it
    go.set()


def test_the_relay_of_the_raster_view_outlives_it(qapp):
    from pyarchinit_photogrammetry.gui.image_views import RasterView

    view = RasterView()
    relay = view._detail_relay
    shiboken6.delete(view)
    assert shiboken6.isValid(relay)


def test_measures_that_come_after_the_form_is_closed_are_dropped(qapp, monkeypatch, tmp_path):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QWidget

    from pyarchinit_photogrammetry.gui import free_drawing_dialog as fd

    model = tmp_path / "m.ply"
    model.write_bytes(b"")
    chunk, rec = SimpleNamespace(product_path=lambda _kind: model), {"kind": "polygon", "xyz": []}
    monkeypatch.setattr(fd, "ModelSource", lambda _chunk: SimpleNamespace())
    monkeypatch.setattr(fd, "_measures", lambda *_a: "misure")
    for closed in (False, True):
        go, got, parent = threading.Event(), [], QWidget()
        monkeypatch.setattr(fd, "model_in_chunk", lambda _source, go=go: go.wait(10))
        before = set(threading.enumerate())
        assert fd.measure_later(parent, chunk, rec, None, got.append, words=lambda _rec, m: m)
        if closed:
            shiboken6.delete(parent)
        go.set()
        for t in set(threading.enumerate()) - before:
            t.join(10)
        qapp.processEvents()
        assert got == ([] if closed else ["misure"])
        assert not fd._WAITING  # nothing kept behind


def _run(code):
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "alive" in out.stdout, out.stderr[-800:]


def test_closing_the_window_while_checks_end_does_not_crash():
    _run("""
import sys, threading, time
from PySide6.QtCore import QCoreApplication, QObject
import shiboken6
from pyarchinit_photogrammetry.gui.update_dialog import UpdateChecker
app = QCoreApplication([])
sys.setswitchinterval(1e-6)
end = time.time() + 3
while time.time() < end:
    owner, go = QObject(), threading.Event()
    checkers = [UpdateChecker(owner, check=lambda skip=None: go.wait(10)) for _ in range(20)]
    for c in checkers:
        c.start()
    del c, checkers
    go.set()
    shiboken6.delete(owner)
    for t in threading.enumerate():
        if t.name == "ppg-update-check":
            t.join()
    app.processEvents()
print("alive")
""")


def test_deleting_the_owner_while_threads_emit_does_not_crash():
    """The race itself, for two seconds, with the relay of the look: a child of the owner crashed within a moment."""
    _run("""
import sys, threading, time
from PySide6.QtCore import QCoreApplication, QObject, Qt
import shiboken6
from pyarchinit_photogrammetry.gui.look_view import _LookRelay
app = QCoreApplication([])
sys.setswitchinterval(1e-6)
class Owner(QObject):
    def __init__(self):
        super().__init__()
        self.relay = _LookRelay()
        self.relay.ready.connect(self.got, Qt.ConnectionType.QueuedConnection)
    def got(self, tag, result):
        pass
end = time.time() + 2
while time.time() < end:
    owner, go = Owner(), threading.Event()
    def work(relay=owner.relay):
        go.set()
        for _ in range(100):
            relay.ready.emit((1,), (2,))
    threads = [threading.Thread(target=work) for _ in range(3)]
    [t.start() for t in threads]
    go.wait()
    del work
    shiboken6.delete(owner)
    del owner
    [t.join() for t in threads]
    app.processEvents()
print("alive")
""")
