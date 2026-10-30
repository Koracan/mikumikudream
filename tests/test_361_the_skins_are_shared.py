#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 14：一份蒙皮只做一次，两个读者共用。

同一份两模型工程（产品自己存出来的那两份工程拼起来：tests/two_model_project_support.py 存的那一份带动作，
另一份是产品自己存下的"没有动作"的那一份），走产品自己的 timeline_dump：

- 第 0 份是那条动作推着走的模型（第 5 / 9 帧是两份不同的姿态），第 1 份没有动作，每一帧都是静置姿态。
- 每一趟点名的那几帧就是这一趟要的"读者"：产品在会话站上那一帧时算那一帧的内容摘要，而摘要读的是蒙皮结果。

于是同一帧被点名两次就是"两个读者要同一份蒙皮"。今天两份都要各蒙一遍（逐模型 skins 是 2），这一票之后第二
个读者读到的是第一个人留下的那一份（skins 停在 1）。

五条判据：

一、单个读者照旧付一次：点名一帧的摘要，每一份模型的 skins 各涨 1（不是 0），digests_computed 涨 1。
二、同一帧的第二个读者不再付：同一帧连续点名两次，每一份模型的 skins 与只点名一次时逐位相同，两趟交出来的
   那一帧摘要逐字相同（省下的那一遍不换任何一个字节）。
三、摘要那一侧与逐模型那几行读的是同一个数：摘要行上的 skins= 与 skins_per_model= 与报告里的
   model_usage / model_usage_totals 逐位相同（一处事实一处来源）。
四、只有蒙皮输入动了的那一份重蒙：第 5 帧与第 9 帧都点名摘要，被动作推着的那一份 skins 是 2，静置那一份
   仍是 1（它的姿态、形态权重与实例变换一个字节都没动）。
五、帧缓存开着与关掉是同一份读数：同一串请求加 --no-frame-cache，逐模型的 skins 与每一帧的摘要逐字相同。

判不了什么：把蒙皮号冻住那条反证（$MMDM_SKIN_SERIAL_FROZEN，住在 tests/test_362）随产品里那条分支一起删了
（票 02/04）：从外面伪造不出"冻住的蒙皮号"，所以那几臂连正控一起没有。它原来拦的是"每一读者都自己蒙一遍"，
现在由求值器只留一份逐模型蒙皮结果、读者拿同一个号这一处保证。

期望值从哪来：模型数由报告自己那一段（model_usage 的行数）回答；"这一份会动、那一份不动"来自工程自己的
动作（第 1 份没有动作）；"涨了几格"是 1，因为一次摘要对每一份模型蒙一遍（这一份的第一次）。

判不了什么

- 不判装配那一侧自己的蒙皮计数（appearance 的 skin_count / skin_count_by_model）：它数的是这一拍写了几个实例
  的顶点流，与逐模型 skins 是两个读者。今天装配根本不在 cpu 上蒙皮（两个渲染各自按骨矩阵流蒙），
  TimelineSession::skin_for_render 没有调用者，所以"装配那一半与摘要那一半今天各付一次"这个现场本仓造不出来：
  这一格能读到的两个读者，是"同一帧点名两次摘要"与"两个不同的帧各点名一次"。这一条写进票的 Report。
- 不判跨帧共享：一帧一份蒙皮是帧缓存条目的事（spec 实施决定五），本批不做；这一格判的是同一份输入。
- 不判内存峰值：这一票只让那一份结果留下来，多出来的内存不进任何读数。
- 不判墙钟：这一族一格时间也没有。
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

import tmp_root  # noqa: E402
from test_248_a_multi_model_project_survives_the_round_trip import with_a_second_document  # noqa: E402
from two_model_project_support import save_one_model_project  # noqa: E402

TMP = tmp_root.tmp_dir("t361-skins-shared")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
#: 第二份实例：一条没有动作的静置模型，也没有刚体，所以第 5 帧与第 9 帧的姿态逐字相同。
STATIC_MODEL = os.path.join("assets", "fixtures", "append-keys.pmx")
MOVING_FRAME = 5
OTHER_FRAME = 9
#: 反证：把这一票的共用退回去（每一份蒙皮都不认识自己，于是每个读者各蒙一遍）。
SKIN_FROZEN_INJECTION = "MMDM_SKIN_SERIAL_FROZEN"
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_MODEL_IDENTITY_FROM_POSITION",
              "MMDM_MODEL_COUNTS_FROM_THE_BATCH", "MMDM_MODEL_SLOTS_FROM_THE_BATCH",
              "MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH", "MMDM_CACHE_COUNTS_FROM_THE_BATCH",
              "MMDM_MODEL_FK_FROZEN", "MMDM_REPUBLISH_EVERY_MODEL", "MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH",
              "MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH", SKIN_FROZEN_INJECTION)
SKINS_CELL = re.compile(r" skins=(?P<total>\d+) ")
SKINS_PER_MODEL_CELL = re.compile(r" skins_per_model=(?P<rows>[0-9,]+) ")


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def work(name, where=TMP):
    os.makedirs(where, exist_ok=True)
    path = os.path.join(where, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv, env_extra=None):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(env_extra or {})
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


_PROJECT = {}


def the_two_model_project(frame_cache=True, where=TMP):
    """产品自己存的两份一模型工程拼成一份两模型工程：一份带动作、一份静置（第二份换一个身份）。

    两份都是产品存盘写出来的字节，这里只按 test_248 的那一处切法与拼接把它们接在一起。帧缓存是工程文件自己
    那一格（--no-frame-cache 与 --project-load 不许同时给），所以两张工程各存一次：这一票要判缓存开着与关掉
    是同一份读数（缓存只是加速，它不改一个字节）。
    """
    if (frame_cache, where) in _PROJECT:
        return _PROJECT[(frame_cache, where)]
    sandbox = os.path.join(where, "setup" if frame_cache else "setup-no-cache")
    os.makedirs(sandbox, exist_ok=True)
    moving = save_one_model_project(os.path.join(sandbox, "moving.project.json"),
                                    os.path.join(sandbox, "moving.timeline.json"), CLI,
                                    os.path.join(ROOT, MODEL), os.path.join(ROOT, MOTION), profile="none",
                                    frame_cache=frame_cache, cwd=ROOT)
    static = os.path.join(sandbox, "static.project.json")
    static_report = os.path.join(sandbox, "static.timeline.json")
    for path in (static, static_report):
        if os.path.isfile(path):
            os.remove(path)
    proc = run_cli("timeline_dump", "--model", STATIC_MODEL, "--profile", "none", "--scrub", "0",
                   "--output", static_report, "--project-save", static)
    if proc.returncode != 0 or not os.path.isfile(static):
        raise AssertionError("the static half of the two-model setup needs a project the product writes and the"
                             " product would not write one (rc=%d):\n%s\n%s"
                             % (proc.returncode, fold(proc.stdout), fold(proc.stderr)))
    _PROJECT[(frame_cache, where)] = with_a_second_document(moving, static,
                                                             os.path.join(sandbox, "two-model.project.json"))
    return _PROJECT[(frame_cache, where)]


def a_run(label, scrub, digest, frame_cache=True, env_extra=None, where=TMP):
    report = work(label + ".timeline.json", where)
    argv = ["timeline_dump", "--project-load", the_two_model_project(frame_cache, where), "--scrub", scrub]
    if digest:
        argv += ["--digest", digest]
    argv += ["--output", report]
    proc = run_cli(*argv, env_extra=env_extra)
    if not os.path.isfile(report):
        raise AssertionError("the dump %s wrote no report at all (rc=%d):\n%s\n%s"
                             % (label, proc.returncode, fold(proc.stdout), fold(proc.stderr)))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    return {"label": label, "document": document, "stdout": proc.stdout, "stderr": proc.stderr,
            "returncode": proc.returncode}


def rows_of(document, where):
    rows = document.get("model_usage")
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the report carries no model_usage rows (it reads %r): the per-model skin serial"
                             " cannot be read at all" % (where, rows))
    return rows


def skins_of(document, where):
    numbers = []
    for index, row in enumerate(rows_of(document, where)):
        value = row.get("skins")
        if not isinstance(value, int) or isinstance(value, bool):
            raise AssertionError("%s: model_usage[%d] carries no whole number in skins (it reads %r)"
                                 % (where, index, row))
        numbers.append(value)
    return numbers


def summary_line(stdout):
    for line in (stdout or "").splitlines():
        if "timeline dump: wrote " in line:
            return line.strip()
    return ""


def named_digest(document, frame, where):
    named = document.get("named_digests") or {}
    value = named.get(str(frame))
    if not isinstance(value, str) or len(value) != 64:
        raise AssertionError("%s: the run named no content digest for frame %d (named_digests reads %r)"
                             % (where, frame, named))
    return value


def digests_computed(document, where):
    value = document.get("digests_computed")
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("%s: the report carries no whole number in digests_computed (it reads %r)"
                             % (where, value))
    return value


def first_reader_problems(plain, once, where):
    """一：点名一帧的摘要，每一份模型的 skins 各涨 1，digests_computed 涨 1。"""
    problems = []
    before = skins_of(plain["document"], where + " without a digest")
    after = skins_of(once["document"], where + " with one digest")
    if len(before) != len(after):
        return ["%s: the two runs carry %d and %d model row(s), so they are not the same project"
                % (where, len(before), len(after))]
    grew = digests_computed(once["document"], where) - digests_computed(plain["document"], where)
    if grew != 1:
        problems.append("%s: naming one frame's content digest moved digests_computed by %d, expected 1: this arm"
                        " would compare two readings where no summary was computed" % (where, grew))
    for index, (was, now) in enumerate(zip(before, after)):
        if now - was != 1:
            problems.append("%s: model %d's skin serial went %d -> %d when one frame's content digest was named:"
                            " the summary is a reader of that model's skin, and its first read is one skin"
                            % (where, index, was, now))
    return problems


def second_reader_problems(once, twice, where):
    """二：同一帧的第二个读者一个 skins 也不涨，两趟交出来的那一帧摘要逐字相同。"""
    problems = []
    first = skins_of(once["document"], where + " with one reader")
    second = skins_of(twice["document"], where + " with two readers")
    if len(first) != len(second):
        return ["%s: the two runs carry %d and %d model row(s), so they are not the same project"
                % (where, len(first), len(second))]
    grew = digests_computed(twice["document"], where) - digests_computed(once["document"], where)
    if grew != 1:
        problems.append("%s: standing on the same frame a second time and naming its digest moved"
                        " digests_computed by %d, expected 1: this arm would compare two readings where the second"
                        " reader read nothing" % (where, grew))
    for index, (was, now) in enumerate(zip(first, second)):
        if now != was:
            problems.append("%s: model %d's skin serial went %d -> %d when the SAME frame's digest was named a"
                            " second time: the second reader of a skin the model already has pays no skin of its"
                            " own" % (where, index, was, now))
    if named_digest(once["document"], MOVING_FRAME, where + " with one reader") != named_digest(
            twice["document"], MOVING_FRAME, where + " with two readers"):
        problems.append("%s: frame %d's content digest moved when the second reader read the same skin: sharing a"
                        " skin must not change one byte of it" % (where, MOVING_FRAME))
    return problems


def summary_agrees_problems(run, where):
    """三：摘要行上的那两个数与报告里的逐模型那几行逐位相同。"""
    problems = []
    rows = skins_of(run["document"], where)
    totals = run["document"].get("model_usage_totals") or {}
    if totals.get("skins") != sum(rows):
        problems.append("%s: the batch skins=%r and the per-model rows %r sum to %d: the batch number is the sum of"
                        " the rows, not a second count" % (where, totals.get("skins"), rows, sum(rows)))
    line = summary_line(run["stdout"])
    if not line:
        return problems + ["%s: the run printed no timeline dump summary line at all:\n%s"
                           % (where, fold(run["stdout"]))]
    total = SKINS_CELL.search(line)
    per_model = SKINS_PER_MODEL_CELL.search(line)
    if total is None:
        problems.append("%s: the summary line carries no skins= cell (it reads %r)" % (where, line[-300:]))
    elif int(total.group("total")) != sum(rows):
        problems.append("%s: the summary line says skins=%s and the per-model rows %r sum to %d: the two faces of"
                        " one reading disagree" % (where, total.group("total"), rows, sum(rows)))
    if per_model is None:
        problems.append("%s: the summary line carries no skins_per_model= cell (it reads %r)"
                        % (where, line[-300:]))
    elif [int(cell) for cell in per_model.group("rows").split(",")] != rows:
        problems.append("%s: the summary line says skins_per_model=%s and the rows say %r: the summary's reading"
                        " of the skin count is the rows' own" % (where, per_model.group("rows"), rows))
    return problems


def moved_one_problems(two_frames, where):
    """四：两帧都点名，被动作推着的那一份付第二次，静置的那一份不付。"""
    problems = []
    rows = skins_of(two_frames["document"], where)
    if len(rows) != 2:
        return ["%s: the run carries %d model row(s) for a two-model project" % (where, len(rows))]
    computed = digests_computed(two_frames["document"], where)
    if computed != 2:
        problems.append("%s: naming two frames computed %d digest(s), expected 2: both frames have to be read for"
                        " this arm to say anything" % (where, computed))
    for frame in (MOVING_FRAME, OTHER_FRAME):
        named_digest(two_frames["document"], frame, where)
    if rows[0] != 2:
        problems.append("%s: the model the motion drives (scene index 0) reads skins=%d after two frames that pose"
                        " it differently, expected 2: its skin input moved, so its skin is another one"
                        % (where, rows[0]))
    if rows[1] != 1:
        problems.append("%s: the model with no motion (scene index 1) reads skins=%d after two frames whose pose,"
                        " morph weights and instance are the same bytes, expected 1: only the model whose skin"
                        " input moved pays another skin" % (where, rows[1]))
    return problems


def cache_changes_nothing_problems(cached, uncached, where):
    """五：同一串请求关掉帧缓存，逐模型的 skins 与每一帧的摘要逐字相同。"""
    problems = []
    live = skins_of(cached["document"], where + " with the frame cache")
    off = skins_of(uncached["document"], where + " without the frame cache")
    if live != off:
        problems.append("%s: the per-model skin serials are %r with the frame cache and %r without it: the cache"
                        " is an accelerator, not another answer" % (where, live, off))
    for frame in (MOVING_FRAME, OTHER_FRAME):
        if named_digest(cached["document"], frame, where + " with the frame cache") != named_digest(
                uncached["document"], frame, where + " without the frame cache"):
            problems.append("%s: frame %d's content digest differs with the frame cache on: a hit has to hand over"
                            " the same bytes a recompute does" % (where, frame))
    if "frame_cache=off" not in summary_line(uncached["stdout"]):
        problems.append("%s: the run that was told to leave the frame cache alone does not say frame_cache=off"
                        " (it reads %r)" % (where, summary_line(uncached["stdout"])[-300:]))
    return problems


_RUNS = {}


def the_run(key, scrub, digest, frame_cache=True, env_extra=None, where=TMP):
    if (key, where) not in _RUNS:
        _RUNS[(key, where)] = a_run(key, scrub, digest, frame_cache, env_extra, where)
    return _RUNS[(key, where)]


def plain_run(where=TMP):
    return the_run("plain", str(MOVING_FRAME), None, where=where)


def once_run(where=TMP):
    return the_run("once", str(MOVING_FRAME), str(MOVING_FRAME), where=where)


def twice_run(where=TMP):
    return the_run("twice", "%d,%d" % (MOVING_FRAME, MOVING_FRAME), str(MOVING_FRAME), where=where)


def two_frames_run(where=TMP):
    return the_run("two-frames", "%d,%d" % (MOVING_FRAME, OTHER_FRAME),
                   "%d,%d" % (MOVING_FRAME, OTHER_FRAME), where=where)


def two_frames_without_the_cache_run(where=TMP):
    return the_run("two-frames-no-cache", "%d,%d" % (MOVING_FRAME, OTHER_FRAME),
                   "%d,%d" % (MOVING_FRAME, OTHER_FRAME), frame_cache=False, where=where)


class TheSkinsAreSharedTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.plain = plain_run()
        cls.once = once_run()
        cls.twice = twice_run()
        cls.two_frames = two_frames_run()

    def test_the_first_reader_pays_once(self):
        """一：点名一帧的摘要，每一份模型的 skins 各涨 1。"""
        problems = first_reader_problems(self.plain, self.once, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T361] A: skins %r -> %r when frame %d's digest was named once"
              % (skins_of(self.plain["document"], "without a digest"),
                 skins_of(self.once["document"], "with one digest"), MOVING_FRAME))

    def test_the_second_reader_of_the_same_frame_pays_nothing(self):
        """二：同一帧的第二个读者一个 skins 也不涨，那一帧的摘要逐字相同。"""
        problems = second_reader_problems(self.once, self.twice, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T361] B: one reader %r -> two readers %r, digest %s"
              % (skins_of(self.once["document"], "one reader"),
                 skins_of(self.twice["document"], "two readers"),
                 named_digest(self.twice["document"], MOVING_FRAME, "two readers")))

    def test_the_summary_and_the_rows_carry_the_same_numbers(self):
        """三：摘要行的两格与逐模型那几行读的是同一个数。"""
        problems = summary_agrees_problems(self.twice, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T361] C: %s" % summary_line(self.twice["stdout"])[-260:])

    def test_only_the_model_whose_skin_moved_pays_again(self):
        """四：两帧都点名，只有蒙皮输入动了的那一份重蒙。"""
        problems = moved_one_problems(self.two_frames, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T361] D: frames %d and %d -> skins %r (model 0 = %s, model 1 = %s)"
              % (MOVING_FRAME, OTHER_FRAME, skins_of(self.two_frames["document"], "two frames"),
                 os.path.basename(MODEL), os.path.basename(STATIC_MODEL)))

    def test_the_frame_cache_changes_no_skin(self):
        """五：同一串请求关掉帧缓存，逐模型的 skins 与每一帧的摘要逐字相同。"""
        without = two_frames_without_the_cache_run()
        problems = cache_changes_nothing_problems(self.two_frames, without, "this run")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T361] E: with the cache %r / without it %r, frames %d and %d named"
              % (skins_of(self.two_frames["document"], "with the cache"),
                 skins_of(without["document"], "without the cache"), MOVING_FRAME, OTHER_FRAME))


class TheSkinsCanGoRedTest(unittest.TestCase):
    """反证（改答案里的值）：读数改一格，同一条判据必红并点名那一份模型。"""

    @classmethod
    def setUpClass(cls):
        cls.once = once_run()
        cls.twice = twice_run()
        cls.two_frames = two_frames_run()

    def doctored(self, run):
        return json.loads(json.dumps(run["document"]))

    def test_a_doctored_second_skin_of_the_same_frame_is_red(self):
        document = self.doctored(self.twice)
        document["model_usage"][0]["skins"] += 1
        red = second_reader_problems(self.once, {"document": document}, "a doctored reading")
        self.assertTrue(red, "a reading where the same frame's second reader skinned the model again is still"
                             " judged as shared")
        self.assertIn("model 0", " ".join(red))
        print("[T361] F: %s" % red[0][:220])

    def test_a_doctored_skin_of_the_model_that_did_not_move_is_red(self):
        document = self.doctored(self.two_frames)
        document["model_usage"][1]["skins"] = 2
        red = moved_one_problems({"document": document}, "a doctored reading")
        self.assertTrue(red, "a reading where the model that did not move was skinned again is still judged as"
                             " paying only for what changed")
        self.assertIn("scene index 1", " ".join(red))
        print("[T361] G: %s" % red[0][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
