#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一拍不再重建那些本该留住的东西：求值运行态、采样器的绑定、蒙皮的容器；姿态真的没变的一拍不重蒙、不重传。

判的只有产品自报的读数（一支器械 exe 驱动会话自己的那一拍，行形在 docs/agents/instrument-self-report.md）：
这一拍建了几次求值运行态与采样器、FK 那一趟／物理写回／写回之后那一趟各跑了几次、发布出去的那一份姿态
是第几份不同的姿态、装配蒙了几次、蒙皮写了几个顶点并为它们新建了几个容器、这一批的身份换过几次、以及
那一批顶点的摘要。不读源码文本，不取任何钟，不睡。

读数从哪儿来
------------
tests/test_265_the_beat_keeps_its_state.cpp 驱动产品的会话（窗口驱动的那一个 class），同一份会话走三种
"这一拍"：同一帧连推几拍（实时预览，物理每拍真的往前走）、换帧（导出预览）、一条候选姿态落在一根骨上
（拖动喂给求值的那一格）。每一份样机跑一遍，每个测点自报一行。

判什么
------
一，换帧不是每拍重建：走过若干帧之后，求值运行态只建过 1 次、采样器只绑过 1 次，而 FK 那一趟按帧数涨。
二，同一帧连推几拍：运行态与采样器都还是那 1 次，FK 那一趟一次也没重跑（同帧续走只走写回之后那一趟）。
三，姿态逐位没变的一拍：蒙皮次数与蒙到的顶点都是 0，交出去的那一批身份一次也没换过（同一批字节还在设备上）。
   对照臂：同一份脚本换一份物理真的在推骨的样机，每一拍都重蒙、每一拍都是新的一批。
四，蒙皮不再为每个顶点现造容器：顶点数差一个量级的两个样机上，每一拍新建的容器数与顶点数无关（第二拍起是 0），
   而蒙到的顶点数就是顶点数。
五，画面逐像素没变：播放那一拍、换帧那一帧、拖动那一份候选姿态与松手之后的那一批，顶点流的摘要就是它一直是的那几个。

为什么它仍然绿（产品换一种同样正确的写法）
------------------------------------------
一、二只判"建了几次"，不判它建在哪、用什么形状建：把运行态放进会话、放进求值器、或者换一份等价的数据结构都行。
三、四只判"这一拍做了没有"，不判怎么做到的：缓存、脏标记、还是别的去重都可以。
五判的是字节：换一种同样等价、但改了浮点运算顺序的写法会红 —— 那是"画面"这件事本身。

判不了什么
----------
- 上传字节数那一格不在这一支器械里：它要真窗口的 RHI。这里判的是它的上游那一格（批次身份没换 = 渲染核
  走的是"顶点流命中、一个字节也不传"那一条），字节本身由 test_178 在同一台真窗口上判同一条规则。
- 一拍的墙钟：时长只进 bench，这一条一格也没有。
- 采样器指纹的比较本身没有一格读数：这一条判的是"绑定没有重建"，不判那次比较花了多少。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import instrument_self_report as instrument  # noqa: E402

BUILD = os.environ.get("MMDM_BUILD") or os.path.join(ROOT, "build")
UNIT = os.path.join(BUILD, "beat_keeps_its_state_test.exe")
UNIT_HINT = ("build first (or set MMDM_BUILD): the target is beat_keeps_its_state_test, declared in"
             " src/session/CMakeLists.txt")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
STEPS = 3

#   四份样机，各有它要问的那件事：
#   still —— 物理世界每拍都往前走，而它的骨一根也不由物理写回（刚体数为 0）：姿态真的逐位没变的那一拍。
#   moving —— 物理真的在推骨：三的对照臂。
#   few / many —— 顶点数 4 与 32：四的那两臂。
STILL = "single-leg-ik"
MOVING = "single-joint-pendulum"
FEW = "arms-without-ik"
MANY = "content-rich"
FIXTURE_NAMES = (STILL, MOVING, FEW, MANY)
#   append —— 付与骨（test_c3 与 test_45 钉的那条路）：全量档收尾时在这个模型上抓到过一条姿态回归，所以它的
#   画面也钉在这里。
APPEND = "append-translate"

#   每个测点的名字：三趟脚本各一套前缀。
BEATS = "beats"
WALK = "walk"
DRAG = "drag"
POINTS = {
    BEATS: ["opened"] + ["beat-%d" % beat for beat in range(1, STEPS + 1)],
    WALK: ["opened"] + ["frame-%d" % frame for frame in range(1, STEPS + 1)],
    DRAG: ["opened", "dragged", "dropped"],
}

#   画面：这一批顶点流的摘要，逐条是改前那一版产品写出来的字节（见票里那一跑）。
PICTURE = {
    (MOVING, "beats/beat-3"): "2fc47e70bbd7a8f4e1899dba4f03a7e1eebbbd212ffc42b1cd29942107981230",
    ("deform-after-physics", "walk/frame-3"): "533c5b1527aceb5cabcb4c6e6327f08677f5d8ba2396901413ea1f185a5c2f50",
    (MANY, "drag/dragged"): "2464ceeac5dbe9c3ec638af56da517ef594682720a9005f8ae78263f16328bb9",
    (MANY, "drag/dropped"): "94fe72f58c9b66fffea9f2cab3871a0b97cf05f351fb68bb0ff728077c7ec84c",
    #   付与（append）那一族：付与骨的世界位置只由它父骨的初位移与这一帧的姿态决定，所以这几格是那条路上
    #   会被"状态没清干净 / 初位移只填了一次"改坏的东西。钉的是改前那一版产品的字节。
    (APPEND, "walk/frame-1"): "3109e241149a36a870873baac3f398718f51686c52ca728e9ca3afaa86e75231",
    (APPEND, "walk/frame-2"): "1edbc4baff4828c78fa3c4d985ad6d9a812871fdcc24efebc0a9571818f30c7d",
    (APPEND, "walk/frame-3"): "079d79e2b4c820d1edb1ac636e6eb8a08de436a57123d1980ce6426d94accbec",
    (APPEND, "drag/dragged"): "1071a9bf29863533e9db5db6e8851418ef2ba2b1c3ee6afd2b1f97b4fb086078",
}
PICTURE_FIXTURES = ("deform-after-physics", APPEND)


def names_of(fixture, scenario):
    return ["%s/%s" % (scenario, point) for point in POINTS[scenario]]


def rows_by_name(rows):
    return {row["name"]: row for row in rows}


def read_a_fixture(fixture):
    """一份样机的三趟读数：产品自己跑出来的那一拍（不读 src/，不读墙钟）。"""
    model = os.path.join(FIXTURES, "%s.pmx" % fixture)
    motion = os.path.join(FIXTURES, "%s.vmd" % fixture)
    reading = instrument.read(UNIT, cwd=ROOT, args=("--model", model, "--motion", motion, "--frame", "0",
                                                    "--steps", str(STEPS)), hint=UNIT_HINT)
    return reading, reading.keeps()


def missing_rows(rows):
    """这一份样机欠了哪几个测点：三趟脚本的起点与后两趟的每一点都在，换帧那几帧按动作长度给。"""
    by_name = rows_by_name(rows)
    wanted = names_of(BEATS, BEATS) + names_of(DRAG, DRAG) + ["%s/opened" % WALK]
    return [name for name in wanted if name not in by_name]


def state_problems(runs):
    """一 + 二：换帧与同帧连推若干拍，求值运行态与采样器都只建一次；那一拍真的跑了（FK 按帧数涨、写回按拍数涨）。"""
    problems = []
    walked_anywhere = []
    for fixture in runs:
        rows = runs[fixture]
        by_name = rows_by_name(rows)
        for name in sorted(by_name):
            row = by_name[name]
            if row["runtime_builds"] != 1:
                problems.append("%s: at %r the per-model evaluation state was built %d time(s), expected 1:"
                                " a trip on the same model and the same motion keeps it"
                                % (fixture, name, row["runtime_builds"]))
            if row["sampler_builds"] != 1:
                problems.append("%s: at %r the sampler was bound to a motion %d time(s), expected 1: the motion"
                                " and the model did not change" % (fixture, name, row["sampler_builds"]))
        beats = [by_name["%s/beat-%d" % (BEATS, beat)] for beat in range(1, STEPS + 1)]
        opened = by_name["%s/opened" % BEATS]
        for beat, row in enumerate(beats, 1):
            if row["write_backs"] != opened["write_backs"] + beat:
                problems.append("%s: after %d same-frame beat(s) the physics write-back ran %d time(s), expected"
                                " %d: the beats did not run, so nothing below them means anything"
                                % (fixture, beat, row["write_backs"], opened["write_backs"] + beat))
            if row["fk"] != opened["fk"]:
                problems.append("%s: the same-frame beat %d ran the whole evaluation's FK pass (%d -> %d):"
                                " the whole trip was redone on a beat that only advances the world"
                                % (fixture, beat, opened["fk"], row["fk"]))
            if row["beats"] != beat:
                problems.append("%s: the point named beat-%d says the world advanced %d time(s)"
                                % (fixture, beat, row["beats"]))
        walked = [by_name["%s/frame-%d" % (WALK, frame)] for frame in range(1, STEPS + 1)
                  if "%s/frame-%d" % (WALK, frame) in by_name];
        walked_anywhere.append(len(walked))
        walk_opened = by_name["%s/opened" % WALK]
        for frame, row in enumerate(walked, 1):
            if row["frames"] != frame:
                problems.append("%s: the point named frame-%d says the session walked %d frame(s)"
                                % (fixture, frame, row["frames"]))
            if row["fk"] != walk_opened["fk"] + frame:
                problems.append("%s: after walking %d frame(s) the FK pass ran %d time(s), expected %d: the frames"
                                " were never evaluated, so the counters above are vacuous"
                                % (fixture, frame, row["fk"], walk_opened["fk"] + frame))
    if max(walked_anywhere or [0]) < 2:
        problems.append("no fixture walked more than %d frame(s): \"a frame change does not rebuild the state per"
                        " frame\" is judged over nothing" % max(walked_anywhere or [0]))
    return problems


def pose_hold_problems(still_rows, moving_rows):
    """三：姿态逐位没变的一拍不重蒙、不重发；物理真的在推骨的那一份样机每拍都重蒙、都是新的一批。"""
    problems = []
    by_name = rows_by_name(still_rows)
    for beat in range(1, STEPS + 1):
        row = by_name["%s/beat-%d" % (BEATS, beat)]
        if row["skin_count"] != 0:
            problems.append("the beat %d of %r skinned %d time(s), expected 0: that model has no rigid body on a"
                            " bone, so the beat leaves every pose value bit for bit where it was"
                            % (beat, STILL, row["skin_count"]))
        if row["skinned_vertices"] != 0:
            problems.append("the beat %d of %r wrote %d vertex/vertices of the skinned stream, expected 0"
                            % (beat, STILL, row["skinned_vertices"]))
        if row["streams"] != 1:
            problems.append("the beat %d of %r handed over a new batch identity (the batch changed %d time(s),"
                            " expected 1): the vertex bytes are the same ones, so the render core has to hit and"
                            " transfer nothing" % (beat, STILL, row["streams"]))
        if row["pose_serial"] != 1:
            problems.append("the beat %d of %r published pose #%d while no pose value moved"
                            % (beat, STILL, row["pose_serial"]))
    control = rows_by_name(moving_rows)
    for beat in range(1, STEPS + 1):
        row = control["%s/beat-%d" % (BEATS, beat)]
        if row["skin_count"] < 1:
            problems.append("the control arm (%r) skinned %d time(s) on beat %d, expected at least 1: the physics"
                            " moves a bone there every beat, so the picture changes" % (MOVING, row["skin_count"], beat))
        if row["skinned_vertices"] < 1:
            problems.append("the control arm (%r) wrote no vertex on beat %d: a beat that changes the pose has to"
                            " skin it again" % (MOVING, beat))
        if row["streams"] != beat + 1:
            problems.append("the control arm (%r) changed the batch identity %d time(s) by beat %d, expected %d:"
                            " every beat there is a new picture" % (MOVING, row["streams"], beat, beat + 1))
    return problems


def container_problems(few_rows, many_rows):
    """四：第二拍起每一拍新建的容器数是 0，两个顶点数差一个量级的样机上都一样；蒙到的顶点数就是顶点数。"""
    problems = []
    few_by_name = rows_by_name(few_rows)
    many_by_name = rows_by_name(many_rows)
    few_vertices = 0
    many_vertices = 0
    judged = 0
    for name in sorted(many_by_name):
        many = many_by_name[name]
        few = few_by_name[name]
        many_vertices = max(many_vertices, many["skinned_vertices"])
        few_vertices = max(few_vertices, few["skinned_vertices"])
        if name.endswith("/opened"):
            continue
        for fixture, row in ((FEW, few), (MANY, many)):
            if row["skinned_vertices"] < 1:
                continue
            judged += 1
            if row["skin_containers"] != 0:
                problems.append("%s: the point %r built %d container(s) for %d vertex/vertices, expected 0: the"
                                " containers of this path belong to the caller and were already big enough"
                                % (fixture, name, row["skin_containers"], row["skinned_vertices"]))
    if judged < 4:
        problems.append("only %d point(s) of the two arms skinned anything: \"the containers do not grow with the"
                        " vertex count\" is judged over nothing" % judged)
    if few_vertices == 0 or many_vertices == 0:
        problems.append("this arm never skinned anything (%r: %d vertices, %r: %d)"
                        % (FEW, few_vertices, MANY, many_vertices))
    if many_vertices // max(few_vertices, 1) < 4:
        problems.append("the two arms carry %d and %d vertices: they are not an order of magnitude apart, so"
                        " \"does not grow with the vertex count\" is judged over nothing" % (few_vertices, many_vertices))
    return problems


def picture_problems(runs):
    """五：那几批顶点的字节还是改前那一份。"""
    problems = []
    for (fixture, name), wanted in sorted(PICTURE.items()):
        rows = runs.get(fixture)
        if rows is None:
            problems.append("no reading for %r: the picture of %r cannot be compared with what it was"
                            % (fixture, name))
            continue
        row = rows_by_name(rows).get(name)
        if row is None:
            problems.append("%r printed no %r point" % (fixture, name))
        elif row["batch"] != wanted:
            problems.append("%s at %r: the vertex stream is %s, and it was %s (the picture moved)"
                            % (fixture, name, row["batch"], wanted))
    return problems


def doctor(rows, name, cell, value):
    """把读数里的一格改掉：改了那一格，判决必须红（这一条判据不是空的）。"""
    out = []
    for row in rows:
        copy = dict(row)
        if copy["name"] == name:
            copy[cell] = value
        out.append(copy)
    return out


class TheBeatStopsRebuildingWhatItCouldKeepTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.readings = {}
        cls.runs = {}
        for fixture in FIXTURE_NAMES + PICTURE_FIXTURES:
            reading, rows = read_a_fixture(fixture)
            cls.readings[fixture] = reading
            cls.runs[fixture] = rows

    def test_every_fixture_answers_for_every_point(self):
        for fixture, rows in self.runs.items():
            with self.subTest(fixture=fixture):
                self.assertEqual(missing_rows(rows), [],
                                 "the instrument did not report the points it owes:\n%s"
                                 % "\n".join(row["line"] for row in rows))

    def test_a_frame_walk_and_a_run_of_beats_build_the_state_once(self):
        self.assertEqual(state_problems(self.runs), [], "\n".join(state_problems(self.runs)))
        rows = self.runs[STILL]
        walk = rows_by_name(rows)["walk/frame-%d" % STEPS]
        beats = rows_by_name(rows)["beats/beat-%d" % STEPS]
        print("[t265] A: after %d frame(s) runtime_builds=%d sampler_builds=%d fk=%d; after %d beat(s)"
              " runtime_builds=%d fk=%d write_backs=%d"
              % (walk["frames"], walk["runtime_builds"], walk["sampler_builds"], walk["fk"], beats["beats"],
                 beats["runtime_builds"], beats["fk"], beats["write_backs"]))

    def test_a_beat_whose_pose_did_not_move_skins_nothing_and_hands_over_the_same_batch(self):
        problems = pose_hold_problems(self.runs[STILL], self.runs[MOVING])
        self.assertEqual(problems, [], "\n".join(problems))
        rows = rows_by_name(self.runs[STILL])
        control = rows_by_name(self.runs[MOVING])
        print("[t265] C: %r skins per beat %r (streams %r); %r skins per beat %r (streams %r)"
              % (STILL, [rows["beats/beat-%d" % beat]["skin_count"] for beat in range(1, STEPS + 1)],
                 rows["beats/beat-%d" % STEPS]["streams"],
                 MOVING, [control["beats/beat-%d" % beat]["skin_count"] for beat in range(1, STEPS + 1)],
                 control["beats/beat-%d" % STEPS]["streams"]))

    def test_the_skin_path_builds_no_container_per_vertex(self):
        problems = container_problems(self.runs[FEW], self.runs[MANY])
        self.assertEqual(problems, [], "\n".join(problems))
        few = rows_by_name(self.runs[FEW])
        many = rows_by_name(self.runs[MANY])
        print("[t265] D: %r opened containers=%d for %d vertex/vertices, dragged containers=%d; %r opened"
              " containers=%d for %d vertex/vertices, dragged containers=%d"
              % (FEW, few["drag/opened"]["skin_containers"], few["drag/opened"]["skinned_vertices"],
                 few["drag/dragged"]["skin_containers"], MANY, many["drag/opened"]["skin_containers"],
                 many["drag/opened"]["skinned_vertices"], many["drag/dragged"]["skin_containers"]))

    def test_the_picture_is_the_bytes_it_was(self):
        problems = picture_problems(self.runs)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t265] E: %r" % (sorted((name, rows_by_name(self.runs[fixture])[name]["batch"])
                                       for (fixture, name) in PICTURE),))

    #   反证：每一格读数都是"把那一格改坏，判决就得红"。

    def test_a_reading_that_built_the_state_per_beat_is_red(self):
        rows = doctor(self.runs[STILL], "beats/beat-2", "runtime_builds", STEPS)
        problems = state_problems({STILL: rows})
        self.assertTrue(problems, "a reading that rebuilt the evaluation state on every beat is still judged as"
                                  " fine => this criterion spins on nothing")
        self.assertIn("built 3 time(s)", " ".join(problems))

    def test_a_reading_that_rebound_the_sampler_per_frame_is_red(self):
        rows = doctor(self.runs[STILL], "walk/frame-2", "sampler_builds", STEPS)
        problems = state_problems({STILL: rows})
        self.assertTrue(problems, "a reading that rebound the sampler per frame is still judged as fine")
        self.assertIn("bound to a motion 3 time(s)", " ".join(problems))

    def test_a_reading_that_skinned_a_pose_that_did_not_move_is_red(self):
        rows = doctor(self.runs[STILL], "beats/beat-1", "skin_count", 1)
        problems = pose_hold_problems(rows, self.runs[MOVING])
        self.assertTrue(problems, "a beat that re-skinned a pose that did not move is still judged as fine")
        self.assertIn("skinned 1 time(s)", " ".join(problems))

    def test_a_reading_that_handed_over_a_new_batch_is_red(self):
        rows = doctor(self.runs[STILL], "beats/beat-1", "streams", 2)
        problems = pose_hold_problems(rows, self.runs[MOVING])
        self.assertTrue(problems, "a beat that handed over a new batch identity is still judged as fine")
        self.assertIn("handed over a new batch identity", " ".join(problems))

    def test_a_reading_that_counts_a_container_per_vertex_is_red(self):
        vertices = rows_by_name(self.runs[MANY])["drag/dragged"]["skinned_vertices"]
        many = doctor(self.runs[MANY], "drag/dragged", "skin_containers", vertices)
        problems = container_problems(self.runs[FEW], many)
        self.assertTrue(problems, "a skin path that built one container per vertex is still judged as fine")
        self.assertIn("built %d container(s) for %d vertex/vertices" % (vertices, vertices), " ".join(problems))

    def test_a_reading_whose_picture_moved_is_red(self):
        rows = doctor(self.runs[MANY], "drag/dropped", "batch", "0" * 64)
        problems = picture_problems({MANY: rows})
        self.assertTrue(problems, "a picture that moved is still judged as fine")
        self.assertIn("the picture moved", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
