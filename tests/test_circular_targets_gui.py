"""The circular coded targets in the window: the detection dialog, the batch step and the printing dialogs list them
(offscreen, the dialogs answered by the test)."""
from __future__ import annotations

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")

CIRCULAR = {"circular_12bit", "circular_14bit", "circular_16bit", "circular_20bit"}


@pytest.fixture
def window(tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    from pyarchinit_photogrammetry.core.document import Document
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    doc = Document()
    doc.add_chunk()
    w = MainWindow(doc, autoconnect=False, check_updates=False)
    w.runner.show_dialog = False
    yield w, app
    w.setWindowModified(False)
    w.close()


def test_dialogs_list_the_circular_targets(window, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.gui import batch_dialog
    from pyarchinit_photogrammetry.gui import main_window as mw

    w, app = window
    asked = {}

    def ask(_parent, title, fields, intro=""):
        asked[title] = {f.name: f for f in fields}
        if title == "Fogli di target":
            return {"path": str(tmp_path / "t.svg"), "target_type": "circular_12bit", "codes": "1,7",
                    "size": 40.0, "single": True, "page": "A4"}
        return None

    monkeypatch.setattr(mw.ParamDialog, "ask", ask)
    monkeypatch.setattr(mw.QDesktopServices, "openUrl", lambda *a: True)
    for action in (w.detect_markers, w.print_targets, w.print_scalebar, w.print_turntable):
        action()
    for title in ("Rileva marker", "Fogli di target", "Barra di scala stampabile", "Tappetino turntable"):
        types = {value for value, _ in asked[title]["target_type"].choices}
        assert CIRCULAR <= types, title
    assert CIRCULAR <= {value for value, _ in mw.TARGET_TYPES}
    assert CIRCULAR <= {value for value, _ in batch_dialog.TARGETS}
    # the sheet asked for was written: one SVG page per target, the number under it
    pages = sorted(tmp_path.glob("t_*.svg"))
    assert len(pages) == 2 and "target 7" in pages[1].read_text()
