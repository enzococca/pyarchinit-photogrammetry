"""Jarvis in the window: the socket to GPT-Live, the microphone and the speaker (:mod:`..assistant.live` speaks the
protocol). Qt only: the pane's controls are in :mod:`.assistant_pane`."""
from __future__ import annotations

import json
import logging
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QAbstractSocket, QNetworkRequest

from ..assistant import keys, live
from .i18n import tr

log = logging.getLogger(__name__)

CHUNK = live.RATE * 2 // 10  # 100 ms
SILENCE = 300  # seconds without a word before Jarvis stops


class PlayBuffer:
    """What is still to be played: at most two seconds, the oldest dropped, so that the voice never lags."""

    MOST = live.RATE * 2 * 2

    def __init__(self):
        self._data = bytearray()

    def __len__(self):
        return len(self._data)

    def add(self, pcm: bytes) -> None:
        self._data += pcm
        del self._data[:max(0, len(self._data) - self.MOST)]

    def take(self, n: int) -> bytes:
        out = bytes(self._data[:n])
        del self._data[:n]
        return out

    def clear(self) -> None:
        self._data.clear()


def _format(device):
    """PCM 16 bit mono at 24 kHz, or the rate the device prefers (converted on the way)."""
    from PySide6.QtMultimedia import QAudioFormat

    wanted = QAudioFormat()
    wanted.setSampleRate(live.RATE)
    wanted.setChannelCount(1)
    wanted.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    if not device.isFormatSupported(wanted):
        wanted.setSampleRate(device.preferredFormat().sampleRate())
    return wanted


def resample(pcm: bytes, rate_in: int, rate_out: int) -> bytes:
    if rate_in == rate_out or not pcm:
        return pcm
    import numpy as np

    x = np.frombuffer(pcm[:len(pcm) // 2 * 2], np.int16)
    n = int(round(len(x) * rate_out / rate_in))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.int16).tobytes()


class Microphone:
    def __init__(self):
        self._source = None

    def start(self, feed) -> None:
        from PySide6.QtMultimedia import QAudioSource, QMediaDevices

        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            raise OSError(tr("nessun microfono collegato"))
        form = _format(device)
        self._source = QAudioSource(device, form)
        stream = self._source.start()
        if stream is None:
            raise OSError(tr("il microfono non si apre"))
        stream.readyRead.connect(lambda: feed(resample(bytes(stream.readAll()), form.sampleRate(), live.RATE)))

    def stop(self) -> None:
        if self._source is not None:
            self._source.stop()
            self._source = None


class Speaker:
    def __init__(self):
        self._sink = self._stream = None
        self._buffer = PlayBuffer()
        self._timer = QTimer()
        self._timer.timeout.connect(self._write)
        self._rate = live.RATE

    def start(self) -> None:
        from PySide6.QtMultimedia import QAudioSink, QMediaDevices

        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            raise OSError(tr("nessun altoparlante"))
        form = _format(device)
        self._rate = form.sampleRate()
        self._sink = QAudioSink(device, form)
        self._stream = self._sink.start()
        self._timer.start(20)

    def play(self, pcm: bytes) -> None:
        self._buffer.add(pcm)

    def clear(self) -> None:
        self._buffer.clear()

    def _write(self) -> None:
        if self._stream is None:
            return
        free = self._sink.bytesFree() * live.RATE // self._rate // 2 * 2
        piece = self._buffer.take(free)
        if piece:
            self._stream.write(resample(piece, live.RATE, self._rate))

    def stop(self) -> None:
        self._timer.stop()
        self._buffer.clear()
        if self._sink is not None:
            self._sink.stop()
            self._sink = self._stream = None


class LiveSession(QObject):
    """One conversation at a time. ``state``: connecting, listening, speaking, hearing, working, off; ``text``:
    ("tu" or "jarvis", the next piece); ``failed``: a sentence saying what happened and what to do."""

    state = Signal(str)
    text = Signal(str, str)
    failed = Signal(str)

    def __init__(self, run_tool, parent=None, source=None, sink=None, url: str = live.URL, key=keys.get_key,
                 clock=time.monotonic):
        super().__init__(parent)
        self._run_tool, self._key, self._url, self._clock = run_tool, key, url, clock
        self._source, self._sink = source, sink
        self._socket = self._conversation = None
        self._heard = bytearray()
        self._held = False
        self._mode = "hold"
        self._spoke = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    @property
    def active(self) -> bool:
        return self._conversation is not None

    def start(self, backend: str, mode: str, declarations: list, instructions: str) -> None:
        if self.active:
            return
        key = self._key("openai")
        if not key:
            self.failed.emit(tr("Manca la chiave OpenAI: registrala nelle impostazioni dell'assistente."))
            return
        from PySide6.QtWebSockets import QWebSocket

        self._mode, self._held, self._heard = mode, False, bytearray()
        self._source = self._source or Microphone()
        self._sink = self._sink or Speaker()
        self._start = live.start(backend, live.VOICE, declarations, instructions)
        try:
            self._sink.start()
            self._source.start(self._microphone)
        except OSError as exc:
            self._sink.stop()
            self.failed.emit(tr("Audio non disponibile: {0}. Controlla i dispositivi e il permesso del microfono.",
                                str(exc)))
            return
        socket = self._socket = QWebSocket(parent=self)
        self._conversation = live.Conversation(lambda m: socket.sendTextMessage(json.dumps(m)), self._run_tool,
                                               self._on)
        socket.connected.connect(lambda: socket.sendTextMessage(json.dumps(self._start)))
        socket.textMessageReceived.connect(self._message)
        socket.disconnected.connect(lambda: self._lost(socket))
        socket.errorOccurred.connect(lambda _e: self._lost(socket))
        self._spoke = self._clock()
        self._timer.start(50)
        self.state.emit("connecting")
        request = QNetworkRequest(QUrl(self._url))
        request.setRawHeader(b"Authorization", f"Bearer {key}".encode())
        socket.open(request)

    def hold(self, held: bool) -> None:
        if not self.active or self._mode != "hold" or held == self._held:
            return
        self._held = held
        if held:
            self._sink.clear()  # the person speaks over Jarvis: it stops at once
            self._spoke = self._clock()
            self.state.emit("hearing")
        else:
            self.state.emit("listening")

    def set_mode(self, mode: str) -> None:
        self._mode, self._held = mode, False

    def stop(self) -> None:
        if not self.active:
            return
        conversation, socket = self._conversation, self._socket
        self._conversation = self._socket = None
        self._timer.stop()
        self._source.stop()
        self._sink.stop()
        if socket.state() == QAbstractSocket.SocketState.ConnectedState:
            conversation.close()
        else:
            conversation._closed = True
        socket.close()
        socket.deleteLater()
        self.state.emit("off")

    def _lost(self, socket) -> None:
        if socket is not self._socket:  # closed by us
            return
        why = socket.closeReason() or socket.errorString()
        self.stop()
        self.failed.emit(tr("Il collegamento con OpenAI si è chiuso: {0}. Controlla la rete e la chiave.", why))

    def _microphone(self, pcm: bytes) -> None:
        if not self.active:
            return
        if self._mode == "hold" and not self._held:
            pcm = bytes(len(pcm))  # silence: the model needs the stream to know the turn is over
        self._heard += pcm
        while len(self._heard) >= CHUNK:
            self._conversation.audio(bytes(self._heard[:CHUNK]))
            del self._heard[:CHUNK]

    def _message(self, text: str) -> None:
        if not self.active:
            return
        try:
            event = json.loads(text)
        except ValueError:
            return
        self._conversation.receive(event)

    def _on(self, kind: str, value) -> None:
        if kind == "started":
            self.state.emit("listening")
        elif kind == "audio":
            if not self._held:
                self._sink.play(value)
        elif kind in ("heard", "said"):
            self._spoke = self._clock()
            self.state.emit("hearing" if kind == "heard" else "speaking")
            self.text.emit("tu" if kind == "heard" else "jarvis", value)
        elif kind == "working":
            self._spoke = self._clock()
            self.state.emit("working")
        elif kind == "error":
            self.failed.emit(f"OpenAI: {value}")
        elif kind == "closed":
            self.stop()
            if value and value != "close_requested":
                self.failed.emit(tr("OpenAI ha chiuso la conversazione ({0}).", value))

    def _tick(self) -> None:
        if not self.active:
            return
        self._conversation.pump()
        if self._clock() - self._spoke > SILENCE:
            self.stop()
