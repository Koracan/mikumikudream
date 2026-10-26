#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""削过（票 09）：原来 12 条判三件事，其中一件不是事实——「两个视口入口把 --preview 那一行帮助逐字渲染成
时间轴那一族的同一行」判的是帮助页的措辞（合法改写就红，而"这个入口声明了 --preview"由 test_87 的两向
对账判），整族删掉。剩下两件各收成一条：同一份视口脚本在两个合法预览下每一面读的都是这一次要的模式
（含两次的世界起点不同），与一个不在合法值里的名字被具名拒绝、什么都没做；两条都把自己的反证带在
同一条用例里（喂另一臂的读数 / 少点一个合法值）。要重新立逐字那一半：产品把参数表作为一格读数报出来，
那时两边比的是读数，不是渲染出来的句子。
票 21c：删了四条「判据自己那份报告里要含哪个词」（喂另一臂的读数时必须红，红里含那两个合法的预览名 / 含被抹掉的那个
值 / 含 exit_code）——红就够了，怎么说不是产品面；「两个模式各报自己的世界起点」改成由 LEGAL 逐模式对自己那一份起点
判（不再数「起点集合恰好是这两个值」）。重新立的条件：产品把拒绝 / 读数漂移的原因报成答案里的 code 格，那时判那一格。
"""

import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_lamb, require_miku  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t113-viewport-entries")
CLI = os.path.join(ROOT, "build", "mmdm.exe")

# 两个合法取值来自 session/preview_modes.h 那一份声明，不是被测代码自己造出来的
EXPORT = "export"
REAL_TIME = "real-time"
LEGAL = (EXPORT, REAL_TIME)
# 名字到世界起点的映射：期望值就是 start-frame 与 current-state 这两个起点本身
WORLD_START = {EXPORT: "start-frame", REAL_TIME: "current-state"}
BAD_NAME = "realtime"

#   这一串手势按在哪一个像素上由产品自己回答：先选一根骨，再问它投到哪个像素（select + hit:translate:0,0
#   的 pivot_screen）。写死一个像素在"只点标记"之后就跟不上动作把关节挪到哪去了。
SCRIPT_BONE = 2  # センター
SCRIPT_KINDS = ("pick", "drag", "keypose")
SCRIPT_LENGTH = 4

INJECTIONS = ("MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_EDIT_BYPASS")

PREVIEW_FACT = re.compile(r"\bpreview=(\S+)")
WORLD_START_FACT = re.compile(r"\bworld_start=(\S+)")
# --help 参数表那一行比名字、必填列、帮助句三样；列宽由本入口内最长的名字决定，不是含义
ROW = re.compile(r"^ {2}(?P<token>--[a-z][a-z0-9-]* <value>|--[a-z][a-z0-9-]* \(flag\))"
                 r" +(?P<state>required|optional)(?: {2}(?P<help>.*))?$")
SUMMARY_PREFIX = "[OK] gizmo dump:"


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def run_gui(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def run_cli(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing (the gizmo reading is an operator of the command line"
                                " program now); build it: mise run build" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)




def marker_pixel(tag):
    path = os.path.join(TMP, tag + "-pixel.json")
    rm(path)
    argv = ["gizmo_dump", "--output", path, "--model", require_miku(), "--motion", require_lamb(),
            "--op", "select:%d" % SCRIPT_BONE, "--op", "hit:translate:0,0"]
    proc = run_cli(*argv)
    if proc.returncode != 0 or not os.path.isfile(path):
        raise AssertionError("the pixel probe was refused: %s" % fold(text_of(proc)))
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    pivot = document["results"][-1]["handle_hit"]["pivot_screen"]
    return int(round(float(pivot[0]))), int(round(float(pivot[1])))


def viewport_script(tag="marker"):
    px, py = marker_pixel(tag)
    return ("pick:%d,%d" % (px, py),
            "drag:translate_x:world:axis:0:%d,%d:%d,%d" % (px, py, px + 100, py),
            "hit:translate:%d,%d" % (px, py),
            "keypose:\u30bb\u30f3\u30bf\u30fc:1")


def run_viewport(tag, preview):
    path = os.path.join(TMP, tag + ".json")
    rm(path)
    argv = ["gizmo_dump", "--output", path, "--model", require_miku(), "--motion", require_lamb(),
            "--preview", preview]
    for op in viewport_script(tag):
        argv += ["--op", op]
    proc = run_cli(*argv)
    document = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    return proc, document


def document_facts(document):
    if not isinstance(document, dict):
        return ("", "")
    return (str(document.get("preview") or ""), str(document.get("world_start") or ""))


def summary_line(stdout):
    for line in (stdout or "").splitlines():
        if line.startswith(SUMMARY_PREFIX):
            return line
    return ""


def summary_facts(stdout):
    line = summary_line(stdout)
    preview = PREVIEW_FACT.search(line)
    start = WORLD_START_FACT.search(line)
    return (preview.group(1) if preview else "", start.group(1) if start else "")


def op_kinds(document):
    if not isinstance(document, dict):
        return []
    return [str(result.get("kind")) for result in (document.get("results") or [])
            if isinstance(result, dict)]


def every_op_ran(document):
    problems = []
    if not isinstance(document, dict):
        return ["the JSON report did not land (there is no account of the ops at all)"]
    results = document.get("results") or []
    if len(results) != SCRIPT_LENGTH:
        problems.append("this run carries %d op results while the script has %d ops"
                        % (len(results), SCRIPT_LENGTH))
    for result in results:
        if not isinstance(result, dict) or not result.get("ok"):
            problems.append("the op %r did not run: %s"
                            % (result.get("kind") if isinstance(result, dict) else result,
                               fold(str(result.get("error") if isinstance(result, dict) else ""), 200)))
    return problems




def mode_problems(label, wanted, facts):
    problems = []
    got, start = facts
    if got != wanted:
        problems.append("%s: this run reports preview=%r while the entry was asked for %r" % (label, got, wanted))
    if start != WORLD_START[wanted]:
        problems.append("%s: the world starts at %r while the preview %r means %r"
                        % (label, start, wanted, WORLD_START[wanted]))
    return problems


def same_mode_problems(label, faces):
    problems = []
    seen = {}
    for where, facts in faces:
        if not facts[0] and not facts[1]:
            problems.append("%s: the %s carries no mode at all (neither cell)" % (label, where))
            continue
        seen.setdefault(tuple(facts), []).append(where)
    if len(seen) > 1:
        detail = "; ".join("preview/world_start=%s read by %s" % (list(facts), " / ".join(sorted(where)))
                           for facts, where in sorted(seen.items()))
        problems.append("%s: the faces disagree about which preview this run is in: %s" % (label, detail))
    return problems


def refusal_problems(label, blob, exit_code, stdout_empty, product_written, bad_name):
    problems = []
    if exit_code != 2:
        problems.append("%s: the refusal carries exit_code=%r (a refusal means nothing was done: 2)"
                        % (label, exit_code))
    for needle in (bad_name,) + LEGAL:
        if needle not in (blob or ""):
            problems.append("%s: the sentence does not name %r: %s" % (label, needle, fold(blob, 300)))
    if not stdout_empty:
        problems.append("%s: a refusal means nothing was done, yet stdout carries half a screen of output: %s"
                        % (label, fold(blob, 300)))
    if product_written:
        problems.append("%s: the refused run left a product behind (nothing was done)" % label)
    return problems


class TheSameViewportScriptInBothModesTest(unittest.TestCase):
    """一份视口脚本在两个合法预览下各跑一次：每一面（JSON 报告、收尾那一行）读的都是这一次要的那个模式，
    而且两次读到的世界起点不同（否则"两个模式"只是同一个模式的两个名字）。末尾是本条自己的反证。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.arms = {}
        for name in LEGAL:
            cls.arms[name] = run_viewport("mode-" + name, name)
        for name in LEGAL:
            proc, document = cls.arms[name]
            print("[T113] --preview %s: rc=%d json=%s line=%s"
                  % (name, proc.returncode, document_facts(document),
                     summary_facts(proc.stdout)))

    def arm(self, name):
        return self.arms[name]

    def test_every_face_of_each_run_reads_the_mode_that_run_asked_for(self):
        starts = {}
        for name in LEGAL:
            with self.subTest(preview=name):
                proc, document = self.arm(name)
                self.assertEqual(proc.returncode, 0,
                                 "the same viewport script did not run to the end under --preview %s (rc=%d): %s"
                                 % (name, proc.returncode, fold(text_of(proc))))
                problems = every_op_ran(document)
                missing = [kind for kind in SCRIPT_KINDS if kind not in op_kinds(document)]
                if missing:
                    problems.append("the run under --preview %s did not run %s (it ran %s)"
                                    % (name, missing, op_kinds(document)))
                problems += mode_problems("the JSON report of the --preview %s run" % name, name,
                                          document_facts(document))
                problems += mode_problems("the closing line of the --preview %s run" % name, name,
                                          summary_facts(proc.stdout))
                problems += same_mode_problems("the two faces of the --preview %s run" % name,
                                               (("JSON report", document_facts(document)),
                                                ("closing summary line", summary_facts(proc.stdout))))
                self.assertEqual(problems, [], "\n".join(problems))
                starts[name] = document_facts(document)[1]
        for name in LEGAL:
            with self.subTest(preview=name):
                self.assertEqual(starts[name], WORLD_START[name],
                                 "the preview %r means the world starts at %r, and that run reports %r"
                                 % (name, WORLD_START[name], starts[name]))
        self.assertEqual(len(set(starts.values())), len(starts),
                         "the two previews report the same world start %s: the two runs are not two modes"
                         % sorted(starts.values()))

        #   反证：这一条判的是"读数说它在这一个模式里"，所以把另一臂的读数喂进来必须红。
        control = mode_problems("the --preview %s run" % REAL_TIME, REAL_TIME,
                                document_facts(self.arm(REAL_TIME)[1]))
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        drifted = mode_problems("the --preview %s run" % REAL_TIME, REAL_TIME,
                                document_facts(self.arm(EXPORT)[1]))
        self.assertTrue(drifted, "a real-time run that reports the export preview is still judged as fine")
        proc, document = self.arm(REAL_TIME)
        crossed = same_mode_problems("the two faces",
                                     (("JSON report", document_facts(document)),
                                      ("closing summary line", (EXPORT, WORLD_START[EXPORT]))))
        self.assertTrue(crossed, "a closing line that names the other preview is still judged as fine")


class AnUnknownNameIsRefusedByNameTest(unittest.TestCase):
    """一个不在那一对合法值里的 --preview：拒绝要说清它拿到的是什么、合法的是哪两个，而且什么都没做。
    末尾是同一条判定函数对着改坏了的读数（少点一个合法值 / 被当成 rc=0 收下）的反证。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.product = os.path.join(TMP, "refused.json")
        rm(cls.product)
        argv = ["gizmo_dump", "--output", cls.product, "--model", require_miku(),
                "--motion", require_lamb(), "--preview", BAD_NAME]
        for op in viewport_script("refused"):
            argv += ["--op", op]
        cls.proc = run_cli(*argv)
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.left_a_product = os.path.isfile(cls.product)
        print("[T113] --preview %s: rc=%d text=%s" % (BAD_NAME, cls.proc.returncode, fold(cls.blob, 400)))

    def problems(self):
        return refusal_problems("the refused --preview name", self.blob, self.proc.returncode,
                                self.proc.stdout == "", self.left_a_product, BAD_NAME)

    def test_the_refusal_names_the_value_it_got_and_both_legal_names_and_does_nothing(self):
        problems = self.problems()
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.proc.stdout, "",
                         "a refusal means nothing was done: stdout must not carry half a screen of output: %s"
                         % fold(self.proc.stdout, 300))
        self.assertFalse(self.left_a_product,
                         "the refused run left a product behind: %s" % self.product)

        #   反证：少点一个合法值、或把"收下了"当成读数，这条判定必须红。
        for victim in LEGAL:
            with self.subTest(missing=victim):
                problems = refusal_problems("the refused --preview name",
                                            self.blob.replace(victim, "<one of them>"),
                                            self.proc.returncode, True, False, BAD_NAME)
                self.assertTrue(problems,
                                "a refusal that does not name %r is still judged as fine" % victim)
        fell_back = refusal_problems("the refused --preview name", self.blob, 0, True, True, BAD_NAME)
        self.assertTrue(fell_back, "an unknown name that was ACCEPTED (rc=0) is still judged as fine")


if __name__ == "__main__":
    unittest.main(verbosity=2)
