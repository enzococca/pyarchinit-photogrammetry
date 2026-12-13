"""Make tests/durations.json (the seconds of every test file, which the shards of the CI are balanced on) from the
files the jobs of the "tests" workflow leave as artifacts:

    gh run download <run id> --pattern 'durations-*' --dir /some/folder
    python .github/scripts/merge_durations.py /some/folder > tests/durations.json

A file gets the mean of its seconds over the jobs that ran it (one shard of each system and version of Python), each
job's seconds being the sum of its parts (the parallel one and the serial one).
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path


def main(argv: list[str]) -> int:
    root = Path(argv[0])
    found = sorted(root.rglob("*.json"))
    if not found:
        raise SystemExit(f"no seconds of test files under {root}")
    jobs: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for path in found:  # one folder per artifact, that is per job
        job = path.relative_to(root).parts[0] if len(path.relative_to(root).parts) > 1 else path.stem
        for name, value in json.loads(path.read_text(encoding="utf-8"))["files"].items():
            jobs[job][name] += float(value)
    seconds: dict[str, list[float]] = defaultdict(list)
    for files in jobs.values():
        for name, value in files.items():
            seconds[name].append(value)
    files = {name: round(sum(v) / len(v), 1) for name, v in sorted(seconds.items())}
    note = ("seconds of each test file, the mean of the jobs of the CI (.github/scripts/merge_durations.py): "
            "tests/sharding.py balances the shards on them")
    sys.stdout.write(json.dumps({"note": note, "files": files}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
