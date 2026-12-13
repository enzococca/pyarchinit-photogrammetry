"""How the suite is cut for the CI: shards (jobs that run part of the files each) and, inside a job, the groups that
pytest-xdist hands to its workers.

* ``--shard I/N`` (or ``PPG_TEST_SHARD=I/N``) keeps the files of shard I of N (1-based). A file is never split: its
  module fixtures stay one, and every test of the suite runs in exactly one shard. The split depends only on the files
  on disk and on ``tests/durations.json`` (seconds per file, measured by the CI): every job of a matrix computes the same
  one, whatever it collects. The files that open windows (Qt) and the others are balanced apart, so that every shard
  has its share of both. ``.github/scripts/check_shards.py`` proves that the union of the shards is the whole
  collection, each test once.
* With ``-n W --dist loadgroup`` the tests that use Qt (a QApplication, windows, widgets) form one group, ``gui``,
  which one worker runs alone and in order, as a serial run would; every other file is a group of its own, run by
  whichever worker is free. A test outside the ``gui`` group that makes a QApplication fails and says so (its file
  must be recognised here: ``uses_qt``).
* The tests that hold a time on the clock to a limit (``clock_tests``: a test that reads ``time.perf_counter``,
  ``time.monotonic`` or ``time.time`` and asserts a comparison) do not run beside other tests, whose load would
  lengthen their time: ``--part parallel`` leaves them out, ``--part serial`` runs only them, afterwards and alone.
"""
from __future__ import annotations

import ast
import json
import re
import zlib
from functools import lru_cache
from pathlib import Path

TESTS = Path(__file__).resolve().parent
DURATIONS = TESTS / "durations.json"
GUI_GROUP = "gui"
DEFAULT_SECONDS = 20.0  # a file the durations do not know yet (a new one), until they are measured again

# what a file (or a helper module of tests/ it imports) says when it uses Qt
_QT = re.compile(r"PySide6|QApplication|QCoreApplication|pyarchinit_photogrammetry\.gui\b|\bimport gui\b|\bppg\.gui\b")
# the fixtures of conftest.py that open a window, taken as an argument
_QT_FIXTURES = re.compile(r"def \w+\([^)]*\btrench\b")
_LOCAL_IMPORT = re.compile(r"^\s*(?:from|import)\s+(\w+)", re.M)


def parse_shard(text: str | None) -> tuple[int, int] | None:
    """``"2/4"`` -> ``(2, 4)``; None or empty -> None. Anything else is an error."""
    if not text:
        return None
    match = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", text)
    if not match or not 1 <= int(match.group(1)) <= int(match.group(2)):
        raise ValueError(f"--shard wants I/N with 1 <= I <= N, not {text!r}")
    return int(match.group(1)), int(match.group(2))


def relative(path) -> str:
    """The path of a test file as the shards name it: relative to the repository, with forward slashes."""
    path = Path(path).resolve()
    try:
        return path.relative_to(TESTS.parent).as_posix()
    except ValueError:
        return path.as_posix()


@lru_cache(maxsize=None)
def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


@lru_cache(maxsize=None)
def _module_uses_qt(path: Path, seen: frozenset = frozenset()) -> bool:
    text = _text(path)
    if _QT.search(text):
        return True
    for name in set(_LOCAL_IMPORT.findall(text)):
        helper = TESTS / f"{name}.py"
        if helper.is_file() and helper != path and helper not in seen and _module_uses_qt(helper, seen | {path}):
            return True
    return False


def uses_qt(path) -> bool:
    """The file of tests uses Qt: it names PySide6, a QApplication or the package's interface, imports a helper of
    tests/ that does, or takes a fixture of conftest.py that opens a window."""
    path = Path(path).resolve()
    return _module_uses_qt(path) or bool(_QT_FIXTURES.search(_text(path)))


_CLOCKS = {"perf_counter", "perf_counter_ns", "monotonic", "monotonic_ns", "time"}


def _reads_the_clock(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    f = node.func
    if isinstance(f, ast.Attribute):
        return f.attr in _CLOCKS and isinstance(f.value, ast.Name) and f.value.id == "time"
    return isinstance(f, ast.Name) and f.id in ("perf_counter", "monotonic")


def _asserts_a_limit(node: ast.AST) -> bool:
    return isinstance(node, ast.Assert) and any(
        isinstance(c, ast.Compare) and any(isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)) for op in c.ops)
        for c in ast.walk(node.test))


@lru_cache(maxsize=None)
def clock_tests(path) -> frozenset[str]:
    """The names of the test functions of a file that read the clock and assert a limit: they run alone
    (``--part serial``), as on main, never beside the workers of xdist."""
    try:
        tree = ast.parse(_text(Path(path).resolve()))
    except SyntaxError:
        return frozenset()
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            inside = list(ast.walk(node))
            if any(map(_reads_the_clock, inside)) and any(map(_asserts_a_limit, inside)):
                out.add(node.name)
    return frozenset(out)


def test_files() -> list[str]:
    """Every file of tests on disk (pytest's default pattern), sorted: the base of the split."""
    return sorted(relative(p) for p in TESTS.rglob("test_*.py") if "__pycache__" not in p.parts)


def durations() -> dict[str, float]:
    try:
        data = json.loads(DURATIONS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): float(v) for k, v in data.get("files", {}).items()}


def assign(files: list[str], n: int, seconds: dict[str, float]) -> dict[str, int]:
    """File -> shard (0-based) for ``n`` shards: the files with Qt and the others each balanced on their own
    (longest first to the least loaded shard, ties to the lower index), so that every shard gets its share of both.
    Deterministic: the same files and durations give the same split on every computer."""
    weight = {f: seconds.get(f, DEFAULT_SECONDS) for f in files}
    out: dict[str, int] = {}
    total = [0.0] * n
    for qt in (True, False):
        load = [0.0] * n
        for f in sorted((f for f in files if uses_qt(TESTS.parent / f) == qt), key=lambda f: (-weight[f], f)):
            k = min(range(n), key=lambda i: (load[i], total[i], i))
            out[f] = k
            load[k] += weight[f]
            total[k] += weight[f]
    return out


@lru_cache(maxsize=None)
def _assignment(n: int) -> dict[str, int]:
    return assign(test_files(), n, durations())


def shard_of(path, n: int) -> int:
    """The shard (0-based) of a test file out of ``n``; a file outside tests/ goes by a hash of its path."""
    name = relative(path)
    table = _assignment(n)
    return table[name] if name in table else zlib.crc32(name.encode()) % n
