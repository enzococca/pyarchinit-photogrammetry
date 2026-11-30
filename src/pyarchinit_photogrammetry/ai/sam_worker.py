"""Segment Anything 2.1 worker process.

This file is run by a separate Python interpreter (the SAM environment that the
application installs on demand, with PyTorch and sam2), so it imports nothing from
pyarchinit_photogrammetry. Protocol on stdin/stdout: each message is an 8-byte
big-endian length followed by a pickle. Requests are dicts with ``op``:

* ``init``   ``{"model", "device"?}`` -> ``{"device"}``
* ``points`` ``{"image", "points", "labels", "box"?}`` -> ``{"mask"}`` (bool HxW)
* ``box``    ``{"image", "box"}`` -> ``{"mask"}``
* ``auto``   ``{"image", "points_per_side", "min_area", "options"?}`` -> ``{"masks"}`` (packed bits);
  ``options`` go to ``SAM2AutomaticMaskGenerator`` (``crop_n_layers``, ``pred_iou_thresh``...)
* ``quit``

The device is CUDA, else Apple's GPU (MPS, with ``PYTORCH_ENABLE_MPS_FALLBACK`` for the few
operations Metal lacks), else the CPU.

Replies are ``{"ok": True, ...}`` or ``{"ok": False, "error": traceback}``. After each
request the worker drops what it held for it and returns the GPU allocator's cache to the system
(``torch.mps.empty_cache()``, ``torch.cuda.empty_cache()``): without it the cache grew by about
0.3 GB per automatic segmentation on MPS (issue #33).

``PPG_SAM_FAKE=1`` answers with simple synthetic masks without loading torch (tests);
``PPG_SAM_FAKE_LEAK_MB`` makes that fake keep so many megabytes per request (a leaking worker);
``PPG_SAM_FAKE_FAIL_INIT`` and ``PPG_SAM_FAKE_DIE`` name files: while the first exists the fake's
init fails once (it deletes the file), while the second exists the fake exits in a request.
"""
from __future__ import annotations

import ctypes
import gc
import os
import pickle
import struct
import sys
import traceback

MODELS = {"tiny": "facebook/sam2.1-hiera-tiny", "small": "facebook/sam2.1-hiera-small",
          "base_plus": "facebook/sam2.1-hiera-base-plus", "large": "facebook/sam2.1-hiera-large"}


def _read(stream):
    head = stream.read(8)
    if len(head) < 8:
        return None
    (n,) = struct.unpack(">Q", head)
    return pickle.loads(stream.read(n))


def _write(stream, obj) -> None:
    data = pickle.dumps(obj, protocol=4)
    stream.write(struct.pack(">Q", len(data)))
    stream.write(data)
    stream.flush()


def memory_bytes(pid: int | None = None) -> int | None:
    """The memory of process ``pid`` (None: this one): the physical footprint on macOS
    (``proc_pid_rusage``, the figure of Activity Monitor, Apple GPU memory included), the
    resident set on Linux and Windows (the working set), None when it cannot be read. The
    memory of an NVIDIA card (CUDA) is not in it: there the cache emptied after each request
    and the count of requests keep the worker in bounds."""
    pid = os.getpid() if pid is None else int(pid)
    try:
        if sys.platform == "darwin":
            class _Rusage(ctypes.Structure):  # rusage_info_v2 (sys/resource.h)
                _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
                    "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins", "wired_size",
                    "resident_size", "phys_footprint", "proc_start_abstime", "proc_exit_abstime",
                    "child_user_time", "child_system_time", "child_pkg_idle_wkups", "child_interrupt_wkups",
                    "child_pageins", "child_elapsed_abstime", "diskio_bytesread", "diskio_byteswritten")]

            info = _Rusage()
            libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            if libc.proc_pid_rusage(pid, 2, ctypes.byref(info)) == 0:
                return int(info.phys_footprint)
            return None
        if os.name == "nt":
            from ctypes import wintypes

            class _Counters(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                    (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                                   "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                                   "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]

            k32 = ctypes.WinDLL("kernel32")
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.CloseHandle.restype = wintypes.BOOL
            psapi = ctypes.WinDLL("psapi")
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
            handle = k32.OpenProcess(0x1000 | 0x0010, False, pid)  # QUERY_LIMITED_INFORMATION | VM_READ
            if not handle:
                return None
            try:
                c = _Counters()
                c.cb = ctypes.sizeof(c)
                if psapi.GetProcessMemoryInfo(handle, ctypes.byref(c), c.cb):
                    return int(c.WorkingSetSize)
                return None
            finally:
                k32.CloseHandle(handle)
        with open(f"/proc/{pid}/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except Exception:
        return None


def _release() -> None:
    """Give back what a request left behind: Python objects and the GPU allocator's cache."""
    gc.collect()
    torch = sys.modules.get("torch")  # never imported here when it is not loaded already
    if torch is None:
        return
    try:
        if torch.cuda.is_available():
            torch.cuda.synchronize()
            torch.cuda.empty_cache()
        mps = getattr(torch, "mps", None)
        if mps is not None and torch.backends.mps.is_available():
            mps.synchronize()  # the buffers of work still queued on the GPU are freed only when it ends
            mps.empty_cache()
    except Exception:
        pass


class _Fake:
    device = "fake"

    def __init__(self):
        flag = os.environ.get("PPG_SAM_FAKE_FAIL_INIT")
        if flag and os.path.exists(flag):
            os.remove(flag)
            raise RuntimeError("fake init failed")
        self._kept = []  # PPG_SAM_FAKE_LEAK_MB: what a leaking worker keeps
        self._leak = int(float(os.environ.get("PPG_SAM_FAKE_LEAK_MB", "0") or 0) * 2 ** 20)

    def _grow(self):
        flag = os.environ.get("PPG_SAM_FAKE_DIE")
        if flag and os.path.exists(flag):
            os._exit(3)
        if self._leak:
            block = bytearray(self._leak)
            block[::4096] = b"\x01" * len(block[::4096])  # touched: really resident
            self._kept.append(block)

    def points(self, image, points, labels, box=None):
        import numpy as np

        self._grow()
        h, w = image.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w]
        x, y = points[0]
        return (xx - x) ** 2 + (yy - y) ** 2 < (min(h, w) * 0.1) ** 2

    def box(self, image, box):
        self._grow()
        return self._rect(image, box)

    @staticmethod
    def _rect(image, box):
        import numpy as np

        m = np.zeros(image.shape[:2], bool)
        x0, y0, x1, y1 = (int(round(v)) for v in box)
        m[y0:y1, x0:x1] = True
        return m

    def auto(self, image, points_per_side, min_area, **options):
        self._grow()
        h, w = image.shape[:2]
        return [self._rect(image, (w * 0.1, h * 0.1, w * 0.4, h * 0.4)), self._rect(image, (w * 0.5, h * 0.5, w * 0.9, h * 0.9))]


class _Sam:
    def __init__(self, model: str, device: str | None):
        import torch
        from sam2.sam2_image_predictor import SAM2ImagePredictor

        if device is None:
            device = "cuda" if torch.cuda.is_available() else (
                "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu")
        self.device = device
        self.predictor = SAM2ImagePredictor.from_pretrained(MODELS.get(model, model), device=device)
        self.model = self.predictor.model
        self._key = None

    def _set(self, image):
        key = (image.shape, int(image[::97, ::97].sum()))
        if key != self._key:
            self.predictor.set_image(image)
            self._key = key

    def points(self, image, points, labels, box=None):
        import numpy as np
        import torch

        self._set(image)
        many = box is None and len(points) == 1  # one click is ambiguous: take SAM's best of three
        with torch.inference_mode():
            masks, scores, _ = self.predictor.predict(point_coords=np.asarray(points, float),
                                                      point_labels=np.asarray(labels, int),
                                                      box=None if box is None else np.asarray(box, float)[None],
                                                      multimask_output=many)
        return masks[int(np.argmax(scores))].astype(bool)

    def box(self, image, box):
        import numpy as np
        import torch

        self._set(image)
        with torch.inference_mode():
            masks, _, _ = self.predictor.predict(box=np.asarray(box, float)[None], multimask_output=False)
        return masks[0].astype(bool)

    def auto(self, image, points_per_side, min_area, **options):
        import torch
        from sam2.automatic_mask_generator import SAM2AutomaticMaskGenerator

        gen = SAM2AutomaticMaskGenerator(self.model, points_per_side=points_per_side, min_mask_region_area=min_area,
                                         **options)
        with torch.inference_mode():
            res = gen.generate(image)
        out = [r["segmentation"].astype(bool) for r in sorted(res, key=lambda r: -r["area"])]
        del gen, res  # the generator's own predictor holds the features of the last crop
        return out


def main() -> int:
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")  # before torch is imported
    proto_in = os.fdopen(os.dup(0), "rb")
    proto_out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # anything printed by torch/huggingface goes to stderr, not into the protocol
    engine = None
    while True:
        req = _read(proto_in)
        if req is None or req.get("op") == "quit":
            return 0
        try:
            op = req["op"]
            if op == "init":
                engine = _Fake() if os.environ.get("PPG_SAM_FAKE") else _Sam(req.get("model", "small"), req.get("device"))
                reply = {"device": engine.device}
            elif engine is None:
                raise RuntimeError("init first")
            elif op == "points":
                reply = {"mask": engine.points(req["image"], req["points"], req["labels"], req.get("box"))}
            elif op == "box":
                reply = {"mask": engine.box(req["image"], req["box"])}
            elif op == "auto":
                import numpy as np

                masks = engine.auto(req["image"], req.get("points_per_side", 32), req.get("min_area", 500),
                                    **(req.get("options") or {}))
                reply = {"masks": [np.packbits(m) for m in masks], "shape": req["image"].shape[:2]}
                del masks
            else:
                raise ValueError(f"unknown op {op}")
            reply["ok"] = True
        except Exception:
            reply = {"ok": False, "error": traceback.format_exc()}
        del req
        _release()
        _write(proto_out, reply)
        del reply


if __name__ == "__main__":
    sys.exit(main())
