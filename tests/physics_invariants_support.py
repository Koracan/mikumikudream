#!/usr/bin/env python3
"""T77 那一族共用的**仪器与共用常量**（唯一一份）：起跑口、源码词法扫描、真资产闸、scratch 根。

拆自 tests/test_77_physics_invariants.py（2466 行）：那一族的十个判据模块各自只留自己判的那一族，
起跑口（窗口 / CLI）、词法扫描（lex_lines 那一族）、真资产闸与跨族共用的常量都收在这里 ——
一处事实一处来源，谁都不复制一份。

这个文件**不是**判据模块（没有用例、不进任何档），所以它自己不带窗口声明。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)

import tmp_root

# ---------------------------------------------------------------- 共用常量
# 这些数被**不止一族**读，所以它们跟仪器一起走（一处事实一处来源）：
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")   # 5 个关节，资产自己让其中 4 个越界
TMP = tmp_root.tmp_dir("t77-physics-invariants")


PROBE_FRAMES = 5
PROBE_SUBSTEPS = 2

#: 非有限值那一族的两份模块共用同一份夹具身份（哪颗刚体、哪根骨、那条闸门的原文）：
NONFINITE_FIXTURE = os.path.join(FIXTURES, "single-body-drop.pmx")   # body 0 = 模式 0、body 1 = 模式 1
NONFINITE_BODY = "落下物"          # 夹具里那颗 mode 1 刚体（骨表：0 全ての親 / 1 地面 / 2 落下物）
NONFINITE_BONE = 2                 # 它的宿主骨在骨表里的下标
NONFINITE_GATE_ENV = "MMDM_PHYSICS_NO_WRITEBACK_GATE"
NONFINITE_GATE_LINE = "non-finite write-back refused at frame"
NONFINITE_CHANNEL_SIZE = 8              # --output 的 frames[].bones[]: [px,py,pz, rx,ry,rz,rw, physics_driven]


# ---------------------------------------------------------------- 起跑口
def run_gui(*argv):
    """起一次窗口进程。**只读**命令逐字一样就只起一次窗口（记忆是全仓唯一一份，在
    `test_13_gui_shell` 里；票 18 第 1 项）：读数只由被测二进制与那一行 argv 决定。

    等的事件：**这个进程真的走掉了**（它的 stdout/stderr 与退出码就是读数）。它把两种结局分开：
    那一跑跑完了 / 它卡在那里不回来（那一块由 runner 那道停滞检测记未判定）。票 05：这一跑不设界，
    也没有 kwargs —— 起一次窗口的每一个前提都由 argv 与环境点名给出。"""
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT"):
        env.pop(name, None)
    key = launch_key(environment.exe, argv, env)
    if key in SAME_COMMAND:
        return SAME_COMMAND[key]
    proc = subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    if not produces_product(argv):
        SAME_COMMAND[key] = proc
    return proc


def run_cli(*argv, env=None):
    """起一次**命令行那个程序**（mmdm.exe 不链 Qt，所以它一次窗口冷启都不占）。

    参数名与它那几处具名拒绝逐字沿用从前那条窗口入口（同一个名字、同一份声明）⇒ 换的只是启动器。
    注入那三个变量由调用方点名（不给就从环境里摘掉：不许一个残留的注入悄悄改掉读数）。
    """
    environment = dict(os.environ)
    for name in ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT"):
        environment.pop(name, None)
    for name, value in (env or {}).items():
        if value is None:
            environment.pop(name, None)
        else:
            environment[name] = value
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=environment, cwd=ROOT)


def timeline_dump(name, *argv):
    """时间轴那条读数：**算子面**的一跑一次（从前它是窗口程序的一条内部入口）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--output", path, "--model", MODEL, "--motion", MOTION, *argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data

def cli_exe():
    explicit = os.environ.get("MMDM_EXE")
    fallback = os.path.join(ROOT, "build", "mmdm.exe")
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        raise AssertionError("$MMDM_EXE was given explicitly but it is not a file: %s (an explicit value that points at nothing is a red)" % explicit)
    if os.path.isfile(fallback):
        return fallback
    raise unittest.SkipTest(
        "%s is missing (this criterion has to run the physics_probe injection seam on the CLI).\n"
        "     candidates searched (in order):\n"
        "       1) $MMDM_EXE -> %s\n"
        "       2) %s -> missing\n"
        "     how to complete it: mise run build (MMDM_QT_ROOT=<Qt install root>)"
        % (fallback, "<not set>", fallback))

def probe_cli(name, argv):
    """在 fixture 上跑一次 physics_probe（不落 --output，只看 stdout）。-> CompletedProcess

    等的事件：**这个进程真的走掉了**（它的 stdout 就是读数）。票 05：不设界 —— 等不到时那一块由
    runner 那道停滞检测记未判定，不由这里写一个秒数。
    """
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([cli_exe(), "physics_probe", "--model", CHAIN, "--frames", "3", *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT)



# ---------------------------------------------------------------- 源码词法
def lex_lines(text):
    """一遍扫描，给出两份**按行对齐**的文本：(去掉注释, 去掉注释与字符串内容)。

    为什么要两份：散文出现在**字符串**里也算命中（那正是「把结论接回散文」的形状），而注释里的
    同一串不算 —— 注释的措辞由评审管，判据不判措辞。字符串里的换行要单独开一行，否则行号会错位。
    """
    no_comments = [[]]
    code_only = [[]]

    def new_line():
        no_comments.append([])
        code_only.append([])

    i, n = 0, len(text)
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if c == "\n":
            new_line()
            i += 1
            continue
        if c == "/" and nxt == "/":
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        if c == "/" and nxt == "*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            for char in text[i:end]:
                if char == "\n":
                    new_line()
            i = end
            continue
        if c == "R" and nxt == '"':
            open_at = text.find("(", i + 2)
            delim = text[i + 2:open_at] if open_at >= 0 else ""
            end = text.find(")" + delim + '"', open_at + 1) if open_at >= 0 else -1
            end = n if end < 0 else end + len(delim) + 2
            while i < end:
                char = text[i]
                no_comments[-1].append(char)
                code_only[-1].append(char)   # 原始字符串是产品文本，不算注释
                if char == "\n":
                    new_line()
                i += 1
            continue
        if c == '"' or c == "'":
            quote = c
            no_comments[-1].append(c)
            code_only[-1].append(c)
            i += 1
            while i < n:
                char = text[i]
                if char == "\\" and i + 1 < n:
                    no_comments[-1].append(text[i:i + 2])
                    code_only[-1].append("  ")
                    if text[i + 1] == "\n":
                        new_line()
                    i += 2
                    continue
                no_comments[-1].append(char)
                code_only[-1].append(char if char == quote else " ")
                i += 1
                if char == quote:
                    break
                if char == "\n":
                    new_line()
            continue
        no_comments[-1].append(c)
        code_only[-1].append(c)
        i += 1
    return ["".join(parts) for parts in no_comments], ["".join(parts) for parts in code_only]


def source_files(root):
    found = []
    for base, _dirs, names in os.walk(os.path.join(root, "src")):
        for name in names:
            if name.endswith((".cpp", ".h")):
                found.append(os.path.relpath(os.path.join(base, name), root).replace("\\", "/"))
    return sorted(found)


def load_pairs(root, rels):
    pairs = []
    for rel in rels:
        path = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            pairs.append((rel, handle.read()))
    return pairs


def patch_pairs(pairs, victim, anchor, replacement):
    """把 anchor 换成 replacement（只换一次），其余原样 —— 反证就在真实文件的文本上做。"""
    out = []
    for rel, text in pairs:
        if rel != victim:
            out.append((rel, text))
            continue
        if anchor not in text:
            raise AssertionError("the counter-evidence anchor is not in %s (the criterion has come adrift from the code): %r" % (victim, anchor))
        out.append((rel, text.replace(anchor, replacement, 1)))
    return out



# ---------------------------------------------------------------- 真资产闸
def real_asset_scene():
    """真资产那一对的**闸**（policy 模型 .dsh/tda/miku.pmx + 一次性现场动作 .dsh/tmp/bow.vmd）。

    定位 / 身份 / skip 口径的**唯一实现**是 tests/test_76_physics_hang.py 的 require_scene()
    （policy 资产缺 = 红 + 取回途径；一次性现场文件缺 = 响亮 skip）—— 这里不重抄候选表。
    每个模块自己补一句：那条 skip 在**它**那里为什么不会把判据变静音（见各模块的
    require_real_scene 包装）。
    """
    import test_76_physics_hang as t76  # noqa: PLC0415（这个模块自己会补 tools/ 到 sys.path）
    return t76.require_scene(anchor=ROOT)
