"""The site-level paradata of PyArchInit (licence, embargo, authors) read from its paradata store."""
from __future__ import annotations

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from xml.sax.saxutils import escape

import pytest

from pyarchinit_photogrammetry.io.site_paradata import SEVERAL_LICENCES, SiteParadata, embargo_in_force, licence_of
from pyarchinit_photogrammetry.pyarchinit import paradata_store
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
    assert missing.embargoes == ("",) and missing.embargo is None
    assert embargo_in_force(missing, TODAY)
    presto = _embargoes(tmp_path, "presto")
    assert embargo_in_force(presto, TODAY) and presto.embargo is None
    # only YYYY-MM-DD is a date, whatever the Python version (3.11 would read "20010101" as a date)
    assert embargo_in_force(_embargoes(tmp_path, "20010101"), TODAY)
    assert embargo_in_force(_embargoes(tmp_path, "2001-W01-1"), TODAY)
    none = _embargoes(tmp_path)
    assert none.embargo is None and not embargo_in_force(none, TODAY)
    two = _embargoes(tmp_path, yesterday, "2099-01-01")
    assert embargo_in_force(two, TODAY) and two.embargo == "2099-01-01"
    # an unreadable date is no date to show: the site is held without one
    assert _embargoes(tmp_path, "presto", yesterday).embargo is None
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


@pytest.fixture
def no_qgis(monkeypatch, tmp_path):
    """No QGIS settings: never the user's real profile."""
    monkeypatch.setattr(paradata_store, "qgis_settings_path", lambda: tmp_path / "no_qgis" / "QGIS3.ini")


def test_store_path_postgres(monkeypatch, tmp_path, no_qgis):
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
    assert licence_of([a, SiteParadata(licence={"spdx": "CC0-1.0", "url": ""})]) == (None, SEVERAL_LICENCES)
    assert licence_of([SiteParadata(licence={"spdx": "CC-BY-4.0", "url": "http://example.org/by"})]) == (
        {"spdx": "CC-BY-4.0", "url": ""}, "")
    assert licence_of([SiteParadata(licence={"spdx": "CC-BY-4.0", "url": "javascript:alert(1)"})])[0]["url"] == ""
    assert licence_of([]) == (None, "")


def test_qgis_workspace_setting(monkeypatch, tmp_path):
    """PyArchInit copies the QGIS setting ``pyarchinit/paradata_workspace`` into the env var only inside QGIS:
    read it from the default profile's QGIS3.ini (env var first, then QGIS, then the default root)."""
    ini = tmp_path / "QGIS3.ini"
    ini.write_text("[General]\nfoo=1\n\n[pyarchinit]\nparadata_workspace=" + str(tmp_path / "ws").replace("\\", "\\\\") + "\n",
                   encoding="utf-8")
    monkeypatch.setattr(paradata_store, "qgis_settings_path", lambda: ini)
    monkeypatch.delenv("PYARCHINIT_WORKSPACE_DIR", raising=False)
    db = SimpleNamespace(is_postgres=True, sqlite_path=None, url="postgresql://u@h/d")
    assert store_path(db, "S") == tmp_path / "ws" / "h_5432_d" / "S" / "paradata_s.graphml"
    monkeypatch.setenv("PYARCHINIT_WORKSPACE_DIR", str(tmp_path / "env"))
    assert store_path(db, "S").parents[2] == tmp_path / "env"
    monkeypatch.delenv("PYARCHINIT_WORKSPACE_DIR")
    ini.write_text('[pyarchinit]\nparadata_workspace="C:\\\\Dati, scavi"\n', encoding="utf-8")
    assert paradata_store._qgis_workspace() == "C:\\Dati, scavi"
    ini.write_text("[pyarchinit]\nparadata_workspace=\n", encoding="utf-8")
    assert store_path(db, "S").parents[2] == Path.home() / "pyarchinit" / "pyarchinit_DB_folder"
    ini.write_text("not an ini [", encoding="utf-8")
    assert store_path(db, "S").parents[2] == Path.home() / "pyarchinit" / "pyarchinit_DB_folder"


def test_qgis_settings_path_by_platform(monkeypatch, tmp_path):
    """The QGIS3.ini of the profile QGIS opens (``profiles.ini`` ``[core] defaultProfile``, else ``default``); on
    macOS QSettings files it under the organisation domain ``qgis.org``. Fake home: never the user's real files."""
    monkeypatch.setattr(paradata_store, "_home", lambda: tmp_path)
    mac = tmp_path / "Library" / "Application Support" / "QGIS" / "QGIS3" / "profiles"
    monkeypatch.setattr(paradata_store.sys, "platform", "darwin")
    assert paradata_store.qgis_settings_path() == mac / "default" / "qgis.org" / "QGIS3.ini"
    mac.mkdir(parents=True)
    (mac / "profiles.ini").write_text("[core]\ndefaultProfile=scavo\n", encoding="utf-8")
    assert paradata_store.qgis_settings_path() == mac / "scavo" / "qgis.org" / "QGIS3.ini"
    (mac / "profiles.ini").write_text("[core]\ndefaultProfile=../../fuori\n", encoding="utf-8")
    assert paradata_store.qgis_settings_path() == mac / "default" / "qgis.org" / "QGIS3.ini"
    monkeypatch.setattr(paradata_store.sys, "platform", "linux")
    assert paradata_store.qgis_settings_path() == (tmp_path / ".local" / "share" / "QGIS" / "QGIS3" / "profiles"
                                                   / "default" / "QGIS" / "QGIS3.ini")
    monkeypatch.setattr(paradata_store.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    assert paradata_store.qgis_settings_path() == (tmp_path / "roaming" / "QGIS" / "QGIS3" / "profiles" / "default"
                                                   / "QGIS" / "QGIS3.ini")


def test_qgis_value_as_qsettings_writes_it(monkeypatch, tmp_path):
    """QSettings (Qt 5) writes non-ASCII characters as ``\\xHHHH`` and escapes a following hex digit too; a broken
    unrelated line elsewhere in the file does not hide the setting."""
    ini = tmp_path / "QGIS3.ini"
    monkeypatch.setattr(paradata_store, "qgis_settings_path", lambda: ini)
    ini.write_text("[General]\nriga rotta senza uguale\n\n[pyarchinit]\n"
                   "paradata_workspace=/Users/x/Citt\\xe0\\x31 vecchia\n", encoding="utf-8")
    assert paradata_store._qgis_workspace() == "/Users/x/Citt\u00e01 vecchia"
    ini.write_text('[pyarchinit]\nparadata_workspace="/dati/caf\\xe9, \\\\scavi"\n', encoding="utf-8")
    assert paradata_store._qgis_workspace() == "/dati/caf\u00e9, \\scavi"


def test_postgres_store_not_found_is_named(tmp_path):
    p = tmp_path / "h_5432_d" / "S" / "paradata_s.graphml"
    sp = read_site_paradata(p, postgres=True)
    assert sp == SiteParadata(problem=f"paradata store not found for a PostgreSQL database: looked in {p.parent}")
    assert not sp.held and not embargo_in_force(sp, TODAY)
    assert read_site_paradata(p) is None


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="needs POSIX permissions and a non-root user")
def test_unsearchable_folder_is_held(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    store = _store(locked / "paradata_s.graphml", [("EmbargoNode", "e", {"until_date": "2099-01-01"})])
    locked.chmod(0)
    try:
        sp = read_site_paradata(store)
        assert sp.held and sp.problem and embargo_in_force(sp, TODAY)
    finally:
        locked.chmod(0o755)


# ---------------------------------------------------------------- the attachments of the units (bridge)
def _jpeg(path: Path, value: int = 90) -> Path:
    import numpy as np
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.full((40, 60, 3), value, np.uint8)).save(path)
    return path


def test_media_rows_and_source(pa_db, tmp_path, monkeypatch, no_qgis):
    import sqlite3

    from pyarchinit_photogrammetry.pyarchinit import PyArchInit
    from pyarchinit_photogrammetry.pyarchinit.media import register_media

    local = _jpeg(tmp_path / "foto" / "pianta.jpg")
    resize = _jpeg(tmp_path / "media" / "resize" / "persa_r.jpg", 150)
    with sqlite3.connect(pa_db) as con:
        id_us1 = con.execute("SELECT id_us FROM us_table WHERE sito='Saggio' AND area='1' AND us='1'").fetchone()[0]
        id_us2 = con.execute("SELECT id_us FROM us_table WHERE sito='Saggio' AND area='1' AND us='2'").fetchone()[0]
        id_doc = con.execute("SELECT max(id_us) + 1 FROM us_table").fetchone()[0]
        con.execute("INSERT INTO us_table (id_us, sito, area, us, unita_tipo) VALUES (?, 'Saggio', '1', 'D.1', 'DOC')",
                    (id_doc,))
        first = con.execute("SELECT coalesce(max(id_media), 0) + 1 FROM media_table").fetchone()[0]
        media = [(first + 2, str(local), "Pianta del saggio"), (first, "s3://archivio/scavo/remota.jpg", "Remota"),
                 (first + 1, str(tmp_path / "foto" / "persa.jpg"), "Persa")]
        for id_media, path, text in media:
            con.execute("INSERT INTO media_table (id_media, mediatype, filename, filetype, filepath, descrizione) "
                        "VALUES (?, 'image', ?, 'jpg', ?, ?)", (id_media, Path(path).stem, path, text))
            for id_entity in (id_doc, id_us1):
                con.execute("INSERT INTO media_to_entity_table (id_entity, entity_type, table_name, id_media) "
                            "VALUES (?, 'US', 'us_table', ?)", (id_entity, id_media))
        con.execute("INSERT INTO media_thumb_table (id_media, mediatype, media_thumb_filename, filetype, path_resize) "
                    "VALUES (?, 'image', 'persa_t.jpg', 'jpg', 'persa_r.jpg')", (first + 1,))
        # the same id under another kind of record, a unit not asked for: neither of them counts
        con.execute("INSERT INTO media_to_entity_table (id_entity, entity_type, table_name, id_media) "
                    "VALUES (?, 'SITO', 'site_table', ?)", (id_doc, first + 2))
        con.execute("INSERT INTO media_to_entity_table (id_entity, entity_type, table_name, id_media) "
                    "VALUES (?, 'US', 'us_table', ?)", (id_us2, first))

    pa = PyArchInit.connect()
    rows = pa.media_rows([id_us1, id_doc])
    assert sorted(rows) == sorted([id_us1, id_doc])
    for id_us in (id_us1, id_doc):
        remote, missing, here = rows[id_us]
        assert [m["id_media"] for m in rows[id_us]] == [first, first + 1, first + 2]
        assert remote == {"id_media": first, "filepath": "s3://archivio/scavo/remota.jpg", "filetype": "jpg",
                          "mediatype": "image", "descrizione": "Remota", "original": None, "resize": None,
                          "thumb": None, "remote": True}
        assert missing["original"] is None and not missing["remote"] and missing["thumb"] is None
        assert missing["resize"] == resize
        assert here["original"] == local and not here["remote"] and here["descrizione"] == "Pianta del saggio"
    assert pa.media_rows([]) == {} and pa.media_rows([id_us2 + 1000]) == {}

    _store(pa_db.parent / "paradata_saggio.graphml",
           [("LicenseNode", "CC-BY-4.0", {"spdx_id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"})])
    us_rows = [{"id_us": id_us1, "sito": "Saggio"}, {"id_us": id_doc, "sito": "Saggio"}]
    source = pa.paradata_source(us_rows, ["Saggio", "Altro"], today=TODAY)
    assert source.media == rows and source.today == TODAY
    assert source.sites["Saggio"].licence["spdx"] == "CC-BY-4.0" and source.sites["Altro"] is None
    assert pa.paradata_source(us_rows, ["Saggio"]).today == date.today()

    # a store that cannot be placed holds the site; PostgreSQL names the folder of a store not found
    placed = paradata_store.store_path
    monkeypatch.setattr(paradata_store, "store_path", lambda db, sito: None)
    assert pa.paradata_source(us_rows, ["Saggio"]).sites["Saggio"].held
    monkeypatch.setattr(paradata_store, "store_path", placed)
    monkeypatch.setenv("PYARCHINIT_WORKSPACE_DIR", str(tmp_path / "ws"))
    monkeypatch.setattr(pa.db, "is_postgres", True)
    sp = pa.paradata_source([], ["Saggio"]).sites["Saggio"]
    assert sp.problem.startswith("paradata store not found for a PostgreSQL database") and not sp.held
    monkeypatch.setattr(pa.db, "is_postgres", False)

    # us_media as before the move of the folders into _preview_dirs, also with media_root
    a = register_media(pa.db, _jpeg(tmp_path / "foto" / "us2.jpg", 60), links=[("US", id_us2)])
    got = [m for m in pa.us_media("Saggio", "1", "2") if m["id_media"] == a][0]
    assert got["path"] == tmp_path / "foto" / "us2.jpg"
    assert got["thumb"].parent == tmp_path / "media" / "thumb" and got["resize"].parent == tmp_path / "media" / "resize"
    pm = PyArchInit(pa.db, media_root=tmp_path / "m")
    assert pm._preview_dirs() == (tmp_path / "m" / "thumb", tmp_path / "m" / "resize")
    b = register_media(pm.db, _jpeg(tmp_path / "foto" / "us3.jpg", 30), links=[("US", pm.us_id("Saggio", "1", "3"))],
                       **pm._media_dirs())
    got = [m for m in pm.us_media("Saggio", "1", "3") if m["id_media"] == b][0]
    assert got["thumb"].parent == tmp_path / "m" / "thumb" and got["resize"].parent == tmp_path / "m" / "resize"
    assert pa._preview_dirs() == (tmp_path / "media" / "thumb", tmp_path / "media" / "resize")


def test_source_without_media_tables(pa_db, no_qgis):
    """An old PyArchInit database without the media tables: no attachments, a problem for the report, no failure."""
    import sqlite3

    from pyarchinit_photogrammetry.pyarchinit import PyArchInit

    with sqlite3.connect(pa_db) as con:
        id_us1 = con.execute("SELECT id_us FROM us_table WHERE sito='Saggio' AND us='1'").fetchone()[0]
        con.execute("DROP TABLE media_to_entity_table")
    source = PyArchInit.connect().paradata_source([{"id_us": id_us1, "sito": "Saggio"}], ["Saggio"], today=TODAY)
    assert source.media == {} and source.sites["Saggio"] is None
    assert source.problems == ["attachments not readable: no table media_to_entity_table"]


def test_relative_media_paths(pa_db, tmp_path, monkeypatch, no_qgis):
    """A relative ``filepath`` is read in PyArchInit's media folder (``media_root``, else the parent of the
    thumbnails), never in the folder the program runs from."""
    import sqlite3

    from pyarchinit_photogrammetry.pyarchinit import PyArchInit

    in_media = _jpeg(tmp_path / "media" / "foto" / "relativa.jpg")
    in_root = _jpeg(tmp_path / "m" / "foto" / "relativa.jpg")
    cwd = tmp_path / "cwd"
    _jpeg(cwd / "foto" / "solo_qui.jpg")
    monkeypatch.chdir(cwd)
    with sqlite3.connect(pa_db) as con:
        id_us1 = con.execute("SELECT id_us FROM us_table WHERE sito='Saggio' AND us='1'").fetchone()[0]
        first = con.execute("SELECT coalesce(max(id_media), 0) + 1 FROM media_table").fetchone()[0]
        for id_media, path in ((first, "foto/relativa.jpg"), (first + 1, "foto/solo_qui.jpg")):
            con.execute("INSERT INTO media_table (id_media, mediatype, filename, filetype, filepath) "
                        "VALUES (?, 'image', 'x', 'jpg', ?)", (id_media, path))
            con.execute("INSERT INTO media_to_entity_table (id_entity, entity_type, table_name, id_media) "
                        "VALUES (?, 'US', 'us_table', ?)", (id_us1, id_media))
    pa = PyArchInit.connect()
    rel, cwd_only = pa.media_rows([id_us1])[id_us1]
    assert rel["original"] == in_media and cwd_only["original"] is None and rel["filepath"] == "foto/relativa.jpg"
    rel, cwd_only = PyArchInit(pa.db, media_root=tmp_path / "m").media_rows([id_us1])[id_us1]
    assert rel["original"] == in_root and cwd_only["original"] is None


def test_one_broken_filepath_skips_only_its_attachment(pa_db, tmp_path, monkeypatch, no_qgis):
    """A ``filepath`` the system refuses to look at (name too long, no permission) leaves out that attachment
    alone, with its reason among the problems; the other attachments and the paradata are read."""
    import errno
    import sqlite3

    from pyarchinit_photogrammetry.pyarchinit import PyArchInit

    good = _jpeg(tmp_path / "foto" / "buona.jpg")
    broken = tmp_path / "foto" / ("x" * 300 + ".jpg")
    with sqlite3.connect(pa_db) as con:
        id_us1 = con.execute("SELECT id_us FROM us_table WHERE sito='Saggio' AND us='1'").fetchone()[0]
        first = con.execute("SELECT coalesce(max(id_media), 0) + 1 FROM media_table").fetchone()[0]
        for id_media, path in ((first, str(broken)), (first + 1, str(good))):
            con.execute("INSERT INTO media_table (id_media, mediatype, filename, filetype, filepath) "
                        "VALUES (?, 'image', 'x', 'jpg', ?)", (id_media, path))
            con.execute("INSERT INTO media_to_entity_table (id_entity, entity_type, table_name, id_media) "
                        "VALUES (?, 'US', 'us_table', ?)", (id_us1, id_media))
    exists = Path.exists

    def refusing(self, *args, **kwargs):
        if self.name.startswith("xxxx"):
            raise OSError(errno.ENAMETOOLONG, "File name too long", str(self))
        return exists(self, *args, **kwargs)
    monkeypatch.setattr(Path, "exists", refusing)
    _store(pa_db.parent / "paradata_saggio.graphml", [("LicenseNode", "CC-BY-4.0", {"spdx_id": "CC-BY-4.0"})])
    source = PyArchInit.connect().paradata_source([{"id_us": id_us1, "sito": "Saggio"}], ["Saggio"], today=TODAY)
    assert [m["id_media"] for m in source.media[id_us1]] == [first + 1]
    assert source.media[id_us1][0]["original"] == good
    assert source.problems == ["attachment not readable: File name too long"]
    assert "xxxx" not in " ".join(source.problems)  # never the path
    assert source.sites["Saggio"].licence["spdx"] == "CC-BY-4.0"
