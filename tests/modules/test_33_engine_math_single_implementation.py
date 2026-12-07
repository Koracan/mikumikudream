#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SELF-TEST-MODULE: the build graph and the link set -- the engine maths has one home
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import build_link_set  # noqa: E402

DOUBLE_MATHS = "src/physics/physics_feasibility.cpp"
MATHS_HEADER = "src/physics/math.h"
PHYSICS_PREFIX = "src/physics/"
PHYSICS_HOME = "mmdm_physics"
MATHS_LIBRARY = build_link_set.library_file(PHYSICS_HOME)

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

    def test_a_header_nobody_reads_is_red(self):
        empty = self.links.copy(dependencies={})
        problems = reader_problems(empty, header=MATHS_HEADER)
        self.assertTrue(problems, "a header no target compiles against reads as 'one home': this criterion would be"
                                  " silent about the thing it is about")
        self.assertIn(MATHS_HEADER, "\n".join(problems), "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
