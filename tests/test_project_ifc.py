"""One IFC 4.3 file for the whole project (``bim.project``): the skeleton (one project, one site, one origin, one map
conversion), placements relative to their containers, stable GlobalIds, the program's content around the plugins'
stages, the contribution hook (staged order, transactions undone on failure, one GlobalId = one element, hosts found by
id or by ``wall_for``), the report and the command line. Every file is validated with the EXPRESS rules."""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

pytest.importorskip("ifcopenshell")
import ifcopenshell  # noqa: E402
import ifcopenshell.util.element as ue  # noqa: E402

from pyarchinit_photogrammetry.bim import project as P  # noqa: E402

ORIGIN = (2480000.0, 4500000.0, 100.0)  # the synthetic trench's (Gauss-Boaga)
N1 = str(uuid.UUID("0b5e3c1a-6d1f-4c2b-8e5a-1f2d3c4b5a69"))
RECORDS = {"1": {"node_uuid": N1, "d_stratigrafica": "Riempimento", "periodo_iniziale": "1", "fase_iniziale": "2",
                 "rapporti": "[['Copre', '2', '1', 'Saggio'], ['Si appoggia a', '3', '1', 'Saggio']]"},
           "2": {"rapporti": "[['Coperto da', '1', '1', 'Saggio']]", "formazione": "Naturale"},
           "3": {"rapporti": "[['Gli si appoggia', '1', '1', 'Saggio']]"}}
# the wall stub of the synthetic trench: x 1.7-2.3, y 1.3-1.5 (local), 0.3 m high from the trench floor
WALL_X, WALL_Y, WALL_Z = (1.7, 2.3), (1.3, 1.5), (-0.35, -0.05)


def _world(x, y, z=0.0, dx=0.0):
    return np.array([ORIGIN[0] + x + dx, ORIGIN[1] + y, ORIGIN[2] + z], float)


def _chunk_with_trench(doc, label, crs="EPSG:3004", dx=0.0, units=True):
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon
    from pyarchinit_photogrammetry.io.mesh_ply import write_mesh_ply
    from pyarchinit_photogrammetry.testing.synthetic import make_scene

    v, f = make_scene(texel=0.02).surface(step=3)
    ch = doc.add_chunk(label)
    ch.crs = crs
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    ch._set_product("model", write_mesh_ply(ch.data_dir / "model.ply", v.astype(float), f.astype(np.int64)))
    t = np.eye(4)
    t[:3, 3] = (ORIGIN[0] + dx, ORIGIN[1], ORIGIN[2])
    ch.transform = t
    if units:
        def poly(x0, y0, x1, y1, us, area="1", tipo="US"):
            return UnitPolygon(box(ORIGIN[0] + dx + x0, ORIGIN[1] + y0, ORIGIN[0] + dx + x1, ORIGIN[1] + y1),
                               us=us, area=area, tipo=tipo).to_dict()

        ch.meta.setdefault("drawings", {})["units"] = [
            poly(1.0, 0.9, 1.6, 2.1, "1"), poly(2.4, 0.9, 3.0, 2.1, "2"),
            poly(WALL_X[0], WALL_Y[0], WALL_X[1], WALL_Y[1], "3", area="2", tipo="USM")]
        ch.meta["drawings"]["quote"] = [{"id": 5, "x": ORIGIN[0] + dx + 1.2, "y": ORIGIN[1] + 1.5, "quota_q": 99.65,
                                         "sito_q": "Saggio", "us_q": "1", "unita_misu_q": "m"}]
    return ch


@pytest.fixture
def project(tmp_path):
    """Two chunks of the trench in Gauss-Boaga (the second 10 m east) and a third in UTM 33N, units with and without
    a node_uuid, a spot height."""
    import pyarchinit_photogrammetry as ppg

    doc = ppg.Document()
    doc.save(tmp_path / "scavo.ppg")
    doc.meta["sito"] = "Saggio"
    _chunk_with_trench(doc, "Scavo A")
    _chunk_with_trench(doc, "Scavo B", dx=10.0, units=False)
    _chunk_with_trench(doc, "Altro", crs="EPSG:32633", units=False)
    doc.save()
    return doc


def _write(doc, path, contributors=(), **options):
    return P.write_project_ifc(doc, path, contributors=list(contributors), us_records=RECORDS, options=options)


def _ids(path):
    return {e.GlobalId for e in ifcopenshell.open(str(path)).by_type("IfcRoot")}


def test_skeleton_one_project_one_site_one_origin(project, tmp_path):
    from pyarchinit_photogrammetry.bim.ifc import read_ifc_elements

    r = _write(project, tmp_path / "p.ifc")
    assert r.ok, r.errors[:3]
    f = ifcopenshell.open(str(r.path))
    assert f.schema_identifier == "IFC4X3_ADD2" == r.schema
    assert len(f.by_type("IfcProject")) == len(f.by_type("IfcSite")) == len(f.by_type("IfcMapConversion")) == 1
    assert f.by_type("IfcProjectedCRS")[0].Name == "EPSG:3004"
    assert f.by_type("IfcSite")[0].Name == "Saggio"
    assert r.chunks == ["Scavo A", "Scavo B"]
    assert [x[0] for x in r.left_out] == ["Altro"] and any("Altro" in n for n in r.notes)
    assert "pyarchinit-photogrammetry" in f.header.file_name.originating_system
    assert not f.by_type("IfcPerson") and not f.by_type("IfcOwnerHistory")
    conv = f.by_type("IfcMapConversion")[0]
    assert (conv.Eastings, conv.Northings, conv.OrthogonalHeight) == (2480000.0, 4500000.0, 99.0)
    # the geometry in world coordinates within a millimetre
    els = {e["name"]: e for e in read_ifc_elements(r.path)}
    ch = project.chunks[0]
    model = ch.model
    model.apply_transform(ch.transform)
    got = els["Rilievo fotogrammetrico - Scavo A"]["vertices"]
    assert np.abs(got.min(0) - model.vertices.min(0)).max() < 1e-3
    assert np.abs(got.max(0) - model.vertices.max(0)).max() < 1e-3
    assert els["Rilievo fotogrammetrico - Scavo B"]["vertices"][:, 0].min() == pytest.approx(
        model.vertices[:, 0].min() + 10.0, abs=1e-3)
    (spot,) = f.by_type("IfcAnnotation")
    (rep,) = spot.Representation.Representations
    assert rep.ContextOfItems.ContextType == "Model"  # a 3D point, in a 3D context
    assert spot.PredefinedType == "SURVEY" and spot.ObjectType == "SpotHeight"
    import ifcopenshell.util.placement as up

    at = up.get_local_placement(spot.ObjectPlacement)[:3, 3] + [conv.Eastings, conv.Northings, conv.OrthogonalHeight]
    assert np.allclose(at, [ORIGIN[0] + 1.2, ORIGIN[1] + 1.5, 99.65], atol=1e-6)
    assert ue.get_psets(spot)["PyArchInit_Quota"]["US"] == "1"
    # the units: proxies-less chunk -> the model cut by the plan units, with their sets, zones, groups, relations
    us1 = els["US 1"]
    assert us1["global_id"] == ifcopenshell.guid.compress(uuid.UUID(N1).hex)
    assert us1["psets"]["PyArchInit_US"]["d_stratigrafica"] == "Riempimento"
    assert us1["psets"]["PyArchInit_Source"] == {"Chunk": "Scavo A", "ChunkKey": "0", "Writer": "program"}
    assert "Pset_PyArchInit_US" not in us1["psets"]
    zones = {z.Name: z for z in f.by_type("IfcSpatialZone")}
    assert set(zones) == {"Area 1", "Area 2"} and zones["Area 1"].ObjectType == "Area di scavo"
    assert {e.Name for r in zones["Area 1"].ReferencesElements for e in r.RelatedElements} == {"US 1", "US 2"}
    assert [g.Name for g in f.by_type("IfcGroup")] == ["Periodo 1 - Fase 2"]
    rels = {(x.RelatingElement.Name, x.Name, x.RelatedElement.Name) for x in f.by_type("IfcRelConnectsElements")}
    assert rels == {("US 1", "Copre", "US 2"), ("US 1", "Si appoggia a", "USM 3")}
    assert json.loads((tmp_path / "p.ifc.json").read_text())["chunks"] == ["Scavo A", "Scavo B"]
    for name in ("p.ifc", "p.ifc.json"):  # no folder of this computer
        text = (tmp_path / name).read_text(encoding="utf-8")
        assert tmp_path.name not in text and str(Path.home()) not in text, name


def _container_placement(e):
    for rel in getattr(e, "ContainedInStructure", None) or ():
        return rel.RelatingStructure.ObjectPlacement
    for rel in getattr(e, "Decomposes", None) or ():
        return rel.RelatingObject.ObjectPlacement
    for rel in getattr(e, "VoidsElements", None) or ():
        return rel.RelatingBuildingElement.ObjectPlacement
    for rel in getattr(e, "AdheresToElement", None) or ():
        return rel.RelatingElement.ObjectPlacement
    for rel in getattr(e, "ReferencedInStructures", None) or ():
        return rel.RelatingStructure.ObjectPlacement
    return None


def _check_relative(path):
    f = ifcopenshell.open(str(path))
    for e in f.by_type("IfcProduct"):
        if e.ObjectPlacement is None or e.is_a("IfcSite"):
            continue
        assert e.ObjectPlacement.PlacementRelTo == _container_placement(e), e


def test_placements_relative_and_ids_stable(project, tmp_path):
    a = _write(project, tmp_path / "a.ifc", contributors=_suite())
    b = _write(project, tmp_path / "b.ifc", contributors=_suite())
    assert a.ok and b.ok, (a.errors[:2], b.errors[:2])
    _check_relative(a.path)
    assert _ids(a.path) == _ids(b.path)  # an export made again replaces the previous one
    assert P.stable_global_id("x", 1) == P.stable_global_id("x", "1") != P.stable_global_id("x", 2)
    assert P.SUITE_NAMESPACE == uuid.UUID("6f1c2b0e-5a1d-4c8e-9b7a-3d2e1f0c9b8a")  # the plugins' ids stay


# ------------------------------------------------------------------------------------------------ fake plugins
def _wall_gid(ifc, chunk):
    return ifc.global_id(chunk.key, "muro", "M1")


def _box(lo, hi):
    import trimesh

    b = trimesh.creation.box(extents=np.subtract(hi, lo))
    b.apply_translation((np.asarray(lo) + np.asarray(hi)) / 2)
    return b


def walls(chunk, ifc, calls=None):
    """Stage elements: the surveyed wall of the trench, its USM as a part, registered as wall and unit."""
    if calls is not None:
        calls.append(("walls", chunk.label))
    if chunk.label != "Scavo A":
        return
    lo, hi = _world(WALL_X[0], WALL_Y[0], WALL_Z[0]), _world(WALL_X[1], WALL_Y[1], WALL_Z[1])
    wall = ifc.create("IfcWall", _wall_gid(ifc, chunk), "Muro M1", predefined_type="SOLIDWALL",
                      container=ifc.structure(), placement=ifc.placement(lo, container=ifc.structure()))
    ifc.add_mesh(wall, *_mesh(_box(lo, hi)), colour=(0.7, 0.6, 0.5))
    ifc.pset(wall, "PyArchInit_Masonry", {"Tecnica": "opera incerta"})
    ifc.register_wall(wall, {"origin": lo, "u": (1, 0, 0), "v": (0, 0, 1), "into": (0, 1, 0),
                             "thickness": WALL_Y[1] - WALL_Y[0],
                             "outline": box(0, 0, WALL_X[1] - WALL_X[0], WALL_Z[1] - WALL_Z[0])})
    gid = ifc.unit_global_id("USM", "3", "2") or ifc.global_id(chunk.key, "muro", "M1", "USM", "3")
    part = ifc.create("IfcBuildingElementPart", gid, "USM 3", predefined_type="USERDEFINED", object_type="USM",
                      container=wall, placement=ifc.placement(lo, container=wall))
    ifc.add_mesh(part, *_mesh(_box(lo, hi)))
    ifc.register_unit(part, "USM", "3", "2")


def _mesh(m):
    return np.asarray(m.vertices), np.asarray(m.faces)


def decay(chunk, ifc, calls=None):
    """Stage surfaces: a feature on the face of the wall, its host by id, else by wall_for, else a stand-in."""
    if calls is not None:
        calls.append(("decay", chunk.label))
    if chunk.label != "Scavo A":
        return
    face = _world(2.0, WALL_Y[0], -0.2)
    host = ifc.element(_wall_gid(ifc, chunk)) or ifc.wall_for(face, normal=(0, -1, 0))
    if host is None:
        lo, hi = _world(WALL_X[0], WALL_Y[0], WALL_Z[0]), _world(WALL_X[1], WALL_Y[1], WALL_Z[1])
        host = ifc.create("IfcWall", _wall_gid(ifc, chunk), "Muro M1 (sostitutivo)", predefined_type="SOLIDWALL",
                          container=ifc.structure(), stand_in="nessun muro rilevato",
                          placement=ifc.placement(lo, container=ifc.structure()))
        ifc.add_mesh(host, *_mesh(_box(lo, hi)))
        ifc.register_wall(host, {"origin": lo, "u": (1, 0, 0), "v": (0, 0, 1), "into": (0, 1, 0),
                                 "thickness": WALL_Y[1] - WALL_Y[0], "outline": None})
    feat = ifc.create("IfcSurfaceFeature", ifc.global_id(chunk.key, "degrado", 1), "Patina biologica",
                      predefined_type="USERDEFINED", object_type="Degrado", container=False,
                      placement=ifc.placement(face, container=host))
    ifc.add_mesh(feat, *_mesh(_box(face - [0.1, 0.002, 0.05], face + [0.1, 0.0, 0.05])))
    ifc.file.create_entity("IfcRelAdheresToElement", GlobalId=ifc.global_id(chunk.key, "degrado", 1, "adheres"),
                           RelatingElement=host, RelatedSurfaceFeatures=[feat])


def doors(chunk, ifc, calls=None):
    """Stage openings: a gap in the wall found by wall_for, voiding it."""
    if calls is not None:
        calls.append(("doors", chunk.label))
    if chunk.label != "Scavo A":
        return
    centre = _world(2.0, 1.4, -0.2)
    wall = ifc.wall_for(centre, normal=(0, 1, 0))
    assert wall is not None
    op = ifc.create("IfcOpeningElement", ifc.global_id(chunk.key, "apertura", 1), "Varco",
                    predefined_type="OPENING", container=False, placement=ifc.placement(centre, container=wall))
    ifc.add_mesh(op, *_mesh(_box(centre - [0.2, 0.15, 0.1], centre + [0.2, 0.15, 0.1])))
    ifc.file.create_entity("IfcRelVoidsElement", GlobalId=ifc.global_id(chunk.key, "apertura", 1, "voids"),
                           RelatingBuildingElement=wall, RelatedOpeningElement=op)


def _suite(calls=None, without=()):
    def bind(fn):
        return lambda chunk, ifc: fn(chunk, ifc, calls)

    # registered out of order: the host runs them by stage, then by name
    items = [P.Contribution("zz-doors", "openings", bind(doors), "0.3.0"),
             P.Contribution("decay", "surfaces", bind(decay), "0.2.0"),
             P.Contribution("masonry", "elements", bind(walls), "0.3.0")]
    return [c for c in items if c.owner not in without]


def test_stages_host_by_id_and_by_wall(project, tmp_path):
    calls = []
    r = _write(project, tmp_path / "p.ifc", contributors=_suite(calls))
    assert r.ok, r.errors[:3]
    assert [c[0] for c in calls] == ["walls", "walls", "decay", "decay", "doors", "doors"]
    f = ifcopenshell.open(str(r.path))
    (wall,) = f.by_type("IfcWall")
    assert wall.Name == "Muro M1" and "PyArchInit_StandIn" not in ue.get_psets(wall)
    assert ue.get_psets(wall)["PyArchInit_Source"]["Writer"] == "masonry 0.3.0"
    assert ue.get_container(wall).is_a("IfcBuilding") and ue.get_container(wall).Name == "Strutture"
    (building,) = f.by_type("IfcBuilding")
    assert ue.get_aggregate(building).is_a("IfcSite")
    (adh,) = f.by_type("IfcRelAdheresToElement")
    assert adh.RelatingElement == wall
    (void,) = f.by_type("IfcRelVoidsElement")
    assert void.RelatingBuildingElement == wall
    # the USM part replaces the program's surface of that unit; the relation points at the part
    assert not [e for e in f.by_type("IfcGeographicElement") if e.Name == "USM 3"]
    (part,) = f.by_type("IfcBuildingElementPart")
    rel = [x for x in f.by_type("IfcRelConnectsElements") if x.Name == "Si appoggia a"]
    assert len(rel) == 1 and rel[0].RelatedElement == part
    assert sorted(r.contributors) == ["decay", "masonry", "zz-doors"]
    # the GlobalIds the plugins set themselves are kept as they are
    key = project.chunks[0].key
    assert adh.GlobalId == P.stable_global_id(key, "degrado", 1, "adheres")
    assert void.GlobalId == P.stable_global_id(key, "apertura", 1, "voids")
    assert r.writers["masonry 0.3.0"] == 2 and r.stand_ins == []
    _check_relative(r.path)


def test_a_stand_in_when_no_wall_and_openings_host_on_it(project, tmp_path):
    r = _write(project, tmp_path / "p.ifc", contributors=_suite(without=("masonry",)))
    assert r.ok, r.errors[:3]
    f = ifcopenshell.open(str(r.path))
    (wall,) = f.by_type("IfcWall")
    stand_in = {k: v for k, v in ue.get_psets(wall)["PyArchInit_StandIn"].items() if k != "id"}
    assert stand_in == {"Reason": "nessun muro rilevato", "Writer": "decay 0.2.0"}
    assert [s["global_id"] for s in r.stand_ins] == [wall.GlobalId]
    assert f.by_type("IfcRelVoidsElement")[0].RelatingBuildingElement == wall
    assert [e for e in f.by_type("IfcGeographicElement") if e.Name == "USM 3"]  # nobody registered it


def test_a_provider_that_raises_is_undone_and_noted(project, tmp_path):
    def broken(chunk, ifc):
        if chunk.label != "Scavo A":
            return
        walls(chunk, ifc)  # writes a wall and registers the USM ...
        raise RuntimeError("half way")  # ... and fails

    r = _write(project, tmp_path / "p.ifc", contributors=[P.Contribution("broken", "elements", broken),
                                                         P.Contribution("decay", "surfaces", decay)])
    assert r.ok, r.errors[:3]
    assert r.failed == [("broken", "Scavo A")] and any("broken" in n for n in r.notes)
    assert "half way" not in json.dumps(r.as_dict())  # the error text goes to the log only
    f = ifcopenshell.open(str(r.path))
    walls_ = f.by_type("IfcWall")
    assert len(walls_) == 1 and "PyArchInit_StandIn" in ue.get_psets(walls_[0])  # decay found nothing to host on
    assert not f.by_type("IfcBuildingElementPart")
    assert [e for e in f.by_type("IfcGeographicElement") if e.Name == "USM 3"]  # the registration was put back
    assert "broken" not in r.contributors


def test_one_global_id_one_element(project, tmp_path):
    seen = []

    def again(chunk, ifc):
        if chunk.label != "Scavo A":
            return
        with pytest.raises(P.Taken):
            ifc.create("IfcWall", _wall_gid(ifc, chunk), "Un altro muro")
        seen.append(ifc.element(_wall_gid(ifc, chunk)).Name)
        with pytest.raises(ValueError):
            ifc.create("IfcWall", "not an id", "x")
        ifc.create("IfcWall", _wall_gid(ifc, chunk), "Di nuovo")  # not caught: the provider is left out

    r = _write(project, tmp_path / "p.ifc", contributors=[P.Contribution("masonry", "elements", walls),
                                                         P.Contribution("again", "surfaces", again)])
    assert r.ok and seen == ["Muro M1"] and r.failed == [("again", "Scavo A")]
    f = ifcopenshell.open(str(r.path))
    assert [w.Name for w in f.by_type("IfcWall")] == ["Muro M1"]
    ids = [e.GlobalId for e in f.by_type("IfcRoot")]
    assert len(ids) == len(set(ids))


def test_old_plugins_listed_and_options(project, tmp_path):
    info = lambda name, active=True, suffix=None: SimpleNamespace(  # noqa: E731
        name=name, active=active,
        context=SimpleNamespace(contributions=SimpleNamespace(exporters=[SimpleNamespace(suffix=suffix)]
                                                              if suffix else [])))
    plugins = [info("masonry"), info("architecture", active=False), info("terrio"), info("mine", suffix=".ifc"),
               info("decay")]
    r = P.write_project_ifc(project, tmp_path / "p.ifc", contributors=_suite(), plugins=plugins, us_records=RECORDS,
                            options={"no_plugins": ["zz-doors"], "survey": False, "spot_heights": False,
                                     "units": "none", "chunks": None})
    assert r.ok, r.errors[:3]
    assert r.silent == ["mine"]  # masonry and decay gave providers, architecture is off, terrio writes no IFC
    assert any("mine" in n and "aggiorna" in n for n in r.notes)
    lines = r.text().splitlines()
    assert len(lines) == len(set(lines)) and sum("mine" in x for x in lines) == 1  # each fact once
    f = ifcopenshell.open(str(r.path))
    assert not f.by_type("IfcGeographicElement") and not f.by_type("IfcAnnotation")
    assert not f.by_type("IfcOpeningElement")  # zz-doors left out on request
    r = P.write_project_ifc(project, tmp_path / "q.ifc", chunks=["Scavo B"], contributors=[],
                            options={"units": "none"})
    assert r.chunks == ["Scavo B"] and r.left_out == []
    with pytest.raises(ValueError):
        P.write_project_ifc(project, tmp_path / "x.ifc", options={"units": "boh"})


def test_local_chunks_one_or_same_frame(tmp_path):
    import pyarchinit_photogrammetry as ppg

    doc = ppg.Document()
    doc.save(tmp_path / "locale.ppg")
    from pyarchinit_photogrammetry.core import crs as crs_mod

    for label in ("L1", "L2"):
        _chunk_with_trench(doc, label, crs=crs_mod.LOCAL, units=False)
    r = P.write_project_ifc(doc, tmp_path / "a.ifc", contributors=[])
    assert r.ok and r.chunks == ["L1"] and [x[0] for x in r.left_out] == ["L2"]
    assert not ifcopenshell.open(str(r.path)).by_type("IfcMapConversion")
    r = P.write_project_ifc(doc, tmp_path / "b.ifc", contributors=[], options={"same_local_frame": True})
    assert r.ok and r.chunks == ["L1", "L2"]


def test_registered_providers_and_the_plugin_hook(tmp_path):
    from pyarchinit_photogrammetry.plugins.api import Context

    ctx = Context("decay", tmp_path)
    assert Context.ifc_hook == P.HOOK == 1
    ctx.add_ifc_contributions(lambda chunk, ifc: None, stage="surfaces")
    ctx.add_ifc_contributions(lambda chunk, ifc: None)
    assert [(c.owner, c.stage) for c in P.contributions() if c.owner == "decay"] == [("decay", "elements"),
                                                                                     ("decay", "surfaces")]
    with pytest.raises(ValueError):
        ctx.add_ifc_contributions(lambda chunk, ifc: None, stage="roofs")
    ctx.release()
    assert not [c for c in P.contributions() if c.owner == "decay"]


def test_wrappers_are_4x3_valid_and_share_ids(project, tmp_path):
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon
    from pyarchinit_photogrammetry.bim.ifc import export_chunk_ifc

    ch = project.chunks[0]
    units = [UnitPolygon.from_dict(d) for d in ch.meta["drawings"]["units"]]
    one = export_chunk_ifc(ch, tmp_path / "c.ifc", units=units, us_records=RECORDS, site="Saggio")
    f = ifcopenshell.open(str(one))
    assert f.schema_identifier == "IFC4X3_ADD2" and P.validate(f) == []
    whole = _write(project, tmp_path / "p.ifc")
    names = lambda path: {e.Name: e.GlobalId for e in ifcopenshell.open(str(path)).by_type("IfcElement")}  # noqa
    a, b = names(one), names(whole.path)
    assert a["US 1"] == b["US 1"] and a["US 2"] == b["US 2"]
    assert a[f"Rilievo fotogrammetrico - {ch.label}"] == b[f"Rilievo fotogrammetrico - {ch.label}"]


def test_cli_ifc_project(project, tmp_path, monkeypatch):
    from typer.testing import CliRunner

    monkeypatch.setenv("PYARCHINIT_HOME", str(tmp_path / "nessun_pyarchinit"))  # no database: no forms

    from pyarchinit_photogrammetry.cli import app

    out = tmp_path / "cli.ifc"
    r = CliRunner().invoke(app, ["ifc-project", str(project.path), "--out", str(out), "--chunk", "Scavo A",
                                 "--units", "surfaces", "--no-survey"])
    assert r.exit_code == 0, r.output
    f = ifcopenshell.open(str(out))
    assert f.schema_identifier == "IFC4X3_ADD2"
    assert {e.Name for e in f.by_type("IfcGeographicElement")} == {"US 1", "US 2", "USM 3"}
    assert json.loads((tmp_path / "cli.ifc.json").read_text())["chunks"] == ["Scavo A"]
    assert "Scavo A" in r.output


def test_a_plugins_own_file_through_the_host(project, tmp_path):
    """A plugin's standalone IFC: only its provider, the origin from its extent, the ids of the project file."""
    ch = project.chunks[0]
    lo = _world(WALL_X[0], WALL_Y[0], WALL_Z[0])
    own = P.write_contributions_ifc(ch, tmp_path / "muro.ifc", [("masonry", "elements", walls)], extent=[lo])
    assert own.ok, own.errors[:3]
    f = ifcopenshell.open(str(own.path))
    assert f.schema_identifier == "IFC4X3_ADD2" and not f.by_type("IfcGeographicElement")
    conv = f.by_type("IfcMapConversion")[0]
    assert (conv.Eastings, conv.Northings, conv.OrthogonalHeight) == tuple(np.floor(lo))
    whole = _write(project, tmp_path / "p.ifc", contributors=_suite())
    assert {w.GlobalId for w in f.by_type("IfcWall")} == {
        w.GlobalId for w in ifcopenshell.open(str(whole.path)).by_type("IfcWall")}


def test_assistant_exports_the_project_ifc(project, tmp_path, monkeypatch):
    from pyarchinit_photogrammetry.assistant import actions

    monkeypatch.setenv("PYARCHINIT_HOME", str(tmp_path / "nessun_pyarchinit"))

    got = actions.export(project.chunks[1], None, "ifc_project", "ifc", path=tmp_path / "a.ifc")
    assert got["file"] == "a.ifc" and got["bytes"] > 0
    assert ifcopenshell.open(str(tmp_path / "a.ifc")).schema_identifier == "IFC4X3_ADD2"


def test_window_exports_the_project_ifc(trench, monkeypatch, tmp_path):
    """*File > Esporta > IFC del progetto (IFC 4.3)*: the dialog, the export in the worker, the report shown."""
    from conftest import TRENCH_ORIGIN

    from pyarchinit_photogrammetry.io.mesh_ply import write_mesh_ply

    monkeypatch.setenv("PYARCHINIT_HOME", str(tmp_path / "nessun_pyarchinit"))  # never the user's database
    w, app, mw = trench
    w.doc.meta["sito"] = "Saggio"  # a site, but no PyArchInit connected: the window opens no database by itself
    w.pa = None
    ch = w.chunk
    x0, y0 = TRENCH_ORIGIN
    v = np.array([[x0, y0, 100.0], [x0 + 6, y0, 100.06], [x0 + 6, y0 + 6, 99.94], [x0, y0 + 6, 99.88]])
    ch._set_product("model", write_mesh_ply(ch.data_dir / "model.ply", v, np.array([[0, 1, 2], [0, 2, 3]]),
                                            double=True))
    out = tmp_path / "progetto.ifc"
    asked, said, called = [], [], []
    entry = P.register(lambda chunk, ifc: called.append(chunk.label), owner="masonry", stage="elements")
    try:
        def ask(_parent, title, fields, intro=""):
            asked.append({f.name: f.default for f in fields})
            return {**asked[-1], "path": str(out), "plugins": []}

        monkeypatch.setattr(mw.ParamDialog, "ask", ask)
        monkeypatch.setattr(w, "_info", lambda title, text, *a, **k: said.append(text))
        w.export_project_ifc()
        w.runner.wait()
        app.processEvents()
    finally:
        P.unregister(entry)
    assert asked and asked[0]["chunks"] == ["Saggio 1"] and asked[0]["plugins"] == ["masonry"]
    assert asked[0]["faces"] == P.SURVEY_FACES
    f = ifcopenshell.open(str(out))
    assert f.schema_identifier == "IFC4X3_ADD2" and P.validate(f) == []
    assert called == []  # unticked in the dialog
    assert said and str(out) in said[-1] and (tmp_path / "progetto.ifc.json").exists()
    assert "PyArchInit" in said[-1]  # the forms were not read: said in the report
    assert "IFC del progetto (IFC 4.3)..." in [a.text() for a in w.export_menu.actions()]


# ------------------------------------------------------------------------------------------------ review fixes
def test_ids_a_provider_sets_are_kept_and_never_twice(project, tmp_path):
    import ifcopenshell.api.root

    kept = []

    def own(chunk, ifc):
        if chunk.label != "Scavo A":
            return
        e = ifcopenshell.api.root.create_entity(ifc.file, ifc_class="IfcBuildingElementProxy", name="Mio")
        ifc.fix(e, ifc.global_id("mio", 1))
        ifc.file.create_entity("IfcRelContainedInSpatialStructure", GlobalId=ifc.global_id("mio", "dentro"),
                               RelatedElements=[e], RelatingStructure=ifc.site)
        with pytest.raises(P.Taken):
            ifc.fix(e, ifc.site.GlobalId)
        kept.append(e.GlobalId)

    def twice(chunk, ifc):
        if chunk.label != "Scavo A":
            return
        e = ifc.element(ifc.global_id("mio", 1))
        ifc.file.create_entity("IfcRelAssignsToGroup", GlobalId=e.GlobalId, RelatedObjects=[e],
                               RelatingGroup=ifc.file.create_entity("IfcGroup", GlobalId=ifc.global_id("g"),
                                                                    Name="g"))

    r = _write(project, tmp_path / "p.ifc", units="none", survey=False, spot_heights=False,
               contributors=[P.Contribution("a-own", "elements", own), P.Contribution("b-twice", "surfaces", twice)])
    assert r.ok, r.errors[:3]
    f = ifcopenshell.open(str(r.path))
    assert f.by_guid(P.stable_global_id("mio", 1)).Name == "Mio"
    assert f.by_guid(P.stable_global_id("mio", "dentro")).is_a("IfcRelContainedInSpatialStructure")
    assert r.failed == [("b-twice", "Scavo A")]  # its GlobalId was taken: nothing of it stays
    assert not f.by_type("IfcGroup") and not f.by_type("IfcRelAssignsToGroup")


def test_a_failing_provider_with_a_mesh_leaves_nothing(tmp_path):
    def broken(chunk, ifc):
        e = ifc.create("IfcWall", ifc.global_id("w"), "Muro")
        ifc.add_mesh(e, np.random.default_rng(0).random((300, 3)) + ORIGIN, np.arange(297).reshape(-1, 3),
                     colour=(0.5, 0.5, 0.5))
        ifc.pset(e, "PyArchInit_Masonry", {"x": 1})
        raise RuntimeError("no")

    ifc = P.ProjectIfc("p", "EPSG:3004", origin=ORIGIN)
    counts = {t: len(ifc.file.by_type(t)) for t in ("IfcRoot", "IfcRepresentationItem", "IfcRepresentation",
                                                    "IfcPropertySet", "IfcStyledItem")}
    n = len(list(ifc.file))
    assert not ifc.run(P.Contribution("broken", "elements", broken), P._Label("c"))
    assert {t: len(ifc.file.by_type(t)) for t in counts} == counts
    assert len(list(ifc.file)) == n
    assert not ifc.file.history and not ifc.file.future and ifc.file.transaction is None
    assert not ifc._derived - {e.id() for e in ifc.file}  # the host's registries put back too


def test_local_files_overlay_and_an_origin_without_extent(tmp_path):
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.bim.ifc import read_ifc_elements
    from pyarchinit_photogrammetry.core import crs as crs_mod

    doc = ppg.Document()
    doc.save(tmp_path / "locale.ppg")
    ch = _chunk_with_trench(doc, "Scavo A", crs=crs_mod.LOCAL, units=False)  # where the fake wall goes
    whole = P.write_project_ifc(doc, tmp_path / "p.ifc", contributors=[("masonry", "elements", walls)],
                                options={"units": "none", "survey": False})
    own = P.write_contributions_ifc(ch, tmp_path / "own.ifc", [("masonry", "elements", walls)])
    assert whole.ok and own.ok, (whole.errors[:2], own.errors[:2])
    a = {e["name"]: e["vertices"] for e in read_ifc_elements(whole.path)}["Muro M1"]
    b = {e["name"]: e["vertices"] for e in read_ifc_elements(own.path)}["Muro M1"]
    assert np.allclose(a, b, atol=1e-6) and np.allclose(a.min(0), _world(WALL_X[0], WALL_Y[0], WALL_Z[0]))
    f = ifcopenshell.open(str(own.path))
    assert not f.by_type("IfcMapConversion")
    site_at = f.by_type("IfcSite")[0].ObjectPlacement.RelativePlacement.Location.Coordinates
    assert site_at[0] == np.floor(ORIGIN[0])  # the offset of the frame on the site, not in every coordinate
    pts = np.array(f.by_type("IfcCartesianPointList3D")[0].CoordList)
    assert np.abs(pts).max() < 100
    # georeferenced, no extent, no DEM: the origin from the model
    import pyarchinit_photogrammetry as ppg2

    doc2 = ppg2.Document()
    doc2.save(tmp_path / "geo.ppg")
    ch2 = _chunk_with_trench(doc2, "Scavo A", units=False)
    r = P.write_contributions_ifc(ch2, tmp_path / "geo.ifc", [("masonry", "elements", walls)])
    conv = ifcopenshell.open(str(r.path)).by_type("IfcMapConversion")[0]
    assert (conv.Eastings, conv.Northings) == (ORIGIN[0], ORIGIN[1])


def test_the_system_of_most_chunks_and_no_degrees(tmp_path):
    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.core import crs as crs_mod

    doc = ppg.Document()
    doc.save(tmp_path / "misto.ppg")
    for label, crs in (("Locale", crs_mod.LOCAL), ("GB", "EPSG:3004"), ("U1", "EPSG:32633"), ("U2", "EPSG:32633"),
                       ("Gradi", "EPSG:4326")):
        _chunk_with_trench(doc, label, crs=crs, units=False)
    kept, out = P.choose_chunks(doc)
    assert [c.label for c in kept] == ["U1", "U2"]
    why = dict(out)
    assert set(why) == {"Locale", "GB", "Gradi"} and "geografico" in why["Gradi"] and "locale" in why["Locale"]
    kept, _ = P.choose_chunks(doc, chunks=["Locale", "GB"])  # a LOCAL first chunk does not drop a georeferenced one
    assert [c.label for c in kept] == ["GB"]


def test_forms_by_area_number_and_type():
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    recs = P.Records([{"area": "1", "us": "1", "unita_tipo": "US", "node_uuid": a},
                      {"area": "2", "us": "1", "unita_tipo": "US", "node_uuid": b},
                      {"area": "2", "us": "5", "unita_tipo": "USM", "node_uuid": "c"}])
    assert recs.get("1", "1", "US")["node_uuid"] == a and recs.get("1", "2")["node_uuid"] == b
    assert recs.get("1") == {}  # the same number in two areas, no area given: not guessed
    assert recs.get("5", "2", "USM")["node_uuid"] == "c"
    assert recs.get("5", "1")["node_uuid"] == "c"  # US 5 is once in the site: found whatever the area says
    old = P.Records({"7": {"node_uuid": a}})  # PyArchInit.us_records: by number, no area
    assert old.get("7", "3")["node_uuid"] == a
    # numbers as written: spaces and leading zeros; a number unique in the site found whatever the area says
    loose = P.Records([{"area": " 1", "us": "012", "node_uuid": a}, {"area": "2", "us": "7", "node_uuid": b}])
    assert loose.get("12", "01")["node_uuid"] == a and loose.get(" 12 ")["node_uuid"] == a
    assert loose.get("7", "9")["node_uuid"] == b  # area 9 has no US 7, the site has one: 2.1 took it
    assert P.Records({("7",): {"node_uuid": a}}).get("7", "2")["node_uuid"] == a  # a key of the number alone
    assert P.Records({("3", "7"): {"node_uuid": b}}).get("7", "3")["node_uuid"] == b


def test_the_same_unit_ids_from_window_command_line_and_assistant(pa_db, project, tmp_path):
    from typer.testing import CliRunner

    from pyarchinit_photogrammetry.assistant import actions
    from pyarchinit_photogrammetry.cli import app

    records = P.load_us_records(project)  # the project's site, Saggio, from PyArchInit's config
    assert records and {r["us"] for r in records} >= {"1", "2"}
    direct = P.write_project_ifc(project, tmp_path / "d.ifc", contributors=[], us_records=records,
                                 options={"units": "surfaces"})
    r = CliRunner().invoke(app, ["ifc-project", str(project.path), "--out", str(tmp_path / "c.ifc")])
    assert r.exit_code == 0, r.output
    actions.export(project.chunks[0], None, "ifc_project", "ifc", path=tmp_path / "a.ifc")

    def units(path):
        return {e.Name: e.GlobalId for e in ifcopenshell.open(str(path)).by_type("IfcGeographicElement")
                if e.ObjectType in ("US", "USM")}

    assert units(direct.path) == units(tmp_path / "c.ifc") == units(tmp_path / "a.ifc") and units(direct.path)


def _plain_api(chunk, ifc):
    """A provider written with IfcOpenShell's own API, as plugins of 2.1 did: random ids everywhere but one."""
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.pset
    import ifcopenshell.api.root
    import ifcopenshell.api.spatial

    if chunk.label != "Scavo A":
        return
    f = ifc.file
    wall = ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall", name="Muro API")
    ifcopenshell.api.spatial.assign_container(f, products=[wall], relating_structure=ifc.site)
    wall.ObjectPlacement = ifc.placement(_world(1.0, 1.0), x_axis=(0, 1, 0))  # an x axis alone: z is up
    part = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingElementPart", name="Parte",
                                               predefined_type="USERDEFINED")
    part.ObjectType = "USM"
    part.ObjectPlacement = ifc.placement(_world(1.0, 1.0), container=wall)
    ifcopenshell.api.aggregate.assign_object(f, products=[part], relating_object=wall)
    pset = ifcopenshell.api.pset.add_pset(f, product=wall, name="PyArchInit_Masonry")
    ifcopenshell.api.pset.edit_pset(f, pset=pset, properties={"Tecnica": "a secco"})
    proxy = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingElementProxy", name="Fissato")
    proxy.GlobalId = ifc.global_id("fissato")  # an id set by the plugin: kept
    ifcopenshell.api.spatial.assign_container(f, products=[proxy], relating_structure=ifc.site)


def test_plain_api_content_gets_stable_ids(project, tmp_path):
    runs = []
    for name in ("a.ifc", "b.ifc"):
        r = _write(project, tmp_path / name, contributors=[("masonry", "elements", _plain_api)], units="none",
                   survey=False, spot_heights=False)
        assert r.ok, r.errors[:3]
        f = ifcopenshell.open(str(r.path))
        runs.append({(e.is_a(), getattr(e, "Name", None)): e.GlobalId for e in f.by_type("IfcRoot")})
        wall = [e for e in f.by_type("IfcWall")][0]
        z = wall.ObjectPlacement.RelativePlacement.Axis
        assert z is not None and tuple(z.DirectionRatios) == (0.0, 0.0, 1.0)
    assert runs[0] == runs[1]  # an export made again replaces, never adds
    a = runs[0]
    assert a[("IfcBuildingElementProxy", "Fissato")] == P.stable_global_id("fissato")
    assert {("IfcWall", "Muro API"), ("IfcBuildingElementPart", "Parte"), ("IfcPropertySet", "PyArchInit_Masonry"),
            ("IfcRelAggregates", None)} <= set(a)


def test_a_provider_may_not_change_an_id_already_written(project, tmp_path):
    def rename(chunk, ifc):
        if chunk.label == "Scavo A":
            ifc.site.GlobalId = ifc.global_id("altro sito")

    r = _write(project, tmp_path / "p.ifc", contributors=[("x", "elements", rename)], units="none", survey=False)
    assert r.ok and r.failed == [("x", "Scavo A")]
    assert ifcopenshell.open(str(r.path)).by_type("IfcSite")[0].GlobalId == P.stable_global_id("site", "Saggio")


# ------------------------------------------------------------------------------------------------ wall_for on real walls
def _host_with_walls(*slabs):
    ifc = P.ProjectIfc("p", "EPSG:3004", origin=ORIGIN)
    out = []
    for i, (slab, stand_in) in enumerate(slabs):
        e = ifc.create("IfcWall", ifc.global_id("muro", i), f"Muro {i}", stand_in=stand_in)
        ifc.register_wall(e, slab, stand_in=bool(stand_in))
        out.append(e)
    return ifc, out


def _slab(y0, thickness, outline=None, depth=None):
    s = {"origin": _world(0.0, y0, 0.0), "u": (1, 0, 0), "v": (0, 0, 1), "into": (0, 1, 0), "thickness": thickness,
         "outline": outline if outline is not None else box(0, 0, 4, 2.5)}
    if depth is not None:
        s["depth"] = depth
    return s


def test_wall_for_a_door_notched_in_the_outline():
    """A door reaching the ground is a notch of the drawn outline, not a hole: its centre lies outside the outline
    (0.45 m and more from it), inside its convex hull."""
    from shapely.geometry import Point, Polygon

    notched = Polygon([(0, 0), (1.55, 0), (1.55, 2.1), (2.45, 2.1), (2.45, 0), (4, 0), (4, 2.5), (0, 2.5)])
    assert notched.distance(Point(2.0, 1.05)) >= 0.45
    ifc, (wall,) = _host_with_walls((_slab(0.0, 0.5, notched), False))
    assert ifc.wall_for(_world(2.0, 0.25, 1.05), normal=(0, 1, 0)) == wall
    assert ifc.wall_for(_world(5.0, 0.25, 1.0), normal=(0, 1, 0)) is None  # beyond the wall's end


def test_wall_for_a_one_sided_wall_thinner_than_it_is():
    """A wall surveyed on one face with a thickness given smaller than the real one: an opening at mid-depth of the
    real wall still finds it; with the real depth known, deeper too."""
    ifc, (wall,) = _host_with_walls((_slab(0.0, 0.2), False))
    assert ifc.wall_for(_world(2.0, 0.4, 1.0), normal=(0, 1, 0)) == wall  # 0.4 m into a wall said to be 0.2
    ifc, (wall,) = _host_with_walls((_slab(0.0, 0.2, depth=1.2), False))
    assert ifc.wall_for(_world(2.0, 0.6, 1.0), normal=(0, 1, 0)) == wall
    assert ifc.wall_for(_world(2.0, 0.4, 1.0), normal=(1, 0, 0)) is None  # an axis along the wall: not across it


def test_a_wall_of_several_facets():
    """A faceted band (a cylinder, a traced path): register_wall called again for the same wall adds a slab, and
    wall_for searches all of them."""
    ifc = P.ProjectIfc("p", "EPSG:3004", origin=ORIGIN)
    wall = ifc.create("IfcWall", ifc.global_id("torre"), "Torre")
    facets = []
    for k, ang in enumerate((0.0, 45.0, 90.0)):  # three faces of an octagon of radius 3 m around the origin
        a = np.radians(ang)
        out = np.array([np.cos(a), np.sin(a), 0.0])  # the outward normal of the facet
        u = np.array([-np.sin(a), np.cos(a), 0.0])
        centre = np.asarray(ORIGIN) + 3.0 * out
        facets.append(centre)
        ifc.register_wall(wall, {"origin": centre - 1.2 * u, "u": u, "v": (0, 0, 1), "into": -out,
                                 "thickness": 0.4, "outline": box(0, 0, 2.4, 3.0)})
    assert len(ifc.slabs(wall)) == 3 and ifc.slab(wall) is ifc.slabs(wall)[0]
    for k, centre in enumerate(facets):
        a = np.radians(45.0 * k)
        out = np.array([np.cos(a), np.sin(a), 0.0])
        assert ifc.wall_for(centre - 0.2 * out + [0, 0, 1.5], normal=out) == wall
    assert ifc.wall_for(np.asarray(ORIGIN) + [0, 0, 1.5]) is None  # the inside of the tower
    other = ifc.create("IfcWall", ifc.global_id("altro"), "Altro")
    ifc.register_wall(other, _slab(10.0, 0.3))
    assert len(ifc.slabs(other)) == 1 and ifc.slabs(ifc.global_id("nessuno")) == []


def test_wall_for_two_parallel_walls_a_metre_apart():
    ifc, (a, b) = _host_with_walls((_slab(0.0, 0.3), False), (_slab(1.3, 0.3), False))
    assert ifc.wall_for(_world(2.0, 0.15, 1.0), normal=(0, 1, 0)) == a
    assert ifc.wall_for(_world(2.0, 1.45, 1.0), normal=(0, 1, 0)) == b
    assert ifc.wall_for(_world(2.0, 1.32, 1.0)) == b  # near B's face
    assert ifc.wall_for(_world(2.0, 0.32, 1.0)) == a  # near A's back
    assert ifc.wall_for(_world(2.0, 0.8, 1.0)) is None  # the middle of the gap: neither
    # a surveyed wall before a stand-in at the same place
    ifc, (s, w) = _host_with_walls((_slab(0.0, 0.3), "sostitutivo"), (_slab(0.0, 0.3), False))
    assert ifc.wall_for(_world(2.0, 0.15, 1.0)) == w
