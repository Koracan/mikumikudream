#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：走世界的那一段住在两个读者都链得到的一层。

共享入口只编进一个库，而烘焙库的链接闭包够得到它；同一个闭包里没有算子层、也没有会话层，并且不是靠一条规矩
记着，是图谱里一条路都没有。读数只来自构建图谱，不打开源码；反证在图上添一条链接行、再把共享入口搬进会话层，
判据都必须红并点出是谁把它带进来的。
"""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
for _path in (TESTS, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import build_link_set  # noqa: E402

WALK_UNIT = "src/eval/world_walk.cpp"
BAKE = "mmdm_bake"
UPWARD = ("mmdm_operators", "mmdm_session")
MARK = "[T151] "


def problems(links):
    found = []
    homes = links.compilers_of(WALK_UNIT)
    if len(homes) != 1:
        found.append("%s is compiled into %r, and this criterion asks for exactly one home: the entry the bake and"
                     " the export preview both call has to be one implementation, not one per reader"
                     % (WALK_UNIT, homes))
        return found
    home = homes[0]
    if home in UPWARD:
        return ["%s is compiled into %s: the shared walk lives above the bake, which is the layer it must not"
                " depend on" % (WALK_UNIT, home)]
    if build_link_set.library_file(home) not in links.library_closure(BAKE):
        found.append("%s does not reach %s, where %s lives: its link closure is %r, so the bake cannot call the"
                     " shared entry" % (BAKE, build_link_set.library_file(home), WALK_UNIT,
                                        sorted(links.library_closure(BAKE))))
    for layer in UPWARD:
        for target in (BAKE, home):
            closure = links.library_closure(target)
            if build_link_set.library_file(layer) in closure:
                found.append("%s reaches %s, brought in by %s: the walk the bake drives must not go through the"
                             " layer that holds the session, and neither may the layer the walk lives in"
                             % (target, build_link_set.library_file(layer),
                                closure[build_link_set.library_file(layer)]))
    return found


class TheBakeReachesTheWalkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.links = build_link_set.LinkSet.read()

    def test_the_bake_links_the_shared_walk_and_nothing_above_it(self):
        found = problems(self.links)
        self.assertEqual(found, [], "\n".join(found))
        home = self.links.compilers_of(WALK_UNIT)[0]
        print("%s %s lives in %s, which %s reaches; the bake's closure is %s; %d unit(s) and %d target(s) read"
              % (MARK, WALK_UNIT, home, BAKE, sorted(self.links.library_closure(BAKE)),
                 len(self.links.objects), len(self.links.every_target())))


class TheDoctoredGraphGoesRedTest(unittest.TestCase):
    """Counter-proof: the two ways this could go wrong turn it red, and the red names the library."""

    def test_a_bake_that_links_the_operator_layer_is_red(self):
        links = build_link_set.LinkSet.read().copy()
        links.targets[build_link_set.library_file(BAKE)]["libraries"].append(
            build_link_set.library_file("mmdm_operators"))
        found = problems(links)
        self.assertTrue(found, "the bake linked the operator layer and the criterion stayed green")
        self.assertIn(build_link_set.library_file("mmdm_operators"), " ".join(found))
        self.assertIn(BAKE + " reaches", " ".join(found))
        print("%s counter-proof (the bake links the operator layer): %s" % (MARK, found[0][:220]))

    def test_a_walk_that_lives_in_the_session_layer_is_red(self):
        links = build_link_set.LinkSet.read().copy()
        links.objects = {name: (dict(entry, target="mmdm_session")
                                if entry["source"].replace("\\", "/").endswith(WALK_UNIT) else entry)
                         for name, entry in links.objects.items()}
        found = problems(links)
        self.assertTrue(found, "the shared walk moved into the session layer and the criterion stayed green")
        self.assertIn(WALK_UNIT, " ".join(found))
        print("%s counter-proof (the walk lives in the session layer): %s" % (MARK, found[0][:220]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
