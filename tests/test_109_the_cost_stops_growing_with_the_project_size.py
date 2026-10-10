#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**一次**：三档规模都跑在同一台窗口上），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。一台窗口跑完三档是这笔预算小的原因。
"""一条会话命令的代价不再随工程规模长：同一份小脚本在 1× / 2× / 4× 规模上各跑一次，比两次读数。

判的是**行为与集合**，不判措辞：

* **规模那一档是动作侧**：真资产（miku.pmx：206 骨 / 25164 顶点）当**固定点**，动作按
  tools/mmd_harness/scale_motion.py 造三份**共享同一帧域**（0..7191）的样本，键数 15038 / 30076 / 60152。
  模型侧的倍数样本一份都不造（本票不做），几何那一轴靠"三档用的是同一个模型"固定住。
* **只读命令的斜率**：同一段小脚本（选一根骨 + 擦到它已经站着的帧）在三档上的 `duration_ms`，
  逐对算微秒 / 键的斜率。被换掉的那个形状实测是 2.2 µs/键（notes-scale §6 那次真跑），闸是它的零头。
  **先 print 全部原始数字，再 assert**；量在醒着的机器上（前提在断言前面打出来）。
* **那几相一个都不动**：一条常规（只读）命令里 `edit_digest` / `motion_encode` /
  `viewport_assembly` / `outline_and_live_range` 的 calls 差必须是 **0** —— 这四相正是
  "每条命令都重算一遍与这次改动无关的东西"那笔账（01 的分相读数就是量它的）。判据**先把原始数字打
  出来**，再断言。
* **编辑命令：如实记、分开判**。一条真的改了值的编辑命令**必须**把改前 / 改后两份数据各摘要一遍 ——
  那是值契约（`wrote_edit` 与篡改探测都锚在它上面），所以它的耗时**不是平的**，也不该假装是平的。
  这里判的是另一半：编辑里除了那份摘要之外**没有第二笔随键数长**的账
  （`excess_ms = duration_ms - edit_digest.ms` 的涨幅必须远小于那份摘要自己的涨幅）。原始数字全打
  出来，三格（两档的摘要、两档的 excess）都落在断言前面。
* **每次编辑都是真的编辑**（避开"键值没变会短路"那个坑）：样本里每个键的平移值都由（轨道，键）算出、
  落在 [0, 1) 里，而判据脚本写进去的那个数在 [0, 1) 之外 —— 结构上撞不上；同一次运行的两次编辑写的
  也**不是同一个数**（把同一个值再写一遍是写回缝的短路，那一档测的就不是编辑了）。真跑那一半也读得到：
  每个编辑括号里撤销深度真的涨一格、摘要真的算两遍。
* **反证能红**：同一条判据函数喂给"改动前那个形状"（只读命令每条约 2.2 µs/键的线性、四相都在动、
  编辑里多一笔产物编码）必须红，并点名它判的是哪两档、期望多少、实际拿到多少。三条臂的控制组
  都先自证本次真跑的读数本来是绿的。

harness 与别处共用：起窗口、发请求、收答案都是 tests/test_92_control_port.py 那个 Port（同一形状，
一台窗口跑完整串请求）；真资产由 tests/ground_truth.py 定位（缺 ⇒ 红，不 skip）；样本落在
tests/tmp_root.py 那**一个**临时根下面（build/test-tmp/<模块>/samples），不是随包的资产
（assets/fixtures 那棵树整棵被 test_02 逐字节对死，样本不进那里）。
"""
import json
import os
import platform
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
import tmp_root                                       # noqa: E402 —— 临时文件的唯一落点
from test_92_control_port import Port                  # noqa: E402 —— 既有那个起真窗口的 harness
from mmd_harness import scale_motion                   # noqa: E402 —— 动作侧倍数样本的唯一生成器

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

#: 那七个相位的稳定名（产品那边同一组名字；判据按名字取值）。
PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state_and_log", "outline_and_live_range", "real_time_world_advance")
#: 本票判的那四相：今天**不再**跟着工程规模长的那些（一条常规命令里一次都不许出现）。
SIZE_PHASES = ("edit_digest", "motion_encode", "viewport_assembly", "outline_and_live_range")
CALLS_KEY = "calls"
MS_KEY = "ms"

#: 三档规模与它们的键数。**共享同一帧域**（0..7191），所以两档之间的差里没有"帧深"那一项。
SCALES = scale_motion.DEFAULT_SCALES                   # (1, 2, 4)
KEYS_PER_TRACK = scale_motion.DEFAULT_KEYS_PER_TRACK   # 1× 每轨 73 个键 ⇒ 206 轨 ⇒ 15038 键
SPAN = scale_motion.DEFAULT_SPAN                       # 0..7191，与真动作同一条帧域
#: 那**同一段**小脚本：一条纯读命令（选一根骨 + 擦到它已经站着的帧）。三档跑的字面量逐字相同。
READ_SCRIPT = "mmdm.session.select_bone(0)\nmmdm.session.set_frame(0)"
#: 编辑那一段：改的是第 0 根骨在当前帧上的平移 y，值由生成器给（与样本里任何值都不同）。
EDIT_COMPONENT = "py"
#: 一个括号重复几次：取最小的那一次（干扰最少的那一份读数），**每一次原始读数都打出来**。
READ_REPEATS = 3
EDIT_REPEATS = 2
#: 每一次编辑写的值 = 生成器那个基准 + 序号 × 这一小步。**每一次都不同**：把同一个值再写一遍是写回缝的
#: 短路（wrote_edit=false，这一段一个字节都不重算），那一档测的就不是编辑了。同一个序号在三档上写的
#: 是同一个值 —— "同一段小脚本"这一条因此还是成立的。
EDIT_VALUE_STEP = 0.0001


def edit_value(repeat):
    """第 repeat 次编辑写进去的那个数（每一次都不同，且都在 [0, 1) 之外）。"""
    return scale_motion.PROBE_VALUE + repeat * EDIT_VALUE_STEP

#: 只读命令的斜率闸（微秒 / 键）。被换掉的那个形状实测是 **2.2 µs/键**（notes-scale §6：同一份
#: select_bone 在 15038 / 30076 / 60152 键上是 127.6 / 168.8 / 226.4 ms），闸是它的零头。
MAX_READ_SLOPE_US_PER_KEY = 0.5

#: 编辑命令那一半的闸：除了摘要之外那笔账的涨幅，最多只许是那份摘要自己涨幅的这个比例。
#: 为什么不是一个绝对的 µs/键：摘要自己就随键数长（它是值契约），把两者放在**同一个比例**里判，
#: 换一台机器时那两笔账一起变，比例不跟着漂。实测见模块自己打出来的那张表。
EDIT_EXCESS_FRACTION = 0.25

#: 反证臂喂进去的"改动前那个形状"：只读命令的逐档读数（生产者 = notes-scale §6 那次真跑，
#: 同一份 select_bone / 同一台机器家族 / 同一个模型；15038 / 30076 / 60152 键）。
BEFORE_READ_POINTS = (("scale-1x", 15038, 127.6), ("scale-2x", 30076, 168.8), ("scale-4x", 60152, 226.4))
#: 反证臂喂进去的"改动前那个形状"：一条常规命令里的四相 calls
#: （生产者 = 票 03 / 04 / 05 各自票面里那条"改动前"的读数：摘要每条命令 1 遍、装配 3 次、
#: 大纲与活范围 1 次）。
BEFORE_SIZE_PHASE_CALLS = {"edit_digest": 1, "motion_encode": 0, "viewport_assembly": 3,
                           "outline_and_live_range": 1}
#: 反证臂喂进去的"编辑里多一笔产物编码"：一个编辑括号的 duration_ms / edit_digest.ms
#: （改动前那个形状：产物编码真的在普通编辑里跑过，而它随键数长 —— 那笔账见票 04 §3 的 30.845 ms / 15k 键）。
BEFORE_EDIT_POINTS = (("scale-1x", 15038, 200.0, 180.0), ("scale-4x", 60152, 700.0, 360.0))


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def slope_us_per_key(earlier, later):
    """两档之间"每条命令的耗时"对"键数"的斜率（微秒 / 键）：(keys, ms) 两点。"""
    return (later[1] - earlier[1]) * 1000.0 / float(later[0] - earlier[0])


def read_slope_problems(label, points, ceiling_us_per_key):
    """一段只读脚本在两个规模上的斜率：逐对算，任何一对超过闸就点名那一对与两个数。

    points = [(档名, 键数, duration_ms), ...]。它只用**两次读数之差**这一个数，所以把这一份读数换成
    "改动前那个形状"的那一份（2.2 µs/键），它照样判 —— 反证臂就是这么做的，不必去改产品。
    """
    ordered = sorted(points, key=lambda point: point[1])
    if len(ordered) < 2:
        return ["%s: %d reading(s) is not a slope (a comparison needs at least two scales)"
                % (label, len(ordered))]
    problems = []
    for earlier, later in zip(ordered, ordered[1:]):
        slope = slope_us_per_key((earlier[1], earlier[2]), (later[1], later[2]))
        if slope > ceiling_us_per_key:
            problems.append("%s: %s -> %s costs %.3f us per key (%d keys: %r ms -> %d keys: %r ms), over"
                            " the %.3f us/key ceiling: this command's cost still grows with the project's"
                            " size" % (label, earlier[0], later[0], slope, earlier[1], earlier[2],
                                       later[1], later[2], ceiling_us_per_key))
    return problems


def size_phase_problems(label, delta, phases):
    """一条常规命令里那几相一个都不许动：每一相的 calls 差必须是 0。-> [problem, ...]"""
    problems = []
    for phase in phases:
        reading = delta.get(phase) if isinstance(delta, dict) else None
        calls = reading.get(CALLS_KEY) if isinstance(reading, dict) else None
        if calls is None:
            problems.append("%s: this bracket carries no call count for %s (the reading is %r)"
                            % (label, phase, reading))
            continue
        if int(calls) != 0:
            problems.append("%s: %s ran %d time(s) inside an ordinary command; this phase is supposed to"
                            " run exactly 0 (the data it recomputes is not what this command changed,"
                            " and it used to be recomputed on every command): %s"
                            % (label, phase, int(calls), json.dumps(reading)))
    return problems


def edit_excess_problems(label, points, fraction):
    """编辑命令除摘要之外那笔账的涨幅：必须远小于那份摘要自己的涨幅。

    points = [(档名, 键数, duration_ms, edit_digest_ms), ...]。excess = duration_ms - edit_digest_ms。
    两个规模上各取一份读数，判 excess 的涨幅 <= fraction × 摘要的涨幅。
    """
    ordered = sorted(points, key=lambda point: point[1])
    if len(ordered) < 2:
        return ["%s: %d reading(s) is not a comparison (an edit needs at least two scales)"
                % (label, len(ordered))]
    first, last = ordered[0], ordered[-1]
    digest_growth = last[3] - first[3]
    excess_growth = (last[2] - last[3]) - (first[2] - first[3])
    allowed = fraction * digest_growth
    if digest_growth <= 0:
        return ["%s: the digest did not grow at all between %s (%r ms) and %s (%r ms): either the samples"
                " stopped scaling or the two digests are answering a remembered value"
                % (label, first[0], first[3], last[0], last[3])]
    problems = []
    if excess_growth > allowed:
        problems.append("%s: an edit pays %.1f ms more than the edit-data digest between %s (%d keys:"
                        " duration %r ms, digest %r ms) and %s (%d keys: duration %r ms, digest %r ms)"
                        " - that is %.3f us/key of work that is NOT the digest, over the %.2f x the"
                        " digest's own growth (%.1f ms) this criterion allows"
                        % (label, excess_growth, first[0], first[1], first[2], first[3], last[0],
                           last[1], last[2], last[3],
                           excess_growth * 1000.0 / float(last[1] - first[1]), fraction, digest_growth))
    return problems


def delta_of(before, after):
    """两次累计读数之差：按**名字**减，不假设顺序，也不假设只有六个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
                       MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6)}
    return delta


class TheCostStopsGrowingWithTheProjectSizeTest(unittest.TestCase):
    """同一份小脚本在 1× / 2× / 4× 动作规模上各跑一次：只读命令的斜率、那四相的 calls、编辑那笔账。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先付一次窗口冷启。
        cls.model = ground_truth.require_miku()
        cls.probe = cls.inspect_bones(cls.model)
        #   样本落在**唯一**那个临时根下面；每一次重跑都从空目录开始（样本是生成的证据，不是随包的资产）。
        cls.sample_dir = os.path.join(
            tmp_root.tmp_dir("test_109_the_cost_stops_growing_with_the_project_size"), "samples")
        if os.path.isdir(cls.sample_dir):
            shutil.rmtree(cls.sample_dir)
        cls.family = scale_motion.build_scales(cls.sample_dir, cls.probe["names"],
                                               model_name=cls.probe["model_name"])
        cls.port = Port(label="t109-cost-stops-growing")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.scales = []          # 每档一条：样本、会话、只读括号的每一次读数、编辑括号的每一次读数
        for record in cls.family:
            cls.scales.append(cls.measure_one_scale(record))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一台窗口上的几件小事（只有一处实现，判据不自己拼请求）----

    @classmethod
    def inspect_bones(cls, model):
        """真资产的骨名（按模型里的顺序）：样本的轨道就是它们 —— 几何那一轴因此是本跑的固定点。"""
        proc = subprocess.run([MMDM, "inspect", "--model", model, "--format", "json"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise AssertionError("inspecting the real model failed (%d): %s"
                                 % (proc.returncode, fold(proc.stderr or proc.stdout)))
        entry = json.loads(proc.stdout)["models"][0]
        return {"model_name": entry["name"], "names": [bone["name"] for bone in entry["bones"]],
                "bones": len(entry["bones"]), "vertices": entry["counts"]["vertices"]}

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request, read_timeout=900)

    @classmethod
    def run_command(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        block = cls.ask({"op": "phases"}).get("phases")
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, label, code):
        """一个括号：读一次、跑那段脚本、再读一次。原始数字在这里就打出来。"""
        before = cls.phases()
        answer = cls.run_command(code)
        after = cls.phases()
        delta = delta_of(before, after)
        record = {"label": label, "code": code, "duration_ms": answer.get("duration_ms"),
                  "waited_ms": (answer.get("queue") or {}).get("waited_ms"),
                  "ok": answer.get("ok"),
                  "undo_depth": (answer.get("state") or {}).get("undo_depth"),
                  "frame": (answer.get("state") or {}).get("frame"),
                  "world_frame": (answer.get("state") or {}).get("world_frame"),
                  "delta": delta,
                  "digest_ms": float((delta.get("edit_digest") or {}).get(MS_KEY) or 0.0),
                  "replay_ms": float((delta.get("evaluation_replay") or {}).get(MS_KEY) or 0.0)}
        print("[T109] bracket %s: %s" % (label, code.replace("\n", " | ")))
        print("[T109]   duration_ms=%r queue.waited_ms=%r ok=%r undo_depth=%r frame=%r world_frame=%r"
              % (record["duration_ms"], record["waited_ms"], record["ok"], record["undo_depth"],
                 record["frame"], record["world_frame"]))
        for phase in PHASE_NAMES:
            reading = delta.get(phase) or {}
            print("[T109]   %-24s calls=%-4s ms=%s"
                  % (phase, reading.get(CALLS_KEY), reading.get(MS_KEY)))
        return record

    @classmethod
    def measure_one_scale(cls, record):
        """一档规模：把会话换成这一份样本，再各取若干次只读括号与编辑括号的读数。"""
        label = record["label"]
        for code in ("mmdm.session.open_model(%r)" % cls.model,
                     "mmdm.session.open_motion(%r)" % record["path"]):
            answer = cls.run_command(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (code, fold(json.dumps(answer))))
        print("[T109] scale %s: keys=%d tracks=%d keys/track=%d bytes=%d span=%d"
              % (label, record["keys"], record["tracks"], record["keys_per_track"], record["bytes"],
                 record["span"]))
        #   括号之外的两步：选一根骨、擦到它已经站着的帧（世界留在起始帧上不动）。
        cls.run_command("mmdm.session.select_bone(0)")
        cls.run_command("mmdm.session.set_frame(0)")
        reads = [cls.bracket("%s read[%d]" % (label, i), READ_SCRIPT) for i in range(READ_REPEATS)]
        #   每一次编辑写的是**另一个**值：写回缝在值没变时会短路，那一段测的就不是编辑了。
        edits = [cls.bracket("%s edit[%d]" % (label, i),
                             "mmdm.session.edit_pose(%r, %r)" % (EDIT_COMPONENT, edit_value(i)))
                 for i in range(EDIT_REPEATS)]
        return {"label": label, "record": record, "reads": reads, "edits": edits}

    @classmethod
    def cheapest(cls, brackets, key):
        """一组重复读数里最小的那一个（干扰最少的那一份）：交回**那一个括号**。

        为什么不是每一格各取最小：一个括号的 duration_ms 与它自己那两格分相读数必须来自同一次运行
        （摘要那两遍就在那条命令里），混着取最小的会把两笔账配错，excess 就成了两个括号相减出来的数。
        """
        return min(brackets, key=lambda bracket: float(bracket[key]))

    # ---- 判据 ----

    def test_the_readings_come_from_one_real_run_on_the_real_fixtures(self):
        #   量在醒着的机器上；这台机器的前提与三档的形状都在断言前面打出来。
        print("[T109] the premise: %s, %s cpu(s), offscreen window (no real window), an awake machine"
              % (platform.platform(), os.cpu_count()))
        print("[T109] the fixed point on the geometry axis: %s (%d bones, %d vertices)"
              % (self.model, self.probe["bones"], self.probe["vertices"]))
        for scale in self.scales:
            record = scale["record"]
            print("[T109] sample %s: keys=%d tracks=%d keys/track=%d bytes=%d path=%s"
                  % (scale["label"], record["keys"], record["tracks"], record["keys_per_track"],
                     record["bytes"], record["path"]))
            #   规模那一档真的只动了键数：每轨键数 = 基准 × 倍数，帧域与轨道数一格不动。
            self.assertEqual(record["keys_per_track"], KEYS_PER_TRACK * record["scale"],
                             "sample %s carries %d keys per track, not the %d the scale knob asks for"
                             % (scale["label"], record["keys_per_track"],
                                KEYS_PER_TRACK * record["scale"]))
            self.assertEqual(record["span"], SPAN,
                             "sample %s spans 0..%d, not the frame domain 0..%d the family shares"
                             % (scale["label"], record["span"], SPAN))
        #   三档共享同一帧域：所以两档之间的差里没有"帧深"那一项。
        spans = sorted(set(scale["record"]["span"] for scale in self.scales))
        self.assertEqual(len(spans), 1,
                         "the three scales do not share one frame domain (%s), so a difference between"
                         " two of them mixes in the frame depth" % spans)
        keys = sorted(scale["record"]["keys"] for scale in self.scales)
        self.assertEqual(len(set(keys)), len(keys),
                         "two scales have the same key count (%s), so the key-count axis is not scaled at"
                         " all and the slope would be divided by zero" % keys)
        #   每一次编辑都是**真的**编辑（避开"键值没变会短路"那个坑）：撤销深度真的涨一格、
        #   摘要真的算两遍。这是真跑的读数，不是从样本的构造里推的。
        for scale in self.scales:
            depth = 0
            for bracket in scale["edits"]:
                self.assertTrue(bracket["ok"], "an edit in %s did not run: %s"
                                % (scale["label"], fold(json.dumps(bracket))))
                self.assertGreater(int(bracket["undo_depth"] or 0), depth,
                                   "an edit in %s produced no undo step (depth %r -> %r): the value it"
                                   " wrote was already there, so this bracket is the short-circuit and"
                                   " not an edit" % (scale["label"], depth, bracket["undo_depth"]))
                depth = int(bracket["undo_depth"] or 0)
                self.assertEqual(int((bracket["delta"].get("edit_digest") or {}).get(CALLS_KEY) or 0), 2,
                                 "an edit in %s digested the edit data %r time(s), not the pair (before /"
                                 " after) the value contract asks for: %s"
                                 % (scale["label"],
                                    (bracket["delta"].get("edit_digest") or {}).get(CALLS_KEY),
                                    json.dumps(bracket["delta"])))
        self.assertEqual(len(self.scales), len(SCALES), "not every scale was measured")

    def test_the_read_only_command_no_longer_grows_with_the_size(self):
        #   同一份小脚本在三档上的 duration_ms（每一档取重复里最小的那一次；原始读数都在上面打出来了）。
        points = [(scale["label"], scale["record"]["keys"],
                   self.cheapest(scale["reads"], "duration_ms")["duration_ms"]) for scale in self.scales]
        print("[T109] the read-only command, one point per scale (the least of %d repeats each):"
              % READ_REPEATS)
        for label, keys, ms in points:
            print("[T109]   %-10s keys=%-7d duration_ms=%r" % (label, keys, ms))
        ordered = sorted(points, key=lambda point: point[1])
        for earlier, later in zip(ordered, ordered[1:]):
            print("[T109]   slope %s -> %s = %.4f us/key"
                  % (earlier[0], later[0],
                     slope_us_per_key((earlier[1], earlier[2]), (later[1], later[2]))))
        problems = read_slope_problems("the read-only command", points, MAX_READ_SLOPE_US_PER_KEY)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_phases_that_used_to_grow_do_not_move_on_an_ordinary_command(self):
        #   那四相是"每条命令都重算一遍与这次改动无关的东西"那笔账；一条常规命令里一次都不许出现。
        problems = []
        for scale in self.scales:
            for bracket in scale["reads"]:
                print("[T109] %s: %s"
                      % (bracket["label"],
                         "  ".join("%s=%s" % (phase, (bracket["delta"].get(phase) or {}).get(CALLS_KEY))
                                   for phase in SIZE_PHASES)))
                problems += size_phase_problems(bracket["label"], bracket["delta"], SIZE_PHASES)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_edit_command_pays_the_digest_and_no_other_size_term(self):
        #   一条真的改了值的编辑命令**必须**把改前 / 改后两份数据各摘要一遍（值契约），所以它的耗时
        #   不是平的 —— 判的是另一半：除摘要之外那笔账的涨幅必须远小于那两遍摘要自己的涨幅。
        points = []
        for scale in self.scales:
            bracket = self.cheapest(scale["edits"], "duration_ms")
            points.append((scale["label"], scale["record"]["keys"], bracket["duration_ms"],
                           bracket["digest_ms"]))
        print("[T109] the edit command, one point per scale (the least of %d repeats each):" % EDIT_REPEATS)
        for label, keys, duration, digest in points:
            print("[T109]   %-10s keys=%-7d duration_ms=%r edit_digest.ms=%r excess_ms=%.1f"
                  % (label, keys, duration, digest, duration - digest))
        ordered = sorted(points, key=lambda point: point[1])
        if len(ordered) >= 2:
            first, last = ordered[0], ordered[-1]
            print("[T109]   digest growth=%.1f ms, excess growth=%.1f ms (allowed: %.1f ms = %.2f x the"
                  " digest's growth; that is %.3f us/key of non-digest work)"
                  % (last[3] - first[3], (last[2] - last[3]) - (first[2] - first[3]),
                     EDIT_EXCESS_FRACTION * (last[3] - first[3]), EDIT_EXCESS_FRACTION,
                     ((last[2] - last[3]) - (first[2] - first[3])) * 1000.0 / float(last[1] - first[1])))
        problems = edit_excess_problems("the edit command", points, EDIT_EXCESS_FRACTION)
        self.assertEqual(problems, [], "\n".join(problems))

    # ---- 反证臂（常驻：不改产品也能红的那几条）----

    def test_the_read_slope_criterion_is_red_on_the_shape_it_replaced(self):
        #   同一条判据函数，喂给"改动前那个形状"的那一份读数（2.2 µs/键，生产者 = notes-scale §6）：
        #   它必须红，而且点名它判的是哪两档、期望多少、实际拿到多少。控制组先自证本次真跑是绿的。
        measured = [(scale["label"], scale["record"]["keys"],
                     self.cheapest(scale["reads"], "duration_ms")["duration_ms"])
                    for scale in self.scales]
        control = read_slope_problems("the read-only command", measured, MAX_READ_SLOPE_US_PER_KEY)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = read_slope_problems("the read-only command", BEFORE_READ_POINTS, MAX_READ_SLOPE_US_PER_KEY)
        self.assertTrue(problems, "a command that costs 2.2 us per key is still judged flat => this"
                                  " criterion spins on nothing")
        self.assertIn("scale-4x", "\n".join(problems),
                      "when it goes red it has to name the scales it compared: %s" % problems)

    def test_the_phase_criterion_is_red_on_the_shape_it_replaced(self):
        #   同一条判据函数，喂给"四相都在动"的那一份读数（每条常规命令：摘要 1 遍、装配 3 次、
        #   大纲与活范围 1 次）。控制组先自证本次真跑是绿的。
        control = []
        for scale in self.scales:
            for bracket in scale["reads"]:
                control += size_phase_problems(bracket["label"], bracket["delta"], SIZE_PHASES)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        before = dict((phase, {CALLS_KEY: calls, MS_KEY: 1.0})
                      for phase, calls in BEFORE_SIZE_PHASE_CALLS.items())
        problems = size_phase_problems("a command from before the change", before, SIZE_PHASES)
        self.assertTrue(problems, "an ordinary command that still digests the whole edit data is judged"
                                  " as fine => this criterion spins on nothing")
        self.assertIn("edit_digest", "\n".join(problems),
                      "when it goes red it has to name the phase it judged: %s" % problems)

    def test_the_edit_criterion_is_red_when_a_second_size_term_rides_along(self):
        #   同一条判据函数，喂给"编辑里又多了一笔随键数长的账"的那一份读数（改动前那个形状：产物编码
        #   真的在普通编辑里跑过，1× 一遍 ~30 ms、4× 四倍）。控制组先自证本次真跑是绿的。
        measured = []
        for scale in self.scales:
            bracket = self.cheapest(scale["edits"], "duration_ms")
            measured.append((scale["label"], scale["record"]["keys"], bracket["duration_ms"],
                             bracket["digest_ms"]))
        control = edit_excess_problems("the edit command", measured, EDIT_EXCESS_FRACTION)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = edit_excess_problems("an edit from before the change", BEFORE_EDIT_POINTS,
                                        EDIT_EXCESS_FRACTION)
        self.assertTrue(problems, "an edit that also re-encodes the whole motion on every edit is judged"
                                  " as fine => this criterion cannot see a second size term")
        self.assertIn("scale-4x", "\n".join(problems),
                      "when it goes red it has to name the scales it compared: %s" % problems)


if __name__ == "__main__":
    unittest.main(verbosity=2)
