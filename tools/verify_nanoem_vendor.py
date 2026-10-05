#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐字节校验 vendored nanoem 与上游钉死 commit 的 nanoem/ 子目录完全一致。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：
  <python> tools/verify_nanoem_vendor.py [src_repo] [vendor_dir]
  <python> tools/verify_nanoem_vendor.py --fetch      # 从零把参考源取回来（取回时就核 pin）再校验

参考源**不进版本库**（`.dsh` 已 gitignore），走 tools/vendor_refs.py 的定位规则
（`$MMDM_VENDOR_DIR` > `<anchor>/.dsh/vendor` > 祖先的 `.dsh/vendor`）：

  <vendor 根>/nanoem    只读 clone，pin 的 commit 见下面的 NANOEM_SHA
  取回：本脚本的 `--fetch`，或一条命令跑三个：`mise run fetch_vendor_refs`

对比的是 `git archive <sha> nanoem` 打出来的**字节**，不是源 clone 工作树里的字节：
clone 所在机器的 core.autocrlf=true，工作树里的文本文件是 CRLF，而 blob 是 LF。
第三方的逐字节断言必须落在稍后会进版本库的那些字节上（plan §7）。

输出只有几行摘要 + 一行 `[OK]`/`[FAIL]`；差异逐条打印（最多 20 条）。
退出码：0 = 逐字节一致；1 = 不一致 / 参考源不在（消息里带取回命令）；2 = 参数错误。
"""
import argparse
import io
import os
import subprocess
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vendor_refs  # noqa: E402 —— 参考源的定位/取回只有这一份实现

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- pin（唯一来源；「改一个字符必须红」的反证打的就是它）----
NANOEM_SHA = "30acffaa29f5d2eb9e997d69418f2e4b97b5894f"
# 上游仓库里我们复制过来的路径：MIT 的 nanoem/ 子目录 + 两份许可证。
ARCHIVE_PATHS = ["nanoem", "LICENSE.MIT", "LICENSE.md"]
LOCAL_PREFIX = "vendor"  # 归档里的 nanoem/<rel> 落在 <vendor_dir>/vendor/nanoem/<rel>
MAX_DIFF_LINES = 20


def sha256_of(data):
    return hashing.sha256_bytes(data)


def archive_files(src_repo):
    """-> {归档内路径: 字节}，路径统一用 / 分隔。"""
    cmd = ["git", "-C", src_repo, "archive", NANOEM_SHA] + ARCHIVE_PATHS
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError("git archive failed (is the pinned commit %s in %s?): %s"
                           % (NANOEM_SHA, src_repo,
                              proc.stderr.decode("utf-8", "replace").strip()))
    out = {}
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r|*") as tf:
        for member in tf:
            if not member.isfile():
                continue
            out[member.name] = tf.extractfile(member).read()
    return out


def resolve_reference(explicit, fetch, vendor_root_arg):
    """决定用哪份参考源 clone：显式给的 > 盘上解析到的；`--fetch` 就先取回（取回时核 pin）。"""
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
        upstream = archive_files(src_repo)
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
    print("files   : archive verified %d (of which .c %d) | disk %d" % (len(expected), n_c, len(on_disk)))
    for line in problems[:MAX_DIFF_LINES]:
        print("  ! " + line)
    if len(problems) > MAX_DIFF_LINES:
        print("  ! ... and %d more" % (len(problems) - MAX_DIFF_LINES))
    print("VERDICT : %s" % ("byte-for-byte identical (same as git archive %s)" % NANOEM_SHA[:16]
                            if not problems else "%d mismatch(es)" % len(problems)))
    print("%s reference source %s @ %s" % ("[OK]" if not problems else "[FAIL]", src_repo, NANOEM_SHA[:16]))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
