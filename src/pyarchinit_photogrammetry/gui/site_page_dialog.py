"""The window *Pagina iniziale* of the pane *Pubblica sul web*: the page that presents the site
(:mod:`..io.site_page`) filled in by hand - texts, images and colours, surveys, people, logos and contacts - in the
languages of the site.

Nothing is written in the project before OK: the images chosen here are cleaned into a temporary folder and copied into
the project with OK (:meth:`SitePageDialog.accept`); the ones the page no longer uses are removed by the caller, once
the project is saved. *Anteprima* writes the page alone (:func:`..io.site.preview_page`) in the same temporary folder and
serves it on this computer until the window closes."""
from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QImageReader, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QDialog, QDialogButtonBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QPushButton,
                               QRadioButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget)

from ..io import site, site_page
from .dialogs import choice, message
from .i18n import NO_TRANSLATE, engine, tr
from .icons import PALETTE, icon

NO_IMAGE, LOST_IMAGE = "Nessuna immagine", "File non trovato: scegli di nuovo l'immagine"
NOTES = 3  # lines of what the preview left out shown in the window: the others in the tooltip
log = logging.getLogger("pyarchinit_photogrammetry.gui")


def _language_names() -> dict[str, str]:
    return {"it": tr("Italiano"), "en": tr("Inglese")}


def _card_names() -> dict[str, str]:
    """The entries of *Esplora* (:data:`..io.site_page.SECTIONS`)."""
    return {"plan": tr("Mappa"), "3d": tr("Modello 3D"), "sections": tr("Prospetti e sezioni"),
            "looks": tr("Ipotesi ricostruttive")}


def _note(text: str = "", red: bool = False, kind=QLabel) -> QLabel:
    """A line of explanation under a field."""
    label = kind(text)
    label.setWordWrap(True)
    label.setStyleSheet(f"color: {PALETTE['red' if red else 'grey']};")
    return label


def _mark(edit: QLineEdit, wrong: bool) -> None:
    """``edit`` in red while what it holds cannot be shown on the page."""
    edit.setProperty("wrong", wrong)
    edit.setStyleSheet(f"QLineEdit {{ border: 1px solid {PALETTE['red']}; }}" if wrong else "")


class _Whole(QLabel):
    """A note of the window, outside what scrolls: never lower than its lines at the width it has. The layout of a
    window counts a text that wraps at the width it would like, and the lines more were taken from the tabs."""

    def _fit(self) -> None:
        self.setMinimumHeight(self.heightForWidth(self.width()) if self.text() else 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._fit()

    def setText(self, text: str) -> None:
        super().setText(text)
        self._fit()


class _Content(QWidget):
    """What a tab holds: never lower than the height it prefers. The least one of a layout is too low: the minimum
    heights of the theme count the text of a field without its border."""

    def minimumSizeHint(self) -> QSize:
        return QSize(super().minimumSizeHint().width(), self.sizeHint().height())


class _Scrolled(QScrollArea):
    """``content`` at the height it needs, scrolled when the window is lower: in a layout of its own a tab too full for
    the window squeezed its rows under their pictures and buttons, with the larger fonts of another system. The window
    is as wide as the content, up to ``WIDEST``, beyond which it is scrolled that way too."""

    WIDEST = 1180  # with the margins of the window, in a screen 1280 wide
    LOWEST = 120  # room to work in it, whatever the font

    def __init__(self, content: QWidget):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidget(content)
        self.viewport().setAutoFillBackground(False)  # the background of the tab
        content.setAutoFillBackground(False)

    def _width(self, content: int) -> int:
        return min(content + self.verticalScrollBar().sizeHint().width(), self.WIDEST)

    def minimumSizeHint(self) -> QSize:
        return QSize(self._width(self.widget().minimumSizeHint().width()),
                     max(self.fontMetrics().lineSpacing() * 8, self.LOWEST))

    def sizeHint(self) -> QSize:
        hint = self.widget().sizeHint()
        return QSize(self._width(hint.width()), hint.height()).expandedTo(self.minimumSizeHint())


class _Editor(QPlainTextEdit):
    """A text of ``lines``: it asks for them, not for the height Qt gives any editor, and takes what is free."""

    def __init__(self, lines: int):
        super().__init__()
        self.setTabChangesFocus(True)
        self.ensurePolished()  # the font of the program
        self.setMinimumHeight(self.fontMetrics().lineSpacing() * lines + 14)

    def sizeHint(self) -> QSize:
        return QSize(super().sizeHint().width(), self.minimumHeight())


class _Text:
    """A text in the languages shown, an editor each (``edits``): of one line, or of ``lines``. What is not touched
    comes back as it was stored, the text of a language not shown too."""

    def __init__(self, languages, changed, lines: int = 1):
        self.stored = {lang: "" for lang in site_page.LANGUAGES}
        self.loaded: dict[str, str] = {}
        self.edits: dict[str, QLineEdit | QPlainTextEdit] = {}
        for lang in languages:
            e = QLineEdit() if lines == 1 else _Editor(lines)
            e.textChanged.connect(lambda *_a, lang=lang: changed(self.read(lang)))
            self.edits[lang] = e
        self.load(self.stored)

    def read(self, lang: str) -> str:
        e = self.edits[lang]
        return e.text() if isinstance(e, QLineEdit) else e.toPlainText()

    def load(self, value: dict) -> None:
        self.stored = dict(value)
        for lang, e in self.edits.items():
            e.blockSignals(True)  # not typed by the user
            (e.setText if isinstance(e, QLineEdit) else e.setPlainText)(value[lang])
            e.blockSignals(False)
            self.loaded[lang] = self.read(lang)

    def value(self) -> dict:
        return {lang: self.read(lang) if lang in self.edits and self.read(lang) != self.loaded[lang] else text
                for lang, text in self.stored.items()}


class _Image(QWidget):
    """An image of the page: its picture, *Scegli...*, *Togli* and, with ``view``, *Usa la vista 3D*."""

    changed = Signal()

    def __init__(self, dialog: "SitePageDialog", size: tuple[int, int], view: bool = False, beside: bool = False):
        super().__init__()
        self.dialog, self.name = dialog, ""
        lay = (QHBoxLayout if beside else QVBoxLayout)(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.picture = QLabel()
        self.picture.ensurePolished()  # the font of the program
        metrics = self.picture.fontMetrics()
        words = max(metrics.boundingRect(0, 0, size[0] - 12, 0, Qt.TextFlag.TextWordWrap, text).height()
                    for text in (tr(NO_IMAGE), tr(LOST_IMAGE)))
        self.picture.setFixedSize(size[0], max(size[1], words + 8))  # what it says without an image is never cut
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setWordWrap(True)
        self.picture.setFrameShape(QFrame.Shape.StyledPanel)
        lay.addWidget(self.picture)
        self.b_choose = QPushButton(icon("folder"), tr("Scegli..."))
        self.b_choose.setToolTip(tr("Un JPEG, un PNG o un WebP: ne viene fatta una copia senza i dati nascosti della "
                                    "foto (posizione, fotocamera)"))
        self.b_choose.clicked.connect(lambda: dialog.choose_image(self))
        self.b_remove = QPushButton(icon("remove"), tr("Togli"))
        self.b_remove.clicked.connect(lambda: dialog.set_image(self, ""))
        self.b_view = None
        buttons = QGridLayout()
        buttons.addWidget(self.b_choose, 0, 0)
        buttons.addWidget(self.b_remove, 0, 1)
        if view:
            self.b_view = QPushButton(icon("view3d"), tr("Usa la vista 3D"))
            self.b_view.setEnabled(dialog.frame is not None)
            self.b_view.setToolTip(tr("Prende quello che la vista 3D mostra adesso, senza camere, marker, barre di "
                                      "scala e regione") if dialog.frame is not None
                                   else dialog.frame_why)
            self.b_view.clicked.connect(lambda: dialog.take_view(self))
            buttons.addWidget(self.b_view, 1, 0, 1, 2)
        for b in (self.b_choose, self.b_remove, self.b_view):
            if b is not None:
                b.setAutoDefault(False)
        buttons.setRowStretch(2, 1)
        lay.addLayout(buttons)
        lay.addStretch(1)
        self.set("")

    def set(self, name: str) -> None:
        self.name = name
        self.b_remove.setEnabled(bool(name))
        self.picture.setPixmap(QPixmap())
        if not name:
            self.picture.setText(tr(NO_IMAGE))
            return
        reader = QImageReader(str(self.dialog.image_path(name)))
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(size.scaled(self.picture.size() - QSize(4, 4), Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        if image.isNull():
            self.picture.setText(tr(LOST_IMAGE))
        else:
            self.picture.setPixmap(QPixmap.fromImage(image))


class _Items(_Content):
    """A list in the order of the page - the people, or the logos of institutions - with the form of the one chosen:
    ``items`` are those of the content of the page, changed as they are typed."""

    def __init__(self, dialog: "SitePageDialog", kind: str, items: list[dict]):
        super().__init__()
        self.dialog, self.kind = dialog, kind
        self.blank = site_page.normalise({kind: [{}]})[kind][0]
        self.items = [dict(x) for x in items]
        self._loading = False
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setFixedWidth(270)
        self.list.currentRowChanged.connect(self._load)
        left.addWidget(self.list, 1)
        buttons = QGridLayout()
        self.b_add = QPushButton(icon("add"), tr("Aggiungi"))
        self.b_remove = QPushButton(icon("remove"), tr("Togli"))
        self.b_up = QPushButton(tr("Su"))
        self.b_down = QPushButton(tr("Giù"))
        for n, (b, slot) in enumerate(((self.b_add, self.add), (self.b_remove, self.remove),
                                       (self.b_up, lambda: self.move(-1)), (self.b_down, lambda: self.move(1)))):
            b.setAutoDefault(False)
            b.clicked.connect(lambda _on=False, slot=slot: slot())
            buttons.addWidget(b, n // 2, n % 2)
        left.addLayout(buttons)
        lay.addLayout(left)
        self.form = QWidget()
        form = QGridLayout(self.form)
        form.setContentsMargins(12, 0, 0, 0)
        form.setColumnStretch(1, 1)
        self.fields: dict = {}

        def row(title: str, widget: QWidget) -> None:
            n = form.rowCount()
            form.addWidget(QLabel(title), n, 0, Qt.AlignmentFlag.AlignTop if isinstance(widget, _Image) else
                           Qt.AlignmentFlag.AlignVCenter)
            form.addWidget(widget, n, 1)

        def line(key: str, title: str) -> None:
            e = QLineEdit()
            e.textChanged.connect(lambda text, key=key: self._typed(key, text))
            self.fields[key] = e
            row(title, e)

        line("name", tr("Nome"))
        if kind == "people":
            role = self.fields["role"] = _Text(dialog.languages, lambda text: self._typed("role", text))
            for lang, e in role.edits.items():
                row(tr("Ruolo") + (f" ({_language_names()[lang]})" if len(role.edits) > 1 else ""), e)
            line("institution", tr("Istituzione"))
        line("link", tr("Collegamento"))
        self.fields["link"].setPlaceholderText(tr("facoltativo: https://... o mailto:..."))
        self.link_note = _note(tr("Il collegamento deve iniziare con https:// o mailto:, altrimenti resta fuori dalla "
                                  "pagina."), red=True)
        form.addWidget(self.link_note, form.rowCount(), 1)
        self.image_key = "photo" if kind == "people" else "image"
        image = self.fields[self.image_key] = _Image(dialog, (150, 150) if kind == "people" else (220, 100),
                                                     beside=True)
        image.changed.connect(lambda: self._typed(self.image_key, image.name))
        row(tr("Fotografia") if kind == "people" else tr("Immagine"), image)
        form.setRowStretch(form.rowCount(), 1)
        lay.addWidget(self.form, 1)
        self._fill(0)

    # -------------------------------------------------------------- the list
    def _title(self, item: dict) -> str:
        return " ".join(item["name"].split()) or tr("(senza nome)")

    def _fill(self, row: int) -> None:
        """The list made again, the item ``row`` chosen."""
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems([self._title(x) for x in self.items])
        row = min(max(row, 0), len(self.items) - 1)
        self.list.setCurrentRow(row)
        self.list.blockSignals(False)
        self._load(row)

    def _load(self, row: int) -> None:
        """The form of the item ``row`` (-1: none)."""
        item = self.items[row] if 0 <= row < len(self.items) else self.blank
        self._loading = True
        for key, w in self.fields.items():
            if isinstance(w, _Image):
                w.set(item[key])
            elif isinstance(w, _Text):
                w.load(item[key])
            else:
                w.setText(item[key])
        self._loading = False
        self._check_link()
        self.form.setEnabled(item is not self.blank)
        self.b_remove.setEnabled(item is not self.blank)
        self.b_up.setEnabled(row > 0)
        self.b_down.setEnabled(0 <= row < len(self.items) - 1)

    def _check_link(self) -> None:
        wrong = not site_page.link_ok(self.fields["link"].text())
        _mark(self.fields["link"], wrong)
        self.link_note.setVisible(wrong)

    def _typed(self, key: str, content: str) -> None:
        row = self.list.currentRow()
        if self._loading or not 0 <= row < len(self.items):
            return
        w = self.fields[key]
        self.items[row][key] = w.value() if isinstance(w, _Text) else content
        if key == "name":
            self.list.item(row).setText(self._title(self.items[row]))
        if key == "link":
            self._check_link()
        self.dialog.typed(content)

    def add(self) -> None:
        self.items.append(site_page.normalise({self.kind: [{}]})[self.kind][0])
        self._fill(len(self.items) - 1)
        self.dialog.typed("")
        self.fields["name"].setFocus()

    def remove(self) -> None:
        row = self.list.currentRow()
        if 0 <= row < len(self.items):
            del self.items[row]
            self._fill(row)
            self.dialog.typed("")

    def move(self, step: int) -> None:
        row, to = self.list.currentRow(), self.list.currentRow() + step
        if 0 <= row < len(self.items) and 0 <= to < len(self.items):
            self.items[row], self.items[to] = self.items[to], self.items[row]
            self._fill(to)
            self.dialog.typed("")

    def value(self) -> list[dict]:
        """The items in their order, without those nothing was typed for."""
        return [x for x in self.items if x != self.blank]


class _Survey:
    """The line of a chunk in *Rilievi*: its date and its text. Until the user types another date, or clears it (the
    choice of showing none), it is that of the chunk as it is now, and nothing is stored: the page does the same."""

    def __init__(self, dialog: "SitePageDialog", chunk, stored: dict | None):
        self.key, self.stored = str(chunk.key), stored
        self.proposed = site.chunk_date(chunk) or ""
        self.date = QLineEdit((stored or {}).get("date", self.proposed))
        self.date.setPlaceholderText(tr("AAAA-MM-GG"))
        self.date.ensurePolished()
        self.date.setFixedWidth(max(110, self.date.fontMetrics().horizontalAdvance("AAAA-MM-GG") + 28))
        self.date.textChanged.connect(lambda text: (dialog.check_dates(), dialog.typed(text)))
        self.line = _Text(dialog.languages, dialog.typed)
        self.line.load({lang: (stored or {}).get(lang, "") for lang in site_page.LANGUAGES})

    def value(self) -> dict | None:
        """What to store: None when there is nothing, and nothing was."""
        date, line = self.date.text().strip(), self.line.value()
        if date != self.proposed or date == (self.stored or {}).get("date"):
            return {**line, "date": date}
        return line if self.stored is not None or any(v.strip() for v in line.values()) else None


class SitePageDialog(QDialog):
    """The content of the page of ``document`` (``document.meta["site_page"]``).

    ``options``: the choices of the pane (its ``languages`` are those shown; the others serve the preview); ``grab``
    gives the frame of the 3D view, None when there is none (``grab_why`` says why); ``save`` saves a project never
    saved, for the images, and returns whether it did; ``built``: the folder of the site built last."""

    folder = ""  # where the last image was chosen

    def __init__(self, document, options: dict, grab=None, grab_why: str = "", save=None, built=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Pagina iniziale del sito"))
        self.document, self.options = document, options
        self.frame, self.frame_why = grab, grab_why  # not ``grab``: a widget has its own
        self.save, self.built = save, built
        self.languages = [x for x in options.get("languages") or () if x in site_page.LANGUAGES] or \
            list(site_page.LANGUAGES)
        meta = document.meta or {}
        page = self.stored = site_page.normalise(meta.get(site_page.KEY))
        self._off = page["turned_off"]  # by the user, then or now
        self._tmp = tempfile.TemporaryDirectory(prefix="ppg_page_", ignore_cleanup_errors=True)
        self.work = Path(self._tmp.name)
        self._images = self.work / "images"
        self._images.mkdir()
        self._new: set[str] = set()  # the images chosen in this window
        self.server: site.Preview | None = None

        lay = QVBoxLayout(self)
        self.enabled = QCheckBox(tr("Il sito si apre su questa pagina"))
        self.enabled.setChecked(page["enabled"])
        self.enabled.setToolTip(tr("Spenta, il sito si apre sulla mappa e quello che è scritto qui resta nel progetto"))
        self.enabled.clicked.connect(self._enabled_clicked)
        lay.addWidget(self.enabled)
        self.language_note = _note(tr("Una casella vuota mostra il testo dell'altra lingua. Quello che è vuoto in "
                                      "tutte e due non compare sulla pagina."), kind=_Whole)
        self.language_note.setVisible(len(self.languages) > 1)
        lay.addWidget(self.language_note)
        self.tabs = QTabWidget()
        self.tabs.addTab(_Scrolled(self._texts_tab(page)), tr("Testi"))
        self.tabs.addTab(_Scrolled(self._images_tab(page)), tr("Immagini e colori"))
        self.tabs.addTab(self._surveys_tab(page), tr("Rilievi"))
        self.people = _Items(self, "people", page["people"])
        self.tabs.addTab(_Scrolled(self.people), tr("Persone"))
        self.tabs.addTab(_Scrolled(self._logos_tab(page)), tr("Loghi e contatti"))
        lay.addWidget(self.tabs, 1)
        self.note = _note(kind=_Whole)  # what the preview left out
        self.note.setProperty(NO_TRANSLATE, True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setStyleSheet(f"color: {PALETTE['amber']};")
        self.note.setVisible(False)
        lay.addWidget(self.note)
        lay.addWidget(_note(tr("Con la pagina diventano pubblici i nomi, le fotografie, i contatti e le date dei "
                               "rilievi scritti qui. I testi vanno online così come sono, compresi i luoghi."),
                            kind=_Whole))
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.b_preview = self.buttons.addButton(tr("Anteprima"), QDialogButtonBox.ButtonRole.ActionRole)
        self.b_preview.setIcon(icon("browser"))
        self.b_preview.setToolTip(tr("La pagina come sarà, nel browser: la vede solo questo computer, finché la "
                                     "finestra è aperta"))
        for b in self.buttons.buttons():
            b.setAutoDefault(False)
        self.b_preview.clicked.connect(lambda: self.preview())
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        self.resize(980, 690)
        self._opened, self._closed = self.page(), False

    # -------------------------------------------------------------- the tabs
    def _header(self, grid: QGridLayout, row: int, column: int) -> None:
        """The names of the languages over their columns, when there are two."""
        if len(self.languages) > 1:
            for n, lang in enumerate(self.languages):
                grid.addWidget(QLabel(f"<b>{_language_names()[lang]}</b>"), row, column + n)

    def _rows(self, grid: QGridLayout, page: dict, rows) -> None:
        """The texts ``rows`` (key, title, lines) of the page, a column a language."""
        self._header(grid, 0, 1)
        for key, title, lines in rows:
            text = self.texts[key] = _Text(self.languages, self.typed, lines)
            text.load(page[key])
            n = grid.rowCount()
            grid.addWidget(QLabel(title), n, 0, Qt.AlignmentFlag.AlignVCenter if lines == 1 else
                           Qt.AlignmentFlag.AlignTop)
            for c, e in enumerate(text.edits.values()):
                grid.addWidget(e, n, 1 + c)
                grid.setColumnStretch(1 + c, 1)
            grid.setRowStretch(n, 0 if lines == 1 else lines)

    def _texts_tab(self, page: dict) -> QWidget:
        tab = _Content()
        grid = QGridLayout(tab)
        self.texts: dict[str, _Text] = {}
        self._rows(grid, page, (("title", tr("Titolo"), 1), ("subtitle", tr("Sottotitolo"), 1),
                                ("description", tr("Descrizione"), 8), ("licence", tr("Licenza"), 2),
                                ("citation", tr("Come citare"), 2)))
        for e in self.texts["title"].edits.values():
            e.setPlaceholderText(tr("vuoto: il titolo del sito"))
        return tab

    def _images_tab(self, page: dict) -> QWidget:
        tab = _Content()
        lay = QVBoxLayout(tab)
        top = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(QLabel(f"<b>{tr('Immagine grande')}</b>"))
        self.hero = self._image(page["hero"], (290, 130), view=True, beside=True)
        left.addWidget(self.hero)
        self.hero_reconstruction = QCheckBox(tr("È un'ipotesi ricostruttiva"))
        self.hero_reconstruction.setToolTip(tr("Sotto l'immagine la pagina scrive che è un'ipotesi, non lo stato "
                                               "attuale"))
        self.hero_reconstruction.setChecked(page["hero_is_reconstruction"])
        self.hero_reconstruction.clicked.connect(lambda: self.typed(""))
        left.addWidget(self.hero_reconstruction)
        left.addStretch(1)
        top.addLayout(left, 3)
        right = QVBoxLayout()
        right.addWidget(QLabel(f"<b>{tr('Logo')}</b>"))
        self.logo = self._image(page["logo"], (150, 60), beside=True)
        right.addWidget(self.logo)
        right.addWidget(QLabel(f"<b>{tr('Colori')}</b>"))
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Sfondo:")))
        self.theme_light, self.theme_warm = QRadioButton(tr("Chiaro")), QRadioButton(tr("Caldo"))
        self._themes = QButtonGroup(self)
        for b, on in ((self.theme_light, page["theme"] == "light"), (self.theme_warm, page["theme"] == "warm")):
            self._themes.addButton(b)
            b.setChecked(on)
            b.clicked.connect(lambda: (self._show_colours(), self.typed("")))
            row.addWidget(b)
        row.addStretch(1)
        right.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Colore:")))
        self.accent = page["accent"]
        self.b_accent = QPushButton(tr("Scegli..."))
        self.b_accent.setAutoDefault(False)
        self.b_accent.clicked.connect(self._choose_accent)
        row.addWidget(self.b_accent)
        self.sample_box = QFrame()  # the background of the page, the button of the page on it
        self.sample_box.setObjectName("sample")
        box = QHBoxLayout(self.sample_box)
        box.setContentsMargins(14, 8, 14, 8)
        self.sample = QLabel(tr("Apri la mappa"))
        box.addWidget(self.sample)
        row.addWidget(self.sample_box)
        row.addStretch(1)
        right.addLayout(row)
        self.sample_note = _note(tr("Troppo chiaro: la pagina lo scurisce per leggerlo."))
        right.addWidget(self.sample_note)
        right.addStretch(1)
        top.addLayout(right, 2)
        lay.addLayout(top)
        lay.addWidget(QLabel(f"<b>{tr('Figure di «Esplora»')}</b>"))
        lay.addWidget(_note(tr("Senza una figura scelta, la mappa e i prospetti prendono quella del rilievo; il "
                               "modello 3D e le ipotesi restano senza. Compaiono solo le voci che il sito ha.")))
        row = QHBoxLayout()
        self.cards: dict[str, _Image] = {}
        for key, name in _card_names().items():
            column = QVBoxLayout()
            column.addWidget(QLabel(name))
            self.cards[key] = self._image(page["cards"].get(key, ""), (212, 94), view=True)
            column.addWidget(self.cards[key])
            row.addLayout(column)
        row.addStretch(1)
        lay.addLayout(row)
        self.view_note = _note(tr("«Usa la vista 3D» prende quello che la vista 3D mostra adesso: per un'altra veduta "
                                  "premi OK, gira il modello e riapri questa finestra.") if self.frame is not None else
                               tr("«Usa la vista 3D» è spento. {0}", self.frame_why))
        lay.addWidget(self.view_note)
        lay.addStretch(1)
        self._show_colours()
        return tab

    def _surveys_tab(self, page: dict) -> QWidget:
        tab, content = QWidget(), _Content()
        lay = QVBoxLayout(content)
        lay.addWidget(_note(tr("La data e una riga di testo per ogni rilievo. La data è quella del chunk o delle "
                               "sue foto, e la segue finché non ne scrivi un'altra (bastano l'anno, o l'anno e il "
                               "mese) o la cancelli. Le date che vedi qui vanno sulla pagina: per "
                               "tenerne fuori una, cancellala.")))
        grid = QGridLayout()
        grid.setColumnMinimumWidth(0, 180)
        grid.addWidget(QLabel(f"<b>{tr('Rilievo')}</b>"), 0, 0)
        grid.addWidget(QLabel(f"<b>{tr('Data')}</b>"), 0, 1)
        if len(self.languages) > 1:
            self._header(grid, 0, 2)
        else:
            grid.addWidget(QLabel(f"<b>{tr('Testo')}</b>"), 0, 2)
        self.surveys: list[_Survey] = []
        for n, ch in enumerate(self.document.chunks, 1):
            survey = _Survey(self, ch, page["surveys"].get(str(ch.key)))
            self.surveys.append(survey)
            label = QLabel(str(ch.label))  # a text of the user
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setProperty(NO_TRANSLATE, True)
            label.setWordWrap(True)
            label.setMaximumWidth(220)
            grid.addWidget(label, n, 0)
            grid.addWidget(survey.date, n, 1)
            for c, e in enumerate(survey.line.edits.values()):
                grid.addWidget(e, n, 2 + c)
                grid.setColumnStretch(2 + c, 1)
        lay.addLayout(grid)
        lay.addStretch(1)
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(_Scrolled(content), 1)
        self.date_note = _note(tr("Le date in rosso non sono valide e restano fuori dalla pagina: scrivi AAAA, "
                                  "AAAA-MM o AAAA-MM-GG."), red=True, kind=_Whole)
        self.date_note.setContentsMargins(9, 0, 9, 6)
        outer.addWidget(self.date_note)  # in sight wherever the rows are scrolled
        self.check_dates()
        return tab

    def _logos_tab(self, page: dict) -> QWidget:
        tab = _Content()
        lay = QVBoxLayout(tab)
        lay.addWidget(QLabel(f"<b>{tr('Loghi di istituzioni e finanziatori')}</b>"))
        self.logos = _Items(self, "logos", page["logos"])
        self.logos.layout().setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.logos, 1)
        lay.addWidget(QLabel(f"<b>{tr('Contatti')}</b>"))
        grid = QGridLayout()
        self._rows(grid, page, (("contacts", tr("Testo"), 3),))
        lay.addLayout(grid)
        return tab

    def _image(self, name: str, size: tuple[int, int], view: bool = False, beside: bool = False) -> _Image:
        image = _Image(self, size, view, beside)
        image.set(name)
        image.changed.connect(lambda: self.typed(image.name))
        return image

    # -------------------------------------------------------------- what the user does
    def _enabled_clicked(self, on: bool) -> None:
        self._off = not on

    def typed(self, content: str) -> None:
        """Something changed; the first ``content`` (a text, an image) turns the page on, unless the user turned it
        off."""
        if content.strip() and not self._off and not self.enabled.isChecked():
            self.enabled.setChecked(True)

    def check_dates(self) -> None:
        wrong = [not site_page.date_ok(s.date.text()) for s in self.surveys]
        for s, w in zip(self.surveys, wrong):
            _mark(s.date, w)
        self.date_note.setVisible(any(wrong))

    def _choose_accent(self) -> None:
        c = QColorDialog.getColor(QColor(self.accent), self, tr("Colore"),
                                  QColorDialog.ColorDialogOption.DontUseNativeDialog)
        if c.isValid():
            self.set_accent(c.name())

    def set_accent(self, colour: str) -> None:
        self.accent = colour.lower()
        self._show_colours()
        self.typed("")

    def _theme(self) -> str:
        return "light" if self.theme_light.isChecked() else "warm"

    def _show_colours(self) -> None:
        """The button of the page in its colours, on its background."""
        paper, accent, text = site_page.shown_colours(self._theme(), self.accent)
        self.sample_box.setStyleSheet(f"#sample {{ background: {paper}; border: 1px solid #c8c8c8; }}")
        self.sample.setStyleSheet(f"background: {accent}; color: {text}; font-weight: 600; padding: 7px 14px; "
                                  "border-radius: 4px;")
        self.sample_note.setVisible(accent != self.accent)

    # -------------------------------------------------------------- the images
    def image_path(self, name: str) -> Path:
        return (self._images if name in self._new else site_page.image_folder(self.document)) / name

    def set_image(self, image: _Image, name: str) -> None:
        image.set(name)
        image.changed.emit()

    def _has_folder(self) -> bool:
        """Whether the project has a place for the images: one never saved is offered to be."""
        if self.document.path is None:
            if choice(self, "question", tr("Pagina iniziale"),
                      tr("Il progetto non è ancora salvato. Le immagini della pagina si tengono accanto al progetto: "
                         "salvalo prima di sceglierle."), [tr("Salva il progetto")]) is None:
                return False
            try:
                if self.save is not None:
                    self.save()
            except Exception as exc:  # noqa: BLE001 - said: the window and what was typed stay
                log.error("Salvataggio non riuscito: %s", exc)
                message(self, "critical", tr("Pagina iniziale"), tr("Il progetto non è stato salvato: {0}", exc))
                return False
        return self.document.path is not None

    def choose_image(self, image: _Image) -> None:
        if not self._has_folder():
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("Scegli un'immagine"), SitePageDialog.folder,
                                              tr("Immagini (*.jpg *.jpeg *.png *.webp *.svg)"))  # an SVG is told why
        if path:
            SitePageDialog.folder = str(Path(path).parent)
            self.take(image, path)

    def take(self, image: _Image, path) -> None:
        """The file ``path`` as ``image``: a clean copy of it, or a message that says why not."""
        try:
            name = site_page.clean_copy(path, self._images)
        except (ValueError, OSError) as exc:
            message(self, "warning", tr("Pagina iniziale"), str(exc))
            return
        self._new.add(name)
        self.set_image(image, name)

    def take_view(self, image: _Image) -> None:
        """What the 3D view shows now as ``image``."""
        if self.frame is None or not self._has_folder():
            return
        import numpy as np
        from PIL import Image

        path = self.work / "view.png"
        try:
            Image.fromarray(np.ascontiguousarray(self.frame())[:, :, :3]).save(path)
        except Exception as exc:  # noqa: BLE001 - a view that cannot be grabbed
            log.warning("3D view not grabbed: %s", exc)
            message(self, "warning", tr("Pagina iniziale"), tr("La vista 3D non è stata presa: {0}", exc))
            return
        self.take(image, path)
        path.unlink(missing_ok=True)

    # -------------------------------------------------------------- the content
    def page(self) -> dict:
        """The content of the page as the window has it."""
        surveys = {s.key: s.value() for s in self.surveys}
        for ch in site_page.removed_chunks(self.document):  # kept: they can come back with Modifica > Annulla
            surveys.setdefault(str(ch.key), self.stored["surveys"].get(str(ch.key)))
        return site_page.normalise({
            "enabled": self.enabled.isChecked(), "turned_off": self._off,
            **{k: t.value() for k, t in self.texts.items()},
            "hero": self.hero.name, "hero_is_reconstruction": self.hero_reconstruction.isChecked(),
            "logo": self.logo.name, "accent": self.accent, "theme": self._theme(), "people": self.people.value(),
            "logos": self.logos.value(), "cards": {k: c.name for k, c in self.cards.items()},
            "surveys": {k: v for k, v in surveys.items() if v is not None}})

    def reject(self) -> None:
        """Cancel, Esc and the cross of the window: what was changed is thrown away only when the user says so."""
        if not self._closed and self.page() != self._opened and \
                choice(self, "question", tr("Pagina iniziale"),
                       tr("Buttare le modifiche? Quello che hai cambiato in questa finestra si perde."),
                       [tr("Butta le modifiche")], default=None, cancel=tr("Resta")) is None:
            return
        super().reject()

    def accept(self) -> None:
        """The content in the project, the images chosen here copied beside it. A window opened and closed without a
        change leaves a project without a page as it was."""
        page = self.page()
        if page == self._opened and (site_page.KEY not in self.document.meta or page == self.stored):
            super().accept()
            return
        names, done = site_page.image_names(page) & self._new, []
        try:
            if names:
                folder = site_page.image_folder(self.document)
                folder.mkdir(parents=True, exist_ok=True)
                for name in names:
                    if (folder / name).exists():  # OK pressed twice: copied by the first
                        continue
                    done.append(folder / name)
                    shutil.copyfile(self._images / name, folder / name)
        except OSError as exc:
            for path in done:
                path.unlink(missing_ok=True)
            message(self, "critical", tr("Pagina iniziale"), tr("Le immagini non sono state copiate nel progetto: {0}",
                                                                exc))
            return
        self.document.meta[site_page.KEY] = page
        super().accept()

    # -------------------------------------------------------------- the preview
    def preview(self) -> None:
        """The page as it is in the window written in the temporary folder and opened in the browser; again: written
        over, at the same address."""
        page, folder = self.page(), self.work / "site"
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for name in site_page.image_names(page) - self._new:  # those of the project beside those chosen now
                src = site_page.image_folder(self.document) / name
                if src.is_file() and not src.is_symlink():
                    shutil.copyfile(src, self._images / name)
            notes = site.preview_page(self.document, folder, page, self._images, self.options, built=self.built,
                                      keep=self.work / "pictures")  # those of the 3D take seconds to draw
            if self.server is None:
                self.server = site.Preview(folder).start()
        except Exception as exc:  # noqa: BLE001 - said: the window and what was typed stay
            log.exception("preview of the first page")
            failure = str(exc) or type(exc).__name__
        else:
            failure = ""
        finally:
            QGuiApplication.restoreOverrideCursor()
        if failure:
            message(self, "critical", tr("Anteprima"), tr("L'anteprima non è riuscita: {0}", engine(failure)))
            return
        lines = [engine(n) for n in notes]
        self.note.setToolTip("\n".join(lines) if len(lines) > NOTES else "")
        self.note.setText("\n".join(lines if len(lines) <= NOTES else
                                    [*lines[:NOTES - 1], tr("e altri {0}", len(lines) - NOTES + 1)]))
        self.note.setVisible(bool(notes))
        QDesktopServices.openUrl(QUrl(self.server.url))

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt name
        """Enter in a field does not close the window."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and isinstance(self.focusWidget(), QLineEdit):
            event.accept()
            return
        super().keyPressEvent(event)

    def done(self, result: int) -> None:
        """Closed, whatever the way: the server stopped, the temporary folder gone."""
        self._closed = True
        server, self.server = self.server, None
        if server is not None:
            server.stop()
        self._tmp.cleanup()
        super().done(result)


__all__ = ["SitePageDialog"]
