#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09：帧缓存一次只忘一份模型。

条目仍是一帧一条、含全部模型的结果；变的是命中判定与失效范围：一份模型自己的编辑只拿走它在条目里的那一半。

一份两模型的工程（产品自己存的两份一模型工程拼起来：模型 0 是碰撞对，模型 1 是单摆）走产品自己的
timeline_dump，一次编辑由 --edit-key 在这一次运行第一次站到那一帧时写进模型 1 的动作：

一、编辑非宿主骨（先端：名下没有刚体，也没有宿主骨在它之下）：模型 0 仍命中 —— 逐模型失效格里模型 0 是 0
   （它的答案一次也没被拿走）、模型 1 至少 1；命中格里模型 0 比模型 1 多出的那几次正是编辑之后的那几次拜访
   （条目答得了模型 0、答不了模型 1）。世界没被碰：rewinds 是 0、这一次编辑读 touched=0 / untouched=1。
二、编辑宿主骨（支点：跟随骨骼的刚体挂在它身上）：物理世界是全局的，f 及之后整条条目作废 —— 逐模型失效格里
   两份都在、而且相等（两条条目各带走两份模型），世界重建一次（rewinds>=1、touched=1）。
三、反证（产品级注入 $MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY=1：把"没碰到物理的编辑"退回成"整条条目作废"）：
   第一条必红并点名判什么/期望什么/实际拿到什么；两臂每一帧的姿态水印与点名的那份内容摘要逐位相同
   —— 省下的那一半不是拿字节换的。

期望值从哪来：模型数由报告自己那一段（instances）回答；"这一次编辑碰没碰物理"由产品自己那两格
（world_edits_touched / world_edits_untouched）回答；"哪一份模型还答得出来"由逐模型那两格回答，
本模块不自己数命中。

判不了什么

- 不判"条目里那一半真的被留下了"：这一条判的是逐模型的判定与读数（哪一份模型还答得出来），不是"省下了
  哪一份的重算"；帧缓存这一侧只说答不答得出来，世界那一侧的省下由 rewinds 与 world_edits_* 说。
- 不判相机轨、时间轴、场景对象的编辑：这一趟没有那扇门，那几条路仍由既有的世界与缓存判据守着（它们的形状
  一个字节没动）。
- 不判墙钟、不判内存：一条也没有。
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

import tmp_root  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import (  # noqa: E402
    model_segments, with_another_identity)
from two_model_project_support import save_one_model_project  # noqa: E402

TMP = tmp_root.tmp_dir("t357-the-frame-cache-forgets-one-model")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_MOTION = os.path.join(FIXTURES, "collision-pair.vmd")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

#   两条实例沿 x 挪开多少：两份模型叠在一起时"哪一份被编辑"就分不出来。
SECOND_OFFSET = "2.5"
SECOND_IDENTITY = 2
PROFILE = "stable"

#   骨表 0 全ての親 / 1 支点（跟随骨骼的刚体挂在它身上）/ 2 棒（物理刚体挂在它身上）/ 3 先端。
NON_HOST_BONE = "先端"
HOST_BONE = "支点"
EDIT_AT = 3
NON_HOST_SHIFT = "0.1,0.2,0.3"
HOST_SHIFT = "0,0,0.2"
READ_FRAME = 3
#   0 走一次、0 再走一次（这一条命中）、3 走一次（这一条算出来）、3 再走一次（编辑之后）。
WALK = "0,0,%d,%d" % (EDIT_AT, EDIT_AT)

HITS_CELL = "cache_hits_by_model"
LOST_CELL = "cache_invalidations_by_model"
INJECTION = "MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY"
INJECTIONS = ("MMDM_TIMELINE_WRITE_EDIT", "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD",
              "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT", "MMDM_TIMELINE_INJECT_WORLD_INPUT",
              "MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME", "MMDM_CACHE_COUNTS_FROM_THE_BATCH",
              "MMDM_SUMMARY_SKINS_STAY_UNCOUNTED", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", INJECTION)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv, **kwargs):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("%s is missing (mise run build builds it)" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in (kwargs.pop("env", None) or {}).items():
        env[name] = value
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def one_model_project(project, report, model, motion):
    os.makedirs(TMP, exist_ok=True)
    return save_one_model_project(project, report, CLI, model, motion, profile=PROFILE, frame_cache=True,
                                  scrub="0", cwd=ROOT)


def the_two_model_project():
    """产品自己存的两份一模型工程拼成一份两模型的：第二份换引用、沿 x 挪开、换一个身份。"""
    first = one_model_project(work("first.project.json"), work("first.timeline.json"), PAIR, PAIR_MOTION)
    second = one_model_project(work("second.project.json"), work("second.timeline.json"), PENDULUM, PENDULUM_MOTION)
    with open(first, encoding="utf-8") as handle:
        text = handle.read()
    first_segment = model_segments(first)[0]
    second_segment = model_segments(second)[0]
    moved = second_segment.replace('"translation": [0, 0, 0]', '"translation": [%s, 0, 0]' % SECOND_OFFSET, 1)
    if moved == second_segment:
        raise AssertionError("the second model of this setup did not move: the two instances would sit on top of"
                             " each other")
    renamed = with_another_identity(moved, SECOND_IDENTITY)
    if renamed == moved:
        raise AssertionError("the second model of this setup carries no identity to change: the load refuses two"
                             " instances sharing one number")
    end = text.index(first_segment) + len(first_segment)
    target = work("two.project.json")
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + renamed + text[end:])
    return target


_PROJECT = {}


def project():
    if "path" not in _PROJECT:
        _PROJECT["path"] = the_two_model_project()
    return _PROJECT["path"]


def a_run(label, bone, shift, injection=False):
    report = work(label + ".json")
    env = {INJECTION: "1"} if injection else {}
    proc = run_cli("timeline_dump", "--project-load", project(), "--scrub", WALK,
                   "--edit-key", "%d:%d:%s:%s" % (EDIT_AT, EDIT_AT, bone, shift),
                   "--digest", str(READ_FRAME), "--output", report, env=env)
    if not os.path.isfile(report):
        raise AssertionError("the dump %s wrote no report at all (rc=%d):\n%s\n%s"
                             % (label, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    if not document.get("ok"):
        raise AssertionError("the dump %s did not hold up: %s" % (label, fold(document.get("error"))))
    return {"document": document, "stdout": proc.stdout, "stderr": proc.stderr, "returncode": proc.returncode}


_RUNS = {}


def named_run(label, bone, shift, injection=False):
    key = (label, injection)
    if key not in _RUNS:
        _RUNS[key] = a_run(label, bone, shift, injection)
    return _RUNS[key]


def models_of(document, where):
    count = document.get("instances")
    if not isinstance(count, int) or isinstance(count, bool) or count < 2:
        raise AssertionError("%s: this run holds %r instance(s) and this module needs two" % (where, count))
    return count


def rows_of(document, cell, where):
    rows = document.get(cell)
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the report carries no %r rows (it reads %r): the per-model account this module"
                             " reads cannot be read at all" % (where, cell, rows))
    for index, value in enumerate(rows):
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: %s[%d] is not a whole number (it reads %r)"
                                 % (where, cell, index, value))
    return rows


def cell(document, name, where):
    value = document.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("%s: this reading carries no whole number in %r (it reads %r)" % (where, name, value))
    return value


def one_model_lost_nothing(run, where):
    """一：只有被编辑的那一份模型的答案被拿走，另一份还在命中；世界没被碰。"""
    problems = []
    document = run["document"]
    models = models_of(document, where)
    hits = rows_of(document, HITS_CELL, where)
    lost = rows_of(document, LOST_CELL, where)
    if len(hits) != models or len(lost) != models:
        problems.append("%s: the two accounts carry %d / %d cell(s) for %d model(s): one reading of them is one"
                        " cell per model" % (where, len(hits), len(lost), models))
    if len(lost) == models and lost[0] != 0:
        problems.append("%s: the model the edit never named lost its answer %d time(s) in the cache (it reads %r,"
                        " expected 0 in the first cell): one model's edit must not take another model's half of an"
                        " entry away" % (where, lost[0], lost))
    if len(lost) == models and lost[1] < 1:
        problems.append("%s: the model the edit named lost its answer %d time(s) (it reads %r): the entry of the"
                        " frame the key was written on was made from the edit data BEFORE that write, so it cannot"
                        " answer for that model any more" % (where, lost[1], lost))
    if len(hits) == models and hits[0] <= hits[1]:
        problems.append("%s: the two models answered %r hit(s) and the model the edit never named is not ahead of"
                        " the edited one: the visits after the edit are one hit for the model whose half is still"
                        " the entry's and one loss for the other" % (where, hits))
    if cell(document, "rewinds", where) != 0:
        problems.append("%s: the edit that names a bone no rigid body hangs on rebuilt the world %d time(s)"
                        % (where, cell(document, "rewinds", where)))
    touched = cell(document, "world_edits_touched", where)
    untouched = cell(document, "world_edits_untouched", where)
    if (touched, untouched) != (0, 1):
        problems.append("%s: the two edit cells read touched=%d untouched=%d, expected 0 and 1 (this run was asked"
                        " for exactly one edit and it names a bone no rigid body hangs on)"
                        % (where, touched, untouched))
    return problems


def the_whole_entry_went(run, where):
    """二：编辑碰得到物理时，f 及之后整条条目作废，两份模型都在逐模型失效格里。"""
    problems = []
    document = run["document"]
    models = models_of(document, where)
    lost = rows_of(document, LOST_CELL, where)
    if len(lost) != models:
        problems.append("%s: the invalidations carry %d cell(s) for %d model(s)" % (where, len(lost), models))
    if len(lost) == models and min(lost) < 1:
        problems.append("%s: the per-model invalidations read %r and a model the physics world changed under still"
                        " has its answer: the world is one for the whole scene, so an edit that reaches it takes"
                        " every entry away from every model" % (where, lost))
    if len(lost) == models and len(set(lost)) != 1:
        problems.append("%s: the per-model invalidations read %r: an entry that is taken away is taken away for"
                        " every model it carries, so the two cells cannot differ" % (where, lost))
    if cell(document, "rewinds", where) < 1:
        problems.append("%s: rewinds reads %d, expected at least 1 (the bone the edit named carries a rigid body,"
                        " so the world is discarded and runs again)" % (where, cell(document, "rewinds", where)))
    touched = cell(document, "world_edits_touched", where)
    untouched = cell(document, "world_edits_untouched", where)
    if (touched, untouched) != (1, 0):
        problems.append("%s: the two edit cells read touched=%d untouched=%d, expected 1 and 0"
                        % (where, touched, untouched))
    return problems


def frames_of(document):
    return [(sample.get("frame"), sample.get("pose_sha256")) for sample in document.get("requests") or []]


class TheEditedModelIsTheOnlyOneForgottenTest(unittest.TestCase):
    """一：编辑非宿主骨，另一份模型仍命中。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = named_run("non-host", NON_HOST_BONE, NON_HOST_SHIFT)

    def test_only_the_named_model_loses_its_answer(self):
        problems = one_model_lost_nothing(self.reading, "the run that edits a bone no rigid body hangs on")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T357] A: non-host edit -> hits %r, invalidations %r, rewinds=%r, touched/untouched=%r/%r"
              % (rows_of(self.reading["document"], HITS_CELL, "A"),
                 rows_of(self.reading["document"], LOST_CELL, "A"),
                 self.reading["document"].get("rewinds"), self.reading["document"].get("world_edits_touched"),
                 self.reading["document"].get("world_edits_untouched")))

    def test_the_edit_really_wrote_a_key_into_the_second_model(self):
        lines = [line for line in self.reading["document"].get("log") or [] if "wrote it through the write-back" in line]
        self.assertTrue(lines, "this run names no line about the key it was asked to write, so the two accounts above"
                               " are read off a run that edited nothing: %r"
                      % ((self.reading["document"].get("log") or [])[-4:],))
        self.assertTrue(any("model 1" in line for line in lines),
                        "the key did not land on model 1 (the pendulum): %r" % (lines[:2],))
        print("[T357] B: %s" % fold(lines[0], 200))


class TheEditThatReachesPhysicsTakesTheWholeEntryTest(unittest.TestCase):
    """二：编辑宿主骨，整条条目作废，两份模型都在失效格里。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = named_run("host", HOST_BONE, HOST_SHIFT)

    def test_both_models_lose_the_entry(self):
        problems = the_whole_entry_went(self.reading, "the run that edits a bone a rigid body hangs on")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T357] C: host edit -> invalidations %r, hits %r, rewinds=%r"
              % (rows_of(self.reading["document"], LOST_CELL, "C"),
                 rows_of(self.reading["document"], HITS_CELL, "C"), self.reading["document"].get("rewinds")))


class TheWholeEntryInjectionIsRedTest(unittest.TestCase):
    """三：把失效退回"整条清空"，第一条必红；两臂字节与摘要逐位相同。"""

    @classmethod
    def setUpClass(cls):
        cls.clean = named_run("non-host", NON_HOST_BONE, NON_HOST_SHIFT)
        cls.injected = named_run("non-host-injected", NON_HOST_BONE, NON_HOST_SHIFT, injection=True)
        print("[T357] D: injected -> hits %r, invalidations %r (clean: %r / %r)"
              % (rows_of(cls.injected["document"], HITS_CELL, "D"),
                 rows_of(cls.injected["document"], LOST_CELL, "D"),
                 rows_of(cls.clean["document"], HITS_CELL, "D"),
                 rows_of(cls.clean["document"], LOST_CELL, "D")))

    def test_the_control_arm_is_green(self):
        problems = one_model_lost_nothing(self.clean, "the arm without the injection")
        self.assertEqual(problems, [], "the arm without the injection is already red, so it cannot be the"
                                       " control:\n" + "\n".join(problems))

    def test_the_injected_arm_turns_the_first_item_red(self):
        problems = one_model_lost_nothing(self.injected, "the injected arm")
        self.assertTrue(problems, "with the invalidation put back to 'the whole entry goes' the first item is still"
                                  " green: nothing was judged")
        joined = " ".join(problems)
        for needle in ("lost its answer", "answered"):
            self.assertIn(needle, joined, "the red does not name what it is about (%r): %r" % (needle, problems))
        print("[T357] E: the red names: %s" % problems[0][:220])

    def test_the_two_arms_hand_out_the_same_bytes(self):
        self.assertEqual(frames_of(self.injected["document"]), frames_of(self.clean["document"]),
                         "the two arms do not hand out the same pose watermark frame by frame: what the per-model"
                         " invalidation keeps is not allowed to change a byte")
        self.assertEqual(self.injected["document"].get("named_digests"),
                         self.clean["document"].get("named_digests"),
                         "the two arms do not hand out the same named content digest(s)")
        print("[T357] F: %d frame(s) and %d named digest(s) are byte for byte the same in the two arms"
              % (len(frames_of(self.clean["document"])), len(self.clean["document"].get("named_digests") or {})))

    def test_the_injection_says_out_loud_that_it_is_one(self):
        lines = [line for line in self.injected["document"].get("log") or [] if INJECTION in line]
        self.assertTrue(any("TEST INJECTION" in line for line in lines),
                        "the arm that was injected carries no line naming %s as a TEST INJECTION: %r"
                        % (INJECTION, lines))
        self.assertFalse(any(INJECTION in line for line in self.clean["document"].get("log") or []),
                         "the arm without the injection names it anyway")


if __name__ == "__main__":
    unittest.main(verbosity=2)
