#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一层由 gpu 渲染器画（视锥是世界里的线段，带深度），一张图的字节只能从真窗口进程里读回，
#   相机图形与拾取的读数也只在那扇窗口上存在；一次窗口进程跑完全部臂，预算在 tests/window_ledger.py 里。
"""叠加层那个开关同时管两层：选中模型的骨标记与场景相机的图形（视锥 + 注视点圆点）。

一次窗口进程走完整串：打开模型与一份镜头轨、把编辑器相机转开（视口那一台不是场景相机自己），然后把开关
关掉、打开、再附着视角，每一步都读产品自己的两格读数（render_display 那句里的 overlay=on|off、camera_gizmo
的 drawn、state 的 view_attached / selected_camera），并用 render_frame 走 gpu 渲染器写出每一臂的画面。

一、关：这句话说 overlay=off、读数说图形不画、图上骨标记的四族颜色一格也没有、注视点那一处没有那团颜料，
    而且在那一点上拾取不选中场景相机（没画出来的东西不许点得中）。
二、开、视口自由：两层的像素同时都在——骨标记的实心、注视点那一团、以及离圆点很远的视锥线。
三、开、视口附着：相机图形没了而骨标记还在，于是"显示开关"与"你看的是不是它自己"是两条互不替代的事实。
四、一个字节都不动的同一拍画同一张图（答案里那个 sha256 相等），而开关一开一关的两张图不同。

期望值来自规范与资产：圆点半径是那一处尺寸声明（与标记同一个外半径，离屏读出 dpr = 1），骨标记的颜色是
那四族声明，视锥的线是它自己那八条。判不了：视锥被模型挡住多少（深度测试是一条画法，这里只判"线画出来了"）、
视锥的张角与长度（那是 test_388 的图形），以及圆点半径与拾取半径的边缘（也是 test_388 的）。
"""
import json
import math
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

import bone_overlay_pixels as overlay  # noqa: E402
import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t398-overlay-switch")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")

MARK = "[T398] "
#: 规格里那个圆点的半径（与骨标记同一处声明：外半径 7.5，直径 15）。
RADIUS = overlay.OUTER_RADIUS
#: 视锥那几根线离圆心至少这么远：圆点自己的像素不会把它算进去。
FAR = 3.0 * RADIUS
#: 视锥是几条长线，不是一两个像素：远离圆心的同色像素至少这么多。
FRUSTUM_PIXELS = 100
#: 这一层的骨标记在这个样机上几百个像素：少于这个数就是"什么都没画"。
MIN_MARKER_PIXELS = 200
#: 圆点直径的容差（像素）：两端各一格。
DIAMETER_SLACK = 3

PICTURE = {"off": os.path.join(TMP, "off.png"), "off-again": os.path.join(TMP, "off-again.png"),
           "free": os.path.join(TMP, "free.png"), "attached": os.path.join(TMP, "attached.png"),
           "off-last": os.path.join(TMP, "off-last.png")}

#: render_display 那句里的第四个开关：这一条读数就是"开关此刻是哪一档"。
SWITCH = re.compile(r"\boverlay=(on|off)\b")
#: render_frame 那句里的图：同一批输入要画出同一串字节。
PICTURE_DIGEST = re.compile(r"\bsha256=(?P<sha>[0-9a-f]{64})\b")

SCRIPT = r'''
import json
import mmdm

MODEL = @MODEL@
CAMERA = @CAMERA@
PICTURE = json.loads(@PICTURE@)
MARK = @MARK@


def named(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"__refused__": str(exc)}
    return answer if isinstance(answer, dict) else {"__refused__": "the answer carried no dict"}


def data(the_operator, **params):
    answer = named(the_operator, **params)
    block = answer.get("data")
    return block if isinstance(block, dict) else {"__refused__": answer.get("__refused__") or answer.get("log")}


def said(the_operator, **params):
    answer = named(the_operator, **params)
    if answer.get("__refused__"):
        return [answer["__refused__"]]
    return answer.get("log") or []


def state():
    cells = data("state")
    return {"selected_camera": cells.get("selected_camera"), "view_attached": cells.get("view_attached"),
            "frame": cells.get("frame"), "refused": cells.get("__refused__")}


def gizmo():
    cells = data("camera_gizmo")
    return {"drawn": cells.get("drawn"), "selected": cells.get("selected"),
            "pixel_x": cells.get("pixel_x"), "pixel_y": cells.get("pixel_y"),
            "radius": cells.get("radius"), "camera": cells.get("camera"), "refused": cells.get("__refused__")}


def shot(name):
    return said("render_frame", output=PICTURE[name], device="gpu")


def pick_at(the_gizmo):
    return named("pick", x=the_gizmo.get("pixel_x"), y=the_gizmo.get("pixel_y"))


fact = {}
named("add_model", path=MODEL)
named("open_camera", path=CAMERA)
named("set_frame", frame=0)
fact["orbit"] = said("move_view", gesture="orbit", dx="300", dy="0")

fact["off_switch"] = said("render_display", overlay="off", gizmo="off", grid="off", axes="off")
fact["off_gizmo"] = gizmo()
fact["off_state"] = state()
fact["off_first"] = shot("off")
fact["off_again"] = shot("off-again")
pick_at(fact["off_gizmo"])
fact["off_pick"] = state()
named("select_row", row="model:0")

fact["on_switch"] = said("render_display", overlay="on")
fact["free_gizmo"] = gizmo()
fact["free_state"] = state()
fact["free"] = shot("free")
pick_at(fact["free_gizmo"])
fact["free_pick"] = state()
named("select_row", row="model:0")

fact["attach_answer"] = said("attach_view", attached="on")
fact["attached_gizmo"] = gizmo()
fact["attached_state"] = state()
fact["attached"] = shot("attached")
pick_at(fact["attached_gizmo"])
fact["attached_pick"] = state()

fact["detach_answer"] = said("attach_view", attached="off")
fact["away_switch"] = said("render_display", overlay="off")
fact["away_state"] = state()
fact["off_last"] = shot("off-last")
print(MARK + json.dumps(fact))
'''


def script_text():
    return (SCRIPT
            .replace("@MODEL@", repr(MODEL))
            .replace("@CAMERA@", repr(CAMERA))
            .replace("@PICTURE@", repr(json.dumps(PICTURE)))
            .replace("@MARK@", repr(MARK)))


def window_environment():
    for extra in (HERE, os.path.join(ROOT, "tools")):
        if extra not in sys.path:
            sys.path.insert(0, extra)
    from test_13_gui_shell import gui_environment
    from control_port_support import window_environment as the_window_environment
    gui = gui_environment()
    env = the_window_environment()
    env["PATH"] = gui.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "windows"
    env["MMDM_DATA_DIR"] = TMP
    for variable in ("MMDM_RHI_BACKEND", "QT_WIDGETS_RHI_BACKEND", "QT_WIDGETS_RHI",
                     "QSG_RHI_PREFER_SOFTWARE_RENDERER", "QT_D3D_ADAPTER_INDEX", "MMDM_OVERLAY_SKIP_CROSSES"):
        env.pop(variable, None)
    return gui, env


def run_the_window():
    gui, env = window_environment()
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    for path in PICTURE.values():
        if os.path.isfile(path):
            os.remove(path)
    script = os.path.join(TMP, "the-overlay-switch.py")
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(script_text())
    return subprocess.run([gui.exe, "python", "--script", script], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def facts_of(blob):
    for line in (blob or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    return None


# --- 判词 ------------------------------------------------------------------------------------------

def the_number(value, what):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    raise AssertionError("%s is not a number: %r" % (what, value))


def switch_of(lines):
    """render_display / window 那句话里的第四个开关："on" / "off"，那句话没报这一格时是 None。"""
    for line in lines or []:
        found = SWITCH.search(line or "")
        if found is not None:
            return found.group(1)
    return None


def digest_of(lines):
    for line in lines or []:
        found = PICTURE_DIGEST.search(line or "")
        if found is not None:
            return found.group("sha")
    return None


def marker_pixels(image):
    """这一层那四族颜色在这张图上各有多少像素。"""
    return dict((name, len(overlay.mask(image, (colour,))))
                for name, colour in (("plain", overlay.PLAIN), ("selected", overlay.SELECTED),
                                     ("stroke", overlay.SELECTED_LINE), ("ik", overlay.IK)))


def paint_at(image, point):
    x, y = int(math.floor(point[0])), int(math.floor(point[1]))
    return overlay.colour(image, x, y)


def far_paint(image, centre, paint):
    """离圆心 FAR 像素以外的同色像素：视锥那几根线。"""
    width, height, channels, data = image
    found = 0
    for y in range(height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            if (data[at], data[at + 1], data[at + 2]) != paint:
                continue
            if math.hypot(x + 0.5 - centre[0], y + 0.5 - centre[1]) > FAR:
                found += 1
    return found


def dot_problems(image, centre, paint, what):
    """注视点那一团：圆心就是读数说的那个像素、直径就是那一处声明。空 = 都对。"""
    problems = []
    x, y = int(math.floor(centre[0])), int(math.floor(centre[1]))
    if x < 0 or y < 0 or x >= image[0] or y >= image[1]:
        return ["%s: the gaze dot's pixel (%.2f, %.2f) is outside the %dx%d picture"
                % (what, centre[0], centre[1], image[0], image[1])]
    if overlay.colour(image, x, y) != paint:
        problems.append("%s: the pixel the reading puts the gaze dot on (%r) paints %r, not the gizmo's own colour"
                        " %r" % (what, (x, y), overlay.colour(image, x, y), paint))
        return problems
    reach_x = 0
    for step in range(0, 21):
        if x + step < image[0] and overlay.colour(image, x + step, y) != paint:
            break
        reach_x = step
    left = 0
    for step in range(0, 21):
        if x - step >= 0 and overlay.colour(image, x - step, y) != paint:
            break
        left = step
    reach_y = 0
    for step in range(0, 21):
        if y + step < image[1] and overlay.colour(image, x, y + step) != paint:
            break
        reach_y = step
    for name, measured in (("row", reach_x + left - 1), ("column", 2 * reach_y - 1)):
        if abs(measured - 2 * RADIUS) > DIAMETER_SLACK:
            problems.append("%s: the gaze dot is %d px across along the %s and the declaration says %.1f"
                            % (what, measured, name, 2 * RADIUS))
    return problems


def centre_of(reading, what):
    for name in ("pixel_x", "pixel_y"):
        if reading.get(name) is None:
            raise AssertionError("%s: the camera_gizmo reading carries no %s: %r" % (what, name, reading))
    return (the_number(reading.get("pixel_x"), "pixel_x"), the_number(reading.get("pixel_y"), "pixel_y"))


def off_problems(fact, images):
    """开关关着：两层都不画，注视点也不许点得中（开头那一臂与走完一圈又关回去的那一臂各一张图）。"""
    problems = []
    if switch_of(fact["off_switch"]) != "off" or switch_of(fact["away_switch"]) != "off":
        problems.append("the switch's own line does not say the overlay is off: %r / %r"
                        % (fact["off_switch"], fact["away_switch"]))
    if fact["off_gizmo"].get("drawn") is not False:
        problems.append("the viewport says it draws the camera gizmo while the overlay switch is off: %r"
                        % (fact["off_gizmo"],))
    paint = paint_at(images["free"], centre_of(fact["free_gizmo"], "the free view"))
    for name in ("off", "off-last"):
        image = images[name]
        markers = marker_pixels(image)
        if sum(markers.values()):
            problems.append("the %s picture holds bone marker pixels %r with the overlay switched off"
                            % (name, markers))
        gizmo_pixels = len(overlay.mask(image, (paint,)))
        if gizmo_pixels:
            problems.append("the %s picture holds %d pixel(s) of the camera gizmo's own colour %r with the"
                            " overlay switched off" % (name, gizmo_pixels, paint))
    if fact["off_pick"].get("selected_camera") is not False:
        problems.append("a pick on the gaze dot's pixel (%r) selected the scene camera while the overlay is off"
                        " (state %r)" % (centre_of(fact["off_gizmo"], "the off view"), fact["off_pick"]))
    return problems


def free_problems(fact, images):
    """开关开着、视口自由：两层同时都在。空 = 都对。"""
    problems = []
    if switch_of(fact["on_switch"]) != "on":
        problems.append("the switch's own line does not say the overlay is on: %r" % (fact["on_switch"],))
    if fact["free_state"].get("view_attached") is not False:
        problems.append("this arm is not looking through a free view: state says view_attached=%r"
                        % (fact["free_state"].get("view_attached"),))
    if fact["free_gizmo"].get("drawn") is not True:
        problems.append("the viewport says it does not draw the camera gizmo while the overlay is on and the"
                        " viewport is free: %r" % (fact["free_gizmo"],))
    image = images["free"]
    markers = marker_pixels(image)
    if sum(markers.values()) < MIN_MARKER_PIXELS:
        problems.append("the picture holds %d bone marker pixel(s) with the overlay on (%r): the layer's markers"
                        " are not there" % (sum(markers.values()), markers))
    centre = centre_of(fact["free_gizmo"], "the free view")
    paint = paint_at(image, centre)
    problems += dot_problems(image, centre, paint, "the free view")
    far = far_paint(image, centre, paint)
    if far < FRUSTUM_PIXELS:
        problems.append("the picture holds %d pixel(s) of the gizmo's colour farther than %.1f px from the dot:"
                        " the frustum is not drawn" % (far, FAR))
    if fact["free_pick"].get("selected_camera") is not True:
        problems.append("a pick on the gaze dot's pixel (%r) did not select the scene camera while the overlay"
                        " is on and the viewport is free (state %r)" % (centre, fact["free_pick"]))
    return problems


def attached_problems(fact, images):
    """开关仍开着、视口附着：相机图形没了，骨标记还在——两条事实各说各的。空 = 都对。"""
    problems = []
    if switch_of(fact["on_switch"]) != "on" or switch_of(fact["away_switch"]) != "off":
        problems.append("the switch's own line does not say on before the attach and off after it: %r / %r"
                        % (fact["on_switch"], fact["away_switch"]))
    if fact["attached_state"].get("view_attached") is not True:
        problems.append("the view did not attach: state says view_attached=%r"
                        % (fact["attached_state"].get("view_attached"),))
    if fact["attached_gizmo"].get("drawn") is not False:
        problems.append("the viewport says it draws the camera gizmo while it looks through that camera: %r"
                        % (fact["attached_gizmo"],))
    image = images["attached"]
    markers = marker_pixels(image)
    if sum(markers.values()) < MIN_MARKER_PIXELS:
        problems.append("the picture holds %d bone marker pixel(s) while the view is attached (%r): attaching"
                        " must not take the markers out" % (sum(markers.values()), markers))
    paint = paint_at(images["free"], centre_of(fact["free_gizmo"], "the free view"))
    gizmo_pixels = len(overlay.mask(image, (paint,)))
    if gizmo_pixels:
        problems.append("the picture holds %d pixel(s) of the camera gizmo's own colour %r while the viewport"
                        " looks through that camera" % (gizmo_pixels, paint))
    if fact["attached_pick"].get("selected_camera") is not False:
        problems.append("a pick on the gaze dot's pixel (%r) selected the scene camera while the viewport is"
                        " inside it (state %r)" % (centre_of(fact["attached_gizmo"], "the attached view"),
                                                   fact["attached_pick"]))
    return problems


def bytes_problems(fact, images):
    """同一批输入画同一串字节；开关一开一关是两张不同的图。空 = 都对。"""
    problems = []
    first = digest_of(fact["off_first"])
    again = digest_of(fact["off_again"])
    free = digest_of(fact["free"])
    for name, digest in (("the first off picture", first), ("the second off picture", again),
                         ("the free picture", free)):
        if digest is None:
            problems.append("%s's answer carries no sha256, so 'the same inputs draw the same bytes' has nothing"
                            " to compare" % name)
    if problems:
        return problems
    if first != again:
        problems.append("two pictures of one unchanged beat are not the same bytes (%s and %s)" % (first, again))
    if first == free:
        problems.append("the switch drew the same bytes (%s) with the overlay off and with it on: the picture does"
                        " not carry the switch" % (first,))
    if (images["off"][0], images["off"][1]) != (images["free"][0], images["free"][1]):
        problems.append("the arms did not render the same size: %r / %r"
                        % ((images["off"][0], images["off"][1]), (images["free"][0], images["free"][1])))
    return problems


class TheOverlaySwitchOwnsBothLayersTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_the_window()
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.facts = facts_of(cls.proc.stdout or "")
        if cls.facts is None:
            raise AssertionError("the window run printed no fact line (rc=%r):\n%s"
                                 % (cls.proc.returncode, cls.blob[-4000:]))
        cls.images = {}
        for name, path in PICTURE.items():
            if os.path.isfile(path):
                cls.images[name] = overlay.read_png(path)

    def green(self):
        self.assertEqual(self.proc.returncode, 0,
                         "the window run has to be green before its readings are read:\n%s"
                         % self.blob[-4000:])
        for name, path in PICTURE.items():
            self.assertIn(name, self.images, "this run wrote no readable %r picture (%s):\n%s"
                          % (name, path, self.blob[-3000:]))
        return self.facts, self.images

    def test_A_the_switch_says_which_way_it_stands(self):
        fact, _images = self.green()
        print("[t398] the switch's own lines: off=%r on=%r after the journey=%r; the three gizmo readings: %r"
              % (switch_of(fact["off_switch"]), switch_of(fact["on_switch"]), switch_of(fact["away_switch"]),
                 [fact[name].get("drawn") for name in ("off_gizmo", "free_gizmo", "attached_gizmo")]))
        self.assertEqual(switch_of(fact["off_switch"]), "off",
                         "the switch starts off, and its own line has to say so: %r" % (fact["off_switch"],))
        self.assertEqual(switch_of(fact["on_switch"]), "on",
                         "naming the overlay has to turn it on, and its own line has to say so: %r"
                         % (fact["on_switch"],))

    def test_B_overlay_off_draws_neither_layer_and_the_dot_is_not_pickable(self):
        fact, images = self.green()
        problems = off_problems(fact, images)
        print("[t398] off: markers %r, gizmo pixels %d, pick %r"
              % (marker_pixels(images["off"]),
                 len(overlay.mask(images["off"], (paint_at(images["free"],
                                                           centre_of(fact["free_gizmo"], "free")),))),
                 fact["off_pick"].get("selected_camera")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_C_overlay_on_with_a_free_view_draws_both_layers_at_once(self):
        fact, images = self.green()
        problems = free_problems(fact, images)
        print("[t398] free: markers %r, gaze dot at %r paints %r, the pick selected the camera: %r"
              % (marker_pixels(images["free"]), centre_of(fact["free_gizmo"], "free"),
                 paint_at(images["free"], centre_of(fact["free_gizmo"], "free")),
                 fact["free_pick"].get("selected_camera")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_D_the_attached_view_takes_only_the_gizmo_out(self):
        fact, images = self.green()
        problems = attached_problems(fact, images)
        print("[t398] attached: switch %r, view_attached %r, drawn %r, markers %r"
              % (switch_of(fact["on_switch"]), fact["attached_state"].get("view_attached"),
                 fact["attached_gizmo"].get("drawn"), marker_pixels(images["attached"])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_E_an_unchanged_beat_draws_the_same_bytes_and_the_switch_draws_a_different_one(self):
        fact, images = self.green()
        problems = bytes_problems(fact, images)
        print("[t398] the three digests: %r" % ([digest_of(fact[name]) for name in
                                               ("off_first", "off_again", "free")],))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_F_the_judgements_turn_red_on_forged_readings(self):
        fact, images = self.green()
        swapped = dict(images, off=images["free"])
        self.assertEqual(off_problems(fact, images), [], "the control arm is already red")
        self.assertNotEqual(off_problems(fact, swapped), [],
                            "a picture that holds both layers was accepted as the one the switch drew with the"
                            " overlay off")
        picked = dict(fact, off_pick={"selected_camera": True})
        self.assertNotEqual(off_problems(picked, images), [],
                            "a pick that selected the scene camera was accepted while the overlay is off")
        drawn = dict(fact, attached_gizmo=dict(fact["attached_gizmo"], drawn=True))
        self.assertNotEqual(attached_problems(drawn, images), [],
                            "a gizmo the viewport says it draws while looking through that camera was accepted")
        other = dict(fact, off_again=["[OK] render_frame: sha256=" + "0" * 64])
        self.assertNotEqual(bytes_problems(other, images), [],
                            "two different digests were accepted as the same picture")
        print("[t398] four forged readings each went red on the same judgements")


if __name__ == "__main__":
    unittest.main(verbosity=2)
