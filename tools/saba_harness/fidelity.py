#!/usr/bin/env python3
"""fidelity.py：把 plan §12 / tests/test_04_eval.py 注释里的旧基线**逐条重测**，打印对照表。

    python fidelity.py [--repo <mikumikudream root>]

这不是判据（判据是 tests/test_04_eval.py 自己）；它只是把测试注释里那些"实测"数字重新量一遍，
好让 README 的"自测基线"一节有一份可复跑的原始输出。它**刻意复用** tests/test_04_eval.py 的
helper（dual_read_motion / saba_dump / dump_bones / oracle_compare），因为要验的就是"那份输入、
那个容差下"的数字 —— 自己另写一套取样只会把被测实现之外的假设混进来。

★ 票 56b ★：表里**原来**还有一行输入是**仓库外**那份第三方模型见证（已按政策移除）：那一行连同
它的重测代码一起删了（历史触发点；见证已按政策移除，数字不可再生、不再作为判据）。**剩下每一行
的输入都是库内样机**（`assets/fixtures/**`），本轮在本机重测过一遍，其中一条负控的老数字已经过期、
按实测改掉了（逐条实测见 56b 的票面）。
"""
import argparse
import json
import os
import sys

HARNESS = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REPO = os.path.abspath(os.path.join(HARNESS, "..", "..", ".."))

# ★ 票 56b：这张表里**原来**还有一行是「仓库外那份第三方模型见证」上的基线 —— 它已按政策移除
# （历史触发点；见证已按政策移除，数字不可再生、不再作为判据），对应那一段重测代码也删了。
# 剩下这几行的输入全是**库内样机**（`assets/fixtures/**`）：它们是我们自己的资产上的基线。
OLD = {
    "append_aligned": ("0 over @1e-4", None),
    "append_raw": ("max_abs_err ~ 0.2401", 0.2401),
    "hang_raw": ("max_abs_err ~ 0.1515", 0.1515),
    # 票 56b 重测：这条负控的旧数字（~0.0582）已经与库内样机的现状不符，按实测改成 ~0.0776。
    "ik_fk_raw": ("max_abs_err ~ 0.0776", 0.0776),
    "ik_chain_raw": ("max_abs_err ~ 0.0662", 0.0662),
}


def fmt(report):
    return ("paired=%d over=%d max_abs=%.6g max_rel=%.6g at=%s" %
            (report["paired_samples"], report["over_tolerance"], report["max_abs_err"],
             report["max_rel_err"], json.dumps(report["max_abs_err_at"], ensure_ascii=False)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=DEFAULT_REPO)
    args = ap.parse_args(argv)
    repo = os.path.abspath(args.repo)
    sys.path.insert(0, os.path.join(repo, "tests"))
    sys.path.insert(0, os.path.join(HARNESS))
    import test_04_eval as t

    fixtures = os.path.join(repo, "assets", "fixtures")

    def aligned(model, motion, start, end, tag, saba_extra=(), excludes=()):
        ours, _ = t.dump_bones(model, "fid_aligned_%s.jsonl" % tag, motion, start, end)
        theirs = t.saba_dump("fid_aligned_saba_%s.jsonl" % tag, model, motion, start, end, saba_extra)
        extra = ["--key", "idx", "--fail-on-missing"]
        for name in excludes:
            extra += ["--exclude-bone", name]
        return t.oracle_compare(ours, theirs, t.SABA_ALIGNED_TOL, extra)

    def diverges(model, motion, start, end, tag, saba_extra=(), excludes=()):
        ours, _ = t.dump_bones(model, "fid_diverge_%s.jsonl" % tag, motion, start, end)
        theirs = t.saba_dump("fid_diverge_saba_%s.jsonl" % tag, model, motion, start, end, saba_extra)
        extra = ["--key", "idx", "--fail-on-missing"]
        for name in excludes:
            extra += ["--exclude-bone", name]
        return t.oracle_compare(ours, theirs, t.ORACLE_TOL, extra)

    rows = []

    model = os.path.join(fixtures, "append-chain.pmx")
    dual = t.dual_read_motion(os.path.join(fixtures, "append-chain.vmd"), "fid_append_dual.vmd")
    rows.append(("append-chain aligned (dual_read, 0..20, tol 1e-4)",
                 aligned(model, dual, 0, 20, "append")[2]))
    rows.append(("append-chain raw (neg. control, 0..20, tol 1e-3)",
                 diverges(model, os.path.join(fixtures, "append-chain.vmd"), 0, 20, "append_raw")[2]))

    model = os.path.join(fixtures, "chain-hang.pmx")
    dual = t.dual_read_motion(os.path.join(fixtures, "chain-hang.vmd"), "fid_hang_dual.vmd")
    rows.append(("chain-hang aligned (dual_read, 0..60, tol 1e-4)",
                 aligned(model, dual, 0, 60, "hang")[2]))
    rows.append(("chain-hang raw (neg. control, 0..60, tol 1e-3)",
                 diverges(model, os.path.join(fixtures, "chain-hang.vmd"), 0, 60, "hang_raw")[2]))

    model = os.path.join(fixtures, "single-leg-ik.pmx")
    dual = t.dual_read_motion(os.path.join(fixtures, "single-leg-ik.vmd"), "fid_ik_dual.vmd")
    rows.append(("single-leg-ik FK (dual_read, 0..14, --no-ik, tol 1e-4)",
                 aligned(model, dual, 0, 14, "ik_fk", saba_extra=("--no-ik",))[2]))
    rows.append(("single-leg-ik FK raw (neg. control, 0..14, --no-ik)",
                 diverges(model, os.path.join(fixtures, "single-leg-ik.vmd"), 0, 14, "ik_fk_raw",
                          saba_extra=("--no-ik",))[2]))
    chain = ("左足", "左ひざ", "左足首", "左つま先")
    rows.append(("single-leg-ik chain (dual_read, 15..29, excl. IK chain, tol 1e-4)",
                 aligned(model, dual, 15, 29, "ik_chain", excludes=chain)[2]))
    rows.append(("single-leg-ik chain raw (neg. control, 15..29, excl. IK chain)",
                 diverges(model, os.path.join(fixtures, "single-leg-ik.vmd"), 15, 29, "ik_chain_raw",
                          excludes=chain)[2]))

    # ★ 票 56b：这里原来还有一段「仓库外那份第三方模型见证 + 它的烘焙动作（0..20）」的重测 ——
    # 输入按政策移除，那一段（以及它引用的模块级常量）一并删掉。剩下的每一行输入都是库内样机。
    print("")
    print("%-62s %s" % ("case", "measured"))
    print("-" * 130)
    for name, report in rows:
        print("%-62s %s" % (name, fmt(report)))
    print("")
    print("old baselines (tests/test_04_eval.py comments / plan §12):")
    for key, (text, _) in OLD.items():
        print("  %-16s %s" % (key, text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
