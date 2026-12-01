#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一趟读数的身份：树、commit、脏不脏、exe、哪一份字节。

优先用文件里记下的那几格；缺的才只读地问那棵树自己的 git，问不到就如实说。
"""

import os
import re
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.readings.test_readings_model import (
    GIT_TIMEOUT,
    _clip,
    header_flag,
    header_int,
)


_GIT_CACHE = {}


def _git(tree, args):
    """只读地问那棵树的 git：带 --no-optional-locks，免得刷新 index。"""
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
    if cut is None:
        return None
    # 一个绝对 POSIX 路径的第一段按 / 切出来是空串：拼回去仍然是 /home/... 那样的根。
    return sep.join(parts[:cut]) or None


def git_identity(tree):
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


IDENTITY_FILE_CELLS = (("head", "commit"), ("branch", "branch"), ("dirty", "dirty"))


def _file_identity_cells(header):
    found = {}
    for cell, name in IDENTITY_FILE_CELLS:
        if cell == "dirty":
            value = header_flag({"header": header}, cell)
        else:
            raw = header.get(cell)
            value = str(raw).strip() if raw is not None else None
            if not value:
                value = None
        if value is not None:
            found[name] = value
    return found


def identify(readings):
    header = readings["header"]
    run = readings["runs"][0] if readings["runs"] else {}
    exe = header.get("exe")
    tree = header.get("checkout") or tree_of_exe(exe)
    stem = os.path.splitext(os.path.basename(readings["path"]))[0]
    recorded = _file_identity_cells(header)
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
        "exe_sha256": header.get("exe_sha256"),
        "exe_mtime": header.get("exe_mtime"),
        "cpu_count": header_int(readings, "cpu_count"),
        "stale_binary": header_flag(readings, "stale_binary"),
        "commit": recorded.get("commit"),
        "branch": recorded.get("branch"),
        "dirty": recorded.get("dirty"),
        "dirty_lines": None,
        "commit_source": None,
        "branch_source": None,
        "dirty_source": None,
        "notes": [],
        "header_claims": dict((name, header[name]) for name in
                              ("run_id", "checkout", "branch", "head", "dirty") if name in header),
    }
    for cell, name in IDENTITY_FILE_CELLS:
        if name in recorded:
            ident["%s_source" % name] = "header.%s (the file itself records it)" % cell
    if exe is None:
        ident["notes"].append("the header carries no exe cell: the exe and the build directory cannot be named")
    if len(recorded) < len(IDENTITY_FILE_CELLS):
        git = git_identity(tree)
        ident["notes"].extend(git["notes"])
        for cell, name in IDENTITY_FILE_CELLS:
            if name in recorded:
                continue
            ident[name] = git[name]
            ident["%s_source" % name] = ("that tree's own git, read now (the file records no %s cell)"
                                         % cell)
        ident["dirty_lines"] = git["dirty_lines"]
    return ident


def _tier_of_name(stem):
    parts = stem.split("-")
    if len(parts) >= 3 and parts[-1].startswith("j") and parts[-1][1:].isdigit():
        return "-".join(parts[1:-1])
    return None


def identity_line(ident):
    tree = ident.get("tree") or "(tree unknown)"
    commit = ident.get("commit") or "(commit unknown)"
    exe = ident.get("exe") or "(no exe cell)"
    dirty = {True: "yes", False: "no", None: "unknown"}[ident.get("dirty")]
    line = "#%s %s %s@%s %s (dirty=%s, branch=%s" % (ident.get("run_id"), ident.get("tier"), tree,
                                                       commit, exe, dirty,
                                                       ident.get("branch") or "unknown")
    if ident.get("exe_sha256"):
        line += ", exe-sha256=%s" % ident["exe_sha256"]
    if ident.get("cpu_count"):
        line += ", cpus=%d" % ident["cpu_count"]
    if ident.get("stale_binary") is not None:
        line += ", stale=%s" % ("yes" if ident["stale_binary"] else "no")
    line += ")"
    if ident.get("notes"):
        line += " [%s]" % _clip("; ".join(ident["notes"]), 200)
    return line
