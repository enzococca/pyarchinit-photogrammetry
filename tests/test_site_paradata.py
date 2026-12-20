"""The paradata of the published web site: the Extended Matrix rules (:mod:`pyarchinit_photogrammetry.io.site_paradata`)."""
from __future__ import annotations

import pytest

# ``allowed_connections`` of the seven edges PyArchInit types, transcribed from s3Dgraphy_connections_datamodel.json
# of the s3dgraphy==1.6.0.dev197 wheel (connections model version 1.6.72), in PyArchInit's priority order.
ALLOWED = {
    "extracted_from": (
        frozenset({"ExtractorNode", "TranslationNode"}),
        frozenset({"DocumentNode", "AnnotationRegionNode", "StratigraphicNode", "PropertyNode",
                   "LandscapeUnitNode"})),
    "combines": (frozenset({"CombinerNode"}), frozenset({"ExtractorNode"})),
    "has_data_provenance": (frozenset({"PropertyNode"}), frozenset({"ExtractorNode", "CombinerNode"})),
    "has_property": (
        frozenset({"StratigraphicNode", "DocumentNode", "RepresentationModelDocNode", "EpochNode", "GraphNode",
                   "AuthorNode", "LocationNodeGroup", "LandscapeUnitNode", "FunctionalUnitNodeGroup",
                   "ActivityNodeGroup", "TimeBranchNodeGroup", "HeritageValuationNode",
                   "HeritageDeclarationEventNode", "SampleNode"}),
        frozenset({"PropertyNode"})),
    "has_documentation": (
        frozenset({"StratigraphicNode", "SpecialFindUnit", "VirtualStratigraphicUnit", "PropertyNode",
                   "SampleNode"}),
        frozenset({"DocumentNode"})),
    "has_visual_reference": (frozenset({"PropertyNode"}), frozenset({"ResourceNode", "AnnotationRegionNode"})),
    "is_part_of": (
        frozenset({"SpecialFindUnit", "VirtualSpecialFindUnit", "SeriesOfVirtualSpecialFindUnit",
                   "ReusedSpecialFind", "StratigraphicUnit", "DocumentaryStratigraphicUnit",
                   "VirtualStratigraphicUnit", "FunctionalUnitNodeGroup"}),
        frozenset({"StratigraphicUnit", "DocumentaryStratigraphicUnit", "VirtualSpecialFindUnit",
                   "SeriesOfVirtualSpecialFindUnit"})),
}


def test_edge_types_as_the_data_model():
    from pyarchinit_photogrammetry.io.site_paradata import edge_type as t
    assert t("Extractor", "DOC") == "extracted_from" and t("COMBINAR", "Extractor") == "combines"
    assert t("Extractor", "US") == "extracted_from"                  # 1.6.72: an extractor reads a unit too
    assert t("property", "Combinar") == "has_data_provenance" and t("property", "Extractor") == "has_data_provenance"
    assert t("USVs", "property") == "has_property" and t("DOC", "property") == "has_property"
    assert t("US", "DOC") == "has_documentation" and t("USVA", "DOC") == "has_documentation"
    assert t("property", "DOC") == "has_documentation"               # 1.6.72: PropertyNode documents itself
    assert t("VSF", "US") == "is_part_of" and t("US", "USM") == "is_part_of"   # unit-unit: typed, never walked
    assert t("DOC", "Extractor") == "generic_connection"            # allowed only the other way round
    assert t("Extractor", "property") == "generic_connection"       # needs the graph in s3dgraphy: never named here
    assert t("Combinar", "US") == "generic_connection" and t("Combinar", "DOC") == "generic_connection"


def test_rules_against_a_copy_of_the_data_model():
    from pyarchinit_photogrammetry.io.site_paradata import DATA_MODEL, EDGE_RULES
    assert DATA_MODEL == "1.6.72"
    assert [r[0] for r in EDGE_RULES] == list(ALLOWED)
    assert {r[0]: (r[1], r[2]) for r in EDGE_RULES} == ALLOWED


def test_kinds_and_legacy_codes():
    from pyarchinit_photogrammetry.archaeo.proxies import is_virtual
    from pyarchinit_photogrammetry.io.site_paradata import node_kind
    assert [node_kind(x) for x in ("DOC", "doc", "EXTRACTOR", "Combiner", "Property", "USVB", "VSF", "serUSVs",
                                   "USM")] == \
        ["document", "document", "extractor", "combiner", "property", "hypothesis", "hypothesis", "hypothesis",
         "unit"]
    assert not is_virtual({"unita_tipo": "USVA"})                      # the old reader unchanged


def test_canonical_types_and_classes():
    from pyarchinit_photogrammetry.io.site_paradata import canonical_type, em_classes
    assert [canonical_type(x) for x in (" doc ", "EXTRACTOR", "combiner", "PROPERTY", "USVA", "USVc", "US ")] == \
        ["DOC", "Extractor", "Combinar", "property", "USVs", "USVn", "US"]
    assert em_classes("Combiner") == em_classes("combinar") >= {"CombinerNode"}
    assert em_classes("USVB") == frozenset({"NonStructuralVirtualStratigraphicUnit", "StratigraphicNode", "Node"})
    assert em_classes("CON") == em_classes(None) == frozenset({"StratigraphicUnit", "StratigraphicNode", "Node"})


# --- the paradata graph of a chunk ---

SITE = "Sito di prova"


def _row(us, tipo, links=(), area="1", **extra):
    """A row of ``us_table``: ``links`` are ``(kind, code)`` or ``(kind, code, area)`` entries of ``rapporti``."""
    entries = [[k, c, (a[0] if a else "1"), SITE] for k, c, *a in links]
    return {"sito": SITE, "area": area, "us": us, "unita_tipo": tipo, "rapporti": repr(entries), **extra}


def _graph_rows() -> list[dict]:
    """USVs 101 -> prop1 -> C.1 -> E.1/E.2 -> D.1/D.2; US 12 -> D.3; D.9 alone; D.7 twice; D.4 -> D.5 alone."""
    rows = [
        _row("101", "USVs", [(">>", "prop1"), ("Si appoggia a", "12"), (">>", "D.7")], d_stratigrafica="Muro"),
        _row("12", "US", [(">>", "D.3")], d_stratigrafica="Strato"),
        _row("prop1", "property", [(">>", "C.1")]),
        _row("C.1", "COMBINER", [(">>", "E.1"), (">>", "E.2")]),
        _row("E.1", "Extractor", [(">>", "D.1")]),
        _row("E.2", "extractor", [(">>", "D.2")]),
        _row("D.1", "DOC", d_stratigrafica="Pianta di scavo"),
        _row("D.2", "DOC"), _row("D.3", "DOC"), _row("D.9", "DOC"),
        _row("D.7", "DOC"), _row("D.7", "DOC"),
        _row("D.4", "DOC", [(">>", "D.5")]), _row("D.5", "DOC"),
    ]
    for n, r in enumerate(rows, 1):
        r["id_us"] = 900 + n
    return rows


def _scrub():
    from pathlib import Path

    from pyarchinit_photogrammetry.io.site import _scrub
    roots = [str(Path.home())]
    return lambda text: _scrub(text, roots)


def _paradata(rows, units=(("12", "US"), ("101", "USVs")), **kw):
    """The paradata of a chunk whose unit polygons are ``units`` (number, type), matched to ``rows``."""
    from shapely.geometry import box

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon
    from pyarchinit_photogrammetry.io import site_paradata as P
    from pyarchinit_photogrammetry.io import site_records as R

    ch = ppg.Document().add_chunk("Saggio")
    ch.meta["drawings"] = {"units": [UnitPolygon(box(3 * i, 0, 3 * i + 2, 2), us=us, area="1", tipo=tipo,
                                                 sito=SITE).to_dict() for i, (us, tipo) in enumerate(units)]}
    scrub = kw.pop("scrub", _scrub())
    people = kw.pop("people", False)
    records = R.chunk_records(ch, rows, SITE, scrub=scrub, people=people)
    graph = P.chunk_paradata(records, rows, frame="local", dz=0.0, fixed=False, usm_heights="none", people=people,
                             scrub=scrub, **kw)
    return records, graph


def _by_label(graph) -> dict:
    return {n["label"]: k for k, n in graph.nodes.items()}


def test_chain_typed_and_kept():
    records, g = _paradata(_graph_rows())
    k = _by_label(g)
    assert sorted(g.edges) == sorted([
        [k["USVs 101"], k["property prop1"], "has_property"],
        [k["property prop1"], k["Combinar C.1"], "has_data_provenance"],
        [k["Combinar C.1"], k["Extractor E.1"], "combines"],
        [k["Combinar C.1"], k["Extractor E.2"], "combines"],
        [k["Extractor E.1"], k["DOC D.1"], "extracted_from"],
        [k["Extractor E.2"], k["DOC D.2"], "extracted_from"],
        [k["US 12"], k["DOC D.3"], "has_documentation"]])
    assert k["USVs 101"] == "u2" and k["US 12"] == "u1"
    assert g.rests_on[k["DOC D.1"]] == g.rests_on[k["DOC D.2"]] == ["u2"]
    assert g.rests_on[k["DOC D.3"]] == []
    assert set(g.rests_on) == {k["DOC D.1"], k["DOC D.2"], k["DOC D.3"]}
    for gone in ("DOC D.9", "DOC D.7", "DOC D.4", "DOC D.5"):
        assert gone not in k
    assert {n["label"] for n in g.nodes.values()} == {
        "USVs 101", "US 12", "property prop1", "Combinar C.1", "Extractor E.1", "Extractor E.2", "DOC D.1",
        "DOC D.2", "DOC D.3"}
    units = {key for key, n in g.nodes.items() if n["kind"] in ("unit", "hypothesis")}
    assert units == set(records.records) == {"u1", "u2"}
    paradata = sorted((key for key in g.nodes if key.startswith("p")), key=lambda s: int(s[1:]))
    assert paradata == [f"p{n}" for n in range(1, 8)]
    # documents first, then extractors, combiners, properties, each in the natural order of the code
    assert [g.nodes[key]["label"] for key in paradata] == [
        "DOC D.1", "DOC D.2", "DOC D.3", "Extractor E.1", "Extractor E.2", "Combinar C.1", "property prop1"]
    assert set(g.records) == set(paradata)
    assert g.records[k["DOC D.1"]]["title"] == "DOC D.1 - Pianta di scavo"
    assert g.records[k["DOC D.2"]]["title"] == "DOC D.2" and g.records[k["DOC D.2"]]["relations"] == []
    assert all(n["record"] == key and n["media"] == [] for key, n in g.nodes.items())
    assert g.nodes[k["USVs 101"]]["kind"] == "hypothesis" and g.nodes[k["US 12"]]["kind"] == "unit"
    assert g.nodes[k["Combinar C.1"]]["kind"] == "combiner"
    assert g.media_of[k["DOC D.1"]] == 907 and g.media_of["u2"] == 901 and g.media_of["u1"] == 902
    reasons = [(r["what"], r["label"], r["reason"]) for r in g.report]
    assert ("link", "USVs 101 >> D.7", "several rows") in reasons
    assert not any("12" in r["label"] and "Si appoggia" in r["label"] for r in g.report)
    assert all(r["label"] != "USVs 101 >> 12" for r in g.report)
    assert g.generic == 0
    assert records.rows == {"u1": _row_of(records, "12"), "u2": _row_of(records, "101")}


def _row_of(records, us):
    return next(r for r in records.rows.values() if r["us"] == us)


def test_records_rows_hold_the_matched_rows():
    rows = _graph_rows()
    records, _g = _paradata(rows)
    assert records.rows["u1"] is rows[1] and records.rows["u2"] is rows[0]


def test_targets_trimmed_and_area_of_the_row():
    from pyarchinit_photogrammetry.io.site_paradata import resolve
    rows = _graph_rows()
    c1 = rows[3]
    assert resolve(rows, c1, " e.1 ", "", "") == (rows[4], "")
    assert resolve(rows, c1, "E.1", None, None) == (rows[4], "")
    assert resolve(rows, c1, "D.7", "", "") == (None, "several rows")
    assert resolve(rows, c1, "D.99", "", "") == (None, "no row")
    rows[3]["rapporti"] = repr([[">>", " e.1 ", "", ""], [">>", "E.2", "1", SITE]])
    _records, g = _paradata(rows)
    k = _by_label(g)
    assert [k["Combinar C.1"], k["Extractor E.1"], "combines"] in g.edges


def test_target_in_another_area():
    from pyarchinit_photogrammetry.io.site_paradata import resolve
    rows = _graph_rows()
    rows[1]["rapporti"] = repr([[">>", "D.3", "1", SITE], [">>", "D.6", "1", SITE]])
    rows.append(_row("D.6", "DOC", area="2"))
    assert resolve(rows, rows[1], "D.6", "1", SITE) == (rows[-1], "other area")
    _records, g = _paradata(rows)
    k = _by_label(g)
    assert [k["US 12"], k["DOC D.6"], "has_documentation"] in g.edges
    assert ("link", "US 12 >> D.6", "other area") in [(r["what"], r["label"], r["reason"]) for r in g.report]

    rows.append(_row("D.6", "DOC", area="3"))
    assert resolve(rows, rows[1], "D.6", "1", SITE) == (None, "several rows")
    _records, g = _paradata(rows)
    assert "DOC D.6" not in _by_label(g)
    assert ("link", "US 12 >> D.6", "several rows") in [(r["what"], r["label"], r["reason"]) for r in g.report]


def test_source_family_first():
    from pyarchinit_photogrammetry.io.site_paradata import resolve
    rows = _graph_rows()
    doc5, us5 = _row("5", "DOC"), _row("5", "US")
    rows += [doc5, us5]
    prop1, us12 = rows[2], rows[1]
    assert resolve(rows, prop1, "5", "1", SITE) == (doc5, "")
    assert resolve(rows, us12, "5", "1", SITE) == (us5, "")
    rows.remove(us5)
    assert resolve(rows, us12, "5", "1", SITE) == (doc5, "")   # then the other family, in the same area


def test_a_unit_is_never_a_way_through():
    rows = _graph_rows()
    rows[3]["rapporti"] = repr([[">>", "E.1", "1", SITE], [">>", "E.2", "1", SITE], [">>", "E.3", "1", SITE]])
    rows[1]["rapporti"] = repr([[">>", "D.3", "1", SITE], ["Copre", "14", "1", SITE]])
    rows += [_row("E.3", "Extractor", [(">>", "14")]), _row("14", "US", [(">>", "D.8")]), _row("D.8", "DOC")]
    _records, g = _paradata(rows)
    k = _by_label(g)
    assert "Extractor E.3" in k and k["US 14"] == "x1"
    assert g.nodes["x1"] == {"kind": "unit", "label": "US 14", "record": None, "media": []}
    assert [k["Extractor E.3"], "x1", "extracted_from"] in g.edges
    assert "DOC D.8" not in k and "x1" not in g.records
    assert all("x1" not in v for v in g.rests_on.values())
    assert len(g.rests_on) == 3

    _records, g = _paradata(rows, units=(("12", "US"), ("14", "US"), ("101", "USVs")))
    k = _by_label(g)
    assert k["US 14"] == "u2" and k["USVs 101"] == "u3"
    assert [k["Extractor E.3"], "u2", "extracted_from"] in g.edges
    assert [k["US 14"], k["DOC D.8"], "has_documentation"] in g.edges
    assert g.rests_on[k["DOC D.8"]] == []                              # a unit is not a hypothesis
    assert not any(e[0] == "u1" and e[1] == k["DOC D.8"] for e in g.edges)
    assert not any(e[0] == "u1" and e[1] == "u2" for e in g.edges)   # Copre is no paradata edge


def test_held_site_drops_paradata():
    _records, g = _paradata(_graph_rows(), held_sites=frozenset({SITE}))
    assert g is None
    _records, g = _paradata(_graph_rows(), held_sites=frozenset({"Altro sito"}))
    assert g is not None


def test_no_paradata_gives_none():
    rows = [r for r in _graph_rows() if r["unita_tipo"] in ("US", "USVs")]
    _records, g = _paradata(rows)
    assert g is None


def test_people_and_paths_in_paradata_records():
    from pathlib import Path
    rows = _graph_rows()
    rows[6].update(schedatore="Mario Schedatore", descrizione=str(Path.home() / "x.pdf"))
    _records, g = _paradata(rows)
    record = g.records[_by_label(g)["DOC D.1"]]
    fields = {c: v for grp in record["groups"] for c, v in grp["fields"]}
    assert fields["descrizione"] == "x.pdf"
    assert "schedatore" not in fields and "Mario Schedatore" not in repr(g.records)
    _records, g = _paradata(rows, people=True)
    fields = {c: v for grp in g.records[_by_label(g)["DOC D.1"]]["groups"] for c, v in grp["fields"]}
    assert fields["schedatore"] == "Mario Schedatore"


def test_generic_edges_counted():
    rows = _graph_rows()
    rows[6]["rapporti"] = repr([[">>", "D.5", "1", SITE]])
    _records, g = _paradata(rows)
    k = _by_label(g)
    assert [k["DOC D.1"], k["DOC D.5"], "generic_connection"] in g.edges
    assert "DOC D.4" not in k                                    # reached from nothing: D.4 >> D.5 is not walked back
    assert g.generic == 1


def test_edges_deduplicated_and_reported():
    from pyarchinit_photogrammetry.io.site_paradata import edges
    rows = _graph_rows()
    rows[6]["rapporti"] = repr([["<<", "E.1", "1", SITE], ["<<", "D.99", "1", SITE]])   # E.1 >> D.1 written twice
    found, report = edges(rows)
    e1, d1 = rows[4], rows[6]
    assert found.count((id(e1), id(d1), "extracted_from")) == 1
    assert {"what": "link", "label": "DOC D.1 << D.99", "reason": "no row"} in report
    # the two rows D.7 are never sources: their links give no edge and no report
    rows[10]["rapporti"] = repr([[">>", "D.9", "1", SITE]])
    found, report = edges(rows)
    assert not any(s == id(rows[10]) for s, _t, _e in found)


def test_unpublished_nodes_carry_no_attachments_no_rests_no_report():
    rows = _graph_rows()
    rows[3]["rapporti"] = repr([[">>", "E.1", "1", SITE], [">>", "E.2", "1", SITE], [">>", "E.3", "1", SITE]])
    rows += [_row("E.3", "Extractor", [(">>", "102")], id_us=990),
             _row("102", "USVs", [(">>", "D.1"), (">>", "D.99")], id_us=991)]
    _records, g = _paradata(rows)
    k = _by_label(g)
    x = k["USVs 102"]
    assert x == "x1" and g.nodes[x]["record"] is None and g.nodes[x]["kind"] == "hypothesis"
    assert [k["Extractor E.3"], x, "extracted_from"] in g.edges
    assert x not in g.media_of and set(g.media_of) == {key for key, n in g.nodes.items() if n["record"]}
    assert g.rests_on[k["DOC D.1"]] == ["u2"]                          # the unpublished hypothesis is not listed
    assert not any(r["label"].startswith("USVs 102") for r in g.report)  # never walked: its links not reported


def test_unreadable_relations_reported():
    rows = _graph_rows()
    rows[1]["rapporti"] = "[['>>', 'D.3', '1'"
    _records, g = _paradata(rows)
    assert {"what": "link", "label": "US 12", "reason": "relations not readable"} in g.report
    assert "DOC D.3" not in _by_label(g)


def test_a_link_drawn_backwards_is_not_walked():
    """D.1 >> E.1 (the document toward its extractor): PyArchInit leaves it generic and so does the site; the walk
    never goes against it, so D.1 is not kept through E.1."""
    from pyarchinit_photogrammetry.io.site_paradata import edges
    rows = _graph_rows()
    rows[4]["rapporti"] = repr([])
    rows[6]["rapporti"] = repr([[">>", "E.1", "1", SITE]])
    found, _report = edges(rows)
    assert (id(rows[6]), id(rows[4]), "generic_connection") in found
    _records, g = _paradata(rows)
    k = _by_label(g)
    assert "Extractor E.1" in k and "DOC D.1" not in k
    assert g.generic == 0


# --- the paradata in the published site (export_site(paradata=...)) ---

LICENCE = {"spdx": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
AUTHOR = "Autrice Prova 5143"          # the value of ``draa`` in tests/test_site.py PEOPLE: _people_in finds it
SECRET_D9 = b"CONTENUTO-RISERVATO-D9-5521"


def _site_document(folder):
    """The project of tests/test_site_records.py (US 12, 14, 15) with the hypothesis USVs 101 drawn too."""
    from shapely.geometry import box
    from test_site_records import _units_document

    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon

    doc = _units_document(folder)
    doc.chunks[0].meta["drawings"]["units"].append(
        UnitPolygon(box(1009.0, 5000.0, 1011.0, 5002.0), us="101", area="1", tipo="USVs", sito=SITE).to_dict())
    doc.save()
    return doc


def _site_rows() -> list[dict]:
    return _graph_rows() + [{"sito": SITE, "area": "1", "us": "14", "unita_tipo": "US", "id_us": 950}]


def _media(folder) -> dict[int, list[dict]]:
    """The attachments of the rows of :func:`_graph_rows`, as ``PyArchInit.media_rows`` gives them: a photo of US 12
    (also linked to D.1), one of USVs 101, a plan of D.1, notes of D.2 (a text file), a drawing of D.3 (SVG, active
    content), a file of D.9 (linked to nothing published)."""
    from PIL import Image

    folder.mkdir(parents=True, exist_ok=True)

    def image(name, colour):
        path = folder / name
        Image.new("RGB", (64, 48), colour).save(path, "JPEG")
        return path

    def item(id_media, path, caption, mediatype="image"):
        return {"id_media": id_media, "filepath": path.name, "filetype": path.suffix.lstrip("."),
                "mediatype": mediatype, "descrizione": caption, "original": str(path), "resize": None,
                "thumb": None, "remote": False}

    notes = folder / "appunti_d2.txt"
    notes.write_text("appunti del documento", encoding="utf-8")
    svg = folder / "schema_d3.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8")
    d9 = folder / "riservato_d9.txt"
    d9.write_bytes(SECRET_D9)
    photo = item(31, image("us12.jpg", (200, 60, 60)), "Foto della US 12")
    return {902: [photo],
            901: [item(32, image("usvs101.jpg", (60, 200, 60)), "Ricostruzione della 101")],
            907: [item(33, image("d1.jpg", (60, 60, 200)), "Pianta D.1"), photo],
            908: [item(34, notes, "Appunti D.2", "documento")],
            909: [item(35, svg, "Schema D.3", "documento")],
            910: [item(36, d9, "Documento D.9 riservato", "documento")]}


def _source(tmp_path, **site):
    from datetime import date

    from pyarchinit_photogrammetry.io.site_paradata import ParadataSource, SiteParadata
    sp = SiteParadata(**({"licence": LICENCE, "authors": (AUTHOR,)} | site))
    return ParadataSource(media=_media(tmp_path / "media"), sites={SITE: sp}, today=date(2026, 12, 18))


def _built(doc, folder, **kw):
    """``(site, manifest, records, paradata, media, report)`` of a site built with the units and drawings."""
    import json

    from pyarchinit_photogrammetry.io.site import REPORT

    site = doc.export_site(folder, products=("units", "drawings"), **kw).parent

    def read(name):
        path = site / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    return (site, read("site.json"), read("data/records.json"), read("data/paradata.json"),
            (read("data/media.json") or {}).get("media"), read(REPORT))


def _key(records, title_start):
    return next(k for k, r in records.items() if r["title"].startswith(title_start))


def test_paradata_json_and_records(tmp_path):
    doc = _site_document(tmp_path / "progetto")
    site, manifest, records, graph, media, report = _built(doc, tmp_path / "site", unit_records=_site_rows(),
                                                         paradata=_source(tmp_path))
    keys = list(records)
    units = [k for k in keys if k.startswith("u")]
    assert keys == units + [f"p{n}" for n in range(1, 8)]              # the paradata after the units
    entry = manifest["chunks"][0]
    assert entry["records"] == {"url": "data/records.json", "count": len(units)} and len(units) == 3
    assert entry["paradata"] == {"url": "data/paradata.json", "count": len(graph["nodes"])}
    assert set(graph) == {"nodes", "edges", "rests_on"}
    k = {n["label"]: key for key, n in graph["nodes"].items()}
    assert sorted(graph["edges"]) == sorted([
        [k["USVs 101"], k["property prop1"], "has_property"],
        [k["property prop1"], k["Combinar C.1"], "has_data_provenance"],
        [k["Combinar C.1"], k["Extractor E.1"], "combines"],
        [k["Combinar C.1"], k["Extractor E.2"], "combines"],
        [k["Extractor E.1"], k["DOC D.1"], "extracted_from"],
        [k["Extractor E.2"], k["DOC D.2"], "extracted_from"],
        [k["US 12"], k["DOC D.3"], "has_documentation"]])
    assert graph["rests_on"][k["DOC D.1"]] == [k["USVs 101"]] and graph["rests_on"][k["DOC D.3"]] == []
    assert records[k["DOC D.1"]]["title"] == "DOC D.1 - Pianta di scavo"
    # one file per id_media in the order of the records: US 12's photo is 1 and D.1 links the same file
    assert graph["nodes"][k["US 12"]]["media"] == ["1"] and graph["nodes"][k["USVs 101"]]["media"] == ["2"]
    assert graph["nodes"][k["DOC D.1"]]["media"] == ["1", "3"] and graph["nodes"][k["DOC D.2"]]["media"] == ["4"]
    assert graph["nodes"][k["DOC D.3"]]["media"] == []                 # the SVG is left out (active content)
    assert records[k["DOC D.1"]]["media"] == ["1", "3"]
    assert sorted(media) == ["1", "2", "3", "4"]
    assert media["3"]["caption"] == "Pianta D.1" and media["3"]["type"] == "image"
    assert media["4"] == {"type": "file", "file": "data/media/4.txt", "thumb": None, "caption": "Appunti D.2",
                          "bytes": len("appunti del documento")}
    for item in media.values():
        assert (site / item["file"]).is_file()
    assert entry["media"] == {"url": "data/media.json", "count": 4,
                              "bytes": sum(i["bytes"] for i in media.values())}
    assert manifest["licence"] == LICENCE and "authors" not in manifest
    assert report["paradata"] == {"kept": len(graph["nodes"]), "records": 7, "generic": 0}
    assert {"what": "link", "label": "USVs 101 >> D.7", "reason": "several rows", "chunk": "1"} in report["left_out"]
    assert {"what": "paradata", "reason": "not connected to a published unit", "count": 5} in report["left_out"]
    att = report["attachments"]
    assert (att["image"], att["pdf"], att["video"], att["file"], att["bytes"]) == (3, 0, 0, 1, entry["media"]["bytes"])
    assert att["uncleaned"] == [{"type": "txt", "caption": "Appunti D.2", "file": "data/media/4.txt", "chunk": "1"}]
    assert att["refused"] == [{"type": "svg", "caption": "Schema D.3", "reason": "active content", "chunk": "1"}]
    assert {"label": "Schema D.3", "type": "active", "reason": "active content", "chunk": "1"} in att["left_out"]
    assert att["over_pages"] == []
    assert report["held"] == {"sites": [], "until": [], "not_placed": [], "unreadable": [], "date_not_readable": []}
    assert report["licence_problem"] == ""


def test_same_data_same_names_and_built_again_without(tmp_path):
    from pyarchinit_photogrammetry.io.site import REPORT

    doc = _site_document(tmp_path / "progetto")
    first = _built(doc, tmp_path / "a", unit_records=_site_rows(), paradata=_source(tmp_path))
    second = _built(doc, tmp_path / "b", unit_records=_site_rows(), paradata=_source(tmp_path))
    assert first[2:5] == second[2:5]
    for name in sorted(p.relative_to(first[0]) for p in (first[0] / "data" / "media").rglob("*")):
        assert (first[0] / name).read_bytes() == (second[0] / name).read_bytes()
    site, manifest, records, graph, media, report = _built(doc, tmp_path / "a", unit_records=_site_rows())
    assert graph is None and media is None and report is None and not (site / REPORT).exists()
    assert not (site / "data" / "media").exists() and "licence" not in manifest
    assert all(k.startswith("u") and "media" not in r for k, r in records.items())


def test_unconnected_doc_absent_everywhere(tmp_path):
    doc = _site_document(tmp_path / "progetto")
    site = _built(doc, tmp_path / "site", unit_records=_site_rows(), paradata=_source(tmp_path))[0]
    for f in site.rglob("*"):
        if f.is_file():
            data = f.read_bytes()
            for word in (SECRET_D9, b"DOC D.9", "Documento D.9 riservato".encode(), b"riservato_d9"):
                assert word not in data, f"{f.relative_to(site)} holds {word!r}"


def test_unit_photo_in_its_record(tmp_path):
    from PIL import Image

    doc = _site_document(tmp_path / "progetto")
    site, _m, records, _g, media, _r = _built(doc, tmp_path / "site", unit_records=_site_rows(),
                                              paradata=_source(tmp_path))
    us12, us14 = _key(records, "US 12"), _key(records, "US 14")
    assert records[us12]["media"] == ["1"] and "media" not in records[us14]
    photo = media["1"]
    assert photo["caption"] == "Foto della US 12" and photo["file"] == "data/media/1.jpg"
    assert photo["thumb"] == "data/media/1-t.jpg"
    with Image.open(site / photo["file"]) as im:
        assert im.size == (64, 48) and not im.getexif()


def _unit_count(manifest):
    return manifest["chunks"][0]["records"]["count"]


def test_embargo_keeps_units_drops_paradata(tmp_path):
    from pyarchinit_photogrammetry.pyarchinit.paradata_store import NOT_PLACED

    doc = _site_document(tmp_path / "progetto")
    plain = _built(doc, tmp_path / "plain", unit_records=_site_rows())[1]
    cases = [({"embargoes": ("2099-01-01",)},
              {"sites": [SITE], "until": ["2099-01-01"], "not_placed": [], "unreadable": [], "date_not_readable": []}),
             ({"embargoes": ("presto",)},
              {"sites": [SITE], "until": [], "not_placed": [], "unreadable": [], "date_not_readable": [SITE]}),
             ({"licence": None, "held": True, "problem": NOT_PLACED},
              {"sites": [SITE], "until": [], "not_placed": [SITE], "unreadable": [], "date_not_readable": []}),
             # a store that is there but cannot be read: held, and said as unreadable, not as "not found"
             ({"licence": None, "held": True, "problem": "paradata store unreadable: broken"},
              {"sites": [SITE], "until": [], "not_placed": [], "unreadable": [SITE], "date_not_readable": []})]
    for n, (site_kw, held) in enumerate(cases):
        site, manifest, records, graph, media, report = _built(
            doc, tmp_path / f"site{n}", unit_records=_site_rows(), paradata=_source(tmp_path, **site_kw),
            people=True)
        assert graph is None and not (site / "data" / "paradata.json").exists()
        assert all(k.startswith("u") for k in records)
        assert _unit_count(manifest) == _unit_count(plain) == len(records) == 3
        assert "paradata" not in manifest["chunks"][0]
        # the units keep their attachments; no file of a paradata node (D.1's plan, D.2's notes)
        assert sorted(i["caption"] for i in media.values()) == ["Foto della US 12", "Ricostruzione della 101"]
        assert records[_key(records, "US 12")]["media"] == ["1"]
        assert not any("txt" in p.name or p.name.startswith("3") for p in (site / "data" / "media").iterdir())
        assert ("licence" in manifest) == (n < 2) and "authors" not in manifest
        if n < 2:
            assert manifest["licence"] == LICENCE
        assert report["held"] == held and report["paradata"]["records"] == 0
        assert {"what": "paradata", "reason": "held back by an embargo", "count": 12} in report["left_out"]
        # the codes of the paradata stay in the relations of the unit records (ruling F18)
        assert any(">>" in str(rel) for rel in records[_key(records, "USVs 101")]["relations"])
        if n == 2:
            assert NOT_PLACED in " ".join(report["problems"])
    assert "paradata store unreadable: broken" in " ".join(report["problems"])


def test_problems_reach_the_report(tmp_path):
    from pyarchinit_photogrammetry.io.site_paradata import SiteParadata

    doc = _site_document(tmp_path / "progetto")
    source = _source(tmp_path)
    source.problems.append("attachments not readable: no table media_table")
    source.sites["Altro sito"] = SiteParadata(problem="paradata store not found for a PostgreSQL database: "
                                                      "looked in /cartella/di/prova")
    report = _built(doc, tmp_path / "site", unit_records=_site_rows(), paradata=source)[5]
    assert "attachments not readable: no table media_table" in report["problems"]
    assert "Altro sito: paradata store not found for a PostgreSQL database: looked in /cartella/di/prova" in \
        report["problems"]


def test_paradata_need_the_records(tmp_path):
    from pyarchinit_photogrammetry.io.site_paradata import SiteParadata

    doc = _site_document(tmp_path / "progetto")
    source = _source(tmp_path)
    source.problems.append("attachments not readable: no table media_table")
    source.sites["Altro sito"] = SiteParadata(problem="paradata store unreadable: broken")
    site, manifest, records, graph, media, report = _built(doc, tmp_path / "site", paradata=source)
    assert records is None and graph is None and media is None and "licence" not in manifest
    assert any("paradata" in note for note in manifest["build"]["notes"])
    assert report["paradata"]["records"] == 0 and report["attachments"]["image"] == 0
    # nothing published, but what could not be read is still said
    assert "attachments not readable: no table media_table" in report["problems"]
    assert "Altro sito: paradata store unreadable: broken" in report["problems"]


def _people(site) -> list[str]:
    """:func:`test_site._people_in` but for the titles of the columns of the records in ``site.json`` (``fields``:
    the names of the columns of people, there since the records, never a value)."""
    from test_site import _people_in
    return [x for x in _people_in(site) if not x.startswith("site.json: the attribute")]


def test_authors_only_with_people(tmp_path):

    doc = _site_document(tmp_path / "progetto")
    site, manifest, *_ = _built(doc, tmp_path / "a", unit_records=_site_rows(), paradata=_source(tmp_path))
    assert "authors" not in manifest and _people(site) == []
    site, manifest, *_ = _built(doc, tmp_path / "b", unit_records=_site_rows(), paradata=_source(tmp_path),
                                people=True)
    assert manifest["authors"] == [AUTHOR]


def test_nothing_to_add_changes_nothing(tmp_path):
    from datetime import date

    from test_site_records import _unit_rows

    from pyarchinit_photogrammetry.io.site import MANIFEST, REPORT
    from pyarchinit_photogrammetry.io.site_paradata import ParadataSource

    doc = _site_document(tmp_path / "progetto")
    without = _built(doc, tmp_path / "a", unit_records=_unit_rows())[0]
    source = ParadataSource(sites={SITE: None}, today=date(2026, 12, 18))
    site = _built(doc, tmp_path / "b", unit_records=_unit_rows(), paradata=source)[0]
    files = sorted(p.relative_to(without) for p in without.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(site) for p in site.rglob("*") if p.is_file() and p.name != REPORT)
    for name in files:
        assert (without / name).read_bytes() == (site / name).read_bytes(), name
    import json

    report = json.loads((site / REPORT).read_text(encoding="utf-8"))
    assert report["paradata"] == {"kept": 0, "records": 0, "generic": 0}
    assert report["attachments"] == {"image": 0, "pdf": 0, "video": 0, "file": 0, "bytes": 0, "uncleaned": [],
                                     "refused": [], "over_pages": [], "left_out": [], "from_copies": []}
    assert report["left_out"] == [] and report["licence_problem"] == ""
    assert (site / REPORT).stat().st_mtime_ns >= (site / MANIFEST).stat().st_mtime_ns


def test_no_leaks(tmp_path):
    import json
    import tempfile
    from pathlib import Path

    from test_site import ACCOUNTS, PEOPLE, _coordinate_leaks

    doc = _site_document(tmp_path / "progetto")
    rows = _site_rows()
    rows[6]["descrizione"] = str(Path.home() / "scavi" / "pianta.pdf")
    rows[6].update(PEOPLE | ACCOUNTS)      # D.1, a paradata record: its people never published without the box
    site, manifest, *_ = _built(doc, tmp_path / "site", unit_records=rows, paradata=_source(tmp_path))
    private = [str(Path.home()), str(tmp_path), tempfile.gettempdir(), str(Path(tempfile.gettempdir()).resolve())]
    ours = [f for f in site.rglob("*") if f.is_file() and "app" not in f.relative_to(site).parts]
    assert any(f.name == "media.json" for f in ours)
    for f in ours:
        data = f.read_bytes()
        for word in [p.encode() for p in private] + [b"EPSG", b"http://"]:
            assert word not in data, f"{f.relative_to(site)} holds {word!r}"
        if f.name != "site.json":
            assert b"https://" not in data, f.relative_to(site)
        if f.suffix in (".json", ".geojson"):
            assert _coordinate_leaks(data.decode("utf-8"), origin=(1005.5, 5001.0), window=10.0) == [], f.name
    text = (site / "site.json").read_text(encoding="utf-8")
    assert text.count("https://") == 1 and manifest["licence"]["url"].startswith("https://")
    assert _people(site) == []
    assert json.loads((site / "data" / "media.json").read_text(encoding="utf-8"))


def test_budget_note_names_the_attachments(tmp_path):
    doc = _site_document(tmp_path / "progetto")
    manifest = _built(doc, tmp_path / "a", unit_records=_site_rows(), paradata=_source(tmp_path), budget_mb=0.001)[1]
    assert any("sections, drawings and attachments alone take" in n for n in manifest["build"]["notes"])
    manifest = _built(doc, tmp_path / "b", unit_records=_site_rows(), budget_mb=0.001)[1]
    assert any("sections and drawings alone take" in n for n in manifest["build"]["notes"])


# --- the page: the card of a hypothesis, the attachments, the licence ---

MARKUP = "<img src=x onerror=alert(1)>"


def _write_json(path, value):
    import json

    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def test_card_in_the_page(tmp_path):
    """The record of a hypothesis carries its paradata graph (each node opens its record, a node of no record is no
    button), a document lists the hypotheses resting on it, records show their attachments (thumbnails, links to the
    other files), a caption holding markup is text, the licence is in the footer as a link only when https; the
    words are in English after the switch; nothing is asked outside the page's own server."""
    import json

    from test_site import Browser, _serving, find_browser

    executable = find_browser()
    if executable is None:
        pytest.skip("no Chromium found (PPG_BROWSER names one)")
    doc = _site_document(tmp_path / "progetto")
    site, _manifest, records, graph, media, _report = _built(doc, tmp_path / "site", unit_records=_site_rows(),
                                                            paradata=_source(tmp_path))
    k = {n["label"]: key for key, n in graph["nodes"].items()}
    hyp, d1, us12 = k["USVs 101"], k["DOC D.1"], _key(records, "US 12")
    chain = {k[x] for x in ("property prop1", "Combinar C.1", "Extractor E.1", "Extractor E.2", "DOC D.1", "DOC D.2")}
    # by hand: a caption holding markup, a video of US 12, an unpublished unit an extractor reads
    data = site / "data"
    media["2"]["caption"] = MARKUP
    (data / "media" / "5.mp4").write_bytes(b"\0\0\0\x18ftypmp42")
    media["5"] = {"type": "file", "file": "data/media/5.mp4", "thumb": None, "caption": "", "bytes": 12}
    records[us12]["media"] = ["1", "5"]
    graph["nodes"]["x1"] = {"kind": "unit", "label": "US 99", "record": None, "media": []}
    graph["edges"].append([k["Extractor E.1"], "x1", "extracted_from"])
    graph["edges"] += ["not an edge", None, [None, k["DOC D.1"], "extracted_from"]]   # malformed: left aside
    graph["nodes"]["x2"] = None
    (data / "media" / "6.json").write_text("{}", encoding="utf-8")
    media["6"] = {"type": "file", "file": "data/media/6.json", "thumb": None, "caption": "Dati", "bytes": 2}
    records[k["DOC D.2"]]["media"] = ["4", "6"]
    _write_json(data / "media.json", {"media": media})
    _write_json(data / "records.json", records)
    _write_json(data / "paradata.json", graph)

    def info(browser):
        return browser.js("document.getElementById('info').textContent")

    def node(key):
        return f"document.querySelector('#info .paradata [data-key=\"{key}\"]')"

    def title(browser):
        return browser.js("(document.querySelector('#info .record h3') || {}).textContent || ''")

    with _serving(site) as port:
        origin = f"http://127.0.0.1:{port}"
        browser = Browser(executable, tmp_path / "profilo")
        try:
            browser.call("Page.navigate", {"url": origin + "/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            assert browser.js("document.documentElement.dataset.state") == "ready", browser.errors
            if browser.js("ppgSite.state.language") != "it":
                browser.js("document.getElementById('language').click()")
            foot = browser.js("[...document.querySelectorAll('#foot a')].map((a) => [a.href, a.rel, a.textContent])")
            assert foot == [[LICENCE["url"], "noopener", "CC-BY-4.0"]], foot
            assert "Licenza" in browser.js("document.getElementById('foot').innerText")

            browser.js(f"ppgSite.selectRecord(ppgSite.site.chunks[0], {hyp!r})")
            browser.wait("document.querySelector('#info .paradata [data-key]') !== null", 10)
            keys = set(browser.js("[...document.querySelectorAll('#info .paradata [data-key]')].map((g) => g.dataset.key)"))
            assert keys == chain | {"x1"}, keys                     # the outline: what it comes from, not itself
            parent = node("{}") + ".parentElement.parentElement.parentElement.firstElementChild.dataset.key"
            for child, above in (("DOC D.1", "Extractor E.1"), ("Extractor E.2", "Combinar C.1"),
                                 ("Combinar C.1", "property prop1")):
                assert browser.js(parent.format(k[child])) == k[above]
            assert browser.js(node(d1) + ".tagName") == "BUTTON" and browser.js(node("x1") + ".tagName") == "SPAN"
            assert "Pianta di scavo" in browser.js(node(d1) + ".textContent")           # what its record says it is
            assert browser.js(node(d1) + ".querySelector('.clip').getAttribute('aria-label')") == "2 allegati"
            assert browser.js(node("x1") + ".querySelector('.clip')") is None
            assert browser.js(node("x1") + ".tabIndex") == -1
            assert "Paradati" in info(browser)
            # a relation toward a property, which PyArchInit writes by its code alone, opens its record
            linked = browser.js("[...document.querySelectorAll('#info .relations button')].map((b) => b.dataset.record)")
            assert k["property prop1"] in linked, linked
            # the caption with markup: text, no element made of it
            assert MARKUP in info(browser)
            assert browser.js("document.querySelectorAll('#info img[src=x]').length") == 0
            assert browser.js("document.querySelectorAll('#info img[onerror]').length") == 0

            # a node opens its record: D.1, its record, the hypothesis resting on it
            browser.js(node(d1) + ".click()")
            browser.wait(f"(document.querySelector('#info .record h3') || {{}}).textContent === "
                         f"{records[d1]['title']!r}", 10)
            assert "Ipotesi che si basano su questo documento" in info(browser)
            resting = browser.js("[...document.querySelectorAll('#info .resting button')].map((b) => b.textContent)")
            assert resting == ["USVs 101"], resting
            thumbs = browser.js("[...document.querySelectorAll('#info .attachments img')].map((i) => i.src)")
            assert [t.rsplit("/", 1)[1] for t in thumbs] == ["1-t.jpg", "3-t.jpg"], thumbs
            browser.js("document.querySelector('#info .resting button').click()")
            browser.wait(f"(document.querySelector('#info .record h3') || {{}}).textContent === "
                         f"{records[hyp]['title']!r}", 10)
            # a click on a node of the card
            browser.js(node(k["Extractor E.2"]) + ".dispatchEvent(new MouseEvent('click', {bubbles: true}))")
            browser.wait("(document.querySelector('#info .record h3') || {}).textContent === 'Extractor E.2'", 10)

            # the card opened wide: a dialog over the page, the focus kept in it and given back when it closes
            browser.js(f"ppgSite.selectRecord(ppgSite.site.chunks[0], {hyp!r})")
            browser.wait("document.querySelector('#info .paradata button.wide') !== null", 10)
            assert browser.js("document.querySelector('#info .paradata button.wide').textContent") == "Apri lo schema"
            browser.js("document.querySelector('#info .paradata button.wide').click()")
            browser.wait("document.querySelector('.overlay [role=dialog]') !== null", 10)
            assert browser.js("document.querySelector('.overlay [role=dialog]').getAttribute('aria-modal')") == "true"
            wide = set(browser.js("[...document.querySelectorAll('.overlay svg [data-key]')].map((g) => g.dataset.key)"))
            assert chain | {hyp, us12, "x1"} <= wide, wide
            assert "Proprietà" in browser.js("document.querySelector('.overlay').textContent")
            assert browser.js("document.querySelector('.overlay [data-key=x1]').getAttribute('role')") is None
            assert browser.js("document.querySelector('.overlay').contains(document.activeElement)")
            trap = ("(() => {{ const f = [...document.querySelectorAll('.overlay button, .overlay [tabindex=\"0\"]')];"
                    " const at = f[{0}]; at.focus(); at.dispatchEvent(new KeyboardEvent('keydown', {{key: 'Tab',"
                    " shiftKey: {1}, bubbles: true}})); return document.activeElement === f[{2}]; }})()")
            assert browser.js(trap.format("f.length - 1", "false", "0"))     # Tab on the last: the first
            assert browser.js(trap.format("0", "true", "f.length - 1"))      # Shift+Tab on the first: the last
            browser.js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', "
                       "bubbles: true}))")
            assert browser.js("document.querySelector('.overlay')") is None
            assert browser.js("document.activeElement === document.querySelector('#info .paradata button.wide')")
            browser.js("document.querySelector('#info .paradata button.wide').click()")
            browser.wait("document.querySelector('.overlay') !== null", 10)
            browser.js("document.querySelector('.overlay button.close').click()")
            assert browser.js("document.querySelector('.overlay')") is None
            browser.js("document.querySelector('#info .paradata button.wide').click()")
            browser.wait("document.querySelector('.overlay') !== null", 10)
            browser.js(node(d1).replace("#info", ".overlay") + ".dispatchEvent(new MouseEvent('click', {bubbles: true}))")
            browser.wait(f"(document.querySelector('#info .record h3') || {{}}).textContent === "
                         f"{records[d1]['title']!r}", 10)
            assert browser.js("document.querySelector('.overlay')") is None
            # the focus on the heading of the record opened (the panel was made again under it)
            browser.wait("document.activeElement === document.querySelector('#info .record h3')", 10)

            # the record of a unit: its photo and its video, which an older site calls a file, are tiles
            browser.js(f"ppgSite.selectRecord(ppgSite.site.chunks[0], {us12!r})")
            browser.wait("document.querySelector('#info .attachments') !== null", 10)
            src = browser.js("document.querySelector('#info .attachments img').src")
            assert src.endswith("media/1-t.jpg"), src
            tiles = browser.js("[...document.querySelectorAll('#info .attachments .thumb')]"
                               ".map((b) => [b.tagName, b.className, b.querySelector('.thumb-caption').textContent])")
            assert tiles == [["BUTTON", "thumb image", "Foto della US 12"],
                             ["BUTTON", "thumb video", "Allegato 5"]], tiles

            # a hypothesis drawn in the project but not in PyArchInit
            browser.js("ppgSite.state.last = {tab: 'plan', features: [{properties: {label: 'USVs 7', virtual: true},"
                       " fields: {}, chunk: ppgSite.site.chunks[0], def: {id: 'volumes'}}]}; ppgSite.showInfo()")
            assert "non ancora in PyArchInit" in info(browser)

            # the words in English
            browser.js("document.getElementById('language').click()")
            assert "not yet in PyArchInit" in info(browser)
            assert "Licence" in browser.js("document.getElementById('foot').innerText")
            browser.js(f"ppgSite.selectRecord(ppgSite.site.chunks[0], {hyp!r})")
            browser.wait("document.querySelector('#info .paradata [data-key]') !== null", 10)
            text = info(browser)
            assert "Paradata" in text and "Attachments" in text, text
            browser.js(f"ppgSite.selectRecord(ppgSite.site.chunks[0], {d1!r})")
            browser.wait("document.querySelector('#info .resting') !== null", 10)
            assert "Hypotheses resting on this document" in info(browser)
            assert title(browser) == records[d1]["title"]
            assert not browser.errors, browser.errors
            outside = [u for u in browser.requests if not u.startswith((origin, "about:", "blob:", "data:"))]
            assert not outside, outside
            # published with the data in a bucket: every attachment linked there, a JSON one too
            browser.js("ppgSite.site.data_base = 'https://dati.example.org'")
            browser.js(f"ppgSite.selectRecord(ppgSite.site.chunks[0], {k['DOC D.2']!r})")
            browser.wait("document.querySelector('#info .attachments') !== null", 10)
            hrefs = browser.js("[...document.querySelectorAll('#info .attachments a')].map((a) => a.href)")
            assert hrefs == ["https://dati.example.org/data/media/4.txt",
                             "https://dati.example.org/data/media/6.json"], hrefs
        finally:
            browser.close()

    # a licence address that is not https: its name as text, no link
    manifest = json.loads((site / "site.json").read_text(encoding="utf-8"))
    manifest["licence"] = {"spdx": "CC-BY-4.0", "url": "http://example.org/licence"}
    _write_json(site / "site.json", manifest)
    with _serving(site) as port:
        browser = Browser(executable, tmp_path / "profilo2")
        try:
            browser.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/"})
            browser.wait("['ready', 'error'].includes(document.documentElement.dataset.state)", 60)
            assert browser.js("document.querySelectorAll('#foot a').length") == 0
            assert "CC-BY-4.0" in browser.js("document.getElementById('foot').innerText")
            assert not browser.errors, browser.errors
        finally:
            browser.close()


def test_web_build_with_paradata(pa_db, tmp_path, monkeypatch):
    """``ppg web build --pyarchinit --paradata``: the paradata and the attachments with the records (off by default,
    like the records), what was published, left out or held said in the output."""
    import json
    import sqlite3

    from PIL import Image
    from shapely.geometry import box
    from typer.testing import CliRunner

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon
    from pyarchinit_photogrammetry.cli import app
    from pyarchinit_photogrammetry.pyarchinit import paradata_store

    files = tmp_path / "allegati"
    files.mkdir()
    plan = files / "pianta.jpg"
    Image.new("RGB", (64, 48), (60, 60, 200)).save(plan, "JPEG")
    page = files / "pagina.html"
    page.write_text("<html><body>pagina</body></html>", encoding="utf-8")
    with sqlite3.connect(pa_db) as con:
        id_us1 = con.execute("SELECT id_us FROM us_table WHERE sito='Saggio' AND area='1' AND us='1'").fetchone()[0]
        id_doc = con.execute("SELECT max(id_us) + 1 FROM us_table").fetchone()[0]
        con.execute("UPDATE us_table SET rapporti = ? WHERE id_us = ?", (repr([[">>", "D.1", "1", "Saggio"]]), id_us1))
        con.execute("INSERT INTO us_table (id_us, sito, area, us, unita_tipo, d_stratigrafica) "
                    "VALUES (?, 'Saggio', '1', 'D.1', 'DOC', 'Pianta di scavo')", (id_doc,))
        con.execute("INSERT INTO us_table (id_us, sito, area, us, unita_tipo) VALUES (?, 'Saggio', '1', 'D.7', 'DOC')",
                    (id_doc + 1,))
        con.execute("INSERT INTO us_table (id_us, sito, area, us, unita_tipo) VALUES (?, 'Saggio', '1', 'D.7', 'DOC')",
                    (id_doc + 2,))
        con.execute("UPDATE us_table SET rapporti = ? WHERE id_us = ?", (repr([[">>", "D.7", "1", "Saggio"]]), id_doc))
        first = con.execute("SELECT coalesce(max(id_media), 0) + 1 FROM media_table").fetchone()[0]
        for id_media, path, kind, text, owner in ((first, plan, "image", "Pianta D.1", id_doc),
                                                  (first + 1, page, "documento", "Pagina della US 1", id_us1)):
            con.execute("INSERT INTO media_table (id_media, mediatype, filename, filetype, filepath, descrizione) "
                        "VALUES (?, ?, ?, ?, ?, ?)", (id_media, kind, path.stem, path.suffix[1:], str(path), text))
            con.execute("INSERT INTO media_to_entity_table (id_entity, entity_type, table_name, id_media) "
                        "VALUES (?, 'US', 'us_table', ?)", (owner, id_media))

    doc = ppg.Document()
    doc.meta["sito"] = "Saggio"
    ch = doc.add_chunk("Saggio 1")
    ch.crs = "EPSG:32633"
    ch.meta["drawings"] = {"units": [UnitPolygon(box(1000.0 + 3 * i, 5000.0, 1002.0 + 3 * i, 5002.0), us=str(i + 1),
                                                 area="1", sito="Saggio").to_dict() for i in range(3)]}
    project = tmp_path / "progetto.ppg"
    doc.save(project)
    run = CliRunner()
    base = ["web", "build", str(project)]
    units = ["--product", "units", "--product", "drawings", "--pyarchinit", "--url", str(pa_db)]

    r = run.invoke(app, base + [str(tmp_path / "site"), *units, "--paradata"])
    assert r.exit_code == 0, r.output
    site = tmp_path / "site"
    media = json.loads((site / "data" / "media.json").read_text(encoding="utf-8"))["media"]
    size = sum(m["bytes"] for m in media.values())
    assert f"paradata: 1 records, 1 attachments ({size / 1e6:.1f} MB)" in r.output
    assert "  DOC D.1 >> D.7 (chunk 1): several rows" in r.output
    assert "  html 'Pagina della US 1': left out (active content)" in r.output
    graph = json.loads((site / "data" / "paradata.json").read_text(encoding="utf-8"))
    assert "DOC D.1" in {n["label"] for n in graph["nodes"].values()}
    assert str(pa_db.parent) not in r.output and str(files) not in r.output

    for name, flags in (("plain", []), ("off", ["--no-paradata"])):  # off by default, and asked off
        r = run.invoke(app, base + [str(tmp_path / name), *units, *flags])
        assert r.exit_code == 0, r.output
        assert "paradata:" not in r.output and "records: 3 of 3 units" in r.output
        assert not (tmp_path / name / "data" / "paradata.json").exists()
        assert not (tmp_path / name / "data" / "media.json").exists()
        assert not (tmp_path / name / ".ppg-site-report.json").exists()

    r = run.invoke(app, base + [str(tmp_path / "nopa"), "--product", "units", "--paradata"])
    assert r.exit_code == 0, r.output
    assert "--paradata is read only with --pyarchinit" in r.output
    assert not (tmp_path / "nopa" / "data" / "paradata.json").exists()

    # a store that cannot be placed holds the paradata of the site back, and says it
    monkeypatch.setattr(paradata_store, "store_path", lambda db, sito: None)
    r = run.invoke(app, base + [str(tmp_path / "held"), *units, "--paradata"])
    assert r.exit_code == 0, r.output
    assert "paradata held: the paradata store of Saggio is not found" in r.output
    assert not (tmp_path / "held" / "data" / "paradata.json").exists()

    # a store that is there but cannot be read: said as such, not as "not found"
    broken = tmp_path / "rotto.graphml"
    broken.write_text("<graphml", encoding="utf-8")
    monkeypatch.setattr(paradata_store, "store_path", lambda db, sito: broken)
    r = run.invoke(app, base + [str(tmp_path / "broken"), *units, "--paradata"])
    assert r.exit_code == 0, r.output
    assert "paradata held: the paradata store of Saggio cannot be read" in r.output
    assert "is not found" not in r.output
    assert not (tmp_path / "broken" / "data" / "paradata.json").exists()


def test_site_size_leaves_out_the_hidden_report(tmp_path):
    """The size of a site is what is published: the hidden report of the paradata (and any hidden file) not counted."""
    from pyarchinit_photogrammetry.io import site

    (tmp_path / "data").mkdir()
    (tmp_path / "index.html").write_bytes(b"x" * 10)
    (tmp_path / "data" / "a.json").write_bytes(b"x" * 5)
    (tmp_path / site.REPORT).write_bytes(b"x" * 1000)
    (tmp_path / site.PUBLISH_STATE).write_bytes(b"x" * 100)
    assert site.site_size(tmp_path) == 15
