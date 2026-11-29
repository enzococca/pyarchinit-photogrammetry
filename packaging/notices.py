"""The licences that go with the desktop application (``ppg_gui.spec``).

:func:`write_licences` fills a folder that the application carries as ``licenses/``: the statement
of the licences (``NOTICE.txt``: the source GPL-2.0-or-later, the application GPL-3.0-or-later), the
texts of the two licences, ``THIRD-PARTY-NOTICES.txt`` (every Python distribution whose modules the
application includes, with its version and licence) and the licence files of each of them under
``third-party/<name>-<version>/``.
"""
from __future__ import annotations

import os
import re
import shutil
from importlib import metadata
from pathlib import Path
from typing import Iterable

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LICENCE_NAME = re.compile(r"(LICEN[CS]E|COPYING|NOTICE|AUTHORS|COPYRIGHT)", re.IGNORECASE)


def distributions_of(modules: Iterable[str], paths: set[str] | None = None) -> list[metadata.Distribution]:
    """The installed distributions that provide the top-level ``modules`` (names such as ``numpy``
    or ``cv2``), each once, sorted by name. Modules of no distribution (the standard library) are
    left out. With ``paths`` (the files of the application, :func:`bundled_paths`) a distribution
    none of whose own files is among them is left out too: e.g. the PySide6 modules the build excludes
    (WebEngine, Pdf), which share the top-level ``PySide6`` with the ones it includes. A file that several
    distributions list (``PySide6/__init__.py``, in every PySide6 wheel) counts only for a distribution that has
    no file of its own (the ``PySide6`` one, made of such files)."""
    owners = metadata.packages_distributions()
    names = sorted({d for m in modules for d in owners.get(m, [])}, key=str.lower)
    found = []
    for name in names:
        try:
            found.append(metadata.distribution(name))
        except metadata.PackageNotFoundError:
            continue
    if paths is not None:
        files = {id(dist): _files_of(dist) for dist in found}
        claims: dict[str, int] = {}
        for listed in files.values():
            for f in listed or ():
                claims[f] = claims.get(f, 0) + 1
    out, seen = [], set()
    for dist in found:
        key = _canonical(dist.metadata["Name"] or "")
        if paths is not None and files[id(dist)] is not None:
            listed = files[id(dist)]
            info = {f for f in listed if _in_metadata(f)}  # its metadata, in the application through copy_metadata
            own = {f for f in listed - info if claims[f] == 1}
            if not any(f in paths for f in (own or listed) | info):
                continue
        if key not in seen:
            seen.add(key)
            out.append(dist)
    return out


def _in_metadata(path: str) -> bool:
    return any(part.endswith((".dist-info", ".egg-info")) for part in re.split(r"[\\/]", path))


def _path_key(path) -> str:
    return os.path.normcase(os.path.realpath(str(path)))


def _files_of(dist: metadata.Distribution) -> set[str] | None:
    """The files of ``dist`` as :func:`bundled_paths` writes them: each as a path of site-packages (``a/b.py``) and
    as the file on disk; ``None`` for a distribution that does not list its files."""
    if dist.files is None:
        return None
    out = set()
    for f in dist.files:
        rel = str(f).replace("\\", "/")
        if rel.startswith("../"):  # scripts and data outside site-packages, never in the application
            continue
        out |= {rel, _path_key(dist.locate_file(f))}
    return out


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def licence_of(dist: metadata.Distribution) -> str:
    """The licence a distribution states: its SPDX expression (``License-Expression``), else a short
    ``License`` field, else its ``License ::`` classifiers; ``unknown`` without any."""
    meta = dist.metadata
    expression = (meta.get("License-Expression") or "").strip()
    if expression:
        return expression
    field = (meta.get("License") or "").strip()
    if field and "\n" not in field and len(field) <= 120:
        return field
    classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    if classifiers:
        return "; ".join(classifiers)
    if field:  # the whole text in the field: its first line names it
        return field.splitlines()[0].strip()[:120]
    return "unknown"


def licence_files(dist: metadata.Distribution) -> list[Path]:
    """The licence files of a distribution: those its metadata names (``License-File``) and the
    files of its ``.dist-info`` folder whose name says licence, copying, notice or authors."""
    found: dict[str, Path] = {}
    named = set(dist.metadata.get_all("License-File") or [])
    for f in dist.files or []:
        parts = Path(str(f)).parts
        in_info = parts and parts[0].endswith(".dist-info")
        if not in_info:
            continue
        if str(f) in named or Path(str(f)).name in named or LICENCE_NAME.search(Path(str(f)).name) \
                or (len(parts) > 1 and parts[1] == "licenses"):
            path = Path(str(dist.locate_file(f)))
            if path.is_file():
                found[str(f)] = path
    return [found[k] for k in sorted(found)]


CORE = "pyarchinit-photogrammetry-core"
CORE_LICENCE = "GPL-3.0-or-later AND BSD-2-Clause"  # its wheels, whatever the metadata of an older core says
CORE_FILES = ("NOTICE", "LICENSE-GPL-3.0", "LICENSE-APACHE-2.0", "THIRD-PARTY-NOTICES",  # the crates
              "vendor/rtklib/license.txt")


def write_licences(folder: str | Path, modules: Iterable[str], paths: set[str] | None = None) -> Path:
    """Fill ``folder`` with the licences of an application that includes the top-level ``modules``
    (and the files ``paths``, see :func:`distributions_of`); returns ``folder``. The native core is
    stated as its wheels are (:data:`CORE_LICENCE`) with the notice and the texts of ``native/``,
    also when the core installed was released with the metadata of before."""
    folder = Path(folder)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    shutil.copy2(HERE / "licenses" / "NOTICE.txt", folder / "NOTICE.txt")
    shutil.copy2(HERE / "licenses" / "GPL-3.0.txt", folder / "GPL-3.0.txt")
    shutil.copy2(ROOT / "LICENSE", folder / "LICENSE-GPL-2.0.txt")
    lines = ["Third-party software included in PyArchInit Photogrammetry", "",
             "Each Python distribution the application includes, its version and the licence it states.",
             "Their licence files are in third-party/<name>-<version>/.", ""]
    for dist in distributions_of(modules, paths):
        name, version = dist.metadata["Name"], dist.version
        if _canonical(name) == "pyarchinit-photogrammetry":
            continue  # the program itself: NOTICE.txt
        if _canonical(name) == CORE:
            lines.append(f"{name} {version}: {CORE_LICENCE} (the wheels of the native core; see NOTICE.txt and "
                         f"third-party/{name}-{version}/NOTICE)")
            files = [ROOT / "native" / f for f in CORE_FILES]
        else:
            lines.append(f"{name} {version}: {licence_of(dist)}")
            files = licence_files(dist)
        if files:
            out = folder / "third-party" / f"{name}-{version}"
            for f in files:
                dest = out / f.name
                if dest.exists():  # two files of the same name in different folders of the dist-info
                    dest = out / f"{f.parent.name}-{f.name}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest)
    (folder / "THIRD-PARTY-NOTICES.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


def core_metadata(folder: str | Path) -> list[tuple[str, str]]:
    """The metadata (``.dist-info``) of the native core installed, for the ``datas`` of the spec (the application
    reads the core's version from it), copied under ``folder`` with the licence files of ``native/``
    (:data:`CORE_FILES`) in place of those the core was released with: a core released before them (0.10.0 said
    GPL-2.0-or-later in its NOTICE) would contradict NOTICE.txt. ``[]`` without a core."""
    try:
        dist = metadata.distribution(CORE)
    except metadata.PackageNotFoundError:
        return []
    info = next((Path(str(dist.locate_file(f))).parent for f in dist.files or []
                 if Path(str(f)).name == "METADATA" and Path(str(f)).parent.name.endswith(".dist-info")), None)
    if info is None:  # no RECORD (an editable or development install): the folder the distribution was read from
        path = getattr(dist, "_path", None)
        info = Path(str(path)) if path is not None and str(path).endswith(".dist-info") else None
    if info is None or not (info / "METADATA").is_file():
        raise SystemExit(f"{CORE} {dist.version} is installed but its metadata (.dist-info) was not found")
    out = Path(folder) / info.name
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(info, out)
    shutil.rmtree(out / "licenses", ignore_errors=True)
    for name in CORE_FILES:
        dest = out / "licenses" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "native" / name, dest)
    return [(str(out), out.name)]


def check_core(folder: str | Path) -> str | None:
    """What contradicts, in the licences ``folder`` of an application, the statement of NOTICE.txt that
    the native core is GPL-3.0-or-later (its line in THIRD-PARTY-NOTICES.txt, its NOTICE); ``None``
    when they agree or the application has no core. The metadata of the core next to ``folder`` is read too."""
    folder = Path(folder)
    notice = " ".join((folder / "NOTICE.txt").read_text(encoding="utf-8").split())
    if "GPL-3.0-or-later" not in notice or CORE not in notice:
        return "NOTICE.txt does not state the native core GPL-3.0-or-later"
    # the name as the metadata of the core writes it (hyphens, underscores, capitals): compared canonical
    rows = [r for r in (folder / "THIRD-PARTY-NOTICES.txt").read_text(encoding="utf-8").splitlines()
            if " " in r and _canonical(r.split(" ", 1)[0]) == CORE]
    if not rows:
        return _check_core_metadata(folder.parent)
    if not rows[0].split(": ", 1)[-1].startswith("GPL-3.0-or-later"):
        return f"THIRD-PARTY-NOTICES.txt states {rows[0]!r}"
    third = folder / "third-party"
    notices = sorted(d / "NOTICE" for d in (third.iterdir() if third.is_dir() else [])
                     if "-" in d.name and _canonical(d.name.rsplit("-", 1)[0]) == CORE and (d / "NOTICE").is_file())
    if not notices or "GPL-3.0-or-later" not in " ".join(notices[0].read_text(encoding="utf-8").split()):
        return "the NOTICE of the native core does not state GPL-3.0-or-later"
    return _check_core_metadata(folder.parent)


def _check_core_metadata(resources: Path) -> str | None:
    """The NOTICE in the metadata of the core the application carries (next to ``licenses/``, see
    :func:`core_metadata`) states GPL-3.0-or-later too."""
    infos = [i for d in (resources, resources.parent / "Frameworks") for i in sorted(d.glob("*.dist-info"))]
    for info in infos:  # in Contents/Resources of a macOS application (linked from Frameworks), in _internal
        if _canonical(info.name[:-len(".dist-info")].rsplit("-", 1)[0]) != CORE:
            continue
        notice = info / "licenses" / "NOTICE"
        if not notice.is_file() or "GPL-3.0-or-later" not in " ".join(notice.read_text(encoding="utf-8").split()):
            return f"{info.name}/licenses/NOTICE does not state GPL-3.0-or-later"
    return None


def bundled_paths(toc) -> set[str]:
    """The files of PyInstaller TOC entries: where each comes from (its source file, as :func:`_path_key` writes it:
    what decides, wherever the application puts it) and, as paths of a site-packages folder, the destinations of
    binaries and data (``cv2/cv2.abi3.so``) and, for modules (``a.b``), ``a/b.py`` and ``a/b/__init__.py``."""
    out = set()
    for entry in toc:
        name = str(entry[0]).replace("\\", "/")
        source = entry[1] if len(entry) > 1 else None
        kind = entry[2] if len(entry) > 2 else ""
        if isinstance(source, (str, os.PathLike)) and os.path.isabs(str(source)):
            out.add(_path_key(source))
        if kind in ("PYMODULE", "PYSOURCE") or ("/" not in name and not name.endswith((".so", ".pyd", ".dylib"))):
            base = name.replace(".", "/")
            out |= {base + ".py", base + "/__init__.py", base + ".pyc"}
        else:
            out.add(name)
    return out


def top_level_modules(toc) -> set[str]:
    """The top-level module names of PyInstaller TOC entries (``a.pure``: dotted names;
    ``a.binaries``: paths such as ``cv2/cv2.abi3.so``)."""
    tops = set()
    for entry in toc:
        name = str(entry[0]).replace("\\", "/")
        first = name.split("/")[0] if "/" in name else name.split(".")[0]
        if first:
            tops.add(first)
    return tops


__all__ = ["distributions_of", "licence_of", "licence_files", "write_licences", "top_level_modules", "bundled_paths",
           "check_core", "core_metadata"]
