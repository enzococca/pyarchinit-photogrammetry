"""Segment Anything 2.1 for installations without PyTorch (the packaged application).

PyTorch is too large to ship inside the application, so SAM 2.1 lives in a separate
Python environment that the interface installs on request with ``uv`` (downloaded from
its official GitHub release when it is not on the system):

    <app data>/pyarchinit-photogrammetry/sam-env/   (PPG_SAM_ENV overrides it)

The model runs in a worker process of that environment (``sam_worker.py``) and
:class:`ExternalSam2Segmenter` talks to it; it has the same methods as
:class:`~pyarchinit_photogrammetry.ai.sam.Sam2Segmenter`, so everything else is unchanged.

When PyTorch and sam2 are installed beside the program (the ``[sam]`` extra) the same worker runs
with this Python: never PyTorch in the program's process, where pycolmap is loaded. Each brings
its own OpenMP runtime, and the second to start aborts the process (``OMP: Error #15``).
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import tarfile
import threading
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

PACKAGES = ["torch", "sam2", "huggingface_hub", "numpy", "pillow", "kornia"]  # kornia: learned key points (engine.learned)
UV_URL = "https://github.com/astral-sh/uv/releases/latest/download/uv-{target}.{ext}"


def data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "pyarchinit-photogrammetry"


def env_dir() -> Path:
    return Path(os.environ["PPG_SAM_ENV"]) if os.environ.get("PPG_SAM_ENV") else data_dir() / "sam-env"


def env_python(env: Path | None = None) -> Path:
    env = env or env_dir()
    return env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def is_installed(env: Path | None = None) -> bool:
    env = env or env_dir()
    return env_python(env).exists() and (env / "ppg-sam.json").exists()


def in_process_available() -> bool:
    """PyTorch and sam2 installed for this Python (pip installs with the [sam] extra), with
    huggingface_hub that downloads the weights (sam2 does not require it). Looked up, not
    imported: importing PyTorch here would start its OpenMP runtime beside pycolmap's."""
    if getattr(sys, "frozen", False):  # the packaged application: its executable is not a Python
        return False
    try:
        return all(importlib.util.find_spec(name) is not None for name in ("torch", "sam2", "huggingface_hub"))
    except (ImportError, ValueError):
        return False


def available() -> str | None:
    """``"local"`` (the worker runs with this Python), ``"external"`` or None."""
    if in_process_available():
        return "local"
    if is_installed():
        return "external"
    return None


def _uv_target() -> tuple[str, str]:
    mach = platform.machine().lower()
    arm = mach in ("arm64", "aarch64")
    if sys.platform == "darwin":
        return ("aarch64" if arm else "x86_64") + "-apple-darwin", "tar.gz"
    if os.name == "nt":
        return ("aarch64" if arm else "x86_64") + "-pc-windows-msvc", "zip"
    return ("aarch64" if arm else "x86_64") + "-unknown-linux-gnu", "tar.gz"


def find_uv(progress=None) -> Path:
    """``uv`` on PATH, in the data folder, or downloaded there from the official release."""
    found = shutil.which("uv")
    if found:
        return Path(found)
    exe = data_dir() / "bin" / ("uv.exe" if os.name == "nt" else "uv")
    if exe.exists():
        return exe
    target, ext = _uv_target()
    url = UV_URL.format(target=target, ext=ext)
    if progress:
        progress(0.02, f"Download di uv ({target})")
    with urllib.request.urlopen(url, timeout=120) as r:  # noqa: S310 - fixed https URL
        data = r.read()
    exe.parent.mkdir(parents=True, exist_ok=True)
    name = exe.name
    if ext == "zip":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            member = next(m for m in z.namelist() if m.endswith("/" + name) or m == name)
            exe.write_bytes(z.read(member))
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            member = next(m for m in t.getmembers() if m.name.endswith("/" + name) or m.name == name)
            exe.write_bytes(t.extractfile(member).read())
    exe.chmod(0o755)
    return exe


def install(progress=None, env: Path | None = None, packages: list[str] | None = None) -> Path:
    """Create the SAM environment (Python 3.12 + PyTorch + sam2). Several minutes and
    about 1-2 GB; model weights are downloaded on first use."""
    from ..core.progress import as_progress

    progress = as_progress(progress)
    env = env or env_dir()
    uv = find_uv(progress)
    env.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV", "CONDA"))}
    progress(0.05, "Creazione dell'ambiente Python per SAM 2.1")
    _run([str(uv), "venv", "--python", "3.12", "--allow-existing", str(env)], clean, progress, 0.05, 0.15)
    progress(0.15, "Installazione di PyTorch e SAM 2.1 (alcuni minuti)")
    args = torch_backend_args(uv, clean)
    if args and sys.platform != "darwin" and installed_device(env) == "cpu":
        args += ["--reinstall-package", "torch"]  # an older install got the CPU build: look for the GPU again
    wanted = list(packages or PACKAGES)
    if sys.platform == "win32" and platform.machine().upper() == "ARM64" and "torch" in wanted:
        # PyTorch and torchvision for Windows on ARM exist only on their own index, and sam2 (a source
        # archive) wants them while it builds: first those two, then the rest built against them
        _run([str(uv), "pip", "install", "--python", str(env_python(env))] + args + ["torch", "torchvision"], clean,
             progress, 0.15, 0.75)
        _run([str(uv), "pip", "install", "--python", str(env_python(env)), "--no-build-isolation"]
             + [w for w in wanted if w not in ("torch", "torchvision")], clean, progress, 0.75, 0.95)
    else:
        _run([str(uv), "pip", "install", "--python", str(env_python(env))] + args + wanted, clean,
             progress, 0.15, 0.95)
    out = subprocess.run([str(env_python(env)), "-c", _CHECK], capture_output=True, text=True, env=clean,
                         close_fds=False, timeout=600)
    if out.returncode != 0:
        raise RuntimeError("SAM 2.1 installato ma non si importa:\n" + out.stderr[-1500:])
    info = json.loads(out.stdout.strip().splitlines()[-1])
    (env / "ppg-sam.json").write_text(json.dumps({"packages": packages or PACKAGES, **info}), encoding="utf-8")
    progress(1.0, f"SAM 2.1 pronto (PyTorch {info['torch']}, {DEVICE_NAMES.get(info.get('device'), 'CPU')})")
    return env


# what the environment can run on: NVIDIA (CUDA), Apple GPU (MPS) or the processor
_CHECK = ("import torch, sam2, json; mps = getattr(torch.backends, 'mps', None); "
          "print(json.dumps({'torch': torch.__version__, 'device': 'cuda' if torch.cuda.is_available() else "
          "'mps' if mps is not None and mps.is_available() else 'cpu'}))")
DEVICE_NAMES = {"cuda": "GPU NVIDIA (CUDA)", "mps": "GPU Apple (Metal)", "cpu": "CPU"}


def torch_backend_args(uv: str | Path, env: dict | None = None) -> list[str]:
    """``--torch-backend auto`` when ``uv`` knows it: uv then picks the PyTorch build for the
    graphics card (CUDA on Windows and Linux with an NVIDIA driver; the PyPI wheels for
    Windows are CPU only). Older ``uv`` versions get no option."""
    try:
        out = subprocess.run([str(uv), "pip", "install", "--help"], capture_output=True, text=True, env=env,
                             close_fds=False, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return []
    return ["--torch-backend", "auto"] if "--torch-backend" in out.stdout else []


def installed_device(env: Path | None = None) -> str | None:
    """Device recorded when the environment was installed (``cuda``, ``mps``, ``cpu``)."""
    try:
        return json.loads(((env or env_dir()) / "ppg-sam.json").read_text(encoding="utf-8")).get("device")
    except (OSError, ValueError):
        return None


def _run(cmd, env, progress, start: float, end: float) -> None:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                            close_fds=False)
    lines = []
    k = 0
    for line in proc.stdout:  # uv prints one line per resolved/installed package
        line = line.rstrip()
        lines.append(line)
        k += 1
        progress(min(end, start + (end - start) * (1 - 1 / (1 + k / 20))), line[-120:] or "...")
    if proc.wait() != 0:
        raise RuntimeError("installazione non riuscita:\n" + "\n".join(lines[-25:]))


def remove(env: Path | None = None) -> None:
    shutil.rmtree(env or env_dir(), ignore_errors=True)


# a worker is replaced by a fresh one after so many requests, or when its memory before a request is above
# the limit (issue #33: the memory of a long run of automatic segmentations kept growing); 0 turns either off
MAX_REQUESTS = 50
MEMORY_LIMIT_MB = 6144


def _env_int(name: str, default: int) -> int:
    try:
        return int(float(os.environ.get(name, "") or default))
    except ValueError:
        return default


class ExternalSam2Segmenter:
    """SAM 2.1 running in the SAM environment (see module docstring).

    The worker is recycled transparently: after ``max_requests`` requests, or when its memory
    before a request is above ``memory_limit_mb``, it is closed and the request goes to a new one
    with the same model and device (a few seconds to load the weights again). The memory is read
    from outside the worker just before each request (:func:`sam_worker.memory_bytes`: on macOS the
    physical footprint, Apple GPU included), when what Metal frees at the end of a request has gone
    back: read inside the worker right after a request it was up to twice as large. Defaults from
    ``PPG_SAM_MAX_REQUESTS`` and ``PPG_SAM_MEMORY_LIMIT_MB``, else :data:`MAX_REQUESTS` and
    :data:`MEMORY_LIMIT_MB`; 0 turns either off. ``memory`` is the last figure read (bytes, None
    when unknown), ``restarts`` how many times the worker was replaced."""

    def __init__(self, model: str = "small", device: str | None = None, python: str | Path | None = None,
                 max_requests: int | None = None, memory_limit_mb: float | None = None):
        self._python = str(python or env_python())
        self._model = model
        self._want_device = device
        self.max_requests = _env_int("PPG_SAM_MAX_REQUESTS", MAX_REQUESTS) if max_requests is None else int(max_requests)
        limit = _env_int("PPG_SAM_MEMORY_LIMIT_MB", MEMORY_LIMIT_MB) if memory_limit_mb is None else memory_limit_mb
        self.memory_limit = int(float(limit) * 2 ** 20)
        self.memory: int | None = None
        self.restarts = 0
        self._lock = threading.Lock()
        self._stderr: list[str] = []
        self._proc = None
        with self._lock:
            self._start()
        self.device = self._device
        from .sam_worker import memory_bytes

        self.memory = memory_bytes(self._proc.pid)

    def _start(self) -> None:
        worker = Path(__file__).with_name("sam_worker.py")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV"))}
        env["PYTHONNOUSERSITE"] = "1"
        env.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")  # Apple GPU, CPU for the few operations it lacks
        proc = subprocess.Popen([self._python, "-u", str(worker)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env=env, close_fds=False)
        threading.Thread(target=self._drain, args=(proc,), daemon=True).start()
        self._proc = proc
        self._served = 0
        reply = self._exchange({"op": "init", "model": self._model, "device": self._want_device})
        self._device = reply["device"]
        self._want_device = self._device  # a new worker runs where the first one did

    def _drain(self, proc) -> None:
        for line in proc.stderr:
            self._stderr.append(line.decode("utf-8", "replace").rstrip())
            del self._stderr[:-200]

    def _exchange(self, req: dict) -> dict:
        import pickle

        if self._proc.poll() is not None:
            raise RuntimeError("il processo di SAM 2.1 si è chiuso:\n" + "\n".join(self._stderr[-20:]))
        data = pickle.dumps(req, protocol=4)
        self._proc.stdin.write(struct.pack(">Q", len(data)) + data)
        self._proc.stdin.flush()
        head = self._proc.stdout.read(8)
        if len(head) < 8:
            raise RuntimeError("SAM 2.1 non ha risposto:\n" + "\n".join(self._stderr[-20:]))
        (n,) = struct.unpack(">Q", head)
        reply = pickle.loads(self._proc.stdout.read(n))
        if not reply.get("ok"):
            raise RuntimeError("SAM 2.1: " + reply.get("error", "errore"))
        return reply

    def _stop(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        import pickle

        try:
            data = pickle.dumps({"op": "quit"}, protocol=4)
            proc.stdin.write(struct.pack(">Q", len(data)) + data)
            proc.stdin.flush()
            proc.wait(timeout=10)
        except Exception:
            pass
        try:
            proc.kill()
            proc.wait(timeout=10)
        except Exception:
            pass
        for stream in (proc.stdin, proc.stdout):
            try:
                stream.close()
            except Exception:
                pass

    def _call(self, req: dict) -> dict:
        from .sam_worker import memory_bytes  # standard library only: no PyTorch here

        with self._lock:
            if self._proc is not None and self._served:
                self.memory = memory_bytes(self._proc.pid)
                if self.memory_limit > 0 and self.memory is not None and self.memory > self.memory_limit:
                    self._stop()
            if self._proc is None:  # recycled
                self._start()
                self.restarts += 1
                self.memory = memory_bytes(self._proc.pid)
            try:
                reply = self._exchange(req)
            finally:
                self._served += 1
            if self.max_requests > 0 and self._served >= self.max_requests:
                self._stop()
        return reply

    def segment_points(self, image, points, labels):
        return self._call({"op": "points", "image": np.ascontiguousarray(image), "points": np.asarray(points, float),
                           "labels": np.asarray(labels, int)})["mask"]

    def segment_points_box(self, image, points, labels, box):
        return self._call({"op": "points", "image": np.ascontiguousarray(image), "points": np.asarray(points, float),
                           "labels": np.asarray(labels, int), "box": np.asarray(box, float)})["mask"]

    def segment_box(self, image, box):
        return self._call({"op": "box", "image": np.ascontiguousarray(image), "box": np.asarray(box, float)})["mask"]

    def segment_auto(self, image, points_per_side: int = 32, min_area: int = 500, **options):
        r = self._call({"op": "auto", "image": np.ascontiguousarray(image), "points_per_side": points_per_side,
                        "min_area": min_area, "options": options})
        h, w = r["shape"]
        return [np.unpackbits(m)[: h * w].reshape(h, w).astype(bool) for m in r["masks"]]

    def close(self) -> None:
        with self._lock:
            self._stop()

    def __del__(self):  # pragma: no cover
        try:
            self._proc.kill()
        except Exception:
            pass


def make_segmenter(model: str = "small"):
    """The SAM 2.1 segmenter available here, always in a worker process (see the module): with
    this Python, with the external environment, or ImportError."""
    mode = available()
    if mode == "local":
        return ExternalSam2Segmenter(model, python=sys.executable)
    if mode == "external":
        return ExternalSam2Segmenter(model)
    raise ImportError("SAM 2.1 non è installato")


__all__ = ["available", "install", "is_installed", "env_dir", "env_python", "make_segmenter",
           "ExternalSam2Segmenter", "MAX_REQUESTS", "MEMORY_LIMIT_MB", "remove", "find_uv", "torch_backend_args", "installed_device", "DEVICE_NAMES"]
