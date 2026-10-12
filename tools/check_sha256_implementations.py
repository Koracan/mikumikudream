#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全仓只有一份 sha256 实现 —— 这句话对**两个面**成立，所以这里有两条会失败的判据。

**Python 面**（tools/ + tests/ + scripts/ 下的 *.py）：唯一实现是 tools/hashing.py（只算字节、
不提供归一化入口）。收编之前那三棵树里各自写了几十份 sha256_of / sha256_file / sha256_of_bytes，
于是「这一处该按字节还是按内容判」每次都要**重新隐式决定**；本脚本挡住它再长回来。

**C++ 面**（src/ 下的 *.cpp / *.h）：**手写**的那份算法唯一 —— 它住在 src/core/sha256.{h,cpp}
（从字节算那 64 位是一个纯函数，不依赖场景 / 会话 / 任何上下文，所以它住在最底下的那个公共叶子）。
判它的形迹有三样：那份算法**自己的常量**（初值向量与轮常量）、**那个类名**，以及**另一个库/系统
给的 sha256**（Qt 的 QCryptographicHash::Sha256、OpenSSL 的 EVP_sha256…）—— 后者也是一处
**实现来源**（换实现时一样要改它），所以它不许顺手长在没登记的地方。

两个面共用后三条规则，各面自己的命中分别用 A / E 点名：

  A **Python 面的未登记裸调用**：扫描面上出现 hashlib.sha256(（或 from hashlib import sha256）
    而它既不在 tools/hashing.py、也不在下面的 EXEMPTIONS 里 ⇒ **红**，并点名 "文件:行: 行内容"。
  E **C++ 面的未登记实现**：src/ 下出现上面那三样形迹而它既不在 src/core/sha256.{h,cpp}、
    也不在 EXEMPTIONS 里 ⇒ **红**，并点名 "文件:行: 行内容（哪一样形迹）"。
  B **登记的数量**：每条豁免登记了「允许几处」（count）。实测数与它不符 ⇒ **红**
    —— 多了 = 又长出实现；少了 = 那条登记已经陈旧（「登记表在说谎」）。这一条是**双向**的。
  C **登记的对象**：登记的文件必须在扫描面上**仍然存在**（且是文件）⇒ 不在 ⇒ **红**（陈旧条目）。
  D **扫面为空**：某个面**一个文件都没扫到** ⇒ **红**（面没了，那一面的判据就在空转）。

扫描面 = 盘上的文件，**不是 git 索引**。为什么用盘而不是索引：要挡的正是「新写一处实现、
还没进 git」这种增长；git ls-files 会让它**隐形**。

它**不**判的：源文件里的一次**调用**（喂那几个字节给唯一那份实现）不是第二份实现 —— 那种
一处调用换一个落点的收拢是另一件事；以及"有人把一份实现故意写成认不出来的样子"，这条守卫挡不住
（没有任何一条判据挡得住），它挡的是"又照原样写了一份"这种最常发生的长回去。

用法：
  <python> tools/check_sha256_implementations.py             # 判据（rc=0 绿 / 1 红）
  <python> tools/check_sha256_implementations.py --table     # 逐文件命中表（证据）
  <python> tools/check_sha256_implementations.py --list      # 登记表（逐条 + 允许数）
  <python> tools/check_sha256_implementations.py --root DIR  # 判另一棵树（tests 的注入路）
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

#: 两个面的**唯一**实现（以及**判据本体**：它必须点名它要挡的东西才挡得住它）。
#: 这几份不受数量约束：它们的命中就是那份实现／那条判据自己。
ALWAYS_ALLOWED = {
    "tools/hashing.py": "the single implementation on the Python surface (sha256_file / sha256_bytes, bytes only).",
    "tools/check_sha256_implementations.py": "the criterion itself: it has to spell hashlib.sha256( into the criterion and into the description, "
                                             "otherwise a reader cannot see what it is blocking (precedent: a criterion must name the thing it blocks).",
    "src/core/sha256.h": "the single declaration of the one hand-written implementation on the C++ surface: the class name and its two methods "
                         "(update / hex_digest) are what every caller under src/ uses.",
    "src/core/sha256.cpp": "the single implementation on the C++ surface: it owns the algorithm's own constants (the initial vector and the round "
                           "constant). Swapping in SHA-NI or a system implementation is an edit to this file and to nothing else.",
}

#: 扫描面里的**豁免**：每条都必须写 reason，并写清「允许几处」（count）。
#: 这些**不是**"别的地方的实现"，而是**别的东西**（内存里的数、当场构造的 payload、别的解释器上的一行脚本）。
#: C++ 面今天一条豁免都没有：那份算法的常量只在那一个文件里，另一个库的 sha256 一处都不许留 ——
#: 于是"换实现只要改一个位置"是一句**在树上判得动的话**，不是一句愿望。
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
        reason="the digest of the **in-memory vertex buffer** (interleaved float32 x6) (vertex_sha256): there is no file-bytes object here, "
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
        reason="the digest of the transform **the operator itself prints** (struct.pack('<7f', ...)) -- memory bytes, not a file.",
    ),
    dict(
        path="tests/test_34_session_camera.py",
        count=1,
        reason="the digest of the **viewport / projection matrices** (memory bytes) -- the currency of the viewport == picking criterion.",
    ),
    dict(
        path="tests/run_all_plan.py",
        count=1,
        reason="the digest of a **declared** block partition (the module name and the declared shape), built on the spot in memory: it is not"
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

#: 两个面：各自扫哪几棵树、什么后缀、按哪些形迹判、红的时候用哪个标号与哪句话收尾。
#: 面的名字会进判词与 --table 那一行，所以"这句话对哪几个面成立"读一次输出就看得见。
SURFACES = (
    dict(
        name="python",
        dirs=("tools", "tests", "scripts"),
        suffixes=(".py",),
        verdict="[A] an unregistered raw implementation",
        remedy="the single implementation on this surface is tools/hashing.py; either use it, "
               "or register this file in EXEMPTIONS with its reason and the allowed count",
        patterns=(
            ("hashlib.sha256(", re.compile(r"hashlib\.sha256\(")),
            ("from hashlib import sha256", re.compile(r"from\s+hashlib\s+import\s+[^\n]*\bsha256\b")),
        ),
    ),
    dict(
        name="cxx",
        dirs=("src",),
        suffixes=(".cpp", ".h"),
        verdict="[E] an unregistered implementation on the C++ surface",
        remedy="the one hand-written implementation is src/core/sha256.{h,cpp}; another library's sha256 counts as a second "
               "implementation source; either use that one, or register this file in EXEMPTIONS with its reason and the allowed count",
        patterns=(
            ("the SHA-256 initial vector", re.compile(r"0x6a09e667")),
            ("the SHA-256 round constant", re.compile(r"0x428a2f98")),
            ("a class/struct of that name", re.compile(r"\b(?:struct|class)\s+Sha256\b")),
            ("another library's sha256", re.compile(r"QCryptographicHash::|EVP_sha256|SHA256_Init|SHA256_Update|"
                                                    r"SHA256_Final|CC_SHA256|mbedtls_sha256|Botan::|openssl/sha\.h|CryptoPP")),
        ),
    ),
)

SKIP_DIRS = ("__pycache__",)


def rel(path, root):
    return os.path.relpath(path, root).replace(os.sep, "/")


def surfaces_text():
    """那一行自报：这句话判的是哪几个面、各自扫哪儿。"""
    return " / ".join("%s: %s" % (surface["name"], ", ".join(surface["dirs"])) for surface in SURFACES)


def hits_for(path, patterns):
    """[(行号, 行内容, 哪一样形迹)]；读不了返回 None，二进制返回 []。"""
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
        for label, pattern in patterns:
            if pattern.search(line):
                found.append((number, line.strip(), label))
                break
    return found


def scan(root):
    """-> (dict(path -> [(行号, 行内容, 形迹, 面)])，{面的名字: 真读过的文件数})。

    只含命中的文件；读过的文件数按面记，D 那一条判的是"这个面还在不在"。
    """
    found = {}
    seen = {surface["name"]: 0 for surface in SURFACES}
    for surface in SURFACES:
        for name in surface["dirs"]:
            base = os.path.join(root, name)
            if not os.path.isdir(base):
                continue
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                for filename in sorted(filenames):
                    if not filename.endswith(surface["suffixes"]):
                        continue
                    path = os.path.join(dirpath, filename)
                    seen[surface["name"]] += 1
                    hits = hits_for(path, surface["patterns"])
                    if not hits:
                        continue
                    entry = found.setdefault(rel(path, root), [])
                    for number, line, label in hits:
                        entry.append((number, line, label, surface))
    return found, seen


def problems(root):
    found, seen = scan(root)
    bad = []
    for path in sorted(found):
        if path in ALWAYS_ALLOWED:
            continue
        if any(item["path"] == path for item in EXEMPTIONS):
            continue
        for number, line, label, surface in found[path]:
            bad.append("%s: %s:%d: %s (%s) -- %s"
                       % (surface["verdict"], path, number, line[:120], label, surface["remedy"]))
    # 登记表**双向**判：文件必须还在（C），而且它里面的命中数必须正好是登记的那个数（B）——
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
                          ", ".join(":%d" % number for number, _line, _label, _surface in observed) or "not a single one"))
    for path, reason in sorted(ALWAYS_ALLOWED.items()):
        if not os.path.isfile(os.path.join(root, path.replace("/", os.sep))):
            bad.append("[C] an always-allowed file is not on the scan surface: %s -- %s" % (path, reason))
    for surface in SURFACES:
        if seen[surface["name"]] == 0:
            bad.append("[D] the %s scan surface is **empty**: not a single file was read under %s -- that surface's criteria spin on nothing "
                       "(is --root wrong?)" % (surface["name"], ", ".join(surface["dirs"])))
    return bad, found, seen


def main(argv=None):
    parser = argparse.ArgumentParser(description="the uniqueness guard for sha256 implementations (both surfaces)")
    parser.add_argument("--root", default=ROOT, help="judge another tree (the injection path used by tests)")
    parser.add_argument("--table", action="store_true", help="the per-file hit table (the evidence)")
    parser.add_argument("--list", action="store_true", help="the registry (one line per entry plus the allowed count)")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root)
    bad, found, seen = problems(root)

    if args.list:
        for path in sorted(ALWAYS_ALLOWED):
            print("[ALLOW ] %s (no limit on the count) -- %s" % (path, ALWAYS_ALLOWED[path]))
        for item in EXEMPTIONS:
            print("[EXEMPT] %s (count=%d) -- %s" % (item["path"], item["count"], item["reason"]))
        return 0
    if args.table:
        for path in sorted(found):
            if path in ALWAYS_ALLOWED:
                tag = "ALLOW"
            elif any(item["path"] == path for item in EXEMPTIONS):
                tag = "EXEMPT"
            else:
                tag = "UNREG"
            print("[TABLE] %-6s %-46s %d hit(s) %s"
                  % (tag, path, len(found[path]), [number for number, _l, _lab, _s in found[path]]))
        print("[TABLE] the scan surface %s holds %d hits; %d exemption entries (%s)"
              % (surfaces_text(), len(found), len(EXEMPTIONS),
                 ", ".join("%s read %d file(s)" % (surface["name"], seen[surface["name"]]) for surface in SURFACES)))

    if bad:
        for item in bad:
            print("[RED] %s" % item)
        print("[SUMMARY] %d red (the one implementation is tools/hashing.py on the Python surface and src/core/sha256.{h,cpp} on the "
              "C++ one; the one-copy-per-place shape from before the consolidation must not come back)" % len(bad))
        return 1
    print("[OK] sha256 has exactly one implementation per surface: tools/hashing.py (Python) and src/core/sha256.{h,cpp} (C++) "
          "(%d files hit, all of them on the exemption list or the always-allowed list)" % len(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
