"""The elements of the 3D view of a site one by one: what each is called (the record of the unit, a plugin, the plan), the
separate pieces of a unit, and the page that hides and shows them."""
from __future__ import annotations

import json

import numpy as np
import pytest
from test_site_golden import _volumes_document
from test_site_records import SITE

from pyarchinit_photogrammetry.io import site_plugins, site_volumes


def _wall(x0, y0, x1, y1, z=(100.0, 101.0)):
    import trimesh

    return trimesh.creation.box(bounds=[[x0, y0, z[0]], [x1, y1, z[1]]])


def _joined(*meshes):
    import trimesh

    return trimesh.util.concatenate(list(meshes))


def _add(ch, us, mesh, tipo="US", **more):
    mesh.export(ch.data_dir / "proxies" / f"{tipo}{us}.ply")
    lo, hi = mesh.bounds
    entry = {"name": f"{tipo}{us}", "us": str(us), "area": "1", "tipo": tipo, "sito": SITE,
             "file": f"proxies/{tipo}{us}.ply", "volume_m3": round(float(mesh.volume), 4), "area_m2": 1.0,
             "z_top": [float(hi[2])] * 2, "z_bottom": [float(lo[2])] * 2, **more}
    ch.meta["proxies"].append(entry)
    return entry


def _row(us, tipo="US", **columns):
    return {"sito": SITE, "area": "1", "us": str(us), "unita_tipo": tipo, **columns}


def _volumes(site) -> dict:
    return {v["key"]: v for v in json.loads((site / "data" / "proxies.json").read_text(encoding="utf-8"))["volumes"]}


# ------------------------------------------------------------------------------------------------ the pieces of a unit
def test_the_pieces_of_a_unit_are_those_apart_on_the_ground():
    """Two walls apart are two pieces, the largest first; blocks that touch or overlap are one, and a crumb goes with
    the piece nearest to it; every face is in one piece; a unit in one piece has none."""
    long, short = _wall(0, 0, 6, 1), _wall(0, 4, 3, 5)
    assert site_volumes.pieces(long) == []
    assert site_volumes.pieces(_joined(long, _wall(5.5, 0.2, 8, 0.8), _wall(0, 0, 1, 1, (101.0, 102.0)))) == []
    crumb = _wall(0.0, 5.3, 0.1, 5.4)
    mesh = _joined(short, crumb, long)
    found = site_volumes.pieces(mesh)
    assert len(found) == 2
    assert sorted(np.concatenate([p["faces"] for p in found]).tolist()) == list(range(len(mesh.faces)))
    boxes = [mesh.triangles[p["faces"]].reshape(-1, 3) for p in found]
    assert boxes[0][:, 1].max() == 1.0 and boxes[1][:, 1].max() == pytest.approx(5.4)
    assert [p["area"] for p in found] == pytest.approx([6.0, 3.01])


def test_the_pieces_of_a_unit_in_the_site(tmp_path):
    """A measured unit in pieces has a node for each in proxies.glb, named in ``parts``; its other fields are those of the
    unit. A hypothesis is one element whatever its solids, and a unit in one piece is written as before."""
    from test_site_volumes import _glb_meshes

    doc = _volumes_document(tmp_path / "progetto")
    ch = doc.chunk
    _add(ch, 20, _joined(_wall(1006, 5000, 1010, 5001), _wall(1006, 5004, 1008, 5005)), "USM")
    _add(ch, 3, _joined(_wall(1012, 5000, 1013, 5001), _wall(1012, 5004, 1013, 5005)), "USVs")
    doc.save()
    site = doc.export_site(tmp_path / "site", products=("proxies",)).parent
    volumes = _volumes(site)
    assert volumes["USM20"]["parts"] == [{"node": "USM20#1", "area_m2": 4.0}, {"node": "USM20#2", "area_m2": 2.0}]
    assert volumes["USM20"]["volume_m3"] == 6.0
    assert [k for k, v in volumes.items() if "parts" in v] == ["USM20"]
    meshes = _glb_meshes(site / "data" / "proxies.glb")
    assert sorted(meshes) == ["US12", "US14", "USM20#1", "USM20#2", "USVs3"]
    size = {k: np.ptp(v[0], axis=0)[0] for k, v in meshes.items()}
    assert size["USM20#1"] == pytest.approx(4.0) and size["USM20#2"] == pytest.approx(2.0)


# ------------------------------------------------------------------------------------------------ what each is called
def _names(chunk, site):
    return [{"kind": "unit_names", "id": "em", "units": [
        {"tipo": "USVs", "us": 5, "title": {"it": "Tetto", "en": "Roof"}, "family": {"it": "Coperture", "en": "Roofs"}},
        {"tipo": "USVs", "us": "6", "area": "2", "title": "Di un'altra area"},
        {"us": "12", "title": "Nome del plugin"}, {"us": "14", "title": "  "}, {"title": "senza numero"}, "nulla"]}]


def test_what_an_element_is_called(tmp_path):
    """The definition of its record, else what a plugin says, else the name written with its polygon; no name is made
    up, and without any the site is the one of before."""
    doc = _volumes_document(tmp_path / "progetto")
    ch = doc.chunk
    for us in (5, 6):
        _add(ch, us, _wall(1006 + us, 5000, 1007 + us, 5001), "USVs")
    ch.meta["drawings"]["units"][1]["attributes"] = {"nome": "Muro\n  di  cinta", "disegnatore": "Persona Finta"}
    doc.save()
    plain = _volumes(doc.export_site(tmp_path / "plain", products=("proxies",)).parent)
    assert not any("name" in v or "family" in v for v in plain.values())  # the plan is not published: nor its names
    rows = [_row(12, d_stratigrafica="Strato", d_interpretativa="Crollo", schedatore="Persona Finta"),
            _row(6, "USVs", d_interpretativa="Scala")]
    entry = site_plugins.register(_names, owner="em", with_site=True)
    try:
        site = doc.export_site(tmp_path / "site", products=("units", "proxies"), unit_records=rows).parent
        bare = doc.export_site(tmp_path / "bare", products=("units", "proxies")).parent
    finally:
        site_plugins.unregister(entry)
    volumes = _volumes(site)
    assert {k: v.get("name") for k, v in volumes.items()} == {
        "US12": "Strato", "US14": "Muro di cinta", "USVs5": {"it": "Tetto", "en": "Roof"}, "USVs6": "Scala"}
    assert {k: v["family"] for k, v in volumes.items() if "family" in v} == {
        "USVs5": {"it": "Coperture", "en": "Roofs"}}
    assert _volumes(bare)["US12"]["name"] == "Nome del plugin" and "name" not in _volumes(bare)["USVs6"]
    assert "Persona Finta" not in (site / "data" / "proxies.json").read_text(encoding="utf-8")


def test_unit_names_that_are_not_a_list_are_left_out(tmp_path):
    doc = _volumes_document(tmp_path / "progetto")
    entry = site_plugins.register(lambda _chunk: [{"kind": "unit_names", "id": "em", "units": {"us": "12"}}], owner="em")
    try:
        path = doc.export_site(tmp_path / "site", products=("proxies",))
    finally:
        site_plugins.unregister(entry)
    notes = json.loads(path.read_text(encoding="utf-8"))["build"]["notes"]
    assert any("unit names em: 'units' is not a list" in n for n in notes), notes
