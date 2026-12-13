"""Make tests/durations.json (the seconds of every test file, which the shards of the CI are balanced on) from the
files the jobs of the "tests" workflow leave as artifacts:

    gh run download <run id> --pattern 'durations-*' --dir /some/folder
    python .github/scripts/merge_durations.py /some/folder > tests/durations.json

A file gets the mean of its seconds over the systems and versions of Python that ran it (each in one shard).
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path


def main(argv: list[str]) -> int:
    seconds: dict[str, list[float]] = defaultdict(list)
    found = sorted(Path(argv[0]).rglob("durations.json"))
    if not found:
        raise SystemExit(f"no durations.json under {argv[0]}")
    for path in found:
        for name, value in json.loads(path.read_text(encoding="utf-8"))["files"].items():
            seconds[name].append(float(value))
    files = {name: round(sum(v) / len(v), 1) for name, v in sorted(seconds.items())}
    note = ("seconds of each test file, the mean of the jobs of the CI (.github/scripts/merge_durations.py): "
            "tests/sharding.py balances the shards on them")
    sys.stdout.write(json.dumps({"note": note, "files": files}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
