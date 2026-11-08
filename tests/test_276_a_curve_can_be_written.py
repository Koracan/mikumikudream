#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 第八条判"播放中整条拒绝"，而"驻留节拍在不在跑"是窗口那一侧的读数（时间视图自己那一格，
#   回车那一下才交给会话），所以本模块起一个窗口进程；它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 与 WINDOW_HOST_REASONS 里各有一笔。
"""票 07：一条键的插值曲线能写进去（一条通道一条曲线，一次事务，可撤销，进工程、进导出）。

判据只判产品面：控制口上 set_key_curve 的退出码与答案、会话自报的读数（state 的 undo_depth /
undo_cursor、evidence 的 product_bytes / product_sha256、export_baked_vmd 的 materialised 行）、
dump_bones 那份产物里的世界矩阵，以及盘上工程文件的字节。期望值来自资产（content-rich.vmd 自己那
13373 字节）与 VMD 格式的 64 字节插值块布局，不来自被测实现。

一、写下一条曲线之后中间帧的采样值变了（会话自己的求值器：dump_bones 在同一帧上前后两次读出不同的世界
   位置），而键自己那一帧的值不动（正控：改的是插值，不是键上的数）；答案点名通道名与那四条数。
二、这条键的 VMD 原块消失，导出那 64 字节等于曲线的规范编码：导出字节的 sha256 等于"源文件按规范序
   写出去、只把那一个记录的 64 字节换成规范编码"的 sha256，字节数不变。写回不承诺与源文件逐字节相同，
   承诺的是"同一份内容写出同一份字节"与"写出的文件读回来是同一份内容"。
三、同一份文件里没碰过的键逐字节不变：上一条的"只换那 64 字节"，加上盘上工程里那 106 份原块一份不少。
四、撤销回到写之前，原块按记录原样回来（原块是非规范的，重算一定得到别的字节：回来的是原来那一份）。
五、"写下与原曲线逐格相同的四条数"整条拒绝并点名：不写、不涨撤销、一个字节不动；正控是同一处换四条
   数就被接受。
六、存盘再开：曲线四格与"改过没有"都在，往返逐字节相同（没碰过的工程也逐字节相同）。
七、播放中整条拒绝（驻留节拍在跑时这一笔连撤销栈都不动），停下来的同一条立刻被接受。
八、反证：判据自己能被改坏的读数判红（产品级的同一条反证是把"清原块"那一句去掉再跑第二条，原始输出
   贴在票的 Comments 里）。

判不了什么：
- 相机键的六条曲线、形态键（本来没有插值）、可拖的曲线控件都不在这一批，本模块一条都不碰。
- "改过没有"对"从来没有原块的键"没有第二个来源：读进来时块就等于规范编码的键一开始就不带原块，于是它
  和"改过"的键在读法上一样（都是"没有原块"）。第一条那条臂就是这种键：它写下去之前与之后都不带原块，
  本模块只能判"采样值变了"与"导出的块变了"，判不了"改过没有"这个问题的答案。
- 时长：本模块不取钟、不判快慢。
"""
import json
import os
import re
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
import tmp_root  # noqa: E402
from door_support import door, door_script  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code, wait_for_the_export  # noqa: E402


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


TMP = tmp_root.tmp_dir("t276-a-curve-can-be-written")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
MOTION = os.path.join(FIXTURES, "content-rich.vmd")
# 这份资产自己的最大键帧是 620，13373 字节；它不是被测实现报出来的数。
MOTION_BYTES = 13373

BONE = "センター"
#   这个键是 0..480 这一段的右端（VMD 的插值曲线属于区间的右端键），又带一份非规范原块：
#   它同时是"采样值变了"与"原块消失"这两条的唯一那个现场。
RAW_KEY = 480
SPAN_MIDDLE = 240
#   这条轨道上第一个键（0）的原块就是规范编码：它从来没有原块，是"改过没有"读不出差别的那一类。
NEVER_KEY = 0
NEIGHBOUR_KEYS = (482, 484)
CHANNEL = "translation_y"
WRITTEN = (20, 90, 107, 110)
#   四条数换了同一处（第二条正控用）：它与原曲线逐格不同，但是一条合法的曲线。
OTHER = (90, 20, 110, 107)

CHANNELS = ("translation_x", "translation_y", "translation_z", "rotation")
KEY_STRIDE = 111
BLOCK_AT = 47
BLOCK_BYTES = 64
MARK = "T276 "

INJECTIONS = ()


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


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


# ---- VMD 的 64 字节插值块（格式事实，不是被测实现）：4 通道 × 每通道 16 字节的滑窗，
# ---- 通道顺序 = 平移 x / 平移 y / 平移 z / 旋转，每个通道读 [0],[4],[8],[12] 就是 x1,y1,x2,y2。
def decode_curves(source, block_at):
    block = source[block_at:block_at + BLOCK_BYTES]
    if len(block) != BLOCK_BYTES:
        raise AssertionError("the record at byte %d is shorter than its 64 byte interpolation block" % block_at)
    return [tuple(block[16 * channel + 4 * slot] for slot in range(4)) for channel in range(4)]


def canonical_block(curves):
    xx1, yx1, zx1, rx1 = [curves[0][0], curves[1][0], curves[2][0], curves[3][0]]
    xy1, yy1, zy1, ry1 = [curves[0][1], curves[1][1], curves[2][1], curves[3][1]]
    xx2, yx2, zx2, rx2 = [curves[0][2], curves[1][2], curves[2][2], curves[3][2]]
    xy2, yy2, zy2, ry2 = [curves[0][3], curves[1][3], curves[2][3], curves[3][3]]
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def the_bone_records(source):
    """源文件里每一条骨键：名字、帧、它在文件里的序号，以及它那 64 字节插值块的位置。"""
    if source[:25] != b"Vocaloid Motion Data 0002":
        raise AssertionError("the fixture is not VMD 0002: %r" % source[:30])
    at = 50
    count = struct.unpack_from("<I", source, at)[0]
    at += 4
    out = []
    for index in range(count):
        record = at + index * KEY_STRIDE
        name = source[record:record + 15].split(b"\x00")[0].decode("cp932")
        frame = struct.unpack_from("<I", source, record + 15)[0]
        out.append({"name": name, "frame": frame, "record": index, "block_at": record + BLOCK_AT})
    return out


def the_record(source, bone, frame):
    for one in the_bone_records(source):
        if one["name"] == bone and one["frame"] == frame:
            return one
    raise AssertionError("the fixture %s has no bone key for %r at frame %d" % (MOTION, bone, frame))


def the_canonical_bone_order(source):
    """源文件按规范序写出去的那一份：轨按首次出现的次序，轨内帧升序、同帧按文件里的记录序号，别的字节不动。"""
    records = the_bone_records(source)
    spans = [source[one["block_at"] - BLOCK_AT:one["block_at"] - BLOCK_AT + KEY_STRIDE] for one in records]
    track_order = []
    for one in records:
        if one["name"] not in track_order:
            track_order.append(one["name"])
    order = []
    for name in track_order:
        mine = [index for index, one in enumerate(records) if one["name"] == name]
        mine.sort(key=lambda index: (records[index]["frame"], records[index]["record"]))
        order.extend(mine)
    out = bytearray(source)
    for placed, old in enumerate(order):
        at = 54 + placed * KEY_STRIDE
        out[at:at + KEY_STRIDE] = spans[old]
    return bytes(out), {old: placed for placed, old in enumerate(order)}


def the_export_if_only_that_block_changed(source, record, channel, curve):
    """把源文件里那一条记录的 64 字节换成这条曲线的规范编码，别的字节一个都不动。"""
    curves = [list(one) for one in decode_curves(source, record["block_at"])]
    curves[CHANNELS.index(channel)] = list(curve)
    expected = bytearray(source)
    expected[record["block_at"]:record["block_at"] + BLOCK_BYTES] = canonical_block(curves)
    return bytes(expected)


def sha256_of(data):
    return hashing.sha256_bytes(data)


MATERIALISED_BYTES = re.compile(r"materialised (\d+) bytes sha256=([0-9a-f]{64})")
EDIT_DATA_DIGEST = re.compile(r"scope=edit_data value=([0-9a-f]{64})")


class AWindowlessSession(object):
    """一台不链 Qt 的宿主上的一次会话；每条判据自己开一条，读它自己的那几格。"""

    def __init__(self, label):
        self.port = PortOnAHostWithNoWindow("t276-" + label)
        self.port.__enter__()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.port.close()
        return False

    def ask(self, operator, **params):
        return run_operator(self.port, operator, params)

    def ran(self, operator, what, **params):
        answer = self.ask(operator, **params)
        if not answer.get("ok") or answer.get("exit_code") != 0:
            raise AssertionError("%s was refused (exit_code=%r): %s"
                                 % (what, answer.get("exit_code"), fold(answer.get("text"))))
        return answer

    def said(self, operator, **params):
        answer = self.ask(operator, **params)
        return bool(answer.get("ok")), fold(answer.get("text") or answer.get("refusal"), 4000)

    def state(self):
        return self.ran("state", "the state reading").get("data") or {}

    def write_curve(self, bone, frame, channel, curve, what):
        return self.ran("set_key_curve", what, bone=bone, frame=frame, channel=channel,
                        curve="%d,%d,%d,%d" % tuple(curve))

    def evidence(self):
        return self.ran("evidence", "the product evidence").get("data") or {}

    def edit_data_digest(self, what):
        """这次会话的编辑数据自己的内容摘要（读数点名才算）。"""
        answer = self.ran("digest", what, scope="edit_data", frame="None", start_frame="None", preview="None")
        found = EDIT_DATA_DIGEST.search(answer.get("text") or "")
        if found is None:
            raise AssertionError("the digest reading named no value: %s" % fold(answer.get("text")))
        return found.group(1)

    def exported(self, name):
        """这一份会话的动作此刻导出成哪几个字节：产品自己报的字节数与 sha256（导出那一行里的 materialised）。"""
        path = work(name + ".baked.vmd")
        answer = self.ran("export_baked_vmd", "exporting the session motion", path=path)
        wait_for_the_export(self.port)
        text = answer.get("text") or ""
        size = MATERIALISED_BYTES.search(text)
        if size is None:
            raise AssertionError("the export's own answer does not say which bytes it materialised: %s" % fold(text))
        return int(size.group(1)), size.group(2)

    def world(self, bone, frame, name):
        self.ran("set_frame", "standing on frame %d" % frame, frame=frame)
        path = work(name + "-frame%d.json" % frame)
        self.ran("dump_bones", "the bone exit at frame %d" % frame, output=path)
        for line in read_bytes(path).decode("utf-8").splitlines():
            row = json.loads(line)
            if row.get("bone") == bone:
                matrix = row.get("m") or []
                if len(matrix) != 16:
                    raise AssertionError("the bone exit's row for %r carries %d numbers, not 16"
                                         % (bone, len(matrix)))
                return (matrix[3], matrix[7], matrix[11])
        raise AssertionError("the bone exit at frame %d holds no row for %r" % (frame, bone))

    def save(self, name):
        path = work(name + ".project.json")
        self.ran("save_project", "saving the session to %s" % path, path=path)
        if not os.path.isfile(path):
            raise AssertionError("save_project said ok and wrote no file at %r" % path)
        return path


def open_the_fixtures(session):
    for operator, params in door(MODEL, MOTION):
        session.ran(operator, "opening the session through %s" % operator, **params)


def the_key_at(project, bone, frame):
    """盘上工程里某一条骨键（没有就是 None）。"""
    tracks = read_json(project)["scene"]["models"][0]["motion"].get("bone_tracks") or []
    for track in tracks:
        if track.get("name") != bone:
            continue
        for key in track.get("keys") or []:
            if key.get("frame") == frame:
                return key
        return None
    return None


def the_raw_block_of(key):
    hex_text = key.get("raw_interpolation")
    return None if hex_text is None else bytes.fromhex(hex_text)


def the_raw_blocks_in(project):
    """盘上工程里还带着 VMD 原块的那些键：{(骨, 帧): 原块字节}。"""
    out = {}
    tracks = read_json(project)["scene"]["models"][0]["motion"].get("bone_tracks") or []
    for track in tracks:
        for key in track.get("keys") or []:
            block = the_raw_block_of(key)
            if block is not None:
                out[(track.get("name"), key.get("frame"))] = block
    return out


def the_four(key, channel):
    return tuple(int(value) for value in key[{"translation_x": "ix", "translation_y": "iy",
                                              "translation_z": "iz", "rotation": "irotation"}[channel]])


class TheSampleMovesTest(unittest.TestCase):
    """第一条：写下一条曲线，中间帧的采样值变了；键自己那一帧不动；答案点名通道与四条数。"""

    @classmethod
    def setUpClass(cls):
        cls.source = read_bytes(MOTION)
        cls.record = the_record(cls.source, BONE, RAW_KEY)
        cls.curves = decode_curves(cls.source, cls.record["block_at"])
        if tuple(cls.curves[CHANNELS.index(CHANNEL)]) == WRITTEN:
            raise AssertionError("this arm writes the curve the asset already carries: it would judge nothing")
        with AWindowlessSession("sample") as session:
            open_the_fixtures(session)
            cls.middle_before = session.world(BONE, SPAN_MIDDLE, "before")
            cls.key_before = session.world(BONE, RAW_KEY, "before")
            cls.undo_before = session.state()
            cls.digest_before = session.edit_data_digest("the edit data before the curve write")
            cls.answer = session.write_curve(BONE, RAW_KEY, CHANNEL, WRITTEN,
                                             "the %s curve of %r at frame %d" % (CHANNEL, BONE, RAW_KEY))
            cls.answer_text = fold(cls.answer.get("text"))
            cls.undo_after = session.state()
            cls.digest_after = session.edit_data_digest("the edit data after the curve write")
            cls.middle_after = session.world(BONE, SPAN_MIDDLE, "after")
            cls.key_after = session.world(BONE, RAW_KEY, "after")
            cls.project = session.save("sample")

    def test_the_middle_frame_sample_moved_and_the_key_itself_did_not(self):
        before, after = self.middle_before, self.middle_after
        if before == after:
            raise AssertionError("写下 %s = %r 之后帧 %d 上 %r 的世界位置一模一样（%r）：曲线没有进求值"
                                 % (CHANNEL, WRITTEN, SPAN_MIDDLE, BONE, list(before)))
        self.assertEqual(self.key_before, self.key_after,
                         "键自己那一帧（%d）的世界位置被这一次写入挪了（%r -> %r）：改的应当是插值，不是键上的数"
                         % (RAW_KEY, list(self.key_before), list(self.key_after)))

    def test_the_answer_names_the_channel_and_the_four_numbers(self):
        self.assertIn(CHANNEL, self.answer_text, "答案没有点名通道：%s" % self.answer_text)
        for value in WRITTEN:
            self.assertIn(str(value), self.answer_text,
                          "答案没有点名写下的那四条数（缺 %d）：%s" % (value, self.answer_text))

    def test_the_curve_is_edit_data_in_the_sessions_own_digest(self):
        self.assertNotEqual(self.digest_after, self.digest_before,
                            "写下一条曲线之后这份会话的编辑数据摘要没变（%s）：曲线没有进编辑数据"
                            % self.digest_before)

    def test_one_gesture_is_one_undo_entry(self):
        self.assertEqual(self.undo_after.get("undo_depth"), self.undo_before.get("undo_depth", 0) + 1,
                         "一次写入不是恰好一条撤销项（%r -> %r）"
                         % (self.undo_before.get("undo_depth"), self.undo_after.get("undo_depth")))
        self.assertEqual(self.undo_after.get("undo_cursor"), self.undo_before.get("undo_cursor", 0) + 1,
                         "撤销游标没有跟着走一格（%r -> %r）"
                         % (self.undo_before.get("undo_cursor"), self.undo_after.get("undo_cursor")))

    def test_the_project_holds_the_four_numbers_and_no_raw_block_there(self):
        key = the_key_at(self.project, BONE, RAW_KEY)
        self.assertIsNotNone(key, "盘上工程里没有 %r 在帧 %d 上的键" % (BONE, RAW_KEY))
        self.assertEqual(the_four(key, CHANNEL), WRITTEN,
                         "盘上工程里这条键的 %s 是 %r，写的是 %r" % (CHANNEL, the_four(key, CHANNEL), WRITTEN))
        self.assertIsNone(the_raw_block_of(key),
                          "这条键带过原块，写完却还带着：%r" % (key.get("raw_interpolation"),))


class TheKeyThatNeverHadABlockTest(unittest.TestCase):
    """"改过没有"只有"原块还在不在"一个来源：从来没有原块的键，写完与写前一模一样地读作"没有原块"。"""

    @classmethod
    def setUpClass(cls):
        cls.source = read_bytes(MOTION)
        cls.record = the_record(cls.source, BONE, NEVER_KEY)
        cls.curves = decode_curves(cls.source, cls.record["block_at"])
        if cls.source[cls.record["block_at"]:cls.record["block_at"] + BLOCK_BYTES] != canonical_block(cls.curves):
            raise AssertionError("the premise of this arm is a key whose read block already IS the canonical"
                                 " encoding: frame %d of %r carries a raw block" % (NEVER_KEY, BONE))
        with AWindowlessSession("never-had-a-block") as session:
            open_the_fixtures(session)
            cls.before = session.save("never-before")
            cls.answer = session.write_curve(BONE, NEVER_KEY, CHANNEL, WRITTEN,
                                             "the %s curve of %r at frame %d" % (CHANNEL, BONE, NEVER_KEY))
            cls.answer_text = fold(cls.answer.get("text"))
            cls.after = session.save("never-after")

    def test_the_write_lands_and_the_project_records_no_raw_block_either_way(self):
        before = the_key_at(self.before, BONE, NEVER_KEY)
        after = the_key_at(self.after, BONE, NEVER_KEY)
        self.assertIsNone(the_raw_block_of(before), "这一臂的前提是写之前就没有原块：%r" % (before,))
        self.assertEqual(the_four(after, CHANNEL), WRITTEN,
                         "盘上工程里这条键的 %s 是 %r，写的是 %r" % (CHANNEL, the_four(after, CHANNEL), WRITTEN))
        self.assertIsNone(the_raw_block_of(after),
                          "这条键从来没有原块，写完却带上了：%r" % (after.get("raw_interpolation"),))

    def test_the_answer_says_the_block_was_absent_before_and_after(self):
        self.assertIn("raw_block=0->0", self.answer_text,
                      "答案没有说这条键在写之前也不带原块（于是'改过没有'在它身上读不出差别）：%s" % self.answer_text)


class TheRawBlockGoesAwayTest(unittest.TestCase):
    """第二、三条：改过的键把原块清掉（导出的那 64 字节 = 曲线的规范编码），别的键逐字节不变。"""

    @classmethod
    def setUpClass(cls):
        cls.source = read_bytes(MOTION)
        cls.record = the_record(cls.source, BONE, RAW_KEY)
        block = cls.source[cls.record["block_at"]:cls.record["block_at"] + BLOCK_BYTES]
        cls.curves_before = decode_curves(cls.source, cls.record["block_at"])
        if block == canonical_block(cls.curves_before):
            raise AssertionError("the premise of this arm is a key that carries a raw block: frame %d of %r is"
                                 " already canonical" % (RAW_KEY, BONE))
        cls.canonical, cls.placed = the_canonical_bone_order(cls.source)
        cls.canonical_sha = sha256_of(cls.canonical)
        cls.canonical_record = dict(cls.record)
        cls.canonical_record["block_at"] = 54 + cls.placed[cls.record["record"]] * KEY_STRIDE + BLOCK_AT
        cls.expected_after = the_export_if_only_that_block_changed(cls.canonical, cls.canonical_record, CHANNEL, WRITTEN)
        cls.expected_sha = sha256_of(cls.expected_after)
        if cls.expected_sha == cls.canonical_sha:
            raise AssertionError("this arm's own expectation is the unedited export: it would judge nothing")
        with AWindowlessSession("raw-block") as session:
            open_the_fixtures(session)
            cls.before = session.exported("raw-before")
            cls.evidence_before = session.evidence()
            cls.project_before = session.save("raw-before")
            cls.answer = session.write_curve(BONE, RAW_KEY, CHANNEL, WRITTEN,
                                             "the %s curve of %r at frame %d" % (CHANNEL, BONE, RAW_KEY))
            cls.answer_text = fold(cls.answer.get("text"))
            cls.after = session.exported("raw-after")
            cls.evidence_after = session.evidence()
            cls.project_after = session.save("raw-after")

    def test_the_export_is_the_sources_content_in_the_canonical_order(self):
        if self.before[0] != MOTION_BYTES or self.before[1] != self.canonical_sha:
            raise AssertionError("这一次编辑之前，这份动作导出的是 %d 字节 sha256=%s，而'同一份内容按规范序写出去'"
                                 "是 %d 字节 sha256=%s：这一臂的前提（没碰过的动作写出它自己那份内容）不成立"
                                 % (self.before[0], self.before[1], MOTION_BYTES, self.canonical_sha))
        self.assertEqual(self.evidence_before.get("product_sha256"), self.canonical_sha,
                         "evidence 那一格与导出那一行说的不是同一批字节：%r" % (self.evidence_before,))

    def test_the_edited_key_exported_as_the_canonical_encoding_of_its_curve(self):
        size, sha = self.after
        self.assertEqual(size, MOTION_BYTES,
                         "改一条曲线把导出撑成了 %d 字节（源文件 %d）：同一条记录还是 111 字节" % (size, MOTION_BYTES))
        self.assertNotEqual(sha, self.canonical_sha, "改过一条曲线，导出的还是没编辑时那一份字节")
        self.assertEqual(sha, self.expected_sha,
                         "导出的 sha256 是 %s，而'只把那一条记录（%r 帧 %d）的 64 字节换成 %s = %r 的规范编码'"
                         "是 %s：导出的那 64 字节不是这条曲线的规范编码，或者还有别的字节被改了"
                         % (sha, BONE, RAW_KEY, CHANNEL, WRITTEN, self.expected_sha))
        self.assertEqual(self.evidence_after.get("product_sha256"), sha,
                         "evidence 那一格（%r）与导出的那一行（%s）说的是两批字节" % (self.evidence_after, sha))

    def test_the_answer_says_the_block_is_gone(self):
        self.assertIn("raw_block", self.answer_text,
                      "答案没有说这条键的原块怎么了（改过没有只有这一个来源）：%s" % self.answer_text)

    def test_every_other_key_keeps_its_own_bytes(self):
        before = the_raw_blocks_in(self.project_before)
        after = the_raw_blocks_in(self.project_after)
        if len(before) < 50:
            raise AssertionError("这份工程的键里只有 %d 个带原块：'没碰过的键逐字节不变'这一条判不到东西"
                                 % len(before))
        gone = sorted(set(before) - set(after))
        self.assertEqual(gone, [(BONE, RAW_KEY)],
                         "改一条曲线丢掉的原块是 %r，而只有 (%r, %d) 那一条被改过" % (gone, BONE, RAW_KEY))
        for where in sorted(set(after)):
            if where == (BONE, RAW_KEY):
                continue
            self.assertEqual(after[where], before[where],
                             "%r 的原块被这一次写入改成了 %r（原来是 %r）" % (where, after[where], before[where]))

    def test_the_neighbouring_keys_of_the_same_track_are_untouched(self):
        for frame in NEIGHBOUR_KEYS:
            after = the_key_at(self.project_after, BONE, frame)
            before = the_key_at(self.project_before, BONE, frame)
            self.assertIsNotNone(after, "盘上工程里 %r 在帧 %d 上的键不见了" % (BONE, frame))
            self.assertEqual(after, before,
                             "同一条轨道上 %r 帧 %d 那个键被这一次写入改了：%r -> %r" % (BONE, frame, before, after))


class TheUndoBringsTheBlockBackTest(unittest.TestCase):
    """第四条：撤销回到写之前，原块按记录原样回来（不是重算——重算得到的是另一份字节）。"""

    @classmethod
    def setUpClass(cls):
        cls.source = read_bytes(MOTION)
        cls.record = the_record(cls.source, BONE, RAW_KEY)
        cls.original_block = cls.source[cls.record["block_at"]:cls.record["block_at"] + BLOCK_BYTES]
        cls.curves_before = decode_curves(cls.source, cls.record["block_at"])
        if cls.original_block == canonical_block(cls.curves_before):
            raise AssertionError("the premise of this arm is a non-canonical raw block: frame %d of %r is canonical"
                                 % (RAW_KEY, BONE))
        with AWindowlessSession("undo") as session:
            open_the_fixtures(session)
            cls.undo_before = session.state()
            cls.before = session.exported("undo-before")
            session.write_curve(BONE, RAW_KEY, CHANNEL, WRITTEN,
                                "the %s curve of %r at frame %d" % (CHANNEL, BONE, RAW_KEY))
            cls.written = session.exported("undo-written")
            cls.undo_written = session.state()
            session.ran("undo", "undoing the curve write")
            cls.undone = session.exported("undo-undone")
            cls.undo_after = session.state()
            cls.project = session.save("undo")

    def test_the_export_is_the_same_content_again(self):
        self.assertNotEqual(self.written[1], self.before[1],
                            "这一臂在撤销之前导出与写之前已经相同，撤销那一步判不到东西")
        self.assertEqual(self.undone[1], self.before[1],
                         "撤销之后导出的是 %d 字节 sha256=%s，写之前是 %d 字节 sha256=%s：撤销没有把原块放回导出"
                         " 里（或者放回的不是原先那一份字节）"
                         % (self.undone[0], self.undone[1], self.before[0], self.before[1]))

    def test_the_raw_block_came_back_as_recorded_not_recomputed(self):
        key = the_key_at(self.project, BONE, RAW_KEY)
        self.assertIsNotNone(key, "撤销之后盘上工程里没有 %r 在帧 %d 上的键" % (BONE, RAW_KEY))
        block = the_raw_block_of(key)
        if block is None:
            raise AssertionError("撤销之后这条键还是没有原块：%r" % (key,))
        self.assertEqual(block, self.original_block,
                         "撤销放回的原块是 %s，源文件里那一份是 %s（重算规范编码会得到 %s：回来的必须是记录"
                         " 里那一份，不是重算的）"
                         % (block.hex(), self.original_block.hex(),
                            canonical_block(self.curves_before).hex()))

    def test_the_undo_stack_moved_back_by_exactly_one(self):
        self.assertEqual(self.undo_written.get("undo_depth"), self.undo_before.get("undo_depth", 0) + 1,
                         "这一次曲线写入没有恰好落一条撤销项（%r -> %r）"
                         % (self.undo_before.get("undo_depth"), self.undo_written.get("undo_depth")))
        self.assertEqual(self.undo_after.get("undo_cursor"), self.undo_before.get("undo_cursor", 0),
                         "撤销之后游标没有回到写之前（%r -> %r -> %r）"
                         % (self.undo_before.get("undo_cursor"), self.undo_written.get("undo_cursor"),
                            self.undo_after.get("undo_cursor")))


class TheSameNumbersAreRefusedTest(unittest.TestCase):
    """第五条：四条数与原来逐格相同 → 整条拒绝并点名；不写、不涨撤销、一个字节不动（正控：换四条数就写）。"""

    @classmethod
    def setUpClass(cls):
        cls.source = read_bytes(MOTION)
        cls.source_sha = sha256_of(cls.source)
        with AWindowlessSession("same-numbers") as session:
            open_the_fixtures(session)
            cls.project_before = session.save("same-before")
            key = the_key_at(cls.project_before, BONE, RAW_KEY)
            if key is None:
                raise AssertionError("盘上工程里没有 %r 在帧 %d 上的键：这一臂没有现场" % (BONE, RAW_KEY))
            cls.current = the_four(key, CHANNEL)
            if cls.current == WRITTEN:
                raise AssertionError("这一臂要写的四条数与资产里的曲线相同：换一条曲线常量")
            cls.undo_before = session.state()
            cls.export_before = session.exported("same-before")
            cls.refused_ok, cls.refused_text = session.said(
                "set_key_curve", bone=BONE, frame=RAW_KEY, channel=CHANNEL,
                curve="%d,%d,%d,%d" % cls.current)
            cls.undo_after_refusal = session.state()
            cls.export_after_refusal = session.exported("same-refused")
            cls.project_after_refusal = session.save("same-after-refusal")
            session.write_curve(BONE, RAW_KEY, CHANNEL, OTHER, "the same channel with a different curve")
            cls.undo_after_accepted = session.state()

    def test_writing_the_curve_it_already_has_is_refused_by_name(self):
        self.assertFalse(self.refused_ok, "写下与原曲线逐格相同的四条数被接受了：%s" % self.refused_text)
        self.assertIn(CHANNEL, self.refused_text, "拒绝没有点名通道：%s" % self.refused_text)
        for value in self.current:
            self.assertIn(str(value), self.refused_text,
                          "拒绝没有点名那四条数（缺 %d）：%s" % (value, self.refused_text))

    def test_the_refusal_writes_nothing_and_grows_no_undo_entry(self):
        self.assertEqual(self.undo_after_refusal.get("undo_depth"), self.undo_before.get("undo_depth"),
                         "一次被拒绝的曲线写入涨了撤销栈（%r -> %r）"
                         % (self.undo_before.get("undo_depth"), self.undo_after_refusal.get("undo_depth")))
        self.assertEqual(self.undo_after_refusal.get("undo_cursor"), self.undo_before.get("undo_cursor"),
                         "一次被拒绝的曲线写入挪了撤销游标")
        self.assertEqual(self.export_after_refusal[1], self.export_before[1],
                         "一次被拒绝的曲线写入改了导出的字节（%s -> %s）"
                         % (self.export_before[1], self.export_after_refusal[1]))
        self.assertEqual(the_key_at(self.project_after_refusal, BONE, RAW_KEY),
                         the_key_at(self.project_before, BONE, RAW_KEY),
                         "一次被拒绝的曲线写入改了盘上工程里那个键")

    def test_the_same_call_with_other_numbers_is_accepted(self):
        self.assertEqual(self.undo_after_accepted.get("undo_depth"), self.undo_before.get("undo_depth", 0) + 1,
                         "同一个入口换四条数没有被接受（%r -> %r）：这几条判据判的是那四条数，不是入口坏了"
                         % (self.undo_before.get("undo_depth"), self.undo_after_accepted.get("undo_depth")))


class TheProjectRoundTripTest(unittest.TestCase):
    """第六条：存盘再开，曲线四格与"改过没有"都在；往返逐字节相同（没碰过的工程也相同）。"""

    @classmethod
    def setUpClass(cls):
        with AWindowlessSession("round-trip") as session:
            open_the_fixtures(session)
            cls.untouched = session.save("untouched")
            session.write_curve(BONE, RAW_KEY, CHANNEL, WRITTEN,
                                "the %s curve of %r at frame %d" % (CHANNEL, BONE, RAW_KEY))
            cls.edited = session.save("edited")
        with AWindowlessSession("round-trip-untouched") as session:
            session.ran("open_project", "opening %s" % cls.untouched, path=cls.untouched)
            cls.untouched_again = session.save("untouched-again")
        with AWindowlessSession("round-trip-edited") as session:
            session.ran("open_project", "opening %s" % cls.edited, path=cls.edited)
            cls.edited_again = session.save("edited-again")

    def test_a_project_nobody_edited_round_trips_byte_for_byte(self):
        first = read_bytes(self.untouched)
        second = read_bytes(self.untouched_again)
        self.assertEqual(sha256_of(first), sha256_of(second),
                         "一份没碰过的工程存盘再开再存，字节变了（%d -> %d 字节，sha256 %s -> %s）"
                         % (len(first), len(second), sha256_of(first), sha256_of(second)))

    def test_an_edited_project_round_trips_byte_for_byte(self):
        first = read_bytes(self.edited)
        second = read_bytes(self.edited_again)
        self.assertEqual(sha256_of(first), sha256_of(second),
                         "一份改过曲线的工程存盘再开再存，字节变了（%d -> %d 字节，sha256 %s -> %s）"
                         % (len(first), len(second), sha256_of(first), sha256_of(second)))

    def test_the_four_numbers_and_the_edited_fact_survive_the_round_trip(self):
        before = the_key_at(self.edited, BONE, RAW_KEY)
        after = the_key_at(self.edited_again, BONE, RAW_KEY)
        self.assertEqual(the_four(before, CHANNEL), WRITTEN,
                         "存下来的工程里这条键的 %s 是 %r，写的是 %r" % (CHANNEL, the_four(before, CHANNEL), WRITTEN))
        self.assertIsNone(the_raw_block_of(before), "改过的键在盘上还带着原块：%r" % (before.get("raw_interpolation"),))
        self.assertEqual(the_four(after, CHANNEL), WRITTEN,
                         "再开之后这条键的 %s 变成了 %r" % (CHANNEL, the_four(after, CHANNEL)))
        self.assertIsNone(the_raw_block_of(after), "再开之后这个改过的键带上了原块：%r" % (after.get("raw_interpolation"),))

    def test_the_untouched_key_still_carries_its_own_block_in_the_edited_project(self):
        untouched_before = the_raw_blocks_in(self.untouched)
        untouched_after = the_raw_blocks_in(self.edited)
        gone = sorted(set(untouched_before) - set(untouched_after))
        self.assertEqual(gone, [(BONE, RAW_KEY)],
                         "被改过而丢掉原块的是 %r，只有 (%r, %d) 那一条被写过" % (gone, BONE, RAW_KEY))


WINDOW_SCRIPT = '''
import json
import mmdm


def say(tag, payload):
    print("T276 " + tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def named(the_operator, **params):
    answer = mmdm.invoke_operator(the_operator, **params)
    data = answer.get("data")
    return data if isinstance(data, dict) else {}


def trying(the_operator, **params):
    try:
        answer = mmdm.invoke_operator(the_operator, **params)
    except BaseException as exc:
        return {"ok": False, "said": type(exc).__name__ + ": " + str(exc).replace(chr(10), " ")}
    return {"ok": bool(answer.get("ok")),
            "said": " ".join(str(line) for line in (answer.get("log") or []))}


def st():
    cells = named("state")
    return {"undo_depth": cells.get("undo_depth"), "undo_cursor": cells.get("undo_cursor"),
            "frame": cells.get("frame")}


@DOOR@
named("set_frame", frame=@FRAME@)
say("BEFORE", st())
say("PLAY", named("play_pause"))
named("window_focus", widget="mmdm_viewport")
say("RETURN_PLAYING", trying("viewport_key", key="return"))
say("CURVE_PLAYING", trying("set_key_curve", bone=@BONE@, frame=@FRAME@, channel=@CHANNEL@,
                            curve=@CURVE@))
say("AFTER_REFUSAL", st())
named("play_pause")
say("RETURN_STOPPED", trying("viewport_key", key="return"))
say("CURVE_STOPPED", trying("set_key_curve", bone=@BONE@, frame=@FRAME@, channel=@CHANNEL@,
                            curve=@CURVE@))
say("AFTER_ACCEPTED", st())
'''

CELL = re.compile(r"^T276 (?P<tag>[A-Z_]+) (?P<json>\{.*\})$")


class ThePlaybackRefusesTheGestureTest(unittest.TestCase):
    """第七条：驻留节拍在跑时这一笔整条拒绝（撤销栈不动）；停下来之后同一条立刻被接受。"""

    @classmethod
    def setUpClass(cls):
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        for name in INJECTIONS:
            env.pop(name, None)
        body = (WINDOW_SCRIPT.replace("@DOOR@", door_script(MODEL, MOTION))
                .replace("@BONE@", repr(BONE)).replace("@FRAME@", str(RAW_KEY))
                .replace("@CHANNEL@", repr(CHANNEL)).replace("@CURVE@", repr("%d,%d,%d,%d" % WRITTEN)))
        os.makedirs(TMP, exist_ok=True)
        script = os.path.join(TMP, "the-playback-arm.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        cls.proc = subprocess.run([environment.exe, "python", "--profile", "none", "--script", script],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                                  cwd=ROOT)
        cls.blob = text_of(cls.proc)
        cls.cells = {}
        for raw in (cls.blob or "").splitlines():
            found = CELL.match(raw.strip())
            if found is not None:
                cls.cells[found.group("tag")] = json.loads(found.group("json"))
        cls.wanted = ("BEFORE", "PLAY", "RETURN_PLAYING", "CURVE_PLAYING", "AFTER_REFUSAL", "RETURN_STOPPED",
                      "CURVE_STOPPED", "AFTER_ACCEPTED")
        cls.missing = [tag for tag in cls.wanted if tag not in cls.cells]

    def cells_of(self, tag):
        if self.missing:
            raise AssertionError("窗口那一跑没有印出 %r：rc=%s，%s"
                                 % (self.missing, self.proc.returncode, fold(self.blob)))
        return self.cells[tag]

    def test_the_beat_running_is_the_fact_this_arm_stands_on(self):
        cells = self.cells_of("BEFORE")
        self.assertEqual(self.proc.returncode, 0, "窗口那一跑的 Python 退出了 rc=%s：%s"
                         % (self.proc.returncode, fold(self.blob)))
        self.assertIs(self.cells_of("PLAY").get("playing"), True,
                      "play_pause 没有让驻留节拍跑起来：%r" % (self.cells_of("PLAY"),))
        self.assertEqual(cells.get("frame"), RAW_KEY, "会话没有站在帧 %d 上：%r" % (RAW_KEY, cells))

    def test_the_return_that_hands_the_beat_over_is_refused_first(self):
        answer = self.cells_of("RETURN_PLAYING")
        self.assertFalse(answer.get("ok"), "播放中回车被接受了：%r" % (answer,))
        self.assertIn("RUNNING", str(answer.get("said")), "回车那条拒绝没有点名节拍在跑：%r" % (answer.get("said"),))

    def test_the_curve_write_while_the_beat_runs_is_refused_by_name(self):
        before = self.cells_of("BEFORE")
        answer = self.cells_of("CURVE_PLAYING")
        after = self.cells_of("AFTER_REFUSAL")
        self.assertFalse(answer.get("ok"), "播放中的曲线写入被接受了：%r" % (answer,))
        self.assertIn("RUNNING", str(answer.get("said")), "拒绝没有点名节拍在跑：%r" % (answer.get("said"),))
        self.assertEqual(after.get("undo_depth"), before.get("undo_depth"),
                         "一次被拒绝的曲线写入涨了撤销栈（%r -> %r）" % (before.get("undo_depth"), after.get("undo_depth")))
        self.assertEqual(after.get("undo_cursor"), before.get("undo_cursor"),
                         "一次被拒绝的曲线写入挪了撤销游标（%r -> %r）" % (before.get("undo_cursor"), after.get("undo_cursor")))

    def test_the_same_write_after_stopping_the_beat_is_accepted(self):
        before = self.cells_of("BEFORE")
        answer = self.cells_of("CURVE_STOPPED")
        after = self.cells_of("AFTER_ACCEPTED")
        stopped_return = self.cells_of("RETURN_STOPPED")
        self.assertNotIn("RUNNING", str(stopped_return.get("said")),
                         "节拍已经停了，回车还说它在跑：%r" % (stopped_return,))
        self.assertTrue(answer.get("ok"), "停下节拍之后同一条曲线写入还是被拒绝：%r" % (answer,))
        self.assertEqual(after.get("undo_depth"), before.get("undo_depth", 0) + 1,
                         "停下节拍之后那一次写入没有恰好落一条撤销项（%r -> %r）"
                         % (before.get("undo_depth"), after.get("undo_depth")))


class TheCriterionCanGoRedTest(unittest.TestCase):
    """反证：判据自己能被改坏的读数判红（产品级的那一条见票的 Comments）。"""

    @classmethod
    def setUpClass(cls):
        cls.source = read_bytes(MOTION)
        cls.record = the_record(cls.source, BONE, RAW_KEY)

    def test_a_doctored_export_is_caught(self):
        expected = the_export_if_only_that_block_changed(self.source, self.record, CHANNEL, WRITTEN)
        wrong = the_export_if_only_that_block_changed(self.source, self.record, CHANNEL, OTHER)
        if sha256_of(expected) == sha256_of(wrong):
            raise AssertionError("this counter-proof's two expectations are the same bytes: it would judge nothing")
        with self.assertRaises(AssertionError):
            self.assertEqual(sha256_of(wrong), sha256_of(expected),
                             "the exported bytes' sha256 is not what this criterion reads")


if __name__ == "__main__":
    unittest.main()
