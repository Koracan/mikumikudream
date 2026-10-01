#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 12（.scratch/gui-wiring/issues/12-export-progress-and-responsiveness.md）：
导出烘焙 VMD 的时候**界面不冻结**、有一条**跟着真实帧数走**的进度，产物仍然与 CLI 逐字节相同。

病根：导出是**UI 线程上的一次长算子调用**（真资产 7192 帧 + 物理 = 分钟级）—— 烘焙多久窗口就僵多久，
中间没有任何反馈。用户报的就是这件事（"烘焙 VMD 导出缓慢，应该加个进度条"）。

本文件钉六件事（票面验收清单逐条对应）：

  ① **界面不冻结（有牙）**：导出期间**探针自己的** 1ms QTimer 滴答次数 **> 0**（tick=0 ⇒ 冻结 ⇒ 红）。
     两条：夹具一条（便宜）+ **真资产 0..7191 帧那一条**（"用一个够长的烘焙量它"，实测分钟级）。
  ② **进度是真的**：探针自己记的帧序列 —— 单调不减、**每帧 +1**、**最后到 100%**、条数 == 会话的
     活范围帧数（与 [STEP] 的 state= start/end 对得上）、至少 3 个不同值（per_frame=1 且条数 >= 3
     ⇒ 值两两不同）；控件那一条另判"**不许跑到进度前面**（ahead=0）+ 落后不超过节流步长 + 真的在走"。
     阶段事件（帧烘完之后那一段）也必须**点名**。
  ③ **产物不受影响**：开进度 / 关进度（$MMDM_EXPORT_PROGRESS=off）导出的字节**逐字节相同**，
     并且仍与 CLI 那条命令的产物逐字节相同（**票 05 的判据函数 assert_exported_product 继续用**）。
     关进度那一次必须真的关掉（events=0 / 控件一次都没写），否则这条判据是空转。
  ④ **失败路径**：没有会话 / 没有动作 / 目标目录不存在 ⇒ 进度**一次都没动**（事件 0 条、控件 0 次写入）
     + 点名 + 不留半个产物。**进度回调抛异常不许把窗口卡住**（$MMDM_EXPORT_PROGRESS=throw ⇒ 兜住 +
     点名 + 导出照样跑完 + 产物逐字节相同）。
  ⑤ **取消**：本票**不提供取消** —— 控件（活控件文本）与结论里都写着这一句（判据读它们，不读源码）。
  ⑥ 契约：导出那条命令仍然**恰好一行**命令日志（进度不是命令）。

反证（**真做**：改源码 → 重建 → 红 → 还原 → 再建 → 绿；原始输出记在票面 Comments）：
  A 把进度改成**假增长**（每 1/5 报一次，不跟帧走）⇒ ② 的判据函数红；
  B 回到 **UI 线程同步**跑算子（不起工作线程、不泵事件循环）⇒ ① 的判据函数红（ticks=0）。
两条反证与本文件的正控**共用同一批判据函数**（assert_responsive / assert_frame_progress）。

★ 判据的期望值从哪来 ★：帧数不是被测实现自报的 —— 它取自 [STEP] 那一行的 state= 里**会话的活范围**
（start/end），产物字节取自**同一个 exe 的 CLI 那条命令**写出来的另一份（票 05 的做法）。
"""
import os
import re
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 探针的跑法与解析**只有一份**（票 59 的实现）；GUI exe / <Qt>/bin 的定位与 skip-vs-红 的判据**只有一份**
# （票 13 的实现）；CLI 那条命令与"逐字节对账"的判据函数**只有一份**（票 05 的实现）。
from test_59_window_wiring import run_probe, run_raw, text_of, steps, one_step  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from test_63_export_baked_vmd import cli_bake, sha256_of, absolute, CLI_PRODUCT_NAME  # noqa: E402
import ground_truth as gt  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_END = 40

TMP = "build/test-tmp/t68-export-progress"

# [PROGRESS] 行（schema 固定：字段名/顺序变了这些判据先红）。
PROGRESS = re.compile(
    r"^\[PROGRESS\] window op (?P<index>\d+) ticks=(?P<ticks>-?\d+) op_ms=(?P<op_ms>-?\d+) "
    r"events=(?P<events>\d+) frames=(?P<frames>\d+) frame_first=(?P<frame_first>-?\d+) "
    r"frame_last=(?P<frame_last>-?\d+) frame_total=(?P<frame_total>-?\d+) "
    r"per_frame=(?P<per_frame>[01]) monotone=(?P<monotone>[01]) stages=(?P<stages>\d+) "
    r"stage=(?P<stage>\S+) stage_step=(?P<stage_step>-?\d+)/(?P<stage_steps>-?\d+) "
    r"first_event_ms=(?P<first_event_ms>-?\d+) last_event_ms=(?P<last_event_ms>-?\d+) "
    r"seq=(?P<seq>.+?) widget_seen=(?P<widget_seen>[01]) "
    r"widget_visible_during=(?P<widget_visible_during>[01]) "
    r"widget_ahead_max=(?P<widget_ahead_max>-?\d+) widget_behind_max=(?P<widget_behind_max>-?\d+) "
    r"widget_low=(?P<widget_low>-?\d+) widget_high=(?P<widget_high>-?\d+) "
    r"widget_during_value=(?P<widget_during_value>-?\d+) widget_during_max=(?P<widget_during_max>-?\d+) "
    r"widget_during_text='(?P<widget_during_text>.*?)' widget_found=(?P<widget_found>[01]) "
    r"widget_value=(?P<widget_value>-?\d+) widget_max=(?P<widget_max>-?\d+) "
    r"widget_visible=(?P<widget_visible>[01]) widget_text='(?P<widget_text>.*?)' "
    r"feedback_wired=(?P<feedback_wired>[01]) feedback_mode=(?P<feedback_mode>\S+) "
    r"feedback_callbacks=(?P<feedback_callbacks>-?\d+) "
    r"feedback_widget_writes=(?P<feedback_widget_writes>-?\d+) "
    r"feedback_thrown=(?P<feedback_thrown>-?\d+) session_frames=(?P<session_frames>-?\d+) "
    r"session_first=(?P<session_first>-?\d+) session_last=(?P<session_last>-?\d+) "
    r"session_total=(?P<session_total>-?\d+) session_per_frame=(?P<session_per_frame>[01]) "
    r"session_monotone=(?P<session_monotone>[01]) session_stages=(?P<session_stages>-?\d+) "
    r"session_stage=(?P<session_stage>\S+) session_pumps=(?P<session_pumps>-?\d+) "
    r"session_callback_errors=(?P<session_callback_errors>-?\d+) "
    r"session_callback_error='(?P<session_callback_error>.*)'$")

# 进度条**文字**里必须写着的那一句（票面："要么明说本票不提供取消（界面与票面都这么写）"）。
NO_CANCEL = "不提供取消"


# ---------------------------------------------------------------- 小工具
def work(name):
    """TMP 里的一个干净产物路径（**仓库相对**：交给 exe 的路径不许是绝对盘符）。"""
    path = os.path.join(ROOT, TMP, name.replace("/", os.sep))
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    if os.path.isfile(path):
        os.remove(path)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    return TMP + "/" + name


def progress_of(proc, index=None):
    """那一条 op 的 [PROGRESS] 行（默认取最后一条）。"""
    found = []
    for line in text_of(proc).splitlines():
        match = PROGRESS.match(line.strip())
        if match is not None:
            found.append(match.groupdict())
    if not found:
        return None
    if index is None:
        return found[-1]
    for item in found:
        if int(item["index"]) == index:
            return item
    return None


def step_of(proc, index=None):
    return one_step(proc, index) if index is not None else steps(proc)[-1]


def live_range(step):
    """[STEP] 的 state= 里**会话的活范围**（start/end）—— 帧数的期望值从这里来（不是被测实现自报的）。"""
    return int(step["state_fields"]["start"]), int(step["state_fields"]["end"])


def fixture_cli_sha():
    """夹具的 CLI 产物 sha256（票 05 那条命令；本模块自己那份缓存）。"""
    directory = TMP + "/cli-out"
    proc = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, directory, 0, FIXTURE_END)
    product = directory + "/" + CLI_PRODUCT_NAME
    if proc.returncode != 0 or not os.path.isfile(absolute(product)):
        raise AssertionError("CLI 那条命令自己没绿（逐字节对账就没有第二份可比的东西）：\n%s"
                             % text_of(proc))
    return sha256_of(product), product


# ---------------------------------------------------------------- 判据函数（正控与两条反证共用）
def assert_responsive(test, proc, min_op_ms, note=""):
    """★ 票面第 1 条 ★：导出期间**事件循环真的转过**（tick=0 ⇒ 冻结 ⇒ 红）。

    三件事分开判（红在哪一条一眼看得见）：
      ① ticks > 0  —— 探针自己的 1ms QTimer 滴答了几次。它**只可能**在事件循环真的转的时候滴答
         （计时器住在探针里，被测实现碰不到它）⇒ 这就是窗口没冻住的**证据**，不是自报；
      ② op_ms >= min_op_ms —— 这一次烘焙**够长**吗（用一个够长的烘焙量它：不够长就不算量过）；
      ③ session_pumps > 0 —— 会话真的**请窗口转过**事件循环（自报的账，与 ① 并排看）。
    """
    prog = progress_of(proc)
    test.assertIsNotNone(prog, "没有 [PROGRESS] 行：\n%s\n%s" % (note, text_of(proc)[-4000:]))
    ticks = int(prog["ticks"])
    op_ms = int(prog["op_ms"])
    test.assertGreater(ticks, 0,
                       "导出期间事件循环**一次都没转过**（ticks=%d）⇒ 窗口在烘焙期间是冻住的：\n%s"
                       % (ticks, note))
    test.assertGreaterEqual(op_ms, min_op_ms,
                            "这一次烘焙只有 %d ms —— 不够长，量不出冻没冻住（要求 >= %d ms）：\n%s"
                            % (op_ms, min_op_ms, note))
    test.assertGreater(int(prog["session_pumps"]), 0,
                       "会话没有请窗口转过事件循环（session_pumps=0）：\n%s\n%s" % (note, prog))
    print("[T68] 响应性：op_ms=%d ticks=%d pumps=%s（够长的烘焙：%d ms 下限）"
          % (op_ms, ticks, prog["session_pumps"], min_op_ms))
    return prog


def assert_frame_progress(test, proc, note=""):
    """★ 票面第 2 条 ★：进度是真的（探针自己记的那一串）。

    帧数不取被测实现自报的数，取自 [STEP] 的 state=（会话的活范围 start/end）。
    """
    prog = progress_of(proc)
    test.assertIsNotNone(prog, "没有 [PROGRESS] 行：\n%s" % note)
    step = step_of(proc)
    start, end = live_range(step)
    expected = end - start + 1
    frames = int(prog["frames"])
    test.assertEqual(frames, expected,
                     "进度事件的条数（%d）与会话的活范围帧数（%d..%d = %d）对不上：\n%s\n%s"
                     % (frames, start, end, expected, note, prog))
    test.assertEqual(int(prog["frame_first"]), 1, "第一条帧进度不是 1：%s" % prog)
    test.assertEqual(int(prog["frame_last"]), expected, "最后一条帧进度不是总帧数（没到 100%%）：%s" % prog)
    test.assertEqual(int(prog["frame_total"]), expected, "自报的总帧数与会话的活范围对不上：%s" % prog)
    test.assertEqual(prog["per_frame"], "1",
                     "进度**不是每帧 +1**（有跳号/重复 ⇒ 进度不跟帧走）：%s" % prog)
    test.assertEqual(prog["monotone"], "1", "进度序列不是单调不减：%s" % prog)
    # 至少 3 个不同值：per_frame=1 ⇒ 值两两不同 ⇒ 不同值的个数就是条数（>= 3）。
    test.assertGreater(frames, 2, "进度只有 %d 个值（要求 >= 3 个不同值）：%s" % (frames, prog))
    test.assertGreaterEqual(int(prog["stages"]), 1,
                            "帧烘完之后那一段（自洽核对 / 最终核对）没有点名：%s" % prog)
    test.assertNotEqual(prog["stage"], "-", "阶段名是空的：%s" % prog)
    # 结论里**自报**的那几格与探针自己记的并排相同（两边不许漂）。
    test.assertEqual(int(prog["session_frames"]), frames, "结论自报的帧事件条数不同：%s" % prog)
    test.assertEqual(int(prog["session_first"]), 1, prog)
    test.assertEqual(int(prog["session_last"]), expected, prog)
    test.assertEqual(int(prog["session_total"]), expected, prog)
    test.assertEqual(prog["session_per_frame"], "1", prog)
    test.assertEqual(prog["session_monotone"], "1", prog)
    return prog


def assert_the_widget_followed(test, proc, note=""):
    """★ 票面第 2 条的另一半 ★：进度进的是**活控件**（不是探针自己记的一份）。

    探针在**每一条**进度事件之后读一次控件（窗口是先写控件、再转发给探针 ⇒ 读到的是那一条之后的样子）：
      * ahead_max 必须为 0 —— 控件**不许跑到进度前面**（画一根假进度条正是这条要防的形状）；
      * behind_max 有上界 —— 控件按 ≈1% 节流（真资产 7192 帧 ≈100 次写入），落后不许超过一步长；
      * low < high —— 控件真的**走过**（不是停在某一格上给人看）；
      * 最后那一次读数 == 总帧数（末条强制写 ⇒ 最后到 100% 在控件上也成立）。
    """
    prog = progress_of(proc)
    test.assertIsNotNone(prog, "没有 [PROGRESS] 行：\n%s" % note)
    test.assertEqual(prog["widget_found"], "1", "控件 mmdm_progress 不在树上：%s" % prog)
    test.assertEqual(prog["widget_seen"], "1", "控件**一次都没被写过**（进度没进控件）：%s" % prog)
    test.assertEqual(int(prog["widget_ahead_max"]), 0,
                     "控件跑到了进度**前面**（ahead_max=%s）—— 那就是一根假进度条：%s"
                     % (prog["widget_ahead_max"], prog))
    total = int(prog["frame_total"])
    stride = max(1, total // 100)
    test.assertLessEqual(int(prog["widget_behind_max"]), stride + 1,
                         "控件落后进度太多（behind_max=%s > 节流步长 %d+1）—— 它没跟着走：%s"
                         % (prog["widget_behind_max"], stride, prog))
    test.assertLess(int(prog["widget_low"]), int(prog["widget_high"]),
                    "控件一直停在同一个值上（low=%s high=%s）：%s"
                    % (prog["widget_low"], prog["widget_high"], prog))
    test.assertEqual(int(prog["widget_value"]), total,
                     "导出跑完之后控件里不是 100%%（value=%s total=%d）：%s"
                     % (prog["widget_value"], total, prog))
    return prog


def assert_progress_closed(test, proc, note=""):
    """★ 票面第 4 条 ★：失败路径上进度**一次都没动**（不是进度停在某个数上）。

    四条一起判：探针一条事件都没收到 / 结论自报的帧事件 0 条 / 控件一次都没被写 / 控件没亮过。
    """
    prog = progress_of(proc)
    test.assertIsNotNone(prog, "没有 [PROGRESS] 行：\n%s" % note)
    test.assertEqual(int(prog["events"]), 0, "被拒绝的导出还发出了进度事件：%s" % prog)
    test.assertEqual(int(prog["frames"]), 0, prog)
    test.assertEqual(int(prog["session_frames"]), 0, prog)
    test.assertEqual(prog["widget_seen"], "0", "被拒绝的导出还写了控件：%s" % prog)
    test.assertEqual(int(prog["feedback_widget_writes"]), 0, prog)
    test.assertEqual(prog["widget_visible_during"], "0", "被拒绝的导出还亮过进度条：%s" % prog)
    return prog


def assert_no_cancel_is_written(test, step, prog, note=""):
    """★ 票面第 5 条 ★：**界面**与**结论**都要明说本票不提供取消。"""
    test.assertIn(NO_CANCEL, step["message"],
                  "结论里没有写明不提供取消：%s\n%s" % (step["raw"], note))
    during = prog["widget_during_text"] if prog["widget_seen"] == "1" else prog["widget_text"]
    test.assertIn(NO_CANCEL, during,
                  "控件（界面）里没有写明不提供取消：%s\n%s" % (during, note))


# ---------------------------------------------------------------- ① ② ③ ⑤ ⑥：夹具
class ProgressIsRealTest(unittest.TestCase):
    """夹具（4 根骨 / 41 帧）：帧序列 + 控件 + 与 CLI 逐字节对账 + 开/关进度字节相同 + 取消那句话。"""

    @classmethod
    def setUpClass(cls):
        cls.on = work("fixture/progress-on.vmd")
        cls.off = work("fixture/progress-off.vmd")
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                             "export-baked-vmd:" + cls.on)
        cls.proc_off = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                                 "export-baked-vmd:" + cls.off,
                                 env={"MMDM_EXPORT_PROGRESS": "off"})
        cls.cli_sha, cls.cli_product = fixture_cli_sha()
        cls.note = ("  GUI : mmdm_gui.exe --window-probe --profile none --window-op open-model:%s \\\n"
                    "                     --window-op open-motion:%s --window-op export-baked-vmd:%s\n"
                    "  CLI : mmdm.exe bake --model %s --motion %s --output-dir %s --start 0 --end %d "
                    "--physics off" % (FIXTURE_MODEL, FIXTURE_MOTION, cls.on, FIXTURE_MODEL,
                                       FIXTURE_MOTION, TMP + "/cli-out", FIXTURE_END))

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertNotIn("[FAIL]", text_of(self.proc))

    def test_the_product_is_byte_identical_to_the_cli_product(self):
        """★ 票 05 的判据函数继续用（开进度之后产物一个字节都不许变）★"""
        from test_63_export_baked_vmd import assert_exported_product
        step = assert_exported_product(
            self, self.proc, self.on, self.cli_sha,
            source_sha={FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                        FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)},
            note=self.note)
        print("[T68] 夹具：GUI %s 字节 sha256=%s == CLI %s"
              % (re.search(r"产物 (\d+) 字节", step["message"]).group(1),
                 sha256_of(self.on), self.cli_sha))

    def test_the_progress_is_the_real_frame_sequence(self):
        """★ 头号判据之一（反证 A 就红在这里）★"""
        prog = assert_frame_progress(self, self.proc, note=self.note)
        self.assertEqual(prog["seq"], ",".join(str(k) for k in range(1, FIXTURE_END + 2)),
                         "夹具 41 帧的**全序列**不是 1..41（探针在条数 <= 64 时全打）：%s" % prog)
        print("[T68] 夹具：帧进度 %s 条（1..%s，每帧 +1=%s，单调=%s）；阶段事件 %s 条（最后 %s）"
              % (prog["frames"], prog["frame_last"], prog["per_frame"], prog["monotone"],
                 prog["stages"], prog["stage"]))

    def test_the_widget_really_followed_the_progress(self):
        prog = assert_the_widget_followed(self, self.proc, note=self.note)
        print("[T68] 夹具：控件 %s/%s（区间 %s..%s，ahead=%s behind=%s，文字 %r）"
              % (prog["widget_value"], prog["widget_max"], prog["widget_low"], prog["widget_high"],
                 prog["widget_ahead_max"], prog["widget_behind_max"], prog["widget_during_text"]))

    def test_the_event_loop_turned_during_the_fixture_export(self):
        """夹具这一次**也**要转（便宜的那一条；够长的那一条在真资产那个类里）。"""
        assert_responsive(self, self.proc, 1, note=self.note)

    def test_the_bytes_are_the_same_with_and_without_the_progress_feedback(self):
        """★ 票面第 3 条 ★：开进度 / 关进度 ⇒ **逐字节相同**，而且关进度那次真的关掉了。"""
        self.assertEqual(self.proc_off.returncode, 0, text_of(self.proc_off))
        off_sha = sha256_of(self.off)
        on_sha = sha256_of(self.on)
        self.assertEqual(on_sha, off_sha,
                         "开了进度与不开进度导出的字节不同（进度进了产物？）：\n  on  %s\n  off %s"
                         % (on_sha, off_sha))
        self.assertEqual(on_sha, self.cli_sha,
                         "开/关进度那一对都与 CLI 的产物不同：\n  GUI %s\n  CLI %s"
                         % (on_sha, self.cli_sha))
        # 关必须是真的关（否则上面那条判据是空转）：事件 0 条、控件 0 次写入、回调没装；
        # 而**烘焙照样跑了**（结论自报的帧事件 41 条 —— 旁听关掉不影响算子）。
        off = progress_of(self.proc_off)
        self.assertEqual(int(off["events"]), 0, "关进度之后探针还收到了进度事件：%s" % off)
        self.assertEqual(off["feedback_wired"], "0", "关进度之后回调还装着：%s" % off)
        self.assertEqual(int(off["feedback_widget_writes"]), 0, off)
        self.assertEqual(int(off["session_frames"]), FIXTURE_END + 1,
                         "关进度之后烘焙**没有**照样跑完（自报的帧事件条数不对）：%s" % off)
        print("[T68] 开进度 %s == 关进度 %s == CLI %s（关进度那次 events=0 / 控件写入 0 次）"
              % (on_sha[:16], off_sha[:16], self.cli_sha[:16]))

    def test_the_no_cancel_decision_is_written_on_the_interface_and_in_the_outcome(self):
        """★ 票面第 5 条（做出的决定要写出来：本票**不提供取消**）★"""
        step = step_of(self.proc)
        assert_no_cancel_is_written(self, step, progress_of(self.proc), note=self.note)
        print("[T68] 取消：界面与结论都写着 %r" % NO_CANCEL)

    def test_the_progress_is_not_a_command(self):
        """进度是**旁听**：导出那条命令仍然**恰好一行**命令日志（进度不是命令、不进日志）。"""
        step = step_of(self.proc)
        self.assertEqual(step["log_delta"], "1",
                         "导出让命令日志长了不止一行（进度变成命令了？）：%s" % step["raw"])


# ---------------------------------------------------------------- ① ② ⑥：真资产（够长的烘焙）
class LongRealBakeStaysResponsiveTest(unittest.TestCase):
    """★ 票面第 6 条 ★：miku（206 根骨）+ lamb-long（活末帧 7191）真的跑一次 ——
    区间 **0..7191（7192 帧）**、--profile none（physics off，与票 05 量过的代价同一档）。

    这一条是本票界面不冻结的**够长的**量：实测分钟级（票面 Comments 记着原始耗时）。
    require_miku() / require_lamb()：**缺了红**（不是 skip）。
    """

    @classmethod
    def setUpClass(cls):
        cls.model = os.path.relpath(gt.require_miku(), ROOT).replace(os.sep, "/")
        cls.motion = os.path.relpath(gt.require_lamb(), ROOT).replace(os.sep, "/")
        cls.product = work("real/real-export.vmd")
        cls.proc = run_probe("open-model:" + cls.model, "open-motion:" + cls.motion,
                             "export-baked-vmd:" + cls.product, timeout=1800)

    def test_the_probe_is_green_and_reports_the_real_asset(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc)[-4000:])
        step = step_of(self.proc)
        self.assertEqual(step["state_fields"]["bones"], "206", step["raw"])
        self.assertGreater(int(step["state_fields"]["end"]), 7000, step["raw"])

    def test_the_event_loop_really_turned_during_the_long_bake(self):
        """★ 头号判据（反证 B 就红在这里）：够长的烘焙 + 事件循环真的转过 ★"""
        assert_responsive(self, self.proc, 30000, note="真资产 0..7191 帧（分钟级）")

    def test_the_progress_covers_the_whole_real_range(self):
        """7192 帧逐帧报；最后到 100%；每帧 +1（反证 A 就红在这里）。"""
        prog = assert_frame_progress(self, self.proc, note="真资产 0..7191 帧")
        self.assertGreater(int(prog["frames"]), 7000, prog)
        print("[T68] 真资产：帧进度 %s 条（1..%s），阶段 %s %s/%s，首条在 %s ms、末条在 %s ms，"
              "这一次 op 共 %s ms，ticks=%s"
              % (prog["frames"], prog["frame_last"], prog["stage"], prog["stage_step"],
                 prog["stage_steps"], prog["first_event_ms"], prog["last_event_ms"], prog["op_ms"],
                 prog["ticks"]))

    def test_the_real_product_is_on_disk_and_matches_what_the_outcome_reported(self):
        """产物的字节数与 sha256 由 Python 自己算一遍（不读被测实现自报的数当结论）。"""
        step = step_of(self.proc)
        match = re.search(r"产物 (?P<bytes>\d+) 字节 sha256=(?P<sha>[0-9a-f]{64})", step["message"])
        self.assertIsNotNone(match, step["raw"])
        path = absolute(self.product)
        self.assertTrue(os.path.isfile(path), "真资产那一次没有产物：%s" % self.product)
        size = os.path.getsize(path)
        self.assertGreater(size, 1000000,
                           "真资产的产物只有 %d 字节（不像 83MB 那一档）：%s" % (size, step["raw"]))
        self.assertEqual(size, int(match.group("bytes")), step["raw"])
        self.assertEqual(sha256_of(self.product), match.group("sha"), step["raw"])
        print("[T68] 真资产产物：%s %d 字节 sha256=%s" % (self.product, size, match.group("sha")))

    def test_the_progress_is_not_a_command(self):
        self.assertEqual(step_of(self.proc)["log_delta"], "1", step_of(self.proc)["raw"])


# ---------------------------------------------------------------- ④：失败路径 + 回调抛异常
class FailurePathsKeepTheProgressClosedTest(unittest.TestCase):
    """★ 票面第 4 条 ★：被拒绝的导出**一次都没动进度**；回调抛异常**不许**把窗口卡住。"""

    def test_without_a_session_is_refused_and_the_progress_never_moved(self):
        product = work("failure/no-session.vmd")
        proc = run_probe("export-baked-vmd:" + product)
        # 被拒绝 ⇒ rc **非零**（探针自己判"命令点名拒绝"那一条：rc=1）
        self.assertNotEqual(proc.returncode, 0, text_of(proc))
        step = step_of(proc)
        self.assertIn("还没有会话", step["message"], step["raw"])
        assert_progress_closed(self, proc, note=step["raw"])
        self.assertFalse(os.path.exists(absolute(product)), "被拒绝的导出留下了产物：%s" % product)

    def test_without_a_motion_is_refused_and_the_progress_never_moved(self):
        product = work("failure/no-motion.vmd")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "export-baked-vmd:" + product)
        self.assertNotEqual(proc.returncode, 0, text_of(proc))
        step = step_of(proc)
        self.assertIn("还没有动作", step["message"], step["raw"])
        assert_progress_closed(self, proc, note=step["raw"])
        self.assertFalse(os.path.exists(absolute(product)), product)

    def test_a_missing_target_directory_is_refused_and_the_progress_never_moved(self):
        missing = TMP + "/failure/no-such-dir"
        shutil.rmtree(absolute(missing), ignore_errors=True)
        product = missing + "/half.vmd"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:" + product)
        self.assertNotEqual(proc.returncode, 0, text_of(proc))
        step = step_of(proc)
        self.assertIn("不存在", step["message"], step["raw"])
        assert_progress_closed(self, proc, note=step["raw"])
        self.assertFalse(os.path.exists(absolute(product)), product)
        self.assertFalse(os.path.exists(absolute(product + ".part")), product + ".part")

    def test_a_throwing_progress_callback_does_not_freeze_the_window(self):
        """★ 票面验收项 ★：进度回调抛异常 ⇒ 兜住 + 点名 + **导出照样跑完**（产物逐字节相同）。"""
        product = work("failure/throwing-callback.vmd")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:" + product, env={"MMDM_EXPORT_PROGRESS": "throw"})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0,
                         "回调抛异常之后这一次导出没跑完（窗口被卡住了？）：\n%s" % blob[-4000:])
        step = step_of(proc)
        self.assertEqual(step["ok"], "1", step["raw"])
        cli_sha, _ = fixture_cli_sha()
        self.assertEqual(sha256_of(product), cli_sha,
                         "回调抛异常让产物变了（说明异常穿过了烘焙）：\n%s" % step["raw"])
        prog = progress_of(proc)
        self.assertEqual(prog["feedback_thrown"], "1", "注入的异常没有真的抛出来：%s" % prog)
        self.assertGreaterEqual(int(prog["session_callback_errors"]), 1,
                                "回调抛的异常没有被兜住并点名：%s" % prog)
        self.assertIn("进度回调抛了异常", prog["session_callback_error"],
                      "点名文本里没说清是进度回调抛的：%s" % prog)
        self.assertIn("点名", step["message"], step["raw"])
        self.assertNotIn("[FAIL]", blob, blob[-4000:])
        print("[T68] 回调抛异常：兜住并点名（%s），导出照样跑完、产物 %s == CLI %s"
              % (prog["session_callback_error"][:40], sha256_of(product)[:16], cli_sha[:16]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
