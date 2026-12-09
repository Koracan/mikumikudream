#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""被记账的文本对象必须有确定的行尾（判据是 git 自己）。

对清单里每个受控文件跑 git check-attr，检查 text/eol 属性与登记值是否一致；清单每条都必须匹配到受控文件。

用法：
  <python> tools/audit/check_recorded_bytes_eol.py              # 判据（rc=0 绿 / 1 红）
  <python> tools/audit/check_recorded_bytes_eol.py --list       # 清单（逐条 + 期望值 + 命中数）
  <python> tools/audit/check_recorded_bytes_eol.py --table      # 逐文件属性表（证据）
  <python> tools/audit/check_recorded_bytes_eol.py --root DIR   # 判另一棵树
"""
import argparse
import fnmatch
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

#: 被逐字节比对的配方文件；散文不按字节钉住。
SABA_RECIPE = ("saba_dump.cpp", "saba_physics_stub.cpp", "CMakeLists.txt",
               "compare_bone_dumps.py", "selftest.py", "fidelity.py")

#: 被记账的路径清单。pattern 用 fnmatch 语法（以 /** 结尾表示这一棵子树）。
#: expect: lf / crlf / bytes；散文不进这张表。
RECORDED = [
    dict(pattern="licenses/**", expect="lf",
         why="THIRD_PARTY_NOTICES and licenses/README.md record the checked-out bytes; readers run sha256sum on them directly"),
    dict(pattern="profiles/stable.json", expect="lf",
         why="its sha256 goes into manifest.json as physics.profile_sha256 (the bake path uses the real one), "
             "so the same bake has to read the same bytes on every machine: text eol=lf pins both the blob and the checkout"),
    dict(pattern="scripts/mmd_oracle_collect.py", expect="crlf",
         why="the bytes are the collector **version identity** (the collector_sha256 in the stored provenance records the copy it ran from; "
             "the recorded value is historical and is not updated in step)"),
] + [
    dict(pattern="tools/vendor/saba_harness/" + name, expect="crlf",
         why="the recipe files have to be byte-for-byte equal to the deployed copies (tools/vendor/verify_saba_harness.py recipe_drift); "
             "README.md is prose and is deployed by nobody")
    for name in SABA_RECIPE
] + [
    dict(pattern="assets/fixtures/**", expect=None,
         why="the stored sample models: *.pmx / *.vmd are binary (binary), disciplines.md is prose with an eol rule of its own"),
    dict(pattern="third_party/**", expect="bytes",
         why="THIRD_PARTY_NOTICES records a sha256 per file (the bullet blob is CRLF and has to be compared byte for byte with the official tarball)"),
    dict(pattern="src/**", expect="lf",
         why="src/ is read verbatim: diagnostics, instrument self-reports and string literals are the input of "
             "criteria and readings, and that is a byte-for-byte comparison, so the checkout has to be fixed "
             "): without the rule the same content checks out as CRLF under core.autocrlf=true and that "
             "input would depend on the machine. The blobs are already LF, so this adds no history rewrite"),
    dict(pattern="tests/**", expect="lf",
         why="dozens of criteria compare source lines and diagnostics verbatim; same reasoning as src/ -- a "
             "verdict that depends on core.autocrlf is a verdict about the machine, not about the code"),
    dict(pattern="tools/**", expect="lf",
         why="the tool scripts are read and diffed verbatim by the criteria that drive them, so this tree is a "
             "recorded side too. The saba recipe files keep their own crlf rule (listed above); "
             "tools/vendor/saba_harness/README.md is prose and lands here"),
    dict(pattern="scripts/**", expect="lf",
         why="scripts/h2_compare.py compares the ground-truth byte stream verbatim and "
             "scripts/mmd_oracle_collect.py sits next to it; without a rule of their own these were the only "
             "text trees around here that still followed core.autocrlf. The collector keeps its own crlf rule "
             "(PER_FILE below)"),
]

PER_FILE = [
    dict(pattern="assets/fixtures/*.pmx", expect="bytes",
         why="binary products have to be stored as they are (assets/fixtures/.gitattributes *.pmx binary)"),
    dict(pattern="assets/fixtures/*.vmd", expect="bytes",
         why="binary products have to be stored as they are (assets/fixtures/.gitattributes *.vmd binary)"),
    dict(pattern="scripts/mmd_oracle_collect.py", expect="crlf",
         why="the collector bytes are its version identity; the lf wildcard above must not take it (in one "
             ".gitattributes the later matching line wins, so the specific rule is written last)"),
]

VALID_TEXT = ("set", "unset")
VALID_EOL = ("lf", "crlf")


def git(root, *args):
    proc = subprocess.run(["git", "-C", root] + list(args), capture_output=True)
    return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")


def tracked_files(root):
    code, out, err = git(root, "ls-files", "-z")
    if code != 0:
        raise SystemExit("[RED] this is not a git tree (git -C %s ls-files failed): %s" % (root, err.strip()))
    return [path for path in out.split("\x00") if path]


def matches(pattern, path):
    if pattern.endswith("/**"):
        prefix = pattern[:-2]
        return path == prefix.rstrip("/") or path.startswith(prefix)
    return fnmatch.fnmatchcase(path, pattern)


def is_gitattributes(path):
    return os.path.basename(path) == ".gitattributes"


def check_attrs(root, paths, chunk=200):
    table = {}
    for start in range(0, len(paths), chunk):
        batch = paths[start:start + chunk]
        code, out, err = git(root, "check-attr", "text", "eol", "--", *batch)
        if code != 0:
            raise SystemExit("[RED] git check-attr failed: %s" % err.strip())
        for line in out.splitlines():
            if not line.strip():
                continue
            path, attr, value = line.rsplit(":", 2)
            table.setdefault(path, {})[attr.strip()] = value.strip()
    return {path: (values.get("text", "unspecified"), values.get("eol", "unspecified"))
            for path, values in table.items()}


def expected_for(path):
    for entry in PER_FILE:
        if matches(entry["pattern"], path):
            return entry["expect"]
    for entry in RECORDED:
        if matches(entry["pattern"], path):
            return entry["expect"]
    return None


def problems(root):
    """-> (问题清单, 命中表)。空清单 = 绿。"""
    bad, table = [], {}
    if not RECORDED:
        return ["[D] the registry is empty: this criterion spins on nothing (the registry has to spell out the recorded side entry by entry)"], table
    tracked = tracked_files(root)
    for entry in RECORDED + PER_FILE:
        if not entry.get("why"):
            bad.append("[D] a registry entry has no why: %r -- every entry has to say why it is that one" % entry.get("pattern"))
    all_matched = []
    for entry in RECORDED:
        matched = [p for p in tracked if matches(entry["pattern"], p) and not is_gitattributes(p)]
        if not matched:
            bad.append("[STALE] a registry entry matches no tracked file: %s -- a stale entry, or that side has been moved"
                       "(whoever changes the pin has to change this at the same time)" % entry["pattern"])
        all_matched.extend(matched)
    all_matched = sorted(set(all_matched))
    attrs = check_attrs(root, all_matched)
    for path in all_matched:
        text, eol = attrs[path]
        table[path] = (text, eol, expected_for(path))
        want = expected_for(path)
        if text not in VALID_TEXT:
            bad.append("[EOL] %s has no fixed line endings: git check-attr text = %s (no rule at all) -- "
                       "add a rule from the table: a CRLF fact => text eol=crlf; data => text eol=lf; "
                       "keeping the blob as it is => -text / binary)" % (path, text))
            continue
        if text == "set" and eol not in VALID_EOL:
            bad.append("[EOL] the rule for %s is incomplete: text=%s but eol=%s -- writing only text means "
                       "blob normalization plus a checkout that follows core.autocrlf, which is still platform dependent; write text eol=lf / text eol=crlf"
                       % (path, text, eol))
            continue
        observed = "bytes" if text == "unset" else eol
        if want is not None and observed != want:
            bad.append("[EOL] the rule for %s disagrees with the registry: expected %s, actually text=%s eol=%s (did somebody change the rule?)"
                       % (path, want, text, eol))
    return bad, table


def main(argv=None):
    parser = argparse.ArgumentParser(description="a recorded text object has to have fixed line endings (ticket 03)")
    parser.add_argument("--root", default=ROOT, help="judge another tree (the injection path used by tests)")
    parser.add_argument("--list", action="store_true", help="the registry (one line per entry plus the expectation and the hit count)")
    parser.add_argument("--table", action="store_true", help="the per-file attribute table (the evidence)")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root)
    if args.list:
        tracked = tracked_files(root)
        for entry in RECORDED:
            count = len([p for p in tracked if matches(entry["pattern"], p) and not is_gitattributes(p)])
            print("[LIST ] %-34s expect=%-5s hits %-4d %s"
                  % (entry["pattern"], entry["expect"], count, entry["why"]))
        for entry in PER_FILE:
            count = len([p for p in tracked if matches(entry["pattern"], p)])
            print("[LIST ] %-34s expect=%-5s hits %-4d (forced per file) %s"
                  % (entry["pattern"], entry["expect"], count, entry["why"]))
        return 0

    bad, table = problems(root)
    if args.table:
        for path in sorted(table):
            text, eol, want = table[path]
            print("[TABLE] %-58s text=%-11s eol=%-11s expect=%s" % (path, text, eol, want))
        print("[TABLE] %d tracked files hit; %d registry entries" % (len(table), len(RECORDED)))

    if bad:
        for item in bad:
            print("[RED] %s" % item)
        print("[SUMMARY] %d red (a recorded text object has to land under an eol= or a -text rule)" % len(bad))
        return 1
    print("[OK] all %d recorded tracked files have fixed line endings (%d registry entries; git check-attr was run on each)"
          % (len(table), len(RECORDED)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
