#!/usr/bin/env python3
"""selftest.py：saba-harness 的**牙齿**自测（plan §12 的三条）。

    python selftest.py [--repo <mikumikudream root>] [--python <interpreter>]

用真值现场 .dsh/ground/hutao/hutao.pmx + .dsh/ground/tok.vmd（0..518 = 250 骨 x 519 帧
= 129750 样本）做三条：

  1. 同一份自比              -> over_tolerance == 0  且 rc == 0（正控：它不会永远在报错）；
  2. --shift 1（错位一帧）    -> 大量超差、rc != 0（反证：它真的会失败）；
  3. 换成另一份动作（tok-baked-hutao.vmd）-> 大量超差、rc != 0（第二条反证）。

比较器的"另一份动作"这一条按 plan §12 的口径是**两份 saba dump 互比**
（实测 125213/129750 与旧基线逐位相同），所以这里也这么比。
"""
import argparse
import json
import os
import subprocess
import sys

HARNESS = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REPO = os.path.abspath(os.path.join(HARNESS, "..", "..", ".."))
DEFAULT_PYTHON = r"C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe"
OLD_BASELINES = {"self": 0, "shift1": 122809, "other_motion": 125213}


def run(argv, cwd=None):
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--python", default=os.environ.get("MMDM_PYTHON", DEFAULT_PYTHON))
    ap.add_argument("--tol", type=float, default=1e-3)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=518)
    ap.add_argument("--runs", type=int, default=1, help="每条自测跑几遍（默认 1）")
    args = ap.parse_args(argv)

    repo = os.path.abspath(args.repo)
    ground = os.path.join(repo, ".dsh", "ground")
    hutao = os.path.join(ground, "hutao", "hutao.pmx")
    tok = os.path.join(ground, "tok.vmd")
    baked = os.path.join(ground, "tok-baked-hutao.vmd")
    build = os.path.join(HARNESS, "build")
    os.makedirs(build, exist_ok=True)

    saba_dump = os.path.join(HARNESS, "saba_dump.exe")
    compare = os.path.join(HARNESS, "compare_bone_dumps.py")
    mmdm = os.path.join(repo, "build", "mmdm.exe")
    for path in (hutao, tok, baked, saba_dump, compare, mmdm):
        if not os.path.exists(path):
            sys.stderr.write("[FAIL] missing input: %s\n" % path)
            return 2

    dumps = {
        "mmdm_tok": os.path.join(build, "selftest_mmdm_tok.jsonl"),
        "saba_tok": os.path.join(build, "selftest_saba_tok.jsonl"),
        "saba_baked": os.path.join(build, "selftest_saba_baked.jsonl"),
    }
    jobs = [
        (dumps["mmdm_tok"], [mmdm, "dump_bones", "--model", hutao, "--motion", tok,
                             "--start", str(args.start), "--end", str(args.end),
                             "--output", dumps["mmdm_tok"], "--format", "json"]),
        (dumps["saba_tok"], [saba_dump, "--pmx", hutao, "--vmd", tok,
                             "--start", str(args.start), "--end", str(args.end), "--out", dumps["saba_tok"]]),
        (dumps["saba_baked"], [saba_dump, "--pmx", hutao, "--vmd", baked,
                               "--start", str(args.start), "--end", str(args.end), "--out", dumps["saba_baked"]]),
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
        ("self", dumps["saba_tok"], dumps["saba_tok"], [], "OVER==0 && rc==0"),
        ("shift1", dumps["saba_tok"], dumps["saba_tok"],
         ["--shift", "1"], "OVER>0 && rc!=0"),
        ("other_motion", dumps["saba_tok"], dumps["saba_baked"], [], "OVER>0 && rc!=0"),
    ]

    failures = 0
    print("")
    print("old baselines (plan §12): self=%d  shift1=%d  other_motion=%d"
          % (OLD_BASELINES["self"], OLD_BASELINES["shift1"], OLD_BASELINES["other_motion"]))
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
            old = OLD_BASELINES[name]
            print("[measured] over=%d paired=%d missing=%d | old baseline over=%d | delta=%+d"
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
