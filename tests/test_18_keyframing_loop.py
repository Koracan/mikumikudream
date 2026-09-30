#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 18（.scratch/gui-motion-editing/issues/18-keyframing-fk-editing-loop.md）：关键帧 FK 编辑闭环。

本文件钉的是**闭环**这件事，四半各自独立可证：

  ① **上传给渲染的那批字节变了、而且等于新求值出来的那一批**（"画面跟着动"的无头判据）。
     GUI 那条路：--gizmo-dump 的 grab op（按下 -> **屏幕空间命中手柄** -> 拖动 -> 写回 -> 同一帧重求值
     -> 重新装配要上传的那批字节）。它的 upload_after.instance0_vertex_sha256 必须**逐位等于**
     **独立生产者**（CLI 的 motion_set_key 文件进/文件出 + 另一次 --viewport-dump 重新装载/求值/蒙皮）
     在同一帧给出的那批字节；upload_before 必须等于源动作的那一批（⇒ "变了"不是空话）。
     指纹是票 14 的形状（同一批字节再算一次 sha256），**由本文件用 hashlib 自己比两个 sha256**。

  ② **屏幕空间的手柄命中**（票 16 登记的那条缺口：手柄一直是"UI/脚本点名"的）。
     像素 -> 命中哪一根手柄是**纯函数**（gui/gizmo.h 的 gizmo_hit_handle）：本文件用 dump 里的
     view/projection 矩阵**独立重算**投影、手柄的世界长度与"点到线段/圆环的距离"，再按同一条
     判定规则（距离最小、超过容差就是未命中）算出期望值，逐条与实现对账（命中/未命中都要有）。
     另有一条钉住**几何定义本身**：轴越接近视线方向，屏幕上的线段越短（不许把投影方向归一化成
     一根固定长度的箭头 —— 那会让"点的是哪一根"变成两义）。

  ③ **打键 / 删键：看得见与恢复**（票面第 4 条）。
     某帧摆好姿势 -> 打键 -> 重求值**看见**（姿态真的变了、上传的字节也变了）-> 删键 -> **看见恢复**
     （姿态指纹与上传指纹都逐位回到打键之前）。另有一条钉"摆好姿势打键"的**本义**：
     keypose（把这一帧看见的姿态写成键）**不许改变那一帧看见的东西**（姿态指纹逐位不变），
     而且它写进键的那三个数与"看见的世界位置 - 独立生产者（CLI dump_bones 的静置姿态）给的静置平移"
     一致（键空间 vs 解算空间的换算有独立期望值）。

  ④ **真窗口那条路**（票面第 3 条）：--gizmo-window 是**手工验收**（RHI 只有真窗口能建，
     原始输出与两张截图在 docs/build/qt-gui.md §18.5）。本文件只钉它在无头环境下的**会失败的路径**
     （offscreen ⇒ rc=1 点名 + 一个 PNG 都不留）与命令行契约。

反证（会失败的路；源码级"先红 -> 还原 -> 绿"的跑法与原始输出在 docs/build/qt-gui.md §18.7）：
  * $MMDM_GIZMO_HIT_NEAREST=1（判定忽略容差、恒返回最近的手柄）⇒ rc=1 + 点名（本文件有用例）；
  * 源码级：编辑之后**不重求值** ⇒ ① 红；命中**恒返回最近的手柄** ⇒ ② 红；删键**不恢复** ⇒ ③ 红。

跳过与红的分界（与全仓同一份纪律，定位只有一处 = tests/ground_truth.py）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由里给全部候选与取回命令）；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * TDA ミク（.dsh/tda/miku.pmx）缺 ⇒ **红**（第三类资产：没有 skip 这条路）；
  * 源动作 = **入库样机** assets/fixtures/content-rich.vmd（票 55a 生成、随仓库走）⇒ 缺了是**红**，不是 skip。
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

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_miku  # noqa: E402

TMP = os.path.join(ROOT, "build", "test-tmp", "t18-keyframing")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
# ★ 票 55b ★：源动作改读**入库样机** content-rich.vmd（票 55a 生成、随仓库走）—— 不再读 .dsh/ground/ 下
# 那份第三方动作。本票要的「任意骨 / 任意帧上有键」这份样机都有：センター 在 480..540 上逐 2 帧一条
# （**含帧 518**）、頭 只有帧 0 与 620 两个端点（帧 517 上没有键 ⇒ 它正是「前后都有键、这一帧没有键」）。
CONTENT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")
MOTION_FRAME = 518           # content-rich.vmd 里 センター 真的有键的那一帧（本文件用它当"看得见的那一帧"）
POSE_FRAME = 517             # 前后都有键、**这一帧没有键** ⇒ "打键/删键"正好是一进一出
BONE = "センター"
HEAD_BONE = "頭"            # ★ 锚用的骨：父骨 首 离原点很远（静置局部平移 != 绝对 origin）★
HEAD_PARENT = "首"
MODEL = None
MOTION = None

# 会改变本票判定的环境变量：每个用例都**显式清掉**（不显式清环境时"本机绿"证明不了什么）。
INJECTIONS = ("MMDM_GIZMO_HIT_NEAREST", "MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE",
              "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT",
              "MMDM_EDIT_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_RHI_BACKEND")


# ---------------------------------------------------------------- 环境与运行

def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 900)
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    if platform:
        env["QT_QPA_PLATFORM"] = platform
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def run_cli(*argv, **kwargs):
    """既有 CLI（独立生产者：motion_set_key / dump_bones）。缺 ⇒ skip。"""
    timeout = kwargs.pop("timeout", 900)
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺 %s（逐位对账的独立生产者）；补：cmd //c tools\\build.bat" % CLI)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def gizmo_dump(name, ops, extra=(), env=None, frame=MOTION_FRAME, viewport="1280x800", model=None,
               motion=True):
    path = os.path.join(TMP, name)
    argv = ["--gizmo-dump", path, "--model", model or MODEL, "--viewport-size", viewport,
            "--frame", str(frame)]
    if motion:
        argv += ["--motion", MOTION]
    for op in ops:
        argv += ["--gizmo-op", op]
    argv += list(extra)
    proc = run_gui(*argv, env=env)
    if proc.returncode == 0 and not os.path.isfile(path):
        raise AssertionError("--gizmo-dump 报成功却没落盘 %s：\n%s" % (path, text_of(proc)))
    payload = None
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    return proc, payload


def viewport_dump(name, model, motion, frame):
    path = os.path.join(TMP, name)
    proc = run_gui("--viewport-dump", path, "--model", model, "--motion", motion, "--frame", str(frame))
    assert proc.returncode == 0, text_of(proc)
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def sha256_file(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


# ---------------------------------------------------------------- ② 的数学（独立重算）

def mat4_transform_point(m, p):
    return [m[0] * p[0] + m[1] * p[1] + m[2] * p[2] + m[3],
            m[4] * p[0] + m[5] * p[1] + m[6] * p[2] + m[7],
            m[8] * p[0] + m[9] * p[1] + m[10] * p[2] + m[11]]


def project(view, proj, width, height, point):
    """世界点 -> 视口像素（与实现同一条：只读投影矩阵自己的 m[0]/m[5]/m[15]）。"""
    cam = mat4_transform_point(view, point)
    p00, p11 = proj[0], proj[5]
    if proj[15] != 0.0:
        ndc_x, ndc_y = p00 * cam[0], p11 * cam[1]
    else:
        assert cam[2] > 0.0, "点在相机背后（测试挑的枢轴不对）"
        ndc_x, ndc_y = p00 * cam[0] / cam[2], p11 * cam[1] / cam[2]
    return ((ndc_x + 1.0) * 0.5 * width, (1.0 - ndc_y) * 0.5 * height)


def world_per_pixel(view, proj, height, pivot):
    cam_z = mat4_transform_point(view, pivot)[2]
    p11 = proj[5]
    if proj[15] != 0.0:
        return 2.0 / (p11 * height)
    return 2.0 * cam_z / (p11 * height)


def distance_point_segment(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    wx, wy = p[0] - a[0], p[1] - a[1]
    vv = vx * vx + vy * vy
    s = 0.0 if vv <= 0.0 else max(0.0, min(1.0, (wx * vx + wy * vy) / vv))
    cx, cy = a[0] + vx * s, a[1] + vy * s
    return math.hypot(p[0] - cx, p[1] - cy)


AXES = {"translate_x": (1.0, 0.0, 0.0), "translate_y": (0.0, 1.0, 0.0), "translate_z": (0.0, 0.0, 1.0),
        "rotate_x": (1.0, 0.0, 0.0), "rotate_y": (0.0, 1.0, 0.0), "rotate_z": (0.0, 0.0, 1.0)}


def expected_candidates(hit, view, proj, width, height):
    """按 gui/gizmo.h 的几何定义**独立重算**每一根候选的屏幕线段（space=world ⇒ 轴 = 规范轴）。"""
    pivot = hit["pivot"]
    pivot_screen = project(view, proj, width, height, pivot)
    scale = world_per_pixel(view, proj, height, pivot) * hit["handle_pixels"]
    out = []
    for candidate in hit["candidates"]:
        name = candidate["name"]
        axis = AXES.get(name)
        if axis is None:                       # rotate_view：圆环
            out.append({"name": name, "radius": hit["handle_pixels"], "center": pivot_screen,
                        "axis": None, "degenerate": False})
            continue
        endpoint = project(view, proj, width, height,
                           [pivot[i] + axis[i] * scale for i in range(3)])
        length = math.hypot(endpoint[0] - pivot_screen[0], endpoint[1] - pivot_screen[1])
        out.append({"name": name, "a": pivot_screen, "b": endpoint, "length": length,
                    "degenerate": length < 1.0, "axis": axis})
    return out


def expected_decision(candidates, px, py, tolerance):
    """同一条判定规则（独立实现）：距离最小者；最小距离 > 容差 ⇒ 未命中；平手按固定顺序先到先得。"""
    best, best_distance = None, None
    for candidate in candidates:
        if candidate["degenerate"]:
            continue
        if candidate.get("axis") is None:
            distance = abs(math.hypot(px - candidate["center"][0], py - candidate["center"][1])
                           - candidate["radius"])
        else:
            distance = distance_point_segment((px, py), candidate["a"], candidate["b"])
        if best is None or distance < best_distance:
            best, best_distance = candidate, distance
    if best is None or best_distance > tolerance:
        return None, best_distance
    return best, best_distance


def dump_text(proc):
    return text_of(proc)

# ---------------------------------------------------------------- ① 闭环：上传的字节 == 新求值

class LoopClosedTest(unittest.TestCase):
    """票面第 1 条 + 票 18 验收 1：编辑之后上传给渲染的那批字节必须变、且等于新求值出来的那一批。"""

    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)
        # 先拿到这一帧的手柄几何（本类用**测试自己**重算出来的像素去抓）
        cls.probe_proc, cls.probe = gizmo_dump("probe.json", ["select:2", "hit:rotate:700,500"])
        assert cls.probe_proc.returncode == 0, dump_text(cls.probe_proc)
        cls.hit = cls.probe["results"][1]["handle_hit"]
        camera = cls.probe["camera"]
        candidates = expected_candidates(cls.hit, camera["view"], camera["projection"], 1280, 800)
        rotate_x = [c for c in candidates if c["name"] == "rotate_x"][0]
        # 抓握像素 = **测试自己重算出来的** rotate_x 线段中点；拖到的像素 = 它往下 100 像素
        cls.grab_from = (int(round((rotate_x["a"][0] + rotate_x["b"][0]) / 2.0)),
                         int(round((rotate_x["a"][1] + rotate_x["b"][1]) / 2.0)))
        cls.grab_to = (cls.grab_from[0], cls.grab_from[1] + 100)
        cls.ops = ["select:2",
                   "grab:rotate:world:axis:0:%d,%d:%d,%d" % (cls.grab_from + cls.grab_to)]
        cls.proc, cls.dump = gizmo_dump("loop-grab.json", cls.ops)
        cls.result = cls.dump["results"][1] if cls.dump else None
        cls.source_dump = viewport_dump("loop-source.json", MODEL, MOTION, MOTION_FRAME)
        cls.cli_product = os.path.join(TMP, "loop-cli.vmd")

    def test_grab_reports_the_handle_it_grabbed(self):
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        hit = self.result["handle_hit"]
        self.assertTrue(hit["ok"], "命中根本没跑起来：%s" % hit["error"])
        self.assertTrue(hit["hit"], "没有抓住任何手柄（票 18 要的就是鼠标真的抓住了红箭头）")
        self.assertEqual(hit["handle"], "rotate_x",
                         "抓到的不是测试按几何重算出来的那一根（像素 %r）" % (self.grab_from,))
        self.assertLess(hit["distance"], 1.0, "抓握像素不在手柄上（距 %.4f 像素）" % hit["distance"])

    def test_uploaded_bytes_change_and_equal_the_new_evaluation(self):
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        before = self.result["upload_before"]
        after = self.result["upload_after"]
        # ① 编辑之前的那一批 == **独立生产者**（--viewport-dump）在源动作上给出的实例 0 顶点字节
        self.assertEqual(before["instance0_vertex_sha256"],
                         self.source_dump["instances"][0]["vertex_bytes_sha256"],
                         "编辑**之前**要上传的那批字节与独立生产者（--viewport-dump 的源动作）不一致")
        # ② 那批字节**真的变了**
        self.assertTrue(self.result["upload_changed"], "编辑之后上传的字节没变（闭环断了）")
        self.assertNotEqual(after["instance0_vertex_sha256"], before["instance0_vertex_sha256"])
        self.assertNotEqual(after["fingerprint"], before["fingerprint"])
        self.assertEqual(after["vertex_bytes"], before["vertex_bytes"], "顶点字节数不该变（几何形状没变）")
        # ③ 交出去的那组数（与 CLI 的参数同源）
        request = self.result["edit_request"]
        self.assertTrue(request["has_rotation"])
        self.assertFalse(request["has_translation"], "rotate 手柄不该写平移分量")
        written = ",".join(repr(float(v)) for v in request["transform"]["rotate"])
        # ④ **独立生产者**：CLI 文件进/文件出 -> 再拿 --viewport-dump 重新装载/求值/蒙皮
        cli = run_cli("motion_set_key", "--model", MODEL, "--motion", MOTION, "--output", self.cli_product,
                      "--bone", BONE, "--frame", str(MOTION_FRAME), "--rotation", written)
        self.assertEqual(cli.returncode, 0, dump_text(cli))
        product = viewport_dump("loop-cli.json", MODEL, self.cli_product, MOTION_FRAME)
        self.assertEqual(after["instance0_vertex_sha256"],
                         product["instances"][0]["vertex_bytes_sha256"],
                         "上传给渲染的那批字节 != 独立生产者（CLI 产物重新求值）在**同一帧**给出的那一批："
                         "「画面跟着动」的无头判据就是这条")
        # ⑤ 相机矩阵也是同一份（同一台会话相机）
        self.assertEqual(after["camera_matrix_sha256"], product["camera_matrix_sha256"],
                         "会话相机与 --viewport-dump 的相机矩阵不是同一份")

    def test_the_grab_is_the_pixel_the_test_computed(self):
        """抓握像素与拖拽终点都来自**本文件重算的几何**，不是抄实现的输出。"""
        camera = self.probe["camera"]
        candidates = expected_candidates(self.hit, camera["view"], camera["projection"], 1280, 800)
        winner, _ = expected_decision(candidates, self.grab_from[0], self.grab_from[1], 8.0)
        self.assertIsNotNone(winner, "测试自己重算的结果说这个像素没命中（测试挑错了像素）")
        self.assertEqual(winner["name"], "rotate_x")
        self.assertEqual(self.dump["results"][1]["px"], self.grab_from[0])
        self.assertEqual(self.dump["results"][1]["py"], self.grab_from[1])


# ---------------------------------------------------------------- ② 屏幕空间的手柄命中

class HandleHitTest(unittest.TestCase):
    """票 18 验收 2：像素 -> 命中哪一根手柄（纯函数、无头可调、由本文件独立重算）。"""

    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)
        cls.proc, cls.dump = gizmo_dump(
            "hit-geometry.json", ["select:2", "hit:translate:640,300", "hit:rotate:640,300"],
            frame=0, motion=False, model=MODEL)
        assert cls.proc.returncode == 0, dump_text(cls.proc)
        cls.translate_hit = cls.dump["results"][1]["handle_hit"]
        cls.rotate_hit = cls.dump["results"][2]["handle_hit"]
        cls.camera = cls.dump["camera"]
        cls.translate_candidates = expected_candidates(cls.translate_hit, cls.camera["view"],
                                                      cls.camera["projection"], 1280, 800)
        cls.rotate_candidates = expected_candidates(cls.rotate_hit, cls.camera["view"],
                                                    cls.camera["projection"], 1280, 800)

    def test_every_candidate_matches_an_independent_recomputation(self):
        for recomputed, reported in zip(self.translate_candidates, self.translate_hit["candidates"]):
            self.assertEqual(recomputed["name"], reported["name"], "候选顺序/名字不一致")
            if recomputed.get("axis") is None:
                continue
            self.assertFalse(reported["degenerate"], "%s 被实现判成退化，测试重算说不是" % reported["name"])
            for key, got_key in (("a", "screen_a"), ("b", "screen_b")):
                want, got = recomputed[key], reported[got_key]
                self.assertAlmostEqual(want[0], got[0], delta=0.05,
                                       msg="%s 的 %s.x 与独立重算不符" % (reported["name"], key))
                self.assertAlmostEqual(want[1], got[1], delta=0.05,
                                       msg="%s 的 %s.y 与独立重算不符" % (reported["name"], key))
            reported_length = math.hypot(reported["screen_b"][0] - reported["screen_a"][0],
                                        reported["screen_b"][1] - reported["screen_a"][1])
            self.assertAlmostEqual(recomputed["length"], reported_length, delta=0.05)

    def test_a_near_parallel_axis_is_short_and_not_normalised(self):
        """几何定义本身：轴接近视线方向时屏幕线段**短**（实测 3.77 像素那一次）。"""
        lengths = {c["name"]: c["length"] for c in self.translate_candidates if c.get("axis")}
        self.assertGreater(lengths["translate_x"], 88.0, "x 轴应当接近手柄的满长（90 像素）")
        self.assertGreater(lengths["translate_y"], 88.0)
        self.assertLess(lengths["translate_z"], 6.0,
                        "z 轴几乎与视线平行 ⇒ 屏幕线段必须被透视缩短（不许归一化成 90 像素的箭头）")

    def test_hit_and_miss_pixels_agree_with_the_independent_decision(self):
        first, second = self.translate_candidates[0], self.translate_candidates[1]
        on_x = (int(round((first["a"][0] + first["b"][0]) / 2.0)),
                int(round((first["a"][1] + first["b"][1]) / 2.0)))
        on_y = (int(round(second["a"][0])), int(round((second["a"][1] + second["b"][1]) / 2.0)))
        pivot = self.translate_hit["pivot_screen"]
        miss_diag = (int(round(pivot[0] + 45)), int(round(pivot[1] - 45)))
        far = (100, 100)
        pixels = [("on_x", on_x), ("on_y", on_y), ("miss_diag", miss_diag), ("far", far)]
        ops = ["select:2"] + ["hit:translate:%d,%d" % p for _, p in pixels]
        ops += ["hit:rotate:%d,%d" % p for _, p in pixels]
        proc, dump = gizmo_dump("hit-pixels.json", ops, frame=0, motion=False, model=MODEL)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        tolerance = self.translate_hit["tolerance_pixels"]
        for index, (label, pixel) in enumerate(pixels):
            for mode, offset, candidates in (("translate", 1, self.translate_candidates),
                                            ("rotate", 1 + len(pixels), self.rotate_candidates)):
                hit = dump["results"][offset + index]["handle_hit"]
                winner, distance = expected_decision(candidates, pixel[0], pixel[1], tolerance)
                self.assertEqual(pixel[0], hit["px"])
                self.assertEqual(hit["hit"], winner is not None,
                                 "%s/%s：实现的命中判定与独立重算不符（像素 %r）" % (label, mode, pixel))
                if winner is not None:
                    self.assertEqual(hit["handle"], winner["name"],
                                     "%s/%s：抓到的手柄与独立重算不符" % (label, mode))
                self.assertAlmostEqual(hit["distance"], distance, delta=0.05,
                                       msg="%s/%s：距离与独立重算不符" % (label, mode))

    def test_rotate_mode_ring_is_hit_off_axis(self):
        """rotate 模式的**外圈**（rotate_view）：45 度方向上是它，不是任何一根轴。"""
        pivot = self.rotate_hit["pivot_screen"]
        radius = self.rotate_hit["handle_pixels"]
        ring = (int(round(pivot[0] + radius * math.cos(math.radians(45)))),
                int(round(pivot[1] - radius * math.sin(math.radians(45)))))
        proc, dump = gizmo_dump("hit-ring.json", ["select:2", "hit:rotate:%d,%d" % ring],
                                frame=0, motion=False, model=MODEL)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        hit = dump["results"][1]["handle_hit"]
        winner, _ = expected_decision(self.rotate_candidates, ring[0], ring[1],
                                     self.rotate_hit["tolerance_pixels"])
        self.assertEqual(winner["name"], "rotate_view", "测试自己重算的胜者不是外圈（挑错像素了）")
        self.assertEqual(hit["handle"], "rotate_view")

    def test_injection_that_always_returns_the_nearest_is_caught_and_named(self):
        pivot = self.translate_hit["pivot_screen"]
        miss = (int(round(pivot[0] + 45)), int(round(pivot[1] - 45)))
        proc, dump = gizmo_dump("hit-inject.json", ["select:2", "hit:translate:%d,%d" % miss],
                                env={"MMDM_GIZMO_HIT_NEAREST": "1"}, frame=0, motion=False, model=MODEL)
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 1, text)
        self.assertIn("MMDM_GIZMO_HIT_NEAREST", text)
        self.assertIn("正确判定 = 未命中", text)
        self.assertNotEqual(dump["violation"], "")

    def test_headless_only_contracts(self):
        # 没选中骨就抓手柄 ⇒ 点名拒绝（手柄的原点就是那根骨）
        proc, _ = gizmo_dump("hit-no-selection.json", ["hit:translate:640,400"], frame=0, motion=False,
                             model=MODEL)
        self.assertEqual(proc.returncode, 1, dump_text(proc))
        self.assertIn("还没有选中任何骨", dump_text(proc))
        # 认不出来的模式
        proc, _ = gizmo_dump("hit-bad-mode.json", ["select:2", "hit:spin:640,400"], frame=0, motion=False,
                             model=MODEL)
        self.assertEqual(proc.returncode, 2, dump_text(proc))
        self.assertIn("spin", dump_text(proc))
        # grab 没抓住手柄 ⇒ 点名失败（不是静默把它当成一次拾取）
        proc, _ = gizmo_dump("grab-miss.json", ["select:2", "grab:translate:world:axis:0:100,100:200,100"],
                             frame=0, motion=False, model=MODEL)
        self.assertEqual(proc.returncode, 1, dump_text(proc))
        self.assertIn("没抓住任何手柄", dump_text(proc))

# ---------------------------------------------------------------- ③ 打键 / 删键

class KeyingTest(unittest.TestCase):
    """票面第 4 条：某帧摆姿势 -> 打键 -> 重求值看见 -> 删键 -> 看见恢复（前后指纹逐位）。"""

    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)
        cls.ops = ["scrub:%d" % POSE_FRAME,
                   "setkey:%s:%d:3.5,-1.25,2:0,0,0,1" % (BONE, POSE_FRAME),
                   "delkey:%s:%d" % (BONE, POSE_FRAME)]
        cls.proc, cls.dump = gizmo_dump("keying.json", cls.ops, frame=POSE_FRAME)
        cls.scrub, cls.setkey, cls.delkey = cls.dump["results"]

    def test_setkey_is_visible_and_delkey_restores_bit_exactly(self):
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        baseline = self.scrub["pose_after_sha256"]
        self.assertTrue(baseline)
        # 打键：同一帧重求值之后那根骨的姿态**变了**（看得见），上传的字节也跟着变
        self.assertNotEqual(self.setkey["pose_before_sha256"], self.setkey["pose_after_sha256"],
                            "打键之后那一帧的姿态没变 —— 编辑不可见")
        self.assertTrue(self.setkey["pose_changed"])
        self.assertTrue(self.setkey["upload_changed"])
        self.assertNotEqual(self.setkey["upload_before"]["fingerprint"],
                            self.setkey["upload_after"]["fingerprint"])
        # 删键：逐位回到打键之前
        self.assertEqual(self.delkey["pose_after_sha256"], baseline, "删键之后姿态没恢复（逐位）")
        self.assertEqual(self.delkey["upload_after"]["fingerprint"],
                         self.setkey["upload_before"]["fingerprint"],
                         "删键之后上传的字节没回到打键之前那一批（逐位）")
        self.assertEqual(self.delkey["upload_after"]["instance0_vertex_sha256"],
                         self.setkey["upload_before"]["instance0_vertex_sha256"])

    def test_the_delete_product_is_the_source_file_itself(self):
        """删掉那一条键之后产物**逐位等于源文件**（本文件用 hashlib 自己算源文件的 sha256）。"""
        self.assertEqual(self.delkey["edit"]["status"], "ok", self.delkey["edit"]["problem"])
        self.assertEqual(self.delkey["edit"]["product_sha256"], sha256_file(MOTION),
                         "删键之后的产物与源文件不是同一份字节")

    def test_keypose_keys_what_you_see_and_changes_nothing(self):
        """★ 摆好姿势打键的本义 ★：键里的数 = 你看见的姿态 ⇒ 打完键那一帧**一个 bit 都不变**。

        期望值来自**两个独立来源**：看见的世界位置（dump 里那根骨的 world 矩阵）与静置平移
        （CLI 的 dump_bones 在**无动作**下的同一根骨 —— 独立生产者）。两者之差必须等于写进键的那三个数。
        """
        ops = ["scrub:%d" % POSE_FRAME, "keypose:%s:%d" % (BONE, POSE_FRAME),
               "delkey:%s:%d" % (BONE, POSE_FRAME)]
        proc, dump = gizmo_dump("keypose.json", ops, frame=POSE_FRAME)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        scrub, keypose, delkey = dump["results"]
        self.assertEqual(keypose["edit"]["status"], "ok", keypose["edit"]["problem"])
        # ① 打完键，那一帧看见的姿态**不变**（逐位）
        self.assertEqual(keypose["pose_before_sha256"], keypose["pose_after_sha256"],
                         "打键改变了你看得见的东西（键空间 vs 解算空间的换算错了）")
        self.assertEqual(keypose["bone_world_before"], keypose["bone_world_after"])
        self.assertFalse(keypose["upload_changed"], "姿态没变，上传的字节就不该变")
        # ② 写进键的那三个数 == 看见的世界位置 - 静置平移（静置来自 CLI 的独立生产者）
        rest_path = os.path.join(TMP, "rest.jsonl")
        rest = run_cli("dump_bones", "--model", MODEL, "--start", "0", "--end", "0",
                       "--output", rest_path)
        self.assertEqual(rest.returncode, 0, dump_text(rest))
        rest_matrix = None
        with open(rest_path, "r", encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                if record.get("bone") == BONE or record.get("name") == BONE:
                    rest_matrix = record["m"]
                    break
        self.assertIsNotNone(rest_matrix, "CLI 的 dump_bones 里没有 %s 的世界矩阵" % BONE)
        world = [float(v) for v in keypose["bone_world_before"].split(",")]
        written = keypose["edit_request"]["transform"]["translate"]
        # 行主序 Mat4 的平移在第 4 列（下标 3 / 7 / 11，与 eval/math.h 的布局一致）
        for axis, index in (("x", 3), ("y", 7), ("z", 11)):
            want = world[index] - rest_matrix[index]
            slot = {"x": 0, "y": 1, "z": 2}[axis]
            self.assertAlmostEqual(written[slot], want, delta=1e-4,
                                   msg="键里的 %s 与「看见的世界位置 - 静置平移」不符（差 %.6f）"
                                       % (axis, written[slot] - want))
        # ③ 删掉它 ⇒ 回到打键之前（这里前后本来就一样，所以比的是"没被弄脏"）
        self.assertEqual(delkey["pose_after_sha256"], scrub["pose_after_sha256"])
        self.assertEqual(delkey["edit"]["product_sha256"], sha256_file(MOTION))


# ---------------------------------------------------------------- ④ 真窗口那条路的无头契约

class WindowModeTest(unittest.TestCase):
    """票面第 3 条：真窗口那条路（--gizmo-window）的**命令行契约**与它会失败的路径。

    RHI 只有真窗口能建 ⇒ "按下 -> 拖动 -> 释放 + 截图"是**手工验收**（docs/build/qt-gui.md §18.5
    有原始输出与两张截图）。这里只钉无头可证的两条：offscreen 下**响亮失败**、契约不许被绕过。
    """

    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)

    def test_offscreen_window_mode_fails_by_name_and_leaves_no_png(self):
        shot = os.path.join(TMP, "must-not-exist.png")
        if os.path.exists(shot):
            os.remove(shot)
        proc = run_gui("--gizmo-window", "--model", MODEL, "--motion", MOTION,
                       "--frame", str(MOTION_FRAME), "--viewport-size", "1280x800",
                       "--gizmo-op", "select:2",
                       "--gizmo-op", "grab:rotate:world:axis:0:723,489:723,589",
                       "--gizmo-shot", shot)
        text = dump_text(proc)
        self.assertNotEqual(proc.returncode, 0, text)
        self.assertIn("RHI", text)
        self.assertIn("一个像素都没画", text)
        self.assertFalse(os.path.exists(shot), "失败时不许留下半个 PNG")

    def test_shot_flags_are_only_meaningful_with_the_window_mode(self):
        proc = run_gui("--gizmo-dump", os.path.join(TMP, "x.json"), "--model", MODEL,
                       "--gizmo-op", "select:2", "--gizmo-shot", os.path.join(TMP, "x.png"))
        self.assertEqual(proc.returncode, 1, dump_text(proc))
        self.assertIn("--gizmo-shot", dump_text(proc))

    def test_window_mode_and_the_other_modes_are_mutually_exclusive(self):
        proc = run_gui("--gizmo-window", "--gizmo-probe", "--model", MODEL)
        self.assertEqual(proc.returncode, 1, dump_text(proc))
        self.assertIn("--gizmo-window", dump_text(proc))
        proc = run_gui("--gizmo-window", "--viewport-dump", os.path.join(TMP, "y.json"))
        self.assertEqual(proc.returncode, 1, dump_text(proc))

    def test_window_mode_refuses_data_path_ops_by_name(self):
        # rc=2 = 解析期的拒绝（与 --gizmo-probe 的同一条拒绝**同一个码**，tests/test_33 钉着它）
        proc = run_gui("--gizmo-window", "--model", MODEL, "--gizmo-op", "scrub:0")
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 2, text)
        self.assertIn("数据路径的 op", text)
        self.assertIn("keypose", text)

    def test_usage_lists_the_window_mode_and_the_new_ops(self):
        proc = run_gui("--help")
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        for needle in ("--gizmo-window", "--gizmo-shot", "--gizmo-shot-before", "hit:", "grab:",
                       "keypose:", "translate|rotate"):
            self.assertIn(needle, text, "--help 里少了 %r" % needle)

    def test_smoke_contract_is_untouched(self):
        """票 13 的键位契约没被本票动过（key_widgets() 一个字都没加）。"""
        proc = run_gui("--smoke-test")
        text = dump_text(proc)
        self.assertEqual(proc.returncode, 0, text)
        self.assertIn("key widgets=13/13", text)


# ---------------------------------------------------------------- ★ 键空间的锚（tech lead 的裁决条件 2）★

def dump_bones_rest(names, tag):
    """独立生产者：CLI 的 dump_bones 在**无动作**下给出的世界位置（= 静置姿态里的绝对位置）。"""
    path = os.path.join(TMP, "%s.jsonl" % tag)
    proc = run_cli("dump_bones", "--model", MODEL, "--start", "0", "--end", "0", "--output", path)
    assert proc.returncode == 0, dump_text(proc)
    out = {}
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            if record.get("bone") in names:
                m = record["m"]
                out[record["bone"]] = (m[3], m[7], m[11])       # 行主序 Mat4：平移在第 4 列
    for name in names:
        assert name in out, "CLI 的 dump_bones 里没有 %s" % name
    return out


def vmd_bone_key(path, bone, frame):
    """独立生产者：VMD 文件里那一条键的翻译分量（测试自己按格式解，不读实现的自述）。"""
    with open(path, "rb") as handle:
        data = handle.read()
    offset = 50
    count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    for _ in range(count):
        raw = data[offset:offset + 15].split(b"\x00")[0]
        name = None
        for encoding in ("cp932", "utf-8"):
            try:
                name = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        number = struct.unpack_from("<I", data, offset + 15)[0]
        if name == bone and number == frame:
            return struct.unpack_from("<3f", data, offset + 19)
        offset += 111
    return None


class KeySpaceAnchorTest(unittest.TestCase):
    """★ 票 18 的锚（tech lead 裁决条件 2）★：拖拽与 keypose 交出去的必须是**键空间**的数。

    两个期望值来源都与实现无关：

      * 静置：CLI 的 dump_bones 在**无动作**下给出的世界位置（独立生产者）；
      * 作者的数：VMD 文件里那一条键的三个分量（本文件自己按格式解）。

    骨头选**頭**：它的父骨 首 在静置时位于 (0, 16.339260, -0.109950)。所以"拿骨头的绝对 origin 当静置
    平移"那种写法会整整差 16.339 个单位（实测：头往下跌 16.3，随后 test_16 里"同一个像素连拖两次"
    的那两条立刻红）—— 这一组用例就是那条换算的锚：没有它们，"修好了"只是把像素重新钉到某一天的数上。
    """

    @classmethod
    def setUpClass(cls):
        global MODEL, MOTION
        MODEL = require_miku()
        MOTION = CONTENT_MOTION
        os.makedirs(TMP, exist_ok=True)
        # 手柄几何 —— 按压像素由**测试自己**按几何重算（抓 translate_x 线段的中点），不抄实现的输出
        cls.probe_proc, cls.probe = gizmo_dump(
            "space-geometry.json", ["pick:600,150", "hit:translate:640,150"],
            frame=0, motion=False, model=MODEL)
        assert cls.probe_proc.returncode == 0, dump_text(cls.probe_proc)
        cls.hit = cls.probe["results"][1]["handle_hit"]
        camera = cls.probe["camera"]
        candidates = expected_candidates(cls.hit, camera["view"], camera["projection"], 1280, 800)
        axis_x = [c for c in candidates if c["name"] == "translate_x"][0]
        cls.press = (int(round((axis_x["a"][0] + axis_x["b"][0]) / 2.0)),
                     int(round((axis_x["a"][1] + axis_x["b"][1]) / 2.0)))
        cls.ops = ["pick:600,150",
                   "grab:translate:world:axis:0:%d,%d:%d,%d"
                   % (cls.press[0], cls.press[1], cls.press[0] + 100, cls.press[1])]
        cls.proc, cls.dump = gizmo_dump("space-grab.json", cls.ops, frame=0, motion=False, model=MODEL)
        cls.result = cls.dump["results"][1] if cls.dump else None

    def test_a_translate_drag_moves_the_bone_along_its_axis_only(self):
        """沿 x 拖 100 像素：骨头**只**沿 +x 走，量 = 100 像素对应的世界尺度，键里的数 = 那个位移。"""
        self.assertEqual(self.proc.returncode, 0, dump_text(self.proc))
        result = self.result
        self.assertEqual(result["bone_name"], HEAD_BONE, "拖的不是测试点名的那根骨")
        self.assertTrue(result["edit_request"]["has_translation"])
        self.assertFalse(result["edit_request"]["has_rotation"], "translate 手柄不该写旋转")
        before = [float(v) for v in result["bone_world_before"].split(",")]
        after = [float(v) for v in result["bone_world_after"].split(",")]
        dx, dy, dz = after[3] - before[3], after[7] - before[7], after[11] - before[11]
        # ① 往右拖**不许**往上飘（多带一份静置偏移时，这一条就是红的那一条）
        self.assertGreater(dx, 0.0, "往右拖却往 -x 走")
        self.assertLess(abs(dy), 1e-3, "沿 x 拖 100 像素，y 却动了 %.6f（多带了一份静置）" % dy)
        self.assertLess(abs(dz), 1e-3, "沿 x 拖 100 像素，z 却动了 %.6f（多带了一份静置）" % dz)
        # ② 位移的量 == 像素位移对应的世界尺度（dump 的 camera 矩阵 + 枢轴自己算，不读实现常数）
        camera = self.probe["camera"]
        scale = world_per_pixel(camera["view"], camera["projection"], 800, self.hit["pivot"])
        want = 100.0 * scale
        self.assertAlmostEqual(dx, want, delta=0.02 * want,
                               msg="位移 %.6f 与 100 像素对应的世界尺度 %.6f 不符" % (dx, want))
        # ③ 键里的三个数 == 看见的位移（静止姿态上"相对静置的位移"就是它）
        key = result["edit_request"]["transform"]["translate"]
        for slot, (value, expected, name) in enumerate(zip(key, (dx, dy, dz), "xyz")):
            self.assertAlmostEqual(value, expected, delta=1e-5,
                                   msg="键里的 %s = %.6f 与看见的位移 %.6f 不符" % (name, value, expected))
        # ④ 这一跑确实是在**静置**上（静置来自独立生产者 CLI 的 dump_bones）
        rest = dump_bones_rest([HEAD_BONE, HEAD_PARENT], "space-rest")
        for index, name in ((3, "x"), (7, "y"), (11, "z")):
            self.assertAlmostEqual(before[index], rest[HEAD_BONE][{3: 0, 7: 1, 11: 2}[index]], delta=1e-5,
                                   msg="拖之前的 %s 不是静置（测试挑错了帧/骨）" % name)

    def test_keypose_in_the_rest_pose_writes_zero(self):
        """静止姿态上打键 ⇒ 位移是 0 ⇒ 键里的三个数必须是 0（拿绝对 origin 当静置会写出 -16.339）。"""
        proc, dump = gizmo_dump("space-keypose-rest.json",
                                ["pick:600,150", "keypose:%s:0" % HEAD_BONE],
                                frame=0, motion=False, model=MODEL)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        pick, key = dump["results"]
        self.assertEqual(pick["bone_name"], HEAD_BONE)
        self.assertEqual(key["edit"]["status"], "ok", key["edit"]["problem"])
        for slot, name in enumerate("xyz"):
            self.assertAlmostEqual(key["edit_request"]["transform"]["translate"][slot], 0.0, delta=1e-6,
                                   msg="静止姿态上打键，键里的 %s 不是 0（换算用错了静置）" % name)
        self.assertEqual(key["pose_before_sha256"], key["pose_after_sha256"], "打键改变了看见的姿态")
        self.assertFalse(key["upload_changed"])
        # 这一条不是空的：頭 的父骨离原点很远（独立生产者确认），写错空间会在这里露出 16.339
        rest = dump_bones_rest([HEAD_BONE, HEAD_PARENT], "space-rest-pair")
        self.assertGreater(abs(rest[HEAD_PARENT][1]), 10.0, "測試挑的骨太靠近原点，这一条会变成空断言")
        self.assertGreater(abs(rest[HEAD_BONE][1] - rest[HEAD_PARENT][1]), 0.1)

    def test_keypose_reproduces_the_authors_numbers(self):
        """帧 518、センター：content-rich.vmd 在那里有作者的键 ⇒ keypose 必须把那三个数原样写回去。"""
        authored = vmd_bone_key(MOTION, BONE, MOTION_FRAME)
        self.assertIsNotNone(authored, "源动作里 %s 在帧 %d 上没有键" % (BONE, MOTION_FRAME))
        proc, dump = gizmo_dump("space-keypose-authored.json",
                                ["scrub:%d" % MOTION_FRAME, "keypose:%s:%d" % (BONE, MOTION_FRAME)],
                                frame=MOTION_FRAME)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        scrub, key = dump["results"]
        self.assertEqual(key["edit"]["status"], "ok", key["edit"]["problem"])
        # ★ 2026-09-30（票 38，tech lead 裁决 (a)）★：把**作者本人的数**写回去 ⇒ 算子判 unchanged
        # ⇒ wrote_edit=0、**没有产物**。这是「逐位往返」的**最强形式**（一个字节都不用改），
        # 比断言产物 sha 更强 —— 它把「no-op」与「重编码出相同字节」两件事**区分开**了。
        # 为什么改：产品变强了（票 38 把键空间的平移取成求值器的动画平移字段 anim_translate，
        # 于是 センター 上写回去的正是作者那条键本身）；判据要跟着变强，不许为了让旧用例保持绿而放宽。
        # ★ 登记的缺口 ★：no-op 时不记 post-edit 姿态指纹（`pose_after_sha256` 是**空串**）⇒
        # 「姿态没变」这件事在 no-op 情况下**没有证据**（本票不动产品：那是 src/gui 的地盘）。
        self.assertFalse(key["edit"]["wrote_edit"], "把作者本人的数写回去**不该重写文件**（no-op）")
        self.assertEqual(key["edit"]["product_sha256"], "", "no-op 不该有产物")
        written = key["edit_request"]["transform"]["translate"]
        # 逐位 = **收敛到 float32 再比**（不是容差）：dump 的 JSON 用 %.9g 往返 float32，
        # 解析回来是最近的 double（差 ~1e-9），所以直接比 double 会假红 —— 这一步是逐位的定义。
        def as_f32(value):
            return struct.unpack("<f", struct.pack("<f", value))[0]
        for slot, name in enumerate("xyz"):
            self.assertEqual(as_f32(written[slot]), as_f32(authored[slot]),
                             "写回去的 %s = %.9g 与文件里作者的 %.9g 的 float32 不同"
                             % (name, written[slot], authored[slot]))

    def test_keypose_on_the_head_at_an_interpolated_frame_changes_nothing(self):
        """帧 517、頭（源动作在这一帧没有键、父骨一直在动）：打完键那一帧的姿态一个 bit 都不许变。"""
        proc, dump = gizmo_dump("space-keypose-head.json",
                                ["scrub:%d" % POSE_FRAME, "keypose:%s:%d" % (HEAD_BONE, POSE_FRAME)],
                                frame=POSE_FRAME)
        self.assertEqual(proc.returncode, 0, dump_text(proc))
        scrub, key = dump["results"]
        self.assertEqual(key["bone_name"], HEAD_BONE)
        self.assertEqual(key["edit"]["status"], "ok", key["edit"]["problem"])
        self.assertEqual(key["pose_before_sha256"], key["pose_after_sha256"],
                         "打键改变了你看得见的东西（键空间 vs 解算空间的换算错了）")
        self.assertEqual(key["bone_world_before"], key["bone_world_after"])
        self.assertEqual(key["pose_after_sha256"], scrub["pose_after_sha256"])
        self.assertFalse(key["upload_changed"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
