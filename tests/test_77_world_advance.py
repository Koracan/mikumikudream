#!/usr/bin/env python3
"""世界怎么被**推进**、又怎么被**重建**（T77 拆出的一族）。

本族三条，每条都有正控与一条真的会红的反证：
  * 帧内推进量由世界证明 —— 请求了几步不算（frames*N 是驱动器自己的账），世界积分了几步才算；
  * 只读的状态查询（「关于」/帮助）不许推进世界，也不许把这一帧已经算出来的物理结论擦掉；
  * 世界由它的**输入**重建（世界输入水印），不由帧号重建（同一帧上换一处输入必须重建）。
"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import fixture_bytes  # noqa: E402  资产读写的唯一实现：判据只读夹具，改动只在副本上
from test_13_gui_shell import (gui_environment, launch_key, produces_product,  # noqa: E402
                                text_of, SAME_COMMAND)

import tmp_root

from physics_invariants_support import (MODEL,
                                        MOTION,
                                        PROBE_FRAMES,
                                        PROBE_SUBSTEPS,
                                        TMP,
                                        cli_exe,
                                        run_gui,
                                        timeline_dump)

# ------------------------------------------------------------------ 判据：帧内推进量由世界证明







def probe_run(name, *argv):
    """跑一次 physics_probe（合成场景 chain-clean）并把 --output 的 JSON 读回来。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    proc = subprocess.run([cli_exe(), "physics_probe", "--synthetic", "chain-clean",
                           "--frames", str(PROBE_FRAMES), "--output", path, *argv],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


class TheWorldProvesHowFarTheFrameAdvancedTest(unittest.TestCase):
    """帧内推进量由世界证明：请求了几步不算数，世界积分了几步才算。

    「请求的步数」始终是 frames*N（驱动器自己的账），「世界走的步数」是 stepSimulation 的返回值
    之和（maxSubSteps=1 夹取）；报告里的 run.stepper_steps 记的是后者（含预滚那一栏）。两条账只在
    「世界真的没走」时允许分岔 —— 这正是注入 dt=0 那一次要看见的东西。
    """

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for mode in ("none", "zero-step-seconds", "plus-one-ulp"):
            proc, data = probe_run("steps-" + mode, "--inject_substep", mode)
            if proc.returncode != 0 or data is None:
                raise AssertionError("physics_probe --inject_substep %s failed:\n%s\n%s"
                                     % (mode, text_of(proc), proc.stderr))
            cls.runs[mode] = data

    def _counters(self, mode):
        run = self.runs[mode]["run"]
        return run["steps"], run["stepper_steps"]

    def test_a_normal_run_asks_for_and_walks_the_same_number_of_steps(self):
        requested, walked = self._counters("none")
        self.assertEqual(requested, PROBE_FRAMES * PROBE_SUBSTEPS,
                         "the driver's own accounting is frames*N: %r" % (requested,))
        self.assertGreater(walked, requested, "stepper_steps holds the preroll column: %r" % (walked,))
        # 正控的另一半：dt = 固定步 + 1ulp 不许把这一步吃掉（边界上世界仍然恰好走一步）。
        self.assertEqual(self._counters("plus-one-ulp")[1], walked,
                         "one digit past the fixed step makes the world take one step fewer: the accounting is sensitive to the fixed-step boundary")

    def test_a_zero_step_frame_cannot_claim_a_step_the_world_did_not_take(self):
        requested, walked = self._counters("none")
        zero_requested, zero_walked = self._counters("zero-step-seconds")
        self.assertEqual(zero_requested, requested,
                         "the injection only changes whether the world moved, not how many steps the driver asked for: %r vs %r"
                         % (zero_requested, requested))
        self.assertEqual(zero_walked, walked - 1,
                         "the dt=0 substep moved the world not at all, yet the report counts it as having moved"
                         "(the ledger has to be what the world says, not what ++ produced): %r vs %r"
                         % (zero_walked, walked))


# ------------------------------------------------------------------ 判据：只读查询不许推进世界

#: 窗口探针的 [PHYSICS] 行（与 test_65 / test_66 读的是同一条：同一批字段、同一个形状）。
PHYSICS_LINE = re.compile(
    r"^\[PHYSICS\] window op (?P<index>\d+) has_session=(?P<has_session>[01]) profile=(?P<profile>\S+) "
    r"origin=(?P<origin>\S+) substeps=(?P<substeps>\d+) step_seconds=(?P<step_seconds>\S+) "
    r"stepper=(?P<stepper>[01]) advanced=(?P<advanced>[01]) frame=(?P<frame>-?\d+) bones=(?P<bones>\d+) "
    r"world_sha256=(?P<world_sha256>\S+) bone_sha256=(?P<bone_sha256>\S+) "
    r"pose_sha256=(?P<pose_sha256>\S+) vertex_sha256=(?P<vertex_sha256>\S+)$")

#: 「关于」框里那一格结论的原话（人看得见的那一侧）。
ADVANCED_TEXT = "really advanced substep="

STATE_FRAME = 20
STATE_DIGESTS = ("world_sha256", "bone_sha256", "pose_sha256", "vertex_sha256")


def physics_lines(proc):
    out = []
    for line in proc.stdout.splitlines():
        match = PHYSICS_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out.append(fields)
    return out


class TheStateQueryIsReadOnlyTest(unittest.TestCase):
    """打开「关于」/ 帮助 / 探针打印是**读**物理状态 —— 读不许推进世界，也不许改会话的结论。

    正控（状态查询前后帧号与那几批摘要不变）：状态查询走 `TimelineSession::frame_state()`
    （只读：不求解、不重建、不移帧号），不走 `go_to()` 那条**请求**路。同一条命令里
    「擦洗到第 N 帧 → 关于 → 关于 → 再擦洗到第 N 帧」四次读到的必须是同一帧、同一批字节。

    这一半在结构上成立，所以它还需要一条**会红**的半条：`advanced`。
    `advanced` 是「会话停的这一帧真的推进过 substep 没有」—— 它是**会话已经算出来的结论**
    （CLI 那一侧同一件事的读数是 `mmdm timeline_dump` 的 physics_advanced: true），
    不是状态查询的返回值。旧写法（查询里再走一次 go_to）会在缓存命中那条路上把这一格留在默认的
    false 上：物理明明推进过，「关于」框却写「第 20 帧真的推进了 substep=0」。
    把 go_to 放回 `AppSession::physics()`，下面第二条判据立刻红。

    负控：同一条查询在 profile=none 的会话上必须报 stepper=0 / advanced=0 —— 否则
    「advanced=1」只说明这一格被写死成了 1。
    """

    @classmethod
    def setUpClass(cls):
        cls.proc = run_gui("window_probe", "--profile", "stable",
                           "--op", "open-model:" + MODEL,
                           "--op", "open-motion:" + MOTION,
                           "--op", "frame:%d" % STATE_FRAME,
                           "--op", "trigger:mmdm_action_help_about",
                           "--op", "trigger:mmdm_action_help_about",
                           "--op", "frame:%d" % STATE_FRAME)
        cls.off_proc = run_gui("window_probe", "--profile", "none",
                               "--op", "open-model:" + MODEL,
                               "--op", "open-motion:" + MOTION,
                               "--op", "frame:%d" % STATE_FRAME,
                               "--op", "trigger:mmdm_action_help_about")

    def test_the_state_query_does_not_move_the_world_or_the_frame(self):
        blob = text_of(self.proc)
        self.assertEqual(self.proc.returncode, 0, blob)
        lines = physics_lines(self.proc)
        self.assertEqual(len(lines), 6, "six ops have to produce six [PHYSICS] lines:\n%s" % blob)
        read = lines[2:]   # 擦洗到第 20 帧 + 两条「关于」+ 再擦洗到第 20 帧
        self.assertEqual([int(line["frame"]) for line in read], [STATE_FRAME] * len(read),
                         "the state query moved the frame number away: %r" % ([line["raw"] for line in read],))
        for field in STATE_DIGESTS:
            values = sorted({line[field] for line in read})
            self.assertEqual(len(values), 1,
                             "%s changed across the state query (the query moved the world): %r"
                             % (field, [line["raw"] for line in read]))
            self.assertNotEqual(values[0], "-", read[0]["raw"])

    def test_the_query_does_not_overwrite_the_frames_physics_conclusion(self):
        blob = text_of(self.proc)
        lines = physics_lines(self.proc)
        self.assertEqual(len(lines), 6, blob)
        for line in lines[2:]:
            self.assertEqual(line["stepper"], "1", line["raw"])
            self.assertEqual(line["advanced"], "1",
                             "the state query washed away the conclusion that this frame really advanced a substep"
                             "（探针 [PHYSICS] 行）：%s\n%s" % (line["raw"], blob))
        # 「关于」框里那一格是人看得见的那一侧（状态文本进「关于」/ 状态栏 / 属性面板），必须说同一件事：
        # 这一跑里**没有一行**能说成 substep=0。
        about_lines = [line for line in self.proc.stdout.splitlines() if ADVANCED_TEXT in line]
        self.assertGreaterEqual(len(about_lines), 2,
                                "the two help_about entries each have to carry an About text that states a conclusion:\n%s" % blob)
        for line in about_lines:
            self.assertIn(ADVANCED_TEXT + "1", line,
                          "the conclusion the About box states is not the same thing as that probe field: %s" % line)

    def test_a_session_without_a_stepper_says_zero(self):
        blob = text_of(self.off_proc)
        self.assertEqual(self.off_proc.returncode, 0, blob)
        lines = physics_lines(self.off_proc)
        self.assertEqual(len(lines), 4, blob)
        for line in lines:
            self.assertEqual(line["stepper"], "0", line["raw"])
            self.assertEqual(line["advanced"], "0", line["raw"])


# ------------------------------------------------------------------ 判据：世界由**输入**重建，不由帧号重建

#: 缝的四个取值（票面点名）：none 是正控，其余三个各换**一处**输入。
INPUT_CHANGE_MODES = ("none", "gravity", "substeps", "profile-identity")
#: 注入落在第几个可见帧上：第 3 个（下标 2）。那时世界已经真的跑过两帧 ⇒
#: 「帧号**没有**倒回去、世界却被重建」这件事一眼可辨 —— 这正是本票要钉的那一半。
INJECT_INDEX = 2
SEAM_FRAMES = 5
SEAM_SUBSTEPS = 2

#: 缝自己那一条机读行。结论读的是**字段**：world_rewound 的值来自 PhysicsRunReport.world_rewound，
#: 两个水印来自 physics_inputs.h 的 physics_world_digest（ResolvedPhysicsInputs 是它的来源）。
SEAM_LINE = re.compile(
    r"^\[INFO\] input-change seam: mode=(?P<mode>\S+) frame=(?P<frame>-?\d+) "
    r"world_digest_before=(?P<before>0x[0-9a-f]{16}) world_digest_after=(?P<after>0x[0-9a-f]{16}) "
    r"world_rewound=(?P<rewound>[01])$")


def seam_probe(name, mode=None, frame=INJECT_INDEX, extra=()):
    """跑一次 physics_probe（合成场景 chain-clean），交回 (proc, --output 的 JSON, 缝那一行们, 路径)。

    mode=None = **不给**缝（对照组：默认路径一个字节都不许被缝动到）；frame=None = 不给帧号（用缝自己的默认）。
    """
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "input-change-" + name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    argv = [cli_exe(), "physics_probe", "--synthetic", "chain-clean", "--frames", str(SEAM_FRAMES),
            "--substeps", str(SEAM_SUBSTEPS)]
    if mode is not None:
        argv += ["--inject_input_change", mode]
        if frame is not None:
            argv += ["--inject_input_frame", str(frame)]
    argv += ["--output", path]
    argv += list(extra)
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, cwd=ROOT)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    seams = []
    for line in (proc.stdout or "").splitlines():
        match = SEAM_LINE.match(line.strip())
        if match:
            seams.append(match.groupdict())
    return proc, data, seams, path


def frame_rows(data):
    """每一帧的刚体位姿（JSON 里那条 14 个数的数组，逐位比）。"""
    return [list(frame["bodies"]) for frame in data["frames"]]


class TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest(unittest.TestCase):
    """判据 ：重建世界看的是**世界输入水印**，不是帧号。

    缝的形状（`--inject_input_change`，见 src/physics/physics_probe_internal.h 的 InputChangeInjector）：
    在第 INJECT_INDEX 帧先走一次正常的 begin_frame()，然后在**不改帧号**的前提下换一处输入，再对
    **同一个帧号**调一次 begin_frame()。结论读步进器报告里的 `PhysicsRunReport.world_rewound` 标志与两个
    世界水印（`physics_world_digest`，来源是 `ResolvedPhysicsInputs`）—— 都读字段，不读散文。

    四条臂：
      * `none`：同帧号 + 同水印 + 世界一步都没走 ⇒ **不许**重建（「只看帧号」的旧判据
        `frame <= last_frame` 会把它当成回溯，红臂就落在这一条上）；
      * `gravity`：换重力 ⇒ **必须**重建，而且注入那一帧之后的轨迹要与 none 那一跑不同
        （否则缝没接到世界上，判据是空转），注入之前的帧必须**逐位相同**（注入只从那帧起生效）；
      * `substeps` / `profile-identity`：各换一处输入 ⇒ 都必须重建（水印前后不同）；
      * 记账：重建会重置步进器自己的步数账（预滚重跑），所以 stepper_steps 必须恰好等于
        preroll + (frames - 注入下标) x N —— 这是「重建恰好发生在那一帧」的第二条独立见证。

    红臂（真的会红）：把 begin_frame 的重建判据改回「只看帧号」（`frame <= impl_->last_frame`）⇒
    none 那一跑也报 world_rewound，第一条判据当场红（一次实验的原始输出在回报里；可重放的形状那一半
    而**形状那一半**搬到 tests/test_111_one_world_machinery_two_policies.py（三条判定现在住在导出策略里）。
    """

    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        for mode in INPUT_CHANGE_MODES:
            proc, data, seams, path = seam_probe(mode, mode)
            if proc.returncode != 0 or data is None or len(seams) != 1:
                raise AssertionError("physics_probe --inject_input_change %s failed (rc=%s, %d seam lines):\n%s\n%s"
                                     % (mode, proc.returncode, len(seams), text_of(proc), proc.stderr))
            cls.runs[mode] = (proc, data, seams[0], path)
        cls.control_proc, cls.control, cls.control_seams, cls.control_path = seam_probe("control")
        if cls.control_proc.returncode != 0 or cls.control is None:
            raise AssertionError("the control group (no seam) failed:\n%s\n%s" % (text_of(cls.control_proc),
                                                                      cls.control_proc.stderr))
        print("[T77] input seam: %s; control group stepper_steps=%s preroll=%s"
              % (sorted((mode, cls.runs[mode][2]["rewound"]) for mode in INPUT_CHANGE_MODES),
                 cls.control["run"]["stepper_steps"], cls.control["run"]["preroll_steps"]))

    def _seam(self, mode):
        return self.runs[mode][2]

    def _stepper_steps(self, data, rebuilt_at_index):
        """步进器自己的步数账：预滚 + 可见帧的 N 个子步。在 rebuilt_at_index 重建过一次时，
        那一帧之前的账被重置（预滚重跑），所以只剩从那一帧起的那几帧。"""
        run = data["run"]
        visible = SEAM_FRAMES if rebuilt_at_index is None else SEAM_FRAMES - rebuilt_at_index
        return run["preroll_steps"] + visible * SEAM_SUBSTEPS

    def test_the_seam_really_fires_on_the_frame_it_names(self):
        """正控（非空转）：四个 mode 都真的落在 INJECT_INDEX 那一帧上，水印也真的是个数。"""
        for mode in INPUT_CHANGE_MODES:
            seam = self._seam(mode)
            self.assertEqual(seam["mode"], mode, seam)
            self.assertEqual(int(seam["frame"]), INJECT_INDEX, seam)
            self.assertNotEqual(seam["before"], "0x0000000000000000",
                                "the watermark is the sentinel value 0: the seam did not read a real watermark: %r" % (seam,))
            self.assertNotEqual(seam["after"], "0x0000000000000000", seam)
        self.assertEqual(self.control_seams, [],
                         "the seam line showed up even without --inject_input_change: the default path was touched")

    def test_the_same_frame_with_the_same_inputs_is_not_rebuilt(self):
        """判据 ：同一帧号、同一输入、世界一步都没走 ⇒ 不重建（「同一帧再来一次」不是回溯）。

        三条互相独立的见证：
          * 步进器报告里的 world_rewound = 0（结论的唯一来源）；
          * 两个水印相同（这一次确实没换输入），而且步数账是「没重建过」那一份；
          * 这一跑与**完全不给缝**的对照组逐字节相同（缝本身不许动世界）。
        """
        _proc, data, seam, path = self.runs["none"]
        self.assertEqual(seam["rewound"], "0",
                         "same frame number, same input, the world did not move, yet it was treated as a rewind rebuild: %r" % (seam,))
        self.assertEqual(seam["before"], seam["after"], "mode=none changed the input: %r" % (seam,))
        self.assertEqual(data["run"]["stepper_steps"], self._stepper_steps(data, None),
                         "the stepper accounting of mode=none does not look like the never-rebuilt one: %r" % (data["run"],))
        with open(path, "rb") as handle:
            injected_bytes = handle.read()
        with open(self.control_path, "rb") as handle:
            control_bytes = handle.read()
        self.assertEqual(injected_bytes, control_bytes,
                         "the mode=none seam moved the world: this run is not the same bytes as the control group without a seam")

    def test_a_changed_world_input_rebuilds_the_world_while_the_frame_number_stands_still(self):
        """判据 ：同一帧号换一处世界输入 ⇒ **必须**重建，而且轨迹真的跟着变。

        两条来源互相追认：
          * world_rewound = 1（步进器报告的标志）且两个水印不同（这一次真的换了输入）；
          * 注入那一帧**之后**的刚体位姿与 mode=none 那一跑不同，而注入**之前**的帧逐位相同
            （注入只从那一帧起生效 —— 否则「重建发生在哪一帧」就说不清了）。
        """
        _proc, data, seam, _path = self.runs["gravity"]
        self.assertEqual(seam["rewound"], "1",
                         "the same frame number with a changed gravity did not rebuild the world (the world keeps running with the old input momentum): %r" % (seam,))
        self.assertNotEqual(seam["before"], seam["after"],
                            "the gravity changed and the watermark did not: the seam never reached the watermark (the criterion would spin on nothing): %r" % (seam,))
        self.assertEqual(data["run"]["stepper_steps"], self._stepper_steps(data, INJECT_INDEX),
                         "the number of rebuilds is not exactly one (the stepper accounting does not line up): %r" % (data["run"],))
        clean = frame_rows(self.runs["none"][1])
        injected = frame_rows(data)
        self.assertEqual(clean[:INJECT_INDEX], injected[:INJECT_INDEX],
                         "the trajectory **before** the injected frame already changed: the injection does not take effect from frame %d on" % INJECT_INDEX)
        changed = [index for index in range(INJECT_INDEX, SEAM_FRAMES) if clean[index] != injected[index]]
        self.assertNotEqual(changed, [],
                            "after changing gravity every frame trajectory is still the same as without the change: the world was not rebuilt (the seam never reached the world)")
        print("[T77] input seam gravity: injected frame %d, the trajectory of these frames changed after it: %s" % (INJECT_INDEX, changed))

    def test_every_seam_mode_that_changes_an_input_rebuilds_the_world(self):
        """判据 ：另外两处输入（N 与 profile 身份）各自也必须触发重建（水印前后不同）。"""
        for mode in ("substeps", "profile-identity"):
            _proc, data, seam, _path = self.runs[mode]
            self.assertNotEqual(seam["before"], seam["after"], "%s: the watermark did not change: %r" % (mode, seam))
            self.assertEqual(seam["rewound"], "1",
                             "%s: the input changed and the world was not rebuilt: %r" % (mode, seam))
            self.assertEqual(data["run"]["stepper_steps"], self._stepper_steps(data, INJECT_INDEX),
                             "%s：the number of rebuilds is not exactly one (the stepper accounting does not line up): %r" % (mode, data["run"]))

    def test_the_seam_says_out_loud_that_it_is_an_injection_off_the_production_path(self):
        """缝必须老实说自己是注入、不在生产路径上，而且不许动 --output 的 JSON 键集。"""
        control_keys = sorted(self.control.keys())
        for mode in INPUT_CHANGE_MODES:
            proc, data, _seam, _path = self.runs[mode]
            text = text_of(proc)
            warn = [line for line in text.splitlines() if line.startswith("[WARN] --inject_input_change " + mode)]
            self.assertEqual(len(warn), 1, "%s: the seam did not name what this injection injected:\n%s" % (mode, text))
            self.assertIn("deliberate injection", warn[0], warn[0])
            self.assertIn("NOT on any production path", warn[0], warn[0])
            self.assertEqual(sorted(data.keys()), control_keys,
                             "%s: the injection changed the key set of the --output JSON (that would move the synthetic-scenario product in the byte wall)" % mode)

    def test_a_misspelled_mode_or_an_unreachable_frame_is_refused_by_name(self):
        """判据 ：拼错的 mode、跑不到那一帧、以及「点了名却没有人用」的帧号都必须点名拒绝。"""
        bogus_proc, _d, _s, _p = seam_probe("bogus", "bogus")
        self.assertEqual(bogus_proc.returncode, 1, text_of(bogus_proc))
        self.assertIn("--inject_input_change 'bogus' is not one of: none | gravity | substeps | profile-identity",
                      text_of(bogus_proc), text_of(bogus_proc))
        far, _d2, _s2, _p2 = seam_probe("far", "gravity", frame=99)
        self.assertEqual(far.returncode, 1, text_of(far))
        self.assertIn("outside the driven range", text_of(far), text_of(far))
        alone, _d3, _s3, _p3 = seam_probe("alone", None, extra=["--inject_input_frame", "2"])
        self.assertEqual(alone.returncode, 1, text_of(alone))
        self.assertIn("--inject_input_frame needs --inject_input_change", text_of(alone), text_of(alone))
        stacked, _d4, _s4, _p4 = seam_probe("stacked", "gravity", extra=["--inject_substep", "bad-range"])
        self.assertEqual(stacked.returncode, 1, text_of(stacked))
        self.assertIn("were both given", text_of(stacked), text_of(stacked))

#: 那三条重建判定的**形状那一半**搬走了：它们从步进器里搬到了导出预览那条策略（src/session/timeline_world.cpp
#: 的 ExportWorldPolicy），所以「判据的文本里必须有世界输入水印、帧号只判严格回溯」这一条现在判的是
#: 新家住的那一份文本 —— 它由 real-time-preview 族的票 01 持有（tests/test_111_one_world_machinery_two_policies.py）。
#: 这里留下的两条判据照旧覆盖**缝的行为**（见上面 TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest）：
#: 缝换了世界输入之后由它自己请求重建，而 mode=none 那一跑仍然 Byte 级等于不给缝的对照组。

if __name__ == "__main__":
    unittest.main(verbosity=2)
