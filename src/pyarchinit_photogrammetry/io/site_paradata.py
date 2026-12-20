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

import ast
import re
from collections import deque
from dataclasses import dataclass, field
from datetime import date

from ..archaeo.proxies import is_virtual
from .site_records import NO_ROW, SEVERAL, _type, spelt_type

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


# --- the paradata graph of a chunk (design 6.2 "Only the connected part", 7.1, 7.3) ---

#: The kinds of the paradata nodes, in the order their keys are numbered.
PARADATA_KINDS = ("document", "extractor", "combiner", "property")

OTHER_AREA = "other area"
UNREADABLE = "relations not readable"
LINK = "link"


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _code(value) -> str:
    return _text(value).casefold()


def is_paradata(row: dict) -> bool:
    """Whether ``row`` of ``us_table`` is a paradata node (a document, an extractor, a combiner or a property)."""
    return node_kind(row.get("unita_tipo")) in PARADATA_KINDS


def _twins(rows: list[dict]) -> set[int]:
    """The ids of the paradata rows whose (site, area, code) another paradata row shares: never a target nor a
    source, as no link can tell them apart."""
    seen: dict[tuple, list[dict]] = {}
    for r in rows:
        if is_paradata(r):
            seen.setdefault((_text(r.get("sito")), _text(r.get("area")), _code(r.get("us"))), []).append(r)
    return {id(r) for group in seen.values() if len(group) > 1 for r in group}


def _resolve(same: list[dict], row: dict, area: str) -> tuple[dict | None, str]:
    """:func:`resolve` among ``same``, the rows of the target's site with its code."""
    family = is_paradata(row)
    mine = [r for r in same if is_paradata(r) == family]
    other = [r for r in same if is_paradata(r) != family]
    here = [[r for r in group if _text(r.get("area")) == area] for group in (mine, other)]
    if any(here):
        steps, reason = here, ""
    else:
        steps, reason = [mine, other], OTHER_AREA
    for found in steps:
        if len(found) == 1:
            return found[0], reason
        if found:
            return None, SEVERAL
    return None, NO_ROW


def resolve(rows: list[dict], row: dict, code, area, site) -> tuple[dict | None, str]:
    """The row a ``>>`` / ``<<`` entry of ``row`` (``code``, ``area``, ``site``) names, and a note.

    The site and the area are the entry's, else ``row``'s; the code is compared trimmed and casefolded. Within that
    area the rows of ``row``'s family (paradata for a paradata row, units for a unit) come first, then the other
    family; when the area has no row of either, the rows of the site with that code in every area, ``row``'s
    family first, and the one found carries ``"other area"``. Exactly one row in a step gives it; several end the
    search (``"several rows"``, never a guess on a looser step); none at all gives ``"no row"``."""
    site, area, code = _text(site) or _text(row.get("sito")), _text(area) or _text(row.get("area")), _code(code)
    if not code:
        return None, NO_ROW
    same = [r for r in rows if _text(r.get("sito")) == site and _code(r.get("us")) == code]
    return _resolve(same, row, area)


def _label(row: dict) -> str:
    """``"<tipo> <us>"``: a paradata row with its type as :func:`canonical_type` spells it, a unit as the title of
    its record does (:func:`.site_records.spelt_type`, ``"USVs 101"``), so that a card shows one spelling."""
    tipo = canonical_type(row.get("unita_tipo")) if is_paradata(row) else spelt_type(row.get("unita_tipo"))
    return f"{tipo} {_text(row.get('us'))}"


def _readable(text) -> bool:
    """Whether a ``rapporti`` text that reads as PyArchInit's list (it starts with ``[``) is one: a broken list
    gives no link and is reported, not skipped in silence."""
    text = _text(text)
    if not text.startswith("["):
        return True
    try:
        return isinstance(ast.literal_eval(text), (list, tuple))
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return False


def _links(rows: list[dict]) -> tuple[list[tuple[int, int, str]], list[tuple[int, dict]]]:
    """:func:`edges`, the report entries with the id of the row that wrote them."""
    from ..pyarchinit.bridge import parse_relationships

    twins = _twins(rows)
    index: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        index.setdefault((_text(r.get("sito")), _code(r.get("us"))), []).append(r)
    out: dict[tuple[int, int, str], None] = {}
    report: list[tuple[int, dict]] = []
    for row in rows:
        if id(row) in twins:
            continue
        try:
            relations = parse_relationships(row.get("rapporti")) if _readable(row.get("rapporti")) else None
        except Exception:  # noqa: BLE001 - a broken text gives no link, never a failed site
            relations = None
        if relations is None:
            report.append((id(row), {"what": LINK, "label": _label(row), "reason": UNREADABLE}))
            continue
        for kind, code, area, site in relations:
            kind = _text(kind)
            if kind not in (">>", "<<") or not _text(code):
                continue
            site = _text(site) or _text(row.get("sito"))
            target, reason = _resolve(index.get((site, _code(code)), []), row,
                                      _text(area) or _text(row.get("area")))
            if reason:
                report.append((id(row), {"what": LINK, "label": f"{_label(row)} {kind} {_text(code)}",
                                         "reason": reason}))
            if target is None or target is row:
                continue
            source, target = (row, target) if kind == ">>" else (target, row)
            out[(id(source), id(target), edge_type(source.get("unita_tipo"), target.get("unita_tipo")))] = None
    return list(out), report


def edges(rows: list[dict]) -> tuple[list[tuple[int, int, str]], list[dict]]:
    """The paradata links written in ``rows`` (``rapporti`` entries ``>>``, row -> target, and ``<<``, target ->
    row; :func:`resolve`), as ``(id(source), id(target), edge type)`` (:func:`edge_type`, in the direction of the
    link), each once, and the report: ``{"what": "link", "label": "<tipo> <us> >> <code>", "reason"}`` for every
    link with no row, with several, or found in another area. The ordinary relations are not links. Paradata rows
    that share their site, area and code are never sources (nor targets: :func:`resolve` finds them both)."""
    found, report = _links(rows)
    return found, [entry for _id, entry in report]


@dataclass
class ChunkParadata:
    """The paradata of the published units of a chunk (:func:`chunk_paradata`): ``nodes`` (key -> ``{"kind",
    "label", "record", "media"}``), ``edges`` (``[from, to, type]``), ``rests_on`` (document key -> the keys of
    the hypotheses resting on it), ``records`` (paradata key -> record, as ``records.json`` holds them),
    ``media_of`` (key of a node with a record -> ``id_us``, whose attachments are read), ``generic`` (the ``generic_connection``
    edges kept), ``report`` and ``kept_rows`` (the ``id()`` of the paradata rows kept: what is left out is counted
    from them)."""
    nodes: dict
    edges: list[list[str]]
    rests_on: dict[str, list[str]]
    records: dict[str, dict]
    media_of: dict[str, int] = field(default_factory=dict)
    generic: int = 0
    report: list[dict] = field(default_factory=list)
    kept_rows: frozenset[int] = frozenset()


def _follows(edge: str, source: dict, target: dict) -> bool:
    """Whether the walk goes along ``edge`` from ``source`` to ``target``: a typed edge with a paradata end, a
    generic one between two paradata rows."""
    if edge == GENERIC:
        return is_paradata(source) and is_paradata(target)
    return is_paradata(source) or is_paradata(target)


def chunk_paradata(records, rows: list[dict], *, frame, dz, fixed, usm_heights, people, scrub,
                   held_sites: frozenset[str] = frozenset()) -> ChunkParadata | None:
    """The part of the paradata of ``rows`` connected to the units of a chunk that have a record (``records``,
    :class:`.site_records.ChunkRecords`), or None when no paradata row is connected.

    The walk starts from those units and goes forward along the links (:func:`edges`) it :func:`_follows`; a unit
    or a hypothesis reached is an end, never left (a document never comes in through a unit, design 6.2): an
    unpublished one becomes a node ``x1``, ``x2``... with no record, no attachments, no links of its own in the
    report and no place in ``rests_on``. A link drawn backwards (``D.1 >> E.1``) stays generic, as PyArchInit
    leaves it, and is not walked against its direction. The paradata rows of a site in ``held_sites``
    (an embargo) are never reached. An edge is kept when both its ends are and one is a paradata row. The paradata
    rows kept get the keys ``p1``, ``p2``... in the order (site, area, kind - documents, extractors, combiners,
    properties -, code) and records built as the units' (``frame``, ``dz``, ``fixed``, ``usm_heights``,
    ``people``, ``scrub``: :func:`.site_records.chunk_records`) with no relations. ``rests_on``: for every
    document kept, the published hypotheses that reach it forward along :data:`REST_EDGES` only, through no other
    unit or hypothesis."""
    from .site_records import _natural, _record, field_value, published_columns

    scrub = scrub or (lambda text: text)
    held = {_text(s) for s in held_sites}
    by_id = {id(r): r for r in rows}
    found, link_report = _links(rows)
    out_of: dict[int, list[tuple[int, str]]] = {}
    for s, t, e in found:
        out_of.setdefault(s, []).append((t, e))

    def blocked(r: dict) -> bool:
        return is_paradata(r) and _text(r.get("sito")) in held

    published = {id(r): key for key, r in records.rows.items()}
    kept: dict[int, dict] = {id(r): r for r in records.rows.values()}
    todo = deque(kept)
    while todo:
        here = kept[todo.popleft()]
        for t, e in out_of.get(id(here), []):
            target = by_id[t]
            if t in kept or blocked(target) or not _follows(e, here, target):
                continue
            kept[t] = target
            if is_paradata(target):  # a unit or a hypothesis reached is an end
                todo.append(t)
    if not any(is_paradata(r) for r in kept.values()):
        return None

    order = {k: n for n, k in enumerate(PARADATA_KINDS)}

    def place(r: dict) -> tuple:
        return _text(r.get("sito")), _text(r.get("area"))

    paradata = sorted((r for r in kept.values() if is_paradata(r)),
                      key=lambda r: (*place(r), order[node_kind(r.get("unita_tipo"))],
                                     _natural(_text(r.get("us")))))
    others = sorted((r for i, r in kept.items() if not is_paradata(r) and i not in published),
                    key=lambda r: (*place(r), _type(r.get("unita_tipo")), _natural(_text(r.get("us")))))
    key_of = dict(published)
    key_of.update({id(r): f"p{n}" for n, r in enumerate(paradata, 1)})
    key_of.update({id(r): f"x{n}" for n, r in enumerate(others, 1)})

    nodes: dict[str, dict] = {}
    media_of: dict[str, int] = {}
    for r in sorted(kept.values(), key=lambda r: _natural(key_of[id(r)])):
        key = key_of[id(r)]
        has_record = id(r) in published or is_paradata(r)
        nodes[key] = {"kind": node_kind(r.get("unita_tipo")), "label": scrub(_label(r)),
                      "record": key if has_record else None, "media": []}
        if not has_record:
            continue  # an unpublished unit: no card holds its attachments, they are never published
        try:
            media_of[key] = int(r.get("id_us"))
        except (TypeError, ValueError):
            pass

    kept_edges = [[key_of[s], key_of[t], e] for s, t, e in found
                  if s in kept and t in kept and (is_paradata(by_id[s]) or is_paradata(by_id[t]))]
    kept_edges.sort(key=lambda x: (_natural(x[0]), _natural(x[1]), x[2]))

    forward: dict[str, list[str]] = {}
    for s, t, e in kept_edges:
        if e in REST_EDGES:
            forward.setdefault(s, []).append(t)
    rests_on: dict[str, list[str]] = {key_of[id(r)]: [] for r in paradata
                                      if node_kind(r.get("unita_tipo")) == "document"}
    for start, node in nodes.items():
        if node["kind"] != "hypothesis" or node["record"] is None:
            continue  # an unpublished hypothesis rests on nothing the site shows
        seen, todo_keys = {start}, [start]
        while todo_keys:
            here_key = todo_keys.pop()
            for t in forward.get(here_key, []):
                if t in seen:
                    continue
                seen.add(t)
                if t in rests_on and start not in rests_on[t]:
                    rests_on[t].append(start)
                if nodes[t]["kind"] not in ("unit", "hypothesis"):
                    todo_keys.append(t)
    for key in rests_on:
        rests_on[key].sort(key=_natural)

    columns = published_columns(people)
    paradata_records = {}
    for r in paradata:
        definition = field_value("d_stratigrafica", r.get("d_stratigrafica"), scrub)
        title = _label(r) + (f" - {definition}" if definition not in (None, "") else "")
        paradata_records[key_of[id(r)]] = {
            "title": scrub(title),
            "groups": _record(r, columns, frame=frame, dz=dz, fixed=fixed, usm_heights=usm_heights, scrub=scrub),
            "relations": []}
    walked = {i for i, r in kept.items() if i in published or is_paradata(r)}  # an x node is never walked
    report = [entry for writer, entry in link_report if writer in walked]
    return ChunkParadata(nodes=nodes, edges=kept_edges, rests_on=rests_on, records=paradata_records,
                         media_of=media_of, generic=sum(1 for e in kept_edges if e[2] == GENERIC), report=report,
                         kept_rows=frozenset(id(r) for r in paradata))


# ---------------------------------------------------------------- site-level paradata: licence, embargo, authors
#: The problem of a store, or of a set of sites, that carries more than one licence.
SEVERAL_LICENCES = "several licences"
#: How the problem of a store that is there but cannot be read begins (the reason follows).
STORE_UNREADABLE = "paradata store unreadable"


@dataclass(frozen=True)
class SiteParadata:
    """The site-level paradata of one PyArchInit site, as :mod:`..pyarchinit.paradata_store` reads them.

    ``licence`` is ``{"spdx", "url"}`` (the url as written), ``embargoes`` the until date of each embargo as
    written (``""`` when none was), ``authors`` the names of the authors. ``problem`` says why the store could not
    be placed or read, or that it holds several licences; ``held`` marks a store that could not be placed or read:
    the site is then held back as if under embargo.
    """

    licence: dict | None = None
    embargoes: tuple[str, ...] = ()
    authors: tuple[str, ...] = ()
    problem: str = ""
    held: bool = False

    @property
    def embargo(self) -> str | None:
        """The latest until date (``YYYY-MM-DD``); None without embargoes or when any until date is missing or
        unreadable (the site is then held with no date to show)."""
        dates = [_iso_date(t) for t in self.embargoes]
        if not dates or None in dates:
            return None
        return max(dates).isoformat()


@dataclass
class ParadataSource:
    """What PyArchInit gives a published site beyond its records (``PyArchInit.paradata_source``).

    ``media``: ``id_us`` -> the raw attachments of the unit, ``{"id_media", "filepath", "filetype", "mediatype",
    "descrizione", "original", "resize", "thumb", "remote"}`` (paths on this computer or None); ``sites``: site ->
    its :class:`SiteParadata` (None without a store); ``today``: the date the embargoes are read against;
    ``problems``: what could not be read, for the report (``"attachments not readable: <reason>"`` on a database
    without the media tables: the site is built without attachments; ``"attachment not readable: <reason>"`` for each
    attachment whose files the system refused to look at: that one left out).
    """

    media: dict[int, list[dict]] = field(default_factory=dict)
    sites: dict[str, SiteParadata | None] = field(default_factory=dict)
    today: date = field(default_factory=date.today)
    problems: list[str] = field(default_factory=list)


def _iso_date(text) -> date | None:
    """A ``YYYY-MM-DD`` date, strictly (the same answer on every Python: 3.11 would also read ``20010101``)."""
    text = str(text).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def embargo_in_force(sp: SiteParadata | None, today) -> bool:
    """True when the site is held (its store could not be placed or read) or when any of its embargoes has an
    until date that is missing, unreadable or after ``today``. No store (None) holds nothing."""
    if sp is None:
        return False
    if sp.held:
        return True
    for text in sp.embargoes:
        until = _iso_date(text)
        if until is None or until > today:
            return True
    return False


def licence_of(sps: list[SiteParadata]) -> tuple[dict | None, str]:
    """The one licence of the sites (``{"spdx", "url"}``) and ``""``, or ``(None, SEVERAL_LICENCES)``.

    Sites without a licence do not count; a site whose store holds several licences gives
    :data:`SEVERAL_LICENCES`. The url is kept only when it starts with ``https://``: it is the only link a site page
    carries from the paradata.
    """
    found: dict[str, str] = {}
    for sp in sps:
        if sp is None:
            continue
        if sp.problem == SEVERAL_LICENCES:
            return None, SEVERAL_LICENCES
        if not sp.licence or not sp.licence.get("spdx"):
            continue
        url = str(sp.licence.get("url") or "")
        url = url if re.match(r"^https://", url) else ""
        spdx = str(sp.licence["spdx"])
        if found.setdefault(spdx, url) == "" and url:
            found[spdx] = url
    if len(found) > 1:
        return None, SEVERAL_LICENCES
    if not found:
        return None, ""
    spdx, url = next(iter(found.items()))
    return {"spdx": spdx, "url": url}, ""
