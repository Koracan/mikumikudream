#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""引擎数学只有一份：它被哪一个目标编译、读到它的目标只能靠链接拿到它。

原来那一条读 src/ 下每一份 *.cpp / *.h，逐字找四族算式的形迹（btQuaternion(btVector3(1.0f,...) 那个
基底、const double r[xyz][9] + 两次 mat_mul、转置取元 (k%3)*3+(k/3) 配 std::atan2、四元数到矩阵的
out[0] = 1.0 - (yy + zz)），注册点之外出现一次就红。现在这四族的写法不再读，改判链接集合里的三件事：

  A 双精度那一份的编译单元只被一个目标编译（mmdm_physics）。
  B src/physics 下每一份源码都只有一个编译它的目标 —— 同一个源被两个目标编译，树里就有两份可以各自
    漂移的实现（本仓真的发生过：src/cli/api_json.cpp 今天被三个目标编译）。
  C 读到引擎数学头文件的每一个目标，链接行上都有那个库的显式一条边：头文件是 inline 的，每个读到它的
    编译单元都会编出一份副本，所以「它有一个家」这句话在这里只能这么判 —— 一份声明文件加一条显式的边。

判不了、因此不再判的：那四族算式在源码里的具体写法（乘积次序、取哪些元素、atan2 的符号），以及有人换一个
名字手写一份同样的算式。链接期看不见一个不同名的符号；同名同符号的第二份由编译器与链接器当场拦下
（重复定义），不由判据拦。算式本身对不对由物理那几条行为判据判。

原来拦什么 / 现在由谁拦：
  原来：src/ 全树逐字找上面那些形迹，第二份实现落在任何一处都点名 文件:行。
  现在：compilers_of / header_dependents + targets_that_link（链接集合）拦「同一份实现被第二个目标编译」
        与「读到它的目标没有那条链接边」；不同名的手写副本这里判不了，票面登记了这处损失。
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

#: 双精度那一份算式住在这里，家只有一个库。
DOUBLE_MATHS = "src/physics/physics_feasibility.cpp"
MATHS_HEADER = "src/physics/math.h"
PHYSICS_PREFIX = "src/physics/"
PHYSICS_HOME = "mmdm_physics"
MATHS_LIBRARY = "mmdm_physics.lib"

#: 这条判据真的读了东西的下限（这一跑读了 400 多个编译单元、十来二十个目标）。
MIN_UNITS = 150
MIN_TARGETS = 10
MIN_MODULE_UNITS = 5


def home_problems(links, unit=DOUBLE_MATHS, home=PHYSICS_HOME):
    problems = []
    carriers = links.compilers_of(unit)
    if carriers != [home]:
        problems.append("%s is compiled by %s; the one home of this maths is %s alone (two compiled copies of one"
                        " implementation can drift apart, and nothing in the tree says which one the product runs)"
                        % (unit, carriers or "no target at all", home))
    return problems


def module_problems(links, prefix=PHYSICS_PREFIX, home=PHYSICS_HOME, floor=MIN_MODULE_UNITS):
    problems = []
    units = [unit for unit in links.source_surface()
             if build_link_set.relative(unit).lower().startswith(prefix)]
    if len(units) < floor:
        problems.append("only %d unit(s) under %s were read (this reading expects at least %d): the module stopped"
                        " being built, and this criterion would then judge an empty set" % (len(units), prefix, floor))
    for unit in sorted(units):
        carriers = links.compilers_of(build_link_set.relative(unit))
        if carriers != [home]:
            problems.append("%s is compiled by %s: every source under %s is the %s library's own, and a second"
                            " target compiling it keeps a copy that can drift" % (unit, carriers or "no target at all",
                                                                                prefix, home))
    return problems


def reader_problems(links, header=MATHS_HEADER, home=PHYSICS_HOME, library=MATHS_LIBRARY):
    problems = []
    readers = links.header_dependents(header)
    if not readers:
        problems.append("no target compiles against %s at all: the one implementation has no reader, and this"
                        " criterion would judge nothing" % header)
    for target in readers:
        if target == home:
            continue
        linked = [os.path.basename(item).lower() for item in links.libraries_linked_by(target)]
        if library.lower() not in linked:
            problems.append("%s compiles against %s and its link line is %s: the maths is reached by linking %s, so"
                            " that edge has to be declared there (an executable that happens to link it for another"
                            " reason is not a declaration)" % (target, header,
                                                               links.libraries_linked_by(target) or "(empty)",
                                                               library))
    return problems


class EngineMathHasOneHomeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.links = build_link_set.LinkSet.read()

    def test_the_reading_covers_the_tree(self):
        self.assertGreaterEqual(len(self.links.source_surface()), MIN_UNITS,
                                "only %d compiled unit(s) are in the build graph: this reading is walking almost"
                                " nothing" % len(self.links.source_surface()))
        self.assertGreaterEqual(len(self.links.every_target()), MIN_TARGETS,
                                "only %d target(s) are in the build graph: the link side of this reading is empty"
                                % len(self.links.every_target()))
        self.assertIsNotNone(self.links.entry_of(PHYSICS_HOME),
                             "the physics library is not in the build graph: this reading would judge a tree that"
                             " does not hold it (%s)" % sorted(self.links.every_target()))
        self.assertTrue(self.links.header_dependents(MATHS_HEADER),
                        "%s is a compile dependency of no target: the header moved, and the link-side criterion"
                        " below would be green about nothing" % MATHS_HEADER)

    def test_the_double_maths_has_exactly_one_compiled_home(self):
        problems = home_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_physics_source_has_exactly_one_compiled_home(self):
        problems = module_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_reader_of_the_maths_header_links_its_home(self):
        problems = reader_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T81] the maths homes: %s -> %s, %s -> %s; readers of %s: %s"
              % (DOUBLE_MATHS, self.links.compilers_of(DOUBLE_MATHS), PHYSICS_PREFIX, PHYSICS_HOME,
                 MATHS_HEADER, self.links.header_dependents(MATHS_HEADER)))

    def test_a_second_compiled_copy_of_the_maths_is_red_and_named(self):
        self.assertEqual(home_problems(self.links), [], "the control arm is red to begin with")
        doctored = self.links.with_extra_unit(DOUBLE_MATHS, "mmdm_report")
        problems = home_problems(doctored)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a second target compiling the one implementation is still green: this criterion"
                                  " cannot see two copies of it")
        self.assertIn(DOUBLE_MATHS, joined, joined)
        self.assertIn("mmdm_report", joined, joined)

    def test_a_physics_source_compiled_into_another_target_is_red_and_named(self):
        self.assertEqual(module_problems(self.links), [], "the control arm is red to begin with")
        doctored = self.links.with_extra_unit("src/physics/physics_driver.cpp", "mmdm_gui")
        problems = module_problems(doctored)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a physics source compiled into the window layer is still green")
        self.assertIn("physics_driver.cpp", joined, joined)
        self.assertIn("mmdm_gui", joined, joined)

    def test_a_reader_that_drops_the_link_edge_is_red_and_named(self):
        self.assertEqual(reader_problems(self.links), [], "the control arm is red to begin with")
        doctored = self.links.copy()
        doctored.targets["mmdm_report.lib"]["libraries"] = [
            item for item in doctored.targets["mmdm_report.lib"]["libraries"]
            if os.path.basename(item).lower() != MATHS_LIBRARY.lower()]
        problems = reader_problems(doctored)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a reader of the maths header without the link edge is still green")
        self.assertIn("mmdm_report", joined, joined)
        self.assertIn(MATHS_LIBRARY, joined, joined)

    def test_a_header_nobody_reads_is_red(self):
        empty = self.links.copy(dependencies={})
        problems = reader_problems(empty, header=MATHS_HEADER)
        self.assertTrue(problems, "a header no target compiles against reads as 'one home': this criterion would be"
                                  " silent about the thing it is about")
        self.assertIn(MATHS_HEADER, "\n".join(problems), "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
