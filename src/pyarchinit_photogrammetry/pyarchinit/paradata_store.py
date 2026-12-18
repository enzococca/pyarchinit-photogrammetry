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

from ..io.site_paradata import SEVERAL_LICENCES, STORE_UNREADABLE, SiteParadata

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


def _home() -> Path:
    return Path.home()


def _qgis_profiles() -> Path:
    """QGIS's profiles folder (``QgsUserProfileManager`` root)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or _home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = _home() / "Library" / "Application Support"
    else:
        base = _home() / ".local" / "share"
    return base / "QGIS" / "QGIS3" / "profiles"


def _qsettings_value(text: str) -> str:
    """A string value as Qt's QSettings writes it to an ini file: the double quotes around runs with ``,`` or ``;``
    dropped, ``\\xHHHH`` escapes (non-ASCII characters, and a hex digit right after one), ``\\\\``, ``\\"`` and
    the C escapes undone."""
    out: list[str] = []
    i, n = 0, len(text)
    simple = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", "0": "\0"}
    while i < n:
        ch = text[i]
        if ch == '"':
            pass
        elif ch == "\\" and i + 1 < n:
            i += 1
            esc = text[i]
            if esc == "x":
                j = i + 1
                while j < n and text[j] in "0123456789abcdefABCDEF":
                    j += 1
                if j > i + 1:
                    out.append(chr(int(text[i + 1:j], 16) & 0xFFFF))
                i = j - 1
            else:
                out.append(simple.get(esc, esc))
        else:
            out.append(ch)
        i += 1
    # two escapes in a row may be the halves of one character beyond the Basic Multilingual Plane
    return "".join(out).encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _ini_value(path: Path, section: str, key: str) -> str:
    """One value of a QSettings ini file, read only; ``""`` when absent or not readable. A malformed line elsewhere
    in the file does not hide it: ``configparser`` keeps every section it could read before reporting the error."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        with open(path, encoding="utf-8") as fh:
            parser.read_file(fh)
    except configparser.ParsingError:
        pass
    except (configparser.Error, OSError, UnicodeDecodeError):
        return ""
    return _qsettings_value(parser.get(section, key, fallback="").strip())


def qgis_settings_path() -> Path:
    """The settings file of the profile QGIS opens (``profiles.ini`` ``[core] defaultProfile``, else ``default``),
    where ``QgsSettings`` and so PyArchInit keep their options; on macOS QSettings files it under the organisation
    domain (``qgis.org``)."""
    profiles = _qgis_profiles()
    name = _ini_value(profiles / "profiles.ini", "core", "defaultProfile").strip()
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        name = "default"
    return profiles / name / ("qgis.org" if sys.platform == "darwin" else "QGIS") / "QGIS3.ini"


def _qgis_workspace() -> str:
    """PyArchInit's QGIS setting ``pyarchinit/paradata_workspace`` (copied into ``PYARCHINIT_WORKSPACE_DIR`` only
    inside QGIS, ``pyarchinitPlugin.initGui``), read only; ``""`` when not set or not readable."""
    return _ini_value(qgis_settings_path(), "pyarchinit", "paradata_workspace").strip()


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
        return SiteParadata(held=True, problem=f"{STORE_UNREADABLE}: {exc}")
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError, UnicodeDecodeError, ValueError) as exc:
        return SiteParadata(held=True, problem=f"{STORE_UNREADABLE}: {exc}")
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
