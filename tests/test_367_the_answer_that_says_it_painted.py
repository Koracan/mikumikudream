#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""test_366 那个正控的反证：读数被改成"打开就交过一批"时它必红并点名，而两臂画出来的是同一批字节。

两条臂，各是一条窗口进程（同一份夹具、同一个导出预览）：
  * 先空着那一条：打开夹具（一次请求）→ 读控件 → 点名外观（另一次请求）→ 读控件。
  * 同一条请求那条：打开夹具与点名外观写在同一次脚本请求里 → 读控件。

判两件事：
  一、正控会红，而且红在该红的那一格：把"先空着"那条臂在点名之前的那份读数换成同一扇窗口在点名之后
     交出来的那一份（identity / instances / 交画面那一格都换成真值），交给 test_366 的同一个判定函数 ——
     它必须红，并且红里点着那份读数的 identity。这不是弱化：坏法由产品自己的两份真读数拼出来
     （先空着那一份 + 点名之后那一份），不是本文件凭空造的字符串。
  二、反证没有换掉画的是什么：两条臂点名之后手里那批的 identity 与 batch_sha256 相同，各自那张
     render_frame 图的字节也相同（答案里报的 sha256 与盘上那份逐位一致）。改的只是"什么时候画"。

那两张图固定在产品自己的 cpu 渲染器上（--device cpu）：两个独立进程的 gpu 光栅化在三角形边缘一个
像素的覆盖判定上不保证相同（D3D11 上量到过 702x529 里一点之差，而 identity 与 batch_sha256 一直相同），
所以跨进程的 gpu 像素逐字节相同不是这一版的事实，是各机器驱动的多边形规则；cpu 那一份同一份输入逐
字节相同（test_152 已判同一份命令两趟）。这条不判、也不许用像素容差去判跨进程的 gpu 像素：一个像素的
容差会把真差异一起吃掉。

反证的坏法是内存里的一次替换（不碰产品、不碰盘上的源码）：产品里没有开关能把那条旧路放回来，也不许有。
不取钟、不 sleep、不轮询。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, run_code        # noqa: E402
from door_support import door_script                   # noqa: E402
from test_366_the_window_paints_nothing_until_the_appearance_is_named import (  # noqa: E402
    BEAT_HANDOVERS_CELL, DRIVEN_HANDOVERS_CELL, NAME_THE_APPEARANCE, VIEWPORT_CELL,
    nothing_moved_before_the_naming_problems, the_session_is_in_the_viewport_problems)

import hashing                                         # noqa: E402
import tmp_root                                        # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t367-the-answer-that-says-it-painted")

DISPLAY_PLATFORM = "windows"
WIDGETS_OP = "widgets"
EXPORT = "export"
SCREENSHOT = "screenshot"
RENDER = "render_frame"
SHOT_MARKER = "SHOT"
#: 那两张要比字节的图钉在这个渲染器上：跨进程逐字节相同只有 cpu 光栅化承诺得了（见模块头）。
PINNED_DEVICE = "cpu"
RENDERER_FIELD = re.compile(r'renderer="([^"]*)"')
RENDER_FACTS = re.compile(r'path="(?P<path>[^"]*)" bytes=(?P<bytes>\d+) sha256=(?P<sha256>[0-9a-f]+)')
SHOT_SCRIPT = ("import json\n"
               "import mmdm\n"
               "print('%s', json.dumps(mmdm.invoke_operator('%s', path=%%r)['data'], sort_keys=True))\n"
               % (SHOT_MARKER, SCREENSHOT))
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
#   反证那一份读数取自哪一帧（夹具是 0..40）：只要不是开完夹具时那一帧，它手里就是另一批字节。
OTHER_FRAME = 5


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def renderer_of(answer):
    """那一条 [OK] render_frame 行点名的渲染器（没有那一行 = 空串）。"""
    for line in str((answer or {}).get("text") or "").splitlines():
        body = line.strip()
        if body.startswith("[OK] render_frame:"):
            found = RENDERER_FIELD.search(body)
            return found.group(1) if found else ""
    return ""


def opening_the_fixture_in_the_export_preview():
    return door_script(MODEL, MOTION) + "mmdm.invoke_operator('set_preview', name=%r)['data']\n" % EXPORT


def said_it_painted_another_frame(before, other):
    """那一份读数被改成"它手里是另一帧的那一批"：点在这一格里放同一扇窗口在另一帧上的真读数。"""
    doctored = dict(before)
    doctored[VIEWPORT_CELL] = dict(other.get(VIEWPORT_CELL) or {})
    doctored[DRIVEN_HANDOVERS_CELL] = int(other.get(DRIVEN_HANDOVERS_CELL) or 0)
    doctored[BEAT_HANDOVERS_CELL] = int(other.get(BEAT_HANDOVERS_CELL) or 0)
    return doctored


class TheAnswerThatSaysItPaintedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.split_arm = Port(label="t367-split", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        cls.one_step_arm = Port(label="t367-one-step", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        for port, name in ((cls.split_arm, "the arm that opens the fixture first"),
                           (cls.one_step_arm, "the arm that names the appearance in the same request")):
            if port.port is None:
                raise AssertionError("%s opened no control port at all: %s" % (name, fold("\n".join(port.lines))))
        cls.run_script(cls.split_arm, opening_the_fixture_in_the_export_preview())
        cls.before_anything = cls.widgets(cls.split_arm)
        cls.run_script(cls.split_arm, NAME_THE_APPEARANCE + "\n")
        cls.after_the_naming = cls.widgets(cls.split_arm)
        cls.run_script(cls.one_step_arm, opening_the_fixture_in_the_export_preview()
                       + NAME_THE_APPEARANCE + "\n")
        cls.one_step_after = cls.widgets(cls.one_step_arm)
        cls.split_picture = cls.picture(cls.split_arm, os.path.join(TMP, "split-frame.png"))
        cls.one_step_picture = cls.picture(cls.one_step_arm, os.path.join(TMP, "one-step-frame.png"))
        cls.split_shot = cls.press(cls.split_arm, os.path.join(TMP, "split-window.png"))
        cls.one_step_shot = cls.press(cls.one_step_arm, os.path.join(TMP, "one-step-window.png"))
        #   同一扇窗口在另一帧上的那一份真读数：反证就由它与开完夹具那一份拼出来（坏法不凭空造字符串）。
        cls.run_script(cls.split_arm, "mmdm.invoke_operator('set_frame', frame=%d)['data']\n" % OTHER_FRAME)
        cls.other_frame = cls.widgets(cls.split_arm)

    @classmethod
    def tearDownClass(cls):
        for port in (getattr(cls, "split_arm", None), getattr(cls, "one_step_arm", None)):
            if port is not None:
                port.close()

    @classmethod
    def run_script(cls, port, code):
        answer = run_code(port.port, "import mmdm\n" + code)
        if answer.get("status") != "ok":
            raise AssertionError("a script did not run on this window: %s" % fold(json.dumps(answer)))
        return answer

    @classmethod
    def widgets(cls, port):
        answer = run_code(port.port, "import mmdm\nresult['answer'] = mmdm.invoke_operator(%r)\n" % WIDGETS_OP)
        block = ((answer.get("result") or {}).get("answer") or {}).get("data")
        return block if isinstance(block, dict) else {}

    @classmethod
    def picture(cls, port, path):
        if os.path.isfile(path):
            os.remove(path)
        answer = run_operator(port, RENDER, {"output": path, "device": PINNED_DEVICE})
        #   图那一份自报在答案自己那一行里：路径、字节数、sha256 都是产品自己说的。
        found = RENDER_FACTS.search(answer.get("text") or "")
        first = {"path": found.group("path"), "bytes": int(found.group("bytes")),
                 "sha256": found.group("sha256")} if found is not None else {}
        record = {"path": path, "reported": str(first.get("sha256") or ""), "reported_bytes": first.get("bytes"),
                  "renderer": renderer_of(answer),
                  "on_disk": hashing.sha256_file(path) if os.path.isfile(path) else "",
                  "size": os.path.getsize(path) if os.path.isfile(path) else -1}
        print("[T367] render_frame on %s (asked for --device %s): renderer=%r reported sha256=%s bytes=%s;"
              " on disk sha256=%s (%s bytes)"
              % (os.path.basename(path), PINNED_DEVICE, record["renderer"], record["reported"],
                 record["reported_bytes"], record["on_disk"], record["size"]))
        return record

    @classmethod
    def press(cls, port, path):
        if os.path.isfile(path):
            os.remove(path)
        answer = run_code(port.port, "import mmdm\n" + SHOT_SCRIPT % path)
        reported = {}
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(SHOT_MARKER + " "):
                reported = json.loads(line[len(SHOT_MARKER) + 1:])
        record = {"path": path, "reported": reported}
        record["on_disk"] = hashing.sha256_file(path) if os.path.isfile(path) else ""
        print("[T367] shutter on %s: reported sha256=%s; on disk sha256=%s"
              % (os.path.basename(path), reported.get("sha256"), record["on_disk"]))
        return record

    def test_a_reading_of_another_frame_turns_the_naming_criterion_red(self):
        control = the_session_is_in_the_viewport_problems("the window the fixture was opened on",
                                                          self.before_anything)
        control += nothing_moved_before_the_naming_problems("the control arm", self.before_anything,
                                                            self.before_anything)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % "\n".join(control))
        doctored = said_it_painted_another_frame(self.before_anything, self.other_frame)
        problems = nothing_moved_before_the_naming_problems("the window whose reading says it holds another"
                                                            " frame's batch", doctored, self.before_anything)
        self.assertTrue(problems, "two readings that name two different batches are still judged as 'nothing"
                                  " moved' => this criterion spins on nothing")
        named = str((doctored.get(VIEWPORT_CELL) or {}).get("identity") or "")
        self.assertTrue(named, "the doctored reading carries no batch identity to name: %s"
                               % json.dumps(doctored.get(VIEWPORT_CELL) or {}, sort_keys=True))
        self.assertIn(named, "\n".join(problems),
                      "the counter-proof went red but did not name the batch it found: %s" % "\n".join(problems))
        starved = dict(self.before_anything)
        starved[VIEWPORT_CELL] = dict(self.before_anything.get(VIEWPORT_CELL) or {})
        starved[VIEWPORT_CELL]["instances"] = 0
        problems = the_session_is_in_the_viewport_problems("the window whose reading says it holds nothing",
                                                           starved)
        self.assertTrue(problems, "a reading that says the window holds no instance of the fixture is still"
                                  " judged as fine: %s" % json.dumps(starved, sort_keys=True))
        self.assertIn("instances", " ".join(problems))
        print("[T367] counter-proof arm: red as it must be -- %s" % "\n".join(problems))

    def test_the_two_arms_draw_the_same_bytes(self):
        left = self.after_the_naming.get(VIEWPORT_CELL) or {}
        right = self.one_step_after.get(VIEWPORT_CELL) or {}
        self.assertEqual(str(left.get("identity") or ""), str(right.get("identity") or ""),
                         "the two arms hold two different batches after naming the appearance (%r vs %r)"
                         % (left.get("identity"), right.get("identity")))
        self.assertEqual(str(left.get("batch_sha256") or ""), str(right.get("batch_sha256") or ""),
                         "the two arms hold the same identity but not the same bytes (%r vs %r)"
                         % (left.get("batch_sha256"), right.get("batch_sha256")))
        for label, picture in (("the arm that sat empty first", self.split_picture),
                               ("the arm that named the appearance in the same request", self.one_step_picture)):
            self.assertTrue(picture["on_disk"], "%s wrote no picture at all (%s)" % (label, picture["path"]))
            #   前提：这两个字节只有 cpu 光栅化承诺得了。落回 gpu 时这一条先红，而不是等下面那条
            #   在三角形边缘上偶发地红（一次白的绿会让人以为跨进程的 gpu 像素是保证得了的）。
            self.assertEqual(picture["renderer"], PINNED_DEVICE,
                             "%s' answer names the renderer %r and this arm asks for %r: the byte comparison"
                             " below is only a promise on cpu rasterisation (two independent processes' gpu"
                             " edge coverage is the driver's polygon rule, not this version's fact)"
                             % (label, picture["renderer"], PINNED_DEVICE))
            self.assertEqual(picture["reported"], picture["on_disk"],
                             "%s' answer reports %r while the bytes on disk are %r"
                             % (label, picture["reported"], picture["on_disk"]))
            self.assertEqual(picture["reported_bytes"], picture["size"],
                             "%s' answer reports %r byte(s) while the file is %d byte(s)"
                             % (label, picture["reported_bytes"], picture["size"]))
        self.assertEqual(self.split_picture["on_disk"], self.one_step_picture["on_disk"],
                         "the two arms drew two different pictures (%s vs %s): the counter-proof changed what"
                         " the product draws, not just when"
                         % (self.split_picture["path"], self.one_step_picture["path"]))
        for label, shot in (("the arm that sat empty first", self.split_shot),
                            ("the arm that named the appearance in the same request", self.one_step_shot)):
            self.assertTrue(shot["on_disk"], "%s' shutter wrote nothing at all (%s)" % (label, shot["path"]))
            self.assertEqual(str((shot.get("reported") or {}).get("sha256") or ""), shot["on_disk"],
                             "%s' shutter answer does not report the bytes it wrote: %s"
                             % (label, json.dumps(shot.get("reported") or {}, sort_keys=True)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
