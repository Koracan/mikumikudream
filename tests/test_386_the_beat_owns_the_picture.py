#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起两扇真显示窗口（一扇看得见、一扇被藏起来），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""常驻拍拥有画面：两份预览都跑它，差别只剩一条 —— 实时预览那一拍推世界，导出预览那一拍不推。

射程：产品自报的读数（相位账那几格、活控件那几块、状态那几格）。它不读 src/ 下的任何文本、不取时间、
也不看这台机器当时有多忙；每一段判的都是"两头读数相减"，等的是产品自己数出来的那个计数。

六条：

一、导出预览里钟照走，而它走的每一拍都被跳过：相位账上"跳过的那一拍"涨，而装配、交接、推世界三格都不涨，
   游标与世界帧都没动 —— 静止的那一份预览不再每拍装配一次。
二、被跳过的那几拍一个逐字节读数都没改：那一批的身份与摘要，前后是同一个串。
三、相机在导出预览里动一下，画面跟着变：真显示窗口上暂停着，中键转一下视角，画面上那一份相机摘要变了、
   装配也真的又装了一次，而世界与游标没动（是相机动了，不是世界走了）。
四、实时预览里世界照旧按现实时间走：世界那一格与装配那一格同步涨，"跳过的那一拍"在那一整段里一格不涨。
五、拍子的钟住在宿主手里：那两格（beat_count / schedule_lag_ms）在画面那一侧的读数（beat_viewport）里，时间视图
   那一块与活控件那一份都不报它们；开播之后游标由这同一道钟推着走，画面那一帧跟着游标。
六、窗口藏起来的时候画面照样装配、照样交下去（交接那一格涨），而一帧也没上屏（上传+画那一格不涨）。

判不了什么：没有时间视图的宿主上画面照样有来源 —— 今天每一扇窗口都带着一份时间视图，没有一个宿主能把它
拿掉，所以那一半由结构说（钟不在时间视图手里，也不在这一扇窗口手里，见第五条读数），不由这一条判据说。

读画面的那一条是 beat_viewport：这一份读数里"那一批的相机 / 身份 / 摘要"与拍子那几格（交接了几次、尺寸变了几次、
钟的两个数）都只在它的答案里；活控件那条读数只答控件，它既不取画面也不踢拍，所以它一处都用不上。

跑过的注入（各改一处、重编、跑一次、跑完改回去）：

* 把跟上那一处里"装配 + 交画面"那一段整段注掉（那一刻之后画面只由拍子产出）：导出预览里中键转一下
  视角，装配那一格与交接那一格照旧各涨 —— 这一张画面是拍子产出的。
* 在同一处之上再去掉闸里的相机那一格：同一跑里装配那一格一格不涨（跳过的那一格涨到八百多次），
  导出预览里的视角就回到冻住的样子。
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, run_code, MODEL, MOTION   # noqa: E402
from door_support import door_script                             # noqa: E402

DISPLAY_PLATFORM = "windows"

ASSEMBLY = "viewport_assembly"
HAND_OVER = "viewport_beat_hand_over"
SKIPPED = "viewport_beat_skipped"
WORLD = "real_time_world_advance"
DRAWN = "viewport_beat_upload_and_draw"

PHASE_CELLS = (ASSEMBLY, HAND_OVER, SKIPPED, WORLD, DRAWN)

#   两段读数之间要有这么多拍可判，少于这个数"每一拍"就无从说起（期望值不是被测实现报的）。
MIN_BEATS = 5

#   相机转的那一段位移（视口自己的像素）：起点按视口自报的那一对现算。
DRAG_STEP = 60.0

STAND_FRAME = 0

#   窗口被藏起来多久：产品的那个模拟（外部世界的一种状态）读一次就够，取它自己的上限。
HIDDEN_MS = 600000

READ_PHASES = "result = mmdm.invoke_operator('phases')['data']\n"

#   一条脚本里的两段：先刷新控件（写控件、不取画面），再 beat_viewport（取画面、不写控件）。脚本在跑的时候
#   常驻拍那口钟响不了，所以两次相位读数之间涨的只可能是这一次调用自己做的。
ORTHOGONAL = ("result = {}\n"
              "result['p0'] = mmdm.invoke_operator('phases')['data']\n"
              "result['w0'] = mmdm.invoke_operator('widgets')['data']\n"
              "result['refresh'] = bool(mmdm.invoke_operator('refresh_widgets').get('ok'))\n"
              "result['p1'] = mmdm.invoke_operator('phases')['data']\n"
              "result['w1'] = mmdm.invoke_operator('widgets')['data']\n"
              "result['beat_viewport'] = mmdm.invoke_operator('beat_viewport')['data']\n"
              "result['p2'] = mmdm.invoke_operator('phases')['data']\n"
              "result['w2'] = mmdm.invoke_operator('widgets')['data']\n")
READ_WIDGETS = "result = mmdm.invoke_operator('widgets')['data']\n"
READ_FLUSH = "result = mmdm.invoke_operator('beat_viewport')['data']\n"
READ_STATE = "result = mmdm.invoke_operator('state')['data']\n"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def calls_of(block, name):
    """相位账里那一格的次数：一格不在、或者那一格不是整数，就答 -1（拿 0 顶上会把"读不到"判成"没动"）。"""
    cell = (block or {}).get(name) if isinstance(block, dict) else None
    value = cell.get("calls") if isinstance(cell, dict) else None
    if isinstance(value, bool) or not isinstance(value, int):
        return -1
    return value


def cells_of(block):
    return dict((name, calls_of(block, name)) for name in PHASE_CELLS)


def missing_cells(cells):
    return sorted(name for name in PHASE_CELLS if int(cells.get(name, -1)) < 0)


def deltas_of(before, after):
    return dict((name, int(after.get(name, -1)) - int(before.get(name, -1))) for name in PHASE_CELLS)


def picture_of(beat_viewport):
    """画面那一批：身份、摘要、它被看着时的那一份相机，以及它站在哪一帧 —— 这几格只有 beat_viewport 答。"""
    return {"identity": (beat_viewport or {}).get("identity"), "batch": (beat_viewport or {}).get("batch_sha256"),
            "camera": (beat_viewport or {}).get("camera_matrix_sha256"), "frame": (beat_viewport or {}).get("frame")}


class AWindow(object):
    """一扇真显示窗口：一份会话，读数经控制端口问它自己。"""

    def __init__(self, label, env=None):
        settings = {"QT_QPA_PLATFORM": DISPLAY_PLATFORM}
        settings.update(env or {})
        self.port = Port(label=label, env=settings)
        if self.port.port is None:
            raise AssertionError("the %s window opened no control port at all: %s"
                                 % (label, fold("\n".join(self.port.lines[-20:]))))

    def run(self, code):
        return run_code(self.port.port, "import mmdm\n" + code)

    def asked(self, code, what):
        answer = self.run(code)
        if answer.get("status") != "ok":
            raise AssertionError("%s did not run on this window: %s" % (what, fold(str(answer))))
        block = answer.get("result")
        return block if isinstance(block, dict) else {}

    def phases(self):
        return self.asked(READ_PHASES, "the phase table")

    def cells(self):
        return cells_of(self.phases())

    def widgets(self):
        return self.asked(READ_WIDGETS, "the live widget reading")

    def beat_viewport_of_the_window(self):
        return self.asked(READ_FLUSH, "the picture's own reading")

    def state(self):
        return self.asked(READ_STATE, "the state reading")

    def open_the_session(self):
        answer = self.run(door_script(MODEL, MOTION))
        if answer.get("status") != "ok":
            raise AssertionError("the fixture did not load on this window: %s" % fold(str(answer)))

    def a_command(self, code, what):
        answer = self.run(code)
        if answer.get("status") != "ok":
            raise AssertionError("%s was refused on this window: %s" % (what, fold(str(answer))))
        return answer

    def wait_for_the_phase(self, name, wanted):
        """等的是产品自己数出来的那个计数（不是钟）：它够了就走，一直不来由 runner 的停滞检测收走。"""
        first = calls_of(self.phases(), name)
        if first < 0:
            raise AssertionError("the phase table carries no %s cell at all" % name)
        while calls_of(self.phases(), name) - first < wanted:
            pass

    def wait_for_the_cursor_to_move(self, stood_on):
        while self.state().get("frame") == stood_on:
            pass

    def close(self):
        self.port.close()


def real_time_problems(label, before, after):
    """实时预览那一整段：世界推了几拍，装配与交接也各记了几拍，跳过的那一格一格没涨。"""
    broken = missing_cells(before) + missing_cells(after)
    if broken:
        return ["%s: the phase table carries no %s cell: the reading is not there"
                % (label, sorted(set(broken)))]
    problems = []
    walked = deltas_of(before, after)
    if walked[WORLD] < MIN_BEATS:
        problems.append("%s: the world took %d beat(s) (cell %s): this criterion judges 'one beat is one assembly',"
                        " so it needs at least %d beats to judge anything"
                        % (label, walked[WORLD], WORLD, MIN_BEATS))
    if walked[ASSEMBLY] != walked[WORLD]:
        problems.append("%s: the assembly ran %d time(s) while the world took %d beat(s): in this preview every beat"
                        " carries the world, so every beat is exactly one assembly"
                        % (label, walked[ASSEMBLY], walked[WORLD]))
    if walked[HAND_OVER] != walked[WORLD]:
        problems.append("%s: the hand-over cell recorded %d call(s) while the world took %d beat(s): a beat that"
                        " assembled is a beat that hands the picture over"
                        % (label, walked[HAND_OVER], walked[WORLD]))
    if walked[SKIPPED] != 0:
        problems.append("%s: %d beat(s) were skipped while the world was taking %d of them: a beat that carries the"
                        " world is never the beat that has nothing to do"
                        % (label, walked[SKIPPED], walked[WORLD]))
    return problems


def export_standstill_problems(label, before, after, first_picture, last_picture, stood_on):
    """导出预览里静止的那一段：钟照走、每一拍都跳过，而那一批字节一个都没换。"""
    broken = missing_cells(before) + missing_cells(after)
    if broken:
        return ["%s: the phase table carries no %s cell: the reading is not there"
                % (label, sorted(set(broken)))]
    problems = []
    walked = deltas_of(before, after)
    if walked[SKIPPED] < MIN_BEATS:
        problems.append("%s: the clock skipped %d beat(s) over that span: the export preview has a resident clock"
                        " of its own, so this criterion needs at least %d skipped beats to judge anything"
                        % (label, walked[SKIPPED], MIN_BEATS))
    for name, says in ((ASSEMBLY, "the picture is assembled"), (HAND_OVER, "the picture is handed over"),
                       (WORLD, "the world is pushed")):
        if walked[name] != 0:
            problems.append("%s: %d beat(s) out of %d skipped ones still did something (%s, cell %s): a beat whose"
                            " picture is the one already in hand is skipped whole"
                            % (label, walked[name], walked[SKIPPED], says, name))
    for cell in ("identity", "batch"):
        if first_picture.get(cell) != last_picture.get(cell):
            problems.append("%s: the picture's %s reads %r at the start of that span and %r at the end: a skipped"
                            " beat changed a byte of it"
                            % (label, cell, first_picture.get(cell), last_picture.get(cell)))
    if first_picture.get("frame") != last_picture.get("frame"):
        problems.append("%s: the picture stands on frame %r at the start of that span and %r at its end: the cursor"
                        " moved on its own" % (label, first_picture.get("frame"), last_picture.get("frame")))
    if last_picture.get("frame") != stood_on:
        problems.append("%s: the picture stands on frame %r while the session stands on frame %r"
                        % (label, last_picture.get("frame"), stood_on))
    return problems


def camera_problems(label, turned, stood_on, world_stood_on):
    """相机动了一下之后：那一份相机摘要换了、画面真的又装了一次，而世界与游标一动没动。"""
    problems = []
    before, after = turned["before"], turned["after"]
    if before.get("camera") == after.get("camera"):
        problems.append("%s: the picture's camera digest is still %r after the turn: this beat assembled nothing"
                        " new, so the screen still shows the old camera" % (label, before.get("camera")))
    if not turned["assembled"]:
        problems.append("%s: the assembly cell did not move across the turn: the picture the camera turned was"
                        " never assembled" % label)
    if after.get("frame") != stood_on:
        problems.append("%s: the picture stands on frame %r after a camera turn while the session stands on frame"
                        " %r" % (label, after.get("frame"), stood_on))
    if turned["after_state"].get("world_frame") != world_stood_on:
        problems.append("%s: the world stood on frame %r and stands on %r after a camera turn: this span cannot be"
                        " read as 'the camera moved, the world did not'"
                        % (label, world_stood_on, turned["after_state"].get("world_frame")))
    return problems


def clock_on_the_picture_problems(label, picture, widgets):
    """那两格钟自己的数住在画面那一侧（beat_viewport 的答案里），时间视图那一块与活控件那一份都不报它们。"""
    clock = (picture or {}).get("beat_clock")
    if not isinstance(clock, dict):
        return ["%s: the picture's own reading carries no beat_clock block: the clock has no owner to be read from"
                % label]
    problems = []
    for name in ("beat_count", "schedule_lag_ms"):
        value = clock.get(name)
        if not isinstance(value, int) or isinstance(value, bool):
            problems.append("%s: the clock's own %s cell is %r: the picture's own reading does not report"
                            " the clock the host keeps" % (label, name, value))
    if "beat_clock" in (widgets or {}):
        problems.append("%s: the widget reading still carries a beat_clock block: the clock is a cell of the"
                        " picture's own side now, and a second owner is a second source" % label)
    time_view = (widgets or {}).get("time_view") or {}
    for name in ("beat_count", "schedule_lag_ms"):
        if name in time_view:
            problems.append("%s: the time view still reports %s: the clock is the host's, and a reading"
                            " that reports it from the panel is a second owner" % (label, name))
    return problems


def refreshes_of(widgets):
    """控件那一侧的账：这一扇窗口把自己的控件写过几次。读不到答 -1（0 与读不到是两件事）。"""
    value = (widgets or {}).get("refreshes") if isinstance(widgets, dict) else None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return -1
    return value


def orthogonal_problems(label, seen):
    """一段脚本里两个方向的对照：刷新控件不动画面，beat_viewport 不动控件。"""
    if not isinstance(seen, dict) or not seen.get("p0"):
        return ["%s: the bracket answered no phase reading at all: this arm judges nothing" % label]
    problems = []
    if seen.get("refresh") is not True:
        problems.append("%s: the refresh_widgets call of that bracket did not run: the first direction has"
                        " nothing to judge" % label)
    stepped = {}
    for name in (ASSEMBLY, HAND_OVER, SKIPPED):
        was, now, later = calls_of(seen.get("p0"), name), calls_of(seen.get("p1"), name), calls_of(seen.get("p2"), name)
        if min(was, now, later) < 0:
            problems.append("%s: the phase table carries no %s cell in that bracket" % (label, name))
            continue
        stepped[name] = (now - was, later - now)
    if problems:
        return problems
    counted = [refreshes_of(seen.get("w0")), refreshes_of(seen.get("w1")), refreshes_of(seen.get("w2"))]
    if min(counted) < 0:
        problems.append("%s: the widget side carries no refreshes cell (%r): this arm reads the widget side's"
                        " own account" % (label, counted))
        return problems
    #   方向一：刷新控件只写控件。
    for name, (grew, _after) in sorted(stepped.items()):
        if grew != 0:
            problems.append("%s: refresh_widgets grew %s by %+d: refreshing the widgets walks no beat and"
                            " assembles no picture" % (label, name, grew))
    if counted[1] - counted[0] != 1:
        problems.append("%s: one refresh_widgets call moved the widget side's own count by %+d: that call writes"
                        " this window's widgets exactly once" % (label, counted[1] - counted[0]))
    #   方向二：beat_viewport 只取画面。
    walked = stepped[HAND_OVER][1] + stepped[SKIPPED][1]
    if walked != 1:
        problems.append("%s: one beat_viewport call walked %+d beat(s) (hand-over %+d, skipped %+d): beat_viewport is one pump,"
                        " so exactly one of the two cells moves once"
                        % (label, walked, stepped[HAND_OVER][1], stepped[SKIPPED][1]))
    if stepped[ASSEMBLY][1] != stepped[HAND_OVER][1]:
        problems.append("%s: that beat_viewport assembled %+d time(s) and handed %+d time(s) over: a beat that assembles"
                        " is a beat that hands the picture over"
                        % (label, stepped[ASSEMBLY][1], stepped[HAND_OVER][1]))
    if counted[2] - counted[1] != 0:
        problems.append("%s: beat_viewport moved the widget side's own count (the refreshes cell) by %+d: taking the"
                        " picture writes no widget" % (label, counted[2] - counted[1]))
    return problems


def playing_problems(label, stood_on, widgets, picture, state):
    """开播之后：同一道钟推着游标走，而画面那一帧跟着游标。"""
    problems = []
    if state.get("frame") == stood_on:
        problems.append("%s: the cursor still stands on frame %r after play was pressed: the clock the host holds"
                        " never walked it" % (label, state.get("frame")))
    time_view = (widgets or {}).get("time_view") or {}
    if time_view.get("frame") != state.get("frame"):
        problems.append("%s: the timeline cursor says %r while the session stands on frame %r"
                        % (label, time_view.get("frame"), state.get("frame")))
    if picture.get("frame") != state.get("frame"):
        problems.append("%s: the picture stands on frame %r while the session stands on frame %r: the beat that"
                        " walked the cursor did not hand over the frame it walked to"
                        % (label, picture.get("frame"), state.get("frame")))
    return problems


def hidden_window_problems(label, before, after, handed_before, handed_after):
    """窗口看不见的时候：画面照样装配、照样交下去，一帧也没上屏。"""
    broken = missing_cells(before) + missing_cells(after)
    if broken:
        return ["%s: the phase table carries no %s cell: the reading is not there"
                % (label, sorted(set(broken)))]
    problems = []
    walked = deltas_of(before, after)
    if walked[HAND_OVER] < MIN_BEATS:
        problems.append("%s: the hand-over cell recorded %d call(s) while the window was not visible: assembly and"
                        " hand-over do not wait for a window to be seen, so this criterion needs at least %d of them"
                        % (label, walked[HAND_OVER], MIN_BEATS))
    if walked[DRAWN] != 0:
        problems.append("%s: %d call(s) were charged to the cell that means 'it was drawn' (%s) while the window was"
                        " not visible: not one pixel can reach a screen that is not there"
                        % (label, walked[DRAWN], DRAWN))
    if walked[SKIPPED] != 0:
        problems.append("%s: %d beat(s) were skipped while the window was not visible: this preview is real-time, so"
                        " every one of those beats carries the world" % (label, walked[SKIPPED]))
    if handed_after - handed_before < MIN_BEATS:
        problems.append("%s: the window reports %d hand-over(s) at the start of that span and %d at the end: the"
                        " picture was not handed to it while it was not visible"
                        % (label, handed_before, handed_after))
    return problems


_WALK = {}


def the_walk():
    """看得见的那一扇窗口上的四段：实时、播放、导出静止、相机。四段读的是同一份会话的同一份历史。"""
    if "walk" in _WALK:
        return _WALK["walk"]
    window = AWindow("t386-visible")
    seen = {}
    try:
        window.open_the_session()
        #   两个方向的那一段：一段脚本之内，先刷新控件再 beat_viewport，两次相位读数之间只可能是这次调用自己做的。
        seen["orthogonal"] = window.a_command(ORTHOGONAL, "the two-direction bracket").get("result") or {}
        before = window.cells()
        window.wait_for_the_phase(WORLD, MIN_BEATS)
        seen["real_time"] = (before, window.cells())

        stood_on = window.state().get("frame")
        window.a_command("result = mmdm.invoke_operator('play_pause')['data']\n", "play")
        window.wait_for_the_cursor_to_move(stood_on)
        window.a_command("result = mmdm.invoke_operator('play_pause')['data']\n", "pause")
        seen["playing"] = (stood_on, window.widgets(), window.beat_viewport_of_the_window(), window.state())

        window.a_command("result = mmdm.invoke_operator('set_preview', name='export')['data']\n", "set_preview")
        window.a_command("result = mmdm.invoke_operator('set_frame', frame=%d)['data']\n" % STAND_FRAME,
                         "set_frame(%d)" % STAND_FRAME)
        first_beat = window.beat_viewport_of_the_window()
        before = window.cells()
        window.wait_for_the_phase(SKIPPED, MIN_BEATS)
        after = window.cells()
        last_widgets = window.widgets()
        last_beat = window.beat_viewport_of_the_window()
        last_picture = last_beat
        seen["export"] = {"before": before, "after": after, "first": picture_of(first_beat),
                          "last": picture_of(last_beat), "stood_on": STAND_FRAME,
                          "clock": clock_on_the_picture_problems("the visible window", last_picture,
                                                                last_widgets)}

        turned_widgets = window.beat_viewport_of_the_window()
        turned_state = window.state()
        pixels = turned_widgets or {}
        width = int(pixels.get("pixel_width") or 0)
        height = int(pixels.get("pixel_height") or 0)
        if width < 200 or height < 200:
            raise AssertionError("this window's viewport reports %dx%d pixels, so there is nowhere to turn the"
                                 " camera: %s" % (width, height, fold(str(pixels))))
        assembled_before = window.cells()[ASSEMBLY]
        x = float(width) / 3.0
        y = float(height) / 3.0
        for phase, at in (("press", x), ("move", x + DRAG_STEP), ("move", x + 2.0 * DRAG_STEP),
                          ("release", x + 2.0 * DRAG_STEP)):
            window.a_command(
                "result = mmdm.invoke_operator('view_mouse', phase=%r, button='middle', x=%r, y=%r)['data']\n"
                % (phase, at, y), "view_mouse(%s)" % phase)
        turned = {"before": picture_of(turned_widgets), "after": picture_of(window.beat_viewport_of_the_window()),
                  "before_state": turned_state, "after_state": window.state(),
                  "assembled": window.cells()[ASSEMBLY] > assembled_before}
        seen["camera"] = turned
    finally:
        window.close()
    _WALK["walk"] = seen
    return seen


class ThePictureIsTheOneInHandTest(unittest.TestCase):
    """导出预览静止的那一段：钟照走、整拍跳过、一个字节都不换。"""

    @classmethod
    def setUpClass(cls):
        cls.seen = the_walk()

    def test_a_standstill_export_preview_skips_its_beats_and_moves_no_byte(self):
        export = self.seen["export"]
        problems = export_standstill_problems("the export preview at a standstill", export["before"],
                                              export["after"], export["first"], export["last"],
                                              export["stood_on"])
        self.assertEqual(problems, [], "\n".join(problems))
        walked = deltas_of(export["before"], export["after"])
        print("[T386] the export preview at a standstill: %s (the batch %r -> %r)"
              % (dict((name, walked[name]) for name in PHASE_CELLS), export["first"].get("batch"),
                 export["last"].get("batch")))

    def test_a_beat_that_assembled_anyway_turns_that_criterion_red(self):
        export = self.seen["export"]
        control = export_standstill_problems("the export preview at a standstill", export["before"],
                                            export["after"], export["first"], export["last"],
                                            export["stood_on"])
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        #   反证：把装配那一格写成"每一拍都装一次"（这一票之前的形状），同一套判定必须红并点名那一格。
        walked = deltas_of(export["before"], export["after"])
        doctored = dict(export["before"])
        doctored[ASSEMBLY] = export["after"][ASSEMBLY] - walked[SKIPPED]
        problems = export_standstill_problems("a preview whose every beat assembled", doctored, export["after"],
                                              export["first"], export["last"], export["stood_on"])
        self.assertTrue(problems, "a preview where every skipped beat assembled anyway went green")
        named = "\n".join(problems)
        self.assertIn(ASSEMBLY, named, "the red has to name the cell it judged: %s" % named[:900])
        print("[T386] counter-proof arm (every beat assembled): red as it must be -- %s" % named[:900])

    def test_the_clock_cells_live_on_the_pictures_side(self):
        problems = self.seen["export"]["clock"]
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T386] the clock's two cells live on the picture's side")


class TheCameraReachesTheScreenTest(unittest.TestCase):
    """导出预览里暂停着转一下视角：画面跟着变，世界与游标一动不动。"""

    @classmethod
    def setUpClass(cls):
        cls.seen = the_walk()

    def test_the_camera_turn_reassembles_the_picture(self):
        camera = self.seen["camera"]
        problems = camera_problems("the export preview", camera, camera["after"].get("frame"),
                                   camera["before_state"].get("world_frame"))
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T386] after a middle-button turn: camera %r -> %r (assembled=%d)"
              % (camera["before"].get("camera"), camera["after"].get("camera"), camera["assembled"]))

    def test_a_picture_left_on_the_old_camera_turns_that_criterion_red(self):
        camera = self.seen["camera"]
        control = camera_problems("the export preview", camera, camera["after"].get("frame"),
                                  camera["before_state"].get("world_frame"))
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        stale = dict(camera)
        stale["before"] = camera["after"]
        stale["assembled"] = False
        problems = camera_problems("a picture left on the old camera", stale, camera["after"].get("frame"),
                                   camera["before_state"].get("world_frame"))
        self.assertTrue(problems, "a picture the camera turn never reached went green")
        named = "\n".join(problems)
        self.assertIn("camera", named, "the red has to name the camera cell: %s" % named[:900])
        print("[T386] counter-proof arm (the screen still on the old camera): red as it must be -- %s"
              % named[:900])


class TheTwoSidesAreOrthogonalTest(unittest.TestCase):
    """刷新控件与踢拍正交：一段脚本之内，写控件那一下不动画面，取画面那一下不写控件。"""

    @classmethod
    def setUpClass(cls):
        cls.seen = the_walk()
        cls.problems = orthogonal_problems("the visible window", cls.seen.get("orthogonal") or {})

    def test_the_two_sides_do_not_touch_each_other(self):
        self.assertEqual(self.problems, [], "\n".join(self.problems))
        seen = self.seen.get("orthogonal") or {}
        for name in (ASSEMBLY, HAND_OVER, SKIPPED):
            was, now, later = (calls_of(seen.get("p0"), name), calls_of(seen.get("p1"), name),
                               calls_of(seen.get("p2"), name))
            print("[T386] %-26s %d -> %d (after refresh_widgets) -> %d (after beat_viewport)" % (name, was, now, later))
        print("[T386] the widget side's own count: %d -> %d (after refresh_widgets) -> %d (after beat_viewport)"
              % (refreshes_of(seen.get("w0")), refreshes_of(seen.get("w1")), refreshes_of(seen.get("w2"))))

    def test_a_refresh_that_walks_a_beat_turns_that_criterion_red(self):
        control = orthogonal_problems("the visible window", self.seen.get("orthogonal") or {})
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        seen = self.seen.get("orthogonal") or {}
        #   反证一：把刷新那一段写成"它也踢了一拍"（这一条法则之前的样子）——方向一必须红并点名画面那一格。
        doctored = dict(seen)
        kicked = dict(seen.get("p1") or {})
        for name in (ASSEMBLY, HAND_OVER):
            cell = dict(kicked.get(name) or {})
            cell["calls"] = calls_of(seen.get("p1"), name) + 1
            kicked[name] = cell
        doctored["p1"] = kicked
        problems = orthogonal_problems("a refresh that walked a beat", doctored)
        self.assertTrue(problems, "a refresh that took the picture went green")
        named = "\n".join(problems)
        self.assertIn(ASSEMBLY, named, "the red has to name the cell it judged: %s" % named[:900])
        #   反证二：把 beat_viewport 那一段写成"它顺手刷了一次控件"——方向二必须红并点名控件那一侧的计数。
        doctored = dict(seen)
        refreshed = dict(seen.get("w2") or {})
        refreshed["refreshes"] = refreshes_of(seen.get("w1")) + 1
        doctored["w2"] = refreshed
        problems = orthogonal_problems("a beat_viewport that also refreshed the widgets", doctored)
        self.assertTrue(problems, "a beat_viewport that wrote the widgets went green")
        named = "\n".join(problems)
        self.assertIn("refreshes", named, "the red has to name the widget side's own count: %s" % named[:900])
        print("[T386] counter-proof arms (a refresh that walked a beat / a beat_viewport that wrote the widgets):"
              " red as it must be -- %s" % named[:900])


class TheRealTimePreviewStillWalksTheWorldTest(unittest.TestCase):
    """实时预览那一整段：世界推了几拍，装配与交接也各记几拍，跳过的一拍也没有。"""

    @classmethod
    def setUpClass(cls):
        cls.seen = the_walk()

    def test_every_real_time_beat_carries_the_world_and_assembles_once(self):
        before, after = self.seen["real_time"]
        problems = real_time_problems("the real-time preview", before, after)
        self.assertEqual(problems, [], "\n".join(problems))
        walked = deltas_of(before, after)
        print("[T386] the real-time preview over %d beat(s): %s"
              % (walked[WORLD], dict((name, walked[name]) for name in PHASE_CELLS)))

    def test_a_preview_whose_world_stopped_turns_that_criterion_red(self):
        before, after = self.seen["real_time"]
        control = real_time_problems("the real-time preview", before, after)
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        walked = deltas_of(before, after)
        #   反证：把世界那一格写成"一拍也没推"（导出预览的形状）—— 同一套判定必须红并点名那一格。
        doctored = dict(before)
        doctored[WORLD] = after[WORLD]
        problems = real_time_problems("a real-time preview that pushed nothing", doctored, after)
        self.assertTrue(problems, "a real-time preview that pushed the world not once went green")
        named = "\n".join(problems)
        self.assertIn(WORLD, named, "the red has to name the world cell: %s" % named[:900])
        print("[T386] counter-proof arm (a preview that pushed nothing): red as it must be -- %s" % named[:900])

    def test_playback_walks_the_cursor_on_the_same_clock(self):
        stood_on, widgets, beat_viewport, state = self.seen["playing"]
        problems = playing_problems("the playing window", stood_on, widgets, picture_of(beat_viewport), state)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T386] after play: the cursor walked from frame %r to %r, and the picture stands on %r"
              % (stood_on, state.get("frame"), picture_of(beat_viewport).get("frame")))


class TheHiddenWindowKeepsItsPictureTest(unittest.TestCase):
    """窗口看不见的那一段：画面照样装配、照样交下去，一帧也没上屏。"""

    @classmethod
    def setUpClass(cls):
        cls.window = AWindow("t386-hidden", env={"MMDM_WINDOW_HIDDEN_MS": str(HIDDEN_MS)})
        cls.notes = [line for line in cls.window.port.lines if "WINDOW_HIDDEN_MS" in line]
        cls.window.open_the_session()
        cls.handed_before = int(cls.window.beat_viewport_of_the_window().get("beat_handovers") or 0)
        cls.before = cls.window.cells()
        cls.window.wait_for_the_phase(HAND_OVER, MIN_BEATS)
        cls.after = cls.window.cells()
        cls.handed_after = int(cls.window.beat_viewport_of_the_window().get("beat_handovers") or 0)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "window", None) is not None:
            cls.window.close()

    def test_the_picture_is_assembled_and_handed_over_but_nothing_is_drawn(self):
        #   这一跑的前提是"这扇窗口这一刻真的不在屏幕上"：产品那一行说的是它模拟了那个状态，证据是下面两格
        #   —— 交接照涨，而一帧也没画（看得见的那一扇上这两格是一起涨的）。
        self.assertTrue(self.notes, "this window did not report the outside state it was asked to simulate: %s"
                        % fold("\n".join(self.window.port.lines[-20:])))
        problems = hidden_window_problems("the hidden window", self.before, self.after, self.handed_before,
                                          self.handed_after)
        self.assertEqual(problems, [], "\n".join(problems))
        walked = deltas_of(self.before, self.after)
        print("[T386] while the window was not visible: %s; hand-overs %d -> %d"
              % (dict((name, walked[name]) for name in PHASE_CELLS), self.handed_before, self.handed_after))

    def test_a_window_that_kept_drawing_turns_that_criterion_red(self):
        control = hidden_window_problems("the hidden window", self.before, self.after, self.handed_before,
                                         self.handed_after)
        self.assertEqual(control, [], "the arm this counter-proof doctors is red to begin with: %s"
                         % "\n".join(control))
        #   反证：把上传+画那一格写成"它照旧每拍都在画"（窗口一直被看见时的形状）—— 同一套判定必须红。
        walked = deltas_of(self.before, self.after)
        doctored = dict(self.after)
        doctored[DRAWN] = self.before[DRAWN] + walked[HAND_OVER]
        problems = hidden_window_problems("a hidden window that kept drawing", self.before, doctored,
                                          self.handed_before, self.handed_after)
        self.assertTrue(problems, "a window that drew a frame per beat while it was not visible went green")
        named = "\n".join(problems)
        self.assertIn(DRAWN, named, "the red has to name the drawn cell: %s" % named[:900])
        print("[T386] counter-proof arm (a hidden window that kept drawing): red as it must be -- %s" % named[:900])


if __name__ == "__main__":
    unittest.main(verbosity=2)
