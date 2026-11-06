#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 07：折叠把控制器塌成纯 FK，且不留控制器键。

判据只判产品面：会话动作 collapse_controllers 的退出码与它自己的答案、ik_graph 与 controller_value
两条阅读的格子、dump_bones 写出的世界矩阵、save_project 写出的工程文件字节、export_baked_vmd 写出的
交付字节。期望值来自样机（骨名 / 静置坐标）、05 那条命名规则（left_arm_ik / left_elbow_pole，右同构）
与「控制器捕获在链根骨的父骨空间里」这条规范：目标世界坐标 = 父骨这一帧的世界矩阵 * (rest + 值)，
几何由判据自己算，不读被测实现。

五条判据各一处：一（生成完立刻折叠 = 源动作字节）、二（写过一帧再折：没有控制器键、链上有 FK 键、
那一段重放落在控制器指的地方）、三（折两次 = 折一次）、四（交付的 VMD 里控制器名 0 次）、
五（撤销一次两边一起回来）。每条都带一个产品级反证：动盘上的字节或答案里的格子，让同一条判断红一次。

与票 06 的接缝：这一模块用 set_controller_value 造「拖过控制器」这个现场（06 最后落下的就是这一笔），
不去驱动窗口，也不判拾取。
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

import hashing  # noqa: E402
from control_port_support import run_code, wait_for_the_export  # noqa: E402
import tmp_root  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "arms-without-ik.pmx")
MOTION = os.path.join(FIXTURES, "arms-without-ik.vmd")
WORK = tmp_root.tmp_dir("t244-collapse-controllers")

GRAPH_CELLS = ("ik_graph_constraints", "ik_graph_derived", "ik_graph_generated", "ik_graph_driven_frames",
               "ik_graph_source")
CONTROLLER_CELLS = ("controller_kind", "controller_name", "controller_key", "controller_value",
                    "controller_rotation", "controller_parent", "controller_rest", "controller_shadowed")

# 样机的两条手臂链（骨名 / 父骨来自 assets/fixtures/arms-without-ik.pmx；命名来自票 05 的规则）。
ARMS = {
    "left": {"side": "left", "arm": "左腕", "twist": "左腕捩", "elbow": "左ひじ", "wrist": "左手首",
             "shoulder": "左肩", "goal": "left_arm_ik", "pole": "left_elbow_pole"},
    "right": {"side": "right", "arm": "右腕", "twist": "右腕捩", "elbow": "右ひじ", "wrist": "右手首",
              "shoulder": "右肩", "goal": "right_arm_ik", "pole": "right_elbow_pole"},
}
# 样机动作里最后一个键在 30：控制器写在这一帧上（写一帧不需要拉长动作）。
DRIVEN_FRAME = 30
# 控制器写下去的偏移（父骨空间）：让链真的动起来，同时留在可达范围内。
OFFSET = (0.2, 0.0, 0.0)
TOLERANCE = 1.0e-4


def fold(text, limit=1400):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def work(name):
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def write_json(path, document):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False)
    return path


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def ask(port, operator, **params):
    return entry_answer(port, operator, params)


def ran(answer, what):
    if answer.get("exit_code") != 0:
        raise AssertionError("%s was refused (exit_code=%r): %s"
                             % (what, answer.get("exit_code"), fold(answer.get("text"))))
    return answer


def cells(answer, what, names):
    data = answer.get("data")
    if not isinstance(data, dict):
        raise AssertionError("%s answered no data cell at all: %s" % (what, fold(json.dumps(answer))))
    missing = [name for name in names if name not in data]
    if missing:
        raise AssertionError("%s answered without the cells %s (it answered %s): %s"
                             % (what, missing, sorted(data), fold(json.dumps(data))))
    return dict((name, data[name]) for name in names)


def graph_cells(port):
    return cells(ran(ask(port, "ik_graph"), "ik_graph"), "ik_graph", GRAPH_CELLS)


def controller_cells(port, name, frame):
    return cells(ran(ask(port, "controller_value", name=name, frame=frame), "controller_value %r" % (name,)),
                 "controller_value %r" % (name,), CONTROLLER_CELLS)


def evidence(port):
    return cells(ran(ask(port, "evidence"), "evidence"), "evidence", ("product_bytes", "product_sha256"))


def undo_depth(port):
    return cells(ran(ask(port, "state"), "state"), "state", ("undo_depth", "undo_cursor"))


def save_project(port, name):
    path = work(name)
    ran(ask(port, "save_project", path=path), "save_project %s" % name)
    if not os.path.isfile(path):
        raise AssertionError("save_project said ok and wrote no file at %r" % path)
    return path


def export(port, name):
    path = work(name)
    ran(ask(port, "export_baked_vmd", path=path), "export_baked_vmd %s" % name)
    wait_for_the_export(port)
    if not os.path.isfile(path):
        raise AssertionError("export_baked_vmd said ok and wrote no file at %r" % path)
    return path


def dump_bones(port, name, frame):
    ran(ask(port, "set_frame", frame=frame), "set_frame %d" % frame)
    path = work(name)
    ran(ask(port, "dump_bones", output=path), "dump_bones %s" % name)
    if not os.path.isfile(path):
        raise AssertionError("dump_bones said ok and wrote no file at %r" % path)
    bones = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if int(row["frame"]) != frame:
                raise AssertionError("the bone exit wrote frame %r for a request about frame %d"
                                     % (row["frame"], frame))
            bones[row["bone"]] = [float(value) for value in row["m"]]
    return bones


def open_session(port):
    for operator, params in door(MODEL, MOTION):
        ran(ask(port, operator, **params), "%s %r" % (operator, params))


def motion_of(project_path):
    return read_json(project_path)["scene"]["models"][0]["motion"]


def bone_frames(project_path, bone):
    for track in motion_of(project_path)["bone_tracks"]:
        if track.get("name") == bone:
            return sorted(int(key["frame"]) for key in track.get("keys") or [])
    return []


def bone_key(project_path, bone, frame):
    for track in motion_of(project_path)["bone_tracks"]:
        if track.get("name") != bone:
            continue
        for key in track.get("keys") or []:
            if int(key["frame"]) == frame:
                return key
    return None


def controller_track(project_path, name):
    for track in motion_of(project_path).get("controller_tracks") or []:
        if track.get("name") == name:
            return track
    return None


def point(matrix):
    return [matrix[3], matrix[7], matrix[11]]


def transform(matrix, value):
    return [sum(matrix[row * 4 + column] * value[column] for column in range(3)) + matrix[row * 4 + 3]
            for row in range(3)]


def distance(one, other):
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(one, other)))


def controller_world(bones, reading, offset):
    """控制器在这一帧的世界坐标：父骨的世界矩阵 * (rest + 值)。规范住在 0029 / 04 的注释里，不是实现。"""
    rest = [float(value) for value in reading["controller_rest"]]
    parent = reading["controller_parent"]
    if parent not in bones:
        raise AssertionError("the reading says the controller lives in the parent bone %r, and the frame's bones"
                             " hold no such bone (%d of them)" % (parent, len(bones)))
    return transform(bones[parent], [rest[index] + float(offset[index]) for index in range(3)])


def perpendicular(frm, to, where):
    axis = [to[index] - frm[index] for index in range(3)]
    length = math.sqrt(sum(value * value for value in axis))
    unit = [value / length for value in axis]
    away = [where[index] - frm[index] for index in range(3)]
    along = sum(away[index] * unit[index] for index in range(3))
    return [away[index] - unit[index] * along for index in range(3)]


def replay_problems(bones_before, bones_after, reading, offset, arm, elbow, wrist, source=None):
    """折叠之后那一段重放：链末端落在控制器指的地方，肘还在极向量那一侧。"""
    problems = []
    goal = controller_world(bones_before, reading, offset)
    landed = point(bones_after[wrist])
    error = distance(landed, goal)
    if error > TOLERANCE:
        problems.append("the chain end %r replayed to %r, and the controller's own value puts the goal at %r"
                        " (error %.9g, tolerance %.9g)" % (wrist, landed, goal, error, TOLERANCE))
    moved = distance(point((source if source is not None else bones_before)[wrist]), landed)
    if moved <= 1.0e-3:
        problems.append("the chain end did not move at all (%.9g MMD units): this frame was not folded, so"
                        " 'the replay is the pose the controller named' is true of nothing" % (moved,))
    root = point(bones_after[arm])
    sideways = perpendicular(root, goal, point(bones_after[elbow]))
    if math.sqrt(sum(value * value for value in sideways)) <= 1.0e-4:
        problems.append("the folded elbow %r sits on the line from %r to the goal %r, so the fold put the chain"
                        " straight instead of bending it the way the pole says"
                        % (point(bones_after[elbow]), arm, goal))
    return problems


def count_name(blob, name):
    """VMD 的骨名是 Shift-JIS 那一段字节；控制器名是 ASCII，两种编码下是同一串字节。"""
    seen = 0
    for encoding in ("ascii", "cp932", "utf-8"):
        try:
            seen = max(seen, blob.count(name.encode(encoding)))
        except UnicodeEncodeError:
            continue
    return seen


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



class AFoldRightAfterGeneratingIsTheSourceActionTest(unittest.TestCase):
    """一：生成完立刻折叠与源动作逐字节相同（会话这条路）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.source = read_bytes(MOTION)
        with PortOnAHostWithNoWindow("t244-generate-fold") as port:
            open_session(port)
            ran(ask(port, "build_controllers"), "build_controllers")
            cls.generated = save_project(port, "generated.project.json")
            cls.evidence_before = evidence(port)
            cls.depth_before = undo_depth(port)
            cls.answer = ask(port, "collapse_controllers")
            cls.evidence_after = evidence(port)
            cls.depth_after = undo_depth(port)
            cls.folded = save_project(port, "generated-folded.project.json")
            cls.graph = graph_cells(port)
        with PortOnAHostWithNoWindow("t244-fold-nothing") as port:
            open_session(port)
            cls.no_graph = ask(port, "collapse_controllers")

    def test_the_fold_says_what_it_did(self):
        print("[T244] collapse right after generating: %s" % fold(self.answer.get("text")))
        ran(self.answer, "collapse_controllers")
        self.assertEqual(self.graph["ik_graph_driven_frames"], 0,
                         "no controller of this graph carries a key yet, so no frame is driven: %r" % (self.graph,))

    def test_the_folded_motion_is_the_source_action_byte_for_byte(self):
        print("[T244] evidence before %r after %r" % (self.evidence_before, self.evidence_after))
        self.assertEqual(self.evidence_after["product_bytes"], len(self.source),
                         "the motion this session encodes after the fold is %r bytes and the source motion is %d"
                         % (self.evidence_after["product_bytes"], len(self.source)))
        self.assertEqual(self.evidence_after["product_sha256"], hashing.sha256_bytes(self.source),
                         "the fold right after generating is not the source action byte for byte (the session's own"
                         " encoder says sha256=%r, the source file is %r)"
                         % (self.evidence_after["product_sha256"], hashing.sha256_bytes(self.source)))
        self.assertEqual(read_bytes(self.generated), read_bytes(self.folded),
                         "the fold changed the project even though no controller carried a key")

    def test_a_fold_with_nothing_to_fold_lands_no_undo_step(self):
        self.assertEqual(self.depth_after["undo_depth"], self.depth_before["undo_depth"],
                         "the fold landed an undo step although it folded nothing: %r -> %r"
                         % (self.depth_before, self.depth_after))

    def test_a_session_without_a_graph_is_refused_by_name(self):
        print("[T244] fold without a graph: %s" % fold(self.no_graph.get("text")))
        self.assertNotEqual(self.no_graph.get("exit_code"), 0,
                            "a session that holds no constraint graph accepted a fold: there is nothing to fold, and a"
                            " green exit code would be read as one that happened")
        self.assertIn("graph", (self.no_graph.get("text") or "").lower(),
                      "the refusal does not say that the graph is what is missing: %s"
                      % fold(self.no_graph.get("text")))

    def test_counter_evidence_a_fold_that_moves_the_arm_is_caught(self):
        """反证：写过一帧控制器的值再折叠，产品自报的动作字节就不再是源动作的字节。"""
        with PortOnAHostWithNoWindow("t244-fold-moves") as port:
            open_session(port)
            ran(ask(port, "build_controllers"), "build_controllers")
            ran(ask(port, "set_controller_value", name=ARMS["left"]["goal"], frame=DRIVEN_FRAME,
                    position="%g,%g,%g" % OFFSET), "set_controller_value")
            ran(ask(port, "collapse_controllers"), "collapse_controllers")
            moved = evidence(port)
        self.assertNotEqual(moved["product_sha256"], hashing.sha256_bytes(self.source),
                            "a fold that really moved the chain still encodes to the source bytes: the byte"
                            " comparison of this module cannot see a fold (then 'byte identical' judges nothing)")


class ADrivenFrameFoldsIntoFkKeysAndLosesItsControllerKeyTest(unittest.TestCase):
    """二、四：写过一帧控制器的值再折叠。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.source = read_bytes(MOTION)
        cls.name = ARMS["left"]["goal"]
        with PortOnAHostWithNoWindow("t244-driven") as port:
            open_session(port)
            cls.bones_source = dump_bones(port, "bones-source.jsonl", DRIVEN_FRAME)
            ran(ask(port, "build_controllers"), "build_controllers")
            ran(ask(port, "set_controller_value", name=cls.name, frame=DRIVEN_FRAME,
                    position="%g,%g,%g" % OFFSET), "set_controller_value")
            cls.graph_before = graph_cells(port)
            cls.reading = controller_cells(port, cls.name, DRIVEN_FRAME)
            cls.bones_before = dump_bones(port, "bones-before.jsonl", DRIVEN_FRAME)
            cls.before = save_project(port, "driven-before.project.json")
            cls.answer = ask(port, "collapse_controllers")
            cls.graph_after = graph_cells(port)
            cls.reading_after = controller_cells(port, cls.name, DRIVEN_FRAME)
            cls.bones_after = dump_bones(port, "bones-after.jsonl", DRIVEN_FRAME)
            cls.after = save_project(port, "driven-after.project.json")
            cls.product = export(port, "driven-after.vmd")
        cls.document = read_json(cls.after)
        cls.product_bytes = read_bytes(cls.product)

    def test_the_action_reports_the_frame_it_folded(self):
        print("[T244] collapse of one driven frame: %s" % fold(self.answer.get("text")))
        ran(self.answer, "collapse_controllers")
        text = self.answer.get("text") or ""
        for name in (ARMS["left"]["arm"], ARMS["left"]["elbow"]):
            self.assertIn(name, text, "the action's own answer does not name %r among the links it keyed: %s"
                          % (name, fold(text)))

    def test_the_controller_key_of_that_segment_is_gone(self):
        self.assertEqual(self.graph_before["ik_graph_driven_frames"], 1,
                         "precondition: the written controller key drives exactly one frame: %r"
                         % (self.graph_before,))
        self.assertEqual(self.graph_after["ik_graph_driven_frames"], 0,
                         "a controller of this graph still carries a key after the fold, so the frame is still driven:"
                         " %r (the fold must drop the controller keys of the segment it folded)"
                         % (self.graph_after,))
        self.assertIs(self.reading["controller_key"], True,
                      "precondition: the controller carries a key before the fold: %r" % (self.reading,))
        self.assertIs(self.reading_after["controller_key"], False,
                      "the controller key is still there after the fold: %r" % (self.reading_after,))
        track = controller_track(self.after, self.name)
        self.assertIsNotNone(track, "the fold dropped the whole controller track %r (it drops the keys of the segment,"
                                    " not the controller: the graph still names it)" % (self.name,))
        self.assertEqual([key["frame"] for key in track.get("keys") or []], [],
                         "the controller %r still carries keys after the fold: %r" % (self.name, track.get("keys")))

    def test_the_chain_links_carry_fk_keys_on_that_frame(self):
        for bone in (ARMS["left"]["arm"], ARMS["left"]["elbow"]):
            self.assertIn(DRIVEN_FRAME, bone_frames(self.after, bone),
                          "the fold wrote no FK key on %r at frame %d (its frames are %r)"
                          % (bone, DRIVEN_FRAME, bone_frames(self.after, bone)))
        self.assertNotIn(DRIVEN_FRAME, bone_frames(self.before, ARMS["left"]["elbow"]),
                         "precondition: the source motion carries no key on the elbow at frame %d" % DRIVEN_FRAME)

    def test_the_folded_segment_replays_to_where_the_controller_pointed(self):
        problems = replay_problems(self.bones_before, self.bones_after, self.reading, OFFSET,
                                   ARMS["left"]["arm"], ARMS["left"]["elbow"], ARMS["left"]["wrist"],
                                   source=self.bones_source)
        print("[T244] goal %r / landed %r" % (controller_world(self.bones_before, self.reading, OFFSET),
                                              point(self.bones_after[ARMS["left"]["wrist"]])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_delivered_vmd_names_no_controller(self):
        occurrences = dict((name, count_name(self.product_bytes, name))
                           for name in [ARMS[side][role] for side in ARMS for role in ("goal", "pole")])
        print("[T244] the delivered VMD: %d bytes, controller names %r" % (len(self.product_bytes), occurrences))
        self.assertEqual([name for name, count in occurrences.items() if count != 0], [],
                         "the delivered VMD carries a controller name (%r): a controller must not reach the delivery"
                         " face, not one byte of it" % (occurrences,))
        self.assertNotEqual(self.product_bytes, read_bytes(MOTION),
                            "precondition: the delivered product of a folded, driven frame is not the source file")

    def test_counter_evidence_the_count_sees_the_names_this_file_carries(self):
        """反证：同一份交付字节里骨名数得到，控制器名一个都数不到 —— 计数不是对着空文件说话。"""
        present = dict((bone, count_name(self.product_bytes, bone))
                       for bone in (ARMS["left"]["arm"], ARMS["left"]["elbow"], ARMS["left"]["wrist"]))
        print("[T244] names the delivered VMD does carry: %r" % (present,))
        self.assertEqual([bone for bone, count in present.items() if count == 0], [],
                         "the delivered VMD does not carry the chain's bone names either (%r), so 'no controller name'"
                         " would be true of a file that carries no name at all" % (present,))

    def test_counter_evidence_a_missing_or_identity_key_is_caught(self):
        """反证：把折叠写下的那两份答案动一格（肘的键换成静置），'链上有 FK 键、重放落在目标上' 就红。"""
        document = read_json(self.after)
        motion = document["scene"]["models"][0]["motion"]
        for track in motion["bone_tracks"]:
            if track.get("name") != ARMS["left"]["elbow"]:
                continue
            for key in track.get("keys") or []:
                if int(key["frame"]) == DRIVEN_FRAME:
                    key["rotation"] = [0.0, 0.0, 0.0, 1.0]
        tampered = write_json(work("tampered-elbow.project.json"), document)
        with PortOnAHostWithNoWindow("t244-elbow") as port:
            ran(ask(port, "open_project", path=tampered), "open_project (the elbow's folded key replaced)")
            bones = dump_bones(port, "bones-tampered.jsonl", DRIVEN_FRAME)
        problems = replay_problems(self.bones_before, bones, self.reading, OFFSET,
                                   ARMS["left"]["arm"], ARMS["left"]["elbow"], ARMS["left"]["wrist"])
        self.assertTrue(problems, "the folded key of the elbow was replaced by the rest rotation and the replay still"
                                 " lands on the goal: this criterion cannot see a fold that wrote the wrong answer")


class FoldingTwiceIsFoldingOnceTest(unittest.TestCase):
    """三：折叠两次的产物逐字节等于折叠一次。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.name = ARMS["left"]["goal"]
        with PortOnAHostWithNoWindow("t244-twice") as port:
            open_session(port)
            ran(ask(port, "build_controllers"), "build_controllers")
            ran(ask(port, "set_controller_value", name=cls.name, frame=DRIVEN_FRAME,
                    position="%g,%g,%g" % OFFSET), "set_controller_value")
            ran(ask(port, "collapse_controllers"), "collapse_controllers (the first)")
            cls.once = save_project(port, "once.project.json")
            cls.once_evidence = evidence(port)
            cls.once_product = read_bytes(export(port, "once.vmd"))
            cls.depth_once = undo_depth(port)
            cls.again = ask(port, "collapse_controllers")
            cls.twice = save_project(port, "twice.project.json")
            cls.twice_evidence = evidence(port)
            cls.twice_product = read_bytes(export(port, "twice.vmd"))
            cls.depth_twice = undo_depth(port)

    def test_the_second_fold_says_it_had_nothing_to_do(self):
        print("[T244] the second fold: %s" % fold(self.again.get("text")))
        ran(self.again, "collapse_controllers")
        self.assertEqual(self.depth_twice["undo_depth"], self.depth_once["undo_depth"],
                         "the second fold landed an undo step: %r -> %r" % (self.depth_once, self.depth_twice))

    def test_the_second_fold_changes_no_byte(self):
        self.assertEqual(read_bytes(self.once), read_bytes(self.twice),
                         "folding twice is not folding once: the project is %d bytes after one fold and %d after two"
                         % (len(read_bytes(self.once)), len(read_bytes(self.twice))))
        self.assertEqual(self.once_evidence["product_sha256"], self.twice_evidence["product_sha256"],
                         "folding twice got two answers: the motion encodes to %r and then to %r"
                         % (self.once_evidence["product_sha256"], self.twice_evidence["product_sha256"]))
        self.assertEqual(self.once_product, self.twice_product,
                         "folding twice handed out two different VMD products (%d vs %d bytes)"
                         % (len(self.once_product), len(self.twice_product)))

    def test_counter_evidence_a_second_answer_is_caught(self):
        document = read_json(self.twice)
        motion = document["scene"]["models"][0]["motion"]
        for track in motion["bone_tracks"]:
            if track.get("name") != ARMS["left"]["elbow"]:
                continue
            track.setdefault("keys", []).append({"frame": DRIVEN_FRAME - 1, "translation": [0.0, 0.0, 0.0],
                                                 "rotation": [0.0, 0.0, 0.0, 1.0]})
        tampered = write_json(work("tampered-twice.project.json"), document)
        self.assertNotEqual(read_bytes(self.once), read_bytes(tampered),
                            "a project with one more key stayed byte identical: the comparison of this module cannot"
                            " see a second answer")


class TheFoldIsOneTransactionTest(unittest.TestCase):
    """五：撤销一次，控制器键与骨键一起回来。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.name = ARMS["left"]["goal"]
        with PortOnAHostWithNoWindow("t244-undo") as port:
            open_session(port)
            ran(ask(port, "build_controllers"), "build_controllers")
            ran(ask(port, "set_controller_value", name=cls.name, frame=DRIVEN_FRAME,
                    position="%g,%g,%g" % OFFSET), "set_controller_value")
            cls.before = save_project(port, "undo-before.project.json")
            cls.graph_before = graph_cells(port)
            cls.answer = ask(port, "collapse_controllers")
            cls.after = save_project(port, "undo-after.project.json")
            cls.graph_after = graph_cells(port)
            cls.undo = ask(port, "undo")
            cls.undone = save_project(port, "undo-undone.project.json")
            cls.graph_undone = graph_cells(port)
            cls.reading_undone = controller_cells(port, cls.name, DRIVEN_FRAME)

    def test_the_fold_lands_exactly_one_undo_step(self):
        print("[T244] undo: %s" % fold(self.undo.get("text")))
        ran(self.undo, "undo")
        self.assertNotEqual(read_bytes(self.before), read_bytes(self.after),
                            "precondition: the fold changed the project (otherwise undo proves nothing)")
        self.assertEqual(self.graph_before["ik_graph_driven_frames"], 1,
                         "precondition: the written controller key drives one frame: %r" % (self.graph_before,))
        self.assertEqual(self.graph_after["ik_graph_driven_frames"], 0,
                         "precondition: the fold dropped that key: %r" % (self.graph_after,))

    def test_one_undo_puts_the_controller_key_and_the_bone_keys_back(self):
        self.assertEqual(read_bytes(self.undone), read_bytes(self.before),
                         "undoing the fold did not put the project back byte for byte (%d -> %d bytes): the controller"
                         " key and the bone keys are one transaction"
                         % (len(read_bytes(self.before)), len(read_bytes(self.undone))))
        self.assertEqual(self.graph_undone["ik_graph_driven_frames"], 1,
                         "undo left the frame undriven: the controller key did not come back: %r"
                         % (self.graph_undone,))
        self.assertIs(self.reading_undone["controller_key"], True,
                      "undo left the controller without its key: %r" % (self.reading_undone,))
        self.assertNotIn(DRIVEN_FRAME, bone_frames(self.undone, ARMS["left"]["elbow"]),
                         "undo left the bone key the fold wrote on %r: %r"
                         % (ARMS["left"]["elbow"], bone_frames(self.undone, ARMS["left"]["elbow"])))

    def test_counter_evidence_half_a_restore_is_caught(self):
        """反证：只有控制器那一半回来的样子（骨键还留着），与折叠前不是同一份字节。"""
        document = read_json(self.after)
        motion = document["scene"]["models"][0]["motion"]
        for track in motion.get("controller_tracks") or []:
            if track.get("name") == self.name:
                track["keys"] = [{"frame": DRIVEN_FRAME, "position": list(OFFSET), "rotation": [0.0, 0.0, 0.0, 1.0]}]
        half = write_json(work("half-restore.project.json"), document)
        self.assertNotEqual(read_bytes(half), read_bytes(self.before),
                            "a project where only the controller key came back stayed byte identical to the one before"
                            " the fold: this criterion cannot see a half restore")
        self.assertNotEqual(read_bytes(half), read_bytes(self.after),
                            "the counter-proof's project is the folded one after all")


if __name__ == "__main__":
    unittest.main(verbosity=2)
