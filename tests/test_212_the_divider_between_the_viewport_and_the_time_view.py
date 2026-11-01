#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起三次窗口程序（两次真显示窗口：一份走完整串、一份只读缺省；一次机读出口），
#   所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 08：视口与时间视图之间有一条真的可拖分隔。

判的是产品自己报出来的读数：window 算子答案里的两格高度（viewport_height / time_view_height）、
divider 算子的答案（那一块面板得到的像素与它此刻能取的范围）、state 算子答案里的撤销栈与存盘点，
以及盘上那个工程文件的字节。window 这条读数在离屏平台上按名拒绝（那条路没有真窗口），所以两臂数据跑的是
真显示窗口，与 test_185 那一族同一个前提；机读出口那一臂走离屏。

一、缺省：新窗口第一次读到的两块高度是上 72 / 下 28（时间视图占 28%）。
二、那条分隔真的在动：让时间视图得到 N 像素，它变高、视口变矮，两块之和不变；反过来点名视口也一样。
三、拖到极端不崩、不留看不见的控件：按算子自己报的上界与下界各拖一次，两块都还大于零；
   越过两端的值各被点名拒绝，且拒绝之后那两块一个像素都没动。
四、左右那一条也归同一个算子：点名结构视图那块面板，它得到那么多像素；点名叫控制台，它得到那么多像素。
五、拒绝点名：非法面板名 / 越界值 / 没给像素。
六、窗口私有：这些调用一条撤销项都不落、存盘点不动、工程文件的字节一个都没变；换一扇窗口又回到 28%。
七、算子表：divider 在机读出口里，参数面齐全，readonly=true，Internal。

判不了的：鼠标按住那条分隔线拖过去（那一下没有读数，也不许数像素）；判据读的是同一个分隔位置经算子驱动后
那两块的高度，鼠标与算子改的是同一个 QSplitter。
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_13_gui_shell import gui_environment  # noqa: E402
from test_28_gui_screenshot import png_ihdr  # noqa: E402
from door_support import door_script  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t212-divider")

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"

#: 立判据的那一份读数要在真显示窗口上答得出来：window 这条算子在离屏平台上按名拒绝。
THE_WINDOW_PLATFORM = "windows"

DIVIDER = "divider"
PANELS = ("viewport", "timeline", "panels", "console")

#: 票面那条缺省：下方 28%。这一格是规范给的，不是被测实现报的。
THE_LOWER_SHARE = 0.28
SHARE_SLACK = 0.04

TIMELINE_PIXELS = 240
VIEWPORT_PIXELS = 300
PANELS_PIXELS = 300
CONSOLE_PIXELS = 180

ARM_LINE = re.compile(r"^ARM (?P<json>\{.*\})$")


def fold(proc, limit=2000):
    text = (proc.stdout or "") + (proc.stderr or "")
    return " / ".join(line.strip() for line in text.splitlines() if line.strip())[:limit]


def arm_script_source():
    """一份脚本：装载 → 存盘 → 整串分隔调用 → 每一步读回窗口与状态那两份读数，最后印一行 JSON。"""
    project = os.path.join(TMP, "divider.project.json")
    frame_small = os.path.join(TMP, "frame-before-the-divider.png")
    frame_large = os.path.join(TMP, "frame-after-the-divider.png")
    return r'''
import hashlib
import json
import mmdm


def window():
    return mmdm.invoke_operator("window")["data"]


def state():
    return mmdm.invoke_operator("state")["data"]


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True, "said": str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


OUT = {}
@DOOR@mmdm.invoke_operator("save_project", path=@PROJECT@)
OUT["saved"] = digest(@PROJECT@)
OUT["default"] = window()
OUT["before"] = state()
OUT["pick_small"] = said("pixel_of", bone=1)
OUT["frame_small"] = said("render_frame", output=@FRAME_SMALL@, device="cpu")
OUT["state_small"] = state()
OUT["taller"] = said("divider", panel="timeline", pixels=@TIMELINE@)
OUT["after_taller"] = window()
OUT["pick_large"] = said("pixel_of", bone=1)
OUT["frame_large"] = said("render_frame", output=@FRAME_LARGE@, device="cpu")
OUT["state_large"] = state()
OUT["shorter"] = said("divider", panel="viewport", pixels=@VIEWPORT@)
OUT["after_shorter"] = window()
EXTENT = OUT["taller"].get("data") or {}
OUT["at_max"] = said("divider", panel="timeline", pixels=EXTENT.get("maximum"))
OUT["after_max"] = window()
OUT["at_min"] = said("divider", panel="timeline", pixels=EXTENT.get("minimum"))
OUT["after_min"] = window()
OUT["panels"] = said("divider", panel="panels", pixels=@PANELS@)
OUT["after_panels"] = window()
OUT["show_console"] = said("trigger_action", action="mmdm_action_view_console")
OUT["console"] = said("divider", panel="console", pixels=@CONSOLE@)
OUT["after_console"] = window()
OUT["bad_panel"] = said("divider", panel="toolbar", pixels=100)
OUT["too_small"] = said("divider", panel="timeline", pixels=int(EXTENT.get("minimum")) - 1)
OUT["too_big"] = said("divider", panel="timeline", pixels=int(EXTENT.get("maximum")) + 1)
OUT["missing_pixels"] = said("divider", panel="timeline")
OUT["after_refusals"] = window()
OUT["after"] = state()
OUT["at_the_end"] = digest(@PROJECT@)
print("ARM " + json.dumps(OUT, sort_keys=True))
'''.replace("@DOOR@", door_script(FIXTURE_MODEL, FIXTURE_MOTION)) \
    .replace("@PROJECT@", repr(project)) \
    .replace("@FRAME_SMALL@", repr(frame_small)).replace("@FRAME_LARGE@", repr(frame_large)) \
    .replace("@TIMELINE@", str(TIMELINE_PIXELS)).replace("@VIEWPORT@", str(VIEWPORT_PIXELS)) \
    .replace("@PANELS@", str(PANELS_PIXELS)).replace("@CONSOLE@", str(CONSOLE_PIXELS))


def default_only_source():
    return "import json\nimport mmdm\n" \
           "print('ARM ' + json.dumps({'default': mmdm.invoke_operator('window')['data']}, sort_keys=True))\n"


def script_file(name, source):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def the_environment(platform):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    env["MMDM_DATA_DIR"] = os.path.join(TMP, "data")
    catalog = os.path.join(os.path.dirname(environment.exe), "i18n", "catalog.tsv")
    if os.path.isfile(catalog):
        env["MMDM_I18N_CATALOG"] = catalog
    return environment, env


def run_the_window(*argv, platform):
    environment, env = the_environment(platform)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)


def the_face():
    proc = run_the_window("--api-json", platform="offscreen")
    if proc.returncode != 0:
        raise AssertionError("mmdm_gui --api-json answered rc=%s: %s" % (proc.returncode, fold(proc, 900)))
    document = json.loads(proc.stdout or "{}")
    if not isinstance(document.get("operators"), list) or not document["operators"]:
        raise AssertionError("the machine-readable exit reports no operator at all: this criterion would read"
                             " nothing")
    return dict((str(entry.get("name")), entry) for entry in document["operators"])


_RUNS = {}


def the_runs():
    """两扇真窗口：一扇走完整串，另一扇冷起来只读缺省（换窗口回默认只在这一扇上判得住）。"""
    if not _RUNS:
        _RUNS["face"] = the_face()
        _RUNS["arm"] = run_the_window("python", "--profile", "none", "--script",
                                      script_file("divider-arm.py", arm_script_source()),
                                      platform=THE_WINDOW_PLATFORM)
        _RUNS["fresh"] = run_the_window("python", "--profile", "none", "--script",
                                        script_file("divider-default.py", default_only_source()),
                                        platform=THE_WINDOW_PLATFORM)
    return _RUNS


def arm_of(proc):
    for line in (proc.stdout or "").splitlines():
        match = ARM_LINE.match(line.strip())
        if match:
            return json.loads(match.group("json"))
    raise AssertionError("this run printed no ARM line: %s" % fold(proc, 2000))


def the_arm():
    proc = the_runs()["arm"]
    if proc.returncode != 0:
        raise AssertionError("the divider arm did not run green (rc=%s): %s" % (proc.returncode, fold(proc, 2000)))
    return arm_of(proc)


def heights(reading):
    return int(reading["viewport_height"]), int(reading["time_view_height"])


# ---------------------------------------------------------------------------------------------------------------
# 判据的每一格：坏读数 -> 点名的行（空 = 一致）
# ---------------------------------------------------------------------------------------------------------------

def default_problems(reading, share=THE_LOWER_SHARE, slack=SHARE_SLACK):
    viewport, time_view = heights(reading)
    if viewport <= 0 or time_view <= 0:
        return ["the window reports viewport_height=%d / time_view_height=%d: one of the two panes has no pixels at"
                " all (a divider that is not there, or a pane squeezed to nothing)" % (viewport, time_view)]
    problems = []
    got = time_view / float(viewport + time_view)
    if abs(got - share) > slack:
        problems.append("the time view takes %.4f of the two panes and the default is %.2f (+/- %.2f):"
                        " viewport=%d / time_view=%d" % (got, share, slack, viewport, time_view))
    if time_view >= viewport:
        problems.append("the time view (%d px) is not the smaller half of the pair (viewport %d px): the"
                        " default is the lower 28 percent" % (time_view, viewport))
    return problems


def moved_problems(reading_before, answer, reading_after, panel, pixels):
    """点名哪一块得到多少像素：那一块真的变到那个数，另一块让出/收回同样多，两块之和不变。"""
    if not isinstance(answer, dict) or not answer.get("ok"):
        return ["divider(panel=%r, pixels=%d) did not answer ok: %r" % (panel, pixels, answer)]
    problems = []
    data = answer.get("data") or {}
    if data.get("panel") != panel:
        problems.append("the answer says panel=%r for a call that named %r" % (data.get("panel"), panel))
    if data.get("pane_pixels") != pixels:
        problems.append("divider(panel=%r, pixels=%d) reports pane_pixels=%r: the named panel did not get the"
                        " pixels it was asked for" % (panel, pixels, data.get("pane_pixels")))
    before_viewport, before_time_view = heights(reading_before)
    after_viewport, after_time_view = heights(reading_after)
    if panel == "timeline":
        if after_time_view != pixels:
            problems.append("the time view was asked for %d px and the window's own reading says %d"
                            % (pixels, after_time_view))
        if after_viewport != before_viewport - (pixels - before_time_view):
            problems.append("the viewport went %d -> %d px while the time view went %d -> %d px: the two panes no"
                            " longer trade pixels one for one" % (before_viewport, after_viewport,
                                                                  before_time_view, after_time_view))
    else:
        if after_viewport != pixels:
            problems.append("the viewport was asked for %d px and the window's own reading says %d"
                            % (pixels, after_viewport))
        if after_time_view != before_time_view + (before_viewport - pixels):
            problems.append("the time view went %d -> %d px while the viewport went %d -> %d px: the two panes no"
                            " longer trade pixels one for one" % (before_time_view, after_time_view,
                                                                  before_viewport, after_viewport))
    if sum(heights(reading_after)) != sum(heights(reading_before)):
        problems.append("the two panes together were %d px and are %d px: moving the divider changed the space the"
                        " pair has" % (sum(heights(reading_before)), sum(heights(reading_after))))
    return problems


def extreme_problems(arm):
    problems = []
    for name, edge, reading in (("at_max", "maximum", "after_max"), ("at_min", "minimum", "after_min")):
        answer = arm.get(name) or {}
        if not answer.get("ok"):
            problems.append("divider(panel='timeline', pixels=<the %s it reports>) was refused: %r"
                            % (edge, answer.get("said") or answer))
            continue
        data = answer.get("data") or {}
        wanted = data.get(edge)
        after = arm.get(reading) or {}
        if wanted is None:
            problems.append("the answer of the %s drag does not report the %s it used" % (edge, edge))
            continue
        viewport, time_view = heights(after)
        if time_view != wanted:
            problems.append("dragged to the %s (%r px) the time view stands at %d px" % (edge, wanted, time_view))
        if viewport <= 0 or time_view <= 0:
            problems.append("at the %s the pair is viewport=%d / time_view=%d: a pane is squeezed out of sight"
                            % (edge, viewport, time_view))
    if problems:
        return problems
    maximum = (arm["at_max"].get("data") or {}).get("maximum")
    minimum = (arm["at_min"].get("data") or {}).get("minimum")
    for name, value, wanted in (("too_big", int(maximum) + 1, maximum), ("too_small", int(minimum) - 1, minimum)):
        answer = arm.get(name) or {}
        if not answer.get("refused"):
            problems.append("divider(panel='timeline', pixels=%d) was accepted and the range it reports is up to %r"
                            % (value, wanted))
            continue
        said = answer.get("said") or ""
        if str(value) not in said:
            problems.append("the refusal of pixels=%d does not name that value: %s" % (value, said[:300]))
        if "timeline" not in said:
            problems.append("the refusal of pixels=%d does not name the panel it was asked for: %s"
                            % (value, said[:300]))
    missing = arm.get("missing_pixels") or {}
    if not missing.get("refused"):
        problems.append("a divider call that names no pixels at all was accepted: %r" % (missing,))
    before = arm.get("after_console") or {}
    after = arm.get("after_refusals") or {}
    if heights(before) != heights(after):
        problems.append("three refused calls moved the panes (%r -> %r): a refusal does nothing"
                        % (heights(before), heights(after)))
    return problems


def dock_problems(answer, panel, pixels):
    problems = []
    if not isinstance(answer, dict) or not answer.get("ok"):
        return ["divider(panel=%r, pixels=%d) did not answer ok: %r" % (panel, pixels, answer)]
    data = answer.get("data") or {}
    if data.get("panel") != panel:
        problems.append("the answer says panel=%r for a call that named %r" % (data.get("panel"), panel))
    if data.get("pane_pixels") != pixels:
        problems.append("divider(panel=%r, pixels=%d) reports pane_pixels=%r: that panel did not get the pixels it"
                        " was asked for" % (panel, pixels, data.get("pane_pixels")))
    low, high = data.get("minimum"), data.get("maximum")
    if not isinstance(low, int) or not isinstance(high, int):
        problems.append("the answer of that call does not report the range the panel can take (%r .. %r)"
                        % (low, high))
    elif not low <= pixels <= high:
        problems.append("it reports the range %d .. %d and accepted %d px" % (low, high, pixels))
    return problems


def name_refusal_problems(answer, names):
    if not isinstance(answer, dict):
        return ["there is no reading of that call at all"]
    if not answer.get("refused"):
        return ["an unknown panel name was accepted: %r" % (answer,)]
    said = answer.get("said") or ""
    return ["the refusal does not name %r: %s" % (name, said[:400]) for name in names if name not in said]


def private_problems(arm):
    """这些调用都是窗口私有的：撤销栈、存盘点、工程文件的字节一个都不动。"""
    problems = []
    before = arm.get("before") or {}
    after = arm.get("after") or {}
    for cell in ("undo_depth", "undo_cursor", "dirty", "project_path"):
        if before.get(cell) != after.get(cell):
            problems.append("the %s cell went %r -> %r across the whole divider string: these calls are the"
                            " window's own and write nothing into the session's edit data"
                            % (cell, before.get(cell), after.get(cell)))
    if before.get("dirty") is not False:
        problems.append("the session was saved before the divider string and reports dirty=%r: the 'nothing"
                        " entered the project file' half needs a save point to stand on" % (before.get("dirty"),))
    if arm.get("saved") != arm.get("at_the_end"):
        problems.append("the project file changed under these calls (sha256 %r -> %r)"
                        % (arm.get("saved"), arm.get("at_the_end")))
    return problems


def the_pair_of(reading):
    """一次拾取 / 装配自己报的那一对像素（读不到时是两个 None）。"""
    data = (reading or {}).get("data") or {}
    return data.get("width"), data.get("height")


def picture_pair(path):
    """盘上那张图自己的宽高（读不到就是 (None, None)）。"""
    if not os.path.isfile(path):
        return None, None
    width, height, _depth, _colour = png_ihdr(path)
    return width, height


def two_sizes_problems(arm, small_path, large_path):
    """同一份会话被两个尺寸问：装配与拾取各答各的，而会话其余答案逐字节不变。"""
    problems = []
    small_site = arm.get("after_taller") or {}
    #   两个尺寸必须真的是两个：拿窗口自己报的那一份对，不拿本模块起的名字。
    small_pane = (arm.get("default") or {}).get("viewport_height")
    large_pane = (arm.get("after_taller") or {}).get("viewport_height")
    if not isinstance(small_pane, int) or not isinstance(large_pane, int):
        return ["the window reports no pane height at all (%r / %r): this arm would judge nothing"
                % (small_pane, large_pane)]
    if small_pane == large_pane:
        return ["the divider moved and the viewport still reports %r px in both arms: the two sizes of this"
                " arm are one size" % (small_pane,)]
    small_pick = the_pair_of(arm.get("pick_small"))
    large_pick = the_pair_of(arm.get("pick_large"))
    if None in small_pick or None in large_pick:
        return ["a pick answer carries no pixel pair at all (%r / %r): the picking half judged nothing"
                % (small_pick, large_pick)]
    if small_pick[1] != small_pane or large_pick[1] != large_pane:
        problems.append("the pick answers %r and %r while the window says the viewport was %r px and then %r"
                        " px tall: the pick did not use the pair of its own call"
                        % (small_pick, large_pick, small_pane, large_pane))
    if small_pick[0] != large_pick[0]:
        problems.append("the two picks report different widths (%r / %r) and the divider only moves the"
                        " viewport's height" % (small_pick[0], large_pick[0]))
    if small_pick == large_pick:
        problems.append("both picks answer with the same pair %r: the session kept one pair for both calls"
                        % (small_pick,))
    pixels = [((arm.get(key) or {}).get("data") or {}) for key in ("pick_small", "pick_large")]
    if pixels[0].get("pixel_y") == pixels[1].get("pixel_y") or pixels[0].get("camera_matrix_sha256") == \
            pixels[1].get("camera_matrix_sha256"):
        problems.append("the projection did not move with the pair (pixel_y %r / %r, camera %r / %r): the pick"
                        " answered as if the size had not changed"
                        % (pixels[0].get("pixel_y"), pixels[1].get("pixel_y"),
                           pixels[0].get("camera_matrix_sha256"), pixels[1].get("camera_matrix_sha256")))
    drawn = (picture_pair(small_path), picture_pair(large_path))
    if drawn[0] != small_pick or drawn[1] != large_pick:
        problems.append("the two frames on disk are %r and %r while the pick of the same call answered %r and"
                        " %r: the assembly did not build the frame for the pair of its own call"
                        % (drawn[0], drawn[1], small_pick, large_pick))
    if drawn[0] == drawn[1]:
        problems.append("both frames have the same size %r: the assembly kept one pair for both calls"
                        % (drawn[0],))
    left = json.dumps(arm.get("state_small"), sort_keys=True)
    right = json.dumps(arm.get("state_large"), sort_keys=True)
    if left != right:
        problems.append("the session's own state is not the same across the two calls (%d vs %d bytes): the"
                        " pair is a cell of the session again" % (len(left), len(right)))
    return problems


FACE_PARAMS = (("panel", True, "text", tuple(PANELS)), ("pixels", True, "integer", ()))


def face_problems(face, name=DIVIDER):
    entry = face.get(name)
    if entry is None:
        return ["the machine-readable exit has no operator named %r: the window cannot be called by that name"
                % name]
    problems = []
    if entry.get("ways") != ["invoke"]:
        problems.append("%s: it is callable on %r and this one is invoke only" % (name, entry.get("ways")))
    if entry.get("visible") is not False:
        problems.append("%s: it reports visible=%r and this one is Internal (the same family as structure_row /"
                        " time_display)" % (name, entry.get("visible")))
    if entry.get("readonly") is not True:
        problems.append("%s: it reports readonly=%r and every divider cell is this window's own layout: moving one"
                        " changes nothing on the session" % (name, entry.get("readonly")))
    declared = [(str(row.get("name")), bool(row.get("required")), str(row.get("type")),
                 tuple(row.get("values") or [])) for row in (entry.get("params") or [])]
    if len(declared) != len(FACE_PARAMS):
        problems.append("%s: its parameter list has %d row(s) and this one takes %d: %r"
                        % (name, len(declared), len(FACE_PARAMS), [row[0] for row in declared]))
    for index, want in enumerate(FACE_PARAMS):
        if index >= len(declared):
            problems.append("%s: the parameter %r is missing from the declaration" % (name, want[0]))
            continue
        have = declared[index]
        if have != want:
            problems.append("%s: parameter %d is %r and this one is %r" % (name, index + 1, have, want))
    for extra in declared[len(FACE_PARAMS):]:
        problems.append("%s: it declares a parameter %r this one does not take" % (name, extra[0]))
    return problems


# ---------------------------------------------------------------------------------------------------------------
# 判据
# ---------------------------------------------------------------------------------------------------------------

class TheDefaultIsTheLowerTwentyEightPercentTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_a_fresh_window_puts_the_time_view_at_twenty_eight_percent(self):
        problems = default_problems(self.arm["default"])
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T212] default: viewport_height=%d time_view_height=%d" % heights(self.arm["default"]))

    def test_a_second_window_starts_at_the_default_again(self):
        proc = the_runs()["fresh"]
        self.assertEqual(proc.returncode, 0, "the fresh-window arm did not run green (rc=%s): %s"
                         % (proc.returncode, fold(proc, 1200)))
        fresh = arm_of(proc)["default"]
        problems = default_problems(fresh)
        first = self.arm["default"]
        moved = abs(fresh["time_view_height"] / float(sum(heights(fresh)))
                    - first["time_view_height"] / float(sum(heights(first))))
        if moved > SHARE_SLACK:
            problems.append("the first window's two panes are %r and a window started afterwards has %r: the"
                            " divider position is window-private and every window starts at the default"
                            % (heights(first), heights(fresh)))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T212] a fresh window: %r (the first one: %r)" % (heights(fresh), heights(first)))

    def test_the_default_judge_goes_red_on_a_reading_that_is_not_the_default(self):
        lied = dict(self.arm["default"])
        lied["time_view_height"] = 60
        self.assertTrue(default_problems(lied), "a window whose time view is 60 px went green against the 28"
                                                " percent default")


class TheDividerMovesBothPanesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_the_time_view_can_take_more_and_the_viewport_gives_it_up(self):
        problems = moved_problems(self.arm["default"], self.arm["taller"], self.arm["after_taller"],
                                  "timeline", TIMELINE_PIXELS)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T212] timeline=%d: %r -> %r" % (TIMELINE_PIXELS, heights(self.arm["default"]),
                                                heights(self.arm["after_taller"])))

    def test_the_viewport_can_be_named_instead(self):
        problems = moved_problems(self.arm["after_taller"], self.arm["shorter"], self.arm["after_shorter"],
                                  "viewport", VIEWPORT_PIXELS)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_move_judge_goes_red_when_the_other_pane_does_not_move(self):
        lied = json.loads(json.dumps(self.arm["after_taller"]))
        lied["viewport_height"] = self.arm["default"]["viewport_height"]
        self.assertTrue(moved_problems(self.arm["default"], self.arm["taller"], lied, "timeline",
                                       TIMELINE_PIXELS),
                        "a window whose viewport did not give up a pixel went green")


class TheExtremesAreStillRealWidgetsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_both_ends_of_the_range_leave_two_visible_panes(self):
        problems = extreme_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T212] extremes: max=%r -> %r, min=%r -> %r"
              % ((self.arm["at_max"].get("data") or {}).get("maximum"), heights(self.arm["after_max"]),
                 (self.arm["at_min"].get("data") or {}).get("minimum"), heights(self.arm["after_min"])))

    def test_the_refusal_of_an_unknown_panel_names_what_it_knows(self):
        problems = name_refusal_problems(self.arm["bad_panel"], ("toolbar",) + PANELS)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_extreme_judge_goes_red_when_a_pane_is_squeezed_out(self):
        lied = json.loads(json.dumps(self.arm))
        lied["after_max"]["time_view_height"] = 0
        self.assertTrue(extreme_problems(lied), "a window whose time view is 0 px at the far end went green")


class TheSameOperatorDrivesTheLeftPanelTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_the_structure_dock_takes_the_pixels_it_is_given(self):
        problems = dock_problems(self.arm["panels"], "panels", PANELS_PIXELS)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_console_dock_takes_the_pixels_it_is_given(self):
        problems = dock_problems(self.arm["console"], "console", CONSOLE_PIXELS)
        if not (self.arm["show_console"] or {}).get("ok"):
            problems.append("the console panel could not be shown, so its own call judged nothing: %r"
                            % (self.arm["show_console"],))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_dock_judge_goes_red_when_the_dock_keeps_its_old_size(self):
        lied = json.loads(json.dumps(self.arm["panels"]))
        lied["data"]["pane_pixels"] = 250
        self.assertTrue(dock_problems(lied, "panels", PANELS_PIXELS),
                        "a dock that kept its old width went green")


class TheDividerWritesNothingIntoTheEditDataTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()

    def test_no_undo_entry_no_save_point_and_no_project_byte(self):
        problems = private_problems(self.arm)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T212] private: undo %r -> %r, dirty %r -> %r, project sha256 %r == %r"
              % ((self.arm["before"] or {}).get("undo_depth"), (self.arm["after"] or {}).get("undo_depth"),
                 (self.arm["before"] or {}).get("dirty"), (self.arm["after"] or {}).get("dirty"),
                 (self.arm["saved"] or "")[:12], (self.arm["at_the_end"] or "")[:12]))

    def test_the_private_judge_goes_red_when_the_undo_stack_grows(self):
        lied = json.loads(json.dumps(self.arm))
        lied["after"]["undo_depth"] = int(lied["before"]["undo_depth"]) + 1
        self.assertTrue(private_problems(lied), "a divider string that pushed one undo entry went green")


class TheSameSessionAnswersTwoSizesTest(unittest.TestCase):
    """同一份会话被两个尺寸问：装配与拾取各答各的，而会话其余答案逐字节不变。"""

    @classmethod
    def setUpClass(cls):
        cls.arm = the_arm()
        cls.small = os.path.join(TMP, "frame-before-the-divider.png")
        cls.large = os.path.join(TMP, "frame-after-the-divider.png")

    def test_the_two_answers_follow_the_pair_of_that_call(self):
        problems = two_sizes_problems(self.arm, self.small, self.large)
        self.assertEqual(problems, [], "\n".join(problems))
        left = json.dumps(self.arm.get("state_small"), sort_keys=True)
        right = json.dumps(self.arm.get("state_large"), sort_keys=True)
        print("[T212] sizes: pick %r -> %r, frames %r -> %r, state sha256 %s == %s"
              % (the_pair_of(self.arm.get("pick_small")), the_pair_of(self.arm.get("pick_large")),
                 picture_pair(self.small), picture_pair(self.large),
                 hashlib.sha256(left.encode("utf-8")).hexdigest()[:16],
                 hashlib.sha256(right.encode("utf-8")).hexdigest()[:16]))

    def test_the_two_size_judge_goes_red_when_one_pair_serves_both_calls(self):
        lied = json.loads(json.dumps(self.arm))
        lied["pick_large"] = lied["pick_small"]
        self.assertTrue(two_sizes_problems(lied, self.small, self.small),
                        "a session that answered the same pair twice went green")

    def test_the_two_size_judge_goes_red_when_the_state_moved_with_the_pair(self):
        lied = json.loads(json.dumps(self.arm))
        lied["state_large"] = dict(lied["state_small"])
        lied["state_large"]["frame"] = int(lied["state_small"].get("frame", 0)) + 1
        self.assertTrue(two_sizes_problems(lied, self.small, self.large),
                        "a session whose own state moved with the pair went green")


class TheDividerIsOnTheMachineReadableExitTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.face = the_runs()["face"]

    def test_the_operator_carries_its_face(self):
        problems = face_problems(self.face)
        self.assertEqual(problems, [], "\n".join(problems))
        entry = self.face[DIVIDER]
        print("[T212] face: %s ways=%r visible=%r readonly=%r params=%r"
              % (DIVIDER, entry.get("ways"), entry.get("visible"), entry.get("readonly"),
                 [(row.get("name"), row.get("type"), row.get("required"), row.get("values"))
                  for row in entry.get("params") or []]))

    def test_the_face_judge_goes_red_when_the_name_is_not_there(self):
        self.assertTrue(face_problems(self.face, name="no_such_operator_at_all"))
        lied = json.loads(json.dumps(self.face[DIVIDER]))
        lied["readonly"] = False
        self.assertTrue(face_problems(dict(self.face, **{DIVIDER: lied})),
                        "an entry that calls itself a change of the session went green")


if __name__ == "__main__":
    unittest.main(verbosity=2)
