#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐字节校验 vendored Bullet 2.76 与官方 tarball 一致。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：
  <python> tools/vendor/verify_bullet_vendor.py [tarball] [vendor_dir]
  <python> tools/vendor/verify_bullet_vendor.py --fetch
官方 tarball 不进版本库，参考源按定位规则取回。

补丁表之外的文件必须逐字节相同；补丁本身也要核：把 tarball 铺成树后打补丁，
结果必须与 vendored 树逐字节一致。

输出只有几行摘要与一行 [OK]/[FAIL]，差异最多打 20 条。
退出码：0 = 逐字节一致。
"""
import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.vendor import vendor_refs

from tools.common import hashing

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATCH_DIR = os.path.join(REPO, "third_party", "bullet-2.76-patches")
PATCH_SUFFIXES = (".diff", ".patch")

TGZ_SHA256 = "99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3"
MODULES = ("LinearMath", "BulletCollision", "BulletDynamics")
SRC_ROOT_SKIP = {"CMakeLists.txt", "Makefile.am"}
TAR_PREFIX = "bullet-2.76"
MAX_DIFF_LINES = 20

PATCHES = {
    "BulletDynamics/ConstraintSolver/btSequentialImpulseConstraintSolver.cpp": (
        "938867d0887e641e45fb4f8c9c4c93f9498046afc1169d3b56c0f5839754b1a0",
        "three unary minus on a btSimdScalar impulse are ambiguous under clang-cl; "
        "-static_cast<float>(...) spells the float conversion cl applies",
        "0001-clang-cl-unary-minus.diff",
    ),
    "BulletCollision/BroadphaseCollision/btOverlappingPairCache.cpp": (
        "379a980afc9749cefd221f7e7d99bb29cf625901cdab018bfb74bfc88e57a910",
        "btHashedOverlappingPairCache::rebuildHashTable() rebuilds the hash lookup for a pair array a caller has"
        " reordered (putting a kept physics world's broadphase state back); nothing else in the file is touched",
        "0002-pair-cache-hash-rebuild.diff",
    ),
    "BulletCollision/BroadphaseCollision/btOverlappingPairCache.h": (
        "49b803d87da985e53805113aded490193afd315e02432c4922ccd672cee2f04e",
        "the declaration of that same rebuildHashTable(), beside the pair array accessor it keeps in step",
        "0002-pair-cache-hash-rebuild.diff",
    ),
}

# git apply runs outside a repository, so line endings must be pinned explicitly.
GIT_APPLY = ("git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "apply", "-p1", "--whitespace=nowarn")


def patch_the_reference(members, problems):
    """-> {相对路径: 字节}，即打完登记补丁后的那棵树。"""
    if not PATCHES:
        return dict(members)
    order = []
    for rel in sorted(PATCHES):
        name = PATCHES[rel][2]
        if name not in order:
            order.append(name)
    root = tempfile.mkdtemp(prefix="bullet-patched-")
    try:
        for rel, data in members.items():
            target = os.path.join(root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as handle:
                handle.write(data)
        for name in order:
            diff = os.path.join(PATCH_DIR, name)
            if not os.path.isfile(diff):
                problems.append("MISSING patch " + name + " (the table registers it; put it in " + PATCH_DIR + ")")
                continue
            try:
                done = subprocess.run(list(GIT_APPLY) + [diff], cwd=root, capture_output=True, text=True,
                                      encoding="utf-8", errors="replace")
            except OSError as exc:
                problems.append("git is not runnable, so the patch files cannot be shown to produce these bytes: %s"
                                % exc)
                return None
            if done.returncode != 0:
                problems.append("PATCH FAILED " + name + ": git apply said " + (done.stderr or done.stdout).strip())
                continue
        patched = {}
        for rel in members:
            with open(os.path.join(root, rel.replace("/", os.sep)), "rb") as handle:
                patched[rel] = handle.read()
        return patched
    finally:
        shutil.rmtree(root, ignore_errors=True)


sha256_of = hashing.sha256_file


def resolve_reference(explicit, fetch, vendor_root_arg):
    if fetch:
        root = vendor_root_arg or vendor_refs.target_root()
        return vendor_refs.fetch_bullet(root, vendor_refs.URLS["bullet"], TGZ_SHA256)
    if explicit:
        return explicit
    return vendor_refs.require("bullet")


def main(argv):
    ap = argparse.ArgumentParser(description="verify byte for byte that the vendored Bullet 2.76 matches the official tarball")
    ap.add_argument("tarball", nargs="?", default=None,
                    help="the official bullet-2.76.tgz (default = the <vendor root>/bullet/bullet-2.76.tgz resolved on disk)")
    ap.add_argument("vendor_dir", nargs="?", default=None,
                    help="the vendored directory to verify (default <repo>/third_party/bullet-2.76)")
    ap.add_argument("--fetch", action="store_true",
                    help="first download the official tarball from the Wayback Machine (the sha256 is checked right after the download and a mismatch is red right there), then verify")
    ap.add_argument("--vendor-root", default=None, help="which vendor root to fetch into (default = by the locator's rule)")
    args = ap.parse_args(argv[1:])

    vendor = args.vendor_dir or os.path.join(REPO, "third_party", "bullet-2.76")
    try:
        tgz_path = resolve_reference(args.tarball, args.fetch, args.vendor_root)
    except (vendor_refs.VendorRefUnavailable, vendor_refs.VendorRefBroken,
            vendor_refs.VendorRefFetchError) as exc:
        print("[FAIL] the reference is unavailable: %s" % exc)
        return 1
    if not tgz_path:
        print("[FAIL] %s" % vendor_refs.fetch_hint())
        return 1
    problems = []

    if not os.path.exists(tgz_path):
        print("[FAIL] cannot find the tarball: %s (%s)" % (tgz_path, vendor_refs.fetch_hint()))
        return 1
    actual_sha = sha256_of(tgz_path)
    if actual_sha != TGZ_SHA256:
        problems.append("tarball sha256 is not %s (got %s)" % (TGZ_SHA256, actual_sha))

    members = {}
    try:
        with tarfile.open(tgz_path, "r:gz") as tf:
            for m in tf.getmembers():
                if not m.isfile():
                    continue
                parts = m.name.replace("\\", "/").split("/")
                if len(parts) < 3 or parts[0] != TAR_PREFIX or parts[1] != "src":
                    continue
                top, rel = parts[2], "/".join(parts[2:])
                if top in MODULES or (len(parts) == 3 and top not in SRC_ROOT_SKIP):
                    members[rel] = tf.extractfile(m).read()
    except (tarfile.TarError, OSError) as exc:
        # 坏输入也要变成干净的 FAIL，不能让脚本以 traceback 收场。
        problems.append("the tarball cannot be opened (is it a gzip tar?): %s" % exc)

    patched = patch_the_reference(members, problems)

    src_root = os.path.join(vendor, "src")
    on_disk = set()
    if not os.path.isdir(src_root):
        problems.append("missing directory %s" % src_root)
    else:
        for dp, _dn, fn in os.walk(src_root):
            for f in fn:
                on_disk.add(os.path.relpath(os.path.join(dp, f), src_root).replace("\\", "/"))

    for rel in sorted(members):
        disk_path = os.path.join(src_root, rel.replace("/", os.sep))
        if not os.path.exists(disk_path):
            problems.append("MISSING " + rel)
            continue
        on_disk_bytes = open(disk_path, "rb").read()
        if rel in PATCHES:
            want_sha = PATCHES[rel][0]
            got_sha = hashing.sha256_bytes(on_disk_bytes)
            if got_sha != want_sha:
                problems.append("PATCHED " + rel + " sha256 is not " + want_sha + " (got " + got_sha + ")")
            if patched is not None and patched[rel] == members[rel]:
                problems.append("STALE   " + PATCHES[rel][2] + " changes nothing: the registered patch does not"
                                " differ from the tarball")
        if patched is not None and on_disk_bytes != patched[rel]:
            if rel in PATCHES:
                problems.append("PATCHED " + rel + " is not what " + PATCHES[rel][2] + " produces from the tarball")
            else:
                problems.append("DIFFER  " + rel)
    for rel in sorted(on_disk - set(members)):
        problems.append("EXTRA   " + rel)
    for rel in sorted(set(PATCHES) - set(members)):
        problems.append("PHANTOM " + rel + " is registered as patched but the tarball has no such file")
    if os.path.isdir(PATCH_DIR):
        registered = {entry[2] for entry in PATCHES.values()}
        for name in sorted(os.listdir(PATCH_DIR)):
            if not name.endswith(PATCH_SUFFIXES):
                continue
            if name not in registered:
                problems.append("ORPHAN  " + name + " is in " + PATCH_DIR + " but no row of the table registers it")

    for name in ("LICENSE", "BulletLicense.txt"):
        if not os.path.exists(os.path.join(vendor, name)):
            problems.append("MISSING " + name)

    n_cpp = sum(1 for r in members if r.endswith(".cpp"))
    n_h = sum(1 for r in members if r.endswith(".h"))
    n_root = sum(1 for r in members if "/" not in r)
    print("tarball : %s" % tgz_path)
    print("sha256  : %s (pin %s)" % (actual_sha, TGZ_SHA256))
    print("bytes   : %d" % os.path.getsize(tgz_path))
    print("vendor  : %s" % vendor)
    print("files   : tarball checked %d (.cpp %d / .h %d / root headers %d) | disk %d"
          % (len(members), n_cpp, n_h, n_root, len(on_disk)))
    print("patches : %d registered row(s) over %d diff file(s) from %s"
          % (len(PATCHES), len({entry[2] for entry in PATCHES.values()}) if patched is not None else 0, PATCH_DIR))
    for rel in sorted(PATCHES):
        print("  * %s (%s): %s" % (rel, PATCHES[rel][2], PATCHES[rel][1]))
    for p in problems[:MAX_DIFF_LINES]:
        print("  ! " + p)
    if len(problems) > MAX_DIFF_LINES:
        print("  ! ... and %d more" % (len(problems) - MAX_DIFF_LINES))
    if problems:
        verdict = "%d mismatches" % len(problems)
    elif PATCHES:
        verdict = "%d registered patch(es); every other file byte for byte identical" % len(PATCHES)
    else:
        verdict = "byte for byte identical, no patch"
    print("VERDICT : %s" % verdict)
    print("%s reference source %s (sha256 %s)" % ("[OK]" if not problems else "[FAIL]", tgz_path, actual_sha))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
