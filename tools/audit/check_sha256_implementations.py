#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Python 那一半的 sha256 只能有一份实现，这里判。

扫盘上的 .py 文件（不读 git 索引，才能挡住新写一处还没入库的实现），查裸调用、登记数量、登记对象与空扫描面。
源文件里喂字节给唯一实现的那次调用不算第二份。

用法：
  <python> tools/audit/check_sha256_implementations.py             # 判据（rc=0 绿 / 1 红）
  <python> tools/audit/check_sha256_implementations.py --table     # 逐文件命中表
  <python> tools/audit/check_sha256_implementations.py --list      # 登记表
  <python> tools/audit/check_sha256_implementations.py --root DIR  # 判另一棵树
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

#: 唯一实现与判据本体；它们的命中就是自己，不受数量约束。
ALWAYS_ALLOWED = {
    "tools/common/hashing.py": "the single implementation on the Python surface (sha256_file / sha256_bytes, bytes only).",
    "tools/audit/check_sha256_implementations.py": "the criterion itself: it has to spell hashlib.sha256( into the criterion and into the description, "
                                             "otherwise a reader cannot see what it is blocking (precedent: a criterion must name the thing it blocks).",
}

#: 扫描面里的豁免：每个文件必须写 reason 与允许的命中数。
EXEMPTIONS = [
    dict(
        path="tests/modules/test_102_a_drag_follows_the_pointer.py",
        count=1,
        reason="the digest is taken inside a window script, where the host publishes mmdm and nothing else on sys.path;"
               " it shortens a PNG the script just wrote so two screenshots can be compared by name, and the script"
               " cannot reach the one implementation from there.",
    ),
    dict(
        path="tests/modules/test_166_the_bake_folds_the_edge_into_keys.py",
        count=1,
        reason="the digest is taken inside a session script, where the host publishes mmdm and nothing else on sys.path;"
               " it is the digest of a **model file** on disk, before and after a bake, so that the criterion can say"
               " the PMX came out byte for byte the same, and no operator answers a file's digest for a path a script"
               " can name. The harness side hashes nothing here.",
    ),
    dict(
        path="tests/run_all_plan.py",
        count=1,
        reason="the digest of a **declared** block partition (the module name and the declared shape), built on the spot in memory: it is not"
               " the digest of any recorded file, and the planner has to stay importable in the fake repos the runner"
               "'s own criteria build (those trees hold no tools/ at all, so it cannot reach the one implementation).",
    ),
]

SURFACES = (
    dict(
        name="python",
        dirs=("tools", "tests", "scripts"),
        suffixes=(".py",),
        verdict="[A] an unregistered raw implementation",
        remedy="the single implementation on this surface is tools/common/hashing.py; either use it, "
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
    return " / ".join("%s: %s" % (surface["name"], ", ".join(surface["dirs"])) for surface in SURFACES)


def hits_for(path, patterns):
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
    """-> ({路径 -> [(行号, 行内容, 形迹)]}, {面名: 读过的文件数})。"""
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
    # 登记表双向判：文件必须还在，命中数必须正好等于登记数。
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
        print("[SUMMARY] %d red (the one implementation on this surface is tools/common/hashing.py; the C++ half is judged by"
              " the link set in tests/modules/test_29_sha256_single_implementation.py)" % len(bad))
        return 1
    print("[OK] sha256 has exactly one implementation on the Python surface: tools/common/hashing.py"
          " (%d files hit, all of them on the exemption list or the always-allowed list)" % len(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
