"""Jarvis in the window: the socket to GPT-Live, the microphone and the speaker (:mod:`..assistant.live` speaks the
protocol). Qt only: the pane's controls are in :mod:`.assistant_pane`."""
from __future__ import annotations

import json
import logging
import sys
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QAbstractSocket, QNetworkRequest

from ..assistant import keys, live
from .i18n import tr

log = logging.getLogger(__name__)

CHUNK = live.RATE * 2 // 10  # 100 ms
SILENCE = 300  # seconds without a word before Jarvis stops
CONNECT = 15  # seconds for OpenAI to say the session started
NOTHING = 5  # seconds of a microphone that gives only zeros before it is said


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


_KINDS = {"int16": ("int16", 32767), "int32": ("int32", 2147483647), "float": ("float32", 1.0),
          "uint8": ("uint8", 127)}


def to_pcm(data: bytes, channels: int, kind: str) -> bytes:
    """A device's frames as mono PCM 16 bit (same rate)."""
    if channels == 1 and kind == "int16":
        return data
    import numpy as np

    dtype, full = _KINDS[kind]
    x = np.frombuffer(data, dtype).astype(np.float64)
    if kind == "uint8":
        x -= 128
    x = x[:len(x) // channels * channels].reshape(-1, channels).mean(axis=1)
    return np.clip(x / full * 32767, -32768, 32767).astype(np.int16).tobytes()


def from_pcm(pcm: bytes, channels: int, kind: str) -> bytes:
    """Mono PCM 16 bit as a device's frames."""
    if channels == 1 and kind == "int16":
        return pcm
    import numpy as np

    dtype, full = _KINDS[kind]
    x = np.frombuffer(pcm, np.int16).astype(np.float64) / 32767 * full
    if kind == "uint8":
        x += 128
    return np.repeat(x, channels).astype(dtype).tobytes()


class Whole:
    """Only whole frames: what is left of a piece waits for the next, or every later sample would shift."""

    def __init__(self):
        self._rest = b""

    def __call__(self, data: bytes, size: int) -> bytes:
        data = self._rest + data
        n = len(data) // size * size
        self._rest = data[n:]
        return data[:n]


def _format(device):
    """(format, channels, kind): mono PCM 16 bit at 24 kHz, else the device's preferred one, converted on the way."""
    from PySide6.QtMultimedia import QAudioFormat

    wanted = QAudioFormat()
    wanted.setSampleRate(live.RATE)
    wanted.setChannelCount(1)
    wanted.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    if device.isFormatSupported(wanted):
        return wanted, 1, "int16"
    form = device.preferredFormat()
    kinds = {QAudioFormat.SampleFormat.Int16: "int16", QAudioFormat.SampleFormat.Int32: "int32",
             QAudioFormat.SampleFormat.Float: "float", QAudioFormat.SampleFormat.UInt8: "uint8"}
    if form.sampleFormat() not in kinds:
        raise OSError(tr("formato audio del dispositivo non supportato"))
    return form, form.channelCount(), kinds[form.sampleFormat()]


def resample(pcm: bytes, rate_in: int, rate_out: int) -> bytes:
    if rate_in == rate_out or not pcm:
        return pcm
    import numpy as np

    x = np.frombuffer(pcm, np.int16)
    n = int(round(len(x) * rate_out / rate_in))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.int16).tobytes()


class Gate:
    """Always listening: what goes to the model is silence until somebody really speaks, so that a knock or the
    room's noise does not cut Jarvis short. The level of the room is learnt as it goes; while Jarvis speaks a voice
    has to be louder and longer (the loudspeakers feed the microphone)."""

    def __init__(self):
        self._floor, self._waiting, self._open = 200.0, [], 0

    def __call__(self, pcm: bytes, speaking: bool) -> bytes:
        import numpy as np

        x = np.frombuffer(pcm, np.int16).astype(np.float64)
        level = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
        need = max(2500.0, self._floor * 6) if speaking else max(700.0, self._floor * 3)
        if level >= need:
            if self._open:
                self._open = 5  # half a second of pause stays inside the sentence
                return pcm
            self._waiting.append(pcm)
            if len(self._waiting) < (3 if speaking else 2):
                return bytes(len(pcm))
            out, self._waiting, self._open = b"".join(self._waiting), [], 5
            return out
        self._waiting = []
        self._floor += (level - self._floor) * 0.05
        if self._open:
            self._open -= 1
            return pcm
        return bytes(len(pcm))


def _broken(error) -> bool:
    """Whether a device's ``error()`` says something went wrong. By name: in PySide 6.12 the value it gives
    (``QtAudio.Error.NoError``) is not equal to ``QAudio.Error.NoError``."""
    return error.name != "NoError"


class Microphone:
    def __init__(self):
        self._source = None

    def start(self, feed) -> None:
        from PySide6.QtMultimedia import QAudioSource, QMediaDevices

        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            raise OSError(tr("nessun microfono collegato"))
        form, channels, kind = _format(device)
        self._source = QAudioSource(device, form)
        stream = self._source.start()
        if stream is None or _broken(self._source.error()):
            raise OSError(tr("il microfono non si apre"))
        whole, size = Whole(), max(1, form.bytesPerFrame())
        stream.readyRead.connect(lambda: feed(resample(to_pcm(whole(bytes(stream.readAll()), size), channels, kind),
                                                       form.sampleRate(), live.RATE)))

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
        self._rate, self._channels, self._kind = live.RATE, 1, "int16"

    def start(self) -> None:
        from PySide6.QtMultimedia import QAudioSink, QMediaDevices

        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            raise OSError(tr("nessun altoparlante"))
        form, self._channels, self._kind = _format(device)
        self._rate, self._frame = form.sampleRate(), max(1, form.bytesPerFrame())
        self._sink = QAudioSink(device, form)
        self._stream = self._sink.start()
        if self._stream is None or _broken(self._sink.error()):
            raise OSError(tr("l'altoparlante non si apre"))
        self._timer.start(20)

    def play(self, pcm: bytes) -> None:
        self._buffer.add(pcm)

    def clear(self) -> None:
        self._buffer.clear()

    def _write(self) -> None:
        if self._stream is None:
            return
        free = self._sink.bytesFree() // self._frame * live.RATE // self._rate * 2
        piece = self._buffer.take(free)
        if piece:
            self._stream.write(from_pcm(resample(piece, live.RATE, self._rate), self._channels, self._kind))

    def stop(self) -> None:
        self._timer.stop()
        self._buffer.clear()
        if self._sink is not None:
            self._sink.stop()
            self._sink = self._stream = None


def _permission(parent, then) -> None:
    """``then(allowed)`` once the system has said whether the microphone may be used. Only the packaged Mac app is
    asked: a program run by a Python without the usage description is told "denied" whatever the truth (there the
    silent microphone is noticed by the session)."""
    if sys.platform != "darwin" or not getattr(sys, "frozen", False):
        return then(True)
    from PySide6.QtCore import QCoreApplication, QMicrophonePermission, Qt

    app, wanted = QCoreApplication.instance(), QMicrophonePermission()
    status = app.checkPermission(wanted)
    if status == Qt.PermissionStatus.Undetermined:
        return app.requestPermission(wanted, parent,
                                     lambda p: then(p.status() == Qt.PermissionStatus.Granted))
    then(status == Qt.PermissionStatus.Granted)


class LiveSession(QObject):
    """One conversation at a time. ``state``: connecting, listening, speaking, hearing, working, off; ``text``:
    ("tu" or "jarvis", the next piece); ``failed``: a sentence saying what happened and what to do."""

    state = Signal(str)
    text = Signal(str, str)
    failed = Signal(str)

    def __init__(self, run_tool, parent=None, source=None, sink=None, url: str = live.URL, key=keys.get_key,
                 clock=time.monotonic, permission=_permission):
        super().__init__(parent)
        self._run_tool, self._key, self._url, self._clock = run_tool, key, url, clock
        self._source, self._sink = source, sink
        self._permission = permission
        self._asking = False
        self._gate = Gate()
        self._voice_until = 0.0  # Jarvis's voice is being played until then
        self._state = "off"
        self.state.connect(self._remember)
        self._began = 0.0
        self._ready = self._heard_something = self._told = False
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

    def _remember(self, state: str) -> None:
        self._state = state

    def start(self, backend: str, mode: str, declarations: list, instructions: str) -> None:
        if self.active or self._asking:
            return

        def then(allowed: bool) -> None:
            self._asking = False
            if not allowed:
                self.failed.emit(tr("Il microfono non è permesso: consentilo in Impostazioni di Sistema > Privacy e "
                                    "sicurezza > Microfono (Privacy), poi riprova."))
                return
            self._open(backend, mode, declarations, instructions)

        self._asking = True
        self._permission(self, then)

    def _open(self, backend: str, mode: str, declarations: list, instructions: str) -> None:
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
        except (OSError, ImportError) as exc:  # ImportError: Qt's audio lacks a library of the system (Linux)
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
        self._spoke = self._began = self._clock()
        self._ready = self._heard_something = self._told = False
        self._gate, self._voice_until = Gate(), 0.0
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
        if not self._heard_something and pcm.count(0) != len(pcm):
            self._heard_something = True
        if self._mode == "hold" and not self._held:
            pcm = bytes(len(pcm))  # silence: the model needs the stream to know the turn is over
        self._heard += pcm
        while len(self._heard) >= CHUNK:
            piece = bytes(self._heard[:CHUNK])
            del self._heard[:CHUNK]
            if self._mode == "always":
                piece = self._gate(piece, self._clock() < self._voice_until)
            for start in range(0, len(piece), CHUNK):
                self._conversation.audio(piece[start:start + CHUNK])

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
            self._ready, self._began = True, self._clock()
            self.state.emit("listening")
        elif kind == "audio":
            if not self._held:
                self._sink.play(value)
                if value.count(0) < len(value) * 0.9:  # a voice, not the silence of the stream
                    self._voice_until = self._clock() + 0.6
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
        now = self._clock()
        if not self._ready:
            if now - self._began > CONNECT:
                self.stop()
                self.failed.emit(tr("OpenAI non risponde: controlla la rete e riprova."))
            return
        if not self._heard_something and not self._told and now - self._began > NOTHING:
            self._told = True
            self.failed.emit(tr("Dal microfono non arriva niente: controlla che sia quello giusto e che il sistema "
                                "permetta di usarlo."))
        if now - self._spoke > SILENCE:
            self.stop()
            self.failed.emit(tr("Jarvis si è chiuso dopo cinque minuti di silenzio."))
        elif self._state in ("speaking", "hearing") and not self._held and now - self._spoke > 1.5:
            self.state.emit("listening")
