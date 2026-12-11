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


@pytest.mark.parametrize("width, step", [(1000, 3), (1001, 2), (7, 7)])
def test_a_coarser_raster_averages_whole_blocks(tmp_path, width, step):
    """Each pixel of a coarser raster is the average of a whole block of ``step`` x ``step`` source pixels, the
    partial block at the right and bottom edges left out: a rectangle GDAL has to round would drift by up to a pixel."""
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    src = tmp_path / "ramp.tif"
    ramp = np.tile(np.arange(width, dtype=np.float32), (step * 2 + 1, 1))
    with rasterio.open(src, "w", driver="GTiff", width=width, height=ramp.shape[0], count=1, dtype="float32",
                       transform=from_origin(100.0, 50.0, 0.5, 0.5)) as dst:
        dst.write(ramp, 1)
    info = site._raster_info(src)
    vrt = site._vrt(tmp_path / "r.vrt", info, [(src, 1, None)], "Float32", site._Shift(0.0, 0.0, 0.0), False,
                    step=step)
    with rasterio.open(vrt) as r:
        out = r.read(1)
        assert r.width == width // step and r.height == ramp.shape[0] // step
        assert r.transform.a == 0.5 * step and r.transform.c == 100.0 and r.transform.f == 50.0
    expected = ramp[0, :(width // step) * step].reshape(-1, step).mean(axis=1)
    assert np.allclose(out[0], expected, atol=1e-3)


def test_the_size_of_a_unit_of_the_orthophoto_in_metres():
    """``ortho_resolution`` is in metres whatever the reference system: feet and degrees are converted."""
    from pyproj import CRS
    from rasterio.transform import from_origin

    def info(epsg, x, y):
        return {"wkt": CRS.from_epsg(epsg).to_wkt() if epsg else "", "transform": from_origin(x, y, 1e-4, 1e-4),
                "width": 10, "height": 10}

    assert site._metres_a_unit(info(32640, 500000, 2600000)) == pytest.approx(1.0)
    assert site._metres_a_unit(info(2263, 1000000, 200000)) == pytest.approx(0.3048006, rel=1e-5)  # US survey foot
    assert site._metres_a_unit(info(4326, 57.0, 23.6)) == pytest.approx(111320 * 0.9165, rel=0.01)  # a degree at 23.6°
    assert site._metres_a_unit(info(None, 0, 0)) == 1.0  # a local frame: metres


def test_a_folder_with_only_the_files_of_the_system_is_empty(tmp_path):
    folder = tmp_path / "sito"
    folder.mkdir()
    (folder / ".DS_Store").write_bytes(b"x")
    (folder / "._index.html").write_bytes(b"x")
    assert site.folder_kind(folder) == "empty"
    (folder / "appunti.txt").write_text("mine")
    assert site.folder_kind(folder) == "other"


def _stopped_build(folder):
    """What a build stopped after the old site was removed leaves: its temporary folder, a part of ``data`` and the
    record of the publication, no manifest yet."""
    (folder / "data").mkdir(parents=True)
    (folder / "data" / "ortho.tif.ovr.tmp").write_bytes(b"1")
    (folder / ".ppg-site-4q8rdxow").mkdir()
    (folder / ".ppg-site-4q8rdxow" / "shade.tif").write_bytes(b"1")
    (folder / ".ppg-publish.json").write_text('{"project": "p"}')


def test_a_build_stopped_halfway_leaves_a_site(tmp_path):
    folder = tmp_path / "sito"
    _stopped_build(folder)
    assert site.folder_kind(folder) == "site"
    site._prepare(folder)
    assert sorted(p.name for p in folder.iterdir()) == [".ppg-publish.json"]  # the record of the publication kept


def test_a_folder_of_the_user_with_a_data_folder_is_not_a_site(tmp_path):
    folder = tmp_path / "mine"
    (folder / "data").mkdir(parents=True)
    (folder / "data" / "survey.csv").write_text("1")
    assert site.folder_kind(folder) == "other"
    (folder / "notes.txt").write_text("x")
    (folder / ".ppg-site-abc").mkdir()
    assert site.folder_kind(folder) == "other"  # a file of the user's beside the leftovers: never written


def test_the_record_of_the_publications_has_one_name():
    from pyarchinit_photogrammetry.io import site_publish

    assert site.PUBLISH_STATE == site_publish.STATE


def test_the_legend_of_a_raster_lays_its_ends_and_ramp_in_a_row():
    """The legend of a raster layer is a ``div.layer.group.legend`` (main.js ``legendRows``): the flex row of the
    layers was given to ``label.layer`` only, so the ramp (an empty span) had no width and the ends ran together
    ("683 m754 m")."""
    import re
    from pathlib import Path

    css = (Path(site.__file__).parent.parent / "web" / "app" / "style.css").read_text(encoding="utf-8")
    rules = re.findall(r"([^{}]+)\{([^}]*)\}", css)
    flex = [sel for sel, body in rules if re.search(r"display\s*:\s*flex", body)]
    assert any(".legend" in sel for sel in flex), flex
