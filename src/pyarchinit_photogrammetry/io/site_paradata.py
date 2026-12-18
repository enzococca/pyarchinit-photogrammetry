"""The paradata of the stratigraphic units on a web site (:mod:`.site`): the Extended Matrix rules that name the
edges between the rows of PyArchInit's ``us_table``.

PyArchInit is the single source of the paradata: a document (``DOC``), an extractor, a combiner and a property are
rows of ``us_table`` like the units, told apart by their ``unita_tipo``, and their relations are the rows'
relations. PyArchInit also builds the Extended Matrix graph from them. This module reads those types as PyArchInit
does (``modules/s3dgraphy/sync/paradata_edge_resolver.py``, branch ``Stratigraph_00001``) and names an edge by the
first rule of the Extended Matrix data model that matches it: the table (:data:`EDGE_RULES`) is a transcription of
the ``allowed_connections`` of ``s3Dgraphy_connections_datamodel.json`` 1.6.72 (:data:`DATA_MODEL`), matched in
the direction the row wrote it. An edge allowed only the other way round stays :data:`GENERIC`.
"""
from __future__ import annotations

from ..archaeo.proxies import is_virtual

#: The paradata codes of ``unita_tipo``, spelt as PyArchInit writes them.
PARADATA_TYPES = ("DOC", "Extractor", "Combinar", "property")

#: The kind of a paradata code, by its casefolded spelling.
KINDS = {"doc": "document", "extractor": "extractor", "combinar": "combiner", "combiner": "combiner",
         "property": "property"}

#: Old codes of virtual units, read as today's by this module only (:func:`..archaeo.proxies.is_virtual` keeps
#: its own list).
LEGACY_TYPES = {"USVA": "USVs", "USVB": "USVn", "USVC": "USVn", "USVc": "USVn"}

#: The Extended Matrix classes (with their bases) a code of ``unita_tipo`` stands for: PyArchInit's
#: ``_UT_TO_CLASSNAMES``. Any other code is a plain stratigraphic unit (:data:`UNIT_CLASSES`).
EM_CLASSES: dict[str, frozenset[str]] = {
    "DOC": frozenset({"DocumentNode", "ParadataNode", "Node"}),
    "Combinar": frozenset({"CombinerNode", "ParadataNode", "Node"}),
    "Combiner": frozenset({"CombinerNode", "ParadataNode", "Node"}),
    "Extractor": frozenset({"ExtractorNode", "ParadataNode", "Node"}),
    "property": frozenset({"PropertyNode", "ParadataNode", "Node"}),
    "Property": frozenset({"PropertyNode", "ParadataNode", "Node"}),
    "USD": frozenset({"DocumentaryStratigraphicUnit", "StratigraphicNode", "Node"}),
    "USVs": frozenset({"StructuralVirtualStratigraphicUnit", "StratigraphicNode", "Node"}),
    "USVn": frozenset({"NonStructuralVirtualStratigraphicUnit", "StratigraphicNode", "Node"}),
    "SF": frozenset({"SpecialFindUnit", "StratigraphicNode", "Node"}),
    "VSF": frozenset({"VirtualSpecialFindUnit", "StratigraphicNode", "Node"}),
    "RSF": frozenset({"ReusedSpecialFind", "StratigraphicNode", "Node"}),
    "US": frozenset({"StratigraphicUnit", "StratigraphicNode", "Node"}),
    "USM": frozenset({"StratigraphicUnit", "StratigraphicNode", "Node"}),
}
UNIT_CLASSES = frozenset({"StratigraphicUnit", "StratigraphicNode", "Node"})

#: The version of the connections data model the rules are transcribed from (s3dgraphy 1.6.0.dev197, the one
#: PyArchInit ``Stratigraph_00001`` pins).
DATA_MODEL = "1.6.72"

#: ``(edge type, source classes, target classes)`` in PyArchInit's priority order (``_CANDIDATE_ORDER``).
EDGE_RULES: tuple[tuple[str, frozenset[str], frozenset[str]], ...] = (
    ("extracted_from",
     frozenset({"ExtractorNode", "TranslationNode"}),
     frozenset({"DocumentNode", "AnnotationRegionNode", "StratigraphicNode", "PropertyNode", "LandscapeUnitNode"})),
    ("combines", frozenset({"CombinerNode"}), frozenset({"ExtractorNode"})),
    ("has_data_provenance", frozenset({"PropertyNode"}), frozenset({"ExtractorNode", "CombinerNode"})),
    ("has_property",
     frozenset({"StratigraphicNode", "DocumentNode", "RepresentationModelDocNode", "EpochNode", "GraphNode",
                "AuthorNode", "LocationNodeGroup", "LandscapeUnitNode", "FunctionalUnitNodeGroup",
                "ActivityNodeGroup", "TimeBranchNodeGroup", "HeritageValuationNode", "HeritageDeclarationEventNode",
                "SampleNode"}),
     frozenset({"PropertyNode"})),
    ("has_documentation",
     frozenset({"StratigraphicNode", "SpecialFindUnit", "VirtualStratigraphicUnit", "PropertyNode", "SampleNode"}),
     frozenset({"DocumentNode"})),
    ("has_visual_reference", frozenset({"PropertyNode"}), frozenset({"ResourceNode", "AnnotationRegionNode"})),
    ("is_part_of",
     frozenset({"SpecialFindUnit", "VirtualSpecialFindUnit", "SeriesOfVirtualSpecialFindUnit", "ReusedSpecialFind",
                "StratigraphicUnit", "DocumentaryStratigraphicUnit", "VirtualStratigraphicUnit",
                "FunctionalUnitNodeGroup"}),
     frozenset({"StratigraphicUnit", "DocumentaryStratigraphicUnit", "VirtualSpecialFindUnit",
                "SeriesOfVirtualSpecialFindUnit"})),
)

#: The edge no rule names.
GENERIC = "generic_connection"

#: The edges of the paradata chain (unit -> document or property -> extractor or combiner -> source).
REST_EDGES = ("has_documentation", "has_property", "has_data_provenance", "combines", "extracted_from")

_SPELLING = {kind: next(t for t in PARADATA_TYPES if KINDS[t.casefold()] == kind) for kind in set(KINDS.values())}


def canonical_type(tipo) -> str:
    """``tipo`` (a ``unita_tipo``) trimmed, an old virtual code as today's (:data:`LEGACY_TYPES`) and a paradata
    code, in any case, spelt as :data:`PARADATA_TYPES` spells its kind (``Combiner`` -> ``Combinar``)."""
    text = str(tipo or "").strip()
    kind = KINDS.get(text.casefold())
    if kind:
        return _SPELLING[kind]
    return LEGACY_TYPES.get(text, text)


def node_kind(tipo) -> str:
    """``document``, ``extractor``, ``combiner`` or ``property`` for a paradata code; ``hypothesis`` for a virtual
    unit (:func:`..archaeo.proxies.is_virtual` of the canonical type, the ``ser*`` codes too); ``unit`` otherwise."""
    kind = KINDS.get(str(tipo or "").strip().casefold())
    if kind:
        return kind
    return "hypothesis" if is_virtual({"unita_tipo": canonical_type(tipo)}) else "unit"


def em_classes(tipo) -> frozenset[str]:
    """The Extended Matrix classes of ``tipo`` (:data:`EM_CLASSES`; a plain stratigraphic unit for any other)."""
    return EM_CLASSES.get(canonical_type(tipo), UNIT_CLASSES)


def edge_type(source_tipo, target_tipo) -> str:
    """The edge from a row of type ``source_tipo`` to one of ``target_tipo``: the first of :data:`EDGE_RULES` that
    matches in this direction, never ``extracted_from`` toward a property (only the graph tells a reading from a
    provenance drawn backwards: PyArchInit's ``_solo_col_grafo``); :data:`GENERIC` when none does, also when only
    the reverse direction would match."""
    source, target = em_classes(source_tipo), em_classes(target_tipo)
    for name, sources, targets in EDGE_RULES:
        if name == "extracted_from" and "PropertyNode" in target:
            continue
        if source & sources and target & targets:
            return name
    return GENERIC
