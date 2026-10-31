#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11：折叠折得动模型自带的那一半（模型自带 IK 的开关有一个写入者）。

判据只判产品面：会话动作 collapse_controllers 的退出码与它自己的答案、工程文件里 motion.ik_tracks
那几格、dump_bones 写出的世界矩阵、save_project / open_project 的字节、以及命令行 collapse 写出的
VMD 的 IK 段字节。期望值来自资产自己的 IK 段（single-leg-ik.vmd 的 0 关 / 15 开 / 30 关）与 VMD 的
IK 段规范（每帧一条记录，记录里每根骨一个 0/1 字节），不读被测实现的文本。

六条判据各一处：
一（写进去、读回来）、二（IK 开着的那一帧折得动、重放落在 IK 骨指的地方、区间之后按源动作恢复）、
三（撤销一次骨键与开关一起回来）、四（折两次 = 折一次）、五（开关随工程往返）、
六（折叠只写骨键与开关：PMX 与图一个字节不动）。每条都带一个产品级反证：动盘上的字节或答案里的格子。

与 07 的接缝：本模块用 set_controller_value 在 IK 骨上写一帧的键（「抓住这条 IK」），不去驱动窗口。
"""
import json
import math
import os
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import hashing  # noqa: E402
from control_port_support import run_code  # noqa: E402
import tmp_root  # noqa: E402
from door_support import door  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
WORK = tmp_root.tmp_dir("t245-ik-switch-writer")

# 样机的骨名（来自 assets/fixtures/single-leg-ik.pmx 自己的骨表）。
IK_BONE = "左足ＩＫ"
HIP, KNEE, ANKLE = "左足", "左ひざ", "左足首"
CHAIN = (HIP, KNEE)

# 源动作的 IK 段是 0 关 / 15 开 / 30 关（资产自己的字节）。IK 骨自己的键在 0 / 30，
# 所以 IK 开着却带着键的那一帧要由判据先抓出来：22 落在 15 之后，那一刻这条 IK 是开的。
GRABBED_FRAME = 22
# 抓住时写下的目标偏移（MMD 单位，相对静置）：让这条链真的动起来，同时留在可达范围内。
GRAB_OFFSET = (0.3, -0.3, 0.0)
GRAB = "%g,%g,%g" % GRAB_OFFSET
TOLERANCE = 1.0e-4

GRAPH_CELLS = ("ik_graph_constraints", "ik_graph_derived", "ik_graph_generated", "ik_graph_driven_frames",
               "ik_graph_source")


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())[:limit]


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


def parse_ik_section(path):
    """VMD 的 IK 段（规范，不是实现）：帧号 + 各骨一个启用字节。返回 [(frame, [(bone, enabled), ...])]。"""
    data = read_bytes(path)
    offset = 50
    bone_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + bone_count * 111
    morph_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + morph_count * 23
    camera_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + camera_count * 61
    light_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4 + light_count * 28
    tail = data[offset:]
    for skip in range(0, 10):
        cursor = skip
        try:
            count = struct.unpack_from("<I", tail, cursor)[0]
            cursor += 4
            records = []
            for _ in range(count):
                frame = struct.unpack_from("<I", tail, cursor)[0]
                cursor += 5
                entries = struct.unpack_from("<I", tail, cursor)[0]
                cursor += 4
                pairs = []
                for _ in range(entries):
                    bone = tail[cursor:cursor + 20].split(bytes([0]))[0].decode("cp932", "replace")
                    cursor += 20
                    pairs.append((bone, bool(tail[cursor])))
                    cursor += 1
                records.append((frame, pairs))
            if cursor == len(tail):
                return records
        except Exception:
            pass
    raise AssertionError("cannot locate the IK section of %r" % path)


def switch_records(records, bone):
    """一份 IK 段里那根骨自己的记录：帧 -> 开/关（判据自己按规范读，不经过实现）。"""
    state = {}
    for frame, pairs in records:
        for name, enabled in pairs:
            if name == bone:
                state[int(frame)] = bool(enabled)
    return state


def switch_at(records, bone, frame):
    """这一帧那条 IK 是开还是关：最近一条不晚于这一帧的记录；一条都没有 = 开（MMD 的默认）。"""
    state = switch_records(records, bone)
    seen = [at for at in state if at <= frame]
    if not seen:
        return True
    return state[max(seen)]


def project_switch_records(project_path, bone):
    for track in motion_of(project_path).get("ik_tracks") or []:
        if track.get("name") == bone:
            return dict((int(key["frame"]), bool(key["enabled"])) for key in track.get("keys") or [])
    return {}


def motion_of(project_path):
    return read_json(project_path)["scene"]["models"][0]["motion"]


def the_graph_blob(document, model=0):
    """工程里那一份模型的图（单模型时在第一段里）：图跟着模型走，工程顶层不再有那一格。"""
    return document["scene"]["models"][model]["ik_graph"]


def bone_key(project_path, bone, frame):
    for track in motion_of(project_path)["bone_tracks"]:
        if track.get("name") != bone:
            continue
        for key in track.get("keys") or []:
            if int(key["frame"]) == frame:
                return key
    return None


def bone_frames(project_path, bone):
    for track in motion_of(project_path)["bone_tracks"]:
        if track.get("name") == bone:
            return sorted(int(key["frame"]) for key in track.get("keys") or [])
    return []


def point(matrix):
    return [float(matrix[3]), float(matrix[7]), float(matrix[11])]


def distance(one, other):
    return math.sqrt(sum((float(a) - float(b)) ** 2 for a, b in zip(one, other)))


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


def undo_stack(port):
    return cells(ran(ask(port, "state"), "state"), "state", ("undo_depth", "undo_cursor"))


def undo_depth(port):
    return undo_stack(port)["undo_depth"]


def evidence(port):
    return cells(ran(ask(port, "evidence"), "evidence"), "evidence", ("product_bytes", "product_sha256"))


def open_session(port, motion=MOTION):
    for operator, params in door(MODEL, motion):
        ran(ask(port, operator, **params), operator)


def save_project(port, name, frame=GRABBED_FRAME):
    ran(ask(port, "set_frame", frame=frame), "set_frame %d" % frame)
    path = work(name)
    ran(ask(port, "save_project", path=path), "save_project %s" % name)
    if not os.path.isfile(path):
        raise AssertionError("save_project said ok and wrote no file at %r" % path)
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


def dump_tree(value, path="", out=None):
    """工程文件里每个叶子都点名（判「只写了哪几个成员」时用它，不读实现）。"""
    if out is None:
        out = []
    if isinstance(value, dict):
        for key in sorted(value):
            dump_tree(value[key], path + "." + key, out)
    elif isinstance(value, list):
        out.append((path + ".len", len(value)))
        for index, item in enumerate(value):
            dump_tree(item, path + "[%d]" % index, out)
    else:
        out.append((path, value))
    return out


def changed_paths(before, after):
    old = dict(dump_tree(before))
    new = dict(dump_tree(after))
    return sorted(name for name in set(old) | set(new) if old.get(name) != new.get(name))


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



class TheSwitchIsWrittenAndReadBackTest(unittest.TestCase):
    """一：写 IK 开关的唯一入口——写进去、读回来，这一帧那根骨是开还是关报得出。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.source_ik = parse_ik_section(MOTION)
        with PortOnAHostWithNoWindow("t245-switch") as port:
            open_session(port)
            ran(ask(port, "build_ik_graph"), "build_ik_graph")
            ran(ask(port, "set_controller_value", name=IK_BONE, frame=GRABBED_FRAME, position=GRAB),
                "set_controller_value %r" % (IK_BONE,))
            cls.before = save_project(port, "switch-before.project.json")
            cls.answer = ask(port, "collapse_controllers")
            cls.after = save_project(port, "switch-after.project.json")
            cls.graph_after = graph_cells(port)

    def test_the_source_asset_has_the_ik_on_where_the_fold_acts(self):
        print("[T245] the source motion's own IK section for %r: %r" % (IK_BONE, switch_records(self.source_ik, IK_BONE)))
        self.assertIs(switch_at(self.source_ik, IK_BONE, 0), False,
                      "precondition: the source asset switches this IK off at frame 0: %r"
                      % (switch_records(self.source_ik, IK_BONE),))
        self.assertIs(switch_at(self.source_ik, IK_BONE, GRABBED_FRAME), True,
                      "precondition: the source asset has this IK ON at frame %d (its own records are %r): a fold on a"
                      " frame where the model's IK is already off proves nothing"
                      % (GRABBED_FRAME, switch_records(self.source_ik, IK_BONE)))

    def test_the_fold_writes_off_on_the_folded_frame_and_restores_the_source_state_after(self):
        print("[T245] collapse of the model's own chain: %s" % fold(self.answer.get("text")))
        ran(self.answer, "collapse_controllers")
        records = project_switch_records(self.after, IK_BONE)
        print("[T245] the folded project's switch records for %r: %r" % (IK_BONE, records))
        self.assertTrue(records, "the folded project holds no switch track for %r at all: the fold wrote the bone keys"
                                 " and left the model's own IK switched on there" % (IK_BONE,))
        self.assertIs(records.get(GRABBED_FRAME), False,
                      "frame %d is the one the fold folded, and the switch record it left there says %r: the written"
                      " record is %r" % (GRABBED_FRAME, records.get(GRABBED_FRAME), records))
        self.assertIs(records.get(GRABBED_FRAME + 1), True,
                      "the frame after the folded one does not restore what the source action says there (ON): the"
                      " written record is %r" % (records.get(GRABBED_FRAME + 1),))
        source_only = switch_records(self.source_ik, IK_BONE)
        for frame, enabled in source_only.items():
            self.assertIs(records.get(frame), enabled,
                          "the switch record the SOURCE action carries at frame %d (%r) was changed to %r by the fold"
                          % (frame, enabled, records.get(frame)))
        self.assertEqual(switch_at(parse_ik_section(MOTION), IK_BONE, GRABBED_FRAME + 1), True,
                         "precondition: the source action has this IK ON at frame %d, so restoring it there is"
                         " restoring (not another off)" % (GRABBED_FRAME + 1,))

    def test_counter_evidence_a_flipped_record_is_read_back_as_flipped(self):
        """反证：把折叠写下的那条记录改成「开」，读回来就报「开」——读的那条路不是对着常量说话。"""
        document = read_json(self.after)
        for track in document["scene"]["models"][0]["motion"].get("ik_tracks") or []:
            if track.get("name") != IK_BONE:
                continue
            for key in track.get("keys") or []:
                if int(key["frame"]) == GRABBED_FRAME:
                    key["enabled"] = True
        tampered = write_json(work("switch-tampered.project.json"), document)
        with PortOnAHostWithNoWindow("t245-switch-tampered") as port:
            ran(ask(port, "open_project", path=tampered), "open_project (the folded record flipped to on)")
            again = save_project(port, "switch-tampered-again.project.json")
        self.assertIs(project_switch_records(again, IK_BONE).get(GRABBED_FRAME), True,
                      "a project whose frame %d record says ON was read back as %r: the reading of this switch is not"
                      " of the value it was given" % (GRABBED_FRAME,
                                                     project_switch_records(again, IK_BONE).get(GRABBED_FRAME)))


class TheModelsOwnChainFoldsIntoPlainFkTest(unittest.TestCase):
    """二：IK 开着的那一帧折派生链——链上有 FK 键、那一帧写成关、区间之后按源动作恢复，重放不再被重解。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.source_ik = parse_ik_section(MOTION)
        with PortOnAHostWithNoWindow("t245-own-chain") as port:
            open_session(port)
            ran(ask(port, "build_ik_graph"), "build_ik_graph")
            cls.refused_before = ask(port, "set_controller_value", name=KNEE, frame=GRABBED_FRAME,
                                     rotation="0,0.3826834,0,0.9238795")
            ran(ask(port, "set_controller_value", name=IK_BONE, frame=GRABBED_FRAME, position=GRAB),
                "set_controller_value %r" % (IK_BONE,))
            cls.graph_before = graph_cells(port)
            cls.before = dump_bones(port, "own-before.jsonl", GRABBED_FRAME)
            cls.before_project = save_project(port, "own-before.project.json")
            cls.answer = ask(port, "collapse_controllers")
            cls.after = dump_bones(port, "own-after.jsonl", GRABBED_FRAME)
            cls.folded = save_project(port, "own-after.project.json")
            cls.graph_after = graph_cells(port)

    def test_the_write_point_refuses_a_link_rotation_while_the_ik_is_on(self):
        print("[T245] a rotation on %r at frame %d before the fold: %s"
              % (KNEE, GRABBED_FRAME, fold(self.refused_before.get("text"), 400)))
        self.assertNotEqual(self.refused_before.get("exit_code"), 0,
                            "%r accepted a rotation key at frame %d while the model's own IK is ON there: then the fold"
                            " below proves nothing about what the switch writer is for"
                            % (KNEE, GRABBED_FRAME))
        self.assertIn(KNEE, self.refused_before.get("text") or "",
                      "the refusal does not name the bone it refused: %s" % fold(self.refused_before.get("text")))

    def test_the_fold_lands_the_chain_end_where_the_ik_bone_pointed(self):
        ran(self.answer, "collapse_controllers")
        print("[T245] collapse: %s" % fold(self.answer.get("text")))
        goal = point(self.before[IK_BONE])
        landed = point(self.after[ANKLE])
        error = distance(landed, goal)
        print("[T245] goal %r landed %r error %.9g (tolerance %.9g)" % (goal, landed, error, TOLERANCE))
        self.assertLessEqual(error, TOLERANCE,
                             "the folded frame replays its chain end at %r and the IK bone that drove it sits at %r"
                             " (%.9g MMD units apart, tolerance %.9g): the keys the fold wrote do not replay to the"
                             " pose the controller named" % (landed, goal, error, TOLERANCE))
        pre_fold = distance(landed, point(self.before[ANKLE]))
        print("[T245] the pose seen before the fold vs the replay: %.9g" % (pre_fold,))

    def test_the_chain_links_carry_fk_keys_and_the_frame_is_switched_off(self):
        for bone in CHAIN:
            self.assertIn(GRABBED_FRAME, bone_frames(self.folded, bone),
                          "the fold wrote no FK key on %r at frame %d (its frames are %r)"
                          % (bone, GRABBED_FRAME, bone_frames(self.folded, bone)))
            self.assertNotIn(GRABBED_FRAME, bone_frames(self.before_project, bone),
                             "precondition: the source motion carries no key on %r at frame %d"
                             % (bone, GRABBED_FRAME))
        self.assertIs(project_switch_records(self.folded, IK_BONE).get(GRABBED_FRAME), False,
                      "the folded frame's switch record is %r, so a consumer replaying this action would solve the"
                      " chain again on the frame whose FK keys were just written"
                      % (project_switch_records(self.folded, IK_BONE).get(GRABBED_FRAME),))

    def test_the_folded_frame_is_no_longer_solved_and_the_next_one_is_again(self):
        """折叠那一帧把 IK 关掉、区间之后按源动作恢复：再动 IK 骨，折叠过的那一帧不跟，下一帧跟。"""
        with PortOnAHostWithNoWindow("t245-own-chain-moved") as port:
            ran(ask(port, "open_project", path=self.folded), "open_project (the folded project)")
            moved = ask(port, "set_controller_value", name=IK_BONE, frame=GRABBED_FRAME, position="0.9,-0.3,0")
            ran(moved, "set_controller_value %r (moved after the fold)" % (IK_BONE,))
            bones_here = dump_bones(port, "own-moved-here.jsonl", GRABBED_FRAME)
            bones_next = dump_bones(port, "own-moved-next.jsonl", GRABBED_FRAME + 1)
        with PortOnAHostWithNoWindow("t245-own-chain-still") as port:
            ran(ask(port, "open_project", path=self.folded), "open_project (the folded project, unmoved)")
            still_here = dump_bones(port, "own-still-here.jsonl", GRABBED_FRAME)
            still_next = dump_bones(port, "own-still-next.jsonl", GRABBED_FRAME + 1)
        here = distance(point(bones_here[ANKLE]), point(still_here[ANKLE]))
        next_moved = distance(point(bones_next[ANKLE]), point(still_next[ANKLE]))
        print("[T245] moving the IK bone after the fold: folded frame moves %.9g, the frame after it moves %.9g"
              % (here, next_moved))
        self.assertLess(here, 1.0e-3,
                        "the chain end on the folded frame moved %.9g MMD units when the IK bone's own key moved: that"
                        " frame is still being re-solved instead of replaying the FK keys the fold wrote" % (here,))
        self.assertGreater(next_moved, 1.0e-2,
                           "the chain end on the frame after the folded one did not move (%.9g) when the IK bone moved:"
                           " the source action's ON state was not restored there, so this judgement could not see a"
                           " re-solve at all" % (next_moved,))
        self.assertIs(switch_at(self.source_ik, IK_BONE, GRABBED_FRAME + 1), True,
                      "precondition: the source action has this IK ON at frame %d" % (GRABBED_FRAME + 1,))

    def test_counter_evidence_a_rest_rotation_does_not_land_on_the_goal(self):
        """反证：把折叠写下的肘键换成静置，'链末端落在 IK 骨指的地方' 就红。"""
        document = read_json(self.folded)
        for track in document["scene"]["models"][0]["motion"]["bone_tracks"]:
            if track.get("name") != KNEE:
                continue
            for key in track.get("keys") or []:
                if int(key["frame"]) == GRABBED_FRAME:
                    key["rotation"] = [0.0, 0.0, 0.0, 1.0]
        tampered = write_json(work("own-tampered.project.json"), document)
        with PortOnAHostWithNoWindow("t245-own-tampered") as port:
            ran(ask(port, "open_project", path=tampered), "open_project (the elbow's folded key replaced)")
            bones = dump_bones(port, "own-tampered.jsonl", GRABBED_FRAME)
        error = distance(point(bones[ANKLE]), point(self.before[IK_BONE]))
        print("[T245] the elbow's folded key replaced by the rest rotation: the chain end lands %.9g from the goal"
              % (error,))
        self.assertGreater(error, TOLERANCE,
                           "the elbow's folded key was replaced by the rest rotation and the chain end still lands %.9g"
                           " from the goal: this criterion cannot see a fold that wrote the wrong answer" % (error,))


class OneUndoPutsTheBoneKeysAndTheSwitchBackTest(unittest.TestCase):
    """三：撤销一次，链上的骨键与 IK 开关键一起回来。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t245-undo") as port:
            open_session(port)
            ran(ask(port, "build_ik_graph"), "build_ik_graph")
            ran(ask(port, "set_controller_value", name=IK_BONE, frame=GRABBED_FRAME, position=GRAB),
                "set_controller_value %r" % (IK_BONE,))
            cls.before = save_project(port, "undo-before.project.json")
            cls.stack_before = undo_stack(port)
            cls.answer = ask(port, "collapse_controllers")
            cls.after = save_project(port, "undo-after.project.json")
            cls.stack_after = undo_stack(port)
            cls.undo = ask(port, "undo")
            cls.undone = save_project(port, "undo-undone.project.json")
            cls.stack_undone = undo_stack(port)

    def test_the_fold_lands_exactly_one_undo_step(self):
        print("[T245] undo: %s" % fold(self.undo.get("text"), 600))
        ran(self.undo, "undo")
        self.assertNotEqual(read_bytes(self.before), read_bytes(self.after),
                            "precondition: the fold changed the project (otherwise undo proves nothing)")
        self.assertIn(GRABBED_FRAME, [int(frame) for frame in project_switch_records(self.after, IK_BONE)],
                      "precondition: the fold wrote a switch record on frame %d: %r"
                      % (GRABBED_FRAME, project_switch_records(self.after, IK_BONE)))
        self.assertEqual(self.stack_after["undo_cursor"], self.stack_before["undo_cursor"] + 1,
                         "the fold landed %d undo step(s) (cursor %r -> %r): the bone keys, the switch keys and the"
                         " controller keys are ONE transaction"
                         % (self.stack_after["undo_cursor"] - self.stack_before["undo_cursor"],
                            self.stack_before, self.stack_after))

    def test_one_undo_puts_the_bone_keys_and_the_switch_keys_back(self):
        self.assertEqual(read_bytes(self.undone), read_bytes(self.before),
                         "undoing the fold did not put the project back byte for byte (%d -> %d bytes): the bone keys"
                         " and the IK switch keys are one transaction"
                         % (len(read_bytes(self.before)), len(read_bytes(self.undone))))
        self.assertEqual(self.stack_undone["undo_cursor"], self.stack_before["undo_cursor"],
                         "undo left the stack's cursor at %r instead of %r" % (self.stack_undone, self.stack_before))
        for bone in CHAIN:
            self.assertNotIn(GRABBED_FRAME, bone_frames(self.undone, bone),
                             "undo left the bone key the fold wrote on %r: %r"
                             % (bone, bone_frames(self.undone, bone)))
        self.assertNotIn(GRABBED_FRAME, project_switch_records(self.undone, IK_BONE),
                         "undo left the switch record the fold wrote on frame %d: %r"
                         % (GRABBED_FRAME, project_switch_records(self.undone, IK_BONE)))

    def test_counter_evidence_a_half_restore_is_caught(self):
        """反证：只有骨键回来、开关没回来的样子，与折叠前不是同一份字节。"""
        document = read_json(self.after)
        motion = document["scene"]["models"][0]["motion"]
        for bone in CHAIN:
            key = None
            for track in motion["bone_tracks"]:
                if track.get("name") == bone:
                    for entry in track.get("keys") or []:
                        if int(entry["frame"]) == GRABBED_FRAME:
                            key = dict(entry)
            self.assertIsNotNone(key, "the folded project carries no key on %r at frame %d to put back"
                                 % (bone, GRABBED_FRAME))
            motion["bone_tracks"].append({"name": bone, "keys": [key]})
        for track in motion.get("ik_tracks") or []:
            if track.get("name") != IK_BONE:
                continue
            track["keys"] = [entry for entry in track.get("keys") or []
                             if int(entry["frame"]) not in (GRABBED_FRAME, GRABBED_FRAME + 1)]
        half = write_json(work("undo-half.project.json"), document)
        self.assertNotEqual(read_bytes(half), read_bytes(self.before),
                            "a project where only the bone keys came back (the switch stayed off) is byte identical to"
                            " the one before the fold: this criterion cannot see a half restore")


class FoldingTwiceIsFoldingOnceTest(unittest.TestCase):
    """四：折两次的产物逐字节等于折一次。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t245-twice") as port:
            open_session(port)
            ran(ask(port, "build_ik_graph"), "build_ik_graph")
            ran(ask(port, "set_controller_value", name=IK_BONE, frame=GRABBED_FRAME, position=GRAB),
                "set_controller_value %r" % (IK_BONE,))
            ran(ask(port, "collapse_controllers"), "collapse_controllers (the first)")
            cls.once = save_project(port, "twice-once.project.json")
            cls.once_evidence = evidence(port)
            cls.depth_once = undo_depth(port)
            cls.again = ask(port, "collapse_controllers")
            cls.twice = save_project(port, "twice-twice.project.json")
            cls.twice_evidence = evidence(port)
            cls.depth_twice = undo_depth(port)

    def test_the_second_fold_says_it_had_nothing_to_do(self):
        print("[T245] the second fold: %s" % fold(self.again.get("text")))
        ran(self.again, "collapse_controllers")
        self.assertEqual(self.depth_twice, self.depth_once,
                         "the second fold landed an undo step: %r -> %r" % (self.depth_once, self.depth_twice))
        self.assertIn("0 of", self.again.get("text") or "",
                      "the second fold does not say it folded 0 frames: %s" % fold(self.again.get("text")))

    def test_the_second_fold_changes_no_byte(self):
        self.assertEqual(read_bytes(self.once), read_bytes(self.twice),
                         "folding twice is not folding once: the project is %d bytes after one fold and %d after two"
                         % (len(read_bytes(self.once)), len(read_bytes(self.twice))))
        self.assertEqual(self.once_evidence["product_sha256"], self.twice_evidence["product_sha256"],
                         "folding twice got two answers: the motion encodes to %r and then to %r"
                         % (self.once_evidence["product_sha256"], self.twice_evidence["product_sha256"]))

    def test_counter_evidence_a_flipped_switch_is_a_second_answer(self):
        document = read_json(self.twice)
        for track in document["scene"]["models"][0]["motion"].get("ik_tracks") or []:
            if track.get("name") != IK_BONE:
                continue
            for key in track.get("keys") or []:
                if int(key["frame"]) == GRABBED_FRAME:
                    key["enabled"] = True
        tampered = write_json(work("twice-tampered.project.json"), document)
        self.assertNotEqual(read_bytes(self.once), read_bytes(tampered),
                            "a project whose folded-frame switch reads ON stayed byte identical to the folded one: the"
                            " comparison of this module cannot see a second answer")


class AnOnlySwitchMotionIsNotEmptyTest(unittest.TestCase):
    """一条只带开关记录的动作不是空动作（与票 04「只写了控制器键的动作不空」同形）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t245-empty") as port:
            open_session(port)
            cls.base = save_project(port, "empty-base.project.json", frame=0)
        cls.only_switch = write_json(work("only-switch.project.json"), cls.stripped(True))
        cls.empty = write_json(work("empty.project.json"), cls.stripped(False))

    @classmethod
    def stripped(cls, keep_switch):
        document = read_json(cls.base)
        motion = document["scene"]["models"][0]["motion"]
        motion["bone_tracks"] = []
        motion["morph_tracks"] = []
        motion["controller_tracks"] = []
        motion["camera_keys"] = []
        motion["ik_tracks"] = ([{"name": IK_BONE, "keys": [{"frame": 0, "enabled": False}]}] if keep_switch else [])
        document["scene"]["camera_keys"] = []
        return document

    def reading(self, path):
        with PortOnAHostWithNoWindow("t245-empty-read") as port:
            ran(ask(port, "open_project", path=path), "open_project %r" % (os.path.basename(path),))
            return cells(ran(ask(port, "controller_value", name=IK_BONE, frame=0), "controller_value %r" % (IK_BONE,)),
                         "controller_value %r" % (IK_BONE,),
                         ("controller_kind", "controller_key", "controller_motion_empty"))

    def test_a_motion_whose_only_data_is_a_switch_record_is_not_empty(self):
        only_switch = self.reading(self.only_switch)
        empty = self.reading(self.empty)
        print("[T245] only a switch: %r / no key at all: %r" % (only_switch, empty))
        self.assertEqual(only_switch["controller_kind"], "bone",
                         "precondition: this reading addresses a bone of the model: %r" % (only_switch,))
        self.assertIs(only_switch["controller_motion_empty"], False,
                      "a motion whose only content is one IK switch record is reported as EMPTY (%r): then a switch"
                      " write would be an edit the product says is not there" % (only_switch,))
        self.assertIs(empty["controller_motion_empty"], True,
                      "precondition: the same project with the switch record removed reports an empty motion: %r"
                      % (empty,))


class TheSwitchTravelsWithTheProjectTest(unittest.TestCase):
    """五：写过的 IK 开关随工程存、读回来逐格相同。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        with PortOnAHostWithNoWindow("t245-roundtrip") as port:
            open_session(port)
            ran(ask(port, "build_ik_graph"), "build_ik_graph")
            ran(ask(port, "set_controller_value", name=IK_BONE, frame=GRABBED_FRAME, position=GRAB),
                "set_controller_value %r" % (IK_BONE,))
            ran(ask(port, "collapse_controllers"), "collapse_controllers")
            cls.saved = save_project(port, "roundtrip-folded.project.json")
        with PortOnAHostWithNoWindow("t245-roundtrip-again") as port:
            ran(ask(port, "open_project", path=cls.saved), "open_project (the folded project)")
            cls.graph = graph_cells(port)
            cls.resaved = save_project(port, "roundtrip-resaved.project.json")

    def test_the_switch_comes_back_cell_for_cell(self):
        written = project_switch_records(self.saved, IK_BONE)
        print("[T245] the switch written to the project: %r" % (written,))
        read_back = project_switch_records(self.resaved, IK_BONE)
        self.assertEqual(read_back, written,
                         "the switch does not survive the project round trip: written %r, read back %r"
                         % (written, read_back))
        self.assertIn(GRABBED_FRAME, written,
                      "the project the fold wrote carries no switch record on frame %d: %r" % (GRABBED_FRAME, written))

    def test_the_project_round_trip_is_byte_stable(self):
        self.assertEqual(read_bytes(self.resaved), read_bytes(self.saved),
                         "saving the reopened project is not the same bytes (%d -> %d): the switch's own cell is not"
                         " the one that was written"
                         % (len(read_bytes(self.saved)), len(read_bytes(self.resaved))))
        self.assertEqual(self.graph["ik_graph_source"], "project",
                         "precondition: this session holds the graph the project carried (source %r)"
                         % (self.graph["ik_graph_source"],))

    def test_counter_evidence_a_moved_record_is_read_back_moved(self):
        document = read_json(self.saved)
        for track in document["scene"]["models"][0]["motion"].get("ik_tracks") or []:
            if track.get("name") != IK_BONE:
                continue
            for key in track.get("keys") or []:
                if int(key["frame"]) == GRABBED_FRAME + 1:
                    key["frame"] = GRABBED_FRAME + 2
        tampered = write_json(work("roundtrip-moved.project.json"), document)
        with PortOnAHostWithNoWindow("t245-roundtrip-moved") as port:
            ran(ask(port, "open_project", path=tampered), "open_project (one switch record moved)")
            again = save_project(port, "roundtrip-moved-again.project.json")
        moved = project_switch_records(again, IK_BONE)
        self.assertNotIn(GRABBED_FRAME + 1, moved,
                         "the record moved to frame %d was read back at %d: this reading does not follow the frame it"
                         " was written at" % (GRABBED_FRAME + 2, GRABBED_FRAME + 1))
        self.assertIn(GRABBED_FRAME + 2, moved,
                      "the moved record is not in the round trip's own file: %r" % (moved,))


class TheFoldWritesOnlyBoneKeysAndSwitchesTest(unittest.TestCase):
    """六：折叠只写骨键与开关——PMX 的关节限位与迭代数一个字节不动。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.model_sha_before = hashing.sha256_bytes(read_bytes(MODEL))
        with PortOnAHostWithNoWindow("t245-only-two") as port:
            open_session(port)
            ran(ask(port, "build_ik_graph"), "build_ik_graph")
            ran(ask(port, "set_controller_value", name=IK_BONE, frame=GRABBED_FRAME, position=GRAB),
                "set_controller_value %r" % (IK_BONE,))
            cls.before = save_project(port, "only-before.project.json")
            ran(ask(port, "collapse_controllers"), "collapse_controllers")
            cls.after = save_project(port, "only-after.project.json")
        cls.model_sha_after = hashing.sha256_bytes(read_bytes(MODEL))

    def test_the_model_file_is_not_touched(self):
        self.assertEqual(self.model_sha_after, self.model_sha_before,
                         "the model file changed while the session folded a motion into FK (%r -> %r): a fold writes"
                         " bone keys and switches, never a PMX byte"
                         % (self.model_sha_before, self.model_sha_after))

    def test_the_graph_with_the_limits_and_the_iterations_is_not_touched(self):
        before = the_graph_blob(read_json(self.before))
        after = the_graph_blob(read_json(self.after))
        text = before.get("text") or ""
        print("[T245] the graph text the project carries: %s" % fold(text, 400))
        self.assertIn("iterations=", text,
                      "the graph this project carries does not name an iteration count, so 'the fold leaves it alone'"
                      " would be true of nothing: %s" % fold(text, 400))
        self.assertIn("limit=", text,
                      "the graph this project carries does not name a joint limit box, so 'the fold leaves it alone'"
                      " would be true of nothing: %s" % fold(text, 400))
        self.assertEqual(before, after,
                         "the fold changed the constraint graph the project carries (limits, iterations or links):"
                         " %r -> %r" % (before, after))

    def test_only_bone_tracks_and_switch_tracks_changed(self):
        before = read_json(self.before)
        after = read_json(self.after)
        changed = changed_paths(before, after)
        motion_changes = [name for name in changed if ".motion.bone_tracks" in name or ".motion.ik_tracks" in name]
        others = [name for name in changed if name not in motion_changes]
        print("[T245] the project members the fold changed: %d in bone/ik tracks, others %r"
              % (len(motion_changes), others[:8]))
        self.assertTrue(motion_changes, "the fold changed nothing in the motion's bone or switch tracks: the"
                                        " comparison of this module cannot see the fold")
        self.assertEqual(others, [],
                         "the fold changed members outside the bone keys and the IK switches: %r" % (others[:12],))

    def test_counter_evidence_a_changed_graph_is_caught(self):
        document = read_json(self.after)
        blob_of = the_graph_blob(document)
        text = blob_of["text"]
        marker = "iterations="
        at = text.index(marker) + len(marker)
        end = at
        while end < len(text) and text[end].isdigit():
            end += 1
        blob_of["text"] = text[:at] + str(int(text[at:end]) + 1) + text[end:]
        blob = blob_of["text"].encode("utf-8")
        blob_of["bytes"] = len(blob)
        blob_of["sha256"] = hashing.sha256_bytes(blob)
        tampered = write_json(work("only-graph-tampered.project.json"), document)
        with PortOnAHostWithNoWindow("t245-only-graph") as port:
            ran(ask(port, "open_project", path=tampered), "open_project (the graph's iteration count changed)")
            again = save_project(port, "only-graph-tampered-again.project.json")
        self.assertNotEqual(the_graph_blob(read_json(again)), the_graph_blob(read_json(self.after)),
                            "a project whose graph iteration count was changed came back identical: the graph"
                            " comparison of this module reads nothing")


class BothPathsWriteTheSameSwitchTest(unittest.TestCase):
    """一（同一条语义）：命令行 collapse 与会话折叠写出来的开关逐格相同。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(WORK, exist_ok=True)
        cls.source_records = switch_records(parse_ik_section(MOTION), IK_BONE)
        graph = work("paths.ikgraph")
        keyed = work("paths-keyed.vmd")
        cls.product = work("paths-cli-folded.vmd")
        cls.cli_log = ""
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("%s is missing; remedy: mise run build" % MMDM)
        cls.graph_path = graph
        cls.keyed_path = keyed
        with PortOnAHostWithNoWindow("t245-paths-session") as port:
            open_session(port)
            ran(ask(port, "build_ik_graph"), "build_ik_graph")
            ran(ask(port, "set_controller_value", name=IK_BONE, frame=GRABBED_FRAME, position=GRAB),
                "set_controller_value %r" % (IK_BONE,))
            ran(ask(port, "collapse_controllers"), "collapse_controllers")
            cls.session_project = save_project(port, "paths-session.project.json")
        cls.graph_answer = cls.cli("ik_graph_from_model", "--model", MODEL, "--bindings", graph)
        cls.key_answer = cls.cli("motion_set_key", "--model", MODEL, "--motion", MOTION, "--bone", IK_BONE,
                                 "--frame", str(GRABBED_FRAME), "--translation", GRAB, "--output", keyed)
        cls.fold_answer = cls.cli("collapse", "--model", MODEL, "--motion", keyed, "--bindings", graph,
                                  "--output", cls.product, "--pmx_ik_fold", "off")
        cls.cli_log = cls.fold_answer.stdout or ""
        cls.cli_records = switch_records(parse_ik_section(cls.product), IK_BONE)

    @classmethod
    def cli(cls, *argv):
        proc = subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              cwd=ROOT)
        if proc.returncode != 0:
            raise AssertionError(" | ".join(argv) + " failed (exit %d): %s %s"
                                 % (proc.returncode, fold(proc.stdout, 500), fold(proc.stderr, 500)))
        return proc

    def test_the_command_line_wrote_the_same_frames(self):
        print("[T245] the command line's IK section for %r: %r" % (IK_BONE, self.cli_records))
        for line in self.cli_log.splitlines():
            if "pmx_ik" in line:
                print("[T245] %s" % line.strip()[:300])
        self.assertIn(GRABBED_FRAME, self.cli_records,
                      "the command line's collapse wrote no switch record on frame %d (%r)"
                      % (GRABBED_FRAME, self.cli_records))
        self.assertIs(self.cli_records[GRABBED_FRAME], False,
                      "the command line switched the model's own IK ON on the frame it folded: %r" % (self.cli_records,))

    def test_both_paths_write_the_same_switch_cell_for_cell(self):
        session_records = project_switch_records(self.session_project, IK_BONE)
        print("[T245] session %r vs command line %r" % (session_records, self.cli_records))
        self.assertEqual(self.cli_records, session_records,
                         "the two paths that fold a controller into FK wrote different IK switches for the same action:"
                         " the session says %r, the command line says %r" % (session_records, self.cli_records))
        for frame, enabled in self.source_records.items():
            self.assertIs(session_records.get(frame), enabled,
                          "the source action's own record at frame %d (%r) did not survive: %r"
                          % (frame, enabled, session_records.get(frame)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
