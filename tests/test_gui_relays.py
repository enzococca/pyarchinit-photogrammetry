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


def test_every_thread_goes_through_the_one_relay():
    """No window has a relay of its own (the jobs of the assistant's settings are QThreads, with their own rules)."""
    found = {p.name for p in GUI.glob("*.py") if re.search(r"class _\w*Relay\(QObject\)", p.read_text(encoding="utf-8"))}
    assert found <= {"relay.py", "assistant_settings.py"}


class _Receiver:
    def __init__(self):
        self.got = []

    def take(self, *args):
        self.got.append((*args, threading.current_thread()))


def _in_thread(function, *args):
    t = threading.Thread(target=function, args=args)
    t.start()
    t.join(10)


def test_the_relay_calls_the_method_in_the_interface_thread_in_order(qapp):
    from pyarchinit_photogrammetry.gui import relay

    r = _Receiver()
    send = relay.sender(r.take)
    _in_thread(lambda: [send(1, None), send(2, "b"), send()])
    assert r.got == []  # only when the interface has a moment
    qapp.processEvents()
    main = threading.main_thread()
    assert r.got == [(1, None, main), (2, "b", main), (main,)]


def test_the_relay_keeps_nothing_of_a_receiver_that_is_gone(qapp):
    import gc
    import weakref

    from PySide6.QtWidgets import QWidget

    from pyarchinit_photogrammetry.gui import relay

    r = _Receiver()
    send, ref = relay.sender(r.take), weakref.ref(r)
    del r
    gc.collect()
    assert ref() is None
    heard = []

    class View(QWidget):
        def take(self, x):
            heard.append(x)

    view = View()
    late = relay.sender(view.take)
    shiboken6.delete(view)  # its Python object is still here
    _in_thread(lambda: (send(1), late(2)))
    qapp.processEvents()
    assert heard == []


def test_an_error_of_a_receiver_does_not_stop_the_next(qapp, monkeypatch):
    from pyarchinit_photogrammetry.gui import relay

    class Bad:
        def take(self):
            raise ValueError("broken receiver")

    monkeypatch.setattr(sys, "excepthook", lambda *_a: None)
    bad, good = Bad(), _Receiver()
    first, second = relay.sender(bad.take), relay.sender(good.take)
    _in_thread(lambda: (first(), second(5)))
    qapp.processEvents()
    assert [x[0] for x in good.got] == [5]


@pytest.mark.parametrize("name", ["UpdateChecker", "PluginUpdateChecker"])
def test_a_check_goes_with_its_window(qapp, name):
    """The checker goes with the window, in the interface thread; its thread never holds it."""
    from PySide6.QtWidgets import QWidget

    from pyarchinit_photogrammetry.gui import update_dialog

    owner, go = QWidget(), threading.Event()
    checker = getattr(update_dialog, name)(owner)
    assert checker.parent() is owner
    assert checker._launch(False, lambda: go.wait(10))
    thread = next(t for t in threading.enumerate() if t.name == checker.thread_name)
    shiboken6.delete(owner)
    assert not shiboken6.isValid(checker)
    go.set()
    thread.join(10)
    qapp.processEvents()


def test_a_check_tells_its_result_in_the_interface_thread(qapp):
    from pyarchinit_photogrammetry.gui import update_dialog

    checker, heard = update_dialog.UpdateChecker(None, check=lambda skip=None: "2.9"), []
    checker.finished.connect(lambda *a: heard.append((*a, checker.running, threading.current_thread())))
    assert checker.start(True)
    for t in threading.enumerate():
        if t.name == checker.thread_name:
            t.join(10)
    qapp.processEvents()
    assert heard == [("2.9", None, True, False, threading.main_thread())]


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
    # close_fds=False: spawned, not forked - a fork dies in a test process that has loaded SpatiaLite (macOS)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, close_fds=False)
    assert out.returncode == 0 and "alive" in out.stdout, out.stderr[-800:]


CLOSE = ["shiboken6.delete(owner)", "del owner",
         "owner.deleteLater(); del owner; app.sendPostedEvents(None, QEvent.Type.DeferredDelete)"]
START = {  # how each window starts its thread, which waits for ``hold()``; the files are never read
    "checks": """
from pyarchinit_photogrammetry.gui.update_dialog import UpdateChecker
def start(owner):
    UpdateChecker(owner, check=lambda skip=None: hold()).start()
make = QWidget
""",
    "detail": """
from pyarchinit_photogrammetry.gui.image_views import RasterView
RasterView._detail_request = lambda self: ((0, 0, 1, 1), (1, 1), QRectF())
RasterView._read_detail = staticmethod(lambda job: (hold(), (job[0], QImage(), QRectF()))[1])
def make():
    return inside(RasterView())
def start(owner):
    owner.view.update_detail()
""",
    "caster": """
from pyarchinit_photogrammetry.gui import model_view
def make():
    return inside(model_view.ModelView())
model_view._caster_parts = lambda path: (hold(), None, 0.0)
def start(owner):
    owner.view._start_caster(("m",), "m.ply")
""",
    "cloud": """
from pyarchinit_photogrammetry.gui import model_view, pick_index
def make():
    return inside(model_view.ModelView())
pick_index.cloud_source = lambda chunk: (("c",), "c.ply", "c")
pick_index.big = lambda path: True
pick_index.build_index = lambda path: hold()
def start(owner):
    owner.view._cloud_index()
""",
    "look": """
from types import SimpleNamespace
from pyarchinit_photogrammetry.gui import look_view, model_view
def make():
    return inside(model_view.ModelView())
look_view.lt = SimpleNamespace(ideal_camera=lambda sensor: SimpleNamespace(width=1, height=1))
look_view._load = lambda *a: (hold(), None, "")
model_view.ModelView._sensor_signature = staticmethod(lambda sensor: 0)
model_view.ModelView._look_photo_key = lambda self, *a: "key"
def start(owner):
    owner.view.chunk = SimpleNamespace(sensor=lambda camera: None)
    owner.view._look_request(SimpleNamespace(path="p.jpg", key=1))
""",
    "stations": """
from pyarchinit_photogrammetry.gui import stations_dialog
stations_dialog.stations.station_list = lambda **k: []
stations_dialog.stations.nearby = lambda *a, **k: (hold(), [])[1]
def make():
    return stations_dialog.StationsDialog(44.0, 11.0)
def start(owner):
    pass  # the list is read at the opening
""",
    "ppk": """
from pyarchinit_photogrammetry.gui import ppk_dialog
ppk_dialog.rinex.header = lambda path: hold()
class make(QWidget):  # the dialog asks for a whole flight: its own two methods on a plain widget
    _read_aside, _read_done = ppk_dialog.PpkDialog._read_aside, ppk_dialog.PpkDialog._read_done
def start(owner):
    owner._read_aside(ppk_dialog.Path("base.obs"), "base.obs", (0, 0))
""",
    "stakes": """
from types import SimpleNamespace
from unittest.mock import MagicMock
from pyarchinit_photogrammetry.gui import stakes_dialog
stakes_dialog.stakes.preview = lambda *a, **k: hold()
class make(QWidget):  # the same: the search asks for the main window
    _selection_changed, _preview_made = stakes_dialog.StakesDialog._selection_changed, stakes_dialog.StakesDialog._preview_made
    def __init__(self):
        super().__init__()
        self.preview, self.preview_text, self._previews = MagicMock(), MagicMock(), {}
    _update_buttons = _preview_caption = lambda self, *a: None
    selected_names = lambda self: ["P1"]
    _proposal = lambda self, name: SimpleNamespace(point=SimpleNamespace(name=name), best=None)
    chunk = lambda self: 1
def start(owner):
    owner._selection_changed()
""",
    "measures": """
from types import SimpleNamespace
from pyarchinit_photogrammetry.gui import free_drawing_dialog as fd
fd.ModelSource = lambda chunk: SimpleNamespace()
fd.model_in_chunk = lambda source: hold()
fd._measures = lambda *a: None
make = QWidget
chunk = SimpleNamespace(product_path=lambda kind: SimpleNamespace(exists=lambda: True))
def start(owner):
    fd.measure_later(owner, chunk, {"kind": "polygon", "xyz": []}, None, lambda text: None, words=lambda rec, m: "")
"""}


@pytest.mark.parametrize("what", list(START))
def test_closing_the_window_while_its_thread_ends_does_not_crash(what):
    """However the window goes: deleted by Qt, let go by Python, or deleted later. The interface works meanwhile."""
    closes = "".join(f"""
def close_{i}(owner):
    owner = owners.pop()
    {c}
""" for i, c in enumerate(CLOSE))
    _run(f"""
import sys, threading, time
from PySide6.QtCore import QEvent, QRectF
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QWidget
import shiboken6
app = QApplication([])
go = threading.Event()
def hold():
    go.wait(10)
def inside(view):  # a window with the view in it and in an attribute, as the main window has its own
    owner = QWidget()
    view.setParent(owner)
    owner.view = view
    return owner
wrong = []
sys.excepthook = threading.excepthook = lambda *a: wrong.append(a)
{START[what]}
{closes.replace("(owner):", "():")}
before = set(threading.enumerate())
sys.setswitchinterval(1e-6)
for close in (close_0, close_1, close_2):
    end = time.time() + 1.5
    rounds = 0
    while rounds < 2 or time.time() < end:
        go.clear()
        owners = [make() for _ in range(8)]
        for owner in owners:
            start(owner)
        del owner
        assert set(threading.enumerate()) - before, "no thread at work"
        go.set()
        while owners:
            close()
        stop = time.time() + 10
        while set(threading.enumerate()) - before and time.time() < stop:
            app.processEvents()  # while the threads are still ending
        app.processEvents()
        assert not set(threading.enumerate()) - before, "a thread is left"
        rounds += 1
assert not wrong, wrong
print("alive")
""")


def test_a_relay_first_asked_for_in_a_thread_still_delivers(qapp, monkeypatch):
    """It would live in that thread, where nothing delivers: every later result of every window would be lost."""
    from PySide6.QtWidgets import QWidget

    from pyarchinit_photogrammetry.gui import relay

    class Window(QWidget):
        got: list = []

        def made(self, what):
            self.got.append((what, threading.current_thread() is threading.main_thread()))

    monkeypatch.setattr(relay, "_relay", None)
    window = Window()
    t = threading.Thread(target=lambda: relay.sender(window.made)(1))
    t.start()
    t.join(10)
    relay.sender(window.made)(2)
    qapp.processEvents()
    assert window.got == [(1, True), (2, True)]
