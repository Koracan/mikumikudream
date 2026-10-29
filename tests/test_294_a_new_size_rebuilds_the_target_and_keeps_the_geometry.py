#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：尺寸一变，目标与管线各重建一次，设备与静态几何不重传；进程退出前它们被点名放下。

判的是产品自己报出来的四格（render_frame 的答案行里的 devices / targets / pipelines /
static_geometry_uploads）、答案里的那一对像素、以及退出时产品自己印的那一行 "offscreen session:
released ..." 与进程的退出码。

一、先在同一个尺寸下要两张图（那四格是 1 / 1 / 1 / 1）。
二、把视口压矮一次，再要两张图：设备与静态几何仍是 1，目标与管线各多了一个（2 / 2）。
   那两张图的尺寸必须与前面那两张不同，否则这一臂判的是"尺寸没变"。
三、关掉窗口：进程自己退，退出码 0，stdout 上那一行点名释放一次，四格与最后一张图的答案逐格相同；
   整跑没有一行 [FAIL]（退出过程里没有"资源没还回去"这类告警）。

判不了什么

- 判不了"变快了"：没有一处取钟。
- 判不了那一对像素为什么是那一对：这一格判的是"尺寸真的变了"，不是某个绝对宽度。
- 判不了"释放发生在 Qt 收尾之前"这件事的次序：那一行只说明是产品自己点名放的（它的唯一一处），
  而不是栈序；次序只有产品自己的代码说得清。
- 反证不在这里：产品和它的注入开关住在 295，同一条判定函数在那边被喂成红色。
"""
# WINDOW-MODULE: 离屏的 gpu 只在有显示的窗口进程里画得出来，而"改一次尺寸"这一臂要一扇真的窗口
#   （视口的高度由布局给）；本模块起一个真显示窗口，它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, fold  # noqa: E402
from door_support import door_script  # noqa: E402
from test_293_the_offscreen_pictures_keep_their_device import (  # noqa: E402
    CELL,
    CELLS,
    count_problems,
    counts_of,
    size_of,
)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t294-a-new-size-rebuilds-the-target")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
FRAME = 5
GPU = "gpu"
#: 把时间视图撑到这么多像素：视口让出来的那些像素就是"尺寸变了"。
TIMELINE_PIXELS = 240
RELEASE_MARK = "offscreen session: released"


def out_path(name):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, name)


def run_operator(port, name, params):
    return port.ask_json({"op": "run_operator", "operator": name, "context": "invoke",
                          "params": dict(params)})


def release_counts_of(lines):
    """退出时那一行里的四格（没有那一行 = 释放没有被点名；读到两行 = 有两处各放了一次）。"""
    found = [line.strip() for line in lines if RELEASE_MARK in line]
    if len(found) != 1:
        raise AssertionError("the process printed %d line(s) naming the release of this host's offscreen"
                             " session, expected exactly 1 (%s)"
                             % (len(found), [line for line in found] or "none at all"))
    cells = {name: int(value) for name, value in CELL.findall(found[0])}
    missing = [name for name in CELLS if name not in cells]
    if missing:
        raise AssertionError("the release line carries no %s cell; the four counts are how this criterion"
                             " reads what was held: %s" % (", ".join(missing), found[0]))
    return cells


def one_more_of(before):
    """尺寸变了以后那四格该是什么：目标与管线各多一个，设备与静态几何不动。"""
    expected = dict(before)
    expected["targets"] = int(before["targets"]) + 1
    expected["pipelines"] = int(before["pipelines"]) + 1
    return expected


def size_premise_problems(before, after):
    """这一臂的前提：两次要图的尺寸真的不同（不同才谈得上"尺寸变了"）。"""
    if tuple(before) == tuple(after):
        return ["the second pair of pictures is %r, the same size as the first pair: nothing was resized, so"
                " 'a new size rebuilds the target' is not what this run observed" % (tuple(after),)]
    return []


class ANewSizeRebuildsTheTargetAndKeepsTheGeometryTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t294-sizes", env={"QT_QPA_PLATFORM": "windows"})
        if cls.port.port is None:
            raise AssertionError("the real-display window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        loaded = cls.port.ask_json({"op": "run_script", "script": "import mmdm\n" + door_script(MODEL, MOTION)
                                    + "mmdm.invoke_operator('set_frame', frame=%d)\n" % FRAME})
        if not (loaded or {}).get("ok"):
            raise AssertionError("the fixture never got loaded, so every arm below spins on nothing: %s"
                                 % fold(str(loaded), 700))
        turned = run_operator(cls.port, "render_display", {"gizmo": "off", "grid": "off", "axes": "off"})
        if (turned or {}).get("exit_code") != 0:
            raise AssertionError("the three overlay switches could not be turned off, so each picture would"
                                 " carry the grid and the axes: %s" % fold(str(turned), 700))
        cls.first = [cls.picture("before-the-resize-%d.png" % index) for index in range(2)]
        cls.moved = run_operator(cls.port, "divider", {"panel": "timeline", "pixels": TIMELINE_PIXELS})
        cls.second = [cls.picture("after-the-resize-%d.png" % index) for index in range(2)]
        cls.closed = run_operator(cls.port, "close_window", {})
        #   等的是产品自己那一行（它只在点名释放的那一处印出来），不是一段时间。
        cls.port.wait_for_lines(lambda lines: any(RELEASE_MARK in line for line in lines))
        cls.exit_code = cls.port.proc.wait()

    @classmethod
    def tearDownClass(cls):
        port = getattr(cls, "port", None)
        if port is not None:
            port.close()

    @classmethod
    def picture(cls, name):
        path = out_path(name)
        if os.path.isfile(path):
            os.remove(path)
        answer = run_operator(cls.port, "render_frame", {"output": path, "device": GPU})
        return {"answer": answer, "path": path}

    def answered(self, label, picture):
        self.assertEqual(picture["answer"].get("exit_code"), 0,
                         "%s was not drawn at all: %s" % (label, fold(str(picture["answer"]), 700)))
        self.assertTrue(os.path.isfile(picture["path"]), "%s never landed on disk: %s"
                        % (label, picture["path"]))
        return counts_of(picture["answer"], label)

    def test_the_two_pictures_before_the_resize_are_one_of_each(self):
        problems = []
        for index, picture in enumerate(self.first):
            problems += count_problems("the picture before the resize #%d" % index,
                                       self.answered("the picture before the resize #%d" % index, picture),
                                       {"devices": 1, "targets": 1, "pipelines": 1,
                                        "static_geometry_uploads": 1})
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_resize_really_changed_the_size(self):
        self.assertEqual((self.moved or {}).get("exit_code"), 0,
                         "the divider call was refused, so nothing was resized: %s"
                         % fold(str(self.moved), 700))
        before = size_of(self.first[0]["answer"], "the last picture before the resize")
        after = size_of(self.second[0]["answer"], "the first picture after the resize")
        print("[T294] the picture size went %r -> %r" % (before, after))
        self.assertEqual(size_premise_problems(before, after), [], "\n".join(size_premise_problems(before, after)))

    def test_the_resize_builds_the_target_and_the_pipelines_again_and_nothing_else(self):
        before = counts_of(self.first[-1]["answer"], "the last picture before the resize")
        problems = []
        for index, picture in enumerate(self.second):
            after = self.answered("the picture after the resize #%d" % index, picture)
            problems += count_problems("the picture after the resize #%d" % index, after, one_more_of(before))
            print("[T294] picture after the resize #%d: %r (before the resize: %r)" % (index, after, before))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_process_ends_green_and_names_the_release_once(self):
        last = counts_of(self.second[-1]["answer"], "the last picture")
        problems = []
        if int(self.exit_code) != 0:
            problems.append("this window ended rc=%r: a process that gave its device back has nothing to fail"
                            " about at exit" % (self.exit_code,))
        released = release_counts_of(self.port.lines)
        problems += count_problems("the release line", released, last)
        fail_lines = [line for line in self.port.lines if "[FAIL]" in line]
        if fail_lines:
            problems.append("the run printed %d [FAIL] line(s) while it ended: %r"
                            % (len(fail_lines), fail_lines[:3]))
        print("[T294] released: %r (the last picture said %r), exit code %r"
              % (released, last, self.exit_code))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
