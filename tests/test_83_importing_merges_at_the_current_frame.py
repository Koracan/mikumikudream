#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05：导入是合并，且从当前帧开始。六条判据各自读一次算子调用口的答案与它存下来的工程文件。"""
import json
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root                                               # noqa: E402
from control_port_support import run_code                      # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow    # noqa: E402

TMP = tmp_root.tmp_dir("t483-importing-merges-at-the-current-frame")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")
CAMERA = os.path.join(ROOT, "assets", "fixtures", "camera-only.vmd")
#: 这一趟自己造的几份：后导入那份的骨键平移与镜头键距离都换过，最后一份把一个骨键的帧号抬到 32 位帧号的边上。
MOTION_B = os.path.join(TMP, "motion-b.vmd")
CAMERA_B = os.path.join(TMP, "camera-b.vmd")
HUGE = os.path.join(TMP, "motion-huge.vmd")
#: 源文件里的两个骨键：第 0 帧与第 40 帧。后导入的那一份把第 40 帧的平移换成这三个数。
FIRST_FRAME = 0
SECOND_FRAME = 40
CURSOR = 100
#: 后导入那一份在第 40 帧上的平移：与源文件里那一格 (0, -1, 0.5) 不同。
LATER_TRANSLATION = (3.25, -0.5, 0.125)
#: 镜头轨三个键的帧号，以及后导入那份在第 15 帧上的距离。
CAMERA_FRAMES = (0, 15, 30)
LATER_DISTANCE = -77.5
#: 一份键在起始帧就能落地、抬到 100 帧就落地的动作：第 40 帧那个键会被推到 32 位帧号之外。
HUGE_FRAME = 2147483600
MARK = "[T483] "

CALLS = """
import json

import mmdm


def call(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
        return {"ok": True, "data": answer.get("data"), "error": answer.get("error") or ""}
    except BaseException as exc:
        held = getattr(exc, "result", None)
        return {"ok": False, "data": None, "text": str(exc)[:400],
                "error": (held or {}).get("error") if isinstance(held, dict) else None}


def a_session(model):
    call("new_project")
    call("open_session", start=0)
    call("set_frame", frame=0)
    call("add_model", path=model)
    call("select_row", row="model:0")


def state():
    return call("state")["data"] or {}


def save(path):
    answer = call("save_project", path=path)
    with open(path, encoding="utf-8") as handle:
        return answer, json.load(handle)


def bone_keys(doc):
    keys = []
    for track in doc["scene"]["models"][0]["motion"]["bone_tracks"]:
        for key in track["keys"]:
            keys.append({"track": track["name"], "frame": key["frame"],
                         "translation": [round(float(value), 6) for value in key["translation"]]})
    keys.sort(key=lambda key: (key["track"], key["frame"]))
    return keys


def camera_keys(doc):
    return sorted([key["frame"], round(float(key["distance"]), 6)] for key in doc["scene"]["camera_keys"])
"""

DOOR = CALLS + """
out = {}

# 判据一：站在第 100 帧导入一份首键在 0 的动作，键落在 100 起，内部间隔与源文件一致。
a_session(__MODEL__)
call("set_frame", frame=__CURSOR__)
out["shift"] = call("open_motion", path=__A__)
out["shift_saved"], saved = save(__S1__)
out["shift_keys"] = bone_keys(saved)
out["shift_state"] = {"frame": state().get("frame"), "start_frame": state().get("start_frame"),
                      "max_key_frame": state().get("max_key_frame")}

# 判据二：先后导入两份动作，两份的键都在，第二份不删掉第一份。
a_session(__MODEL__)
out["two_first"] = call("open_motion", path=__A__)
call("set_frame", frame=__CURSOR__)
out["two_second"] = call("open_motion", path=__B__)
out["two_saved"], saved = save(__S2__)
out["two_keys"] = bone_keys(saved)
out["two_state"] = {"max_key_frame": state().get("max_key_frame")}

# 判据三：两份在同一帧同一根骨上撞到时，值来自后导入的那份；撞不到的那一份照旧留着。
a_session(__MODEL__)
call("open_motion", path=__A__)
call("set_frame", frame=__CURSOR__)
call("open_motion", path=__A__)
call("set_frame", frame=0)
out["collide_second"] = call("open_motion", path=__B__)
out["collide_saved"], saved = save(__S3__)
out["collide_keys"] = bone_keys(saved)

# 判据四：镜头轨的导入同样平移并合并。
call("new_project")
call("open_session", start=0)
call("set_frame", frame=0)
out["camera_first"] = call("open_camera", path=__CAMERA__)
out["camera_first_saved"], saved = save(__S4__)
out["camera_first_keys"] = camera_keys(saved)
call("set_frame", frame=__CURSOR__)
out["camera_second"] = call("open_camera", path=__CAMERA__)
out["camera_second_saved"], saved = save(__S5__)
out["camera_second_keys"] = camera_keys(saved)
call("set_frame", frame=0)
out["camera_third"] = call("open_camera", path=__CAMERA_B__)
out["camera_third_saved"], saved = save(__S6__)
out["camera_third_keys"] = camera_keys(saved)

# 判据五：撤销一次回到导入之前。脚本里的一格由 push_checkpoint 落下：导入之前一格、导入之后一格。
a_session(__MODEL__)
call("set_frame", frame=__CURSOR__)
out["undo_before"] = state()
out["undo_step_before"] = call("push_checkpoint")
out["undo_import"] = call("open_motion", path=__A__)
out["undo_step_after"] = call("push_checkpoint")
out["undo_landed"] = state()
out["undo_call"] = call("undo")
out["undo_after"] = state()
out["undo_saved"], saved = save(__S7__)
out["undo_keys"] = bone_keys(saved)

# 判据六：平移会把帧号推出可表示范围时整次导入被拒绝，动作一个键都没变。
a_session(__MODEL__)
out["range_import"] = call("open_motion", path=__A__)
call("set_frame", frame=__CURSOR__)
out["range_before"] = state()
out["range_refused"] = call("open_motion", path=__HUGE__)
out["range_after"] = state()
out["range_saved"], saved = save(__S8__)
out["range_keys"] = bone_keys(saved)
# 同一份文件在留得出位置的那一帧上读得进来：被拒的是这次平移，不是这个文件。
a_session(__MODEL__)
out["huge_fits"] = call("open_motion", path=__HUGE__)
out["huge_state"] = {"max_key_frame": state().get("max_key_frame")}

print(__MARK__ + json.dumps(out, ensure_ascii=False))
"""


def a_motion_with_a_later_value(path, frame, translation):
    """同一份动作，只把某一帧那个骨键的平移换掉。"""
    with open(MOTION, "rb") as handle:
        body = bytearray(handle.read())
    at = a_bone_record_offset(body, frame)
    body[at + 19:at + 31] = struct.pack("<3f", *translation)
    with open(path, "wb") as handle:
        handle.write(bytes(body))
    return path


def a_motion_with_a_far_key(path, frame):
    with open(MOTION, "rb") as handle:
        body = bytearray(handle.read())
    at = a_bone_record_offset(body, SECOND_FRAME)
    body[at + 15:at + 19] = struct.pack("<I", frame)
    with open(path, "wb") as handle:
        handle.write(bytes(body))
    return path


def a_camera_with_a_later_distance(path, frame, distance):
    with open(CAMERA, "rb") as handle:
        body = bytearray(handle.read())
    for at in camera_record_offsets(body):
        if struct.unpack_from("<I", body, at)[0] == frame:
            body[at + 4:at + 8] = struct.pack("<f", distance)
            break
    with open(path, "wb") as handle:
        handle.write(bytes(body))
    return path


def bone_records(body):
    count = struct.unpack_from("<i", body, 50)[0]
    return [54 + index * 111 for index in range(count)]


def a_bone_record_offset(body, frame):
    for at in bone_records(body):
        if struct.unpack_from("<I", body, at + 15)[0] == frame:
            return at
    raise AssertionError("the source motion carries no bone key at frame %d" % (frame,))


def camera_record_offsets(body):
    bones = struct.unpack_from("<i", body, 50)[0]
    at = 54 + bones * 111
    morphs = struct.unpack_from("<i", body, at)[0]
    at += 4 + morphs * 23
    count = struct.unpack_from("<i", body, at)[0]
    at += 4
    return [at + index * 61 for index in range(count)]


def script_of():
    body = DOOR.replace("__MODEL__", repr(MODEL)).replace("__CAMERA__", repr(CAMERA))
    body = body.replace("__A__", repr(MOTION)).replace("__B__", repr(MOTION_B))
    body = body.replace("__CAMERA_B__", repr(CAMERA_B)).replace("__HUGE__", repr(HUGE))
    body = body.replace("__CURSOR__", repr(CURSOR))
    for index in range(1, 9):
        body = body.replace("__S%d__" % index, repr(os.path.join(TMP, "saved-%d.json" % index)))
    return body.replace("__MARK__", repr(MARK))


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


_ARMS = {}


def the_door_arm():
    if "run" in _ARMS:
        return _ARMS["run"]
    os.makedirs(TMP, exist_ok=True)
    a_motion_with_a_later_value(MOTION_B, SECOND_FRAME, LATER_TRANSLATION)
    a_camera_with_a_later_distance(CAMERA_B, CAMERA_FRAMES[1], LATER_DISTANCE)
    a_motion_with_a_far_key(HUGE, HUGE_FRAME)
    host = PortOnAHostWithNoWindow(label="t483-door")
    try:
        block = ran(host, script_of(), "the door arm")
    finally:
        host.close()
    _ARMS["run"] = block
    return block


def fast_text(value):
    return fold(json.dumps(value, ensure_ascii=False)) if value is not None else ""


def frames_of(keys):
    return sorted({key.get("frame") for key in keys or []})


def translation_at(keys, frame):
    for key in keys or []:
        if key.get("frame") == frame:
            return key.get("translation")
    return None


def shifted_problems(door):
    problems = []
    opened = door.get("shift") or {}
    data = opened.get("data") or {}
    if opened.get("ok") is not True:
        problems.append("站在第 100 帧导入动作被拒绝了：%r" % (opened.get("text"),))
        return problems
    keys = door.get("shift_keys") or []
    if frames_of(keys) != [CURSOR, CURSOR + SECOND_FRAME]:
        problems.append("首键在 0、第二键在 40 的动作在 100 帧上导入，落点是 %r，而它该从 100 起到 140"
                        % (frames_of(keys),))
    state = door.get("shift_state") or {}
    if state.get("frame") != CURSOR:
        problems.append("导入之后当前帧读作 %r，而导入时它站在 %d" % (state.get("frame"), CURSOR))
    if state.get("max_key_frame") != CURSOR + SECOND_FRAME:
        problems.append("导入之后最大有键帧是 %r，而落点该到 %d"
                        % (state.get("max_key_frame"), CURSOR + SECOND_FRAME))
    if data.get("shift_frames") != CURSOR:
        problems.append("答案里的平移量是 %r，而这一趟把每个键都挪了 %d 帧"
                        % (data.get("shift_frames"), CURSOR))
    if data.get("bone_keys") != 2:
        problems.append("答案说落地的骨键是 %r 个，而这一趟带进来两个" % (data.get("bone_keys"),))
    if translation_at(keys, CURSOR + SECOND_FRAME) != [0.0, -1.0, 0.5]:
        problems.append("落在第 140 帧那个键的平移是 %r，而源文件第 40 帧那个键是 [0.0, -1.0, 0.5]"
                        % (translation_at(keys, CURSOR + SECOND_FRAME),))
    return problems


def both_imports_problems(door):
    problems = []
    for name, what in (("two_first", "第一份"), ("two_second", "第二份")):
        opened = door.get(name) or {}
        if opened.get("ok") is not True:
            problems.append("导入%s动作被拒绝了：%r" % (what, opened.get("text"),))
            return problems
    if (door.get("two_second") or {}).get("data", {}).get("shift_frames") != CURSOR:
        problems.append("第二份的平移量读作 %r，而它是在第 %d 帧上导入的"
                        % ((door.get("two_second") or {}).get("data", {}).get("shift_frames"), CURSOR))
    keys = door.get("two_keys") or []
    if frames_of(keys) != [FIRST_FRAME, SECOND_FRAME, CURSOR, CURSOR + SECOND_FRAME]:
        problems.append("先后导入两份动作之后键落在 %r，而两份的键都该在 [0, 40, 100, 140]（第二份不删掉第一份）"
                        % (frames_of(keys),))
    if translation_at(keys, SECOND_FRAME) != [0.0, -1.0, 0.5]:
        problems.append("第一份在第 40 帧上的平移变成了 %r，而它该原样是 [0.0, -1.0, 0.5]"
                        % (translation_at(keys, SECOND_FRAME),))
    if translation_at(keys, CURSOR + SECOND_FRAME) != [round(value, 6) for value in LATER_TRANSLATION]:
        problems.append("第二份落在第 140 帧上的平移是 %r，而它该是 %r"
                        % (translation_at(keys, CURSOR + SECOND_FRAME), list(LATER_TRANSLATION)))
    if (door.get("two_state") or {}).get("max_key_frame") != CURSOR + SECOND_FRAME:
        problems.append("两份导入之后最大有键帧是 %r，而它该是 %d"
                        % ((door.get("two_state") or {}).get("max_key_frame"), CURSOR + SECOND_FRAME))
    return problems


def collision_problems(door):
    problems = []
    opened = door.get("collide_second") or {}
    if opened.get("ok") is not True:
        problems.append("同一帧上再导入一份动作被拒绝了：%r" % (opened.get("text"),))
        return problems
    keys = door.get("collide_keys") or []
    wanted = [FIRST_FRAME, SECOND_FRAME, CURSOR, CURSOR + SECOND_FRAME]
    if frames_of(keys) != wanted:
        problems.append("第一份先在第 0 帧、再在第 %d 帧导入，第三趟撞在第 0 帧上，键落在 %r，而它该是 %r"
                        % (CURSOR, frames_of(keys), wanted))
    landed = translation_at(keys, SECOND_FRAME)
    if landed != [round(value, 6) for value in LATER_TRANSLATION]:
        problems.append("撞在第 40 帧上的那个键的平移是 %r，而它该是后导入那份的 %r（旧的那份是 [0.0, -1.0, 0.5]）"
                        % (landed, list(LATER_TRANSLATION)))
    if translation_at(keys, CURSOR + SECOND_FRAME) != [0.0, -1.0, 0.5]:
        problems.append("没撞上的第 %d 帧那个键的平移变成了 %r，而它该原样是 [0.0, -1.0, 0.5]"
                        % (CURSOR + SECOND_FRAME, translation_at(keys, CURSOR + SECOND_FRAME)))
    return problems


def camera_problems(door):
    problems = []
    for name, what in (("camera_first", "第一次"), ("camera_second", "第二次"), ("camera_third", "第三次")):
        opened = door.get(name) or {}
        if opened.get("ok") is not True:
            problems.append("%s导入镜头轨被拒绝了：%r" % (what, opened.get("text"),))
            return problems
    if (door.get("camera_first") or {}).get("data", {}).get("shift_frames") != 0:
        problems.append("站在第 0 帧导入镜头轨，平移量读作 %r"
                        % ((door.get("camera_first") or {}).get("data", {}).get("shift_frames"),))
    if (door.get("camera_second") or {}).get("data", {}).get("shift_frames") != CURSOR:
        problems.append("站在第 %d 帧导入镜头轨，平移量读作 %r"
                        % (CURSOR, (door.get("camera_second") or {}).get("data", {}).get("shift_frames")))
    if (door.get("camera_second") or {}).get("data", {}).get("camera_keys") != len(CAMERA_FRAMES):
        problems.append("答案说落地的镜头键是 %r 个，而这一趟带进来 %d 个"
                        % ((door.get("camera_second") or {}).get("data", {}).get("camera_keys"), len(CAMERA_FRAMES)))
    first = [pair[0] for pair in door.get("camera_first_keys") or []]
    if first != list(CAMERA_FRAMES):
        problems.append("站在第 0 帧导入镜头轨，键落在 %r，而它该是 %r" % (first, list(CAMERA_FRAMES)))
    both = [pair[0] for pair in door.get("camera_second_keys") or []]
    wanted = list(CAMERA_FRAMES) + [frame + CURSOR for frame in CAMERA_FRAMES]
    if sorted(both) != sorted(wanted):
        problems.append("先在第 0 帧、再在第 %d 帧导入同一份镜头轨，键落在 %r，而两份都该在 %r"
                        % (CURSOR, both, sorted(wanted)))
    merged = door.get("camera_third_keys") or []
    if sorted(pair[0] for pair in merged) != sorted(wanted):
        problems.append("在撞上的那一帧上再导入一份镜头轨，键落在 %r，而它该与上一趟同一组 %r"
                        % (sorted(pair[0] for pair in merged), sorted(wanted)))
    landed = [pair[1] for pair in merged if pair[0] == CAMERA_FRAMES[1]]
    if landed != [LATER_DISTANCE]:
        problems.append("撞在第 %d 帧上的镜头键，距离读作 %r，而它该是后导入那份的 %r"
                        % (CAMERA_FRAMES[1], landed, LATER_DISTANCE))
    return problems


def undo_problems(door):
    problems = []
    opened = door.get("undo_import") or {}
    if opened.get("ok") is not True:
        problems.append("导入动作被拒绝了：%r" % (opened.get("text"),))
        return problems
    before = (door.get("undo_before") or {}).get("edit_identity")
    landed = (door.get("undo_landed") or {}).get("edit_identity")
    after = (door.get("undo_after") or {}).get("edit_identity")
    if before == landed:
        problems.append("导入前后编辑数据的身份一样（%r），这一趟没有落地" % (before,))
    if after != before:
        problems.append("撤销一次之后编辑数据的身份是 %r，而导入之前是 %r" % (after, before))
    if (door.get("undo_call") or {}).get("ok") is not True:
        problems.append("撤销被拒绝了：%r" % (fast_text(door.get("undo_call")),))
    steps = ((door.get("undo_step_after") or {}).get("data") or {}).get("undo_depth")
    landed_steps = ((door.get("undo_step_before") or {}).get("data") or {}).get("undo_depth")
    if isinstance(steps, int) and isinstance(landed_steps, int) and steps - landed_steps != 1:
        problems.append("一次导入落下 %r 格撤销，而它该是一格" % (steps - landed_steps,))
    if door.get("undo_keys"):
        problems.append("撤销一次之后动作里还剩 %r 个键，而导入之前它一个都没有" % (door.get("undo_keys"),))
    return problems


def range_problems(door):
    problems = []
    before = door.get("range_before") or {}
    refused = door.get("range_refused") or {}
    after = door.get("range_after") or {}
    if refused.get("ok") is not False:
        problems.append("平移会把键推到帧号之外的导入被接受了：%r" % (fast_text(refused),))
    else:
        text = (refused.get("text") or "") + (refused.get("error") or "")
        if "2147483647" not in text:
            problems.append("被拒绝的答案没有点名帧号的上界：%r" % (fold(text),))
    if after.get("edit_identity") != before.get("edit_identity"):
        problems.append("被拒绝的导入改了动作：身份从 %r 变成 %r"
                        % (before.get("edit_identity"), after.get("edit_identity")))
    if after.get("undo_depth") != before.get("undo_depth"):
        problems.append("被拒绝的导入动了撤销栈：深度从 %r 变成 %r"
                        % (before.get("undo_depth"), after.get("undo_depth")))
    if frames_of(door.get("range_keys")) != [FIRST_FRAME, SECOND_FRAME]:
        problems.append("被拒绝的导入之后动作里的键是 %r，而它该还是那一份的 [0, 40]"
                        % (frames_of(door.get("range_keys")),))
    fits = door.get("huge_fits") or {}
    if fits.get("ok") is not True:
        problems.append("同一份文件在留得出位置的那一帧上也被拒绝了：%r" % (fits.get("text"),))
    elif (door.get("huge_state") or {}).get("max_key_frame") != HUGE_FRAME:
        problems.append("同一份文件在起始帧上导入，最大有键帧是 %r，而它该是 %d"
                        % ((door.get("huge_state") or {}).get("max_key_frame"), HUGE_FRAME))
    return problems


class ImportingMergesAtTheCurrentFrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.door = the_door_arm()

    def test_the_keys_land_at_the_current_frame(self):
        problems = shifted_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] shift: keys=%r data=%r" % (frames_of(self.door["shift_keys"]),
                                                (self.door["shift"] or {}).get("data")))

    def test_a_second_import_keeps_the_first(self):
        problems = both_imports_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] two: keys=%r" % (frames_of(self.door["two_keys"]),))

    def test_a_collision_takes_the_later_import(self):
        problems = collision_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] collision: keys=%r at_40=%r" % (frames_of(self.door["collide_keys"]),
                                                     translation_at(self.door["collide_keys"], SECOND_FRAME)))

    def test_the_camera_track_is_shifted_and_merged(self):
        problems = camera_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] camera: first=%r both=%r" % ([pair[0] for pair in self.door["camera_first_keys"]],
                                                   [pair[0] for pair in self.door["camera_second_keys"]]))

    def test_one_undo_goes_back_to_before_the_import(self):
        problems = undo_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] undo: before=%r after=%r" % ((self.door["undo_before"] or {}).get("edit_identity"),
                                                   (self.door["undo_after"] or {}).get("edit_identity")))

    def test_a_shift_out_of_the_frame_range_is_refused_whole(self):
        problems = range_problems(self.door)
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T483] range: refused=%r keys=%r" % ((self.door["range_refused"] or {}).get("ok"),
                                                    frames_of(self.door["range_keys"])))


class TheDoctoredReadingsGoRedTest(unittest.TestCase):
    """反证只改判据这一侧的读数。"""

    def test_keys_left_at_their_own_frames_are_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["shift_keys"] = [{"track": "a", "frame": 0, "translation": [0.0, 0.0, 0.0]},
                              {"track": "a", "frame": 40, "translation": [0.0, -1.0, 0.5]}]
        problems = shifted_problems(door)
        self.assertTrue(problems, "键留在源文件自己的帧上被接受了")
        self.assertIn("该从 100 起", " ".join(problems))
        print("[T483] counter-proof (keys not shifted): %s" % problems[-1][:220])

    def test_a_shift_the_answer_does_not_report_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["shift"]["data"]["shift_frames"] = 0
        problems = shifted_problems(door)
        self.assertTrue(problems, "答案报的平移量不是这一趟挪的帧数被接受了")
        self.assertIn("平移量", " ".join(problems))
        print("[T483] counter-proof (the shift not reported): %s" % problems[-1][:220])

    def test_a_second_import_that_wipes_the_first_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["two_keys"] = [key for key in door["two_keys"] if key["frame"] >= CURSOR]
        problems = both_imports_problems(door)
        self.assertTrue(problems, "第二份把第一份删掉的导入被接受了")
        self.assertIn("第二份不删掉第一份", " ".join(problems))
        print("[T483] counter-proof (the first import wiped): %s" % problems[-1][:220])

    def test_a_collision_that_keeps_the_older_value_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        for key in door["collide_keys"]:
            if key["frame"] == SECOND_FRAME:
                key["translation"] = [0.0, -1.0, 0.5]
        problems = collision_problems(door)
        self.assertTrue(problems, "撞在同一帧上却留着旧值的导入被接受了")
        self.assertIn("后导入那份", " ".join(problems))
        print("[T483] counter-proof (the older value kept): %s" % problems[-1][:220])

    def test_a_collision_that_takes_the_whole_motion_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["collide_keys"] = [key for key in door["collide_keys"] if key["frame"] < CURSOR]
        problems = collision_problems(door)
        self.assertTrue(problems, "整份替换掉旧动作的导入被接受了")
        self.assertIn("键落在", " ".join(problems))
        print("[T483] counter-proof (the whole motion replaced): %s" % problems[-1][:220])

    def test_a_camera_track_that_replaces_the_old_one_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["camera_second_keys"] = [pair for pair in door["camera_second_keys"] if pair[0] >= CURSOR]
        problems = camera_problems(door)
        self.assertTrue(problems, "第二次导入镜头轨把第一次整份换掉的被接受了")
        self.assertIn("两份都该在", " ".join(problems))
        print("[T483] counter-proof (the camera track replaced): %s" % problems[-1][:220])

    def test_an_undo_that_stays_where_it_was_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["undo_after"]["edit_identity"] = door["undo_landed"]["edit_identity"]
        door["undo_keys"] = door["undo_keys"] or [{"track": "a", "frame": CURSOR, "translation": [0, 0, 0]}]
        problems = undo_problems(door)
        self.assertTrue(problems, "撤销一次却停在导入之后的读数被接受了")
        self.assertIn("导入之前", " ".join(problems))
        print("[T483] counter-proof (undo stayed where it was): %s" % problems[-1][:220])

    def test_a_refused_import_that_lands_anyway_is_red(self):
        door = json.loads(json.dumps(the_door_arm()))
        door["range_refused"] = {"ok": True, "data": {}, "error": ""}
        problems = range_problems(door)
        self.assertTrue(problems, "把推出帧号的导入判成跑通的读数被接受了")
        self.assertIn("被接受了", " ".join(problems))
        print("[T483] counter-proof (the refused import landed): %s" % problems[-1][:220])


if __name__ == "__main__":
    unittest.main(verbosity=2)
