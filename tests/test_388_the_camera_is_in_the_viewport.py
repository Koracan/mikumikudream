#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 相机图形的像素只能在真窗口里画（gpu 渲染器画它，离屏那一帧从窗口进程里读回），
#   所以本模块起一次窗口进程，一次脚本跑完所有臂；预算在 tests/window_ledger.py 里。
"""相机图形在视口里存在：视锥、注视点圆点、两档颜色，以及"画多大就是点多大"。

一次窗口进程（一次脚本）走完整串：打开模型与一份镜头轨、把编辑器相机转开（不然视口正看着那台相机时，
它自己的视锥正好落在画面边上——任何相机看自己的视锥都只有边框），然后

一、读相机图形那一条读数（camera_gizmo）：这一帧画不画、选中没有、注视点落在哪个像素、圆点画多大；
二、拍两张图（未选中 / 选中），量那个圆点的颜色与直径，并量离它很远的那些同色像素——那就是视锥的线；
三、用拾取量同一个尺寸：圆心命中相机，半径外一格不命中，沿 +x 一格一格走出去，命中最后停在哪；
四、属性面板那五格（尖注点、角度、距离、视场角、透视）在选中相机时读的是这一帧的取景，换一帧就跟着换；
   相机那一页只在相机是选择时摆在面板上（没选中时它不在，也不留那句解释它的提示）。

期望值来自资产与规范：镜头轨的两个键由 tests/fixture_bytes.py 从 camera-only.vmd 的字节里读出（注视点、
弧度、负距离、视场角、透视），面板给人看的那一套是度与正距离（ADR 0044 说换算住在窗口）；圆点半径是
规格里标记那一处声明（外半径 7.5 逻辑像素），离屏读出是 dpr = 1，所以逻辑像素就是设备像素。

判不了的：视锥被模型挡住多少（深度测试是一条画法，这里只判"线画出来了"）。
"""
import json
import math
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import bone_overlay_pixels as overlay  # noqa: E402
import fixture_bytes as fb  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t388-camera-gizmo")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")

MARK = "[T388] "
#: 规格里那个圆点的半径（与标记同一处声明：外半径 7.5，直径 15）。
RADIUS = overlay.OUTER_RADIUS
#: 沿 +x 一格一格点出去的那些偏移：半径里应当命中，半径外应当落空。
SCAN = tuple(range(0, int(RADIUS) + 6))
#: 视锥那几根线离圆心至少这么远：圆点自己的像素不会把它算进去。
FAR = 3.0 * RADIUS
#: 视锥是几只长线：远离圆心的同色像素至少这么多。
FRUSTUM_PIXELS = 100
#: 一个圆点的直径容差（像素）：两端各一格。
DIAMETER_SLACK = 3
#: 读数里的像素与图上量出来的圆心允许差一格。
PLACED = 1.0

PICTURE = {"plain": os.path.join(TMP, "gizmo-plain.png"),
           "selected": os.path.join(TMP, "gizmo-selected.png")}

SCRIPT = r'''
import json
import mmdm

MODEL = @MODEL@
CAMERA = @CAMERA@
PICTURE = json.loads(@PICTURE@)
SCAN = json.loads(@SCAN@)
MARK = @MARK@


def named(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"__refused__": str(exc)}
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def state():
    cells = named("state")
    return {"selected_camera": cells.get("selected_camera"), "selected_bone": cells.get("selected_bone"),
            "selected_bone_name": cells.get("selected_bone_name"), "selected_bones": cells.get("selected_bones"),
            "frame": cells.get("frame")}


def gizmo():
    return named("camera_gizmo")


def camera_page():
    cells = named("widgets") or {}
    properties = cells.get("properties") or {}
    camera = properties.get("camera") or {}
    visible = properties.get("visible") or {}
    values = {}
    for entry in camera.get("values") or []:
        values[entry.get("component")] = entry.get("value")
    return {"has_camera": camera.get("has_camera"), "perspective": camera.get("perspective"),
            "line": camera.get("line"), "values": values,
            "visible_camera": visible.get("camera"), "visible_bone": visible.get("bone"),
            "visible_morph": visible.get("morph")}


def render(name):
    return named("render_frame", output=PICTURE[name], device="gpu")


fact = {}
named("add_model", path=MODEL)
named("open_camera", path=CAMERA)
named("set_frame", frame=0)
named("render_display", overlay="on", grid="off", axes="off", gizmo="off")
fact["orbit"] = named("move_view", gesture="orbit", dx="300", dy="0") or {}
fact["gizmo_plain"] = gizmo()
fact["page_plain"] = camera_page()
fact["plain"] = render("plain")
fact["state_plain"] = state()

fs = named("select_row", row="camera:0")
fact["select_row"] = {"ok": "__refused__" not in fs, "refused": fs.get("__refused__")}
fact["state_camera"] = state()
fact["gizmo_selected"] = gizmo()
fact["page_selected"] = camera_page()
fact["selected"] = render("selected")

named("select_row", row="model:0")
fact["state_clear"] = state()
centre = fact["gizmo_plain"]
px = float(centre.get("pixel_x"))
py = float(centre.get("pixel_y"))
radius = float(centre.get("radius") or 0.0)
fact["pick_on"] = named("pick", x=px, y=py)
fact["state_pick_on"] = state()
fact["pick_off"] = named("pick", x=px + radius + 4.0, y=py)
fact["state_pick_off"] = state()
scan = []
for offset in SCAN:
    named("select_row", row="model:0")
    named("pick", x=px + float(offset), y=py)
    scan.append([offset, state().get("selected_camera")])
fact["scan"] = scan

named("select_row", row="camera:0")
named("set_frame", frame=15)
fact["page_frame15"] = camera_page()
fact["gizmo_frame15"] = gizmo()
print(MARK + json.dumps(fact))
'''


def script_text():
    return (SCRIPT
            .replace("@MODEL@", repr(MODEL))
            .replace("@CAMERA@", repr(CAMERA))
            .replace("@PICTURE@", repr(json.dumps(PICTURE)))
            .replace("@SCAN@", repr(json.dumps(list(SCAN))))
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
    script = os.path.join(TMP, "the-camera-gizmo.py")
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


def dot_problems(image, centre, what):
    """圆点有一块实心的颜料、直径就是那一处声明、圆心落在读数说的那个像素上。空 = 都对。"""
    problems = []
    x, y = int(math.floor(centre[0])), int(math.floor(centre[1]))
    if x < 0 or y < 0 or x >= image[0] or y >= image[1]:
        return ["%s: the gaze dot's pixel (%.2f, %.2f) is outside the %dx%d picture"
                % (what, centre[0], centre[1], image[0], image[1])], None, (x, y)
    paint = overlay.colour(image, x, y)
    row = overlay.profile(image, (x - 20, y), (1, 0), 41)
    column = overlay.profile(image, (x, y - 20), (0, 1), 41)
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
    diameter_x = reach_x + left - 1
    diameter_y = 2 * reach_y - 1
    print("[t388] %s: dot colour %r diameter row %d column %d (declaration %d)"
          % (what, paint, diameter_x, diameter_y, int(round(2 * RADIUS))))
    for name, measured in (("row", diameter_x), ("column", diameter_y)):
        if abs(measured - 2 * RADIUS) > DIAMETER_SLACK:
            problems.append("%s: the gaze dot is %d px across along the %s and the declaration says %.1f"
                            % (what, measured, name, 2 * RADIUS))
    painted = overlay.painted(image, (centre[0], centre[1]), reach=RADIUS + 2.0, colours=(paint,))
    if painted < 80:
        problems.append("%s: only %d pixels of that one colour sit around the gaze dot (a disc of radius %.1f is"
                        " a few hundred)" % (what, painted, RADIUS))
    return problems, paint, (x, y)


def judged(image, centre, what):
    problems, paint, at = dot_problems(image, centre, what)
    return {"problems": problems, "paint": paint, "at": at}


def the_two_rungs_are_visible(plain, selected, centre):
    """两档颜色：同一个圆点上两张图的颜色必须不一样，而且两张都真是一块颜料。空 = 都成立。"""
    problems = []
    one = overlay.colour(plain, centre[0], centre[1])
    other = overlay.colour(selected, centre[0], centre[1])
    print("[t388] the two rungs at the dot: %r / %r" % (one, other))
    if one == other:
        problems.append("the gaze dot has the same colour %r with the camera selected and with nothing selected:"
                        " the selection is not visible" % (one,))
    return problems


def far_paint(image, centre, paint):
    """离圆心 FAR 像素以外的同色像素：视锥那几根线。"""
    width, height, channels, data = image
    wanted = paint
    found = 0
    for y in range(height):
        row = y * width * channels
        for x in range(width):
            at = row + x * channels
            if (data[at], data[at + 1], data[at + 2]) != wanted:
                continue
            if math.hypot(x + 0.5 - centre[0], y + 0.5 - centre[1]) > FAR:
                found += 1
    return found


def panel_problems(page, wanted, what):
    """面板那一页：选中相机时它显示的就是这一帧的取景（度与正距离）。空 = 都对。"""
    problems = []
    if not isinstance(page, dict):
        return ["%s: the properties reading is not there at all: %r" % (what, page)]
    if page.get("has_camera") is not True:
        problems.append("%s: the panel says it holds no camera numbers (has_camera=%r) while the camera is the"
                        " selection" % (what, page.get("has_camera")))
    if page.get("visible_camera") is not True:
        problems.append("%s: the camera page is not on the panel (visible_camera=%r) while the camera is the"
                        " selection - the page is the one whose subject is the scene camera"
                        % (what, page.get("visible_camera")))
    values = page.get("values") or {}
    for component, expected in sorted(wanted.items()):
        if component not in values:
            problems.append("%s: the panel's camera page holds no cell named %r (it holds %r)"
                            % (what, component, sorted(values)))
            continue
        got = the_number(values[component], "%s %s" % (what, component))
        if abs(got - expected) > 1.0e-3:
            problems.append("%s: the panel shows %s = %r and this frame's framing says %r"
                            % (what, component, got, expected))
    return problems


def nothing_selected_page_problems(page):
    """什么都没选中时面板上不许有页：骨 / 形态 / 相机三页都不在，相机那页那句提示也不留。空 = 都对。"""
    if not isinstance(page, dict):
        return ["the properties reading is not there at all: %r" % (page,)]
    problems = []
    for name in ("visible_bone", "visible_morph", "visible_camera"):
        if page.get(name) is not False:
            problems.append("nothing is selected and the %s page reports %r: a page whose subject is not the"
                            " selection is not on the panel" % (name[len("visible_"):], page.get(name)))
    if page.get("line"):
        problems.append("nothing is selected, the camera page is not on the panel, and it still carries the"
                        " sentence %r" % (page.get("line"),))
    return problems


def display_of(record):
    """一条镜头键按面板的读法：角度换成度、距离换成正的（ADR 0044）。"""
    angle = record["angle"]
    return {
        "camera_look_at_x": record["look_at"][0], "camera_look_at_y": record["look_at"][1],
        "camera_look_at_z": record["look_at"][2],
        "camera_angle_x": math.degrees(angle[0]), "camera_angle_y": math.degrees(angle[1]),
        "camera_angle_z": math.degrees(angle[2]),
        "camera_distance": -record["distance"],
        "camera_fov": float(record["fov"]),
    }


class TheCameraIsInTheViewportTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.proc = run_the_window()
        cls.blob = (cls.proc.stdout or "") + (cls.proc.stderr or "")
        cls.facts = facts_of(cls.proc.stdout or "")
        if cls.facts is None:
            raise AssertionError("the window run printed no fact line (rc=%r):\n%s" % (cls.proc.returncode,
                                                                                     cls.blob[-4000:]))
        with open(CAMERA, "rb") as handle:
            parsed = fb.vmd(handle.read())
        cls.keys = {record["frame"]: record for record in parsed["camera_records"]}
        cls.images = {}
        cls.green = cls.proc.returncode == 0

    def fact(self, name):
        if not self.green:
            raise AssertionError("the window run did not end green (rc=%r):\n%s" % (self.proc.returncode,
                                                                                   self.blob[-4000:]))
        self.assertIn(name, self.facts, "this run reported no %r cell (it reported %r)"
                      % (name, sorted(self.facts)))
        return self.facts[name]

    def image(self, name):
        if name not in self.images:
            self.images[name] = overlay.read_png(PICTURE[name])
        return self.images[name]

    def centre(self, arm):
        gizmo = self.fact(arm)
        self.assertIn("pixel_x", gizmo, "the camera_gizmo reading carries no pixel: %r" % (gizmo,))
        return (the_number(gizmo["pixel_x"], "pixel_x"), the_number(gizmo["pixel_y"], "pixel_y"))

    def test_A_the_gizmo_reading_says_it_is_drawn_and_where(self):
        plain = self.fact("gizmo_plain")
        selected = self.fact("gizmo_selected")
        print("[t388] gizmo plain: %r" % ({key: plain.get(key) for key in ("drawn", "selected", "pixel_x",
                                                                          "pixel_y", "radius", "frame")},))
        self.assertTrue(plain.get("drawn"),
                        "the viewport says it does not draw the scene camera's gizmo: %r" % (plain,))
        self.assertFalse(plain.get("selected"),
                         "the camera is already the selection before its row was clicked: %r" % (plain,))
        self.assertTrue(selected.get("selected"),
                        "the camera row did not put the camera in the selection: %r" % (selected,))
        self.assertAlmostEqual(the_number(selected.get("radius"), "radius"), RADIUS, places=6,
                              msg="the gaze dot's radius is not the declaration the marker uses (%.1f): %r"
                                  % (RADIUS, selected))
        self.assertEqual((selected.get("pixel_x"), selected.get("pixel_y")),
                         (plain.get("pixel_x"), plain.get("pixel_y")),
                         "the gaze dot moved when the selection changed: %r -> %r" % (plain, selected))
        self.assertTrue(self.fact("orbit"), "the editor camera call answered nothing at all: %r"
                        % (self.fact("orbit"),))

    def test_B_the_dot_is_painted_at_the_reading_and_is_two_visible_rungs(self):
        centre = self.centre("gizmo_selected")
        plain_image = self.image("plain")
        selected_image = self.image("selected")
        self.assertEqual((plain_image[0], plain_image[1]), (selected_image[0], selected_image[1]),
                         "the two pictures are not the same size: %r / %r"
                         % ((plain_image[0], plain_image[1]), (selected_image[0], selected_image[1])))
        problems = []
        judged_plain = judged(plain_image, centre, "nothing selected")
        judged_selected = judged(selected_image, centre, "the camera selected")
        problems += judged_plain["problems"] + judged_selected["problems"]
        problems += the_two_rungs_are_visible(plain_image, selected_image, judged_plain["at"])
        print("[t388] dot on the reading %r, paints %r / %r"
              % (centre, judged_plain["paint"], judged_selected["paint"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_C_the_frustum_is_drawn_too(self):
        centre = self.centre("gizmo_selected")
        selected_image = self.image("selected")
        paint = overlay.colour(selected_image, int(math.floor(centre[0])), int(math.floor(centre[1])))
        far = far_paint(selected_image, centre, paint)
        print("[t388] pixels of the gizmo colour farther than %.1f px from the dot: %d" % (FAR, far))
        self.assertGreaterEqual(far, FRUSTUM_PIXELS,
                                "the picture holds %d pixel(s) of the gizmo colour away from the dot and a"
                                " frustum's four edges and four corners are not that few - the frustum is not"
                                " drawn (the dot is at %r)" % (far, centre))

    def test_D_the_pick_measures_the_same_radius_the_picture_draws(self):
        dots = self.fact("gizmo_plain")
        radius = the_number(dots.get("radius"), "radius")
        problems = []
        if self.fact("state_pick_on").get("selected_camera") is not True:
            problems.append("a pick on the gaze dot's own centre (%r) did not select the camera (state %r)"
                            % (self.centre("gizmo_plain"), self.fact("state_pick_on")))
        if self.fact("state_pick_off").get("selected_camera") is not False:
            problems.append("a pick %.1f px out from the centre selected the camera, and the dot is only drawn"
                            " %.1f px in radius (state %r)"
                            % (radius + 4.0, radius, self.fact("state_pick_off")))
        scan = [(the_number(offset, "offset"), hit) for offset, hit in self.fact("scan")]
        hits = [offset for offset, hit in scan if hit is True]
        misses = [offset for offset, hit in scan if hit is not True]
        if hits and misses and max(hits) > min(misses):
            problems.append("the pick answered hit / miss out of order along +x: hits %r, misses %r"
                            % (hits, misses))
        clicked = max(hits) + 0.5 if hits else 0.0
        centre = self.centre("gizmo_selected")
        picture_paint = overlay.colour(self.image("selected"), int(math.floor(centre[0])),
                                       int(math.floor(centre[1])))
        drawn = 0
        x, y = int(math.floor(centre[0])), int(math.floor(centre[1]))
        for step in range(0, int(radius) + 4):
            if x + step < self.image("selected")[0] and overlay.colour(self.image("selected"), x + step, y) == picture_paint:
                drawn = step + 0.5
        print("[t388] radius from the reading %.2f, drawn reach %.2f, the pick still hits up to %.2f"
              % (radius, drawn, clicked))
        if not hits:
            problems.append("not one offset of %r picked the camera, so this arm measures nothing" % (scan[:3],))
        elif abs(clicked - drawn) > 1.0:
            problems.append("the picture paints the dot out to %.1f px and the pick stops hitting at %.1f px:"
                            " drawn how big and clicked how big are two numbers (the reading says the radius is"
                            " %.1f)" % (drawn, clicked, radius))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_E_the_panel_shows_this_frame_s_framing_and_follows_the_frame(self):
        first = self.keys.get(0)
        second = self.keys.get(15)
        self.assertTrue(first and second, "the camera fixture does not carry the two keys this arm reads: %r"
                        % (sorted(self.keys),))
        problems = []
        problems += panel_problems(self.fact("page_selected"), display_of(first), "frame 0")
        problems += panel_problems(self.fact("page_frame15"), display_of(second), "frame 15")
        page_plain = self.fact("page_plain")
        if page_plain.get("has_camera"):
            problems.append("the panel already shows camera numbers before the camera is the selection: %r"
                            % (page_plain,))
        problems += nothing_selected_page_problems(page_plain)
        if self.fact("page_selected").get("perspective") is not bool(first["perspective"]):
            problems.append("the panel's perspective cell is %r and the key at frame 0 says %r"
                            % (self.fact("page_selected").get("perspective"), first["perspective"]))
        print("[t388] the panel frame 0: %r" % (self.fact("page_selected").get("values"),))
        print("[t388] the panel frame 15: %r" % (self.fact("page_frame15").get("values"),))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_F_the_same_judgement_turns_red_on_forged_readings(self):
        first = self.keys.get(0)
        second = self.keys.get(15)
        page = self.fact("page_selected")
        self.assertEqual(panel_problems(page, display_of(first), "frame 0"), [],
                         "the control reading is already red: %r" % (page,))
        self.assertNotEqual(panel_problems(page, display_of(second), "frame 15"), [],
                            "frame 0's panel reading was accepted as frame 15's framing: %r" % (page,))
        no_camera = dict(page, has_camera=False)
        self.assertNotEqual(panel_problems(no_camera, display_of(first), "frame 0"), [],
                            "a panel page with no camera numbers was accepted: %r" % (no_camera,))
        hidden_page = dict(page, visible_camera=False)
        self.assertNotEqual(panel_problems(hidden_page, display_of(first), "frame 0"), [],
                            "a camera page that is not on the panel was accepted as showing this frame's"
                            " framing: %r" % (hidden_page,))
        look_at_off = dict(display_of(first), camera_look_at_y=display_of(first)["camera_look_at_y"] + 1.0)
        self.assertNotEqual(panel_problems(page, look_at_off, "frame 0"), [],
                            "a look-at one whole unit away was accepted: %r" % (look_at_off,))
        plain = self.fact("page_plain")
        self.assertEqual(nothing_selected_page_problems(plain), [],
                         "the control reading for the empty selection is already red: %r" % (plain,))
        shown_anyway = dict(plain, visible_camera=True)
        self.assertNotEqual(nothing_selected_page_problems(shown_anyway), [],
                            "a camera page that is on the panel with nothing selected was accepted: %r"
                            % (shown_anyway,))
        with_the_hint = dict(plain, line="the scene camera is not the selection: its row or its gaze dot selects it")
        self.assertNotEqual(nothing_selected_page_problems(with_the_hint), [],
                            "a camera page that is not on the panel and still carries a hint was accepted: %r"
                            % (with_the_hint,))
        selected_image = self.image("selected")
        centre = self.centre("gizmo_selected")
        self.assertNotEqual(the_two_rungs_are_visible(selected_image, selected_image,
                                                      (int(centre[0]), int(centre[1]))), [],
                            "the same picture fed in twice was accepted as two visible rungs")
        print("[t388] seven forged readings each went red on the same judgement")


if __name__ == "__main__":
    unittest.main(verbosity=2)
