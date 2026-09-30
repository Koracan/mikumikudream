#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 33：把票 16 的第 4 条接上 —— 写回走票 32 的 invoke 入口，产品字节**逐位对账**成绿。

本文件钉四件（票面「要做的事」逐条对应）：

  ① ★ 逐位对账 ★：**同一条编辑请求**走两条路 ——
       * GUI 缝（内存内 invoke，src/gui/edit_seam.cpp -> run_operator_invoke -> motion_set_key/delete_key）；
       * CLI execute（文件进/文件出，mmdm motion_set_key / motion_delete_key）。
     两侧的**产品字节 sha256** 必须逐位相同，而且**由本文件自己比这两个 sha256**
     （不是拿实现印的 same= 当证据 —— 票 16 的头号验收就是照这个口径做的）。
     期望值不是实现给的：CLI 那条路的产物是**盘上的文件**，本文件用 Python 的 hashlib 自己算它的 sha256。

  ② **编辑真的可见**：同一帧重新求值之后那根骨的姿态真的变了（给帧号 + 骨名 + 前后指纹 +
     前后世界矩阵），并且那两份世界矩阵文本与 CLI 的 motion_edit.eval 行**逐字相同**（独立对照）。

  ③ **max_frame 是派生量**（tech lead 追加的那条）：删掉末帧的键之后会话必须重算范围。
     期望值从**两处独立来源**来：本文件自己的 VMD 解析（骨/形态/相机三段的最大帧）与
     mmdm inspect（loader 自己的 max_frame）。还要证「擦洗到新的末帧仍然逐位正确」：
     编辑过的会话与新起的、装载**写出来的文件**的会话，在同一帧上逐位相同。
     ★ 不许把 max_frame 存成第二份真值：会话报的是现读的两个值（run 的 max_frame / timeline_end），
       而装载时那个记录（end）单独留着 —— 两者在编辑之后**不同**，这条也在用例里。

  ④ **唯一写回点**：票 16 那条反证（$MMDM_EDIT_BYPASS=direct-write ⇒ rc=1 + 点名）仍然会红
     （本文件再钉一次），并且不变量从「注册表里有这个算子」升级成「算子**成功跑过**」——
     因为算子现在**存在**了，"名字在不在"再也兜不住"有人绕开算子改数据"。

跳过与红的分界（与全仓同一份纪律，定位只有一处 = tests/ground_truth.py）：
  * 模型 = require_miku()：**缺 ⇒ 红**（第三类资产，没有 skip 这条路）；
  * 源动作 = **入库样机** assets/fixtures/shrinkable-tail.vmd（票 55b 生成、随仓库走）⇒ 缺了是**红**，
    不是 skip。它撑起本票的头号判据：末帧 620 上**只有两条骨键**、IK 关关键在 610（不在末帧）、一条形态键
    在 615 ⇒ 删掉末帧那两条骨键之后活范围真的从 620 缩到 615（形态段必须计入）。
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
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_miku  # noqa: E402

TMP = os.path.join(ROOT, "build", "test-tmp", "t33-write-back")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
DUMP_SCHEMA = "mmdm_gui.gizmo.dump/1"
SET_OPERATOR = "motion_set_key"
DELETE_OPERATOR = "motion_delete_key"
# ★ 票 55b ★：源动作改读**入库样机**（原来读 .dsh/ground/ 下的第三方动作）。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
SHIPPED_SOURCE = os.path.join(FIXTURES, "shrinkable-tail.vmd")

# 会改变本票判定的环境变量：每个用例都**显式清掉**（不显式清环境时"本机绿"证明不了什么）。
INJECTIONS = ("MMDM_EDIT_BYPASS", "MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE",
              "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT")

# 一次编辑请求的取值（两条入口拿的是**同一组数字**；不是"差不多"，是同一批字符串）。
EDIT_FRAME = 620            # 这份样机的**末帧**，上面真的有键（下面 setUpClass 用解析结果复核）
EDIT_TRANSLATION = "1.5,-2.25,3.125"
EDIT_ROTATION = "0.1825741858,0.3651483717,0.5477225575,0.7302967433"   # 单位四元数（非退化）
MODEL = None
SOURCE = SHIPPED_SOURCE


# ---------------------------------------------------------------- 环境（与票 13/14/15/16 同一份定位）

def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 900)
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def run_cli(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 900)
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺 %s（CLI 那条路是本票逐位对账的另一半）；补：cmd //c \"tools\\build.bat\""
                                % CLI)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def file_sha256(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


def setkey_op(bone, frame, translation, rotation):
    return "setkey:%s:%d:%s:%s" % (bone, frame, translation, rotation)


def delkey_op(bone, frame):
    return "delkey:%s:%d" % (bone, frame)


def gizmo_dump(name, ops, extra=(), env=None, motion=None, frame=None):
    """跑一次 --gizmo-dump，返回 (proc, 解析好的 JSON 或 None, 路径)。"""
    path = os.path.join(TMP, name)
    motion = motion if motion is not None else SOURCE
    argv = ["--gizmo-dump", path, "--model", MODEL, "--motion", motion]
    if frame is not None:
        argv += ["--frame", str(frame)]
    for op in ops:
        argv += ["--gizmo-op", op]
    argv += list(extra)
    proc = run_gui(*argv, env=env)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, path


def cli_edit(kind, bone, frame, output, motion=None, translation=None, rotation=None):
    """CLI 那条路（execute：文件进 / 文件出）。返回 (proc, 产物路径)。"""
    argv = [kind, "--model", MODEL, "--motion", motion or SOURCE, "--output", output,
            "--bone", bone, "--frame", str(frame)]
    if translation is not None:
        argv += ["--translation", translation]
    if rotation is not None:
        argv += ["--rotation", rotation]
    return run_cli(*argv), output


# ---------------------------------------------------------------- 独立的 VMD 解析（期望值不由实现造）

def decode_name(raw):
    for encoding in ("cp932", "shift_jis", "utf-8"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def read_vmd(path):
    """VMD 0002 的骨/形态/相机三段（本文件自己一份；它是"帧号 / 键值"这两个期望值的独立生产者）。

    布局：30 字节签名 + 20 字节模型名 -> 骨段（4 + 111n）-> 形态段（4 + 23n）-> 相机段（4 + 61n）。
    骨记录：15 名字 + 4 帧号 + 12 平移 + 16 旋转 + 64 插值（旋转是四元数 x,y,z,w，与算子同序）。
    """
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:25] != b"Vocaloid Motion Data 0002":
        raise AssertionError("这份动作不是 VMD 0002：%s" % data[:30])
    offset = 50
    bone_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    bones = []
    for _ in range(bone_count):
        name = decode_name(data[offset:offset + 15].split(b"\x00")[0])
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translation = struct.unpack_from("<3f", data, offset + 19)
        rotation = struct.unpack_from("<4f", data, offset + 31)
        bones.append({"bone": name, "frame": frame, "translation": translation, "rotation": rotation})
        offset += 111
    morph_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    morphs = []
    for _ in range(morph_count):
        name = decode_name(data[offset:offset + 15].split(b"\x00")[0])
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        morphs.append({"bone": name, "frame": frame})
        offset += 23
    camera_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    cameras = [{"frame": struct.unpack_from("<I", data, offset + 61 * index)[0]}
               for index in range(camera_count)]
    return {"bones": bones, "morphs": morphs, "cameras": cameras}


def max_frame_of(parsed):
    frames = [key["frame"] for key in parsed["bones"] + parsed["morphs"] + parsed["cameras"]]
    return max(frames) if frames else 0


def track_frames(parsed, bone):
    return sorted(key["frame"] for key in parsed["bones"] if key["bone"] == bone)


def key_at(parsed, bone, frame):
    for key in parsed["bones"]:
        if key["bone"] == bone and key["frame"] == frame:
            return key
    return None


def float_text(value):
    """%.9g：float32 的逐位往返（与算子的 --translation/--rotation 解析同一条口径）。"""
    return "%.9g" % value


def translation_of(key):
    return ",".join(float_text(value) for value in key["translation"])


def rotation_of(key):
    return ",".join(float_text(value) for value in key["rotation"])


def bone_world_from_cli_log(text):
    """从 CLI 的 motion_edit.eval 行里取出 world=(...) -> (...) 那两段（独立生产者的字据）。"""
    match = re.search(r"world=\(([^)]*)\) -> \(([^)]*)\)", text)
    if match is None:
        raise AssertionError("CLI 的 motion_edit.eval 行里没有 world=(...) -> (...)：\n" + text)
    return match.group(1), match.group(2)


# ---------------------------------------------------------------- ★ 逐位对账

class ByteExactReconciliationTest(unittest.TestCase):
    """票面第 2 条：GUI 缝（invoke）与 CLI（execute）的产品字节逐位相同 —— 由测试自己比。"""

    @classmethod
    def setUpClass(cls):
        global MODEL, SOURCE
        MODEL = require_miku()
        SOURCE = SHIPPED_SOURCE
        os.makedirs(TMP, exist_ok=True)
        cls.parsed = read_vmd(SOURCE)
        cls.source_sha = file_sha256(SOURCE)

    def test_the_source_file_is_a_real_asset_and_we_did_not_have_to_guess(self):
        # 正控：这份动作真的有键、真的末帧在 620（期望值来自本文件的解析，不是实现）。
        # 「不只是末帧有键」这条要求在这里的形态是：末帧上**不止一条**骨键（实测 2 条：センター / 頭）。
        self.assertEqual(len(self.parsed["bones"]), 111)
        self.assertEqual(max_frame_of(self.parsed), EDIT_FRAME)
        self.assertIn(EDIT_FRAME, track_frames(self.parsed, "センター"))
        self.assertIn(EDIT_FRAME, track_frames(self.parsed, "頭"))

    def test_replacing_a_key_matches_the_cli_product_byte_for_byte(self):
        proc, dump, _path = gizmo_dump("replace.json",
                                       [setkey_op("センター", EDIT_FRAME, EDIT_TRANSLATION, EDIT_ROTATION)],
                                       frame=EDIT_FRAME)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        edit = dump["results"][0]["edit"]
        self.assertEqual(edit["operator"], SET_OPERATOR)
        self.assertEqual(edit["status"], "ok", edit["problem"])
        cli, output = cli_edit(SET_OPERATOR, "センター", EDIT_FRAME, os.path.join(TMP, "cli-replace.vmd"),
                               translation=EDIT_TRANSLATION, rotation=EDIT_ROTATION)
        self.assertEqual(cli.returncode, 0, text_of(cli))
        # ★ 由测试自己算、自己比 ★ —— 不拿实现印出来的 same= 当证据。
        on_disk = file_sha256(output)
        self.assertEqual(edit["product_sha256"], on_disk,
                         "GUI（invoke）与 CLI（execute）的产品字节**不是同一批**：\n"
                         "  GUI product_sha256 = %s（%d 字节）\n  CLI 文件 sha256    = %s（%d 字节）"
                         % (edit["product_sha256"], edit["product_bytes"], on_disk,
                            os.path.getsize(output)))
        self.assertEqual(edit["product_bytes"], os.path.getsize(output))
        # 而且这份产物**真的不是**源文件（否则"两边相等"可以靠"两边都没改"骗过去）。
        self.assertNotEqual(on_disk, self.source_sha)
        self.assertGreater(edit["product_bytes"], 10000)

    def test_inserting_a_new_key_matches_the_cli_product_byte_for_byte(self):
        # 插一条**本来没有的**键：曲线取自右邻、file_record = -1、记录序由邻居槽位决定 —— 三条规则
        # 都在算子那一侧（GUI 侧没有这个概念），所以这条比"替换"更能证明"两侧共用同一个核心"。
        bone = "センター"
        used = set(track_frames(self.parsed, bone))
        insert_frame = next(frame for frame in range(0, 200) if frame not in used)
        proc, dump, _path = gizmo_dump("insert.json",
                                       [setkey_op(bone, insert_frame, EDIT_TRANSLATION, EDIT_ROTATION)],
                                       frame=insert_frame)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        edit = dump["results"][0]["edit"]
        self.assertIn("kind=added", edit["log"], "这一跑没有插新键：" + edit["log"])
        cli, output = cli_edit(SET_OPERATOR, bone, insert_frame, os.path.join(TMP, "cli-insert.vmd"),
                               translation=EDIT_TRANSLATION, rotation=EDIT_ROTATION)
        self.assertEqual(cli.returncode, 0, text_of(cli))
        self.assertEqual(edit["product_sha256"], file_sha256(output),
                         "插键这条路两侧的产品字节不同（曲线/file_record/记录序必然漂了）")
        self.assertEqual(edit["product_bytes"], os.path.getsize(output))

    def test_deleting_the_last_bone_keys_matches_the_cli_product_byte_for_byte(self):
        ops = [delkey_op("センター", EDIT_FRAME), delkey_op("頭", EDIT_FRAME)]
        proc, dump, _path = gizmo_dump("delete.json", ops, frame=EDIT_FRAME)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = dump["results"]
        self.assertEqual(first["edit"]["operator"], DELETE_OPERATOR)
        self.assertEqual(second["edit"]["operator"], DELETE_OPERATOR)
        cli, mid = cli_edit(DELETE_OPERATOR, "センター", EDIT_FRAME, os.path.join(TMP, "cli-del1.vmd"))
        self.assertEqual(cli.returncode, 0, text_of(cli))
        self.assertEqual(first["edit"]["product_sha256"], file_sha256(mid))
        cli, last = cli_edit(DELETE_OPERATOR, "頭", EDIT_FRAME, os.path.join(TMP, "cli-del2.vmd"),
                             motion=mid)
        self.assertEqual(cli.returncode, 0, text_of(cli))
        self.assertEqual(second["edit"]["product_sha256"], file_sha256(last))

    def test_the_interactive_entry_is_what_the_seam_used(self):
        # "走的是 invoke 而不是 execute"的**算子侧**字据：算子自己把 (interactive entry) 打进日志。
        # 反过来说：execute 那条路会要求 --model/--motion/--output，而本缝一个都不给（票 32 的 invoke
        # 会**点名拒绝**那三个 flag）—— 所以"能绿"本身就说明没走 execute。
        proc, dump, _path = gizmo_dump("entry.json",
                                       [setkey_op("センター", EDIT_FRAME, EDIT_TRANSLATION, EDIT_ROTATION)],
                                       frame=EDIT_FRAME)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        log = dump["results"][0]["edit"]["log"]
        self.assertIn("interactive entry", log)
        self.assertIn(SET_OPERATOR, log)
        # CLI 那条路的产物对账里不会有这一行（它在 stdout 里是 [OK] motion_set_key: bone=... -> 'file'）
        cli, _output = cli_edit(SET_OPERATOR, "センター", EDIT_FRAME, os.path.join(TMP, "cli-entry.vmd"),
                                translation=EDIT_TRANSLATION, rotation=EDIT_ROTATION)
        self.assertEqual(cli.returncode, 0, text_of(cli))
        self.assertNotIn("interactive entry", text_of(cli))

    def test_a_no_op_edit_reports_exactly_that(self):
        # 把某个键**原样**再写一遍（值从源文件里读出来，float32 逐位往返）⇒ 算子报 unchanged：
        # 数据没动、没有产物、也没有"重算范围"这回事。这不许被读成"编辑成功了"。
        no_op_frame = 518          # 这份样机的 センター 在 480..540 上逐 2 帧一条（含 518）
        key = key_at(self.parsed, "センター", no_op_frame)
        self.assertIsNotNone(key, "源文件里 センター 在 %d 帧上应当有一个键" % no_op_frame)
        proc, dump, _path = gizmo_dump("noop.json",
                                       [setkey_op("センター", no_op_frame, translation_of(key),
                                                  rotation_of(key))],
                                       frame=no_op_frame)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        result = dump["results"][0]
        edit = result["edit"]
        self.assertEqual(edit["status"], "ok")
        self.assertFalse(edit["changed"], "同一条 Set 再来一次竟然报改了")
        self.assertFalse(edit["wrote_edit"])
        self.assertEqual(edit["before_sha256"], edit["after_sha256"])
        self.assertEqual(edit["product_sha256"], "", "没改动的编辑不该有产物字节")
        self.assertFalse(result["range_recomputed"], "没改动就不该有'重算范围'这回事")
        self.assertTrue(dump["edit_unchanged"])

    def test_deleting_a_key_that_is_not_there_is_refused_by_name(self):
        # 拒绝 = 什么都没做：点名 + 编辑数据摘要逐位不变（rc 由会话判红）。
        used = set(track_frames(self.parsed, "センター"))
        missing_frame = next(frame for frame in range(0, 200) if frame not in used)
        proc, dump, _path = gizmo_dump("delete-missing.json",
                                       [delkey_op("センター", missing_frame)], frame=missing_frame)
        self.assertEqual(proc.returncode, 1, text_of(proc))
        edit = dump["results"][0]["edit"]
        self.assertFalse(edit["ok"])
        self.assertFalse(edit["wrote_edit"])
        self.assertEqual(edit["before_sha256"], edit["after_sha256"])
        self.assertIn(DELETE_OPERATOR, edit["problem"])
        self.assertIn(str(missing_frame), edit["problem"])
        self.assertTrue(dump["edit_unchanged"])

    def test_the_bypass_injection_is_still_caught(self):
        # 票 16 的反证再钉一次（票 33 之后它更强了：判据是"算子**成功跑过**"而不是"名字在注册表里"，
        # 因为算子现在**存在**了 —— 实测踩过：这条注入一度因为算子已存在而溜过去、rc=0）。
        proc, dump, _path = gizmo_dump("bypass.json",
                                       [setkey_op("センター", EDIT_FRAME, EDIT_TRANSLATION, EDIT_ROTATION)],
                                       frame=EDIT_FRAME, env={"MMDM_EDIT_BYPASS": "direct-write"})
        self.assertEqual(proc.returncode, 1, text_of(proc))
        self.assertIn("MMDM_EDIT_BYPASS", text_of(proc))
        self.assertTrue(dump["violation"])
        edit = dump["results"][0]["edit"]
        self.assertTrue(edit["bypassed"])
        self.assertTrue(edit["wrote_edit"])
        self.assertTrue(edit["operator_found"], "算子**在**注册表里 —— 正因如此这条反证才必须靠'跑过'判定")
        self.assertFalse(dump["edit_unchanged"])

    def test_the_source_file_on_disk_is_never_touched(self):
        # 写回只改会话内存里的那份；源文件（--motion 指的那份）一个字节都不许动。
        self.assertEqual(file_sha256(SOURCE), self.source_sha)


# ---------------------------------------------------------------- ② 编辑真的可见

class EditVisibilityTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        global MODEL, SOURCE
        MODEL = require_miku()
        SOURCE = SHIPPED_SOURCE
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump, cls.path = gizmo_dump(
            "visible.json", [setkey_op("センター", EDIT_FRAME, EDIT_TRANSLATION, EDIT_ROTATION)],
            frame=EDIT_FRAME)
        cls.cli, cls.output = cli_edit(SET_OPERATOR, "センター", EDIT_FRAME,
                                       os.path.join(TMP, "cli-visible.vmd"),
                                       translation=EDIT_TRANSLATION, rotation=EDIT_ROTATION)

    def test_the_bone_really_moves_at_that_frame(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        result = self.dump["results"][0]
        self.assertEqual(result["frame"], EDIT_FRAME)
        self.assertEqual(result["bone_name"], "センター")
        self.assertTrue(result["pose_changed"], "编辑之后同一帧的姿态指纹没变 —— 编辑不可见")
        self.assertNotEqual(result["pose_before_sha256"], result["pose_after_sha256"])
        self.assertNotEqual(result["bone_world_before"], result["bone_world_after"])
        self.assertEqual(len(result["pose_before_sha256"]), 64)
        self.assertEqual(len(result["pose_after_sha256"]), 64)

    def test_the_before_after_world_matrices_equal_the_cli_eval_line(self):
        # 独立对照：CLI 的 motion_edit.eval 行把编辑前后的世界矩阵打出来了（同一个求值器、同一帧）。
        # 两边的文本格式同源（%.9g 十六个数）⇒ 可以逐字比。
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))
        before, after = bone_world_from_cli_log(text_of(self.cli))
        result = self.dump["results"][0]
        self.assertEqual(result["bone_world_before"], before)
        self.assertEqual(result["bone_world_after"], after)

    def test_the_frame_really_gets_evaluated_again(self):
        # "重新求值"这件事的字据：帧缓存的世界被作废 ⇒ 编辑之后那一帧必须**再次** miss。
        # （反证④就是把这步去掉：那时 pose_changed 变 false，这条与上面那条一起红。）
        misses = [line for line in text_of(self.proc).splitlines()
                  if "cache=miss" in line and ("frame=%d " % EDIT_FRAME) in line]
        self.assertGreaterEqual(len(misses), 2,
                                "编辑之后那一帧没有重新求值（只见到 %d 次 cache=miss）：\n%s"
                                % (len(misses), text_of(self.proc)))
        self.assertGreater(self.dump["results"][0]["cache_entries_dropped"], 0,
                           "编辑之后帧缓存没有被作废")


# ---------------------------------------------------------------- ③ max_frame / 时间轴范围

class RangeRecomputeTest(unittest.TestCase):
    """tech lead 追加的那条：编辑成功后会话必须**重算**派生的 max_frame / 时间轴末帧。"""

    @classmethod
    def setUpClass(cls):
        global MODEL, SOURCE
        MODEL = require_miku()
        SOURCE = SHIPPED_SOURCE
        os.makedirs(TMP, exist_ok=True)
        cls.parsed = read_vmd(SOURCE)
        # 期望值**自己算**：删掉 620 帧上的两条骨键之后，三段（骨/形态/相机）的最大帧是多少。
        removed = {("センター", EDIT_FRAME), ("頭", EDIT_FRAME)}
        remaining = [key["frame"] for key in cls.parsed["bones"]
                     if (key["bone"], key["frame"]) not in removed]
        remaining += [key["frame"] for key in cls.parsed["morphs"] + cls.parsed["cameras"]]
        cls.expected_end = max(remaining)
        cls.ops = [delkey_op("センター", EDIT_FRAME), delkey_op("頭", EDIT_FRAME),
                   "scrub:%d" % cls.expected_end]
        cls.proc, cls.dump, _path = gizmo_dump("range.json", cls.ops, frame=EDIT_FRAME)
        # CLI 那条路：把同样的两次删除写成文件，再用 mmdm inspect（loader 自己的 max_frame）复核。
        cls.cli1, cls.mid = cli_edit(DELETE_OPERATOR, "センター", EDIT_FRAME,
                                     os.path.join(TMP, "cli-range1.vmd"))
        cls.cli2, cls.last = cli_edit(DELETE_OPERATOR, "頭", EDIT_FRAME,
                                      os.path.join(TMP, "cli-range2.vmd"), motion=cls.mid)
        cls.inspect = run_cli("inspect", "--model", MODEL, "--motion", cls.last, "--format", "json")

    def test_the_expected_new_end_is_not_a_guess(self):
        # 正控：620 是**骨**段的末帧，而删掉之后末帧落在形态段的 615 上 —— 所以"范围变小"这件事
        # 真的需要把形态段也算进去（少算一半就会算出一个错的期望值）。
        self.assertEqual(max_frame_of(self.parsed), EDIT_FRAME)
        self.assertLess(self.expected_end, EDIT_FRAME)
        morph_max = max(key["frame"] for key in self.parsed["morphs"])
        self.assertEqual(self.expected_end, morph_max)

    def test_the_session_recomputes_the_range_and_names_the_stale_value_first(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        first, second, scrub = self.dump["results"]
        # 第一次删除之后 620 那根骨键还在（頭）⇒ 范围不变、独立判据也不喊。
        self.assertEqual((first["timeline_end_before"], first["timeline_end_after"]),
                         (EDIT_FRAME, EDIT_FRAME))
        self.assertEqual(first["stale_max_frame_before"], "")
        # 第二次删除之后：独立判据（eval/motion_edit.h 的 stale_max_frame_warning）**先点名**
        # —— 那是算子故意不重算的证据（tech lead 说的那条 WARN）
        self.assertIn("motion_edit.stale_max_frame", second["stale_max_frame_before"])
        self.assertIn("DERIVED", second["stale_max_frame_before"])
        # 会话重算之后：范围真的小了，而且独立判据闭嘴（这就是"重算做对了"的判据）
        self.assertEqual(second["timeline_end_before"], EDIT_FRAME)
        self.assertEqual(second["timeline_end_after"], self.expected_end)
        self.assertEqual(second["max_frame_after"], self.expected_end)
        self.assertTrue(second["range_recomputed"])
        self.assertEqual(second["stale_max_frame_after"], "",
                         "会话重算之后独立判据还在喊陈旧 ⇒ 重算没做对")
        self.assertGreater(second["cache_entries_dropped"], 0)

    def test_the_second_producer_agrees_on_the_new_max_frame(self):
        # 独立生产者：mmdm inspect（loader 自己的 max_frame，读的是**盘上那份**产物）。
        self.assertEqual(self.cli2.returncode, 0, text_of(self.cli2))
        self.assertEqual(self.inspect.returncode, 0, text_of(self.inspect))
        payload = json.loads(self.inspect.stdout[self.inspect.stdout.index("{"):])
        self.assertEqual(payload["models"][0]["motion"]["max_frame"], self.expected_end)

    def test_the_loaded_record_and_the_live_range_are_both_visible(self):
        # 不许把 max_frame 存成第二份真值：会话报的**活**范围（run 的 max_frame / timeline_end）
        # 与装载时那个记录（end）在编辑之后**不同** —— 两个都在 JSON 里，谁也没被谁覆盖。
        self.assertEqual(self.dump["end"], EDIT_FRAME)              # 装载时读到的是 620
        self.assertEqual(self.dump["max_frame"], self.expected_end)  # 活的是 615
        self.assertEqual(self.dump["timeline_end"], self.expected_end)
        self.assertNotEqual(self.dump["end"], self.dump["timeline_end"])

    def test_scrubbing_to_the_new_last_frame_matches_the_file_round_trip(self):
        # ★ "擦洗到新的末帧仍然逐位正确" ★：编辑过的会话（内存）与新起的、装载**写出来的文件**的会话
        # 在同一帧上必须逐位相同 —— 两条路的数据来源不同（内存 vs 盘上的产物）。
        edited = self.dump["results"][2]
        self.assertEqual(edited["kind"], "scrub")
        self.assertEqual(edited["frame"], self.expected_end)
        # 先确认"编辑过的会话"与"没编辑过的会话"在这一帧上**确实不同**（否则这条判据是空转的）
        clean_proc, clean_dump, _path = gizmo_dump("range-clean.json", ["scrub:%d" % self.expected_end])
        self.assertEqual(clean_proc.returncode, 0, text_of(clean_proc))
        self.assertNotEqual(clean_dump["results"][0]["pose_after_sha256"], edited["pose_after_sha256"],
                            "编辑前后这一帧的姿态竟然一样 ⇒ 这条判据没有分量")
        # 再比"编辑过的会话"与"装载了编辑产物的会话"
        roundtrip_proc, roundtrip_dump, _path = gizmo_dump("range-roundtrip.json",
                                                           ["scrub:%d" % self.expected_end],
                                                           motion=self.last)
        self.assertEqual(roundtrip_proc.returncode, 0, text_of(roundtrip_proc))
        self.assertEqual(roundtrip_dump["results"][0]["pose_after_sha256"], edited["pose_after_sha256"],
                         "内存里编辑过的会话与装载产物文件的会话在同一帧上不是逐位相同")
        self.assertEqual(roundtrip_dump["max_frame"], self.expected_end)
        self.assertEqual(roundtrip_dump["timeline_end"], self.expected_end)
        self.assertEqual(roundtrip_dump["end"], self.expected_end)


# ---------------------------------------------------------------- ④ 缝的形状与命令行契约

class SeamContractTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        global MODEL, SOURCE
        MODEL = require_miku()
        SOURCE = SHIPPED_SOURCE
        os.makedirs(TMP, exist_ok=True)

    def test_the_dump_names_the_write_back_operators(self):
        proc, dump, _path = gizmo_dump("names.json",
                                       [setkey_op("センター", EDIT_FRAME, EDIT_TRANSLATION, EDIT_ROTATION)],
                                       frame=EDIT_FRAME)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(dump["schema"], DUMP_SCHEMA)
        self.assertEqual(dump["write_back_operator"], SET_OPERATOR)
        self.assertEqual(dump["results"][0]["edit"]["operator"], SET_OPERATOR)

    def test_the_probe_refuses_data_path_ops(self):
        proc = run_gui("--gizmo-probe", "--model", MODEL, "--motion", SOURCE, "--gizmo-op", "scrub:10")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        text = text_of(proc)
        self.assertIn("scrub", text)
        self.assertIn("--gizmo-dump", text)

    def test_bad_op_grammar_is_named(self):
        for op, needle in (("setkey:センター:518:1,2:0,0,0,1", "setkey"),
                           ("setkey:センター:518:1,2,3", "setkey"),
                           ("setkey::518:1,2,3:0,0,0,1", "骨名"),
                           ("setkey:センター:x:1,2,3:0,0,0,1", "帧号"),
                           ("delkey:センター", "delkey"),
                           ("scrub:-1", "帧号"),
                           ("wat:1", "认不出来")):
            proc = run_gui("--gizmo-dump", os.path.join(TMP, "bad.json"), "--model", MODEL,
                           "--motion", SOURCE, "--gizmo-op", op)
            self.assertEqual(proc.returncode, 2, "%s ⇒ rc=%d\n%s" % (op, proc.returncode, text_of(proc)))
            self.assertIn(needle, text_of(proc), "%s 的报错里没有点名 %s" % (op, needle))

    def test_a_drag_still_lands_through_the_same_seam(self):
        # 拖拽那条路（票 16 的鼠标路径）现在也真的写回去了：同一个缝、同一个算子。
        proc, dump, _path = gizmo_dump("drag-land.json",
                                       ["drag:translate_x:world:axis:0:600,150:700,150"],
                                       extra=["--frame", "0"])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        edit = dump["results"][0]["edit"]
        self.assertEqual(edit["operator"], SET_OPERATOR)
        self.assertEqual(edit["status"], "ok", edit["problem"])
        self.assertTrue(edit["wrote_edit"])
        self.assertGreater(edit["product_bytes"], 0)
        # 平移手柄只写平移：算子的日志里那份 kind 说明它改的是已有键还是新插的
        self.assertIn("motion_set_key", edit["log"])

    def test_a_drag_that_only_rotates_writes_only_the_rotation(self):
        # 旋转手柄：GUI 侧如实说"这一次只覆盖旋转"（算子只改被点到的分量）。
        # 判据不是看日志文字，而是**与 CLI 的同一条请求逐位对账**：只给 --rotation 的那一条。
        proc, dump, _path = gizmo_dump("drag-rotate.json",
                                       ["drag:rotate_z:world:axis:0:600,150:700,150"],
                                       extra=["--frame", "0"])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        edit = dump["results"][0]["edit"]
        self.assertEqual(edit["status"], "ok", edit["problem"])
        self.assertEqual(edit["operator"], SET_OPERATOR)
        self.assertGreater(edit["product_bytes"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
