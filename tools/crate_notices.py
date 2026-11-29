"""The copyright notices and licence texts of the Rust crates built into the native core.

Writes ``native/THIRD-PARTY-NOTICES``, which goes with the wheels of the core (``license-files`` of
``native/pyproject.toml``) and with the applications (``licenses/third-party/pyarchinit-photogrammetry-core-*``):
the MIT, BSD and ISC licences of many of the crates ask for their notices to go with every copy.

The crates are those ``cargo metadata`` resolves from ``Cargo.lock`` as normal dependencies of ``ppg_core``, on
every platform (a superset of what each wheel links: the Windows crates are listed in the macOS notices too); the
texts are the licence files each crate publishes (``LICENSE*``, ``COPYING*``, ``NOTICE*``, ...), each text once
with the crates that carry it. The file names the SHA-256 of ``Cargo.lock`` it was made from: a test compares it.

    python tools/crate_notices.py           # (re)write native/THIRD-PARTY-NOTICES
    python tools/crate_notices.py --check   # exit status 1 when the file is not what Cargo.lock gives
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "native"
OUTPUT = NATIVE / "THIRD-PARTY-NOTICES"
ROOT_CRATE = "ppg_core"
LICENCE_FILE = re.compile(r"^(LICEN[CS]E|COPYING|NOTICE|COPYRIGHT|UNLICENSE|AUTHORS)", re.IGNORECASE)
HASH_LINE = "Made from Cargo.lock with SHA-256 "


def lock_hash(lock: Path = NATIVE / "Cargo.lock") -> str:
    """The SHA-256 of ``Cargo.lock`` with its line ends as in the repository (a Windows checkout writes CRLF)."""
    return hashlib.sha256(lock.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def stated_hash(text: str) -> str | None:
    """The hash of ``Cargo.lock`` a notices file says it was made from."""
    for line in text.splitlines():
        if line.startswith(HASH_LINE):
            return line[len(HASH_LINE):].strip()
    return None


def _cargo() -> str:
    found = shutil.which("cargo") or str(Path.home() / ".cargo" / "bin" / "cargo")
    if not os.path.exists(found) and not shutil.which(found):
        raise SystemExit("cargo is needed (https://rustup.rs)")
    return found


def crate_metadata(offline: bool = False) -> dict:
    cmd = [_cargo(), "metadata", "--format-version", "1", "--locked", "--manifest-path", str(NATIVE / "Cargo.toml")]
    if offline:
        cmd.append("--offline")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise SystemExit(f"cargo metadata: {r.stderr.strip()}")
    return json.loads(r.stdout)


def shipped_packages(meta: dict) -> list[dict]:
    """The third-party packages reached from :data:`ROOT_CRATE` through normal dependencies (never dev or build
    ones), sorted by name and version."""
    packages = {p["id"]: p for p in meta["packages"]}
    nodes = {n["id"]: n for n in meta["resolve"]["nodes"]}
    members = set(meta["workspace_members"])
    start = next(i for i in members if packages[i]["name"] == ROOT_CRATE)
    seen, todo = {start}, [start]
    while todo:
        for dep in nodes[todo.pop()]["deps"]:
            if any(k.get("kind") is None for k in dep["dep_kinds"]) and dep["pkg"] not in seen:
                seen.add(dep["pkg"])
                todo.append(dep["pkg"])
    out = [packages[i] for i in seen if i not in members]
    return sorted(out, key=lambda p: (p["name"], _version_key(p["version"])))


def _version_key(version: str) -> tuple:
    """Numbers in order (0.9.2 before 0.9.10), words after numbers: never a number compared with a word."""
    return tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"[.+-]", version))


def licence_texts(package: dict) -> list[tuple[str, str]]:
    """The licence files of a package, as (name, text), sorted by name."""
    folder = Path(package["manifest_path"]).parent
    files = {f for f in folder.iterdir() if f.is_file() and LICENCE_FILE.match(f.name)} if folder.is_dir() else set()
    if package.get("license_file"):
        named = folder / package["license_file"]
        if named.is_file():
            files.add(named)
    out = []
    for f in sorted(files, key=lambda f: f.name.lower()):
        text = f.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        text = "\n".join(line.rstrip() for line in text.strip("\n").split("\n"))
        if text.strip():
            out.append((f.relative_to(folder).as_posix(), text))
    return out


def render(meta: dict, digest: str) -> str:
    packages = shipped_packages(meta)
    texts: dict[str, list[str]] = {}  # text -> "crate version (file)" of the crates that carry it
    bare = []
    for p in packages:
        found = licence_texts(p)
        if not found:
            bare.append(p)
        for name, text in found:
            texts.setdefault(text, []).append(f"{p['name']} {p['version']} ({name})")
    lines = ["Third-party Rust crates in pyarchinit-photogrammetry-core (ppg_core)",
             "",
             "The native core is built with the Rust crates below (every platform: each wheel links a part of them).",
             "Each is listed with its version, the licence its Cargo.toml states and its source; then come the",
             "licence files the crates publish, each text once with the crates that carry it. The licence of the",
             "core itself is in NOTICE.",
             "",
             "Generated by tools/crate_notices.py from native/Cargo.lock: do not edit by hand.",
             HASH_LINE + digest,
             "",
             "=" * 100,
             "Crates",
             "=" * 100,
             ""]
    for p in packages:
        source = p.get("repository") or (p.get("source") or "").split("+", 1)[-1]
        lines.append(f"{p['name']} {p['version']}: {p.get('license') or 'see its licence file'}"
                     + (f" ({source})" if source else ""))
    if bare:
        lines += ["", "Crates that publish no licence file (their licence is the one their Cargo.toml states):",
                  ", ".join(f"{p['name']} {p['version']}" for p in bare)]
    for i, (text, users) in enumerate(sorted(texts.items(), key=lambda t: t[1][0].lower()), 1):
        lines += ["", "", "=" * 100, f"Licence text {i}, carried by:"]
        lines += [f"  {u}" for u in users]
        lines += ["=" * 100, "", text]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="only compare with native/THIRD-PARTY-NOTICES")
    parser.add_argument("--offline", action="store_true", help="cargo metadata --offline (crates already fetched)")
    args = parser.parse_args(argv)
    text = render(crate_metadata(args.offline), lock_hash())
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8").replace("\r\n", "\n") if OUTPUT.is_file() else ""
        if current != text:
            print(f"{OUTPUT.relative_to(ROOT)} is out of date: run python tools/crate_notices.py", file=sys.stderr)
            return 1
        print(f"{OUTPUT.relative_to(ROOT)} is up to date")
        return 0
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"{OUTPUT.relative_to(ROOT)}: {len(text.encode())} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
