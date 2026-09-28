#!/usr/bin/env python3
"""逐字节校验 vendored nanoem 与上游钉死 commit 的 nanoem/ 子目录完全一致。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器）：
  C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe tools/verify_nanoem_vendor.py [src_repo] [vendor_dir]

默认 src_repo:   D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/nanoem（只读的钉死 clone）
默认 vendor_dir: <repo>/third_party/nanoem

对比的是 `git archive <sha> nanoem` 打出来的**字节**，不是源 clone 工作树里的字节：
clone 所在机器的 core.autocrlf=true，工作树里的文本文件是 CRLF，而 blob 是 LF。
第三方的逐字节断言必须落在稍后会进版本库的那些字节上（plan §7）。

输出只有几行摘要；差异逐条打印（最多 20 条）。退出码 0 = 逐字节一致。
"""
import hashlib
import io
import os
import subprocess
import sys
import tarfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SRC = "D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/nanoem"
NANOEM_SHA = "30acffaa29f5d2eb9e997d69418f2e4b97b5894f"
# 上游仓库里我们复制过来的路径：MIT 的 nanoem/ 子目录 + 两份许可证。
ARCHIVE_PATHS = ["nanoem", "LICENSE.MIT", "LICENSE.md"]
LOCAL_PREFIX = "vendor"  # 归档里的 nanoem/<rel> 落在 <vendor_dir>/vendor/nanoem/<rel>
MAX_DIFF_LINES = 20


def sha256_of(data):
    return hashlib.sha256(data).hexdigest()


def archive_files(src_repo):
    """-> {归档内路径: 字节}，路径统一用 / 分隔。"""
    cmd = ["git", "-C", src_repo, "archive", NANOEM_SHA] + ARCHIVE_PATHS
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError("git archive 失败: %s" % proc.stderr.decode("utf-8", "replace").strip())
    out = {}
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r|*") as tf:
        for member in tf:
            if not member.isfile():
                continue
            out[member.name] = tf.extractfile(member).read()
    return out


def main(argv):
    src_repo = argv[1] if len(argv) > 1 else DEFAULT_SRC
    vendor = argv[2] if len(argv) > 2 else os.path.join(REPO, "third_party", "nanoem")
    problems = []

    if not os.path.isdir(os.path.join(src_repo, ".git")):
        print("FAIL  找不到上游 clone: %s" % src_repo)
        return 1
    try:
        upstream = archive_files(src_repo)
    except RuntimeError as exc:
        print("FAIL  %s" % exc)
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
        problems.append("缺目录 %s" % root)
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
            problems.append("DIFFER  %s (上游 %d B sha %s / 本地 %d B sha %s)"
                            % (rel, len(expected[rel]), sha256_of(expected[rel])[:12],
                               len(on_disk[rel]), sha256_of(on_disk[rel])[:12]))
    for rel in sorted(set(on_disk) - set(expected)):
        problems.append("EXTRA   " + rel)

    n_c = sum(1 for r in expected if r.endswith(".c"))
    print("upstream: %s @ %s" % (src_repo, NANOEM_SHA))
    print("vendor  : %s" % vendor)
    print("files   : archive 校验 %d (其中 .c %d) | disk %d" % (len(expected), n_c, len(on_disk)))
    for line in problems[:MAX_DIFF_LINES]:
        print("  ! " + line)
    if len(problems) > MAX_DIFF_LINES:
        print("  ! ... 还有 %d 条" % (len(problems) - MAX_DIFF_LINES))
    print("VERDICT : %s" % ("逐字节一致（与 git archive %s 相同）" % NANOEM_SHA[:16]
                            if not problems else "有 %d 处不一致" % len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
