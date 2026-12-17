"""Volumes that are an estimate (``"approximate": true`` on a proxy of the chunk, set by the blender-em plugin when the
solids of the mesh overlap or its surface crosses itself; ``"unchecked"`` when nobody looked): said beside the number
wherever people read it, in a column of their own in the tables, in the IFC. Entries without the flag: as before."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from pyarchinit_photogrammetry.archaeo import proxies as P

from test_virtual_units import _box_mesh, _entry, qapp  # noqa: F401 - a fixture

EXACT = [_entry("US1", "1", 2.0), _entry("US2", "2", 3.0)]
ABOUT = _entry("US3", "3", 1.5, approximate=True)
UNCHECKED = _entry("US4", "4", 0.5, approximate=True, unchecked=True)
GUESS = _entry("USVs9", "9", 7.0, tipo="USVs", virtual=True, approximate=True)


def test_a_total_with_an_approximate_volume_is_approximate():
    t = P.volume_totals([*EXACT, ABOUT])
    assert t["measured_m3"] == pytest.approx(6.5) and t["measured_approximate"] and not t["virtual_approximate"]
    t = P.volume_totals([*EXACT, GUESS])  # a hypothesis says nothing of the measured total
    assert t["measured_m3"] == pytest.approx(5.0) and not t["measured_approximate"] and t["virtual_approximate"]


def test_pane_says_about(qapp, tmp_path):  # noqa: F811
    from pyarchinit_photogrammetry.gui.panels import ProxiesPane
    from pyarchinit_photogrammetry.gui.table_export import table_data

    pane = ProxiesPane()
    pane.set_proxies(EXACT)
    before = table_data(pane.table)
    assert len(before[0]) == 8 and pane.total.text() == "2 proxy, volume totale 5.000 m3"
    pane.set_proxies([*EXACT, ABOUT, UNCHECKED])
    assert pane.table.item(0, 3).text() == "2.000" and pane.table.item(2, 3).text() == "circa 1.500"
    assert "si sovrappongono" in pane.table.item(2, 3).toolTip()
    assert "non è stato controllato" in pane.table.item(3, 3).toolTip()
    assert pane.total.text() == "4 proxy, volume totale circa 7.000 m3"
    headers, rows = table_data(pane.table)  # into Excel: the number a number, the note in its column
    assert headers[:8] == before[0] and headers[8] == "Nota"
    assert [r[3] for r in rows] == [2.0, 3.0, 1.5, 0.5] and rows[0][8] is None and "approssimato" in rows[2][8]
    pane.set_proxies([*EXACT, GUESS])
    assert pane.total.text() == ("2 proxy misurati, volume totale 5.000 m3; 1 ipotesi ricostruttive (circa 7.000 m3), "
                                 "fuori dal totale")
    tip = pane.table.item(2, 3).toolTip()
    assert "ipotesi ricostruttiva" in tip and "si sovrappongono" in tip
    pane.set_proxies(EXACT)
    assert table_data(pane.table) == before


def test_log_line_says_about(qapp):  # noqa: F811
    from pyarchinit_photogrammetry.gui.panels import proxies_created_line

    assert proxies_created_line([*EXACT, ABOUT]) == "3 proxy creati, volume circa 6.500 m3"
    assert "volume misurato 5.000 m3" in proxies_created_line([*EXACT, GUESS])
    assert "(circa 7.000 m3)" in proxies_created_line([*EXACT, GUESS])


def test_tables_keep_the_number_and_add_a_note():
    from pyarchinit_photogrammetry.io import tables

    h = tables.Labels("it")
    plain = tables._proxies(SimpleNamespace(meta={"proxies": EXACT}), h)
    sheet = tables._proxies(SimpleNamespace(meta={"proxies": [*EXACT, ABOUT, UNCHECKED]}), h)
    assert "Nota sul volume" not in plain.headers and sheet.headers == [*plain.headers, "Nota sul volume"]
    assert [r[3] for r in sheet.rows] == [2.0, 3.0, 1.5, 0.5] and len(sheet.decimals) == len(sheet.headers)
    assert [r[:-1] for r in sheet.rows[:2]] == plain.rows and sheet.rows[0][-1] is None
    assert sheet.rows[2][-1].startswith("circa") and "non controllato" in sheet.rows[3][-1]
    en = tables._virtual_proxies(SimpleNamespace(meta={"proxies": [GUESS]}), tables.Labels("en"))
    assert en.rows[0][-2] == "reconstructive hypothesis" and en.rows[0][-1].startswith("about")


def _site_volumes(entries, folder):
    from pyarchinit_photogrammetry.io import site, site_volumes

    folder.mkdir()
    prepared = {"kept": [(e, _box_mesh()) for e in entries], "keys": [e["name"] for e in entries], "blob": b"glb",
                "lo": np.zeros(3), "hi": np.ones(3), "origin": None}
    site_volumes.write(SimpleNamespace(meta={"proxies": entries}, label="C"), prepared, folder, "data", site._Shift(),
                       lambda t: t, None, None, [])
    return json.loads((folder / "proxies.json").read_text(encoding="utf-8"))["volumes"]


def test_the_site_marks_approximate_volumes(tmp_path):
    vols = _site_volumes([*EXACT, ABOUT, GUESS], tmp_path / "a")
    assert vols[:2] == _site_volumes(EXACT, tmp_path / "b")
    assert "approximate" not in vols[0] and vols[2]["approximate"] is True and vols[2]["volume_m3"] == 1.5
    assert vols[3]["approximate"] is True and vols[3]["virtual"] is True


def _chunk(tmp_path, entries):
    from pyarchinit_photogrammetry.io.mesh_ply import write_mesh_ply

    (tmp_path / "proxies").mkdir(exist_ok=True)
    m = _box_mesh()
    for e in entries:
        write_mesh_ply(tmp_path / e["file"], np.asarray(m.vertices), np.asarray(m.faces), double=True)
    return SimpleNamespace(meta={"proxies": entries}, data_dir=tmp_path, label="C")


def test_ifc_says_the_volume_is_approximate(tmp_path):
    pytest.importorskip("ifcopenshell")
    import ifcopenshell
    import ifcopenshell.util.element as ue

    from pyarchinit_photogrammetry.bim import ifc, project

    pxs = project._chunk_proxies(_chunk(tmp_path, [EXACT[0], ABOUT, GUESS]))
    f = ifcopenshell.open(str(ifc.export_proxies_ifc(pxs, tmp_path / "v.ifc", site="Saggio")))
    sets = {e.Name: ue.get_psets(e) for e in f.by_type("IfcGeographicElement")}
    assert "ApproximateVolume" not in sets["US1"][project.PSET_US]
    for name in ("US3", "USVs9"):
        assert sets[name][project.PSET_US]["ApproximateVolume"] is True
    assert sets["US3"][project.QTO_US]["NetVolume"] == pytest.approx(1.5)


def test_the_window_hands_the_flag_on(tmp_path):
    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    got = MainWindow._proxy_objects(SimpleNamespace(chunk=_chunk(tmp_path, [EXACT[0], ABOUT, GUESS])))
    assert [o[2].attributes for o in got] == [{}, {"approximate": True}, {"virtual": True, "approximate": True}]


def test_the_ifc_preview_says_about(qapp):  # noqa: F811
    from PySide6.QtWidgets import QTableWidget

    from pyarchinit_photogrammetry.gui.dialogs import IfcPreviewDialog

    m = _box_mesh()

    def element(name, **props):
        return {"name": name, "ifc_class": "IfcGeographicElement", "vertices": np.asarray(m.vertices),
                "faces": np.asarray(m.faces), "psets": {"PyArchInit_US": {"US": "1", **props},
                                                        "PyArchInit_US_Quantities": {"NetVolume": 1.5}}}

    d = IfcPreviewDialog("x.ifc", [element("US1"), element("US3", ApproximateVolume=True)])
    table = d.findChild(QTableWidget)
    assert table.item(0, 3).text().startswith("V 1.500 m3") and table.item(1, 3).text().startswith("V circa 1.500 m3")
    d.deleteLater()


def test_a_proxy_built_again_by_the_program_is_exact(trench, monkeypatch):
    from shapely.geometry import box

    from conftest import TRENCH_ORIGIN
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon

    x, y = TRENCH_ORIGIN
    w, app, mw = trench
    w._add_unit(UnitPolygon(box(x + 1, y + 1, x + 2, y + 2), us="1", area="1", sito="Saggio"))
    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(lambda cls, *a, **k: {
        "units": "drawn", "base": "plane", "z": 99.0, "thickness": 0.1, "dem": ""}))
    w.create_proxies()
    w.runner.wait()
    app.processEvents()
    e = w.chunk.meta["proxies"][0]
    e.update(approximate=True, unchecked=True)
    w._unit_outline_changed(w.units[0], "US 1")
    w.runner.wait()
    app.processEvents()
    assert "approximate" not in w.chunk.meta["proxies"][0] and "unchecked" not in w.chunk.meta["proxies"][0]


def test_the_page_says_about(processed, tmp_path):
    """The panel of a volume picked on the published site: ``circa`` / ``about`` beside the number, with a note; an
    exact volume as it was."""
    from test_site import Browser, _serving, find_browser
    from test_site_volumes import _on_volume, _site, _with_volumes

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    doc, ch = _with_volumes(processed, tmp_path / "progetto")
    ch.meta["proxies"][0]["approximate"] = True  # US 12
    site, _manifest = _site(doc, tmp_path / "site", products=("proxies",))
    with _serving(site) as port:
        browser = Browser(executable, tmp_path / "profilo", size=(1200, 800))
        try:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("document.documentElement.dataset.model === 'ready' && ppgSite.state.view3d.ready()", 60)

            def info(name):
                at = _on_volume(site, name)[6]
                browser.js("(() => {{ const v = ppgSite.state.view3d; v.onPick(v.pick(...v.project({}, {}, {}))); }})()"
                           .format(*at))
                browser.wait(f"document.getElementById('info').innerText.includes('US {name[2:]}')", 10)
                return browser.js("document.getElementById('info').innerText")

            it = info("US12")
            assert "circa 0." in it and "approximate" not in it and "si sovrappongono" in it, it
            assert "circa" not in info("US14")
            browser.js("document.getElementById('language').click()")
            en = info("US12")
            assert "about 0." in en and "overlap" in en, en
        finally:
            browser.close()
