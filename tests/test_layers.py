"""The register of the layers of a chunk (core/layers.py): records published by plugins kept with the project,
virtual records of the program's own rasters, the raster calculator naming them by id, the plugin context."""
from __future__ import annotations

import numpy as np
import pytest


def _raster(path, value=1.0):
    import rasterio
    from rasterio.transform import from_origin

    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", width=20, height=10, count=1, dtype="float32",
                       crs="EPSG:32633", transform=from_origin(500000.0, 4500000.0, 0.1, 0.1)) as dst:
        dst.write(np.full((10, 20), value, "float32"), 1)
    return path


@pytest.fixture()
def chunk(tmp_path):
    import pyarchinit_photogrammetry as ppg

    doc = ppg.Document()
    ch = doc.add_chunk("Saggio")
    ch.crs = "EPSG:32633"
    doc.save(tmp_path / "scavo.ppg")
    return doc, ch


def test_publish_list_withdraw_and_the_project_keeps_them(chunk, tmp_path):
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.core import layers

    doc, ch = chunk
    _raster(ch.data_dir / "terrain/twi.tif")
    rec = layers.publish(ch, {"id": "twi", "name": {"it": "Umidità", "en": "Wetness"}, "path": "terrain/twi.tif",
                              "kind": "continuous", "legend": {"ramp": "water"}, "units": "",
                              "role": "evidence", "evidence": {"scale": "raw"}, "futuro": [1, 2]}, owner="terrain")
    assert rec["id"] == "terrain:twi" and rec["owner"] == "terrain" and rec["resolution"] == pytest.approx(0.1)
    assert len(rec["stamp"]) == 2 and rec["made"]
    again = layers.publish(ch, dict(rec, units="indice"))  # same id: replaced
    assert [r["id"] for r in layers.stored(ch)] == ["terrain:twi"] and again["units"] == "indice"
    doc.save()
    back = ppg.Document.open(tmp_path / "scavo.ppg").chunks[0]
    kept = layers.get(back, "terrain:twi")
    assert kept["futuro"] == [1, 2] and kept["evidence"] == {"scale": "raw"} and kept["role"] == "evidence"
    assert layers.title(kept, "en") == "Wetness"
    assert [r["id"] for r in layers.list_layers(back, owner="terrain")] == ["terrain:twi"]
    assert layers.withdraw(back, "terrain:twi") and not layers.withdraw(back, "terrain:twi")
    assert (back.data_dir / "terrain/twi.tif").exists()  # the file stays


def test_records_that_cannot_be_kept(chunk, tmp_path):
    from pyarchinit_photogrammetry.core import layers

    _doc, ch = chunk
    outside = _raster(tmp_path / "fuori.tif")
    for bad, words in (({"name": "a", "path": "x.tif", "kind": "continuous"}, "id"),
                       ({"id": "a", "path": "x.tif", "kind": "continuous"}, "name"),
                       ({"id": "a", "name": "a", "path": "x.tif", "kind": "colori"}, "kind"),
                       ({"id": "a", "name": "a", "path": str(outside), "kind": "continuous"}, "folder of the chunk"),
                       ({"id": "a", "name": "a", "path": "manca.tif", "kind": "continuous"}, "no file")):
        with pytest.raises(ValueError, match=words):
            layers.publish(ch, bad, owner="prova")
    assert layers.stored(ch) == []


def test_virtual_records_of_the_program_and_the_calculator_names(chunk):
    from pyarchinit_photogrammetry.core import layers
    from pyarchinit_photogrammetry.engine import rastercalc

    _doc, ch = chunk
    dem = _raster(ch.own_product_path("dem"), 100.0)
    ch._set_product("dem", dem)
    _raster(ch.data_dir / "terrain/slope.tif")
    ch._set_product("slope", ch.data_dir / "terrain/slope.tif")
    _raster(ch.data_dir / "terrain/tpi.tif")
    layers.publish(ch, {"id": "terrain:tpi", "name": "TPI", "path": "terrain/tpi.tif", "kind": "continuous"})
    found = {r["id"]: r for r in layers.list_layers(ch)}
    assert found["program:dem"]["heights"] and found["program:slope"]["units"] == "°"
    assert found["program:slope"]["name"] == {"it": "Pendenza", "en": "Slope"}
    assert "program:terrain_tpi" not in found and found["terrain:tpi"]["owner"] == "terrain"  # published, once
    assert all(r["path"].startswith("terrain/") or r["id"] == "program:dem" for r in found.values())
    names = {r.name: r for r in rastercalc.rasters(ch)}
    assert "terrain_tpi" in names and names["terrain_tpi"].label == "TPI"
    assert [r["id"] for r in layers.list_layers(ch, virtual=False)] == ["terrain:tpi"]


def test_the_plugin_context(chunk, monkeypatch):
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.plugins.api import Context

    doc, ch = chunk
    _raster(ch.data_dir / "terrain/dev.tif")
    monkeypatch.setattr(ppg.app, "document", doc)
    context = Context("terrain", ch.data_dir / "_ctx")
    assert context.supports("layer-register")
    rec = context.publish_layer({"id": "dev", "name": "DEV", "path": "terrain/dev.tif", "kind": "continuous"})
    assert rec["id"] == "terrain:dev"
    assert [r["id"] for r in context.layers(owner="terrain")] == ["terrain:dev"]
    assert context.withdraw_layer("dev") and context.layers(owner="terrain") == []


def test_a_plugin_touches_only_its_own_records(chunk, monkeypatch):
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.core import layers
    from pyarchinit_photogrammetry.plugins.api import Context

    doc, ch = chunk
    _raster(ch.data_dir / "terrain/dev.tif")
    layers.publish(ch, {"id": "altro:dev", "name": "DEV", "path": "terrain/dev.tif", "kind": "continuous"})
    monkeypatch.setattr(ppg.app, "document", doc)
    context = Context("terrain", ch.data_dir / "_ctx")
    for rid in ("altro:dev", "program:dem"):
        with pytest.raises(ValueError, match="own"):
            context.publish_layer({"id": rid, "name": "x", "path": "terrain/dev.tif", "kind": "continuous"})
        with pytest.raises(ValueError, match="own"):
            context.withdraw_layer(rid)
    assert layers.get(ch, "altro:dev") is not None
    with pytest.raises(ValueError, match="own"):  # the owner is the plugin's, whatever the record says
        context.publish_layer({"id": "dev", "owner": "altro", "name": "x", "path": "terrain/dev.tif",
                               "kind": "continuous"})
