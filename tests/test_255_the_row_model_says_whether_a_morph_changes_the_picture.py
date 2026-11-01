#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 14：行模型逐形态说清"拖了会不会改变画面"。

一份样机带 11 种形态（顶点、组、骨骼、贴图、UV1、四个附加 UV、材质、翻转、脉冲），行模型给每一行一格
"这一种形态被权重驱动之后会不会改变画面"。答案的期望值不是实现自己造的：形态的**类型**来自盘上那份 PMX
的字节（tests/fixture_bytes.py 自己解析），类型到答案的那张表来自本批的规范——顶点 / 骨骼 / 组会改变画面，
贴图 / UV / 材质 / 翻转 / 脉冲这一版不求值，于是不改变画面。

样机由本模块自己写：样机规格语言（fixtures/specs）里刻意没有"材质"这个词（写侧不为它出力），所以带材质的
这一份只能由字节写出来。写的对不对不由它自己说——同一个模块用 fixture_bytes 读回来逐条对账（形态数、
名字、类型、每个形态的偏移条数、读到文件尾），对不上就当场报错。

判五件事：
一、每一行的这一格等于"那份字节里的类型"查表的结果；这一份模型上顶点型说"会改变"、材质型说"不改变"——
   同一份模型上有两个不同的答案，"整层不支持"那一笔过期断言不可能与它同时成立。
二、材质、UV1-4、翻转、脉冲这四种的答案是同一格上的同一个值（一格布尔，不是四份措辞）。产品在读入时
   自报不求值的两种（翻转、脉冲：pmx21.flip_morph / pmx21.impulse_morph）正是这一格说"不改变"的其中两种。
三、这一格不影响编辑：那些说"不改变画面"的形态仍然有行、仍然带着盘上动作里属于它的键帧，工程存得进
   也读得回，导出的 VMD 里形态键逐条还在（名字、帧、权重与源动作相同）。
四、坏读数（反证从判据这一侧伪造）：把某一行的这一格翻过来、或整份改成 false、或丢掉一行，判据函数
   必须点名那一行。产品里没有为了让判据变红的开关。

判不了什么：
- 材质、UV、翻转、脉冲这四类的求值不在这一批（spec 点名了）：本模块判的是"读数怎么答"，不是"画面真的没动"。
  像素那一半要等那四类求值有了才有得判。
- "不改变画面"只在当前这一版为真：这一格随求值能力改口，本模块判的是它今天与字节里的类型一致。
- 形态的拖拽与落笔（候选权重、形态键写入）是形态那一批的票：本模块只判这一格不挡路——行在、键在、
  工程与导出都在，没有一条产品路径读它来拒绝什么。
"""
import json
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

import fixture_bytes as fb  # noqa: E402
from test_13_gui_shell import text_of  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from door_support import door  # noqa: E402
from control_port_support import run_code  # noqa: E402

import tmp_root  # noqa: E402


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


TMP = tmp_root.tmp_dir("t255-morph-picture")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join(TMP, "morph-facts.pmx")
MOTION = os.path.join(TMP, "morph-facts.vmd")
MODEL_NAME = "morph-facts"

INJECTIONS = ()

#   本批的规范：这一种形态被权重驱动之后会不会改变画面。键是 PMX 的类型字节（fixture_bytes 里的常数）。
CHANGES = {0: True, 1: True, 2: True, 3: False, 4: False, 5: False, 6: False, 7: False, 8: False, 9: False,
           10: False}

#   盘上那份动作给每一个形态各一条键（权重各不相同，导出那一臂才有东西对账）。
WEIGHTS = {"morph.vertex": 0.25, "morph.group": 0.5, "morph.bone": 0.75, "morph.texture": 1.0,
           "morph.uv": 0.125, "morph.uv2": 0.375, "morph.uv3": 0.625, "morph.uv4": 0.875,
           "morph.material": 0.4, "morph.flip": 0.6, "morph.impulse": 0.8}
KEY_FRAMES = (0, 10)


# ---- 样机：一份带 11 种形态的 PMX 与一条动作 -------------------------------------------------

def _text(value):
    raw = value.encode("utf-8")
    return struct.pack("<i", len(raw)) + raw


def _group_offset(morph_index, weight):
    return struct.pack("<B", morph_index) + struct.pack("<f", weight)


def _vertex_offset(vertex, offset):
    return struct.pack("<B", vertex) + struct.pack("<3f", *offset)


def _bone_offset(bone, translation):
    return struct.pack("<B", bone) + struct.pack("<3f", *translation) + struct.pack("<4f", 0.0, 0.0, 0.0, 1.0)


def _uv_offset(vertex, offset):
    return struct.pack("<B", vertex) + struct.pack("<4f", *offset)


def _material_offset(material):
    return (struct.pack("<B", material) + struct.pack("<B", 0) +
            struct.pack("<4f", 1.0, 0.0, 0.0, 1.0) + struct.pack("<3f", 0.0, 0.0, 0.0) +
            struct.pack("<f", 0.0) + struct.pack("<3f", 0.0, 0.0, 0.0) +
            struct.pack("<4f", 0.0, 0.0, 0.0, 0.0) + struct.pack("<f", 0.0) +
            struct.pack("<4f", 0.0, 0.0, 0.0, 0.0) + struct.pack("<4f", 0.0, 0.0, 0.0, 0.0) +
            struct.pack("<4f", 0.0, 0.0, 0.0, 0.0))


def _impulse_offset(body):
    return (struct.pack("<B", body) + struct.pack("<B", 0) + struct.pack("<3f", 0.0, 0.0, 0.0) +
            struct.pack("<3f", 0.0, 0.0, 0.0))


#   一种形态：名字、类别、类型字节，以及它自己的偏移（本文件写出来的就是这些字节）。
MORPHS = (
    ("morph.vertex", 2, 1, [_vertex_offset(0, (0.0, 0.5, 0.0))]),
    ("morph.group", 2, 0, [_group_offset(0, 0.5)]),
    ("morph.bone", 1, 2, [_bone_offset(0, (0.0, 0.2, 0.0))]),
    ("morph.texture", 4, 3, []),
    ("morph.uv", 3, 4, [_uv_offset(1, (0.0, 0.0, 0.1, 0.0))]),
    ("morph.uv2", 3, 5, [_uv_offset(1, (0.0, 0.0, 0.1, 0.0))]),
    ("morph.uv3", 3, 6, [_uv_offset(1, (0.0, 0.0, 0.1, 0.0))]),
    ("morph.uv4", 3, 7, [_uv_offset(1, (0.0, 0.0, 0.1, 0.0))]),
    ("morph.material", 4, 8, [_material_offset(0)]),
    ("morph.flip", 4, 9, [_group_offset(0, 1.0)]),
    ("morph.impulse", 0, 10, [_impulse_offset(0)]),
)


def model_bytes():
    out = bytearray(b"PMX ")
    out += struct.pack("<f", 2.0) + bytes([8, 1, 0]) + bytes([1, 1, 1, 1, 1, 1])
    for value in (MODEL_NAME, "", "", ""):
        out += _text(value)
    out += struct.pack("<i", 4)
    for index in range(4):
        out += struct.pack("<3f", float(index), 0.0, 0.0) + struct.pack("<3f", 0.0, 0.0, 1.0)
        out += struct.pack("<2f", 0.0, 0.0) + struct.pack("<B", 0) + struct.pack("<B", 0) + struct.pack("<f", 1.0)
    out += struct.pack("<i", 6) + struct.pack("<6B", 0, 1, 2, 0, 2, 3)
    out += struct.pack("<i", 0)
    out += struct.pack("<i", 1)
    out += _text("material.bare") + _text("")
    out += struct.pack("<4f", 1.0, 1.0, 1.0, 1.0) + struct.pack("<3f", 0.1, 0.1, 0.1) + struct.pack("<f", 5.0)
    out += struct.pack("<3f", 0.5, 0.5, 0.5) + struct.pack("<B", 1)
    out += struct.pack("<4f", 0.0, 0.0, 0.0, 1.0) + struct.pack("<f", 1.0)
    out += struct.pack("<b", -1) + struct.pack("<b", -1) + struct.pack("<B", 0) + struct.pack("<B", 1)
    out += struct.pack("<b", -1) + _text("") + struct.pack("<i", 6)
    out += struct.pack("<i", 1)
    out += _text("bone.only") + _text("")
    out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<B", 0xFF) + struct.pack("<i", 0)
    out += struct.pack("<H", 0x000E) + struct.pack("<3f", 0.0, 1.0, 0.0)
    out += struct.pack("<i", len(MORPHS))
    for name, category, morph_type, offsets in MORPHS:
        out += _text(name) + _text("") + struct.pack("<B", category) + struct.pack("<B", morph_type)
        out += struct.pack("<i", len(offsets))
        for offset in offsets:
            out += offset
    out += struct.pack("<i", 1)
    out += _text("frame.all") + _text("") + struct.pack("<B", 0) + struct.pack("<i", 2)
    out += struct.pack("<B", 0) + struct.pack("<B", 0) + struct.pack("<B", 1) + struct.pack("<B", 0)
    out += struct.pack("<i", 1)
    out += _text("rigid-body.ball") + _text("") + struct.pack("<B", 0)
    out += struct.pack("<B", 0) + struct.pack("<H", 0) + struct.pack("<B", 0)
    out += struct.pack("<3f", 0.5, 0.5, 0.5)
    out += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<3f", 0.0, 0.0, 0.0)
    out += struct.pack("<f", 1.0) + struct.pack("<f", 0.5) + struct.pack("<f", 0.5)
    out += struct.pack("<f", 0.0) + struct.pack("<f", 0.5) + struct.pack("<B", 1)
    out += struct.pack("<i", 0)
    return bytes(out)


def vmd_name(text):
    return text.encode("cp932")[:15].ljust(15, b"\x00")


def write_vmd(path, model_name, bone_keys=(), morph_keys=(), ik_keys=(), ik_visible=1):
    out = bytearray()
    out += b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    out += model_name.encode("cp932")[:20].ljust(20, b"\x00")
    out += struct.pack("<I", len(bone_keys))
    for name, frame, position, quat in bone_keys:
        out += vmd_name(name)
        out += struct.pack("<I", frame)
        out += struct.pack("<3f", *position)
        out += struct.pack("<4f", *quat)
        out += bytes(64)
    out += struct.pack("<I", len(morph_keys))
    for name, frame, weight in morph_keys:
        out += vmd_name(name)
        out += struct.pack("<I", frame)
        out += struct.pack("<f", weight)
    for _ in range(3):
        out += struct.pack("<I", 0)
    out += struct.pack("<I", len(ik_keys))
    for frame, states in ik_keys:
        out += struct.pack("<IBi", frame, ik_visible, len(states))
        for name, enabled in states:
            out += vmd_name(name).ljust(20, b"\x00")
            out += struct.pack("<B", 1 if enabled else 0)
    with open(path, "wb") as handle:
        handle.write(bytes(out))
    return path


def write_model():
    os.makedirs(TMP, exist_ok=True)
    with open(MODEL, "wb") as handle:
        handle.write(model_bytes())
    return MODEL


def write_motion():
    os.makedirs(TMP, exist_ok=True)
    keys = [(name, frame, WEIGHTS[name]) for name in WEIGHTS for frame in KEY_FRAMES]
    return write_vmd(MOTION, MODEL_NAME, bone_keys=[("bone.only", 0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))],
                     morph_keys=keys)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def environment(**extra):
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    env.update(extra)
    return env


def run_cli(*argv, **extra):
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("the command line program %s is missing; add it with: mise run build" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=environment(**extra))


def read_report():
    """产品自己读到的那份模型（inspect 算子，不读窗口）：形态的类型与它自报不求值的两条。"""
    proc = run_cli("inspect", "--model", MODEL, "--format", "json")
    if proc.returncode != 0:
        raise AssertionError("the model this module wrote cannot be read back: %s" % text_of(proc)[:1200])
    return json.loads(proc.stdout)


# ---- 判据函数：坏读数喂进来必须点名 ---------------------------------------------------------

def type_of(morphs, name):
    for morph in morphs:
        if morph["name"] == name:
            return morph["type"]
    raise AssertionError("the bytes on disk hold no morph named %r (they hold %r)"
                         % (name, [morph["name"] for morph in morphs]))


def picture_problems(rows, morphs, where):
    """逐形态：这一行说的"会不会改变画面"与它那份字节里的类型查表的结果。"""
    problems = []
    seen = 0
    for row in rows:
        if row.get("kind") != "morph":
            continue
        seen += 1
        name = row.get("name")
        try:
            wanted = CHANGES[type_of(morphs, name)]
        except AssertionError as exc:
            problems.append("%s: %s" % (where, exc))
            continue
        got = row.get("changes_the_picture")
        if got is not wanted:
            problems.append("%s: the morph %r is type %d and the row says changes_the_picture=%r where the"
                            " expectation is %r" % (where, name, type_of(morphs, name), got, wanted))
    if seen != len(morphs):
        problems.append("%s: the row model holds %d morph row(s) and the bytes hold %d morph(s)"
                        % (where, seen, len(morphs)))
    return problems


def one_answer_problems(rows, types, expected, where):
    """这一档类型上的答案是同一格上的同一个值（不是每种类型各一份措辞）。"""
    problems = []
    for row in rows:
        if row.get("kind") != "morph":
            continue
        name = row.get("name")
        morph_type = None
        for candidate, declared in types.items():
            if declared == name:
                morph_type = candidate
        if morph_type is None or morph_type not in expected:
            continue
        if row.get("changes_the_picture") is not expected[morph_type]:
            problems.append("%s: the morph %r (type %d) says changes_the_picture=%r where every kind in this"
                            " group answers %r" % (where, name, morph_type, row.get("changes_the_picture"),
                                                   expected[morph_type]))
    return problems


def judge(rows, morphs, where="the control reading"):
    return picture_problems(rows, morphs, where)


# ---- 现场 ----------------------------------------------------------------------------------

class TheRowModelSaysWhetherThePictureChangesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.model = write_model()
        cls.motion = write_motion()
        cls.bytes_parsed = fb.pmx(read_bytes(cls.model))
        cls.morphs = cls.bytes_parsed["morphs"]
        #   现场自证：这份字节里真的有那 11 种形态，每一种的类型就是本模块写下去的那一个字节。
        declared = dict((name, morph_type) for name, _category, morph_type, _offsets in MORPHS)
        cls.types = {}
        for morph in cls.morphs:
            if morph["name"] not in declared:
                raise AssertionError("the bytes hold a morph this module did not declare: %r" % (morph["name"],))
            if morph["type"] != declared[morph["name"]]:
                raise AssertionError("the bytes say the morph %r is type %d and this module wrote %d"
                                     % (morph["name"], morph["type"], declared[morph["name"]]))
            cls.types[morph["type"]] = morph["name"]
        if set(CHANGES) - set(cls.types):
            raise AssertionError("the model this module wrote does not carry every morph type the criterion"
                                 " judges: it lacks %r" % (sorted(set(CHANGES) - set(cls.types)),))
        if cls.bytes_parsed["counts"]["morphs"] != len(MORPHS):
            raise AssertionError("the bytes hold %d morph(s) where this module wrote %d"
                                 % (cls.bytes_parsed["counts"]["morphs"], len(MORPHS)))
        cls.report = read_report()
        cls.port = PortOnAHostWithNoWindow("t255-morph-picture")
        cls.port.__enter__()
        cls.opened = [cls.ask(operator, **params) for operator, params in door(cls.model, cls.motion)]
        cls.first = cls.row_model()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    @classmethod
    def ask(cls, operator, **params):
        return run_operator(cls.port, operator, params)

    @classmethod
    def row_model(cls):
        answer = cls.ask("row_model")
        if not answer.get("ok"):
            raise AssertionError("the row model reading was refused: %r" % (answer.get("text"),))
        return answer["data"]

    # ---- 一、逐形态 -------------------------------------------------------------------------

    def test_every_morph_row_says_whether_a_weight_changes_the_picture(self):
        self.assertEqual([answer.get("ok") for answer in self.opened], [True] * len(self.opened),
                         "the model and the motion this module wrote cannot be opened: %r"
                         % ([answer.get("text") for answer in self.opened],))
        rows = self.first.get("rows") or []
        self.assertEqual(judge(rows, self.morphs), [], "\n".join(judge(rows, self.morphs)))
        answered = dict((row["name"], row.get("changes_the_picture")) for row in rows if row.get("kind") == "morph")
        self.assertEqual(sorted(name for name, cell in answered.items() if cell is True),
                         sorted(["morph.bone", "morph.group", "morph.vertex"]),
                         "the morphs whose weight changes the picture are %r" % (answered,))

    def test_the_four_kinds_that_do_not_change_the_picture_answer_the_same_way(self):
        rows = self.first.get("rows") or []
        quiet = (3, 4, 5, 6, 7, 8, 9, 10)
        problems = one_answer_problems(rows, self.types, dict((one, False) for one in quiet),
                                       "the kinds that do not change the picture")
        self.assertEqual(problems, [], "\n".join(problems))
        codes = [warning.get("code") for warning in self.report.get("warnings") or ()]
        self.assertIn("pmx21.flip_morph", codes,
                      "the product does not say it leaves flip morphs unevaluated although the model carries one:"
                      " %r" % (codes,))
        self.assertIn("pmx21.impulse_morph", codes,
                      "the product does not say it leaves impulse morphs unevaluated although the model carries"
                      " one: %r" % (codes,))
        answered = dict((row["name"], row.get("changes_the_picture")) for row in rows if row.get("kind") == "morph")
        for name in (self.types[9], self.types[10]):
            self.assertIs(answered.get(name), False,
                          "the product says it does not evaluate %r and the row's own cell says %r"
                          % (name, answered.get(name)))

    def test_one_model_answers_differently_for_a_vertex_and_a_material_morph(self):
        rows = self.first.get("rows") or []
        answered = dict((row["name"], row.get("changes_the_picture")) for row in rows if row.get("kind") == "morph")
        self.assertIs(answered.get(self.types[1]), True,
                      "the vertex morph reads %r while a weight on it really deforms the vertices"
                      % (answered.get(self.types[1]),))
        self.assertIs(answered.get(self.types[8]), False,
                      "the material morph reads %r" % (answered.get(self.types[8]),))
        self.assertNotEqual(answered.get(self.types[1]), answered.get(self.types[8]),
                            "one model answers the same thing for a vertex morph and a material morph: that is"
                            " the expired 'this layer has no morph evaluation support' claim, not a per morph"
                            " reading")

    # ---- 二、这一格不影响编辑 ---------------------------------------------------------------

    def test_the_cell_does_not_gate_the_rows_the_keys_the_project_or_the_export(self):
        rows = self.first.get("rows") or []
        keys = fb.vmd(read_bytes(self.motion))["morph_keys"]
        wanted = {}
        for key in keys:
            wanted.setdefault(key["name"], set()).add(key["frame"])
        problems = []
        for row in rows:
            if row.get("kind") != "morph":
                continue
            name = row.get("name")
            if sorted(row.get("key_frames") or ()) != sorted(wanted.get(name) or ()):
                problems.append("the morph row %r carries the key frames %r and the motion on disk keys it on %r"
                                % (name, row.get("key_frames"), sorted(wanted.get(name) or ())))
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue([row for row in rows if row.get("kind") == "morph"],
                        "the row model holds no morph row at all")

        saved = os.path.join(TMP, "morph-facts.project.json")
        if os.path.isfile(saved):
            os.remove(saved)
        written = self.ask("save_project", path=saved)
        self.assertTrue(written.get("ok"), "the session cannot be saved: %r" % (written.get("text"),))
        self.assertTrue(os.path.isfile(saved), "the save wrote no project file")
        again = self.ask("open_project", path=saved)
        self.assertTrue(again.get("ok"), "the project it just wrote cannot be opened again: %r"
                        % (again.get("text"),))
        reread = dict((row["name"], sorted(row.get("key_frames") or ()))
                      for row in self.row_model().get("rows") or () if row.get("kind") == "morph")
        self.assertEqual(reread, dict((row["name"], sorted(row.get("key_frames") or ()))
                                      for row in rows if row.get("kind") == "morph"),
                         "the morph keys the project holds are not the ones the session read from the motion")

        exported = os.path.join(TMP, "morph-facts-baked.vmd")
        if os.path.isfile(exported):
            os.remove(exported)
        answer = self.ask("export_baked_vmd", path=exported)
        self.assertTrue(answer.get("ok"), "the export was refused: %r" % (answer.get("text"),))
        self.assertTrue(os.path.isfile(exported), "the export wrote no file")
        baked = fb.vmd(read_bytes(exported))["morph_keys"]
        got = {}
        for key in baked:
            got.setdefault(key["name"], {})[key["frame"]] = key["weight"]
        for name, weight in WEIGHTS.items():
            for frame in KEY_FRAMES:
                if got.get(name, {}).get(frame) is None:
                    problems.append("the exported motion holds no morph key for %r on frame %d (%r)"
                                    % (name, frame, sorted(got)))
                elif abs(got[name][frame] - weight) > 1.0e-5:
                    problems.append("the exported morph key %r on frame %d carries the weight %r and the motion"
                                    " on disk says %r" % (name, frame, got[name][frame], weight))
        self.assertEqual(problems, [], "\n".join(problems))

    # ---- 三、反证 ---------------------------------------------------------------------------

    def test_the_judgements_turn_red_on_bad_readings(self):
        rows = self.first.get("rows") or []
        self.assertEqual(judge(rows, self.morphs), [], "the control reading is judged red")
        doctored = json.loads(json.dumps(rows))
        for row in doctored:
            if row.get("name") == self.types[1]:
                row["changes_the_picture"] = False
        self.assertTrue(judge(doctored, self.morphs),
                        "a vertex morph answering 'does not change the picture' was accepted")
        everything_false = json.loads(json.dumps(rows))
        for row in everything_false:
            if row.get("kind") == "morph":
                row["changes_the_picture"] = False
        self.assertTrue(judge(everything_false, self.morphs),
                        "the expired global false was accepted as a per morph reading")
        missing = [row for row in rows if row.get("kind") != "morph"]
        missing.extend(row for row in rows if row.get("kind") == "morph" and row.get("name") != self.types[0])
        self.assertTrue(judge(missing, self.morphs), "a reading that dropped a morph row was accepted")
        loud = json.loads(json.dumps(rows))
        for row in loud:
            if row.get("name") == self.types[4]:
                row["changes_the_picture"] = True
        self.assertTrue(one_answer_problems(loud, self.types, dict((one, False) for one in (3, 4)),
                                            "the kinds that do not change the picture"),
                        "a uv morph answering 'changes the picture' was accepted")


if __name__ == "__main__":
    unittest.main(verbosity=2)
