#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11 的反证：把刚体与关节两族退回"随世界一起建"，那条"只读条数的路一格都不建"的臂必红。

产品级注入 $MMDM_PHYSICS_EAGER_REPORT=1（产品自己打一行 [WARN] ... TEST INJECTION ...）：世界建起来时就把
刚体与关节两族建好 —— 这正是这一票之前的样子，也正是 timeline dump 早先"读刚体条数顺带建报告"那条路付的钱。
判据只读产品自报的读数（timeline dump 的报告 JSON、physics_probe 的 --output），以及盘上的烘焙产物字节；
不读 src/ 下的文本，不取钟，不睡，不把时长交给超时参数。

一、注入臂上**用 test_363 的同一条判词**判，必红并点名判哪一格、期望几个、实际拿到几个。
二、只读条数的路那条臂也一样红：$MMDM_PHYSICS_EAGER_REPORT 让刚体与关节两格动起来，
   $MMDM_PHYSICS_EAGER_BONE_REPORT 让骨那一格动起来 —— 三格各有一次红。
三、注入只改"什么时候建"：两臂的命名读数逐位相同（dump 的 JSON 除 report_builds 与日志里那几行墙钟、
   探针的报告内容除它自己那一行注入警告、bake 的 manifest 与烘焙动作的字节）。
四、改答案里的值：把干净那一臂的 report_builds.bodies 改成"这个世界的刚体数"，第一条判词必红。

为什么它仍然绿（产品换一种同样正确的写法）：判的是"没被点名时不建 / 被点名时值不变"，不判注入用哪个标志位
或懒构建用什么容器；换一份同样正确的实现，只要三族仍然按需构建、两臂字节仍然相同，它就绿。

判不了什么：

- 判不了"两臂的命名读数与改前那一版产品逐字相同"：这一条比的是同一个二进制内部两种构建时机，改前那一版的
  字节证据在票的 Report 里。
- 判不了注入以外的时间关系（这一条一格墙钟也没有）。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE,):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_363_the_report_is_built_when_asked as asked  # noqa: E402

EAGER_ENV = "MMDM_PHYSICS_EAGER_REPORT"
EAGER_BONE_ENV = "MMDM_PHYSICS_EAGER_BONE_REPORT"
CHAIN = os.path.join(ROOT, "assets", "fixtures", "chain-hang.pmx")
BAKE = ("--model", CHAIN, "--start", "0", "--end", "4", "--physics", "on", "--profile",
        os.path.join("profiles", "stable.json"), "--substeps", "2", "--preroll", "2,3")


def arm(name, env=None):
    """预览那一趟（世界建两次）与"要报告"的那一趟，同一个 name 下各写一份。"""
    proc, data = asked.dump(name, *asked.REBUILD, env=env)
    asked.premise(proc, data, "the preview arm %r" % name)
    asked_proc, asked_data = asked.probe(name, "--model", asked.MODEL, "--model2", asked.NO_BODIES,
                                         "--frames", "3", "--substeps", "2", "--preroll", "0,0", env=env)
    asked.premise(asked_proc, asked_data, "the probe arm %r" % name)
    return {"name": name, "data": data, "proc": proc, "asked": asked_data, "asked_proc": asked_proc,
            "world_builds": 2}


def bake(name, env=None):
    directory = os.path.join(asked.TMP, name)
    if os.path.isdir(directory):
        for entry in os.listdir(directory):
            os.remove(os.path.join(directory, entry))
    proc = asked.run_cli("bake", *BAKE, "--output-dir", directory, env=env)
    if proc.returncode != 0:
        raise AssertionError("bake %r failed (rc=%d):\n%s\n%s" % (name, proc.returncode, proc.stdout, proc.stderr))
    written = {}
    for entry in sorted(os.listdir(directory)):
        with open(os.path.join(directory, entry), "rb") as handle:
            written[entry] = handle.read()
    if "manifest.json" not in written:
        raise AssertionError("bake %r wrote no manifest.json (it wrote %r)" % (name, sorted(written)))
    return written


def reading_face(document):
    """读数那一面：把三格构建次数与日志里那几行墙钟排除在外，其余一格都不许动。"""
    copy = json.loads(json.dumps(document))
    copy.pop("report_builds", None)
    copy.pop("log", None)
    return copy


def report_face(document):
    """探针里报告那一面：注入自己那一行警告是它该说的，其余内容一格都不许动。"""
    copy = json.loads(json.dumps(document))
    copy.pop("warnings", None)
    return copy


def the_injection_line(document):
    return [line for line in (document or {}).get("warnings") or [] if "TEST INJECTION" in line]


class TheEagerReportIsRed(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.clean = arm("clean")
        cls.eager = arm("eager", env={EAGER_ENV: "1"})
        cls.eager_bones = arm("eager-bones", env={EAGER_BONE_ENV: "1"})
        cls.clean_bake = bake("bake-clean")
        cls.eager_bake = bake("bake-eager", env={EAGER_ENV: "1"})

    def test_the_injected_preview_turns_the_first_item_red(self):
        problems = asked.the_preview_builds_no_row(self.eager, "the injected preview")
        self.assertTrue(problems, "the injected preview built the two families with the world and the first item"
                                  " stayed green:\n%s" % self.eager["proc"].stdout)
        joined = "\n".join(problems)
        for wanted in ("report_builds.bodies", "report_builds.joints", "expected 0"):
            self.assertIn(wanted, joined, "the red does not name %r:\n%s" % (wanted, joined))
        built = asked.builds_of(self.eager["data"], "the injected preview")
        self.assertTrue((built.get("bodies") or 0) > 0 and (built.get("joints") or 0) > 0,
                        "the injected arm reads report_builds=%r: the two families were not built with the world"
                        " after all, so this red is about something else" % (built,))
        print("[T364] A: %s" % problems[0][:240])

    def test_the_injected_count_path_turns_the_three_cells_red(self):
        problems = asked.the_count_path_builds_no_bone_row(self.eager, "the injected count path")
        self.assertTrue(problems, "the injected preview built a report family and the second item stayed green")
        self.assertIn("report_builds.bodies", "\n".join(problems), "\n".join(problems))
        bones = asked.the_count_path_builds_no_bone_row(self.eager_bones, "the injected count path, bone family")
        self.assertTrue(bones, "the run that rebuilds the bone family at the end of every frame reads"
                               " report_builds=%r and the second item stayed green"
                        % (asked.builds_of(self.eager_bones["data"], "eager bones"),))
        self.assertIn("report_builds.bones", "\n".join(bones), "\n".join(bones))
        print("[T364] B: %s | %s" % (problems[0][:160], bones[0][:160]))

    def test_the_two_arms_read_the_same_values(self):
        problems = []
        clean = reading_face(self.clean["data"])
        injected = reading_face(self.eager["data"])
        if clean != injected:
            differing = sorted(key for key in set(clean) | set(injected) if clean.get(key) != injected.get(key))
            problems.append("the dump of the two arms differs in %r as well as in report_builds: the injection is"
                            " supposed to move only when the rows are built" % (differing,))
        if asked.whole(self.clean["data"], "world_builds", "the clean preview") != \
                asked.whole(self.eager["data"], "world_builds", "the injected preview"):
            problems.append("the two arms built their world a different number of times (%r vs %r)"
                            % (asked.whole(self.clean["data"], "world_builds", "the clean preview"),
                               asked.whole(self.eager["data"], "world_builds", "the injected preview")))
        if report_face(self.clean["asked"]) != report_face(self.eager["asked"]):
            differing = sorted(key for key in set(self.clean["asked"]) | set(self.eager["asked"])
                               if self.clean["asked"].get(key) != self.eager["asked"].get(key))
            problems.append("the probe report of the two arms differs in %r: building the rows earlier must not"
                            " change a single value" % (differing,))
        line = the_injection_line(self.eager["asked"])
        if len(line) != 1:
            problems.append("the injected probe arm carries %d warning line(s) that name it as a test injection,"
                            " expected exactly 1: %r" % (len(line), self.eager["asked"].get("warnings")))
        elif [w for w in self.eager["asked"].get("warnings") or [] if w != line[0]] != \
                self.clean["asked"].get("warnings"):
            problems.append("the two arms' warning lists differ by more than the injection's own line: %r vs %r"
                            % (self.clean["asked"].get("warnings"), self.eager["asked"].get("warnings")))
        if sorted(self.clean_bake) != sorted(self.eager_bake):
            problems.append("the two bake arms wrote different files: %r vs %r"
                            % (sorted(self.clean_bake), sorted(self.eager_bake)))
        for name in sorted(self.clean_bake):
            if self.clean_bake[name] != self.eager_bake.get(name):
                problems.append("the two bake arms wrote different bytes for %r: the manifest and the baked motion are"
                                " what a bake names, so the injection changed an answer" % (name,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T364] C: %d dump cell(s) and %d probe key(s) identical; bake wrote %r byte for byte in both arms"
              % (len(clean), len(report_face(self.clean["asked"])), sorted(self.clean_bake)))

    def test_the_injection_says_what_it_is(self):
        text = (self.eager["asked_proc"].stdout or "") + (self.eager["asked_proc"].stderr or "")
        self.assertIn(EAGER_ENV, text, "the injected run does not name the switch it was given:\n%s" % text)
        self.assertIn("[WARN]", text, "the injected run prints no warning line at all:\n%s" % text)
        self.assertIn("TEST INJECTION", text, "the warning does not say it is a test injection:\n%s" % text)
        quiet = (self.clean["asked_proc"].stdout or "") + (self.clean["asked_proc"].stderr or "")
        self.assertNotIn("TEST INJECTION", quiet, "the clean arm claims a test injection:\n%s" % quiet)
        print("[T364] D: %s" % the_injection_line(self.eager["asked"])[0][:220])

    def test_a_reading_that_builds_a_row_per_body_is_red(self):
        doctored = json.loads(json.dumps(self.clean["data"]))
        bodies = asked.whole(self.clean["data"], "physics_bodies", "the clean preview")
        doctored["report_builds"] = {"bodies": bodies, "joints": 1, "bones": 0}
        problems = asked.the_preview_builds_no_row(
            {"name": "a doctored reading", "data": doctored, "world_builds": 1}, "a doctored reading")
        self.assertTrue(problems, "a reading that builds one rigid body row per body of the scene is still judged as"
                                  " building nothing")
        self.assertIn("expected 0", " ".join(problems))
        self.assertIn("report_builds.bodies reads %r" % bodies, " ".join(problems), " ".join(problems))
        print("[T364] E: %s" % problems[0][:240])


if __name__ == "__main__":
    unittest.main(verbosity=2)
