"""Other rasters of a chunk on the web site (io/site_rasters.py): the relief products, the kept DEM versions, the
rasters of the plugins - listed, chosen by name, rendered with their colours at the build, each a layer of the plan
with a switch and a legend, in the frame of the site and with nothing of the computer."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

X0, Y0, CELL = 500000.0, 4500004.0, 0.05  # a grid of 120 x 80 cells, 6 x 4 m, in UTM 33N
W, H = 120, 80


def _write(path: Path, values: np.ndarray, dtype="float32", nodata=None, crs="EPSG:32633", tags=None,
           x0=X0, y0=Y0) -> Path:
    import rasterio
    from rasterio.transform import from_origin

    path.parent.mkdir(parents=True, exist_ok=True)
    values = np.asarray(values)
    count = 1 if values.ndim == 2 else values.shape[0]
    with rasterio.open(path, "w", driver="GTiff", width=values.shape[-1], height=values.shape[-2], count=count,
                       dtype=dtype, nodata=nodata, crs=crs, transform=from_origin(x0, y0, CELL, CELL)) as dst:
        dst.write(values.astype(dtype), 1 if count == 1 else None)
        if tags:
            dst.update_tags(**tags)
    return path


def _thirds(a, b, c, dtype="float32") -> np.ndarray:
    """Three bands of columns with the values ``a``, ``b`` and ``c``."""
    out = np.empty((H, W), dtype)
    out[:, :40], out[:, 40:80], out[:, 80:] = a, b, c
    return out


@pytest.fixture()
def survey(tmp_path):
    """A chunk with a DEM at about 100 m, a kept DEM version, a raster of a plugin's folder (no declaration), one
    published in the register of the layers with its colours (continuous), one with its classes, one not to put on
    the site, and a raster in another reference system."""
    from pyarchinit_photogrammetry.core import layers

    import pyarchinit_photogrammetry as ppg

    doc = ppg.Document()
    ch = doc.add_chunk("Saggio")
    ch.crs = "EPSG:32633"
    doc.save(tmp_path / "progetto" / "scavo.ppg")
    data = ch.data_dir
    dem = _write(ch.own_product_path("dem"), np.full((H, W), 100.25), nodata=-9999.0)
    ch._set_product("dem", dem)
    version = _thirds(101.0, 102.0, 103.0)
    version[:10, :10] = -9999.0
    _write(data / "versions/dem/v1/dem.tif", version, nodata=-9999.0)
    ch.meta["versions"] = {"dem": [{"id": "v1", "name": "prima dello scavo",
                                    "files": {"dem": "versions/dem/v1/dem.tif"}}]}
    twi = np.tile(np.linspace(0.0, 10.0, W, dtype="float32"), (H, 1))
    twi[:5, :] = np.nan
    _write(data / "idro/twi.tif", twi, nodata=float("nan"))
    _write(data / "prova/indice.tif", _thirds(0.0, 5.0, 10.0), nodata=float("nan"))
    classes = _thirds(1, 2, 3, "int32")
    classes[-10:, :] = 0
    _write(data / "prova/classi.tif", classes, dtype="int32", nodata=0)
    _write(data / "altrove/utm34.tif", np.ones((H, W)), crs="EPSG:32634")
    home = str(Path.home())

    _write(data / "prova/lavoro.tif", np.ones((H, W)))
    layers.publish(ch, {"id": "indice", "name": f"{home}/segreto/Indice di prova", "path": "prova/indice.tif",
                        "kind": "continuous", "legend": {"ramp": ["#000000", "#ffffff"], "min": 0, "max": 10},
                        "units": "m", "heights": False,  # not heights: its ends may be published
                        "site": {"title": {"it": "Indice di prova", "en": "Test index"}}},
                   owner="prova")
    layers.publish(ch, {"id": "prova:classi", "name": "Classi", "path": str(data / "prova/classi.tif"),
                        "kind": "categorical",
                        "legend": [{"value": 1, "title": {"it": "Uno", "en": "One"}, "colour": "#ff0000"},
                                   {"value": 2, "title": "Due", "colour": "#00ff00"},
                                   {"value": 3, "title": f"{home}/Tre", "colour": "#0000ff"}]})
    layers.publish(ch, {"id": "prova:lavoro", "name": "Lavoro", "path": "prova/lavoro.tif", "kind": "continuous",
                        "site": {"publish": False}})
    doc.save()
    return doc, ch


def _manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _layers(manifest: dict) -> dict:
    return {lay["id"]: lay for lay in manifest["chunks"][0]["layers"]}


def _rgba(path: Path) -> np.ndarray:
    import rasterio

    with rasterio.open(path) as src:
        assert src.count == 4 and src.dtypes[0] == "uint8"
        return src.read()


def test_the_rasters_a_chunk_can_publish(survey):
    from pyarchinit_photogrammetry.io import site_rasters

    _doc, ch = survey
    found = {r["name"]: r for r in site_rasters.available(ch)}
    # the DEM and the orthophoto go as the site's own layers; a raster in another system or not to publish is not
    # offered; the declared ones keep their name
    assert set(found) == {"dem_prima_dello_scavo", "idro_twi", "prova_indice", "prova_classi"}
    assert found["dem_prima_dello_scavo"]["owner"] == "program"
    assert found["dem_prima_dello_scavo"]["id"] == "program:dem_prima_dello_scavo"
    assert found["prova_indice"]["id"] == "prova:indice" and found["prova_indice"]["owner"] == "prova"
    assert found["prova_indice"]["kind"] == "continuous" and found["prova_classi"]["owner"] == "prova"
    assert found["prova_classi"]["kind"] == "categorical"
    assert found["prova_indice"]["title"] == {"it": "Indice di prova", "en": "Test index"}
    assert all("path" not in r for r in found.values())  # what the pane lists: no file of the computer


def test_no_raster_unless_asked(survey, tmp_path):
    doc, _ch = survey
    path = doc.export_site(tmp_path / "site", products=["dem"])
    assert not [k for k in _layers(_manifest(path)) if k.startswith("raster-")]
    assert not (path.parent / "data/rasters").exists()


def test_rasters_as_layers_with_their_colours_and_legend(survey, tmp_path):
    import rasterio

    doc, ch = survey
    path = doc.export_site(tmp_path / "site", products=["dem"],  # by name or by the id of the record
                           rasters=["prova:indice", "prova_classi", "dem_prima_dello_scavo", "idro_twi"])
    site = path.parent
    manifest = _manifest(path)
    layers = _layers(manifest)
    ids = [lay["id"] for lay in manifest["chunks"][0]["layers"]]
    assert ids.index("raster-prova_indice") > ids.index("hillshade")
    lay = layers["raster-prova_indice"]
    assert lay["type"] == "image" and lay["visible"] is False and lay["url"] == "data/rasters/prova_indice.tif"
    assert lay["title"] == {"it": "Indice di prova", "en": "Test index"}
    assert lay["legend"] == {"kind": "continuous", "colours": ["#000000", "#ffffff"], "min": 0.0, "max": 10.0,
                             "unit": "m"}
    rgba = _rgba(site / lay["url"])
    for col, grey in ((20, 0), (60, 128), (100, 255)):  # 0, 5 and 10 on a ramp from black to white
        assert np.abs(rgba[:3, 40, col].astype(int) - grey).max() <= 6, (col, rgba[:, 40, col])
    assert (rgba[3] == 255).all()

    lay = layers["raster-prova_classi"]
    assert lay["legend"]["kind"] == "categorical"
    assert lay["legend"]["items"] == [{"value": 1, "title": {"it": "Uno", "en": "One"}, "colour": "#ff0000"},
                                      {"value": 2, "title": {"it": "Due", "en": "Due"}, "colour": "#00ff00"},
                                      {"value": 3, "title": {"it": "Tre", "en": "Tre"}, "colour": "#0000ff"}]
    rgba = _rgba(site / lay["url"])
    for col, colour in ((20, (255, 0, 0)), (60, (0, 255, 0)), (100, (0, 0, 255))):  # lossless: the legend's
        assert rgba[:3, 30, col].tolist() == list(colour), (col, rgba[:, 30, col])
    assert (rgba[3, -10:] == 0).all() and (rgba[3, :-10] == 255).all()  # no class: transparent

    # a kept DEM: its heights in the frame of the site (the DEM of the site starts at 100 m, under its lowest cell)
    lay = layers["raster-dem_prima_dello_scavo"]
    assert lay["legend"]["kind"] == "continuous" and lay["legend"]["unit"] == "m"
    assert lay["title"] == {"it": "DEM (versione prima dello scavo)", "en": "DEM (version prima dello scavo)"}
    assert 0.9 <= lay["legend"]["min"] < lay["legend"]["max"] <= 3.1
    rgba = _rgba(site / lay["url"])
    assert (rgba[3, :10, :10] == 0).all() and (rgba[3, 20:, :] == 255).all()

    # undeclared: a ramp between the 2nd and 98th percentiles, empty cells transparent; nobody said its values are
    # not heights, so in the local frame the legend has no numbers
    lay = layers["raster-idro_twi"]
    assert lay["legend"] == {"kind": "continuous", "colours": lay["legend"]["colours"]}
    assert lay["title"] == {"it": "twi", "en": "twi"}
    rgba = _rgba(site / lay["url"])
    assert (rgba[3, :5] == 0).all() and (rgba[3, 5:] == 255).all()

    # on the grid of the DEM of the site, moved as it is; no reference system in the local frame
    with rasterio.open(site / "data/dem.tif") as dem, rasterio.open(site / "data/rasters/prova_indice.tif") as r:
        assert r.bounds == pytest.approx(dem.bounds) and r.crs is None
        assert abs(r.bounds.left) < 10 and abs(r.bounds.top) < 10
    assert manifest["chunks"][0]["extent"] == pytest.approx([-3, -2, 3, 2])


def test_true_coordinates_keep_the_place_of_the_rasters(survey, tmp_path):
    import rasterio

    doc, _ch = survey
    path = doc.export_site(tmp_path / "site", products=["dem"], frame="crs", rasters=["dem_prima_dello_scavo"])
    lay = _layers(_manifest(path))["raster-dem_prima_dello_scavo"]
    assert 100.9 <= lay["legend"]["min"] < lay["legend"]["max"] <= 103.1
    with rasterio.open(path.parent / lay["url"]) as r:
        assert r.bounds == pytest.approx((X0, Y0 - H * CELL, X0 + W * CELL, Y0))
        assert r.crs is not None and r.crs.to_epsg() == 32633
    path = doc.export_site(tmp_path / "site", products=["dem"], frame="crs", rasters=["idro_twi"])
    legend = _layers(_manifest(path))["raster-idro_twi"]["legend"]  # true coordinates: every number is published
    assert 0 <= legend["min"] < 1 and 9 < legend["max"] <= 10


def test_nothing_of_the_computer_and_nothing_outside_the_folder(survey, tmp_path):
    doc, ch = survey
    before = {p for p in tmp_path.rglob("*")}
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["prova_indice", "prova_classi", "idro_twi"])
    site = path.parent
    after = {p for p in tmp_path.rglob("*")}
    assert all(site in p.parents or p == site for p in after - before)
    home = str(Path.home())
    for f in site.rglob("*"):
        if not f.is_file() or "app" in f.relative_to(site).parts:
            continue
        blob = f.read_bytes()
        for word in (home, str(tmp_path), "segreto", str(ch.data_dir), "progetto", "idro/twi", "EPSG", "32633"):
            assert word.encode() not in blob, f"{f.name} holds {word}"


def test_asking_for_a_raster_that_is_not_there(survey, tmp_path):
    doc, _ch = survey
    with pytest.raises(ValueError, match="nessuno|no raster"):
        doc.export_site(tmp_path / "site", products=["dem"], rasters=["non_esiste"])
    # in another reference system: left out, said in the notes
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["altrove_utm34", "prova_indice"])
    manifest = _manifest(path)
    assert "raster-altrove_utm34" not in _layers(manifest) and "raster-prova_indice" in _layers(manifest)
    assert any("altrove_utm34" in n and "reference system" in n for n in manifest["build"]["notes"])


def test_ramps_and_kinds():
    from pyarchinit_photogrammetry.io import site_rasters

    rgba = site_rasters.render(np.array([[0.0, 5.0, 10.0, np.nan]]),
                               {"kind": "continuous", "colours": ["#000000", "#ff0000"], "min": 0, "max": 10})
    assert rgba[0].tolist() == [[0, 0, 0, 255], [128, 0, 0, 255], [255, 0, 0, 255], [0, 0, 0, 0]]
    rgba = site_rasters.render(np.array([[-5.0, 20.0]]),
                               {"kind": "continuous", "colours": ["#000000", "#ffffff"], "min": 0, "max": 10})
    assert rgba[0, :, 0].tolist() == [0, 255]  # clipped at the ends
    rgba = site_rasters.render(np.array([[1.0, 2.0, 7.0]]), {"kind": "categorical", "items": [
        {"value": 1, "colour": "#102030"}, {"value": 2, "colour": "#405060"}]})
    assert rgba[0].tolist() == [[16, 32, 48, 255], [64, 80, 96, 255], [0, 0, 0, 0]]
    assert set(site_rasters.RAMPS) >= {"greys", "viridis", "terrain", "diverging", "heat", "circular"}
    for stops in site_rasters.RAMPS.values():
        assert all(len(c) == 7 and c.startswith("#") for c in stops)


def test_the_site_says_when_a_raster_changed(survey, tmp_path):
    import os

    from pyarchinit_photogrammetry.io import site

    doc, ch = survey
    sources = site.site_sources(doc, None, ["dem"], rasters=["prova_indice"])
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["prova_indice"])
    record = site.record_site(doc, path, {"products": ["dem"], "rasters": ["prova_indice"]}, sources)
    assert site.site_stale(doc, record) == []
    f = ch.data_dir / "prova/indice.tif"
    os.utime(f, ns=(f.stat().st_atime_ns, f.stat().st_mtime_ns + 5_000_000_000))
    assert site.site_stale(doc, record) == ["Saggio: raster prova_indice"]


def test_the_page_shows_the_rasters_with_their_legend(survey, tmp_path):
    """In a browser: the raster layers are on the plan, off at first, with a switch, the ramp of the legend with its
    ends and unit, the classes with their names; switched on they draw their colours."""
    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    doc, _ch = survey
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["prova_indice", "prova_classi"],
                           language=["it", "en"])
    with _serving(path.parent) as port:
        browser = Browser(executable, tmp_path / "profilo")
        try:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            assert browser.js("document.documentElement.dataset.state") == "ready", browser.errors
            rows = browser.js("[...document.querySelectorAll('#layers label.layer')].map((r) => r.textContent)")
            assert "Indice di prova" in rows and "Classi" in rows  # the language of the browser
            assert browser.js("document.querySelector('[data-layer=\"raster-prova_indice\"] input').checked") is False
            ramp = browser.js("document.querySelector('#layers .ramp').style.background")
            assert "linear-gradient" in ramp and "rgb(0, 0, 0)" in ramp and "rgb(255, 255, 255)" in ramp
            ends = browser.js("[...document.querySelectorAll('#layers .legend')][0].textContent")
            assert "0 m" in ends and "10 m" in ends
            classes = browser.js("[...document.querySelectorAll('#layers .legend')].slice(1).map((r) => r.textContent)")
            assert classes == ["Uno", "Due", "Tre"]
            browser.js("document.querySelector('[data-layer=\"raster-prova_indice\"] input').click()")
            assert browser.js("ppgSite.state.entries.find((e) => e.def.id === 'raster-prova_indice')"
                              ".layer.getVisible()") is True
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def test_the_command_line_takes_rasters(survey, tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.cli import app

    doc, _ch = survey
    result = CliRunner().invoke(app, ["web", "build", str(doc.path), str(tmp_path / "site"), "--product", "dem",
                                      "--raster", "idro_twi"])
    assert result.exit_code == 0, result.output
    assert "raster-idro_twi" in _layers(_manifest(tmp_path / "site/site.json"))
    result = CliRunner().invoke(app, ["web", "rasters", str(doc.path)])
    assert result.exit_code == 0, result.output
    assert "idro_twi" in result.output and "prova_indice" in result.output


def test_heights_never_true_in_a_local_frame(survey, tmp_path):
    """Only an orthophoto asked with a kept DEM: the heights of the site start under the lowest cell of that DEM
    (no other height in the site), so its legend does not tell the true heights; a calculator result (a DEM times
    one: true heights) is named by its name, never by its formula, and its legend has no numbers."""
    doc, ch = survey
    rgb = np.zeros((3, H, W), "uint8")
    rgb[0] = 200
    ortho = _write(ch.own_product_path("orthomosaic"), rgb, dtype="uint8")
    ch._set_product("orthomosaic", ortho)
    _write(ch.data_dir / "calculator/alto.tif", np.full((H, W), 412.75))
    ch.meta["calculator"] = {"alto": {"file": "calculator/alto.tif", "formula": "dem > 412.5"}}
    doc.save()
    path = doc.export_site(tmp_path / "site", products=["orthomosaic"],
                           rasters=["dem_prima_dello_scavo", "alto"])
    layers = _layers(_manifest(path))
    legend = layers["raster-dem_prima_dello_scavo"]["legend"]
    assert 0 <= legend["min"] < legend["max"] <= 3.1, legend
    lay = layers["raster-alto"]
    assert lay["title"] == {"it": "alto", "en": "alto"} and "min" not in lay["legend"]
    text = json.dumps([lay["legend"] for lay in layers.values() if "legend" in lay])
    assert "412" not in text and "101" not in text and "103" not in text


def test_a_local_chunk_takes_only_rasters_without_a_system(tmp_path):
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.io import site_rasters

    doc = ppg.Document()
    ch = doc.add_chunk("Locale")
    doc.save(tmp_path / "locale.ppg")
    dem = _write(ch.own_product_path("dem"), np.full((H, W), 1.0), crs=None, x0=0.0, y0=4.0)
    ch._set_product("dem", dem)
    _write(ch.data_dir / "prova/utm.tif", np.ones((H, W)))  # in UTM: 500 km away from the local frame
    _write(ch.data_dir / "prova/locale.tif", np.ones((H, W)), crs=None, x0=0.0, y0=4.0)
    doc.save()
    assert {r["name"] for r in site_rasters.available(ch)} == {"prova_locale"}
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["prova_utm", "prova_locale"])
    manifest = _manifest(path)
    assert "raster-prova_utm" not in _layers(manifest) and "raster-prova_locale" in _layers(manifest)
    assert any("prova_utm" in n and "reference system" in n for n in manifest["build"]["notes"])


def test_the_extent_holds_the_rasters(survey, tmp_path):
    doc, ch = survey
    _write(ch.data_dir / "prova/ampio.tif", np.ones((H * 2, W * 2)), x0=X0 - 6, y0=Y0 + 4)
    doc.save()
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["prova_ampio"])
    extent = _manifest(path)["chunks"][0]["extent"]
    assert extent == pytest.approx([-9, -2, 3, 6])


def test_the_site_says_when_the_legend_changed(survey, tmp_path):
    from pyarchinit_photogrammetry.core import layers
    from pyarchinit_photogrammetry.io import site

    doc, ch = survey
    sources = site.site_sources(doc, None, ["dem"], rasters=["prova_indice"])
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["prova_indice"])
    record = site.record_site(doc, path, {"products": ["dem"], "rasters": ["prova_indice"]}, sources)
    rec = layers.get(ch, "prova:indice")
    rec["legend"] = {"ramp": "viridis"}
    layers.publish(ch, rec)
    assert site.site_stale(doc, record) == ["Saggio: raster prova_indice"]


def test_no_room_for_a_raster_is_said(survey, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.io import site_rasters

    doc, _ch = survey
    monkeypatch.setattr(site_rasters, "_free_bytes", lambda path: 1000)
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["prova_indice"])
    manifest = _manifest(path)
    assert "raster-prova_indice" not in _layers(manifest)
    notes = [n for n in manifest["build"]["notes"] if "prova_indice" in n]
    assert notes and all("MB" not in n and "free" not in n for n in notes)  # the figures of the disk stay home
    assert not list(path.parent.rglob("*.rgba.tif"))
    # the room asked: the colours of the raster (4 bytes a cell) and a margin, not more
    monkeypatch.setattr(site_rasters, "_free_bytes", lambda path: W * H * 4 + site_rasters.MARGIN)
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["prova_indice"])
    assert "raster-prova_indice" in _layers(_manifest(path))


def test_classes_found_in_a_raster_tell_no_true_heights(survey, tmp_path):
    """An integer DEM in the chunk folder (few values: true heights) becomes classes; in the local frame they go
    as colours alone, with neither their value nor a title; in true coordinates with their values."""
    doc, ch = survey
    _write(ch.data_dir / "vecchio/dem_int.tif", _thirds(312, 313, 315, "int16"), dtype="int16", nodata=-32768)
    doc.save()
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["vecchio_dem_int"])
    legend = _layers(_manifest(path))["raster-vecchio_dem_int"]["legend"]
    assert legend["kind"] == "categorical" and len(legend["items"]) == 3
    assert all(set(item) == {"colour"} for item in legend["items"])
    assert "312" not in json.dumps(legend) and "315" not in json.dumps(legend)
    path = doc.export_site(tmp_path / "site", products=["dem"], frame="crs", rasters=["vecchio_dem_int"])
    legend = _layers(_manifest(path))["raster-vecchio_dem_int"]["legend"]
    assert [item["value"] for item in legend["items"]] == [312, 313, 315]


def test_classes_alike_are_one_row_of_the_legend(survey, tmp_path):
    """One class per object, all with the name and colour of their run (samgeo): one row in the legend, every
    object painted all the same."""
    from pyarchinit_photogrammetry.core import layers

    doc, ch = survey
    objects = np.zeros((H, W), "int32")
    for k in range(1, 7):
        objects[10:30, k * 15:k * 15 + 10] = k
    objects[50:70, 10:20] = 7
    _write(ch.data_dir / "prova/oggetti.tif", objects, dtype="int32", nodata=0)
    run = [{"value": k, "title": {"it": "Fosse", "en": "Pits"}, "colour": "#ff0000"} for k in range(1, 7)]
    layers.publish(ch, {"id": "prova:oggetti", "name": "Oggetti", "path": "prova/oggetti.tif", "kind": "categorical",
                        "legend": run + [{"value": 7, "title": "Muro", "colour": "#0000ff"}]})
    doc.save()
    path = doc.export_site(tmp_path / "site", products=["dem"], rasters=["prova_oggetti"])
    lay = _layers(_manifest(path))["raster-prova_oggetti"]
    assert [(i["title"]["it"], i["colour"]) for i in lay["legend"]["items"]] == [("Fosse", "#ff0000"),
                                                                                 ("Muro", "#0000ff")]
    rgba = _rgba(path.parent / lay["url"])
    for k in range(1, 7):
        assert rgba[:4, 20, k * 15 + 5].tolist() == [255, 0, 0, 255]
    assert rgba[:4, 60, 15].tolist() == [0, 0, 255, 255]


def test_the_list_follows_what_the_plugins_name(survey, tmp_path):
    from pyarchinit_photogrammetry.core import layers
    from pyarchinit_photogrammetry.engine import rastercalc

    _doc, ch = survey
    named = {"name": "uno"}
    entry = rastercalc.register(lambda c: [{"name": named["name"], "path": str(c.data_dir / "idro/twi.tif")}],
                                owner="prova")
    try:
        assert "prova:uno" in {r["id"] for r in layers.list_layers(ch)}
        named["name"] = "due"  # the plugin names it otherwise: no file changed
        ids = {r["id"] for r in layers.list_layers(ch)}
        assert "prova:due" in ids and "prova:uno" not in ids
    finally:
        rastercalc.unregister(entry)


def test_the_cache_keeps_no_chunk_alive(tmp_path):
    import gc

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.core import layers

    doc = ppg.Document()
    ch = doc.add_chunk("Breve")
    doc.save(tmp_path / "breve.ppg")
    layers.list_layers(ch)
    key = id(ch)
    assert any(k[0] == key for k in layers._CACHE)
    del ch, doc
    gc.collect()
    layers.list_layers  # noqa: B018 - the entries of dead chunks go at the next use
    assert not any(k[0] == key and v[2]() is not None for k, v in list(layers._CACHE.items()))


def test_names_in_the_formulas_stay_as_they_were(survey):
    """A record published later never takes the name a raster already had in the formulas: it gets the suffix."""
    from pyarchinit_photogrammetry.core import layers
    from pyarchinit_photogrammetry.engine import rastercalc

    _doc, ch = survey
    _write(ch.data_dir / "prova/altro.tif", np.ones((H, W)))
    before = {r.name: r.path for r in rastercalc.rasters(ch)}
    assert before["idro_twi"].name == "twi.tif"
    layers.publish(ch, {"id": "idro:twi", "name": "Altro", "path": "prova/altro.tif", "kind": "continuous"})
    after = {r.name: r.path for r in rastercalc.rasters(ch)}
    assert after["idro_twi"].name == "twi.tif" and after["idro_twi_2"].name == "altro.tif"


def test_the_list_is_read_once_until_something_changes(survey, monkeypatch):
    from pyarchinit_photogrammetry.core import layers
    from pyarchinit_photogrammetry.engine import rastercalc

    _doc, ch = survey
    first = layers.list_layers(ch)
    calls = []
    real = rastercalc.rasters
    monkeypatch.setattr(rastercalc, "rasters", lambda c: calls.append(1) or real(c))
    assert layers.list_layers(ch) == first and calls == []
    layers.withdraw(ch, "prova:classi")
    assert "prova:classi" not in {r["id"] for r in layers.list_layers(ch)} and calls == [1]
    _write(ch.data_dir / "idro/nuovo.tif", np.ones((H, W)))
    assert "program:idro_nuovo" in {r["id"] for r in layers.list_layers(ch)} and calls == [1, 1]
