import argparse
import json
import os
import sys

HARNESS = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REPO = os.path.abspath(os.path.join(HARNESS, "..", "..", ".."))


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

    print("")
    print("%-62s %s" % ("case", "measured"))
    print("-" * 130)
    for name, report in rows:
        print("%-62s %s" % (name, fmt(report)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
