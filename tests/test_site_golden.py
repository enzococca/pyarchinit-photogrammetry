"""Today's site, pinned: the data files and the manifest of a site built without the paradata stay byte for byte
those of before (the viewer, ``app/`` and ``index.html``, are left out: they change on purpose)."""
from __future__ import annotations

import hashlib
import json

from test_site_records import SITE, _unit_rows, _units_document

GOLDEN_RECORDS = {
    "data/drawings.geojson": "76399dbaee08b3c31febb634736d288b3a624bf75250273f5f66dae55c12ef96",
    "data/records.json": "cb2eb04119fa8ddc1311278f4b1bd3cf10b6c0f0f20315117b7c34e6a6bc7089",
    "data/units.geojson": "726e03a3cd0c05a6ca7ccb452080278e93e1c49c3c9a8dd0cf2ee0551dbdf363",
    "site.json": "f68a3d32a359a4c730df37430084378f0b8c8f207ae2b266845a90922c84eb8a",
}

GOLDEN_VOLUMES = {
    "data/proxies.glb": "90157ebdf9b774996c1a3af9936c0b51d7b55f5491aef70ce4328854fbe54127",
    "data/proxies.json": "07c61d23e62a6d7a1ac5c0bd18fe9f8e7c8a94befb9f32533e9987da356050eb",
    "data/units.geojson": "0b6982cb9aceebca515ec54c8b0f58f691ffb080d783c4c1469e171a772308f7",
    "site.json": "920ee118b04bf6ed2ea59c84aa9f0aefa5b3b16f3e5b4875bff35001c7b60bc1",  # + the US columns named
}


def _digests(site) -> dict[str, str]:
    """``{path: sha256}`` of every file under ``data/`` and of ``site.json`` without what changes from build to
    build (``created``, ``generator``, ``build.size``), dumped with sorted keys."""
    out = {str(p.relative_to(site).as_posix()): hashlib.sha256(p.read_bytes()).hexdigest()
           for p in sorted((site / "data").rglob("*")) if p.is_file()}
    manifest = json.loads((site / "site.json").read_text(encoding="utf-8"))
    for key in ("created", "generator"):
        manifest.pop(key, None)
    manifest.get("build", {}).pop("size", None)
    out["site.json"] = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode("utf-8")).hexdigest()
    return out


def _volumes_document(folder):
    """A project with one chunk in EPSG:32633, two unit polygons and their volumes: two boxes as PLY under the
    chunk's ``proxies/`` with their entries as the program writes them. No photogrammetry."""
    import trimesh
    from shapely.geometry import box

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.archaeo.stratigraphy import UnitPolygon

    folder.mkdir(parents=True, exist_ok=True)
    doc = ppg.Document()
    doc.meta["sito"] = SITE
    ch = doc.add_chunk("Saggio 1")
    ch.crs = "EPSG:32633"
    doc.save(folder / "progetto.ppg")
    shapes = [(box(1000.0, 5000.0, 1002.0, 5002.0), "12", (100.0, 100.4)),
              (box(1003.0, 5000.0, 1005.0, 5002.0), "14", (99.8, 100.1))]
    ch.meta["drawings"] = {"units": [UnitPolygon(s, us=us, area="1", sito=SITE).to_dict() for s, us, _z in shapes]}
    proxies = ch.data_dir / "proxies"
    proxies.mkdir(parents=True, exist_ok=True)
    entries = []
    for shape, us, (bottom, top) in shapes:
        x0, y0, x1, y1 = shape.bounds
        mesh = trimesh.creation.box(bounds=[[x0, y0, bottom], [x1, y1, top]])
        path = proxies / f"US{us}.ply"
        mesh.export(path)
        entries.append({"name": f"US{us}", "us": us, "area": "1", "tipo": "US", "sito": SITE,
                        "file": f"proxies/US{us}.ply", "volume_m3": round(float(mesh.volume), 4),
                        "area_m2": round(shape.area, 4), "z_top": [top, top], "z_bottom": [bottom, bottom],
                        "base": "thickness", "thickness": round(top - bottom, 4)})
    ch.meta["proxies"] = entries
    doc.save()
    return doc


def test_a_site_with_records_is_the_one_of_before(tmp_path):
    doc = _units_document(tmp_path / "progetto")
    site = doc.export_site(tmp_path / "site", products=("units", "drawings"), unit_records=_unit_rows()).parent
    assert _digests(site) == GOLDEN_RECORDS


def test_a_site_with_volumes_is_the_one_of_before(tmp_path):
    doc = _volumes_document(tmp_path / "progetto")
    site = doc.export_site(tmp_path / "site", products=("units", "proxies")).parent
    assert _digests(site) == GOLDEN_VOLUMES
