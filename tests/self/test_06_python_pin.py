#!/usr/bin/env python3
import fnmatch
import os
import re
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.runtime import verify_python_pin as pin  # noqa: E402

import product_exe                                  # noqa: E402
import tmp_root

MMDM = product_exe.cli()
TMP = tmp_root.tmp_dir("python-pin")
PIN_AS_A_LITERAL = re.compile(r"(?<![\d.])" + re.escape(pin.PIN_SERIES) + r"(?![\d.])")

PYTHON_ROOT_ENV = "MMDM_PYTHON_ROOT"
MACHINE_PYTHON_PATH = re.compile(rb"Programs[\\/]Python[\\/]Python3\d\d")
HARDCODE_EXCEPTIONS = ("third_party/nanoem/README.md",)
SRC_PREFIX = "src"


def in_excluded_dir(rel):
    head, _, rest = rel.partition("/")
    return bool(rest) and head.startswith(".")


def tracked_files():
    try:
        proc = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    except OSError as exc:
        raise AssertionError("git ls-files could not run (%s); this criterion cannot prove anything blind" % exc)
    if proc.returncode != 0:
        raise AssertionError("git ls-files failed (rc=%d): %s" % (proc.returncode, proc.stderr))
    return [chunk.decode("utf-8", "surrogateescape") for chunk in proc.stdout.split(b"\0") if chunk]


def machine_python_path_hits():
    hits = []
    read_count = 0
    skipped = []
    files = tracked_files()
    for rel in files:
        if in_excluded_dir(rel) or rel.startswith(SRC_PREFIX + "/") or any(
                fnmatch.fnmatch(rel, pat) for pat in HARDCODE_EXCEPTIONS):
            skipped.append(rel)
            continue
        with open(os.path.join(ROOT, rel), "rb") as handle:
            blob = handle.read()
        read_count += 1
        for match in MACHINE_PYTHON_PATH.finditer(blob):
            line = blob.count(b"\n", 0, match.start()) + 1
            hits.append((rel, line, blob.splitlines()[line - 1].decode("utf-8", "replace").strip()))
    return len(files), read_count, skipped, hits


def format_hits(hits):
    return "\n".join("  %s:%d: %s" % (rel, line, text) for rel, line, text in hits)


def run(argv, **kwargs):
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", **kwargs)


class NoMachinePythonPathTest(unittest.TestCase):

    def test_no_tracked_file_hardcodes_someones_python_install(self):
        tracked, read, skipped, hits = machine_python_path_hits()
        self.assertEqual(read + len(skipped), tracked,
                         "%d tracked files, but %d read + %d skipped -- a file falls through without"
                         " being scanned or named" % (tracked, read, len(skipped)))
        self.assertEqual(
            hits, [],
            "the repo's python has one source (%s, declared once in the [env] of mise.toml, and resolved from"
            " mise's [tools] python). A hardcoded install of whoever committed a line is dead on every other"
            " machine -- or, worse, silently *working* on one of them. Read the prefix from %s instead of"
            " writing it down. Named exceptions: %s.\n%s"
            % (PYTHON_ROOT_ENV, PYTHON_ROOT_ENV, ", ".join(HARDCODE_EXCEPTIONS), format_hits(hits)))

class BakedPythonHomeTest(unittest.TestCase):
    def test_the_embedded_interpreter_is_of_the_pinned_series(self):
        os.makedirs(TMP, exist_ok=True)
        script = os.path.join(TMP, "report_version.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import sys\n"
                         "print('EMBEDDED_VERSION', '%d.%d.%d' % sys.version_info[:3])\n"
                         "print('EMBEDDED_PREFIX', sys.prefix)\n")
        proc = run([MMDM, "python", script])
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("EMBEDDED_PREFIX", blob)
        found = re.search(r"EMBEDDED_VERSION (\d+\.\d+(?:\.\d+)?)", blob)
        self.assertIsNotNone(found, "mmdm did not report the baked-in CPython version:\n" + blob)
        self.assertEqual(pin.series_of(found.group(1)), pin.PIN_SERIES,
                         "the CPython baked into mmdm is %s (series %s) while the pin series is %s:\n%s"
                         % (found.group(1), pin.series_of(found.group(1)), pin.PIN_SERIES, blob))


if __name__ == "__main__":
    unittest.main(verbosity=2)
