#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把库内样机上的对账逐条重测：我们这一侧走会话那条路（无窗口宿主上的 set_frame + dump_bones），
另一侧是 saba 的 dump，两边由 compare_bone_dumps.py 按容差比。

手工工具，不进任何一档：它要 .dsh/vendor/saba-harness 里那两个产物（mise run saba_harness_build）。
"""
import argparse
import json
import os
import struct
import subprocess
import sys

HARNESS = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REPO = os.path.abspath(os.path.join(HARNESS, "..", "..", ".."))

ALIGNED_TOL = 1e-4
ORACLE_TOL = 1e-3
DUAL_READ_CURVE = (30, 50, 100, 80)
VMD_BONE_KEY_SIZE = 111
SABA_DUMP = "saba_dump.exe"
SABA_COMPARE = "compare_bone_dumps.py"


def fmt(report):
    return ("paired=%d over=%d max_abs=%.6g max_rel=%.6g at=%s" %
            (report["paired_samples"], report["over_tolerance"], report["max_abs_err"],
             report["max_rel_err"], json.dumps(report["max_abs_err_at"], ensure_ascii=False)))


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def dual_read_block(curve=DUAL_READ_CURVE):
    x1, y1, x2, y2 = curve
    head = [x1, x1, x1, x1, y1, y1, y1, y1, x2, x2, x2, x2, y2, y2, y2, y2]
    tail = [x1, 0, 0, 0, y1, 0, 0, 0, x2, 0, 0, 0, y2, 0, 0, 0]
    return bytes(head + tail + tail + tail)


def dual_read_motion(source, target):
    """同一份动作、每一条骨键的内插块换成"行读与列读给出同一组参数"的那 64 字节。"""
    data = bytearray(read_bytes(source))
    offset = 50
    count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    block = dual_read_block()
    for _ in range(count):
        data[offset + 47:offset + 111] = block
        offset += VMD_BONE_KEY_SIZE
    with open(target, "wb") as handle:
        handle.write(bytes(data))
    return target


def saba_paths(repo):
    root = os.path.join(repo, ".dsh", "vendor", "saba-harness")
    dump = os.path.join(root, SABA_DUMP)
    compare = os.path.join(root, SABA_COMPARE)
    if not os.path.isfile(dump) or not os.path.isfile(compare):
        raise SystemExit("the saba oracle is not built: %s and %s are what this tool reads"
                         " (build them with: mise run saba_harness_build)" % (dump, compare))
    return dump, compare


def ours(repo, model, motion, start, end, target):
    """我们这一侧的骨骼读数：一台无窗口宿主，逐帧 set_frame 再 dump_bones。"""
    sys.path.insert(0, os.path.join(repo, "tests"))
    sys.path.insert(0, os.path.join(repo, "tools"))
    from control_port_support import run_code
    from door_support import door_script
    from windowless_host_support import PortOnAHostWithNoWindow

    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    host = PortOnAHostWithNoWindow("saba-fidelity")
    try:
        if not host.port:
            raise SystemExit("the background host published no control port, so no bone dump can be taken")
        script = door_script(model, motion)
        for frame in range(start, end + 1):
            script += ("mmdm.invoke_operator('set_frame', frame=%d)['data']\n"
                       "mmdm.invoke_operator('dump_bones', output=%r)['data']\n" % (frame, target))
        answer = run_code(host.port, "import mmdm\n" + script)
        if answer.get("status") != "ok" or not os.path.isfile(target):
            raise SystemExit("our own bone dump did not come out: %s" % json.dumps(answer)[:600])
    finally:
        host.close()
    return target


def theirs(dump_exe, model, motion, start, end, target, extra=()):
    if os.path.exists(target):
        os.remove(target)
    proc = subprocess.run([dump_exe, "--pmx", model, "--vmd", motion, "--start", str(start),
                           "--end", str(end), "--out", target, *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=os.path.dirname(dump_exe))
    if proc.returncode != 0 or not os.path.exists(target):
        raise SystemExit("saba_dump failed (%s): %s" % (proc.returncode, proc.stdout + proc.stderr))
    return target


def compare(compare_py, left, right, tol, target, extra=()):
    proc = subprocess.run([sys.executable, compare_py, left, right, "--tol", repr(tol), "--json", target,
                           *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    with open(target, encoding="utf-8") as handle:
        report = json.load(handle)
    return proc.returncode, proc.stdout, report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=DEFAULT_REPO)
    args = ap.parse_args(argv)
    repo = os.path.abspath(args.repo)
    fixtures = os.path.join(repo, "assets", "fixtures")
    work = os.path.join(repo, "build", "saba-fidelity")
    os.makedirs(work, exist_ok=True)
    dump_exe, compare_py = saba_paths(repo)
    report_path = os.path.join(work, "compare-report.json")

    def one(tag, model, motion, start, end, tol, saba_extra=(), excludes=(), dual=False):
        if dual:
            motion = dual_read_motion(motion, os.path.join(work, "dual-%s.vmd" % tag))
        mine = ours(repo, model, motion, start, end, os.path.join(work, "ours-%s.jsonl" % tag))
        other = theirs(dump_exe, model, motion, start, end, os.path.join(work, "saba-%s.jsonl" % tag),
                       saba_extra)
        extra = ["--key", "idx", "--fail-on-missing"]
        for name in excludes:
            extra += ["--exclude-bone", name]
        return compare(compare_py, mine, other, tol, report_path, extra)[2]

    rows = []
    model = os.path.join(fixtures, "append-chain.pmx")
    rows.append(("append-chain aligned (dual_read, 0..20, tol 1e-4)",
                 one("append", model, os.path.join(fixtures, "append-chain.vmd"), 0, 20, ALIGNED_TOL,
                     dual=True)))
    rows.append(("append-chain raw (neg. control, 0..20, tol 1e-3)",
                 one("append_raw", model, os.path.join(fixtures, "append-chain.vmd"), 0, 20, ORACLE_TOL)))

    model = os.path.join(fixtures, "chain-hang.pmx")
    rows.append(("chain-hang aligned (dual_read, 0..60, tol 1e-4)",
                 one("hang", model, os.path.join(fixtures, "chain-hang.vmd"), 0, 60, ALIGNED_TOL,
                     dual=True)))
    rows.append(("chain-hang raw (neg. control, 0..60, tol 1e-3)",
                 one("hang_raw", model, os.path.join(fixtures, "chain-hang.vmd"), 0, 60, ORACLE_TOL)))

    model = os.path.join(fixtures, "single-leg-ik.pmx")
    rows.append(("single-leg-ik FK (dual_read, 0..14, --no-ik, tol 1e-4)",
                 one("ik_fk", model, os.path.join(fixtures, "single-leg-ik.vmd"), 0, 14, ALIGNED_TOL,
                     saba_extra=("--no-ik",), dual=True)))
    rows.append(("single-leg-ik FK raw (neg. control, 0..14, --no-ik)",
                 one("ik_fk_raw", model, os.path.join(fixtures, "single-leg-ik.vmd"), 0, 14, ORACLE_TOL,
                     saba_extra=("--no-ik",))))
    chain = ("左足", "左ひざ", "左足首", "左つま先")
    rows.append(("single-leg-ik chain (dual_read, 15..29, excl. IK chain, tol 1e-4)",
                 one("ik_chain", model, os.path.join(fixtures, "single-leg-ik.vmd"), 15, 29, ALIGNED_TOL,
                     excludes=chain, dual=True)))
    rows.append(("single-leg-ik chain raw (neg. control, 15..29, excl. IK chain)",
                 one("ik_chain_raw", model, os.path.join(fixtures, "single-leg-ik.vmd"), 15, 29, ORACLE_TOL,
                     excludes=chain)))

    print("")
    print("%-62s %s" % ("case", "measured"))
    print("-" * 130)
    for name, report in rows:
        print("%-62s %s" % (name, fmt(report)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
