#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03：**被记账的文本对象必须有确定的行尾**（机器判，判据是 git 自己）。

背景（ADR-0016 与 .scratch/eol-policy/）：本轮的根因不是"某个人写错了"，而是
「**没有规则的地方也允许被记账**」——同一份内容在不同 core.autocrlf 下检出的**字节不同**，
于是按 sha256 记账的守护红/绿取决于**机器**。票 01 把今天被记账的路径都补上了规则；
只有这道守卫能让它**不再复发**。

判据（对清单里匹配到的每一个受控文件，跑 git check-attr text eol -- <path>）：
  * text 属性必须**不是** unspecified（那表示**没有任何规则**）⇒ 红，并告诉它该加哪种；
  * text=set 时 eol 必须是 lf / crlf（只有 text 而没有 eol = "blob 归一化 + 检出随 autocrlf"，
    仍然平台相关）⇒ 红；
  * text=unset（-text / binary）⇒ 绿：检出字节 == blob 字节，是确定的；
  * 期望值（每条登记写的 lf / crlf / bytes）与实际不符也红 —— 这条把"规则被人改成另一种"也抓住。

清单（RECORDED）是**手维护**的：每条写清为什么、以及期望值；每条都必须**匹配到至少一个**受控文件
（匹配不到 ⇒ 红：陈旧条目，或者那一面被人挪走了）。

★ 诚实标注局限（别当没有）★
  * **新增一口 pin 不会自动进这份清单** —— 靠"改 pin 必须同时加清单条目"这条文档规则 + 上面的陈旧检查兜底。
    这是一块**手维护面**，本脚本**不假装**它是自动的。
  * 清单只管**文本对象**。二进制（*.pmx / *.vmd 等）要么由 binary / -text 规则保护，要么由 git 自己的
    二进制探测（检出 == blob）保证；它们不是这条不变量要管的东西。
  * 清单里**跳过 .gitattributes 自己**：没有任何守护记它的 sha256，而且它是规则的载体
    （给它加规则会让"规则从哪来"变成循环）。它自己的字节由 map 需要时另说。
  * 反过来，**清单里没有的路径不受保护**：它是"今天被记账的那一面"，不是"全仓行尾政策"的全集
    （全集的权威是各棵树的 .gitattributes，见 ADR-0016 的规则表）。

用法：
  <python> tools/check_recorded_bytes_eol.py              # 判据（rc=0 绿 / 1 红）
  <python> tools/check_recorded_bytes_eol.py --list       # 清单（逐条 + 期望值 + 命中数）
  <python> tools/check_recorded_bytes_eol.py --table      # 逐文件属性表（证据）
  <python> tools/check_recorded_bytes_eol.py --root DIR   # 判另一棵树（tests 的注入路）
"""
import argparse
import fnmatch
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

#: 被记账的路径清单。pattern 用 fnmatch 语法（以 /** 结尾表示"这一棵子树"）。
#: expect: lf / crlf / bytes（bytes = -text / binary，检出字节 == blob）。
RECORDED = [
    # ---- ① 测试里被钉的对象 ----------------------------------------------------------------
    dict(pattern="assets/oracle/**", expect="lf",
         why="the oracle assets are recorded byte for byte (README / provenance.json / status.json) and the docs ask the reader to recompute them with sha256sum"),
    dict(pattern="licenses/**", expect="lf",
         why="THIRD_PARTY_NOTICES and licenses/README.md record the checked-out bytes; readers run sha256sum on them directly"),
    dict(pattern="profiles/stable.json", expect="crlf",
         why="its sha256 goes into manifest.json as physics.profile_sha256 (tests/test_07_export_abc.py uses the real one); "
             "the field set grew with the format versions (schema/version went to /2, preroll gained two sections), so the recorded bytes changed, "
             "but the line-ending rule still has to land on it -- otherwise the same content checks out with different bytes under different core.autocrlf, "
             "and the recorded sha changes with the machine (tests/test_61_recorded_bytes_eol.py test_vi pins the new field set side of this)"),
    dict(pattern="scripts/mmd_oracle_collect.py", expect="crlf",
         why="the bytes are the collector **version identity** (the collector_sha256 in the stored provenance records the copy it ran from; "
             "the recorded value is historical and is not updated in step)"),
    dict(pattern="tools/saba_harness/**", expect="crlf",
         why="the 8 recipes have to be byte-for-byte equal to the deployed copies (tools/verify_saba_harness.py recipe_drift)"),
    dict(pattern="assets/fixtures/**", expect=None,
         why="the stored sample models: manifest.json / README.md are text (lf), *.pmx / *.vmd are binary (binary)"),
    # ---- ② 文档里给读者的复算配方指向的路径 ------------------------------------------------
    dict(pattern="third_party/**", expect="bytes",
         why="THIRD_PARTY_NOTICES records a sha256 per file (the bullet blob is CRLF and has to be compared byte for byte with the official tarball)"),
    # ---- 3. the side ticket 23 records verbatim (the whole-tree CJK literal criterion) ---------------
    dict(pattern="src/**", expect="lf",
         why="ticket 23 records the exact body of every CJK string literal under src/ in "
             "tools/cjk_literal_allowlist.jsonl and judges both ways (a literal the registry does not cover is red, "
             "and so is an entry that no longer matches anything). That is a byte-for-byte comparison, so the "
             "checkout has to be fixed (ADR-0016): without the rule the same content checks out as CRLF under "
             "core.autocrlf=true and the input of that criterion would depend on the machine. The blobs are "
             "already LF, so this adds no history rewrite"),
    dict(pattern="tests/**", expect="lf",
         why="the criterion of ticket 23 lives here, and dozens of other criteria compare source lines and "
             "diagnostics verbatim; same reasoning as src/ -- a verdict that depends on core.autocrlf is a "
             "verdict about the machine, not about the code"),
    dict(pattern="tools/**", expect="lf",
         why="tools/check_cjk_literals.py and tools/cjk_literal_allowlist.jsonl (ticket 23) are here: that "
             "registry records the exact text of 715 literals, so this tree is a recorded side too. "
             "tools/saba_harness/** keeps its own crlf rule (PER_FILE below)"),
    dict(pattern="scripts/**", expect="lf",
         why="scripts/h2_compare.py compares the ground-truth byte stream verbatim and "
             "scripts/mmd_oracle_collect.py sits next to it; without a rule of their own these were the only "
             "text trees around here that still followed core.autocrlf. The collector keeps its own crlf rule "
             "(PER_FILE below)"),
]

#: 每条登记允许"逐文件强制 expect"（None = 只要求 text 不是 unspecified）。
PER_FILE = [
    dict(pattern="assets/fixtures/*.pmx", expect="bytes",
         why="binary products have to be stored as they are (assets/fixtures/.gitattributes *.pmx binary)"),
    dict(pattern="assets/fixtures/*.vmd", expect="bytes",
         why="binary products have to be stored as they are (assets/fixtures/.gitattributes *.vmd binary)"),
    dict(pattern="scripts/mmd_oracle_collect.py", expect="crlf",
         why="the collector bytes are its version identity; the lf wildcard above must not take it (in one "
             ".gitattributes the later matching line wins, so the specific rule is written last)"),
    dict(pattern="tools/saba_harness/**", expect="crlf",
         why="the 8 recipes have to stay byte-for-byte equal to the deployed copies; same ordering reason "
             "as the collector"),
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
    """{path: (text, eol)}；git 自己说的，不是猜的。"""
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
    """"(问题清单, 命中表)。空问题清单 = 绿。"""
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
                       "keeping the blob as it is => -text / binary (ADR-0016)" % (path, text))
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
