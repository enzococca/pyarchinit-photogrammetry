"""Jarvis in the Assistente pane, with a stand-in session: the cards and Undo are the assistant's own."""
from __future__ import annotations

import os
import threading

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from test_gui_assistant import _memory_keyring, fake_actions, window  # noqa: E402,F401

from pyarchinit_photogrammetry.assistant import keys  # noqa: E402


class Session(QObject):
    state = Signal(str)
    text = Signal(str, str)
    failed = Signal(str)

    def __init__(self, run_tool):
        super().__init__()
        self.run_tool, self.active, self.started, self.held, self.mode = run_tool, False, None, [], None

    def start(self, backend, mode, declarations, instructions):
        self.active, self.started = True, (backend, mode, declarations, instructions)
        self.state.emit("listening")

    def hold(self, held):
        self.held.append(held)

    def set_mode(self, mode):
        self.mode = mode

    def stop(self):
        if self.active:
            self.active = False
            self.state.emit("off")


@pytest.fixture
def jarvis(window):
    w, app = window
    pane = w.assistant
    bar = pane.jarvis
    bar.make_session = Session
    keys.set_key("openai", "sk-prova")
    yield w, app, pane, bar
    bar.stop()


def on(bar):
    bar.button.click()  # the first time: only what is sent and paid
    bar.button.click()
    return bar.session


def run_tool(app, session, name, args):
    """As the conversation does: from a thread of its own, the window's events running meanwhile."""
    out = []
    t = threading.Thread(target=lambda: out.append(session.run_tool(name, args)))
    t.start()
    while t.is_alive():
        app.processEvents()
        t.join(0.01)
    return out[0]


def test_the_first_press_says_what_goes_out_the_second_starts(jarvis):
    w, app, pane, bar = jarvis
    bar.button.click()
    assert bar.session is None and "OpenAI" in pane.chat.toPlainText()
    bar.button.click()
    backend, mode, declarations, instructions = bar.session.started
    assert backend == "gpt-6-luna" and mode == "hold" and "Jarvis" in instructions
    assert {"markers", "act_stones", "foto"} <= {d["name"] for d in declarations}
    bar.button.click()
    assert not bar.session.active


def test_what_is_said_is_written_in_the_conversation(jarvis):
    w, app, pane, bar = jarvis
    session = on(bar)
    for who, piece in (("tu", "Quanti "), ("tu", "marker?"), ("jarvis", "Sette."), ("tu", "Grazie")):
        session.text.emit(who, piece)
    text = pane.chat.toPlainText()
    assert "Tu: Quanti marker?" in text and "Jarvis: Sette." in text and "Tu: Grazie" in text


def test_a_read_tool_answers_and_another_project_gets_nothing(jarvis, monkeypatch):
    w, app, pane, bar = jarvis
    session = on(bar)
    assert run_tool(app, session, "project_summary", {})
    assert "error" not in run_tool(app, session, "markers", {})
    monkeypatch.setattr(bar, "_doc", object())
    assert "error" in run_tool(app, session, "markers", {})


def test_asked_to_it_does_it_at_once(jarvis, fake_actions):
    w, app, pane, bar = jarvis
    session = on(bar)
    assert not bar.ask.isChecked()
    assert run_tool(app, session, "act_stones", {})["ran"] and fake_actions[0][0] == "stones"


def test_the_models_own_code_still_waits(jarvis, fake_actions):
    w, app, pane, bar = jarvis
    session = on(bar)
    out = []
    t = threading.Thread(target=lambda: out.append(session.run_tool("act_run_script", {"source": "print(1)"})))
    t.start()
    while not pane.cards:
        app.processEvents()
    assert pane.cards[-1].state == "waiting"
    bar.stop()
    while t.is_alive():
        app.processEvents()
        t.join(0.01)


def test_with_confirmations_on_an_action_waits_on_the_assistants_own_card(jarvis, fake_actions):
    w, app, pane, bar = jarvis
    bar.ask.setChecked(True)
    session = on(bar)
    out = []
    t = threading.Thread(target=lambda: out.append(session.run_tool("act_stones", {})))
    t.start()
    while not pane.cards:
        app.processEvents()
    assert not fake_actions and pane.cards[-1].state == "waiting"
    pane.cards[-1].b_run.click()
    while t.is_alive():
        app.processEvents()
        t.join(0.01)
    assert out[0]["ran"] and fake_actions and fake_actions[0][0] == "stones"


def test_stopping_jarvis_stops_a_waiting_card(jarvis, fake_actions):
    w, app, pane, bar = jarvis
    bar.ask.setChecked(True)
    session = on(bar)
    out = []
    t = threading.Thread(target=lambda: out.append(session.run_tool("act_stones", {})))
    t.start()
    while not pane.cards:
        app.processEvents()
    bar.stop()
    while t.is_alive():
        app.processEvents()
        t.join(0.01)
    assert out[0].get("stopped") and not fake_actions


def test_the_screenshot_is_saved_beside_the_project(jarvis):
    w, app, pane, bar = jarvis
    session = on(bar)
    name = run_tool(app, session, "foto", {})["salvata"]
    saved = w.doc.files_dir / "jarvis" / name
    assert saved.read_bytes().startswith(b"\x89PNG")


def test_one_conversation_at_a_time(jarvis):
    w, app, pane, bar = jarvis
    on(bar)
    pane.question.setPlainText("ciao")
    pane._send()
    assert "Jarvis" in pane.chat.toPlainText() and pane.question.toPlainText() == "ciao" and not pane._busy
    bar.stop()
    pane._busy = True
    bar.button.click()
    assert not bar.session.active
    pane._busy = False


def test_hold_and_the_way_of_talking(jarvis):
    w, app, pane, bar = jarvis
    session = on(bar)
    assert not bar.talk.isHidden()
    bar.talk.pressed.emit()
    bar.talk.released.emit()
    assert session.held == [True, False]
    bar.mode.setCurrentIndex(1)
    bar.mode.activated.emit(1)
    assert session.mode == "always" and bar.talk.isHidden()


def test_nothing_runs_on_another_project_or_after_stop(jarvis, fake_actions):
    w, app, pane, bar = jarvis
    session = on(bar)
    pane._settings().setValue("assistant_actions", "all")
    out = []
    t = threading.Thread(target=lambda: out.append(session.run_tool("act_stones", {})))
    t.start()
    t.join(0.3)  # the request is queued, the window has not seen it yet
    bar.stop()
    while t.is_alive():
        app.processEvents()
        t.join(0.01)
    app.processEvents()
    assert out[0].get("stopped") and not fake_actions and not pane.cards
    pane._settings().setValue("assistant_actions", "quick")


def test_always_listening_asks_for_headphones(jarvis):
    w, app, pane, bar = jarvis
    bar.mode.setCurrentIndex(1)
    bar.mode.activated.emit(1)
    assert "cuffie" in pane.chat.toPlainText()
    bar.mode.setCurrentIndex(0)
    bar.mode.activated.emit(0)


def test_the_language_jarvis_answers_in(jarvis):
    w, app, pane, bar = jarvis
    assert bar.reply.currentData() == "it"  # the interface's
    bar.reply.setCurrentIndex(bar.reply.findData("en"))
    bar.reply.activated.emit(bar.reply.currentIndex())
    session = on(bar)
    assert "Rispondi sempre in inglese" in session.started[3] and pane._settings().value("jarvis/reply") == "en"
    bar.stop()
    bar.reply.setCurrentIndex(bar.reply.findData("it"))
    bar.reply.activated.emit(bar.reply.currentIndex())
