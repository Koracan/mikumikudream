#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 15（.scratch/gui-motion-editing/issues/15-timeline-and-scrubbing.md）：时间轴与擦洗。

票面五件事，本文件按**两半**验（与票 14 的视口同一个形状：数据无头可验，控件走探针 + 真窗口手工）：

  ① **数据路径**（无头）：`mmdm_gui --timeline-dump <file.json>` 把「它实际会拿去显示的那份数据」
     写成 JSON —— 每个请求的帧号 + 骨/顶点/法线/姿态指纹 + 缓存命中与否 + 物理世界停在哪一帧 +
     有没有回溯重建 + 有没有写编辑数据 + 帧号 -> 时刻的**精确有理数**。
  ② **擦洗不变性**：同一帧从「顺序播放」/「直接跳转」/「先跳到后面再回来」三条路到达 ⇒ 指纹
     **逐位相同**。本文件逐帧比（0..N 每一帧都比），不只是比目标帧 —— 因为"顺序播放到第 1 帧"
     就已经能暴露"缓存交回前一帧"这类坏法。
  ③ **帧缓存只是加速器**：关掉缓存逐位相同（逐帧比全部五个子摘要）；并且缓存**真的**省了求值次数
     （可数的证据：evaluations 变少、cache_hits > 0）。
  ④ **物理语义仍按 ADR-0009**：任意帧 == 从起始帧连续跑到该帧；起始帧内**不**推进物理（起始帧的
     输出与 --profile none 的纯 FK 输出逐位相同，第 1 帧就不同）；往回擦靠求值器的 world-rewound
     重建（dump 里 rewound=true + 重算出来的字节与第一次到达那一帧逐位相同）。
  ⑤ **擦洗不写入编辑数据**：编辑数据的只读摘要（模型源字节 + 静置骨架 + 顶点/索引 + 刚体/关节 +
     动作的全部关键帧 + 实例变换）擦洗前后逐位不变、编辑记录 0 条。

反证（每一条都有**会失败的路**，见 docs/agents/test-disciplines.md §1）：
  * `$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one`：缓存查询键错开一位 ⇒ 命中时交回**前一帧**的数据
    ⇒ ②③ 必须红（本文件断言 rc=1 且点名的就是"请求第 N 帧、命中的键记着第 N-1 帧"，并断言
    第 1 帧的指纹**等于第 0 帧**的指纹 —— 也就是那份数据真的错成了前一帧）；
  * `$MMDM_TIMELINE_TIME_BASE=float-fps`：帧号 -> 时刻改成"每帧 += 1/fps"的浮点累加 ⇒ 第 6 帧起
    与精确有理数 6/30 不等（实测 0.19999999999999998 vs 0.20000000000000001）；默认路径下
    每个请求的 seconds 都必须**逐位等于** frame/30（Python 用整数除法独立算）；
  * `$MMDM_TIMELINE_WRITE_EDIT=<帧>`：擦洗到那一帧时往动作里写一个键 ⇒ 编辑摘要必须变、
    编辑记录必须 +1、进程必须以非零码点名退出；
  * 越界帧 / 播放越过末帧 / 坏语法 / profile none 下的 --substeps ⇒ 一律点名（rc=1 或 rc=2）。
  * 与既有 CLI 出口的对账（**独立生产者**，不是自证）：`dump_bones --vertices` 的顶点流用 Python
    重算 float32 字节的 sha256，必须与 dump 的 `vertex_sha256` 逐位相同；`dump_bones` 的
    `m`（world 矩阵）重算同样必须与 `world_sha256` 逐位相同 —— 骨与顶点都来自**同一份**求值结果。

三个注入的纪律（tech lead 裁决①的三条要求，都落在这份文件里）：

  * **响亮**：注入生效时 dump 的日志里**必须**有一行点名「这是**测试注入**」的 [WARN] ——
    三条反证用例各自断言了它（把那一行 WARN 删掉 ⇒ 用例红）；
  * **归档一处**：**所有** `MMDM_*` 注入的总表在 `docs/build/qt-gui.md` §14.10（含票 14 的
    `MMDM_VIEWPORT_CORRUPT_VERTEX`），写明注入什么 / 默认值 / 只在测试里用 —— 不许散落；
  * **默认路径不受影响**：三个变量都没设时回显必须是
    `cache_corrupt=none / time_base=integer-frame-over-integer-fps / write_edit=none`，
    而且「显式设成默认值」与「不设」逐位相同
    （`test_without_injection_variables_the_output_is_the_clean_one`）。

跳过与红的分界（与票 13/14 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在（干净克隆 / 没装 Qt）⇒ **skip**，理由里给全部候选
    路径与取回命令；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * 需要 build/mmdm.exe 的那条对账：它不在 ⇒ **skip**（带候选与重建命令）。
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
# 两种入口都要能跑：直跑（python tests/test_15_timeline.py）时 tests/ 本来就在 sys.path 上，
# 但 python -m unittest tests.test_15_timeline（从树根跑）不是 —— 自己补一手（照抄 test_14 的写法）。
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 定位（exe / <Qt>/bin / skip-vs-红 的判据）**只有一份**：票 13 的实现。这里只借它定位。
from test_13_gui_shell import gui_environment, text_of  # noqa: E402

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t15-timeline")

CLI_ENV = "MMDM_CLI_EXE"
FETCH_QT = 'cmd //c "tools\\fetch_qt.bat"'
BUILD = 'set MMDM_QT_ROOT=<Qt 安装根> && cmd //c "tools\\build.bat"'

SCHEMA = "mmdm_gui.timeline.dump/1"
# 报告里**必须**有的注入回显字段（"我没被带偏"这句话要有字据）。
INJECT_ENV = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT")
TIME_BASE_INTEGER = "integer-frame-over-integer-fps"
TIME_BASE_FLOAT = "float-fps"
FPS = 30

# 探针那一行（schema 固定：谁把字段删了/改名了，这条正则先红）。
PANEL_LINE = re.compile(
    r"^\[OK\] gui timeline panel: slider=(?P<slider>\d+) value=(?P<value>-?\d+) frame=(?P<frame>-?\d+) "
    r"start=(?P<start>-?\d+) end=(?P<end>-?\d+) playing=(?P<playing>\d) interval_ms=(?P<interval_ms>\d+) "
    r"time=(?P<time>\S+) seconds=(?P<seconds>\S+) cache=(?P<cache>\S+) has_session=(?P<has_session>\d) "
    r"edit_records=(?P<edit_records>\d+) bone=(?P<bone>\S*) vertex=(?P<vertex>\S*) "
    r"fingerprint=(?P<fingerprint>\S*) error=(?P<error>.*)$")


def cli_exe_candidates():
    explicit = os.environ.get(CLI_ENV)
    candidates = []
    if explicit:
        candidates.append((explicit, "$%s（显式指定）" % CLI_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm.exe"),
                       "<树根>/build/mmdm.exe（tools\\build.bat 的产物）", False))
    return candidates


def resolve_cli_exe():
    """build/mmdm.exe（与时间轴对账的**独立**生产者）。缺 ⇒ skip（带候选 + 重建命令）；显式指空 ⇒ 红。"""
    candidates = cli_exe_candidates()
    for path, note, explicit in candidates:
        if os.path.isfile(path):
            return path
        if explicit:
            raise AssertionError(
                "$%s 显式指定了，但它不是一个文件：%s\n**显式指定却指空 = 红**（不是 skip）。\n%s"
                % (CLI_ENV, path, "\n".join("  %d) %s -> %s" % (i + 1, p, n)
                                          for i, (p, n, _e) in enumerate(candidates))))
    raise unittest.SkipTest(
        "缺 %s（时间轴的骨/顶点指纹必须与**既有** CLI 出口 dump_bones 对账，所以这条用例要它）。\n"
        "     找过的候选（按顺序）：\n%s\n"
        "     怎么补：%s  然后 %s"
        % (os.path.join(ROOT, "build", "mmdm.exe"),
           "\n".join("       %d) %s -> %s（%s）" % (i + 1, p, "存在" if os.path.isfile(p) else "不存在", n)
                     for i, (p, n, _e) in enumerate(candidates)), BUILD, FETCH_QT))


def run_gui(*argv, **kwargs):
    """跑一次 mmdm_gui：自己把 <Qt>/bin 前置到 PATH（否则被机器上另一份 Qt 遮蔽 ⇒ 假红），
    **显式清掉**三个注入环境变量，再按 platform= 设 QT_QPA_PLATFORM（默认 offscreen，不显示窗口）。"""
    timeout = kwargs.pop("timeout", 900)
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECT_ENV:
        env.pop(name, None)
    if platform:
        env["QT_QPA_PLATFORM"] = platform
    else:
        env.pop("QT_QPA_PLATFORM", None)
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def run_cli(*argv, **kwargs):
    """跑一次 mmdm.exe（**独立**的生产者：dump_bones 的骨矩阵与蒙皮顶点流）。"""
    timeout = kwargs.pop("timeout", 900)
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    return subprocess.run([resolve_cli_exe(), *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def timeline_dump(name, *argv, **kwargs):
    """跑一次 --timeline-dump。返回 (proc, JSON 或 None)。JSON 存在就读（红的时候也会有 —— 它就是字据）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    full = ["--timeline-dump", path, "--model", MODEL, "--motion", MOTION]
    full.extend(argv)
    proc = run_gui(*full, env=kwargs.pop("env", None), timeout=kwargs.pop("timeout", 900))
    if kwargs:
        raise TypeError("timeline_dump 收到多余的关键字参数：%r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def frames_of(data, frame):
    """请求序列里"最后一条到达第 frame 帧"的那份指纹（三条路径比较的就是它）。"""
    hits = [s for s in data["requests"] if s["frame"] == frame]
    return hits[-1]["frames"] if hits else None


def fingerprint_map(data):
    """帧号 -> fingerprint（同一帧多次到达时取最后一次）。"""
    return {s["frame"]: s["frames"]["fingerprint"] for s in data["requests"]}


def panel_states(text):
    states = []
    for line in text.splitlines():
        match = PANEL_LINE.match(line)
        if match:
            states.append(match.groupdict())
    return states


class TimelineDumpTest(unittest.TestCase):
    """① 数据路径 + ④ ADR-0009 的物理语义。"""

    def test_dump_schema_and_per_request_fields(self):
        proc, data = timeline_dump("schema", "--timeline-scrub", "0,1,2")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
        self.assertEqual(data["schema"], SCHEMA)
        self.assertEqual(data["fps"], FPS, "时间基必须是整数 30fps")
        self.assertEqual(data["instances"], 1)
        self.assertEqual(data["start_frame"], 0)
        self.assertEqual(data["end_frame"], 40, "末帧 = 动作的最后一帧")
        self.assertTrue(data["profile"] != "none", "默认必须真的推进物理（ADR-0009 的语义要靠它才可观测）")
        self.assertEqual(data["substeps"], 2)
        self.assertAlmostEqual(float(data["step_seconds"]), 1.0 / 60.0, places=12)
        self.assertEqual(data["time_base"], TIME_BASE_INTEGER)
        self.assertEqual(data["cache_corrupt"], "none")
        self.assertEqual(data["write_edit"], "none")
        self.assertEqual([s["frame"] for s in data["requests"]], [0, 1, 2])
        for sample in data["requests"]:
            for key in ("kind", "cache", "cache_key_frame", "world_frame_before", "world_frame_after",
                        "rewound", "physics_advanced", "wrote_edit", "frame_mismatch", "cache_mismatch",
                        "edit_sha256", "time", "frames"):
                self.assertIn(key, sample, "请求里少了 %s" % key)
            self.assertIn(sample["cache"], ("hit", "miss", "off"))
            for key in ("bone_sha256", "world_sha256", "local_sha256", "vertex_sha256",
                        "normal_sha256", "pose_sha256", "fingerprint", "bone_count", "vertex_count"):
                self.assertIn(key, sample["frames"])
            for digest in ("bone_sha256", "world_sha256", "local_sha256", "vertex_sha256",
                           "normal_sha256", "pose_sha256", "fingerprint"):
                self.assertRegex(sample["frames"][digest], r"^[0-9a-f]{64}$", digest)
            self.assertEqual(sample["frames"]["bone_count"], 4, "single-joint-pendulum 有 4 根骨")
            self.assertEqual(sample["frames"]["vertex_count"], 24)
        self.assertIn("log", data)
        self.assertTrue(any("[OK] timeline" in line and "编辑数据" in line for line in data["log"]))

    def test_default_sequence_is_one_scrub_at_start(self):
        proc, data = timeline_dump("default")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(len(data["requests"]), 1)
        self.assertEqual(data["requests"][0]["frame"], 0)
        self.assertEqual(data["requests"][0]["kind"], "scrub")

    def test_play_reaches_every_frame_one_at_a_time(self):
        proc, data = timeline_dump("play", "--timeline-play", "0-8")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual([s["frame"] for s in data["requests"]], list(range(9)))
        self.assertTrue(all(s["kind"] == "play" for s in data["requests"]))
        # 播放是**逐帧**推进：每一次的 world_frame_after 都比上一次大 1（不许跳帧）。
        worlds = [s["world_frame_after"] for s in data["requests"]]
        self.assertEqual(worlds, list(range(9)), "播放不是逐帧推进：%r" % (worlds,))
        self.assertEqual(data["cache_hits"], 0)
        self.assertEqual(data["rewinds"], 0)

    def test_start_frame_does_not_advance_physics(self):
        """ADR-0009：起始帧的输出 == 作者写下的姿态（与 --profile none 逐位相同），第 1 帧就不同。"""
        proc_stable, stable = timeline_dump("adr09-stable", "--timeline-scrub", "0,1")
        proc_none, none = timeline_dump("adr09-none", "--timeline-scrub", "0,1", "--profile", "none")
        self.assertEqual(proc_stable.returncode, 0, text_of(proc_stable))
        self.assertEqual(proc_none.returncode, 0, text_of(proc_none))
        self.assertEqual(stable["requests"][0]["frames"], none["requests"][0]["frames"],
                         "起始帧上物理**不许**推进：它的输出必须逐位等于纯 FK/IK 那份")
        self.assertFalse(stable["requests"][0]["physics_advanced"])
        self.assertTrue(stable["requests"][1]["physics_advanced"], "第 1 帧起物理必须真的推进")
        self.assertNotEqual(stable["requests"][1]["frames"]["fingerprint"],
                            none["requests"][1]["frames"]["fingerprint"],
                            "带物理的第 1 帧与纯 FK 的第 1 帧必须不同（否则物理根本没跑）")

    def test_start_frame_is_respected_not_implicitly_zero(self):
        """起始帧是**显式**的：--start 3 的第 3 帧 != --start 0 连续跑到第 3 帧。"""
        proc_a, from_zero = timeline_dump("start0", "--start", "0", "--timeline-scrub", "3")
        proc_b, from_three = timeline_dump("start3", "--start", "3", "--timeline-scrub", "3")
        self.assertEqual(proc_a.returncode, 0, text_of(proc_a))
        self.assertEqual(proc_b.returncode, 0, text_of(proc_b))
        self.assertFalse(from_three["requests"][0]["physics_advanced"],
                         "--start 3 的第 3 帧就是起始帧：物理一步都不许走")
        self.assertNotEqual(from_zero["requests"][0]["frames"]["fingerprint"],
                            from_three["requests"][0]["frames"]["fingerprint"],
                            "起始帧没有被真的钉住（两个 --start 给出同一份数据 ⇒ 它在用隐式的 0）")

    def test_vertex_and_world_digests_match_dump_bones(self):
        """与**既有 CLI 出口**逐位对账（独立生产者）：蒙皮顶点 + 骨 world 矩阵。"""
        resolve_cli_exe()   # 缺它 ⇒ skip（理由见 resolve_cli_exe 的全部候选路径）
        proc, data = timeline_dump("crosscheck", "--timeline-scrub", "0,1,2,3")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        bones_path = os.path.join(TMP, "crosscheck-bones.jsonl")
        verts_path = os.path.join(TMP, "crosscheck-verts.jsonl")
        proc_cli = run_cli("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", "3",
                           "--profile", "stable", "--substeps", "2", "--output", bones_path,
                           "--vertices", verts_path)
        self.assertEqual(proc_cli.returncode, 0, text_of(proc_cli))
        worlds = {}
        with open(bones_path, encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                worlds.setdefault(record["frame"], []).append(record["m"])
        verts = {}
        with open(verts_path, encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                verts[record["frame"]] = record["v"]
        for sample in data["requests"]:
            frame = sample["frame"]
            # dump_bones 打的是 %.9g 文本 —— 它是 float32 的精确往返，所以能逐位重算。
            world_bytes = b"".join(struct.pack("<16f", *[float(x) for x in m]) for m in worlds[frame])
            vertex_bytes = b"".join(struct.pack("<3f", *[float(x) for x in point]) for point in verts[frame])
            self.assertEqual(hashlib.sha256(world_bytes).hexdigest(), sample["frames"]["world_sha256"],
                             "第 %d 帧的骨 world 矩阵与 dump_bones 不是同一份数据" % frame)
            self.assertEqual(hashlib.sha256(vertex_bytes).hexdigest(), sample["frames"]["vertex_sha256"],
                             "第 %d 帧的蒙皮顶点与 dump_bones --vertices 不是同一份数据" % frame)


class ScrubInvarianceTest(unittest.TestCase):
    """② 三条路径逐位相同 + ③ 帧缓存只是加速器。"""

    def test_same_frame_from_three_paths_is_bit_identical(self):
        target = 8
        proc_play, play = timeline_dump("inv-play", "--timeline-play", "0-%d" % target)
        proc_jump, jump = timeline_dump("inv-jump", "--timeline-scrub", str(target))
        proc_back, back = timeline_dump("inv-back", "--timeline-scrub", "12,%d" % target)
        for proc in (proc_play, proc_jump, proc_back):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        play_fp = frames_of(play, target)
        jump_fp = frames_of(jump, target)
        back_fp = frames_of(back, target)
        # 三条路径各自的指纹都印出来（红的时候一眼看得出是哪一条）。
        detail = ("顺序播放 fingerprint=%s\n直接跳转 fingerprint=%s\n先跳后回 fingerprint=%s"
                  % (play_fp["fingerprint"], jump_fp["fingerprint"], back_fp["fingerprint"]))
        self.assertEqual(play_fp, jump_fp, "顺序播放与直接跳转不是逐位相同：\n" + detail)
        self.assertEqual(play_fp, back_fp, "先跳到后面再回来与直接跳转不是逐位相同：\n" + detail)
        # 往回擦那一次必须真的走了回溯重建（不是"世界留在后头继续跑"）。
        back_request = [s for s in back["requests"] if s["frame"] == target][-1]
        self.assertTrue(back_request["rewound"], "往回擦没有让物理世界回溯重建（world-rewound）")
        self.assertEqual(back_request["world_frame_before"], 12)
        self.assertEqual(back_request["world_frame_after"], target)
        self.assertGreaterEqual(back["rewinds"], 1)

    def test_every_frame_of_play_equals_a_direct_jump(self):
        target = 8
        proc, play = timeline_dump("frame-by-frame-play", "--timeline-play", "0-%d" % target)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        for frame in range(target + 1):
            proc_one, direct = timeline_dump("frame-by-frame-%d" % frame, "--timeline-scrub", str(frame))
            self.assertEqual(proc_one.returncode, 0, text_of(proc_one))
            self.assertEqual(frames_of(play, frame), frames_of(direct, frame),
                             "第 %d 帧：顺序播放与直接跳转不同" % frame)

    def test_frame_cache_off_is_bit_identical_and_still_accelerates(self):
        frames = ",".join(str(i) for i in range(9))
        proc_on, cached = timeline_dump("cache-on", "--timeline-scrub", frames)
        proc_off, uncached = timeline_dump("cache-off", "--timeline-scrub", frames, "--no-frame-cache")
        self.assertEqual(proc_on.returncode, 0, text_of(proc_on))
        self.assertEqual(proc_off.returncode, 0, text_of(proc_off))
        self.assertTrue(cached["frame_cache"])
        self.assertFalse(uncached["frame_cache"])
        self.assertTrue(all(s["cache"] == "off" for s in uncached["requests"]),
                        "关了缓存之后还报 cache=hit/miss：%r" % ([s["cache"] for s in uncached["requests"]],))
        self.assertEqual(cached["cache_hits"], 0)
        for on, off in zip(cached["requests"], uncached["requests"]):
            self.assertEqual(on["frame"], off["frame"])
            self.assertEqual(on["frames"], off["frames"],
                             "第 %d 帧：开缓存与关缓存的显示数据不是逐位相同" % on["frame"])
            self.assertEqual(on["edit_sha256"], off["edit_sha256"])

    def test_cache_hit_returns_exactly_the_fresh_run_bytes(self):
        """往回擦回来看一眼（缓存命中）与"从起始帧连续跑到那一帧"逐位相同 —— 而且确实省了求值。"""
        proc_back, revisit = timeline_dump("revisit-back", "--timeline-scrub", "5,3,5")
        proc_off, revisit_off = timeline_dump("revisit-off", "--timeline-scrub", "5,3,5", "--no-frame-cache")
        proc_direct, direct = timeline_dump("revisit-direct", "--timeline-scrub", "5")
        for proc in (proc_back, proc_off, proc_direct):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertGreaterEqual(revisit["cache_hits"], 1, "5,3,5 的最后一次必须命中缓存")
        self.assertEqual(revisit["requests"][-1]["cache"], "hit")
        self.assertEqual(frames_of(revisit, 5), frames_of(direct, 5),
                         "缓存命中的那一帧与直接跳转不是逐位相同（缓存不再是加速器了）")
        self.assertEqual(frames_of(revisit, 5), frames_of(revisit_off, 5))
        # "只是加速器"的可数证据：同一串请求，开缓存真的少算了帧。
        self.assertLess(revisit["evaluations"], revisit_off["evaluations"],
                        "开缓存没有省下任何求值（%s vs %s）：它就不是加速器"
                        % (revisit["evaluations"], revisit_off["evaluations"]))
        self.assertEqual(fingerprint_map(revisit), fingerprint_map(revisit_off))

    def test_backwards_scrub_recomputes_the_same_bytes(self):
        """关缓存时同一帧会被真的重算一遍（回溯重建）—— 逐位相同才算数。"""
        proc, data = timeline_dump("rewind-recompute", "--timeline-scrub", "5,3,5", "--no-frame-cache")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["cache_hits"], 0)
        self.assertGreaterEqual(data["rewinds"], 1)
        # 第 5 帧被算了两次（第一次 + 回溯之后），两次必须一样：guard 没红 = 一样。
        self.assertFalse(any(s["frame_mismatch"] for s in data["requests"]),
                         "回溯之后同一帧的字节变了（同一条不变量，进程内也在守）：%s" % text_of(proc))
        # 关缓存时第 5 帧被算了两次：第二次是回溯重建之后算的，两次必须逐位相同 —— 上面那条 frame_mismatch
        # 就是进程内对它的追认（它没红 = 两次一样）。这里再从外面比一次：与直接跳转一致。
        proc_direct, direct = timeline_dump("rewind-recompute-direct", "--timeline-scrub", "5")
        self.assertEqual(proc_direct.returncode, 0, text_of(proc_direct))
        self.assertEqual(frames_of(data, 5), frames_of(direct, 5))


class TimeBaseTest(unittest.TestCase):
    """① 帧号 -> 时刻：整数帧 / 整数 fps 的有理数，绝不浮点累加。"""

    def test_seconds_is_the_exact_rational_frame_over_fps(self):
        frames = ",".join(str(i) for i in range(9))
        proc, data = timeline_dump("timebase-exact", "--timeline-scrub", frames)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        for sample in data["requests"]:
            time = sample["time"]
            frame = sample["frame"]
            self.assertEqual(time["denominator"], FPS)
            self.assertEqual(time["numerator"], frame)
            self.assertEqual(time["fps"], FPS)
            # 期望值来自**整数除法**（Python 自己算），不是从实现里抄的。
            self.assertEqual(float(time["seconds"]), frame / FPS,
                             "第 %d 帧的时刻不是精确的 frame/30：%s" % (frame, time["seconds"]))

    def test_large_frame_number_does_not_drift(self):
        proc, data = timeline_dump("timebase-large", "--start", "100000", "--timeline-scrub", "100000")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        sample = data["requests"][0]
        self.assertEqual(sample["time"]["numerator"], 100000)
        self.assertEqual(sample["time"]["denominator"], FPS)
        self.assertEqual(float(sample["time"]["seconds"]), 100000 / FPS)

    def test_float_fps_injection_drifts_and_the_check_catches_it(self):
        """反证：把映射改成浮点累加 ⇒ 第 6 帧起就与精确值不等（那条断言必须能红）。"""
        proc, data = timeline_dump("timebase-float", "--timeline-scrub", "0,1,2,3,4,5,6",
                                   env={"MMDM_TIMELINE_TIME_BASE": TIME_BASE_FLOAT})
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(any("$MMDM_TIMELINE_TIME_BASE=float-fps" in line and "测试注入" in line
                            for line in data["log"]),
                        "注入生效时没有一行点名「这是测试注入」的 [WARN]（裁决①：必须响亮）：%r"
                        % (data["log"],))
        # 注入的语义：跑到第 k 帧 = 累加 k 次 1/fps（第 0 帧是 0 次 ⇒ 0.0）。
        accumulated = 0.0
        expected_accumulated = [0.0]
        for _ in range(7):
            accumulated += 1.0 / FPS
            expected_accumulated.append(accumulated)
        drifted = [k for k in range(8) if expected_accumulated[k] != k / FPS]
        self.assertTrue(drifted, "这台机器上浮点累加居然没漂移 —— 那这条反证要用别的输入")
        for sample in data["requests"]:
            frame = sample["frame"]
            got = float(sample["time"]["seconds"])
            self.assertEqual(got, expected_accumulated[frame],
                             "第 %d 帧的注入值（%r）不是 Python 独立算出的浮点累加值 %r"
                             % (frame, got, expected_accumulated[frame]))
        worst = drifted[0]
        self.assertNotEqual(float(data["requests"][worst]["time"]["seconds"]), worst / FPS,
                            "注入之后第 %d 帧仍然等于精确值 —— 那条断言根本抓不到漂移" % worst)


class EditDataTest(unittest.TestCase):
    """⑤ 擦洗不写入编辑数据、不进撤销栈。"""

    def test_scrub_writes_no_edit_data(self):
        proc, data = timeline_dump("edit-clean", "--timeline-scrub", "0,1,2,3,2,1,0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(data["edit_unchanged"])
        self.assertEqual(data["edit_before_sha256"], data["edit_after_sha256"])
        self.assertEqual(data["edit_records_before"], 0)
        self.assertEqual(data["edit_records_after"], 0)
        self.assertFalse(any(s["wrote_edit"] for s in data["requests"]))
        # 逐请求都要是同一个摘要：擦到任何一帧都不许动编辑数据。
        for sample in data["requests"]:
            self.assertEqual(sample["edit_sha256"], data["edit_before_sha256"],
                             "第 %d 帧之后编辑数据的摘要变了" % sample["frame"])

    def test_replay_and_rewind_do_not_touch_edit_data(self):
        proc, data = timeline_dump("edit-rewind", "--timeline-play", "0-12")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(data["edit_unchanged"])
        self.assertEqual(data["edit_records_after"], 0)

    def test_write_edit_injection_is_caught(self):
        """反证：擦洗往动作里写一个键 ⇒ 编辑摘要必须变、记录 +1、进程必须点名退出。"""
        proc, data = timeline_dump("edit-inject", "--timeline-scrub", "0,1,2",
                                   env={"MMDM_TIMELINE_WRITE_EDIT": "2"})
        self.assertEqual(proc.returncode, 1, "擦洗写了编辑数据却没有红：%s" % text_of(proc))
        self.assertIsNotNone(data, "红的时候 JSON 必须留着（它就是「红在哪」的字据）")
        self.assertTrue(any("$MMDM_TIMELINE_WRITE_EDIT=2" in line and "测试注入" in line
                            for line in data["log"]),
                        "注入生效时没有一行点名「这是测试注入」的 [WARN]（裁决①：必须响亮）：%r"
                        % (data["log"],))
        self.assertFalse(data["edit_unchanged"])
        self.assertNotEqual(data["edit_before_sha256"], data["edit_after_sha256"])
        self.assertEqual(data["edit_records_after"], 1)
        wrote = [s for s in data["requests"] if s["wrote_edit"]]
        self.assertEqual([s["frame"] for s in wrote], [2])
        self.assertIn("编辑数据", text_of(proc))


class CacheCorruptionProofTest(unittest.TestCase):
    """反证③：让缓存返回前一帧 ⇒ ② 与 ③ 必须红（并且红的时候点名是哪一帧的键错位了）。"""

    def test_corrupted_cache_returns_the_previous_frame_and_is_caught(self):
        proc, data = timeline_dump("cache-corrupt", "--timeline-play", "0-8",
                                   env={"MMDM_TIMELINE_CACHE_CORRUPT": "off-by-one"})
        self.assertEqual(proc.returncode, 1, "缓存交回前一帧却没有红：%s" % text_of(proc))
        self.assertIsNotNone(data)
        text = text_of(proc)
        self.assertIn("帧缓存交回的是**别的帧**的数据", text)
        self.assertTrue(any("$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one" in line and "测试注入" in line
                            for line in data["log"]),
                        "注入生效时没有一行点名「这是测试注入」的 [WARN]（裁决①：必须响亮）：%r"
                        % (data["log"],))
        self.assertTrue(any(s["cache_mismatch"] for s in data["requests"]))
        # 那"前一帧"这件事要看得见：第 1 帧的指纹 == 第 0 帧的指纹。
        corrupted = fingerprint_map(data)
        self.assertEqual(corrupted[1], corrupted[0],
                         "注入 off-by-one 之后第 1 帧没有变成第 0 帧的数据 —— 这条反证没测到东西")
        # 与"直接跳转"比：必须不同（= ② 会红）。
        proc_direct, direct = timeline_dump("cache-corrupt-direct", "--timeline-scrub", "1")
        self.assertEqual(proc_direct.returncode, 0, text_of(proc_direct))
        self.assertNotEqual(corrupted[1], frames_of(direct, 1)["fingerprint"])

    def test_without_injection_variables_the_output_is_the_clean_one(self):
        """正控：**三个注入变量都没设** ⇒ 输出就是干净那份（回显全 none、没有一行「测试注入」WARN），
        而且「显式把 time_base 设成它的默认值」与「根本不设」逐位相同 —— 这就是裁决①第 3 条
        「默认路径不受影响」的字据（用例名就说清它判的是什么）。"""
        proc, data = timeline_dump("cache-clean", "--timeline-play", "0-8")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertFalse(any(s["cache_mismatch"] for s in data["requests"]))
        self.assertEqual(data["cache_corrupt"], "none")
        self.assertEqual(data["time_base"], TIME_BASE_INTEGER)
        self.assertEqual(data["write_edit"], "none")
        self.assertEqual(data["edit_records_after"], 0)
        self.assertFalse(any("测试注入" in line for line in data["log"]),
                         "没设任何注入变量，却出现了「这是测试注入」的 WARN：%r" % (data["log"],))
        self.assertNotIn("测试注入", text_of(proc))
        # 显式给「默认值」== 不给（帧数据与时刻逐位相同）。
        proc_explicit, explicit = timeline_dump(
            "cache-clean-explicit-default", "--timeline-play", "0-8",
            env={"MMDM_TIMELINE_TIME_BASE": TIME_BASE_INTEGER})
        self.assertEqual(proc_explicit.returncode, 0, text_of(proc_explicit))
        self.assertEqual(explicit["time_base"], TIME_BASE_INTEGER)
        self.assertEqual([s["frames"] for s in explicit["requests"]],
                         [s["frames"] for s in data["requests"]])
        self.assertEqual([s["time"] for s in explicit["requests"]],
                         [s["time"] for s in data["requests"]])
        self.assertFalse(any("测试注入" in line for line in explicit["log"]))


class CliDisciplineTest(unittest.TestCase):
    """参数纪律：越界/坏语法/模式互斥一律点名，绝不静默夹取。"""

    def test_scrub_out_of_range_is_refused(self):
        proc, _ = timeline_dump("range", "--timeline-scrub", "41")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("不在 [start, end]", text_of(proc))
        self.assertIn("41", text_of(proc))

    def test_end_frame_narrows_the_timeline(self):
        proc_ok, data = timeline_dump("end-ok", "--end", "5", "--timeline-scrub", "5")
        self.assertEqual(proc_ok.returncode, 0, text_of(proc_ok))
        self.assertEqual(data["end_frame"], 5)
        proc_bad, _ = timeline_dump("end-bad", "--end", "5", "--timeline-scrub", "6")
        self.assertEqual(proc_bad.returncode, 1)
        self.assertIn("不在 [start, end]", text_of(proc_bad))

    def test_play_past_the_last_frame_is_refused(self):
        proc, _ = timeline_dump("play-past", "--timeline-play", "39-41")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("播放越过了最后一帧", text_of(proc))

    def test_bad_scrub_syntax_is_rc2(self):
        for value in ("-1", "1,,2", "abc", ""):
            proc = run_gui("--timeline-dump", os.path.join(TMP, "syntax.json"),
                           "--model", MODEL, "--timeline-scrub", value)
            self.assertEqual(proc.returncode, 2, "--timeline-scrub %r 应当是 rc=2：%s" % (value, text_of(proc)))

    def test_dump_without_model_is_refused(self):
        proc = run_gui("--timeline-dump", os.path.join(TMP, "nomodel.json"), "--motion", MOTION)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("需要 --model", text_of(proc))

    def test_substeps_without_a_real_profile_is_refused(self):
        proc = run_gui("--timeline-dump", os.path.join(TMP, "sub.json"), "--model", MODEL, "--motion", MOTION,
                       "--profile", "none", "--substeps", "4")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--substeps", text_of(proc))

    def test_modes_are_mutually_exclusive(self):
        proc = run_gui("--timeline-dump", os.path.join(TMP, "mix.json"), "--model", MODEL,
                       "--timeline-probe")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("一次只能用一个", text_of(proc))
        # 视口那三个开关出现时**视口解析器先接管**（票 14 的既有形状：它扫全部 argv），于是它把
        # --timeline-dump 当成未知参数点名（rc=2）—— 仍然是"点名 + 非零"，没有静默忽略。
        proc = run_gui("--timeline-dump", os.path.join(TMP, "mix2.json"), "--model", MODEL,
                       "--viewport-dump", os.path.join(TMP, "vp.json"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("未知参数：--timeline-dump", text_of(proc))
        # 反过来，时间轴接管时它自己的互斥表也必须点名（--viewport-size 不是视口模式开关 ⇒ 视口不接管）。
        proc = run_gui("--timeline-dump", os.path.join(TMP, "mix3.json"), "--model", MODEL,
                       "--viewport-size", "800x600")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("不能与时间轴模式同时用", text_of(proc))

    def test_unknown_argument_is_rc2_and_no_frame_cache_alone_is_refused(self):
        proc = run_gui("--timeline-dump", os.path.join(TMP, "un.json"), "--model", MODEL, "--timeline-fps", "60")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        proc = run_gui("--no-frame-cache")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("--no-frame-cache", text_of(proc))


class TimelineWidgetProbeTest(unittest.TestCase):
    """控件那半的**无头**证据（--timeline-probe）：游标 / 擦洗 / 播放暂停 / 到末尾暂停。"""

    def test_probe_covers_cursor_scrub_play_pause(self):
        proc = run_gui("--timeline-probe", "--model", MODEL, "--motion", MOTION,
                       "--timeline-scrub", "5,3,5")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        text = text_of(proc)
        for name in ("mmdm_timeline", "mmdm_timeline_slider", "mmdm_timeline_play",
                     "mmdm_timeline_frame", "mmdm_timeline_time", "mmdm_timeline_data"):
            self.assertIn("[OK]   %s [" % name, text, "控件 %s 没被按 objectName 找到" % name)
        states = panel_states(text)
        self.assertEqual(len(states), 10, "探针的每一步都要有一行 report：拿到 %d 行" % len(states))
        # 开场（附上会话时就已经擦到脚本第一帧）
        self.assertEqual(states[0]["frame"], "5")
        self.assertEqual(states[0]["cache"], "miss")
        # 擦洗：同一条路（滑块 + 代码），回来看命中
        self.assertEqual((states[1]["frame"], states[1]["cache"]), ("5", "hit"))
        self.assertEqual((states[2]["frame"], states[2]["cache"]), ("3", "miss"))
        self.assertEqual((states[3]["frame"], states[3]["cache"]), ("5", "hit"))
        self.assertEqual(states[3]["fingerprint"], states[1]["fingerprint"])
        # 播放：每一滴答推进一帧
        self.assertEqual(states[4]["playing"], "1")
        self.assertEqual(states[5]["frame"], "6")
        self.assertEqual(states[5]["playing"], "1")
        self.assertEqual(states[6]["frame"], "7")
        # 暂停：游标留在原地，再滴答也不许推进
        self.assertEqual((states[7]["frame"], states[7]["playing"]), ("7", "0"))
        self.assertEqual(states[8]["frame"], "7")
        # 回到起点
        self.assertEqual(states[9]["frame"], "5")
        for state in states:
            self.assertEqual(state["interval_ms"], "33", "定时器节拍 = 1000/30 = 33ms")
            self.assertEqual(state["start"], "0")
            self.assertEqual(state["end"], "40")
            self.assertEqual(state["edit_records"], "0", "控件只读会话：编辑记录必须恒为 0")
            self.assertEqual(state["has_session"], "1")
        self.assertEqual(states[0]["time"], "5/30")
        self.assertEqual(float(states[0]["seconds"]), 5 / FPS)

    def test_probe_pauses_at_the_last_frame(self):
        proc = run_gui("--timeline-probe", "--model", MODEL, "--motion", MOTION, "--timeline-scrub", "40")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        states = panel_states(text_of(proc))
        self.assertEqual(states[1]["frame"], "40")
        self.assertEqual(states[2]["playing"], "1")
        # 到末尾：播放必须**暂停**（不回绕、不越界）
        self.assertEqual((states[3]["frame"], states[3]["playing"]), ("40", "0"))
        self.assertEqual(states[4]["frame"], "40")

    def test_probe_without_session_still_has_the_widget(self):
        proc = run_gui("--timeline-probe")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("[OK]   mmdm_timeline [", text_of(proc))
        self.assertEqual(panel_states(text_of(proc))[0]["has_session"], "0")


class Ticket13ContractTest(unittest.TestCase):
    """票 13 的冒烟契约**一个字都没变**（mmdm_timeline 还在，13/13）。"""

    def test_smoke_test_is_still_green(self):
        proc = run_gui("--smoke-test")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        text = text_of(proc)
        self.assertIn("key widgets=13/13", text)
        self.assertIn("mmdm_timeline", text)
        self.assertIn("menus=File,Edit,View,Help", text)

    def test_window_mode_can_write_a_png_for_the_eyes(self):
        """真窗口那半（这里走 offscreen 的平台）：PNG 接口成立 —— ★像素不是判据★（票 28 的纪律）。"""
        path = os.path.join(TMP, "timeline-window.png")
        if os.path.isfile(path):
            os.remove(path)
        proc = run_gui("--timeline-window", "--model", MODEL, "--motion", MOTION, "--frame", "7",
                       "--timeline-shot", path)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(os.path.isfile(path), "没有产物：%s" % text_of(proc))
        with open(path, "rb") as handle:
            magic = handle.read(8)
        self.assertEqual(magic, b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", open(path, "rb").read()[16:24])
        self.assertEqual((width, height), (1280, 800), "PNG 的宽高必须等于请求的窗口尺寸")
        self.assertIn("[OK] gui screenshot", text_of(proc))


if __name__ == "__main__":
    unittest.main()
