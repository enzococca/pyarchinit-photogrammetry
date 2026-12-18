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
