#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""相机那几个数：一条带相位的算子，preview 只持候选、commit 走回车那一条写入口。

这台宿主没有界面层：整串都在后台宿主（mmdm.exe）自己的会话上跑，判的是产品自报的读数与它写出来的字节 ——
行模型里镜头那一行的 key_frames、undo 深度 / 游标、镜头轨那道门写出的 VMD 字节，以及 render_frame 写出的
那张 PNG。算子对外只说数据层的语言（角度是弧度、距离是负数、视场角是整数度）；给人看的那一套换算住在窗口，
所以这里写下去的弧度与负距离原样出现在键里，一个换算都不许发生。

臂与它判的那一格：

一、九个分量每一个都 preview 与 commit：preview 之后撤销栈一格不动、镜头轨一条键都没多、而画面跟着走了
   （这一帧的 PNG 换了）；commit 之后撤销栈恰长一格、镜头轨这一帧恰多一条键、画面与 preview 那一张逐位相同
   （键复现的就是你看过的那一份），一条撤销之后镜头轨的字节回到写之前那一份。
二、视场角给小数被具名拒绝：30.5 度对 preview 与 commit 都一样被拒，判词点名这一格与这个数；撤销栈、镜头轨、
   画面一格不动（连候选都没握上）。30 度那条正控照常写成一条键。
三、这层语言里没有换算：距离 -70 原样进键（负数 = 眼点在注视点前方），角度 0.6 弧度原样进键；闭集之外的名字
   （camera_look_at_w）被拒而一个字节都不写。

期望值来自资产与规范：镜头轨那三条记录（0 / 15 / 30 帧）由 tests/fixture_bytes.py 从 camera-only.vmd 的字节里
读出来，第 20 帧本来没有键；"弧度 / 负距离 / 整数度"是 ADR 0044 与票面说的，VMD 的线性曲线是那六条
20,20,107,107。判据里没有一条读 src/ 下的文本，不取时间，不看这台机器当时多忙。

判不了的：面板里打数（那要有属性面板，见 test_393）；"换算只在一处"是结构，判据只判它没有在这层发生 ——
窗口那一侧的方向由 test_393 的两条读数一起说。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402
from control_port_support import run_code  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t392-camera-numbers")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")

#: 这一臂落键的那一帧：夹具自己的三条键在 0 / 15 / 30，所以 20 上本来没有键。
FRAME = 20
#: VMD 的线性曲线，按 x1,x2,y1,y2 的字节序（写者往一条键里落的那一条）。
LINEAR = bytes([20, 107, 20, 107])

#: 分量与它点名的那一个数（数据层的语言）：注视点三点、角度三点、距离、视场角、透视。
COMPONENTS = (
    ("camera_look_at_x", 12.0),
    ("camera_look_at_y", 20.0),
    ("camera_look_at_z", -7.0),
    ("camera_angle_x", 0.6),
    ("camera_angle_y", -0.4),
    ("camera_angle_z", 0.2),
    ("camera_distance", -70.0),
    ("camera_fov", 60.0),
    ("camera_perspective", 0.0),
)

_FIXTURE = []


def the_fixture():
    """camera-only.vmd 的三条镜头记录（资产事实，不是被测实现说的）。"""
    if not _FIXTURE:
        with open(CAMERA, "rb") as handle:
            _FIXTURE.append(fb.vmd(handle.read())["camera_records"])
    return _FIXTURE[0]


def the_fixture_frames():
    return [int(record["frame"]) for record in the_fixture()]


def a_record(frame):
    for record in the_fixture():
        if int(record["frame"]) == int(frame):
            return record
    raise AssertionError("the camera fixture carries no key at frame %d (it carries %r)"
                         % (frame, the_fixture_frames()))


def named_numbers(record):
    return (",".join("%.9g" % float(value) for value in record["look_at"]),
            ",".join("%.9g" % float(value) for value in record["angle"]),
            "%.9g" % float(record["distance"]))


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def ask(port, name, **params):
    """一次算子调用：跑完就是 exit_code 0，被拒则带着判词回来（一句话，不抛到这一侧）。"""
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted(params.items()))
    answer = run_code(port.port, "import mmdm\n"
                                "try:\n"
                                "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                                "except Exception as exc:\n"
                                "    code = getattr(exc, 'exit_code', 1)\n"
                                "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                                "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines,\n"
                                "                  text=str(exc), exception=type(exc).__name__)\n"
                                % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


def require(answer, what):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused: %s" % (what, fold(answer.get("text"))))
    return answer


def state_of(port):
    return require(ask(port, "state"), "the state reading").get("data") or {}


def the_camera_row(port):
    rows = (require(ask(port, "row_model"), "the row model reading").get("data") or {}).get("rows") or ()
    for row in rows:
        if str(row.get("identity")) == "camera:0":
            return row
    raise AssertionError("the row model carries no camera row at all (it holds %r)"
                         % [row.get("identity") for row in rows][:20])


def key_frames(port):
    return [int(frame) for frame in the_camera_row(port).get("key_frames") or ()]


def exported_track(port, name):
    path = work(name)
    require(ask(port, "export_camera", path=path), "export_camera")
    if not os.path.isfile(path):
        raise AssertionError("export_camera answered green and wrote no file at all (%s)" % path)
    with open(path, "rb") as handle:
        return handle.read()


def records_of(track_bytes):
    return fb.vmd(track_bytes)["camera_records"]


def picture(port, name):
    """这一帧的画面：会话站的那一帧，一张 PNG。"""
    path = work(name)
    require(ask(port, "render_frame", output=path), "render_frame")
    if not os.path.isfile(path):
        raise AssertionError("render_frame answered green and wrote no picture at all (%s)" % path)
    with open(path, "rb") as handle:
        return handle.read()


def the_numbers_of(record):
    return {"look_at": tuple(float(value) for value in record["look_at"]),
            "angle": tuple(float(value) for value in record["angle"]),
            "distance": float(record["distance"]),
            "fov": int(record["fov"]),
            "perspective": bool(record["perspective"])}


def records_at(records, frame):
    return [record for record in records if int(record["frame"]) == int(frame)]


def wrote_problems(records, component, value, frame=FRAME):
    """这一帧的那一条记录该带着什么：就是这次调用点名的那一个数（数据层的语言，一个换算都没有）。"""
    found = records_at(records, frame)
    if len(found) != 1:
        return ["frame %d holds %d record(s) in the exported camera track (one commit is one key on one frame)"
                % (frame, len(found))]
    got = the_numbers_of(found[0])
    problems = []
    if component.startswith("camera_look_at_"):
        axis = int(component[-1] == "y") + 2 * int(component[-1] == "z")
        if abs(got["look_at"][axis] - float(value)) > 1.0e-5:
            problems.append("the key's look_at axis %d is %r and this call named %r"
                            % (axis, got["look_at"][axis], value))
    elif component.startswith("camera_angle_"):
        axis = int(component[-1] == "y") + 2 * int(component[-1] == "z")
        if abs(got["angle"][axis] - float(value)) > 1.0e-6:
            problems.append("the key's angle axis %d is %r radians and this call named %r radians (a degrees"
                            " conversion on this side of the window would show up here)"
                            % (axis, got["angle"][axis], value))
    elif component == "camera_distance":
        if abs(got["distance"] - float(value)) > 1.0e-5:
            problems.append("the key's distance is %r and this call named %r (the data layer's own negative"
                            " distance: a sign flip on this side of the window would show up here)"
                            % (got["distance"], value))
    elif component == "camera_fov":
        if got["fov"] != int(float(value)):
            problems.append("the key's field of view is %r and this call named %r whole degrees"
                            % (got["fov"], value))
    elif component == "camera_perspective":
        if got["perspective"] != (float(value) != 0.0):
            problems.append("the key's perspective flag is %r and this call named %r" % (got["perspective"], value))
    else:
        problems.append("%r is not one of the components this judgement reads" % (component,))
    curve = found[0]["interpolation"]
    for channel in range(0, 6):
        block = curve[channel * 4:channel * 4 + 4]
        if block != LINEAR:
            problems.append("channel %d of the key at frame %d carries the curve bytes %r and this writer writes"
                            " VMD's linear curve %r" % (channel, frame, list(block), list(LINEAR)))
    return problems


def byte_problems(left, right, what):
    if left == right:
        return []
    at = 0
    while at < min(len(left), len(right)) and left[at] == right[at]:
        at += 1
    return ["%s: %d bytes against %d bytes, the first difference is at byte %d"
            % (what, len(left), len(right), at)]


def moved_problems(before, after, what):
    """画面跟着走了：这一张与上一张不是同一张。空 = 换了。"""
    if before == after:
        return ["%s: the picture is the same %d byte(s) as the one before it - the number never reached the"
                " framing" % (what, len(after))]
    return []


def unwritten_problems(before, after, what):
    """什么都没写：撤销栈两格与镜头轨的字节与之前逐位相同。空 = 一个字节都没写。"""
    problems = []
    for cell in ("undo_depth", "undo_cursor"):
        if after.get(cell) != before.get(cell):
            problems.append("%s: the undo stack moved from %s %r to %r without a commit"
                            % (what, cell, before.get(cell), after.get(cell)))
    problems += byte_problems(before["track"], after["track"], "%s: the exported camera track" % what)
    return problems


def written_once_problems(before, after, what):
    """一次 commit 一条撤销：游标恰走一格、栈里没有留下重做尾巴。空 = 是。"""
    cursor = before.get("undo_cursor")
    landed = after.get("undo_cursor")
    depth = after.get("undo_depth")
    if not isinstance(cursor, int) or not isinstance(landed, int) or landed != cursor + 1:
        return ["%s: one commit moved the undo cursor from %r to %r (expected exactly one entry)"
                % (what, cursor, landed)]
    if depth != landed:
        return ["%s: the undo stack holds depth %r with its cursor at the entry %r after one commit (a redo tail"
                " was left behind)" % (what, depth, landed)]
    return []


def one_more_key_problems(before_frames, after_frames, what):
    wanted = sorted(list(before_frames or []) + [FRAME])
    if list(after_frames or []) != wanted:
        return ["%s: the camera row's key frames are %r after the commit and this frame's key makes them %r"
                % (what, after_frames, wanted)]
    return []


class TheCameraNumbersAreEditableTest(unittest.TestCase):
    """九个分量各走一遍 preview 与 commit，读的是撤销栈、行模型、导出的镜头轨与那一帧的字节。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t392-camera-numbers")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        require(ask(cls.port, "add_model", path=MODEL), "add_model")
        require(ask(cls.port, "open_camera", path=CAMERA), "open_camera")
        #   相邻两条键的视场角都拨成 30 度：第 20 帧的插值视场角于是也是整数的 30 度，一次落键不会因为
        #   "视场角写成整度"这条规矩改掉画面（写下的是夹具自己的另外五个数）。
        for frame in the_fixture_frames():
            look_at, angle, distance = named_numbers(a_record(frame))
            require(ask(cls.port, "camera_set_key", frame=frame, look_at=look_at, angle=angle, distance=distance,
                        fov="30", perspective="on"), "camera_set_key at frame %d" % frame)
        require(ask(cls.port, "set_frame", frame=FRAME), "set_frame")
        cls.pristine_track = exported_track(cls.port, "pristine.vmd")
        cls.steps = []
        for component, value in COMPONENTS:
            cls.steps.append(cls.one_component(component, value))

    @classmethod
    def one_component(cls, component, value):
        port = cls.port
        before = {"state": state_of(port), "frames": key_frames(port),
                  "track": exported_track(port, "before-%s.vmd" % component),
                  "picture": picture(port, "before-%s.png" % component)}
        preview = ask(port, "edit_camera", component=component, value=value, phase="preview")
        held = {"state": state_of(port), "frames": key_frames(port),
                "track": exported_track(port, "held-%s.vmd" % component),
                "picture": picture(port, "held-%s.png" % component)}
        commit = ask(port, "edit_camera", component=component, value=value, phase="commit")
        landed = {"state": state_of(port), "frames": key_frames(port),
                  "track": exported_track(port, "landed-%s.vmd" % component),
                  "picture": picture(port, "landed-%s.png" % component)}
        undo = ask(port, "undo")
        undone = {"state": state_of(port), "frames": key_frames(port),
                  "track": exported_track(port, "undone-%s.vmd" % component)}
        return {"component": component, "value": value, "preview": preview, "commit": commit, "undo": undo,
                "before": before, "held": held, "landed": landed, "undone": undone}

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def test_A_every_component_is_previewed_and_committed(self):
        """一：九个分量都 preview 得动（不写、撤销栈不动、画面跟着走）也 commit 得下（一条键一条撤销）。"""
        print("[t392] the fixture's own camera key frames: %r (this arm writes on frame %d)"
              % (the_fixture_frames(), FRAME))
        for step in self.steps:
            component = step["component"]
            what = "the preview of %s = %r" % (component, step["value"])
            self.assertEqual(step["preview"].get("exit_code"), 0,
                             "%s was refused: %s" % (what, fold(step["preview"].get("text"), 1200)))
            problems = unwritten_problems({"undo_depth": step["before"]["state"].get("undo_depth"),
                                           "undo_cursor": step["before"]["state"].get("undo_cursor"),
                                           "track": step["before"]["track"]},
                                          {"undo_depth": step["held"]["state"].get("undo_depth"),
                                           "undo_cursor": step["held"]["state"].get("undo_cursor"),
                                           "track": step["held"]["track"]},
                                          what)
            if step["held"]["frames"] != step["before"]["frames"]:
                problems.append("%s: the camera row's key frames moved from %r to %r without a commit"
                                % (what, step["before"]["frames"], step["held"]["frames"]))
            problems += moved_problems(step["before"]["picture"], step["held"]["picture"], what)
            failed = "the commit of %s = %r" % (component, step["value"])
            self.assertEqual(step["commit"].get("exit_code"), 0,
                             "%s was refused: %s" % (failed, fold(step["commit"].get("text"), 1200)))
            problems += written_once_problems(step["before"]["state"], step["landed"]["state"], "the commit of "
                                              + component)
            problems += one_more_key_problems(step["before"]["frames"], step["landed"]["frames"],
                                             "the commit of " + component)
            problems += byte_problems(step["held"]["picture"], step["landed"]["picture"],
                                      "the picture after the commit of %s against the one its preview showed"
                                      % component)
            problems += wrote_problems(records_of(step["landed"]["track"]), component, step["value"])
            problems += byte_problems(step["undone"]["track"], step["before"]["track"],
                                      "the camera track after one undo of the %s commit" % component)
            print("[t392] %-20s %6r -> picture %d bytes, undo %r -> %r, keys %r -> %r"
                  % (component, step["value"], len(step["landed"]["picture"]),
                     step["before"]["state"].get("undo_depth"), step["landed"]["state"].get("undo_depth"),
                     step["before"]["frames"], step["landed"]["frames"]))
            self.assertEqual(problems, [],
                             "\n".join(problems) + "\n(the commit said: %s)"
                             % fold(step["commit"].get("text"), 600))

    def test_B_a_fractional_field_of_view_is_refused_by_name(self):
        """二：视场角的小数被具名拒绝（preview 与 commit 都一样），一个字节都不写、画面一格不动。"""
        port = self.port
        require(ask(port, "set_frame", frame=FRAME), "set_frame")
        before = {"state": state_of(port), "frames": key_frames(port),
                  "track": exported_track(port, "fov-before.vmd"),
                  "picture": picture(port, "fov-before.png")}
        typed = ask(port, "edit_camera", component="camera_fov", value="30.5", phase="preview")
        previewed = {"state": state_of(port), "frames": key_frames(port),
                     "track": exported_track(port, "fov-preview.vmd"),
                     "picture": picture(port, "fov-preview.png")}
        committed = ask(port, "edit_camera", component="camera_fov", value="30.5", phase="commit")
        after = {"state": state_of(port), "frames": key_frames(port),
                 "track": exported_track(port, "fov-after.vmd"),
                 "picture": picture(port, "fov-after.png")}
        accepted = ask(port, "edit_camera", component="camera_fov", value="30", phase="commit")
        whole = {"state": state_of(port), "frames": key_frames(port),
                 "track": exported_track(port, "fov-whole.vmd")}
        problems = []
        for what, answer in (("the preview", typed), ("the commit", committed)):
            if answer.get("exit_code") == 0:
                problems.append("%s of 30.5 degrees of field of view was accepted (a VMD camera key carries whole"
                                " degrees)" % what)
                continue
            said = str(answer.get("text") or "")
            for wanted in ("camera_fov", "30.5"):
                if wanted not in said:
                    problems.append("%s of a fractional field of view does not name %r (it says %r)"
                                    % (what, wanted, said[:400]))
        problems += unwritten_problems(
            {"undo_depth": before["state"].get("undo_depth"), "undo_cursor": before["state"].get("undo_cursor"),
             "track": before["track"]},
            {"undo_depth": previewed["state"].get("undo_depth"),
             "undo_cursor": previewed["state"].get("undo_cursor"), "track": previewed["track"]},
            "the refused preview")
        problems += unwritten_problems(
            {"undo_depth": before["state"].get("undo_depth"), "undo_cursor": before["state"].get("undo_cursor"),
             "track": before["track"]},
            {"undo_depth": after["state"].get("undo_depth"), "undo_cursor": after["state"].get("undo_cursor"),
             "track": after["track"]},
            "the refused commit")
        problems += byte_problems(before["picture"], previewed["picture"],
                                  "the picture after the refused preview against the one before it (a refused"
                                  " number is not held as a candidate)")
        problems += byte_problems(before["picture"], after["picture"],
                                  "the picture after the refused commit against the one before it")
        if previewed["frames"] != before["frames"] or after["frames"] != before["frames"]:
            problems.append("a refused field of view moved the camera row's key frames: %r -> %r -> %r"
                            % (before["frames"], previewed["frames"], after["frames"]))
        print("[t392] 30.5 degrees refused: %r / %r; 30 degrees accepted: %s"
              % (fold(typed.get("text"), 200), fold(committed.get("text"), 200),
                 "yes" if accepted.get("exit_code") == 0 else fold(accepted.get("text"), 200)))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(accepted.get("exit_code"), 0,
                         "the whole-degree positive control was refused too, so this arm judges nothing: %s"
                         % fold(accepted.get("text"), 900))
        self.assertEqual(wrote_problems(records_of(whole["track"]), "camera_fov", 30.0), [],
                         "the whole-degree positive control wrote no key with 30 degrees: %s"
                         % fold(accepted.get("text"), 900))
        self.assertEqual(whole["frames"], sorted(list(before["frames"]) + [FRAME]),
                         "the whole-degree control did not write exactly one key on frame %d: %r -> %r"
                         % (FRAME, before["frames"], whole["frames"]))

    def test_C_the_operator_speaks_the_data_layers_language(self):
        """三：这一层没有换算，闭集之外的名字被拒；写下去的就是点名的那个数。"""
        problems = []
        checked = []
        for component, value in (("camera_distance", -70.0), ("camera_angle_y", 0.6)):
            require(ask(self.port, "set_frame", frame=FRAME), "set_frame")
            before = {"undo_depth": state_of(self.port).get("undo_depth"),
                      "undo_cursor": state_of(self.port).get("undo_cursor"), "frames": key_frames(self.port),
                      "track": exported_track(self.port, "language-before-%s.vmd" % component)}
            answer = ask(self.port, "edit_camera", component=component, value=value, phase="commit")
            after = {"undo_depth": state_of(self.port).get("undo_depth"),
                     "undo_cursor": state_of(self.port).get("undo_cursor"), "frames": key_frames(self.port),
                     "track": exported_track(self.port, "language-after-%s.vmd" % component)}
            rendered = records_of(after["track"])
            self.assertEqual(answer.get("exit_code"), 0,
                             "the commit of %s = %r was refused: %s"
                             % (component, value, fold(answer.get("text"), 900)))
            problems += written_once_problems({"undo_cursor": before["undo_cursor"]},
                                              {"undo_cursor": after["undo_cursor"], "undo_depth": after["undo_depth"]},
                                              component + "'s commit")
            problems += wrote_problems(rendered, component, value)
            checked.append((component, value, the_numbers_of(records_at(rendered, FRAME)[0])))
            require(ask(self.port, "undo"), "undo")
        #   闭集之外的名字：被拒，撤销栈与镜头轨一格不动。
        before = {"undo_depth": state_of(self.port).get("undo_depth"), "undo_cursor": state_of(self.port).get("undo_cursor"),
                  "frames": key_frames(self.port), "track": exported_track(self.port, "closed-before.vmd")}
        unknown = ask(self.port, "edit_camera", component="camera_look_at_w", value=1.0, phase="commit")
        after = {"undo_depth": state_of(self.port).get("undo_depth"), "undo_cursor": state_of(self.port).get("undo_cursor"),
                 "frames": key_frames(self.port), "track": exported_track(self.port, "closed-after.vmd")}
        if unknown.get("exit_code") == 0:
            problems.append("a component outside the closed set (camera_look_at_w) was accepted")
        problems += unwritten_problems(before, after, "the refused name outside the closed set")
        if after["frames"] != before["frames"]:
            problems.append("a name outside the closed set moved the camera row's key frames: %r -> %r"
                            % (before["frames"], after["frames"]))
        print("[t392] the data layer's own numbers, read back out of the exported keys: %r" % (checked,))
        print("[t392] a name outside the closed set: %r" % fold(unknown.get("text"), 300))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_D_the_same_judgement_turns_red_on_forged_readings(self):
        """三件反证都从外面伪造：喂回同一张画面、改盘上的字节、把键里的数换成夹具自己的。"""
        step = self.steps[6]
        self.assertEqual(step["component"], "camera_distance")
        self.assertEqual(moved_problems(step["before"]["picture"], step["held"]["picture"], "the control pair"),
                         [],
                         "the control reading about the picture following the number is already red")
        self.assertNotEqual(moved_problems(step["before"]["picture"], step["before"]["picture"], "the same picture"
                                          " twice"), [],
                            "the picture before the preview was accepted as 'the picture followed it'")
        self.assertEqual(byte_problems(step["held"]["picture"], step["landed"]["picture"], "the control pair"), [],
                         "the control reading about the key reproducing the picture is already red")
        doctored = bytearray(step["landed"]["picture"])
        doctored[0] = (doctored[0] + 1) % 256
        self.assertNotEqual(byte_problems(step["held"]["picture"], bytes(doctored), "one byte of the picture"
                                          " flipped on disk"), [],
                            "a picture with one byte flipped was accepted as the one the key reproduces")
        self.assertEqual(wrote_problems(records_of(step["landed"]["track"]), step["component"], step["value"]), [],
                         "the control reading about the key's number is already red")
        fixtures_own = dict(the_numbers_of(the_fixture()[1]), frame=15)
        self.assertNotEqual(wrote_problems([dict(the_fixture()[1], frame=FRAME)], step["component"],
                                           fixtures_own["distance"] + 1.0), [],
                            "the fixture's own key at frame 15 was accepted as the key this commit wrote")
        self.assertNotEqual(byte_problems(step["before"]["track"], step["landed"]["track"],
                                          "the track before the commit against the track after it"), [],
                            "a track that did not move at all was accepted as 'one commit wrote one key'")
        self.assertNotEqual(one_more_key_problems(step["before"]["frames"], step["before"]["frames"],
                                                  "a commit that wrote no key"), [],
                            "a commit that wrote no key was accepted as one key on this frame")
        self.assertNotEqual(written_once_problems({"undo_cursor": 3}, {"undo_cursor": 3, "undo_depth": 3},
                                                  "a commit that landed nothing"), [],
                            "a commit that landed no undo entry was accepted as exactly one")
        self.assertNotEqual(written_once_problems({"undo_cursor": 3}, {"undo_cursor": 4, "undo_depth": 9},
                                                  "a commit that left a redo tail"), [],
                            "a commit that left a redo tail behind was accepted as exactly one entry")
        print("[t392] six forged readings each went red on the same judgement")


if __name__ == "__main__":
    unittest.main(verbosity=2)
