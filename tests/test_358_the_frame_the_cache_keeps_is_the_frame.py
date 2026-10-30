#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09：条目仍是一帧一条、含全部模型的结果，而缓存只是加速 —— 它一个字节都不改。

一份两模型的工程（产品自己存的两份一模型工程拼起来：模型 0 是碰撞对，模型 1 是单摆），同一条走法
0,0,3,3 加一次写进模型 1 的编辑，两份工程只差工程文件里那一格 frame_cache：

一、字节：开着缓存那一臂与关掉缓存那一臂交出同样的点名内容摘要，并且凡是两臂都记下姿态水印的那几帧，
   水印逐位相同（命中之后的那一帧就是重算出来的那一帧）；而这一次编辑真的动了那一帧（与没有编辑的
   同一趟走法相比摘要不同），所以这一条判的不是空气。
二、形状（实施决定四：一帧一条、含全部模型、里面不放蒙皮）：
   a) 一条被答上的帧对每一份模型各算一次命中：没有编辑的那一趟里，逐模型命中之和等于整批命中乘模型数，
      逐模型失效两格都是 0；
   b) 条目里不放蒙皮：那一趟没有点名任何内容摘要，于是蒙皮次数两格都是 0 —— 命中交回来的是骨与形态权重，
      要蒙的话得有人蒙（摘要那一路自己蒙，它才记账）。
三、世界那一侧：这一次编辑碰不到物理，逐模型失效不重建世界（rewinds 是 0、每一帧的 world_replayed 是 0、
   没有一帧被 rewound），编辑之后那一刻也不重跑求值（evaluations 不涨）—— 那一帧的答案已经在手里，世界也
   站在它上面；"命中之后世界仍要重放"这条边界因此照旧成立：缓存代替不了世界，它只回答这一帧。

期望值从哪来：模型数由报告自己那一段（instances）回答；"缓存开着/关着"由报告那一格 frame_cache 回答；
编辑前后那一帧的摘要都由产品自己算。

判不了什么

- 不判"省下了哪一份重算"：这一条判的是字节与形状，不是代价（代价那一条在 bench 里，只记不判）。
- 不判相机轨、时间轴、场景对象的编辑：这一趟没有那扇门。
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

TMP = tmp_root.tmp_dir("t358-the-frame-the-cache-keeps-is-the-frame")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
PAIR = os.path.join(FIXTURES, "collision-pair.pmx")
PAIR_MOTION = os.path.join(FIXTURES, "collision-pair.vmd")
PENDULUM = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PENDULUM_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")

SECOND_OFFSET = "2.5"
SECOND_IDENTITY = 2
PROFILE = "stable"

#   模型 1（单摆）的第 3 根骨：名下没有刚体，也没有宿主骨在它之下，所以这一次编辑碰不到物理。
NON_HOST_BONE = "先端"
EDIT_AT = 3
NON_HOST_SHIFT = "0.1,0.2,0.3"
WALK = "0,0,%d,%d" % (EDIT_AT, EDIT_AT)
DIGEST_FRAMES = (0, EDIT_AT)

HITS_CELL = "cache_hits_by_model"
LOST_CELL = "cache_invalidations_by_model"
INJECTIONS = ("MMDM_TIMELINE_WRITE_EDIT", "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD",
              "MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT", "MMDM_TIMELINE_INJECT_WORLD_INPUT",
              "MMDM_TIMELINE_INJECT_WORLD_INPUT_FRAME", "MMDM_CACHE_COUNTS_FROM_THE_BATCH",
              "MMDM_SUMMARY_SKINS_STAY_UNCOUNTED", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY")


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


def one_model_project(project, report, model, motion, frame_cache):
    os.makedirs(TMP, exist_ok=True)
    return save_one_model_project(project, report, CLI, model, motion, profile=PROFILE,
                                  frame_cache=frame_cache, scrub="0", cwd=ROOT)


def the_two_model_project(frame_cache):
    """产品自己存的两份一模型工程拼成一份两模型的：第二份换引用、沿 x 挪开、换一个身份。"""
    tag = "on" if frame_cache else "off"
    first = one_model_project(work("first-%s.project.json" % tag), work("first-%s.timeline.json" % tag), PAIR,
                              PAIR_MOTION, frame_cache)
    second = one_model_project(work("second-%s.project.json" % tag), work("second-%s.timeline.json" % tag), PENDULUM,
                               PENDULUM_MOTION, frame_cache)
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
    target = work("two-%s.project.json" % tag)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text[:end] + ",\n      " + renamed + text[end:])
    return target


_PROJECTS = {}


def project(frame_cache):
    if frame_cache not in _PROJECTS:
        _PROJECTS[frame_cache] = the_two_model_project(frame_cache)
    return _PROJECTS[frame_cache]


def a_run(label, frame_cache, edit, digest_frames=()):
    report = work(label + ".json")
    argv = ["timeline_dump", "--project-load", project(frame_cache), "--scrub", WALK, "--output", report]
    if edit:
        argv += ["--edit-key", "%d:%d:%s:%s" % (EDIT_AT, EDIT_AT, NON_HOST_BONE, NON_HOST_SHIFT)]
    if digest_frames:
        argv += ["--digest", ",".join(str(frame) for frame in digest_frames)]
    proc = run_cli(*argv)
    if not os.path.isfile(report):
        raise AssertionError("the dump %s wrote no report at all (rc=%d):\n%s\n%s"
                             % (label, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    if not document.get("ok"):
        raise AssertionError("the dump %s did not hold up: %s" % (label, fold(document.get("error"))))
    return {"document": document, "stdout": proc.stdout, "returncode": proc.returncode}


_RUNS = {}


def named_run(label, frame_cache, edit, digest_frames=()):
    key = (label,)
    if key not in _RUNS:
        _RUNS[key] = a_run(label, frame_cache, edit, digest_frames)
    return _RUNS[key]


def models_of(document, where):
    count = document.get("instances")
    if not isinstance(count, int) or isinstance(count, bool) or count < 2:
        raise AssertionError("%s: this run holds %r instance(s) and this module needs two" % (where, count))
    return count


def number(document, name, where):
    value = document.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("%s: this reading carries no whole number in %r (it reads %r)" % (where, name, value))
    return value


def rows_of(document, cell, where):
    rows = document.get(cell)
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the report carries no %r rows (it reads %r)" % (where, cell, rows))
    for index, value in enumerate(rows):
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: %s[%d] is not a whole number (it reads %r)" % (where, cell, index, value))
    return rows


def digest_of(document, frame):
    return (document.get("named_digests") or {}).get(str(frame))


def digest_problems(left, right, where):
    """两条臂点名的整帧摘要逐位相同；两臂都得真的点名了，否则比的是两个空格子。"""
    problems = []
    for frame in DIGEST_FRAMES:
        mine = digest_of(left, frame)
        other = digest_of(right, frame)
        if mine != other:
            problems.append("%s: frame %d: the content digest with the cache is %r while the same walk with the cache"
                            " off reads %r (the cache is only an accelerator: it must hand back the frame a"
                            " recomputation produces)" % (where, frame, mine, other))
        if not mine:
            problems.append("%s: frame %d: this run names no content digest, so this criterion compares two empty"
                            " cells" % (where, frame))
    return problems


def watermarks(document):
    return [(sample.get("frame"), sample.get("pose_sha256")) for sample in document.get("requests") or []]


class TheCachedFrameIsTheRecomputedFrameTest(unittest.TestCase):
    """一：命中之后交出的字节与关掉缓存重算的逐位相同，而编辑真的动了那一帧。"""

    @classmethod
    def setUpClass(cls):
        cls.on = named_run("bytes-on", True, True, DIGEST_FRAMES)
        cls.off = named_run("bytes-off", False, True, DIGEST_FRAMES)
        cls.plain = named_run("bytes-on-plain", True, False, DIGEST_FRAMES)
        print("[T358] A: on=%s off=%s hits=%r digests=%r | plain=%r"
              % (cls.on["document"].get("frame_cache"), cls.off["document"].get("frame_cache"),
                 cls.on["document"].get("cache_hits"), cls.on["document"].get("named_digests"),
                 cls.plain["document"].get("named_digests")))

    def test_the_cache_was_really_answering_this_run(self):
        self.assertIs(self.on["document"].get("frame_cache"), True, self.on["document"].get("frame_cache"))
        self.assertIs(self.off["document"].get("frame_cache"), False,
                      "the arm this criterion calls 'with the cache off' carries the cache on: %r"
                      % (self.off["document"].get("frame_cache"),))
        self.assertGreaterEqual(number(self.on["document"], "cache_hits", "the run with the cache on"), 1,
                                "the run this criterion compares answered nothing from the cache, so it is not the"
                                " arm it means: %s" % fold(self.on["document"].get("error")))

    def test_the_two_arms_hand_out_the_same_digests(self):
        problems = digest_problems(self.on["document"], self.off["document"], "the two arms")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_doctored_digest_is_red(self):
        """反证（改答案里的值）：把一臂里那一帧的摘要改掉，这一条必红。"""
        doctored = json.loads(json.dumps(self.on["document"]))
        doctored["named_digests"][str(EDIT_AT)] = "0" * 64
        problems = digest_problems(doctored, self.off["document"], "a doctored reading")
        self.assertTrue(problems, "a reading whose frame %d carries another digest is still judged as the frame the"
                                  " recomputation produces" % EDIT_AT)
        print("[T358] E: %s" % problems[0][:220])

    def test_the_two_arms_hand_out_the_same_pose_watermarks(self):
        problems = []
        left = watermarks(self.on["document"])
        right = watermarks(self.off["document"])
        if len(left) != len(right):
            problems.append("the two arms walked %d and %d request(s)" % (len(left), len(right)))
        for one, other in zip(left, right):
            if one[0] != other[0]:
                problems.append("the two arms walked different frames (%r vs %r)" % (one[0], other[0]))
                continue
            if not one[1] or not other[1]:
                #   一帧没有求值就没有姿态水印：那不是"字节不同"，是"这一趟什么都没有算"。
                if one[1] != other[1]:
                    problems.append("frame %s: one arm named a pose watermark (%r) and the other named none (%r)"
                                    % (one[0], one[1], other[1]))
                continue
            if one[1] != other[1]:
                problems.append("frame %s: the pose watermark with the cache is %r while the same walk with the"
                                " cache off reads %r" % (one[0], one[1], other[1]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_edit_moved_the_bytes_of_that_frame(self):
        edited = digest_of(self.on["document"], EDIT_AT)
        plain = digest_of(self.plain["document"], EDIT_AT)
        self.assertNotEqual(edited, plain,
                            "the key this run wrote did not change frame %d at all (%r), so the comparison above"
                            " is between two identical frames and judges nothing" % (EDIT_AT, edited))
        print("[T358] B: frame %d reads %s with the edit and %s without it" % (EDIT_AT, str(edited)[:16],
                                                                             str(plain)[:16]))


class TheEntryKeepsItsShapeTest(unittest.TestCase):
    """二：一帧一条、含全部模型、里面不放蒙皮。"""

    @classmethod
    def setUpClass(cls):
        cls.walk = named_run("shape", True, False)
        print("[T358] C: hits=%r invalidations=%r batch hits=%r skins=%r"
              % (cls.walk["document"].get(HITS_CELL), cls.walk["document"].get(LOST_CELL),
                 cls.walk["document"].get("cache_hits"),
                 [row.get("skins") for row in cls.walk["document"].get("model_usage") or []]))

    def test_one_answered_frame_answers_for_every_model(self):
        document = self.walk["document"]
        models = models_of(document, "the walk with nothing edited")
        hits = rows_of(document, HITS_CELL, "the walk with nothing edited")
        lost = rows_of(document, LOST_CELL, "the walk with nothing edited")
        batch = number(document, "cache_hits", "the walk with nothing edited")
        problems = []
        if len(hits) != models or len(lost) != models:
            problems.append("the two accounts carry %d / %d cell(s) for %d model(s): one reading of them is one"
                            " cell per model" % (len(hits), len(lost), models))
        if sum(hits) != batch * models:
            problems.append("the per-model hits sum to %d, the batch cell says %d answered frame(s), and the scene"
                            " holds %d model(s): one entry of a frame carries every model, so one answered frame is"
                            " one hit for each of them (%d expected)" % (sum(hits), batch, models, batch * models))
        if lost != [0] * models:
            problems.append("nothing was edited and a model still lost an answer in the cache: %r" % (lost,))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_hit_hands_back_no_skin(self):
        document = self.walk["document"]
        models = models_of(document, "the walk with nothing edited")
        skins = [row.get("skins") for row in document.get("model_usage") or []]
        self.assertEqual(len(skins), models, "the per-model rows carry %r skins cell(s) for %d model(s)"
                         % (skins, models))
        self.assertEqual(skins, [0] * models,
                         "a run whose frames are answered by the cache skins the models %r times without naming"
                         " a content digest: the entry carries bones and morph weights, not vertices" % (skins,))
        self.assertFalse(document.get("named_digests"),
                         "this run named a content digest (%r), and the skinning that digest does is counted: the"
                         " reading above would then be about that, not about the entry"
                         % (document.get("named_digests"),))


class TheWorldIsNotRebuiltTest(unittest.TestCase):
    """三：逐模型失效不重建世界，编辑之后那一刻也不重跑求值。"""

    @classmethod
    def setUpClass(cls):
        cls.reading = named_run("bytes-on", True, True, DIGEST_FRAMES)

    def test_the_edit_that_misses_physics_does_not_rebuild_the_world(self):
        document = self.reading["document"]
        problems = []
        if number(document, "rewinds", "the run with the edit") != 0:
            problems.append("rewinds reads %d, expected 0: the edit names a bone no rigid body hangs on, so the"
                            " world is kept and the cache's per-model invalidation may not take it with it"
                            % number(document, "rewinds", "the run with the edit"))
        replayed = [sample.get("world_replayed") for sample in document.get("requests") or []]
        if any(replayed):
            problems.append("a request replayed the world (%r): a frame the cache could not answer in full is still"
                            " this frame's answer, so nothing has to be put back" % (replayed,))
        if any(sample.get("rewound") for sample in document.get("requests") or []):
            problems.append("a request rewound the world: %r"
                            % ([(sample.get("frame"), sample.get("rewound")) for sample in document.get("requests") or []],))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_visit_after_the_edit_runs_no_evaluation(self):
        document = self.reading["document"]
        at_the_frame = [sample for sample in document.get("requests") or [] if sample.get("frame") == EDIT_AT]
        self.assertEqual(len(at_the_frame), 2,
                         "the walk stands on frame %d %d time(s), not twice: %r"
                         % (EDIT_AT, len(at_the_frame), [sample.get("frame") for sample in document.get("requests")
                                                         or []]))
        before, after = at_the_frame[0], at_the_frame[1]
        self.assertNotEqual(after.get("cache"), "hit",
                            "the visit after the edit was answered as a whole from the entry the edit moved under:"
                            " %s" % fold(json.dumps(after))[:600])
        self.assertEqual(after.get("evaluations"), before.get("evaluations"),
                         "the visit after the edit ran %r evaluation(s) over the %r it found: the frame's answer is"
                         " already in hand and the world stands on it"
                         % (after.get("evaluations"), before.get("evaluations")))
        self.assertEqual(after.get("world_frame_after"), EDIT_AT,
                         "the world is on frame %r after the visit, expected %d"
                         % (after.get("world_frame_after"), EDIT_AT))
        print("[T358] D: the visit after the edit -> cache=%r evaluations=%r world=%r replayed=%r"
              % (after.get("cache"), after.get("evaluations"), after.get("world_frame_after"),
                 after.get("world_replayed")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
