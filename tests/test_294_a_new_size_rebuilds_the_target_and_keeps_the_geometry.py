#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 08：尺寸一变，目标与管线各重建一次，设备与静态几何不重传；进程退出前它们被点名放下。

判的是产品自己报出来的四格（render_frame 的答案行里的 devices / targets / pipelines /
static_geometry_uploads）、答案里的那一对像素、以及退出时产品自己印的那一行 "offscreen session:
released ..." 与进程的退出码。

一、先在同一个尺寸下要两张图，然后把视口压矮一次，再要图 —— **要到产品自己那一格说尺寸变了为止**。
   等的是一个可判事件（下一张图自己报的 width/height 与上一张不同），不是一个时长：机器忙的时候视口
   的重建事件落得晚，原来那版"改完就假定下一张已经在新的尺寸上"会在那种时候无辜变红。
二、尺寸真的变了的那一步：目标与管线各多一个，设备与静态几何一格都不动（由 293 那条逐对规则判，
   这里只把"变了的那一步"点名出来）。
三、整串图（改尺寸之前、之中、之后）都满足那条逐对规则：同一尺寸什么都不重建。
四、关掉窗口：进程自己退，退出码 0，stdout 上那一行点名释放一次，四格与最后一张图的答案逐格相同；
   整跑没有一行 [FAIL]。

票 08 补一次（同一分支）：原来第 1 条把"改完尺寸，下一张图就是新尺寸"当成了前件。main 上一次整档在这里
红过（机器忙时视口的重建事件还没落地），那是判据的缺陷（test-disciplines §0.2 / §3），不是产品的缺陷。
现在等产品自报的那一格；等不到就一直要下一张图（每个请求是一个事件），由 runner 的停滞检测收走。
这一趟同时暴露了产品的一个真缺陷：目标放下再建可能拿到同一个地址，于是"指针没变"把管线留在上一对里
（读数会读到 targets 动了、pipelines 没动）。那不是时序问题，是身份问题，修在
src/gpu_render/offscreen_frame.cpp 的那一对号上，判据这边把"尺寸变了就该各多一个"照实判。

判不了什么

- 判不了"变快了"：没有一处取钟，也没有一处把时长交给超时参数。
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
    one_more_of,
    out_path,
    pictures_until_the_size_changes,
    reading_of,
    run_operator,
    run_problems,
    step_problems,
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
        cls.before = [reading_of(cls.port, out_path("before-the-resize-%d.png" % index),
                                 "the picture before the resize #%d" % index) for index in range(2)]
        cls.moved = run_operator(cls.port, "divider", {"panel": "timeline", "pixels": TIMELINE_PIXELS})
        #   等的是产品自己那一格：要到"下一张图报的尺寸与上一张不同"为止。整段路上要的每一张都留下 ——
        #   它们各自那一对相邻关系也要满足"同一尺寸什么都不重建"。
        cls.after = pictures_until_the_size_changes(cls.port, cls.before[-1]["size"],
                                                    "the picture after the resize")
        cls.after.append(reading_of(cls.port, out_path("after-the-resize-%d.png" % len(cls.after)),
                                    "the picture after the resize #%d" % len(cls.after)))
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
    def the_step_that_changed_the_size(cls):
        """整串图里第一对"尺寸不同"的相邻两张：(前一张, 后一张)。"""
        sequence = cls.before + cls.after
        for before, after in zip(sequence, sequence[1:]):
            if tuple(before["size"]) != tuple(after["size"]):
                return before, after
        raise AssertionError("no step of this run changed the size at all (%r): the divider did not move the"
                             " viewport, so 'a new size rebuilds the target' has no premise to stand on"
                             % ([picture["size"] for picture in sequence],))

    def test_the_resize_really_changed_the_size(self):
        self.assertEqual((self.moved or {}).get("exit_code"), 0,
                         "the divider call was refused, so nothing was resized: %s"
                         % fold(str(self.moved), 700))
        before, after = self.the_step_that_changed_the_size()
        print("[T294] the picture size went %r -> %r (%d picture(s) were taken after the divider)"
              % (before["size"], after["size"], len(self.after)))
        self.assertNotEqual(tuple(before["size"]), tuple(after["size"]),
                          "the two pictures are the same size: nothing was resized")

    def test_the_resize_builds_the_target_and_the_pipelines_again_and_nothing_else(self):
        before, after = self.the_step_that_changed_the_size()
        problems = step_problems(after["label"], before, after)
        print("[T294] that step: %r -> %r (expected %r)"
              % (before["counts"], after["counts"], one_more_of(before["counts"])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_picture_of_one_size_after_the_resize_rebuilds_nothing(self):
        before, after = self.the_step_that_changed_the_size()
        problems = count_problems(after["label"], after["counts"], one_more_of(before["counts"]))
        for earlier, later in zip(self.after, self.after[1:]):
            problems += step_problems(later["label"], earlier, later)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_whole_run_follows_the_two_rules(self):
        problems = run_problems(self.before + self.after)
        print("[T294] sizes: %r" % ([picture["size"] for picture in self.before + self.after],))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_process_ends_green_and_names_the_release_once(self):
        last = self.after[-1]
        problems = []
        if int(self.exit_code) != 0:
            problems.append("this window ended rc=%r: a process that gave its device back has nothing to fail"
                            " about at exit" % (self.exit_code,))
        released = release_counts_of(self.port.lines)
        problems += count_problems("the release line", released, last["counts"])
        fail_lines = [line for line in self.port.lines if "[FAIL]" in line]
        if fail_lines:
            problems.append("the run printed %d [FAIL] line(s) while it ended: %r"
                            % (len(fail_lines), fail_lines[:3]))
        print("[T294] released: %r (the last picture said %r), exit code %r"
              % (released, last["counts"], self.exit_code))
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
