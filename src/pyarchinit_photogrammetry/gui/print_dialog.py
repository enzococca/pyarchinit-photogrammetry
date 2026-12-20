"""The window *Stampa vista...*: what the 2D or the 3D view shows, as a plate on paper (:mod:`..io.print_sheet`).

At the left the whole page, at the right its paper, scale, references and title block; a second tab has the plates kept
in the project (:mod:`..io.print_plates`). The preview is the plate itself at the resolution of the screen: dragging
it moves the area, the wheel changes the scale. It is drawn a little after the last change, a few strips at a time, so
that the window goes on answering; the view behind is never touched, nor are the centre and the scale written back to it.
A preview and a file are never drawn at once: the one gives way to the other.

What a view cannot have (a scale in perspective, a north in a local frame...) is off, and a line says why. The project
is changed only by making a plate: the title block is remembered then, its logos copied into ``tavole/``. The last paper,
orientation and references are preferences of the program. Nothing of the user of the computer is taken."""
from __future__ import annotations

import errno
import logging
import re
import tempfile
import time
from datetime import date
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QImage, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QProgressBar, QPushButton, QScrollArea,
                               QSizePolicy, QTabWidget, QVBoxLayout, QWidget)

from ..core.progress import Cancelled, Progress
from ..io import drawing_legend, print_plates, print_sheet
from . import drawn_things, i18n, model_prints, view_prints
from .dialogs import choice, message
from .i18n import NO_TRANSLATE, decimal_comma, engine, number, tr
from .icons import PALETTE, icon
from .site_page_dialog import _mark, _note

log = logging.getLogger("pyarchinit_photogrammetry.gui")

DELAY = 350  # ms after the last change before the plate is drawn again
ROWS = 96  # rows of a strip of the preview
BUDGET = 0.03  # seconds of drawing between two looks at the events
FINER = 2.0  # pixels of the preview in one of an ordinary screen: its small texts can be read
DPI = (150, 200, 300)
SHARP = 150  # dots per inch of a raster under which its pixels are seen on paper
LOGO_ICON = QSize(52, 30)
LADDER = (1, 2, 5, *print_sheet.SCALES, *(f * p for p in (1000, 10_000, 100_000) for f in (2, 5, 10)))
GRID, NORTH, LEGEND, DRAWINGS, MARKERS = "grid", "north", "legend", "drawings", "markers"


# ------------------------------------------------------------------------------------------------ the two views
class PlanSource:
    """What the 2D view shows: a raster of the plan, an elevation, a frame."""

    markers = None  # they are layers of the view, as it shows them

    def __init__(self, view, crs: str | None = None, elevation: dict | None = None, classes=None,
                 definitions: dict | None = None, names: dict | None = None):
        """``definitions``, ``names``: those of :class:`.drawn_things.DrawnThings`, for the legend of the drawings."""
        self.view, self.crs, self.elevation = view, crs, elevation
        self.things = drawn_things.DrawnThings(view, definitions, names)
        self.shown = view_prints.shown(view, crs, elevation, classes)
        self.settle()

    def settle(self) -> None:
        """The raster as it is on the disk now is the one shown."""
        self._stamp = self._file()

    def _file(self):
        if self.view.path is None:
            return None
        try:
            st = self.view.path.stat()
        except OSError:
            return 0
        return st.st_mtime_ns, st.st_size

    def changed(self) -> bool:
        """Whether the raster on the disk is another one since the window was opened."""
        return self._file() != self._stamp

    def strips(self, sheet, dpi, shown, markers=False, strip=view_prints.STRIP):
        return view_prints.plan_source(self.view, sheet, dpi, self.crs, None, strip, self.elevation)

    def title(self) -> str:
        from .image_views import RASTER_TITLES

        generic = RASTER_TITLES.get(self.view.kind, "Raster")
        if self.elevation is not None:
            name = self.elevation.get("name") or ""
            return tr("Sezione «{0}»", name) if self.elevation.get("kind") == "section" else tr("Prospetto «{0}»", name)
        # what the view calls a raster without a name of its own, in the language asked for now
        plain = self.shown.title in ("", generic, i18n.catalog().get(generic))
        return tr(generic) if plain else self.shown.title


class ModelSource:
    """What the 3D view shows."""

    things = None  # no legend of its drawings

    def __init__(self, view):
        self.view, self.shown = view, model_prints.shown_model(view)
        sd = view.sd
        #: whether its markers and scale bars are on now; None when it has none
        self.markers = view.cb_marks.isChecked() if sd is not None and (sd.markers or sd.scalebars) else None

    def changed(self) -> bool:
        return False

    def settle(self) -> None:
        pass

    def strips(self, sheet, dpi, shown, markers=False, strip=view_prints.STRIP):
        return model_prints.model_source(self.view, sheet, dpi, shown=shown, markers=markers, strip=strip)

    def title(self) -> str:
        plane = self.shown._view
        return model_prints.title_of(self.view, self.shown.kind, plane.forward, self.shown.crs_known)


# ------------------------------------------------------------------------------------------------ small parts
def scale_text(scale: float) -> str:
    text = f"{scale:.1f}".removesuffix(".0")
    return "1:" + decimal_comma(text)


def read_scale(text: str) -> float | None:
    """The denominator typed: ``1:50``, ``50``, ``1:12,5``, ``1:1.000``; None when it is no scale."""
    text = re.sub(r"^1:", "", re.sub(r"\s", "", text))
    if re.fullmatch(r"\d{1,3}([.,'’]\d{3})+", text):  # thousands
        text = re.sub(r"\D", "", text)
    if not re.fullmatch(r"\d+([.,]\d*)?", text):
        return None
    value = round(float(text.replace(",", ".")), 1)
    return value if print_sheet.SCALE_RANGE[0] <= value <= print_sheet.SCALE_RANGE[1] else None


def reason(exc: BaseException) -> str:
    """Why something was not done, in the language of the interface."""
    if isinstance(exc, MemoryError):
        return tr("la memoria non basta: usa un foglio più piccolo o meno punti per pollice")
    if isinstance(exc, OSError) and exc.errno is not None:
        full, denied = tr("il disco è pieno"), tr("non c'è il permesso di scrivere in questa cartella, oppure il file è "
                                                  "aperto in un altro programma")
        said = {errno.ENOSPC: full, getattr(errno, "EDQUOT", errno.ENOSPC): full, errno.EACCES: denied, errno.EPERM: denied,
                errno.EROFS: tr("il disco è di sola lettura"), errno.ENOENT: tr("la cartella non c'è più"),
                errno.ENOTDIR: tr("la cartella non c'è più"), errno.EISDIR: tr("c'è una cartella con lo stesso nome")}
        return said.get(exc.errno) or exc.strerror or str(exc)
    return engine(str(exc) or type(exc).__name__)


def _pixmap(page) -> QPixmap:
    """An image of Pillow as a pixmap."""
    page = page.convert("RGB")
    data = page.tobytes()
    return QPixmap.fromImage(QImage(data, page.width, page.height, 3 * page.width, QImage.Format.Format_RGB888))


def _plain() -> QLabel:
    """A line of text made here, with names of the user: shown as it is."""
    label = _note()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty(NO_TRANSLATE, True)
    return label


def _put(label: QLabel, text: str, colour: str = "grey") -> None:
    """The line ``label`` with ``text``, away without one."""
    label.setText(text)
    label.setStyleSheet(f"color: {PALETTE[colour]};")
    label.setVisible(bool(text))


class _WheelGuard(QObject):
    """The wheel over a list of choices scrolls the column, it does not change the choice."""

    def eventFilter(self, _obj, event) -> bool:  # noqa: N802 - Qt name
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return False


class Page(QWidget):
    """The page as large as the room allows; when it is ``movable`` the area of the view follows the mouse."""

    pressed = Signal()
    moved = Signal(float, float)  # mm on the page, right and down, when the mouse is released
    wheel = Signal(int)  # +1: closer
    resized = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(320, 280)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.pixmap: QPixmap | None = None
        self.size_mm, self.area = (297.0, 210.0), None  # of the page drawn, and of its view
        self.text = ""  # over the page: being drawn, or why it cannot be
        self.movable = False
        self._from: QPointF | None = None
        self._start = QPointF()
        self._shift = QPointF()  # pixels the area was moved since the page was drawn
        self._turn = 0
        self._small: QPixmap | None = None  # the pixmap at the size it is shown

    def show_page(self, pixmap: QPixmap, size_mm, area) -> None:
        self.pixmap, self.size_mm, self.area = pixmap, tuple(size_mm), tuple(area)
        self._small = None
        self._shift = QPointF()
        self.update()

    def say(self, text: str) -> None:
        if text != self.text:
            self.text = text
            self.update()

    def set_movable(self, on: bool) -> None:
        self.movable = on
        self.setCursor(Qt.CursorShape.OpenHandCursor if on else Qt.CursorShape.ArrowCursor)

    def place(self, size_mm=None) -> tuple[QRectF, float]:
        """Where the page is, and the pixels of a millimetre."""
        w, h = size_mm or self.size_mm
        f = max(min((self.width() - 20) / w, (self.height() - 20) / h), 0.05)
        return QRectF((self.width() - w * f) / 2, (self.height() - h * f) / 2, w * f, h * f), f

    def view_rect(self) -> QRectF:
        page, f = self.place()
        x, y, w, h = self.area
        return QRectF(page.x() + x * f, page.y() + y * f, w * f, h * f)

    def _fitted(self, page: QRectF) -> QPixmap:
        """The pixmap averaged to the pixels of the screen: drawn reduced, its thin lines would come and go."""
        size = (page.size() * self.devicePixelRatioF()).toSize()
        if self._small is None or self._small.size() != size:
            self._small = self.pixmap.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation)
        return self._small

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt name
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#8a8f96"))
        page = self.place()[0]
        p.fillRect(page.translated(3, 3), QColor(0, 0, 0, 70))
        p.fillRect(page, QColor("white"))
        if self.pixmap is not None:
            small = self._fitted(page)
            whole = QRectF(small.rect())
            p.drawPixmap(page, small, whole)
            if not self._shift.isNull():
                rect = self.view_rect()
                p.setClipRect(rect)
                p.fillRect(rect, QColor("white"))
                p.setClipRect(rect.intersected(rect.translated(self._shift)))
                p.drawPixmap(page.translated(self._shift), small, whole)
                p.setClipping(False)
        if self.text:
            flags = int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap)
            box = p.boundingRect(QRectF(self.rect()).adjusted(40, 20, -40, -20), flags, self.text)
            p.fillRect(box.adjusted(-14, -9, 14, 9), QColor(25, 28, 34, 215))
            p.setPen(QColor("white"))
            p.drawText(box, flags, self.text)
        p.end()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt name
        super().resizeEvent(event)
        self.resized.emit()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt name
        if self.movable and self.area and event.button() == Qt.MouseButton.LeftButton and \
                self.view_rect().contains(event.position()):
            self._from, self._start = event.position(), QPointF(self._shift)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.pressed.emit()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt name
        if self._from is not None:
            self._shift = self._start + event.position() - self._from
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt name
        if self._from is None or event.button() != Qt.MouseButton.LeftButton:
            return
        by, self._from = event.position() - self._from, None
        self._shift = self._start + by
        self.set_movable(self.movable)
        f = self.place()[1]
        self.moved.emit(by.x() / f, by.y() / f)

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt name
        if not self.movable or self._from is not None:
            event.ignore()
            return
        self._turn += event.angleDelta().y()
        steps = int(self._turn / 120)  # a trackpad sends small parts of a step
        self._turn -= steps * 120
        if steps:
            self.wheel.emit(steps)
        event.accept()


# ------------------------------------------------------------------------------------------------ the window
class PrintDialog(QDialog):
    """*Stampa vista*. ``source``: a :class:`PlanSource` or a :class:`ModelSource`, None when the view has nothing to print
    (``why``: then only the plates of the project are shown). ``label``: the name of the survey, for the title.
    ``modified``: called when the project has something to save; ``save``: saves a project never saved, as the window does."""

    def __init__(self, document, source=None, why: str = "", label: str = "", modified=None, save=None, parent=None):
        super().__init__(parent)
        from . import app_settings

        self.setWindowTitle(tr("Stampa vista"))
        self.document, self.source, self.label = document, source, label
        self.modified, self.save = modified or (lambda: None), save
        self.settings = app_settings()
        self.shown = source.shown if source is not None else None
        self.scaled = self.shown is not None and self.shown.kind != "perspective" and not self.shown.refused
        self._tmp = tempfile.TemporaryDirectory(prefix="ppg_print_", ignore_cleanup_errors=True)
        self.work = Path(self._tmp.name)  # the logos chosen here
        self._new: set[str] = set()
        self.logos: list[str] = []
        self._typed: set[str] = set()  # the texts the user wrote over those proposed
        self._task: Progress | None = None  # the file being written
        self._job = None  # the preview being drawn
        self._image = None  # (what it depends on, the image of the view) of the last preview
        self._refused = ""  # why the plate cannot be made
        self._closed = False
        self._auto_scale = True  # until the user chooses one
        self._auto_dpi = True
        self.scale = 100.0
        self.written: Path | None = None

        self._timer = QTimer(self)  # the last change is a little ago
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._draw)
        self._ticks = QTimer(self)
        self._ticks.setInterval(0)
        self._ticks.timeout.connect(self._tick)

        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._plate_tab(), tr("Tavola"))
        self.tabs.addTab(self._plates_tab(), "")
        lay.addWidget(self.tabs, 1)
        self.said = _plain()
        self.said.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.b_open = self._button("pdf", tr("Apri"), self.open_written)
        self.b_folder = self._button("folder", tr("Mostra nella cartella"), self.show_written)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.b_stop = self._button("cancel", tr("Annulla"), self.stop)
        row = QHBoxLayout()
        for w, stretch in ((self.said, 1), (self.bar, 1), (self.b_stop, 0), (self.b_open, 0), (self.b_folder, 0)):
            row.addWidget(w, stretch)
            w.setVisible(False)
        lay.addLayout(row)
        self.b_pdf = self._button("pdf", tr("Salva PDF..."), lambda: self.save_file(".pdf"))
        self.b_png = self._button("view_photo", tr("Salva PNG..."), lambda: self.save_file(".png"))
        self.b_add = self._button("add", tr("Aggiungi alle tavole"), self.add_plate)
        self.b_add.setToolTip(tr("La tavola resta nel progetto com'è adesso, anche se il rilievo cambia: si ritrova in «Tavole "
                                 "del progetto» e si salva con le altre in un solo PDF"))
        self.b_close = self._button(None, tr("Chiudi"), self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        for b in (self.b_pdf, self.b_png, self.b_add, self.b_close):
            row.addWidget(b)
        lay.addLayout(row)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.fill_plates()
        if source is None:
            self.tabs.setTabEnabled(0, False)
            self.tabs.setTabToolTip(0, why)
            self.tabs.setCurrentIndex(1)
        else:
            self.fit()
        self._tab_changed()
        room = (parent or self).screen().availableGeometry()
        self.resize(min(1240, room.width() - 40), min(800, room.height() - 60))

    def _button(self, name: str | None, text: str, slot) -> QPushButton:
        b = QPushButton(icon(name), text) if name else QPushButton(text)
        b.setAutoDefault(False)  # Enter in a field presses nothing
        b.clicked.connect(lambda _on=False: slot())
        return b

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt name
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return
        super().keyPressEvent(event)

    # -------------------------------------------------------------- the tab of the plate
    def _plate_tab(self) -> QWidget:
        tab = QWidget()
        lay = QHBoxLayout(tab)
        self.page = Page()
        self.page.pressed.connect(self._stop_drawing)
        self.page.moved.connect(self._moved)
        self.page.wheel.connect(self._wheel)
        self.page.resized.connect(self.redraw)
        lay.addWidget(self.page, 1)
        self.column = QScrollArea()
        self.column.setWidgetResizable(True)
        self.column.setFrameShape(QFrame.Shape.NoFrame)
        self.column.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        grid = self._grid = QGridLayout(inner)
        grid.setColumnStretch(1, 1)
        grid.setContentsMargins(6, 0, 8, 0)
        self._guard = _WheelGuard(self)
        self._controls(print_plates.block(self.document))
        grid.setRowStretch(grid.rowCount(), 1)
        self.column.setWidget(inner)
        inner.ensurePolished()  # the font of the style, not yet that of the window being built
        self.column.setFixedWidth(max(inner.minimumSizeHint().width(), inner.fontMetrics().averageCharWidth() * 48)
                                  + self.column.verticalScrollBar().sizeHint().width() + 4)
        lay.addWidget(self.column)
        return tab

    def _section(self, text: str) -> None:
        n = self._grid.rowCount()
        label = QLabel(f"<b>{text}</b>")
        label.setContentsMargins(0, 10 if n > 1 else 0, 0, 2)
        self._grid.addWidget(label, n, 0, 1, 2)

    def _row(self, title: str, widget: QWidget) -> None:
        n = self._grid.rowCount()
        self._grid.addWidget(QLabel(title), n, 0)
        self._grid.addWidget(widget, n, 1)

    def _wide(self, widget: QWidget) -> QWidget:
        self._grid.addWidget(widget, self._grid.rowCount(), 0, 1, 2)
        return widget

    def _combo(self, items) -> QComboBox:
        c = QComboBox()
        for value, text in items:
            c.addItem(text, value)
        c.installEventFilter(self._guard)
        return c

    def _controls(self, kept: dict) -> None:
        get = self.settings.value
        s = self.shown
        self._section(tr("Foglio"))
        self.paper = self._combo((name, f"{name} ({w:.0f} x {h:.0f} mm)") for name, (w, h) in print_sheet.PAPERS.items())
        self.paper.setCurrentIndex(max(self.paper.findData(kept.get("paper") or get("print/paper", "A4")), 0))
        self._row(tr("Formato:"), self.paper)
        self.orientation = self._combo(((True, tr("In orizzontale")), (False, tr("In verticale"))))
        wide = s is None or s.window is None or s.window.x1 - s.window.x0 >= s.window.y1 - s.window.y0
        landscape = get("print/landscape", None)
        self.orientation.setCurrentIndex(0 if (wide if landscape is None else str(landscape) == "true") else 1)
        self._row(tr("Orientamento:"), self.orientation)
        self.dpi = self._combo((n, tr("{0} punti per pollice", n)) for n in DPI)
        self._default_dpi()
        self._row(tr("Risoluzione:"), self.dpi)

        self._section(tr("Scala"))
        self.scale_box = QComboBox()
        self.scale_box.setEditable(True)
        self.scale_box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.scale_box.addItems([scale_text(v) for v in print_sheet.SCALES])
        self.scale_box.setCompleter(None)
        self.scale_box.installEventFilter(self._guard)
        self.scale_box.setToolTip(tr("Scegli un rapporto o scrivine un altro (1:75). Anche la rotella sull'anteprima lo cambia"))
        self.b_fit = self._button("pivot", tr("Adatta"), self.fit)
        self.b_fit.setToolTip(tr("Il rapporto più grande della lista che fa stare nel foglio tutto quello che la vista mostra, "
                                 "di nuovo al centro"))
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.scale_box, 1)
        row.addWidget(self.b_fit)
        self._wide(box)
        self.scale_note = self._wide(_plain())
        self.resolution_note = self._wide(_plain())

        self._section(tr("Riferimenti della tavola"))
        self.ticks: dict[str, QCheckBox] = {}
        self.tick_notes: dict[str, QLabel] = {}
        self._wanted: dict[str, bool] = {}  # what the user wants, also where this view cannot have it
        for key, text in ((GRID, tr("Griglia")), (NORTH, tr("Nord")), (LEGEND, tr("Legenda dei colori")),
                          (DRAWINGS, tr("Legenda dei disegni")),
                          (MARKERS, tr("Marker e barre di scala"))):
            tick = self.ticks[key] = QCheckBox(text)
            self._wanted[key] = bool(getattr(self.source, "markers", None)) if key == MARKERS else \
                str(get(f"print/{key}", "true")) == "true"
            tick.clicked.connect(lambda on=False, key=key: self._ticked(key, on))
            self._wide(tick)
            self.tick_notes[key] = self._wide(_plain())
            self.tick_notes[key].setContentsMargins(22, 0, 0, 2)
            if key == DRAWINGS:
                self._drawings_controls()
        self.hide_box = QCheckBox(tr("Nascondi le coordinate"))
        self.hide_box.setChecked(str(get("print/hide", "false")) == "true")
        self.hide_box.clicked.connect(lambda _on=False: self._changed())
        self._wide(self.hide_box)
        self.hide_note = self._wide(_plain())
        self.hide_note.setContentsMargins(22, 0, 0, 2)

        self._section(tr("Cartiglio"))
        self.language = self._combo((("it", tr("Italiano")), ("en", tr("Inglese"))))
        self.language.setCurrentIndex(max(self.language.findData(kept.get("language") or i18n.current()), 0))
        self.fields: dict[str, QLineEdit] = {}
        for key, title in (("title", tr("Titolo:")), ("subtitle", tr("Sottotitolo:")), ("author", tr("Autore:")),
                           ("institution", tr("Istituzione:")), ("date", tr("Data:")), ("heights", tr("Quote riferite a:"))):
            e = self.fields[key] = QLineEdit(kept.get(key, "") if key in ("author", "institution") else "")
            e.setProperty(NO_TRANSLATE, True)
            e.textEdited.connect(lambda _t, key=key: (self._typed.add(key), self._changed()))
            self._row(title, e)
        self._propose()
        self._row(tr("Lingua della tavola:"), self.language)
        self.b_logo = self._button("add", tr("Aggiungi un logo..."), self.choose_logo)
        self._row(tr("Loghi:"), self.b_logo)
        box = QWidget()
        self._logo_row = QHBoxLayout(box)  # under them, the whole column: three wide ones stay in it
        self._logo_row.setContentsMargins(0, 0, 0, 0)
        self._wide(box)
        self.logos = list(kept["logos"])
        self._show_logos()

        self.paper.currentIndexChanged.connect(lambda _i: self._paper_changed())
        self.orientation.currentIndexChanged.connect(lambda _i: self._paper_changed())
        self.dpi.activated.connect(lambda _i: self._dpi_chosen())
        self.scale_box.activated.connect(lambda _i: self.set_scale(read_scale(self.scale_box.currentText())))
        self.scale_box.lineEdit().textEdited.connect(self._scale_typed)
        self.language.currentIndexChanged.connect(lambda _i: (self._propose(), self._changed()))

    def _drawings_controls(self) -> None:
        """Under the tick of the legend of the drawings: its title and its groups, those the view has."""
        off = str(self.settings.value("print/drawings_off", "") or "").split(",")
        self.group_ticks: dict[str, QCheckBox] = {}
        self.drawings_box = box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(22, 0, 0, 2)
        for key, text in (("states", tr("Stati del restauro")), ("units", tr("Unità stratigrafiche")), ("areas", tr("Aree")),
                          ("lines", tr("Linee")), ("points", tr("Punti"))):
            tick = self.group_ticks[key] = QCheckBox(text)
            tick.setChecked(key not in off)
            tick.clicked.connect(lambda _on=False: self._changed())
            lay.addWidget(tick)
        self.drawings_title = QLineEdit()
        self.drawings_title.setProperty(NO_TRANSLATE, True)
        self.drawings_title.setToolTip(tr("Il titolo della legenda dei disegni; vuoto: nessun titolo"))
        self.drawings_title.textEdited.connect(lambda _t: (self._typed.add(DRAWINGS), self._changed()))
        lay.addWidget(self.drawings_title)
        self._wide(box)

    def _propose(self) -> None:
        """The texts that come from the view, in the language of the plate; those the user wrote stay."""
        if self.shown is None:
            return
        lang, today = self.language.currentData(), date.today()
        with i18n.speaking(lang):
            title, factor = i18n.translate(self.source.title()), self.shown.exaggeration
            subtitle = tr("Esagerazione verticale x{0}", decimal_comma(f"{factor:g}")) if factor is not None else ""
        proposed = {"title": f"{self.label} - {title}" if self.label and title else self.label or title, "subtitle": subtitle,
                    "date": f"{today:%d/%m/%Y}" if lang == "it" else today.isoformat(),
                    "heights": self.shown.heights_text(lang)}
        if DRAWINGS not in self._typed:
            self.drawings_title.setText(drawing_legend.TITLE[0 if lang == "it" else 1])
        for key, text in proposed.items():
            if key not in self._typed:
                self.fields[key].setText(text)
                self.fields[key].setCursorPosition(0)  # a long one is read from its beginning

    # -------------------------------------------------------------- the logos
    def logo_path(self, name: str) -> Path:
        return (self.work if name in self._new else print_plates.folder(self.document)) / name

    def _show_logos(self) -> None:
        while self._logo_row.count():
            w = self._logo_row.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for name in self.logos:
            b = self._button(None, "", lambda name=name: self.remove_logo(name))
            reader = QImageReader(str(self.logo_path(name)))
            size = reader.size()
            if size.isValid():
                reader.setScaledSize(size.scaled(LOGO_ICON, Qt.AspectRatioMode.KeepAspectRatio))
            image = reader.read()
            if image.isNull():
                b.setText("?")
                b.setToolTip(tr("Il file del logo non c'è più. Clic per toglierlo"))
            else:
                b.setIcon(QPixmap.fromImage(image))
                b.setIconSize(image.size())
                b.setToolTip(tr("Clic per togliere il logo"))
            self._logo_row.addWidget(b)
        if not self.logos:
            self._logo_row.addWidget(_note(tr("nessun logo")), 1)
        self._logo_row.addStretch(1)
        full = len(self.logos) >= print_plates.LOGOS
        self.b_logo.setEnabled(not full)
        self.b_logo.setToolTip(tr("Al massimo tre: clic su uno per toglierlo") if full else
                               tr("Un JPEG, un PNG o un WebP: ne viene fatta una copia senza i dati nascosti del file"))

    def choose_logo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Scegli un logo"), str(self.settings.value("print/logos", "") or ""),
                                              tr("Immagini (*.jpg *.jpeg *.png *.webp *.svg)"))  # an SVG is told why
        if path:
            self.settings.setValue("print/logos", str(Path(path).parent))
            self.add_logo(path)

    def add_logo(self, path) -> None:
        if len(self.logos) >= print_plates.LOGOS:
            return
        try:
            name = print_plates.add_logo(path, self.work)
        except (ValueError, OSError) as exc:
            message(self, "warning", tr("Stampa vista"), reason(exc))
            return
        self._new.add(name)
        self.logos.append(name)
        self._show_logos()
        self._changed()

    def remove_logo(self, name: str) -> None:
        self.logos.remove(name)
        self._show_logos()
        self._changed()

    # -------------------------------------------------------------- what the user does
    def _changed(self) -> None:
        self._update_controls()
        self.redraw()

    def _ticked(self, key: str, on: bool) -> None:
        self._wanted[key] = bool(on)
        self._changed()

    def _default_dpi(self) -> None:
        self.dpi.setCurrentIndex(DPI.index(print_sheet.default_dpi(self.paper.currentData())))

    def _dpi_chosen(self) -> None:
        self._auto_dpi = False
        self._update_controls()  # the preview is the same

    def _paper_changed(self) -> None:
        if self._auto_dpi:
            self._default_dpi()
        if self._auto_scale:
            self._propose_scale()
        self._changed()

    def _scale_typed(self, text: str) -> None:
        value = read_scale(text)
        _mark(self.scale_box.lineEdit(), value is None)
        if value is not None:
            self.set_scale(value, write=False)
        else:
            self._update_controls()

    def set_scale(self, value: float | None, write: bool = True) -> None:
        """The scale chosen by the user; ``write``: its text in the field too."""
        if value is None or not self.scaled:
            return
        self._auto_scale = False
        self._put_scale(value, write)
        self._changed()

    def _put_scale(self, value: float, write: bool = True) -> None:
        self.scale = float(value)
        if write:
            self.scale_box.setEditText(scale_text(self.scale))
            _mark(self.scale_box.lineEdit(), False)

    def _propose_scale(self) -> None:
        if not self.scaled:
            return
        w = self.source.shown.window
        try:
            self._put_scale(print_sheet.propose_scale(w.x1 - w.x0, w.y1 - w.y0, self.paper.currentData(),
                                                      bool(self.orientation.currentData()), self.sheet(whole=True)))
            for _ in range(3):  # around what the view shows there may be more drawings, and a higher legend
                _x, _y, wide, high = print_sheet.drawing_area(self.sheet())
                need = max((w.x1 - w.x0) / wide, (w.y1 - w.y0) / high) * 1000 * (1 - 1e-9)
                if self.scale >= need:
                    break
                self._put_scale(next(v for v in LADDER if v >= need))
        except (ValueError, StopIteration):  # larger than any scale
            self._put_scale(print_sheet.SCALE_RANGE[1])

    def fit(self) -> None:
        """*Adatta*: everything the view shows, in the middle, at the largest scale of the list that holds it."""
        self.shown, self._auto_scale = self.source.shown, True
        if self.scaled:
            w = self.shown.window
            self.shown = self.shown.at(((w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2))
        self._update_controls()
        self._propose_scale()
        self._changed()

    def _moved(self, dx: float, dy: float) -> None:
        """The area dragged by ``dx``, ``dy`` mm on the page: the centre goes the other way."""
        if (dx or dy) and self.scaled:
            x, y = self.shown.centre
            self.shown = self.shown.at((x - dx * self.scale / 1000.0, y + dy * self.scale / 1000.0))
        self._changed()

    def _wheel(self, steps: int) -> None:
        scale = self.scale
        low, high = min(print_sheet.SCALES[0], scale), max(print_sheet.SCALES[-1], scale)
        for _ in range(abs(steps)):
            near = [v for v in LADDER if low <= v <= high and (v < scale if steps > 0 else v > scale)]
            if near:
                scale = near[-1] if steps > 0 else near[0]
        if scale != self.scale:
            self.set_scale(scale)

    # -------------------------------------------------------------- what can be done, and why not
    def why_not(self, key: str) -> str:
        """Why the view cannot have the grid, the north, the legend; "" when it can."""
        s = self.shown
        if key == MARKERS:
            return ""
        if key == LEGEND:
            return "" if s.legend is not None else tr("I colori della vista non rappresentano valori.")
        if key == DRAWINGS:
            return "" if self._drawn_groups() else tr("La vista non ha disegni accesi.")
        if not self.scaled:
            return tr("Solo per una vista in scala.")
        if key == GRID:
            return "" if s.kind != "ortho3d" else tr("Solo guardando dall'alto o in orizzontale: questa vista è obliqua.")
        if s.kind != "plan":
            return tr("Solo per una pianta.")
        return "" if s.north is not None else tr("Il rilievo non ha un sistema di riferimento: il suo nord non è noto.")

    def _update_controls(self) -> None:
        s = self.shown
        if s is None:
            return
        for w in (self.scale_box, self.b_fit):
            w.setEnabled(self.scaled)
        self.page.set_movable(self.scaled)
        if not self.scaled:
            self.scale_box.setEditText("")
            if s.kind == "perspective":
                _put(self.scale_note, tr("Vista prospettica: non ha una scala, e la tavola lo dice. Per averla passa alla "
                                         "proiezione ortografica e riapri questa finestra."))
            else:
                _put(self.scale_note, f"{s.refused} {tr('La tavola si può fare lo stesso, e dice che non è in scala.')}")
        elif read_scale(self.scale_box.currentText()) is None:
            _put(self.scale_note, tr("Scrivi un numero da 1 a {0}: resta {1}.", number(print_sheet.SCALE_RANGE[1]),
                                     scale_text(self.scale)), "red")
        else:
            _put(self.scale_note, tr("In scala sul piano della vista.") if s.kind == "ortho3d" else "")
        self._say_resolution()
        for key, tick in self.ticks.items():
            why = self.why_not(key)
            tick.setVisible(self.source.markers is not None if key == MARKERS else
                            self.source.things is not None if key == DRAWINGS else True)
            tick.setEnabled(not why)
            tick.setChecked(not why and self._wanted[key])
            _put(self.tick_notes[key], why)
        out = print_sheet.legend_left_out(self.sheet()) if self.ticks[LEGEND].isChecked() else 0
        if out:
            _put(self.tick_notes[LEGEND], tr("Non c'è posto per tutte le classi: ne restano fuori {0}. Prova un foglio più "
                                             "grande.", out), "amber")
        on, groups = self.ticks[DRAWINGS].isChecked(), self._drawn_groups()
        self.drawings_box.setVisible(on)
        for key, tick in self.group_ticks.items():
            tick.setVisible(key in groups)
        out = print_sheet.drawings_left_out(self.sheet()) if on else 0
        if out:
            _put(self.tick_notes[DRAWINGS], tr("Non c'è posto per tutte le voci: ne restano fuori {0}, e la tavola lo dice. Prova "
                                               "un foglio più grande o togli un gruppo.", out), "amber")
        said = ""
        if self.hide_box.isChecked():
            said = tr("Restano fuori il sistema di riferimento e i valori della griglia; le altezze diventano relative.")
            if s.height_labels:
                said += " " + tr("Restano fuori anche le etichette delle quote.")
            said += " " + tr("I testi scritti da te (titolo, nomi, etichette) restano come sono: controllali.")
        _put(self.hide_note, said)
        self.fields["heights"].setEnabled(not self.hide_box.isChecked())

    def _say_resolution(self) -> None:
        """What the raster gives at this scale: nothing to say when it is enough for the print, a fact down to
        :data:`SHARP` dots per inch, under them a warning with the scale that would be sharp and its paper."""
        have, want = self.shown.paper_dpi(self.scale) if self.scaled else None, self.dpi.currentData()
        if have is None or have >= want * 0.98:
            _put(self.resolution_note, "")
            return
        if round(have) >= SHARP:
            _put(self.resolution_note, tr("A questa scala il raster ha {0} punti per pollice, la stampa {1}.", number(have),
                                          want))
            return
        text = tr("Il raster ha solo {0} punti per pollice: a questa scala si vedrà sgranato.", number(have))
        least = self.scale * SHARP / have
        sharp = next((v for v in LADDER if v >= least * 0.998 and v >= print_sheet.SCALES[0]), None)
        if sharp is not None:
            papers = list(print_sheet.PAPERS)
            paper = next((p for p in papers[:papers.index(self.paper.currentData())] if self._holds(p, sharp)), None)
            text += " " + (tr("Nitido da {0}, dove basta un foglio {1}.", scale_text(sharp), paper) if paper else
                           tr("Nitido da {0}.", scale_text(sharp)))
        _put(self.resolution_note, text, "amber")

    def _holds(self, paper: str, scale: float) -> bool:
        """Whether all that the view shows is on ``paper`` at ``scale``."""
        w = self.source.shown.window
        try:
            return print_sheet.propose_scale(w.x1 - w.x0, w.y1 - w.y0, paper, bool(self.orientation.currentData()),
                                             self.sheet()) <= scale
        except ValueError:
            return False

    def _drawn_groups(self) -> set:
        """The groups of drawings the view shows."""
        things, w = self.source.things, self.source.shown.window
        if things is None or w is None:
            return set()
        return {g.key for g in things.groups(w, (w.x1 - w.x0) / 250.0, not self.hide_box.isChecked())}

    def sheet(self, whole: bool = False) -> print_sheet.Sheet:
        """The plate as the window says it. ``whole``: with the legend of all the drawings the view shows, to propose a
        scale; else of those in its frame."""
        s = self.shown
        fields = {"scale": self.scale, **s.sheet_fields()} if self.scaled else dict(s.unscaled_fields())
        if not self.ticks[NORTH].isChecked():
            fields["north"] = None
        texts = {k: e.text().strip() for k, e in self.fields.items()}
        block = print_sheet.TitleBlock(**texts, crs=s.crs, logos=tuple(str(self.logo_path(n)) for n in self.logos))
        sheet = print_sheet.Sheet(**{"paper": self.paper.currentData(), "landscape": bool(self.orientation.currentData()),
                                    "block": block, "grid": self.ticks[GRID].isChecked(), "language": self.language.currentData(),
                                    "show_coordinates": not self.hide_box.isChecked(),
                                    "show_legend": self.ticks[LEGEND].isChecked(),
                                    "show_drawings": self.ticks[DRAWINGS].isChecked(), **fields})
        if self.source.things is None or not sheet.show_drawings:
            return sheet
        made = drawn_things.whole_legend if whole else drawn_things.with_legend
        return made(sheet, self.source.things, self.source.shown if sheet.scale is None else s, self.drawings_title.text().strip(),
                    tuple(k for k, tick in self.group_ticks.items() if not tick.isChecked()))

    # -------------------------------------------------------------- the preview
    def redraw(self) -> None:
        """The preview drawn again, a little after the last change; never while a file is written."""
        self._stop_drawing()
        if self.source is not None and self._task is None and not self._closed:
            self._timer.start(DELAY)

    def _stop_drawing(self) -> None:
        self._timer.stop()
        self._ticks.stop()
        job, self._job = self._job, None
        if job is not None:
            job.close()

    def _draw(self) -> None:
        self._stop_drawing()
        if self._task is not None or self._closed:
            return
        self.page.say(tr("Aggiorno l'anteprima..."))
        self._job = self._drawing()
        self._ticks.start()

    def _drawing(self):
        """The preview, a strip at each step."""
        if self.source.changed():
            raise ValueError(self._changed_text())
        sheet, shown, markers = self.sheet(), self.shown, self.ticks[MARKERS].isChecked()
        size = print_sheet.page_size(sheet)
        dpi = self.page.place(size)[1] * 25.4 * max(FINER, self.page.devicePixelRatioF())
        w, h = print_sheet.pixels(sheet, dpi)
        key = sheet.kind, sheet.scale, tuple(shown.centre or ()), (w, h), dpi, sheet.show_coordinates, markers
        yield
        if self._image is None or self._image[0] != key:
            image = np.full((h, w, 3), 255, np.uint8)
            strips = self.source.strips(sheet, dpi, shown, markers, ROWS)
            try:
                for top, part in strips:
                    image[top:top + len(part)] = part
                    yield
            finally:
                strips.close()
            self._image = key, image
        page = print_sheet.render(sheet, self._image[1], dpi)
        self.page.show_page(_pixmap(page), size, print_sheet.drawing_area(sheet))

    def _tick(self) -> None:
        job, until, failure = self._job, time.monotonic() + BUDGET, ""
        if job is None:
            self._ticks.stop()
            return
        try:
            while True:
                next(job)
                if time.monotonic() > until:
                    return
        except StopIteration:
            pass
        except Exception as exc:  # noqa: BLE001 - said over the page
            log.info("preview of the plate: %s", exc, exc_info=not isinstance(exc, ValueError))
            failure = self._failure(exc)
        self._ticks.stop()
        self._job = None
        self._refused = failure
        self.page.say(failure)
        self._able()

    def _able(self) -> None:
        """The buttons of the files: on when the plate can be made."""
        for b in (self.b_pdf, self.b_png, self.b_add):
            b.setEnabled(self._task is None and not self._refused)

    def _changed_text(self) -> str:
        return tr("Il file del raster è cambiato da quando la finestra è aperta: chiudila e riaprila.")

    def _failure(self, exc: BaseException) -> str:
        return self._changed_text() if self.source is not None and self.source.changed() else reason(exc)

    def drawing(self) -> bool:
        """Whether the preview is not yet the plate of the window."""
        return self._timer.isActive() or self._job is not None

    # -------------------------------------------------------------- the files
    def _run(self, title: str, work):
        """``work(progress)`` with its bar and *Annulla* in the window; what it returns, None when it failed (a message says
        why) or was cancelled."""
        if self._task is not None:
            return None
        self._stop_drawing()
        self.page.say("")
        self._task = Progress(self._progress)
        self._busy(True)
        result, said, failure = None, "", ""
        try:
            result = work(self._task)
        except Cancelled:
            said = tr("Annullato: non è stato scritto niente.")
        except Exception as exc:  # noqa: BLE001 - said: the window and what was typed stay
            log.warning("plate not written: %s", exc, exc_info=not isinstance(exc, (OSError, ValueError)))
            failure = self._failure(exc)
        finally:
            self._task = None
            self._busy(False)
            self.redraw()
        self._say(said)
        if failure:
            message(self, "critical", title, tr("La tavola non è stata salvata: {0}", failure))
        return result

    def _progress(self, fraction: float, _text: str) -> None:
        self.bar.setValue(int(fraction * 1000))
        QApplication.processEvents()

    def _busy(self, on: bool) -> None:
        self.tabs.setEnabled(not on)
        self.b_close.setEnabled(not on)
        self._able()
        self._say("")
        self.bar.setValue(0)
        self.bar.setVisible(on)
        self.b_stop.setVisible(on)

    def stop(self) -> None:
        """*Annulla*: the file being written is given up."""
        if self._task is not None:
            self._task.cancel()

    def _say(self, text: str, path: Path | None = None) -> None:
        _put(self.said, text)
        self.written = path
        for b in (self.b_open, self.b_folder):
            b.setVisible(path is not None)

    def open_written(self) -> None:
        if self.written is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.written)))

    def show_written(self) -> None:
        if self.written is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.written.parent)))

    def _ask_path(self, name: str, suffix: str) -> Path | None:
        """Where to write: the last folder used, a name from ``name``. Over an existing file only if the user says so."""
        folder = str(self.settings.value("print/folder", "") or "")
        if not folder or not Path(folder).is_dir():
            folder = str(self.document.path.parent if self.document.path is not None else Path.home())
        stem = " ".join(re.sub(r"[\x00-\x1f\ud800-\udfff\\/:*?\"<>|«»]+", " ", name).split())[:80].strip(". ") or tr("tavola")
        text, _ = QFileDialog.getSaveFileName(self, tr("Salva la tavola"), str(Path(folder) / (stem + suffix)),
                                              "PDF (*.pdf)" if suffix == ".pdf" else "PNG (*.png)")
        if not text:
            return None
        path = Path(text)
        if path.suffix.lower() != suffix:  # the system asked about another name
            path = path.with_name(path.name + suffix)
            if path.exists() and choice(self, "question", tr("Salva la tavola"), tr("{0} c'è già. Sostituirlo?", path.name),
                                        [tr("Sostituisci")], default=None) is None:
                return None
        self.settings.setValue("print/folder", str(path.parent))
        return path

    def _strips(self, sheet, dpi):
        """The image of the view for ``sheet`` at print resolution."""
        if self.source.changed():
            raise ValueError(self._changed_text())
        return self.source.strips(sheet, dpi, self.shown, self.ticks[MARKERS].isChecked())

    def save_file(self, suffix: str) -> Path | None:
        """*Salva PDF...* and *Salva PNG...*."""
        path = self._ask_path(self.fields["title"].text(), suffix)
        if path is None:
            return None
        sheet, dpi = self.sheet(), self.dpi.currentData()
        out = self._run(tr("Stampa vista"),
                        lambda p: print_sheet.write([sheet], (self._strips(sheet, dpi) for _ in (0,)), path, dpi, p))
        if out is not None:
            kept = self.remember()
            said = tr("Salvata: {0}", path.name)
            if not kept:
                said += " - " + tr("i loghi non restano nel progetto finché non lo salvi")
            self._say(said, path)
        return out

    def _has_folder(self, why: str = "") -> bool:
        """Whether the project has a place for the plates and the logos: one never saved is offered to be."""
        if self.document.path is None:
            why = why or tr("Il progetto non è ancora salvato. Le tavole si tengono accanto al progetto: salvalo prima di "
                            "aggiungerne una.")
            if choice(self, "question", tr("Stampa vista"), why, [tr("Salva il progetto")]) is None:
                return False
            same = self.source is not None and not self.source.changed()
            try:
                if self.save is not None:
                    self.save()
                    if same:  # the view shows the copy of its raster in the new folder
                        self.source.settle()
            except Exception as exc:  # noqa: BLE001 - said: the window and what was typed stay
                log.error("Salvataggio non riuscito: %s", exc)
                message(self, "critical", tr("Stampa vista"), tr("Il progetto non è stato salvato: {0}", reason(exc)))
                return False
        return self.document.path is not None

    def add_plate(self) -> dict | None:
        """*Aggiungi alle tavole*: the plate as it is now kept in the project."""
        if self._task is not None or not self._has_folder():
            return None
        sheet, dpi, made = self.sheet(), self.dpi.currentData(), []
        name = sheet.block.title or tr("Tavola {0}", len(print_plates.entries(self.document)) + 1)

        def work(progress):
            made.extend(print_plates.copy_logos([n for n in self.logos if n in self._new], self.work, self.document))
            return print_plates.add(self.document, sheet, self._strips(sheet, dpi), dpi, name, progress=progress)

        entry = self._run(tr("Stampa vista"), work)
        if entry is None:
            for f in made:
                f.unlink(missing_ok=True)
            return None
        self.modified()
        self.remember()
        self.fill_plates(len(print_plates.entries(self.document)) - 1)
        self._say(tr("Aggiunta alle tavole del progetto: {0} ({1}). Resta quando salvi il progetto.", entry["name"],
                     self._size(entry)))
        return entry

    # -------------------------------------------------------------- the title block the project remembers
    def _block(self) -> dict:
        return {"author": self.fields["author"].text().strip(), "institution": self.fields["institution"].text().strip(),
                "logos": list(self.logos), "language": self.language.currentData(), "paper": self.paper.currentData()}

    def remember(self) -> bool:
        """Author, institution, logos, language and paper kept in the project, for the next plate. False when the logos are
        not: a project never saved has no folder for them."""
        block, kept = self._block(), True
        if self.document.path is None and any(n in self._new for n in self.logos):
            block["logos"], kept = [], False
        if block == {**dict.fromkeys(block, ""), **print_plates.block(self.document)}:
            return kept
        try:
            print_plates.copy_logos([n for n in block["logos"] if n in self._new], self.work, self.document)
        except OSError as exc:
            message(self, "warning", tr("Stampa vista"), tr("I loghi non sono stati copiati nel progetto: {0}", reason(exc)))
            return kept
        self.document.meta[print_plates.BLOCK] = block
        self.modified()
        return kept

    # -------------------------------------------------------------- the plates of the project
    def _plates_tab(self) -> QWidget:
        tab = QWidget()
        lay = QHBoxLayout(tab)
        left = QVBoxLayout()
        self.plates = QListWidget()
        self.plates.setProperty(NO_TRANSLATE, True)  # names of the user
        self.plates.setWordWrap(True)
        self.plates.setSpacing(2)
        self.plates.currentRowChanged.connect(self._plate_chosen)
        left.addWidget(self.plates, 1)
        self.plates_note = _note()
        left.addWidget(self.plates_note)
        self.plates_bad = _note("", True)
        left.addWidget(self.plates_bad)
        self.plate_said = _note("", True)  # of the plate chosen
        left.addWidget(self.plate_said)
        grid = QGridLayout()
        self.b_up = self._button(None, tr("Su"), lambda: self.move_plate(-1))
        self.b_down = self._button(None, tr("Giù"), lambda: self.move_plate(1))
        self.b_rename = self._button("rename", tr("Rinomina..."), self.rename_plate)
        self.b_remove = self._button("remove", tr("Togli..."), self.remove_plate)
        self.b_one = self._button("pdf", tr("Salva questa in PDF..."), self.save_plate)
        self.b_all = self._button("pdf", tr("Salva tutte in un PDF..."), self.save_plates)
        for n, b in enumerate((self.b_up, self.b_down, self.b_rename, self.b_remove)):
            grid.addWidget(b, n // 2, n % 2)
        grid.addWidget(self.b_one, 2, 0, 1, 2)
        grid.addWidget(self.b_all, 3, 0, 1, 2)
        left.addLayout(grid)
        lay.addLayout(left, 2)
        self.plate_page = Page()
        self._plate_timer = QTimer(self)  # the page has another size: its thin lines are drawn for it
        self._plate_timer.setSingleShot(True)
        self._plate_timer.timeout.connect(lambda: self._closed or self._plate_chosen(self.plates.currentRow()))
        self.plate_page.resized.connect(lambda: self._plate_timer.start(DELAY))
        lay.addWidget(self.plate_page, 3)
        return tab

    def _size(self, entry: dict) -> str:
        size = print_plates.size_on_disk(self.document, entry)
        if size is None:
            return tr("file non trovato")
        return f"{number(size / 1e6, 1)} MB" if size >= 1e5 else f"{number(max(size / 1e3, 1))} kB"

    def _line(self, n: int, entry: dict) -> str:
        data = entry["sheet"]
        scale = data.get("scale") if data.get("kind") != "perspective" else None
        day = str(entry.get("date") or "")
        if i18n.current() == "it" and re.fullmatch(r"\d{4}-\d\d-\d\d", day):
            day = "/".join(reversed(day.split("-")))
        parts = data.get("paper"), scale_text(float(scale)) if scale else tr("non in scala"), day, self._size(entry)
        return f"{n}. {entry.get('name') or ''}\n" + ", ".join(str(x) for x in parts if x)

    def fill_plates(self, row: int = 0) -> None:
        """The list made again, the plate ``row`` chosen."""
        plates = print_plates.entries(self.document)
        self.tabs.setTabText(1, tr("Tavole del progetto ({0})", len(plates)))
        row = min(max(row, 0), len(plates) - 1)
        self.plates.blockSignals(True)
        self.plates.clear()
        self.plates.addItems([self._line(print_plates.number_of(self.document, e), e) for e in plates])
        self.plates.setCurrentRow(row)
        self.plates.blockSignals(False)
        self.plates_note.setText(tr("Le tavole sono documenti del giorno in cui sono state fatte: non cambiano con il rilievo.")
                                 if plates else tr("Ancora nessuna: «Aggiungi alle tavole» ne tiene una nel progetto."))
        bad = print_plates.unreadable(self.document)
        _put(self.plates_bad, tr("Una tavola non leggibile da questa versione.") if bad == 1 else
             tr("{0} tavole non leggibili da questa versione.", bad) if bad else "", "red")
        self._plate_chosen(row)

    def _plate_chosen(self, row: int) -> None:
        plates = print_plates.entries(self.document)
        some = 0 <= row < len(plates)
        for b in (self.b_rename, self.b_remove, self.b_one):
            b.setEnabled(some)
        self.b_up.setEnabled(some and row > 0)
        self.b_down.setEnabled(some and row < len(plates) - 1)
        self.b_all.setEnabled(bool(plates))
        lost = print_plates.lost_logos(self.document, plates[row]) if some else 0
        _put(self.plate_said, tr("Un logo di questa tavola non si trova più: si stampa senza.") if lost == 1 else
             tr("{0} loghi di questa tavola non si trovano più: si stampa senza.", lost) if lost else "")
        if not some:
            self.plate_page.pixmap = None
            self.plate_page.say(tr("Nessuna tavola"))
        elif self.tabs.currentIndex() == 1:
            self._show_plate(plates[row])

    def _show_plate(self, entry: dict) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            sheet = print_plates.sheet_of(self.document, entry)
            size = print_sheet.page_size(sheet)
            dpi = min(self.plate_page.place(size)[1] * 25.4 * max(FINER, self.devicePixelRatioF()),
                      print_plates.resolution_of(self.document, entry))
            page = print_sheet.render(sheet, print_plates.image_of(self.document, entry, dpi), dpi)
            self.plate_page.show_page(_pixmap(page), size, print_sheet.drawing_area(sheet))
            self.plate_page.say("")
        except Exception as exc:  # noqa: BLE001 - a plate that cannot be read is said, the others stay
            self.plate_page.pixmap = None
            self.plate_page.say(reason(exc))
        finally:
            QApplication.restoreOverrideCursor()

    def _set_plates(self, plates: list[dict], row: int) -> None:
        """The plates of the project in another order, one renamed or one less; what in the list is no plate this version
        knows keeps its place."""
        known = print_plates.entries(self.document)
        if len(plates) < len(known):
            gone = [e for e in known if not any(e is x for x in plates)]
            known = [e for e in known if not any(e is x for x in gone)]
        else:
            gone = []
        rest = iter(plates)
        self.document.meta[print_plates.KEY] = [
            next(rest) if any(e is x for x in known) else e
            for e in self.document.meta.get(print_plates.KEY) or () if not any(e is x for x in gone)]
        self.modified()
        self.fill_plates(row)

    def rename_plate(self) -> None:
        row, plates = self.plates.currentRow(), print_plates.entries(self.document)
        if not 0 <= row < len(plates):
            return
        name, ok = QInputDialog.getText(self, tr("Rinomina la tavola"), tr("Nome:"), text=str(plates[row].get("name") or ""))
        name = " ".join(name.split())
        if ok and name and name != plates[row].get("name"):
            plates[row] = {**plates[row], "name": name}
            self._set_plates(plates, row)

    def move_plate(self, step: int) -> None:
        row, plates = self.plates.currentRow(), print_plates.entries(self.document)
        if 0 <= row < len(plates) and 0 <= row + step < len(plates):
            plates[row], plates[row + step] = plates[row + step], plates[row]
            self._set_plates(plates, row + step)

    def remove_plate(self) -> None:
        """A plate out of the list. Its file goes when the project is saved (:func:`..io.print_plates.remove_unused`)."""
        row, plates = self.plates.currentRow(), print_plates.entries(self.document)
        if not 0 <= row < len(plates):
            return
        if choice(self, "question", tr("Stampa vista"),
                  tr("Togliere «{0}» dalle tavole? Il suo file si cancella quando salvi il progetto; Modifica > Annulla non la "
                     "riporta.", plates[row].get("name") or ""), [tr("Togli la tavola")], default=None) is None:
            return
        self._set_plates(plates[:row] + plates[row + 1:], row)

    def save_plate(self) -> Path | None:
        row, plates = self.plates.currentRow(), print_plates.entries(self.document)
        return self._save_plates(plates[row:row + 1], str(plates[row].get("name") or "")) if 0 <= row < len(plates) else None

    def save_plates(self) -> Path | None:
        """Every plate in one PDF, in the order of the list; those that cannot be printed are said first, and left out if
        the user agrees."""
        plates = print_plates.entries(self.document)
        bad = self._run(tr("Stampa vista"), lambda p: print_plates.problems(self.document, plates, p))
        if bad is None:
            return None
        if bad:
            lines = "\n".join(f"{print_plates.number_of(self.document, plates[n])}. {plates[n].get('name') or ''}: {engine(why)}"
                              for n, why in bad.items())
            if len(bad) == len(plates):
                message(self, "warning", tr("Stampa vista"), tr("Nessuna tavola si può stampare:") + "\n\n" + lines)
                return None
            if choice(self, "question", tr("Stampa vista"), tr("Queste tavole non si possono stampare:") + "\n\n" + lines,
                      [tr("Salva le altre")]) is None:
                return None
            plates = [e for n, e in enumerate(plates) if n not in bad]
        name = self.document.path.stem if self.document.path is not None else ""
        return self._save_plates(plates, tr("{0} tavole", name).strip())

    def _save_plates(self, plates: list[dict], name: str) -> Path | None:
        path = self._ask_path(name, ".pdf") if plates else None
        if path is None:
            return None
        out = self._run(tr("Stampa vista"), lambda p: print_plates.write(self.document, plates, path, p))
        if out is not None:
            said = tr("Salvata: {0}", path.name) if len(plates) == 1 else tr("{0} tavole salvate: {1}", len(plates), path.name)
            if any(print_plates.lost_logos(self.document, e) for e in plates):
                said += " - " + tr("senza i loghi che non si trovano più")
            self._say(said, path)
        return out

    def _tab_changed(self, _index: int = 0) -> None:
        plate = self.tabs.currentIndex() == 0
        for b in (self.b_pdf, self.b_png, self.b_add):
            b.setVisible(plate)
        if not plate:  # once it is laid out
            self._plate_timer.start(0)

    # -------------------------------------------------------------- the end
    def _unremembered(self) -> bool:
        """Whether an author, an institution or a logo given here is in no plate, nor in the project."""
        if self.source is None:
            return False
        now, kept = self._block(), print_plates.block(self.document)
        return any(now[k] != kept.get(k, "") for k in ("author", "institution", "logos"))

    def reject(self) -> None:
        """*Chiudi*, Esc and the cross of the window. While a file is written they give it up."""
        if self._task is not None:
            self.stop()
            return
        if not self._closed and self._unremembered():
            answer = choice(self, "question", tr("Stampa vista"),
                            tr("Ricordare nel progetto autore, istituzione e loghi scritti qui, per le prossime tavole?"),
                            [tr("Ricorda"), tr("Chiudi senza ricordare")], cancel=tr("Resta"))
            if answer is None:
                return
            if answer == 0:
                if any(n in self._new for n in self.logos) and not self._has_folder(
                        tr("Il progetto non è ancora salvato. I loghi si tengono accanto al progetto: salvalo per ricordarli.")):
                    return
                self.remember()
        super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt name
        if self._closed:
            super().closeEvent(event)
            return
        self.reject()
        if not self._closed:
            event.ignore()

    def done(self, result: int) -> None:
        """Closed, whatever the way: the preview stopped, the last choices kept, the temporary folder gone."""
        if not self._closed:
            self._closed = True
            self._plate_timer.stop()
            self._stop_drawing()
            self._image = None
            if self.source is not None:
                put = self.settings.setValue
                put("print/paper", self.paper.currentData())
                put("print/landscape", "true" if self.orientation.currentData() else "false")
                put("print/hide", "true" if self.hide_box.isChecked() else "false")
                for key in (GRID, NORTH, LEGEND, DRAWINGS):
                    put(f"print/{key}", "true" if self._wanted[key] else "false")
                put("print/drawings_off", ",".join(k for k, t in self.group_ticks.items() if not t.isChecked()))
            self._tmp.cleanup()
        super().done(result)


__all__ = ["PrintDialog", "PlanSource", "ModelSource", "read_scale", "scale_text", "reason"]
