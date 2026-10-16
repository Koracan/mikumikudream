#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""身份：这份读数属于哪棵树、哪个 commit、脏不脏、哪个 exe。

树与 exe 从 header.exe（或 ticket 02 落地后的 header.checkout）读；commit / branch / 脏不脏**只读地
问那棵树自己的 git**（--no-optional-locks：连 index 都不刷新）。问不到就如实说问不到 —— 不猜，
也不拿当下这台机器的 HEAD 顶替那份读数那棵树自己的 HEAD。

identity_line 是**每一段输出的第一行**（#run_id tier tree@commit exe + 括号里 dirty / branch）。
"""

import os
import re
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from test_readings_model import (
    GIT_TIMEOUT,
    _clip,
)


# ============================ 身份：树 / commit / 脏不脏 ============================

_GIT_CACHE = {}


def _git(tree, args):
    """只读地问**那棵树自己的** git。-> (stdout 或 None, 失败原因或 "")

    一律带 --no-optional-locks：git status 平时会顺手刷新 index（那是**写**），读者不写任何东西。
    """
    key = (tree, tuple(args))
    if key in _GIT_CACHE:
        return _GIT_CACHE[key]
    command = ["git", "--no-optional-locks", "-C", tree] + list(args)
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=GIT_TIMEOUT)
    except FileNotFoundError:
        result = (None, "git is not on PATH")
    except subprocess.SubprocessError as exc:
        result = (None, "git could not run (%s)" % _clip(exc, 80))
    else:
        if proc.returncode != 0:
            result = (None, "git %s exited rc=%d: %s" % (args[0], proc.returncode, _clip(proc.stderr, 120)))
        else:
            result = (proc.stdout, "")
    _GIT_CACHE[key] = result
    return result


def tree_of_exe(exe):
    """从 header 的 exe 那格推回去那棵树：<tree>/build/mmdm.exe -> <tree>。

    只在**路径分量**上找构建目录那一段（build / build-*），找不到就如实返回 None
    —— 猜一棵树比说「猜不出来」危险得多。
    """
    if exe is None:
        return None
    raw = str(exe).strip()
    if not raw:
        return None
    sep = "\\" if raw.count("\\") >= raw.count("/") else "/"
    parts = re.split(r"[\\/]+", raw)
    cut = None
    for index in range(len(parts) - 2, 0, -1):
        name = parts[index].lower()
        if name == "build" or name.startswith("build-"):
            cut = index
            break
    if cut is None or not parts[0]:
        return None
    return sep.join(parts[:cut])


def git_identity(tree):
    """那棵树的 commit / 分支 / 脏不脏（都是只读查询）。-> dict（问不到就带着原因说不知道）。"""
    out = {"tree": tree, "commit": None, "branch": None, "dirty": None,
           "dirty_lines": None, "notes": []}
    if not tree:
        out["notes"].append("no tree: the header carries no exe cell to derive one from")
        return out
    if not os.path.isdir(tree):
        out["notes"].append("the tree %s is not on this machine (removed, or it lives elsewhere): its commit"
                            " and dirty flag cannot be asked of it" % tree)
        return out
    text, why = _git(tree, ["rev-parse", "--short", "HEAD"])
    if text is None:
        out["notes"].append("cannot ask that tree's git for HEAD: %s" % why)
    else:
        out["commit"] = text.strip() or None
    text, why = _git(tree, ["rev-parse", "--abbrev-ref", "HEAD"])
    if text is None:
        out["notes"].append("cannot ask that tree's git for its branch: %s" % why)
    else:
        out["branch"] = text.strip() or None
    text, why = _git(tree, ["status", "--porcelain"])
    if text is None:
        out["notes"].append("cannot ask that tree's git whether it is dirty: %s" % why)
    else:
        lines = [line for line in text.splitlines() if line.strip()]
        out["dirty"] = bool(lines)
        out["dirty_lines"] = len(lines)
    return out


def identify(readings):
    """一趟读数的身份：run_id / tier / exe / tree / commit / branch / 脏不脏。**从不猜**。"""
    header = readings["header"]
    run = readings["runs"][0] if readings["runs"] else {}
    exe = header.get("exe")
    tree = header.get("checkout") or tree_of_exe(exe)
    stem = os.path.splitext(os.path.basename(readings["path"]))[0]
    ident = {
        "path": readings["path"],
        "format": readings["format"],
        "run_id": header.get("run_id") or stem,
        "run_id_source": "header.run_id" if header.get("run_id") else "the result file name (no run_id cell)",
        "tier": header.get("tier") or run.get("tier") or _tier_of_name(stem) or "(unknown)",
        "tier_source": ("header.tier" if header.get("tier") else
                        ("the run record" if run.get("tier") else "the result file name")),
        "utc": header.get("utc"),
        "exe": str(exe) if exe is not None else None,
        "tree": tree,
        "tree_source": ("header.checkout" if header.get("checkout")
                        else ("derived from header.exe" if tree else "unknown")),
        "checkout": header.get("checkout"),
        "commit": None,
        "branch": None,
        "dirty": None,
        "dirty_lines": None,
        "commit_source": None,
        "notes": [],
        "header_claims": dict((name, header[name]) for name in
                              ("run_id", "checkout", "branch", "head", "dirty") if name in header),
    }
    ident["commit_source"] = ("header.head (the file itself records it)" if header.get("head")
                              else "that tree's own git, read now (the file records no head cell)")
    if exe is None:
        ident["notes"].append("the header carries no exe cell: the exe and the build directory cannot be named")
    git = git_identity(tree)
    ident["commit"] = git["commit"]
    ident["branch"] = git["branch"]
    ident["dirty"] = git["dirty"]
    ident["dirty_lines"] = git["dirty_lines"]
    ident["notes"].extend(git["notes"])
    claim = ident["header_claims"].get("head")
    if claim and ident["commit"] and not str(claim).startswith(ident["commit"]):
        ident["notes"].append("the header claims head=%s while that tree's git says %s (two sources disagree:"
                              " this reader trusts the tree's git)" % (claim, ident["commit"]))
    claim = ident["header_claims"].get("dirty")
    if claim is not None and ident["dirty"] is not None:
        claimed = str(claim).strip().lower() in ("1", "true", "yes", "dirty")
        if claimed != ident["dirty"]:
            ident["notes"].append("the header claims dirty=%s while that tree's git says %s"
                                  % (claim, "yes" if ident["dirty"] else "no"))
    return ident


def _tier_of_name(stem):
    parts = stem.split("-")
    if len(parts) >= 3 and parts[-1].startswith("j") and parts[-1][1:].isdigit():
        return "-".join(parts[1:-1])
    return None


def identity_line(ident):
    """一段输出的**第一行**：#run_id tier tree@commit exe，后面括号里带上脏不脏与分支。

    身份字段（tree / commit / exe / run_id / tier / 模块名 / case 全名 / reason）**永不截断**；
    会被截的只有「为什么问不到」那种注解。
    """
    tree = ident.get("tree") or "(tree unknown)"
    commit = ident.get("commit") or "(commit unknown)"
    exe = ident.get("exe") or "(no exe cell)"
    dirty = {True: "yes", False: "no", None: "unknown"}[ident.get("dirty")]
    line = "#%s %s %s@%s %s (dirty=%s, branch=%s)" % (ident.get("run_id"), ident.get("tier"), tree,
                                                      commit, exe, dirty, ident.get("branch") or "unknown")
    if ident.get("notes"):
        line += " [%s]" % _clip("; ".join(ident["notes"]), 200)
    return line
