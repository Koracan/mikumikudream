#!/usr/bin/env python3
"""逐字节校验 vendored Alembic 1.8.12 / Imath 3.2.1 与上游 tag 完全一致（= 一行补丁都没打）。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：
  C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe tools/verify_alembic_vendor.py

默认参考源是本地 recon clone（绝对路径，任何 worktree 里都能跑）：
  alembic: D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/abc-recon/alembic   tag 1.8.12
  imath  : D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/abc-recon/imath     tag v3.2.1
            可以 --alembic-git/--imath-git 换成别的 clone，或 --alembic-rev 换 revision。

比对口径 = 「git archive 该 tag 出来的对应文件」，逐文件 sha256 + 逐字节：
  * 参考集合 = 该 tag 里「我们决定 vendoring 的路径」下的文件，减去 Tests/ 等排除项；
  * 磁盘集合 = 本仓库 third_party/<lib>/ 下除 .gitattributes 与本脚本作者写的 README.md 以外的全部文件；
  * 两边必须一一对应：少一个 = MISSING，多一个 = EXTRA，字节不同 = DIFFER。

坑（票 01 踩过，plan §7）：core.autocrlf=true 时 git archive 会把 LF 变成 CRLF
（实测 lib/Alembic/Util/Murmur3.cpp：raw blob 8898 B -> 9166 B），于是「逐字节一致」会变成假绿。
本脚本一律用 git -c core.autocrlf=false archive，并把每个成员与 git cat-file blob 再对一次。

**证明必须在「从版本库 checkout 出来的树」上做**（作者工作树里躺着的是他复制时的字节，不是提交里的字节）：
  git worktree add --detach <临时绝对路径> <sha>
  然后在那个目录里跑本脚本。脚本用 __file__ 定位被校验的仓库，所以从哪个树跑就校验哪个树。

退出码 0 = 全部逐字节一致；1 = 有不一致；2 = 环境/参数错误。
"""
import argparse
import hashlib
import io
import os
import subprocess
import sys
import tarfile

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

VENDORS = {
    "alembic": {
        "rev": "1.8.12",
        "commit": "6f59e4d0c9012c67e242da510b31d96504db8e01",
        "default_git": "D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/abc-recon/alembic",
        "paths": [
            "CMakeLists.txt", "LICENSE.txt", "THIRD-PARTY.txt",
            "lib/CMakeLists.txt",
            "lib/Alembic/CMakeLists.txt", "lib/Alembic/AlembicConfig.cmake.in",
            "lib/Alembic/Util", "lib/Alembic/AbcCoreAbstract", "lib/Alembic/AbcCoreOgawa",
            "lib/Alembic/Abc", "lib/Alembic/AbcCoreFactory", "lib/Alembic/AbcCoreLayer",
            "lib/Alembic/AbcGeom", "lib/Alembic/AbcCollection", "lib/Alembic/AbcMaterial",
            "lib/Alembic/Ogawa",
        ],
    },
    "imath": {
        "rev": "v3.2.1",
        "commit": "fbcfb9833fe78277299080e8700fcf749a468bb0",
        "default_git": "D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/abc-recon/imath",
        # 上游 README.md 不收：third_party/imath/README.md 是我们自己写的 vendoring 说明（同名路径）。
        "paths": ["CMakeLists.txt", "LICENSE.md", "config", "cmake", "src/Imath"],
    },
}

# 本仓库自己在 vendored 目录根上加的文件（不属于上游 tag）。
LOCAL_FILES = {".gitattributes", "README.md"}
MAX_DIFF_LINES = 25


def is_excluded(rel):
    """上游 tag 里存在、但我们刻意不 vendoring 的路径。"""
    parts = rel.split("/")
    if "Tests" in parts:
        return True
    if parts[0] in ("ImathTest", "python", "pybind11", "website"):
        return True
    return False


def git(repo, args, binary=False):
    proc = subprocess.run(["git", "-C", repo] + args, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), proc.stderr.decode("utf-8", "replace")))
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def reference_files(gitdir, rev, paths):
    """tag -> {相对路径: sha256}，逐字节与 git cat-file blob 对齐过（防 autocrlf 假绿）。"""
    tar_bytes = git(gitdir, ["-c", "core.autocrlf=false", "archive", "--format=tar", rev, "--"] + paths,
                    binary=True)
    out = {}
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tf:
        for m in tf.getmembers():
            if not m.isfile() or is_excluded(m.name):
                continue
            data = tf.extractfile(m).read()
            raw = git(gitdir, ["cat-file", "blob", "%s:%s" % (rev, m.name)], binary=True)
            if data != raw:
                raise RuntimeError("git archive 与 git cat-file blob 不一致（eol 过滤又回来了？）：" + m.name)
            out[m.name] = sha256_bytes(data)
    return out


def disk_files(root):
    out = {}
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/")
            if "/" not in rel and rel in LOCAL_FILES:
                continue
            with open(os.path.join(dp, f), "rb") as fh:
                out[rel] = sha256_bytes(fh.read())
    return out


def check_one(name, cfg, root, gitdir, rev):
    problems = []
    head = git(gitdir, ["rev-parse", rev + "^{commit}"]).strip()
    if head != cfg["commit"]:
        problems.append("%s: %s 指向 %s，期望 pin 的 %s" % (name, rev, head, cfg["commit"]))
    ref = reference_files(gitdir, rev, cfg["paths"])
    disk = disk_files(root)

    for rel in sorted(ref):
        if rel not in disk:
            problems.append("MISSING " + rel)
        elif disk[rel] != ref[rel]:
            problems.append("DIFFER  " + rel)
    for rel in sorted(set(disk) - set(ref)):
        problems.append("EXTRA   " + rel)

    manifest = "\n".join("%s  %s" % (ref[r], r) for r in sorted(ref)) + "\n"
    digest = sha256_bytes(manifest.encode("utf-8"))
    print("%-8s %s @ %s" % (name, rev, head))
    print("         ref   : %s (%d files)" % (gitdir, len(ref)))
    print("         vendor: %s (%d files)" % (root, len(disk)))
    print("         manifest sha256: %s" % digest)
    for p in problems[:MAX_DIFF_LINES]:
        print("         ! " + p)
    if len(problems) > MAX_DIFF_LINES:
        print("         ! ... 还有 %d 条" % (len(problems) - MAX_DIFF_LINES))
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description="逐字节校验 vendored Alembic / Imath 与上游 tag 一致")
    ap.add_argument("--repo", default=REPO_DIR, help="被校验的仓库根（默认 = 本脚本所在仓库）")
    ap.add_argument("--alembic-git", default=VENDORS["alembic"]["default_git"])
    ap.add_argument("--imath-git", default=VENDORS["imath"]["default_git"])
    ap.add_argument("--alembic-rev", default=VENDORS["alembic"]["rev"])
    ap.add_argument("--imath-rev", default=VENDORS["imath"]["rev"])
    ap.add_argument("--only", choices=["alembic", "imath"], help="只校验一个")
    args = ap.parse_args(argv)

    plan = []
    if args.only != "imath":
        plan.append(("alembic", VENDORS["alembic"], args.alembic_git, args.alembic_rev))
    if args.only != "alembic":
        plan.append(("imath", VENDORS["imath"], args.imath_git, args.imath_rev))

    print("repo    : %s" % os.path.abspath(args.repo))
    all_problems = []
    for name, cfg, gitdir, rev in plan:
        root = os.path.join(os.path.abspath(args.repo), "third_party", name)
        if not os.path.isdir(root):
            print("FAIL    缺目录 %s" % root)
            return 2
        try:
            all_problems += check_one(name, cfg, root, gitdir, rev)
        except Exception as exc:  # noqa: BLE001 - 想把任何 git/IO 问题都变成一条 FAIL
            print("FAIL    %s: %s" % (name, exc))
            return 2
    if all_problems:
        print("VERDICT : 有 %d 处不一致" % len(all_problems))
        return 1
    print("VERDICT : 逐字节一致，未打补丁")
    return 0


if __name__ == "__main__":
    sys.exit(main())
