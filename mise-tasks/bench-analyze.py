#!/usr/bin/env python
#MISE description="Bench readings analyzer: statistics are recomputed from the jsonl, never from the runner (full usage: mise run bench-analyze -- --help)"
#USAGE arg "[args]" var=#true help="arguments for benchmarks/analyze.py; full usage: mise run bench-analyze -- --help"
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ANALYZER = os.path.join(ROOT, "benchmarks", "analyze.py")


def main(argv):
    if not os.path.isfile(ANALYZER):
        print("[USAGE] benchmarks/analyze.py is not in this tree", file=sys.stderr)
        return 2
    try:
        return subprocess.run([sys.executable, ANALYZER] + list(argv), cwd=ROOT).returncode
    except OSError as exc:
        print("[USAGE] cannot start the analyzer (%s)" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
