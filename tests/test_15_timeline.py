#!/usr/bin/env python3
"""第四刀（票 07）：删掉的十二条是"同一帧换一条路算出来还是同样的字节"这一件坏事的四个路径变体（留三路一致与 cache hit 两条）、一条 edit 数据的重演、三条 CLI 旧旗标与形状判据（旧物已删）、两条把探针十步逐行钉住的控件序列，以及窗口 PNG 与 smoke 契约两条（截图与控件各有自己的模块）。重新立控件序列的条件：它变成控件自报的读数格。
票 15a 削过：删了 4 句判词（"edit data"、回到第 2 帧两次数值不同那句、缓存交了别的帧那句、"is not in [start, end]"）；退出码、wrote_edit 的帧、cache_mismatch 与两份摘要仍在判。重新立的条件：这些各给出具名的格。
票 10 改过：帧的全模型内容摘要退出默认路径（只在 --digest 点名时才算），所以这一趟的每一格不再有 frames；
"同一帧的三条路交同一份答案"改判身份 / 姿态水印 / 时间 / 相机那几格，缓存交回别的帧那条反证改判
cached_frame / cached_identity / 姿态水印（都是产品自报的格）。frame_mismatch 那一格留着，但它现在比的是
姿态水印（"这一帧的姿态变了没有"），不是整份摘要：同一帧第二次到达而水印不同，就是那条
"任何一帧 == 从头跑到那一帧"的现场自证在红。
票 06 改过：缓存条目存的是那一帧的姿态与蒙皮，所以"命中交回的就是那一帧"这一条也逐位比那六份流（骨 / 世界 /
局部 / 顶点 / 法线 / 姿态）与点名的那一枚摘要；另多判两件：同一帧在同一趟里第二次到达时那六格一字不差，
以及命中没有把世界挪到这一帧（世界那一格是它真正站着的那一帧，关掉缓存的那一臂则相反）。原来判的那几格
（frame / frame_identity / pose_sha256 / edit_identity / time / camera）一个没少。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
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

FRAME_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/open:\d+/edit:\d+/bones:\d+/vertices:\d+$")
EDIT_VERSION = re.compile(r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/open:\d+/edit:(?P<edit>\d+)/")


#   点名要过的那一帧的六份流与它们的合并：命中之后这一条也逐位比它们（姿态与蒙皮就是那几格）。
DIGEST_CELLS = ("bone_sha256", "world_sha256", "local_sha256", "vertex_sha256", "normal_sha256", "pose_sha256",
                "digest")


PANEL_LINE = re.compile(
    r"^\[OK\] gui time view: rows=(?P<rows>\d+) zoom=(?P<zoom>\d+) scroll=(?P<scroll>-?\d+) "
    r"scroll_row=(?P<scroll_row>-?\d+) filter_all=(?P<filter_all>\d) line_x=(?P<line_x>-?\d+) "
    r"frame=(?P<frame>-?\d+) "
    r"start=(?P<start>-?\d+) end=(?P<end>-?\d+) playing=(?P<playing>\d) "
    r"interval_ms=(?P<interval_ms>\d+\.\d+) beat_count=(?P<beat_count>-?\d+) "
    r"schedule_lag_ms=(?P<schedule_lag_ms>-?\d+) "
    r"time=(?P<time>\S+) seconds=(?P<seconds>\S+) cache=(?P<cache>\S+) has_session=(?P<has_session>\d) "
    r"edit_records=(?P<edit_records>\d+) error=(?P<error>.*?) load_end=(?P<load_end>-?\d+) "
    r"identity=(?P<identity>\S*) frame_error=(?P<frame_error>.*)$")


# 名义节拍周期是定义：1000/30 毫秒，整数纳秒取 1e9/30（丢掉的那 1/3 纳秒是取整），不从被测代码现读
NOMINAL_NS = 10 ** 9 // FPS
NOMINAL_MS_TEXT = "%.4f" % (1000.0 / FPS)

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
    with open(os.path.join(ROOT, "profiles", "stable.json"), encoding="utf-8") as handle:
        document = json.load(handle)
    document["preroll"] = {"blend_steps": blend_steps, "hold_steps": hold_steps}
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, "preroll-%d-%d.json" % (blend_steps, hold_steps))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
    return path


def sample_of(data, frame):
    hits = [s for s in data["requests"] if s["frame"] == frame]
    return hits[-1] if hits else None


#   同一帧的三条路要交出同一份答案：判的是"这一帧是谁"的那几格（身份、姿态水印、时间、相机、编辑身份），
#   不是这一次走的是哪条路（cache / kind / index 与世界的起止帧本来就随路不同）。
FRAME_CELLS = ("frame", "frame_identity", "pose_sha256", "edit_identity", "time", "camera")


def digest_cells(sample):
    return {name: (sample.get("frames") or {}).get(name) for name in DIGEST_CELLS}


def frame_cells(sample):
    return {name: (sample or {}).get(name) for name in FRAME_CELLS}


def identity_map(data):
    return {s["frame"]: s["frame_identity"] for s in data["requests"]}


def edit_version_of(identity):
    match = EDIT_VERSION.match(str(identity or ""))
    return int(match.group("edit")) if match else None


def panel_states(text):
    states = []
    for line in text.splitlines():
        match = PANEL_LINE.match(line)
        if match:
            states.append(match.groupdict())
    return states

BEAT_SCRIPT = """
import json
import mmdm

answer = mmdm.execute_operator("beat_schedule", anchor_ns=%(anchor)d, ordinals=%(ordinals)d)
print("BEAT " + json.dumps(answer["data"], sort_keys=True))
"""


def parse_beat_schedule(anchor_ns=BEAT_ANCHOR_NS, ordinals=BEAT_ORDINALS):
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
    step = nominal_ns
    millisecond = 10 ** 6
    dues = []
    accumulated = anchor_ns
    for index in range(ordinals + 1):
        if index:
            accumulated += step
        dues.append(int(round(accumulated / millisecond)) * millisecond)
    return dues


def beat_schedule_problems(nominal_ns, anchor_ns, ordinals, dues):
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

    def test_play_reaches_every_frame_one_at_a_time(self):
        proc, data = timeline_dump("play", "--play", "0-8")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual([s["frame"] for s in data["requests"]], list(range(9)))
        self.assertTrue(all(s["kind"] == "play" for s in data["requests"]))
        worlds = [s["world_frame_after"] for s in data["requests"]]
        self.assertEqual(worlds, list(range(9)), "the playback is not advancing frame by frame: %r" % (worlds,))
        self.assertEqual(data["cache_hits"], 0)
        self.assertEqual(data["rewinds"], 0)


class ScrubInvarianceTest(unittest.TestCase):
    def test_same_frame_from_three_paths_is_bit_identical(self):
        target = 8
        proc_play, play = timeline_dump("inv-play", "--play", "0-%d" % target)
        proc_jump, jump = timeline_dump("inv-jump", "--scrub", str(target))
        proc_back, back = timeline_dump("inv-back", "--scrub", "12,%d" % target)
        for proc in (proc_play, proc_jump, proc_back):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        play_fp = frame_cells(sample_of(play, target))
        jump_fp = frame_cells(sample_of(jump, target))
        back_fp = frame_cells(sample_of(back, target))
        detail = ("sequential playback %s\ndirect seek %s\nseek forward then back %s"
                  % (json.dumps(play_fp, sort_keys=True), json.dumps(jump_fp, sort_keys=True),
                     json.dumps(back_fp, sort_keys=True)))
        self.assertEqual(play_fp, jump_fp, "sequential playback and a direct seek answer different frames:"
                                           " \n " + detail)
        self.assertEqual(play_fp, back_fp, "seek forward and back and a direct seek answer different"
                                           " frames: \n " + detail)
        for cells in (play_fp, jump_fp, back_fp):
            self.assertRegex(str(cells["frame_identity"]), FRAME_IDENTITY,
                             "the identity this criterion compares is not the frame's identity: %r"
                             % (cells["frame_identity"],))
        back_request = [s for s in back["requests"] if s["frame"] == target][-1]
        #   票 09 改形：这里原来判"往回溯那一次把世界丢掉、从起始帧重建"（rewound 那一格 + rewinds>=1）。世界今天
        #   整场留在内存里，退回最近的一份快照再只重放尾段，所以那条事实不存在了；换形后判的是同一件事的新答案：
        #   世界被"放回去"了（恢复的那一份快照在前，重放的帧数只等于尾段）。这不是弱化 —— 上面那三条 frame_cells
        #   的逐位相等没有动，"世界真的回到了那一帧"仍由它们判。
        self.assertFalse(back_request["rewound"],
                         "scrubbing back discarded the world again (the rewind rebuilt it): %r" % (back_request,))
        self.assertEqual(back["rewinds"], 0, back.get("log"))
        self.assertEqual(back_request["world_restored_frame"], 0,
                         "the rewind did not put the world back on the newest snapshot before the target: %r"
                         % (back_request,))
        self.assertEqual(back_request["world_replayed"], target,
                         "the rewind replayed %r frame(s) instead of the tail after the snapshot (%d): %r"
                         % (back_request["world_replayed"], target, back_request))
        self.assertLessEqual(back_request["world_replayed"], back["world_snapshot_interval"],
                             "the replayed tail is longer than one snapshot interval: %r" % (back_request,))
        self.assertEqual(back_request["world_frame_before"], 12)
        self.assertEqual(back_request["world_frame_after"], target)

    def test_cache_hit_returns_exactly_the_fresh_run_bytes(self):
        #   票 06 改过：缓存条目存的是那一帧的姿态与蒙皮，所以命中之后要逐位比的不止身份与水印，还有那六份流
        #   （骨 / 世界 / 局部 / 顶点 / 法线 / 姿态）。多判了两件事：同一帧在这一趟里第二次到达时交出来的
        #   六格与第一次一字不差；命中没有把世界挪到这一帧（世界那一格是它真正站着的那一帧，关掉缓存的那一
        #   臂则相反）。原来那几格一个没少，所以这不是弱化。
        proc_back, revisit = timeline_dump("revisit-back", "--scrub", "5,3,5", "--digest", "5")
        proc_off, revisit_off = timeline_dump("revisit-off", "--scrub", "5,3,5", "--no-frame-cache",
                                              "--digest", "5")
        proc_direct, direct = timeline_dump("revisit-direct", "--scrub", "5", "--digest", "5")
        for proc in (proc_back, proc_off, proc_direct):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertGreaterEqual(revisit["cache_hits"], 1, "the last time of 5,3,5 must hit the cache")
        self.assertEqual(revisit["requests"][-1]["cache"], "hit")
        hit = revisit["requests"][-1]
        first = sample_of(revisit, 5)
        self.assertEqual(hit["cached_frame"], 5,
                         "the hit does not record the frame it answers: %r" % (hit["cached_frame"],))
        self.assertEqual(frame_cells(hit), frame_cells(sample_of(direct, 5)),
                         "the frame that hit the cache does not answer like the direct seek (the cache is "
                         "no longer an accelerator): %s vs %s"
                         % (json.dumps(frame_cells(hit), sort_keys=True),
                            json.dumps(frame_cells(sample_of(direct, 5)), sort_keys=True)))
        self.assertTrue(all(digest_cells(hit).get(cell) for cell in DIGEST_CELLS),
                        "the hit carries an empty cell among %s: %s"
                        % (list(DIGEST_CELLS), json.dumps(digest_cells(hit), sort_keys=True)))
        for name, other in (("the direct seek", sample_of(direct, 5)),
                            ("the first time this run reached frame 5", first),
                            ("the run with the cache off", sample_of(revisit_off, 5))):
            moved = [cell for cell in DIGEST_CELLS if digest_cells(hit).get(cell) != digest_cells(other).get(cell)]
            self.assertEqual(moved, [],
                             "the hit hands back another frame's pose and skinning: the cell(s) %s differ from"
                             " %s | hit %s | other %s"
                             % (moved, name, json.dumps(digest_cells(hit), sort_keys=True),
                                json.dumps(digest_cells(other), sort_keys=True)))
        self.assertEqual(revisit["named_digests"].get("5"), direct["named_digests"].get("5"),
                         "the named digest of the frame the cache answered is not the digest of the same frame"
                         " reached directly (%r vs %r)"
                         % (revisit["named_digests"].get("5"), direct["named_digests"].get("5")))
        self.assertIs(hit.get("world_stands_on_the_frame"), False,
                      "the hit claims the world stands on frame 5 while the world stands on frame %r: a frame the"
                      " cache answers is answered without running the world, and that cell says where it is"
                      % (hit.get("world_frame_after"),))
        self.assertEqual(hit["world_frame_after"], 3,
                         "the last request of 5,3,5 moved the world to %r: a cache hit does not run the world"
                         % (hit["world_frame_after"],))
        self.assertIs(sample_of(revisit_off, 5).get("world_stands_on_the_frame"), True,
                      "with the cache off the last request did not end with the world on frame 5: %r"
                      % (sample_of(revisit_off, 5),))
        self.assertEqual(frame_cells(first), frame_cells(sample_of(revisit_off, 5)))
        self.assertLess(revisit["evaluations"], revisit_off["evaluations"],
                        "the cache saved no evaluation at all (%s vs %s): it is not an accelerator"
                        % (revisit["evaluations"], revisit_off["evaluations"]))
        self.assertEqual(identity_map(revisit), identity_map(revisit_off))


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


class EditDataTest(unittest.TestCase):
    def test_scrub_writes_no_edit_data(self):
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

    def test_write_edit_injection_is_caught(self):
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
        #   "那一帧变没变"由身份回答：注入写下的那个键让编辑版本动了，所以第二次走到第 2 帧时的身份
        #   带着另一个编辑版本（同一个帧号、另一份编辑数据）。
        versions = []
        for request in data["requests"]:
            version = edit_version_of(request["frame_identity"])
            self.assertIsNotNone(version, "a request carries no edit version in its identity: %r"
                                 % (request["frame_identity"],))
            versions.append((request["frame"], version))
        revisits = [version for frame, version in versions if frame == 2]
        self.assertGreaterEqual(len(revisits), 2, "frame 2 was not visited twice: %r" % (versions,))
        self.assertGreater(revisits[-1], revisits[0],
                           "frame 2 came out of a scrub that WROTE a key, yet its identity's edit version did"
                           " not move (%r -> %r): the frame that changed is not named as another one"
                           % (revisits[0], revisits[-1]))
        self.assertTrue(any(s["frame_mismatch"] for s in data["requests"]),
                        "not one request reports frame_mismatch although frame 2 came out with another pose"
                        " watermark the second time it was reached: %s" % text_of(proc))
        rewritten = [s for s in data["requests"] if s["frame_mismatch"]]
        self.assertEqual([s["frame"] for s in rewritten], [2],
                         "the guard blamed another frame than the one the injection wrote at: %r"
                         % ([s["frame"] for s in rewritten],))
        self.assertIn("pose watermark differs", "\n".join(data["log"]),
                      "the violation line does not say which watermark moved: %r" % (data["log"][-3:],))
        self.assertFalse(any(s["cache_mismatch"] for s in data["requests"]),
                         "the cache was blamed for handing back another frame while this run only wrote: %s"
                         % text_of(proc))


class CacheCorruptionProofTest(unittest.TestCase):
    def test_corrupted_cache_returns_the_previous_frame_and_is_caught(self):
        proc, data = timeline_dump("cache-corrupt", "--play", "0-8",
                                   env={"MMDM_TIMELINE_CACHE_CORRUPT": "off-by-one"})
        self.assertEqual(proc.returncode, 1, "handing back the previous frame from the cache did not go red: %s" % text_of(proc))
        self.assertIsNotNone(data)
        self.assertTrue(any("$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one" in line and "TEST INJECTION" in line
                            for line in data["log"]),
                        "no line named that this is a test injection with a [WARN] while the injection was in effect "
                        "(verdict one: it has to be loud): %r"
                        % (data["log"],))
        self.assertTrue(any(s["cache_mismatch"] for s in data["requests"]))
        #   缓存交回的那一份是谁：命中那一格自己记着它交的是哪一帧（cached_identity），所以"第 1 帧拿到了
        #   第 0 帧的数据"这件事由产品自报的两格判，不比字节。
        self.assertEqual(sample_of(data, 1)["cached_identity"], sample_of(data, 0)["frame_identity"],
                         "frame 1 did not become the data of frame 0 after the off-by-one injection -- that "
                         "counter-evidence measured nothing (it handed back %r, frame 0 is %r)"
                         % (sample_of(data, 1)["cached_identity"], sample_of(data, 0)["frame_identity"]))
        self.assertNotEqual(sample_of(data, 1)["cached_identity"], sample_of(data, 1)["frame_identity"],
                            "the wrong-frame hit handed back the identity of the frame it was asked for, so"
                            " nothing was handed back wrongly")
        handed = sample_of(data, 1)
        self.assertEqual(handed["cached_frame"], 0,
                         "the wrong-frame hit does not name the frame whose data it handed back: %r"
                         % (handed["cached_frame"],))
        self.assertEqual(handed["pose_sha256"], sample_of(data, 0)["pose_sha256"],
                         "the wrong-frame hit handed back an identity of frame %r but another frame's pose"
                         " watermark (%r vs %r)"
                         % (handed["cached_frame"], handed["pose_sha256"], sample_of(data, 0)["pose_sha256"]))
        proc_direct, direct = timeline_dump("cache-corrupt-direct", "--scrub", "1")
        self.assertEqual(proc_direct.returncode, 0, text_of(proc_direct))
        self.assertNotEqual(sample_of(data, 1)["cached_identity"], sample_of(direct, 1)["frame_identity"])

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
        self.assertEqual([frame_cells(s) for s in explicit["requests"]],
                         [frame_cells(s) for s in data["requests"]])
        self.assertEqual([s["time"] for s in explicit["requests"]],
                         [s["time"] for s in data["requests"]])
        self.assertFalse(any("TEST INJECTION" in line for line in explicit["log"]))


class CliDisciplineTest(unittest.TestCase):

    def test_end_frame_narrows_the_timeline(self):
        proc_ok, data = timeline_dump("end-ok", "--end", "5", "--scrub", "5")
        self.assertEqual(proc_ok.returncode, 0, text_of(proc_ok))
        self.assertEqual(data["end_frame"], 5)
        proc_bad, _ = timeline_dump("end-bad", "--end", "5", "--scrub", "6")
        self.assertEqual(proc_bad.returncode, 1)

    def test_bad_scrub_syntax_is_rc2(self):
        for value in ("-1", "1,,2", "abc", ""):
            proc = run_cli("timeline_dump", "--output", os.path.join(TMP, "syntax.json"),
                           "--model", MODEL, "--scrub", value)
            self.assertEqual(proc.returncode, 2, "--scrub %r should be rc=2: %s" % (value, text_of(proc)))


class TimelineWidgetProbeTest(unittest.TestCase):

    def test_probe_pauses_at_the_last_frame(self):
        proc = run_gui("timeline_probe", "--model", MODEL, "--motion", MOTION, "--scrub", "40")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        states = panel_states(text_of(proc))
        self.assertEqual(states[1]["frame"], "40")
        self.assertEqual(states[2]["playing"], "1")
        self.assertEqual((states[3]["frame"], states[3]["playing"]), ("40", "0"))
        self.assertEqual(states[4]["frame"], "40")

    def test_the_beat_schedule_is_read_without_a_window(self):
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


if __name__ == "__main__":
    unittest.main()
