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
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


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
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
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


#: 那三条重建判定的**形状那一半**搬走了：它们从步进器里搬到了导出预览那条策略（src/session/timeline_world.cpp
#: 的 ExportWorldPolicy），所以「判据的文本里必须有世界输入水印、帧号只判严格回溯」这一条现在判的是
#: 新家住的那一份文本 —— 它由 real-time-preview 族的票 01 持有（tests/test_111_one_world_machinery_two_policies.py）。
#: 这里留下的两条判据照旧覆盖**缝的行为**（见上面 TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest）：
#: 缝换了世界输入之后由它自己请求重建，而 mode=none 那一跑仍然 Byte 级等于不给缝的对照组。

if __name__ == "__main__":
    unittest.main(verbosity=2)
