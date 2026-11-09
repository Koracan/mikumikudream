#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 这一支的窗口那一半判的是时间视图自己那一档持有的行、画出来的菱形与两次按键（点菱形、Delete）——
#   行集合与单元格只在建了那块控件的进程里存在，没有窗口的宿主答不出这一格。
"""票 04：一条镜头键删得掉。

三族：

一、命名算子（没有窗口的宿主）：motion_delete_camera_key 是产品自己算子表里那一条（名字、参数、可写），
   一次调用只删那一帧的那一条键；前后帧的键逐格不动；一条键恰是一条撤销项，撤销之后那条键回来、工程文件
   逐字节相同。期望的帧与数值来自 assets/fixtures/camera-only.vmd 自己的字节（fixture_bytes 解出来的镜头段），
   不是被测实现报出来的。

二、时间视图（一次窗口）：选中相机那一行之后，时间视图默认那一档也把镜头那一行算成"选中的行"；点它的
   菱形跳帧并选中那一条键；按 Delete 只删那一条；一条键一条撤销，撤销之后工程文件逐字节回到删之前。
   这一族与第一族判的是同一件事的两条门：脚本叫得到的那条与时间视图走的那条。

三、乱序的轨道（没有窗口的宿主）：工程文件按轨道顺序写盘，而 VMD 的镜头段按文件里的记录顺序读进来。
   把资产自己的三条记录换一个顺序写回一份 VMD，那条轨就不是帧序；删掉第一条再撤销，它必须回到原来那个
   位置（按帧序放回去会红），工程文件逐字节相同。

四、物理世界那一格（没有窗口的宿主）：一条镜头键不驱动任何一根骨，所以写它、撤销这次写、删一条、撤销
   这次删，四条路都要让世界站着的地方与它的陈旧标记一格不动；对照是一根根骨上的键，它必须让那一格动起来。

五、反证：每个正控配一条从盘上伪造的读数（把删掉的那条键塞回去、把撤销回来的那份改一个数、把撤销回来的
   那条轨按帧序重排、把两次读数换成同一份、把碰得到世界的那一次读数塞进镜头那一条路），同一个判定函数
   必须点名。
"""
import json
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

import fixture_bytes as fb  # noqa: E402
import tmp_root  # noqa: E402
from api_json_support import operator_face  # noqa: E402
from control_port_support import run_code  # noqa: E402
from door_support import door_script  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

TMP = tmp_root.tmp_dir("t391-camera-key")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
CAMERA = os.path.join(FIXTURES, "camera-only.vmd")
CONTENT = os.path.join(FIXTURES, "content-rich.pmx")
MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
OPERATOR = "motion_delete_camera_key"
WORLD_FRAME = 10


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def fixture_track():
    """镜头那段在资产字节里的样子：帧与每一条记录（期望值只有这一个来源）。"""
    parsed = fb.vmd(read_bytes(CAMERA))
    frames = [int(frame) for frame in parsed["camera_keys"]]
    if len(frames) < 3:
        raise AssertionError("%s carries %d camera key(s): this module needs at least three so that the keys"
                             " around the deleted one are judged" % (CAMERA, len(frames)))
    return frames


TRACK_FRAMES = fixture_track()
DELETED_FRAME = TRACK_FRAMES[len(TRACK_FRAMES) // 2]


def the_models_root_bone():
    """资产自己那份 PMX 的根骨名字（对照那一条键写在这根骨上）。"""
    bones = fb.pmx(read_bytes(CONTENT))["bones"]
    roots = [bone for bone in bones if int(bone["parent"]) < 0]
    if not roots:
        raise AssertionError("%s carries no root bone (parent < 0): this module's control has nothing to write"
                             % (CONTENT,))
    return str(roots[0]["name"])


ROOT_BONE = the_models_root_bone()

#   世界那一臂要一根真的碰得到物理的骨：content-rich 一个刚体都没有，所以那一臂换成振子样机，写它那根带刚体
#   的骨的上一根（世界读得到它）。
PHYSICS_MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
PHYSICS_MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
PHYSICS_BONE = u"\u652f\u70b9"


def camera_keys_of(path):
    document = read_json(path)
    if not isinstance(document, dict):
        raise AssertionError("%s is not a JSON object" % path)
    return (document.get("scene") or {}).get("camera_keys") or []


def camera_frames(keys):
    return [int(key.get("frame")) for key in keys]


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())
    return joined[:limit]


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


def state_of(port):
    answer = run_operator(port, "state")
    if answer.get("exit_code") != 0:
        raise AssertionError("the state reading was refused: %s" % fold(answer.get("text")))
    data = dict(answer.get("data") or {})
    #   世界那一格只剩诊断读数：重建了几次。位置与世界旧不旧两格随票 05 一起删了（那是世界自己的内部账）。
    rebuilt = run_operator(port, "world_diagnostics")
    if rebuilt.get("exit_code") != 0:
        raise AssertionError("the world diagnostics reading was refused: %s" % fold(rebuilt.get("text")))
    data["world_rebuilds"] = (rebuilt.get("data") or {}).get("rebuilds")
    data["world_substeps"] = (rebuilt.get("data") or {}).get("substeps")
    return data


def refused_or_ok(label, answer):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused: %s" % (label, fold(answer.get("text"))))
    return answer


def ran_or_raise(label, answer):
    if not answer.get("ok"):
        raise AssertionError("%s did not run: %s" % (label, answer.get("said") or answer))
    return answer


def delete_problems(before_keys, after_keys, deleted_frame):
    """一次删键之后轨道该长什么样：那一帧那一条没了，别的每一条逐格不动。"""
    problems = []
    gone = [key for key in before_keys if int(key.get("frame")) == deleted_frame]
    if len(gone) != 1:
        problems.append("the reading before the delete does not carry exactly one camera key at frame %d (it"
                        " carries %d), so this comparison judges nothing" % (deleted_frame, len(gone)))
    kept = [key for key in before_keys if int(key.get("frame")) != deleted_frame]
    if camera_frames(after_keys) != camera_frames(kept):
        problems.append("the frames after the delete are %r and the keys the delete leaves behind are %r"
                        % (camera_frames(after_keys), camera_frames(kept)))
    for wanted, got in zip(kept, after_keys):
        if wanted != got:
            problems.append("the camera key at frame %r is not the key that was there before the delete: %r -> %r"
                            % (wanted.get("frame"), wanted, got))
    return problems


def undo_problems(before_keys, undone_keys):
    """一条撤销之后那条轨该逐格回到删之前那一份（顺序也是它自己的顺序）。"""
    problems = []
    if undone_keys != before_keys:
        problems.append("one undo did not put the very track back: after the undo the frames are %r and the values"
                        " are %r" % (camera_frames(undone_keys), undone_keys))
    return problems


def undo_step_problems(before_state, after_state, undone_state):
    """一条键一条撤销项：删的那一下恰深一格、光标前进一格，撤销一格退回原处。"""
    problems = []
    depth_before, depth_after = int(before_state["undo_depth"]), int(after_state["undo_depth"])
    cursor_before, cursor_after = int(before_state["undo_cursor"]), int(after_state["undo_cursor"])
    if depth_after != depth_before + 1:
        problems.append("one delete landed %d undo entry(ies) instead of one (depth %d -> %d)"
                        % (depth_after - depth_before, depth_before, depth_after))
    if cursor_after != cursor_before + 1:
        problems.append("one delete moved the undo cursor by %d step(s) instead of one (%d -> %d)"
                        % (cursor_after - cursor_before, cursor_before, cursor_after))
    if int(undone_state["undo_cursor"]) != cursor_before:
        problems.append("one undo did not step the cursor back where the delete started (cursor %d, the delete"
                        " started at %d)" % (int(undone_state["undo_cursor"]), cursor_before))
    if int(undone_state["undo_depth"]) != depth_after:
        problems.append("one undo threw the entry away instead of stepping over it (depth %d -> %d)"
                        % (depth_after, int(undone_state["undo_depth"])))
    return problems


_HEADLESS = []


def the_headless_run():
    """没有窗口的宿主上一整串：开空工程、装镜头轨、存盘、删一条、存盘、撤销、存盘。"""
    if _HEADLESS:
        return _HEADLESS[0]
    before = work("script-before.project.json")
    after = work("script-after.project.json")
    undone = work("script-undone.project.json")
    port = PortOnAHostWithNoWindow(label="t391-one-camera-key")
    if port.port is None:
        raise AssertionError("the background host opened no control port at all")
    try:
        run_operator(port, "new_project")
        opened = run_operator(port, "open_camera", params={"path": CAMERA})
        run_operator(port, "save_project", params={"path": before})
        state_before = state_of(port)
        deleted = run_operator(port, OPERATOR, params={"frame": DELETED_FRAME})
        run_operator(port, "save_project", params={"path": after})
        state_after = state_of(port)
        undone_answer = run_operator(port, "undo")
        run_operator(port, "save_project", params={"path": undone})
        state_undone = state_of(port)
    finally:
        port.close()
    _HEADLESS.append({"opened": opened, "deleted": deleted, "undone_answer": undone_answer,
                      "before": before, "after": after, "undone": undone,
                      "state_before": state_before, "state_after": state_after, "state_undone": state_undone})
    return _HEADLESS[0]


def an_unsorted_camera_file():
    """资产自己的镜头记录换一个顺序写回一份 VMD：轨道序不是帧序（期望值仍是那些记录自己的帧）。"""
    data = read_bytes(CAMERA)
    start, end = fb.camera_section_bounds(data)
    stride = fb.VMD_CAMERA_STRIDE
    count = (end - start - 4) // stride
    records = [data[start + 4 + index * stride:start + 4 + (index + 1) * stride] for index in range(count)]
    order = [1, 0] + list(range(2, count))
    path = work("camera-unsorted.vmd")
    with open(path, "wb") as handle:
        handle.write(data[:start] + count.to_bytes(4, "little") +
                     b"".join(records[index] for index in order) + data[end:])
    return path, [int.from_bytes(records[index][:4], "little") for index in order]


_UNSORTED = []


def the_unsorted_run():
    """没有窗口的宿主上一整串：装一条乱序的轨道、删掉第一条、撤销，存三次盘。"""
    if _UNSORTED:
        return _UNSORTED[0]
    track, expected = an_unsorted_camera_file()
    before = work("unsorted-before.project.json")
    after = work("unsorted-after.project.json")
    undone = work("unsorted-undone.project.json")
    port = PortOnAHostWithNoWindow(label="t391-unsorted-track")
    if port.port is None:
        raise AssertionError("the background host opened no control port at all")
    try:
        run_operator(port, "new_project")
        opened = run_operator(port, "open_camera", params={"path": track})
        run_operator(port, "save_project", params={"path": before})
        deleted = run_operator(port, OPERATOR, params={"frame": expected[0]})
        run_operator(port, "save_project", params={"path": after})
        undone_answer = run_operator(port, "undo")
        run_operator(port, "save_project", params={"path": undone})
    finally:
        port.close()
    _UNSORTED.append({"track": track, "expected": expected, "opened": opened, "deleted": deleted,
                      "deleted_frame": expected[0], "undone_answer": undone_answer,
                      "before": before, "after": after, "undone": undone})
    return _UNSORTED[0]


def world_problems(before, after, what):
    """世界那一格：这一笔碰不到它时，它建过几次一格都不许动（镜头轨不驱动任何一根骨）。"""
    problems = []
    if after.get("world_rebuilds") != before.get("world_rebuilds"):
        problems.append("%s moved the world's build count from %r to %r: a camera key drives no bone, so the world"
                        " the session holds must not be rebuilt"
                        % (what, before.get("world_rebuilds"), after.get("world_rebuilds")))
    return problems


def the_world_was_rebuilt(before, after):
    """一条真的碰得到世界的编辑：世界被重建了一次（导出预览从种子那一帧重跑）。"""
    return after.get("world_rebuilds") != before.get("world_rebuilds")


_WORLD = []


def the_world_run():
    """没有窗口的宿主上一整串：走一步让世界站着，写一条镜头键、撤销、删一条、撤销，最后写一条骨键当对照。"""
    if _WORLD:
        return _WORLD[0]
    port = PortOnAHostWithNoWindow(label="t391-world")
    if port.port is None:
        raise AssertionError("the background host opened no control port at all")
    try:
        run_operator(port, "new_project")
        #   这一臂要判世界那一格：先把物理打开，世界才存在（没有世界时"碰不到它"这句话没有对象）。
        run_operator(port, "switch_physics", params={"on": "on"})
        run_operator(port, "add_model", params={"path": PHYSICS_MODEL})
        run_operator(port, "open_motion", params={"path": PHYSICS_MOTION})
        run_operator(port, "open_camera", params={"path": CAMERA})
        walked = run_operator(port, "set_frame", params={"frame": WORLD_FRAME})
        standing = state_of(port)
        wrote = run_operator(port, "camera_set_key",
                             params={"frame": DELETED_FRAME + 30, "look_at": "0,10,0", "angle": "0,0,0",
                                     "distance": "-30", "fov": "30", "perspective": "on"})
        after_write = state_of(port)
        undid_the_write = run_operator(port, "undo")
        after_write_undo = state_of(port)
        removed = run_operator(port, OPERATOR, params={"frame": DELETED_FRAME})
        after_delete = state_of(port)
        undid_the_delete = run_operator(port, "undo")
        after_delete_undo = state_of(port)
        bone = run_operator(port, "motion_set_key",
                            params={"bone": PHYSICS_BONE, "frame": WORLD_FRAME, "translation": "0.01,0,0"})
        #   世界那一格只在有人要它的时候才动：这一问再读一次这一帧，键变没变由它自报。
        run_operator(port, "set_frame", params={"frame": WORLD_FRAME})
        after_bone = state_of(port)
    finally:
        port.close()
    _WORLD.append({"walked": walked, "standing": standing, "wrote": wrote, "after_write": after_write,
                   "undid_the_write": undid_the_write, "after_write_undo": after_write_undo,
                   "removed": removed, "after_delete": after_delete, "undid_the_delete": undid_the_delete,
                   "after_delete_undo": after_delete_undo, "bone": bone, "after_bone": after_bone})
    return _WORLD[0]


class TheNamedOperatorDeletesOneCameraKeyTest(unittest.TestCase):
    """脚本那一半：一条具名算子，一次调用一条键、一条撤销。"""

    @classmethod
    def setUpClass(cls):
        cls.measure = the_headless_run()
        refused_or_ok("open_camera", cls.measure["opened"])

    def test_the_operator_is_the_products_own_named_door(self):
        face = operator_face()
        self.assertIn(OPERATOR, face,
                      "the product's own operator table has no %r: a camera key would have no named writer to call"
                      % OPERATOR)
        entry = face[OPERATOR]
        self.assertIs(entry.get("readonly"), False,
                      "%r is declared a reading (readonly=%r): a script could not delete a camera key through it"
                      % (OPERATOR, entry.get("readonly")))
        names = [str(param.get("name")) for param in entry.get("params") or []]
        self.assertEqual(names, ["frame"], "the operator declares the parameters %r and this module judges the"
                                           " one that names the frame" % (names,))

    def test_one_call_deletes_the_key_at_that_frame_and_no_other(self):
        refused_or_ok(OPERATOR, self.measure["deleted"])
        before_keys = camera_keys_of(self.measure["before"])
        after_keys = camera_keys_of(self.measure["after"])
        print("[T391-script] frames before %r after %r (the fixture's own bytes say %r)"
              % (camera_frames(before_keys), camera_frames(after_keys), TRACK_FRAMES))
        self.assertEqual(camera_frames(before_keys), TRACK_FRAMES,
                         "the track the product saved before the delete is not the fixture's own track: %r"
                         % (camera_frames(before_keys),))
        problems = delete_problems(before_keys, after_keys, DELETED_FRAME)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_key_is_exactly_one_undo_step(self):
        problems = undo_step_problems(self.measure["state_before"], self.measure["state_after"], self.measure["state_undone"])
        print("[T391-undo] depth %r -> %r -> %r"
              % (self.measure["state_before"]["undo_depth"], self.measure["state_after"]["undo_depth"],
                 self.measure["state_undone"]["undo_depth"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_undo_puts_the_key_back_bit_identically(self):
        refused_or_ok("undo", self.measure["undone_answer"])
        before_keys = camera_keys_of(self.measure["before"])
        undone_keys = camera_keys_of(self.measure["undone"])
        self.assertEqual(undo_problems(before_keys, undone_keys), [], "\n".join(undo_problems(before_keys, undone_keys)))
        self.assertEqual(read_bytes(self.measure["undone"]), read_bytes(self.measure["before"]),
                         "one undo did not leave the project file byte for byte as it was before the delete:"
                         " the saved document moved although no other edit happened")

    def test_a_camera_key_is_no_longer_refused(self):
        answer = self.measure["deleted"]
        self.assertNotEqual(answer.get("exit_code"), 2,
                            "deleting a camera key was REFUSED: %s" % fold(answer.get("text")))
        self.assertIs(answer.get("ok"), True, fold(answer.get("text")))


class TheTrackKeepsItsOwnOrderTest(unittest.TestCase):
    """乱序那一半：工程文件按轨道顺序写盘，撤销放回去的必须是原来那一个位置上的那一条。"""

    @classmethod
    def setUpClass(cls):
        cls.measure = the_unsorted_run()
        refused_or_ok("open_camera", cls.measure["opened"])

    def test_the_track_is_the_files_own_record_order(self):
        before_keys = camera_keys_of(self.measure["before"])
        print("[T391-order] frames %r (the file's own record order)" % (camera_frames(before_keys),))
        self.assertEqual(camera_frames(before_keys), self.measure["expected"],
                         "the scene's camera track is not the order the file carries: %r instead of %r"
                         % (camera_frames(before_keys), self.measure["expected"]))

    def test_one_undo_puts_the_key_back_at_its_own_position(self):
        refused_or_ok(OPERATOR, self.measure["deleted"])
        refused_or_ok("undo", self.measure["undone_answer"])
        before_keys = camera_keys_of(self.measure["before"])
        after_keys = camera_keys_of(self.measure["after"])
        undone_keys = camera_keys_of(self.measure["undone"])
        print("[T391-order] frames before %r after %r undone %r"
              % (camera_frames(before_keys), camera_frames(after_keys), camera_frames(undone_keys)))
        self.assertEqual(delete_problems(before_keys, after_keys, self.measure["deleted_frame"]), [],
                         "\n".join(delete_problems(before_keys, after_keys, self.measure["deleted_frame"])))
        problems = undo_problems(before_keys, undone_keys)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(read_bytes(self.measure["undone"]), read_bytes(self.measure["before"]),
                         "one undo did not leave the project file byte for byte as it was before the delete:"
                         " the key came back at another position of the track")


class TheCameraTrackIsNotPhysicsTest(unittest.TestCase):
    """物理世界那一格：写一条镜头键、撤销它、删一条、撤销它，四条路都说"碰不到世界"。"""

    @classmethod
    def setUpClass(cls):
        cls.measure = the_world_run()
        refused_or_ok("set_frame", cls.measure["walked"])

    def test_the_world_stands_before_any_camera_edit(self):
        print("[T391-world] standing rebuilds=%r" % (self.measure["standing"].get("world_rebuilds"),))
        self.assertGreaterEqual(self.measure["standing"].get("world_rebuilds") or 0, 1,
                                "no camera edit has happened yet and the world was never built: %r"
                                % (self.measure["standing"].get("world_rebuilds"),))
        self.assertGreater(self.measure["standing"].get("world_substeps") or 0, 0,
                           "no camera edit has happened yet and the world took no substep: the walk never ran it")

    def test_the_write_of_a_camera_key_keeps_the_world(self):
        refused_or_ok("camera_set_key", self.measure["wrote"])
        problems = world_problems(self.measure["standing"], self.measure["after_write"], "writing a camera key")
        print("[T391-world] write %r -> %r" % (self.measure["standing"].get("world_rebuilds"),
                                               self.measure["after_write"].get("world_rebuilds")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_undo_of_that_write_keeps_the_world(self):
        refused_or_ok("undo", self.measure["undid_the_write"])
        problems = world_problems(self.measure["after_write"], self.measure["after_write_undo"],
                                  "undoing the write of a camera key")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_delete_of_a_camera_key_keeps_the_world(self):
        refused_or_ok(OPERATOR, self.measure["removed"])
        problems = world_problems(self.measure["after_write_undo"], self.measure["after_delete"],
                                  "deleting a camera key")
        print("[T391-world] delete %r -> %r" % (self.measure["after_write_undo"].get("world_rebuilds"),
                                                self.measure["after_delete"].get("world_rebuilds")))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_undo_of_that_delete_keeps_the_world(self):
        refused_or_ok("undo", self.measure["undid_the_delete"])
        problems = world_problems(self.measure["after_delete"], self.measure["after_delete_undo"],
                                  "undoing the delete of a camera key")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_an_edit_that_really_reaches_the_world_moves_that_cell(self):
        refused_or_ok("motion_set_key", self.measure["bone"])
        print("[T391-world] bone key at %r -> %r" % (PHYSICS_BONE,
                                                              self.measure["after_bone"].get("world_rebuilds")))
        self.assertTrue(the_world_was_rebuilt(self.measure["standing"], self.measure["after_bone"]),
                        "a bone key on the root bone left the world's build count at %r (it was %r): this module's"
                        " control cannot move the cell it judges"
                        % (self.measure["after_bone"].get("world_rebuilds"),
                           self.measure["standing"].get("world_rebuilds")))


SCRIPT = '''
import json
import mmdm


def say(tag, payload):
    print(tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def said(name, **params):
    try:
        answer = mmdm.invoke_operator(name, **params)
    except BaseException as exc:
        return {"ok": False, "refused": True,
                "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "data": answer.get("data")}


def view():
    return mmdm.invoke_operator("time_view")["data"]


def cell():
    return mmdm.invoke_operator("state")["data"]


@DOOR@
say("SAID open", said("open_camera", path=@CAMERA@))
say("ROWS all", mmdm.invoke_operator("row_model")["data"])
say("SAID select", said("structure_row", row="camera:0"))
say("STATE selected", cell())
say("VIEW selected", view())
say("SAID click", said("time_cell", row="camera:0", frame=@FRAME@))
say("STATE clicked", cell())
say("VIEW clicked", view())
say("SAID savebefore", said("save_project", path=@BEFORE@))
say("SAID delete", said("time_key", key="delete"))
say("STATE deleted", cell())
say("VIEW deleted", view())
say("SAID saveafter", said("save_project", path=@AFTER@))
say("SAID undo", said("undo"))
say("STATE undone", cell())
say("VIEW undone", view())
say("SAID saveundone", said("save_project", path=@UNDONE@))
'''

TAG = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def write_script(body):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "camera-key-window.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def run_window():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
                 "MMDM_WINDOW_SYNC_HALF", "MMDM_OPERATOR_NO_ACCOUNTING", "MMDM_OPERATOR_READING_ARM"):
        env.pop(name, None)
    before = work("window-before.project.json")
    after = work("window-after.project.json")
    undone = work("window-undone.project.json")
    body = (SCRIPT.replace("@DOOR@", door_script(MODEL))
            .replace("@CAMERA@", repr(CAMERA))
            .replace("@FRAME@", str(DELETED_FRAME))
            .replace("@BEFORE@", repr(before))
            .replace("@AFTER@", repr(after))
            .replace("@UNDONE@", repr(undone)))
    script = write_script(body)
    proc = subprocess.run([environment.exe, "python", "--profile", "none", "--script", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)
    return proc, {"before": before, "after": after, "undone": undone}


_WINDOW = []


def the_window_run():
    if not _WINDOW:
        proc, paths = run_window()
        _WINDOW.append((proc, paths))
    return _WINDOW[0]


def readings(proc):
    out = []
    for line in (proc.stdout or "").splitlines():
        match = TAG.match(line.strip())
        if match is None:
            continue
        out.append((match.group("tag"), match.group("name"), json.loads(match.group("json"))))
    return out


def payload(proc, tag, name):
    for found_tag, found_name, data in readings(proc):
        if found_tag == tag and found_name == name:
            return data
    raise AssertionError("the script printed no %r reading for %r: %s" % (tag, name, fold(text_of(proc))))


def view(proc, name):
    return payload(proc, "VIEW", name)


def state(proc, name):
    return payload(proc, "STATE", name)


def said(proc, name):
    return payload(proc, "SAID", name)


def cells_of(reading, identity):
    return sorted((entry["identity"], int(entry["frame"])) for entry in reading.get("cells") or []
                  if entry["identity"] == identity)


class TheTimeViewDeletesTheCameraKeyItSelectedTest(unittest.TestCase):
    """时间视图那一半：默认那一档也认镜头那一行，点菱形选中那一条，Delete 只删它。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, cls.paths = the_window_run()
        if cls.proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s"
                                 % (cls.proc.returncode, fold(text_of(cls.proc))))
        ran_or_raise("open_camera", said(cls.proc, "open"))

    def test_the_camera_row_is_a_row_of_the_time_view_once_it_is_the_selection(self):
        selected = view(self.proc, "selected")
        identities = [str(identity) for identity in selected.get("identities") or []]
        print("[T391-rows] the time view holds %r once the camera is the selection" % (identities,))
        self.assertIn("camera:0", identities,
                      "the camera is the selection and the time view's default row set does not hold the camera"
                      " row: its diamonds cannot be clicked there (the rows are %r)" % (identities,))
        self.assertEqual(cells_of(selected, "camera:0"),
                         [("camera:0", frame) for frame in TRACK_FRAMES],
                         "the camera row's diamonds are not the camera track's own frames %r: %r"
                         % (TRACK_FRAMES, cells_of(selected, "camera:0")))

    def test_clicking_its_diamond_selects_that_key_and_moves_the_cursor(self):
        self.assertIs(said(self.proc, "select").get("ok"), True, fold(text_of(self.proc)))
        clicked = view(self.proc, "clicked")
        self.assertIs(said(self.proc, "click").get("ok"), True, fold(text_of(self.proc)))
        self.assertIs(clicked.get("selected_key_present"), True,
                      "clicking the camera row's diamond selected no key: %r" % (clicked,))
        self.assertEqual(clicked.get("selected_key_row"), "camera:0")
        self.assertEqual(int(clicked.get("selected_key_frame")), DELETED_FRAME)
        self.assertEqual(int(state(self.proc, "clicked")["frame"]), DELETED_FRAME,
                         "the cursor did not move onto the clicked camera key's frame")

    def test_the_delete_key_removes_that_one_key_and_no_other(self):
        self.assertIs(said(self.proc, "delete").get("ok"), True, fold(text_of(self.proc)))
        deleted = view(self.proc, "deleted")
        remaining = [frame for frame in TRACK_FRAMES if frame != DELETED_FRAME]
        self.assertEqual(cells_of(deleted, "camera:0"), [("camera:0", frame) for frame in remaining],
                         "the diamonds of the camera row after the Delete are %r; only frame %d had to go"
                         % (cells_of(deleted, "camera:0"), DELETED_FRAME))
        self.assertIs(deleted.get("selected_key_present"), False,
                      "the key is gone but the session still says one is selected")
        before_keys = camera_keys_of(self.paths["before"])
        after_keys = camera_keys_of(self.paths["after"])
        problems = delete_problems(before_keys, after_keys, DELETED_FRAME)
        print("[T391-window] frames before %r after %r" % (camera_frames(before_keys), camera_frames(after_keys)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_key_is_one_undo_step_at_the_widget(self):
        problems = undo_step_problems(state(self.proc, "clicked"), state(self.proc, "deleted"),
                                      state(self.proc, "undone"))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_one_undo_puts_the_key_back_bit_identically(self):
        self.assertIs(said(self.proc, "undo").get("ok"), True, fold(text_of(self.proc)))
        undone = view(self.proc, "undone")
        self.assertIn(("camera:0", DELETED_FRAME), cells_of(undone, "camera:0"),
                      "one undo did not put the camera diamond back at frame %d: %r"
                      % (DELETED_FRAME, cells_of(undone, "camera:0")))
        self.assertEqual(read_bytes(self.paths["undone"]), read_bytes(self.paths["before"]),
                         "one undo did not leave the project file byte for byte as it was before the Delete")
        before_keys = camera_keys_of(self.paths["before"])
        undone_keys = camera_keys_of(self.paths["undone"])
        self.assertEqual(undo_problems(before_keys, undone_keys), [], "\n".join(undo_problems(before_keys, undone_keys)))


def forged_document(source, victim, mutate):
    """把产品写出来的一份工程文件改坏：写在盘上，再原样读回来（反证从盘上的字节来）。"""
    document = read_json(source)
    keys = (document.get("scene") or {}).get("camera_keys") or []
    mutate(keys)
    path = work("forged-%s.project.json" % victim)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle)
    return path


class TheForgedReadingsGoRedTest(unittest.TestCase):
    """每一格正控配一条从外面伪造的读数：同一个判定函数必须叫。"""

    @classmethod
    def setUpClass(cls):
        cls.measure = the_headless_run()

    def control(self):
        before = camera_keys_of(self.measure["before"])
        after = camera_keys_of(self.measure["after"])
        undone = camera_keys_of(self.measure["undone"])
        return (delete_problems(before, after, DELETED_FRAME)
                + undo_problems(before, undone)
                + undo_step_problems(self.measure["state_before"], self.measure["state_after"], self.measure["state_undone"]))

    def test_the_control_arm_is_silent(self):
        self.assertEqual(self.control(), [],
                         "the control arm is red before any forgery: this module judges nothing")

    def test_a_track_that_still_holds_the_deleted_key_goes_red(self):
        before = camera_keys_of(self.measure["before"])
        after = camera_keys_of(self.measure["after"])
        gone = [key for key in before if int(key.get("frame")) == DELETED_FRAME]
        self.assertEqual(len(gone), 1, "the control reading does not carry the key this arm forges")

        def put_it_back(keys):
            keys.insert(min(1, len(keys)), gone[0])

        forged = camera_keys_of(forged_document(self.measure["after"], "delete-kept", put_it_back))
        problems = delete_problems(before, forged, DELETED_FRAME)
        self.assertNotEqual(problems, [], "a track the delete never touched was accepted as the track after the"
                                          " delete")
        print("[T391-forged-delete] %s" % fold(" / ".join(problems), 400))

    def test_a_track_that_lost_the_wrong_key_goes_red(self):
        before = camera_keys_of(self.measure["before"])
        after = camera_keys_of(self.measure["after"])
        other = [frame for frame in TRACK_FRAMES if frame not in (DELETED_FRAME, TRACK_FRAMES[-1])][0]

        def lose_the_other_one(keys):
            keys[:] = [key for key in keys if int(key.get("frame")) != other]
            keys.append([key for key in before if int(key.get("frame")) == DELETED_FRAME][0])

        forged = camera_keys_of(forged_document(self.measure["after"], "wrong-key", lose_the_other_one))
        problems = delete_problems(before, forged, DELETED_FRAME)
        self.assertNotEqual(problems, [], "a track that lost the wrong camera key was accepted: %r"
                                          % (camera_frames(forged),))
        print("[T391-forged-wrong] %s" % fold(" / ".join(problems), 400))

    def test_an_undo_that_changed_one_value_goes_red(self):
        before = camera_keys_of(self.measure["before"])

        def change_one_number(keys):
            keys[0]["distance"] = float(keys[0].get("distance") or 0.0) + 0.5

        forged = camera_keys_of(forged_document(self.measure["undone"], "undo-value", change_one_number))
        problems = undo_problems(before, forged)
        self.assertNotEqual(problems, [], "an undo that brought back a different number was accepted as the very"
                                          " track")
        print("[T391-forged-undo] %s" % fold(" / ".join(problems), 400))

    def test_an_undo_that_re_sorted_the_track_goes_red(self):
        measure = the_unsorted_run()
        before = camera_keys_of(measure["before"])

        def sort_by_frame(keys):
            keys.sort(key=lambda key: int(key.get("frame")))

        forged = camera_keys_of(forged_document(measure["undone"], "undo-sorted", sort_by_frame))
        problems = undo_problems(before, forged)
        self.assertNotEqual(problems, [], "an undo that put the key back by frame order was accepted as the very"
                                          " track (its own order was %r and the forgery is %r)"
                         % (camera_frames(before), camera_frames(forged)))
        print("[T391-forged-order] %s" % fold(" / ".join(problems), 400))

    def test_a_camera_edit_that_discarded_the_world_goes_red(self):
        measure = the_world_run()
        problems = world_problems(measure["standing"], measure["after_bone"], "writing a camera key")
        self.assertNotEqual(problems, [], "a reading from an edit that does reach the physics world was accepted as"
                                          " what a camera key answers")
        print("[T391-forged-world] %s" % fold(" / ".join(problems), 400))

    def test_a_delete_that_landed_no_undo_entry_goes_red(self):
        problems = undo_step_problems(self.measure["state_before"], self.measure["state_before"], self.measure["state_before"])
        self.assertNotEqual(problems, [], "a reading that never moved the undo stack was accepted as one delete")
        print("[T391-forged-stack] %s" % fold(" / ".join(problems), 400))


if __name__ == "__main__":
    unittest.main(verbosity=2)
