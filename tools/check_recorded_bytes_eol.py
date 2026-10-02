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
         why="oracle 资产逐字节记账（README / provenance.json / status.json），文档要读者 sha256sum 复算"),
    dict(pattern="licenses/**", expect="lf",
         why="THIRD_PARTY_NOTICES 与 licenses/README.md 记的是检出字节；读者会直接 sha256sum"),
    dict(pattern="profiles/stable.json", expect="crlf",
         why="它的 sha256 进 manifest.json 的 physics.profile_sha256（tests/test_07_export_abc.py 用真实那一份）；"
             "字段集随格式升版长过（schema/version 到 /2、加了 preroll 两段），所以记账的字节换了，"
             "但行尾规则必须仍然落在它身上 —— 否则同一份内容在不同 core.autocrlf 下检出的字节不同，"
             "记的 sha 随机器变（tests/test_61_recorded_bytes_eol.py 的 test_vi 钉住新字段集这一面）"),
    dict(pattern="scripts/mmd_oracle_collect.py", expect="crlf",
         why="字节是采集器的**版本身份**（入库 provenance 的 collector_sha256 记的是它在跑的那份副本；"
             "记录是历史值、不同步改）"),
    dict(pattern="tools/saba_harness/**", expect="crlf",
         why="8 份配方要和部署副本逐字节相等（tools/verify_saba_harness.py 的 recipe_drift）"),
    dict(pattern="tools/*.bat", expect="crlf",
         why="tests/test_11_cli_closure.py 要求它们是 ASCII + CRLF；索引里的 blob 是 LF"),
    dict(pattern="assets/fixtures/**", expect=None,
         why="入库样机：manifest.json / README.md 是文本（lf），*.pmx / *.vmd 是二进制（binary）"),
    # ---- ② 文档里给读者的复算配方指向的路径 ------------------------------------------------
    dict(pattern="third_party/**", expect="bytes",
         why="THIRD_PARTY_NOTICES 逐文件记 sha256（bullet 的 blob 是 CRLF，要与官方 tarball 逐字节比）"),
]

#: 每条登记允许"逐文件强制 expect"（None = 只要求 text 不是 unspecified）。
PER_FILE = [
    dict(pattern="assets/fixtures/*.pmx", expect="bytes",
         why="二进制产物必须原样入库（assets/fixtures/.gitattributes 的 *.pmx binary）"),
    dict(pattern="assets/fixtures/*.vmd", expect="bytes",
         why="二进制产物必须原样入库（assets/fixtures/.gitattributes 的 *.vmd binary）"),
]

VALID_TEXT = ("set", "unset")
VALID_EOL = ("lf", "crlf")


def git(root, *args):
    proc = subprocess.run(["git", "-C", root] + list(args), capture_output=True)
    return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")


def tracked_files(root):
    code, out, err = git(root, "ls-files", "-z")
    if code != 0:
        raise SystemExit("[RED] 不是一棵 git 树（git -C %s ls-files 失败）：%s" % (root, err.strip()))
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
            raise SystemExit("[RED] git check-attr 失败：%s" % err.strip())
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
        return ["[D] 清单是空的：这条判据在空转（清单必须逐条写出被记账的那一面）"], table
    tracked = tracked_files(root)
    for entry in RECORDED + PER_FILE:
        if not entry.get("why"):
            bad.append("[D] 清单条目没有 why：%r —— 每条都要写清「为什么是它」" % entry.get("pattern"))
    all_matched = []
    for entry in RECORDED:
        matched = [p for p in tracked if matches(entry["pattern"], p) and not is_gitattributes(p)]
        if not matched:
            bad.append("[STALE] 清单条目匹配不到任何受控文件：%s —— 陈旧条目，或者那一面被挪走了"
                       "（改 pin 的人要同时改这里）" % entry["pattern"])
        all_matched.extend(matched)
    all_matched = sorted(set(all_matched))
    attrs = check_attrs(root, all_matched)
    for path in all_matched:
        text, eol = attrs[path]
        table[path] = (text, eol, expected_for(path))
        want = expected_for(path)
        if text not in VALID_TEXT:
            bad.append("[EOL] %s 没有确定行尾：git check-attr text = %s（没有任何规则）—— "
                       "按规则表加一条：CRLF 事实 ⇒ text eol=crlf；数据 ⇒ text eol=lf；"
                       "原样保 blob ⇒ -text / binary（ADR-0016）" % (path, text))
            continue
        if text == "set" and eol not in VALID_EOL:
            bad.append("[EOL] %s 的规则不完整：text=%s 但 eol=%s —— 只写 text 等于"
                       "「blob 归一化 + 检出随 core.autocrlf」，仍然平台相关；请写成 text eol=lf / text eol=crlf"
                       % (path, text, eol))
            continue
        observed = "bytes" if text == "unset" else eol
        if want is not None and observed != want:
            bad.append("[EOL] %s 的规则与清单不符：期望 %s，实际 text=%s eol=%s（规则被人改了？）"
                       % (path, want, text, eol))
    return bad, table


def main(argv=None):
    parser = argparse.ArgumentParser(description="被记账的文本对象必须有确定行尾（票 03）")
    parser.add_argument("--root", default=ROOT, help="判另一棵树（tests 的注入路）")
    parser.add_argument("--list", action="store_true", help="清单（逐条 + 期望值 + 命中数）")
    parser.add_argument("--table", action="store_true", help="逐文件属性表（证据）")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root)
    if args.list:
        tracked = tracked_files(root)
        for entry in RECORDED:
            count = len([p for p in tracked if matches(entry["pattern"], p) and not is_gitattributes(p)])
            print("[LIST ] %-34s expect=%-5s 命中 %-4d %s"
                  % (entry["pattern"], entry["expect"], count, entry["why"]))
        for entry in PER_FILE:
            count = len([p for p in tracked if matches(entry["pattern"], p)])
            print("[LIST ] %-34s expect=%-5s 命中 %-4d（逐文件强制）%s"
                  % (entry["pattern"], entry["expect"], count, entry["why"]))
        return 0

    bad, table = problems(root)
    if args.table:
        for path in sorted(table):
            text, eol, want = table[path]
            print("[TABLE] %-58s text=%-11s eol=%-11s 期望=%s" % (path, text, eol, want))
        print("[TABLE] 命中 %d 个受控文件；清单 %d 条" % (len(table), len(RECORDED)))

    if bad:
        for item in bad:
            print("[RED] %s" % item)
        print("[SUMMARY] 红 %d 条（被记账的文本对象必须落在一条 eol= 或 -text 规则下）" % len(bad))
        return 1
    print("[OK] 被记账的 %d 个受控文件都有确定行尾（清单 %d 条；git check-attr 逐条核过）"
          % (len(table), len(RECORDED)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
