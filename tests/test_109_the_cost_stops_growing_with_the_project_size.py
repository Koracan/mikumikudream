#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 本模块**不起窗口进程**（票 14 把它那一族判据开在**没有窗口的宿主**上：`mmdm --session start` 起的
#   mmdm.exe，它不链 Qt），所以它在 tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里**没有**一行
#   —— 迁移的理由逐条写在那个文件里那张判据宿主分布表上（WINDOWLESS_HOST_MODULES）。
"""一条会话上的动作的代价与工程规模无关：**行为那一半**留在这里，计时那一半搬去了 bench。

ADR-0037：结论依赖墙钟的判据有自己的入口（`mise run bench`），判据只许同一次跑内的两臂之差。
所以本文件里那两条**结论依赖墙钟**的判据（只读命令的斜率、编辑命令的 excess 对摘要涨幅的比例）
连同它们的控制臂与反证臂一起搬进了 `benchmarks/cost_vs_project_size.py`，常量一个没动；本文件留下
的是**行为那一半**（读的是调用数与撤销深度，不读墙钟），照旧在快档里绿：

* **规模那一档是动作侧**：真资产（miku.pmx：206 骨 / 25164 顶点）当**固定点**，动作按
  tools/mmd_harness/scale_motion.py 造三份**共享同一帧域**（0..7191）的样本，键数 15038 / 30076 / 60152。
  模型侧的倍数样本一份都不造（本票不做），几何那一轴靠"三档用的是同一个模型"固定住。
* **那几相一个都不动**：一条常规（只读）命令里 `edit_digest` / `motion_encode` /
  `viewport_assembly` / `outline_and_live_range` 的 calls 差必须是 **0** —— 这四相正是
  "每条命令都重算一遍与这次改动无关的东西"那笔账（01 的分相读数就是量它的）。判据**先把原始数字打
  出来**，再断言。
* **一条编辑命令也一遍都不算**：一条真的改了值的编辑命令里 `edit_digest` 的 calls 差必须恰好是 **0**
  —— 那份摘要是另一条点名请求的事（谁点名谁付那笔钱，见 tests/test_104）。耗时因此**不是平的**，
  也不该假装是平的：编辑那一笔随键数长的账是计时判据，主人是上面那一条 bench 待测项。
* **每次编辑都是真的编辑**（避开"键值没变会短路"那个坑）：样本里每个键的平移值都由（轨道，键）算出、
  落在 [0, 1) 里，而判据脚本写进去的那个数在 [0, 1) 之外 —— 结构上撞不上；同一次运行的两次编辑写的
  也**不是同一个数**（把同一个值再写一遍是写回缝的短路，那一档测的就不是编辑了）。真跑那一半也读得到：
  每个编辑括号里撤销深度真的涨一格（产品自己的记账：只有真的改了值才记）。
* **样本形状**：每轨键数 = 基准 × 倍数、三档共享同一帧域、三档的键数互不相同（那是"两档之间差的只有
  规模"这条前提）。
* **反证能红**：四相那一条判据函数喂给"改动前那个形状"（每条常规命令：摘要 1 遍、装配 3 次、
  大纲与活范围 1 次）必须红，并点名它判的是哪一相、期望多少、实际拿到多少；控制组先自证本次真跑
  的读数本来是绿的。

这些判据的输入里**没有墙钟**：读的是相位账的调用数与会话的撤销深度（`duration_ms` 与分相的 `ms`
是这一跑自己的原始读数，**只打不判**）。档位语义一个字没动，本模块照旧在快档里。

harness 与别处共用：起**没有窗口的宿主**、发请求、收答案都是 tests/windowless_host_support.py 的
PortOnAHostWithNoWindow（同一形状，一台宿主跑完整串请求）；真资产由 tests/ground_truth.py 定位
（缺 ⇒ 红，不 skip）；样本落在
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
from windowless_host_support import PortOnAHostWithNoWindow   # noqa: E402 —— 那台没有窗口的宿主
from mmd_harness import scale_motion                   # noqa: E402 —— 动作侧倍数样本的唯一生成器

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")

#: 那八个相位的稳定名（产品那边同一组名字；判据按名字取值）。
PHASE_NAMES = ("edit_digest", "motion_encode", "viewport_assembly", "evaluation_replay",
               "state_and_log", "outline_and_live_range", "real_time_world_advance",
               "viewport_beat_present")
#: 本票判的那四相：今天**不再**跟着工程规模长的那些（一条常规命令里一次都不许出现）。
SIZE_PHASES = ("edit_digest", "motion_encode", "viewport_assembly", "outline_and_live_range")
CALLS_KEY = "calls"
MS_KEY = "ms"

#: 三档规模与它们的键数。**共享同一帧域**（0..7191），所以两档之间的差里没有"帧深"那一项。
SCALES = scale_motion.DEFAULT_SCALES                   # (1, 2, 4)
KEYS_PER_TRACK = scale_motion.DEFAULT_KEYS_PER_TRACK   # 1× 每轨 73 个键 ⇒ 206 轨 ⇒ 15038 键
SPAN = scale_motion.DEFAULT_SPAN                       # 0..7191，与真动作同一条帧域
#: 那**同一段**小脚本：一条纯读命令（选一根骨 + 擦到它已经站着的帧）。三档跑的字面量逐字相同。
READ_SCRIPT = "mmdm.invoke_operator('select_bone', index=0)['data']\nmmdm.invoke_operator('set_frame', frame=0)['data']"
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


#: 反证臂喂进去的"改动前那个形状"：一条常规命令里的四相 calls
#: （生产者 = 票 03 / 04 / 05 各自票面里那条"改动前"的读数：摘要每条命令 1 遍、装配 3 次、
#: 大纲与活范围 1 次）。
BEFORE_SIZE_PHASE_CALLS = {"edit_digest": 1, "motion_encode": 0, "viewport_assembly": 3,
                           "outline_and_live_range": 1}


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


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


def delta_of(before, after):
    """两次累计读数之差：按**名字**减，不假设顺序，也不假设只有这几个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0),
                       MS_KEY: round(float(now.get(MS_KEY) or 0.0) - float(was.get(MS_KEY) or 0.0), 6)}
    return delta


class TheCostStopsGrowingWithTheProjectSizeTest(unittest.TestCase):
    """同一份小脚本在 1× / 2× / 4× 动作规模上各跑一次：那四相的 calls、每条编辑一遍摘要都不算、
    每次编辑真的改了值（撤销深度真的涨）。只读命令的斜率与编辑那笔账的涨幅是**计时判据**，
    它们的主人是 benchmarks/cost_vs_project_size.py。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先把那台宿主起起来。
        cls.model = ground_truth.require_miku()
        cls.probe = cls.inspect_bones(cls.model)
        #   样本落在**唯一**那个临时根下面；每一次重跑都从空目录开始（样本是生成的证据，不是随包的资产）。
        cls.sample_dir = os.path.join(
            tmp_root.tmp_dir("test_109_the_cost_stops_growing_with_the_project_size"), "samples")
        if os.path.isdir(cls.sample_dir):
            shutil.rmtree(cls.sample_dir)
        cls.family = scale_motion.build_scales(cls.sample_dir, cls.probe["names"],
                                               model_name=cls.probe["model_name"])
        cls.port = PortOnAHostWithNoWindow(label="t109-cost-stops-growing")
        if cls.port.port is None:
            raise AssertionError("the host opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        cls.scales = []          # 每档一条：样本、会话、只读括号的每一次读数、编辑括号的每一次读数
        for record in cls.family:
            cls.scales.append(cls.measure_one_scale(record))

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一台宿主上的几件小事（只有一处实现，判据不自己拼请求）----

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
        """一个括号：读一次、跑那段脚本、再读一次。原始数字在这里就打出来。

        duration_ms 与分相的 ms 是这一跑自己的原始读数：本模块**只打不判**（判的是 calls 差与撤销
        深度），计时那两条判据的主人是 benchmarks/cost_vs_project_size.py。
        """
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
        for code in ("mmdm.invoke_operator('open_model', path=%r)['data']" % cls.model,
                     "mmdm.invoke_operator('open_motion', path=%r)['data']" % record["path"]):
            answer = cls.run_command(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (code, fold(json.dumps(answer))))
        print("[T109] scale %s: keys=%d tracks=%d keys/track=%d bytes=%d span=%d"
              % (label, record["keys"], record["tracks"], record["keys_per_track"], record["bytes"],
                 record["span"]))
        #   括号之外的两步：选一根骨、擦到它已经站着的帧（世界留在起始帧上不动）。
        cls.run_command("mmdm.invoke_operator('select_bone', index=0)['data']")
        cls.run_command("mmdm.invoke_operator('set_frame', frame=0)['data']")
        reads = [cls.bracket("%s read[%d]" % (label, i), READ_SCRIPT) for i in range(READ_REPEATS)]
        #   每一次编辑写的是**另一个**值：写回缝在值没变时会短路，那一段测的就不是编辑了。
        edits = [cls.bracket("%s edit[%d]" % (label, i),
                             "mmdm.invoke_operator('edit_pose', component=%r, value=%r)['data']" % (EDIT_COMPONENT, edit_value(i)))
                 for i in range(EDIT_REPEATS)]
        return {"label": label, "record": record, "reads": reads, "edits": edits}

    # ---- 判据 ----

    def test_the_readings_come_from_one_real_run_on_the_real_fixtures(self):
        #   量在醒着的机器上；这台机器的前提与三档的形状都在断言前面打出来。
        print("[T109] the premise: %s, %s cpu(s), a host with no window, an awake machine"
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
        #   每一次编辑都是**真的**编辑（避开"键值没变会短路"那个坑）：撤销深度真的涨一格，而
        #   那条命令一遍摘要都不算（要摘要的人点名）。这是真跑的读数，不是从样本的构造里推的。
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
                self.assertEqual(int((bracket["delta"].get("edit_digest") or {}).get(CALLS_KEY) or 0), 0,
                                 "an edit in %s digested the edit data %r time(s); an ordinary edit"
                                 " command computes none (the digest is computed on request only, and the"
                                 " criterion that names it pays for it): %s"
                                 % (scale["label"],
                                    (bracket["delta"].get("edit_digest") or {}).get(CALLS_KEY),
                                    json.dumps(bracket["delta"])))
        self.assertEqual(len(self.scales), len(SCALES), "not every scale was measured")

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

    # ---- 反证臂（常驻：不改产品也能红的那一条；计时那两条的反证臂跟着它们搬去了 bench）----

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
