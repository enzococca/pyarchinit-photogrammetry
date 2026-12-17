"""*File > Esporta > Esporta per Metashape / per WebODM*: the folder written through the worker, a summary shown."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PPG_RENDERER", "software")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _settle(qapp) -> None:
    from PySide6.QtCore import QCoreApplication, QEvent

    for _ in range(4):
        qapp.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _wait(w, qapp, seconds: float = 60.0) -> None:
    end = time.monotonic() + seconds
    while w.runner.busy and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.01)
    _settle(qapp)
    assert not w.runner.busy


def test_export_for_metashape_and_webodm_from_the_menu(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    sys.path.insert(0, str(Path(__file__).parent))
    from test_exchange import _chunk

    from pyarchinit_photogrammetry.gui import main_window as mw
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    ch = _chunk(tmp_path)
    ch.document.save()
    w = MainWindow(ch.document, autoconnect=False, check_updates=False)
    w.runner.show_dialog = False
    w.show()
    _settle(qapp)
    shown = []
    monkeypatch.setattr(w, "_info", lambda title, text: shown.append((title, text)))
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(mw.QFileDialog, "getExistingDirectory", lambda *a, **k: str(out))
    try:
        texts = [a.text() for a in w.export_menu.actions()]
        assert "Esporta per Metashape..." in texts and "Esporta per WebODM..." in texts
        monkeypatch.setattr(mw.ParamDialog, "ask", lambda *a, **k: {"products": True, "max_points": 0})
        w.export_for_metashape()
        _wait(w, qapp)
        assert (out / "Saggio_metashape" / "cameras.out").exists()
        monkeypatch.setattr(mw.ParamDialog, "ask", lambda *a, **k: {"photos": "copy"})
        w.export_for_webodm()
        _wait(w, qapp)
        assert len(list((out / "Saggio_webodm" / "images").iterdir())) == len(ch.cameras)
        assert [t for t, _ in shown] == ["Metashape", "WebODM"]
    finally:
        w.setWindowModified(False)
        w.close()
        _settle(qapp)
