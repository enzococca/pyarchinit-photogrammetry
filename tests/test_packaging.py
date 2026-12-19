"""Every data file of the package must be declared as package data, or pip installs miss it."""
from __future__ import annotations

import fnmatch
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "pyarchinit_photogrammetry"


def _package_data_patterns() -> list[str]:
    tomllib = pytest.importorskip("tomllib")  # Python 3.11+
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return cfg["tool"]["setuptools"]["package-data"]["pyarchinit_photogrammetry"]


def test_data_files_are_package_data():
    patterns = _package_data_patterns()
    data = [p.relative_to(PKG).as_posix() for p in PKG.rglob("*")
            if p.is_file() and p.suffix not in (".py", ".pyc") and "__pycache__" not in p.parts
            and not any(part.startswith(".") for part in p.relative_to(PKG).parts)]  # tool caches
    missing = [f for f in data if not any(fnmatch.fnmatch(f, pat) for pat in patterns)]
    assert data and not missing, f"not declared in [tool.setuptools.package-data]: {missing}"



def test_the_guide_of_the_assistant_is_in_the_wheel(monkeypatch):
    """The assistant reads the guide from ``assistant/guide/`` when the program is installed (a wheel cannot hold
    ``docs/``): every page of it, in its folders, is a data file setuptools puts in the wheel - resolved with the
    package-data globs of setuptools itself, which (unlike the check above) expand ``**``."""
    guide = PKG / "assistant" / "guide"
    pages = sorted(p.relative_to(PKG).as_posix() for p in guide.rglob("*.md"))
    assert {"assistant/guide/index.md", "assistant/guide/scripting.it.md", "assistant/guide/gui/panes.md"} <= set(pages)
    in_wheel = _wheel_data_files(monkeypatch)
    missing = [p for p in pages if p not in in_wheel]
    assert not missing, f"guide pages not in the wheel: {missing[:5]}"


def test_the_translations_are_in_the_wheel(monkeypatch):
    """The English interface reads ``gui/translations/en.json`` at run time: it is package data of the wheel."""
    found = _wheel_data_files(monkeypatch)
    assert "gui/translations/en.json" in found and "assistant/evaluation/cases.json" in found


def test_the_viewer_of_a_site_is_in_the_wheel(monkeypatch):
    """``ppg web build`` copies ``web/`` as it is: every file of it, the vendored libraries in their folders
    included, is a data file of the wheel."""
    files = sorted(p.relative_to(PKG).as_posix() for p in (PKG / "web").rglob("*") if p.is_file())
    assert "web/app/vendor/three/addons/loaders/GLTFLoader.js" in files
    found = _wheel_data_files(monkeypatch)
    missing = [p for p in files if p not in found]
    assert not missing, f"viewer files not in the wheel: {missing[:5]}"


def _wheel_data_files(monkeypatch) -> set[str]:
    """The data files setuptools puts in the wheel, relative to the package (globs resolved by setuptools)."""
    import warnings

    from setuptools.config.pyprojecttoml import apply_configuration
    from setuptools.dist import Distribution

    monkeypatch.chdir(ROOT)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        dist = apply_configuration(Distribution(), "pyproject.toml")
        build_py = dist.get_command_obj("build_py")
        build_py.ensure_finalized()
        build_py.manifest_files = {}  # the package data alone, without running egg_info in the checkout
        found = build_py.find_data_files("pyarchinit_photogrammetry", "src/pyarchinit_photogrammetry")
    return {Path(f).relative_to("src/pyarchinit_photogrammetry").as_posix() for f in found}


def test_the_application_carries_the_assistant():
    """The assistant in the application: the Claude SDK (imported only when Claude is chosen, so PyInstaller would
    not see it), keyring with the backends of the three systems (chosen at run time through entry points) and the
    guide the assistant reads, with its evaluation set."""
    spec = (ROOT / "packaging" / "ppg_gui.spec").read_text()
    for name in ('"anthropic"', '"keyring"', '"keyring.backends.macOS"', '"keyring.backends.Windows"',
                 '"keyring.backends.SecretService"', 'collect_submodules("keyring.backends")',
                 'collect_data_files("pyarchinit_photogrammetry.assistant"', '"guide/**/*.md"', '"evaluation/*.json"'):
        assert name in spec, name
    tomllib = pytest.importorskip("tomllib")
    extras = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"]
    for extra in ("assistant", "gui", "all"):
        assert any(r.startswith("anthropic") for r in extras[extra]), extra
        assert any(r.startswith("keyring") for r in extras[extra]), extra


def test_the_application_carries_the_figure_backends_plugins_use():
    """matplotlib loads the backend of a figure's format when it is saved (SVG, PDF, EPS): the
    program itself writes PNG only, so PyInstaller saw Agg alone and a plugin drawing its logs as
    SVG stopped with "No module named 'matplotlib.backends.backend_svg'" in the application 1.3.0.
    The spec names them, and the smoke test of the application saves a figure in each format."""
    spec = (ROOT / "packaging" / "ppg_gui.spec").read_text()
    for backend in ("backend_svg", "backend_pdf", "backend_ps", "backend_qtagg"):
        assert f"matplotlib.backends.{backend}" in spec, backend
    check = (ROOT / "src" / "pyarchinit_photogrammetry" / "gui" / "__init__.py").read_text()
    assert '("png", "svg", "pdf", "eps")' in check


def test_the_application_carries_the_pdf_report_and_the_excel_tables(tmp_path):
    """The PDF report (fpdf2) and the Excel tables (openpyxl) are dependencies of the program and
    parts of the application: fontTools, which reads the fonts for fpdf2, loads the tables of a font
    by their tags (``__import__``, not seen by PyInstaller) and fpdf2 reads its colour profile as
    package data. The smoke test of the application writes a PDF and a workbook and reads it back."""
    tomllib = pytest.importorskip("tomllib")
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    assert any(d.startswith("fpdf2") for d in deps) and any(d.startswith("openpyxl") for d in deps)
    spec = (ROOT / "packaging" / "ppg_gui.spec").read_text()
    for name in ('"fpdf"', '"openpyxl"', 'collect_submodules("fontTools.ttLib.tables")', 'collect_data_files("fpdf")'):
        assert name in spec, name
    check = (ROOT / "src" / "pyarchinit_photogrammetry" / "gui" / "__init__.py").read_text()
    assert "sample_pdf(" in check and "write_xlsx(" in check and "read_xlsx(" in check
    pytest.importorskip("fpdf")
    pytest.importorskip("openpyxl")
    from pyarchinit_photogrammetry.io.pdf_report import sample_pdf
    from pyarchinit_photogrammetry.io.tables import read_xlsx, write_xlsx

    assert sample_pdf(tmp_path / "check.pdf").read_bytes().startswith(b"%PDF")
    assert read_xlsx(write_xlsx(tmp_path / "check.xlsx", {"check": (["a", "b"], [[1, 2.5]])}))["check"][1] == [1, 2.5]



def test_the_libraries_of_the_engine_have_a_ceiling():
    """pycolmap and Open3D are taken up to the versions the program was tested with, the same range wherever they are
    named: a release of theirs reaches pip users after the weekly upstream workflow has tried it and a commit has
    raised the ceiling (.github/workflows/upstream.yml)."""
    tomllib = pytest.importorskip("tomllib")
    from packaging.requirements import Requirement

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    named = [Requirement(r) for r in project["dependencies"]]
    named += [Requirement(r) for extra in project["optional-dependencies"].values() for r in extra]
    for name in ("pycolmap", "open3d"):
        found = [r for r in named if r.name == name]
        assert found, f"{name} is not a requirement"
        assert len({str(r.specifier) for r in found}) == 1, f"{name} has different ranges: {found}"
        assert any(s.operator == "<" for s in found[0].specifier), f"{name} has no ceiling: {found[0]}"


def test_fpdf2_has_a_ceiling():
    """The plates are written through a private hook of fpdf2 (io.print_sheet._save_pdf), tried up to this version."""
    tomllib = pytest.importorskip("tomllib")
    from packaging.requirements import Requirement

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    found = next(r for r in map(Requirement, project["dependencies"]) if r.name == "fpdf2")
    assert any(s.operator == "<" for s in found.specifier), found


GPL3 = "GNU GENERAL PUBLIC LICENSE\n                       Version 3, 29 June 2007"
APACHE2 = "Apache License\n                           Version 2.0, January 2004"


def test_the_binaries_are_stated_gpl3_the_source_gpl2():
    """The source stays GPL-2.0-or-later; the applications and the wheels of the native core are GPL-3.0-or-later (they
    include Apache-2.0 components) and carry the texts of the licences (issue #27)."""
    tomllib = pytest.importorskip("tomllib")
    source = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert source["license"] == "GPL-2.0-or-later" and "Version 2, June 1991" in (ROOT / "LICENSE").read_text()
    core = tomllib.loads((ROOT / "native" / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert core["license"].startswith("GPL-2.0-or-later")  # the source; the wheels: NOTICE and LICENSE-GPL-3.0
    assert "LICENSE-GPL-3.0" in core["license-files"]
    for name in core["license-files"]:
        assert (ROOT / "native" / name).is_file(), name
    assert GPL3 in (ROOT / "native" / "LICENSE-GPL-3.0").read_text()
    assert APACHE2 in (ROOT / "native" / "LICENSE-APACHE-2.0").read_text()
    assert (ROOT / "packaging" / "licenses" / "GPL-3.0.txt").read_text() == (ROOT / "native" / "LICENSE-GPL-3.0").read_text()
    for path in (ROOT / "native" / "NOTICE", ROOT / "packaging" / "licenses" / "NOTICE.txt"):
        text = " ".join(path.read_text().split())
        assert "GPL-2.0-or-later" in text and "GPL-3.0-or-later" in text and "Apache License 2.0" in text, path
    for readme in ("README.md", "README.it.md", "docs/index.md", "docs/index.it.md"):
        text = " ".join((ROOT / readme).read_text(encoding="utf-8").split())
        assert "(GPL-2.0-or-later)" in text and "(GPL-3.0-or-later)" in text and "Apache" in text, readme


def test_the_application_carries_its_licences(tmp_path):
    """``packaging/notices.py`` (called by the spec) puts in ``licenses/`` the statement, the GPL 3 and 2 texts and every
    Python distribution the application includes, with its licence and its licence files."""
    import importlib.util
    import sys

    spec = (ROOT / "packaging" / "ppg_gui.spec").read_text()
    assert "write_licences(" in spec and '"licenses"' in spec
    module = importlib.util.spec_from_file_location("ppg_notices", ROOT / "packaging" / "notices.py")
    notices = importlib.util.module_from_spec(module)
    sys.modules["ppg_notices"] = notices
    try:
        module.loader.exec_module(notices)
        toc = [("numpy.linalg", "x", "PYMODULE"), ("shapely/lib.so", "x", "BINARY"), ("json", "x", "PYMODULE"),
               ("pyarchinit_photogrammetry.gui", "x", "PYMODULE")]
        tops = notices.top_level_modules(toc)
        assert {"numpy", "shapely", "json"} <= tops
        folder = notices.write_licences(tmp_path / "licenses", tops)
    finally:
        sys.modules.pop("ppg_notices", None)
    for name in ("NOTICE.txt", "GPL-3.0.txt", "LICENSE-GPL-2.0.txt", "THIRD-PARTY-NOTICES.txt"):
        assert (folder / name).is_file(), name
    assert GPL3 in (folder / "GPL-3.0.txt").read_text()
    listed = (folder / "THIRD-PARTY-NOTICES.txt").read_text(encoding="utf-8")
    import numpy
    import shapely

    assert f"numpy {numpy.__version__}: " in listed and f"shapely {shapely.__version__}: " in listed
    assert "unknown" not in listed.split("numpy", 1)[1].splitlines()[0]
    assert "pyarchinit-photogrammetry " not in listed  # the program itself is NOTICE.txt
    assert any((folder / "third-party").glob(f"numpy-{numpy.__version__}/*"))
    assert notices.check_core(folder) is None


def test_the_licences_of_the_application_follow_what_it_includes(tmp_path):
    """The native core is stated GPL-3.0-or-later with the NOTICE of ``native/`` whatever the metadata of the core
    installed says (an older release said GPL-2.0-or-later); a distribution none of whose files is in the application
    (a PySide6 module the build excludes) is left out; the build refuses a core stated otherwise."""
    import importlib.util
    import sys
    from importlib import metadata

    module = importlib.util.spec_from_file_location("ppg_notices", ROOT / "packaging" / "notices.py")
    notices = importlib.util.module_from_spec(module)
    sys.modules["ppg_notices"] = notices
    try:
        module.loader.exec_module(notices)
        toc = [("numpy", "x", "PYMODULE"), ("numpy.linalg", "x", "PYMODULE"), ("shapely/lib.so", "x", "EXTENSION")]
        paths = notices.bundled_paths(toc)
        assert {"numpy/__init__.py", "numpy/linalg/__init__.py", "shapely/lib.so"} <= paths
        assert [d.metadata["Name"] for d in notices.distributions_of({"numpy", "shapely"}, {"numpy/__init__.py"})] \
            == ["numpy"]
        try:
            core = metadata.distribution(notices.CORE)
        except metadata.PackageNotFoundError:
            core = None
        modules = {"numpy", "ppg_core"} if core is not None else {"numpy"}
        folder = notices.write_licences(tmp_path / "licenses", modules)
        listed = (folder / "THIRD-PARTY-NOTICES.txt").read_text(encoding="utf-8")
        if core is not None:
            row = next(r for r in listed.splitlines() if r.startswith(notices.CORE + " "))
            assert row.startswith(f"{notices.CORE} {core.version}: GPL-3.0-or-later AND BSD-2-Clause")
            copied = folder / "third-party" / f"{notices.CORE}-{core.version}"
            assert (copied / "NOTICE").read_text() == (ROOT / "native" / "NOTICE").read_text()
            assert (copied / "LICENSE-GPL-3.0").is_file() and (copied / "LICENSE-APACHE-2.0").is_file()
        assert notices.check_core(folder) is None
        (folder / "THIRD-PARTY-NOTICES.txt").write_text(listed + f"{notices.CORE} 0.10.0: GPL-2.0-or-later\n")
        if core is None:
            assert "GPL-2.0-or-later" in notices.check_core(folder)
        else:  # the first row of the core is the one stated
            assert notices.check_core(folder) is None
            (folder / "THIRD-PARTY-NOTICES.txt").write_text(listed.replace(": GPL-3.0-or-later AND", ": GPL-2.0-or-later AND"))
            assert "GPL-2.0-or-later" in notices.check_core(folder)
    finally:
        sys.modules.pop("ppg_notices", None)


@pytest.fixture
def notices():
    """``packaging/notices.py``, the module the spec imports (it is not part of the package)."""
    import importlib.util
    import sys

    module = importlib.util.spec_from_file_location("ppg_notices", ROOT / "packaging" / "notices.py")
    loaded = importlib.util.module_from_spec(module)
    sys.modules["ppg_notices"] = loaded
    try:
        module.loader.exec_module(loaded)
        yield loaded
    finally:
        sys.modules.pop("ppg_notices", None)


def test_the_check_of_the_core_reads_its_name_however_it_is_written(tmp_path, notices):
    """A core whose metadata writes its name with underscores (``pyarchinit_photogrammetry_core``) is still checked:
    a row or a NOTICE stating GPL-2.0-or-later is refused, not passed over (issue #32)."""
    folder = tmp_path / "licenses"
    folder.mkdir()
    (folder / "NOTICE.txt").write_text((ROOT / "packaging" / "licenses" / "NOTICE.txt").read_text())
    core = folder / "third-party" / "pyarchinit_photogrammetry_core-0.10.0"
    core.mkdir(parents=True)
    (core / "NOTICE").write_text((ROOT / "native" / "NOTICE").read_text())
    rows = folder / "THIRD-PARTY-NOTICES.txt"
    rows.write_text("numpy 2.0.0: BSD-3-Clause\npyarchinit_photogrammetry_core 0.10.0: GPL-2.0-or-later\n")
    assert "GPL-2.0-or-later" in (notices.check_core(folder) or "")
    rows.write_text("pyarchinit_photogrammetry_core 0.10.0: GPL-3.0-or-later AND BSD-2-Clause\n")
    assert notices.check_core(folder) is None
    (core / "NOTICE").write_text("Copyright (C) Enzo Cocca. Licensed under the GNU General Public License, version 2 "
                                 "or later.\n")
    assert "NOTICE" in (notices.check_core(folder) or "")


def test_the_licences_follow_the_files_the_application_takes(notices):
    """Which distributions are in the application is read from the files PyInstaller takes, by where they come from:
    a library put elsewhere in the application (``Frameworks/...``) still counts, and the files every PySide6 wheel
    carries (``PySide6/__init__.py``) do not bring in the modules the build excludes, WebEngine and Pdf (issue #32)."""
    import os
    from importlib import metadata

    pytest.importorskip("PySide6")
    pytest.importorskip("shiboken6")

    def file_of(dist, name):
        d = metadata.distribution(dist)
        f = next(f for f in d.files if str(f).replace("\\", "/").startswith(name)
                 and str(f).endswith((".so", ".pyd")))
        return str(d.locate_file(f))

    core = file_of("PySide6_Essentials", "PySide6/QtCore.")
    shiboken = file_of("shiboken6", "shiboken6/Shiboken.")
    toc = [("PySide6", os.path.join(os.path.dirname(core), "__init__.py"), "PYMODULE"),
           ("PySide6/" + os.path.basename(core), core, "EXTENSION"),
           ("Frameworks/" + os.path.basename(shiboken), shiboken, "BINARY")]  # put elsewhere: found by its source
    names = {notices._canonical(d.metadata["Name"]) for d in
             notices.distributions_of({"PySide6", "shiboken6"}, notices.bundled_paths(toc))}
    assert {"pyside6-essentials", "shiboken6"} <= names
    meta_files = [f for f in metadata.distribution("PySide6").files or ()
                  if not notices._in_metadata(str(f))]
    if meta_files:  # up to 6.12.0 the distribution named after the package carries the shared files, none its own
        assert "pyside6" in names
    else:  # from 6.12.1 it is metadata alone: nothing of it is in the application
        assert "pyside6" not in names
    for excluded in ("pyside6-webengine", "pyside6-pdf", "pyside6-addons"):
        try:
            metadata.distribution(excluded)
        except metadata.PackageNotFoundError:
            continue
        assert excluded not in names, excluded


def test_the_crate_notices_of_the_core_follow_cargo_lock(tmp_path, notices):
    """``native/THIRD-PARTY-NOTICES`` (the notices and licence texts of the Rust crates, made by
    ``tools/crate_notices.py``) is made from the ``Cargo.lock`` of the tree and goes with the wheels of the core and
    with the applications (issue #32). With cargo and the crates at hand, the whole file is compared."""
    import importlib.util

    tomllib = pytest.importorskip("tomllib")
    module = importlib.util.spec_from_file_location("ppg_crate_notices", ROOT / "tools" / "crate_notices.py")
    crates = importlib.util.module_from_spec(module)
    module.loader.exec_module(crates)
    text = (ROOT / "native" / "THIRD-PARTY-NOTICES").read_text(encoding="utf-8")
    assert crates.stated_hash(text) == crates.lock_hash(), "run python tools/crate_notices.py"
    for crate in ("pyo3", "rayon", "wgpu", "spade", "nalgebra"):
        assert f"\n{crate} " in text, crate
    assert "Permission is hereby granted" in text and "Apache License" in text  # the MIT and Apache texts
    core = tomllib.loads((ROOT / "native" / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert "THIRD-PARTY-NOTICES" in core["license-files"] and "THIRD-PARTY-NOTICES" in notices.CORE_FILES
    try:
        made = crates.render(crates.crate_metadata(offline=True), crates.lock_hash())
    except SystemExit as exc:  # no cargo, or the crates not fetched: CI's rust workflow compares it
        pytest.skip(str(exc))
    assert made == text.replace("\r\n", "\n"), "run python tools/crate_notices.py"


def test_the_metadata_of_the_core_in_the_application_states_what_its_licences_do(tmp_path, notices):
    """The metadata of the core the application carries (for its version) holds the NOTICE and the texts of
    ``native/``, not those of the core installed when they differ (0.10.0 still said GPL-2.0-or-later); the build
    refuses a core metadata whose NOTICE does not state GPL-3.0-or-later (issue #32)."""
    from importlib import metadata

    spec = (ROOT / "packaging" / "ppg_gui.spec").read_text()
    assert "core_metadata(" in spec and 'copy_metadata("pyarchinit-photogrammetry-core")' not in spec
    resources = tmp_path / "Resources"
    folder = resources / "licenses"
    folder.mkdir(parents=True)
    (folder / "NOTICE.txt").write_text((ROOT / "packaging" / "licenses" / "NOTICE.txt").read_text())
    (folder / "THIRD-PARTY-NOTICES.txt").write_text("numpy 2.0.0: BSD-3-Clause\n")
    stale = resources / "pyarchinit_photogrammetry_core-0.10.0.dist-info" / "licenses"
    stale.mkdir(parents=True)
    (stale / "NOTICE").write_text("Copyright (C) Enzo Cocca. Licensed under the GNU General Public License, "
                                  "version 2 or later.\n")
    assert "dist-info" in (notices.check_core(folder) or "")
    (stale / "NOTICE").write_text((ROOT / "native" / "NOTICE").read_text())
    assert notices.check_core(folder) is None
    try:
        core = metadata.distribution(notices.CORE)
    except metadata.PackageNotFoundError:
        assert notices.core_metadata(tmp_path / "build") == []  # no core, nothing to state
        return
    datas = notices.core_metadata(tmp_path / "build")
    assert len(datas) == 1
    source, dest = datas[0]
    copied = Path(source)
    assert dest == copied.name and copied.name.endswith(".dist-info")
    assert (copied / "METADATA").is_file() and metadata.PathDistribution(copied).version == core.version
    assert (copied / "licenses" / "NOTICE").read_text() == (ROOT / "native" / "NOTICE").read_text()
    for name in notices.CORE_FILES:
        assert (copied / "licenses" / name).read_bytes() == (ROOT / "native" / name).read_bytes(), name


def test_the_core_metadata_is_found_without_a_record(tmp_path, notices, monkeypatch):
    """A core installed without a RECORD (an editable or development install) still gives its metadata to the
    application, from the folder of the distribution; a core whose metadata cannot be found stops the build
    (issue #32)."""
    from importlib import metadata

    info = tmp_path / "site" / "pyarchinit_photogrammetry_core-9.9.9.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text("Metadata-Version: 2.4\nName: pyarchinit-photogrammetry-core\nVersion: 9.9.9\n")
    dist = metadata.PathDistribution(info)
    assert dist.files is None
    monkeypatch.setattr(notices.metadata, "distribution", lambda name: dist)
    datas = notices.core_metadata(tmp_path / "build")
    assert [Path(s).name for s, _ in datas] == [info.name]
    copied = Path(datas[0][0])
    assert (copied / "METADATA").is_file()
    assert (copied / "licenses" / "NOTICE").read_text() == (ROOT / "native" / "NOTICE").read_text()

    class Nowhere(metadata.Distribution):  # installed, but no metadata folder to copy
        def read_text(self, filename):
            return "Name: pyarchinit-photogrammetry-core\nVersion: 9.9.9\n" if filename == "METADATA" else None

        def locate_file(self, path):
            return tmp_path / "nowhere" / path

    monkeypatch.setattr(notices.metadata, "distribution", lambda name: Nowhere())
    with pytest.raises(SystemExit):
        notices.core_metadata(tmp_path / "build")


def test_the_crates_sort_with_any_version():
    """Two versions of a crate with a pre-release at the same place sort without comparing a number with a word."""
    import importlib.util

    module = importlib.util.spec_from_file_location("ppg_crate_notices", ROOT / "tools" / "crate_notices.py")
    crates = importlib.util.module_from_spec(module)
    module.loader.exec_module(crates)
    versions = ["1.0.0-alpha", "1.0.0-1", "1.0.0", "0.9.10", "0.9.2", "1.0.0+sdk-1.3.268.0"]
    ordered = sorted(versions, key=crates._version_key)
    assert ordered.index("0.9.2") < ordered.index("0.9.10") < ordered.index("1.0.0")


def test_the_metashape_script_is_in_the_application():
    """An export for Metashape copies the text of integrations/import_to_metashape.py: in the application it must be a
    file, not only compiled into the archive."""
    spec = (ROOT / "packaging" / "ppg_gui.spec").read_text()
    assert '"integrations" / "import_to_metashape.py"' in spec
    assert (ROOT / "src" / "pyarchinit_photogrammetry" / "integrations" / "import_to_metashape.py").is_file()
