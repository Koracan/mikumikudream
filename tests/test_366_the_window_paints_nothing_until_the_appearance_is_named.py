#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""导出预览与实时预览各自把会话的那一批交出去：前者由调用收尾的跟上，后者由常驻拍自己交出。

票 05 改过这个模块的口径（它原来判的是"没人点名外观之前不装配、不交"那道门，而那道门随本票退休了）：今天
交画面只有一处，开火点在最外层算子调用的判词之后。

三条臂，各是自己的一条窗口进程（同一份夹具）：

  * 分开的两步（导出预览）：打开夹具（一次脚本请求）→ 读控件 → 隔 400 次读数再读一次控件（"没人点名，
    那几格一格都不动"在这里判）→ 点名外观（另一次请求）→ 读控件（那一批的字节在这里读）。
  * 同一步（导出预览）：打开夹具与点名外观写在同一次脚本请求里 → 读控件。
  * 实时预览：不切预览（真窗口的缺省就是实时预览）→ 打开夹具 → 读控件（这一批是常驻拍自己画出来的，
    没有人点名、没有人点视口）→ 用窗口自己的帧号框移动一帧（一条 scrub）→ 读控件 → 再读控件
    （移动之后一拍都不点，画面必须继续刷新）。

导出预览那两条臂读数之后 identity 与 batch_sha256 必须相同：这说明"先读一次还是先读两次"没有换掉窗口
手里那批字节。导出预览里没有常驻拍（resident_world_beat 与 resident_loop_wanted 都写着"只推实时那一种"），
所以"没人动它就一格都不动"在导出预览上是结构事实，不看机器忙闲；实时预览那条臂判的是另一件事：世界推了
就得交，第一笔画也由这一拍自己给出。

判的都不是钟：没有 sleep、没有把时长交给任何超时参数 —— 读的是请求之间那几个格的变化，等的是窗口自己
那两格（常驻拍的交画面计数 beat_handovers 与它自己的节拍计数 time_view.beat_count）往前走，等不到就把最后一次读数
交出去让判据自己说。
  一、导出预览分开的两步那条臂上，开完夹具之后窗口手里就是这一份会话的那一批（instances 至少一份、身份
     合规、批次那一帧就是会话站的那一帧），而且隔着 400 次读数那几格逐位相同：driven_handovers、
     beat_handovers、viewport.identity、viewport.batch_sha256、time_view.beat_count（常驻拍在导出预览里
     没装，它自己那一格不往前走）。尺寸同步那一格（geometry_handovers）可以动：控件改尺寸时要重交的是手里
     那一批，不是新装配。
  二、导出预览里那一次读外观的请求一格都不交（driven_handovers 与 beat_handovers 都不动）：读数什么都不改，
     窗口不为它装配；读完之后窗口手里那一批仍是这一份会话的身份、至少一份实例。
  三、两条导出臂读完之后 identity 与 batch_sha256 逐位相同 —— 那批字节不因"先读了一次"而变。
  四、实时那条臂：窗口开在一份空工程上（instances 0），打开夹具之后没人点名，beat_handovers 自己涨起来，手里
     那一批是这一份会话的身份、一个实例、会话站的那一帧；然后用帧号框移动一帧，再读一次，计数继续涨。
反证（算术那一半）：把同一扇窗口在另一帧上的那一份读数换进"没人动它"那一格，它必须红并点名那个
identity；把"没拿到夹具"的读数（instances 0）交给同一条判定，它必须红；把实时那条"还没画"的读数换进
"画了"那一格，它必须红；把移动之后那一份读数当成"又交了一批"，它必须红。产品级反证（注入把那条旧路放
回来）在 test_367。
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import Port, run_code         # noqa: E402
from door_support import door_script                   # noqa: E402

import tmp_root                                        # noqa: E402

TMP = tmp_root.tmp_dir("t366-nothing-before-the-naming")

#   与 test_110 同一个平台：真显示上这扇窗口真的画，手里那一批才有它自己的那一对像素，
#   交画面那一格的读数才是真窗口的事实（离屏那一壳读的是另一件事）。
DISPLAY_PLATFORM = "windows"
WIDGETS_READ = "import mmdm\nresult = mmdm.invoke_operator('widgets')['data']\n"
STATE_READ = "\nresult = mmdm.invoke_operator('state')['data']\n"
VIEWPORT_CELL = "viewport"
DRIVEN_HANDOVERS_CELL = "driven_handovers"
BEAT_HANDOVERS_CELL = "beat_handovers"
GEOMETRY_CELL = "geometry_handovers"
TIME_VIEW_CELL = "time_view"
BEAT_CELL = "beat_count"
EXPORT = "export"
REAL_TIME = "real-time"
#   导出预览那一条：没人点名的这一截要读到多少次才算数（不读钟、也不睡；那几格在结构上不会动）
EXPORT_READINGS = 400
#   反证那一份读数取自哪一帧（夹具是 0..40）：它只要不是开完夹具时那一帧就是一"另一批字节"。
OTHER_FRAME = 5
#   实时预览那一条等的是窗口自己的计数往前走，等不到就停在这个读数次上（不读钟、也不睡）
REAL_TIME_READINGS = 4000
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
#   这一格是"谁要了画面"那一条路的答案：装配只剩它一个名字（assemble 不再是算子）。
NAME_THE_APPEARANCE = "mmdm.invoke_operator('appearance')['data']"
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+/poses:(?:-|\d+=\d+(?:,\d+=\d+)*)$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def ran(answer):
    return answer.get("status") == "ok"


def state_of(answer):
    block = answer.get("result")
    return block if isinstance(block, dict) else {}


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def as_int(value, fallback):
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else fallback


def opening_the_fixture_in_the_export_preview():
    #   这一声明必须跟在最后一次装载后面：每次装载都把这一格翻回缺省，而真窗口上缺省是实时预览。
    return door_script(MODEL, MOTION) + "mmdm.invoke_operator('set_preview', name=%r)['data']\n" % EXPORT


def driven_handovers_of(widgets):
    return as_int(widgets.get(DRIVEN_HANDOVERS_CELL), -1)


def beat_handovers_of(widgets):
    return as_int(widgets.get(BEAT_HANDOVERS_CELL), -1)


def instances_of(widgets):
    viewport = widgets.get(VIEWPORT_CELL)
    return as_int(viewport.get("instances"), -1) if isinstance(viewport, dict) else -1


def beat_count_of(widgets):
    clock = widgets.get(TIME_VIEW_CELL)
    return as_int(clock.get(BEAT_CELL), -1) if isinstance(clock, dict) else -1


def wait_for_the_next_beat_hand_over(read, previous, settled=None, attempts=REAL_TIME_READINGS):
    """读到常驻拍那一格真的动了一格为止：读几次为界（不读钟、不睡），等不到就把最后一次读数交出去。"""
    reading = read()
    for _ in range(attempts):
        if beat_handovers_of(reading) > beat_handovers_of(previous) and (settled is None or settled(reading)):
            return reading
        reading = read()
    return reading


def the_batch_it_holds_problems(label, widgets, frame):
    problems = []
    viewport = widgets.get(VIEWPORT_CELL)
    if not isinstance(viewport, dict):
        return ["%s: the on-demand reading carries no viewport at all: %s"
                % (label, json.dumps(widgets, sort_keys=True))]
    identity = str(viewport.get("identity") or "")
    if not BATCH_IDENTITY.match(identity):
        problems.append("%s: the viewport holds no batch of its own (identity=%r)" % (label, identity))
    elif not HEX64.match(str(viewport.get("batch_sha256") or "")):
        problems.append("%s: the viewport reading carries no content digest for the batch it holds (%r)"
                        % (label, viewport.get("batch_sha256")))
    if as_int(viewport.get("instances"), 0) < 1:
        problems.append("%s: the batch the window holds carries no instance: %s"
                        % (label, json.dumps(viewport, sort_keys=True)))
    if frame is not None and as_int(viewport.get("frame"), -1) != frame:
        problems.append("%s: the viewport's own scene is frame %s while the session stands at %s"
                        % (label, viewport.get("frame"), frame))
    return problems


def self_painted_problems(label, before, after, frame, readings):
    """没人点名的那两份读数：常驻拍那一格要自己涨起来，手里那一批要是这份会话的。"""
    problems = []
    if beat_handovers_of(before) < 0 or beat_handovers_of(after) < 0:
        return ["%s: one of the two readings carries no beat hand-over count at all (%r vs %r)"
                % (label, before.get(BEAT_HANDOVERS_CELL), after.get(BEAT_HANDOVERS_CELL))]
    if instances_of(before) != 0:
        problems.append("%s: the window held %d instance(s) before the fixture was opened, so the picture the"
                        " beat drew cannot be told from one something else drew: %s"
                        % (label, instances_of(before),
                           json.dumps(before.get(VIEWPORT_CELL) or {}, sort_keys=True)))
    if beat_handovers_of(after) <= beat_handovers_of(before):
        problems.append("%s: the beat's hand-over count did not move over %d reading(s) with nobody naming the"
                        " appearance (%s -> %s, the window's own beat count %s -> %s): the real-time preview"
                        " drew nothing of its own - the picture only appears once something names it or the"
                        " viewport is clicked"
                        % (label, readings, beat_handovers_of(before), beat_handovers_of(after),
                           beat_count_of(before), beat_count_of(after)))
    return problems + the_batch_it_holds_problems(label, after, frame)


def kept_painting_problems(label, after_the_move, later, frame, readings):
    """帧号框移动一帧之后：不点任何东西，交画面那一格还要继续涨，手里那一批要换成移动之后那一帧的。"""
    problems = []
    if beat_handovers_of(after_the_move) < 0 or beat_handovers_of(later) < 0:
        return ["%s: one of the two readings carries no beat hand-over count at all (%r vs %r)"
                % (label, after_the_move.get(BEAT_HANDOVERS_CELL), later.get(BEAT_HANDOVERS_CELL))]
    if beat_handovers_of(later) <= beat_handovers_of(after_the_move):
        problems.append("%s: the beat's hand-over count did not move over %d reading(s) after the frame box moved"
                        " the cursor (%s -> %s, the window's own beat count %s -> %s): the picture stopped until"
                        " something else was clicked"
                        % (label, readings, beat_handovers_of(after_the_move), beat_handovers_of(later),
                           beat_count_of(after_the_move), beat_count_of(later)))
    return problems + the_batch_it_holds_problems(label, later, frame)


def the_session_is_in_the_viewport_problems(label, widgets):
    """票 05 改过这一格：开完夹具之后窗口手里那一批就是这一份会话的（不再是"一位字节都没装配"）。"""
    problems = []
    viewport = widgets.get(VIEWPORT_CELL)
    if not isinstance(viewport, dict):
        return ["%s: the on-demand reading carries no viewport at all: %s"
                % (label, json.dumps(widgets, sort_keys=True))]
    instances = as_int(viewport.get("instances"), -1)
    if instances < 1:
        problems.append("%s: the viewport holds %d instance(s) although the fixture was opened on this window"
                        " (identity=%r): the picture the call handed over is not the session's"
                        % (label, instances, viewport.get("identity")))
    return problems


def nothing_moved_before_the_naming_problems(label, before, after):
    """点名之前的两份读数之间没人点名：两格交画面、那一批的身份与字节、窗口自己的节拍，一格都不许动。"""
    problems = []
    if (driven_handovers_of(before) < 0 or driven_handovers_of(after) < 0 or beat_handovers_of(before) < 0 or
            beat_handovers_of(after) < 0 or beat_count_of(before) < 0 or beat_count_of(after) < 0):
        return ["%s: one of the two readings carries none of the cells this criterion reads"
                " (driven_handovers %r / %r, beat_handovers %r / %r, beat_count %r / %r)"
                % (label, before.get(DRIVEN_HANDOVERS_CELL), after.get(DRIVEN_HANDOVERS_CELL),
                   before.get(BEAT_HANDOVERS_CELL), after.get(BEAT_HANDOVERS_CELL),
                   beat_count_of(before), beat_count_of(after))]
    left = before.get(VIEWPORT_CELL) or {}
    right = after.get(VIEWPORT_CELL) or {}
    for name, was, now in (("the driven hand-over count", driven_handovers_of(before), driven_handovers_of(after)),
                           ("the beat's hand-over count", beat_handovers_of(before), beat_handovers_of(after)),
                           ("the batch the viewport holds", left.get("identity"), right.get("identity")),
                           ("the bytes of that batch", left.get("batch_sha256"), right.get("batch_sha256")),
                           ("the window's own beat count", beat_count_of(before), beat_count_of(after))):
        if was != now:
            problems.append("%s: %s moved from %r to %r over %d reading(s) in which nobody named the appearance:"
                            " the export preview assembled or handed a batch over with nobody asking"
                            % (label, name, was, now, EXPORT_READINGS))
    return problems


def named_batch_problems(label, widgets):
    problems = []
    viewport = widgets.get(VIEWPORT_CELL)
    if not isinstance(viewport, dict):
        return ["%s: the on-demand reading carries no viewport at all: %s"
                % (label, json.dumps(widgets, sort_keys=True))]
    identity = str(viewport.get("identity") or "")
    if not BATCH_IDENTITY.match(identity):
        problems.append("%s: the viewport holds no batch of its own after the appearance was named"
                        " (identity=%r)" % (label, identity))
    if not HEX64.match(str(viewport.get("batch_sha256") or "")):
        problems.append("%s: the viewport reading carries no content digest for the batch it holds (%r)"
                        % (label, viewport.get("batch_sha256")))
    if as_int(viewport.get("instances"), 0) < 1:
        problems.append("%s: the batch the appearance was named for carries no instance: %s"
                        % (label, json.dumps(viewport, sort_keys=True)))
    return problems


def same_batch_problems(label, first, second):
    problems = []
    left = (first.get(VIEWPORT_CELL) or {}) if isinstance(first, dict) else {}
    right = (second.get(VIEWPORT_CELL) or {}) if isinstance(second, dict) else {}
    if not isinstance(left, dict) or not isinstance(right, dict):
        return ["%s: one of the two arms carries no viewport reading at all: %r vs %r" % (label, first, second)]
    if str(left.get("identity") or "") != str(right.get("identity") or ""):
        problems.append("%s: the two arms hold two different batches after naming the appearance"
                        " (%r vs %r): the batch that gets drawn depends on whether the window sat empty first"
                        % (label, left.get("identity"), right.get("identity")))
    if str(left.get("batch_sha256") or "") != str(right.get("batch_sha256") or ""):
        problems.append("%s: the two arms hold the same identity but not the same bytes (%r vs %r): naming the"
                        " appearance has to hand over the same batch either way"
                        % (label, left.get("batch_sha256"), right.get("batch_sha256")))
    return problems


class TheWindowPaintsNothingBeforeTheNamingTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.split_arm = Port(label="t366-split", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        cls.one_step_arm = Port(label="t366-one-step", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        for port, name in ((cls.split_arm, "the arm that opens the fixture first"),
                           (cls.one_step_arm, "the arm that names the appearance in the same request")):
            if port.port is None:
                raise AssertionError("%s opened no control port at all: %s" % (name, fold("\n".join(port.lines))))
        cls.script(cls.split_arm, opening_the_fixture_in_the_export_preview())
        cls.before_anything = cls.widgets(cls.split_arm)
        #   没人点名的那一截：读 EXPORT_READINGS 次，那几格一格都不该动（导出预览里没有常驻拍）
        cls.still_nothing = cls.read_it_out(cls.split_arm)
        cls.script(cls.split_arm, NAME_THE_APPEARANCE + "\n")
        cls.after_the_naming = cls.widgets(cls.split_arm)
        cls.script(cls.one_step_arm, opening_the_fixture_in_the_export_preview() + NAME_THE_APPEARANCE + "\n")
        cls.one_step_after = cls.widgets(cls.one_step_arm)
        #   同一扇窗口在另一帧上的那一份读数：反证用的坏法由产品自己的两份真读数拼出来（这一份 + 开完夹具的
        #   那一份），不是本文件凭空造的字符串。
        cls.script(cls.split_arm, "mmdm.invoke_operator('set_frame', frame=%d)['data']\n" % OTHER_FRAME)
        cls.other_frame = cls.widgets(cls.split_arm)
        for label, widgets in (("the split arm, before the naming", cls.before_anything),
                               ("the split arm, %d readings later" % EXPORT_READINGS, cls.still_nothing),
                               ("the split arm, after the naming", cls.after_the_naming),
                               ("the one-request arm", cls.one_step_after)):
            print("[T366] %s: viewport=%s driven_handovers=%s beat_handovers=%s geometry_handovers=%s beats=%s"
                  % (label, json.dumps(widgets.get(VIEWPORT_CELL) or {}, sort_keys=True),
                     widgets.get(DRIVEN_HANDOVERS_CELL), widgets.get(BEAT_HANDOVERS_CELL),
                     widgets.get(GEOMETRY_CELL), beat_count_of(widgets)))

        #   第三条臂不问预览：真窗口的缺省就是实时预览，而"没人点名它自己画"只在实时预览上成立。
        #   这一条窗口跑过的脚本只有开场那一次装载与下面的帧号框：没有 appearance、没有 screenshot、
        #   没有一次点视口。
        cls.real_time_arm = Port(label="t366-real-time", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        if cls.real_time_arm.port is None:
            raise AssertionError("the real-time arm opened no control port at all: %s"
                                 % fold("\n".join(cls.real_time_arm.lines)))
        cls.real_time_before = cls.widgets(cls.real_time_arm)
        cls.real_time_door = cls.script(cls.real_time_arm, door_script(MODEL, MOTION))
        cls.real_time_state = state_of(cls.real_time_door)
        cls.real_time_painted = wait_for_the_next_beat_hand_over(
            lambda: cls.widgets(cls.real_time_arm), cls.real_time_before,
            settled=lambda widgets: instances_of(widgets) >= 1)
        start = as_int(cls.real_time_state.get("start_frame"), -1)
        end = as_int(cls.real_time_state.get("end_frame"), -2)
        standing = as_int(cls.real_time_state.get("frame"), -3)
        cls.real_time_wanted = end if end != standing else start
        if cls.real_time_wanted == standing or cls.real_time_wanted < 0:
            raise AssertionError("the fixture has no second frame to move to (start=%r end=%r standing=%r)"
                                 % (start, end, standing))
        cls.real_time_move = cls.script(
            cls.real_time_arm, "mmdm.invoke_operator('time_frame', text=%r)['data']" % str(cls.real_time_wanted))
        cls.real_time_after_the_move = cls.widgets(cls.real_time_arm)
        cls.real_time_kept_painting = wait_for_the_next_beat_hand_over(
            lambda: cls.widgets(cls.real_time_arm), cls.real_time_after_the_move)
        for label, widgets in (("the real-time arm, before anything", cls.real_time_before),
                               ("the real-time arm, painted with nobody naming", cls.real_time_painted),
                               ("the real-time arm, right after the frame box moved it to %s"
                                % cls.real_time_wanted, cls.real_time_after_the_move),
                               ("the real-time arm, one reading later", cls.real_time_kept_painting)):
            print("[T366] %s: viewport=%s driven_handovers=%s beat_handovers=%s beats=%s"
                  % (label, json.dumps(widgets.get(VIEWPORT_CELL) or {}, sort_keys=True),
                     driven_handovers_of(widgets), beat_handovers_of(widgets), beat_count_of(widgets)))

    @classmethod
    def tearDownClass(cls):
        for port in (getattr(cls, "split_arm", None), getattr(cls, "one_step_arm", None),
                     getattr(cls, "real_time_arm", None)):
            if port is not None:
                port.close()

    @classmethod
    def script(cls, port, code):
        answer = run_code(port.port, "import mmdm\n" + code + STATE_READ)
        if not ran(answer):
            raise AssertionError("a script did not run on this window: %s" % fold(json.dumps(answer)))
        return answer

    @classmethod
    def widgets(cls, port):
        block = run_code(port.port, WIDGETS_READ).get("result")
        return block if isinstance(block, dict) else {}

    @classmethod
    def read_it_out(cls, port):
        reading = cls.widgets(port)
        for _ in range(EXPORT_READINGS):
            reading = cls.widgets(port)
        return reading

    def test_the_window_holds_the_sessions_own_batch_and_nothing_moves_it(self):
        print("[T366] the window after the fixture was opened: viewport=%s driven_handovers=%s"
              " beat_handovers=%s beats=%s"
              % (json.dumps(self.before_anything.get(VIEWPORT_CELL) or {}, sort_keys=True),
                 driven_handovers_of(self.before_anything), beat_handovers_of(self.before_anything),
                 beat_count_of(self.before_anything)))
        problems = the_session_is_in_the_viewport_problems("the window the fixture was opened on",
                                                           self.before_anything)
        problems += the_session_is_in_the_viewport_problems(
            "the same window %d readings later" % EXPORT_READINGS, self.still_nothing)
        problems += nothing_moved_before_the_naming_problems("the export preview before the naming",
                                                             self.before_anything, self.still_nothing)
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证（算术那一半）：把"下一帧的那一批"换进这一格，这条判定必须红并点名那个身份；坏法由产品自己
        #   的两份真读数拼出来（同一扇窗口在另一帧上的那一份 + 开完夹具的那一份）。
        control = nothing_moved_before_the_naming_problems("the control arm", self.before_anything,
                                                           self.still_nothing)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        painted = dict(self.still_nothing)
        painted[VIEWPORT_CELL] = dict(self.other_frame.get(VIEWPORT_CELL) or {})
        painted[DRIVEN_HANDOVERS_CELL] = driven_handovers_of(self.other_frame)
        painted[BEAT_HANDOVERS_CELL] = beat_handovers_of(self.other_frame)
        problems = nothing_moved_before_the_naming_problems("a window that painted while nobody asked it to",
                                                            painted, self.still_nothing)
        self.assertTrue(problems, "two readings that name two different batches are still judged as 'nothing"
                                  " moved' => this criterion spins on nothing")
        self.assertIn(str((self.other_frame.get(VIEWPORT_CELL) or {}).get("identity")), "\n".join(problems))
        starved = dict(self.still_nothing)
        starved[VIEWPORT_CELL] = dict(self.still_nothing.get(VIEWPORT_CELL) or {})
        starved[VIEWPORT_CELL]["instances"] = 0
        problems = the_session_is_in_the_viewport_problems("a window that never got the fixture", starved)
        self.assertTrue(problems, "a window holding no instance is still judged as fine => this criterion"
                                  " spins on nothing")
        self.assertIn("instances", " ".join(problems))

    def test_a_reading_hands_nothing_over_and_names_the_batch_the_window_holds(self):
        #   票 05：交画面只剩一处（最外层算子调用收尾的跟上），读数什么都不改 —— 窗口不为它装配、不为它交。
        before = driven_handovers_of(self.still_nothing)
        after = driven_handovers_of(self.after_the_naming)
        self.assertEqual(after - before, 0,
                         "the reading that asked for the appearance moved the driven hand-over count by %d (it"
                         " was %s, it is %s): a request that changed nothing asks the window for nothing"
                         % (after - before, before, after))
        #   这一条臂没有常驻拍（导出预览），所以"一格都不动"对两格都成立。
        self.assertEqual(beat_handovers_of(self.still_nothing), beat_handovers_of(self.after_the_naming),
                         "the reading that asked for the appearance moved the beat's hand-over count (%s -> %s)"
                         % (beat_handovers_of(self.still_nothing), beat_handovers_of(self.after_the_naming)))
        problems = named_batch_problems("the window after the appearance was read", self.after_the_naming)
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证（算术那一半）：把那一格写成"这个读数交过一次"，同一条判定必须红并点名那两个数。
        handed = dict(self.after_the_naming)
        handed[DRIVEN_HANDOVERS_CELL] = after + 1
        problems = []
        if driven_handovers_of(handed) - before != 0:
            problems.append("the reading moved the driven hand-over count by %d (%s -> %s)"
                            % (driven_handovers_of(handed) - before, before, driven_handovers_of(handed)))
        self.assertTrue(problems, "a reading that handed the batch over is still judged as fine => this"
                                  " criterion spins on nothing")
        self.assertIn(str(after + 1), " ".join(problems))

    def test_the_named_batch_is_the_same_bytes_whether_the_window_sat_empty_or_not(self):
        problems = same_batch_problems("the two arms", self.after_the_naming, self.one_step_after)
        self.assertEqual(problems, [], "\n".join(problems))
        problems = named_batch_problems("the arm that named the appearance in the same request",
                                        self.one_step_after)
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证（算术那一半）：把一条臂换成另一份会话的那一批，这条判定必须红并点名两份摘要。
        other = dict(self.one_step_after)
        other[VIEWPORT_CELL] = dict(self.one_step_after.get(VIEWPORT_CELL) or {})
        other[VIEWPORT_CELL]["batch_sha256"] = "0" * 64
        problems = same_batch_problems("the control arm", self.after_the_naming, other)
        self.assertTrue(problems, "two arms holding different bytes are still judged as fine => this criterion"
                                  " spins on nothing")
        self.assertIn("0" * 64, "\n".join(problems))

    def test_the_real_time_preview_paints_itself_with_nobody_naming_it(self):
        print("[T366] the real-time arm: the window before anything %s beat_handovers=%s; after the fixture"
              " was opened with nobody naming it %s beat_handovers=%s (its own beat count %s -> %s)"
              % (json.dumps(self.real_time_before.get(VIEWPORT_CELL) or {}, sort_keys=True),
                 beat_handovers_of(self.real_time_before),
                 json.dumps(self.real_time_painted.get(VIEWPORT_CELL) or {}, sort_keys=True),
                 beat_handovers_of(self.real_time_painted),
                 beat_count_of(self.real_time_before), beat_count_of(self.real_time_painted)))
        self.assertEqual(str(self.real_time_state.get("preview")), REAL_TIME,
                         "this arm is not reading the real-time preview, so the resident beat is not the thing"
                         " that draws here: %s" % fold(json.dumps(self.real_time_state, sort_keys=True)))
        painted = self.real_time_painted.get(VIEWPORT_CELL) or {}
        problems = self_painted_problems("the real-time preview nobody named", self.real_time_before,
                                         self.real_time_painted, as_int(painted.get("frame"), -1),
                                         REAL_TIME_READINGS)
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证（算术那一半）：把"还什么都没画"的那一份读数换进"画了"那一格，这条判定必须红并点名两个数。
        control = self_painted_problems("the control arm", self.real_time_before, self.real_time_painted,
                                        as_int(painted.get("frame"), -1), REAL_TIME_READINGS)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        frozen = self_painted_problems("a preview that drew nothing of its own", self.real_time_before,
                                       self.real_time_before, as_int(painted.get("frame"), -1),
                                       REAL_TIME_READINGS)
        self.assertTrue(frozen, "a window that handed nothing over while nobody named it is still judged as"
                                " fine => this criterion spins on nothing")
        self.assertIn(str(beat_handovers_of(self.real_time_before)), "\n".join(frozen))
        self.assertIn("beat count", "\n".join(frozen))

    def test_the_real_time_preview_keeps_painting_after_the_frame_box_moves(self):
        self.assertTrue(ran(self.real_time_move),
                        "the frame box did not take frame %s, so the frame never moved: %s"
                        % (self.real_time_wanted, fold(json.dumps(self.real_time_move))))
        after_the_move = self.real_time_after_the_move.get(VIEWPORT_CELL) or {}
        print("[T366] the frame box moved the cursor to %s: viewport=%s beat_handovers=%s, one reading later"
              " viewport=%s beat_handovers=%s"
              % (self.real_time_wanted, json.dumps(after_the_move, sort_keys=True),
                 beat_handovers_of(self.real_time_after_the_move),
                 json.dumps(self.real_time_kept_painting.get(VIEWPORT_CELL) or {}, sort_keys=True),
                 beat_handovers_of(self.real_time_kept_painting)))
        #   这一帧的画面是那一次 scrub 交出来的：帧号框给了这一帧，手里那一批就得是这一帧的。
        problems = the_batch_it_holds_problems("the picture the frame box handed over",
                                               self.real_time_after_the_move, self.real_time_wanted)
        self.assertEqual(problems, [], "\n".join(problems))
        #   然后一拍都不点：世界推了就得交，交画面那一格继续涨。
        problems = kept_painting_problems("the real-time preview after the frame box moved",
                                          self.real_time_after_the_move, self.real_time_kept_painting,
                                          self.real_time_wanted, REAL_TIME_READINGS)
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证（算术那一半）：把移动之后那一份读数当成"又交了一批"，这条判定必须红并点名那个数。
        control = kept_painting_problems("the control arm", self.real_time_after_the_move,
                                         self.real_time_kept_painting, self.real_time_wanted,
                                         REAL_TIME_READINGS)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        stopped = kept_painting_problems("a preview that stopped with the frame box", self.real_time_after_the_move,
                                         self.real_time_after_the_move, self.real_time_wanted,
                                         REAL_TIME_READINGS)
        self.assertTrue(stopped, "a window that stopped handing over after the cursor moved is still judged as"
                                 " fine => this criterion spins on nothing")
        self.assertIn(str(beat_handovers_of(self.real_time_after_the_move)), "\n".join(stopped))


if __name__ == "__main__":
    unittest.main(verbosity=2)
