#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 09（.scratch/gui-wiring/issues/09-physics-in-the-window.md）：
**物理真的跑起来**（预览窗口 + 导出烘焙 VMD）。

病根（票面 §为什么，原始数字在那一票里）：src/gui/app_session.cpp 把会话 profile 钉成常数 "none"
⇒ 窗口会话**没有物理步进器**（预览纯 FK/IK），导出那一段又写着"会话 profile 是 none ⇒ --physics off"
⇒ 产物忠实再现了一个**没有物理的会话**（用户看到的正是"预览与导出几乎无物理，只有发梢轻微晃动"）。
引擎没坏（同一模型 + 同一动作下 physics on/off 的两份产物有 18586 个位置键不同）——是**接线**。

本文件钉六件事（每条都有会失败的路径）：

  ① **预览真的在动**（真资产 miku + lamb-long；区间 0..REAL_FRAME）：窗口**默认**（**不给** --profile）
     的会话与 "--profile none" 的会话，在**同一帧、同一批骨**上的世界矩阵必须有**可测的差别** ——
     哪根骨、哪一帧、多少 MMD 单位、多少倍余量都印出来（阈值 = 本文件实测值 REAL_MIN_UNITS，
     余量 REAL_MIN_MARGIN）。
  ② **导出 = 跑过物理的那一份**：默认会话导出的 VMD 与 CLI
     "bake --physics on --profile stable --substeps 2" 在同一批输入上**逐字节相同**，且与
     "--physics off" 那一份**逐字节不同**（两条 sha256 都由 Python 自己算，不听自报）。
  ③ **开关看得见**：View → 物理预览（mmdm_action_view_physics）触发一次**真的**换掉会话的 profile
     （[PHYSICS] 行与 state= 的 profile= / physics= 两格都跟着变，状态栏那一行与「关于」里写着
     当前状态）；工程文件那条路也能切（走 TimelineRequest::profile_override 那条**同一条**装载路径）。
  ④ **忠实性**：窗口里那一帧的每骨世界矩阵（--window-op dump-bones:<path>）与**导出产物**在
     **同一帧、同一批骨**上逐位相同 —— 产物用 CLI 以纯 FK 求值（烘焙的契约就是"塌陷成纯 FK"）。
  ⑤ 失败路径：没有会话就切物理 / 未知 profile 名 / 物理开但 profile 不存在 / 没有会话就 dump-bones
     ⇒ **点名 + rc 非零 + 不留半个产物**。
  ⑥ 契约：动作清单只**增**（15 项）/ key widgets 13/13 一个字没动 / 每条 trigger 恰好一行。

★ 反证（**真做**：改源码 → 重建 → 红 → 还原 → 重建 → 绿；两条共用下面**同一个**判据函数）★
  **A** 把会话默认（kAppSessionProfileDefault）改回 "none" ⇒ ①与②**同时**红 —— 因为本文件的两条
      头号判据都跑在**默认**会话上（assert_preview_physics_runs() / assert_export_is_the_physics_one()）。
  **B** 让导出忽略会话 profile（永远 --physics off）⇒ ② 红（逐字节对账那一条）。
  两条反证的原始输出记在票面 Comments。

★ 判据的期望值从哪来 ★
  * ①的量级**来自本文件实测**（REAL_FRAME / REAL_MIN_UNITS 那一段写着测量命令与数字）；
  * ②的期望 sha256 **不是**被测实现自己说的：是**同一个 exe 的 CLI** 那条命令写出来的另一份产物；
  * ④的期望值来自**导出产物**（CLI 以纯 FK 求值）—— 两条出口（窗口那条 / CLI 那条）互相作证。

跳过与红的分界（与票 13/59/60/63 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由与候选路径由 test_13_gui_shell 给）；
  * 真资产（.dsh/tda/miku.pmx + .dsh/lamb/lamb-long.vmd）走 require_miku() / require_lamb()：
    **缺了 ⇒ 红**（不 skip），红里带 bowlroll 取回命令与全部候选（ground_truth.py 的唯一实现）。
"""
import hashlib
import json
import shutil
import math
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 探针的跑法与解析**只有一份**（票 59 的实现；票 09 给它加了 profile= 参数）：本文件借它，不抄第二份。
from test_59_window_wiring import run_probe, run_raw, text_of, steps, one_step  # noqa: E402
# GUI exe / <Qt>/bin 的定位与 skip-vs-红 的判据**只有一份**（票 13 的实现）。
from test_13_gui_shell import gui_environment  # noqa: E402
import ground_truth as gt  # noqa: E402

# ---- 夹具（随仓库走；缺了是 repo 坏了 ⇒ 红）----
FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_END = 40

# ---- 会话默认（与实现里的 kAppSessionProfileDefault 同一个值；本文件**自己写一份**）----
DEFAULT_PROFILE = "stable"

# ---- ★ 本文件实测的量（哪根骨、哪一帧、多少 MMD 单位、多少倍余量）★ ----
# 复现命令（原始输出见票面 Comments）：
#   mmdm_gui.exe --window-probe --window-op open-model:<miku> --window-op open-motion:<lamb> \
#                --window-op frame:REAL_FRAME --window-op dump-bones:<on.jsonl>       （不给 --profile）
#   mmdm_gui.exe --window-probe --profile none --window-op ...（同上）                  （物理关）
# 量的定义：同一根骨的世界矩阵**平移**那一格的欧氏距离（MMD 单位；平移在 m[3]/m[7]/m[11]）。
REAL_FRAME = 120            # 真资产的对比帧（0..REAL_FRAME 这一段；物理从第 1 帧起积累）
# ★ 实测（miku + lamb-long，第 120 帧，206 根骨）：最大平移差 **224.392275 MMD 单位** @ しっぽ１０(#163)，
#   对应旋转差 **166.724610 度**；平移差 > 1.0 单位的骨有 **37 根**（次大 しっぽ１１ 222.38）。
#   阈值取 1.0 单位（MMD 的 1 单位 ≈ 8 cm：这是肉眼可见的量级）⇒ 余量 **224.4 倍**；
#   "有多少根骨在动"的下限取 10 根（实测 37 ⇒ 3.7 倍余量）。
REAL_MIN_UNITS = 1.0        # 阈值：同一帧同一批骨里**最大**那根骨的平移差要超过它（MMD 单位）
REAL_MIN_MARGIN = 3.0       # 余量：实测的最大差 / 阈值 不许低于它
REAL_MIN_BONES = 10         # 平移差超过阈值的骨数下限（"同一批骨"是**一批**，不是碰巧一根）
FIXTURE_FRAME = 20          # 夹具（单摆）的对比帧：物理从帧 1 起就在动（票 06 实测峰值在帧 7）
# ★ 实测（single-joint-pendulum，第 20 帧，4 根骨）：最大平移差 **1.112921 MMD 单位** @ 先端(#3)，
#   对应旋转差 **81.693364 度**；平移差 > 0.2 单位的骨有 2 根（次大 棒 0.5612；支点/全ての親 是 0）。
#   阈值取 0.2 单位 ⇒ 余量 **5.6 倍**；骨数下限取 1 根（实测 2 ⇒ 2 倍余量）。
FIXTURE_MIN_UNITS = 0.2     # 夹具的阈值（单摆量级是 1 MMD 单位这一档）
FIXTURE_MIN_MARGIN = 3.0
FIXTURE_MIN_BONES = 1
# 忠实性 (b) 的容差：产物那一层要经 VMD 的 **float32 键**往返（四元数 + 平移），所以从键重建出来的
# 世界矩阵与直接求值差一两个 ulp（实测见 [T65] 忠实性(b) 那一行）。这不是"接线漂了"，是编码的性质；
# 而 (a) 那一层（窗口 vs bake --ground-truth）是**逐字节**判的，没有容差。
PRODUCT_ENCODING_TOLERANCE = 1e-5

TMP = "build/test-tmp/t65-physics-in-the-window"     # 交给 exe 的路径一律**仓库相对**（日志纪律）
TMP_ABS = os.path.join(ROOT, TMP)

PHYSICS_LINE = re.compile(
    r"^\[PHYSICS\] window op (?P<index>\d+) has_session=(?P<has_session>[01]) profile=(?P<profile>\S+) "
    r"origin=(?P<origin>\S+) substeps=(?P<substeps>\d+) step_seconds=(?P<step_seconds>\S+) "
    r"stepper=(?P<stepper>[01]) advanced=(?P<advanced>[01]) frame=(?P<frame>-?\d+) bones=(?P<bones>\d+) "
    r"world_sha256=(?P<world_sha256>\S+) bone_sha256=(?P<bone_sha256>\S+) "
    r"pose_sha256=(?P<pose_sha256>\S+) vertex_sha256=(?P<vertex_sha256>\S+)$")
STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
PARAMS = re.compile(r"参数：(?P<params>.*?)）；")
SHA256 = re.compile(r"^[0-9a-f]{64}$")

# ---------------------------------------------------------------- 小工具
def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def work(name):
    """TMP 里的一个干净路径（仓库相对；交给 exe 的路径不许是绝对盘符）。"""
    os.makedirs(TMP_ABS, exist_ok=True)
    path = os.path.join(TMP_ABS, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    return TMP + "/" + name


def sha256_of(relative):
    with open(absolute(relative), "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def repo_relative(path):
    """交给 exe 的路径尽量是**仓库相对**的（跨盘符时原样用绝对路径）。"""
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:
        return path.replace(os.sep, "/")


def cli_exe():
    """同一个构建目录里的 CLI（与 GUI **同一个 exe 目录**：算子注册表是同一份）。"""
    return os.path.join(os.path.dirname(gui_environment().exe), "mmdm.exe")


def run_cli(*argv, **kwargs):
    """跑同一个构建目录里的那个 exe（形状与 test_63 的 run_cli 同一份：<Qt>/bin 前置 + offscreen）。"""
    timeout = kwargs.pop("timeout", 1800)
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([cli_exe(), *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env, cwd=ROOT)


def physics_lines(proc):
    out = []
    for line in proc.stdout.splitlines():
        match = PHYSICS_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["index"] = int(fields["index"])
            out.append(fields)
    return out


def status_lines(proc):
    out = []
    for line in proc.stdout.splitlines():
        match = STATUS_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out.append(fields)
    return out


def last_physics(proc):
    lines = physics_lines(proc)
    return lines[-1] if lines else None


def params_text(step):
    match = PARAMS.search(step["message"])
    return None if match is None else match.group("params")


def read_bone_dump(relative, frame=None):
    """读 dump-bones 写出来的 JSONL（与 dump_bones --format json 同一批字段）。

    frame 非空 ⇒ 只收那一帧的样本（CLI 的 dump_bones 会把整个 0..end 都写出来：按帧过滤是**调用方**
    的事，这里不做任何"最后一帧覆盖前面"的静默取舍）。
    """
    rows = {}
    raw_lines = {}
    with open(absolute(relative), encoding="utf-8") as handle:
        for line in handle:
            text = line.rstrip("\n")
            if not text:
                continue
            record = json.loads(text)
            if frame is not None and int(record["frame"]) != frame:
                continue
            idx = int(record["idx"])
            rows[idx] = record
            raw_lines[idx] = text
    return rows, raw_lines


def translation_of(matrix):
    return (matrix[3], matrix[7], matrix[11])


def rotation_angle_deg(a, b):
    """两个行主序 4x4 的**旋转**部分之差（度）：trace(Ra^T Rb) -> 夹角。"""
    ra = ((a[0], a[1], a[2]), (a[4], a[5], a[6]), (a[8], a[9], a[10]))
    rb = ((b[0], b[1], b[2]), (b[4], b[5], b[6]), (b[8], b[9], b[10]))
    trace = sum(ra[i][j] * rb[i][j] for i in range(3) for j in range(3))
    cosine = max(-1.0, min(1.0, (trace - 1.0) / 2.0))
    return math.degrees(math.acos(cosine))


def bone_deltas(rows_a, rows_b):
    """同一批骨（按 idx 取交集）的平移差（MMD 单位）与旋转差（度），按平移差降序。"""
    out = []
    for idx in sorted(set(rows_a) & set(rows_b)):
        a = rows_a[idx]["m"]
        b = rows_b[idx]["m"]
        pa, pb = translation_of(a), translation_of(b)
        units = math.sqrt(sum((pa[k] - pb[k]) ** 2 for k in range(3)))
        out.append({"idx": idx, "name": rows_a[idx]["bone"], "frame": rows_a[idx]["frame"],
                    "units": units, "degrees": rotation_angle_deg(a, b)})
    out.sort(key=lambda entry: entry["units"], reverse=True)
    return out


# ---------------------------------------------------------------- ★ 两条头号判据（正控与反证共用）★
def assert_preview_physics_runs(test, on_proc, off_proc, frame, min_units, min_margin, min_bones, dump_on,
                                dump_off):
    """★ 判据 ①（反证 A 的落点之一）★：窗口**默认**的会话在**预览**里真的跑物理。

    它一次判五件事（每一件都是一个独立断言，红在哪一件一眼看得见）：
      (1) 默认会话（不给 --profile）的 [PHYSICS]：profile=stable / stepper=1 / 帧号对得上；
      (2) 物理关那一份：profile=none / stepper=0；
      (3) **同一帧**的骨指纹（world_sha256）必须不同 —— "同一批骨真的动了"；
      (4) **同一帧同一批骨**的平移差有一个**超过阈值**的最大值（并给出余量倍数）；
      (4b) 超过阈值的骨数不少于 min_bones（"同一批骨"是**一批**，不是碰巧一根）；
      (5) 要上传的那批字节（蒙皮顶点指纹）也不同 —— 另一种形状的判据（指纹 vs 骨级数值）。

    返回实测的那个 measurement（调用方用它判余量 / 打印数字）。
    """
    on = last_physics(on_proc)
    off = last_physics(off_proc)
    blob = "ON:\n%s\nOFF:\n%s" % (text_of(on_proc), text_of(off_proc))
    test.assertIsNotNone(on, "默认那一跑没有 [PHYSICS] 行（探针没把物理状态交出来）：\n%s" % blob)
    test.assertIsNotNone(off, blob)
    test.assertEqual(on_proc.returncode, 0, blob)
    test.assertEqual(off_proc.returncode, 0, blob)
    # (1) / (2)：会话的 profile 与"有没有步进器"
    test.assertEqual(on["profile"], DEFAULT_PROFILE,
                     "窗口**默认**的会话 profile 不是 %r（默认跑物理那条要求）：%s"
                     % (DEFAULT_PROFILE, on["raw"]))
    test.assertEqual(on["stepper"], "1",
                     "默认会话没有物理步进器（profile=%s）：%s" % (on["profile"], on["raw"]))
    test.assertNotEqual(on["origin"], "-", "默认会话没有把 profile 的来源交出来：%s" % on["raw"])
    test.assertEqual(off["profile"], "none", off["raw"])
    test.assertEqual(off["stepper"], "0", "profile=none 的会话不该有步进器：%s" % off["raw"])
    test.assertEqual(int(on["frame"]), frame, on["raw"])
    test.assertEqual(int(off["frame"]), frame, off["raw"])
    # (3)：同一帧的骨指纹不同（"同一批骨真的动了"）
    test.assertNotEqual(on["world_sha256"], off["world_sha256"],
                        "物理开与关在**同一帧**的骨指纹一模一样 ⇒ 物理没有进到求值结果里：%s vs %s"
                        % (on["raw"], off["raw"]))
    test.assertNotEqual(on["bone_sha256"], off["bone_sha256"], "%s vs %s" % (on["raw"], off["raw"]))
    # (4)：同一帧同一批骨的**平移差**（MMD 单位）与余量
    rows_on, _ = read_bone_dump(dump_on)
    rows_off, _ = read_bone_dump(dump_off)
    test.assertTrue(rows_on, "骨骼出口没有写出任何骨：%s" % dump_on)
    test.assertEqual(set(rows_on), set(rows_off), "两次 dump 的骨集合不同（同一批骨那条要求）")
    test.assertEqual(len(rows_on), int(on["bones"]), "dump 里的骨数与 [PHYSICS] 报的不一致")
    deltas = bone_deltas(rows_on, rows_off)
    worst = deltas[0]
    moved = [entry for entry in deltas if entry["units"] > min_units]
    margin = worst["units"] / min_units if min_units > 0 else float("inf")
    print("[T65] 预览（第 %d 帧，%d 根骨）：最大平移差 %.6f MMD 单位 @ %s(#%d)，对应旋转差 %.6f 度；"
          "平移差 > %.3f 单位的骨 %d 根；阈值 %.3f ⇒ 余量 %.1f 倍"
          % (frame, len(deltas), worst["units"], worst["name"], worst["idx"], worst["degrees"],
             min_units, len(moved), min_units, margin))
    test.assertGreater(worst["units"], min_units,
                       "物理开与关在**同一帧同一批骨**上的最大平移差只有 %.6f MMD 单位（阈值 %.3f）"
                       "—— 物理没有真的动到可见的量级：%s" % (worst["units"], min_units, blob))
    test.assertGreaterEqual(len(moved), min_bones,
                            "平移差超过阈值（%.3f MMD 单位）的骨只有 %d 根（要求 >= %d 根）—— "
                            "这不是「一批骨在动」：%s"
                            % (min_units, len(moved), min_bones, blob))
    test.assertGreaterEqual(margin, min_margin,
                            "余量只有 %.2f 倍（要求 >= %.1f 倍）：实测最大差 %.6f @ %s(#%d)，阈值 %.3f"
                            % (margin, min_margin, worst["units"], worst["name"], worst["idx"],
                               min_units))
    # (5)：要上传的那批字节（蒙皮顶点指纹）也不同 —— 指纹只能判"变了"，所以它是 (4) 的补充，不是替身
    step_on = one_step(on_proc, 2)
    step_off = one_step(off_proc, 2)
    test.assertNotEqual(step_on["upload"], step_off["upload"],
                        "物理开与关要上传的那批字节（蒙皮顶点）逐字节相同 ⇒ 画面根本不会变：\n%s" % blob)
    return {"worst": worst, "deltas": deltas, "moved": moved, "margin": margin, "on": on, "off": off}


def assert_export_is_the_physics_one(test, gui_proc, product, cli_on_product, cli_off_product, note=""):
    """★ 判据 ②（反证 A 与 B 的落点）★：导出的就是**跑过物理的那一份**。

    三件事，缺一不可：
      (1) GUI 产物与 CLI "bake --physics on --profile stable --substeps 2" 的产物**逐字节相同**；
      (2) 它与 CLI "--physics off" 那一份**逐字节不同**；
      (3) 结论里交给算子的参数**点名**了会话的 profile / substeps（physics='on' profile='stable'
          substeps='2'）。

    返回 GUI 产物的 sha256。
    """
    blob = text_of(gui_proc)
    test.assertEqual(gui_proc.returncode, 0, blob)
    step = steps(gui_proc)[-1]
    test.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
    test.assertEqual(step["command"], "export_baked_vmd", step["raw"])
    test.assertTrue(os.path.isfile(absolute(product)), "产物不在盘上：%s\n%s" % (product, blob))
    test.assertTrue(os.path.isfile(absolute(cli_on_product)),
                    "CLI 的物理-on 产物不在盘上：%s" % cli_on_product)
    test.assertTrue(os.path.isfile(absolute(cli_off_product)),
                    "CLI 的物理-off 产物不在盘上：%s" % cli_off_product)
    gui_sha = sha256_of(product)
    on_sha = sha256_of(cli_on_product)
    off_sha = sha256_of(cli_off_product)
    params = params_text(step) or ""
    for expected in ("physics='on'", "profile='stable'", "substeps='2'"):
        test.assertIn(expected, params,
                      "交给算子的参数里没有 %s（导出必须按**会话的** profile/substeps 传参）：%s"
                      % (expected, params))
    test.assertEqual(gui_sha, on_sha,
                     "★ 头号判据 ★：GUI 产物与 CLI（--physics on --profile stable --substeps 2）的产物"
                     "**不是逐字节相同**：\n  GUI %s\n  CLI %s\n%s%s"
                     % (gui_sha, on_sha, note, blob))
    test.assertNotEqual(gui_sha, off_sha,
                        "GUI 产物与 CLI 的 **--physics off** 产物逐字节相同 ⇒ 导出的那份根本没跑物理：\n"
                        "  GUI %s\n  OFF %s\n%s" % (gui_sha, off_sha, note))
    test.assertRegex(gui_sha, SHA256)
    print("[T65] 导出：GUI %s == CLI(physics on, profile stable, substeps 2) %s；CLI(physics off) %s"
          % (gui_sha[:16], on_sha[:16], off_sha[:16]))
    return gui_sha

# ---------------------------------------------------------------- ① 真资产预览
class RealAssetPreviewTest(unittest.TestCase):
    """★ 票面第 1 条 ★：真资产（miku 206 根骨 + lamb-long 活末帧 7191）下，窗口**默认**的会话与
    "--profile none" 的会话在**同一帧同一批骨**上的求值结果必须有**可测**的差别。

    区间：0..REAL_FRAME 帧（物理从第 1 帧起积累；ADR-0009 起始帧内不推进）。这一条**不用**导出
    （那要 7191 帧的整段烘焙），用的是骨骼出口（--window-op dump-bones）—— 判的是**求值结果**本身。
    """

    @classmethod
    def setUpClass(cls):
        cls.model = repo_relative(gt.require_miku())
        cls.motion = repo_relative(gt.require_lamb())
        cls.dump_on = work("real/on.jsonl")
        cls.dump_off = work("real/off.jsonl")
        common = ["open-model:" + cls.model, "open-motion:" + cls.motion, "frame:%d" % REAL_FRAME]
        # ★ 默认那一跑**不给** --profile（profile=None）= 产品默认 —— 反证 A 就打在它上面 ★
        cls.on = run_probe(*(common + ["dump-bones:" + cls.dump_on]), profile=None, timeout=1800)
        cls.off = run_probe(*(common + ["dump-bones:" + cls.dump_off]), profile="none", timeout=1800)
        cls.blob = "ON:\n%s\nOFF:\n%s" % (text_of(cls.on), text_of(cls.off))

    def test_the_default_session_really_runs_physics(self):
        """① 的完整判据（反证 A 红在这里）：profile / 步进器 / 同一帧的骨指纹 / 平移差 / 上传字节。"""
        assert_preview_physics_runs(self, self.on, self.off, REAL_FRAME, REAL_MIN_UNITS,
                                    REAL_MIN_MARGIN, REAL_MIN_BONES, self.dump_on, self.dump_off)

    def test_the_bone_level_difference_has_the_claimed_margin(self):
        """同一条判据，再钉一次**余量**（阈值不许贴着实测值；实测数字原样打出来）。"""
        measurement = assert_preview_physics_runs(self, self.on, self.off, REAL_FRAME, REAL_MIN_UNITS,
                                                  REAL_MIN_MARGIN, REAL_MIN_BONES, self.dump_on,
                                                  self.dump_off)
        worst = measurement["worst"]
        self.assertGreater(worst["units"] / REAL_MIN_UNITS, REAL_MIN_MARGIN,
                           "%s(#%d) 第 %d 帧的平移差 %.6f MMD 单位对阈值 %.3f 的余量不够：%s"
                           % (worst["name"], worst["idx"], worst["frame"], worst["units"],
                              REAL_MIN_UNITS, self.blob))


class FixturePreviewTest(unittest.TestCase):
    """同一判据的**另一种规模**（夹具单摆：差异量级是 1 MMD 单位这一档）—— 盲区：大模型上的量级
    不能替小模型说话；两条一起判，阈值各自取自各自那一段的实测。"""

    @classmethod
    def setUpClass(cls):
        cls.dump_on = work("fixture/on.jsonl")
        cls.dump_off = work("fixture/off.jsonl")
        common = ["open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                  "frame:%d" % FIXTURE_FRAME]
        cls.on = run_probe(*(common + ["dump-bones:" + cls.dump_on]), profile=None)
        cls.off = run_probe(*(common + ["dump-bones:" + cls.dump_off]), profile="none")
        cls.blob = "ON:\n%s\nOFF:\n%s" % (text_of(cls.on), text_of(cls.off))

    def test_the_fixture_default_session_really_runs_physics_too(self):
        assert_preview_physics_runs(self, self.on, self.off, FIXTURE_FRAME, FIXTURE_MIN_UNITS,
                                    FIXTURE_MIN_MARGIN, FIXTURE_MIN_BONES, self.dump_on, self.dump_off)


# ---------------------------------------------------------------- ② 导出 = 物理那一份
class ExportIsThePhysicsOneTest(unittest.TestCase):
    """★ 票面第 2 条 ★：默认会话导出的 VMD 与 CLI
    "bake --physics on --profile stable --substeps 2" 逐字节相同，且与 physics off 那份逐字节不同。

    为什么用夹具（single-joint-pendulum，0..40）：这一条判的是**参数映射 + 字节搬运**（同一批输入、
    同一条算子）。真资产上"物理真的在跑"由上面两条预览判据（骨级数值）判着 —— 那一段的整段烘焙是
    分钟级，而它判的是同一件事。区间与实测耗时写在票面 Comments。
    """

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP_ABS, exist_ok=True)
        cls.product_on = work("export/on.vmd")
        cls.product_off = work("export/off.vmd")
        cls.cli_on_dir = TMP + "/export-cli-on"
        cls.cli_off_dir = TMP + "/export-cli-off"
        cls.cli_on = cls.cli_on_dir + "/single-joint-pendulum_baked.vmd"
        cls.cli_off = cls.cli_off_dir + "/single-joint-pendulum_baked.vmd"
        ops = ["open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION]
        cls.gui_on = run_probe(*(ops + ["export-baked-vmd:" + cls.product_on]), profile=None)
        cls.gui_off = run_probe(*(ops + ["export-baked-vmd:" + cls.product_off]), profile="none")
        cls.knife = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                            "--output-dir", cls.cli_on_dir, "--start", "0", "--end", str(FIXTURE_END),
                            "--physics", "on", "--profile", DEFAULT_PROFILE, "--substeps", "2")
        cls.knife_off = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                                "--output-dir", cls.cli_off_dir, "--start", "0", "--end",
                                str(FIXTURE_END), "--physics", "off")
        cls.note = ("\n  GUI : mmdm_gui.exe --window-probe --window-op open-model:%s --window-op "
                    "open-motion:%s \\\n                     --window-op export-baked-vmd:%s\n"
                    "  CLI : mmdm.exe bake --model %s --motion %s --output-dir %s --start 0 --end %d "
                    "--physics on --profile %s --substeps 2\n"
                    % (FIXTURE_MODEL, FIXTURE_MOTION, cls.product_on, FIXTURE_MODEL, FIXTURE_MOTION,
                       cls.cli_on_dir, FIXTURE_END, DEFAULT_PROFILE))
        cls.blob = text_of(cls.gui_on)

    def test_the_default_export_is_byte_identical_to_the_cli_physics_on_product(self):
        assert_export_is_the_physics_one(self, self.gui_on, self.product_on, self.cli_on,
                                         self.cli_off, note=self.note)

    def test_a_menu_click_goes_through_the_same_command(self):
        """同一个判据函数 + 菜单那一项（trigger:）那条路 —— 判的是"真的接上了"，不是"这个对象在"。"""
        product = work("export/menu.vmd")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_export_baked_vmd", profile=None,
                         env={"MMDM_FILE_DIALOG_ANSWERS": product})
        assert_export_is_the_physics_one(self, proc, product, self.cli_on, self.cli_off, note=self.note)

    def test_the_physics_off_branch_is_still_the_off_one(self):
        """对照臂："--profile none" 的会话仍然映射到 "--physics off"（票 05 立的映射**两侧**都在判）。"""
        self.assertEqual(self.knife_off.returncode, 0, text_of(self.knife_off))
        blob = text_of(self.gui_off)
        self.assertEqual(self.gui_off.returncode, 0, blob)
        self.assertEqual(sha256_of(self.product_off), sha256_of(self.cli_off),
                         "profile=none 的会话没有映射到 CLI 的 --physics off 那一份：\n%s" % blob)
        self.assertNotEqual(sha256_of(self.product_off), sha256_of(self.cli_on),
                            "physics off 那份居然与 physics on 相同（那这一条判据就空转了）")

# ---------------------------------------------------------------- ③ 开关看得见
class TheSwitchIsVisibleTest(unittest.TestCase):
    """★ 票面第 3 条 ★：View → 物理预览（mmdm_action_view_physics）能开/关物理预览，状态看得见。"""

    def test_the_view_item_really_switches_the_session_profile(self):
        """触发一次**真的**换掉会话的 profile：default(stable) -> none -> stable（[PHYSICS] + state=）。"""
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_view_physics", "trigger:mmdm_action_view_physics",
                         profile=None)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        listed = physics_lines(proc)   # 0=open-model 1=open-motion 2=trigger(关) 3=trigger(开)
        self.assertEqual(len(listed), 4, "四条 op 要有四条 [PHYSICS] 行：\n%s" % blob)
        self.assertEqual(listed[0]["profile"], DEFAULT_PROFILE, listed[0]["raw"])
        self.assertEqual(listed[0]["stepper"], "1", listed[0]["raw"])
        self.assertEqual(listed[2]["profile"], "none",
                         "触发「物理预览」之后会话没有换成 none（开关没接上会话？）：%s" % listed[2]["raw"])
        self.assertEqual(listed[2]["stepper"], "0", listed[2]["raw"])
        self.assertEqual(listed[3]["profile"], DEFAULT_PROFILE,
                         "再触发一次没有切回 %r：%s" % (DEFAULT_PROFILE, listed[3]["raw"]))
        self.assertEqual(listed[3]["stepper"], "1", listed[3]["raw"])
        # 结论里的状态与 [PHYSICS] 是同一份（state= 的 profile= / physics= 两格）
        off_step = one_step(proc, 2)
        self.assertEqual(off_step["state_fields"]["profile"], "none", off_step["raw"])
        self.assertEqual(off_step["state_fields"]["physics"], "off", off_step["raw"])
        self.assertIn("stable", off_step["message"], off_step["raw"])
        self.assertIn("none", off_step["message"], off_step["raw"])
        # 状态栏（活控件）里也看得见"现在跑不跑物理"
        statuses = status_lines(proc)
        self.assertEqual(len(statuses), 4, blob)
        self.assertIn("profile=none", statuses[2]["statusbar"], statuses[2]["raw"])
        self.assertIn("physics=off", statuses[2]["statusbar"], statuses[2]["raw"])
        self.assertIn("profile=%s" % DEFAULT_PROFILE, statuses[3]["statusbar"], statuses[3]["raw"])
        self.assertIn("physics=on", statuses[3]["statusbar"], statuses[3]["raw"])

    def test_the_about_box_shows_the_physics_state(self):
        """「关于」里写着当前物理状态（"不搞静默默认"的另一半：界面上看得见）。"""
        proc = run_probe("open-model:" + FIXTURE_MODEL, "trigger:mmdm_action_help_about",
                         "trigger:mmdm_action_view_physics", "trigger:mmdm_action_help_about",
                         profile=None)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        first = one_step(proc, 1)
        second = one_step(proc, 3)
        self.assertIn("物理预览", first["message"], first["raw"])
        self.assertIn("profile='%s'" % DEFAULT_PROFILE, first["message"], first["raw"])
        self.assertIn("physics=on", first["message"], first["raw"])
        self.assertIn("physics=off", second["message"], second["raw"])
        self.assertIn("profile='none'", second["message"], second["raw"])

    def test_the_project_session_can_be_switched_too(self):
        """工程文件那条路（会话选项记在文件里）也能切：走 TimelineRequest::profile_override 那**同一条**
        装载路径（票 09 在那条路上只加了这一个点名的覆盖口子；CLI 的互斥规则一个字没变）。"""
        project = work("project/session.project.json")
        save = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "save-project:" + project, profile="none")
        self.assertEqual(save.returncode, 0, text_of(save))
        proc = run_probe("open-project:" + project, "trigger:mmdm_action_view_physics")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        opened = one_step(proc, 0)
        self.assertEqual(opened["state_fields"]["from_project"], "1", opened["raw"])
        self.assertEqual(opened["state_fields"]["profile"], "none", opened["raw"])
        switched = one_step(proc, 1)
        self.assertEqual(switched["state_fields"]["profile"], DEFAULT_PROFILE, switched["raw"])
        self.assertEqual(switched["state_fields"]["physics"], "on", switched["raw"])
        self.assertEqual(switched["state_fields"]["from_project"], "1",
                         "切 profile 之后仍应是**从工程文件开的**那个会话：%s" % switched["raw"])
        self.assertEqual(last_physics(proc)["stepper"], "1", blob)

    def test_the_view_item_is_named_and_checkable(self):
        """菜单那一项在动作清单里、没有化石后缀；--smoke-test 的 13 条契约一个字没动。"""
        proc = run_probe("open-model:" + FIXTURE_MODEL)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        candidate = [line for line in proc.stdout.splitlines() if "mmdm_action_view_physics" in line]
        self.assertTrue(candidate, "动作清单里没有「物理预览」那一项：\n%s" % blob)
        match = ACTION_LINE.match(candidate[0].strip())
        self.assertIsNotNone(match, candidate[0])
        self.assertEqual(match.group("menu"), "mmdm_menu_view", match.group(0))
        self.assertEqual(match.group("command"), "toggle_physics", match.group(0))
        self.assertNotIn("（票", match.group("label"), match.group(0))
        # --smoke-test 的 13 条契约一个字都没动（新开关**不是**关键控件）
        smoke = run_raw("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        self.assertIn("key widgets=13/13", text_of(smoke))
        self.assertIn("menus=File,Edit,View,Help", text_of(smoke))

# ---------------------------------------------------------------- ④ 忠实性
class FaithfulnessTest(unittest.TestCase):
    """★ 票面第 4 条 ★：窗口里看见的那一帧与导出的那一帧，在**同一帧、同一批骨**上对得上。

    两条**独立**出口：① GUI 的骨骼出口（--window-op dump-bones：**这个会话的求值器**在那一帧的每骨世界
    矩阵）；② 导出那条路（bake --ground-truth：烘焙**真的求值过**并在产物里要复现的那一帧）。

    判据分两层（都印出实测数字）：
      (a) **字节级**：窗口的那一帧与 bake 求值的那一帧**逐字节相同**（两条出口共用同一批字段与同一份
          数值格式 —— dump_bones --format json）；
      (b) **产物那一层**：把导出产物当**纯 FK** 动作再求值一次（烘焙的契约 = 塌陷成纯 FK），同一帧的
          世界矩阵要落在**编码容差**里。为什么不是逐位：VMD 的键是 float32（四元数 + 平移），从键重建
          出来的世界矩阵与直接求值有一两个 ulp 的差（实测见 [T65] 那一行；这是编码的性质，不是接线）。
    """

    @classmethod
    def setUpClass(cls):
        cls.product = work("faithful/product.vmd")
        cls.window_dump = work("faithful/window.jsonl")
        cls.ground_truth = work("faithful/ground-truth.jsonl")
        cls.cli_dump = work("faithful/product-fk.jsonl")
        # ★ 物理**开**（profile=None = 产品默认）：这一条判的就是"跑过物理的那一帧"与"导出的那一帧"。
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                             "frame:%d" % FIXTURE_FRAME, "dump-bones:" + cls.window_dump,
                             "export-baked-vmd:" + cls.product, profile=None)
        cls.blob = text_of(cls.proc)
        # 同一条 CLI 算子（同一批输入）再跑一次，把**它求值的那一帧**交出来（--ground-truth）。
        cls.knife = run_cli("bake", "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                            "--output-dir", TMP + "/faithful-cli", "--start", "0", "--end",
                            str(FIXTURE_END), "--physics", "on", "--profile", DEFAULT_PROFILE,
                            "--substeps", "2", "--ground-truth", cls.ground_truth)
        # 产物那一层：把产物当**纯 FK** 动作再求值（dump_bones 不给 --profile = 空物理步进器）。
        cls.dump_result = run_cli("dump_bones", "--model", FIXTURE_MODEL, "--motion", cls.product,
                                  "--output", cls.cli_dump, "--start", "0", "--end",
                                  str(FIXTURE_END), "--format", "json")

    def test_the_window_dump_is_written_and_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        step = one_step(self.proc, 3)   # 0=open-model 1=open-motion 2=frame 3=dump-bones 4=export
        self.assertEqual(step["op"], "dump-bones:" + self.window_dump, step["raw"])
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(step["state_fields"]["physics"], "on", step["raw"])
        rows, _ = read_bone_dump(self.window_dump)
        self.assertEqual(len(rows), 4, "夹具是 4 根骨：%s" % self.blob)

    def test_the_window_frame_is_byte_identical_to_the_frame_the_bake_evaluated(self):
        """★ 判据 ④ (a) ★：同一帧、同一批骨，**逐字节**相同（窗口的求值结果 vs 烘焙求值的那一帧）。"""
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertEqual(self.knife.returncode, 0, text_of(self.knife))
        window, window_lines = read_bone_dump(self.window_dump)
        baked, baked_lines = read_bone_dump(self.ground_truth, FIXTURE_FRAME)
        self.assertTrue(baked, "bake --ground-truth 没写出那一帧：%s" % text_of(self.knife))
        self.assertEqual(sorted(window), sorted(baked), "同一批骨（下标集合）不同")
        mismatched = [idx for idx in sorted(window) if window_lines[idx] != baked_lines[idx]]
        self.assertEqual(mismatched, [],
                         "窗口里那一帧与烘焙求值的那一帧不是逐字节相同（同一帧 %d，骨 %s）：\n"
                         "  window %s\n  baked  %s"
                         % (FIXTURE_FRAME, mismatched,
                            window_lines.get(mismatched[0]) if mismatched else "",
                            baked_lines.get(mismatched[0]) if mismatched else ""))
        print("[T65] 忠实性(a)：第 %d 帧 %d 根骨，窗口（物理 on）与 bake --ground-truth **逐字节相同**"
              % (FIXTURE_FRAME, len(window)))

    def test_the_exported_product_reproduces_that_frame_within_the_encoding_tolerance(self):
        """★ 判据 ④ (b) ★：把**导出产物**当纯 FK 再求值，同一帧同一批骨要落在编码容差里。"""
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertEqual(self.dump_result.returncode, 0, text_of(self.dump_result))
        window, window_lines = read_bone_dump(self.window_dump)
        exported, exported_lines = read_bone_dump(self.cli_dump, FIXTURE_FRAME)
        self.assertTrue(exported, "CLI 从产物里没求值出任何骨：%s" % text_of(self.dump_result))
        self.assertEqual(sorted(window), sorted(exported),
                         "导出的产物在**同一帧**上没有这批骨（第 %d 帧）" % FIXTURE_FRAME)
        worst = (0.0, -1)
        for idx in sorted(window):
            for a, b in zip(window[idx]["m"], exported[idx]["m"]):
                delta = abs(float(a) - float(b))
                if delta > worst[0]:
                    worst = (delta, idx)
        print("[T65] 忠实性(b)：第 %d 帧的最大分量差 %.3e（骨 #%d）—— VMD 的键是 float32（四元数 + 平移），"
              "从键重建出来的世界矩阵与直接求值差一两个 ulp" % (FIXTURE_FRAME, worst[0], worst[1]))
        self.assertLess(worst[0], PRODUCT_ENCODING_TOLERANCE,
                        "产物再求值出来的那一帧与窗口那一帧差得太多（最大分量差 %.3e > %.1e，骨 #%d）：\n"
                        "  window %s\n  exported %s"
                        % (worst[0], PRODUCT_ENCODING_TOLERANCE, worst[1],
                           window_lines.get(worst[1], ""),
                           exported_lines.get(worst[1], "")))

    def test_the_cli_dump_is_the_same_encoding_as_the_window_dump(self):
        """两条出口的**序列化**也对得上（同一批字段 + 同一个数值格式）：帧号/骨名/下标/16 个数。"""
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertEqual(self.dump_result.returncode, 0, text_of(self.dump_result))
        window, _ = read_bone_dump(self.window_dump)
        exported, _ = read_bone_dump(self.cli_dump, FIXTURE_FRAME)
        for idx in sorted(window):
            if idx not in exported:
                continue
            self.assertEqual(exported[idx]["bone"], window[idx]["bone"], "骨名不同：idx=%d" % idx)
            self.assertEqual(len(exported[idx]["m"]), 16, "世界矩阵不是 16 个数：idx=%d" % idx)


# ---------------------------------------------------------------- ⑤ 失败路径
class FailurePathsTest(unittest.TestCase):
    """★ 票面第 5 条 ★：每条失败路径都要**点名 + rc 非零 + 不留半个产物**。"""

    def test_switching_physics_without_a_session_is_refused_by_name(self):
        proc = run_probe("trigger:mmdm_action_view_physics")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "没有会话就切物理居然绿了：\n%s" % blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"), step["raw"])
        self.assertEqual(step["command"], "toggle_physics", step["raw"])
        self.assertIn("还没有会话", step["message"], step["raw"])
        self.assertEqual(step["state_fields"]["has_session"], "0", step["raw"])
        self.assertEqual(step["log_delta"], "1", "拒绝也要恰好一行命令日志：%s" % step["raw"])

    def test_an_unknown_profile_name_is_refused_by_name(self):
        """名字找不到文件（又不是文档化的那几个）⇒ **点名拒绝**（打错字不许静默退回内置默认）。"""
        proc = run_raw("--window-probe", "--profile", "does-not-exist-yet",
                       "--window-op", "open-model:" + FIXTURE_MODEL)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("does-not-exist-yet", blob, blob)
        self.assertIn("profiles", blob, blob)
        self.assertIn("stable", blob, blob)
        self.assertIn("none", blob, blob)
        self.assertNotIn("[STEP]", blob, "解析期就拒绝了 ⇒ 一个会话都不该建起来：\n%s" % blob)

    def test_a_profile_path_that_does_not_exist_is_refused_at_parse_time(self):
        """--profile 指一个不存在的 .json（带路径分隔符 ⇒ 按路径处理）⇒ 解析期就点名拒绝。

        为什么是解析期：窗口那一层与装载那一层用的是**同一份** resolve_physics_profile（两个来源不许漂），
        所以一个**盘上不存在**的路径在 `--profile` 那一步就红了（rc=2）—— 这也意味着"物理开但 profile
        不存在"这条失败路径在窗口这条路上**没有半个会话**可言。装载那一层的点名拒绝（同一份实现，
        TimelineSession::open 里）由下面那一条工程文件的用例**真的**驱动（文件里记的 profile 不存在）。
        """
        missing = TMP + "/no-such-profile.json"
        proc = run_raw("--window-probe", "--profile", missing, "--window-op",
                       "open-model:" + FIXTURE_MODEL)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn(missing, blob, blob)
        self.assertIn("装不进来", blob, blob)
        self.assertNotIn("[STEP]", blob, "解析期就拒绝了 ⇒ 一个会话都不该建起来：\n%s" % blob)

    def test_a_project_that_records_a_profile_that_does_not_exist_is_refused_at_load(self):
        """物理开但 profile 不存在（**装载那一层**）：工程文件里记的那一份在盘上没有了 ⇒ 点名拒绝、
        rc 非零、**不留半个会话**。这是"同一条 resolve_physics_profile 在装载里也真的会拒绝"的字据。"""
        project = work("project/missing-profile.project.json")
        save = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "save-project:" + project)
        self.assertEqual(save.returncode, 0, text_of(save))
        with open(absolute(project), encoding="utf-8") as handle:
            document = json.load(handle)
        missing = TMP + "/no-such-profile.json"
        document["session"]["profile"] = missing      # ← 记下一份**不存在**的 profile
        with open(absolute(project), "w", encoding="utf-8") as handle:
            json.dump(document, handle, ensure_ascii=False)
        proc = run_probe("open-project:" + project, "frame:0")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"), step["raw"])
        self.assertIn("不能用了", step["message"], step["raw"])
        self.assertIn(missing, step["message"], step["raw"])
        self.assertEqual(steps(proc)[-1]["state_fields"]["has_session"], "0",
                         "装载失败之后居然留下了一个会话（半个产物）：%s" % steps(proc)[-1]["raw"])

    def test_dump_bones_without_a_session_is_refused_by_name(self):
        dump = work("failure/no-session.jsonl")
        proc = run_probe("dump-bones:" + dump)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step = one_step(proc, 0)
        self.assertEqual((step["ok"], step["status"]), ("0", "refused"), step["raw"])
        self.assertIn("还没有会话", step["message"], step["raw"])
        self.assertFalse(os.path.isfile(absolute(dump)), "拒绝了却留下了产物：%s" % dump)
        self.assertFalse(os.path.isfile(absolute(dump) + ".part"), "留下了半个产物：%s.part" % dump)

    def test_dump_bones_without_a_path_is_a_parse_error(self):
        proc = run_raw("--window-probe", "--window-op", "dump-bones:")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("dump-bones", blob, blob)
        self.assertIn("路径", blob, blob)

    def test_the_new_op_and_flag_are_named_in_the_grammar_and_in_the_help(self):
        proc = run_raw("--window-probe", "--window-op", "bogus-op:text")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("dump-bones:<path>", blob,
                      "未知 op 的报错里要给出**完整**语法（新 op 没被登记会看不见）：\n%s" % blob)
        helped = text_of(run_raw("--help"))
        self.assertIn("dump-bones:<path>", helped, helped)
        self.assertIn("--profile <name|path>", helped, helped)

    def test_the_default_session_profile_is_the_physics_one(self):
        """不变量：**不给** --profile 时的会话 profile 就是本文件写的那一份（stable）。"""
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "frame:%d" % FIXTURE_FRAME, profile=None)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = one_step(proc, 2)
        self.assertEqual(step["state_fields"]["profile"], DEFAULT_PROFILE, step["raw"])
        self.assertEqual(step["state_fields"]["physics"], "on", step["raw"])
        self.assertEqual(step["state_fields"]["substeps"], "2", step["raw"])
        physical = last_physics(proc)
        self.assertEqual(physical["stepper"], "1", physical["raw"])
        self.assertNotEqual(physical["origin"], "-", physical["raw"])


# ---------------------------------------------------------------- ⑥ 内置兜底 = 同一份 profile
class TheBuiltinFallbackIsTheSameProfileTest(unittest.TestCase):
    """★ 票面「与 CLI 默认同一份」★

    窗口的默认 profile 名是 `stable`：`resolve_physics_profile()` 找得到 `profiles/stable.json` 就用它
    （origin=exe-relative-profiles），找不到就退到**内置的等价物**（origin=builtin-default + 那条 `[WARN]`，
    不静默）。票 06 用 bake 的**缺省路径**钉过"两者数值等价"；这一条把**窗口**那一侧也钉上：
    同一个 exe、同一条 op 序列，两条路的"同一帧同一批骨"指纹逐位相同。

    做法（反证前提也一起判）：把一个**没有 ../profiles/** 的 exe 目录当"文件找不到"的环境，
    再把 $MMDM_PROFILES_DIR 指到一个空目录（两个候选都点名说清楚），跑同一条 op 序列。
    """

    @classmethod
    def setUpClass(cls):
        cls.environment = gui_environment()
        cls.isolated = os.path.join(TMP_ABS, "builtin", "isolated")
        cls.empty = os.path.join(TMP_ABS, "builtin", "empty-profiles")
        os.makedirs(cls.isolated, exist_ok=True)
        os.makedirs(cls.empty, exist_ok=True)
        source = os.path.dirname(cls.environment.exe)
        for name in ("mmdm_gui.exe", "python3.dll", "python314.dll"):
            candidate = os.path.join(source, name)
            if os.path.isfile(candidate):
                shutil.copy2(candidate, os.path.join(cls.isolated, name))
        cls.ops = ["--window-op", "open-model:" + os.path.join(ROOT, FIXTURE_MODEL),
                   "--window-op", "open-motion:" + os.path.join(ROOT, FIXTURE_MOTION),
                   "--window-op", "frame:%d" % FIXTURE_FRAME]
        cls.named = cls.probe(cls.environment.exe, ROOT, {})
        cls.builtin = cls.probe(os.path.join(cls.isolated, "mmdm_gui.exe"), cls.isolated,
                                {"MMDM_PROFILES_DIR": cls.empty})

    @classmethod
    def probe(cls, exe, cwd, extra):
        """与 test_59 的 run_probe 同一条纪律（<Qt>/bin 前置、强制 offscreen、路径绝对）。"""
        env = dict(os.environ)
        env["PATH"] = cls.environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        env.update(extra)
        return subprocess.run([exe, "--window-probe", *cls.ops], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900, env=env, cwd=cwd)

    def test_the_isolated_run_really_has_no_named_profile(self):
        """前提也要判：那个 exe 的上一层**没有** profiles/，而且两条路的 origin 真的不同。"""
        self.assertFalse(os.path.isdir(os.path.join(os.path.dirname(self.isolated), "profiles")),
                         "那个目录里有 profiles/ ⇒ 这一次根本就不是「找不到具名 profile」")
        self.assertEqual(self.builtin.returncode, 0, text_of(self.builtin))
        self.assertEqual(last_physics(self.named)["origin"], "exe-relative-profiles",
                         text_of(self.named))
        self.assertEqual(last_physics(self.builtin)["origin"], "builtin-default",
                         text_of(self.builtin))

    def test_both_ways_are_the_same_profile_bone_for_bone(self):
        """★ 判据 ⑥ ★：两条路在同一帧同一批骨上的世界矩阵**逐位相同**（内置默认 = 那个文件的等价物）。"""
        named = last_physics(self.named)
        builtin = last_physics(self.builtin)
        self.assertEqual(named["stepper"], "1", text_of(self.named))
        self.assertEqual(builtin["stepper"], "1", text_of(self.builtin))
        self.assertEqual(named["profile"], builtin["profile"])
        self.assertEqual(named["substeps"], builtin["substeps"])
        self.assertEqual(named["bones"], builtin["bones"])
        for field in ("world_sha256", "bone_sha256", "vertex_sha256", "pose_sha256"):
            self.assertEqual(named[field], builtin[field],
                             "内置兜底与具名 stable 的 %s 不同 ⇒ 两者不是同一份 profile：\n  named   %s\n"
                             "  builtin %s" % (field, named["raw"], builtin["raw"]))
        print("[T65] 内置兜底：origin=%s 与 origin=%s 在第 %d 帧的 world/bone/vertex/pose 指纹逐位相同"
              "（world=%s…）" % (builtin["origin"], named["origin"], FIXTURE_FRAME,
                               named["world_sha256"][:16]))

    def test_the_fallback_is_named_and_not_silent(self):
        """★ 不静默 ★：退到内置默认要有一条 [WARN] 点名，状态栏里也要看得见 origin=builtin-default。"""
        blob = text_of(self.builtin)
        warnings = [line for line in blob.splitlines() if line.startswith("[WARN]")]
        named = [line for line in warnings if "built-in default" in line]
        self.assertTrue(named, "退到内置默认没有 [WARN] 点名（静默了）：\n%s" % blob)
        self.assertIn("stable", named[0], named[0])
        self.assertIn("profiles", named[0], named[0])
        self.assertIn("MMDM_PROFILES_DIR", named[0], named[0])
        status = status_lines(self.builtin)[-1]
        self.assertIn("profile_origin=builtin-default", status["statusbar"], status["raw"])
        self.assertIn("physics=on", status["statusbar"], status["raw"])


if __name__ == "__main__":
    unittest.main(verbosity=2)




