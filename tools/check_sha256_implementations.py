#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02 的反分散守卫：全仓**只有一份** sha256 实现（tools/hashing.py）。

背景（ADR-0016 与 .scratch/eol-policy/）：在收编之前，tools/ + scripts/ 里 13 处、tests/ 里二十余处
各自写了一份 sha256_of / sha256_file / file_sha256 / sha256_of_bytes，于是「这一处该按字节还是按内容判」
每次都要**重新隐式决定**。收编之后**唯一**的实现是 tools/hashing.py（只算字节、不提供归一化入口）；
本脚本负责**挡住它再长回来**。

★ 这不是"数一数还剩几个名字"，而是三条**会失败**的判据 ★

  A **未登记的裸调用**：扫描面上出现 hashlib.sha256(（或 from hashlib import sha256）而它既不在
    tools/hashing.py、也不在下面的 EXEMPTIONS 里 ⇒ **红**，并点名 "文件:行: 行内容"。
  B **登记的数量**：每条豁免登记了「允许几处」（count）。实测数与它不符 ⇒ **红**
    —— 多了 = 又长出实现；少了 = 那条登记已经陈旧（「登记表在说谎」）。★ 这一条是**双向**的 ★。
  C **登记的对象**：登记的文件必须在扫描面上**仍然存在**（且是文件）⇒ 不在 ⇒ **红**（陈旧条目）。

★ 扫描面 = 盘上的文件，**不是 git 索引** ★（<root>/tools、<root>/tests、<root>/scripts 下的
*.py / *.bat，递归，跳过 __pycache__ 与二进制）。为什么用盘而不是索引：要挡的正是「新写一处实现、
还没进 git」这种增长；git ls-files 会让它**隐形**。

用法：
  <python> tools/check_sha256_implementations.py             # 判据（rc=0 绿 / 1 红）
  <python> tools/check_sha256_implementations.py --table     # 逐文件命中表（证据）
  <python> tools/check_sha256_implementations.py --list      # 豁免登记表（逐条 + 允许数）
  <python> tools/check_sha256_implementations.py --root DIR  # 判另一棵树（tests 的注入路）
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

#: 唯一的实现（以及**判据本体**：它必须点名它要挡的东西才挡得住它）。
#: 这两个文件不受数量约束（前者的命中是那份实现，后者的命中是判据的一部分）。
ALWAYS_ALLOWED = {
    "tools/hashing.py": "★ 唯一一份实现 ★（sha256_file / sha256_bytes，只算字节；ADR-0016）。",
    "tools/check_sha256_implementations.py": "**判据本体**：它必须把 hashlib.sha256( 写进判据与说明里，"
                                             "否则读者看不出它在挡什么（与 tools/check_purged_summaries.py 同一先例）。",
}

#: 扫描面里的**豁免**：每条都必须写 reason，并写清「允许几处」（count）。
#: ★ 这些**不是**"别的地方的实现"，而是**别的东西**（内存里的数、当场构造的 payload、别的解释器上的一行脚本）★
EXEMPTIONS = [
    dict(
        path="tools/fetch_qt.bat",
        count=1,
        reason="取回链的自检：这一行跑在 %VPY%（下载期那台解释器，可能是另一个 Python）上，"
               "只算一次下载 tarball 的字节，不参与任何记账，也不该依赖本仓的模块布局。",
    ),
    dict(
        path="tests/test_08_manifest.py",
        count=3,
        reason="**C++ 实现的算法正确性**：三处算的都是**当场构造**的 payload（bytes(range(256)) * n、"
               "b'anything'），用来对账 manifest 的写法；它们不是任何**被记账文件**的摘要。",
    ),
    dict(
        path="tests/test_14_viewport.py",
        count=1,
        reason="**内存顶点缓冲**（交错 float32 x6）的指纹（vertex_sha256）：没有「文件字节」这个对象，"
               "按字节算的就是内存里的那串数。",
    ),
    dict(
        path="tests/test_15_timeline.py",
        count=2,
        reason="**我们印出来的数**：world / vertex 字节是当场从 dump 里解析再拼回内存的，判的是"
               "「与 dump 是同一份数据」，不是文件摘要。",
    ),
    dict(
        path="tests/test_16_selection.py",
        count=1,
        reason="**算子自己印出来**的变换（struct.pack('<7f', ...)）的指纹 —— 内存字节，不是文件。",
    ),
    dict(
        path="tests/test_34_session_camera.py",
        count=1,
        reason="**视口 / 投影矩阵**的指纹（内存字节）—— 「视口 == 拾取」那条判据的通货。",
    ),
]

PATTERNS = (
    ("hashlib.sha256(", re.compile(r"hashlib\.sha256\(")),
    ("from hashlib import sha256", re.compile(r"from\s+hashlib\s+import\s+[^\n]*\bsha256\b")),
)
SCAN_DIRS = ("tools", "tests", "scripts")
SCAN_SUFFIXES = (".py", ".bat")
SKIP_DIRS = ("__pycache__",)


def rel(path, root):
    return os.path.relpath(path, root).replace(os.sep, "/")


def hits_for(path):
    """[(行号, 行内容, 哪个模式)]；读不了返回 None，二进制返回 []。"""
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError:
        return None
    if b"\x00" in raw[:8000]:
        return []
    text = raw.decode("utf-8", "replace")
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for label, pattern in PATTERNS:
            if pattern.search(line):
                found.append((number, line.strip(), label))
                break
    return found


def scan(root):
    """返回 dict(path -> [(行号, 行内容, 模式)])，只含命中的文件。"""
    found = {}
    for name in SCAN_DIRS:
        base = os.path.join(root, name)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for filename in sorted(filenames):
                if not filename.endswith(SCAN_SUFFIXES):
                    continue
                path = os.path.join(dirpath, filename)
                hits = hits_for(path)
                if hits:
                    found[rel(path, root)] = hits
    return found


def problems(root):
    found = scan(root)
    bad = []
    for path in sorted(found):
        if path in ALWAYS_ALLOWED:
            continue
        if any(item["path"] == path for item in EXEMPTIONS):
            continue
        for number, line, label in found[path]:
            bad.append("[A] 未登记的裸实现：%s:%d: %s（%s）—— 唯一一份实现是 tools/hashing.py；"
                       "要么改用它，要么在 EXEMPTIONS 里登记并写清理由与允许数"
                       % (path, number, line[:120], label))
    # ★ 豁免表**双向**判 ★：文件必须还在（C），而且它里面的命中数必须正好是登记的那个数（B）——
    # 少了同样是红（"那条登记已经陈旧"），否则"把实现删掉"会让这条判据悄悄放行。
    for item in EXEMPTIONS:
        path = item["path"]
        target = os.path.join(root, path.replace("/", os.sep))
        if not os.path.isfile(target):
            bad.append("[C] 豁免登记指向的文件不在扫描面上：%s —— 陈旧条目（删掉它，或把实现改回来）"
                       % path)
            continue
        observed = found.get(path, [])
        if len(observed) != item["count"]:
            bad.append("[B] 豁免登记与实际不符：%s 登记 count=%d，实测 %d 处（%s）—— "
                       "多了 = 又长出实现；少了 = 那条登记已经陈旧"
                       % (path, item["count"], len(observed),
                          ", ".join(":%d" % number for number, _line, _label in observed) or "一处都没有"))
    for path, reason in sorted(ALWAYS_ALLOWED.items()):
        if not os.path.isfile(os.path.join(root, path.replace("/", os.sep))):
            bad.append("[C] 必留文件不在扫描面上：%s —— %s" % (path, reason))
    if not found:
        bad.append("[D] 扫描面**空**：没有扫到任何文件 —— 这条判据在空转（--root 指错了？）")
    return bad, found


def main(argv=None):
    parser = argparse.ArgumentParser(description="sha256 实现的唯一性守卫（票 02）")
    parser.add_argument("--root", default=ROOT, help="判另一棵树（tests 的注入路）")
    parser.add_argument("--table", action="store_true", help="逐文件命中表（证据）")
    parser.add_argument("--list", action="store_true", help="豁免登记表（逐条 + 允许数）")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root)
    bad, found = problems(root)

    if args.list:
        for path in sorted(ALWAYS_ALLOWED):
            print("[ALLOW ] %s（不限数量）—— %s" % (path, ALWAYS_ALLOWED[path]))
        for item in EXEMPTIONS:
            print("[EXEMPT] %s（count=%d）—— %s" % (item["path"], item["count"], item["reason"]))
        return 0
    if args.table:
        for path in sorted(found):
            tag = "ALLOW" if path in ALWAYS_ALLOWED else "EXEMPT"
            print("[TABLE] %-6s %-46s %d 处 %s"
                  % (tag, path, len(found[path]), [number for number, _l, _lab in found[path]]))
        print("[TABLE] 扫描面 %s 下命中 %d 个文件；豁免登记 %d 条" % (SCAN_DIRS, len(found), len(EXEMPTIONS)))

    if bad:
        for item in bad:
            print("[RED] %s" % item)
        print("[SUMMARY] 红 %d 条（唯一实现 = tools/hashing.py；收编前那种「每处一份」不许再长回来）" % len(bad))
        return 1
    print("[OK] sha256 只有一份实现：tools/hashing.py（命中 %d 个文件，全部在豁免表或必留清单里）" % len(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
