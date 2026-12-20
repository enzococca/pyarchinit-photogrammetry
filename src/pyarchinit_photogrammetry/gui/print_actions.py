"""*Stampa vista...* in the window: one action for the menu File, the rails of the two views, the classic bar and the
right click, on when the view in front has something to print; its window is :class:`.print_dialog.PrintDialog`. A mixin
of :class:`.main_window.MainWindow`."""
from __future__ import annotations

import logging
import math
from pathlib import Path

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QMenu

from ..io import print_plates
from .i18n import tr

log = logging.getLogger("pyarchinit_photogrammetry.gui")


def in_area_of_use(crs: str, x: float, y: float) -> bool:
    """Whether a point is a place of ``crs``: in the area its definition gives, with some margin."""
    from pyproj import CRS, Transformer

    try:
        system = CRS.from_user_input(crs).to_2d()
        area = system.area_of_use
        lon, lat = Transformer.from_crs(system, system.geodetic_crs, always_xy=True).transform(x, y)
    except Exception:  # noqa: BLE001 - no system, or one that says nothing
        return False
    if not (math.isfinite(lon) and math.isfinite(lat)):
        return False
    if area is None:
        return True
    west, east = area.west - 1, (area.east if area.east >= area.west else area.east + 360) + 1
    return area.south - 1 <= lat <= area.north + 1 and any(west <= lon + turn <= east for turn in (-360, 0, 360))


class PrintActions:
    def _connect_print(self) -> None:
        """Once the actions and the views are made."""
        self.stack.currentChanged.connect(lambda _i: self._update_print_action())
        self.tabs.currentChanged.connect(lambda _i: self._update_print_action())
        self.ortho_view.raster_loaded.connect(self._update_print_action)
        self.model_view.view_changed.connect(lambda _k: self._update_print_action())
        self.refreshed.connect(self._update_print_action)
        self.file_menu.aboutToShow.connect(self._update_print_action)
        self.ortho_view.context_actions = [self.a_print_view]
        self.model_view.rail.extend_group("view", [None, (self.a_print_view, tr("Stampa vista"))])
        self.model_view.canvas.menu_requested.connect(self._model_menu)
        self._update_print_action()

    def _print_source(self):
        """What the view in front shows, for the window of the prints: its source and "", or None and the reason."""
        from . import model_prints
        from .print_dialog import ModelSource, PlanSource

        if self.runner.busy:
            return None, tr("Un'elaborazione è in corso: la vista si stampa quando è finita.")
        view = self.tabs.currentWidget() if self.stack.currentWidget() is self.tabs else None
        if view is self.model_view:
            if model_prints.kind_of(view) is None:
                return None, tr("La vista 3D è vuota: mostra prima una nuvola o un modello.")
            return lambda: ModelSource(view), ""
        if view is self.ortho_view:
            if view.tr is None:
                return None, tr("Costruisci prima l'ortofoto o il DEM.")
            return lambda: PlanSource(view, self._print_crs(), self._frame_entry(), self._zone_names(),
                                      self._unit_definitions(), self._layer_names()), ""
        return None, tr("Si stampa quello che mostrano le viste «Modello» e «Ortofoto / DEM»: aprine una.")

    def _update_print_action(self, *_args) -> None:
        if not hasattr(self, "a_print_view"):
            return
        source, why = self._print_source()
        kept = not self.runner.busy and bool(print_plates.entries(self.doc))  # the plates are there without a view too
        self.a_print_view.setEnabled(source is not None or kept)
        tip = tr("Quello che la vista mostra su un foglio, in scala: anteprima, cartiglio, PDF o PNG, e le tavole del progetto")
        key = self.a_print_view.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
        self.a_print_view.setToolTip(f"{tr('Stampa vista')} ({key}): {why or tip}")
        self.a_print_view.setStatusTip(why or tip)

    def _print_crs(self) -> str | None:
        """The system of the 2D view; None for an empty frame that is no place in the world (drawings in coordinates of
        their own)."""
        crs, view = self.chunk.crs if self.chunk is not None else None, self.ortho_view
        if view.kind == "frame" and view.path is None and self._frame_entry() is None and crs:
            middle = view.sceneRect().center()
            if not in_area_of_use(crs, *view.world(middle)):
                return None
        return crs

    def _zone_names(self) -> list | None:
        """The classes of the zoning shown, as intervals of its index; None when the raster is none."""
        view, ch = self.ortho_view, self.chunk
        if view.kind != "zones" or view.path is None or ch is None:
            return None
        for z in ((ch.meta.get("multispectral") or {}).get("zoning") or {}).values():
            try:
                if (ch.data_dir / z["raster"]).resolve() != Path(view.path).resolve():
                    continue
                breaks = [float(b) for b in z["breaks"]]
            except (KeyError, TypeError, ValueError, OSError):
                continue
            if not breaks:
                return None
            it, en = ([f"{b:.2f}" for b in breaks] for _ in (0, 1))
            it = [t.replace(".", ",") for t in it]
            out = [(f"< {it[0]}", f"< {en[0]}")]
            out += [(f"{it[i]} – {it[i + 1]}", f"{en[i]} – {en[i + 1]}") for i in range(len(breaks) - 1)]
            return [*out, (f"> {it[-1]}", f"> {en[-1]}")]
        return None

    def _unit_definitions(self) -> dict:
        """The short definition of the units drawn, from their records in PyArchInit: ``(type, area, number)`` -> text. Empty
        without a database, or when it does not answer: the legend has the numbers then."""
        units = [u for u in self.shown_units if u.us and u.tipo != "UT"]
        site = self.project_site()
        if self.pa is None or not units:
            return {}
        out: dict = {}
        try:
            for row in self.pa.us_rows(dict.fromkeys(u.sito or site for u in units)):
                said = str(row.get("d_stratigrafica") or row.get("d_interpretativa") or "").strip()
                if said:
                    tipo, area, us = (str(row.get(k) or "").strip() for k in ("unita_tipo", "area", "us"))
                    out.setdefault(((tipo or "US").upper(), area, us), set()).add(said)
        except Exception as exc:  # noqa: BLE001 - a database that does not answer is no reason not to print
            log.warning("print: the records of the units were not read (%s)", type(exc).__name__)
            return {}
        return {key: said.pop() for key, said in out.items() if len(said) == 1}  # one number in two sites: not said which

    def _layer_names(self) -> dict:
        """The names, in Italian and in English, that the plugins give their layers in the register of the chunk."""
        from ..core import layers

        out = {}
        for record in layers.stored(self.chunk) if self.chunk is not None else ():
            if isinstance(record.get("name"), dict):
                pair = layers.title(record, "it"), layers.title(record, "en")
                out.update(dict.fromkeys(pair, pair))
        return out

    def print_view(self) -> None:
        """*Stampa vista...* (Ctrl+P)."""
        from .print_dialog import PrintDialog

        make, why = self._print_source()
        doc = self.doc
        if make is None and (self.runner.busy or not print_plates.entries(doc)):
            self._warn(why)
            return
        try:
            source = make() if make is not None else None
            if source is not None and source.shown is None:
                source, why = None, tr("La vista non mostra niente.")
            dialog = PrintDialog(doc, source, why, label=self.chunk.label if self.chunk is not None else "",
                                 modified=lambda: self.setWindowModified(True), save=self.save_document, parent=self)
        except Exception as exc:  # noqa: BLE001 - a raster whose file is gone, a system or a project that cannot be read
            self._exc(tr("La vista non si può stampare"), exc)
            return
        dialog.setModal(True)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
        self._update_print_action()

    def _model_menu(self, pos) -> None:
        """Right click, without dragging, on the 3D view."""
        view = self.model_view
        self._update_print_action()
        menu = QMenu(view)
        menu.setToolTipsVisible(True)
        menu.addAction(view.b_top.icon(), tr("Dall'alto"), view.canvas.top_view)
        menu.addAction(view.b_reset.icon(), tr("Vista iniziale"), view.canvas.reset_view)
        menu.addAction(view.a_ortho)
        menu.addSeparator()
        menu.addAction(self.a_print_view)
        menu.exec(pos)
        menu.deleteLater()
