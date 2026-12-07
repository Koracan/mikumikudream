#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SELF-TEST-MODULE: tools/audit/check_sha256_implementations.py and the link set -- the one sha256 implementation
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import build_link_set  # noqa: E402

GUARD = os.path.join(ROOT, "tools", "audit", "check_sha256_implementations.py")
PY = sys.executable

BARE = "hashlib." + "sha256("

IMPLEMENTATION_UNIT = "src/core/sha256.cpp"
IMPLEMENTATION_HEADER = "src/core/sha256.h"
IMPLEMENTATION_HOME = "mmdm_core"
IMPLEMENTATION_LIBRARY = build_link_set.library_file(IMPLEMENTATION_HOME)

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
        # 一条边包括顺着别人的链接行到达：静态库没有链接步骤，MSVC 的静态链接是传递的。
        linked = [os.path.basename(item).lower() for item in links.libraries_linked_by(target)]
        if library.lower() not in linked and library.lower() not in [
                os.path.basename(item).lower() for item in links.library_closure(target)]:
            problems.append("%s compiles against %s and its link line is %s: hashing reaches the one implementation"
                            " by linking %s, so that edge belongs on that line"
                            % (target, header, links.libraries_linked_by(target) or "(empty)", library))
    return problems


class Sha256SingleImplementationTest(unittest.TestCase):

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

    def test_replacing_the_bare_call_with_the_shared_helper_stays_green(self):
        self._write("tools/new_helper.py",
                    "import hashing" + chr(10) + chr(10) +
                    "def digest(blob):" + chr(10) +
                    "    return hashing.sha256_bytes(blob)" + chr(10))
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "it uses the single implementation yet was judged red (false red):\n" + out)
        self.assertNotIn("[A]", out)

class TheOneImplementationHasOneCompiledHomeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(build_link_set.GRAPH):
            raise AssertionError("there is no build graph at %s: the link set is the evidence and this machine has"
                                 " none (run mise run build first -- that is not a skip, it is a missing criterion)"
                                 % build_link_set.GRAPH)
        cls.links = build_link_set.LinkSet.read()

    def test_the_implementation_is_compiled_into_exactly_one_target(self):
        problems = home_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T60] the one implementation: %s -> %s; readers of %s: %s"
              % (IMPLEMENTATION_UNIT, self.links.compilers_of(IMPLEMENTATION_UNIT), IMPLEMENTATION_HEADER,
                 self.links.header_dependents(IMPLEMENTATION_HEADER)))

    def test_every_target_that_hashes_links_the_one_library(self):
        problems = link_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_header_nobody_reads_is_red(self):
        problems = link_problems(self.links.copy(dependencies={}))
        self.assertTrue(problems, "a tree where nothing reads %s went green: then it judged nothing"
                        % IMPLEMENTATION_HEADER)
        self.assertIn(IMPLEMENTATION_HEADER, "\n".join(problems), "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
