#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01 的第二件账：资产解析的次数与命中。

解析次数住在解析门自己那里（load_model_file），命中取装配侧已有的那几格（每条实例的
asset_geometry_reused）。两条出口各挂一份：timeline_dump 报 asset_parses，viewport_dump 报 asset_parses
与 asset_geometry_hits，两条摘要行都只在末尾多那几列。

四条判据：

一、解析的次数不是实例的条数：一份资产装成两条实例的那一趟（viewport_dump），instances 读 2 而
   asset_parses 读 1 —— 那一趟只点名了一份文件，第二条实例是同一份资产的第二次出现。
二、一份两模型的工程开一趟（timeline_dump）：工程里那两段 reference 的是同一个文件时，asset_parses 读 1、
   asset_parse_hits 读 1、实例读 2 —— 解析的次数是"读过几个文件"，不是"场景里有几份模型"。
   票 07 改过这一条：原来判"解析次数等于工程里点名的模型条数"，那是因为当时每装一份就解析一次；缓存落地之后
   同一个文件装第二次不再走解析门，那条期望说的就不再是"读过几个文件"了。改的是期望值的来源（同一个文件 =
   一次解析），不是判据的射程：两个实例的证据仍分别在报告自己的 project.model_references 与盘上那几段里。
三、命中：一份资产的两条实例里，第一条建了资产几何、第二条命中（per-instance 的 asset_geometry_reused
   是 false/true），asset_geometry_hits 就等于那些 true 的条数 —— 期望值从那几条实例自己的格子里数出来。
四、两条出口的摘要行都把那几列加在既有列的后面，既有那几格（viewport 的 frame=/camera_source=/instances=/
   vertices=/triangles=/identity=，timeline 的那一串）一字不动。

反证（产品级，改答案里的值）：把 parses 改成 1、把 hits 改成 2，同一条判据必红并点名那一格；同一份判据在
不改的读数上是绿的，所以红的不是判据本身。

判不了什么

- 不判"第二次把同一个文件加进场景不再解析"：那是 03/04 的账，这一票只把次数报出来，缓存一个字节没改。
- 不判一次解析花了多久：时长只进 bench，这一族一格也没有。
- 窗口那一条出口（上传账里的 asset_parses / asset_geometry_hits）由 test_272 那一臂读；本模块只读命令行
  那两条出口，不开窗口。
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_another_identity)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t288-asset-parse-count-and-hits")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
SECOND_IDENTITY = 2
SHIFT = "2.5"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION", "MMDM_MODEL_COUNTS_FROM_THE_BATCH")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def two_model_project():
    """一份两模型的工程：产品自己存一份一模型的，再把那一段复制成第二份（挪开、给一个新身份）。"""
    one = work("one-model.project.json")
    proc = run_cli("timeline_dump", "--model", MODEL, "--motion", MOTION, "--profile", "none",
                   "--no-frame-cache", "--scrub", "0", "--output", work("seed.timeline.json"),
                   "--project-save", one)
    if proc.returncode != 0 or not os.path.isfile(one):
        raise AssertionError("the two-model setup needs a project and the product would not write one:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
    with open(one, encoding="utf-8") as handle:
        text = handle.read()
    segments = model_segments(one)
    if len(segments) != 1:
        raise AssertionError("the setup project holds %d model object(s), not 1" % len(segments))
    segment = segments[0]
    shifted = segment.replace('"translation": [0, 0, 0]', '"translation": [%s, 0, 0]' % SHIFT, 1)
    renamed = with_another_identity(shifted, SECOND_IDENTITY)
    if shifted == segment or renamed == shifted:
        raise AssertionError("the copied model segment did not move or carries no identity to change: two"
                             " instances sharing one number are not two models (the load refuses them by name)")
    target = work("two-models.project.json")
    end = text.index(segment) + len(segment)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + renamed + text[end:])
    return target


def a_viewport_run():
    """一份资产、两条实例的那一趟：解析一次，第二条实例命中同一份资产几何。"""
    report = work("one-asset-two-instances.viewport.json")
    proc = run_cli("viewport_dump", "--model", MODEL, "--motion", MOTION, "--frame", "0", "--output", report)
    if proc.returncode != 0:
        raise AssertionError("the viewport dump ended rc=%d, so the parses and hits this module judges were never"
                             " written:\n%s\n%s" % (proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        return {"document": json.load(handle), "stdout": proc.stdout, "report": report}


def a_timeline_run():
    """一份两模型的工程：工程里有几条模型，解析门就该被走过几次。"""
    project = two_model_project()
    report = work("two-models.asset.json")
    proc = run_cli("timeline_dump", "--project-load", project, "--scrub", "0", "--output", report)
    if proc.returncode != 0:
        raise AssertionError("the dump of the two-model project ended rc=%d:\n%s\n%s"
                             % (proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        return {"document": json.load(handle), "stdout": proc.stdout, "project": project,
                "models_on_disk": len(model_segments(project))}


def number_of(document, key, where):
    value = document.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise AssertionError("%s: the report carries no whole number in %r (it reads %r): the parse count and the"
                             " hit count have to be cells of their own" % (where, key, value))
    return value


def instances_of(document):
    """两条出口各自的实例数格名不同（viewport 报 instance_count，timeline 报 instances）。"""
    for key in ("instances", "instance_count"):
        if isinstance(document.get(key), int) and not isinstance(document.get(key), bool):
            return document[key]
    return None


def parse_count_problems(document, wanted, where):
    """一、二：解析的次数由解析门数出来，不由实例的条数或装载次数猜出来。"""
    problems = []
    instances = instances_of(document)
    if instances is not None and instances != wanted["instances"]:
        problems.append("%s: the reading says this run holds %r instance(s), expected %d: the arm this criterion"
                        " needs did not happen" % (where, instances, wanted["instances"]))
    got = number_of(document, "asset_parses", where)
    if got != wanted["parses"]:
        problems.append("%s: asset_parses=%d, expected %d: a model file is parsed once per file, however many"
                        " instances that asset stands for" % (where, got, wanted["parses"]))
    return problems


def hit_problems(document, where):
    """三：命中数就是那几条实例自己报的命中，一个不多一个不少。"""
    problems = []
    instances = document.get("instances")
    if not isinstance(instances, list) or not instances:
        return ["%s: the report carries no instances at all (it reads %r)" % (where, instances)]
    flags = [bool(instance.get("asset_geometry_reused")) for instance in instances]
    if flags != [False, True]:
        problems.append("%s: this arm needs two instances of one asset where the second one hits (the flags read"
                        " %r): the setup did not produce the state this criterion is about" % (where, flags))
    hits = sum(1 for flag in flags if flag)
    got = number_of(document, "asset_geometry_hits", where)
    if got != hits:
        problems.append("%s: asset_geometry_hits=%d and the instances report %d hit(s): the count is the number of"
                        " instances whose geometry was already there" % (where, got, hits))
    return problems


class TheAssetParseCountAndHitsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.viewport = a_viewport_run()
        cls.timeline = a_timeline_run()

    def test_two_instances_of_one_asset_are_parsed_once(self):
        """一：两条实例、一次解析。"""
        document = self.viewport["document"]
        problems = parse_count_problems(document, {"parses": 1, "instances": 2}, "one asset, two instances")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T288] A: one asset -> instances=%r asset_parses=%r"
              % (instances_of(document), document.get("asset_parses")))

    def test_a_two_model_project_parses_the_one_file_it_names(self):
        """二：两段 reference 的是同一个文件，解析门就走一次，第二条实例命中。"""
        document = self.timeline["document"]
        on_disk = self.timeline["models_on_disk"]
        named = document.get("project", {}).get("model_references")
        problems = []
        if not isinstance(named, list) or len(named) != on_disk:
            problems.append("the dump names %r model reference(s) and the project on disk holds %d model"
                            " object(s): the two arms of this criterion disagree before the count is read"
                            % (named, on_disk))
        if isinstance(named, list) and len(set(named)) != 1:
            problems.append("the project this arm needs names %r; this arm is about two records naming one file,"
                            " so the file it names has to be one" % (named,))
        problems += parse_count_problems(document, {"parses": 1, "instances": on_disk},
                                         "the two-model project")
        hits = document.get("asset_parse_hits")
        if hits != 1:
            problems.append("the two-model project reports asset_parse_hits=%r, expected 1: the second record of"
                            " the same file is answered from the asset this session already parsed" % (hits,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T288] B: %d model(s) on disk, %r reference(s) -> asset_parses=%r asset_parse_hits=%r"
              % (on_disk, len(set(named or [])), document.get("asset_parses"), hits))

    def test_the_hits_are_the_instances_that_found_their_geometry(self):
        """三：命中数就是那几条实例自己的 asset_geometry_reused。"""
        problems = hit_problems(self.viewport["document"], "one asset, two instances")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T288] C: flags=%r asset_geometry_hits=%r"
              % ([instance.get("asset_geometry_reused") for instance in self.viewport["document"]["instances"]],
                 self.viewport["document"].get("asset_geometry_hits")))

    def test_both_summary_lines_carry_the_cells_at_their_end(self):
        """四：两条出口都把那几列加在既有列的后面，既有那几格一字不动。"""
        problems = []
        viewport_lines = [line for line in self.viewport["stdout"].splitlines() if "viewport dump: wrote " in line]
        timeline_lines = [line for line in self.timeline["stdout"].splitlines() if "timeline dump: wrote " in line]
        if not viewport_lines:
            problems.append("the viewport dump printed no summary line at all")
        else:
            line = viewport_lines[-1]
            identity = self.viewport["document"].get("identity", "")
            existing = ("| frame=", " camera_source=", " instances=", " vertices=", " triangles=", " identity=")
            missing = [cell for cell in existing if cell not in line]
            if missing:
                problems.append("the viewport dump summary line lost the existing cells %r: %r"
                                % (missing, line[-320:]))
            if (" identity=" + identity + " asset_parses=") not in line:
                problems.append("the viewport dump summary line does not carry the asset cells right after the"
                                " identity it already had: %r" % line[-320:])
            if " asset_geometry_hits=" not in line:
                problems.append("the viewport dump summary line carries no asset_geometry_hits cell: %r"
                                % line[-320:])
        if not timeline_lines:
            problems.append("the timeline dump printed no summary line at all")
        elif " asset_parses=" not in timeline_lines[-1] or " edit_records=" not in timeline_lines[-1]:
            problems.append("the timeline dump summary line lost the cells it had or carries no asset_parses: %r"
                            % timeline_lines[-1][-320:])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T288] D: %s" % viewport_lines[-1][-200:])


class TheAssetCellsCanGoRedTest(unittest.TestCase):
    """反证（产品级，改答案里的值）：改一格，同一条判据必红并点名那一格。"""

    @classmethod
    def setUpClass(cls):
        cls.viewport = a_viewport_run()
        cls.timeline = a_timeline_run()

    def test_a_doctored_parse_count_is_red(self):
        report = self.timeline
        document = json.loads(json.dumps(report["document"]))
        document["asset_parses"] = 1
        red = parse_count_problems(document, {"parses": report["models_on_disk"],
                                              "instances": report["models_on_disk"]}, "a doctored reading")
        self.assertTrue(red, "a reading that says one parse for a two-model project is still judged as fine")
        self.assertIn("asset_parses", " ".join(red))
        print("[T288] E: %s" % red[0][:160])

    def test_a_doctored_hit_count_is_red(self):
        document = json.loads(json.dumps(self.viewport["document"]))
        document["asset_geometry_hits"] = 2
        red = hit_problems(document, "a doctored reading")
        self.assertTrue(red, "a reading that says both instances hit is still judged as fine")
        self.assertIn("asset_geometry_hits", " ".join(red))
        print("[T288] F: %s" % red[0][:160])


if __name__ == "__main__":
    unittest.main(verbosity=2)
