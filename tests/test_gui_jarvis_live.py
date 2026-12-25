"""Jarvis's socket and audio: a stand-in for OpenAI on this computer and stand-in devices; never the network."""
from __future__ import annotations

import base64
import json
import os
import time

import pytest

pytest.importorskip("PySide6.QtWebSockets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtNetwork import QHostAddress  # noqa: E402
from PySide6.QtWebSockets import QWebSocketServer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from pyarchinit_photogrammetry.gui import jarvis_live  # noqa: E402


class Mic:
    def __init__(self, fail=None):
        self.fail, self.feed, self.running = fail, None, False

    def start(self, feed):
        if self.fail:
            raise OSError(self.fail)
        self.feed, self.running = feed, True

    def stop(self):
        self.running = False


class Speaker:
    def __init__(self):
        self.played, self.cleared, self.running = bytearray(), 0, False

    def start(self):
        self.running = True

    def play(self, pcm):
        self.played += pcm

    def clear(self):
        self.cleared += 1

    def stop(self):
        self.running = False


class OpenAI:
    def __init__(self):
        self.server = QWebSocketServer("finto", QWebSocketServer.SslMode.NonSecureMode)
        assert self.server.listen(QHostAddress(QHostAddress.SpecialAddress.LocalHost))
        self.got, self.header, self.socket = [], None, None
        self.server.newConnection.connect(self._new)

    def _new(self):
        self.socket = self.server.nextPendingConnection()
        self.header = bytes(self.socket.request().rawHeader("Authorization")).decode()
        self.socket.textMessageReceived.connect(lambda m: self.got.append(json.loads(m)))

    def say(self, event):
        self.socket.sendTextMessage(json.dumps(event))

    @property
    def url(self):
        return f"ws://127.0.0.1:{self.server.serverPort()}"

    def audio(self):
        return b"".join(base64.b64decode(m["audio"]) for m in self.got if m["type"] == "session.input_audio.append")


def until(condition, seconds=5.0):
    app, end = QApplication.instance(), time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.005)
    return False


@pytest.fixture
def world():
    QApplication.instance() or QApplication([])
    server, mic, speaker, log = OpenAI(), Mic(), Speaker(), []
    clock = {"now": 0.0}
    session = jarvis_live.LiveSession(lambda name, args: {"marker": 7}, source=mic, sink=speaker, url=server.url,
                                      key=lambda kind: "sk-prova", clock=lambda: clock["now"])
    session.state.connect(lambda s: log.append(("state", s)))
    session.text.connect(lambda who, piece: log.append((who, piece)))
    session.failed.connect(lambda why: log.append(("failed", why)))

    def begin(mode="hold"):
        session.start("gpt-6-luna", mode, [{"type": "function", "name": "markers"}], "istruzioni")
        assert until(lambda: server.got)
        server.say({"type": "session.started", "session": {}})
        assert until(lambda: ("state", "listening") in log)

    yield type("W", (), dict(session=session, server=server, mic=mic, speaker=speaker, log=log, begin=staticmethod(begin),
                             clock=clock))
    session.stop()
    server.server.close()


def test_the_key_goes_in_the_header_and_the_session_starts(world):
    world.begin()
    assert world.server.header == "Bearer sk-prova"
    assert world.server.got[0]["type"] == "session.start" and world.server.got[0]["session"]["instructions"] == "istruzioni"
    assert world.mic.running and world.speaker.running


def test_hold_to_talk_sends_silence_until_held(world):
    world.begin("hold")
    world.mic.feed(b"\x11" * 6000)
    assert until(lambda: len(world.server.audio()) >= 4800)
    assert world.server.audio() == b"\0" * 4800
    world.session.hold(True)
    assert world.speaker.cleared == 1
    world.mic.feed(b"\x11" * 3600)
    assert until(lambda: len(world.server.audio()) >= 9600)
    assert world.server.audio()[4800:9600] == b"\0" * 1200 + b"\x11" * 3600  # what was waiting stays silent


def test_always_listening_sends_what_it_hears(world):
    world.begin("always")
    world.mic.feed(b"\x22" * 4800)
    world.mic.feed(b"\x22" * 4800)  # a voice goes on: then all of it is sent
    assert until(lambda: world.server.audio() == bytes(4800) + b"\x22" * 9600)


def test_what_comes_back_is_played_and_written_and_the_tools_answer(world):
    world.begin()
    world.server.say({"type": "session.output_audio.delta", "delta": base64.b64encode(b"\x01\x00").decode()})
    world.server.say({"type": "session.output_transcript.delta", "delta": "Eccomi"})
    world.server.say({"type": "response.event", "event": {"type": "response.output_item.done", "item": {
        "type": "function_call", "call_id": "a", "name": "markers", "arguments": "{}"}}})
    world.server.say({"type": "response.event", "event": {"type": "response.completed"}})
    assert until(lambda: any(m["type"] == "response.create" for m in world.server.got))
    assert world.speaker.played == b"\x01\x00" and ("jarvis", "Eccomi") in world.log
    assert ("state", "working") in world.log


def test_stop_releases_everything(world):
    world.begin()
    world.session.stop()
    assert not world.mic.running and not world.speaker.running and ("state", "off") in world.log
    assert until(lambda: world.server.got[-1]["type"] == "session.close")
    assert not world.session.active


def test_silence_for_five_minutes_stops_it(world):
    world.begin()
    world.clock["now"] = 301
    assert until(lambda: ("state", "off") in world.log)


def test_no_microphone_no_key_and_a_lost_server_say_what_to_do(world):
    world.mic.fail = "nessun microfono"
    world.session.start("gpt-6-luna", "hold", [], "i")
    assert any(k == "failed" and "microfono" in v for k, v in world.log) and not world.session.active
    world.mic.fail, world.session._key = None, lambda kind: None
    world.log.clear()
    world.session.start("gpt-6-luna", "hold", [], "i")
    assert any(k == "failed" and "chiave" in v.lower() for k, v in world.log)
    world.session._key = lambda kind: "sk"
    world.log.clear()
    world.begin()
    world.server.socket.close()
    assert until(lambda: any(k == "failed" for k, v in world.log)) and not world.mic.running


def test_the_play_buffer_never_grows_past_two_seconds():
    buffer = jarvis_live.PlayBuffer()
    for _ in range(100):
        buffer.add(b"\x01" * 4800)
    assert len(buffer) == 96000
    assert buffer.take(100) == b"\x01" * 100 and len(buffer) == 95900
    buffer.clear()
    assert buffer.take(10) == b""


def test_a_denied_microphone_says_where_to_allow_it(world):
    world.session._permission = lambda parent, then: then(False)
    world.session.start("gpt-6-luna", "hold", [], "i")
    assert any(k == "failed" and "Privacy" in v for k, v in world.log) and not world.session.active
    assert not world.mic.running


def test_a_microphone_that_gives_nothing_is_said(world):
    world.begin("always")
    world.mic.feed(bytes(4800))
    world.clock["now"] = 6
    assert until(lambda: any(k == "failed" and "microfono" in v for k, v in world.log))
    assert world.session.active  # said, not stopped: the room may just be silent


def test_the_state_goes_back_to_listening_and_a_dead_line_is_given_up(world):
    world.begin()
    world.server.say({"type": "session.output_transcript.delta", "delta": "Ciao"})
    assert until(lambda: ("state", "speaking") in world.log)
    world.log.clear()
    world.clock["now"] = 2
    assert until(lambda: ("state", "listening") in world.log)
    world.clock["now"] = 400
    assert until(lambda: any(k == "failed" and "silenzio" in v for k, v in world.log))
    world.log.clear()
    world.session.start("gpt-6-luna", "hold", [], "i")  # the server never says it started
    world.clock["now"] = 420
    assert until(lambda: any(k == "failed" and "risponde" in v for k, v in world.log)) and not world.session.active


def test_other_formats_of_a_device_are_converted():
    import numpy as np

    stereo = np.array([0.5, 0.5, -0.5, -0.5], np.float32).tobytes()
    assert np.frombuffer(jarvis_live.to_pcm(stereo, 2, "float"), np.int16).tolist() == [16383, -16383]
    back = np.frombuffer(jarvis_live.from_pcm(np.array([16383], np.int16).tobytes(), 2, "float"), np.float32)
    assert back.shape == (2,) and abs(back[0] - 0.5) < 0.001
    assert jarvis_live.to_pcm(b"\x01\x00", 1, "int16") == b"\x01\x00"


def test_an_odd_piece_from_the_device_keeps_the_samples_aligned():
    whole = jarvis_live.Whole()
    assert whole(b"\x01\x00\x02", 2) == b"\x01\x00" and whole(b"\x00\x03\x00", 2) == b"\x02\x00\x03\x00"


def test_a_system_without_the_audio_libraries_is_told(world):
    def missing(feed):
        raise ImportError("libva-drm.so.2: cannot open shared object file")

    world.mic.start = missing
    world.session.start("gpt-6-luna", "hold", [], "i")
    assert any(k == "failed" and "libva-drm" in v for k, v in world.log) and not world.session.active


def test_no_error_is_recognised_whatever_the_enum_qt_gives():
    import enum

    class Error(enum.Enum):  # as QtAudio.Error in PySide 6.12: it does not equal QAudio.Error
        NoError = 0
        OpenError = 1

    assert not jarvis_live._broken(Error.NoError) and jarvis_live._broken(Error.OpenError)


@pytest.mark.parametrize("name", ["Speaker", "Microphone"])
def test_the_real_device_of_this_computer_opens(name):
    """Where Qt's audio and a device are there (not on the CI's runner): the stand-ins of the other tests cannot
    tell that a device Qt opened is taken for a failure."""
    pytest.importorskip("PySide6.QtMultimedia", exc_type=ImportError)
    from PySide6.QtMultimedia import QMediaDevices

    QApplication.instance() or QApplication([])
    device = (QMediaDevices.defaultAudioOutput if name == "Speaker" else QMediaDevices.defaultAudioInput)()
    if device.isNull():
        pytest.skip("no audio device")
    opened = getattr(jarvis_live, name)()
    try:
        opened.start() if name == "Speaker" else opened.start(lambda pcm: None)
    finally:
        opened.stop()


def loud(level, n=4800):
    import numpy as np

    return (np.sin(np.arange(n // 2) * 0.3) * level).astype(np.int16).tobytes()


def test_always_listening_a_noise_stays_out_and_a_voice_goes_through():
    gate = jarvis_live.Gate()
    quiet, knock, voice = loud(150), loud(12000), loud(5000)
    for _ in range(20):
        assert gate(quiet, False) == bytes(4800)
    assert gate(knock, False) == bytes(4800)  # one short bang
    assert gate(quiet, False) == bytes(4800)
    assert gate(voice, False) == bytes(4800)  # not yet sure
    out = gate(voice, False)
    assert out == voice + voice  # what it was waiting on is not lost
    assert gate(voice, False) == voice
    assert gate(quiet, False) == quiet  # the pause inside a sentence


def test_while_jarvis_speaks_only_a_voice_over_it_gets_through():
    gate = jarvis_live.Gate()
    for _ in range(20):
        gate(loud(150), True)
    soft = loud(1500)  # enough in a silent room, not over Jarvis
    assert all(gate(soft, True) == bytes(4800) for _ in range(5))
    over = loud(9000)
    out = [gate(over, True) for _ in range(3)]
    assert out[0] == out[1] == bytes(4800) and out[2] == over * 3


def test_the_model_that_reasons_gets_the_instructions_too():
    from pyarchinit_photogrammetry.assistant import live

    message = live.start("gpt-6-luna", "marin", [], "fai")
    assert message["session"]["delegation"]["responses"]["instructions"] == "fai"
