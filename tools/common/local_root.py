#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""".local/<子路径> 定位的唯一实现：第三方资源的候选与查找顺序只写在这里。

第三方资源不能入库，只能放在仓库根目录的 .local/ 下（各机器一份，工作树不另存）。
本文件只回答候选在哪、按什么顺序找；缺了是红还是 skip 由各定位器判，这里不抛。

顺序：显式覆盖 > 仓库根目录的 .local/<子路径>。显式覆盖不回落到自动候选。
仓库根目录 = 本树的主检出：工作树里由 git 的 --git-common-dir 指回主检出；认不出 git 的树就是它自己。

用法：
    <python> tools/common/local_root.py [--root <目录>] [--sub tda|vendor|qt|ground|lamb|embed|pyside6]
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
#: 只当 anchor 的默认值；资源在哪由候选顺序决定。
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))

LOCAL_DIRNAME = ".local"

SUB_TDA = "tda"
SUB_VENDOR = "vendor"
SUB_QT = "qt"
SUB_GROUND = "ground"
SUB_LAMB = "lamb"
SUB_EMBED = "embed"
SUB_PYSIDE6 = "pyside6"
SUBS = (SUB_TDA, SUB_VENDOR, SUB_QT, SUB_GROUND, SUB_LAMB, SUB_EMBED, SUB_PYSIDE6)

#: 目录级覆盖变量；文件级的 miku / lamb / embed 覆盖在别处。
#: 显式覆盖永远高于自动候选，指定了就不回落。
OVERRIDE_ENVS = {
    SUB_TDA: "MMDM_TDA_DIR",
    SUB_VENDOR: "MMDM_VENDOR_DIR",
    SUB_QT: "MMDM_QT_ROOT",
    SUB_GROUND: "MMDM_GROUND_DIR",
    SUB_LAMB: "MMDM_LAMB_DIR",
    SUB_EMBED: "MMDM_EMBED_DIR",
    SUB_PYSIDE6: "MMDM_PYSIDE6_WHEEL_DIR",
}

GIT_TIMEOUT = 60


def sub_parts(sub):
    """子路径 -> 元组；字符串、路径串、列表或元组都认。"""
    if isinstance(sub, (list, tuple)):
        parts = tuple(str(part) for part in sub)
    else:
        parts = tuple(part for part in str(sub).replace("\\", "/").split("/") if part)
    if not parts:
        raise ValueError("empty sub-path (what is wanted is a relative path under .local/, for example vendor or "
                         "('qt', '6.11.2', 'msvc2022_64'))")
    return parts


def sub_rel(sub):
    return "/".join(sub_parts(sub))


def override_candidate(sub, override=None):
    """显式覆盖候选；override 给了就用它，空串 = 没设。-> (标签, 路径) 或 None"""
    if override is not None:
        return tuple(override)
    key = sub_parts(sub)[0]
    name = OVERRIDE_ENVS.get(key)
    if not name:
        return None
    value = os.environ.get(name)
    if not value:
        return None
    return ("$%s (given explicitly)" % name, os.path.abspath(value))


def _text(value):
    """git 输出可能是 bytes 也可能是 str（测试替身），统一成 str。"""
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def _same_path(left, right):
    """同一个位置可能有两种拼法（8.3 短名与长名），按文件比，文件名比不出来的再按字面比。"""
    try:
        return os.path.samefile(left, right)
    except OSError:
        return os.path.normcase(os.path.normpath(left)) == os.path.normcase(os.path.normpath(right))


def checkout_root(anchor=REPO_ROOT, runner=None):
    """主检出根：工作树由 --git-common-dir 指回主检出；认不出 git 的树就是 anchor 自己。"""
    anchor = os.path.abspath(anchor)
    run = runner or subprocess.run
    command = ["git", "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir"]
    try:
        proc = run(command, cwd=anchor, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return anchor
    if getattr(proc, "returncode", None) != 0:
        return anchor
    lines = [line.strip() for line in _text(getattr(proc, "stdout", "")).splitlines() if line.strip()]
    if len(lines) < 2:
        return anchor
    toplevel, common = lines[0], lines[1]
    if not os.path.isabs(toplevel):
        toplevel = os.path.join(anchor, toplevel)
    if not _same_path(anchor, toplevel):
        return anchor
    if not os.path.isabs(common):
        # 假 runner 与旧 git 会给相对路径：按那次 cwd（anchor）拼。
        common = os.path.join(anchor, common)
    common = os.path.normpath(common)
    if os.path.basename(common).lower() != ".git":
        return anchor
    return os.path.dirname(common)


def repo_dir(repo=None):
    return checkout_root(repo or REPO_ROOT)


def local_label(sub):
    return "<repo>/.local/%s" % sub_rel(sub)


def auto_candidate(sub, repo):
    return (local_label(sub), os.path.join(repo, LOCAL_DIRNAME, *sub_parts(sub)))


def candidates(sub, repo=None, override=None):
    """全部候选，顺序就是查找顺序：显式覆盖，然后是仓库根目录的 .local/<子路径>。"""
    repo = repo_dir(repo)
    found = []
    entry = override_candidate(sub, override)
    if entry is not None:
        found.append(entry)
    found.append(auto_candidate(sub, repo))
    return found


def render(cands, exists=None):
    check = exists or os.path.isdir
    return "; ".join("%s -> %s%s" % (label, path, "(exists)" if check(path) else "(missing)")
                     for label, path in cands)


class LocalSite(object):

    __slots__ = ("sub", "root", "candidates", "override")

    def __init__(self, sub, root, cands, override=None):
        self.sub = sub
        self.root = root
        self.candidates = list(cands)
        self.override = override

    @property
    def found(self):
        return self.root is not None

    def render(self, exists=None):
        return render(self.candidates, exists)


def site(sub, repo=None, override=None, exists=None):
    """解析一个资源 -> LocalSite；不抛。显式覆盖是权威，绝不回落到自动候选。"""
    parts = sub_parts(sub)
    entry = override_candidate(sub, override)
    cands = candidates(sub, repo=repo, override=override)
    check = exists or os.path.isdir
    if entry is not None:
        path = entry[1]
        return LocalSite(parts[0], path if check(path) else None, cands, override=path)
    for _label, path in cands:
        if check(path):
            return LocalSite(parts[0], path, cands)
    return LocalSite(parts[0], None, cands)


def local_root(sub, repo=None, **kwargs):
    """解析到的绝对路径或 None；红 / skip 由调用方判。"""
    return site(sub, repo=repo, **kwargs).root


def default_path(sub, repo=None):
    """自动候选的路径，不判存在性；取回任务的落点就是它。"""
    return os.path.join(repo_dir(repo), LOCAL_DIRNAME, *sub_parts(sub))


def status(repo=None, only=None):
    root = repo_dir(repo)
    print("[INFO] repository root = %s" % root)
    print("[INFO] lookup order: 1) explicit override (%s) 2) <repo>/.local/<sub-path>"
          % (" / ".join("$" + name for name in OVERRIDE_ENVS.values())))
    print("[INFO] .local root = %s" % os.path.join(root, LOCAL_DIRNAME))
    for sub in ([only] if only else SUBS):
        parts = sub_parts(sub)
        resolved = site(parts, repo=root)
        print("[%s] %-8s %s" % ("OK" if resolved.found else "SKIP", sub_rel(parts),
                                resolved.root or "not found"))
        print("       candidates searched (in lookup order): %s" % resolved.render())
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description="the only implementation of .local/<sub-path> location (prints the candidates and the verdict)")
    parser.add_argument("--root", default=REPO_ROOT, help="which tree to resolve (default: the root of the tree this implementation lives in)")
    parser.add_argument("--sub", default=None, help="look at one kind of resource only: %s" % " / ".join(SUBS))
    args = parser.parse_args(argv)
    if args.sub and args.sub not in SUBS:
        print("usage: %s [--root <dir>] [--sub %s]" % (os.path.basename(__file__), "|".join(SUBS)),
              file=sys.stderr)
        return 2
    return status(args.root, args.sub)


if __name__ == "__main__":
    sys.exit(main())
