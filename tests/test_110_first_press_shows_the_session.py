#!/usr/bin/env python3
"""票 09 削过：原来九条，其中两条只做反证（"拍到一扇没人交接过的窗口"、"被交接两次 + 两帧同一张图"）。
正控与它的反证是同一个单位，所以把它们并进各自的正控里；今天七条各判一件产品事实。

票 05 改过两条臂的口径（它们原来判的是"没人点名就没有画面"这道门，而那道门随本票退休了）：

  * "打开夹具之后窗口手里是这一份会话的那一批、而且没人动的时候那几格一格都不动"：导出预览里没有常驻拍，
    交画面的只有会话调用收尾的那一处，所以隔着 400 次读数（那些都是读数，什么都不改）那几格逐位相同是结构
    事实。原来判 instances 是 0（没人点名就一个字节都没装配），今天那两格是"这批字节属于这一份会话"
    （instances 至少一份、批次身份合规、批次那一帧就是会话站的那一帧）。
  * "一次换帧恰好交一次画面、一次按快门一次都不交"：快门是读数，窗口不为读数装配；而换帧那条算子收尾的
    跟上是这一次调用唯一的交画面。原来那条判的是"一次点名恰好交一次"。
"""
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import os
import platform
import re
import struct
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_92_control_port import Port                 # noqa: E402
from control_port_support import run_code             # noqa: E402
from door_support import door_script                  # noqa: E402

import hashing                                        # noqa: E402
import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t110-first-press")

# 截图的像素只有真窗口才有：offscreen 的空壳没有像素，那条命令按缺窗口具名拒绝
DISPLAY_PLATFORM = "windows"
WIDGETS_READ = "import mmdm\nresult = mmdm.invoke_operator('widgets')['data']\n"
STATE_READ = "\nresult = mmdm.invoke_operator('state')['data']\n"
VIEWPORT_CELL = "viewport"
DRIVEN_HANDOVERS_CELL = "driven_handovers"
BEAT_HANDOVERS_CELL = "beat_handovers"
# 装载的同一条请求里把这一格声明成导出预览：实时预览下世界每按一次节拍就交给窗口一次，判据的前提就没了
EXPORT = "export"
REAL_TIME = "real-time"
BEAT_SAMPLES = 5
# 那一截"没人点名"读多少次（不读钟、不睡：导出预览里没有常驻拍，那几格在结构上不会动）
EXPORT_READINGS = 400
TIME_VIEW_CELL = "time_view"
BEAT_CELL = "beat_count"
# 等的是窗口自报的移交计数真的动了，不睡固定秒数


SCREENSHOT_COMMAND = "screenshot"
PRESS_MARKER = "SHOT"
PRESS_SCRIPT = ("import json\n"
                "import mmdm\n"
                "print('%s', json.dumps(mmdm.invoke_operator('%s', path=%%r)['data'], sort_keys=True))\n"
                % (PRESS_MARKER, SCREENSHOT_COMMAND))
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
STAND_FRAME = 40
OTHER_FRAME = 0
HEX64 = re.compile(r"^[0-9a-f]{64}$")
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/pose:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+/poses:(?:-|\d+=\d+(?:,\d+=\d+)*)$")
PNG_MAGIC = bytes([137, 80, 78, 71, 13, 10, 26, 10])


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


def png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != PNG_MAGIC or head[12:16] != b"IHDR":
        raise AssertionError("%s is not a PNG (first bytes: %r)" % (path, head[:16]))
    return struct.unpack(">II", head[16:24])


def press_problems(label, press):
    problems = []
    reported = press.get("reported") or {}
    if not reported:
        return ["%s: the operator answered no object at all (%s)"
                % (label, fold(json.dumps(press.get("answer") or {})))]
    path = press["path"]
    if not os.path.isfile(path):
        return ["%s: the press answered %r and wrote nothing to %s (%s)"
                % (label, (press.get("answer") or {}).get("status"), path,
                   fold(json.dumps(reported, sort_keys=True)))]
    on_disk = press.get("on_disk") or hashing.sha256_file(path)
    if reported.get("sha256") != on_disk:
        problems.append("%s: the answer reports sha256 %r while the bytes on disk are %r (%s)"
                        % (label, reported.get("sha256"), on_disk, os.path.basename(path)))
    size = os.path.getsize(path)
    if int(reported.get("bytes") or -1) != size:
        problems.append("%s: the answer reports %r bytes while the file is %d bytes"
                        % (label, reported.get("bytes"), size))
    if (int(reported.get("width") or 0), int(reported.get("height") or 0)) != png_size(path):
        problems.append("%s: the answer reports %rx%r while that PNG is %dx%d"
                        % (label, reported.get("width"), reported.get("height"), *png_size(path)))
    return problems


def same_bytes_problems(label, first, second):
    problems = []
    left = str((first.get("reported") or {}).get("sha256") or "")
    right = str((second.get("reported") or {}).get("sha256") or "")
    if not left or not right:
        return ["%s: one of the two presses reports no sha256 at all (%r vs %r)"
                % (label, left, right)]
    if left != right:
        problems.append("%s: the first press wrote %s and a second press in the same state wrote %s"
                        " (%s vs %s): the first picture is not the session's state as it stands now"
                        % (label, left, right, os.path.basename(first["path"]),
                           os.path.basename(second["path"])))
    disk_left = str(first.get("on_disk") or "")
    disk_right = str(second.get("on_disk") or "")
    if disk_left and disk_right and disk_left != disk_right:
        problems.append("%s: the two files on disk differ as well (%s vs %s)"
                        % (label, disk_left, disk_right))
    return problems


def batch_matches_pixels_problems(label, viewport):
    if not isinstance(viewport, dict):
        return ["%s: the on-demand reading carries no viewport at all: %r" % (label, viewport)]
    pixels = (as_int(viewport.get("pixel_width"), -1), as_int(viewport.get("pixel_height"), -1))
    batch = (as_int(viewport.get("batch_width"), -1), as_int(viewport.get("batch_height"), -1))
    if min(pixels) <= 0:
        return ["%s: the viewport reports no pixels of its own (%dx%d), so nothing can be judged here: %s"
                % (label, pixels[0], pixels[1], json.dumps(viewport, sort_keys=True))]
    if pixels != batch:
        return ["%s: the batch the viewport holds was assembled for %dx%d while the widget's own pixels are"
                " %dx%d: the projection it will be drawn with belongs to another width/height ratio"
                % (label, batch[0], batch[1], pixels[0], pixels[1])]
    return []


def frame_dependence_problems(label, first, other):
    if (first.get("reported") or {}).get("sha256") != (other.get("reported") or {}).get("sha256"):
        return []
    return ["%s: the two frames wrote the same bytes (%s): the picture does not follow the frame the"
            " session stands on" % (label, (first.get("reported") or {}).get("sha256"))]


def handover_problems(label, before, after, wanted):
    moved = int(after.get(DRIVEN_HANDOVERS_CELL) or 0) - int(before.get(DRIVEN_HANDOVERS_CELL) or 0)
    if moved == wanted:
        return []
    return ["%s: the driven hand-over count moved by %d over %d naming request(s) (expected %d): %s -> %s"
            % (label, moved, wanted, wanted, before.get(DRIVEN_HANDOVERS_CELL),
               after.get(DRIVEN_HANDOVERS_CELL))]


def window_standing_problems(label, widgets, state):
    problems = []
    viewport = widgets.get(VIEWPORT_CELL)
    if not isinstance(viewport, dict):
        return ["%s: the on-demand reading carries no viewport at all: %s"
                % (label, json.dumps(widgets, sort_keys=True))]
    identity = str(viewport.get("identity") or "")
    if not BATCH_IDENTITY.match(identity):
        problems.append("%s: the viewport holds no scene of its own (identity=%r)"
                        % (label, viewport.get("identity")))
    elif not HEX64.match(str(viewport.get("batch_sha256") or "")):
        problems.append("%s: the viewport reading carries no content digest for the batch it holds (%r)"
                        % (label, viewport.get("batch_sha256")))
    else:
        if int(viewport.get("instances") or 0) < 1:
            problems.append("%s: the scene the viewport holds has no instance in it: %s"
                            % (label, json.dumps(viewport)))
        if as_int(viewport.get("frame"), -1) != as_int(state.get("frame"), -2):
            problems.append("%s: the viewport's own scene is frame %s while the session stands at %s"
                            % (label, viewport.get("frame"), state.get("frame")))
    return problems


class TheFirstPressShowsTheSessionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t110-first-press", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        # 这一声明必须跟在最后一次装载后面：每次装载都把这一格翻回缺省，而真窗口上缺省就是实时预览
        cls.opening = cls.run_script(door_script(MODEL, MOTION)
                                     + "mmdm.invoke_operator('set_preview', name=%r)['data']" % EXPORT)
        if not ran(cls.opening):
            raise AssertionError("opening the fixture in the export preview did not run: %s"
                                 % fold(json.dumps(cls.opening)))
        cls.before_anything = cls.widgets()
        # 没人点名的那一截：读 EXPORT_READINGS 次，那几格一格都不该动（导出预览里没有常驻拍）
        cls.still_nothing = cls.read_it_out()
        cls.presses = [cls.press_of("frame 40", STAND_FRAME, "at-40"),
                       cls.press_of("frame 0", OTHER_FRAME, "at-0")]

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()


    @classmethod
    def run_script(cls, code):
        return run_code(cls.port.port, "import mmdm\n" + code + STATE_READ)

    @classmethod
    def widgets(cls):
        block = run_code(cls.port.port, WIDGETS_READ).get("result")
        return block if isinstance(block, dict) else {}

    @classmethod
    def read_it_out(cls):
        reading = cls.widgets()
        for _ in range(EXPORT_READINGS):
            reading = cls.widgets()
        return reading

    @classmethod
    def standing_after_the_press(cls, attempts=40):
        #   一次按压之后窗口手里那一批字节是在它自己的节拍上装出来的：读到的是"它已经装好了"，不是"按下的那一瞬间"。
        #   所以这里按**读几次**等到那一批里有模型（不读钟、不睡），等不到就把最后一次读数交出去让判据自己说。
        reading = cls.widgets()
        for _ in range(attempts):
            viewport = reading.get(VIEWPORT_CELL) or {}
            if int(viewport.get("instances") or 0) >= 1:
                return reading
            reading = cls.widgets()
        print("[T110] the press left the window holding no model after %d readings: %s"
              % (attempts, json.dumps((reading.get(VIEWPORT_CELL) or {}), sort_keys=True)))
        return reading

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("stdout") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s"
                             % (marker, fold(json.dumps(answer))))

    @classmethod
    def press(cls, path):
        if os.path.isfile(path):
            os.remove(path)
        answer = cls.run_script(PRESS_SCRIPT % path)
        reported = cls.printed(answer, PRESS_MARKER)
        record = {"path": path, "answer": answer, "reported": reported,
                  "state": state_of(answer)}
        record["on_disk"] = hashing.sha256_file(path) if os.path.isfile(path) else ""
        print("[T110] press %-16s reported sha256=%s bytes=%-7s %sx%s; on disk sha256=%s (%s bytes)"
              % (os.path.basename(path), reported.get("sha256"), reported.get("bytes"),
                 reported.get("width"), reported.get("height"), record["on_disk"],
                 os.path.getsize(path) if os.path.isfile(path) else -1))
        return record

    @classmethod
    def press_of(cls, label, frame, stem):
        before_the_move = cls.widgets()
        moved = cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % frame)
        if not ran(moved):
            raise AssertionError("the cursor move to frame %d did not run: %s"
                                 % (frame, fold(json.dumps(moved))))
        before = cls.widgets()
        first = cls.press(os.path.join(TMP, stem + "-first.png"))
        after_the_first = cls.standing_after_the_press()
        second = cls.press(os.path.join(TMP, stem + "-second.png"))
        after_the_second = cls.widgets()
        record = {"label": label, "frame": frame, "moved": state_of(moved), "before_the_move": before_the_move,
                  "before": before, "first": first, "after_the_first": after_the_first,
                  "second": second, "after_the_second": after_the_second}
        print("[T110] cursor -> frame %-3s session says frame=%s end_frame=%s; driven_handovers %s -> %s -> %s"
              % (frame, record["moved"].get("frame"), record["moved"].get("end_frame"),
                 before.get(DRIVEN_HANDOVERS_CELL), after_the_first.get(DRIVEN_HANDOVERS_CELL),
                 after_the_second.get(DRIVEN_HANDOVERS_CELL)))
        print("[T110]   viewport before the first press: %s"
              % json.dumps((before.get(VIEWPORT_CELL) or {}), sort_keys=True))
        print("[T110]   viewport after the first press:  %s"
              % json.dumps((after_the_first.get(VIEWPORT_CELL) or {}), sort_keys=True))
        return record


    def test_the_resident_beat_keeps_handing_over_new_bytes(self):
        switched = self.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        self.assertTrue(ran(switched), "switching this window to the real-time preview did not"
                                            " run: %s" % fold(json.dumps(switched)))
        # 点名取外观会顺手把世界带到游标那一帧上
        handover = self.run_script("mmdm.invoke_operator('appearance')['data']")
        self.assertTrue(ran(handover), "naming the appearance did not run: %s"
                                       % fold(json.dumps(handover)))
        state = state_of(switched)
        self.assertEqual(state.get("preview"), REAL_TIME,
                         "this window did not end up in the real-time preview, so the resident beat is"
                         " not the thing being read here: %s" % fold(json.dumps(state, sort_keys=True)))
        readings = []
        while len(readings) < BEAT_SAMPLES:
            block = self.widgets()
            viewport = block.get(VIEWPORT_CELL) or {}
            problems = window_standing_problems("the resident beat, reading %d" % len(readings), block, state)
            self.assertEqual(problems, [], "\n".join(problems))
            readings.append({"beat_handovers": block.get(BEAT_HANDOVERS_CELL),
                             "frame": viewport.get("frame"),
                             "identity": viewport.get("identity"),
                             "batch_sha256": viewport.get("batch_sha256")})
            if len(readings) < BEAT_SAMPLES:
                previous = int(readings[-1]["beat_handovers"] or 0)
                while int(self.widgets().get(BEAT_HANDOVERS_CELL) or 0) <= previous:
                    pass
        for reading in readings:
            print("[T110] resident beat: beat_handovers=%s frame=%s batch_sha256=%s"
                  % (reading["beat_handovers"], reading["frame"], reading["batch_sha256"]))
        digests = [str(reading["batch_sha256"]) for reading in readings]
        handed = int(readings[-1]["beat_handovers"] or 0) - int(readings[0]["beat_handovers"] or 0)
        self.assertGreater(handed, 0, "the resident beat did not hand the session over once while this"
                                      " window sat in the real-time preview: %s" % json.dumps(readings))
        self.assertGreater(len(set(digests)), 1,
                           "the window held one and the same batch of bytes through %d resident beats"
                           " (%s): the picture is frozen, so the hand-over compared something that never"
                           " moves (a constant identity would read exactly like this)"
                           % (handed, json.dumps(readings)))

    def test_the_window_holds_the_sessions_own_batch_and_nothing_moves_it(self):
        print("[T110] the premise: %s, %s cpu(s), a %s window, the pendulum fixture, the %s preview"
              % (platform.platform(), os.cpu_count(), DISPLAY_PLATFORM, EXPORT))
        self.assertEqual(self.presses[0]["first"]["state"].get("preview"), EXPORT,
                         "this window is not reading the export preview, so the world would keep handing"
                         " itself over between the two presses: %s"
                         % json.dumps(self.presses[0]["first"]["state"], sort_keys=True))
        start = self.before_anything
        later = self.still_nothing
        state = state_of(self.opening)
        print("[T110] the on-demand reading after the fixture was opened: %s" % json.dumps(start, sort_keys=True))
        print("[T110] %d readings later, with no call in between: %s" % (EXPORT_READINGS,
                                                                         json.dumps(later, sort_keys=True)))
        for label, reading in (("after the fixture was opened", start),
                               ("%d readings later" % EXPORT_READINGS, later)):
            problems = window_standing_problems(label, reading, state)
            self.assertEqual(problems, [], "\n".join(problems))
        #   反证：同一张判定换成"没人把这一份夹具交给这扇窗口"（instances 0）与"另一帧的那一批"（帧对不
        #   上会话），它必须各红一次并点名那一格。
        empty = json.loads(json.dumps(start))
        empty[VIEWPORT_CELL]["instances"] = 0
        problems = window_standing_problems("a window the fixture was never handed to", empty, state)
        self.assertTrue(problems, "a window holding no instance of the fixture is still judged as fine =>"
                                  " this criterion spins on nothing")
        self.assertIn("instances", " ".join(problems))
        other_frame = json.loads(json.dumps(start))
        other_frame[VIEWPORT_CELL]["frame"] = as_int(state.get("frame"), 0) + 1
        problems = window_standing_problems("a batch of another frame", other_frame, state)
        self.assertTrue(problems, "a batch whose frame is not the session's frame is still judged as fine"
                                  " => this criterion spins on nothing")
        self.assertIn(str(other_frame[VIEWPORT_CELL]["frame"]), " ".join(problems))
        #   没人动它的时候那几格一格都不许动：导出预览没有常驻拍。
        for name, was, now in (("driven_handovers", start.get(DRIVEN_HANDOVERS_CELL),
                                 later.get(DRIVEN_HANDOVERS_CELL)),
                               ("beat_handovers", start.get(BEAT_HANDOVERS_CELL), later.get(BEAT_HANDOVERS_CELL)),
                               ("identity", (start.get(VIEWPORT_CELL) or {}).get("identity"),
                                (later.get(VIEWPORT_CELL) or {}).get("identity")),
                               ("batch_sha256", (start.get(VIEWPORT_CELL) or {}).get("batch_sha256"),
                                (later.get(VIEWPORT_CELL) or {}).get("batch_sha256")),
                               ("the window's own beat count",
                                (start.get(TIME_VIEW_CELL) or {}).get(BEAT_CELL),
                                (later.get(TIME_VIEW_CELL) or {}).get(BEAT_CELL))):
            self.assertEqual(was, now,
                             "%s moved from %r to %r over %d readings in which nobody named the appearance:"
                             " the export preview assembled or handed a batch over with nobody asking"
                             % (name, was, now, EXPORT_READINGS))
        problems = window_standing_problems("the first press on frame 40",
                                            self.presses[0]["after_the_first"],
                                            self.presses[0]["first"]["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_first_press_after_a_cursor_move_writes_the_sessions_own_state(self):
        problems = []
        for record in self.presses:
            label = "the first press after the cursor moved to %s" % record["label"]
            problems += same_bytes_problems(label, record["first"], record["second"])
            self.assertEqual(as_int(record["first"]["state"].get("frame"), -1), record["frame"],
                             "%s: the request ran while the session stood on frame %r, not %r"
                             % (label, record["first"]["state"].get("frame"), record["frame"]))
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证：把第一次那一份读数换成"拍到一扇没人交接过的窗口"，这条判定必须红并点名两份摘要。
        record = self.presses[0]
        control = same_bytes_problems("the first press after the cursor moved to %s" % record["label"],
                                      record["first"], record["second"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        stale = dict(record["first"])
        stale["reported"] = dict(record["first"]["reported"])
        stale["reported"]["sha256"] = "0" * 64
        problems = same_bytes_problems("the first press after the cursor moved to %s" % record["label"],
                                       stale, record["second"])
        self.assertTrue(problems, "a first press that photographed a window nobody had handed the"
                                  " session to is still judged as fine => this criterion spins on"
                                  " nothing")
        self.assertIn("0" * 64, "\n".join(problems))
        self.assertIn(str(record["second"]["reported"].get("sha256")), "\n".join(problems))

    def test_the_picture_follows_the_frame_the_cursor_moved_to(self):
        first = self.presses[0]["first"]
        other = self.presses[1]["first"]
        print("[T110] frame %d wrote %s (%s bytes); frame %d wrote %s (%s bytes)"
              % (STAND_FRAME, first["reported"].get("sha256"),
                 os.path.getsize(first["path"]) if os.path.isfile(first["path"]) else -1,
                 OTHER_FRAME, other["reported"].get("sha256"),
                 os.path.getsize(other["path"]) if os.path.isfile(other["path"]) else -1))
        problems = frame_dependence_problems("the first press on frame %d against frame %d"
                                            % (STAND_FRAME, OTHER_FRAME), first, other)
        for record in self.presses:
            size = os.path.getsize(record["first"]["path"]) if os.path.isfile(record["first"]["path"]) else 0
            if size <= 0:
                problems.append("the press on %s wrote an empty file" % record["label"])
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证：两帧拍到同一张图（把第二份读数换成第一份），这条判定必须红。
        frozen = dict(self.presses[1]["first"])
        frozen["reported"] = dict(first["reported"])
        problems = frame_dependence_problems("the first press on frame %d against frame %d"
                                            % (STAND_FRAME, OTHER_FRAME), first, frozen)
        self.assertTrue(problems, "two frames that wrote the same picture are still judged as fine =>"
                                  " that criterion spins on nothing")
        self.assertEqual(frame_dependence_problems("the control arm", first,
                                                   self.presses[1]["first"]), [])

    def test_every_press_reports_the_bytes_it_wrote_and_they_come_from_a_real_window(self):
        problems = []
        for record in self.presses:
            for which in ("first", "second"):
                label = "the %s press after the cursor moved to %s" % (which, record["label"])
                press = record[which]
                problems += press_problems(label, press)
                reported_window = press["reported"].get("has_window")
                if reported_window is not True:
                    problems.append("%s: this answer does not come from a real window: %s"
                                    % (label, json.dumps(press["reported"], sort_keys=True)))
                reported = press["reported"]
                if (int(reported.get("window_width") or 0), int(reported.get("window_height") or 0)) == (0, 0):
                    problems.append("%s: the window geometry in the answer is 0x0: %s"
                                    % (label, json.dumps(reported, sort_keys=True)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_cursor_move_hands_the_session_over_once_and_a_press_never(self):
        #   票 05：交画面只剩一处开火点（最外层算子调用收尾的跟上），读数不碰会话，所以窗口不为读数装配。
        #   换帧那条算子改的是会话 —— 它交一次；快门那两次什么都没改 —— 它们一次都不交。
        problems = []
        for record in self.presses:
            label = "the cursor move to %s" % record["label"]
            problems += handover_problems(label, record["before_the_move"], record["before"], 1)
            problems += handover_problems("the first press after the cursor moved to %s" % record["label"],
                                          record["before"], record["after_the_first"], 0)
            problems += handover_problems("the second press after the cursor moved to %s" % record["label"],
                                          record["after_the_first"], record["after_the_second"], 0)
            problems += window_standing_problems(label, record["after_the_first"],
                                                 record["first"]["state"])
            problems += window_standing_problems("the second press after the cursor moved to %s"
                                                  % record["label"], record["after_the_second"],
                                                 record["second"]["state"])
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证：把换帧那一份读数写成"被交接了两次"，这条判定必须红并点名那个数；再把一次快门那一份写
        #   成"交过一次"，它也红。
        record = self.presses[0]
        control = handover_problems("the cursor move", record["before_the_move"], record["before"], 1)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        twice = dict(record["before"])
        twice[DRIVEN_HANDOVERS_CELL] = int(record["before"].get(DRIVEN_HANDOVERS_CELL) or 0) + 1
        problems = handover_problems("the cursor move", record["before_the_move"], twice, 1)
        self.assertTrue(problems, "a request that was handed the session twice is still judged as fine"
                                  " => that criterion spins on nothing")
        self.assertIn(str(twice[DRIVEN_HANDOVERS_CELL]), "\n".join(problems))
        handed = dict(record["after_the_first"])
        handed[DRIVEN_HANDOVERS_CELL] = int(record["before"].get(DRIVEN_HANDOVERS_CELL) or 0) + 1
        problems = handover_problems("the first press", record["before"], handed, 0)
        self.assertTrue(problems, "a press that handed the session over is still judged as fine => that"
                                  " criterion spins on nothing")
        self.assertIn(str(handed[DRIVEN_HANDOVERS_CELL]), "\n".join(problems))

    def test_the_batch_the_viewport_holds_carries_its_own_pixels(self):
        problems = []
        for record in self.presses:
            for which in ("first", "second"):
                problems += batch_matches_pixels_problems(
                    "the viewport after the %s press at %s" % (which, record["label"]),
                    record["after_the_" + which].get(VIEWPORT_CELL) or {})
        self.assertEqual(problems, [], "\n".join(problems))
        record = self.presses[0]
        control = batch_matches_pixels_problems("the control arm", record["after_the_first"].get(VIEWPORT_CELL) or {})
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        crooked = dict(record["after_the_first"].get(VIEWPORT_CELL) or {})
        crooked["batch_width"] = as_int(crooked.get("batch_width"), 0) + 1
        problems = batch_matches_pixels_problems("a batch assembled for another pixel pair", crooked)
        self.assertTrue(problems, "a batch whose assembly used another pixel pair is still judged as fine =>"
                                  " this criterion spins on nothing")
        self.assertIn("%dx%d" % (crooked["batch_width"], as_int(crooked.get("batch_height"), 0)),
                      "\n".join(problems))

if __name__ == "__main__":
    unittest.main(verbosity=2)
