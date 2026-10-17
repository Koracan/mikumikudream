#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""身份：这份读数属于哪棵树、哪个 commit、脏不脏、哪个 exe —— 以及是哪一份字节。

取值有**两处来源，优先文件**：

  * 文件自己记着的那几格（header 的 run_id / checkout / head / dirty / branch / exe_sha256 /
    exe_mtime / cpu_count / stale_binary）就是身份的取值 —— 它们是**那一次**的答案，写入端在写的
    时候就记下了（树可能早就不在了、exe 可能被重新建过，那时再去问那棵树，问到的是今天的它）；
  * 缺的那几格才去问那棵树自己的 git（老读数一条都没有这几格）：`git --no-optional-locks -C <tree>`
    （连 index 都不刷新）。问不到就如实说问不到 —— 不猜，也不拿当下这台机器的 HEAD 顶替。

「这份文件没记 head / dirty，所以看到的是那棵树**今天**的样子」这句话是**有条件的**：文件里记了
那两格就不再出现（一份自带身份的读数不该再带着一句「这是猜的」），缺哪一格就点名哪一格。

identity_line 是**每一段输出的第一行**（#run_id tier tree@commit exe + 括号里身份那几格）。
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
    header_flag,
    header_int,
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


#: 文件里记了的那几格 -> 身份里的哪一格（**优先文件**：它是那一次的答案）。
IDENTITY_FILE_CELLS = (("head", "commit"), ("branch", "branch"), ("dirty", "dirty"))


def _file_identity_cells(header):
    """这份读数**自己记着**的身份那几格 -> {身份里的名字: 值}（没记的不出现）。"""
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
    """一趟读数的身份：run_id / tier / exe / tree / commit / branch / 脏不脏 / 哪一份字节。**从不猜**。

    **文件记着的就用文件里的**（那是那一次的答案）；缺的那几格才去问那棵树自己的 git —— 那是老读数
    唯一的路，也是「问不到就如实说问不到」的那条路。
    """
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
        #   哪一份**字节**被量了（文件里记着的那一份摘要；老读数没有这一格 => None，不猜）。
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
    #   只有**文件没记**的那几格才去问那棵树：那是一句「问不到就如实说问不到」的退路，
    #   不是身份的来源（问到的是那棵树今天的名字，不是这份读数那一次的名字）。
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
    """一段输出的**第一行**：#run_id tier tree@commit exe，后面括号里带上身份那几格。

    身份字段（tree / commit / exe / run_id / tier / 模块名 / case 全名 / reason / 摘要）**永不截断**；
    会被截的只有「为什么问不到」那种注解。括号里那几格**只印这份文件真的记着的那几个**（老读数的
    第一行因此与从前逐字相同）：一份自带身份的读数于是当场就说清 exe 是哪一份**字节**、是在几核的
    机器上跑的、当时那份 exe 是不是陈旧的 —— 那三件都是**读**来的，不是问今天的机器问出来的。
    """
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
