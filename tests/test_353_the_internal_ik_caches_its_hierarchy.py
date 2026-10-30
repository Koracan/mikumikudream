#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 16：内部 IK 的骨架层级按骨表缓存，求解在草稿姿态上原位做。

判的是产品自报的两格读数（timeline dump 的报告 JSON 与它印的摘要行），不读 src/ 下的文本，不取钟，不睡，
不把时长交给超时参数。

一、与帧数无关：一份模型、一条 controller 约束、目标控制器在每一帧都带键（本模块自己写下 spec、由产品自己的
   generate_fixtures 写出两份样机，再用 motion 的 bone_key 让目标每帧都有值）。这一趟站 4 帧，解算器就在这 4 帧
   上都跑过（ik_half_controller_samples 等于 evaluations），而骨架层级只建 1 次（改前每解一次建一次，也就是 4 次）。
二、骨表变化就重建：同一份工程里两份模型的骨数不同（5 与 6，第二份比第一份多一根链外骨），两份都走到解算器，
   层级这一格是 2（每份骨表各一次），仍然与帧数无关；改前是 2 × 帧数 = 8。
三、整份复制姿态 0 次：同两臂上都判 internal_ik_pose_copies = 0（改前每次求解两次，也就是 8 与 16）。
四、摘要行把那两格印出来，数与报告里的同数（一格读数两张脸不许互相矛盾）。
五、反证（改答案里的值）：把整份复制数改成"每次求解两份"，第三条必红。

期望值从哪来：帧数来自这一趟的 requests / evaluations（产品自己说它站过哪几帧）；目标每帧有键由这一半自己的
ik_half_controller_samples 对上 evaluations 说话；两份模型的骨数来自产品自己的 inspect（两份不同这一点是本模块
的样机前提，先判它）；"一份骨表建一次"是票面写下的契约，不由被测实现推出来。

为什么它仍然绿（产品换一种同样正确的写法）：判的是"一份骨表恰好建一次"与"整份复制 0 次"这两条，不判缓存用
什么容器、按什么键（模型 / 骨表内容）、条目留几条；一份同样正确的实现只要不按帧重建、不整份复制姿态，它就绿。

判不了什么：

- 判不了骨架层级的代价本身：这一格只数"建了几次"，不数建一次花多少（骨数规模不进判据）。
- 判不了缓存条目的生命周期（什么时候丢），也不判它跨不跨会话：同一个进程里只有这一趟。
- 判不了"链上那几棵子树的复制"：求解器仍为链自己的骨留了一份初值与一份最好值，那不是整份姿态，这一格不数它。
- 判不了 outcome / residual：dump 那一面不报逐条约束的解，这一族只有 gizmo_dump（单模型）有那两格。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_237_constraint_shape import graph_text  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    canonical_float, model_segments, with_another_identity)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t353-internal-ik-cache")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
_SAMPLES = {}
_RUNS = {}


def use(namespace):
    """给读同一份样机的另一个模块自己那一格：两个模块按块并行，谁清目录都不许把对方正在读的 pmx 删掉。"""
    global TMP
    TMP = tmp_root.tmp_dir("t353-internal-ik-cache-" + namespace)
    _SAMPLES.clear()
    _RUNS.clear()

INJECTIONS = ("MMDM_INTERNAL_IK_HIERARCHY_FROZEN", "MMDM_IK_HALF_ALWAYS_COPIES", "MMDM_MODEL_FK_FROZEN",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH",
              "MMDM_MODEL_SLOTS_FROM_THE_BATCH", "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_AFTER_PHYSICS_WHOLE_TREE")
WHOLE_NUMBER = re.compile(r"(?P<name>[a-z_]+)=(?P<value>-?\d+)")

FRAMES = (0, 1, 2, 3)
SECOND_OFFSET = -0.85
SECOND_IDENTITY = 2

#   一份样机的骨表：声明次序就是骨下标。链是 左腕 -> 左ひじ -> 左手首，目标是一个骨型控制器（首），
#   它在链的子树之外，所以解算不会把它转走。
SPEC_BONES = (("bone.center", "center", "(0,8,0)", "none", "(0,1,0)"),
              ("bone.arm", "arm", "(1.5,10,0)", '"bone.center"', "(0,-1.5,0)"),
              ("bone.elbow", "elbow", "(1.5,8.5,0)", '"bone.arm"', "(0,-1.3,0)"),
              ("bone.wrist", "wrist", "(1.5,7.2,0)", '"bone.elbow"', "(0,-0.8,0)"),
              ("bone.neck", "neck", "(-1.0,9.0,0)", '"bone.center"', "(0,1,0)"))
SPARE_BONE = ("bone.head", "head", "(-1.0,11.0,0)", '"bone.center"', "(0,1,0)")
CHAIN = (1, 2)
CHAIN_END = 3
GOAL_CONTROLLER = 4
MODEL_NAME_SYMBOL = "model.structure-group"


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def clean_environment(**overrides):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(overrides)
    return env


def run_cli(*argv, env=None):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=ROOT, env=env or clean_environment())


def spec_text(fixture, spare):
    lines = ["fixture " + fixture, "",
             'pmx version=2.0 model_name="%s" model_name_en="%s"' % (MODEL_NAME_SYMBOL, fixture), "",
             'material name="material.bare" name_en="bare" diffuse=(0.8,0.4,0.2,1) ambient=(0.5,0.5,0.5)'
             ' edge_size=0.5 index_count=6', ""]
    for symbol, name_en, position, parent, tail in SPEC_BONES + ((SPARE_BONE,) if spare else ()):
        lines.append('bone name="%s" name_en="%s" position=%s parent_index=%s tail_offset=%s'
                     ' flags=(rotatable, movable, visible, controllable)' % (symbol, name_en, position, parent, tail))
    lines += ["",
              'quad bone="bone.center" center=(1.5,8,0) right=(1,0,0) up=(0,1,0) half=(0.5,0.5) normal=(0,0,-1)'
              " winding=forward", "",
              'vmd version=2 model_name="%s" kind=model_motion measures=bone' % MODEL_NAME_SYMBOL, "",
              'bone_key bone_name="bone.neck" frame=0 position=(0,0,0) rotation=(0,0,0,1)']
    for frame in FRAMES[1:]:
        lines.append('bone_key bone_name="bone.neck" frame=%d position=(0.4,%.9g,0.3) rotation=(0,0,0,1)'
                     % (frame, 0.2 * frame))
    return "\n".join(lines) + "\n"


def the_samples():
    """两份样机（骨数 5 与 6）由产品自己的 generate_fixtures 写出来：规格由本模块写下，落点只在 test-tmp 下。"""
    if _SAMPLES:
        return _SAMPLES
    spec_dir = os.path.join(TMP, "specs")
    out_dir = os.path.join(TMP, "models")
    os.makedirs(spec_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    for fixture, spare in (("cache-a", False), ("cache-b", True)):
        path = os.path.join(spec_dir, fixture + ".spec")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(spec_text(fixture, spare))
        for suffix in (".pmx", ".vmd"):
            stale = os.path.join(out_dir, fixture + suffix)
            if os.path.isfile(stale):
                os.remove(stale)
    proc = run_cli("generate_fixtures", "--spec-dir", spec_dir, "--output-dir", out_dir)
    if proc.returncode != 0:
        raise AssertionError("the product would not write the samples this module judges (rc=%d):\n%s\n%s"
                             % (proc.returncode, proc.stdout, proc.stderr))
    for fixture in ("cache-a", "cache-b"):
        base = os.path.join(out_dir, fixture)
        for suffix in (".pmx", ".vmd"):
            if not os.path.isfile(base + suffix):
                raise AssertionError("the product wrote no %r (it wrote %r)"
                                     % (base + suffix, sorted(os.listdir(out_dir))))
    _SAMPLES["a"] = {"pmx": os.path.join(out_dir, "cache-a.pmx"), "vmd": os.path.join(out_dir, "cache-a.vmd")}
    _SAMPLES["b"] = {"pmx": os.path.join(out_dir, "cache-b.pmx"), "vmd": os.path.join(out_dir, "cache-b.vmd")}
    return _SAMPLES


BONE_LINE = re.compile(r"^\[INFO\] bone\[(?P<index>\d+)\] '(?P<name>[^']*)' parent=(?P<parent>-?\d+)")
MODEL_LINE = re.compile(r"^\[INFO\] model '(?P<name>[^']*)' \| PMX [0-9.]+ \| vertices \d+ \| indices \d+"
                        r" \| materials \d+ \| textures \d+ \| bones (?P<bones>\d+) \|")


def bone_table(pmx):
    """一份样机的骨表与模型名：产品自己的 inspect 回答（期望值不从被测实现当天取的中间量里来）。"""
    proc = run_cli("inspect", "--model", pmx)
    if proc.returncode != 0:
        raise AssertionError("the sample %s cannot be inspected (rc=%d):\n%s\n%s"
                             % (pmx, proc.returncode, proc.stdout, proc.stderr))
    table = {"name": None, "bones": []}
    for line in proc.stdout.splitlines():
        model = MODEL_LINE.match(line)
        if model is not None:
            table["name"] = model.group("name")
            continue
        bone = BONE_LINE.match(line)
        if bone is not None:
            table["bones"].append((int(bone.group("index")), bone.group("name"), int(bone.group("parent"))))
    if table["name"] is None or not table["bones"]:
        raise AssertionError("inspect named no model name or no bone of %s:\n%s" % (pmx, proc.stdout[-1200:]))
    return table


def a_graph(table, where):
    """这一份骨表的那张图：一条 controller 约束，链与目标由本模块的 spec 声明次序定。"""
    names = dict((index, name) for index, name, _ in table["bones"])
    for bone in CHAIN + (CHAIN_END, GOAL_CONTROLLER):
        if bone not in names:
            raise AssertionError("%s: the sample holds no bone %d (it holds %r)" % (where, bone, sorted(names)))
    one = {"name": "controller.arm", "end_bone": CHAIN_END, "end_name": names[CHAIN_END],
           "goal_kind": "controller", "goal_bone": -1, "goal_bone_name": "",
           "goal_controller": names[GOAL_CONTROLLER], "goal_position": "0,0,0", "pole_controller": "",
           "source": "controller", "iterations": 40,
           "links": [{"bone": bone, "name": names[bone], "limit": "off", "lower": "0,0,0", "upper": "0,0,0"}
                     for bone in CHAIN]}
    text = graph_text([one], model_name=table["name"], bone_count=len(table["bones"]))
    path = work(where + ".ikgraph")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def a_dump(tag, argv, env=None):
    report = work(tag + ".timeline.json")
    proc = run_cli("timeline_dump", *argv, "--output", report, env=env)
    if proc.returncode != 0:
        raise AssertionError("the dump %r ended rc=%d, so the readings this module judges were never written:\n%s\n%s"
                             % (tag, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    return {"document": document, "stdout": proc.stdout, "stderr": proc.stderr, "report": report}


def summary_line(stdout):
    for line in (stdout or "").splitlines():
        if "timeline dump: wrote " in line:
            return line.strip()
    return ""


def cells_of(line):
    return dict((match.group("name"), int(match.group("value"))) for match in WHOLE_NUMBER.finditer(line))


def whole_number(document, name, where, problems):
    value = document.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        problems.append("%s: the report carries %r where this reading wants a whole number in %r"
                        % (where, value, name))
        return None
    return value


def two_model_project(plain):
    """两份模型、各带一份图：第二份那一段从它自己的单模型工程里整段搬来（身份换号、实例平移），
    图跟它一起走 —— 两张图的 model.bone.count 因此天然不同。"""
    second_project = work("cache-b.project.json")
    samples = the_samples()
    proc = run_cli("timeline_dump", "--model", samples["b"]["pmx"], "--motion", samples["b"]["vmd"],
                   "--profile", "none", "--no-frame-cache",
                   "--ik-graph", a_graph(bone_table(samples["b"]["pmx"]), "cache-b"),
                   "--scrub", ",".join(str(frame) for frame in FRAMES),
                   "--output", work("cache-b.timeline.json"), "--project-save", second_project)
    if proc.returncode != 0 or not os.path.isfile(second_project):
        raise AssertionError("cannot build the second model's own project (%s):\n%s\n%s"
                             % (second_project, proc.stdout, proc.stderr))
    source = plain["project"]
    with open(source, encoding="utf-8") as handle:
        text = handle.read()
    segments = model_segments(source)
    second_segments = model_segments(second_project)
    if len(segments) != 1 or len(second_segments) != 1:
        raise AssertionError("the setup projects hold %d and %d model object(s), expected 1 and 1"
                             % (len(segments), len(second_segments)))
    first = segments[0]
    second = with_another_identity(second_segments[0], SECOND_IDENTITY)
    moved = '"translation": [0, 0, 0]'
    at = second.find(moved)
    if at < 0:
        raise AssertionError("the second model's segment carries no instance translation this module can move")
    second = second[:at] + '"translation": [%s, 0, 0]' % canonical_float(SECOND_OFFSET) + second[at + len(moved):]
    end = text.index(first) + len(first)
    project = work("two-models.project.json")
    with open(project, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + second + text[end:])
    return project


def a_run(tag):
    if tag in _RUNS:
        return _RUNS[tag]
    samples = the_samples()
    if tag in ("frames", "two", "frozen"):
        project = work("cache-a.project.json")
        run = a_dump("frames", ("--model", samples["a"]["pmx"], "--motion", samples["a"]["vmd"],
                                "--profile", "none", "--no-frame-cache",
                                "--ik-graph", a_graph(bone_table(samples["a"]["pmx"]), "cache-a"),
                                "--scrub", ",".join(str(frame) for frame in FRAMES),
                                "--project-save", project))
        run["project"] = project
        if tag == "frames":
            _RUNS[tag] = run
            return run
        two = two_model_project(run)
        env = clean_environment(MMDM_INTERNAL_IK_HIERARCHY_FROZEN="1") if tag == "frozen" else None
        run = a_dump(tag, ("--project-load", two, "--scrub", ",".join(str(frame) for frame in FRAMES)), env=env)
        run["project"] = two
        _RUNS[tag] = run
        return run
    raise AssertionError("no such arm: %r" % (tag,))


def frames_problems(document, where):
    """一、三：一份模型、4 帧、每帧都解——层级只建一次，整份姿态一次都不复制。"""
    problems = []
    evaluations = whole_number(document, "evaluations", where, problems)
    samples = whole_number(document, "ik_half_controller_samples", where, problems)
    builds = whole_number(document, "internal_ik_hierarchy_builds", where, problems)
    copies = whole_number(document, "internal_ik_pose_copies", where, problems)
    if evaluations is not None and evaluations < len(FRAMES):
        problems.append("%s: this run evaluated %d frame(s) and this arm stands on %d: a build count of one says"
                        " nothing about frames it never stood on" % (where, evaluations, len(FRAMES)))
    if samples is not None and evaluations is not None and samples != evaluations:
        problems.append("%s: the IK half sampled %d controller value(s) over %d evaluated frame(s), expected one per"
                        " frame: the goal controller carries a key on every frame this run stands on, so the solver"
                        " ran on each of them" % (where, samples, evaluations))
    if builds is not None and builds != 1:
        problems.append("%s: the solver built %d skeleton hierarchie(s) over %d frame(s), expected exactly 1: the"
                        " bone table is the same on every frame, so the hierarchy is built once and reused"
                        % (where, builds, evaluations))
    if copies is not None and copies != 0:
        problems.append("%s: the solver copied the whole pose %d time(s) over %d frame(s), expected 0: it solves"
                        " on the draft pose it is handed and keeps only the chain's own bones"
                        % (where, copies, evaluations))
    return problems


def bone_table_change_problems(document, where, models):
    """二、三：两份骨数不同的模型都走到解算器——每份骨表各建一次，整份姿态仍 0 次。"""
    problems = []
    instances = whole_number(document, "instances", where, problems)
    evaluations = whole_number(document, "evaluations", where, problems)
    builds = whole_number(document, "internal_ik_hierarchy_builds", where, problems)
    copies = whole_number(document, "internal_ik_pose_copies", where, problems)
    if instances is not None and instances != models:
        problems.append("%s: the session holds %d model instance(s) and this arm stands on %d (the two bone tables"
                        " whose difference is what this reading is about)" % (where, instances, models))
    if evaluations is not None and evaluations < len(FRAMES):
        problems.append("%s: this run evaluated %d frame(s) and this arm stands on %d: with no frames there is no"
                        " solve to build a hierarchy for" % (where, evaluations, len(FRAMES)))
    if builds is not None and builds != models:
        problems.append("%s: %d model(s) whose bone tables differ reached the solver and it built %d"
                        " hierarchy/hierarchies, expected one per bone table (%d): the hierarchy a cache holds for"
                        " another bone table is not this one's" % (where, models, builds, models))
    if copies is not None and copies != 0:
        problems.append("%s: the solver copied the whole pose %d time(s) over %d frame(s) x %d model(s), expected 0:"
                        " it solves on the draft pose it is handed and keeps only the chain's own bones"
                        % (where, copies, evaluations or 0, models))
    return problems


def summary_problems(stdout, document, where):
    """四：摘要行与报告同数。"""
    line = summary_line(stdout)
    if not line:
        return ["%s: the run printed no 'timeline dump: wrote' summary line at all" % where]
    cells = cells_of(line)
    problems = []
    for name in ("internal_ik_hierarchy_builds", "internal_ik_pose_copies"):
        if name not in cells:
            problems.append("%s: the summary line carries no %r cell (it reads %r)" % (where, name, line[-400:]))
        elif cells[name] != document.get(name):
            problems.append("%s: the summary line says %s=%d and the report says %r: the two faces of one reading"
                            " disagree" % (where, name, cells[name], document.get(name)))
    return problems


class TheInternalIkCachesItsHierarchyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        samples = the_samples()
        cls.first = bone_table(samples["a"]["pmx"])
        cls.second = bone_table(samples["b"]["pmx"])

    def test_the_two_samples_hold_different_bone_tables(self):
        """前提：这一族要判的就是"骨表变了"，两份样机的骨数因此必须不同。"""
        self.assertNotEqual(len(self.first["bones"]), len(self.second["bones"]),
                            "the two samples hold %d and %d bone(s): the arm that judges 'a bone table change builds"
                            " the hierarchy again' would judge one table twice"
                            % (len(self.first["bones"]), len(self.second["bones"])))
        print("[T353] A: two samples, %d and %d bone(s) (%r / %r)"
              % (len(self.first["bones"]), len(self.second["bones"]), self.first["name"], self.second["name"]))

    def test_the_hierarchy_is_built_once_and_not_once_per_frame(self):
        run = a_run("frames")
        problems = frames_problems(run["document"], "the four-frame run")
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(run["stdout"]))
        print("[T353] B: %d frame(s) -> evaluations=%r samples=%r hierarchies=%r pose_copies=%r"
              % (len(FRAMES), run["document"].get("evaluations"), run["document"].get("ik_half_controller_samples"),
                 run["document"].get("internal_ik_hierarchy_builds"), run["document"].get("internal_ik_pose_copies")))

    def test_a_bone_table_change_builds_the_hierarchy_again(self):
        run = a_run("two")
        problems = bone_table_change_problems(run["document"], "the two-table run", 2)
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + summary_line(run["stdout"]))
        print("[T353] C: 2 bone tables -> evaluations=%r hierarchies=%r pose_copies=%r"
              % (run["document"].get("evaluations"), run["document"].get("internal_ik_hierarchy_builds"),
                 run["document"].get("internal_ik_pose_copies")))

    def test_the_summary_line_carries_the_same_cells(self):
        for tag in ("frames", "two"):
            with self.subTest(arm=tag):
                run = a_run(tag)
                self.assertEqual(summary_problems(run["stdout"], run["document"], "the arm %r" % tag), [])
        cells = cells_of(summary_line(a_run("two")["stdout"]))
        print("[T353] D: %r" % dict((name, cells.get(name)) for name in
                                    ("internal_ik_hierarchy_builds", "internal_ik_pose_copies")))


class AReadingThatCopiesPerSolveIsRedTest(unittest.TestCase):
    """五：把整份复制数改成"每次求解两份"（改前的样子），第三条必红。"""

    def test_a_reading_that_copies_the_whole_pose_per_solve_is_red(self):
        document = json.loads(json.dumps(a_run("frames")["document"]))
        document["internal_ik_pose_copies"] = 2 * document["evaluations"]
        red = frames_problems(document, "a doctored reading")
        self.assertTrue(red, "a reading whose solver copies the whole pose twice per frame is still judged as fine")
        self.assertIn("expected 0", " ".join(red))
        print("[T353] E: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
