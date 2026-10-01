#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 04（.scratch/gui-wiring/issues/04-viewport-and-timeline-binding.md）：
**视口与时间轴真的绑在会话上**（真控件像素 + 真上传账本 + 帧变 / 编辑 / 撤销后重传）。

票 01 如实登记了两条偏离：装配尺寸固定 1280x800、"画面跟着动"用的是**要上传的那批字节**的 sha256
（offscreen 拿不到 RHI ⇒ 上传账本是空的）。本票把这两件事补实：

  ① **真控件像素**：装配（相机矩阵的 aspect）用的是**视口控件自己的 width()/height()**
     （票 01 的 1280x800 常数撤掉了）。判据是**两条独立来源**对账：
        * 探针的 [INFO]/[VIEWPORT] 里的 viewport=WxH == --smoke-test 里 mmdm_viewport 的 size=WxH；
        * 同一条装配口径：--viewport-dump --viewport-size WxH 的 aspect / camera_matrix_sha256
          与探针 [VIEWPORT] 逐字相同（都是**会话相机**：gui/session_camera.h 的唯一实现）。
  ② **真上传账本**（Viewport::uploads()）：**真窗口**（QT_QPA_PLATFORM=windows）下每一条 op 之后
     探针会等一次**真的**上传，然后打 [VIEWPORT] 行（uploads= / upload_fingerprint= / upload_frame=）。
     offscreen 下账本必然是空的 —— 探针把它印成 ledger=unavailable(offscreen)，而且 ledger 那条 op
     **点名拒绝**（"要真窗口"）：空账本**不许**当绿。
  ③ **时间轴**：擦洗第 N 帧 == 从起始帧连续跑到第 N 帧（ADR-0009）；播放的每一滴答走
     TimelineSession::advance()（tick 那条路，控件驱动会话）；末帧**现读**（装载期删掉末帧的键之后
     可见范围跟着变）；帧缓存关掉（$MMDM_WINDOW_NO_FRAME_CACHE=1）逐字节相同（票 15 的判据）。
  ④ **帧变 / 编辑 / 撤销之后同一帧重算**：pose 改一个数（经写回缝）⇒ 要上传的那批字节必须变；
     undo ⇒ **逐字节回到**改之前那一份；redo ⇒ 再回到改之后那一份。

★ 本票在窗口那条路上**实测**并修掉的一个假绿（票面 Comments 有原始输出）★
帧缓存命中时 display_frame() 会跟着请求走，而求值器还停在**上一次真正算过**的那一帧上：
5 -> 8 -> 5 之后交出去的顶点字节属于第 8 帧（缓存关掉时才是对的）。修法是给视口装配一条**唯一**的
口子（TimelineSession::ensure_evaluation_at：真的把求值器带到请求那一帧，同一条 seek_world），
判据是上面 ③ 的第 3 条（"擦洗 == 连续跑到"）与第 4 条（"缓存只是加速器 ⇒ 逐字节相同"）。

缝（与票 01/02/03 同一份定位实现）：**子进程**跑 build/mmdm_gui.exe，只断言退出码与 stdout/stderr；
判"控件真的接上了"读的是**活控件**（视口手里那份要画的东西、时间轴控件的游标、Viewport::uploads()
的真账本），不看像素（GUI 的验收仍然不看像素）。

反证（**真做**：改源码 -> 重建 -> 红 -> 还原 -> 重建 -> 绿；原始输出记在票面 Comments）：
  A 让 set_scene 早于帧号更新（交出去的是**旧帧**的字节）⇒ 「帧变之后指纹必须变」必须红；
  B 让时间轴控件**自己数帧**（不同步会话）⇒ 「控件游标 == 会话那一帧」必须红；
  C 把装配尺寸改回票 01 那个常数（1280x800）⇒ 「探针的 viewport == 控件的 size」必须红。
  三条反证走**同一个**判据函数（assert_viewport_and_timeline_invariant）。

跳过与红的分界（与票 13/14/15 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由里给全部候选与取回命令）；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * 需要完整人物模型的用例走 require_miku() / require_lamb()：**缺了 ⇒ 红**（不 skip）；
  * 真窗口那几条用例（platform=windows）**不是 skip**：真窗口起不来（没有桌面会话 / 没有 windows
    平台插件）就是**红** —— 票 04 的判据（Viewport::uploads() 的真账本）只能在那条路上成立，
    "拿不到真账本"正是本票要消灭的那件事。
"""
import hashlib
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment  # noqa: E402  （定位只有一份：票 13 的实现）
import ground_truth as gt  # noqa: E402

# 会话夹具（随仓库走；缺了是 repo 坏了 ⇒ 红）。
FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_BONES = 4            # 単関節振り子：全ての親 / 支点 / 棒 / 先端
BONE_PIVOT = 1               # 支点 —— 动作只有它有两把键（帧 0 / 帧 40）
FIXTURE_END = 40

TMP = os.path.join(ROOT, "build", "test-tmp", "t62-viewport-timeline")

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS", "MMDM_VIEWPORT_CORRUPT_VERTEX", "MMDM_RHI_BACKEND",
              "MMDM_WINDOW_NO_FRAME_CACHE")

# 空场景的指纹 = sha256（没有顶点、没有索引字节）。"新建工程之后视口清空"那条用它：
# 它**不是**"上传过一次"的字据，而是"上传的那批字节是**空的**"（旧几何不在里面）。
EMPTY_SCENE_FINGERPRINT = hashlib.sha256(b"").hexdigest()

HEX64 = r"[0-9a-f]{64}"

STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) log_delta=(?P<log_delta>-?\d+) "
    r"log_lines=(?P<log_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
# ★ 票 04：每条 op 之后那两行**活控件**的字据（schema 固定；本票的判据都读它们）★
VIEWPORT = re.compile(
    r"^\[VIEWPORT\] window op (?P<index>\d+) viewport=(?P<width>\d+)x(?P<height>\d+) "
    r"session_frame=(?P<session_frame>-?\d+) scene_frame=(?P<scene_frame>-?\d+) "
    r"scene_upload=(?P<scene_upload>\S+) conclusion_frame=(?P<conclusion_frame>-?\d+) "
    r"conclusion_upload=(?P<conclusion_upload>\S+) aspect=(?P<aspect>\S+) camera=(?P<camera>\S+) "
    r"uploads=(?P<uploads>\d+) upload_fingerprint=(?P<upload_fingerprint>\S+) "
    r"upload_frame=(?P<upload_frame>-?\d+) upload_vertex_bytes=(?P<upload_vertex_bytes>\d+) "
    r"dirty=(?P<dirty>[01]) ledger=(?P<ledger>\S+) flushed=(?P<flushed>[01])$")
TIMELINE = re.compile(
    r"^\[TIMELINE\] window op (?P<index>\d+) slider=(?P<slider>-?\d+) frame=(?P<frame>-?\d+) "
    r"session_frame=(?P<session_frame>-?\d+) matched=(?P<matched>[01]) start=(?P<start>-?\d+) "
    r"end=(?P<end>-?\d+) load_end=(?P<load_end>-?\d+) playing=(?P<playing>[01]) "
    r"has_session=(?P<has_session>[01]) cache=(?P<cache>\S+) error=(?P<error>.*)$")
PROBE_INFO = re.compile(
    r"^\[INFO\] gui window probe: platform=(?P<platform>\S+) window=(?P<window>\S+) "
    r"viewport=(?P<width>\d+)x(?P<height>\d+) ")
SMOKE_VIEWPORT = re.compile(
    r"^\[OK\]\s+mmdm_viewport \[[^\]]*\]: visible=1 size=(?P<width>\d+)x(?P<height>\d+)$")
DUMP_CAMERA = re.compile(
    r"aspect=(?P<aspect>\S+) camera_matrix_sha256=(?P<camera>[0-9a-f]{64})")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")


# ---------------------------------------------------------------- 子进程入口
def run_probe(*ops, **kwargs):
    """跑一次 --window-probe（与票 01/02/03 同一份形状：<Qt>/bin 前置、清注入、按 platform 设平台）。

    ★ 票 09 ★：profile= 是这次会话的物理 profile（默认 "none"）。本文件的判据（视口绑定 / 上传账本 /
    播放 / 缓存只是加速器）判的不是"跑不跑物理"，票 09 之前它跑的就是 profile=none 的会话 ⇒ 默认给
    none，现场与代价都不变。"窗口默认跑物理"那条判据在 tests/test_65_physics_in_the_window.py。
    """
    timeout = kwargs.pop("timeout", 900)
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("run_probe 收到多余的关键字参数：%r" % (kwargs,))
    argv = ["--window-probe"]
    if profile is not None:
        argv += ["--profile", profile]
    for op in ops:
        argv += ["--window-op", op]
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
    """跑一次 mmdm_gui（原样命令行：--smoke-test / --viewport-dump / --help 那些）。"""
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


def viewports(proc):
    return _line_map(proc, VIEWPORT)


def timelines(proc):
    return _line_map(proc, TIMELINE)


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


def actions(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


def dump_camera(proc):
    """--viewport-dump 的 aspect / camera_matrix_sha256（同一条装配口径的**独立**生产者）。"""
    text = text_of(proc)
    match = DUMP_CAMERA.search(text)
    return (match.group("aspect"), match.group("camera")) if match else (None, None)


def dump_path(name):
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    return os.path.join(TMP, name)


FIXTURE = ["open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION]


# ---------------------------------------------------------------- ★ 唯一判据函数（三条反证共用）★
class ProbeCase(unittest.TestCase):
    """判据函数住在这里（正控与三条反证 A / B / C 都调它 —— 票面要求「共用同一个判据函数」）。"""

    def assert_viewport_and_timeline_invariant(self, proc, index, *, previous=None, ok=True,
                                               status=None, log_delta="1", words=(),
                                               scene_upload=None, upload=None, ledger=None,
                                               timeline_matched=None, timeline_has_session=None,
                                               uploads_after=None, expect_bytes_changed=None,
                                               advanced_by=None):
        """票 04 对**一条 op 之后**的判据（六条；每一条都是会红的路）：

          ① log_delta == 1 —— 这一条真的接到了会话上；
          ② ok / status / 点名（words 每一句都逐字在 message 里）；
          ③ **帧号**：控件里那一份（视口手里的 scene / 时间轴控件的游标）== 会话**此刻**那一帧
             —— 「时间轴自己数帧、不同步会话」在这里红（**反证 B**）；
          ④ **字节**：控件里的指纹 == 结论里的指纹（逐字；'-' 也是）；
          ⑤ **帧变了 ⇒ 指纹必须变**（与上一条 op 比）—— 「交出去旧帧的字节」在这里红（**反证 A**）；
          ⑥ 真窗口那半：ledger=real + flushed=1 + uploads 在长（offscreen 下 ledger=unavailable）。
        """
        blob = text_of(proc)
        step = steps(proc).get(index)
        viewport = viewports(proc).get(index)
        timeline = timelines(proc).get(index)
        self.assertIsNotNone(step, "探针没有打出第 %d 条 op 的 [STEP] 行：\n%s" % (index, blob))
        self.assertIsNotNone(viewport, "第 %d 条 op 少了 [VIEWPORT] 行：\n%s" % (index, blob))
        self.assertIsNotNone(timeline, "第 %d 条 op 少了 [TIMELINE] 行：\n%s" % (index, blob))

        # ① 恰好一行命令日志
        self.assertEqual(step["log_delta"], log_delta,
                         "op '%s' 让命令日志长了 %s 行（期望 %s 行）—— 这一条没接到会话上？：\n%s"
                         % (step["op"], step["log_delta"], log_delta, step["raw"]))
        # ② ok / status / 点名
        self.assertEqual(step["ok"], "1" if ok else "0", step["raw"])
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        for word in words:
            self.assertIn(word, step["message"],
                          "op '%s' 的点名里没有 '%s'（失败路径必须点名）：\n%s"
                          % (step["op"], word, step["raw"]))
        # ③ 帧变了 ⇒ 指纹必须变（**反证 A 的落点**）
        #
        # 为什么这一条排在帧号那一条前面：**交出去旧帧字节**的那种缺陷（set_scene 早于帧号更新）
        # 会让"会话已经换帧了、控件手里却还是上一帧那一批"—— 这里要指出来的正是**字节没变**。
        # 判据的参照是**会话**那一帧（不是结论里的帧号：结论里的帧号本身也可能是旧的）。
        session_frame = viewport["session_frame"]
        if previous is not None and previous["conclusion_upload"] != "-" and \
                viewport["conclusion_upload"] != "-":
            changed = previous["session_frame"] != session_frame
            if expect_bytes_changed is not None:
                changed = expect_bytes_changed
            if changed:
                self.assertNotEqual(previous["conclusion_upload"], viewport["conclusion_upload"],
                                    "会话从第 %s 帧换到第 %s 帧，要上传的那批字节却一个字节都没变 —— "
                                    "交出去的是**上一帧**的字节（set_scene 早于帧号更新？）\n上一条：%s\n"
                                    "这一条：%s"
                                    % (previous["session_frame"], session_frame,
                                       previous["raw"], viewport["raw"]))
            elif expect_bytes_changed is False:
                self.assertEqual(previous["conclusion_upload"], viewport["conclusion_upload"],
                                 viewport["raw"])
        # ④ 帧号：控件里的 / 结论里的 / 会话此刻那一帧必须是同一个数
        if step["ok"] == "1" and session_frame != "-1":
            self.assertEqual(viewport["conclusion_frame"], session_frame,
                             "结论里的帧（%s）不是会话此刻那一帧（%s）—— 交出去的是**旧帧**的字节？\n%s"
                             % (viewport["conclusion_frame"], session_frame, viewport["raw"]))
            if viewport["scene_upload"] != "-":
                self.assertEqual(viewport["scene_frame"], session_frame,
                                 "视口控件手里那一份是第 %s 帧的，会话此刻在第 %s 帧：\n%s"
                                 % (viewport["scene_frame"], session_frame, viewport["raw"]))
                if int(viewport["uploads"]) > 0:
                    # （offscreen 下账本必然是空的 ⇒ 这一格没有"最后一次上传"可言 —— 它由
                    #   ledger 那条 op **点名拒绝**，不是在这里静默放过。）
                    self.assertEqual(viewport["upload_frame"], session_frame,
                                     "上传账本里最后一次是第 %s 帧的，会话此刻在第 %s 帧：\n%s"
                                     % (viewport["upload_frame"], session_frame, viewport["raw"]))
            self.assertEqual(timeline["session_frame"], session_frame, timeline["raw"])
            if timeline["has_session"] == "1":
                self.assertEqual(timeline["matched"], "1",
                                 "时间轴控件的游标（%s）与会话那一帧（%s）不是同一个——"
                                 "**控件自己数帧**？\n%s"
                                 % (timeline["frame"], session_frame, timeline["raw"]))
        # ④a 像素那一格：结论里那份字节的 aspect 必须就是**控件那一对像素**的比
        #     （票 01 的 1280x800 常数一回来，这一格就红：装配画的不是这个控件那么大的画面）。
        if viewport["conclusion_upload"] != "-" and viewport["aspect"] != "-":
            width = int(viewport["width"])
            height = int(viewport["height"])
            self.assertAlmostEqual(float(viewport["aspect"]), width / float(height), delta=1e-6,
                                   msg="装配用的 aspect=%s 与视口控件的像素 %dx%d 不是同一对"
                                       "（票 01 那个常数又回来了？）\n%s"
                                       % (viewport["aspect"], width, height, viewport["raw"]))
        # ④b 播放那一格：控件的 n 个滴答必须**真的**推着**会话**往前走（= 控件帧 == 会话帧）。
        #     控件自己数帧（只动它自己的游标、不调会话的 advance()）在这里红：会话留在原地。
        if advanced_by is not None and previous is not None:
            expected = int(previous["session_frame"]) + advanced_by
            self.assertEqual(int(session_frame), expected,
                             "时间轴控件的 %d 个滴答没有**真的**推着会话走：会话从第 %s 帧到了第 %s 帧"
                             "（期望第 %d 帧）—— 控件在自己数帧（不同步会话）？\n上一条：%s\n这一条：%s"
                             % (advanced_by, previous["session_frame"], session_frame, expected,
                                previous["raw"], viewport["raw"]))
        # ⑤ 字节：控件里那一份 == 结论里那一份（逐字；'-' 也是）
        self.assertEqual(viewport["scene_upload"], viewport["conclusion_upload"],
                         "视口控件手里那份（%s）与结论里那份（%s）不是同一批 —— "
                         "控件与探针读的必须是**同一份**装配。\n%s"
                         % (viewport["scene_upload"], viewport["conclusion_upload"], viewport["raw"]))
        self.assertEqual(step["upload"] != "-", viewport["conclusion_upload"] != "-", step["raw"])
        if viewport["conclusion_upload"] != "-":
            self.assertRegex(viewport["conclusion_upload"], "^%s$" % HEX64, viewport["raw"])
            self.assertEqual(viewport["conclusion_upload"], step["upload"], viewport["raw"])
        # ⑥ 真上传账本那一格（ledger=real 的期待由调用方给）
        if ledger is not None:
            self.assertEqual(viewport["ledger"], ledger, viewport["raw"])
        if ledger == "real":
            # 真窗口下这一条 op 之后控件**不许还脏**（= 要画的那批字节已经在 GPU 上了）。
            # flushed=1 只说明"探针为这一条 op 等过一次上传"——字节没变的那条 op（例如只有帧号没变、
            # 或者只是读账本）不会标脏，也就没有可等的（它不是失败；失败在探针那一侧早就 rc=1 了）。
            self.assertEqual(viewport["dirty"], "0", viewport["raw"])
            self.assertRegex(viewport["upload_fingerprint"], "^%s$" % HEX64, viewport["raw"])
            self.assertGreaterEqual(int(viewport["uploads"]), 1, viewport["raw"])
        if scene_upload is not None:
            self.assertEqual(viewport["scene_upload"], scene_upload, viewport["raw"])
        if upload is not None:
            self.assertEqual(viewport["conclusion_upload"], upload, viewport["raw"])
        if timeline_matched is not None:
            self.assertEqual(timeline["matched"], "1" if timeline_matched else "0", timeline["raw"])
        if timeline_has_session is not None:
            self.assertEqual(timeline["has_session"], "1" if timeline_has_session else "0",
                             timeline["raw"])
        if uploads_after is not None:
            self.assertGreaterEqual(int(viewport["uploads"]), uploads_after, viewport["raw"])
        return step, viewport, timeline


# ---------------------------------------------------------------- ① 真控件像素
class ViewportPixelTest(ProbeCase):
    """装配用的是**视口控件自己的**像素（票 01 的 1280x800 常数撤掉了）。"""

    def test_the_offscreen_probe_uses_the_widget_geometry(self):
        """探针报的 viewport=WxH == --smoke-test 里 mmdm_viewport 的 size=WxH（两条独立来源）。"""
        smoke = run_gui("--smoke-test")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        size = smoke_viewport_size(smoke)
        self.assertIsNotNone(size, "冒烟里没有 mmdm_viewport 的尺寸行：\n%s" % text_of(smoke))
        proc = run_probe(*(FIXTURE + ["frame:5"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        info = probe_info(proc)
        self.assertEqual((int(info["width"]), int(info["height"])), size,
                         "探针报的视口像素 %sx%s != 冒烟里控件的 size=%dx%d（**真控件像素**那条线断了）：\n%s"
                         % (info["width"], info["height"], size[0], size[1], info))
        for line in viewports(proc).values():
            self.assertEqual((int(line["width"]), int(line["height"])), size, line["raw"])
        # 而且**不是**票 01 那个常数（1280x800）—— 那正是本票撤掉的东西
        self.assertNotEqual(size, (1280, 800),
                            "离线（offscreen）下视口控件居然正好是 1280x800：这条用例的判据会变成空转"
                            "（换一个窗口尺寸再看）")

    def test_the_assembly_agrees_with_the_viewport_dump_on_the_same_pixels(self):
        """同一条装配口径：--viewport-dump --viewport-size WxH 的 aspect / camera_matrix_sha256
        与探针 [VIEWPORT] 逐字相同（两边都是**会话相机**的唯一实现）。"""
        smoke = run_gui("--smoke-test")
        size = smoke_viewport_size(smoke)
        self.assertIsNotNone(size, text_of(smoke))
        proc = run_probe(*(FIXTURE + ["frame:5"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        line = viewports(proc)[2]
        dump = run_gui("--viewport-dump", dump_path("dump-5.json"),
                       "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                       "--frame", "5", "--viewport-size", "%dx%d" % size)
        self.assertEqual(dump.returncode, 0, text_of(dump))
        aspect, camera = dump_camera(dump)
        self.assertEqual(line["aspect"], aspect,
                         "探针的 aspect=%s 与 --viewport-dump --viewport-size %dx%d 的 %s 不同 —— "
                         "装配没有用真控件像素（票 01 那个常数又回来了？）\n%s"
                         % (line["aspect"], size[0], size[1], aspect, line["raw"]))
        self.assertEqual(line["camera"], camera,
                         "两边的会话相机矩阵不是同一份（%s vs %s）\n%s"
                         % (line["camera"], camera, line["raw"]))
        # 期望值不是自己造的：这一帧的 aspect 就是控件的 W/H（探针印的是 %.9g 的 **float32**
        # 商，Python 这里是 double ⇒ 逐位相等不成立，差在 float32 的精度上（1e-7 量级））。
        self.assertAlmostEqual(float(aspect), size[0] / float(size[1]), delta=1e-6, msg=line["raw"])

    def test_a_real_window_probe_also_uses_its_own_widget_geometry(self):
        """真窗口（platform=windows）里控件的几何与离线**不同**（菜单栏/时间轴/dock 挤掉的不一样），
        探针必须报**那一个**。"""
        smoke = run_gui("--smoke-test", platform="windows")
        self.assertEqual(smoke.returncode, 0, text_of(smoke))
        size = smoke_viewport_size(smoke)
        self.assertIsNotNone(size, text_of(smoke))
        proc = run_probe(*(FIXTURE + ["frame:5"]), platform="windows")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        info = probe_info(proc)
        self.assertEqual(info["platform"], "windows", info)
        self.assertEqual((int(info["width"]), int(info["height"])), size,
                         "真窗口里探针报的 %sx%s != 冒烟里控件的 size=%dx%d：\n%s"
                         % (info["width"], info["height"], size[0], size[1], info))


# ---------------------------------------------------------------- ② 擦洗 / 播放 / 缓存
class ScrubbingTest(ProbeCase):
    """时间轴控件挂的是**同一份**会话：擦洗 == 连续跑到（ADR-0009）、播放走 advance()、末帧现读。"""

    def test_scrubbing_moves_the_bytes_and_the_widget_follows(self):
        proc = run_probe(*(FIXTURE + ["frame:5", "frame:9", "frame:0"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        seen = []
        for index in range(5):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(
                proc, index, previous=previous)
            if viewport["conclusion_upload"] != "-":
                seen.append(viewport["conclusion_upload"])
            previous = viewport
        self.assertGreaterEqual(len(set(seen)), 3,
                                "一次擦洗都没让要上传的那批字节变过（画面不跟着动）：%s" % seen)
        self.assertNotEqual(viewports(proc)[2]["conclusion_upload"],
                            viewports(proc)[3]["conclusion_upload"], "第 5 帧与第 9 帧的字节相同？")

    def test_scrubbing_to_n_equals_running_from_the_start_to_n(self):
        """ADR-0009：擦到第 N 帧 == 从起始帧**连续跑**到第 N 帧（两条路的字节必须逐字相同）。"""
        direct = run_probe(*(FIXTURE + ["frame:5"]))
        walked = run_probe(*(FIXTURE + ["frame:1", "frame:2", "frame:3", "frame:4", "frame:5"]))
        self.assertEqual(direct.returncode, 0, text_of(direct))
        self.assertEqual(walked.returncode, 0, text_of(walked))
        self.assertEqual(viewports(direct)[2]["conclusion_upload"],
                         viewports(walked)[6]["conclusion_upload"],
                         "直接擦到第 5 帧与连续跑到第 5 帧的字节不同：\n%s\n%s"
                         % (viewports(direct)[2]["raw"], viewports(walked)[6]["raw"]))
        rewound = run_probe(*(FIXTURE + ["frame:5", "frame:8", "frame:5"]))
        self.assertEqual(rewound.returncode, 0, text_of(rewound))
        self.assertEqual(viewports(rewound)[4]["conclusion_upload"],
                         viewports(direct)[2]["conclusion_upload"],
                         "5 -> 8 -> 5 之后交出去的不是第 5 帧的字节（帧缓存命中时求值器还停在第 8 帧上"
                         "—— 这就是本票在窗口那条路实测到的那个假绿）：\n%s" % viewports(rewound)[4]["raw"])

    def test_the_frame_cache_only_accelerates_bit_for_bit(self):
        """票 15 的判据（**复用**，不另写一份）：帧缓存只是加速器 —— 关掉它每一步的字节都必须一样。"""
        ops = ["frame:5", "frame:8", "frame:2", "frame:5"]
        cached = run_probe(*(FIXTURE + ops))
        uncached = run_probe(*(FIXTURE + ops), env={"MMDM_WINDOW_NO_FRAME_CACHE": "1"})
        self.assertEqual(cached.returncode, 0, text_of(cached))
        self.assertEqual(uncached.returncode, 0, text_of(uncached))
        left = [viewports(cached)[i]["conclusion_upload"] for i in sorted(viewports(cached))]
        right = [viewports(uncached)[i]["conclusion_upload"] for i in sorted(viewports(uncached))]
        self.assertEqual(len(left), len(right), text_of(uncached))
        self.assertEqual(left, right,
                         "帧缓存关掉之后要上传的那批字节变了（它只是加速器）：\n%s\n%s"
                         % (left, right))

    def test_playback_advances_the_session_and_the_viewport_follows(self):
        """播放的每一滴答走 TimelineSession::advance()（**控件**驱动会话），视口的字节也跟着走。"""
        proc = run_probe(*(FIXTURE + ["frame:5", "play:3"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        _, play_view, play_time = self.assert_viewport_and_timeline_invariant(proc, 3,
                                                                            previous=viewports(proc)[2],
                                                                            advanced_by=3)
        self.assertEqual(play_view["conclusion_frame"], "8", play_view["raw"])
        self.assertEqual(play_time["frame"], "8", play_time["raw"])
        self.assertEqual(play_time["playing"], "0", play_time["raw"])
        step = steps(proc)[3]
        self.assertIn("3 个滴答", step["message"], step["raw"])
        self.assertIn("5 -> 8", step["message"], step["raw"])
        self.assertNotEqual(viewports(proc)[2]["conclusion_upload"], play_view["conclusion_upload"],
                            play_view["raw"])

    def test_playback_pauses_at_the_live_end(self):
        """播放到末尾必须**暂停**（不回绕、不越界）—— 控件报的游标与会话那一帧仍然一致。"""
        proc = run_probe(*(FIXTURE + ["frame:%d" % FIXTURE_END, "play:3"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        _, view, time = self.assert_viewport_and_timeline_invariant(proc, 3,
                                                                  previous=viewports(proc)[2])
        self.assertEqual(view["conclusion_frame"], str(FIXTURE_END), view["raw"])
        self.assertEqual(time["frame"], str(FIXTURE_END), time["raw"])
        self.assertEqual(time["playing"], "0", time["raw"])

    def test_the_live_end_follows_the_edit(self):
        """末帧**现读**：编辑删掉末帧的键（$MMDM_TIMELINE_SHRINK_LAST_FRAME=1 走唯一的写回缝）之后，
        时间轴控件的可见范围必须**跟着变**（620 -> 615），而不是停在别处的一个常数上。

        真资产（require_miku：**缺了红**）：这份动作（assets/fixtures/shrinkable-tail.vmd）的活范围
        可收缩 —— 620 是它的记录，615 是删掉末帧的键之后的重算（票 36 的 (ii) 用的就是这一对）。
        ★ 如实登记 ★：窗口这条路里"装载期的那次编辑"发生在装载**过程内**，于是 AppSession 的装载记录
        （load_end）也跟着是 615（CLI 的 --timeline-probe 那条路记录的是 620）—— 两值在这里相同，
        但**范围跟着编辑变了**这一件事是真的（620 -> 615 由下面两个跑法比出来）。
        """
        model = os.path.relpath(gt.require_miku(), ROOT)
        tail = "assets/fixtures/shrinkable-tail.vmd"
        clean = run_probe("open-model:" + model, "open-motion:" + tail, "frame:0")
        self.assertEqual(clean.returncode, 0, text_of(clean))
        shrunk = run_probe("open-model:" + model, "open-motion:" + tail, "frame:0",
                           env={"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1"})
        self.assertEqual(shrunk.returncode, 0, text_of(shrunk))
        before = timelines(clean)[2]
        after = timelines(shrunk)[2]
        self.assertEqual(before["end"], before["load_end"],
                         "没有编辑时两个末帧必须相同（旧语义在「没有编辑」这一侧没变）：%s" % before["raw"])
        self.assertEqual(before["end"], "620", before["raw"])
        self.assertEqual(after["end"], "615",
                         "编辑删掉末帧的键之后，控件的可见范围必须跟着**活**范围（615）：%s" % after["raw"])
        self.assertEqual(after["load_end"], "615", after["raw"])
        self.assertLess(int(after["end"]), int(before["end"]),
                        "编辑删掉末帧的键之后范围一点都没变：%s" % after["raw"])

    def test_a_real_character_and_a_real_motion_follow_the_scrub(self):
        """真资产（require_miku / require_lamb：**缺了红**，不 skip）：206 根骨 + 活范围 7191。"""
        model = os.path.relpath(gt.require_miku(), ROOT)
        motion = os.path.relpath(gt.require_lamb(), ROOT)
        proc = run_probe("open-model:" + model, "open-motion:" + motion, "frame:0", "frame:10")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        for index in range(4):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, previous=previous)
            previous = viewport
        self.assertIn("bones=206", steps(proc)[0]["state"], steps(proc)[0]["raw"])
        self.assertNotEqual(viewports(proc)[2]["conclusion_upload"],
                            viewports(proc)[3]["conclusion_upload"],
                            "真资产第 0 帧与第 10 帧的字节相同？")


# ---------------------------------------------------------------- ③ 帧变 / 编辑 / 撤销之后同一帧重算
class EditReassemblyTest(ProbeCase):
    """编辑让缓存与世界作废 ⇒ 必须**同一帧重算**再装配；交出去的不能是编辑前那份。"""

    def test_an_edit_and_its_undo_reassemble_at_the_same_frame(self):
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "frame:0", "pose:pz:2", "undo", "redo"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        previous = None
        for index in range(2, 7):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, previous=previous)
            previous = viewport
        before = viewports(proc)[3]["conclusion_upload"]     # frame:0
        edited = viewports(proc)[4]["conclusion_upload"]     # pose:pz:2
        undone = viewports(proc)[5]["conclusion_upload"]     # undo
        redone = viewports(proc)[6]["conclusion_upload"]     # redo
        self.assertNotEqual(before, edited,
                            "改一个数之后要上传的那批字节没变（编辑没有让缓存与世界作废 ⇒ "
                            "画面上还是编辑前那一份）：\n%s" % viewports(proc)[4]["raw"])
        self.assertEqual(before, undone,
                         "撤销之后没有逐字节回到改之前那一份：\n%s" % viewports(proc)[5]["raw"])
        self.assertEqual(edited, redone, viewports(proc)[6]["raw"])
        self.assertEqual(viewports(proc)[4]["conclusion_frame"], viewports(proc)[5]["conclusion_frame"],
                         "编辑之后帧号不许漂（同一帧重算）：\n%s" % viewports(proc)[5]["raw"])

    def test_the_assemble_op_names_the_pixels_it_used(self):
        """装配那条命令点名它用的是**哪一对像素**（探针的 viewport=WxH 与它是同一对）。"""
        proc = run_probe(*(FIXTURE + ["frame:6", "assemble"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 3, previous=viewports(proc)[2])
        self.assertIn("装配：会话第 6 帧", step["message"], step["raw"])
        self.assertIn("视口 %sx%s" % (viewport["width"], viewport["height"]), step["message"],
                      step["raw"])
        self.assertEqual(viewport["conclusion_upload"], viewports(proc)[2]["conclusion_upload"],
                         viewport["raw"])


# ---------------------------------------------------------------- ④ 失败路径（每条都点名）
class FailurePathTest(ProbeCase):
    """没有会话就装配 / 帧越界 / offscreen 要真账本 ⇒ 全部**点名拒绝**（不许静默给空账本当绿）。"""

    def test_assembling_without_a_session_is_refused_by_name(self):
        proc = run_probe("assemble")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 0, ok=False, status="refused", words=("装配", "还没有会话"),
            scene_upload="-", timeline_has_session=False)
        self.assertEqual(step["command"], "assemble_viewport", step["raw"])
        self.assertEqual(viewport["conclusion_upload"], "-", viewport["raw"])

    def test_assembling_after_a_new_project_does_not_leave_a_scene(self):
        """同一件事的另一面：拒绝之后控件手里仍然是**空**场景（没有半张旧几何）。"""
        proc = run_probe("open-model:" + FIXTURE_MODEL, "trigger:mmdm_action_new_project", "assemble")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 2, ok=False, status="refused", words=("还没有会话",), previous=viewports(proc)[1],
            scene_upload="-", timeline_has_session=False)

    def test_a_frame_out_of_range_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + ["frame:%d" % (FIXTURE_END + 1)]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 2, ok=False, status="refused",
            words=("第 %d 帧不在" % (FIXTURE_END + 1), "[0, %d]" % FIXTURE_END),
            previous=viewports(proc)[1])
        self.assertEqual(viewports(proc)[2]["session_frame"], "0", viewports(proc)[2]["raw"])

    def test_playing_without_a_session_is_refused_by_name(self):
        proc = run_probe("play:3")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_viewport_and_timeline_invariant(
            proc, 0, ok=False, status="refused", words=("播放", "还没有会话"))

    def test_asking_for_the_real_upload_ledger_offscreen_is_refused_by_name(self):
        """★ 本票的头号失败路径 ★：无头下 ledger **点名说清"要真窗口"**，
        空账本（uploads=0）不许静默当绿。"""
        proc = run_probe(*(FIXTURE + ["frame:5", "ledger"]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, viewport, _ = self.assert_viewport_and_timeline_invariant(
            proc, 3, ok=False, status="refused",
            words=("要**真窗口**", "offscreen", "一次上传都不会发生", "空账本**不是**绿"),
            previous=viewports(proc)[2], ledger="unavailable(offscreen)")
        self.assertEqual(viewport["uploads"], "0", viewport["raw"])
        self.assertEqual(step["command"], "upload_ledger", step["raw"])

    def test_a_bad_op_is_refused_at_parse_time(self):
        proc = run_probe(*(FIXTURE + ["play:0"]))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("play:<n>", blob, blob)
        self.assertIn("assemble", blob, blob)   # 语法清单里必须看得见新 op
        self.assertIn("ledger", blob, blob)


# ---------------------------------------------------------------- ⑤ 真窗口（真上传账本）
class RealWindowUploadTest(ProbeCase):
    """★ 本票的头号正控 ★：真窗口（QT_QPA_PLATFORM=windows）里 Viewport::uploads() 的**真账本**：
    initialize() 的 D3D11 断言照旧；擦到第 5 帧之后**次数与指纹都变**；新建工程之后视口清空。"""

    def test_the_uploads_follow_the_scrub_and_clear_on_new_project(self):
        proc = run_probe(*(FIXTURE + ["frame:5", "ledger",
                                     "trigger:mmdm_action_new_project", "ledger"]),
                         platform="windows", timeout=900)
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        info = probe_info(proc)
        self.assertEqual(info["platform"], "windows", info)
        # ① initialize() 的 D3D11 断言照旧（真窗口那条路的前提）
        self.assertIn("[OK] gui viewport: requested=d3d11 backend=D3D11", blob, blob)
        # ② 每一条 op 之后都真的传上去了（ledger=real + flushed=1 + 次数在长）
        uploads = []
        for index in range(6):
            _, viewport, _ = self.assert_viewport_and_timeline_invariant(proc, index, ledger="real")
            uploads.append(int(viewport["uploads"]))
        for left, right in zip(uploads, uploads[1:]):
            self.assertLessEqual(left, right, "真窗口下上传次数不许倒退：%s" % uploads)
        self.assertGreater(uploads[2], uploads[1],
                           "真窗口里从 open-motion 到 frame:5 之间**一次都没多传**：%s" % uploads)
        # ③ 擦到第 5 帧：次数与**指纹**都变
        self.assertNotEqual(viewports(proc)[2]["upload_fingerprint"],
                            viewports(proc)[1]["upload_fingerprint"],
                            "擦到第 5 帧之后 Viewport::uploads() 的指纹没变（画面没跟着动）：\n%s"
                            % viewports(proc)[2]["raw"])
        # ④ ledger 那条 op：真账本有账（>=1 次、点名 platform=windows）
        ledger_step = steps(proc)[3]
        self.assertEqual(ledger_step["ok"], "1", ledger_step["raw"])
        self.assertIn("**真的**上传了", ledger_step["message"], ledger_step["raw"])
        self.assertIn("platform=windows", ledger_step["message"], ledger_step["raw"])
        self.assertEqual(ledger_step["message"].split("上传了 ")[1].split(" 次")[0],
                         viewports(proc)[3]["uploads"], ledger_step["raw"])
        # ⑤ 新建工程之后视口清空：控件手里没有几何，账本里最后一批是**空**的（旧画面不在了）
        self.assert_viewport_and_timeline_invariant(proc, 5, ledger="real", scene_upload="-",
                                                    timeline_has_session=False)
        self.assertEqual(viewports(proc)[5]["upload_fingerprint"], EMPTY_SCENE_FINGERPRINT,
                         "新建工程之后上传的那批字节不是空的（旧几何还在）：\n%s"
                         % viewports(proc)[5]["raw"])
        self.assertEqual(viewports(proc)[5]["upload_vertex_bytes"], "0", viewports(proc)[5]["raw"])
        self.assertIn(EMPTY_SCENE_FINGERPRINT, steps(proc)[5]["message"], steps(proc)[5]["raw"])

    def test_the_real_window_geometry_is_the_widgets_and_the_dump_agrees(self):
        """真窗口里也走同一条装配口径：探针的 viewport=WxH（控件几何）与 --viewport-dump
        --viewport-size WxH 的 aspect / 相机指纹逐字相同。"""
        smoke = run_gui("--smoke-test", platform="windows")
        size = smoke_viewport_size(smoke)
        self.assertIsNotNone(size, text_of(smoke))
        proc = run_probe(*(FIXTURE + ["frame:5"]), platform="windows", timeout=900)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        line = viewports(proc)[2]
        self.assertEqual((int(line["width"]), int(line["height"])), size, line["raw"])
        dump = run_gui("--viewport-dump", dump_path("dump-real.json"),
                       "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                       "--frame", "5", "--viewport-size", "%dx%d" % size)
        self.assertEqual(dump.returncode, 0, text_of(dump))
        aspect, camera = dump_camera(dump)
        self.assertEqual(line["aspect"], aspect, line["raw"])
        self.assertEqual(line["camera"], camera, line["raw"])


# ---------------------------------------------------------------- ⑥ 契约（不弄红别人的票）
class ContractTest(ProbeCase):
    def test_the_key_widget_contract_is_untouched(self):
        """票 13 的键位契约（key_widgets() 的 13 条）本票**一条都没加**：13/13 与它的每一处钉照旧。"""
        proc = run_gui("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=13/13", blob)
        self.assertIn("尺寸+可见性检查 8 个", blob)
        self.assertIn("menus=File,Edit,View,Help", blob)

    def test_the_action_list_is_untouched(self):
        """动作清单的**规模**只有票 09 新加的那一项（15）——票 04 加的两个 op（assemble / ledger）
        **不是**菜单项。

        ★ 票 05 ★：本文件原来还钉着"Export 那一格还是票 05 的点名拒绝"——那一票到了 ⇒ 那一格现在是 0，
        这一条改成"它已经不是 not-implemented 了"。
        ★ 票 09 ★：票 09 **新加**了「物理预览」那一项（旧 14 项一字不改）⇒ 规模 14 -> 15。
        ★ 票 10 ★：票 10 **新加**了「对齐会话相机」那一项（旧 15 项一字不改）⇒ 规模 15 -> 16。
        """
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = actions(proc)
        self.assertEqual(len(found), 16, sorted(found))
        self.assertIn("mmdm_action_view_align_camera", found, sorted(found))
        self.assertEqual(found["mmdm_action_export_baked_vmd"]["ticket"], "0",
                         found["mmdm_action_export_baked_vmd"])
        self.assertNotIn("这一票还没做（票 05）", blob, blob)
        names = [action["objectName"] for action in found.values()]
        for op_name in ("assemble", "ledger", "play"):
            self.assertNotIn(op_name, names, names)

    def test_the_help_lists_the_new_ops_and_says_they_need_a_real_window(self):
        proc = run_gui("--help")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        for word in ("assemble", "ledger", "play:<滴答数>", "要真窗口"):
            self.assertIn(word, blob, blob)

    def test_the_docs_have_a_section_for_the_binding(self):
        path = os.path.join(ROOT, "docs", "build", "qt-gui.md")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("票 04", text, path)
        for word in ("Viewport::uploads()", "QT_QPA_PLATFORM=windows", "viewport=WxH"):
            self.assertIn(word, text,
                          "docs/build/qt-gui.md 里没有 '%s'（票 04 的绑定与判据必须写在文档里）" % word)


if __name__ == "__main__":
    unittest.main(verbosity=2)
