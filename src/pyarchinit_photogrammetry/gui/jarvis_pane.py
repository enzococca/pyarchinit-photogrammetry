"""The controls of Jarvis in the Assistente pane: the button, the way of talking, the model; the conversation is
written in the pane's chat, and actions go through the pane's own cards (:meth:`AssistantPane.act`)."""
from __future__ import annotations

import html
import logging
import threading
import time
import weakref

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, Signal
from PySide6.QtGui import QImage, QTextCursor
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QWidget

from ..assistant import facts, live
from ..assistant.knowledge import default_index
from . import i18n
from .i18n import tr
from .icons import icon
from .jarvis_live import LiveSession

log = logging.getLogger(__name__)

STATES = {"connecting": "Mi collego...", "listening": "Jarvis ascolta", "hearing": "Ti ascolto",
          "speaking": "Jarvis parla", "working": "Ci sta lavorando...", "off": ""}
NOTICE = ("Jarvis manda a OpenAI l'audio della stanza e ciò che legge del progetto, così com'è (nomi, testi, "
          "coordinate, nomi dei file), e si paga a consumo sulla tua chiave: circa 0,05 $ al minuto più il modello "
          "che ragiona. Premi ancora Jarvis per avviarlo.")


class JarvisBar(QWidget):
    _shot = Signal(object)  # ask the interface thread for a picture: a list to fill and an event

    def __init__(self, pane):
        super().__init__(pane)
        self.pane = pane
        self.make_session = LiveSession
        self.session = None
        self._doc = None
        self._ask = False
        self._speaker = None  # who the last piece of the conversation was of
        self._acting = False
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.button = QPushButton(icon("run"), "Jarvis")
        self.button.setToolTip(tr("Parla con il progetto (OpenAI GPT-Live)"))
        self.button.clicked.connect(self.toggle)
        self.talk = QPushButton(tr("Tieni per parlare"))
        self.talk.pressed.connect(lambda: self.session.hold(True))
        self.talk.released.connect(lambda: self.session.hold(False))
        self.mode = QComboBox()
        self.mode.addItem(tr("A tasto"), "hold")
        self.mode.addItem(tr("Sempre in ascolto"), "always")
        self.mode.activated.connect(self._mode_chosen)
        self.backend = QComboBox()
        self.backend.setToolTip(tr("Il modello che ragiona per Jarvis"))
        for name in live.BACKENDS:
            self.backend.addItem(name, name)
        self.backend.activated.connect(lambda _i: pane._settings().setValue("jarvis/model",
                                                                            self.backend.currentData()))
        self.reply = QComboBox()
        self.reply.setToolTip(tr("La lingua in cui Jarvis risponde, qualunque lingua tu parli"))
        for code, names in live.LANGUAGES.items():
            self.reply.addItem(names[2], code)
        self.reply.activated.connect(lambda _i: pane._settings().setValue("jarvis/reply", self.reply.currentData()))
        self.ask = QCheckBox(tr("Chiedi conferma"))
        self.ask.setToolTip(tr("Spento: Jarvis esegue subito ciò che gli chiedi (gli script del modello restano da "
                               "confermare). Acceso: come l'assistente scritto."))
        self.ask.setChecked(pane._settings().value("jarvis/ask", False, type=bool))
        self.ask.toggled.connect(lambda on: pane._settings().setValue("jarvis/ask", on))
        self.state = QLabel()
        for w in (self.button, self.talk, self.mode, self.backend, self.reply, self.ask):
            row.addWidget(w)
        row.addWidget(self.state, 1)
        s = pane._settings()
        self.mode.setCurrentIndex(max(0, self.mode.findData(s.value("jarvis/mode", "hold"))))
        self.backend.setCurrentIndex(max(0, self.backend.findData(s.value("jarvis/model", live.BACKENDS[0]))))
        self.reply.setCurrentIndex(max(0, self.reply.findData(s.value("jarvis/reply", i18n.current()))))
        self._shot.connect(self._grab, Qt.ConnectionType.QueuedConnection)
        self._show_state("off")

    @property
    def active(self) -> bool:
        return self.session is not None and self.session.active

    def _line(self, text: str) -> None:
        self.pane._paragraph(f"<p><i>{html.escape(text)}</i></p>")
        self._speaker = None

    def toggle(self) -> None:
        if self.active:
            return self.stop()
        if self.pane.busy:
            return self._line(tr("Aspetta la fine della domanda scritta, poi avvia Jarvis."))
        settings = self.pane._settings()
        if not settings.value("jarvis/noticed", False, type=bool):
            settings.setValue("jarvis/noticed", True)
            return self._line(tr(NOTICE))
        doc = self._doc = self.pane._main.doc
        if doc is None:
            return self._line(tr("Apri prima un progetto."))
        language = i18n.current()
        declarations, plugins = live.tools(doc, language)
        if self.session is None:
            self.session = self.make_session(self._run_tool)
            self.session.state.connect(self._show_state)
            self.session.text.connect(self._said)
            self.session.failed.connect(self._line)
        self._plugins, self._language = plugins, language
        self._ask = self.ask.isChecked()
        self.session.start(self.backend.currentData(), self.mode.currentData(), declarations,
                           live.instructions(language, self.reply.currentData()))

    def stop(self) -> None:
        if self.session is not None:
            self.session.stop()

    def project_changed(self) -> None:
        self.stop()

    def _mode_chosen(self, _index: int) -> None:
        self.pane._settings().setValue("jarvis/mode", self.mode.currentData())
        if self.active:
            self.session.set_mode(self.mode.currentData())
        self._show_state("listening" if self.active else "off")
        if self.mode.currentData() == "always":
            self._line(tr("Usa le cuffie: con le casse Jarvis sentirebbe la propria voce."))

    def _show_state(self, state: str) -> None:
        self.state.setText(tr(STATES.get(state, "")) if state != "off" else "")
        on = state != "off"
        self.button.setText(tr("Ferma Jarvis") if on else "Jarvis")
        self.talk.setVisible(on and self.mode.currentData() == "hold")
        self.ask.setEnabled(not on)
        self.reply.setEnabled(not on)
        self.backend.setEnabled(not on)
        if not on and self._acting:
            self.pane._stop_action()  # a card of Jarvis's waiting or running stops with it

    def _said(self, who: str, piece: str) -> None:
        if who != self._speaker:
            self._speaker = who
            name = tr("Tu") if who == "tu" else "Jarvis"
            self.pane._paragraph(f"<p><b>{name}:</b> {html.escape(piece.lstrip())}</p>")
        else:
            cursor = self.pane._end()
            cursor.insertText(piece)
        self.pane.chat.moveCursor(QTextCursor.MoveOperation.End)

    # ------------------------------------------------------------------ tools (in the conversation's thread)
    def _run_tool(self, name: str, arguments) -> dict:
        doc = self._doc
        if self.pane._main.doc is not doc:
            return {"error": "il progetto aperto è cambiato: la conversazione va riavviata"}
        if name == "foto":
            return self._photo()

        def act(action, args):
            if threading.current_thread() is threading.main_thread():
                return {"error": "actions are asked from the conversation's thread"}
            self._acting = True
            try:
                chunk = doc.chunk
                where = (weakref.ref(doc), chunk.key if chunk is not None else None,
                         chunk.label if chunk is not None else None)  # the project of the conversation
                return self.pane.act(action, args, cancelled=lambda: not self.active, where=where,
                                     mode=None if self._ask else "spoken")
            finally:
                self._acting = False

        return facts.run_tool(name, arguments, doc, default_index(self._language), act=act, plugins=self._plugins)

    def _photo(self) -> dict:
        out, done = [], threading.Event()
        self._shot.emit((out, done))
        done.wait(10)
        return {"salvata": out[0]} if out else {"error": "non riesco a fotografare la vista"}

    def _grab(self, box) -> None:
        out, done = box
        try:
            widget = self.pane._main.tabs.currentWidget()
            widget = getattr(widget, "canvas", widget)
            if hasattr(widget, "grab_array"):
                rgb = widget.grab_array().copy(order="C")
                image = QImage(rgb.data, rgb.shape[1], rgb.shape[0], 3 * rgb.shape[1], QImage.Format.Format_RGB888)
            else:
                image = widget.grab().toImage()
            data = QByteArray()
            buffer = QBuffer(data)
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            image.save(buffer, "PNG")
            folder = self._doc.files_dir / "jarvis"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"vista-{time.strftime('%Y%m%d-%H%M%S')}.png"
            path.write_bytes(bytes(data))
            out.append(path.name)
        except Exception:  # noqa: BLE001 - said to the model, the window stays as it is
            log.warning("jarvis: the view was not saved", exc_info=True)
        finally:
            done.set()
