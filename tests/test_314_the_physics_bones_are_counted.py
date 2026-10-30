#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01：物理侧先长出自己的账（骨那一半）。

这一条判什么：

一、两模型、只有一份带刚体的工程上，探针每一帧的读数里"这一帧碰到的骨数"只算那份带刚体模型的骨：
   它大于 0，又严格小于那份模型自己的骨数（同一份模型单独跑一遍的骨行数），而同一帧的骨行里两份模型的骨
   都在 —— 所以这一格既不是空的，也不是"把骨行数抄一遍"。"跳过的无刚体模型数"是 1。
   这几条读数换了定义也仍然成立（谁算"碰到"由同批的另一条判据钉住），这一条钉的是这一格的形状：
   只有带刚体的模型进它，且它不随骨行数走。
二、预滚插值的骨访问次数与盒快照构建次数各是一格：没有预滚时前者是 0，有预滚时大于 0，且同一个预滚在
   3 帧与 6 帧两趟里读同一个数 —— 所以它不是每帧一次的账。盒快照那一格（票 10 改形）：帧里每一帧都读 0
   （帧内没有人点名），探针收尾打印命名读数时才建，改由 box_builds.snapshots 读，两趟帧数不同而它相同。
三、反证（判据这一侧把读数改坏，产品里没有为它留开关）：把干净那一趟每一帧的骨访问那一格在内存里改成 0，
   第一条判词必红并点名那一格、期望值与实际值；改坏的只有那一格，其余三格与帧字节（刚体与骨行）逐位相同。

不判什么：这些格只说明遍历规模，不说明耗时（这一条不取钟、不 sleep）；不判"碰到"的准确数目（宿主骨那一份在
同批 06 的 test_317 里，这一条只要它不是全部骨）；不判这两格在未来的票之后取什么值（07/09 会让它们动）。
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

TMP = tmp_root.tmp_dir("t314-physics-bones")

#: 带刚体的那一份（两份刚体、一个关节）与没有刚体的那一份（零刚体）。
HOLDS_BODIES = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
NO_BODIES = os.path.join(ROOT, "assets", "fixtures", "append-keys.pmx")

SUBSTEPS = 2
FRAMES = 3
LONGER = 6
PREROLL = "2,3"
NO_PREROLL = "0,0"
#: 这一条读的那四格（顺序按它们读起来的样子排，不按产品里声明的次序）。
CELLS = ("bones_touched", "models_skipped", "preroll_bone_reads", "box_snapshots")


def probe(name, argv, env=None):
    """跑一次 physics_probe，把它写下的 --output 文档读回来（读不到就是 None）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = run_cli("physics_probe", *argv, "--output", path, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def two_models(name, frames, preroll, env=None):
    return probe(name, ["--model", HOLDS_BODIES, "--model2", NO_BODIES, "--frames", str(frames),
                        "--substeps", str(SUBSTEPS), "--preroll", preroll], env)


def one_model():
    return probe("one-model", ["--model", HOLDS_BODIES, "--frames", str(FRAMES),
                               "--substeps", str(SUBSTEPS), "--preroll", NO_PREROLL])


def frames_of(data, where):
    frames = (data or {}).get("frames")
    if not isinstance(frames, list) or not frames:
        raise AssertionError("%s: the probe's reading carries no frames section (it reads %r): the per-frame cells"
                             " of this criterion cannot be read at all" % (where, frames))
    return frames


def cell(frame, name, where, frame_index):
    if name not in frame:
        raise AssertionError("%s: frame %d of the reading carries no %r cell (it reads %r): this cell is what the"
                             " criterion is about" % (where, frame_index, name, frame))
    return frame[name]


def bone_count_of_the_model(one, where):
    """那份带刚体的模型有几根骨：等于它单独跑一遍时一帧的骨行数（产品自己的读数）。"""
    rows = frames_of(one, where)[0].get("bones")
    if not isinstance(rows, list) or not rows:
        raise AssertionError("%s: the single-model run reads no bone rows (%r): the expected bone count of this"
                             " criterion would be a number this module made up" % (where, rows))
    return len(rows)


def bone_problems(two, one, where):
    """一、这一帧碰到的骨数只算带刚体的那份模型，且不是它的骨行数；跳过的是 1 份。"""
    problems = []
    bones = bone_count_of_the_model(one, where + " single-model arm")
    frames = frames_of(two, where)
    total_rows = len(frames[0].get("bones") or [])
    if total_rows <= bones:
        problems.append("%s: the two-model run reads %d bone row(s) and the single-model run %d: the model with no"
                        " rigid body carries no bones of its own, so 'its bones are kept out of the count' cannot be"
                        " judged on this document" % (where, total_rows, bones))
    for at, frame in enumerate(frames):
        touched = cell(frame, "bones_touched", where, at)
        if not isinstance(touched, int) or isinstance(touched, bool) or not 0 < touched < bones:
            problems.append("%s: frame %d reads bones_touched=%r, expected a whole number from 1 to %d (more than"
                            " none, and fewer than the %d bone(s) the one model that holds the rigid bodies carries):"
                            " got %r" % (where, at, touched, bones - 1, bones, touched))
        skipped = cell(frame, "models_skipped", where, at)
        if skipped != 1:
            problems.append("%s: frame %d reads models_skipped=%r, expected 1 (the project holds two models and one"
                            " of them declares no rigid body): got %r" % (where, at, skipped, skipped))
    return problems


def frame_bytes(two, where):
    """这一份读数的帧字节：刚体行与骨行（反证不许动它们）。"""
    return [(frame.get("frame"), frame.get("bodies"), frame.get("bones"))
            for frame in frames_of(two, where)]


def asked_snapshots(data, where):
    """收尾那次点名之后产品自己报的盒快照份数（帧里那一格到那时已经读过了）。"""
    builds = (data or {}).get("box_builds")
    if not isinstance(builds, dict) or "snapshots" not in builds:
        raise AssertionError("%s: the probe's reading carries no box_builds section (it reads %r): the count after the"
                             " report asked for the named reading is what this item is about" % (where, builds))
    value = builds["snapshots"]
    if not isinstance(value, int) or isinstance(value, bool):
        raise AssertionError("%s: box_builds.snapshots is not a whole number (it reads %r)" % (where, value))
    return value


def preroll_and_box_problems(two, longer, preroll, preroll_long):
    """二：预滚的那一格不是每帧一次的账，盒快照在帧里一个也不建、收尾点名时才建。"""
    problems = []
    for at, frame in enumerate(frames_of(two, "no pre-roll")):
        reads = cell(frame, "preroll_bone_reads", "the run without a pre-roll", at)
        if reads != 0:
            problems.append("the run with the pre-roll switched off reads preroll_bone_reads=%r on frame %d,"
                            " expected 0: no pre-roll ran, so its interpolation read no bone at all"
                            % (reads, at))
    prerolled = [cell(frame, "preroll_bone_reads", "the run with a pre-roll", at)
                 for at, frame in enumerate(frames_of(preroll, "with a pre-roll"))]
    if not prerolled or min(prerolled) <= 0:
        problems.append("the run with a pre-roll of %s reads preroll_bone_reads=%r, expected more than 0: the"
                        " interpolation of a pre-roll that ran reads bones, so a zero here would be a counter"
                        " that never moves" % (PREROLL, prerolled))
    longer_prerolled = [cell(frame, "preroll_bone_reads", "the long run with a pre-roll", at)
                        for at, frame in enumerate(frames_of(preroll_long, "long with a pre-roll"))]
    if prerolled and longer_prerolled and prerolled[-1] != longer_prerolled[-1]:
        problems.append("the same pre-roll reads %r bone access(es) over %d frame(s) and %r over %d: the pre-roll"
                        " is paid once when the world is built, not once per frame"
                        % (prerolled[-1], FRAMES, longer_prerolled[-1], LONGER))
    for name, data in (("the run without a pre-roll", two), ("the longer run", longer),
                       ("the run with a pre-roll", preroll)):
        snapshots = [cell(frame, "box_snapshots", name, at) for at, frame in enumerate(frames_of(data, name))]
        if max(snapshots) != 0:
            problems.append("%s reads box_snapshots=%r, expected 0 on every frame: a frame end asks for no named"
                            " reading, so no box snapshot is built inside the driven frames"
                            % (name, snapshots))
    short = asked_snapshots(two, "the short run")
    long_run = asked_snapshots(longer, "the long run")
    if short <= 0:
        problems.append("the short run reads box_builds.snapshots=%r after the probe asked, expected more than 0:"
                        " the probe prints the two named feasibility lines, so a zero here would be a counter that"
                        " never moves" % (short,))
    if short != long_run:
        problems.append("the box snapshot count reads %r over %d frame(s) and %r over %d: it is paid when somebody"
                        " asks for the reading, not once per frame" % (short, FRAMES, long_run, LONGER))
    return problems


def premise(proc, data, where):
    if proc.returncode != 0 or "[FAIL]" in (proc.stdout or ""):
        raise AssertionError("%s: physics_probe failed (rc=%d):\n%s\n%s"
                             % (where, proc.returncode, proc.stdout, proc.stderr))
    if data is None:
        raise AssertionError("%s: physics_probe wrote no --output document:\n%s" % (where, proc.stdout))


class ThePhysicsBonesAreCountedPerFrame(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.one_proc, cls.one = one_model()
        cls.two_proc, cls.two = two_models("two-%d" % FRAMES, FRAMES, NO_PREROLL)
        cls.longer_proc, cls.longer = two_models("two-%d" % LONGER, LONGER, NO_PREROLL)
        cls.preroll_proc, cls.preroll = two_models("preroll-%d" % FRAMES, FRAMES, PREROLL)
        cls.preroll_long_proc, cls.preroll_long = two_models("preroll-%d" % LONGER, LONGER, PREROLL)
        for tag, proc, data in (("single-model", cls.one_proc, cls.one),
                                ("two-model", cls.two_proc, cls.two),
                                ("two-model long", cls.longer_proc, cls.longer),
                                ("two-model with a pre-roll", cls.preroll_proc, cls.preroll),
                                ("two-model long with a pre-roll", cls.preroll_long_proc, cls.preroll_long)):
            premise(proc, data, tag)

    def test_the_touched_bones_are_those_of_the_model_that_holds_bodies(self):
        problems = bone_problems(self.two, self.one, "the two-model run")
        bodies = (self.two.get("instances") or [{}, {}])[1].get("rigid_body_count")
        if bodies != 0:
            problems.append("the two-model run says its second model declares %r rigid bod(y/ies), expected 0: its"
                            " 'models_skipped' arm would be reading about a model that does hold bodies" % (bodies,))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T314] A: bones_touched=%r models_skipped=%r against %d bone row(s) over both models and %d bone(s)"
              " in the one model that holds the rigid bodies"
              % (frames_of(self.two, "A")[0].get("bones_touched"),
                 frames_of(self.two, "A")[0].get("models_skipped"),
                 len(frames_of(self.two, "A")[0].get("bones") or []),
                 bone_count_of_the_model(self.one, "A")))

    def test_the_preroll_and_the_box_snapshots_are_not_paid_per_frame(self):
        problems = preroll_and_box_problems(self.two, self.longer, self.preroll, self.preroll_long)
        self.assertEqual(problems, [], "\n".join(problems))
        prerolled = [cell(frame, "preroll_bone_reads", "the run with a pre-roll", at)
                     for at, frame in enumerate(frames_of(self.preroll, "with a pre-roll"))]
        print("[T314] B: preroll_bone_reads %r without a pre-roll, %r with %s; box_snapshots 0 on every driven frame"
              " and %r built when asked, over %d and %d frame(s)"
              % (frames_of(self.two, "B")[0].get("preroll_bone_reads"), prerolled[-1], PREROLL,
                 asked_snapshots(self.two, "B"), FRAMES, LONGER))


def doctored(data, edit):
    """判据这一侧的那份假读数：只改 edit 点名的几格，其余字节原样带过来。"""
    copy = json.loads(json.dumps(data))
    edit(copy)
    return copy


def changed_cells(left, right, where):
    """两份读数里哪几格不一样（反证要能说出它只动了想动的那一格）。"""
    return sorted({name for one, other in zip(frames_of(left, where), frames_of(right, where))
                   for name in CELLS if one.get(name) != other.get(name)})


class TheDoctoredBoneAccessCellIsRed(unittest.TestCase):
    """反证：把骨访问那一格在内存里改坏，第一条必红，其余读数一格不动。"""

    @classmethod
    def setUpClass(cls):
        cls.one_proc, cls.one = one_model()
        cls.free_proc, cls.free = two_models("free", FRAMES, NO_PREROLL)
        cls.stuck = doctored(cls.free, lambda data: [frame.__setitem__("bones_touched", 0)
                                                     for frame in frames_of(data, "the doctored copy")])
        premise(cls.one_proc, cls.one, "single-model arm")
        premise(cls.free_proc, cls.free, "the arm whose reading is doctored")

    def test_the_doctored_run_turns_the_first_item_red(self):
        problems = bone_problems(self.stuck, self.one, "the doctored run")
        self.assertTrue(problems, "the bone access cell was doctored to 0 and the criterion stayed green:\n%s"
                        % (self.free_proc.stdout,))
        joined = "\n".join(problems)
        self.assertIn("bones_touched", joined,
                      "the red does not name the cell it is about:\n%s" % joined)
        self.assertIn("expected", joined, "the red does not name what was expected:\n%s" % joined)
        self.assertIn("got 0", joined, "the red does not name what the doctored reading carries:\n%s" % joined)
        print("[T314] C: the doctored arm is red on the cell it changed: %s" % problems[0][:200])

    def test_a_frame_that_pays_a_box_snapshot_turns_the_second_item_red(self):
        """第二条的反证（判据这一侧把读数改坏）：帧里那一格与收尾的份数改成"每到一个点就建"，第二条必红。"""
        two = two_models("free-boxed", FRAMES, NO_PREROLL)[1]
        longer = two_models("free-boxed-long", LONGER, NO_PREROLL)[1]
        preroll = two_models("preroll-boxed", FRAMES, PREROLL)[1]
        preroll_long = two_models("preroll-boxed-long", LONGER, PREROLL)[1]
        clean = preroll_and_box_problems(two, longer, preroll, preroll_long)
        self.assertEqual(clean, [], "the clean readings are red on this predicate:\n%s" % "\n".join(clean))
        boxed = doctored(two, lambda data: [frame.__setitem__("box_snapshots", 2)
                                            for frame in frames_of(data, "the doctored frames")])
        problems = preroll_and_box_problems(boxed, longer, preroll, preroll_long)
        self.assertTrue(problems, "a frame that reads box_snapshots=2 stayed green on the second item")
        self.assertIn("box_snapshots", "\n".join(problems), "the red does not name the cell it is about")
        self.assertIn("expected 0", "\n".join(problems), "the red does not name what was expected")
        self.assertIn("[2, 2, 2]", "\n".join(problems), "the red does not name what the doctored reading carries")
        counted = doctored(longer, lambda data: data["box_builds"].__setitem__("snapshots", 4))
        counted_problems = preroll_and_box_problems(two, counted, preroll, preroll_long)
        self.assertTrue(counted_problems, "a rebuild that pays four snapshots stayed green on the second item")
        self.assertIn("the box snapshot count reads", "\n".join(counted_problems),
                      "the red does not name the count it is about")
        print("[T314] D: doctored box_snapshots=2 -> %s | doctored snapshots=4 -> %s"
              % (problems[0][:160], counted_problems[0][:160]))

    def test_the_doctoring_moves_no_other_cell_and_no_frame_byte(self):
        problems = []
        moved = changed_cells(self.free, self.stuck, "the arm whose reading is doctored")
        if moved != ["bones_touched"]:
            problems.append("the doctored reading differs from the clean one in %r: the counter-proof was meant to"
                            " change bones_touched and nothing else" % (moved,))
        if frame_bytes(self.free, "free") != frame_bytes(self.stuck, "doctored"):
            problems.append("the doctored reading carries other rigid body / bone bytes than the clean one: the"
                            " counter-proof must not change anything but the one cell it changes")
        self.assertEqual(problems, [], "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
