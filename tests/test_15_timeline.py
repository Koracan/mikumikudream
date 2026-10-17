#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
#   冷启的数是 worker 里真的数出来的（数在 subprocess.Popen 那条缝上），不是按耗时估的。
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

from test_13_gui_shell import gui_environment, text_of  # noqa: E402

import tmp_root

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
TMP = tmp_root.tmp_dir("t15-timeline")

CLI_ENV = "MMDM_CLI_EXE"
FETCH_QT = 'mise run fetch_qt'
BUILD = 'set MMDM_QT_ROOT=<Qt install root> && mise run build'

SCHEMA = "mmdm_gui.timeline.dump/1"
INJECT_ENV = ("MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_TIMELINE_WRITE_EDIT")
TIME_BASE_INTEGER = "integer-frame-over-integer-fps"
TIME_BASE_FLOAT = "float-fps"
FPS = 30

#: 这一帧的**身份**（面板那一行显示的就是它）：几格**数出来**的东西，
#: 一个字节都不喂给 sha256。
FRAME_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/bones:\d+/vertices:\d+$")


PANEL_LINE = re.compile(
    r"^\[OK\] gui timeline panel: slider=(?P<slider>\d+) value=(?P<value>-?\d+) frame=(?P<frame>-?\d+) "
    r"start=(?P<start>-?\d+) end=(?P<end>-?\d+) playing=(?P<playing>\d) "
    r"interval_ms=(?P<interval_ms>\d+\.\d+) beat_count=(?P<beat_count>-?\d+) "
    r"schedule_lag_ms=(?P<schedule_lag_ms>-?\d+) "
    r"time=(?P<time>\S+) seconds=(?P<seconds>\S+) cache=(?P<cache>\S+) has_session=(?P<has_session>\d) "
    r"edit_records=(?P<edit_records>\d+) bone=(?P<bone>\S*) vertex=(?P<vertex>\S*) "
    r"digest=(?P<digest>\S*) error=(?P<error>.*?) load_end=(?P<load_end>-?\d+) "
    r"identity=(?P<identity>\S*) ?$")


#: 名义节拍周期（30fps 的一拍）。期望值从**定义**来（1000/30），不从被测代码现读 ——
#: 整数纳秒那一格是 1e9/30（丢掉的那 1/3 纳秒是定义里的取整），读数是它的毫秒文本。
NOMINAL_NS = 10 ** 9 // FPS
NOMINAL_MS_TEXT = "%.4f" % (1000.0 / FPS)

#: 钟自己的日程算术：那三样事实（名义周期 / 它的毫秒文本 / 到点序列）今天由**算子层**的一条小读数
#: 交出来（`mmdm beat_schedule`：内部算子、纯算式、不需要会话），读的是钟自己那一个纯函数。
#: 收多少拍、锚在哪一刻是**这条判据**的事实（从前是窗口探针里写死的两个展示格），所以由这里点名。
BEAT_ORDINALS = 30
BEAT_ANCHOR_NS = 0


def cli_exe_candidates():
    explicit = os.environ.get(CLI_ENV)
    candidates = []
    if explicit:
        candidates.append((explicit, "$%s (named explicitly)" % CLI_ENV, True))
    candidates.append((os.path.join(ROOT, "build", "mmdm.exe"),
                       "<tree root>/build/mmdm.exe (the product of mise run build)", False))
    return candidates


def resolve_cli_exe():
    candidates = cli_exe_candidates()
    for path, note, explicit in candidates:
        if os.path.isfile(path):
            return path
        if explicit:
            raise AssertionError(
                "$%s names it explicitly, but it is not a file: %s\n**explicitly named yet pointing at "
                "nothing = red** (not a skip).\n%s"
                % (CLI_ENV, path, "\n".join("  %d) %s -> %s" % (i + 1, p, n)
                                          for i, (p, n, _e) in enumerate(candidates))))
    raise unittest.SkipTest(
        "%s is missing (the bone/vertex digests of the timeline have to be reconciled against the **existing** CLI exit dump_bones, so this case needs it).\n"
        "     candidates looked at (in order):\n%s\n"
        "     how to get it: %s  then %s"
        % (os.path.join(ROOT, "build", "mmdm.exe"),
           "\n".join("       %d) %s -> %s (%s)" % (i + 1, p, "present" if os.path.isfile(p) else "absent", n)
                     for i, (p, n, _e) in enumerate(candidates)), BUILD, FETCH_QT))


def run_gui(*argv, **kwargs):
    platform = kwargs.pop("platform", "offscreen")
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui got surplus keyword arguments: %r" % (kwargs,))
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
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def run_cli(*argv, **kwargs):
    """起一次命令行那个程序（mmdm.exe 不链 Qt，所以它一次窗口冷启都不占）。

    注入那一族由调用方点名；不给就从环境里摘掉 —— 一个残留的注入不许悄悄改掉读数。
    """
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECT_ENV:
        env.pop(name, None)
    for name, value in extra.items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return subprocess.run([resolve_cli_exe(), *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def timeline_dump(name, *argv, **kwargs):
    """时间轴那条读数（**算子面**，一例一次命令行进程）：它从前是窗口程序的一条内部入口 ——
    换的是启动器，不是判据（同一个名字、同一份声明、同一组具名拒绝，产物一个字节不变）。"""
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name + ".json")
    if os.path.isfile(path):
        os.remove(path)
    full = ["timeline_dump", "--output", path, "--model", MODEL, "--motion", MOTION]
    full.extend(argv)
    proc = run_cli(*full, env=kwargs.pop("env", None))
    if kwargs:
        raise TypeError("timeline_dump got surplus keyword arguments: %r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def preroll_profile(blend_steps=20, hold_steps=200):
    """仓库那份 profile 的副本，只把预滚两段覆写成 (20, 200)。

    长度取值的实测理由在 tests/test_73_mode2_angular_guard.py 的文件头：保持段必须长到让尾巴链
    真的停下来。这一票不改 profile 默认值，所以窗口这条路要用一份变体文件把预滚打开。
    """
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["preroll"] = {"blend_steps": blend_steps, "hold_steps": hold_steps}
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "preroll-%d-%d.json" % (blend_steps, hold_steps))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


def frames_of(data, frame):
    hits = [s for s in data["requests"] if s["frame"] == frame]
    return hits[-1]["frames"] if hits else None


def digest_map(data):
    return {s["frame"]: s["frames"]["digest"] for s in data["requests"]}


def panel_states(text):
    states = []
    for line in text.splitlines():
        match = PANEL_LINE.match(line)
        if match:
            states.append(match.groupdict())
    return states


def beat_period_problems(state, expected=NOMINAL_MS_TEXT):
    """面板那一格 interval_ms 报的是不是**名义节拍周期**（1000/30 毫秒）。空 = 一致。

    它判的是**两个数**：名义节拍周期（一拍的**定义**）与交给定时器的那个整毫秒剩余时间
    （日程上的余数，四舍五入过）。把后者当契约读，这一格就从定义变成了实现细节。
    """
    reported = state.get("interval_ms")
    if reported == expected:
        return []
    return ["the panel reports interval_ms=%r while one nominal beat is %r (1000/%d ms): that cell is how long a"
            " beat is by definition, not the whole-millisecond remainder handed to the timer"
            % (reported, expected, FPS)]


#: 读那条小读数的那一段脚本：一次 `mmdm -b --python`（**不起窗口**），把答案的 data 那一半原样印出来。
#: 这条判据从前的读者是窗口探针的两行 [BEAT]（那两行还在，是给读探针的人看的；判据不再读它）。
BEAT_SCRIPT = """
import json
import mmdm

answer = mmdm.execute_operator("beat_schedule", anchor_ns=%(anchor)d, ordinals=%(ordinals)d)
print("BEAT " + json.dumps(answer["data"], sort_keys=True))
"""


def parse_beat_schedule(anchor_ns=BEAT_ANCHOR_NS, ordinals=BEAT_ORDINALS):
    """钟的日程算术那三样事实 -> (head, dues, problems)。缺了哪一半都点名。

    它读的是**算子面**（`mmdm beat_schedule`），所以判这张日程不需要窗口、也不需要会话。
    head 的键与从前探针那两行同名同义（nominal_ns / interval_ms / ordinals / anchor_ns）：
    换的是**读者**，判的那几个数与判定函数一个字节都没动。
    """
    os.makedirs(TMP, exist_ok=True)
    script = os.path.join(TMP, "beat-schedule-%d-%d.py" % (anchor_ns, ordinals))
    with open(script, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(BEAT_SCRIPT % {"anchor": anchor_ns, "ordinals": ordinals})
    proc = run_cli("-b", "--python", script)
    head, dues, problems = None, None, []
    if proc.returncode != 0:
        problems.append("the beat-schedule reading did not run (rc=%d; beat_schedule --anchor_ns %d --ordinals %d):"
                        " %s" % (proc.returncode, anchor_ns, ordinals, text_of(proc)[-800:]))
        return head, dues, problems
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("BEAT "):
            continue
        data = json.loads(line[len("BEAT "):])
        head = {"nominal_ns": str(data["nominal_period_ns"]),
                "interval_ms": data["interval_ms"],
                "ordinals": str(data["ordinals"]),
                "anchor_ns": str(data["anchor_ns"])}
        dues = [int(piece) for piece in data["due_ns"]]
    if head is None:
        problems.append("the answer of beat_schedule carries no data half: the beat schedule's arithmetic is not"
                        " reachable without a window")
    elif dues is None:
        problems.append("the answer of beat_schedule carries no due sequence: there is no schedule to judge")
    return head, dues, problems


def accumulated_and_rounded_schedule(nominal_ns, ordinals, anchor_ns=0):
    """「逐拍累加 floor(1e9/30) + 每拍把到点时刻四舍五入成整毫秒」那一版日程交出来的到点时刻。

    它就是被否决的那一族（状态量日程 / 固定 33 ms）：拍周期逐拍累加、每一拍再把累积值取整成整毫秒，
    取整误差于是攒成一个系统项。这里算的是**反证臂**要喂给 beat_schedule_problems 的值 ——
    被测实现今天走的不是这条算式（它由拍号直接乘出来）。
    """
    step = nominal_ns                  # floor(1e9/30)：一拍攒多少纳秒
    millisecond = 10 ** 6
    dues = []
    accumulated = anchor_ns
    for index in range(ordinals + 1):
        if index:
            accumulated += step
        dues.append(int(round(accumulated / millisecond)) * millisecond)
    return dues


def beat_schedule_problems(nominal_ns, anchor_ns, ordinals, dues):
    """「拍号 -> 到点时刻」的算术：due(k) = 锚 + k x 名义节拍周期。空 = 一致。

    两个数各钉一半：相邻到点时刻之差都是**一整格名义周期**，而且前 N 个间隔之和恰好 = N x 名义节拍周期
    （"逐拍累加 + 每拍取整"那版日程在这里会偏）。
    """
    problems = []
    if len(dues) != ordinals + 1:
        problems.append("the schedule carries %d due(s) for the ordinals 0..%d" % (len(dues), ordinals))
        return problems
    if dues[0] != anchor_ns:
        problems.append("the first due is %d ns while the same line names the anchor %d ns" % (dues[0], anchor_ns))
    intervals = [later - earlier for earlier, later in zip(dues, dues[1:])]
    off = [(index, value) for index, value in enumerate(intervals) if value != nominal_ns]
    if off:
        problems.append("the interval from beat %d to beat %d is %d ns while one nominal beat is %d ns (%d of the"
                        " %d intervals are off)" % (off[0][0], off[0][0] + 1, off[0][1], nominal_ns, len(off),
                                                    len(intervals)))
    total = sum(intervals)
    if total != len(intervals) * nominal_ns:
        problems.append("the first %d intervals add up to %d ns while %d nominal beats are %d ns"
                        % (len(intervals), total, len(intervals), len(intervals) * nominal_ns))
    return problems


class TimelineDumpTest(unittest.TestCase):
    def test_dump_schema_and_per_request_fields(self):
        proc, data = timeline_dump("schema", "--scrub", "0,1,2")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "it did not land in the JSON: %s" % text_of(proc))
        self.assertEqual(data["schema"], SCHEMA)
        self.assertEqual(data["fps"], FPS, "the time base must be an integer 30fps")
        self.assertEqual(data["instances"], 1)
        self.assertEqual(data["start_frame"], 0)
        self.assertEqual(data["end_frame"], 40, "the last frame = the last frame of the motion")
        self.assertTrue(data["profile"] != "none", "by default physics really has to advance (the semantics of ADR-0009 are only observable through it)")
        self.assertEqual(data["substeps"], 2)
        self.assertAlmostEqual(float(data["step_seconds"]), 1.0 / 60.0, places=12)
        self.assertEqual(data["time_base"], TIME_BASE_INTEGER)
        self.assertEqual(data["cache_corrupt"], "none")
        self.assertEqual(data["write_edit"], "none")
        self.assertEqual([s["frame"] for s in data["requests"]], [0, 1, 2])
        for sample in data["requests"]:
            for key in ("kind", "cache", "cache_key_frame", "world_frame_before", "world_frame_after",
                        "rewound", "physics_advanced", "wrote_edit", "frame_mismatch", "cache_mismatch",
                        "edit_identity", "time", "frames"):
                self.assertIn(key, sample, "the request is missing %s" % key)
            self.assertIn(sample["cache"], ("hit", "miss", "off"))
            for key in ("bone_sha256", "world_sha256", "local_sha256", "vertex_sha256",
                        "normal_sha256", "pose_sha256", "digest", "bone_count", "vertex_count"):
                self.assertIn(key, sample["frames"])
            for digest in ("bone_sha256", "world_sha256", "local_sha256", "vertex_sha256",
                           "normal_sha256", "pose_sha256", "digest"):
                self.assertRegex(sample["frames"][digest], r"^[0-9a-f]{64}$", digest)
            self.assertEqual(sample["frames"]["bone_count"], 4, "single-joint-pendulum has 4 bones")
            self.assertEqual(sample["frames"]["vertex_count"], 24)
        self.assertIn("log", data)
        self.assertTrue(any("[OK] timeline" in line and "edit data" in line for line in data["log"]))

    def test_default_sequence_is_one_scrub_at_start(self):
        proc, data = timeline_dump("default")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(len(data["requests"]), 1)
        self.assertEqual(data["requests"][0]["frame"], 0)
        self.assertEqual(data["requests"][0]["kind"], "scrub")

    def test_play_reaches_every_frame_one_at_a_time(self):
        proc, data = timeline_dump("play", "--play", "0-8")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual([s["frame"] for s in data["requests"]], list(range(9)))
        self.assertTrue(all(s["kind"] == "play" for s in data["requests"]))
        worlds = [s["world_frame_after"] for s in data["requests"]]
        self.assertEqual(worlds, list(range(9)), "the playback is not advancing frame by frame: %r" % (worlds,))
        self.assertEqual(data["cache_hits"], 0)
        self.assertEqual(data["rewinds"], 0)

    def test_every_visible_frame_advances_physics_including_the_start_frame(self):
        proc_stable, stable = timeline_dump("start-frame-stable", "--scrub", "0,1")
        proc_none, none = timeline_dump("start-frame-none", "--scrub", "0,1", "--profile", "none")
        self.assertEqual(proc_stable.returncode, 0, text_of(proc_stable))
        self.assertEqual(proc_none.returncode, 0, text_of(proc_none))
        # 新契约：起始帧不再是例外，它推进 N 个子步，所以它的输出与纯 FK/IK 那份**不同**
        # （实测 digest 73fefd7f… vs b45d6bf2…）。
        self.assertTrue(stable["requests"][0]["physics_advanced"],
                        "the start frame advances a substep too: physics_advanced has to be true")
        self.assertNotEqual(stable["requests"][0]["frames"],
                            none["requests"][0]["frames"],
                            "physics really has to advance on the start frame: the start frame with physics must not be bit-for-bit equal to the pure FK/IK one")
        self.assertTrue(stable["requests"][1]["physics_advanced"], "from frame 1 on, physics really has to advance")
        self.assertNotEqual(stable["requests"][1]["frames"]["digest"],
                            none["requests"][1]["frames"]["digest"],
                            "frame 1 with physics and frame 1 in pure FK have to differ (otherwise physics never ran)")

    def test_start_frame_is_respected_not_implicitly_zero(self):
        proc_a, from_zero = timeline_dump("start0", "--start", "0", "--scrub", "3")
        proc_b, from_three = timeline_dump("start3", "--start", "3", "--scrub", "3")
        self.assertEqual(proc_a.returncode, 0, text_of(proc_a))
        self.assertEqual(proc_b.returncode, 0, text_of(proc_b))
        # 新契约：起始帧照常推进 N 个子步（physics_advanced 为真），但起始帧仍然被**显式钉住** ——
        # 两个 --start 在帧 3 上的字节必须不同（否则它就是在用隐式的 0），实测 40a8fba9… vs 6861603b…。
        self.assertTrue(from_three["requests"][0]["physics_advanced"],
                        "frame 3 of --start 3 is the start frame and it advances N substeps as usual")
        self.assertNotEqual(from_zero["requests"][0]["frames"]["digest"],
                            from_three["requests"][0]["frames"]["digest"],
                            "the start frame is not really pinned (two --start values give the same data => it is using an implicit 0)")

    def test_vertex_and_world_digests_match_dump_bones(self):
        resolve_cli_exe()
        proc, data = timeline_dump("crosscheck", "--scrub", "0,1,2,3")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        bones_path = os.path.join(TMP, "crosscheck-bones.jsonl")
        verts_path = os.path.join(TMP, "crosscheck-verts.jsonl")
        proc_cli = run_cli("dump_bones", "--model", MODEL, "--motion", MOTION, "--start", "0", "--end", "3",
                           "--profile", "stable", "--substeps", "2", "--output", bones_path,
                           "--vertices", verts_path)
        self.assertEqual(proc_cli.returncode, 0, text_of(proc_cli))
        # parse_int=float：JSON 里的 "-0" 被默认解析成整数 0（负零的符号丢掉），而两侧的摘要都是按
        # **float32 位**算的 —— 物理写回的矩阵里有 -0.0，读成整数再转 float 就把它变成 +0.0，于是同一份
        # 数据会被误判成不同。走 float("-0") = -0.0 才与摘要的口径一致（数值不变，只有符号保住）。
        def load_jsonl(path):
            with open(path, encoding="utf-8") as handle:
                return [json.loads(line, parse_int=float) for line in handle]
        worlds = {}
        for record in load_jsonl(bones_path):
            worlds.setdefault(record["frame"], []).append(record["m"])
        verts = {}
        for record in load_jsonl(verts_path):
            verts[record["frame"]] = record["v"]
        for sample in data["requests"]:
            frame = sample["frame"]
            world_bytes = b"".join(struct.pack("<16f", *[float(x) for x in m]) for m in worlds[frame])
            vertex_bytes = b"".join(struct.pack("<3f", *[float(x) for x in point]) for point in verts[frame])
            self.assertEqual(hashlib.sha256(world_bytes).hexdigest(), sample["frames"]["world_sha256"],
                             "the bone world matrix of frame %d is not the same data as dump_bones" % frame)
            self.assertEqual(hashlib.sha256(vertex_bytes).hexdigest(), sample["frames"]["vertex_sha256"],
                             "the skinned vertices of frame %d are not the same data as dump_bones --vertices" % frame)


class ScrubInvarianceTest(unittest.TestCase):
    def test_same_frame_from_three_paths_is_bit_identical(self):
        target = 8
        proc_play, play = timeline_dump("inv-play", "--play", "0-%d" % target)
        proc_jump, jump = timeline_dump("inv-jump", "--scrub", str(target))
        proc_back, back = timeline_dump("inv-back", "--scrub", "12,%d" % target)
        for proc in (proc_play, proc_jump, proc_back):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        play_fp = frames_of(play, target)
        jump_fp = frames_of(jump, target)
        back_fp = frames_of(back, target)
        detail = ("sequential playback digest=%s\ndirect seek digest=%s\nseek forward then back digest=%s"
                  % (play_fp["digest"], jump_fp["digest"], back_fp["digest"]))
        self.assertEqual(play_fp, jump_fp, "sequential playback and a direct seek are not bit-for-bit identical: \n " + detail)
        self.assertEqual(play_fp, back_fp, "seek forward and back and a direct seek are not bit-for-bit identical: \n " + detail)
        back_request = [s for s in back["requests"] if s["frame"] == target][-1]
        self.assertTrue(back_request["rewound"], "scrubbing back did not make the physics world rewind and rebuild (world-rewound)")
        self.assertEqual(back_request["world_frame_before"], 12)
        self.assertEqual(back_request["world_frame_after"], target)
        self.assertGreaterEqual(back["rewinds"], 1)

    def test_every_frame_of_play_equals_a_direct_jump(self):
        target = 8
        proc, play = timeline_dump("frame-by-frame-play", "--play", "0-%d" % target)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        for frame in range(target + 1):
            proc_one, direct = timeline_dump("frame-by-frame-%d" % frame, "--scrub", str(frame))
            self.assertEqual(proc_one.returncode, 0, text_of(proc_one))
            self.assertEqual(frames_of(play, frame), frames_of(direct, frame),
                             "frame %d: sequential playback and a direct seek differ" % frame)

    def test_frame_cache_off_is_bit_identical_and_still_accelerates(self):
        frames = ",".join(str(i) for i in range(9))
        proc_on, cached = timeline_dump("cache-on", "--scrub", frames)
        proc_off, uncached = timeline_dump("cache-off", "--scrub", frames, "--no-frame-cache")
        self.assertEqual(proc_on.returncode, 0, text_of(proc_on))
        self.assertEqual(proc_off.returncode, 0, text_of(proc_off))
        self.assertTrue(cached["frame_cache"])
        self.assertFalse(uncached["frame_cache"])
        self.assertTrue(all(s["cache"] == "off" for s in uncached["requests"]),
                        "cache=hit/miss is still reported after the cache was turned off: %r" % ([s["cache"] for s in uncached["requests"]],))
        self.assertEqual(cached["cache_hits"], 0)
        for on, off in zip(cached["requests"], uncached["requests"]):
            self.assertEqual(on["frame"], off["frame"])
            self.assertEqual(on["frames"], off["frames"],
                             "frame %d: the displayed data with the cache on and with it off are not bit-for-bit identical" % on["frame"])
            self.assertEqual(on["edit_identity"], off["edit_identity"],
                             "the cache-on and the cache-off run name frame %d differently: the cell that"
                             " says WHICH edit data these bytes belong to must be the same on both sides"
                             % on["frame"])

    def test_cache_hit_returns_exactly_the_fresh_run_bytes(self):
        proc_back, revisit = timeline_dump("revisit-back", "--scrub", "5,3,5")
        proc_off, revisit_off = timeline_dump("revisit-off", "--scrub", "5,3,5", "--no-frame-cache")
        proc_direct, direct = timeline_dump("revisit-direct", "--scrub", "5")
        for proc in (proc_back, proc_off, proc_direct):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertGreaterEqual(revisit["cache_hits"], 1, "the last time of 5,3,5 must hit the cache")
        self.assertEqual(revisit["requests"][-1]["cache"], "hit")
        self.assertEqual(frames_of(revisit, 5), frames_of(direct, 5),
                         "the frame that hit the cache is not bit-for-bit identical to the direct seek (the cache is "
                         "no longer an accelerator)")
        self.assertEqual(frames_of(revisit, 5), frames_of(revisit_off, 5))
        self.assertLess(revisit["evaluations"], revisit_off["evaluations"],
                        "the cache saved no evaluation at all (%s vs %s): it is not an accelerator"
                        % (revisit["evaluations"], revisit_off["evaluations"]))
        self.assertEqual(digest_map(revisit), digest_map(revisit_off))

    def test_the_preroll_is_replayed_from_every_path(self):
        """预滚是世界种子的一部分 ：顺序播放 / 直接跳转 / 往回擦 / 关掉帧缓存，四条路的同一帧逐位相同。

        窗口这条路上没有 --preroll 开关：**会话的那份 profile 就是开关**（窗口里用的那份 = 导出的那份）。
        重锚（预滚默认落地）：这四条路原来走一份写着 20 + 200 的 profile 变体，因为那时仓库那份还是
        0 + 0；现在仓库那份带的就是交付默认值，所以这四条路**一个 --profile 都不给**，跑的是默认会话，
        判的正是「默认预滚在每一次重放里都被原样重跑」。世界从建模静置态起跑、缓动到起始帧的姿态再
        保持一段，这段初始化少跑一步，回溯与跳转就会得到另一个世界。
        """
        profile = "profiles/stable.json (the default, no override)"
        target = 8
        proc_play, play = timeline_dump("preroll-play", "--play", "0-%d" % target)
        proc_off, uncached = timeline_dump("preroll-play-nocache",
                                           "--play", "0-%d" % target, "--no-frame-cache")
        proc_jump, jump = timeline_dump("preroll-jump", "--scrub", str(target))
        proc_back, back = timeline_dump("preroll-back", "--scrub", "12,%d" % target)
        for proc in (proc_play, proc_off, proc_jump, proc_back):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        play_fp = frames_of(play, target)
        self.assertEqual(digest_map(play), digest_map(uncached),
                         "the bytes of the same frame changed after turning the frame cache off: \n %s" % text_of(proc_off))
        self.assertEqual(play_fp, frames_of(jump, target),
                         "a direct seek and sequential playback are not bit-for-bit identical: \n %s \n %s" % (text_of(proc_play), text_of(proc_jump)))
        self.assertEqual(play_fp, frames_of(back, target),
                         "scrubbing back (a rebuild) and sequential playback are not bit-for-bit identical: \n %s \n "
                         "%s" % (text_of(proc_play), text_of(proc_back)))
        back_request = [s for s in back["requests"] if s["frame"] == target][-1]
        self.assertTrue(back_request["rewound"], "scrubbing back did not make the physics world rewind and rebuild (world-rewound)")
        self.assertGreaterEqual(back["rewinds"], 1)
        # 反证：预滚真的进到窗口里了 —— 第 0 帧必须与**预滚关闭**那一跑不同。
        # 重锚（预滚默认落地）：这里原来拿"仓库那份 profile"当关闭臂，因为那份带的正是 0 + 0；现在仓库
        # 那份带的是交付默认值（混合 20 + 保持 200），于是关闭值只能走一份**写着 0 + 0 的 profile**。
        # 这是关闭预滚仍然可达的那条路（另一条是 --preroll 0,0；窗口这条路上只有 profile 一个开关，
        # 见上面那段），判的量、帧号与比较方式一个字都没动。
        proc_plain, plain = timeline_dump("preroll-plain", "--profile", preroll_profile(0, 0),
                                          "--scrub", "0")
        self.assertEqual(proc_plain.returncode, 0, text_of(proc_plain))
        self.assertNotEqual(frames_of(play, 0), frames_of(plain, 0),
                            "frame 0 is bit-for-bit identical with the preroll on and with it off => the preroll did not "
                            "get onto this path")
        print("[T15] the preroll (%s) on four paths: the digest of frame %d = %s (sequential playback / cache off / seek / scrub back are the same); "
              "at frame 0 the default preroll %s vs preroll off %s"
              % (profile, target, play_fp["digest"], play_fp["digest"],
                 frames_of(plain, 0)["digest"]))

    def test_backwards_scrub_recomputes_the_same_bytes(self):
        proc, data = timeline_dump("rewind-recompute", "--scrub", "5,3,5", "--no-frame-cache")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["cache_hits"], 0)
        self.assertGreaterEqual(data["rewinds"], 1)
        self.assertFalse(any(s["frame_mismatch"] for s in data["requests"]),
                         "the bytes of the same frame changed after a rewind (the same invariant, guarded inside the "
                         "process too): %s" % text_of(proc))
        proc_direct, direct = timeline_dump("rewind-recompute-direct", "--scrub", "5")
        self.assertEqual(proc_direct.returncode, 0, text_of(proc_direct))
        self.assertEqual(frames_of(data, 5), frames_of(direct, 5))


class TimeBaseTest(unittest.TestCase):
    def test_seconds_is_the_exact_rational_frame_over_fps(self):
        frames = ",".join(str(i) for i in range(9))
        proc, data = timeline_dump("timebase-exact", "--scrub", frames)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        for sample in data["requests"]:
            time = sample["time"]
            frame = sample["frame"]
            self.assertEqual(time["denominator"], FPS)
            self.assertEqual(time["numerator"], frame)
            self.assertEqual(time["fps"], FPS)
            self.assertEqual(float(time["seconds"]), frame / FPS,
                             "the time of frame %d is not exactly frame/30: %s" % (frame, time["seconds"]))

    def test_large_frame_number_does_not_drift(self):
        proc, data = timeline_dump("timebase-large", "--start", "100000", "--scrub", "100000")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        sample = data["requests"][0]
        self.assertEqual(sample["time"]["numerator"], 100000)
        self.assertEqual(sample["time"]["denominator"], FPS)
        self.assertEqual(float(sample["time"]["seconds"]), 100000 / FPS)

    def test_float_fps_injection_drifts_and_the_check_catches_it(self):
        proc, data = timeline_dump("timebase-float", "--scrub", "0,1,2,3,4,5,6",
                                   env={"MMDM_TIMELINE_TIME_BASE": TIME_BASE_FLOAT})
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(any("$MMDM_TIMELINE_TIME_BASE=float-fps" in line and "TEST INJECTION" in line
                            for line in data["log"]),
                        "no line named that this is a test injection with a [WARN] while the injection was in effect "
                        "(verdict one: it has to be loud): %r"
                        % (data["log"],))
        accumulated = 0.0
        expected_accumulated = [0.0]
        for _ in range(7):
            accumulated += 1.0 / FPS
            expected_accumulated.append(accumulated)
        drifted = [k for k in range(8) if expected_accumulated[k] != k / FPS]
        self.assertTrue(drifted, "the float accumulation on this machine did not drift at all -- so that counter-evidence "
                                 "needs a different input")
        for sample in data["requests"]:
            frame = sample["frame"]
            got = float(sample["time"]["seconds"])
            self.assertEqual(got, expected_accumulated[frame],
                             "the injected value of frame %d (%r) is not the float accumulation value Python worked out on "
                             "its own %r"
                             % (frame, got, expected_accumulated[frame]))
        worst = drifted[0]
        self.assertNotEqual(float(data["requests"][worst]["time"]["seconds"]), worst / FPS,
                            "frame %d is still equal to the exact value after the off-by-one injection -- that assertion "
                            "cannot catch drift at all" % worst)


class EditDataTest(unittest.TestCase):
    def test_scrub_writes_no_edit_data(self):
        #   那两份摘要由这一族**点名**求（dump 就是那次点名）：装载不再顺手算一遍，所以基准值是
        #   这一跑自己在这些请求前后各求一次得来的，不是别处塞进来的一格。
        proc, data = timeline_dump("edit-clean", "--scrub", "0,1,2,3,2,1,0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(data["edit_unchanged"])
        self.assertRegex(data["edit_before_sha256"], "^[0-9a-f]{64}$",
                         "this dump named no digest before its requests, so 'nothing changed' below"
                         " would be a comparison of two absences")
        self.assertEqual(data["edit_before_sha256"], data["edit_after_sha256"])
        self.assertEqual(data["edit_records_before"], 0)
        self.assertEqual(data["edit_records_after"], 0)
        self.assertFalse(any(s["wrote_edit"] for s in data["requests"]))
        #   每一格的身份必须说同一件事：这些字节属于同一份编辑数据（同一个会话序号 + 同一个编辑版本号），
        #   各自的帧号不同正是它该不同的那一部分。
        versions = set()
        for sample in data["requests"]:
            identity = sample["edit_identity"]
            self.assertRegex(identity, r"^frame=-?\d+ start=-?\d+ preview=\S+ session=\d+ edit_version=\d+$",
                             "frame %d: the identity cell is not the identity this criterion reads"
                             % sample["frame"])
            self.assertIn("frame=%d " % sample["frame"], identity,
                          "frame %d: the identity does not name the frame it belongs to" % sample["frame"])
            versions.add(identity.split("edit_version=")[1])
        self.assertEqual(len(versions), 1,
                         "the identity changed over a scrub that wrote nothing (edit versions %r): the"
                         " edit data moved" % sorted(versions))

    def test_replay_and_rewind_do_not_touch_edit_data(self):
        proc, data = timeline_dump("edit-rewind", "--play", "0-12")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(data["edit_unchanged"])
        self.assertEqual(data["edit_records_after"], 0)

    def test_write_edit_injection_is_caught(self):
        #   这一条括号里同时读两件事："擦洗写了编辑数据"与"囊缓存只是加速器那条
        #   **具名检查**的反证"。后者靠重访同一帧（帧 2 第一次评估时那条
        #   注入往动作里写了一个键 ⇒ 5 之后再回到 2 时算出来的字节已经不是第一次
        #   那一份）；帧缓存必须关掉，不然第二次读到的是缓存里那份、无人重算。
        proc, data = timeline_dump("edit-inject", "--scrub", "0,1,2,3,2", "--no-frame-cache",
                                   env={"MMDM_TIMELINE_WRITE_EDIT": "2"})
        self.assertEqual(proc.returncode, 1, "the scrub wrote edit data and did not go red: %s" % text_of(proc))
        self.assertIsNotNone(data, "when it goes red the JSON has to be there (it is the evidence of where it went red)")
        self.assertTrue(any("$MMDM_TIMELINE_WRITE_EDIT=2" in line and "TEST INJECTION" in line
                            for line in data["log"]),
                        "no line named that this is a test injection with a [WARN] while the injection was in effect "
                        "(verdict one: it has to be loud): %r"
                        % (data["log"],))
        self.assertFalse(data["edit_unchanged"])
        self.assertNotEqual(data["edit_before_sha256"], data["edit_after_sha256"],
                            "the injection wrote a key, yet the two digests this dump named are equal")
        self.assertEqual(data["edit_records_after"], 1)
        wrote = [s for s in data["requests"] if s["wrote_edit"]]
        self.assertEqual([s["frame"] for s in wrote], [2])
        self.assertIn("edit data", text_of(proc))
        #   同一个括号里第二件事：那条**具名检查**的反证。
        #   "回擦到任意帧 == 从起始帧连续跑到该帧"要抓的正是**同一帧号、
        #   不同字节**这个形状（绿臂在 ScrubInvarianceTest 里：同一括号、没有注入）；
        #   它只在**点名**的读数上跑，所以这里的红就是它真的在跑的证据。
        self.assertTrue(any(s["frame_mismatch"] for s in data["requests"]),
                        "not one request reports frame_mismatch although frame 2 came out different"
                        " the second time: %s" % text_of(proc))
        self.assertIn("after going back to frame 2 the computed bytes differ from the FIRST time"
                      " this frame was reached", text_of(proc))


class CacheCorruptionProofTest(unittest.TestCase):
    def test_corrupted_cache_returns_the_previous_frame_and_is_caught(self):
        proc, data = timeline_dump("cache-corrupt", "--play", "0-8",
                                   env={"MMDM_TIMELINE_CACHE_CORRUPT": "off-by-one"})
        self.assertEqual(proc.returncode, 1, "handing back the previous frame from the cache did not go red: %s" % text_of(proc))
        self.assertIsNotNone(data)
        text = text_of(proc)
        self.assertIn("the frame cache handed back the data of ANOTHER frame", text)
        self.assertTrue(any("$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one" in line and "TEST INJECTION" in line
                            for line in data["log"]),
                        "no line named that this is a test injection with a [WARN] while the injection was in effect "
                        "(verdict one: it has to be loud): %r"
                        % (data["log"],))
        self.assertTrue(any(s["cache_mismatch"] for s in data["requests"]))
        corrupted = digest_map(data)
        self.assertEqual(corrupted[1], corrupted[0],
                         "frame 1 did not become the data of frame 0 after the off-by-one injection -- that "
                         "counter-evidence measured nothing")
        proc_direct, direct = timeline_dump("cache-corrupt-direct", "--scrub", "1")
        self.assertEqual(proc_direct.returncode, 0, text_of(proc_direct))
        self.assertNotEqual(corrupted[1], frames_of(direct, 1)["digest"])

    def test_without_injection_variables_the_output_is_the_clean_one(self):
        proc, data = timeline_dump("cache-clean", "--play", "0-8")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertFalse(any(s["cache_mismatch"] for s in data["requests"]))
        self.assertEqual(data["cache_corrupt"], "none")
        self.assertEqual(data["time_base"], TIME_BASE_INTEGER)
        self.assertEqual(data["write_edit"], "none")
        self.assertEqual(data["edit_records_after"], 0)
        self.assertFalse(any("TEST INJECTION" in line for line in data["log"]),
                         "no injection variable was set, yet the this-is-a-test-injection WARN appeared: %r" % (data["log"],))
        self.assertNotIn("TEST INJECTION", text_of(proc))
        proc_explicit, explicit = timeline_dump(
            "cache-clean-explicit-default", "--play", "0-8",
            env={"MMDM_TIMELINE_TIME_BASE": TIME_BASE_INTEGER})
        self.assertEqual(proc_explicit.returncode, 0, text_of(proc_explicit))
        self.assertEqual(explicit["time_base"], TIME_BASE_INTEGER)
        self.assertEqual([s["frames"] for s in explicit["requests"]],
                         [s["frames"] for s in data["requests"]])
        self.assertEqual([s["time"] for s in explicit["requests"]],
                         [s["time"] for s in data["requests"]])
        self.assertFalse(any("TEST INJECTION" in line for line in explicit["log"]))


class CliDisciplineTest(unittest.TestCase):
    def test_scrub_out_of_range_is_refused(self):
        proc, _ = timeline_dump("range", "--scrub", "41")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("is not in [start, end]", text_of(proc))
        self.assertIn("41", text_of(proc))

    def test_end_frame_narrows_the_timeline(self):
        proc_ok, data = timeline_dump("end-ok", "--end", "5", "--scrub", "5")
        self.assertEqual(proc_ok.returncode, 0, text_of(proc_ok))
        self.assertEqual(data["end_frame"], 5)
        proc_bad, _ = timeline_dump("end-bad", "--end", "5", "--scrub", "6")
        self.assertEqual(proc_bad.returncode, 1)
        self.assertIn("is not in [start, end]", text_of(proc_bad))

    def test_play_past_the_last_frame_is_refused(self):
        proc, _ = timeline_dump("play-past", "--play", "39-41")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("play went past the last frame", text_of(proc))

    def test_bad_scrub_syntax_is_rc2(self):
        for value in ("-1", "1,,2", "abc", ""):
            proc = run_cli("timeline_dump", "--output", os.path.join(TMP, "syntax.json"),
                           "--model", MODEL, "--scrub", value)
            self.assertEqual(proc.returncode, 2, "--scrub %r should be rc=2: %s" % (value, text_of(proc)))

    def test_dump_without_model_is_refused(self):
        #   拒绝 = rc 2（不是「跑完了但判定否」）：少一个必需来源时什么都没做。
        proc = run_cli("timeline_dump", "--output", os.path.join(TMP, "nomodel.json"), "--motion", MOTION)
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--model", text_of(proc))
        self.assertIn("--project-load", text_of(proc))
        self.assertFalse(os.path.isfile(os.path.join(TMP, "nomodel.json")),
                         "a refusal is nothing was done: it must not leave a product behind \n %s" % text_of(proc))

    def test_substeps_without_a_real_profile_is_refused(self):
        proc = run_cli("timeline_dump", "--output", os.path.join(TMP, "sub.json"), "--model", MODEL, "--motion", MOTION,
                       "--profile", "none", "--substeps", "4")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--substeps", text_of(proc))

    def test_one_entry_takes_one_shape_and_nothing_else(self):
        #   「三选一」不再是手抄的模式清单：敲了哪个入口就是哪个形态，而另一个形态的参数 / 别的族的
        #   参数在它这里一律**点名拒绝**（rc=2），绝不静默忽略。
        proc = run_cli("timeline_dump", "--output", os.path.join(TMP, "mix.json"), "--model", MODEL,
                       "timeline_probe")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("timeline_probe", text_of(proc))
        proc = run_cli("timeline_dump", "--output", os.path.join(TMP, "mix2.json"), "--model", MODEL,
                       "--viewport-dump", os.path.join(TMP, "vp.json"))
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--viewport-dump", text_of(proc))
        #   这一族当年最刺眼的那条命令行（逐字抄在这里）：时间轴自己的参数被别的族抢走解析，于是被判成
        #   「未知参数：--timeline-dump」。今天它两头都变了：时间轴是入口，旧拼写**不再是 flag**，
        #   所以这一行以 rc=2 结束并点名 --timeline-dump —— 结论不再由「哪个族先抢到解析」决定。
        disease = os.path.join(TMP, "vp-disease.json")
        if os.path.isfile(disease):
            os.remove(disease)
        old_line = run_gui("--timeline-dump", disease, "--model", MODEL,
                           "--viewport-dump", os.path.join(TMP, "vp.json"))
        self.assertEqual(old_line.returncode, 2, text_of(old_line))
        self.assertIn("--timeline-dump", text_of(old_line), text_of(old_line))
        self.assertFalse(os.path.exists(disease),
                         "the refused run left a product behind: %s" % text_of(old_line))
        proc = run_cli("timeline_dump", "--output", os.path.join(TMP, "mix3.json"), "--model", MODEL,
                       "--viewport-size", "800x600")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--viewport-size", text_of(proc))
        #   探针那条路不收 --play（它自己的播放脚本是固定的），真窗口那条路两样都不收。
        probe_play = run_gui("timeline_probe", "--model", MODEL, "--play", "0-2")
        self.assertEqual(probe_play.returncode, 2, text_of(probe_play))
        self.assertIn("--play", text_of(probe_play))
        window_scrub = run_gui("timeline_window", "--shot", os.path.join(TMP, "mix4.png"), "--scrub", "1")
        self.assertEqual(window_scrub.returncode, 2, text_of(window_scrub))
        self.assertIn("--scrub", text_of(window_scrub))
        self.assertFalse(os.path.exists(os.path.join(TMP, "mix4.png")),
                         "a refusal is nothing was done: it must not leave a screenshot behind \n %s" % text_of(window_scrub))

    def test_unknown_argument_is_rc2_and_the_old_flags_are_gone(self):
        proc = run_cli("timeline_dump", "--output", os.path.join(TMP, "un.json"), "--model", MODEL, "--timeline-fps", "60")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertIn("--timeline-fps", text_of(proc))
        #   旧拼写**删掉了**（不是「也还认」）：它现在连 flag 都不是，点名拒绝、rc=2。
        for old in ("--no-frame-cache", "--timeline-dump", "--timeline-scrub", "--timeline-play",
                    "--project-load", "--camera-aspect"):
            gone = run_gui(old, "1")
            self.assertEqual(gone.returncode, 2, "%s was still accepted: %s" % (old, text_of(gone)))
            self.assertIn(old, text_of(gone), "the refusal has to name %s: %s" % (old, text_of(gone)))


class TimelineWidgetProbeTest(unittest.TestCase):
    def test_probe_covers_cursor_scrub_play_pause(self):
        proc = run_gui("timeline_probe", "--model", MODEL, "--motion", MOTION,
                       "--scrub", "5,3,5")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        text = text_of(proc)
        for name in ("mmdm_timeline", "mmdm_timeline_slider", "mmdm_timeline_play",
                     "mmdm_timeline_frame", "mmdm_timeline_time", "mmdm_timeline_data"):
            self.assertIn("[OK]   %s [" % name, text, "the widget %s was not found by objectName" % name)
        states = panel_states(text)
        self.assertEqual(len(states), 10, "every step of the probe needs a report line: got %d lines" % len(states))
        self.assertEqual(states[0]["frame"], "5")
        self.assertEqual(states[0]["cache"], "miss")
        self.assertEqual((states[1]["frame"], states[1]["cache"]), ("5", "hit"))
        self.assertEqual((states[2]["frame"], states[2]["cache"]), ("3", "miss"))
        self.assertEqual((states[3]["frame"], states[3]["cache"]), ("5", "hit"))
        self.assertEqual(states[3]["digest"], states[1]["digest"])
        self.assertEqual(states[4]["playing"], "1")
        self.assertEqual(states[5]["frame"], "6")
        self.assertEqual(states[5]["playing"], "1")
        self.assertEqual(states[6]["frame"], "7")
        self.assertEqual((states[7]["frame"], states[7]["playing"]), ("7", "0"))
        self.assertEqual(states[8]["frame"], "7")
        self.assertEqual(states[9]["frame"], "5")
        #   钟那三个数里的一格：面板报的必须是**名义节拍周期**（1000/30 = 33.3333），不是
        #   "交给定时器的那个整毫秒间隔"（33 —— 那是日程上的剩余时间，四舍五入过）。期望值来自
        #   名义周期的定义，不从被测代码现读。
        problems = []
        for state in states:
            problems.extend(beat_period_problems(state))
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证臂：喂"定时器那个整毫秒间隔"那一版（33）必须红，而且要点名它判的是哪两个数。
        as_the_timer_interval = dict(states[0], interval_ms="33")
        problems = beat_period_problems(as_the_timer_interval)
        self.assertTrue(problems, "a panel that reports the timer's whole-millisecond interval (33) instead of"
                                  " the nominal beat period is still judged as green")
        joined = "\n".join(problems)
        self.assertIn(NOMINAL_MS_TEXT, joined, joined)
        self.assertIn("'33'", joined, joined)
        for state in states:
            self.assertEqual(state["start"], "0")
            self.assertEqual(state["end"], "40")
            self.assertEqual(state["edit_records"], "0", "the widget is read-only for the session: the edit record has to stay 0")
            self.assertEqual(state["has_session"], "1")
            #   面板那一行显示的是这一帧的**身份**（帧号 + 起始帧 + 预览态 +
            #   会话侧序号 + 编辑版本号 + 条数），不是内容摘要 —— 形状逐格判，
            #   不然"它一直是同一个非空串"也是绿的。
            self.assertRegex(state["identity"], FRAME_IDENTITY, state["identity"])
        self.assertEqual(states[0]["time"], "5/30")
        self.assertEqual(float(states[0]["seconds"]), 5 / FPS)

    def test_probe_pauses_at_the_last_frame(self):
        proc = run_gui("timeline_probe", "--model", MODEL, "--motion", MOTION, "--scrub", "40")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        states = panel_states(text_of(proc))
        self.assertEqual(states[1]["frame"], "40")
        self.assertEqual(states[2]["playing"], "1")
        self.assertEqual((states[3]["frame"], states[3]["playing"]), ("40", "0"))
        self.assertEqual(states[4]["frame"], "40")

    def test_probe_without_session_still_has_the_widget(self):
        #   这一次起窗口读的是**那几格活控件读数**（按 objectName 找得到那个控件、它自报没有会话）：
        #   那是界面层的事实，只有那一跑给得出。钟自己的日程算术不在这儿 —— 它读的是算子层的那条
        #   小读数（见下面那条用例），所以这一趟窗口不为它付钱。
        proc = run_gui("timeline_probe")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn("[OK]   mmdm_timeline [", text_of(proc))
        self.assertEqual(panel_states(text_of(proc))[0]["has_session"], "0")

    def test_the_beat_schedule_is_read_without_a_window(self):
        """钟的日程算术：名义周期、它的毫秒文本、到点序列 —— 三样事实都从**算子层**那一条小读数来。

        从前这三样由窗口探针印两行 [BEAT]，于是判它们得起一个 mmdm_gui 进程。现在读的是
        `mmdm beat_schedule`（内部算子、纯算式、不需要会话）：本条用例一个窗口都不起，
        而它判的那几个数（NOMINAL_NS / NOMINAL_MS_TEXT / 每一格名义周期）与判定函数一个字都没动。
        """
        head, dues, problems = parse_beat_schedule()
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(int(head["nominal_ns"]), NOMINAL_NS,
                         "the schedule names a nominal beat of %s ns while 1e9/%d is %d ns"
                         % (head["nominal_ns"], FPS, NOMINAL_NS))
        self.assertEqual(head["interval_ms"], NOMINAL_MS_TEXT,
                         "the schedule line reports interval_ms=%s while one nominal beat is %s ms"
                         % (head["interval_ms"], NOMINAL_MS_TEXT))
        nominal_ns = int(head["nominal_ns"])
        problems = beat_schedule_problems(nominal_ns, int(head["anchor_ns"]), int(head["ordinals"]), dues)
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证臂：把日程换成"逐拍累加 floor(1e9/30) + 每拍四舍五入成整毫秒"那一版的值（ADR-0040
        #   §被否决的里那一族），这条判据必须红，而且要点名它判的是哪两个数 —— 相邻到点时刻之差
        #   对**一整格名义周期**（33000000 对 33333333），以及前 N 个间隔之和对 N x 名义周期。
        accumulated = accumulated_and_rounded_schedule(nominal_ns, int(head["ordinals"]))
        broken = beat_schedule_problems(nominal_ns, 0, int(head["ordinals"]), accumulated)
        self.assertTrue(broken, "a schedule built by accumulating whole milliseconds is still judged as fine")
        joined = "\n".join(broken)
        self.assertIn("33000000 ns", joined, joined)
        self.assertIn("%d ns" % nominal_ns, joined, joined)
        self.assertIn("%d ns" % sum(accumulated[index + 1] - accumulated[index]
                                    for index in range(len(accumulated) - 1)), joined, joined)
        self.assertIn("%d ns" % ((len(accumulated) - 1) * nominal_ns), joined, joined)
        print("[BEAT] the schedule the clock runs on: %d due(s) from the anchor %s ns, every interval %s ns"
              % (len(dues), head["anchor_ns"], head["nominal_ns"]))
        print("[BEAT] the counter-proof (accumulate floor(1e9/30) per beat and round every due to whole"
              " milliseconds) is red on %d count(s):\n%s" % (len(broken), joined))


class Ticket13ContractTest(unittest.TestCase):
    def test_smoke_test_is_still_green(self):
        proc = run_gui("--smoke-test")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        text = text_of(proc)
        self.assertIn("key widgets=15/15", text)
        self.assertIn("mmdm_timeline", text)
        self.assertTrue(all(n in text for n in ("mmdm_menu_file", "mmdm_menu_edit", "mmdm_menu_view", "mmdm_menu_help")), "all four menu entries are there by objectName (the interface text goes through the language "
                                                                                                                          "catalog, the criterion does not judge the wording): %s" % text)

    def test_window_mode_can_write_a_png_for_the_eyes(self):
        path = os.path.join(TMP, "timeline-window.png")
        if os.path.isfile(path):
            os.remove(path)
        proc = run_gui("timeline_window", "--model", MODEL, "--motion", MOTION, "--frame", "7",
                       "--shot", path)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(os.path.isfile(path), "no product: %s" % text_of(proc))
        with open(path, "rb") as handle:
            magic = handle.read(8)
        self.assertEqual(magic, b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", open(path, "rb").read()[16:24])
        self.assertEqual((width, height), (1280, 800), "the width and height of the PNG have to equal the requested window size")
        self.assertIn("[OK] gui screenshot", text_of(proc))


if __name__ == "__main__":
    unittest.main()
