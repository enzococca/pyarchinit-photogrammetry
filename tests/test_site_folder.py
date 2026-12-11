"""The folder of a site built again on a disk that is not a Mac one (exFAT, FAT, a network share): macOS keeps there
a ``._name`` file beside each file and removes it with its file, so a removal that lists both finds one gone. A
removal stopped halfway leaves a folder the next build still knows as a site."""
from __future__ import annotations

import contextlib
import os
import shutil

import pytest

from pyarchinit_photogrammetry.io import site


def _site(folder):
    (folder / "app").mkdir(parents=True)
    (folder / "data").mkdir()
    (folder / "app" / "viewer.js").write_text("x")
    (folder / "app" / "._viewer.js").write_bytes(b"\0" * 8)
    (folder / "data" / "ortho.tif").write_bytes(b"1")
    (folder / "index.html").write_text("<html>")
    (folder / site.MANIFEST).write_text('{"format": "%s"}' % site.FORMAT)
    assert site.folder_kind(folder) == "site"


def test_a_file_gone_with_its_companion_is_no_error(tmp_path, monkeypatch):
    folder = tmp_path / "sito"
    _site(folder)
    real = os.unlink

    def unlink(path, *a, **k):  # as macOS on exFAT: the ._ companion goes with its file (whichever is listed first)
        real(path, *a, **k)
        name = os.fsdecode(path)
        base, head = os.path.basename(name), os.path.dirname(name)
        other = base[2:] if base.startswith("._") else "._" + base
        with contextlib.suppress(FileNotFoundError):
            real(os.path.join(head, other), *a, **k)

    monkeypatch.setattr(os, "unlink", unlink)
    site._prepare(folder)
    assert not (folder / "app").exists() and not (folder / site.MANIFEST).exists()


def test_a_removal_stopped_halfway_leaves_a_site(tmp_path, monkeypatch):
    folder = tmp_path / "sito"
    _site(folder)
    real = shutil.rmtree

    def rmtree(path, *a, **k):
        if os.path.basename(os.fspath(path)) == "data":
            raise PermissionError("in use")
        return real(path, *a, **k)

    monkeypatch.setattr(shutil, "rmtree", rmtree)
    with pytest.raises(PermissionError):
        site._prepare(folder)
    assert site.folder_kind(folder) == "site"  # the manifest goes last
