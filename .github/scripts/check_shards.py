"""Check that the shards of the test suite (``pytest --shard I/N``, tests/sharding.py) and their two parts (``--part
parallel`` and ``--part serial``, the tests that hold the clock to a limit) cover it: every test collected by the
whole suite is collected by exactly one shard and part, and none collects a test the whole suite does not.

    python .github/scripts/check_shards.py 4 [pytest arguments...]

The 2N + 1 collections run at once, each in its own process. Exit status 0 when the shards add up to the suite.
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
    # 5: nothing collected, which a part of a shard may be (the serial part with no test that reads the clock)
    if not (run.returncode == 0 and ids) and not (run.returncode == 5 and not ids and "--part" in extra):
        sys.stderr.write(run.stdout[-3000:] + run.stderr[-3000:])
        raise SystemExit(f"collection failed ({' '.join(extra) or 'whole suite'}): exit status {run.returncode}")
    return ids


def main(argv: list[str]) -> int:
    n = int(argv[0])
    extra = argv[1:]
    labels = [f"{i}/{n} {part}" for i in range(1, n + 1) for part in ("parallel", "serial")]
    runs = [extra] + [[*extra, "--shard", label.split()[0], "--part", label.split()[1]] for label in labels]
    with ThreadPoolExecutor(len(runs)) as pool:
        whole, *shards = pool.map(collect, runs)
    counts = Counter(test for shard in shards for test in shard)
    twice = sorted(t for t, c in counts.items() if c > 1)
    missing = sorted(set(whole) - set(counts))
    extra_tests = sorted(set(counts) - set(whole))
    print(f"whole suite: {len(whole)} tests; shards: " + ", ".join(f"{a} {len(s)}" for a, s in zip(labels, shards))
          + f" (sum {sum(len(s) for s in shards)})")
    for label, tests in (("in more than one shard", twice), ("in no shard", missing), ("only in a shard", extra_tests)):
        if tests:
            print(f"{len(tests)} tests {label}:", *tests[:20], sep="\n  ")
    if len(whole) != len(set(whole)) or twice or missing or extra_tests:
        return 1
    print("every test is in exactly one shard and part")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
