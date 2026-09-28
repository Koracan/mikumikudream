#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 19（② 键空间的旋转）：GUI 交给写回缝的**旋转**必须是键空间的值。

票 19 的硬要求（.scratch/gui-motion-editing/issues/19-ik-grab-editing-in-gui.md:16-26）问的是
「抓 IK 影响的骨并打键时，**写进去的到底是什么**」。本文件钉**② 那一半**（旋转）：

  修之前，GUI 在**两个入口**都把**解算空间**的合成旋转交给缝：
    * 入口 1 = keypose：src/gui/gizmo_session.cpp:1200 的 key_space.rotate；
    * 入口 2 = 拖拽种子：同文件 :702 的 drag_start_；
  两者写的都是 BonePose::rotate（skeleton_evaluator.h:50 = ik_rotate * anim_rotate * append_rotate），
  而 VMD 的旋转键里存的是**动画旋转**（同文件 :52「动画旋转（VMD 采样值）」）。
  修法 = **一个共用定义** key_space_rotation(pose) = pose.anim_rotate（:50 附近），两个入口都调它。

判据（期望值来源按「自证不算证据」排好）：
  * **期望值 = 装置自己的字节**：assets/fixtures/append-keys.vmd（票 39 造的 tracked 装置）里
    『回転付与子』帧 20 的那条键（付与親 帧 20 转 30°x 且平移 +0.5x，它自己转 45°y）；
  * **唯一允许的换算**：求值器采样时会对那条键做一次 **float32 归一化**
    （eval/motion_sampler.cpp:170/176/197/198 调 eval/math.cpp:23-28 的 quat_normalize）
    ⇒ 期望 = 用 float32 **逐步**模拟 quat_normalize(盘上的键)，**逐位**相等（差 0 ulp）。
    这条「盘上的键 vs 交出去的数」差 2 ulp 的事实写在 docs/build/qt-gui.md §20.3；
    **不许**用容差糊过去，也不许把它当「约等于」—— float32 的每一步都可复现。
  * **独立生产者交叉校验**：**另一个进程**（CLI motion_set_key）的算子日志行
    motion_edit.eval: ... anim_rotate=(...) -> (...) 报的是同一个数 ⇒ 断言 GUI 的数 == CLI 的数（逐位）。

反证（会失败的路）：把 :1200 / :702 换回 pose.rotate ⇒ 本文件当场红。
  实测（报告里有三次原始输出）：回転付与子 帧 20 上，合成值与键值差 **0.245** 量级，而键值本身差 0。

★ 本文件**不**钉「链节骨 + IK-on」那个情形：那是票 37 的，它已经把它变成**点名拒绝**（test_37_*.py）。
★ 平移那一半是票 38 的。本文件只**登记**实测（不判、不修）：
    keypose:移動付与子:20 今天交出去的是 translate=(0.25,0,0.25)，而盘上的键是 (0,0,0.25)
    —— 付与**平移**被烘进键里了（同一个形状的缺口，修法属于 38）。

跳过与红的分界（与 tests/test_13_gui_shell.py / test_16_selection.py **同一份定位实现**）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由里给全部候选路径与取回命令）；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * 装置缺 ⇒ **红**：append-keys 是 tracked 的，缺了说明仓库不完整，不是「跳过」。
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
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402 —— 同一个定位实现

TMP = os.path.join(ROOT, "build", "test-tmp", "t19-key-space")
GUI = os.path.join(ROOT, "build", "mmdm_gui.exe")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "append-keys.pmx")
MOTION = os.path.join(FIXTURES, "append-keys.vmd")

ROTATION_CHILD = "回転付与子"      # 判别锚：自有键 45°y、付与标记开（率 0.6）
CONTROL_BONE = "対照"             # 装置内部负控：与上面**逐键相同**、但没有付与标记
TRANSLATION_CHILD = "移動付与子"   # 平移支（票 38 的登记，本文件不判）
FRAME = 20
HANDLE_PROBE_PIXEL = "640,400"     # hit: 只用来问「这根骨的手柄在屏幕哪里」


# ---------------------------------------------------------------- 独立生产者 1：VMD 的字节


def vmd_bone_keys(path):
    """独立解析 VMD 骨段（15 名 + 4 帧 + 12 平移 + 16 旋转 + 64 插值 = 111 字节/条）。

    返回 {骨名: [(帧, (tx,ty,tz), (rx,ry,rz,rw)), ...]}。
    """
    with open(path, "rb") as handle:
        data = handle.read()
    count = struct.unpack_from("<I", data, 50)[0]
    offset = 54
    tracks = {}
    for _ in range(count):
        name = data[offset:offset + 15].split(b"\x00")[0].decode("cp932")
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translate = struct.unpack_from("<3f", data, offset + 19)
        rotate = struct.unpack_from("<4f", data, offset + 31)
        tracks.setdefault(name, []).append((frame, translate, rotate))
        offset += 111
    return tracks


def f32(value):
    """把一个数按 float32 舍入（dump 的 %.9g 能逐位往返 float32）。"""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def f32_normalize(quat):
    """按 eval/math.cpp:23-28 的**float32** 步骤逐步模拟 quat_normalize。

    不许用 float64 抄近路：这条路实测差 2 ulp，正是它解释了「盘上的键」与「交出去的数」的差。
    """
    x, y, z, w = quat
    total = f32(f32(f32(f32(x * x) + f32(y * y)) + f32(z * z)) + f32(w * w))
    norm = f32(math.sqrt(total))
    if norm <= 0.0:
        return (0.0, 0.0, 0.0, 0.0)
    inv = f32(1.0 / norm)
    return (f32(x * inv), f32(y * inv), f32(z * inv), f32(w * inv))


def same_f32(a, b):
    """float32 逐位比较（dump 里的数解析成 float64 之后要按 float32 收敛回去再比）。"""
    return all(f32(x) == f32(y) for x, y in zip(a, b))


def key_at(path, bone, frame):
    for entry in vmd_bone_keys(path).get(bone, []):
        if entry[0] == frame:
            return entry
    raise AssertionError("装置 %s 里 %s 没有帧 %d 的键" % (path, bone, frame))


def bone_index(name):
    """骨下标从 inspect（独立生产者）读 —— 不把装置里的骨序写死在测试里。"""
    proc = run_cli("inspect", "--model", MODEL)
    if proc.returncode != 0:
        raise AssertionError(proc.stdout + proc.stderr)
    line = inspect_bone_line(proc.stdout + proc.stderr, name)
    if line is None:
        raise AssertionError("inspect 里没有 %s 这一行" % name)
    return int(line.split("bone[", 1)[1].split("]", 1)[0])


# ---------------------------------------------------------------- 装置、环境、驱动


def require_fixture():
    """tracked 装置缺 ⇒ **红**（不是 skip）：它与 manifest.json 一起记账，缺了是仓库不完整。"""
    for path in (MODEL, MOTION):
        if not os.path.isfile(path):
            raise AssertionError(
                "缺 tracked 装置 %s（票 39 的 append-keys，由 build/mmdm.exe generate_fixtures 生成、"
                "在 assets/fixtures/manifest.json 里记账）；取回：cmd //c tools\\build.bat 再跑那条 generate_fixtures" % path)


def run_gui(*argv, **kwargs):
    """跑一次 mmdm_gui：把 <Qt>/bin 前置到 PATH（缺 exe/<Qt> ⇒ SkipTest，带全部候选与取回命令）。"""
    timeout = kwargs.pop("timeout", 600)
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def run_cli(*argv):
    """独立生产者：既有 CLI。缺 ⇒ skip（它不是本票的产物）。"""
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺 %s；补：cmd //c tools\\build.bat" % CLI)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600, cwd=ROOT)


def gizmo_dump(name, ops, extra=()):
    path = os.path.join(TMP, name)
    argv = ["--gizmo-dump", path, "--model", MODEL, "--motion", MOTION, "--frame", str(FRAME)]
    for op in ops:
        argv += ["--gizmo-op", op]
    argv += list(extra)
    proc = run_gui(*argv)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def ulp_distance(a, b):
    """同一个符号下两个 float32 之间隔了几个 ulp（这里只用于正分量与近 1 的量）。"""
    pa = struct.unpack("<i", struct.pack("<f", f32(a)))[0]
    pb = struct.unpack("<i", struct.pack("<f", f32(b)))[0]
    return abs(pa - pb)


def lines_of(text):
    """按换行拆（用 chr(10) 而不是字面量，免得源码里到处是转义）。"""
    return text.split(chr(10))


def inspect_bone_line(text, name):
    """从 inspect 的输出里挑出这根骨那一行（独立生产者，不是被测实现）。"""
    for line in lines_of(text):
        if "bone[" in line and ("'" + name + "'") in line:
            return line
    return None


def field_of(line, key):
    """从 ... key=value ... 里取 value（到下一个空格为止）。"""
    if line is None or key not in line:
        return None
    rest = line.split(key, 1)[1]
    return rest.split(" ", 1)[0]


# ---------------------------------------------------------------- ① 装置形状（不然锚是空转）


class FixtureShapeTest(unittest.TestCase):
    """判别锚与负控必须只差**付与标记**这一位 —— 这条不是形式主义：

    如果判别锚不是付与子，那么修与不修写出来是同一个数（本文件就成了空转）。
    """

    def test_the_discriminating_bone_really_is_an_append_child(self):
        """付与标记与比率从 inspect（独立生产者）读，不从被测实现读。"""
        require_fixture()
        proc = run_cli("inspect", "--model", MODEL)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        text = proc.stdout + proc.stderr
        line = inspect_bone_line(text, ROTATION_CHILD)
        self.assertIsNotNone(line, "inspect 没有报 %s 那一行 | %s" % (ROTATION_CHILD, text))
        parent = field_of(line, "append_parent=")
        ratio = field_of(line, "append_ratio=")
        self.assertEqual(parent, "1", "判别锚的付与親应当是 #1（读到 %s）" % parent)
        self.assertAlmostEqual(float(ratio), 0.6, places=6, msg=line)
        control = inspect_bone_line(text, CONTROL_BONE)
        self.assertIsNotNone(control, "inspect 没有报 %s 那一行 | %s" % (CONTROL_BONE, text))
        self.assertEqual(field_of(control, "append_parent="), "-1", "负控不该有付与親：%s" % control)

    def test_the_two_bones_have_identical_own_keys(self):
        """判别锚与负控的**自有键逐位相同** ⇒ 两者写出的数不同只可能来自付与位。"""
        require_fixture()
        child = key_at(MOTION, ROTATION_CHILD, FRAME)[2]
        control = key_at(MOTION, CONTROL_BONE, FRAME)[2]
        self.assertEqual(child, control, "%s 与 %s 的自有键不同 ⇒ 这一对不是控制" % (ROTATION_CHILD, CONTROL_BONE))
        self.assertNotAlmostEqual(child[1], 0.0, places=3, msg="判别锚的自有键是单位四元数 ⇒ 没有判别力")


# ---------------------------------------------------------------- ② 采样器的 float32 归一化（披露）


class SamplerNormalizationTest(unittest.TestCase):
    """采样器对键做了一次 **float32** 归一化（eval/motion_sampler.cpp:170/176/197/198 →
    eval/math.cpp:23-28）⇒ 「GUI 交出去 == 盘上的键」这句话**不许**写成逐位相等，差 2 ulp。

    对照 + 反空转：double 归一化会**原样**返回盘上的键（差 0 ulp），只有按 float32 逐步模拟才动 2 ulp。
    """

    def test_double_normalization_is_the_control_and_float32_steps_move_two_ulps(self):
        require_fixture()
        raw = key_at(MOTION, ROTATION_CHILD, FRAME)[2]
        norm = math.sqrt(sum(value * value for value in raw))
        as_double = tuple(value / norm for value in raw)
        self.assertEqual(tuple(f32(v) for v in as_double), raw, "对照组：double 归一化应当原样返回")
        stepped = f32_normalize(raw)
        self.assertNotEqual(stepped, raw, "float32 逐步模拟没有差别 ⇒ 这条披露不成立（反空转）")
        ulps = [ulp_distance(a, b) for a, b in zip(stepped, raw)]
        self.assertEqual(max(ulps), 2, "实测差 2 ulp；读到 %s" % ulps)


# ---------------------------------------------------------------- ③ 入口 1：keypose


class KeyPoseEntranceTest(unittest.TestCase):
    """入口 1：keypose（「把这一帧看见的姿态写成键」）交出去的旋转。"""

    @classmethod
    def setUpClass(cls):
        require_fixture()
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump = gizmo_dump("keypose.json", ["keypose:%s:%d" % (ROTATION_CHILD, FRAME),
                                      "keypose:%s:%d" % (CONTROL_BONE, FRAME)])
        cls.text = text_of(cls.proc)

    def result_at(self, index):
        self.assertIsNotNone(self.dump, "没有产物 | " + self.text)
        return self.dump["results"][index]

    def test_keypose_hands_the_bones_own_key_to_the_seam(self):
        """期望值 = 盘上的键 + 采样器那一次 float32 归一化（逐位，不设容差）。"""
        result = self.result_at(0)
        self.assertTrue(result["ok"], self.text)
        self.assertEqual(result["bone_name"], ROTATION_CHILD)
        expected = f32_normalize(key_at(MOTION, ROTATION_CHILD, FRAME)[2])
        self.assertTrue(same_f32(result["transform"]["rotate"], expected),
                        "交出去的旋转不是这根骨自己的键 | 交出去 = %s | 期望 = %s | %s"
                        % (result["transform"]["rotate"], list(expected), self.text))
        self.assertTrue(same_f32(result["edit_request"]["transform"]["rotate"], expected), self.text)

    def test_the_handed_value_is_within_two_ulps_of_the_key_on_disk(self):
        """正向证据：差**只有**那一次 float32 归一化。

        付与/IK 的合成值离键值有 0.245 量级（实测，见报告），所以 2 ulp 这条线把两者分得干干净净。
        """
        written = self.result_at(0)["transform"]["rotate"]
        raw = key_at(MOTION, ROTATION_CHILD, FRAME)[2]
        ulps = [ulp_distance(a, b) for a, b in zip(written, raw)]
        self.assertLessEqual(max(ulps), 2, "每一分量都必须 <= 2 ulp（实测 2），读到 %s | %s" % (ulps, self.text))

    def test_the_control_bone_is_untouched_by_this_fix(self):
        """装置内部负控（自有键逐位相同、没有付与标记）：这条**修复前后都绿**。

        它不是判据，它是**控制**：它证明判别锚的差来自付与位，而不是来自别的什么。
        """
        result = self.result_at(1)
        self.assertTrue(result["ok"], self.text)
        expected = f32_normalize(key_at(MOTION, CONTROL_BONE, FRAME)[2])
        self.assertTrue(same_f32(result["transform"]["rotate"], expected), self.text)

    def test_the_cli_operator_reports_the_same_number(self):
        """独立生产者：**另一个进程**（CLI motion_set_key）的算子日志报的旧值必须逐位相同。"""
        out = os.path.join(TMP, "cross.vmd")
        proc = run_cli("motion_set_key", "--model", MODEL, "--motion", MOTION, "--output", out,
                       "--bone", ROTATION_CHILD, "--frame", str(FRAME), "--rotation", "0,0,0,1")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        text = proc.stdout + proc.stderr
        marker = "anim_rotate=("
        self.assertIn(marker, text, "算子没有报 anim_rotate | " + text)
        start = text.index(marker) + len(marker)
        reported = tuple(float(value) for value in text[start:text.index(")", start)].split(","))
        self.assertTrue(same_f32(reported, self.result_at(0)["transform"]["rotate"]),
                        "GUI 的数与 CLI 算子报的数不是同一个 | GUI = %s | CLI = %s"
                        % (self.result_at(0)["transform"]["rotate"], list(reported)))


# ---------------------------------------------------------------- ④ 入口 2：拖拽种子


class DragSeedEntranceTest(unittest.TestCase):
    """入口 2：拖拽种子（drag.start）—— 缝交出去的旋转由它合成，所以它也必须是键空间。

    像素不手算：先 hit: 问一次「这根骨的手柄在屏幕哪里」，再拿它去 grab:（同一个会话、同一台相机）。
    """

    @classmethod
    def setUpClass(cls):
        require_fixture()
        os.makedirs(TMP, exist_ok=True)
        index = bone_index(ROTATION_CHILD)
        probe, probe_dump = gizmo_dump("drag-probe.json", ["select:%d" % index,
                                                          "hit:rotate:" + HANDLE_PROBE_PIXEL])
        cls.probe_text = text_of(probe)
        if probe.returncode != 0 or probe_dump is None:
            raise AssertionError(cls.probe_text)
        pivot = probe_dump["results"][-1]["handle_hit"]["pivot_screen"]
        px, py = int(round(pivot[0])), int(round(pivot[1]))
        ops = ["select:%d" % index,
               "grab:rotate:world:axis:0:%d,%d:%d,%d" % (px, py, px + 100, py)]
        cls.proc, cls.dump = gizmo_dump("drag.json", ops)
        cls.text = text_of(cls.proc)

    def test_the_drag_seed_is_the_bones_own_key(self):
        """拖拽种子（交给缝的那组数的起点）必须是这根骨自己的键，不是合成值。"""
        self.assertIsNotNone(self.dump, self.text)
        result = self.dump["results"][-1]
        self.assertEqual(result["kind"], "grab")   # op 名是 grab:（按下 -> 抓手柄 -> 拖 -> 写回同一条链）
        self.assertTrue(result["ok"], self.text)
        self.assertTrue(result["edit_request"]["has_rotation"], self.text)
        expected = f32_normalize(key_at(MOTION, ROTATION_CHILD, FRAME)[2])
        self.assertTrue(same_f32(result["drag"]["start"]["rotate"], expected),
                        "拖拽种子不是键空间的数 | 种子 = %s | 期望 = %s | %s"
                        % (result["drag"]["start"]["rotate"], list(expected), self.text))

    def test_the_gizmo_was_actually_grabbed(self):
        """反空转：这一拖真的抓住了手柄、真的转了（不然「种子对」是空话）。"""
        self.assertIsNotNone(self.dump, self.text)
        result = self.dump["results"][-1]
        self.assertNotEqual(result["amount"], 0.0, self.text)
        self.assertNotEqual(result["bone_name"], "", self.text)


if __name__ == "__main__":
    unittest.main()
