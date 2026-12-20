"""One IFC 4.3 file for the whole project: the single IFC writer of the program and the host of the plugins.

Every IFC the program writes - the project file (*File > Esporta > IFC del progetto*, ``ppg ifc-project``), the IFC of
one chunk (:func:`.ifc.export_chunk_ifc`), that of the unit proxies (:func:`.ifc.export_proxies_ifc`) and the
standalone files of the plugins - is built here, in ``IFC4X3_ADD2``:

* one ``IfcProject`` (SI metres, contexts ``Model/Body``, ``Model/Axis``, ``Model/Box``, ``Plan/Annotation``), one
  ``IfcSite``, one origin for the whole file (the floor of the minimum of what the chosen chunks hold) and one
  ``IfcMapConversion`` + ``IfcProjectedCRS`` when the system is not local;
* ``IfcBuilding`` containers for standing structures, made only when a contributor asks for one
  (:meth:`ProjectIfc.structure`), and one ``IfcSpatialZone`` per excavation area that has units, the units referenced
  in it (:meth:`ProjectIfc.zone`);
* every placement relative to that of its container;
* stable GlobalIds (:func:`stable_global_id`, a UUID 5 in :data:`SUITE_NAMESPACE`, the namespace the plugins already
  use), so that an export made again replaces the elements of the previous one in a BIM tool; the relationships, the
  property sets and the groups get ids derived from their owners.

**Plugins** add their elements through ``context.add_ifc_contributions(provider, stage=...)``
(:mod:`..plugins.api`, ``Context.ifc_hook`` 1): ``provider(chunk, ifc)`` is called for every chunk in the file,
``ifc`` a :class:`ProjectIfc`. The stages (:data:`STAGES`) come in the order in which hosts become available:

1. the program, before: the skeleton, the survey models, the spot heights;
2. ``"elements"``: surveyed building elements others can be hosted on (walls);
3. ``"surfaces"``: things on the faces of walls (with whole-face stand-ins when no wall exists);
4. ``"openings"``: voids and fillings that need a wall;
5. the program, after: the stratigraphic units (those not registered by a contributor), groups, materials, relations.

Within a stage the plugins come in name order. Each call runs in a transaction of the file: a provider that raises is
undone (nothing of it stays in the file, the registries are put back) and noted in the report; the text of its error
goes to the log only. One GlobalId is one element: :meth:`ProjectIfc.create` refuses an id already in the file
(:class:`Taken`); a contributor looks first (:meth:`ProjectIfc.element`, :meth:`ProjectIfc.wall_for`) and writes a
stand-in only when nothing is there.

Every file is checked with ``ifcopenshell.validate`` (schema and WHERE rules) before it is reported as written.
"""
from __future__ import annotations

import contextlib
import json
import locale
import logging
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from ..archaeo.proxies import number_text as _text
from ..core import crs as crs_mod

log = logging.getLogger("pyarchinit_photogrammetry")

SCHEMA = "IFC4X3_ADD2"
HOOK = 1  # the form of add_ifc_contributions (Context.ifc_hook)
STAGES = ("elements", "surfaces", "openings")
#: The namespace of the stable GlobalIds of the program and of its plugins (the same one Masonry, Conservation and
#: Shipwreck used on their own before 2.2: their ids do not change).
SUITE_NAMESPACE = uuid.UUID("6f1c2b0e-5a1d-4c8e-9b7a-3d2e1f0c9b8a")
SURVEY_FACES = 500_000  # triangles of a survey model per chunk, by default (several full meshes make gigabytes)
STRUCTURES = "Strutture"  # the name of the default IfcBuilding
ZONE_TYPE = "Area di scavo"
UNIT_MODES = ("auto", "proxies", "surfaces", "none")
#: plugins that wrote IFC files before the hook: listed in the report when they add nothing to the project file
KNOWN_IFC_PLUGINS = frozenset({"architecture", "conservation", "masonry", "shipwreck"})

PSET_US = "PyArchInit_US"
VIRTUAL_METHOD = "pyarchinit-photogrammetry: ipotesi ricostruttiva (non misurata)"  # quantities of a hypothesis
QTO_US = "PyArchInit_US_Quantities"
PSET_SURVEY = "PyArchInit_Photogrammetry"
PSET_QUOTA = "PyArchInit_Quota"
PSET_SOURCE = "PyArchInit_Source"
PSET_STAND_IN = "PyArchInit_StandIn"
#: the names of the sets before 2.2 (``Pset_`` and ``Qto_`` are reserved for buildingSMART's own sets)
RENAMED = {"Pset_PyArchInit_US": PSET_US, "Qto_PyArchInit_US": QTO_US, "Pset_Photogrammetry": PSET_SURVEY,
           "Pset_PyArchInit_Quota": PSET_QUOTA, "Pset_PyArchInit_Element": "PyArchInit_Element",
           "Qto_PyArchInit_Element": "PyArchInit_Element_Quantities", "Pset_PyArchInit_Masonry": "PyArchInit_Masonry",
           "Pset_PyArchInit_Conservation": "PyArchInit_Conservation"}

QTO_UNITS = {"NetVolume": "IfcQuantityVolume", "GrossVolume": "IfcQuantityVolume", "GrossArea": "IfcQuantityArea",
             "NetArea": "IfcQuantityArea", "Height": "IfcQuantityLength", "TopElevationMax": "IfcQuantityLength",
             "TopElevationMin": "IfcQuantityLength", "BottomElevationMin": "IfcQuantityLength"}
_GID = re.compile(r"^[0-9A-Za-z_$]{22}$")


class Taken(ValueError):
    """A GlobalId already in the file: one GlobalId is one element (look it up with :meth:`ProjectIfc.element`)."""


def _require():
    try:
        import ifcopenshell  # noqa: F401
        import ifcopenshell.api  # noqa: F401
    except ImportError as e:  # pragma: no cover
        raise ImportError("IFC export needs ifcopenshell: pip install 'pyarchinit-photogrammetry[bim]'") from e


def stable_global_id(*parts) -> str:
    """The IFC GlobalId of the parts joined by ``/``: a UUID 5 in :data:`SUITE_NAMESPACE`, compressed (22
    characters). The same parts give the same id in every export, in the program and in its plugins."""
    import ifcopenshell.guid

    return ifcopenshell.guid.compress(uuid.uuid5(SUITE_NAMESPACE, "/".join(str(p) for p in parts)).hex)


def node_global_id(node_uuid) -> str | None:
    """The GlobalId of a unit from the ``node_uuid`` of its US form (the same UUID in the 22 characters of IFC), None
    when it is not a UUID."""
    _require()
    import ifcopenshell.guid

    try:
        return ifcopenshell.guid.compress(uuid.UUID(str(node_uuid).strip()).hex)
    except (TypeError, ValueError, AttributeError):
        return None


@contextlib.contextmanager
def c_numbers():
    """Numbers read and written with a decimal point while IfcOpenShell works: Qt sets the system's ``LC_NUMERIC``
    (a decimal comma in Italian) and IfcOpenShell would then read "1.5" as 1."""
    try:
        old = locale.setlocale(locale.LC_NUMERIC)
    except locale.Error:  # pragma: no cover
        old = None
    try:
        locale.setlocale(locale.LC_NUMERIC, "C")
        yield
    finally:
        if old is not None:
            try:
                locale.setlocale(locale.LC_NUMERIC, old)
            except locale.Error:  # pragma: no cover
                pass


def plain(v):
    """A value a property set takes: text, number, boolean (numpy scalars as numbers, the rest as text)."""
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, np.generic):
        return v.item()
    return str(v)


# ---------------------------------------------------------------------------------------------- the contributors
@dataclass(eq=False)
class Contribution:
    """A provider registered by a plugin (:func:`register`)."""

    owner: str
    stage: str
    provider: Callable
    version: str = ""

    @property
    def writer(self) -> str:
        return f"{self.owner} {self.version}".strip()


_contributions: list[Contribution] = []


def register(provider: Callable, owner: str = "", stage: str = "elements", version: str = "") -> Contribution:
    """``provider(chunk, ifc)`` called for every chunk of every project IFC written from now on, at ``stage`` (one of
    :data:`STAGES`); ``owner``: the name of the plugin. Returns the entry, for :func:`unregister`."""
    if stage not in STAGES:
        raise ValueError(f"stage: one of {', '.join(STAGES)}")
    if not callable(provider):
        raise TypeError("the provider must be callable as provider(chunk, ifc)")
    owner = str(owner or getattr(provider, "__module__", "") or "plugin")
    entry = Contribution(owner, stage, provider, str(version or ""))
    _contributions.append(entry)
    return entry


def unregister(entry) -> None:
    _contributions[:] = [c for c in _contributions if c is not entry]


def contributions() -> list[Contribution]:
    """The registered providers in the order they run: by stage, then by plugin name."""
    return _ordered(_contributions)


def _ordered(items) -> list[Contribution]:
    out = []
    for c in items:
        if not isinstance(c, Contribution):  # (owner, stage, provider) given by hand
            c = Contribution(*c)
        out.append(c)
    return sorted(out, key=lambda c: (STAGES.index(c.stage), c.owner))


def silent_plugins(plugins, contributors) -> list[str]:
    """Active plugins that write IFC on their own (a known one, or an exporter to ``.ifc``) but gave no provider:
    an older version, to be updated to add to the project file."""
    if plugins is None:
        return []
    infos = getattr(plugins, "plugins", plugins)
    given = {c.owner for c in contributors}
    out = []
    for info in infos or []:
        if not getattr(info, "active", False) or info.name in given:
            continue
        ctx = getattr(info, "context", None)
        exporters = getattr(getattr(ctx, "contributions", None), "exporters", []) or []
        writes_ifc = info.name in KNOWN_IFC_PLUGINS or any(
            str(getattr(e, "suffix", "")).lower().lstrip(".") == "ifc" for e in exporters)
        if writes_ifc:
            out.append(info.name)
    return sorted(out)


# ---------------------------------------------------------------------------------------------- the report
@dataclass
class Report:
    """What an export wrote: per writer the elements, the stand-ins, the chunks left out, the plugins that failed or
    gave nothing, the notes and the errors of the validation."""

    path: Path | None = None
    schema: str = SCHEMA
    chunks: list = field(default_factory=list)  # labels of the chunks in the file
    left_out: list = field(default_factory=list)  # (label, reason)
    writers: dict = field(default_factory=dict)  # writer -> elements written
    contributors: list = field(default_factory=list)  # plugins that added something
    stand_ins: list = field(default_factory=list)  # {"global_id", "name", "writer", "reason"}
    failed: list = field(default_factory=list)  # (plugin, chunk label)
    silent: list = field(default_factory=list)  # plugins without the hook (older versions)
    notes: list = field(default_factory=list)
    errors: list = field(default_factory=list)  # of ifcopenshell.validate

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict:
        return {"path": str(self.path) if self.path else None, "schema": self.schema, "chunks": list(self.chunks),
                "left_out": [list(x) for x in self.left_out], "writers": dict(self.writers),
                "contributors": list(self.contributors), "stand_ins": list(self.stand_ins),
                "failed": [list(x) for x in self.failed], "silent": list(self.silent), "notes": list(self.notes),
                "errors": list(self.errors)}

    def write_json(self, path=None) -> Path:
        path = Path(path) if path else Path(str(self.path) + ".json")
        data = {**self.as_dict(), "path": Path(self.path).name if self.path else None}  # it goes with the IFC
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def text(self, language: str = "it") -> str:
        """The report in a few lines, for the user."""
        it = language != "en"
        lines = []
        for w, n in sorted(self.writers.items()):
            lines.append((f"{w}: {n} elementi" if it else f"{w}: {n} elements"))
        if self.stand_ins:
            lines.append((f"Elementi sostitutivi: {len(self.stand_ins)}" if it else
                          f"Stand-ins: {len(self.stand_ins)}"))
        lines += list(dict.fromkeys(self.notes))  # chunks left out, plugins failed or silent: said once, in the notes
        if self.errors:
            lines.append((f"Validazione: {len(self.errors)} errori" if it else
                          f"Validation: {len(self.errors)} errors"))
        return "\n".join(lines)


def validate(model) -> list[str]:
    """The errors ``ifcopenshell.validate`` finds in ``model`` (a file or a path): schema, WHERE rules, GlobalIds."""
    import ifcopenshell.validate

    class _Collect(logging.Handler):
        def __init__(self):
            super().__init__()
            self.messages = []

        def emit(self, record):
            self.messages.append(record.getMessage())

    handler = _Collect()
    logger = logging.getLogger(f"pyarchinit_photogrammetry.ifc_validate.{id(handler)}")
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    try:
        with c_numbers():
            ifcopenshell.validate.validate(model, logger, express_rules=True)
    finally:
        logger.removeHandler(handler)
    return [str(m) for m in handler.messages]


# ---------------------------------------------------------------------------------------------- the host
@dataclass
class Wall:
    """A wall registered with its slab (:meth:`ProjectIfc.register_wall`)."""

    entity: object
    origin: np.ndarray
    u: np.ndarray
    v: np.ndarray
    into: np.ndarray
    thickness: float
    outline: object  # shapely geometry in (u, v), or None: unbounded
    stand_in: bool = False
    writer: str = ""
    depth: float | None = None  # the real depth when known (a one-sided wall given a nominal thickness)
    hull: object = None  # the outline's convex hull: a door reaching the ground is a notch, not a hole

    @property
    def reach(self) -> float:
        """How far behind its face the wall goes: its real depth when known; else, for a wall that may be thinner
        than it is (surveyed on one face), up to twice the thickness given."""
        if self.depth is not None:
            return max(self.thickness, self.depth)
        return 2.0 * self.thickness


class ProjectIfc:
    """The IFC file being written and what a contributor uses to add to it (see the module docstring).

    ``file``, ``schema``; ``origin`` (world, the file's 0), ``crs``, ``local``; ``to_file(points)``; ``contexts``;
    ``site``, ``structure(name)``, ``zone(area)``; ``placement(...)``; ``global_id(*parts)``,
    ``unit_global_id(tipo, us, area)``; ``create(...)``, ``element(gid)``, ``fix(entity, gid)``;
    ``register_wall``/``wall_for``,
    ``register_unit``/``unit``; ``pset``, ``quantities``, ``style``, ``material``, ``group``, ``add_mesh``;
    ``options``, ``language``, ``note(text)``; ``chunk`` and ``writer`` of the call in progress."""

    Taken = Taken

    def __init__(self, name: str = "Rilievo", crs: str | None = None, origin=None, site: str | None = None,
                 options: dict | None = None, language: str = "it", us_records: dict | None = None,
                 report: Report | None = None):
        _require()
        import ifcopenshell
        import ifcopenshell.api.aggregate
        import ifcopenshell.api.context
        import ifcopenshell.api.georeference
        import ifcopenshell.api.root
        import ifcopenshell.api.unit

        from .. import __version__

        self.options = dict(options or {})
        self.options.setdefault("plugins", {})
        self.language = language
        self.crs = crs
        self.local = crs_mod.is_local(crs)
        self.origin = np.zeros(3) if origin is None else np.asarray(origin, float).reshape(3)
        self.report = report if report is not None else Report()
        self.us_records = us_records or {}
        self._records = Records(us_records)
        self.chunk = None
        self.writer = "program"
        self._fixed: set[str] = set()  # GlobalIds given on purpose by the host
        self._derived: set[int] = set()  # step ids of what the host's helpers made: their GlobalIds derived at the end
        self._fixed_ids: set[int] = set()  # step ids given an id by fix() during the provider call
        self._site_inv = np.eye(4)  # file -> site frame (the site sits at the origin in a LOCAL file)
        self._units: dict = {}  # (tipo, us, area) -> (entity, writer)
        self._walls: dict = {}  # GlobalId -> [Wall]: one slab per facet of the wall
        self._cache: dict = {"structures": {}, "zones": {}, "materials": {}, "groups": {}, "styles": {}}
        self._counts: dict = {}
        self._stand_ins: list = []
        self._notes: list = []

        f = self.file = ifcopenshell.file(schema=SCHEMA)
        self.schema = SCHEMA
        try:
            f.header.file_name.originating_system = f"pyarchinit-photogrammetry {__version__}"
            f.header.file_name.preprocessor_version = f"IfcOpenShell {ifcopenshell.version}"
        except Exception:  # pragma: no cover - an older header API
            pass
        self.project = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name=name or "Rilievo")
        self._fix(self.project, stable_global_id("project", name or "Rilievo"))
        ifcopenshell.api.unit.assign_unit(f, length={"is_metric": True, "raw": "METERS"},
                                          area={"is_metric": True, "raw": "METERS"},
                                          volume={"is_metric": True, "raw": "METERS"})
        angle = f.createIfcSIUnit(None, "PLANEANGLEUNIT", None, "RADIAN")
        assignment = f.by_type("IfcUnitAssignment")[0]
        assignment.Units = tuple(assignment.Units) + (angle,)
        model = ifcopenshell.api.context.add_context(f, context_type="Model")
        plan = ifcopenshell.api.context.add_context(f, context_type="Plan")
        self.contexts = {
            "Body": ifcopenshell.api.context.add_context(f, context_type="Model", context_identifier="Body",
                                                         target_view="MODEL_VIEW", parent=model),
            "Axis": ifcopenshell.api.context.add_context(f, context_type="Model", context_identifier="Axis",
                                                         target_view="GRAPH_VIEW", parent=model),
            "Box": ifcopenshell.api.context.add_context(f, context_type="Model", context_identifier="Box",
                                                        target_view="MODEL_VIEW", parent=model),
            "Annotation": ifcopenshell.api.context.add_context(f, context_type="Model",
                                                               context_identifier="Annotation",
                                                               target_view="MODEL_VIEW", parent=model),
            "Plan": ifcopenshell.api.context.add_context(f, context_type="Plan", context_identifier="Annotation",
                                                         target_view="PLAN_VIEW", parent=plan)}
        if not self.local:
            ifcopenshell.api.georeference.add_georeferencing(f)
            # a compound system (heights above a geoid, EPSG:7792+3855): the projected system of its plan and the
            # vertical datum of its heights, as IFC names them
            epsg, vertical = crs_mod.epsg_code(crs), crs_mod.vertical_part(crs)
            ifcopenshell.api.georeference.edit_georeferencing(
                f, projected_crs={"Name": f"EPSG:{epsg}" if epsg else str(crs_mod.horizontal(crs)),
                                  **({"VerticalDatum": vertical} if vertical else {})},
                coordinate_operation={"Eastings": float(self.origin[0]), "Northings": float(self.origin[1]),
                                      "OrthogonalHeight": float(self.origin[2]), "XAxisAbscissa": 1.0,
                                      "XAxisOrdinate": 0.0, "Scale": 1.0})
        site_name = site or name or "Sito"
        self.site = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSite", name=site_name)
        self._fix(self.site, stable_global_id("site", site_name))
        # georeferenced: the site at 0 and the origin in the map conversion; LOCAL: no conversion, the site placed at
        # the origin, so that every file of the same frame (a plugin's own, the project's) overlays
        at = self.origin if self.local else np.zeros(3)
        self.site.ObjectPlacement = f.createIfcLocalPlacement(None, self._axis(at))
        self._site_inv = np.eye(4)
        self._site_inv[:3, 3] = -at
        with self._helper():
            ifcopenshell.api.aggregate.assign_object(f, products=[self.site], relating_object=self.project)

    # ------------------------------------------------------------------ coordinates and placements
    def to_file(self, points) -> np.ndarray:
        """World coordinates -> coordinates in the site's frame (minus :attr:`origin`), float64, the shape kept."""
        p = np.asarray(points, float)
        return p - self.origin

    def _axis(self, location, x_axis=None, z_axis=None):
        f = self.file
        loc = f.createIfcCartesianPoint(tuple(float(c) for c in location))
        z = f.createIfcDirection(tuple(float(c) for c in z_axis)) if z_axis is not None else None
        x = f.createIfcDirection(tuple(float(c) for c in x_axis)) if x_axis is not None else None
        return f.createIfcAxis2Placement3D(loc, z, x)

    def _matrix(self, product) -> np.ndarray:
        """The 4x4 placement of ``product`` in file coordinates (identity without one)."""
        placement = getattr(product, "ObjectPlacement", None) if product is not None else None
        if placement is None:
            return np.eye(4)
        import ifcopenshell.util.placement

        return self._site_inv @ np.asarray(ifcopenshell.util.placement.get_local_placement(placement), float)

    def placement(self, origin=None, x_axis=None, z_axis=None, container=None):
        """An ``IfcLocalPlacement`` at ``origin`` (world coordinates; the container's origin when None) with the axes
        ``x_axis``/``z_axis`` (world directions), relative to the placement of ``container`` (the site when None:
        a building, a zone, or an element the new one is part of)."""
        container = self.site if container is None or container is False else container
        m = self._matrix(container)
        inv = np.linalg.inv(m)
        if origin is None:
            local = np.zeros(3)
        else:
            local = (inv @ np.append(self.to_file(origin), 1.0))[:3]
        rot = inv[:3, :3]
        if x_axis is not None and z_axis is None:  # IFC wants both or neither: the z of the world
            z_axis = (0.0, 0.0, 1.0)
        x = None if x_axis is None else _unit(rot @ np.asarray(x_axis, float))
        z = None if z_axis is None else _unit(rot @ np.asarray(z_axis, float))
        if x is not None and z is not None:  # IFC wants them orthogonal
            x = _unit(x - (x @ z) * z)
        rel = getattr(container, "ObjectPlacement", None)
        return self.file.createIfcLocalPlacement(rel, self._axis(local, x, z))

    def to_local(self, entity, points) -> np.ndarray:
        """World points in the coordinates of ``entity``'s placement (those of its representation)."""
        p = self.to_file(points).reshape(-1, 3)
        inv = np.linalg.inv(self._matrix(entity))
        return (p @ inv[:3, :3].T + inv[:3, 3]).reshape(np.shape(points))

    # ------------------------------------------------------------------ ids
    def global_id(self, *parts) -> str:
        """The suite's stable id of the parts (:func:`stable_global_id`)."""
        return stable_global_id(*parts)

    def unit_global_id(self, tipo, us, area=None) -> str | None:
        """The GlobalId of the unit from the ``node_uuid`` of its US form, None when the form has none."""
        rec = self._records.get(us, area, tipo)
        return node_global_id(rec.get("node_uuid")) if rec else None

    def _fix(self, entity, gid: str) -> None:
        entity.GlobalId = gid
        self._fixed.add(gid)
        self._fixed_ids.add(entity.id())
        self._derived.discard(entity.id())

    def fix(self, entity, gid: str) -> None:
        """Give ``entity`` (made by the plugin with IfcOpenShell) the GlobalId ``gid``, kept as it is when the file is
        written. Raises :class:`Taken` when another entity holds it. A GlobalId the plugin sets by itself is kept as
        well; only what the host's helpers make gets an id derived from its owners."""
        if not gid or not _GID.match(str(gid)):
            raise ValueError(f"not an IFC GlobalId: {gid!r}")
        other = self.element(gid)
        if other is not None and other != entity:
            raise Taken(gid)
        self._fix(entity, gid)

    @contextlib.contextmanager
    def _helper(self):
        """What is made inside is the host's: its GlobalIds are derived from their owners when the file is written."""
        before = self.file.get_max_id()
        try:
            yield
        finally:
            for i in range(before + 1, self.file.get_max_id() + 1):
                try:
                    e = self.file.by_id(i)
                except RuntimeError:
                    continue
                if e.is_a("IfcRoot") and e.GlobalId not in self._fixed:
                    self._derived.add(i)

    def element(self, gid: str):
        """The entity of the GlobalId ``gid`` in the file, or None."""
        if not gid:
            return None
        try:
            return self.file.by_guid(gid)
        except RuntimeError:
            return None

    # ------------------------------------------------------------------ containers
    def structure(self, name: str | None = None):
        """An ``IfcBuilding`` (no storeys) for standing structures, aggregated in the site, made the first time it is
        asked for: :data:`STRUCTURES` when ``name`` is None, one per name otherwise (one per building or tower)."""
        import ifcopenshell.api.aggregate
        import ifcopenshell.api.root

        key = name or STRUCTURES
        b = self._cache["structures"].get(key)
        if b is None:
            b = ifcopenshell.api.root.create_entity(self.file, ifc_class="IfcBuilding", name=key)
            self._fix(b, stable_global_id("structure", key))
            b.ObjectPlacement = self.placement(container=self.site)
            with self._helper():
                ifcopenshell.api.aggregate.assign_object(self.file, products=[b], relating_object=self.site)
            self._cache["structures"][key] = b
        return b

    def zone(self, area):
        """The ``IfcSpatialZone`` of the excavation area ``area`` (USERDEFINED, ObjectType "Area di scavo"),
        referenced in the site; made the first time. Units are referenced in it, never contained."""
        import ifcopenshell.api.root
        import ifcopenshell.api.spatial

        key = str(area)
        z = self._cache["zones"].get(key)
        if z is None:
            z = ifcopenshell.api.root.create_entity(self.file, ifc_class="IfcSpatialZone", name=f"Area {key}",
                                                    predefined_type="USERDEFINED")
            z.ObjectType = ZONE_TYPE
            self._fix(z, stable_global_id("zone", key))
            z.ObjectPlacement = self.placement(container=self.site)
            with self._helper():
                ifcopenshell.api.spatial.reference_structure(self.file, products=[z], relating_structure=self.site)
            self._cache["zones"][key] = z
        return z

    def _contain(self, entity, container) -> None:
        import ifcopenshell.api.aggregate
        import ifcopenshell.api.spatial

        if container is False:
            return
        if container is None:
            container = self.site
        with self._helper():
            self._contain_in(entity, container)

    def _contain_in(self, entity, container) -> None:
        import ifcopenshell.api.aggregate
        import ifcopenshell.api.spatial

        if container.is_a("IfcSpatialZone"):
            ifcopenshell.api.spatial.assign_container(self.file, products=[entity], relating_structure=self.site)
            ifcopenshell.api.spatial.reference_structure(self.file, products=[entity], relating_structure=container)
        elif container.is_a("IfcSpatialElement"):
            ifcopenshell.api.spatial.assign_container(self.file, products=[entity], relating_structure=container)
        else:  # an element: the new one is a part of it
            ifcopenshell.api.aggregate.assign_object(self.file, products=[entity], relating_object=container)

    # ------------------------------------------------------------------ elements
    def create(self, ifc_class: str, gid: str, name: str | None = None, predefined_type: str | None = None,
               object_type: str | None = None, container=None, stand_in=False, placement=None):
        """A new ``ifc_class`` with the GlobalId ``gid``, contained in ``container`` (the site when None; a building,
        a zone - contained in the site and referenced in the zone -, an element it is a part of, or False: not
        contained, e.g. an opening that voids a wall), placed at ``placement`` (an ``IfcLocalPlacement``; the
        container's origin when None) and with its ``PyArchInit_Source`` (chunk, writer). ``stand_in``: True or the
        reason, for an element written because the real one is missing (``PyArchInit_StandIn``). Raises
        :class:`Taken` when the file already holds ``gid``."""
        import ifcopenshell.api.root

        if not gid or not _GID.match(str(gid)):
            raise ValueError(f"not an IFC GlobalId: {gid!r}")
        if self.element(gid) is not None:
            raise Taken(gid)
        kwargs = {"ifc_class": ifc_class, "name": name}
        if predefined_type:
            kwargs["predefined_type"] = predefined_type
        with self._helper():
            e = ifcopenshell.api.root.create_entity(self.file, **kwargs)
        self._fix(e, gid)
        if object_type is not None:
            e.ObjectType = object_type
        elif predefined_type == "USERDEFINED" and hasattr(e, "ObjectType"):
            e.ObjectType = name or ifc_class  # the WHERE rule of USERDEFINED wants one
        self._contain(e, container)
        if hasattr(e, "ObjectPlacement"):
            if placement is None:
                anchor = self.site if container is None or container is False or container.is_a("IfcSpatialZone") \
                    else container
                placement = self.placement(container=anchor)
            e.ObjectPlacement = placement
        chunk = self.chunk
        self.pset(e, PSET_SOURCE, {"Chunk": getattr(chunk, "label", None),
                                   "ChunkKey": None if chunk is None else str(getattr(chunk, "key", "")),
                                   "Writer": self.writer})
        if stand_in:
            reason = stand_in if isinstance(stand_in, str) else "no surveyed element"
            self.pset(e, PSET_STAND_IN, {"Reason": reason, "Writer": self.writer})
            self._stand_ins.append({"global_id": gid, "name": name, "writer": self.writer, "reason": reason})
        if e.is_a("IfcProduct"):
            self._counts[self.writer] = self._counts.get(self.writer, 0) + 1
        return e

    def add_mesh(self, entity, vertices, faces, colour=None, context: str = "Body"):
        """A triangulated representation of ``entity``: ``vertices`` in world coordinates (put in those of its
        placement), ``faces`` (N, 3) indices from 0; ``colour`` 0..1 RGB. Returns the shape representation."""
        import ifcopenshell.api.geometry

        f = self.file
        v = self.to_local(entity, np.asarray(vertices, float).reshape(-1, 3))
        tri = np.asarray(faces, int).reshape(-1, 3) + 1
        transaction, f.transaction = f.transaction, None  # a contributor's: not a copy of every coordinate in it
        try:
            pts = f.createIfcCartesianPointList3D(v.tolist())
            fs = f.createIfcTriangulatedFaceSet(pts, None, None, tri.tolist(), None)
        finally:
            f.transaction = transaction
        if transaction is not None:  # enough for the rollback to remove them (by id)
            transaction.operations.append({"action": "create", "value": {"id": pts.id()}})
            transaction.operations.append({"action": "create", "value": {"id": fs.id()}})
        rep = f.createIfcShapeRepresentation(self.contexts[context], context, "Tessellation", [fs])
        with self._helper():
            ifcopenshell.api.geometry.assign_representation(f, product=entity, representation=rep)
        if colour is not None:
            self.style(rep, colour)
        return rep

    # ------------------------------------------------------------------ walls and units
    def register_wall(self, entity, slab: dict, stand_in: bool = False) -> Wall:
        """``entity`` as a wall others can be hosted on, with its slab: ``origin`` (world), ``u`` (along the wall),
        ``v`` (up the face; ``into`` x ``u`` when not given), ``into`` (from the face into the wall), ``thickness``
        (m), ``outline`` (a shapely geometry or vertices in (u, v); unbounded when None), ``depth`` (optional: the real
        depth behind the face when the thickness given is a nominal one). Called again for the same wall it adds a
        slab: a faceted band (a cylinder, a traced path) is one wall with a slab per facet, all searched by
        :meth:`wall_for` (:meth:`slabs` lists them)."""
        origin = np.asarray(slab["origin"], float)
        u, into = _unit(slab["u"]), _unit(slab["into"])
        v = _unit(slab["v"]) if slab.get("v") is not None else _unit(np.cross(into, u))
        outline = slab.get("outline")
        if outline is not None and not hasattr(outline, "geom_type"):
            from shapely.geometry import Polygon

            outline = Polygon(np.asarray(outline, float)[:, :2])
        depth = slab.get("depth")
        w = Wall(entity, origin, u, v, into, float(slab.get("thickness") or 0.0), outline,
                 bool(stand_in or self._is_stand_in(entity)), self.writer,
                 None if depth is None else float(depth), None if outline is None else outline.convex_hull)
        self._walls.setdefault(entity.GlobalId, []).append(w)
        return w

    def _is_stand_in(self, entity) -> bool:
        return any(s["global_id"] == entity.GlobalId for s in self._stand_ins)

    def slabs(self, entity) -> list[Wall]:
        """Every slab registered for the wall ``entity`` (or its GlobalId), in the order they were registered; empty
        when none."""
        gid = entity if isinstance(entity, str) else getattr(entity, "GlobalId", None)
        return list(self._walls.get(gid) or [])

    def slab(self, entity) -> Wall | None:
        """The first slab registered for the wall ``entity`` (or its GlobalId), None when none (all: :meth:`slabs`)."""
        found = self.slabs(entity)
        return found[0] if found else None

    def wall_for(self, point, normal=None, tol: float = 0.05):
        """The registered wall whose slab holds ``point`` (world) within ``tol`` metres - with ``normal`` (of a face, or
        the axis of an opening) across the wall - or None. In the plane of the wall the point is tested against the
        convex hull of the outline (a door reaching the ground is a notch of it); in depth it may lie from ``tol``
        before the face to :attr:`Wall.reach` + ``tol`` behind it (a one-sided wall can be deeper than the thickness
        given). A surveyed wall before a stand-in, then the one whose slab is nearest."""
        from shapely.geometry import Point

        p = np.asarray(point, float)
        n = None if normal is None else _unit(normal)
        best, key = None, None
        for w in (w for ws in self._walls.values() for w in ws):
            d = float((p - w.origin) @ w.into)
            if d < -tol or d > w.reach + tol:
                continue
            if n is not None and abs(float(n @ w.into)) < 0.7:
                continue
            out = 0.0
            if w.hull is not None:
                q = p - w.origin
                out = float(w.hull.distance(Point(float(q @ w.u), float(q @ w.v))))
                if out > tol:
                    continue
            depth = max(-d, d - w.thickness, 0.0)
            k = (w.stand_in, depth + out)
            if key is None or k < key:
                best, key = w.entity, k
        return best

    def register_unit(self, entity, tipo: str, us, area=None) -> None:
        """``entity`` represents the stratigraphic unit ``tipo`` ``us`` (of ``area``): the program writes no proxy or
        surface of its own for it and its relations point at ``entity``."""
        self._units[(str(tipo or "US"), str(us), None if area in (None, "") else str(area))] = (entity, self.writer)

    def unit(self, tipo: str, us, area=None):
        """The element registered for a stratigraphic unit, or None (an unknown area matches any)."""
        tipo, us = str(tipo or "US"), str(us)
        area = None if area in (None, "") else str(area)
        hit = self._units.get((tipo, us, area))
        if hit is None:
            same = [v for (t, u, a), v in self._units.items() if t == tipo and u == us and
                    (area is None or a is None)]
            hit = same[0] if len(same) == 1 else None
        return hit[0] if hit else None

    def _unit_by_number(self, key: str):
        """The unit a relation points at (:meth:`_Areas.key`), if it is the only one: of that number and, when both are
        known, of that area."""
        us, _, area = str(key).partition("@")
        same = [(_text(a), v[0]) for (_t, u, a), v in self._units.items() if u == us]
        if area:
            same = [x for x in same if x[0] == area] or [x for x in same if x[0] is None]
        return same[0][1] if len(same) == 1 else None

    # ------------------------------------------------------------------ properties, styles, groups
    def pset(self, entity, name: str, properties: dict, drop_empty: bool = False):
        """A property set ``name`` of ``entity`` (None values left out; also "" with ``drop_empty``)."""
        import ifcopenshell.api.pset

        props = {k: plain(v) for k, v in (properties or {}).items()
                 if v is not None and not (drop_empty and v == "")}
        if not props:
            return None
        with self._helper():
            pset = ifcopenshell.api.pset.add_pset(self.file, product=entity, name=name)
            ifcopenshell.api.pset.edit_pset(self.file, pset=pset, properties=props)
        return pset

    def quantities(self, entity, name: str, values: dict, method: str | None = None):
        """A quantity set ``name`` (``IfcElementQuantity``): volumes, areas and lengths by the names of
        :data:`QTO_UNITS` (another name is a length)."""
        import ifcopenshell.guid

        f = self.file
        qs = []
        for qname, val in (values or {}).items():
            if val is None:
                continue
            cls = QTO_UNITS.get(qname, "IfcQuantityLength")
            attr = {"IfcQuantityVolume": "VolumeValue", "IfcQuantityArea": "AreaValue"}.get(cls, "LengthValue")
            qs.append(f.create_entity(cls, Name=qname, **{attr: float(val)}))
        if not qs:
            return None
        with self._helper():
            qto = f.create_entity("IfcElementQuantity", GlobalId=ifcopenshell.guid.new(), Name=name,
                                  MethodOfMeasurement=method, Quantities=qs)
            f.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(), RelatedObjects=[entity],
                            RelatingPropertyDefinition=qto)
        return qto

    def style(self, representation, colour, name: str | None = None):
        """A surface colour (0..1 RGB, and an opacity as a fourth value: translucent) on a shape representation; one
        style per colour in the file."""
        import ifcopenshell.api.style

        key = tuple(round(float(c), 4) for c in colour)
        st = self._cache["styles"].get(key)
        if st is None:
            st = ifcopenshell.api.style.add_style(self.file, name=name or "#%02x%02x%02x" % tuple(
                int(round(255 * c)) for c in key[:3]))
            attributes = {"SurfaceColour": {"Name": None, "Red": key[0], "Green": key[1], "Blue": key[2]}}
            if len(key) > 3 and key[3] < 1.0:
                attributes["Transparency"] = round(1.0 - key[3], 4)
            ifcopenshell.api.style.add_surface_style(
                self.file, style=st, ifc_class="IfcSurfaceStyleShading", attributes=attributes)
            self._cache["styles"][key] = st
        ifcopenshell.api.style.assign_representation_styles(self.file, shape_representation=representation,
                                                            styles=[st])
        return st

    def material(self, entity, name: str, category: str = "soil"):
        """The material ``name`` (one per name in the file) given to ``entity``."""
        import ifcopenshell.api.material

        mat = self._cache["materials"].get(name)
        if mat is None:
            mat = ifcopenshell.api.material.add_material(self.file, name=name, category=category)
            self._cache["materials"][name] = mat
        with self._helper():
            ifcopenshell.api.material.assign_material(self.file, products=[entity], material=mat)
        return mat

    def group(self, entity, name: str):
        """``entity`` in the ``IfcGroup`` ``name`` (one per name, stable id)."""
        import ifcopenshell.api.group

        grp = self._cache["groups"].get(name)
        if grp is None:
            grp = ifcopenshell.api.group.add_group(self.file, name=name)
            self._fix(grp, stable_global_id("group", name))
            self._cache["groups"][name] = grp
        with self._helper():
            ifcopenshell.api.group.assign_group(self.file, products=[entity], group=grp)
        return grp

    def note(self, text: str) -> None:
        """A line for the report of the export."""
        self._notes.append(str(text))
        self.report.notes.append(str(text))

    # ------------------------------------------------------------------ the transactions of the contributors
    def _state(self):
        return (dict(self._units), {k: list(v) for k, v in self._walls.items()}, {k: dict(v) for k, v in self._cache.items()},
                dict(self._counts), list(self._stand_ins), set(self._fixed), set(self._derived),
                len(self.report.notes))

    def _restore(self, state) -> None:
        (self._units, self._walls, self._cache, self._counts, self._stand_ins, self._fixed, self._derived,
         n) = state
        del self.report.notes[n:]

    def _check_new_ids(self, before_max: int, ids_before: dict, issued: set) -> None:
        """After a provider: what it made with an id IfcOpenShell drew at random (``issued``) gets a derived one;
        an id already written that it changed (other than by :meth:`fix`), and an id the file holds twice, fail it
        (one GlobalId, one element)."""
        for i, gid in ids_before.items():
            try:
                e = self.file.by_id(i)
            except RuntimeError:  # removed by the provider: its business
                continue
            if e.GlobalId != gid and i not in self._fixed_ids:
                raise Taken(f"{gid} changed to {e.GlobalId}")
        for i in range(before_max + 1, self.file.get_max_id() + 1):
            try:
                e = self.file.by_id(i)
            except RuntimeError:
                continue
            if e.is_a("IfcRoot") and e.GlobalId in issued and e.GlobalId not in self._fixed:
                self._derived.add(i)
        seen = set()
        for e in self.file.by_type("IfcRoot"):
            if e.id() in self._derived:
                continue
            if e.GlobalId in seen:
                raise Taken(e.GlobalId)
            seen.add(e.GlobalId)

    def run(self, contribution: Contribution, chunk) -> bool:
        """``contribution`` for ``chunk`` in a transaction: undone, its registrations put back and noted when it
        raises. Returns whether it ran."""
        from ..core.progress import Cancelled

        state = self._state()
        self.chunk, self.writer = chunk, contribution.writer or contribution.owner
        before = dict(self._counts)
        before_max = self.file.get_max_id()
        ids_before = {e.id(): e.GlobalId for e in self.file.by_type("IfcRoot")}
        self._fixed_ids = set()
        import ifcopenshell.guid

        issued: set = set()
        new = ifcopenshell.guid.new

        def drawn():  # the random ids IfcOpenShell hands out while the provider runs (one worker at a time)
            gid = new()
            issued.add(gid)
            return gid

        self.file.begin_transaction()
        ifcopenshell.guid.new = drawn
        try:
            contribution.provider(chunk, self)
            ifcopenshell.guid.new = new
            self._check_new_ids(before_max, ids_before, issued)
        except Cancelled:
            self.file.discard_transaction()
            self._restore(state)
            raise
        except Exception:
            log.exception("IFC: the plugin %s failed on the chunk %s", contribution.owner, getattr(chunk, "label", ""))
            self.file.discard_transaction()  # rolled back, nothing kept for a redo
            self._restore(state)
            label = getattr(chunk, "label", "")
            self.report.failed.append((contribution.owner, label))
            self.report.notes.append(f"plugin {contribution.owner} left out of chunk {label}"
                                     if self.language == "en" else
                                     f"plugin {contribution.owner} escluso dal chunk {label}")
            return False
        finally:
            ifcopenshell.guid.new = new
            self.chunk, self.writer = None, "program"
        self.file.end_transaction()
        self.file.history.clear()  # nothing more to undo: free the copies
        if self._counts != before and contribution.owner not in self.report.contributors:
            self.report.contributors.append(contribution.owner)
        return True

    # ------------------------------------------------------------------ the end
    def _stabilise(self) -> None:
        """Ids derived from their owners for what was made without one (property sets, relationships, ...): the same
        file written again has the same GlobalIds."""
        f = self.file
        roots = []
        for i in sorted(self._derived):
            try:
                roots.append(f.by_id(i))
            except RuntimeError:  # removed since
                continue
        mine = {e.id() for e in roots}
        used = {e.GlobalId for e in f.by_type("IfcRoot") if e.id() not in mine}  # kept as they are

        def rank(e):  # objects first: the ids of their sets and relationships are derived from theirs
            return 0 if e.is_a("IfcObjectDefinition") else 1 if e.is_a("IfcPropertyDefinition") else 2

        roots.sort(key=lambda e: (rank(e), e.id()))
        for e in roots:
            if e.is_a("IfcPropertyDefinition"):
                owners = sorted(o.GlobalId for r in (getattr(e, "DefinesOccurrence", None) or ())
                                for o in r.RelatedObjects)
                key = ["pset", e.is_a(), e.Name or "", *owners]
            elif e.is_a("IfcRelationship"):
                key = ["rel", e.is_a(), getattr(e, "Name", None) or ""]
                for i in range(len(e)):
                    key.append(_root_ids(e[i]))
            else:
                key = ["object", e.is_a(), getattr(e, "Name", None) or "", getattr(e, "ObjectType", None) or ""]
            gid = stable_global_id(*key)
            n = 1
            while gid in used:
                n += 1
                gid = stable_global_id(*key, n)
            e.GlobalId = gid
            used.add(gid)

    def write(self, path, check: bool = True) -> Report:
        """The file written to ``path`` (stable ids first) and validated: the :class:`Report`."""
        path = Path(path)
        self._stabilise()
        with c_numbers():
            self.file.write(str(path))
        r = self.report
        r.path = path
        r.schema = SCHEMA
        r.writers = dict(self._counts)
        r.stand_ins = list(self._stand_ins)
        if check:
            r.errors = validate(self.file)
            if r.errors:
                log.warning("IFC %s: %d validation errors, first: %s", path, len(r.errors), r.errors[0][:500])
        return r


def _unit(v) -> np.ndarray:
    v = np.asarray(v, float).reshape(3)
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v


def _root_ids(value) -> str:
    if isinstance(value, (list, tuple)):
        return ",".join(sorted(_root_ids(v) for v in value))
    gid = getattr(value, "GlobalId", None) if hasattr(value, "is_a") else None
    return str(gid) if gid else ""


# ---------------------------------------------------------------------------------------------- program content
@dataclass
class Element:
    """An element the program writes: a mesh in world coordinates and what goes with it."""

    mesh: object  # trimesh.Trimesh (world)
    name: str
    ifc_class: str = "IfcGeographicElement"
    predefined_type: str | None = "TERRAIN"
    object_type: str | None = None
    psets: dict = field(default_factory=dict)
    color: tuple | None = None
    quantities: dict = field(default_factory=dict)
    material: str | None = None
    group: str | None = None
    key: str | None = None  # for the relations
    global_id: str | None = None  # the preferred id (the node_uuid of a unit)
    stable_key: tuple | None = None  # the parts of its stable id when the preferred one is missing or taken
    unit: tuple | None = None  # (tipo, us, area) of a stratigraphic unit
    area: str | None = None  # the excavation area (its zone)


@dataclass
class Part:
    """What the program writes for one chunk: ``before`` the contributors (survey, spot heights) and ``after`` them
    (units, relations)."""

    chunk: object
    before: list = field(default_factory=list)
    after: list = field(default_factory=list)
    spots: list = field(default_factory=list)  # {"x", "y", "z", "name", "props", "id"}
    relations: list = field(default_factory=list)  # (key_a, relation, key_b[, edge])
    extent: np.ndarray | None = None  # more world points the origin must cover (the corners of the DEM)

    def points(self) -> np.ndarray:
        pts = [np.asarray(e.mesh.vertices, float).reshape(-1, 3) for e in self.before + self.after
               if e.mesh is not None and len(e.mesh.vertices)]
        if self.extent is not None and len(self.extent):
            pts.append(np.asarray(self.extent, float).reshape(-1, 3))
        pts += [np.array([[q["x"], q["y"], q["z"]]], float) for q in self.spots]
        return np.vstack(pts) if pts else np.zeros((0, 3))


class _Label:
    """A chunk stand-in for the program's own files without a chunk (proxies given by hand)."""

    def __init__(self, label, key=None, crs=None):
        self.label, self.key, self.crs, self.meta = label, label if key is None else key, crs, {}


def chunk_key(chunk) -> str:
    return str(getattr(chunk, "key", None) if getattr(chunk, "key", None) is not None else getattr(chunk, "label", ""))


def _write_element(ifc: ProjectIfc, el: Element, index: int, part: Part):
    gid = el.global_id if el.global_id and ifc.element(el.global_id) is None else None
    if gid is None:
        parts = el.stable_key or (chunk_key(part.chunk), "element", index, el.name)
        gid = stable_global_id(*parts)
        n = 1
        while ifc.element(gid) is not None:
            n += 1
            gid = stable_global_id(*parts, n)
    obj_type = el.object_type
    if obj_type is None and el.predefined_type == "USERDEFINED":
        obj_type = el.unit[0] if el.unit else el.name
    e = ifc.create(el.ifc_class, gid, el.name, predefined_type=el.predefined_type, object_type=obj_type)
    ifc.add_mesh(e, el.mesh.vertices, el.mesh.faces, el.color)
    for pset_name, props in el.psets.items():
        ifc.pset(e, pset_name, props)
    if el.quantities:
        virtual = (el.psets.get(PSET_US) or {}).get("Virtual") is True  # a reconstructive hypothesis: not measured
        ifc.quantities(e, QTO_US, el.quantities, VIRTUAL_METHOD if virtual else "pyarchinit-photogrammetry: proxy "
                       "solido dal DEM")
    if el.material:
        ifc.material(e, el.material)
    if el.group:
        ifc.group(e, el.group)
    if el.area not in (None, ""):
        import ifcopenshell.api.spatial

        zone = ifc.zone(el.area)
        with ifc._helper():
            ifcopenshell.api.spatial.reference_structure(ifc.file, products=[e], relating_structure=zone)
    return e


def _write_spot(ifc: ProjectIfc, q: dict, index: int, part: Part):
    gid = stable_global_id(chunk_key(part.chunk), "quota", q.get("id") if q.get("id") is not None else index)
    n = 1
    while ifc.element(gid) is not None:
        n += 1
        gid = stable_global_id(chunk_key(part.chunk), "quota", q.get("id") if q.get("id") is not None else index, n)
    at = np.array([q["x"], q["y"], q["z"]], float)
    e = ifc.create("IfcAnnotation", gid, q.get("name") or "Quota", predefined_type="SURVEY", object_type="SpotHeight",
                   placement=ifc.placement(at))
    f = ifc.file
    rep = f.createIfcShapeRepresentation(ifc.contexts["Annotation"], "Annotation", "Point",
                                         [f.createIfcCartesianPoint((0.0, 0.0, 0.0))])
    e.Representation = f.createIfcProductDefinitionShape(None, None, [rep])
    ifc.pset(e, PSET_QUOTA, q.get("props") or {}, drop_empty=True)
    return e


def _write_before(ifc: ProjectIfc, part: Part) -> None:
    ifc.chunk = part.chunk
    try:
        for i, el in enumerate(part.before):
            _write_element(ifc, el, i, part)
        for i, q in enumerate(part.spots):
            _write_spot(ifc, q, i, part)
    finally:
        ifc.chunk = None


def _write_after(ifc: ProjectIfc, part: Part) -> None:
    ifc.chunk = part.chunk
    try:
        by_key = {}
        for i, el in enumerate(part.after):
            if el.unit is not None:
                hosted = ifc.unit(*el.unit)
                if hosted is not None:  # a contributor wrote it (a USM as a part of its wall)
                    if el.key:
                        by_key[el.key] = hosted
                    continue
            e = _write_element(ifc, el, len(part.before) + i, part)
            if el.key:
                by_key[el.key] = e
        f = ifc.file
        written = {(r.RelatingElement.id(), r.Name, r.RelatedElement.id())
                   for r in f.by_type("IfcRelConnectsElements")}
        for a, rel, b, *edge in part.relations:
            ea = by_key.get(a) or ifc._unit_by_number(a)
            eb = by_key.get(b) or ifc._unit_by_number(b)
            if ea is None or eb is None or ea == eb:
                continue
            if (ea.id(), rel, eb.id()) in written:  # the same fact written already (by a contributor)
                continue
            gid = stable_global_id("relation", ea.GlobalId, rel, eb.GlobalId)
            if ifc.element(gid) is not None:
                continue
            edge = edge[0] if edge else None
            text = f"{edge} (Extended Matrix)" if edge else "rapporto stratigrafico (PyArchInit)"
            f.create_entity("IfcRelConnectsElements", GlobalId=gid, Name=rel, Description=text,
                            RelatingElement=ea, RelatedElement=eb)
            ifc._fixed.add(gid)
            written.add((ea.id(), rel, eb.id()))
    finally:
        ifc.chunk = None


def write_parts(path, parts: list[Part], crs: str | None = None, name: str = "Rilievo", site: str | None = None,
                origin=None, contributors=None, options: dict | None = None, us_records: dict | None = None,
                progress=None, report: Report | None = None, language: str = "it", check: bool = True) -> Report:
    """The host's writer: ``parts`` (program content per chunk) and the ``contributors`` in their stages."""
    from ..core.progress import as_progress

    progress = as_progress(progress)
    _require()
    contributors = _ordered(contributors or [])
    report = report if report is not None else Report()
    if origin is None:
        pts = [p.points() for p in parts]
        pts = [p for p in pts if len(p)]
        origin = np.floor(np.vstack(pts).min(0)) if pts else np.zeros(3)
    with c_numbers():
        progress(0.02, "IFC: progetto, unità di misura e georeferenziazione")
        ifc = ProjectIfc(name, crs, origin, site, options=options, language=language, us_records=us_records,
                         report=report)
        n = max(len(parts), 1)
        for k, part in enumerate(parts):
            progress(0.05 + 0.3 * k / n, f"IFC: rilievo - {getattr(part.chunk, 'label', '')}")
            _write_before(ifc, part)
        steps = max(len(contributors) * len(parts), 1)
        done = 0
        for c in contributors:
            for part in parts:
                progress(0.35 + 0.3 * done / steps, f"IFC: {c.owner} - {getattr(part.chunk, 'label', '')}")
                ifc.run(c, part.chunk)
                done += 1
        for k, part in enumerate(parts):
            progress(0.65 + 0.25 * k / n, f"IFC: unità stratigrafiche - {getattr(part.chunk, 'label', '')}")
            _write_after(ifc, part)
        progress(0.92, "IFC: scrittura e verifica")
        r = ifc.write(path, check=check)
    progress(1.0, "IFC scritto")
    return r


# ---------------------------------------------------------------------------------------------- the project file
def _survey_element(chunk, faces: int | None) -> Element | None:
    import trimesh

    mesh = chunk.model
    if mesh is None:
        return None
    v, f = np.asarray(mesh.vertices, float), np.asarray(mesh.faces, np.int64)
    full = len(f)
    if faces and len(f) > faces:  # decimated in the internal frame (small numbers), then moved
        try:
            from ..engine.normalmap import decimate

            v, f = decimate(v, f, int(faces))
        except Exception:  # noqa: BLE001 - no Open3D: the full mesh
            log.warning("IFC: the model of %s could not be reduced, written whole", chunk.label)
    m = trimesh.Trimesh(v, f, process=False)
    m.apply_transform(np.asarray(chunk.transform, float))
    return Element(m, f"Rilievo fotogrammetrico - {chunk.label}", stable_key=(chunk_key(chunk), "survey"),
                   psets={PSET_SURVEY: {"Chunk": chunk.label, "CRS": chunk.crs, "Faces": int(len(m.faces)),
                                        "FacesOfTheModel": int(full)}},
                   color=(0.8, 0.8, 0.8))


def _chunk_proxies(chunk) -> list:
    import trimesh

    from ..archaeo.proxies import UnitProxy, file_path, proxy_marks

    out = []
    for e in (chunk.meta or {}).get("proxies") or []:
        try:
            m = trimesh.load(str(file_path(chunk.data_dir, e)), process=False, force="mesh")
            out.append(UnitProxy(e["name"], e.get("us"), e.get("area"), e.get("tipo") or "US", m, e["volume_m3"],
                                 e["area_m2"], tuple(e["z_top"]), tuple(e["z_bottom"]), sito=e.get("sito"),
                                 attributes=proxy_marks(e)))
        except Exception:  # noqa: BLE001 - a proxy whose file is missing is left out
            log.warning("IFC: proxy %s of %s not read", e.get("name"), getattr(chunk, "label", ""))
    return out


def _plan_units(chunk) -> list:
    from ..archaeo.stratigraphy import UnitPolygon

    units = []
    for d in ((chunk.meta or {}).get("drawings") or {}).get("units") or []:
        try:
            units.append(UnitPolygon.from_dict(d))
        except Exception:  # noqa: BLE001 - a broken record is left out, as the window does
            continue
    return units


def spot_heights(quote: list[dict]) -> list[dict]:
    """Spot heights of the project (``x``, ``y`` and the columns of ``pyarchinit_quote``; with ``precisione_q``, the
    standard deviation of the height) as points for the file."""
    out = []
    for i, q in enumerate(quote or []):
        z = q.get("quota_q")
        try:
            z = float(z)
            x, y = float(q["x"]), float(q["y"])
        except (TypeError, ValueError, KeyError):
            continue
        props = {"Sito": q.get("sito_q"), "Area": q.get("area_q"), "US": q.get("us_q"), "Quota": z,
                 "UnitaMisura": q.get("unita_misu_q"), "Tipo": q.get("unita_tipo_q"),
                 "Precisione": q.get("precisione_q"), "Data": q.get("data"), "Disegnatore": q.get("disegnatore"),
                 "RilievoOriginale": q.get("rilievo_originale")}
        name = f"Quota {z:.3f}" + (f" US {q['us_q']}" if q.get("us_q") else "")
        qid = q.get("id") if q.get("id") is not None else q.get("gid")
        out.append({"x": x, "y": y, "z": z, "name": name, "props": props, "id": qid if qid is not None else i})
    return out


PALETTE = [(0.9, 0.1, 0.29), (0.24, 0.71, 0.29), (1.0, 0.88, 0.1), (0.26, 0.39, 0.85), (0.96, 0.51, 0.19),
           (0.57, 0.12, 0.71), (0.27, 0.94, 0.94), (0.94, 0.2, 0.9)]


def _unit_props(site, area, us, tipo, rec, virtual: bool = False, approximate: bool = False) -> dict:
    """The ``PyArchInit_US`` set of a unit; a reconstructive hypothesis has ``Virtual`` = True (an IfcBoolean), a unit
    whose volume is an estimate ``ApproximateVolume`` = True."""
    props = {"Sito": site, "Area": area, "US": us, "Tipo": tipo, **{k: plain(v) for k, v in (rec or {}).items()}}
    if virtual:
        props["Virtual"] = True
    if approximate:
        props["ApproximateVolume"] = True
    return props


def _virtual_colour() -> tuple:
    """The translucent colour of a reconstructive hypothesis (RGB and opacity, 0..1)."""
    from ..archaeo.proxies import VIRTUAL_COLOUR, VIRTUAL_OPACITY

    h = VIRTUAL_COLOUR.lstrip("#")
    return (*(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)), VIRTUAL_OPACITY)


def _record_of(us_records, us, area=None, tipo=None) -> dict:
    recs = us_records if isinstance(us_records, Records) else Records(us_records)
    return recs.get(us, area, tipo)


class _Areas:
    """The areas of the units of a part of the file (``units``: their ``(us, area)``). A unit is called by its number
    and area in the relations (:meth:`key`), and neither a form nor a relation of another area is its own; where one
    of the two areas is not known the number alone decides, as it always did."""

    def __init__(self, units):
        self.areas: dict[str, set] = {}
        for us, area in units:
            if us:
                self.areas.setdefault(str(us).strip(), set()).add(_text(area))

    def key(self, us, area) -> str:
        """``1@2`` for US 1 of area 2, ``1`` when the area is not known, of the relation or of the unit itself."""
        us, area = str(us).strip(), _text(area)
        here = self.areas.get(us, set())
        if here == {None}:
            return us
        if area is None and len(here) == 1:
            (area,) = here
        return us if area is None else f"{us}@{area}"

    def form(self, us_records, unit) -> dict:
        rec = _record_of(us_records, unit.us, unit.area, unit.tipo)
        # the only form of the number in the site is found whatever its area: not when it is of another one
        other = _text(rec.get("area")), _text(unit.area)
        return {} if None not in other and other[0] != other[1] else rec

    def relations(self, unit, rec: dict) -> tuple[str, list]:
        """The relations of the form ``rec`` of ``unit``, to the keys of their units (a relation without an area: in
        the area of the unit, when several here have the number)."""
        from ..pyarchinit.bridge import parse_relationships

        def key(us, area=None):
            shared = len(self.areas.get(str(us).strip(), ())) > 1
            return self.key(us, area if _text(area) or not shared else unit.area)

        rels = parse_relationships(rec.get("rapporti"))
        return self.key(unit.us, unit.area), [[r[0], key(*r[1:3]), *r[2:]] if len(r) > 1 else r for r in rels]


class Records:
    """The US forms of the units, found by area, number and type: two areas with the same number never share a form.

    ``records``: the rows of ``us_table`` (a list of dicts with ``area``, ``us``, ``unita_tipo``...: what
    :func:`load_us_records` gives), or a dict by US number (``{"12": {...}}``, as ``PyArchInit.us_records`` gives it;
    keys ``(area, us)`` and ``(us,)`` also work). Numbers are compared stripped and without leading zeros. A form
    without an area matches the unit of any area, and so does the only form of a number in the site."""

    def __init__(self, records=None):
        self.rows: list[tuple] = []  # (area, us, tipo, record)
        if isinstance(records, Records):
            self.rows = list(records.rows)
            return
        if isinstance(records, dict):
            for key, rec in records.items():
                rec = rec or {}
                if isinstance(key, tuple):
                    area, us = (rec.get("area"), key[0]) if len(key) == 1 else key[:2]
                else:
                    area, us = rec.get("area"), key
                self.rows.append((_text(area), _text(us), _text(rec.get("unita_tipo")), rec))
        else:
            for rec in records or []:
                self.rows.append((_text(rec.get("area")), _text(rec.get("us")), _text(rec.get("unita_tipo")), rec))

    def __bool__(self) -> bool:
        return bool(self.rows)

    def get(self, us, area=None, tipo=None) -> dict:
        us, area, tipo = _text(us), _text(area), _text(tipo)
        if us is None:
            return {}
        same = [r for r in self.rows if r[1] == us]
        if area is not None:
            exact = [r for r in same if r[0] == area]
            # else a form without an area, else the number alone when the site has it once (as 2.1 read them)
            same = exact or [r for r in same if r[0] is None] or (same if len(same) == 1 else [])
        if len(same) > 1 and tipo is not None:
            same = [r for r in same if r[2] in (tipo, None)] or same
        if len(same) > 1 and area is None:  # the same number in several areas: no way to tell which
            return {}
        return same[0][3] if same else {}


def load_us_records(document, pa=None, site: str | None = None) -> list | None:
    """The US forms of the project's site (``site``, else ``document.meta["sito"]``) as the window, the command line
    and the assistant read them, so that a unit gets the same GlobalId from all three: from ``pa`` (a connected
    :class:`..pyarchinit.PyArchInit`), else from PyArchInit's ``config.cfg`` when it exists. None without a site or a
    database (the units then get their stable ids)."""
    from ..pyarchinit.bridge import US_FIELDS

    site = site or str(((document.meta or {}) if document is not None else {}).get("sito") or "") or None
    if not site:
        return None
    try:
        if pa is None:
            from ..pyarchinit.config import pyarchinit_home

            if not (pyarchinit_home() / "pyarchinit_DB_folder" / "config.cfg").exists():
                return None
            from ..pyarchinit import PyArchInit

            pa = PyArchInit.connect()
        rows = pa.stratigraphic_units(site)
    except Exception as exc:  # noqa: BLE001 - no database: the units without their forms
        log.warning("IFC: the US forms of %s not read: %s", site, exc)
        return None
    return [{k: r.get(k) for k in US_FIELDS if k in r} for r in rows]


def proxy_elements(proxies, ckey: str, us_records: dict | None = None, site: str | None = None):
    """The unit proxies as elements (quantities, material, group per period/phase, ``node_uuid`` as GlobalId) and the
    relations declared in their forms."""
    from ..archaeo.proxies import is_approximate, is_virtual

    elements, declared = [], []
    areas = _Areas((p.us, p.area) for p in proxies)
    for i, p in enumerate(proxies):
        virtual = is_virtual(p)
        rec = areas.form(us_records, p)
        per, fase = rec.get("periodo_iniziale"), rec.get("fase_iniziale")
        material = rec.get("formazione") or rec.get("d_stratigrafica") or None
        qty = {"NetVolume": p.volume_m3, "GrossArea": p.area_m2, "Height": p.z_top[1] - p.z_bottom[0],
               "TopElevationMax": p.z_top[1], "TopElevationMin": p.z_top[0], "BottomElevationMin": p.z_bottom[0]}
        tipo = p.tipo or "US"
        elements.append(Element(p.mesh, p.name, predefined_type="USERDEFINED", object_type=tipo,
                                psets={PSET_US: _unit_props(site or p.sito, p.area, p.us, tipo, rec, virtual,
                                                           is_approximate(p))},
                                color=_virtual_colour() if virtual else PALETTE[i % len(PALETTE)], quantities=qty,
                                material=str(material) if material else None,
                                group=f"Periodo {per} - Fase {fase}" if per else None,
                                key=areas.key(p.us, p.area) if p.us else None,
                                global_id=node_global_id(rec.get("node_uuid")),
                                stable_key=(ckey, "unit", tipo, p.area, p.us if p.us else f"#{i}"),
                                unit=(tipo, str(p.us), p.area) if p.us else None, area=p.area))
        if p.us:
            declared.append(areas.relations(p, rec))
    return elements, declared


def surface_elements(mesh_world, units, ckey: str, us_records: dict | None = None, site: str | None = None):
    """The model cut in plan by the unit polygons: one element per unit (its polygons joined) and the relations."""
    import trimesh

    from ..archaeo.proxies import is_virtual
    from .ifc import split_mesh_by_units

    rng = np.random.default_rng(1)
    cut = list(split_mesh_by_units(mesh_world, units or []))
    named: dict[tuple, set] = {}  # the areas of each number: a polygon without one is of the only one there is
    for u, _sub in cut:
        if u.us:
            named.setdefault((u.tipo, str(u.us)), set()).update({_text(u.area)} - {None})
    parts: dict[tuple, list] = {}  # the polygons of one unit make one element
    for u, sub in cut:
        key = (u.tipo, str(u.us)) if u.us else (u.tipo, None, id(u))
        if len(named.get(key, ())) > 1:
            key = (*key, _text(u.area))
        parts.setdefault(key, []).append((u, sub))
    areas = _Areas((pieces[0][0].us, pieces[0][0].area) for pieces in parts.values())
    elements, declared = [], []
    for i, pieces in enumerate(parts.values()):
        u = pieces[0][0]
        virtual = is_virtual(u)
        colour = _virtual_colour() if virtual else tuple(float(c) for c in rng.uniform(0.3, 0.9, 3))
        sub = trimesh.util.concatenate([s for _, s in pieces]) if len(pieces) > 1 else pieces[0][1]
        rec = areas.form(us_records, u)
        per, fase = rec.get("periodo_iniziale"), rec.get("fase_iniziale")
        material = rec.get("formazione") or rec.get("d_stratigrafica") or None
        tipo = u.tipo or "US"
        elements.append(Element(sub, f"{tipo} {u.us or '?'}", predefined_type="USERDEFINED", object_type=tipo,
                                psets={PSET_US: _unit_props(site or u.sito, u.area, u.us, tipo, rec, virtual)},
                                color=colour,
                                material=str(material) if material else None,
                                group=f"Periodo {per} - Fase {fase}" if per else None,
                                key=areas.key(u.us, u.area) if u.us else None,
                                global_id=node_global_id(rec.get("node_uuid")),
                                stable_key=(ckey, "unit", tipo, u.area, u.us if u.us else f"#{i}"),
                                unit=(tipo, str(u.us), u.area) if u.us else None, area=u.area))
        if u.us:
            declared.append(areas.relations(u, rec))
    return elements, declared


def chunk_part(chunk, survey: bool = True, survey_faces: int | None = SURVEY_FACES, units: str = "auto",
               spots: bool = True, us_records: dict | None = None, site: str | None = None, plan_units=None) -> Part:
    """What the program writes for ``chunk`` in the project file. ``units``: "auto" (the proxies when the chunk has
    them, else the model cut by the units of the plan), "proxies", "surfaces" or "none"; ``plan_units``: the unit
    polygons to cut the model with (those drawn on the plan when None)."""
    from ..archaeo.stratigraphy import stratigraphic_edges

    part = Part(chunk)
    ckey = chunk_key(chunk)
    need_model = survey or units in ("auto", "surfaces")
    surv = _survey_element(chunk, survey_faces) if need_model else None
    if survey and surv is not None:
        part.before.append(surv)
    declared = []
    mode = units
    if mode == "auto":
        mode = "proxies" if (chunk.meta or {}).get("proxies") else "surfaces"
    if mode == "proxies":
        els, declared = proxy_elements(_chunk_proxies(chunk), ckey, us_records, site)
        part.after += els
    elif mode == "surfaces" and surv is not None:
        if not survey:
            surv = _survey_element(chunk, None)  # cut the full model when it is not written
        els, declared = surface_elements(surv.mesh, plan_units if plan_units is not None else _plan_units(chunk),
                                         ckey, us_records, site)
        part.after += els
    part.relations = stratigraphic_edges(declared)
    if spots:
        part.spots = spot_heights(((chunk.meta or {}).get("drawings") or {}).get("quote") or [])
    part.extent = _dem_extent(chunk)
    return part


def _dem_extent(chunk) -> np.ndarray | None:
    """The corners of the chunk's DEM at its lowest height (world), read on a reduced grid; None without one."""
    try:
        path = chunk.dem_path
        if not path or not Path(path).exists():
            return None
        import rasterio

        with rasterio.open(path) as src:
            b = src.bounds
            step = max(1, max(src.width, src.height) // 512)
            z = src.read(1, out_shape=(max(1, src.height // step), max(1, src.width // step)), masked=True)
            zmin = float(z.min()) if z.count() else 0.0
        return np.array([[b.left, b.bottom, zmin], [b.right, b.top, zmin]], float)
    except Exception:  # noqa: BLE001 - an unreadable DEM does not stop the export
        return None


def _chunk_extent(chunk) -> np.ndarray | None:
    """World points the origin of a file of ``chunk`` covers: its DEM, else its model, else its region."""
    ext = _dem_extent(chunk)
    if ext is not None:
        return ext
    try:
        mesh = chunk.model
        if mesh is not None and len(mesh.vertices):
            v = np.asarray(mesh.vertices, float)
            box = np.array([v.min(0), v.max(0)])
            corners = np.array([[x, y, z] for x in box[:, 0] for y in box[:, 1] for z in box[:, 2]])
            t = np.asarray(chunk.transform, float)
            return corners @ t[:3, :3].T + t[:3, 3]
    except Exception:  # noqa: BLE001 - no model
        pass
    try:
        region = chunk.region
        if region is not None:
            c, r = np.asarray(region.center, float), float(np.linalg.norm(region.size)) / 2
            return np.array([c - r, c + r])
    except Exception:  # noqa: BLE001 - no region
        pass
    return None


def _has_content(chunk) -> bool:
    try:
        p = chunk.product_path("model")
        if p and Path(p).exists():
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        p = chunk.dem_path
        if p and Path(p).exists():
            return True
    except Exception:  # noqa: BLE001
        pass
    meta = chunk.meta or {}
    return bool(meta.get("proxies") or ((meta.get("drawings") or {}).get("quote")))


def choose_chunks(document, chunks=None, same_local_frame: bool = False, language: str = "it"):
    """The chunks of the file and those left out ``[(label, reason)]``, from every enabled chunk with a model or
    products (or ``chunks``: keys, labels or chunks). The rule: a chunk in a geographic system (degrees) is left out
    (IFC wants a projected one); among the georeferenced chunks, the system most of them share (the first of them in
    order on a tie) is the file's and the others are left out; LOCAL chunks are left out when any chunk is
    georeferenced, and otherwise only the first is kept - or all of them with ``same_local_frame``."""
    it = language != "en"
    if chunks is None:
        pool = [c for c in document.chunks if getattr(c, "enabled", True) and _has_content(c)]
    else:
        pool = []
        for want in chunks:
            hit = want if hasattr(want, "label") else next(
                (c for c in document.chunks if str(c.key) == str(want) or c.label == str(want)), None)
            if hit is None:
                raise ValueError(f"no chunk {want!r}")
            if hit not in pool:
                pool.append(hit)
    out = []
    usable = []
    for c in pool:
        if not crs_mod.is_local(c.crs) and _geographic(c.crs):
            out.append((c.label, (f"sistema geografico {c.crs} (gradi): l'IFC vuole un sistema proiettato, "
                                  "riproietta il chunk" if it else
                                  f"geographic system {c.crs} (degrees): IFC needs a projected one, reproject the "
                                  "chunk")))
        else:
            usable.append(c)
    geo = [c for c in usable if not crs_mod.is_local(c.crs)]
    if geo:
        counts = [sum(_same_crs(c.crs, d.crs) for d in geo) for c in geo]
        ref = geo[counts.index(max(counts))].crs  # the most shared system; the first of them on a tie
        kept = []
        for c in usable:
            if crs_mod.is_local(c.crs):
                out.append((c.label, (f"sistema locale, mentre il file è in {ref}" if it else
                                      f"local frame, while the file is in {ref}")))
            elif _same_crs(ref, c.crs):
                kept.append(c)
            else:
                out.append((c.label, (f"sistema {c.crs} diverso da {ref} (nessuna riproiezione nel file)" if it else
                                      f"system {c.crs} other than {ref} (no reprojection in the file)")))
        return kept, out
    kept = usable[:1] if not same_local_frame else list(usable)
    for c in usable[len(kept):]:
        out.append((c.label, "sistema locale: un solo chunk, o più chunk nello stesso sistema locale"
                    if it else "local frame: one chunk, or several in the same local frame"))
    return kept, out


def _geographic(crs) -> bool:
    try:
        return bool(crs_mod.is_geographic(crs_mod.horizontal(crs) or crs))
    except Exception:  # noqa: BLE001 - a system PROJ does not know: not refused here
        return False


def _same_crs(a, b) -> bool:
    if a == b:
        return True
    ea, eb = crs_mod.epsg_code(a), crs_mod.epsg_code(b)
    return ea is not None and ea == eb and crs_mod.vertical_part(a) == crs_mod.vertical_part(b)


def write_contributions_ifc(chunk, path, contributors, extent=None, options: dict | None = None,
                            name: str | None = None, site: str | None = None, us_records: dict | None = None,
                            progress=None) -> Report:
    """A plugin's own IFC through the host: the skeleton of ``chunk`` (its system, the project's site) and only
    ``contributors`` (:class:`Contribution` or ``(owner, stage, provider)``), no content of the program. ``extent``:
    world points the origin must cover (the plugin's elements; when None the chunk's DEM, else its model, else its
    region) - the origin is fixed before the contributors run. The elements get the same GlobalIds as in the IFC of the project."""
    part = Part(chunk, extent=None if extent is None else np.asarray(extent, float).reshape(-1, 3))
    if part.extent is None:
        part.extent = _chunk_extent(chunk)
    doc = getattr(chunk, "document", None)
    site = site or (str((doc.meta or {}).get("sito") or "") or None if doc is not None else None)
    if name is None:
        name = Path(doc.path).stem if doc is not None and getattr(doc, "path", None) else chunk.label
    return write_parts(path, [part], crs=chunk.crs, name=name, site=site or name, contributors=contributors,
                       options=options, us_records=us_records, progress=progress,
                       language=(options or {}).get("language") or "it")


def write_project_ifc(document, path, chunks=None, options: dict | None = None, contributors=None, progress=None,
                      us_records: dict | None = None, plugins=None) -> Report:
    """One IFC 4.3 file for the project ``document`` in ``path``, with what the plugins add; the :class:`Report` is
    also written beside the file (``<name>.ifc.json``).

    ``chunks``: keys, labels or chunks (default: every enabled chunk with a model or products). ``options``:
    ``survey`` (True), ``survey_faces`` (:data:`SURVEY_FACES`; 0 or None: the full models), ``units`` (one of
    :data:`UNIT_MODES`), ``spot_heights`` (True), ``same_local_frame`` (False), ``no_plugins`` (names left out),
    ``plugins`` (``{name: options of that plugin}``), ``language`` ("it"). ``contributors``: the providers (default
    those registered by the active plugins); ``us_records``: the US forms by number (``node_uuid``, ``rapporti``...);
    ``plugins``: the plugin manager, to list in the report the plugins that write IFC but gave nothing."""
    options = dict(options or {})
    language = options.get("language") or "it"
    units = options.get("units") or "auto"
    if units not in UNIT_MODES:
        raise ValueError(f"units: one of {', '.join(UNIT_MODES)}")
    report = Report()
    report.notes += [str(n) for n in options.get("notes") or ()]
    chosen, left_out = choose_chunks(document, chunks, bool(options.get("same_local_frame")), language)
    report.left_out = left_out
    report.chunks = [c.label for c in chosen]
    for label, reason in left_out:
        report.notes.append((f"chunk {label} left out: {reason}" if language == "en" else
                             f"chunk {label} escluso: {reason}"))
    if not chosen:
        raise ValueError("nessun chunk con un modello o prodotti da esportare" if language != "en" else
                         "no chunk with a model or products to export")
    no = {str(n) for n in options.get("no_plugins") or ()}
    contrib = _ordered(contributions() if contributors is None else contributors)
    contrib = [c for c in contrib if c.owner not in no]
    report.silent = silent_plugins(plugins, contrib + [Contribution(n, "elements", None) for n in no])
    for name in report.silent:
        report.notes.append(f"plugin {name}: nothing added to the project file, update the plugin"
                            if language == "en" else
                            f"plugin {name}: nessun contributo al file del progetto, aggiorna il plugin")
    site = str((document.meta or {}).get("sito") or "") or None
    faces = options.get("survey_faces", SURVEY_FACES)
    parts = [chunk_part(c, survey=options.get("survey", True), survey_faces=faces or None, units=units,
                        spots=options.get("spot_heights", True), us_records=us_records, site=site) for c in chosen]
    name = Path(document.path).stem if getattr(document, "path", None) else "Rilievo"
    r = write_parts(path, parts, crs=chosen[0].crs, name=name, site=site or name, contributors=contrib,
                    options=options, us_records=us_records, progress=progress, report=report, language=language)
    r.write_json()
    return r
