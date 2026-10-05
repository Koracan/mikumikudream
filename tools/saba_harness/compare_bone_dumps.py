#!/usr/bin/env python3
"""compare_bone_dumps.py：把两份「逐帧骨骼世界矩阵」dump（JSONL）配对后比容差。

消费者是 tests/test_04_eval.py::oracle_compare（plan §12 的独立 oracle 缝）：

    compare_bone_dumps.py <ours.jsonl> <theirs.jsonl> --tol <float> --json <report.json>
                          [--key idx|bone] [--fail-on-missing] [--exclude-bone <glob>]... [--shift <N>]

判据（**写死，不给"永远绿"留缝**）：

* 输入 schema：一行一个样本 {"frame":N,"bone":"<名>","idx":<骨序号>,"m":[16 个浮点]}
  （mmdm 的 dump_bones --format json 与 saba-harness 的 saba_dump.exe 同 schema）；
* --key idx：按 (frame, idx) 配对；--key bone：按 (frame, bone)。默认 idx
  （plan §12：比较器按 --key idx 配对；按骨名配会在两边的名字编码/截断不同时假红）；
* 一个**样本**超差 = 该 16 个元素里 max|ours - theirs| > tol（严格大于；边界值不算超差）；
* --exclude-bone 是 **fnmatch 通配**（例如 '左ひざ*'），命中的样本在**配对前**从两边剔除，
  既不算超差也不算缺失（plan §12：IK 链的骨必须能整排除）；
* --shift N：给**第二份**（theirs）的帧号加 N 再配对。自测用它做「错位 1 帧必须 FAIL」；
* --fail-on-missing：任一边有对方没有的样本 ⇒ 非零退出（否则"只比交集"会让漏读静默变绿）。

退出码：0 = over_tolerance == 0（并且没有触发 --fail-on-missing）；
        1 = 有超差样本；3 = 有缺失样本且给了 --fail-on-missing；2 = 用法/IO/解析错误。

报告 JSON（--json）字段（至少这几个是测试直接读的）：
    paired_samples, over_tolerance, max_abs_err, max_abs_err_at, max_rel_err, max_rel_err_at
再加：tol / key / shift / excludes / missing_samples / excluded_samples / files / ...

max_rel_err 的口径（README §容差纪律里也写了一遍，**别改口径不改文档**）：

    rel(sample) = ||m_ours - m_theirs||_F / max(||m_ours||_F, ||m_theirs||_F, 1e-9)

即**样本级 Frobenius 相对误差**：分子是 16 个元素的总偏差，分母是两边世界矩阵里更大的那个的
Frobenius 范数（旋转块保证分母 >= sqrt(3)，所以不会因为「某个元素恰好是 0」而放大）。
为什么不用逐元素 |a-b|/max(|a|,|b|)：旋转矩阵里大量元素是 0/接近 0，逐元素的相对误差在
这些位上没有意义（会随浮点噪声爆到 O(1)），不能当"相对精度"的判据。
"""
import argparse
import fnmatch
import json
import math
import os
import sys

EXIT_OK = 0
EXIT_OVER_TOLERANCE = 1
EXIT_USAGE = 2
EXIT_MISSING = 3


def parse_args(argv):
    ap = argparse.ArgumentParser(add_help=True, description="compare two bone-dump JSONL files")
    ap.add_argument("ours", help="our dump (mmdm dump_bones --format json)")
    ap.add_argument("theirs", help="the reference dump (saba_dump.exe)")
    ap.add_argument("--tol", type=float, required=True, help="the absolute tolerance per element")
    ap.add_argument("--json", dest="report", required=True, help="where the report is written (**it has to be written on failure too**)")
    ap.add_argument("--key", choices=("idx", "bone"), default="idx", help="the pairing key (default idx)")
    ap.add_argument("--fail-on-missing", action="store_true",
                    help="exit non-zero when either side holds samples the other does not (comparing only the intersection is not allowed)")
    ap.add_argument("--exclude-bone", action="append", default=[],
                    help="exclude bone names by an fnmatch wildcard (repeatable); the matching samples are dropped before pairing")
    ap.add_argument("--shift", type=int, default=0,
                    help="add this offset to the frame numbers of the **second** dump (theirs) before pairing")
    return ap.parse_args(argv)


def write_report(path, report):
    directory = os.path.dirname(os.path.abspath(path))
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")


def load_dump(path, key, shift, excludes):
    """返回 (samples, excluded_count, duplicate_count)。samples: 配对键 -> (bone, idx, [16 float])。"""
    samples = {}
    excluded = 0
    duplicates = 0
    with open(path, encoding="utf-8", errors="replace") as handle:
        for lineno, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError as exc:
                raise ValueError("%s:%d is not valid JSON: %s" % (path, lineno, exc))
            for field in ("frame", "bone", "idx", "m"):
                if field not in obj:
                    raise ValueError("%s:%d is missing field %r" % (path, lineno, field))
            matrix = [float(v) for v in obj["m"]]
            if len(matrix) != 16:
                raise ValueError("%s:%d has %d matrix elements, expected 16" % (path, lineno, len(matrix)))
            bone = obj["bone"]
            if any(fnmatch.fnmatchcase(bone, pattern) for pattern in excludes):
                excluded += 1
                continue
            frame = int(obj["frame"]) + shift
            sample_key = (frame, int(obj["idx"])) if key == "idx" else (frame, bone)
            if sample_key in samples:
                duplicates += 1
            samples[sample_key] = (bone, int(obj["idx"]), matrix)
    return samples, excluded, duplicates


def describe(sample_key, entry, key):
    bone, idx, _ = entry
    return {"frame": sample_key[0], "bone": bone, "idx": idx,
            "paired_by": key, "pair_value": sample_key[1]}


def sample_error(ours, theirs):
    """(max_abs_err, element_index, rel_err)。rel_err 口径见模块 docstring。"""
    max_abs = 0.0
    max_at = 0
    sum_sq_diff = 0.0
    sum_sq_ours = 0.0
    sum_sq_theirs = 0.0
    for i in range(16):
        diff = ours[i] - theirs[i]
        abs_diff = abs(diff)
        if abs_diff > max_abs:
            max_abs = abs_diff
            max_at = i
        sum_sq_diff += diff * diff
        sum_sq_ours += ours[i] * ours[i]
        sum_sq_theirs += theirs[i] * theirs[i]
    denominator = max(math.sqrt(sum_sq_ours), math.sqrt(sum_sq_theirs), 1e-9)
    return max_abs, max_at, math.sqrt(sum_sq_diff) / denominator


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)

    base_report = {
        "tool": "compare_bone_dumps.py",
        "ours": os.path.abspath(args.ours),
        "theirs": os.path.abspath(args.theirs),
        "tol": args.tol,
        "key": args.key,
        "shift": args.shift,
        "excludes": list(args.exclude_bone),
        "fail_on_missing": bool(args.fail_on_missing),
        "rel_err_definition": "||ours-theirs||_F / max(||ours||_F, ||theirs||_F, 1e-9)",
    }

    try:
        ours, ours_excluded, ours_dups = load_dump(args.ours, args.key, 0, args.exclude_bone)
        theirs, theirs_excluded, theirs_dups = load_dump(args.theirs, args.key, args.shift, args.exclude_bone)
    except (OSError, ValueError) as exc:
        sys.stderr.write("[FAIL] compare_bone_dumps: %s\n" % exc)
        return EXIT_USAGE

    paired_keys = sorted(set(ours) & set(theirs))
    missing_ours = sorted(set(theirs) - set(ours))     # 参考有、我们没有
    missing_theirs = sorted(set(ours) - set(theirs))   # 我们有、参考没有

    over_tolerance = 0
    max_abs_err = 0.0
    max_abs_at = None
    max_rel_err = 0.0
    max_rel_at = None

    for key in paired_keys:
        ours_bone, _, ours_m = ours[key]
        theirs_bone, _, theirs_m = theirs[key]
        abs_err, element, rel_err = sample_error(ours_m, theirs_m)
        if abs_err > args.tol:
            over_tolerance += 1
        if max_abs_at is None or abs_err > max_abs_err:
            max_abs_err = abs_err
            max_abs_at = describe(key, ours[key], args.key)
            max_abs_at.update({
                "element": element,
                "ours_element": ours_m[element],
                "theirs_element": theirs_m[element],
                "abs_err": abs_err,
                "theirs_bone": theirs_bone,
            })
        if max_rel_at is None or rel_err > max_rel_err:
            max_rel_err = rel_err
            max_rel_at = describe(key, ours[key], args.key)
            max_rel_at.update({
                "rel_err": rel_err,
                "frobenius_ours": math.sqrt(sum(v * v for v in ours_m)),
                "frobenius_theirs": math.sqrt(sum(v * v for v in theirs_m)),
                "theirs_bone": theirs_bone,
            })

    missing_samples = len(missing_ours) + len(missing_theirs)
    missing_examples = [{"side": "theirs-only", **describe(k, theirs[k], args.key)} for k in missing_ours[:5]]
    missing_examples += [{"side": "ours-only", **describe(k, ours[k], args.key)} for k in missing_theirs[:5]]

    report = dict(base_report)
    report.update({
        "paired_samples": len(paired_keys),
        "over_tolerance": over_tolerance,
        "max_abs_err": max_abs_err,
        "max_abs_err_at": max_abs_at,
        "max_rel_err": max_rel_err,
        "max_rel_err_at": max_rel_at,
        "missing_samples": missing_samples,
        "missing_in_ours": len(missing_ours),
        "missing_in_theirs": len(missing_theirs),
        "missing_examples": missing_examples,
        "excluded_samples": ours_excluded + theirs_excluded,
        "duplicate_samples": ours_dups + theirs_dups,
        "ours_samples": len(ours),
        "theirs_samples": len(theirs),
    })

    where = ""
    if max_abs_at is not None:
        where = " (frame=%d bone=%s idx=%d element=%d ours=%g theirs=%g)" % (
            max_abs_at["frame"], max_abs_at["bone"], max_abs_at["idx"], max_abs_at["element"],
            max_abs_at["ours_element"], max_abs_at["theirs_element"])
    if over_tolerance:
        print("[FAIL] %d/%d samples over tolerance %g; max_abs_err=%.6g%s; max_rel_err=%.6g"
              % (over_tolerance, len(paired_keys), args.tol, max_abs_err, where, max_rel_err))
    else:
        print("[OK] %d/%d samples within tolerance %g; max_abs_err=%.6g%s; max_rel_err=%.6g"
              % (len(paired_keys), len(paired_keys), args.tol, max_abs_err, where, max_rel_err))
    if missing_samples:
        print("%s %d samples missing (ours-only=%d theirs-only=%d), first: %s"
              % ("[FAIL]" if args.fail_on_missing else "[WARN]", missing_samples,
                 len(missing_theirs), len(missing_ours),
                 json.dumps(missing_examples[:3], ensure_ascii=False)))
    if ours_dups or theirs_dups:
        print("[WARN] duplicate sample keys: ours=%d theirs=%d (last one wins)" % (ours_dups, theirs_dups))

    write_report(args.report, report)

    if over_tolerance:
        return EXIT_OVER_TOLERANCE
    if missing_samples and args.fail_on_missing:
        return EXIT_MISSING
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
