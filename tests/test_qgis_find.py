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
    (app / "Contents" / "MacOS").mkdir(parents=True)  # parents: a test may put two apps in two folders
    if python:
        exe = app / python
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text("#!/bin/sh\n")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return app


@pytest.mark.parametrize("python", ["Contents/MacOS/bin/python3",
                                    "Contents/Frameworks/Python.framework/Versions/3.12/bin/python3",
                                    "Contents/MacOS/python3",
                                    "Contents/MacOS/python3.12"])  # QGIS 3.44 on a user's Mac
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
    monkeypatch.setattr(qgis_link.glob, "glob", lambda pattern: [])  # no other QGIS in /Applications
    q = qgis_link.find_qgis()
    assert q is not None and q.python is None
    with pytest.raises(RuntimeError, match="Python di QGIS"):
        qgis_link.build_project(tmp_path / "p.qgs", "EPSG:32640", {}, [], qgis=q)
    assert not os.path.exists(tmp_path / "p.qgs")


def test_the_newest_python_and_never_a_config_script(tmp_path, monkeypatch):
    app = _app(tmp_path, "Contents/MacOS/python3.9")
    for name in ("python3.12", "python3.12-config"):
        exe = app / "Contents" / "MacOS" / name
        exe.write_text("#!/bin/sh\n")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    assert qgis_link._mac_python(app) == app / "Contents" / "MacOS" / "python3.12"


def test_the_data_of_proj_and_gdal_where_the_build_keeps_them(tmp_path, monkeypatch):
    app = _app(tmp_path, "Contents/MacOS/python3.12")
    share = app / "Contents" / "Resources" / "share"
    (share / "proj").mkdir(parents=True)
    (share / "proj" / "proj.db").write_bytes(b"")
    (share / "gdal").mkdir()
    (share / "gdal" / "gdalvrt.xsd").write_text("")
    monkeypatch.setattr(qgis_link.sys, "platform", "darwin")
    monkeypatch.setenv("PPG_QGIS", str(app))
    q = qgis_link.find_qgis()
    assert q.env["PROJ_DATA"] == q.env["PROJ_LIB"] == str(share / "proj") and q.env["GDAL_DATA"] == str(share / "gdal")


def test_the_wrapper_of_a_vcpkg_build_before_its_bare_interpreter(tmp_path):
    """QGIS 3.44 and 4.x for macOS (built with vcpkg): ``MacOS/python3.12`` starts only with a PYTHONHOME, which the
    program takes away; ``MacOS/python`` is the script that sets it (the one the install notes run pip with)."""
    app = _app(tmp_path, "Contents/MacOS/python3.12")
    wrapper = app / "Contents" / "MacOS" / "python"
    wrapper.write_text("#!/bin/sh\n")
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
    assert qgis_link._mac_python(app) == wrapper


def test_a_folder_named_like_python_is_no_interpreter(tmp_path):
    app = _app(tmp_path, None)
    (app / "Contents" / "MacOS" / "python3.12").mkdir()
    assert qgis_link._mac_python(app) is None


def test_the_first_qgis_with_a_python_wins(tmp_path, monkeypatch):
    """Two QGIS installed, the first in the order without a usable Python: the other one is taken."""
    bare = _app(tmp_path / "z", None)  # first in the reverse order of the names, as QGIS.app before QGIS-LTR.app
    good = _app(tmp_path / "a", "Contents/MacOS/bin/python3")
    monkeypatch.setattr(qgis_link.sys, "platform", "darwin")
    monkeypatch.delenv("PPG_QGIS", raising=False)
    monkeypatch.setattr(qgis_link.glob, "glob", lambda pattern: [str(good), str(bare)] if "QGIS" in pattern else [])
    q = qgis_link.find_qgis()
    assert q.app == str(good) and q.python == str(good / "Contents/MacOS/bin/python3")


def test_the_data_of_proj_anywhere_in_the_bundle(tmp_path, monkeypatch):
    app = _app(tmp_path, "Contents/MacOS/python")
    deep = app / "Contents" / "Resources" / "vcpkg" / "share" / "proj"
    deep.mkdir(parents=True)
    (deep / "proj.db").write_bytes(b"")
    assert qgis_link._mac_data(app, "proj.db", "proj") == deep
    assert qgis_link._mac_data(app, "gdalvrt.xsd", "gdal") == app / "Contents" / "Resources" / "gdal"
