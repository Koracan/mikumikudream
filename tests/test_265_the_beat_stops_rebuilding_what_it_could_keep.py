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

#   每个测点的名字：四趟脚本各一套前缀。
BEATS = "beats"
WALK = "walk"
DRAG = "drag"
#   一显示帧一拍的真实拖动（拖动那一帧重新发布 + 这一拍），推几拍之后松手再推一拍。
DRAGWORLD = "dragworld"
#   拍与拍之间：同一帧上连喂三条拖动帧、中间不推拍（鼠标比节拍快，真实拖动就是这样）。
MIDFRAME = "midframe"
POINTS = {
    BEATS: ["opened"] + ["beat-%d" % beat for beat in range(1, STEPS + 1)],
    WALK: ["opened"] + ["frame-%d" % frame for frame in range(1, STEPS + 1)],
    DRAG: ["opened", "dragged", "dropped"],
    DRAGWORLD: ["opened"] + ["beat-%d" % beat for beat in range(1, STEPS + 1)] + ["dropped", "released"],
    MIDFRAME: ["base"] + ["after-%d" % step for step in range(1, STEPS + 1)],
}

#   拖动那一条臂**喂**给候选姿态的量：每拍 +0.5，落在被看的那根骨最上面的祖先上。判据用它当尺子，
#   不用它当期望值（期望值是下面那几格钉住的字节）。
DRAG_STEP = 0.5

#   画面：这一批的摘要（静置网格 + 这一拍的骨矩阵流），逐条是这一版产品写出来的字节。
#   票 10 重录过一次：原来钉的是"蒙好的顶点流"的摘要，那一份字节已经不进批次了（蒙皮归两个渲染器），
#   于是同一批事实（播放那一拍、换帧那一帧、拖动那一份候选与松手之后）换成同一批拍的新字节。
#   此后它照旧钉住字节：这四份样机上这批摘要一动，"画面"就动了。
PICTURE = {
    (MOVING, "beats/beat-3"): "2d53cbb1535881529464c629f1cd6db6734917ad47a32c1b5e72bcb69319570e",
    ("deform-after-physics", "walk/frame-3"): "04504a19bef4faf9d662b11dac7c34997003411e50ca607e18db68a3b9a4c3dc",
    (MANY, "drag/dragged"): "359a931498a6a2794e556cf6fbc2b28ce0bb5d647a07598abda10bd8833d77e8",
    (MANY, "drag/dropped"): "b7e2ab37fe9226592c9135db860c98f78f20b6a6a2345ea266a64eb8f8e980ad",
    #   付与（append）那一族：付与骨的世界位置只由它父骨的初位移与这一帧的姿态决定，所以这几格是那条路上
    #   会被"状态没清干净 / 初位移只填了一次"改坏的东西。
    (APPEND, "walk/frame-1"): "b96945d61ae25317757277f5fcbec93b623526e2cde58eb4370688ef46442ffc",
    (APPEND, "walk/frame-2"): "9c9981cb40298df00eb453a2e047b73a02ebe2fd0910581ad39e3fdbdae1aee8",
    (APPEND, "walk/frame-3"): "c7c3d9f6a8da817cf168daff468fbc068bc8c73f6a5f709c51c51f3a6cc1d46b",
    (APPEND, "drag/dragged"): "bc7c878849a7c4522ed13e2d63d303d150a11a3fc6d1b7299887744c065f512a",
    #   候选姿态点在物理骨的父骨上（'支点' 是 '棒' 的父骨）：被物理驱动的骨跟着它走过来，不留在写回那一刻的世界
    #   位置。旧产品在这一格上是 141190b5...，也就是"留在原地"的那一份。
    (MOVING, "drag/dragged"): "a1aa8c239eb7e8d604622f178cb84db785fe145d5a91fd395559736c64676c61",
}
PICTURE_FIXTURES = ("deform-after-physics", APPEND)

#   世界读的那一份（姿态通道）与画面读的那一份（求值结果）在被看的两根骨上的读数，逐条是这一版产品写出来的数。
#   被看的那根骨是这份模型上最深的那一根挂着物理驱动刚体的骨，`drag_root_channel_x` 是它最上面的祖先在通道里的
#   世界 x（拖动落的那一根），`watch_channel_x` 是它自己在通道里的世界 x，`watch_is_the_picture` 是它自己的
#   通道位置与画面位置逐位相同，`watch_from_root` 是它在画面里到那根祖先的距离。
DRAGWORLD_CELLS = ("drag_root_channel_x", "watch_channel_x", "watch_is_the_picture", "watch_from_root")
DRAGWORLD_PINS = {
    (MOVING, "dragworld/opened"): ("0", "0.263307571", 1, "0.71306324"),
    (MOVING, "dragworld/beat-1"): ("0.5", "0.706318021", 1, "0.368633538"),
    (MOVING, "dragworld/beat-2"): ("1", "1.20067263", 1, "0.291863978"),
    (MOVING, "dragworld/beat-3"): ("1.5", "1.62745595", 1, "0.210790753"),
    #   松手那一帧：它不发布通道（通道只在拍上往前走），所以通道里那根拖动骨仍是上一拍世界读过的那一份（1.5），
    #   而画面这一趟按 0040 的刚性增量退回作者那一份（所以它是 0）。
    (MOVING, "dragworld/dropped"): ("1.5", "1.62745595", 0, "0.210790753"),
    #   松手之后的那一拍：通道在这一拍摆锚之前退到作者那一份（0），画面就是世界算出来的那一份（1）。
    (MOVING, "dragworld/released"): ("0", "1.56233788", 1, "1.59195793"),
}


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
    wanted = (names_of(BEATS, BEATS) + names_of(DRAG, DRAG) + names_of(DRAGWORLD, DRAGWORLD)
              + names_of(MIDFRAME, MIDFRAME) + ["%s/opened" % WALK])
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
        #   改形（本票）：那一拍动的是这一拍的骨矩阵流（原来动的是蒙好的顶点流）。
        if row["bone_matrix_rows"] < 1:
            problems.append("the control arm (%r) sent no bone matrix row on beat %d: a beat that changes the pose"
                            " has to send this beat's bone matrix stream again" % (MOVING, beat))
        elif row["bone_matrix_bytes"] != row["bone_matrix_rows"] * 64:
            problems.append("the control arm (%r) reads %d row(s) and %d byte(s) on beat %d: that half is rows x 64"
                            % (MOVING, row["bone_matrix_rows"], row["bone_matrix_bytes"], beat))
        if row["streams"] != beat + 1:
            problems.append("the control arm (%r) changed the batch identity %d time(s) by beat %d, expected %d:"
                            " every beat there is a new picture" % (MOVING, row["streams"], beat, beat + 1))
    return problems


def beat_half_problems(few_rows, many_rows):
    """四：每拍那一半是骨数（行数 x 64），装配不再为顶点现造容器，两条样机上都一样。

    改形（本票）：原来这一臂判"蒙到的顶点数与新建的容器数无关"—— 那时装配自己蒙皮，逐顶点的容器是
    它每拍可能要建的。装配不再蒙皮、顶点流进了资产那一半之后，同一句话落在两处：每一点的 skinned_vertices
    与 skin_containers 恒为 0（这一条路根本不写顶点），而每拍那一半是骨矩阵的行数乘 64，与顶点数无关。
    不是弱化：原来判"不随顶点数长"，现在判"根本不写顶点"加上"每拍的量是行数 × 64"，两条都比原来更硬；
    两条样机的顶点数本来就差一个量级，判据仍然只在两条都读到的时候才判。
    """
    problems = []
    judged = 0
    few_by_name = rows_by_name(few_rows)
    many_by_name = rows_by_name(many_rows)
    for name in sorted(many_by_name):
        many = many_by_name[name]
        few = few_by_name[name]
        for fixture, row in ((FEW, few), (MANY, many)):
            judged += 1
            if row["skinned_vertices"] != 0 or row["skin_containers"] != 0:
                problems.append("%s: the point %r wrote %d vertex/vertices and built %d container(s), expected 0"
                                " and 0: the assembly hands over the still mesh and this beat's bone matrix stream,"
                                " it does not skin a vertex" % (fixture, name, row["skinned_vertices"],
                                                                row["skin_containers"]))
            if row["bone_matrix_rows"] < 1:
                problems.append("%s: the point %r carries no bone matrix row at all" % (fixture, name))
            elif row["bone_matrix_bytes"] != row["bone_matrix_rows"] * 64:
                problems.append("%s: the point %r reads %d bone matrix row(s) and %d byte(s), expected %d: that half"
                                " is rows x 64" % (fixture, name, row["bone_matrix_rows"], row["bone_matrix_bytes"],
                                                   row["bone_matrix_rows"] * 64))
    if judged < 8:
        problems.append("only %d point(s) of the two arms were judged: \"the per beat half is bone sized\" is judged"
                        " over nothing" % judged)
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


def held_problems(runs):
    """六：候选姿态把世界推着走的那条路 —— 通道跟着拖动、画面就是世界那一份、松手之后通道退回作者那一份。

    两半。一半钉字节：`DRAGWORLD_PINS` 那几格是这一版产品写出来的数。一半钉三件事，每件自己说清拦的是什么：
    一、喂给候选姿态的那一段真的落进了姿态通道（拖动落的那根骨的通道 x 就是 DRAG_STEP 的整数倍）；
    二、世界不是"把写回那一份刚性搬过去"：物理骨自己的通道 x 跟着走（走了至少一半），而且它的通道位置与
       画面位置逐位相同；
    三、松手之后通道退回作者写的那一份，而不是停在拖动的位置。
    """
    problems = []
    for (fixture, name), wanted in sorted(DRAGWORLD_PINS.items()):
        rows = runs.get(fixture)
        if rows is None:
            problems.append("no reading for %r: the world's half of the drag cannot be compared" % (fixture,))
            continue
        row = rows_by_name(rows).get(name)
        if row is None:
            problems.append("%r printed no %r point: the drag's four cells are not in this reading" % (fixture, name))
            continue
        for cell, expect in zip(DRAGWORLD_CELLS, wanted):
            if row[cell] != expect:
                problems.append("%s at %r: %s reads %r and this version writes %r (the drag's world half moved)"
                                % (fixture, name, cell, row[cell], expect))
    by_name = rows_by_name(runs.get(MOVING) or [])
    opened = by_name.get("%s/opened" % DRAGWORLD)
    if opened is None:
        return problems
    beats = [(beat, by_name.get("%s/beat-%d" % (DRAGWORLD, beat))) for beat in range(1, STEPS + 1)]
    for beat, row in beats:
        if row is None:
            problems.append("%r printed no %r point" % (MOVING, "%s/beat-%d" % (DRAGWORLD, beat)))
            continue
        fed = DRAG_STEP * beat
        if row["drag_root_channel_x"] != "%g" % fed:
            problems.append("%s at %r: the pose channel holds the bone the drag lands on at x=%s while the candidate"
                            " pose asked for %g: the candidate never reached the pose channel, so the world is still"
                            " reading the pose from before the drag"
                            % (MOVING, row["name"], row["drag_root_channel_x"], fed))
        if row["watch_is_the_picture"] != 1:
            problems.append("%s at %r: the physics driven bone's channel position %s is not the picture's position"
                            " (watch_is_the_picture=%d): the picture is the write-back carried along by the drag"
                            " instead of the answer the world produced"
                            % (MOVING, row["name"], row["watch_channel_x"], row["watch_is_the_picture"]))
    last = beats[-1][1]
    if last is not None:
        moved = abs(float(last["watch_channel_x"]) - float(opened["watch_channel_x"]))
        if moved < 0.5 * DRAG_STEP * STEPS:
            problems.append("%s at %r: the physics driven bone's channel x moved from %s to %s while the drag moved"
                            " %.2f: the world's answer barely moved with the drag, so the anchors were never placed"
                            " from the pose the drag published"
                            % (MOVING, last["name"], opened["watch_channel_x"], last["watch_channel_x"],
                               DRAG_STEP * STEPS))
    #   松手之后的那一拍：通道只在拍上往前走，所以问的必须是那一拍而不是松手那一帧 —— 松手那一帧本来就不发布，
    #   它读到的仍是上一拍世界读过的那一份（DRAGWORLD_PINS 里那一格是 1.5）。
    released = by_name.get("%s/released" % DRAGWORLD)
    if released is None:
        problems.append("%r printed no %r point: whether the channel hands the pose back is not in this reading"
                        % (MOVING, "%s/released" % DRAGWORLD))
    elif released["drag_root_channel_x"] != opened["drag_root_channel_x"]:
        problems.append("%s at %r: the beat after the candidate pose was dropped leaves the pose channel holding the"
                        " dragged bone at x=%s while the session stands on the author's pose (x=%s): that beat's"
                        " anchors stay where the drag left them and the physics is pulled towards a pose that is not"
                        " on screen"
                        % (MOVING, released["name"], released["drag_root_channel_x"],
                           opened["drag_root_channel_x"]))
    return problems


def midframe_problems(runs):
    """七：拍与拍之间那几条拖动帧 —— 增量一条都不许丢。

    世界只在拍上读通道，所以拍与拍之间通道不动是对的；画面靠 0040 的刚性增量跟着候选走，每一条拖动帧都要把
    它自己那一段增量加进去。若通道在每一条拖动帧上都往前走一次，写回那一份"属于哪份姿态"就被一帧一帧推前，
    画面只剩最后一条增量（改前就是这一副样子：三条都是 Q+0.25）。这里钉的就是这个形态。
    """
    problems = []
    rows = runs.get(MOVING)
    if rows is None:
        return ["no reading for %r: the frames between beats cannot be compared" % (MOVING,)]
    by_name = rows_by_name(rows)
    base = by_name.get("%s/base" % MIDFRAME)
    if base is None:
        return ["%r printed no %r point" % (MOVING, "%s/base" % MIDFRAME)]
    start = float(base["watch_picture_x"])
    for step in range(1, STEPS + 1):
        row = by_name.get("%s/after-%d" % (MIDFRAME, step))
        if row is None:
            problems.append("%r printed no %r point" % (MOVING, "%s/after-%d" % (MIDFRAME, step)))
            continue
        fed = DRAG_STEP * step
        moved = float(row["watch_picture_x"]) - start
        if abs(moved - fed) > 1e-3:
            problems.append("%s at %r: the physics driven bone's picture moved %.5f from where it was and the"
                            " candidate pose moved %.2f: the increments of the frames between beats are being eaten"
                            " (the channel advanced on every drag frame instead of once per beat)"
                            % (MOVING, row["name"], moved, fed))
        if row["watch_is_the_picture"] != 0:
            problems.append("%s at %r: the channel position reads the same as the picture (watch_is_the_picture=%d)"
                            " between two beats: the channel moved without the world being placed, so the write-back"
                            " bookkeeping advanced where nothing read it"
                            % (MOVING, row["name"], row["watch_is_the_picture"]))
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

    def test_the_per_beat_half_is_bone_sized_and_the_assembly_skins_nothing(self):
        problems = beat_half_problems(self.runs[FEW], self.runs[MANY])
        self.assertEqual(problems, [], "\n".join(problems))
        few = rows_by_name(self.runs[FEW])
        many = rows_by_name(self.runs[MANY])
        print("[t265] D: %r rows/bytes %d/%d skin %d/%d; %r rows/bytes %d/%d skin %d/%d"
              % (FEW, few["drag/dragged"]["bone_matrix_rows"], few["drag/dragged"]["bone_matrix_bytes"],
                 few["drag/dragged"]["skinned_vertices"], few["drag/dragged"]["skin_containers"],
                 MANY, many["drag/dragged"]["bone_matrix_rows"], many["drag/dragged"]["bone_matrix_bytes"],
                 many["drag/dragged"]["skinned_vertices"], many["drag/dragged"]["skin_containers"]))

    def test_the_picture_is_the_bytes_it_was(self):
        problems = picture_problems(self.runs)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[t265] E: %r" % (sorted((name, rows_by_name(self.runs[fixture])[name]["batch"])
                                       for (fixture, name) in PICTURE),))

    #   六：候选姿态把世界推着走的那条路。正控：钉住的那几格；反证：把那一格改成"没走到世界"的那一份，判决就得红。

    def test_the_drag_reaches_the_world_and_the_release_hands_the_pose_back(self):
        problems = held_problems(self.runs)
        self.assertEqual(problems, [], "\n".join(problems))
        rows = rows_by_name(self.runs[MOVING])
        print("[t265] F: %r drag: channel of the dragged bone %r, of the driven bone %r, from the dragged bone %r;"
              " after the release %r / %r / %r"
              % (MOVING, [rows["dragworld/beat-%d" % beat]["drag_root_channel_x"] for beat in range(1, STEPS + 1)],
                 [rows["dragworld/beat-%d" % beat]["watch_channel_x"] for beat in range(1, STEPS + 1)],
                 [rows["dragworld/beat-%d" % beat]["watch_from_root"] for beat in range(1, STEPS + 1)],
                 rows["dragworld/dropped"]["drag_root_channel_x"], rows["dragworld/dropped"]["watch_channel_x"],
                 rows["dragworld/released"]["watch_from_root"]))

    def test_a_reading_whose_anchors_were_never_placed_is_red(self):
        #   世界没看见拖动：通道里那根物理骨停在 opened 的那一份上（它自己的写回一动没动）。
        rows = doctor(self.runs[MOVING], "dragworld/beat-3", "watch_channel_x", "0.263307571")
        problems = held_problems({MOVING: rows})
        self.assertTrue(problems, "a reading whose physics driven bone never moved with the drag is still judged as"
                                  " fine => this criterion spins on nothing")
        self.assertIn("the world's answer barely moved with the drag", " ".join(problems))

    def test_a_reading_that_carried_the_write_back_along_is_red(self):
        #   画面是"写回那一份被刚性搬过去"：通道位置与画面位置不再逐位相同。
        rows = doctor(self.runs[MOVING], "dragworld/beat-2", "watch_is_the_picture", 0)
        problems = held_problems({MOVING: rows})
        self.assertTrue(problems, "a reading whose picture is the write-back carried along by the drag is still"
                                  " judged as fine")
        self.assertIn("instead of the answer the world produced", " ".join(problems))

    def test_a_reading_that_kept_the_dragged_pose_after_the_release_is_red(self):
        #   松手之后那一拍的通道停在拖动的位置（门在求值器里那一版就是这样：拖动骨的通道 x 留在 1.5）。
        rows = doctor(self.runs[MOVING], "dragworld/released", "drag_root_channel_x", "1.5")
        problems = held_problems({MOVING: rows})
        self.assertTrue(problems, "a reading that keeps the dragged pose in the pose channel after the candidate"
                                  " pose was dropped is still judged as fine")
        self.assertIn("pulled towards a pose that is not on screen", " ".join(problems))

    def test_a_reading_that_publishes_after_the_release_frame_is_red(self):
        #   松手那一帧就发布通道（上一版的写法）：那一格会从 1.5 变成 0，钉住的字节必须红。
        rows = doctor(self.runs[MOVING], "dragworld/dropped", "drag_root_channel_x", "0")
        problems = held_problems({MOVING: rows})
        self.assertTrue(problems, "a reading whose release frame already published the channel is still judged as"
                                  " fine: the channel must advance only where the world is placed")
        self.assertIn("the drag's world half moved", " ".join(problems))

    def test_the_frames_between_two_beats_keep_their_own_increment(self):
        problems = midframe_problems(self.runs)
        self.assertEqual(problems, [], "\n".join(problems))
        rows = rows_by_name(self.runs[MOVING])
        print("[t265] G: %r between beats: picture x %r, channel x %r, root channel x %r"
              % (MOVING, [rows["midframe/%s" % point]["watch_picture_x"]
                          for point in POINTS[MIDFRAME]],
                 [rows["midframe/%s" % point]["watch_channel_x"] for point in POINTS[MIDFRAME]],
                 [rows["midframe/%s" % point]["drag_root_channel_x"] for point in POINTS[MIDFRAME]]))

    def test_a_reading_whose_mid_frame_increments_are_eaten_is_red(self):
        #   改前的样子：三条拖动帧之后画面都停在 Q+0.25（第二条起增量被吃掉）。
        rows = self.runs[MOVING]
        by_name = rows_by_name(rows)
        stuck = by_name["midframe/after-1"]["watch_picture_x"]
        rows = doctor(rows, "midframe/after-2", "watch_picture_x", stuck)
        rows = doctor(rows, "midframe/after-3", "watch_picture_x", stuck)
        problems = midframe_problems({MOVING: rows})
        self.assertTrue(problems, "a reading whose second and third drag frames keep the first frame's picture is"
                                  " still judged as fine")
        self.assertIn("increments of the frames between beats are being eaten", " ".join(problems))

    def test_a_reading_whose_channel_moved_between_beats_is_red(self):
        rows = doctor(self.runs[MOVING], "midframe/after-2", "watch_is_the_picture", 1)
        problems = midframe_problems({MOVING: rows})
        self.assertTrue(problems, "a reading whose channel caught up between two beats is still judged as fine")
        self.assertIn("without the world being placed", " ".join(problems))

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

    def test_a_reading_that_skins_a_vertex_again_is_red(self):
        rows = doctor(self.runs[MANY], "drag/dragged", "skinned_vertices", 24)
        problems = beat_half_problems(self.runs[FEW], rows)
        self.assertTrue(problems, "a reading whose assembly skins vertices again is still judged as fine")
        self.assertIn("it does not skin a vertex", " ".join(problems))

    def test_a_reading_whose_picture_moved_is_red(self):
        rows = doctor(self.runs[MANY], "drag/dropped", "batch", "0" * 64)
        problems = picture_problems({MANY: rows})
        self.assertTrue(problems, "a picture that moved is still judged as fine")
        self.assertIn("the picture moved", " ".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
