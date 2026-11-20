#!/usr/bin/env python
#MISE description="Timing readings: build the dev variant unless told not to, then run exactly one item (full usage: mise run bench -- --help)"
#USAGE arg "[args]" var=#true help="the item name and its parameters; full usage: mise run bench -- --help"
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUNNER = os.path.join(ROOT, "benchmarks", "run.py")
EXIT_OK = 0
EXIT_USAGE = 2
HELP_FLAGS = ("-h", "--help", "/?")
BARE_FLAGS = ("--no-build", "--list")
VALUE_FLAGS = ("--mmdm", "--mmdm-gui", "--cpu", "--cpu-gui", "--label", "--results")
BUILD_ARG_PREFIXES = ("-D", "--D", "/D")


def fail(message):
    print("[USAGE] " + message, file=sys.stderr)


def info(message):
    print("[INFO] " + message, flush=True)


def _scan(argv):
    """See which runner flags are present and whether an item name is present, without owning the
    item parameters (the runner owns those)."""
    flags = set()
    has_name = False
    index = 0
    while index < len(argv):
        token = argv[index]
        lowered = token.lower()
        if lowered in HELP_FLAGS:
            flags.add("help")
            index += 1
            continue
        if lowered in BARE_FLAGS:
            flags.add(lowered)
            index += 1
            continue
        matched = None
        for flag in VALUE_FLAGS:
            if lowered == flag or lowered.startswith(flag + "="):
                matched = flag
                break
        if matched is not None:
            flags.add(matched)
            index += 1 if "=" in token else 2
            continue
        if token.startswith("-"):
            index += 1 if "=" in token else 2
            continue
        has_name = True
        index += 1
    return flags, has_name


def _build_argument(argv):
    for token in argv:
        if token.startswith(BUILD_ARG_PREFIXES):
            return token
    return None


def _run(argv):
    try:
        code = subprocess.run([sys.executable, RUNNER] + list(argv), cwd=ROOT).returncode
    except OSError as exc:
        fail("cannot start the bench runner (%s)" % exc)
        return EXIT_USAGE
    if code in (EXIT_OK, EXIT_USAGE):
        return code
    fail("the bench runner exited %d outside its own contract (0 or 2); no reading is usable"
         % code)
    return EXIT_USAGE


def main(argv):
    bad = _build_argument(argv)
    if bad is not None:
        fail("%s is a build argument: this task decides whether to build, it never takes"
             " configure arguments" % bad)
        return EXIT_USAGE
    flags, has_name = _scan(argv)
    if "help" in flags or "--list" in flags:
        return _run(argv)
    if "--no-build" in flags:
        info("--no-build: no configure, no build; the readings measure the exe already on disk")
        return _run(argv)
    if "--mmdm" in flags or "--mmdm-gui" in flags:
        given = "--mmdm" if "--mmdm" in flags else "--mmdm-gui"
        info("%s: you gave your own exe, so this run builds nothing (--no-build implied)" % given)
        return _run(argv)
    if not has_name:
        return _run(argv)
    info("mise run build (dev -> %s)" % os.path.join(ROOT, "build"))
    try:
        code = subprocess.run(["mise", "run", "build"], cwd=ROOT).returncode
    except OSError as exc:
        fail("cannot start the build (%s)" % exc)
        return EXIT_USAGE
    if code != 0:
        fail("mise run build: build failed (rc=%d), the bench run was not started" % code)
        return EXIT_USAGE
    return _run(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
