import argparse
import json
import os
import subprocess
import sys

HARNESS = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REPO = os.path.abspath(os.path.join(HARNESS, "..", "..", ".."))

PYTHON_ROOT_ENV = "MMDM_PYTHON_ROOT"
PY_EXE = "python.exe"


class PythonRootMissing(Exception):
    pass


def python_from_env():
    root = os.environ.get(PYTHON_ROOT_ENV)
    if not root:
        raise PythonRootMissing(
            "%s is not set: pass --python <exe>, or set %s=<prefix> ('mise env' prints the resolved value)"
            % (PYTHON_ROOT_ENV, PYTHON_ROOT_ENV))
    exe = os.path.join(root, PY_EXE)
    if not os.path.isfile(exe):
        raise PythonRootMissing(
            "%s=%s has no %s (looked for %s)" % (PYTHON_ROOT_ENV, root, PY_EXE, exe))
    return exe

MODEL = ("assets", "fixtures", "content-rich.pmx")
MOTION = ("assets", "fixtures", "content-rich.vmd")
OTHER_MOTION = ("assets", "fixtures", "shrinkable-tail.vmd")
FIRST_FRAME = 0
LAST_FRAME = 620
OUR_BASELINES = {"self": 0, "shift1": 5393, "other_motion": 9936}


def run(argv, cwd=None):
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--python", default=None,
                    help="the interpreter that runs compare_bone_dumps.py")
    ap.add_argument("--tol", type=float, default=1e-3)
    ap.add_argument("--start", type=int, default=FIRST_FRAME)
    ap.add_argument("--end", type=int, default=LAST_FRAME)
    ap.add_argument("--runs", type=int, default=1, help="how many times to run each self-test (default 1)")
    args = ap.parse_args(argv)

    if args.python is None:
        try:
            args.python = python_from_env()
        except PythonRootMissing as exc:
            ap.error(str(exc))

    repo = os.path.abspath(args.repo)
    model = os.path.join(repo, *MODEL)
    motion = os.path.join(repo, *MOTION)
    other = os.path.join(repo, *OTHER_MOTION)
    build = os.path.join(HARNESS, "build")
    os.makedirs(build, exist_ok=True)

    saba_dump = os.path.join(HARNESS, "saba_dump.exe")
    compare = os.path.join(HARNESS, "compare_bone_dumps.py")
    mmdm = os.path.join(repo, "build", "mmdm.exe")
    for path in (model, motion, other, saba_dump, compare, mmdm):
        if not os.path.exists(path):
            sys.stderr.write("[FAIL] missing input: %s\n" % path)
            return 2

    dumps = {
        "mmdm": os.path.join(build, "selftest_mmdm.jsonl"),
        "saba": os.path.join(build, "selftest_saba.jsonl"),
        "saba_other": os.path.join(build, "selftest_saba_other.jsonl"),
    }
    jobs = [
        (dumps["mmdm"], [mmdm, "dump_bones", "--model", model, "--motion", motion,
                         "--start", str(args.start), "--end", str(args.end),
                         "--output", dumps["mmdm"], "--format", "json"]),
        (dumps["saba"], [saba_dump, "--pmx", model, "--vmd", motion,
                         "--start", str(args.start), "--end", str(args.end), "--out", dumps["saba"]]),
        (dumps["saba_other"], [saba_dump, "--pmx", model, "--vmd", other,
                               "--start", str(args.start), "--end", str(args.end), "--out", dumps["saba_other"]]),
    ]
    for path, cmd in jobs:
        if os.path.exists(path) and os.path.getsize(path) > 0:
            print("[INFO] reuse %s (%d lines)" % (os.path.basename(path), sum(1 for _ in open(path, encoding="utf-8"))))
            continue
        print("[INFO] produce %s" % os.path.basename(path))
        rc, out = run(cmd, cwd=repo)
        print(out.strip())
        if rc != 0:
            sys.stderr.write("[FAIL] dump failed rc=%d: %s\n" % (rc, " ".join(cmd)))
            return 2

    checks = [
        ("self", dumps["saba"], dumps["saba"], [], "OVER==0 && rc==0"),
        ("shift1", dumps["saba"], dumps["saba"],
         ["--shift", "1"], "OVER>0 && rc!=0"),
        ("other_motion", dumps["saba"], dumps["saba_other"], [], "OVER>0 && rc!=0"),
    ]

    failures = 0
    print("")
    print("our baselines (this repo's own fixtures, %s %d..%d): self=%d  shift1=%d  other_motion=%d"
          % (MODEL[-1], args.start, args.end, OUR_BASELINES["self"], OUR_BASELINES["shift1"],
             OUR_BASELINES["other_motion"]))
    for name, ours, theirs, extra, expectation in checks:
        for _ in range(max(1, args.runs)):
            report_path = os.path.join(build, "selftest_%s.json" % name)
            cmd = [args.python, compare, ours, theirs, "--tol", repr(args.tol),
                   "--json", report_path, "--key", "idx"] + extra
            print("")
            print("$ %s" % " ".join(cmd))
            rc, out = run(cmd, cwd=repo)
            print(out.strip())
            print("[rc=%d] expected: %s" % (rc, expectation))
            try:
                with open(report_path, encoding="utf-8") as handle:
                    report = json.load(handle)
            except (OSError, ValueError) as exc:
                failures += 1
                print("[FAIL] selftest %s wrote no readable report: %s" % (name, exc))
                continue
            measured = report["over_tolerance"]
            old = OUR_BASELINES[name]
            print("[measured] over=%d paired=%d missing=%d | our baseline over=%d | delta=%+d"
                  % (measured, report["paired_samples"], report["missing_samples"], old, measured - old))
            if name == "self":
                ok = rc == 0 and measured == 0
            else:
                ok = rc != 0 and measured > 0
            if not ok:
                failures += 1
                print("[FAIL] selftest %s did not behave as required (%s): rc=%d over=%d"
                      % (name, expectation, rc, measured))
    print("")
    print("[%s] selftest: %d/%d checks behaved as required" %
          ("OK" if failures == 0 else "FAIL", len(checks) - failures, len(checks)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
