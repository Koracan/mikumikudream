#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02 的反分散守卫：全仓**只有一份** sha256 实现（tools/hashing.py）。

背景（ADR-0016 与 .scratch/eol-policy/）：在收编之前，tools/ + scripts/ 里 13 处、tests/ 里二十余处
各自写了一份 sha256_of / sha256_file / file_sha256 / sha256_of_bytes，于是「这一处该按字节还是按内容判」
每次都要**重新隐式决定**。收编之后**唯一**的实现是 tools/hashing.py（只算字节、不提供归一化入口）；
本脚本负责**挡住它再长回来**。

这不是"数一数还剩几个名字"，而是三条**会失败**的判据 

  A **未登记的裸调用**：扫描面上出现 hashlib.sha256(（或 from hashlib import sha256）而它既不在
    tools/hashing.py、也不在下面的 EXEMPTIONS 里 ⇒ **红**，并点名 "文件:行: 行内容"。
  B **登记的数量**：每条豁免登记了「允许几处」（count）。实测数与它不符 ⇒ **红**
    —— 多了 = 又长出实现；少了 = 那条登记已经陈旧（「登记表在说谎」）。这一条是**双向**的 。
  C **登记的对象**：登记的文件必须在扫描面上**仍然存在**（且是文件）⇒ 不在 ⇒ **红**（陈旧条目）。

扫描面 = 盘上的文件，**不是 git 索引** （<root>/tools、<root>/tests、<root>/scripts 下的
*.py，递归，跳过 __pycache__ 与二进制）。为什么用盘而不是索引：要挡的正是「新写一处实现、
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
    "tools/hashing.py": "the single implementation (sha256_file / sha256_bytes, bytes only; ADR-0016).",
    "tools/check_sha256_implementations.py": "the criterion itself: it has to spell hashlib.sha256( into the criterion and into the description, "
                                             "otherwise a reader cannot see what it is blocking (precedent: a criterion must name the thing it blocks).",
}

#: 扫描面里的**豁免**：每条都必须写 reason，并写清「允许几处」（count）。
#: 这些**不是**"别的地方的实现"，而是**别的东西**（内存里的数、当场构造的 payload、别的解释器上的一行脚本）
EXEMPTIONS = [
    dict(
        path="tests/test_08_manifest.py",
        count=3,
        reason="the algorithmic correctness of the C++ implementations: all three hash payloads constructed **on the spot** (bytes(range(256)) * n, "
               "b'anything'), used to check the manifest recipe; they are not the digest of any **recorded file**.",
    ),
    dict(
        path="tests/test_14_viewport.py",
        count=1,
        reason="the fingerprint of the **in-memory vertex buffer** (interleaved float32 x6) (vertex_sha256): there is no file-bytes object here, "
               "hashing the bytes is just hashing that string of numbers in memory.",
    ),
    dict(
        path="tests/test_15_timeline.py",
        count=2,
        reason="the numbers **we** print: the world / vertex bytes are parsed out of the dump on the spot and reassembled in memory, and what is judged is "
               "that they are the same data as the dump, not a file digest.",
    ),
    dict(
        path="tests/test_16_selection.py",
        count=1,
        reason="the fingerprint of the transform **the operator itself prints** (struct.pack('<7f', ...)) -- memory bytes, not a file.",
    ),
    dict(
        path="tests/test_34_session_camera.py",
        count=1,
        reason="the fingerprint of the **viewport / projection matrices** (memory bytes) -- the currency of the viewport == picking criterion.",
    ),
    dict(
        path="tests/run_all_plan.py",
        count=1,
        reason="the fingerprint of a **declared** block partition (the module name and the declared shape), built on the spot in memory: it is not"
               " the digest of any recorded file, and the planner has to stay importable in the fake repos the runner"
               "'s own criteria build (those trees hold no tools/ at all, so it cannot reach the one implementation).",
    ),
    dict(
        path="tests/test_76_physics_hang.py",
        count=1,
        reason="prose only: a retrieval message that tells the operator how to check a copy by hand, on their own interpreter and in their"
               " own cwd -- nothing in this repository runs it (the copy lives outside the tree, where tools/hashing.py is not importable).",
    ),
]

PATTERNS = (
    ("hashlib.sha256(", re.compile(r"hashlib\.sha256\(")),
    ("from hashlib import sha256", re.compile(r"from\s+hashlib\s+import\s+[^\n]*\bsha256\b")),
)
SCAN_DIRS = ("tools", "tests", "scripts")
SCAN_SUFFIXES = (".py",)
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
            bad.append("[A] an unregistered raw implementation: %s:%d: %s (%s) -- the single implementation is tools/hashing.py; "
                       "either use it, or register it in EXEMPTIONS with its reason and the allowed count"
                       % (path, number, line[:120], label))
    # 豁免表**双向**判 ：文件必须还在（C），而且它里面的命中数必须正好是登记的那个数（B）——
    # 少了同样是红（"那条登记已经陈旧"），否则"把实现删掉"会让这条判据悄悄放行。
    for item in EXEMPTIONS:
        path = item["path"]
        target = os.path.join(root, path.replace("/", os.sep))
        if not os.path.isfile(target):
            bad.append("[C] an exemption entry points at a file that is not on the scan surface: %s -- a stale entry (delete it, or move the implementation back)"
                       % path)
            continue
        observed = found.get(path, [])
        if len(observed) != item["count"]:
            bad.append("[B] an exemption entry does not match reality: %s registers count=%d, measured %d occurrences (%s) -- "
                       "more means another implementation grew; fewer means that entry is stale"
                       % (path, item["count"], len(observed),
                          ", ".join(":%d" % number for number, _line, _label in observed) or "not a single one"))
    for path, reason in sorted(ALWAYS_ALLOWED.items()):
        if not os.path.isfile(os.path.join(root, path.replace("/", os.sep))):
            bad.append("[C] an always-allowed file is not on the scan surface: %s -- %s" % (path, reason))
    if not found:
        bad.append("[D] the scan surface is **empty**: not a single file was scanned -- this criterion spins on nothing (is --root wrong?)")
    return bad, found


def main(argv=None):
    parser = argparse.ArgumentParser(description="the uniqueness guard for sha256 implementations (ticket 02)")
    parser.add_argument("--root", default=ROOT, help="judge another tree (the injection path used by tests)")
    parser.add_argument("--table", action="store_true", help="the per-file hit table (the evidence)")
    parser.add_argument("--list", action="store_true", help="the exemption registry (one line per entry plus the allowed count)")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root)
    bad, found = problems(root)

    if args.list:
        for path in sorted(ALWAYS_ALLOWED):
            print("[ALLOW ] %s (no limit on the count) -- %s" % (path, ALWAYS_ALLOWED[path]))
        for item in EXEMPTIONS:
            print("[EXEMPT] %s (count=%d) -- %s" % (item["path"], item["count"], item["reason"]))
        return 0
    if args.table:
        for path in sorted(found):
            tag = "ALLOW" if path in ALWAYS_ALLOWED else "EXEMPT"
            print("[TABLE] %-6s %-46s %d hit(s) %s"
                  % (tag, path, len(found[path]), [number for number, _l, _lab in found[path]]))
        print("[TABLE] the scan surface %s holds %d hits; %d exemption entries" % (SCAN_DIRS, len(found), len(EXEMPTIONS)))

    if bad:
        for item in bad:
            print("[RED] %s" % item)
        print("[SUMMARY] %d red (the single implementation = tools/hashing.py; the one-copy-per-place shape from before the consolidation must not come back)" % len(bad))
        return 1
    print("[OK] sha256 has exactly one implementation: tools/hashing.py (%d files hit, all of them on the exemption list or the always-allowed list)" % len(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
