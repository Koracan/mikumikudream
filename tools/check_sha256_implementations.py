#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Python 那一半只有一份 sha256 实现 —— 这句话在这里判，理由是它判的不是 src/。

唯一实现是 tools/hashing.py（只算字节、不提供归一化入口）。收编之前那三棵树里各自写了几十份
sha256_of / sha256_file / sha256_of_bytes，于是「这一处该按字节还是按内容判」每次都要**重新隐式决定**；
本脚本挡住它再长回来。三面十条：

  A **未登记的裸调用**：扫描面上出现 hashlib.sha256(（或 from hashlib import sha256）而它既不在
    tools/hashing.py、也不在下面的 EXEMPTIONS 里 ⇒ **红**，并点名 "文件:行: 行内容"。
  B **登记的数量**：每条豁免登记了「允许几处」（count）。实测数与它不符 ⇒ **红**
    —— 多了 = 又长出实现；少了 = 那条登记已经陈旧（「登记表在说谎」）。这一条是**双向**的。
  C **登记的对象**：登记的文件必须在扫描面上**仍然存在**（且是文件）⇒ 不在 ⇒ **红**（陈旧条目）。
  D **扫面为空**：一个文件都没扫到 ⇒ **红**（面没了，这一面的判据就在空转）。

扫描面 = 盘上的文件，**不是 git 索引**。为什么用盘而不是索引：要挡的正是「新写一处实现、
还没进 git」这种增长；git ls-files 会让它**隐形**。

它**不**判的：源文件里的一次**调用**（喂那几个字节给唯一那份实现）不是第二份实现。

C++ 那一半（src/ 下手写的那份算法）原来也在这里判：扫 src/ 下 300 多份 *.cpp / *.h，找那份算法自己的
常量、那个类名、以及别的库的 sha256 形迹。判据不读源码之后那三样都不许再读，那一半改成链接集合里的
事实，住在 tests/test_60_sha256_single_implementation.py：那份实现只被一个目标编译（mmdm_core），读到它
声明的每个目标链接行上都有 mmdm_core 一条边。**那里判不了的**（票面登记的覆盖损失）：有人换一个名字手写
一份同样的算法 —— 链接期看不见一个不同名的符号；同样，另一个库的 sha256（QCryptographicHash / OpenSSL）
在同一份 Qt 链接行上看不出来。同名同符号的第二份由编译器与链接器当场拦（重复定义）。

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

#: 这一面的**唯一**实现（以及**判据本体**：它必须点名它要挡的东西才挡得住它）。
#: 这两份不受数量约束：它们的命中就是那份实现／那条判据自己。
ALWAYS_ALLOWED = {
    "tools/hashing.py": "the single implementation on the Python surface (sha256_file / sha256_bytes, bytes only).",
    "tools/check_sha256_implementations.py": "the criterion itself: it has to spell hashlib.sha256( into the criterion and into the description, "
                                             "otherwise a reader cannot see what it is blocking (precedent: a criterion must name the thing it blocks).",
}

#: 扫描面里的**豁免**：每条都必须写 reason，并写清「允许几处」（count）。
#: 这些**不是**"别的地方的实现"，而是**别的东西**（内存里的数、当场构造的 payload、别的解释器上的一行脚本）。
EXEMPTIONS = [
    dict(
        path="tests/run_all_plan.py",
        count=1,
        reason="the digest of a **declared** block partition (the module name and the declared shape), built on the spot in memory: it is not"
               " the digest of any recorded file, and the planner has to stay importable in the fake repos the runner"
               "'s own criteria build (those trees hold no tools/ at all, so it cannot reach the one implementation).",
    ),
    dict(
        path="tests/test_416_the_new_bytes_are_there_at_once.py",
        count=1,
        reason="the digest is taken inside the **script payload** this module hands to the embedded interpreter: tools/hashing.py is"
               " not importable there, and the bytes it hashes are the file the product just wrote on disk -- the same object"
               " sha256_file reads.",
    ),
    dict(
        path="tests/test_417_the_world_is_a_resource.py",
        count=1,
        reason="the digest is taken inside the **script payload** this module hands to the embedded interpreter: tools/hashing.py is"
               " not importable there, and the bytes it hashes are the file the product just wrote on disk -- the same object"
               " sha256_file reads.",
    ),
    dict(
        path="tests/test_426_one_key_gives_the_same_bytes.py",
        count=1,
        reason="the digest is taken inside the **script payload** this module hands to the embedded interpreter: tools/hashing.py is"
               " not importable there, and the two files it hashes are the ones the product just wrote on disk (the pose dump and"
               " the picture) -- the same objects sha256_file reads. Every digest this module takes in its own process goes"
               " through tools/hashing.py.",
    ),
    dict(
        path="tests/test_212_the_divider_between_the_viewport_and_the_time_view.py",
        count=1,
        reason="the digest is taken inside the **script payload** that the window program runs in its own embedded interpreter:"
               " tools/hashing.py is not importable there (that interpreter's path holds the application's modules, not this"
               " repository's tools), and the bytes it hashes are the project file on disk -- the same object sha256_file reads.",
    ),
    dict(
        path="tests/test_428_the_range_shrinks_and_the_cursor_stays.py",
        count=1,
        reason="the digest is taken inside the **script payload** this module hands to the embedded interpreter: tools/hashing.py is"
               " not importable there, and the two files it hashes are the ones the product just wrote on disk (the pose dump and"
               " the picture) -- the same objects sha256_file reads. Every digest this module takes in its own process goes"
               " through tools/hashing.py.",
    ),
    dict(
        path="tests/bone_overlay_pixels.py",
        count=1,
        reason="the digest only names the scratch script a window run is about to execute (two modules must not share that file);"
               " it hashes the script text as a **name**, not the bytes of any recorded product file.",
    ),
]

#: 这一面扫哪几棵树、什么后缀、按哪些形迹判、红的时候用哪个标号与哪句话收尾。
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
    """-> (dict(path -> [(行号, 行内容, 形迹, 面)])，{面的名字: 真读过的文件数})。"""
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
    parser = argparse.ArgumentParser(description="the uniqueness guard for the Python surface's sha256 implementation")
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
        print("[SUMMARY] %d red (the one implementation on this surface is tools/hashing.py; the C++ half is judged by"
              " the link set in tests/test_60_sha256_single_implementation.py)" % len(bad))
        return 1
    print("[OK] sha256 has exactly one implementation on the Python surface: tools/hashing.py"
          " (%d files hit, all of them on the exemption list or the always-allowed list)" % len(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
