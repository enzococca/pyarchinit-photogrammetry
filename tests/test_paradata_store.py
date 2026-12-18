"""The site-level paradata of PyArchInit (licence, embargo, authors) read from its paradata store."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from xml.sax.saxutils import escape

from pyarchinit_photogrammetry.io.site_paradata import SiteParadata, embargo_in_force, licence_of
from pyarchinit_photogrammetry.pyarchinit.paradata_store import read_site_paradata, store_name, store_path

DATA = Path(__file__).parent / "data"
TODAY = date(2026, 12, 18)


def _store(path: Path, nodes) -> Path:
    """A paradata store as PyArchInit's ``ParadataStore`` writes it; ``nodes`` are ``(type, label, attrs)``."""
    body = []
    for i, (kind, label, attrs) in enumerate(nodes):
        blob = f'<data key="b">{escape(json.dumps(attrs))}</data>' if attrs is not None else ""
        body.append(f'<node id="n{i}"><data key="a">_s3d_node_type:{kind}</data>'
                    f'<data key="g"><y:ImageNode><y:NodeLabel>{escape(label)}</y:NodeLabel></y:ImageNode></data>'
                    f"{blob}</node>")
    path.write_text(
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns" xmlns:y="http://www.yworks.com/xml/graphml">'
        '<key id="b" for="node" attr.name="pyarchinit.paradata_attrs" attr.type="string"/>'
        '<key id="g" for="node" yfiles.type="nodegraphics"/>'
        '<key id="a" for="node" attr.name="description" attr.type="string"/>'
        f'<graph id="paradata_x" edgedefault="directed">{"".join(body)}</graph></graphml>',
        encoding="utf-8")
    return path


def _embargoes(tmp_path, *untils):
    nodes = [("EmbargoNode", "Embargo", None if u is None else {"until_date": u}) for u in untils]
    return read_site_paradata(_store(tmp_path / "p.graphml", nodes))


def test_slug_as_pyarchinit():
    assert store_name("Scavo Archeologico") == "paradata_scavo_archeologico.graphml"
    # s3dgraphy's ``_sito_slug``: every non-word character on its own, outer underscores stripped
    assert store_name(" Sito #1 ") == "paradata_sito__1.graphml"


def test_reads_licence_embargo_authors():
    sp = read_site_paradata(DATA / "paradata_store.graphml")
    assert sp == SiteParadata(licence={"spdx": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
                              embargoes=("2099-01-01",), authors=("Nome Finto",))
    assert sp.embargo == "2099-01-01" and not sp.held and sp.problem == ""
    assert embargo_in_force(sp, TODAY)


def test_old_value_names(tmp_path):
    p = tmp_path / "old.graphml"
    _store(p, [("LicenseNode", "x", {"license_type": "CC0-1.0"}), ("EmbargoNode", "y", {"embargo_end": "2001-02-03"})])
    # the url of a licence also stands in its own ``url`` key
    text = p.read_text(encoding="utf-8").replace(
        '<key id="b"', '<key id="u" for="node" attr.name="url" attr.type="string"/><key id="b"').replace(
        '<node id="n0">', '<node id="n0"><data key="u">https://example.org/cc0</data>')
    p.write_text(text, encoding="utf-8")
    sp = read_site_paradata(p)
    assert sp.licence == {"spdx": "CC0-1.0", "url": "https://example.org/cc0"}
    assert sp.embargoes == ("2001-02-03",)


def test_embargo_rules(tmp_path):
    yesterday, tomorrow = (TODAY - timedelta(days=1)).isoformat(), (TODAY + timedelta(days=1)).isoformat()
    assert not embargo_in_force(_embargoes(tmp_path, yesterday), TODAY)
    assert embargo_in_force(_embargoes(tmp_path, tomorrow), TODAY)
    missing = _embargoes(tmp_path, None)
    assert missing.embargoes == ("",) and missing.embargo == ""
    assert embargo_in_force(missing, TODAY)
    assert embargo_in_force(_embargoes(tmp_path, "presto"), TODAY)
    none = _embargoes(tmp_path)
    assert none.embargo is None and not embargo_in_force(none, TODAY)
    two = _embargoes(tmp_path, yesterday, "2099-01-01")
    assert embargo_in_force(two, TODAY) and two.embargo == "2099-01-01"
    assert _embargoes(tmp_path, "presto", yesterday).embargo == yesterday
    assert not embargo_in_force(None, TODAY)  # no store: nothing to hold


def test_unreadable_file_is_held(tmp_path):
    # a store that is there but cannot be read may hold an embargo nobody can see: the site is held, reported
    p = tmp_path / "bad.graphml"
    p.write_text("<graphml", encoding="utf-8")
    sp = read_site_paradata(p)
    assert sp.problem and sp.licence is None and sp.embargoes == () and sp.authors == () and sp.held
    assert embargo_in_force(sp, TODAY)
    folder = tmp_path / "dir.graphml"
    folder.mkdir()
    assert read_site_paradata(folder).held
    assert read_site_paradata(tmp_path / "none.graphml") is None  # only a store not found is absent


def test_store_not_placed_is_held():
    sp = read_site_paradata(None)
    assert sp.held and sp.problem == "store not placed"
    assert embargo_in_force(sp, TODAY)


def test_store_path_sqlite(pa_db):
    from pyarchinit_photogrammetry.pyarchinit.database import PyArchInitDB

    db = PyArchInitDB.from_sqlite(pa_db)
    try:
        assert store_path(db, "Saggio") == pa_db.resolve().parent / "paradata_saggio.graphml"
    finally:
        db.engine.dispose()


def test_store_path_postgres(monkeypatch, tmp_path):
    monkeypatch.setenv("PYARCHINIT_WORKSPACE_DIR", str(tmp_path))
    cfg = SimpleNamespace(server="postgres", host="db.example", port="", database="scavi")
    db = SimpleNamespace(is_postgres=True, sqlite_path=None, config=cfg, url="postgresql://utente@db.example/scavi")
    expected = tmp_path / "db_example_5432_scavi" / "Sito__1" / "paradata_sito__1.graphml"
    assert store_path(db, "Sito #1") == expected
    assert not expected.parent.exists()  # read only: no folder is made
    monkeypatch.delenv("PYARCHINIT_WORKSPACE_DIR")
    assert store_path(db, "Sito #1") == (Path.home() / "pyarchinit" / "pyarchinit_DB_folder"
                                         / "db_example_5432_scavi" / "Sito__1" / "paradata_sito__1.graphml")
    db.url = "postgresql://utente@db.example:6543/scavi"
    assert store_path(db, "S").parent.parent.name == "db_example_6543_scavi"
    assert store_path(SimpleNamespace(is_postgres=False, sqlite_path=None, url="mysql://h/d"), "S") is None


def test_licence_of():
    by = {"spdx": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
    a = SiteParadata(licence=by)
    assert licence_of([a, SiteParadata(licence=dict(by)), SiteParadata()]) == (by, "")
    assert licence_of([a, SiteParadata(licence={"spdx": "CC0-1.0", "url": ""})]) == (None, "several licences")
    assert licence_of([SiteParadata(licence={"spdx": "CC-BY-4.0", "url": "http://example.org/by"})]) == (
        {"spdx": "CC-BY-4.0", "url": ""}, "")
    assert licence_of([SiteParadata(licence={"spdx": "CC-BY-4.0", "url": "javascript:alert(1)"})])[0]["url"] == ""
    assert licence_of([]) == (None, "")
