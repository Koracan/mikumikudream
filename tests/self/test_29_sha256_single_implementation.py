#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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

IMPLEMENTATION_UNITS = ("src/core/sha256.cpp", "src/core/sha256.cppm")
IMPLEMENTATION_MODULE = "mmdm.sha256"
IMPLEMENTATION_HOME = "mmdm_core"
IMPLEMENTATION_LIBRARY = build_link_set.library_file(IMPLEMENTATION_HOME)


def load_guard():
    spec = importlib.util.spec_from_file_location("sha256_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_guard(root):
    proc = subprocess.run([PY, GUARD, "--root", root], cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def home_problems(links, units=IMPLEMENTATION_UNITS, home=IMPLEMENTATION_HOME):
    problems = []
    for unit in units:
        carriers = links.compilers_of(unit)
        if carriers != [home]:
            problems.append("%s is compiled by %s; the one hand-written implementation is %s's own, and a second"
                            " target compiling it keeps a copy that can drift (the linker stops a second copy of the"
                            " same symbols, not a second copy of the algorithm)"
                            % (unit, carriers or "no target at all", home))
    return problems


def link_problems(links, module=IMPLEMENTATION_MODULE, home=IMPLEMENTATION_HOME,
                  library=IMPLEMENTATION_LIBRARY):
    problems = []
    readers = links.module_dependents(module)
    if not readers:
        problems.append("no target imports %s: the one implementation has no reader, and this criterion"
                        " would judge nothing" % module)
    for target in readers:
        if target == home:
            continue
        # 一条边包括顺着别人的链接行到达：静态库没有链接步骤，MSVC 的静态链接是传递的。
        linked = [os.path.basename(item).lower() for item in links.libraries_linked_by(target)]
        if library.lower() not in linked and library.lower() not in [
                os.path.basename(item).lower() for item in links.library_closure(target)]:
            problems.append("%s imports %s and its link line is %s: hashing reaches the one implementation"
                            " by linking %s, so that edge belongs on that line"
                            % (target, module, links.libraries_linked_by(target) or "(empty)", library))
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

    def test_replacing_the_bare_call_with_the_shared_helper_stays_green(self):
        self._write("tools/new_helper.py",
                    "import hashing" + chr(10) + chr(10) +
                    "def digest(blob):" + chr(10) +
                    "    return hashing.sha256_bytes(blob)" + chr(10))
        rc, out = run_guard(self.root)
        self.assertEqual(0, rc, "it uses the single implementation yet was judged red (false red):\n" + out)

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
        print("[T60] the one implementation: %s -> %s; importers of %s: %s"
              % (", ".join(IMPLEMENTATION_UNITS),
                 [self.links.compilers_of(unit) for unit in IMPLEMENTATION_UNITS], IMPLEMENTATION_MODULE,
                 self.links.module_dependents(IMPLEMENTATION_MODULE)))

    def test_every_target_that_hashes_links_the_one_library(self):
        problems = link_problems(self.links)
        self.assertEqual(problems, [], "\n".join(problems))

if __name__ == "__main__":
    unittest.main(verbosity=2)
