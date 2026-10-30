#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01：物理侧先长出自己的账（报告那一半）。

这一条判什么：

一、探针读得到三族报告构建次数各一格（刚体 / 关节 / 骨），以及一个不构造报告就能答出的刚体条数；这个
   条数等于产品自己在 instances 那一格报的刚体之和。
二、三格构建次数会动：有人要那一族时它大于 0，没人要时它是 0。探针要报告（--bones 默认开着，帧里带
   骨行，收尾还要刚体与关节），所以有世界的那一趟三格都大于 0；探针只读条数那一趟（--frames 0：一帧也不
   驱动，世界没有建起来）三格全 0，而刚体条数照样答得出同一个数。
三、dump 同样读得到：开着物理的那一趟里三格全 0（dump 从不问报告），而同一份读数里的 world_builds 说得出
   这一趟真的建了世界 —— 建了世界却没建报告，正是"报告被点名才建"；换成 --profile none 的那一趟（没有
   步进器、没有世界、一份报告都没建）三格全 0，而 physics_bodies 还是同一个数 —— 这就是"只读条数的那条路"。

这一条的正控与反证都在同一份判据里成对：同一个刚体条数在两趟（有世界 / 没有世界）里必须相同，三格在探针
那一趟（有人要）里必须动、在只读条数的那一趟里必须是 0。所以那些 0 不是一枚天生的 0。

不判什么：不判三格在预览里为 0 这件事（那是票 11 的 test_363）；不判条数的大小（它是资产的刚体数，由产品
另一格对账）；不读源码文本，不取钟。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

from physics_invariants_support import run_cli  # noqa: E402

TMP = tmp_root.tmp_dir("t315-physics-report-builds")

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
NO_BODIES = os.path.join(ROOT, "assets", "fixtures", "append-keys.pmx")
SUBSTEPS = 2
FRAMES = 3
BUILD_CELLS = ("bodies", "joints", "bones")


def probe(name, argv):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("physics_probe", *argv, "--output", path)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def dump(name, *argv):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--model", MODEL, "--output", path, *argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def premise(proc, data, where):
    if proc.returncode != 0 or "[FAIL]" in (proc.stdout or ""):
        raise AssertionError("%s failed (rc=%d):\n%s\n%s" % (where, proc.returncode, proc.stdout, proc.stderr))
    if data is None:
        raise AssertionError("%s wrote no --output document:\n%s" % (where, proc.stdout))


def builds_of(data, where):
    """三格构建次数（缺一格就是结论，不往下猜）。"""
    builds = (data or {}).get("report_builds")
    if not isinstance(builds, dict):
        raise AssertionError("%s: the reading carries no report_builds section (it reads %r): the three build"
                             " counts are what this criterion is about" % (where, builds))
    problems = []
    for family in BUILD_CELLS:
        value = builds.get(family)
        if not isinstance(value, int) or isinstance(value, bool):
            problems.append("%s: report_builds carries no whole number in %r (it reads %r)"
                            % (where, family, builds.get(family)))
    return builds, problems


def bodies_of(data, where, cell_name):
    value = (data or {}).get(cell_name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("%s: the reading carries no whole number in %r (it reads %r): the rigid body count"
                             " that needs no report is what this criterion is about"
                             % (where, cell_name, value))
    return value


class TheReportBuildCountsAreReadable(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.world_proc, cls.world = probe(
            "probe-with-a-world", ["--model", MODEL, "--model2", NO_BODIES, "--frames", str(FRAMES),
                                   "--substeps", str(SUBSTEPS), "--preroll", "0,0"])
        cls.count_proc, cls.count_only = probe(
            "probe-count-only", ["--model", MODEL, "--model2", NO_BODIES, "--frames", "0"])
        cls.dump_proc, cls.dump = dump("dump-with-a-world", "--scrub", "0")
        cls.none_proc, cls.no_world = dump("dump-without-a-world", "--profile", "none", "--scrub", "0")
        for tag, proc, data in (("the probe with a world", cls.world_proc, cls.world),
                                ("the probe that reads only the count", cls.count_proc, cls.count_only),
                                ("the dump with a world", cls.dump_proc, cls.dump),
                                ("the dump without a world", cls.none_proc, cls.no_world)):
            premise(proc, data, tag)

    def test_the_three_families_move_when_somebody_asks_for_them(self):
        problems = []
        builds, section = builds_of(self.world, "the probe with a world")
        problems += section
        instances = self.world.get("instances") or []
        declared = sum(instance.get("rigid_body_count") or 0 for instance in instances)
        if declared <= 0:
            problems.append("the probe's own instances section declares %r rigid bod(y/ies): this arm cannot tell"
                            " 'the bodies were built' from 'there was nothing to build'" % (declared,))
        bodies = bodies_of(self.world, "the probe with a world", "rigid_body_count")
        if bodies != declared:
            problems.append("the count that needs no report reads %r and the instances section sums to %d: the same"
                            " fact has to come out the same both ways" % (bodies, declared))
        for family, what in (("bodies", "rigid body rows"), ("joints", "joint rows"), ("bones", "bone rows")):
            if not (builds.get(family) or 0) > 0:
                problems.append("the probe with a world reads report_builds.%s=%r and its answer carries %s:"
                                " a family the reader asked for was never built"
                                % (family, builds.get(family), what))
        if not (self.world.get("frames") or [{}])[0].get("bones"):
            problems.append("the probe's frames carry no bone rows, so this arm never asked for the bone report"
                            " even though it builds one cell about it")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T315] A: probe with a world -> rigid_body_count=%r report_builds=%r (instances declare %d)"
              % (bodies, builds, declared))

    def test_the_count_only_path_builds_no_report(self):
        problems = []
        builds, section = builds_of(self.count_only, "the probe that reads only the count")
        problems += section
        for family in BUILD_CELLS:
            if builds.get(family) != 0:
                problems.append("the probe that drives no frame reads report_builds.%s=%r, expected 0: no world was"
                                " built, so no report family can have been built" % (family, builds.get(family)))
        if self.count_only.get("frames"):
            problems.append("the count-only run carries %d frame(s): it drove the world after all, so the zeros"
                            " above say nothing" % len(self.count_only["frames"]))
        declared = sum((instance.get("rigid_body_count") or 0)
                       for instance in (self.count_only.get("instances") or []))
        bodies = bodies_of(self.count_only, "the probe that reads only the count", "rigid_body_count")
        if bodies != declared or declared <= 0:
            problems.append("the count-only run reads rigid_bodies=%r and its instances section sums to %d: the"
                            " count has to be answerable with no report built at all" % (bodies, declared))
        if bodies != bodies_of(self.world, "the probe with a world", "rigid_body_count"):
            problems.append("the count reads %r on the path that builds no report and %r on the path that builds"
                            " one: the count is not a function of how much was built"
                            % (bodies, bodies_of(self.world, "the probe with a world", "rigid_body_count")))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T315] B: probe with no frame -> report_builds=%r rigid_body_count=%r" % (builds, bodies))

    def test_the_dump_reads_the_same_three_families_and_the_same_count(self):
        problems = []
        builds, section = builds_of(self.dump, "the dump with a world")
        problems += section
        none_builds, none_section = builds_of(self.no_world, "the dump without a world")
        problems += none_section
        built = self.dump.get("world_builds")
        if not isinstance(built, int) or isinstance(built, bool) or built < 1:
            problems.append("the dump with a world reads world_builds=%r, expected at least 1: this arm needs a world"
                            " that was really built, else the zeros below say nothing" % (built,))
        for family in BUILD_CELLS:
            if builds.get(family) != 0:
                problems.append("the dump with a world reads report_builds.%s=%r, expected 0: a dump asks for no"
                                " report, so a world it builds (%r time(s)) builds no %s row"
                                % (family, builds.get(family), built, family))
        for family in BUILD_CELLS:
            if none_builds.get(family) != 0:
                problems.append("the dump without a world reads report_builds.%s=%r, expected 0: there is no"
                                " stepper, so no report family can have been built"
                                % (family, none_builds.get(family)))
        world_bodies = bodies_of(self.dump, "the dump with a world", "physics_bodies")
        none_bodies = bodies_of(self.no_world, "the dump without a world", "physics_bodies")
        if world_bodies <= 0:
            problems.append("the dump with a world reads physics_bodies=%r: this arm cannot tell 'counted without"
                            " the report' from 'there was nothing to count'" % (world_bodies,))
        if world_bodies != none_bodies:
            problems.append("physics_bodies reads %r with a world and %r without one: the count has to be answerable"
                            " with no report built at all" % (world_bodies, none_bodies))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T315] C: dump with a world -> report_builds=%r world_builds=%r physics_bodies=%r; without a world"
              " -> %r / %r" % (builds, built, world_bodies, none_builds, none_bodies))


if __name__ == "__main__":
    unittest.main(verbosity=2)
