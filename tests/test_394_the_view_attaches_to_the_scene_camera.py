#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一族判的是真窗口里那一格附着：视口交上去的那一批字节、相机图形画不画、点不点得中、
#   菜单那一行的勾选态，以及真指针走过的那三格手势。这些读数只有链了界面层的窗口才有，预算在
#   tests/window_ledger.py 里。
"""视角附着：视口改用场景相机这一帧的取景，三格鼠标手势直接写它，相机图形不画也不点。

一次窗口进程（一次脚本）走完整串，期望值来自资产与规范：

* 镜头轨是 tests/fixture_bytes.py 从 camera-only.vmd 的字节里改出来的一份：第 0 帧那个键的俯仰
  1.6 弧度与距离 -600 都越过自由视角原来停的那两处（1.5 与 5..400），今天两台相机都不夹取，所以它
  就是"越界值原样落地"的那个样本，改完再用同一份字节读回来对账；
* 附着之后 [CAMERA] 报的注视点 / 角度 / 距离 / 视场角 / 透视就是那个键的五个数（一个都没被夹到
  边界上）；[NAV] 的 source 从 editor-camera 换成镜头轨，beat_viewport 之后 upload 那一格等于 assembly /
  picking / scene（控件手里那一批就是场景相机这一帧）；
* 中键拖 + Shift 加中键拖 + 滚轮各写一个数：轨道只动角度、平移只动注视点、推拉只动距离，
  另外两个数逐位不变，撤销栈一步都不动；回车那一下才涨一格，并且候选的五个数原样成了这一帧的键；
* 附着时相机图形不画（[CAMERA] drawn=0），点它那个注视点的像素选不中它；取消附着之后回到编辑器
  相机（[NAV] active=1 attached=0 source=editor-camera），图形重新画、也重新点得中；
* 取消附着取景不跳：附着着的那一帧与取消之后的那一帧各写一张 render_frame，两张 PNG 逐字节相同；
* 窗口那条指针路与脚本那条 move_view 落在同一处：同样的 120x40 像素轨道，两条路得到的五个数逐格相同。

反证都从外面伪造：把边界值 1.5 / 400 喂进同一个判定函数、把两次读数换成同一份、把勾选态反过来、
把两张图换成另一帧的字节。判据不读 src/ 下的文本，不取时间，不看机器忙不忙。

判不了：属性面板里那五格与这条会话状态的关系（票 05 的射程）；镜头键的字节（票 03 的射程）。
"""
import json
import os
import re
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
from test_13_gui_shell import gui_environment  # noqa: E402
from test_161_the_menu_turns_the_display_switches import menu_rows  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t394-view-attach")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
CLAMPED = os.path.join(TMP, "clamped-camera.vmd")
NO_JUMP_BEFORE = os.path.join(TMP, "no-jump-before.png")
NO_JUMP_AFTER = os.path.join(TMP, "no-jump-after.png")

MENU_ROW = "mmdm_action_view_attach"
VIEW_MENU = "mmdm_menu_view"

#: 那份样本的五个数：MMD 相机的语言（角度是弧度、距离是负数、视场角是整数度）。俯仰 1.6 越过编辑器
#: 相机 1.5 的夹取边界，距离 600 越过 400 的那一条，于是"夹取不生效"有一个能说话的样本。
KEY_FRAME = 0
KEY_LOOK_AT = (0.0, 10.0, 0.0)
KEY_ANGLE = (1.6, 0.0, 0.0)
KEY_DISTANCE = -600.0
KEY_FOV = 30.0
KEY_PERSPECTIVE = 1
#: 轨道多拖 10 个像素：俯仰 1.6 -> 1.7（夹取生效时会停在 1.5）。
OUTWARD_DRAG = 10.0
#: 滚轮往远处两格：距离 600 -> 610（每格 5 个 MMD 单位；夹取生效时会停在 400）。
WHEEL_OUT = -2

#: 自由视角原来停的那两处（俯仰 1.5、距离 400）：判定函数点名它们，反证把读数换成它们。
PITCH_LIMIT = 1.5
DISTANCE_LIMIT = 400.0
#: 读数里的数与资产里的数允许的差（float32 打印成 9 位有效数字）。
TOLERANCE = 1e-5

#: 指针那两次落点：中键按住时指针从 400 拖到 520（120 x 40 像素）。
PRESS_AT = (400.0, 300.0)
ORBIT_TO = (520.0, 340.0)
#: 第二次轨道只竖着走 10 个像素：俯仰越过夹取边界的方向。
OUTWARD_TO = (400.0, 310.0)
#: 平移那一拖：Shift 加中键，30 x -10 像素。
PAN_TO = (430.0, 290.0)

STEP_LINE = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.*?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) upload=(?P<upload>\S+) "
    r"viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
NAV_LINE = re.compile(
    r"^\[NAV\] window op (?P<index>\d+) active=(?P<active>[01]) "
    r"attached=(?P<attached>[01]) source=(?P<source>\S+) scene_source=(?P<scene_source>\S+) "
    r"frame=(?P<frame>-?\d+) pivot=\((?P<pivot>[^)]*)\) yaw=(?P<yaw>\S+) pitch=(?P<pitch>\S+) "
    r"distance=(?P<distance>\S+) gesture=(?P<gesture>\S+) phase=(?P<phase>\S+) button=(?P<button>\S+) "
    r"dx=(?P<dx>\S+) dy=(?P<dy>\S+) steps=(?P<steps>-?\d+) "
    r"assembly=(?P<assembly>\S+) picking=(?P<picking>\S+) scene=(?P<scene>\S+) "
    r"cameras_matched=(?P<cameras_matched>[01]) upload=(?P<upload>\S+) widget_camera=(?P<widget_camera>\S+) "
    r"nav_events=(?P<nav_events>-?\d+) handled=(?P<handled>-?\d+) fell_through=(?P<fell_through>-?\d+) "
    r"delivery_failures=(?P<delivery_failures>\d+) undo_depth=(?P<undo_depth>\d+) "
    r"undo_cursor=(?P<undo_cursor>\d+) digest=(?P<digest>\S+)$")
CAMERA_LINE = re.compile(
    r"^\[CAMERA\] window op (?P<index>\d+) selected=(?P<selected>[01]) has_camera=(?P<has_camera>[01]) "
    r"drawn=(?P<drawn>[01]) frame=(?P<frame>-?\d+) source=(?P<source>\S+) "
    r"look_at=\((?P<look_at>[^)]*)\) angle=\((?P<angle>[^)]*)\) distance=(?P<distance>\S+) "
    r"fov=(?P<fov>\S+) perspective=(?P<perspective>[01]) pixel=\((?P<px>[^,]+),(?P<py>[^)]*)\) "
    r"radius=(?P<radius>\S+) has_error=(?P<has_error>[01])$")
SELECTED_CAMERA = re.compile(r"\bselected_camera=(?P<value>[01])\b")


def number(text):
    return float(text)


def triple(text):
    return tuple(number(piece.strip()) for piece in (text or "").split(","))


def fold_script(lines):
    return "import mmdm\n" + "".join(line + "\n" for line in lines)


def make_the_out_of_bounds_camera():
    """camera-only.vmd 的第 0 帧那个键改成边界之外的那一份；字节写下去再用同一份读法对账。"""
    os.makedirs(TMP, exist_ok=True)
    with open(CAMERA, "rb") as handle:
        raw = bytearray(handle.read())
    first = fb.vmd(bytes(raw))["camera_records"][0]["offset"]
    struct.pack_into("<f", raw, first + 4, KEY_DISTANCE)
    struct.pack_into("<3f", raw, first + 8, *KEY_LOOK_AT)
    struct.pack_into("<3f", raw, first + 20, *KEY_ANGLE)
    struct.pack_into("<i", raw, first + 56, int(KEY_FOV))
    raw[first + 60] = 0 if KEY_PERSPECTIVE else 1
    with open(CLAMPED, "wb") as handle:
        handle.write(raw)
    record = fb.vmd(bytes(raw))["camera_records"][0]
    if record["frame"] != KEY_FRAME:
        raise AssertionError("the specimen's first key is frame %r, not %r" % (record["frame"], KEY_FRAME))
    for name, wanted in (("look_at", KEY_LOOK_AT), ("angle", KEY_ANGLE)):
        if not all(abs(a - b) <= TOLERANCE for a, b in zip(record[name], wanted)):
            raise AssertionError("the specimen's %s reads %r on disk, not %r" % (name, record[name], wanted))
    if abs(record["distance"] - KEY_DISTANCE) > TOLERANCE or abs(record["fov"] - KEY_FOV) > TOLERANCE:
        raise AssertionError("the specimen's distance / fov read %r / %r on disk, not %r / %r"
                             % (record["distance"], record["fov"], KEY_DISTANCE, KEY_FOV))
    if bool(record["perspective"]) != bool(KEY_PERSPECTIVE):
        raise AssertionError("the specimen's perspective reads %r on disk" % (record["perspective"],))
    return CLAMPED


def script_lines():
    open_call = "mmdm.invoke_operator"
    return [
        open_call + "('add_model', path=%r)" % MODEL,
        open_call + "('open_camera', path=%r)" % CLAMPED,
        open_call + "('set_frame', frame=%d)" % KEY_FRAME,
        open_call + "('render_display', overlay='on')",
        open_call + "('move_view', gesture='orbit', dx='120', dy='40')",
        open_call + "('beat_viewport')",
        open_call + "('trigger_action', action=%r)" % MENU_ROW,
        open_call + "('beat_viewport')",
        "attached = " + open_call + "('camera_gizmo')['data']",
        open_call + "('pick', x=attached['pixel_x'], y=attached['pixel_y'])",
        open_call + "('select_model')",
        open_call + "('view_mouse', phase='press', x=%r, y=%r)" % PRESS_AT,
        open_call + "('view_mouse', phase='move', x=%r, y=%r)" % ORBIT_TO,
        open_call + "('view_mouse', phase='release', x=%r, y=%r)" % ORBIT_TO,
        open_call + "('beat_viewport')",
        open_call + "('window_key', key='escape')",
        open_call + "('move_view', gesture='orbit', dx='120', dy='40')",
        open_call + "('beat_viewport')",
        open_call + "('window_key', key='escape')",
        open_call + "('view_mouse', phase='press', x=%r, y=%r)" % PRESS_AT,
        open_call + "('view_mouse', phase='move', x=%r, y=%r)" % OUTWARD_TO,
        open_call + "('view_mouse', phase='release', x=%r, y=%r)" % OUTWARD_TO,
        open_call + "('view_mouse', phase='press', x=%r, y=%r, shift='on')" % PRESS_AT,
        open_call + "('view_mouse', phase='move', x=%r, y=%r, shift='on')" % PAN_TO,
        open_call + "('view_mouse', phase='release', x=%r, y=%r, shift='on')" % PAN_TO,
        open_call + "('view_mouse', phase='wheel', steps=%d)" % WHEEL_OUT,
        open_call + "('beat_viewport')",
        open_call + "('window_key', key='return')",
        open_call + "('beat_viewport')",
        open_call + "('render_frame', output=%r, device='cpu')" % NO_JUMP_BEFORE,
        open_call + "('trigger_action', action=%r)" % MENU_ROW,
        open_call + "('render_frame', output=%r, device='cpu')" % NO_JUMP_AFTER,
        open_call + "('beat_viewport')",
        "detached = " + open_call + "('camera_gizmo')['data']",
        open_call + "('pick', x=detached['pixel_x'], y=detached['pixel_y'])",
        open_call + "('select_model')",
        open_call + "('trigger_action', action=%r)" % MENU_ROW,
    ]


#: 每一步的名字：位置就是窗口探针报的 op 序号（脚本里每条最外层调用各一步）。
STEPS = ("model", "camera", "frame", "overlay", "away", "beat_viewport-away", "attach", "beat_viewport-attached",
         "gizmo-attached", "pick-attached", "clear", "orbit-press", "orbit-move", "orbit-release",
         "beat_viewport-orbit", "drop-orbit", "parity", "beat_viewport-parity", "drop-parity", "outward-press",
         "outward-move", "outward-release", "pan-press", "pan-move", "pan-release", "wheel",
         "beat_viewport-gestures", "return", "beat_viewport-return", "render-before", "detach", "render-after",
         "beat_viewport-detached", "gizmo-detached", "pick-detached", "clear-again", "attach-again")


def run_the_window():
    make_the_out_of_bounds_camera()
    path = os.path.join(TMP, "view-attach.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(fold_script(script_lines()))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_UI_LANG", "MMDM_UI_LANG_CLICKS"):
        env.pop(name, None)
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def readings(blob):
    out = {"step": {}, "nav": {}, "camera": {}, "menu": menu_rows(blob), "menu_after": menu_rows(blob, after=True)}
    for line in (blob or "").splitlines():
        text = line.strip()
        match = STEP_LINE.match(text)
        if match is not None:
            fields = match.groupdict()
            fields["selected_camera"] = None
            found = SELECTED_CAMERA.search(fields.get("state") or "")
            if found is not None:
                fields["selected_camera"] = found.group("value") == "1"
            out["step"][int(fields["index"])] = fields
            continue
        match = NAV_LINE.match(text)
        if match is not None:
            out["nav"][int(match.group("index"))] = match.groupdict()
            continue
        match = CAMERA_LINE.match(text)
        if match is not None:
            fields = match.groupdict()
            fields["look_at_tuple"] = triple(fields["look_at"])
            fields["angle_tuple"] = triple(fields["angle"])
            fields["distance_value"] = number(fields["distance"])
            fields["fov_value"] = number(fields["fov"])
            fields["perspective_value"] = int(fields["perspective"])
            fields["drawn_bool"] = fields["drawn"] == "1"
            fields["selected_bool"] = fields["selected"] == "1"
            fields["pixel_tuple"] = (number(fields["px"]), number(fields["py"]))
            out["camera"][int(fields["index"])] = fields
    return out


def framing(camera):
    return {"look_at": camera["look_at_tuple"], "angle": camera["angle_tuple"],
            "distance": camera["distance_value"], "fov": camera["fov_value"],
            "perspective": camera["perspective_value"]}


def same(left, right, tolerance=TOLERANCE):
    if isinstance(left, tuple) and isinstance(right, tuple):
        return len(left) == len(right) and all(same(a, b, tolerance) for a, b in zip(left, right))
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return abs(float(left) - float(right)) <= tolerance
    return left == right


def framing_equal(left, right):
    return all(same(left[name], right[name]) for name in ("look_at", "angle", "distance", "fov", "perspective"))


# ---------------------------------------------------------------- 判定函数（正控与反证共用）

def attach_problems(attach, beat_before, beat_after, key):
    """附着那一下：菜单那一行落的命令、视口那一台换成场景相机、交上去的那一批就是它。"""
    problems = []
    if (attach["step"].get("ok"), attach["step"].get("status")) != ("1", "ok"):
        problems.append("the View menu row's attach was refused: %s" % attach["step"].get("message"))
    if attach["step"].get("command") != "attach_view":
        problems.append("the row landed on %r, not on attach_view" % (attach["step"].get("command"),))
    nav = attach["nav"]
    if nav.get("attached") != "1":
        problems.append("the session cell still reads attached=%s after the row was clicked" % nav.get("attached"))
    if nav.get("active") != "1":
        problems.append("the editor camera was deactivated by attaching (active=%s): attaching must not touch it"
                        % nav.get("active"))
    if nav.get("source") == "editor-camera":
        problems.append("the viewport still looks through the editor camera after attaching (source=%s)"
                        % nav.get("source"))
    camera = attach["camera"]
    if camera.get("drawn_bool"):
        problems.append("the camera gizmo is still drawn while the viewport is inside that camera")
    got = framing(camera)
    if not framing_equal(got, key):
        problems.append("the framing the viewport shows is %r, not the track's own %r (a clamped number is a"
                        " rewritten framing)" % (got, key))
    after = beat_after["nav"]
    if not (after.get("upload") == after.get("assembly") == after.get("picking") == after.get("scene")):
        problems.append("the batch the widget holds is not the scene camera's: upload=%s assembly=%s picking=%s"
                        " scene=%s" % (after.get("upload"), after.get("assembly"), after.get("picking"),
                                       after.get("scene")))
    if after.get("cameras_matched") != "1":
        problems.append("the viewport and the pick do not sample the same camera after attaching")
    if after.get("upload") == beat_before["nav"].get("upload"):
        problems.append("the batch did not change when the view was attached to the scene camera"
                        " (upload stayed %s)" % after.get("upload"))
    return problems


def menu_problems(before_rows, after_rows):
    problems = []
    before = before_rows.get(MENU_ROW)
    after = after_rows.get(MENU_ROW)
    if before is None or after is None:
        return ["the View menu carries no %s row" % MENU_ROW]
    if not (before["checkable"] and after["checkable"]):
        problems.append("the attach row is not checkable")
    if before["checked"]:
        problems.append("the attach row is ticked while the session cell is off")
    if not after["checked"]:
        problems.append("the attach row is not ticked while the session cell is on")
    return problems


def not_clickable_problems(attached_camera, pick_step):
    problems = []
    if attached_camera.get("drawn_bool"):
        problems.append("the camera gizmo is drawn while the viewport is inside that camera")
    if pick_step.get("selected_camera"):
        problems.append("a click on the gaze dot selected the camera while the viewport is inside it")
    return problems


def clickable_again_problems(detached_camera, pick_step):
    problems = []
    if not detached_camera.get("drawn_bool"):
        problems.append("the camera gizmo is not drawn after the view went back to the editor camera")
    if not pick_step.get("selected_camera"):
        problems.append("a click on the gaze dot did not select the camera after detaching")
    return problems


GROUP_NAMES = ("look_at", "angle", "distance", "fov", "perspective")


def one_number_problems(before, after, moved):
    """恰好那一组数动了，其余每一组逐位不变；视场角与透视永远不给手势。"""
    problems = []
    for name in GROUP_NAMES:
        changed = not same(before[name], after[name])
        if name == moved and not changed:
            problems.append("the gesture did not write %s (%r stayed)" % (name, before[name]))
        if name != moved and changed:
            problems.append("the gesture also rewrote %s (%r -> %r)" % (name, before[name], after[name]))
    return problems


def clamp_problems(key, orbit_after, pan_after, zoom_after):
    """那几个数越过自由视角原来停的那两处之后，一个都没有被夹到那些值上。"""
    problems = []
    if abs(key["angle"][0] - KEY_ANGLE[0]) > TOLERANCE or abs(key["distance"] - KEY_DISTANCE) > TOLERANCE:
        problems.append("the specimen the viewport shows is not the out-of-bounds track key: %r" % (key,))
    pitch = orbit_after["angle"][0]
    if pitch <= KEY_ANGLE[0]:
        problems.append("dragging further down did not push the pitch past 1.6 (it is %r)" % (pitch,))
    if abs(pitch - PITCH_LIMIT) <= TOLERANCE:
        problems.append("the pitch stopped at %r, a value the free view used to clamp to" % PITCH_LIMIT)
    magnitude = abs(zoom_after["distance"])
    if magnitude <= abs(KEY_DISTANCE):
        problems.append("scrolling out did not push the distance past 600 (it is %r)" % (magnitude,))
    if abs(magnitude - DISTANCE_LIMIT) <= TOLERANCE:
        problems.append("the distance stopped at %r, a value the free view used to clamp to" % DISTANCE_LIMIT)
    return problems


def undo_problems(gesture_navs, return_nav, start_nav):
    problems = []
    start = int(start_nav["undo_depth"])
    for label, nav in gesture_navs:
        if int(nav["undo_depth"]) != start or int(nav["undo_cursor"]) != int(start_nav["undo_cursor"]):
            problems.append("%s moved the undo stack (depth %s -> %s, cursor %s -> %s): a gesture holds a"
                            " candidate and writes no key" % (label, start_nav["undo_depth"], nav["undo_depth"],
                                                              start_nav["undo_cursor"], nav["undo_cursor"]))
    if int(return_nav["undo_depth"]) != start + 1:
        problems.append("the Return did not land exactly one undo entry (depth %s -> %s)"
                        % (start, return_nav["undo_depth"]))
    if int(return_nav["undo_cursor"]) != int(start_nav["undo_cursor"]) + 1:
        problems.append("the Return did not move the undo cursor by one (%s -> %s)"
                        % (start_nav["undo_cursor"], return_nav["undo_cursor"]))
    return problems


def parity_problems(mouse_framing, script_framing):
    if framing_equal(mouse_framing, script_framing):
        return []
    return ["the window's pointer drag and the script's move_view did not land in the same place: %r vs %r"
            % (mouse_framing, script_framing)]


def no_jump_problems(before, after, detach):
    problems = []
    if detach["nav"].get("attached") != "0":
        problems.append("the session cell still reads attached=%s after the detach" % detach["nav"].get("attached"))
    if detach["nav"].get("active") != "1" or detach["nav"].get("source") != "editor-camera":
        problems.append("the view did not go back to the editor camera (active=%s source=%s)"
                        % (detach["nav"].get("active"), detach["nav"].get("source")))
    if before != after:
        problems.append("the picture jumped when the view went back to the editor camera: the frame before the"
                        " detach and the frame after it are not the same bytes (%d vs %d)"
                        % (len(before or b""), len(after or b"")))
    return problems


# ---------------------------------------------------------------- 判据

class TheViewAttachesToTheSceneCameraTest(unittest.TestCase):
    """真窗口里：那一格附着、它那一行菜单、三格鼠标手势、相机图形与取景不跳。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.proc = run_the_window()
        cls.blob = (cls.proc.stdout or "") + "\n" + (cls.proc.stderr or "")
        cls.read = readings(cls.proc.stdout or "")
        cls.key = {"look_at": KEY_LOOK_AT, "angle": KEY_ANGLE, "distance": KEY_DISTANCE, "fov": KEY_FOV,
                   "perspective": KEY_PERSPECTIVE}

    def step(self, name):
        index = STEPS.index(name)
        if index not in self.read["step"]:
            raise AssertionError("the window run printed no [STEP] line for %r (op %d):\n%s"
                                 % (name, index, fold(self.blob)))
        return index

    def at(self, name):
        index = self.step(name)
        return {"step": self.read["step"][index], "nav": self.read["nav"].get(index, {}),
                "camera": self.read["camera"].get(index, {})}

    def test_the_window_run_is_green(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the window run did not end green, so no reading below is a reading:\n%s"
                         % fold(self.blob))

    def test_the_row_attaches_the_view_and_the_tick_reads_the_cell(self):
        attach = self.at("attach")
        problems = attach_problems(attach, self.at("beat_viewport-away"), self.at("beat_viewport-attached"), self.key)
        problems = menu_problems(self.read["menu"], self.read["menu_after"]) + problems
        print("[T394-attach] attached framing %r drawn=%s source=%s upload=%s"
              % (framing(attach["camera"]), attach["camera"].get("drawn"),
                 attach["nav"].get("source"), self.at("beat_viewport-attached")["nav"].get("upload")))
        print("[T394-attach] menu checked before=%r after=%r"
              % (self.read["menu"].get(MENU_ROW, {}).get("checked"),
                 self.read["menu_after"].get(MENU_ROW, {}).get("checked")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_three_gestures_write_one_number_each_and_return_lands_it(self):
        problems = []
        problems.extend(one_number_problems(framing(self.at("gizmo-attached")["camera"]),
                                            framing(self.at("orbit-move")["camera"]), "angle"))
        problems.extend(one_number_problems(framing(self.at("outward-move")["camera"]),
                                            framing(self.at("pan-move")["camera"]), "look_at"))
        problems.extend(one_number_problems(framing(self.at("pan-move")["camera"]),
                                            framing(self.at("wheel")["camera"]), "distance"))
        problems.extend(undo_problems([("the orbit drag", self.at("beat_viewport-orbit")["nav"]),
                                       ("the pan drag", self.at("pan-release")["nav"]),
                                       ("the wheel", self.at("beat_viewport-gestures")["nav"])],
                                      self.at("beat_viewport-return")["nav"], self.at("beat_viewport-attached")["nav"]))
        candidate = framing(self.at("wheel")["camera"])
        landed = framing(self.at("beat_viewport-return")["camera"])
        if not framing_equal(candidate, landed):
            problems.append("the Return did not land the candidate framing: %r vs %r" % (candidate, landed))
        print("[T394-gestures] orbit %r -> pan %r -> wheel %r; landed %r"
              % (framing(self.at("orbit-move")["camera"]), framing(self.at("pan-move")["camera"]),
                 candidate, landed))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_no_number_is_clamped_at_the_values_the_free_view_used_to_stop_at(self):
        problems = clamp_problems(framing(self.at("gizmo-attached")["camera"]),
                                  framing(self.at("outward-move")["camera"]),
                                  framing(self.at("pan-move")["camera"]),
                                  framing(self.at("wheel")["camera"]))
        print("[T394-clamp] out-of-bounds key %r -> outward orbit %r -> wheel %r"
              % (framing(self.at("gizmo-attached")["camera"]), framing(self.at("outward-move")["camera"]),
                 framing(self.at("wheel")["camera"])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_gizmo_is_neither_drawn_nor_clickable_and_comes_back(self):
        problems = not_clickable_problems(self.at("gizmo-attached")["camera"], self.at("pick-attached")["step"])
        problems += clickable_again_problems(self.at("gizmo-detached")["camera"], self.at("pick-detached")["step"])
        print("[T394-gizmo] drawn attached=%s clicked=%s; drawn detached=%s clicked=%s"
              % (self.at("gizmo-attached")["camera"].get("drawn"),
                 self.at("pick-attached")["step"].get("selected_camera"),
                 self.at("gizmo-detached")["camera"].get("drawn"),
                 self.at("pick-detached")["step"].get("selected_camera")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_picture_does_not_jump_when_the_view_goes_back(self):
        with open(NO_JUMP_BEFORE, "rb") as handle:
            before = handle.read()
        with open(NO_JUMP_AFTER, "rb") as handle:
            after = handle.read()
        problems = no_jump_problems(before, after, self.at("detach"))
        print("[T394-detach] attache+drawn before/after detach: %d/%d bytes, active=%s source=%s"
              % (len(before), len(after), self.at("detach")["nav"].get("active"),
                 self.at("detach")["nav"].get("source")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_window_and_the_script_land_in_the_same_place(self):
        problems = parity_problems(framing(self.at("orbit-move")["camera"]), framing(self.at("parity")["camera"]))
        print("[T394-parity] pointer orbit %r / move_view orbit %r"
              % (framing(self.at("orbit-move")["camera"]), framing(self.at("parity")["camera"])))
        self.assertEqual(problems, [], "\n".join(problems))


class TheCriterionCanGoRedTest(unittest.TestCase):
    """每一条正控的反证：同一份判定函数喂进从外面改坏的读数。"""

    def setUp(self):
        self.key = {"look_at": KEY_LOOK_AT, "angle": KEY_ANGLE, "distance": KEY_DISTANCE, "fov": KEY_FOV,
                    "perspective": KEY_PERSPECTIVE}
        camera = {"look_at_tuple": KEY_LOOK_AT, "angle_tuple": KEY_ANGLE, "distance_value": KEY_DISTANCE,
                  "fov_value": KEY_FOV, "perspective_value": KEY_PERSPECTIVE, "drawn_bool": True,
                  "selected_bool": False, "pixel_tuple": (100.0, 100.0)}
        self.attached_camera = dict(camera, drawn_bool=False)
        self.detached_camera = dict(camera, drawn_bool=True)
        self.step = {"ok": "1", "status": "ok", "command": "attach_view", "selected_camera": False,
                     "message": ""}
        self.nav = {"attached": "1", "active": "1", "source": "camera(fixture.vmd)", "upload": "aa",
                    "assembly": "aa", "picking": "aa", "scene": "aa", "cameras_matched": "1",
                    "undo_depth": "1", "undo_cursor": "1"}
        self.attach = {"step": self.step, "nav": self.nav, "camera": self.attached_camera}
        self.beat_before = {"nav": dict(self.nav, upload="bb", attached="0")}
        self.beat_after = {"nav": dict(self.nav)}

    def test_a_clamped_framing_is_red(self):
        clamped = dict(self.attached_camera, angle_tuple=(PITCH_LIMIT, 0.0, 0.0))
        problems = attach_problems({"step": self.step, "nav": self.nav, "camera": clamped},
                                   self.beat_before, self.beat_after, self.key)
        self.assertNotEqual(problems, [], "a framing clamped to 1.5 was accepted as the track's own")
        clamped = dict(self.attached_camera, distance_value=-DISTANCE_LIMIT)
        problems = attach_problems({"step": self.step, "nav": self.nav, "camera": clamped},
                                   self.beat_before, self.beat_after, self.key)
        self.assertNotEqual(problems, [], "a framing clamped to 400 was accepted as the track's own")

    def test_a_widget_holding_the_old_batch_is_red(self):
        problems = attach_problems(self.attach, self.beat_before,
                                   {"nav": dict(self.nav, upload="cc")}, self.key)
        self.assertNotEqual(problems, [], "a batch that is not the assembled one was accepted")

    def test_a_tick_that_does_not_read_the_cell_is_red(self):
        rows = {MENU_ROW: {"checkable": True, "checked": False}}
        self.assertNotEqual(menu_problems(rows, {MENU_ROW: {"checkable": True, "checked": False}}), [],
                            "a row that never ticks was accepted as reading the cell")
        self.assertNotEqual(menu_problems({MENU_ROW: {"checkable": True, "checked": True}},
                                          {MENU_ROW: {"checkable": True, "checked": True}}), [],
                            "a row that is always ticked was accepted as reading the cell")

    def test_a_gesture_that_moves_two_numbers_is_red(self):
        before = {"look_at": KEY_LOOK_AT, "angle": KEY_ANGLE, "distance": KEY_DISTANCE, "fov": KEY_FOV,
                  "perspective": KEY_PERSPECTIVE}
        same_after = dict(before)
        self.assertNotEqual(one_number_problems(before, same_after, "angle"), [],
                            "a drag that wrote nothing was accepted as writing the angle")
        both = dict(before, angle=(1.7, 0.0, 0.0), distance=-864.0)
        self.assertNotEqual(one_number_problems(before, both, "angle"), [],
                            "a drag that also rewrote the distance was accepted as writing one number")

    def test_a_framing_at_those_old_values_is_red(self):
        key = dict(self.key)
        orbit = {"look_at": KEY_LOOK_AT, "angle": (PITCH_LIMIT, 0.0, 0.0), "distance": KEY_DISTANCE,
                 "fov": KEY_FOV, "perspective": KEY_PERSPECTIVE}
        pan = dict(orbit, look_at=(-17.0, 10.0, -5.0))
        zoom = dict(pan, distance=-DISTANCE_LIMIT)
        self.assertNotEqual(clamp_problems(key, orbit, pan, zoom), [],
                            "a framing sitting on the old boundary values was accepted as an unclamped one")

    def test_a_gesture_that_moves_the_undo_stack_is_red(self):
        start = {"undo_depth": "1", "undo_cursor": "1"}
        moved = {"undo_depth": "2", "undo_cursor": "2"}
        self.assertNotEqual(undo_problems([("the orbit drag", moved)], moved, start), [],
                            "a gesture that moved the undo stack was accepted")
        self.assertNotEqual(undo_problems([("the orbit drag", start)], start, start), [],
                            "a Return that wrote nothing was accepted as one undo entry")

    def test_a_click_that_selects_the_camera_inside_it_is_red(self):
        self.assertNotEqual(not_clickable_problems(self.attached_camera, {"selected_camera": True}), [],
                            "the gaze dot was accepted as clickable while the viewport was inside the camera")
        self.assertNotEqual(clickable_again_problems(self.detached_camera, {"selected_camera": False}), [],
                            "the gaze dot was accepted as unclickable after the view went back")
        self.assertNotEqual(clickable_again_problems(self.attached_camera, {"selected_camera": True}), [],
                            "a gizmo that is not drawn was accepted as clickable")

    def test_two_different_pictures_are_red(self):
        detach = {"nav": {"attached": "0", "active": "1", "source": "editor-camera"}}
        self.assertNotEqual(no_jump_problems(b"a frame", b"another frame", detach), [],
                            "two different pictures were accepted as one framing")
        self.assertNotEqual(no_jump_problems(b"one frame", b"one frame",
                                             {"nav": {"attached": "1", "active": "0",
                                                      "source": "editor-camera"}}), [],
                            "a view that did not go back to the editor camera was accepted")

    def test_the_script_and_the_window_parting_ways_is_red(self):
        mouse = {"look_at": KEY_LOOK_AT, "angle": (2.0, 1.2, 0.0), "distance": KEY_DISTANCE,
                 "fov": KEY_FOV, "perspective": KEY_PERSPECTIVE}
        script = dict(mouse, angle=(2.0, 1.1, 0.0))
        self.assertNotEqual(parity_problems(mouse, script), [],
                            "a pointer drag and a move_view call that landed elsewhere were accepted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
