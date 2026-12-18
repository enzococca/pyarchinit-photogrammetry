"""PyArchInit's site-level paradata (licence, embargo, authors) read from its paradata store, read only.

PyArchInit keeps the ``AuthorNode``, ``LicenseNode`` and ``EmbargoNode`` of a site in a GraphML file written by
s3dgraphy's ``ParadataStore`` (``s3dgraphy/sync/paradata_store.py`` 1.6.0.dev197, the version PyArchInit
``Stratigraph_00001`` pins), placed by ``s3dgraphy/sync/_workspace.py``. This module finds and reads that file with
the standard library only: keys by their ``attr.name`` (never by id), nodes typed by the ``_s3d_node_type:<Class>``
marker of their description, values from the JSON blob of ``pyarchinit.paradata_attrs``.
"""
from __future__ import annotations

import configparser
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from sqlalchemy.engine import make_url

from ..io.site_paradata import SEVERAL_LICENCES, SiteParadata

NS = "{http://graphml.graphdrawing.org/xmlns}"
NODE_LABEL = "{http://www.yworks.com/xml/graphml}NodeLabel"
MARKER = re.compile(r"_s3d_node_type:([A-Za-z_][A-Za-z0-9_]*)")
NOT_PLACED = "store not placed"


def store_name(sito: str) -> str:
    """The file name of a site's store: s3dgraphy's ``_sito_slug`` (each non-word character an underscore,
    outer underscores stripped, lower case)."""
    slug = re.sub(r"\W", "_", str(sito)).strip("_").lower()
    return f"paradata_{slug}.graphml"


def _safe(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", text)


def qgis_settings_path() -> Path:
    """The settings file of QGIS's default profile (``QgsSettings``), where PyArchInit keeps its options."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path.home() / ".local" / "share"
    return base / "QGIS" / "QGIS3" / "profiles" / "default" / "QGIS" / "QGIS3.ini"


def _qgis_workspace() -> str:
    """PyArchInit's QGIS setting ``pyarchinit/paradata_workspace`` (copied into ``PYARCHINIT_WORKSPACE_DIR`` only
    inside QGIS, ``pyarchinitPlugin.initGui``), read only; ``""`` when not set or not readable."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(qgis_settings_path(), encoding="utf-8")
        value = parser.get("pyarchinit", "paradata_workspace", fallback="")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return ""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':  # QSettings quotes values with special characters
        value = value[1:-1]
    return value.replace("\\\\", "\\")  # and doubles every backslash


def workspace_root() -> Path:
    """The root of PyArchInit's PostgreSQL stores: ``$PYARCHINIT_WORKSPACE_DIR``, then the QGIS setting
    ``pyarchinit/paradata_workspace``, then ``~/pyarchinit/pyarchinit_DB_folder``."""
    root = os.environ.get("PYARCHINIT_WORKSPACE_DIR") or _qgis_workspace()
    return Path(root).expanduser() if root else Path.home() / "pyarchinit" / "pyarchinit_DB_folder"


def store_path(db, sito: str) -> Path | None:
    """Where PyArchInit keeps the store of ``sito`` for the database ``db``; None when it cannot be placed.

    SQLite: beside the database file. PostgreSQL (``_workspace._resolve_workspace_dir``):
    ``<root>/<host>_<port>_<dbname>/<sito>/``, root from :func:`workspace_root`, the connection read from the
    database URL as s3dgraphy reads the engine's. Nothing is created.
    """
    if getattr(db, "is_postgres", False):
        engine = getattr(db, "engine", None)
        try:
            url = engine.url if engine is not None else make_url(db.url)
        except Exception:
            return None
        root = workspace_root()
        slug = _safe(f"{url.host or 'unknown_host'}_{url.port or '5432'}_{url.database or 'unknown_db'}")
        return root / slug / _safe(str(sito)) / store_name(sito)
    path = getattr(db, "sqlite_path", None)
    if path is None:
        return None
    return Path(path).parent / store_name(sito)


def _blob(text: str | None) -> dict:
    try:
        value = json.loads(text or "")
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def read_site_paradata(path: Path | None, *, postgres: bool = False) -> SiteParadata | None:
    """The licence, embargoes and authors in a site's store.

    ``path`` None (the store could not be placed) -> a held site; no file -> None (absent); a file that is there
    but cannot be read -> a held site with ``problem`` set (it may hold an embargo nobody can see). The reason of an
    embargo is never read out. With ``postgres`` a store not found is still absent but named in ``problem`` (the
    folder looked in), since its place depends on settings this program may not see.
    """
    if path is None:
        return SiteParadata(held=True, problem=NOT_PLACED)
    path = Path(path)
    try:
        path.stat()  # inside the try: an unsearchable folder is held, never taken for "absent"
    except (FileNotFoundError, NotADirectoryError):
        if postgres:
            return SiteParadata(problem=f"paradata store not found for a PostgreSQL database: looked in {path.parent}")
        return None
    except OSError as exc:
        return SiteParadata(held=True, problem=f"paradata store unreadable: {exc}")
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError, UnicodeDecodeError, ValueError) as exc:
        return SiteParadata(held=True, problem=f"paradata store unreadable: {exc}")
    keys = {k.get("attr.name"): k.get("id") for k in root.iter(f"{NS}key") if k.get("attr.name")}
    desc_key, attrs_key, url_key = keys.get("description"), keys.get("pyarchinit.paradata_attrs"), keys.get("url")

    licences: list[dict] = []
    embargoes: list[str] = []
    authors: list[str] = []
    for node in root.iter(f"{NS}node"):
        data = {d.get("key"): d.text for d in node.findall(f"{NS}data")}
        marker = MARKER.search(data.get(desc_key) or "") if desc_key else None
        if marker is None:
            continue
        kind = marker.group(1)
        if kind not in ("LicenseNode", "EmbargoNode", "AuthorNode"):
            continue
        attrs = _blob(data.get(attrs_key)) if attrs_key else {}
        label = next((_text(e.text) for e in node.iter(NODE_LABEL) if _text(e.text)), "")
        if kind == "LicenseNode":
            spdx = _text(attrs.get("spdx_id")) or _text(attrs.get("license_type")) or label
            url = _text(attrs.get("url")) or (_text(data.get(url_key)) if url_key else "")
            if spdx:
                licences.append({"spdx": spdx, "url": url})
        elif kind == "EmbargoNode":
            embargoes.append(_text(attrs.get("until_date")) or _text(attrs.get("embargo_end")))
        else:
            name = label or _text(attrs.get("name"))
            if name:
                authors.append(name)

    problem = ""
    licence = licences[0] if licences else None
    if len({lic["spdx"] for lic in licences}) > 1:
        licence, problem = None, SEVERAL_LICENCES
    elif licence is not None and not licence["url"]:
        licence = next((lic for lic in licences if lic["url"]), licence)
    return SiteParadata(licence=licence, embargoes=tuple(embargoes), authors=tuple(authors), problem=problem)
