#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sha256 只有一份实现 —— 这句话分成两半判，各自判它判得动的那一半。

**Python 那一半**（tools/ + tests/ + scripts/ 下的 *.py）：判据是 tools/check_sha256_implementations.py，
它是外部程序（下面那几条用例注入第二份实现，看它红并点名 文件:行）。那一份仍按文本扫，因为它扫的不是
src/：唯一实现是 tools/hashing.py。

**C++ 那一半**（src/ 下手写的那份算法）：原来也在那个脚本里扫 src/ 下三百多份 *.cpp / *.h（找那份算法
自己的常量、那个类名、别的库的 sha256 形迹）。判据不读源码之后，那些形迹一律不读，改成链接集合里的
两件事（TheOneImplementationHasOneCompiledHomeTest）：

  A 那份实现的编译单元（src/core/sha256.cpp）只被一个目标编译（mmdm_core）。
  B 读到它声明（src/core/sha256.h）的每个目标，链接行上都有 mmdm_core 的显式一条边：实现靠链接拿到，
    不靠"某个可执行碰巧链了它"。

判不了、因此不再判的：src/ 下另一个名字手写一份同样的算法（链接期看不见一个不同名的符号），以及另一个库
的 sha256（QCryptographicHash / OpenSSL）长在哪里 —— 同一份 Qt 链接行上看不出来。同名同符号的第二份由
编译器与链接器当场拦（重复定义），不由判据拦。这处覆盖损失登记在票面上。

原来拦什么 / 现在由谁拦：
  原来：【A】未登记裸调用；【E】src/ 下第二份手写实现 / 别的库的 sha256；【B】登记数与实测不符；
        【C】登记的文件不在盘上；【D】扫面为空。
  现在：Python 面的 A / B / C / D 原样由同一个外部程序拦（它不再扫 src/）；C++ 面的"只有一份"由
        A / B 两条链接集合判据拦；'又照原样写一份'这件事在两个面上都还有形状，'换名手写一份'这处没有。
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import build_link_set  # noqa: E402

GUARD = os.path.join(ROOT, "tools", "check_sha256_implementations.py")
PY = sys.executable

BARE = "hashlib." + "sha256("

#: C++ 面：那份实现的编译单元、它的声明、它的家。
IMPLEMENTATION_UNIT = "src/core/sha256.cpp"
IMPLEMENTATION_HEADER = "src/core/sha256.h"
IMPLEMENTATION_HOME = "mmdm_core"
IMPLEMENTATION_LIBRARY = "mmdm_core.lib"

MIN_UNITS = 150
MIN_TARGETS = 10


def load_guard():
    spec = importlib.util.spec_from_file_location("sha256_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_guard(root):
    proc = subprocess.run([PY, GUARD, "--root", root], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def home_problems(links, unit=IMPLEMENTATION_UNIT, home=IMPLEMENTATION_HOME):
    carriers = links.compilers_of(unit)
    if carriers == [home]:
        return []
    return ["%s is compiled by %s; the one hand-written implementation is %s's own, and a second target compiling"
            " it keeps a copy that can drift (the linker stops a second copy of the same symbols, not a second"
            " copy of the algorithm)" % (unit, carriers or "no target at all", home)]


def link_problems(links, header=IMPLEMENTATION_HEADER, home=IMPLEMENTATION_HOME,
                  library=IMPLEMENTATION_LIBRARY):
    problems = []
    readers = links.header_dependents(header)
    if not readers:
        problems.append("no target compiles against %s: the one implementation has no reader, and this criterion"
                        " would judge nothing" % header)
    for target in readers:
        if target == home:
            continue
        linked = [os.path.basename(item).lower() for item in links.libraries_linked_by(target)]
        if library.lower() not in linked:
            problems.append("%s compiles against %s and its link line is %s: hashing reaches the one implementation"
                            " by linking %s, so that edge belongs on that line"
                            % (target, header, links.libraries_linked_by(target) or "(empty)", library))
    return problems


class Sha256SingleImplementationTest(unittest.TestCase):
    """Python 那一半：外部程序在**副本**上判，第二份实现一注入就红并点名。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "copy")
        guard = load_guard()
        self.exemptions = [dict(entry) for entry in guard.EXEMPTIONS]
        self.allowed = sorted(guard.ALWAYS_ALLOWED)
        os.makedirs(self.root, exist_ok=True)
        for rel in self.allowed + [entry["path"] for entry in self.exemptions]:
            self._copy(rel)

    def tearDown(self):
        self._tmp.cleanup()

    def _copy(self, rel):
        dst = os.path.join(self.root, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel.replace("/", os.sep)), dst)
        return dst

    def _path(self, rel):
        return os.path.join(self.root, rel.replace("/", os.sep))

    def _write(self, rel, text):
        dst = self._path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as handle:
            handle.write(text.encode("utf-8"))
        return dst

    def test_the_clean_copy_is_green_and_the_surface_is_not_empty(self):
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "the clean copy should be green (premise violated):\n" + out)
        self.assertIn("[OK]", out)
        self.assertIn("%d files hit" % (len(self.allowed) + len(self.exemptions)), out)

    def test_a_new_bare_implementation_in_tools_is_red_and_names_the_line(self):
        self._write("tools/new_helper.py",
                    "import hashlib" + chr(10) + chr(10) +
                    "def digest(blob):" + chr(10) +
                    "    return " + BARE + "blob).hexdigest()" + chr(10))
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "a new bare implementation appeared but it did not turn red:\n" + out)
        self.assertIn("[A] an unregistered raw implementation: tools/new_helper.py:4:", out,
                      "if red, it must name file:line:\n" + out)

    def test_replacing_the_bare_call_with_the_shared_helper_stays_green(self):
        self._write("tools/new_helper.py",
                    "import hashing" + chr(10) + chr(10) +
                    "def digest(blob):" + chr(10) +
                    "    return hashing.sha256_bytes(blob)" + chr(10))
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "it uses the single implementation yet was judged red (false red):\n" + out)
        self.assertNotIn("[A]", out)

    def test_an_exemption_whose_implementation_is_gone_is_red(self):
        victim = self.exemptions[0]["path"]
        with open(self._path(victim), "rb") as handle:
            original = handle.read().decode("utf-8", "replace")
        self._write(victim, original.replace(BARE, "hashing." + "sha256_bytes("))
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "the exemption's implementation is gone from the file but it did not turn red:\n" + out)
        self.assertIn("[B] an exemption entry does not match reality: %s" % victim, out,
                      "if red, it must name that registry entry:\n" + out)

    def test_an_exemption_pointing_at_a_deleted_file_is_red(self):
        victim = self.exemptions[-1]["path"]
        os.remove(self._path(victim))
        rc, out = run_guard(self.root)
        self.assertNotEqual(0, rc, "the file the exemption points at is missing but it did not turn red:\n" + out)
        self.assertIn("[C] an exemption entry points at a file that is not on the scan surface: %s" % victim, out, out)


class TheOneImplementationHasOneCompiledHomeTest(unittest.TestCase):
    """C++ 那一半：链接集合说"这份实现只被一个目标编译"，其余读者只能链它。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(build_link_set.GRAPH):
            raise AssertionError("there is no build graph at %s: the link set is the evidence and this machine has"
                                 " none (run mise run build first -- that is not a skip, it is a missing criterion)"
                                 % build_link_set.GRAPH)
        cls.links = build_link_set.LinkSet.read()

    def test_the_reading_covers_the_tree(self):
        self.assertGreaterEqual(len(self.links.source_surface()), MIN_UNITS,
                                "only %d compiled unit(s) are in the build graph: this reading is walking almost"
                                " nothing" % len(self.links.source_surface()))
        self.assertGreaterEqual(len(self.links.every_target()), MIN_TARGETS,
                                "only %d target(s) are in the build graph: the link side of this reading is empty"
                                % len(self.links.every_target()))
        self.assertIsNotNone(self.links.entry_of(IMPLEMENTATION_HOME),
                             "the library that owns the implementation is not in the build graph (%s)"
                             % sorted(self.links.every_target()))

    def test_the_implementation_is_compiled_into_exactly_one_target(self):
        problems = home_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T60] the one implementation: %s -> %s; readers of %s: %s"
              % (IMPLEMENTATION_UNIT, self.links.compilers_of(IMPLEMENTATION_UNIT), IMPLEMENTATION_HEADER,
                 self.links.header_dependents(IMPLEMENTATION_HEADER)))

    def test_every_target_that_hashes_links_the_one_library(self):
        problems = link_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_second_compiled_copy_is_red_and_named(self):
        self.assertEqual(home_problems(self.links), [], "the control arm is red to begin with")
        doctored = self.links.with_extra_unit(IMPLEMENTATION_UNIT, "mmdm_io")
        problems = home_problems(doctored)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a second target compiling the one implementation is still green: this criterion"
                                  " cannot see the second copy")
        self.assertIn(IMPLEMENTATION_UNIT, joined, joined)
        self.assertIn("mmdm_io", joined, joined)

    def test_a_hashing_target_that_drops_the_link_edge_is_red_and_named(self):
        self.assertEqual(link_problems(self.links), [], "the control arm is red to begin with")
        doctored = self.links.copy()
        doctored.targets["mmdm_session.lib"]["libraries"] = [
            item for item in doctored.targets["mmdm_session.lib"]["libraries"]
            if os.path.basename(item).lower() != IMPLEMENTATION_LIBRARY.lower()]
        problems = link_problems(doctored)
        joined = "\n".join(problems)
        self.assertTrue(problems, "a target that hashes without the link edge is still green")
        self.assertIn("mmdm_session", joined, joined)
        self.assertIn(IMPLEMENTATION_LIBRARY, joined, joined)

    def test_a_header_nobody_reads_is_red(self):
        problems = link_problems(self.links.copy(dependencies={}))
        self.assertTrue(problems, "a tree where nothing reads %s went green: then it judged nothing"
                        % IMPLEMENTATION_HEADER)
        self.assertIn(IMPLEMENTATION_HEADER, "\n".join(problems), "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
