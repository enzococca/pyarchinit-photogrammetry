# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the desktop application. Build with ``python packaging/build.py``."""
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
NAME = "PyArchInit Photogrammetry"
ICON = {"darwin": ROOT / "packaging" / "build" / "icon.icns",
        "win32": ROOT / "packaging" / "build" / "icon.ico"}.get(sys.platform)
ICON = str(ICON) if ICON and ICON.exists() else None

hidden = (collect_submodules("pyarchinit_photogrammetry") + collect_submodules("rasterio")
          + collect_submodules("pyproj") + collect_submodules("shapely") + collect_submodules("laspy")
          + ["qtawesome", "pyvistaqt", "pyvista", "sqlalchemy.dialects.sqlite",
             "sqlalchemy.dialects.postgresql", "scipy.special._cdflib", "ezdxf", "trimesh",
             # the backends matplotlib loads by the extension of a file (a plugin's figure as SVG, PDF or EPS)
             # and the Qt canvas: the program itself writes PNG only, so PyInstaller saw Agg alone
             "matplotlib.backends.backend_svg", "matplotlib.backends.backend_pdf", "matplotlib.backends.backend_ps",
             "matplotlib.backends.backend_qtagg",
             # the PDF report (fpdf2) and the Excel tables (openpyxl), imported only when used
             "fpdf", "openpyxl",
             # the assistant: Claude through its SDK (imported only when chosen) and the API keys in the keychain of
             # the system, whose backend keyring picks at run time through entry points PyInstaller does not follow
             "anthropic", "keyring", "keyring.backends.macOS", "keyring.backends.Windows",
             "keyring.backends.SecretService"]
          # fontTools loads the tables of a font by their tags (__import__): the PDF report embeds DejaVu Sans
          + collect_submodules("fontTools.ttLib.tables") + collect_submodules("fpdf") + collect_submodules("openpyxl")
          + collect_submodules("keyring.backends"))
for optional in ("open3d", "ifcopenshell", "psycopg2", "ppg_core", "pye57", "colour",  # ppg_core: native kernels
                 "anthropic",  # anthropic: the Claude provider of the assistant (its SDK, in the extra `assistant`)
                 "pypdf"):  # pypdf: the PDFs attached to a published site, rewritten without metadata (extra `pdf`)
    try:
        __import__(optional)
    except Exception:
        continue
    hidden += collect_submodules(optional)
try:  # trainable point classifier: estimators imported lazily and unpickled from .ppgclf files
    import sklearn  # noqa: F401

    hidden += ["sklearn.ensemble", "sklearn.ensemble._forest", "sklearn.tree._classes",
               "sklearn.ensemble._hist_gradient_boosting.gradient_boosting"]
except Exception:
    pass

datas = ([(str(ROOT / "src" / "pyarchinit_photogrammetry" / "ai" / name), "pyarchinit_photogrammetry/ai")
          for name in ("sam_worker.py", "learned_worker.py", "learned_net.py")]
         # the script an export for Metashape writes into its folder (io/exchange.py reads its text)
         + [(str(ROOT / "src" / "pyarchinit_photogrammetry" / "integrations" / "import_to_metashape.py"),
             "pyarchinit_photogrammetry/integrations")]
         + collect_data_files("pyarchinit_photogrammetry") + collect_data_files("qtawesome")
         + collect_data_files("pyvista") + collect_data_files("rasterio") + collect_data_files("pyproj")
         + collect_data_files("ezdxf") + collect_data_files("trimesh")
         + collect_data_files("fpdf")  # its colour profile (importlib.resources)
         # the guide the assistant reads (Markdown of docs/) and its evaluation set, in their folders; already in
         # collect_data_files("pyarchinit_photogrammetry"), named here so that a change of that line cannot drop them
         + collect_data_files("pyarchinit_photogrammetry.assistant", includes=["guide/**/*.md", "evaluation/*.json"]))
# the metadata of the native core (its version, read at run time), with the notice and the licence texts of native/
# (RTKLIB, the Rust crates, GPL-3.0-or-later): never those of an older core, which would contradict licenses/
sys.path.insert(0, str(ROOT / "packaging"))
from notices import core_metadata  # noqa: E402

datas += core_metadata(ROOT / "packaging" / "build" / "core-metadata")
binaries = collect_dynamic_libs("pycolmap")
for optional in ("open3d", "ifcopenshell", "pye57", "psycopg", "rawpy"):  # pye57: E57 laser scans (its xerces
    try:  # library); psycopg: PostgreSQL without psycopg2 (ARM64); rawpy: camera raw files (LibRaw)
        __import__(optional)
    except Exception:
        continue
    datas += collect_data_files(optional)
    binaries += collect_dynamic_libs(optional)
    hidden += collect_submodules(optional)
# libraries to put next to the executable: the libpq of psycopg on Windows ARM64 (PPG_EXTRA_BINARIES, a folder)
extra = os.environ.get("PPG_EXTRA_BINARIES")
if extra:
    binaries += [(str(f), ".") for f in Path(extra).iterdir() if f.suffix.lower() in (".dll", ".so", ".dylib")]

excludes = ["torch", "torchvision", "sam2", "tkinter", "PyQt5", "PyQt6", "PySide2", "IPython", "jupyter",
            "notebook", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
            "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtQuick3D",
            "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtLocation", "PySide6.QtPdf",
            "PySide6.QtPdfWidgets", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtBluetooth",
            "PySide6.QtNfc", "PySide6.QtRemoteObjects", "PySide6.QtSensors", "PySide6.QtSerialPort",
            "PySide6.QtTextToSpeech", "PySide6.QtWebChannel", "PySide6.QtHttpServer",
            "PySide6.QtGraphs", "PySide6.QtSpatialAudio", "PySide6.QtWebView"]

a = Analysis([str(ROOT / "packaging" / "launcher.py")], pathex=[str(ROOT / "src")], binaries=binaries, datas=datas,
             hiddenimports=hidden, hookspath=[], runtime_hooks=[], excludes=excludes, noarchive=False)
# Open3D's TensorFlow/PyTorch operator libraries are useless here and pull missing dependencies.
a.binaries = [b for b in a.binaries if not any(k in b[0] for k in ("open3d_tf_ops", "open3d_torch_ops"))]
# rasterio and pyproj both ship a libproj with the same name but different exports: see
# fix_private_dylibs() in build.py, which makes every package load its own private libraries.
# the licences, in licenses/ of the application: the source GPL-2.0-or-later, the application GPL-3.0-or-later (it
# includes Apache-2.0 components such as OpenCV), the list of the Python distributions it includes and their licence files
from notices import bundled_paths, top_level_modules, write_licences  # noqa: E402

_TOC = list(a.pure) + list(a.binaries) + list(a.datas)
LICENCES = write_licences(ROOT / "packaging" / "build" / "licenses", top_level_modules(_TOC), bundled_paths(_TOC))
a.datas += [(str(Path("licenses") / f.relative_to(LICENCES)), str(f), "DATA")
            for f in sorted(LICENCES.rglob("*")) if f.is_file()]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, debug=False, bootloader_ignore_signals=False,
          strip=False, upx=False, console=False, icon=ICON)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)
if sys.platform == "darwin":
    from pyarchinit_photogrammetry import __version__

    app = BUNDLE(coll, name=f"{NAME}.app", icon=ICON, bundle_identifier="org.pyarchinit.photogrammetry",
                 info_plist={"CFBundleShortVersionString": __version__, "CFBundleVersion": __version__,
                             "NSHighResolutionCapable": True, "LSMinimumSystemVersion": "15.0",
                             # Jarvis, the spoken assistant (gui/jarvis_live.py)
                             "NSMicrophoneUsageDescription": "Jarvis ascolta le domande sul progetto / Jarvis listens "
                                                             "to your questions about the project.",
                             "CFBundleDocumentTypes": [{"CFBundleTypeExtensions": ["ppg"],
                                                        "CFBundleTypeName": "pyarchinit-photogrammetry project",
                                                        "CFBundleTypeRole": "Editor"}]})
