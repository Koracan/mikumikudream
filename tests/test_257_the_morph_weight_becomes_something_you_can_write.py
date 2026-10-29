#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起一个窗口进程（一次 python 入口跑完整串：握候选、播放中回车、停播），
#   所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""票 12：形态的权重成为一件写得下去的东西。

判的是形态那一条从拖到交付的纵切：候选姿态多一格形态权重（求值在采样之后读它，画面跟着变）、
编辑记录多一种形态键、写回缝多一条形态写算子、撤销认它、工程往返与导出带它。手感沿用骨骼那一套：
握着候选不写任何东西，回车一次事务一条撤销项，播放中整条拒绝。

样机是 assets/fixtures/single-leg-ik.pmx 自带的那一条顶点型形态（名字从资产里读，不写死）：它的动作
single-leg-ik.vmd 一个形态键都没有，所以这一帧采出来的权重是 0，握着 1.0 时画面必须变。

六组读数，期望值都来自资产、产品自己的另一条读数或产物的字节：
一、握着权重：state 的 candidate_morphs=1、gesture_morphs 是那条形态的名字、撤销栈两格不动；顶点流摘要
   （content_digest 的 viewport_batch）在握着 1.0 时与 0 时不同，握着 0.0 时与不握时也不同。
二、松手不落笔：形态那一行的 key_frames 还是空的，键数、撤销栈与握着之前逐格相同。
三、回车落笔：形态行多出那一帧，撤销游标 +1；顶点流摘要等于握着同一份权重时的摘要（同一个数，两条路
   同一张画面）；存盘之后那份工程里那一行还在，重开之后的摘要与落笔之后逐位相同（权重逐位回来了）。
四、撤销一次：那一帧消失，撤销游标回到原处，顶点流摘要回到握着候选之前的那一份。
五、导出：烘焙产物里那条形态键的帧与权重与落笔的那个数逐位相同；形态段是透传，产物里形态键的条数
   等于动作自己那一份（两帧两条），不是逐帧采样出来的。
六、同时握着骨候选与形态候选：回车写两个键、一条撤销项（深度 +1）；撤销一次两个都回去，摘要回到原处。
   只有骨候选那一臂与今天逐格相同（形态行一格不动）。

反证：
- 反证一（产品级）：$MMDM_EDIT_BYPASS=direct-write 之上写同一个形态键，写回缝报 bypassed，而"这次写是
  经算子落下的"这一条必须红。
- 反证二（读数）：把两条摘要当作期望值互相换掉（握着 0.0 的摘要去比握着 1.0 的那一份），比较必须红。
- 反证三：$MMDM_RESTORE_BYPASS=direct-write 之上撤销，"撤销也是经算子落下的"这一条必须红。

判不了什么：
- 哪一种形态被拖了会真的改变画面，由行模型那一格（逐形态）回答，是另一张票；本模块只用一条顶点型形态，
  其余四类（材质、UV、翻转、脉冲）不判。
- 形态没有插值曲线，所以不判"键间的缓动"（VMD 的形态键本来也没有这个字段）。
- 形态的创作（改顶点偏移、新建或改名形态）不在这一批：本模块只写已有形态的权重。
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

import fixture_bytes  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from door_support import door  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t257-the-morph-weight-can-be-written")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.pmx")
MOTION = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.vmd")
FRAME = 0
OTHER_FRAME = 10
BONE = 0
BONE_COMPONENT = "px"
BONE_VALUE = 1.5
MORPH_WEIGHT = 1.0
OTHER_WEIGHT = 0.25

INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT",
              "MMDM_PICK_IGNORE_MARKER", "MMDM_PICK_NEAREST_BONE", "MMDM_GESTURE_IGNORE_MODEL")


def the_morph_of_the_asset():
    """样机的那一条形态：名字、它与采样表的序都从资产字节里读，不写死一个名字。"""
    with open(MODEL, "rb") as handle:
        morphs = fixture_bytes.pmx(handle.read())["morphs"]
    if len(morphs) != 1:
        raise AssertionError("the sample model carries %d morph(s), and this module's arms are written for the one"
                             " vertex morph: %r" % (len(morphs), morphs))
    if morphs[0]["type"] != fixture_bytes.PMX_MORPH_VERTEX:
        raise AssertionError("the sample model's morph %r is not a vertex morph (type %r): the picture-would-change"
                             " arm needs one that moves vertices" % (morphs[0]["name"], morphs[0]["type"]))
    return morphs[0]["name"]


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def picture_environment():
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    return environment, env


def run_cli(*argv):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    _environment, env = picture_environment()
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=env)


def run_window(script_path):
    environment, env = picture_environment()
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([environment.exe, "python", "--profile", "none", "--script", script_path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def fold(text, limit=2500):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def morph_keys_of(path):
    with open(path, "rb") as handle:
        return fixture_bytes.vmd(handle.read()).get("morph_keys") or []


class TheMorphWeightCanBeWritten(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.morph = the_morph_of_the_asset()
        cls.playback = cls.the_playback_arm()

    # ---- 产品面：一次无窗口会话，一条命令 -> 一次回答 --------------------------------------------

    def a_session(self, label, env=None, model=MODEL, motion=MOTION, project=None):
        port = PortOnAHostWithNoWindow("t257-" + label, env=env)
        port.__enter__()
        self.addCleanup(port.close)
        if project is not None:
            answer = self.ask(port, "open_project", path=project)
        else:
            for name, params in door(model, motion):
                answer = self.ask(port, name, **params)
        self.assertTrue(answer["ok"], "the session %r cannot be opened: %r" % (label, answer.get("text")))
        self.assertTrue(self.ask(port, "set_frame", frame=FRAME)["ok"], "the session cannot stand on frame 0")
        return port

    def ask(self, port, operator, **params):
        return port.ask_json({"op": "run_operator", "operator": operator, "context": "invoke",
                              "params": dict((name, str(value)) for name, value in params.items())})

    def state(self, port):
        answer = self.ask(port, "state")
        self.assertTrue(answer["ok"], "the state reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    def digest(self, port, frame=FRAME):
        answer = self.ask(port, "digest", scope="viewport_batch", frame=frame, start_frame=FRAME, preview="export")
        self.assertTrue(answer["ok"], "the vertex stream of this frame cannot be digested: %r"
                        % (answer.get("text"),))
        value = (answer.get("data") or {}).get("digest_value")
        if not value:
            raise AssertionError("the digest reading carries no value: %r" % (answer.get("data"),))
        return value

    def morph_row(self, port):
        """形态那一行：身份是 morph:<index>，这一帧有没有键读它自己的 key_frames。"""
        answer = self.ask(port, "row_model")
        self.assertTrue(answer["ok"], "the row model was refused: %r" % (answer.get("text"),))
        rows = [row for row in (answer.get("data") or {}).get("rows") or () if row.get("kind") == "morph"]
        if len(rows) != 1:
            raise AssertionError("the row model holds %d morph row(s), and this sample model has one morph: %r"
                                 % (len(rows), [row.get("identity") for row in rows]))
        return rows[0]

    def hold(self, port, weight):
        before = self.state(port)
        answer = self.ask(port, "edit_morph", morph=self.morph, weight=weight)
        self.assertTrue(answer["ok"], "holding the weight %s was refused: %r" % (weight, answer.get("text")))
        return before, self.state(port)

    # ---- 一、握着权重：画面跟着变，键一格不落 --------------------------------------------------

    def test_the_picture_follows_the_held_weight_and_no_key_is_written(self):
        port = self.a_session("picture")
        nothing = self.digest(port)
        keys_before = list(self.morph_row(port).get("key_frames") or ())
        before, held = self.hold(port, MORPH_WEIGHT)
        self.assertEqual(held.get("candidate_morphs"), 1,
                         "the candidate pose holds one morph weight, the answer says %r"
                         % (held.get("candidate_morphs"),))
        self.assertEqual(list(held.get("gesture_morphs") or ()), [self.morph],
                         "the candidate pose is on %r, the answer says %r"
                         % (self.morph, held.get("gesture_morphs")))
        for cell in ("undo_depth", "undo_cursor"):
            self.assertEqual(held.get(cell), before.get(cell),
                             "holding a morph weight is not an edit: the undo stack's %s moved %r -> %r"
                             % (cell, before.get(cell), held.get(cell)))
        self.assertEqual(list(self.morph_row(port).get("key_frames") or ()), keys_before,
                         "holding a morph weight wrote a key: the morph row's key frames are %r"
                         % (self.morph_row(port).get("key_frames"),))
        held_picture = self.digest(port)
        self.assertNotEqual(held_picture, nothing,
                            "the motion carries no morph key, so the sampled weight is 0 and holding %s has to change"
                            " the vertex stream; it answered the same digest (%s)" % (MORPH_WEIGHT, nothing))
        self.hold(port, 0.0)
        zero_picture = self.digest(port)
        self.assertNotEqual(zero_picture, held_picture,
                            "weight 0 and weight %s answered the same vertex stream (%s): this reading cannot tell the"
                            " two numbers apart" % (MORPH_WEIGHT, zero_picture))
        self.assertEqual(zero_picture, nothing,
                         "this motion carries no morph key, so holding weight 0 has to answer the picture the motion"
                         " itself makes (%s vs %s)" % (zero_picture, nothing))

    # ---- 二、松手不落笔 + 三、回车落笔 --------------------------------------------------------

    def test_the_return_writes_the_key_and_undo_takes_it_back(self):
        port = self.a_session("write")
        nothing = self.digest(port)
        self.hold(port, MORPH_WEIGHT)
        held_picture = self.digest(port)
        dropped = self.state(port)
        enter = self.ask(port, "keypose", bone="None", frame=FRAME)
        self.assertTrue(enter["ok"], "the Return was refused: %r" % (enter.get("text"),))
        written = self.state(port)
        self.assertEqual(written.get("undo_cursor"), dropped.get("undo_cursor") + 1,
                         "one Return is one edit: the undo cursor moved %r -> %r"
                         % (dropped.get("undo_cursor"), written.get("undo_cursor")))
        self.assertEqual(written.get("undo_depth"), dropped.get("undo_depth") + 1,
                         "one Return is one undo entry: depth %r -> %r"
                         % (dropped.get("undo_depth"), written.get("undo_depth")))
        self.assertEqual(written.get("candidate_morphs"), 0,
                         "after the Return the candidate is gone, the answer still holds %r"
                         % (written.get("candidate_morphs"),))
        frames = list(self.morph_row(port).get("key_frames") or ())
        self.assertEqual(frames, [FRAME], "the morph row holds keys on %r where the Return wrote frame %d"
                                        % (frames, FRAME))
        keyed_picture = self.digest(port)
        self.assertEqual(keyed_picture, held_picture,
                         "the key carries the number the candidate held, so the two pictures have to be the same:"
                         " held %s, keyed %s" % (held_picture, keyed_picture))
        self.assertNotEqual(keyed_picture, nothing,
                            "the key changed nothing in the picture (%s)" % (keyed_picture,))

        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "the undo was refused: %r" % (undo.get("text"),))
        undone = self.state(port)
        self.assertEqual(undone.get("undo_cursor"), dropped.get("undo_cursor"),
                         "the undo did not put the cursor back: %r -> %r"
                         % (written.get("undo_cursor"), undone.get("undo_cursor")))
        self.assertEqual(list(self.morph_row(port).get("key_frames") or ()), [],
                         "the undo left the morph key behind: %r" % (self.morph_row(port).get("key_frames"),))
        self.assertEqual(self.digest(port), nothing,
                         "after the undo the picture is not the one the keys made before the edit")

    # ---- 三（续）、工程往返 ---------------------------------------------------------------------

    def test_the_saved_project_carries_the_morph_key(self):
        port = self.a_session("roundtrip")
        self.hold(port, MORPH_WEIGHT)
        self.assertTrue(self.ask(port, "keypose", bone="None", frame=FRAME)["ok"], "the Return was refused")
        keyed_picture = self.digest(port)
        project = work("morph.project.json")
        self.assertTrue(self.ask(port, "save_project", path=project)["ok"], "the session cannot be saved")
        self.assertTrue(os.path.isfile(project), "the save wrote no file: %s" % project)

        reopened = self.a_session("reopened", project=project)
        self.assertEqual(list(self.morph_row(reopened).get("key_frames") or ()), [FRAME],
                         "the morph key is not in the reopened project: %r"
                         % (self.morph_row(reopened).get("key_frames"),))
        self.assertEqual(self.digest(reopened), keyed_picture,
                         "the reopened project does not answer the picture the key made before saving (%s vs %s)"
                         % (self.digest(reopened), keyed_picture))

    # ---- 五、导出：那一条形态键与形态段的透传 --------------------------------------------------

    def test_the_export_carries_the_morph_key_and_passes_the_section_through(self):
        port = self.a_session("export")
        self.hold(port, MORPH_WEIGHT)
        self.assertTrue(self.ask(port, "keypose", bone="None", frame=FRAME)["ok"], "the Return was refused")
        self.assertTrue(self.ask(port, "set_frame", frame=OTHER_FRAME)["ok"], "the session cannot stand on frame 10")
        self.hold(port, OTHER_WEIGHT)
        self.assertTrue(self.ask(port, "keypose", bone="None", frame=OTHER_FRAME)["ok"],
                        "the second Return was refused")
        rows = list(self.morph_row(port).get("key_frames") or ())
        self.assertEqual(rows, [FRAME, OTHER_FRAME],
                         "the motion holds keys on %r, and this arm wrote two (frames %d and %d)"
                         % (rows, FRAME, OTHER_FRAME))

        baked = work("baked.vmd")
        exported = self.ask(port, "export_baked_vmd", path=baked)
        self.assertTrue(exported["ok"], "the export was refused: %r" % (exported.get("text"),))
        keys = morph_keys_of(baked)
        self.assertEqual(len(keys), len(rows),
                         "the baked product carries %d morph key(s) where the motion holds %d (%r): the morph section"
                         " is passed through, not sampled" % (len(keys), len(rows), keys))
        by_frame = dict((key["frame"], key) for key in keys)
        self.assertEqual(sorted(by_frame), sorted(rows),
                         "the baked morph keys stand on %r where the motion's keys stand on %r"
                         % (sorted(by_frame), sorted(rows)))
        for frame, weight in ((FRAME, MORPH_WEIGHT), (OTHER_FRAME, OTHER_WEIGHT)):
            key = by_frame.get(frame)
            if key is None:
                raise AssertionError("the baked product has no morph key at frame %d: %r" % (frame, keys))
            self.assertEqual(key["name"], self.morph,
                             "the baked morph key at frame %d is on %r where the motion's is on %r"
                             % (frame, key["name"], self.morph))
            self.assertEqual(key["weight"], weight,
                             "the baked morph key at frame %d carries %r where the Return wrote %r"
                             % (frame, key["weight"], weight))

    # ---- 六、骨与形态一起握着：一次事务一条撤销项 ----------------------------------------------

    def test_a_bone_and_a_morph_land_in_one_transaction(self):
        port = self.a_session("both")
        nothing = self.digest(port)
        before = self.state(port)
        self.assertTrue(self.ask(port, "select_bone", index=BONE)["ok"], "the selection cannot land on the bone")
        self.assertTrue(self.ask(port, "edit_pose", component=BONE_COMPONENT, value=BONE_VALUE,
                                 phase="preview")["ok"], "the bone candidate was refused")
        self.hold(port, MORPH_WEIGHT)
        both = self.state(port)
        self.assertEqual((both.get("candidate_poses"), both.get("candidate_morphs")), (1, 1),
                         "the candidate pose holds one bone and one morph weight, the answer says %r / %r"
                         % (both.get("candidate_poses"), both.get("candidate_morphs")))
        enter = self.ask(port, "keypose", bone="None", frame=FRAME)
        self.assertTrue(enter["ok"], "the Return was refused: %r" % (enter.get("text"),))
        written = self.state(port)
        self.assertEqual(written.get("undo_depth"), before.get("undo_depth") + 1,
                         "one Return is one undo entry: depth %r -> %r"
                         % (before.get("undo_depth"), written.get("undo_depth")))
        self.assertEqual(list(self.morph_row(port).get("key_frames") or ()), [FRAME],
                         "the morph key did not land: %r" % (self.morph_row(port).get("key_frames"),))
        bone_row = self.the_bone_row(port)
        self.assertEqual(list(bone_row.get("key_frames") or ()), [FRAME],
                         "the bone key did not land: %r" % (bone_row.get("key_frames"),))
        self.assertNotEqual(self.digest(port), nothing, "the two keys changed nothing in the picture")
        undo = self.ask(port, "undo")
        self.assertTrue(undo["ok"], "the undo was refused: %r" % (undo.get("text"),))
        self.assertEqual(list(self.morph_row(port).get("key_frames") or ()), [],
                         "one undo did not take the morph key back: %r" % (self.morph_row(port).get("key_frames"),))
        self.assertEqual(list(self.the_bone_row(port).get("key_frames") or ()), [],
                         "one undo did not take the bone key back: %r" % (self.the_bone_row(port).get("key_frames"),))
        self.assertEqual(self.digest(port), nothing,
                         "after one undo the picture is not the one before the gesture")

    def the_bone_row(self, port):
        answer = self.ask(port, "row_model")
        rows = [row for row in (answer.get("data") or {}).get("rows") or ()
                if row.get("identity") == "bone:%d" % BONE]
        if len(rows) != 1:
            raise AssertionError("the row model holds %d row(s) for bone #%d" % (len(rows), BONE))
        return rows[0]

    def test_a_bone_only_candidate_is_what_it_was(self):
        port = self.a_session("bone-only")
        before = self.state(port)
        self.assertTrue(self.ask(port, "select_bone", index=BONE)["ok"], "the selection cannot land on the bone")
        self.assertTrue(self.ask(port, "edit_pose", component=BONE_COMPONENT, value=BONE_VALUE,
                                 phase="preview")["ok"], "the bone candidate was refused")
        held = self.state(port)
        self.assertEqual(held.get("candidate_morphs"), 0,
                         "a bone-only gesture reports %r morph weight(s) in the candidate"
                         % (held.get("candidate_morphs"),))
        self.assertTrue(self.ask(port, "keypose", bone="None", frame=FRAME)["ok"], "the Return was refused")
        written = self.state(port)
        self.assertEqual(written.get("undo_depth"), before.get("undo_depth") + 1,
                         "one bone-only Return is one undo entry: depth %r -> %r"
                         % (before.get("undo_depth"), written.get("undo_depth")))
        self.assertEqual(list(self.morph_row(port).get("key_frames") or ()), [],
                         "a bone-only gesture wrote a morph key: %r" % (self.morph_row(port).get("key_frames"),))

    # ---- 反证一 / 三：写回缝被绕过 -------------------------------------------------------------

    def test_a_write_that_bypasses_the_seam_is_named(self):
        port = self.a_session("bypass", env={"MMDM_EDIT_BYPASS": "direct-write"})
        #   开场那几步留下的条数由产品自己报：这一条判的是"绕过写回缝的那一下没有记录编辑"。
        opened = self.state(port).get("undo_depth")
        self.hold(port, MORPH_WEIGHT)
        enter = self.ask(port, "keypose", bone="None", frame=FRAME)
        self.assertFalse(enter["ok"], "a write that bypassed the seam answered ok=1: %r" % (enter.get("text"),))
        self.assertIn("bypassed", str(enter.get("text")),
                      "the answer does not name the bypass it took: %r" % (str(enter.get("text"))[:400],))
        self.assertEqual(list(self.morph_row(port).get("key_frames") or ()), [FRAME],
                         "the bypassed write did not land the key it wrote directly: %r"
                         % (self.morph_row(port).get("key_frames"),))
        self.assertEqual(self.state(port).get("undo_depth"), opened,
                         "a bypassed write went through the operator and recorded an edit (depth %r, it stood at"
                         " %r): %r" % (self.state(port).get("undo_depth"), opened, self.state(port).get("undo_depth")))

    def test_the_restore_that_bypasses_the_seam_is_named(self):
        port = self.a_session("restore-bypass", env={"MMDM_RESTORE_BYPASS": "direct-write"})
        self.hold(port, MORPH_WEIGHT)
        self.assertTrue(self.ask(port, "keypose", bone="None", frame=FRAME)["ok"], "the Return was refused")
        undo = self.ask(port, "undo")
        self.assertFalse(undo["ok"], "an undo that bypassed the seam answered ok=1: %r" % (undo.get("text"),))
        self.assertIn("bypassed", str(undo.get("text")),
                      "the answer does not name the bypass it took: %r" % (str(undo.get("text"))[:400],))

    # ---- 反证二：读数的比较能红 ----------------------------------------------------------------

    def test_the_two_pictures_cannot_be_swapped_for_one_another(self):
        port = self.a_session("counter-proof")
        nothing = self.digest(port)
        self.hold(port, MORPH_WEIGHT)
        held = self.digest(port)
        self.assertNotEqual(held, nothing, "the two pictures this arm compares are the same digest")
        with self.assertRaises(AssertionError):
            self.assertEqual(held, nothing, "a doctored expectation must be caught")
        with self.assertRaises(AssertionError):
            self.assertEqual(held, held + "0", "a doctored digest must be caught")

    # ---- 七、播放中回车整条拒绝（窗口那一臂） ---------------------------------------------------

    @classmethod
    def the_playback_arm(cls):
        source = r"""
import json
import mmdm

MORPH = @MORPH@
FRAME = @FRAME@


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def trying(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")), "said": " ".join(str(line) for line in (answer.get("log") or []))}


def say(tag, payload):
    print("T257 " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)


def cells():
    state = named("state")
    return dict((name, state.get(name)) for name in
                ("frame", "candidate_morphs", "gesture_morphs", "undo_depth", "undo_cursor"))


def keys():
    rows = named("row_model").get("rows") or []
    return [row.get("key_frames") for row in rows if row.get("kind") == "morph"]


for _name, _params in DOOR:
    say("SAID " + _name, trying(_name, **_params))
say("SAID set_frame", trying("set_frame", frame=FRAME))
say("SAID hold", trying("edit_morph", morph=MORPH, weight=1.0))
say("CELL held", cells())
say("KEYS held", keys())
say("SAID focus", trying("window_focus", widget="mmdm_viewport"))
say("SAID play", trying("play_pause"))
say("SAID return_while_playing", trying("window_key", key="return"))
say("CELL after_return", cells())
say("KEYS after_return", keys())
say("SAID stop", trying("play_pause"))
say("CELL stopped", cells())
"""
        values = (("@MORPH@", repr(cls.morph)), ("@FRAME@", str(FRAME)),
                  ("DOOR", repr(tuple(door(MODEL, MOTION)))))
        for token, value in values:
            source = source.replace(token, value)
        os.makedirs(TMP, exist_ok=True)
        path = os.path.join(TMP, "the-playback-arm.py")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source)
        proc = run_window(path)
        blob = text_of(proc)
        if proc.returncode != 0:
            raise AssertionError("the window's own Python exit answered rc=%s: %s" % (proc.returncode, fold(blob)))
        printed = re.compile(r"^T257 (?P<tag>.*?) (?P<json>[\[{].*[\]}])$")
        out = {}
        for raw in (blob or "").splitlines():
            found = printed.match(raw.strip())
            if found is None:
                continue
            out[found.group("tag")] = json.loads(found.group("json"))
        for tag in ("SAID new_project", "SAID import_model", "SAID open_motion", "SAID set_frame", "SAID hold",
                    "CELL held", "KEYS held", "SAID focus", "SAID play", "SAID return_while_playing",
                    "CELL after_return", "KEYS after_return", "SAID stop", "CELL stopped"):
            if tag not in out:
                raise AssertionError("the playback arm printed no %r line: %s" % (tag, fold(blob)))
        return out

    def test_the_return_is_refused_while_the_beat_runs(self):
        arm = self.playback
        for tag in ("SAID new_project", "SAID import_model", "SAID open_motion", "SAID set_frame", "SAID hold",
                    "SAID focus", "SAID play", "SAID stop"):
            self.assertTrue(arm[tag]["ok"], "the setup step %r was refused: %r" % (tag, arm[tag].get("said")))
        self.assertEqual(arm["CELL held"].get("candidate_morphs"), 1,
                         "the window session holds no morph weight: %r" % (arm["CELL held"],))
        self.assertFalse(arm["SAID return_while_playing"]["ok"],
                         "the Return answered ok=1 while the beat was running: %r"
                         % (arm["SAID return_while_playing"].get("said"),))
        for cell in ("undo_depth", "undo_cursor"):
            self.assertEqual(arm["CELL after_return"].get(cell), arm["CELL held"].get(cell),
                             "the refused Return moved the undo stack's %s (%r -> %r)"
                             % (cell, arm["CELL held"].get(cell), arm["CELL after_return"].get(cell)))
        self.assertEqual(arm["KEYS after_return"], arm["KEYS held"],
                         "the refused Return wrote a morph key: %r -> %r"
                         % (arm["KEYS held"], arm["KEYS after_return"]))


if __name__ == "__main__":
    unittest.main()
