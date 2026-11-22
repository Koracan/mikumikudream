#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""".dsh/<子路径> 定位的唯一实现：七类第三方资源的候选与查找顺序只写在这里。

第三方资源不能入库，只能放在 .dsh/ 下（各机器一份）。本文件只回答候选在哪、按什么顺序找；
缺了是红还是 skip 由各定位器判，这里不抛。

顺序：显式覆盖 > 主检出的 .dsh/（第一自动候选）> anchor 的 .dsh/ > 逐级向上（最多六层）。
显式覆盖不回落到自动候选。主检出排在 anchor 前，是因为工作树可能在仓库外，anchor 及其祖先都碰不到主检出。

用法：
    <python> tools/dsh_root.py [--anchor <目录>] [--sub tda|vendor|qt|ground|lamb|embed|pyside6]
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
#: 只当 anchor 的默认值；资源在哪由候选顺序决定。
REPO_ROOT = os.path.dirname(HERE)

SUB_TDA = "tda"
SUB_VENDOR = "vendor"
SUB_QT = "qt"
SUB_GROUND = "ground"
SUB_LAMB = "lamb"
SUB_EMBED = "embed"
SUB_PYSIDE6 = "pyside6"
SUBS = (SUB_TDA, SUB_VENDOR, SUB_QT, SUB_GROUND, SUB_LAMB, SUB_EMBED, SUB_PYSIDE6)

#: 目录级覆盖变量；文件级的 miku / lamb 覆盖在别处。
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

#: 仅供测试注入主检出根；不是资源覆盖。
MAIN_ROOT_ENV = "MMDM_DSH_ROOT"

#: 向上找六级：够覆盖深层工作树，又不走到盘根找别人的 .dsh/。
ANCESTOR_LOOKUPS = 6
GIT_TIMEOUT = 60


def sub_parts(sub):
    """子路径 -> 元组；字符串、路径串、列表或元组都认。"""
    if isinstance(sub, (list, tuple)):
        parts = tuple(str(part) for part in sub)
    else:
        parts = tuple(part for part in str(sub).replace("\\", "/").split("/") if part)
    if not parts:
        raise ValueError("empty sub-path (what is wanted is a relative path under .dsh/, for example vendor or "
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


def main_label(sub):
    return "<main checkout>/.dsh/%s (<git-common-dir>/..; first automatic candidate)" % sub_rel(sub)


def main_candidate(sub, main_root):
    if not main_root:
        return None
    return (main_label(sub), os.path.join(main_root, ".dsh", *sub_parts(sub)))


def anchor_label(sub, anchor):
    return "<anchor>/.dsh/%s (anchor=%s)" % (sub_rel(sub), anchor)


def ancestor_label(sub, directory):
    return "an ancestor %s, .dsh/%s" % (directory, sub_rel(sub))


def candidates(sub, anchor=REPO_ROOT, override=None, lookups=None, runner=None, main=None):
    """全部候选，顺序就是查找顺序；拿不到的主检出不进表，理由由 main_note() 说。"""
    parts = sub_parts(sub)
    anchor = os.path.abspath(anchor)
    if main is None:
        main = main_checkout(anchor, runner=runner)
    found = []
    entry = override_candidate(sub, override)
    if entry is not None:
        found.append(entry)
    entry = main_candidate(sub, main[0])
    if entry is not None:
        found.append(entry)
    found.append((anchor_label(sub, anchor), os.path.join(anchor, ".dsh", *parts)))
    limit = ANCESTOR_LOOKUPS if lookups is None else lookups
    directory = anchor
    for _ in range(limit):
        parent = os.path.dirname(directory)
        if parent == directory:
            break
        directory = parent
        found.append((ancestor_label(sub, directory), os.path.join(directory, ".dsh", *parts)))
    return found


def render(cands, exists=None):
    check = exists or os.path.isdir
    return "; ".join("%s -> %s%s" % (label, path, "(exists)" if check(path) else "(missing)")
                     for label, path in cands)


def _text(value):
    """git 输出可能是 bytes 也可能是 str（测试替身），统一成 str。"""
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def _first_line(text):
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def git_main_checkout(anchor=REPO_ROOT, runner=None):
    """跑 git 拿主检出根 -> (根 或 None, 原因 或 None)；不抛。

    --show-toplevel 必须等于 anchor；--git-common-dir 可能是相对路径，按 anchor 解析，basename 必须是 .git。
    没有 git / 不是仓库 / 超时都给 (None, 原因)。
    """
    run = runner or subprocess.run
    anchor = os.path.abspath(anchor)
    command = ["git", "rev-parse", "--show-toplevel", "--git-common-dir"]
    try:
        proc = run(command, cwd=anchor, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "cannot run git (%s)" % exc
    out = _text(getattr(proc, "stdout", ""))
    err = _text(getattr(proc, "stderr", ""))
    rc = getattr(proc, "returncode", None)
    if rc != 0:
        return None, ("git rev-parse --show-toplevel --git-common-dir rc=%s (%s)"
                      % (rc, _first_line(err) or _first_line(out) or "no output"))
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    if len(lines) < 2:
        return None, "git did not print two lines (--show-toplevel / --git-common-dir): %r" % out
    toplevel, common = lines[0], lines[1]
    if not os.path.isabs(toplevel):
        toplevel = os.path.join(anchor, toplevel)
    toplevel = os.path.normpath(toplevel)
    if os.path.normcase(toplevel) != os.path.normcase(anchor):
        return None, ("the anchor is not the top of its own git tree (--show-toplevel=%s) => the main-checkout step is skipped"
                      % toplevel)
    if not os.path.isabs(common):
        # 相对路径是常态：git 给的是相对那次 cwd（anchor）的路径。
        common = os.path.join(anchor, common)
    common = os.path.normpath(common)
    if os.path.basename(common).lower() != ".git":
        return None, "the --git-common-dir git gave is not <main checkout>/.git (%r)" % lines[1]
    return os.path.dirname(common), None


def main_checkout(anchor=REPO_ROOT, runner=None):
    """主检出根 -> (根 或 None, 原因 或 None)；$MMDM_DSH_ROOT 可绕过 git。"""
    injected = os.environ.get(MAIN_ROOT_ENV)
    if injected:
        return os.path.abspath(injected), None
    return git_main_checkout(anchor, runner=runner)


def main_note(why):
    """主检出没进候选表时的说明；进了就是空串。"""
    if why is None:
        return ""
    return "; the main-checkout candidate is unavailable (%s)" % why


class DshSite(object):

    __slots__ = ("sub", "root", "candidates", "override", "main_root", "main_why")

    def __init__(self, sub, root, cands, override=None, main_root=None, main_why=None):
        self.sub = sub
        self.root = root
        self.candidates = list(cands)
        self.override = override
        self.main_root = main_root
        self.main_why = main_why

    @property
    def found(self):
        return self.root is not None

    def render(self, exists=None):
        return render(self.candidates, exists)

    def main_note(self):
        return main_note(self.main_why)


def site(sub, anchor=REPO_ROOT, override=None, exists=None, lookups=None, runner=None):
    """解析一个资源 -> DshSite；不抛。显式覆盖是权威，绝不回落到自动候选。"""
    parts = sub_parts(sub)
    anchor = os.path.abspath(anchor)
    entry = override_candidate(sub, override)
    main_root, main_why = main_checkout(anchor, runner=runner)
    cands = candidates(sub, anchor, override=override, lookups=lookups, runner=runner,
                       main=(main_root, main_why))
    check = exists or os.path.isdir
    if entry is not None:
        path = entry[1]
        return DshSite(parts[0], path if check(path) else None, cands, override=path,
                       main_root=main_root, main_why=main_why)
    for _label, path in cands:
        if check(path):
            return DshSite(parts[0], path, cands, main_root=main_root, main_why=main_why)
    return DshSite(parts[0], None, cands, main_root=main_root, main_why=main_why)


def dsh_root(sub, anchor=REPO_ROOT, **kwargs):
    """解析到的绝对路径或 None；红 / skip 由调用方判。"""
    return site(sub, anchor=anchor, **kwargs).root


def status(anchor=REPO_ROOT, only=None):
    anchor = os.path.abspath(anchor)
    print("[INFO] anchor = %s" % anchor)
    print("[INFO] lookup order: 1) explicit override (%s) 2) the main checkout .dsh/<sub-path> (<git-common-dir>/..; first automatic candidate)"
          "3) <anchor>/.dsh/<sub-path> 4) the ancestor chain (at most %d levels)"
          % (" / ".join("$" + name for name in OVERRIDE_ENVS.values()), ANCESTOR_LOOKUPS))
    root, why = main_checkout(anchor)
    print("[INFO] main checkout = %s%s" % (root or "(unavailable)", "" if why is None else " (%s)" % why))
    if os.environ.get(MAIN_ROOT_ENV):
        print("[INFO] $%s=%s (a **test-only** injection: the main-checkout step skips git)"
              % (MAIN_ROOT_ENV, os.environ[MAIN_ROOT_ENV]))
    for sub in ([only] if only else SUBS):
        parts = sub_parts(sub)
        resolved = site(parts, anchor=anchor)
        print("[%s] %-8s %s" % ("OK" if resolved.found else "SKIP", sub_rel(parts),
                                resolved.root or "not found"))
        print("       candidates searched (in lookup order): %s%s" % (resolved.render(), resolved.main_note()))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description="the only implementation of .dsh/<sub-path> location (prints the candidates and the verdict)")
    parser.add_argument("--anchor", default=REPO_ROOT, help="which tree to start the search from (default: the root of the tree this implementation lives in)")
    parser.add_argument("--sub", default=None, help="look at one kind of resource only: %s" % " / ".join(SUBS))
    args = parser.parse_args(argv)
    if args.sub and args.sub not in SUBS:
        print("usage: %s [--anchor <dir>] [--sub %s]" % (os.path.basename(__file__), "|".join(SUBS)),
              file=sys.stderr)
        return 2
    return status(args.anchor, args.sub)


if __name__ == "__main__":
    sys.exit(main())
