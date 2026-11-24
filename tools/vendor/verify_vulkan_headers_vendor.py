#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐字节校验 vendored Vulkan-Headers 与官方 tarball 一致。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：
  <python> tools/vendor/verify_vulkan_headers_vendor.py [tarball] [vendor_dir]
  <python> tools/vendor/verify_vulkan_headers_vendor.py --fetch
官方 tarball 不进版本库，参考源按定位规则取回。

只比三种路径：include/ 下的 C 头（.h）、LICENSE.md、LICENSES/ 下的两份正文。
两个方向都比：tarball 里该有的必须在盘上且逐字节相同，盘上也不许多出别的文件。
输出只有几行摘要与一行 [OK]/[FAIL]，差异最多打 20 条。
退出码：0 = 逐字节一致；1 = 不一致或参考源不在。
"""
import argparse
import os
import sys
import tarfile

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.vendor import vendor_refs

from tools.common import hashing

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TAG = "vulkan-sdk-1.4.363.0"
TAR_PREFIX = "Vulkan-Headers-" + TAG
TGZ_SHA256 = "4a078be12bef21cfebc09d878b77a63cff9d68f899254a0b00d0e37ef73e7f7e"
HEADER_DIRS = ("include/vulkan/", "include/vk_video/")
LICENSE_FILES = ("LICENSE.md", "LICENSES/Apache-2.0.txt", "LICENSES/MIT.txt")
#: 这两个文件是我们写的，不在上游清单里。
OURS = (".gitattributes", "PROVENANCE.txt")
MAX_DIFF_LINES = 20

sha256_of = hashing.sha256_file


def wanted(rel):
    if not rel.endswith(".h"):
        return rel in LICENSE_FILES
    return any(rel.startswith(prefix) for prefix in HEADER_DIRS)


def reference_members(tgz_path):
    """-> {相对路径: 字节}，只收我们 vendor 的那几类路径。"""
    members = {}
    with tarfile.open(tgz_path, "r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile() or not member.name.startswith(TAR_PREFIX + "/"):
                continue
            rel = member.name[len(TAR_PREFIX) + 1:]
            if wanted(rel):
                handle = tf.extractfile(member)
                if handle is not None:
                    members[rel] = handle.read()
    return members


def disk_members(vendor):
    found = {}
    for dirpath, _dirnames, filenames in os.walk(vendor):
        for name in filenames:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, vendor).replace(os.sep, "/")
            if rel in OURS:
                continue
            found[rel] = path
    return found


def resolve_reference(explicit, fetch, vendor_root_arg):
    if fetch:
        root = vendor_root_arg or vendor_refs.target_root()
        return vendor_refs.fetch_vulkan_headers(root, vendor_refs.URLS["vulkan-headers"], TGZ_SHA256)
    if explicit:
        return explicit
    return vendor_refs.require("vulkan-headers")


def main(argv):
    ap = argparse.ArgumentParser(description="verify byte for byte that the vendored Vulkan-Headers matches the official tarball")
    ap.add_argument("tarball", nargs="?", default=None,
                    help="the official Vulkan-Headers-<tag>.tar.gz (default = the copy under the vendor root)")
    ap.add_argument("vendor_dir", nargs="?", default=None,
                    help="the vendored directory to verify (default <repo>/third_party/vulkan-headers)")
    ap.add_argument("--fetch", action="store_true",
                    help="download the pinned tarball first (its sha256 is checked right after the download), then verify")
    ap.add_argument("--vendor-root", default=None, help="which vendor root to fetch into (default = by the locator's rule)")
    args = ap.parse_args(argv[1:])

    vendor = args.vendor_dir or os.path.join(REPO, "third_party", "vulkan-headers")
    try:
        tgz_path = resolve_reference(args.tarball, args.fetch, args.vendor_root)
    except (vendor_refs.VendorRefUnavailable, vendor_refs.VendorRefBroken,
            vendor_refs.VendorRefFetchError) as exc:
        print("[FAIL] the reference is unavailable: %s" % exc)
        return 1
    if not os.path.exists(tgz_path):
        print("[FAIL] cannot find the tarball: %s (%s)" % (tgz_path, vendor_refs.fetch_hint()))
        return 1

    problems = []
    actual_sha = sha256_of(tgz_path)
    print("[INFO] tarball: %s (%d bytes)" % (tgz_path, os.path.getsize(tgz_path)))
    print("[INFO] sha256  : %s (pin %s)" % (actual_sha, TGZ_SHA256))
    if actual_sha != TGZ_SHA256:
        problems.append("tarball sha256 is not %s (got %s)" % (TGZ_SHA256, actual_sha))

    members = reference_members(tgz_path)
    if not members:
        problems.append("the tarball holds none of the vendored paths (wrong tarball?)")

    on_disk = disk_members(vendor) if os.path.isdir(vendor) else {}
    if not os.path.isdir(vendor):
        problems.append("the vendored directory is not there: %s" % vendor)

    for rel in sorted(set(members) - set(on_disk)):
        problems.append("MISSING on disk: " + rel)
    for rel in sorted(set(on_disk) - set(members)):
        problems.append("NOT IN THE TARBALL (nothing may be added): " + rel)
    for rel in sorted(set(members) & set(on_disk)):
        with open(on_disk[rel], "rb") as handle:
            if handle.read() != members[rel]:
                problems.append("DIFFERENT BYTES: " + rel)

    print("[INFO] vendored: %s (%d files compared against the tarball)" % (vendor, len(members)))
    if problems:
        for line in problems[:MAX_DIFF_LINES]:
            print("[FAIL] " + line)
        if len(problems) > MAX_DIFF_LINES:
            print("[FAIL] ... and %d more" % (len(problems) - MAX_DIFF_LINES))
        print("[FAIL] the vendored Vulkan-Headers does not match the pinned tarball: %d difference(s)" % len(problems))
        return 1
    print("[OK] the vendored Vulkan-Headers is identical to Vulkan-Headers %s byte for byte" % TAG)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
