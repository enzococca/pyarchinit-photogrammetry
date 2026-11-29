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
    seg.segment_box(_image(0), [10, 10, 50, 40])
    assert seg._proc is None  # recycled: the next request starts a new worker
    seg.close()
    seg.close()
