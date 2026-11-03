#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回车把这一帧的取景写成一条镜头键：整键替换、一条撤销、存盘往返逐位相同。

这台宿主没有界面层：整串都在后台宿主（mmdm.exe）自己的会话上跑，判的是产品自报的读数与它写出来的字节 ——
行模型里镜头那一行的 key_frames、镜头轨那道门写出的 VMD 字节、render_frame 写出的那张 PNG，以及存盘再打开之后
同一帧的同一批字节。

臂与它判的那一格：

一、同帧已有键时整键替换：镜头轨（camera-only.vmd，键在 0 / 15 / 30）上往第 15 帧写一条键，行模型仍是那三帧
   （没有多出第二条），导出的镜头轨里第 15 帧恰有一条记录，它带着这次调用点名的那六个数与 VMD 的线性曲线；
   一条撤销之后导出的字节回到写之前那一份。写这一条键的算子叫 camera_set_key。
二、没有候选时回车：把这一帧的取景原样写成键，画面一个字节不动。相邻两条键的视场角都拨成 30 度之后，第 7 帧的
   插值视场角也是整数的 30 度，于是三张图（0 / 7 / 15）在落键前后逐字节相同，行模型多出第 7 帧、撤销栈涨一格。
三、存盘再打开：同一帧采样回来的取景逐位相同 —— 另一个宿主打开那份工程之后第 7 帧的图与镜头轨字节与存盘前
   那一份逐字节相同；被改掉一个数的工程文件打开之后那张图就不再相同（反证）。

期望值来自资产与规范：镜头轨那三条记录由 tests/fixture_bytes.py 从 camera-only.vmd 的字节里读出来；"同帧整键替换"
"曲线取 VMD 的线性（结构里 20,20,107,107，VMD 写成 x1,x2,y1,y2 = 20,107,20,107）""视场角四舍五入成整数度"
"一条回车一条撤销"是票面与 ADR 0044 说的。判据里没有一条读 src/ 下的文本，不取时间，不看这台机器当时多忙。

判不了的：拖相机时图形跟着候选走（那要有视口与那条手势，见 test_390）；视锥画在哪个像素（gpu 渲染器的事）；
删一条镜头键（那是另一张票）。
"""
import json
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

TMP = tmp_root.tmp_dir("t389-camera-key")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")

#: 写者往一条键里落的那一条曲线：VMD 的线性，按 x1,x2,y1,y2 的字节序。
LINEAR = bytes([20, 107, 20, 107])

_FIXTURE = []


def the_fixture():
    """camera-only.vmd 的三条镜头记录（资产事实，不是被测实现说的）。"""
    if not _FIXTURE:
        with open(CAMERA, "rb") as handle:
            _FIXTURE.append(fb.vmd(handle.read())["camera_records"])
    return _FIXTURE[0]


def a_record(frame):
    for record in the_fixture():
        if int(record["frame"]) == int(frame):
            return record
    raise AssertionError("the camera fixture carries no key at frame %d (it carries %r)"
                         % (frame, [one["frame"] for one in the_fixture()]))


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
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


def ask(port, operator, **params):
    return run_operator(port, operator, params)


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def require(answer, what):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused: %s" % (what, fold(answer.get("text"))))
    return answer


def state_of(port):
    return require(ask(port, "state"), "the state reading").get("data") or {}


def the_camera_row(port):
    """行模型里镜头那一行（一份场景一台，身份 camera:0）。"""
    answer = require(ask(port, "row_model"), "the row model reading")
    rows = (answer.get("data") or {}).get("rows") or ()
    for row in rows:
        if str(row.get("identity")) == "camera:0":
            return row
    raise AssertionError("the row model carries no camera row at all (it holds %r)"
                         % [row.get("identity") for row in rows][:20])


def key_frames(port):
    return [int(frame) for frame in the_camera_row(port).get("key_frames") or ()]


def exported_track(port, name):
    """镜头轨那道门写出来的字节：一条记录一帧，六个数与六条曲线都在里面。"""
    path = work(name)
    require(ask(port, "export_camera", path=path), "export_camera")
    if not os.path.isfile(path):
        raise AssertionError("export_camera answered green and wrote no file at all (%s)" % path)
    return fb.vmd(read_bytes(path))["camera_records"]


def picture(port, frame, name):
    """这一帧的画面：先落到那一帧，再让它渲染一张 PNG 出来。"""
    require(ask(port, "set_frame", frame=frame), "set_frame(%d)" % frame)
    path = work(name)
    require(ask(port, "render_frame", output=path), "render_frame at frame %d" % frame)
    if not os.path.isfile(path):
        raise AssertionError("render_frame answered green and wrote no picture at all (%s)" % path)
    return read_bytes(path)


def the_numbers_of(record):
    return {"frame": int(record["frame"]),
            "look_at": tuple(round(float(value), 6) for value in record["look_at"]),
            "angle": tuple(round(float(value), 6) for value in record["angle"]),
            "distance": round(float(record["distance"]), 6),
            "fov": int(record["fov"]),
            "perspective": bool(record["perspective"])}


def records_at(records, frame):
    return [record for record in records if int(record["frame"]) == int(frame)]


def recorded_problems(records, wanted, frame):
    """那一条记录该带着什么：这次调用点名的六个数，加上 VMD 的线性曲线。空 = 都对。"""
    found = records_at(records, frame)
    if len(found) != 1:
        return ["frame %d holds %d record(s) in the exported camera track (a key at that frame is replaced whole,"
                " not appended)" % (frame, len(found))]
    problems = []
    got = the_numbers_of(found[0])
    for name in sorted(wanted):
        if got.get(name) != wanted[name]:
            problems.append("the record at frame %d carries %s = %r and this write named %r"
                            % (frame, name, got.get(name), wanted[name]))
    curve = found[0]["interpolation"]
    for channel in range(0, 6):
        block = curve[channel * 4:channel * 4 + 4]
        if block != LINEAR:
            problems.append("channel %d of the record at frame %d carries the curve bytes %r and this writer"
                            " writes VMD's linear curve %r" % (channel, frame, list(block), list(LINEAR)))
    return problems


def byte_problems(left, right, what):
    """两份字节是不是同一份：空 = 是；不是就说清各多少字节、第一处差在第几字节。"""
    if left == right:
        return []
    at = 0
    while at < min(len(left), len(right)) and left[at] == right[at]:
        at += 1
    return ["%s: %d bytes against %d bytes, the first difference is at byte %d"
            % (what, len(left), len(right), at)]


def track_problems(left, right, what):
    """两条镜头轨逐条记录比对：帧、六个数、六条曲线与那一整条记录的字节。空 = 相同。"""
    if len(left) != len(right):
        return ["%s: %d record(s) against %d record(s)" % (what, len(left), len(right))]
    problems = []
    for index, (one, other) in enumerate(zip(left, right)):
        if one["record"] != other["record"]:
            problems.append("%s: record %d (frame %d) carries %r against %r"
                            % (what, index, int(one["frame"]), the_numbers_of(one), the_numbers_of(other)))
    return problems


def requested(frame, record, fov, perspective=False):
    """这一次调用点名的那个整键：前五个数取夹具那一条记录，视场角与透视由调用方点名。"""
    return {"frame": int(frame),
            "look_at": tuple(round(float(value), 6) for value in record["look_at"]),
            "angle": tuple(round(float(value), 6) for value in record["angle"]),
            "distance": round(float(record["distance"]), 6),
            "fov": int(fov),
            "perspective": bool(perspective)}


def named_numbers(record):
    return (",".join("%.9g" % float(value) for value in record["look_at"]),
            ",".join("%.9g" % float(value) for value in record["angle"]),
            "%.9g" % float(record["distance"]))


def forge_the_field_of_view(document_bytes, frame, degrees=7):
    """盘上那份工程里第 frame 帧那条镜头键的视场角改掉 degrees 度：反证从外面伪造，产品不必开一个口子。"""
    document = json.loads(document_bytes.decode("utf-8"))
    keys = ((document.get("scene") or {}).get("camera_keys") or ())
    for key in keys:
        if int(key.get("frame", -1)) != int(frame):
            continue
        key["fov"] = int(key["fov"]) + int(degrees)
        return json.dumps(document, ensure_ascii=False).encode("utf-8")
    raise AssertionError("the saved project holds no camera key at frame %d, so this counter-proof has nothing to"
                         " forge (the keys are %r)" % (frame, [key.get("frame") for key in keys]))


class TheSameFrameIsReplacedWholeTest(unittest.TestCase):
    """镜头轨的第 15 帧上已经有键：写下去的那一条整键替换它，一条撤销就把它拿回去。"""

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t389-replace")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        require(ask(cls.port, "open_camera", path=CAMERA), "open_camera")
        cls.frames_before = key_frames(cls.port)
        cls.track_before = exported_track(cls.port, "track-before.vmd")
        require(ask(cls.port, "select_row", row="camera:0"), "the camera row")
        cls.state_before = state_of(cls.port)
        #   点名的那一个整键：注视点 / 角度 / 距离 / 透视取夹具第 0 帧那条记录（与第 15 帧上的那条不同），
        #   视场角点名 30.4 度 —— 整数度要四舍五入。
        cls.source = a_record(0)
        look_at, angle, distance = named_numbers(cls.source)
        cls.wanted = requested(15, cls.source, 30, perspective=False)
        cls.answer = ask(cls.port, "camera_set_key", frame=15, look_at=look_at, angle=angle, distance=distance,
                         fov="30.4", perspective="off")
        cls.frames_after = key_frames(cls.port)
        cls.state_after = state_of(cls.port)
        cls.track_after = exported_track(cls.port, "track-after.vmd")
        cls.undo = ask(cls.port, "undo")
        cls.frames_undone = key_frames(cls.port)
        cls.state_undone = state_of(cls.port)
        cls.track_undone = exported_track(cls.port, "track-undone.vmd")

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_A_the_writer_puts_the_whole_key_it_was_given(self):
        print("[t389-replace] answer: %s" % fold(self.answer.get("text"), 500))
        self.assertEqual(self.answer.get("exit_code"), 0,
                         "writing one camera key was refused: %s" % fold(self.answer.get("text"), 1200))
        problems = recorded_problems(self.track_after, self.wanted, 15)
        found = records_at(self.track_after, 15)
        print("[t389-replace] the record at frame 15 after the write: %r"
              % (the_numbers_of(found[0]) if found else None,))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_B_the_key_that_was_there_was_replaced_and_not_appended(self):
        print("[t389-replace] the camera row's key frames %r -> %r (the fixture's own track is %r)"
              % (self.frames_before, self.frames_after, [int(one["frame"]) for one in the_fixture()]))
        self.assertEqual(self.frames_before, [int(one["frame"]) for one in the_fixture()],
                         "the camera row does not carry the fixture track's frames before the write: %r"
                         % (self.frames_before,))
        self.assertEqual(self.frames_after, self.frames_before,
                         "writing a key on a frame that already has one moved the camera row's key frames:"
                         " %r -> %r (a key at that frame is one key, replaced whole)"
                         % (self.frames_before, self.frames_after))
        self.assertEqual(len(self.track_after), len(self.track_before),
                         "the exported camera track holds %d record(s) after the write and %d before it"
                         % (len(self.track_after), len(self.track_before)))

    def test_C_the_other_keys_of_the_track_did_not_move(self):
        problems = []
        compared = []
        for one, other in zip(self.track_before, self.track_after):
            if int(one["frame"]) == 15:
                continue
            compared.append(int(one["frame"]))
            if one["record"] != other["record"]:
                problems.append("the key at frame %d moved when the key at frame 15 was written: %r -> %r"
                                % (int(one["frame"]), the_numbers_of(one), the_numbers_of(other)))
        print("[t389-replace] the neighbouring keys compared: %r" % (compared,))
        self.assertEqual(len(compared), len(self.track_before) - 1,
                         "the export does not hold both tracks key by key (frames %r / %r)"
                         % ([int(one["frame"]) for one in self.track_before],
                            [int(one["frame"]) for one in self.track_after]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_D_one_undo_takes_exactly_that_key_away(self):
        print("[t389-replace] undo: %s" % fold(self.undo.get("text"), 400))
        self.assertEqual(self.undo.get("exit_code"), 0, "undo was refused: %s" % fold(self.undo.get("text")))
        print("[t389-replace] the undo stack depth/cursor: %r -> %r -> %r"
              % ((self.state_before.get("undo_depth"), self.state_before.get("undo_cursor")),
                 (self.state_after.get("undo_depth"), self.state_after.get("undo_cursor")),
                 (self.state_undone.get("undo_depth"), self.state_undone.get("undo_cursor"))))
        self.assertEqual(self.state_after.get("undo_depth"), (self.state_before.get("undo_depth") or 0) + 1,
                         "writing one camera key did not land exactly one undo entry: depth %r -> %r"
                         % (self.state_before.get("undo_depth"), self.state_after.get("undo_depth")))
        self.assertEqual(self.state_undone.get("undo_cursor"), self.state_before.get("undo_cursor"),
                         "one undo did not step back over exactly that one entry: cursor %r -> %r (the cursor before"
                         " the write was %r)"
                         % (self.state_after.get("undo_cursor"), self.state_undone.get("undo_cursor"),
                            self.state_before.get("undo_cursor")))
        problems = track_problems(self.track_undone, self.track_before, "the track after one undo")
        print("[t389-replace] the track after one undo: frames %r of %d record(s)"
              % ([int(one["frame"]) for one in self.track_undone], len(self.track_undone)))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.frames_undone, self.frames_before,
                         "one undo moved the camera row's key frames: %r -> %r"
                         % (self.frames_after, self.frames_undone))

    def test_E_the_same_judgement_turns_red_on_forged_readings(self):
        self.assertEqual(recorded_problems(self.track_after, self.wanted, 15), [],
                         "the control reading is already red")
        the_fixtures_own = requested(15, a_record(15), a_record(15)["fov"], perspective=True)
        self.assertNotEqual(recorded_problems(self.track_after, the_fixtures_own, 15), [],
                            "the record this write put at frame 15 was accepted as the fixture's own key at that"
                            " frame: the write changed nothing this judgement can see")
        degrees_off = dict(self.wanted, fov=int(self.wanted["fov"]) + 1)
        self.assertNotEqual(recorded_problems(self.track_after, degrees_off, 15), [],
                            "a whole degree of field of view was accepted as the one this write named: %r"
                            % (degrees_off,))
        self.assertNotEqual(recorded_problems(self.track_before, self.wanted, 15), [],
                            "the fixture's own key at frame 15 (its six curves are not all linear) was accepted as"
                            " a key this writer wrote")
        appended = list(self.track_after) + records_at(self.track_after, 15)
        self.assertNotEqual(recorded_problems(appended, self.wanted, 15), [],
                            "a camera track that put a second record on frame 15 was accepted as a whole"
                            " replacement")
        self.assertNotEqual(track_problems(self.track_before, self.track_after,
                                           "the track before the write against the track after it"), [],
                            "the track before the write and the track after it were accepted as the same track")
        print("[t389-replace] five forged readings each went red on the same judgement")


class TheReturnWritesTheFrameItShowsTest(unittest.TestCase):
    """没有候选时回车：把这一帧的取景原样写成键，画面一个字节不动。"""

    #: 那三张图：第 7 帧是这一臂的落键帧，0 与 15 是它的两个邻居（也是两把反证尺子）。
    FRAMES = (0, 7, 15)

    @classmethod
    def setUpClass(cls):
        cls.port = PortOnAHostWithNoWindow(label="t389-return")
        if cls.port.port is None:
            raise AssertionError("the background host opened no control port at all")
        require(ask(cls.port, "open_camera", path=CAMERA), "open_camera")
        #   把相邻两条键的视场角都拨成 30 度：第 7 帧的插值视场角于是也是整数的 30 度，落键不会因为四舍五入
        #   改掉画面（写下的是夹具自己的另外五个数）。
        for frame in (0, 15):
            record = a_record(frame)
            look_at, angle, distance = named_numbers(record)
            require(ask(cls.port, "camera_set_key", frame=frame, look_at=look_at, angle=angle, distance=distance,
                        fov="30", perspective="on"), "camera_set_key at frame %d" % frame)
        require(ask(cls.port, "select_row", row="camera:0"), "the camera row")
        cls.frames_before = key_frames(cls.port)
        cls.before = dict((frame, picture(cls.port, frame, "before-%d.png" % frame)) for frame in cls.FRAMES)
        cls.state_before = state_of(cls.port)
        cls.answer = ask(cls.port, "keypose", bone="None", frame=7)
        cls.frames_after = key_frames(cls.port)
        cls.state_after = state_of(cls.port)
        cls.after = dict((frame, picture(cls.port, frame, "after-%d.png" % frame)) for frame in cls.FRAMES)
        cls.track_after = exported_track(cls.port, "return-track.vmd")

    @classmethod
    def tearDownClass(cls):
        cls.port.close()

    def test_A_the_return_writes_one_key_on_this_frame(self):
        print("[t389-return] answer: %s" % fold(self.answer.get("text"), 500))
        self.assertEqual(self.answer.get("exit_code"), 0,
                         "the Return on the scene camera was refused: %s" % fold(self.answer.get("text"), 1200))
        print("[t389-return] the camera row's key frames %r -> %r" % (self.frames_before, self.frames_after))
        self.assertNotIn(7, self.frames_before,
                         "frame 7 already carried a camera key before the Return, so this arm would judge"
                         " nothing: %r" % (self.frames_before,))
        self.assertEqual(self.frames_after, sorted(list(self.frames_before) + [7]),
                         "the Return did not put exactly one key on frame 7: %r -> %r"
                         % (self.frames_before, self.frames_after))
        self.assertEqual(self.state_after.get("undo_depth"), (self.state_before.get("undo_depth") or 0) + 1,
                         "the Return did not land exactly one undo entry: depth %r -> %r"
                         % (self.state_before.get("undo_depth"), self.state_after.get("undo_depth")))

    def test_B_the_picture_did_not_change_by_a_byte(self):
        problems = []
        for frame in self.FRAMES:
            problems += byte_problems(self.before[frame], self.after[frame],
                                      "the picture of frame %d before and after the Return" % frame)
        print("[t389-return] the three pictures before %r / after %r bytes"
              % ([len(self.before[frame]) for frame in self.FRAMES],
                 [len(self.after[frame]) for frame in self.FRAMES]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_C_the_key_that_was_written_is_the_framing_of_that_frame(self):
        found = records_at(self.track_after, 7)
        self.assertEqual(len(found), 1,
                         "the exported camera track carries %d record(s) on the frame the Return named"
                         % len(found))
        numbers = the_numbers_of(found[0])
        print("[t389-return] the key the Return wrote on frame 7: %r" % (numbers,))
        self.assertEqual(numbers["fov"], 30,
                         "the key written on frame 7 carries fov %r and both of its neighbours carry 30 degrees:"
                         " the framing of this frame is what the Return writes" % (numbers["fov"],))
        left, right = a_record(0), a_record(15)
        for name in ("look_at", "angle"):
            for axis in range(0, 3):
                low = min(float(left[name][axis]), float(right[name][axis])) - 1.0e-5
                high = max(float(left[name][axis]), float(right[name][axis])) + 1.0e-5
                self.assertTrue(low <= numbers[name][axis] <= high,
                                "the %s axis %d of the key written on frame 7 is %r and its two neighbours carry"
                                " %r and %r: the framing of this frame lies between them"
                                % (name, axis, numbers[name][axis], left[name][axis], right[name][axis]))

    def test_D_the_same_judgement_turns_red_on_forged_readings(self):
        self.assertEqual(byte_problems(self.before[7], self.after[7], "the control pair"), [],
                         "the control reading is already red")
        self.assertNotEqual(byte_problems(self.before[0], self.after[7], "frame 0 against frame 7"), [],
                            "frame 0's picture was accepted as frame 7's picture: this pair is the ruler that"
                            " says 'the same bytes' is not vacuous")
        self.assertNotEqual(byte_problems(self.after[7], self.after[15], "frame 7 against frame 15"), [],
                            "frame 7's picture was accepted as frame 15's picture")
        doctored = bytearray(self.after[7])
        doctored[0] = (doctored[0] + 1) % 256
        self.assertNotEqual(byte_problems(self.before[7], bytes(doctored), "one byte of the picture flipped"), [],
                            "a picture with one byte flipped was accepted as the same picture")
        print("[t389-return] three forged readings each went red on the same judgement")


class TheRoundTripSamplesTheSameFrameTest(unittest.TestCase):
    """存盘再打开：同一帧采样回来的取景逐位相同。"""

    FRAME = 7

    @classmethod
    def setUpClass(cls):
        cls.writer = PortOnAHostWithNoWindow(label="t389-round-trip-writer")
        if cls.writer.port is None:
            raise AssertionError("the background host opened no control port at all")
        require(ask(cls.writer, "open_camera", path=CAMERA), "open_camera")
        require(ask(cls.writer, "select_row", row="camera:0"), "the camera row")
        require(ask(cls.writer, "set_frame", frame=cls.FRAME), "set_frame")
        cls.answer = ask(cls.writer, "keypose", bone="None", frame=cls.FRAME)
        cls.frames_before = key_frames(cls.writer)
        cls.picture_before = picture(cls.writer, cls.FRAME, "round-trip-before.png")
        cls.track_before = exported_track(cls.writer, "round-trip-before.vmd")
        cls.project = work("round-trip.project.json")
        require(ask(cls.writer, "save_project", path=cls.project), "save_project")
        cls.project_bytes = read_bytes(cls.project)

        cls.reader = PortOnAHostWithNoWindow(label="t389-round-trip-reader")
        if cls.reader.port is None:
            raise AssertionError("the background host opened no control port at all")
        require(ask(cls.reader, "open_project", path=cls.project), "open_project")
        cls.frames_after = key_frames(cls.reader)
        cls.picture_after = picture(cls.reader, cls.FRAME, "round-trip-after.png")
        cls.track_after = exported_track(cls.reader, "round-trip-after.vmd")
        cls.other_picture = picture(cls.reader, cls.FRAME + 1, "round-trip-neighbour.png")

        #   反证：把盘上那份工程里第 7 帧那条镜头键的视场角改掉，另一个宿主打开它，同一帧的取景就不再相同。
        cls.forged_project = work("round-trip-forged.project.json")
        with open(cls.forged_project, "wb") as handle:
            handle.write(forge_the_field_of_view(cls.project_bytes, cls.FRAME))
        cls.forged = PortOnAHostWithNoWindow(label="t389-round-trip-forged")
        if cls.forged.port is None:
            raise AssertionError("the background host opened no control port at all")
        cls.forged_open = ask(cls.forged, "open_project", path=cls.forged_project)
        cls.picture_forged = (picture(cls.forged, cls.FRAME, "round-trip-forged.png")
                              if cls.forged_open.get("exit_code") == 0 else None)

    @classmethod
    def tearDownClass(cls):
        cls.writer.close()
        cls.reader.close()
        cls.forged.close()

    def test_A_the_saved_project_opens_and_holds_the_same_camera_track(self):
        self.assertEqual(self.answer.get("exit_code"), 0,
                         "the Return on the scene camera was refused: %s" % fold(self.answer.get("text"), 1200))
        self.assertIn(self.FRAME, self.frames_before,
                      "the Return put no key on frame %d to round-trip: %r" % (self.FRAME, self.frames_before))
        print("[t389-round-trip] the camera row's key frames %r -> %r"
              % (self.frames_before, self.frames_after))
        self.assertEqual(self.frames_after, self.frames_before,
                         "opening the saved project moved the camera track's key frames: %r -> %r"
                         % (self.frames_before, self.frames_after))

    def test_B_the_picture_of_that_frame_is_bit_identical(self):
        problems = byte_problems(self.picture_before, self.picture_after,
                                 "the picture of frame %d before the save and after the reopen" % self.FRAME)
        print("[t389-round-trip] the picture: %d bytes before, %d after"
              % (len(self.picture_before), len(self.picture_after)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_C_the_camera_track_itself_is_bit_identical(self):
        problems = track_problems(self.track_after, self.track_before,
                                  "the camera track after the reopen against the one before the save")
        print("[t389-round-trip] the camera track: %r frames before, %r after"
              % ([int(one["frame"]) for one in self.track_before],
                 [int(one["frame"]) for one in self.track_after]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_D_the_same_judgement_turns_red_on_a_forged_project_file(self):
        self.assertEqual(byte_problems(self.picture_before, self.picture_after, "the control pair"), [],
                         "the control reading is already red")
        self.assertNotEqual(byte_problems(self.picture_after, self.other_picture, "frame 7 against frame 8"), [],
                            "the next frame's picture was accepted as this frame's: 'the same frame' has to be a"
                            " frame, not any frame")
        self.assertEqual(self.forged_open.get("exit_code"), 0,
                         "the project file with one number of its camera key changed was refused outright, so this"
                         " counter-proof judges nothing: %s" % fold(self.forged_open.get("text"), 600))
        self.assertIsNotNone(self.picture_forged,
                             "the forged project file opened green and drew no picture at all")
        self.assertNotEqual(byte_problems(self.picture_after, self.picture_forged,
                                          "the same frame out of the forged project file"), [],
                            "the same frame of a project file whose camera key carries another field of view was"
                            " accepted as the same picture: the round trip does not read the key it saved")
        print("[t389-round-trip] the forged project file's picture differs by the same judgement")


if __name__ == "__main__":
    unittest.main()
