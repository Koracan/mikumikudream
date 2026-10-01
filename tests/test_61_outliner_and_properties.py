#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 03（.scratch/gui-wiring/issues/03-session-unification-outliner-properties.md）：
**会话归一 + 大纲 + 属性面板**（选择双向同步与位姿就地编辑，`打关键帧` 接上）。

问题（票面「为什么这一票有会话归一这一半」）：GizmoSession 自己内部装一份 TimelineSession
（open() 会再读一遍盘）—— 窗口同时持有两个 = **两份 Scene 必然漂**（本仓点名的缺陷形状）。
本票先把会话归一（操作器会话**借用**窗口那一份），再拿它做面板：

  ① **一份 Scene**：窗口里没有任何第二条 TimelineSession。判据：经视口那三个鼠标入口拖一次
     之后，`GizmoSession::timeline().edit_digest()` 与窗口结论里的 digest **逐字相同**，两边的
     上传字节指纹也逐字相同 —— 谁再自建一份（或在 AppSession 里另开一个），这两条当场红；
  ② 大纲：行数 = 1 个模型 + N 根骨（N 现读会话）；点第 r 行 ⇒ 会话 selected_bone = r-1（**经命令**）；
  ③ 视口拾取 ⇒ 大纲选中行跟着变（同一条命令、同一个结论）；
  ④ 属性面板：显示选中骨**当前帧**的键空间位姿（求值器现读）；改一个数 ⇒ 经
     gui/edit_seam.h 的 apply_edit_request() 写进动作 ⇒ undo 一步回到原值（栈有账）；
  ⑤ `打关键帧`（mmdm_action_keypose）从 ticket 3 变成 0：把**这一帧看见的姿态**写成键，
     第 0 帧就是写下的姿态，undo/redo 走既有栈。

缝（与票 01/02 同一份定位实现）：**子进程**跑 build/mmdm_gui.exe，只断言退出码与 stdout/stderr；
判"控件真的接上了"读的是**活控件**（大纲的当前行、属性面板数值框里的数）与结论里的同一批数，
不看像素（无头也拿不到 RHI）。

反证（**真做**：改源码 -> 重建 -> 红 -> 还原 -> 重建 -> 绿；原始输出记在票面 Comments）：
  A 让属性面板的编辑路**直接改 Scene**（绕过唯一的写回缝）⇒ 有 $MMDM_EDIT_BYPASS=direct-write
    的那条用例必须红（面板绕开了缝 ⇒ 缝的守卫根本没机会拒绝）；
  B 让大纲的选中**只改控件状态**（不进会话结论）⇒ 「选中必须出现在结论里」那条必须红。
  两条反证走**同一个**判据函数（assert_op_invariant）。

跳过与红的分界（与票 13/14/15 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由里给全部候选与取回命令）；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * 需要完整人物模型的用例走 require_miku() / require_lamb()：**缺了 ⇒ 红**（不 skip）。
"""
import json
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

from test_13_gui_shell import gui_environment  # noqa: E402  （定位只有一份：票 13 的实现）
import ground_truth as gt  # noqa: E402

# 会话夹具（随仓库走；缺了是 repo 坏了 ⇒ 红）。
FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_BONES = 4            # 単関節振り子：全ての親 / 支点 / 棒 / 先端
BONE_PIVOT = 1               # 支点 —— 动作只有它有两把键（帧 0 / 帧 40）
BONE_TIP = 3                 # 先端 —— 一把键都没有（打关键帧的正控在它上面做）
FIXTURE_END = 40

# ★★ 票 07：视口那几个像素**由算法在运行时算出来**（不再是手抄的常数）★★
#
# 为什么它必须跟着走：票 07 起**拾取与装配用的是同一对像素** = 视口控件自己的 width()/height()
#（票 01 那个 1280x800 常数两条路上都撤掉了）。于是"点在骨上的那一下"也随控件几何走 ——
# 旧口径下量出来的 (640, 780) 在新口径下不再落在同一根骨上（差值的原因只有一个：aspect 从 1.6
# 变成控件自己的那个数 ⇒ 同一根骨投影到不同的像素）。
#
# 算法（与票 03 那段注释**同一套**，只是改成运行时算；**输入**，不是期望值 ——
# 期望值是"拖完之后两边的 digest 逐字相同"）：
#   ① --smoke-test 里读 mmdm_viewport 的 size=WxH（唯一来源：视口控件自己的几何）；
#   ② --gizmo-dump 在**同一个** --viewport-size 下报出骨 #1 '支点' 的枢轴屏幕位置 pivot_screen
#      与 translate_y 手柄的屏幕线段 [screen_a, screen_b]（唯一的投影实现 gui/gizmo.h）；
#   ③ 沿那根手柄的屏幕方向走 **24 像素** = press 那一下（落在骨 #1 的胶囊上、也在手柄线段的
#      容差 8 像素内 ⇒ press_grab 抓得到它）；再走 **104 像素** = 拖到哪（与票 03 的
#      640,780 -> 640,700 是同一段位移长度）。
# 本机实测：WxH=718x665、pivot=(359, 668.816895)、translate_y 线段=(359,668.82)->(359,581.07)
#   ⇒ PICK_PIXEL=(359, 645)、DRAG_TO=(359, 565)（旧口径是 (640, 780) / (640, 700)）。
# 为什么不做成常数：控件几何随字体 / DPI 变，写死就是跨机假红；而"另一个常数"正是本票要消灭的
# 第二份像素来源（票面的反证 A/B 打的就是它）。
TMP = os.path.join(ROOT, "build", "test-tmp", "t61-outliner-and-properties")
VIEWPORT_SIZE = re.compile(r"mmdm_viewport \[[^\]]*\]: visible=1 size=(?P<width>\d+)x(?P<height>\d+)$")
_PIXEL_CACHE = {}


def derived_viewport_pixels():
    """(pick, drag_to)：由算法算出来的两个像素（见上面那段注释；结果缓存一次）。"""
    if "value" in _PIXEL_CACHE:
        return _PIXEL_CACHE["value"]
    smoke = run_raw("--smoke-test")
    size = None
    for line in smoke.stdout.splitlines():
        match = VIEWPORT_SIZE.search(line.strip())
        if match:
            size = (int(match.group("width")), int(match.group("height")))
            break
    if size is None:
        raise AssertionError("--smoke-test 里没有 mmdm_viewport 的尺寸行：\n%s" % text_of(smoke))
    width, height = size
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    dump = os.path.join(TMP, "pick-pixels-%dx%d.json" % (width, height))
    proc = run_raw("--gizmo-dump", dump, "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION,
                   "--viewport-size", "%dx%d" % (width, height),
                   "--gizmo-op", "select:%d" % BONE_PIVOT, "--gizmo-op", "hit:translate:0,0")
    if proc.returncode != 0:
        raise AssertionError("--gizmo-dump 红了（拿不到那根骨的手柄几何）：\n%s" % text_of(proc))
    with open(dump, encoding="utf-8") as handle:
        data = json.load(handle)
    hit = data["results"][1]["handle_hit"]
    handle_y = None
    for candidate in hit["candidates"]:
        if candidate["name"] == "translate_y":
            handle_y = candidate
    if handle_y is None:
        raise AssertionError("handle_hit 里没有 translate_y：%r" % hit["candidates"])
    ax, ay = handle_y["screen_a"]
    bx, by = handle_y["screen_b"]
    length = math.hypot(bx - ax, by - ay)
    if length <= 0.0:
        raise AssertionError("translate_y 手柄的屏幕线段退化：%r" % handle_y)
    ux, uy = (bx - ax) / length, (by - ay) / length
    value = ((int(round(ax + ux * 24.0)), int(round(ay + uy * 24.0))),
             (int(round(ax + ux * 104.0)), int(round(ay + uy * 104.0))))
    _PIXEL_CACHE["value"] = value
    return value


def pick_pixel():
    return derived_viewport_pixels()[0]


def pick_op():
    return "pick:%d,%d" % pick_pixel()


def drag_op():
    pick, drag = derived_viewport_pixels()
    return "grab:translate:world:axis:0:%d,%d:%d,%d" % (pick + drag)

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS")

HEX64 = r"[0-9a-f]{64}"

STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) log_delta=(?P<log_delta>-?\d+) "
    r"log_lines=(?P<log_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
PROPS = re.compile(
    r"^\[PROPS\] window op (?P<index>\d+) bone=(?P<bone>-?\d+) name='(?P<name>[^']*)' "
    r"frame=(?P<frame>-?\d+) has_bone=(?P<has_bone>[01]) fields=(?P<fields>\d+) "
    r"matched=(?P<matched>[01]) live=\[(?P<live>[^\]]*)\] conclusion=\[(?P<conclusion>[^\]]*)\] "
    r"pose_line=(?P<pose_line>.*)$")
OUTLINE = re.compile(
    r"^\[OUTLINE\] window op (?P<index>\d+) rows=(?P<rows>\d+) session_bones=(?P<session_bones>\d+) "
    r"rows_matched=(?P<rows_matched>[01]) selected_row=(?P<selected_row>-?\d+) "
    r"row_bone=(?P<row_bone>-?\d+) conclusion_bone=(?P<conclusion_bone>-?\d+) "
    r"selected_name='(?P<selected_name>[^']*)' matched=(?P<matched>[01])$")
GIZMO = re.compile(
    r"^\[GIZMO\] window op (?P<index>\d+) gizmo_digest=(?P<gizmo_digest>\S+) "
    r"conclusion_digest=(?P<conclusion_digest>\S+) digest_same=(?P<digest_same>[01]) "
    r"gizmo_upload=(?P<gizmo_upload>\S+) conclusion_upload=(?P<conclusion_upload>\S+) "
    r"upload_same=(?P<upload_same>[01]) edit_attempted=(?P<edit_attempted>[01]) "
    r"edit_wrote=(?P<edit_wrote>[01]) edit_bypassed=(?P<edit_bypassed>[01]) "
    r"edit_operator=(?P<edit_operator>\S+) edit_translation=(?P<edit_translation>[01]) "
    r"edit_rotation=(?P<edit_rotation>[01])$")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
STATE_FIELD = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S+)")


# ---------------------------------------------------------------- 子进程入口
def run_probe(*ops, **kwargs):
    """跑一次 --window-probe：把 <Qt>/bin 前置到 PATH、清掉注入、强制 offscreen（与票 01/02 同一份）。

    ★ 票 09 ★：profile= 是这次会话的物理 profile（默认 "none"）。本文件的判据（面板值 / 写回 / 打键）
    判的不是"跑不跑物理"，票 09 之前它跑的就是 profile=none 的会话 ⇒ 默认给 none，现场与代价都不变。
    "窗口默认跑物理"那条判据在 tests/test_65_physics_in_the_window.py（那里传 profile=None）。
    """
    timeout = kwargs.pop("timeout", 900)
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
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def run_raw(*argv, **kwargs):
    """跑一次 mmdm_gui（原样命令行；用来验模式 / 解析期的拒绝）。"""
    timeout = kwargs.pop("timeout", 300)
    if kwargs:
        raise TypeError("run_raw 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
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
    out = {}
    for line in proc.stdout.splitlines():
        match = STEP.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["state_fields"] = {
                m.group("key"): m.group("value").strip("'")
                for m in STATE_FIELD.finditer(fields["state"])}
            out[int(fields["index"])] = fields
    return out


def panel_lines(proc):
    return _line_map(proc, PROPS)


def outline_lines(proc):
    return _line_map(proc, OUTLINE)


def gizmo_lines(proc):
    return _line_map(proc, GIZMO)


def field_map(text):
    """live=[px:1,py:2] -> {"px": "1", "py": "2"}"""
    out = {}
    for piece in text.split(","):
        if ":" not in piece:
            continue
        key, value = piece.split(":", 1)
        out[key.strip()] = value.strip()
    return out


def display_value(text):
    """面板**显示精度**（QDoubleSpinBox 的 6 位小数）下的那个数 —— 「控件里的数 == 结论里的数」
    比的就是它（[PROPS] 行的 matched=1 是同一条判据的探针版）。"""
    return round(float(text), 6)


def actions(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


FIXTURE = ["open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION]


# ---------------------------------------------------------------- ★ 唯一判据函数（两条反证共用）★
class ProbeCase(unittest.TestCase):
    """判据函数住在这里（两条反证都调它 —— 票面要求「共用同一个判据函数」）。"""

    _before_digest = None

    def assert_op_invariant(self, proc, index, *, ok, words=(), status=None, log_delta="1",
                            selection=None, pose_ok=None, digest=None, stack=None):
        """票 03 对**一条 op 的结论**的判据（六条；每一条都是会红的路）：

          ① log_delta == 1 —— 这一条真的接上了会话（0 行 = 控件只改了自己的状态：反证 B 的落点）；
          ② ok / status 与期望一致；
          ③ 失败时**点名**（words 里的每一句都逐字出现在 message 里）；
          ④ 会话结论里的 selected_bone == 大纲**活控件**当前行的骨（「选中必须出现在结论里」）；
          ⑤ 属性面板**活控件**里的七个数 == 结论里的七个数（matched=1；显示精度内逐字）；
          ⑥ 编辑类：digest 变了 / 没变，栈的 depth/cursor 有账（可选 digest= / stack= 期望）。
        """
        blob = text_of(proc)
        step = steps(proc).get(index)
        self.assertIsNotNone(step, "探针没有打出第 %d 条 op 的 [STEP] 行：\n%s" % (index, blob))
        panel = panel_lines(proc).get(index)
        outline = outline_lines(proc).get(index)
        gizmo = gizmo_lines(proc).get(index)
        self.assertIsNotNone(outline, "第 %d 条 op 少了 [OUTLINE] 行：\n%s" % (index, blob))
        self.assertIsNotNone(panel, "第 %d 条 op 少了 [PROPS] 行：\n%s" % (index, blob))
        self.assertIsNotNone(gizmo, "第 %d 条 op 少了 [GIZMO] 行：\n%s" % (index, blob))

        # ① 恰好一行命令日志（**反证 B 的落点**：只改控件状态 ⇒ 0 行）
        self.assertEqual(step["log_delta"], log_delta,
                         "op '%s' 让命令日志长了 %s 行（期望 %s 行）—— 控件只改了自己的状态？：\n%s"
                         % (step["op"], step["log_delta"], log_delta, step["raw"]))
        # ② ok / status
        self.assertEqual(step["ok"], "1" if ok else "0",
                         "op '%s' 的 ok 与期望不符：%s" % (step["op"], step["raw"]))
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        # ③ 点名
        for word in words:
            self.assertIn(word, step["message"],
                          "op '%s' 的结论里没有点名 %r：%s" % (step["op"], word, step["raw"]))
        # ④ 选中必须出现在结论里（大纲**活控件** vs 会话结论）
        self.assertEqual(outline["row_bone"], outline["conclusion_bone"],
                         "大纲那条行（骨 %s）与会话结论（骨 %s）不是同一个 —— 选中没有进结论：%s"
                         % (outline["row_bone"], outline["conclusion_bone"], outline["raw"]))
        self.assertEqual(outline["matched"], "1", outline["raw"])
        if selection is not None:
            self.assertEqual(step["state_fields"]["selected_bone"], str(selection),
                             "会话结论里的 selected_bone 与期望不符：%s" % step["raw"])
            self.assertEqual(outline["conclusion_bone"], str(selection), outline["raw"])
        # ⑤ 活控件里的七个数 == 结论里的七个数（同一份数据；显示精度内）
        self.assertEqual(panel["matched"], "1",
                         "属性面板**活控件**里的数与结论里的数不是同一批（matched=0）：%s\n%s"
                         % (panel["raw"], step["raw"]))
        if pose_ok is not None:
            self.assertEqual(panel["has_bone"], "1" if pose_ok else "0", panel["raw"])
        # ⑥ 编辑类的账
        if digest is not None:
            self.assertEqual(gizmo["digest_same"], "1",
                             "操作器会话那一份与窗口结论那一份不是同一个摘要（两份 Scene？）：%s"
                             % gizmo["raw"])
            self.assertEqual(gizmo["upload_same"], "1",
                             "操作器会话装配的字节与窗口结论里的不是同一批：%s" % gizmo["raw"])
            if self._before_digest is not None:
                if digest:
                    self.assertRegex(gizmo["gizmo_digest"], r"^%s$" % HEX64, gizmo["raw"])
                    self.assertNotEqual(gizmo["gizmo_digest"], self._before_digest,
                                        "编辑之后摘要没变（这一条 op 什么都没写？）：%s" % gizmo["raw"])
                else:
                    self.assertEqual(gizmo["gizmo_digest"], self._before_digest,
                                     "这一条 op 不该改摘要，可是它变了：%s" % gizmo["raw"])
        if stack is not None:
            depth, cursor = stack
            self.assertEqual(step["state_fields"]["undo_depth"], str(depth),
                             "撤销栈 depth 与期望不符：%s" % step["raw"])
            self.assertEqual(step["state_fields"]["undo_cursor"], str(cursor),
                             "撤销栈 cursor 与期望不符：%s" % step["raw"])
        return step, panel, outline, gizmo

    def remember_digest(self, proc, index):
        """把第 index 条 op 之后的摘要记下来（digest=True/False 拿它当基线）。"""
        self.__class__._before_digest = gizmo_lines(proc)[index]["gizmo_digest"]
        return self.__class__._before_digest


# ---------------------------------------------------------------- ① 一份 Scene（会话归一）
class OneSceneTest(ProbeCase):
    """票面第 1 条：窗口里只有**一份** TimelineSession —— 拖一次之后两条路的账必须逐字相同。"""

    @classmethod
    def setUpClass(cls):
        # ★ 票 07：像素由算法算出来（见文件头那段注释）—— 不是常数 ★
        cls.ops = FIXTURE + ["frame:0", "select:%d" % BONE_PIVOT, drag_op()]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_drag_really_edited_the_session(self):
        """先证明「拖一次」真的写了东西 —— 否则「两边摘要相同」是一条**空判据**。"""
        step, panel, _, gizmo = self.assert_op_invariant(
            self.proc, 4, ok=True, status="ok", selection=BONE_PIVOT, pose_ok=True)
        self.assertEqual(gizmo["edit_attempted"], "1", gizmo["raw"])
        self.assertEqual(gizmo["edit_wrote"], "1", gizmo["raw"])
        self.assertEqual(gizmo["edit_bypassed"], "0", gizmo["raw"])
        self.assertEqual(step["state_fields"]["undo_depth"], "1", step["raw"])
        self.assertEqual(step["state_fields"]["undo_cursor"], "1", step["raw"])
        # 画面真的跟着动：拖完之后要上传的那批字节换了
        self.assertNotEqual(step["upload"], steps(self.proc)[2]["upload"], step["raw"])
        # 面板上那七个数也换了（骨 #1 的 y 被拖走了）
        live = field_map(panel["live"])["py"]
        conclusion = field_map(panel["conclusion"])["py"]
        self.assertEqual(display_value(live), display_value(conclusion), panel["raw"])
        self.assertNotEqual(display_value(conclusion), 0.0, panel["raw"])

    def test_the_gizmo_session_and_the_window_conclusion_are_the_same_session(self):
        """★ 票面的判据（会话归一）★：GizmoSession 借的那一份会话的 edit_digest() == 窗口结论里的
        digest，而且两边的上传字节逐字相同 —— 谁再自建第二份会话，这两格当场变 0。"""
        gizmo = gizmo_lines(self.proc)[4]
        self.assertRegex(gizmo["gizmo_digest"], r"^%s$" % HEX64, gizmo["raw"])
        self.assertEqual(gizmo["digest_same"], "1", gizmo["raw"])
        self.assertEqual(gizmo["upload_same"], "1", gizmo["raw"])
        self.assertEqual(gizmo["gizmo_digest"], gizmo["conclusion_digest"], gizmo["raw"])
        self.assertEqual(gizmo["gizmo_upload"], gizmo["conclusion_upload"], gizmo["raw"])
        # 而且它与「一个 op 都还没跑」时**不同**（同一条判据不是空转：拖真的改了那一份）
        self.assertNotEqual(gizmo["gizmo_digest"], gizmo_lines(self.proc)[2]["gizmo_digest"],
                            "拖前与拖后的摘要一样 ⇒ 这一条判据是空的：\n%s" % gizmo["raw"])

    def test_every_op_keeps_the_two_sides_of_the_single_session_equal(self):
        for index in sorted(gizmo_lines(self.proc)):
            gizmo = gizmo_lines(self.proc)[index]
            self.assertEqual(gizmo["digest_same"], "1", gizmo["raw"])
            self.assertEqual(gizmo["upload_same"], "1", gizmo["raw"])


# ---------------------------------------------------------------- ② 大纲（模型 -> 骨骼两级）
class OutlinerTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.pixel = pick_pixel()
        cls.ops = FIXTURE + ["outline:3", "outline:1", "outline:0", pick_op()]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_tree_lists_one_model_plus_every_bone(self):
        for index in range(len(self.ops)):
            outline = outline_lines(self.proc)[index]
            self.assertEqual(outline["rows_matched"], "1",
                             "行数 != 1 + 会话里的骨数：%s" % outline["raw"])
            self.assertEqual(int(outline["rows"]), 1 + FIXTURE_BONES, outline["raw"])

    def test_clicking_row_r_selects_bone_r_minus_one_through_the_command(self):
        """点第 r 行 ⇒ 会话 selected_bone = r-1（**经命令**：有一条命令日志、结论里有那个骨）。"""
        for index, row in ((2, 3), (3, 1)):
            step, _, outline, gizmo = self.assert_op_invariant(
                self.proc, index, ok=True, status="ok", selection=row - 1, pose_ok=True)
            self.assertEqual(outline["selected_row"], str(row), outline["raw"])
            self.assertEqual(outline["row_bone"], str(row - 1), outline["raw"])
            self.assertEqual(step["command"], "select_bone", step["raw"])
            self.assertEqual(step["action"], "mmdm_outliner_tree", step["raw"])
            self.assertEqual(gizmo["edit_wrote"], "0", "点一行不该改编辑数据：%s" % gizmo["raw"])
            self.assertIn(outline["selected_name"], step["message"], step["raw"])

    def test_the_model_row_clears_the_bone_selection(self):
        step, panel, outline, _ = self.assert_op_invariant(
            self.proc, 4, ok=True, status="ok", selection=-1, pose_ok=False)
        self.assertEqual(outline["selected_row"], "0", outline["raw"])
        self.assertEqual(outline["row_bone"], "-1", outline["raw"])
        self.assertEqual(step["command"], "select_model", step["raw"])
        self.assertEqual(panel["has_bone"], "0", panel["raw"])

    def test_the_viewport_pick_selects_the_bone_and_the_outline_row_follows(self):
        """★ 视口拾取 ⇒ 大纲选中行跟着变（同一条命令、同一个结论）★"""
        step, panel, outline, _ = self.assert_op_invariant(
            self.proc, 5, ok=True, status="ok", selection=BONE_PIVOT, pose_ok=True)
        self.assertEqual(step["command"], "pick", step["raw"])
        self.assertEqual(outline["row_bone"], str(BONE_PIVOT), outline["raw"])
        self.assertEqual(outline["selected_row"], str(BONE_PIVOT + 1), outline["raw"])
        self.assertIn("像素 (%d, %d)" % self.pixel, step["message"], step["raw"])
        self.assertIn("命中", step["message"], step["raw"])

    def test_a_row_that_does_not_exist_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + ["outline:9"]))
        self.assertNotEqual(proc.returncode, 0, "点一个不存在的行必须 rc 非零：\n%s" % text_of(proc))
        step, _, outline, _ = self.assert_op_invariant(
            proc, 2, ok=False, status="refused", words=("第 9 行", "不存在", "骨数 4"),
            selection=-1)
        self.assertEqual(outline["rows"], "5", outline["raw"])
        self.assertEqual(step["state_fields"]["undo_depth"], "0", step["raw"])

    def test_a_pick_that_misses_clears_the_selection(self):
        """没命中**不是失败**（点空处就是没选中）—— 但它**点名**说清，而且真的把选择清掉。"""
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "pick:5,5"]))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assert_op_invariant(proc, 3, ok=True, status="ok", selection=-1, pose_ok=False)
        self.assertIn("没命中任何骨", steps(proc)[3]["message"], blob)

    def test_the_real_character_lists_every_bone(self):
        """真资产（require_miku / require_lamb：**缺了红**，不 skip）：206 根骨 ⇒ 207 行。"""
        model = os.path.relpath(gt.require_miku(), ROOT)
        motion = os.path.relpath(gt.require_lamb(), ROOT)
        proc = run_probe("open-model:" + model, "open-motion:" + motion, "outline:7")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        outline = outline_lines(proc)[2]
        self.assertEqual(outline["session_bones"], "206", outline["raw"])
        self.assertEqual(outline["rows"], "207", outline["raw"])
        self.assertEqual(outline["rows_matched"], "1", outline["raw"])
        self.assertEqual(outline["row_bone"], "6", outline["raw"])
        self.assertEqual(outline["conclusion_bone"], "6", outline["raw"])


# ---------------------------------------------------------------- ③ 属性面板（现读位姿 + 就地编辑）
class PropertiesPanelTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + ["select:%d" % BONE_PIVOT, "frame:0", "pose:pz:2", "undo", "redo"]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)
        cls.original = field_map(panel_lines(cls.proc)[2]["conclusion"])

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_panel_shows_the_selected_bone_at_the_current_frame(self):
        step, panel, outline, _ = self.assert_op_invariant(
            self.proc, 2, ok=True, status="ok", selection=BONE_PIVOT, pose_ok=True)
        self.assertEqual(panel["bone"], str(BONE_PIVOT), panel["raw"])
        self.assertEqual(panel["name"], "支点", panel["raw"])
        self.assertEqual(panel["frame"], "0", panel["raw"])
        self.assertEqual(panel["fields"], "7", panel["raw"])
        self.assertIn("骨 #%d '支点' 第 0 帧" % BONE_PIVOT, panel["pose_line"], panel["raw"])

    def test_the_panel_follows_the_frame_and_the_bone(self):
        """同一根骨换一帧 ⇒ 面板上的数跟着变（现读求值器；不是缓存的一份）。"""
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "frame:0", "frame:5"]))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        at0 = field_map(panel_lines(proc)[2]["conclusion"])
        at5 = field_map(panel_lines(proc)[4]["conclusion"])
        self.assertEqual(panel_lines(proc)[4]["frame"], "5", panel_lines(proc)[4]["raw"])
        for key in ("py", "pz", "rx", "rw"):
            self.assertNotEqual(at0[key], at5[key],
                                "第 0 帧与第 5 帧的面板值一样（面板没跟着帧走？）：%s"
                                % panel_lines(proc)[4]["raw"])

    def test_changing_one_number_goes_through_the_seam_and_the_stack_grows_by_one(self):
        """改一个数 ⇒ 经写回缝的算子 ⇒ 栈 depth/cursor 各 +1。"""
        self.remember_digest(self.proc, 2)
        step, panel, _, gizmo = self.assert_op_invariant(
            self.proc, 4, ok=True, status="ok",
            selection=BONE_PIVOT, pose_ok=True, digest=True, stack=(1, 1))
        self.assertEqual(step["command"], "edit_pose", step["raw"])
        self.assertEqual(step["action"], "mmdm_properties_body", step["raw"])
        self.assertEqual(gizmo["edit_operator"], "motion_set_key", gizmo["raw"])
        self.assertEqual(gizmo["edit_translation"], "1",
                         "改的是平移分量 ⇒ 这一次只覆盖平移：%s" % gizmo["raw"])
        self.assertEqual(gizmo["edit_rotation"], "0", gizmo["raw"])
        self.assertIn("motion_set_key", step["message"], step["raw"])
        # ★ 判据读的是**活控件**里的那个数：它真的变成了 2
        self.assertEqual(field_map(panel["live"])["pz"], "2", panel["raw"])
        self.assertNotEqual(step["upload"], steps(self.proc)[2]["upload"],
                            "改完之后要上传的那批字节必须变：%s" % step["raw"])

    def test_undo_brings_the_number_and_the_bytes_back(self):
        step, panel, _, gizmo = self.assert_op_invariant(
            self.proc, 5, ok=True, status="ok", selection=BONE_PIVOT, pose_ok=True, stack=(1, 0))
        self.assertEqual(display_value(field_map(panel["live"])["pz"]), display_value(self.original["pz"]),
                         panel["raw"])
        self.assertEqual(gizmo["gizmo_digest"], self._before_digest,
                         "undo 之后摘要必须回到改之前那一份：%s" % gizmo["raw"])
        self.assertEqual(step["upload"], steps(self.proc)[2]["upload"],
                         "undo 之后要上传的那批字节必须回到改之前那一批：%s" % step["raw"])

    def test_redo_puts_the_number_back(self):
        _, panel, _, gizmo = self.assert_op_invariant(
            self.proc, 6, ok=True, status="ok", selection=BONE_PIVOT, pose_ok=True, stack=(1, 1))
        self.assertEqual(field_map(panel["live"])["pz"], "2", panel["raw"])
        self.assertNotEqual(gizmo["gizmo_digest"], self._before_digest, gizmo["raw"])

    def test_a_rotation_component_only_covers_rotation(self):
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "pose:ry:0.25", "undo"]))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        before = field_map(panel_lines(proc)[2]["conclusion"])
        step, panel, _, gizmo = self.assert_op_invariant(
            proc, 3, ok=True, status="ok", selection=BONE_PIVOT, pose_ok=True, stack=(1, 1))
        self.assertEqual(gizmo["edit_rotation"], "1", gizmo["raw"])
        self.assertEqual(gizmo["edit_translation"], "0",
                         "改的是旋转分量 ⇒ 这一次不该覆盖平移：%s" % gizmo["raw"])
        self.assertIn("覆盖 旋转分量", step["message"], step["raw"])
        self.assertNotEqual(display_value(field_map(panel["live"])["ry"]), display_value(before["ry"]),
                            panel["raw"])
        _, after, _, _ = self.assert_op_invariant(
            proc, 4, ok=True, status="ok", selection=BONE_PIVOT, pose_ok=True, stack=(1, 0))
        self.assertEqual(display_value(field_map(after["live"])["ry"]), display_value(before["ry"]),
                         "undo 必须把旋转分量还原成原值：%s" % after["raw"])

    def test_an_empty_stack_undo_after_the_only_edit_is_refused(self):
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "pose:pz:1", "undo", "undo"]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        _, panel, _, _ = self.assert_op_invariant(
            proc, 5, ok=False, status="refused", words=("没有可撤销的一步",),
            selection=BONE_PIVOT, pose_ok=True, stack=(1, 0))
        self.assertEqual(field_map(panel["live"])["pz"], "0", panel["raw"])

    def test_a_panel_edit_without_a_selected_bone_is_refused(self):
        proc = run_probe(*(FIXTURE + ["pose:pz:1"]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, panel, _, _ = self.assert_op_invariant(
            proc, 2, ok=False, status="refused", words=("还没有选中骨", "不是骨"),
            selection=-1, pose_ok=False, stack=(0, 0))
        self.assertIn("pz", step["message"], step["raw"])

    def test_an_unknown_component_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "pose:zz:1"]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_op_invariant(proc, 3, ok=False, status="refused",
                                 words=("zz", "认不出来", "px / py / pz"),
                                 selection=BONE_PIVOT, pose_ok=True, stack=(0, 0))

    def test_a_bad_value_is_refused_at_parse_time(self):
        proc = run_raw("--window-probe", "--window-op", "pose:pz:abc")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "值不是数 = 解析期拒绝（rc=2）：\n%s" % blob)
        self.assertIn("pose", blob, blob)
        self.assertIn("十进制数", blob, blob)
        self.assertIn("trigger:<动作稳定名>", blob, "报错里要给出语法：\n%s" % blob)

    def test_an_out_of_range_frame_is_refused_and_does_not_move_anything(self):
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "frame:%d" % (FIXTURE_END + 1)]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_op_invariant(proc, 3, ok=False, status="refused",
                                 words=("第 %d 帧不在" % (FIXTURE_END + 1), "越界的擦洗不许静默夹取"),
                                 selection=BONE_PIVOT, pose_ok=True, stack=(0, 0))

    def test_the_edit_bypass_injection_makes_a_panel_edit_a_named_refusal(self):
        """★ 反证 A 的落点 ★：$MMDM_EDIT_BYPASS=direct-write 时，**面板**改一个数必须被缝的守卫
        点名拒绝（编辑数据变了而算子一次都没跑成）—— 面板要是自己改 Scene，这一条就红。"""
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "pose:pz:2"]),
                         env={"MMDM_EDIT_BYPASS": "direct-write"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        step, _, _, gizmo = self.assert_op_invariant(
            proc, 3, ok=False, status="refused",
            words=("编辑数据变了", "绕过了唯一的写回缝", "ADR-0007"),
            selection=BONE_PIVOT, pose_ok=True)
        self.assertEqual(gizmo["edit_bypassed"], "1",
                         "这一次必须被记成「绕过了缝」：%s" % gizmo["raw"])
        self.assertEqual(step["state_fields"]["undo_depth"], "0",
                         "绕过的写回不许在栈里留一条：%s" % step["raw"])

    def test_the_real_character_pose_can_be_edited_and_undone(self):
        """真资产（**缺了红**）：206 根骨上「改一个数 ⇒ 缝 ⇒ 一步撤销」照样成立。"""
        model = os.path.relpath(gt.require_miku(), ROOT)
        motion = os.path.relpath(gt.require_lamb(), ROOT)
        proc = run_probe("open-model:" + model, "open-motion:" + motion,
                         "select:2", "pose:py:1.25", "undo")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        before = field_map(panel_lines(proc)[2]["conclusion"])
        step, panel, _, gizmo = self.assert_op_invariant(
            proc, 3, ok=True, status="ok", selection=2, pose_ok=True, stack=(1, 1))
        self.assertEqual(gizmo["edit_operator"], "motion_set_key", gizmo["raw"])
        self.assertEqual(field_map(panel["live"])["py"], "1.25", panel["raw"])
        _, after, _, _ = self.assert_op_invariant(
            proc, 4, ok=True, status="ok", selection=2, pose_ok=True, stack=(1, 0))
        self.assertEqual(display_value(field_map(after["live"])["py"]), display_value(before["py"]),
                         after["raw"])


# ---------------------------------------------------------------- ④ 打关键帧（ticket 3 -> 0）
class KeyposeTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + ["select:%d" % BONE_TIP, "frame:0",
                             "trigger:mmdm_action_keypose", "undo", "redo"]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)

    def test_the_menu_item_writes_the_visible_pose_at_frame_zero(self):
        """★ 「打关键帧」真的接上了 ★：写下一个键（栈 +1），而**第 0 帧的姿态一个 bit 都没变**
        （「看见什么就写下什么」）—— 上传字节也一样（键与看见的姿态相等 ⇒ 几何没动）。"""
        self.remember_digest(self.proc, 3)
        step, panel, _, gizmo = self.assert_op_invariant(
            self.proc, 4, ok=True, status="ok", selection=BONE_TIP, pose_ok=True,
            digest=True, stack=(1, 1))
        self.assertEqual(step["action"], "mmdm_action_keypose", step["raw"])
        self.assertEqual(step["command"], "keypose", step["raw"])
        self.assertEqual(gizmo["edit_operator"], "motion_set_key", gizmo["raw"])
        self.assertEqual(gizmo["edit_wrote"], "1", gizmo["raw"])
        self.assertIn("打关键帧", step["message"], step["raw"])
        # 第 0 帧就是写下的姿态：这一帧的面板值（= 看见的姿态）与写之前**逐字相同**
        before = field_map(panel_lines(self.proc)[3]["conclusion"])
        after = field_map(panel["conclusion"])
        self.assertEqual(after, before, "打键把这一帧的姿态改了（那正是 keypose 不该做的事）")
        self.assertEqual(step["upload"], steps(self.proc)[3]["upload"],
                         "写下的键与看见的姿态相等 ⇒ 要上传的那批字节不该变：%s" % step["raw"])

    def test_undo_and_redo_walk_the_existing_stack(self):
        undone, _, _, gizmo = self.assert_op_invariant(
            self.proc, 5, ok=True, status="ok", selection=BONE_TIP, pose_ok=True, stack=(1, 0))
        self.assertEqual(gizmo["gizmo_digest"], self._before_digest, gizmo["raw"])
        redone, _, _, _ = self.assert_op_invariant(
            self.proc, 6, ok=True, status="ok", selection=BONE_TIP, pose_ok=True, stack=(1, 1))
        self.assertIn("keypose", undone["message"], undone["raw"])
        self.assertIn("keypose", redone["message"], redone["raw"])
        self.assertNotEqual(gizmo_lines(self.proc)[6]["gizmo_digest"], self._before_digest,
                            gizmo_lines(self.proc)[6]["raw"])

    def test_the_action_ledger_moved_exactly_the_one_cell(self):
        """契约：动作清单里**只有**「打关键帧」那一格从 3 变成 0（其余 13 项一字不改）。

        ★ 票 09 ★：清单**新增**了一项（View → 物理预览）；那 14 项一项都没动 ⇒ 这里只把规模改成 15
        （本文件从票 03 交出来之后改的第二处；理由写在票 09 的票面 Comments）。
        ★ 票 10 ★：清单又**新增**了一项（View → 对齐会话相机）；旧 15 项一项都没动 ⇒ 规模 15 -> 16
        （本文件从票 09 交出来之后只动了这一格；理由写在票 10 的票面 Comments）。
        """
        found = actions(self.proc)
        self.assertEqual(len(found), 16, self.blob)
        self.assertIn("mmdm_action_view_align_camera", found, sorted(found))
        self.assertEqual(found["mmdm_action_keypose"]["ticket"], "0",
                         "「打关键帧」的票号必须从 3 变成 0：%s" % found["mmdm_action_keypose"])
        self.assertEqual(found["mmdm_action_keypose"]["command"], "keypose")
        self.assertEqual(found["mmdm_action_keypose"]["menu"], "mmdm_menu_edit")
        self.assertNotIn("（票", found["mmdm_action_keypose"]["label"])
        # ★ 票 05 ★：导出烘焙 VMD 那一格现在也是 0 了（那一票到了）——本文件原来钉的是"它还是 5"。
        #   本文件从票 03 交出来之后**只改了这一处 + 下面那条上限用例**（理由写在票 05 的票面 Comments：
        #   "我改了谁、为什么"）。它自己的判据在 tests/test_63_export_baked_vmd.py。
        self.assertEqual(found["mmdm_action_export_baked_vmd"]["ticket"], "0",
                         found["mmdm_action_export_baked_vmd"])

    def test_keypose_without_a_selected_bone_is_refused(self):
        proc = run_probe(*(FIXTURE + ["trigger:mmdm_action_keypose"]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_op_invariant(proc, 2, ok=False, status="refused",
                                 words=("还没有选中骨", "打关键帧"),
                                 selection=-1, pose_ok=False, stack=(0, 0))

    def test_keypose_with_a_bone_name_that_does_not_exist_is_refused(self):
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT, "keypose:no-such-bone"]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_op_invariant(proc, 3, ok=False, status="refused",
                                 words=("no-such-bone", "不在模型里", "4 根骨"),
                                 selection=BONE_PIVOT, pose_ok=True, stack=(0, 0))

    def test_keypose_at_a_frame_out_of_range_is_refused(self):
        proc = run_probe(*(FIXTURE + ["select:%d" % BONE_PIVOT,
                                      "keypose:支点:%d" % (FIXTURE_END + 1)]))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assert_op_invariant(proc, 3, ok=False, status="refused",
                                 words=("第 %d 帧不在" % (FIXTURE_END + 1),),
                                 selection=BONE_PIVOT, pose_ok=True, stack=(0, 0))


# ---------------------------------------------------------------- ⑤ 契约（不弄红别人的票）
class ContractTest(ProbeCase):
    def test_the_key_widget_contract_is_untouched(self):
        """票 13 的键位契约（key_widgets() 的 13 条）本票**一条都没加**：两块面板粘在既有的
        mmdm_outliner_tree / mmdm_properties_body 上，于是 13/13 与它的每一处钉照旧。"""
        proc = run_raw("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=13/13", blob)
        self.assertIn("尺寸+可见性检查 8 个", blob)
        self.assertIn("menus=File,Edit,View,Help", blob)

    def test_the_panel_widgets_live_inside_the_existing_ones(self):
        """面板真的建了控件：大纲树里有行、属性体里有那七个数值框（按 objectName 找得到）——
        它们不是 key_widgets() 的新条目（那是票 13 的契约，本票不动它）。"""
        proc = run_raw("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("mmdm_outliner_tree", blob, blob)
        self.assertIn("mmdm_properties_body", blob, blob)

    def test_the_export_ticket_has_its_own_judgement_now(self):
        """★ 票 05 ★：原来这里钉的是"导出烘焙 VMD（票 05）继续点名拒绝"（**本票的上限**：别人的票
        不许顺手做）。票 05 到了 ⇒ 这一条翻过来：台账里那一格是 0、也不再点名「这一票还没做」——
        有人把它退回去 ⇒ 当场红。它自己的判据在 tests/test_63_export_baked_vmd.py。"""
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(actions(proc)["mmdm_action_export_baked_vmd"]["ticket"], "0", blob)
        self.assertNotIn("这一票还没做（票 05）", blob, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
