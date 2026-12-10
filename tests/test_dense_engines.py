"""The engines of the dense cloud offered and accepted are those this computer has: OpenMVS only with its two
programs on the PATH, COLMAP's PatchMatch only with a CUDA build of pycolmap. A Windows user chose OpenMVS from the
dialog of 2.2.0 and got "[WinError 2] file not found" from subprocess (the application does not bundle OpenMVS)."""
from __future__ import annotations

import pytest

from pyarchinit_photogrammetry.engine import dense, upstream


def test_openmvs_is_available_only_with_both_programs(monkeypatch):
    found = {}
    monkeypatch.setattr(dense.shutil, "which", lambda name: found.get(name))
    assert not dense.openmvs_available()
    found["InterfaceCOLMAP"] = "/x/InterfaceCOLMAP"
    assert not dense.openmvs_available()
    found["DensifyPointCloud"] = "/x/DensifyPointCloud"
    assert dense.openmvs_available()


def test_colmap_is_available_only_with_cuda(monkeypatch):
    monkeypatch.setattr(upstream, "colmap_gpu", lambda: [])
    assert not dense.colmap_dense_available()
    monkeypatch.setattr(upstream, "colmap_gpu", lambda: ["cuda"])
    assert dense.colmap_dense_available()


def test_missing_engines_are_refused_with_a_clear_message(monkeypatch):
    monkeypatch.setattr(dense.shutil, "which", lambda name: None)
    monkeypatch.setattr(upstream, "colmap_gpu", lambda: [])
    with pytest.raises(dense.EngineMissing, match="OpenMVS"):
        dense.check_backend("openmvs")
    with pytest.raises(dense.EngineMissing, match="CUDA"):
        dense.check_backend("colmap")
    dense.check_backend("cpu")  # the built-in engines are always there
    dense.check_backend("auto")


def test_the_dialog_lists_only_the_engines_present(monkeypatch):
    monkeypatch.setattr(dense.shutil, "which", lambda name: None)
    monkeypatch.setattr(upstream, "colmap_gpu", lambda: [])
    keys = [k for k, _ in dense.backend_choices()]
    assert keys[:2] == ["auto", "cpu"] and "openmvs" not in keys and "colmap" not in keys
    monkeypatch.setattr(dense.shutil, "which", lambda name: "/x/" + name)
    monkeypatch.setattr(upstream, "colmap_gpu", lambda: ["cuda"])
    keys = [k for k, _ in dense.backend_choices()]
    assert "openmvs" in keys and "colmap" in keys
