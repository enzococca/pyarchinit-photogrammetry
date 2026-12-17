"""Units of two areas with the same number (the area is part of the identity of a unit in PyArchInit): each keeps its
own 3D proxy - entry, name and file - when they are built, built again, renamed, published, written in IFC and on the
site. The second of a chunk is called with its area (``2.US1``), as the blender-em plugin calls it."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

from pyarchinit_photogrammetry.archaeo import proxies as P
from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon
from pyarchinit_photogrammetry.io.qgis_link import ID_FIELD

from conftest import TRENCH_ORIGIN

X0, Y0 = TRENCH_ORIGIN
PLANE = {"units": "drawn", "base": "plane", "z": 99.0, "thickness": 0.1, "dem": ""}


def _unit(us, area, x, width=0.5, sito="Saggio", **kw):
    return UnitPolygon(box(X0 + x, Y0 + 1, X0 + x + width, Y0 + 2), us=us, area=area, sito=sito, **kw)


def _settle(w, app):
    w.runner.wait()
    app.processEvents()


def _build(w, app, mw, monkeypatch, **answers):
    monkeypatch.setattr(mw.ParamDialog, "ask", classmethod(
        lambda cls, parent, title, fields, intro="": {**PLANE, **answers}))
    w.create_proxies()
    _settle(w, app)
    return w.chunk.meta["proxies"]


def _said(entries):
    return [(e["name"], e["us"], e["area"]) for e in entries]


def _width(w, e):
    """The length along x of the solid in the file of the entry: which polygon it was built on."""
    import trimesh

    return float(np.ptp(np.asarray(trimesh.load(str(w.chunk.data_dir / e["file"]), process=False).vertices)[:, 0]))


def _two_areas(w):
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("1", "2", 2.0, 1.0))


# ------------------------------------------------------------------------------------------------ built, built again
def test_two_areas_with_the_same_number_keep_a_proxy_each(trench, monkeypatch):
    w, app, mw = trench
    _two_areas(w)
    entries = _build(w, app, mw, monkeypatch)
    assert _said(entries) == [("US1", "1", "1"), ("2.US1", "1", "2")]
    assert entries[0]["file"] != entries[1]["file"]
    assert _width(w, entries[0]) == pytest.approx(0.5, abs=0.05) and _width(w, entries[1]) == pytest.approx(1, abs=0.05)
    entries = _build(w, app, mw, monkeypatch, z=98.0)  # built again: each in its place
    assert _said(entries) == [("US1", "1", "1"), ("2.US1", "1", "2")]
    assert all(e["base_z"] == 98.0 for e in entries)
    # each in a file of its own beside that of the project as it was saved, in case this save fails
    assert [e["file"] for e in entries] == ["proxies/US1-2.ply", "proxies/2.US1-2.ply"]
    assert len(list((w.chunk.data_dir / "proxies").iterdir())) == 4


def test_the_proxy_of_another_area_is_added_to_one_already_there(trench, monkeypatch):
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    first = dict(_build(w, app, mw, monkeypatch)[0])
    assert _said([first]) == [("US1", "1", "1")]  # no clash: the short name
    w.units = [_unit("1", "2", 2.0, 1.0)]
    entries = _build(w, app, mw, monkeypatch)
    assert _said(entries) == [("US1", "1", "1"), ("2.US1", "1", "2")] and entries[0] == first
    assert _width(w, entries[0]) == pytest.approx(0.5, abs=0.05)


def test_an_entry_without_area_is_the_unit_of_that_number(trench, monkeypatch):
    """Projects of earlier versions: the entry of a number without its area is taken by the unit of that number, as
    blender-em does and as a US form without area is read; nothing is renamed."""
    w, app, mw = trench
    w._add_unit(_unit("1", "2", 2.0, 1.0))
    entries = _build(w, app, mw, monkeypatch)
    entries[0]["area"] = None
    del entries[0]["ppg_id"]
    entries = _build(w, app, mw, monkeypatch)
    assert _said(entries) == [("US1", "1", "2")] and _width(w, entries[0]) == pytest.approx(1, abs=0.05)
    # taken by one unit only: the other area gets its own
    entries[0]["area"] = None
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    entries = _build(w, app, mw, monkeypatch)
    assert _said(entries) == [("US1", "1", "2"), ("1.US1", "1", "1")]


def test_areas_exchanged_between_two_polygons(trench, monkeypatch):
    """The names move with the areas, the files with the names: none is lost on the way."""
    w, app, mw = trench
    _two_areas(w)
    entries = _build(w, app, mw, monkeypatch)
    entries[0].update(name="1.US1", file="proxies/1.US1.ply")
    (w.chunk.data_dir / "proxies" / "US1.ply").rename(w.chunk.data_dir / "proxies" / "1.US1.ply")
    w.units[0].area, w.units[1].area = "2", "1"
    entries = _build(w, app, mw, monkeypatch)
    assert sorted(e["area"] for e in entries) == ["1", "2"] and len({e["name"] for e in entries}) == 2
    for e in entries:
        assert _width(w, e) == pytest.approx(1 if e["area"] == "1" else 0.5, abs=0.05)
        assert e["name"] in ("US1", f"{e['area']}.US1")


def test_names_already_stored_are_kept():
    entries = [{"name": "1.US1", "us": "1", "area": "1", "tipo": "US", "file": "proxies/1.US1.ply"}]
    ((old, name),) = P.place_proxies(entries, [("US", "1", "1", None, "Saggio")])
    assert old is entries[0] and name == "1.US1"
    # the number was changed elsewhere and the name was not: not the proxy of US 1 any more, nor its name free
    entries = [{"name": "US1", "us": "2", "area": "1", "tipo": "US", "file": "proxies/US1.ply"}]
    ((old, name),) = P.place_proxies(entries, [("US", "1", "1", None, "Saggio")])
    assert old is None and name == "1.US1"
    # an entry without the fields of its unit: by its name
    entries = [{"name": "US1", "file": "proxies/US1.ply"}]
    ((old, name),) = P.place_proxies(entries, [("US", "1", "3", None, "Saggio")])
    assert old is entries[0] and name == "US1"


def test_the_same_polygon_is_the_same_unit_whatever_its_area():
    entries = [{"name": "US1", "us": "1", "area": "1", "tipo": "US", "file": "proxies/US1.ply", ID_FIELD: "a"}]
    # a was put in area 2, c is new
    got = P.place_proxies(entries, [("US", "1", "1", "c", ""), ("US", "1", "2", "a", "")])
    assert got == [(None, "1.US1"), (entries[0], "US1")]


def test_a_unit_in_pieces_is_one_proxy():
    got = P.place_proxies([], [("US", "1", "1", "a", ""), ("US", "1", "1", "b", ""), ("US", "1", "2", "c", "")])
    assert [n for _o, n in got] == ["US1", "US1", "2.US1"]


def test_file_names_of_odd_areas(tmp_path):
    """An area such as ``A/1`` is no folder; two names a disk takes for one get two files."""
    (a, b) = P.place_proxies([], [("US", "1", "1", None, ""), ("US", "1", "A/1", None, "")])
    assert b[1] == "A/1.US1"
    px = P.UnitProxy(b[1], "1", "A/1", "US", _box_mesh(), 1.0, 1.0, (1, 1), (0, 0))
    assert P.save_proxy(px, tmp_path) == tmp_path / "A_1.US1.ply" and (tmp_path / "A_1.US1.ply").exists()
    names = [n for _o, n in P.place_proxies([{"name": "US1", "us": "1", "area": "x", "file": "proxies/US1.ply"}],
                                            [("US", "1", "a", None, ""), ("US", "1", "A", None, "")])]
    assert len({n.casefold() for n in names}) == 2


# ------------------------------------------------------------------------------------------------ they follow
def test_a_rebuild_leaves_the_other_area_alone(trench, monkeypatch):
    w, app, mw = trench
    _two_areas(w)
    _build(w, app, mw, monkeypatch)
    first = w.chunk.data_dir / w.chunk.meta["proxies"][0]["file"]
    before = first.read_bytes()
    u = w.units[1]
    u.geometry = box(X0 + 2, Y0 + 1, X0 + 4, Y0 + 2)
    w._unit_outline_changed(u, "US 1 modificata")
    _settle(w, app)
    entries = w.chunk.meta["proxies"]
    assert _said(entries) == [("US1", "1", "1"), ("2.US1", "1", "2")]
    assert _width(w, entries[1]) == pytest.approx(2, abs=0.05) and first.read_bytes() == before
    w.undo()  # and back
    _settle(w, app)
    assert _said(w.chunk.meta["proxies"]) == [("US1", "1", "1"), ("2.US1", "1", "2")] and first.read_bytes() == before


def _renumber(w, *changes):
    """Units given another number or area, as the bulk action and the live link do: ``(index, us, area)``."""
    items = []
    for i, us, area in changes:
        u = w.units[i]
        before = (u.tipo, u.us, u.area)
        u.us, u.area = us, area
        items.append((u, before, False))
    w._follow_proxies(items)


def test_a_rename_takes_the_area_only_when_the_name_is_taken(trench, monkeypatch):
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("2", "2", 2.0, 1.0))
    entries = _build(w, app, mw, monkeypatch)
    assert _said(entries) == [("US1", "1", "1"), ("US2", "2", "2")]
    _renumber(w, (1, "1", "2"))
    assert _said(entries) == [("US1", "1", "1"), ("2.US1", "1", "2")]
    assert _width(w, entries[0]) == pytest.approx(0.5, abs=0.05) and _width(w, entries[1]) == pytest.approx(1, abs=0.05)
    _renumber(w, (1, "3", "2"))  # no clash any more: short again
    assert _said(entries) == [("US1", "1", "1"), ("US3", "3", "2")]


def test_numbers_shifted_together_keep_short_names(trench, monkeypatch):
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("2", "1", 2.0, 1.0))
    entries = _build(w, app, mw, monkeypatch)
    _renumber(w, (0, "2", "1"), (1, "3", "1"))
    assert _said(entries) == [("US2", "2", "1"), ("US3", "3", "1")]
    assert _width(w, entries[0]) == pytest.approx(0.5, abs=0.05) and _width(w, entries[1]) == pytest.approx(1, abs=0.05)
    _renumber(w, (0, "3", "1"), (1, "2", "1"))  # exchanged
    assert _said(entries) == [("US3", "3", "1"), ("US2", "2", "1")]
    assert _width(w, entries[0]) == pytest.approx(0.5, abs=0.05) and _width(w, entries[1]) == pytest.approx(1, abs=0.05)
    assert len(list((w.chunk.data_dir / "proxies").iterdir())) == 2


def test_an_old_entry_without_area_is_not_given_to_either_of_two_units(trench, monkeypatch):
    """Without area and identity it may be of either unit of that number: left as it is when one changes."""
    w, app, mw = trench
    _two_areas(w)
    _build(w, app, mw, monkeypatch)
    old = {k: v for k, v in w.chunk.meta["proxies"][0].items() if k != ID_FIELD}
    old["area"] = None
    w.chunk.meta["proxies"] = [dict(old)]
    _renumber(w, (1, "7", "2"))
    assert w.chunk.meta["proxies"] == [old]
    _renumber(w, (0, "8", "1"))  # the only one of that number now
    assert _said(w.chunk.meta["proxies"]) == [("US8", "8", "1")]


def test_deleting_one_leaves_a_file_another_entry_uses(trench, monkeypatch):
    w, app, mw = trench
    _two_areas(w)
    entries = _build(w, app, mw, monkeypatch)
    shared = dict(entries[0], area="3")
    w.chunk.meta["proxies"] = entries + [shared]  # two entries on one file, as a replaced proxy could leave
    w.delete_proxies([0, 1])
    assert w.chunk.meta["proxies"] == [shared] and (w.chunk.data_dir / shared["file"]).exists()
    assert (w.chunk.data_dir / entries[1]["file"]).exists()  # for the undo: tests/test_proxy_files.py


# ------------------------------------------------------------------------------------------------ published
def test_published_media_are_not_written_over_by_another_area(trench, pa_db, monkeypatch):
    """Two chunks, each with a US 1 of its own area: both proxies are called US1, their media are two."""
    from pyarchinit_photogrammetry.pyarchinit import PyArchInit

    w, app, mw = trench
    pa = PyArchInit.connect()
    pa.create_us("Saggio", "2", "1", "US")
    w.pa = pa
    monkeypatch.setattr(w, "_info", lambda *a, **k: None)
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    _build(w, app, mw, monkeypatch, units="drawn")
    w.publish_proxies([0])
    _settle(w, app)
    first = w.chunk.meta["proxies"][0]["id_media"]
    w.units = [_unit("1", "2", 2.0, 1.0)]
    w.chunk.meta["proxies"] = []  # as a chunk of its own
    entries = _build(w, app, mw, monkeypatch, units="drawn")
    assert _said(entries) == [("US1", "1", "2")]
    w.publish_proxies([0])
    _settle(w, app)
    second = entries[0]["id_media"]
    assert second != first
    paths = [pa.db.query("media_table", id_media=i)[0]["filepath"] for i in (first, second)]
    assert [p.rsplit("/", 1)[1] for p in paths] == ["US1.obj", "2.US1.obj"]
    w.publish_proxies([0])  # published again: its own media
    _settle(w, app)
    assert entries[0]["id_media"] == second and len(pa.db.query("media_to_entity_table", id_media=first)) == 1


# ------------------------------------------------------------------------------------------------ site, IFC, tables
def _box_mesh(x0=0.0, size=1.0):
    import trimesh

    m = trimesh.creation.box(extents=(size, size, size))
    m.apply_translation((x0 + size / 2, size / 2, size / 2))
    return m


def _two(area_b="2"):
    return [P.UnitProxy("US1", "1", "1", "US", _box_mesh(), 1.0, 1.0, (1.0, 1.0), (0.0, 0.0)),
            P.UnitProxy("2.US1", "1", area_b, "US", _box_mesh(2), 1.0, 1.0, (1.0, 1.0), (0.0, 0.0)),
            P.UnitProxy("US5", "5", "1", "US", _box_mesh(4), 1.0, 1.0, (1.0, 1.0), (0.0, 0.0))]


def test_the_site_tells_the_two_volumes_apart(tmp_path):
    from pyarchinit_photogrammetry.io import site, site_volumes

    entries = [{"name": px.name, "us": px.us, "area": px.area, "tipo": "US", "file": "x.ply", "volume_m3": 1.0,
                "area_m2": 1.0, "z_top": [1, 1], "z_bottom": [0, 0]} for px in _two()]
    chunk = SimpleNamespace(meta={"proxies": entries}, label="C")
    prepared = {"kept": [(e, _box_mesh()) for e in entries], "keys": [e["name"] for e in entries], "blob": b"glb",
                "lo": np.zeros(3), "hi": np.ones(3), "origin": None}
    site_volumes.write(chunk, prepared, tmp_path, "data", site._Shift(), lambda t: t, None, None, [])
    vols = json.loads((tmp_path / "proxies.json").read_text(encoding="utf-8"))["volumes"]
    assert [v["label"] for v in vols] == ["US 1", "2.US 1", "US 5"]
    entries[1]["area"] = " 2 "  # as typed in a form
    site_volumes.write(chunk, prepared, tmp_path, "data", site._Shift(), lambda t: t, None, None, [])
    vols = json.loads((tmp_path / "proxies.json").read_text(encoding="utf-8"))["volumes"]
    assert [v["label"] for v in vols] == ["US 1", "2.US 1", "US 5"]


FORMS = [{"area": "1", "us": "1", "unita_tipo": "US", "d_stratigrafica": "argilla", "rapporti": ""},
         {"area": "2", "us": "1", "unita_tipo": "US", "d_stratigrafica": "cenere", "rapporti": ""},
         {"area": "1", "us": "5", "unita_tipo": "US", "d_stratigrafica": "sabbia",
          "rapporti": "[['Copre', '1', '1', 'Saggio']]"}]


def _relations(f):
    return [(r.RelatingElement, r.Name, r.RelatedElement) for r in f.by_type("IfcRelConnectsElements")]


def _area(e):
    import ifcopenshell.util.element as ue

    return ue.get_psets(e)["PyArchInit_US"]["Area"]


def test_ifc_relations_reach_the_unit_of_their_area(tmp_path):
    pytest.importorskip("ifcopenshell")
    import ifcopenshell

    from pyarchinit_photogrammetry.bim import ifc

    f = ifcopenshell.open(str(ifc.export_proxies_ifc(_two(), tmp_path / "a.ifc", site="Saggio", us_records=FORMS)))
    ((a, rel, b),) = _relations(f)
    assert (a.Name, rel, b.Name) == ("US5", "Copre", "US1") and _area(b) == "1"


def test_ifc_gives_no_unit_the_form_of_another_area(tmp_path):
    """Only area 1 has the form of US 1: the US 1 of area 2 has none, also when it is the only US 1 of the file; a form
    or a unit without its area is of that number, as it always was."""
    from pyarchinit_photogrammetry.bim import project

    els, _ = project.proxy_elements(_two(), "k", [FORMS[0], FORMS[2]], "Saggio")
    props = [e.psets[project.PSET_US] for e in els]
    assert props[0]["d_stratigrafica"] == "argilla" and "d_stratigrafica" not in props[1]
    els, _ = project.proxy_elements(_two()[1:], "k", [FORMS[0]], "Saggio")
    assert "d_stratigrafica" not in els[0].psets[project.PSET_US]
    for area, form in (("2", {**FORMS[0], "area": ""}), (None, FORMS[0]), ("01", FORMS[0])):
        els, _ = project.proxy_elements(_two(area)[1:2], "k", [form], "Saggio")
        assert els[0].psets[project.PSET_US]["d_stratigrafica"] == "argilla"


def test_ifc_drops_a_relation_to_the_unit_of_another_area(tmp_path):
    """US 5 covers US 1 of area 1; the file has only that of area 2. Without an area the relation is kept."""
    pytest.importorskip("ifcopenshell")
    import ifcopenshell

    from pyarchinit_photogrammetry.bim import ifc

    def written(proxies, forms):
        path = ifc.export_proxies_ifc(proxies, tmp_path / "a.ifc", site="Saggio", us_records=forms)
        return [(a.Name, rel, b.Name) for a, rel, b in _relations(ifcopenshell.open(str(path)))]

    assert written(_two()[1:], FORMS) == []
    loose = [*FORMS[:2], {**FORMS[2], "rapporti": "[['Copre', '1', '', 'Saggio']]"}]
    assert written(_two()[1:], loose) == [("US5", "Copre", "2.US1")]
    assert written(_two(None)[1:], FORMS) == [("US5", "Copre", "2.US1")]  # the unit has no area
    # said by both forms, one without the area: one relation
    both = [FORMS[0], {**FORMS[1], "area": "2", "rapporti": "[['Uguale a', '5', '1', 'Saggio']]"},
            {**FORMS[2], "rapporti": "[['Uguale a', '1', '', 'Saggio']]"}]
    assert len(written(_two()[1:], both)) == 1


def test_ifc_relations_between_two_chunks_know_the_area(tmp_path):
    """The other unit is in another chunk of the file: found with its area, and not the only one of its number."""
    pytest.importorskip("ifcopenshell")
    from pyarchinit_photogrammetry.bim import project

    ifc = project.ProjectIfc("Rilievo", "EPSG:3004", (0.0, 0.0, 0.0), "Saggio")
    one, five = object(), object()
    ifc.register_unit(one, "US", "1", "2")
    ifc.register_unit(five, "US", "5", None)
    areas = project._Areas([("5", "1")])
    assert ifc._unit_by_number(areas.key("1", "1")) is None
    assert ifc._unit_by_number(areas.key("1", "2")) is one and ifc._unit_by_number(areas.key("1", None)) is one
    assert ifc._unit_by_number(areas.key("5", "1")) is five


def test_ifc_surfaces_of_two_areas_are_two_elements():
    import trimesh

    from pyarchinit_photogrammetry.bim import project

    g = trimesh.creation.box(extents=(10, 10, 0.1)).subdivide().subdivide().subdivide()
    units = [UnitPolygon(box(-4, -4, -1, 4), us="1", area="1"), UnitPolygon(box(1, -4, 2, 4), us="1", area="2"),
             UnitPolygon(box(3, -4, 4, 4), us="1", area="2"), UnitPolygon(box(-1, -4, 1, 4), us="5", area="1")]
    els, _ = project.surface_elements(g, units, "k", FORMS, "Saggio")
    assert [e.unit for e in els] == [("US", "1", "1"), ("US", "1", "2"), ("US", "5", "1")]
    assert [e.psets[project.PSET_US]["d_stratigrafica"] for e in els] == ["argilla", "cenere", "sabbia"]


def test_forms_of_every_area_reach_the_ifc_of_the_window_and_of_the_command_line(pa_db):
    from pyarchinit_photogrammetry.bim.project import Records
    from pyarchinit_photogrammetry.pyarchinit import PyArchInit

    pa = PyArchInit.connect()
    pa.create_us("Saggio", "2", "1", "US", d_stratigrafica="cenere")
    recs = Records(pa.us_forms("Saggio"))
    assert recs.get("1", "1")["d_stratigrafica"] == "Strato 1" and recs.get("1", "2")["d_stratigrafica"] == "cenere"


def test_an_outline_changed_twice_while_busy_is_one_proxy(trench, monkeypatch):
    """Two changes waiting for the same proxy: built once, with its short name."""
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    (e,) = _build(w, app, mw, monkeypatch)
    w._rebuild_proxies([(e[ID_FIELD], "US1", {"base": 99.0, "thickness": None})] * 2)
    _settle(w, app)
    assert _said(w.chunk.meta["proxies"]) == [("US1", "1", "1")]
    assert sorted(p.name for p in (w.chunk.data_dir / "proxies").iterdir()) == ["US1-2.ply", "US1.ply"]  # and the saved


def test_the_pieces_of_a_unit_renumbered_together_are_one_proxy(trench, monkeypatch):
    """An entry of an earlier version, without the identity of its polygon, is found by both pieces of its unit."""
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("1", "1", 2.0, 1.0))
    (e,) = _build(w, app, mw, monkeypatch)
    del e[ID_FIELD]
    _renumber(w, (0, "7", "1"), (1, "7", "1"))
    assert _said(w.chunk.meta["proxies"]) == [("US7", "7", "1")]
    assert [p.name for p in (w.chunk.data_dir / "proxies").iterdir()] == ["US1.ply"]  # of the saved project too


# ------------------------------------------------------------------------------------------------ two sites, odd areas
def test_two_sites_with_the_same_area_and_number_keep_a_proxy_each(trench, monkeypatch):
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("1", "1", 2.0, 1.0, sito="Altro"))
    for _again in range(2):
        entries = _build(w, app, mw, monkeypatch)
        assert [(e["name"], e["sito"]) for e in entries] == [("US1", "Saggio"), ("1.US1", "Altro")]
        assert _width(w, entries[0]) == pytest.approx(0.5, abs=0.05)
        assert _width(w, entries[1]) == pytest.approx(1, abs=0.05)
    for e in entries:  # of an earlier version, without the identity of the polygon: each still of its site
        del e[ID_FIELD]
    _renumber(w, (1, "7", "1"))
    assert _said(entries) == [("US1", "1", "1"), ("US7", "7", "1")]


def test_the_site_is_part_of_the_identity_of_a_unit():
    here = {"name": "US1", "us": "1", "area": "1", "tipo": "US", "sito": "Saggio", "file": "proxies/US1.ply"}

    def place(entries, *units):
        return P.place_proxies(entries, [("US", "1", "1", pid, site) for pid, site in units])

    assert place([here], (None, "Altro")) == [(None, "1.US1")]
    assert place([here], (None, "")) == [(here, "US1")]  # a site not known is any
    old = {k: v for k, v in here.items() if k != "sito"}
    assert place([old], (None, "Altro")) == [(old, "US1")]
    assert place([old], (None, "Altro"), (None, "Saggio")) == [(old, "US1"), (None, "1.US1")]
    old["name"] = "1.US1"
    assert place([old, here], (None, "Altro"), (None, "Saggio")) == [(old, "1.US1"), (here, "US1")]
    assert place([{**here, ID_FIELD: "a"}], ("a", "Altro"))[0][1] == "US1"  # the same polygon
    assert [n for _e, n in place([], (None, "A"), (None, "B"), (None, "C"))] == ["US1", "1.US1", "1.US1-2"]
    assert [n for _e, n in place([], ("a", "A"), ("b", ""))] == ["US1", "US1"]  # two pieces, one without its site


def test_area_01_is_area_1():
    """As the US forms are read (``Records``): the proxies and the IFC have one rule."""
    entry = {"name": "1.US1", "us": "1", "area": "1", "tipo": "US", "file": "proxies/1.US1.ply"}
    assert P.place_proxies([entry], [("US", "1", "01", None, "")]) == [(entry, "1.US1")]
    got = P.place_proxies([], [("US", "1", "1", "a", ""), ("US", "1", " 01", "b", ""), ("US", "1", "10", "c", "")])
    assert [n for _e, n in got] == ["US1", "US1", "10.US1"]


# ------------------------------------------------------------------------------------------------ the project not saved
def _reopened(w):
    """The proxies of the project as it is saved: ``{(us, area): width of the solid}``, None for a file missing."""
    import pyarchinit_photogrammetry as ppg
    import trimesh

    ch = ppg.Document.open(w.doc.path).chunks[0]
    out = {}
    for e in ch.meta["proxies"]:
        path = ch.data_dir / e["file"]
        out[e["us"], e["area"]] = round(float(np.ptp(np.asarray(trimesh.load(
            str(path), process=False).vertices)[:, 0])), 1) if path.exists() else None
    return out


def test_numbers_exchanged_and_not_saved_leave_the_saved_project_right(trench, monkeypatch):
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("2", "1", 2.0, 1.0))
    entries = _build(w, app, mw, monkeypatch)
    w._store_drawings()
    w.doc.save()
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}
    _renumber(w, (0, "2", "1"), (1, "1", "1"))
    assert _said(entries) == [("US2", "2", "1"), ("US1", "1", "1")]
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}
    assert _width(w, entries[0]) == pytest.approx(0.5, abs=0.05) and _width(w, entries[1]) == pytest.approx(1, abs=0.05)
    # one built again now, whose name is the file of the other: written in its own
    u = w.units[0]
    u.geometry = box(X0 + 0.5, Y0 + 1, X0 + 2, Y0 + 2)
    w._unit_outline_changed(u, "US 2 modificata")
    _settle(w, app)
    assert _said(w.chunk.meta["proxies"]) == [("US2", "2", "1"), ("US1", "1", "1")]
    assert _width(w, w.chunk.meta["proxies"][0]) == pytest.approx(1.5, abs=0.05)
    assert _width(w, w.chunk.meta["proxies"][1]) == pytest.approx(1, abs=0.05)
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}
    w.doc.save()
    assert _reopened(w) == {("2", "1"): 1.5, ("1", "1"): 1.0}


def test_numbers_changed_one_after_the_other_and_not_saved(trench, monkeypatch):
    """US 1 becomes 3, then US 2 becomes 1: no file of the saved project is taken, or moved away."""
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("2", "1", 2.0, 1.0))
    _build(w, app, mw, monkeypatch)
    w.doc.save()
    _renumber(w, (0, "3", "1"))
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}
    _renumber(w, (1, "1", "1"))
    assert _said(w.chunk.meta["proxies"]) == [("US3", "3", "1"), ("US1", "1", "1")]
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}
    u = w.units[0]  # built again under its new number: in a file of its own
    u.geometry = box(X0 + 0.5, Y0 + 1, X0 + 2, Y0 + 2)
    w._unit_outline_changed(u, "US 3 modificata")
    _settle(w, app)
    assert _width(w, w.chunk.meta["proxies"][0]) == pytest.approx(1.5, abs=0.05)
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}
    u.geometry = box(X0 + 0.5, Y0 + 1, X0 + 1, Y0 + 2)
    w._unit_outline_changed(u, "US 3 modificata")
    _settle(w, app)
    _renumber(w, (1, "2", "1"))  # taken back: the files too
    _renumber(w, (0, "1", "1"))
    assert _reopened(w) == {("1", "1"): 0.5, ("2", "1"): 1.0}


def test_proxies_built_again_under_exchanged_names(trench, monkeypatch):
    """Only one of two exchanged proxies is built again: its name is the file of the other, which stays."""
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("2", "1", 2.0, 1.0))
    _build(w, app, mw, monkeypatch)
    w.doc.save()
    _renumber(w, (0, "2", "1"), (1, "1", "1"))
    both, w.units = w.units, w.units[:1]
    entries = _build(w, app, mw, monkeypatch, z=98.0)
    w.units = both
    assert _said(entries) == [("US2", "2", "1"), ("US1", "1", "1")]
    assert _width(w, entries[0]) == pytest.approx(0.5, abs=0.05) and _width(w, entries[1]) == pytest.approx(1, abs=0.05)
    assert _reopened(w) == {("2", "1"): 0.5, ("1", "1"): 1.0}


def test_a_proxy_built_again_and_not_saved_leaves_the_saved_solid(trench, monkeypatch):
    """The saved project has the volume and the solid of before until it is saved again."""
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    _build(w, app, mw, monkeypatch)
    w.doc.save()
    folder, u = w.chunk.data_dir / "proxies", w.units[0]
    for width in (1.5, 2.5):  # twice: the second in the file of the first
        u.geometry = box(X0 + 0.5, Y0 + 1, X0 + 0.5 + width, Y0 + 2)
        w._unit_outline_changed(u, "US 1 modificata")
        _settle(w, app)
        (e,) = w.chunk.meta["proxies"]
        assert e["name"] == "US1" and _width(w, e) == pytest.approx(width, abs=0.05)
        assert _reopened(w) == {("1", "1"): 0.5} and w.isWindowModified()
        assert len(list(folder.iterdir())) == 2
    w.doc.save()
    assert _reopened(w) == {("1", "1"): 2.5}


# ------------------------------------------------------------------------------------------------ "/" and "\\"
def test_the_file_of_an_entry_is_one_however_it_is_written(tmp_path):
    from pathlib import PurePosixPath, PureWindowsPath

    data = PureWindowsPath(r"C:\scavo\scavo.ppg.files\chunk_0")
    assert P.stored_file(data / "proxies" / "2.US1.ply", data) == "proxies/2.US1.ply"
    data = PurePosixPath("/scavo/scavo.ppg.files/chunk_0")
    assert P.stored_file(data / "proxies" / "2.US1.ply", data) == "proxies/2.US1.ply"
    assert P.file_key("proxies\\US1.ply") == P.file_key("proxies/us1.PLY") != P.file_key("proxies/US1-2.ply")
    assert P.file_key(None) == P.file_key("") == ""
    for file in ("proxies\\US1.ply", "proxies/US1.ply"):
        assert P.file_path(tmp_path, {"file": file}) == tmp_path / "proxies" / "US1.ply"
        assert P.file_stem({"file": file}) == "US1"
        assert P.free_stem("US1", "", [{"file": file}]) == "US1-2"


@pytest.mark.parametrize("had, has", [("/", "\\"), ("\\", "/"), ("/", "/"), ("\\", "\\")])
def test_a_file_in_use_is_not_dropped_however_it_is_written(tmp_path, had, has):
    """A project of a Mac on Windows: the proxy built again had ``proxies/US1.ply`` and has ``proxies\\US1.ply``: one
    file, which was removed just after it was written."""
    (tmp_path / "proxies").mkdir()
    for n in ("US1", "US2"):
        (tmp_path / "proxies" / f"{n}.ply").write_bytes(b"ply")
    P.drop_files(tmp_path, [f"proxies{had}US1.ply", f"proxies{had}US2.ply", None], [{"file": f"proxies{has}US1.ply"}])
    assert [p.name for p in (tmp_path / "proxies").iterdir()] == ["US1.ply"]


def _as_on_windows(entries):
    for e in entries:
        e["file"] = e["file"].replace("/", "\\")


def test_a_project_saved_on_windows_is_opened_with_its_solids(trench, monkeypatch):
    import pyarchinit_photogrammetry as ppg

    w, app, mw = trench
    _two_areas(w)
    _as_on_windows(_build(w, app, mw, monkeypatch))
    w.doc.save()
    assert "proxies\\\\US1.ply" in w.doc.path.read_text()
    chunk = ppg.Document.open(w.doc.path).chunks[0]
    assert [e["file"] for e in chunk.meta["proxies"]] == ["proxies/US1.ply", "proxies/2.US1.ply"]


def test_every_reader_finds_a_file_written_on_windows(trench, monkeypatch):
    """Also when the entry comes in with the project open (a plugin, a script)."""
    from pyarchinit_photogrammetry.bim.project import _chunk_proxies
    from pyarchinit_photogrammetry.engine import orient
    from pyarchinit_photogrammetry.gui.scene import build_scene
    from pyarchinit_photogrammetry.io import site_volumes

    w, app, mw = trench
    _two_areas(w)
    _as_on_windows(_build(w, app, mw, monkeypatch))
    assert len(w._proxy_objects()) == 2
    assert len(_chunk_proxies(w.chunk)) == 2
    assert len(site_volumes.present(w.chunk)) == 2
    assert build_scene(w.chunk, "proxies").mesh_vertices is not None
    _records, meshes = orient._proxies(w.chunk, np.eye(4), 1.0)
    assert len(meshes) == 2


def test_the_window_follows_files_written_on_windows(trench, monkeypatch):
    """Renamed, built again, built anew and deleted: each solid stays with its unit, no file is left or lost."""
    w, app, mw = trench
    _two_areas(w)
    entries = _build(w, app, mw, monkeypatch)

    def files():
        return {p.relative_to(w.chunk.data_dir).as_posix() for p in (w.chunk.data_dir / "proxies").iterdir()}

    w.chunk.meta["proxies"], before = [], entries  # the project as saved uses none of them
    w.doc.save()
    w.chunk.meta["proxies"] = before
    _as_on_windows(before)
    _renumber(w, (0, "5", "1"))
    assert before[0]["file"] == "proxies/US5.ply" and files() == {"proxies/US5.ply", "proxies/2.US1.ply"}
    _as_on_windows(before)
    w.units[1].geometry = box(X0 + 2, Y0 + 1, X0 + 4, Y0 + 2)
    w._unit_outline_changed(w.units[1], "US 1 modificata")
    _settle(w, app)
    entries = w.chunk.meta["proxies"]
    assert entries[1]["file"] == "proxies/2.US1.ply" and files() == {"proxies/US5.ply", "proxies/2.US1.ply"}
    assert _width(w, entries[1]) == pytest.approx(2, abs=0.05)
    _as_on_windows(entries)
    entries = _build(w, app, mw, monkeypatch, z=98.0)
    assert {e["file"] for e in entries} == {"proxies/US5-2.ply", "proxies/2.US1-2.ply"}
    assert files() == {"proxies/US5.ply", "proxies/2.US1.ply", "proxies/US5-2.ply", "proxies/2.US1-2.ply"}
    _as_on_windows(entries)
    w.delete_proxies([0])
    w.save_document()
    w.close()
    assert files() == {"proxies/2.US1-2.ply"}


def test_two_entries_on_one_file_written_in_two_ways(trench, monkeypatch):
    """The file two entries share is not moved from under one of them when the other is renamed."""
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    (e,) = _build(w, app, mw, monkeypatch)
    w.chunk.meta["proxies"] = []
    w.doc.save()  # the saved project uses no file
    w.chunk.meta["proxies"] = [e, {**e, "name": "X", "us": "9", "ppg_id": "x", "file": "proxies\\US1.ply"}]
    _renumber(w, (0, "5", "1"))
    assert e["name"] == "US5" and (w.chunk.data_dir / "proxies" / "US1.ply").exists()


# ------------------------------------------------------------------------------------------------ whose proxy it is
def test_a_unit_without_area_does_not_take_the_proxies_of_two_areas(trench, monkeypatch):
    w, app, mw = trench
    _two_areas(w)
    entries = _build(w, app, mw, monkeypatch)
    for e in entries:
        del e[ID_FIELD]
    before = json.dumps(entries)
    w.units = [_unit("1", None, 3.5, 0.5)]
    _renumber(w, (0, "7", None))
    assert json.dumps(w.chunk.meta["proxies"]) == before


def _busy(w):
    """A task that runs until the event returned is set."""
    import threading

    gate = threading.Event()
    assert w.run_task("Attesa", lambda p: gate.wait(30), save=False, refresh=False)
    return gate


def test_an_outline_then_the_area_changed_while_a_task_runs(trench, monkeypatch):
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w._add_unit(_unit("2", "2", 4.0, 0.5))
    _build(w, app, mw, monkeypatch)
    gate = _busy(w)
    try:
        w.units[0].geometry = box(X0 + 0.5, Y0 + 1, X0 + 2, Y0 + 2)
        w._follow_proxies([(w.units[0], ("US", "1", "1"), True)])
        _renumber(w, (0, "2", "1"))  # and its name changes with it: 1.US2
    finally:
        gate.set()
    _settle(w, app)
    w._run_qgis_waiting()  # the next look
    _settle(w, app)
    entries = w.chunk.meta["proxies"]
    assert _said(entries) == [("1.US2", "2", "1"), ("US2", "2", "2")]
    assert _width(w, entries[0]) == pytest.approx(1.5, abs=0.05)
    assert _width(w, entries[1]) == pytest.approx(0.5, abs=0.05)
    assert not w._qgis_waiting["proxies"]


def test_renamed_or_deleted_while_it_is_built_again(trench, monkeypatch):
    w, app, mw = trench
    _two_areas(w)
    _build(w, app, mw, monkeypatch)
    made, waiting = P.proxies_for_units, []

    def slow(*a, **k):
        waiting[0]()
        return made(*a, **k)

    import threading

    for step in ("rename", "delete"):
        gate = threading.Event()
        waiting[:] = [lambda: gate.wait(30)]
        monkeypatch.setattr(P, "proxies_for_units", slow)
        w.units[0].geometry = box(X0 + 0.5, Y0 + 1, X0 + (2 if step == "rename" else 1.2), Y0 + 2)
        w._follow_proxies([(w.units[0], (w.units[0].tipo, w.units[0].us, w.units[0].area), True)])
        if step == "rename":
            _renumber(w, (0, "8", "1"))
        else:
            w.delete_proxies([0])
        gate.set()
        _settle(w, app)
        entries = w.chunk.meta["proxies"]
        if step == "rename":
            assert _said(entries) == [("US8", "8", "1"), ("2.US1", "1", "2")]
            assert _width(w, entries[0]) == pytest.approx(1.5, abs=0.05)
        else:
            assert _said(entries) == [("2.US1", "1", "2")]
        files = {p.relative_to(w.chunk.data_dir).as_posix() for p in (w.chunk.data_dir / "proxies").iterdir()}
        # with that of the saved project, and the one the undo of the deletion wants
        assert files == {e["file"] for e in entries} | {"proxies/US1.ply"} | (
            {"proxies/US8.ply"} if step == "delete" else set())


# ------------------------------------------------------------------------------------------------ published again
@pytest.fixture
def published(trench, pa_db, monkeypatch):
    """US 1 of area 1 and of area 2, with their forms, published from one chunk: ``(w, publish, pa, rows)``."""
    from pyarchinit_photogrammetry.pyarchinit import PyArchInit

    w, app, mw = trench
    pa = PyArchInit.connect()
    pa.create_us("Saggio", "2", "1", "US")
    w.pa = pa
    monkeypatch.setattr(w, "_info", lambda *a, **k: None)
    _two_areas(w)
    _build(w, app, mw, monkeypatch)

    def publish(*rows):
        w.publish_proxies(list(rows))
        _settle(w, app)

    return w, publish, pa, {a: pa.us_id("Saggio", a, "1", "US") for a in ("1", "2")}


def _media(pa):
    """``{file name: the rows it is linked to}``, those linked to none too."""
    return {m["filepath"].rsplit("/", 1)[1]: sorted(int(r["id_entity"]) for r in pa.db.query(
        "media_to_entity_table", id_media=m["id_media"])) for m in pa.db.query("media_table", mediatype="3d_model")}


def _as_before(*entries):
    """Entries as an earlier version left them when publishing."""
    for e in entries:
        for k in ("id_us", "media_file", "media_db"):
            e.pop(k, None)


def _published_width(pa, e):
    import trimesh

    path = pa.db.query("media_table", id_media=e["id_media"])[0]["filepath"]
    return float(np.ptp(np.asarray(trimesh.load(path, process=False, force="mesh").vertices)[:, 0]))


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize("stored", [True, False])  # False: published by an earlier version
def test_areas_exchanged_after_publishing(published, order, stored):
    """Each area has the solid of its unit, and one link: the one of before goes, a link of the user stays."""
    from pyarchinit_photogrammetry.pyarchinit.media import link_media

    w, publish, pa, rows = published
    publish(0, 1)
    entries = w.chunk.meta["proxies"]
    assert _media(pa) == {"US1.obj": [rows["1"]], "2.US1.obj": [rows["2"]]}
    other = pa.us_id("Saggio", "1", "3", "US")
    link_media(pa.db, entries[0]["id_media"], "US", other)  # made in PyArchInit by the user
    if not stored:
        _as_before(*entries)
    _renumber(w, (0, "1", "2"), (1, "1", "1"))
    for i in order:
        publish(i)
    linked = {}
    for name, ids in _media(pa).items():
        for i in ids:
            linked.setdefault(i, []).append(name)
    assert len(linked[rows["1"]]) == len(linked[rows["2"]]) == 1 and len(linked[other]) == 1
    for e, width in zip(w.chunk.meta["proxies"], (0.5, 1.0)):
        media = {int(r["id_media"]) for r in pa.db.query("media_to_entity_table", id_entity=rows[e["area"]],
                                                         entity_type="US")}
        assert media == {e["id_media"]} and _published_width(pa, e) == pytest.approx(width, abs=0.05)


def test_a_proxy_without_area_does_not_write_over_that_of_area_2(published):
    """It is linked to the form of area 1: its media is of area 1 too."""
    w, publish, pa, rows = published
    entries = w.chunk.meta["proxies"]
    entries[0]["name"], entries[1]["name"] = "1.US1", "US1"
    publish(1)
    assert _media(pa) == {"US1.obj": [rows["2"]]}
    w.chunk.meta["proxies"] = [dict(entries[0], name="US1", area=None)]
    publish(0)
    assert _media(pa) == {"US1.obj": [rows["2"]], "1.US1.obj": [rows["1"]]}
    assert _published_width(pa, entries[1]) == pytest.approx(1, abs=0.05)


@pytest.mark.parametrize("forms", [True, False])
def test_two_chunks_of_an_older_project_stop_sharing_a_media(published, forms):
    from pyarchinit_photogrammetry.pyarchinit.media import link_media

    w, publish, pa, rows = published
    one, two = w.chunk.meta["proxies"]
    two["name"] = "US1"
    w.chunk.meta["proxies"] = [one]
    publish(0)
    two.update(id_media=one["id_media"], linked=True)  # both published on US1.obj
    _as_before(one, two)
    if forms:
        link_media(pa.db, one["id_media"], "US", rows["2"])
    else:
        with pa.db.begin() as conn:
            for t in ("media_to_entity_table", "us_table"):
                conn.execute(pa.db.table(t).delete())
    other = w.doc.add_chunk("Saggio 2")
    other.meta["proxies"] = [dict(one)]
    w.chunk.meta["proxies"] = [two]
    publish(0)
    assert two["id_media"] != one["id_media"]
    assert _media(pa) == ({"US1.obj": [rows["1"]], "2.US1.obj": [rows["2"]]} if forms else
                          {"US1.obj": [], "2.US1.obj": []})
    w.chunk.meta["proxies"] = [one]  # and the other keeps its own
    other.meta["proxies"] = [two]
    first = one["id_media"]
    publish(0)
    assert one["id_media"] == first


@pytest.mark.parametrize("earlier, again", [(False, False), (True, False), (False, True)])
def test_a_link_made_by_hand_is_never_removed(published, earlier, again):
    """Published without a form, then the form made and linked by hand in PyArchInit, then the area changed."""
    from pyarchinit_photogrammetry.pyarchinit.media import link_media

    w, publish, pa, rows = published
    with pa.db.begin() as conn:
        conn.execute(pa.db.table("us_table").delete().where(pa.db.table("us_table").c.id_us == rows["1"]))
    publish(0)
    e = w.chunk.meta["proxies"][0]
    assert e["linked"] is False and _media(pa)["US1.obj"] == []
    if earlier:
        _as_before(e)
    hand = pa.create_us("Saggio", "1", "1", "US")
    link_media(pa.db, e["id_media"], "US", hand)
    if again:  # on the form linked by hand: the link is still not of the program
        publish(0)
        assert e["linked"] is True
    w.units[1].area = "3"
    w._follow_proxies([(w.units[1], ("US", "1", "2"), False)])
    _renumber(w, (0, "1", "2"))
    publish(0)
    assert _media(pa) == {"US1.obj": [hand], "2.US1.obj": [rows["2"]]}


@pytest.mark.parametrize("by_hand", [False, True])
def test_a_proxy_built_again_keeps_where_it_was_published(published, trench, monkeypatch, by_hand):
    """Published, built again with another base, published, its area changed, published: the link of the program goes,
    one made by hand stays."""
    from pyarchinit_photogrammetry.pyarchinit.media import link_media

    w, publish, pa, rows = published
    _w, app, mw = trench
    if by_hand:  # published before there was a form, then linked in PyArchInit
        with pa.db.begin() as conn:
            conn.execute(pa.db.table("us_table").delete().where(pa.db.table("us_table").c.id_us == rows["1"]))
    publish(0)
    if by_hand:
        rows["1"] = pa.create_us("Saggio", "1", "1", "US")
        link_media(pa.db, w.chunk.meta["proxies"][0]["id_media"], "US", rows["1"])
        publish(0)
    fields = ("id_media", "id_us", "linked", "media_file", "media_db", "link_by_hand")
    before = {k: w.chunk.meta["proxies"][0].get(k) for k in fields}
    assert before["linked"] and bool(before["link_by_hand"]) is by_hand
    said = []
    monkeypatch.setattr(w.log_pane, "info", said.append)
    entries = _build(w, app, mw, monkeypatch, z=98.0)
    assert {k: entries[0].get(k) for k in fields} == before and "id_media" not in entries[1]
    assert [t.split(":")[0] for t in said if "ripubblicare" in t] == ["US1"]
    publish(0)
    w.units[1].area = "3"
    w._follow_proxies([(w.units[1], ("US", "1", "2"), False)])
    _renumber(w, (0, "1", "2"))
    publish(0)
    assert _media(pa) == {"US1.obj": [rows["1"]] if by_hand else [], "2.US1.obj": [rows["2"]]}


@pytest.mark.parametrize("earlier", [False, True])
def test_the_links_of_another_database_stay(published, tmp_path, monkeypatch, earlier):
    """The numbers of the media and of the form of one database exist in the other, for another proxy."""
    from pyarchinit_photogrammetry.pyarchinit import PyArchInit
    from pyarchinit_photogrammetry.pyarchinit.demo_db import create_demo_database
    from pyarchinit_photogrammetry.pyarchinit.media import register_media

    w, publish, pa, rows = published
    publish(0)
    e = w.chunk.meta["proxies"][0]
    if earlier:
        _as_before(e)
    cfg = create_demo_database(tmp_path / "other", site="Altro", name="altro.sqlite", demo_content=False, us_list=tuple(
        (a, us, "US", "", "", "I", "1", "") for a, us in (("1", "1"), ("1", "2"), ("2", "1"))))
    cfg.write_text(cfg.read_text().replace("scavo.sqlite", "altro.sqlite"))
    monkeypatch.setenv("PYARCHINIT_HOME", str(tmp_path / "other"))
    there = PyArchInit.connect()
    there.create_us("Saggio", "2", "1", "US")
    while True:  # media there up to the number of ours, on the form with the number of ours
        obj = P.save_proxy(P.UnitProxy("US1", "1", "1", "US", _box_mesh(), 1.0, 1.0, (1, 1), (0, 0)),
                           tmp_path / "proxy_us" / "Altro", "obj", stem=f"US1-{len(there.db.query('media_table')) + 2}")
        n = register_media(there.db, obj, mediatype="3d_model", links=[("US", rows["1"])], **there._media_dirs())
        if n >= e["id_media"]:
            break
    assert n == e["id_media"]
    before = there.db.query("media_to_entity_table", id_media=n)
    assert [int(r["id_entity"]) for r in before] == [rows["1"]]
    w.pa = there
    w.chunk.meta["proxies"] = [e]
    _renumber(w, (0, "1", "2"))
    publish(0)
    assert there.db.query("media_to_entity_table", id_media=n) == before


def test_what_is_kept_of_the_database_says_nothing_of_it(published):
    """The entry goes into the project file: no password, no address, no path of the database."""
    w, publish, pa, _rows = published
    publish(0)
    e = w.chunk.meta["proxies"][0]
    assert e["media_file"].endswith("US1.obj") and len(e["media_db"]) == 16
    url = pa.db.engine.url
    assert str(url.database) not in json.dumps(e)
    from pyarchinit_photogrammetry.pyarchinit.database import database_mark

    class Url:
        def __init__(self, password):
            self.drivername, self.host, self.port, self.database = "postgresql", "10.0.0.5", 5432, "scavo"
            self.username, self.password = "enzo", password

    assert database_mark(Url("a")) == database_mark(Url("b")) != database_mark(url)


@pytest.mark.parametrize("written", ["/", "\\"])  # how the entry says the file of the media
def test_a_link_removed_is_said_in_the_log(published, monkeypatch, written):
    w, publish, pa, _rows = published
    publish(0, 1)
    e = w.chunk.meta["proxies"][0]
    e["media_file"] = e["media_file"].replace("/", written)
    said = []
    monkeypatch.setattr(w.log_pane, "info", said.append)
    w.units[1].area = "3"
    w._follow_proxies([(w.units[1], ("US", "1", "2"), False)])
    _renumber(w, (0, "1", "2"))
    publish(0)
    (line,) = [t for t in said if "ollegamento" in t]
    assert "US1.obj" in line and "US 1" in line and "area 1" in line and "2.US1.obj" in line


# ------------------------------------------------------------------------------------------------ saved by the step
def test_new_proxies_are_in_the_saved_project(trench, monkeypatch):
    w, app, mw = trench
    w._add_unit(_unit("1", "1", 0.5, 0.5))
    w.doc.save()
    w.setWindowModified(False)
    _build(w, app, mw, monkeypatch)
    assert _reopened(w) == {("1", "1"): 0.5} and not w.isWindowModified()


def test_what_publishing_writes_in_the_entry_is_saved(published):
    import pyarchinit_photogrammetry as ppg

    w, publish, _pa, rows = published
    publish(0)
    (e, _other) = ppg.Document.open(w.doc.path).chunks[0].meta["proxies"]
    assert e["id_us"] == rows["1"] and e["linked"] and e["id_media"] == w.chunk.meta["proxies"][0]["id_media"]
