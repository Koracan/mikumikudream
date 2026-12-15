#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主检出的 .local：工作树由 git 的 --git-common-dir 指回主检出，认不出 git 的树就是它自己。"""
import os
import pathlib
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))

LOCAL_DIRNAME = ".local"
GIT_TIMEOUT = 60


def _text(value):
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
        common = os.path.join(anchor, common)
    common = os.path.normpath(common)
    if os.path.basename(common).lower() != ".git":
        return anchor
    return os.path.dirname(common)


def local_dir(anchor=REPO_ROOT) -> pathlib.Path:
    return pathlib.Path(checkout_root(anchor)) / LOCAL_DIRNAME
