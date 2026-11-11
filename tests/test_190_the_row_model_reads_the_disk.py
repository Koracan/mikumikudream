#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 02：行模型是会话侧的一条只读派生读数，而且它按盘上的字节排。

这一支跑在**没有窗口的宿主**上（mmdm.exe --session start，不链 Qt）：行模型与那一串身份都是会话事实，
删掉窗口也成立。期望值来自 assets/fixtures/structure-groups.pmx / .vmd 的字节（tests/fixture_bytes.py
自己解析），不是被测实现自报的东西。

判四件事：
一、行序逐项：镜头一行在最前（场景自己的轨，顶级）、模型一行、PMX 表示枠顺序（组行在其内部骨序之前，内部骨序
    照文件里的顺序，不是骨序号顺序）、未分组（不在任何表示枠里的骨一个不丢）、形态四个类别、每根带 IK 的骨一行。
二、每一行有键的帧：骨键 / 形态键 / IK 键 / 相机键，逐行对照 VMD 的字节。
三、同一份动作读两次，答案的数据那一半逐字节相同；读一次「上一次结果」那一格不写。
四、形态行今天存在、内容为空，而且读数自己说得出这一层没有求值支持。
票 15b 削过：morph_note 与每条 morph 行的 empty_reason 里「no morph evaluation support」这句措辞（morph_evaluation_supported 那一格与「有 morph 行」都留着）。重新立的条件：成因变成机读的 code 格。
票 14 削过：morph_evaluation_supported 那一格与"这一份模型有形态行"这一条——那笔断言换成了逐形态的一格
（这一种形态被权重驱动之后会不会改变画面），它由 tests/test_255_* 判；本模块不再有"过了期的整层断言"可读。
重新立的条件：一份模型上存在第二处"整层"的说法。
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _extra in (HERE, os.path.join(ROOT, "tools")):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import fixture_bytes as fb  # noqa: E402
from door_support import door  # noqa: E402
from control_port_support import a_run_request, run_code  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "structure-groups.pmx")
MOTION = os.path.join(FIXTURES, "structure-groups.vmd")
CAMERA_MOTION = os.path.join(FIXTURES, "camera-only.vmd")

MORPH_CATEGORIES = ("system", "eyebrow", "eye", "mouth")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def frame_map(keys, field):
    out = {}
    for key in keys:
        out.setdefault(key[field], set()).add(key["frame"])
    return out


def ik_frames(vmd):
    out = {}
    for key in vmd["ik_keys"]:
        for name, _enabled in key["enables"]:
            out.setdefault(name, set()).add(key["frame"])
    return out


def sorted_frames(values):
    return sorted(values or ())


def bone_row(slot, bones, parent, bone_frames):
    return {"identity": "bone:%d" % slot, "kind": "bone", "level": 2, "parent": parent,
            "key_frames": sorted_frames(bone_frames.get(bones[slot]["name"]))}


def expected_rows(pmx, vmd):
    """盘上的字节说的是什么：行序、父行、身份与每一行有键的帧。"""
    bones = pmx["bones"]
    bone_frames = frame_map(vmd["bone_keys"], "name")
    morph_frames = frame_map(vmd["morph_keys"], "name")
    rows = [{"identity": "camera:0", "kind": "camera", "level": 0, "parent": "",
             "key_frames": sorted(vmd["camera_keys"])},
            {"identity": "model:0", "kind": "model", "level": 0, "parent": ""}]
    claimed = set()
    for frame_index, frame in enumerate(pmx["frames"]):
        children = []
        for element in frame["elements"]:
            if element["target"] != 0:
                continue
            slot = element["index"]
            if slot in claimed:
                continue
            claimed.add(slot)
            children.append(bone_row(slot, bones, "group:%d" % frame_index, bone_frames))
        group_frames = set()
        for child in children:
            group_frames.update(child["key_frames"])
        rows.append({"identity": "group:%d" % frame_index, "kind": "group", "level": 1, "parent": "model:0",
                     "special": bool(frame["special_flag"]), "key_frames": sorted(group_frames),
                     "name": frame["name"]})
        rows.extend(children)
    ungrouped = [bone_row(slot, bones, "group:ungrouped", bone_frames)
                 for slot in range(len(bones)) if slot not in claimed]
    if ungrouped:
        ungrouped_frames = set()
        for child in ungrouped:
            ungrouped_frames.update(child["key_frames"])
        rows.append({"identity": "group:ungrouped", "kind": "group", "level": 1, "parent": "model:0",
                     "special": False, "key_frames": sorted(ungrouped_frames), "name": "ungrouped"})
        rows.extend(ungrouped)
    categories = list(MORPH_CATEGORIES)
    if any(morph["category"] not in range(len(MORPH_CATEGORIES)) for morph in pmx["morphs"]):
        categories.append("other")
    for category in categories:
        children = []
        for index, morph in enumerate(pmx["morphs"]):
            byte = morph["category"]
            name = MORPH_CATEGORIES[byte] if byte < len(MORPH_CATEGORIES) else "other"
            if name != category:
                continue
            children.append({"identity": "morph:%d" % index, "kind": "morph", "level": 2,
                             "parent": "group:morph." + category,
                             "key_frames": sorted_frames(morph_frames.get(morph["name"]))})
        group_frames = set()
        for child in children:
            group_frames.update(child["key_frames"])
        rows.append({"identity": "group:morph." + category, "kind": "group", "level": 1, "parent": "model:0",
                     "special": False, "key_frames": sorted(group_frames), "name": category})
        rows.extend(children)
    ik_by_name = ik_frames(vmd)
    for slot, bone in enumerate(bones):
        if not (bone["flags"] & fb.PMX_BONE_FLAG_IK):
            continue
        rows.append({"identity": "ik:%d" % slot, "kind": "ik", "level": 1, "parent": "model:0",
                     "key_frames": sorted_frames(ik_by_name.get(bone["name"]))})
    everything = set()
    for row in rows[1:]:
        everything.update(row.get("key_frames") or ())
    rows[1]["key_frames"] = sorted(everything)
    return rows


def row_problems(expected, got):
    problems = []
    if len(expected) != len(got):
        problems.append("the row model has %d row(s) and the bytes on disk say %d: %r"
                        % (len(got), len(expected), [row.get("identity") for row in got]))
    for index, want in enumerate(expected):
        if index >= len(got):
            break
        have = got[index]
        where = "row %d (%s)" % (index, want["identity"])
        if have.get("identity") != want["identity"]:
            problems.append("%s: the row model puts %r there" % (where, have.get("identity")))
            continue
        if have.get("kind") != want["kind"]:
            problems.append("%s: kind=%r, the bytes say %r" % (where, have.get("kind"), want["kind"]))
        if have.get("level") != want["level"]:
            problems.append("%s: level=%r, the bytes say %r" % (where, have.get("level"), want["level"]))
        if have.get("parent") != want["parent"]:
            problems.append("%s: parent=%r, the bytes say %r" % (where, have.get("parent"), want["parent"]))
        if "special" in want and bool(have.get("special")) != want["special"]:
            problems.append("%s: special=%r, the bytes say %r" % (where, have.get("special"), want["special"]))
        if "name" in want and have.get("name") != want["name"]:
            problems.append("%s: name=%r, the bytes say %r" % (where, have.get("name"), want["name"]))
        if list(have.get("key_frames") or ()) != list(want["key_frames"]):
            problems.append("%s: key_frames=%r, the bytes on disk say %r"
                            % (where, have.get("key_frames"), want["key_frames"]))
    return problems


def row_model_request():
    return json.dumps(a_run_request("import mmdm\n"
                                    "result['data'] = mmdm.invoke_operator('row_model')['data']\n")).encode("utf-8")


def raw_data_text(payload):
    """答案里 data 那一格的原文：读两次逐字节相同，读的是这一份字节。"""
    text = payload.split(b"\x00", 1)[0].decode("utf-8")
    marker = '"data":'
    at = text.find(marker)
    if at < 0:
        return None
    at += len(marker)
    depth = 0
    in_string = False
    escaped = False
    for index in range(at, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
            if depth == 0:
                return text[at:index + 1]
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



class TheRowModelReadsTheDiskTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.pmx = fb.pmx(read_bytes(MODEL))
        cls.vmd = fb.vmd(read_bytes(MOTION))
        cls.expected = expected_rows(cls.pmx, cls.vmd)
        cls.port = PortOnAHostWithNoWindow(label="t190-row-model")
        if cls.port.port is None:
            raise AssertionError("the host with no window opened no control port at all")
        cls.opened = [entry_answer(cls.port, name, params) for name, params in door(MODEL, MOTION)]
        cls.account_before = entry_answer(cls.port, "state")
        cls.raw_first = cls.port.ask_raw(row_model_request())
        cls.raw_second = cls.port.ask_raw(row_model_request())
        cls.answer_first = json.loads(cls.raw_first.split(b"\x00", 1)[0].decode("utf-8")).get("result") or {}
        cls.account_after = entry_answer(cls.port, "state")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    def test_the_fixture_on_disk_really_has_the_frames_and_the_ungrouped_bone(self):
        """前提：这份样机自己就是"多表示枠 + 有骨不在任何枠里 + 四个类别都有形态"，不是空读。"""
        self.assertGreaterEqual(len(self.pmx["frames"]), 4, self.pmx["frames"])
        self.assertGreaterEqual(len(self.pmx["morphs"]), 4, self.pmx["morphs"])
        self.assertTrue(any(frame["special_flag"] for frame in self.pmx["frames"]))
        self.assertTrue([row for row in self.expected if row["identity"] == "group:ungrouped"],
                        "this fixture has no bone outside every display frame: the ungrouped group would"
                        " spin on nothing")
        self.assertTrue([row for row in self.expected if row["kind"] == "ik"],
                        "this fixture has no bone with an IK definition")
        self.assertTrue(any(row.get("key_frames") for row in self.expected if row["kind"] == "morph"),
                        "this fixture has no morph key: the morph row would carry nothing to judge")

    def test_the_row_model_is_read_on_a_host_with_no_window(self):
        for answer in self.opened:
            self.assertEqual(answer.get("exit_code"), 0,
                             "opening the fixture on the host with no window did not run: %r"
                             % (answer.get("refusal"),))
        self.assertIs((self.answer_first.get("data") or {}).get("has_model"), True,
                      "the row model has no model on the host that just opened one")

    def test_every_row_is_the_row_the_bytes_on_disk_describe(self):
        rows = (self.answer_first.get("data") or {}).get("rows") or []
        self.assertEqual(row_problems(self.expected, rows), [])

    def test_the_counts_are_the_bytes_on_disk(self):
        data = self.answer_first.get("data") or {}
        bone_rows = [row for row in self.expected if row["kind"] == "bone"]
        morph_rows = [row for row in self.expected if row["kind"] == "morph"]
        ik_rows = [row for row in self.expected if row["kind"] == "ik"]
        morph_items = sum(1 for frame in self.pmx["frames"] for element in frame["elements"]
                          if element["target"] == 1)
        self.assertEqual(data.get("rows_total"), len(self.expected))
        self.assertEqual(data.get("groups"), len([row for row in self.expected if row["kind"] == "group"]))
        self.assertEqual(data.get("bone_rows"), len(bone_rows))
        self.assertEqual(data.get("morph_rows"), len(morph_rows))
        self.assertEqual(data.get("camera_rows"), 1)
        self.assertEqual(data.get("ik_rows"), len(ik_rows))
        self.assertEqual(data.get("ungrouped_bones"),
                         len([row for row in bone_rows if row["parent"] == "group:ungrouped"]))
        self.assertEqual(data.get("morph_items_under_display_frames"), morph_items)
        self.assertEqual(data.get("duplicate_bone_items"), 0)

    def test_the_same_motion_read_twice_is_the_same_bytes(self):
        first = raw_data_text(self.raw_first)
        second = raw_data_text(self.raw_second)
        self.assertIsNotNone(first, "the answer carries no data block to compare")
        self.assertEqual(first, second,
                         "two reads of the same motion answered two different documents: the row model"
                         " is a derived reading, so it has to be byte-identical")
        self.assertGreater(len(first), 100, "the data block is too short to be the row model: %r" % first[:120])

    def test_a_read_moves_the_session_not(self):
        before = self.account_before.get("data") or {}
        after = self.account_after.get("data") or {}
        self.assertTrue(before, "the state reading before the three reads answered nothing to compare")
        differing = sorted(cell for cell in set(before) | set(after) if before.get(cell) != after.get(cell))
        self.assertEqual(differing, [],
                         "the three reads moved the session: the cell(s) %r went %r -> %r"
                         % (differing, [before.get(cell) for cell in differing],
                            [after.get(cell) for cell in differing]))

    def test_a_row_identity_selects_that_row_with_no_window_at_all(self):
        selected = entry_answer(self.port, "select_row", {"row": "bone:2"})
        self.assertEqual(selected.get("exit_code"), 0,
                         "select_row(bone:2) was refused on the host with no window: %r"
                         % (selected.get("text"),))
        state = entry_answer(self.port, "state")
        self.assertEqual((state.get("data") or {}).get("selected_bone"), 2,
                         "a click by identity did not select bone 2 with no window at all: %r"
                         % (state.get("data"),))
        group = entry_answer(self.port, "select_row", {"row": "group:1"})
        self.assertIs(group.get("refused"), True,
                      "a group row changed the selection (a group row only folds in the view): %r" % (group,))
        self.assertIn("group:1", str(group.get("text") or ""))
        after = entry_answer(self.port, "state")
        self.assertEqual((after.get("data") or {}).get("selected_bone"), 2,
                         "clicking a group row changed the session's selection")




class TheCameraRowFollowsTheCameraTrackTest(unittest.TestCase):

    def test_the_camera_row_carries_the_camera_track_on_disk(self):
        camera = fb.vmd(read_bytes(CAMERA_MOTION))
        port = PortOnAHostWithNoWindow(label="t190-camera-row")
        try:
            if port.port is None:
                raise AssertionError("the host with no window opened no control port at all")
            #   镜头轨走它自己那道门：这一份 VMD 只有镜头键，动作门进来一条键也装不上。
            for name, params in door(MODEL) + [("open_camera", {"path": CAMERA_MOTION})]:
                entry_answer(port, name, params)
            answer = entry_answer(port, "row_model")
        finally:
            port.close()
        rows = (answer.get("data") or {}).get("rows") or []
        camera_rows = [row for row in rows if row.get("kind") == "camera"]
        self.assertEqual(len(camera_rows), 1, "the row model has %d camera row(s)" % len(camera_rows))
        self.assertEqual(list(camera_rows[0].get("key_frames") or ()), sorted(camera["camera_keys"]),
                         "the camera row's key frames are not the camera track's frames on disk")


if __name__ == "__main__":
    unittest.main(verbosity=2)
