"""Agisoft Metashape Professional on this computer: find it, and run the script of an *Export for Metashape* folder.

The folder written by :func:`..io.exchange.export_metashape` holds ``import_to_metashape.py`` (the text of
:mod:`.import_to_metashape`), which Metashape Professional runs with ``-r``: it builds the project from the files of the
folder with Metashape's public Python API and saves a ``.psx`` beside them. :func:`run_in_metashape` launches it,
waits (cancellable), and returns what the script wrote in ``import_to_metashape_result.json``.

Only the Professional edition runs Python scripts: :func:`find_metashape_pro` looks for it in a path given (a setting
of the interface, ``--metashape`` of the command), in ``PPG_METASHAPE``, then where its installers put it. The
Standard edition is not used: the README of the folder gives the steps by hand.
"""
from __future__ import annotations

import glob
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

log = logging.getLogger(__name__)

ENV = "PPG_METASHAPE"
SCRIPT = "import_to_metashape.py"
RESULT = "import_to_metashape_result.json"
_STEP = re.compile(r"^\d\d:\d\d:\d\d (.+)$")


def _executable(path) -> Path | None:
    """The program of a Metashape Professional install named by ``path``: the executable itself, a macOS ``.app``
    bundle or the folder of the install."""
    p = Path(os.path.expanduser(str(path)))
    if p.suffix.lower() == ".app" or (p / "Contents" / "MacOS").is_dir():
        p = p / "Contents" / "MacOS" / "MetashapePro"
    elif p.is_dir():
        p = next((p / n for n in ("metashape.exe", "metashape.sh", "metashape") if (p / n).is_file()), p)
    return p if p.is_file() else None


def standard_locations(platform: str | None = None, home: str | None = None) -> list[str]:
    """Where the installers of Metashape Professional put it on ``platform`` (``sys.platform`` by default)."""
    platform = platform or sys.platform
    home = home or os.path.expanduser("~")
    if platform == "darwin":
        apps = ["/Applications/MetashapePro.app", os.path.join(home, "Applications", "MetashapePro.app")]
        apps += sorted(glob.glob("/Applications/*/MetashapePro.app"))
        return [os.path.join(a, "Contents", "MacOS", "MetashapePro") for a in apps]
    if platform.startswith("win"):
        roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
        roots = [r for r in dict.fromkeys(roots) if r] or [r"C:\Program Files"]
        return [os.path.join(r, "Agisoft", "Metashape Pro", "metashape.exe") for r in roots]
    places = [os.path.join(d, "metashape-pro", "metashape.sh")
              for d in ("/opt", "/usr/local", home, os.path.join(home, "Applications"), os.path.join(home, "opt"))]
    found = shutil.which("metashape.sh")
    if found and "pro" in found.lower():  # the Standard edition installs as metashape/, the Professional metashape-pro/
        places.append(found)
    return places


def find_metashape_pro(setting: str | os.PathLike | None = None, platform: str | None = None,
                       home: str | None = None) -> Path | None:
    """The executable of Metashape Professional: ``setting`` (a path chosen by the user), else ``$PPG_METASHAPE``,
    else the first of :func:`standard_locations` that exists; None when there is none."""
    for given in (setting, os.environ.get(ENV)):
        if given:
            exe = _executable(given)
            if exe is not None:
                return exe
            log.warning("Metashape Professional not found at %s", given)
    for path in standard_locations(platform, home):
        exe = _executable(path)
        if exe is not None:
            return exe
    return None


# what this program's environment sets for itself and Metashape must not inherit: Qt's platform (offscreen in tests and
# headless runs: Metashape's Qt has only its own platform plugin and aborts), Python's paths (Metashape has its own
# Python), the libraries and data of this program (a frozen application, PROJ and GDAL of rasterio)
_NOT_INHERITED = ("QT_QPA_PLATFORM", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QML2_IMPORT_PATH",
                  "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONEXECUTABLE", "PROJ_DATA", "PROJ_LIB",
                  "GDAL_DATA", "DYLD_LIBRARY_PATH", "DYLD_FALLBACK_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH")


def metashape_env(environ=None) -> dict[str, str]:
    """The environment for Metashape: this one without what only this program needs (:data:`_NOT_INHERITED`); a
    frozen application's ``LD_LIBRARY_PATH`` back to what it was before PyInstaller set it."""
    env = dict(os.environ if environ is None else environ)
    for k in _NOT_INHERITED:
        env.pop(k, None)
    if "LD_LIBRARY_PATH_ORIG" in env:
        env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
    elif getattr(sys, "frozen", False):
        env.pop("LD_LIBRARY_PATH", None)
    return env


def metashape_command(exe, folder, optimize: bool = False, save: str | None = None,
                      free_calibration: bool = False, products: bool = True) -> list[str]:
    """The command that runs the script of ``folder`` in Metashape Professional ``exe``."""
    folder = Path(folder)
    cmd = [str(exe), "-r", str(folder / SCRIPT), "--folder", str(folder)]
    if save:
        cmd += ["--save", str(save)]
    if optimize:
        cmd.append("--optimize")
    if free_calibration:
        cmd.append("--free-calibration")
    if not products:
        cmd.append("--no-products")
    return cmd


def _last_step(path: Path) -> str | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    steps = [m.group(1) for m in map(_STEP.match, text.splitlines()) if m]
    return steps[-1] if steps else None


def _tail(path: Path, lines: int = 15) -> str:
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-lines:])
    except OSError:
        return ""


def run_in_metashape(folder, exe=None, open_after: bool = False, optimize: bool = False, save: str | None = None,
                     free_calibration: bool = False, products: bool = True, progress=None,
                     timeout: float | None = None) -> dict:
    """Run ``import_to_metashape.py`` of the export ``folder`` in Metashape Professional (``exe``, else
    :func:`find_metashape_pro`) and wait for it; the cancellation of ``progress`` stops Metashape. Returns the
    result the script wrote (``ok``, ``psx``, ``counts``, ``steps``, ``warnings``, ``products``, ``metashape``)
    with ``returncode``; ``open_after``: then open the project in Metashape (not waited for). Raises RuntimeError
    when Metashape is not found or the script failed (its message and the end of Metashape's output)."""
    from ..core.progress import Cancelled, as_progress

    progress = as_progress(progress)
    folder = Path(folder).resolve()
    if not (folder / SCRIPT).is_file():
        raise FileNotFoundError(f"{SCRIPT} not in {folder}: export the folder for Metashape again")
    exe = Path(exe) if exe else find_metashape_pro()
    if exe is None or not Path(exe).is_file():
        raise RuntimeError("Metashape Professional not found (set PPG_METASHAPE to its program)")
    result_path = folder / RESULT
    try:
        result_path.unlink()  # the result of an earlier run: only the one of this run counts
    except FileNotFoundError:
        pass
    cmd = metashape_command(exe, folder, optimize=optimize, save=save, free_calibration=free_calibration,
                            products=products)
    progress(0.02, "Metashape Professional: avvio")
    out_dir = Path(tempfile.mkdtemp(prefix="ppg-metashape-"))
    out_path = out_dir / "output.txt"
    start = time.monotonic()
    try:
        with open(out_path, "w", encoding="utf-8", errors="replace") as out:
            proc = subprocess.Popen(cmd, cwd=str(folder), stdout=out, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, close_fds=False, env=metashape_env())
            shown = None
            try:
                while proc.poll() is None:
                    if timeout is not None and time.monotonic() - start > timeout:
                        raise TimeoutError(f"Metashape did not finish in {timeout:.0f} s")
                    step = _last_step(out_path)
                    if step and step != shown:
                        shown = step
                        progress.message(f"Metashape: {step}")
                    else:
                        progress.check()
                    time.sleep(0.25)
            except (Cancelled, TimeoutError):
                _stop(proc)
                raise
        code = proc.returncode
        output = _tail(out_path)
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError(f"Metashape ended (code {code}) without {RESULT}"
                           + (f":\n{output}" if output else "")) from None
    result["returncode"] = code
    if not result.get("ok") or code != 0:
        raise RuntimeError(f"Metashape: {result.get('error') or f'code {code}'}"
                           + (f"\n{output}" if output and not result.get("error") else ""))
    progress(1.0, "Progetto Metashape salvato")
    if open_after and result.get("psx"):
        open_in_metashape(exe, result["psx"])
    return result


def _stop(proc: subprocess.Popen) -> None:
    """Stop a Metashape this module started."""
    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def open_in_metashape(exe, psx) -> None:
    """Open the project ``psx`` in Metashape (not waited for)."""
    exe = Path(exe)
    app = next((p for p in exe.parents if p.suffix == ".app"), None)
    if sys.platform == "darwin" and app is not None:
        subprocess.Popen(["open", "-a", str(app), str(psx)], close_fds=False, env=metashape_env())
    else:
        subprocess.Popen([str(exe), str(psx)], close_fds=False, stdin=subprocess.DEVNULL, env=metashape_env(),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         **({"start_new_session": True} if os.name != "nt" else {}))


__all__ = ["find_metashape_pro", "standard_locations", "metashape_command", "metashape_env", "run_in_metashape", "open_in_metashape"]
