"""The paradata of the published web site: the Extended Matrix rules (:mod:`pyarchinit_photogrammetry.io.site_paradata`)."""
from __future__ import annotations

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
    """USVS 101 -> prop1 -> C.1 -> E.1/E.2 -> D.1/D.2; US 12 -> D.3; D.9 alone; D.7 twice; D.4 -> D.5 alone."""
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
        [k["USVS 101"], k["property prop1"], "has_property"],
        [k["property prop1"], k["Combinar C.1"], "has_data_provenance"],
        [k["Combinar C.1"], k["Extractor E.1"], "combines"],
        [k["Combinar C.1"], k["Extractor E.2"], "combines"],
        [k["Extractor E.1"], k["DOC D.1"], "extracted_from"],
        [k["Extractor E.2"], k["DOC D.2"], "extracted_from"],
        [k["US 12"], k["DOC D.3"], "has_documentation"]])
    assert k["USVS 101"] == "u2" and k["US 12"] == "u1"
    assert g.rests_on[k["DOC D.1"]] == g.rests_on[k["DOC D.2"]] == ["u2"]
    assert g.rests_on[k["DOC D.3"]] == []
    assert set(g.rests_on) == {k["DOC D.1"], k["DOC D.2"], k["DOC D.3"]}
    for gone in ("DOC D.9", "DOC D.7", "DOC D.4", "DOC D.5"):
        assert gone not in k
    assert {n["label"] for n in g.nodes.values()} == {
        "USVS 101", "US 12", "property prop1", "Combinar C.1", "Extractor E.1", "Extractor E.2", "DOC D.1",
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
    assert g.nodes[k["USVS 101"]]["kind"] == "hypothesis" and g.nodes[k["US 12"]]["kind"] == "unit"
    assert g.nodes[k["Combinar C.1"]]["kind"] == "combiner"
    assert g.media_of[k["DOC D.1"]] == 907 and g.media_of["u2"] == 901 and g.media_of["u1"] == 902
    reasons = [(r["what"], r["label"], r["reason"]) for r in g.report]
    assert ("link", "USVS 101 >> D.7", "several rows") in reasons
    assert not any("12" in r["label"] and "Si appoggia" in r["label"] for r in g.report)
    assert all(r["label"] != "USVS 101 >> 12" for r in g.report)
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
    assert k["US 14"] == "u2" and k["USVS 101"] == "u3"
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
    x = k["USVS 102"]
    assert x == "x1" and g.nodes[x]["record"] is None and g.nodes[x]["kind"] == "hypothesis"
    assert [k["Extractor E.3"], x, "extracted_from"] in g.edges
    assert x not in g.media_of and set(g.media_of) == {key for key, n in g.nodes.items() if n["record"]}
    assert g.rests_on[k["DOC D.1"]] == ["u2"]                          # the unpublished hypothesis is not listed
    assert not any(r["label"].startswith("USVS 102") for r in g.report)  # never walked: its links not reported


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
