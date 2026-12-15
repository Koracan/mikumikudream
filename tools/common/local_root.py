#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Where this repository keeps .local: under the root of the main checkout.

A linked worktree shares the main checkout's .local through git's --git-common-dir; a tree git cannot answer for is its own.
"""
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
    """Short (8.3) names and long names may spell the same directory; compare by file, then by spelling."""
    try:
        return os.path.samefile(left, right)
    except OSError:
        return os.path.normcase(os.path.normpath(left)) == os.path.normcase(os.path.normpath(right))


def checkout_root(anchor=REPO_ROOT, runner=None):
    """The main checkout root; a tree git does not recognize as an own toplevel is the anchor itself."""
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


def local_dir(anchor=REPO_ROOT):
    """<main checkout>/.local as a pathlib.Path; never creates it."""
    return pathlib.Path(checkout_root(anchor)) / LOCAL_DIRNAME
