"""Shared fixtures: one synthetic trench processed once per test session."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("PPG_NO_UPDATE_CHECK", "1")  # the windows of the tests never ask GitHub
os.environ.setdefault("PPG_LANG", "it")  # the tests read the Italian texts (test_i18n switches to English)
import shutil  # noqa: E402
import tempfile  # noqa: E402

# the temporary folders the session makes, removed when it ends (pytest_sessionfinish)
_MADE: list[str] = []

# A worker of pytest-xdist (``-n``) has a temporary folder of its own, for itself and the processes it starts: what the
# program keeps under a fixed name in the temporary folder (the scripts of the terminal, wrangler's cache, the units of
# the nodes, RustGIS's fallback run folder) is then never shared by two tests running at once. Removed at the end.
_WORKER = os.environ.get("PYTEST_XDIST_WORKER", "")
_WORKER_TEMP = ""
if _WORKER:
    _WORKER_TEMP = tempfile.mkdtemp(prefix=f"ppg-test-{_WORKER}-")
    for _var in ("TMPDIR", "TEMP", "TMP"):
        os.environ[_var] = _WORKER_TEMP
    tempfile.tempdir = _WORKER_TEMP


def _folder(prefix: str) -> str:
    path = tempfile.mkdtemp(prefix=prefix)
    _MADE.append(path)
    return path


# the windows of the tests load the plugins of an empty folder, never those of the user
if "PPG_PLUGINS_DIR" not in os.environ:
    os.environ["PPG_PLUGINS_DIR"] = _folder("ppg-test-plugins-")
os.environ.setdefault("PPG_PLUGINS_ENVIRONMENT", "0")  # nor those installed with pip in the environment
# the GNSS downloads and caches of the tests (the conversions of raw logs among them) go to a folder of their own,
# never to the user's: forced, whatever the shell says, and set again before every test (gnss_dir_of_the_tests)
_GNSS_DIR = os.environ["PPG_GNSS_DIR"] = _folder("ppg-test-gnss-")
# nor do they read RustGIS's settings folder of the user (its token), or the run folder where a RUNNING RustGIS
# publishes the address of its agent interface (the doctor would then ask the app, and the link would send it its
# token): empty folders, whatever the shell says. The test of the open app (test_rustgis_app.py) is the exception.
if os.environ.get("PPG_RUSTGIS_LIVE") != "1":
    os.environ["RUSTGIS_CONFIG_DIR"] = _folder("ppg-test-rustgis-")
    os.environ["XDG_RUNTIME_DIR"] = _folder("ppg-test-run-")  # a valid, private folder: RustGIS's rule takes it
# PROJ never goes to the network (a shell with PROJ_NETWORK=ON would have it download a geoid grid in silence, and
# heights above the geoid would be wrong offline): forced, whatever the shell of the developer says
os.environ["PROJ_NETWORK"] = "OFF"
# and finds no grid of the user's (PROJ also looks in its own folder of the user, where projsync puts the grids): the
# tests that refuse heights above the geoid without the grid refuse on every computer
os.environ["PROJ_USER_WRITABLE_DIRECTORY"] = _folder("ppg-test-proj-")

# A native crash prints both stacks: pycolmap installs glog's failure signal handler when it is
# imported, and pytest's faulthandler (enabled when pytest configures, after this file) dumps the
# Python stack of every thread - the test and its line - and then hands the signal on to the
# handler it found, glog's, which prints the native stack. Imported later, while the tests are
# collected, pycolmap replaced the faulthandler and the CI showed the native stack alone. The
# package first: it loads Open3D before the other libraries (see _env).
try:
    import pyarchinit_photogrammetry  # noqa: E402,F401
    import pycolmap  # noqa: E402,F401
except ImportError:  # pragma: no cover - an installation without them
    pass


def _settings_of_the_tests() -> None:
    """The preferences of every window of the tests go to INI files of a temporary folder, never to
    the user's (on macOS the plist in ~/Library/Preferences): a test that opened a project put its
    temporary path in the user's list of recent projects. A test may still point them elsewhere."""
    try:
        from PySide6.QtCore import QSettings
    except ImportError:  # no interface installed: no window either
        return
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, _folder("ppg-test-settings-"))


_settings_of_the_tests()


import sharding  # noqa: E402  (tests/sharding.py: the shards of the CI and the groups of pytest-xdist)

# the state of the session that the hooks share: whether this process is the controller of xdist workers, the
# file of durations to write (--durations-file) and the seconds measured per test file
_SESSION: dict = {"controller": False, "durations_file": "", "seconds": {}}


def pytest_addoption(parser):
    parser.addoption("--shard", default=os.environ.get("PPG_TEST_SHARD", ""), metavar="I/N",
                     help="run only shard I of N (1-based) of the test files (tests/sharding.py); also PPG_TEST_SHARD")
    parser.addoption("--part", default="all", choices=("all", "parallel", "serial"),
                     help="parallel: leave out the tests that hold the clock to a limit; serial: run only those "
                          "(tests/sharding.py, clock_tests); all (the default): every test")
    parser.addoption("--durations-file", default="", metavar="PATH",
                     help="write the seconds of every test file run to PATH (JSON, as tests/durations.json)")


def pytest_configure(config):
    config.addinivalue_line("markers", "network: a test that reaches a server on the network (none should)")
    sharding.parse_shard(config.getoption("--shard"))  # a wrong value stops the run before collecting
    _SESSION["controller"] = not _WORKER and bool(getattr(config.option, "numprocesses", None))  # -n W
    _SESSION["durations_file"] = "" if _WORKER else config.getoption("--durations-file")


def pytest_ignore_collect(collection_path, config):
    """The test files of the other shards are not even imported: collecting is quicker, and a file skipped whole
    (``importorskip`` at its top) is counted once, in its own shard."""
    shard = sharding.parse_shard(config.getoption("--shard"))
    if shard is None or not collection_path.name.startswith("test_") or collection_path.suffix != ".py":
        return None
    return True if sharding.shard_of(collection_path, shard[1]) != shard[0] - 1 else None


_GROUP = pytest.StashKey[str]()


def pytest_collection_modifyitems(session, config, items):
    """Keep the files of ``--shard I/N`` and the tests of ``--part``; in a worker of xdist, put every test in its group (``gui`` for the files
    with Qt, the file otherwise) and order them for the workers: the ``gui`` group first, as the serial run had it,
    then the other files, longest first."""
    shard = sharding.parse_shard(config.getoption("--shard"))
    if shard is not None:
        index, n = shard
        keep, drop = [], []
        for item in items:
            (keep if sharding.shard_of(item.path, n) == index - 1 else drop).append(item)
        if drop:
            config.hook.pytest_deselected(items=drop)
            items[:] = keep
    part = config.getoption("--part")
    if part != "all":
        keep, drop = [], []
        for item in items:
            clock = getattr(item, "originalname", item.name) in sharding.clock_tests(item.path)
            (keep if clock == (part == "serial") else drop).append(item)
        if drop:
            config.hook.pytest_deselected(items=drop)
            items[:] = keep
    if not _WORKER:
        return
    seconds = sharding.durations()
    qt = {}
    for item in items:
        path = item.path
        if path not in qt:
            qt[path] = sharding.uses_qt(path)
        group = sharding.GUI_GROUP if qt[path] else sharding.relative(path)
        item.stash[_GROUP] = group
        item.add_marker(pytest.mark.xdist_group(group))
    items.sort(key=lambda item: (0, 0.0, "") if qt[item.path] else
               (1, -seconds.get(sharding.relative(item.path), sharding.DEFAULT_SECONDS), sharding.relative(item.path)))


@pytest.fixture(autouse=True)
def _qt_only_in_the_gui_group(request):
    """In a worker of xdist only the tests of the ``gui`` group may make a QApplication: the others run beside other
    tests, and a file that uses Qt without tests/sharding.py knowing it would run its windows at the same time."""
    import sys

    if not _WORKER or request.node.stash.get(_GROUP, sharding.GUI_GROUP) == sharding.GUI_GROUP:
        yield
        return

    def application() -> bool:
        core = sys.modules.get("PySide6.QtCore")
        return core is not None and core.QCoreApplication.instance() is not None

    before = application()
    yield
    if not before and application():
        pytest.fail(f"{request.node.path.name} makes a QApplication outside the serial group of the tests with Qt: "
                    "tests/sharding.py (uses_qt) must recognise the file", pytrace=False)


def pytest_runtest_logreport(report):
    """The seconds of each test file (setup, call and teardown), for --durations-file: in the controller, which
    receives the reports of every worker, or in a run without workers."""
    if _SESSION["durations_file"]:
        name = report.nodeid.split("::")[0]
        _SESSION["seconds"][name] = _SESSION["seconds"].get(name, 0.0) + float(report.duration or 0.0)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node, error):
    """The drops of the reference count of None measured by a worker, summed up by the controller."""
    _NONE_DROPS.extend(tuple(d) for d in getattr(node, "workeroutput", {}).get("none_drops", []))


def _this_computer(host) -> bool:
    """``host`` is this computer: a loopback address or name (the tests may talk to themselves, never further)."""
    import ipaddress

    if host in (None, "", "localhost", b"localhost"):
        return True
    try:
        return ipaddress.ip_address(host.decode() if isinstance(host, bytes) else str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def gnss_dir_of_the_tests(monkeypatch):
    """Every test starts with the GNSS folder of the session (``PPG_GNSS_DIR``): a test that removed or changed it
    cannot leave the next one writing into the user's (the cache of conversions, downloads)."""
    monkeypatch.setenv("PPG_GNSS_DIR", _GNSS_DIR)


@pytest.fixture(autouse=True)
def _no_network(request, monkeypatch):
    """No test reaches the network: a name looked up or a connection to anything but this computer is refused with an
    OSError that says so (the archives of the GNSS are file:// trees in the tests, PROJ is offline). A test that must
    would carry the marker ``network`` - none does. Processes the tests start are not watched: they get file:// and an
    endpoint of PROJ on this computer."""
    if request.node.get_closest_marker("network"):
        yield
        return
    import socket

    def refused(what) -> OSError:
        return OSError(f"a test tried to reach {what} on the network: the tests never go to the network")

    real_getaddrinfo, real_connect, real_connect_ex = socket.getaddrinfo, socket.socket.connect, socket.socket.connect_ex

    def getaddrinfo(host, *args, **kwargs):
        if not _this_computer(host):
            raise refused(host)
        return real_getaddrinfo(host, *args, **kwargs)

    def far(sock, address) -> bool:
        return sock.family in (socket.AF_INET, socket.AF_INET6) and not _this_computer(address[0])

    def connect(sock, address):
        if far(sock, address):
            raise refused(address)
        return real_connect(sock, address)

    def connect_ex(sock, address):
        if far(sock, address):
            raise refused(address)
        return real_connect_ex(sock, address)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    yield


@pytest.fixture(autouse=True)
def _plain_command_line_output(monkeypatch):
    """The help and the errors of the command line as plain text, as on a developer's computer: on GitHub Actions
    Typer forces a terminal (GITHUB_ACTIONS, FORCE_COLOR or PY_COLORS, read when it is imported) and rich writes colour
    and bold codes into what CliRunner captures, between the words the tests look for. Rich writes none to a dumb
    terminal, forced or not. Set for each test, so that pytest's own colours stay."""
    monkeypatch.setenv("TERM", "dumb")


@pytest.fixture(autouse=True)
def _no_modal_dialogs(monkeypatch):
    """A modal dialog in an offscreen test would wait forever (the CI job hangs without a
    log). Once Qt widgets are loaded, ``exec()`` returns "rejected" at once and the test
    fails with the dialog's text."""
    import sys

    qw = sys.modules.get("PySide6.QtWidgets")
    opened = []
    if qw is not None:
        def fake_exec(self, *args):
            texts = [self.windowTitle()]
            for cls in (qw.QLabel, qw.QPlainTextEdit):
                for child in self.findChildren(cls):
                    t = child.text() if cls is qw.QLabel else child.toPlainText()
                    if t:
                        texts.append(t[-1500:])
            if isinstance(self, qw.QMessageBox):
                texts += [self.text(), self.detailedText()[-1500:]]
            opened.append(" | ".join(t for t in texts if t))
            return 0

        monkeypatch.setattr(qw.QDialog, "exec", fake_exec)
        monkeypatch.setattr(qw.QMessageBox, "exec", fake_exec)
    yield
    if opened:
        pytest.fail("modal dialog opened during the test: " + "\n".join(opened), pytrace=False)


def _delete_main_windows() -> None:
    """Hand the main windows a test has closed to Qt for deletion."""
    import sys

    module = sys.modules.get("pyarchinit_photogrammetry.gui.main_window")
    widgets = sys.modules.get("PySide6.QtWidgets")
    if module is None or widgets is None:
        return
    app = widgets.QApplication.instance()
    if not isinstance(app, widgets.QApplication):
        return
    for window in app.topLevelWidgets():
        if not isinstance(window, module.MainWindow):
            continue
        if not window.isVisible():  # closed: a window still shown may belong to a fixture of the module
            window.deleteLater()


@pytest.fixture(autouse=True)
def _qt_garbage_between_tests():
    """The windows and widgets a test leaves behind are destroyed here, between the tests, in the
    main thread, and not by a garbage collection that a worker thread of a later test starts: the
    CI died now and then (21-23 October 2026: 13 runs in 36 on Python 3.12, 1 in 36 on 3.11) with a
    segmentation fault in QCoreApplication::notifyInternal2, called by
    QTimerInfoList::activateTimers in a processEvents of test_satellite.py::
    test_command_line_and_the_menu. test_relief.py::test_chunk_cli_and_view left a RasterView with
    its timers running, kept by a reference cycle (the traceback in the CliRunner result leads
    back to the test's frame); a collection started by a worker thread (the thread pools of the
    satellite engine, the QThread of the window's tasks) freed it there, where Qt cannot stop
    timers ("QObject::~QObject: Timers cannot be stopped from another thread"), and the next
    processEvents handed a timer event to the deleted view
    (reproduced in tests/test_gc_guard.py; the application collects in the GUI thread only, see
    gui/gc_guard.py). The objects waiting for deleteLater go too.

    The main windows go as well. Closing a window hides it and nothing more: Qt keeps it, with its
    thousand widgets, and the connections of its actions keep the Python object, so every test with
    a window left one behind (some 1500 in a whole run). The process grew to 13 GB and the CI on
    Linux, with 16 GB, ended in the swap and in the 20 minute timeout of one test (10 November 2026,
    version 1.7.7). Only closed windows go: one still shown may be shared by the tests of a module.

    From the first test that made a QApplication on, the suite collects as the application does, in the
    GUI thread only (``gc_guard.ensure``, which ``gui.main`` and the TaskRunner install too): a collection
    in another thread can visit an object shiboken6 has freed while Qt deletes a dialog (see
    ``gui/worker.py _collect_in_the_gui_thread``; the CI on Linux + Python 3.11, 13 November 2026)."""
    yield
    import gc
    import sys

    if "PySide6.QtCore" not in sys.modules:
        return
    from PySide6.QtCore import QCoreApplication, QEvent

    _delete_main_windows()
    gc.collect()
    app = QCoreApplication.instance()
    if app is not None:
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        gc.collect()
        from pyarchinit_photogrammetry.gui.gc_guard import ensure

        ensure(app)


@pytest.fixture(autouse=True)
def _none_refcount(request):
    """Before Python 3.12 ``None`` is an ordinary object: a C extension that releases a reference
    to it it never took drains its count until the interpreter aborts with ``none_dealloc``
    (the CI did so on 3.11, in whatever test the count ran out). The drop of each test is kept and
    the tests that drain the most are printed at the end, so the extension can be found; the drop is
    then given back (the probe still says it, the suite does not die of the sum)."""
    import gc
    import sys

    if sys.version_info >= (3, 12):  # None is immortal: nothing to measure
        yield
        return
    gc.collect()  # the count of the live objects only: garbage of earlier tests freed by a collection
    before = sys.getrefcount(None)  # during this test would read as a drop
    yield
    gc.collect()
    drop = before - sys.getrefcount(None)
    if drop > 0:
        _NONE_DROPS.append((drop, request.node.nodeid))
    if drop > 50:  # said at once, past pytest's capture: the run may abort before its summary
        print(f"[none refcount] -{drop} after {request.node.nodeid}", file=sys.__stderr__, flush=True)
    if drop > 0:  # given back, so that the drain of one test does not kill a later one: PySide6 6.12 on Linux
        import ctypes  # and Python 3.11 drops a reference to None per Qt call made from Python (one release of the
        #               whole suite drains ~400 000; 3.12+, where the app runs, has an immortal None)

        incref = ctypes.pythonapi.Py_IncRef
        incref.argtypes = [ctypes.py_object]
        for _ in range(drop):
            incref(None)


_NONE_DROPS: list[tuple[int, str]] = []


def pytest_terminal_summary(terminalreporter):
    if _NONE_DROPS:
        worst = sorted(_NONE_DROPS, reverse=True)[:15]
        terminalreporter.write_sep("-", "tests after which the reference count of None is lower")
        for drop, nodeid in worst:
            terminalreporter.write_line(f"{drop:8d}  {nodeid}")


@pytest.fixture(autouse=True)
def _geotiffs_may_pass_4_gb(monkeypatch):
    """Every GeoTIFF the program writes asks for BIGTIFF: a classic TIFF stops at 4 GB, and with
    compression GDAL's default (IF_NEEDED) never switches to BigTIFF, so writing goes on past the
    limit without an error and what is left reads as zeros - the Red and RedEdge bands of the
    reflectance of a survey of 547 captures (12187 x 17931 cells, five float bands). The writes
    of the tests themselves and of other packages are not checked."""
    import sys

    import rasterio

    import pyarchinit_photogrammetry

    package = str(Path(pyarchinit_photogrammetry.__file__).parent)
    real = rasterio.open

    def open_(fp, mode="r", *args, **kwargs):
        if mode in ("w", "w+") and str(kwargs.get("driver", "GTiff")).upper() in ("GTIFF", "COG"):
            caller = sys._getframe(1).f_code.co_filename
            if caller.startswith(package) and not any(str(k).upper() == "BIGTIFF" for k in kwargs):
                raise AssertionError(f"GeoTIFF written without BIGTIFF ({caller}): {fp}")
        return real(fp, mode, *args, **kwargs)

    monkeypatch.setattr(rasterio, "open", open_)
    yield


@pytest.fixture(autouse=True)
def _c_numbers():
    """As the application does after creating the QApplication (which takes the locale of the
    system): numbers in the C locale for the C/C++ libraries (IfcOpenShell's geometry)."""
    yield
    import locale

    locale.setlocale(locale.LC_NUMERIC, "C")


@pytest.fixture(scope="session")
def scene_dir(tmp_path_factory) -> Path:
    from pyarchinit_photogrammetry.testing.synthetic import write_dataset

    d = tmp_path_factory.mktemp("trench")
    write_dataset(d)
    return d


@pytest.fixture(scope="session")
def scene():
    from pyarchinit_photogrammetry.testing.synthetic import make_scene

    return make_scene()


# the seed of COLMAP's RANSAC while the photos of ``processed`` are matched: its two-view geometries are then the
# same in every run (test_native.py compares the native verification with them)
PROCESSED_RANSAC_SEED = "1"


def _process_trench(scene_dir, project, engine, surfaces=True, ransac_seed=None, align_engine=None):
    """The trench of ``scene_dir`` processed into ``project``: markers, matching with ``engine`` (COLMAP's RANSAC
    seeded with ``ransac_seed`` while the photos are matched, the variable put back as it was right after),
    alignment (with ``align_engine``; None: the default), georeferencing by the targets, depth maps, dense cloud, (``surfaces``: mesh and texture,) DEM and
    orthomosaic. Returns ``(doc, chunk, report of the georeferencing)``."""
    import os

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.engine import sfm

    doc = ppg.Document()
    ch = doc.add_chunk("Saggio 1")
    doc.save(project)
    ch.add_photos([scene_dir / "photos"])
    ch.detect_markers("aruco_4x4_50")
    previous = os.environ.get(sfm.RANSAC_SEED_ENV)
    if ransac_seed is not None:
        os.environ[sfm.RANSAC_SEED_ENV] = ransac_seed
    try:
        ch.match_photos(quality="high", engine=engine)
    finally:
        if previous is None:
            os.environ.pop(sfm.RANSAC_SEED_ENV, None)
        else:
            os.environ[sfm.RANSAC_SEED_ENV] = previous
    ch.align_cameras(engine=align_engine)
    ch.import_reference(scene_dir / "gcp.csv", crs="EPSG:3004")
    report = ch.update_transform()
    ch.build_depth_maps(quality="high")
    ch.build_point_cloud()
    if surfaces:
        ch.build_model()
        ch.build_texture(texture_size=2048)
    ch.build_dem()
    ch.build_orthomosaic()
    doc.save()
    return doc, ch, report


@pytest.fixture(scope="session")
def processed(scene_dir):
    """Project with alignment, georeferencing, dense cloud, mesh, texture, DEM and orthomosaic. The photos are matched
    by the classic engine (COLMAP's database, which tests compare the native kernels with), its RANSAC seeded with
    ``PROCESSED_RANSAC_SEED`` and the variable put back as it was right after."""
    return _process_trench(scene_dir, scene_dir / "project.ppg", "classic", ransac_seed=PROCESSED_RANSAC_SEED)


@pytest.fixture(scope="session")
def processed_auto(scene_dir, tmp_path_factory):
    """The trench processed as ``processed``, with the matching left to ``auto`` (the engine users get: the native
    matching where the native core is installed, the classic one without it) and no mesh or texture (the metric
    checks read the alignment, the DEM and the orthomosaic). For the metric gates of tests/test_pipeline.py."""
    return _process_trench(scene_dir, tmp_path_factory.mktemp("trench_auto") / "project.ppg", "auto",
                           surfaces=False)


@pytest.fixture(scope="session")
def wall_dataset(tmp_path_factory) -> Path:
    """The synthetic wall with a corner (``testing.synthetic.make_wall_scene``) seen from outside - a convex corner:
    the folder of its photos from known poses, its model and ``poses.json`` (``write_wall_dataset``). The documents
    of the tests are made of it by ``tests/wall_helpers.py``."""
    from pyarchinit_photogrammetry.testing.synthetic import write_wall_dataset

    d = tmp_path_factory.mktemp("wall")
    write_wall_dataset(d)
    return d


@pytest.fixture(scope="session")
def wall_dataset_inside(tmp_path_factory) -> Path:
    """The same wall seen from inside its corner (``viewer="left"``: a re-entrant corner)."""
    from pyarchinit_photogrammetry.testing.synthetic import make_wall_scene, write_wall_dataset

    d = tmp_path_factory.mktemp("wall_inside")
    write_wall_dataset(d, make_wall_scene(viewer="left"))
    return d


@pytest.fixture(scope="session")
def processed_native(scene_dir, tmp_path_factory):
    """The trench processed as ``processed_auto``, matched and aligned by the native engine (``engine="native"``: the
    native matching and the native global mapper, where the native core carries them). For the metric gates of
    tests/test_pipeline.py and tests/test_native_map.py."""
    return _process_trench(scene_dir, tmp_path_factory.mktemp("trench_native") / "project.ppg", "native",
                           surfaces=False, align_engine="native")


TRENCH_ORIGIN = (2480000.0, 4500000.0)  # metre coordinates in Gauss-Boaga: float32 would round them


@pytest.fixture
def trench(tmp_path, monkeypatch):
    """A window on a small trench in Gauss-Boaga (``TRENCH_ORIGIN``): a DEM sloping gently from 100 m and an
    orthomosaic, 6 x 6 m, no drawings. Yields ``(window, app, main_window module)``."""
    import os

    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PPG_RENDERER", "software")
    import numpy as np
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    import pyarchinit_photogrammetry as ppg
    from pyarchinit_photogrammetry.engine.dem import write_geotiff

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    from pyarchinit_photogrammetry.gui import main_window as mw

    doc = ppg.Document()
    ch = doc.add_chunk("Saggio 1")
    doc.save(tmp_path / "scavo.ppg")
    ch.crs = "EPSG:3004"
    ch.data_dir.mkdir(parents=True, exist_ok=True)
    res, n = 0.02, 300
    x0, y0 = TRENCH_ORIGIN
    yy, xx = np.mgrid[0:n, 0:n]
    z = (100.0 + 0.01 * xx * res - 0.02 * yy * res).astype(np.float32)
    dem = write_geotiff(ch.data_dir / "dem.tif", z, (x0, y0 + n * res), res, "EPSG:3004", nodata=-9999.0)
    rgb = np.stack([(xx * 0.8) % 255, (yy * 0.8) % 255, np.full((n, n), 120)]).astype(np.uint8)
    ortho = write_geotiff(ch.data_dir / "orthomosaic.tif", rgb, (x0, y0 + n * res), res, "EPSG:3004")
    ch._set_product("dem", dem)
    ch._set_product("orthomosaic", ortho)
    doc.meta["sito"] = "Saggio"
    doc.save()
    w = mw.MainWindow(doc, autoconnect=False, check_updates=False)
    w.runner.show_dialog = False
    w.show()
    app.processEvents()
    yield w, app, mw
    w.setWindowModified(False)
    w.close()


@pytest.fixture
def rng():
    return np.random.default_rng(0)


@pytest.fixture
def gpu_test_device() -> int:
    """The adapter a test of the GPU kernels runs on, to be passed as ``device=``: the best GPU of the computer
    (-1) or, with ``PPG_TEST_SOFTWARE_GPU=1``, its first software rasteriser (lavapipe, WARP), which the program
    never takes by itself. The test skips where there is none."""
    from pyarchinit_photogrammetry import _native
    from pyarchinit_photogrammetry.testing.gpu import pick_test_device

    software = os.environ.get("PPG_TEST_SOFTWARE_GPU") == "1"
    device = pick_test_device(_native.gpu_adapters(), _native.gpu_device("auto"), software)
    if device is None:
        pytest.skip("no software GPU adapter (lavapipe, WARP) on this computer" if software
                    else "no GPU (wgpu adapter) on this computer")
    return device


def load_spatialite(con) -> bool:
    """Load mod_spatialite into a sqlite3 connection from the known locations; False if none works."""
    from pyarchinit_photogrammetry.pyarchinit.database import _spatialite_paths, pin_spatialite

    con.enable_load_extension(True)
    for cand in _spatialite_paths():
        try:
            con.load_extension(cand)
            pin_spatialite(cand)
            return True
        except Exception:
            continue
    return False


def _spatialite_available():
    """mod_spatialite loadable (bare name or the known locations, after the PROJ warm-up)."""
    try:
        from pyarchinit_photogrammetry.pyarchinit.database import spatialite_path

        return spatialite_path() is not None  # keeps the library loaded (see pin_spatialite)
    except Exception:
        return False


@pytest.fixture
def pa_db(tmp_path, monkeypatch):
    """A PyArchInit 5 database (full schema, SpatiaLite) with the site 'Saggio' and US 1-3."""
    if not _spatialite_available():
        pytest.skip("mod_spatialite not available")
    from pyarchinit_photogrammetry.pyarchinit.demo_db import create_demo_database

    home = tmp_path / "pyarchinit_5"
    us_list = tuple(("1", us, "US", f"Strato {us}", "", "I", "1", "") for us in ("1", "2", "3"))
    cfg = create_demo_database(home, site="Saggio", us_list=us_list, name="scavo.sqlite", demo_content=False)
    cfg.write_text(
        "{'DATABASE': 'scavo.sqlite', 'SERVER': 'sqlite', 'HOST': '', 'USER': '', 'PASSWORD': '', 'PORT': '', "
        f"'THUMB_PATH': '{tmp_path}/media/thumb/', 'THUMB_RESIZE': '{tmp_path}/media/resize/', 'SITE_SET': ''}}")
    monkeypatch.setenv("PYARCHINIT_HOME", str(home))
    return home / "pyarchinit_DB_folder" / "scavo.sqlite"




# ---------------------------------------------------------------- exit guard
# After the GUI tests, interpreter finalisation can crash in native destructors (Qt, VTK,
# Open3D, SpatiaLite loaded in one process: "Segmentation fault ... <no Python frame>")
# although every test passed (seen on macOS and on the Linux CI runner). Leave through
# os._exit once pytest has printed its summary.
_exit_status = {"code": 0}


def pytest_sessionfinish(session, exitstatus):
    _exit_status["code"] = int(exitstatus)
    if _WORKER and hasattr(session.config, "workeroutput"):  # handed to the controller (pytest_testnodedown)
        session.config.workeroutput["none_drops"] = [list(d) for d in _NONE_DROPS]
    if _SESSION["durations_file"] and _SESSION["seconds"]:
        import json

        out = Path(_SESSION["durations_file"])
        out.parent.mkdir(parents=True, exist_ok=True)
        files = {k: round(v, 1) for k, v in sorted(_SESSION["seconds"].items())}
        out.write_text(json.dumps({"files": files}, indent=1) + "\n", encoding="utf-8")
    for path in _MADE:  # the temporary folders of the session (the exit guard skips the handlers of atexit)
        shutil.rmtree(path, ignore_errors=True)
    try:  # and those of the documents never saved that the tests left alive
        from pyarchinit_photogrammetry.core.document import remove_temporary_folders

        remove_temporary_folders()
    except Exception:
        pass
    if _WORKER_TEMP:  # the temporary folder of this worker, last
        shutil.rmtree(_WORKER_TEMP, ignore_errors=True)


def pytest_unconfigure(config):
    import os
    import sys

    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
    except Exception:
        app = None
    if app is None:
        return
    app.processEvents()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass
    os._exit(_exit_status["code"])


def pytest_runtest_logstart(nodeid, location):
    """Name each test as it starts in the file PPG_TEST_TRACE names: after a native crash the CI reads
    there which test was running (the Python stack of a crash in a teardown does not say it). With xdist each worker
    names its own tests, after its name (gw0, gw1...); the controller, which only hears of them, writes nothing."""
    import os

    trace = os.environ.get("PPG_TEST_TRACE")
    if trace and not _SESSION["controller"]:
        with open(trace, "a", encoding="utf-8") as f:
            f.write((f"[{_WORKER}] " if _WORKER else "") + nodeid + "\n")
