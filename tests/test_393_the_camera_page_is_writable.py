#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 属性面板那一页只住在链接了界面层的那个程序里（properties_field / widgets / beat_viewport 都是窗口那一
#   半的读数），所以本模块起一次窗口进程（一次脚本走完整串），预算在 tests/window_ledger.py 里。
"""属性面板里给相机的数打数：边打边看画面跟着走，回车走的是回车那一条写入口。

一次 offscreen 窗口进程（一份脚本走完整串）：装一份模型、装上镜头轨（三条键在 0 / 15 / 30）、站到第 20 帧
（那里本来没有键）、把相机那一行选中，然后

一、往距离那一格打 60（面板给人看的是正的距离）：撤销栈不涨、镜头轨不多键、面板那一格读 60、第 20 帧的取景
   换成了候选（camera_gizmo 的来源）而 beat_viewport 交出去那一批的相机矩阵换了；回车之后撤销栈恰长一格、镜头轨这一帧
   恰多一条键、相机矩阵与打字那一步相同（键复现的就是你看见的那一份）。
二、那一次落笔写出来的字节与回车自己写出来的字节逐位相同：先撤销，再握住同一个候选（edit_camera 的 preview
   用的是数据层的 -60），按一次回车，两份镜头轨的字节一致 —— 两条路写的是同一条键。
三、面板显示度、写下去是弧度：往角度 Y 那一格打 45，面板读 45，导出的那条键里是 45 度换成弧度的那一个数；
   距离那一格打 60，键里是 -60（数据层的语言）。
四、视场角给小数被具名拒绝：打 30.5 与回车都被拒，判词点名这一格与这个数，撤销栈、镜头轨、相机矩阵一格不动。
五、透视那一格读得出也写得下：上一个读数说这一帧是开的，点一下（toggle）之后答案绿、撤销栈长一格、镜头轨这一帧
   多一条键、面板读关、导出的那条键里也是关。

期望值来自资产与规范：镜头轨那三条记录由 tests/fixture_bytes.py 从 camera-only.vmd 里读出来（0 / 15 / 30 帧，
第 20 帧与它前后两条键之间是插值）；"度给人看、弧度写下去、负距离、整数度"是 ADR 0044 与票面说的。判据里没有
一条读 src/ 下的文本，不取时间，不判任何像素（画面那一侧在这里判的是 beat_viewport 交出去那一批的相机矩阵与面板那几格）。
相机那一页只在相机是选择时摆在面板上，所以每条打字臂同时读面板自己报的可见性：打进去的那一格真在面板上，
而骨那一页不在（收起来的那一页里的格子由 test_397 判）。

判不了的：视锥与注视点画在哪个像素（test_388 的射程）；"换算只在一处"是结构，这里判的是同一个数在两侧各是什么
（面板 60 / 键里 -60，面板 45 / 键里 0.785398…），以及那层自己没有换算（test_392）。
"""
import json
import math
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402
from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t393-camera-panel")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")

#: 这一臂落键的那一帧：夹具自己的三条键在 0 / 15 / 30，所以 20 上本来没有键。
FRAME = 20
#: 面板上打的那个距离（正数 = 眼点在注视点前方）与它写下去的那个数（数据层：负数）。
DISTANCE_TEXT = "60"
DISTANCE_DATA = -60.0
#: 面板上打的那个角度（度）与键里该有的那个数（弧度）。
ANGLE_TEXT = "45"
ANGLE_DEGREES = 45.0
ANGLE_RADIANS = math.radians(45.0)
#: 视场角的小数：VMD 的一条镜头键带整度，于是它被具名拒绝。
FRACTION_TEXT = "30.5"
#: 装镜头轨时把三条键的视场角都拨成这个整度：第 20 帧的插值视场角因此也是它（落键不改画面）。
WHOLE_FOV = 30.0
LINEAR = bytes([20, 107, 20, 107])
#: VMD 一条镜头记录里那两个数各自的偏移（帧 4 字节之后是距离，距离之后是注视点三格、角度三格）：
#: 反证把第 FRAME 帧那条记录的这两个位置之一改掉，看同一个判据叫不叫。
DISTANCE_AT = 4
ANGLE_Y_AT = 20 + 4

MARK = "[[T393]] "

SCRIPT = r'''
import json
import mmdm


def named(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "message": type(exc).__name__ + ": " + str(exc), "data": {}}
    data = answer.get("data")
    return {"ok": bool(answer.get("ok")), "message": answer.get("message"),
            "data": data if isinstance(data, dict) else {}}


def cells():
    properties = (named("widgets").get("data") or {}).get("properties") or {}
    camera = properties.get("camera") or {}
    pages = properties.get("visible") or {}
    gizmo = named("camera_gizmo").get("data") or {}
    state = named("state").get("data") or {}
    frames = None
    for row in (named("row_model").get("data") or {}).get("rows") or []:
        if str(row.get("identity")) == "camera:0":
            frames = row.get("key_frames")
    flushed = named("beat_viewport").get("data") or {}
    return {"panel": dict((str(row.get("component")), row.get("value"))
                          for row in (camera.get("values") or [])),
            "visible": dict((name, pages.get(name)) for name in ("bone", "transform", "morph", "camera")),
            "has_camera": camera.get("has_camera"), "perspective": camera.get("perspective"),
            "source": gizmo.get("camera"),
            "gaze": [gizmo.get("pixel_x"), gizmo.get("pixel_y")],
            "undo_depth": state.get("undo_depth"), "undo_cursor": state.get("undo_cursor"),
            "camera_keys": frames, "matrix": flushed.get("camera_matrix_sha256")}


def say(tag, answer=None):
    said = None if answer is None else {"ok": answer.get("ok"), "message": answer.get("message")}
    print("[[T393]] " + json.dumps({"tag": tag, "answer": said, "cells": cells()},
                                   ensure_ascii=False, sort_keys=True), flush=True)


def export(tag, path):
    answer = named("export_camera", path=path)
    print("[[T393]] " + json.dumps({"tag": tag,
                                    "answer": {"ok": answer.get("ok"), "message": answer.get("message")}},
                                   ensure_ascii=False, sort_keys=True), flush=True)


@DOOR@
mmdm.invoke_operator("open_camera", path=@CAMERA@)["data"]
for _frame, _look_at, _angle, _distance in @WHOLE_FOV_KEYS@:
    mmdm.invoke_operator("camera_set_key", frame=_frame, look_at=_look_at, angle=_angle, distance=_distance,
                         fov="30", perspective="on")["data"]
mmdm.invoke_operator("set_frame", frame=@FRAME@)["data"]
mmdm.invoke_operator("select_row", row="camera:0")["data"]
say("start")

say("typed", named("properties_field", component="camera_distance", phase="typing", text=@DISTANCE_TEXT@))
say("committed", named("properties_field", component="camera_distance", phase="commit"))
export("export-panel", @EXPORT_PANEL@)
say("undone", named("undo"))
export("export-pristine", @EXPORT_PRISTINE@)

#   回车先得回到视口手里：刚刚那一格落笔把焦点留在了它自己身上（那是"在这一格里按回车"那条路），
#   而焦点在输入框里时回车归输入框 —— 真的按也能这么复现：先点一下视口，再按回车。
mmdm.invoke_operator("window_focus", widget="mmdm_viewport")["data"]
say("held", named("edit_camera", component="camera_distance", value=@DISTANCE_DATA@, phase="preview"))
say("returned", named("window_key", key="return"))
export("export-return", @EXPORT_RETURN@)
say("undone-return", named("undo"))
export("export-after-undo", @EXPORT_AFTER_UNDO@)

say("typed-angle", named("properties_field", component="camera_angle_y", phase="typing", text=@ANGLE_TEXT@))
say("committed-angle", named("properties_field", component="camera_angle_y", phase="commit"))
export("export-angle", @EXPORT_ANGLE@)
say("undone-angle", named("undo"))

say("typed-fraction", named("properties_field", component="camera_fov", phase="typing", text=@FRACTION_TEXT@))
export("export-fraction", @EXPORT_FRACTION@)
say("before-toggle")

say("toggled", named("properties_field", component="camera_perspective", phase="toggle"))
export("export-toggle", @EXPORT_TOGGLE@)
'''

#: 每一步自己的那一批格（打字、回车、撤销、那一格被点一下）。
TAGS = ("start", "typed", "committed", "undone", "held", "returned", "undone-return", "typed-angle",
        "committed-angle", "undone-angle", "typed-fraction", "before-toggle", "toggled")
#: 那几次 export_camera 自己印的那几行（它们是盘上的产物，不是控件手里的读数）。
EXPORTS = ("export-panel", "export-pristine", "export-return", "export-after-undo", "export-angle",
           "export-fraction", "export-toggle")

_RUN = []
_FIXTURE = []


def the_fixture():
    if not _FIXTURE:
        with open(CAMERA, "rb") as handle:
            _FIXTURE.append(fb.vmd(handle.read())["camera_records"])
    return _FIXTURE[0]


def the_fixture_frames():
    return [int(record["frame"]) for record in the_fixture()]


def whole_fov_keys():
    """夹具那三条键，视场角都拨成 30 度：第 20 帧的插值视场角于是也是整数的 30 度，落键不改画面。"""
    keys = []
    for record in the_fixture():
        keys.append((int(record["frame"]),
                     ",".join("%.9g" % float(value) for value in record["look_at"]),
                     ",".join("%.9g" % float(value) for value in record["angle"]),
                     "%.9g" % float(record["distance"])))
    return keys


def export_path(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_the_window():
    if _RUN:
        return _RUN[0]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    os.makedirs(TMP, exist_ok=True)
    script = os.path.join(TMP, "t393-script.py")
    source = (SCRIPT.replace("@DOOR@", door_script(MODEL))
                    .replace("@CAMERA@", repr(CAMERA)).replace("@FRAME@", str(FRAME))
                    .replace("@WHOLE_FOV_KEYS@", repr(whole_fov_keys()))
                    .replace("@DISTANCE_TEXT@", repr(DISTANCE_TEXT))
                    .replace("@DISTANCE_DATA@", repr(DISTANCE_DATA))
                    .replace("@ANGLE_TEXT@", repr(ANGLE_TEXT))
                    .replace("@FRACTION_TEXT@", repr(FRACTION_TEXT)))
    for tag, name in (("EXPORT_PANEL", "panel.vmd"), ("EXPORT_PRISTINE", "pristine.vmd"),
                      ("EXPORT_RETURN", "return.vmd"), ("EXPORT_AFTER_UNDO", "after-undo.vmd"),
                      ("EXPORT_ANGLE", "angle.vmd"), ("EXPORT_FRACTION", "fraction.vmd"),
                      ("EXPORT_TOGGLE", "toggle.vmd")):
        source = source.replace("@" + tag + "@", repr(export_path(name)))
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    proc = subprocess.run([environment.exe, "python", "--profile", "none", "--script", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    read = {}
    for line in text_of(proc).splitlines():
        if not line.startswith(MARK):
            continue
        said = json.loads(line[len(MARK):])
        read[said["tag"]] = said
    _RUN.append({"proc": proc, "blob": text_of(proc), "read": read})
    return _RUN[0]


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def track_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def records_at(records, frame):
    return [record for record in records if int(record["frame"]) == int(frame)]


def the_numbers_of(record):
    return {"look_at": tuple(float(value) for value in record["look_at"]),
            "angle": tuple(float(value) for value in record["angle"]),
            "distance": float(record["distance"]),
            "fov": int(record["fov"]),
            "perspective": bool(record["perspective"])}


def forge_float(track, at, value):
    """盘上那份导出的镜头轨里第 FRAME 帧那条记录在字节 at 处的那个 float 换掉：反证从字节这一侧伪造。"""
    for record in fb.vmd(track)["camera_records"]:
        if int(record["frame"]) != FRAME:
            continue
        forged = bytearray(record["record"])
        struct.pack_into("<f", forged, at, float(value))
        begin = record["offset"]
        return track[:begin] + bytes(forged) + track[begin + len(record["record"]):]
    raise AssertionError("the exported track carries no record on frame %d, so this counter-proof has nothing to"
                         " forge" % FRAME)


def byte_problems(left, right, what):
    if left == right:
        return []
    at = 0
    while at < min(len(left), len(right)) and left[at] == right[at]:
        at += 1
    return ["%s: %d bytes against %d bytes, the first difference is at byte %d"
            % (what, len(left), len(right), at)]


def panel_number(cells, component):
    try:
        return float((cells.get("panel") or {}).get(component))
    except (TypeError, ValueError):
        return None


def on_the_panel_problems(cells, what):
    """那一页在不在面板上：往这一页的格子里打字，前提是它真的摆在那里、而骨那一页不在。空 = 都对。"""
    page = cells.get("visible") if isinstance(cells, dict) else None
    if not isinstance(page, dict):
        return ["%s: the widgets reading carries no per-page visibility answer: %r" % (what, cells)]
    problems = []
    if page.get("camera") is not True:
        problems.append("%s: the camera page reports visible=%r, and this step typed into one of its cells"
                        % (what, page.get("camera")))
    if page.get("bone") is not False:
        problems.append("%s: the bone page reports visible=%r while the selection is the scene camera"
                        % (what, page.get("bone")))
    return problems


def followed_problems(start, typed):
    """打数这一下：撤销栈不动、镜头轨不多键、面板那一格就是打的数、画面那一侧的相机换了。空 = 都对。"""
    problems = []
    for cell in ("undo_depth", "undo_cursor"):
        if typed.get(cell) != start.get(cell):
            problems.append("typing a number into the camera page moved the undo stack (%s %r -> %r): a number"
                            " being typed is a candidate, not edit data"
                            % (cell, start.get(cell), typed.get(cell)))
    if typed.get("camera_keys") != start.get("camera_keys"):
        problems.append("typing moved the camera row's key frames (%r -> %r): a number being typed writes no key"
                        % (start.get("camera_keys"), typed.get("camera_keys")))
    read = panel_number(typed, "camera_distance")
    if read is None or abs(read - float(DISTANCE_TEXT)) > 1.0e-6:
        problems.append("the panel's distance cell reads %r while %s was typed into it"
                        % (read, DISTANCE_TEXT))
    if typed.get("source") == start.get("source"):
        problems.append("the frame's framing after typing is still the one it had before (%r): the picture did not"
                        " follow the number" % (typed.get("source"),))
    if not start.get("matrix") or typed.get("matrix") == start.get("matrix"):
        problems.append("the batch the beat_viewport handed over carries the camera matrix %r after typing and %r before"
                        " it: the picture did not follow the number"
                        % (typed.get("matrix"), start.get("matrix")))
    return problems


def one_entry_problems(before, after, what):
    """一次落笔一条撤销：游标恰走一格，而且栈里没有留下重做尾巴。空 = 是。"""
    cursor, landed, depth = before.get("undo_cursor"), after.get("undo_cursor"), after.get("undo_depth")
    problems = []
    if not isinstance(cursor, int) or not isinstance(landed, int) or landed != cursor + 1:
        problems.append("%s moved the undo cursor from %r to %r (expected exactly one entry)"
                        % (what, cursor, landed))
    elif depth != landed:
        problems.append("%s left a redo tail behind: depth %r with the cursor at %r" % (what, depth, landed))
    return problems


def landed_problems(before, committed, typed):
    """回车那一下：恰一条撤销、这一帧恰一条键、写下的取景就是刚才那一张画面。空 = 都对。"""
    problems = one_entry_problems(before, committed, "the Enter in a camera cell")
    wanted = sorted(list(before.get("camera_keys") or []) + [FRAME])
    if list(committed.get("camera_keys") or []) != wanted:
        problems.append("the camera row's key frames are %r after the Enter and this frame's key makes them %r"
                        % (committed.get("camera_keys"), wanted))
    if committed.get("source") == "candidate":
        problems.append("after the Enter the frame's framing is still the candidate's: the key the Enter wrote did"
                        " not take it over")
    if committed.get("matrix") != typed.get("matrix"):
        problems.append("the picture after the Enter (%r) is not the one the typed number showed (%r): the key does"
                        " not reproduce what you saw" % (committed.get("matrix"), typed.get("matrix")))
    read = panel_number(committed, "camera_distance")
    if read is None or abs(read - float(DISTANCE_TEXT)) > 1.0e-6:
        problems.append("the panel's distance cell reads %r after the Enter and %s was typed into it"
                        % (read, DISTANCE_TEXT))
    return problems


def degrees_problems(angle_cells, angle_track, distance_track):
    """面板显示度、写下去是弧度；面板显示正的距离、写下去是负的。空 = 都对。"""
    problems = []
    read = panel_number(angle_cells, "camera_angle_y")
    if read is None or abs(read - ANGLE_DEGREES) > 1.0e-6:
        problems.append("the panel's angle Y cell reads %r after the Enter and %r degrees were typed into it"
                        % (read, ANGLE_DEGREES))
    found = records_at(fb.vmd(angle_track)["camera_records"], FRAME)
    if len(found) != 1:
        problems.append("the exported track holds %d record(s) on frame %d after the Enter" % (len(found), FRAME))
    elif abs(the_numbers_of(found[0])["angle"][1] - ANGLE_RADIANS) > 1.0e-6:
        problems.append("the key's angle Y is %r and %r degrees is %r radians: the number the window shows is"
                        " converted once, and the key carries the data layer's own radians"
                        % (the_numbers_of(found[0])["angle"][1], ANGLE_DEGREES, ANGLE_RADIANS))
    found = records_at(fb.vmd(distance_track)["camera_records"], FRAME)
    if len(found) != 1:
        problems.append("the exported track holds %d record(s) on frame %d after the distance was typed"
                        % (len(found), FRAME))
    elif abs(the_numbers_of(found[0])["distance"] - DISTANCE_DATA) > 1.0e-5:
        problems.append("the key's distance is %r and the panel showed %s (the data layer's own number is %r)"
                        % (the_numbers_of(found[0])["distance"], DISTANCE_TEXT, DISTANCE_DATA))
    if found:
        curve = found[0]["interpolation"]
        for channel in range(0, 6):
            if curve[channel * 4:channel * 4 + 4] != LINEAR:
                problems.append("channel %d of the key carries the curve bytes %r and this writer writes VMD's"
                                " linear curve" % (channel, list(curve[channel * 4:channel * 4 + 4])))
    return problems


def refused_problems(answer, before, after, track_after, what):
    """一次被具名拒绝的输入：判词点名这一格与这个数，撤销栈、镜头轨、画面一格不动。空 = 都对。"""
    problems = []
    if answer is None or answer.get("ok") is not False:
        problems.append("%s was accepted: a VMD camera key carries whole degrees" % what)
        return problems
    said = str(answer.get("message") or "")
    for wanted in ("camera_fov", FRACTION_TEXT):
        if wanted not in said:
            problems.append("%s does not name %r (it says %r)" % (what, wanted, said[:400]))
    for cell in ("undo_depth", "undo_cursor"):
        if after.get(cell) != before.get(cell):
            problems.append("%s moved the undo stack (%s %r -> %r)" % (what, cell, before.get(cell), after.get(cell)))
    if after.get("camera_keys") != before.get("camera_keys"):
        problems.append("%s moved the camera row's key frames (%r -> %r)"
                        % (what, before.get("camera_keys"), after.get("camera_keys")))
    if after.get("matrix") != before.get("matrix"):
        problems.append("%s moved the picture's camera (%r -> %r): a refused number is not held as a candidate"
                        % (what, before.get("matrix"), after.get("matrix")))
    problems += byte_problems(track_after, before.get("track"), "%s: the exported camera track" % what)
    return problems


def toggled_problems(before, toggled, track):
    """透视那一格：面板读关了、撤销栈长一格、这一帧多一条键、键里也是关。空 = 都对。"""
    problems = []
    if before.get("perspective") is not True:
        problems.append("this arm judges nothing: the frame's perspective cell already reads %r before the click"
                        % (before.get("perspective"),))
    if toggled.get("perspective") is not False:
        problems.append("the perspective cell reads %r after the click and %r before it"
                        % (toggled.get("perspective"), before.get("perspective")))
    problems += one_entry_problems(before, toggled, "one click on the perspective cell")
    wanted = sorted(list(before.get("camera_keys") or []) + [FRAME])
    if list(toggled.get("camera_keys") or []) != wanted:
        problems.append("the camera row's key frames are %r after the click and this frame's key makes them %r"
                        % (toggled.get("camera_keys"), wanted))
    found = records_at(fb.vmd(track)["camera_records"], FRAME)
    if len(found) != 1:
        problems.append("the exported track holds %d record(s) on frame %d after the click" % (len(found), FRAME))
    elif the_numbers_of(found[0])["perspective"] is not False:
        problems.append("the key's perspective flag is %r after the click and the cell read %r before it"
                        % (the_numbers_of(found[0])["perspective"], before.get("perspective")))
    return problems


class TheCameraPageIsWritableTest(unittest.TestCase):
    """一次窗口进程：面板里打数、回车、透视那一格，读的是面板自己的读数、撤销栈、行模型与导出的字节。"""

    @classmethod
    def setUpClass(cls):
        cls.launch = run_the_window()
        cls.read = cls.launch["read"]

    def cells(self, tag):
        if tag not in self.read:
            raise AssertionError("this run printed no %r line (it printed %r):\n%s"
                                 % (tag, sorted(self.read), fold(self.launch["blob"], 3000)))
        if "cells" not in self.read[tag]:
            raise AssertionError("the %r line carries no cells of its own: %r" % (tag, self.read[tag]))
        return self.read[tag]["cells"]

    def answer(self, tag):
        return self.read[tag]["answer"]

    def test_A_the_whole_run_is_green(self):
        self.assertEqual(self.launch["proc"].returncode, 0,
                         "the window program did not finish green:\n%s" % fold(self.launch["blob"], 3000))
        for tag in TAGS:
            self.cells(tag)
        for tag in EXPORTS:
            if tag not in self.read:
                raise AssertionError("this run printed no %r line (it printed %r):\n%s"
                                     % (tag, sorted(self.read), fold(self.launch["blob"], 3000)))
        print("[t393] the fixture's own camera key frames: %r (this arm writes on frame %d)"
              % (the_fixture_frames(), FRAME))
        print("[t393] the camera row's key frames at every step: %r"
              % dict((tag, self.cells(tag).get("camera_keys")) for tag in TAGS))

    def test_B_typing_into_a_camera_cell_moves_the_picture(self):
        """一：打字是候选（撤销栈不动、没有键），画面跟着走；回车落一条键一条撤销，键复现那一张画面。"""
        start, typed, committed = self.cells("start"), self.cells("typed"), self.cells("committed")
        problems = on_the_panel_problems(start, "the camera page before the distance was typed")
        problems += on_the_panel_problems(typed, "the camera page while the distance was being typed")
        problems += followed_problems(start, typed) + landed_problems(start, committed, typed)
        print("[t393] distance: panel %r -> %r, source %r -> %r, matrix %r -> %r -> %r, undo %r -> %r -> %r"
              % (panel_number(start, "camera_distance"), panel_number(typed, "camera_distance"),
                 start.get("source"), typed.get("source"), start.get("matrix"), typed.get("matrix"),
                 committed.get("matrix"), start.get("undo_depth"), typed.get("undo_depth"),
                 committed.get("undo_depth")))
        self.assertEqual(start.get("camera_keys"), the_fixture_frames(),
                         "the camera row does not carry the fixture track's frames before this arm: %r"
                         % (start.get("camera_keys"),))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_C_the_commits_write_is_the_one_the_return_writes(self):
        """二：面板那一次落笔的字节与回车自己写出来的字节逐位相同 —— 两条路写的是同一条键。"""
        panel = track_bytes(os.path.join(TMP, "panel.vmd"))
        returned = track_bytes(os.path.join(TMP, "return.vmd"))
        pristine = track_bytes(os.path.join(TMP, "pristine.vmd"))
        problems = byte_problems(panel, returned,
                                 "the camera track the panel's Enter wrote against the one the Return wrote")
        found = records_at(fb.vmd(panel)["camera_records"], FRAME)
        if len(found) != 1:
            problems.append("the panel's Enter left %d record(s) on frame %d" % (len(found), FRAME))
        elif abs(the_numbers_of(found[0])["distance"] - DISTANCE_DATA) > 1.0e-5:
            problems.append("the key the panel's Enter wrote carries distance %r and the panel showed %s"
                            % (the_numbers_of(found[0])["distance"], DISTANCE_TEXT))
        problems += byte_problems(track_bytes(os.path.join(TMP, "after-undo.vmd")), pristine,
                                 "the camera track after one undo against the one before the Enter")
        print("[t393] panel Enter %d bytes / Return %d bytes / pristine %d bytes"
              % (len(panel), len(returned), len(pristine)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_D_the_panel_shows_degrees_and_writes_radians(self):
        """三：面板显示度与正的距离；写下去的是弧度与负距离。"""
        cells = self.cells("committed-angle")
        angle_track = track_bytes(os.path.join(TMP, "angle.vmd"))
        distance_track = track_bytes(os.path.join(TMP, "panel.vmd"))
        problems = degrees_problems(cells, angle_track, distance_track)
        print("[t393] angle: panel %r, key %r (expected %r radians)"
              % (panel_number(cells, "camera_angle_y"),
                 the_numbers_of(records_at(fb.vmd(angle_track)["camera_records"], FRAME)[0])["angle"][1]
                 if records_at(fb.vmd(angle_track)["camera_records"], FRAME) else None, ANGLE_RADIANS))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_E_a_fractional_field_of_view_is_refused_by_name(self):
        """四：视场角的小数在面板里也被具名拒绝，一个字节都不写、画面一格不动、这一格回到帧自己的整数度。"""
        before = dict(self.cells("undone-angle"), track=track_bytes(os.path.join(TMP, "pristine.vmd")))
        after = dict(self.cells("typed-fraction"), track=track_bytes(os.path.join(TMP, "fraction.vmd")))
        problems = refused_problems(self.answer("typed-fraction"), before, after, after["track"],
                                    "typing 30.5 degrees into the field of view")
        read = panel_number(after, "camera_fov")
        if read is None or abs(read - WHOLE_FOV) > 1.0e-6:
            problems.append("the field of view cell reads %r after a refused 30.5 and this frame's own framing is"
                            " %r whole degrees: the refused number was not given back to the frame" % (read, WHOLE_FOV))
        print("[t393] 30.5 degrees: typing says %r; the cell reads %r"
              % (fold(str(self.answer("typed-fraction").get("message")), 200), read))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_F_the_perspective_cell_reads_and_writes(self):
        """五：透视那一格读得出也写得下。"""
        before = self.cells("before-toggle")
        toggled = self.cells("toggled")
        answer = self.answer("toggled")
        track = track_bytes(os.path.join(TMP, "toggle.vmd"))
        problems = toggled_problems(before, toggled, track)
        if answer is None or answer.get("ok") is not True:
            problems.append("the click on the perspective cell was refused (%r)"
                            % (None if answer is None else fold(str(answer.get("message")), 400),))
        print("[t393] perspective %r -> %r, undo %r -> %r, keys %r -> %r"
              % (before.get("perspective"), toggled.get("perspective"), before.get("undo_depth"),
                 toggled.get("undo_depth"), before.get("camera_keys"), toggled.get("camera_keys")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_G_the_same_judgement_turns_red_on_forged_readings(self):
        """三件反证都从外面伪造：喂回同一份读数、改盘上的字节、把错的期望值交给同一个判据。"""
        start, typed, committed = self.cells("start"), self.cells("typed"), self.cells("committed")
        self.assertEqual(on_the_panel_problems(start, "the control"), [],
                         "the control reading about the camera page is already red: %r" % (start.get("visible"),))
        self.assertNotEqual(on_the_panel_problems(dict(start, visible=dict(start["visible"], camera=False)),
                                                 "a camera page that is not on the panel"), [],
                            "a camera page that is not on the panel was accepted as the one that was typed into")
        self.assertEqual(followed_problems(start, typed), [], "the control reading about typing is already red")
        self.assertNotEqual(followed_problems(start, start), [],
                            "the reading before typing was accepted as 'the picture followed the number'")
        self.assertEqual(landed_problems(start, committed, typed), [],
                         "the control reading about the Enter is already red")
        self.assertNotEqual(landed_problems(start, committed, start), [],
                            "a picture that never moved was accepted as the one the key reproduces")
        panel = track_bytes(os.path.join(TMP, "panel.vmd"))
        returned = track_bytes(os.path.join(TMP, "return.vmd"))
        self.assertEqual(byte_problems(panel, returned, "the control pair"), [],
                         "the control reading about the two writers is already red")
        doctored = bytearray(returned)
        doctored[len(doctored) // 2] = (doctored[len(doctored) // 2] + 1) % 256
        self.assertNotEqual(byte_problems(panel, bytes(doctored), "one byte of the Return's track flipped on disk"),
                            [],
                            "a track with one byte flipped was accepted as the same track")
        self.assertNotEqual(byte_problems(panel, track_bytes(os.path.join(TMP, "pristine.vmd")),
                                          "the track before the Enter"), [],
                            "a track that did not move at all was accepted as one key written")
        angle_track = track_bytes(os.path.join(TMP, "angle.vmd"))
        cells = self.cells("committed-angle")
        self.assertEqual(degrees_problems(cells, angle_track, panel), [],
                         "the control reading about the units is already red")
        self.assertNotEqual(degrees_problems(cells, forge_float(angle_track, ANGLE_Y_AT, ANGLE_DEGREES), panel), [],
                            "a key that carries 45 where 45 degrees in radians belongs was accepted")
        self.assertNotEqual(degrees_problems(cells, angle_track, forge_float(panel, DISTANCE_AT, -DISTANCE_DATA)), [],
                            "a key that carries the positive distance the panel shows was accepted")
        before = dict(self.cells("undone-angle"), track=track_bytes(os.path.join(TMP, "pristine.vmd")))
        accepted = refused_problems({"ok": True, "message": ""}, before, before, before["track"],
                                    "a fractional field of view that was accepted")
        self.assertNotEqual(accepted, [], "an accepted fractional field of view was judged green")
        moved = refused_problems({"ok": False, "message": "camera_fov 30.5 nothing was written"}, before,
                                 dict(before, undo_cursor=(before.get("undo_cursor") or 0) + 1), before["track"],
                                 "a refusal that moved the undo stack")
        self.assertNotEqual(moved, [], "a refusal that moved the undo stack was judged green")
        toggled = self.cells("toggled")
        self.assertNotEqual(toggled_problems(before, dict(toggled, perspective=before.get("perspective")),
                                             track_bytes(os.path.join(TMP, "toggle.vmd"))), [],
                            "a click that left the perspective cell where it was was accepted as a write")
        print("[t393] nine forged readings each went red on the same judgement")


if __name__ == "__main__":
    unittest.main(verbosity=2)
