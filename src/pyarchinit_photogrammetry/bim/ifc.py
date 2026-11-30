"""IFC 4.3 export of photogrammetric models for BIM / HBIM: the IFC of one chunk and that of the unit proxies.

Both are written by the program's single IFC writer, :mod:`.project` (the same skeleton, georeference, stable
GlobalIds and validation as the IFC of the whole project), with the program's content only. The survey mesh becomes
an ``IfcGeographicElement`` (TERRAIN); meshes split by stratigraphic unit become one element per US
(``IfcGeographicElement`` USERDEFINED, ObjectType the unit's type) with a ``PyArchInit_US`` property set (site, area,
US, type, description, periods). Coordinates are stored relative to a local origin and georeferenced with
``IfcMapConversion`` + ``IfcProjectedCRS`` so that large map coordinates keep full precision.

A unit whose US form has a ``node_uuid`` (the id of its node in the Extended Matrix / s3dgraphy, which StratiGraph
shares) gets it as its ``GlobalId`` (:func:`global_id`): the same unit has the same identifier in the matrix, in
PyArchInit and in the BIM model; the other elements get stable ids (:func:`.project.stable_global_id`). The
stratigraphic relations of the forms are ``IfcRelConnectsElements``, one per fact
(:func:`archaeo.stratigraphy.stratigraphic_edges`), named after the relation and described by the edge of the
Extended Matrix.

Since 2.2 the files are IFC 4.3 (``IFC4X3_ADD2``) and the sets are named ``PyArchInit_*`` (``Pset_`` and ``Qto_`` are
reserved for buildingSMART's own sets): see :data:`.project.RENAMED`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import project as host
from .project import PSET_QUOTA, PSET_SURVEY, PSET_US, QTO_UNITS, QTO_US, SCHEMA, _require, plain  # noqa: F401


@dataclass
class IfcElement:
    mesh: object  # trimesh.Trimesh in world coordinates
    name: str
    ifc_class: str = "IfcGeographicElement"
    predefined_type: str | None = "TERRAIN"
    psets: dict[str, dict] = field(default_factory=dict)
    color: tuple[float, float, float] | None = None  # 0..1 RGB
    quantities: dict[str, float] = field(default_factory=dict)  # PyArchInit_US_Quantities: NetVolume, GrossArea...
    material: str | None = None
    group: str | None = None  # IfcGroup (e.g. "Periodo 1 - Fase 2")
    key: str | None = None  # identifier used by ``relations``
    global_id: str | None = None  # IFC GlobalId (default a stable one derived from the file and the element)
    object_type: str | None = None


def global_id(node_uuid) -> str | None:
    """The IFC ``GlobalId`` of a unit from the ``node_uuid`` of its US form (the 22 characters of
    IFC for the same UUID), None when it is not a UUID."""
    return host.node_global_id(node_uuid)


def export_ifc(path: str | Path, elements: list[IfcElement], crs: str | None = None, project: str = "Rilievo",
               site: str = "Sito", origin: np.ndarray | None = None, progress=None,
               relations: list[tuple[str, str, str]] | None = None, spot_heights: list[dict] | None = None) -> Path:
    """Write IFC 4.3. ``relations``: ``(key_a, relation, key_b[, edge])`` between elements
    (stratigraphic relationships), written as ``IfcRelConnectsElements`` named after the relation
    and described by ``edge`` (of the Extended Matrix) when given. Elements with a ``global_id``
    keep it (once: a second element with the same id gets a stable one of its own).
    ``spot_heights``: points ``{"x", "y", "z", "name", "props"}`` (world) written as
    ``IfcAnnotation`` (SURVEY, object type ``SpotHeight``) with ``props`` in ``PyArchInit_Quota``."""
    chunk = host._Label(project)
    part = host.Part(chunk)
    for i, e in enumerate(elements):
        part.before.append(host.Element(e.mesh, e.name, e.ifc_class, e.predefined_type, e.object_type,
                                        psets=dict(e.psets), color=e.color, quantities=dict(e.quantities),
                                        material=e.material, group=e.group, key=e.key, global_id=e.global_id,
                                        stable_key=(project, "element", i, e.name)))
    part.spots = [q for q in (spot_heights or []) if q.get("z") is not None]
    part.relations = list(relations or [])
    # the relations need the elements written: put them all after (no contributors run here)
    part.after, part.before = part.before, []
    return _write([part], path, crs, project, site, origin, progress)


def _write(parts, path, crs, project, site, origin=None, progress=None) -> Path:
    r = host.write_parts(path, parts, crs=crs, name=project, site=site or project, origin=origin, progress=progress)
    return r.path


def split_mesh_by_units(mesh_world, units) -> list[tuple[object, object]]:
    """Faces whose centroid falls inside each unit polygon (plan view). Returns ``[(unit, submesh)]``."""
    from shapely import contains_xy

    centers = mesh_world.triangles_center
    out = []
    for u in units:
        inside = contains_xy(u.geometry, centers[:, 0], centers[:, 1])
        if inside.any():
            out.append((u, mesh_world.submesh([np.nonzero(inside)[0]], append=True)))
    return out


def spot_heights(quote: list[dict]) -> list[dict]:
    """Spot heights of the project (``x``, ``y`` and the columns of ``pyarchinit_quote``; with
    ``precisione_q``, the standard deviation of the height) as points for :func:`export_ifc`."""
    return host.spot_heights(quote)


def export_chunk_ifc(chunk, path: str | Path, units=None, us_records: dict | None = None,
                     site: str | None = None, include_survey: bool = True, progress=None,
                     quote: list[dict] | None = None) -> Path:
    """Export the chunk model to IFC 4.3. ``units`` (list of :class:`UnitPolygon`) splits the
    mesh into one element per stratigraphic unit; ``us_records`` maps US numbers to the
    PyArchInit attributes to store in ``PyArchInit_US``. ``quote``: the spot heights of
    the project (default those saved in the chunk), with their precision when estimated."""
    import trimesh

    from ..archaeo.stratigraphy import stratigraphic_edges

    mesh = chunk.model
    if mesh is None:
        raise RuntimeError("build the model first")
    mesh = trimesh.Trimesh(np.asarray(mesh.vertices, float), np.asarray(mesh.faces), process=False)
    mesh.apply_transform(np.asarray(chunk.transform, float))
    ckey = host.chunk_key(chunk)
    part = host.Part(chunk)
    if include_survey:
        part.before.append(host.Element(mesh, f"Rilievo fotogrammetrico - {chunk.label}",
                                        stable_key=(ckey, "survey"),
                                        psets={PSET_SURVEY: {"Chunk": chunk.label, "CRS": chunk.crs,
                                                             "Faces": int(len(mesh.faces))}}))
    els, declared = host.surface_elements(mesh, units or [], ckey, us_records, site)
    part.after = els
    part.relations = stratigraphic_edges(declared)
    if quote is None:
        quote = ((chunk.meta or {}).get("drawings") or {}).get("quote") or []
    part.spots = spot_heights(quote)
    return _write([part], path, chunk.crs, chunk.label, site or chunk.label, progress=progress)


def read_ifc_elements(path: str | Path) -> list[dict]:
    """Elements of an IFC file with their mesh in world coordinates and property sets
    (``[{"name", "ifc_class", "vertices", "faces", "psets"}]``): for previews and checks. Reads IFC4 and IFC 4.3."""
    _require()
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element as ue

    f = ifcopenshell.open(str(path))
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    offset = np.zeros(3)
    for mc in f.by_type("IfcMapConversion"):
        offset = np.array([mc.Eastings or 0.0, mc.Northings or 0.0, mc.OrthogonalHeight or 0.0], float)
    out = []
    for e in f.by_type("IfcProduct"):
        if e.Representation is None or e.is_a("IfcSpatialElement"):
            continue
        try:
            shp = ifcopenshell.geom.create_shape(settings, e)
        except Exception:
            continue
        v = np.array(shp.geometry.verts, float).reshape(-1, 3) + offset
        fc = np.array(shp.geometry.faces, int).reshape(-1, 3)
        out.append({"name": e.Name, "ifc_class": e.is_a(), "global_id": e.GlobalId, "vertices": v, "faces": fc,
                    "psets": {k: {kk: vv for kk, vv in val.items() if kk != "id"}
                              for k, val in ue.get_psets(e).items()}})
    return out


_plain = plain


def export_proxies_ifc(proxies, path: str | Path, crs: str | None = None, us_records: dict | None = None,
                       site: str | None = None, survey_mesh=None, project: str = "Rilievo", progress=None,
                       chunk=None) -> Path:
    """IFC 4.3 with one solid ``IfcGeographicElement`` per unit proxy (see :mod:`archaeo.proxies`):
    quantities for the bill of quantities (``PyArchInit_US_Quantities``: NetVolume, GrossArea, Height,
    elevations), the US form in ``PyArchInit_US``, a material per formation, groups per
    period/phase, the ``node_uuid`` of the form as ``GlobalId`` and the stratigraphic
    relationships as ``IfcRelConnectsElements`` (see the module docstring).
    ``survey_mesh`` (world coordinates) adds the photogrammetric surface as context; ``chunk`` (optional) gives the
    ids of the elements the same ones as in the IFC of the project."""
    from ..archaeo.stratigraphy import stratigraphic_edges

    label = chunk if chunk is not None else host._Label(project, crs=crs)
    ckey = host.chunk_key(label)
    part = host.Part(label)
    if survey_mesh is not None:
        part.before.append(host.Element(survey_mesh, f"Rilievo fotogrammetrico - {project}", color=(0.8, 0.8, 0.8),
                                        stable_key=(ckey, "survey")))
    els, declared = host.proxy_elements(proxies, ckey, us_records, site)
    part.after = els
    part.relations = stratigraphic_edges(declared)
    return _write([part], path, crs, project, site or project, progress=progress)
