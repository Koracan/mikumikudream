#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""画那一帧的地方只有一个目标：画法住在哪一个目标里、谁链了画图那一套工具。

原来那一条读 src/gui 下每一份 *.cpp / *.h，逐字找九样形迹（着色器字面量、编译它的 QShaderKey、
newGraphicsPipeline、顶点布局的绑定与属性、uniform 缓冲与绑定、beginPass、drawIndexed），它们只许在
src/gui/render_core.cpp 里出现。现在那九样不再读，改判链接集合里的三件事：

  A 画法的编译单元只被一个目标编译（mmdm_gui）：同一个源被两个目标编译，就多出一份可以各自漂移的画法。
  B 链进画图那一套工具（Qt6Gui）的目标只有一个：别的目标链上它，就有了第二条画法。
  C 读到画法头文件的编译单元都属于那一个目标：第二个目标拿到这张声明，就有了一条不经过它的画法。

判不了、因此不再判的：九样形迹各自出现在哪一份文件、核心有没有持有颜色字面量（QColor::fromRgbF 那一格）、
「某一格在这份文件里出现几次」。这些都在**同一个可执行映像内部**，是编译单元之间的事；链接集合只看得见
目标这一层（谁编了哪份源、谁链了哪个库），看不见一个目标内部的第二次调用。这条覆盖的丧失写在票面里。

原来拦什么 / 现在由谁拦：
  原来：窗口里再写一段着色器、再建一条管线、核心整段搬走、核心里写一个颜色字面量、空扫面 —— 都当场
        点名 文件:行。
  现在：A/B/C 三条链接集合判据拦「第二个目标也画」「第二个目标也链 Qt6Gui」。目标内部多出一条画法这条路
        今天没有任何判据拦得住，票面登记。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import build_link_set  # noqa: E402

#: 画法的家：一份编译单元、一张声明、一个目标。
DRAWING_UNIT = "src/gui/render_core.cpp"
DRAWING_HEADER = "src/gui/render_core.h"
DRAWING_TARGET = "mmdm_gui"
DRAWING_EXE = "mmdm_gui.exe"
#: 画图那一套工具（渲染后端的那一层，顶点、管线、命令缓冲都在里面）。
DRAWING_TOOLKIT = "Qt6Gui.lib"

MIN_UNITS = 150
MIN_TARGETS = 10


def unit_problems(links, unit=DRAWING_UNIT, home=DRAWING_TARGET):
    carriers = links.compilers_of(unit)
    if carriers == [home]:
        return []
    return ["%s is compiled by %s; the one home of the way to draw is %s alone -- a second target compiling it keeps"
            " its own copy of the way to draw, and the window and the headless path can then draw differently"
            % (unit, carriers or "no target at all", home)]


def toolkit_problems(links, toolkit=DRAWING_TOOLKIT, home=DRAWING_EXE):
    carriers = links.targets_that_link(toolkit)
    if carriers == [home]:
        return []
    return ["the targets whose link line carries %s are %s; the one target that draws is %s alone -- every other"
            " target linking it has been handed the toolkit it needs to draw a frame of its own"
            % (toolkit, carriers or "none at all", home)]


def header_problems(links, header=DRAWING_HEADER, home=DRAWING_TARGET):
    problems = []
    readers = links.header_dependents(header)
    if not readers:
        problems.append("no target compiles against %s: the drawing declaration has no reader, and this criterion"
                        " would judge nothing about the second one" % header)
        return problems
    for target in readers:
        if target != home:
            problems.append("%s compiles against %s: the way to draw is declared to %s alone, so a second target"
                            " reading that declaration is a second path to it" % (target, header, home))
    return problems


class TheWayToDrawHasOneHomeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.links = build_link_set.LinkSet.read()

    def test_the_reading_covers_the_tree(self):
        self.assertGreaterEqual(len(self.links.source_surface()), MIN_UNITS,
                                "only %d compiled unit(s) are in the build graph: this reading walks almost nothing"
                                % len(self.links.source_surface()))
        self.assertGreaterEqual(len(self.links.every_target()), MIN_TARGETS,
                                "only %d target(s) are in the build graph: the link side of this reading is empty"
                                % len(self.links.every_target()))
        self.assertTrue(self.links.targets_that_link(DRAWING_TOOLKIT),
                        "not one target links %s: either the toolkit moved, or this reading reads the wrong graph"
                        " (then a green about 'only one target draws' would be empty)" % DRAWING_TOOLKIT)
        self.assertTrue(self.links.header_dependents(DRAWING_HEADER),
                        "%s is a compile dependency of no target: the drawing declaration moved, and the readings"
                        " below would be green about nothing" % DRAWING_HEADER)

    def test_the_way_to_draw_is_compiled_into_exactly_one_target(self):
        problems = unit_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_only_one_target_links_the_drawing_toolkit(self):
        problems = toolkit_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_only_the_drawing_target_compiles_against_its_header(self):
        problems = header_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T151] the way to draw: %s -> %s; %s -> %s; readers of %s: %s"
              % (DRAWING_UNIT, self.links.compilers_of(DRAWING_UNIT), DRAWING_TOOLKIT,
                 self.links.targets_that_link(DRAWING_TOOLKIT), DRAWING_HEADER,
                 self.links.header_dependents(DRAWING_HEADER)))

    def test_a_second_target_compiling_the_drawing_unit_is_red_and_named(self):
        self.assertEqual(unit_problems(self.links), [], "the control arm is red to begin with")
        doctored = self.links.with_extra_unit(DRAWING_UNIT, "mmdm_render")
        problems = unit_problems(doctored)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a second target compiling the way to draw is still green: this criterion cannot"
                                  " see the second copy")
        self.assertIn(DRAWING_UNIT, joined, joined)
        self.assertIn("mmdm_render", joined, joined)

    def test_a_second_target_linking_the_toolkit_is_red_and_named(self):
        self.assertEqual(toolkit_problems(self.links), [], "the control arm is red to begin with")
        doctored = self.links.copy()
        doctored.targets["mmdm_control.lib"]["libraries"] = (
            list(doctored.targets["mmdm_control.lib"]["libraries"]) + [DRAWING_TOOLKIT])
        problems = toolkit_problems(doctored)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a second target linking the drawing toolkit is still green")
        self.assertIn("mmdm_control", joined, joined)
        self.assertIn(DRAWING_TOOLKIT, joined, joined)

    def test_a_second_target_reading_the_drawing_header_is_red_and_named(self):
        self.assertEqual(header_problems(self.links), [], "the control arm is red to begin with")
        doctored = self.links.with_extra_include("src/session/app_session.cpp", DRAWING_HEADER)
        problems = header_problems(doctored)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a session unit compiling against the drawing header is still green")
        self.assertIn("mmdm_session", joined, joined)
        self.assertIn(DRAWING_HEADER, joined, joined)

    def test_an_empty_surface_is_red(self):
        self.assertTrue(header_problems(self.links.copy(dependencies={})),
                        "a scan where nothing reads the drawing header went green: then it judged nothing")
        self.assertTrue(toolkit_problems(self.links.copy(executables={"mmdm_gui.exe": {"kind": "executable",
                                                                                      "objects": set(),
                                                                                      "libraries": []}}),
                                         toolkit="Qt6Gui.lib"),
                        "a graph where the drawing target links nothing went green about 'only one target links the"
                        " toolkit': an absent dependency cannot pass for the single one")


if __name__ == "__main__":
    unittest.main(verbosity=2)
