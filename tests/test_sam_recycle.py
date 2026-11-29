"""The SAM worker is recycled after N requests or above a memory limit (issue #33).

Runs the fake worker (``PPG_SAM_FAKE``) with this Python: no PyTorch needed. With
``PPG_SAM_FAKE_LEAK_MB`` the fake keeps that much memory per request, like the real worker did.
"""
from __future__ import annotations

import sys

import numpy as np
import pytest

from pyarchinit_photogrammetry.ai import sam_env


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setenv("PPG_SAM_FAKE", "1")
    monkeypatch.delenv("PPG_SAM_FAKE_LEAK_MB", raising=False)
    monkeypatch.delenv("PPG_SAM_MAX_REQUESTS", raising=False)
    monkeypatch.delenv("PPG_SAM_MEMORY_LIMIT_MB", raising=False)
    made = []

    def make(**kw):
        s = sam_env.ExternalSam2Segmenter(python=sys.executable, **kw)
        made.append(s)
        return s

    yield make
    for s in made:
        s.close()


def _image(k):
    img = np.zeros((96, 128, 3), np.uint8)
    img[..., 0] = k
    return img


def _auto_all(seg, n):
    out, pids = [], []
    for k in range(n):
        out.append(seg.segment_auto(_image(k), points_per_side=16, min_area=10))
        pids.append(seg._proc.pid if seg._proc is not None else None)
    return out, pids


def test_worker_reports_its_memory(fake):
    seg = fake()
    seg.segment_box(_image(0), [10, 10, 50, 40])
    assert seg.memory is not None and seg.memory > 5 * 2 ** 20  # a Python with numpy


def test_recycled_after_max_requests(fake):
    reference, _ = _auto_all(fake(max_requests=0, memory_limit_mb=0), 7)
    seg = fake(max_requests=3, memory_limit_mb=0)
    first = seg._proc.pid
    masks, _ = _auto_all(seg, 7)
    assert seg.restarts == 2  # requests 1-3, 4-6, 7
    assert seg._proc.pid != first
    assert seg.device == "fake"
    for a, b in zip(masks, reference):
        assert len(a) == len(b) and all(np.array_equal(x, y) for x, y in zip(a, b))
    # the other operations go through the recycled worker as well
    assert seg.segment_box(_image(0), [10, 10, 50, 40]).sum() == 40 * 30


def test_recycled_above_memory_limit(fake, monkeypatch):
    base = fake(max_requests=0, memory_limit_mb=0)
    reference, _ = _auto_all(base, 10)
    start = base.memory
    base.close()

    monkeypatch.setenv("PPG_SAM_FAKE_LEAK_MB", "40")
    leaking = fake(max_requests=0, memory_limit_mb=0)
    _auto_all(leaking, 6)
    assert leaking.memory > start + 150 * 2 ** 20  # without recycling the worker grows
    leaking.close()

    limit_mb = start / 2 ** 20 + 100
    seg = fake(max_requests=0, memory_limit_mb=limit_mb)
    masks, pids = _auto_all(seg, 10)
    assert seg.restarts >= 2
    assert len(set(p for p in pids if p is not None)) >= 2
    assert seg.memory < (limit_mb + 60) * 2 ** 20
    for a, b in zip(masks, reference):
        assert len(a) == len(b) and all(np.array_equal(x, y) for x, y in zip(a, b))


def test_limits_from_the_environment(fake, monkeypatch):
    monkeypatch.setenv("PPG_SAM_MAX_REQUESTS", "2")
    monkeypatch.setenv("PPG_SAM_MEMORY_LIMIT_MB", "0")
    seg = fake()
    assert seg.max_requests == 2 and seg.memory_limit == 0
    _auto_all(seg, 5)
    assert seg.restarts == 2
    monkeypatch.delenv("PPG_SAM_MAX_REQUESTS")
    monkeypatch.delenv("PPG_SAM_MEMORY_LIMIT_MB")
    seg = fake()
    assert seg.max_requests == sam_env.MAX_REQUESTS
    assert seg.memory_limit == sam_env.MEMORY_LIMIT_MB * 2 ** 20


def test_close_after_recycling_is_quiet(fake):
    seg = fake(max_requests=1, memory_limit_mb=0)
    seg.segment_auto(_image(0), points_per_side=16, min_area=10)
    assert seg._due  # replaced at the start of the next request, not while this one returns
    seg.close()
    assert seg._proc is None
    seg.close()


@pytest.fixture
def spawned(monkeypatch):
    """Every worker process the segmenter starts."""
    procs = []
    real = sam_env.subprocess.Popen

    def popen(*a, **kw):
        p = real(*a, **kw)
        procs.append(p)
        return p

    monkeypatch.setattr(sam_env.subprocess, "Popen", popen)
    return procs


def test_replacement_that_fails_to_start_is_retried(fake, spawned, monkeypatch, tmp_path):
    seg = fake(max_requests=1, memory_limit_mb=0)
    reference = seg.segment_auto(_image(1), points_per_side=16, min_area=10)
    flag = tmp_path / "fail-init"
    flag.write_text("x")
    monkeypatch.setenv("PPG_SAM_FAKE_FAIL_INIT", str(flag))  # the next worker fails its init once
    with pytest.raises(RuntimeError, match="init failed"):
        seg.segment_auto(_image(1), points_per_side=16, min_area=10)
    assert seg.restarts == 0
    again = seg.segment_auto(_image(1), points_per_side=16, min_area=10)  # a new worker, not "init first"
    assert all(np.array_equal(x, y) for x, y in zip(again, reference))
    assert seg.restarts == 1
    live = [p for p in spawned if p.poll() is None]
    assert live == [seg._proc] or (seg._due and live in ([], [seg._proc]))


def test_dead_worker_is_replaced(fake):
    seg = fake(max_requests=0, memory_limit_mb=0)
    box = seg.segment_box(_image(0), [10, 10, 50, 40])
    first = seg._proc.pid
    seg._proc.kill()
    seg._proc.wait()
    assert np.array_equal(seg.segment_box(_image(0), [10, 10, 50, 40]), box)
    assert seg._proc.pid != first and seg.restarts == 1


def test_worker_dying_in_a_request_raises_then_is_replaced(fake, monkeypatch, tmp_path):
    flag = tmp_path / "die"
    monkeypatch.setenv("PPG_SAM_FAKE_DIE", str(flag))  # the worker exits in a request while the file exists
    seg = fake(max_requests=0, memory_limit_mb=0)
    seg.segment_box(_image(0), [10, 10, 50, 40])
    flag.write_text("x")
    with pytest.raises(RuntimeError, match="SAM 2.1"):  # not retried: the request may be what killed it
        seg.segment_box(_image(0), [10, 10, 50, 40])
    flag.unlink()
    assert seg.segment_box(_image(0), [10, 10, 50, 40]).sum() == 40 * 30
    assert seg.restarts == 1


def test_only_automatic_requests_count(fake):
    seg = fake(max_requests=2, memory_limit_mb=0)
    for _ in range(6):  # clicks: cheap, the memory limit covers them
        seg.segment_points(_image(0), [[30, 30]], [1])
    assert seg.restarts == 0 and not seg._due
    _auto_all(seg, 3)
    assert seg.restarts == 1


def test_no_thrashing_when_a_fresh_worker_is_over_the_limit(fake, caplog):
    seg = fake(max_requests=0, memory_limit_mb=1)  # below any Python
    with caplog.at_level("INFO", logger="pyarchinit_photogrammetry.ai.sam_env"):
        _auto_all(seg, 6)
    assert seg.restarts == 0
    assert seg._limit > seg.memory_limit
    assert any("limit" in r.getMessage() for r in caplog.records)


def test_recycling_is_logged(fake, caplog):
    seg = fake(max_requests=2, memory_limit_mb=0)
    with caplog.at_level("INFO", logger="pyarchinit_photogrammetry.ai.sam_env"):
        _auto_all(seg, 3)
    msgs = [r.getMessage() for r in caplog.records if r.levelname == "INFO"]
    assert any("replaced" in m and "2 automatic" in m and "MB" in m for m in msgs)


@pytest.mark.parametrize("value", ["inf", "-5", "abc", "nan"])
def test_invalid_environment_values_fall_back(fake, monkeypatch, caplog, value):
    monkeypatch.setenv("PPG_SAM_MAX_REQUESTS", value)
    monkeypatch.setenv("PPG_SAM_MEMORY_LIMIT_MB", value)
    with caplog.at_level("WARNING", logger="pyarchinit_photogrammetry.ai.sam_env"):
        seg = fake()
    assert seg.max_requests == sam_env.MAX_REQUESTS
    assert seg.memory_limit == sam_env.MEMORY_LIMIT_MB * 2 ** 20
    assert sum("PPG_SAM_" in r.getMessage() for r in caplog.records) == 2


def test_install_closes_the_old_segmenter():
    pytest.importorskip("PySide6")
    from types import SimpleNamespace

    from pyarchinit_photogrammetry.gui.main_window import MainWindow

    closed = []
    win = SimpleNamespace(sam=SimpleNamespace(close=lambda: closed.append(1)))
    MainWindow._drop_sam(win)
    assert closed == [1] and win.sam is None
    MainWindow._drop_sam(win)  # nothing to close
