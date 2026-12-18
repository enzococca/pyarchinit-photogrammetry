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


def _window(qapp, tmp_path, monkeypatch):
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
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(mw.QFileDialog, "getExistingDirectory", lambda *a, **k: str(out))
    return w, mw, out


def test_metashape_pro_option_greyed_out_without_it(qapp, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.gui.dialogs import ParamDialog
    from pyarchinit_photogrammetry.integrations import metashape_pro

    monkeypatch.setattr(metashape_pro, "find_metashape_pro", lambda setting=None, **k: None)
    w, mw, out = _window(qapp, tmp_path, monkeypatch)
    asked = []

    def ask(cls, parent, title, fields, intro=""):
        asked.append(fields)
        d = ParamDialog(title, fields, None, intro)
        asked.append(d)
        return None

    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(ask))
    try:
        w.export_for_metashape()
        fields = {f.name: f for f in asked[0]}
        assert fields["psx"].enabled is False and fields["psx"].default is False
        assert "Metashape Pro" in fields["psx"].tip and fields["open_psx"].enabled is False
        assert fields["metashape_path"].kind == "file_open" and fields["metashape_path"].default == ""
        d = asked[1]
        assert not d.widgets["psx"][1].isEnabled() and d.widgets["products"][1].isEnabled()
        # a program chosen in the dialog (Sfoglia) enables the options at once
        exe = tmp_path / "MetashapePro.app" / "Contents" / "MacOS" / "MetashapePro"
        exe.parent.mkdir(parents=True)
        exe.write_text("")
        d.widgets["metashape_path"][1].edit.setText(str(tmp_path / "MetashapePro.app"))
        assert d.widgets["psx"][1].isEnabled() and d.widgets["optimize"][1].isEnabled()
        assert not d.widgets["psx"][1].isChecked()
        d.widgets["metashape_path"][1].edit.setText(str(tmp_path / "nothing"))
        assert not d.widgets["psx"][1].isEnabled()
        d.deleteLater()
    finally:
        w.setWindowModified(False)
        w.close()
        _settle(qapp)


@pytest.mark.skipif(os.name == "nt", reason="the fake Metashape is a shell script")
def test_metashape_pro_project_from_the_menu(qapp, tmp_path, monkeypatch):
    import stat

    from pyarchinit_photogrammetry.integrations import metashape_pro

    fake = Path(__file__).parent / "fake_metashape" / "run_fake.py"
    exe = tmp_path / "bin" / "MetashapePro"
    exe.parent.mkdir()
    exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n')
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(metashape_pro, "find_metashape_pro", lambda setting=None, **k: exe)
    w, mw, out = _window(qapp, tmp_path, monkeypatch)
    shown, asked = [], []
    monkeypatch.setattr(w, "_info", lambda title, text: shown.append(text))

    def ask(cls, parent, title, fields, intro=""):
        asked.append({f.name: f for f in fields})
        return {"products": False, "max_points": 0, "psx": True, "open_psx": False, "optimize": True,
                "metashape_path": str(exe)}

    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(ask))
    try:
        w.export_for_metashape()
        _wait(w, qapp)
        assert asked[0]["psx"].enabled and asked[0]["psx"].default is False  # a plain export stays plain
        assert asked[0]["metashape_path"].default == str(exe)
        assert (out / "Saggio_metashape" / "Saggio.psx").exists()
        assert "Saggio.psx" in shown[0] and "8" in shown[0]
    finally:
        w.setWindowModified(False)
        w.close()
        _settle(qapp)


def test_metashape_pro_wrong_saved_path_says_so(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    from pyarchinit_photogrammetry.integrations import metashape_pro

    monkeypatch.delenv("PPG_METASHAPE", raising=False)
    monkeypatch.setattr(metashape_pro, "standard_locations", lambda platform=None, home=None: [])
    w, mw, out = _window(qapp, tmp_path, monkeypatch)
    w.settings.setValue("metashape/pro_path", str(tmp_path / "moved" / "MetashapePro.app"))
    asked = []
    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(lambda cls, p, t, fields, intro="": asked.append(
        {f.name: f for f in fields})))
    try:
        w.export_for_metashape()
        f = asked[0]
        assert not f["psx"].enabled and "moved" in f["psx"].tip
        assert f["metashape_path"].default.endswith("MetashapePro.app")
    finally:
        w.settings.remove("metashape/pro_path")
        w.setWindowModified(False)
        w.close()
        _settle(qapp)


def test_metashape_pro_wrong_variable_said_in_italian(qapp, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.integrations import metashape_pro

    monkeypatch.setenv("PPG_METASHAPE", str(tmp_path / "gone" / "MetashapePro"))
    monkeypatch.setattr(metashape_pro, "standard_locations", lambda platform=None, home=None: [])
    w, mw, out = _window(qapp, tmp_path, monkeypatch)
    w.settings.remove("metashape/pro_path")
    asked = []
    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(lambda cls, p, t, fields, intro="": asked.append(
        {f.name: f for f in fields})))
    try:
        w.export_for_metashape()
        tip = asked[0]["psx"].tip
        assert "PPG_METASHAPE" in tip and "gone" in tip and "not found" not in tip and "non si trova" in tip
    finally:
        w.setWindowModified(False)
        w.close()
        _settle(qapp)
