"""COLMAP's own log relayed as progress: the photos it extracts points from, the blocks of pairs
it matches, the photos it places in the block, the adjustments it runs, the depth maps it fuses.

pycolmap writes its log through glog. :func:`relay` sends it to a file for the duration of a step
and tails the file in a thread, turning the lines that measure progress into calls of the step's
:class:`~pyarchinit_photogrammetry.core.progress.Progress` - the fraction when a line counts
(``Processed file [12/57]``, ``Registering image #3 (num_reg_frames=120)``), a message otherwise -
so the window shows how the step goes on inside COLMAP, as Metashape's progress window does,
instead of one message for an hour. The lines are COLMAP 3.12's (pycolmap 4.2); a line nobody
recognises is simply not shown. The stages COLMAP announces (``=== Running rotation averaging ===``)
can also be timed (:class:`~pyarchinit_photogrammetry.engine.timing.Stages`).
"""
from __future__ import annotations

import contextlib
import re
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from ..core.progress import Progress, as_progress

if TYPE_CHECKING:  # pragma: no cover
    from .timing import Stages

_LINE = re.compile(r"^[IWEF]\d{8} \d\d:\d\d:\d\d\.\d+\s+\d+\s+\S+\]\s?(.*)$")  # glog's prefix
STAGES = {  # the stages of the global mapper, with the fraction of the alignment they start at
    "rotation averaging": 0.1, "track establishment": 0.25, "global positioning": 0.4,
    "iterative bundle adjustment": 0.6, "iterative retriangulation and refinement": 0.8,
}
_RUNNING = re.compile(r"=== Running (.+?) ===")  # COLMAP announces a stage (the global mapper's), by its name
_PATTERNS: list[tuple[re.Pattern, str, str]] = [
    # (regex, kind, message template with {a}, {b}, {c}, {name}); the fraction is a / b when the kind counts
    (re.compile(r"Processed file \[(\d+)/(\d+)\]"), "features", "Key points of photo {a} of {b}"),
    (re.compile(r"Processing block \[(\d+)/(\d+), (\d+)/(\d+)\]"), "blocks2", "Matching block {a} of {b}"),
    (re.compile(r"Processing block \[(\d+)/(\d+)\]"), "blocks", "Matching block {a} of {b}"),
    (re.compile(r"Registering initial image pair #(\d+) and #(\d+)"), "note", "First pair of photos: #{a} and #{b}"),
    (re.compile(r"Registering image #(\d+) \(num_reg_frames=(\d+)\)"), "register", "Placing photo #{a}: {b} in the block"),
    (re.compile(r"=> Image sees (\d+) / (\d+) points"), "sees", "   it sees {a} of {b} points"),
    (re.compile(r"Undistorting image \[(\d+)/(\d+)\]"), "undistort", "Undistorting photo {a} of {b}"),
    (re.compile(r"Fusing image \[(\d+)/(\d+)\]"), "fusing", "Fusing depth map {a} of {b}"),
    (re.compile(r"=== Reconstructing component (\d+) / (\d+) with (\d+) images ==="), "note",
     "Component {a} of {b}: {c} photos"),
    (_RUNNING, "stage", "Global alignment: {name}"),
    (re.compile(r"Global bundle adjustment iteration (\d+) / (\d+) finished"), "note", "Adjustment iteration {a} of {b}"),
    (re.compile(r"^Retriangulation and Global bundle adjustment"), "note", "Retriangulation and adjustment of the whole block"),
    (re.compile(r"^Global bundle adjustment$"), "note", "Adjustment of the whole block"),
    (re.compile(r"^Finding good initial image pair"), "note", "Looking for the first pair of photos"),
    (re.compile(r"^Merging reconstructions|^Merging clusters"), "note", "Merging the clusters"),
    (re.compile(r"^Bundle adjustment report"), "note", "Adjustment done"),
    (re.compile(r"^Reconstruction done in"), "note", "Reconstruction done"),
]
COUNTING = ("features", "blocks", "blocks2", "undistort", "fusing")
_LOCK = threading.Lock()
_ACTIVE: list[str] = []  # the folder of the relay in progress, if any (nested steps keep the outer one)


class Line(NamedTuple):
    kind: str
    message: str
    a: int | None
    b: int | None
    fraction: float | None  # None for a line that counts nothing by itself


def parse(line: str) -> Line | None:
    """The :class:`Line` of a line of COLMAP's log, or None for a line that says nothing of the
    progress. ``register`` lines carry the photos placed so far in ``b`` (the fraction needs the
    total); ``stage`` lines the fraction of :data:`STAGES`."""
    m = _LINE.match(line.rstrip())
    text = m.group(1) if m else line.strip()
    for rx, kind, template in _PATTERNS:
        g = rx.search(text)
        if not g:
            continue
        groups = g.groups()
        nums = [int(v) if v is not None and v.isdigit() else None for v in groups]
        a = nums[0] if nums else None
        b = nums[1] if len(nums) > 1 else None
        c = nums[2] if len(nums) > 2 else None
        name = groups[0] if groups and nums[0] is None else ""
        fraction = None
        if kind == "blocks2":  # [i/n, j/n]: block (i, j) of n x n, in COLMAP's order
            i, n, j, _ = nums
            a, b = (i - 1) * n + j, n * n
        if kind in COUNTING and a is not None and b:
            fraction = min(1.0, a / b)
        elif kind == "stage":
            fraction = STAGES.get(name)
        return Line(kind, template.format(a=a, b=b, c=c, name=name), a, b, fraction)
    return None


class _Tail(threading.Thread):
    """Reads the log file as COLMAP writes it, every ``interval`` seconds, and reports its lines to
    ``progress``; with ``stages`` each stage COLMAP announces is marked there as it is read."""

    def __init__(self, prefix: Path, progress: Progress, total: int | None,
                 phases: dict[str, tuple[float, float]] | None, interval: float = 0.25,
                 stages: Stages | None = None):
        super().__init__(name="ppg-colmap-log", daemon=True)
        self.prefix = prefix
        self.progress = progress
        self.total = total
        self.phases = phases or {}
        self.interval = interval
        self.stages = stages
        self.stop = threading.Event()
        self.last_sees = 0.0
        self.lines = 0

    def _file(self) -> Path | None:
        """The newest log file of the prefix; a file that goes between the listing and its date is left out."""
        dated = []
        for p in self.prefix.parent.glob(self.prefix.name + "*"):
            with contextlib.suppress(OSError):
                dated.append((p.stat().st_mtime, p))
        return max(dated, key=lambda d: d[0])[1] if dated else None

    def run(self) -> None:
        fh = None
        current = None
        read = set()  # the files read to the end: never read again
        buffer = ""
        def follow():
            """Move to a newer file (glog may have opened one of its own first): the rest of the old one, then
            the new one."""
            nonlocal fh, current, buffer
            path = self._file()
            if path is None or path == current or path in read:
                return
            if fh is not None:
                for line in (buffer + fh.read()).split("\n"):
                    self.line(line)
                fh.close()
                fh, buffer = None, ""
                read.add(current)
            try:
                fh, current = open(path, "r", errors="replace"), path
            except OSError:
                fh = None

        while True:
            stopping = self.stop.is_set()  # read before the last look: a file made meanwhile is still followed
            follow()
            if fh is not None:
                chunk = fh.read()
                if chunk:
                    buffer += chunk
                    *lines, buffer = buffer.split("\n")
                    for line in lines:
                        self.line(line)
            if stopping:
                if fh is not None:
                    for line in (buffer + fh.read()).split("\n"):
                        self.line(line)
                    fh.close()
                break
            time.sleep(self.interval)

    def line(self, text: str) -> None:
        parsed = parse(text)
        if parsed is None:
            return
        self.lines += 1
        if parsed.kind == "stage" and self.stages is not None:  # rotation averaging -> rotation_averaging
            self.stages.mark(_RUNNING.search(text).group(1).lower().replace(" ", "_"))
        fraction = parsed.fraction
        if parsed.kind == "register" and self.total and parsed.b is not None:
            fraction = min(1.0, parsed.b / self.total)
        if parsed.kind == "sees":  # one of these every photo placed: at most one a second
            now = time.monotonic()
            if now - self.last_sees < 1.0:
                return
            self.last_sees = now
        try:
            phase = self.phases.get(parsed.kind)
            if fraction is not None and phase is not None:
                start, span = phase
                self.progress(start + span * min(1.0, fraction), parsed.message)
            else:
                self.progress.message(parsed.message)
        except Exception:  # the step is being cancelled: the thread just stops reporting
            self.stop.set()


@contextlib.contextmanager
def relay(progress: Progress | None, folder: Path | str, total: int | None = None,
          phases: dict[str, tuple[float, float]] | None = None, stages: Stages | None = None):
    """COLMAP's log of the ``with`` block relayed to ``progress``: ``phases`` maps a kind of line
    (``features``, ``blocks``, ``blocks2``, ``register``, ``stage``, ``undistort``, ``fusing``) to the
    ``(start, span)`` of the step's fraction it fills; ``total`` is the number of photos a mapper can
    place. Lines of other kinds reach the progress as messages only. The log file lives in ``folder``
    for the duration of the block. Nothing happens without pycolmap or inside another relay.

    ``stages``: each stage COLMAP announces (``=== Running rotation averaging ===``) is marked there
    (:meth:`~pyarchinit_photogrammetry.engine.timing.Stages.mark`) by its name in small letters, spaces
    to underscores (``rotation_averaging``), and the last one is closed when the block ends. The log is
    read every 0.25 s, and a boundary is known to that only when glog writes out each line
    (:data:`~pyarchinit_photogrammetry.engine.timing.LIVE_LOG_ENV`, which the package also asks for when
    it is imported before pycolmap); otherwise it is known to glog's buffer - a stage can be marked late,
    and stages whose lines come out together get 0.0 s. The seconds of the step are exact either way."""
    progress = as_progress(progress)
    try:
        import pycolmap
    except ImportError:  # pragma: no cover
        yield
        return
    folder = Path(folder)
    with _LOCK:
        nested = bool(_ACTIVE)
        if not nested:
            _ACTIVE.append(str(folder))
    if nested:
        yield
        return
    folder.mkdir(parents=True, exist_ok=True)
    prefix = folder / "colmap_log."
    for old in folder.glob(prefix.name + "*"):
        with contextlib.suppress(OSError):
            old.unlink()
    lg = pycolmap.logging
    saved = (lg.minloglevel, lg.stderrthreshold, lg.alsologtostderr)
    tail = _Tail(prefix, progress, total, phases, stages=stages)
    try:
        lg.set_log_destination(lg.Level.INFO, str(prefix))
        lg.minloglevel = 0
        lg.alsologtostderr = False
        lg.stderrthreshold = 1  # warnings and errors still reach the terminal
        tail.start()
        yield
    finally:
        lg.set_log_destination(lg.Level.INFO, "")  # closes (and flushes) the file
        lg.minloglevel, lg.stderrthreshold, lg.alsologtostderr = saved
        tail.stop.set()
        tail.join(5.0)
        if stages is not None:  # the last stage of the log ends with it, not with whatever the step does next
            stages.close()
        with _LOCK:
            if _ACTIVE:
                _ACTIVE.pop()
        for old in folder.glob(prefix.name + "*"):
            with contextlib.suppress(OSError):
                old.unlink()
