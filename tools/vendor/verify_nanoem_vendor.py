#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐字节校验 vendored nanoem 与上游钉死 commit 一致。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：
  <python> tools/vendor/verify_nanoem_vendor.py [src_repo] [vendor_dir]
  <python> tools/vendor/verify_nanoem_vendor.py --fetch

比较的是 pin 处 commit 的 blob 字节：clone 的工作树与 git archive 都会被 core.autocrlf 改写行尾，只有 blob 是上游提交里的字节。

输出只有几行摘要与一行 [OK]/[FAIL]，差异最多打 20 条。
退出码：0 = 逐字节一致；1 = 不一致或参考源不在；2 = 参数错误。
参考源不在本机时按跳过处理，理由里带取回命令。
"""
import argparse
import os
import subprocess
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.vendor import vendor_refs

from tools.common import hashing

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

NANOEM_SHA = "30acffaa29f5d2eb9e997d69418f2e4b97b5894f"
PINNED_PATHS = ["nanoem", "LICENSE.MIT", "LICENSE.md"]
LOCAL_PREFIX = "vendor"
MAX_DIFF_LINES = 20


def sha256_of(data):
    return hashing.sha256_bytes(data)


def pinned_blobs(src_repo):
    """-> {仓库内路径: 字节}，路径统一用 / 分隔；读 blob 而不是 git archive——archive 按 core.autocrlf 与 eol 属性改写行尾。"""
    listing = subprocess.run(["git", "-C", src_repo, "ls-tree", "-r", "-z", "--full-tree",
                              NANOEM_SHA, "--"] + PINNED_PATHS,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if listing.returncode != 0:
        raise RuntimeError("git ls-tree failed (is the pinned commit %s in %s?): %s"
                           % (NANOEM_SHA, src_repo,
                              listing.stderr.decode("utf-8", "replace").strip()))
    wanted = []
    for entry in listing.stdout.split(b"\0"):
        if not entry:
            continue
        meta, _sep, path = entry.partition(b"\t")
        _mode, kind, sha = meta.split()
        if kind == b"blob":
            wanted.append((sha.decode("ascii"), path.decode("utf-8")))
    request = "".join(sha + "\n" for sha, _path in wanted).encode("ascii")
    batch = subprocess.run(["git", "-C", src_repo, "cat-file", "--batch"], input=request,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, pos = {}, 0
    for _sha, path in wanted:
        header_end = batch.stdout.find(b"\n", pos)
        if header_end < 0:
            raise RuntimeError("git cat-file --batch stopped early in %s" % src_repo)
        fields = batch.stdout[pos:header_end].split()
        if len(fields) < 3 or fields[1] != b"blob":
            raise RuntimeError("git cat-file --batch did not return a blob for %s: %s"
                               % (path, batch.stdout[pos:header_end].decode("utf-8", "replace")))
        data_start = header_end + 1
        size = int(fields[2])
        out[path] = batch.stdout[data_start:data_start + size]
        pos = data_start + size + 1
    return out


def resolve_reference(explicit, fetch, vendor_root_arg):
    if fetch:
        root = vendor_root_arg or vendor_refs.target_root()
        return vendor_refs.fetch_nanoem(root, NANOEM_SHA)
    if explicit:
        return explicit
    return vendor_refs.require("nanoem")


def main(argv):
    ap = argparse.ArgumentParser(description="verify byte for byte that the vendored nanoem matches the pinned upstream commit")
    ap.add_argument("src_repo", nargs="?", default=None,
                    help="the upstream nanoem clone (default = the <vendor root>/nanoem resolved on disk)")
    ap.add_argument("vendor_dir", nargs="?", default=None,
                    help="the vendored directory to verify (default <repo>/third_party/nanoem)")
    ap.add_argument("--fetch", action="store_true",
                    help="first fetch the reference from upstream (the pinned commit is checked while fetching and a mismatch is red right there), then verify")
    ap.add_argument("--vendor-root", default=None, help="which vendor root to fetch into (default = by the locator's rule)")
    args = ap.parse_args(argv[1:])

    vendor = args.vendor_dir or os.path.join(REPO, "third_party", "nanoem")
    try:
        src_repo = resolve_reference(args.src_repo, args.fetch, args.vendor_root)
    except (vendor_refs.VendorRefUnavailable, vendor_refs.VendorRefBroken,
            vendor_refs.VendorRefFetchError) as exc:
        print("[FAIL] the reference is unavailable: %s" % exc)
        return 1
    if not src_repo:
        print("[FAIL] %s" % vendor_refs.fetch_hint())
        return 1
    if not os.path.isdir(os.path.join(src_repo, ".git")):
        print("[FAIL] cannot find the upstream clone: %s (%s)" % (src_repo, vendor_refs.fetch_hint()))
        return 1

    problems = []
    print("[INFO] the reference clone: %s (the pinned commit = %s)" % (src_repo, NANOEM_SHA))
    try:
        upstream = pinned_blobs(src_repo)
    except RuntimeError as exc:
        print("[FAIL] %s" % exc)
        return 1

    expected = {}
    for path, data in upstream.items():
        if path.startswith("nanoem/"):
            expected[LOCAL_PREFIX + "/" + path] = data
        else:
            expected[path] = data

    on_disk = {}
    root = os.path.join(vendor, "vendor")
    if not os.path.isdir(root):
        problems.append("missing directory %s" % root)
    else:
        for dirpath, _dirnames, filenames in os.walk(root):
            for name in filenames:
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, vendor).replace(os.sep, "/")
                with open(full, "rb") as fh:
                    on_disk[rel] = fh.read()
    for name in ("LICENSE.MIT", "LICENSE.md"):
        full = os.path.join(vendor, name)
        if not os.path.exists(full):
            problems.append("MISSING " + name)
        else:
            with open(full, "rb") as fh:
                on_disk[name] = fh.read()

    for rel in sorted(expected):
        if rel not in on_disk:
            problems.append("MISSING " + rel)
        elif on_disk[rel] != expected[rel]:
            problems.append("DIFFER  %s (upstream %d B sha %s / local %d B sha %s)"
                            % (rel, len(expected[rel]), sha256_of(expected[rel])[:12],
                               len(on_disk[rel]), sha256_of(on_disk[rel])[:12]))
    for rel in sorted(set(on_disk) - set(expected)):
        problems.append("EXTRA   " + rel)

    n_c = sum(1 for r in expected if r.endswith(".c"))
    print("upstream: %s @ %s" % (src_repo, NANOEM_SHA))
    print("vendor  : %s" % vendor)
    print("files   : pinned %d (.c %d of them) | disk %d" % (len(expected), n_c, len(on_disk)))
    for line in problems[:MAX_DIFF_LINES]:
        print("  ! " + line)
    if len(problems) > MAX_DIFF_LINES:
        print("  ! ... and %d more" % (len(problems) - MAX_DIFF_LINES))
    print("VERDICT : %s" % ("byte for byte identical (same as commit %s)" % NANOEM_SHA[:16]
                            if not problems else "%d mismatches" % len(problems)))
    print("%s reference source %s @ %s" % ("[OK]" if not problems else "[FAIL]", src_repo, NANOEM_SHA[:16]))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
