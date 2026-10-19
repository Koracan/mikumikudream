#!/usr/bin/env python3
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

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
CHAIN = os.path.join(FIXTURES, "chain-hang.pmx")   # chain-hang.pmx 有 5 个关节，资产自己让其中 4 个越界
TMP = tmp_root.tmp_dir("t77-physics-invariants")


PROBE_FRAMES = 5
PROBE_SUBSTEPS = 2

NONFINITE_FIXTURE = os.path.join(FIXTURES, "single-body-drop.pmx")
NONFINITE_BODY = "落下物"          # 夹具那颗 mode 1 刚体叫 落下物（body 1 = 模式 1）；骨表 0 全ての親 / 1 地面 / 2 落下物
NONFINITE_BONE = 2
NONFINITE_GATE_ENV = "MMDM_PHYSICS_NO_WRITEBACK_GATE"
NONFINITE_GATE_LINE = "non-finite write-back refused at frame"
NONFINITE_CHANNEL_SIZE = 8              # physics_probe --output 里 frames[].bones[] 那八格：px,py,pz,rx,ry,rz,rw,physics_driven


def run_gui(*argv):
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
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([cli_exe(), "physics_probe", "--model", CHAIN, "--frames", "3", *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT)



def lex_lines(text):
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
                code_only[-1].append(char)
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
    out = []
    for rel, text in pairs:
        if rel != victim:
            out.append((rel, text))
            continue
        if anchor not in text:
            raise AssertionError("the counter-evidence anchor is not in %s (the criterion has come adrift from the code): %r" % (victim, anchor))
        out.append((rel, text.replace(anchor, replacement, 1)))
    return out



def real_asset_scene():
    import test_76_physics_hang as t76  # noqa: PLC0415（这个模块自己会补 tools/ 到 sys.path）
    return t76.require_scene(anchor=ROOT)
