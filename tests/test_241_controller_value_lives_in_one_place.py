#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04：控制器的值与它的名字，一处来源。

判据只判产品面：控制口上两条会话行（controller_value / set_controller_value）的退出码与答案里的格子、
盘上的工程字节。期望值来自票面写下的键表（controller_tracks 的 name / parent_bone / rest / keys 与
键上的 frame / position / rotation）与样机资产，不来自被测实现。

一、正控：手写的 controller_tracks 读得进工程；给一个非骨控制器写一帧的值，存工程、换一个会话读回来，
    值与旋转相同；同一份工程写两次字节相同。
二、骨型控制器只有一份来源：名字同时是一根骨时，值在骨键里；同名的那条控制器轨道在写完之后不存在。
三、不存在的名字说 missing，问它不长出空轨道，写它按名拒绝。
四、「只有控制器键的动作不是空动作」（Motion::empty 这一格由 controller_motion_empty 自报）。
"""
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from door_support import door  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
WORK = tmp_root.tmp_dir("t241-controller-values")

CONTROLLER = "arm.ik.target"
PARENT = "上半身"
REST = [0.0, 9.0, 3.0]
BONE = "左手首"
SHADOW_REST = [1.5, 10.0, 0.0]
MISSING = "肘の控制器"
FRAME = 30
BONE_FRAME = 15
POSITION = [0.5, 1.0, -2.0]
ROTATION = [0.0, 0.0, math.sqrt(0.5), math.sqrt(0.5)]
BONE_POSITION = [2.0, 10.0, 0.0]
IDENTITY = [0.0, 0.0, 0.0, 1.0]

CELLS = ("controller_kind", "controller_name", "controller_frame", "controller_key", "controller_value",
         "controller_rotation", "controller_parent", "controller_rest", "controller_shadowed",
         "controller_motion_empty")

_BUILT = {}


def work(name):
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, document):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False)
    return path


def fold(text, limit=1600):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def ask(port, operator, **params):
    return entry_answer(port, operator, params)


def ran(answer, what):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused (exit_code=%r): %s"
                             % (what, answer.get("exit_code"), fold(answer.get("text"))))
    return answer


def cells(answer, what):
    data = answer.get("data")
    if not isinstance(data, dict):
        raise AssertionError("%s answered no data cell at all: %s" % (what, fold(json.dumps(answer))))
    missing = [name for name in CELLS if name not in data]
    if missing:
        raise AssertionError("%s answered without the controller cells %s (it answered %s): %s"
                             % (what, missing, sorted(data), fold(json.dumps(data))))
    return dict((name, data[name]) for name in CELLS)


def reading(port, name, frame=None):
    params = {"name": name}
    if frame is not None:
        params["frame"] = frame
    return cells(ran(ask(port, "controller_value", **params), "the controller_value reading for %r" % (name,)),
                 "the controller_value reading for %r" % (name,))


def open_fixtures(port):
    for operator, params in door(MODEL, MOTION):
        ran(ask(port, operator, **params), "%s %r" % (operator, params))


def save(port, path):
    ran(ask(port, "save_project", path=path), "save_project %s" % path)
    if not os.path.isfile(path):
        raise AssertionError("save_project said ok and wrote no file at %r" % path)
    return path


def base_project():
    if "base" in _BUILT:
        return _BUILT["base"]
    path = work("base.project.json")
    with PortOnAHostWithNoWindow("t241-base") as port:
        open_fixtures(port)
        save(port, path)
    _BUILT["base"] = path
    return path


def input_project():
    """样机工程 + 一条非骨控制器轨道 + 一条与骨同名的轨道（两处来源的现场）。"""
    if "input" in _BUILT:
        return _BUILT["input"]
    document = read_json(base_project())
    motion = document["scene"]["models"][0]["motion"]
    motion["controller_tracks"] = [
        {"name": CONTROLLER, "parent_bone": PARENT, "rest": REST, "keys": []},
        {"name": BONE, "parent_bone": PARENT, "rest": SHADOW_REST, "keys": []},
    ]
    _BUILT["input"] = write_json(work("input.project.json"), document)
    return _BUILT["input"]


def only_controller_project():
    """整份动作只有控制器键：没有一根骨键、一条 morph / ik / camera 键。"""
    if "only" in _BUILT:
        return _BUILT["only"]
    document = read_json(base_project())
    motion = document["scene"]["models"][0]["motion"]
    motion["bone_tracks"] = []
    motion["morph_tracks"] = []
    motion["ik_tracks"] = []
    motion["camera_keys"] = []
    motion["controller_tracks"] = [
        {"name": CONTROLLER, "parent_bone": PARENT, "rest": REST,
         "keys": [{"frame": 0, "position": [0.0, 0.0, 0.0], "rotation": IDENTITY}]},
    ]
    _BUILT["only"] = write_json(work("only-controllers.project.json"), document)
    return _BUILT["only"]


def empty_motion_project():
    """整份动作一个键都没有（控制器也没有）：motion_empty 的正控。"""
    if "empty" in _BUILT:
        return _BUILT["empty"]
    document = read_json(base_project())
    motion = document["scene"]["models"][0]["motion"]
    motion["bone_tracks"] = []
    motion["morph_tracks"] = []
    motion["ik_tracks"] = []
    motion["camera_keys"] = []
    motion["controller_tracks"] = []
    _BUILT["empty"] = write_json(work("empty.project.json"), document)
    return _BUILT["empty"]


def near(one, other, tolerance=1.0e-5):
    return len(one) == len(other) and all(abs(float(a) - float(b)) <= tolerance for a, b in zip(one, other))


def same_cells(a, b, names):
    problems = []
    for name in names:
        if name in ("controller_value", "controller_rotation", "controller_rest"):
            if not near(a[name], b[name]):
                problems.append("%s: %r -> %r" % (name, a[name], b[name]))
        elif a[name] != b[name]:
            problems.append("%s: %r -> %r" % (name, a[name], b[name]))
    return problems


def controller_tracks(path):
    document = read_json(path)
    return document["scene"]["models"][0]["motion"].get("controller_tracks")


def bone_track(path, bone):
    document = read_json(path)
    for track in document["scene"]["models"][0]["motion"]["bone_tracks"]:
        if track["name"] == bone:
            return track
    return None


def entry_answer(port, name, params=None, entry="invoke_operator", with_state=False):
    """One module entry named once by the script; the cells below are what that script saw."""
    code = ("try:\n"
            "    result['answer'] = mmdm.%s(%r, **%r)\n"
            "except Exception as exc:\n"
            "    result['error'] = type(exc).__name__\n"
            "    result['exit_code'] = getattr(exc, 'exit_code', 1)\n"
            "    result['text'] = str(exc)\n" % (entry, name, dict(params or {})))
    if with_state:
        code += "result['state'] = mmdm.invoke_operator('state')['data']\n"
    seen = (run_code(port.port, "import mmdm\n" + code) or {}).get("result") or {}
    if "answer" in seen:
        log = seen["answer"].get("log") or []
        return {"ok": True, "exit_code": 0, "refused": False, "log": log,
                "text": "\n".join(str(line) for line in log), "data": seen["answer"].get("data"),
                "state": seen.get("state") or {}}
    return {"ok": False, "exit_code": seen.get("exit_code"), "refused": seen.get("exit_code") == 2,
            "error": seen.get("error"), "log": [], "text": str(seen.get("text") or ""),
            "state": seen.get("state") or {}}



class AValueWrittenToAControllerComesBackFromTheProjectTest(unittest.TestCase):
    """一、正控：非骨控制器的一帧值进得了工程，读得回来；写两次字节相同。"""

    @classmethod
    def setUpClass(cls):
        cls.source = input_project()
        cls.written = work("written.project.json")
        cls.rewritten = work("rewritten.project.json")
        with PortOnAHostWithNoWindow("t241-write") as port:
            ran(ask(port, "open_project", path=cls.source), "open_project %s" % cls.source)
            cls.before = reading(port, CONTROLLER, FRAME)
            cls.written_answer = ask(port, "set_controller_value", name=CONTROLLER, frame=FRAME,
                                     position=",".join(repr(value) for value in POSITION),
                                     rotation=",".join(repr(value) for value in ROTATION))
            ran(cls.written_answer, "set_controller_value %r" % (CONTROLLER,))
            cls.after = reading(port, CONTROLLER, FRAME)
            save(port, cls.written)
        with PortOnAHostWithNoWindow("t241-reopen") as port:
            ran(ask(port, "open_project", path=cls.written), "open_project %s" % cls.written)
            cls.reopened = reading(port, CONTROLLER, FRAME)
            save(port, cls.rewritten)

    def test_the_reading_says_where_this_name_lives(self):
        print("[T241] before the write: %s" % json.dumps(self.before, ensure_ascii=False))
        self.assertEqual(self.before["controller_kind"], "controller",
                         "the name %r is not a bone and the motion holds its track, so the reading owes "
                         "'controller': %r" % (CONTROLLER, self.before))
        self.assertEqual(self.before["controller_name"], CONTROLLER,
                         "the reading does not echo the name this request asked: %r" % (self.before,))
        self.assertEqual(self.before["controller_parent"], PARENT,
                         "the reading does not name the parent bone the captured position lives in: %r"
                         % (self.before,))
        self.assertTrue(near(self.before["controller_rest"], REST),
                        "the reading does not report the captured position (the track's rest): %r" % (self.before,))
        self.assertIs(self.before["controller_key"], False,
                      "nothing was keyed on frame %d yet, so this frame has no key: %r" % (FRAME, self.before))
        self.assertEqual(self.before["controller_frame"], FRAME,
                         "the reading does not say which frame it answered: %r" % (self.before,))

    def test_the_value_lands_in_the_controllers_own_track(self):
        print("[T241] after the write: %s" % json.dumps(self.after, ensure_ascii=False))
        self.assertEqual(self.written_answer.get("exit_code"), 0,
                         "writing one frame of a controller the motion holds was refused: %s"
                         % fold(self.written_answer.get("text")))
        self.assertIs(self.after["controller_key"], True,
                      "the write said ok and this frame still has no key: %r" % (self.after,))
        self.assertTrue(near(self.after["controller_value"], POSITION),
                        "the value this frame reads back is not the one that was written (%r): %r"
                        % (POSITION, self.after))
        self.assertTrue(near(self.after["controller_rotation"], ROTATION),
                        "the rotation this frame reads back is not the one that was written (%r): %r"
                        % (ROTATION, self.after))

    def test_the_project_carries_the_value_back(self):
        print("[T241] reopened from the project: %s" % json.dumps(self.reopened, ensure_ascii=False))
        problems = same_cells(self.after, self.reopened,
                              ("controller_kind", "controller_name", "controller_frame", "controller_key",
                               "controller_value", "controller_rotation", "controller_parent", "controller_rest"))
        self.assertEqual(problems, [], "the value the project carries back is not the value that was written: %s"
                         % "; ".join(problems))

    def test_writing_the_same_project_twice_is_the_same_bytes(self):
        self.assertEqual(read_bytes(self.written), read_bytes(self.rewritten),
                         "saving the same session twice wrote two different files (the project is not a stable "
                         "round trip): %d / %d bytes"
                         % (len(read_bytes(self.written)), len(read_bytes(self.rewritten))))

    def test_the_saved_project_carries_the_value_in_the_controllers_own_track(self):
        tracks = controller_tracks(self.written)
        found = [track for track in (tracks or []) if track["name"] == CONTROLLER]
        self.assertEqual(len(found), 1, "the saved motion holds %d track(s) named %r: %r"
                         % (len(found), CONTROLLER, [t["name"] for t in (tracks or [])]))
        keys = found[0]["keys"]
        self.assertEqual([key["frame"] for key in keys], [FRAME],
                         "the controller's own track does not hold exactly the one key that was written: %r" % (keys,))
        self.assertTrue(near(keys[0]["position"], POSITION),
                        "the key in the project is not the value that was written (%r): %r" % (POSITION, keys[0]))


class ABoneControllerHasOneSourceTest(unittest.TestCase):
    """二、骨型控制器：值在骨键里，控制器那一份里没有它。"""

    @classmethod
    def setUpClass(cls):
        cls.source = input_project()
        cls.written = work("bone.project.json")
        with PortOnAHostWithNoWindow("t241-bone") as port:
            ran(ask(port, "open_project", path=cls.source), "open_project %s" % cls.source)
            cls.before = reading(port, BONE, BONE_FRAME)
            cls.answer = ask(port, "set_controller_value", name=BONE, frame=BONE_FRAME,
                             position=",".join(repr(value) for value in BONE_POSITION),
                             rotation=",".join(repr(value) for value in IDENTITY))
            ran(cls.answer, "set_controller_value %r" % (BONE,))
            cls.after = reading(port, BONE, BONE_FRAME)
            save(port, cls.written)

    def test_the_name_that_is_a_bone_answers_bone(self):
        print("[T241] the bone-named controller reads: %s" % json.dumps(self.after, ensure_ascii=False))
        self.assertEqual(self.before["controller_kind"], "bone",
                         "the name %r is a bone of this model, so the reading owes 'bone': %r"
                         % (BONE, self.before))
        self.assertEqual(self.before["controller_parent"], "",
                         "a bone's value lives in its own key, so it has no captured parent: %r" % (self.before,))

    def test_the_value_is_the_bone_key(self):
        self.assertIs(self.after["controller_key"], True,
                      "the write said ok and the bone has no key on frame %d: %r" % (BONE_FRAME, self.after))
        self.assertTrue(near(self.after["controller_value"], BONE_POSITION),
                        "the bone's value on that frame is not what was written (%r): %r"
                        % (BONE_POSITION, self.after))

    def test_the_saved_motion_holds_no_controller_track_for_a_bone_name(self):
        tracks = controller_tracks(self.written) or []
        names = [track["name"] for track in tracks]
        self.assertNotIn(BONE, names,
                         "the motion holds a controller track for %r in addition to that bone's own key: that is "
                         "the same value in two places (tracks: %r)" % (BONE, names))
        self.assertIs(self.after["controller_shadowed"], False,
                      "the reading still reports a second source for %r after the write: %r" % (BONE, self.after))

    def test_the_value_lives_in_the_bone_key_and_nowhere_else(self):
        track = bone_track(self.written, BONE)
        self.assertIsNotNone(track, "the saved motion holds no bone track named %r" % (BONE,))
        keys = [key for key in track["keys"] if key["frame"] == BONE_FRAME]
        self.assertEqual(len(keys), 1, "the bone track named %r does not hold exactly one key on frame %d: %r"
                         % (BONE, BONE_FRAME, track["keys"]))
        self.assertTrue(near(keys[0]["translation"], BONE_POSITION),
                        "the bone key is not the value that was written (%r): %r" % (BONE_POSITION, keys[0]))
        tracks = controller_tracks(self.written) or []
        for controller in tracks:
            for key in controller["keys"]:
                if key["frame"] == BONE_FRAME and near(key["position"], BONE_POSITION):
                    self.fail("the value written for the bone %r also sits in the controller track %r"
                              % (BONE, controller["name"]))

    def test_the_other_controller_track_is_untouched(self):
        tracks = controller_tracks(self.written) or []
        found = [track for track in tracks if track["name"] == CONTROLLER]
        self.assertEqual(len(found), 1, "writing a bone's value dropped the unrelated controller %r: %r"
                         % (CONTROLLER, [t["name"] for t in tracks]))
        self.assertEqual(found[0]["parent_bone"], PARENT,
                         "the unrelated controller lost its parent bone: %r" % (found[0],))
        self.assertTrue(near(found[0]["rest"], REST),
                        "the unrelated controller lost its captured position: %r" % (found[0],))


class AnUnknownNameIsNotAControllerTest(unittest.TestCase):
    """三、不存在的名字说 missing；问它不长轨道，写它按名拒绝。"""

    @classmethod
    def setUpClass(cls):
        cls.source = input_project()
        cls.before_path = work("missing-before.project.json")
        cls.after_path = work("missing-after.project.json")
        cls.refused_path = work("missing-refused.project.json")
        with PortOnAHostWithNoWindow("t241-missing") as port:
            ran(ask(port, "open_project", path=cls.source), "open_project %s" % cls.source)
            save(port, cls.before_path)
            cls.reading = reading(port, MISSING, FRAME)
            save(port, cls.after_path)
            cls.answer = ask(port, "set_controller_value", name=MISSING, frame=FRAME,
                             position="1,2,3", rotation="0,0,0,1")
            save(port, cls.refused_path)

    def test_the_answer_says_missing(self):
        print("[T241] the unknown name reads: %s" % json.dumps(self.reading, ensure_ascii=False))
        self.assertEqual(self.reading["controller_kind"], "missing",
                         "%r is neither a bone of this model nor a controller the motion holds, so the reading "
                         "owes 'missing': %r" % (MISSING, self.reading))
        self.assertEqual(self.reading["controller_name"], MISSING,
                         "the answer does not echo the name it was asked about: %r" % (self.reading,))
        self.assertIs(self.reading["controller_key"], False,
                      "nothing lives under %r, so no frame has its key: %r" % (MISSING, self.reading))

    def test_asking_grew_no_track(self):
        self.assertEqual(read_bytes(self.before_path), read_bytes(self.after_path),
                         "asking the reading about an unknown name changed the project (a reading must not grow "
                         "an empty track)")
        names = [track["name"] for track in (controller_tracks(self.after_path) or [])]
        self.assertEqual(names, [CONTROLLER, BONE],
                         "asking about %r changed the controller tracks: %r" % (MISSING, names))

    def test_a_write_under_an_unknown_name_is_refused_by_name(self):
        print("[T241] the refused write: %s" % fold(self.answer.get("text")))
        self.assertNotEqual(self.answer.get("exit_code"), 0,
                            "writing a value under the unknown name %r was accepted: %s"
                            % (MISSING, fold(self.answer.get("text"))))
        self.assertIn(MISSING, self.answer.get("text") or "",
                      "the refusal does not name %r: %s" % (MISSING, fold(self.answer.get("text"))))
        self.assertEqual(read_bytes(self.before_path), read_bytes(self.refused_path),
                         "a write that was refused still changed the project")
        names = [track["name"] for track in (controller_tracks(self.refused_path) or [])]
        self.assertEqual(names, [CONTROLLER, BONE],
                         "a refused write grew a controller track for %r: %r" % (MISSING, names))


class AnOnlyControllerMotionIsNotEmptyTest(unittest.TestCase):
    """四、只有控制器键的动作不是空动作；一个键都没有的动作才是。"""

    @classmethod
    def setUpClass(cls):
        cls.only = only_controller_project()
        cls.empty = empty_motion_project()
        with PortOnAHostWithNoWindow("t241-emptiness") as port:
            ran(ask(port, "open_project", path=cls.only), "open_project %s" % cls.only)
            cls.only_cells = reading(port, CONTROLLER, 0)
            ran(ask(port, "open_project", path=cls.empty), "open_project %s" % cls.empty)
            cls.empty_cells = reading(port, CONTROLLER, 0)

    def test_a_motion_whose_only_keys_are_controller_keys_is_not_empty(self):
        print("[T241] only controllers: %s" % json.dumps(self.only_cells, ensure_ascii=False))
        self.assertEqual(self.only_cells["controller_kind"], "controller",
                         "the project holds this controller's track, so it is a controller here: %r"
                         % (self.only_cells,))
        self.assertIs(self.only_cells["controller_key"], True,
                      "frame 0 carries this controller's key in the project: %r" % (self.only_cells,))
        self.assertIs(self.only_cells["controller_motion_empty"], False,
                      "this motion's only edit data is a controller key, so it is NOT an empty motion: %r"
                      % (self.only_cells,))

    def test_a_motion_with_no_key_at_all_is_empty(self):
        print("[T241] no keys at all: %s" % json.dumps(self.empty_cells, ensure_ascii=False))
        self.assertEqual(self.empty_cells["controller_kind"], "missing",
                         "this project holds no controller track at all, so the name is missing: %r"
                         % (self.empty_cells,))
        self.assertIs(self.empty_cells["controller_motion_empty"], True,
                      "a motion with no key of any kind has to be reported empty: %r" % (self.empty_cells,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
