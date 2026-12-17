"""Virtual units (reconstructive hypotheses of the Extended Matrix: USVs, USVn, VSF) kept apart from the measured ones:
out of the measured volumes of the tables and the pane, marked on the web site and in the IFC."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

from pyarchinit_photogrammetry.archaeo import proxies as P


def _box_mesh(x0=0.0, y0=0.0, z0=0.0, size=1.0):
    import trimesh

    m = trimesh.creation.box(extents=(size, size, size))
    m.apply_translation((x0 + size / 2, y0 + size / 2, z0 + size / 2))
    return m


def _entry(name, us, volume, tipo="US", **extra):
    e = {"name": name, "us": us, "area": "1", "tipo": tipo, "file": f"proxies/{name}.ply", "volume_m3": volume,
         "area_m2": 1.0, "z_top": [1.0, 1.0], "z_bottom": [0.0, 0.0]}
    e.update(extra)
    return e


ENTRIES = [_entry("US1", "1", 2.0), _entry("US2", "2", 3.0),
           _entry("USVs101", "101", 5.0, tipo="USVs", virtual=True),  # flagged and of a virtual type
           _entry("US7", "7", 7.0, virtual="true"),  # flagged only
           _entry("VSF4", "4", 11.0, tipo="VSF")]  # a virtual type, no flag


def test_what_is_virtual():
    assert P.is_virtual({"virtual": True}) and P.is_virtual({"virtual": "true"}) and P.is_virtual({"virtual": 1})
    assert not P.is_virtual({}) and not P.is_virtual({"virtual": False}) and not P.is_virtual({"tipo": "US"})
    for t in ("USVs", "USVn", "VSF", "serUSVs", "serUSVn", "serVSF"):
        assert P.is_virtual({"tipo": t}) and P.is_virtual({"unita_tipo": t}) and P.is_virtual({"node_type": t})
    assert P.is_virtual({"tipo": "USVs", "virtual": False})  # a virtual type is virtual even without the flag
    assert not P.is_virtual(None)
    unit = P.UnitProxy("X", "1", "1", "US", None, 1.0, 1.0, (0, 0), (0, 0), attributes={"virtual": True})
    assert P.is_virtual(unit)


def test_virtual_proxy_is_left_out_of_measured_volumes():
    from pyarchinit_photogrammetry.io import tables

    measured, virtual = P.split_virtual(ENTRIES)
    assert [e["name"] for e in measured] == ["US1", "US2"]
    assert [e["name"] for e in virtual] == ["USVs101", "US7", "VSF4"]
    totals = P.volume_totals(ENTRIES)
    assert totals["measured_m3"] == pytest.approx(5.0) and totals["measured"] == 2
    assert totals["virtual_m3"] == pytest.approx(23.0) and totals["virtual"] == 3

    chunk = SimpleNamespace(meta={"proxies": ENTRIES})
    h = tables.Labels("it")
    sheet = tables._proxies(chunk, h)
    assert [r[0] for r in sheet.rows] == ["US1", "US2"]
    hyp = tables._virtual_proxies(chunk, h)
    assert [r[0] for r in hyp.rows] == ["USVs101", "US7", "VSF4"]
    assert all(r[-1] == "ipotesi ricostruttiva" for r in hyp.rows)
    assert h("s_virtual") == "Ipotesi ricostruttive"
    # an older project without the flag: as before, no sheet of hypotheses
    old = SimpleNamespace(meta={"proxies": ENTRIES[:2]})
    assert len(tables._proxies(old, h).rows) == 2 and tables._virtual_proxies(old, h) is None


def test_pane_total_leaves_out_hypotheses(qapp):
    from pyarchinit_photogrammetry.gui.panels import ProxiesPane

    pane = ProxiesPane()
    pane.set_proxies(ENTRIES)
    text = pane.total.text()
    assert "5.000" in text and "ipotesi ricostruttiv" in text
    assert "ipotesi ricostruttiva" in pane.table.item(2, 0).toolTip()
    pane.set_proxies(ENTRIES[:2])
    assert pane.total.text() == "2 proxy, volume totale 5.000 m3"


@pytest.fixture(scope="module")
def qapp():
    import os

    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_site_marks_virtual_units(tmp_path):
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon
    from pyarchinit_photogrammetry.io import site, site_volumes

    units = [UnitPolygon(box(0, 0, 1, 1), us="1", area="1"),
             UnitPolygon(box(2, 0, 3, 1), us="101", area="1", tipo="USVs"),
             UnitPolygon(box(4, 0, 5, 1), us="7", area="1", attributes={"virtual": True})]
    chunk = SimpleNamespace(meta={"drawings": {"units": [u.to_dict() for u in units]}}, label="C")
    feats = site._unit_features(chunk, site._Shift(), [])
    props = [f["properties"] for f in feats]
    assert "virtual" not in props[0] and "fill_opacity" not in props[0]
    for p in props[1:]:
        assert p["virtual"] is True and p["colour"] == P.VIRTUAL_COLOUR and p["fill_opacity"] == P.VIRTUAL_OPACITY

    # the volumes: proxies.json says which are hypotheses, in their colour and opacity, also inside unit groups
    entries = [_entry("US1", "1", 1.0), _entry("USVs101", "101", 1.0, tipo="USVs", virtual=True)]
    chunk = SimpleNamespace(meta={"proxies": entries}, label="C")
    kept = [(entries[0], _box_mesh()), (entries[1], _box_mesh(2.0))]
    prepared = {"kept": kept, "keys": ["US1", "USVs101"], "blob": b"glb", "lo": np.zeros(3), "hi": np.ones(3) * 3,
                "origin": None}
    for groups in (None, {"groups": [{"name": "g", "title": "G", "colour": "#ff0000",
                                      "units": [{"tipo": "US", "us": "1"}, {"tipo": "USVs", "us": "101"}]}]}):
        data = tmp_path / ("g" if groups else "plain")
        data.mkdir()
        site_volumes.write(chunk, prepared, data, "data", site._Shift(), lambda t: t, None, groups, [])
        vols = json.loads((data / "proxies.json").read_text(encoding="utf-8"))["volumes"]
        assert "virtual" not in vols[0] and "opacity" not in vols[0]
        assert vols[1]["virtual"] is True and vols[1]["colour"] == P.VIRTUAL_COLOUR
        assert vols[1]["opacity"] == P.VIRTUAL_OPACITY


def test_ifc_marks_virtual_units(tmp_path):
    pytest.importorskip("ifcopenshell")
    import ifcopenshell
    import ifcopenshell.util.element as ue

    from pyarchinit_photogrammetry.bim import ifc
    from pyarchinit_photogrammetry.bim.project import PSET_US

    pxs = [P.UnitProxy("US1", "1", "1", "US", _box_mesh(), 1.0, 1.0, (1.0, 1.0), (0.0, 0.0)),
           P.UnitProxy("USVs101", "101", "1", "USVs", _box_mesh(2.0), 1.0, 1.0, (1.0, 1.0), (0.0, 0.0),
                       attributes={"virtual": True}),
           P.UnitProxy("US7", "7", "1", "US", _box_mesh(4.0), 1.0, 1.0, (1.0, 1.0), (0.0, 0.0),
                       attributes={"virtual": "true"})]
    out = ifc.export_proxies_ifc(pxs, tmp_path / "u.ifc", site="Saggio")
    f = ifcopenshell.open(str(out))
    by_name = {e.Name: e for e in f.by_type("IfcGeographicElement")}
    assert "Virtual" not in ue.get_psets(by_name["US1"])[PSET_US]
    for name in ("USVs101", "US7"):
        assert ue.get_psets(by_name[name])[PSET_US]["Virtual"] is True
    values = [p.NominalValue for p in f.by_type("IfcPropertySingleValue") if p.Name == "Virtual"]
    assert values and all(v.is_a("IfcBoolean") for v in values)
    # translucent, in the colour of the hypotheses
    shades = [s for s in f.by_type("IfcSurfaceStyleShading") if s.Transparency]
    assert shades and shades[0].Transparency == pytest.approx(1 - P.VIRTUAL_OPACITY)


def test_ifc_of_a_chunk_reads_the_flag(tmp_path):
    from pyarchinit_photogrammetry.bim import project
    from pyarchinit_photogrammetry.io.mesh_ply import write_mesh_ply

    m = _box_mesh()
    (tmp_path / "proxies").mkdir()
    write_mesh_ply(tmp_path / "proxies" / "USVs101.ply", np.asarray(m.vertices), np.asarray(m.faces), double=True)
    write_mesh_ply(tmp_path / "proxies" / "US1.ply", np.asarray(m.vertices), np.asarray(m.faces), double=True)
    chunk = SimpleNamespace(meta={"proxies": [_entry("US1", "1", 1.0),
                                              _entry("USVs101", "101", 1.0, virtual=True)]},
                            data_dir=tmp_path, label="C")
    got = project._chunk_proxies(chunk)
    assert [P.is_virtual(p) for p in got] == [False, True]
