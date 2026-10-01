#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""票 07（.scratch/gui-wiring/issues/07-window-input-parity.md）：窗口的**输入口径**统一。

票 04 §7 如实登记的两条缺口就是本票要收的两件事（不是新发现）：

  ① **拾取与装配不是同一对像素**：装配（相机矩阵的 aspect）票 04 起用视口控件的真几何，而
     拾取（GizmoSession 的像素 -> 射线）还用票 01 那个 1280x800 常数 ⇒ 在真窗口里点一根骨，
     点中的可能是**另一根**（用户看得见）。本票把像素来源收成**一处**：
     MainWindow::sync_viewport_size() 把控件几何交给会话，会话**同时**交给装配与拾取
     （AppSession::set_viewport_size 一处读、两处用）。
  ② **`新建工程` 之后时间轴控件还在复述旧帧**：会话已经空了，控件还显示上一次的帧号与滑块位置
     （票 04 的探针原文 `[TIMELINE] matched=0 has_session=0`）。本票让 detach_session() 把控件侧
     状态一起复位，活标签直说"没有会话"。

判据（探针的**新**两行字据；老行的 schema 一个字没动）：
  * `[PIXELS]` —— widget / assembly / picking 三个数**并排**打出来，判据是**逐字相同**
    （任何一处回落到常数 ⇒ matched=0 ⇒ 红）；
  * `[TIMELINE-LIVE]` —— 时间轴控件**活标签**的原文（`新建工程` 之后必须是"没有会话"、
    游标 / 滑块回零），配上 `[TIMELINE] matched=1 has_session=0`。

真窗口（`QT_QPA_PLATFORM=windows`）：在一根**已知骨投影到的像素**上拾取 ⇒ 必须命中**那一根**。
那个像素不是手抄的魔法数：它是 `--gizmo-dump` 在**同一个视口尺寸**下报出来的 `pivot_screen`
（= 那根骨的头部世界位置在会话相机下的屏幕投影；投影的唯一实现在 gui/gizmo.h）。

`--window-shot <png>`：真窗口 + 有会话 + 视口像素非零才有一张**给眼睛看**的图。
★ 它不是判据 ★：不比对像素、不存基线、不进 `tools\test.bat` 的判定（判据只有 --smoke-test 与
--window-probe）；这里只钉"接口成立"（rc / 产物在 / PNG 魔数与 IHDR 宽高 / 报告与盘上逐字节一致）
与三条**点名拒绝**的失败路径。

反证（**真做**：改源码 -> 重建 -> 红 -> 还原 -> 重建 -> 绿；原始输出记在票面 Comments）：
  A 把**拾取**那一对改回票 01 的 1280x800 ⇒ 真窗口那条"在骨投影到的像素上拾取"**必须红**
    （射线换了相机：命中的不再是那一根）；
  B 把**拾取**那一对改成一个**别的**常数（离线几何 718x665）⇒ 同一条判据**必须红**，而且点名
    **另一根骨**（#2 棒）—— 这就是"你点在手上、选中的是别处"的用户可见形态；
  C 把 `detach_session()` 的复位与"没有会话"标签改回旧行为 ⇒ ③ 那条**必须红**（matched=0）。
  三条反证走**同一个**判据函数（assert_window_input_invariant）。

跳过与红的分界（与票 13/61/62 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由里给全部候选与取回命令）；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * 真窗口那几条**不是 skip**：起不来（没有桌面会话 / 没有 windows 平台插件）就是**红** ——
    本票的判据（拾取用的是视口控件的真像素）只能在那条路上成立。
"""
import hashlib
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

from test_13_gui_shell import gui_environment  # noqa: E402  （定位只有一份：票 13 的实现）

# 会话夹具（随仓库走；缺了是 repo 坏了 ⇒ 红）。
FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_BONES = 4            # 単関節振り子：全ての親 / 支点 / 棒 / 先端
BONE_PIVOT = 1               # 支点

# ★ 拾取那条路的夹具（票 07）★：这个模型的骨头**投影在视口里面**（単関節振り子那 4 根骨在
# 750x651 / 718x665 下都落在视口下沿之外 ⇒ 拿不到"骨投影到的像素"），于是"在一根已知骨投影到的
# 像素上拾取"这条判据只能在这个夹具上做。骨 #1 '支点'：正确的一对像素下命中它自己；
# 换成票 01 的 1280x800 ⇒ 一根都不命中；换成一个**别的**常数（离线几何 718x665）⇒ 命中**另一根**
# （#2 '棒'）—— 那正是"你点在手上、选中的是别处"的用户可见形态（反证 B 打的就是它）。
PICK_MODEL = "assets/fixtures/pendulum-free.pmx"
PICK_MOTION = "assets/fixtures/pendulum-free.vmd"
PICK_BONE = 1
PICK_BONE_NAME = "支点"
OTHER_BONE_NAME = "棒"

TMP = os.path.join(ROOT, "build", "test-tmp", "t64-window-input-parity")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND",
              "MMDM_WINDOW_NO_FRAME_CACHE", "MMDM_WINDOW_ZERO_VIEWPORT")

HEX64 = r"[0-9a-f]{64}"

STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>[^ ]+) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) log_delta=(?P<log_delta>-?[0-9]+) "
    r"log_lines=(?P<log_lines>[0-9]+) upload=(?P<upload>[^ ]+) viewport=(?P<viewport>[^ ]+) "
    r"upload_vertices=(?P<upload_vertices>[0-9]+) upload_indices=(?P<upload_indices>[0-9]+) "
    r"upload_frame=(?P<upload_frame>-?[0-9]+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
PIXELS = re.compile(
    r"^\[PIXELS\] window op (?P<index>[0-9]+) widget=(?P<widget_w>[0-9]+)x(?P<widget_h>[0-9]+) "
    r"assembly=(?P<assembly_w>[0-9]+)x(?P<assembly_h>[0-9]+) "
    r"picking=(?P<picking_w>[0-9]+)x(?P<picking_h>[0-9]+) matched=(?P<matched>[01]) "
    r"assembly_aspect=(?P<assembly_aspect>[^ ]+) picking_aspect=(?P<picking_aspect>[^ ]+)$")
TIMELINE = re.compile(
    r"^\[TIMELINE\] window op (?P<index>[0-9]+) slider=(?P<slider>-?[0-9]+) frame=(?P<frame>-?[0-9]+) "
    r"session_frame=(?P<session_frame>-?[0-9]+) matched=(?P<matched>[01]) start=(?P<start>-?[0-9]+) "
    r"end=(?P<end>-?[0-9]+) load_end=(?P<load_end>-?[0-9]+) playing=(?P<playing>[01]) "
    r"has_session=(?P<has_session>[01]) cache=(?P<cache>[^ ]+) error=(?P<error>.*)$")
TIMELINE_LIVE = re.compile(
    r"^\[TIMELINE-LIVE\] window op (?P<index>[0-9]+) no_session=(?P<no_session>[01]) "
    r"frame_label=(?P<frame_label>.*?) time_label=(?P<time_label>.*?) "
    r"data_label=(?P<data_label>.*?) slider=(?P<slider>-?[0-9]+) "
    r"range=(?P<range_start>-?[0-9]+)[.][.](?P<range_end>-?[0-9]+)$")
PROPS = re.compile(
    r"^\[PROPS\] window op (?P<index>[0-9]+) bone=(?P<bone>-?[0-9]+) name='(?P<name>[^']*)' "
    r"frame=(?P<frame>-?[0-9]+) has_bone=(?P<has_bone>[01]) fields=(?P<fields>[0-9]+) "
    r"matched=(?P<matched>[01]) live=\[(?P<live>[^\]]*)\] conclusion=\[(?P<conclusion>[^\]]*)\] "
    r"pose_line=(?P<pose_line>.*)$")
OUTLINE = re.compile(
    r"^\[OUTLINE\] window op (?P<index>[0-9]+) rows=(?P<rows>[0-9]+) session_bones=(?P<session_bones>[0-9]+) "
    r"rows_matched=(?P<rows_matched>[01]) selected_row=(?P<selected_row>-?[0-9]+) "
    r"row_bone=(?P<row_bone>-?[0-9]+) conclusion_bone=(?P<conclusion_bone>-?[0-9]+) "
    r"selected_name='(?P<selected_name>[^']*)' matched=(?P<matched>[01])$")
SHOT = re.compile(
    r"^\[OK\] gui screenshot: path=(?P<path>.+?) size=(?P<width>[0-9]+)x(?P<height>[0-9]+) "
    r"requested=(?P<req_w>[0-9]+)x(?P<req_h>[0-9]+) bytes=(?P<bytes>[0-9]+) sha256=(?P<sha256>[0-9a-f]{64}) "
    r"colors=(?P<colors>[0-9]+) nonblank=(?P<nonblank>true|false) scaled=(?P<scaled>[01]) "
    r"platform=(?P<platform>[^ ]+) fontdir=(?P<fontdir>.+)$")
PROBE_INFO = re.compile(
    r"^\[INFO\] gui window probe: platform=(?P<platform>[^ ]+) window=(?P<window>[^ ]+) "
    r"viewport=(?P<width>[0-9]+)x(?P<height>[0-9]+) ")
SMOKE_VIEWPORT = re.compile(
    r"^\[OK\]\s+mmdm_viewport \[[^\]]*\]: visible=1 size=(?P<width>[0-9]+)x(?P<height>[0-9]+)$")
ACTION_LINE = re.compile(r"^\[OK\]\s+window action (?P<name>[^ ]+) ")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def run_probe(*ops, **kwargs):
    """跑一次 --window-probe（与票 01/02/03/04 同一份形状：<Qt>/bin 前置、清注入、按 platform 设平台）。

    shot=<path> ⇒ 追加 --window-shot <path>（★ 票 07：给眼睛看的图，不是判据 ★）。
    """
    timeout = kwargs.pop("timeout", 900)
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    shot = kwargs.pop("shot", None)
    if kwargs:
        raise TypeError("run_probe 收到多余的关键字参数：%r" % (kwargs,))
    argv = ["--window-probe"]
    for op in ops:
        argv += ["--window-op", op]
    if shot is not None:
        argv += ["--window-shot", shot]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def run_gui(*argv, **kwargs):
    """跑一次 mmdm_gui（原样命令行：--smoke-test / --gizmo-dump / --help 那些）。"""
    timeout = kwargs.pop("timeout", 600)
    platform = kwargs.pop("platform", "offscreen")
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = platform
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def _line_map(proc, pattern):
    out = {}
    for line in proc.stdout.splitlines():
        match = pattern.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out[int(fields["index"])] = fields
    return out


def steps(proc):
    return _line_map(proc, STEP)


def pixels_lines(proc):
    return _line_map(proc, PIXELS)


def timelines(proc):
    return _line_map(proc, TIMELINE)


def timeline_live(proc):
    return _line_map(proc, TIMELINE_LIVE)


def props(proc):
    return _line_map(proc, PROPS)


def outlines(proc):
    return _line_map(proc, OUTLINE)


def probe_info(proc):
    for line in proc.stdout.splitlines():
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.groupdict()
    return None


def smoke_viewport_size(proc):
    """--smoke-test 里**视口控件自己的**几何（独立来源：不是探针自己报的那个数）。"""
    for line in proc.stdout.splitlines():
        match = SMOKE_VIEWPORT.match(line.strip())
        if match:
            return int(match.group("width")), int(match.group("height"))
    return None


def shot_line_of(proc):
    for line in proc.stdout.splitlines():
        match = SHOT.match(line.strip())
        if match:
            return match.groupdict()
    return None


def png_ihdr(path):
    """(width, height, bit_depth, color_type)；只读**头**，stdlib struct（与票 28 同一条）。"""
    with open(path, "rb") as handle:
        head = handle.read(33)
    if head[:8] != PNG_MAGIC:
        raise AssertionError("%s 不是 PNG（头 8 字节 = %r）" % (path, head[:8]))
    length, chunk = struct.unpack(">I4s", head[8:16])
    if chunk != b"IHDR":
        raise AssertionError("%s 的第一个 chunk 不是 IHDR（%r）" % (path, chunk))
    if length != 13:
        raise AssertionError("%s 的 IHDR 长度不是 13（%d）" % (path, length))
    return struct.unpack(">IIBB", head[16:26])


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def tmp_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name)


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def viewport_size_of(platform):
    """视口控件**自己的**几何（--smoke-test 那一行；真窗口 / 离线都由 QT_QPA_PLATFORM 决定）。"""
    smoke = run_gui("--smoke-test", platform=platform)
    size = smoke_viewport_size(smoke)
    if size is None:
        raise AssertionError("--smoke-test 里没有 mmdm_viewport 的尺寸行：\n%s" % text_of(smoke))
    return size


def pick_pixel(platform):
    """★ 判据用的像素：一根**已知骨投影到的**屏幕位置 ★

    来源（**独立生产者**，不是手抄的魔法数）：--gizmo-dump 在**同一个视口尺寸**下报出的
    handle_hit.pivot_screen —— 它就是那根骨的头部世界位置在会话相机下的屏幕投影
    （投影的唯一实现在 gui/gizmo.h，与拾取的反解同一组矩阵项）。像素取整（dump 报的是浮点）；
    判定是"射线与骨胶囊的最近距离 <= 0.4 单位"，取整不会改变它。
    """
    width, height = viewport_size_of(platform)
    dump = tmp_path("pick-pixel-%dx%d.json" % (width, height))
    proc = run_gui("--gizmo-dump", dump, "--model", PICK_MODEL, "--motion", PICK_MOTION,
                   "--viewport-size", "%dx%d" % (width, height),
                   "--gizmo-op", "select:%d" % PICK_BONE, "--gizmo-op", "hit:translate:0,0")
    if proc.returncode != 0:
        raise AssertionError("--gizmo-dump 红了（拿不到那根骨的投影像素）：\n%s" % text_of(proc))
    with open(dump, encoding="utf-8") as handle:
        data = json.load(handle)
    hit = data["results"][1]["handle_hit"]
    px, py = hit["pivot_screen"]
    return (int(round(px)), int(round(py))), (width, height)


def field_map(text):
    """live=[px:1,py:2] -> {"px": "1", "py": "2"}"""
    out = {}
    for piece in text.split(","):
        if ":" not in piece:
            continue
        key, value = piece.split(":", 1)
        out[key.strip()] = value.strip()
    return out


FIXTURE = ["open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION]


class ProbeCase(unittest.TestCase):
    """判据函数住在这里（正控与三条反证 A / B / C 都调它 —— 票面要求「共用同一个判据函数」）。"""

    def assert_window_input_invariant(self, proc, index, *, ok=True, status=None, log_delta="1",
                                      words=(), expected_pick=None, pick_pixel_used=None,
                                      timeline_matched=None, timeline_has_session=None,
                                      pixels_pair=None, pixels_matched=True, no_session_labels=False):
        """票 07 对**一条 op 之后**的判据（五条；每一条都是会红的路）：

          ① log_delta == 1 —— 这一条真的接到了会话上；
          ② ok / status / 点名（words 每一句都逐字在 message 里）；
          ③ 拾取那一条：在**骨投影到的像素**上拾取 ⇒ 会话里的 selected_bone 必须是**那一根**
             （不是的话，失败消息里点名**实际命中的**是哪一根 / 一根都没命中）——
             **先判它**（用户看得见的那一面），再判下面那条病根；
          ④ **[PIXELS]：widget == assembly == picking（逐字）** —— 任何一处回落到常数就红
             （pixels_matched=False 是"尺寸为零"那条：matched 必须是 0，而且拾取那一对必须是 0x0）；
          ⑤ 时间轴：matched / has_session（`新建工程` 之后必须是 matched=1 has_session=0），
             以及 no_session_labels=True 时**活标签**必须直说"没有会话"、游标与滑块回零。
        """
        blob = text_of(proc)
        step = steps(proc).get(index)
        self.assertIsNotNone(step, "探针没有打出第 %d 条 op 的 [STEP] 行：\n%s" % (index, blob))
        px = pixels_lines(proc).get(index)
        self.assertIsNotNone(px, "第 %d 条 op 少了 [PIXELS] 行（票 07 的两行新字据之一）：\n%s"
                             % (index, blob))
        self.assertEqual(step["log_delta"], log_delta,
                         "op '%s' 让命令日志长了 %s 行（期望 %s 行）—— 这一条没接到会话上？：\n%s"
                         % (step["op"], step["log_delta"], log_delta, step["raw"]))
        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        for word in words:
            self.assertIn(word, step["message"],
                          "op '%s' 的点名里没有 '%s'：\n%s" % (step["op"], word, step["raw"]))
        # ★ 先判**后果**（在骨投影到的像素上到底点中了哪一根），再判**病根**（装配与拾取的那一对像素）★
        #   顺序是有意的：反证时先看到的应该是**用户看得见的那一面**（"我点在手上、选中的是别处"），
        #   而不是内部那一对数 —— 后者是它的原因（同一个判据函数里的两条，两条都真的会红）。
        if expected_pick is not None:
            selected = step["state"].split("selected_bone=")[1].split(" ")[0]
            selected_name = step["state"].split("selected_name=")[1].split(" ")[0]
            actual = int(selected)
            where = ("%d, %d" % pick_pixel_used) if pick_pixel_used is not None else "?"
            if actual != expected_pick:
                self.fail("在骨 #%d '%s' **投影到的像素** (%s) 上拾取，命中的却是 #%d %s —— "
                          "拾取用的像素不是装配用的那一对（画出来的画面与点下去的射线不是同一台相机；"
                          "票 04 §7 的缺口）。\n%s\n%s"
                          % (expected_pick, PICK_BONE_NAME, where, actual, selected_name,
                             px["raw"], step["raw"]))
            self.assertIn(PICK_BONE_NAME, step["message"], step["raw"])
            self.assertIn("命中", step["message"], step["raw"])
        widget = (px["widget_w"], px["widget_h"])
        assembly = (px["assembly_w"], px["assembly_h"])
        picking = (px["picking_w"], px["picking_h"])
        if pixels_matched:
            self.assertEqual(px["matched"], "1",
                             "装配用的像素（%s）与拾取用的像素（%s）不是同一对（widget=%s）："
                             "票 01 那个常数又回来了？\n%s"
                             % ("x".join(assembly), "x".join(picking), "x".join(widget), px["raw"]))
            self.assertEqual(assembly, widget, px["raw"])
            self.assertEqual(picking, widget,
                             "**拾取**用的像素（%s）不是视口控件那一对（%s）—— 点下去的射线与画出来的"
                             "画面不是同一台相机（票 04 §7 的缺口）：\n%s"
                             % ("x".join(picking), "x".join(widget), px["raw"]))
            self.assertNotEqual(widget, ("0", "0"), px["raw"])
            if pixels_pair is not None:
                self.assertEqual(widget, ("%d" % pixels_pair[0], "%d" % pixels_pair[1]), px["raw"])
        else:
            self.assertEqual(px["matched"], "0",
                             "尺寸为零时 matched 不许是 1（那会把“没有像素”当成绿）：\n%s" % px["raw"])
            self.assertEqual(picking, ("0", "0"), px["raw"])
        timeline = timelines(proc).get(index)
        self.assertIsNotNone(timeline, "第 %d 条 op 少了 [TIMELINE] 行：\n%s" % (index, blob))
        if timeline_matched is not None:
            self.assertEqual(timeline["matched"], "1" if timeline_matched else "0", timeline["raw"])
        if timeline_has_session is not None:
            self.assertEqual(timeline["has_session"], "1" if timeline_has_session else "0",
                             timeline["raw"])
        if no_session_labels:
            live = timeline_live(proc).get(index)
            self.assertIsNotNone(live, "第 %d 条 op 少了 [TIMELINE-LIVE] 行：\n%s" % (index, blob))
            self.assertEqual(live["no_session"], "1",
                             "会话已经空了，时间轴控件的活标签却没说“没有会话”：%s" % live["raw"])
            self.assertEqual(live["frame_label"], "没有会话", live["raw"])
            self.assertEqual(live["slider"], "0",
                             "会话已经空了，滑块却还停在旧位置：%s" % live["raw"])
            self.assertEqual((live["range_start"], live["range_end"]), ("0", "0"), live["raw"])
            self.assertEqual(timeline["has_session"], "0", timeline["raw"])
            self.assertEqual(timeline["matched"], "1", timeline["raw"])
        return step, px, timeline


class PixelsOneSourceTest(ProbeCase):
    """★ 票 07 的头号判据 ★：装配与拾取用的是**同一对**像素（探针并排打出来，逐字相同）。"""

    @classmethod
    def setUpClass(cls):
        cls.pixel, cls.size = pick_pixel("offscreen")
        cls.ops = ["open-model:" + PICK_MODEL, "open-motion:" + PICK_MOTION,
                   "pick:%d,%d" % cls.pixel]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_every_op_keeps_the_assembly_and_the_picking_pixels_identical(self):
        """每一条 op 之后 widget == assembly == picking（并且 == --smoke-test 里控件自己的尺寸）。"""
        for index in range(len(self.ops)):
            self.assert_window_input_invariant(self.proc, index, pixels_pair=self.size)

    def test_the_pixels_are_not_the_old_constant(self):
        """而且**不是**票 01 那个常数（1280x800）—— 那正是本票撤掉的东西（否则这条判据会空转）。"""
        self.assertNotEqual(self.size, (1280, 800),
                            "离线（offscreen）下视口控件居然正好是 1280x800：这条用例的判据会变成空转")
        px = pixels_lines(self.proc)[0]
        self.assertNotEqual((px["picking_w"], px["picking_h"]), ("1280", "800"), px["raw"])

    def test_the_known_bone_is_picked_at_the_pixel_it_projects_to(self):
        """★ 已知骨 + 它投影到的像素 ⇒ 必须命中它自己（像素由 --gizmo-dump 的 pivot_screen 算出来）★"""
        step, px, _ = self.assert_window_input_invariant(
            self.proc, 2, expected_pick=PICK_BONE, pick_pixel_used=self.pixel,
            timeline_matched=True, timeline_has_session=True)
        self.assertIn("像素 (%d, %d)" % self.pixel, step["message"], step["raw"])
        self.assertEqual(px["matched"], "1", px["raw"])


class NewProjectResetTest(ProbeCase):
    """★ 票 07 的第二条 ★：会话清空之后，时间轴 / 面板 / 大纲一起复位
    （判据 [TIMELINE] matched=1 has_session=0 + [TIMELINE-LIVE] 的**活标签**原文）。"""

    @classmethod
    def setUpClass(cls):
        # 顺序有意：先选中骨（于是面板上有东西可复位），**再**擦到第 5 帧（于是"旧行为"复述的
        # 是一个看得见的旧帧号 —— 票 04 的缺口就是它），最后新建工程。
        cls.ops = FIXTURE + ["select:%d" % BONE_PIVOT, "frame:5",
                             "trigger:mmdm_action_new_project"]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_timeline_control_shows_no_session_after_new_project(self):
        """`新建工程` 之后：控件显示"没有会话"、游标 / 滑块回零；[TIMELINE] matched=1 has_session=0。"""
        step, px, timeline = self.assert_window_input_invariant(
            self.proc, 4, timeline_matched=True, timeline_has_session=False,
            no_session_labels=True, pixels_pair=None)
        self.assertEqual(step["command"], "new_project", step["raw"])
        self.assertEqual(timeline["frame"], "0", timeline["raw"])
        self.assertEqual(timeline["slider"], "0", timeline["raw"])
        self.assertIn("has_session=0", step["state"], step["raw"])
        before = timelines(self.proc)[3]
        self.assertEqual((before["matched"], before["has_session"], before["frame"]),
                         ("1", "1", "5"), before["raw"])

    def test_the_panels_go_back_to_no_session(self):
        """面板与大纲同样复位：面板的七个数归零（has_bone=0），大纲 0 行。"""
        panel = props(self.proc)[4]
        outline = outlines(self.proc)[4]
        self.assertEqual(panel["has_bone"], "0", panel["raw"])
        self.assertIn("还没有会话", panel["pose_line"], panel["raw"])
        for key, value in field_map(panel["live"]).items():
            self.assertEqual(float(value), 0.0,
                             "面板还在复述上一次那根骨的数（%s=%s）：%s" % (key, value, panel["raw"]))
        self.assertEqual(outline["rows"], "0", outline["raw"])
        self.assertEqual(outline["row_bone"], "-1", outline["raw"])

    def test_the_session_and_the_viewport_are_really_empty(self):
        step, px, _ = self.assert_window_input_invariant(self.proc, 4, timeline_has_session=False)
        self.assertEqual(step["upload"], "-", step["raw"])
        self.assertEqual(px["assembly_w"], px["widget_w"], px["raw"])
        self.assertEqual(px["picking_w"], px["widget_w"], px["raw"])


class RealWindowPickTest(ProbeCase):
    """★ 票 07 的真窗口正控 ★：拾取用的像素 = 视口控件的真几何（750x651 这种），
    在一根已知骨**投影到的像素**上拾取必须命中它自己。"""

    @classmethod
    def setUpClass(cls):
        cls.pixel, cls.size = pick_pixel("windows")
        cls.ops = ["open-model:" + PICK_MODEL, "open-motion:" + PICK_MOTION,
                   "pick:%d,%d" % cls.pixel]
        cls.proc = run_probe(*cls.ops, platform="windows", timeout=900)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green_and_it_is_a_real_window(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        info = probe_info(self.proc)
        self.assertIsNotNone(info, self.blob)
        self.assertEqual(info["platform"], "windows", info)
        self.assertIn("[OK] gui viewport: requested=d3d11 backend=D3D11", self.blob, self.blob)

    def test_the_known_bone_is_picked_at_the_pixel_it_projects_to(self):
        step, px, _ = self.assert_window_input_invariant(
            self.proc, 2, expected_pick=PICK_BONE, pick_pixel_used=self.pixel,
            timeline_matched=True, timeline_has_session=True, pixels_pair=self.size)
        self.assertIn("像素 (%d, %d)" % self.pixel, step["message"], step["raw"])
        self.assertIn("判据 bone", step["message"], step["raw"])
        self.assertIn("命中 1 根", step["message"], step["raw"])

    def test_the_pixel_comes_from_the_projection_and_lives_inside_the_widget(self):
        """那个像素是**算出来的**（= --gizmo-dump 的 pivot_screen），而且落在视口里面
        （不是只有 1280x800 口径下才在里面的一个点）。"""
        width, height = self.size
        px, py = self.pixel
        self.assertTrue(0 <= px < width and 0 <= py < height,
                        "判据用的像素 %r 不在视口 %dx%d 里 —— 它不是“看得见的那一点”"
                        % (self.pixel, width, height))
        self.assertNotEqual(self.size, (1280, 800), self.blob)


class WindowShotTest(ProbeCase):
    r"""★ --window-shot <png>：真窗口 + 有会话 + 视口像素非零才有一张图 ★
    **它不是判据**（不比对像素、不存基线、不进 tools	est.bat 的判定）：这里只钉接口成立与
    三条**点名拒绝**的失败路径。"""

    @classmethod
    def setUpClass(cls):
        cls.out = tmp_path("window-shot-frame5.png")
        _rm(cls.out)
        cls.ops = FIXTURE + ["frame:5"]
        cls.proc = run_probe(*cls.ops, platform="windows", shot=cls.out, timeout=900)
        cls.blob = text_of(cls.proc)

    def test_the_real_window_shot_is_written_and_the_report_matches_the_file(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        fields = shot_line_of(self.proc)
        self.assertIsNotNone(fields, "没有 [OK] gui screenshot: … 那一行：\n%s" % self.blob)
        self.assertIn("[SHOT] --window-shot", self.blob, self.blob)
        self.assertTrue(os.path.isfile(self.out), "PNG 没有落盘：\n%s" % self.blob)
        self.assertEqual(os.path.normcase(os.path.normpath(fields["path"])),
                         os.path.normcase(os.path.normpath(self.out)), fields)
        self.assertEqual(int(fields["bytes"]), os.path.getsize(self.out), fields)
        self.assertEqual(fields["sha256"], sha256_of(self.out), fields)
        width, height, _depth, _color = png_ihdr(self.out)
        self.assertEqual((width, height), (int(fields["width"]), int(fields["height"])), fields)
        self.assertEqual(fields["platform"], "windows", fields)
        self.assertGreater(int(fields["colors"]), 1, fields)
        self.assertEqual(fields["nonblank"], "true", fields)

    def test_the_shot_is_not_a_judgement_and_not_a_baseline(self):
        """它落在 build/test-tmp 下（仓库的 (a) 类临时目录）—— 不进 git、没有基线 PNG。"""
        self.assertIn(os.path.join(ROOT, "build", "test-tmp"), os.path.abspath(self.out), self.out)
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", os.path.relpath(self.out, ROOT)],
                                 capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        self.assertNotEqual(tracked.returncode, 0,
                            "产物居然被 git 跟踪了（那就是基线了）：%s" % self.out)

    def test_the_shot_without_a_session_is_refused_by_name(self):
        out = tmp_path("must-not-exist-no-session.png")
        _rm(out)
        proc = run_probe("trigger:mmdm_action_new_project", platform="windows", shot=out, timeout=900)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("--window-shot", blob, blob)
        self.assertIn("还没有会话", blob, blob)
        self.assertFalse(os.path.exists(out), "拒绝却还是写了文件：%s" % out)

    def test_the_shot_offscreen_is_refused_by_name(self):
        out = tmp_path("must-not-exist-offscreen.png")
        _rm(out)
        proc = run_probe(*(FIXTURE + ["frame:5"]), shot=out)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("要**真窗口**", blob, blob)
        self.assertIn("offscreen", blob, blob)
        self.assertFalse(os.path.exists(out), "拒绝却还是写了文件：%s" % out)

    def test_the_shot_with_a_zero_viewport_is_refused_by_name(self):
        """★ 尺寸为零 ⇒ 点名拒绝（不拿常数顶上，也不写一张空壳图）★"""
        out = tmp_path("must-not-exist-zero-size.png")
        _rm(out)
        proc = run_probe(*(FIXTURE + ["frame:5"]), shot=out, platform="windows",
                         env={"MMDM_WINDOW_ZERO_VIEWPORT": "1"}, timeout=900)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("尺寸为零", blob, blob)
        self.assertIn("--window-shot", blob, blob)
        self.assertFalse(os.path.exists(out), "拒绝却还是写了文件：%s" % out)


class FailurePathTest(ProbeCase):
    def test_picking_without_a_session_is_refused_by_name(self):
        proc = run_probe("pick:10,10")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, px, _ = self.assert_window_input_invariant(
            proc, 0, ok=False, status="refused", words=("还没有会话",), timeline_has_session=False)
        self.assertEqual(step["command"], "pick", step["raw"])
        self.assertEqual(px["matched"], "1", px["raw"])

    def test_a_zero_viewport_size_is_refused_by_name_and_never_silently_greened(self):
        """★ 尺寸为零：装配与拾取都算不出来 ⇒ **点名拒绝**（0x0 那个数也照样印出来，matched=0）★"""
        proc = run_probe("open-model:" + PICK_MODEL, "assemble",
                         env={"MMDM_WINDOW_ZERO_VIEWPORT": "1"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 已注入", blob, blob)
        step, px, _ = self.assert_window_input_invariant(
            proc, 0, ok=False, status="refused",
            words=("真控件像素", "0x0"), pixels_matched=False)
        self.assertEqual(step["command"], "open_model", step["raw"])
        self.assertEqual((px["picking_w"], px["picking_h"]), ("0", "0"), px["raw"])

    def test_the_shot_flag_alone_is_refused_by_name(self):
        proc = run_gui("--window-shot", tmp_path("alone.png"))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("--window-shot", blob, blob)
        self.assertIn("--window-probe", blob, blob)

    def test_a_shot_without_a_path_is_refused(self):
        proc = run_gui("--window-probe", "--window-op", "trigger:mmdm_action_new_project",
                       "--window-shot")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("--window-shot", blob, blob)


class ContractTest(ProbeCase):
    def test_the_key_widget_contract_is_untouched(self):
        """票 13 的键位契约（key_widgets() 的 13 条）本票**一条都没加**（本票不该加控件）。"""
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=13/13", blob)
        self.assertIn("尺寸+可见性检查 8 个", blob)
        self.assertIn("menus=File,Edit,View,Help", blob)

    def test_the_action_list_is_untouched(self):
        """动作清单的**规模**（本票只加了一个**模式参数** --window-shot，不是菜单动作）。

        ★ 票 09 改了这一格（14 -> 15）★：票 09 按票面要求**新加**了一项菜单动作（View → 物理预览，
        mmdm_action_view_physics，旧 14 项一个字都没动）。这不是本票（07）的契约变了，是清单只增的那一格
        跟着那个新增项走；--window-shot 那一条契约（本票自己的判据）在下面的用例里，没动。
        """
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = {}
        for line in proc.stdout.splitlines():
            match = ACTION_LINE.match(line.strip())
            if match:
                found[match.group("name")] = line.strip()
        # ★ 票 10：15 -> 16（★ 票 10 新加了「对齐会话相机」那一项；旧 15 项一字没动）★
        # ★ 票 09：14 -> 15（新加「物理预览」那一项；旧 14 项一字没动）
        self.assertEqual(len(found), 16, sorted(found))
        self.assertIn("mmdm_action_view_align_camera", found, sorted(found))
        self.assertIn("mmdm_action_view_physics", found, sorted(found))
        self.assertIn("key widgets=13/13", blob, blob)
        self.assertIn("mmdm_action_export_baked_vmd", found, sorted(found))

    def test_the_help_names_the_shot_and_says_it_is_not_a_judgement(self):
        proc = run_gui("--help")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        for word in ("--window-shot", "不是判据", "给眼睛看"):
            self.assertIn(word, blob, blob)

    def test_the_docs_have_a_section_for_the_pixels(self):
        path = os.path.join(ROOT, "docs", "build", "qt-gui.md")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("票 07", text, path)
        for word in ("[PIXELS]", "--window-shot", "test_61", "不是判据", "1280x800"):
            self.assertIn(word, text,
                          "docs/build/qt-gui.md 里没有 '%s'（票 07 的像素口径要写在文档里）" % word)


if __name__ == "__main__":
    unittest.main(verbosity=2)
