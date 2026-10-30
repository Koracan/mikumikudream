#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11：物理报告被点名才建。

判什么：

一、预览重建世界时不构造刚体与关节两族。两趟 timeline dump（世界只建一次的那一趟，与"退回去再跑一遍"、
   世界建两次的那一趟）读 report_builds 的两格都是 0，而同一个读数里 world_builds 说出了这两趟各建了几次
   世界（1 与 2），physics_bodies 说得出刚体条数 —— 所以那两个 0 不是"世界根本没建起来"。
二、只读条数的路不触发骨报告：同两趟里 report_builds 三格全 0，换 --profile none（没有步进器）也是全 0。
   两趟都站在一个真的世界上面（world_builds>0），所以这一句与本票之前"没有世界所以全 0"的那条臂不是同一件事。
三、报告被点名时，读到的行就是资产声明的那几行：physics_probe 要报告的那一趟里三格构建次数大于 0，
   rigid_bodies 与 joints 的条数、次序、名字、模式、形状、宿主骨、碰撞组/掩码、四份文件值与质量，逐行等于
   inspect 对同一份资产报出的值（质量的例外只有 follow-bone：那种刚体交给 Bullet 的质量是 0，报告照实报 0）。
   inspect 是产品另一条路对同一份资产的读数，期望值不是本模块自己造的。

为什么它仍然绿（产品换一种同样正确的写法）：判的是"三族什么时候建"与"被点名时那几行等于资产"，不判缓存在
哪、用哪个标志位、行是复制还是重算；换一份同样正确的懒构建，只要没被点名时不建、被点名时那几行还是资产的
那几行，它就绿。反证在 test_364：把读数里的构建次数在内存里改坏，本模块那两条判词必红。

判不了什么：

- 判不了"内容与改前逐字相同"的全部：本模块比的是行与资产。改前那一版二进制留下的字节证据只在票的
  Report 里，不在仓里；"随世界一起建"那条注入删掉之后，同一个二进制内部也没有第二种构建时机可比了。
- 判不了被点名之后报告本身多贵（这一条不取钟、不睡、不把时长交给超时参数）。
- 判不了条数的逐类型细分（票面写明不提供）。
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

TMP = tmp_root.tmp_dir("t363-report-when-asked")

MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
NO_BODIES = os.path.join(ROOT, "assets", "fixtures", "append-keys.pmx")

BUILD_CELLS = ("bodies", "joints", "bones")
#: 世界建两次的那一趟：帧缓存关掉、快照关掉，退回第 0 帧时世界只能重建。
REBUILD = ("--scrub", "0,1,0", "--no-frame-cache", "--world-snapshots=off")
#: 世界只建一次的那一趟。
ONCE = ("--play", "0-2")


def dump(name, *argv, **kwargs):
    env = kwargs.pop("env", None)
    if kwargs:
        raise TypeError("dump got surplus keyword arguments: %r" % (kwargs,))
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("timeline_dump", "--model", MODEL, "--motion", MOTION, "--output", path, *argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def probe(name, *argv, **kwargs):
    env = kwargs.pop("env", None)
    if kwargs:
        raise TypeError("probe got surplus keyword arguments: %r" % (kwargs,))
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("physics_probe", "--output", path, *argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def inspect(path):
    proc = run_cli("inspect", "--model", path, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("inspect of %r failed (rc=%d):\n%s\n%s" % (path, proc.returncode, proc.stdout,
                                                                        proc.stderr))
    document = json.loads(proc.stdout)
    return document["models"][0]


def premise(proc, data, where):
    if proc.returncode != 0 or "[FAIL]" in (proc.stdout or ""):
        raise AssertionError("%s failed (rc=%d):\n%s\n%s" % (where, proc.returncode, proc.stdout, proc.stderr))
    if data is None:
        raise AssertionError("%s wrote no --output document:\n%s" % (where, proc.stdout))


def whole(data, name, where):
    value = (data or {}).get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("%s: the reading carries no whole number in %r (it reads %r): that cell is what this"
                             " criterion is about" % (where, name, value))
    return value


def builds_of(data, where):
    builds = (data or {}).get("report_builds")
    if not isinstance(builds, dict):
        raise AssertionError("%s: the reading carries no report_builds section (it reads %r): the three build counts"
                             " are what this criterion is about" % (where, builds))
    for family in BUILD_CELLS:
        value = builds.get(family)
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: report_builds carries no whole number in %r (it reads %r)"
                                 % (where, family, builds.get(family)))
    return builds


def the_preview_builds_no_row(entry, where):
    """一：预览（世界建起来，其中一趟建了两次）里刚体与关节两族一格都没建。"""
    data = entry["data"]
    problems = []
    builds = builds_of(data, where)
    built = (data or {}).get("world_builds")
    if not isinstance(built, int) or isinstance(built, bool):
        problems.append("%s: the reading carries no whole number in 'world_builds' (it reads %r): this arm needs to"
                        " know the world was really built before it can say the report was not" % (where, built))
        built = 0
    elif built < entry["world_builds"]:
        problems.append("%s: the world was built %d time(s) and this arm needs at least %d, so the zeros below would"
                        " be vacuous" % (where, built, entry["world_builds"]))
    bodies = whole(data, "physics_bodies", where)
    if bodies <= 0:
        problems.append("%s: the reading counts %d rigid bod(y/ies), so there was nothing for a report row to be built"
                        " from and this arm cannot tell 'built nothing' from 'had nothing to build'" % (where, bodies))
    for family in ("bodies", "joints"):
        if builds.get(family) != 0:
            problems.append("%s: report_builds.%s reads %r, expected 0: a preview asks for no report, so the world"
                            " builds no %s row even though it was built %d time(s) (%d rigid bod(y/ies) in the scene)"
                            % (where, family, builds.get(family), family, built, bodies))
    return problems


def the_count_path_builds_no_bone_row(entry, where):
    """二：只读条数的路三格全 0，骨那一族也在内。"""
    problems = []
    builds = builds_of(entry["data"], where)
    for family in BUILD_CELLS:
        if builds.get(family) != 0:
            problems.append("%s: report_builds.%s reads %r, expected 0: a reading that only wants the count asks for"
                            " no report family, the per-bone one included" % (where, family, builds.get(family)))
    return problems


class TheReportIsBuiltWhenSomebodyAsks(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arms = []
        for name, argv, expected in (("the preview of a play", ONCE, 1),
                                     ("the preview of a rewind", REBUILD, 2)):
            proc, data = dump(name.replace(" ", "-"), *argv)
            premise(proc, data, name)
            cls.arms.append({"name": name, "data": data, "world_builds": expected, "proc": proc})
        cls.asked_proc, cls.asked = probe("the-run-that-asks-for-the-report", "--model", MODEL, "--model2",
                                          NO_BODIES, "--frames", "3", "--substeps", "2", "--preroll", "0,0")
        premise(cls.asked_proc, cls.asked, "the probe that asks for the report")
        cls.no_world_proc, cls.no_world = dump("the-preview-without-physics", "--profile", "none", "--scrub", "0")
        premise(cls.no_world_proc, cls.no_world, "the preview without physics")

    def test_the_preview_builds_no_rigid_body_or_joint_row(self):
        problems = []
        for entry in self.arms:
            problems += the_preview_builds_no_row(entry, entry["name"])
        self.assertEqual(problems, [], "\n".join(problems))
        for entry in self.arms:
            print("[T363] A: %s built its world %r time(s) and its report_builds=%r (physics_bodies=%r)"
                  % (entry["name"], whole(entry["data"], "world_builds", entry["name"]),
                     builds_of(entry["data"], entry["name"]), whole(entry["data"], "physics_bodies", entry["name"])))

    def test_the_count_only_path_builds_no_bone_report(self):
        problems = []
        for entry in self.arms + [{"name": "the preview without physics", "data": self.no_world}]:
            problems += the_count_path_builds_no_bone_row(entry, entry["name"])
            if whole(entry["data"], "physics_bodies", entry["name"]) <= 0:
                problems.append("%s: the reading counts no rigid body at all, so 'the count path builds no report'"
                                " cannot be judged on it" % entry["name"])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T363] B: report_builds on %s -> %r"
              % ([entry["name"] for entry in self.arms + [{"name": "no physics"}]] or "nothing",
                 [builds_of(entry["data"], entry["name"])
                  for entry in self.arms + [{"name": "the preview without physics", "data": self.no_world}]]))

    def test_the_report_asked_for_holds_the_rows_the_asset_declares(self):
        problems = []
        builds = builds_of(self.asked, "the probe that asks for the report")
        for family in BUILD_CELLS:
            if not (builds.get(family) or 0) > 0:
                problems.append("the probe that asks for the report reads report_builds.%s=%r: this run does ask for"
                                " it, so a family was built against a report that carries no %s row"
                                % (family, builds.get(family), family))
        instances = self.asked.get("instances") or []
        sources = [MODEL, NO_BODIES]
        bodies = self.asked.get("rigid_bodies") or []
        joints = self.asked.get("joints") or []
        declared_bodies = 0
        declared_joints = 0
        expected_bodies = []
        expected_joints = []
        for model_index, path in enumerate(sources):
            asset = inspect(path)
            declared_bodies += len(asset.get("rigid_bodies") or [])
            declared_joints += len(asset.get("joints") or [])
            for body in asset.get("rigid_bodies") or []:
                expected_bodies.append((model_index, body))
            for joint in asset.get("joints") or []:
                expected_joints.append((model_index, joint))
        if len(bodies) != declared_bodies:
            problems.append("the probe's report carries %d rigid body row(s) and the assets declare %d: the rows are"
                            " the asset's rows" % (len(bodies), declared_bodies))
        if len(joints) != declared_joints:
            problems.append("the probe's report carries %d joint row(s) and the assets declare %d"
                            % (len(joints), declared_joints))
        if len(instances) != len(sources):
            problems.append("the probe reads %d instance(s), expected %d" % (len(instances), len(sources)))
        for row, (model_index, body) in zip(bodies, expected_bodies):
            name = body["name"] if body["name"] else body["name_en"]
            expected = [("model", model_index), ("index", body["index"]), ("name", name), ("mode", body["mode"]),
                        ("shape", body["shape"]), ("bone", body["bone"]),
                        ("collision_group", body["collision_group"]), ("collision_mask", body["collision_mask"]),
                        ("linear_damping_file", body["linear_damping"]),
                        ("angular_damping_file", body["angular_damping"]),
                        ("friction_file", body["friction"]), ("restitution_file", body["restitution"])]
            for cell, wanted in expected:
                got = row.get(cell)
                if isinstance(wanted, float):
                    same = isinstance(got, (int, float)) and not isinstance(got, bool) and abs(got - wanted) <= 1e-6
                else:
                    same = got == wanted
                if not same:
                    problems.append("rigid body row %r/%r carries %r=%r and the asset declares %r: the row is the"
                                    " asset's row" % (row.get("model"), row.get("index"), cell, got, wanted))
            mass = body["mass"] if body["mode"] != "follow-bone" else 0.0
            got_mass = row.get("mass")
            if not isinstance(got_mass, (int, float)) or isinstance(got_mass, bool) or abs(got_mass - mass) > 1e-6:
                problems.append("rigid body row %r/%r carries mass=%r and the asset%s declares %r"
                                % (row.get("model"), row.get("index"), got_mass,
                                   " (follow-bone: the mass Bullet is handed is 0, not the file's)" if
                                   body["mode"] == "follow-bone" else "", mass))
        for row, (model_index, joint) in zip(joints, expected_joints):
            name = joint["name"] if joint["name"] else joint["name_en"]
            for cell, wanted in (("model", model_index), ("index", joint["index"]), ("name", name),
                                 ("type", joint["type"]), ("type_byte", joint["type_byte"])):
                if row.get(cell) != wanted:
                    problems.append("joint row %r/%r carries %r=%r and the asset declares %r"
                                    % (row.get("model"), row.get("index"), cell, row.get(cell), wanted))
            if not isinstance(row.get("mapping"), str) or not isinstance(row.get("note"), str):
                problems.append("joint row %r/%r carries no mapping/note text at all (%r)"
                                % (row.get("model"), row.get("index"), row))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T363] C: %d rigid body row(s) and %d joint row(s) equal the assets' own rows; report_builds=%r"
              % (len(bodies), len(joints), builds))


if __name__ == "__main__":
    unittest.main(verbosity=2)
