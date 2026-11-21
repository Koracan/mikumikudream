#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一扇真显示窗口（播放那一臂）与一台无窗口宿主（其余各臂）。
"""票 01：末尾帧退场，最大有键帧由叶子身份算出。八条判据各自读一次算子调用口的答案。"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                               # noqa: E402
from control_port_support import Port, run_code                # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow     # noqa: E402

TMP = tmp_root.tmp_dir("t481-the-max-key-frame-is-the-last-key")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
BONE = "\u652f\u70b9"
#: 一份工程里十个键的那一份，与它被撑到十万个键的那一份：两次读数比的是键数，不是时刻。
SMALL_KEYS = (0, 5)
BIG_KEYS = 100000
#: 比量级的循环次数：一次写一个键、读一次时间轴，两半都算进这一轮。
ROUNDS = 25
#: 两半都在同一段帧号上写新键，落点远在两边最后一个键之后。
BASE = 300000
#: 一个键之后的很远：末键在第 40 帧，这一步走到它的十倍之外。
FAR = 400
MARK = "[T481] "
#: 钉住末尾那个参数被点名拒绝的样子。
NO_SUCH_PARAM = "has no parameter --end"

CALLS = """
import json
import time

import mmdm


def call(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def a_session(start):
    out = call("new_project")
    if start:
        out = call("set_start_frame", frame=start)
    call("add_model", path=__MODEL__)
    call("select_row", row="model:0")
    return out


def a_key(frame):
    return call("motion_set_key", bone=__BONE__, frame=frame, translation=[0.1, 0.0, 0.0])


def timeline():
    return call("timeline")["data"] or {}


def state():
    return call("state")["data"] or {}


def cell(reading, name):
    return reading.get(name)
"""

DOOR = CALLS + """
out = {}
# 写一个键之后最大有键帧立刻正确：三次写按乱序落地，每一次的读数都要是到那一刻为止的最大者。
a_session(0)
wrote = []
for frame in __ORDER__:
    answer = a_key(frame)
    wrote.append({"frame": frame, "ok": answer["ok"], "max": cell(timeline(), "max_key_frame"),
                  "state_max": cell(state(), "max_key_frame")})
out["wrote"] = wrote

# 把当前帧设到所有键之后很远的一帧：答 ok，读数里当前帧就是它，最大有键帧不变。
far = call("set_frame", frame=__FAR__)
out["far"] = {"ok": far["ok"], "frame": cell(state(), "frame"),
              "max": cell(state(), "max_key_frame"), "data": far["data"]}

# 全部键都落在起始帧之前时，最大有键帧报的是起始帧。
a_session(__START__)
early = a_key(__EARLY__)
out["early"] = {"ok": early["ok"], "text": early.get("text") or early.get("error"),
                "start": cell(timeline(), "start_frame"), "max": cell(timeline(), "max_key_frame"),
                "state_max": cell(state(), "max_key_frame")}

# 往右单步越过最大有键帧不被挡住；往回退到起始帧被钳住，答案里说明被钳住。
a_session(0)
for frame in __SMALL_KEYS__:
    a_key(frame)
call("set_frame", frame=__SMALL_KEYS__[-1])
out["one_on"] = call("step_frame", frames=1)
out["ten_on"] = call("step_frame", frames=10)
call("set_frame", frame=0)
out["back"] = call("step_frame", frames=-1)
out["back_state"] = {"frame": cell(state(), "frame"), "start": cell(timeline(), "start_frame")}

# 存盘之后时间轴段只有帧率与起始帧；读一份带末尾成员的旧工程，再存回时那两格不见。
out["save"] = call("save_project", path=__P1__)
with open(__P1__, encoding="utf-8") as handle:
    saved = json.load(handle)
out["saved_timeline"] = sorted(saved["scene"]["timeline"])
saved["scene"]["timeline"]["end"] = __FAR__
saved["scene"]["timeline"]["end_live"] = __FAR__
with open(__P2__, "w", encoding="utf-8", newline="\\n") as handle:
    json.dump(saved, handle, ensure_ascii=False)
out["open_old"] = call("open_project", path=__P2__)
out["old_timeline"] = timeline()
out["resave"] = call("save_project", path=__P3__)
with open(__P3__, encoding="utf-8") as handle:
    back = json.load(handle)
out["resaved_timeline"] = sorted(back["scene"]["timeline"])

# 开一份空文档不再收钉住末尾那个参数。
out["pinned"] = call("new_project", end=30)


def rounds(count):
    answers = []
    refusals = []
    started = time.perf_counter()
    for i in range(count):
        answer = a_key(__BASE__ + i)
        if not answer["ok"]:
            refusals.append(str(answer.get("text"))[:120])
        answers.append(cell(timeline(), "max_key_frame"))
    return {"ms": (time.perf_counter() - started) / count * 1000.0, "answers": answers,
            "refusals": refusals}


# 十万键的工程里读一次与十个键的工程同量级：两份工程各写一个键、读一次最大有键帧。
call("open_project", path=__BIG__)
call("select_row", row="model:0")
out["big_start"] = cell(timeline(), "max_key_frame")
out["big"] = rounds(__ROUNDS__)
call("open_project", path=__SMALL__)
call("select_row", row="model:0")
out["small_start"] = cell(timeline(), "max_key_frame")
out["small"] = rounds(__ROUNDS__)

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""

PLAY = CALLS + """
# 播放走到最大有键帧停下，不绕回：站在第 0 帧起播，每一拍读它交出的帧与它自己的播放格。
a_session(0)
for frame in __SMALL_KEYS__:
    a_key(frame)
call("set_frame", frame=0)
out = {"play": call("play_pause", playing=True), "beats": []}
for _ in range(8):
    answer = call("beat_viewport")
    out["beats"].append({"ok": answer["ok"],
                         "playing": (answer["data"] or {}).get("playing"),
                         "frame": state().get("frame"),
                         "text": answer.get("text") or answer.get("error") or ""})
print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def script_of(text, prefix, mark=MARK):
    body = text.replace("__MODEL__", repr(MODEL)).replace("__BONE__", repr(BONE))
    body = body.replace("__SMALL_KEYS__", repr(list(SMALL_KEYS))).replace("__ORDER__", repr([7, 3, 40]))
    body = body.replace("__FAR__", str(FAR)).replace("__START__", "100").replace("__EARLY__", "10")
    body = body.replace("__ROUNDS__", str(ROUNDS)).replace("__BASE__", str(BASE))
    for name, value in (("__P1__", "saved.mmdm.json"), ("__P2__", "old.mmdm.json"),
                        ("__P3__", "back.mmdm.json"), ("__BIG__", "big.mmdm.json"),
                        ("__SMALL__", "small.mmdm.json")):
        body = body.replace(name, repr(os.path.join(TMP, prefix + value)))
    return body.replace("__MARK__", repr(mark))

PREPARE = CALLS + """
call("new_project")
call("new_project")
call("add_model", path=__MODEL__)
call("select_row", row="model:0")
for frame in __SMALL_KEYS__:
    a_key(frame)
print(__MARK__ + json.dumps({"save": call("save_project", path=__SMALL__)}, ensure_ascii=False))
"""


def fold(text, limit=900):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


def ran(host, script, what):
    answer = run_code(host.port, script)
    if answer.get("status") != "ok":
        raise AssertionError("%s did not run: %s" % (what, fold(json.dumps(answer))))
    for line in (answer.get("stdout") or "").splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK):])
    raise AssertionError("%s printed no reading line: %s" % (what, fold(json.dumps(answer))))


def grown_to_many_keys(prefix):
    """把一个键的那一份工程撑到十万个键：整条轨原样复制，只换帧号。"""
    with open(os.path.join(TMP, prefix + "small.mmdm.json"), encoding="utf-8") as handle:
        doc = json.load(handle)
    track = doc["scene"]["models"][0]["motion"]["bone_tracks"][0]
    key = track["keys"][-1]
    track["keys"] = [dict(key, frame=frame) for frame in range(BIG_KEYS)]
    path = os.path.join(TMP, prefix + "big.mmdm.json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(doc, handle, ensure_ascii=False)
    return path


def key_problems(door):
    problems = []
    wrote = door.get("wrote") or []
    expected = 0
    if [item.get("ok") for item in wrote] != [True, True, True]:
        problems.append("这三次写键没有全部成功：%r" % ([item.get("ok") for item in wrote],))
        return problems
    for item in wrote:
        expected = max(expected, int(item.get("frame") or 0))
        if item.get("max") != expected or item.get("state_max") != expected:
            problems.append("写进第 %r 帧之后，时间轴读作 %r、状态读作 %r，而到那一刻为止最大的键在第 %d 帧"
                            % (item.get("frame"), item.get("max"), item.get("state_max"), expected))
    return problems


def far_problems(door):
    problems = []
    far = door.get("far") or {}
    if far.get("ok") is not True:
        problems.append("把当前帧设到所有键之后很远的第 %d 帧被拒绝了：%r"
                        % (FAR, fast_text(far.get("data"))))
        return problems
    if far.get("frame") != FAR:
        problems.append("那一步之后读数里的当前帧是 %r，而这一步设的就是第 %d 帧" % (far.get("frame"), FAR))
    if far.get("max") != 40:
        problems.append("那一步之后最大有键帧读作 %r，而键没有动过，最大的键仍在第 40 帧" % (far.get("max"),))
    data = far.get("data") or {}
    if data.get("frame") != FAR or data.get("max_key_frame") != 40:
        problems.append("那一步自己的答案说帧 %r、最大有键帧 %r"
                        % (data.get("frame"), data.get("max_key_frame")))
    return problems


def fast_text(value):
    return fold(json.dumps(value, ensure_ascii=False)) if value is not None else ""


def early_problems(door):
    problems = []
    early = door.get("early") or {}
    if early.get("ok") is not True:
        problems.append("写在起始帧之前的一个键被拒绝了：%r" % (early.get("text"),))
        return problems
    if early.get("start") != 100:
        problems.append("这一份工程的起始帧读作 %r，而它就是在第 100 帧开的" % (early.get("start"),))
    if early.get("max") != 100 or early.get("state_max") != 100:
        problems.append("全部键都在起始帧之前时，时间轴读作 %r、状态读作 %r，而它该报起始帧 100"
                        % (early.get("max"), early.get("state_max")))
    return problems


def step_problems(door):
    problems = []
    one = door.get("one_on") or {}
    ten = door.get("ten_on") or {}
    back = door.get("back") or {}
    if one.get("ok") is not True:
        problems.append("从最大有键帧往右单步被拒绝了：%r" % (fast_text(one.get("data")),))
    else:
        data = one.get("data") or {}
        if data.get("frame") != 6:
            problems.append("从第 5 帧往右单步落在第 %r 帧" % (data.get("frame"),))
        if data.get("clamped"):
            problems.append("往右单步越过最大有键帧的答案说它被钳住了")
    if ten.get("ok") is not True:
        problems.append("从第 6 帧往右再走十帧被拒绝了：%r" % (fast_text(ten.get("data")),))
    elif (ten.get("data") or {}).get("frame") != 16:
        problems.append("再往右走十帧落在第 %r 帧" % ((ten.get("data") or {}).get("frame"),))
    data = back.get("data") or {}
    if back.get("ok") is not True:
        problems.append("从第 0 帧往回单步没有答 ok：%r" % (fast_text(data),))
        return problems
    if data.get("clamped") is not True:
        problems.append("往回退到起始帧的答案没有说它被钳住：%r" % (fast_text(data),))
    if data.get("asked_frame") != -1 or data.get("frame") != 0:
        problems.append("往回那一问的答案是 asked_frame=%r frame=%r，而被钳住的那一步该落在第 0 帧、"
                        "问的是第 -1 帧" % (data.get("asked_frame"), data.get("frame")))
    if (door.get("back_state") or {}).get("frame") != 0:
        problems.append("被钳住之后读数里的当前帧是 %r" % ((door.get("back_state") or {}).get("frame"),))
    return problems


def saved_timeline_problems(door):
    problems = []
    if (door.get("save") or {}).get("ok") is not True:
        problems.append("存盘被拒绝了：%r" % (fast_text(door.get("save")),))
        return problems
    if door.get("saved_timeline") != ["fps", "start"]:
        problems.append("存下来的时间轴段是 %r，而这一版只有帧率与起始帧" % (door.get("saved_timeline"),))
    return problems


def old_file_problems(door):
    problems = []
    if (door.get("open_old") or {}).get("ok") is not True:
        problems.append("带末尾成员的旧工程读不进来：%r" % (fast_text(door.get("open_old")),))
        return problems
    timeline = door.get("old_timeline") or {}
    if timeline.get("max_key_frame") != SMALL_KEYS[-1]:
        problems.append("旧工程读进来之后最大有键帧是 %r，而它的键只到第 %d 帧（它带的末尾成员是过期的）"
                        % (timeline.get("max_key_frame"), SMALL_KEYS[-1]))
    if (door.get("resave") or {}).get("ok") is not True:
        problems.append("读回来的工程存不回去：%r" % (fast_text(door.get("resave")),))
        return problems
    if door.get("resaved_timeline") != ["fps", "start"]:
        problems.append("读回来再存回去，时间轴段是 %r：末尾那两格要么被写了回去，要么被当成不认识的成员原样搬回"
                        % (door.get("resaved_timeline"),))
    return problems


def pinned_problems(door):
    problems = []
    pinned = door.get("pinned") or {}
    if pinned.get("ok") is not False:
        problems.append("开会话点了钉住末尾那个参数，这一次调用被接受了")
        return problems
    said = str(pinned.get("text") or "") + " " + str(pinned.get("error") or "")
    if NO_SUCH_PARAM not in said:
        problems.append("拒绝的话没有点名它没有这个参数：%r" % (fold(said),))
    return problems


def key_count_problems(door):
    problems = []
    big = door.get("big") or {}
    small = door.get("small") or {}
    if door.get("big_start") != BIG_KEYS - 1:
        problems.append("十万键那一份开工时最大有键帧是 %r" % (door.get("big_start"),))
    if door.get("small_start") != SMALL_KEYS[-1]:
        problems.append("十个键那一份开工时最大有键帧是 %r" % (door.get("small_start"),))
    expected = [BASE + index for index in range(ROUNDS)]
    for name, arm in (("十万键", big), ("十个键", small)):
        if arm.get("refusals"):
            problems.append("%s那一半的写键被拒绝了：%r" % (name, arm["refusals"][:2]))
        if arm.get("answers") != expected:
            problems.append("%s那一半的读数不是 %d 起连着走：%r"
                            % (name, BASE, (arm.get("answers") or [])[:4]))
    big_ms = float(big.get("ms") or 0.0)
    small_ms = float(small.get("ms") or 0.0)
    if big_ms <= 0.0 or small_ms <= 0.0:
        problems.append("这一次的计时读数是 %r / %r，不是正数" % (big.get("ms"), small.get("ms")))
    elif big_ms > small_ms * 8.0:
        problems.append("十万键的工程里写一个键再读一次用了 %.3f ms，十个键的工程用了 %.3f ms（%.1f 倍）："
                        "读一次不该随键数长" % (big_ms, small_ms, big_ms / small_ms))
    return problems


def play_problems(block):
    problems = []
    if (block.get("play") or {}).get("ok") is not True:
        problems.append("起播被拒绝了：%r" % (fast_text(block.get("play")),))
    elif (block.get("play") or {}).get("data", {}).get("playing") is not True:
        problems.append("起播之后它自己的播放格不是真：%r" % (fast_text(block.get("play")),))
    beats = block.get("beats") or []
    if len(beats) < SMALL_KEYS[-1]:
        problems.append("这一轮只有 %d 拍，走不到最大有键帧" % (len(beats),))
        return problems
    last_key = SMALL_KEYS[-1]
    frames = [beat.get("frame") for beat in beats]
    for index, beat in enumerate(beats):
        if beat.get("ok") is not True:
            problems.append("第 %d 拍没有答 ok：%r" % (index, beat.get("text")))
        if isinstance(beat.get("frame"), int) and beat["frame"] > last_key:
            problems.append("第 %d 拍把当前帧推到了第 %r 帧，越过了最大有键帧 %d"
                            % (index, beat["frame"], last_key))
    if last_key not in frames:
        problems.append("这一串拍子走过的帧是 %r，没有一拍站在最大有键帧 %d 上" % (frames, last_key))
        return problems
    reached = frames.index(last_key)
    if any(frame != last_key for frame in frames[reached:]):
        problems.append("站到最大有键帧之后的那几拍走成了 %r：它该停在那里" % (frames[reached:],))
    if [beat.get("playing") for beat in beats[reached:]].count(False) == 0:
        problems.append("站到最大有键帧之后播放没有自己停下：%r" % ([beat.get("playing") for beat in beats[reached:]],))
    if beats[reached].get("playing") is not False:
        problems.append("走到最大有键帧的那一拍还在播：%r" % (beats[reached].get("playing"),))
    if 0 in frames[reached:]:
        problems.append("播放绕回了第一帧：%r" % (frames[reached:],))
    return problems


_ARMS = {}
_WINDOW = {}


def the_door_arm():
    if "run" in _ARMS:
        return _ARMS["run"]
    os.makedirs(TMP, exist_ok=True)
    host = PortOnAHostWithNoWindow(label="t481-door")
    try:
        ran(host, script_of(PREPARE, "door-"), "the small project")
        grown_to_many_keys("door-")
        block = ran(host, script_of(DOOR, "door-"), "the door arm")
    finally:
        host.close()
    _ARMS["run"] = block
    return block


def the_window_arm():
    if "run" in _WINDOW:
        return _WINDOW["run"]
    os.makedirs(TMP, exist_ok=True)
    window = Port(label="t481-window", env={"QT_QPA_PLATFORM": "windows"})
    if window.port is None:
        raise AssertionError("the window opened no control port at all: %s" % fold("\n".join(window.lines[-20:])))
    try:
        block = ran(window, script_of(PLAY, "play-"), "the play arm")
        block["lines"] = list(window.lines)
    finally:
        window.close()
    _WINDOW["run"] = block
    return block


class TheEndFrameRetiresTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.door = the_door_arm()

    def test_a_written_key_is_the_max_at_once(self):
        problems = key_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T481] wrote: %r" % ([(item["frame"], item["max"]) for item in self.door["wrote"]],))

    def test_a_frame_past_every_key_is_legal(self):
        problems = far_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T481] far: frame=%r max=%r" % (self.door["far"]["frame"], self.door["far"]["max"]))

    def test_keys_before_the_start_frame_report_the_start_frame(self):
        problems = early_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T481] early: start=%r max=%r" % (self.door["early"]["start"], self.door["early"]["max"]))

    def test_a_step_is_clamped_at_the_start_frame_only(self):
        problems = step_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T481] step: on=%r ten=%r back=%r" % (self.door["one_on"]["data"].get("frame"),
                                                     self.door["ten_on"]["data"].get("frame"),
                                                     self.door["back"]["data"]))

    def test_the_saved_timeline_holds_only_the_rate_and_the_start(self):
        problems = saved_timeline_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T481] saved timeline: %r" % (self.door["saved_timeline"],))

    def test_an_old_file_opens_and_loses_its_two_end_members(self):
        problems = old_file_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T481] old file: max=%r resaved=%r"
              % (self.door["old_timeline"].get("max_key_frame"), self.door["resaved_timeline"]))

    def test_the_parameter_that_pinned_the_end_is_gone(self):
        problems = pinned_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T481] pinned: %r" % (fold(str(self.door["pinned"].get("text")))[:120],))

    def test_a_hundred_thousand_keys_read_like_ten(self):
        problems = key_count_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T481] keys: big=%r x %r ms, small=%r x %r ms" % (self.door["big"]["ms"], BIG_KEYS,
                                                                 self.door["small"]["ms"], len(SMALL_KEYS)))


class ThePlaybackStopsAtTheLastKeyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.block = the_window_arm()

    def test_the_playback_stops_at_the_max_key_frame(self):
        problems = play_problems(self.block)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T481] beats: %r" % ([(beat["frame"], beat["playing"]) for beat in self.block["beats"]],))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def test_a_reading_that_grows_with_the_key_count_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["big"]["ms"] = door["small"]["ms"] * 100.0
        problems = key_count_problems(door)
        self.assertTrue(problems, "一份随键数变慢的读数被接受了")
        self.assertIn("不该随键数长", " ".join(problems))
        print("[T481] counter-proof (a read that grows with the keys): %s" % problems[-1][:220])

    def test_a_playback_that_wraps_is_red(self):
        block = json.loads(json.dumps(the_window_arm()))
        block["beats"][-1]["frame"] = 0
        block["beats"][-1]["playing"] = True
        problems = play_problems(block)
        self.assertTrue(problems, "绕回第一帧的播放被接受了")
        self.assertIn("绕回", " ".join(problems))
        print("[T481] counter-proof (a playback that wraps): %s" % problems[-1][:220])

    def test_a_frame_past_the_last_key_with_a_moved_max_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["far"]["max"] = FAR
        problems = far_problems(door)
        self.assertTrue(problems, "最大有键帧跟着当前帧走的读数被接受了")
        self.assertIn("最大的键", " ".join(problems))
        print("[T481] counter-proof (a max that follows the cursor): %s" % problems[-1][:220])

    def test_a_timeline_that_writes_the_two_end_members_back_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["resaved_timeline"] = ["end", "end_live", "fps", "start"]
        problems = old_file_problems(door)
        self.assertTrue(problems, "把末尾那两格写回去的文件被接受了")
        self.assertIn("原样搬回", " ".join(problems))
        print("[T481] counter-proof (the two members grown back): %s" % problems[-1][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
