"""The tone of the photos levelled over metres in the seamless mosaic (``tone_sigma``): only there, never on the
values of a float source, recorded with the orthomosaic and off for the files made before it."""
from __future__ import annotations

import shutil

import numpy as np
import pytest
import rasterio

from pyarchinit_photogrammetry.engine import ortho, visibility


def _copy(processed, tmp_path, name="copia"):
    import pyarchinit_photogrammetry as ppg

    doc, _ch, _ = processed
    d = tmp_path / name
    d.mkdir()
    shutil.copy2(doc.path, d / doc.path.name)
    shutil.copytree(doc.files_dir, d / doc.files_dir.name)
    shutil.copytree(doc.path.parent / "photos", d / "photos")
    out = ppg.Document.open(d / doc.path.name)
    return out, out.chunk


def _read(path):
    with rasterio.open(path) as src:
        return src.read()


@pytest.fixture
def uneven(processed, tmp_path, monkeypatch):
    """A copy of the trench whose photos are read with exposures 12 % apart, every other one darker: the seams the
    levelling has to take away."""
    real = visibility.read_photo

    def darker(cam, flags=None):
        img = real(cam) if flags is None else real(cam, flags)
        return np.clip(img * (0.88 if cam.key % 2 else 1.0), 0, 255).astype(np.uint8)

    monkeypatch.setattr(ortho, "read_photo", darker)
    _doc, ch = _copy(processed, tmp_path)
    return ch, tmp_path


def _build(ch, tmp_path, name, **kw):
    return _read(ortho.build_orthomosaic(ch, resolution=0.01, colour_correction=False, out_path=tmp_path / name,
                                         **kw))


def test_only_the_seamless_mosaic_is_levelled(uneven):
    ch, tmp = uneven
    flat = _build(ch, tmp, "flat.tif", tone_sigma=0)
    level = _build(ch, tmp, "level.tif")
    assert np.array_equal(flat[3], level[3])
    assert np.abs(flat[:3].astype(int) - level[:3]).max() >= 3  # the exposures of the photos met somewhere
    for blending in ("disabled", "average"):  # one photo per cell, or all of them: the same bit for bit
        assert np.array_equal(_build(ch, tmp, f"{blending}0.tif", blending=blending, tone_sigma=0),
                              _build(ch, tmp, f"{blending}1.tif", blending=blending))


def test_float_values_are_never_levelled(uneven):
    """Reflectance and temperatures: the values of the source as they are, whatever ``tone_sigma`` says."""
    ch, tmp = uneven

    def values(cam):
        return ortho.read_photo(cam).astype(np.float32) / 255.0

    a = _read(ortho.build_orthomosaic(ch, resolution=0.01, source=values, out_path=tmp / "a.tif", tone_sigma=0))
    b = _read(ortho.build_orthomosaic(ch, resolution=0.01, source=values, out_path=tmp / "b.tif"))
    assert np.array_equal(a, b, equal_nan=True)


def test_without_tone_the_levelling_is_never_made(uneven, monkeypatch):
    ch, tmp = uneven
    before = _build(ch, tmp, "before.tif", tone_sigma=0)

    def never(*_a, **_k):
        raise AssertionError("levelled with tone_sigma 0")

    monkeypatch.setattr(ortho, "_Tone", never)
    assert np.array_equal(_build(ch, tmp, "after.tif", tone_sigma=0), before)


def test_the_tone_is_recorded_and_old_files_read_as_without_it():
    assert ortho.stored_tone(None) == 0.0
    assert ortho.stored_tone({"blending": "mosaic", "blend_sigma": 8.0}) == 0.0  # made before the levelling
    assert ortho.stored_tone({"blending": "mosaic", "blend_sigma": 8.0, "tone_sigma": 64.0}) == 64.0
    assert ortho.stored_tone({"blending": "disabled", "tone_sigma": 64.0}) == 0.0
    assert ortho.stored_tone({"blending": "mosaic", "tone_sigma": 64.0}) == 0.0  # before the seamless mosaic


def test_context_levels_the_mosaic_of_colours_only(processed):
    _doc, ch, _ = processed
    surf = ortho._surface(ch, 0.01, "dem", None, None)

    def ctx(**kw):
        return ortho._context(ch, 0.01, ch.aligned_cameras, surf, None, **kw)

    assert ctx(tone_sigma=64.0).tone_sigma == 64.0
    assert ctx().tone_sigma == 0.0  # off unless asked (previews, elevations, texture of a terrain)
    assert ctx(blending="disabled", tone_sigma=64.0).tone_sigma == 0.0
    assert ctx(blending="average", tone_sigma=64.0).tone_sigma == 0.0
    assert ctx(tone_sigma=64.0, float_output=True).tone_sigma == 0.0


def test_command_line_width_in_metres(processed, tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc, ch = _copy(processed, tmp_path)
    run = CliRunner()
    r = run.invoke(app, ["ortho", str(doc.path), "--resolution", "0.01", "--tone-width", "0.5"])
    assert r.exit_code == 0, r.output + repr(r.exception)
    import pyarchinit_photogrammetry as ppg

    meta = ppg.Document.open(doc.path).chunk.meta["orthomosaic"]
    assert meta["tone_sigma"] == pytest.approx(50.0)
    r = run.invoke(app, ["ortho", str(doc.path), "--resolution", "0.01", "--tone-width", "0"])
    assert r.exit_code == 0, r.output + repr(r.exception)
    assert ppg.Document.open(doc.path).chunk.meta["orthomosaic"]["tone_sigma"] == 0.0
