"""Check that the shards of the test suite (``pytest --shard I/N``, tests/sharding.py) cover it: every test collected
by the whole suite is collected by exactly one shard, and no shard collects a test the whole suite does not.

    python .github/scripts/check_shards.py 4 [pytest arguments...]

The N + 1 collections run at once, each in its own process. Exit status 0 when the shards add up to the suite.
"""
from __future__ import annotations

import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor


def collect(extra: list[str]) -> list[str]:
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *extra]
    run = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ids = [line.strip() for line in run.stdout.splitlines() if "::" in line and not line.startswith(" ")]
    if run.returncode != 0 or not ids:
        sys.stderr.write(run.stdout[-3000:] + run.stderr[-3000:])
        raise SystemExit(f"collection failed ({' '.join(extra) or 'whole suite'}): exit status {run.returncode}")
    return ids


def main(argv: list[str]) -> int:
    n = int(argv[0])
    extra = argv[1:]
    runs = [extra] + [[*extra, "--shard", f"{i}/{n}"] for i in range(1, n + 1)]
    with ThreadPoolExecutor(len(runs)) as pool:
        whole, *shards = pool.map(collect, runs)
    counts = Counter(test for shard in shards for test in shard)
    twice = sorted(t for t, c in counts.items() if c > 1)
    missing = sorted(set(whole) - set(counts))
    extra_tests = sorted(set(counts) - set(whole))
    print(f"whole suite: {len(whole)} tests; shards: " + ", ".join(f"{i}/{n} {len(s)}" for i, s in enumerate(shards, 1))
          + f" (sum {sum(len(s) for s in shards)})")
    for label, tests in (("in more than one shard", twice), ("in no shard", missing), ("only in a shard", extra_tests)):
        if tests:
            print(f"{len(tests)} tests {label}:", *tests[:20], sep="\n  ")
    if len(whole) != len(set(whole)) or twice or missing or extra_tests:
        return 1
    print("every test is in exactly one shard")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
