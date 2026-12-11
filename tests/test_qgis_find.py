"""Where the Python of QGIS is on a Mac: the builds of QGIS keep it in different places (``Contents/MacOS/bin`` up to
3.42, the Python framework of the bundle in others). Without it the project of QGIS cannot be written: said plainly
instead of a ``TypeError`` from ``subprocess`` (a user on 2.2.0)."""
from __future__ import annotations

import os
import stat

import pytest

from pyarchinit_photogrammetry.io import qgis_link


def _app(tmp_path, python: str | None):
    app = tmp_path / "QGIS-test.app"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    if python:
        exe = app / python
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text("#!/bin/sh\n")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return app


@pytest.mark.parametrize("python", ["Contents/MacOS/bin/python3",
                                    "Contents/Frameworks/Python.framework/Versions/3.12/bin/python3",
                                    "Contents/MacOS/python3"])
def test_the_python_of_qgis_is_found_where_the_build_keeps_it(tmp_path, monkeypatch, python):
    app = _app(tmp_path, python)
    monkeypatch.setattr(qgis_link.sys, "platform", "darwin")
    monkeypatch.setenv("PPG_QGIS", str(app))
    q = qgis_link.find_qgis()
    assert q is not None and q.app == str(app) and q.python == str(app / python)


def test_a_qgis_without_python_is_said_plainly(tmp_path, monkeypatch):
    app = _app(tmp_path, None)
    monkeypatch.setattr(qgis_link.sys, "platform", "darwin")
    monkeypatch.setenv("PPG_QGIS", str(app))
    q = qgis_link.find_qgis()
    assert q is not None and q.python is None
    with pytest.raises(RuntimeError, match="Python di QGIS"):
        qgis_link.build_project(tmp_path / "p.qgs", "EPSG:32640", {}, [], qgis=q)
    assert not os.path.exists(tmp_path / "p.qgs")
