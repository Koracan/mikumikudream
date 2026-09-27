#!/usr/bin/env python3
"""逐字节校验 vendored Bullet 2.76 与官方 tarball 完全一致（= 一行补丁都没打）。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：
  C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe tools/verify_bullet_vendor.py [tarball] [vendor_dir]

默认 tarball:    D:/Koracan/source/cpp/mikumikudream/.dsh/spike/bullet-2.76.tgz
默认 vendor_dir: <repo>/third_party/bullet-2.76

校验范围 = tarball 里 bullet-2.76/src/ 下的：三个模块目录全部文件 + src/ 根目录的几个头文件
（btBulletDynamicsCommon.h / btBulletCollisionCommon.h / Bullet-C-Api.h —— 第一版 vendoring 漏了它们，
Bullet-C-API.cpp 因此编不过）。tarball 自带的构建脚本（CMakeLists.txt / Makefile.am）我们不复制、不校验；
BulletSoftBody / BulletMultiThreaded 是刻意不 vendoring 的（冒烟配方只用三个模块）。

输出只有几行摘要；差异逐条打印（最多 20 条）。退出码 0 = 逐字节一致。
"""
import hashlib
import os
import sys
import tarfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TGZ = "D:/Koracan/source/cpp/mikumikudream/.dsh/spike/bullet-2.76.tgz"
TGZ_SHA256 = "99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3"
MODULES = ("LinearMath", "BulletCollision", "BulletDynamics")
SRC_ROOT_SKIP = {"CMakeLists.txt", "Makefile.am"}
TAR_PREFIX = "bullet-2.76"
MAX_DIFF_LINES = 20


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv):
    tgz_path = argv[1] if len(argv) > 1 else DEFAULT_TGZ
    vendor = argv[2] if len(argv) > 2 else os.path.join(REPO, "third_party", "bullet-2.76")
    problems = []

    if not os.path.exists(tgz_path):
        print("FAIL  找不到 tarball: %s" % tgz_path)
        return 1
    actual_sha = sha256_of(tgz_path)
    if actual_sha != TGZ_SHA256:
        problems.append("tarball sha256 不是 %s（拿到 %s）" % (TGZ_SHA256, actual_sha))

    members = {}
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

    src_root = os.path.join(vendor, "src")
    on_disk = set()
    if not os.path.isdir(src_root):
        problems.append("缺目录 %s" % src_root)
    else:
        for dp, _dn, fn in os.walk(src_root):
            for f in fn:
                on_disk.add(os.path.relpath(os.path.join(dp, f), src_root).replace("\\", "/"))

    for rel in sorted(members):
        disk_path = os.path.join(src_root, rel.replace("/", os.sep))
        if not os.path.exists(disk_path):
            problems.append("MISSING " + rel)
        elif open(disk_path, "rb").read() != members[rel]:
            problems.append("DIFFER  " + rel)
    for rel in sorted(on_disk - set(members)):
        problems.append("EXTRA   " + rel)

    for name in ("LICENSE", "BulletLicense.txt"):
        if not os.path.exists(os.path.join(vendor, name)):
            problems.append("MISSING " + name)

    n_cpp = sum(1 for r in members if r.endswith(".cpp"))
    n_h = sum(1 for r in members if r.endswith(".h"))
    n_root = sum(1 for r in members if "/" not in r)
    print("tarball : %s (sha256 %s)" % (tgz_path, actual_sha[:16] + "..."))
    print("vendor  : %s" % vendor)
    print("files   : tarball 校验 %d (.cpp %d / .h %d / 根头文件 %d) | disk %d"
          % (len(members), n_cpp, n_h, n_root, len(on_disk)))
    for p in problems[:MAX_DIFF_LINES]:
        print("  ! " + p)
    if len(problems) > MAX_DIFF_LINES:
        print("  ! ... 还有 %d 条" % (len(problems) - MAX_DIFF_LINES))
    print("VERDICT : %s" % ("逐字节一致，未打补丁" if not problems else "有 %d 处不一致" % len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
